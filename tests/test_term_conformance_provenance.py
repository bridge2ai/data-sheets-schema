"""Registered recorder term gates preserve evidence and refuse false success.

Offline synthetic authority and final records; no model or native child calls.
The real registered RunSpec restoration, recorder and term checker are exercised.
"""

import hashlib
import json
from pathlib import Path
import tempfile

from click.testing import CliRunner
import pytest
import yaml

from data_sheets_schema import api_runner
from data_sheets_schema.cli import cli
from tests.test_complete_recorder_line import (
    PHASE_FLAGS, _launcher_env, _outputs, _recorder_argv, _specs,
)
from tests.test_term_conformance import _policy, _schema_document


def _recorder_factory(project_tree, monkeypatch):
    root, _, _ = project_tree
    authority = root / "term-authority"
    authority.mkdir()
    schema = authority / "synthetic-schema.yaml"
    document = _schema_document()
    # The shared recorder fixture writes these ordinary fields as well as
    # the controlled instances. Keep the synthetic schema faithful to it;
    # unknown-slot refusals remain the real checker's responsibility.
    for target in ("Dataset", "CoreDataset"):
        document["classes"][target]["attributes"].update({"id": {}, "title": {}})
    schema.write_text(yaml.safe_dump(document))
    monkeypatch.setattr(api_runner, "FULL_SCHEMA_PATH", str(schema))
    monkeypatch.setattr(api_runner, "CORE_SCHEMA_PATH", str(schema))
    capture = _policy(profile="neutral")
    for row in capture["sources"]:
        (authority / (row["source_id"] + ".json")).write_text(row["raw"])
    policy = authority / "policy.json"
    policy.write_text(capture["manifest"]["raw"])

    def make(version=1, out_dir=None):
        kwargs = ({"term_conformance_version": 1,
                   "term_conformance_policy": str(policy),
                   "term_conformance_policy_sha256": capture["manifest"]["sha256"]}
                  if version else {})
        if out_dir is not None:
            kwargs["out_dir"] = out_dir
        _, _, spec = _specs(project_tree, monkeypatch, **kwargs)
        sent = _outputs(spec, root)
        for path in (spec.full_path, spec.core_path):
            path.write_text(path.read_text() + yaml.safe_dump({"instances": [{
                "data_topic": "GO:0008150", "data_substrate": "EDAM:data_0006",
            }]}))
        command = _recorder_argv(spec.instruction) + PHASE_FLAGS
        env = _launcher_env(spec, sent)
        return spec, command, env

    return make


def recorder_case(monkeypatch):
    # Recorder integration needs a caller outside the checkout. pytest's
    # basetemp may be inside .temp, where the real root guard must refuse it.
    # Only disposable synthetic test files use the system temporary directory.
    original_cwd = Path.cwd()
    with tempfile.TemporaryDirectory(prefix="d4d-term-recorder-") as directory:
        from data_sheets_schema.resources import checkout_at
        root = Path(directory)
        assert checkout_at(root) is None, "recorder fixture needs a temporary directory outside a checkout"
        manifest = root / "data/preprocessed/source_manifest.yaml"
        manifest.parent.mkdir(parents=True)
        manifest.write_text(yaml.safe_dump({"profile": "neutral", "projects": {
            "CLINICAL_X": {"sources": []}}}))
        bundle = root / "data/preprocessed/concatenated/CLINICAL_X_preprocessed.txt"
        bundle.parent.mkdir(parents=True)
        bundle.write_text("FILE: overview.txt\nA synthetic clinical dataset.\n" * 20)
        monkeypatch.delenv("D4D_MANIFEST", raising=False)
        monkeypatch.delenv("D4D_PROFILE", raising=False)
        try:
            yield _recorder_factory((root, manifest, bundle), monkeypatch)
        finally:
            monkeypatch.chdir(original_cwd)


recorder_case = pytest.fixture(recorder_case)


