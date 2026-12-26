"""Offline controls for the optional Bash denial measurement (issue 6467)."""
import json
from types import SimpleNamespace

import pytest

from scripts.adhoc import profile_native_denial_ci as profile


def proc_entry(root, pid, parent, children, args, *, user_ticks=0, system_ticks=0):
    entry = root / str(pid)
    thread = entry / 'task' / str(pid)
    thread.mkdir(parents=True)
    fields = ['S', str(parent), *(['0'] * 17), str(pid * 100)]
    fields[11:13] = [str(user_ticks), str(system_ticks)]
    fields[13:15] = ['7000', '8000']  # cutime/cstime must be excluded.
    (entry / 'stat').write_text(f'{pid} (name with ) spaces) ' + ' '.join(fields))
    (thread / 'children').write_text(' '.join(str(value) for value in children))
    (entry / 'cmdline').write_bytes(b'\0'.join(args) + b'\0')


def test_sample_counts_linked_descendants_and_exact_verifier_only(tmp_path):
    verifier = [b'python', b'-I', b'-B', b'-m', profile.VERIFIER]
    proc_entry(tmp_path, 1, 0, [2, 3, 4, 6], [b'pytest'])
    proc_entry(tmp_path, 2, 1, [5], verifier, user_ticks=14, system_ticks=6)
    proc_entry(tmp_path, 3, 1, [], [b'python', b'-m', b'other', *verifier])
    proc_entry(tmp_path, 4, 9, [], verifier)  # PID now belongs to another parent.
    proc_entry(tmp_path, 5, 2, [], [b'python', b'example'])
    # Child 6 has already exited.
    descendants, verifiers = profile.sample_descendants(1, tmp_path)
    assert {pid for pid, _ in descendants} == {2, 3, 5}
    assert verifiers == {(2, b'200'): 20}


@pytest.mark.parametrize('raises', [False, True])
def test_phase_writes_deltas_and_clears_private_marker(tmp_path, monkeypatch, raises):
    monkeypatch.setattr(profile, 'process_info', lambda *args: (1, b'99'))
    clocks = iter([(10, 5, 2), (16, 7, 5)])
    monkeypatch.setattr(profile, 'clocks', lambda: next(clocks))
    output, marker = tmp_path / 'out.json', tmp_path / 'active.json'
    phases = profile.Phases(output, marker)

    def run():
        with phases.phase('make_case'):
            assert json.loads(output.read_text())['phases']['make_case']['state'] == 'running'
            assert json.loads(marker.read_text())['phase'] == 'make_case'
            if raises:
                raise RuntimeError('test failure must propagate')

    if raises:
        with pytest.raises(RuntimeError, match='test failure must propagate'):
            run()
    else:
        run()
    assert not marker.exists()
    actual = json.loads(output.read_text())
    assert actual['phases']['make_case'] == {
        'state': 'raised' if raises else 'returned', 'wall_seconds': 6,
        'self_cpu_seconds': 2, 'reaped_child_cpu_seconds': 3}
    assert str(tmp_path) not in output.read_text() and 'pid' not in output.read_text()


def test_native_markers_count_only_known_completed_boundaries(tmp_path):
    assert profile.boundary_counts(tmp_path) is None
    trace = tmp_path / 'host-pre-dispatch-example.jsonl'
    trace.write_text('\n'.join(json.dumps(row) for row in (
        {'boundary': 'reservation', 'phase': 'start'},
        {'boundary': 'reservation', 'phase': 'end'},
        {'boundary': 'registration.verified', 'phase': 'end'},
        {'boundary': '/private/non-output', 'phase': 'end'})))
    assert profile.boundary_counts(tmp_path) == {
        'registration.verified': 1, 'admission_with_classifier': 0,
        'controller_prewarm': 0, 'reservation': 1}
    trace.write_text('{')
    assert profile.boundary_counts(tmp_path) is None


def test_process_report_exposes_only_counts(tmp_path):
    config = SimpleNamespace(rootpath=tmp_path, pluginmanager=SimpleNamespace(getplugin=lambda _: None))
    monitor = profile.Monitor(config)
    try:
        counts = {stage: profile.PhaseSamples() for stage in profile.STAGES}
        for counters in counts.values():
            counters.record({(3, b'private')}, {})
        monitor.save(counts, final=True)
        raw = monitor.output.read_text()
        assert 'private' not in raw
        data = json.loads(raw)
        assert not monitor.results.exists()
        monitor.marker.write_text('never publish this')
        monitor.publish()
        assert {path.name for path in monitor.results.iterdir()} == {'denial-processes.json'}
        assert (monitor.results / 'denial-processes.json').read_text() == raw
        assert data['sampling_finished'] is True
        assert data['counts_are_lower_bounds'] is True
        assert data['phases']['launch_case'] == {
            'samples': 1, 'distinct_descendants_seen': 1, 'distinct_prepared_verifiers_seen': 0,
            'verifier_cpu_matched_intervals': 0, 'verifier_cpu_seconds_lower_bound': None}
    finally:
        monitor.private.cleanup()


