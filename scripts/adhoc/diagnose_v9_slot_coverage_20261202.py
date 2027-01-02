#!/usr/bin/env python3
"""Diagnose v8/v9 structural coverage without changing any source record.

Purpose: owner-requested v9 coverage diagnosis, 2026-12-02; issues 6524/6526.
Inputs: selected committed series, current schema, recorded historical schema
Git objects, and existing figure/receipt classifiers. No model or network calls.
Outputs: fresh records.tsv, slot_transitions.tsv and diagnostic.json directory.
Counts describe structure; neither slot presence nor a repeated nested key proves
correctness, factual recall, applicability, or semantic equivalence.
"""
from __future__ import annotations

import argparse
import ast
import csv
import hashlib
import importlib.metadata
import io
import json
from pathlib import Path
import re
import subprocess
import sys

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))
import yaml
from data_sheets_schema import receipts, replicate_structure, schema_view

SCHEMA = 'src/data_sheets_schema/schema/data_sheets_schema_all.yaml'
FIGURE = 'scripts/figures/fig02_content_coverage.py'
PROJECTS = ('AI_READI', 'CHORUS', 'CM4AI', 'VOICE', 'VOICE_PEDIATRIC')
FUNCTIONS = ('empty', 'caveat_strings', 'only_caveat', 'caveat_mentions_slot', 'classify')
COHORTS = ('v8_api', 'v9_agentic', 'v9_release')
INPUTS = {}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def git(*args):
    return subprocess.run(['git', '-C', str(ROOT), *args], check=True,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30).stdout


def read(relative):
    path = ROOT / relative
    raw = path.read_bytes()
    digest = sha(raw)
    if relative in INPUTS and INPUTS[relative]['sha256'] != digest:
        raise ValueError('input changed while reading: ' + relative)
    INPUTS[relative] = {'sha256': digest, 'bytes': len(raw)}
    return raw


def mapping(relative):
    value = yaml.safe_load(read(relative))
    if not isinstance(value, dict):
        raise ValueError('mapping required: ' + relative)
    return value


def figure_classifier():
    """Compile the exact five pure figure functions; do not import plotting code."""
    raw = read(FIGURE)
    tree = ast.parse(raw, filename=FIGURE)
    chosen = [node for node in tree.body
              if isinstance(node, ast.FunctionDef) and node.name in FUNCTIONS]
    if tuple(node.name for node in chosen) != FUNCTIONS:
        raise ValueError('figure classifier function roster changed')
    namespace = {'re': re}
    exec(compile(ast.Module(body=chosen, type_ignores=[]), FIGURE, 'exec'), namespace)
    return namespace


def series(cohort, project, rep):
    if cohort == 'v8_api':
        if project == 'VOICE_PEDIATRIC':
            return None
        prefix = '2026-09-04f' if project in ('CHORUS', 'VOICE') else '2026-09-04g'
        return 'claudecode_api', f'{prefix}_claude-opus-5-api-generic-v8_rep{rep}'
    if cohort == 'v9_agentic':
        return 'claudecode_agent', f'2026-11-22b_claude-opus-5-5-claudecode-generic-v9_rep{rep}'
    return 'claudecode_release', f'2026-11-25c_claude-fable-5-2-claudecode-generic-v9_rep{rep}'


def historical_schema(provenance, cache):
    declared = provenance['schema']
    digest = declared['full_sha256']
    if digest in cache:
        return cache[digest]
    commit = provenance['repo']['commit']
    relative = declared['full_path']
    if Path(relative).is_absolute():
        suffix = 'src/data_sheets_schema/schema/data_sheets_schema_all.yaml'
        if not relative.endswith('/' + suffix):
            raise ValueError('unrecognized historical schema path')
        relative = suffix
    entry = {'declared_sha256': digest, 'recorded_commit': commit,
             'path': relative, 'recovered': False, 'slots': None}
    try:
        raw = git('show', commit + ':' + relative)
        if sha(raw) != digest:
            entry['reason'] = 'recorded commit schema bytes differ from recorded hash'
        else:
            document = schema_view.version_document(raw)
            with schema_view.version_view(ROOT / relative, document) as view:
                slots = sorted(str(slot.name) for slot in view.class_induced_slots('Dataset')
                               if str(slot.name) != 'source_caveats')
            entry.update(recovered=True, slots=slots, sha256=sha(raw),
                         declared_version=document.get('version'))
    except (subprocess.CalledProcessError, KeyError, ValueError, OSError) as exc:
        entry['reason'] = type(exc).__name__ + ': ' + str(exc)
    cache[digest] = entry
    return entry


def nested_same_key(document, slot, empty):
    paths = []

    def walk(node, path):
        if isinstance(node, dict):
            for key, value in node.items():
                next_path = path + '.' + str(key) if path else str(key)
                if path and key == slot and not empty(value):
                    paths.append(next_path)
                walk(value, next_path)
        elif isinstance(node, list):
            for index, value in enumerate(node):
                walk(value, f'{path}[{index}]')

    walk(document, '')
    return paths


