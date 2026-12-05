"""Assign the actual collected tests to explicit CI lanes and file shards.

With only ``--ci-shard``, each collected file belongs to one shard. Explicit
``--ci-lane`` separates slow API, SG2 and native cases from ordinary shards.
The replacement signal module also stays out of every ordinary CI shard: its
whole-file lane runs in the isolated shard-1 step on every workflow event.

Explicit ``--ci-event=pull_request`` omits the full stalled-admission test
from all returned lanes. Push/manual events retain it in ordinary shard 1,
reserved for its physical admission file; its fast companion runs on all
events. Without an explicit event, no admission test is omitted. Workflow job
conditions separately schedule the three long native case lanes on main/manual.
"""

import hashlib
import json
import math
from collections import Counter, deque
from itertools import groupby
from pathlib import Path
from statistics import median

import pytest

from utils.pytest_signal_lane import SIGNAL_LANE, SIGNAL_FILE, SignalFileLane


CI_EVENTS = ("pull_request", "push", "workflow_dispatch")
STALLED_ADMISSION_FILE = "tests/test_native_admission_failure.py"
FULL_STALLED_ADMISSION = (STALLED_ADMISSION_FILE + "::"
    "test_shared_engine_stalled_admission_publishes_and_stops_timing_full_shared_path")
# Issue 6461, 2026-11-29: the full path took 57–83 minutes in CI. Budget at least
# 100 minutes for this file, leaving 20 minutes within the existing main job
# limit for the isolated signal step and setup/collection/artifacts. This is
# a scheduling estimate, not a measured duration or a new test limit.
STALLED_ADMISSION_SECONDS = 6000.0


API_CASE_LANES = {
    "routing-dispatch": "tests/test_source_heading_runtime_api.py::test_actual_sent_routing_counts_usage_and_completed_zero_calls",
    "routing-portable": "tests/test_source_heading_runtime_api.py::test_actual_completed_capture_is_portable_and_refuses_changed_bytes",
    "routing-regate": "tests/test_source_heading_runtime_api.py::test_actual_regated_report_captured_lineage",
    "routing-default-layout": "tests/test_source_heading_runtime_api.py::test_actual_default_layout_completed_capture",
}

