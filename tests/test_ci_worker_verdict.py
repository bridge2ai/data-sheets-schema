"""The worker forecast must be independent of the real aggregate's outcome."""

import json

import pytest

from data_sheets_schema.native_execution_registration_v2 import required_checks
from tests.test_native_execution_ci_v2 import local_ci_git
from utils import ci_worker_verdict as shadow
from utils.ci_worker_verdict import assess


PROJECT = "bridge2ai/data-sheets-schema"
WEB = f"https://github.com/{PROJECT}"
API = f"https://api.github.com/repos/{PROJECT}"
HEAD = "a" * 40
CREATED = "2026-12-05T10:00:00Z"
STARTED = "2026-12-05T10:10:00Z"
FINISHED = "2026-12-05T10:20:00Z"
CLASSIFIER = "Classify pull request"
INSPECT = "Inspect the PR diff using the base revision's classifier"
REPORT = "Validate prose report"
AGGREGATE_STEP = "Require every applicable job to pass"
NATIVE_MATRIX = "Python 3.12 / native case ${{ matrix.case }}"
PR_SKIPS = ("schema-examples", NATIVE_MATRIX)
REPORT_SKIPS = (
    "schema-examples", NATIVE_MATRIX, NATIVE_MATRIX,
    "Python 3.12 / offline audit and finalization", "Python 3.12 / offline canary controls",
    "Python 3.12 / offline evaluation", "Python 3.12 / SG2 case ${{ matrix.case }}",
    "Python 3.12 / API case ${{ matrix.case }}",
    "Python ${{ matrix.python-version }} / shard ${{ matrix.shard }}",
)


def workflow(event="pull_request", attempt=1):
    run_url = "/actions/runs/55"
    return {
        "id": 55, "run_attempt": attempt, "name": "Build and test data_sheets_schema",
        "path": ".github/workflows/main.yaml", "url": API + run_url, "html_url": WEB + run_url,
        "head_sha": HEAD, "event": event, "status": "in_progress", "conclusion": None,
        "repository": {"full_name": PROJECT}, "created_at": CREATED, "run_started_at": CREATED,
        "updated_at": FINISHED, "head_branch": "topic" if event == "pull_request" else "main",
        "pull_requests": [{"number": 99, "head": {"sha": HEAD}, "base": {"sha": "c" * 40}}]
        if event == "pull_request" else [],
    }


def job(run, name, identifier, result="success", steps=None):
    active = result in ("queued", "in_progress")
    assigned = result not in ("queued", "skipped")
    if steps is None:
        steps = [("Set up job", "success"), ("Run tests", result)] if assigned else []
    return {
        "id": identifier, "name": name, "run_id": run["id"], "run_attempt": run["run_attempt"],
        "head_sha": run["head_sha"], "workflow_name": run["name"], "run_url": run["url"],
        "html_url": f"{run['html_url']}/job/{identifier}", "url": f"{API}/actions/jobs/{identifier}",
        "status": result if active else "completed", "conclusion": None if active else result,
        "runner_id": identifier + 500 if assigned else None,
        "runner_name": f"GitHub Actions {identifier + 500}" if assigned else None,
        "created_at": CREATED, "started_at": STARTED if assigned else CREATED,
        "completed_at": None if active else FINISHED,
        "steps": [
            {"name": title, "number": n, "status": "in_progress" if outcome == "in_progress" else "completed",
             "conclusion": None if outcome == "in_progress" else outcome,
             "started_at": STARTED, "completed_at": None if outcome == "in_progress" else FINISHED}
            for n, (title, outcome) in enumerate(steps, 1)
        ],
    }


def full_workers(run, layout="routed", classifier="skipped"):
    names = [name for name in required_checks(run["event"]) if name not in {"test", "large-files"}]
    jobs = [job(run, name, index) for index, name in enumerate(names, 100)]
    if run["event"] == "pull_request":
        jobs.extend(job(run, name, index, "skipped") for index, name in enumerate(PR_SKIPS, 400))
    if layout == "routed":
        steps = [(INSPECT, "success"), (REPORT, "skipped")] if classifier == "success" else []
        jobs.append(job(run, CLASSIFIER, 500, classifier, steps))
    return jobs


