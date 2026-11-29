"""Unsuccessful small-input diagnostic for issue 6453, 2026-11-29.

Inputs: pytest tmp_path and this checkout; uses only invented offline authority.
Output: pytest results, optionally captured by measure_admission_test_6453_20261129.py.
The shared test still exceeded 180 seconds in source/semantic reconstruction.
Retained as executed diagnostic provenance; not collected by the CI tests/ lane.
The final focused regression uses tests/utils/native_admission_engine_fixture.py.
"""
import os

import pytest

from tests.test_native_execution_registration_v2 import isolated_modules  # noqa: F401

pytestmark = pytest.mark.usefixtures('isolated_modules')


def test_stalled_launch_verification_refuses_dispatch_releases_and_publishes(tmp_path, monkeypatch):
    from tests.test_native_execution import make_native_case, fake_observation
    from data_sheets_schema import native_execution as execute
    from data_sheets_schema import native_execution_authority as authority
    from data_sheets_schema.native_elapsed import elapsed_ns
    monkeypatch.chdir(authority.ROOT)
    case = make_native_case(tmp_path / 'stalled-admission', mode='no_correction', awake=True)
    monkeypatch.setattr(execute, '_platform', lambda: 'darwin')
    monkeypatch.setattr(execute, '_probe_runtime', fake_observation)
    fifo = tmp_path / 'verification-no-writer'
    os.mkfifo(fifo)
    unchanged = execute._unchanged
    calls, entered, active, released = [], [], set(), []
    advanced = [0]
    def verify(value, raw, authorization):
        calls.append(True)
        if len(calls) == 3:  # The real verify_launch callback, with IOKit held.
            assert len(active) == 3
            entered.append(True)
            advanced[0] = 1501 * 10**9  # Expire only after verification is entered.
            descriptor = os.open(fifo, os.O_RDONLY)
            os.close(descriptor)
            pytest.fail('stalled verification returned')
        return unchanged(value, raw, authorization)
    monkeypatch.setattr(execute, '_unchanged', verify)
    class FakeIOKit:
        def create(self, kind):
            identity = len(active) + 1
            active.add(identity)
            return identity
        def release(self, identity):
            active.remove(identity)
            released.append(identity)
            return 0
    with authority.loaded_dependencies(case['value']['dependencies']) as modules:
        monkeypatch.setattr(modules['run_direct_canary_awake'], '_IOKit', FakeIOKit)
        # Keep the real 1500-second bound and signal handler. The clock jump
        # avoids aging the expensive fixture/setup under a short test timeout.
        monkeypatch.setattr(modules['run_native_canary'], 'elapsed_ns', lambda: elapsed_ns() + advanced[0])
        result = execute.launch(case['raw'], **case['kwargs'])
    assert entered == [True]
    assert not active and len(released) == 3
    assert result['state'] == 'failed' and result['child_exit_code'] is None
    assert result['first_stop'] == 'native admission deadline elapsed; child was not dispatched'
    assert result['keep_awake']['releases']
    assert (case['root'] / 'native-attempt/transcript.jsonl').read_bytes() == b''
    assert execute.read_final(case['raw']) == result


@pytest.fixture
def small_admission_inputs(tmp_path, monkeypatch):
    from data_sheets_schema import native_execution_authority_v2 as authority
    from tests.utils.native_small_environment import configure_small_environment, configure_small_schemas
    environment = configure_small_environment(monkeypatch, tmp_path)
    environment['schema'] = configure_small_schemas(monkeypatch, tmp_path)
    # Share only pure derivations across setup, launch and saved readback.
    # The existing context is reentrant and retains every live authority check.
    with authority.launch_derivations():
        yield environment


