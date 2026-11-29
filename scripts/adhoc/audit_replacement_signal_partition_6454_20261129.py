#!/usr/bin/env python3
"""Audit issue 6454's actual collection and CI ownership, 2026-11-29.

Inputs: current checkout, real pytest collection, measured file durations and
bound scheduling estimates. Outputs: fresh collection log/node JSON and a
Counter-preserving PR/main/manual ownership audit under .temp/issue6454. Optional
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
import re
import shlex
import signal
import subprocess
import sys
import time
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parents[2]
PLUGIN = 'scripts.adhoc.audit_replacement_signal_partition_6454_20261129'
IMMUTABLE = ('scripts/adhoc/replace_first_root_scope_scoring_20261126.py',
             'tests/test_first_root_scope_replacement.py')
CASE_JOBS = ('api-completion', 'sg2-completion',
             'native-public-completion', 'native-public-long')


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
        child = subprocess.Popen(command, cwd=ROOT, env=env, stdout=stream,
                                 stderr=subprocess.STDOUT, start_new_session=True)
        try:
            child.wait(timeout=timeout)
            result = {'returncode': child.returncode, 'timed_out': False}
        except subprocess.TimeoutExpired:
            # Collection and the isolated controls can create descendants.
            # Bound the complete owned group, without an alarm inside pytest.
            try:
                os.killpg(child.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            try:
                child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                pass
            finally:
                try:
                    os.killpg(child.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                child.wait(timeout=5)
            result = {'returncode': None, 'timed_out': True}
    result.update(command=command, log=str(log), wall_seconds=time.monotonic() - started,
                  timeout_seconds=timeout)
    return result


def workflow_ownership(shard):
    """Use the existing independent workflow oracle, including large-files."""
    import yaml
    from tests import test_native_execution_ci_v2 as oracle
    from data_sheets_schema.native_execution_registration_v2 import required_checks
    if (oracle.ROOT != ROOT or Path(required_checks.__code__.co_filename).resolve()
            != ROOT / 'src/data_sheets_schema/native_execution_registration_v2.py'):
        raise AssertionError('workflow oracle and required checks must come from this worktree')
    workflow = oracle._workflow(oracle.WORKFLOW)
    baseline = yaml.load(subprocess.check_output(
        ['git', 'show', 'origin/main:' + oracle.WORKFLOW], cwd=ROOT, timeout=20), Loader=yaml.BaseLoader)
    jobs = workflow['jobs']
    if jobs['test'] != baseline['jobs']['test'] or 'python-tests' not in jobs['test']['needs']:
        raise AssertionError('the original required aggregate job must remain unchanged')
    candidates = [(name, index, step) for name, job in jobs.items()
                  for index, step in enumerate(job.get('steps', []))
                  if '--ci-lane=' + shard.SIGNAL_LANE in step.get('run', '')]
    if len(candidates) != 1 or candidates[0][0] != 'python-tests':
        raise AssertionError('signal module must have exactly one step in the existing shard job')
    _, signal_index, signal_step = candidates[0]
    ordinary = jobs['python-tests']
    if (ordinary.get('if') is not None or signal_step.get('if') != 'matrix.shard == 1'
            or signal_step.get('timeout-minutes') != '3'
            or signal_step.get('continue-on-error', 'false') != 'false'
            or signal_step.get('env', {}).get('PYTEST_DISABLE_PLUGIN_AUTOLOAD') != '1'):
        raise AssertionError('signal step must run on shard 1 with strict isolation and timeout')
    command = shlex.split(signal_step['run'].replace('\\\n', ' '))
    start = command.index('poetry')
    xml, log = 'test-results/replacement-signals.xml', 'test-results/replacement-signals.log'
    expected = ['poetry', 'run', 'python', '-m', 'pytest', shard.SIGNAL_FILE, '-v',
                '-p', 'no:cacheprovider', '-p', 'no:xdist', '-p', 'utils.pytest_shard',
                '--ci-lane=' + shard.SIGNAL_LANE, '--durations=25', '--junitxml=' + xml,
                '2>&1', '|', 'tee', log]
    if command[start:] != expected or 'set -o pipefail' not in signal_step['run']:
        raise AssertionError('signal step command must retain the full file, guard and pipeline failures')
    ordinary_steps = [(index, step) for index, step in enumerate(ordinary['steps'])
                      if '--ci-lane=ordinary' in step.get('run', '')]
    if (len(ordinary_steps) != 1 or ordinary_steps[0][0] >= signal_index
            or 'if' in ordinary_steps[0][1]):
        raise AssertionError('signal process must follow the unconditional ordinary shard process')
    ordinary_command = ordinary_steps[0][1]['run']
    for flag in ('--junitxml=test-results/pytest.xml', '-p utils.pytest_shard',
                 '--ci-shard-timings=utils/ci_test_durations.json',
                 "--ci-shard=${{ matrix.shard }}/${{ github.event_name == 'pull_request' && 12 || 8 }}"):
        if ordinary_command.count(flag) != 1:
            raise AssertionError('ordinary shard command changed: ' + flag)
    if xml in ordinary_command or log in ordinary_command:
        raise AssertionError('signal artifacts must not collide with ordinary shard artifacts')
    clean = [step for step in ordinary['steps'][signal_index + 1:]
             if 'git status --ignored --porcelain -- notes/ tests/ utils/' in step.get('run', '')]
    uploads = [step for step in ordinary['steps'][signal_index + 1:]
               if step.get('uses', '').startswith('actions/upload-artifact')]
    if (len(clean) != 1 or clean[0].get('if') != 'always()' or len(uploads) != 1
            or uploads[0].get('if') != 'always()'
            or uploads[0].get('with', {}).get('path') != 'test-results/*'):
        raise AssertionError('post-step untouched-path checks and both artifact types must be retained')
    rosters = {}
    for name in CASE_JOBS:
        job = jobs[name]
        if job.get('if') != ("github.event_name != 'pull_request'" if name == 'native-public-long' else None):
            raise AssertionError('dedicated job event policy changed: ' + name)
        matrix = job['strategy']['matrix']
        if set(matrix) != {'case'}:
            raise AssertionError('unexpected dedicated job matrix: ' + name)
        rosters[name] = matrix['case']
        steps = [step for step in job['steps'] if '--ci-lane=' in step.get('run', '')]
        if (len(steps) != 1 or 'if' in steps[0]
                or steps[0]['run'].count('--ci-lane=${{ matrix.case }}') != 1):
            raise AssertionError('dedicated matrix must execute each selected lane: ' + name)
    if Counter(lane for values in rosters.values() for lane in values) != Counter(shard.DEDICATED_CASE_LANES.keys()):
        raise AssertionError('workflow matrices must own every dedicated case exactly once')
    if len(rosters['native-public-long']) != 3:
        raise AssertionError('the original three long native cases must remain unchanged')
    event_plan, checks = {}, {}
    for event in oracle.EVENTS:
        actual = oracle._checks_from_workflows(event)
        expected_checks = required_checks(event)
        if Counter(actual) != Counter(expected_checks):
            raise AssertionError('workflow check names differ from the fixed native roster: ' + event)
        axes = ordinary['strategy']['matrix']
        versions = oracle._axis(axes['python-version'], event)
        indices = oracle._axis(axes['shard'], event)
        if (set(axes) != {'python-version', 'shard'} or len(versions) != 1
                or indices != list(range(1, 13 if event == 'pull_request' else 9))):
            raise AssertionError('ordinary event matrix must give signal shard 1 exactly one owner')
        active = [name for name in CASE_JOBS if oracle._active(jobs[name].get('if'), event)]
        event_plan[event] = {'indices': indices, 'active_case_jobs': active,
                             'active_case_lanes': [lane for name in active for lane in rosters[name]]}
        checks[event] = {'actual': list(actual), 'required': list(expected_checks), 'exact_match': True}
    return event_plan, {'check_names': checks, 'aggregate_unchanged': True,
        'signal_step_job': 'python-tests', 'signal_step_shard': 1,
        'signal_step_runs_per_event': dict.fromkeys(oracle.EVENTS, 1),
        'signal_step_timeout_minutes': 3, 'signal_xml': xml, 'signal_log': log,
        'dedicated_case_rosters': rosters,
        'workflow_sha256': sha((ROOT / oracle.WORKFLOW).read_bytes())}


def ownership(nodes):
    sys.path[:0] = [str(ROOT), str(ROOT / 'src')]
    from utils import pytest_shard as shard
    event_plan, workflow = workflow_ownership(shard)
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
    events = {}
    for event, plan in event_plan.items():
        total = len(plan['indices'])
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
        active_lanes = [*plan['active_case_lanes'], shard.SIGNAL_LANE]
        for lane in active_lanes:
            union.update(dedicated[lane])
        omitted = [node for lane, selected in dedicated.items() if lane not in active_lanes
                   for node in selected]
        expected = whole - Counter(omitted)
        if union != expected:
            raise AssertionError('event CI ownership changed collected occurrence counts: ' + event)
        events[event] = {'shards': rows, 'event_counter_preserved': True,
                              'ordinary_files': len(assignment),
                              'owned_occurrences': sum(union.values()),
                              'expected_occurrences': sum(expected.values()),
                              'signal_step_owner': 'python-tests / shard 1',
                              'signal_case_occurrences': len(signal_nodes),
                              'active_case_jobs': plan['active_case_jobs'],
                              'active_case_lanes': plan['active_case_lanes'],
                              'cross_owner_duplicates': [],
                              'omitted_long_case_nodeids': omitted,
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
            'workflow': workflow, 'events': events}, signal_nodes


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
        try:
            cases = list(ET.parse(junit).getroot().iter('testcase'))
            actual = Counter(case.attrib['name'] for case in cases)
        except (ET.ParseError, OSError, KeyError) as error:
            result.update(passed=False, junit_error=str(error))
            return result
        wanted = Counter(node.split('::', 1)[1] for node in expected)
        rejected = sum(any(case.find(kind) is not None for kind in ('failure', 'error', 'skipped'))
                       for case in cases)
        summary = re.search(r'checks_before=(\d+); checks_after=(\d+); max_threads_observed=(\d+)',
                            (output / 'isolated.log').read_text(errors='replace'))
        guarded = summary is not None and tuple(map(int, summary.groups())) == (len(expected), len(expected), 1)
        result.update(junit_cases=len(cases), rejected_cases=rejected,
                      complete_counter_preserved=actual == wanted,
                      thread_summary=summary.group(0) if summary else None,
                      passed=actual == wanted and rejected == 0 and guarded)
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
