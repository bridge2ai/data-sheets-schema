"""A CI split must execute every test exactly once and retain failures."""

from collections import Counter
from itertools import chain, product
from pathlib import Path
import os
import json
import re
import shlex
import subprocess
import sys
import xml.etree.ElementTree as ET

import pytest
import yaml

from utils.pytest_shard import (
    API_CASE_LANES, SG2_CASE_LANES, NATIVE_CASE_LANES, DEDICATED_CASE_LANES, DEDICATED_FILE_LANES,
    CI_EVENTS, STALLED_ADMISSION_FILE, FULL_STALLED_ADMISSION, STALLED_ADMISSION_SECONDS,
    balanced_files, ordinary_assignments, ordinary_weights, partition_lanes, read_weights, shard_for,
)
from utils.pytest_signal_lane import SIGNAL_FILE, SIGNAL_LANE


ROOT = Path(__file__).resolve().parents[1]
LONG_NATIVE_LANES = ('native-public-correction', 'native-public-variant', 'native-public-pending')
SHORT_NATIVE_LANES = tuple(lane for lane in NATIVE_CASE_LANES if lane not in LONG_NATIVE_LANES)
# Design B (2026-12-06): one main/manual-only matrix owns all native lanes (64
# since #6615), the former PR cases in their order followed by the three long cases.
MAIN_NATIVE_LANES = (*SHORT_NATIVE_LANES, *LONG_NATIVE_LANES)
NATIVE_TIMEOUT = "${{ startsWith(matrix.case, 'native-public-') && 300 || 60 }}"
FULL_WORKER_IF = "${{ !cancelled() && (needs.ci-profile.result != 'success' || needs.ci-profile.outputs.profile != 'report') }}"
# The aggregate is cancelled with its run, like the workers, so a superseded run
# does not wait for a runner (#6571).
FULL_GATE_IF = FULL_WORKER_IF
FAST_STALLED_ADMISSION = ('tests/test_native_admission_failure.py::'
                          'test_shared_engine_stalled_admission_publishes_and_stops_timing')


def _workflow_step(job, name):
    matches = [step for step in job["steps"] if step.get("name") == name]
    assert len(matches) == 1, name
    return matches[0]


def _run(root, *args):
    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join((str(ROOT), str(ROOT / "src")))
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-p", "xdist", "-p", "utils.pytest_shard", "-q",
         "-p", "no:cacheprovider", *args], cwd=root, env=env,
        capture_output=True, text=True, timeout=90,
    )


def _run_signal(root, *args, path=SIGNAL_FILE):
    env = dict(os.environ, PYTHONPATH=os.pathsep.join((str(ROOT), str(ROOT / "src"))),
               PYTEST_DISABLE_PLUGIN_AUTOLOAD="1", PYTEST_ADDOPTS="", PYTEST_PLUGINS="")
    return subprocess.run(
        [sys.executable, "-m", "pytest", path, "-p", "no:xdist", "-p", "utils.pytest_shard",
         "-p", "no:cacheprovider", "-q", f"--ci-lane={SIGNAL_LANE}", *args],
        cwd=root, env=env, capture_output=True, text=True, timeout=30)


def _cases(path):
    return Counter((case.attrib["classname"], case.attrib["name"])
                   for case in ET.parse(path).iter("testcase"))


def _assert_complete_partition(tmp_path, weighted, total, lanes=False):
    # Include both pytest filename conventions, classes, parameterization,
    # a corpus marker and a skip. Assignment must not depend on worker ID.
    (tmp_path / "pytest.ini").write_text("[pytest]\nmarkers = corpus: corpus check\n")
    # Forty-three files populate every hash bucket at both D147 partition sizes
    # (twenty-one filled only eleven of twelve).
    for number in range(43):
        name = f"test_{number}.py" if number % 2 else f"{number}_test.py"
        (tmp_path / name).write_text(
            "import pytest\n"
            "@pytest.mark.corpus\n"
            "@pytest.mark.parametrize('x', ['first', 'nested::value'])\n"
            "def test_values(x): assert x\n"
            "class TestGroup:\n"
            "    def test_method(self): assert True\n"
            "@pytest.mark.skip(reason='fixture skip')\n"
            "def test_skip(): pass\n"
        )
    if lanes:
        _lane_fixture(tmp_path)
    whole = _run(tmp_path, "--junitxml=all.xml")
    assert whole.returncode == 0, whole.stdout + whole.stderr
    expected = _cases(tmp_path / "all.xml")
    assert sum(expected.values()) == (184 + len(DEDICATED_CASE_LANES) if lanes else 172)
    flags = []
    if weighted:
        # Only about half the files have timings. Untimed files must still run;
        # obsolete timing entries must never become collected tests.
        weights = {f"{number}_test.py": number + 1 for number in range(0, 43, 2)}
        weights["test_removed.py"] = 10000
        timing = tmp_path / "timings.json"
        timing.write_text(json.dumps({"schema_version": 1, "file_seconds": weights}))
        flags = [f"--ci-shard-timings={timing}"]
    if lanes:
        flags.append("--ci-lane=ordinary")
    actual = Counter()
    for index in range(1, total + 1):
        result = _run(tmp_path, f"--ci-shard={index}/{total}", "-n", "2", "--maxprocesses=2",
                      "--dist=load", "--maxschedchunk=1", *flags, f"--junitxml=shard-{index}.xml")
        assert result.returncode == 0, result.stdout + result.stderr
        actual.update(_cases(tmp_path / f"shard-{index}.xml"))
    if lanes:
        for lane in DEDICATED_CASE_LANES:
            result = _run(tmp_path, f"--ci-lane={lane}", f"--junitxml={lane}.xml")
            assert result.returncode == 0, result.stdout + result.stderr
            cases = _cases(tmp_path / f"{lane}.xml")
            assert sum(cases.values()) == 1
            actual.update(cases)
        result = _run_signal(tmp_path, "--junitxml=signals.xml")
        assert result.returncode == 0, result.stdout + result.stderr
        cases = _cases(tmp_path / "signals.xml")
        assert sum(cases.values()) == 3
        actual.update(cases)
    assert actual == expected
    if lanes:
        # Existing ordinary parameter IDs may collide; both occurrences run.
        assert max(actual.values()) == 2
    else:
        assert set(actual.values()) == {1}


@pytest.mark.parametrize("weighted", [False, True])
def test_shards_cover_the_real_collection_exactly_once_with_xdist(tmp_path, weighted):
    _assert_complete_partition(tmp_path, weighted, 12)


@pytest.mark.parametrize("weighted", [False, True])
def test_main_shards_retain_the_same_complete_collection(tmp_path, weighted):
    _assert_complete_partition(tmp_path, weighted, 8)


def test_one_long_case_starts_before_a_file_with_many_short_cases(tmp_path):
    (tmp_path / "test_many.py").write_text("\n".join(
        f"def test_{i}(): pass" for i in range(12)))
    (tmp_path / "test_single.py").write_text("def test_expensive(): pass\n")
    (tmp_path / "timings.json").write_text(json.dumps({
        "schema_version": 1,
        "file_seconds": {"test_many.py": 12, "test_single.py": 10}}))
    result = _run(tmp_path, "--collect-only", "--ci-shard=1/1",
                  "--ci-shard-timings=timings.json")
    assert result.returncode == 0, result.stdout + result.stderr
    collected = [line for line in result.stdout.splitlines() if "::test_" in line]
    assert collected[0] == "test_single.py::test_expensive"
    assert collected[1:] == [f"test_many.py::test_{i}" for i in range(12)]


@pytest.mark.parametrize("value", ["0/4", "5/4", "1/0", "1", "one/four", "1/4/5"])
def test_invalid_shard_is_a_usage_error(tmp_path, value):
    result = _run(tmp_path, f"--ci-shard={value}")
    assert result.returncode == 4
    assert "--ci-shard must be" in result.stderr


