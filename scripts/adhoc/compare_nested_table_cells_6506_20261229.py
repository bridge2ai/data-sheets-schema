#!/usr/bin/env python3
"""Compare the page renderer before and after the nested table cells fix on committed records (issue 6506 item 1), 2026-12-29.

Purpose: a cell of the generic table whose value holds a mapping or a list was printed as Python text and is now
  laid out. On every record named, this renders each item of the page with the renderer at --base (read from git)
  and with the working tree's, and checks:
  - nothing but such cells changed: with the base's text put back in those cells, the new markup of every item
    equals the base's, byte for byte;
  - a changed cell shows all it holds and no more: read in order, its text is the labels and the values of its
    value, apart from the white space, commas and colons between them, and apart from fields that hold nothing (null, blank
    text, an empty list or mapping), which are left out and counted;
  - a changed cell's tags balance.
  With --committed-pages it also takes each record's committed page under its run label at --base, renders the
  record with the working tree's renderer and the base's text put back in those cells, and checks that the two pages
  are equal byte for byte, apart from the line "Generated on" and the <style> block that the new template adds.
Inputs: repository root (cwd), whose src/ it imports the package from; --base REF (required); record paths or
  globs (default: every full, core and curated record under data/d4d_concatenated).
Outputs: JSON on stdout: totals, changed cells by slot and column, records with changed cells, the first problems
  by record, slot and column, and for --list-records the changed cells of each record. No record text is printed.
  Exit 0 when every check holds, 1 otherwise. Writes nothing in the repository: the base renderer is loaded from
  a temporary file that is removed afterwards.
Serves: issue 6506 item 1.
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
STYLE = re.compile(r'    <style>\n.*?    </style>\n', re.DOTALL)
DATE_LINE = re.compile(r'Generated on [0-9 :\-]+ using')
sys.path.insert(0, 'src')  # both renderers import their helpers from this tree's package
RENDERER = 'src/data_sheets_schema/rendering/human_readable_renderer.py'
DEFAULT = ('data/d4d_concatenated/**/*_d4d.yaml', 'data/d4d_concatenated/**/*_d4d_core.yaml',
           'data/d4d_concatenated/curated/*_curated.yaml')


class Cell(HTMLParser):
    """The text of a piece of markup, and whether its tags balance."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.text, self.open, self.balanced = [], [], True

    def handle_starttag(self, tag, attrs):
        if tag != 'br':
            self.open.append(tag)

    def handle_endtag(self, tag):
        if not self.open or self.open.pop() != tag:
            self.balanced = False

    def handle_data(self, data):
        self.text.append(data)


def read(markup):
    parser = Cell()
    parser.feed(markup)
    parser.close()
    return ''.join(parser.text), parser.balanced and not parser.open


def squeeze(text):
    return re.sub(r'[\s,:]+', '', text)


def holds_nothing(value):
    return value is None or value == [] or value == {} or (isinstance(value, str) and not value.strip())


def nothing_inside(value):
    if holds_nothing(value):
        return True
    children = value.values() if isinstance(value, dict) else value if isinstance(value, list) else None
    return children is not None and all(nothing_inside(child) for child in children)


def expected(value, label, dropped):
    """The labels and values of a value in reading order, without the fields that hold nothing."""
    if nothing_inside(value):
        dropped[0] += 1
    elif isinstance(value, dict):
        for key, child in value.items():
            if not nothing_inside(child):
                yield label(key)
            yield from expected(child, label, dropped)
    elif isinstance(value, list):
        for child in value:
            yield from expected(child, label, dropped)
    else:
        yield str(value)


def nested(value):
    children = value.values() if isinstance(value, dict) else value if isinstance(value, list) else ()
    return any(isinstance(child, (dict, list)) for child in children)


