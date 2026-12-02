#!/usr/bin/env python3
"""Validate/activate an independently reviewed compact D128 successor, 2026-12-02.

Purpose: issues 6512/6517, finite optional-term producer proof. Inputs: exact
proposal/comparison/review hashes, candidate commit, and unchanged historical
fixtures. Output on explicit invocation: one fresh compact successor fixture
and the sole previously unset gate pin. This helper never supplies its own
review, runs scans, contacts providers, or changes historical approvals.
Pure validation reconstructs old approved occurrences from the actual baseline
and checks every new occurrence; full historical arrays are not duplicated.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import importlib.util
import json
import os
from pathlib import Path
import re
import sys

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
SELF = 'scripts/adhoc/review_term_conformance_specificity_6517_20261202.py'
CORE = 'scripts/adhoc/compare_pr6325_d128_successor_20261124.py'
ACTIVE_FIXTURE = 'tests/fixtures/native_d128_pr6325_successor.json'
ACTIVE_SHA = 'c42a5bd39765bf511de20720f110424978b8fa1d5006caa7896abf4816eb842c'
GATE = 'tests/test_native_d128_scanner_comparison.py'
FIXTURE = 'tests/fixtures/native_d128_term_conformance_successor.json'
INACTIVE = b'TERM_SUCCESSOR_SHA256 = None\n'
KIND = 'term_conformance_d128_reviewed_successor'
CANDIDATE_KIND = 'term_conformance_specificity_candidate_v1'
SCOPE = 'Exact optional-term producer transport proof; historical scientific decisions and exceptions unchanged.'
LEDGER_KEYS = {'before_count', 'after_count', 'before_sha256', 'after_sha256',
               'exact_matches', 'relocations', 'changed_fields', 'removed', 'added'}
LEG_NAMES = (
    'frozen_baseline_to_candidate_tool_baseline',
    'active_approval_to_approved_tool_predecessor',
    'approved_tool_to_candidate_tool_on_predecessor',
    'candidate_tool_predecessor_to_candidate',
    'active_approval_to_candidate',
    'candidate_tool_baseline_to_candidate',
)
_spec = importlib.util.spec_from_file_location('term_successor_retained_core', ROOT / CORE)
core = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(core)


def digest(value):
    core.need(type(value) is str and re.fullmatch('[0-9a-f]{64}', value) is not None,
              'exact SHA256 required')
    return value


def index(value, count):
    core.need(type(value) is int and 0 <= value < count, 'invalid occurrence index')
    return value


def ledger_shape(ledger, *, compact=False):
    allowed = LEDGER_KEYS if compact else LEDGER_KEYS | {'positional_differences', 'exact_arrays_equal'}
    core.need(type(ledger) is dict and LEDGER_KEYS <= set(ledger) <= allowed, 'incomplete or extra ledger fields')
    for key in ('before_count', 'after_count'):
        core.need(type(ledger[key]) is int and ledger[key] >= 0, 'invalid occurrence count')
    for key in ('before_sha256', 'after_sha256'):
        digest(ledger[key])
    for key in ('exact_matches', 'relocations', 'changed_fields', 'removed', 'added'):
        core.need(type(ledger[key]) is list, 'occurrence list required')


def rebuild_array(before, ledger):
    """Strictly reconstruct by occurrence, then verify the entire old/new ledger."""
    core.need(type(before) is list and all(type(row) is dict for row in before), 'object array required')
    ledger_shape(ledger)
    core.need(len(before) == ledger['before_count'] and core.sha(core.encoded(before)) == ledger['before_sha256'],
              'baseline ordered array differs')
    count = ledger['after_count']
    core.need(count == sum(len(ledger[key]) for key in ('exact_matches', 'relocations', 'changed_fields', 'added')),
              'incomplete new occurrence accounting')
    placed = {}
    def place(position, row):
        position = index(position, count)
        core.need(position not in placed and type(row) is dict, 'duplicate or malformed new occurrence')
        placed[position] = deepcopy(row)
    for pair in ledger['exact_matches']:
        core.need(type(pair) is list and len(pair) == 2, 'invalid exact pair')
        place(pair[1], before[index(pair[0], len(before))])
    for kind in ('relocations', 'changed_fields', 'added'):
        for row in ledger[kind]:
            required = {'after_index', 'after'} if kind == 'added' else {
                'before_index', 'after_index', 'before', 'after', 'differing_fields'}
            core.need(type(row) is dict and set(row) == required, 'malformed changed occurrence')
            if kind != 'added':
                index(row['before_index'], len(before))
                core.need(type(row['before']) is dict and type(row['differing_fields']) is list,
                          'malformed old occurrence')
            place(row['after_index'], row['after'])
    for row in ledger['removed']:
        core.need(type(row) is dict and set(row) == {'before_index', 'before'}
                  and type(row['before']) is dict, 'malformed removed occurrence')
        index(row['before_index'], len(before))
    core.need(len(placed) == count, 'missing new occurrence')
    after = [placed[position] for position in range(count)]
    core.validate_array(before, after, ledger)
    return after


def predecessor_arrays(predecessor, baseline):
    core.need(type(predecessor) is dict and predecessor.get('kind') == 'pr6325_d128_reviewed_successor',
              'term successor requires the PR6325 predecessor')
    core.array_shape(baseline)
    core.need(type(predecessor.get('arrays')) is dict and set(predecessor['arrays']) == set(core.ARRAYS),
              'predecessor lacks complete arrays')
    return {name: rebuild_array(baseline[name], predecessor['arrays'][name]) for name in core.ARRAYS}


def tool_delta(before, after):
    core.need(type(before) is dict and type(after) is dict and set(before) == set(after),
              'scanner asset roster changed')
    for name, value in after.items():
        core.need(type(name) is str and name.startswith(core.SKILL + '/') and '..' not in Path(name).parts,
                  'scanner asset path differs')
        digest(value)
    delta = [{'path': name, 'before_sha256': before[name], 'after_sha256': after[name]}
             for name in sorted(after) if before[name] != after[name]]
    changed = {row['path'] for row in delta}
    core.need(core.SKILL + '/scan.py' in changed and changed <= {
        core.SKILL + '/scan.py', core.SKILL + '/SKILL.md'}, 'scanner change exceeds the finite transport-proof scope')
    return delta


def source_identity(value, historical):
    core.need(type(value) is dict and set(value) == set(historical['reference_candidate']),
              'source identity fields differ')
    core.full_sha(value['commit']); core.full_sha(value['tree'])
    digest(value['committed_roster_sha256']); digest(value['physical_inputs_sha256'])
    core.need(core.same(value['physical_input_mask'], historical['baseline']['physical_input_mask']),
              'source inventory scope changed')


def require_successor(raw, expected_sha, historical, predecessor):
    digest(expected_sha)
    core.need(type(historical) is dict and type(predecessor) is dict, 'historical chain objects required')
    core.need(core.sha(raw) == expected_sha, 'reviewed successor bytes changed')
    value = core.decode(raw)
    keys = {'kind', 'version', 'scope', 'historical_fixture_sha256', 'historical_evidence_sha256',
        'historical_owner_decision_changed', 'predecessor_successor_sha256', 'baseline',
        'reference_candidate', 'tool_commit', 'tool_assets_sha256', 'tool_asset_delta',
        'review_reference', 'review_sha256', 'proposal_sha256', 'comparison_evidence_sha256',
        'plan_sha256', 'exact_violations_sha256', 'frozen_baseline_unchanged',
        'approved_predecessor_unchanged', 'arrays'}
    core.need(type(value) is dict and set(value) == keys, 'compact successor fields differ')
    core.need(value['kind'] == KIND and type(value['version']) is int and value['version'] == 1
              and value['scope'] == SCOPE, 'successor review scope differs')
    core.need(value['historical_fixture_sha256'] == core.HISTORICAL_SHA
              and value['historical_evidence_sha256'] == core.EVIDENCE_SHA
              and value['historical_owner_decision_changed'] is False
              and value['predecessor_successor_sha256'] == ACTIVE_SHA
              and predecessor.get('kind') == 'pr6325_d128_reviewed_successor', 'historical approval chain changed')
    core.need(core.same(value['baseline'], historical['baseline'])
              and value['frozen_baseline_unchanged'] is True
              and value['approved_predecessor_unchanged'] is True, 'historical baseline or predecessor changed')
    violations = historical['exact_violations']
    core.need(type(violations) is list and len(violations) == 9
              and value['exact_violations_sha256'] == core.sha(core.encoded(violations)), 'exact nine violations changed')
    core.need(type(value['review_reference']) is str and bool(value['review_reference'].strip())
              and chr(64) not in value['review_reference'], 'plain independent review reference required')
    for key in ('review_sha256', 'proposal_sha256', 'comparison_evidence_sha256', 'plan_sha256'):
        digest(value[key])
    source_identity(value['reference_candidate'], historical)
    core.need(value['tool_commit'] == value['reference_candidate']['commit'], 'source/tool candidate identity differs')
    core.need(core.same(value['tool_asset_delta'], tool_delta(predecessor['tool_assets_sha256'], value['tool_assets_sha256'])),
              'scanner asset delta differs')
    core.need(type(value['arrays']) is dict and set(value['arrays']) == set(core.ARRAYS), 'complete successor arrays required')
    for name in core.ARRAYS:
        ledger = value['arrays'][name]
        ledger_shape(ledger, compact=True)
        old = predecessor['arrays'][name]
        core.need(ledger['before_count'] == old['after_count'] and ledger['before_sha256'] == old['after_sha256'],
                  'successor delta does not start at the predecessor')
    rebuild_array(violations, value['arrays']['violations'])
    core.need(value['arrays']['violations']['after_count'] == 9
              and value['arrays']['violations']['after_sha256'] == value['exact_violations_sha256'],
              'successor changes violation objects')
    return value


def require_delta_on_arrays(value, predecessor, baseline, candidate):
    core.array_shape(candidate)
    middle = predecessor_arrays(predecessor, baseline)
    for name in core.ARRAYS:
        ledger_shape(value['arrays'][name], compact=True)
        core.need(core.same(rebuild_array(middle[name], value['arrays'][name]), candidate[name]),
                  'candidate differs from reviewed ordered occurrences')
    core.need(len(candidate['violations']) == 9
              and core.same(baseline['violations'], middle['violations'])
              and core.same(candidate['violations'], baseline['violations'])
              and core.sha(core.encoded(candidate['violations'])) == value['exact_violations_sha256'],
              'exact nine violations changed')
    return middle


def compact_review(proposal_raw, comparison_raw, review_raw, *, candidate, review_reference, historical, predecessor):
    """Recompute every proposal leg before forming a separately reviewed fixture."""
    core.full_sha(candidate)
    proposal, comparison = core.decode(proposal_raw), core.decode(comparison_raw)
    pins = (candidate, core.sha(proposal_raw), core.sha(comparison_raw))
    text = review_raw.decode('utf-8')
    core.need(text.splitlines() and text.splitlines()[-1] == 'APPROVE'
              and all(pin in text for pin in pins), 'review must identify exact inputs and end with APPROVE')
    core.need(proposal.get('kind') == CANDIDATE_KIND + '_proposal'
              and proposal.get('approved') is False and proposal.get('review_reference') is None
              and proposal.get('status') == 'complete_pending_review' and proposal.get('blockers') == []
              and type(proposal.get('version')) is int and proposal['version'] == 1,
              'proposal is not a complete unapproved candidate')
    core.need(comparison.get('kind') == CANDIDATE_KIND + '_comparison'
              and comparison.get('approved') is False and comparison.get('blockers') == []
              and comparison.get('status') == 'complete_diagnostic_pending_review'
              and type(comparison.get('version')) is int and comparison['version'] == 1,
              'comparison is incomplete or blocked')
    for value in (proposal, comparison):
        core.need(value['historical_fixture_sha256'] == core.HISTORICAL_SHA
                  and value['active_successor_sha256'] == ACTIVE_SHA
                  and value['frozen_evidence_sha256'] == core.EVIDENCE_SHA
                  and value['historical_owner_decision_changed'] is False, 'comparison approval chain differs')
    core.need(proposal['candidate_commit'] == proposal['tool_commit'] == candidate
              and proposal['reference_candidate']['commit'] == candidate
              and proposal['comparison_evidence_sha256'] == core.sha(comparison_raw)
              and proposal['plan_sha256'] == comparison['plan_sha256'], 'proposal evidence identity differs')
    runs, sources = comparison['new_runs'], comparison['source_manifests']
    modes = {'baseline', 'approved-predecessor', 'predecessor', 'candidate'}
    core.need(type(runs) is dict and set(runs) == modes and type(comparison['fresh_scan_count']) is int
              and comparison['fresh_scan_count'] == 4, 'four complete scan receipts required')
    core.need(type(sources) is dict and set(sources) == {'baseline', 'predecessor', 'candidate'}, 'source roster differs')
    for selected in sources.values():
        core.need(type(selected) is dict and 'identity' in selected, 'source manifest identity required')
        source_identity(selected['identity'], historical)
    for name, run in runs.items():
        selected = 'predecessor' if name == 'approved-predecessor' else name
        expected_assets = predecessor['tool_assets_sha256'] if name == 'approved-predecessor' else proposal['tool_assets_sha256']
        core.need(type(run['returncode']) is int and run['returncode'] in (0, 1)
                  and run['derivation_complete'] is True and run['source_unchanged'] is True
                  and run['timed_out'] is False and run['name'] == name
                  and run['plan_sha256'] == proposal['plan_sha256']
                  and core.same(run['source_identity'], sources[selected]['identity'])
                  and core.same(run['tool_assets_sha256'], expected_assets), 'scan receipt identity/completion differs')
        core.array_shape(run['arrays'])
        for field in ('scan_sha256', 'stdout_sha256', 'stderr_sha256', 'markdown_sha256'):
            digest(run[field])
    baseline, after = runs['baseline']['arrays'], runs['candidate']['arrays']
    middle = predecessor_arrays(predecessor, baseline)
    for run in runs.values():
        core.need(core.same(run['arrays']['violations'], historical['exact_violations']), 'exact nine violations changed')
    pairs = ((baseline, baseline), (middle, runs['approved-predecessor']['arrays']),
        (runs['approved-predecessor']['arrays'], runs['predecessor']['arrays']),
        (runs['predecessor']['arrays'], after), (middle, after), (baseline, after))
    expected = [core.compare(label, old, new) for label, (old, new) in zip(LEG_NAMES, pairs)]
    core.need(core.same(comparison['comparisons'], expected)
              and expected[0]['exact_arrays_equal'] is True and expected[1]['exact_arrays_equal'] is True,
              'comparison legs differ from complete ordered arrays')
    core.need(core.same(proposal['arrays'], expected[5]['arrays'])
              and core.same(proposal['predecessor'], {'successor_sha256': ACTIVE_SHA, 'delta': expected[4]['arrays']})
              and core.same(proposal['implementation_delta'], expected[3]['arrays'])
              and core.same(proposal['instrumentation_delta'], expected[2]['arrays']), 'proposal occurrence ledgers differ')
    core.need(core.same(proposal['baseline'], historical['baseline'])
              and core.same(sources['baseline']['identity'], historical['baseline'])
              and core.same(proposal['reference_candidate'], sources['candidate']['identity'])
              and proposal['predecessor_commit'] == sources['predecessor']['identity']['commit']
              and core.same(proposal['exact_historical_violations'], historical['exact_violations']), 'proposal source identity differs')
    delta = tool_delta(predecessor['tool_assets_sha256'], proposal['tool_assets_sha256'])
    core.need(core.same(proposal['tool_asset_delta'], delta) and core.same(comparison['tool_asset_delta'], delta),
              'proposal scanner delta differs')
    value = dict(kind=KIND, version=1, scope=SCOPE, historical_fixture_sha256=core.HISTORICAL_SHA,
        historical_evidence_sha256=core.EVIDENCE_SHA, historical_owner_decision_changed=False,
        predecessor_successor_sha256=ACTIVE_SHA, baseline=proposal['baseline'],
        reference_candidate=proposal['reference_candidate'], tool_commit=candidate,
        tool_assets_sha256=proposal['tool_assets_sha256'], tool_asset_delta=delta,
        review_reference=review_reference, review_sha256=core.sha(review_raw),
        proposal_sha256=core.sha(proposal_raw), comparison_evidence_sha256=core.sha(comparison_raw),
        plan_sha256=proposal['plan_sha256'], exact_violations_sha256=core.sha(core.encoded(historical['exact_violations'])),
        frozen_baseline_unchanged=True, approved_predecessor_unchanged=True,
        arrays={name: {key: ledger[key] for key in sorted(LEDGER_KEYS)}
                for name, ledger in expected[4]['arrays'].items()})
    raw = (json.dumps(value, indent=2, sort_keys=True, ensure_ascii=True, allow_nan=False)
           .replace(chr(64), '\\u0040') + '\n').encode()
    checked = require_successor(raw, core.sha(raw), historical, predecessor)
    require_delta_on_arrays(checked, predecessor, baseline, after)
    return raw


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--candidate', required=True)
    for name in ('proposal', 'comparison', 'review'):
        parser.add_argument('--' + name, type=Path, required=True)
        parser.add_argument('--' + name + '-sha256', required=True)
    parser.add_argument('--review-reference', required=True)
    args = parser.parse_args()
    core.full_sha(args.candidate)
    core.need(core.git(ROOT, 'rev-parse', '--verify', 'HEAD^{commit}').decode().strip() == args.candidate,
              'HEAD differs from reviewed candidate')
    sources = {}
    for relative in (SELF, CORE, GATE, core.HISTORICAL_FIXTURE, core.PREDECESSOR_FIXTURE, ACTIVE_FIXTURE):
        path = ROOT / relative
        core.need(path.is_file() and not path.is_symlink(), 'regular committed source required')
        sources[relative] = path.read_bytes()
        core.need(sources[relative] == core.git(ROOT, 'show', args.candidate + ':' + relative),
                  'working source differs from reviewed candidate: ' + relative)
    core.need(core.sha(sources[core.HISTORICAL_FIXTURE]) == core.HISTORICAL_SHA, 'historical fixture changed')
    historical = core.decode(sources[core.HISTORICAL_FIXTURE])
    previous = core.predecessor_successor(sources[core.PREDECESSOR_FIXTURE], historical)
    active = core.require_successor(sources[ACTIVE_FIXTURE], ACTIVE_SHA, historical, previous)
    evidence = {}
    for name in ('proposal', 'comparison', 'review'):
        path, pin = getattr(args, name), digest(getattr(args, name + '_sha256'))
        core.need(path.is_file() and not path.is_symlink(), 'regular review evidence required')
        evidence[name] = path.read_bytes()
        core.need(core.sha(evidence[name]) == pin, 'review input hash differs: ' + name)
    raw = compact_review(evidence['proposal'], evidence['comparison'], evidence['review'],
        candidate=args.candidate, review_reference=args.review_reference, historical=historical, predecessor=active)
    value = core.decode(raw)
    core.need(core.same(value['tool_assets_sha256'], core.assets(ROOT, args.candidate)), 'committed scanner assets differ')
    core.need(core.git(ROOT, 'rev-parse', args.candidate + '^{tree}').decode().strip()
              == value['reference_candidate']['tree']
              and core.sha(core.git(ROOT, 'ls-tree', '-r', '-z', args.candidate))
              == value['reference_candidate']['committed_roster_sha256'], 'committed candidate source identity differs')
    original = sources[GATE]
    core.need(original.count(INACTIVE) == 1, 'exactly one unset term successor pin required')
    destination = ROOT / FIXTURE
    core.need(not destination.exists() and not destination.is_symlink(), 'preserve existing successor fixture')
    pin = core.sha(raw)
    changed = original.replace(INACTIVE, ("TERM_SUCCESSOR_SHA256 = '" + pin + "'\n").encode())
    for relative, expected in sources.items():
        core.need((ROOT / relative).read_bytes() == expected, 'source changed during activation preparation')
    for name, expected in evidence.items():
        core.need(getattr(args, name).read_bytes() == expected, 'review evidence changed during activation preparation')
    core.need(core.git(ROOT, 'rev-parse', '--verify', 'HEAD^{commit}').decode().strip() == args.candidate,
              'HEAD changed during activation preparation')
    with destination.open('xb') as stream:
        stream.write(raw); stream.flush(); os.fsync(stream.fileno())
    core.need(destination.read_bytes() == raw, 'successor readback differs')
    # A failed gate write leaves the fresh fixture unselected and retained.
    with (ROOT / GATE).open('r+b') as stream:
        core.need(stream.read() == original, 'gate changed before activation')
        stream.seek(0); stream.write(changed); stream.truncate(); stream.flush(); os.fsync(stream.fileno())
    core.need((ROOT / GATE).read_bytes() == changed and destination.read_bytes() == raw, 'activation readback differs')
    core.need(all((ROOT / name).read_bytes() == expected for name, expected in sources.items() if name != GATE),
              'historical approval or activation source changed')
    print(json.dumps(dict(candidate=args.candidate, fixture=FIXTURE, fixture_sha256=pin,
        gate=GATE, proposal_sha256=args.proposal_sha256, comparison_sha256=args.comparison_sha256,
        review_sha256=args.review_sha256, review_reference=args.review_reference,
        scope='Finite reviewed successor selected; final committed-HEAD qualification still required.'), sort_keys=True))


if __name__ == '__main__':
    main()
