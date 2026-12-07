#!/usr/bin/env python3
"""List record values that start with an address and continue with text (issue 6543, defect 1), 2026-12-07.

Purpose: the page renderer links a string whole when it starts with http://, https:// or doi:.
  This lists every such string value that also holds white space, in the committed records
  the issue counted (every full, core and curated record under data/d4d_concatenated), with
  the text that follows the first white space, so the fix can be chosen and checked.
Inputs: repository root (cwd); optional record globs.
Outputs: JSON on stdout: counts of values and records, a tally of what the first token after
  the address ends with, and every value with its record path and key path.
Serves: issue 6543 (follow-up to the review of pull request 6531).
"""
import glob
import json
import re
import sys
from collections import Counter

import yaml

sys.dont_write_bytecode = True
DEFAULT = ('data/d4d_concatenated/**/*_d4d.yaml', 'data/d4d_concatenated/**/*_d4d_core.yaml',
           'data/d4d_concatenated/curated/*_curated.yaml')


def walk(value, path=''):
    if isinstance(value, dict):
        for key, child in value.items():
            yield from walk(child, f'{path}.{key}' if path else str(key))
    elif isinstance(value, list):
        for i, child in enumerate(value):
            yield from walk(child, f'{path}[{i}]')
    elif isinstance(value, str):
        yield path, value


def main(argv):
    patterns = argv or DEFAULT
    paths = sorted({p for pat in patterns for p in glob.glob(pat, recursive=True)})
    found, records, ends = [], set(), Counter()
    for path in paths:
        try:
            data = yaml.safe_load(open(path, encoding='utf-8'))
        except Exception as exc:  # report, do not stop
            found.append({'path': path, 'error': str(exc)[:200]})
            continue
        for key, value in walk(data):
            if value.startswith(('http://', 'https://', 'doi:')) and re.search(r'\s', value):
                address = value.split()[0]
                ends[address[-1] if not address[-1].isalnum() and address[-1] != '/' else 'alnum-or-slash'] += 1
                found.append({'path': path, 'key': key, 'value': value})
                records.add(path)
    print(json.dumps({'records_scanned': len(paths), 'values': sum('value' in f for f in found),
                      'records': len(records), 'address_last_char': dict(ends), 'items': found}, indent=1))


if __name__ == '__main__':
    main(sys.argv[1:])