SG2_CASE_LANES = {
    f"sg2-{mode}": "tests/test_wave7_5213_d76_registration.py::"
    f"test_sg2_root_launch_completes_and_records_registered_paths[{mode}]"
    for mode in ("none", "conventional", "explicit")
}
# Each drives one complete synthetic native launch, from capture through
# reservation and dispatch to the completion gates (#6191). Beside xdist
# workers in an ordinary shard they miss the 900-second capture-to-reservation
# window (1,200 s maximum age less the 300 s margin) and starve their shard.
# Alone on the lead's host at load average 31, capture to reservation took
# 246 s.
NATIVE_PUBLIC_CASE_LANES = {
    "native-public-correction": "tests/test_native_shared_execution.py::"
    "test_actual_public_correction_three_workers_and_saved_completion",
    "native-public-variant": "tests/test_native_shared_execution_variant.py::"
    "test_actual_public_merged_omissions_and_all_chunk_statuses",
    "native-public-pending": "tests/test_native_pending_public_completion.py::"
    "test_pending_floor_public_completion_retains_diagnostic_reading",
}
# Failure cases share the expensive native fixture and each need their own lane.
NATIVE_FAILURE_CASE_LANES = {
    'native-failure-01': 'tests/test_native_shared_execution_failure.py::test_missing_external_gate_refuses_before_reservation_or_probe[review_path]',
    'native-failure-02': 'tests/test_native_shared_execution_failure.py::test_missing_external_gate_refuses_before_reservation_or_probe[ci_path]',
    'native-failure-03': 'tests/test_native_shared_execution_failure.py::test_missing_external_gate_refuses_before_reservation_or_probe[launch_word_path]',
    'native-failure-04': 'tests/test_native_shared_execution_failure.py::test_public_pre_dispatch_failure_is_readable_and_cannot_resume',
    'native-failure-05': 'tests/test_native_shared_execution_failure.py::test_v2_partial_reservation_stays_spent_without_probe[attempt_parent]',
    'native-failure-06': 'tests/test_native_shared_execution_failure.py::test_v2_partial_reservation_stays_spent_without_probe[registration.json]',
    'native-failure-07': 'tests/test_native_shared_execution_failure.py::test_v2_partial_reservation_stays_spent_without_probe[started.json]',
    'native-failure-08': 'tests/test_native_shared_execution_failure.py::test_v2_partial_reservation_stays_spent_without_probe[evidence_parent]',
    'native-failure-09': 'tests/test_native_shared_execution_failure.py::test_subscription_expiring_during_admission_refuses_before_reservation',
    'native-failure-10': 'tests/test_native_shared_execution_failure.py::test_v2_signal_is_sticky_and_previous_handlers_are_restored',
    'native-failure-11': 'tests/test_native_shared_execution_failure.py::test_v2_injected_transport_timeout_keeps_registered_limit_and_failure',
    'native-failure-12': 'tests/test_native_shared_execution_failure.py::test_v2_publication_failure_preserves_first_error[final.json]',
    'native-failure-13': 'tests/test_native_shared_execution_failure.py::test_v2_publication_failure_preserves_first_error[published.json]',
    'native-failure-14': 'tests/test_native_shared_execution_failure.py::test_v2_saved_failure_rechecks_runtime_and_cleanup_after_successful_read[runtime-observation.json]',
    'native-failure-15': 'tests/test_native_shared_execution_failure.py::test_v2_saved_failure_rechecks_runtime_and_cleanup_after_successful_read[keep-awake.json]',
    'native-failure-16': 'tests/test_native_shared_execution_failure.py::test_saved_readback_revalidates_consumed_v2_approvals[review-independent v2 approval]',
    'native-failure-17': 'tests/test_native_shared_execution_failure.py::test_saved_readback_revalidates_consumed_v2_approvals[ci-full v2 required CI]',
}
# Run 43536007079: measured native cases over 120 s, plus the three
# public retention cases in cancelled shard 6 (no completed JUnit).
NATIVE_CAPACITY_CASE_LANES = {
    'native-capacity-01': 'tests/test_native_execution.py::test_actual_closed_consumer_real_helpers_complete[correction]',
    'native-capacity-02': 'tests/test_native_execution.py::test_actual_closed_consumer_real_helpers_complete[no_correction]',
    'native-capacity-03': 'tests/test_native_execution.py::test_cleanup_capture_and_saved_consistency[none]',
    'native-capacity-04': 'tests/test_native_execution.py::test_runtime_observation_capture_and_saved_consistency[False]',
    'native-capacity-05': 'tests/test_native_failure_publication.py::test_public_declared_runtime_failure_publishes_exact_readback[None]',
    'native-capacity-06': 'tests/test_native_failure_publication.py::test_public_declared_runtime_failure_publishes_exact_readback[end]',
    'native-capacity-07': 'tests/test_native_failure_publication.py::test_public_declared_runtime_failure_publishes_exact_readback[start]',
    'native-capacity-08': 'tests/test_native_failure_publication.py::test_publication_pins_consumed_lifecycle_and_reports_later_change',
    'native-capacity-09': 'tests/test_native_shared_live_capture.py::test_actual_reserved_genesis_then_observed_init_and_no_premature_stage',
    'native-capacity-10': 'tests/test_native_shared_live_capture.py::test_actual_session_publication_records_host_stage_clock[False]',
    'native-capacity-11': 'tests/test_native_shared_live_capture.py::test_actual_session_publication_records_host_stage_clock[True]',
    'native-capacity-12': 'tests/test_native_shared_live_capture.py::test_binding_cannot_use_foreign_init_or_changed_actual_attempt',
    'native-capacity-13': 'tests/test_native_shared_provenance.py::test_public_recorded_readers_refuse_genuine_v2_init_without_completed_stages',
    'native-capacity-14': 'tests/test_native_shared_provenance.py::test_recorded_reader_refuses_render_substitution_before_recorded_verdict',
    'native-capacity-15': 'tests/test_native_shared_registration.py::test_closed_registration_checks_actual_selected_policy_and_does_not_reserve',
    'native-capacity-16': 'tests/test_native_shared_registration.py::test_consumer_does_not_cache_permission_acceptance',
    'native-capacity-17': 'tests/test_native_shared_registration.py::test_consumer_rederives_every_closed_body_field[argv]',
    'native-capacity-18': 'tests/test_native_shared_registration.py::test_consumer_rederives_every_closed_body_field[dependency]',
    'native-capacity-19': 'tests/test_native_shared_registration.py::test_consumer_rederives_every_closed_body_field[environment]',
    'native-capacity-20': 'tests/test_native_shared_registration.py::test_consumer_rederives_every_closed_body_field[permission_verdict]',
    'native-capacity-21': 'tests/test_native_shared_registration.py::test_consumer_rederives_every_closed_body_field[runtime_budget]',
    'native-capacity-22': 'tests/test_native_shared_registration.py::test_consumer_rederives_every_closed_body_field[selection]',
    'native-capacity-23': 'tests/test_native_shared_registration.py::test_consumer_rederives_every_closed_body_field[system]',
    'native-capacity-24': 'tests/test_native_shared_registration.py::test_consumer_rederives_every_closed_body_field[unknown]',
    'native-capacity-25': 'tests/test_native_shared_registration.py::test_registration_refuses_separate_count_and_rehashed_permission_contradiction',
    'native-capacity-26': 'tests/test_native_shared_results.py::test_actual_selected_receipt_paths_need_no_future_seal',
    'native-capacity-27': 'tests/test_native_shared_results.py::test_capture_excludes_hidden_helper_cache_member',
    'native-capacity-28': 'tests/test_native_shared_results.py::test_saved_initial_capture_rebuild_has_no_filesystem_fallback',
    'native-capacity-29': 'tests/test_native_shared_results.py::test_saved_observation_gap_and_foreign_execution_refuse',
    'native-capacity-30': 'tests/test_native_shared_saved_pool_bound.py::test_saved_pool_selected_cap_counts_every_member_without_io',
    'native-capacity-31': 'tests/test_native_subscription_capture.py::test_genuine_registration_read_capture_for_event_rechecks_live_selection_and_stage_root',
    'native-capacity-32': 'tests/test_native_u3f2_construction.py::test_registration_factory_checks_real_constructed_replay_with_genuine_controls',
    'native-capacity-33': 'tests/test_native_u4b_probe_sequence.py::test_bound_phase_runs_genuine_saved_verifier_after_mocked_child_boundary',
    # G2 full-fixture deadline and publication cases overflowed shard 9.
    'native-capacity-34': 'tests/test_native_attempt_deadline.py::test_unplug_before_reservation_keeps_attempt_unspent[Battery Power-False]',
    'native-capacity-35': 'tests/test_native_attempt_deadline.py::test_unplug_before_reservation_keeps_attempt_unspent[unrecognized-False]',
    'native-capacity-36': 'tests/test_native_attempt_deadline.py::test_unplug_before_reservation_keeps_attempt_unspent[probe_failure-False]',
    'native-capacity-37': 'tests/test_native_attempt_deadline.py::test_unplug_before_reservation_keeps_attempt_unspent[Battery Power-True]',
    'native-capacity-38': 'tests/test_native_attempt_deadline.py::test_unplug_after_reservation_retains_reading_without_consuming_dispatch[Battery Power]',
    'native-capacity-39': 'tests/test_native_attempt_deadline.py::test_unplug_after_reservation_retains_reading_without_consuming_dispatch[unrecognized]',
    'native-capacity-40': 'tests/test_native_attempt_deadline.py::test_unplug_after_reservation_retains_reading_without_consuming_dispatch[probe_failure]',
    'native-capacity-41': 'tests/test_native_attempt_deadline.py::test_slow_power_probe_cannot_age_an_already_checked_reservation_margin',
    'native-capacity-42': 'tests/test_native_attempt_deadline.py::test_dispatch_guard_refusal_precedes_stage_activation[changed_consumed_guard]',
    'native-capacity-43': 'tests/test_native_attempt_deadline.py::test_dispatch_guard_refusal_precedes_stage_activation[expired_after_power]',
    'native-capacity-44': 'tests/test_native_publication_signals.py::test_public_first_signal_during_publication_keeps_exact_readback[2]',
    'native-capacity-45': 'tests/test_native_publication_signals.py::test_public_first_signal_during_publication_keeps_exact_readback[15]',
    'native-retention-stable': 'tests/test_native_incomplete_retention.py::test_public_failed_attempt_retains_records_and_reads_back_exactly[False]',
    'native-retention-changing': 'tests/test_native_incomplete_retention.py::test_public_failed_attempt_retains_records_and_reads_back_exactly[True]',
    'native-retention-final-floor': 'tests/test_native_incomplete_retention.py::test_public_finalization_after_injected_final_floor_failure',
}
NATIVE_CASE_LANES = {**NATIVE_PUBLIC_CASE_LANES, **NATIVE_FAILURE_CASE_LANES,
                     **NATIVE_CAPACITY_CASE_LANES}
