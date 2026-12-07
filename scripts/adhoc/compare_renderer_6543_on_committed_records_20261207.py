#!/usr/bin/env python3
"""Compare the page renderer at a base commit with the working tree's on committed records (issue 6543), 2026-12-07.

Purpose: issue 6543 changes two things in the datasheet page renderer: a value that starts with an
  address and continues with text links only the address, and a list the distribution table cannot
  hold is shown as a list. On every committed record this renders each page and each item with the
  renderer at --base (read from git) and with the working tree's, and checks:
  - the text of every page, as an HTML parser reads it, is the same before and after;
  - an item whose markup changed holds a string that starts with http://, https:// or doi: and
    holds white space, or is a list the base renderer showed as a distribution table;
  - no link target on any page holds white space after the change (counted before and after).
Inputs: repository root (cwd), whose src/ it imports the package from; --base REF (required);
  record paths or globs (default: every full, core and curated record under data/d4d_concatenated,
  the set issue 6543 counted).
Outputs: JSON on stdout with totals and the first cases of each problem. Exit 0 when the text of
  every page is unchanged, every changed item is of an expected kind and no link target holds
  white space after; 1 otherwise. Writes nothing in the repository: the base renderer is loaded
  from a temporary file that is removed afterwards.
Serves: issue 6543 (follow-up to the review of pull request 6531).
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
sys.path.insert(0, 'src')  # both renderers import their helpers from this tree's package
RENDERER = 'src/data_sheets_schema/rendering/human_readable_renderer.py'
DEFAULT = ('data/d4d_concatenated/**/*_d4d.yaml', 'data/d4d_concatenated/**/*_d4d_core.yaml',
           'data/d4d_concatenated/curated/*_curated.yaml')
DATE_LINE = re.compile(r'Generated on [0-9 :\-]+ using')
HREF = re.compile(r'href="([^"]*)"')


class _Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)


def text_of(markup):
    """The text of some markup as an HTML parser reads it, neighbouring text joined as it is."""
    parser = _Text()
    parser.feed(markup)
    parser.close()
    return ''.join(parser.parts)


def spaced_targets(markup):
    import html
    return sum(1 for target in HREF.findall(markup) if re.search(r'\s', html.unescape(target)))


def strings(value):
    if isinstance(value, dict):
        for child in value.values():
            yield from strings(child)
    elif isinstance(value, list):
        for child in value:
            yield from strings(child)
    elif isinstance(value, str):
        yield value


def lists(value):
    if isinstance(value, dict):
        for child in value.values():
            yield from lists(child)
    elif isinstance(value, list):
        yield value
        for child in value:
            yield from lists(child)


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
        if len(problems.setdefault(kind, [])) < 10:
            problems[kind].append(where)

    if not paths:
        problem('no_files', 'the patterns match no file')
    linked_with_text = set()
    for path in paths:
        try:
            record = yaml.safe_load(Path(path).read_text(encoding='utf-8'))
        except (yaml.YAMLError, UnicodeDecodeError, OSError):
            problem('unreadable', path)
            continue
        if not isinstance(record, dict):
            problem('not_a_mapping', path)
            continue
        totals['records'] += 1
        for position, (key, value) in enumerate(items_of(new, record)):
            where = f'{path}::{key}[{position}]'
            totals['items'] += 1
            before, after = old.format_item(key, value), new.format_item(key, value)
            if before == after:
                continue
            totals['items_changed'] += 1
            address_with_text = [s for s in strings(value)
                                 if s.startswith(('http://', 'https://', 'doi:')) and re.search(r'\s', s)]
            table = [lst for lst in lists(value) if old._is_distribution_data(lst)]
            if address_with_text:
                totals['items_changed_address_with_text'] += 1
                linked_with_text.update((path, s) for s in address_with_text)
            elif table:
                totals['items_changed_distribution_list'] += 1
            else:
                problem('changed_without_an_expected_value', where)
        page_before = DATE_LINE.sub('', old.render_to_html(record, 'Example title'))
        page_after = DATE_LINE.sub('', new.render_to_html(record, 'Example title'))
        totals['pages'] += 1
        totals['pages_changed'] += page_before != page_after
        if text_of(page_before) != text_of(page_after):
            problem('page_text_differs', path)
        totals['link_targets_with_white_space_before'] += spaced_targets(page_before)
        after_count = spaced_targets(page_after)
        totals['link_targets_with_white_space_after'] += after_count
        if after_count:
            problem('link_target_with_white_space_after', path)
    totals['distinct_record_values_linked_by_address_only'] = len(linked_with_text)
    totals['records_with_such_values'] = len({path for path, _ in linked_with_text})
    print(json.dumps({'base': args.base, 'totals': dict(sorted(totals.items())), 'problems': problems}, indent=1))
    return 1 if problems else 0


if __name__ == '__main__':
    sys.exit(main())
