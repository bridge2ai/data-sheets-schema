"""Offline process tests of the 2026-12-09 manifest-driven release-series scripts.

scripts/adhoc/run_release_series_manifest_20261209.sh (the driver),
run_release_series_stream_manifest_20261209.sh (its stream) and
check_release_series_assembled_manifest_20261209.sh (the assembled check) run as real
processes against a temporary fixture worktree, never the checkout: the package source is a
symlink to this checkout's, the 2026-12 source manifest is copied in and data/release_2026-12
is symlinked in, so each script's derivation of a project's bundle and chunk manifest runs the
package's own resolution against the committed release corpus. The fixture's .venv/bin/python
runs the scripts' inline Python unchanged. Stubbed, and only these: 'd4d prompt render' (writes
a synthetic instruction and a specification that echoes the inputs it was given, or a
configured mismatch), 'd4d download audit-bundles' and 'd4d bundle chunk --check' (exit codes
configurable). The record gates the assembled check runs (the linkml validation and render-gate
inline Python, 'd4d receipts check', 'd4d download scope', 'd4d runs check') are stubbed only
when a test opts in with "gates" in simulation.json; otherwise any other d4d command fails the
test, so a dry run of the driver must not reach the gates. A 'claude' first on PATH records any
invocation and fails, and every test asserts it was never invoked. The stream's budget check is
the unchanged release_series_budget_20261125.py, given a calibration and one finished run to
scale from. Nothing here walks data/d4d_concatenated.
"""

import hashlib
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys


def _fixture_log(event):
    with Path("simulation-events.jsonl").open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(event, sort_keys=True) + "\n")


def _option(arguments, name):
    return arguments[arguments.index(name) + 1]


def _python_dispatch(arguments):
    """Run the driver's inline Python unchanged; stub only the named d4d commands."""
    sys.path[:0] = [str(Path.cwd() / "src"), str(Path.cwd())]
    # Editable namespace setup may preload the package before the fixture's
    # source symlink is selected. No package functions have been imported here.
    sys.modules.pop("data_sheets_schema", None)
    config = json.loads(Path("simulation.json").read_text())
    if arguments[0] == "-c" and config.get("gates"):
        if "from linkml.validator.cli import cli" in arguments[1]:
            _fixture_log({"event": "validate", "argv": arguments[2:]})
            return config.get("validate_exit", 0)
        if "runs.verify_request" in arguments[1]:
            _fixture_log({"event": "render-gate", "argv": arguments[2:]})
            print("match")
            return 0
    if arguments[0] == "-c":
        _fixture_log({"event": "inline-python"})
        sys.argv = ["-c", *arguments[2:]]
        exec(compile(arguments[1], "<driver-inline>", "exec"), {"__name__": "__main__"})
        return 0
    if arguments[:2] != ["-m", "data_sheets_schema.cli"]:
        raise AssertionError(f"unexpected fixture Python command: {arguments!r}")
    argv = arguments[2:]
    root_manifest = None
    if config.get("gates") and argv[:1] == ["--manifest"]:
        root_manifest, argv = argv[1], argv[2:]
    if argv[:2] == ["download", "audit-bundles"]:
        _fixture_log({"event": "audit", "argv": argv})
        print("synthetic audit-bundles stub")
        return config.get("audit_exit", 0)
    if argv[:2] == ["bundle", "chunk"]:
        _fixture_log({"event": "chunk-check", "argv": argv})
        print("synthetic chunk-check stub")
        return config.get("chunk_check_exit", 0)
    if argv[:2] == ["prompt", "render"]:
        _fixture_log({"event": "render", "argv": argv})
        spec = {"manifest": _option(argv, "--manifest"), "bundle": _option(argv, "--bundle"),
                "chunk_manifest": _option(argv, "--chunk-manifest"), "fixture": "synthetic"}
        spec.update(config.get("render_spec_override", {}))
        Path(_option(argv, "--out")).write_text("Synthetic fixture instruction.\n")
        Path(_option(argv, "--render-spec-out")).write_text(json.dumps(spec, sort_keys=True))
        return 0
    if config.get("gates"):
        gate = {("receipts", "check"): "receipts", ("download", "scope"): "scope",
                ("runs", "check"): "runs-check"}.get(tuple(argv[:2]))
        if gate:
            _fixture_log({"event": gate, "argv": argv, "root_manifest": root_manifest})
            if gate == "receipts":
                print("chunks 2/2 reviewed; snippets 3/3 verified; slots 4/5 with a receipt")
            if gate == "runs-check":
                print("1 run(s) checked, 1 subject to the requirement, 0 failing")
            return config.get(gate.replace("-", "_") + "_exit", 0)
    raise AssertionError(f"a dry run reached a d4d command it must not run: {argv!r}")