def _record(spec, command, env):
    result = CliRunner().invoke(cli, command, env=env)
    assert spec.provenance_path.is_file(), (result.output, result.exception)
    return result, yaml.safe_load(spec.provenance_path.read_text())


def _seed_validation(spec, record):
    validation = {
        "passed": True,
        "recorded_by": "synthetic prior validation",
        "artifacts": {
            kind: {"path": str(path.resolve()), "md5": hashlib.md5(path.read_bytes()).hexdigest()}
            for kind, path in (("full", spec.full_path), ("core", spec.core_path))
        },
    }
    record["validation"] = validation
    spec.provenance_path.write_text(yaml.safe_dump(record, sort_keys=False))
    return validation


def test_registered_term_success_records_real_both_artifact_result(recorder_case):
    spec, command, env = recorder_case()
    result, record = _record(spec, command, env)
    assert result.exit_code == 0, (result.output, result.exception, record.get("validation"))
    assert record["prompts"]["request"]["spec"] == spec.render_spec()
    assert json.loads(env["D4D_RENDER_SPEC"])["term_conformance_policy"] == spec.term_conformance_policy
    check = record["validation"]["term_conformance"]
    assert check["checked"] is True and check["passed"] is True, check
    assert check["status"] == "pass"
    assert check["counts"]["valid"] == 4
    assert check["counts"]["invalid"] == check["counts"]["unverified"] == 0
    assert set(check["records"]) == {"full", "core"}
    assert all(row["counts"]["valid"] == 2 for row in check["records"].values())
    assert "passed" not in record["validation"]  # term success alone is not schema validation


def test_rejected_term_writes_failure_evidence_without_success(recorder_case):
    spec, command, env = recorder_case()
    spec.full_path.write_text(spec.full_path.read_text().replace("GO:0008150", "GO:9999999"))
    result, record = _record(spec, command, env)
    assert result.exit_code == 1, (result.output, result.exception)
    assert "failed-attempt provenance written" in result.output
    assert "✓ " not in result.output
    assert record["validation"]["passed"] is False
    check = record["validation"]["term_conformance"]
    assert check["checked"] is True and check["passed"] is False, check
    assert check["status"] == "fail"
    assert check["counts"]["invalid"] == 1
    assert check["records"]["full"]["passed"] is False
    assert check["records"]["core"]["passed"] is True, check["records"]["core"]
    assert record["prompts"]["request"]["spec"] == spec.render_spec()


def test_custom_output_terms_cannot_be_replaced_by_valid_conventional_decoys(recorder_case, tmp_path):
    spec, command, env = recorder_case(out_dir=tmp_path / "selected-output")
    selected = (spec.full_path, spec.core_path)
    decoys = (
        spec.output_root / spec.method / spec.label / (spec.project + "_d4d.yaml"),
        spec.output_root / (spec.method + "_core") / spec.label / (spec.project + "_d4d_core.yaml"),
    )
    for decoy, actual in zip(decoys, selected):
        assert decoy.resolve() != actual.resolve()
        decoy.parent.mkdir(parents=True, exist_ok=True)
        decoy.write_bytes(actual.read_bytes())
    before_decoys = [path.read_bytes() for path in decoys]
    spec.full_path.write_text(spec.full_path.read_text().replace("GO:0008150", "GO:9999999"))
    spec.core_path.write_text(spec.core_path.read_text().replace("EDAM:data_0006", "EDAM:format_1915"))
    result, record = _record(spec, command, env)
    check = record["validation"]["term_conformance"]
    assert result.exit_code == 1, (result.output, result.exception, check)
    assert "failed-attempt provenance written" in result.output and "✓ " not in result.output
    assert record["validation"]["passed"] is False
    assert check["records"]["full"]["counts"]["invalid"] == 1, check
    assert check["records"]["core"]["passed"] is True, check
    for kind, actual in zip(("full", "core"), selected):
        assert check["records"][kind]["inputs"]["record_sha256"] == hashlib.sha256(actual.read_bytes()).hexdigest()
        assert Path(record["outputs"][kind]["path"]).resolve() == actual.resolve()
    saved = record["prompts"]["request"]["spec"]
    assert saved["term_conformance_artifacts"] == {"full": str(selected[0]), "core": str(selected[1])}
    assert saved == json.loads(env["D4D_RENDER_SPEC"])
    assert [path.read_bytes() for path in decoys] == before_decoys


