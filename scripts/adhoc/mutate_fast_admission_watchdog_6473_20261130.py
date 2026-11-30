"""Issues 6473 R1 and 6474, 2026-11-30: bounded watchdog mutation evidence.

Inputs: exactly the fast admission test and --watchdog-mutation-output PATH.
Output: fresh JSON proving the expected test failure and unchanged test bytes.
Run under validate_ci_roster_repairs_6461_20261129.py with a 30-60s parent
process-group timeout. This plugin installs no signal/alarm wrapper or thread.

Synthetic mutation: ignore the injected jump until the real watchdog opens
the FIFO writer, then expire the real timer's clock. Intercept only the test's
immediate pytest.fail after FIFO return, using one two-second deadline for
the writer's recorded-open handoff and real periodic alarm. Production timer
methods and the committed test's five-second watchdog stay unchanged.
This is not a naturally observed race.
"""
import ast
import hashlib
import json
import os
from pathlib import Path
import threading
import time

import pytest


ROOT = Path(__file__).resolve().parents[2]
TEST_FILE = 'tests/test_native_admission_failure.py'
TEST_NAME = 'test_shared_engine_stalled_admission_publishes_and_stops_timing'
TARGET = TEST_FILE + '::' + TEST_NAME
ASSERTION = 'assert not watchdog_released.is_set()'
DEADLINE_REASON = 'native admission deadline elapsed; child was not dispatched'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pytest_addoption(parser):
    parser.addoption('--watchdog-mutation-output', default=None,
                     help='Fresh issue 6473 synthetic negative-control receipt')


def pytest_configure(config):
    selected = config.getoption('--watchdog-mutation-output')
    if not selected:
        return
    output = Path(selected).resolve()
    if output.exists() or not output.parent.is_dir():
        raise pytest.UsageError('mutation receipt needs a fresh file in an existing directory')
    if hasattr(config, 'workerinput') or config.getoption('numprocesses', default=None):
        raise pytest.UsageError('watchdog mutation requires serial pytest without xdist workers')
    config._watchdog_mutation = {
        'output': str(output), 'target': TARGET, 'expected_failure': True,
        'synthetic_mutation': True, 'watchdog_seconds_unchanged': 5,
        'mutation_description': 'Ignore injected clock until successful watchdog writer open; '
            'then expire the real timer. Intercept only the immediate stalled-verification '
            'pytest.fail with one two-second deadline for the recorded writer-open handoff '
            'and its genuine periodic alarm.',
        'pytest_fail_interception_wait_seconds': 2,
        'timer_factory_calls': 0, 'writer_opened': False,
        'pytest_fail_intercepted': False, 'reports': {},
    }


def pytest_collection_modifyitems(config, items):
    if hasattr(config, '_watchdog_mutation') and (
            len(items) != 1 or items[0].nodeid != TARGET):
        raise pytest.UsageError('watchdog mutation requires exactly the fast admission test')


def install_mutation(patch, state):
    from tests.utils import native_admission_engine_fixture as fixture
    original_builder = fixture.make_engine_case
    original_open, original_fail = os.open, pytest.fail
    released = threading.Event()
    timers = []

    def observed_open(path, flags, *args, **kwargs):
        descriptor = original_open(path, flags, *args, **kwargs)
        if (flags == (os.O_WRONLY | os.O_NONBLOCK)
                and os.path.basename(os.fspath(path)) == 'verification-no-writer'):
            state.update(writer_opened=True, writer_opened_monotonic_ns=time.monotonic_ns())
            released.set()
        return descriptor

    def wait_for_real_expiry(*args, **kwargs):
        reason = args[0] if args else kwargs.get('reason', kwargs.get('msg'))
        if reason != 'stalled shared verification returned':
            return original_fail(*args, **kwargs)
        state['pytest_fail_intercepted'] = True
        until = time.monotonic() + 2
        # The FIFO reader can resume before the writer regains the GIL and
        # records its successful open. Spend the same bounded window waiting
        # for that handoff and then for the genuine alarm, never two budgets.
        if not released.wait(max(0, until - time.monotonic())):
            return original_fail('synthetic mutation did not observe the watchdog writer within two seconds')
        while time.monotonic() < until:
            time.sleep(.01)
        return original_fail('synthetic mutation real timer did not expire after watchdog release')

    def mutated_case(*args, **kwargs):
        case = original_builder(*args, **kwargs)
        runner = case['runner']
        real_timer, real_clock = runner.AdmissionTimer, runner.elapsed_ns

        def gated_timer(start_ns, *, seconds, clock):
            state['timer_factory_calls'] += 1
            state['admission_seconds'] = seconds

            def gated_clock():
                now = real_clock()
                value = max(now, start_ns + int(seconds * 10**9) + 1) if released.is_set() else now
                if released.is_set():
                    state['expiry_sample'] = {'real_ns': now, 'clock_ns': value,
                                              'deadline_ns': start_ns + int(seconds * 10**9)}
                return value

            # Deliberately ignore the supplied test clock; keep the real class,
            # deadline and alarm/check/cleanup methods unchanged.
            timer = real_timer(start_ns, seconds=seconds, clock=gated_clock)
            timers.append(timer)
            return timer

        patch.setattr(runner, 'AdmissionTimer', gated_timer)
        invoke = case['invoke']

        def observed_invoke():
            result = invoke()
            state['engine_result'] = {key: result.get(key) for key in
                                      ('state', 'child_exit_code', 'first_stop')}
            state['expected_deadline_outcome'] = (
                result.get('state') == 'failed' and result.get('child_exit_code') is None
                and result.get('first_stop') == DEADLINE_REASON)
            state['real_timer_fired'] = len(timers) == 1 and timers[0]._fired
            state['dispatch_calls'] = len(case['dispatch'].calls)
            state['saved_readback_matches'] = case['readback']() == result
            return result

        case['invoke'] = observed_invoke
        return case

    patch.setattr(fixture, 'make_engine_case', mutated_case)
    patch.setattr(os, 'open', observed_open)
    patch.setattr(pytest, 'fail', wait_for_real_expiry)


