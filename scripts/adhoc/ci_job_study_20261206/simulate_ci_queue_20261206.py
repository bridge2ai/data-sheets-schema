#!/usr/bin/env python3
"""Queue model of main.yaml runs on a 20-job concurrency pool (design study, 2026-12-06).

Purpose: estimate per-run verdict time (run creation to last job end) for the
current workflow and for candidate job-consolidation designs, replaying the
observed arrival pattern of 'Build and test data_sheets_schema' runs.
Inputs (same directory): runs_warmup_20261203_04.json, runs_20261204_06.json
(gh run list output), run_47543365475_jobs.json (PR reference) and
run_47537140679_jobs.json (push reference) (GitHub jobs API).
Output: JSON on stdout. Read-only; stdlib only; run with python3 -I -B.
Model: FIFO by (run creation, YAML job order); 20 slots; job runtime = the
reference run's measured job duration; no runner start latency; no other
repositories in the organisation; a cancelled run stops at its observed end.
Serves: CI job consolidation design study (option 2), 2026-12-06.
"""
import heapq, json, statistics, sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
SLOTS = 20

def ts(s):
    return datetime.fromisoformat(s.replace('Z', '+00:00')).timestamp() / 60.0

def kind(name):
    if '/ shard ' in name: return 'shard'
    if '/ API case ' in name: return 'api'
    if '/ SG2 case ' in name: return 'sg2'
    if 'native case native-public-' in name: return 'native_long'
    if 'native case native-' in name: return 'native'
    if 'offline' in name: return 'offline'
    if name.startswith('schema-examples'): return 'schema'
    if name == 'test': return 'test'
    return 'other'

def template(path):
    jobs = json.loads((HERE / path).read_text())
    out = []
    for j in jobs:
        if not j.get('runner_name') or not j.get('started_at') or not j.get('completed_at'):
            continue
        if j['name'] == 'test':
            continue
        total = ts(j['completed_at']) - ts(j['started_at'])
        work = None
        for s in j.get('steps') or []:
            if s['name'].startswith('Run the required') and s.get('started_at') and s.get('completed_at'):
                work = ts(s['completed_at']) - ts(s['started_at'])
        out.append({'name': j['name'], 'kind': kind(j['name']), 'minutes': total,
                    'work': work if work is not None else total})
    return out

def group_native(jobs, groups, overhead=None, kinds=('native',)):
    """LPT-pack per-case work into G grouped jobs (sequential pytest processes)."""
    keep = [j for j in jobs if j['kind'] not in kinds]
    cases = sorted((j for j in jobs if j['kind'] in kinds), key=lambda j: -j['work'])
    if overhead is None:
        overhead = statistics.median(j['minutes'] - j['work'] for j in cases)
    bins = [[0.0, i, []] for i in range(groups)]
    for c in cases:
        b = min(bins, key=lambda x: (x[0], x[1]))
        b[0] += c['work']; b[2].append(c['name'])
    grouped = [{'name': 'native group %d' % b[1], 'kind': 'native_group',
                'minutes': overhead + b[0], 'work': b[0], 'members': len(b[2])} for b in bins]
    return keep + grouped

def merge_small(jobs):
    """Fold API (4), SG2 (3) and offline (3) jobs into one sequential job each."""
    out = [j for j in jobs if j['kind'] not in ('api', 'sg2', 'offline')]
    for k in ('api', 'sg2', 'offline'):
        members = [j for j in jobs if j['kind'] == k]
        if members:
            over = statistics.median(j['minutes'] - j['work'] for j in members)
            out.append({'name': k + ' merged', 'kind': k + '_merged',
                        'minutes': over + sum(j['work'] for j in members), 'work': 0})
    return out

def drop(jobs, kinds):
    return [j for j in jobs if j['kind'] not in kinds]

