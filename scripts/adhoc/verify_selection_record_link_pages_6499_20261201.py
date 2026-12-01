#!/usr/bin/env python3
"""Verify the selection-record notes on the five release datasheet pages (issue 6499), 2026-12-01.

Purpose: read-only evidence for the change that adds the notes. For each of the five
flat pages it checks that the page carries exactly one note; that with the note removed
the page is byte-identical to its per-label copy and to the page at --base; that the
note holds one link, to the selection record on main, and is well formed; that the
record's path exists at --base; and that the page still shows exactly one run label,
both to page_label() of scripts/adhoc/render_release_evaluation_pages_20261130.py and to
a plain-text grep for a release label (WATCHER, the pattern the lead's site watcher, kept
outside the repository, uses). Placement is checked with the link script's own expected
bytes: the note must sit directly after the page header.
Inputs: the five pages and their per-label copies under data/d4d_html/concatenated/
claudecode_release/; --base, a git ref holding the pages before the notes (required);
--project for one page. Run from the repository root.
Outputs: JSON on stdout; exit 0 when every check passes, 1 otherwise. Writes nothing.
Serves: issue 6499. Date: 2026-12-01.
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
WATCHER = re.compile(r'2026-11-2[0-9][a-z]*_[A-Za-z0-9.-]*_rep[0-9]')
VOID = {'br', 'hr', 'img', 'meta', 'link', 'input'}


def load(relative, name):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Block(HTMLParser):
    def __init__(self):
        super().__init__()
        self.hrefs, self.stack, self.errors = [], [], []

    def handle_starttag(self, tag, attrs):
        if tag == 'a':
            self.hrefs.extend(value for key, value in attrs if key == 'href')
        if tag not in VOID:
            self.stack.append(tag)

    def handle_endtag(self, tag):
        if self.stack and self.stack[-1] == tag:
            self.stack.pop()
        else:
            self.errors.append(f'unbalanced </{tag}>')


def git(*args):
    return subprocess.run(['git', '-C', str(ROOT), *args], capture_output=True, check=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', required=True, help='a git ref holding the pages before the notes')
    parser.add_argument('--project')
    args = parser.parse_args()
    if Path.cwd().resolve() != ROOT:
        parser.error('run from the repository root, as page_label() reads a relative path')
    mark = load('scripts/adhoc/link_selection_record_from_release_pages_6499_20261201.py', 'mark6499')
    render = load('scripts/adhoc/render_release_evaluation_pages_20261130.py', 'render6484')
    projects = [args.project] if args.project else list(mark.PROJECTS)
    if not set(projects) <= set(mark.PROJECTS):
        parser.error(f'unknown project {args.project}')
    block = mark.note()
    checker = Block()
    checker.feed(block.decode('utf-8'))
    checker.close()
    record_path = mark.RECORD_URL.split('/blob/main/', 1)[1]
    results = {
        'base': git('rev-parse', args.base).stdout.decode().strip(),
        'note_hrefs': checker.hrefs,
        'note_well_formed': not checker.errors and not checker.stack,
        'note_has_no_label': not render.LABEL.search(block.decode()) and not WATCHER.search(block.decode()),
        'record_exists_at_base': git('cat-file', '-e', f'{args.base}:{record_path}').returncode == 0,
        'pages': {},
    }
    ok = (results['note_hrefs'] == [mark.RECORD_URL] and results['note_well_formed']
          and results['note_has_no_label'] and results['record_exists_at_base'])
    release = ROOT / mark.RELEASE
    for project in projects:
        relative = f'{mark.RELEASE}/{project}_d4d.html'
        page = (ROOT / relative).read_bytes()
        copies = sorted(release.glob(f'*_rep[0-9]/{project}_d4d.html'))
        without = page.replace(block, b'', 1)
        base = git('show', f'{args.base}:{relative}').stdout
        label = render.page_label(project)
        watcher = sorted(set(WATCHER.findall(page.decode('utf-8'))))
        try:
            placed = mark.START in page and mark.expected_bytes(page) == page
        except ValueError:
            placed = False
        row = {
            'one_note_after_header': placed and page.count(block) == 1,
            'per_label_copies': [str(path.relative_to(ROOT)) for path in copies],
            'without_note_equals_per_label_copy': len(copies) == 1 and without == copies[0].read_bytes(),
            'without_note_equals_base': bool(base) and without == base,
            'page_label': label,
            'page_label_matches_copy_directory': len(copies) == 1 and copies[0].parent.name == label,
            'watcher_labels': watcher,
            'bytes_added': len(page) - len(without),
        }
        row['ok'] = (row['one_note_after_header'] and row['without_note_equals_per_label_copy'] and row['without_note_equals_base']
                     and row['page_label_matches_copy_directory'] and watcher == [label])
        ok = ok and row['ok']
        results['pages'][project] = row
    results['ok'] = ok
    print(json.dumps(results, indent=2))
    return 0 if ok else 1


if __name__ == '__main__':
    raise SystemExit(main())
