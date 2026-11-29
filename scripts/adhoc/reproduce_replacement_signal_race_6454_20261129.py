#!/usr/bin/env python3
"""Reproduce issue 6454's pending-signal race without executing scoring.

Purpose/date: deterministic offline signal interleaving diagnosis, 2026-11-29.
Inputs: the unchanged replacement helper, a timeout and an evidence directory.
Outputs: exclusive child logs and JSON evidence under .temp/issue6454 by default.
Scope: execute the helper's exact nested observe_interruptions AST, with its
SIGNALS assignment and minimal closure state. No helper entry point, model,
provider, native launcher, scoring function or scientific artifact is executed.
A real process-directed SIGTERM is offered to an unblocked receiver thread
between the real pending snapshot and the helper's actual unbounded sigwait.
The main thread independently confirms whether the signal was consumed; hosts
that retain it report an unconfirmed race rather than manufacturing a hang.
The parent bounds each child with subprocess.run(timeout), never an alarm.
"""
import argparse
import ast
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import threading
import time


ROOT = Path(__file__).resolve().parents[2]
HELPER = ROOT / 'scripts/adhoc/replace_first_root_scope_scoring_20261126.py'


def emit(event, **fields):
    print(json.dumps({'event': event, **fields}, sort_keys=True), flush=True)


def extracted_observer(helper, interface):
    raw = helper.read_bytes()
    source = raw.decode('utf-8')
    tree = ast.parse(source, filename=str(helper))
    owner, = [node for node in tree.body
              if isinstance(node, ast.FunctionDef) and node.name == 'execute_job']
    observer, = [node for node in owner.body
                 if isinstance(node, ast.FunctionDef) and node.name == 'observe_interruptions']
    signals, = [node for node in tree.body if isinstance(node, ast.Assign)
                and any(isinstance(target, ast.Name) and target.id == 'SIGNALS'
                        for target in node.targets)]
    exact = deepcopy(observer)
    if ast.dump(exact, include_attributes=True) != ast.dump(observer, include_attributes=True):
        raise AssertionError('extracted observer AST differs from helper source')
    wrapper = ast.parse('''def make_observer():
    failure = None
    interruptions = []
    terminal = {'status': 'INITIAL', 'accepted_output_sha256': None}
    def placeholder():
        pass
    return observe_interruptions, interruptions, terminal
''').body[0]
    wrapper.body[3] = exact
    module = ast.fix_missing_locations(ast.Module(body=[deepcopy(signals), wrapper], type_ignores=[]))
    namespace = {'signal': interface}
    exec(compile(module, str(helper), 'exec'), namespace)
    segment = ast.get_source_segment(source, observer)
    emit('exact_source', helper=str(helper), helper_sha256=hashlib.sha256(raw).hexdigest(),
         observer_sha256=hashlib.sha256(segment.encode()).hexdigest(),
         observer_ast_sha256=hashlib.sha256(ast.dump(observer).encode()).hexdigest(),
         first_line=observer.lineno, last_line=observer.end_lineno,
         ast_matches_source=True, scope='exact nested function; minimal closure; controlled signal scheduling')
    return namespace['make_observer']()


def run_child(mode, helper):
    selected = signal.SIGTERM
    release_receiver, receiver_consumed, stop_receiver = (
        threading.Event(), threading.Event(), threading.Event())
    receiver_errors = []
    snapshot_taken = [False]

    class SignalInterface:
        def __getattr__(self, name):
            return getattr(signal, name)

        def sigpending(self):
            pending = signal.sigpending()
            if not snapshot_taken[0]:
                snapshot_taken[0] = True
                if selected not in pending:
                    raise AssertionError('process-directed signal was not pending at the real snapshot')
                emit('pending_snapshot', mode=mode, pending=sorted(int(item) for item in pending))
                if mode == 'race':
                    release_receiver.set()
                    if not receiver_consumed.wait(2):
                        raise RuntimeError('receiver did not finish its bounded interleaving')
                    if receiver_errors:
                        raise RuntimeError(receiver_errors[0])
                    remaining = signal.sigpending()
                    event = ('pending_still_present_after_receiver_unblock' if selected in remaining
                             else 'pending_removed_before_return')
                    emit(event, pending=sorted(int(item) for item in remaining))
            return pending

        def sigwait(self, pending):
            emit('sigwait_enter', requested=sorted(int(item) for item in pending),
                 actual_pending=sorted(int(item) for item in signal.sigpending()))
            number = signal.sigwait(pending)
            emit('sigwait_return', number=int(number))
            return number

    observe, interruptions, terminal = extracted_observer(helper, SignalInterface())

    def innocuous_handler(number, frame):
        # Mirror the helper's non-raising finalization disposition: record the
        # interruption. It cannot rescue a sigwait on an already-consumed signal.
        if number not in interruptions:
            interruptions.append(number)

    previous_handler = signal.signal(selected, innocuous_handler)
    previous_mask = signal.pthread_sigmask(signal.SIG_BLOCK, {selected})
    receiver = None

    def receive():
        try:
            if not release_receiver.wait(2):
                raise RuntimeError('pending-snapshot barrier was not released')
            # New threads inherit the blocked mask. Unblocking only after the
            # snapshot deterministically creates the execnet-like unmasked
            # receiver state while the main thread keeps the signal blocked.
            signal.pthread_sigmask(signal.SIG_UNBLOCK, {selected})
            limit = time.monotonic() + 1
            while selected in signal.sigpending():
                if time.monotonic() >= limit:
                    raise RuntimeError('unblocked receiver did not consume signal')
                time.sleep(0.001)
            # A thread-local empty pending set does not prove that the main
            # thread's pending signal disappeared (notably on Darwin). The
            # caller independently records its real pending state afterward.
            emit('receiver_unblocked', thread=threading.get_ident())
            receiver_consumed.set()
            stop_receiver.wait()
        except BaseException as error:
            receiver_errors.append(type(error).__name__ + ': ' + str(error))
            receiver_consumed.set()

    try:
        if mode == 'race':
            receiver = threading.Thread(target=receive, name='unblocked-signal-receiver', daemon=True)
            receiver.start()
        emit('before_signal', mode=mode, python_threads=threading.active_count(),
             process_directed=True, signal=int(selected))
        os.kill(os.getpid(), selected)
        observe()
        emit('observer_return', terminal=terminal,
             interruptions=[int(number) for number in interruptions])
        if mode == 'race':
            emit('race_not_reproduced', reason='actual observer and sigwait returned')
            return 0
        if (terminal.get('status') != 'FIRST_SCORING_REPLACEMENT_REFUSED'
                or interruptions != [selected]
                or not terminal.get('failure', '').startswith('InterruptedError:')):
            raise AssertionError('no-race observer did not record the real pending interruption')
        return 0
    finally:
        stop_receiver.set()
        if receiver is not None:
            release_receiver.set()
            receiver.join(timeout=2)
        # Keep the harmless disposition through unmasking. Any residual signal
        # is delivered safely before the previous disposition is restored.
        signal.pthread_sigmask(signal.SIG_SETMASK, previous_mask)
        signal.signal(selected, previous_handler)


