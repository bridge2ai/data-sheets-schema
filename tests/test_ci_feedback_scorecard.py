"""Clock attribution for full, report-only, and superseded PR builds."""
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
    assert (row["first_signal_s"], row["first_failure_s"], row["verdict_s"]) == (180, 185, 1205)
    assert (row["aggregate_queue_s"], row["aggregate_after_workers_s"]) == (599, 600)
    assert row["worker_hours"] == round((125 + 480 + 4) / 3600, 3)


def test_report_and_skipped_workers_have_no_full_verdict_queue():
    report = job("Classify pull request", "00:10", "00:40", steps=[
        dict(name=REPORT_STEP, conclusion="success", completed_at=clock("00:35"))])
    skipped = job("Python 3.12 / shard", "00:00", "00:00", conclusion="skipped", runner=None)
    row = summarize(run(), [report, skipped])
    assert row["profile"] == "report-only"
    assert (row["first_signal_s"], row["first_full_worker_s"], row["aggregate_queue_s"]) == (35, None, None)
    assert medians([row])["report-only"]["aggregate_after_workers_s"] is None


def test_rerun_includes_earlier_failed_work_and_uses_last_aggregate():
    first = job("Python 3.12 / shard 1", "01:00", "02:00", conclusion="failure")
    second = job("Python 3.12 / shard 1", "04:00", "08:00", attempt=2)
    verdict = job("test", "20:00", "20:04", created="08:01", attempt=2)
    row = summarize(run(attempt=2), [first, second, verdict])
    assert row["first_failure_s"] == 120
    assert row["worker_hours"] == round(304 / 3600, 3)
    assert row["aggregate_after_workers_s"] == 720


def test_chronological_sample_reports_cancellations_and_pending_separately():
    completed = run(3)
    runs = [run(4), completed, run(2, status="queued", conclusion=None), run(1, conclusion="cancelled")]
    assert sample(runs, 1) == ([completed], {"cancelled": 1, "pending": 1})
