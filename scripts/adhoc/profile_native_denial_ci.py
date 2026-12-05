"""Profile the existing Linux Bash-unclassifiable CI test for #6467 (2026-12-04).

Enable the pytest plugin on a pull request by including the literal marker
[profile-denial-6467:HEAD_SHA] (full commit SHA) before opening the PR or
pushing that head. Only the first run attempt on this opt-in head is measured.
Inputs are the target's test-only phase markers and Linux process metadata.
Outputs are aggregate JSON files under test-results and progress in the job log.
The ordinary pytest invocation, native observer and verifier are preserved.
"""
from contextlib import contextmanager
import json
import math
import os
from pathlib import Path
import resource
import sys
import tempfile
import threading
import time

import pytest

TARGET = 'tests/test_native_shared_denials.py::test_denial_live_and_saved[Bash-unclassifiable]'
STAGES = ('make_case', 'launch_case', 'read_final')
BOUNDARIES = ('registration.verified', 'admission_with_classifier', 'controller_prewarm', 'reservation')
VERIFIER = b'data_sheets_schema.native_prepared_verifier'
STATE = pytest.StashKey()
WORKER = pytest.StashKey()


def write_json(path, value):
    """One writer per file. Readers see complete snapshots."""
    scratch = path.with_suffix('.tmp')
    scratch.write_text(json.dumps(value, sort_keys=True) + '\n')
    os.replace(scratch, path)


def clocks():
    children = resource.getrusage(resource.RUSAGE_CHILDREN)
    return time.monotonic(), time.process_time(), children.ru_utime + children.ru_stime


def process_info(pid, proc):
    # utime/stime are fields 14/15 and starttime is field 22. Skip the entire
    # parenthesized comm, which can itself contain spaces and ')'. utime/stime
    # exclude child CPU, so nested verifier processes never count it twice.
    fields = (proc / str(pid) / 'stat').read_bytes().rsplit(b') ', 1)[1].split()
    return int(fields[1]), fields[19], int(fields[11]) + int(fields[12])


def boundary_counts(case_root):
    # The native writer is asynchronous and permits dropped traces. These counts
    # describe available timing records only. Never label them exact call counts.
    files = list(case_root.glob('host-pre-dispatch-*.jsonl'))
    if not files:
        return None
    counts = dict.fromkeys(BOUNDARIES, 0)
    try:
        for path in files:
            if path.is_symlink() or not path.is_file():
                return None
            with path.open('rb') as source:
                data = source.read(8 * 1024 * 1024 + 1)
            if len(data) > 8 * 1024 * 1024:
                return None
            for line in data.splitlines():
                row = json.loads(line)
                boundary = row.get('boundary')
                if boundary in counts and row.get('phase') == 'end':
                    counts[boundary] += 1
    except (OSError, ValueError, AttributeError, TypeError):
        return None
    return counts


def sample_descendants(pid, proc=Path('/proc')):
    """Return descendant identities and cumulative CPU ticks for matched verifiers."""
    pending, seen, verifiers = [(pid, process_info(pid, proc)[1])], set(), {}
    while pending:
        parent, expected_birth = pending.pop()
        try:
            if process_info(parent, proc)[1] != expected_birth:
                continue
            tasks = list((proc / str(parent) / 'task').iterdir())
        except (FileNotFoundError, ProcessLookupError, PermissionError):
            continue
        for task in tasks:
            try:
                children = (task / 'children').read_bytes().split()
            except (FileNotFoundError, ProcessLookupError, PermissionError):
                continue
            for child_raw in children:
                child = int(child_raw)
                try:
                    ppid, born, _ = process_info(child, proc)
                    if ppid != parent:
                        continue
                    identity = (child, born)
                    if identity in seen or child == pid:
                        continue
                    seen.add(identity)
                    with (proc / str(child) / 'cmdline').open('rb') as handle:
                        args = handle.read(4096).split(b'\0')
                    if args[1:5] == [b'-I', b'-B', b'-m', VERIFIER]:
                        observed_parent, observed_birth, cpu_ticks = process_info(child, proc)
                        if (observed_parent, observed_birth) == (parent, born):
                            verifiers[identity] = cpu_ticks
                    pending.append(identity)
                except (FileNotFoundError, ProcessLookupError, PermissionError):
                    continue
    return seen, verifiers


