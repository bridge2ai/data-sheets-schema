#!/usr/bin/env python3
"""Classify what a candidate scan changes against the approved D128 successor arrays (PR 6510), 2026-12-02.

Purpose: tests/test_native_d128_scanner_comparison.py failed on PR 6510 with "hits: complete
ordered objects differ from D128 approval". This reads the arrays that the last approved
successor (PR6325) records as its "after" state, taken from a scan of main, and the arrays
of a scan of the candidate, and classifies every row of hits, violations and
test_dependencies: exact match, line-only relocation, other changed fields, added, removed.
It decides nothing and approves nothing: it only says whether the change is of the kind the
lead's rule of 2026-11-24 accepts for a chained successor (line-only relocations).
Inputs: two scan.json files written by .claude/skills/d4d-generation-specificity-audit/scan.py
with --full-json (argv[1]: the scan of main, the predecessor state; argv[2]: the scan of
the candidate), and tests/fixtures/native_d128_pr6325_successor.json for the approved digests.
Outputs: JSON on stdout: per array the counts by class, the paths with relocated rows,
whether every exactly matched or relocated row keeps its index, and every row that is not an
exact match or a line-only relocation. Reads only. (The index check covered relocated rows
only until the Codex review of the PR6510 successor pointed it out; the authoritative
comparison is compare_pr6510_d128_successor_20261202.py, which always checked every row.)
"""
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import sys

ARRAYS = ('hits', 'violations', 'test_dependencies')
FIXTURE = Path('tests/fixtures/native_d128_pr6325_successor.json')


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode('utf-8')


def digest(value):
    return hashlib.sha256(encoded(value)).hexdigest()


def without(row, *fields):
    return encoded({key: value for key, value in row.items() if key not in fields})


def classify(old, new):
    """Pair rows greedily: exact first, then equal apart from line, then by path order."""
    out = {'exact': 0, 'exact_pairs': [], 'line_only': [], 'other_changed': [], 'added': [], 'removed': []}
    remaining_new = defaultdict(list)
    for index, row in enumerate(new):
        remaining_new[encoded(row)].append(index)
    used, unmatched_old = set(), []
    for index, row in enumerate(old):
        bucket = remaining_new.get(encoded(row))
        if bucket:
            j = bucket.pop(0)
            used.add(j)
            out['exact'] += 1
            out['exact_pairs'].append((index, j))
        else:
            unmatched_old.append(index)
    by_rest = defaultdict(list)
    for index, row in enumerate(new):
        if index not in used:
            by_rest[without(row, 'line')].append(index)
    still_old = []
    for index in unmatched_old:
        bucket = by_rest.get(without(old[index], 'line'))
        if bucket:
            j = bucket.pop(0)
            used.add(j)
            out['line_only'].append((index, j))
        else:
            still_old.append(index)
    by_core = defaultdict(list)
    for index, row in enumerate(new):
        if index not in used:
            by_core[without(row, 'line', 'model_text_function')].append(index)
    for index in still_old:
        bucket = by_core.get(without(old[index], 'line', 'model_text_function'))
        if bucket:
            j = bucket.pop(0)
            used.add(j)
            fields = sorted(key for key in set(old[index]) | set(new[j])
                            if encoded(old[index].get(key)) != encoded(new[j].get(key)))
            out['other_changed'].append({'before_index': index, 'after_index': j, 'differing_fields': fields,
                                         'path': old[index].get('path'), 'before_line': old[index].get('line'),
                                         'after_line': new[j].get('line'),
                                         'before_function': old[index].get('model_text_function'),
                                         'after_function': new[j].get('model_text_function')})
        else:
            out['removed'].append({'before_index': index, 'path': old[index].get('path'), 'line': old[index].get('line'),
                                   'keys': sorted(old[index])})
    for index, row in enumerate(new):
        if index not in used:
            out['added'].append({'after_index': index, 'path': row.get('path'), 'line': row.get('line'),
                                 'category': row.get('category'), 'role': row.get('role'),
                                 'match': row.get('match'), 'violation': row.get('violation')})
    return out


def main():
    main_scan = json.loads(Path(sys.argv[1]).read_bytes())
    candidate = json.loads(Path(sys.argv[2]).read_bytes())
    approved = json.loads(FIXTURE.read_bytes())['arrays']
    report = {}
    for name in ARRAYS:
        old, new = main_scan[name], candidate[name]
        result = classify(old, new)
        paths = Counter(old[i].get('path') for i, _ in result['line_only'])
        report[name] = {
            'main_scan_count': len(old), 'candidate_count': len(new),
            'main_scan_equals_approved_after': digest(old) == approved[name]['after_sha256'],
            'candidate_equals_approved_after': digest(new) == approved[name]['after_sha256'],
            'exact': result['exact'], 'line_only_relocations': len(result['line_only']),
            'relocated_rows_by_path': dict(paths.most_common()),
            'other_changed': result['other_changed'], 'added': result['added'], 'removed': result['removed'],
            'every_matched_row_keeps_its_index': all(i == j for i, j in result['exact_pairs'] + result['line_only']),
        }
    print(json.dumps(report, indent=1, ensure_ascii=False))


if __name__ == '__main__':
    main()
