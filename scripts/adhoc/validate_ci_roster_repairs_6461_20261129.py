#!/usr/bin/env python3
"""Issue 6461, 2026-11-29: run offline CI repair checks in this worktree.

Inputs: pytest arguments, optional workflow/CI-reader inventory, existing environment.
Outputs: fresh log, JUnit and JSON receipt under --output. A parent subprocess
timeout bounds the run without installing a signal timer in pytest. The pytest
plugin removes foreign editable namespace roots; production checks stay intact.
"""
import argparse
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parents[2]
PLUGIN = 'scripts.adhoc.validate_ci_roster_repairs_6461_20261129'


def pytest_load_initial_conftests(early_config, parser, args):
    selected = (ROOT / 'src').resolve()
    foreign = [entry for entry in sys.path
               if (Path(entry) / 'data_sheets_schema').is_dir()
               and Path(entry).resolve() != selected]
    sys.path[:] = [entry for entry in sys.path if entry not in foreign]
    print('Validation excluded foreign editable roots:', foreign, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--label', required=True)
    parser.add_argument('--timeout', type=float, default=1800)
    parser.add_argument('--workflow-readers', action='store_true')
    parser.add_argument('--ci-related', action='store_true',
                        help='Issue 6465: all CI tests, shard/workflow readers and native round-3 controls')
    parser.add_argument('pytest_args', nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if not 0 < args.timeout < float('inf'):
        parser.error('timeout must be positive and finite')
    if Path(args.label).name != args.label or args.label in ('', '.', '..'):
        parser.error('label must be one filename component')
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    paths = {suffix: output / (args.label + '.' + suffix) for suffix in ('log', 'xml', 'json')}
    if any(path.exists() for path in paths.values()):
        parser.error('evidence paths must be fresh')
    pytest_args = args.pytest_args
    if pytest_args[:1] == ['--']:
        pytest_args = pytest_args[1:]
    readers = []
    support_files = []
    if args.workflow_readers:
        readers = subprocess.check_output(
            ['git', 'grep', '-l', '-e', 'main.yaml', '--', 'tests'],
            cwd=ROOT, text=True, timeout=20).splitlines()
    workflow_readers = list(readers)
    if args.ci_related:
        matches = subprocess.check_output(
            ['git', 'grep', '-l', '-e', 'pytest_shard', '-e', 'main.yaml', '--', 'tests'],
            cwd=ROOT, text=True, timeout=20).splitlines()
        # conftest.py is automatically loaded support, not a standalone test.
        support_files = [path for path in matches if Path(path).name == 'conftest.py']
        readers = sorted(set(readers) | (set(matches) - set(support_files))
                         | {str(path.relative_to(ROOT)) for path in (ROOT / 'tests').glob('test_ci_*.py')}
                         | {'tests/test_native_execution_round3_v2.py'})
    command = [sys.executable, '-m', 'pytest', '-p', 'no:cacheprovider',
               '-p', PLUGIN, *readers, *pytest_args, '--junitxml=' + str(paths['xml'])]
    environment = dict(os.environ, PYTHONPATH=str(ROOT / 'src'),
                       PYTHONPYCACHEPREFIX=str(output / 'pycache'))
    result = {'command': command, 'cwd': str(ROOT), 'workflow_reader_files': workflow_readers,
              'ci_related_files': readers if args.ci_related else [],
              'automatically_loaded_support_files': support_files,
              'timeout_seconds': args.timeout, 'source_commit': subprocess.check_output(
                  ['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True, timeout=20).strip()}
    started = time.monotonic()
    with paths['log'].open('xb') as stream:
        child = subprocess.Popen(command, cwd=ROOT, env=environment, stdout=stream,
                                 stderr=subprocess.STDOUT, start_new_session=True)
        try:
            child.wait(timeout=args.timeout)
            result.update(returncode=child.returncode, timed_out=False)
        except subprocess.TimeoutExpired:
            # Nested pytest/bash children share this fresh process group.
            # Finish them too before any later worktree-sensitive validation.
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
            result.update(returncode=None, timed_out=True)
    result['wall_seconds'] = time.monotonic() - started
    if paths['xml'].exists():
        try:
            suites = list(ET.parse(paths['xml']).getroot().iter('testsuite'))
            result['junit'] = {key: sum(int(suite.attrib.get(key, 0)) for suite in suites)
                               for key in ('tests', 'errors', 'failures', 'skipped')}
        except (ET.ParseError, OSError, ValueError) as error:
            result['junit_error'] = str(error)
    junit = result.get('junit', {})
    result['passed'] = (result['returncode'] == 0 and junit.get('tests', 0) > 0
                        and junit.get('errors') == junit.get('failures') == 0)
    with paths['json'].open('x') as stream:
        json.dump(result, stream, indent=2, sort_keys=True)
        stream.write('\n')
    print(json.dumps(result, sort_keys=True), flush=True)
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