def _provider_dispatch(arguments):
    _fixture_log({"event": "claude", "arguments": arguments})
    print("fixture claude invoked; a dry run must never run it", file=sys.stderr)
    return 97


if __name__ == "__main__":
    mode, *command = sys.argv[1:]
    raise SystemExit(_python_dispatch(command) if mode == "python" else _provider_dispatch(command))


import pytest


ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "scripts/adhoc/run_release_series_manifest_20261209.sh"
STREAM = ROOT / "scripts/adhoc/run_release_series_stream_manifest_20261209.sh"
CHECK = ROOT / "scripts/adhoc/check_release_series_assembled_manifest_20261209.sh"
MANIFEST = "source_manifest_2026-12.yaml"
SERIES, MODEL = "synthetic-release", "synthetic-model"
LABEL = SERIES + "_" + MODEL + "-claudecode-generic-v9_rep1"
DECLARED = "AI_READI, CHORUS, CM4AI, VOICE, VOICE_PEDIATRIC"


def simulation(tmp_path):
    root = tmp_path / "worktree"
    (root / "src").mkdir(parents=True)
    (root / "src/data_sheets_schema").symlink_to(ROOT / "src/data_sheets_schema", target_is_directory=True)
    # Copied, not linked: a standalone manifest resolves its corpus from the directory it is in.
    (root / MANIFEST).write_bytes((ROOT / MANIFEST).read_bytes())
    (root / "data").mkdir()
    (root / "data/release_2026-12").symlink_to(ROOT / "data/release_2026-12", target_is_directory=True)
    script = Path(__file__).resolve()
    for relative, mode in ((".venv/bin/python", "python"), ("bin/claude", "provider")):
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("#!/bin/sh\nexec " + shlex.join([sys.executable, "-B", str(script), mode]) + ' "$@"\n')
        path.chmod(0o700)
    (root / "simulation.json").write_text("{}")
    environment = {
        "PATH": str(root / "bin") + os.pathsep + "/usr/bin:/bin",
        "HOME": os.environ["HOME"], "LANG": "C", "PYTHONDONTWRITEBYTECODE": "1",
        "GIT_CEILING_DIRECTORIES": str(tmp_path),
        "D4D_SERIES_MANIFEST": MANIFEST, "D4D_SERIES_DRY_RUN": "1",
    }
    return root, environment


simulation = pytest.fixture(simulation)


def _configure(root, **settings):
    (root / "simulation.json").write_text(json.dumps(settings))


def _events(root):
    path = root / "simulation-events.jsonl"
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def _run(simulation, *projects, **environment):
    root, base = simulation
    env = {**base, **environment}
    env = {key: value for key, value in env.items() if value is not None}
    return subprocess.run(["/bin/bash", str(RUN), str(root), SERIES, MODEL, "high", "1", *projects],
                          cwd=root, env=env, text=True, capture_output=True, timeout=300)


def _sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _assert_claude_never_invoked(root):
    assert not [row for row in _events(root) if row["event"] == "claude"]


