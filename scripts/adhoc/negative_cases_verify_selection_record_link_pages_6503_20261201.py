#!/usr/bin/env python3
"""Negative cases for verify_selection_record_link_pages_6499_20261201.py (issue 6503), 2026-12-01.

Purpose: show that the verify script fails when the VOICE page or the selection record is
broken in nine ways. Each case changes one file in the working tree (one VOICE_PEDIATRIC
case of 2026-12-20 changes two, see below), runs the verify script for VOICE with
--allow-uncommitted, records its exit status and the checks that are false, and puts the
file's bytes back. The unbroken tree is verified first, without that
option, so the page, its copy, the record and the scripts must be as committed at HEAD.
No case expects these checks to fail: record_exists_at_base and record_exists_at_head (they
need another commit); checked_files_unchanged_from_head (false in every case, because each
case changes a file, which is why the cases allow uncommitted files);
link_script_address_is_the_record_on_main and the checks of the note alone (they depend on
the link script, which no case changes); and page_label_matches_copy_directory.
The files are put back after an error, an interrupt, SIGTERM or SIGHUP. A run that is
killed outright leaves its change in place: restore the page and the record with git, and
rename CANONICAL_SELECTION.md.away-6503 back if it exists.
Inputs: --base, passed to the verify script; --rendered-after-base, passed on too, after
which no case expects without_note_equals_base. Run from the repository root.
Outputs: JSON on stdout; exit 0 when the unbroken tree passes and every case fails with
the checks it is expected to turn false, 1 otherwise, 2 on a usage error (not run from the
root, or a file that differs from HEAD).
Changed on 2026-12-20, when the VOICE_PEDIATRIC page was rendered again from rep1 of the
one-dataset series 2026-12-16q and the verify script came to check it against that series'
own record (notes/release_series_2026-12-16q/CANONICAL_SELECTION.md): the nine VOICE cases
are as before, and eleven cases break the VOICE_PEDIATRIC page or that record the same way.
Five change the page as the VOICE cases do (with a second label of the 2026-12-16q series),
and a sixth puts the note of the 2026-11-25 record in place of the page's own. Four change
the record's own label rule: its selection sentence and bold rows naming another replicate
together, a second selection sentence, one bold row naming another replicate, and its title
naming another project; the last removes the record. A twelfth case, added after review 1 of
PR 7165 (issue 7167), changes the record and the page together into a wrong state that is
consistent in itself: the record's selection sentence and bold rows name rep2 of the series
2026-11-25c, and the flat page is the kept 2026-11-25c rep2 per-label copy with this page's
note inserted, as if republished from it. The verify script must refuse it because that
series is not the record's own (the record's directory names 2026-12-16q); before that review
it passed. Each project is verified unbroken first. The VOICE_PEDIATRIC page was rendered
after any base that holds its note, so pass
--rendered-after-base whenever its cases run against such a base. The link script now
takes the project in note(); the output gives each project's results under by_project.
Changed on 2026-12-21: a docstring line wrapped per issue 7168 (no behaviour change).
Serves: issue 6503 (finding P3-4 of review 2; findings 6 and 7 of review 3). Date: 2026-12-01.
"""
import argparse
import importlib.util
import json
from pathlib import Path
import signal
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True
VERIFY = 'scripts/adhoc/verify_selection_record_link_pages_6499_20261201.py'
LINK = 'scripts/adhoc/link_selection_record_from_release_pages_6499_20261201.py'
PROJECT = 'VOICE'
PROJECTS = ('VOICE', 'VOICE_PEDIATRIC')
KEPT_LABEL = '2026-11-25c_claude-fable-5-2-claudecode-generic-v9_rep2'


def load(relative, name):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run_verify(base, project, *options):
    done = subprocess.run([sys.executable, '-B', VERIFY, '--base', base, '--project', project, *options],
                          cwd=ROOT, capture_output=True, text=True, check=False)
    report = json.loads(done.stdout) if done.stdout.strip().startswith('{') else {}
    false = sorted(key for key, value in report.items() if value is False)
    false += sorted(f'{project}.{key}' for key, value in report.get('pages', {}).get(project, {}).items()
                    if value is False)
    return done.returncode, false


