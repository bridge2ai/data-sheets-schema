"""Offline CLI authority, diagnostics and exclusive-output tests (issue 6512)."""

from copy import deepcopy
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

from click.testing import CliRunner
import pytest

from data_sheets_schema import profiles, term_conformance
from data_sheets_schema.cli import cli
from data_sheets_schema.cli import terms as command
from tests.test_term_conformance import _policy, _raw, _schema_document


def _policy_file(directory, **kwargs):
    directory.mkdir(parents=True, exist_ok=True)
    capture = _policy(**kwargs)
    for row in capture["sources"]:
        (directory / (row["source_id"] + ".json")).write_text(row["raw"], encoding="utf-8")
    path = directory / "policy.json"
    path.write_text(capture["manifest"]["raw"], encoding="utf-8")
    return path, capture["manifest"]["sha256"]


@pytest.fixture
def selected(tmp_path):
    schema = tmp_path / "schema.yaml"
    schema.write_bytes(_raw(_schema_document()))
    policy, sha = _policy_file(tmp_path / "policy")
    full, core = tmp_path / "full.yaml", tmp_path / "core.yaml"
    full.write_bytes(_raw({"instances": [{"data_topic": "GO:0008150"}]}))
    core.write_bytes(_raw({"instances": [{"data_substrate": "EDAM:data_0006"}]}))
    return {"root": tmp_path, "schema": schema, "policy": policy, "sha": sha,
            "full": full, "core": core}


def _args(selected):
    return ["--policy", str(selected["policy"]), "--policy-sha256", selected["sha"],
            "--profile", selected.get("profile", "neutral"),
            "--full-schema", str(selected["schema"]), "--core-schema", str(selected["schema"])]


def _check_args(selected, output):
    return [*_args(selected), "--full", str(selected["full"]), "--core", str(selected["core"]),
            "--output", str(output)]


def test_terms_registered_in_top_level_cli():
    result = CliRunner().invoke(cli, ["terms", "--help"])
    assert result.exit_code == 0, result.output
    assert all(name in result.output for name in ("preflight", "check", "check-spec"))


def test_preflight_reports_authority_readiness_without_record_validation(selected):
    result = CliRunner().invoke(command.terms, ["preflight", *_args(selected)])
    assert result.exit_code == 0, result.output
    report = json.loads(result.output)
    assert report["kind"] == "d4d_term_preflight" and report["version"] == 1
    assert report["ready"] is True and report["record_validation_performed"] is False
    assert report["selection"]["policy_sha256"] == selected["sha"]


@pytest.mark.parametrize("removed", ["--policy", "--policy-sha256", "--profile"])
def test_authority_options_are_explicitly_required(selected, removed):
    args = _args(selected)
    position = args.index(removed)
    del args[position:position + 2]
    result = CliRunner().invoke(command.terms, ["preflight", *args])
    assert result.exit_code == 2
    assert removed in result.output


@pytest.mark.parametrize("policy_kwargs", [{"missing": ("go",)}, {"incomplete": ("go",)}])
def test_preflight_refuses_incomplete_lookup_authority(selected, policy_kwargs):
    selected["policy"], selected["sha"] = _policy_file(selected["root"] / "incomplete", **policy_kwargs)
    output = selected["root"] / "preflight.json"
    result = CliRunner().invoke(command.terms, ["preflight", *_args(selected), "--output", str(output)])
    assert result.exit_code != 0 and "go" in result.output
    assert not output.exists()


def test_wrong_policy_hash_fails_before_writing_report(selected):
    selected["sha"] = "0" * 64
    output = selected["root"] / "wrong-hash.json"
    result = CliRunner().invoke(command.terms, ["check", *_check_args(selected, output)])
    assert result.exit_code != 0 and "hash mismatch" in result.output
    assert not output.exists()


def test_missing_pinned_index_cannot_fall_back(selected):
    (selected["policy"].parent / "go.json").unlink()
    result = CliRunner().invoke(command.terms, ["preflight", *_args(selected)])
    assert result.exit_code != 0 and "go.json" in result.output


def test_check_writes_counted_deterministic_reports(selected):
    first, second = selected["root"] / "one.json", selected["root"] / "two.json"
    for output in (first, second):
        result = CliRunner().invoke(command.terms, ["check", *_check_args(selected, output)])
        assert result.exit_code == 0, result.output
    assert first.read_bytes() == second.read_bytes()
    report = json.loads(first.read_bytes())
    assert report["passed"] is True and report["checked"] is True
    assert report["counts"]["populated"] == report["counts"]["valid"] == 2
    assert report["records"]["full"]["inputs"]["record_sha256"] == hashlib.sha256(
        selected["full"].read_bytes()).hexdigest()


