"""Offline, explicitly selected term identity checks for full/core records (#6512).

Schema shape remains the LinkML validator's responsibility. This checker follows
the selected schema's inline objects, checks every declared controlled-term
occurrence, and distinguishes unavailable lookup data from an absent identifier.
It never fetches ontologies, selects an ambient profile, or certifies that a term
is scientifically appropriate for the dataset.
"""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import unicodedata

from . import audit_omissions as om
from .bc1_context import _parse_identifier_forms
from .schema_view import captured_view

VERSION = 1
MAX_INDEX_BYTES = 32_000_000
MAX_POLICY_BYTES = 1_000_000
MAX_CAPTURE_BYTES = 128_000_000
COUNTS = ('populated', 'valid', 'invalid', 'unverified', 'unpopulated')
_SHA = re.compile(r'[0-9a-f]{64}')


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _wire(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False,
                      separators=(',', ':'), allow_nan=False).encode('utf-8')


def _pairs(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError('duplicate JSON key: ' + key)
        result[key] = value
    return result


def _json(raw, limit, label):
    if type(raw) is not bytes or not raw or len(raw) > limit:
        raise ValueError(f'{label} requires nonempty bytes within {limit} bytes')
    try:
        value = json.loads(raw.decode('utf-8'), object_pairs_hook=_pairs,
                           parse_constant=lambda value: (_ for _ in ()).throw(
                               ValueError('nonfinite JSON number: ' + value)))
    except (UnicodeError, RecursionError, json.JSONDecodeError) as error:
        raise ValueError(f'{label}: invalid JSON') from error
    if type(value) is not dict:
        raise ValueError(label + ' must be a mapping')
    return value


def _exact(value, keys, label):
    if type(value) is not dict or set(value) != set(keys):
        raise ValueError(label + ' has unsupported or missing keys')


def _text(value):
    return (type(value) is str and bool(value) and value == value.strip()
            and not any(ch.isspace() or unicodedata.category(ch) in {'Cc', 'Cf', 'Zl', 'Zp'}
                        for ch in value))


def _digest(value):
    return type(value) is str and _SHA.fullmatch(value) is not None


def _manifest(raw, profile_name):
    value = _json(raw, MAX_POLICY_BYTES, 'term policy')
    _exact(value, ('kind', 'version', 'profile', 'sources'), 'term policy')
    if (value['kind'] != 'd4d_term_policy' or type(value['version']) is not int
            or value['version'] != VERSION or not _text(profile_name)
            or value['profile'] != profile_name):
        raise ValueError('term policy version/profile mismatch')
    if type(value['sources']) is not list or len(value['sources']) > 32:
        raise ValueError('term policy sources must be a bounded list')
    ids, paths = set(), set()
    for row in value['sources']:
        _exact(row, ('source_id', 'path', 'sha256'), 'term source pin')
        if not _text(row['source_id']) or row['source_id'] in ids or not _digest(row['sha256']):
            raise ValueError('invalid or duplicate term source identity')
        path = PurePosixPath(row['path']) if type(row['path']) is str else None
        if (path is None or not row['path'] or path.is_absolute() or '..' in path.parts
                or str(path) != row['path'] or '\\' in row['path'] or row['path'] in paths
                or str(path) == '.'):
            raise ValueError('term index paths must be unique relative paths within the policy directory')
        ids.add(row['source_id'])
        paths.add(row['path'])
    return value


def _index(raw, source_id):
    value = _json(raw, MAX_INDEX_BYTES, 'term index')
    _exact(value, ('kind', 'version', 'source_id', 'source', 'complete',
                   'identifiers', 'obsolete_identifiers'), 'term index')
    if (value['kind'] != 'd4d_term_index' or type(value['version']) is not int
            or value['version'] != VERSION or value['source_id'] != source_id
            or type(value['complete']) is not bool):
        raise ValueError('term index version/source mismatch')
    _exact(value['source'], ('uri', 'version', 'sha256'), 'term index provenance')
    source = value['source']
    if (not _text(source['uri']) or type(source['version']) is not str
            or not source['version'].strip() or not _digest(source['sha256'])):
        raise ValueError('term index must identify its source, version and source hash')
    for field in ('identifiers', 'obsolete_identifiers'):
        values = value[field]
        if (type(values) is not list or len(values) > 1_000_000
                or any(not _text(item) for item in values)
                or len(values) != len(set(values))):
            raise ValueError('term index identifiers must be unique nonempty strings')
    if not set(value['obsolete_identifiers']) <= set(value['identifiers']):
        raise ValueError('obsolete identifiers must be present in the term index')
    return value


def validate_policy_capture(capture, *, profile_name):
    """Validate a self-contained capture without reopening any resource."""
    _exact(capture, ('kind', 'version', 'profile', 'manifest', 'sources'), 'term policy capture')
    if (capture['kind'] != 'd4d_term_policy_capture' or type(capture['version']) is not int
            or capture['version'] != VERSION or capture['profile'] != profile_name):
        raise ValueError('term policy capture version/profile mismatch')
    _exact(capture['manifest'], ('raw', 'sha256'), 'captured term manifest')
    manifest = capture['manifest']
    if type(manifest['raw']) is not str:
        raise ValueError('captured manifest requires UTF-8 text')
    raw = manifest['raw'].encode('utf-8')
    if not _digest(manifest['sha256']) or _sha(raw) != manifest['sha256']:
        raise ValueError('captured term manifest hash mismatch')
    selected = _manifest(raw, profile_name)
    if type(capture['sources']) is not list or len(capture['sources']) != len(selected['sources']):
        raise ValueError('captured term index roster mismatch')
    total = len(raw)
    for pin, row in zip(selected['sources'], capture['sources']):
        _exact(row, ('source_id', 'sha256', 'raw'), 'captured term index')
        if row['source_id'] != pin['source_id'] or row['sha256'] != pin['sha256'] or type(row['raw']) is not str:
            raise ValueError('captured term index identity mismatch')
        raw = row['raw'].encode('utf-8')
        total += len(raw)
        if total > MAX_CAPTURE_BYTES:
            raise ValueError('term capture exceeds byte bound')
        if _sha(raw) != row['sha256']:
            raise ValueError('captured term index hash mismatch')
        _index(raw, row['source_id'])
    return deepcopy(capture)


def capture_policy(path, expected_sha256, *, profile_name):
    """Capture one explicitly pinned manifest and its contained index files."""
    path = Path(path)
    raw = path.read_bytes()
    if not _digest(expected_sha256) or _sha(raw) != expected_sha256:
        raise ValueError('selected term policy hash mismatch')
    manifest = _manifest(raw, profile_name)
    root = path.resolve().parent
    sources = []
    for pin in manifest['sources']:
        candidate = (root / pin['path']).resolve()
        if not candidate.is_relative_to(root):
            raise ValueError('term index escapes the selected policy directory')
        content = candidate.read_bytes()
        if len(content) > MAX_INDEX_BYTES:
            raise ValueError('term index exceeds byte bound')
        sources.append({'source_id': pin['source_id'], 'sha256': pin['sha256'],
                        'raw': content.decode('utf-8')})
    capture = {'kind': 'd4d_term_policy_capture', 'version': VERSION, 'profile': profile_name,
               'manifest': {'sha256': expected_sha256, 'raw': raw.decode('utf-8')},
               'sources': sources}
    return validate_policy_capture(capture, profile_name=profile_name)


def policy_sha256(capture):
    return validate_policy_capture(capture, profile_name=capture.get('profile'))['manifest']['sha256']


def _vocabulary(raw):
    if raw is None:
        return {}
    document = om._mapping(raw, 'selected profile vocabulary')
    values = document.get('vocabularies')
    if type(values) is not dict:
        raise ValueError('selected profile vocabulary requires vocabularies mapping')
    result = {}
    for prefix, entries in values.items():
        if not _text(prefix) or ':' in prefix or type(entries) is not dict:
            raise ValueError('invalid selected vocabulary namespace')
        if any(not _text(key) or not key.startswith(prefix + ':') or key == prefix + ':' for key in entries):
            raise ValueError('selected vocabulary identifier does not match its namespace')
        result[prefix] = set(entries)
    return result


def _annotation(slot, key):
    annotations = slot.annotations
    if not annotations:
        return None
    if hasattr(annotations, 'items'):
        entries = annotations.items()
    elif hasattr(annotations, '_items'):
        entries = annotations._items()
    else:
        raise ValueError('unreadable schema annotations')
    for name, value in entries:
        if str(name) == key:
            value = value.get('value') if isinstance(value, dict) else getattr(value, 'value', value)
            # LinkML wraps annotation text in a str subclass on induced slots.
            return str(value) if isinstance(value, str) else value
    return None


def _rules(slot, cls):
    declared = _annotation(slot, 'd4d:termSources')
    forms = _annotation(slot, 'd4d:termSourceIdentifierForms')
    namespaces = tuple(str(item) for item in (slot.values_from or []))
    if declared is None and forms is None:
        return namespaces, [], False
    if type(declared) is not str or not declared.strip():
        raise ValueError(f'{cls}.{slot.name}: term sources require explicit names')
    labels = [part.strip() for part in re.split(r'[,;]', declared)]
    if len(labels) > 1 and labels[-1].startswith('and '):
        labels[-1] = labels[-1][4:].strip()
    if not all(labels) or len(labels) != len(set(labels)):
        raise ValueError(f'{cls}.{slot.name}: invalid term source labels')
    if forms is None:
        # A declaration without machine-readable forms cannot establish source
        # eligibility. It remains visible as unverified, not an empty scope.
        return namespaces, [], True
    parsed = _parse_identifier_forms(forms, declared_labels=labels, cls=cls, slot=str(slot.name))
    return namespaces, parsed['identifier_forms'], False


def _schema_pin(snapshot):
    members = []
    for name, _path, raw in snapshot.sources:
        if type(raw) is not bytes:
            raise ValueError('selected schema closure contains unavailable bytes')
        members.append({'name': name, 'sha256': _sha(raw)})
    return {'sha256': _sha(_wire(members)), 'members': members}


def preflight_policy(*, policy_capture, profile_name, vocabulary_raw, schemas):
    """Refuse incomplete declared lookup coverage before a new generation."""
    capture = validate_policy_capture(policy_capture, profile_name=profile_name)
    indices = {row['source_id']: _index(row['raw'].encode('utf-8'), row['source_id'])
               for row in capture['sources']}
    vocabulary = _vocabulary(vocabulary_raw)
    for snapshot, target in schemas:
        _schema_pin(snapshot)
        with captured_view(snapshot) as view:
            view.get_class(target, strict=True)
            for cls in view.all_classes():
                for slot in view.class_induced_slots(cls):
                    namespaces, forms, missing_forms = _rules(slot, cls)
                    if missing_forms:
                        raise ValueError(f'{cls}.{slot.name}: source identifier forms unavailable')
                    if namespaces and not forms and not all(name in vocabulary for name in namespaces):
                        raise ValueError(f'{cls}.{slot.name}: selected vocabulary unavailable')
                    for source in forms:
                        index = indices.get(source['id'])
                        if index is None or not index['complete']:
                            raise ValueError('complete term index required for source ' + source['id'])
    return capture


def saved_specification(record):
    """The rendering specification a provenance record holds, or an empty mapping."""
    node = record
    for key in ('prompts', 'request', 'spec'):
        node = node.get(key) if type(node) is dict else None
    return node if type(node) is dict else {}


def selects_check(record):
    """Whether a provenance record's saved specification selects the term check."""
    return saved_specification(record).get('term_conformance_version') == VERSION


def _covers(result, current):
    """Whether a recorded term result is about the files as they are now: True, False or None.

    `current(kind, sha256)` answers whether the full or core file still has that hash, or None
    when it cannot be read. None means it cannot be told.
    """
    rows = result.get('records') if type(result) is dict else None
    if type(rows) is not dict or set(rows) != {'full', 'core'}:
        return None
    answers = []
    for kind, row in rows.items():
        inputs = row.get('inputs') if type(row) is dict else None
        digest = inputs.get('record_sha256') if type(inputs) is dict else None
        answers.append(current(kind, digest) if type(digest) is str else None)
    return False if False in answers else (None if None in answers else True)


def result_state(result, current):
    """What a recorded term result says about the files as they are now.

    'pass' only for a result that was checked, passed and was reached on exactly these bytes;
    'fail' for one that did not pass; 'stale' when it is about other bytes; 'unverified' when
    it says nothing usable. `current` is as in `_covers`.
    """
    covers = _covers(result, current)
    if covers is None:
        return 'unverified'
    if covers is False:
        return 'stale'
    if result.get('checked') is not True:
        return 'unverified'
    passed = result.get('passed') is True and result.get('status') in ('pass', 'not_applicable')
    return 'pass' if passed else 'fail'


def _files_beside(path):
    """The datasheets that sit with a record in the corpus layout, where they exist."""
    path = Path(path)
    parent, name = path.parent.parent, path.name
    if not name.endswith('_provenance.yaml') or not parent.name.endswith('_core'):
        return {}
    stem, method = name[:-len('_provenance.yaml')], parent.name[:-len('_core')]
    found = {'full': parent.parent / method / path.parent.name / (stem + '_d4d.yaml'),
             'core': path.parent / (stem + '_d4d_core.yaml')}
    return {kind: where for kind, where in found.items() if where.is_file()}


def _current_of(record, artifacts, path):
    """`current` for `result_state`, over every copy of the files a record could be about.

    The result counts only while all of them hold the bytes that were checked: the files the
    saved specification selected, the ones the record's verdict covers (`artifacts`), and the
    datasheets beside the record. A copy of a run is judged with the run it came from, so
    neither an edited original nor an edited copy is covered by the result of the other.
    `path` is the record's own location, which anchors the relative paths.
    """
    from .provenance import verify_entry
    selected = saved_specification(record).get('term_conformance_artifacts')
    beside = _files_beside(path)

    def current(kind, digest):
        answers = []
        for entry in (artifacts, selected):
            entry = entry.get(kind) if type(entry) is dict else None
            where = entry.get('path') if type(entry) is dict else entry
            answers.append(verify_entry({'path': where, 'sha256': digest}, record=path))
        if kind in beside:
            answers.append(_sha(beside[kind].read_bytes()) == digest)
        return False if False in answers else (None if None in answers else True)

    return current


def _term_result(record):
    verdict = record.get('validation') if type(record) is dict else None
    return verdict.get('term_conformance') if type(verdict) is dict else None


def record_state(record, artifacts, path):
    """What a provenance record's term result says about the files as they are now."""
    return result_state(_term_result(record), _current_of(record, artifacts, path))


def record_covers(record, artifacts, path):
    """Whether a provenance record's term result is about the files as they are now."""
    return _covers(_term_result(record), _current_of(record, artifacts, path))

def _reportable(value):
    """A record value as a report can hold it: itself where JSON can, else its type and text.

    YAML reads an unquoted date or timestamp as a date object. Such a value is an
    invalid identifier, and the finding that says so must still be written.
    """
    try:
        json.dumps(value, allow_nan=False)
    except (TypeError, ValueError):
        return {'python_type': type(value).__name__, 'text': str(value)}
    return value


def _pointer(path, key):
    return path + '/' + str(key).replace('~', '~0').replace('/', '~1')


def _source_match(value, sources):
    matches = []
    for source in sources:
        heads = [row['prefix'] + ':' + row['local_prefix'] for row in source['curies']]
        heads.extend(source['iri_bases'])
        for head in heads:
            if value.startswith(head) and len(value) > len(head):
                matches.append((source['id'], value[len(head):]))
    return list(dict.fromkeys(matches))


def check_record(raw, *, schema_snapshot, target_class, profile_name, vocabulary_raw, policy_capture):
    """Check term occurrences using captured authority and exact record bytes."""
    capture = validate_policy_capture(policy_capture, profile_name=profile_name)
    vocabulary = _vocabulary(vocabulary_raw)
    indices = {}
    for row in capture['sources']:
        index = _index(row['raw'].encode('utf-8'), row['source_id'])
        indices[row['source_id']] = (set(index['identifiers']), set(index['obsolete_identifiers']), index['complete'])
    report = {'version': VERSION, 'checked': True, 'passed': False, 'status': 'fail',
              'counts': {key: 0 for key in COUNTS}, 'findings': [], 'problems': [],
              'inputs': {'record_sha256': _sha(raw), 'target_class': target_class,
                         'schema': _schema_pin(schema_snapshot), 'profile': profile_name,
                         'vocabulary_sha256': _sha(vocabulary_raw) if vocabulary_raw is not None else None,
                         'policy_sha256': capture['manifest']['sha256'],
                         'term_indices': {row['source_id']: row['sha256'] for row in capture['sources']}}}

    def finding(path, cls, slot, value, status, reason, source_id=None, identifier=None):
        report['findings'].append({'path': path, 'class': cls, 'slot': str(slot.name), 'value': _reportable(value),
                                   'status': status, 'reason': reason, 'source_id': source_id,
                                   'identifier': identifier})
        if status == 'not_applicable':
            report['counts']['unpopulated'] += 1
        else:
            report['counts']['populated'] += 1
            report['counts'][status] += 1

    def check(value, path, cls, slot, namespaces, forms, missing_forms):
        if value is None:
            finding(path, cls, slot, value, 'not_applicable', 'unpopulated')
            return
        if not _text(value):
            finding(path, cls, slot, value, 'invalid', 'malformed_identifier')
            return
        registry_names = [namespace for namespace in namespaces if value.startswith(namespace + ':')]
        for namespace in registry_names:
            if value in vocabulary.get(namespace, set()):
                finding(path, cls, slot, value, 'valid', 'member', namespace, value)
                return
        matches = _source_match(value, forms)
        if len(matches) > 1:
            finding(path, cls, slot, value, 'unverified', 'ambiguous_source')
            return
        if matches:
            source_id, identifier = matches[0]
            index = indices.get(source_id)
            if index is None:
                status, reason = 'unverified', 'missing_source_data'
            elif identifier in index[0] and identifier in index[1]:
                status, reason = 'invalid', 'obsolete_identifier'
            elif not index[2]:
                # An incomplete index verifies nothing: not an absence, and not a
                # membership either, since its obsolete list may be incomplete too.
                status, reason = 'unverified', ('member_of_incomplete_source' if identifier in index[0]
                                                else 'incomplete_source_data')
            elif identifier in index[0]:
                status, reason = 'valid', 'member'
            else:
                status, reason = 'invalid', 'not_in_snapshot'
            finding(path, cls, slot, value, status, reason, source_id, identifier)
        elif missing_forms:
            finding(path, cls, slot, value, 'unverified', 'missing_source_forms')
        elif registry_names:
            namespace = registry_names[0]
            available = namespace in vocabulary
            finding(path, cls, slot, value, 'invalid' if available else 'unverified',
                    'not_in_vocabulary' if available else 'missing_vocabulary', namespace, value)
        else:
            finding(path, cls, slot, value, 'invalid', 'wrong_source')

    try:
        document = om._mapping(raw, 'term validation record')
    except ValueError as error:
        report['problems'].append(str(error))
        return report
    with captured_view(schema_snapshot) as view:
        classes = view.all_classes()
        view.get_class(target_class, strict=True)
        rules = {}

        def walk(value, cls, path):
            if type(value) is not dict:
                report['problems'].append(f'{path or "/"}: expected an inline {cls} object')
                return
            if cls not in rules:
                rules[cls] = [(slot, *_rules(slot, cls)) for slot in view.class_induced_slots(cls)]
            known = {str(row[0].name) for row in rules[cls]}
            for key in value.keys() - known:
                report['problems'].append(f'{_pointer(path, key)}: unknown slot on {cls}')
            for slot, namespaces, forms, missing_forms in rules[cls]:
                name = str(slot.name)
                item = value.get(name)
                here = _pointer(path, name)
                controlled = bool(namespaces or forms or missing_forms)
                if item is None or item == []:
                    if controlled:
                        finding(here, cls, slot, item, 'not_applicable', 'unpopulated')
                    continue
                if controlled:
                    if isinstance(item, list):
                        if not slot.multivalued:
                            report['problems'].append(here + ': list in a single-valued slot')
                        for i, one in enumerate(item):
                            check(one, _pointer(here, i), cls, slot, namespaces, forms, missing_forms)
                    else:
                        check(item, here, cls, slot, namespaces, forms, missing_forms)
                elif slot.range in classes:
                    if not view.is_inlined(slot):
                        references = item if isinstance(item, list) and slot.multivalued else [item]
                        if any(isinstance(reference, (dict, list)) for reference in references):
                            report['problems'].append(here + ': inline value in a reference slot')
                        continue
                    if slot.multivalued:
                        if isinstance(item, list):
                            for i, one in enumerate(item):
                                walk(one, str(slot.range), _pointer(here, i))
                        elif isinstance(item, dict) and not slot.inlined_as_list:
                            # Compact dictionaries use their keys as identifiers.
                            identifiers = [s for s in view.class_induced_slots(slot.range) if s.identifier]
                            if len(identifiers) != 1:
                                report['problems'].append(here + ': ambiguous compact object identifiers')
                                continue
                            identifier = str(identifiers[0].name)
                            for key, one in item.items():
                                if type(one) is not dict:
                                    report['problems'].append(_pointer(here, key) + ': expected inline object')
                                elif identifier in one and one[identifier] != key:
                                    report['problems'].append(_pointer(here, key) + ': identifier differs from dictionary key')
                                else:
                                    walk({identifier: key, **one}, str(slot.range), _pointer(here, key))
                        else:
                            report['problems'].append(here + ': expected inline object collection')
                    else:
                        walk(item, str(slot.range), here)
        walk(document, target_class, '')
    report['checked'] = report['counts']['unverified'] == 0
    report['passed'] = report['checked'] and report['counts']['invalid'] == 0 and not report['problems']
    report['status'] = ('unverified' if not report['checked'] else 'fail' if not report['passed']
                        else 'pass' if report['counts']['populated'] else 'not_applicable')
    return report


def check_pair(full_raw, core_raw, *, full_schema, core_schema, profile_name, vocabulary_raw, policy_capture):
    """Check both final artifacts without reopening records or authority."""
    common = {'profile_name': profile_name, 'vocabulary_raw': vocabulary_raw, 'policy_capture': policy_capture}
    records = {
        'full': check_record(full_raw, schema_snapshot=full_schema, target_class='Dataset', **common),
        'core': check_record(core_raw, schema_snapshot=core_schema, target_class='CoreDataset', **common),
    }
    counts = {key: sum(row['counts'][key] for row in records.values()) for key in COUNTS}
    checked = all(row['checked'] for row in records.values())
    passed = all(row['passed'] for row in records.values())
    return {'version': VERSION, 'checked': checked, 'passed': passed,
            'status': 'unverified' if not checked else 'fail' if not passed else 'pass' if counts['populated'] else 'not_applicable',
            'counts': counts, 'records': records}