def pytest_runtest_call(item):
    state = getattr(item.config, '_watchdog_mutation', None)
    if state is None:
        yield
        return
    source = ROOT / TEST_FILE
    raw = source.read_text()
    target = next(node for node in ast.parse(raw).body
                  if isinstance(node, ast.FunctionDef) and node.name == TEST_NAME)
    lines = raw.splitlines()
    matches = [number for number in range(target.lineno, target.end_lineno + 1)
               if lines[number - 1].strip() == ASSERTION]
    if len(matches) != 1:
        raise pytest.UsageError('fast target must contain exactly one watchdog non-release assertion')
    state.update(test_sha256_before=digest(source), expected_assertion=ASSERTION,
                 expected_assertion_line=matches[0])
    with pytest.MonkeyPatch.context() as patch:
        install_mutation(patch, state)
        outcome = yield
        if outcome.excinfo:
            exception, _, trace = outcome.excinfo
            while trace.tb_next is not None:
                trace = trace.tb_next
            failed_path = Path(trace.tb_frame.f_code.co_filename).resolve()
            state.update(exception_type=exception.__name__, failure_file=str(failed_path),
                         failure_line=trace.tb_lineno,
                         failed_exact_assertion=(exception is AssertionError
                             and failed_path == source.resolve() and trace.tb_lineno == matches[0]))
            event = trace.tb_frame.f_locals.get('watchdog_released')
            state['test_watchdog_release_observed'] = event is not None and event.is_set()


pytest_runtest_call = pytest.hookimpl(hookwrapper=True)(pytest_runtest_call)


def pytest_runtest_makereport(item, call):
    outcome = yield
    state = getattr(item.config, '_watchdog_mutation', None)
    if state is not None:
        report = outcome.get_result()
        state['reports'][report.when] = report.outcome


pytest_runtest_makereport = pytest.hookimpl(hookwrapper=True)(pytest_runtest_makereport)


def pytest_sessionfinish(session, exitstatus):
    state = getattr(session.config, '_watchdog_mutation', None)
    if state is None:
        return
    state['test_sha256_after'] = digest(ROOT / TEST_FILE)
    state['test_source_unchanged'] = state.get('test_sha256_before') == state['test_sha256_after']
    state['pytest_exitstatus'] = int(exitstatus)
    state['expectation_met'] = (
        int(exitstatus) == 1 and state['reports'] == {
            'setup': 'passed', 'call': 'failed', 'teardown': 'passed'}
        and state.get('failed_exact_assertion') is True
        and state.get('test_watchdog_release_observed') is True
        and state['writer_opened'] and state['test_source_unchanged']
        and state['timer_factory_calls'] == 1 and state.get('admission_seconds') == 1500
        and state.get('real_timer_fired') is True
        and state.get('expected_deadline_outcome') is True
        and state.get('saved_readback_matches') is True and state.get('dispatch_calls') == 0)
    with Path(state['output']).open('x', encoding='utf-8') as stream:
        json.dump(state, stream, indent=2, sort_keys=True)
        stream.write('\n')
    print('WATCHDOG_MUTATION ' + json.dumps(state, sort_keys=True), flush=True)
