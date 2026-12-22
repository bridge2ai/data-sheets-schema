#!/usr/bin/env python3
"""Run the classifier's self-test cases through its two earlier versions (issue 7171), 2026-12-21.

Purpose: issue 7171 (F3) asks that every self-test case of
scripts/adhoc/classify_rerender_changes_7166_20261221.py labelled as testing a fix fail with
the classifier as it was before that fix. This reads the cases from the working tree's
classifier (self_test_cases()) and runs each through its own classify_page() and through
that of the two earlier versions given: --before-7170, the classifier before the fix of
issue 7170 (commit 8dd2a612b), and --before-7171, before the fix of issue 7171 (commit
508d9b33c). It checks that every case passes with the working tree's classifier; that every
case labelled "issue 7170 ..." fails before 7170 and every case labelled "issue 7171 ..."
fails before 7171; and that every "class" and "guard" case passes with both earlier versions.
Inputs: --before-7170 FILE and --before-7171 FILE, the two versions written out with
git show <commit>:scripts/adhoc/classify_rerender_changes_7166_20261221.py; run from the
repository root.
Outputs: JSON on stdout: per case its index, label and whether it passes with each version,
and per label the number of cases and of failures with each version. Exit 0 when every check
holds, 1 otherwise. The cases are made-up HTML; no page is read and nothing is written.
Serves: issue 7171. Date: 2026-12-21.
"""
import argparse
import importlib.util
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
CLASSIFIER = ROOT / 'scripts/adhoc/classify_rerender_changes_7166_20261221.py'


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--before-7170', required=True, type=Path)
    parser.add_argument('--before-7171', required=True, type=Path)
    args = parser.parse_args()
    current = load(CLASSIFIER, 'classifier_now')
    versions = {'now': current,
                'before_7170': load(args.before_7170, 'classifier_before_7170'),
                'before_7171': load(args.before_7171, 'classifier_before_7171')}
    rows, problems = [], []
    for index, (label, expected, old, new) in enumerate(current.self_test_cases(), 1):
        row = {'case': index, 'label': label}
        for name, module in versions.items():
            found = [change['class'] for change in module.classify_page(old, new)]
            row['passes_' + name] = current.passes(expected, found)
        must_fail = ('before_7170' if label.startswith('issue 7170')
                     else 'before_7171' if label.startswith('issue 7171') else None)
        if not row['passes_now']:
            problems.append((index, 'fails now'))
        if must_fail and row['passes_' + must_fail]:
            problems.append((index, 'passes ' + must_fail))
        if label in ('class', 'guard'):
            problems += [(index, 'fails ' + name) for name in ('before_7170', 'before_7171')
                         if not row['passes_' + name]]
        if not must_fail and label not in ('class', 'guard'):
            problems.append((index, 'unknown label'))
        rows.append(row)
    labels = {}
    for row in rows:
        count = labels.setdefault(row['label'], {'cases': 0, 'fail_now': 0,
                                                 'fail_before_7170': 0, 'fail_before_7171': 0})
        count['cases'] += 1
        for name in versions:
            count['fail_' + name] += not row['passes_' + name]
    print(json.dumps({'cases': len(rows), 'labels': labels, 'problems': problems,
                      'ok': not problems, 'detail': rows}, indent=1))
    return 0 if not problems else 1


if __name__ == '__main__':
    sys.exit(main())
