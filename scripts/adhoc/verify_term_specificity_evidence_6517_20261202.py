#!/usr/bin/env python3
"""Read-only evidence verification for issues 6512/6517, 2026-12-02.

Inputs: pinned comparison/proposal/plan and retained scanner exports/receipts.
Output: JSON on stdout, including every non-location change. No files, approval
text, gate activation, subprocess scans, provider calls, or Git writes.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('retained_term_comparison',
    ROOT / 'scripts/adhoc/compare_term_conformance_specificity_6517_20261202.py')
comparison_tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(comparison_tool)
core = comparison_tool.utility()


def verify_occurrences(before, after, ledger):
    """Independently account for every ordered occurrence, including duplicates."""
    for label, values in (('before', before), ('after', after)):
        core.need(type(ledger[label + '_count']) is int
                  and ledger[label + '_count'] == len(values)
                  and ledger[label + '_sha256'] == core.sha(core.encoded(values)),
                  'ordered array identity differs: ' + label)
    used_before, used_after = set(), set()

    def claim(position, values, seen):
        core.need(type(position) is int and 0 <= position < len(values)
                  and position not in seen, 'missing/duplicate/invalid occurrence')
        seen.add(position)
        return values[position]

    for old, new in ledger['exact_matches']:
        left = claim(old, before, used_before)
        right = claim(new, after, used_after)
        core.need(core.encoded(left) == core.encoded(right), 'exact occurrence differs')
    for category in ('relocations', 'changed_fields'):
        for row in ledger[category]:
            left = claim(row['before_index'], before, used_before)
            right = claim(row['after_index'], after, used_after)
            core.need(core.same(left, row['before']) and core.same(right, row['after']),
                      'changed occurrence differs')
            fields = sorted(key for key in set(left) | set(right)
                if (key in left) != (key in right)
                or core.encoded(left.get(key)) != core.encoded(right.get(key)))
            core.need(fields == row['differing_fields'] and bool(fields), 'field account differs')
            if category == 'relocations':
                core.need(fields == ['line'], 'relocation changed content')
    for row in ledger['removed']:
        core.need(core.same(claim(row['before_index'], before, used_before), row['before']),
                  'removed occurrence differs')
    for row in ledger['added']:
        core.need(core.same(claim(row['after_index'], after, used_after), row['after']),
                  'added occurrence differs')
    core.need(used_before == set(range(len(before))) and used_after == set(range(len(after))),
              'incomplete occurrence accounting')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repository', type=Path, default=ROOT)
    parser.add_argument('--candidate', required=True)
    parser.add_argument('--predecessor', required=True)
    parser.add_argument('--output', type=Path, required=True, help='Existing evidence directory; never written.')
    parser.add_argument('--plan-sha256', required=True)
    parser.add_argument('--comparison-sha256', required=True)
    parser.add_argument('--proposal-sha256', required=True)
    args = parser.parse_args()
    plan, historical, active, frozen = comparison_tool.checked_plan(args, core)
    evidence = {}
    for name, filename in (('comparison', 'comparison.json'), ('proposal', 'successor-proposal.json')):
        raw = comparison_tool.read_regular(args.output / filename)
        core.need(core.sha(raw) == getattr(args, name + '_sha256'), 'explicit evidence hash differs')
        evidence[name] = core.decode(raw)
    report, proposal = evidence['comparison'], evidence['proposal']
    core.need(report['approved'] is False and proposal['approved'] is False
              and report['blockers'] == proposal['blockers'] == [], 'evidence is blocked or already approved')
    old_assets, new_assets = active['tool_assets_sha256'], plan['candidate_tool_assets_sha256']
    asset_delta = [{'path': name, 'before_sha256': old_assets.get(name),
                    'after_sha256': new_assets.get(name)}
                   for name in sorted(set(old_assets) | set(new_assets))
                   if old_assets.get(name) != new_assets.get(name)]
    core.need(core.same(report['tool_asset_delta'], asset_delta)
              and core.same(proposal['tool_asset_delta'], asset_delta)
              and core.same(proposal['tool_assets_sha256'], new_assets),
              'displayed scanner asset inventory differs from checked source maps')
    runs = {name: comparison_tool.load_scan(args, core, plan, name) for name in comparison_tool.MODES}
    core.need(core.same(runs, report['new_runs']) and core.same(plan['sources'], report['source_manifests']),
              'comparison does not contain the retained runs/sources')
    before = frozen['baseline']['arrays']
    approved = comparison_tool.reconstruct(core, active, before)
    for name in core.ARRAYS:
        verify_occurrences(before[name], approved[name], active['arrays'][name])
    pairs = (
        (before, runs['baseline']['arrays']),
        (approved, runs['approved-predecessor']['arrays']),
        (runs['approved-predecessor']['arrays'], runs['predecessor']['arrays']),
        (runs['predecessor']['arrays'], runs['candidate']['arrays']),
        (approved, runs['candidate']['arrays']),
        (runs['baseline']['arrays'], runs['candidate']['arrays']),
    )
    labels = ('frozen_baseline_to_candidate_tool_baseline',
        'active_approval_to_approved_tool_predecessor',
        'approved_tool_to_candidate_tool_on_predecessor',
        'candidate_tool_predecessor_to_candidate', 'active_approval_to_candidate',
        'candidate_tool_baseline_to_candidate')
    core.need(tuple(leg['label'] for leg in report['comparisons']) == labels,
              'six complete comparison legs in exact semantic order required')
    summaries = []
    for leg, (old, new) in zip(report['comparisons'], pairs):
        for name in core.ARRAYS:
            verify_occurrences(old[name], new[name], leg['arrays'][name])
        core.need(core.same(leg, core.compare(leg['label'], old, new)), 'derived comparison differs')
        summaries.append({'label': leg['label'], 'exact_arrays_equal': leg['exact_arrays_equal'],
            'arrays': {name: {key: len(leg['arrays'][name][key]) for key in
                ('exact_matches', 'relocations', 'changed_fields', 'removed', 'added')} for name in core.ARRAYS}})
    core.need(all(core.same(old, new) for old, new in pairs[:3]),
              'baseline, prior approval, or old-source instrumentation changed')
    for run in runs.values():
        core.need(core.same(run['arrays']['violations'], historical['exact_violations']),
                  'historical violation objects differ')
    core.need(proposal['candidate_commit'] == proposal['tool_commit'] == args.candidate
              and proposal['comparison_evidence_sha256'] == args.comparison_sha256
              and proposal['plan_sha256'] == report['plan_sha256'] == args.plan_sha256,
              'proposal identity differs')
    for field, leg in (('arrays', 5), ('implementation_delta', 3), ('instrumentation_delta', 2)):
        core.need(core.same(proposal[field], report['comparisons'][leg]['arrays']), 'proposal ledger differs')
    core.need(core.same(proposal['predecessor']['delta'], report['comparisons'][4]['arrays']),
              'proposal predecessor ledger differs')
    delta = report['comparisons'][4]['arrays']
    print(json.dumps({'verified': True, 'approval_granted': False,
        'candidate': args.candidate, 'plan_sha256': args.plan_sha256,
        'comparison_sha256': args.comparison_sha256, 'proposal_sha256': args.proposal_sha256,
        'legs': summaries, 'tool_asset_delta': report['tool_asset_delta'],
        'non_relocation_changes': {name: {key: delta[name][key]
            for key in ('changed_fields', 'removed', 'added')} for name in core.ARRAYS}},
        indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
