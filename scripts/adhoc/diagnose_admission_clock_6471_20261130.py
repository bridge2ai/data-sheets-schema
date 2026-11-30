"""Diagnose issue 6471's admission-clock injection, 2026-11-30.

Inputs: exactly one fast/full shared admission test and --admission-clock-trace
with a fresh JSONL path. Output: bounded timer/module identities, actual clock
returns, arming, FIFO/watchdog and exception observations. Use the retained
validation runner for the parent process-group timeout. This plugin does not
change production files, timer/clock bindings, signal handlers or os.open.
Tracing runs only inside the real engine transport; newly created watchdog
threads inherit its filtered tracer. No additional threads are created.
"""
from collections import Counter
import json
import linecache
import os
from pathlib import Path
import signal
import sys
import threading
import time
from types import ModuleType

import pytest


TEST_FILE = 'tests/test_native_admission_failure.py'
FAST = TEST_FILE + '::test_shared_engine_stalled_admission_publishes_and_stops_timing'
TARGETS = (FAST, FAST + '_full_shared_path')


def pytest_addoption(parser):
    parser.addoption('--admission-clock-trace', help='Fresh issue 6471 diagnostic JSONL path')


def pytest_collection_modifyitems(config, items):
    if config.getoption('--admission-clock-trace') and (
            len(items) != 1 or items[0].nodeid not in TARGETS):
        raise pytest.UsageError('admission clock tracing requires exactly one supported admission test')


def identity(value):
    code = getattr(value, '__code__', None)
    return {'id': id(value), 'type': type(value).__name__,
            'module': getattr(value, '__module__', None),
            'name': getattr(value, '__qualname__', getattr(value, '__name__', None)),
            'code_id': id(code) if code is not None else None,
            'filename': code.co_filename if code is not None else None}


