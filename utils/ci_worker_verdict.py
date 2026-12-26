"""Shadow the D4D build's test job from its upstream GitHub job rows.

Print one diagnostic observation. No GitHub check or native evidence is written.
Run from the project environment with python -m utils.ci_worker_verdict --help.
"""

import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import re

from data_sheets_schema import native_execution_registration_v2 as reg
from scripts.adhoc import pack_native_ci_routed_v1 as routed


REPOSITORY = "bridge2ai/data-sheets-schema"
WEB = f"https://github.com/{REPOSITORY}"
# Reviewed main.yaml Git blobs. New workflow bytes need a new pilot review.
LAYOUTS = {
    "b98ceddcde79016287b5eb074ad5542e133f61c6": "legacy",  # main before #6564
    "2b73bd0f67c9ffeb549566b425487c1557526463": "legacy",  # #6564
    "13c8ea1c4fa7f4a373629c681c8937db788d207f": "routed",  # #6581 canary
    "bec06cfe27f5287b077b43f1e7a0b178cb0caa97": "routed",  # #6570
    "efb766ec2514ed50df11f3999d4afa4235823ab8": "routed",  # #6586 first repair
    "ebf79d26605a28f1930cb624fe3ef3ccb8668f2c": "routed",  # #6586 reviewed head
}
PR_SKIPS = Counter(routed.PR_EVENT_SKIPPED_MAIN_JOBS)
REPORT_SKIPS = PR_SKIPS + Counter((
    "Python ${{ matrix.python-version }} / shard ${{ matrix.shard }}",
    "Python 3.12 / API case ${{ matrix.case }}", "Python 3.12 / SG2 case ${{ matrix.case }}",
    "Python 3.12 / native case ${{ matrix.case }}", "Python 3.12 / offline canary controls",
    "Python 3.12 / offline audit and finalization", "Python 3.12 / offline evaluation",
))


def validate_run(run):
    if not isinstance(run, dict) or not isinstance(run.get("repository"), dict):
        raise ValueError("Invalid GitHub run or repository object")
    head = run.get("head_sha")
    if (run["repository"].get("full_name") != REPOSITORY
            or run.get("path") != routed.MAIN_WORKFLOW
            or not isinstance(head, str) or not routed.HEX40_OR_64_RE.fullmatch(head)
            or not routed._positive_id(run.get("id")) or not routed._positive_id(run.get("run_attempt"))
            or run.get("url") != f"https://api.github.com/repos/{REPOSITORY}/actions/runs/{run['id']}"
            or run.get("html_url") != f"{WEB}/actions/runs/{run['id']}"):
        raise ValueError("Invalid build repository, workflow, run, attempt or head")
    reg.required_checks(run["event"])


def completed_clock(job):
    value = job.get("completed_at")
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", value):
        raise ValueError("Invalid UTC completion clock for " + job["name"])
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def check_sha(value):
    if not isinstance(value, str) or not routed.HEX40_OR_64_RE.fullmatch(value):
        raise ValueError("Expected a full Git commit identity")
    return value


def workflow_blob(revision):
    return reg._ci_git("rev-parse", "--verify", f"{revision}:{routed.MAIN_WORKFLOW}").decode().strip()


def workflow_inputs(run, tested_merge):
    """Identify the workflow without reading the aggregate, even after the PR ref moves."""
    head = run["head_sha"]
    if run["event"] != "pull_request":
        if tested_merge is not None:
            raise ValueError("--tested-merge is only valid for pull requests")
        return workflow_blob(head), None
    links = run.get("pull_requests")
    if not isinstance(links, list) or len(links) > 1:
        raise ValueError("Ambiguous PR association")
    base = None
    if links:
        pr = links[0]
        if not (isinstance(pr, dict) and isinstance(pr.get("head"), dict)
                and isinstance(pr.get("base"), dict) and routed._positive_id(pr.get("number"))):
            raise ValueError("Malformed pull request association")
        if pr["head"]["sha"] != head:
            raise ValueError("The PR association no longer identifies this run head")
        base = check_sha(pr["base"]["sha"])
    if tested_merge:
        parent = routed.tested_pr_base(reg, check_sha(tested_merge), head)
        if base and parent != base:
            raise ValueError("Tested merge base parent differs from the recorded PR association")
        return workflow_blob(tested_merge), parent
    if base is None:
        raise ValueError("Supply the independently preserved --tested-merge for this archived PR")
    # If one side retained the merge-base workflow, Git takes the other side.
    # A content merge requires the actual event merge commit.
    base_blob, head_blob = workflow_blob(base), workflow_blob(head)
    if base_blob == head_blob:
        return head_blob, base
    common = reg._ci_git("merge-base", "--all", base, head).decode().split()
    if len(common) == 1:
        original = workflow_blob(common[0])
        if base_blob == original:
            return head_blob, base
        if head_blob == original:
            return base_blob, base
    raise ValueError("Both sides changed the workflow; supply the independently preserved --tested-merge")


