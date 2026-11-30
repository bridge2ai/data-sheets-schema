#!/usr/bin/env python3
"""Issues 6478/6479, 2026-11-30: preserve bounded round-2 validation evidence.

Inputs: committed checkout, local dependency paths, or completed validator receipts.
Outputs: fresh process receipts, a normal-invocation confinement proof in a local
clone, and per-file JUnit counts. No network, native execution or alarm wrapper.
"""
import argparse
from collections import Counter
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import signal
import stat
import subprocess
import sys
import time
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True


def write_new(path, value):
    with path.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, indent=2, sort_keys=True)
        stream.write('\n')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(*args, cwd=ROOT):
    return subprocess.check_output(['git', *args], cwd=cwd, text=True, timeout=60).strip()


def bounded(command, output, label, timeout, *, cwd=ROOT, env=None):
    if Path(label).name != label or label in ('', '.', '..'):
        raise ValueError('label must be one filename component')
    if not 0 < timeout < float('inf'):
        raise ValueError('timeout must be positive and finite')
    output.mkdir(parents=True, exist_ok=True)
    log, receipt = output / (label + '.log'), output / (label + '.json')
    if log.exists() or receipt.exists():
        raise ValueError('process evidence must be fresh')
    started, timed_out = time.monotonic(), False
    with log.open('xb') as stream:
        process = subprocess.Popen(command, cwd=cwd, env=env, stdout=stream,
                                   stderr=subprocess.STDOUT, start_new_session=True)
        try:
            process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
            try:
                os.killpg(process.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                pass
            finally:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                process.wait(timeout=5)
    result = {'source_commit': git('rev-parse', 'HEAD'), 'command': command,
              'cwd': str(cwd), 'returncode': process.returncode, 'timed_out': timed_out,
              'timeout_seconds': timeout, 'wall_seconds': time.monotonic() - started,
              'log_sha256': sha(log), 'passed': not timed_out and process.returncode == 0}
    write_new(receipt, result)
    return result


def snapshot(root, excluded):
    """Include ignored files, Git metadata and symlinks without following them."""
    result = {}
    for directory, names, files in os.walk(root, followlinks=False):
        parent = Path(directory)
        names[:] = sorted(name for name in names if parent / name not in excluded)
        for name in sorted(names + files):
            path = parent / name
            if path in excluded:
                continue
            info = path.lstat()
            row = {'mode': stat.S_IMODE(info.st_mode)}
            if path.is_symlink():
                row.update(kind='symlink', target=os.readlink(path))
            elif path.is_dir():
                row.update(kind='directory')
            elif path.is_file():
                row.update(kind='file', bytes=info.st_size, sha256=sha(path))
            else:
                raise ValueError('unexpected filesystem object: ' + str(path))
            result[str(path.relative_to(root))] = row
    return result


def hygiene(args):
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    checkout = output / 'checkout'
    head = git('rev-parse', 'HEAD')
    offline = dict(os.environ, GIT_ALLOW_PROTOCOL='file', GIT_NO_LAZY_FETCH='1')
    subprocess.run(['git', 'clone', '--shared', '--no-checkout', '--local', str(ROOT), str(checkout)],
                   env=offline, check=True, timeout=120, capture_output=True)
    subprocess.run(['git', 'checkout', '--detach', head], cwd=checkout,
                   env=offline, check=True, timeout=120, capture_output=True)
    environment = checkout / '.venv'
    setup = bounded([sys.executable, '-B', str(checkout / 'scripts/adhoc/prepare_admission_diagnostic_env_6471_20261130.py'),
                     '--env', str(environment), '--base-python', str(args.base_python),
                     '--shared-site', str(args.shared_site)], output, 'environment', 180)
    if not setup['passed']:
        raise ValueError('private environment setup failed')
    declared = checkout / '.temp/reporter'
    # The admission probe must live outside the selected source authority.
    basetemp = output / 'fixtures'
    declared.parent.mkdir()
    reporter = checkout / 'scripts/adhoc/report_followup_checks_6473_6474_20261130.py'
    validator = checkout / 'scripts/adhoc/validate_ci_roster_repairs_6461_20261129.py'
    assert not (reporter.parent / '__pycache__').exists()
    before = snapshot(checkout, {declared, basetemp})
    write_new(output / 'before.json', before)
    env = dict(os.environ, PYTHONPATH=str(checkout / 'src'))
    for name in ('PYTHONDONTWRITEBYTECODE', 'PYTHONPYCACHEPREFIX', 'PYTEST_ADDOPTS', 'PYTEST_PLUGINS'):
        env.pop(name, None)
    command = [str(environment / 'bin/python'), str(reporter), '--group', 'admission',
               '--output', str(declared), '--label', 'normal', '--timeout', '600',
               '--basetemp', str(basetemp)]
    run = bounded(command, output, 'normal-invocation', args.timeout, cwd=checkout, env=env)
    after = snapshot(checkout, {declared, basetemp})
    write_new(output / 'after.json', after)
    summary_path = declared / 'normal.summary.json'
    summary = json.loads(summary_path.read_text()) if summary_path.is_file() else {}
    delta = {name: {'before': before.get(name), 'after': after.get(name)}
             for name in sorted(set(before) | set(after)) if before.get(name) != after.get(name)}
    result = {'source_commit': head, 'clone_head': git('rev-parse', 'HEAD', cwd=checkout),
              'normal_invocation': run, 'excluded_roots': [str(declared), str(basetemp)],
              'manifest_includes_git_hidden_and_ignored': True, 'symlinks_followed': False,
              'scope': 'All clone files including its private environment and Git metadata; external dependency directories and symlink targets are not walked.',
              'initial_helper_cache_absent': True, 'external_bytecode_suppression': False,
              'reporter_sha256': sha(reporter), 'validator_sha256': sha(validator),
              'outside_output_changes': delta, 'reporter_summary': summary,
              'passed': run['passed'] and summary.get('passed') is True and not delta
                        and git('rev-parse', 'HEAD', cwd=checkout) == head}
    write_new(output / 'hygiene-proof.json', result)
    return result


def summarize(args):
    output = args.output.resolve()
    receipt = json.loads((output / (args.label + '.json')).read_text())
    spec = importlib.util.spec_from_file_location('round2_reporter', ROOT / 'scripts/adhoc/report_followup_checks_6473_6474_20261130.py')
    reporter = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(reporter)
    expected = reporter.inventory()['ci_and_authority_union']
    prefixes = {path: path.removesuffix('.py').replace('/', '.') for path in expected}
    per_file, outcomes, skips = {}, Counter(), []
    cases = list(ET.parse(output / (args.label + '.xml')).getroot().iter('testcase'))
    for case in cases:
        classname = case.attrib['classname']
        matches = [path for path, prefix in prefixes.items()
                   if classname == prefix or classname.startswith(prefix + '.')]
        if len(matches) != 1:
            raise ValueError('unmapped or ambiguous JUnit class: ' + classname)
        outcome = next((tag for tag in ('error', 'failure', 'skipped') if case.find(tag) is not None), 'passed')
        per_file.setdefault(matches[0], Counter())[outcome] += 1
        outcomes[outcome] += 1
        if outcome == 'skipped':
            skips.append({'file': matches[0], 'name': case.attrib['name'], 'reason': case.find('skipped').attrib})
    passed = (receipt['passed'] and receipt['returncode'] == 0 and not receipt['timed_out']
              and receipt['source_commit'] == git('rev-parse', 'HEAD')
              and set(per_file) == set(expected) and len(cases) == receipt['junit']['tests']
              and not outcomes['error'] and not outcomes['failure'])
    result = {'source_commit': receipt['source_commit'], 'passed': bool(passed),
              'per_file': per_file, 'outcomes': outcomes, 'skips': skips,
              'required_files': expected, 'cases': len(cases), 'receipt': receipt,
              'artifacts': {suffix: {'sha256': sha(output / (args.label + '.' + suffix)),
                                     'bytes': (output / (args.label + '.' + suffix)).stat().st_size}
                            for suffix in ('json', 'xml', 'log')}}
    write_new(output / (args.label + '.summary.json'), result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('hygiene', 'run', 'summarize'))
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--label')
    parser.add_argument('--timeout', type=float, default=660)
    parser.add_argument('--base-python', type=Path)
    parser.add_argument('--shared-site', type=Path)
    args, command = parser.parse_known_args()
    if command[:1] == ['--']:
        command = command[1:]
    if args.mode == 'hygiene':
        if command or args.base_python is None or args.shared_site is None:
            parser.error('hygiene requires --base-python and --shared-site, without a command')
        if not 610 < args.timeout < float('inf'):
            parser.error('hygiene outer timeout must exceed the inner 600-second bound and cleanup')
        result = hygiene(args)
    elif args.mode == 'run':
        if not command or not args.label:
            parser.error('run requires --label and a command after --')
        result = bounded(command, args.output.resolve(), args.label, args.timeout)
    else:
        if command or not args.label:
            parser.error('summarize requires --label, without a command')
        result = summarize(args)
    print(json.dumps({key: result[key] for key in ('source_commit', 'passed')}))
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