def test_controller_checkpoints_active_phase_without_printing_private_values(tmp_path, monkeypatch):
    messages = []
    reporter = SimpleNamespace(write_line=messages.append)
    config = SimpleNamespace(rootpath=tmp_path, pluginmanager=SimpleNamespace(getplugin=lambda _: reporter))
    monitor = profile.Monitor(config)
    monitor.output.with_name('denial-phases.json').write_text(json.dumps({'private': 'never print this',
        'phases': {'make_case': {'wall_seconds': 4, 'self_cpu_seconds': 2, 'reaped_child_cpu_seconds': 1},
                   'launch_case': {'wall_seconds': 'never print this'}}}))
    monitor.marker.write_text(json.dumps({'phase': 'launch_case', 'pid': 88, 'birth': 'abc'}))
    monkeypatch.setattr(profile, 'process_info', lambda *args: (1, b'abc'))

    ticks = iter([25, 45])
    monkeypatch.setattr(monitor.stop, 'wait', lambda _: False)
    monkeypatch.setattr(profile, 'time', SimpleNamespace(monotonic=iter([100, 161]).__next__))
    monitor.tick_rate = 100

    def sample(pid):
        assert pid == 88
        tick = next(ticks)
        if tick == 45:
            monitor.stop.set()
        return {(33, b'hidden')}, {(33, b'hidden'): tick}

    monkeypatch.setattr(profile, 'sample_descendants', sample)
    try:
        monitor.run()
        data = json.loads(monitor.output.read_text())
        assert data['sampling_finished'] is True
        assert data['phases']['launch_case'] == {
            'samples': 2, 'distinct_descendants_seen': 1, 'distinct_prepared_verifiers_seen': 1,
            'verifier_cpu_matched_intervals': 1, 'verifier_cpu_seconds_lower_bound': 0.2}
        assert len(messages) == 2 and 'make_case=4.0/2.0/1.0s' in messages[1]
        assert 'verifiers=1, verifier intervals=1, verifier CPU lower bound=0.200s' in messages[1]
        assert all('never print' not in message and 'hidden' not in message for message in messages)
    finally:
        monitor.private.cleanup()


def test_repeated_observations_pid_reuse_and_sampling_gap():
    counters = profile.PhaseSamples()
    first, reused = (7, b'11'), (7, b'60')
    for sample in ({first: 10}, {first: 30}, {first: 30}, {first: 50},
                   {reused: 115}, {reused: 120}, {}, {reused: 175}, {reused: 179}):
        counters.record(set(sample), sample)
    result = counters.summary(100)
    assert result['distinct_prepared_verifiers_seen'] == 2
    assert result['verifier_cpu_matched_intervals'] == 5
    assert result['verifier_cpu_seconds_lower_bound'] == pytest.approx((20 + 0 + 20 + 5 + 4) / 100)


def test_cross_phase_child_counts_only_observed_in_phase_deltas():
    fixture, launch = profile.PhaseSamples(), profile.PhaseSamples()
    child, other = (7, b'23'), (8, b'1')
    fixture.record({child}, {child: 10})
    fixture.record({child}, {child: 30})
    launch.record({child, other}, {child: 190, other: 87})
    assert launch.summary(100)['verifier_cpu_seconds_lower_bound'] is None
    launch.record({child, other}, {child: 193, other: 89})
    assert fixture.summary(100)['verifier_cpu_seconds_lower_bound'] == 0.2
    assert launch.summary(100)['verifier_cpu_seconds_lower_bound'] == 0.05


def test_zero_cpu_delta_requires_a_matched_interval():
    counters = profile.PhaseSamples()
    child = (3, b'12')
    counters.record({child}, {child: 45})
    assert counters.summary(100)['verifier_cpu_seconds_lower_bound'] is None
    counters.record({child}, {child: 45})
    assert counters.summary(100)['verifier_cpu_seconds_lower_bound'] == 0
