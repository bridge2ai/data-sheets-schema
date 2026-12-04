#!/usr/bin/env python3
"""Audit the "meaning" of every enum value in the D4D schema modules against retained sources.

Purpose: issue 6521 (resolve unsupported enum meanings before the schema freeze). For each
  permissible value that carries a "meaning", report whether the identifier exists in a
  retained copy of its source, the source's label and definition, and whether it is deprecated,
  beside the description the schema gives the value. It judges identity only; whether the
  source's definition fits the schema's description is left to the reader of the table.
Inputs:  --schema-dir   directory of the schema modules (merged *_all.yaml files are skipped)
         --duo-owl      a retained copy of duo.owl
         --aio-db       a Semantic SQL database of AIO (read only)
         --schemaorg-types, --schemaorg-all-types, --schemaorg-properties   retained CSV lists
         --dcat-ttl     a retained copy of the DCAT vocabulary in Turtle (optional)
Outputs: --json  a new file with one row per meaning and the hash of every input
         --markdown  a new file with the same rows as a table
         Refuses to overwrite either output. Reads no network. Writes nothing else.
Serves:  issue 6521. Date: 2026-12-03.
"""
import argparse
import csv
import glob
import hashlib
import json
import os
import re
import sqlite3
import sys
import xml.etree.ElementTree as ET

import yaml

NS = {
    'owl': 'http://www.w3.org/2002/07/owl#',
    'rdf': 'http://www.w3.org/1999/02/22-rdf-syntax-ns#',
    'rdfs': 'http://www.w3.org/2000/01/rdf-schema#',
    'obo': 'http://purl.obolibrary.org/obo/',
}


def sha256(path):
    with open(path, 'rb') as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def meanings(schema_dir):
    rows = []
    for path in sorted(glob.glob(os.path.join(schema_dir, '*.yaml'))):
        name = os.path.basename(path)
        if name.endswith('_all.yaml') or name == 'release_history.yaml':
            continue
        with open(path, encoding='utf-8') as handle:
            document = yaml.safe_load(handle)
        if not isinstance(document, dict):
            continue
        prefixes = document.get('prefixes') or {}
        for enum_name, enum in (document.get('enums') or {}).items():
            for value, body in ((enum or {}).get('permissible_values') or {}).items():
                if not isinstance(body, dict) or not body.get('meaning'):
                    continue
                meaning = body['meaning']
                prefix, _, local = meaning.partition(':')
                base = prefixes.get(prefix)
                if isinstance(base, dict):
                    base = base.get('prefix_reference')
                rows.append({'file': name, 'enum': enum_name, 'value': value, 'meaning': meaning,
                             'prefix': prefix, 'local': local, 'prefix_expansion_in_module': base,
                             'schema_description': ' '.join((body.get('description') or '').split())})
    return rows


def duo_classes(path):
    """IRI -> label, definition, deprecated, for every owl:Class of the file."""
    found = {}
    for node in ET.parse(path).getroot().iter('{%s}Class' % NS['owl']):
        iri = node.get('{%s}about' % NS['rdf'])
        if not iri:
            continue
        label = node.find('rdfs:label', NS)
        definition = node.find('obo:IAO_0000115', NS)
        deprecated = node.find('owl:deprecated', NS)
        found[iri] = {'label': None if label is None else (label.text or '').strip(),
                      'definition': None if definition is None else ' '.join((definition.text or '').split()),
                      'deprecated': deprecated is not None and (deprecated.text or '').strip() == 'true'}
    return found


def check_duo(row, classes):
    iri = NS['obo'] + 'DUO_' + row['local']
    entry = classes.get(iri)
    result = {'source': 'duo.owl', 'expected_iri': iri, 'exists': entry is not None}
    if entry is not None:
        result.update(entry)
        return result
    # The same number written with another count of digits, a known irregularity of the file.
    number = row['local'].lstrip('0')
    variants = sorted(key for key in classes
                      if re.fullmatch(re.escape(NS['obo']) + r'DUO_0*' + re.escape(number), key))
    result['same_number_under_another_iri'] = [dict(iri=key, **classes[key]) for key in variants]
    return result