def events_from(log):
    events = []
    for line in log.read_text(errors='replace').splitlines():
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(item, dict) and 'event' in item:
            events.append(item)
    return events


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--helper', type=Path, default=HELPER)
    parser.add_argument('--output', type=Path, default=ROOT / '.temp/issue6454')
    parser.add_argument('--label', default='replacement-signal-race-canary')
    parser.add_argument('--timeout', type=float, default=5)
    parser.add_argument('--child', choices=('control', 'race'), help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.child:
        return run_child(args.child, args.helper.resolve())
    if args.timeout < 4:
        parser.error('timeout must exceed the bounded scheduling barriers (at least 4 seconds)')
    if not args.label or Path(args.label).name != args.label:
        parser.error('label must be one nonempty filename component')
    args.output.mkdir(parents=True, exist_ok=True)
    receipt = args.output / (args.label + '.json')
    logs = {mode: args.output / (args.label + '-' + mode + '.log') for mode in ('control', 'race')}
    if receipt.exists() or any(path.exists() for path in logs.values()):
        parser.error('evidence paths must be fresh')
    before = hashlib.sha256(args.helper.read_bytes()).hexdigest()
    result = {'scope': 'exact extracted observe_interruptions; no scoring/helper entry point',
              'helper': str(args.helper.resolve()), 'helper_sha256': before,
              'python': sys.executable, 'python_version': sys.version, 'cases': {}}
    for mode in ('control', 'race'):
        command = [sys.executable, '-I', '-B', str(Path(__file__).resolve()),
                   '--child', mode, '--helper', str(args.helper.resolve())]
        started = time.monotonic()
        with logs[mode].open('xb') as stream:
            try:
                child = subprocess.run(command, stdout=stream, stderr=subprocess.STDOUT,
                                       timeout=args.timeout, check=False)
                record = {'returncode': child.returncode, 'timed_out': False}
            except subprocess.TimeoutExpired:
                record = {'returncode': None, 'timed_out': True}
        events = events_from(logs[mode])
        record.update(wall_seconds=time.monotonic() - started, timeout_seconds=args.timeout,
                      log=str(logs[mode].resolve()), events=events)
        names = [event['event'] for event in events]
        if mode == 'control':
            record['confirmed'] = (record['returncode'] == 0 and 'sigwait_return' in names
                                   and 'observer_return' in names)
        else:
            wait = next((event for event in events if event['event'] == 'sigwait_enter'), {})
            record['confirmed'] = (record['timed_out']
                and 'receiver_unblocked' in names
                and 'pending_removed_before_return' in names
                and wait.get('actual_pending') == []
                and int(signal.SIGTERM) in wait.get('requested', [])
                and 'sigwait_return' not in names)
        result['cases'][mode] = record
        if not record['confirmed']:
            break
    after = hashlib.sha256(args.helper.read_bytes()).hexdigest()
    result['helper_unchanged'] = before == after
    result['race_confirmed'] = (result['helper_unchanged']
        and all(result['cases'].get(mode, {}).get('confirmed') for mode in ('control', 'race')))
    with receipt.open('x') as stream:
        stream.write(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, sort_keys=True), flush=True)
    return 0 if result['race_confirmed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
