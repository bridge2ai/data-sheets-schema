#!/usr/bin/env python3
"""Show the leaves of one record that are absent from their slot's markup (issue 6502), 2026-12-01.

Purpose: follow-up to compare_renderers_on_other_records_6502_20261201.py. For one full
record it prints each string or number leaf whose text is not in the markup the working
tree's renderer gives its top-level slot, with the slot's text around it, so that a value
shown in another form (a number with separators) can be told from a hidden one.
Inputs: repository root (cwd); the record path; optional slot names to limit the output.
Outputs: text on stdout. Writes nothing.
"""
import html
from pathlib import Path
import re
import sys

import yaml

from data_sheets_schema.rendering.human_readable_renderer import HumanReadableRenderer


def norm(text):
    return ' '.join(str(text).lower().split())


def leaves(value, path=''):
    if isinstance(value, dict):
        for key, child in value.items():
            if key not in ('conforms_to_schema', 'conforms_to_class'):
                yield from leaves(child, f'{path}.{key}' if path else key)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from leaves(child, f'{path}[{index}]')
    elif value is not None and not isinstance(value, bool):
        yield path, value


def main():
    record = yaml.safe_load(Path(sys.argv[1]).read_text(encoding='utf-8'))
    only = set(sys.argv[2:])
    renderer = HumanReadableRenderer()
    for key, value in record.items():
        if only and key not in only:
            continue
        text = norm(html.unescape(re.sub(r'<[^>]+>', ' ', renderer.format_item(key, value))))
        for path, leaf in leaves(value):
            if norm(leaf) not in text:
                print(f'{key}{"." + path if path else ""} = {str(leaf)[:90]!r}')
                print('   slot text:', text[:160])


if __name__ == '__main__':
    main()
