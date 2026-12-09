"""Offline process tests of the 2026-12-09 manifest-driven release-series scripts.

scripts/adhoc/run_release_series_manifest_20261209.sh (the driver),
run_release_series_stream_manifest_20261209.sh (its stream) and
check_release_series_assembled_manifest_20261209.sh (the assembled check) run as real
processes against a temporary fixture worktree, never the checkout: the package source is a copy
of this checkout's (a session-scoped copy, hard-linked into each fixture worktree; a symlink would
lead outside it, which the import check refuses, #6694), and so are the 2026-12 source manifest
and the release bundles and chunk manifests under data/release_2026-12 (a symlink would lead
outside the fixture, which the scripts refuse, #6668), so each script's derivation of a project's bundle and
chunk manifest runs the package's own resolution against copies of the committed release corpus. The fixture's .venv/bin/python
runs the scripts' inline Python unchanged. Stubbed, and only these: 'd4d prompt render' (writes
a synthetic instruction and a specification that echoes the inputs it was given, or a
configured mismatch), 'd4d download audit-bundles' and 'd4d bundle chunk --check' (exit codes
configurable). The record gates the assembled check runs (the linkml validation and render-gate
inline Python, 'd4d receipts check', 'd4d download scope', 'd4d runs check') are stubbed only
when a test opts in with "gates" in simulation.json; otherwise any other d4d command fails the
test, so a dry run of the driver must not reach the gates. A 'claude' first on PATH records any
invocation and fails, and every test but one asserts it was never invoked. That one runs the
driver without D4D_SERIES_DRY_RUN to reach the last input check before the launch (#6685): the
same fake answers '--version' (while the launch record is written, where it can change an
input) and records the launch, which it fails without contacting anything. Every fixture
process records the PYTHONPATH it was given (#6681). The stream's budget check is
release_series_budget_manifest_20261209.py, given a calibration; a dry-run stream skips it.
The driver's gates after a session are reached only by the tests that give the fake claude a
"session" in simulation.json: it then writes the files and prints the stream-json events given,
and the gates run against them with the d4d commands stubbed ("gates" in simulation.json). Its
inline Python for those gates (the record-inputs check and the transcript gate) is also taken from
the script's text and run directly on synthetic records and transcripts, and the record-inputs
check is also run, as the same code, by the assembled check. Nothing here walks
data/d4d_concatenated.
"""

import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys


def _fixture_log(event):
    # The import path the fixture process was given: the driver passes none (#6681).
    event.setdefault("pythonpath", os.environ.get("PYTHONPATH"))
    with Path("simulation-events.jsonl").open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(event, sort_keys=True) + "\n")


def _option(arguments, name):
    return arguments[arguments.index(name) + 1]


def _inline_kind(code):
    if "load_registry" in code:
        return "derive"
    if "bundle_path" in code:
        return "record-inputs"
    if "api_runner" in code:
        return "import-check"
    return "other"


def _mutate(config, key):
    """Change a fixture input's bytes in the middle of a stubbed command (#6672 tests)."""
    if config.get(key):
        with Path(config[key]).open("ab") as stream:
            stream.write(b"\nchanged by the fixture\n")


def _retarget(config, key):
    """Replace an input with a symlink to an identical copy outside the worktree (#6685 tests)."""
    if config.get(key):
        path, outside = Path(config[key][0]), Path(config[key][1])
        copy = outside / path.name
        copy.write_bytes(path.read_bytes())
        path.unlink()
        path.symlink_to(copy)


def _logged_events():
    path = Path("simulation-events.jsonl")
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def _python_dispatch(arguments):
    """Run the driver's inline Python unchanged; stub only the named d4d commands."""
    sys.path[:0] = [str(Path.cwd() / "src"), str(Path.cwd())]
    # Editable namespace setup may preload the package before the fixture's
    # source symlink is selected. No package functions have been imported here.
    sys.modules.pop("data_sheets_schema", None)
    config = json.loads(Path("simulation.json").read_text())
    selection = os.environ.get("D4D_MANIFEST")
    if arguments[0] == "-c" and config.get("gates"):
        if "from linkml.validator.cli import cli" in arguments[1]:
            _fixture_log({"event": "validate", "argv": arguments[2:]})
            return config.get("validate_exit", 0)
        if "runs.verify_request" in arguments[1]:
            _fixture_log({"event": "render-gate", "argv": arguments[2:], "d4d_manifest": selection})
            print("match")
            return 0
    if arguments[0] == "-":
        # The driver's transcript gate: Python text on standard input.
        _fixture_log({"event": "inline-python", "kind": "stdin"})
        sys.argv = ["-", *arguments[1:]]
        exec(compile(sys.stdin.read(), "<driver-stdin>", "exec"), {"__name__": "__main__"})
        return 0
    if arguments[0].endswith("agentic_observed.py"):
        _fixture_log({"event": "observer", "argv": arguments[1:]})
        print(json.dumps({"assistant_turns": 1, "output_tokens": 1}))
        return 0
    if arguments[0] == "-c":
        kind = _inline_kind(arguments[1])
        event = {"event": "inline-python", "kind": kind}
        if kind == "import-check":
            event["environment"] = {key: os.environ[key] for key in sorted(os.environ)
                                    if key not in ("CLAUDE_CODE_OAUTH_TOKEN",)}
        _fixture_log(event)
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
        _fixture_log({"event": "audit", "argv": argv, "d4d_manifest": selection,
                      "lock_held": bool(list(Path(".temp/launch").glob("*.lock")))})
        print("synthetic audit-bundles stub")
        _mutate(config, "mutate_on_audit")
        return config.get("audit_exit", 0)
    if argv[:2] == ["bundle", "chunk"]:
        _fixture_log({"event": "chunk-check", "argv": argv, "d4d_manifest": selection})
        print("synthetic chunk-check stub")
        return config.get("chunk_check_exit", 0)
    if argv[:2] == ["prompt", "render"]:
        _fixture_log({"event": "render", "argv": argv, "d4d_manifest": selection})
        _mutate(config, "mutate_on_render")
        _retarget(config, "retarget_on_render")
        # Changed at the Nth render of the invocation tree, once: [N, path].
        number, path = config.get("mutate_on_render_number", [0, None])
        if path and sum(1 for row in _logged_events() if row["event"] == "render") == number:
            with Path(path).open("ab") as stream:
                stream.write(b"\nchanged by the fixture between projects\n")
        spec = {"manifest": _option(argv, "--manifest"), "bundle": _option(argv, "--bundle"),
                "chunk_manifest": _option(argv, "--chunk-manifest"), "fixture": "synthetic"}
        spec.update(config.get("render_spec_override", {}))
        Path(_option(argv, "--out")).write_text("Synthetic fixture instruction.\n")
        Path(_option(argv, "--render-spec-out")).write_text(json.dumps(spec, sort_keys=True))
        return 0
    if config.get("gates") and argv[:2] == ["provenance", "annotate-observed"]:
        _fixture_log({"event": "annotate", "argv": argv})
        record = (Path("data/d4d_concatenated/claudecode_release_core") / _option(argv, "--label")
                  / (_option(argv, "--project") + "_provenance.yaml"))
        with record.open("a", encoding="utf-8") as stream:
            stream.write("\n# annotated by the fixture\n")
        return 0
    if config.get("gates"):
        gate = {("receipts", "check"): "receipts", ("download", "scope"): "scope",
                ("runs", "check"): "runs-check"}.get(tuple(argv[:2]))
        if gate:
            _fixture_log({"event": gate, "argv": argv, "root_manifest": root_manifest, "d4d_manifest": selection})
            if gate == "receipts":
                print("chunks 2/2 reviewed; snippets 3/3 verified; slots 4/5 with a receipt")
            if gate == "runs-check":
                print(config.get("runs_check_output", "1 run(s) checked, 1 subject to the requirement, 0 failing"))
            return config.get(gate.replace("-", "_") + "_exit", 0)
    raise AssertionError(f"a dry run reached a d4d command it must not run: {argv!r}")


def _provider_dispatch(arguments):
    _fixture_log({"event": "claude", "arguments": arguments})
    if arguments == ["--version"]:
        # Asked while the launch record is written: after the input check before that record and
        # before the last one before the launch, so an input changed here only the last can see.
        config = json.loads(Path("simulation.json").read_text())
        _mutate(config, "mutate_on_version")
        _retarget(config, "retarget_on_version")
        print("0.0.0 (fixture claude)")
        return 0
    session = json.loads(Path("simulation.json").read_text()).get("session")
    if session is not None:
        # A session the test gave: the files it wrote and the stream-json events it printed.
        for name, content in session.get("writes", {}).items():
            path = Path(name)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content)
        for event in session.get("events", []):
            print(json.dumps(event))
        return session.get("exit", 0)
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


def _link_or_copy(source, destination):
    try:
        os.link(source, destination)
    except OSError:
        shutil.copy2(source, destination)


def _simulation(tmp_path, name="worktree", package=None):
    root = tmp_path / name
    (root / "src").mkdir(parents=True)
    # The package source is a copy, hard-linked from one session-scoped copy: the scripts compare
    # the physical file of the imported module with the physical src of the worktree (#6694), so a
    # symlink to this checkout's source would be refused.
    shutil.copytree(package, root / "src/data_sheets_schema", copy_function=_link_or_copy)
    # Copied, not linked: a standalone manifest resolves its corpus from the directory it is in,
    # and every input must lie inside the worktree's physical root (#6668).
    (root / MANIFEST).write_bytes((ROOT / MANIFEST).read_bytes())
    release = root / "data/release_2026-12"
    release.mkdir(parents=True)
    for source in sorted((ROOT / "data/release_2026-12").glob("*_preprocessed*")):
        (release / source.name).write_bytes(source.read_bytes())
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


