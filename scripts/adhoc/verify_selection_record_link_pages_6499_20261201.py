#!/usr/bin/env python3
"""Verify the selection-record notes on the five release datasheet pages (issue 6499), 2026-12-01.

Purpose: read-only evidence for the change that adds the notes. For each of the five
flat pages it checks that the page carries exactly one note; that with the note removed
the page is byte-identical to its per-label copy and to the page at --base; that the
note holds one link, to the selection record on main, and is well formed; that the
record's path exists at --base, at HEAD and in the working tree; and that the page still
shows exactly one run label, both to page_label() of
scripts/adhoc/render_release_evaluation_pages_20261130.py and to a plain-text grep for a
release label (WATCHER, the repository's narrower pattern for the 2026-11-2x and 2026-12 release
labels, distinct from page_label()'s broader label pattern; the paragraph of 2026-12-20 says how
it was widened to December labels). Placement is checked with the link script's own expected
bytes: the note must sit directly after the page header.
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
Changed on 2026-12-20, when the VOICE_PEDIATRIC page was rendered again from the record that
PR 7012 made canonical, rep1 of the one-dataset series 2026-12-16q: that page is checked
against notes/release_series_2026-12-16q/CANONICAL_SELECTION.md (RECORD_PATH_16Q, named for
it in RECORD_FOR), the other four against the 2026-11-25 record as before. Each check that
read the record or the note reads each project's own: the record's path at --base, at HEAD
and in the working tree (the record_exists_* values cover both records), the link script's
address for the project (its RECORD_URLS), the note's one link, and the git status and HEAD
comparison (both records). The 2026-12-16q record has no project table, so its label rule is
its own and narrow (selected_label_one_dataset): its title names the project once
("# Canonical selection, <PROJECT>, "), its text says once that the canonical datasheet
"is rep<N> of the series `<label>`", and every table row that begins with a replicate in bold
names that same replicate. After review 1 of PR 7165 (issue 7167) the series that sentence
names must also be the record's own series, the one the record's directory names
(release_series_2026-12-16q gives labels that begin 2026-12-16q_; record_series), as the
table rule ties each row to the 2026-11-25 record's series. Before that, a record edited to
name rep2 of the 2026-11-25c series, with the flat page republished from that series' kept
per-label copy and this page's note, passed. A label read from the 2026-12-16q record counts
for VOICE_PEDIATRIC only, and one read from the 2026-11-25 table for the other four only.
Since PR 7012 that table's VOICE_PEDIATRIC row has a form the table rule does not read, so
before this change the check failed on that page. VOICE_PEDIATRIC now has two per-label
copies, the 2026-11-25c rep2 page kept as history and the new one: its page without the note
is compared with the copy under the label its record names, while each of the other four must
still have exactly one copy. WATCHER, the repository's narrower pattern for the 2026-11-2x and
2026-12 release labels (distinct from page_label()'s broader label pattern), was widened on
2026-12-20 to match December labels (2026-12-DD), which the November pattern cannot see.
Changed on 2026-12-21: wording corrected per issues 7168, 7170 and 7171 (no behaviour change).
Changed on 2026-12-28, when the AI_READI, VOICE and CHORUS pages were rendered again from the
records of the series 2026-12-22b and 2026-12-24a: RECORD_FOR names those series' selection
records for them, so the 2026-11-25 table now serves CM4AI only, and each of the other four pages
is compared with the per-label copy under the label its record names. Two label rules change:
- The one-dataset rule also reads the CHORUS record's sentence, "is **run <N> (rep<N>)** of the
  series `<label>`"; the two numbers must agree.
- The 2026-12-22b record names two projects and has a rule of its own (selected_labels_two_datasets):
  its title names both, its text says once that the datasheets "come from the series `<label>`",
  which must be the record's own series, one list item "- <PROJECT>: rep<N>" names each of the two
  and no other, and every table row that begins with a project and a replicate in bold agrees with
  that item (each project has at least one). Anything else gives no label for either project.
After review 1 of that change (issue 7243): HTML comments in a record are not read; a looser pattern
for each of the two rules (PICK_LOOSE, ITEM_LOOSE, BOLD_PROJECT_ROW_LOOSE) must match as often as
the strict one, so a second list item, project row or "of the series" sentence in one of the forms
they cover (bold, an asterisk or plus bullet, "run N") gives no label, as REPLICATE_ROW does for the
table. Other forms (a numbered item, prose) are not seen. The record that a page's label names must
carry the release runtime's canonical mark in its provenance (record_is_marked_canonical), so a mark
that moved fails whatever the text says. The looser patterns also refuse some right text, for example
a sentence that names a replicate "of the series" of another label, or an item "- VOICE: rep3 was
corrected"; the output then shows no label for the project. Write such a sentence in another form.
Inputs: the five pages and their per-label copies under data/d4d_html/concatenated/
claudecode_release/; the CANONICAL_SELECTION.md of notes/release_series_2026-11-25/,
2026-12-16q/, 2026-12-22b/ and 2026-12-24a/; --base, a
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

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True
RECORD_PATH = 'notes/release_series_2026-11-25/CANONICAL_SELECTION.md'
RECORD_URL = f'https://github.com/bridge2ai/data-sheets-schema/blob/main/{RECORD_PATH}'
RECORD_PATH_16Q = 'notes/release_series_2026-12-16q/CANONICAL_SELECTION.md'
RECORD_PATH_22B = 'notes/release_series_2026-12-22b/CANONICAL_SELECTION.md'
RECORD_PATH_24A = 'notes/release_series_2026-12-24a/CANONICAL_SELECTION.md'
RECORD_FOR = {'VOICE_PEDIATRIC': RECORD_PATH_16Q, 'AI_READI': RECORD_PATH_22B, 'VOICE': RECORD_PATH_22B,
              'CHORUS': RECORD_PATH_24A}
LINK_SCRIPT = 'scripts/adhoc/link_selection_record_from_release_pages_6499_20261201.py'
RENDER_SCRIPT = 'scripts/adhoc/render_release_evaluation_pages_20261130.py'
# The repository's narrower pattern for the 2026-11-2x and 2026-12 release labels, distinct from
# page_label()'s broader label pattern (LABEL in RENDER_SCRIPT): 2026-11-2D or 2026-12-DD,
# optional lower-case letters, then _<name>_rep<N>. Widened on 2026-12-20 to December labels.
WATCHER = re.compile(r'2026-1(?:1-2[0-9]|2-[0-3][0-9])[a-z]*_[A-Za-z0-9.-]*_rep[0-9]')
SERIES = re.compile(r'series\s+`(20\d\d-\d\d-\d\d[a-z]?_[A-Za-z0-9.-]+)`')
TABLE_ROW = re.compile(r'^\| ([A-Z][A-Z0-9_]*) \| `(20\d\d-\d\d-\d\d[a-z]?)_…_rep(\d)` \|', re.M)
REPLICATE_ROW = re.compile(r'^\|[ \t*]*([A-Z][A-Z0-9_]*)[ \t*]*\|[^|\n]*rep\d', re.M)
TITLE = re.compile(r'^# Canonical selection, ([A-Z][A-Z0-9_]*), ', re.M)
PICK = re.compile(r'\bis\s+(?:rep(\d)|\*\*run\s+(\d)\s+\(rep(\d)\)\*\*)\s+of\s+the\s+series\s+'
                  r'`(20\d\d-\d\d-\d\d[a-z]?_[A-Za-z0-9.-]+)`')
BOLD_ROW = re.compile(r'^\|[ \t]*\*\*rep(\d)\*\*[ \t]*\|', re.M)
PICK_LOOSE = re.compile(r'\b(?:rep|run\s+)\d(?:\s*\(rep\d\))?[)*_]*\s+of\s+the\s+series\s+`')
ITEM_LOOSE = re.compile(r'^[ \t]*[-*+][ \t]+[*_`]*([A-Z][A-Z0-9_]*)[*_`]*[ \t]*:[ \t]*[*_`]*rep\d', re.M)
BOLD_PROJECT_ROW_LOOSE = re.compile(r'^\|(?=[^|\n]*\*\*)[ \t*]*([A-Z][A-Z0-9_]*)[ \t*]+rep\d[^|\n]*\|', re.M)
TITLE_TWO = re.compile(r'^# Canonical selection, ([A-Z][A-Z0-9_]*) and ([A-Z][A-Z0-9_]*), ', re.M)
COME_FROM = re.compile(r'\bcome\s+from\s+the\s+series\s+`(20\d\d-\d\d-\d\d[a-z]?_[A-Za-z0-9.-]+)`')
ITEM = re.compile(r'^- ([A-Z][A-Z0-9_]*): rep(\d)[ \t]*$', re.M)
BOLD_PROJECT_ROW = re.compile(r'^\|[ \t]*\*\*([A-Z][A-Z0-9_]*)[ \t]+rep(\d)\*\*[ \t]*\|', re.M)
VOID = {'br', 'hr', 'img', 'meta', 'link', 'input'}


def record_path(project):
    return RECORD_FOR.get(project, RECORD_PATH)


def record_url(project):
    return f'https://github.com/bridge2ai/data-sheets-schema/blob/main/{record_path(project)}'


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


def record_series(path):
    """The series a selection record belongs to, from its directory: release_series_<S>/ gives <S>."""
    directory = Path(path).parent.name
    return directory[len('release_series_'):] if directory.startswith('release_series_') else None


def selected_label_one_dataset(record_text, own_series):
    """Project -> full run label in the record of a one-dataset series (2026-12-16q, 2026-12-24a).

    The title names the project once, the text says once that the canonical datasheet "is
    rep<N> of the series `<label>`" or "is **run <N> (rep<N>)** of the series `<label>`" (the
    two numbers must agree), every table row that begins with a replicate in bold
    names that same replicate (there must be one), and the series is the record's own: its
    label begins with own_series and an underscore (issue 7167). Anything else gives no label."""
    titles = TITLE.findall(record_text)
    picks = [(plain or (rep if run == rep else None), series) for plain, run, rep, series in PICK.findall(record_text)]
    bold = BOLD_ROW.findall(record_text)
    if len(titles) != 1 or len(picks) != 1 or len(PICK_LOOSE.findall(record_text)) != 1 or not bold or set(bold) != {picks[0][0]}:
        return {}
    replicate, series = picks[0]
    if not own_series or not series.startswith(own_series + '_'):
        return {}
    return {titles[0]: f'{series}_rep{replicate}'}


def selected_labels_two_datasets(record_text, own_series):
    """Project -> full run label in the record of a two-dataset series (the 2026-12-22b form).

    The title names the two projects once; the text says once that the datasheets "come from the
    series `<label>`", the record's own series; one list item "- <PROJECT>: rep<N>" names each of
    the two and no other project; every table row that begins with a project and a replicate in
    bold agrees with its item, and each project has such a row. Anything else gives no label."""
    titles = TITLE_TWO.findall(record_text)
    sources = COME_FROM.findall(record_text)
    items = ITEM.findall(record_text)
    bold = BOLD_PROJECT_ROW.findall(record_text)
    if len(titles) != 1 or len(set(titles[0])) != 2 or len(sources) != 1:
        return {}
    if sorted(project for project, _ in items) != sorted(titles[0]) or set(bold) != set(items):
        return {}
    if len(ITEM_LOOSE.findall(record_text)) != len(items) or len(BOLD_PROJECT_ROW_LOOSE.findall(record_text)) != len(bold):
        return {}
    if not own_series or not sources[0].startswith(own_series + '_'):
        return {}
    return {project: f'{sources[0]}_rep{replicate}' for project, replicate in items}


def selected_by_record(projects):
    """Project -> the run label its own record names, each record read by its own rule."""
    rules = {RECORD_PATH: selected_labels,
             RECORD_PATH_16Q: lambda text: selected_label_one_dataset(text, record_series(RECORD_PATH_16Q)),
             RECORD_PATH_22B: lambda text: selected_labels_two_datasets(text, record_series(RECORD_PATH_22B)),
             RECORD_PATH_24A: lambda text: selected_label_one_dataset(text, record_series(RECORD_PATH_24A))}
    selected = {}
    for path in sorted({record_path(project) for project in projects}):
        if (ROOT / path).is_file():
            text = re.sub(r'(?s)<!--.*?-->', '', (ROOT / path).read_text(encoding='utf-8'))
            found = rules[path](text)
            selected.update({project: label for project, label in found.items()
                             if project in projects and record_path(project) == path})
    return selected


def provenance_path(project, label):
    return f'data/d4d_concatenated/claudecode_release_core/{label}/{project}_provenance.yaml'


def marked_canonical(project, label):
    """Whether the record's provenance carries the canonical mark of the release runtime."""
    path = ROOT / provenance_path(project, label)
    if not label or not path.is_file():
        return False
    mark = (yaml.safe_load(path.read_text(encoding='utf-8')) or {}).get('canonical')
    return isinstance(mark, dict) and mark.get('runtime') == 'release'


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
    notes = {project: mark.note(project) for project in mark.PROJECTS}
    checkers = {project: parse(notes[project]) for project in mark.PROJECTS}
    records = sorted({record_path(project) for project in mark.PROJECTS})
    selected = selected_by_record(mark.PROJECTS)
    scripts = [str(Path(__file__).resolve().relative_to(ROOT)), LINK_SCRIPT, RENDER_SCRIPT]
    status = git('status', '--porcelain', '--', mark.RELEASE, *records, *scripts)
    differing = status.stdout.decode().splitlines() if status.returncode == 0 else ['git status failed']
    read_here = [*records, *scripts]
    for project in projects:
        read_here.append(f'{mark.RELEASE}/{project}_d4d.html')
        read_here.extend(str(path.relative_to(ROOT))
                         for path in sorted((ROOT / mark.RELEASE).glob(f'*_rep[0-9]/{project}_d4d.html')))
        if project in selected:
            read_here.append(provenance_path(project, selected[project]))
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
        'records': {project: record_path(project) for project in mark.PROJECTS},
        'link_script_address_is_the_record_on_main': (mark.RECORD_URL == RECORD_URL and all(
            mark.RECORD_URLS[project] == record_url(project) for project in mark.PROJECTS)),
        'note_hrefs': {project: checker.hrefs for project, checker in checkers.items()},
        'note_well_formed': all(not checker.errors and not checker.stack for checker in checkers.values()),
        'note_has_no_label': all(not render.LABEL.search(block.decode()) and not WATCHER.search(block.decode())
                                 for block in notes.values()),
        'record_exists_at_base': all(git('cat-file', '-e', f'{args.base}:{path}').returncode == 0
                                     for path in records),
        'record_exists_at_head': all(git('cat-file', '-e', f'HEAD:{path}').returncode == 0 for path in records),
        'record_exists_in_working_tree': all((ROOT / path).is_file() for path in records),
        'selection_table_names_every_project_once': set(mark.PROJECTS) <= set(selected),
        'pages': {},
    }
    ok = (results['link_script_address_is_the_record_on_main']
          and all(results['note_hrefs'][project] == [record_url(project)] for project in mark.PROJECTS)
          and results['note_well_formed'] and results['note_has_no_label'] and results['record_exists_at_base']
          and results['record_exists_at_head'] and results['record_exists_in_working_tree']
          and results['selection_table_names_every_project_once']
          and (results['checked_files_unchanged_from_head'] or args.allow_uncommitted))
    release = ROOT / mark.RELEASE
    for project in projects:
        relative = f'{mark.RELEASE}/{project}_d4d.html'
        page = (ROOT / relative).read_bytes()
        copies = sorted(release.glob(f'*_rep[0-9]/{project}_d4d.html'))
        block, address = notes[project], record_url(project)
        if record_path(project) == RECORD_PATH:
            compared = copies[0] if len(copies) == 1 else None
        else:
            wanted = release / str(selected.get(project)) / f'{project}_d4d.html'
            compared = wanted if project in selected and wanted in copies else None
        without = page.replace(block, b'', 1)
        base = git('show', f'{args.base}:{relative}').stdout
        try:
            label, label_error = render.page_label(project), None
        except SystemExit as error:
            label, label_error = None, str(error)
        watcher = sorted(set(WATCHER.findall(page.decode('utf-8'))))
        try:
            placed = mark.START in page and mark.expected_bytes(page, project) == page
        except ValueError:
            placed = False
        whole, bare = parse(page, address), parse(without, address)
        ancestors = whole.link_ancestors[0] if len(whole.link_ancestors) == 1 else []
        row = {
            'record': record_path(project),
            'one_note_after_header': placed and page.count(block) == 1,
            'per_label_copies': [str(path.relative_to(ROOT)) for path in copies],
            'per_label_copy_compared': str(compared.relative_to(ROOT)) if compared else None,
            'without_note_equals_per_label_copy': compared is not None and without == compared.read_bytes(),
            'without_note_equals_base': None if args.rendered_after_base else bool(base) and without == base,
            'page_label': label,
            'page_label_error': label_error,
            'page_shows_one_run_label': label is not None and watcher == [label],
            'page_label_matches_copy_directory': (label is not None and compared is not None
                                                  and compared.parent.name == label),
            'selection_table_label': selected.get(project),
            'page_label_matches_selection_table': label is not None and selected.get(project) == label,
            'record_is_marked_canonical': marked_canonical(project, label),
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
            'record_is_marked_canonical', 'one_record_link_on_page', 'no_record_link_without_note', 'record_link_in_body_inside_the_note',
            'note_changes_no_parse_result'))
        ok = ok and row['ok']
        results['pages'][project] = row
    results['ok'] = ok
    print(json.dumps(results, indent=2, ensure_ascii=False))
    return 0 if ok else 1


if __name__ == '__main__':
    raise SystemExit(main())
