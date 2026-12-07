#!/usr/bin/env python3
"""Compare the specificity scanner's D128 arrays on two commits, 2026-12-06.

Purpose: the Design B change (native cases off pull-request CI runs) edits the
bodies of required_checks and _authorizations in
src/data_sheets_schema/native_execution_registration_v2.py, the workflow, tests,
audits and docs. The D128 gate compares only the scanner's hits, violations and
test_dependencies arrays. This helper shows whether those three arrays are
identical on the base commit and the candidate commit, so that no D128
successor ledger is needed.

Inputs: --base and --candidate commit identities in this repository, and a fresh
--output directory outside the repository's protected trees. Each commit is
exported with scripts/adhoc/native_u5_inputs_20261108.py (the D128 test's own
path mask and blob checks) and scanned with that commit's own scan.py, invoked
exactly as tests/test_native_d128_scanner_comparison.py invokes it.
Outputs (under --output): exports/, scan-base/ and scan-candidate/ (scan.md,
scan.json, stdout, stderr, run.json) and comparison.json. Exit 0 only when both
scan.py runs return 1 (the lead's condition: 1, not 2), the scanner asset hashes
are identical and all three arrays are byte-identical as canonical JSON.

No provider, network, push or Git mutation; git archive and rev-parse only.
Serves: the Design B implementation brief of 2026-12-06 (CI job consolidation).
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
SKILL = '.claude/skills/d4d-generation-specificity-audit'
ARRAYS = ('hits', 'violations', 'test_dependencies')


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'),
                      ensure_ascii=False, allow_nan=False).encode('utf-8')


def scan(tree, tool, output):
    output.mkdir()
    env = {key: os.environ[key] for key in ('PATH', 'HOME', 'TMPDIR', 'VIRTUAL_ENV') if key in os.environ}
    env.update(PYTHONDONTWRITEBYTECODE='1', PYTHONNOUSERSITE='1', PIP_NO_INDEX='1', UV_OFFLINE='1')
    command = [sys.executable, '-P', '-B', str(tool), '--root', str(tree),
               '--report', str(output / 'scan.md'), '--json', str(output / 'scan.json'),
               '--tokens', str(tool.with_name('tokens.yaml')),
               '--exceptions', str(tool.with_name('exceptions.yaml')), '--full-json']
    result = subprocess.run(command, cwd=tree, env=env, capture_output=True, timeout=900)
    (output / 'stdout.txt').write_bytes(result.stdout)
    (output / 'stderr.txt').write_bytes(result.stderr)
    arrays = None
    if result.returncode in (0, 1):
        document = json.loads((output / 'scan.json').read_bytes())
        arrays = {name: document[name] for name in ARRAYS}
    row = {'returncode': result.returncode, 'derivation_complete': arrays is not None}
    (output / 'run.json').write_text(json.dumps(row, indent=2, sort_keys=True) + '\n')
    return row, arrays


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', required=True)
    parser.add_argument('--candidate', required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    if output.exists():
        parser.error('--output must be a fresh directory')
    if str(output).startswith(('/tmp', '/private/tmp')):
        parser.error('--output must not be under /tmp')
    output.mkdir(parents=True)
    os.environ['D4D_U5_INPUT_ROOT'] = str(output / 'exports')
    (output / 'exports').mkdir()
    sys.path[:0] = [str(ROOT), str(ROOT / 'src')]
    from scripts.adhoc import native_u5_inputs_20261108 as inputs
    inputs.SCRATCH = output / 'exports'
    report = {'base': {}, 'candidate': {}}
    arrays = {}
    for side, ref in (('base', args.base), ('candidate', args.candidate)):
        commit = inputs.git('rev-parse', '--verify', ref + '^{commit}').decode().strip()
        label = 'scanner-candidate-' + commit[:9]
        inputs.materialize(label, commit, inputs.BASE_SCAN_PATHS)
        tree, manifest = inputs.checked_scanner_input(label, commit)
        names = inputs.git('ls-tree', '-r', '--name-only', commit, '--', SKILL).decode().splitlines()
        assets = {name: hashlib.sha256((tree / name).read_bytes()).hexdigest() for name in names}
        row, arrays[side] = scan(tree, tree / SKILL / 'scan.py', output / ('scan-' + side))
        report[side] = {'commit': commit, 'commit_tree': manifest['commit_tree'],
                        'entry_count': manifest['entry_count'], 'tool_assets_sha256': assets, **row}
        if arrays[side] is not None:
            report[side]['counts'] = {name: len(arrays[side][name]) for name in ARRAYS}
            report[side]['sha256'] = {name: hashlib.sha256(encoded(arrays[side][name])).hexdigest()
                                      for name in ARRAYS}
    identical = {}
    if arrays['base'] is not None and arrays['candidate'] is not None:
        identical = {name: encoded(arrays['base'][name]) == encoded(arrays['candidate'][name])
                     for name in ARRAYS}
    report['tool_assets_identical'] = (report['base'].get('tool_assets_sha256')
                                       == report['candidate'].get('tool_assets_sha256'))
    report['arrays_identical'] = identical
    report['both_returncodes_one'] = all(report[side].get('returncode') == 1 for side in ('base', 'candidate'))
    report['passed'] = (bool(identical) and all(identical.values()) and report['tool_assets_identical']
                        and report['both_returncodes_one'])
    (output / 'comparison.json').write_text(json.dumps(report, indent=2, sort_keys=True) + '\n')
    print(json.dumps({key: report[key] for key in ('passed', 'arrays_identical', 'tool_assets_identical',
                                                   'both_returncodes_one')}
                     | {side: report[side].get('counts') for side in ('base', 'candidate')}
                     | {side + '_returncode': report[side].get('returncode') for side in ('base', 'candidate')},
                     sort_keys=True))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
