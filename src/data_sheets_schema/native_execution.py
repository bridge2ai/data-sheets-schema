"""Version 1 native execution, retired: launch, preparation and readback refuse.

launch() (#6615), the prepare command and read_final() (#6618) refuse every
call. Native attempts launch through the v2 front door, native_generation.
This module still supplies helpers that the v2 orchestration imports from it.
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
import os
from pathlib import Path
import signal
import subprocess
import sys
import threading

from data_sheets_schema import native_attribution_controller as composition
from data_sheets_schema import native_attribution_registration as draft
from data_sheets_schema import native_attribution_results as replay
from data_sheets_schema import native_attempt_supervisor as supervisor
from data_sheets_schema import native_execution_authority as authority
from data_sheets_schema import native_execution_registration as registration
from data_sheets_schema import native_execution_gates as gates
from data_sheets_schema import native_receipt_origin as receipt_origin
from data_sheets_schema import native_supervisor_gates as shared
from data_sheets_schema.native_attempt_supervisor import _file, durable_new, _sync_directory
from data_sheets_schema.native_path_identity import saved_file_unchanged

KIND = 'd4d_native_attribution_attempt'
VERSION = 1
REQUIRED_CHECKS = tuple(f'Python 3.12 / shard {n}' for n in range(1, 7)) + (
    'Python 3.12 / offline audit and finalization', 'Python 3.12 / offline evaluation', 'test', 'large-files')
UNASSESSED = {'scientific_acceptance': 'not_assessed', 'provider_billing': 'not_verified',
              'evidence_authentication': 'not_cryptographically_authenticated'}


def _platform():
    return sys.platform


def _now():
    return datetime.now(timezone.utc).isoformat()


def authorizations(raw, value, *, review_path, ci_path, launch_word_path):
    """Check exact saved external declarations; this performs no web discovery.

    The artifacts are caller-supplied review/CI/owner evidence, not signatures.
    A matching hash does not authenticate their author or GitHub's service.

    RunSpec boundary: validated-caller

    RunSpec precondition: The caller has verified raw and its matching value with
    registration.verified; selected composition is reconstructed as part of the exact
    authority checks.
    """
    inputs = {name: str(Path(path).absolute()) for name, path in {
        'review': review_path, 'ci': ci_path, 'launch_word': launch_word_path}.items()}
    captured = {name: _file(path, name + ' evidence') for name, path in inputs.items()}
    records = {name: draft._json(body) for name, body in captured.items()}
    binding = {'registration_sha256': draft._sha(raw), 'attempt_id': value['attempt_id'],
               'source_commit': value['dependencies']['base']['source_commit'],
               'dependencies_sha256': draft._sha(draft._encoded(value['dependencies']))}
    for name, item in records.items():
        if not isinstance(item, dict) or any(item.get(key) != val for key, val in binding.items()):
            raise ValueError(f'{name} is not bound to this exact registration, attempt and source closure')
        if type(item.get('version')) is not int or item['version'] != 1:
            raise ValueError(f'{name} has no supported exact version')
    review = records['review']
    registration._closed(review, set(binding) | {'kind', 'version', 'reviewer', 'author',
        'independent', 'decision', 'reviewed_at', 'evidence'}, 'independent review')
    if (review['kind'] != 'd4d_native_execution_review' or review['independent'] is not True
            or review['decision'] != 'approved' or review['reviewer'] == review['author']):
        raise ValueError('explicit independent approval is required')
    for key in ('reviewer', 'author', 'reviewed_at', 'evidence'):
        registration._text(review[key], 'review ' + key)
    ci = records['ci']
    registration._closed(ci, set(binding) | {'kind', 'version', 'checks'}, 'CI evidence')
    if ci['kind'] != 'd4d_native_execution_ci' or type(ci['checks']) is not dict or set(ci['checks']) != set(REQUIRED_CHECKS):
        raise ValueError('exact full required CI evidence is missing')
    for name, row in ci['checks'].items():
        registration._closed(row, {'head_sha', 'status', 'conclusion', 'details_url'}, 'CI check')
        if (row['head_sha'] != binding['source_commit'] or row['status'] != 'completed'
                or row['conclusion'] != 'success'):
            raise ValueError(f'required CI check is not successful at the exact source: {name}')
        if not isinstance(row['details_url'], str) or not row['details_url'].startswith('https://github.com/bridge2ai/data-sheets-schema/actions/'):
            raise ValueError('CI evidence requires its explicit repository check URL')
    launch = records['launch_word']
    registration._closed(launch, set(binding) | {'kind', 'version', 'owner', 'authorized_at',
        'word', 'review_sha256', 'ci_sha256', 'permission_probe_sha256'}, 'owner launch evidence')
    if (launch['kind'] != 'd4d_native_execution_launch_authorization'
            or launch['word'] != 'AUTHORIZE_ONE_NATIVE_ATTEMPT'
            or launch['review_sha256'] != draft._sha(captured['review'])
            or launch['ci_sha256'] != draft._sha(captured['ci'])
            or launch['permission_probe_sha256'] != value['permission_probe_sha256']):
        raise ValueError('owner launch evidence does not authorize this exact one-use attempt')
    registration._text(launch['owner'], 'authorizing owner')
    registration._text(launch['authorized_at'], 'owner authorization time')
    selected = composition.verified_composition(value['composition_raw_json'].encode())
    registration._paths(value, selected, fresh=False, extra_protected=list(inputs.values()))
    return {'inputs': inputs, 'raw': captured, 'records': records, 'binding': binding,
            'identity': {name: {'path': inputs[name], 'sha256': draft._sha(body)} for name, body in captured.items()}}


def _probe_runtime(value):
    """Bound into the v2 execution effects by native_shared_execution_orchestration; no secret output is stored."""
    runtime, env = value['runtime'], value['environment']
    executable = runtime['executable']['path']
    # The subprocess API is a private test seam; there is no public mock route.
    version = subprocess.run([executable, '--version'], cwd=value['working_directory'],
        env=env, capture_output=True, timeout=60, check=True)
    if len(version.stdout) > 65536 or version.stdout.decode('utf-8').strip() != runtime['executable']['version']:
        raise ValueError('observed native binary version differs from its registered identity')
    auth = subprocess.run([executable, 'auth', 'status', '--json'], cwd=value['working_directory'],
        env=env, capture_output=True, timeout=60, check=True)
    if len(auth.stdout) > 1024 * 1024:
        raise ValueError('auth response exceeds the bounded observation contract')
    data = draft._json(auth.stdout)
    if not isinstance(data, dict):
        raise ValueError('auth response is not an explicit mapping')
    keys = ('loggedIn', 'authMethod', 'apiProvider', 'subscriptionType')
    observed = {key: data.get(key) for key in keys}
    expected = {key: runtime['auth'][key] for key in keys}
    if draft._encoded(observed) != draft._encoded(expected):
        raise ValueError('fresh native auth identity differs from the supplied declaration')
    return {'checked': True, 'passed': True, 'observed_at': _now(),
            'binary': registration.executable_identity(executable),
            'version': version.stdout.decode('utf-8').strip(), 'auth': observed,
            'environment_sha256': draft._sha(draft._encoded(env)),
            'scope': 'Fresh version and filtered auth observation; no credential bytes or provider request.'}


def expected_runtime_observation(value):
    """Derive selected identity without observing native auth or invoking a runtime."""
    runtime = value['runtime']
    declared = runtime['executable']
    binary = registration.executable_identity(declared['path'])
    if (binary['path'] != declared['path'] or binary['sha256'] != declared['sha256']
            or type(binary['bytes']) is not int or not 0 <= binary['bytes'] <= 1024**3):
        raise ValueError('runtime executable identity changed from its selected declaration')
    return {'binary': binary, 'version': declared['version'],
        'auth': {key: runtime['auth'][key] for key in ('loggedIn', 'authMethod', 'apiProvider', 'subscriptionType')},
        'environment_sha256': draft._sha(draft._encoded(value['environment']))}


@contextmanager
def _signals(observed):
    if threading.current_thread() is not threading.main_thread():
        raise ValueError('native launch requires the main thread for bounded signal cleanup')
    previous = {sig: signal.getsignal(sig) for sig in (signal.SIGINT, signal.SIGTERM)}
    interruptible = True
    def record_only():
        nonlocal interruptible
        interruptible = False
    def interrupt(signum, _frame):
        observed.append(signum)
        if interruptible and len(observed) == 1:
            raise KeyboardInterrupt(f'native attempt received signal {signum}')
        # Additional signals are recorded while the first interruption cleans up.
    try:
        for sig in previous:
            signal.signal(sig, interrupt)
        yield record_only
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler)


def _mkdir_durable(path):
    """Create missing output ancestors, persisting every new directory entry."""
    missing = []
    parent = Path(path)
    while not parent.exists():
        missing.append(parent)
        parent = parent.parent
    if not parent.is_dir() or parent.is_symlink():
        raise ValueError('output ancestor is not a regular directory')
    for directory in reversed(missing):
        directory.mkdir(mode=0o700)
        _sync_directory(directory.parent)


RETIRED_PREPARE = ('version 1 native preparation is retired (owner decision 2026-12-07, #6618); '
                   'a version 2 registration is produced by native_shared_registration_orchestration.registration '
                   'and written by scripts/native_canary_saved_step.py --step registration '
                   '(docs/native-execution-v1.md gives the order of the steps before it)')
RETIRED_READ_FINAL = ('version 1 native readback is retired (owner decision 2026-12-07, #6618); '
                      'read version 2 attempts with native_generation read-final')
RETIRED_LAUNCH = ('version 1 native launch is retired (owner decision 2026-12-07, #6615); '
                  'launch native attempts through the v2 front door, native_generation launch')


def launch(registration_raw, *, review_path, ci_path, launch_word_path):
    """Retired: refuse every version 1 native launch before reading any input.

    Version 1 CI evidence names only pull-request checks, and pull-request runs
    no longer run the native cases (#6614), so a v1 attempt could not show that
    they passed. The owner retired this route on 2026-12-07 (#6615). The
    arguments are kept so existing callers fail here, not on a signature error.

    RunSpec boundary: validated-caller

    RunSpec precondition: None; the call refuses before it reads, verifies or reserves anything.
    """
    raise ValueError(RETIRED_LAUNCH)


def read_final(registration_raw):
    """Retired: refuse every version 1 readback before reading any input.

    No saved version 1 result outside software tests was found in the searched
    roots (listed in PR 6644), so no saved attempt needs this reader (#6618). The argument is kept so existing callers
    fail here, not on a signature error. Version 2 attempts are read with
    native_generation read-final.

    RunSpec boundary: validated-caller

    RunSpec precondition: None; the call refuses before it reads or verifies anything.
    """
    raise ValueError(RETIRED_READ_FINAL)


def main(argv=None):
    """Every command is retired and refuses (#6615, #6618); nothing is read or written.

    RunSpec boundary: validated-caller

    RunSpec precondition: None; every command refuses before it reads, verifies or writes anything.
    """
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    # The retired commands declare no options and ignore any they are given, so
    # every invocation that names a retired command prints the retirement message
    # (#6648, #6656); -h still prints help, which says the command is retired.
    for name, text in (
            ('prepare', 'retired (#6618): refuses every call; version 2: '
                        'scripts/native_canary_saved_step.py --step registration'),
            ('launch', 'retired (#6615): refuses every call; use native_generation launch'),
            ('read-final', 'retired (#6618): refuses every call; use native_generation read-final')):
        commands.add_parser(name, help=text, description=text)
    args, _ignored = parser.parse_known_args(argv)
    refusal = {'prepare': RETIRED_PREPARE, 'launch': RETIRED_LAUNCH, 'read-final': RETIRED_READ_FINAL}[args.command]
    print(f'native execution refused: ValueError: {refusal}', file=sys.stderr)
    return 2


if __name__ == '__main__':
    raise SystemExit(main())