@pytest.mark.parametrize("weighted", [False, True])
def test_failure_and_empty_selection_cannot_pass(tmp_path, weighted):
    (tmp_path / "test_failure.py").write_text("def test_failure(): assert False\n")
    owning = shard_for("test_failure.py::test_failure", 2)
    flags = []
    if weighted:
        (tmp_path / "timings.json").write_text(json.dumps(
            {"schema_version": 1, "file_seconds": {"test_failure.py": 1}}))
        flags = ["--ci-shard-timings=timings.json"]
        owning = balanced_files(["test_failure.py"], 2, {"test_failure.py": 1})["test_failure.py"]
    result = _run(tmp_path, f"--ci-shard={owning}/2", "-n", "2", *flags)
    assert result.returncode == 1, result.stdout + result.stderr
    empty = _run(tmp_path, f"--ci-shard={3 - owning}/2", *flags)
    assert empty.returncode == 5, empty.stdout + empty.stderr


def test_measured_partition_is_order_independent_and_reduces_estimated_imbalance():
    weights = read_weights(ROOT / "utils/ci_test_durations.json")
    assigned = balanced_files(weights, 8, weights)
    assert assigned == balanced_files(reversed(list(weights)), 8, weights)
    assert set(assigned) == set(weights)
    previous, balanced = [0.0] * 8, [0.0] * 8
    for path, seconds in weights.items():
        previous[shard_for(path, 8) - 1] += seconds
        balanced[assigned[path] - 1] += seconds
    assert max(balanced) < max(previous) * .8
    assert max(balanced) / min(balanced) < 1.05


@pytest.mark.parametrize("payload", ["{}", "not json", '{"schema_version":1,"file_seconds":{}}',
    '{"schema_version":true,"file_seconds":{"test_a.py":1}}',
    '{"schema_version":1,"file_seconds":{"test_a.py":-1}}',
    '{"schema_version":1,"file_seconds":{"test_a.py":NaN}}',
    '{"schema_version":1,"file_seconds":{"test_a.py":true}}',
    '{"schema_version":1,"file_seconds":{"test_a.py":1,"test_a.py":2}}'])
def test_invalid_explicit_timing_data_is_a_usage_error_before_tests(tmp_path, payload):
    (tmp_path / "test_must_not_run.py").write_text("def test_broken(): assert False\n")
    (tmp_path / "timings.json").write_text(payload)
    result = _run(tmp_path, "--ci-shard=1/4", "--ci-shard-timings=timings.json")
    assert result.returncode == 4, result.stdout + result.stderr
    assert "invalid --ci-shard-timings" in result.stderr


def test_optional_ci_group_keeps_the_same_non_theme_dev_requirements():
    try:
        import tomllib
    except ModuleNotFoundError:  # Python 3.9 and 3.10
        import tomli as tomllib

    with (ROOT / "pyproject.toml").open("rb") as stream:
        groups = tomllib.load(stream)["tool"]["poetry"]["group"]
    dev = groups["dev"]["dependencies"]
    pilot = groups["ci-tests"]["dependencies"]
    assert groups["ci-tests"]["optional"] is True
    assert dev.keys() - pilot.keys() == {"mkdocs-material", "mkdocs-mermaid2-plugin"}
    assert pilot.keys() - dev.keys() == {"mkdocs"}
    assert all(dev[name] == pilot[name] for name in dev.keys() & pilot.keys())


def test_ordinary_pr_shard_12_is_the_only_dependency_profile_override():
    action = yaml.safe_load((ROOT / ".github/actions/setup-project/action.yml").read_text())
    assert action["inputs"]["dependency-profile"]["default"] == "full"
    overrides = []
    for workflow in ("main.yaml", "deploy-docs.yaml", "manual-deploy.yml"):
        jobs = yaml.safe_load((ROOT / ".github/workflows" / workflow).read_text())["jobs"]
        for job, config in jobs.items():
            for step in config.get("steps", []):
                if step.get("uses") == "./.github/actions/setup-project" and "dependency-profile" in step["with"]:
                    overrides.append((workflow, job, step["with"]["dependency-profile"]))
    assert overrides == [("main.yaml", "python-tests",
                          "${{ github.event_name == 'pull_request' && matrix.shard == 12 && 'without-docs-theme' || 'full' }}")]


def test_aggregate_check_rejects_failed_cancelled_and_skipped_dependencies(tmp_path):
    workflow = yaml.safe_load((ROOT / ".github/workflows/main.yaml").read_text())
    gate = workflow["jobs"]["test"]
    # Cancelled with its run: a superseded run must not hold up the next one (#6571).
    assert gate["if"] == FULL_GATE_IF
    # A routing edit must not bring back always() by accident (#6571).
    assert "!cancelled()" in gate["if"] and "always()" not in gate["if"]
    assert set(gate["needs"]) == {
        "python-tests", "api-completion", "sg2-completion",
        "offline-canary", "offline-audit", "offline-evaluation", "schema-examples", "native-public-long",
        "ci-profile",
    }
    assert "NATIVE_RESULT" not in gate["steps"][0]["env"]
    step = gate["steps"][0]
    assert step["env"]["LONG_NATIVE_RESULT"] == "${{ needs.native-public-long.result }}"
    conditional = step["run"].split('if [ "$EVENT_NAME" = pull_request ]; then\n', 1)[1]
    pull_branch, other_branch = conditional.split("\nelse\n", 1)
    other_branch = other_branch.split("\nfi", 1)[0]
    assert [line.strip() for line in pull_branch.splitlines()].count('test "$LONG_NATIVE_RESULT" = skipped') == 1
    assert [line.strip() for line in other_branch.splitlines()].count('test "$LONG_NATIVE_RESULT" = success') == 1
    original_needs = [job for job in gate["needs"] if job not in ("native-public-long", "ci-profile")]
    statuses = ("success", "failure", "cancelled", "skipped")
    for event in ("pull_request", "push", "workflow_dispatch"):
        inputs, expected, combinations = [], [], []
        expected_build = "skipped" if event == "pull_request" else "success"
        # Preserve the complete seven-dependency truth table (eight before
        # Design B removed the PR native matrix), with the main/manual native
        # dependency satisfied, without multiplying by four.
        existing = (dict(zip(original_needs, outcomes), **{"native-public-long": expected_build})
                    for outcomes in product(statuses, repeat=len(original_needs)))
        wrong_long = []
        for status in statuses:
            if status != expected_build:
                results = dict.fromkeys(original_needs, "success")
                results["schema-examples"] = expected_build
                wrong_long.append({**results, "native-public-long": status})
        for results in chain(existing, wrong_long):
            expressions = {"${{ github.event_name }}": event,
                           "${{ toJSON(github.event.pull_request.changed_files) }}": "1" if event == "pull_request" else "null",
                           "${{ needs.ci-profile.result }}": "success" if event == "pull_request" else "skipped",
                           "${{ needs.ci-profile.outputs.profile }}": "full" if event == "pull_request" else ""}
            expressions.update({f"${{{{ needs.{job}.result }}}}": result
                                for job, result in results.items()})
            # Exercise the actual workflow bindings; a duplicated needs source
            # must fail even when the shell script itself is correct.
            bindings = {name: expressions[value] for name, value in step["env"].items()}
            inputs.append("export " + " ".join(f"{name}={shlex.quote(value)}"
                                               for name, value in bindings.items()))
            expected.append(
                all(results[job] == "success" for job in
                    ("python-tests", "api-completion", "sg2-completion",
                     "offline-canary", "offline-audit", "offline-evaluation"))
                and results["schema-examples"] == expected_build
                and results["native-public-long"] == expected_build
            )
            combinations.append(results)
        # Preserve the exhaustive truth table without 49,152 shell startups.
        # The subshell is an unconditional command: placing it in `if` or `||`
        # would disable errexit inside the very gate we intend to exercise.
        harness = ('while IFS= read -r bindings; do\n(\neval "$bindings"\nset -e\n'
                   + step["run"] + '\n) >/dev/null 2>&1\nprintf "%s\\n" "$?"\ndone\n')
        env = {key: value for key, value in os.environ.items()
               if not key.endswith("_RESULT") and key != "EVENT_NAME"}
        result = subprocess.run(["bash", "-c", harness], cwd=tmp_path, env=env,
                                input="\n".join(inputs) + "\n", capture_output=True,
                                text=True, timeout=900)
        assert result.returncode == 0, result.stderr
        actual = result.stdout.splitlines()
        assert len(actual) == len(expected)
        for code, passed, combination in zip(actual, expected, combinations):
            assert (code == "0") == passed, (event, combination, code)


