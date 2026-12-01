#!/usr/bin/env python3
"""Mark eight retained evaluation pages as historical for issue 6485, 2026-11-30.

Inputs: four v5 evaluation HTML files in src/html/output and four interleaved
HTML files in data/d4d_html/concatenated/claudecode_agent, listed in TARGETS.
Outputs: those same eight files, with one inline notice inserted before the
heading; every original byte is preserved. --check is read-only and exits 1
if any notice is missing. --file selects one listed path for a canary.
Run again to verify idempotence; unexpected existing markers are refused.
"""
import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROJECTS = ('AI_READI', 'CHORUS', 'CM4AI', 'VOICE')
TARGETS = {}
for project in PROJECTS:
    old_name = 'AI-READI' if project == 'AI_READI' else project
    TARGETS[f'src/html/output/D4D_-_{old_name}_v5_evaluation.html'] = (project, False)
    TARGETS[f'data/d4d_html/concatenated/claudecode_agent/{project}_d4d_interleaved.html'] = (project, True)
START = b'<!-- historical-evaluation-notice-6485 -->'
END = b'<!-- end-historical-evaluation-notice-6485 -->'


def notice(project, interleaved):
    subject = 'an earlier datasheet and evaluation' if interleaved else 'an earlier evaluation'
    link_style = 'color: #174c77; text-decoration: underline;'
    return (f'''\n{START.decode()}
<aside role="note" aria-label="Historical evaluation" style="background: #fff4cf; color: #30270f; border: 2px solid #94701c; border-radius: 6px; padding: 16px 20px; margin: 0 0 24px; font: 16px/1.5 system-ui, sans-serif;">
  <strong style="display: block; font-size: 1.15em; margin-bottom: 6px;">Historical evaluation — retained record</strong>
  <p style="margin: 0;">This page shows {subject}. The evaluation used an older rubric version (Rubric20 out of 84). This page is kept as a record.</p>
  <p style="margin: 8px 0 0;">Current pages: <a href="{project}_d4d.html" style="{link_style}">Datasheet</a> · <a href="{project}_evaluation_rubric10.html" style="{link_style}">Rubric10 evaluation</a> · <a href="{project}_evaluation_rubric20.html" style="{link_style}">Rubric20 evaluation</a>.</p>
</aside>
{END.decode()}
''').encode('utf-8')


def expected_bytes(data, project, interleaved):
    anchor = b'<div class="wrap">' if interleaved else b'<div class="container">'
    if data.count(anchor) != 1:
        raise ValueError('Expected exactly one page container')
    position = data.index(anchor) + len(anchor)
    block = notice(project, interleaved)
    if START in data or END in data:
        if data.count(START) != 1 or data.count(END) != 1 or data[position:position + len(block)] != block:
            raise ValueError('Existing historical notice is malformed or differs from the expected block')
        return data
    return data[:position] + block + data[position:]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='Verify exact notices without writing')
    parser.add_argument('--file', choices=tuple(TARGETS), help='Select one page for a canary')
    args = parser.parse_args()
    selected = (args.file,) if args.file else tuple(TARGETS)
    plans = []
    for relative in selected:
        path = ROOT / relative
        original = path.read_bytes()
        project, interleaved = TARGETS[relative]
        try:
            expected = expected_bytes(original, project, interleaved)
        except ValueError as error:
            parser.exit(2, f'{relative}: {error}\n')
        plans.append((path, original, expected))
    missing = sum(original != expected for _, original, expected in plans)
    if args.check:
        print(f'Checked {len(plans)} pages; missing notices: {missing}')
        return int(bool(missing))
    for path, original, expected in plans:
        if original != expected:
            path.write_bytes(expected)
            if path.read_bytes() != expected:
                raise RuntimeError(f'Write verification failed: {path.relative_to(ROOT)}')
    print(f'Checked {len(plans)} pages; inserted notices: {missing}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
