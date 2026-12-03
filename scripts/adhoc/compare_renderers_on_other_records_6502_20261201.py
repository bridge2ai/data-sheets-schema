#!/usr/bin/env python3
"""Compare the page renderer before and after issue 6502 on many records, 2026-12-01.

Purpose: the fix changes which lists are given a table and what the two tables show. For
each full record named, this takes the items the page shows (the renderer's own
categorize_data, so a record whose top level is a collection is measured as its page lays
it out), renders each item with the renderer at --base (read from git) and with the working
tree's, and reports: the items whose markup changed; and, for the base and the new markup,
the string and number leaves of the item whose text is not in it. An item that changes
outside funders, creators and the lists the old renderer mistook for person lists, or a
leaf that the new markup loses, is a regression to look at.
What it cannot see: booleans (not counted); field labels; a value held twice and shown
once; a value printed as Python text; whether the markup is well formed; which formatter
a list gets. A leaf counts as shown when its text occurs anywhere in the item's text, so a
short leaf is weak evidence.
Inputs: repository root (cwd); --base REF (required); one or more record paths or globs.
Outputs: JSON on stdout: totals, the changed items by name, and per record the changed
items with their missing-leaf counts before and after. Writes nothing in the repository:
the base renderer is loaded from a temporary file that is removed afterwards.
Serves: issue 6502. Date: 2026-12-01.
"""
import argparse
from collections import Counter
import glob
import html
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

import yaml

sys.dont_write_bytecode = True
RENDERER = 'src/data_sheets_schema/rendering/human_readable_renderer.py'
SKIP_KEYS = {'conforms_to_schema', 'conforms_to_class'}


def norm(text):
    return ' '.join(str(text).lower().split())


def markup_text(raw):
    return norm(html.unescape(re.sub(r'<[^>]+>', ' ', raw)))


def leaves(value):
    if isinstance(value, dict):
        for key, child in value.items():
            if key not in SKIP_KEYS:
                yield from leaves(child)
    elif isinstance(value, list):
        for child in value:
            yield from leaves(child)
    elif value is not None and not isinstance(value, bool):
        yield value


def missing(value, markup):
    text = markup_text(markup)
    return sum(1 for leaf in leaves(value) if norm(leaf) not in text)


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def page_items(renderer, record):
    """(key, value) of every item the page shows, in the page's order."""
    return [(item['key'], item['value'])
            for items in renderer.categorize_data(record).values() for item in items
            if item['key'] not in SKIP_KEYS]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', required=True)
    parser.add_argument('records', nargs='+')
    args = parser.parse_args()
    source = subprocess.run(['git', 'show', f'{args.base}:{RENDERER}'], capture_output=True, check=True).stdout
    with tempfile.TemporaryDirectory() as scratch:
        old_path = Path(scratch) / 'renderer_at_base.py'
        old_path.write_bytes(source)
        old = load(old_path, 'renderer_at_base').HumanReadableRenderer()
    new = load(Path(RENDERER), 'renderer_in_tree').HumanReadableRenderer()
    paths = sorted({path for pattern in args.records for path in glob.glob(pattern)})
    changed_items, records, totals = Counter(), {}, Counter()
    for path in paths:
        try:
            record = yaml.safe_load(Path(path).read_text(encoding='utf-8'))
        except yaml.YAMLError as error:
            records[path] = {'unreadable': str(error)[:120]}
            totals['unreadable'] += 1
            continue
        if not isinstance(record, dict):
            records[path] = {'unreadable': 'not a mapping'}
            totals['unreadable'] += 1
            continue
        items = page_items(new, record)
        if [key for key, _ in items] != [key for key, _ in page_items(old, record)]:
            records[path] = {'unreadable': 'the two renderers lay out different items'}
            totals['unreadable'] += 1
            continue
        totals['records'] += 1
        row = {}
        for position, (key, value) in enumerate(items):
            totals['items'] += 1
            try:
                before = old.format_value(value)
            except Exception as error:  # the base renderer's own failure is a result, not a crash
                before = f'<base renderer raised {type(error).__name__}>'
            after = new.format_item(key, value)
            lost_before, lost_after = missing(value, before), missing(value, after)
            totals['leaves'] += sum(1 for _ in leaves(value))
            totals['missing_before'] += lost_before
            totals['missing_after'] += lost_after
            name = key if key not in row else f'{key} (item {position + 1})'
            if before != after:
                changed_items[key] += 1
                row[name] = {'missing_before': lost_before, 'missing_after': lost_after}
            elif lost_after:
                row[name] = {'unchanged': True, 'missing_before': lost_before, 'missing_after': lost_after}
            if lost_after > lost_before:
                totals['items_that_lost_values'] += 1
        if row:
            records[path] = row
    print(json.dumps({'base': args.base, 'totals': dict(totals),
                      'changed_items': dict(changed_items.most_common()), 'records': records}, indent=1))


if __name__ == '__main__':
    main()
