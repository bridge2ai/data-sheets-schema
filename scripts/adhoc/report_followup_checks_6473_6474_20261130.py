#!/usr/bin/env python3
"""Issues 6473/6474, 2026-11-30: count the required offline follow-up checks.

Inputs: one named test group, fresh owned basetemp and the project interpreter. Execution
reuses validate_ci_roster_repairs_6461_20261129.py and its parent process-group
bound. Outputs: its unchanged log/XML/receipt plus fresh case-count and summary
JSON files. Collection-only success is assessed separately from executed tests.
No production imports, workflow dispatch, model execution or alarm wrapper.
"""
import argparse
from collections import Counter
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parents[2]
PLUGIN = 'scripts.adhoc.report_followup_checks_6473_6474_20261130'
RUNNER = Path(__file__).with_name('validate_ci_roster_repairs_6461_20261129.py')
AUTHORITY = ('tests/test_native_execution_ci_v2.py',
             'tests/test_native_execution_round3_v2.py',
             'tests/test_native_execution_registration_v2.py')
INDIRECT_WORKFLOW_READERS = ('tests/test_audit_recall_leak.py',)
GROUPS = ('admission', 'ci-and-authority', 'd128', 'collection')


def write_new(path, value):
    with path.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, indent=2, sort_keys=True)
        stream.write('\n')


def git_matches(pattern):
    result = subprocess.run(['git', 'grep', '-l', '-e', pattern, '--', 'tests'],
                            cwd=ROOT, text=True, capture_output=True, timeout=20)
    if result.returncode not in (0, 1):
        raise RuntimeError('test inventory failed: ' + result.stderr)
    return result.stdout.splitlines()


def inventory():
    workflow = git_matches('main.yaml')
    sharder = git_matches('pytest_shard')
    ci = sorted(str(path.relative_to(ROOT)) for path in (ROOT / 'tests').glob('test_ci_*.py'))
    support = sorted(path for path in set(workflow + sharder) if Path(path).name == 'conftest.py')
    related = sorted((set(workflow + sharder + ci) - set(support))
                     | set(AUTHORITY + INDIRECT_WORKFLOW_READERS))
    return {'workflow_readers': workflow, 'sharder_text_readers': sharder,
            'ci_files': ci, 'automatically_loaded_support': support,
            'authority_files': list(AUTHORITY),
            'indirect_workflow_readers': list(INDIRECT_WORKFLOW_READERS),
            'ci_and_authority_union': related}


def pytest_addoption(parser):
    parser.addoption('--followup-case-json', help='Fresh physical-file case evidence for issues 6473/6474')


def pytest_configure(config):
    selected = config.getoption('--followup-case-json')
    if selected:
        path = Path(selected).resolve()
        if path.exists() or path.is_symlink():
            raise ValueError('case evidence path must be fresh')
        if config.getoption('numprocesses', default=None) or hasattr(config, 'workerinput'):
            raise ValueError('follow-up case evidence requires serial pytest')
        config.pluginmanager.register(CaseCounts(path, config), 'followup_case_counts_6473_6474')


class CaseCounts:
    def __init__(self, path, config):
        self.path, self.config = path, config
        self.nodes, self.deselected, self.cases, self.collection_errors = [], [], [], []
        self.active = {}

    def pytest_collection_finish(self, session):
        self.nodes = [item.nodeid for item in session.items]

    def pytest_deselected(self, items):
        self.deselected.extend(item.nodeid for item in items)

    def pytest_collectreport(self, report):
        if report.failed:
            self.collection_errors.append(report.nodeid)

    def pytest_runtest_logstart(self, nodeid, location):
        row = {'nodeid': nodeid, 'file': nodeid.split('::', 1)[0], 'phases': {}}
        self.cases.append(row)
        self.active[nodeid] = row

    def pytest_runtest_logreport(self, report):
        self.active[report.nodeid]['phases'][report.when] = report.outcome

    def pytest_sessionfinish(self, session, exitstatus):
        by_file = {}
        for node in self.nodes:
            file = node.split('::', 1)[0]
            by_file.setdefault(file, Counter())['collected'] += 1
        for row in self.cases:
            phases = row['phases']
            if phases.get('setup') == 'failed' or phases.get('teardown') == 'failed':
                outcome = 'errors'
            elif phases.get('call') == 'failed':
                outcome = 'failed'
            elif 'skipped' in phases.values():
                outcome = 'skipped'
            elif phases.get('call') == 'passed' and phases.get('teardown') == 'passed':
                outcome = 'passed'
            else:
                outcome = 'incomplete'
            row['outcome'] = outcome
            by_file.setdefault(row['file'], Counter())[outcome] += 1
        fields = ('collected', 'passed', 'failed', 'skipped', 'errors', 'incomplete')
        counts = {file: {key: values[key] for key in fields} for file, values in sorted(by_file.items())}
        totals = {key: sum(row[key] for row in counts.values()) for key in fields}
        write_new(self.path, {'collect_only': bool(self.config.option.collectonly),
            'hook_exitstatus': int(exitstatus), 'selected_nodeids': self.nodes,
            'deselected_nodeids': self.deselected, 'collection_errors': self.collection_errors,
            'execution_records': self.cases, 'per_file': counts, 'totals': totals})