def unassigned(job):
    return ("runner_id" in job and (job["runner_id"] is None or
                                     type(job["runner_id"]) is int and job["runner_id"] == 0)
            and "runner_name" in job and job["runner_name"] in (None, "")
            and job.get("steps") == [])


def unassigned_skip(job):
    return job.get("status") == "completed" and job.get("conclusion") == "skipped" and unassigned(job)


def named_state(job):
    if job is None:
        return "absent"
    return job["conclusion"] if job["status"] == "completed" else job["status"]


def predict(run, workers, auxiliary, expected, layout, bounds):
    """No argument contains the test job. Withhold a verdict on partial evidence."""
    incomplete = "inconclusive" if run["status"] == "completed" else "pending"
    if run.get("conclusion") == "cancelled":
        return "not_applicable", "workflow cancelled"
    pull = run["event"] == "pull_request"
    classifier = next((j for j in auxiliary if j["name"] == routed.CLASSIFY), None)
    others = [j for j in auxiliary if j is not classifier]
    if layout == "routed" and classifier is None:
        return incomplete, "classifier absent"
    if classifier and classifier.get("status") != "completed":
        return incomplete, "classifier unfinished"
    if classifier and routed._step_completed(classifier, routed.REPORT_STEP, "success"):
        rows = others + list(workers.values())
        if (pull and named_state(classifier) == "success" and routed._positive_id(classifier.get("runner_id"))
                and routed._step_completed(classifier, routed.INSPECT_STEP, "success")
                and Counter(j["name"] for j in rows) == REPORT_SKIPS and all(map(unassigned_skip, rows))):
            return "not_applicable", "report-only route"
        return incomplete, "report-only roster or classifier evidence incomplete"
    if set(workers) != expected or any(j.get("status") != "completed" for j in workers.values()):
        return incomplete, "required workers missing or unfinished"
    skips = PR_SKIPS if pull else Counter()
    if Counter(j["name"] for j in others) != skips:
        return incomplete, "event-specific placeholder roster incomplete"
    if not all(map(unassigned_skip, others)):
        return "inconclusive", "unexpected event-specific job state"
    if any(j.get("conclusion") != "success" for j in workers.values()):
        return "fail", "a required worker did not succeed"
    if not all(routed._positive_id(j.get("runner_id")) and j.get("runner_name") for j in workers.values()):
        return "inconclusive", "successful worker lacks an assigned runner"
    if classifier:
        if named_state(classifier) == "skipped":
            if not unassigned_skip(classifier):
                return "inconclusive", "classifier skip lacks runner evidence"
            if pull and (bounds is None or not 1 < bounds[0] <= bounds[1]):
                return "inconclusive", "Git diff does not independently prove multiple changed files"
        elif named_state(classifier) != "success" or not pull:
            return "fail", "full route classifier had an unexpected outcome"
        elif not (routed._positive_id(classifier.get("runner_id"))
                  and routed._step_completed(classifier, routed.INSPECT_STEP, "success")
                  and routed._step_completed(classifier, routed.REPORT_STEP, "skipped")):
            return "inconclusive", "classifier did not establish the full route"
    return "pass", "all required build workers passed"