def test_dry_run_derives_the_release_inputs_and_records_them_without_claude(simulation):
    root, _ = simulation
    projects = ("AI_READI", "VOICE", "VOICE_PEDIATRIC")
    result = _run(simulation, *projects)
    assert result.returncode == 0, (result.stdout, result.stderr)
    events = _events(root)
    kinds = [row["event"] for row in events]
    # Every project is derived and audited before the first render.
    first_render = kinds.index("render")
    assert kinds[:first_render].count("audit") == len(projects)
    assert kinds[:first_render].count("chunk-check") == len(projects)
    renders = [row["argv"] for row in events if row["event"] == "render"]
    assert [_option(argv, "--project") for argv in renders] == list(projects)
    for project, argv in zip(projects, renders):
        bundle = "data/release_2026-12/" + project + "_preprocessed.txt"
        chunks = "data/release_2026-12/" + project + "_preprocessed_chunks.yaml"
        assert (_option(argv, "--manifest"), _option(argv, "--bundle"), _option(argv, "--chunk-manifest")) \
            == (MANIFEST, bundle, chunks)
        audit = next(row["argv"] for row in events
                     if row["event"] == "audit" and _option(row["argv"], "--project") == project)
        assert _option(audit, "--manifest") == MANIFEST and "--strict" in audit
        check = next(row["argv"] for row in events
                     if row["event"] == "chunk-check" and _option(row["argv"], "--bundle") == bundle)
        assert _option(check, "--chunk-manifest") == chunks and "--check" in check and "--strict" in check
        assert project + " DRY RUN: not launched" in result.stdout
        record = (root / ".temp/launch" / (project + "_" + LABEL + ".launch.txt")).read_text()
        assert record.startswith("DRY RUN: not launched")
        assert f"source manifest: {MANIFEST} sha256 {_sha256(root / MANIFEST)} (" in record
        assert f"bundle: {bundle} sha256 {_sha256(root / bundle)} (" in record
        assert f"chunk manifest: {chunks} sha256 {_sha256(root / chunks)} (" in record
        assert "claude code: not looked up or run (DRY RUN)" in record
        assert "launched by: run_release_series_manifest_20261209.sh (sha256 " + _sha256(RUN) in record
        assert "with D4D_SERIES_MANIFEST=" + MANIFEST in record
        assert "data/preprocessed/" not in record
    assert "DRY RUN FINISHED" in result.stdout
    assert "LAUNCHED" not in result.stdout
    # No transcript, no gate file, no record: the rerun guard and the summarizer key on them.
    assert not (root / ".temp/launch/gates").exists()
    assert not (root / ".temp/launch/transcripts").exists()
    assert not (root / "data/d4d_concatenated").exists()
    _assert_claude_never_invoked(root)


def test_a_dry_run_needs_no_claude_on_path(simulation):
    root, _ = simulation
    (root / "bin/claude").unlink()
    result = _run(simulation, "AI_READI")
    assert result.returncode == 0, (result.stdout, result.stderr)
    assert "AI_READI DRY RUN: not launched" in result.stdout


def test_manifest_is_required_and_must_be_a_plain_file_of_the_worktree(simulation, manifest):
    root, _ = simulation
    (root / "linked_manifest.yaml").symlink_to(root / MANIFEST)
    if manifest == "<absolute>":
        manifest = str(root / MANIFEST)
    result = _run(simulation, "AI_READI", D4D_SERIES_MANIFEST=manifest)
    assert result.returncode == 2, (result.stdout, result.stderr)
    assert "STOP: " in result.stderr and "D4D_SERIES_MANIFEST" in result.stderr
    assert _events(root) == []
    assert not (root / ".temp").exists()


test_manifest_is_required_and_must_be_a_plain_file_of_the_worktree = pytest.mark.parametrize(
    "manifest", [None, "", "<absolute>", "../" + MANIFEST, "data/../" + MANIFEST, "./" + MANIFEST,
                 "data//x.yaml", "missing_manifest.yaml", "data", "linked_manifest.yaml"])(
        test_manifest_is_required_and_must_be_a_plain_file_of_the_worktree)


def test_an_undeclared_project_stops_the_replicate_before_any_render(simulation):
    root, _ = simulation
    result = _run(simulation, "AI_READI", "EXAMPLE")
    assert result.returncode == 3, (result.stdout, result.stderr)
    assert f"EXAMPLE STOP: not declared by {MANIFEST}, which declares {DECLARED}" in result.stdout
    assert "AI_READI PREFLIGHT ok" in result.stdout
    assert not [row for row in _events(root) if row["event"] == "render"]
    assert not list((root / ".temp/launch").glob("*.launch.txt"))
    _assert_claude_never_invoked(root)


def test_an_input_that_is_not_current_stops_before_any_render(simulation, failure):
    root, _ = simulation
    _configure(root, **{failure: 1})
    result = _run(simulation, "AI_READI", "VOICE")
    assert result.returncode == 3, (result.stdout, result.stderr)
    assert "AI_READI STOP: the bundle or chunk manifest is not current under " + MANIFEST in result.stdout
    assert not [row for row in _events(root) if row["event"] in ("render", "claude")]


test_an_input_that_is_not_current_stops_before_any_render = pytest.mark.parametrize(
    "failure", ["audit_exit", "chunk_check_exit"])(test_an_input_that_is_not_current_stops_before_any_render)


