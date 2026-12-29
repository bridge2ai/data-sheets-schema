#!/usr/bin/env python3
"""Negative cases for note_corrections_on_release_evaluation_pages_20261228.py (issue 7243), 2026-12-28.

Purpose: show that the note is given only when the logged corrections lead from the text that was
scored to the present record. The real dispositions of each page that carries a note are broken in
memory, one way at a time; no file is changed.
Inputs: what the note script reads. Run from the repository root.
Outputs: JSON on stdout; exit 0 when the unbroken entries give dates and every case is refused.
Serves: the December 2026 AI_READI, VOICE and CHORUS pages, and VOICE_PEDIATRIC and CM4AI since their
corrections of 2026-12-29 (issues 7249 and 7253). Date: 2026-12-28.
"""
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location('notes_7243', ROOT / 'scripts/adhoc/note_corrections_on_release_evaluation_pages_20261228.py')
notes = importlib.util.module_from_spec(spec)
spec.loader.exec_module(notes)


def refused(*arguments):
    try:
        notes.dates_of(*arguments)
    except ValueError:
        return True
    return False


def changed(entries, change):
    entries = copy.deepcopy(entries)
    change(entries)
    return entries


def main():
    if Path.cwd().resolve() != ROOT:
        raise SystemExit('run from the repository root')
    results, ok = {}, True
    for project in notes.render.PROJECTS:
        label = notes.render.page_label(project)
        for rubric in notes.render.OUTPUTS:
            evaluation = (f'data/evaluation_llm/{rubric}_semantic/label_aware/{notes.render.INSTRUMENT}/'
                          f'{project}_{label}_evaluation.json')
            scored = json.loads((ROOT / evaluation).read_text(encoding='utf-8'))['metadata']['input_sha256']
            record = (ROOT / notes.RECORDS / label / f'{project}_d4d.yaml').read_bytes()
            present = hashlib.sha256(record).hexdigest()
            entries = yaml.safe_load((ROOT / f'{notes.RECORDS}_core' / label / f'{project}_provenance.yaml')
                                     .read_text(encoding='utf-8')).get('dispositions')
            edited = hashlib.sha256(record + b'\n# an edit that nobody logged\n').hexdigest()
            cases = {'an unlogged edit after the last correction': refused(scored, edited, entries, evaluation)}
            if scored != present:
                amends = [index for index, entry in enumerate(entries) if entry.get('disposition') == 'amend']
                cases.update({
                    'the first correction is missing': refused(
                        scored, present, changed(entries, lambda rows: rows.pop(amends[0])), evaluation),
                    'the last correction is missing': refused(
                        scored, present, changed(entries, lambda rows: rows.pop(amends[-1])), evaluation),
                    'the last correction does not list the evaluation': refused(
                        scored, present, changed(entries, lambda rows: rows[amends[-1]].update(evaluations_predating=[])), evaluation),
                    'no logged correction': refused(scored, present, [], evaluation),
                })
            dates = notes.correction_dates(project, label, rubric)
            as_expected = all(cases.values()) and bool(dates) == (scored != present)
            ok = ok and as_expected
            results[f'{project} {rubric}'] = {'dates': dates, 'cases': cases, 'ok': as_expected}
    count = sum(len(row['cases']) for row in results.values())
    print(json.dumps({'ok': ok, 'case_count': count, 'cases_refused': sum(sum(row['cases'].values()) for row in results.values()),
                      'by_page': results}, indent=2))
    return 0 if ok else 1


if __name__ == '__main__':
    raise SystemExit(main())
