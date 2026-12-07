#!/usr/bin/env python3
"""Per-group job durations and job counts for two reference runs of main.yaml.

Purpose: the inventory table of the CI job consolidation design study (option 2),
2026-12-06: min / median / max / sum of job wall minutes per job group.
Inputs (this directory): run_47543365475_jobs.json (pull_request) and
run_47537140679_jobs.json (push), GitHub jobs API rows.
Output: JSON on stdout. Read-only; stdlib only; run with python3 -I -B.
"""
import json, statistics, sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
GROUPS = [('shard', '/ shard '), ('api', '/ API case '), ('sg2', '/ SG2 case '),
          ('native_failure', 'native case native-failure-'), ('native_capacity', 'native case native-capacity-'),
          ('native_retention', 'native case native-retention-'), ('native_long', 'native case native-public-'),
          ('offline_canary', 'offline canary'), ('offline_audit', 'offline audit'),
          ('offline_evaluation', 'offline evaluation'), ('schema_examples', 'schema-examples'), ('test', None)]

def minutes(j):
    f = lambda s: datetime.fromisoformat(s.replace('Z', '+00:00')).timestamp()
    return (f(j['completed_at']) - f(j['started_at'])) / 60

def summarise(path):
    jobs = json.loads((HERE / path).read_text())
    ran = [j for j in jobs if j.get('runner_name') and j.get('started_at') and j.get('completed_at')
           and j.get('conclusion') != 'skipped']
    out = {'listed_jobs': len(jobs), 'jobs_with_runner': len(ran),
           'skipped': sorted(j['name'] for j in jobs if j.get('conclusion') == 'skipped'), 'groups': {}}
    for name, needle in GROUPS:
        d = sorted(minutes(j) for j in ran if (j['name'] == 'test' if needle is None else needle in j['name']))
        if d:
            out['groups'][name] = {'n': len(d), 'min': round(d[0], 1), 'median': round(statistics.median(d), 1),
                                   'max': round(d[-1], 1), 'sum': round(sum(d))}
    out['runner_minutes_total'] = round(sum(minutes(j) for j in ran))
    return out

json.dump({'pull_request_47543365475': summarise('run_47543365475_jobs.json'),
           'push_47537140679': summarise('run_47537140679_jobs.json')}, sys.stdout, indent=1)