def terminated(signum, frame):
    raise SystemExit(128 + signum)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', required=True)
    parser.add_argument('--rendered-after-base', action='store_true',
                        help='passed to the verify script; no case then expects without_note_equals_base')
    args = parser.parse_args()
    if Path.cwd().resolve() != ROOT:
        parser.error('run from the repository root')
    extra = ['--rendered-after-base'] if args.rendered_after_base else []
    signal.signal(signal.SIGTERM, terminated)
    signal.signal(signal.SIGHUP, terminated)
    mark = load(LINK, 'mark6499')
    verify = load(VERIFY, 'verify6499')
    pages = {project: ROOT / mark.RELEASE / f'{project}_d4d.html' for project in PROJECTS}
    records = {project: ROOT / verify.record_path(project) for project in PROJECTS}
    tracked = sorted({str(path.relative_to(ROOT)) for path in [*pages.values(), *records.values()]})
    if subprocess.run(['git', '-C', str(ROOT), 'status', '--porcelain', '--', *tracked],
                      capture_output=True, text=True, check=True).stdout.strip():
        parser.error('a page or a record differs from HEAD; commit or restore it first')

    def before_body_end(addition):
        return lambda data: data.replace(b'</body>', addition + b'</body>', 1)

    def page_cases(project, other_label):
        block = mark.note(project)
        link = f'<p><a href="{verify.record_url(project)}">record</a></p>\n'.encode()

        def key(name):
            return f'{project}.{name}'

        def note_in_head(data):
            return data.replace(block, b'', 1).replace(b'</head>', block + b'</head>', 1)

        def note_in_comment(data):
            return before_body_end(b'<!-- <div>' + block + b'</div><p> -->\n')(data.replace(block, b'', 1))

        page = pages[project]
        return [
            ('note moved into the head', page, note_in_head,
             {key('one_note_after_header'), key('record_link_in_body_inside_the_note')}),
            ('note removed', page, lambda data: data.replace(block, b'', 1),
             {key('one_note_after_header'), key('one_record_link_on_page')}),
            ('second link to the record at the end of the body', page, before_body_end(link),
             {key('one_record_link_on_page'), key('no_record_link_without_note'), key('without_note_equals_base'),
              key('without_note_equals_per_label_copy')}),
            ('note moved into a comment that holds markup after it', page, note_in_comment,
             {key('one_note_after_header'), key('note_changes_no_parse_result')}),
            ('a second run label on the page', page, before_body_end(other_label),
             {key('page_shows_one_run_label'), key('page_label_matches_selection_table')}),
        ]

    def voice_cases():
        record = records[PROJECT]
        row = f'| {PROJECT} | `2026-11-25c_…_rep2`'.encode()

        def another_replicate(data):
            return data.replace(row, row.replace(b'_rep2', b'_rep3'), 1)

        def second_row(data):
            return data + b'\n' + row.replace(b'_rep2', b'_rep3') + b' |\n'

        def row_in_another_form(data):
            # the table's own row names rep3 with its label in bold; a row of the table's form is added
            bold = row.replace(b'`2026-11-25c', b'**`2026-11-25c').replace(b'_rep2`', b'_rep3`**')
            return data.replace(row, bold, 1) + b'\n' + row + b' |\n'

        key = f'{PROJECT}.page_label_matches_selection_table'
        other_label = b'<!-- 2026-11-25c_claude-fable-5-2-claudecode-generic-v9_rep3 -->\n'
        return page_cases(PROJECT, other_label) + [
            ('selection table names another replicate', record, another_replicate, {key}),
            ('a second table row for the project', record, second_row,
             {'selection_table_names_every_project_once', key}),
            ('the table row in another form names another replicate, and a row is added', record,
             row_in_another_form, {'selection_table_names_every_project_once', key}),
            ('record absent from the working tree', record, None,
             {'record_exists_in_working_tree', 'selection_table_names_every_project_once'}),
        ]

    def voice_pediatric_cases():
        project = 'VOICE_PEDIATRIC'
        page, record = pages[project], records[project]
        sentence = b'is rep1 of the series'
        bold = b'| **rep1** |'

        def another_replicate(data):
            return data.replace(sentence, sentence.replace(b'rep1', b'rep3'), 1).replace(
                bold, bold.replace(b'rep1', b'rep3'))

        def second_sentence(data):
            return data + b'\nThe canonical record is rep3 of the series `2026-12-16q_claude-fable-5-2-claudecode-generic-v9`.\n'

        def one_bold_row(data):
            return data.replace(bold, bold.replace(b'rep1', b'rep3'), 1)

        def title(data):
            return data.replace(b'# Canonical selection, VOICE_PEDIATRIC,', b'# Canonical selection, VOICE,', 1)

        def note_of_the_other_record(data):
            return data.replace(mark.note(project), mark.note(PROJECT), 1)

        def record_names_the_kept_series(data):
            # the selection sentence and the bold rows name rep2 of the 2026-11-25c series
            text = data.decode('utf-8')
            found = verify.PICK.search(text)
            if not found:
                raise RuntimeError('the record has no selection sentence to change')
            series = KEPT_LABEL.rsplit('_rep', 1)[0]
            text = f'{text[:found.start()]}is rep2 of the series `{series}`{text[found.end():]}'
            return text.encode('utf-8').replace(bold, bold.replace(b'rep1', b'rep2'))

        def page_from_the_kept_copy(data):
            # the flat page republished from the kept per-label copy, with this page's note
            kept = ROOT / mark.RELEASE / KEPT_LABEL / f'{project}_d4d.html'
            return mark.expected_bytes(kept.read_bytes(), project)

        key = f'{project}.page_label_matches_selection_table'
        both = {'selection_table_names_every_project_once', key}
        other_label = b'<!-- 2026-12-16q_claude-fable-5-2-claudecode-generic-v9_rep2 -->\n'
        return page_cases(project, other_label) + [
            ('the note of the 2026-11-25 record in place of its own', page, note_of_the_other_record,
             {f'{project}.one_note_after_header', f'{project}.one_record_link_on_page',
              f'{project}.record_link_in_body_inside_the_note'}),
            ('selection sentence and bold rows name another replicate', record, another_replicate, {key}),
            ('a second selection sentence', record, second_sentence, both),
            ('one bold replicate row names another replicate', record, one_bold_row, both),
            ('the title names another project', record, title, both),
            ("record and page name the kept 2026-11-25c rep2, a series not the record's own",
             (record, page), (record_names_the_kept_series, page_from_the_kept_copy), both),
            ('record absent from the working tree', record, None,
             {'record_exists_in_working_tree', 'selection_table_names_every_project_once'}),
        ]

    results = {'by_project': {}}
    ok = True
    for project, cases in ((PROJECT, voice_cases()), ('VOICE_PEDIATRIC', voice_pediatric_cases())):
        code, false = run_verify(args.base, project, *extra)
        mine = {'unbroken': {'exit': code, 'false_checks': false}, 'cases': {}}
        ok = ok and code == 0 and not false
        for name, paths, changes, expected in cases:
            # a case changes one file, or several when paths and changes are tuples
            edits = list(zip(paths, changes)) if isinstance(paths, tuple) else [(paths, changes)]
            originals = {path: path.read_bytes() for path, _ in edits}
            try:
                for path, change in edits:
                    if change is None:
                        path.rename(path.with_name(path.name + '.away-6503'))
                    else:
                        changed = change(originals[path])
                        if changed == originals[path]:
                            raise RuntimeError(f'{name}: the change did not alter {path.name}')
                        path.write_bytes(changed)
                code, false = run_verify(args.base, project, '--allow-uncommitted', *extra)
            finally:
                for path, original in originals.items():
                    away = path.with_name(path.name + '.away-6503')
                    if away.exists():
                        away.rename(path)
                    if path.read_bytes() != original:
                        path.write_bytes(original)
            if args.rendered_after_base:
                expected = expected - {f'{project}.without_note_equals_base'}
            as_expected = code == 1 and expected <= set(false)
            mine['cases'][name] = {'exit': code, 'false_checks': false,
                                   'expected_false': sorted(expected), 'as_expected': as_expected}
            ok = ok and as_expected
        results['by_project'][project] = mine
    dirty = subprocess.run(['git', '-C', str(ROOT), 'status', '--porcelain', '--', *tracked],
                           capture_output=True, text=True, check=True).stdout.strip()
    results['case_count'] = sum(len(mine['cases']) for mine in results['by_project'].values())
    results['cases_as_expected'] = sum(case['as_expected'] for mine in results['by_project'].values()
                                       for case in mine['cases'].values())
    results['files_unchanged_after'] = not dirty
    results['ok'] = ok and not dirty
    print(json.dumps(results, indent=2, ensure_ascii=False))
    return 0 if results['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
