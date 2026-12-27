#!/usr/bin/env python3
"""Audit PR 6457 round 5's combined ownership/budgets (6469), Design B copy of 2026-12-06.

Copied from audit_replacement_signal_partition_6454_20261129.py, which stays as
the historical record. What changed and why: Design B (2026-12-06) deleted the
native-public-completion job and folded its 65 lanes into the main/manual-only
native-public-long matrix, so pull-request runs no longer run any native case.
CASE_JOBS loses native-public-completion, the long matrix must hold every
native case instead of exactly three, and the full-route and combined audits
come from audit_stalled_admission_lanes_6458_20261206.py.

Inputs: current checkout, real pytest collection, measured file durations and
bound scheduling estimates and saved GitHub job timing evidence. Outputs: fresh collection log/node JSON and a
Counter-preserving PR/main/manual ownership audit under .temp/issue6454. Optional
--run-isolated executes only the unchanged signal module with a subprocess
wall-time bound, plugin autoload disabled and the actual dedicated-lane guard.
No scoring, provider, native launch or production-file mutation is performed.
Historical PR 6457 round 5 receipts used commit 881648aed55470171890b4add2f79e96881315bd.
"""
import argparse
from collections import Counter
from datetime import datetime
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
import traceback
import xml.etree.ElementTree as ET

import pytest


ROOT = Path(__file__).resolve().parents[2]
PLUGIN = 'scripts.adhoc.audit_replacement_signal_partition_6454_20261206'
IMMUTABLE = ('scripts/adhoc/replace_first_root_scope_scoring_20261126.py',
             'tests/test_first_root_scope_replacement.py')