def assess(run, jobs, *, layout, change_bounds=None):
    validate_run(run)
    whole_run_cancelled = run.get("status") == "completed" and run.get("conclusion") == "cancelled"
    if layout not in {"legacy", "routed"} and not (layout is None and whole_run_cancelled):
        raise ValueError("Unreviewed workflow layout")
    expected = set(reg.required_checks(run["event"])) - {"test", "large-files"}
    workers = {}
    auxiliary = []
    aggregate = None
    ids = set()
    names = Counter()
    for job in jobs:
        if not isinstance(job, dict) or not isinstance(job.get("name"), str):
            raise ValueError("Invalid GitHub job row")
        routed._verify_raw_identity(run, job, run["head_sha"], WEB, ids)
        name = job["name"]
        names[name] += 1
        if names[name] > 1:
            # Two different native matrices can have the same unexpanded display name.
            same_name = [row for row in auxiliary if row["name"] == name] + [job]
            if not ((layout == "routed" or whole_run_cancelled) and run["event"] == "pull_request"
                    and names[name] <= REPORT_SKIPS[name] and all(unassigned(row) for row in same_name)
                    and all(named_state(row) in {"queued", "waiting", "pending", "skipped"} for row in same_name)):
                raise ValueError(f"Duplicate job name: {name}")
        if name == "test":
            aggregate = job
        elif name in expected:
            workers[name] = job
        elif (run["event"] == "pull_request" and name in PR_SKIPS
                or (layout == "routed" or whole_run_cancelled) and (name == routed.CLASSIFY or name in REPORT_SKIPS)):
            auxiliary.append(job)
        else:
            raise ValueError(f"Unexpected build job: {name}")
    verdict, reason = predict(run, workers, auxiliary, expected, layout, change_bounds)
    actual = named_state(aggregate)
    comparison = None
    if verdict in {"pass", "fail"} and aggregate and aggregate["status"] == "completed":
        comparison = "match" if (verdict, actual) in {("pass", "success"), ("fail", "failure")} else "mismatch"
    worker_time = None
    lead = None
    if verdict in {"pass", "fail"}:
        ready = max(completed_clock(j) for j in list(workers.values()) + auxiliary)
        worker_time = ready.strftime("%Y-%m-%dT%H:%M:%SZ")
        if aggregate and aggregate["status"] == "completed":
            finished = completed_clock(aggregate)
            if finished < ready:
                raise ValueError("Aggregate completion precedes upstream completion")
            lead = int((finished - ready).total_seconds())
    return {"run_id": run["id"], "attempt": run["run_attempt"], "head": run["head_sha"],
            "event": run["event"], "worker_verdict": verdict, "reason": reason,
            "expected_workers": len(expected), "successful_workers": sum(
                named_state(j) == "success" for j in workers.values()),
            "workers_complete_at": worker_time, "actual_gate": actual,
            "comparison": comparison, "seconds_before_gate_completion": lead}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--run", type=int, help="GitHub build run ID, latest attempt")
    inputs.add_argument("--snapshot", nargs=2, type=Path, metavar=("RUN_JSON", "JOBS_JSON"),
                        help="archived run and complete attempt-specific GitHub job pages")
    parser.add_argument("--tested-merge", help="independently preserved full PR event merge SHA")
    args = parser.parse_args(argv)
    try:
        if args.snapshot:
            run_path, jobs_path = args.snapshot
            run = json.loads(run_path.read_text(encoding="utf-8"))
            jobs = routed._parse_saved_jobs_json(jobs_path, "build")
        else:
            if not routed._positive_id(args.run):
                raise ValueError("Run ID must be positive")
            endpoint = f"repos/{REPOSITORY}/actions/runs/{args.run}"
            run = routed._gh_api_json(endpoint)
            validate_run(run)
            if run["id"] != args.run:
                raise ValueError("Run ID differs from the requested run")
            jobs = routed._fetch_paginated_jobs_live(REPOSITORY, run)
            after = routed._gh_api_json(endpoint)
            validate_run(after)
            fields = ("id", "run_attempt", "head_sha", "event", "status", "conclusion", "pull_requests")
            if any(run.get(key) != after.get(key) for key in fields):
                raise ValueError("Build changed while reading its jobs; repeat this observation")
        validate_run(run)
        # A superseded PR's association can already point at the replacement.
        # The run itself rules it out. No historical workflow inference is needed.
        blob = base = layout = None
        if run["status"] != "completed" or run.get("conclusion") != "cancelled":
            blob, base = workflow_inputs(run, args.tested_merge)
            layout = LAYOUTS.get(blob)
            if not layout:
                raise ValueError(f"Unreviewed main.yaml Git blob {blob}")
        bounds = None
        if base and any(isinstance(j, dict) and j.get("name") == routed.CLASSIFY
                        and unassigned_skip(j) for j in jobs):
            try:
                bounds = routed.changed_file_bounds(reg, base, run["head_sha"])
            except ValueError:
                pass  # Unavailable history or ambiguous merge bases cannot prove a direct full route.
        result = assess(run, jobs, layout=layout, change_bounds=bounds)
        result["input"] = "archive" if args.snapshot else "live"
        if args.run:
            result["observed_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        print(json.dumps({"mode": "shadow", "workflow_blob": blob, **result}, indent=2))
    except (KeyError, TypeError, ValueError, OSError) as exc:
        parser.exit(2, f"Shadow verdict unavailable: {exc}\n")


if __name__ == "__main__":
    main()