def check_aio(row, database):
    """Look the term up under every prefix the database itself gives the module's base."""
    base = row['prefix_expansion_in_module'] or ''
    iri = base + row['local']
    connection = sqlite3.connect('file:' + database + '?mode=ro', uri=True)
    try:
        prefixes = [prefix for (prefix,) in connection.execute('SELECT prefix FROM prefix WHERE base = ?', (base,))]
        subjects = [prefix + ':' + row['local'] for prefix in prefixes] + ['<' + iri + '>']
        facts = []
        for subject in subjects:
            facts += connection.execute(
                'SELECT predicate, COALESCE(value, object) FROM statements WHERE subject = ? '
                'AND predicate IN ("rdfs:label", "IAO:0000115", "owl:deprecated", "rdf:type")', (subject,)).fetchall()
        under_base = sum(connection.execute(
            'SELECT count(DISTINCT subject) FROM statements WHERE subject LIKE ? AND predicate = "rdf:type"',
            (prefix + ':%',)).fetchone()[0] for prefix in prefixes)
    finally:
        connection.close()
    by = {}
    for predicate, value in facts:
        by.setdefault(predicate, []).append(value)
    result = {'source': 'aio.db', 'expected_iri': iri, 'database_prefixes_for_that_base': prefixes,
              'typed_subjects_under_that_base': under_base}
    if not under_base:
        # A lookup that cannot find anything under the base cannot report an absence.
        result.update(exists=None, note='the database holds no typed subject under this base; lookup not usable')
        return result
    result.update(exists='rdf:type' in by, label=(by.get('rdfs:label') or [None])[0],
                  definition=' '.join(((by.get('IAO:0000115') or [''])[0] or '').split()) or None,
                  deprecated='true' in (by.get('owl:deprecated') or []))
    return result


def csv_ids(path):
    with open(path, encoding='utf-8', newline='') as handle:
        reader = csv.DictReader(handle)
        return {record['id']: record for record in reader}


def check_schemaorg(row, types, all_types, properties):
    iri = 'https://schema.org/' + row['local']
    result = {'source': 'schema.org lists', 'expected_iri': iri,
              'in_types': iri in types, 'in_all_types': iri in all_types, 'in_properties': iri in properties}
    result['exists'] = result['in_types'] or result['in_all_types']
    record = types.get(iri) or all_types.get(iri)
    if record is not None:
        result['label'] = record.get('label')
        result['definition'] = ' '.join((record.get('comment') or '').split())[:400]
        result['superseded_by'] = record.get('supersededBy') or None
    lower = 'https://schema.org/' + row['local'][:1].lower() + row['local'][1:]
    result['a_property_with_this_name_in_lower_case'] = lower in properties
    result['module_writes_the_base_as'] = row['prefix_expansion_in_module']
    return result


def check_dcat(row, turtle):
    if turtle is None:
        return {'source': None, 'exists': None, 'note': 'no retained DCAT copy was given'}
    subject = 'dcat:' + row['local']
    blocks = re.split(r'\n(?=\S)', turtle)
    for block in blocks:
        if re.match(re.escape(subject) + r'\s', block):
            definition = re.search(r'skos:definition\s+"([^"]+)"@en', block) or re.search(r'rdfs:comment\s+"([^"]+)"@en', block)
            label = re.search(r'rdfs:label\s+"([^"]+)"@en', block)
            return {'source': 'dcat.ttl', 'expected_curie': subject, 'exists': True,
                    'is_class': bool(re.search(r'\ba\s+[^;.]*\b(rdfs:Class|owl:Class)\b', block)),
                    'label': None if label is None else label.group(1),
                    'definition': None if definition is None else ' '.join(definition.group(1).split())}
    return {'source': 'dcat.ttl', 'expected_curie': subject, 'exists': False}


