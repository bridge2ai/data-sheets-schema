"""Clock attribution for full, report-only, and superseded PR builds."""
import json
import subprocess
import sys
from urllib.parse import parse_qs, urlsplit

import pytest

from utils import ci_feedback_scorecard as scorecard
from utils.ci_feedback_scorecard import FEEDBACK_STEP, REPORT_STEP, medians, sample, summarize


def clock(value):
    return f"2026-12-01T12:{value}Z"


def run(number=1, *, status="completed", conclusion="success", attempt=1):
    return dict(id=number, status=status, conclusion=conclusion, run_attempt=attempt,
                head_sha="a" * 40, created_at=clock("00:00"), updated_at=clock("20:05"))


def job(name, start, end, *, created="00:01", conclusion="success", runner=7, steps=(), attempt=1):
    return dict(name=name, run_id=1, run_attempt=attempt, status="completed", conclusion=conclusion,
                created_at=clock(created), started_at=clock(start), completed_at=clock(end),
                runner_id=runner, steps=list(steps))


def test_full_build_keeps_early_failures_and_final_queue_separate():
    failed = job("Python 3.12 / offline canary controls", "01:00", "03:05", conclusion="failure",
                 steps=[dict(name=FEEDBACK_STEP, conclusion="failure", completed_at=clock("03:00"))])
    other = job("Python 3.12 / shard 1", "02:00", "10:00")
    verdict = job("test", "20:00", "20:04", created="10:01", conclusion="failure")
    row = summarize(run(conclusion="failure"), [other, failed, verdict])
    assert row["profile"] == "full"
    assert (row["first_feedback_s"], row["first_failure_s"], row["verdict_s"]) == (185, 185, 1205)
    assert (row["aggregate_queue_s"], row["aggregate_after_workers_s"]) == (599, 600)
    assert row["worker_hours"] == round((125 + 480 + 4) / 3600, 3)


def test_report_and_skipped_workers_have_no_full_verdict_queue():
    report = job("Classify pull request", "00:10", "00:40", steps=[
        dict(name=REPORT_STEP, conclusion="success", completed_at=clock("00:35"))])
    skipped = job("Python 3.12 / shard", "00:00", "00:00", conclusion="skipped", runner=None)
    row = summarize(run(), [report, skipped])
    assert row["profile"] == "report-only"
    assert (row["first_feedback_s"], row["first_full_worker_s"], row["aggregate_queue_s"]) == (35, None, None)
    assert medians([row])["report-only"]["aggregate_after_workers_s"] is None


def test_rerun_includes_earlier_failed_work_and_uses_last_aggregate():
    first = job("Python 3.12 / shard 1", "01:00", "02:00", conclusion="failure")
    second = job("Python 3.12 / shard 1", "04:00", "08:00", attempt=2)
    verdict = job("test", "20:00", "20:04", created="08:01", attempt=2)
    row = summarize(run(attempt=2), [first, second, verdict])
    assert row["first_failure_s"] == 120
    assert row["worker_hours"] == round(304 / 3600, 3)
    assert row["aggregate_after_workers_s"] == 720


@pytest.mark.parametrize("step_conclusion", ["failure", "success", "skipped"])
def test_failed_classifier_then_full_workers_is_a_measurable_fallback(step_conclusion):
    classifier = job("Classify pull request", "00:10", "00:40", conclusion="failure", steps=[
        dict(name=REPORT_STEP, conclusion=step_conclusion, completed_at=clock("00:35"))])
    worker = job("Python 3.12 / shard 1", "01:00", "04:00")
    row = summarize(run(conclusion="failure"), [worker, classifier])
    assert row["profile"] == "full-fallback"
    assert row["attempt_profiles"] == {1: "full-fallback"}
    assert row["first_failure_s"] == 40
    assert row["worker_hours"] == round(210 / 3600, 3)
    assert medians([row])["full-fallback"]["runs"] == 1


@pytest.mark.parametrize("report_attempt", [1, 2])
def test_different_routes_across_attempts_preserve_all_work(report_attempt):
    full_attempt = 3 - report_attempt
    report = job("Classify pull request", "00:10", "00:40", attempt=report_attempt, steps=[
        dict(name=REPORT_STEP, conclusion="success", completed_at=clock("00:35"))])
    worker = job("Python 3.12 / shard 1", "01:00", "04:00", attempt=full_attempt)
    row = summarize(run(attempt=2), [worker, report])
    assert row["profile"] == "mixed-attempts"
    assert row["attempt_profiles"] == {report_attempt: "report-only", full_attempt: "full"}
    assert row["worker_hours"] == round(210 / 3600, 3)
    assert row["first_full_worker_s"] == 60


def test_successful_report_and_full_workers_in_one_attempt_still_fail():
    report = job("Classify pull request", "00:10", "00:40", steps=[
        dict(name=REPORT_STEP, conclusion="success", completed_at=clock("00:35"))])
    worker = job("Python 3.12 / shard 1", "01:00", "04:00")
    with pytest.raises(ValueError, match="same attempt"):
        summarize(run(), [report, worker])


def test_chronological_sample_reports_cancellations_and_pending_separately():
    completed = run(3)
    runs = [run(4), completed, run(2, status="queued", conclusion=None), run(1, conclusion="cancelled")]
    assert sample(runs, 1) == ([completed], {"cancelled": 1, "pending": 1}, False)
    assert sample([run(1, conclusion="cancelled"), completed, run(4, status="queued", conclusion=None)], 1) == (
        [completed], {"cancelled": 1}, True)