@pytest.mark.parametrize("event", ["pull_request", "push", "workflow_dispatch"])
def test_signal_controls_run_once_in_existing_shard_job_for_every_event(event):
    jobs = yaml.safe_load((ROOT / ".github/workflows/main.yaml").read_text())["jobs"]
    assert "replacement-signals" not in jobs
    job = jobs["python-tests"]
    step = _workflow_step(job, "Run replacement controls with one ambient OS thread")
    owners = [(name, other) for name, spec in jobs.items() for other in spec.get("steps", [])
              if f"--ci-lane={SIGNAL_LANE}" in other.get("run", "")]
    assert owners == [("python-tests", step)]
    assert job["if"] == FULL_WORKER_IF and job["needs"] == "ci-profile"
    assert "continue-on-error" not in job
    assert step["if"] == "${{ !cancelled() && matrix.shard == 1 }}"
    assert "continue-on-error" not in step
    matrix = job["strategy"]["matrix"]
    assert set(matrix) == {"python-version", "shard"}
    match = re.fullmatch(
        r"\$\{\{ fromJSON\(github\.event_name == 'pull_request' && '(\[[^']+\])' \|\| '(\[[^']+\])'\) \}\}",
        matrix["shard"])
    assert match is not None
    shards = json.loads(match[1] if event == "pull_request" else match[2])
    assert shards == list(range(1, 13 if event == "pull_request" else 9))
    scheduled = [(version, shard) for version, shard in product(matrix["python-version"], shards)
                 if shard == 1]
    assert scheduled == [("3.12", 1)]


def test_signal_workflow_step_retains_isolation_timeout_and_separate_evidence():
    job = yaml.safe_load((ROOT / ".github/workflows/main.yaml").read_text())["jobs"]["python-tests"]
    ordinary = _workflow_step(job, "Run the suite shard including corpus checks")
    step = _workflow_step(job, "Run replacement controls with one ambient OS thread")
    clean = _workflow_step(job, "Require the suite to leave notes/, tests/ and utils/ untouched")
    upload = _workflow_step(job, "Preserve test results and per-test timings")
    assert job["runs-on"] == "ubuntu-latest"
    assert step["timeout-minutes"] == 3
    assert step["env"] == {"PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
                           "PYTHONPYCACHEPREFIX": "${{ runner.temp }}/d4d-tests-pycache"}
    command = shlex.split(step["run"].replace("\\\n", " "))
    start, end = command.index("poetry"), command.index("2>&1")
    assert command[start:end] == ["poetry", "run", "python", "-m", "pytest", SIGNAL_FILE,
        "-v", "-p", "no:cacheprovider", "-p", "no:xdist", "-p", "utils.pytest_shard",
        f"--ci-lane={SIGNAL_LANE}", "--durations=25", "--junitxml=test-results/replacement-signals.xml"]
    assert command[end:] == ["2>&1", "|", "tee", "test-results/replacement-signals.log"]
    assert "--junitxml=test-results/pytest.xml" in shlex.split(ordinary["run"])
    assert "--ci-lane=ordinary" in shlex.split(ordinary["run"])
    assert job["steps"].index(ordinary) < job["steps"].index(step) < job["steps"].index(clean)
    assert clean["if"] == upload["if"] == "always()"
    assert job["steps"].index(clean) < job["steps"].index(upload)
    assert upload["uses"] == "actions/upload-artifact@v4"
    assert upload["with"] == {
        "name": "tests-py${{ matrix.python-version }}-shard${{ matrix.shard }}",
        "path": "test-results/*", "retention-days": 14}


@pytest.mark.parametrize("status", [0, 1, 4, 5, 124])
def test_signal_workflow_pipeline_preserves_pytest_failure_status_and_log(tmp_path, status):
    job = yaml.safe_load((ROOT / ".github/workflows/main.yaml").read_text())["jobs"]["python-tests"]
    step = _workflow_step(job, "Run replacement controls with one ambient OS thread")
    # Exercise the actual shell pipeline: a successful tee must not hide a
    # failed, refused, empty or timed-out pytest command. Skip/xfail conversion
    # to failure is separately exercised through the real signal-lane plugin.
    fake_poetry = ('poetry() {\n  printf "synthetic pytest exit %s\\n" "$PYTEST_STATUS"\n'
                   '  return "$PYTEST_STATUS"\n}\n')
    result = subprocess.run(["bash", "-e", "-c", fake_poetry + step["run"]], cwd=tmp_path,
                            env=dict(os.environ, PYTEST_STATUS=str(status)),
                            capture_output=True, text=True, timeout=10)
    assert result.returncode == status, result.stdout + result.stderr
    expected = f"synthetic pytest exit {status}\n"
    assert result.stdout == expected
    assert (tmp_path / "test-results/replacement-signals.log").read_text() == expected


def test_offline_canary_retains_complete_commands_and_independent_job_budget():
    """Relocation must retain every control, its environment, and required artifacts."""
    jobs = yaml.safe_load((ROOT / ".github/workflows/main.yaml").read_text())["jobs"]
    job = jobs["offline-canary"]
    assert job["runs-on"] == "ubuntu-latest"
    assert job["timeout-minutes"] == 60
    assert jobs["python-tests"]["timeout-minutes"] == "${{ github.event_name == 'pull_request' && 90 || 120 }}"
    assert job["if"] == FULL_WORKER_IF and job["needs"] == "ci-profile"
    assert "strategy" not in job
    steps = job["steps"]
    checkout, submodule, setup = steps[:3]
    assert checkout["uses"] == "actions/checkout@v5"
    assert checkout["with"]["fetch-depth"] == 0
    assert submodule["run"] == "git submodule update --init fairscape_models"
    assert setup["uses"] == "./.github/actions/setup-project"
    assert setup["with"] == {"python-version": "3.12"}

    feedback = _workflow_step(job, "Check playbook commands against the native policy")
    assert steps[3] == feedback
    assert set(feedback) == {"name", "run"}
    assert shlex.split(feedback["run"]) == [
        "poetry", "run", "python", "-B", "scripts/adhoc/check_playbook_feedback.py",
        "--junitxml=test-results/playbook-policy.xml",
    ]

    notes = "notes/matched_cborg_2026-09-13/"
    budget_files = [notes + name + ".py" for name in (
        "test_budgeted_cborg", "test_budget_amendment", "test_second_budget_amendment",
        "test_budget_amendment_chain", "test_continuation_sequence", "test_sequence_claim",
    )]
    native_files = [notes + "native_controls/" + name + ".py" for name in (
        "test_native_proxy", "test_native_launch", "test_native_command_policy",
        "test_native_readonly", "test_native_control", "test_native_history_control",
        "test_probe_native_history", "test_native_file_policy", "test_native_phase_history",
        "test_native_phase_control", "test_native_stall_policy", "test_native_stall_controls",
        "test_native_thinking_display", "test_native_response_buffer", "test_transport_probe",
        "test_audit_after_probe",
    )] + ["notes/claudecode_direct/test_direct_arm.py"]
    controls = [step for step in steps if "pytest" in step.get("run", "")]
    assert len(controls) == 2
    for step, files, report in zip(controls, (budget_files, native_files), ("budget", "native")):
        expected = ["poetry", "run", "python", "-m", "pytest", *files,
                    "-q", "-p", "no:cacheprovider", f"--junitxml=test-results/{report}.xml"]
        assert shlex.split(step["run"]) == expected
        assert "if" not in step
        # Each fixed command runs once, independently of the core shard matrix.
        owners = [name for name, spec in jobs.items() for other in spec.get("steps", [])
                  if shlex.split(other.get("run", "")) == expected]
        assert owners == ["offline-canary"]
    assert controls[0]["env"] == {"PYTHONDONTWRITEBYTECODE": "1"}
    assert controls[1]["env"] == {
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONPATH": "src:notes/matched_cborg_2026-09-13:notes/matched_cborg_2026-09-13/native_controls",
    }
    [upload] = [step for step in steps if step.get("uses", "").startswith("actions/upload-artifact@")]
    assert upload["uses"] == "actions/upload-artifact@v4"
    assert upload["if"] == "always()"
    assert upload["with"] == {
        "name": "tests-py3.12-offline-canary", "path": "test-results/*.xml", "retention-days": 14,
    }
    assert sum(step.get("with", {}).get("name") == "tests-py3.12-offline-canary"
               for spec in jobs.values() for step in spec.get("steps", [])) == 1


