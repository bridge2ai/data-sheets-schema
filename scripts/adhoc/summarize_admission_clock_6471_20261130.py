#!/usr/bin/env python3
"""Issue 6471, 2026-11-30: summarize durable admission-clock observations.

Inputs: --trace JSONL and --receipt parent-runner JSON from the same invocation.
Output: exclusive-create --output JSON with identities, counts and time deltas.
This reads evidence only; it runs no tests and makes no production-pass claim.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path


def require(condition, message):
    if not condition:
        raise ValueError(message)


def option_values(command, flag):
    values = []
    for index, item in enumerate(command):
        if item == flag:
            require(index + 1 < len(command), 'missing command value for ' + flag)
            values.append(command[index + 1])
        elif item.startswith(flag + '='):
            values.append(item[len(flag) + 1:])
    return values


def node_identity(node, cwd):
    path, separator, selection = node.partition('::')
    require(separator and path.endswith('.py'), 'expected explicit pytest node ID')
    return str((cwd / path).resolve()), selection


def summarize(trace_path, receipt_path):
    trace_raw, receipt_raw = trace_path.read_bytes(), receipt_path.read_bytes()
    receipt = json.loads(receipt_raw)
    command, cwd = receipt['command'], Path(receipt['cwd'])
    require(cwd.is_absolute() and isinstance(command, list)
            and all(isinstance(arg, str) for arg in command), 'invalid parent command/cwd')
    selected = option_values(command, '--admission-clock-trace')
    require(len(selected) == 1 and (cwd / selected[0]).resolve() == trace_path.resolve(),
            'receipt command does not select this trace path')
    rows = [json.loads(line) for line in trace_raw.splitlines() if line.strip()]
    require(rows and all(isinstance(row, dict) and isinstance(row.get('event'), str)
                        and type(row.get('elapsed_ns')) is int for row in rows),
            'trace must contain timestamped JSON objects')
    starts = [row for row in rows if row['event'] == 'test_start']
    require(len(starts) == 1, 'trace must contain exactly one test_start')
    start = starts[0]
    node = node_identity(start['nodeid'], cwd)
    commands = [arg for arg in command if '::' in arg and arg.split('::', 1)[0].endswith('.py')]
    require(len(commands) == 1 and node_identity(commands[0], cwd) == node,
            'trace node ID differs from the receipt command')
    require(all(row['elapsed_ns'] >= start['elapsed_ns'] for row in rows),
            'trace contains an event before its test_start')
    counts = Counter(row['event'] for row in rows)
    require(counts['summary'] <= 1 and counts['test_outcome'] <= 1,
            'trace contains multiple test outcomes/summaries')
    summaries = [row for row in rows if row['event'] == 'summary']
    summary = summaries[0] if summaries else None
    reported_counts = summary.get('counts', {}) if summary else None
    if reported_counts is not None:
        require(isinstance(reported_counts, dict)
                and all(type(value) is int and value >= 0 for value in reported_counts.values()),
                'invalid summary counts')
    internal_counters = {'check_calls', '_alarm_calls', 'clock_samples'}
    omissions = {name: value - counts[name] for name, value in (reported_counts or {}).items()
                 if name not in internal_counters and value > counts[name]}
    cap_risk = len(rows) >= 2000 or bool(omissions)

    predicates = {
        'armed_yield': lambda row: row['event'] == 'armed_yield',
        'verify_call': lambda row: row['event'] == 'verify_call',
        'nonzero_advance': lambda row: row['event'] == 'injected_advance'
            and type(row.get('advance_ns')) is int and row['advance_ns'] != 0,
        'fifo_preopen': lambda row: row['event'] == 'fifo_entry',
        'watchdog_writer_opened': lambda row: row['event'] == 'watchdog_writer_opened',
        'AdmissionExpired': lambda row: row['event'] == 'exception'
            and row.get('exception') == 'AdmissionExpired',
        'Failed': lambda row: row['event'] == 'exception' and row.get('exception') == 'Failed',
    }
    first = {}
    for name, predicate in predicates.items():
        matches = [row for row in rows if predicate(row)]
        first[name] = ((min(row['elapsed_ns'] for row in matches) - start['elapsed_ns']) / 10**9
                       if matches else None)

    def delta(before, after):
        return None if first[before] is None or first[after] is None else first[after] - first[before]

    identities = [{key: row.get(key) for key in (
        'retained_module_id', 'ambient_module_id', 'modules_identical',
        'globals_are_retained_module', 'timer_factories_identical',
        'actual_timer_factory', 'ambient_timer_factory')}
        for row in rows if row['event'] == 'transport_identity']
    timers = {}
    for row in rows:
        snapshots = ([row['timer']] if isinstance(row.get('timer'), dict) else [])
        snapshots += row.get('timers', [])
        for timer in snapshots:
            timers[timer['id']] = (timer, row['event'])
    final_timers = []
    for identity, (timer, event) in sorted(timers.items()):
        start_ns, deadline, sample = (timer.get(key) for key in
                                     ('start_ns', 'deadline_ns', 'last_observed_clock_ns'))
        bound = (deadline - start_ns) / 10**9 if type(deadline) is int and type(start_ns) is int else None
        remaining = deadline - sample if type(deadline) is int and type(sample) is int else None
        final_timers.append({'id': identity, 'snapshot_source_event': event,
            'terminal_summary_snapshot': event == 'summary', 'bound_seconds': bound,
            'start_ns': start_ns, 'deadline_ns': deadline, 'last_observed_clock_ns': sample,
            'deadline_remaining_at_last_sample_ns': remaining,
            'deadline_remaining_at_last_sample_seconds': None if remaining is None else remaining / 10**9,
            'fired': timer.get('fired'), 'closing': timer.get('closing'), 'clock': timer.get('clock')})
    warnings = []
    if not summary:
        warnings.append('No terminal summary: observations and counts may be incomplete.')
    if cap_risk:
        warnings.append('Trace row-cap risk: missing events cannot establish that they did not happen.')
    outcomes = [row for row in rows if row['event'] == 'test_outcome']
    return {
        'trace_path': str(trace_path.resolve()), 'receipt_path': str(receipt_path.resolve()),
        'trace_sha256': hashlib.sha256(trace_raw).hexdigest(),
        'receipt_sha256': hashlib.sha256(receipt_raw).hexdigest(),
        'summarizer_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        'command_binding_verified': True, 'nodeid': start['nodeid'],
        'source_commit': receipt.get('source_commit'),
        'parent_result': {key: receipt.get(key) for key in
            ('returncode', 'timed_out', 'timeout_seconds', 'wall_seconds', 'junit', 'passed')},
        'trace_status': 'complete' if summary and outcomes else 'incomplete_or_pending',
        'test_outcome_exception': outcomes[0].get('exception') if outcomes else None,
        'transport_observed': bool(identities), 'transport_identities': identities,
        'recorded_row_count': len(rows), 'recorded_event_counts': dict(counts),
        'summary_record_count': counts['summary'], 'summary_reported_counts': reported_counts,
        'constructor_calls': (reported_counts or counts).get('timer_constructor', 0),
        'injected_factory_calls': (reported_counts or counts).get('injected_timer_factory_call', 0),
        'counts_complete': bool(summary) and not cap_risk,
        'first_event_seconds_from_test_start': first,
        'missing_events': [name for name, seconds in first.items() if seconds is None],
        'deltas_seconds': {'armed_to_advance': delta('armed_yield', 'nonzero_advance'),
            'fifo_preopen_to_watchdog_open': delta('fifo_preopen', 'watchdog_writer_opened'),
            'fifo_preopen_to_first_AdmissionExpired': delta('fifo_preopen', 'AdmissionExpired')},
        'timer_snapshots': final_timers,
        'observed_1500_second_bound': (all(timer['bound_seconds'] == 1500 for timer in final_timers)
                                       if final_timers else None),
        'row_cap_risk': cap_risk, 'summary_counts_exceeding_recorded_events': omissions,
        'warnings': warnings,
        'limitations': ['fifo_preopen is a line-trace event before os.open, not proof of kernel blocking.',
            'Tracing adds overhead; parent wall time is instrumented runtime.',
            'Missing events are unobserved, not proof of absence; no production pass is inferred.'],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--trace', required=True, type=Path)
    parser.add_argument('--receipt', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    result = summarize(args.trace, args.receipt)
    with args.output.open('x', encoding='utf-8') as stream:
        json.dump(result, stream, indent=2, sort_keys=True)
        stream.write('\n')
    print('Saved ' + str(args.output.resolve()))


if __name__ == '__main__':
    main()