def test_unavailable_term_check_is_recorded_as_unverified(recorder_case, monkeypatch):
    spec, command, env = recorder_case()
    restored = []

    def unavailable(registered):
        restored.append(registered)
        raise OSError("synthetic authority became unavailable after restoration")

    monkeypatch.setattr(api_runner, "term_conformance_check", unavailable)
    result, record = _record(spec, command, env)
    assert result.exit_code == 1, (result.output, result.exception)
    assert len(restored) == 1 and restored[0] is not spec
    assert restored[0].render_spec() == spec.render_spec()
    check = record["validation"]["term_conformance"]
    assert check == {"version": 1, "checked": False, "passed": False,
                     "status": "unverified",
                     "reason": "synthetic authority became unavailable after restoration"}
    assert record["validation"]["passed"] is False
    assert "failed-attempt provenance written" in result.output
    assert "✓ " not in result.output


def test_absent_term_result_cannot_report_success(recorder_case, monkeypatch):
    spec, command, env = recorder_case()
    monkeypatch.setattr(api_runner, "term_conformance_check", lambda registered: None)
    result, record = _record(spec, command, env)
    assert result.exit_code == 1, (result.output, result.exception)
    assert record["validation"]["term_conformance"]["status"] == "unverified"
    assert record["validation"]["passed"] is False
    assert "✓ " not in result.output


def test_term_pass_preserves_an_unchanged_prior_validation(recorder_case):
    spec, command, env = recorder_case()
    initial, record = _record(spec, command, env)
    assert initial.exit_code == 0, (initial.output, initial.exception, record.get("validation"))
    previous = _seed_validation(spec, record)
    result, record = _record(spec, command, env)
    assert result.exit_code == 0, (result.output, result.exception, record.get("validation"))
    assert "carried forward" in result.output
    assert {key: record["validation"][key] for key in previous} == previous
    assert record["validation"]["term_conformance"]["passed"] is True


def test_term_failure_overrides_a_carried_general_pass(recorder_case):
    spec, command, env = recorder_case()
    spec.full_path.write_text(spec.full_path.read_text().replace("GO:0008150", "GO:9999999"))
    initial, record = _record(spec, command, env)
    assert initial.exit_code == 1, (initial.output, initial.exception)
    previous = _seed_validation(spec, record)
    result, record = _record(spec, command, env)
    assert result.exit_code == 1, (result.output, result.exception)
    assert record["validation"]["artifacts"] == previous["artifacts"]
    assert record["validation"]["passed"] is False
    assert record["validation"]["term_conformance"]["status"] == "fail"
    assert "✓ " not in result.output


def test_v0_never_calls_term_check_and_preserves_prior_validation(recorder_case, monkeypatch):
    spec, command, env = recorder_case(version=0)
    rendered = spec.render_spec()
    instruction = spec.instruction
    assert not any(key.startswith("term_conformance_") for key in rendered)

    def unexpected(registered):
        pytest.fail("v0 recorder called the opt-in term checker")

    monkeypatch.setattr(api_runner, "term_conformance_check", unexpected)
    initial, record = _record(spec, command, env)
    assert initial.exit_code == 0, (initial.output, initial.exception)
    assert "term_conformance" not in record.get("validation", {})
    previous = _seed_validation(spec, record)
    result, record = _record(spec, command, env)
    assert result.exit_code == 0, (result.output, result.exception)
    assert record["validation"] == previous
    assert "carried forward" in result.output
    assert spec.render_spec() == rendered and spec.instruction == instruction
    assert record["prompts"]["request"]["spec"] == rendered