def _lane_fixture(root, *, body="assert True", decorator="", fixture="", target="routing-dispatch"):
    path = root / "tests/test_source_heading_runtime_api.py"
    path.parent.mkdir(exist_ok=True)
    (root / SIGNAL_FILE).write_text(
        "import pytest\n@pytest.mark.parametrize('value', [1, 2])\n"
        "def test_signal_cases(value, request):\n"
        "    assert value and not hasattr(request.config, 'workerinput')\n"
        "def test_new_signal_case_is_not_lost(request):\n"
        "    assert not hasattr(request.config, 'workerinput')\n")
    if not (root / "pytest.ini").exists():
        (root / "pytest.ini").write_text("[pytest]\n")
    text = "import pytest\n" + fixture
    for lane, node in API_CASE_LANES.items():
        name = node.split("::")[1]
        if lane == target:
            text += decorator + f"def {name}():\n    {body}\n"
        else:
            text += f"def {name}(): assert True\n"
    text += "@pytest.mark.parametrize('value', [1, 2])\ndef test_ordinary_parameter(value): assert value\n"
    text += "def test_new_ordinary_case_is_not_lost(): assert True\n"
    text += "@pytest.mark.parametrize('value', [0, '0', '00'])\n"
    text += "def test_ordinary_collision(value): assert value in (0, '0', '00')\n"
    path.write_text(text)
    (root / "tests/test_wave7_5213_d76_registration.py").write_text(
        "import pytest\n" + (fixture if target.startswith("sg2-") else "") +
        "@pytest.mark.parametrize('mode', ['none', 'conventional', 'explicit'])\n"
        + (decorator if target.startswith("sg2-") else "")
        + "def test_sg2_root_launch_completes_and_records_registered_paths(mode):\n    "
        + (body if target.startswith("sg2-") else "assert mode") + "\n"
    )
    # Preserve exact real parameter IDs, including spaces and dots. Group by
    # function so parameterized nodes are collected once rather than overwritten.
    groups = {}
    for lane, node in NATIVE_CASE_LANES.items():
        relative, case = node.split("::")
        name, bracket, parameter = case.partition("[")
        groups.setdefault(relative, {}).setdefault(name, []).append(
            (lane, parameter[:-1] if bracket else None))
    for relative, functions in groups.items():
        own_file = any(lane == target for cases in functions.values() for lane, _ in cases)
        text = "import pytest\n" + (fixture if own_file else "")
        for name, cases in functions.items():
            own = any(lane == target for lane, _ in cases)
            if cases[0][1] is not None:
                ids = [parameter for _, parameter in cases]
                text += f"@pytest.mark.parametrize('case_id', {ids!r}, ids={ids!r})\n"
                args = "case_id"
            else:
                args = ""
            text += (decorator if own else "") + f"def {name}({args}):\n    "
            text += (body if own else "assert True") + "\n"
        (root / relative).write_text(text)
    # The real admission file's two cases plus one other ordinary case (the real
    # file's v1 stalled-launch test until #6615 removed it with the v1 launch).
    # The full path is no longer generated from a dedicated lane declaration.
    (root / STALLED_ADMISSION_FILE).write_text(
        "def test_other_ordinary_admission_case(): pass\n"
        f"def {FAST_STALLED_ADMISSION.split('::', 1)[1]}(): pass\n"
        f"def {FULL_STALLED_ADMISSION.split('::', 1)[1]}(): pass\n")
    return path


@pytest.mark.parametrize("total", [8, 12])
@pytest.mark.parametrize("weighted", [False, True])
def test_explicit_lanes_and_real_shards_equal_full_default_collection(tmp_path, total, weighted):
    _assert_complete_partition(tmp_path, weighted, total, lanes=True)


def test_lane_partition_is_complete_order_preserving_and_strict():
    ordinary = ["test_new.py::test_a[param]", "tests/test_source_heading_runtime_api.py::test_new"]
    signal_nodes = [SIGNAL_FILE + "::test_first", SIGNAL_FILE + "::test_future[param]"]
    nodes = [ordinary[0], *DEDICATED_CASE_LANES.values(), *signal_nodes, ordinary[1]]
    split = partition_lanes(nodes)
    assert split["ordinary"] == ordinary
    assert split[SIGNAL_LANE] == signal_nodes
    assert Counter(node for group in split.values() for node in group) == Counter(nodes)
    repeated = nodes + [ordinary[0]]
    preserved = partition_lanes(repeated)
    assert preserved["ordinary"] == ordinary + [ordinary[0]]
    assert Counter(node for group in preserved.values() for node in group) == Counter(repeated)
    owners = {node: [lane for lane, group in preserved.items() if node in group]
              for node in repeated}
    assert all(len(lanes) == 1 for lanes in owners.values())
    for changed in (nodes[:1] + nodes[2:], nodes + [nodes[1]],
                    [node for node in nodes if node not in signal_nodes], nodes + signal_nodes[:1]):
        with pytest.raises(pytest.UsageError):
            partition_lanes(changed)


def _signal_fixture(root, source):
    (root / "pytest.ini").write_text("[pytest]\n")
    path = root / SIGNAL_FILE
    path.parent.mkdir(exist_ok=True)
    path.write_text("import pytest\n" + source)
    return path


def test_signal_file_lane_runs_all_new_nodes_and_emits_guard_evidence(tmp_path):
    _lane_fixture(tmp_path)
    result = _run_signal(tmp_path, "--junitxml=signals.xml")
    assert result.returncode == 0, result.stdout + result.stderr
    assert sum(_cases(tmp_path / "signals.xml").values()) == 3
    assert "checks_before=3; checks_after=3; max_threads_observed=1" in result.stdout
    assert ("Linux /proc/self/task" if sys.platform == "linux" else "non-Linux Python-only") in result.stdout


@pytest.mark.parametrize("arguments,path", [
    (["-k", "test_one"], SIGNAL_FILE), (["-m", "signal"], SIGNAL_FILE),
    (["--lf"], SIGNAL_FILE), (["--stepwise"], SIGNAL_FILE),
    (["--ci-shard=1/12"], SIGNAL_FILE), (["--ci-shard-timings=absent.json"], SIGNAL_FILE),
    (["--ci-event=push"], SIGNAL_FILE),
    ([], SIGNAL_FILE + "::test_one"), ([], "tests"),
])
def test_signal_lane_refuses_partial_or_sharded_invocations(tmp_path, arguments, path):
    _signal_fixture(tmp_path, "def test_one(): assert False, 'must not execute'\n")
    result = _run_signal(tmp_path, *arguments, path=path)
    assert result.returncode == 4, result.stdout + result.stderr
    assert "must not execute" not in result.stdout


@pytest.mark.parametrize("body,decorator,fixture,flags,code", [
    ("assert False", "", "", [], 1),
    ("pytest.skip('required')", "", "", [], 1),
    ("assert False", "@pytest.mark.xfail\n", "", [], 1),
    ("assert True", "@pytest.mark.xfail(strict=False)\n", "", [], 1),
    ("assert True", "@pytest.mark.usefixtures('broken')\n",
     "@pytest.fixture\ndef broken(): raise RuntimeError('setup')\n", [], 1),
    ("assert True", "@pytest.mark.usefixtures('broken')\n",
     "@pytest.fixture\ndef broken():\n    yield\n    raise RuntimeError('teardown')\n", [], 1),
    ("assert True", "", "", ["--collect-only"], 1),
    ("pytest.exit('earlier failure', returncode=17)", "", "", [], 17),
])
def test_signal_file_requires_every_unqualified_outcome(tmp_path, body, decorator, fixture, flags, code):
    _signal_fixture(tmp_path, fixture + decorator + "def test_one():\n    " + body + "\n")
    result = _run_signal(tmp_path, *flags)
    assert result.returncode == code, result.stdout + result.stderr