DEDICATED_CASE_LANES = {**API_CASE_LANES, **SG2_CASE_LANES, **NATIVE_CASE_LANES}
DEDICATED_FILE_LANES = {SIGNAL_LANE: SIGNAL_FILE}


def _require_event(event):
    if event is not None and event not in CI_EVENTS:
        raise pytest.UsageError("--ci-event must be pull_request, push or workflow_dispatch")


def partition_lanes(nodeids, *, event=None):
    """Assign collected occurrences, with one explicit PR-only omission.

    Pull requests omit FULL_STALLED_ADMISSION from every returned lane;
    push/manual and event=None retain it in ordinary. The signal module is
    always excluded from ordinary and returned in its own whole-file lane for
    the isolated shard-1 step. Dedicated case lanes remain returned here;
    their workflow conditions determine which cases run on each event.
    """
    _require_event(event)
    nodeids = list(nodeids)
    counts = Counter(nodeids)
    if event is not None and counts[FULL_STALLED_ADMISSION] != 1:
        raise pytest.UsageError("--ci-event requires the full stalled-admission target "
                                "exactly once before event selection: " + FULL_STALLED_ADMISSION)
    if len(set(DEDICATED_CASE_LANES.values())) != len(DEDICATED_CASE_LANES):
        raise pytest.UsageError("--ci-lane has duplicate dedicated targets")
    invalid = [node for node in DEDICATED_CASE_LANES.values() if counts[node] != 1]
    if invalid:
        raise pytest.UsageError("--ci-lane requires the complete collection with each "
                                "dedicated target exactly once: " + ", ".join(invalid))
    dedicated = set(DEDICATED_CASE_LANES.values())
    file_lanes = {lane: [node for node in nodeids if node.split("::", 1)[0] == path]
                  for lane, path in DEDICATED_FILE_LANES.items()}
    if (len(set(DEDICATED_FILE_LANES.values())) != len(DEDICATED_FILE_LANES)
            or any(not nodes or any(counts[node] != 1 or node in dedicated for node in nodes)
                   for nodes in file_lanes.values())):
        raise pytest.UsageError("--ci-lane requires the complete collection with each dedicated "
                                "file nonempty, disjoint and every node exactly once")
    dedicated.update(node for nodes in file_lanes.values() for node in nodes)
    return {"ordinary": [node for node in nodeids if node not in dedicated
                         and not (event == "pull_request" and node == FULL_STALLED_ADMISSION)],
            **{lane: [node] for lane, node in DEDICATED_CASE_LANES.items()}, **file_lanes}


