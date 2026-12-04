#!/usr/bin/env python3
"""Negative cases for verify_selection_record_link_pages_6499_20261201.py (issue 6503), 2026-12-01.

Purpose: show that the verify script fails when the VOICE page or the selection record is
broken in nine ways. Each case changes one file in the working tree, runs the verify
script for VOICE with --allow-uncommitted, records its exit status and the checks that are
false, and puts the file's bytes back. The unbroken tree is verified first, without that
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


def load(relative, name):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run_verify(base, *options):
    done = subprocess.run([sys.executable, '-B', VERIFY, '--base', base, '--project', PROJECT, *options],
                          cwd=ROOT, capture_output=True, text=True, check=False)
    report = json.loads(done.stdout) if done.stdout.strip().startswith('{') else {}
    false = sorted(key for key, value in report.items() if value is False)
    false += sorted(f'{PROJECT}.{key}' for key, value in report.get('pages', {}).get(PROJECT, {}).items()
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
    page = ROOT / mark.RELEASE / f'{PROJECT}_d4d.html'
    record = ROOT / verify.RECORD_PATH
    tracked = [str(page.relative_to(ROOT)), str(record.relative_to(ROOT))]
    if subprocess.run(['git', '-C', str(ROOT), 'status', '--porcelain', '--', *tracked],
                      capture_output=True, text=True, check=True).stdout.strip():
        parser.error('the page or the record differs from HEAD; commit or restore it first')
    block = mark.note()
    link = f'<p><a href="{verify.RECORD_URL}">record</a></p>\n'.encode()
    row = f'| {PROJECT} | `2026-11-25c_…_rep2`'.encode()
    other_label = b'<!-- 2026-11-25c_claude-fable-5-2-claudecode-generic-v9_rep3 -->\n'

    def before_body_end(addition):
        return lambda data: data.replace(b'</body>', addition + b'</body>', 1)

    def note_in_head(data):
        return data.replace(block, b'', 1).replace(b'</head>', block + b'</head>', 1)

    def note_in_comment(data):
        return before_body_end(b'<!-- <div>' + block + b'</div><p> -->\n')(data.replace(block, b'', 1))

    def another_replicate(data):
        return data.replace(row, row.replace(b'_rep2', b'_rep3'), 1)

    def second_row(data):
        return data + b'\n' + row.replace(b'_rep2', b'_rep3') + b' |\n'

    def row_in_another_form(data):
        # the table's own row names rep3 with its label in bold; a row of the table's form is added
        bold = row.replace(b'`2026-11-25c', b'**`2026-11-25c').replace(b'_rep2`', b'_rep3`**')
        return data.replace(row, bold, 1) + b'\n' + row + b' |\n'

    def key(name):
        return f'{PROJECT}.{name}'

    cases = [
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
        ('selection table names another replicate', record, another_replicate,
         {key('page_label_matches_selection_table')}),
        ('a second table row for the project', record, second_row,
         {'selection_table_names_every_project_once', key('page_label_matches_selection_table')}),
        ('the table row in another form names another replicate, and a row is added', record, row_in_another_form,
         {'selection_table_names_every_project_once', key('page_label_matches_selection_table')}),
        ('record absent from the working tree', record, None,
         {'record_exists_in_working_tree', 'selection_table_names_every_project_once'}),
    ]
    code, false = run_verify(args.base, *extra)
    results = {'unbroken': {'exit': code, 'false_checks': false}, 'cases': {}}
    ok = code == 0 and not false
    for name, path, change, expected in cases:
        original = path.read_bytes()
        away = path.with_name(path.name + '.away-6503')
        try:
            if change is None:
                path.rename(away)
            else:
                changed = change(original)
                if changed == original:
                    raise RuntimeError(f'{name}: the change did not alter {path.name}')
                path.write_bytes(changed)
            code, false = run_verify(args.base, '--allow-uncommitted', *extra)
        finally:
            if away.exists():
                away.rename(path)
            if path.read_bytes() != original:
                path.write_bytes(original)
        if args.rendered_after_base:
            expected = expected - {key('without_note_equals_base')}
        as_expected = code == 1 and expected <= set(false)
        results['cases'][name] = {'exit': code, 'false_checks': false,
                                  'expected_false': sorted(expected), 'as_expected': as_expected}
        ok = ok and as_expected
    dirty = subprocess.run(['git', '-C', str(ROOT), 'status', '--porcelain', '--', *tracked],
                           capture_output=True, text=True, check=True).stdout.strip()
    results['files_unchanged_after'] = not dirty
    results['ok'] = ok and not dirty
    print(json.dumps(results, indent=2, ensure_ascii=False))
    return 0 if results['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