def aggregate(run, result):
    steps = [] if result in ("queued", "skipped") else [(AGGREGATE_STEP, result)]
    return job(run, "test", 600, result, steps)


def test_workers_can_report_before_the_aggregate_exists():
    run = workflow()
    result = assess(run, full_workers(run), layout="routed", change_bounds=(2, 2))
    assert result["worker_verdict"] == "pass"
    assert result["actual_gate"] == "absent"
    assert result["comparison"] is None


@pytest.mark.parametrize(("gate", "comparison"), [
    ("queued", None), ("in_progress", None), ("success", "match"), ("failure", "mismatch"),
])
def test_changing_only_the_aggregate_does_not_change_the_forecast(gate, comparison):
    run = workflow()
    jobs = full_workers(run) + [aggregate(run, gate)]
    if gate in ("success", "failure"):
        run.update(status="completed", conclusion=gate)
    result = assess(run, jobs, layout="routed", change_bounds=(2, 2))
    assert result["worker_verdict"] == "pass"
    assert result["actual_gate"] == gate
    assert result["comparison"] == comparison


@pytest.mark.parametrize("layout", ["routed", "legacy"])
@pytest.mark.parametrize("event", ["pull_request", "push", "workflow_dispatch"])
def test_complete_event_specific_roster(layout, event):
    run = workflow(event)
    jobs = full_workers(run, layout, classifier="success" if event == "pull_request" else "skipped")
    assert assess(run, jobs, layout=layout)["worker_verdict"] == "pass"


@pytest.mark.parametrize("bounds", [None, (1, 1), (1, 2)])
def test_skipped_pr_classifier_needs_independent_multifile_proof(bounds):
    run = workflow()
    jobs = full_workers(run) + [aggregate(run, "success")]
    result = assess(run, jobs, layout="routed", change_bounds=bounds)
    assert result["worker_verdict"] == "inconclusive"
    assert result["comparison"] is None


@pytest.mark.parametrize("unfinished", ["missing", "queued", "in_progress"])
def test_unfinished_required_job_is_pending(unfinished):
    run = workflow()
    jobs = full_workers(run)
    first = jobs.pop(0)
    if unfinished != "missing":
        jobs.append(job(run, first["name"], first["id"], unfinished))
    result = assess(run, jobs, layout="routed", change_bounds=(2, 2))
    assert result["worker_verdict"] == "pending"
    assert result["comparison"] is None


@pytest.mark.parametrize("result", ["failure", "skipped", "cancelled", "timed_out"])
def test_a_terminal_unsuccessful_required_worker_fails_the_forecast(result):
    run = workflow()
    jobs = full_workers(run)
    first = jobs[0]
    jobs[0] = job(run, first["name"], first["id"], result)
    verdict = assess(run, jobs, layout="routed", change_bounds=(2, 2))
    assert verdict["worker_verdict"] == "fail"


def test_a_cancelled_workflow_does_not_predict_a_test_failure():
    run = workflow()
    run.update(status="completed", conclusion="cancelled")
    jobs = full_workers(run)
    first = jobs[0]
    jobs[0] = job(run, first["name"], first["id"], "cancelled")
    result = assess(run, jobs, layout="routed", change_bounds=(2, 2))
    assert result["worker_verdict"] == "not_applicable"
    assert result["comparison"] is None


def test_report_only_attempt_with_unexpanded_matrices_has_no_full_worker_verdict():
    run = workflow()
    run.update(status="completed", conclusion="success")
    jobs = [job(run, name, n, "skipped") for n, name in enumerate(REPORT_SKIPS, 100)]
    jobs.append(job(run, CLASSIFIER, 500, "success", [(INSPECT, "success"), (REPORT, "success")]))
    jobs.append(aggregate(run, "skipped"))
    result = assess(run, jobs, layout="routed")
    assert result["worker_verdict"] == "not_applicable"
    assert result["actual_gate"] == "skipped"
    assert result["comparison"] is None


