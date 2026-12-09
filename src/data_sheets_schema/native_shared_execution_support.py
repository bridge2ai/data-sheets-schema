"""Execution helpers that the native shared (v2) orchestration uses.

Moved unchanged from the retired version 1 module native_execution (#6618), so
that v2 no longer imports from a retired module. None of these helpers selects,
admits or launches an attempt; _probe_runtime runs only from an authorized launch.
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
import signal
import subprocess
import sys
import threading

from data_sheets_schema import native_attribution_registration as draft
from data_sheets_schema import native_execution_registration as registration
from data_sheets_schema.native_attempt_supervisor import _sync_directory

UNASSESSED = {'scientific_acceptance': 'not_assessed', 'provider_billing': 'not_verified',
              'evidence_authentication': 'not_cryptographically_authenticated'}


def _platform():
    return sys.platform


def _now():
    return datetime.now(timezone.utc).isoformat()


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
