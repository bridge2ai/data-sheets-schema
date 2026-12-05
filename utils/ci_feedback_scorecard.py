"""Measure feedback on D4D pull requests using the GitHub Actions run and job clocks.

Run locally after the rollout. Only timestamps, conclusions and run identities
are reported. Times start at workflow creation. Worker time includes every attempt
of this build workflow. The separate large-file check is outside this measure.
The scorecard uses the first qualifying runs created from --since through
the optional inclusive --until. Cancellations and pending runs are counted separately.
"""
import argparse
from collections import Counter, defaultdict
from datetime import datetime
import json
import re
from statistics import median
import subprocess
import time
from urllib.parse import urlencode


API = "repos/bridge2ai/data-sheets-schema/actions"
CLASSIFIER_JOB = "Classify pull request"
FEEDBACK_STEP = "Check playbook commands against the native policy"
REPORT_STEP = "Validate prose report"


def instant(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def elapsed(start, end):
    return round((instant(end) - instant(start)).total_seconds())


def pages(endpoint, key):
    separator = "&" if "?" in endpoint else "?"
    sizes = (100, 50, 25)
    for attempt, size in enumerate(sizes):
        url = f"{endpoint}{separator}per_page={size}"
        result = subprocess.run(["gh", "api", "--paginate", "--slurp", url],
                                text=True, capture_output=True)
        if result.returncode == 0:
            break
        # A smaller page size changes page boundaries. Discard any partial output
        # and restart this listing only, keeping prior complete run listings.
        statuses = re.findall(r"\bHTTP (\d{3})\b", result.stderr)
        if not statuses or statuses[-1] not in {"502", "503", "504"} or size == sizes[-1]:
            raise RuntimeError(f"GitHub list request failed: {result.stderr.strip() or result.returncode}")
        time.sleep(2 ** attempt)
    responses = json.loads(result.stdout)
    if not isinstance(responses, list) or not responses:
        raise ValueError("GitHub returned no listing pages.")
    rows = [row for page in responses for row in page[key]]
    if (any(page["total_count"] != len(rows) for page in responses)
            or len({row["id"] for row in rows}) != len(rows)):
        raise ValueError("GitHub returned an incomplete, duplicate or changing listing. Rerun with a narrower interval.")
    return rows


def sample(runs, count):
    ordered = sorted(runs, key=lambda run: (run["created_at"], run["id"]))
    selected = []
    other = Counter()
    for run in ordered:
        if run["status"] == "completed" and run["conclusion"] in {"success", "failure"}:
            selected.append(run)
            if len(selected) == count:
                break
        else:
            state = run["conclusion"] if run["status"] == "completed" else "pending"
            other[state] += 1
    return selected, dict(other), len(selected) == count and not other["pending"]


def attempt_profile(classifier, ran_full):
    """Describe this attempt, including full workers scheduled after a classifier failure."""
    report_result = None
    if classifier:
        report_result = next((step["conclusion"] for step in classifier.get("steps", [])
                              if step["name"] == REPORT_STEP), None)
    if ran_full:
        if classifier and classifier["conclusion"] not in {"success", "skipped"}:
            return "full-fallback"
        if report_result == "success":
            raise ValueError("Successful report-only validation and full workers ran in the same attempt.")
        return "full"
    return "report-only" if report_result in {"success", "failure"} else "unclassified"


def summarize(run, jobs):
    start = run["created_at"]
    focused = []
    classifiers = {}
    failures = []
    worker_seconds = 0
    aggregate = None
    ordinary_starts = defaultdict(list)
    final_worker_ends = []
    for job in jobs:
        if job["run_id"] != run["id"] or not 1 <= job["run_attempt"] <= run["run_attempt"]:
            raise ValueError("Jobs belong to a different run or attempt.")
        if job["status"] != "completed":
            raise ValueError("The selected run still has unfinished jobs.")
        if job["conclusion"] == "skipped":
            continue
        if job["run_attempt"] == run["run_attempt"]:
            if job["name"] == "test":
                aggregate = job
            elif job.get("runner_id"):
                final_worker_ends.append(job["completed_at"])
        if job["name"] == CLASSIFIER_JOB:
            classifiers[job["run_attempt"]] = job
        if job["name"].startswith("Python ") and job.get("runner_id"):
            ordinary_starts[job["run_attempt"]].append(job["started_at"])
        if job["conclusion"] in {"failure", "timed_out", "action_required"}:
            failures.append(job["completed_at"])
        # An unallocated cancelled job can have matching placeholder start and
        # creation timestamps. Count worker time only for an assigned runner.
        if job.get("runner_id"):
            worker_seconds += elapsed(job["started_at"], job["completed_at"])
        for step in job.get("steps", []):
            if step["conclusion"] not in {"success", "failure"}:
                continue
            if step["name"] in (FEEDBACK_STEP, REPORT_STEP) and step["conclusion"] == "success":
                focused.append(step["completed_at"])
    attempt_profiles = {attempt: attempt_profile(classifiers.get(attempt), attempt in ordinary_starts)
                        for attempt in range(1, run["run_attempt"] + 1)}
    observed = set(attempt_profiles.values()) - {"unclassified"}
    profile = "mixed-attempts" if len(observed) > 1 else next(iter(observed), "unclassified")
    first_worker = min((min(starts) for starts in ordinary_starts.values()), default=None)
    # A passing narrow check cannot announce a failure in a different job.
    if failures:
        feedback_at = min(failures)
    elif focused and run["conclusion"] == "success":
        feedback_at = min(focused)
    else:
        feedback_at = run["updated_at"]
    return {
        "run_id": run["id"], "attempt": run["run_attempt"], "head": run["head_sha"],
        "profile": profile, "attempt_profiles": attempt_profiles,
        "conclusion": run["conclusion"],
        "first_feedback_s": elapsed(start, feedback_at),
        "first_focused_pass_s": elapsed(start, min(focused)) if focused else None,
        "first_failure_s": elapsed(start, min(failures)) if failures else None,
        "verdict_s": elapsed(start, run["updated_at"]),
        "first_full_worker_s": elapsed(start, first_worker) if first_worker else None,
        "worker_hours": round(worker_seconds / 3600, 3),
        "aggregate_after_workers_s": elapsed(max(final_worker_ends), aggregate["started_at"])
        if aggregate and aggregate.get("runner_id") and final_worker_ends else None,
        "aggregate_queue_s": elapsed(aggregate["created_at"], aggregate["started_at"])
        if aggregate and aggregate.get("runner_id") else None,
    }


def medians(rows):
    groups = defaultdict(list)
    for row in rows:
        groups[row["profile"]].append(row)
    keys = ("first_feedback_s", "first_focused_pass_s", "first_failure_s", "verdict_s",
            "worker_hours", "aggregate_queue_s", "aggregate_after_workers_s", "first_full_worker_s")
    result = {}
    for profile, group in groups.items():
        result[profile] = {"runs": len(group)}
        for key in keys:
            values = [row[key] for row in group if row[key] is not None]
            result[profile][key] = median(values) if values else None
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--since", required=True, help="UTC rollout timestamp, such as 2026-12-01T12:00:00Z")
    parser.add_argument("--until", help="inclusive UTC upper bound for run creation to limit a historical search")
    parser.add_argument("--count", type=int, default=20, help="number of successful or failed builds")
    args = parser.parse_args()
    try:
        when = instant(args.since)
        if not args.since.endswith("Z") or when.tzinfo is None or args.count < 1:
            raise ValueError
        if args.until is not None and (not args.until.endswith("Z") or instant(args.until) < when):
            raise ValueError
    except (ValueError, TypeError):
        parser.error("Use UTC timestamps ending in Z, an upper bound at or after --since, and a positive sample size.")
    created = f"{args.since}..{args.until}" if args.until else f">={args.since}"
    query = urlencode({"event": "pull_request", "created": created})
    runs = pages(f"{API}/workflows/main.yaml/runs?{query}", "workflow_runs")
    selected, other, complete = sample(runs, args.count)
    rows = []
    for run in selected:
        jobs = []
        for attempt in range(1, run["run_attempt"] + 1):
            endpoint = f"{API}/runs/{run['id']}/attempts/{attempt}/jobs"
            batch = pages(endpoint, "jobs")
            if any(job["run_attempt"] != attempt for job in batch):
                raise ValueError("Jobs endpoint returned another attempt.")
            jobs.extend(batch)
        rows.append(summarize(run, jobs))
    print(json.dumps({"since": args.since, "until": args.until, "requested": args.count, "sample_complete": complete,
                      "other_runs_before_cutoff": other, "medians": medians(rows), "runs": rows}, indent=2))


if __name__ == "__main__":
    main()