class _DedicatedCaseOutcome:
    """A required case cannot pass by skipping, xfail or collection alone."""

    def __init__(self, lane):
        self.expected = DEDICATED_CASE_LANES[lane]
        self.collection_matches = False
        self.reports = []

    @pytest.hookimpl(trylast=True)
    def pytest_collection_finish(self, session):
        self.collection_matches = [item.nodeid for item in session.items] == [self.expected]

    def pytest_runtest_logreport(self, report):
        self.reports.append((report.nodeid, report.when, report.outcome,
                             hasattr(report, "wasxfail")))

    @pytest.hookimpl(trylast=True)
    def pytest_sessionfinish(self, session, exitstatus):
        if exitstatus != pytest.ExitCode.OK or session.exitstatus != pytest.ExitCode.OK:
            return
        required = [(self.expected, phase, "passed", False)
                    for phase in ("setup", "call", "teardown")]
        if not self.collection_matches or self.reports != required:
            session.exitstatus = pytest.ExitCode.TESTS_FAILED
            reporter = session.config.pluginmanager.getplugin("terminalreporter")
            if reporter is not None:
                reporter.write_sep("=", "dedicated CI case did not pass setup, call and teardown")


def pytest_addoption(parser):
    parser.addoption("--ci-lane", choices=("ordinary", *DEDICATED_CASE_LANES, *DEDICATED_FILE_LANES), default=None,
                     help="Opt into ordinary shards or one required offline case")
    parser.addoption("--ci-collect-dedicated-modules", action="store_true",
                     help="Collect the modules owning all dedicated cases and file lanes")
    parser.addoption("--ci-shard", metavar="INDEX/TOTAL", default=None,
                     help="Run one deterministic, one-based shard of collected tests")
    parser.addoption("--ci-shard-timings", metavar="JSON", default=None,
                     help="Balance the collected files using recorded file durations")
    parser.addoption("--ci-event", choices=CI_EVENTS, default=None,
                     help="Explicit ordinary CI event; never inferred from the environment")


