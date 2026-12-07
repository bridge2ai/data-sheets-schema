#!/usr/bin/env python3
"""List record lists that the page renderer shows as a distribution table (issue 6543, defect 2), 2026-12-07.

Purpose: _format_distribution_table keeps only "word (number)" pairs, so text its pattern does
  not match is dropped from the page. For every list value in the committed records that the
  renderer classifies as distribution data, this reports whether the table keeps all of the
  list's text: every item that holds text is a string with a colon, and the part after the colon
  made of "group (number)" pairs, white space and separators only. This mirrors the renderer's
  _distribution_keeps_all_text so that it can also run against main, which has no such check.
Inputs: repository root (cwd); optional record globs. Imports the renderer from ./src.
Outputs: JSON on stdout: counts, and every such list with its record path, key path, items and
  whether the table would drop text.
Serves: issue 6543 (follow-up to the review of pull request 6531).
"""
import glob
import json
import re
import sys

import yaml

sys.dont_write_bytecode = True
sys.path.insert(0, 'src')
from data_sheets_schema.rendering.human_readable_renderer import HumanReadableRenderer  # noqa: E402

DEFAULT = ('data/d4d_concatenated/**/*_d4d.yaml', 'data/d4d_concatenated/**/*_d4d_core.yaml',
           'data/d4d_concatenated/curated/*_curated.yaml')
PAIR = re.compile(r'(\w+(?:\s+\w+)*)\s*\((\d+)\)')


def lists(value, path=''):
    if isinstance(value, dict):
        for key, child in value.items():
            yield from lists(child, f'{path}.{key}' if path else str(key))
    elif isinstance(value, list):
        yield path, value
        for i, child in enumerate(value):
            yield from lists(child, f'{path}[{i}]')


def keeps_all_text(items):
    for item in items:
        if item is None or (isinstance(item, str) and not item.strip()):
            continue
        if not isinstance(item, str) or ':' not in item:
            return False
        rest = PAIR.sub('', str.__str__(item).split(':', 1)[1])
        if re.sub(r'[\s,.;]', '', rest):
            return False
    return True


def main(argv):
    renderer = object.__new__(HumanReadableRenderer)
    paths = sorted({p for pat in (argv or DEFAULT) for p in glob.glob(pat, recursive=True)})
    found = []
    for path in paths:
        try:
            data = yaml.safe_load(open(path, encoding='utf-8'))
        except Exception:
            continue
        for key, value in lists(data):
            if renderer._is_distribution_data(value):
                found.append({'path': path, 'key': key, 'lossless': keeps_all_text(value), 'items': value})
    print(json.dumps({'records_scanned': len(paths), 'tables': len(found),
                      'tables_dropping_text': sum(not f['lossless'] for f in found),
                      'records_with_tables': len({f['path'] for f in found}), 'items': found}, indent=1, default=str))


if __name__ == '__main__':
    main(sys.argv[1:])
