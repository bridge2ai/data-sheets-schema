#!/usr/bin/env python3
"""Audit combined ownership for issues 6458/6461/6462/6469, Design B copy of 2026-12-06.

Copied from audit_stalled_admission_lanes_6458_20261129.py, which stays as the
historical record. What changed and why: Design B (2026-12-06) deleted the
native-public-completion job and folded its 65 lanes into the main/manual-only
native-public-long matrix, so pull-request runs no longer run any native case.
CASE_JOBS loses native-public-completion, WORKER_RESULTS loses NATIVE_RESULT,
the long matrix must hold every native lane (68 then, 64 after #6615; the former
PR cases in order, then the three long cases) under a matrix-dependent 300/60-minute timeout (240/60 until #6477, 2026-12-08), and
PR coverage omits every native node. The registration module's
required_checks and _authorizations bodies changed on purpose, so audit() no
longer compares the whole file's bytes with origin/main. It compares the whole
module's parsed syntax (line numbers excluded) with origin/main's after
blanking the bodies of exactly those two module-level functions on both sides.
Everything else must still be equal, including _COMMON_CHECKS, _LONG_CHECKS and
both functions' decorators and signatures. No hash of the two bodies is pinned
(review nit N0, 2026-12-06).

Inputs: current pytest collection, workflow, real shard code, measured timings
and their bound overlay. Outputs: exclusive-create logs and JSON receipts in a
fresh --output directory. The full admission case belongs to ordinary shard 1
on main/manual, and is absent on PRs. Collection only: no case is executed.
The replacement signal file remains separately owned by its isolated step.
Scheduling estimates describe the plan, not a wall-time guarantee.
Historical receipts used commit 25cca41082cf7da8d51fdb401b81e06fe4e14500 for PR 6455 round 3 and 881648aed55470171890b4add2f79e96881315bd for PR 6457 round 5.
"""

import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time
import traceback

import pytest


ROOT = Path(__file__).resolve().parents[2]
MODULE = "scripts.adhoc.audit_stalled_admission_lanes_6458_20261206"
CAPTURE_ENV = "D4D_STALLED_ADMISSION_COLLECTION"
FAST = ("tests/test_native_admission_failure.py::"
        "test_shared_engine_stalled_admission_publishes_and_stops_timing")
FULL = FAST + "_full_shared_path"
ADMISSION_FILE = FAST.split("::", 1)[0]
RETIRED_LANE = "native-public-stalled-admission"
LONG_LANES = ("native-public-correction", "native-public-variant", "native-public-pending")
HISTORICAL_MAX_SECONDS = 4994
CASE_JOBS = ("api-completion", "sg2-completion", "native-public-long")
NATIVE_TIMEOUT = "${{ startsWith(matrix.case, 'native-public-') && 300 || 60 }}"
BLANKED_FUNCTIONS = ("required_checks", "_authorizations")
FULL_ROUTE = "(needs.ci-profile.result != 'success' || needs.ci-profile.outputs.profile != 'report')"
WORKER_RESULTS = {
    "PYTHON_RESULT": "python-tests", "API_RESULT": "api-completion",
    "SG2_RESULT": "sg2-completion", "CANARY_RESULT": "offline-canary", "AUDIT_RESULT": "offline-audit",
    "EVALUATION_RESULT": "offline-evaluation",
}
MAIN_RESULTS = {"BUILD_RESULT": "schema-examples", "LONG_NATIVE_RESULT": "native-public-long"}


def native_lanes(dedicated):
    """The former PR native lanes in their order (61 since #6615), then the three long ones."""
    short = [lane for lane in dedicated if lane.startswith("native-") and lane not in LONG_LANES]
    return [*short, *LONG_LANES]


def registration_shape(source):
    """Parsed module syntax with exactly the two BLANKED_FUNCTIONS bodies blanked."""
    import ast
    tree = ast.parse(source)
    blanked = Counter()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in BLANKED_FUNCTIONS:
            blanked[node.name] += 1
            node.body = [ast.Pass()]
    require(blanked == Counter(BLANKED_FUNCTIONS),
            "each blanked function must be defined exactly once at module level")
    return ast.dump(tree)


def write_json(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, indent=2, sort_keys=True)
        stream.write("\n")
    path.chmod(0o444)


