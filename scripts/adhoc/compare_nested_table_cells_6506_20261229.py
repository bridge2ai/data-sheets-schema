#!/usr/bin/env python3
"""Compare the page renderer before and after the nested table cells fix on committed records (issue 6506 item 1), 2026-12-29.

Purpose: a cell of the generic table whose value holds a mapping or a list was printed as Python text and is now
  laid out. On every record named, this renders each item of the page with the renderer at --base (read from git)
  and with the working tree's, and checks:
  - nothing but such cells changed: with the base's text put back in those cells, the new markup of every item
    equals the base's, byte for byte;
  - a changed cell shows all it holds and no more, and under the right label: its markup is read back into labelled
    fields, entries and texts, which must equal those of the cell's value exactly, order and nesting included. Fields
    that hold nothing (null, blank text, an empty list or mapping) are left out, and counted;
  - a changed cell's tags balance.
  With --pages it also checks each record's page under its run label, byte for byte apart from the line "Generated on":
  - the page in the working tree equals a render made now;
  - the page at --base equals a render made now with the base's text put back in those cells, apart from the <style>
    block that the new template adds;
  - the page of the same name one folder up, which shows this record on the site, is that page with one passage added
    (its selection note), the same as at --base and in the same place. This includes the line "Generated on". So name
    the records that the site shows.
What it cannot see: how a browser shows the markup (measure_page_tables_6506_20261229.py; the tests pin the block).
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


class Tree(HTMLParser):
    """The elements and texts of a piece of markup, as [tag, attributes, children] and strings."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = ['root', {}, []]
        self.path, self.balanced = [self.root], True

    def handle_starttag(self, tag, attrs):
        node = [tag, dict(attrs), []]
        self.path[-1][2].append(node)
        if tag != 'br':
            self.path.append(node)

    def handle_endtag(self, tag):
        if len(self.path) < 2 or self.path.pop()[0] != tag:
            self.balanced = False

    def handle_data(self, data):
        self.path[-1][2].append(data)


def text_of(node):
    return node if isinstance(node, str) else ''.join(text_of(child) for child in node[2])


def read(children):
    """What a cell's markup says: a mapping as ('fields', [(label, value)]), a list as ('entries', [value]), or a text."""
    if children and all(not isinstance(child, str) and child[0] == 'div' for child in children):
        fields = []
        for _, _, inner in children:
            if not inner or isinstance(inner[0], str) or inner[0][0] != 'strong':
                return ('unlabelled line',)
            label, rest = text_of(inner[0]), inner[1:]
            if not label.endswith(':') or not rest or not isinstance(rest[0], str) or not rest[0].startswith(' '):
                return ('label not set off',)
            rest = ([rest[0][1:]] if len(rest[0]) > 1 else []) + rest[1:]
            fields.append((label[:-1], read(rest)))
        return ('fields', fields)
    if len(children) == 1 and not isinstance(children[0], str) and children[0][0] == 'ul':
        items = children[0][2]
        if any(isinstance(item, str) or item[0] != 'li' for item in items):
            return ('not an item',)
        return ('entries', [read(item[2]) for item in items])
    if any(not isinstance(child, str) and child[0] != 'a' for child in children):
        return ('unexpected element',)
    return ''.join(text_of(child) for child in children)


def nothing_inside(value):
    if value is None or (isinstance(value, str) and not value.strip()):
        return True
    children = value.values() if isinstance(value, dict) else value if isinstance(value, list) else None
    return children is not None and all(nothing_inside(child) for child in children)


def expected(value, label, dropped):
    """What a cell's markup has to say of a value: read()'s form, written from the value alone."""
    if isinstance(value, dict):
        dropped[0] += sum(nothing_inside(child) for child in value.values())
        return ('fields', [(label(key), expected(child, label, dropped)) for key, child in value.items()
                           if not nothing_inside(child)])
    if isinstance(value, list):
        dropped[0] += sum(nothing_inside(child) for child in value)
        kept = [child for child in value if not nothing_inside(child)]
        if any(isinstance(child, (dict, list)) or ',' in str(child) for child in kept):
            return ('entries', [expected(child, label, dropped) for child in kept])
        return ', '.join(str(child) for child in kept)
    return str(value)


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


def render(path, module, renderer):
    """A record's page as render_yaml_file writes it with the given renderer class, without its date line."""
    original = module.HumanReadableRenderer
    module.HumanReadableRenderer = renderer
    try:
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'page.html'
            module.render_yaml_file(str(path), str(target))
            return DATE_LINE.sub('', target.read_text(encoding='utf-8'))
    finally:
        module.HumanReadableRenderer = original


def added(whole, part):
    """What stands before the one passage that whole has and part has not, without the style block, and the passage."""
    size = len(whole) - len(part)
    start = next((i for i, (a, b) in enumerate(zip(whole, part)) if a != b), len(part))
    if size > 0 and whole[:start] + whole[start + size:] == part:
        return STYLE.sub('', whole[:start]), whole[start:start + size]
    return None


def page_problems(name, base, module, put_back_class):
    """What is wrong with a record's page in the working tree and at the base."""
    path = Path(name)
    page = Path('data/d4d_html/concatenated') / path.parent.parent.name / path.parent.name / (path.stem + '.html')
    shown = page.parent.parent / page.name
    committed, shown_before = (subprocess.run(['git', 'show', f'{base}:{p}'], capture_output=True, text=True)
                               for p in (page, shown))
    if committed.returncode or shown_before.returncode or not page.is_file() or not shown.is_file():
        return ['no page at the base or in the working tree']
    found = []
    note = added(shown.read_text(encoding='utf-8'), page.read_text(encoding='utf-8'))
    if note is None or note != added(shown_before.stdout, committed.stdout):
        found.append('the page that the site shows is not this page with the note it had')
    if DATE_LINE.sub('', page.read_text(encoding='utf-8')) != render(path, module, module.HumanReadableRenderer):
        found.append('the page in the working tree is not a render made now')
    rendered = render(path, module, put_back_class)
    if len(STYLE.findall(rendered)) != 1 or STYLE.search(committed.stdout):
        found.append('the style block is not where it was expected')
    if STYLE.sub('', rendered) != DATE_LINE.sub('', committed.stdout):
        found.append('the page differs from the base outside the nested cells')
    return found


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--base', required=True)
    parser.add_argument('--list-records', action='store_true')
    parser.add_argument('--pages', action='store_true')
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
                    tree, dropped = Tree(), [0]
                    tree.feed(new._format_table_cell(cell, key=column))
                    tree.close()
                    wanted = expected(cell, lambda k: str(new._humanize_key(k)), dropped)
                    totals['empty_fields_left_out'] += dropped[0]
                    if not tree.balanced or len(tree.path) != 1:
                        problems.append([name, str(key), str(column), 'tags do not balance'])
                    box = tree.root[2]
                    if len(box) != 1 or isinstance(box[0], str) or box[0][:2] != ['div', {'class': 'nested-cell'}]:
                        if not (nothing_inside(cell) and not box):
                            problems.append([name, str(key), str(column), 'not one nested cell'])
                    elif read(box[0][2]) != wanted:
                        problems.append([name, str(key), str(column), 'the markup does not say what the value holds'])
        if args.pages:
            found = page_problems(name, args.base, after_module, PutBack)
            totals['pages_compared'] += 1
            totals['pages_as_expected'] += not found
            problems.extend([name, None, None, why] for why in found)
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
