#!/usr/bin/env python3
"""Budget check between projects of a release series, successor of 2026-11-25 (2026-12-09).

Successor of release_series_budget_20261125.py, which is kept as the record of what ran.
Differences, and nothing else:
  - the predecessor scaled its estimates from a finished CHORUS run of the series and
    answered stop without one, so a series over other projects (the 2026-12 data release,
    issue 6665) could never start its second run. This copy scales from every finished run
    (a result event that reports a cost and no error) of a project the relative table
    knows, through that table. When no such run exists, the finished runs of projects the
    table does not know scale it instead, each taken at the table's maximum, the weight
    an unknown project is estimated at before it has run (issue 6675); a measured run is
    still estimated at its own cost. With no finished run at all it still answers stop,
    so the canary must finish first;
  - spend counts every result event that reports a cost, is_error or not: a session that
    failed still spent (issue 6675). Only successful runs scale the estimate or stand for
    their project's cost, since an error result's cost is that of a partial run.
Known limits, inherited from the predecessor and not removed here (issue 6675):
  - two streams can both pass this check before either marks itself running (the stream
    writes "running <PROJECT>" to its state file only after the check answers start), so
    two projects can start against one projection; the check reads, and nothing locks;
  - a successful result event is enough to seed the estimate: a canary whose transcript
    ends in success scales the next start before its gates have been read, whether they
    then PASS or FAIL.

Purpose: before a replicate stream starts its next project, estimate how much of the
account's weekly Fable allowance the series has used and would use, from the finished
transcripts' own cost totals, and say whether the stream may start. No model call.

Calibration comes from the environment and is not kept in this file. For series
2026-11-25c the two values were constants here, taken from the owner's usage readings of
the account; they were removed from the published copy on 2026-11-25 at the owner's
decision (issue 6352), and the rest of the script is as it was run. The base reading
already contained the series' first run (the canary), whose cost was therefore not counted
again: name such a run in D4D_BUDGET_ALREADY_COUNTED.

Inputs:  --series LABEL-PREFIX --model M --condition C, the launch worktrees (each holds
         .temp/launch/transcripts/<label>_rep<N>/<PROJECT>.stream.jsonl), --state-dir with one
         stream_rep<N>.state file per stream ("running <PROJECT>" or "idle"), and
         --next PROJECT, the project the calling stream wants to start.
         Environment: D4D_BUDGET_BASE_PERCENT (allowance used at the base reading) and
         D4D_BUDGET_POINTS_PER_USD (allowance points per USD at list price), both required;
         D4D_BUDGET_ALREADY_COUNTED (optional, "REPLICATE:PROJECT").
Outputs: one line of JSON on stdout; exit 0 = may start, exit 3 = stop (also when the
         estimate cannot be made or the calibration is missing or not valid). The line holds estimates
         of the account's usage: remove them before publishing a log that contains it.
Serves:  the release-series rerun (PR 6325, issue 6324); this successor serves issue 6665.
Date: 2026-11-25; successor 2026-12-09.
"""
import argparse
import glob
import json
import math
import os
import sys

def calibration():
    """(base percent, points per USD, already-counted key or None) from the environment."""
    base = float(os.environ["D4D_BUDGET_BASE_PERCENT"])
    points = float(os.environ["D4D_BUDGET_POINTS_PER_USD"])
    if not (base >= 0 and points > 0):      # also refuses nan; a ratio of zero or less would always answer start
        raise ValueError("base percent must be 0 or more and points per USD above 0")
    counted = os.environ.get("D4D_BUDGET_ALREADY_COUNTED", "")
    key = None
    if counted:
        replicate, separator, project = counted.partition(":")
        if not (separator and replicate.isdigit() and project and ":" not in project):
            raise ValueError("D4D_BUDGET_ALREADY_COUNTED must be REPLICATE:PROJECT, replicate a number")
        key = (replicate, project)
    return base, points, key


# Session minutes of the 2026-11-22b series relative to CHORUS, used until a project has a
# measured cost in this series.
RELATIVE = {"CHORUS": 1.0, "AI_READI": 2.4, "CM4AI": 1.8, "VOICE": 1.6, "VOICE_PEDIATRIC": 1.4}
LIMIT_PERCENT = 90.0