@pytest.mark.parametrize("missing,status,count", [(False, "fail", "invalid"), (True, "unverified", "unverified")])
def test_invalid_and_unverified_checks_keep_the_diagnostic_report(selected, missing, status, count):
    selected["full"].write_bytes(_raw({"instances": [{"data_topic": "GO:9999999"}]}))
    if missing:
        selected["policy"], selected["sha"] = _policy_file(selected["root"] / "missing", missing=("go",))
    output = selected["root"] / "diagnostic.json"
    result = CliRunner().invoke(command.terms, ["check", *_check_args(selected, output)])
    assert result.exit_code == 1
    report = json.loads(output.read_bytes())
    assert report["status"] == status and report["passed"] is False
    assert report["counts"][count] == 1 and report["counts"]["valid"] == 1


def test_missing_profile_pin_is_fatal_for_preflight_and_unverified_for_diagnostics(selected, monkeypatch):
    selected["profile"] = "test_terms"
    absent = selected["root"] / "missing-vocabulary.yaml"
    monkeypatch.setitem(profiles.PROFILES, "test_terms", profiles.Profile("test_terms", vocabulary_pin=absent))
    selected["policy"], selected["sha"] = _policy_file(selected["root"] / "custom", profile="test_terms")
    selected["full"].write_bytes(_raw({"instances": [{"data_topic": "B2AI_TOPIC:1"}]}))
    before = CliRunner().invoke(command.terms, ["preflight", *_args(selected)])
    assert before.exit_code != 0 and "vocabulary" in before.output
    output = selected["root"] / "unavailable.json"
    after = CliRunner().invoke(command.terms, ["check", *_check_args(selected, output)])
    assert after.exit_code == 1
    report = json.loads(output.read_bytes())
    assert report["status"] == "unverified"
    assert report["selection"]["vocabulary"] == {
        "basis": "explicit_profile_pin", "path": str(absent), "available": False, "sha256": None}


def test_vocabulary_override_is_disclosed_and_environment_profile_ignored(selected, monkeypatch):
    override = selected["root"] / "override.yaml"
    override.write_bytes(_raw({"vocabularies": {"B2AI_TOPIC": {"B2AI_TOPIC:1": "Synthetic topic"}}}))
    selected["full"].write_bytes(_raw({"instances": [{"data_topic": "B2AI_TOPIC:1"}]}))
    monkeypatch.setenv("D4D_PROFILE", "an_unknown_ambient_profile")
    monkeypatch.setenv("D4D_MANIFEST", str(selected["root"] / "missing-manifest.yaml"))
    output = selected["root"] / "override.json"
    result = CliRunner().invoke(command.terms, ["check", *_check_args(selected, output), "--vocabulary", str(override)])
    assert result.exit_code == 0, result.output
    report = json.loads(output.read_bytes())
    assert report["selection"]["profile"] == "neutral"
    assert report["selection"]["vocabulary"]["basis"] == "explicit_vocabulary_override"
    assert report["selection"]["vocabulary"]["sha256"] == hashlib.sha256(override.read_bytes()).hexdigest()


@pytest.mark.parametrize("symlink", [False, True])
def test_existing_output_is_refused_without_overwriting(selected, symlink):
    preserved = selected["root"] / "preserved.json"
    preserved.write_bytes(b"previous evidence\n")
    output = selected["root"] / "output.json"
    if symlink:
        output.symlink_to(preserved)
    else:
        output.write_bytes(b"previous evidence\n")
    result = CliRunner().invoke(command.terms, ["check", *_check_args(selected, output)])
    assert result.exit_code != 0 and "already exists" in result.output
    assert preserved.read_bytes() == output.read_bytes() == b"previous evidence\n"


def test_exclusive_write_also_refuses_output_created_during_check(selected, monkeypatch):
    output = selected["root"] / "raced.json"
    original = term_conformance.check_pair

    def race(*args, **kwargs):
        report = original(*args, **kwargs)
        output.write_bytes(b"concurrent evidence\n")
        return report

    monkeypatch.setattr(term_conformance, "check_pair", race)
    result = CliRunner().invoke(command.terms, ["check", *_check_args(selected, output)])
    assert result.exit_code != 0
    assert output.read_bytes() == b"concurrent evidence\n"


