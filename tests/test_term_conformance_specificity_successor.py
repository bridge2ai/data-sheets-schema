"""Issue 6517 compact successor controls, 2026-12-02.

Invented small ledgers prove the validator's rejection behavior. They are not
D128 evidence, approval, a scanner run, or permission to activate a real pin.
"""
from copy import deepcopy
import socket
import subprocess

import pytest

from scripts.adhoc import review_term_conformance_specificity_6517_20261202 as helper

core = helper.core


def prohibit_effects(monkeypatch):
    def refuse(*args, **kwargs):
        pytest.fail('pure successor test attempted an external effect')
    monkeypatch.setattr(subprocess, 'run', refuse)
    monkeypatch.setattr(subprocess, 'Popen', refuse)
    monkeypatch.setattr(subprocess, 'check_output', refuse)
    monkeypatch.setattr(socket.socket, 'connect', refuse)


prohibit_effects = pytest.fixture(autouse=True)(prohibit_effects)


def identity(number):
    return dict(commit=str(number) * 40, tree=str(number + 1) * 40,
        committed_roster_sha256='a' * 64, physical_inputs_sha256='b' * 64,
        physical_input_mask=['src', 'tests'])


def toy():
    first = dict(path='one.py', line=1, snippet='neutral')
    baseline = dict(hits=[first, deepcopy(first), dict(path='two.py', line=3), dict(path='removed.py', line=9)],
        violations=[dict(path='historical.py', line=n) for n in range(1, 10)],
        test_dependencies=[dict(path='test_one.py', line=2)])
    middle = deepcopy(baseline)
    middle['hits'][2]['line'] = 4
    middle['hits'][-1] = dict(path='prior_added.py', line=3)
    after = deepcopy(middle)
    after['hits'][1]['line'] = 8
    after['hits'][2]['detail'] = 'reviewed finite object change'
    after['hits'][-1] = dict(path='new_added.py', line=5)
    old_assets = {core.SKILL + '/' + name: 'c' * 64
                  for name in ('scan.py', 'SKILL.md', 'tokens.yaml', 'exceptions.yaml')}
    assets = dict(old_assets, **{core.SKILL + '/scan.py': 'd' * 64})
    historical = dict(baseline=identity(1), reference_candidate=identity(3),
        exact_violations=deepcopy(baseline['violations']))
    predecessor = dict(kind='pr6325_d128_reviewed_successor', tool_assets_sha256=old_assets,
        arrays=core.compare('old', baseline, middle)['arrays'])
    sources = {'baseline': {'identity': historical['baseline']},
        'predecessor': {'identity': identity(5)}, 'candidate': {'identity': identity(7)}}
    selected_arrays = {'baseline': baseline, 'approved-predecessor': middle,
                       'predecessor': middle, 'candidate': after}
    runs = {}
    for name, arrays in selected_arrays.items():
        source = 'predecessor' if name == 'approved-predecessor' else name
        runs[name] = dict(name=name, plan_sha256='e' * 64, returncode=0,
            derivation_complete=True, source_unchanged=True, timed_out=False,
            source_identity=sources[source]['identity'],
            tool_assets_sha256=old_assets if name == 'approved-predecessor' else assets,
            arrays=arrays, scan_sha256='f' * 64, stdout_sha256='a' * 64,
            stderr_sha256='b' * 64, markdown_sha256='c' * 64)
    pairs = ((baseline, baseline), (middle, middle), (middle, middle),
             (middle, after), (middle, after), (baseline, after))
    legs = [core.compare(label, old, new) for label, (old, new) in zip(helper.LEG_NAMES, pairs)]
    common = dict(version=1, approved=False, blockers=[], plan_sha256='e' * 64,
        historical_owner_decision_changed=False, historical_fixture_sha256=core.HISTORICAL_SHA,
        active_successor_sha256=helper.ACTIVE_SHA, frozen_evidence_sha256=core.EVIDENCE_SHA,
        tool_asset_delta=helper.tool_delta(old_assets, assets))
    comparison = dict(common, kind=helper.CANDIDATE_KIND + '_comparison',
        status='complete_diagnostic_pending_review', source_manifests=sources,
        new_runs=runs, comparisons=legs, fresh_scan_count=4)
    proposal = dict(common, kind=helper.CANDIDATE_KIND + '_proposal', status='complete_pending_review',
        review_reference=None, candidate_commit=identity(7)['commit'], predecessor_commit=identity(5)['commit'],
        comparison_evidence_sha256='', baseline=historical['baseline'], reference_candidate=identity(7),
        tool_commit=identity(7)['commit'], tool_assets_sha256=assets, arrays=legs[5]['arrays'],
        predecessor=dict(successor_sha256=helper.ACTIVE_SHA, delta=legs[4]['arrays']),
        implementation_delta=legs[3]['arrays'], instrumentation_delta=legs[2]['arrays'],
        exact_historical_violations=historical['exact_violations'])
    return historical, predecessor, baseline, after, proposal, comparison


