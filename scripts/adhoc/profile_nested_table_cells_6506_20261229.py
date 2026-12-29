#!/usr/bin/env python3
"""Describe the generic table cells that hold a nested value, without printing any record text (issue 6506 item 1), 2026-12-29.

Purpose: the page renderer's generic table printed a mapping or a list inside a cell in Python's form. Before
  choosing how to lay such a cell out, this says what those cells hold: for each cell that the generic table
  formats and whose value holds a mapping or a list, the slot path of the table, the column, and the shape of
  the value (types only). For a list of plain values inside the cell it also counts the entries that hold a
  comma, since such a list is joined with commas.
Inputs: repository root (cwd), whose src/ the renderer is imported from; one or more record paths.
Outputs: JSON lines on stdout, one per record: cells, nested cells, and the shapes with their counts. No value
  is printed. Writes nothing.
Serves: issue 6506 item 1.
"""
from collections import Counter
import json
from pathlib import Path
import sys

import yaml

sys.dont_write_bytecode = True
sys.path.insert(0, 'src')
from data_sheets_schema.rendering.human_readable_renderer import HumanReadableRenderer  # noqa: E402

SKIP = {'conforms_to_schema', 'conforms_to_class'}


def shape(value, depth=0):
    if isinstance(value, dict):
        return '{' + ', '.join(f'{key}: {shape(child, depth + 1)}' for key, child in value.items()) + '}'
    if isinstance(value, list):
        inner = Counter(shape(child, depth + 1) for child in value)
        return '[' + ' | '.join(f'{count}x {text}' for text, count in inner.items()) + ']'
    return type(value).__name__


def plain_lists(value):
    if isinstance(value, dict):
        for child in value.values():
            yield from plain_lists(child)
    elif isinstance(value, list):
        if value and not any(isinstance(child, (dict, list)) for child in value):
            yield value
        for child in value:
            yield from plain_lists(child)


def main():
    for name in sys.argv[1:]:
        cells = []

        class Watch(HumanReadableRenderer):
            def _format_table_cell(self, value, key=None):
                cells.append((key, value))
                return super()._format_table_cell(value, key=key)

        renderer = Watch()
        record = yaml.safe_load(Path(name).read_text(encoding='utf-8'))
        per_slot = Counter()
        rows = []
        for slot, value in record.items():
            if slot in SKIP:
                continue
            before = len(cells)
            # The class above replaces no public method, so a list still gets the table its slot name selects.
            renderer.format_item(slot, value)
            for key, cell in cells[before:]:
                children = cell.values() if isinstance(cell, dict) else cell if isinstance(cell, list) else ()
                if any(isinstance(child, (dict, list)) for child in children):
                    lists = list(plain_lists(cell))
                    commas = sum(any(',' in str(entry) for entry in one) for one in lists)
                    several = sum(len(one) > 1 for one in lists)
                    rows.append((slot, key, shape(cell), len(lists), several, commas))
                    per_slot[slot] += 1
        print(json.dumps({'record': name.split('/')[-1], 'label': name.split('/')[-2], 'cells': len(cells),
                          'nested': len(rows),
                          'flat_dict_cells': sum(isinstance(c, dict) for _, c in cells) - sum(r[2][0] == '{' for r in rows),
                          'rows': [dict(zip(('slot', 'column', 'shape', 'plain_lists', 'of_several', 'with_a_comma'), row))
                                   for row in rows]}))


main()