def _spec_args(saved, output):
    return ["check-spec", "--render-spec", str(saved), "--project", "SYNTHETIC",
            "--method", "test_terms", "--label", "2026-12-02_terms_rep1", "--output", str(output)]


@pytest.mark.parametrize("recorded", [{}, {"term_conformance_version": 0}, {"term_conformance_version": True}])
def test_check_spec_refuses_legacy_or_coerced_versions_before_restoration(tmp_path, monkeypatch, recorded):
    from data_sheets_schema import api_runner

    def unexpected(*args, **kwargs):
        pytest.fail("historical term-unchecked run was restored for term certification")

    monkeypatch.setattr(api_runner.RunSpec, "from_render_spec", unexpected)
    saved, output = tmp_path / "spec.json", tmp_path / "report.json"
    saved.write_text(json.dumps(recorded), encoding="utf-8")
    result = CliRunner().invoke(command.terms, _spec_args(saved, output))
    assert result.exit_code != 0 and "version" in result.output
    assert not output.exists()


def test_check_spec_refuses_duplicate_json_keys(tmp_path):
    saved, output = tmp_path / "spec.json", tmp_path / "report.json"
    saved.write_bytes(b'{"term_conformance_version":0,"term_conformance_version":1}')
    result = CliRunner().invoke(command.terms, _spec_args(saved, output))
    assert result.exit_code != 0 and "duplicate" in result.output
    assert not output.exists()


def test_check_spec_uses_restored_paths_and_checker_without_authority_overrides(tmp_path, monkeypatch):
    from data_sheets_schema import api_runner

    full, core = tmp_path / "bound-full.yaml", tmp_path / "bound-core.yaml"
    recorded = {"term_conformance_version": 1,
                "agentic_artifact_paths": {"full": str(full), "core": str(core)}}
    spec = SimpleNamespace(full_path=full, core_path=core, render_spec=lambda: deepcopy(recorded))
    seen = []

    def restore(raw, **identity):
        assert raw == recorded
        seen.append(identity)
        return spec

    def check(restored):
        assert restored is spec
        return {"version": 1, "checked": False, "passed": False, "status": "unverified",
                "counts": {"populated": 1, "valid": 0, "invalid": 0, "unverified": 1, "unpopulated": 0}}

    monkeypatch.setattr(api_runner.RunSpec, "from_render_spec", restore)
    monkeypatch.setattr(api_runner, "term_conformance_paths", lambda selected: (selected.full_path, selected.core_path))
    monkeypatch.setattr(api_runner, "term_conformance_check", check)
    saved, output = tmp_path / "spec.json", tmp_path / "report.json"
    saved.write_text(json.dumps(recorded), encoding="utf-8")
    result = CliRunner().invoke(command.terms, _spec_args(saved, output))
    assert result.exit_code == 1
    report = json.loads(output.read_bytes())
    assert report["status"] == "unverified"
    assert report["selection"]["full"] == str(full)
    assert report["selection"]["core"] == str(core)
    assert seen == [{"project": "SYNTHETIC", "method": "test_terms", "label": "2026-12-02_terms_rep1"}]
    refused = CliRunner().invoke(command.terms, [*_spec_args(saved, tmp_path / "other.json"), "--profile", "neutral"])
    assert refused.exit_code == 2 and "No such option" in refused.output


def test_check_spec_refuses_changed_bound_paths_before_check(tmp_path, monkeypatch):
    from data_sheets_schema import api_runner

    recorded = {"term_conformance_version": 1,
                "agentic_artifact_paths": {"full": "bound-full.yaml", "core": "bound-core.yaml"}}
    spec = SimpleNamespace(full_path=Path("other.yaml"), core_path=Path("bound-core.yaml"),
                           render_spec=lambda: deepcopy(recorded))
    monkeypatch.setattr(api_runner.RunSpec, "from_render_spec", lambda *args, **kwargs: spec)
    monkeypatch.setattr(api_runner, "term_conformance_paths", lambda selected: (selected.full_path, selected.core_path))
    monkeypatch.setattr(api_runner, "term_conformance_check", lambda *args: pytest.fail("changed paths checked"))
    saved, output = tmp_path / "spec.json", tmp_path / "report.json"
    saved.write_text(json.dumps(recorded), encoding="utf-8")
    result = CliRunner().invoke(command.terms, _spec_args(saved, output))
    assert result.exit_code != 0 and "artifact bindings" in result.output
    assert not output.exists()