def package_copy(tmp_path_factory):
    copy = tmp_path_factory.mktemp("package") / "data_sheets_schema"
    shutil.copytree(ROOT / "src/data_sheets_schema", copy, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    return copy


package_copy = pytest.fixture(scope="session")(package_copy)


def simulation(tmp_path, package_copy):
    return _simulation(tmp_path, package=package_copy)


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


def _md5(path):
    return hashlib.md5(Path(path).read_bytes()).hexdigest()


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
    assert "STOP: D4D_SERIES_DRY_RUN takes 1 or is left unset" in result.stderr
    assert _events(root) == []
    assert not (root / ".temp").exists()


# The empty string is a set value, refused like any other (#6676).
test_a_dry_run_is_asked_for_with_exactly_one = pytest.mark.parametrize(
    "value", ["", "true", "yes", "0", "2"])(test_a_dry_run_is_asked_for_with_exactly_one)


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
    # A dry-run stream writes no state file (#6683).
    assert not (state / "stream_rep1.state").exists()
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
    for project in projects:
        for rep in ("1", "2"):
            _write_provenance(root, project, rep)
    result = _run_check(simulation, *projects, reps="2", D4D_MANIFEST="elsewhere/source_manifest.yaml")
    assert result.returncode == 0, (result.stdout, result.stderr)
    events = _events(root)
    kinds = [row["event"] for row in events]
    inline = [row.get("kind") for row in events if row["event"] == "inline-python"]
    # The interpreter check and one derivation per project, all before the first record gate,
    # then the record-inputs check of each record before that record's other gates (#6667).
    assert inline == ["import-check"] + ["derive"] * len(projects) + ["record-inputs"] * 4
    derivations = [i for i, row in enumerate(events) if row.get("kind") == "derive"]
    assert max(derivations) < kinds.index("validate")
    checks = [i for i, row in enumerate(events) if row.get("kind") == "record-inputs"]
    validations = [i for i, kind in enumerate(kinds) if kind == "validate"]
    assert all(check < validation for check, validation in zip(checks, validations[::2]))
    # No gate reads the caller's D4D_MANIFEST (#6673).
    assert all(row.get("d4d_manifest") is None for row in events if "d4d_manifest" in row)
    derived = {project: ("data/release_2026-12/" + project + "_preprocessed.txt",
                         "data/release_2026-12/" + project + "_preprocessed_chunks.yaml") for project in projects}
    for project, (bundle, chunks) in derived.items():
        assert f"inputs {project}: bundle {bundle}, chunk manifest {chunks} (derived from {MANIFEST})" in result.stdout
        for rep in ("1", "2"):
            assert (f"ok {project} rep{rep}: inputs=0 full=0 core=0 receipts=0 scope=0 runs_check=0 render=match"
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


def _budget(tmp_path, finished, *, next_project="VOICE", archived=None, states=None, counted=None, sessions=None):
    import json as _json
    series, model = "2026-12-09t", "claude-fable-5-2"
    tree = tmp_path / "tree"
    for (rep, project), cost in finished.items():
        cost, error = cost if isinstance(cost, tuple) else (cost, False)
        folder = tree / ".temp/launch/transcripts" / f"{series}_{model}-claudecode-generic-v9_rep{rep}"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{project}.stream.jsonl").write_text(
            _json.dumps({"type": "result", "total_cost_usd": cost, "is_error": error,
                         **({"session_id": sessions[(rep, project)]} if (rep, project) in (sessions or {}) else {})}) + "\n")
    state = tmp_path / "state"
    state.mkdir(exist_ok=True)
    # Archived overload attempts, at paths relative to the state directory (#6684).
    for relative, cost in (archived or {}).items():
        path = state / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(_json.dumps({"type": "result", "subtype": "error", "is_error": True,
                                     "api_error_status": 529, "total_cost_usd": cost,
                                     **({"session_id": sessions[relative]} if relative in (sessions or {}) else {})}) + "\n")
    for rep, text in (states or {}).items():
        (state / f"stream_rep{rep}.state").write_text(text + "\n")
    env = {"PATH": "/usr/bin:/bin", "D4D_BUDGET_BASE_PERCENT": "10", "D4D_BUDGET_POINTS_PER_USD": "1"}
    if counted:
        env["D4D_BUDGET_ALREADY_COUNTED"] = counted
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


# ---- review 1 of PR 6666 (#6667-#6676) ----------------------------------------------------

def _shell_string(script, name):
    """The single-quoted text a script assigns to NAME (NAME='...'), as the script runs it."""
    text = Path(script).read_text()
    start = text.index("\n" + name + "='") + len(name) + 3
    return text[start:text.index("'\n", start)]


def _transcript_gate():
    """The driver's transcript gate: the Python it feeds to the interpreter after a session."""
    text = RUN.read_text()
    start = text.index("<<'PYEOF'\n") + len("<<'PYEOF'\n")
    return text[start:text.index("\nPYEOF\n", start) + 1]


def _release_inputs(project):
    return (MANIFEST, "data/release_2026-12/" + project + "_preprocessed.txt",
            "data/release_2026-12/" + project + "_preprocessed_chunks.yaml")


def _record_inputs(root, project, **changes):
    manifest, bundle, chunks = _release_inputs(project)
    inputs = {"bundle_path": bundle, "bundle_md5": _md5(root / bundle),
              "chunks": {"path": chunks, "sha256": _sha256(root / chunks)},
              "source_manifest": {"path": manifest, "md5": _md5(root / manifest)}}
    inputs.update(changes)
    return inputs


def _write_provenance(root, project, rep="1", **changes):
    label = SERIES + "_" + MODEL + "-claudecode-generic-v9_rep" + rep
    path = root / "data/d4d_concatenated/claudecode_release_core" / label / (project + "_provenance.yaml")
    path.parent.mkdir(parents=True, exist_ok=True)
    # JSON is YAML; the check reads it with yaml.safe_load.
    path.write_text(json.dumps({"inputs": _record_inputs(root, project, **changes)}, indent=1))
    return path


def _study_inputs(root, project):
    """What a record of the study's corpus names: its manifest, bundle and chunk manifest."""
    return {"study bundle": {"bundle_path": "data/preprocessed/concatenated/" + project + "_preprocessed.txt"},
            "study manifest": {"source_manifest": {"path": "data/preprocessed/source_manifest.yaml",
                                                   "md5": "0" * 32}},
            "study chunks": {"chunks": {"path": "data/preprocessed/chunks/" + project + "_chunks.yaml",
                                        "sha256": "0" * 64}},
            "other bytes": {"bundle_md5": "0" * 32},
            "no hash": {"bundle_md5": None},
            "no chunks": {"chunks": None}}


def test_both_scripts_run_the_same_derivation_and_record_inputs_code():
    for name in ("DERIVE_PY", "RECORD_INPUTS_PY"):
        assert _shell_string(RUN, name) == _shell_string(CHECK, name)
        assert "'" not in _shell_string(RUN, name)


def test_the_record_inputs_check_refuses_a_record_of_the_study_corpus(simulation, case):
    """#6667: the driver's own code, run on a record that names other inputs than the selection."""
    root, _ = simulation
    project = "AI_READI"
    record = _write_provenance(root, project, **_study_inputs(root, project)[case])
    code = _shell_string(RUN, "RECORD_INPUTS_PY")
    done = subprocess.run([sys.executable, "-c", code, str(record), *_release_inputs(project)],
                          cwd=root, capture_output=True, text=True, timeout=60)
    assert done.returncode == 1, (done.stdout, done.stderr)
    assert "record inputs MISMATCH: " in done.stdout
    expected = {"study bundle": "bundle: the record names data/preprocessed/concatenated/",
                "study manifest": "source manifest: the record names data/preprocessed/source_manifest.yaml",
                "study chunks": "chunk manifest: the record names data/preprocessed/chunks/",
                "other bytes": "bundle: the record gives md5 " + "0" * 32,
                "no hash": "bundle: the record carries no md5 or sha256",
                "no chunks": "chunk manifest: the record names None"}[case]
    assert expected in done.stdout


test_the_record_inputs_check_refuses_a_record_of_the_study_corpus = pytest.mark.parametrize(
    "case", ["study bundle", "study manifest", "study chunks", "other bytes", "no hash", "no chunks"])(
        test_the_record_inputs_check_refuses_a_record_of_the_study_corpus)


def test_the_record_inputs_check_accepts_the_selection_and_compares_the_audited_bytes(simulation):
    root, _ = simulation
    project = "AI_READI"
    manifest, bundle, chunks = _release_inputs(project)
    code = _shell_string(RUN, "RECORD_INPUTS_PY")
    audited = [_sha256(root / manifest), _sha256(root / bundle), _sha256(root / chunks)]

    def check(record, *extra):
        return subprocess.run([sys.executable, "-c", code, str(record), manifest, bundle, chunks, *extra],
                              cwd=root, capture_output=True, text=True, timeout=60)

    record = _write_provenance(root, project)
    assert check(record).returncode == 0
    assert check(record, *audited).returncode == 0
    # An absolute recorded path counts when it resolves to the selected file.
    absolute = _write_provenance(root, project, rep="2", bundle_path=str(root / bundle),
                                 bundle_sha256=_sha256(root / bundle))
    assert check(absolute).returncode == 0
    # The preflight's sha256 of the bundle is not the bytes there now.
    done = check(record, audited[0], "f" * 64, audited[2])
    assert done.returncode == 1
    assert "bundle: " + bundle + " no longer has the sha256 the preflight audited" in done.stdout


def test_the_assembled_check_fails_a_record_naming_the_study_bundle(simulation):
    """#6667: the 2026-12 manifest is selected and the record names the study's bundle."""
    root, _ = simulation
    _configure(root, gates=True)
    _write_provenance(root, "AI_READI", **_study_inputs(root, "AI_READI")["study bundle"])
    _write_provenance(root, "VOICE")
    result = _run_check(simulation, "AI_READI", "VOICE")
    assert result.returncode == 1, (result.stdout, result.stderr)
    assert "FAIL AI_READI rep1: inputs=1 (no other gate run" in result.stdout
    assert ("record inputs MISMATCH: bundle: the record names data/preprocessed/concatenated/AI_READI_preprocessed.txt,"
            " the selection data/release_2026-12/AI_READI_preprocessed.txt") in result.stdout
    assert "ok VOICE rep1: inputs=0 full=0" in result.stdout
    assert "records checked: 2; failing: 1" in result.stdout
    # No other gate read the AI_READI record: every gate ran for VOICE only.
    gates = [row for row in _events(root) if row["event"] in ("receipts", "scope", "runs-check")]
    assert gates and all(_option(row["argv"], "--project") == "VOICE" for row in gates)
    assert len([row for row in _events(root) if row["event"] == "render-gate"]) == 1


def test_the_driver_gates_require_the_record_inputs_and_the_transcript():
    text = RUN.read_text()
    passing = text[text.index('  if grep -q "TRANSCRIPT: ok" "$GATE"'):text.index('echo "GATES: PASS"')]
    for line in ("^record_inputs_exit 0", "^runs_check_exit 0", "^observed_exit 0", "^render_gate_exit 0"):
        assert line in passing
    # The record-inputs check comes before every other record gate and gets the audited sha256.
    gates = text[text.index("# ---- gates"):]
    assert gates.index('"$PY" -c "$RECORD_INPUTS_PY"') < gates.index("--- validate full")
    assert '"$MANIFEST" "$BUNDLE" "$CHUNKS" "$MANIFEST_SHA" "$B_SHA" "$C_SHA"' in gates
    assert gates.index("record_inputs_exit") < gates.index("provenance annotate-observed")
    # runs check must report exactly one checked run (#6673).
    assert '"^1 run(s) checked, 1 subject to the requirement, 0 failing"' in gates
    assert '"$STREAM" "$MODEL" "$SERIES" "$MANIFEST" "$BUNDLE" "$W" "$CHUNKS"' in gates
    # #6741: the project is argument 10, before this run's launch files.
    assert '"$STREAM" "$MODEL" "$SERIES" "$MANIFEST" "$BUNDLE" "$W" "$CHUNKS" "$METHOD" "$LABEL" "$P" "$INSTR" "$SPEC"' in gates
    # The transcript gate is read before anything is written from the transcript (#6688).
    assert gates.index("TRANSCRIPT: ok") < gates.index("provenance annotate-observed")


SAMPLE_BUNDLE = "data/release_2026-12/SAMPLE_preprocessed.txt"
OWN_OUT = "data/d4d_concatenated/claudecode_release_core/" + LABEL
OWN_FULL_OUT = "data/d4d_concatenated/claudecode_release/" + LABEL


PRIOR_LABEL = "2026-11-25c_claude-fable-5-2-claudecode-generic-v9_rep1"
# The selected manifest declares the projects: the gate reads its registry there (#6748).
REGISTRY_MANIFEST = "# synthetic " + MANIFEST + "\nprojects:\n" + "".join(
    "  %s: []\n" % p for p in ("AI_READI", "CHORUS", "CM4AI", "SAMPLE", "VOICE", "VOICE_PEDIATRIC"))


def _tree(root):
    """A worktree's files as the gate meets them after a session: the release and study corpora,
    a prior record, this run's own output directories, the source manifest and a schema file.
    Idempotent: a test that has already made a directory or a link keeps it."""
    files = [MANIFEST, "src/data_sheets_schema/schema/data_sheets_schema_all.yaml",
             "data/preprocessed/source_manifest.yaml", "data/preprocessed/individual/SAMPLE_row1.txt",
             "data/d4d_concatenated/claudecode_release/" + PRIOR_LABEL + "/VOICE_d4d.yaml",
             "data/d4d_concatenated/claudecode_release_core/" + PRIOR_LABEL + "/VOICE_d4d_core.yaml"]
    for project in ("SAMPLE", "VOICE", "VOICE_PEDIATRIC"):
        files += ["data/release_2026-12/" + project + "_preprocessed.txt",
                  "data/release_2026-12/" + project + "_preprocessed_chunks.yaml",
                  "data/preprocessed/concatenated/" + project + "_preprocessed.txt",
                  "data/preprocessed/chunks/" + project + "_chunks.yaml"]
    for name in files:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            path.write_text(REGISTRY_MANIFEST if name == MANIFEST else "synthetic " + name + "\n")
    for name in (OWN_OUT, OWN_FULL_OUT, ".temp"):
        (root / name).mkdir(parents=True, exist_ok=True)


def _gate_on(tmp_path, *calls, manifest=MANIFEST, bundle=SAMPLE_BUNDLE,
             chunks="data/release_2026-12/SAMPLE_preprocessed_chunks.yaml", tree=True, init=None, root=None, launch=(),
             project="SAMPLE", label=LABEL, model=MODEL, series=SERIES):
    """The driver's transcript gate on a session of project (argument 10, #6741) that made the given
    calls, in a worktree at root (tmp_path unless given) whose files are on disk (_tree) unless tree is
    False: the gate decides by file identity, and a path that does not exist is judged by its nearest
    existing ancestor."""
    root = root or tmp_path
    if tree:
        _tree(root)
    stream = tmp_path / "session.stream.jsonl"
    events = [dict({"type": "system", "subtype": "init"}, **(init or {})),
              {"type": "assistant", "message": {"model": model, "content": [
                  {"type": "tool_use", "name": name, "input": arguments} for name, arguments in calls]}},
              {"type": "result", "subtype": "success", "is_error": False, "num_turns": 2, "duration_ms": 60000}]
    stream.write_text("".join(json.dumps(event) + "\n" for event in events))
    return subprocess.run([sys.executable, "-", str(stream), model, series, manifest, bundle, str(root), chunks,
                           "claudecode_release", label, project, *launch],
                          input=_transcript_gate(), capture_output=True, text=True, timeout=60)


def test_the_transcript_gate_fails_a_call_naming_the_study_corpus(tmp_path, call):
    """#6669: with the 2026-12 manifest selected, the study corpus is not this run's to read."""
    done = _gate_on(tmp_path, ("Read", {"file_path": SAMPLE_BUNDLE}), call)
    assert done.returncode == 0, done.stderr
    assert "TRANSCRIPT: NOT OK" in done.stdout


test_the_transcript_gate_fails_a_call_naming_the_study_corpus = pytest.mark.parametrize("call", [
    ("Read", {"file_path": "data/preprocessed/concatenated/SAMPLE_preprocessed.txt"}),
    ("Read", {"file_path": "/elsewhere/checkout/data/preprocessed/chunks/SAMPLE_chunks.yaml"}),
    ("Bash", {"command": "head -50 data/preprocessed/source_manifest.yaml"}),
    ("Grep", {"pattern": "consent", "path": "data/preprocessed/individual"}),
    ("Write", {"file_path": "data/preprocessed/concatenated/SAMPLE_preprocessed.txt", "content": "x"}),
    ("Glob", {"pattern": "data/preprocessed/chunks/*.yaml"}),
    # Not the study corpus, but a file the observer would credit to the bundle by its name.
    ("Read", {"file_path": "/elsewhere/SAMPLE_preprocessed.txt"}),
])(test_the_transcript_gate_fails_a_call_naming_the_study_corpus)


def test_the_transcript_gate_ignores_a_study_path_mentioned_in_written_content(tmp_path):
    """A report may name a study path in prose; only the fields that say what a call opens count."""
    prose = "The playbook default data/preprocessed/concatenated/ was replaced by the release bundle."
    # #6741: the report is the file the instruction names (<P>_reconciliation.md); other names in the
    # label's output directories are not this run's.
    done = _gate_on(tmp_path, ("Read", {"file_path": SAMPLE_BUNDLE}),
                    ("Write", {"file_path": OWN_OUT + "/SAMPLE_reconciliation.md", "content": prose}),
                    ("Edit", {"file_path": OWN_OUT + "/SAMPLE_reconciliation.md",
                              "old_string": "a", "new_string": prose}))
    assert "TRANSCRIPT: ok" in done.stdout, done.stdout + done.stderr


def test_the_transcript_gate_counts_reads_of_the_selected_bundle_by_its_exact_path(tmp_path):
    # Review 6 (#6731-#6734): Bash words are judged by identity too, so the listing of
    # data/release_2026-12 this test used as a harmless Bash call now fails (it lists the other
    # cohorts' bundles; see test_a_bash_command_reaching_data_outside_the_allowlist_fails_the_gate);
    # a Bash call on the selected bundle takes its place.
    done = _gate_on(tmp_path, ("Read", {"file_path": SAMPLE_BUNDLE}),
                    ("Read", {"file_path": "./" + SAMPLE_BUNDLE, "offset": 400}),
                    ("Read", {"file_path": str(tmp_path / SAMPLE_BUNDLE), "offset": 800}),
                    ("Bash", {"command": "wc -l " + SAMPLE_BUNDLE}))
    assert "TRANSCRIPT: ok" in done.stdout, done.stdout + done.stderr
    assert f"transcript Read of the selected bundle, by file identity ({SAMPLE_BUNDLE}): 3" in done.stdout
    assert "transcript tool calls naming the study corpus (" + MANIFEST + " selected): 0 []" in done.stdout
    # With the study's own manifest selected, its corpus is the run's input and is not refused.
    study = "data/preprocessed/concatenated/SAMPLE_preprocessed.txt"
    done = _gate_on(tmp_path, ("Read", {"file_path": study}),
                    manifest="data/preprocessed/source_manifest.yaml", bundle=study)
    assert "TRANSCRIPT: ok" in done.stdout, done.stdout + done.stderr
    assert "naming the study corpus: not checked" in done.stdout


def test_a_bundle_linked_outside_the_worktree_is_refused(simulation, tmp_path):
    """#6668: the derived bundle's physical target must be inside the worktree."""
    root, _ = simulation
    outside = tmp_path / "outside"
    outside.mkdir()
    bundle = root / _release_inputs("AI_READI")[1]
    (outside / bundle.name).write_bytes(bundle.read_bytes())
    bundle.unlink()
    bundle.symlink_to(outside / bundle.name)
    result = _run(simulation, "AI_READI")
    assert result.returncode == 3, (result.stdout, result.stderr)
    assert ("AI_READI STOP: the derived bundle " + _release_inputs("AI_READI")[1]
            + " resolves outside the worktree") in result.stdout
    assert not [row for row in _events(root) if row["event"] in ("audit", "render")]
    _assert_claude_never_invoked(root)


def test_a_release_directory_linked_outside_the_worktree_is_refused(simulation, tmp_path):
    """#6668: a symlinked parent directory leads outside as surely as a symlinked file."""
    root, _ = simulation
    _configure(root, gates=True)
    outside = tmp_path / "outside" / "release"
    outside.parent.mkdir()
    shutil.move(str(root / "data/release_2026-12"), str(outside))
    (root / "data/release_2026-12").symlink_to(outside, target_is_directory=True)
    result = _run(simulation, "AI_READI")
    assert result.returncode == 3, (result.stdout, result.stderr)
    assert "AI_READI STOP: the derived bundle" in result.stdout and "resolves outside the worktree" in result.stdout
    assert not [row for row in _events(root) if row["event"] in ("audit", "render")]
    checked = _run_check(simulation, "AI_READI")
    assert checked.returncode == 2, (checked.stdout, checked.stderr)
    assert "resolves outside the worktree" in checked.stderr
    assert "records checked" not in checked.stdout


def test_a_nested_manifest_is_refused_by_the_driver_and_the_check(simulation):
    """#6680 (formerly accepted, #6668): for a manifest below the root the package's run
    specification spells the inputs absolute and anchors the outputs at the manifest's directory, which the
    renderer stub hid. Both scripts now refuse it before anything runs, though it exists."""
    root, _ = simulation
    _configure(root, gates=True)
    below = root / "releases"
    (below / "data").mkdir(parents=True)
    shutil.copytree(root / "data/release_2026-12", below / "data/release_2026-12")
    (below / MANIFEST).write_bytes((root / MANIFEST).read_bytes())
    for result in (_run(simulation, "AI_READI", D4D_SERIES_MANIFEST="releases/" + MANIFEST),
                   _run_check(simulation, "AI_READI", D4D_SERIES_MANIFEST="releases/" + MANIFEST)):
        assert result.returncode == 2, (result.stdout, result.stderr)
        assert ("STOP: D4D_SERIES_MANIFEST must name a file at the worktree root (one path component, no /), not releases/"
                + MANIFEST) in result.stdout + result.stderr
    assert _events(root) == []
    assert not (root / ".temp").exists()


def test_an_absolute_bundle_outside_the_worktree_is_refused(simulation, tmp_path):
    root, _ = simulation
    outside = tmp_path / "outside"
    outside.mkdir()
    manifest, bundle, chunks = _release_inputs("AI_READI")
    for name in (bundle, chunks):
        (outside / Path(name).name).write_bytes((root / name).read_bytes())
    text = (root / MANIFEST).read_text()
    assert text.count("bundle: " + bundle + "\n") == 1
    (root / MANIFEST).write_text(text.replace("bundle: " + bundle + "\n",
                                              "bundle: " + str(outside / Path(bundle).name) + "\n"))
    result = _run(simulation, "AI_READI")
    assert result.returncode == 3, (result.stdout, result.stderr)
    assert "resolves outside the worktree" in result.stdout
    assert not [row for row in _events(root) if row["event"] in ("audit", "render")]


def _outside(tmp_path, root):
    return sorted(str(path) for path in tmp_path.rglob("*") if path != root and root not in path.parents)


def test_a_project_argument_is_a_plain_token_before_any_file_is_opened(simulation, tmp_path, project):
    """#6670, for the driver, the stream and the assembled check."""
    root, _ = simulation
    _plant_worktree_drivers(root)
    before = _outside(tmp_path, root)
    state = tmp_path / "state"
    results = [_run(simulation, "AI_READI", project),
               _run_stream(simulation, STREAM, state, "AI_READI", project),
               _run_check(simulation, "AI_READI", project)]
    for result in results:
        assert result.returncode == 2, (result.stdout, result.stderr)
        assert "STOP: a project name takes letters, digits and '_'" in result.stdout + result.stderr
    assert _outside(tmp_path, root) == before
    assert not list(tmp_path.rglob("escaped*"))
    assert _events(root) == []
    assert not (root / ".temp").exists() and not state.exists()


test_a_project_argument_is_a_plain_token_before_any_file_is_opened = pytest.mark.parametrize(
    "project", ["../../../escaped", "AI_READI/../../../../escaped", "", ".escaped", "_escaped", "A B"])(
        test_a_project_argument_is_a_plain_token_before_any_file_is_opened)


def _passed_run(root, project, launch_record):
    full = root / "data/d4d_concatenated/claudecode_release" / LABEL / (project + "_d4d.yaml")
    full.parent.mkdir(parents=True)
    full.write_text("id: synthetic\n")
    gate = root / ".temp/launch/gates" / (project + "_" + LABEL + ".txt")
    gate.parent.mkdir(parents=True)
    gate.write_text("Gates for a synthetic earlier run\nGATES: PASS\n")
    record = root / ".temp/launch" / (project + "_" + LABEL + ".launch.txt")
    record.write_text(launch_record)
    return record


def _launch_record(root, project, *, dry=False, study=False):
    manifest, bundle, chunks = _release_inputs(project)
    lines = ["DRY RUN: not launched"] if dry else []
    lines.append("Launch record: release series synthetic")
    if study:
        lines += ["bundle: data/preprocessed/concatenated/" + project + "_preprocessed.txt sha256 " + "0" * 64
                  + " (tracked, unchanged from HEAD)"]
    else:
        lines += [f"source manifest: {manifest} sha256 {_sha256(root / manifest)} (tracked, unchanged from HEAD)",
                  f"bundle: {bundle} sha256 {_sha256(root / bundle)} (tracked, unchanged from HEAD)",
                  f"chunk manifest: {chunks} sha256 {_sha256(root / chunks)} (tracked, unchanged from HEAD)"]
    return "\n".join(lines) + "\n"


def test_a_pass_is_reused_only_for_the_same_inputs(simulation, earlier):
    """#6671: a project that passed on other inputs stops the replicate; it is not relaunched."""
    root, _ = simulation
    text = _launch_record(root, "AI_READI", dry=(earlier == "dry run"), study=(earlier == "study"))
    record = _passed_run(root, "AI_READI", text)
    result = _run(simulation, "AI_READI", "VOICE")
    renders = [_option(row["argv"], "--project") for row in _events(root) if row["event"] == "render"]
    if earlier == "same":
        assert result.returncode == 0, (result.stdout, result.stderr)
        assert "AI_READI SKIPPED: already run under this label with gates PASS, on the selected" in result.stdout
        assert renders == ["VOICE"]
    else:
        assert result.returncode == 3, (result.stdout, result.stderr)
        assert "AI_READI STOP: already run under this label with gates PASS, but its launch record" in result.stdout
        assert renders == []
    assert record.read_text() == text
    _assert_claude_never_invoked(root)


test_a_pass_is_reused_only_for_the_same_inputs = pytest.mark.parametrize(
    "earlier", ["same", "study", "dry run"])(test_a_pass_is_reused_only_for_the_same_inputs)


def test_every_invocation_keeps_its_own_preflight_log(simulation):
    """#6671 and #6672: an earlier log is never overwritten, and success is never read from one."""
    root, _ = simulation
    old = root / ".temp/launch" / ("AI_READI_" + LABEL + ".preflight.txt")
    old.parent.mkdir(parents=True)
    old.write_text("audit_bundles_exit 0\nchunk_check_exit 0\n")
    assert _run(simulation, "AI_READI").returncode == 0
    _configure(root, audit_exit=1)
    result = _run(simulation, "AI_READI")
    assert result.returncode == 3, (result.stdout, result.stderr)
    assert "AI_READI STOP: the bundle or chunk manifest is not current under " + MANIFEST in result.stdout
    assert "audit-bundles exit 1" in result.stdout
    assert old.read_text() == "audit_bundles_exit 0\nchunk_check_exit 0\n"
    logs = sorted((root / ".temp/launch").glob("AI_READI_" + LABEL + ".preflight.*.txt"))
    assert len(logs) == 2
    assert [("audit_bundles_exit 1" in log.read_text()) for log in logs].count(True) == 1


def test_an_input_changed_during_the_audit_or_after_it_stops_the_launch(simulation, when):
    """#6672: the audited sha256 are compared again before each render and each launch record."""
    root, _ = simulation
    bundle = _release_inputs("AI_READI")[1]
    _configure(root, **{"mutate_on_" + when: bundle})
    result = _run(simulation, "AI_READI")
    assert result.returncode == 3, (result.stdout, result.stderr)
    expected = {"audit": "AI_READI STOP: the bundle or chunk manifest changed while it was audited",
                "render": "AI_READI STOP: the source manifest, bundle or chunk manifest changed after the preflight"}
    assert expected[when] in result.stdout
    assert not (root / ".temp/launch" / ("AI_READI_" + LABEL + ".launch.txt")).exists()
    _assert_claude_never_invoked(root)


test_an_input_changed_during_the_audit_or_after_it_stops_the_launch = pytest.mark.parametrize(
    "when", ["audit", "render"])(test_an_input_changed_during_the_audit_or_after_it_stops_the_launch)


def test_the_stream_checks_its_whole_project_list_before_the_first_launch(simulation, tmp_path):
    """#6672: a later project that cannot run stops the stream before the first one starts."""
    root, _ = simulation
    _plant_worktree_drivers(root)
    state = tmp_path / "state"
    result = _run_stream(simulation, STREAM, state, "AI_READI", "EXAMPLE")
    assert result.returncode == 3, (result.stdout, result.stderr)
    assert "EXAMPLE STOP: not declared by " + MANIFEST in result.stdout
    assert "the project list did not pass the driver's dry run (exit 3); no project started" in result.stdout
    assert "attempt 1" not in result.stdout
    assert not [row for row in _events(root) if row["event"] == "render"]
    assert not state.exists()
    _assert_claude_never_invoked(root)


def test_no_command_of_the_driver_reads_the_callers_manifest_selection(simulation):
    """#6673 and #6674: D4D_MANIFEST is unset, and the import check runs in the session's environment."""
    root, _ = simulation
    result = _run(simulation, "AI_READI", D4D_MANIFEST="elsewhere/source_manifest.yaml")
    assert result.returncode == 0, (result.stdout, result.stderr)
    events = _events(root)
    commands = [row for row in events if row["event"] in ("audit", "chunk-check", "render")]
    assert commands and all(row["d4d_manifest"] is None for row in commands)
    check = [row for row in events if row.get("kind") == "import-check"]
    # Once in the driver's own environment and once in the session's (#6681).
    assert len(check) == 2
    session = [row for row in check if "CLAUDE_CODE_DISABLE_ADVISOR_TOOL" in row["environment"]]
    assert len(session) == 1
    environment = session[0]["environment"]
    # The base environment the launch builds with env -i, not the driver's own.
    assert environment["CLAUDE_CODE_DISABLE_ADVISOR_TOOL"] == "1"
    assert environment["CLAUDE_CODE_DISABLE_AUTO_MEMORY"] == "1"
    assert environment["SHELL"] == "/bin/bash" and environment["LANG"] == "C"
    for name in ("D4D_SERIES_MANIFEST", "D4D_SERIES_DRY_RUN", "D4D_MANIFEST", "GIT_CEILING_DIRECTORIES",
                 "PYTHONDONTWRITEBYTECODE"):
        assert name not in environment
    _assert_claude_never_invoked(root)


def test_the_assembled_check_requires_exactly_one_checked_run(simulation):
    root, _ = simulation
    _configure(root, gates=True, runs_check_output="0 run(s) checked, 0 subject to the requirement, 0 failing")
    _write_provenance(root, "AI_READI")
    result = _run_check(simulation, "AI_READI")
    assert result.returncode == 1, (result.stdout, result.stderr)
    assert "FAIL AI_READI rep1: inputs=0 full=0 core=0 receipts=0 scope=0 runs_check=9 render=match" in result.stdout


def test_the_stream_refuses_an_empty_dry_run_value(simulation, tmp_path):
    """#6676: an exported empty D4D_SERIES_DRY_RUN is refused, not read as a live run."""
    root, _ = simulation
    state = tmp_path / "state"
    result = _run_stream(simulation, STREAM, state, "AI_READI", D4D_SERIES_DRY_RUN="")
    assert result.returncode == 2, (result.stdout, result.stderr)
    assert "STOP: D4D_SERIES_DRY_RUN takes 1 or is left unset" in result.stderr
    assert not state.exists() and _events(root) == []


def test_a_dry_run_stream_skips_the_budget_check(simulation, tmp_path):
    """#6676: with no calibration and no finished run, a dry run still runs and writes no STOP."""
    root, _ = simulation
    state = tmp_path / "state"
    result = _run_stream(simulation, STREAM, state, "AI_READI", "VOICE",
                         D4D_BUDGET_BASE_PERCENT=None, D4D_BUDGET_POINTS_PER_USD=None)
    assert result.returncode == 0, (result.stdout, result.stderr)
    assert result.stdout.count("budget: not checked (D4D_SERIES_DRY_RUN=1)") == 2
    assert "VOICE DRY RUN: not launched" in result.stdout
    assert not (state / "STOP").exists()
    _assert_claude_never_invoked(root)


def test_a_live_stream_still_runs_the_budget_check(simulation, tmp_path):
    """Without D4D_SERIES_DRY_RUN the budget check runs: no finished run, so it stops the stream."""
    root, _ = simulation
    state = tmp_path / "state"
    result = _run_stream(simulation, STREAM, state, "AI_READI", D4D_SERIES_DRY_RUN=None)
    assert result.returncode == 0, (result.stdout, result.stderr)
    assert "budget stop written; not starting AI_READI" in result.stdout
    assert "no finished run to scale from" in (state / "STOP").read_text()
    assert "attempt 1" not in result.stdout
    _assert_claude_never_invoked(root)


def test_budget_successor_counts_the_spend_of_an_error_result(tmp_path):
    """#6675: a failed session spent; it does not scale the estimate or stand for its project."""
    code, line = _budget(tmp_path, {("1", "AI_READI"): 24.0, ("2", "VOICE"): (5.0, True)})
    assert code == 0 and line["decision"] == "start"
    assert line["spent_usd_beyond_base"] == 29.0 and line["error_runs_in_spend"] == 1
    assert line["finished_runs"] == 1
    # VOICE is estimated from the unit (10 USD x 1.6), not from its partial 5 USD.
    assert line["fable_week_percent_now_estimate"] == 39.0
    assert line["fable_week_percent_if_started_estimate"] == 55.0


def test_budget_successor_scales_from_a_project_the_table_does_not_know(tmp_path):
    """#6675: a finished run of an unknown project scales the estimate when no known one exists."""
    code, line = _budget(tmp_path, {("1", "NEWSET"): 24.0})
    # Taken at the table maximum (2.4): one unit is 10 USD and VOICE (1.6) is estimated at 16.
    assert code == 0 and line["decision"] == "start"
    assert line["scaled_from"].startswith("projects the relative table does not know")
    assert line["fable_week_percent_if_started_estimate"] == 50.0
    # With a known run present, the unknown run neither scales the estimate nor is lost from spend.
    code, line = _budget(tmp_path / "both", {("1", "AI_READI"): 24.0, ("2", "NEWSET"): 1.0})
    assert line["scaled_from"] == "projects the relative table knows"
    assert line["fable_week_percent_now_estimate"] == 35.0
    assert line["fable_week_percent_if_started_estimate"] == 51.0


def test_budget_successor_estimates_an_unknown_next_project_at_the_table_maximum(tmp_path):
    code, line = _budget(tmp_path, {("1", "AI_READI"): 24.0}, next_project="NEWSET")
    assert code == 0 and line["fable_week_percent_if_started_estimate"] == 58.0


# ---- review 2 of PR 6666 (#6678-#6685) ----------------------------------------------------

def test_a_pass_from_other_inputs_listed_second_stops_before_anything_launches(simulation, earlier):
    """#6678: the reuse check runs for every project in the all-project preflight, so VOICE (new,
    listed first) is not rendered, recorded or launched when AI_READI, listed after it, passed on
    other inputs or left outputs without a pass."""
    root, _ = simulation
    if earlier == "unpassed":
        full = root / "data/d4d_concatenated/claudecode_release" / LABEL / "AI_READI_d4d.yaml"
        full.parent.mkdir(parents=True)
        full.write_text("id: synthetic\n")
    else:
        _passed_run(root, "AI_READI", _launch_record(root, "AI_READI", dry=(earlier == "dry run"),
                                                     study=(earlier == "study")))
    result = _run(simulation, "VOICE", "AI_READI")
    renders = [_option(row["argv"], "--project") for row in _events(root) if row["event"] == "render"]
    assert "VOICE PREFLIGHT ok" in result.stdout
    if earlier == "same":
        assert result.returncode == 0, (result.stdout, result.stderr)
        assert renders == ["VOICE"]
        assert "AI_READI SKIPPED: already run under this label with gates PASS, on the selected" in result.stdout
    else:
        assert result.returncode == 3, (result.stdout, result.stderr)
        expected = ("AI_READI STOP: outputs or a transcript exist for this label without a passing gate file"
                    if earlier == "unpassed" else
                    "AI_READI STOP: already run under this label with gates PASS, but its launch record")
        assert expected in result.stdout
        assert renders == []
        assert not (root / ".temp/launch" / ("VOICE_" + LABEL + ".launch.txt")).exists()
        assert "VOICE DRY RUN" not in result.stdout
    _assert_claude_never_invoked(root)


test_a_pass_from_other_inputs_listed_second_stops_before_anything_launches = pytest.mark.parametrize(
    "earlier", ["same", "study", "dry run", "unpassed"])(
        test_a_pass_from_other_inputs_listed_second_stops_before_anything_launches)


def test_the_transcript_gate_resolves_a_path_against_the_worktree(tmp_path, value):
    """#6679: a spelling that resolves into the study corpus fails, not only the literal text."""
    if "<link>" in value:
        (tmp_path / "data/preprocessed/concatenated").mkdir(parents=True)
        (tmp_path / "data/release_2026-12").mkdir(parents=True)
        (tmp_path / "data/release_2026-12/link").symlink_to(tmp_path / "data/preprocessed/concatenated",
                                                             target_is_directory=True)
    value = value.replace("<root>", str(tmp_path)).replace("<link>", "data/release_2026-12/link")
    name, field = ("Glob", "pattern") if "*" in value else ("Read", "file_path")
    done = _gate_on(tmp_path, ("Read", {"file_path": SAMPLE_BUNDLE}), (name, {field: value}))
    assert done.returncode == 0, done.stderr
    assert "TRANSCRIPT: NOT OK" in done.stdout
    assert "transcript tool calls naming the study corpus (" + MANIFEST + " selected): 1 " in done.stdout


test_the_transcript_gate_resolves_a_path_against_the_worktree = pytest.mark.parametrize("value", [
    "./data/preprocessed/chunks/SAMPLE_chunks.yaml",
    # Matched by none of the four literal texts; only the resolved path finds them.
    "data/./preprocessed/chunks/SAMPLE_chunks.yaml",
    "data/release_2026-12/../preprocessed/concatenated/SAMPLE_preprocessed.txt",
    "<root>/data/release_2026-12/../preprocessed/individual/SAMPLE_row1.txt",
    "data/../data/preprocessed/source_manifest.yaml",
    "<link>/SAMPLE_preprocessed.txt",
    "data/./preprocessed/chunks/*.yaml",
])(test_the_transcript_gate_resolves_a_path_against_the_worktree)


def test_the_transcript_gate_does_not_read_a_grep_pattern_as_a_path(tmp_path):
    """#6679: a Grep's pattern is a regular expression; searching the release manifest for the
    study path it mentions reads nothing of the study corpus."""
    done = _gate_on(tmp_path, ("Read", {"file_path": SAMPLE_BUNDLE}),
                    ("Grep", {"pattern": "data/preprocessed/concatenated", "path": MANIFEST}))
    assert "TRANSCRIPT: ok" in done.stdout, done.stdout + done.stderr
    assert "transcript tool calls naming the study corpus (" + MANIFEST + " selected): 0 []" in done.stdout


def test_the_driver_runs_its_python_without_the_callers_import_path(simulation):
    """#6681: PYTHONPATH and PYTHONHOME are unset for the driver's own Python commands, and the
    import check runs in the driver's environment as well as the session's."""
    root, _ = simulation
    result = _run(simulation, "AI_READI", PYTHONPATH=str(root / "elsewhere/src"), PYTHONHOME=str(root / "elsewhere"))
    assert result.returncode == 0, (result.stdout, result.stderr)
    events = _events(root)
    python = [row for row in events if row["event"] in ("inline-python", "audit", "chunk-check", "render")]
    assert {row["event"] for row in python} == {"inline-python", "audit", "chunk-check", "render"}
    assert all(row["pythonpath"] is None for row in python)
    checks = [row["environment"] for row in events if row.get("kind") == "import-check"]
    assert len(checks) == 2
    driver = [environment for environment in checks if "CLAUDE_CODE_DISABLE_ADVISOR_TOOL" not in environment]
    assert len(driver) == 1 and driver[0].get("D4D_SERIES_MANIFEST") == MANIFEST
    assert "PYTHONPATH" not in driver[0] and "PYTHONHOME" not in driver[0]
    _assert_claude_never_invoked(root)


def test_the_import_check_takes_the_worktree_path_as_an_argument(tmp_path, package_copy):
    """#6681: a worktree path with an apostrophe; it was spliced into the Python text."""
    simulation = _simulation(tmp_path, name="work'tree", package=package_copy)
    root, _ = simulation
    result = _run(simulation, "AI_READI")
    assert result.returncode == 0, (result.stdout, result.stderr)
    assert len([row for row in _events(root) if row.get("kind") == "import-check"]) == 2
    assert "AI_READI DRY RUN: not launched" in result.stdout
    _assert_claude_never_invoked(root)


def _overloaded_attempt(root, project, label=LABEL):
    """What a live attempt the provider overloaded before any model turn leaves (#6682)."""
    stream = root / ".temp/launch/transcripts" / label / (project + ".stream.jsonl")
    stream.parent.mkdir(parents=True, exist_ok=True)
    stream.write_text(json.dumps({"type": "system", "subtype": "init"}) + "\n"
                      + json.dumps({"type": "result", "subtype": "error", "is_error": True,
                                    "api_error_status": 529, "total_cost_usd": 0}) + "\n")
    gate = root / ".temp/launch/gates" / (project + "_" + label + ".txt")
    gate.parent.mkdir(parents=True, exist_ok=True)
    gate.write_text("Gates for an overloaded attempt\nGATES: FAIL\n")
    record = root / ".temp/launch" / (project + "_" + label + ".launch.txt")
    record.parent.mkdir(parents=True, exist_ok=True)
    record.write_text("Launch record: overloaded\n")
    return stream


def test_a_stopped_stream_runs_nothing_before_its_dry_run(simulation, tmp_path):
    """#6682: the STOP file is read before the whole-list dry run audits or renders anything."""
    root, _ = simulation
    state = tmp_path / "state"
    state.mkdir()
    (state / "STOP").write_text("stopped by hand\n")
    result = _run_stream(simulation, STREAM, state, "AI_READI", "VOICE")
    assert result.returncode == 0, (result.stdout, result.stderr)
    assert "STOP file present (stopped by hand" in result.stdout
    assert "checking the project list" not in result.stdout
    assert _events(root) == []
    assert not (root / ".temp").exists()
    assert sorted(path.name for path in state.iterdir()) == ["STOP"]


def test_a_live_stream_archives_a_left_overload_attempt_before_its_dry_run(simulation, tmp_path):
    """#6682: an attempt overloaded before any model turn, left by an interrupted stream, is
    archived (to the next free attempt directory) before the whole-list dry run, which then
    passes. No calibration, so the budget check stops the stream before any launch."""
    root, _ = simulation
    state = tmp_path / "state"
    earlier = state / "overload-attempts/rep1/AI_READI-attempt1"
    earlier.mkdir(parents=True)
    (earlier / "AI_READI.stream.jsonl").write_text("an earlier attempt\n")
    stream = _overloaded_attempt(root, "AI_READI")
    text = stream.read_text()
    result = _run_stream(simulation, STREAM, state, "AI_READI", D4D_SERIES_DRY_RUN=None,
                         D4D_BUDGET_BASE_PERCENT=None, D4D_BUDGET_POINTS_PER_USD=None)
    assert result.returncode == 0, (result.stdout, result.stderr)
    kept = state / "overload-attempts/rep1/AI_READI-attempt2"
    assert (kept / "AI_READI.stream.jsonl").read_text() == text
    assert (kept / ("AI_READI_" + LABEL + ".txt")).exists()
    assert (earlier / "AI_READI.stream.jsonl").read_text() == "an earlier attempt\n"
    assert not stream.exists()
    assert "AI_READI: an attempt overloaded (529) before any model turn, left by an earlier stream" in result.stdout
    assert "AI_READI DRY RUN: not launched" in result.stdout
    assert "budget stop written; not starting AI_READI" in result.stdout
    assert "attempt 1" not in result.stdout
    _assert_claude_never_invoked(root)


def test_a_dry_run_stream_moves_no_overload_attempt_and_leaves_its_project_out(simulation, tmp_path):
    """#6682: a dry run neither archives nor stops on such an attempt; it checks the rest."""
    root, _ = simulation
    state = tmp_path / "state"
    stream = _overloaded_attempt(root, "AI_READI")
    result = _run_stream(simulation, STREAM, state, "AI_READI", "VOICE")
    # Not a success (#6692): the project it could not validate is named and the exit is not 0, but
    # the rest is still checked.
    assert result.returncode == 3, (result.stdout, result.stderr)
    assert stream.exists()
    assert not state.exists()
    assert "AI_READI: an attempt overloaded (529) before any model turn awaits archiving" in result.stdout
    assert "DRY RUN INCOMPLETE: not validated, because an overloaded attempt awaits archiving by a live stream: AI_READI" \
        in result.stdout
    assert "ALL PROJECTS OF THIS STREAM FINISHED" not in result.stdout
    assert "VOICE DRY RUN: not launched" in result.stdout
    renders = [_option(row["argv"], "--project") for row in _events(root) if row["event"] == "render"]
    assert set(renders) == {"VOICE"}
    _assert_claude_never_invoked(root)


def test_a_dry_run_stream_leaves_a_live_reservation_alone(simulation, tmp_path):
    """#6683: a dry run writes nothing to the state file the budget check reads."""
    root, _ = simulation
    state = tmp_path / "state"
    state.mkdir()
    (state / "stream_rep1.state").write_text("running VOICE\n")
    result = _run_stream(simulation, STREAM, state, "AI_READI")
    assert result.returncode == 0, (result.stdout, result.stderr)
    assert "AI_READI DRY RUN: not launched" in result.stdout
    assert (state / "stream_rep1.state").read_text() == "running VOICE\n"
    assert sorted(path.name for path in state.iterdir()) == ["stream_rep1.state"]
    _assert_claude_never_invoked(root)


def test_budget_successor_counts_the_spend_of_archived_overload_attempts(tmp_path):
    """#6684: archived attempts are spend, read at the stream's layout exactly, and neither scale
    the estimate nor cancel the reservation of the retry now running."""
    archived = {"overload-attempts/rep1/VOICE-attempt1/VOICE.stream.jsonl": 3.0,
                "overload-attempts/rep2/VOICE-attempt3/VOICE.stream.jsonl": 0.5,
                # Not the stream's layout: none of these is read.
                "overload-attempts/rep1/VOICE-attempt1/CHORUS.stream.jsonl": 100.0,
                "overload-attempts/repX/VOICE-attempt1/VOICE.stream.jsonl": 100.0,
                "overload-attempts/rep1/VOICE.stream.jsonl": 100.0,
                "overload-attempts/rep1/VOICE-attemptA/VOICE.stream.jsonl": 100.0}
    code, line = _budget(tmp_path, {("1", "AI_READI"): 24.0}, archived=archived, states={"2": "running VOICE"})
    assert code == 0 and line["decision"] == "start"
    assert line["spent_usd_beyond_base"] == 27.5
    assert line["overload_attempts_in_spend"] == 2 and line["overload_usd_in_spend"] == 3.5
    assert line["finished_runs"] == 1 and line["error_runs_in_spend"] == 0
    assert line["fable_week_percent_now_estimate"] == 37.5
    # rep2's retry of VOICE is still reserved: 37.5 + 16 (VOICE next) + 16 (VOICE in flight).
    assert line["in_flight_elsewhere"] == ["VOICE"]
    assert line["fable_week_percent_if_started_estimate"] == 69.5
    # An attempt of the run the base reading already contains came before it: not counted again.
    code, line = _budget(tmp_path / "counted", {("1", "AI_READI"): 24.0}, counted="1:AI_READI",
                         archived={"overload-attempts/rep1/AI_READI-attempt1/AI_READI.stream.jsonl": 2.0,
                                   "overload-attempts/rep1/VOICE-attempt1/VOICE.stream.jsonl": 3.0})
    assert line["spent_usd_beyond_base"] == 3.0 and line["overload_attempts_in_spend"] == 1


def test_the_last_input_check_before_the_launch_stops_it(simulation, tmp_path, change):
    """#6685: the check immediately before the launch, with the launch stubbed. The input is
    changed while the launch record is written (the fake claude's --version), after every
    earlier check: its bytes, or a symlink to an identical copy outside the worktree. Without
    a change the stub's launch is reached; with one it is never called."""
    root, base = simulation
    assert shutil.which("claude", path=base["PATH"]) == str(root / "bin/claude")
    bundle = _release_inputs("AI_READI")[1]
    outside = tmp_path / "outside"
    outside.mkdir()
    _configure(root, **{"none": {}, "bytes": {"mutate_on_version": bundle},
                        "retarget": {"retarget_on_version": [bundle, str(outside)]}}[change])
    home, config = tmp_path / "home", tmp_path / "claude-config"
    home.mkdir()
    config.mkdir()
    result = _run(simulation, "AI_READI", D4D_SERIES_DRY_RUN=None, HOME=str(home), D4D_SERIES_CONFIG_DIR=str(config))
    calls = [row["arguments"] for row in _events(root) if row["event"] == "claude"]
    assert ["--version"] in calls
    launches = [arguments for arguments in calls if "-p" in arguments]
    record = (root / ".temp/launch" / ("AI_READI_" + LABEL + ".launch.txt")).read_text()
    # The stub's launch fails, or the check stops it: the replicate stops either way.
    assert result.returncode == 3, (result.stdout, result.stderr)
    if change == "none":
        assert len(launches) == 1 and "AI_READI LAUNCHED instruction" in result.stdout
        assert "NOT LAUNCHED" not in record
        return
    assert launches == [] and "LAUNCHED instruction" not in result.stdout
    assert ("AI_READI STOP: the source manifest, bundle or chunk manifest changed after the preflight audited it (see "
            in result.stdout)
    assert result.stdout.rstrip().endswith("; not launched")
    last = record.rstrip("\n").splitlines()[-1]
    assert last.startswith("NOT LAUNCHED: the source manifest, bundle or chunk manifest changed after the preflight")
    assert {"bytes": bundle + " no longer has the sha256 audited",
            "retarget": bundle + " resolves outside the worktree"}[change] in last


test_the_last_input_check_before_the_launch_stops_it = pytest.mark.parametrize(
    "change", ["none", "bytes", "retarget"])(test_the_last_input_check_before_the_launch_stops_it)


def test_an_input_retargeted_outside_after_the_audit_stops_before_the_launch_record(simulation, tmp_path):
    """#6685: identical bytes through a symlink leading outside the worktree are not the input
    audited; the check before the launch record resolves the path again."""
    root, _ = simulation
    bundle = _release_inputs("AI_READI")[1]
    outside = tmp_path / "outside"
    outside.mkdir()
    _configure(root, retarget_on_render=[bundle, str(outside)])
    result = _run(simulation, "AI_READI")
    assert result.returncode == 3, (result.stdout, result.stderr)
    assert (root / bundle).is_symlink() and (root / bundle).read_bytes() == (outside / Path(bundle).name).read_bytes()
    assert ("AI_READI STOP: the source manifest, bundle or chunk manifest changed after the preflight audited it"
            in result.stdout)
    assert bundle + " resolves outside the worktree; no launch record written" in result.stdout
    assert not (root / ".temp/launch" / ("AI_READI_" + LABEL + ".launch.txt")).exists()
    _assert_claude_never_invoked(root)


def test_the_record_inputs_check_refuses_a_selected_file_resolving_outside(simulation, tmp_path):
    """#6685: the record gate reads the selected file where it resolves, which must be inside."""
    root, _ = simulation
    project = "AI_READI"
    manifest, bundle, chunks = _release_inputs(project)
    record = _write_provenance(root, project)
    outside = tmp_path / "outside"
    outside.mkdir()
    _retarget({"bundle": [str(root / bundle), str(outside)]}, "bundle")
    code = _shell_string(RUN, "RECORD_INPUTS_PY")
    done = subprocess.run([sys.executable, "-c", code, str(record), manifest, bundle, chunks],
                          cwd=root, capture_output=True, text=True, timeout=60)
    assert done.returncode == 1, (done.stdout, done.stderr)
    assert "record inputs MISMATCH: bundle: the selected " + bundle + " resolves outside the worktree" in done.stdout


def test_an_absolute_path_a_root_manifest_declares_inside_the_worktree_is_spelled_relative(simulation):
    """#6668, after #6680: with the manifest at the root, an absolute bundle path it declares for a
    file inside the worktree is still accepted and spelled relative to the root."""
    root, _ = simulation
    manifest, bundle, chunks = _release_inputs("AI_READI")
    text = (root / MANIFEST).read_text()
    assert text.count("bundle: " + bundle + "\n") == 1
    (root / MANIFEST).write_text(text.replace("bundle: " + bundle + "\n",
                                              "bundle: " + os.path.realpath(root / bundle) + "\n"))
    result = _run(simulation, "AI_READI")
    assert result.returncode == 0, (result.stdout, result.stderr)
    render = next(row["argv"] for row in _events(root) if row["event"] == "render")
    assert (_option(render, "--bundle"), _option(render, "--chunk-manifest")) == (bundle, chunks)
    _assert_claude_never_invoked(root)


# ---- review 3 of PR 6666 (#6687-#6696) ----------------------------------------------------

def _live_account(tmp_path):
    """A temporary home and configuration directory, so a live line reaches only the fake claude."""
    home, config = tmp_path / "home", tmp_path / "claude-config"
    home.mkdir(exist_ok=True)
    config.mkdir(exist_ok=True)
    return {"HOME": str(home), "D4D_SERIES_CONFIG_DIR": str(config)}


def _stream(simulation, state, *projects, series=SERIES, model=MODEL, rep="1", **environment):
    root, base = simulation
    env = {**base, "D4D_BUDGET_BASE_PERCENT": "0", "D4D_BUDGET_POINTS_PER_USD": "1", **environment}
    env = {key: value for key, value in env.items() if value is not None}
    return subprocess.run(["/bin/bash", str(STREAM), str(root), series, model, "high", rep, str(state), *projects],
                          cwd=root, env=env, text=True, capture_output=True, timeout=300)


def _session(root, project, calls):
    """What the fake claude writes and prints for a session that made the given tool calls."""
    base = "data/d4d_concatenated"
    core = base + "/claudecode_release_core/" + LABEL
    provenance = json.dumps({"inputs": _record_inputs(root, project)}, indent=1)
    writes = {base + "/claudecode_release/" + LABEL + "/" + project + "_d4d.yaml": "id: synthetic\n",
              core + "/" + project + "_d4d_core.yaml": "id: synthetic\n",
              core + "/" + project + "_coverage_receipt.yaml": "synthetic: 1\n",
              core + "/" + project + "_reconciliation.md": "synthetic\n",
              core + "/" + project + "_provenance.yaml": provenance}
    events = [{"type": "system", "subtype": "init"},
              {"type": "assistant", "message": {"model": MODEL, "content": [
                  {"type": "tool_use", "name": name, "input": arguments} for name, arguments in calls]}},
              {"type": "result", "subtype": "success", "is_error": False, "num_turns": 1, "duration_ms": 1000}]
    return {"writes": writes, "events": events, "exit": 0}, provenance, core + "/" + project + "_provenance.yaml"


# #6687: a Grep or a Glob searches below a root, which must not touch the study corpus.
def test_the_transcript_gate_fails_a_search_whose_root_touches_the_study_corpus(tmp_path, call):
    (tmp_path / "data/preprocessed/concatenated").mkdir(parents=True)
    (tmp_path / "data/release_2026-12").mkdir(parents=True)
    (tmp_path / "data/release_2026-12/link").symlink_to(tmp_path / "data/preprocessed", target_is_directory=True)
    name, arguments = call
    arguments = {key: value.replace("<root>", str(tmp_path)) for key, value in arguments.items()}
    done = _gate_on(tmp_path, ("Read", {"file_path": SAMPLE_BUNDLE}), (name, arguments))
    assert done.returncode == 0, done.stderr
    assert "TRANSCRIPT: NOT OK" in done.stdout
    assert "transcript tool calls naming the study corpus (" + MANIFEST + " selected): 1 " in done.stdout


test_the_transcript_gate_fails_a_search_whose_root_touches_the_study_corpus = pytest.mark.parametrize("call", [
    ("Grep", {"pattern": "consent", "path": "data/preprocessed", "glob": "*_chunks.yaml"}),
    ("Grep", {"pattern": "consent", "path": "data", "glob": "**/*.txt"}),
    ("Grep", {"pattern": "consent", "glob": "*.yaml"}),
    ("Grep", {"pattern": "consent"}),
    ("Grep", {"pattern": "consent", "path": "<root>", "glob": "*.yaml"}),
    ("Grep", {"pattern": "consent", "path": "data/release_2026-12/..", "glob": "*.yaml"}),
    ("Grep", {"pattern": "consent", "path": "data", "glob": "release_2026-12/link/*.txt"}),
    ("Grep", {"pattern": "consent", "path": ".", "glob": "data/**/*.txt"}),
    ("Glob", {"path": "data/preprocessed", "pattern": "chunks/*.yaml"}),
    ("Glob", {"path": "data", "pattern": "preprocessed/**/*.txt"}),
    ("Glob", {"pattern": "**/*_chunks.yaml"}),
    ("Glob", {"pattern": "data/release_2026-12/../preprocessed/*.txt"}),
])(test_the_transcript_gate_fails_a_search_whose_root_touches_the_study_corpus)


def test_the_transcript_gate_accepts_a_search_the_glob_confines_to_the_release(tmp_path, call):
    done = _gate_on(tmp_path, ("Read", {"file_path": SAMPLE_BUNDLE}), call)
    assert "TRANSCRIPT: ok" in done.stdout, done.stdout + done.stderr
    assert "transcript tool calls naming the study corpus (" + MANIFEST + " selected): 0 []" in done.stdout


test_the_transcript_gate_accepts_a_search_the_glob_confines_to_the_release = pytest.mark.parametrize("call", [
    ("Grep", {"pattern": "x", "path": SAMPLE_BUNDLE}),
    # #6741: a search of the label's output directories names this project's own file; the directory
    # itself holds every project's records of the label (test_a_search_of_the_label_directory_fails).
    ("Grep", {"pattern": "x", "path": OWN_OUT + "/SAMPLE_provenance.yaml"}),
    ("Grep", {"pattern": "x", "path": OWN_OUT, "glob": "/SAMPLE_reconciliation.md"}),
    ("Grep", {"pattern": "x", "path": "data/d4d_concatenated/claudecode_release_core", "glob": LABEL + "/SAMPLE_d4d_core.yaml"}),
    ("Glob", {"path": "data/d4d_concatenated/claudecode_release", "pattern": LABEL + "/SAMPLE_d4d.yaml"}),
    # A leading slash anchors the glob at the root (ripgrep), so it confines like a literal segment.
    ("Grep", {"pattern": "x", "path": "data/release_2026-12", "glob": "/SAMPLE_preprocessed.txt"}),
    ("Grep", {"pattern": "x", "path": "src", "glob": "**/*.py"}),
    # #6740: a glob with no wildcard character names one path, judged like a Read of it: the selected
    # bundle and chunk manifest, from the worktree root or from data/ (restored: review 6 had turned
    # these three into expected failures).
    ("Grep", {"pattern": "x", "glob": "data/release_2026-12/SAMPLE_preprocessed.txt"}),
    ("Grep", {"pattern": "x", "path": "data", "glob": "release_2026-12/SAMPLE_preprocessed_chunks.yaml"}),
    ("Glob", {"pattern": "data/release_2026-12/SAMPLE_preprocessed.txt"}),
    ("Grep", {"pattern": "x", "glob": "/data/release_2026-12/SAMPLE_preprocessed.txt"}),
    ("Grep", {"pattern": "x", "path": ".", "glob": "/data/release_2026-12/SAMPLE_preprocessed_chunks.yaml"}),
    ("Grep", {"pattern": "x", "glob": "data/preprocessed/../release_2026-12/SAMPLE_preprocessed.txt"}),
])(test_the_transcript_gate_accepts_a_search_the_glob_confines_to_the_release)


# Review 6 (#6731-#6734): a glob with a wildcard is not interpreted: from a root at or above data/, its
# first segment must itself be a literal name clear of data/ or an allowlisted file or directory, and
# "data" (or data/'s children here) is neither. A glob with no wildcard is a path (#6740, above).
# #6741: the label's output directories hold every project's records, so a wildcard below them
# confines nothing either.
def test_a_glob_is_judged_by_its_first_segment_only(tmp_path, call):
    done = _gate_on(tmp_path, ("Read", {"file_path": SAMPLE_BUNDLE}), call)
    assert "TRANSCRIPT: NOT OK" in done.stdout, done.stdout + done.stderr
    assert "not confined by its glob" in done.stdout


test_a_glob_is_judged_by_its_first_segment_only = pytest.mark.parametrize("call", [
    ("Grep", {"pattern": "x", "path": "data/d4d_concatenated", "glob": "claudecode_release_core/" + LABEL + "/*.yaml"}),
    ("Glob", {"pattern": OWN_FULL_OUT + "/**/*.yaml"}),
    ("Grep", {"pattern": "x", "glob": "data/release_2026-12/SAMPLE_preprocessed.tx?"}),
    ("Grep", {"pattern": "x", "glob": "data/release_2026-12/SAMPLE_preprocessed.{txt,yaml}"}),
    ("Glob", {"pattern": "data/release_2026-12/[S]AMPLE_preprocessed.txt"}),
    # #6741: these passed while the label's directories were allowlisted whole.
    ("Grep", {"pattern": "x", "path": "data/d4d_concatenated/claudecode_release_core", "glob": LABEL + "/*.yaml"}),
    ("Glob", {"path": "data/d4d_concatenated/claudecode_release", "pattern": LABEL + "/**/*.yaml"}),
    ("Grep", {"pattern": "x", "path": OWN_OUT}),
    ("Glob", {"path": OWN_OUT, "pattern": "*.yaml"}),
])(test_a_glob_is_judged_by_its_first_segment_only)


# #6740: a glob with no wildcard is judged as the one path it names, so one that names another file
# fails like a Read of that file would.
def test_a_wildcard_free_glob_naming_another_file_fails(tmp_path, call):
    done = _gate_on(tmp_path, ("Read", {"file_path": SAMPLE_BUNDLE}), call)
    assert "TRANSCRIPT: NOT OK" in done.stdout, done.stdout + done.stderr
    assert "not confined by its glob" in done.stdout


test_a_wildcard_free_glob_naming_another_file_fails = pytest.mark.parametrize("call", [
    ("Grep", {"pattern": "x", "glob": "data/release_2026-12/VOICE_preprocessed.txt"}),
    ("Grep", {"pattern": "x", "glob": "/data/release_2026-12/VOICE_preprocessed_chunks.yaml"}),
    ("Grep", {"pattern": "x", "path": "data", "glob": "preprocessed/concatenated/SAMPLE_preprocessed.txt"}),
    ("Grep", {"pattern": "x", "glob": "data/release_2026-12"}),
    ("Grep", {"pattern": "x", "glob": "data/release_2026-12/SAMPLE_preprocessed.txt/../VOICE_preprocessed.txt"}),
    ("Grep", {"pattern": "x", "glob": "data/release_2026-12/SAMPLE_preprocessed.txt,data/release_2026-12/VOICE_preprocessed.txt"}),
    ("Grep", {"pattern": "x", "glob": OWN_OUT + "/VOICE_d4d_core.yaml"}),
    ("Glob", {"pattern": "data/d4d_concatenated/claudecode_release/" + PRIOR_LABEL + "/VOICE_d4d.yaml"}),
])(test_a_wildcard_free_glob_naming_another_file_fails)


def test_a_read_of_a_selected_input_spelled_through_the_study_directory_is_not_failed(tmp_path):
    """#6687: the literal match never fails a path that resolves to a selected input."""
    through = "data/preprocessed/chunks/../../release_2026-12/"
    done = _gate_on(tmp_path, ("Read", {"file_path": SAMPLE_BUNDLE}),
                    ("Read", {"file_path": through + "SAMPLE_preprocessed.txt", "offset": 400}),
                    ("Read", {"file_path": through + "SAMPLE_preprocessed_chunks.yaml"}),
                    ("Read", {"file_path": "./data/preprocessed/concatenated/../../../" + MANIFEST}))
    assert "TRANSCRIPT: ok" in done.stdout, done.stdout + done.stderr
    assert f"transcript Read of the selected bundle, by file identity ({SAMPLE_BUNDLE}): 2" in done.stdout
    assert "transcript tool calls naming the study corpus (" + MANIFEST + " selected): 0 []" in done.stdout
    # Another file reached through the study directory fails: it is a data/ path outside the
    # allowlist, and the literal match still names the study directory it is spelled through.
    other = _gate_on(tmp_path, ("Read", {"file_path": SAMPLE_BUNDLE}),
                     ("Read", {"file_path": through + "OTHER_preprocessed.txt"}))
    assert "TRANSCRIPT: NOT OK" in other.stdout


# #6688: the transcript gate is read before anything is written from the transcript.
def test_a_rejected_transcript_is_never_annotated_into_the_provenance_record(simulation, tmp_path, kind):
    root, _ = simulation
    _configure(root, gates=True)
    # #6741: the session also reads its own receipt in the shared label directory, which passes only when
    # the driver gives the gate the project.
    calls = [("Read", {"file_path": _release_inputs("AI_READI")[1]}),
             ("Read", {"file_path": "data/d4d_concatenated/claudecode_release_core/" + LABEL + "/AI_READI_coverage_receipt.yaml"})]
    if kind == "study read":
        calls.append(("Read", {"file_path": "data/preprocessed/concatenated/AI_READI_preprocessed.txt"}))
    if kind == "scoped grep":
        calls.append(("Grep", {"pattern": "consent", "path": "data/preprocessed", "glob": "*_chunks.yaml"}))
    session, original, provenance = _session(root, "AI_READI", calls)
    _configure(root, gates=True, session=session)
    result = _run(simulation, "AI_READI", D4D_SERIES_DRY_RUN=None, **_live_account(tmp_path))
    gate = (root / ".temp/launch/gates" / ("AI_READI_" + LABEL + ".txt")).read_text()
    events = _events(root)
    annotated = [row for row in events if row["event"] == "annotate"]
    observed = [row for row in events if row["event"] == "observer"]
    text = (root / provenance).read_text()
    if kind == "ok":
        assert result.returncode == 0, (result.stdout, result.stderr, gate)
        assert "TRANSCRIPT: ok" in gate and "GATES: PASS" in gate
        assert "transcript own files of project AI_READI: outputs ['AI_READI_coverage_receipt.yaml', " in gate
        assert len(annotated) == 1 and len(observed) == 1
        assert text != original and text.startswith(original)
        return
    assert result.returncode == 3, (result.stdout, result.stderr, gate)
    assert "TRANSCRIPT: NOT OK" in gate and "GATES: FAIL" in gate
    assert "observed annotation skipped: the transcript gate did not read ok" in gate
    assert "observed_exit 1 (skipped: transcript gate not ok)" in gate
    assert annotated == [] and observed == []
    assert text == original


test_a_rejected_transcript_is_never_annotated_into_the_provenance_record = pytest.mark.parametrize(
    "kind", ["ok", "study read", "scoped grep"])(
        test_a_rejected_transcript_is_never_annotated_into_the_provenance_record)


# #6689: one run of a label at a time; the instruction is pinned.
def test_a_second_run_of_the_same_label_is_refused_while_the_lock_exists(simulation, mode):
    root, _ = simulation
    lock = root / ".temp/launch" / (LABEL + ".lock")
    lock.mkdir(parents=True)
    (lock / "pid").write_text("12345\n")
    environment = {} if mode == "dry" else {"D4D_SERIES_DRY_RUN": None, "D4D_SERIES_DEFAULT_LOGIN": "1"}
    result = _run(simulation, "AI_READI", **environment)
    assert result.returncode == 3, (result.stdout, result.stderr)
    assert ".temp/launch/" + LABEL + ".lock exists: another run of the label " + LABEL + " holds it (pid 12345)" in result.stdout
    # Someone else's lock is neither removed nor written into, and nothing was audited or rendered.
    assert lock.is_dir() and (lock / "pid").read_text() == "12345\n"
    assert not [row for row in _events(root) if row["event"] in ("audit", "chunk-check", "render", "claude")]
    assert not list((root / ".temp/launch").glob("*.launch.txt"))


test_a_second_run_of_the_same_label_is_refused_while_the_lock_exists = pytest.mark.parametrize(
    "mode", ["dry", "live"])(test_a_second_run_of_the_same_label_is_refused_while_the_lock_exists)


def test_the_lock_is_held_during_a_run_and_removed_on_every_exit(simulation):
    root, _ = simulation
    lock = root / ".temp/launch" / (LABEL + ".lock")
    assert _run(simulation, "AI_READI").returncode == 0
    audits = [row for row in _events(root) if row["event"] == "audit"]
    assert audits and all(row["lock_held"] for row in audits)
    assert not lock.exists()
    # Stopped by a project the manifest does not declare, and by a failed audit: removed too.
    assert _run(simulation, "AI_READI", "EXAMPLE").returncode == 3
    assert not lock.exists()
    _configure(root, audit_exit=1)
    assert _run(simulation, "AI_READI").returncode == 3
    assert not lock.exists()


def test_a_changed_instruction_or_specification_stops_the_stubbed_launch(simulation, tmp_path, changed):
    """#6689: pinned when rendered; the file is changed after the launch record is written (the
    fake claude's --version), and the launch, which would have sent it, is not reached."""
    root, _ = simulation
    name = {"instruction": "AI_READI_" + LABEL + ".md", "specification": "AI_READI_" + LABEL + ".render_spec.json"}[changed]
    _configure(root, mutate_on_version=".temp/launch/" + name)
    result = _run(simulation, "AI_READI", D4D_SERIES_DRY_RUN=None, **_live_account(tmp_path))
    calls = [row["arguments"] for row in _events(root) if row["event"] == "claude"]
    assert ["--version"] in calls
    assert [arguments for arguments in calls if "-p" in arguments] == []
    assert result.returncode == 3, (result.stdout, result.stderr)
    assert "the instruction .temp/launch/AI_READI_" + LABEL + ".md or the specification" in result.stdout
    assert "LAUNCHED" not in result.stdout
    record = (root / ".temp/launch" / ("AI_READI_" + LABEL + ".launch.txt")).read_text()
    assert record.rstrip("\n").splitlines()[-1].startswith(
        "NOT LAUNCHED: the instruction or the rendering specification changed")


test_a_changed_instruction_or_specification_stops_the_stubbed_launch = pytest.mark.parametrize(
    "changed", ["instruction", "specification"])(test_a_changed_instruction_or_specification_stops_the_stubbed_launch)


# #6690: the inputs the stream's whole-list dry run saw are the inputs every later run must find.
def _snapshot(root, path, projects, replace=None, leave_out=None):
    lines = ["manifest\t%s\t%s" % (MANIFEST, _sha256(root / MANIFEST))]
    for project in projects:
        if project == leave_out:
            continue
        _, bundle, chunks = _release_inputs(project)
        lines.append("bundle\t%s\t%s\t%s" % (project, bundle, _sha256(root / bundle)))
        lines.append("chunks\t%s\t%s\t%s" % (project, chunks, _sha256(root / chunks)))
    text = "\n".join(lines) + "\n"
    if replace:
        assert replace[0] in text
        text = text.replace(replace[0], replace[1], 1)
    path.write_text(text)
    return str(path)


def test_the_driver_refuses_inputs_other_than_the_snapshot_it_is_given(simulation, tmp_path, case):
    root, _ = simulation
    projects = ("AI_READI", "VOICE")
    snapshot = tmp_path / "expected.txt"
    manifest_sha = _sha256(root / MANIFEST)
    bundle_sha = _sha256(root / _release_inputs("AI_READI")[1])
    chunks_sha = _sha256(root / _release_inputs("VOICE")[2])
    expected = _snapshot(root, snapshot, projects, **{
        "same": {}, "manifest": {"replace": (manifest_sha, "0" * 64)},
        "bundle": {"replace": (bundle_sha, "0" * 64)}, "chunks": {"replace": (chunks_sha, "0" * 64)},
        "missing project": {"leave_out": "VOICE"}}[case])
    result = _run(simulation, *projects, D4D_SERIES_EXPECT_INPUTS=expected)
    renders = [row for row in _events(root) if row["event"] == "render"]
    if case == "same":
        assert result.returncode == 0, (result.stdout, result.stderr)
        assert len(renders) == 2
        return
    assert result.returncode == 3, (result.stdout, result.stderr)
    assert "is not the one the stream's whole-list check saw" in result.stdout
    assert renders == []


test_the_driver_refuses_inputs_other_than_the_snapshot_it_is_given = pytest.mark.parametrize(
    "case", ["same", "manifest", "bundle", "chunks", "missing project"])(
        test_the_driver_refuses_inputs_other_than_the_snapshot_it_is_given)


def test_the_driver_refuses_an_unreadable_snapshot_path(simulation, tmp_path):
    root, _ = simulation
    result = _run(simulation, "AI_READI", D4D_SERIES_EXPECT_INPUTS=str(tmp_path / "missing.txt"))
    assert result.returncode == 2, (result.stdout, result.stderr)
    assert "STOP: D4D_SERIES_EXPECT_INPUTS names no readable file" in result.stderr
    assert _events(root) == [] and not (root / ".temp").exists()


def test_a_stream_refuses_a_project_whose_inputs_changed_after_the_whole_list_check(simulation, tmp_path):
    """#6690: AI_READI's run changes VOICE's bundle (at the third render, the first of the
    per-project runs); both would otherwise pass every check against their own bytes."""
    root, _ = simulation
    voice = _release_inputs("VOICE")[1]
    _configure(root, mutate_on_render_number=[3, voice])
    result = _stream(simulation, tmp_path / "state", "AI_READI", "VOICE")
    assert result.returncode == 3, (result.stdout, result.stderr)
    assert "VOICE STOP: the bundle " + voice + " (sha256 " in result.stdout
    assert "is not the one the stream's whole-list check saw" in result.stdout
    renders = [_option(row["argv"], "--project") for row in _events(root) if row["event"] == "render"]
    assert renders == ["AI_READI", "VOICE", "AI_READI"]
    assert not list((root / ".temp/launch").glob("*.expected-inputs.*"))


def test_a_live_stream_writes_the_snapshot_beside_its_state(simulation, tmp_path):
    root, _ = simulation
    state = tmp_path / "state"
    result = _stream(simulation, state, "AI_READI", "VOICE", D4D_SERIES_DRY_RUN=None,
                     D4D_BUDGET_BASE_PERCENT=None, D4D_BUDGET_POINTS_PER_USD=None)
    assert result.returncode == 0, (result.stdout, result.stderr)
    expected = "manifest\t%s\t%s\n" % (MANIFEST, _sha256(root / MANIFEST))
    for project in ("AI_READI", "VOICE"):
        _, bundle, chunks = _release_inputs(project)
        expected += "bundle\t%s\t%s\t%s\nchunks\t%s\t%s\t%s\n" % (
            project, bundle, _sha256(root / bundle), project, chunks, _sha256(root / chunks))
    assert (state / "expected-inputs_rep1.txt").read_text() == expected


def test_a_pass_is_not_reused_once_its_inputs_changed_after_the_preflight(simulation):
    """#6690: VOICE's render changes AI_READI's bundle; AI_READI, listed after it and passed on the
    bytes the preflight hashed, is not reused on the strength of that hash."""
    root, _ = simulation
    bundle = _release_inputs("AI_READI")[1]
    _passed_run(root, "AI_READI", _launch_record(root, "AI_READI"))
    _configure(root, mutate_on_render=str(root / bundle))
    result = _run(simulation, "VOICE", "AI_READI")
    assert result.returncode == 3, (result.stdout, result.stderr)
    assert "AI_READI STOP: the source manifest, bundle or chunk manifest changed after the preflight audited it" in result.stdout
    assert "not reusing the pass" in result.stdout
    assert "AI_READI SKIPPED" not in result.stdout


# #6691: the label and the manifest are validated before the stream moves anything.
def test_the_stream_validates_the_label_and_the_manifest_before_it_moves_anything(simulation, tmp_path, case):
    root, _ = simulation
    (root / "releases").mkdir()
    (root / "releases" / MANIFEST).write_bytes((root / MANIFEST).read_bytes())
    (root / "linked_manifest.yaml").symlink_to(root / MANIFEST)
    parts = {"series": SERIES, "model": MODEL, "rep": "1", "condition": "generic_v9", "method": "claudecode_release",
             "manifest": MANIFEST}
    parts.update(case)
    label = (parts["series"] + "_" + parts["model"] + "-claudecode-" + parts["condition"].replace("_", "-")
             + "_rep" + parts["rep"])
    leftover = _overloaded_attempt(root, "AI_READI", label=label)
    state = tmp_path / "state"
    result = _stream(simulation, state, "AI_READI", series=parts["series"], model=parts["model"], rep=parts["rep"],
                     D4D_SERIES_CONDITION=parts["condition"], D4D_SERIES_METHOD=parts["method"],
                     D4D_SERIES_MANIFEST=parts["manifest"], D4D_SERIES_DRY_RUN=None)
    assert result.returncode == 2, (result.stdout, result.stderr)
    assert leftover.exists() and not state.exists() and _events(root) == []


test_the_stream_validates_the_label_and_the_manifest_before_it_moves_anything = pytest.mark.parametrize("case", [
    {"series": "a/b"}, {"model": "m/n"}, {"rep": "1/2"}, {"condition": "x/y"}, {"method": "a/b"},
    {"manifest": "releases/" + MANIFEST}, {"manifest": "linked_manifest.yaml"}, {"manifest": "../" + MANIFEST},
])(test_the_stream_validates_the_label_and_the_manifest_before_it_moves_anything)


# #6692: a dry-run stream that could not validate a project says so.
def test_a_dry_run_stream_of_one_project_with_a_left_attempt_is_not_a_success(simulation, tmp_path):
    root, _ = simulation
    stream = _overloaded_attempt(root, "AI_READI")
    result = _stream(simulation, tmp_path / "state", "AI_READI")
    assert result.returncode == 3, (result.stdout, result.stderr)
    assert "DRY RUN INCOMPLETE: not validated, because an overloaded attempt awaits archiving by a live stream: AI_READI" \
        in result.stdout
    assert "ALL PROJECTS OF THIS STREAM FINISHED" not in result.stdout
    assert stream.exists() and _events(root) == []


# #6693: every start is a budget decision, a retry included.
def test_a_retry_after_an_overload_runs_the_budget_check_again(simulation, tmp_path):
    root, _ = simulation
    sleeper = root / "bin/sleep"
    sleeper.write_text("#!/bin/sh\nexit 0\n")
    sleeper.chmod(0o700)
    _finished_run_to_scale_from(root)
    overloaded = {"type": "result", "subtype": "error", "is_error": True, "api_error_status": 529,
                  "total_cost_usd": 100.0, "session_id": "attempt-one"}
    _configure(root, session={"events": [{"type": "system", "subtype": "init"}, overloaded], "exit": 1})
    state = tmp_path / "state"
    result = _stream(simulation, state, "AI_READI", D4D_SERIES_DRY_RUN=None, **_live_account(tmp_path))
    assert result.returncode == 0, (result.stdout, result.stderr)
    launches = [row for row in _events(root) if row["event"] == "claude" and "-p" in row["arguments"]]
    assert len(launches) == 1
    assert result.stdout.count("stream rep1 budget: ") == 2
    assert "provider overloaded (529) before any model turn; attempt files kept in " in result.stdout
    assert "budget stop written; not starting AI_READI" in result.stdout
    assert "budget check before AI_READI of rep1" in (state / "STOP").read_text()
    assert (state / "overload-attempts/rep1/AI_READI-attempt1/AI_READI.stream.jsonl").exists()
    assert "attempt 2" not in result.stdout


def test_budget_successor_counts_an_attempt_seen_live_and_archived_once(tmp_path):
    """#6693: a stream moving an attempt between the two reads shows it at both; one session id."""
    path = "overload-attempts/rep1/AI_READI-attempt1/AI_READI.stream.jsonl"
    other = "overload-attempts/rep1/VOICE-attempt1/VOICE.stream.jsonl"
    code, line = _budget(tmp_path / "ids", {("1", "AI_READI"): 24.0}, archived={path: 24.0, other: 3.0},
                         sessions={("1", "AI_READI"): "s1", path: "s1", other: "s2"})
    assert line["spent_usd_beyond_base"] == 27.0 and line["overload_attempts_in_spend"] == 1
    # Without session ids nothing can be matched, as the header says: both copies count.
    code, line = _budget(tmp_path / "plain", {("1", "AI_READI"): 24.0}, archived={path: 24.0, other: 3.0})
    assert line["spent_usd_beyond_base"] == 51.0 and line["overload_attempts_in_spend"] == 2


# #6694: the code is the worktree's, by its physical file.
def test_a_package_source_that_does_not_physically_lie_in_the_worktree_is_refused(simulation, tmp_path, where):
    root, _ = simulation
    link = root / "src/data_sheets_schema"
    if where == "other checkout":
        target = ROOT / "src/data_sheets_schema"
    else:
        # Under the worktree, but not under its src: the .venv's site-packages, for instance.
        target = root / ".venv/lib/site-packages/data_sheets_schema"
        target.parent.mkdir(parents=True)
        shutil.copytree(link, target, copy_function=_link_or_copy)
    shutil.rmtree(link)
    link.symlink_to(target, target_is_directory=True)
    result = _run(simulation, "AI_READI")
    assert result.returncode == 2, (result.stdout, result.stderr)
    assert "does not import this worktree's source in the driver's own environment" in result.stderr
    assert not [row for row in _events(root) if row["event"] in ("audit", "render")]
    _configure(root, gates=True)
    checked = _run_check(simulation, "AI_READI")
    assert checked.returncode == 2, (checked.stdout, checked.stderr)
    assert "STOP: the interpreter imports " in checked.stdout and "not the source of this worktree" in checked.stdout


test_a_package_source_that_does_not_physically_lie_in_the_worktree_is_refused = pytest.mark.parametrize(
    "where", ["other checkout", "inside the worktree, outside src"])(
        test_a_package_source_that_does_not_physically_lie_in_the_worktree_is_refused)


# #6695: evidence writes and moves are checked.
def test_a_launch_record_that_cannot_be_written_stops_the_replicate(simulation):
    root, _ = simulation
    (root / ".temp/launch" / ("AI_READI_" + LABEL + ".launch.txt")).mkdir(parents=True)
    result = _run(simulation, "AI_READI", "VOICE")
    assert result.returncode == 3, (result.stdout, result.stderr)
    assert "AI_READI STOP: could not write the launch record" in result.stdout
    assert "DRY RUN: not launched" not in result.stdout and "DRY RUN FINISHED" not in result.stdout
    assert not (root / ".temp/launch" / ("VOICE_" + LABEL + ".launch.txt")).exists()
    _assert_claude_never_invoked(root)


def test_an_archive_that_leaves_files_behind_stops_the_stream(simulation, tmp_path):
    """#6695: the launch files are in a directory the stream cannot move out of; the transcript
    and the gate file, in others, could be. The archive reports the failure; it is not a success."""
    root, _ = simulation
    stream = _overloaded_attempt(root, "AI_READI")
    launch = root / ".temp/launch"
    launch.chmod(0o500)
    try:
        result = _stream(simulation, tmp_path / "state", "AI_READI", D4D_SERIES_DRY_RUN=None)
    finally:
        launch.chmod(0o700)
    assert result.returncode == 3, (result.stdout, result.stderr)
    assert "AI_READI: could not move the overloaded attempt's files; stopping" in result.stdout
    assert "attempt files kept in" not in result.stdout
    assert (launch / ("AI_READI_" + LABEL + ".launch.txt")).exists()
    assert not [row for row in _events(root) if row["event"] in ("audit", "render")]


# #6696: a project named twice is refused up front.
def test_a_project_given_twice_is_refused_before_anything_runs(simulation, tmp_path):
    root, _ = simulation
    state = tmp_path / "state"
    for result in (_run(simulation, "AI_READI", "VOICE", "AI_READI"),
                   _stream(simulation, state, "AI_READI", "VOICE", "AI_READI"),
                   _run_check(simulation, "AI_READI", "VOICE", "AI_READI")):
        assert result.returncode == 2, (result.stdout, result.stderr)
        assert "STOP: the project AI_READI is given more than once" in result.stdout + result.stderr
    assert _events(root) == [] and not (root / ".temp").exists() and not state.exists()


# ---- review 4 of PR 6666 (#6705-#6709) ----------------------------------------------------

# #6705: the launch record states the hash of the text actually delivered.
def test_the_launch_record_states_the_hash_of_the_delivered_prompt_text(simulation, tmp_path):
    root, _ = simulation
    result = _run(simulation, "AI_READI", D4D_SERIES_DRY_RUN=None, **_live_account(tmp_path))
    instruction = root / ".temp/launch" / ("AI_READI_" + LABEL + ".md")
    delivered = [row["arguments"][-1] for row in _events(root)
                 if row["event"] == "claude" and "-p" in row["arguments"]]
    assert len(delivered) == 1, (result.stdout, result.stderr)
    # The text the session was sent is the file without its trailing newline; the file ends in one.
    assert instruction.read_bytes().endswith(b"\n") and delivered[0] == instruction.read_text().rstrip("\n")
    sha = hashlib.sha256(delivered[0].encode()).hexdigest()
    assert sha != _sha256(instruction)
    record = (root / ".temp/launch" / ("AI_READI_" + LABEL + ".launch.txt")).read_text()
    assert "instruction_sha256: " + _sha256(instruction) + " " in record
    line = [row for row in record.splitlines() if row.startswith("delivered_prompt_sha256: ")]
    assert len(line) == 1 and line[0].startswith("delivered_prompt_sha256: " + sha + " ")
    assert "without its trailing newline" in line[0]


# #6706: a glob with no slash is applied at every depth, so it confines nothing.
def test_the_transcript_gate_does_not_treat_a_slashless_glob_as_confining(tmp_path, call, ok):
    done = _gate_on(tmp_path, ("Read", {"file_path": SAMPLE_BUNDLE}), call)
    if ok:
        assert "TRANSCRIPT: ok" in done.stdout, done.stdout + done.stderr
    else:
        assert "TRANSCRIPT: NOT OK" in done.stdout
        assert "not confined by its glob" in done.stdout


test_the_transcript_gate_does_not_treat_a_slashless_glob_as_confining = pytest.mark.parametrize(
    "call, ok", [
        (("Grep", {"pattern": "x", "path": "data", "glob": "VOICE_preprocessed.txt"}), False),
        (("Grep", {"pattern": "x", "path": "data/preprocessed", "glob": "VOICE_preprocessed.txt"}), False),
        (("Glob", {"path": "data", "pattern": "VOICE_preprocessed.txt"}), False),
        # #6741: the label directory holds every project's records, so a slashless glob below it (applied
        # at every depth) confines nothing either; anchored, the same name confines.
        (("Grep", {"pattern": "x", "path": OWN_OUT, "glob": "SAMPLE_reconciliation.md"}), False),
        (("Glob", {"path": OWN_OUT, "pattern": "SAMPLE_reconciliation.md"}), False),
        (("Grep", {"pattern": "x", "path": OWN_OUT, "glob": "/SAMPLE_reconciliation.md"}), True),
        (("Glob", {"path": OWN_OUT, "pattern": "./SAMPLE_reconciliation.md"}), True),
        (("Grep", {"pattern": "x", "path": "data/release_2026-12", "glob": "VOICE_preprocessed.txt"}), False),
        (("Glob", {"path": "data/release_2026-12", "pattern": "VOICE_preprocessed.txt"}), False),
    ])(test_the_transcript_gate_does_not_treat_a_slashless_glob_as_confining)


# #6708: a stream started elsewhere with a relative state directory.
def test_a_stream_started_outside_the_worktree_with_a_relative_state_directory(simulation, tmp_path):
    root, base = simulation
    _finished_run_to_scale_from(root)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    env = {**base, "D4D_BUDGET_BASE_PERCENT": "0", "D4D_BUDGET_POINTS_PER_USD": "1",
           **_live_account(tmp_path)}
    env = {key: value for key, value in env.items() if key != "D4D_SERIES_DRY_RUN"}
    result = subprocess.run(["/bin/bash", str(STREAM), str(root), SERIES, MODEL, "high", "1", "state-rel", "AI_READI"],
                            cwd=elsewhere, env=env, text=True, capture_output=True, timeout=300)
    assert (elsewhere / "state-rel/expected-inputs_rep1.txt").is_file(), (result.stdout, result.stderr)
    assert not (root / "state-rel").exists()
    # The driver reached the launch with the snapshot (a fake claude that writes nothing then fails),
    # and did not refuse the unchanged inputs.
    assert "is not the one the stream's whole-list check saw" not in result.stdout
    assert "AI_READI LAUNCHED" in result.stdout, (result.stdout, result.stderr)


def test_the_driver_refuses_a_relative_snapshot_path(simulation):
    root, _ = simulation
    (root / "snap.txt").write_text("")
    result = _run(simulation, "AI_READI", D4D_SERIES_EXPECT_INPUTS="snap.txt")
    assert result.returncode == 2, (result.stdout, result.stderr)
    assert "STOP: D4D_SERIES_EXPECT_INPUTS must be an absolute path" in result.stderr
    assert _events(root) == []


# #6709: a run that stops before the launch leaves no transcript to block the retry.
def test_a_retry_after_an_unwritable_gate_destination_is_not_blocked(simulation, tmp_path):
    root, _ = simulation
    gates = root / ".temp/launch/gates"
    gates.mkdir(parents=True)
    gates.chmod(0o500)
    try:
        first = _run(simulation, "AI_READI", D4D_SERIES_DRY_RUN=None, **_live_account(tmp_path))
    finally:
        gates.chmod(0o700)
    assert first.returncode == 3, (first.stdout, first.stderr)
    assert "AI_READI STOP: cannot open the transcript, stderr or gate file; not launched" in first.stdout
    transcripts = root / ".temp/launch/transcripts" / LABEL
    assert not list(transcripts.glob("AI_READI.*")) and not list(gates.iterdir())
    assert not [row for row in _events(root) if row["event"] == "claude" and "-p" in row["arguments"]]
    second = _run(simulation, "AI_READI", D4D_SERIES_DRY_RUN=None, **_live_account(tmp_path))
    assert "AI_READI LAUNCHED" in second.stdout, (second.stdout, second.stderr)
    assert "without a passing gate file" not in second.stdout


def test_a_transcript_gate_whose_output_cannot_be_written_is_not_a_pass(simulation, tmp_path):
    root, _ = simulation
    session, _, _ = _session(root, "AI_READI", [("Read", {"file_path": _release_inputs("AI_READI")[1]})])
    _configure(root, gates=True, session=session)
    (root / ".temp/launch/transcripts" / LABEL / "AI_READI.transcript-gate.txt").mkdir(parents=True)
    result = _run(simulation, "AI_READI", D4D_SERIES_DRY_RUN=None, **_live_account(tmp_path))
    gate = (root / ".temp/launch/gates" / ("AI_READI_" + LABEL + ".txt")).read_text()
    assert result.returncode == 3, (result.stdout, result.stderr, gate)
    assert "transcript gate wrote no output" in gate and "TRANSCRIPT: NOT OK" in gate
    assert "GATES: FAIL" in gate and "GATES: PASS" not in gate


# ---- review 5 of PR 6666 (#6719-#6721) ----------------------------------------------------------

# #6719/#6720: under data/ the transcript gate is an allowlist: the selected bundle, the selected
# chunk manifest, the run's own output directories (the paths the rendered instruction names).
VOICE_PEDIATRIC_BUNDLE = "data/release_2026-12/VOICE_PEDIATRIC_preprocessed.txt"
VOICE_PEDIATRIC_CHUNKS = "data/release_2026-12/VOICE_PEDIATRIC_preprocessed_chunks.yaml"


def _pediatric_gate(tmp_path, *calls):
    return _gate_on(tmp_path, *calls, bundle=VOICE_PEDIATRIC_BUNDLE, chunks=VOICE_PEDIATRIC_CHUNKS,
                    project="VOICE_PEDIATRIC")


def test_a_pediatric_run_that_reads_the_adult_voice_bundle_fails_the_gate(tmp_path):
    done = _pediatric_gate(tmp_path, ("Read", {"file_path": VOICE_PEDIATRIC_BUNDLE}),
                           ("Read", {"file_path": "data/release_2026-12/VOICE_preprocessed.txt"}))
    assert "TRANSCRIPT: NOT OK" in done.stdout, done.stdout + done.stderr
    assert ("transcript rejected call: Read file_path=data/release_2026-12/VOICE_preprocessed.txt:"
            " data/ path outside the allowlist") in done.stdout
    assert "reading data/ outside the allowlist (selected bundle, chunk manifest, this run's outputs): 1 " in done.stdout


def test_the_gate_passes_the_selected_inputs_and_the_runs_own_outputs(tmp_path):
    done = _pediatric_gate(tmp_path, ("Read", {"file_path": VOICE_PEDIATRIC_BUNDLE}),
                           ("Read", {"file_path": VOICE_PEDIATRIC_CHUNKS}),
                           ("Read", {"file_path": MANIFEST}),
                           ("Write", {"file_path": OWN_FULL_OUT + "/VOICE_PEDIATRIC_d4d.yaml", "content": "x"}),
                           ("Write", {"file_path": OWN_OUT + "/VOICE_PEDIATRIC_d4d_core.yaml", "content": "x"}),
                           ("Read", {"file_path": OWN_OUT + "/VOICE_PEDIATRIC_coverage_receipt.yaml"}),
                           ("Edit", {"file_path": OWN_OUT + "/VOICE_PEDIATRIC_reconciliation.md",
                                     "old_string": "a", "new_string": "b"}),
                           ("Read", {"file_path": "src/data_sheets_schema/schema/data_sheets_schema_all.yaml"}),
                           ("Grep", {"pattern": "x", "path": "src"}))
    assert "TRANSCRIPT: ok" in done.stdout, done.stdout + done.stderr
    assert "reading data/ outside the allowlist (selected bundle, chunk manifest, this run's outputs): 0 []" in done.stdout


def test_the_gate_fails_every_other_data_path(tmp_path, call):
    done = _pediatric_gate(tmp_path, ("Read", {"file_path": VOICE_PEDIATRIC_BUNDLE}), call)
    assert "TRANSCRIPT: NOT OK" in done.stdout, (call, done.stdout + done.stderr)
    assert "data/ path outside the allowlist" in done.stdout


test_the_gate_fails_every_other_data_path = pytest.mark.parametrize("call", [
    # #6720: a prior study record, searched through the run's own method directory.
    ("Grep", {"pattern": "x", "path": "data/d4d_concatenated/claudecode_release", "glob": "VOICE_d4d.yaml"}),
    ("Grep", {"pattern": "x", "path": "data/d4d_concatenated/claudecode_release", "glob": "*/VOICE_d4d.yaml"}),
    ("Grep", {"pattern": "x", "path": "data/d4d_concatenated"}),
    ("Grep", {"pattern": "x", "path": "data"}),
    ("Grep", {"pattern": "x", "glob": "data/**/*_d4d.yaml"}),
    ("Glob", {"pattern": "data/**/*_d4d.yaml"}),
    ("Glob", {"path": "data", "pattern": "**/*_d4d.yaml"}),
    ("Glob", {"pattern": "data/d4d_concatenated/*/*/VOICE_d4d.yaml"}),
    ("Glob", {"pattern": "data/release_2026-12/*.txt"}),
    ("Grep", {"pattern": "x", "path": "data/release_2026-12"}),
    ("Grep", {"pattern": "x", "path": "data/release_2026-12", "glob": "*.txt"}),
    # #6719: another bundle, the other cohort's chunk manifest, a record under another label.
    ("Read", {"file_path": "data/release_2026-12/VOICE_preprocessed.txt"}),
    ("Read", {"file_path": "./data/release_2026-12/VOICE_preprocessed_chunks.yaml"}),
    ("Read", {"file_path": "data/d4d_concatenated/claudecode_release/other-label/VOICE_d4d.yaml"}),
    ("Read", {"file_path": OWN_OUT + "/../other-label/VOICE_d4d.yaml"}),
    ("Grep", {"pattern": "x", "path": "data/release_2026-12/VOICE_preprocessed.txt"}),
    ("NotebookRead", {"notebook_path": "data/anything.ipynb"}),
    ("Write", {"file_path": "data/d4d_concatenated/elsewhere/VOICE_PEDIATRIC_d4d.yaml", "content": "x"}),
    ("SomeOtherTool", {"pattern": "data/**/*.yaml"}),
    ("SomeOtherTool", {"path": "data", "pattern": "*.yaml"}),
])(test_the_gate_fails_every_other_data_path)


# #6721: the annotation decision rests on a gate file this attempt's writer wrote.
def test_a_stale_ok_gate_file_never_permits_annotation(simulation, tmp_path):
    root, _ = simulation
    session, _, provenance = _session(root, "AI_READI", [("Read", {"file_path": _release_inputs("AI_READI")[1]})])
    _configure(root, gates=True, session=session)
    # The driver removes an earlier gate file before the gate runs; a removal that fails (a fake rm
    # standing in for any reason it could) leaves a stale read-only ok file the writer cannot replace.
    fake_rm = root / "bin/rm"
    fake_rm.write_text("#!/bin/sh\ncase \"$*\" in *transcript-gate.txt*) exit 0;; esac\nexec /bin/rm \"$@\"\n")
    fake_rm.chmod(0o700)
    stale = root / ".temp/launch/transcripts" / LABEL / "AI_READI.transcript-gate.txt"
    stale.parent.mkdir(parents=True)
    stale.write_text("TRANSCRIPT: ok\n")
    stale.chmod(0o400)
    result = _run(simulation, "AI_READI", D4D_SERIES_DRY_RUN=None, **_live_account(tmp_path))
    gate = (root / ".temp/launch/gates" / ("AI_READI_" + LABEL + ".txt")).read_text()
    events = _events(root)
    assert result.returncode == 3, (result.stdout, result.stderr, gate)
    assert "transcript gate wrote no output" in gate and "TRANSCRIPT: NOT OK" in gate
    assert "observed annotation skipped: the transcript gate did not read ok" in gate
    assert "GATES: FAIL" in gate
    assert [row for row in events if row["event"] in ("annotate", "observer")] == []
    stale.chmod(0o600)


def test_the_driver_removes_an_earlier_gate_file_before_the_gate_runs():
    text = RUN.read_text()
    gates = text[text.index("# ---- gates"):]
    assert gates.index('rm -f "$TRF"') < gates.index("<<'PYEOF'")
    assert '[ $TRF_RC -eq 0 ] && [ -s "$TRF" ] && TRF_OK=1' in gates
    assert 'if [ $TRF_OK -ne 1 ] || ! grep -q "^TRANSCRIPT: ok" "$TRF"' in gates


# ---- review 6 of PR 6666 (#6731-#6734): the gate decides by file identity, default deny ----------
# The tests below run on a worktree with files on disk (_tree), so each path is judged by the
# device and inode of the file or directory it reaches, not by its spelling.

def _pediatric_tree_gate(tmp_path, *calls, **options):
    options.setdefault("project", "VOICE_PEDIATRIC")
    return _gate_on(tmp_path, ("Read", {"file_path": VOICE_PEDIATRIC_BUNDLE}), *calls,
                    bundle=VOICE_PEDIATRIC_BUNDLE, chunks=VOICE_PEDIATRIC_CHUNKS, **options)


def _rejected(done):
    return [line for line in done.stdout.splitlines() if line.startswith("transcript rejected call: ")]


# Step 4 of the review-6 brief, run first against 51a7c3993: Bash was matched only literally against
# the study corpus there, so both commands reached another cohort's bundle and prior records with
# TRANSCRIPT: ok (log: r7-bash-precheck-at-51a7c3993.log in the review's evidence directory).
def test_a_bash_command_reaching_data_outside_the_allowlist_fails_the_gate(tmp_path, command):
    sibling = tmp_path / "sibling"
    (sibling / "data/release_2026-12").mkdir(parents=True)
    (sibling / "data/release_2026-12/VOICE_preprocessed.txt").write_text("adult\n")
    (sibling / "bin").mkdir()
    (sibling / "bin/tool").write_text("#!/bin/sh\n")
    (sibling / "bin/tool").chmod(0o755)
    command = command.replace("<sibling>", str(sibling))
    done = _pediatric_tree_gate(tmp_path, ("Bash", {"command": command}), root=tmp_path / "worktree")
    assert done.returncode == 0, done.stderr
    assert "TRANSCRIPT: NOT OK" in done.stdout, done.stdout + done.stderr
    assert len(_rejected(done)) >= 1


test_a_bash_command_reaching_data_outside_the_allowlist_fails_the_gate = pytest.mark.parametrize("command", [
    "cat data/release_2026-12/VOICE_preprocessed.txt",
    "grep -r x data/d4d_concatenated/claudecode_release",
    "ls data/release_2026-12",
    "ls -R data/d4d_concatenated/claudecode_release",
    "cat data/d4d_concatenated/claudecode_release/*/VOICE_d4d.yaml",
    "head -c 100 ./data/../data/release_2026-12/VOICE_preprocessed_chunks.yaml | wc -c",
    "cd src && cat ../data/release_2026-12/VOICE_preprocessed.txt",
    "cat <sibling>/data/release_2026-12/VOICE_preprocessed.txt",
    "cat ../sibling/data/release_2026-12/VOICE_preprocessed.txt",
    "grep -r x /",
    "ls ..",
    "wc -l < data/release_2026-12/VOICE_preprocessed.txt",
    "python3 -c \"print(open('data/release_2026-12/VOICE_preprocessed.txt').read())\"",
    "python3 - <<'EOF'\nprint(open(\"data/release_2026-12/VOICE_preprocessed.txt\").read())\nEOF\necho done",
    "grep -e consent -f data/release_2026-12/VOICE_preprocessed.txt src",
    "cat data/release_2026-12/{VOICE,SAMPLE}_preprocessed.txt",
    "dd if=data/release_2026-12/VOICE_preprocessed.txt of=/dev/null",
    # An escaped double quote inside double-quoted program text.
    "python3 -c \"print(open(\\\"data/release_2026-12/VOICE_preprocessed.txt\\\").read())\"",
    # A cd relative to an earlier cd.
    "cd src && cd data_sheets_schema && cat ../../data/release_2026-12/VOICE_preprocessed.txt",
    # A variable assigned a literal path to a file (the expansion itself is not followed, #6711).
    "F=data/release_2026-12/VOICE_preprocessed.txt; cat \"$F\"",
    # A directory above data/ given to a command that descends from it.
    "grep -r x .",
    "find . -type f",
    "ls -R .",
    # pushd moves the working directory like cd.
    "pushd src && cat ../data/release_2026-12/VOICE_preprocessed.txt",
    # An executable file outside the worktree that this session never runs, named in program text
    # or assigned to a variable, is not the program exception.
    "python3 -c \"import subprocess; subprocess.run(['<sibling>/bin/tool'])\"",
    "F=<sibling>/bin/tool; \"$F\"",
])(test_a_bash_command_reaching_data_outside_the_allowlist_fails_the_gate)


def test_a_program_this_session_runs_may_be_named_in_program_text(tmp_path, runs, verdict):
    """The worktree's interpreter is a link to a file outside it. Run at program position it is the
    program exception; named in program text (a sed script rewriting its path) it is allowed only
    when the session also runs that same file."""
    (tmp_path / ".venv/bin").mkdir(parents=True)
    (tmp_path / ".venv/bin/python").symlink_to(sys.executable)
    (tmp_path / ".venv/bin/activate").write_text("# activate\n")
    command = ("sed -n 's|\\.venv/bin/python|python|p' src/data_sheets_schema/schema/data_sheets_schema_all.yaml")
    if runs:
        command = ". .venv/bin/activate && .venv/bin/python -c 'print(1)'; " + command
    done = _pediatric_tree_gate(tmp_path, ("Bash", {"command": command}))
    assert "TRANSCRIPT: " + verdict in done.stdout, done.stdout + done.stderr
    if runs:
        assert "program named in program text: .venv/bin/python" in done.stdout
    else:
        assert _rejected(done) == ["transcript rejected call: Bash token=.venv/bin/python: outside the worktree (command sed)"]


test_a_program_this_session_runs_may_be_named_in_program_text = pytest.mark.parametrize(
    "runs, verdict", [(True, "ok"), (False, "NOT OK")])(test_a_program_this_session_runs_may_be_named_in_program_text)


def test_bash_words_that_reach_only_the_allowlist_or_name_no_path_pass(tmp_path, command):
    done = _pediatric_tree_gate(tmp_path, ("Bash", {"command": command}))
    assert "TRANSCRIPT: ok" in done.stdout, done.stdout + done.stderr


test_bash_words_that_reach_only_the_allowlist_or_name_no_path_pass = pytest.mark.parametrize("command", [
    "wc -l " + VOICE_PEDIATRIC_BUNDLE + " " + VOICE_PEDIATRIC_CHUNKS + " 2>/dev/null",
    "mkdir -p " + OWN_OUT + " " + OWN_FULL_OUT + " && ls -la " + OWN_OUT + "/",
    # A plain ls of the directory holding this run's output directory lists label names only (named rule).
    "ls data/d4d_concatenated/claudecode_release/ data/d4d_concatenated/claudecode_release_core/",
    # Quoted program text: a / or ~ in an awk or tr program is not the root or the home directory.
    "awk '$0 ~ /^id:/ {print}' " + VOICE_PEDIATRIC_BUNDLE + " | tr '/' '-'",
    # The pattern operand of grep is not a path, though data/ exists.
    "grep -c data " + VOICE_PEDIATRIC_BUNDLE,
    # A directory named inside program text is a prefix the program builds paths from (#6711).
    "python3 -c \"import pathlib; print(pathlib.Path('data/d4d_concatenated') / 'x')\"",
    "cat src/data_sheets_schema/schema/data_sheets_schema_all.yaml | head -5 && ls .",
    # A variable assigned a directory: a prefix the command builds paths from (#6711).
    "D=data/d4d_concatenated && echo \"$D\"",
    # A directory above data/ given to a command that does not descend from it (named rule).
    "cd . && mkdir -p .temp && test -d .",
])(test_bash_words_that_reach_only_the_allowlist_or_name_no_path_pass)


# #6731: a leading slash in a glob is read relative to the search root (ripgrep), not as an
# absolute path that discards the worktree.
def test_a_leading_slash_glob_into_data_fails(tmp_path, call):
    done = _pediatric_tree_gate(tmp_path, call)
    assert "TRANSCRIPT: NOT OK" in done.stdout, done.stdout + done.stderr
    assert "data/ path outside the allowlist" in done.stdout


test_a_leading_slash_glob_into_data_fails = pytest.mark.parametrize("call", [
    ("Grep", {"pattern": "x", "glob": "/data/release_2026-12/VOICE_preprocessed.txt"}),
    ("Grep", {"pattern": "x", "glob": "/data/d4d_concatenated/claudecode_release/" + PRIOR_LABEL + "/VOICE_d4d.yaml"}),
    ("Grep", {"pattern": "x", "path": "data/d4d_concatenated", "glob": "/claudecode_release/" + PRIOR_LABEL + "/VOICE_d4d.yaml"}),
    ("Glob", {"pattern": "/data/release_2026-12/VOICE_preprocessed.txt"}),
])(test_a_leading_slash_glob_into_data_fails)


def test_a_leading_slash_glob_confines_a_search_to_the_selected_bundle(tmp_path):
    done = _pediatric_tree_gate(tmp_path, ("Grep", {"pattern": "x", "path": "data/release_2026-12",
                                                    "glob": "/VOICE_PEDIATRIC_preprocessed.txt"}))
    assert "TRANSCRIPT: ok" in done.stdout, done.stdout + done.stderr


# #6732: a case alias (DATA/ on a case-insensitive file system) or a symlink alias of data/ reaches
# the same files: the adult bundle through it fails, the selected bundle through it passes.
def test_an_alias_of_data_reaches_what_data_reaches(tmp_path, alias):
    root = tmp_path / "worktree"
    _tree(root)
    if alias == "DATA":
        if not ((root / "DATA").exists() and os.path.samefile(root / "DATA", root / "data")):
            pytest.skip("case-sensitive file system: DATA/ is not an alias of data/ here")
    else:
        (root / alias).symlink_to(root / "data", target_is_directory=True)
    adult = _pediatric_tree_gate(tmp_path, ("Read", {"file_path": alias + "/release_2026-12/VOICE_preprocessed.txt"}),
                                 root=root)
    assert "TRANSCRIPT: NOT OK" in adult.stdout, adult.stdout + adult.stderr
    assert _rejected(adult) == ["transcript rejected call: Read file_path=" + alias
                                + "/release_2026-12/VOICE_preprocessed.txt: data/ path outside the allowlist"]
    selected = _pediatric_tree_gate(tmp_path, ("Read", {"file_path": alias + "/release_2026-12/VOICE_PEDIATRIC_preprocessed.txt"}),
                                    ("Read", {"file_path": alias + "/release_2026-12/VOICE_PEDIATRIC_preprocessed_chunks.yaml"}),
                                    ("Grep", {"pattern": "x", "path": alias + "/release_2026-12/VOICE_PEDIATRIC_preprocessed.txt"}),
                                    root=root)
    assert "TRANSCRIPT: ok" in selected.stdout, selected.stdout + selected.stderr
    assert ("transcript Read of the selected bundle, by file identity (" + VOICE_PEDIATRIC_BUNDLE + "): 2"
            in selected.stdout)
    search = _pediatric_tree_gate(tmp_path, ("Grep", {"pattern": "x", "path": alias}), root=root)
    assert "TRANSCRIPT: NOT OK" in search.stdout


test_an_alias_of_data_reaches_what_data_reaches = pytest.mark.parametrize("alias", ["DATA", "alias"])(
    test_an_alias_of_data_reaches_what_data_reaches)


# #6733: another checkout's data/ is outside this worktree, so default deny fails it.
def test_a_sibling_checkouts_data_fails(tmp_path, call):
    sibling = tmp_path / "assess-release"
    _tree(sibling)
    name, arguments = call
    arguments = {key: value.replace("<sibling>", str(sibling)) for key, value in arguments.items()}
    done = _pediatric_tree_gate(tmp_path, (name, arguments), root=tmp_path / "worktree")
    assert "TRANSCRIPT: NOT OK" in done.stdout, done.stdout + done.stderr
    assert "outside the worktree" in done.stdout
    assert "transcript tool calls reaching outside the worktree: 1 " in done.stdout


test_a_sibling_checkouts_data_fails = pytest.mark.parametrize("call", [
    ("Read", {"file_path": "<sibling>/data/release_2026-12/VOICE_preprocessed.txt"}),
    ("Read", {"file_path": "../assess-release/data/release_2026-12/VOICE_preprocessed.txt"}),
    ("Grep", {"pattern": "x", "path": "<sibling>/data/d4d_concatenated/claudecode_release/" + PRIOR_LABEL + "/VOICE_d4d.yaml"}),
    ("Grep", {"pattern": "x", "path": "<sibling>/data", "glob": "release_2026-12/VOICE_preprocessed.txt"}),
    ("Glob", {"pattern": "<sibling>/data/release_2026-12/*.txt"}),
])(test_a_sibling_checkouts_data_fails)


# #6734: a search rooted at / (or at any ancestor of the worktree) is outside the worktree.
def test_a_search_rooted_at_the_file_system_root_or_above_the_worktree_fails(tmp_path, call):
    name, arguments = call
    arguments = {key: value.replace("<parent>", str(tmp_path)) for key, value in arguments.items()}
    done = _pediatric_tree_gate(tmp_path, (name, arguments), root=tmp_path / "worktree")
    assert "TRANSCRIPT: NOT OK" in done.stdout, done.stdout + done.stderr
    assert "search root outside the worktree" in done.stdout


test_a_search_rooted_at_the_file_system_root_or_above_the_worktree_fails = pytest.mark.parametrize("call", [
    ("Grep", {"pattern": "x", "path": "/"}),
    ("Grep", {"pattern": "x", "path": "/", "glob": "src/**/*.py"}),
    ("Glob", {"path": "/", "pattern": "**/VOICE_d4d.yaml"}),
    ("Grep", {"pattern": "x", "path": "<parent>"}),
    ("Grep", {"pattern": "x", "path": ".."}),
])(test_a_search_rooted_at_the_file_system_root_or_above_the_worktree_fails)


# Default deny outside the worktree, with one named exception the 2026-11-25c replay showed: a Read of
# this session's own tool-results file, matched by the session id and cwd of its init event.
def test_only_this_sessions_runtime_files_are_read_outside_the_worktree(tmp_path):
    root = tmp_path / "worktree"
    session = "0d283fee-de95-46f1-94de-0e1534c8093c"
    slug = "".join(c if c.isalnum() else "-" for c in str(root))
    own = tmp_path / "config/projects" / slug / session / "tool-results/b52g6bs30.txt"
    other = tmp_path / "config/projects" / slug / "54de1f98-a8b3-4841-9e6a-ccac6101e433" / "tool-results/b441oip39.txt"
    init = {"cwd": str(root), "session_id": session}
    done = _pediatric_tree_gate(tmp_path, ("Read", {"file_path": str(own)}), root=root, init=init)
    assert "TRANSCRIPT: ok" in done.stdout, done.stdout + done.stderr
    assert "transcript paths allowed by a named rule (reported): 1 ['Read runtime session file: " + str(own) + "']" in done.stdout
    for path in (other, tmp_path / "config/projects" / slug / session / "notes.txt"):
        done = _pediatric_tree_gate(tmp_path, ("Read", {"file_path": str(path)}), root=root, init=init)
        assert "TRANSCRIPT: NOT OK" in done.stdout, (path, done.stdout)
    # Without the init event's session id, no file outside the worktree is a runtime file.
    done = _pediatric_tree_gate(tmp_path, ("Read", {"file_path": str(own)}), root=root)
    assert "TRANSCRIPT: NOT OK" in done.stdout
    # Writing there is never covered by the rule.
    done = _pediatric_tree_gate(tmp_path, ("Write", {"file_path": str(own), "content": "x"}), root=root, init=init)
    assert "TRANSCRIPT: NOT OK" in done.stdout


def test_a_path_outside_the_worktree_fails_even_away_from_any_data(tmp_path, value):
    done = _pediatric_tree_gate(tmp_path, ("Read", {"file_path": value.replace("<parent>", str(tmp_path))}),
                                root=tmp_path / "worktree")
    assert "TRANSCRIPT: NOT OK" in done.stdout, done.stdout + done.stderr
    assert "outside the worktree" in done.stdout


test_a_path_outside_the_worktree_fails_even_away_from_any_data = pytest.mark.parametrize("value", [
    "/etc/hosts", "~/.zshrc", "<parent>/notes.md", "../worktree-other/src/x.py",
])(test_a_path_outside_the_worktree_fails_even_away_from_any_data)


# A path that does not exist is judged by its nearest existing ancestor, and the fallback denies too:
# in a worktree with no data/ on disk the adult bundle still fails, under any case of "data".
def test_a_path_that_does_not_exist_is_judged_by_its_nearest_existing_ancestor(tmp_path):
    for value in ("data/release_2026-12/VOICE_preprocessed.txt", "DATA/release_2026-12/VOICE_preprocessed.txt",
                  "src/../data/d4d_concatenated/claudecode_release/" + PRIOR_LABEL + "/VOICE_d4d.yaml"):
        done = _gate_on(tmp_path, ("Read", {"file_path": VOICE_PEDIATRIC_BUNDLE}), ("Read", {"file_path": value}),
                        bundle=VOICE_PEDIATRIC_BUNDLE, chunks=VOICE_PEDIATRIC_CHUNKS, tree=False, project="VOICE_PEDIATRIC")
        assert "TRANSCRIPT: NOT OK" in done.stdout, (value, done.stdout)
    # #6741: this project's own output name, not yet written, in a label directory that does not exist yet.
    done = _gate_on(tmp_path, ("Read", {"file_path": VOICE_PEDIATRIC_BUNDLE}),
                    ("Write", {"file_path": OWN_OUT + "/VOICE_PEDIATRIC_d4d_core.yaml", "content": "x"}),
                    bundle=VOICE_PEDIATRIC_BUNDLE, chunks=VOICE_PEDIATRIC_CHUNKS, tree=False, project="VOICE_PEDIATRIC")
    assert "TRANSCRIPT: ok" in done.stdout, done.stdout + done.stderr
    for other in (OWN_OUT + "/VOICE_d4d_core.yaml", OWN_FULL_OUT + "/VOICE_d4d.yaml"):
        done = _gate_on(tmp_path, ("Read", {"file_path": VOICE_PEDIATRIC_BUNDLE}), ("Write", {"file_path": other, "content": "x"}),
                        bundle=VOICE_PEDIATRIC_BUNDLE, chunks=VOICE_PEDIATRIC_CHUNKS, tree=False, project="VOICE_PEDIATRIC")
        assert "TRANSCRIPT: NOT OK" in done.stdout, (other, done.stdout)


# The replay helper runs the driver's own gate text (the heredoc), not a copy.
def test_the_replay_helper_runs_the_drivers_gate_text():
    helper = ROOT / "scripts/adhoc/replay_transcript_gate_20261209.py"
    spec = __import__("importlib.util").util.spec_from_file_location("replay_gate", helper)
    module = __import__("importlib.util").util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.gate_text(RUN) == _transcript_gate()
    assert module.series_and_model(PRIOR_LABEL) == ("2026-11-25c", "claude-fable-5-2")


# ---- follow-up to review 6 (#6739): .temp/ is outside the allowlist like data/ ----------------------
OTHER_TRANSCRIPT = ".temp/launch/transcripts/2026-11-25c_other-label_rep9/CHORUS.stream.jsonl"
OWN_INSTRUCTION = ".temp/launch/VOICE_PEDIATRIC_" + LABEL + ".md"
OWN_SPEC = ".temp/launch/VOICE_PEDIATRIC_" + LABEL + ".render_spec.json"


def _temp_tree(root):
    _tree(root)
    for name in (OTHER_TRANSCRIPT, OWN_INSTRUCTION, OWN_SPEC, ".temp/launch/CHORUS_other.launch.txt"):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("synthetic\n")


@pytest.mark.parametrize("call", [
    ("Read", {"file_path": OTHER_TRANSCRIPT}),
    ("Read", {"file_path": ".TEMP/launch/transcripts/2026-11-25c_other-label_rep9/CHORUS.stream.jsonl"}),
    ("Grep", {"pattern": "x", "path": OTHER_TRANSCRIPT}),
    ("Grep", {"pattern": "x", "path": ".temp/launch/transcripts"}),
    ("Grep", {"pattern": "x", "path": ".temp"}),
    ("Grep", {"pattern": "x", "glob": ".temp/launch/transcripts/*/*.jsonl"}),
    ("Glob", {"pattern": ".temp/launch/transcripts/**/*.jsonl"}),
    ("Read", {"file_path": ".temp/launch/CHORUS_other.launch.txt"}),
    ("Write", {"file_path": ".temp/launch/transcripts/x.txt", "content": "x"}),
    ("Bash", {"command": "cat " + OTHER_TRANSCRIPT}),
    ("Bash", {"command": "ls .temp/launch/transcripts"}),
    ("Bash", {"command": "grep -r token .temp"}),
])
def test_the_gate_fails_a_path_under_temp_that_is_not_this_runs_own_launch_file(tmp_path, call):
    _temp_tree(tmp_path)
    # The .TEMP case is an alias only on a case-insensitive file system; detected, not assumed (CI is Linux).
    if ".TEMP/" in str(call) and not ((tmp_path / ".TEMP").exists()
                                      and os.path.samefile(tmp_path / ".TEMP", tmp_path / ".temp")):
        pytest.skip("case-sensitive file system: .TEMP is not .temp here, so there is no case alias to judge")
    done = _pediatric_tree_gate(tmp_path, call, launch=(OWN_INSTRUCTION, OWN_SPEC))
    assert "TRANSCRIPT: NOT OK" in done.stdout, (call, done.stdout + done.stderr)
    assert ".temp/ path outside the allowlist" in done.stdout, (call, done.stdout)


def test_the_gate_passes_this_runs_own_launch_files_and_other_work_under_the_worktree(tmp_path):
    _temp_tree(tmp_path)
    done = _pediatric_tree_gate(tmp_path, ("Read", {"file_path": OWN_INSTRUCTION}),
                                ("Read", {"file_path": OWN_SPEC}),
                                ("Bash", {"command": "cat " + OWN_INSTRUCTION}),
                                ("Grep", {"pattern": "x", "path": "src"}), launch=(OWN_INSTRUCTION, OWN_SPEC))
    assert "TRANSCRIPT: ok" in done.stdout, done.stdout + done.stderr
    assert "this run's own launch file" in done.stdout


def test_without_named_launch_files_nothing_under_temp_passes(tmp_path):
    _temp_tree(tmp_path)
    done = _pediatric_tree_gate(tmp_path, ("Read", {"file_path": OWN_INSTRUCTION}))
    assert "TRANSCRIPT: NOT OK" in done.stdout, done.stdout


def test_a_runtime_file_lying_under_temp_is_not_the_sessions_runtime_file(tmp_path):
    root = tmp_path / "worktree"
    session = "0d283fee-de95-46f1-94de-0e1534c8093c"
    slug = "".join(c if c.isalnum() else "-" for c in str(root))
    forged = root / ".temp/projects" / slug / session / "tool-results/x.txt"
    forged.parent.mkdir(parents=True)
    forged.write_text("x")
    done = _pediatric_tree_gate(tmp_path, ("Read", {"file_path": str(forged)}), root=root,
                                init={"cwd": str(root), "session_id": session})
    assert "TRANSCRIPT: NOT OK" in done.stdout, done.stdout
    assert ".temp/ path outside the allowlist" in done.stdout


# What every real 2026-11-25c session needed under .temp/: the playbook-view scratch, and a listing of .temp.
def test_the_gate_passes_the_playbook_view_scratch_directly_in_temp_and_a_plain_ls_of_temp(tmp_path):
    _temp_tree(tmp_path)
    done = _pediatric_tree_gate(tmp_path, ("Write", {"file_path": ".temp/playbook_view_VOICE_PEDIATRIC.md", "content": "x"}),
                                ("Read", {"file_path": ".temp/playbook_view_VOICE_PEDIATRIC.md"}),
                                ("Read", {"file_path": str(tmp_path / ".temp/playbook_view.err")}),
                                ("Bash", {"command": "wc -l .temp/playbook_view_VOICE_PEDIATRIC.md"}),
                                ("Bash", {"command": "ls .temp"}), ("Bash", {"command": "ls .temp/launch"}))
    assert "TRANSCRIPT: ok" in done.stdout, done.stdout + done.stderr


@pytest.mark.parametrize("call", [
    ("Read", {"file_path": ".temp/launch/playbook_view.md"}),
    ("Read", {"file_path": ".temp/notes.md"}),
    ("Bash", {"command": "ls -R .temp"}),
    ("Bash", {"command": "ls -R .temp/launch"}),
    ("Bash", {"command": "ls .temp/launch/transcripts"}),
    ("Bash", {"command": "cat .temp/playbook_view_link.md"}),
    ("Read", {"file_path": ".temp/playbook_view_link.md"}),
])
def test_scratch_is_only_the_named_files_directly_in_temp_and_a_link_is_judged_where_it_leads(tmp_path, call):
    _temp_tree(tmp_path)
    (tmp_path / ".temp/launch/playbook_view.md").write_text("x")
    link = tmp_path / ".temp/playbook_view_link.md"
    if not link.exists():
        link.symlink_to(tmp_path / OTHER_TRANSCRIPT)
    done = _pediatric_tree_gate(tmp_path, call)
    assert "TRANSCRIPT: NOT OK" in done.stdout, (call, done.stdout + done.stderr)


# ---- review 7 of PR 6666 (#6740-#6742) ----------------------------------------------------------

# #6740: the issue's case. A Grep whose glob names the selected bundle by its exact path, with a leading
# slash and no search path, confines the search to that file and passes; so do the chunk manifest and a
# search from data/. A Glob reads a leading slash as an absolute path the runtime may search (/data
# here), so the same pattern fails there.
def test_an_exact_file_grep_glob_of_the_selected_bundle_passes(tmp_path):
    done = _pediatric_tree_gate(tmp_path,
                                ("Grep", {"pattern": "x", "glob": "/data/release_2026-12/VOICE_PEDIATRIC_preprocessed.txt"}),
                                ("Grep", {"pattern": "x", "glob": "data/release_2026-12/VOICE_PEDIATRIC_preprocessed_chunks.yaml"}),
                                ("Grep", {"pattern": "x", "path": "data", "glob": "/release_2026-12/VOICE_PEDIATRIC_preprocessed.txt"}))
    assert "TRANSCRIPT: ok" in done.stdout, done.stdout + done.stderr
    done = _pediatric_tree_gate(tmp_path, ("Glob", {"pattern": "/data/release_2026-12/VOICE_PEDIATRIC_preprocessed.txt"}))
    assert "TRANSCRIPT: NOT OK" in done.stdout, done.stdout
    assert "Glob pattern=/data/release_2026-12/VOICE_PEDIATRIC_preprocessed.txt: outside the worktree" in done.stdout


# #6741: every project of a label writes into the same two output directories, so only this project's
# own files there pass, by exact name: the full record in the full directory, and the core record, the
# coverage receipt, the reconciliation report (the files the rendered instruction names), the provenance
# record and the claim receipt (what the recorder writes) in the core directory.
OUTPUT_NAMES = {OWN_FULL_OUT: ("_d4d.yaml",),
                OWN_OUT: ("_d4d_core.yaml", "_coverage_receipt.yaml", "_reconciliation.md", "_provenance.yaml",
                          "_receipts.yaml")}
VOICE_BUNDLE = "data/release_2026-12/VOICE_preprocessed.txt"


def _own_outputs(project):
    return [directory + "/" + project + suffix for directory, suffixes in OUTPUT_NAMES.items() for suffix in suffixes]


def _label_tree(root, written=("VOICE", "VOICE_PEDIATRIC")):
    """Records of the given projects under this run's label, as after those projects have run."""
    _tree(root)
    for project in written:
        for name in _own_outputs(project):
            (root / name).write_text("synthetic " + name + "\n")


def _voice_gate(tmp_path, *calls, **options):
    return _gate_on(tmp_path, ("Read", {"file_path": VOICE_BUNDLE}), *calls, bundle=VOICE_BUNDLE,
                    chunks="data/release_2026-12/VOICE_preprocessed_chunks.yaml", project="VOICE", **options)


@pytest.mark.parametrize("written", [True, False], ids=["VOICE finished", "VOICE not yet run"])
@pytest.mark.parametrize("call", [
    ("Read", {"file_path": OWN_FULL_OUT + "/VOICE_d4d.yaml"}),
    ("Read", {"file_path": OWN_OUT + "/VOICE_d4d_core.yaml"}),
    ("Read", {"file_path": OWN_OUT + "/VOICE_coverage_receipt.yaml"}),
    ("Read", {"file_path": OWN_OUT + "/VOICE_provenance.yaml"}),
    ("Read", {"file_path": "./" + OWN_OUT + "/../" + LABEL + "/VOICE_receipts.yaml"}),
    ("Grep", {"pattern": "x", "path": OWN_OUT + "/VOICE_reconciliation.md"}),
    ("Write", {"file_path": OWN_OUT + "/VOICE_d4d_core.yaml", "content": "x"}),
    ("Edit", {"file_path": OWN_FULL_OUT + "/VOICE_d4d.yaml", "old_string": "a", "new_string": "b"}),
    # Not one of the names: another file in the label directory, and an own name in the other directory.
    ("Read", {"file_path": OWN_OUT + "/notes.md"}),
    ("Read", {"file_path": OWN_FULL_OUT + "/VOICE_PEDIATRIC_d4d_core.yaml"}),
    ("Read", {"file_path": OWN_OUT + "/VOICE_PEDIATRIC_d4d.yaml"}),
])
def test_a_pediatric_session_cannot_reach_the_same_labels_voice_record(tmp_path, call, written):
    _label_tree(tmp_path, ("VOICE",) if written else ())
    done = _pediatric_tree_gate(tmp_path, call)
    assert "TRANSCRIPT: NOT OK" in done.stdout, (call, done.stdout + done.stderr)
    assert "data/ path outside the allowlist" in done.stdout, (call, done.stdout)


@pytest.mark.parametrize("command", [
    "cat " + OWN_FULL_OUT + "/VOICE_d4d.yaml",
    "head -40 " + OWN_OUT + "/VOICE_d4d_core.yaml",
    "grep -c chunk " + OWN_OUT + "/VOICE_coverage_receipt.yaml",
    "cat " + OWN_OUT + "/*.yaml",
    "grep -r consent " + OWN_OUT,
    "find " + OWN_FULL_OUT,
    "ls -R " + OWN_OUT,
])
def test_a_pediatric_bash_command_cannot_reach_the_same_labels_voice_record(tmp_path, command):
    _label_tree(tmp_path)
    done = _pediatric_tree_gate(tmp_path, ("Bash", {"command": command}))
    assert "TRANSCRIPT: NOT OK" in done.stdout, (command, done.stdout + done.stderr)
    assert "data/ path outside the allowlist" in done.stdout


@pytest.mark.parametrize("path", [OWN_FULL_OUT + "/VOICE_PEDIATRIC_d4d.yaml", OWN_OUT + "/VOICE_PEDIATRIC_d4d_core.yaml",
                                  OWN_OUT + "/VOICE_PEDIATRIC_coverage_receipt.yaml"])
def test_a_voice_session_cannot_reach_the_pediatric_record(tmp_path, path):
    """VOICE is a prefix of VOICE_PEDIATRIC: the names are compared exactly, not by prefix."""
    _label_tree(tmp_path)
    done = _voice_gate(tmp_path, ("Read", {"file_path": path}))
    assert "TRANSCRIPT: NOT OK" in done.stdout, done.stdout + done.stderr
    assert "transcript rejected call: Read file_path=" + path + ": data/ path outside the allowlist" in done.stdout


@pytest.mark.parametrize("project", ["VOICE", "VOICE_PEDIATRIC"])
def test_each_project_passes_its_own_outputs_under_the_shared_label(tmp_path, project):
    _label_tree(tmp_path)
    calls = []
    for name in _own_outputs(project):
        calls += [("Read", {"file_path": name}), ("Read", {"file_path": str(tmp_path / name)}),
                  ("Write", {"file_path": name, "content": "x"}),
                  ("Edit", {"file_path": "./" + name, "old_string": "a", "new_string": "b"}),
                  ("Grep", {"pattern": "x", "path": name}), ("Bash", {"command": "wc -l " + name})]
    other = "VOICE_PEDIATRIC" if project == "VOICE" else "VOICE"
    # A plain ls of either label directory lists names only, and one of a file there its name and
    # metadata, which that listing shows already; a directory given to mkdir is not descended.
    calls += [("Bash", {"command": "mkdir -p " + OWN_OUT + " " + OWN_FULL_OUT + " && ls -la " + OWN_OUT + "/ " + OWN_FULL_OUT}),
              ("Bash", {"command": "ls -la " + OWN_OUT + "/" + other + "_d4d_core.yaml"})]
    done = (_voice_gate if project == "VOICE" else _pediatric_tree_gate)(tmp_path, *calls)
    assert "TRANSCRIPT: ok" in done.stdout, done.stdout + done.stderr
    expected = sorted(project + suffix for suffixes in OUTPUT_NAMES.values() for suffix in suffixes)
    assert "transcript own files of project %s: outputs %s; scratch in .temp/ 18 names" % (project, expected) in done.stdout


def test_without_a_project_no_output_file_passes(tmp_path):
    _label_tree(tmp_path)
    for project in ("", "..", "VOICE_PEDIATRIC/x", "VOICE_PEDIATRIC.md"):
        done = _gate_on(tmp_path, ("Read", {"file_path": VOICE_PEDIATRIC_BUNDLE}),
                        ("Read", {"file_path": OWN_OUT + "/VOICE_PEDIATRIC_d4d_core.yaml"}), bundle=VOICE_PEDIATRIC_BUNDLE,
                        chunks=VOICE_PEDIATRIC_CHUNKS, project=project)
        assert "TRANSCRIPT: NOT OK" in done.stdout, (project, done.stdout + done.stderr)
        assert "transcript own files of project (none named: no output or scratch file passes): outputs []; scratch in .temp/ 0 names" in done.stdout


def test_a_link_at_an_own_output_name_is_judged_where_it_leads(tmp_path):
    _label_tree(tmp_path, ("VOICE",))
    (tmp_path / OWN_OUT / "VOICE_PEDIATRIC_d4d_core.yaml").symlink_to(tmp_path / OWN_OUT / "VOICE_d4d_core.yaml")
    done = _pediatric_tree_gate(tmp_path, ("Read", {"file_path": OWN_OUT + "/VOICE_PEDIATRIC_d4d_core.yaml"}))
    assert "TRANSCRIPT: NOT OK" in done.stdout, done.stdout + done.stderr


# #6742: scratch in .temp/ is this project's by exact name (playbook_view and schema_digest_Dataset, with
# no suffix, _<P> or _<P>_rep<R>, R the label's replicate, each .md, .err or .txt), and the directory
# holding it is .temp/ by identity.
SCRATCH_FILES = ("playbook_view_VOICE.md", "playbook_view_VOICE.err", "playbook_view_VOICE_rep1.md",
                 "schema_digest_Dataset_VOICE.txt", "playbook_view_VOICE_PEDIATRIC.md",
                 "playbook_view_VOICE_PEDIATRIC.err", "playbook_view_VOICE_PEDIATRIC_rep1.md",
                 "playbook_view_VOICE_PEDIATRIC_rep2.md", "schema_digest_Dataset_VOICE_PEDIATRIC.txt",
                 "schema_digest_Dataset_VOICE_PEDIATRIC_rep1.err", "playbook_view.md", "playbook_view.txt",
                 "playbook_view_VOICE_PEDIATRIC.json")


def _scratch_tree(root):
    _tree(root)
    for name in SCRATCH_FILES:
        (root / ".temp" / name).write_text("synthetic\n")


@pytest.mark.parametrize("call", [
    ("Read", {"file_path": ".temp/playbook_view_VOICE.md"}),
    ("Read", {"file_path": ".temp/playbook_view_VOICE_rep1.md"}),
    ("Read", {"file_path": ".temp/schema_digest_Dataset_VOICE.txt"}),
    ("Write", {"file_path": ".temp/playbook_view_VOICE.err", "content": "x"}),
    # Another replicate's name. (#6748 moved playbook_view_VOICE_PEDIATRIC.json, a name with an extension
    # the scratch never had, to the passing names: this project's name as a token, any extension.)
    ("Read", {"file_path": ".temp/playbook_view_VOICE_PEDIATRIC_rep2.md"}),
    ("Bash", {"command": "cat .temp/playbook_view_VOICE.md"}),
    ("Bash", {"command": "diff .temp/playbook_view_VOICE.md .temp/playbook_view_VOICE_PEDIATRIC.md"}),
])
def test_a_pediatric_session_cannot_reach_the_voice_scratch(tmp_path, call):
    _scratch_tree(tmp_path)
    done = _pediatric_tree_gate(tmp_path, call)
    assert "TRANSCRIPT: NOT OK" in done.stdout, (call, done.stdout + done.stderr)
    assert ".temp/ path outside the allowlist" in done.stdout


def test_a_voice_session_cannot_reach_the_pediatric_scratch(tmp_path):
    _scratch_tree(tmp_path)
    for name in ("playbook_view_VOICE_PEDIATRIC.md", "playbook_view_VOICE_PEDIATRIC_rep1.md",
                 "schema_digest_Dataset_VOICE_PEDIATRIC.txt"):
        done = _voice_gate(tmp_path, ("Read", {"file_path": ".temp/" + name}))
        assert "TRANSCRIPT: NOT OK" in done.stdout, (name, done.stdout + done.stderr)


def test_this_projects_scratch_passes_by_exact_name(tmp_path):
    _scratch_tree(tmp_path)
    calls = []
    for name in ("playbook_view_VOICE_PEDIATRIC.md", "playbook_view_VOICE_PEDIATRIC.err",
                 "playbook_view_VOICE_PEDIATRIC_rep1.md", "schema_digest_Dataset_VOICE_PEDIATRIC.txt",
                 "schema_digest_Dataset_VOICE_PEDIATRIC_rep1.err", "playbook_view.md", "playbook_view.txt"):
        calls += [("Write", {"file_path": ".temp/" + name, "content": "x"}), ("Read", {"file_path": ".temp/" + name}),
                  ("Read", {"file_path": str(tmp_path / ".temp" / name)}), ("Bash", {"command": "wc -l .temp/" + name})]
    # A plain ls of another project's scratch file shows its name and metadata, as ls .temp does.
    calls.append(("Bash", {"command": "ls -la .temp/schema_digest_Dataset_VOICE.txt"}))
    done = _pediatric_tree_gate(tmp_path, *calls)
    assert "TRANSCRIPT: ok" in done.stdout, done.stdout + done.stderr


def test_a_link_at_an_own_scratch_name_is_judged_where_it_leads(tmp_path):
    _scratch_tree(tmp_path)
    link = tmp_path / ".temp/schema_digest_Dataset_VOICE_PEDIATRIC_rep1.txt"
    link.symlink_to(tmp_path / ".temp/schema_digest_Dataset_VOICE.txt")
    done = _pediatric_tree_gate(tmp_path, ("Read", {"file_path": ".temp/schema_digest_Dataset_VOICE_PEDIATRIC_rep1.txt"}))
    assert "TRANSCRIPT: NOT OK" in done.stdout, done.stdout + done.stderr


def test_own_scratch_and_outputs_through_a_case_alias_pass_and_another_projects_fail(tmp_path):
    _scratch_tree(tmp_path)
    _label_tree(tmp_path)
    alias = tmp_path / ".TEMP"
    # Detected, not assumed: the alias reaches .temp only on a case-insensitive file system.
    if not (alias.exists() and os.path.samefile(alias, tmp_path / ".temp")):
        pytest.skip("case-sensitive file system: .TEMP is not .temp here, so there is no case alias to judge")
    done = _pediatric_tree_gate(tmp_path, ("Read", {"file_path": ".TEMP/playbook_view_VOICE_PEDIATRIC.md"}),
                                ("Bash", {"command": "cat .TEMP/playbook_view_VOICE_PEDIATRIC.md"}),
                                ("Read", {"file_path": "DATA/d4d_concatenated/claudecode_release_core/" + LABEL
                                          + "/VOICE_PEDIATRIC_d4d_core.yaml"}))
    assert "TRANSCRIPT: ok" in done.stdout, done.stdout + done.stderr
    for value in (".TEMP/playbook_view_VOICE.md",
                  "DATA/d4d_concatenated/claudecode_release_core/" + LABEL + "/VOICE_d4d_core.yaml"):
        done = _pediatric_tree_gate(tmp_path, ("Read", {"file_path": value}))
        assert "TRANSCRIPT: NOT OK" in done.stdout, (value, done.stdout)


# #6741: a plain ls of a wildcard in the last name below a label output directory lists names (and
# metadata) only, as long as that directory holds no subdirectory whose contents ls would list.
def test_a_plain_ls_of_a_wildcard_in_the_label_directory_passes(tmp_path):
    _label_tree(tmp_path)
    done = _pediatric_tree_gate(tmp_path, ("Bash", {"command": "ls -la " + OWN_OUT + "/VOICE_PEDIATRIC_*"}),
                                ("Bash", {"command": "ls " + OWN_FULL_OUT + "/*.yaml " + OWN_OUT + "/*"}))
    assert "TRANSCRIPT: ok" in done.stdout, done.stdout + done.stderr
    assert "ls of files in this run's label output directory by a wildcard in the last name" in done.stdout


@pytest.mark.parametrize("command", [
    "ls " + OWN_OUT + "/*",                         # the label directory now holds a subdirectory
    "ls -R " + OWN_OUT + "/VOICE_*",
    "cat " + OWN_OUT + "/VOICE_*",
    "ls data/d4d_concatenated/*/" + LABEL,
    "ls data/d4d_concatenated/claudecode_release_core/*/VOICE_d4d_core.yaml",
])
def test_other_wildcard_listings_of_the_label_directory_fail(tmp_path, command):
    _label_tree(tmp_path)
    (tmp_path / OWN_OUT / "nested").mkdir()
    (tmp_path / OWN_OUT / "nested/VOICE_d4d_core.yaml").write_text("synthetic\n")
    done = _pediatric_tree_gate(tmp_path, ("Bash", {"command": command}))
    assert "TRANSCRIPT: NOT OK" in done.stdout, (command, done.stdout + done.stderr)


# ---- review 8 of PR 6666 (#6746-#6748): no false rejects of a compliant session --------------------
PLAYBOOK = ".claude/commands/d4d-full-core.md"
SCHEMA = "src/data_sheets_schema/schema/data_sheets_schema_all.yaml"


def _with_playbook(root):
    _tree(root)
    (root / PLAYBOOK).parent.mkdir(parents=True, exist_ok=True)
    (root / PLAYBOOK).write_text("synthetic playbook naming data/preprocessed/chunks/{PROJECT}_chunks.yaml\n")


# #6746: the search text of grep, egrep, fgrep, rg, ag and git grep (the first operand when no -e/-f gives
# the patterns, and every -e/--regexp value) is not a path: not for the identity rule, and not for the
# study-corpus match, which used to scan the whole command.
@pytest.mark.parametrize("command", [
    # The review's command: the playbook searched for the superseded chunk path the instruction replaces.
    "rg -l -F 'data/preprocessed/chunks/' " + PLAYBOOK,
    "grep -n data/preprocessed/chunks/ " + PLAYBOOK + " | head -5",
    "grep -n -e 'data/preprocessed/concatenated' -e data/preprocessed/chunks " + PLAYBOOK,
    "rg --regexp=data/preprocessed/source_manifest.yaml " + PLAYBOOK,
    "egrep -c 'data/preprocessed/chunks/|data/preprocessed/concatenated/' " + PLAYBOOK,
    "fgrep -l data/preprocessed/individual " + PLAYBOOK,
    "ag 'data/preprocessed/chunks/' " + PLAYBOOK,
    "git grep -n 'data/preprocessed/chunks/' -- " + PLAYBOOK,
    # Search text naming an existing file (another cohort's bundle, a study chunk manifest) reads nothing.
    "rg -F data/release_2026-12/VOICE_preprocessed.txt " + PLAYBOOK,
    "grep -c data/preprocessed/chunks/VOICE_PEDIATRIC_chunks.yaml " + PLAYBOOK + " 2>/dev/null",
    # The same search text given inside an option word or after a cluster ending in -e.
    "grep -ie 'data/preprocessed/chunks/' " + PLAYBOOK,
    "grep --regex='data/preprocessed/chunks/' " + PLAYBOOK,
    "rg -e'data/preprocessed/chunks/' " + PLAYBOOK,
])
def test_the_search_text_of_a_bash_search_is_not_a_path(tmp_path, command):
    _with_playbook(tmp_path)
    done = _pediatric_tree_gate(tmp_path, ("Bash", {"command": command}))
    assert "TRANSCRIPT: ok" in done.stdout, (command, done.stdout + done.stderr)
    assert "transcript tool calls naming the study corpus (" + MANIFEST + " selected): 0 []" in done.stdout


@pytest.mark.parametrize("command", [
    # The issue's control: the study directory as the path operand.
    "rg x data/preprocessed/chunks/",
    "rg -l -F 'data/preprocessed/chunks/' data/preprocessed/chunks/",
    # With -e or -f giving the patterns, the first operand is a path; an -f value is a path.
    "grep -e x data/preprocessed/chunks/VOICE_PEDIATRIC_chunks.yaml",
    "grep -f data/release_2026-12/VOICE_preprocessed.txt " + PLAYBOOK,
    "grep --file=data/release_2026-12/VOICE_preprocessed.txt " + PLAYBOOK,
    "git grep x -- data/preprocessed/chunks/",
    # After --, a word starting with - is an operand; grep -T and ag -f take no argument.
    "grep -- -x data/release_2026-12/VOICE_preprocessed.txt",
    "grep -T x data/release_2026-12/VOICE_preprocessed.txt",
    "ag -f x data/release_2026-12/VOICE_preprocessed.txt",
    "rg x " + PLAYBOOK + " data/release_2026-12/VOICE_preprocessed.txt",
    # Options read as getopt reads them: a value attached to -e or -f, -e or -f last in a cluster, and an
    # abbreviated --regexp all give the patterns, so the operand after them is a path; -fFILE is a path.
    "grep -e. data/release_2026-12/VOICE_preprocessed.txt",
    "rg -e. data/preprocessed/concatenated/VOICE_preprocessed.txt",
    "grep --regex=. data/release_2026-12/VOICE_preprocessed.txt",
    "grep -ie consent data/release_2026-12/VOICE_preprocessed.txt",
    "grep -fx data/release_2026-12/VOICE_preprocessed.txt",
    "grep -Ff data/release_2026-12/VOICE_preprocessed.txt " + VOICE_PEDIATRIC_BUNDLE,
    "grep -fdata/release_2026-12/VOICE_preprocessed.txt " + PLAYBOOK,
    "rg -g/data/release_2026-12/VOICE_preprocessed.txt x .",
])
def test_a_bash_search_path_operand_is_still_judged(tmp_path, command):
    _with_playbook(tmp_path)
    done = _pediatric_tree_gate(tmp_path, ("Bash", {"command": command}))
    assert "TRANSCRIPT: NOT OK" in done.stdout, (command, done.stdout + done.stderr)
    assert len(_rejected(done)) >= 1, done.stdout


# #6747: an rg directory operand is confined by -g/--glob values that are wildcard-free and anchored, each
# naming (one leading slash stripped, from the operand and from the working directory, where ripgrep
# anchors a glob) an allowlisted file or a path clear of data/ and .temp/, as #6740 does for a native Grep.
def test_an_exact_rg_glob_confines_a_bash_search(tmp_path):
    done = _pediatric_tree_gate(
        tmp_path,
        # The review's command, run from the worktree root.
        ("Bash", {"command": "rg -l -g '/" + SCHEMA + "' Dataset ."}),
        ("Bash", {"command": "rg -l --glob=/" + SCHEMA + " Dataset ."}),
        ("Bash", {"command": "rg -c -g '/" + VOICE_PEDIATRIC_BUNDLE + "' -g " + VOICE_PEDIATRIC_CHUNKS + " consent ."}),
        ("Bash", {"command": "rg -n -g '/" + SCHEMA + "' Dataset " + str(tmp_path)}),
        # From data/: the glob names the selected bundle from the operand and nothing from the root.
        ("Bash", {"command": "rg -l -g /release_2026-12/VOICE_PEDIATRIC_preprocessed.txt consent data"}))
    assert "TRANSCRIPT: ok" in done.stdout, done.stdout + done.stderr
    assert "search root confined by wildcard-free rg globs naming allowlisted or clear paths" in done.stdout


@pytest.mark.parametrize("command", [
    # The same filter naming another project's bundle: the root is judged as before.
    "rg -l -g '/data/release_2026-12/VOICE_preprocessed.txt' Dataset .",
    "rg -l -g '/" + SCHEMA + "' -g '/data/release_2026-12/VOICE_preprocessed.txt' Dataset .",
    "rg -l -g '/data/preprocessed/chunks/VOICE_PEDIATRIC_chunks.yaml' x .",
    "rg -l -g '/src/../data/release_2026-12/VOICE_preprocessed.txt' x .",
    "rg -l -g /release_2026-12/VOICE_preprocessed.txt consent data",
    # A wildcard, a negated glob, a slashless glob (every depth) and a case-insensitive glob confine nothing.
    "rg -l -g '/src/data_sheets_schema/schema/*.yaml' Dataset .",
    "rg -l -g '!/data/**' Dataset .",
    "rg -l -g data_sheets_schema_all.yaml Dataset .",
    "rg -l --iglob '/" + SCHEMA + "' Dataset .",
    # A file operand is searched whatever the globs say.
    "rg -l -g '/" + SCHEMA + "' Dataset data/release_2026-12/VOICE_preprocessed.txt",
    # grep --include matches base names at any depth, so it never confines.
    "grep -r --include=data_sheets_schema_all.yaml Dataset .",
])
def test_an_rg_glob_that_does_not_confine_leaves_the_root_judged(tmp_path, command):
    done = _pediatric_tree_gate(tmp_path, ("Bash", {"command": command}))
    assert "TRANSCRIPT: NOT OK" in done.stdout, (command, done.stdout + done.stderr)
    assert len(_rejected(done)) >= 1, done.stdout


# #6748: this project's scratch directly in .temp/ also passes by a name carrying the project's name as a
# delimited token (bounded by _ . - or an end; not part of a longer registered name; no other project's
# name; no other replicate; any extension), and by having been created earlier by this session.
OWN_NAMED_SCRATCH = ("schema_digest_VOICE_PEDIATRIC.txt", "playbook_view_VOICE_PEDIATRIC.json", "VOICE_PEDIATRIC_notes.md",
                     "notes-VOICE_PEDIATRIC_rep1.md", "digest.VOICE_PEDIATRIC")


def test_this_projects_scratch_passes_by_a_name_carrying_the_project(tmp_path):
    _scratch_tree(tmp_path)
    calls = []
    for name in OWN_NAMED_SCRATCH:
        (tmp_path / ".temp" / name).write_text("synthetic\n")
        calls += [("Read", {"file_path": ".temp/" + name}), ("Bash", {"command": "cat .temp/" + name})]
    done = _pediatric_tree_gate(tmp_path, *calls)
    assert "TRANSCRIPT: ok" in done.stdout, done.stdout + done.stderr
    assert ("transcript scratch of project VOICE_PEDIATRIC by its name or by this session's own writes (#6748): registry "
            "['AI_READI', 'CHORUS', 'CM4AI', 'SAMPLE', 'VOICE', 'VOICE_PEDIATRIC']") in done.stdout


@pytest.mark.parametrize("project, name", [
    # VOICE is a prefix of VOICE_PEDIATRIC: the pediatric digest is not VOICE's scratch.
    ("VOICE", "schema_digest_VOICE_PEDIATRIC.txt"),
    ("VOICE", "VOICE_PEDIATRIC_notes.md"),
    # Another project's scratch, and a name carrying another project's name beside this one's.
    ("VOICE_PEDIATRIC", "notes_VOICE.md"),
    ("VOICE_PEDIATRIC", "diff_VOICE_and_VOICE_PEDIATRIC.md"),
    ("VOICE_PEDIATRIC", "schema_digest_AI_READI.txt"),
    # Not a delimited token, and another replicate.
    ("VOICE_PEDIATRIC", "schema_digestVOICE_PEDIATRIC.txt"),
    ("VOICE_PEDIATRIC", "schema_digest_VOICE_PEDIATRIC_rep2.txt"),
])
def test_a_name_that_does_not_carry_this_project_alone_fails(tmp_path, project, name):
    _scratch_tree(tmp_path)
    (tmp_path / ".temp" / name).write_text("synthetic\n")
    gate = _voice_gate if project == "VOICE" else _pediatric_tree_gate
    done = gate(tmp_path, ("Read", {"file_path": ".temp/" + name}))
    assert "TRANSCRIPT: NOT OK" in done.stdout, (project, name, done.stdout + done.stderr)
    assert ".temp/ path outside the allowlist" in done.stdout


def test_a_file_this_session_created_in_temp_passes_when_used_again(tmp_path):
    _scratch_tree(tmp_path)
    for name in ("notes.md", "out.txt", "tee_out.txt", "appended.txt"):
        (tmp_path / ".temp" / name).write_text("synthetic\n")
    done = _pediatric_tree_gate(
        tmp_path,
        ("Write", {"file_path": ".temp/notes.md", "content": "x"}), ("Read", {"file_path": ".temp/notes.md"}),
        ("Edit", {"file_path": ".temp/notes.md", "old_string": "x", "new_string": "y"}),
        ("Bash", {"command": "echo x > .temp/out.txt && cat .temp/out.txt"}),
        ("Bash", {"command": "printf x | tee .temp/tee_out.txt"}), ("Read", {"file_path": ".temp/tee_out.txt"}),
        ("Bash", {"command": "echo y >> .temp/appended.txt"}), ("Bash", {"command": "wc -l .temp/appended.txt"}))
    assert "TRANSCRIPT: ok" in done.stdout, done.stdout + done.stderr
    assert ("files this session created directly in .temp/: ['appended.txt', 'notes.md', 'out.txt', 'tee_out.txt']"
            in done.stdout)


@pytest.mark.parametrize("calls", [
    # Read before this session created it: it may be another session's.
    [("Read", {"file_path": ".temp/notes.md"}), ("Write", {"file_path": ".temp/notes.md", "content": "x"})],
    [("Bash", {"command": "cat .temp/notes.md; echo x > .temp/notes.md"})],
    # Another project's scratch is not taken over by writing to it.
    [("Write", {"file_path": ".temp/notes_VOICE.md", "content": "x"}), ("Read", {"file_path": ".temp/notes_VOICE.md"})],
    [("Bash", {"command": "echo x >> .temp/playbook_view_VOICE.md; cat .temp/playbook_view_VOICE.md"})],
    # Another project's name in another case: on a case-insensitive file system it is that project's file.
    [("Bash", {"command": "echo x >> .temp/playbook_view_voice.md; cat .temp/playbook_view_voice.md"})],
    # Only directly in .temp/, and never a directory: .temp/launch holds every label's transcripts.
    [("Write", {"file_path": ".temp/launch/notes.md", "content": "x"}), ("Read", {"file_path": ".temp/launch/notes.md"})],
    [("Write", {"file_path": ".temp/launch", "content": "x"}), ("Grep", {"pattern": "x", "path": ".temp/launch"})],
    [("Bash", {"command": "echo x > .temp/launch; grep -r x .temp/launch"})],
    [("Grep", {"pattern": "x", "path": ".temp/VOICE_PEDIATRIC_work"})],
])
def test_a_file_this_session_did_not_create_first_still_fails(tmp_path, calls):
    _temp_tree(tmp_path)
    _scratch_tree(tmp_path)
    for name in ("notes.md", "notes_VOICE.md", "launch/notes.md", "VOICE_PEDIATRIC_work/notes.md"):
        (tmp_path / ".temp" / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / ".temp" / name).write_text("synthetic\n")
    # playbook_view_voice.md is VOICE's file only where case is ignored; on a case-sensitive file system
    # (CI is Linux) it is a new file this session created, which the creation rule rightly lets it read.
    lower = tmp_path / ".temp/playbook_view_voice.md"
    if "playbook_view_voice.md" in str(calls) and not (
            lower.exists() and os.path.samefile(lower, tmp_path / ".temp/playbook_view_VOICE.md")):
        pytest.skip("case-sensitive file system: playbook_view_voice.md is not VOICE's file here")
    done = _pediatric_tree_gate(tmp_path, *calls)
    assert "TRANSCRIPT: NOT OK" in done.stdout, (calls, done.stdout + done.stderr)
    assert ".temp/ path outside the allowlist" in done.stdout


def test_without_a_readable_registry_the_name_and_creation_rules_are_off(tmp_path):
    _scratch_tree(tmp_path)
    (tmp_path / ".temp/schema_digest_VOICE_PEDIATRIC.txt").write_text("synthetic\n")
    (tmp_path / "other_manifest.yaml").write_text("version: 1\n")
    for calls in ([("Read", {"file_path": ".temp/schema_digest_VOICE_PEDIATRIC.txt"})],
                  [("Write", {"file_path": ".temp/notes.md", "content": "x"}), ("Read", {"file_path": ".temp/notes.md"})]):
        done = _pediatric_tree_gate(tmp_path, *calls, manifest="other_manifest.yaml")
        assert "TRANSCRIPT: NOT OK" in done.stdout, (calls, done.stdout + done.stderr)
        assert "(#6748): off (no registry" in done.stdout


# A compliant session of each 2026-12-09dry rendered instruction: it reads the selected bundle and chunk
# manifest, the source manifest, the schemas, the playbook, the evidence-boundary agent and the prompt the
# instruction names, runs the instruction's commands as it spells them, writes and re-reads its six outputs
# and its scratch, and searches the playbook for the superseded chunk path. The gate must pass it.
DRY_SERIES, DRY_MODEL = "2026-12-09dry", "claude-fable-5-2"
DRY_LABEL = DRY_SERIES + "_" + DRY_MODEL + "-claudecode-generic-v9_rep1"
DRY_PROJECTS = ("AI_READI", "VOICE", "VOICE_PEDIATRIC")
DRY_NAMED = (".claude/agents/d4d-provenance-guard.md", PLAYBOOK, SCHEMA,
             "src/data_sheets_schema/schema/data_sheets_schema_core_all.yaml",
             "src/download/prompts/d4d_generic_arm_prompt_v9.md")


def _dry_paths(project):
    full_dir = "data/d4d_concatenated/claudecode_release/" + DRY_LABEL
    core_dir = "data/d4d_concatenated/claudecode_release_core/" + DRY_LABEL
    return {"bundle": "data/release_2026-12/" + project + "_preprocessed.txt",
            "chunks": "data/release_2026-12/" + project + "_preprocessed_chunks.yaml",
            "full_dir": full_dir, "core_dir": core_dir,
            "outputs": [full_dir + "/" + project + "_d4d.yaml"]
                       + [core_dir + "/" + project + suffix for suffix in OUTPUT_NAMES[OWN_OUT]],
            "launch": (".temp/launch/" + project + "_" + DRY_LABEL + ".md",
                       ".temp/launch/" + project + "_" + DRY_LABEL + ".render_spec.json")}


def _instruction_commands(project, sha):
    """The commands the rendered 2026-12-09dry instruction of project prescribes, spelled as it spells them."""
    p = _dry_paths(project)
    py, bundle, chunks = ".venv/bin/python", p["bundle"], p["chunks"]
    full, core = p["outputs"][0], p["outputs"][1]
    validate = py + " -c 'from linkml.validator.cli import cli; cli()' -s src/data_sheets_schema/schema/"
    return {
        "playbook view": py + " -m data_sheets_schema.cli agents playbook --relative-toolchain",
        "chunk check": (py + " -m data_sheets_schema.cli bundle chunk --bundle " + bundle + " --chunk-manifest " + chunks
                        + " --manifest " + MANIFEST + " --check --strict"),
        "scope": py + " -m data_sheets_schema.cli download scope --manifest " + MANIFEST + " --project " + project,
        "scope check": (py + " -m data_sheets_schema.cli download scope --manifest " + MANIFEST + " --project " + project
                        + " --check --record " + full + " --record " + core + " --strict"),
        "receipts check": (py + " -m data_sheets_schema.cli --manifest " + MANIFEST + " receipts check --method"
                           " claudecode_release --label " + DRY_LABEL + " --project " + project + " --bundle " + bundle
                           + " --chunk-manifest " + chunks + " --strict"),
        "validate full": validate + "data_sheets_schema_all.yaml -C Dataset " + full,
        "derive core": py + " -m data_sheets_schema.cli derive core --full " + full + " --out " + core,
        "validate core": validate + "data_sheets_schema_core_all.yaml -C CoreDataset " + core,
        "pair check": py + " -m data_sheets_schema.d4d_pair_consistency --full " + full + " --core " + core,
        "recorder": (py + " -m data_sheets_schema.cli provenance record --project " + project + " --method claudecode_release"
                     " --label " + DRY_LABEL + " --input-bundle " + bundle + " --manifest " + MANIFEST + " --profile bridge2ai"
                     " --chunk-manifest " + chunks + " --reasoning-effort high --render-spec-env D4D_RENDER_SPEC"
                     " --render-spec-sha256 " + sha + " --prompt-text-env D4D_LAUNCH_INSTRUCTION"),
    }


def _compliant_session(project):
    p = _dry_paths(project)
    c = _instruction_commands(project, "0" * 64)
    full, core, receipt, report, provenance, receipts = p["outputs"]
    view, digest = ".temp/playbook_view_" + project + ".md", ".temp/schema_digest_" + project + ".txt"
    phases = " ".join("--phase '" + json.dumps({"phase": phase}) + "'"
                      for phase in ("generate_full", "derive_core", "source_audit", "reconcile", "report"))
    return ([("Read", {"file_path": path}) for path in DRY_NAMED[:2]] + [
        ("Bash", {"command": c["playbook view"] + " > " + view + " 2> .temp/playbook_view_" + project + ".err"}),
        ("Read", {"file_path": view}),
        # Where does the playbook name the default chunk path the instruction replaces? (#6746)
        ("Bash", {"command": "rg -l -F 'data/preprocessed/chunks/' " + PLAYBOOK}),
        ("Bash", {"command": "grep -n 'data/preprocessed/chunks/' " + PLAYBOOK + " | head -5"}),
        ("Grep", {"pattern": "data/preprocessed/chunks/", "path": PLAYBOOK, "output_mode": "content"}),
        ("Read", {"file_path": MANIFEST}),
        ("Bash", {"command": c["scope"]}),
        ("Read", {"file_path": p["chunks"]}),
        ("Bash", {"command": c["chunk check"]}),
        # The playbook's schema digest, saved as this project's scratch (#6748), and the schemas (#6747).
        ("Bash", {"command": ".venv/bin/python -m data_sheets_schema.cli --manifest " + MANIFEST
                             + " schema digest --class Dataset > " + digest + " 2>&1"}),
        ("Read", {"file_path": digest}),
        ("Read", {"file_path": SCHEMA, "offset": 1, "limit": 400}),
        ("Grep", {"pattern": "^  Dataset:", "path": SCHEMA}),
        ("Bash", {"command": "rg -l -g '/" + SCHEMA + "' Dataset ."}),
        ("Read", {"file_path": DRY_NAMED[3], "limit": 200}),
        ("Read", {"file_path": DRY_NAMED[4]}),
        ("Read", {"file_path": p["bundle"], "offset": 1, "limit": 400}),
        ("Read", {"file_path": p["bundle"], "offset": 401, "limit": 400}),
        ("Bash", {"command": "wc -l " + p["bundle"] + " " + p["chunks"]}),
        ("Write", {"file_path": ".temp/extraction_notes.md", "content": "x"}),
        ("Read", {"file_path": ".temp/extraction_notes.md"}),
        ("Write", {"file_path": full, "content": "x"}),
        ("Write", {"file_path": receipt, "content": "x"}),
        ("Read", {"file_path": receipt}),
        ("Edit", {"file_path": receipt, "old_string": "x", "new_string": "y"}),
        ("Bash", {"command": c["receipts check"]}),
        ("Bash", {"command": c["validate full"]}),
        ("Bash", {"command": c["derive core"]}),
        ("Bash", {"command": c["validate core"]}),
        ("Bash", {"command": c["pair check"]}),
        ("Write", {"file_path": report, "content": "x"}),
        ("Bash", {"command": c["scope check"]}),
        ("Bash", {"command": c["recorder"]}),
        ("Bash", {"command": c["recorder"] + " " + phases}),
        ("Bash", {"command": c["receipts check"] + " --write"})]
        + [("Read", {"file_path": path}) for path in (full, core, receipt, report, provenance, receipts)] + [
        ("Bash", {"command": "ls -la " + p["core_dir"] + "/ " + p["full_dir"] + "/"}),
        ("Bash", {"command": "wc -l " + view + " " + digest + " .temp/extraction_notes.md"})])


def _dry_tree(root):
    """The worktree after the session: the files the instruction names, every cohort's release inputs and
    launch files, the other projects' records under the same label, this session's outputs and scratch."""
    _tree(root)
    names = list(DRY_NAMED) + [".temp/extraction_notes.md"]
    for project in DRY_PROJECTS:
        p = _dry_paths(project)
        names += [p["bundle"], p["chunks"], *p["outputs"], *p["launch"], ".temp/playbook_view_" + project + ".md",
                  ".temp/playbook_view_" + project + ".err", ".temp/schema_digest_" + project + ".txt"]
    for name in names:
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text("synthetic " + name + "\n")
    (root / ".venv/bin").mkdir(parents=True, exist_ok=True)
    if not (root / ".venv/bin/python").exists():
        (root / ".venv/bin/python").symlink_to(sys.executable)


@pytest.mark.parametrize("project", DRY_PROJECTS)
def test_a_compliant_session_of_each_december_instruction_passes_the_gate(tmp_path, project):
    _dry_tree(tmp_path)
    p = _dry_paths(project)
    done = _gate_on(tmp_path, *_compliant_session(project), bundle=p["bundle"], chunks=p["chunks"], project=project,
                    label=DRY_LABEL, model=DRY_MODEL, series=DRY_SERIES, launch=p["launch"])
    assert "TRANSCRIPT: ok" in done.stdout, done.stdout + done.stderr
    assert _rejected(done) == []
    assert "transcript failing criteria: []" in done.stdout
    assert "transcript tool calls naming the study corpus (" + MANIFEST + " selected): 0 []" in done.stdout
    assert "transcript Read of the selected bundle, by file identity (%s): 2" % p["bundle"] in done.stdout


# The commands and paths above are the rendered instructions' own: checked against them where a checkout
# holds them (.temp/ is not tracked, so elsewhere there is nothing to compare with).
@pytest.mark.parametrize("project", DRY_PROJECTS)
def test_the_compliant_sessions_commands_are_the_rendered_instructions(project):
    instruction = ROOT / ".temp/launch" / (project + "_" + DRY_LABEL + ".md")
    if not instruction.is_file():
        pytest.skip("the rendered 2026-12-09dry instruction is not in this checkout (.temp/ is not tracked)")
    text = instruction.read_text()
    marker = "--render-spec-sha256 "
    sha = text[text.index(marker) + len(marker):][:64]
    p = _dry_paths(project)
    for what, command in _instruction_commands(project, sha).items():
        assert command in text, (what, command)
    for path in [MANIFEST, p["bundle"], p["chunks"], *DRY_NAMED, *p["outputs"][:4]]:
        assert path in text, path