def test_successful_aggregate_cannot_fill_a_partial_reruns_missing_workers():
    run = workflow(attempt=2)
    run.update(status="completed", conclusion="success")
    jobs = full_workers(run, layout="legacy")[:1] + [aggregate(run, "success")]
    result = assess(run, jobs, layout="legacy")
    assert result["worker_verdict"] == "inconclusive"
    assert result["comparison"] is None

@pytest.mark.parametrize("field,value", [
    ("head_sha", "b" * 40), ("run_id", 57), ("run_attempt", 2),
    ("run_url", f"{API}/actions/runs/57"), ("workflow_name", "another workflow"),
    ("html_url", f"{WEB}/actions/runs/55/job/102"),
])
def test_rejects_a_job_bound_to_the_wrong_identity(field, value):
    run = workflow()
    jobs = full_workers(run)
    jobs[0][field] = value
    with pytest.raises(ValueError):
        assess(run, jobs, layout="routed", change_bounds=(2, 2))


@pytest.mark.parametrize("kind", ["duplicate_id", "duplicate_name", "unexpected"])
def test_extra_job_rows_cannot_substitute_for_the_checked_roster(kind):
    run = workflow()
    jobs = full_workers(run)
    if kind == "duplicate_id":
        jobs.append(jobs[0].copy())
    else:
        name = jobs[0]["name"] if kind == "duplicate_name" else "unexpected job"
        jobs.append(job(run, name, 650))
    with pytest.raises(ValueError):
        assess(run, jobs, layout="routed", change_bounds=(2, 2))


def test_failed_classifier_on_a_full_run_fails_its_worker_verdict():
    run = workflow()
    jobs = full_workers(run, classifier="failure")
    result = assess(run, jobs, layout="routed")
    assert result["worker_verdict"] == "fail"


def test_legacy_pr_cannot_succeed_without_the_required_schema_skip():
    run = workflow()
    run.update(status="completed", conclusion="success")
    jobs = [row for row in full_workers(run, layout="legacy") if row["name"] != "schema-examples"]
    jobs.append(aggregate(run, "success"))
    result = assess(run, jobs, layout="legacy")
    assert result["worker_verdict"] == "inconclusive"
    assert result["comparison"] is None

def test_individual_failure_and_failed_aggregate_agree():
    run = workflow()
    run.update(status="completed", conclusion="failure")
    jobs = full_workers(run, layout="legacy")
    first = jobs[0]
    jobs[0] = job(run, first["name"], first["id"], "failure")
    jobs.append(aggregate(run, "failure"))
    result = assess(run, jobs, layout="legacy")
    assert result["worker_verdict"] == "fail"
    assert result["actual_gate"] == "failure"
    assert result["comparison"] == "match"


def test_mixed_attempts_cannot_be_combined_into_a_complete_forecast():
    run = workflow(attempt=2)
    jobs = full_workers(run, layout="legacy")
    jobs[0]["run_attempt"] = 1
    with pytest.raises(ValueError):
        assess(run, jobs, layout="legacy")


@pytest.fixture
def snapshot_case(tmp_path, local_ci_git, monkeypatch):
    root, git = local_ci_git["root"], local_ci_git["git"]
    for filename in ("one.txt", "two.txt"):
        (root / filename).write_text("change\n")
    git("add", "--", "one.txt", "two.txt")
    git("commit", "-qm", "Two changed paths")
    head = git("rev-parse", "HEAD")
    base = local_ci_git["base"]
    merge = git("commit-tree", head + "^{tree}", "-p", base, "-p", head, "-m", "PR event merge")
    blob = git("rev-parse", merge + ":.github/workflows/main.yaml")
    monkeypatch.setattr(shadow.reg.authority, "ROOT", root)
    monkeypatch.setattr(shadow, "LAYOUTS", {blob: "routed"})
    run = workflow()
    run["head_sha"] = head
    run["pull_requests"] = [{"number": 99, "head": {"sha": head}, "base": {"sha": base}}]
    jobs = full_workers(run)
    run_path, jobs_path = tmp_path / "run.json", tmp_path / "jobs.json"
    run_path.write_text(json.dumps(run))
    jobs_path.write_text(json.dumps({"total_count": len(jobs), "jobs": jobs}))
    return run, run_path, jobs_path, merge, blob


