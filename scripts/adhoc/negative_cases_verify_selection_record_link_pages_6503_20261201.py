#!/usr/bin/env python3
"""Negative cases for verify_selection_record_link_pages_6499_20261201.py (issue 6503), 2026-12-01.

Purpose: show that the verify script fails when the CM4AI page (the VOICE page until 2026-12-28,
see below) or its selection record is broken in nine ways. Each case changes one file in the working tree (one VOICE_PEDIATRIC
case of 2026-12-20 changes two, see below), runs the verify script for that project with
--allow-uncommitted, records its exit status and the checks that are false, and puts the
file's bytes back. The unbroken tree is verified first, without that
option, so the page, its copy, the record and the scripts must be as committed at HEAD.
No case expects these checks to fail: record_exists_at_base and record_exists_at_head (they
need another commit); checked_files_unchanged_from_head (false in every case, because each
case changes a file, which is why the cases allow uncommitted files);
link_script_address_is_the_record_on_main and the checks of the note alone (they depend on
the link script, which no case changes); and page_label_matches_copy_directory.
The files are put back after an error, an interrupt, SIGTERM or SIGHUP. A run that is
killed outright leaves its change in place: restore the page, the record and the provenance with git, and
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
Changed on 2026-12-28, when the AI_READI, VOICE and CHORUS pages were rendered again from the
series 2026-12-22b and 2026-12-24a, each with its own selection record: the nine cases of the
2026-11-25 table now use CM4AI, the one project it still serves. The VOICE_PEDIATRIC cases are a
function of the project (one_dataset_cases) and also run for CHORUS, with one more case there: the
run number and the replicate in the selection sentence disagree. VOICE and AI_READI share a
two-dataset record and have cases of their own (two_dataset_cases): the page cases, another
record's note, the list item and bold rows naming another replicate together, a second list item,
one bold row naming another replicate, no bold row for the project, a title naming another
project, a second "come from the series" phrase, the record and the page naming the kept
2026-11-25c replicate, and the record absent. After review 1 of that change (issue 7243) the
two kinds gained cases for a statement in another form (a second selection sentence with its
replicate in bold; a second list item in bold; a row with only its replicate in bold; the list item
inside an HTML comment), and every project a case that takes the canonical mark out of the record's
provenance.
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
PROJECT = 'CM4AI'
PROJECTS = ('CM4AI', 'VOICE_PEDIATRIC', 'CHORUS', 'VOICE', 'AI_READI')
KEPT_SERIES = '2026-11-25c_claude-fable-5-2-claudecode-generic-v9'
KEPT_REPLICATE = {'VOICE_PEDIATRIC': '2', 'CHORUS': '2', 'VOICE': '2', 'AI_READI': '1'}
SERIES_OF = {'VOICE_PEDIATRIC': '2026-12-16q_claude-fable-5-2-claudecode-generic-v9',
             'CHORUS': '2026-12-24a_claude-fable-5-2-claudecode-generic-v9',
             'VOICE': '2026-12-22b_claude-fable-5-2-claudecode-generic-v9',
             'AI_READI': '2026-12-22b_claude-fable-5-2-claudecode-generic-v9'}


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
    provenances = {project: ROOT / verify.provenance_path(project, label)
                   for project, label in verify.selected_by_record(PROJECTS).items()}
    if set(provenances) != set(PROJECTS):
        parser.error('a selection record names no label for one of the projects')
    tracked = sorted({str(path.relative_to(ROOT))
                      for path in [*pages.values(), *records.values(), *provenances.values()]})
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
            ("no canonical mark in the record's provenance", provenances[project],
             lambda data: data.replace(b'\ncanonical:', b'\ncanonical_taken_out:', 1),
             {key('record_is_marked_canonical')}),
        ]

    def table_cases():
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

    def page_from_the_kept_copy(project):
        # the flat page republished from the kept per-label copy, with this page's note
        kept = ROOT / mark.RELEASE / f'{KEPT_SERIES}_rep{KEPT_REPLICATE[project]}' / f'{project}_d4d.html'
        return lambda data: mark.expected_bytes(kept.read_bytes(), project)

    def shared_cases(project, other):
        """The page cases and another record's note, for a project with a record of its own series."""
        def note_of_the_other_record(data):
            return data.replace(mark.note(project), mark.note(PROJECT), 1)

        other_label = f'<!-- {SERIES_OF[project]}_rep{other} -->\n'.encode()
        return page_cases(project, other_label) + [
            ('the note of the 2026-11-25 record in place of its own', pages[project], note_of_the_other_record,
             {f'{project}.one_note_after_header', f'{project}.one_record_link_on_page',
              f'{project}.record_link_in_body_inside_the_note'})]

    def one_dataset_cases(project, sentence, mine, other):
        page, record = pages[project], records[project]
        bold = f'| **rep{mine}** |'.encode()
        other_bold = f'| **rep{other}** |'.encode()

        def another_replicate(data):
            return data.replace(sentence.encode(), sentence.replace(mine, other).encode(), 1).replace(bold, other_bold)

        def second_sentence(data):
            return data + f'\nThe canonical record is rep{other} of the series `{SERIES_OF[project]}`.\n'.encode()

        def one_bold_row(data):
            return data.replace(bold, other_bold, 1)

        def title(data):
            return data.replace(f'# Canonical selection, {project},'.encode(), b'# Canonical selection, CM4AI,', 1)

        def record_names_the_kept_series(data):
            # the selection sentence and the bold rows name the kept replicate of the 2026-11-25c series
            text = data.decode('utf-8')
            found = verify.PICK.search(text)
            if not found:
                raise RuntimeError('the record has no selection sentence to change')
            kept = KEPT_REPLICATE[project]
            text = f'{text[:found.start()]}is rep{kept} of the series `{KEPT_SERIES}`{text[found.end():]}'
            return text.encode('utf-8').replace(bold, f'| **rep{kept}** |'.encode())

        key = f'{project}.page_label_matches_selection_table'
        both = {'selection_table_names_every_project_once', key}
        cases = shared_cases(project, other) + [
            ('selection sentence and bold rows name another replicate', record, another_replicate, {key}),
            ('a second selection sentence', record, second_sentence, both),
            ('a second selection sentence with its replicate in bold', record,
             lambda data: data + f'\nThe canonical record is **rep{other}** of the series `{SERIES_OF[project]}`.\n'.encode(),
             both),
            ('one bold replicate row names another replicate', record, one_bold_row, both),
            ('the title names another project', record, title, both),
            ("record and page name the kept 2026-11-25c replicate, a series not the record's own",
             (record, page), (record_names_the_kept_series, page_from_the_kept_copy(project)), both),
            ('record absent from the working tree', record, None,
             {'record_exists_in_working_tree', 'selection_table_names_every_project_once'}),
        ]
        if 'run ' in sentence:
            wrong = sentence.replace(f'run {mine}', f'run {other}', 1)
            cases.append(('the run number and the replicate in the selection sentence disagree', record,
                          lambda data: data.replace(sentence.encode(), wrong.encode(), 1), both))
        return cases

    def two_dataset_cases(project, mine, other):
        page, record = pages[project], records[project]
        item, other_item = f'- {project}: rep{mine}\n'.encode(), f'- {project}: rep{other}\n'.encode()
        bold, other_bold = f'| **{project} rep{mine}** |'.encode(), f'| **{project} rep{other}** |'.encode()
        phrase = f'come from the series `{SERIES_OF[project]}`'.encode()

        def another_replicate(data):
            return data.replace(item, other_item, 1).replace(bold, other_bold)

        def record_names_the_kept_series(data):
            # the series phrase, the list item and the bold rows name the kept 2026-11-25c replicate
            kept = KEPT_REPLICATE[project]
            return (data.replace(phrase, f'come from the series `{KEPT_SERIES}`'.encode(), 1)
                    .replace(item, f'- {project}: rep{kept}\n'.encode(), 1)
                    .replace(bold, f'| **{project} rep{kept}** |'.encode()))

        key = f'{project}.page_label_matches_selection_table'
        both = {'selection_table_names_every_project_once', key}
        title = b'# Canonical selection, AI_READI and VOICE,'
        return shared_cases(project, other) + [
            ('list item and bold rows name another replicate', record, another_replicate, {key}),
            ('a second list item for the project', record, lambda data: data + b'\n' + other_item, both),
            ('a second list item in bold', record,
             lambda data: data + f'\n* **{project}**: rep{other}.\n'.encode(), both),
            ('a row with only its replicate in bold', record,
             lambda data: data + f'\n| {project} **rep{other}** | 0 |\n'.encode(), both),
            ('the list item inside an HTML comment', record,
             lambda data: data.replace(item, b'<!--\n' + item + b'-->\n', 1), both),
            ('one bold row names another replicate', record, lambda data: data.replace(bold, other_bold, 1), both),
            ('no bold row for the project', record,
             lambda data: data.replace(bold, f'| {project} rep{mine} |'.encode()), both),
            ('the title names another project', record,
             lambda data: data.replace(title, title.replace(project.encode(), b'CM4AI', 1), 1), both),
            ('a second series phrase', record,
             lambda data: data + f'\nThe datasheets come from the series `{KEPT_SERIES}`.\n'.encode(), both),
            ("record and page name the kept 2026-11-25c replicate, a series not the record's own",
             (record, page), (record_names_the_kept_series, page_from_the_kept_copy(project)), both),
            ('record absent from the working tree', record, None,
             {'record_exists_in_working_tree', 'selection_table_names_every_project_once'}),
        ]

    results = {'by_project': {}}
    ok = True
    for project, cases in (
            (PROJECT, table_cases()),
            ('VOICE_PEDIATRIC', one_dataset_cases('VOICE_PEDIATRIC', 'is rep1 of the series', '1', '3')),
            ('CHORUS', one_dataset_cases('CHORUS', 'is **run 2 (rep2)** of the series', '2', '4')),
            ('VOICE', two_dataset_cases('VOICE', '3', '1')),
            ('AI_READI', two_dataset_cases('AI_READI', '2', '3'))):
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
