"""Issue 6512: real offline API execution and completed-resume term gates.

Only provider deliveries and the small schema/index inputs are synthetic. The
execution, derivation, validators, accounting and provenance readers are real.
"""

from copy import deepcopy
import hashlib
import json
import socket

import pytest
import yaml

from data_sheets_schema import api_runner as api
from data_sheets_schema import term_conformance
from tests.test_download.test_api_runner import FakeClient, FakeMessages
from tests.test_term_conformance_integration import term_authority


pytestmark = pytest.mark.usefixtures("journal_launch_monitor")
GENERATED_PHASES = ["full", "audit", "reconcile_full", "report"]


class TermMessages(FakeMessages):
    """Keep the established wire-aware fake; change only record keywords."""

    def create(self, **kwargs):
        result = super().create(**kwargs)
        result.content[0].text = result.content[0].text.replace(
            "keywords: [a]", "keywords: [EX:missing]")
        return result


def execution_case(tmp_path, monkeypatch):
    policy = term_authority(tmp_path, monkeypatch)
    # Keywords survive the real full-to-core projection. Annotate that field
    # with an invented source so this fixture needs no external ontology.
    for kind, target in (("full", "Dataset"), ("core", "CoreDataset")):
        path = tmp_path / (kind + ".yaml")
        document = yaml.safe_load(path.read_bytes())
        controlled = deepcopy(document["classes"]["Instance"]["attributes"]["term"])
        controlled["multivalued"] = True
        attributes = document["classes"][target]["attributes"]
        attributes.update({name: {"range": "string"} for name in (
            "title", "name", "description", "conforms_to_class", "conforms_to_schema")})
        attributes["keywords"] = controlled
        path.write_text(yaml.safe_dump(document), encoding="utf-8")
    bundle = tmp_path / "bundle.txt"
    bundle.write_text("Synthetic source for an offline term gate.\n", encoding="utf-8")
    spec = api.RunSpec(
        project="TERM_EXECUTION", arm="synthetic offline fixture", method="claudecode_api",
        bundle=bundle, label="2026-12-02_term-execution_rep1", manifest=None,
        profile="neutral", profile_basis="explicit synthetic test authority",
        run_date="2026-12-02", out_dir=tmp_path / "outputs",
        term_conformance_version=1, term_conformance_policy=policy,
    )
    monkeypatch.setattr(socket.socket, "connect", lambda *args, **kwargs: pytest.fail("network forbidden"))
    monkeypatch.setattr(api, "_client", lambda: pytest.fail("a real provider client must not be created"))
    client = FakeClient()
    client.messages = TermMessages()
    return spec, client


execution_case = pytest.fixture(execution_case)


def _assert_term_failure(spec, result):
    assert result["validation_problems"], result
    assert all(problem.get("check") == "term_conformance"
               for problem in result["validation_problems"]), result["validation_problems"]
    validation = result["checks"]["validation"]
    assert validation["passed"] is False
    checked = validation["term_conformance"]
    assert checked["checked"] is True and checked["passed"] is False, checked
    assert checked["status"] == "fail" and checked["counts"]["invalid"] == 2, checked
    for kind, path in (("full", spec.full_path), ("core", spec.core_path)):
        row = checked["records"][kind]
        assert row["counts"]["invalid"] == 1, row
        assert row["inputs"]["record_sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    return checked


def test_execute_persists_invalid_terms_without_term_only_paid_repair(execution_case):
    spec, client = execution_case
    result = api.execute(spec, client=client)
    checked = _assert_term_failure(spec, result)
    assert len(client.messages.calls) == len(GENERATED_PHASES)
    assert [row["phase"] for row in result["usage"]] == GENERATED_PHASES
    record = yaml.safe_load(spec.provenance_path.read_bytes())
    assert record["validation"]["term_conformance"] == checked
    assert record["validation"]["passed"] is False
    assert not record.get("repair") and not record.get("report_regenerated_after_repair")
    assert api._progress_path(spec).is_file(), "failed validation must retain resumable state"


def test_completed_resume_rechecks_terms_instead_of_trusting_old_pass(execution_case):
    spec, client = execution_case
    first = api.execute(spec, client=client)
    actual = _assert_term_failure(spec, first)
    assert [row["phase"] for row in first["usage"]] == GENERATED_PHASES
    # Model an older completed record carrying a passing verdict for different
    # bytes. Artifact/accounting pins remain truthful and unchanged, so the
    # completed-run branch must reach its real term check rather than stop on
    # an unrelated artifact-integrity error. No production gate is patched.
    full = spec.full_path.read_bytes()
    core = spec.core_path.read_bytes()
    snapshots = spec._term_conformance_snapshots
    stale_pass = term_conformance.check_pair(
        full.replace(b"EX:missing", b"EX:known"), core.replace(b"EX:missing", b"EX:known"),
        full_schema=snapshots[0], core_schema=snapshots[1], profile_name=spec.profile,
        vocabulary_raw=spec.term_conformance_vocabulary["raw"].encode("utf-8") or None,
        policy_capture=json.loads(spec._term_policy_capture),
    )
    assert stale_pass["checked"] is True and stale_pass["passed"] is True, stale_pass
    record = yaml.safe_load(spec.provenance_path.read_bytes())
    record["validation"]["term_conformance"] = stale_pass
    record["validation"]["passed"] = True
    record["validation"]["problems"] = []
    spec.provenance_path.write_text(yaml.safe_dump(record, sort_keys=False), encoding="utf-8")
    # A completed run has no remaining phase progress. This is fixture setup
    # for the early completed-resume branch, not a claim the first run passed.
    api._progress_path(spec).unlink()
    before = {path: path.read_bytes() for path in (
        spec.full_path, spec.core_path, spec.report_path, spec.provenance_path)}
    calls_before = len(client.messages.calls)
    resumed = api.execute(spec, client=client)
    assert resumed["already_complete"] is True
    assert resumed["skipped"] == list(api.PHASES)
    assert len(client.messages.calls) == calls_before
    assert _assert_term_failure(spec, resumed) == actual
    assert any("saved term conformance differs" in problem["error"]
               for problem in resumed["validation_problems"])
    assert resumed["usage"] == first["usage"]
    assert {path: path.read_bytes() for path in before} == before
