#!/usr/bin/env python3
"""Prepare unapproved specificity evidence for issues 6512/6517, 2026-12-02.

Inputs: explicit local candidate/predecessor commits, retained frozen D128
evidence, and the unchanged historical approval chain. Outputs: fresh external
Git exports, one bounded scan per invocation, full ordered occurrence ledgers,
and a proposal that grants no approval. No activation, Git mutation, network,
provider call, or modification of historical helpers/fixtures is implemented.
The baseline scan is the canary; inspect its durable receipt before continuing.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from datetime import datetime, timezone
import importlib.util
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time


ROOT = Path(__file__).resolve().parents[2]
SELF = 'scripts/adhoc/compare_term_conformance_specificity_6517_20261202.py'
CORE = 'scripts/adhoc/compare_pr6325_d128_successor_20261124.py'
EXPORTER = 'scripts/adhoc/native_u5_inputs_20261108.py'
ACTIVE_FIXTURE = 'tests/fixtures/native_d128_pr6325_successor.json'
ACTIVE_SHA = 'c42a5bd39765bf511de20720f110424978b8fa1d5006caa7896abf4816eb842c'
MODES = ('baseline', 'approved-predecessor', 'predecessor', 'candidate')
KIND = 'term_conformance_specificity_candidate_v1'
# Set before importing the retained local utilities, even under a normal invocation.
sys.dont_write_bytecode = True


def utility():
    spec = importlib.util.spec_from_file_location('term_specificity_comparison_utilities', ROOT / CORE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def read_regular(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError('expected a regular evidence file: ' + str(path))
    return path.read_bytes()


def immutable_helpers(args, core):
    names = (SELF, CORE, EXPORTER, core.HISTORICAL_FIXTURE,
             core.PREDECESSOR_FIXTURE, ACTIVE_FIXTURE)
    pins = {}
    for name in names:
        raw = read_regular(ROOT / name)
        core.need(raw == core.git(args.repository, 'show', args.candidate + ':' + name),
                  'commit the exact helper/approval bytes before preparing: ' + name)
        pins[name] = core.sha(raw)
    core.need(pins[ACTIVE_FIXTURE] == ACTIVE_SHA, 'active historical successor changed')
    return pins


def approval_chain(core, evidence):
    historical, frozen = core.historical(read_regular(ROOT / core.HISTORICAL_FIXTURE), evidence)
    previous = core.predecessor_successor(read_regular(ROOT / core.PREDECESSOR_FIXTURE), historical)
    active = core.require_successor(read_regular(ROOT / ACTIVE_FIXTURE), ACTIVE_SHA,
                                    historical, previous)
    return historical, active, frozen


def export_tools(args, core, active):
    """Retain exactly the already approved scanner assets, with no source overlay."""
    commit = active['tool_commit']
    assets = core.assets(args.repository, commit)
    core.need(core.same(assets, active['tool_assets_sha256']), 'approved tool commit differs from its fixture')
    root = args.output / 'approved-tool'
    root.mkdir()
    for relative, digest in assets.items():
        raw = core.git(args.repository, 'show', commit + ':' + relative)
        core.need(core.sha(raw) == digest, 'approved scanner asset hash differs')
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('xb') as stream:
            stream.write(raw)
    return {'commit': commit, 'root': str(root), 'assets_sha256': assets}


def prepare(args, core):
    core.need(not args.output.exists() and not args.output.is_symlink(), 'prepare requires a fresh output directory')
    core.need(args.frozen_evidence is not None, '--prepare requires --frozen-evidence')
    pins = immutable_helpers(args, core)
    frozen_raw = read_regular(args.frozen_evidence)
    historical, active, frozen = approval_chain(core, frozen_raw)
    core.need(args.predecessor != args.candidate and args.predecessor != core.BASELINE,
              'predecessor must be distinct from candidate and historical baseline')
    core.need(core.git(args.repository, 'merge-base', args.predecessor, args.candidate).decode().strip()
              == args.predecessor, 'predecessor must be an ancestor of the candidate')
    for row in frozen.values():
        identity = row['source']
        core.need(core.git(args.repository, 'rev-parse', identity['commit'] + '^{tree}').decode().strip()
                  == identity['tree'], 'frozen source tree differs from local Git')
        core.need(core.sha(core.git(args.repository, 'ls-tree', '-r', '-z', identity['commit']))
                  == identity['committed_roster_sha256'], 'frozen source roster differs from local Git')
    args.output.mkdir()
    (args.output / 'exports').mkdir()
    evidence = args.output / 'frozen-evidence.json'
    with evidence.open('xb') as stream:
        stream.write(frozen_raw)
    core.need(read_regular(evidence) == frozen_raw, 'retained frozen evidence readback differs')
    exporter = core.exporter(args.repository, args.output)
    sources = {}
    for name, commit in (('baseline', core.BASELINE), ('predecessor', args.predecessor),
                         ('candidate', args.candidate)):
        label = 'scanner-candidate-' + commit[:9]
        exporter.materialize(label, commit, exporter.BASE_SCAN_PATHS)
        tree, manifest = exporter.checked_scanner_input(label, commit)
        sources[name] = {'label': label, 'tree': str(tree),
            'identity': core.source_identity(args.repository, manifest),
            'manifest_sha256': core.sha(read_regular(tree.parent / 'manifest.json')),
            'entry_count': manifest['entry_count'], 'total_blob_bytes': manifest['total_blob_bytes']}
    core.need(core.same(sources['baseline']['identity'], historical['baseline']), 'historical baseline export differs')
    plan = {'kind': KIND, 'version': 1, 'status': 'prepared_not_approved',
        'repository': str(args.repository), 'candidate_commit': args.candidate,
        'predecessor_commit': args.predecessor, 'helper_assets_sha256': pins,
        'sources': sources, 'candidate_tool_assets_sha256': core.assets(args.repository, args.candidate),
        'approved_tool': export_tools(args, core, active),
        'historical_fixture_sha256': core.HISTORICAL_SHA,
        'active_successor_sha256': ACTIVE_SHA, 'frozen_evidence_sha256': core.EVIDENCE_SHA,
        'scan_order': list(MODES), 'timeout_seconds': args.timeout_seconds,
        'scope': 'Diagnostic evidence only; historical decisions unchanged; no approval or activation.'}
    print(json.dumps({'plan': core.save(args.output / 'plan.json', plan), 'approved': False}, sort_keys=True))


def checked_plan(args, core):
    raw = read_regular(args.output / 'plan.json')
    core.need(args.plan_sha256 is not None and core.sha(raw) == args.plan_sha256, 'explicit plan SHA256 differs')
    plan = core.decode(raw)
    core.need(plan['kind'] == KIND and plan['version'] == 1
              and plan['candidate_commit'] == args.candidate and plan['predecessor_commit'] == args.predecessor
              and plan['repository'] == str(args.repository), 'plan selection differs')
    core.need(core.same(plan['helper_assets_sha256'], immutable_helpers(args, core)), 'helper identity changed')
    historical, active, frozen = approval_chain(core, read_regular(args.output / 'frozen-evidence.json'))
    exporter = core.exporter(args.repository, args.output)
    for name, commit in (('baseline', core.BASELINE), ('predecessor', args.predecessor),
                         ('candidate', args.candidate)):
        row = plan['sources'][name]
        tree, manifest = exporter.checked_scanner_input(row['label'], commit)
        core.need(row['tree'] == str(tree) and core.same(row['identity'], core.source_identity(args.repository, manifest))
                  and row['manifest_sha256'] == core.sha(read_regular(tree.parent / 'manifest.json')),
                  'source export identity differs: ' + name)
    core.need(core.same(plan['candidate_tool_assets_sha256'], core.assets(args.repository, args.candidate)),
              'candidate scanner identity changed')
    approved = plan['approved_tool']
    tool_root = args.output / 'approved-tool'
    core.need(approved['root'] == str(tool_root) and approved['commit'] == active['tool_commit']
              and core.same(approved['assets_sha256'], active['tool_assets_sha256']), 'approved scanner selection differs')
    actual = {path.relative_to(tool_root).as_posix() for path in tool_root.rglob('*') if path.is_file()}
    core.need(actual == set(approved['assets_sha256']), 'approved scanner export roster differs')
    for relative, digest in approved['assets_sha256'].items():
        path = tool_root / relative
        core.need(path.resolve() == path and core.sha(read_regular(path)) == digest, 'approved scanner export changed')
    core.need(plan['scan_order'] == list(MODES) and type(plan['timeout_seconds']) is int
              and 1 <= plan['timeout_seconds'] <= 1800, 'unsupported scan order or timeout')
    return plan, historical, active, frozen


def selection(plan, name, core):
    source = 'predecessor' if name == 'approved-predecessor' else name
    root = (Path(plan['approved_tool']['root']) if name == 'approved-predecessor'
            else Path(plan['sources']['candidate']['tree']))
    assets = (plan['approved_tool']['assets_sha256'] if name == 'approved-predecessor'
              else plan['candidate_tool_assets_sha256'])
    return source, root / core.SKILL / 'scan.py', assets


def load_scan(args, core, plan, name):
    directory = args.output / name
    row = core.decode(read_regular(directory / 'run.json'))
    source, _tool, assets = selection(plan, name, core)
    core.need(row['name'] == name and row['plan_sha256'] == args.plan_sha256
              and core.same(row['source_identity'], plan['sources'][source]['identity'])
              and core.same(row['tool_assets_sha256'], assets), 'scan selection differs')
    core.need(type(row['returncode']) is int and row['returncode'] in (0, 1)
              and row['derivation_complete'] is True and row['source_unchanged'] is True
              and row.get('timed_out') is False, 'scan is incomplete or failed: ' + name)
    raw = read_regular(directory / 'scan.json')
    core.need(core.sha(raw) == row['scan_sha256'], 'full scanner report changed')
    document = core.decode(raw)
    core.need(document.get('self_test', {}).get('passed') is True, 'scanner self-test did not pass')
    arrays = {key: document[key] for key in core.ARRAYS}
    core.array_shape(arrays)
    core.need(core.same(arrays, row['arrays']), 'retained full arrays differ')
    for stream in ('stdout', 'stderr'):
        core.need(core.sha(read_regular(directory / (stream + '.txt'))) == row[stream + '_sha256'],
                  'scan stream changed: ' + stream)
    core.need(core.sha(read_regular(directory / 'scan.md')) == row['markdown_sha256'],
              'scanner Markdown report changed')
    return row


def stop_group(child):
    if child is None:
        return
    if child.poll() is None:
        try:
            os.killpg(child.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        try:
            child.wait(timeout=5)
        except subprocess.TimeoutExpired:
            pass
    # A scanner child could exit before its descendants. The session created
    # for this one invocation owns the whole group; no descendants may outlive it.
    try:
        os.killpg(child.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    child.wait(timeout=5)


def scan(args, core):
    plan, _historical, _active, _frozen = checked_plan(args, core)
    name = args.scan
    for previous in MODES[:MODES.index(name)]:
        load_scan(args, core, plan, previous)
    source, tool, assets = selection(plan, name, core)
    directory = args.output / name
    directory.mkdir()
    command = [sys.executable, '-P', '-B', str(tool), '--root', plan['sources'][source]['tree'],
        '--report', str(directory / 'scan.md'), '--json', str(directory / 'scan.json'),
        '--tokens', str(tool.with_name('tokens.yaml')), '--exceptions', str(tool.with_name('exceptions.yaml')),
        '--full-json']
    environment = dict(core.ENV, PYTHONDONTWRITEBYTECODE='1', PYTHONNOUSERSITE='1',
                       PIP_NO_INDEX='1', UV_OFFLINE='1')
    for key in ('HOME', 'TMPDIR', 'VIRTUAL_ENV'):
        if key in os.environ:
            environment[key] = os.environ[key]
    started = time.monotonic()
    row = {'name': name, 'plan_sha256': args.plan_sha256, 'command': command,
        'source_identity': plan['sources'][source]['identity'], 'tool_assets_sha256': assets,
        'started_at': datetime.now(timezone.utc).isoformat(), 'timeout_seconds': plan['timeout_seconds'],
        'interpreter': {'executable': sys.executable, 'version': sys.version},
        'returncode': None, 'timed_out': False, 'derivation_complete': False, 'source_unchanged': False}
    child = None
    failure = None
    try:
        with (directory / 'stdout.txt').open('xb') as stdout, (directory / 'stderr.txt').open('xb') as stderr:
            try:
                child = subprocess.Popen(command, cwd=plan['sources'][source]['tree'], env=environment,
                    stdout=stdout, stderr=stderr, start_new_session=True)
                child.wait(timeout=plan['timeout_seconds'])
            finally:
                stop_group(child)
        row['returncode'] = child.returncode
        if row['returncode'] in (0, 1):
            raw = read_regular(directory / 'scan.json')
            document = core.decode(raw)
            arrays = {key: document[key] for key in core.ARRAYS}
            core.array_shape(arrays)
            core.need(document.get('self_test', {}).get('passed') is True, 'scanner self-test failed')
            row.update(arrays=arrays, scan_sha256=core.sha(raw), derivation_complete=True)
    except BaseException as error:
        failure = error
        row['timed_out'] = isinstance(error, subprocess.TimeoutExpired)
        row['returncode'] = child.returncode if child is not None else None
        row['failure'] = type(error).__name__ + ': ' + str(error)
    try:
        checked_plan(args, core)
        row['source_unchanged'] = True
    except BaseException as error:
        failure = failure or error
        row['source_check_failure'] = type(error).__name__ + ': ' + str(error)
    row['seconds'] = time.monotonic() - started
    row['finished_at'] = datetime.now(timezone.utc).isoformat()
    for stream in ('stdout', 'stderr'):
        path = directory / (stream + '.txt')
        row[stream + '_sha256'] = core.sha(read_regular(path)) if path.is_file() else None
    markdown = directory / 'scan.md'
    row['markdown_sha256'] = core.sha(read_regular(markdown)) if markdown.is_file() else None
    receipt = core.save(directory / 'run.json', row)
    print(json.dumps({'receipt': receipt, 'derivation_complete': row['derivation_complete'],
                     'returncode': row['returncode'], 'approved': False}, sort_keys=True))
    if failure is not None:
        raise failure
    load_scan(args, core, plan, name)


def reconstruct(core, approved, baseline):
    """Rebuild the active approved occurrences, never infer approval from a count."""
    arrays = {}
    for name in core.ARRAYS:
        old, ledger = baseline[name], approved['arrays'][name]
        core.need(core.sha(core.encoded(old)) == ledger['before_sha256'], 'approved baseline differs')
        rows = [None] * ledger['after_count']
        for left, right in ledger['exact_matches']:
            core.need(rows[right] is None, 'duplicate approved occurrence')
            rows[right] = deepcopy(old[left])
        for kind in ('relocations', 'changed_fields', 'added'):
            for row in ledger[kind]:
                core.need(rows[row['after_index']] is None, 'duplicate approved occurrence')
                rows[row['after_index']] = deepcopy(row['after'])
        core.validate_array(old, rows, ledger)
        arrays[name] = rows
    return arrays


def compare(args, core):
    plan, historical, active, frozen = checked_plan(args, core)
    runs = {name: load_scan(args, core, plan, name) for name in MODES}
    baseline = frozen['baseline']['arrays']
    approved = reconstruct(core, active, baseline)
    pairs = (
        ('frozen_baseline_to_candidate_tool_baseline', baseline, runs['baseline']['arrays']),
        ('active_approval_to_approved_tool_predecessor', approved, runs['approved-predecessor']['arrays']),
        ('approved_tool_to_candidate_tool_on_predecessor', runs['approved-predecessor']['arrays'], runs['predecessor']['arrays']),
        ('candidate_tool_predecessor_to_candidate', runs['predecessor']['arrays'], runs['candidate']['arrays']),
        ('active_approval_to_candidate', approved, runs['candidate']['arrays']),
        ('candidate_tool_baseline_to_candidate', runs['baseline']['arrays'], runs['candidate']['arrays']))
    legs = [core.compare(label, before, after) for label, before, after in pairs]
    blockers = []
    if not legs[0]['exact_arrays_equal']:
        blockers.append('candidate scanner changes the frozen historical baseline')
    if not legs[1]['exact_arrays_equal']:
        blockers.append('predecessor source no longer matches the active approved arrays')
    for name, row in runs.items():
        if not core.same(row['arrays']['violations'], historical['exact_violations']):
            blockers.append(name + ': exact historical violation objects differ')
    tool_delta = [{'path': name, 'before_sha256': active['tool_assets_sha256'].get(name),
                   'after_sha256': plan['candidate_tool_assets_sha256'].get(name)}
                  for name in sorted(set(active['tool_assets_sha256']) | set(plan['candidate_tool_assets_sha256']))
                  if active['tool_assets_sha256'].get(name) != plan['candidate_tool_assets_sha256'].get(name)]
    report = {'kind': KIND + '_comparison', 'version': 1, 'approved': False,
        'status': 'complete_diagnostic_pending_review', 'blockers': blockers,
        'plan_sha256': args.plan_sha256, 'historical_owner_decision_changed': False,
        'historical_fixture_sha256': core.HISTORICAL_SHA, 'active_successor_sha256': ACTIVE_SHA,
        'frozen_evidence_sha256': core.EVIDENCE_SHA, 'source_manifests': plan['sources'],
        'helper_assets_sha256': plan['helper_assets_sha256'], 'tool_asset_delta': tool_delta,
        'new_runs': runs, 'comparisons': legs, 'fresh_scan_count': len(MODES),
        'interpretation': 'Complete ordered objects and duplicate occurrences retained. No new approval is asserted.'}
    receipt = core.save(args.output / 'comparison.json', report)
    proposal = {'kind': KIND + '_proposal', 'version': 1, 'approved': False,
        'status': 'blocked_pending_review' if blockers else 'complete_pending_review',
        'review_reference': None, 'blockers': blockers, 'candidate_commit': args.candidate,
        'predecessor_commit': args.predecessor, 'plan_sha256': args.plan_sha256,
        'comparison_evidence_sha256': receipt['sha256'], 'historical_owner_decision_changed': False,
        'historical_fixture_sha256': core.HISTORICAL_SHA, 'active_successor_sha256': ACTIVE_SHA,
        'frozen_evidence_sha256': core.EVIDENCE_SHA,
        'baseline': plan['sources']['baseline']['identity'],
        'reference_candidate': plan['sources']['candidate']['identity'],
        'tool_commit': args.candidate, 'tool_assets_sha256': plan['candidate_tool_assets_sha256'],
        'tool_asset_delta': tool_delta, 'arrays': legs[5]['arrays'],
        'predecessor': {'successor_sha256': ACTIVE_SHA, 'delta': legs[4]['arrays']},
        'implementation_delta': legs[3]['arrays'], 'instrumentation_delta': legs[2]['arrays'],
        'exact_historical_violations': historical['exact_violations'],
        'disposition': 'Every difference remains pending independent review; this file cannot activate a gate.'}
    proposal_receipt = core.save(args.output / 'successor-proposal.json', proposal)
    print(json.dumps({'comparison': receipt, 'proposal': proposal_receipt,
                     'blockers': blockers, 'approved': False}, sort_keys=True))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repository', type=Path, default=ROOT)
    parser.add_argument('--candidate', required=True)
    parser.add_argument('--predecessor', required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--frozen-evidence', type=Path)
    parser.add_argument('--plan-sha256')
    parser.add_argument('--timeout-seconds', type=int, default=600)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--prepare', action='store_true')
    mode.add_argument('--scan', choices=MODES)
    mode.add_argument('--compare', action='store_true')
    args = parser.parse_args()
    args.repository, args.output = args.repository.absolute(), args.output.absolute()
    core = utility()
    core.full_sha(args.candidate)
    core.full_sha(args.predecessor)
    core.need(args.repository == args.repository.resolve() and args.output == args.output.resolve(),
              'repository and output must use physical paths')
    core.need(not args.output.is_relative_to(args.repository), 'evidence output must be outside the repository')
    core.need(1 <= args.timeout_seconds <= 1800, 'scan timeout must be within 1..1800 seconds')
    if args.prepare:
        prepare(args, core)
    elif args.scan:
        scan(args, core)
    else:
        compare(args, core)


if __name__ == '__main__':
    main()