def test_a_specification_naming_other_inputs_stops_before_the_launch_record(simulation, field):
    root, _ = simulation
    other = {"manifest": "data/preprocessed/source_manifest.yaml",
             "bundle": "data/preprocessed/concatenated/AI_READI_preprocessed.txt",
             "chunk_manifest": "data/preprocessed/chunks/AI_READI_chunks.yaml"}
    _configure(root, render_spec_override={field: other[field]})
    result = _run(simulation, "AI_READI")
    assert result.returncode == 3, (result.stdout, result.stderr)
    assert "AI_READI STOP: the rendering specification names other inputs than the derived ones" in result.stdout
    assert not (root / ".temp/launch" / ("AI_READI_" + LABEL + ".launch.txt")).exists()
    _assert_claude_never_invoked(root)


test_a_specification_naming_other_inputs_stops_before_the_launch_record = pytest.mark.parametrize(
    "field", ["manifest", "bundle", "chunk_manifest"])(
        test_a_specification_naming_other_inputs_stops_before_the_launch_record)


def test_a_dry_run_is_asked_for_with_exactly_one(simulation, value):
    root, _ = simulation
    result = _run(simulation, "AI_READI", D4D_SERIES_DRY_RUN=value)
    assert result.returncode == 2, (result.stdout, result.stderr)
    assert "STOP: D4D_SERIES_DRY_RUN takes 1 or nothing" in result.stderr
    assert _events(root) == []


test_a_dry_run_is_asked_for_with_exactly_one = pytest.mark.parametrize(
    "value", ["true", "yes", "0", "2"])(test_a_dry_run_is_asked_for_with_exactly_one)


def test_without_a_dry_run_the_account_rule_is_the_predecessors(simulation):
    root, _ = simulation
    result = _run(simulation, "AI_READI", D4D_SERIES_DRY_RUN=None)
    assert result.returncode == 2, (result.stdout, result.stderr)
    assert "STOP: no account chosen" in result.stderr
    assert _events(root) == []


# ---- the stream: run_release_series_stream_manifest_20261209.sh ---------------------------

def _plant_worktree_drivers(root):
    """Drivers in the launch worktree, which the stream must never run.

    Each carries the account line the stream greps for, so a stream that looked in the
    worktree would get past that check and run it; each records the invocation and fails.
    """
    for name in ("run_release_series_manifest_20261209.sh", "run_release_series_20261124.sh"):
        path = root / "scripts/adhoc" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("#!/bin/bash\n"
                        '[ -n "$ACCOUNT_DIR$ACCOUNT_TOKEN" ] || [ "${D4D_SERIES_DEFAULT_LOGIN:-}" = 1 ] || true\n'
                        "echo " + shlex.quote(name) + " >> " + shlex.quote(str(root / "worktree-driver-runs.txt"))
                        + "\nexit 1\n")


def _finished_run_to_scale_from(root):
    """A finished CHORUS run of another replicate: the unchanged budget check scales from it."""
    path = (root / ".temp/launch/transcripts" / (SERIES + "_" + MODEL + "-claudecode-generic-v9_rep2")
            / "CHORUS.stream.jsonl")
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"type": "result", "subtype": "success", "is_error": False,
                                "total_cost_usd": 0.01}) + "\n")


def _run_stream(simulation, stream, state, *projects, **environment):
    root, base = simulation
    env = {**base, "D4D_BUDGET_BASE_PERCENT": "0", "D4D_BUDGET_POINTS_PER_USD": "1", **environment}
    env = {key: value for key, value in env.items() if value is not None}
    return subprocess.run(["/bin/bash", str(stream), str(root), SERIES, MODEL, "high", "1", str(state), *projects],
                          cwd=root, env=env, text=True, capture_output=True, timeout=300)


