#!/usr/bin/env python3
"""Link the five release datasheet pages to the current selection record (issue 6499), 2026-12-01.

Purpose: links to the site's five datasheet pages were sent to reviewers on 2026-12-01
beside a link to the selection record pinned to commit 51915c47e, which cannot change.
This script inserts one marked note at the top of each page, linking to the record on
main, so the pages that were sent lead to the current record. Precedent: PR 6486
(issue 6485, scripts/adhoc/mark_historical_evaluation_pages_6485_20261130.py).
Inputs: the five flat pages data/d4d_html/concatenated/claudecode_release/<PROJECT>_d4d.html,
which make gendoc copies into the site's html_output/ (Makefile, line 352).
Outputs: the same five files, each with one note inserted after the page header; every
original byte is preserved. --check is read-only and exits 1 if any note is missing.
--file selects one page for a canary. A second run changes nothing; an existing note
that is malformed or differs from the expected one is refused, so to change the wording,
restore the pages' rendered bytes first. The note names no run label, so each page keeps
exactly one label for the readers that need one.
Limit: any d4d render generate-all --publish of method claudecode_release that includes a
project rewrites that project's flat page and removes the note, and nothing checks for it;
rerun this script afterwards (it refuses a page without the expected header).
Serves: issue 6499. Date: 2026-12-01.
"""
import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RELEASE = 'data/d4d_html/concatenated/claudecode_release'
PROJECTS = ('AI_READI', 'CHORUS', 'CM4AI', 'VOICE', 'VOICE_PEDIATRIC')
TARGETS = tuple(f'{RELEASE}/{project}_d4d.html' for project in PROJECTS)
RECORD_URL = ('https://github.com/bridge2ai/data-sheets-schema/blob/main/'
              'notes/release_series_2026-11-25/CANONICAL_SELECTION.md')
START = b'<!-- selection-record-link-6499 -->'
END = b'<!-- end-selection-record-link-6499 -->'
ANCHOR = b'<p class="subtitle">Datasheet for Dataset - Human Readable Format</p>\n    </div>'


def note():
    box = ('background: #eef4fb; color: #1d2733; border: 1px solid #8fb0d3; border-radius: 6px; '
           'padding: 12px 18px; margin: 16px 0 24px; font: 15px/1.5 system-ui, sans-serif;')
    link_style = 'color: #174c77; text-decoration: underline;'
    return (f'''\n{START.decode()}
<aside role="note" style="{box}">
  <p style="margin: 0;"><strong>Selection record.</strong> How this datasheet was selected from three generated replicates. The record also gives the scores of all 15 replicates in the series (three per dataset), the content reviews and caveats: <a href="{RECORD_URL}" style="{link_style}">CANONICAL_SELECTION.md</a>. The link opens the current version.</p>
</aside>
{END.decode()}
''').encode('utf-8')


def expected_bytes(data):
    if data.count(ANCHOR) != 1:
        raise ValueError('expected exactly one page header')
    position = data.index(ANCHOR) + len(ANCHOR)
    block = note()
    if START in data or END in data:
        if data.count(START) != 1 or data.count(END) != 1 or data[position:position + len(block)] != block:
            raise ValueError('existing selection-record note is malformed or differs from the expected one')
        return data
    return data[:position] + block + data[position:]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='verify the exact notes without writing')
    parser.add_argument('--file', choices=TARGETS, help='select one page for a canary')
    args = parser.parse_args()
    selected = (args.file,) if args.file else TARGETS
    plans = []
    for relative in selected:
        path = ROOT / relative
        original = path.read_bytes()
        try:
            expected = expected_bytes(original)
        except ValueError as error:
            parser.exit(2, f'{relative}: {error}\n')
        plans.append((path, original, expected))
    missing = sum(original != expected for _, original, expected in plans)
    if args.check:
        print(f'Checked {len(plans)} pages; missing notes: {missing}')
        return int(bool(missing))
    for path, original, expected in plans:
        if original != expected:
            path.write_bytes(expected)
            if path.read_bytes() != expected:
                raise RuntimeError(f'write verification failed: {path.relative_to(ROOT)}')
    print(f'Checked {len(plans)} pages; inserted notes: {missing}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
