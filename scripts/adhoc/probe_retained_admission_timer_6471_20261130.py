#!/usr/bin/env python3
"""Issue 6471, 2026-11-30: diagnose a timer patch across nested source loaders.

Inputs: this checkout and its installed test environment; no registration/model.
Outputs: JSON diagnostics on stdout and in pytest record_property/JUnit.
Real source loaders, transport and timer remain active. Only this diagnostic's
transport admission bound is shortened to one second; production stays 1500s.
This models the historical missed-injection mechanism, not its full-test time.
Run with validate_ci_roster_repairs_6461_20261129.py --timeout 30 for the
approved parent process-group bound; this probe installs no alarm wrapper.
"""
import errno
import json
import os
import signal
import sys
import threading

import pytest

from tests.test_native_execution_registration_v2 import isolated_modules  # noqa: F401


MODES = ('sys_modules', 'retained_module')


class _Proxy:
    """Invented empty transport state; no server, account or worker."""
    def __init__(self):
        self.failed = threading.Event()
        self.closed = False

    def close_admission(self):
        self.closed = True


class _NoChild:
    def __init__(self):
        self.calls = []

    def Popen(self, *args, **kwargs):
        self.calls.append(True)
        pytest.fail('diagnostic must never dispatch a child')


@pytest.mark.parametrize('mode', MODES)
def test_retained_admission_timer(mode, isolated_modules, tmp_path, monkeypatch,
                                  record_property):
    from data_sheets_schema import native_execution_authority_v2 as authority
    from data_sheets_schema import native_execution_capabilities as capabilities
    from data_sheets_schema import native_execution_orchestration as engine

    dependencies = authority.dependency_identity()
    attempt = tmp_path / 'attempt'
    attempt.mkdir()
    instruction = tmp_path / 'instruction.txt'
    instruction.write_text('Invented diagnostic; no child may run.\n')
    fifo = tmp_path / 'no-writer'
    os.mkfifo(fifo)
    diagnostics = {'mode': mode, 'diagnostic_admission_seconds': 1,
                   'production_admission_seconds': 1500,
                   'historical_full_test_duration_claimed': False, 'passed': False}
    factory_calls, timers, stops, watchdog_errors, clock_samples = [], [], [], [], []
    advanced = [0]
    released = threading.Event()
    dispatch = _NoChild()
    proxy = _Proxy()
    try:
        with capabilities.loaded_capabilities(dependencies) as controls:
            retained = controls['run_native_canary']._module
            transport = controls['run_native_canary']._values['execute_child']
            assert transport is retained.execute_child
            assert transport.__globals__ is vars(retained)
            real_timer = retained.AdmissionTimer
            real_clock = retained.elapsed_ns
            real_bound = retained.ADMISSION_SECONDS
            assert real_bound == 1500
            with authority.loaded_dependencies(dependencies):
                alias = sys.modules['run_native_canary']
                assert alias is not retained
                assert alias.execute_child is not transport
                assert alias.execute_child.__globals__ is vars(alias)
                diagnostics.update(retained_module_id=id(retained), alias_module_id=id(alias),
                                   distinct_modules=True, retained_transport_globals=True)
                target = alias if mode == 'sys_modules' else retained

                def factory(start_ns, *, seconds, clock):
                    factory_calls.append(start_ns)
                    def injected_clock():
                        now = clock()
                        value = now + advanced[0]
                        clock_samples.append({'real_ns': now, 'advance_ns': advanced[0],
                                              'clock_ns': value})
                        return value
                    return real_timer(start_ns, seconds=seconds, clock=injected_clock)

                def verify():
                    handler = signal.getsignal(signal.SIGALRM)
                    timer = getattr(handler, '__self__', None)
                    assert type(timer) is real_timer
                    assert handler.__func__ is real_timer._alarm
                    assert not timer._closing and not timer._fired
                    timers.append(timer)
                    assert len(factory_calls) == (mode == 'retained_module')
                    diagnostics.update(start_ns=timer.start_ns, deadline_ns=timer.deadline_ns,
                                       verify_real_ns=real_clock(),
                                       before_advance_clock_ns=timer.clock(),
                                       armed_before_advance=True)
                    assert timer.deadline_ns - timer.start_ns == 10**9
                    assert timer.clock() < timer.deadline_ns
                    cancel = threading.Event()

                    def release_broken_timer():
                        if cancel.wait(5):
                            return
                        while not cancel.is_set():
                            try:
                                fd = os.open(fifo, os.O_WRONLY | os.O_NONBLOCK)
                            except OSError as error:
                                if error.errno != errno.ENXIO:
                                    watchdog_errors.append(repr(error))
                                    return
                                cancel.wait(.01)
                            else:
                                released.set()
                                os.close(fd)
                                return

                    watchdog = threading.Thread(target=release_broken_timer, daemon=True)
                    watchdog.start()
                    try:
                        diagnostics['advance_real_ns'] = real_clock()
                        advanced[0] = 1501 * 10**9
                        if mode == 'sys_modules':
                            diagnostics['after_advance_clock_ns'] = timer.clock()
                        # In retained mode the next genuine alarm samples the
                        # injected clock. It may interrupt immediately, so do
                        # not rely on later diagnostic assignments completing.
                        fd = os.open(fifo, os.O_RDONLY)
                        os.close(fd)
                        pytest.fail('watchdog released FIFO before timer refusal')
                    finally:
                        cancel.set()
                        watchdog.join(timeout=1)
                        assert not watchdog.is_alive()

                with monkeypatch.context() as patch:
                    patch.setattr(target, 'AdmissionTimer', factory)
                    patch.setattr(retained, 'ADMISSION_SECONDS', 1)
                    patch.setattr(retained, 'subprocess', dispatch)
                    controls.require_complete()
                    with pytest.raises(retained.AdmissionRefused,
                                       match='native admission deadline elapsed; child was not dispatched'):
                        engine._execute_child(controls, ['FORBIDDEN-DIAGNOSTIC-CHILD'],
                            proxy=proxy, instruction=instruction, attempt=attempt, cwd=tmp_path,
                            env={}, deadline_seconds=1500, verify_launch=verify,
                            record_stop=stops.append)
                    diagnostics['returned_real_ns'] = real_clock()
                assert retained.ADMISSION_SECONDS == real_bound
                assert len(timers) == 1
                timer = timers[0]
                if mode == 'retained_module':
                    advanced_samples = [row for row in clock_samples if row['advance_ns']]
                    assert advanced_samples
                    diagnostics['after_advance_clock_ns'] = advanced_samples[0]['clock_ns']
                diagnostics['clock_is_expired_after_advance'] = (
                    diagnostics['after_advance_clock_ns'] >= timer.deadline_ns)
                diagnostics.update(factory_calls=len(factory_calls), fired=timer._fired,
                                   closing=timer._closing, watchdog_released=released.is_set(),
                                   watchdog_errors=watchdog_errors, dispatch_calls=len(dispatch.calls),
                                   injected_clock_samples=clock_samples,
                                   first_stop=stops[0] if stops else None,
                                   return_before_real_deadline=diagnostics['returned_real_ns'] < timer.deadline_ns)
                assert timer._fired and timer._closing
                assert not dispatch.calls and not released.is_set() and not watchdog_errors
                assert proxy.closed and stops == ['native admission deadline elapsed; child was not dispatched']
                assert (attempt / 'transcript.jsonl').read_bytes() == b''
                assert len(factory_calls) == (mode == 'retained_module')
                assert diagnostics['clock_is_expired_after_advance'] == (mode == 'retained_module')
                assert diagnostics['return_before_real_deadline'] == (mode == 'retained_module')
                controls.require_complete()
            assert sys.modules['run_native_canary'] is retained
        diagnostics['passed'] = True
    finally:
        raw = json.dumps(diagnostics, sort_keys=True)
        record_property('retained_admission_timer_probe', raw)
        print('RETAINED_ADMISSION_TIMER_PROBE ' + raw, flush=True)