def test_the_stream_runs_the_driver_beside_it_not_the_worktrees(simulation, tmp_path):
    root, _ = simulation
    _plant_worktree_drivers(root)
    _finished_run_to_scale_from(root)
    state = tmp_path / "state"
    result = _run_stream(simulation, STREAM, state, "AI_READI")
    assert result.returncode == 0, (result.stdout, result.stderr)
    assert "stream rep1 AI_READI attempt 1" in result.stdout
    assert "AI_READI DRY RUN: not launched" in result.stdout
    assert "ALL PROJECTS OF THIS STREAM FINISHED" in result.stdout
    assert not (root / "worktree-driver-runs.txt").exists()
    # The driver that ran is the one beside the stream, outside the launch worktree, and it
    # was handed the manifest: it derived the release inputs from it.
    record = (root / ".temp/launch" / ("AI_READI_" + LABEL + ".launch.txt")).read_text()
    assert ("launched by: run_release_series_manifest_20261209.sh (sha256 " + _sha256(RUN)
            + ", outside the launch worktree)") in record
    assert "with D4D_SERIES_MANIFEST=" + MANIFEST in record
    render = next(row["argv"] for row in _events(root) if row["event"] == "render")
    assert (_option(render, "--manifest"), _option(render, "--bundle"), _option(render, "--chunk-manifest")) \
        == (MANIFEST, "data/release_2026-12/AI_READI_preprocessed.txt",
            "data/release_2026-12/AI_READI_preprocessed_chunks.yaml")
    assert (state / "stream_rep1.state").read_text() == "idle\n"
    assert not (state / "STOP").exists()
    _assert_claude_never_invoked(root)


def test_the_stream_refuses_a_missing_manifest(simulation, tmp_path, manifest):
    root, _ = simulation
    _plant_worktree_drivers(root)
    _finished_run_to_scale_from(root)
    state = tmp_path / "state"
    result = _run_stream(simulation, STREAM, state, "AI_READI", D4D_SERIES_MANIFEST=manifest)
    assert result.returncode == 2, (result.stdout, result.stderr)
    assert "STOP: " in result.stderr and "D4D_SERIES_MANIFEST" in result.stderr
    assert not state.exists()
    assert _events(root) == []
    assert not (root / "worktree-driver-runs.txt").exists()


test_the_stream_refuses_a_missing_manifest = pytest.mark.parametrize(
    "manifest", [None, "", "missing_manifest.yaml"])(test_the_stream_refuses_a_missing_manifest)


def test_the_stream_refuses_without_a_driver_beside_it(simulation, tmp_path):
    root, _ = simulation
    _plant_worktree_drivers(root)
    alone = tmp_path / "alone" / STREAM.name
    alone.parent.mkdir()
    alone.write_bytes(STREAM.read_bytes())
    state = tmp_path / "state"
    result = _run_stream(simulation, alone, state, "AI_READI")
    assert result.returncode == 2, (result.stdout, result.stderr)
    assert "STOP: no driver beside this script" in result.stderr
    assert not state.exists()
    assert _events(root) == []
    assert not (root / "worktree-driver-runs.txt").exists()


# ---- the assembled check: check_release_series_assembled_manifest_20261209.sh -------------

def _run_check(simulation, *projects, reps="1", **environment):
    root, base = simulation
    env = {**base, **environment}
    env = {key: value for key, value in env.items() if value is not None}
    return subprocess.run(["/bin/bash", str(CHECK), str(root), str(root / ".venv/bin/python"), SERIES, MODEL, reps,
                           *projects], cwd=root, env=env, text=True, capture_output=True, timeout=300)


def test_the_assembled_check_derives_the_release_inputs_and_passes_the_manifest(simulation):
    root, _ = simulation
    _configure(root, gates=True)
    projects = ("AI_READI", "VOICE")
    result = _run_check(simulation, *projects, reps="2")
    assert result.returncode == 0, (result.stdout, result.stderr)
    events = _events(root)
    kinds = [row["event"] for row in events]
    # The interpreter check and one derivation per project, all before the first record gate.
    assert kinds.count("inline-python") == 1 + len(projects)
    assert max(i for i, kind in enumerate(kinds) if kind == "inline-python") < kinds.index("validate")
    derived = {project: ("data/release_2026-12/" + project + "_preprocessed.txt",
                         "data/release_2026-12/" + project + "_preprocessed_chunks.yaml") for project in projects}
    for project, (bundle, chunks) in derived.items():
        assert f"inputs {project}: bundle {bundle}, chunk manifest {chunks} (derived from {MANIFEST})" in result.stdout
        for rep in ("1", "2"):
            assert (f"ok {project} rep{rep}: full=0 core=0 receipts=0 scope=0 runs_check=0 render=match"
                    " | chunks 2/2 reviewed") in result.stdout
    assert "records checked: 4; failing: 0" in result.stdout
    receipts = [row for row in events if row["event"] == "receipts"]
    scopes = [row for row in events if row["event"] == "scope"]
    runs = [row for row in events if row["event"] == "runs-check"]
    assert len(receipts) == len(scopes) == len(runs) == 4
    for row in receipts:
        project = _option(row["argv"], "--project")
        assert row["root_manifest"] == MANIFEST
        assert (_option(row["argv"], "--bundle"), _option(row["argv"], "--chunk-manifest")) == derived[project]
        assert "--strict" in row["argv"]
    for row in scopes:
        assert _option(row["argv"], "--manifest") == MANIFEST and row["root_manifest"] is None
    # runs check has no --manifest of its own; it gets the root one, which it reads.
    assert all(row["root_manifest"] == MANIFEST and "--manifest" not in row["argv"] for row in runs)
    assert "data/preprocessed/" not in json.dumps(events)
    _assert_claude_never_invoked(root)