def _coordinates(value):
    try:
        index, total = map(int, value.split("/"))
        if not 1 <= index <= total:
            raise ValueError
    except (ValueError, AttributeError):
        raise pytest.UsageError("--ci-shard must be INDEX/TOTAL with 1 <= INDEX <= TOTAL")
    return index, total


def pytest_configure(config):
    value = config.getoption("--ci-shard")
    if value is not None:
        _coordinates(value)
    lane = config.getoption("--ci-lane")
    timing_path = config.getoption("--ci-shard-timings")
    event = config.getoption("--ci-event", default=None)
    if config.getoption("--ci-collect-dedicated-modules"):
        if lane not in DEDICATED_CASE_LANES:
            raise pytest.UsageError("--ci-collect-dedicated-modules requires a dedicated case lane")
        tests_root = config.rootpath / "tests"
        if (len(config.args) != 1
                or (config.invocation_params.dir / config.args[0]).resolve() != tests_root.resolve()):
            raise pytest.UsageError("--ci-collect-dedicated-modules requires the tests directory as its only target")
        modules = {node.split("::", 1)[0] for node in DEDICATED_CASE_LANES.values()}
        modules.update(DEDICATED_FILE_LANES.values())
        config.args = [str(config.rootpath / path) for path in sorted(modules)]
    _require_event(event)
    if event is not None:
        if lane != "ordinary" or value is None or timing_path is None:
            raise pytest.UsageError("--ci-event requires --ci-lane=ordinary, --ci-shard "
                                    "and --ci-shard-timings")
        if event != "pull_request" and _coordinates(value)[1] < 2:
            raise pytest.UsageError("main/manual --ci-event requires at least two ordinary shards")
    if lane == "ordinary" and value is None:
        raise pytest.UsageError("--ci-lane=ordinary requires --ci-shard")
    if lane in DEDICATED_FILE_LANES:
        if value is not None or timing_path is not None:
            raise pytest.UsageError("dedicated --ci-lane forbids shard/timing options")
        guard = SignalFileLane(config)
        config.pluginmanager.register(guard, "d4d-signal-file")
    if lane in DEDICATED_CASE_LANES:
        if value is not None or timing_path is not None:
            raise pytest.UsageError("dedicated --ci-lane forbids shard/timing options")
        if config.getoption("numprocesses", default=None) not in (None, 0):
            raise pytest.UsageError("dedicated --ci-lane requires a single process")
        config.pluginmanager.register(_DedicatedCaseOutcome(lane), "d4d-dedicated-case")
    if timing_path is not None:
        if value is None:
            raise pytest.UsageError("--ci-shard-timings requires --ci-shard")
        estimates_path = None
        repository_timings = Path(__file__).with_name("ci_test_durations.json")
        if lane == "ordinary" and Path(timing_path).resolve() == repository_timings.resolve():
            # Only the explicit ordinary lane using this repository's measured
            # base opts into its bound estimates. Custom inputs stay standalone.
            estimates_path = repository_timings.with_name("ci_scheduling_estimates.json")
        config._d4d_shard_weights = read_weights(timing_path, estimates_path=estimates_path)


def _unique_timing_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate timing key: {key}")
        result[key] = value
    return result


def _timing_file_seconds(data):
    if (not isinstance(data, dict) or type(data.get("schema_version")) is not int
            or data["schema_version"] != 1):
        raise ValueError("expected timing schema version 1")
    weights = data.get("file_seconds")
    if not isinstance(weights, dict) or not weights:
        raise ValueError("file_seconds must be a nonempty mapping")
    for name, duration in weights.items():
        if (not isinstance(name, str) or not name.endswith(".py")
                or type(duration) not in (int, float)
                or not math.isfinite(duration) or duration <= 0):
            raise ValueError(f"invalid file duration: {name}")
    return weights


