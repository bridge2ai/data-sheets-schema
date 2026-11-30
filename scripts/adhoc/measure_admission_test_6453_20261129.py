#!/usr/bin/env python3
"""Issue 6453, 2026-11-29: measure one offline pytest target with thread dumps.

Inputs: target, label, timeout and optional mutation control; current checkout
and existing Poetry env. Outputs: immutable stdout/stack log and wall-time JSON
under the given directory. Uses pytest's faulthandler thread watchdog and
subprocess timeout, no alarm wrapper. Controls expect a real test failure.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import time


_CONTROL_MARKERS = {
    'unsealed': 'ADMISSION CONTROL EXERCISED: unsealed timing.finish',
    'unexpired': 'ADMISSION CONTROL EXERCISED: unexpired FIFO ENXIO',
}
_CONTROL_TARGET = ('tests/test_native_admission_failure.py::'
                   'test_shared_engine_stalled_admission_publishes_and_stops_timing')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target')
    parser.add_argument('--label', required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--timeout', type=float, default=180)
    parser.add_argument('--control', choices=('none', 'unsealed', 'unexpired'), default='none')
    args = parser.parse_args()
    if args.control != 'none' and args.target != _CONTROL_TARGET:
        parser.error('mutation controls require the exact stalled-admission test target')
    root = Path(__file__).resolve().parents[2]
    args.output.mkdir(parents=True, exist_ok=True)
    log = args.output / (args.label + '.log')
    receipt = args.output / (args.label + '.json')
    if log.exists() or receipt.exists():
        parser.error('evidence paths must be fresh')
    command = ['poetry', 'run', 'python', '-m', 'pytest', args.target, '-vv', '-s',
               '-p', 'no:cacheprovider', '-p', 'scripts.adhoc.measure_admission_test_6453_20261129',
               '-o', 'faulthandler_timeout=20', '--durations=10',
               '--admission-control=' + args.control]
    env = dict(os.environ, PYTHONPATH=str(root / 'src'),
               PYTHONPYCACHEPREFIX=str(args.output.resolve() / 'pycache'))
    started = time.monotonic()
    result = dict(command=command, control=args.control, expected_failure=args.control != 'none',
                  source_commit=subprocess.check_output(
                      ['git', 'rev-parse', 'HEAD'], cwd=root, text=True).strip())
    with log.open('xb') as stream:
        try:
            run = subprocess.run(command, cwd=root, env=env, stdout=stream,
                                 stderr=subprocess.STDOUT, timeout=args.timeout)
            result.update(returncode=run.returncode, timed_out=False)
        except subprocess.TimeoutExpired:
            result.update(returncode=None, timed_out=True)
    result.update(wall_seconds=time.monotonic() - started, timeout_seconds=args.timeout,
                  log=str(log.resolve()))
    observed = (args.control == 'none' or _CONTROL_MARKERS[args.control]
                in log.read_text(errors='replace'))
    expected_code = 1 if result['expected_failure'] else 0
    result.update(control_observed=observed,
                  expectation_met=result['returncode'] == expected_code and observed)
    receipt.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result), flush=True)
    return 0 if result['expectation_met'] else 1


if __name__ == '__main__':
    raise SystemExit(main())


def pytest_addoption(parser):
    parser.addoption('--admission-control', choices=('none', 'unsealed', 'unexpired'),
                     default='none', help='Issue 6453 test-only negative control')


def pytest_load_initial_conftests(early_config, parser, args):
    """Local measurement only: remove foreign editable namespace roots.

    Third-party site packages remain installed and unmodified. The production
    namespace guard still runs against this worktree's sole package root.
    """
    import sys
    root = Path(__file__).resolve().parents[2]
    selected = (root / 'src').resolve()
    removed = [entry for entry in sys.path
               if (Path(entry) / 'data_sheets_schema').is_dir()
               and Path(entry).resolve() != selected]
    sys.path[:] = [entry for entry in sys.path if entry not in removed]
    print('Measurement excluded foreign editable roots:', removed, flush=True)


import pytest


def _install_control(item, patch):
    control = item.config.getoption('--admission-control')
    if control == 'none':
        return
    if item.nodeid != _CONTROL_TARGET:
        raise ValueError('admission mutation control selected an unrelated test')
    if control == 'unsealed':
        from data_sheets_schema import native_pre_dispatch_timing as timing

        def unfinished():
            print(_CONTROL_MARKERS['unsealed'], flush=True)

        patch.setattr(timing, 'finish', unfinished)
        return

    import errno
    from data_sheets_schema import native_attribution_controller_v2 as controller
    from data_sheets_schema.native_elapsed import elapsed_ns
    original_load = controller.load_controls
    original_open = os.open
    injected = [False]

    def controls_with_real_clock():
        modules = original_load()
        runner = modules['run_native_canary']
        original_timer = runner.AdmissionTimer

        def timer(start_ns, *, seconds, clock):
            # Ignore only the test's injected jump. The genuine timer and
            # its native elapsed clock still run in the main test thread.
            return original_timer(start_ns, seconds=seconds, clock=elapsed_ns)

        patch.setattr(runner, 'AdmissionTimer', timer)
        return modules

    def first_writer_without_reader(path, flags, *args, **kwargs):
        if (not injected[0] and flags == (os.O_WRONLY | os.O_NONBLOCK)
                and os.path.basename(path) == 'verification-no-writer'):
            injected[0] = True
            print(_CONTROL_MARKERS['unexpired'], flush=True)
            raise OSError(errno.ENXIO, os.strerror(errno.ENXIO), str(path))
        return original_open(path, flags, *args, **kwargs)

    patch.setattr(controller, 'load_controls', controls_with_real_clock)
    patch.setattr(os, 'open', first_writer_without_reader)


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_call(item):
    # CPython 3.13's C faulthandler can print an invalid optimized frame;
    # sample Python frames too, from a diagnostic thread, without a profile hook.
    import sys
    import threading
    import traceback
    stop = threading.Event()
    main_thread = threading.main_thread().ident

    def sample():
        while not stop.wait(15):
            frame = sys._current_frames().get(main_thread)
            print('\nTHREAD STACK SAMPLE: ' + item.nodeid, file=sys.stderr, flush=True)
            if frame is not None:
                traceback.print_stack(frame, file=sys.stderr)

    observer = threading.Thread(target=sample, name='admission-measurement', daemon=True)
    observer.start()
    try:
        with pytest.MonkeyPatch.context() as patch:
            _install_control(item, patch)
            yield
    finally:
        stop.set()
        observer.join(timeout=2)