def test_signal_lane_rejects_plugin_deselection_and_duplicate_collection(tmp_path):
    _signal_fixture(tmp_path, "def test_one(): pass\ndef test_two(): pass\n")
    (tmp_path / "conftest.py").write_text(
        "def pytest_collection_modifyitems(items):\n    items.pop()\n")
    result = _run_signal(tmp_path)
    assert result.returncode == 4, result.stdout + result.stderr
    assert "without filtering" in result.stderr
    (tmp_path / "conftest.py").write_text(
        "def pytest_collection_modifyitems(items):\n    items.append(items[0])\n")
    result = _run_signal(tmp_path)
    assert result.returncode == 4, result.stdout + result.stderr


def test_signal_lane_refuses_autoload_and_explicit_xdist(tmp_path):
    _signal_fixture(tmp_path, "def test_one(): assert False, 'must not execute'\n")
    result = _run(tmp_path, SIGNAL_FILE, f"--ci-lane={SIGNAL_LANE}")
    assert result.returncode == 4, result.stdout + result.stderr
    assert "signal lane requires PYTEST_DISABLE_PLUGIN_AUTOLOAD=1" in result.stderr or "forbids xdist" in result.stderr
    result = _run_signal(tmp_path, "-p", "xdist.plugin")
    assert result.returncode == 4, result.stdout + result.stderr
    assert "forbids xdist" in result.stderr


@pytest.mark.parametrize("when", ["before", "after"])
def test_signal_guard_rejects_ambient_and_surviving_threads(tmp_path, when):
    setup = "start()" if when == "before" else "pass"
    call = "raise AssertionError('body should not run')" if when == "before" else "start()"
    _signal_fixture(tmp_path,
        "import threading\nstop = threading.Event()\nworker = None\n"
        "def start():\n    global worker\n"
        "    worker = threading.Thread(target=stop.wait)\n    worker.start()\n"
        "@pytest.fixture(autouse=True)\ndef background():\n    " + setup + "\n"
        "    yield\n    stop.set()\n    if worker: worker.join(5)\n"
        "def test_one():\n    " + call + "\n")
    result = _run_signal(tmp_path)
    assert result.returncode == 1, result.stdout + result.stderr
    assert "signal lane requires" in result.stdout
    assert "max_threads_observed=2" in result.stdout
    assert "body should not run" not in result.stdout


def test_signal_guard_is_inactive_without_its_lane(tmp_path):
    _signal_fixture(tmp_path,
        "import threading\n"
        "@pytest.fixture(autouse=True)\ndef background():\n"
        "    stop = threading.Event()\n    thread = threading.Thread(target=stop.wait)\n"
        "    thread.start()\n    yield\n    stop.set()\n    thread.join(5)\n"
        "def test_one(): assert True\n")
    result = _run(tmp_path, SIGNAL_FILE)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "signal-lane guard evidence" not in result.stdout


@pytest.mark.parametrize("names", [[], ["7", "8"], ["invalid"], ["7", "7"], ["8"]])
def test_linux_guard_refuses_any_roster_except_main_task(monkeypatch, names):
    from types import SimpleNamespace
    from utils import pytest_signal_lane as guard
    monkeypatch.setattr(guard.sys, "platform", "linux")
    monkeypatch.setattr(guard.os, "getpid", lambda: 7)
    monkeypatch.setattr(guard.Path, "iterdir", lambda path: iter(SimpleNamespace(name=name) for name in names))
    with pytest.raises(RuntimeError, match="exactly one Linux OS task"):
        guard.require_single_thread()


def test_linux_guard_uses_os_tasks_and_fails_closed_when_unreadable(monkeypatch):
    from types import SimpleNamespace
    from utils import pytest_signal_lane as guard
    monkeypatch.setattr(guard.sys, "platform", "linux")
    monkeypatch.setattr(guard.os, "getpid", lambda: 7)
    monkeypatch.setattr(guard.threading, "enumerate", lambda: pytest.fail("Python roster used on Linux"))
    seen = []
    def tasks(path):
        assert str(path) == "/proc/self/task"
        return iter([SimpleNamespace(name="7")])
    monkeypatch.setattr(guard.Path, "iterdir", tasks)
    guard.require_single_thread(seen.append)
    assert seen == [1]
    def unreadable(path):
        raise PermissionError("synthetic proc refusal")
    monkeypatch.setattr(guard.Path, "iterdir", unreadable)
    with pytest.raises(RuntimeError, match="cannot inspect Linux"):
        guard.require_single_thread()


@pytest.mark.skipif(sys.platform != "linux", reason="real Linux task census requires procfs")
def test_linux_guard_sees_receiver_hidden_from_python_registry(tmp_path):
    _signal_fixture(tmp_path,
        "import threading\n"
        "@pytest.fixture(autouse=True)\ndef hidden_thread(monkeypatch):\n"
        "    stop = threading.Event()\n    thread = threading.Thread(target=stop.wait)\n"
        "    thread.start()\n"
        "    monkeypatch.setattr(threading, 'enumerate', lambda: [threading.main_thread()])\n"
        "    yield\n    stop.set()\n    thread.join(5)\n"
        "def test_one(): raise AssertionError('body should not run')\n")
    result = _run_signal(tmp_path)
    assert result.returncode == 1, result.stdout + result.stderr
    assert "exactly one Linux OS task" in result.stdout
    assert "body should not run" not in result.stdout


@pytest.mark.parametrize("args", [
    ["--ci-lane=unknown"], ["--ci-lane=ordinary"],
    ["--ci-lane=routing-dispatch", "--ci-shard=1/4"],
    ["--ci-lane=routing-dispatch", "--ci-shard-timings=missing.json"],
    ["--ci-lane=routing-dispatch", "-n", "2"],
    ["--ci-event=unknown"],
    ["--ci-event=push", "--ci-shard=1/8", "--ci-shard-timings=missing.json"],
    ["--ci-event=push", "--ci-lane=routing-dispatch"],
    ["--ci-event=pull_request", "--ci-lane=ordinary", "--ci-shard=1/12"],
    ["--ci-event=push", "--ci-lane=ordinary", "--ci-shard=1/1", "--ci-shard-timings=missing.json"],
])
def test_invalid_lane_options_refuse_before_tests(tmp_path, args):
    _lane_fixture(tmp_path, body="assert False, 'must not execute'")
    result = _run(tmp_path, *args)
    assert result.returncode == 4, result.stdout + result.stderr
    assert "must not execute" not in result.stdout


@pytest.mark.parametrize("lane", ["ordinary", "routing-dispatch"])
def test_missing_dedicated_target_cannot_disappear_from_any_lane(tmp_path, lane):
    path = _lane_fixture(tmp_path)
    text = path.read_text().replace("test_actual_regated_report_captured_lineage", "test_renamed")
    path.write_text(text)
    flags = ["--ci-shard=1/4"] if lane == "ordinary" else []
    result = _run(tmp_path, f"--ci-lane={lane}", *flags)
    assert result.returncode == 4
    assert "requires the complete collection" in result.stderr


@pytest.mark.parametrize("body,decorator,fixture,code", [
    ("assert False", "", "", 1),
    ("pytest.skip('required case')", "", "", 1),
    ("assert False", "@pytest.mark.xfail(reason='not coverage')\n", "", 1),
    ("assert True", "@pytest.mark.xfail(reason='not coverage', strict=False)\n", "", 1),
    ("assert True", "@pytest.mark.usefixtures('broken')\n",
     "@pytest.fixture\ndef broken(): raise RuntimeError('setup failure')\n", 1),
    ("assert True", "@pytest.mark.usefixtures('broken')\n",
     "@pytest.fixture\ndef broken():\n    yield\n    raise RuntimeError('teardown failure')\n", 1),
    ("pytest.exit('preserve actual exit', returncode=17)", "", "", 17),
])
@pytest.mark.parametrize("lane", ["routing-dispatch", *SG2_CASE_LANES, "native-public-correction",
                                  "native-failure-16",
                                  "native-capacity-05", "native-capacity-06", "native-retention-changing",
                                  *[f"native-capacity-{n}" for n in range(34, 46)]])