@pytest.mark.parametrize("archived", [False, True])
def test_snapshot_cli_uses_event_revisions_after_checkout_moves(
    archived, snapshot_case, local_ci_git, capsys,
):
    run, run_path, jobs_path, merge, blob = snapshot_case
    workflow_path = local_ci_git["root"] / ".github/workflows/main.yaml"
    workflow_path.write_text("name: unrelated\n")
    git = local_ci_git["git"]
    git("add", "--", ".github/workflows/main.yaml")
    git("commit", "-qm", "Subsequent workflow revision")
    args = ["--snapshot", str(run_path), str(jobs_path)]
    if archived:
        run["pull_requests"] = []
        run_path.write_text(json.dumps(run))
        args.extend(["--tested-merge", merge])
    shadow.main(args)
    result = json.loads(capsys.readouterr().out)
    assert (result["workflow_blob"], result["worker_verdict"], result["actual_gate"]) == (
        blob, "pass", "absent",
    )


def test_snapshot_cli_refuses_tested_merge_with_a_different_base(
    snapshot_case, local_ci_git, capsys,
):
    run, run_path, jobs_path, _, _ = snapshot_case
    head = run["head_sha"]
    git = local_ci_git["git"]
    wrong_merge = git("commit-tree", head + "^{tree}", "-p", local_ci_git["source"],
                      "-p", head, "-m", "Different base parent")
    with pytest.raises(SystemExit) as exc:
        shadow.main(["--snapshot", str(run_path), str(jobs_path), "--tested-merge", wrong_merge])
    assert exc.value.code == 2
    output = capsys.readouterr()
    assert not output.out
    assert "base parent" in output.err


def test_snapshot_cli_refuses_a_workflow_blob_awaiting_review(snapshot_case, monkeypatch, capsys):
    _, run_path, jobs_path, _, _ = snapshot_case
    monkeypatch.setattr(shadow, "LAYOUTS", {})
    with pytest.raises(SystemExit) as exc:
        shadow.main(["--snapshot", str(run_path), str(jobs_path)])
    assert exc.value.code == 2
    output = capsys.readouterr()
    assert not output.out
    assert "Unreviewed" in output.err


def test_unexpanded_pending_matrices_have_distinct_ids_and_no_full_verdict():
    run = workflow()
    jobs = [job(run, NATIVE_MATRIX, 100, "queued"), job(run, NATIVE_MATRIX, 101, "queued")]
    jobs.append(job(run, CLASSIFIER, 500, "in_progress", [(INSPECT, "in_progress")]))
    result = assess(run, jobs, layout="routed")
    assert result["worker_verdict"] == "pending"
    assert result["comparison"] is None


def test_assigned_placeholder_cannot_establish_an_expected_skip():
    run = workflow()
    jobs = full_workers(run)
    placeholder = next(row for row in jobs if row["name"] == NATIVE_MATRIX)
    placeholder.update(runner_id=50, runner_name="GitHub Actions 50")
    result = assess(run, jobs, layout="routed", change_bounds=(2, 2))
    assert result["worker_verdict"] == "inconclusive"
    assert result["comparison"] is None


def test_skipped_final_gate_disagrees_with_a_passing_full_worker_roster():
    run = workflow()
    run.update(status="completed", conclusion="success")
    jobs = full_workers(run) + [aggregate(run, "skipped")]
    result = assess(run, jobs, layout="routed", change_bounds=(2, 2))
    assert result["worker_verdict"] == "pass"
    assert result["actual_gate"] == "skipped"
    assert result["comparison"] == "mismatch"


