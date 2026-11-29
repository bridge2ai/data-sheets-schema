#!/usr/bin/env python3
"""Audit issue 6454's actual collection and CI ownership, 2026-11-29.

Inputs: current checkout, real pytest collection, measured file durations and
bound scheduling estimates. Outputs: fresh collection log/node JSON and a
Counter-preserving 12/8-shard ownership audit under .temp/issue6454. Optional
--run-isolated executes only the unchanged signal module with a subprocess
wall-time bound, plugin autoload disabled and the actual dedicated-lane guard.
No scoring, provider, native launch or production-file mutation is performed.
"""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parents[2]
PLUGIN = 'scripts.adhoc.audit_replacement_signal_partition_6454_20261129'
IMMUTABLE = ('scripts/adhoc/replace_first_root_scope_scoring_20261126.py',
             'tests/test_first_root_scope_replacement.py')


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def write_json(path, value):
    with path.open('x') as stream:
        stream.write(json.dumps(value, indent=2, sort_keys=True) + '\n')


def immutable_identity():
    result = {}
    for path in IMMUTABLE:
        base = subprocess.check_output(['git', 'show', 'origin/main:' + path], cwd=ROOT, timeout=20)
        current = (ROOT / path).read_bytes()
        result[path] = {'origin_main_sha256': sha(base), 'worktree_sha256': sha(current),
                        'byte_identical': current == base}
    return result


def bounded(command, *, log, env, timeout):
    started = time.monotonic()
    with log.open('xb') as stream:
        try:
            child = subprocess.run(command, cwd=ROOT, env=env, stdout=stream,
                                   stderr=subprocess.STDOUT, timeout=timeout, check=False)
            result = {'returncode': child.returncode, 'timed_out': False}
        except subprocess.TimeoutExpired:
            result = {'returncode': None, 'timed_out': True}
    result.update(command=command, log=str(log), wall_seconds=time.monotonic() - started,
                  timeout_seconds=timeout)
    return result


def ownership(nodes):
    sys.path.insert(0, str(ROOT))
    from utils import pytest_shard as shard
    lanes = shard.partition_lanes(nodes)
    whole = Counter(nodes)
    ordinary = lanes['ordinary']
    dedicated = {name: selected for name, selected in lanes.items() if name != 'ordinary'}
    combined = Counter(ordinary)
    for selected in dedicated.values():
        combined.update(selected)
    if combined != whole:
        raise AssertionError('lane occurrence counts differ from actual full collection')
    owners = {}
    for name, selected in lanes.items():
        for node in selected:
            if node in owners and owners[node] != name:
                raise AssertionError('node owned by multiple lanes: ' + node)
            owners[node] = name
    signal_nodes = [node for node in nodes if node.split('::', 1)[0] == shard.SIGNAL_FILE]
    if Counter(lanes[shard.SIGNAL_LANE]) != Counter(signal_nodes):
        raise AssertionError('signal-file lane differs from complete collected module')
    timing_path = ROOT / 'utils/ci_test_durations.json'
    estimates_path = ROOT / 'utils/ci_scheduling_estimates.json'
    weights = shard.read_weights(timing_path, estimates_path=estimates_path)
    files = [node.split('::', 1)[0] for node in ordinary]
    estimates = shard._estimates(files, weights)
    layouts = {}
    for total in (12, 8):
        assignment = shard.balanced_files(files, total, weights)
        union, rows, seen = Counter(), [], set()
        for index in range(1, total + 1):
            selected = [node for node in ordinary if assignment[node.split('::', 1)[0]] == index]
            if seen.intersection(selected):
                raise AssertionError('ordinary node assigned to multiple shards')
            seen.update(selected)
            union.update(selected)
            paths = {node.split('::', 1)[0] for node in selected}
            rows.append({'shard': index, 'case_occurrences': len(selected), 'files': len(paths),
                         'estimated_case_seconds': sum(estimates[path] for path in paths)})
        if union != Counter(ordinary):
            raise AssertionError('ordinary shard occurrences differ from the ordinary lane')
        for selected in dedicated.values():
            union.update(selected)
        if union != whole:
            raise AssertionError('complete CI ownership omitted or duplicated a collected occurrence')
        layouts[str(total)] = {'shards': rows, 'full_counter_preserved': True,
                              'ordinary_files': len(assignment),
                              'owned_occurrences': sum(union.values()),
                              'cross_owner_duplicates': [], 'omitted_occurrences': [],
                              'extra_occurrences': []}
    return {'collection_occurrences': len(nodes), 'distinct_nodeids': len(whole),
            'repeated_nodeid_labels': sum(count > 1 for count in whole.values()),
            'ordinary_occurrences': len(ordinary),
            'dedicated_case_lanes': len(shard.DEDICATED_CASE_LANES),
            'dedicated_case_occurrences': sum(len(lanes[name]) for name in shard.DEDICATED_CASE_LANES),
            'dedicated_file_lanes': {name: {'file': path, 'case_occurrences': len(lanes[name])}
                                     for name, path in shard.DEDICATED_FILE_LANES.items()},
            'lane_counts': {name: len(selected) for name, selected in dedicated.items()},
            'timing_sha256': sha(timing_path.read_bytes()),
            'scheduling_estimates_sha256': sha(estimates_path.read_bytes()),
            'partition_plugin_sha256': sha((ROOT / 'utils/pytest_shard.py').read_bytes()),
            'signal_plugin_sha256': sha((ROOT / 'utils/pytest_signal_lane.py').read_bytes()),
            'layouts': layouts}, signal_nodes