def test_dedicated_case_requires_real_unqualified_pass(tmp_path, body, decorator, fixture, code, lane):
    _lane_fixture(tmp_path, body=body, decorator=decorator, fixture=fixture, target=lane)
    targets = ["tests", "--ci-collect-dedicated-modules"] if lane == "native-capacity-05" else []
    result = _run(tmp_path, f"--ci-lane={lane}", *targets)
    assert result.returncode == code, result.stdout + result.stderr


def test_dedicated_module_collection_selects_one_real_case_and_keeps_global_guards(tmp_path):
    path = _lane_fixture(tmp_path)
    lane = "native-capacity-05"
    flags = ["tests", f"--ci-lane={lane}", "--ci-collect-dedicated-modules"]
    (tmp_path / "tests/test_unrelated_import.py").write_text("raise RuntimeError('ordinary import')\n")
    result = _run(tmp_path, *flags, "--junitxml=selected.xml")
    assert result.returncode == 0, result.stdout + result.stderr
    assert sum(_cases(tmp_path / "selected.xml").values()) == 1

    selected = _run(tmp_path, *flags, "--collect-only")
    assert selected.returncode == 1
    assert "dedicated CI case did not pass setup, call and teardown" in selected.stdout
    assert DEDICATED_CASE_LANES[lane] in selected.stdout

    (tmp_path / SIGNAL_FILE).write_text("")
    missing_signal = _run(tmp_path, *flags)
    assert missing_signal.returncode == 4
    assert "dedicated file nonempty, disjoint" in missing_signal.stderr

    path.write_text(path.read_text().replace("test_actual_sent_routing_counts_usage", "uncollected"))
    missing_case = _run(tmp_path, *flags)
    assert missing_case.returncode == 4
    assert API_CASE_LANES["routing-dispatch"] in missing_case.stderr


@pytest.mark.parametrize("args,message", [
    (["tests", "--ci-lane=ordinary", "--ci-shard=1/2"], "requires a dedicated case lane"),
    (["tests/test_native_failure_publication.py", "--ci-lane=native-capacity-05"], "as its only target"),
])
def test_dedicated_module_collection_refuses_incompatible_invocations(tmp_path, args, message):
    _lane_fixture(tmp_path)
    result = _run(tmp_path, "--ci-collect-dedicated-modules", *args)
    assert result.returncode == 4
    assert message in result.stderr


@pytest.mark.parametrize("lane", DEDICATED_CASE_LANES)
def test_dedicated_collect_only_does_not_pass_as_execution(tmp_path, lane):
    _lane_fixture(tmp_path)
    result = _run(tmp_path, f"--ci-lane={lane}", "--collect-only")
    assert result.returncode == 1
    assert "did not pass setup, call and teardown" in result.stdout


def _lane_collection_option(expression, lane):
    """Evaluate the one matrix-dependent collection option this workflow uses."""
    match = re.fullmatch(r"\$\{\{ matrix\.case == '([^']+)' && '([^']+)' \|\| '' \}\}", expression)
    assert match is not None, "review newly introduced collection expression: " + expression
    return match[2] if lane == match[1] else ""


def _case_timeouts(expression, lanes):
    """Evaluate this workflow's one matrix-dependent timeout shape; startsWith ignores case, as on GitHub, and a 0 in the expression is refused (#6641, #6642)."""
    if isinstance(expression, int):
        return dict.fromkeys(lanes, expression)
    match = re.fullmatch(r"\$\{\{ startsWith\(matrix\.case, '([^']+)'\) && ([1-9]\d*) \|\| ([1-9]\d*) \}\}", expression)
    assert match is not None, "review newly introduced timeout expression: " + expression
    return {lane: int(match[2] if lane.lower().startswith(match[1].lower()) else match[3]) for lane in lanes}


@pytest.mark.parametrize("job_name,lanes,artifact,timeout", [
    ("api-completion", API_CASE_LANES, "api", 45),
    ("sg2-completion", SG2_CASE_LANES, "sg2", 45),
    ("native-public-long", MAIN_NATIVE_LANES, "native", NATIVE_TIMEOUT),
])
def test_case_workflow_binds_all_lanes_and_retains_budget_setup_and_evidence(job_name, lanes, artifact, timeout):
    jobs = yaml.safe_load((ROOT / ".github/workflows/main.yaml").read_text())["jobs"]
    assert "native-public-completion" not in jobs
    job = jobs[job_name]
    assert job["strategy"] == {"fail-fast": False, "matrix": {"case": list(lanes)}}
    if job_name == "native-public-long":
        assert "needs" not in job
        assert job["if"] == "github.event_name != 'pull_request'"
    else:
        assert job["if"] == FULL_WORKER_IF and job["needs"] == "ci-profile"
    assert job["name"] == "Python 3.12 / " + (artifact.upper() if artifact != "native" else artifact) + " case ${{ matrix.case }}"
    assert job["runs-on"] == "ubuntu-latest"
    assert job["timeout-minutes"] == timeout
    # The long public cases get 300 minutes (240 before #6634; see #6477); every other native case keeps 60.
    expected_minutes = ({lane: 300 if lane in LONG_NATIVE_LANES else 60 for lane in lanes}
                        if artifact == "native" else dict.fromkeys(lanes, 45))
    assert _case_timeouts(job["timeout-minutes"], lanes) == expected_minutes
    steps = list(job["steps"])
    if artifact == "native":
        diagnostics = steps.pop(4)
        assert diagnostics["if"] == "failure()"
        assert "scripts/adhoc/collect_native_failure_evidence.py" in diagnostics["run"]
        assert '"${{ runner.temp }}/native-case" test-results/native-failure' in diagnostics["run"]
    checkout, submodule, setup, case, clean, upload = steps
    assert checkout["uses"] == "actions/checkout@v5"
    assert checkout["with"] == {"fetch-depth": 0}
    assert submodule["run"] == "git submodule update --init fairscape_models"
    assert setup["uses"] == "./.github/actions/setup-project"
    assert setup["with"] == {"python-version": "3.12"}
    assert case["env"] == {"PYTHONPYCACHEPREFIX": "${{ runner.temp }}/d4d-tests-pycache"}
    assert "if" not in case
    command_text = case["run"].replace("\\\n", " ")
    condition = ("${{ matrix.case == 'native-capacity-05' "
                 "&& '--ci-collect-dedicated-modules' || '' }}")
    # PR 6609's collection canary is active on push and manual runs, the only
    # events this matrix runs on, for the single lane native-capacity-05 (moved from
    # -02, which #6615 dropped with the v1 launch); every
    # other lane collects the whole tests directory (Design B, 2026-12-06).
    canary = job_name == "native-public-long"
    assert command_text.count(condition) == int(canary)
    assert command_text.count("--ci-collect-dedicated-modules") == int(canary)
    assert "github.event_name" not in case["run"]
    if canary:
        expression, = re.findall(r"\$\{\{ matrix\.case ==.*?\}\}", command_text)
        assert [lane for lane in lanes if _lane_collection_option(expression, lane)] == ["native-capacity-05"]
    lane = "native-capacity-05" if canary else "routing-dispatch"
    canary_options = ["--ci-collect-dedicated-modules"] if canary else []
    command_text = command_text.replace(condition, " ".join(canary_options))
    command = shlex.split(command_text.replace("${{ matrix.case }}", lane).replace("${{ runner.temp }}", "/runner-temp"))
    start = command.index("poetry")
    end = command.index("2>&1")
    assert command[start:end] == ["poetry", "run", "python", "-m", "pytest", "tests", "-v",
        "-p", "no:cacheprovider", "-p", "utils.pytest_shard", f"--ci-lane={lane}", *canary_options,
        *(["--basetemp=/runner-temp/native-case"] if artifact == "native" else []),
        "--durations=25", "--junitxml=test-results/pytest.xml"]
    assert "set -o pipefail" in case["run"] and "| tee test-results/pytest.log" in case["run"]
    assert clean["if"] == "always()"
    assert clean["run"] == _workflow_step(
        jobs["python-tests"], "Require the suite to leave notes/, tests/ and utils/ untouched")["run"]
    assert upload["if"] == "always()" and upload["uses"] == "actions/upload-artifact@v4"
    assert upload["with"] == {"name": "tests-py3.12-" + artifact + "-${{ matrix.case }}",
                              "path": "test-results/*", "retention-days": 14}
    ordinary = _workflow_step(jobs["python-tests"], "Run the suite shard including corpus checks")["run"]
    assert shlex.split(ordinary).count("--ci-lane=ordinary") == 1
    assert ordinary.count("--ci-event=${{ github.event_name }}") == 1
    assert jobs["python-tests"]["strategy"]["matrix"]["shard"] == (
        "${{ fromJSON(github.event_name == 'pull_request' && '[1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]' || '[1, 2, 3, 4, 5, 6, 7, 8]') }}")
    assert "--ci-shard=${{ matrix.shard }}/${{ github.event_name == 'pull_request' && 12 || 8 }}" in ordinary