def check_local(row, schema_dir):
    """A d4d: meaning is this schema's own identifier: is it declared as anything else here?"""
    needle = 'd4d:' + row['local']
    uses = []
    for path in sorted(glob.glob(os.path.join(schema_dir, '*.yaml'))):
        name = os.path.basename(path)
        if name.endswith('_all.yaml'):
            continue
        with open(path, encoding='utf-8') as handle:
            for number, line in enumerate(handle, 1):
                if re.search(r'(?<![\w:])' + re.escape(needle) + r'(?![\w-])', line) and 'meaning:' not in line:
                    uses.append('%s:%d' % (name, number))
    return {'source': 'this schema', 'exists': None, 'declared_elsewhere_in_the_modules': uses,
            'note': 'an identifier of this schema; its only definition is the description of the enum value'}


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--schema-dir', required=True)
    parser.add_argument('--duo-owl', required=True)
    parser.add_argument('--aio-db', required=True)
    parser.add_argument('--schemaorg-types', required=True)
    parser.add_argument('--schemaorg-all-types', required=True)
    parser.add_argument('--schemaorg-properties', required=True)
    parser.add_argument('--dcat-ttl')
    parser.add_argument('--json', required=True)
    parser.add_argument('--markdown', required=True)
    args = parser.parse_args()
    for output in (args.json, args.markdown):
        if os.path.exists(output):
            sys.exit('refusing to overwrite ' + output)
    rows = meanings(args.schema_dir)
    classes = duo_classes(args.duo_owl)
    types, all_types, properties = (csv_ids(path) for path in
                                    (args.schemaorg_types, args.schemaorg_all_types, args.schemaorg_properties))
    turtle = None
    if args.dcat_ttl:
        with open(args.dcat_ttl, encoding='utf-8') as handle:
            turtle = handle.read()
    controls = {
        'duo.owl holds DUO_0000001 (data use permission)': NS['obo'] + 'DUO_0000001' in classes,
        'duo.owl holds more than 20 classes': len(classes) > 20,
        'schema.org types hold Thing': 'https://schema.org/Thing' in types,
        'schema.org properties hold name': 'https://schema.org/name' in properties,
        'dcat.ttl holds dcat:Dataset': turtle is None or check_dcat({'local': 'Dataset'}, turtle)['exists'] is True,
    }
    failed = sorted(name for name, passed in controls.items() if not passed)
    if failed:
        sys.exit('a control lookup failed, so no absence can be reported: ' + '; '.join(failed))
    for row in rows:
        if row['prefix'] == 'DUO':
            row['check'] = check_duo(row, classes)
        elif row['prefix'] == 'AIO':
            row['check'] = check_aio(row, args.aio_db)
        elif row['prefix'] == 'schema':
            row['check'] = check_schemaorg(row, types, all_types, properties)
        elif row['prefix'] == 'dcat':
            row['check'] = check_dcat(row, turtle)
        elif row['prefix'] == 'd4d':
            row['check'] = check_local(row, args.schema_dir)
        else:
            row['check'] = {'source': None, 'exists': None, 'note': 'no check for this prefix'}
    inputs = {name: {'path': os.path.basename(path), 'sha256': sha256(path)} for name, path in (
        ('duo_owl', args.duo_owl), ('aio_db', args.aio_db), ('schemaorg_types', args.schemaorg_types),
        ('schemaorg_all_types', args.schemaorg_all_types), ('schemaorg_properties', args.schemaorg_properties))}
    if args.dcat_ttl:
        inputs['dcat_ttl'] = {'path': os.path.basename(args.dcat_ttl), 'sha256': sha256(args.dcat_ttl)}
    modules = {os.path.basename(path): sha256(path) for path in sorted(glob.glob(os.path.join(args.schema_dir, '*.yaml')))
               if os.path.basename(path) in {row['file'] for row in rows}}
    counts = {}
    for row in rows:
        key = row['prefix'] + ': ' + {True: 'exists', False: 'absent', None: 'not judged'}[row['check'].get('exists')]
        counts[key] = counts.get(key, 0) + 1
    with open(args.json, 'x', encoding='utf-8') as handle:
        json.dump({'kind': 'd4d_enum_meaning_audit', 'issue': 6521, 'meanings': len(rows), 'counts': counts,
                   'controls': controls,
                   'schema_modules_sha256': modules, 'inputs': inputs, 'rows': rows}, handle, indent=2, sort_keys=True)
        handle.write('\n')
    lines = ['| Enum value | Meaning | In its source | Source label | Schema description |', '|---|---|---|---|---|']
    for row in rows:
        check = row['check']
        state = {True: 'yes', False: '**no**', None: 'not judged'}[check.get('exists')]
        if check.get('deprecated'):
            state += ', deprecated'
        if check.get('same_number_under_another_iri'):
            state += '; the number exists as ' + ', '.join(item['iri'].rsplit('/', 1)[1] for item in check['same_number_under_another_iri'])
        label = check.get('label') or ''
        if not label and check.get('same_number_under_another_iri'):
            label = check['same_number_under_another_iri'][0].get('label') or ''
        lines.append('| %s.%s | %s | %s | %s | %s |' % (row['enum'], row['value'], row['meaning'], state, label,
                                                    row['schema_description'].replace('|', '/')))
    with open(args.markdown, 'x', encoding='utf-8') as handle:
        handle.write('\n'.join(lines) + '\n')
    print(json.dumps({'meanings': len(rows), 'counts': counts}, sort_keys=True))


if __name__ == '__main__':
    main()