class Observation:
    def __init__(self, path, nodeid):
        path = Path(path).resolve()
        path.parent.mkdir(parents=True, exist_ok=True)
        self.fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_APPEND, 0o600)
        self.started = time.monotonic_ns()
        self.counts, self.once = Counter(), set()
        self.rows, self.phase = 0, 'transport'
        self.timers, self.clock_codes, self.last_clock = {}, {}, {}
        self.advance = None
        self.last_advance = None
        self.emit('test_start', nodeid=nodeid, pid=os.getpid())

    def emit(self, event, **fields):
        self.counts[event] += 1
        if self.rows >= 2000 and event not in ('summary', 'test_outcome'):
            return
        self.rows += 1
        record = {'event': event, 'elapsed_ns': time.monotonic_ns() - self.started,
                  'thread_id': threading.get_ident(), 'phase': self.phase, **fields}
        os.write(self.fd, (json.dumps(record, sort_keys=True) + '\n').encode())

    def first(self, key, event, **fields):
        if key not in self.once:
            self.once.add(key)
            self.emit(event, **fields)

    def timer_snapshot(self, timer):
        return {'id': id(timer), 'class': identity(type(timer)),
                'start_ns': getattr(timer, 'start_ns', None),
                'deadline_ns': getattr(timer, 'deadline_ns', None),
                'clock': identity(getattr(timer, 'clock', None)),
                'closing': getattr(timer, '_closing', None),
                'fired': getattr(timer, '_fired', None),
                'last_observed_clock_ns': self.last_clock.get(id(timer))}

    def module_entry(self, controls):
        projected = controls['run_native_canary']
        retained = projected if isinstance(projected, ModuleType) else projected._module
        ambient = sys.modules.get('run_native_canary')
        function = retained.execute_child
        namespace = function.__globals__
        actual_timer = namespace.get('AdmissionTimer')
        ambient_timer = getattr(ambient, 'AdmissionTimer', None)
        self.emit('transport_identity', retained_module_id=id(retained),
                  ambient_module_id=id(ambient) if ambient is not None else None,
                  modules_identical=retained is ambient,
                  retained_file=getattr(retained, '__file__', None),
                  ambient_file=getattr(ambient, '__file__', None),
                  execute_child=identity(function), globals_id=id(namespace),
                  globals_are_retained_module=namespace is vars(retained),
                  actual_timer_factory=identity(actual_timer),
                  ambient_timer_factory=identity(ambient_timer),
                  timer_factories_identical=actual_timer is ambient_timer)

    def trace(self, frame, event, arg):
        code = frame.f_code
        filename, name = code.co_filename, code.co_name
        test = filename.endswith('/' + TEST_FILE) or filename == TEST_FILE
        timer_code = filename.endswith('/native_admission_timer.py')
        transport = filename.endswith('/run_native_canary.py') and name == 'execute_child'
        # The same elapsed clock also serves unrelated timing code. Record
        # only effective clock returns actually requested by this timer.
        clock = False
        clock_timer = None
        if code in self.clock_codes:
            caller = frame.f_back
            clock_timer = caller.f_locals.get('self') if caller is not None else None
            clock = (id(clock_timer) in self.clock_codes[code]
                     and caller.f_code.co_name in ('check', 'armed'))
        if not (clock or transport or timer_code and name in ('__init__', 'armed', 'check', '_alarm')
                or test and name in ('verify', 'timer', 'unblock_broken_timer')):
            return None
        frame.f_trace_lines = test or (timer_code and name == 'armed')
        timer = frame.f_locals.get('self') if timer_code else None
        if event == 'exception' and arg[0] not in (StopIteration, GeneratorExit):
            self.emit('exception', function=name, filename=filename, exception=arg[0].__name__,
                      timer=self.timer_snapshot(timer) if timer is not None else None)
        if clock and event == 'return' and type(arg) is int:
            timer_id = id(clock_timer)
            self.last_clock[timer_id] = arg
            expired = arg >= clock_timer.deadline_ns
            self.counts['clock_samples'] += 1
            self.first(('clock', timer_id, self.phase, expired), 'clock_sample',
                       clock_ns=arg, expired=expired, timer=self.timer_snapshot(clock_timer))
        if timer_code:
            if name == '__init__' and event == 'call':
                self.emit('timer_constructor', timer_class=identity(type(timer)),
                          start_ns=frame.f_locals.get('start_ns'), seconds=frame.f_locals.get('seconds'),
                          clock=identity(frame.f_locals.get('clock')))
            elif name == '__init__' and event == 'return' and hasattr(timer, 'clock'):
                self.timers[id(timer)] = timer
                clock_code = getattr(timer.clock, '__code__', None)
                if clock_code is not None:
                    self.clock_codes.setdefault(clock_code, []).append(id(timer))
                self.emit('timer_constructed', timer=self.timer_snapshot(timer))
            elif name in ('check', '_alarm') and event == 'call':
                self.counts[name + '_calls'] += 1
                self.first((name, id(timer), self.phase), name + '_call',
                           timer=self.timer_snapshot(timer), now_ns=frame.f_locals.get('now_ns'))
            elif name == 'armed' and event == 'line':
                source = linecache.getline(filename, frame.f_lineno).strip()
                if source.startswith('signal.setitimer(') or source == 'yield self':
                    handler = signal.getsignal(signal.SIGALRM)
                    self.emit('arming' if source.startswith('signal.setitimer(') else 'armed_yield',
                              timer=self.timer_snapshot(timer), itimer=signal.getitimer(signal.ITIMER_REAL),
                              handler_timer_id=id(getattr(handler, '__self__', None)))
        if transport and event in ('call', 'return'):
            self.emit('transport_' + event, globals_id=id(frame.f_globals))
        if test and name == 'timer' and event == 'call':
            self.emit('injected_timer_factory_call', start_ns=frame.f_locals.get('start_ns'),
                      clock=identity(frame.f_locals.get('clock')))
        if test and name == 'verify':
            if event == 'call':
                self.phase = 'verify'
                self.emit('verify_call')
            elif event == 'line':
                advance = frame.f_locals.get('advance')
                if isinstance(advance, list) and len(advance) == 1:
                    self.advance = advance
                    if advance[0] != self.last_advance:
                        self.last_advance = advance[0]
                        self.emit('injected_advance', advance_ns=advance[0])
                source = linecache.getline(filename, frame.f_lineno).strip()
                if 'os.open(' in source and 'O_RDONLY' in source:
                    self.phase = 'fifo'
                    self.emit('fifo_entry', advance_ns=self.advance[0] if self.advance else None,
                              timers=[self.timer_snapshot(value) for value in self.timers.values()])
                elif 'pytest.fail(' in source and 'stalled' in source:
                    self.emit('fifo_returned_without_timer_exception')
        if test and name == 'unblock_broken_timer' and event == 'line':
            source = linecache.getline(filename, frame.f_lineno).strip()
            if 'os.open(' in source and 'O_WRONLY' in source:
                self.first('watchdog_writer_attempt', 'watchdog_writer_attempt')
            elif 'os.close(fd)' in source:
                self.emit('watchdog_writer_opened')
        return self.trace

    def close(self):
        self.emit('summary', counts=dict(self.counts),
                  timers=[self.timer_snapshot(value) for value in self.timers.values()])
        os.fsync(self.fd)
        os.close(self.fd)


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_call(item):
    path = item.config.getoption('--admission-clock-trace')
    if not path:
        yield
        return
    from data_sheets_schema import native_execution_orchestration as engine
    observer = Observation(path, item.nodeid)
    original = engine._execute_child

    def observed_dispatch(controls, *args, **kwargs):
        observer.module_entry(controls)
        previous, future = sys.gettrace(), threading.gettrace()
        if previous is not None or future is not None:
            raise RuntimeError('admission diagnostic requires no pre-existing trace hooks')
        observer.emit('trace_install')
        try:
            threading.settrace(observer.trace)
            sys.settrace(observer.trace)
            return original(controls, *args, **kwargs)
        finally:
            sys.settrace(previous)
            threading.settrace(future)
            observer.emit('trace_restored', current_restored=sys.gettrace() is previous,
                          future_threads_restored=threading.gettrace() is future)

    # Use the target's own undo stack: its later patch captures this wrapper,
    # and fixture teardown restores both layers in reverse order without leaks.
    item.funcargs['monkeypatch'].setattr(engine, '_execute_child', observed_dispatch)
    try:
        outcome = yield
        observer.emit('test_outcome', exception=outcome.excinfo[0].__name__ if outcome.excinfo else None)
    finally:
        observer.close()