def reviewed_bytes(proposal, comparison):
    comparison_raw = core.encoded(comparison)
    proposal = dict(proposal, comparison_evidence_sha256=core.sha(comparison_raw))
    proposal_raw = core.encoded(proposal)
    review = '\n'.join(('Invented test evidence only', proposal['candidate_commit'],
                        core.sha(proposal_raw), core.sha(comparison_raw), 'APPROVE')) + '\n'
    return proposal_raw, comparison_raw, review.encode()


def compact(historical, predecessor, proposal, comparison, *, review=None):
    proposal_raw, comparison_raw, honest_review = reviewed_bytes(proposal, comparison)
    return helper.compact_review(proposal_raw, comparison_raw,
        honest_review if review is None else review, candidate=proposal['candidate_commit'],
        review_reference='Invented regression fixture, no real approval',
        historical=historical, predecessor=predecessor)


def test_compact_chain_preserves_all_occurrences_without_copying_historical_arrays():
    historical, predecessor, baseline, after, proposal, comparison = toy()
    raw = compact(historical, predecessor, proposal, comparison)
    value = helper.require_successor(raw, core.sha(raw), historical, predecessor)
    middle = helper.require_delta_on_arrays(value, predecessor, baseline, after)
    assert middle == comparison['new_runs']['approved-predecessor']['arrays']
    assert len(middle['hits']) == 4 and middle['hits'][0] == middle['hits'][1]
    assert set(value['arrays']['hits']) == helper.LEDGER_KEYS
    assert 'new_runs' not in value and 'comparisons' not in value
    assert value['arrays']['hits']['before_sha256'] == predecessor['arrays']['hits']['after_sha256']
    assert value['arrays']['hits']['before_sha256'] != proposal['arrays']['hits']['before_sha256']
    assert value['arrays']['violations']['after_count'] == 9


def test_reconstruction_refuses_bad_indices_counts_objects_or_occurrence_accounting(change):
    _, predecessor, baseline, _, _, _ = toy()
    ledger = deepcopy(predecessor['arrays']['hits'])
    if change == 'negative': ledger['exact_matches'][0][0] = -1
    elif change == 'bool': ledger['exact_matches'][0][1] = False
    elif change == 'out_of_range': ledger['exact_matches'][0][1] = 900
    elif change == 'duplicate': ledger['exact_matches'].append(deepcopy(ledger['exact_matches'][0]))
    elif change == 'missing': ledger['exact_matches'].pop()
    elif change == 'huge_count': ledger['after_count'] = 10 ** 12
    elif change == 'bool_count': ledger['before_count'] = True
    elif change == 'wrong_object': ledger['relocations'][0]['after']['line'] = 900
    elif change == 'false_fields': ledger['relocations'][0]['differing_fields'] = []
    elif change == 'missing_removed': ledger['removed'] = []
    elif change == 'duplicate_old': ledger['exact_matches'][1][0] = ledger['exact_matches'][0][0]
    elif change == 'malformed_pair': ledger['exact_matches'][0] = [0]
    elif change == 'extra_field': ledger['unreviewed'] = True
    else: ledger['after_sha256'] = '0' * 64
    with pytest.raises(ValueError):
        helper.rebuild_array(baseline['hits'], ledger)


