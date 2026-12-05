"""Issue 6547 / PR 6539, 2026-12-03: bounded, serial offline test receipts.

Inputs: selected pytest arguments, current worktree and interpreter, fresh paths.
Outputs: log, JUnit, source diff and JSON receipt. Uses the offline-canary CI
environment without a bytecode prefix, which transport_probe refuses.
"""
import argparse
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import signal
import subprocess
import sys
import time
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parents[2]


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT, timeout=30)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--label', required=True)
    parser.add_argument('--timeout', required=True, type=float)
    parser.add_argument('--basetemp', required=True, type=Path)
    parser.add_argument('pytest_args', nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if Path(args.label).name != args.label or args.label in ('', '.', '..'):
        parser.error('label must be one filename component')
    if not 0 < args.timeout < float('inf'):
        parser.error('timeout must be positive and finite')
    basetemp = args.basetemp.absolute()
    if basetemp.exists() or basetemp.is_symlink():
        parser.error('basetemp must be fresh')
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    paths = {suffix: output / (args.label + '.' + suffix)
             for suffix in ('log', 'xml', 'json', 'diff')}
    if any(path.exists() or path.is_symlink() for path in paths.values()):
        parser.error('evidence paths must be fresh')
    selection = args.pytest_args
    if selection[:1] == ['--']:
        selection = selection[1:]
    if not selection:
        parser.error('explicit pytest selection is required')
    command = [sys.executable, '-m', 'pytest', *selection,
               '-q', '-p', 'no:cacheprovider', '--basetemp=' + str(basetemp),
               '--junitxml=' + str(paths['xml'])]
    environment = dict(os.environ)
    for name in tuple(environment):
        if name.endswith('_API_KEY') or name in {
            'ANTHROPIC_AUTH_TOKEN', 'CLAUDE_CODE_OAUTH_TOKEN',
            'ANTHROPIC_BASE_URL', 'OPENAI_BASE_URL', 'PYTHONPYCACHEPREFIX',
        }:
            environment.pop(name)
    environment.update(PYTHONDONTWRITEBYTECODE='1', PYTHONPATH=os.pathsep.join(
        str(ROOT / path) for path in (
            'src', 'notes/matched_cborg_2026-09-13',
            'notes/matched_cborg_2026-09-13/native_controls')))
    sources = [Path(__file__), ROOT / '.github/workflows/main.yaml',
               ROOT / '.claude/commands/d4d-full-core.md', ROOT / 'poetry.lock',
               ROOT / 'pyproject.toml']
    controls = ROOT / 'notes/matched_cborg_2026-09-13/native_controls'
    sources += [controls / name for name in (
        'test_native_launch.py', 'native_command_policy.py', 'prepare_overlay_roster.py')]
    hashes = {str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
              for path in sources}
    diff = git('diff', '--binary', 'HEAD')
    with paths['diff'].open('xb') as stream:
        stream.write(diff)
    notes_before = git('status', '--ignored', '--porcelain', '--', 'notes/').decode()
    result = {'command': command, 'cwd': str(ROOT), 'timeout_seconds': args.timeout,
              'source_commit': git('rev-parse', 'HEAD').decode().strip(),
              'source_sha256': hashes, 'diff_sha256': hashlib.sha256(diff).hexdigest(),
              'python': sys.version, 'platform': platform.platform(),
              'dependencies': sorted((d.metadata['Name'], d.version)
                                     for d in importlib.metadata.distributions()),
              'environment': {key: environment[key] for key in (
                  'PYTHONDONTWRITEBYTECODE', 'PYTHONPATH')}}
    started = time.monotonic()
    with paths['log'].open('xb') as stream:
        child = subprocess.Popen(command, cwd=ROOT, env=environment, stdout=stream,
                                 stderr=subprocess.STDOUT, start_new_session=True)
        try:
            child.wait(timeout=args.timeout)
            result.update(returncode=child.returncode, timed_out=False)
        except subprocess.TimeoutExpired:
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
            result.update(returncode=child.returncode, timed_out=True)
    result['wall_seconds'] = time.monotonic() - started
    result['inputs_unchanged'] = all(
        hashlib.sha256(path.read_bytes()).hexdigest() == hashes[str(path.relative_to(ROOT))]
        for path in sources) and git('diff', '--binary', 'HEAD') == diff
    result['notes_status_before'] = notes_before
    result['notes_status_after'] = git('status', '--ignored', '--porcelain', '--', 'notes/').decode()
    # CI allows child-created bytecode, but no other new path under notes/.
    def without_bytecode(status):
        return [line for line in status.splitlines()
                if not (line.startswith('!! ') and line.endswith('/__pycache__/'))]
    result['notes_preserved'] = (without_bytecode(result['notes_status_after'])
                                 == without_bytecode(notes_before))
    if paths['xml'].is_file():
        suites = list(ET.parse(paths['xml']).getroot().iter('testsuite'))
        result['junit'] = {key: sum(int(suite.attrib.get(key, 0)) for suite in suites)
                           for key in ('tests', 'errors', 'failures', 'skipped')}
    result['artifacts'] = {suffix: {'bytes': paths[suffix].stat().st_size,
        'sha256': hashlib.sha256(paths[suffix].read_bytes()).hexdigest()}
        for suffix in ('log', 'xml', 'diff') if paths[suffix].is_file()}
    junit = result.get('junit', {})
    result['passed'] = (result['returncode'] == 0 and not result['timed_out']
                        and junit.get('tests', 0) > 0
                        and junit.get('errors') == junit.get('failures') == 0
                        and result['inputs_unchanged'] and result['notes_preserved'])
    with paths['json'].open('x') as stream:
        json.dump(result, stream, indent=2, sort_keys=True)
        stream.write('\n')
    print(json.dumps({key: result[key] for key in (
        'passed', 'returncode', 'timed_out', 'wall_seconds', 'inputs_unchanged',
        'notes_preserved', 'junit')}, sort_keys=True), flush=True)
    print(paths['json'], flush=True)
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
