#!/usr/bin/env python3
"""Say on a release evaluation page that its datasheet was corrected after the scoring, 2026-12-28.

Purpose: the evaluation pages carry the run label of the datasheet page. When a record is
corrected after it was scored, its scores, findings and quotations describe the earlier text, and
nothing on the evaluation page said so (review 1 of the change that rendered the December pages).
A page needs the note exactly when its evaluation file's metadata.input_sha256 is not the sha256
of the full record as it is now. The date comes from the record's own dispositions: the "amend"
entries that list the evaluation file under evaluations_predating. Those entries must lead from the
scored sha256 to the present one, each starting from the sha256 where the one before ended; anything
else is refused, so an edit that was not logged cannot pass as a logged correction. (Until review 2,
issue 7243, one such entry was enough.) negative_cases_note_corrections_7243_20261228.py shows this.
Inputs: the label on each data/d4d_html/concatenated/claudecode_release/<PROJECT>_d4d.html (read by
render_release_evaluation_pages_20261130.py), the evaluation files, the full records and their
provenance; the selection record's address from link_selection_record_from_release_pages_6499_20261201.py.
Outputs: the evaluation pages, each with one marked note after its heading where it is needed.
--check writes nothing and exits 1 if a note is missing; --project selects one project.
A second run changes nothing. A note that is malformed, misplaced, differs from the expected one or
is on a page that needs none, and a page without its one heading, are refused with exit 2 and nothing
is written: render the page again first. Rendering a page removes its note, so
rerun this script after render_release_evaluation_pages_20261130.py; the evaluation-page verifier
(verify_release_evaluation_pages_6484_20261130.py) checks the notes. Run from the repository root.
Serves: the December 2026 AI_READI, VOICE and CHORUS pages, and VOICE_PEDIATRIC and CM4AI since their
corrections of 2026-12-29 (issues 7249 and 7253). Date: 2026-12-28.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True
RECORDS = 'data/d4d_concatenated/claudecode_release'
START = b'<!-- corrected-after-scoring -->'
END = b'<!-- end-corrected-after-scoring -->'
HEADING = {rubric: f'<h1>{name}-Semantic Evaluation Report</h1>\n'.encode()
           for rubric, name in (('rubric10', 'Rubric10'), ('rubric20', 'Rubric20'))}


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / 'scripts/adhoc' / f'{name}.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


render = load('render_release_evaluation_pages_20261130')
link = load('link_selection_record_from_release_pages_6499_20261201')


def dates_of(scored, present, dispositions, evaluation):
    """The UTC dates of the logged corrections that lead from the scored text to the present one."""
    reached, dates = scored, set()
    for entry in dispositions or []:
        if entry.get('disposition') != 'amend' or not any(
                evaluation in str(item) for item in entry.get('evaluations_predating') or []):
            continue
        full = (entry.get('files') or {}).get('full') or {}
        if full.get('sha256_before') != reached:
            raise ValueError('a logged correction does not start from the text that the one before left')
        reached = full.get('sha256_after')
        dates.add(str(entry['at'])[:10])
    if reached != present:
        raise ValueError('the record is not the text that was scored, and the logged corrections do not account for it')
    return sorted(dates)


def correction_dates(project, label, rubric):
    """The UTC dates of the logged corrections made after this evaluation; none if the text is as scored."""
    evaluation = (f'data/evaluation_llm/{rubric}_semantic/label_aware/{render.INSTRUMENT}/'
                  f'{project}_{label}_evaluation.json')
    scored = json.loads((ROOT / evaluation).read_text(encoding='utf-8'))['metadata']['input_sha256']
    present = hashlib.sha256((ROOT / RECORDS / label / f'{project}_d4d.yaml').read_bytes()).hexdigest()
    if present == scored:
        return []
    provenance = yaml.safe_load((ROOT / f'{RECORDS}_core' / label / f'{project}_provenance.yaml')
                                .read_text(encoding='utf-8'))
    return dates_of(scored, present, provenance.get('dispositions'), evaluation)


def note(project, dates):
    box = ('background: #fff6e0; color: #2b2410; border: 1px solid #d9b45b; border-radius: 6px; '
           'padding: 12px 18px; margin: 16px 0 24px; font: 15px/1.5 system-ui, sans-serif;')
    style = 'color: #174c77; text-decoration: underline;'
    when = ' and '.join(dates)
    return (f'''{START.decode()}
<aside role="note" style="{box}">
  <p style="margin: 0;"><strong>Scored before later corrections.</strong> The text of this datasheet was corrected on {when} (UTC), after this evaluation. The scores, findings and quotations here describe the earlier text, so some may not match the <a href="{project}_d4d.html" style="{style}">current datasheet</a>. The corrections are described in the <a href="{link.RECORD_URLS[project]}" style="{style}">selection record</a>.</p>
</aside>
{END.decode()}
''').encode('utf-8')


def expected_bytes(data, project, label, rubric):
    """The page as it should be: with the one note after its heading, or without any."""
    if data.count(HEADING[rubric]) != 1:
        raise ValueError('expected exactly one page heading')
    dates = correction_dates(project, label, rubric)
    if not dates:
        if START in data or END in data:
            raise ValueError('a correction note on a page whose datasheet is as scored')
        return data
    block = note(project, dates)
    position = data.index(HEADING[rubric]) + len(HEADING[rubric])
    if START in data or END in data:
        if data.count(START) != 1 or data.count(END) != 1 or data[position:position + len(block)] != block:
            raise ValueError('the correction note is malformed or differs from the expected one')
        return data
    return data[:position] + block + data[position:]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='write nothing; exit 1 if a note is missing')
    parser.add_argument('--project', choices=render.PROJECTS)
    args = parser.parse_args()
    if Path.cwd().resolve() != ROOT:
        parser.error('run from the repository root, as page_label() reads a relative path')
    plans, noted = [], 0
    for project in ((args.project,) if args.project else render.PROJECTS):
        label = render.page_label(project)
        for rubric, suffixes in render.OUTPUTS.items():
            for suffix in suffixes:
                path = ROOT / render.RELEASE / f'{project}{suffix}.html'
                original = path.read_bytes()
                try:
                    expected = expected_bytes(original, project, label, rubric)
                except ValueError as error:
                    parser.exit(2, f'{path.name}: {error}\n')
                noted += START in expected
                plans.append((path, original, expected))
    missing = sum(original != expected for _, original, expected in plans)
    if not args.check:
        for path, original, expected in plans:
            if original != expected:
                path.write_bytes(expected)
                if path.read_bytes() != expected:
                    raise RuntimeError(f'write verification failed: {path.name}')
    print(f'Checked {len(plans)} pages; {noted} need a note; {"missing" if args.check else "inserted"} notes: {missing}')
    return int(bool(missing)) if args.check else 0


if __name__ == '__main__':
    raise SystemExit(main())
