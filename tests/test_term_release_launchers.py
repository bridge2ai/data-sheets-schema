"""Offline process tests of the unchanged issue-6512 release successor scripts.

The executable fake provider refuses unless explicitly enabled by this fixture.
Policy capture, preflight and the launchers' inline binding checks are real.
Rendering, unrelated legacy gates and final check-spec are explicit stubs: these
tests establish shell admission and receipt requirements, not scientific validity.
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
    """Run original inline Python; stub only named expensive fixture boundaries."""
    sys.path.insert(0, str(Path.cwd() / "src"))
    # Editable namespace setup may preload the package before the fixture's
    # source symlink is selected. No package functions have been imported here.
    sys.modules.pop("data_sheets_schema", None)
    config = json.loads(Path("simulation.json").read_text())
    if arguments[0] == "-":
        sys.argv = arguments
        exec(compile(sys.stdin.read(), "<original-launcher-stdin>", "exec"), {"__name__": "__main__"})
        return 0
    if arguments[0] == "-c":
        code = arguments[1]
        if "from linkml.validator.cli import cli" in code:
            return 0
        if "runs.verify_request" in code:
            print("render gate: match" if "render gate:" in code else "match")
            return 0
        if "runs.validation_status" in code:
            verdict = config.get("record_verdict", "valid")
            print("record verdict:", verdict)
            return 0 if verdict == "valid" else 1
        sys.argv = ["-c", *arguments[2:]]
        exec(compile(code, "<original-launcher-command>", "exec"), {"__name__": "__main__"})
        return 0
    if arguments[0] == "scripts/agentic_observed.py":
        print("{}")
        return 0
    if arguments[:2] != ["-m", "data_sheets_schema.cli"]:
        raise AssertionError(f"unexpected fixture Python command: {arguments!r}")
    argv = arguments[2:]
    if argv[:2] == ["terms", "preflight"]:
        _fixture_log({"event": "preflight"})
        from data_sheets_schema.cli import cli
        cli.main(args=[*argv, "--full-schema", "authority/schema.yaml",
                       "--core-schema", "authority/schema.yaml"], prog_name="d4d")
        return 0
    if argv[:2] == ["prompt", "render"]:
        _fixture_log({"event": "render"})
        spec = {
            "term_conformance_version": config.get("render_version", 1),
            "profile": config.get("render_profile", os.environ["D4D_PROFILE"]),
            "term_conformance_policy": {
                "path": _option(argv, "--term-conformance-policy"),
                "sha256": _option(argv, "--term-conformance-policy-sha256"),
            },
            "fixture_project": _option(argv, "--project"),
            "fixture_method": _option(argv, "--method"),
            "fixture_label": _option(argv, "--label"),
        }
        Path(_option(argv, "--out")).write_text("Synthetic fixture instruction.\n")
        Path(_option(argv, "--render-spec-out")).write_text(json.dumps(spec, sort_keys=True))
        return 0
    if argv[:2] == ["terms", "check-spec"]:
        output = Path(_option(argv, "--output"))
        _fixture_log({"event": "final-check", "output": str(output), "existed": output.exists()})
        if config.get("final_check", "pass") == "no-receipt":
            return 0  # Deliberately dishonest success; the shell must reject it.
        report = {"version": 1, "checked": True,
                  "passed": config.get("final_check", "pass") == "pass",
                  "fixture": "synthetic final-check stub"}
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("x", encoding="utf-8") as stream:
            json.dump(report, stream, sort_keys=True)
        return 0 if report["passed"] else 1
    if "receipts" in argv and "check" in argv:
        print("chunks 1/1 reviewed; slots 1/1 with a receipt")
        return 0
    if argv[:2] == ["runs", "check"]:
        print("1 run(s) checked, 1 subject to the requirement, 0 failing")
        return 0
    if argv[:2] in (["download", "scope"], ["provenance", "annotate-observed"]):
        return 0
    raise AssertionError(f"unexpected fixture d4d command: {argv!r}")


def _provider_dispatch(arguments):
    _fixture_log({"event": "provider", "arguments": arguments})
    if arguments == ["--version"]:
        print("synthetic-provider-fixture")
        return 0
    config = json.loads(Path("simulation.json").read_text())
    if config.get("provider") != "synthetic-success":
        print("fixture provider invocation refused", file=sys.stderr)
        return 91
    assert "-p" in arguments
    spec = json.loads(os.environ["D4D_RENDER_SPEC"])
    project, method, label = (spec["fixture_" + name] for name in ("project", "method", "label"))
    full = Path("data/d4d_concatenated") / method / label / (project + "_d4d.yaml")
    core_dir = Path("data/d4d_concatenated") / (method + "_core") / label
    full.parent.mkdir(parents=True, exist_ok=True)
    core_dir.mkdir(parents=True, exist_ok=True)
    full.write_text("id: example:synthetic\n")
    for suffix in ("_d4d_core.yaml", "_coverage_receipt.yaml", "_provenance.yaml", "_reconciliation.md"):
        (core_dir / (project + suffix)).write_text("synthetic: fixture\n")
    print(json.dumps({"type": "assistant", "message": {
        "model": _option(arguments, "--model"), "content": []}}))
    print(json.dumps({"type": "result", "subtype": "success", "is_error": False,
                      "num_turns": 1, "duration_ms": 1}))
    return 0


if __name__ == "__main__":
    mode, *command = sys.argv[1:]
    raise SystemExit(_python_dispatch(command) if mode == "python" else _provider_dispatch(command))


import pytest
import yaml

from tests.test_term_conformance import _policy, _schema_document


ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "scripts/adhoc/run_release_series_terms_20261202.sh"
ASSEMBLED = ROOT / "scripts/adhoc/check_release_series_terms_assembled_20261202.sh"
SERIES, MODEL, PROJECT = "synthetic-terms", "synthetic-model", "EXAMPLE"
LABEL = SERIES + "_" + MODEL + "-claudecode-generic-v9_rep1"


def simulation(tmp_path):
    root = tmp_path / "worktree"
    (root / "src").mkdir(parents=True)
    (root / "src/data_sheets_schema").symlink_to(ROOT / "src/data_sheets_schema", target_is_directory=True)
    (root / "authority").mkdir()
    (root / "authority/schema.yaml").write_text(yaml.safe_dump(_schema_document()))
    policy = _policy(profile="neutral")
    for row in policy["sources"]:
        (root / "authority" / (row["source_id"] + ".json")).write_text(row["raw"])
    (root / "authority/policy.json").write_text(policy["manifest"]["raw"])
    for relative in ("data/preprocessed/concatenated/EXAMPLE_preprocessed.txt",
                     "data/preprocessed/chunks/EXAMPLE_chunks.yaml"):
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("synthetic fixture\n")
    script = Path(__file__).resolve()
    for relative, mode in ((".venv/bin/python", "python"), ("bin/claude", "provider")):
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("#!/bin/sh\nexec " + shlex.join([sys.executable, "-B", str(script), mode]) + ' "$@"\n')
        path.chmod(0o700)
    (root / "simulation.json").write_text("{}")
    environment = {
        "PATH": str(root / "bin") + os.pathsep + "/usr/bin:/bin",
        "HOME": os.environ["HOME"],
        "LANG": "C", "D4D_SERIES_DEFAULT_LOGIN": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    return root, policy["manifest"]["sha256"], environment


simulation = pytest.fixture(simulation)


def _configure(root, **settings):
    (root / "simulation.json").write_text(json.dumps(settings))


def _events(root):
    path = root / "simulation-events.jsonl"
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def _run(simulation):
    root, digest, environment = simulation
    return subprocess.run(["/bin/bash", str(RUN), str(root), SERIES, MODEL, "high", "1",
                           "neutral", "authority/policy.json", digest, PROJECT],
                          cwd=root, env=environment, text=True, capture_output=True, timeout=60)


def _assemble(simulation, output="assembly-check"):
    root, digest, environment = simulation
    policy = ".temp/launch/term-authority/" + SERIES + "/policy.json"
    return subprocess.run(["/bin/bash", str(ASSEMBLED), str(root), str(root / ".venv/bin/python"),
                           SERIES, MODEL, "1", "neutral", policy, digest, output, PROJECT],
                          cwd=root, env=environment, text=True, capture_output=True, timeout=60)


def test_missing_or_tampered_policy_stops_before_provider(simulation, damage):
    root, _, _ = simulation
    policy = root / "authority/policy.json"
    if damage == "missing":
        policy.unlink()
    else:
        policy.write_text(policy.read_text() + "\n")
    result = _run(simulation)
    assert result.returncode != 0, (result.stdout, result.stderr)
    assert "term authority could not be retained" in result.stderr
    assert not any(row["event"] == "provider" for row in _events(root))


test_missing_or_tampered_policy_stops_before_provider = pytest.mark.parametrize(
    "damage", ["missing", "tampered"])(test_missing_or_tampered_policy_stops_before_provider)


def test_incomplete_index_stops_at_real_preflight_before_provider(simulation):
    root, _, environment = simulation
    capture = _policy(profile="neutral", incomplete=("go",))
    for row in capture["sources"]:
        (root / "authority" / (row["source_id"] + ".json")).write_text(row["raw"])
    (root / "authority/policy.json").write_text(capture["manifest"]["raw"])
    result = _run((root, capture["manifest"]["sha256"], environment))
    assert result.returncode != 0, (result.stdout, result.stderr)
    assert "term authority preflight failed before provider launch" in result.stdout
    assert [row["event"] for row in _events(root)] == ["preflight"]


def test_wrong_rendered_authority_stops_before_provider(simulation, settings):
    root, _, _ = simulation
    _configure(root, **settings)
    result = _run(simulation)
    assert result.returncode != 0, (result.stdout, result.stderr)
    assert "term rendering authority mismatch before provider launch" in result.stdout
    assert not any(row["event"] == "provider" for row in _events(root))
    assert [row["event"] for row in _events(root)] == ["preflight", "render"]


test_wrong_rendered_authority_stops_before_provider = pytest.mark.parametrize(
    "settings", [{"render_version": 0}, {"render_profile": "example-profile"}])(
        test_wrong_rendered_authority_stops_before_provider)


def test_provider_fixture_refuses_by_default(simulation):
    root, _, _ = simulation
    result = _run(simulation)
    assert result.returncode != 0
    invocations = [row for row in _events(root) if row["event"] == "provider" and "-p" in row["arguments"]]
    assert len(invocations) == 1
    assert "DONE gates PASS" not in result.stdout


def test_launch_pass_requires_new_final_term_receipt(simulation, final_check):
    root, _, _ = simulation
    _configure(root, provider="synthetic-success", final_check=final_check)
    result = _run(simulation)
    gate = root / ".temp/launch/gates" / (PROJECT + "_" + LABEL + ".txt")
    receipt = gate.with_suffix(".term_conformance.json")
    check = [row for row in _events(root) if row["event"] == "final-check"]
    assert len(check) == 1 and check[0]["existed"] is False
    if final_check == "pass":
        assert result.returncode == 0, (result.stdout, result.stderr, gate.read_text())
        assert "GATES: PASS" in gate.read_text()
        assert json.loads(receipt.read_text())["passed"] is True
    else:
        assert result.returncode != 0
        assert "GATES: FAIL" in gate.read_text() and "GATES: PASS" not in gate.read_text()
        assert not receipt.exists()


test_launch_pass_requires_new_final_term_receipt = pytest.mark.parametrize(
    "final_check", ["pass", "no-receipt"])(test_launch_pass_requires_new_final_term_receipt)


def test_a_run_whose_record_does_not_read_valid_fails_its_gates(simulation, verdict):
    """A session may edit a datasheet after recording it; the record then says so and the launcher must too."""
    root, _, _ = simulation
    _configure(root, provider="synthetic-success", record_verdict=verdict)
    result = _run(simulation)
    gate = (root / ".temp/launch/gates" / (PROJECT + "_" + LABEL + ".txt")).read_text()
    assert f"record verdict: {verdict}" in gate
    assert (result.returncode == 0) is (verdict == "valid")
    assert ("GATES: PASS" in gate) is (verdict == "valid")


test_a_run_whose_record_does_not_read_valid_fails_its_gates = pytest.mark.parametrize(
    "verdict", ["valid", "invalid", "unverified"])(test_a_run_whose_record_does_not_read_valid_fails_its_gates)


def test_assembly_requires_its_own_fresh_term_receipt(simulation, final_check):
    root, _, _ = simulation
    _configure(root, provider="synthetic-success")
    initial = _run(simulation)
    assert initial.returncode == 0, (initial.stdout, initial.stderr)
    _configure(root, final_check=final_check)
    result = _assemble(simulation)
    receipt = root / "assembly-check" / (PROJECT + "_" + LABEL + ".term_conformance.json")
    checks = [row for row in _events(root) if row["event"] == "final-check"]
    assert len(checks) == 2 and all(row["existed"] is False for row in checks)
    if final_check == "pass":
        assert result.returncode == 0, (result.stdout, result.stderr)
        assert "records checked: 1; failing: 0" in result.stdout
        assert json.loads(receipt.read_text())["passed"] is True
        before = receipt.read_bytes()
        repeated = _assemble(simulation)
        assert repeated.returncode != 0
        assert "term receipt directory already exists" in repeated.stderr
        assert receipt.read_bytes() == before
    else:
        assert result.returncode != 0
        assert "records checked: 1; failing: 1" in result.stdout
        assert not receipt.exists()


test_assembly_requires_its_own_fresh_term_receipt = pytest.mark.parametrize(
    "final_check", ["pass", "no-receipt"])(test_assembly_requires_its_own_fresh_term_receipt)


def _retained_artifacts(root):
    paths = list((root / "data/d4d_concatenated").rglob("*"))
    paths += [root / ".temp/launch/gates" / (PROJECT + "_" + LABEL + suffix)
              for suffix in (".txt", ".term_conformance.json")]
    return {str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in paths if path.is_file()}


def test_prior_pass_is_skipped_only_after_a_fresh_term_recheck(simulation):
    root, _, _ = simulation
    _configure(root, provider="synthetic-success")
    initial = _run(simulation)
    assert initial.returncode == 0, (initial.stdout, initial.stderr)
    retained = _retained_artifacts(root)
    repeated = _run(simulation)
    assert repeated.returncode == 0, (repeated.stdout, repeated.stderr)
    assert "SKIPPED: prior gates PASS; current terms rechecked" in repeated.stdout
    checks = [row for row in _events(root) if row["event"] == "final-check"]
    assert len(checks) == 2 and checks[1]["existed"] is False
    recheck = Path(checks[1]["output"])
    assert ".term_conformance.recheck." in str(recheck.parent)
    assert recheck.name == "report.json"
    assert json.loads((root / recheck).read_text())["passed"] is True
    assert _retained_artifacts(root) == retained
    assert len([row for row in _events(root) if row["event"] == "provider"
                and "-p" in row["arguments"]]) == 1


def test_failed_continuation_recheck_stops_even_when_continue_is_set(simulation):
    root, digest, environment = simulation
    _configure(root, provider="synthetic-success")
    initial = _run(simulation)
    assert initial.returncode == 0, (initial.stdout, initial.stderr)
    retained = _retained_artifacts(root)
    _configure(root, final_check="no-receipt")
    repeated = _run((root, digest, {**environment, "D4D_SERIES_CONTINUE_AFTER_GATE_FAIL": "1"}))
    assert repeated.returncode != 0, (repeated.stdout, repeated.stderr)
    assert "SKIPPED:" not in repeated.stdout
    checks = [row for row in _events(root) if row["event"] == "final-check"]
    assert len(checks) == 2 and checks[1]["existed"] is False
    assert not (root / checks[1]["output"]).exists()
    assert _retained_artifacts(root) == retained
    assert len([row for row in _events(root) if row["event"] == "provider"
                and "-p" in row["arguments"]]) == 1


def test_continuation_rejects_a_spec_with_changed_term_binding(simulation, change):
    root, digest, environment = simulation
    _configure(root, provider="synthetic-success")
    initial = _run(simulation)
    assert initial.returncode == 0, (initial.stdout, initial.stderr)
    retained = _retained_artifacts(root)
    path = root / ".temp/launch" / (PROJECT + "_" + LABEL + ".render_spec.json")
    spec = json.loads(path.read_text())
    if change == "v0":
        spec["term_conformance_version"] = 0
    elif change == "profile":
        spec["profile"] = "example-profile"
    else:
        spec["term_conformance_policy"]["sha256"] = "0" * 64
    path.write_text(json.dumps(spec, sort_keys=True))
    repeated = _run((root, digest, {**environment, "D4D_SERIES_CONTINUE_AFTER_GATE_FAIL": "1"}))
    assert repeated.returncode != 0, (repeated.stdout, repeated.stderr)
    assert "SKIPPED:" not in repeated.stdout
    assert len([row for row in _events(root) if row["event"] == "final-check"]) == 1
    assert _retained_artifacts(root) == retained
    assert len([row for row in _events(root) if row["event"] == "provider"
                and "-p" in row["arguments"]]) == 1


test_continuation_rejects_a_spec_with_changed_term_binding = pytest.mark.parametrize(
    "change", ["v0", "profile", "policy"])(test_continuation_rejects_a_spec_with_changed_term_binding)
