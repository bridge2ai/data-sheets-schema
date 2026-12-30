#!/usr/bin/env python3
"""Render the current rubric evaluations of the release datasheets as site pages.

Purpose: the site's evaluation pages (html_output/<PROJECT>_evaluation*.html)
showed December 2025 scores of older records. This renders the root-scope-v6
Rubric10 and Rubric20 results of each project's canonical release record, the
record that the site's <PROJECT>_d4d.html page shows, with the repository's own
renderers. It writes them to data/d4d_html/concatenated/claudecode_release/,
which make gendoc copies to the site after the older agent pages, so these pages
replace the older ones by name.
Inputs: the label shown by data/d4d_html/concatenated/claudecode_release/
<PROJECT>_d4d.html, and data/evaluation_llm/rubric{10,20}_semantic/label_aware/
<INSTRUMENT>/<PROJECT>_<label>_evaluation.json.
Outputs: <PROJECT>_evaluation.html and <PROJECT>_evaluation_rubric10.html
(Rubric10) and <PROJECT>_evaluation_rubric20.html (Rubric20) for each project.
Run from the repository root with the repository's src on the import path.
Lead session, 2026-11-30, for the review email on the final datasheets.
PR 6483 and issue 6484: retain v6 evaluation content and deterministic pages.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

# Until 2026-12-30: '2026-11-25_codex-gpt-6-astra-ultra-fast_root-scope-v6'. The five December records were corrected
# after those scorings and scored again, as corrected, by another evaluator; the pages show the scores of the present texts.
INSTRUMENT = '2026-12-30_codex-gpt-6.3-astra-xhigh_root-scope-v6'
PROJECTS = ('AI_READI', 'CHORUS', 'CM4AI', 'VOICE', 'VOICE_PEDIATRIC')
RELEASE = Path('data/d4d_html/concatenated/claudecode_release')
LABEL = re.compile(r'20\d\d-\d\d-\d\d[a-z]?_[A-Za-z0-9.-]+_rep\d+')
OUTPUTS = {'rubric10': ('_evaluation', '_evaluation_rubric10'), 'rubric20': ('_evaluation_rubric20',)}


def page_label(project):
    labels = set(LABEL.findall((RELEASE / f'{project}_d4d.html').read_text(encoding='utf-8')))
    if len(labels) != 1:
        raise SystemExit(f'{project}: expected one label on its datasheet page, found {sorted(labels)}')
    return labels.pop()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project', choices=PROJECTS,
                        help='Render one canonical project as a canary; default: all five')
    parser.add_argument('--rubric', choices=OUTPUTS,
                        help='Render one rubric as a canary; default: both')
    args = parser.parse_args(argv)
    from data_sheets_schema.rendering import rubric10_semantic, rubric20_semantic
    renderers = {'rubric10': rubric10_semantic, 'rubric20': rubric20_semantic}
    for project in ((args.project,) if args.project else PROJECTS):
        label = page_label(project)
        for rubric, suffixes in OUTPUTS.items():
            if args.rubric and rubric != args.rubric:
                continue
            source = Path(f'data/evaluation_llm/{rubric}_semantic/label_aware/{INSTRUMENT}/{project}_{label}_evaluation.json')
            data = json.loads(source.read_text(encoding='utf-8'))
            expected = (project, label, f'{rubric}-semantic', INSTRUMENT)
            found = (data.get('project'), data.get('label'), data.get('rubric'), data.get('instrument_id'))
            if found != expected:
                raise SystemExit(f'{source}: expected {expected}, found {found}')
            score = data['overall_score']
            for suffix in suffixes:
                output = RELEASE / f'{project}{suffix}.html'
                renderers[rubric].render_evaluation_file(str(source), str(output))
                print(f"{output}\t{label}\t{rubric}\t{score['total_points']}/{score['max_points']}")


if __name__ == '__main__':
    main()