@pytest.hookimpl(tryfirst=True)
def pytest_load_initial_conftests(early_config, parser, args):
    """Keep shared editable environments from supplying another source tree."""
    selected = (ROOT / "src").resolve()
    foreign = [entry for entry in sys.path
               if (Path(entry) / "data_sheets_schema").is_dir()
               and Path(entry).resolve() != selected]
    sys.path[:] = [entry for entry in sys.path if entry not in foreign]
    print("Collection excluded foreign editable roots:", foreign, flush=True)


@pytest.hookimpl(trylast=True)
def pytest_collection_finish(session):
    """Capture actual item IDs without scraping pytest's terminal rendering."""
    target = os.environ.get(CAPTURE_ENV)
    if target:
        write_json(Path(target), [item.nodeid for item in session.items])


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def counter_digest(counts):
    raw = json.dumps(sorted(counts.items()), separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()


def collect(output, timeout):
    command = [sys.executable, "-m", "pytest", "--collect-only", "-q", "tests",
               "-o", "addopts=", "-p", "no:cacheprovider", "-p", "no:xdist",
               "-p", "utils.pytest_shard", "-p", MODULE]
    env = os.environ.copy()
    for name in ("PYTEST_ADDOPTS", "PYTEST_PLUGINS"):
        env.pop(name, None)
    env.update(PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",
               PYTHONPYCACHEPREFIX=str(output / "pycache"),
               PYTHONPATH=os.pathsep.join(filter(None, [str(ROOT), str(ROOT / "src"),
                                                       env.get("PYTHONPATH")])))
    env[CAPTURE_ENV] = str(output / "nodeids.json")
    started = time.monotonic()
    timed_out = False
    log = output / "collection.log"
    with log.open("xb") as stream:
        process = subprocess.Popen(command, cwd=ROOT, env=env, stdout=stream,
                                   stderr=subprocess.STDOUT, start_new_session=True)
        try:
            process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
            try:
                os.killpg(process.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                pass
            finally:
                # A parent can exit on TERM while a descendant survives.
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                process.wait(timeout=5)
    log.chmod(0o444)
    receipt = {"command": command, "cwd": str(ROOT), "timeout_seconds": timeout,
               "elapsed_seconds": time.monotonic() - started,
               "returncode": process.returncode, "timed_out": timed_out,
               "plugin_autoload": False, "executed_test_cases": False,
               "log_sha256": digest(log)}
    write_json(output / "collection-receipt.json", receipt)
    require(not timed_out and process.returncode == 0, "collection failed; inspect collection.log")
    nodes = json.loads((output / "nodeids.json").read_text())
    require(isinstance(nodes, list) and nodes and all(isinstance(n, str) for n in nodes),
            "collection did not capture a nonempty node ID list")
    return nodes


def verify_full_route(workflow):
    """Prove each original worker runs on full CI and contributes to its required verdict."""
    require(set(workflow["on"]) == {"push", "pull_request", "workflow_dispatch"}
            and workflow["on"]["push"]["branches"] == ["main"], "unexpected workflow event scope")
    jobs = workflow["jobs"]
    from tests.test_native_execution_ci_v2 import _active
    router = jobs.get("ci-profile", {})
    require(router.get("name") == "Classify pull request"
            and router.get("outputs") == {"profile": "${{ steps.classify.outputs.profile }}"}
            and _active(router.get("if"), "pull_request", changed_files=1)
            and not any(_active(router.get("if"), event, changed_files=2)
                        for event in ("pull_request", "push", "workflow_dispatch")),
            "full worker dependency must name the applicable PR classifier")
    for job_id in WORKER_RESULTS.values():
        job = jobs[job_id]
        require(job.get("if") == "${{ !cancelled() && " + FULL_ROUTE + " }}"
                and job.get("needs") == "ci-profile" and "continue-on-error" not in job,
                f"full worker routing or dependency changed: {job_id}")
    for job_id in MAIN_RESULTS.values():
        job = jobs[job_id]
        require(job.get("if") == "github.event_name != 'pull_request'"
                and "needs" not in job and "continue-on-error" not in job,
                f"main/manual worker routing changed: {job_id}")
    gate = jobs["test"]
    workers = WORKER_RESULTS | MAIN_RESULTS
    require(gate.get("if") == "${{ !cancelled() && " + FULL_ROUTE + " }}"
            and Counter(gate["needs"]) == Counter(["ci-profile", *workers.values()])
            and "continue-on-error" not in gate,
            "aggregate must depend on the classifier and every full worker")
    step = gate["steps"][0]
    require(step.get("name") == "Require every applicable job to pass"
            and set(step) == {"name", "env", "run"},
            "aggregate verification step must run unconditionally")
    bindings = {key: "${{ needs." + job_id + ".result }}" for key, job_id in workers.items()}
    bindings.update(PROFILE_RESULT="${{ needs.ci-profile.result }}",
                    PROFILE="${{ needs.ci-profile.outputs.profile }}",
                    CHANGED_FILES_JSON="${{ toJSON(github.event.pull_request.changed_files) }}",
                    EVENT_NAME="${{ github.event_name }}")
    require(step["env"] == bindings, "aggregate bindings must name each worker and the actual event")
    # Compare the verification step independently of other evidence-only steps.
    # No shell command from the inspected workflow is executed by these audits.
    expected = [f'test "${key}" = success' for key in WORKER_RESULTS]
    expected.extend([
        'if [ "$EVENT_NAME" = pull_request ]; then',
        'if [[ "$CHANGED_FILES_JSON" =~ ^([2-9]|[1-9][0-9]+)$ ]]; then',
        'test "$PROFILE_RESULT" = skipped', 'test -z "$PROFILE"',
        'else', 'test "$PROFILE_RESULT" = success', 'test "$PROFILE" = full', 'fi',
    ])
    expected.extend(f'test "${key}" = skipped' for key in MAIN_RESULTS)
    expected.extend([
        'else', 'case "$EVENT_NAME" in push|workflow_dispatch) ;; *) exit 1 ;; esac',
        'test "$PROFILE_RESULT" = skipped', 'test -z "$PROFILE"',
    ])
    expected.extend(f'test "${key}" = success' for key in MAIN_RESULTS)
    expected.append("fi")
    require([line.strip() for line in step["run"].splitlines()] == expected,
            "aggregate must verify each routed worker result for its event")


def workflow_roster(workflow, dedicated, signal_lane, signal_file):
    jobs = workflow["jobs"]
    verify_full_route(workflow)
    lane_jobs = {name for name, job in jobs.items()
                 if any("--ci-lane=" in step.get("run", "") for step in job.get("steps", []))}
    require(lane_jobs == {"python-tests", *CASE_JOBS}, "unexpected workflow lane job ownership")
    rosters = {}
    for name in CASE_JOBS:
        job = jobs[name]
        matrix = job["strategy"]["matrix"]
        require(set(matrix) == {"case"} and isinstance(matrix["case"], list)
                and matrix["case"], f"unsupported case matrix: {name}")
        commands = [step["run"] for step in job["steps"]
                    if "--ci-lane=" in step.get("run", "")]
        require(len(commands) == 1 and "if" not in next(
            step for step in job["steps"] if step.get("run") == commands[0])
            and commands[0].count("--ci-lane=${{ matrix.case }}") == 1
            and "-p utils.pytest_shard" in commands[0], f"case lane command changed: {name}")
        rosters[name] = matrix["case"]
    ownership = Counter(lane for lanes in rosters.values() for lane in lanes)
    require(ownership == Counter({lane: 1 for lane in dedicated}),
            "workflow matrices must own the dedicated roster exactly once")
    require(rosters["native-public-long"] == native_lanes(dedicated)
            and set(LONG_LANES) <= set(rosters["native-public-long"])
            and RETIRED_LANE not in dedicated and FULL not in dedicated.values(),
            "main/manual native matrix must hold every native case, long cases last")
    require(jobs["native-public-long"].get("timeout-minutes") == NATIVE_TIMEOUT,
            "native matrix must keep 300 minutes for the long cases and 60 for the others")

    ordinary = jobs["python-tests"]
    matrix = ordinary["strategy"]["matrix"]
    require(set(matrix) == {"python-version", "shard"}
            and len(matrix["python-version"]) == 1, "unsupported ordinary matrix")
    match = re.fullmatch(
        r"\$\{\{ fromJSON\(github\.event_name == 'pull_request' && '([^']+)' \|\| '([^']+)'\) \}\}",
        matrix["shard"])
    require(match is not None, "unsupported event-dependent shard expression")
    pr_shards, main_shards = (json.loads(value) for value in match.groups())
    require(pr_shards == list(range(1, 13)) and main_shards == list(range(1, 9)),
            "expected twelve PR and eight main/manual ordinary shards")
    ordinary_steps = [step for step in ordinary["steps"] if "--ci-lane=ordinary" in step.get("run", "")]
    require(len(ordinary_steps) == 1 and "if" not in ordinary_steps[0], "ordinary command conditional or absent")
    command = ordinary_steps[0]["run"]
    for flag in ("-p utils.pytest_shard", "--ci-lane=ordinary",
                 "--ci-event=${{ github.event_name }}",
                 "--ci-shard-timings=utils/ci_test_durations.json",
                 "--ci-shard=${{ matrix.shard }}/${{ github.event_name == 'pull_request' && 12 || 8 }}"):
        require(command.count(flag) == 1, f"ordinary workflow command missing unique {flag}")
    require(ordinary.get("timeout-minutes") == (
                "${{ github.event_name == 'pull_request' && 90 || 120 }}"),
            "ordinary job must retain 90-minute PR and 120-minute main/manual limits")
    signals = [(name, step) for name, job in jobs.items() for step in job.get("steps", [])
               if "--ci-lane=" + signal_lane in step.get("run", "")]
    require(len(signals) == 1 and signals[0][0] == "python-tests",
            "signal module must have exactly one owner in the existing shard job")
    signal_step = signals[0][1]
    require(signal_step.get("if") == "${{ !cancelled() && matrix.shard == 1 }}"
            and signal_step.get("timeout-minutes") == "3"
            and signal_step.get("continue-on-error", "false") == "false"
            and signal_step.get("env", {}).get("PYTEST_DISABLE_PLUGIN_AUTOLOAD") == "1"
            and "-p no:xdist" in signal_step["run"] and signal_file in signal_step["run"]
            and ordinary["steps"].index(signal_step) > ordinary["steps"].index(ordinary_steps[0]),
            "isolated signal owner must follow the shard with its guard and step limit")

    return rosters, {"pull_request": pr_shards, "push": main_shards,
                     "workflow_dispatch": main_shards}


def audit(nodes):
    import yaml
    from utils.pytest_shard import (
        CI_EVENTS, DEDICATED_CASE_LANES, FULL_STALLED_ADMISSION, STALLED_ADMISSION_FILE,
        SIGNAL_LANE, SIGNAL_FILE,
        _estimates, ordinary_assignments, ordinary_weights, partition_lanes, read_weights,
    )
    from tests import test_native_execution_ci_v2 as oracle
    from data_sheets_schema.native_execution_registration_v2 import required_checks

    require(Path(read_weights.__code__.co_filename).resolve() == ROOT / "utils/pytest_shard.py"
            and Path(required_checks.__code__.co_filename).resolve()
            == ROOT / "src/data_sheets_schema/native_execution_registration_v2.py"
            and oracle.ROOT == ROOT,
            "audit imports must come from this worktree")
    require(set(CI_EVENTS) == {"pull_request", "push", "workflow_dispatch"}
            and STALLED_ADMISSION_FILE == ADMISSION_FILE and FULL_STALLED_ADMISSION == FULL,
            "shared event/node identifiers differ from the reviewed target")
    registration_path = "src/data_sheets_schema/native_execution_registration_v2.py"
    baseline_registration = subprocess.check_output(
        ["git", "show", "origin/main:" + registration_path], cwd=ROOT, timeout=20)
    require(registration_shape((ROOT / registration_path).read_bytes())
            == registration_shape(baseline_registration),
            "registration module differs from origin/main outside the required_checks "
            "and _authorizations bodies")
    workflow_path = ROOT / ".github/workflows/main.yaml"
    workflow = yaml.load(workflow_path.read_text(), Loader=yaml.BaseLoader)
    rosters, event_shards = workflow_roster(workflow, DEDICATED_CASE_LANES, SIGNAL_LANE, SIGNAL_FILE)
    weights = read_weights(ROOT / "utils/ci_test_durations.json",
                           estimates_path=ROOT / "utils/ci_scheduling_estimates.json")
    collected = Counter(nodes)
    require(collected[FAST] == collected[FULL] == 1,
            "the focused and full admission nodes must each collect once")
    signal_nodes = [node for node in nodes if node.split("::", 1)[0] == SIGNAL_FILE]
    require(signal_nodes and all(collected[node] == 1 for node in signal_nodes),
            "signal module must be nonempty with each collected node exactly once")
    native_nodes = [DEDICATED_CASE_LANES[lane] for lane in rosters["native-public-long"]]
    events = {}
    for event, indices in event_shards.items():
        required = required_checks(event)
        actual_checks = oracle._checks_from_workflows(event)
        require("test" in required and Counter(actual_checks) == Counter(required),
                f"actual workflow roster differs from unchanged native roster: {event}")
        split = partition_lanes(nodes, event=event)
        require(split[SIGNAL_LANE] == signal_nodes
                and not set(signal_nodes).intersection(split["ordinary"]),
                f"signal file must remain entirely in its isolated step: {event}")
        require(split["ordinary"].count(FAST) == 1
                and split["ordinary"].count(FULL) == (event != "pull_request"),
                f"wrong ordinary fast/full eligibility: {event}")
        active_jobs = [job for job in CASE_JOBS
                       if event != "pull_request" or job != "native-public-long"]
        active_lanes = [lane for job in active_jobs for lane in rosters[job]]
        assignments = ordinary_assignments(split["ordinary"], len(indices), weights, event=event)
        selected_files = {node.split("::", 1)[0] for node in split["ordinary"]}
        require(set(assignments) == selected_files and set(assignments.values()) <= set(indices),
                f"ordinary file assignment coverage changed: {event}")
        # The scheduler derives fallback costs from the complete eligible file
        # census before reserving the admission file and balancing the rest.
        costs = _estimates(selected_files, ordinary_weights(weights, event=event))
        shards = {index: [node for node in split["ordinary"]
                          if assignments[node.split("::", 1)[0]] == index] for index in indices}
        owned = Counter(node for shard in shards.values() for node in shard)
        require(owned[FAST] == 1 and owned[FULL] == (event != "pull_request"),
                f"ordinary admission ownership failed: {event}")
        for lane in active_lanes:
            owned.update(split[lane])
        owned.update(signal_nodes)
        omitted = [*native_nodes, FULL] if event == "pull_request" else []
        expected = collected - Counter(omitted)
        require(owned == expected, f"event partition changed collected multiplicities: {event}")
        # Ordinary labels can repeat in the actual collection. Preserve every
        # occurrence, while requiring all occurrences to share a single owner.
        groups = {f"ordinary-{index}": shard for index, shard in shards.items()}
        groups.update({f"dedicated-{lane}": split[lane] for lane in active_lanes})
        groups["isolated-signal-step"] = signal_nodes
        owners = {}
        for owner, members in groups.items():
            for node in set(members):
                owners.setdefault(node, set()).add(owner)
        require(all(len(owner_set) == 1 for owner_set in owners.values()),
                f"node label has multiple lane/shard owners: {event}")
        require(owned[FAST] == 1 and owned[FULL] == (event != "pull_request"),
                f"wrong fast/full event counts: {event}")
        shard_files = {index: sorted(path for path, owner in assignments.items() if owner == index)
                       for index in indices}
        loads = {index: sum(costs[path] for path in paths) for index, paths in shard_files.items()}
        reserved = None
        if event != "pull_request":
            require(shard_files[1] == [ADMISSION_FILE] and costs[ADMISSION_FILE] >= 6000,
                    f"main/manual admission shard must be exclusive with a 6000-second minimum estimate: {event}")
            require(all(2 <= owner <= 8 for path, owner in assignments.items() if path != ADMISSION_FILE),
                    f"remaining ordinary files must be assigned to shards 2 through 8: {event}")
            reserved = {
                "index": 1, "files": shard_files[1], "nodeids": shards[1],
                "scheduling_estimate_seconds": costs[ADMISSION_FILE],
                "historical_max_seconds": HISTORICAL_MAX_SECONDS,
                "historical_source": "issue 6453 CI observations: 3410-4994 seconds",
                "estimate_above_historical_max_seconds": costs[ADMISSION_FILE] - HISTORICAL_MAX_SECONDS,
                "job_timeout_seconds": 7200,
                "estimate_headroom_before_isolated_signal_and_setup_seconds": 7200 - costs[ADMISSION_FILE],
                "signal_step_limit_seconds": 180,
                "headroom_after_signal_before_setup_seconds": 7200 - costs[ADMISSION_FILE] - 180,
                "setup_observed_by_this_helper": False,
                "runtime_guarantee": False,
            }
        events[event] = {
            "profile": "full",
            "ordinary_shard_counts": {index: len(shard) for index, shard in shards.items()},
            "ordinary_file_assignments": assignments, "active_case_jobs": active_jobs,
            "active_dedicated_lanes": active_lanes, "omitted_nodeids": omitted,
            "expected_count": sum(expected.values()), "owned_count": sum(owned.values()),
            "distinct_nodeid_count": len(owned),
            "duplicate_label_count": sum(count > 1 for count in owned.values()),
            "repeated_occurrence_count": sum(count - 1 for count in owned.values()),
            "expected_counter_sha256": counter_digest(expected), "owned_counter_sha256": counter_digest(owned),
            "exactly_once_per_occurrence": True, "single_owner_per_label": True,
            "aggregate_check_required": True,
            "signal_step_owner": "python-tests / shard 1",
            "signal_nodeids": signal_nodes, "signal_case_occurrences": len(signal_nodes),
            "signal_step_timeout_seconds": 180,
            "native_roster_matches_workflows": True, "required_checks": list(required),
            "fast_count": owned[FAST], "full_count": owned[FULL],
            "fast_ordinary_shard": assignments[FAST.split("::", 1)[0]],
            "full_ordinary_shard": assignments[ADMISSION_FILE] if event != "pull_request" else None,
            "reserved_shard": reserved,
            "ordinary_file_estimates_seconds": costs,
            "ordinary_shard_estimated_load_seconds": loads,
            "other_seven_shard_estimated_load_seconds": {
                index: loads[index] for index in indices if index != 1
            } if event != "pull_request" else None,
            "load_estimate_scope": "sum of file scheduling estimates; excludes setup and is not a runtime guarantee",
        }
    inputs = [".github/workflows/main.yaml", ".github/workflows/large-files.yaml", "utils/pytest_shard.py",
              "utils/ci_test_durations.json", "utils/ci_scheduling_estimates.json",
              "tests/test_native_admission_failure.py",
              registration_path, "tests/test_native_execution_ci_v2.py", "utils/pytest_signal_lane.py",
              str(Path(__file__).resolve().relative_to(ROOT))]
    return {"status": "passed", "collection_count": len(nodes),
            "collection_distinct_count": len(collected),
            "duplicate_label_count": sum(count > 1 for count in collected.values()),
            "repeated_occurrence_count": len(nodes) - len(collected),
            "duplicate_nodeid_counts": {node: count for node, count in collected.items() if count > 1},
            "collection_counter_sha256": counter_digest(collected),
            "input_sha256": {name: digest(ROOT / name) for name in inputs},
            "registration_unchanged_from_origin_main_outside_blanked_bodies": True,
            "registration_blanked_function_bodies": list(BLANKED_FUNCTIONS),
            "source_commit": subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True, timeout=20).strip(),
            "origin_main": subprocess.check_output(
                ["git", "rev-parse", "origin/main"], cwd=ROOT, text=True, timeout=20).strip(),
            "workflow_case_rosters": rosters, "dedicated_nodeids": DEDICATED_CASE_LANES,
            "events": events, "executed_test_cases": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / ".temp/designb-20261206/lanes")
    parser.add_argument("--timeout", type=float, default=180)
    args = parser.parse_args()
    require(0 < args.timeout < float("inf"), "timeout must be finite and positive")
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    sys.pycache_prefix = str(output / "pycache")
    sys.path[:0] = [str(ROOT), str(ROOT / "src")]
    try:
        result = audit(collect(output, args.timeout))
    except Exception as error:
        write_json(output / "audit.json", {"status": "failed", "error": str(error),
                                          "traceback": traceback.format_exc()})
        raise
    write_json(output / "audit.json", result)
    print(json.dumps({"status": result["status"], "collected": result["collection_count"],
                      "distinct": result["collection_distinct_count"],
                      "duplicate_labels": result["duplicate_label_count"],
                      "output": str(output), "events": {
                          event: {key: value[key] for key in ("owned_count", "fast_count", "full_count")}
                          for event, value in result["events"].items()}}, sort_keys=True))


if __name__ == "__main__":
    main()