def tsv(rows, fields):
    stream = io.StringIO(newline='')
    writer = csv.DictWriter(stream, fieldnames=fields, delimiter='\t', lineterminator='\n')
    writer.writeheader()
    for row in rows:
        writer.writerow({key: json.dumps(row[key], sort_keys=True) if isinstance(row[key], (dict, list))
                         else row[key] for key in fields})
    return stream.getvalue().encode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--project', choices=PROJECTS, action='append')
    args = parser.parse_args()
    output = args.output.resolve()
    if output.exists() or not output.is_relative_to(ROOT):
        raise ValueError('output must be a fresh directory inside this research checkout')
    if Path.cwd().resolve() != ROOT:
        raise ValueError('run from the selected research checkout')
    projects = args.project or list(PROJECTS)
    if len(set(projects)) != len(projects):
        raise ValueError('duplicate project selection')
    start_commit = git('rev-parse', 'HEAD').decode().strip()
    if git('branch', '--show-current').decode().strip() in ('', 'main'):
        raise ValueError('a named research branch is required')
    read(str(Path(__file__).resolve().relative_to(ROOT)))
    read(SCHEMA)
    for module in (receipts, replicate_structure, schema_view):
        path = Path(module.__file__).resolve()
        if not path.is_relative_to(ROOT / 'src'):
            raise ValueError('foreign source import: ' + str(path))
        read(path.relative_to(ROOT).as_posix())
    functions = figure_classifier()
    slots = sorted(replicate_structure.dataset_slots(ROOT / SCHEMA))
    if len(slots) != 97:
        raise ValueError('the registered current comparison expects exactly 97 slots')
    records, documents, schemas = [], {}, {}
    for project in projects:
        for cohort in COHORTS:
            for rep in (1, 2, 3):
                selected = series(cohort, project, rep)
                if selected is None:
                    continue
                method, label = selected
                full = f'data/d4d_concatenated/{method}/{label}/{project}_d4d.yaml'
                core = f'data/d4d_concatenated/{method}_core/{label}/{project}_d4d_core.yaml'
                prov = f'data/d4d_concatenated/{method}_core/{label}/{project}_provenance.yaml'
                document, core_document, provenance = mapping(full), mapping(core), mapping(prov)
                states = functions['classify'](document, slots)
                nonempty = sorted(slot for slot in slots if not replicate_structure.is_empty(document.get(slot)))
                if nonempty != sorted(slot for slot in slots if not functions['empty'](document.get(slot))):
                    raise ValueError('figure and structure empty-value definitions disagree')
                historical = historical_schema(provenance, schemas)
                record_id = f'{cohort}/{project}/rep{rep}'
                row = {'record_id': record_id, 'cohort': cohort, 'project': project, 'rep': rep,
                    'full_path': full, 'full_sha256': INPUTS[full]['sha256'],
                    'core_path': core, 'core_sha256': INPUTS[core]['sha256'],
                    'provenance_path': prov, 'provenance_sha256': INPUTS[prov]['sha256'],
                    'schema_declared_version': provenance['schema'].get('declared_version'),
                    'generation_schema_sha256': provenance['schema']['full_sha256'],
                    'historical_schema_recovered': historical['recovered'],
                    'current_slot_count': len(slots), 'nonempty_top_count': len(nonempty),
                    'figure_populated_count': sum(value == 'populated' for value in states.values()),
                    'figure_caveat_only_count': sum(value == 'caveat_only' for value in states.values()),
                    'total_top_keys': len(document), 'populated_leaf_count': len(receipts.populated_leaves(document)),
                    'core_populated_leaf_count': len(receipts.populated_leaves(core_document)),
                    'nonempty_top_slots': nonempty, 'figure_states': states,
                    'outside_current_universe': sorted(set(document) - set(slots) - {'source_caveats'}),
                    'model': provenance.get('model', {}),
                    'bundle': {key: provenance.get('inputs', {}).get(key) for key in
                        ('bundle_path', 'bundle_md5', 'bundle_bytes', 'hash_basis')}}
                records.append(row)
                documents[record_id] = document
    intersections = {}
    for project in projects:
        rows = [row for row in records if row['project'] == project]
        historical_sets = [schemas[row['generation_schema_sha256']]['slots'] for row in rows]
        common = sorted(set(slots).intersection(*(set(names) for names in historical_sets))) if all(
            names is not None for names in historical_sets) else None
        intersections[project] = {'slots': common, 'count': None if common is None else len(common),
            'current_only_slots': None if common is None else sorted(set(slots) - set(common)),
            'paired_v8': project != 'VOICE_PEDIATRIC'}
        for row in rows:
            row['common_intersection_slot_count'] = None if common is None else len(common)
            row['common_intersection_figure_count'] = None if common is None else sum(
                row['figure_states'][slot] == 'populated' for slot in common)
            row['common_intersection_nonempty_count'] = None if common is None else sum(
                slot in row['nonempty_top_slots'] for slot in common)
    transitions, comparisons = [], []
    for project in projects:
        old = [row for row in records if row['project'] == project and row['cohort'] == 'v8_api']
        if not old:
            continue
        for cohort in COHORTS[1:]:
            new = [row for row in records if row['project'] == project and row['cohort'] == cohort]
            summary = {'project': project, 'before': 'v8_api', 'after': cohort,
                       'all_three_lost': [], 'all_three_gained': []}
            for slot in slots:
                old_states = [row['figure_states'][slot] for row in old]
                new_states = [row['figure_states'][slot] for row in new]
                before_count, after_count = old_states.count('populated'), new_states.count('populated')
                lost, gained = before_count == 3 and after_count == 0, before_count == 0 and after_count == 3
                if lost:
                    summary['all_three_lost'].append(slot)
                if gained:
                    summary['all_three_gained'].append(slot)
                nested = {str(row['rep']): nested_same_key(documents[row['record_id']], slot, functions['empty'])
                          for row in new}
                transitions.append({'project': project, 'before': 'v8_api', 'after': cohort, 'slot': slot,
                    'before_states': old_states, 'after_states': new_states,
                    'before_populated_replicates': before_count, 'after_populated_replicates': after_count,
                    'all_three_lost': lost, 'all_three_gained': gained,
                    'target_nested_same_key_paths': nested,
                    'nested_survives_in_replicates': sum(bool(paths) for paths in nested.values())})
            comparisons.append(summary)
    imported = {}
    for name, module in tuple(sys.modules.items()):
        if name.startswith('data_sheets_schema.') and getattr(module, '__file__', None):
            path = Path(module.__file__).resolve()
            if not path.is_relative_to(ROOT / 'src'):
                raise ValueError('foreign package module loaded: ' + str(path))
            imported[name] = path.relative_to(ROOT).as_posix()
    for relative, identity in INPUTS.items():
        if sha((ROOT / relative).read_bytes()) != identity['sha256']:
            raise ValueError('input changed during analysis: ' + relative)
    if git('rev-parse', 'HEAD').decode().strip() != start_commit:
        raise ValueError('HEAD changed during analysis')
    record_fields = [key for key in records[0] if key not in ('figure_states', 'model', 'bundle')]
    tables = {'records.tsv': tsv(records, record_fields),
              'slot_transitions.tsv': tsv(transitions, list(transitions[0]) if transitions else
                  ['project', 'before', 'after', 'slot'])}
    report = {'kind': 'v9_slot_coverage_diagnosis', 'version': 2, 'source_commit': start_commit,
        'projects': projects, 'current_schema_slots': slots, 'inputs': INPUTS,
        'classifier': {'source': FIGURE, 'functions': list(FUNCTIONS), 'execution': 'exact function ASTs',
                       'emptiness_crosscheck': 'replicate_structure.is_empty for every selected value'},
        'historical_schemas': schemas, 'common_schema_intersections': intersections,
        'records': records, 'comparisons': comparisons, 'local_imports': imported,
        'environment': {'python': sys.version, 'executable': sys.executable,
            'PyYAML': importlib.metadata.version('PyYAML'),
            'linkml-runtime': importlib.metadata.version('linkml-runtime')},
        'artifacts': {name: {'sha256': sha(raw), 'bytes': len(raw)} for name, raw in tables.items()},
        'limitations': ['Presence is not correctness, applicability, or source-backed recall.',
            'Nested same-key presence does not establish equal referents, values, or semantic equivalence.',
            'Populated leaf counts include repetition, commentary, identifiers and metadata.',
            'Models, runtimes, schema versions and procedures differ; this is not a causal prompt experiment.',
            'AI_READI input bundle changed; VOICE_PEDIATRIC has no paired v8 baseline.',
            'Bundle fields and hash_basis reproduce recorded provenance assertions; this analysis did not independently observe which bytes generation consumed.']}
    tables['diagnostic.json'] = (json.dumps(report, indent=2, sort_keys=True) + '\n').encode()
    output.mkdir(parents=True)
    for name, raw in tables.items():
        with (output / name).open('xb') as stream:
            stream.write(raw)
        if (output / name).read_bytes() != raw:
            raise ValueError('output readback differs: ' + name)
    print(json.dumps({'passed': True, 'output': str(output), 'records': len(records),
        'transitions': len(transitions), 'diagnostic_sha256': sha(tables['diagnostic.json']),
        'counts': [{key: row[key] for key in ('record_id', 'figure_populated_count',
            'nonempty_top_count', 'populated_leaf_count', 'common_intersection_slot_count')}
            for row in records], 'comparisons': comparisons}, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
