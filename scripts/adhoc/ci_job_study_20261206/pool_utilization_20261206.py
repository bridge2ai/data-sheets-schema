#!/usr/bin/env python3
"""Runner-pool use by this repository's jobs, 2026-12-04 12:00 to 2026-12-06 03:00 UTC.

Purpose: measure how full the 20-job pool was (busy slots per minute, runner-minutes
per workflow) for the CI job consolidation design study (option 2), 2026-12-06.
Input: jobs_20261204_06.json in this directory (GitHub jobs API rows for every run in
the window; run 47429864863's jobs could not be fetched and are absent).
Output: JSON on stdout. Read-only; stdlib only; run with python3 -I -B.
Jobs are clipped to the window; a job counts only if a runner was assigned.
"""
import json, sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
W0 = datetime.fromisoformat('2026-12-04T12:00:00+00:00').timestamp()
W1 = datetime.fromisoformat('2026-12-06T03:00:00+00:00').timestamp()

def ts(s):
    return datetime.fromisoformat(s.replace('Z', '+00:00')).timestamp()

raw = json.loads((HERE / 'jobs_20261204_06.json').read_text())
rows = raw if isinstance(raw, list) else [j for v in raw.values() for j in v]
minutes = round((W1 - W0) / 60)
busy = [0.0] * minutes
per_workflow = defaultdict(float)
for j in rows:
    if not (j and j.get('started_at') and j.get('completed_at') and j.get('runner_name')):
        continue
    s, e = max(ts(j['started_at']), W0), min(ts(j['completed_at']), W1)
    if e <= s:
        continue
    per_workflow[j.get('workflow_name') or '?'] += (e - s) / 60
    m = int((s - W0) // 60)
    while m < minutes and W0 + m * 60 < e:
        lo, hi = max(s, W0 + m * 60), min(e, W0 + (m + 1) * 60)
        busy[m] += max(0.0, hi - lo) / 60
        m += 1
total = sum(busy)
json.dump({
    'window_minutes': minutes,
    'runner_minutes_total': round(total),
    'runner_minutes_by_workflow': {k: round(v) for k, v in sorted(per_workflow.items())},
    'mean_busy_slots': round(total / minutes, 1),
    'minutes_at_20_slots': sum(1 for b in busy if b >= 19.5),
    'minutes_at_13_to_19': sum(1 for b in busy if 12.5 <= b < 19.5),
    'minutes_at_12_or_fewer': sum(1 for b in busy if b < 12.5),
    'max_busy_slots': round(max(busy), 1),
}, sys.stdout, indent=1)