test_reconstruction_refuses_bad_indices_counts_objects_or_occurrence_accounting = pytest.mark.parametrize(
    'change', ['negative', 'bool', 'out_of_range', 'duplicate', 'missing', 'huge_count', 'bool_count',
               'wrong_object', 'false_fields', 'missing_removed', 'duplicate_old', 'malformed_pair',
               'extra_field', 'wrong_hash']
)(test_reconstruction_refuses_bad_indices_counts_objects_or_occurrence_accounting)


def test_actual_candidate_cannot_differ_from_the_reviewed_order_or_types(change):
    historical, predecessor, baseline, after, proposal, comparison = toy()
    raw = compact(historical, predecessor, proposal, comparison)
    value = helper.require_successor(raw, core.sha(raw), historical, predecessor)
    if change == 'reorder': after['hits'].reverse()
    elif change == 'bool': after['hits'][0]['line'] = True
    elif change == 'duplicate': after['hits'].append(deepcopy(after['hits'][0]))
    elif change == 'violation': after['violations'][0]['line'] = 99
    elif change == 'remove_violation': after['violations'].pop()
    else: after['hits'][0]['new'] = None
    with pytest.raises(ValueError):
        helper.require_delta_on_arrays(value, predecessor, baseline, after)


test_actual_candidate_cannot_differ_from_the_reviewed_order_or_types = pytest.mark.parametrize(
    'change', ['reorder', 'bool', 'duplicate', 'violation', 'remove_violation', 'missing_null']
)(test_actual_candidate_cannot_differ_from_the_reviewed_order_or_types)


def test_reviewed_fixture_metadata_is_closed(change):
    historical, predecessor, _, _, proposal, comparison = toy()
    raw = compact(historical, predecessor, proposal, comparison)
    value = core.decode(raw)
    if change == 'kind': value['kind'] = helper.CANDIDATE_KIND + '_proposal'
    elif change == 'version_bool': value['version'] = True
    elif change == 'scope': value['scope'] = 'anything'
    elif change == 'history': value['historical_owner_decision_changed'] = True
    elif change == 'baseline': value['baseline']['tree'] = '0' * 40
    elif change == 'predecessor': value['predecessor_successor_sha256'] = '0' * 64
    elif change == 'review': value['review_reference'] = ''
    elif change == 'review_hash': value['review_sha256'] = ''
    elif change == 'source_tool': value['tool_commit'] = '0' * 40
    elif change == 'source_mask': value['reference_candidate']['physical_input_mask'] = ['other']
    elif change == 'tokens': value['tool_assets_sha256'][core.SKILL + '/tokens.yaml'] = '0' * 64
    elif change == 'exceptions': value['tool_assets_sha256'][core.SKILL + '/exceptions.yaml'] = '0' * 64
    elif change == 'asset_roster': value['tool_assets_sha256'][core.SKILL + '/extra.py'] = '0' * 64
    elif change == 'asset_delta': value['tool_asset_delta'] = []
    elif change == 'violation_hash': value['exact_violations_sha256'] = '0' * 64
    elif change == 'baseline_status': value['frozen_baseline_unchanged'] = 1
    elif change == 'chain_hash': value['arrays']['hits']['before_sha256'] = '0' * 64
    else: value['approved'] = True
    changed = core.encoded(value)
    with pytest.raises(ValueError):
        helper.require_successor(changed, core.sha(changed), historical, predecessor)