def read_weights(path, *, estimates_path=None):
    """Read measured timings, optionally applying their explicitly bound estimates."""
    try:
        raw = Path(path).read_bytes()
        data = json.loads(raw, object_pairs_hook=_unique_timing_keys)
        weights = _timing_file_seconds(data)
    except (OSError, UnicodeError, ValueError, TypeError, OverflowError) as exc:
        raise pytest.UsageError(f"invalid --ci-shard-timings: {exc}") from exc
    if estimates_path is None:
        return weights
    try:
        estimates = json.loads(Path(estimates_path).read_bytes(),
                               object_pairs_hook=_unique_timing_keys)
        if (not isinstance(estimates, dict) or set(estimates) != {
                "schema_version", "base_sha256", "source", "file_seconds"}):
            raise ValueError("expected schema_version, base_sha256, source and file_seconds")
        overlay = _timing_file_seconds(estimates)
        if estimates["base_sha256"] != hashlib.sha256(raw).hexdigest():
            raise ValueError("scheduling estimates base SHA-256 mismatch; refresh explicitly")
        if not isinstance(estimates["source"], dict) or not estimates["source"]:
            raise ValueError("scheduling estimates require source provenance")
        for name in overlay:
            if (Path(name).is_absolute() or ".." in Path(name).parts
                    or Path(name).as_posix() != name or "\\" in name):
                raise ValueError(f"invalid scheduling estimate path: {name}")
        return {**weights, **overlay}
    except (OSError, UnicodeError, ValueError, TypeError, OverflowError) as exc:
        raise pytest.UsageError(f"invalid ordinary scheduling estimates: {exc}") from exc


def _estimates(paths, weights):
    paths = set(paths)
    known = [weights[path] for path in paths if path in weights]
    fallback = median(known) if known else 1.0
    return {path: weights.get(path, fallback) for path in paths}


def balanced_files(paths, total, weights):
    """Schedule actual collected files; timing keys never select coverage."""
    estimates = _estimates(paths, weights)
    loads, counts = [0.0] * total, [0] * total
    assignments = {}
    for path in sorted(estimates, key=lambda path: (-estimates[path], path)):
        index = min(range(total), key=lambda index: (loads[index], counts[index], index))
        assignments[path] = index + 1
        loads[index] += estimates[path]
        counts[index] += 1
    return assignments


def ordinary_weights(weights, *, event=None):
    """Return event-specific scheduling estimates without rewriting measurements."""
    _require_event(event)
    if event is not None and weights is None:
        raise pytest.UsageError("--ci-event requires explicit scheduling weights")
    if weights is None:
        return None
    return {**weights, **({STALLED_ADMISSION_FILE: max(STALLED_ADMISSION_SECONDS,
                                                    weights.get(STALLED_ADMISSION_FILE, 0))}
                         if event in ("push", "workflow_dispatch") else {})}


def ordinary_assignments(nodeids, total, weights, *, event=None):
    """Assign actual eligible files, reserving existing shard 1 on main/manual.

    Reservation keeps the 57–83 minute test from waiting behind another file or
    leaving an unrelated tail. Every other file retains weighted scheduling on
    the remaining shards. No event preserves the standalone hash/weight policy.
    """
    weights = ordinary_weights(weights, event=event)
    if type(total) is not int or total < 1:
        raise pytest.UsageError("ordinary shard count must be a positive integer")
    paths = {node.split("::", 1)[0] for node in nodeids}
    if event in ("push", "workflow_dispatch"):
        if total < 2 or STALLED_ADMISSION_FILE not in paths:
            raise pytest.UsageError("main/manual ordinary assignment requires the admission "
                                    "file and at least two shards")
        estimates = _estimates(paths, weights)
        others = balanced_files(paths - {STALLED_ADMISSION_FILE}, total - 1, estimates)
        return {STALLED_ADMISSION_FILE: 1, **{path: index + 1 for path, index in others.items()}}
    if weights is None:
        return {path: shard_for(path, total) for path in paths}
    return balanced_files(paths, total, weights)


def shard_for(nodeid, total):
    path = nodeid.split("::", 1)[0]
    return int.from_bytes(hashlib.sha256(path.encode("utf-8")).digest(), "big") % total + 1