class Phases:
    """A single worker writes monotonic deltas at existing test-body boundaries."""
    def __init__(self, output, marker):
        self.output, self.marker = output, marker
        self.data = {'version': 1, 'case': 'Bash-unclassifiable', 'phases': {},
                     'pytest_call_outcome': 'pending',
                     'cpu_scope': 'worker self and CPU of children reaped by this worker; deltas by phase'}
        self.pid = os.getpid()
        self.birth = process_info(self.pid, Path('/proc'))[1].decode()

    @contextmanager
    def phase(self, name):
        if name not in STAGES or name in self.data['phases']:
            raise ValueError('unexpected or repeated measurement phase')
        row = self.data['phases'][name] = {'state': 'running'}
        write_json(self.output, self.data)
        write_json(self.marker, {'phase': name, 'pid': self.pid, 'birth': self.birth})
        before = clocks()
        try:
            yield
        except BaseException:
            row['state'] = 'raised'
            raise
        else:
            row['state'] = 'returned'
        finally:
            after = clocks()
            self.marker.unlink(missing_ok=True)
            for key, first, last in zip(('wall_seconds', 'self_cpu_seconds', 'reaped_child_cpu_seconds'), before, after):
                row[key] = round(last - first, 6)
            write_json(self.output, self.data)


def phase_for(request):
    if request.node.nodeid != TARGET or not hasattr(request.config, 'workerinput'):
        raise pytest.UsageError('denial profiling requires the exact target in an xdist worker')
    if sys.platform != 'linux' or sys.implementation.name != 'cpython' or sys.version_info[:2] != (3, 12):
        raise pytest.UsageError('denial profiling requires Linux CPython 3.12')
    private = Path(request.config.workerinput['denial_profile_directory'])
    profile = Phases(private / 'denial-phases.json', private / 'active.json')
    request.node.stash[WORKER] = profile
    return profile.phase


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    profile = item.stash.get(WORKER, None)
    if profile is not None and call.when == 'call':
        profile.data['pytest_call_outcome'] = outcome.get_result().outcome
        profile.data['native_end_markers_observed'] = boundary_counts(item.funcargs['tmp_path'] / 'unclassifiable')
        write_json(profile.output, profile.data)

def completed_phase_times(path):
    """Project only known numeric metrics into the public progress log."""
    try:
        with path.open('rb') as source:
            raw = source.read(8193)
        if len(raw) > 8192:
            return ''
        phases = json.loads(raw)['phases']
        result = []
        for name in STAGES:
            row = phases.get(name, {})
            values = [row.get(key) for key in ('wall_seconds', 'self_cpu_seconds', 'reaped_child_cpu_seconds')]
            if all(type(value) in (int, float) and math.isfinite(value) and value >= 0 for value in values):
                result.append(f'{name}={values[0]:.1f}/{values[1]:.1f}/{values[2]:.1f}s')
        return ', '.join(result)
    except (OSError, ValueError, AttributeError, TypeError, KeyError):
        return ''


class PhaseSamples:
    """Accumulate disjoint CPU deltas within one test phase."""
    def __init__(self):
        self.samples = 0
        self.children = set()
        self.verifiers = set()
        self.previous_ticks = {}
        self.cpu_ticks = 0
        self.matched_intervals = 0

    def record(self, children, verifiers):
        self.samples += 1
        self.children.update(children)
        self.verifiers.update(verifiers)
        previous = self.previous_ticks
        self.previous_ticks = {}
        for identity, ticks in verifiers.items():
            prior = previous.get(identity)
            if prior is not None and ticks >= prior:
                self.cpu_ticks += ticks - prior
                self.matched_intervals += 1
            # Discard first-sighting lifetime CPU, even if an earlier phase saw
            # the same child. A missing child also breaks its sampled interval.
            self.previous_ticks[identity] = ticks if prior is None else max(ticks, prior)

    def summary(self, tick_rate):
        return {
            'samples': self.samples, 'distinct_descendants_seen': len(self.children),
            'distinct_prepared_verifiers_seen': len(self.verifiers),
            'verifier_cpu_matched_intervals': self.matched_intervals,
            'verifier_cpu_seconds_lower_bound': (
                self.cpu_ticks / tick_rate if self.matched_intervals else None),
        }


