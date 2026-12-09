"""Offline process tests of scripts/adhoc/run_release_series_manifest_20261209.sh.

The driver runs as a real process against a temporary fixture worktree, never the checkout:
the package source is a symlink to this checkout's, the 2026-12 source manifest is copied in
and data/release_2026-12 is symlinked in, so the driver's derivation of each project's bundle
and chunk manifest runs the package's own resolution against the committed release corpus.
The fixture's .venv/bin/python runs the driver's inline Python unchanged. Stubbed, and only
these: 'd4d prompt render' (writes a synthetic instruction and a specification that echoes
the inputs it was given, or a configured mismatch), 'd4d download audit-bundles' and
'd4d bundle chunk --check' (exit codes configurable). Any other d4d command fails the test:
a dry run must not reach the gates. A 'claude' first on PATH records any invocation and
fails, and every test asserts it was never invoked. Nothing here walks data/d4d_concatenated.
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
    if arguments[0] == "-c":
        _fixture_log({"event": "inline-python"})
        sys.argv = ["-c", *arguments[2:]]
        exec(compile(arguments[1], "<driver-inline>", "exec"), {"__name__": "__main__"})
        return 0
    if arguments[:2] != ["-m", "data_sheets_schema.cli"]:
        raise AssertionError(f"unexpected fixture Python command: {arguments!r}")
    argv = arguments[2:]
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