def report(paths, group, selected_inventory, dispatcher_code):
    receipt = json.loads(paths['json'].read_text())
    cases = json.loads(paths['cases.json'].read_text()) if paths['cases.json'].is_file() else None
    artifacts = {}
    for name, path in paths.items():
        if path.is_file():
            artifacts[name] = {'path': str(path), 'bytes': path.stat().st_size,
                               'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
    xml_cases, xml_error = [], None
    try:
        xml_cases = list(ET.parse(paths['xml']).getroot().iter('testcase'))
    except (OSError, ET.ParseError) as error:
        xml_error = str(error)
    xml_counts = {'tests': len(xml_cases), **{tag: sum(row.find(tag) is not None for row in xml_cases)
                                            for tag in ('failure', 'error', 'skipped')}}
    totals = cases['totals'] if cases else {}
    complete_artifacts = len(artifacts) == len(paths) and all(row['bytes'] > 0 for row in artifacts.values())
    normal_exit = (receipt.get('returncode') == 0 and receipt.get('timed_out') is False
                   and complete_artifacts and xml_error is None)
    collected = cases is not None and totals['collected'] > 0 and not cases['collection_errors']
    no_errors = not any(totals.get(key, 0) for key in ('failed', 'errors', 'incomplete'))
    if group == 'collection':
        passed = (normal_exit and collected and cases['collect_only']
                  and not cases['execution_records'] and xml_counts['tests'] == 0)
    else:
        passed = (normal_exit and collected and not cases['collect_only'] and no_errors
                  and receipt.get('passed') is True
                  and len(cases['execution_records']) == totals['collected'] == xml_counts['tests']
                  and totals['passed'] + totals['skipped'] == totals['collected'])
    return {'group': group, 'passed': bool(passed), 'source_commit': receipt['source_commit'],
            'command': receipt['command'], 'cwd': receipt['cwd'], 'inventory': selected_inventory,
            'parent_dispatcher_returncode': dispatcher_code, 'parent_receipt_passed': receipt['passed'],
            'child_returncode': receipt['returncode'], 'timed_out': receipt['timed_out'],
            'wall_seconds': receipt['wall_seconds'], 'artifacts': artifacts,
            'junit_cases': xml_counts, 'junit_error': xml_error,
            'complete_artifacts': complete_artifacts,
            'per_file': cases['per_file'] if cases else {}, 'totals': totals,
            'limitations': ['The existing runner marks zero-test JUnit as failed; collection-only '
                            'success here requires a normal child exit, nonempty completed collection, '
                            'no collection errors, and no executed cases.']}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--group', required=True, choices=GROUPS)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--basetemp', required=True, type=Path,
                        help='Fresh owned pytest temporary directory; an existing path is refused')
    parser.add_argument('--label', required=True)
    parser.add_argument('--timeout', required=True, type=float)
    args = parser.parse_args()
    if Path(args.label).name != args.label or args.label in ('', '.', '..'):
        parser.error('label must be one filename component')
    if not 0 < args.timeout < float('inf'):
        parser.error('timeout must be positive and finite')
    basetemp = args.basetemp.absolute()
    basetemp = basetemp.parent.resolve(strict=True) / basetemp.name
    if basetemp.exists() or basetemp.is_symlink():
        parser.error('pytest basetemp must be fresh; existing paths are never reused')
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    paths = {suffix: output / (args.label + '.' + suffix)
             for suffix in ('log', 'xml', 'json', 'cases.json')}
    summary = output / (args.label + '.summary.json')
    if any(path.exists() or path.is_symlink() for path in (*paths.values(), summary)):
        parser.error('all evidence paths must be fresh')
    selected_inventory = inventory()
    pytest_args = ['-q', '-o', 'addopts=', '-p', 'no:xdist', '-p', PLUGIN,
                   '--basetemp=' + str(basetemp),
                   '--followup-case-json=' + str(paths['cases.json'])]
    selection = {
        'admission': ['tests/test_native_admission_failure.py', '-k', 'not full_shared_path'],
        'ci-and-authority': list(INDIRECT_WORKFLOW_READERS),
        'd128': ['tests/test_native_d128_scanner_comparison.py::'
                 'test_d128_final_composition_has_only_the_finite_approved_scanner_differences'],
        'collection': ['tests', '--collect-only'],
    }
    options = ['--workflow-readers', '--ci-related'] if args.group == 'ci-and-authority' else []
    command = [str(RUNNER), '--output', str(output), '--label', args.label,
               '--timeout', str(args.timeout), *options, '--', *pytest_args, *selection[args.group]]
    spec = importlib.util.spec_from_file_location('followup_existing_runner_6473_6474', RUNNER)
    runner = importlib.util.module_from_spec(spec)
    # The validator's child cache prefix does not cover this parent import.
    previous_bytecode = sys.dont_write_bytecode
    try:
        sys.dont_write_bytecode = True
        spec.loader.exec_module(runner)
    finally:
        sys.dont_write_bytecode = previous_bytecode
    original_argv = sys.argv
    try:
        sys.argv = command
        dispatcher_code = runner.main()
    finally:
        sys.argv = original_argv
    result = report(paths, args.group, selected_inventory, dispatcher_code)
    if args.group == 'ci-and-authority':
        actual = json.loads(paths['json'].read_text())['ci_related_files']
        actual = sorted(set(actual) | set(selection[args.group]))
        result['inventory_matches_runner'] = actual == selected_inventory['ci_and_authority_union']
        result['required_files_collected'] = set(result['per_file']) == set(selected_inventory['ci_and_authority_union'])
        result['passed'] = (result['passed'] and result['inventory_matches_runner']
                            and result['required_files_collected'])
    write_new(summary, result)
    printed = {'summary': str(summary), 'passed': result['passed'], 'totals': result['totals']}
    print(json.dumps(printed, sort_keys=True))
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