def test_shared_engine_stalled_admission_publishes_and_stops_timing(
        tmp_path, monkeypatch, small_admission_inputs):
    import json
    import sys
    from tests.test_native_shared_execution import make_case
    from data_sheets_schema import native_shared_execution_orchestration as execute
    from data_sheets_schema import native_execution_orchestration as engine
    from data_sheets_schema import native_execution_authority_v2 as authority
    from data_sheets_schema import native_pre_dispatch_timing as timing
    monkeypatch.chdir(authority.ROOT)
    # This checks admission failure and timing, not the host's installed package
    # census. Keep real census algorithms over a tiny synthetic installation.
    # Prepared verification still runs in fresh interpreters; a test bootstrap
    # gives each child these same explicit synthetic inputs.
    environment = small_admission_inputs
    case = make_case(tmp_path / 'shared-stalled-admission')
    for kind in ('full', 'core'):
        assert case['selection'].document()['inputs'][kind + '_schema']['root'] == str(environment['schema'])
    census = json.loads((case['runtime_path'].parent / 'environment-manifest.json').read_bytes())
    assert [row['name'] for row in census['distributions']] == ['admission-fixture']
    fifo = tmp_path / 'verification-no-writer'
    os.mkfifo(fifo)
    original = engine._execute_child
    entered, verified = [], []
    traces = []
    handoff = timing._handoff
    def remember(trace):
        traces.append(trace)
        handoff(trace)
    monkeypatch.setattr(timing, '_handoff', remember)
    def stalled(controls, *args, **kwargs):
        # The engine receives a restricted capability projection. Inject the
        # test clock into its active source-loaded module, retaining every
        # projected function and the real timer class/handler/check methods.
        controls.require_complete()
        runner = sys.modules['run_native_canary']
        real_timer = runner.AdmissionTimer
        real_popen = runner.subprocess.Popen
        advance = [0]
        original_verify = kwargs['verify_launch']
        def timer(start_ns, *, seconds, clock):
            return real_timer(start_ns, seconds=seconds, clock=lambda: clock() + advance[0])
        def popen(argv, *positional, **named):
            if list(argv) == list(args[0]):
                pytest.fail('admission dispatched')
            # Real verification may inspect local Git state through subprocess.
            return real_popen(argv, *positional, **named)
        def verify():
            entered.append(True)
            assert timing._active.get().sealed
            # Complete the actual late verification before injecting a stall;
            # the seal assertion must already hold at this boundary.
            original_verify()
            verified.append(True)
            advance[0] = 1501 * 10**9
            fd = os.open(fifo, os.O_RDONLY)
            os.close(fd)
            pytest.fail('stalled shared verification returned')
        with monkeypatch.context() as patch:
            patch.setattr(runner, 'AdmissionTimer', timer)
            patch.setattr(runner.subprocess, 'Popen', popen)
            kwargs['verify_launch'] = verify
            return original(controls, *args, **kwargs)
    monkeypatch.setattr(engine, '_execute_child', stalled)
    result = execute.synthetic_launch(case['raw'], **case['kwargs'])
    assert entered == [True]
    assert verified == [True]
    assert result['state'] == 'failed' and result['child_exit_code'] is None
    assert result['first_stop'] == 'native admission deadline elapsed; child was not dispatched'
    assert (case['root'] / 'native-attempt/transcript.jsonl').read_bytes() == b''
    assert execute.read_final(case['raw']) == result
    assert environment['source_loaded_modules']
    assert tuple(sys.path) == environment['sys_path_before']
    assert len(traces) == 1
    assert traces[0]._persisted.wait(5)  # Only after outcome and readback.
    path = case['root'] / ('host-pre-dispatch-' + execute.c.sha(case['raw']) + '.jsonl')
    rows = [json.loads(line) for line in path.read_bytes().splitlines()]
    reserved = next(i for i, row in enumerate(rows) if row['boundary'] == 'attempt_reserved')
    assert [(row['boundary'], row.get('phase')) for row in rows[reserved + 1:]] == [
        ('reservation', 'end')]


def test_small_admission_environment_keeps_real_payload_verification(tmp_path, monkeypatch):
    import sys
    from data_sheets_schema import native_environment_manifest as manifest
    from tests.utils.native_small_environment import configure_small_environment
    environment = configure_small_environment(monkeypatch, tmp_path)
    pin = manifest.write(tmp_path / 'environment.json')
    value = manifest.verify(pin)
    assert [row['name'] for row in value['distributions']] == ['admission-fixture']
    assert tuple(sys.path) == environment['sys_path_before']
    payload = environment['installation'] / 'admission_fixture.py'
    payload.write_bytes(b'CHANGED = True\n')
    with pytest.raises(ValueError):
        manifest.verify(pin)