def load(text, name):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / f'{name}.py'
        path.write_text(text, encoding='utf-8')
        spec = importlib.util.spec_from_file_location(name, path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    return module


def page_differs(name, base, module, put_back_class):
    """Why a record's committed page at base is not the put-back render, or None."""
    path = Path(name)
    page = Path('data/d4d_html/concatenated') / path.parent.parent.name / path.parent.name / (path.stem + '.html')
    committed = subprocess.run(['git', 'show', f'{base}:{page}'], capture_output=True, text=True)
    if committed.returncode:
        return 'no committed page at the base'
    original = module.HumanReadableRenderer
    module.HumanReadableRenderer = put_back_class
    try:
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'page.html'
            module.render_yaml_file(str(path), str(target))
            rendered = target.read_text(encoding='utf-8')
    finally:
        module.HumanReadableRenderer = original
    if len(STYLE.findall(rendered)) != 1 or STYLE.search(committed.stdout):
        return 'the style block is not where it was expected'
    if DATE_LINE.sub('', STYLE.sub('', rendered)) != DATE_LINE.sub('', committed.stdout):
        return 'the page differs outside the nested cells'
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--base', required=True)
    parser.add_argument('--list-records', action='store_true')
    parser.add_argument('--committed-pages', action='store_true')
    parser.add_argument('records', nargs='*', default=None)
    args = parser.parse_args()
    before = load(subprocess.run(['git', 'show', f'{args.base}:{RENDERER}'], check=True, capture_output=True,
                                 text=True).stdout, 'renderer_before').HumanReadableRenderer
    after_module = load(Path(RENDERER).read_text(encoding='utf-8'), 'renderer_after')
    after = after_module.HumanReadableRenderer
    old, new = before(), after()
    seen = []

    class PutBack(after):
        """The new renderer with the base's text in the cells that changed."""

        def _format_table_cell(self, value, key=None):
            if nested(value):
                seen.append((key, value))
                return old._format_table_cell(value, key=key)
            return super()._format_table_cell(value, key=key)

        # Defining no public method keeps the choice of a table by slot name (_formats_values_itself).

    put_back = PutBack()
    paths = sorted({path for pattern in (args.records or DEFAULT) for path in glob.glob(pattern, recursive=True)})
    totals, by_column, problems, per_record, unreadable = Counter(), Counter(), [], {}, []
    for name in paths:
        try:
            record = yaml.safe_load(Path(name).read_text(encoding='utf-8'))
            sections = new.categorize_data(record)
        except Exception as error:  # a record that does not parse has no page
            unreadable.append([name, type(error).__name__])
            continue
        totals['records'] += 1
        count = Counter()
        for items in sections.values():
            for item in items:
                key, value = item['key'], item['value']
                totals['items'] += 1
                was, now = old.format_item(key, value), new.format_item(key, value)
                seen.clear()
                again = put_back.format_item(key, value)
                cells = list(seen)
                totals['items_changed'] += was != now
                if again != was:
                    problems.append([name, str(key), None, 'the item differs outside the nested cells'])
                if (was != now) != bool(cells):
                    problems.append([name, str(key), None, 'changed without a nested cell, or the reverse'])
                for column, cell in cells:
                    totals['cells_changed'] += 1
                    by_column[f'{key} / {column}'] += 1
                    count[f'{key} / {column}'] += 1
                    text, balanced = read(new._format_table_cell(cell, key=column))
                    dropped = [0]
                    wanted = ''.join(expected(cell, lambda k: str(new._humanize_key(k)), dropped))
                    totals['empty_fields_left_out'] += dropped[0]
                    if squeeze(text) != squeeze(wanted):
                        problems.append([name, str(key), str(column), 'the text is not the labels and values'])
                    if not balanced:
                        problems.append([name, str(key), str(column), 'tags do not balance'])
        if args.committed_pages:
            why = page_differs(name, args.base, after_module, PutBack)
            totals['pages_compared'] += 1
            totals['pages_equal'] += why is None
            if why:
                problems.append([name, None, None, why])
        if count:
            totals['records_with_changed_cells'] += 1
            per_record[name] = dict(count)
    out = {'base': args.base, 'totals': dict(totals), 'changed_cells_by_slot_and_column': dict(by_column.most_common()),
           'unreadable': unreadable, 'problem_count': len(problems), 'problems': problems[:20]}
    if args.list_records:
        out['records'] = per_record
    print(json.dumps(out, indent=1))
    sys.exit(1 if problems or not totals['records'] else 0)


main()
