#!/usr/bin/env python3
"""Apply a checked list of text corrections to one record with `d4d review disposition`.

Purpose: the corrections of issues 7173 (AI_READI), 7187 (VOICE), 7188 and 7189 (CHORUS). One command run
per edit, in order; stops at the first refusal. Prints slots, counts and verdicts, never record text.
Inputs: run at a checkout's root with PYTHONPATH at its src. argv: PROPOSAL.json METHOD LABEL PROJECT [--execute].
PROPOSAL.json is a list of {issue, found_by, path, replace, with, note}.
Outputs: with --execute, the full and core records and the provenance record of LABEL; nothing otherwise.
Date: 2026-12-26.
"""
import json
import sys
from pathlib import Path

from click.testing import CliRunner

from data_sheets_schema.cli.review import review

args = [a for a in sys.argv[1:] if a != '--execute']
proposal, method, label, project = args
execute = ['--execute'] if '--execute' in sys.argv else []
edits = json.loads(Path(proposal).read_text(encoding='utf-8'))
for n, e in enumerate(edits, 1):
    assert set(e) == {'issue', 'found_by', 'path', 'replace', 'with', 'note'}, sorted(e)
    print(f"edit {n}/{len(edits)}: issue {e['issue']}, {e['path']}, note {len(e['note'].split())} words")
    out = CliRunner().invoke(review, [
        'disposition', '--method', method, '--label', label, '--project', project, '--issue', str(e['issue']),
        '--found-by', e['found_by'], '--disposition', 'amend', '--path', e['path'], '--replace', e['replace'],
        '--with', e['with'], '--note', e['note'], *execute])
    print('\n'.join('  ' + line for line in out.output.splitlines()))
    if out.exit_code:
        sys.exit(f'edit {n} refused: exit {out.exit_code} {out.exception!r}'[:400])