def result_cost(path):
    """(cost, is_error) of the transcript's last result event that reports a cost, or None.

    An error result counts: it reports what the session spent (issue 6675).
    """
    found = None
    try:
        with open(path, encoding="utf-8") as stream:
            for line in stream:
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                if isinstance(event, dict) and event.get("type") == "result":
                    value = event.get("total_cost_usd")
                    if (isinstance(value, (int, float)) and not isinstance(value, bool)
                            and math.isfinite(value) and value >= 0):
                        found = (float(value), bool(event.get("is_error")))
    except OSError:
        return None
    return found


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--series", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--condition", default="generic_v9")
    parser.add_argument("--state-dir", required=True)
    parser.add_argument("--next", required=True, dest="next_project")
    parser.add_argument("--rep", required=True)
    parser.add_argument("worktrees", nargs="+")
    args = parser.parse_args()
    try:
        BASE_PERCENT, POINTS_PER_USD, ALREADY_COUNTED = calibration()
    except KeyError as exc:
        print(json.dumps({"decision": "stop", "reason": "calibration not given: %s" % exc.args[0]}))
        return 3
    except ValueError:      # the values are not echoed: this line goes into the stream log
        print(json.dumps({"decision": "stop", "reason": "calibration not valid"}))
        return 3
    stem = "%s_%s-claudecode-%s_rep" % (args.series, args.model, args.condition.replace("_", "-"))
    costs = {}       # (rep, project) -> (cost, is_error)
    for tree in args.worktrees:
        for path in glob.glob(os.path.join(tree, ".temp/launch/transcripts", stem + "*", "*.stream.jsonl")):
            rep = os.path.basename(os.path.dirname(path))[len(stem):]
            project = os.path.basename(path)[:-len(".stream.jsonl")]
            found = result_cost(path)
            if found is not None:
                costs[(rep, project)] = found
    # Every reported cost is spend, an error result's included (issue 6675).
    spent = sum(cost for key, (cost, _) in costs.items() if key != ALREADY_COUNTED)
    errors = sum(1 for (_, error) in costs.values() if error)
    finished = {key: cost for key, (cost, error) in costs.items() if not error}
    by_project = {}
    for (rep, project), cost in finished.items():
        by_project.setdefault(project, []).append(cost)
    # One CHORUS-equivalent unit per finished run of a project the table knows, averaged; with
    # none, per finished run of a project it does not know, taken at the table's maximum.
    TABLE_MAX = max(RELATIVE.values())
    units = [cost / RELATIVE[project] for (rep, project), cost in finished.items() if project in RELATIVE]
    scaled_from = "projects the relative table knows"
    if not units:
        units = [cost / TABLE_MAX for cost in finished.values()]
        scaled_from = "projects the relative table does not know, each at the table maximum"
    if not units:
        print(json.dumps({"decision": "stop", "reason": "no finished run to scale from",
                          "error_runs_in_spend": errors}))
        return 3
    unit = sum(units) / len(units)

    def estimate(project):
        measured = by_project.get(project)
        if measured:
            return max(measured)          # the dearer of what was seen
        return unit * RELATIVE.get(project, TABLE_MAX)

    in_flight = []
    for path in sorted(glob.glob(os.path.join(args.state_dir, "stream_rep*.state"))):
        rep = os.path.basename(path)[len("stream_rep"):-len(".state")]
        try:
            words = open(path, encoding="utf-8").read().split()
        except OSError:
            words = []
        if rep != args.rep and len(words) == 2 and words[0] == "running" and (rep, words[1]) not in costs:
            in_flight.append(words[1])
    now = BASE_PERCENT + spent * POINTS_PER_USD
    ahead = (estimate(args.next_project) + sum(estimate(project) for project in in_flight)) * POINTS_PER_USD
    projected = now + ahead
    decision = "start" if projected <= LIMIT_PERCENT else "stop"
    print(json.dumps({"decision": decision, "next": args.next_project, "rep": args.rep,
                      "finished_runs": len(finished), "error_runs_in_spend": errors,
                      "scaled_from": scaled_from, "spent_usd_beyond_base": round(spent, 2),
                      "fable_week_percent_now_estimate": round(now, 1),
                      "in_flight_elsewhere": in_flight,
                      "fable_week_percent_if_started_estimate": round(projected, 1),
                      "limit_percent": LIMIT_PERCENT}, sort_keys=True))
    return 0 if decision == "start" else 3


if __name__ == "__main__":
    sys.exit(main())