def isolated_run(output, env, expected, timeout):
    from utils.pytest_signal_lane import SIGNAL_FILE, SIGNAL_LANE, SignalFileLane
    junit = output / 'isolated.xml'
    command = [sys.executable, '-m', 'pytest', SIGNAL_FILE, '-v',
               '-p', 'no:cacheprovider', '-p', 'no:xdist', '-p', 'utils.pytest_shard',
               '--ci-lane=' + SIGNAL_LANE, '--durations=25', '--junitxml=' + str(junit)]
    isolated_env = dict(env, PYTEST_DISABLE_PLUGIN_AUTOLOAD='1')
    result = bounded(command, log=output / 'isolated.log', env=isolated_env, timeout=timeout)
    result.update(plugin_autoload_disabled=True, thread_guard=SignalFileLane.description(),
                  linux_os_thread_guard_exercised=sys.platform == 'linux',
                  expected_occurrences=len(expected))
    if result['returncode'] == 0:
        cases = list(ET.parse(junit).getroot().iter('testcase'))
        actual = Counter(case.attrib['name'] for case in cases)
        wanted = Counter(node.split('::', 1)[1] for node in expected)
        rejected = sum(any(case.find(kind) is not None for kind in ('failure', 'error', 'skipped'))
                       for case in cases)
        result.update(junit_cases=len(cases), rejected_cases=rejected,
                      complete_counter_preserved=actual == wanted,
                      passed=actual == wanted and rejected == 0)
    else:
        result['passed'] = False
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT / '.temp/issue6454/partition-audit')
    parser.add_argument('--collection-timeout', type=float, default=180)
    parser.add_argument('--run-isolated', action='store_true')
    parser.add_argument('--isolated-timeout', type=float, default=90)
    args = parser.parse_args()
    output = args.output.resolve()
    if output.exists():
        parser.error('audit output directory must be fresh')
    output.mkdir(parents=True)
    result = {'source_commit': subprocess.check_output(
        ['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True, timeout=20).strip(),
        'origin_main': subprocess.check_output(
            ['git', 'rev-parse', 'origin/main'], cwd=ROOT, text=True, timeout=20).strip(),
        'python': sys.executable, 'python_version': sys.version,
        'immutable_before': immutable_identity()}
    if not all(item['byte_identical'] for item in result['immutable_before'].values()):
        write_json(output / 'audit.json', result)
        raise AssertionError('protected helper or test differs from origin/main')
    node_path = output / 'collection-nodes.json'
    command = [sys.executable, '-m', 'pytest', 'tests', '--collect-only', '-q',
               '-p', 'no:cacheprovider', '-p', 'no:xdist', '-p', PLUGIN,
               '--partition-node-json=' + str(node_path)]
    env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'),
               PYTHONPYCACHEPREFIX=str(output / 'pycache'))
    result['collection'] = bounded(command, log=output / 'collection.log', env=env,
                                   timeout=args.collection_timeout)
    if result['collection']['returncode'] == 0:
        nodes = json.loads(node_path.read_text())['nodeids']
        result['partition'], signal_nodes = ownership(nodes)
        if args.run_isolated:
            result['isolated'] = isolated_run(output, env, signal_nodes, args.isolated_timeout)
    result['immutable_after'] = immutable_identity()
    result['immutable_unchanged'] = result['immutable_after'] == result['immutable_before']
    result['passed'] = (result['collection']['returncode'] == 0 and 'partition' in result
        and result['immutable_unchanged']
        and (not args.run_isolated or result.get('isolated', {}).get('passed', False)))
    write_json(output / 'audit.json', result)
    print(json.dumps(result, sort_keys=True), flush=True)
    return 0 if result['passed'] else 1


def pytest_addoption(parser):
    parser.addoption('--partition-node-json', default=None,
                     help='Issue 6454 read-only actual collection evidence')


def pytest_collection_finish(session):
    path = session.config.getoption('--partition-node-json')
    if path:
        write_json(Path(path), {'nodeids': [item.nodeid for item in session.items]})


if __name__ == '__main__':
    raise SystemExit(main())