@pytest.mark.parametrize('custom_output', [False, True])
def test_check_spec_restores_real_runspec_and_rejects_changed_retained_policy(selected, monkeypatch, custom_output):
    from data_sheets_schema import api_runner

    monkeypatch.chdir(selected["root"])
    monkeypatch.setattr(api_runner, "FULL_SCHEMA_PATH", str(selected["schema"]))
    monkeypatch.setattr(api_runner, "CORE_SCHEMA_PATH", str(selected["schema"]))
    bundle = selected["root"] / "bundle.txt"
    bundle.write_text("Synthetic local source.\n", encoding="utf-8")
    spec = api_runner.RunSpec(
        project="SYNTHETIC", method="test_terms", arm="synthetic offline fixture",
        label="2026-12-02_terms_rep1", bundle=bundle, manifest=None,
        condition="generic_v9", render_version=1, run_date="2026-12-02",
        runtime="synthetic offline fixture", provider="synthetic",
        out_dir=selected['root'] / 'custom-final' if custom_output else None,
        profile="neutral", profile_basis="explicit test selection",
        term_conformance_version=1,
        term_conformance_policy={"path": str(selected["policy"]), "sha256": selected["sha"]},
    )
    for destination, source in ((spec.full_path, selected["full"]), (spec.core_path, selected["core"])):
        assert destination.resolve().is_relative_to(selected["root"])
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(source.read_bytes())
    saved, output = selected["root"] / "saved-spec.json", selected["root"] / "saved-check.json"
    saved.write_text(api_runner.render_spec_payload(spec), encoding="utf-8")
    result = CliRunner().invoke(command.terms, _spec_args(saved, output))
    assert result.exit_code == 0, result.output
    report = json.loads(output.read_bytes())
    assert report["passed"] is True and report["counts"]["valid"] == 2
    assert report["records"]["full"]["inputs"]["policy_sha256"] == selected["sha"]
    if custom_output:
        # Valid conventional-path decoys cannot replace the selected final pair.
        for destination, source in (
                (spec.output_root / spec.method / spec.label / (spec.project + '_d4d.yaml'), selected['full']),
                (spec.output_root / (spec.method + '_core') / spec.label / (spec.project + '_d4d_core.yaml'), selected['core'])):
            assert destination != spec.full_path and destination != spec.core_path
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(source.read_bytes())
        spec.full_path.write_bytes(_raw({'instances': [{'data_topic': 'GO:9999999'}]}))
        changed = selected['root'] / 'changed-selected-record.json'
        rejected = CliRunner().invoke(command.terms, _spec_args(saved, changed))
        assert rejected.exit_code == 1, rejected.output
        verdict = json.loads(changed.read_bytes())
        assert verdict['counts']['invalid'] == 1
        assert verdict['selection']['full'] == str(spec.full_path)
        assert verdict['records']['full']['inputs']['record_sha256'] == hashlib.sha256(spec.full_path.read_bytes()).hexdigest()
    selected["policy"].write_bytes(selected["policy"].read_bytes() + b" ")
    rejected_output = selected["root"] / "changed-policy.json"
    rejected = CliRunner().invoke(command.terms, _spec_args(saved, rejected_output))
    assert rejected.exit_code != 0 and "hash mismatch" in rejected.output
    assert not rejected_output.exists()


def test_member_of_an_incomplete_index_is_not_a_pass(selected):
    """`check` accepts a policy that never went through the preflight; it must not certify from it."""
    selected["policy"], selected["sha"] = _policy_file(selected["root"] / "incomplete", incomplete=("go",))
    output = selected["root"] / "incomplete.json"
    result = CliRunner().invoke(command.terms, ["check", *_check_args(selected, output)])
    assert result.exit_code != 0
    report = json.loads(output.read_bytes())
    assert report["passed"] is False and report["checked"] is False and report["status"] == "unverified"
    assert report["counts"]["unverified"] == 1 and report["counts"]["valid"] == 1
    assert [row["reason"] for row in report["records"]["full"]["findings"]
            if row["status"] == "unverified"] == ["member_of_incomplete_source"]


def test_a_date_valued_term_still_gets_its_failure_report(selected):
    selected["full"].write_bytes(b"instances:\n  - data_topic: 2026-12-02\n")
    output = selected["root"] / "date.json"
    result = CliRunner().invoke(command.terms, ["check", *_check_args(selected, output)])
    assert result.exit_code != 0
    report = json.loads(output.read_bytes())
    assert report["records"]["full"]["counts"]["invalid"] == 1
    assert {"python_type": "date", "text": "2026-12-02"} in [
        row["value"] for row in report["records"]["full"]["findings"]]
