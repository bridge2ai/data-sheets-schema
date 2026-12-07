"""Version 1 native execution: preparation and readback; launch is retired.

Preparation and readback never invoke a runtime, and launch() refuses every call
(#6615). Native attempts launch through the v2 front door, native_generation.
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
    """Only called by explicitly authorized launch; no secret output is stored."""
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


def _unchanged(value, raw, authorization):
    if registration.verified(raw) != value:
        raise ValueError('native execution selection changed')
    authority.require_committed(value['dependencies'])
    for name, path in authorization['inputs'].items():
        if _file(path, name + ' evidence') != authorization['raw'][name]:
            raise ValueError('external launch authority changed')
    if _platform() != value['runtime']['keep_awake']['host_platform']:
        raise ValueError('registered execution host differs from this process')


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
    """Check complete publication and immutable saved identities; never resume.

    RunSpec boundary: validated-caller

    RunSpec precondition: The final reader restores selection through registration.verified
    and checks its selected final evidence; this read does not authorize another launch.
    """
    value = registration.verified(registration_raw)
    evidence, attempt = Path(value['evidence_directory']), Path(value['attempt_directory'])
    final_raw = _file(evidence/'final.json', 'final result')
    marker = draft._json(_file(evidence/'published.json', 'publication marker'))
    expected = {'final_sha256': draft._sha(final_raw),
        'started_sha256': draft._sha(_file(attempt/'started.json', 'started identity')),
        'registration_sha256': draft._sha(registration_raw)}
    if draft._encoded(marker) != draft._encoded(expected):
        raise ValueError('final publication is incomplete or changed')
    result = draft._json(final_raw)
    if (type(result) is not dict or result.get('kind') != KIND or type(result.get('version')) is not int
            or result['version'] != VERSION or result.get('attempt_id') != value['attempt_id']
            or result.get('composition_sha256') != value['composition_sha256']
            or result.get('registration_sha256') != expected['registration_sha256']
            or result.get('started_sha256') != expected['started_sha256']
            or _file(attempt/'registration.json', 'consumed registration') != registration_raw
            or any(result.get(k) != v for k, v in UNASSESSED.items())):
        raise ValueError('final identity or scope differs from this consumed native attempt')
    checks = result.get('gates')
    if (type(checks) is not dict or set(checks) != set(gates.GATES)
            or any(type(row) is not dict or type(row.get('checked')) is not bool or type(row.get('passed')) is not bool
                   for row in checks.values())):
        raise ValueError('final result lacks all strict runtime gates')
    completion = all(row['checked'] and row['passed'] for row in checks.values())
    if (type(result.get('runtime_gates_passed')) is not bool or result['runtime_gates_passed'] != completion
            or result.get('state') != ('completed_pending_independent_review' if completion else 'failed')
            or (completion and result.get('first_stop') is not None)):
        raise ValueError('final completion contradicts required gates or sticky failure')
    files, aliases, metadata = result.get('captured_files'), result.get('captured_aliases'), result.get('captured_metadata')
    if not all(type(v) is dict for v in (files, aliases, metadata)) or not set(files) <= set(metadata) or not set(aliases.values()) <= set(metadata):
        raise ValueError('final evidence lacks complete captured metadata')
    origin_raw = {}
    origin_paths = receipt_origin.required_paths(value, checks['receipts'], aliases)
    for path, pin in files.items():
        body = Path(path).read_bytes()
        if draft._sha(body) != pin['sha256']:
            raise ValueError('saved evidence differs from the captured basis')
        if path in origin_paths:
            origin_raw[path] = body
    for alias, target in aliases.items():
        if (str(Path(alias).resolve()) != target
                or result.get('captured_alias_metadata', {}).get(alias) != {'symlink': Path(alias).is_symlink()}):
            raise ValueError('saved evidence alias identity changed')
    for path, saved in metadata.items():
        if not saved_file_unchanged(path, saved, hashed=path in files):
            raise ValueError('saved evidence file metadata changed')
    receipt_origin.check_saved(value, checks['receipts'], raw=origin_raw,
        aliases=aliases, metadata=metadata)
    lifecycle = result.get('lifecycle_artifacts')
    if (type(lifecycle) is not dict or not set(lifecycle) <= {'runtime-observation.json', 'keep-awake.json'}
            or completion and set(lifecycle) != {'runtime-observation.json', 'keep-awake.json'}):
        raise ValueError('final result lacks its runtime and cleanup identities')
    lifecycle_raw = {}
    for name, pin in lifecycle.items():
        body = _file(attempt/name, 'lifecycle artifact')
        if (type(pin) is not dict or set(pin) != {'path', 'sha256'} or pin['path'] != str(attempt/name)
                or draft._sha(body) != pin['sha256']):
            raise ValueError('runtime or cleanup evidence differs from the final identity')
        lifecycle_raw[name] = body
    runtime_gate = checks['runtime_authority']
    if 'runtime-observation.json' in lifecycle_raw:
        body = lifecycle_raw.get('runtime-observation.json')
        recomputed = gates.runtime_observation_result(body, result.get('runtime_observation'),
                                                     expected_runtime_observation(value))
        if draft._encoded(runtime_gate) != draft._encoded(recomputed):
            raise ValueError('runtime observation, captured authority gate and lifecycle record disagree')
    elif (runtime_gate['checked'] is not False or runtime_gate['passed'] is not False or 'basis' in runtime_gate
            or (attempt/'runtime-observation.json').exists() or (attempt/'runtime-observation.json').is_symlink()):
        raise ValueError('runtime observation fallback requires an unchecked failed gate and no artifact')
    cleanup_gate = checks['keep_awake']
    if 'keep-awake.json' in lifecycle_raw:
        recomputed = gates.cleanup_result(lifecycle_raw.get('keep-awake.json'),
            result.get('keep_awake'), value['runtime']['keep_awake'])
        if draft._encoded(cleanup_gate) != draft._encoded(recomputed):
            raise ValueError('cleanup evidence, observed release outcome and gate disagree')
    elif (cleanup_gate['checked'] is not False or cleanup_gate['passed'] is not False or 'basis' in cleanup_gate
            or (attempt/'keep-awake.json').exists() or (attempt/'keep-awake.json').is_symlink()):
        raise ValueError('cleanup fallback requires an unchecked failed gate and no artifact')
    additional = result.get('additional_report')
    if additional is None:
        if completion:
            raise ValueError('completed native attempt lacks its generated replay report')
    else:
        path = evidence/'attribution-replay.json'
        if (type(additional) is not dict or set(additional) != {'path', 'sha256'} or additional['path'] != str(path)
                or draft._sha(_file(path, 'generated replay report')) != additional['sha256']):
            raise ValueError('generated replay report differs from its final identity')
    return result


def main(argv=None):
    """RunSpec boundary: validated-caller

    RunSpec precondition: The CLI restores its selection through registration.verified and
    retains the separate authority/freshness/publication rules; no caller-supplied mutable
    RunSpec is accepted.
    """
    import argparse
    import json
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    prepare = commands.add_parser('prepare', help='offline explicit registration; no runtime or auth calls')
    for name in ('composition', 'system', 'permission-probe', 'runtime', 'attempt-id', 'attempt-directory', 'evidence-directory', 'output'):
        prepare.add_argument('--' + name, required=True)
    prepare.add_argument('--receipt-origin-version', type=int, choices=(0, 1), default=0)
    execute = commands.add_parser('launch', help='retired (#6615): refuses every call; use native_generation launch')
    for name in ('registration', 'review', 'ci', 'launch-word'):
        execute.add_argument('--' + name, required=True)
    read = commands.add_parser('read-final', help='read-only saved publication check')
    read.add_argument('--registration', required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == 'prepare':
            result = registration.write_registration(args.output, composition_path=args.composition,
                system_path=args.system, permission_probe_path=args.permission_probe,
                runtime=draft._json(_file(args.runtime, 'runtime declaration')), attempt_id=args.attempt_id,
                attempt_directory=args.attempt_directory, evidence_directory=args.evidence_directory,
                receipt_origin_version=args.receipt_origin_version)
        elif args.command == 'launch':
            raise ValueError(RETIRED_LAUNCH)
        else:
            result = read_final(_file(args.registration, 'native registration'))
        print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))
        return 1 if result.get('runtime_gates_passed') is False else 0
    except (ValueError, OSError, KeyError, TypeError) as exc:
        print(f'native execution refused: {type(exc).__name__}: {exc}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