def test_dedicated_guard_preserves_an_earlier_nonzero_session_finish(tmp_path):
    _lane_fixture(tmp_path, body="pytest.skip('required case')")
    (tmp_path / "conftest.py").write_text(
        "import pytest\n"
        "@pytest.hookimpl(tryfirst=True)\n"
        "def pytest_sessionfinish(session, exitstatus):\n"
        "    session.exitstatus = 17\n"
    )
    result = _run(tmp_path, "--ci-lane=routing-dispatch")
    assert result.returncode == 17, result.stdout + result.stderr


@pytest.mark.parametrize("lane", ["ordinary", "routing-dispatch"])
def test_repeated_dedicated_target_cannot_enter_any_lane(tmp_path, lane):
    path = _lane_fixture(tmp_path).relative_to(tmp_path)
    flags = ["--ci-shard=1/4"] if lane == "ordinary" else []
    result = _run(tmp_path, str(path), str(path), "--keep-duplicates",
                  f"--ci-lane={lane}", *flags)
    assert result.returncode == 4, result.stdout + result.stderr
    assert "dedicated target exactly once" in result.stderr


def test_g2_full_fixture_cases_have_exact_dedicated_lanes(tmp_path):
    import ast

    paths = sorted({*ROOT.glob("tests/test_native_launch_sequence*.py"),
                    ROOT / "tests/test_native_attempt_deadline.py",
                    ROOT / "tests/test_native_publication_signals.py",
                    ROOT / "tests/test_native_sequence_start.py"})
    heavy_functions = set()
    for path in paths:
        for function in ast.parse(path.read_text()).body:
            if not isinstance(function, ast.FunctionDef) or not function.name.startswith("test_"):
                continue
            calls = [node.func for node in ast.walk(function) if isinstance(node, ast.Call)]
            if any((isinstance(call, ast.Name) and call.id == "make_case")
                   or (isinstance(call, ast.Attribute) and call.attr == "synthetic_launch")
                   for call in calls):
                heavy_functions.add(str(path.relative_to(ROOT)) + "::" + function.name)
    # partition_lanes requires all dedicated lanes, including the isolated
    # file. Collect its real nodes without adding it to the G2 heavy census.
    result = _run(ROOT, *(str(path.relative_to(ROOT)) for path in paths), SIGNAL_FILE,
                  "--collect-only", f"--basetemp={tmp_path / 'collection'}")
    assert result.returncode == 0, result.stdout + result.stderr
    collected = [line for line in result.stdout.splitlines()
                 if line.startswith("tests/") and "::" in line]
    expected = [node for node in collected if node.split("[", 1)[0] in heavy_functions]
    actual = [NATIVE_CASE_LANES[f"native-capacity-{n}"] for n in range(34, 46)]
    assert expected and set(expected) == set(actual)
    assert len(expected) == len(actual)
    split = partition_lanes([*DEDICATED_CASE_LANES.values(),
                             *(node for node in collected if node not in actual)])
    signal_nodes = [node for node in collected if node.split("::", 1)[0] == SIGNAL_FILE]
    assert signal_nodes and split[SIGNAL_LANE] == signal_nodes
    assert not set(expected).intersection(split["ordinary"])


def test_actual_stalled_admission_nodes_have_exact_event_owners(tmp_path):
    result = _run(ROOT, STALLED_ADMISSION_FILE, SIGNAL_FILE,
                  "--collect-only", f"--basetemp={tmp_path / 'collection'}")
    assert result.returncode == 0, result.stdout + result.stderr
    collected = [line for line in result.stdout.splitlines()
                 if line.startswith("tests/") and "::" in line]
    counts = Counter(collected)
    assert counts[FAST_STALLED_ADMISSION] == counts[FULL_STALLED_ADMISSION] == 1
    assert FULL_STALLED_ADMISSION not in DEDICATED_CASE_LANES.values()
    admission_nodes = [node for node in collected if node.split("::", 1)[0] == STALLED_ADMISSION_FILE]
    signal_nodes = [node for node in collected if node.split("::", 1)[0] == SIGNAL_FILE]
    assert signal_nodes
    # Seed required case lanes and retain both actual file collections.
    nodes = [*DEDICATED_CASE_LANES.values(),
             *(node for node in collected if node not in DEDICATED_CASE_LANES.values())]
    weights = read_weights(ROOT / "utils/ci_test_durations.json",
                           estimates_path=ROOT / "utils/ci_scheduling_estimates.json")
    for event in CI_EVENTS:
        total = 12 if event == "pull_request" else 8
        split = partition_lanes(nodes, event=event)
        assert split[SIGNAL_LANE] == signal_nodes
        assert not set(signal_nodes).intersection(split["ordinary"])
        assignments = ordinary_assignments(split["ordinary"], total, weights, event=event)
        ordinary_shards = [[node for node in split["ordinary"]
                            if assignments[node.split("::", 1)[0]] == index]
                           for index in range(1, total + 1)]
        assert sum(shard.count(FAST_STALLED_ADMISSION) for shard in ordinary_shards) == 1
        assert sum(shard.count(FULL_STALLED_ADMISSION) for shard in ordinary_shards) == (event != "pull_request")
        if event != "pull_request":
            assert ordinary_shards[0] == admission_nodes
        # Design B: pull requests run none of the native case lanes.
        active = [selected for lane, selected in split.items()
                  if lane != "ordinary" and (event != "pull_request" or lane not in NATIVE_CASE_LANES)]
        owned = Counter(node for shard in ordinary_shards for node in shard)
        owned.update(node for selected in active for node in selected)
        omitted = ([FULL_STALLED_ADMISSION, *NATIVE_CASE_LANES.values()]
                   if event == "pull_request" else [])
        assert owned == Counter(nodes) - Counter(omitted)


@pytest.mark.parametrize("event", CI_EVENTS)
@pytest.mark.parametrize("count", [0, 2])
def test_explicit_event_requires_one_full_node_before_any_omission(event, count):
    nodes = [*DEDICATED_CASE_LANES.values(), SIGNAL_FILE + "::test_required", FAST_STALLED_ADMISSION,
             *([FULL_STALLED_ADMISSION] * count)]
    with pytest.raises(pytest.UsageError, match="exactly once before event selection"):
        partition_lanes(nodes, event=event)


@pytest.mark.parametrize("event", CI_EVENTS)
def test_event_partition_keeps_signal_file_separate_and_ordinary_duplicates(event):
    signals = [SIGNAL_FILE + "::test_one", SIGNAL_FILE + "::test_two"]
    repeated = "tests/test_new.py::test_repeated"
    nodes = [*DEDICATED_CASE_LANES.values(), FAST_STALLED_ADMISSION, FULL_STALLED_ADMISSION,
             signals[0], repeated, signals[1], repeated]
    split = partition_lanes(nodes, event=event)
    assert split[SIGNAL_LANE] == signals
    assert split["ordinary"].count(repeated) == 2
    assert not set(signals).intersection(split["ordinary"])
    omitted = [FULL_STALLED_ADMISSION] if event == "pull_request" else []
    assert Counter(node for group in split.values() for node in group) == Counter(nodes) - Counter(omitted)
    owners = {node: [lane for lane, group in split.items() if node in group]
              for node in set(nodes) - set(omitted)}
    assert all(len(lanes) == 1 for lanes in owners.values())
    for changed in ([node for node in nodes if node not in signals], nodes + signals[:1]):
        with pytest.raises(pytest.UsageError, match="dedicated file nonempty, disjoint"):
            partition_lanes(changed, event=event)


