#!/usr/bin/env python3
"""Verify bundle-field correction without changing coverage, issues 6524/6526.

Date: 2026-12-02. Inputs: old/new diagnostic reports, their TSVs and recorded
provenance. Output: fresh JSON under the new metrics directory. No network or
generation. Bundle identity remains a recorded assertion, not observed use.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
import yaml

ROOT = Path(__file__).resolve().parents[2]


def capture(path, inventory):
    raw = path.read_bytes()
    entry = {'path': str(path), 'sha256': hashlib.sha256(raw).hexdigest(), 'bytes': len(raw)}
    if str(path) in inventory and inventory[str(path)] != entry:
        raise ValueError('input changed between captures: ' + str(path))
    inventory[str(path)] = entry
    return raw


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--before', type=Path, required=True)
    parser.add_argument('--after', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    output = args.out.resolve()
    if not output.is_relative_to(ROOT / 'notes/v9_coverage_diagnosis_20261202/metrics-v2') or output.exists() or args.out.is_symlink():
        raise ValueError('output must be fresh and inside metrics-v2')
    inventory = {}
    capture(Path(__file__).resolve(), inventory)
    before = json.loads(capture(args.before, inventory))
    after = json.loads(capture(args.after, inventory))
    if len(before['records']) != 42 or len(after['records']) != 42:
        raise ValueError('both complete inventories must contain exactly 42 records')
    for field in ('source_commit', 'projects', 'current_schema_slots', 'classifier',
                  'historical_schemas', 'common_schema_intersections', 'comparisons', 'artifacts'):
        if before[field] != after[field]:
            raise ValueError('measurement or boundary changed: ' + field)
    checked = []
    for old, new in zip(before['records'], after['records']):
        if {key: value for key, value in old.items() if key != 'bundle'} != {
                key: value for key, value in new.items() if key != 'bundle'}:
            raise ValueError('record measurements changed: ' + new['record_id'])
        raw = capture(ROOT / new['provenance_path'], inventory)
        if hashlib.sha256(raw).hexdigest() != new['provenance_sha256']:
            raise ValueError('recorded provenance identity differs: ' + new['record_id'])
        recorded = yaml.safe_load(raw)['inputs']
        expected = {key: recorded.get(key) for key in ('bundle_path', 'bundle_md5', 'bundle_bytes', 'hash_basis')}
        if new['bundle'] != expected or not all(expected.values()):
            raise ValueError('missing or changed bundle assertion: ' + new['record_id'])
        checked.append(new['record_id'])
    for name in ('records.tsv', 'slot_transitions.tsv'):
        if capture(args.before.parent / name, inventory) != capture(args.after.parent / name, inventory):
            raise ValueError('measurement table bytes changed: ' + name)
    for name, entry in list(inventory.items()):
        if hashlib.sha256(Path(name).read_bytes()).hexdigest() != entry['sha256']:
            raise ValueError('verification input changed: ' + name)
    result = {'kind': 'v9_bundle_metrics_verification', 'version': 1, 'passed': True,
        'records_checked': len(checked), 'record_ids': checked,
        'all_bundle_assertions_present_and_match_provenance': True,
        'all_non_bundle_record_fields_unchanged': True,
        'schema_boundaries_and_transitions_unchanged': True,
        'measurement_tsvs_byte_identical': True, 'input_recheck_passed': True,
        'inputs': list(inventory.values()),
        'limitation': 'Recorded bundle identity and hash_basis do not independently prove generation consumed those bytes.'}
    raw = (json.dumps(result, indent=2, sort_keys=True) + '\n').encode()
    with output.open('xb') as stream:
        stream.write(raw)
    if output.read_bytes() != raw:
        raise ValueError('verification output readback differs')
    print(json.dumps({'passed': True, 'records': len(checked), 'output': str(output),
                      'sha256': hashlib.sha256(raw).hexdigest()}, sort_keys=True))


if __name__ == '__main__':
    main()