test_reviewed_fixture_metadata_is_closed = pytest.mark.parametrize('change', [
    'kind', 'version_bool', 'scope', 'history', 'baseline', 'predecessor', 'review', 'review_hash',
    'source_tool', 'source_mask', 'tokens', 'exceptions', 'asset_roster', 'asset_delta', 'violation_hash',
    'baseline_status', 'chain_hash', 'extra_field'
])(test_reviewed_fixture_metadata_is_closed)


def test_review_pin_and_raw_fixture_pin_are_required():
    historical, predecessor, _, _, proposal, comparison = toy()
    for review in (b'APPROVE\n', b'Not a completed review\n', b'APPROVE\nmore text\n'):
        with pytest.raises(ValueError, match='review must identify'):
            compact(historical, predecessor, proposal, comparison, review=review)
    raw = compact(historical, predecessor, proposal, comparison)
    with pytest.raises(ValueError, match='bytes changed'):
        helper.require_successor(raw + b' ', core.sha(raw), historical, predecessor)


def test_activation_preparation_recomputes_comparison_and_proposal_claims(change):
    historical, predecessor, _, _, proposal, comparison = toy()
    proposal, comparison = deepcopy(proposal), deepcopy(comparison)
    if change == 'missing_run': comparison['new_runs'].pop('predecessor')
    elif change == 'incomplete': comparison['new_runs']['candidate']['derivation_complete'] = False
    elif change == 'timeout': comparison['new_runs']['candidate']['timed_out'] = True
    elif change == 'changed_source': comparison['new_runs']['candidate']['source_unchanged'] = False
    elif change == 'bool_exit': comparison['new_runs']['candidate']['returncode'] = False
    elif change == 'wrong_run_source': comparison['new_runs']['candidate']['source_identity'] = identity(3)
    elif change == 'wrong_tool': comparison['new_runs']['candidate']['tool_assets_sha256'] = predecessor['tool_assets_sha256']
    elif change == 'leg_omitted': comparison['comparisons'].pop()
    elif change == 'empty_delta': proposal['predecessor']['delta']['hits']['exact_matches'] = []
    elif change == 'false_instrumentation': proposal['instrumentation_delta']['hits']['after_sha256'] = '0' * 64
    elif change == 'blocker': comparison['blockers'] = ['unreviewed difference']
    elif change == 'proposal_approved': proposal['approved'] = True
    elif change == 'false_plan': proposal['plan_sha256'] = '0' * 64
    elif change == 'proposal_source': proposal['reference_candidate'] = identity(3)
    elif change == 'violation': comparison['new_runs']['candidate']['arrays']['violations'][0]['line'] = 99
    else: comparison['comparisons'][0]['exact_arrays_equal'] = False
    with pytest.raises(ValueError):
        compact(historical, predecessor, proposal, comparison)


test_activation_preparation_recomputes_comparison_and_proposal_claims = pytest.mark.parametrize('change', [
    'missing_run', 'incomplete', 'timeout', 'changed_source', 'bool_exit', 'wrong_run_source', 'wrong_tool',
    'leg_omitted', 'empty_delta', 'false_instrumentation', 'blocker', 'proposal_approved', 'false_plan',
    'proposal_source', 'violation', 'false_baseline_equality'
])(test_activation_preparation_recomputes_comparison_and_proposal_claims)


def test_optional_gate_pin_can_only_select_the_new_chained_fixture():
    from tests import test_native_d128_scanner_comparison as gate
    assert gate.TERM_SUCCESSOR_FIXTURE.name == 'native_d128_term_conformance_successor.json'
    assert gate.PR6325_SUCCESSOR_SHA256 == helper.ACTIVE_SHA
    # Inactive is the initial state; later reviewed activation is explicitly
    # permitted without baking the resulting fixture hash into this toy test.
    if gate.TERM_SUCCESSOR_SHA256 is not None:
        helper.digest(gate.TERM_SUCCESSOR_SHA256)
        assert gate.TERM_SUCCESSOR_FIXTURE.is_file()