@pytest.mark.parametrize("event", ["push", "workflow_dispatch"])
@pytest.mark.parametrize("missing_file,total", [(True, 8), (False, 1)])
def test_main_assignment_refuses_missing_admission_file_or_fewer_than_two_shards(event, missing_file, total):
    nodes = (["tests/test_other.py::test_one"] if missing_file else
             [FAST_STALLED_ADMISSION, FULL_STALLED_ADMISSION])
    # A timing entry cannot substitute for an actually collected admission file.
    weights = {STALLED_ADMISSION_FILE: 6000, "tests/test_other.py": 1}
    with pytest.raises(pytest.UsageError, match="requires the admission file and at least two shards"):
        ordinary_assignments(nodes, total, weights, event=event)


@pytest.mark.parametrize("event", ["push", "workflow_dispatch"])
def test_main_admission_reservation_preserves_every_other_file_and_estimate(event):
    nodes = [FAST_STALLED_ADMISSION, FULL_STALLED_ADMISSION, "tests/test_known.py::test_a",
             "tests/test_new.py::test_b", "tests/test_new.py::test_b", "tests/test_other.py::test_c"]
    weights = {STALLED_ADMISSION_FILE: 3451.385, "tests/test_known.py": 10000,
               "tests/test_other.py": 8, "tests/test_removed.py": 99999}
    effective = ordinary_weights(weights, event=event)
    assert effective[STALLED_ADMISSION_FILE] == STALLED_ADMISSION_SECONDS == 6000
    assert weights[STALLED_ADMISSION_FILE] == 3451.385
    assert ordinary_weights({STALLED_ADMISSION_FILE: 9000}, event=event)[STALLED_ADMISSION_FILE] == 9000
    assignments = ordinary_assignments(nodes, 8, weights, event=event)
    assert assignments == ordinary_assignments(reversed(nodes), 8, weights, event=event)
    assert {path for path, owner in assignments.items() if owner == 1} == {STALLED_ADMISSION_FILE}
    assert set(assignments) == {node.split("::", 1)[0] for node in nodes}
    assert all(2 <= owner <= 8 for path, owner in assignments.items() if path != STALLED_ADMISSION_FILE)
    union = Counter(node for index in range(1, 9) for node in nodes
                    if assignments[node.split("::", 1)[0]] == index)
    assert union == Counter(nodes)


def test_no_event_preserves_default_collection_and_hash_or_weight_assignment(monkeypatch):
    monkeypatch.setenv("GITHUB_EVENT_NAME", "pull_request")
    nodes = [*DEDICATED_CASE_LANES.values(), SIGNAL_FILE + "::test_required",
             FAST_STALLED_ADMISSION, FULL_STALLED_ADMISSION,
             "tests/test_new.py::test_extra"]
    ordinary = partition_lanes(nodes)["ordinary"]
    assert ordinary == nodes[-3:]
    paths = {node.split("::", 1)[0] for node in ordinary}
    weights = {STALLED_ADMISSION_FILE: 2, "tests/test_new.py": 3}
    assert ordinary_weights(weights) == weights
    assert ordinary_weights(weights, event="pull_request") == weights
    assert ordinary_assignments(ordinary, 8, weights) == balanced_files(paths, 8, weights)
    assert ordinary_assignments(ordinary, 8, None) == {path: shard_for(path, 8) for path in paths}


@pytest.mark.parametrize("event", CI_EVENTS)
def test_event_shards_execute_actual_selected_admission_cases_with_xdist(tmp_path, event):
    _lane_fixture(tmp_path)
    (tmp_path / "timings.json").write_text(json.dumps({"schema_version": 1, "file_seconds": {
        STALLED_ADMISSION_FILE: 3451.385, "tests/test_source_heading_runtime_api.py": 10}}))
    total = 12 if event == "pull_request" else 8
    result = _run(tmp_path, "--ci-lane=ordinary", f"--ci-event={event}",
                  f"--ci-shard=1/{total}", "--ci-shard-timings=timings.json",
                  "-n", "4", "--maxprocesses=4", "--dist=load", "--maxschedchunk=1",
                  "--junitxml=selected.xml")
    assert result.returncode == 0, result.stdout + result.stderr
    cases = list(ET.parse(tmp_path / "selected.xml").iter("testcase"))
    expected = ["test_other_ordinary_admission_case",
                FAST_STALLED_ADMISSION.split("::", 1)[1]]
    if event != "pull_request":
        expected.append(FULL_STALLED_ADMISSION.split("::", 1)[1])
    assert Counter(case.attrib["name"] for case in cases) == Counter(expected)
    assert all(not any(case.find(kind) is not None for kind in ("failure", "error", "skipped"))
               for case in cases)
    # The same synthetic collection then executes its signal module only in
    # the isolated step. Every signal body refuses an xdist worker above.
    signal_result = _run_signal(tmp_path, "--junitxml=signals.xml")
    assert signal_result.returncode == 0, signal_result.stdout + signal_result.stderr
    signal_cases = _cases(tmp_path / "signals.xml")
    assert sum(signal_cases.values()) == 3
    assert all(classname == "tests.test_first_root_scope_replacement"
               for classname, _ in signal_cases)
    assert "checks_before=3; checks_after=3; max_threads_observed=1" in signal_result.stdout


def test_long_native_cases_are_required_only_for_main_and_manual_ci():
    from data_sheets_schema.native_execution_registration_v2 import required_checks
    workflow = yaml.load((ROOT / ".github/workflows/main.yaml").read_text(), Loader=yaml.BaseLoader)
    assert set(workflow["on"]) == {"push", "pull_request", "workflow_dispatch"}
    assert workflow["on"]["push"]["branches"] == ["main"]
    long_checks = {"Python 3.12 / native case " + lane for lane in LONG_NATIVE_LANES}
    # Design B (2026-12-06): every native case, not only the three long ones,
    # is main/manual-only; the PR roster names none of them. #6615 (2026-12-07)
    # dropped native-capacity-01 to -04 with the v1 launch, leaving 64.
    native_checks = {"Python 3.12 / native case " + lane for lane in NATIVE_CASE_LANES}
    assert long_checks < native_checks and len(native_checks) == 64
    assert not native_checks.intersection(required_checks("pull_request"))
    for event in ("push", "workflow_dispatch"):
        assert native_checks.issubset(required_checks(event))
    # Keep issue 6462's aggregate dependency on the main/manual native matrix,
    # which now also holds the former PR cases (no NATIVE_RESULT binding).
    # The restored admission path is ordinary and adds no required check name.
    gate = workflow["jobs"]["test"]
    assert "native-public-long" in gate["needs"] and "native-public-completion" not in gate["needs"]
    assert gate["steps"][0]["env"]["LONG_NATIVE_RESULT"] == "${{ needs.native-public-long.result }}"
    assert "NATIVE_RESULT" not in gate["steps"][0]["env"]
    assert "native-public-completion" not in workflow["jobs"]
    long_job = workflow["jobs"]["native-public-long"]
    assert long_job["if"] == "github.event_name != 'pull_request'" and "needs" not in long_job
    assert long_job["strategy"]["matrix"]["case"] == list(MAIN_NATIVE_LANES)
    for event in ("pull_request", "push", "workflow_dispatch"):
        assert "test" in required_checks(event)
        assert "Python 3.12 / native case native-public-stalled-admission" not in required_checks(event)
    assert set(SHORT_NATIVE_LANES).isdisjoint(LONG_NATIVE_LANES)
    assert set(SHORT_NATIVE_LANES) | set(LONG_NATIVE_LANES) == set(NATIVE_CASE_LANES)
