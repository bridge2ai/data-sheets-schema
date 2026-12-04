#!/usr/bin/env python3
"""List record values that a release datasheet page does not show (issue 6502), 2026-12-01.

Purpose: the Funders table of the five release pages showed "-" for values the records hold.
This asks the same question of every slot: for each string or number leaf of a canonical
full record, is its text on the rendered page? It reports, per project and top-level slot,
how many leaves are missing from the page text, with examples. It judges nothing: a missing
value may be shown in another form (a boolean as a word, an enum as a label).
Inputs: repository root (cwd); the five flat pages under data/d4d_html/concatenated/
claudecode_release/ and the full records they name in their "Run label" row; --pages DIR to
read pages from another directory (for example a fresh render).
It also checks the shape of every table on the page: no row may have more or fewer cells
than its table's header, and tags must balance inside each table. With
--compare-with-render it renders each record again and reports whether the page's copy
under its run label equals that render, apart from the line "Generated on ...".
Outputs: JSON on stdout. Writes nothing.
Serves: issue 6502. Date: 2026-12-01.
"""
import argparse
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import tempfile

import yaml

PROJECTS = ('AI_READI', 'CHORUS', 'CM4AI', 'VOICE', 'VOICE_PEDIATRIC')
RELEASE_PAGES = Path('data/d4d_html/concatenated/claudecode_release')
RECORDS = Path('data/d4d_concatenated/claudecode_release')
LABEL = re.compile(r'20\d\d-\d\d-\d\d[a-z]?_[A-Za-z0-9.-]+_rep\d+')
SKIP_KEYS = {'conforms_to_schema', 'conforms_to_class'}


def norm(text):
    return ' '.join(str(text).lower().split())


def page_text(raw):
    raw = re.sub(r'(?is)<(script|style)[^>]*>.*?</\1>', ' ', raw)
    return norm(html.unescape(re.sub(r'<[^>]+>', ' ', raw)))


class Tables(HTMLParser):
    """Counts, for each outermost table, the header cells and the cells of each body row."""

    VOID = {'br', 'hr', 'img', 'input', 'meta', 'link'}

    def __init__(self):
        super().__init__()
        self.stack, self.tables, self.problems = [], 0, []
        self.header, self.row = None, None

    def handle_starttag(self, tag, attrs):
        depth = self.stack.count('table')
        if tag == 'table' and depth == 0:
            self.tables += 1
            self.header = None
        if depth == 1 or (tag == 'table' and depth == 0):
            if tag == 'tr':
                self.row = 0
            elif tag in ('td', 'th') and self.row is not None:
                spans = dict(attrs)
                if 'rowspan' in spans or 'colspan' in spans:
                    self.problems.append(f'table {self.tables}: a spanning cell')
                self.row += 1
        if tag not in self.VOID:
            self.stack.append(tag)

    def handle_endtag(self, tag):
        if tag in self.VOID:
            return
        if not self.stack or self.stack[-1] != tag:
            if 'table' in self.stack:
                self.problems.append(f'table {self.tables}: unbalanced </{tag}>')
            if tag in self.stack:
                while self.stack and self.stack.pop() != tag:
                    pass
            return
        self.stack.pop()
        if tag == 'tr' and self.stack.count('table') == 1 and self.row is not None:
            if self.header is None:
                self.header = self.row
            elif self.row != self.header:
                self.problems.append(f'table {self.tables}: a row of {self.row} cells under a header of {self.header}')
            self.row = None


def table_shapes(raw):
    parser = Tables()
    parser.feed(raw)
    parser.close()
    return {'tables': parser.tables, 'problems': parser.problems[:10]}


GENERATED = re.compile(r'^\s*Generated on .*$', re.M)


def equals_fresh_render(project, label):
    """Whether the committed page under the run label equals a render made now, apart from its date line."""
    from data_sheets_schema.rendering.human_readable_renderer import render_yaml_file
    committed = (RELEASE_PAGES / label / f'{project}_d4d.html').read_text(encoding='utf-8')
    with tempfile.TemporaryDirectory() as scratch:
        target = Path(scratch) / f'{project}_d4d.html'
        render_yaml_file(str(RECORDS / label / f'{project}_d4d.yaml'), str(target))
        fresh = target.read_text(encoding='utf-8')
    return GENERATED.sub('', committed) == GENERATED.sub('', fresh) and len(GENERATED.findall(committed)) == 1


def leaves(value, path=''):
    if isinstance(value, dict):
        for key, child in value.items():
            if key in SKIP_KEYS:
                continue
            yield from leaves(child, f'{path}.{key}' if path else key)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from leaves(child, f'{path}[{index}]')
    elif isinstance(value, bool) or value is None:
        return
    else:
        yield path, value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pages', type=Path, default=RELEASE_PAGES)
    parser.add_argument('--compare-with-render', action='store_true',
                        help='also render each record again and compare with the committed page under its run label')
    parser.add_argument('--examples', type=int, default=0,
                        help='how many absent values to print per slot (record text; default: none)')
    args = parser.parse_args()
    out = {}
    for project in PROJECTS:
        raw = (args.pages / f'{project}_d4d.html').read_text(encoding='utf-8')
        labels = set(LABEL.findall(raw))
        if len(labels) != 1:
            raise SystemExit(f'{project}: expected one run label on the page, found {sorted(labels)}')
        label = labels.pop()
        record = yaml.safe_load((RECORDS / label / f'{project}_d4d.yaml').read_text(encoding='utf-8'))
        text = page_text(raw)
        total, missing, by_slot = 0, 0, {}
        for path, value in leaves(record):
            total += 1
            if norm(value) in text:
                continue
            missing += 1
            slot = re.split(r'[.\[]', path, maxsplit=1)[0]
            entry = by_slot.setdefault(slot, {'missing': 0, 'examples': []})
            entry['missing'] += 1
            if len(entry['examples']) < args.examples:
                entry['examples'].append({'path': path, 'value': str(value)[:120]})
        out[project] = {'label': label, 'leaves': total, 'missing': missing,
                        'by_slot': dict(sorted(by_slot.items(), key=lambda kv: -kv[1]['missing'])),
                        'table_shapes': table_shapes(raw)}
        if args.compare_with_render:
            out[project]['label_copy_equals_fresh_render'] = equals_fresh_render(project, label)
    print(json.dumps(out, indent=1))


if __name__ == '__main__':
    main()
