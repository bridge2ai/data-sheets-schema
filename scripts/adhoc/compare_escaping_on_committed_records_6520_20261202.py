#!/usr/bin/env python3
"""Compare the page renderer before and after issue 6520 on committed records, value by value, 2026-12-02.

Purpose: issue 6520 makes the renderer escape record text in its generic formatter. On every
  record named, and for every item the page shows, this renders the item with the renderer at
  --base (read from git) and with the working tree's, and checks:
  - a changed item holds a character that needs escaping ("&", "<" or ">" in a string or a key,
    or a quote in a linked address); an item that changes without one is an unexpected change;
  - by value and by label: a string, a number or the label of a key must be in the item's
    text after at least as many times as before. The text is what an HTML parser reads from
    the markup, with character references resolved once, so text escaped twice is not there;
  - where no string or key of the item holds "<" or what reads as a character reference ("&"
    before a letter or "#"), the item's text is the same before and after.
  It also renders each whole page both ways and compares the text of the two pages for the
  records that hold no such text anywhere, which covers the title and the item labels.
What it cannot see: booleans; whether markup is well formed; the targets of links; spacing
  (runs of white space count as one space, and the text of neighbouring elements is joined
  by a space, so this is the text a parser reads and not its layout in a browser); values
  shown as Python text inside a generic table cell count as visible when their text is there.
  Occurrences are counted over the whole text of an item, not value by value: in an item that
  holds "<" or a character reference, a value lost beside the same text recovered from
  another value of that item would not be seen. A value that neither renderer shows is
  counted (values_absent_both) and judged by nothing here: the base renderer already left
  it out, so this cannot tell whether the new one shows it wrongly.
Inputs: repository root (cwd); --base REF (required); record paths or globs (default: every
  full, core and curated record under data/d4d_concatenated).
Outputs: JSON on stdout: totals, and the paths of the first cases of each kind of problem.
  Exit 0 when nothing unexpected changed and nothing was lost, 1 otherwise (a file that is not
  a readable mapping, or no file at all, counts as a problem). Writes nothing in
  the repository: the base renderer is loaded from a temporary file that is removed afterwards.
Serves: issue 6520.
"""
import argparse
from collections import Counter
import glob
from html.parser import HTMLParser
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
DEFAULT = ('data/d4d_concatenated/**/*_d4d.yaml', 'data/d4d_concatenated/**/*_d4d_core.yaml',
           'data/d4d_concatenated/curated/*_curated.yaml')
DATE_LINE = re.compile(r'Generated on [0-9 :\-]+ using')
# text that an HTML parser reads as markup when it is not escaped: a tag, or a character reference
MARKUP_LIKE = re.compile(r'<|&[#A-Za-z]')


def norm(text):
    return ' '.join(str(text).split())


class _Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)


def text_of(markup):
    """The text of some markup as an HTML parser reads it: what a browser would show."""
    parser = _Text()
    parser.feed(markup)
    parser.close()
    return norm(' '.join(parser.parts))


def walk(value, path=''):
    """(path, leaf) for every string and number, and (path, key) for every key."""
    if isinstance(value, dict):
        for key, child in value.items():
            yield path + '/' + str(key) + '#key', str(key)
            yield from walk(child, path + '/' + str(key))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from walk(child, f'{path}[{index}]')
    elif value is not None and not isinstance(value, bool):
        yield path, value


def needs_escape(value):
    for path, leaf in walk(value):
        text = str(leaf)
        if any(char in text for char in '&<>'):
            return True
        if text.startswith(('http://', 'https://', 'doi:')) and any(char in text for char in '"\''):
            return True
    return False


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def items_of(renderer, record):
    return [(item['key'], item['value']) for group in renderer.categorize_data(record).values() for item in group]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', required=True)
    parser.add_argument('records', nargs='*')
    args = parser.parse_args()
    source = subprocess.run(['git', 'show', f'{args.base}:{RENDERER}'], capture_output=True, check=True).stdout
    with tempfile.TemporaryDirectory() as scratch:
        old_path = Path(scratch) / 'renderer_at_base.py'
        old_path.write_bytes(source)
        old = load(old_path, 'renderer_at_base').HumanReadableRenderer()
    new = load(Path(RENDERER), 'renderer_in_tree').HumanReadableRenderer()
    paths = sorted({path for pattern in (args.records or DEFAULT) for path in glob.glob(pattern, recursive=True)})
    totals, problems = Counter(), {}

    def problem(kind, where):
        totals[kind] += 1
        problems.setdefault(kind, [])
        if len(problems[kind]) < 10:
            problems[kind].append(where)

    if not paths:
        problem('no_files', 'the patterns match no file')
    for path in paths:
        try:
            record = yaml.safe_load(Path(path).read_text(encoding='utf-8'))
        except (yaml.YAMLError, UnicodeDecodeError, OSError):
            problem('unreadable', path)
            continue
        if not isinstance(record, dict):
            problem('not_a_mapping', path)
            continue
        try:
            items, old_items = items_of(new, record), items_of(old, record)
        except Exception as error:  # a record on which a renderer stops is counted, not hidden
            problem('categorize_raised_' + type(error).__name__, path)
            continue
        if [key for key, _ in items] != [key for key, _ in old_items]:
            problem('different_items', path)
            continue
        totals['records'] += 1
        for position, (key, value) in enumerate(items):
            where = f'{path}::{key}[{position}]'
            totals['items'] += 1
            try:
                before, after = old.format_item(key, value), new.format_item(key, value)
            except Exception as error:
                problem('format_raised_' + type(error).__name__, where)
                continue
            special = needs_escape({key: value})
            totals['items_with_a_character_to_escape'] += special
            if before != after:
                totals['items_changed'] += 1
                if not special:
                    problem('changed_without_a_character_to_escape', where)
            text_before, text_after = text_of(before), text_of(after)
            reads_as_markup = any(MARKUP_LIKE.search(str(leaf)) for _, leaf in walk({key: value}))
            if not reads_as_markup and text_before != text_after:
                problem('text_differs', where)
            for leaf_path, leaf in walk(value):
                is_key = leaf_path.endswith('#key')
                text = norm(new._humanize_key(leaf) if is_key else leaf)
                totals['labels' if is_key else 'values'] += 1
                times_before, times_after = text_before.count(text), text_after.count(text)
                if times_after < times_before:  # by occurrence, so that a value held twice is seen twice
                    problem('label_lost' if is_key else 'value_lost', where + leaf_path)
                elif times_after > times_before:
                    totals['labels_recovered' if is_key else 'values_recovered'] += 1
                elif not times_after:
                    totals['labels_absent_both' if is_key else 'values_absent_both'] += 1
        # the whole page: the title and the item labels
        try:
            page_before = DATE_LINE.sub('', old.render_to_html(record, 'Example title'))
            page_after = DATE_LINE.sub('', new.render_to_html(record, 'Example title'))
        except Exception as error:
            problem('page_raised_' + type(error).__name__, path)
            continue
        totals['pages'] += 1
        totals['pages_changed'] += page_before != page_after
        if page_before != page_after and not needs_escape(record):
            problem('page_changed_without_a_character_to_escape', path)
        if not any(MARKUP_LIKE.search(str(leaf)) for _, leaf in walk(record)) and text_of(page_before) != text_of(page_after):
            problem('page_text_differs', path)
    bad = list(problems)  # every kind of problem fails, a record on which a renderer stops included
    print(json.dumps({'base': args.base, 'files': len(paths), 'totals': dict(totals), 'problems': problems}, indent=1))
    return 1 if bad else 0


if __name__ == '__main__':
    raise SystemExit(main())