def simulate(runs, cap=None):
    """runs: list of dict(id, created, end_cancel, jobs, event). Returns {id: finish}."""
    order = sorted(runs, key=lambda r: r['created'])
    queue = []  # (created, run_index, job_index)
    for ri, r in enumerate(order):
        for ji, j in enumerate(r['jobs']):
            queue.append((r['created'], ri, ji))
    queue.sort()
    t = 0.0
    running = []  # heap of (end, ri, ji)
    remaining = {ri: len(r['jobs']) for ri, r in enumerate(order)}
    last_end = {ri: r['created'] for ri, r in enumerate(order)}
    active_kind = {}
    pending = list(queue)
    cancelled = set()
    t = order[0]['created']
    while pending or running:
        # cancel runs whose cancel time has passed
        for ri, r in enumerate(order):
            if r.get('cancel') is not None and r['cancel'] <= t and ri not in cancelled:
                cancelled.add(ri)
                pending = [p for p in pending if p[1] != ri]
                newrun = []
                for e, a, b in running:
                    if a == ri:
                        last_end[ri] = max(last_end[ri], t)
                        active_kind[(a, order[a]['jobs'][b]['kind'])] -= 1
                    else:
                        newrun.append((e, a, b))
                running = newrun; heapq.heapify(running)
        # start jobs
        started = True
        while started and len(running) < SLOTS:
            started = False
            for idx, (c, ri, ji) in enumerate(pending):
                if c > t: break
                job = order[ri]['jobs'][ji]
                if cap and job['kind'] in cap.get(order[ri]['event'], {}):
                    if active_kind.get((ri, job['kind']), 0) >= cap[order[ri]['event']][job['kind']]:
                        continue
                pending.pop(idx)
                heapq.heappush(running, (t + job['minutes'], ri, ji))
                active_kind[(ri, job['kind'])] = active_kind.get((ri, job['kind']), 0) + 1
                started = True
                break
        # advance time
        nxt = []
        if running: nxt.append(running[0][0])
        future = [p[0] for p in pending if p[0] > t]
        if future: nxt.append(min(future))
        cancels = [r['cancel'] for ri, r in enumerate(order) if r.get('cancel') and r['cancel'] > t and ri not in cancelled]
        if cancels: nxt.append(min(cancels))
        if not nxt: break
        t = min(nxt)
        while running and running[0][0] <= t:
            e, ri, ji = heapq.heappop(running)
            active_kind[(ri, order[ri]['jobs'][ji]['kind'])] -= 1
            last_end[ri] = max(last_end[ri], e)
    return {order[ri]['id']: last_end[ri] + 0.1 for ri in range(len(order))}

def isolated(jobs, cap=None, event='pull_request'):
    r = [{'id': 'x', 'created': 0.0, 'jobs': jobs, 'event': event}]
    return simulate(r, cap)['x']

def selected(run_id, pct):
    """Deterministic pseudo-random selection of a PR arrival by its run id."""
    return (run_id % 100) < pct

