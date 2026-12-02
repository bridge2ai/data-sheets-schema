#!/usr/bin/env python3
"""Verify the selection-record notes on the five release datasheet pages (issue 6499), 2026-12-01.

Purpose: read-only evidence for the change that adds the notes. For each of the five
flat pages it checks that the page carries exactly one note; that with the note removed
the page is byte-identical to its per-label copy and to the page at --base; that the
note holds one link, to the selection record on main, and is well formed; that the
record's path exists at --base, at HEAD and in the working tree; and that the page still
shows exactly one run label, both to page_label() of
scripts/adhoc/render_release_evaluation_pages_20261130.py and to a plain-text grep for a
release label (WATCHER, the pattern the lead's site watcher, kept outside the repository,
uses). Placement is checked with the link script's own expected bytes: the note must sit
directly after the page header.
Added after reviews 2 and 3 of PR 6501 (issue 6503):
- The whole page is parsed with and without the note. The note may change neither what
  fails to balance nor the elements left open, and the page's one link to the record must
  be in the body, inside the note's aside and paragraph. This checks the link's ancestors
  in the parsed page, not what a browser displays.
- The page's run label must be the one the selection record names for the project: the
  first phrase "series `<label>`" in the record plus the replicate in the project's table
  row. A project fails when two rows of that form name it, or when the number of table
  rows that begin with it and have a replicate in their second cell, in any form, is not one.
- The link script's address must equal the address written here (RECORD_URL).
- The checks read the working tree. checked_files_unchanged_from_head says whether the
  pages, their copies, the record and the three scripts read here are as committed at the
  commit printed as head: git status must succeed and list nothing under them, and the
  bytes of each file read must equal its blob at HEAD. It is required unless
  --allow-uncommitted is given.
Added with the pages' re-render for issue 6502: once the pages are rendered again, no ref
holds them without their notes. --rendered-after-base then leaves out the comparison of a
page without its note with the base page (the value is null in the output); the page
without its note must still equal its per-label copy.
Inputs: the five pages and their per-label copies under data/d4d_html/concatenated/
claudecode_release/; notes/release_series_2026-11-25/CANONICAL_SELECTION.md; --base, a
git ref holding the pages before the notes (required); --project for one page;
--allow-uncommitted for a run before committing; --rendered-after-base as above. Run from
the repository root.
Outputs: JSON on stdout; exit 0 when every check passes, 1 otherwise, 2 on a usage error.
Writes nothing.
Serves: issues 6499 and 6503. Date: 2026-12-01.
"""
import argparse
import importlib.util
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True
RECORD_PATH = 'notes/release_series_2026-11-25/CANONICAL_SELECTION.md'
RECORD_URL = f'https://github.com/bridge2ai/data-sheets-schema/blob/main/{RECORD_PATH}'
LINK_SCRIPT = 'scripts/adhoc/link_selection_record_from_release_pages_6499_20261201.py'
RENDER_SCRIPT = 'scripts/adhoc/render_release_evaluation_pages_20261130.py'
WATCHER = re.compile(r'2026-11-2[0-9][a-z]*_[A-Za-z0-9.-]*_rep[0-9]')
SERIES = re.compile(r'series\s+`(20\d\d-\d\d-\d\d[a-z]?_[A-Za-z0-9.-]+)`')
TABLE_ROW = re.compile(r'^\| ([A-Z][A-Z0-9_]*) \| `(20\d\d-\d\d-\d\d[a-z]?)_…_rep(\d)` \|', re.M)
REPLICATE_ROW = re.compile(r'^\|[ \t*]*([A-Z][A-Z0-9_]*)[ \t*]*\|[^|\n]*rep\d', re.M)
VOID = {'br', 'hr', 'img', 'meta', 'link', 'input'}