def _pair_initial_load_items(config, items, costs, counts):
    """Separate singleton files in xdist's initial two-item worker queues."""
    workers = getattr(config, "workerinput", {}).get(
        "workercount", config.getoption("numprocesses", default=None))
    if (config.getoption("maxschedchunk", default=None) != 1
            or type(workers) is not int or workers < 2
            or len(items) < 2 * workers):
        return items
    # Workers clear numprocesses and dist, but retain workercount and the
    # chunk limit. Small collections use round-robin rather than pairs.
    groups = deque(deque(group) for _, group in groupby(
        items, key=lambda item: costs[item.nodeid.split("::", 1)[0]]))
    paired = []
    for _ in range(workers):
        first = groups[0].popleft()
        paired.append(first)
        if not groups[0]:
            groups.popleft()
        # Use the original selected count, never the remaining queue size:
        # the final case of a multi-case file is not a singleton file.
        singleton = counts[first.nodeid.split("::", 1)[0]] == 1
        group = groups[-1] if singleton else groups[0]
        paired.append(group.popleft())
        if not group:
            if singleton:
                groups.pop()
            else:
                groups.popleft()
    # Only initial queues change. FIFO groups preserve all equal-cost and
    # per-file order; the remaining tests retain the original cost sort.
    return paired + [item for group in groups for item in group]


@pytest.hookimpl(trylast=True)
def pytest_collection_modifyitems(config, items):
    value = config.getoption("--ci-shard")
    lane = config.getoption("--ci-lane")
    event = config.getoption("--ci-event", default=None)
    if value is None and lane is None:
        return
    if lane in DEDICATED_FILE_LANES:
        config.pluginmanager.getplugin("d4d-signal-file").validate_collection(items)
        return
    lane_deselected = []
    if lane is not None:
        partition = partition_lanes((item.nodeid for item in items), event=event)
        eligible = set(partition[lane])
        lane_deselected = [item for item in items if item.nodeid not in eligible]
        items[:] = [item for item in items if item.nodeid in eligible]
        if lane in DEDICATED_CASE_LANES:
            config.hook.pytest_deselected(items=lane_deselected)
            return
    index, total = _coordinates(value)
    weights = ordinary_weights(getattr(config, "_d4d_shard_weights", None), event=event)
    assignments = ordinary_assignments((item.nodeid for item in items), total, weights, event=event)
    selected, deselected = [], lane_deselected
    for item in items:
        owner = assignments[item.nodeid.split("::", 1)[0]]
        (selected if owner == index else deselected).append(item)
    if weights is not None:
        counts = Counter(item.nodeid.split("::", 1)[0] for item in selected)
        estimates = _estimates(counts, weights)
        # Start expensive individual checks early. A file's total time alone
        # would put hundreds of cheap cases ahead of a single long corpus
        # check. Stable sorting retains the existing order within each file.
        selected.sort(key=lambda item: -estimates[item.nodeid.split("::", 1)[0]]
                      / counts[item.nodeid.split("::", 1)[0]])
        selected = _pair_initial_load_items(
            config, selected, {path: estimates[path] / count for path, count in counts.items()},
            counts)
    items[:] = selected
    config.hook.pytest_deselected(items=deselected)
    # Preserve pytest's NO_TESTS_COLLECTED exit status for an empty shard.
    # A typo or a missing corpus must never turn into a successful CI job.


def pytest_report_header(config):
    lane = config.getoption("--ci-lane")
    if lane in DEDICATED_FILE_LANES:
        return config.pluginmanager.getplugin("d4d-signal-file").description()
    if lane in DEDICATED_CASE_LANES:
        return f"CI dedicated case {lane}: {DEDICATED_CASE_LANES[lane]}"
    if lane == "ordinary":
        event = config.getoption("--ci-event", default=None)
        policy = ("; full stalled admission omitted" if event == "pull_request" else
                  "; admission file reserved to shard 1 at 6000 s minimum" if event is not None else "")
        return (f"CI ordinary shard {config.getoption('--ci-shard')}: "
                f"event={event or 'not specified'}{policy}; dedicated cases run separately")
    value = config.getoption("--ci-shard")
    if value is not None:
        if config.getoption("--ci-shard-timings") is not None:
            return f"CI shard {value}: measured file durations; every collected file included"
        return f"CI shard {value}: SHA-256 of each collected file path (includes corpus)"