def test_the_assembled_check_stops_before_any_record_on_an_undeclared_project(simulation):
    root, _ = simulation
    _configure(root, gates=True)
    result = _run_check(simulation, "AI_READI", "EXAMPLE")
    assert result.returncode == 2, (result.stdout, result.stderr)
    assert "inputs AI_READI: bundle data/release_2026-12/AI_READI_preprocessed.txt" in result.stdout
    assert f"STOP: EXAMPLE: the source manifest {MANIFEST} did not resolve its inputs" in result.stdout
    assert f"not declared by {MANIFEST}, which declares {DECLARED}" in result.stderr
    assert "records checked" not in result.stdout
    assert {row["event"] for row in _events(root)} == {"inline-python"}
    _assert_claude_never_invoked(root)


def test_the_assembled_check_requires_a_plain_manifest_of_the_worktree(simulation, manifest):
    root, _ = simulation
    _configure(root, gates=True)
    (root / "linked_manifest.yaml").symlink_to(root / MANIFEST)
    if manifest == "<absolute>":
        manifest = str(root / MANIFEST)
    result = _run_check(simulation, "AI_READI", D4D_SERIES_MANIFEST=manifest)
    assert result.returncode == 2, (result.stdout, result.stderr)
    assert "STOP: " in result.stdout and "D4D_SERIES_MANIFEST" in result.stdout
    assert _events(root) == []


test_the_assembled_check_requires_a_plain_manifest_of_the_worktree = pytest.mark.parametrize(
    "manifest", [None, "", "<absolute>", "../" + MANIFEST, "./" + MANIFEST, "missing_manifest.yaml",
                 "linked_manifest.yaml"])(test_the_assembled_check_requires_a_plain_manifest_of_the_worktree)


# --- Budget successor (#6665): scales from any finished run, not only CHORUS ---

BUDGET = ROOT / "scripts/adhoc/release_series_budget_manifest_20261209.py"


def _budget(tmp_path, finished, *, next_project="VOICE"):
    import json as _json
    series, model = "2026-12-09t", "claude-fable-5-2"
    tree = tmp_path / "tree"
    for (rep, project), cost in finished.items():
        folder = tree / ".temp/launch/transcripts" / f"{series}_{model}-claudecode-generic-v9_rep{rep}"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{project}.stream.jsonl").write_text(
            _json.dumps({"type": "result", "total_cost_usd": cost, "is_error": False}) + "\n")
    state = tmp_path / "state"
    state.mkdir(exist_ok=True)
    env = {"PATH": "/usr/bin:/bin", "D4D_BUDGET_BASE_PERCENT": "10", "D4D_BUDGET_POINTS_PER_USD": "1"}
    done = subprocess.run([sys.executable, str(BUDGET), "--series", series, "--model", model,
                           "--state-dir", str(state), "--next", next_project, "--rep", "1", str(tree)],
                          capture_output=True, text=True, env=env, timeout=60)
    return done.returncode, _json.loads(done.stdout)


def test_budget_successor_scales_from_a_non_chorus_run(tmp_path):
    code, line = _budget(tmp_path, {("1", "AI_READI"): 24.0})
    # AI_READI is 2.4 units, so one unit is 10 USD and VOICE (1.6) is estimated at 16.
    assert code == 0 and line["decision"] == "start"
    assert line["fable_week_percent_now_estimate"] == 34.0
    assert line["fable_week_percent_if_started_estimate"] == 50.0


def test_budget_successor_still_stops_without_a_finished_run(tmp_path):
    code, line = _budget(tmp_path, {})
    assert code == 3 and line["decision"] == "stop"
    assert "no finished run" in line["reason"]