def load(relative, name):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Block(HTMLParser):
    """The open-element stack, what does not balance, and where each link to one address sits."""

    def __init__(self, address=None):
        super().__init__()
        self.address, self.hrefs, self.stack, self.errors, self.link_ancestors = address, [], [], [], []

    def handle_starttag(self, tag, attrs):
        if tag == 'a':
            hrefs = [value for key, value in attrs if key == 'href']
            self.hrefs.extend(hrefs)
            if self.address in hrefs:
                self.link_ancestors.append(list(self.stack))
        if tag not in VOID:
            self.stack.append(tag)

    def handle_endtag(self, tag):
        if self.stack and self.stack[-1] == tag:
            self.stack.pop()
        else:
            self.errors.append(f'unbalanced </{tag}>')


def parse(data, address=None):
    checker = Block(address)
    checker.feed(data.decode('utf-8'))
    checker.close()
    return checker


def selected_labels(record_text):
    """Project -> full run label: the record's first "series `<label>`" plus each row's replicate.

    A project is left out, so that its checks fail, when two rows of the table's form name
    it, or when it does not begin exactly one row that has a replicate in its second cell."""
    series = SERIES.search(record_text)
    if not series:
        return {}
    rows = TABLE_ROW.findall(record_text)
    names = [project for project, _, _ in rows]
    loose = REPLICATE_ROW.findall(record_text)
    return {project: f'{series.group(1)}_rep{replicate}' for project, prefix, replicate in rows
            if names.count(project) == 1 and loose.count(project) == 1
            and series.group(1).startswith(prefix + '_')}


