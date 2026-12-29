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
Changed on 2026-12-20: on 2026-12-17 (PR 7012) the canonical VOICE_PEDIATRIC release record
moved to rep1 of the series 2026-12-16q, which has that dataset alone, three replicates, and
its own selection record, notes/release_series_2026-12-16q/CANONICAL_SELECTION.md. Its page
was rendered again from that record, and its note now links to that record on main, in words
true of a one-dataset series of three replicates; the earlier words, which name the scores of
all 15 replicates of the series (three per dataset), are true only of the 2026-11-25 record.
RECORD_URLS and WORDING give each project's address and words, and note() and
expected_bytes() take the project. The notes of the other four pages are byte for byte as
before, and RECORD_URL is still the address of the 2026-11-25 record. After review 1 of PR
7165 (issue 7167) the VOICE_PEDIATRIC words name "the dispositions of the selected
replicate's review findings", not of all review findings, as the record gives dispositions
for the selected replicate's findings only.
Changed on 2026-12-28: the AI_READI, VOICE and CHORUS pages were rendered again from the records
made canonical on 2026-12-25 and 2026-12-26 (series 2026-12-22b, two datasets, three replicates
each; series 2026-12-24a, CHORUS alone, four runs of which three were scored), with their logged
corrections. Their notes now link to the selection records of those series, in words true of each;
they say that the corrections were made after scoring. Only the CM4AI note still links to the
2026-11-25 record; the CM4AI and VOICE_PEDIATRIC notes are byte for byte as before.
Changed on 2026-12-29: the VOICE_PEDIATRIC record was corrected after scoring too (issue 7249), and
its note says so in the words that the VOICE note uses. The other four notes are byte for byte as before.
Changed on 2026-12-29 again: the CM4AI page is rendered from run 2 of the series 2026-12-29a, made for
that dataset alone, with its logged corrections (issue 7253), and its note links to that series' record.
No page shows the 2026-11-25 series any more, so its address (RECORD_URL) and words are gone from this
script; the other four notes are byte for byte as before.
Serves: issue 6499. Date: 2026-12-01.
"""
import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RELEASE = 'data/d4d_html/concatenated/claudecode_release'
PROJECTS = ('AI_READI', 'CHORUS', 'CM4AI', 'VOICE', 'VOICE_PEDIATRIC')
TARGETS = tuple(f'{RELEASE}/{project}_d4d.html' for project in PROJECTS)
SERIES = {'AI_READI': '2026-12-22b', 'CHORUS': '2026-12-24a', 'CM4AI': '2026-12-29a', 'VOICE': '2026-12-22b',
          'VOICE_PEDIATRIC': '2026-12-16q'}
RECORD_URLS = {project: ('https://github.com/bridge2ai/data-sheets-schema/blob/main/'
                         f'notes/release_series_{SERIES[project]}/CANONICAL_SELECTION.md') for project in PROJECTS}
WORDING = {}
WORDING['VOICE_PEDIATRIC'] = ('How this datasheet was selected from three generated replicates, in a series '
                              'made for this dataset alone. The record also gives the scores of the three '
                              'replicates, their content reviews, the dispositions of the selected '
                              "replicate's review findings and the corrections made to its text after scoring")
for _project in ('AI_READI', 'VOICE'):
    WORDING[_project] = ('How this datasheet was selected from three generated replicates, in a series made for '
                         'two datasets (AI_READI and VOICE). The record also gives the scores of the six '
                         "replicates, the selected replicate's content review findings and the corrections made "
                         'to its text after scoring')
WORDING['CHORUS'] = ('How this datasheet was selected from four generated runs, in a series made for this dataset '
                     'alone. The record also gives the scores of the three scored runs, the selected run\'s '
                     'content review findings and the corrections made to its text after scoring')
WORDING['CM4AI'] = ('How this datasheet was selected from three generated replicates, in a series made for this '
                    'dataset alone. The record also gives the scores of the three replicates, their content review '
                    'findings and the corrections made to its text after scoring')
START = b'<!-- selection-record-link-6499 -->'
END = b'<!-- end-selection-record-link-6499 -->'
ANCHOR = b'<p class="subtitle">Datasheet for Dataset - Human Readable Format</p>\n    </div>'


def note(project):
    box = ('background: #eef4fb; color: #1d2733; border: 1px solid #8fb0d3; border-radius: 6px; '
           'padding: 12px 18px; margin: 16px 0 24px; font: 15px/1.5 system-ui, sans-serif;')
    link_style = 'color: #174c77; text-decoration: underline;'
    return (f'''\n{START.decode()}
<aside role="note" style="{box}">
  <p style="margin: 0;"><strong>Selection record.</strong> {WORDING[project]}: <a href="{RECORD_URLS[project]}" style="{link_style}">CANONICAL_SELECTION.md</a>. The link opens the current version.</p>
</aside>
{END.decode()}
''').encode('utf-8')


def expected_bytes(data, project):
    if data.count(ANCHOR) != 1:
        raise ValueError('expected exactly one page header')
    position = data.index(ANCHOR) + len(ANCHOR)
    block = note(project)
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
        project = path.name[:-len('_d4d.html')]
        try:
            expected = expected_bytes(original, project)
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