class Monitor:
    """Sample from the xdist controller, outside the measured worker process tree."""
    def __init__(self, config):
        self.private = tempfile.TemporaryDirectory(prefix='pytest-denial-profile-')
        self.marker = Path(self.private.name) / 'active.json'
        self.output = Path(self.private.name) / 'denial-processes.json'
        self.results = config.rootpath / 'test-results'
        self.reporter = config.pluginmanager.getplugin('terminalreporter')
        self.stop = threading.Event()
        self.thread = None
        self.tick_rate = os.sysconf('SC_CLK_TCK')

    def run(self):
        counts = {stage: PhaseSamples() for stage in STAGES}
        last, updated, finished = 0.0, False, False
        try:
            while not self.stop.is_set():
                try:
                    marker = self.marker.read_bytes()
                    active = json.loads(marker)
                    pid = active['pid']
                    if active['phase'] in STAGES and process_info(pid, Path('/proc'))[1].decode() == active['birth']:
                        children, verifiers = sample_descendants(pid)
                        if self.marker.read_bytes() == marker:
                            counts[active['phase']].record(children, verifiers)
                            updated = True
                except (FileNotFoundError, ProcessLookupError, PermissionError):
                    pass
                now = time.monotonic()
                if updated and now - last >= 60:
                    summaries = self.save(counts, final=False)
                    if self.reporter is not None:
                        parts = []
                        for name, row in summaries.items():
                            cpu = row['verifier_cpu_seconds_lower_bound']
                            cpu_text = 'unmeasured' if cpu is None else f'{cpu:.3f}s'
                            parts.append(f"{name} samples={row['samples']}, "
                                         f"descendants={row['distinct_descendants_seen']}, "
                                         f"verifiers={row['distinct_prepared_verifiers_seen']}, "
                                         f"verifier intervals={row['verifier_cpu_matched_intervals']}, "
                                         f"verifier CPU lower bound={cpu_text}")
                        completed = completed_phase_times(self.output.with_name('denial-phases.json'))
                        self.reporter.write_line('Denial profile ' + ' | '.join(parts)
                            + '. Completed wall/self/reaped-child CPU: ' + (completed or 'pending'))
                    last, updated = now, False
                self.stop.wait(1)
            finished = True
        finally:
            self.save(counts, final=finished)

    def save(self, counts, final):
        # Short-lived or reparented children may be missed between observations.
        phases = {stage: counters.summary(self.tick_rate) for stage, counters in counts.items()}
        data = {'version': 2, 'case': 'Bash-unclassifiable', 'sampling_finished': final,
                'interval_seconds': 1, 'counts_are_lower_bounds': True,
                'cpu_clock_ticks_per_second': self.tick_rate,
                'verifier_cpu_scope': 'own user+system ticks between matched within-phase samples, '
                                      'null when no interval was observed',
                'phases': phases}
        write_json(self.output, data)
        return phases

    def publish(self):
        # Keep all live measurements outside the observed checkout until the
        # suite has finished. Only these two aggregate documents are uploaded.
        for name in ('denial-phases.json', 'denial-processes.json'):
            source = Path(self.private.name) / name
            if source.is_file():
                self.results.mkdir(exist_ok=True)
                write_json(self.results / name, json.loads(source.read_bytes()))


@pytest.hookimpl(optionalhook=True)
def pytest_configure_node(node):
    config = node.config
    if STATE not in config.stash:
        config.stash[STATE] = Monitor(config)
    node.workerinput['denial_profile_directory'] = config.stash[STATE].private.name


@pytest.hookimpl(optionalhook=True)
def pytest_xdist_node_collection_finished(node, ids):
    monitor = node.config.stash[STATE]
    if TARGET in ids and monitor.thread is None:
        monitor.thread = threading.Thread(target=monitor.run, name='denial-metrics', daemon=True)
        monitor.thread.start()


def pytest_sessionfinish(session):
    monitor = session.config.stash.get(STATE, None)
    if monitor is not None:
        monitor.stop.set()
        if monitor.thread is not None:
            monitor.thread.join()
        try:
            monitor.publish()
        finally:
            monitor.private.cleanup()