def git(*args):
    return subprocess.run(['git', '-C', str(ROOT), *args], capture_output=True, check=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', required=True, help='a git ref holding the pages before the notes')
    parser.add_argument('--project')
    parser.add_argument('--allow-uncommitted', action='store_true',
                        help='do not require the checked files to be as committed at HEAD')
    parser.add_argument('--rendered-after-base', action='store_true',
                        help='the pages were rendered again after --base: do not compare a page '
                             'without its note with the base page')
    args = parser.parse_args()
    if Path.cwd().resolve() != ROOT:
        parser.error('run from the repository root, as page_label() reads a relative path')
    mark = load(LINK_SCRIPT, 'mark6499')
    render = load(RENDER_SCRIPT, 'render6484')
    projects = [args.project] if args.project else list(mark.PROJECTS)
    if not set(projects) <= set(mark.PROJECTS):
        parser.error(f'unknown project {args.project}')
    block = mark.note()
    checker = parse(block)
    record_file = ROOT / RECORD_PATH
    selected = selected_labels(record_file.read_text(encoding='utf-8')) if record_file.is_file() else {}
    scripts = [str(Path(__file__).resolve().relative_to(ROOT)), LINK_SCRIPT, RENDER_SCRIPT]
    status = git('status', '--porcelain', '--', mark.RELEASE, RECORD_PATH, *scripts)
    differing = status.stdout.decode().splitlines() if status.returncode == 0 else ['git status failed']
    read_here = [RECORD_PATH, *scripts]
    for project in projects:
        read_here.append(f'{mark.RELEASE}/{project}_d4d.html')
        read_here.extend(str(path.relative_to(ROOT))
                         for path in sorted((ROOT / mark.RELEASE).glob(f'*_rep[0-9]/{project}_d4d.html')))
    for relative in read_here:
        committed = git('show', f'HEAD:{relative}')
        current = (ROOT / relative).read_bytes() if (ROOT / relative).is_file() else None
        if committed.returncode != 0 or committed.stdout != current:
            differing.append(f'bytes differ from HEAD: {relative}')
    results = {
        'base': git('rev-parse', args.base).stdout.decode().strip(),
        'head': git('rev-parse', 'HEAD').stdout.decode().strip(),
        'checked_files_unchanged_from_head': not differing,
        'checked_files_differing_from_head': differing,
        'options': {'allow_uncommitted': args.allow_uncommitted, 'rendered_after_base': args.rendered_after_base},
        'link_script_address_is_the_record_on_main': mark.RECORD_URL == RECORD_URL,
        'note_hrefs': checker.hrefs,
        'note_well_formed': not checker.errors and not checker.stack,
        'note_has_no_label': not render.LABEL.search(block.decode()) and not WATCHER.search(block.decode()),
        'record_exists_at_base': git('cat-file', '-e', f'{args.base}:{RECORD_PATH}').returncode == 0,
        'record_exists_at_head': git('cat-file', '-e', f'HEAD:{RECORD_PATH}').returncode == 0,
        'record_exists_in_working_tree': record_file.is_file(),
        'selection_table_names_every_project_once': set(mark.PROJECTS) <= set(selected),
        'pages': {},
    }
    ok = (results['link_script_address_is_the_record_on_main'] and results['note_hrefs'] == [RECORD_URL]
          and results['note_well_formed'] and results['note_has_no_label'] and results['record_exists_at_base']
          and results['record_exists_at_head'] and results['record_exists_in_working_tree']
          and results['selection_table_names_every_project_once']
          and (results['checked_files_unchanged_from_head'] or args.allow_uncommitted))
    release = ROOT / mark.RELEASE
    for project in projects:
        relative = f'{mark.RELEASE}/{project}_d4d.html'
        page = (ROOT / relative).read_bytes()
        copies = sorted(release.glob(f'*_rep[0-9]/{project}_d4d.html'))
        without = page.replace(block, b'', 1)
        base = git('show', f'{args.base}:{relative}').stdout
        try:
            label, label_error = render.page_label(project), None
        except SystemExit as error:
            label, label_error = None, str(error)
        watcher = sorted(set(WATCHER.findall(page.decode('utf-8'))))
        try:
            placed = mark.START in page and mark.expected_bytes(page) == page
        except ValueError:
            placed = False
        whole, bare = parse(page, RECORD_URL), parse(without, RECORD_URL)
        ancestors = whole.link_ancestors[0] if len(whole.link_ancestors) == 1 else []
        row = {
            'one_note_after_header': placed and page.count(block) == 1,
            'per_label_copies': [str(path.relative_to(ROOT)) for path in copies],
            'without_note_equals_per_label_copy': len(copies) == 1 and without == copies[0].read_bytes(),
            'without_note_equals_base': None if args.rendered_after_base else bool(base) and without == base,
            'page_label': label,
            'page_label_error': label_error,
            'page_shows_one_run_label': label is not None and watcher == [label],
            'page_label_matches_copy_directory': label is not None and len(copies) == 1 and copies[0].parent.name == label,
            'selection_table_label': selected.get(project),
            'page_label_matches_selection_table': label is not None and selected.get(project) == label,
            'watcher_labels': watcher,
            'bytes_added': len(page) - len(without),
            'record_links_on_page': len(whole.link_ancestors),
            'record_links_without_note': len(bare.link_ancestors),
            'one_record_link_on_page': len(whole.link_ancestors) == 1,
            'no_record_link_without_note': not bare.link_ancestors,
            'record_link_ancestors': ancestors,
            'record_link_in_body_inside_the_note': ('body' in ancestors and 'head' not in ancestors
                                                    and ancestors[-2:] == ['aside', 'p']),
            'note_changes_no_parse_result': whole.errors == bare.errors and whole.stack == bare.stack,
        }
        if args.rendered_after_base:
            row_base_ok = row['without_note_equals_base'] is None
        else:
            row_base_ok = row['without_note_equals_base'] is True
        row['ok'] = row_base_ok and all(row[key] is True for key in (
            'one_note_after_header', 'without_note_equals_per_label_copy',
            'page_shows_one_run_label', 'page_label_matches_copy_directory', 'page_label_matches_selection_table',
            'one_record_link_on_page', 'no_record_link_without_note', 'record_link_in_body_inside_the_note',
            'note_changes_no_parse_result'))
        ok = ok and row['ok']
        results['pages'][project] = row
    results['ok'] = ok
    print(json.dumps(results, indent=2, ensure_ascii=False))
    return 0 if ok else 1


if __name__ == '__main__':
    raise SystemExit(main())