@pytest.mark.parametrize("upper", [None, clock("00:00"), clock("20:00")])
def test_cli_search_preserves_lower_cutoff_and_provisional_order(monkeypatch, capsys, upper):
    lower = clock("00:00")
    search = []

    def listing(endpoint, key):
        if key == "workflow_runs":
            search.append(parse_qs(urlsplit(endpoint).query))
            return [run(3), run(1, status="queued", conclusion=None), run(2)]
        assert "/runs/2/attempts/1/jobs" in endpoint
        return []

    argv = ["scorecard", "--since", lower, "--count", "1"]
    if upper is not None:
        argv.extend(["--until", upper])
    monkeypatch.setattr(sys, "argv", argv)
    monkeypatch.setattr(scorecard, "pages", listing)
    scorecard.main()
    result = json.loads(capsys.readouterr().out)
    assert search == [{"event": ["pull_request"], "created": [f"{lower}..{upper}" if upper else f">={lower}"]}]
    assert result["until"] == upper
    assert [row["run_id"] for row in result["runs"]] == [2]
    assert result["other_runs_before_cutoff"] == {"pending": 1}
    assert result["sample_complete"] is False


@pytest.mark.parametrize("upper", ["2026-11-30T00:00:00Z", "invalidZ", "2026-12-02T00:00:00"])
def test_cli_rejects_invalid_upper_bound_before_listing(monkeypatch, upper):
    monkeypatch.setattr(sys, "argv", ["scorecard", "--since", clock("00:00"), "--until", upper])
    monkeypatch.setattr(scorecard, "pages", lambda *_: pytest.fail("invalid time range reached GitHub"))
    with pytest.raises(SystemExit) as exc:
        scorecard.main()
    assert exc.value.code == 2


def test_passing_preflight_does_not_shorten_latency_of_an_unrelated_failure():
    early = job("Python 3.12 / offline canary controls", "00:10", "03:00", steps=[
        dict(name=FEEDBACK_STEP, conclusion="success", completed_at=clock("00:30"))])
    late = job("Python 3.12 / shard 1", "04:00", "18:00", conclusion="failure")
    row = summarize(run(conclusion="failure"), [early, late])
    assert row["first_focused_pass_s"] == 30
    assert row["first_feedback_s"] == row["first_failure_s"] == 1080
    assert medians([row])["full"]["first_failure_s"] == 1080

def _mock_listing(monkeypatch, replies):
    calls = []
    pauses = []
    def call(command, **kwargs):
        calls.append(command[-1])
        return replies[len(calls) - 1]
    monkeypatch.setattr(scorecard.subprocess, "run", call)
    monkeypatch.setattr(scorecard.time, "sleep", pauses.append)
    return calls, pauses


def _response(*pages, error=""):
    return subprocess.CompletedProcess([], int(bool(error)), json.dumps(pages), error)


def test_retry_discards_partial_pages_and_preserves_the_query(monkeypatch):
    calls, pauses = _mock_listing(monkeypatch, [
        _response({"total_count": 2, "jobs": [{"id": 99}]}, error="gh: Bad Gateway (HTTP 502)"),
        _response({"total_count": 2, "jobs": [{"id": 1}]}, {"total_count": 2, "jobs": [{"id": 2}]}),
    ])
    assert scorecard.pages("runs/1/jobs?filter=all", "jobs") == [{"id": 1}, {"id": 2}]
    assert calls == ["runs/1/jobs?filter=all&per_page=100", "runs/1/jobs?filter=all&per_page=50"]
    assert pauses == [1]


def test_persistent_server_failure_stops_after_bounded_retries(monkeypatch):
    calls, pauses = _mock_listing(monkeypatch, [
        _response(error="gh: HTTP 502"), _response(error="gh: HTTP 504"), _response(error="gh: HTTP 503"),
    ])
    with pytest.raises(RuntimeError, match="HTTP 503"):
        scorecard.pages("runs/1/jobs", "jobs")
    assert calls == [f"runs/1/jobs?per_page={size}" for size in (100, 50, 25)]
    assert pauses == [1, 2]


def test_permission_failure_is_immediate(monkeypatch):
    calls, pauses = _mock_listing(monkeypatch, [_response(error="gh: Forbidden (HTTP 403)")])
    with pytest.raises(RuntimeError, match="HTTP 403"):
        scorecard.pages("runs/1/jobs", "jobs")
    assert len(calls) == 1 and not pauses


@pytest.mark.parametrize("pages", [
    (),
    ({"jobs": [{"id": 1}], "total_count": 2},),
    ({"jobs": [{"id": 1}], "total_count": 2}, {"jobs": [{"id": 1}], "total_count": 2}),
    ({"jobs": [{"id": 1}], "total_count": 2}, {"jobs": [{"id": 2}], "total_count": 3}),
])
def test_successful_but_inconsistent_listing_is_rejected(monkeypatch, pages):
    calls, pauses = _mock_listing(monkeypatch, [_response(*pages)])
    with pytest.raises(ValueError, match="listing"):
        scorecard.pages("runs/1/jobs", "jobs")
    assert len(calls) == 1 and not pauses