CASE_JOBS = ('api-completion', 'sg2-completion', 'native-public-long')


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
    from scripts.adhoc.audit_stalled_admission_lanes_6458_20261206 import verify_full_route
    from tests import test_native_execution_ci_v2 as oracle
    from data_sheets_schema.native_execution_registration_v2 import required_checks
    if (oracle.ROOT != ROOT or Path(required_checks.__code__.co_filename).resolve()
            != ROOT / 'src/data_sheets_schema/native_execution_registration_v2.py'):
        raise AssertionError('workflow oracle and required checks must come from this worktree')
    workflow = oracle._workflow(oracle.WORKFLOW)
    baseline = yaml.load(subprocess.check_output(
        ['git', 'show', 'origin/main:' + oracle.WORKFLOW], cwd=ROOT, timeout=20), Loader=yaml.BaseLoader)
    jobs = workflow['jobs']
    verify_full_route(workflow)
    aggregate_unchanged = jobs['test'] == baseline['jobs']['test']
    candidates = [(name, index, step) for name, job in jobs.items()
                  for index, step in enumerate(job.get('steps', []))
                  if '--ci-lane=' + shard.SIGNAL_LANE in step.get('run', '')]
    if len(candidates) != 1 or candidates[0][0] != 'python-tests':
        raise AssertionError('signal module must have exactly one step in the existing shard job')
    _, signal_index, signal_step = candidates[0]
    ordinary = jobs['python-tests']
    if (signal_step.get('if') != '${{ !cancelled() && matrix.shard == 1 }}'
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
                 '--ci-event=${{ github.event_name }}',
                 '-n logical --maxprocesses=4 --dist load --maxschedchunk=1',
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
    if Counter(rosters['native-public-long']) != Counter(shard.NATIVE_CASE_LANES.keys()):
        raise AssertionError('the main/manual native matrix must hold every native case')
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
    return event_plan, {'check_names': checks, 'aggregate_unchanged': aggregate_unchanged,
        'profile': 'full',
        'signal_step_job': 'python-tests', 'signal_step_shard': 1,
        'signal_step_runs_per_event': dict.fromkeys(oracle.EVENTS, 1),
        'signal_step_timeout_minutes': 3, 'signal_xml': xml, 'signal_log': log,
        'dedicated_case_rosters': rosters,
        'workflow_sha256': sha((ROOT / oracle.WORKFLOW).read_bytes())}


def setup_reference(paths):
    """Derive observed pre-pytest time from retained GitHub job metadata."""
    sources, observed, incomplete = [], [], []
    for path in paths:
        path = path.resolve(strict=True)
        raw = path.read_bytes()
        payload = json.loads(raw)
        jobs = payload.get('jobs')
        if not isinstance(jobs, list) or payload.get('total_count') != len(jobs):
            raise AssertionError('setup evidence must contain the complete saved jobs array: ' + str(path))
        sources.append({'path': str(path), 'sha256': sha(raw), 'jobs': len(jobs)})
        for job in jobs:
            steps = [step for step in job.get('steps', [])
                     if step.get('name') == 'Run the suite shard including corpus checks']
            if len(steps) > 1:
                raise AssertionError('ordinary job has multiple suite steps')
            if (not steps or not steps[0].get('started_at') or not job.get('started_at')
                    or steps[0].get('conclusion') == 'skipped'):
                if 'shard' in job.get('name', '').lower():
                    incomplete.append({'source': str(path), 'id': job.get('id'),
                                       'name': job.get('name'), 'status': job.get('status'),
                                       'reason': 'no observed executed ordinary-step start'})
                continue
            start = datetime.fromisoformat(job['started_at'].replace('Z', '+00:00'))
            ready = datetime.fromisoformat(steps[0]['started_at'].replace('Z', '+00:00'))
            seconds = (ready - start).total_seconds()
            if start.tzinfo is None or ready.tzinfo is None or seconds < 0:
                raise AssertionError('invalid observed ordinary setup interval')
            row = {'source': str(path), 'id': job['id'], 'name': job['name'],
                   'run_id': job.get('run_id'), 'head_sha': job.get('head_sha'),
                   'html_url': job.get('html_url'),
                   'status': job.get('status'), 'conclusion': job.get('conclusion'),
                   'job_started_at': job['started_at'],
                   'ordinary_started_at': steps[0]['started_at'], 'setup_seconds': seconds}
            if steps[0].get('completed_at'):
                end = datetime.fromisoformat(steps[0]['completed_at'].replace('Z', '+00:00'))
                if end < ready:
                    raise AssertionError('invalid observed ordinary execution interval')
                row.update(ordinary_completed_at=steps[0]['completed_at'],
                           ordinary_wall_seconds=(end - ready).total_seconds(),
                           ordinary_conclusion=steps[0].get('conclusion'))
            signal_steps = [step for step in job.get('steps', [])
                            if step.get('name') == 'Run replacement controls with one ambient OS thread']
            if (len(signal_steps) == 1 and signal_steps[0].get('started_at')
                    and signal_steps[0].get('completed_at')
                    and signal_steps[0].get('conclusion') != 'skipped'):
                signal_start = datetime.fromisoformat(signal_steps[0]['started_at'].replace('Z', '+00:00'))
                signal_end = datetime.fromisoformat(signal_steps[0]['completed_at'].replace('Z', '+00:00'))
                if signal_end < signal_start:
                    raise AssertionError('invalid observed signal-step interval')
                row.update(signal_wall_seconds=(signal_end - signal_start).total_seconds(),
                           signal_conclusion=signal_steps[0].get('conclusion'))
                if job.get('completed_at'):
                    job_end = datetime.fromisoformat(job['completed_at'].replace('Z', '+00:00'))
                    if job_end < signal_end:
                        raise AssertionError('invalid observed post-signal interval')
                    row.update(post_signal_wall_seconds=(job_end - signal_end).total_seconds(),
                               complete_job_wall_seconds=(job_end - start).total_seconds())
            observed.append(row)
    if not observed:
        raise AssertionError('setup evidence contains no observed ordinary-job setup interval')
    return {'sources': sources, 'observed_jobs': observed, 'unobserved_jobs': incomplete,
            'reference_setup_seconds': max(row['setup_seconds'] for row in observed),
            'basis': 'maximum observed job-start to ordinary-pytest-step-start interval across supplied snapshots',
            'runtime_bound': False,
            'scope': 'historical snapshots, not an observed run of the reconciled candidate'}


def combined_budget(event, proof, setup):
    """Keep observations, file-work estimates and available wall time distinct."""
    limit = 7200  # Every event since 2026-12-27; pull requests had 5400 before (#6467).
    observed_setup = setup['reference_setup_seconds']
    signal_limit = proof['signal_step_timeout_seconds']
    work = proof['ordinary_shard_estimated_load_seconds'][1]
    budget = {
        'job_timeout_seconds': limit, 'signal_step_limit_seconds': signal_limit,
        'setup_reference_seconds': observed_setup,
        'ordinary_wall_time_available_after_setup_reference_and_signal_limit_seconds':
            limit - observed_setup - signal_limit,
        'ordinary_file_workload_estimate_seconds': work,
        'serial_workload_plus_signal_and_setup_reference_seconds': work + signal_limit + observed_setup,
        'serial_scenario_headroom_seconds': limit - work - signal_limit - observed_setup,
        'setup_is_observed_reference_not_upper_bound': True,
        'unbudgeted_overhead': ['pytest collection', 'hygiene check', 'artifact upload', 'runner variation'],
        'runtime_guarantee': False,
    }
    if event == 'pull_request':
        budget['ordinary_estimate_scope'] = (
            'sum of file-work scheduling estimates; xdist runs up to four workers, '
            'so the serial scenario is not a predicted wall time or proof of completion')
    else:
        budget.update(
            ordinary_estimate_scope='reserved admission-file scheduling estimate, minimum 6000 seconds',
            historical_full_test_seconds={'minimum': 3410, 'maximum': 4994},
            historical_full_test_plus_signal_and_setup_reference_seconds={
                'minimum': 3410 + signal_limit + observed_setup,
                'maximum': 4994 + signal_limit + observed_setup},
            historical_max_scenario_headroom_seconds=limit - 4994 - signal_limit - observed_setup,
            historical_scenario_scope='full test only; excludes the other admission-file cases and unbudgeted overhead')
    return budget


def ownership(nodes, setup):
    sys.path[:0] = [str(ROOT), str(ROOT / 'src')]
    from utils import pytest_shard as shard
    from scripts.adhoc import audit_stalled_admission_lanes_6458_20261206 as admission
    event_plan, workflow = workflow_ownership(shard)
    combined = admission.audit(nodes)
    whole = Counter(nodes)
    signal_nodes = [node for node in nodes if node.split('::', 1)[0] == shard.SIGNAL_FILE]
    events = {}
    for event, plan in event_plan.items():
        proof = combined['events'][event]
        if (set(proof['ordinary_shard_counts']) != set(plan['indices'])
                or proof['active_dedicated_lanes'] != plan['active_case_lanes']):
            raise AssertionError('combined event proof disagrees with the workflow owners')
        assignment = proof['ordinary_file_assignments']
        rows = [{'shard': index, 'case_occurrences': proof['ordinary_shard_counts'][index],
                 'files': sum(owner == index for owner in assignment.values()),
                 'estimated_case_seconds': proof['ordinary_shard_estimated_load_seconds'][index]}
                for index in plan['indices']]
        events[event] = {**proof, 'shards': rows, 'event_counter_preserved': True,
                         'ordinary_files': len(assignment),
                         'owned_occurrences': proof['owned_count'],
                         'expected_occurrences': proof['expected_count'],
                         'active_case_lanes': plan['active_case_lanes'],
                         'cross_owner_duplicates': [], 'extra_occurrences': [],
                         'combined_shard_one_budget': combined_budget(event, proof, setup)}
    return {'collection_occurrences': len(nodes), 'distinct_nodeids': len(whole),
            'repeated_nodeid_labels': sum(count > 1 for count in whole.values()),
            'repeated_occurrences': len(nodes) - len(whole),
            'dedicated_case_lanes': len(shard.DEDICATED_CASE_LANES),
            'dedicated_file_lanes': {shard.SIGNAL_LANE: {'file': shard.SIGNAL_FILE,
                                                       'case_occurrences': len(signal_nodes)}},
            'setup_evidence': setup, 'input_sha256': combined['input_sha256'],
            'combined_audit_sha256': sha(Path(__file__).read_bytes()),
            'collection_counter_sha256': combined['collection_counter_sha256'],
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
    parser.add_argument('--output', type=Path, default=ROOT / '.temp/designb-20261206/partition-audit')
    parser.add_argument('--collection-timeout', type=float, default=180)
    parser.add_argument('--run-isolated', action='store_true')
    parser.add_argument('--isolated-timeout', type=float, default=90)
    parser.add_argument('--setup-evidence', type=Path, action='append', required=True,
                        help='Repeatable complete saved GitHub jobs JSON; derive observed setup timestamps')
    args = parser.parse_args()
    if not all(0 < value < float('inf') for value in (args.collection_timeout, args.isolated_timeout)):
        parser.error('subprocess timeouts must be positive and finite')
    output = args.output.resolve()
    if output.exists():
        parser.error('audit output directory must be fresh')
    output.mkdir(parents=True)
    sys.pycache_prefix = str(output / 'pycache')
    sys.path[:0] = [str(ROOT), str(ROOT / 'src')]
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
               '-o', 'addopts=', '-p', 'no:cacheprovider', '-p', 'no:xdist', '-p', PLUGIN,
               '--partition-node-json=' + str(node_path)]
    env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'),
               PYTHONPYCACHEPREFIX=str(output / 'pycache'), PYTEST_DISABLE_PLUGIN_AUTOLOAD='1')
    for key in ('PYTEST_ADDOPTS', 'PYTEST_PLUGINS'):
        env.pop(key, None)
    try:
        setup = setup_reference(args.setup_evidence)
        result['collection'] = bounded(command, log=output / 'collection.log', env=env,
                                       timeout=args.collection_timeout)
        if result['collection']['returncode'] == 0:
            nodes = json.loads(node_path.read_text())['nodeids']
            result['partition'], signal_nodes = ownership(nodes, setup)
            if args.run_isolated:
                result['isolated'] = isolated_run(output, env, signal_nodes, args.isolated_timeout)
    except Exception as error:
        result.update(error=str(error), traceback=traceback.format_exc())
    result['immutable_after'] = immutable_identity()
    result['immutable_unchanged'] = result['immutable_after'] == result['immutable_before']
    result['passed'] = ('error' not in result and result.get('collection', {}).get('returncode') == 0
        and 'partition' in result
        and result['immutable_unchanged']
        and (not args.run_isolated or result.get('isolated', {}).get('passed', False)))
    write_json(output / 'audit.json', result)
    print(json.dumps(result, sort_keys=True), flush=True)
    return 0 if result['passed'] else 1


def pytest_addoption(parser):
    parser.addoption('--partition-node-json', default=None,
                     help='Issue 6454 read-only actual collection evidence')


@pytest.hookimpl(tryfirst=True)
def pytest_load_initial_conftests(early_config, parser, args):
    selected = (ROOT / 'src').resolve()
    foreign = [entry for entry in sys.path
               if (Path(entry) / 'data_sheets_schema').is_dir()
               and Path(entry).resolve() != selected]
    sys.path[:] = [entry for entry in sys.path if entry not in foreign]
    print('Collection excluded foreign editable roots:', foreign, flush=True)


def pytest_collection_finish(session):
    path = session.config.getoption('--partition-node-json')
    if path:
        write_json(Path(path), {'nodeids': [item.nodeid for item in session.items]})


if __name__ == '__main__':
    raise SystemExit(main())
