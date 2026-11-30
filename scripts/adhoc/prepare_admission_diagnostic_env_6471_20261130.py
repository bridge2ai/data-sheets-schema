"""Prepare an isolated worktree import environment for issue 6471, 2026-11-30.

Inputs: a fresh --env directory, base Python 3.13, and the existing dependency
site-packages directory. Outputs: a private venv, one plain-path .pth file,
and diagnostic-environment.json inside the new venv. No dependency installation,
download or copying; shared files and the worktree .venv link remain untouched.
The --inspect child runs under the new interpreter with -I -B and verifies real
startup imports without changing sys.path. The receipt contains no metadata
email fields. Optional standalone --census-output writes and fully verifies a
real environment manifest. Neither mode is a full admission-test result.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import importlib
from importlib import metadata
import json
import os
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SHARED_SITE = Path(
    '/Users/marcin/Documents/VIMSS/ontology/bridge2ai/data-sheets-schema'
    '/.venv/lib/python3.13/site-packages')
PTH_NAME = 'admission_diagnostic_6471.pth'


def inspect_environment(args):
    """Read startup state only: no site.addsitedir or sys.path assignment."""
    target = args.env.resolve()
    shared = args.shared_site.resolve()
    private_site = target / 'lib/python3.13/site-packages'
    source = ROOT / 'src'
    result = {
        'passed': False,
        'checked_at_utc': datetime.now(timezone.utc).isoformat(),
        'interpreter': sys.executable,
        'interpreter_physical': str(Path(sys.executable).resolve(strict=True)),
        'version': sys.version,
        'prefix': sys.prefix,
        'base_prefix': sys.base_prefix,
        'isolated': bool(sys.flags.isolated),
        'dont_write_bytecode': bool(sys.flags.dont_write_bytecode),
        'sys_path': sys.path,
        'worktree': str(ROOT),
        'private_site': str(private_site),
        'shared_dependency_site': str(shared),
        'checks': {}, 'imports': {}, 'errors': [],
        'limits': [
            'Private preparation adds shared dependencies as a plain path; standalone inspection does not change the inspected interpreter startup.',
            'Own-project metadata may describe another worktree, as allowed by _own_record_entry.',
            'Without --census-output this checks startup imports and namespace only; neither mode executes the admission test.',
        ],
    }
    checks = result['checks']
    checks['python_3_13'] = sys.version_info[:2] == (3, 13)
    checks['isolated_no_bytecode'] = bool(sys.flags.isolated and sys.flags.dont_write_bytecode
                                        and sys.flags.ignore_environment and sys.flags.no_user_site)
    checks['requested_venv'] = Path(sys.prefix).resolve() == target and sys.prefix != sys.base_prefix
    pth = private_site / PTH_NAME
    result['plain_path_pth'] = str(pth)
    expected = str(source) + '\n' + str(shared) + '\n'
    checks['plain_path_pth'] = pth.is_file() and pth.read_text() == expected
    if pth.is_file():
        result['plain_path_pth_sha256'] = hashlib.sha256(pth.read_bytes()).hexdigest()
    paths = [str(Path(path).resolve()) for path in sys.path]
    order = [paths.index(str(path)) if str(path) in paths else -1
             for path in (private_site, source, shared)]
    checks['declared_path_order'] = 0 <= order[0] < order[1] < order[2]

    # Import each independently so even the old shared environment produces
    # a receipt with its actual namespace and the missing verifier diagnosis.
    modules = {}
    for name in ('data_sheets_schema', 'data_sheets_schema.native_environment_manifest',
                 'data_sheets_schema.native_prepared_verifier', 'pytest', 'linkml.generators.pydanticgen'):
        try:
            module = importlib.import_module(name)
            modules[name] = module
            result['imports'][name] = {'passed': True, 'file': getattr(module, '__file__', None)}
        except Exception as error:
            result['imports'][name] = {'passed': False, 'error_type': type(error).__name__}
            if isinstance(error, ModuleNotFoundError):
                result['imports'][name]['missing_module'] = error.name
    package = modules.get('data_sheets_schema')
    result['namespace_paths'] = list(getattr(package, '__path__', ()))
    expected_package = source / 'data_sheets_schema'
    checks['expected_namespace'] = {Path(path).resolve() for path in result['namespace_paths']} == {expected_package}
    for short in ('native_prepared_verifier', 'native_environment_manifest'):
        module = modules.get('data_sheets_schema.' + short)
        path = Path(module.__file__).resolve() if module is not None else None
        checks[short + '_current_worktree'] = path == expected_package / (short + '.py')
        if path is not None:
            result[short + '_file'] = str(path)
            result[short + '_sha256'] = hashlib.sha256(path.read_bytes()).hexdigest()
    environment = modules.get('data_sheets_schema.native_environment_manifest')
    checks['exact_namespace_guard'] = False
    try:
        if environment is not None:
            environment._own_source_authority()
            checks['exact_namespace_guard'] = environment.ROOT == ROOT
    except Exception as error:
        result['errors'].append({'check': 'exact_namespace_guard', 'error_type': type(error).__name__})
    generator = modules.get('linkml.generators.pydanticgen')
    checks['pydantic_generator'] = isinstance(getattr(generator, 'PydanticGenerator', None), type)
    try:
        own = metadata.distribution('data-sheets-schema')
        result['own_distribution_version'] = own.version
        result['own_distribution_site'] = str(own.locate_file(''))
        checks['own_distribution_metadata'] = True
    except Exception as error:
        checks['own_distribution_metadata'] = False
        result['errors'].append({'check': 'own_distribution_metadata', 'error_type': type(error).__name__})
    result['passed'] = all(checks.values()) and all(row['passed'] for row in result['imports'].values())
    if args.census_output is not None:
        checks['environment_census'] = False
        if result['passed']:
            try:
                path = args.census_output.absolute()
                path = path.parent.resolve(strict=True) / path.name
                if os.path.lexists(path):
                    raise FileExistsError('environment census output must be fresh')
                pin = environment.write(str(path))  # Includes verify(pin, mode='full').
                persisted_bytes = path.stat().st_size
                result['environment_census'] = {'pin': pin, 'persisted_bytes': persisted_bytes,
                                                'full_verification': 'write calls verify(mode=full)'}
                checks['environment_census'] = persisted_bytes > 0 and persisted_bytes == pin['bytes']
            except Exception as error:
                result['errors'].append({'check': 'environment_census', 'error_type': type(error).__name__})
        else:
            result['environment_census'] = {'skipped': 'startup import or namespace checks failed'}
        result['passed'] = result['passed'] and checks['environment_census']
    return result


def write_receipt(path, value):
    with path.open('x') as stream:
        json.dump(value, stream, indent=2, sort_keys=True)
        stream.write('\n')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--env', type=Path, required=True, help='Fresh private venv directory')
    parser.add_argument('--base-python', type=Path,
                        default=Path(getattr(sys, '_base_executable', sys.executable)))
    parser.add_argument('--shared-site', type=Path, default=DEFAULT_SHARED_SITE)
    parser.add_argument('--inspect', action='store_true', help='Internal isolated-child inspection mode')
    parser.add_argument('--receipt', type=Path, help='Fresh receipt path for standalone --inspect')
    parser.add_argument('--census-output', type=Path, help='Fresh manifest path for standalone --inspect')
    args = parser.parse_args()
    if args.inspect:
        result = inspect_environment(args)
        if args.receipt is not None:
            write_receipt(args.receipt, result)
        print(json.dumps(result, indent=2, sort_keys=True))
        raise SystemExit(0 if result['passed'] else 1)
    if args.receipt is not None or args.census_output is not None:
        parser.error('--receipt and --census-output are only for standalone --inspect')

    # Resolve the parent only: an existing target, including a dangling symlink,
    # must never be reused, cleared, or replaced.
    target = args.env.absolute()
    target = target.parent.resolve(strict=True) / target.name
    if os.path.lexists(target):
        raise FileExistsError('refusing to reuse an existing environment path: ' + str(target))
    shared = args.shared_site.resolve(strict=True)
    if not shared.is_dir():
        raise ValueError('shared dependency site must be an existing directory')
    source = ROOT / 'src'
    if not (source / 'data_sheets_schema/native_prepared_verifier.py').is_file():
        raise ValueError('current worktree lacks the prepared verifier source')
    for path in (source, shared):
        if '\n' in str(path) or '\r' in str(path):
            raise ValueError('plain .pth paths cannot contain line separators')
    base = args.base_python.resolve(strict=True)
    target.mkdir()
    receipt_path = target / 'diagnostic-environment.json'
    receipt = {'purpose': 'issue 6471 private worktree import environment',
               'created_at_utc': datetime.now(timezone.utc).isoformat(),
               'worktree': str(ROOT), 'base_python': str(base), 'environment': str(target),
               'shared_dependency_site': str(shared), 'passed': False}
    try:
        subprocess.run([str(base), '-I', '-B', '-m', 'venv', '--without-pip', '--symlinks', str(target)],
                       check=True, timeout=60)
        private_site = target / 'lib/python3.13/site-packages'
        if not private_site.is_dir():
            raise RuntimeError('base interpreter did not create the Python 3.13 site directory')
        pth = private_site / PTH_NAME
        with pth.open('x') as stream:
            stream.write(str(source) + '\n' + str(shared) + '\n')
        command = [str(target / 'bin/python'), '-I', '-B', str(Path(__file__).resolve()),
                   '--inspect', '--env', str(target), '--shared-site', str(shared)]
        receipt['inspection_command'] = command
        completed = subprocess.run(command, check=False, timeout=60, capture_output=True, text=True)
        receipt['inspection_returncode'] = completed.returncode
        receipt['inspection'] = json.loads(completed.stdout)
        if completed.returncode:
            # Keep diagnostics on the terminal; do not persist arbitrary imported
            # package output or metadata that might include email fields.
            sys.stderr.write(completed.stderr)
            raise RuntimeError('isolated private-environment inspection failed')
        receipt['passed'] = receipt['inspection'].get('passed') is True
        if not receipt['passed']:
            raise RuntimeError('isolated inspection did not report success')
    except BaseException as error:
        receipt['error_type'] = type(error).__name__
        raise
    finally:
        write_receipt(receipt_path, receipt)
    print(str(receipt_path))


if __name__ == '__main__':
    main()