def main():
    pr = template('run_47543365475_jobs.json')
    push = template('run_47537140679_jobs.json')
    runs = json.loads((HERE / 'runs_warmup_20261203_04.json').read_text()) + [
        r for r in json.loads((HERE / 'runs_20261204_06.json').read_text())
        if r.get('workflowName', 'Build and test data_sheets_schema').startswith('Build')]
    seen, arrivals = set(), []
    for r in runs:
        # Runs still queued when fetched have no end and are dropped. Run 47429864863
        # (jobs unreadable) is kept: it is replayed with the PR template like any PR.
        if r['databaseId'] in seen or r['status'] != 'completed':
            continue
        seen.add(r['databaseId'])
        created, end = ts(r['createdAt']), ts(r['updatedAt'])
        arrivals.append({'id': r['databaseId'], 'event': r['event'], 'created': created,
                         'observed_wall': end - created,
                         'cancel': end if r['conclusion'] == 'cancelled' else None})
    day = ts('2026-12-06T00:00:00Z')
    nightly = [ts('2026-12-04T06:00:00Z'), ts('2026-12-05T06:00:00Z')]
    nopr = drop(pr, ('native',))
    # name: (PR jobs, push jobs, cap, nightly, PR keeps native if selected %, PR also dispatches if selected %)
    designs = {
        'baseline': (pr, push, None, False, 0, 0),
        'A_group8': (group_native(pr, 8), group_native(push, 8), None, False, 0, 0),
        'A_group16': (group_native(pr, 16), group_native(push, 16), None, False, 0, 0),
        'C_group16_merge_small': (merge_small(group_native(pr, 16)), merge_small(group_native(push, 16)), None, False, 0, 0),
        'B_native_off_pr': (nopr, push, None, False, 0, 0),
        'B_native_off_pr_push_cap6': (nopr, push, {'push': {'native': 6}}, False, 0, 0),
        'B_native_off_pr_push_group16': (nopr, group_native(push, 16), None, False, 0, 0),
        'B2_native_nightly_only': (nopr, drop(push, ('native', 'native_long')), None, True, 0, 0),
        # 25 of the last 60 merged PRs touch a native-relevant path (native_pr_share_20261206.py): 42%.
        'B_path_filter_42pct': (nopr, push, None, False, 42, 0),
        # B where a share of PRs also starts a branch workflow_dispatch (push template:
        # 65 + 3 native cases) at PR creation, for pre-merge native evidence or a launch.
        'B_dispatch_10pct': (nopr, push, None, False, 0, 10),
        'B_dispatch_25pct': (nopr, push, None, False, 0, 25),
        'B_dispatch_42pct': (nopr, push, None, False, 0, 42),
        'B_dispatch_55pct': (nopr, push, None, False, 0, 55),
        'B_dispatch_70pct': (nopr, push, None, False, 0, 70),
        'B_dispatch_100pct': (nopr, push, None, False, 0, 100),
    }
    report = {'reference': {
        'pr_runner_minutes': round(sum(j['minutes'] for j in pr)),
        'push_runner_minutes': round(sum(j['minutes'] for j in push))},
        'arrivals': {'completed': len(arrivals), 'cancelled': sum(1 for a in arrivals if a['cancel'] is not None)},
        'designs': {}}
    for name, (prj, pushj, cap, nightly_on, keep_pct, dispatch_pct) in designs.items():
        runs_d = []
        dispatched = set()
        for a in arrivals:
            if a['event'] == 'pull_request':
                chosen = pr if keep_pct and selected(a['id'], keep_pct) else prj
            else:
                chosen = pushj
            runs_d.append(dict(a, jobs=[dict(j) for j in chosen]))
            # Only PR runs that were not superseded dispatch; a dispatch is never
            # cancelled (main.yaml:14-18 cancels superseded PR runs only).
            if (a['event'] == 'pull_request' and a['cancel'] is None and dispatch_pct
                    and selected(a['id'], dispatch_pct)):
                dispatched.add(a['id'])
                runs_d.append({'id': 'dispatch-%d' % a['id'], 'event': 'workflow_dispatch',
                               'created': a['created'], 'observed_wall': None,
                               'cancel': None, 'jobs': [dict(j) for j in push]})
        if nightly_on:
            for n in nightly:
                runs_d.append({'id': 'nightly-%d' % n, 'event': 'workflow_dispatch', 'created': n,
                               'observed_wall': None, 'cancel': None, 'jobs': [dict(j) for j in push]})
        fin = simulate(runs_d, cap)
        rows = [(a, fin[a['id']] - a['created']) for a in arrivals
                if a['cancel'] is None and ts('2026-12-04T12:00:00Z') <= a['created'] < day]
        prw = [w for a, w in rows if a['event'] == 'pull_request']
        pushw = [w for a, w in rows if a['event'] == 'push']
        # Native verdict for a PR that dispatched: the later of its PR run and its dispatch.
        natw = [max(fin[a['id']], fin['dispatch-%d' % a['id']]) - a['created'] for a, w in rows
                if a['event'] == 'pull_request' and a['id'] in dispatched]
        d = {'jobs_per_run': {'pull_request': len(prj) + 1, 'push': len(pushj) + 1},
             'runner_minutes_per_run': {'pull_request': round(sum(j['minutes'] for j in prj)),
                                        'push': round(sum(j['minutes'] for j in pushj))},
             'isolated_wall_minutes': {'pull_request': round(isolated(prj, cap, 'pull_request')),
                                       'push': round(isolated(pushj, cap, 'push'))},
             'replay_window': '2026-12-04T12:00Z..2026-12-06T00:00Z, completed non-cancelled runs',
             'replay_pr_verdict_minutes': {'n': len(prw), 'median': round(statistics.median(prw)) if prw else None,
                                           'max': round(max(prw)) if prw else None},
             'replay_push_verdict_minutes': {'n': len(pushw), 'median': round(statistics.median(pushw)) if pushw else None,
                                             'max': round(max(pushw)) if pushw else None}}
        if dispatch_pct:
            d['dispatches_started'] = len(dispatched)
            d['replay_pr_with_dispatch_native_verdict_minutes'] = {
                'n': len(natw), 'median': round(statistics.median(natw)) if natw else None,
                'max': round(max(natw)) if natw else None}
        if keep_pct:
            d['pr_runs_keeping_native'] = sum(1 for a in arrivals if a['event'] == 'pull_request' and selected(a['id'], keep_pct))
        if name == 'baseline':
            d['calibration'] = [{'id': a['id'], 'event': a['event'], 'observed': round(a['observed_wall']),
                                 'simulated': round(w)} for a, w in rows]
            d['calibration_mean_abs_error_minutes'] = round(statistics.mean(abs(a['observed_wall'] - w) for a, w in rows))
            d['observed_median'] = {'pull_request': round(statistics.median([a['observed_wall'] for a, w in rows if a['event'] == 'pull_request'])),
                                    'push': round(statistics.median([a['observed_wall'] for a, w in rows if a['event'] == 'push']))}
        report['designs'][name] = d
    cases = [j for j in push if j['kind'] == 'native']
    bins = [[0.0, i, []] for i in range(16)]
    for c in sorted(cases, key=lambda j: -j['work']):
        b = min(bins, key=lambda x: (x[0], x[1])); b[0] += c['work']; b[2].append(c['name'].split('native case ')[1])
    report['proposed_push_groups_16'] = [{'group': b[1] + 1, 'work_minutes': round(b[0], 1), 'lanes': b[2]} for b in bins]
    report['native_case_work_minutes'] = {'pull_request': round(sum(j['work'] for j in pr if j['kind'] == 'native')),
        'push': round(sum(j['work'] for j in push if j['kind'] == 'native')),
        'job_overhead_median_minutes': round(statistics.median(j['minutes'] - j['work'] for j in push if j['kind'] == 'native'), 2)}
    json.dump(report, sys.stdout, indent=1)

if __name__ == '__main__':
    main()