@pytest.mark.parametrize("bad_record", ["run_list", "null_repository", "job_null", "job_list"])
def test_malformed_snapshot_records_fail_with_a_cli_diagnostic(bad_record, snapshot_case, capsys):
    run, run_path, jobs_path, _, _ = snapshot_case
    if bad_record == "run_list":
        run_path.write_text("[]")
    elif bad_record == "null_repository":
        run["repository"] = None
        run_path.write_text(json.dumps(run))
    else:
        page = json.loads(jobs_path.read_text())
        page["jobs"][0] = None if bad_record == "job_null" else []
        jobs_path.write_text(json.dumps(page))
    with pytest.raises(SystemExit) as exc:
        shadow.main(["--snapshot", str(run_path), str(jobs_path)])
    assert exc.value.code == 2
    output = capsys.readouterr()
    assert not output.out
    assert "Shadow verdict unavailable" in output.err


@pytest.mark.parametrize("invalid_time", ["not-a-date", None, "2026-12-05T10:20:00"])
def test_passing_workers_require_usable_timestamps_before_the_aggregate_exists(invalid_time):
    run = workflow()
    jobs = full_workers(run)
    jobs[0]["completed_at"] = invalid_time
    with pytest.raises(ValueError):
        assess(run, jobs, layout="routed", change_bounds=(2, 2))


def test_snapshot_cli_rejects_gate_completion_before_last_worker(snapshot_case, capsys):
    run, run_path, jobs_path, _, _ = snapshot_case
    run.update(status="completed", conclusion="success")
    run_path.write_text(json.dumps(run))
    jobs = full_workers(run) + [aggregate(run, "success")]
    jobs[0]["completed_at"] = "2026-12-05T10:21:00Z"
    jobs_path.write_text(json.dumps({"total_count": len(jobs), "jobs": jobs}))
    with pytest.raises(SystemExit) as exc:
        shadow.main(["--snapshot", str(run_path), str(jobs_path)])
    assert exc.value.code == 2
    output = capsys.readouterr()
    assert not output.out
    assert "Shadow verdict unavailable" in output.err


def test_github_skipped_placeholder_can_complete_before_it_was_listed():
    run = workflow()
    jobs = full_workers(run)
    skip = next(row for row in jobs if row["name"] == "schema-examples")
    skip.update(created_at=STARTED, started_at=STARTED, completed_at=CREATED)
    assert assess(run, jobs, layout="routed", change_bounds=(2, 2))["worker_verdict"] == "pass"


@pytest.mark.parametrize("change", [
    {}, {"run_attempt": 2}, {"head_sha": "d" * 40},
    {"status": "completed", "conclusion": "cancelled"},
    {"status": "completed", "conclusion": "success"},
])
def test_live_cli_reads_the_same_run_attempt_around_the_job_listing(
    change, snapshot_case, monkeypatch, capsys,
):
    run, _, jobs_path, _, _ = snapshot_case
    page = json.loads(jobs_path.read_text())
    events = []
    run_endpoint = f"repos/{PROJECT}/actions/runs/55"
    jobs_endpoint = run_endpoint + "/attempts/1/jobs?per_page=100&page=1"
    responses = iter([(run_endpoint, run), (jobs_endpoint, page), (run_endpoint, {**run, **change})])

    def fetch(endpoint):
        expected, payload = next(responses)
        assert endpoint == expected
        events.append(endpoint)
        return payload

    monkeypatch.setattr(shadow.routed, "_gh_api_json", fetch)
    if change:
        with pytest.raises(SystemExit) as exc:
            shadow.main(["--run", "55"])
        assert exc.value.code == 2
        output = capsys.readouterr()
        assert not output.out
        assert "Shadow verdict unavailable" in output.err
    else:
        shadow.main(["--run", "55"])
        result = json.loads(capsys.readouterr().out)
        assert result["worker_verdict"] == "pass"
        assert result["input"] == "live"
        assert result["observed_at"]
    assert events == [run_endpoint, jobs_endpoint, run_endpoint]
