"""Term results and the commands that rewrite a record's verdict (issue 6512, review of PR 6519).

The question each test answers: can any command sequence leave a run that selected the term
check valid, without a term result that was checked, passed and is about its current bytes?
Offline synthetic authority and records; the recorder, the validators and the API runner are real.
"""

from dataclasses import replace
import json
from pathlib import Path

from click.testing import CliRunner
import pytest
import yaml

from data_sheets_schema import api_runner as api
from data_sheets_schema import runs
from data_sheets_schema.cli import cli
from tests.test_download.test_api_runner import FakeClient, FakeMessages
from tests.test_term_conformance_integration import term_authority
from tests.test_term_conformance_provenance import _record, recorder_case  # noqa: F401

REWRITERS = [("runs", "validate", "--recheck"), ("provenance", "recheck-validation", "--execute")]


def _select(spec, *command):
    return [*command, "--method", spec.method, "--label", spec.label, "--project", spec.project]


def _verdict(spec):
    return yaml.safe_load(spec.provenance_path.read_text(encoding="utf-8")).get("validation") or {}


def _status(spec):
    return runs.validation_status(spec.method, spec.label, spec.project)


def _run(spec, *command):
    from data_sheets_schema.schema_cache import forget
    result = CliRunner().invoke(cli, _select(spec, *command))
    forget(spec.provenance_path)
    return result


def _validated(recorder_case):
    """A recorded run whose terms passed, after the validation the playbook runs next."""
    spec, command, env = recorder_case()
    result, record = _record(spec, command, env)
    assert result.exit_code == 0, result.output
    assert record["validation"]["term_conformance"]["status"] == "pass"
    assert _run(spec, "runs", "validate").exit_code == 0
    return spec, command, env


def test_the_next_step_of_the_playbook_keeps_the_term_result(recorder_case):
    spec, _, _ = _validated(recorder_case)
    verdict = _verdict(spec)
    assert verdict["passed"] is True and verdict["term_conformance"]["status"] == "pass"
    assert _status(spec) == runs.VALID


@pytest.mark.parametrize("command", REWRITERS)
def test_rewriting_a_passing_verdict_keeps_its_term_result(recorder_case, command):
    spec, _, _ = _validated(recorder_case)
    before = _verdict(spec)["term_conformance"]
    assert _run(spec, *command).exit_code == 0
    after = _verdict(spec)
    assert after["passed"] is True and after["term_conformance"] == before
    assert _status(spec) == runs.VALID


@pytest.mark.parametrize("command", REWRITERS)
def test_rewriting_a_failed_verdict_keeps_it_failed(recorder_case, command):
    spec, recorder, env = recorder_case()
    spec.full_path.write_text(spec.full_path.read_text().replace("GO:0008150", "GO:9999999"))
    result, record = _record(spec, recorder, env)
    assert result.exit_code == 1 and record["validation"]["passed"] is False
    outcome = _run(spec, *command)
    after = _verdict(spec)
    assert after["passed"] is False, outcome.output
    assert after["term_conformance"] == record["validation"]["term_conformance"]
    assert [row["check"] for row in after["problems"] if row.get("check")] == ["term_conformance"]
    assert _status(spec) == runs.INVALID


def test_changed_bytes_are_checked_again_where_the_authority_is_at_hand(recorder_case):
    spec, recorder, env = _validated(recorder_case)
    original = spec.full_path.read_bytes()
    spec.full_path.write_bytes(original + b"# an edit after the check\n")
    assert _status(spec) == runs.STALE
    _run(spec, "runs", "validate", "--recheck")          # the edit left the terms valid
    assert _verdict(spec)["passed"] is True and _verdict(spec)["term_conformance"]["status"] == "pass"
    assert _status(spec) == runs.VALID
    spec.full_path.write_text(original.decode("utf-8").replace("GO:0008150", "GO:9999999"), encoding="utf-8")
    assert _status(spec) == runs.STALE
    _run(spec, "runs", "validate", "--recheck")          # this one did not
    assert _verdict(spec)["passed"] is False and _status(spec) == runs.INVALID


def test_changed_bytes_without_the_authority_are_unverified(recorder_case):
    spec, _, _ = _validated(recorder_case)
    spec.full_path.write_bytes(spec.full_path.read_bytes() + b"# an edit after the check\n")
    for path in Path(spec.term_conformance_policy["path"]).parent.glob("*.json"):
        path.unlink()
    _run(spec, "runs", "validate", "--recheck")
    verdict = _verdict(spec)
    assert verdict["passed"] is False and verdict["term_conformance"]["status"] == "unverified"
    assert _status(spec) == runs.INVALID          # a verdict that does not pass, whatever the reason

@pytest.mark.parametrize("damage, expected", [
    (lambda v: v.pop("term_conformance"), runs.UNVERIFIED),
    (lambda v: v["term_conformance"].update(checked=False), runs.UNVERIFIED),
    (lambda v: v["term_conformance"].update(passed=False, status="fail"), runs.INVALID),
    (lambda v: v["term_conformance"]["records"]["core"]["inputs"].update(record_sha256="0" * 64), runs.STALE),
])
def test_a_version_1_record_is_not_valid_without_a_passing_result_about_its_bytes(recorder_case, damage, expected):
    from data_sheets_schema.schema_cache import forget
    spec, _, _ = _validated(recorder_case)
    record = yaml.safe_load(spec.provenance_path.read_text(encoding="utf-8"))
    assert record["validation"]["passed"] is True
    damage(record["validation"])
    spec.provenance_path.write_text(yaml.safe_dump(record, sort_keys=False), encoding="utf-8")
    forget(spec.provenance_path)
    assert _status(spec) == expected


def test_a_version_0_run_is_judged_on_the_structure_alone(recorder_case):
    spec, recorder, env = recorder_case(version=0)
    assert _record(spec, recorder, env)[0].exit_code == 0
    for command in (("runs", "validate"), *REWRITERS):
        assert _run(spec, *command).exit_code == 0
        assert "term_conformance" not in _verdict(spec) and _status(spec) == runs.VALID


def test_a_removed_index_leaves_a_failed_attempt_on_record(recorder_case):
    spec, recorder, env = recorder_case()
    (Path(spec.term_conformance_policy["path"]).parent / "go.json").unlink()
    result, record = _record(spec, recorder, env)
    assert result.exit_code == 1 and "failed-attempt provenance written" in result.output
    verdict = record["validation"]
    assert verdict["passed"] is False and verdict["term_conformance"]["status"] == "unverified"
    assert "go.json" in verdict["term_conformance"]["reason"]


def test_the_render_gate_needs_neither_the_authority_nor_the_schema_of_the_run(recorder_case):
    spec, _, _ = _validated(recorder_case)
    where = (spec.method, spec.label, spec.project)
    assert runs.verify_request(*where)[0] == "match"
    authority = Path(spec.term_conformance_policy["path"]).parent
    schema = authority / "synthetic-schema.yaml"
    schema.write_text(schema.read_text() + "# a later release\n")
    for path in authority.glob("*.json"):
        path.unlink()
    assert runs.verify_request(*where)[0] == "match"


def test_version_1_needs_a_recorder_line_that_carries_the_specification(recorder_case):
    spec, _, _ = recorder_case()
    with pytest.raises(ValueError, match="requires the complete recorder line"):
        replace(spec, complete_recorder_line=False, prompt_text_env=False)


class TermMessages(FakeMessages):
    def create(self, **kwargs):
        result = super().create(**kwargs)
        result.content[0].text = result.content[0].text.replace("keywords: [a]", "keywords: [EX:known]")
        return result


def _passing_api_run(tmp_path, monkeypatch):
    from tests.test_term_conformance_api_execution import execution_case as case
    spec, _ = case.__wrapped__(tmp_path, monkeypatch)
    client = FakeClient()
    client.messages = TermMessages()
    monkeypatch.chdir(tmp_path)              # the corpus commands read records below the working directory
    spec = replace(spec, out_dir=None, term_conformance_artifacts=None)
    first = api.execute(spec, client=client)
    assert not first["validation_problems"], first["validation_problems"]
    return spec, client


@pytest.mark.usefixtures("journal_launch_monitor")
def test_a_completed_api_run_still_resumes_clean_after_its_verdict_is_rewritten(tmp_path, monkeypatch):
    spec, client = _passing_api_run(tmp_path, monkeypatch)
    before = _verdict(spec)["term_conformance"]
    assert _run(spec, "runs", "validate", "--recheck").exit_code == 0
    assert _verdict(spec)["term_conformance"] == before and _status(spec) == runs.VALID
    again = api.execute(replace(spec), client=client)
    assert again["already_complete"] is True and not again["validation_problems"], again["validation_problems"]


@pytest.mark.usefixtures("journal_launch_monitor")
def test_an_api_run_gets_its_term_result_back_after_an_edit_is_undone(tmp_path, monkeypatch):
    spec, client = _passing_api_run(tmp_path, monkeypatch)
    original = spec.full_path.read_bytes()
    spec.full_path.write_bytes(original + b"# edited by hand\n")
    assert _run(spec, "runs", "validate", "--recheck").exit_code == 0
    assert _verdict(spec)["term_conformance"]["status"] == "pass"          # checked again on the edited bytes
    spec.full_path.write_bytes(original)
    assert _run(spec, "runs", "validate", "--recheck").exit_code == 0
    assert _status(spec) == runs.VALID
    again = api.execute(replace(spec), client=client)
    assert again["already_complete"] is True and not again["validation_problems"], again["validation_problems"]

def _copied_into_the_corpus(recorder_case, tmp_path):
    """A run recorded with a folder of its own, then copied to where the corpus commands look."""
    spec, command, env = recorder_case(out_dir=tmp_path / "custom")
    result, _ = _record(spec, command, env)
    assert result.exit_code == 0, result.output
    places = {name: spec.output_root / directory / spec.label / (spec.project + suffix) for name, directory, suffix in (
        ("full", spec.method, "_d4d.yaml"), ("core", spec.method + "_core", "_d4d_core.yaml"),
        ("provenance", spec.method + "_core", "_provenance.yaml"), ("report", spec.method + "_core", "_reconciliation.md"))}
    sources = {"full": spec.full_path, "core": spec.core_path, "provenance": spec.provenance_path,
               "report": spec.report_path}
    for name, destination in places.items():
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(sources[name].read_bytes())
    return spec, places


@pytest.mark.parametrize("command", REWRITERS)
def test_a_copied_run_is_judged_with_the_run_it_came_from(recorder_case, tmp_path, command):
    spec, places = _copied_into_the_corpus(recorder_case, tmp_path)
    assert _run(spec, *command).exit_code == 0
    copied = yaml.safe_load(places["provenance"].read_text(encoding="utf-8"))["validation"]
    assert copied["passed"] is True and _status(spec) == runs.VALID
    # The run's own file is edited: the term result no longer describes the output it selected.
    spec.full_path.write_text(spec.full_path.read_text().replace("GO:0008150", "GO:9999999"))
    assert _status(spec) == runs.STALE
    _run(spec, *command)
    after = yaml.safe_load(places["provenance"].read_text(encoding="utf-8"))["validation"]
    assert after["passed"] is False and after["term_conformance"]["status"] == "unverified"
    assert _status(spec) != runs.VALID


def test_a_copied_run_whose_original_is_gone_is_not_valid(recorder_case, tmp_path):
    spec, places = _copied_into_the_corpus(recorder_case, tmp_path)
    _run(spec, "runs", "validate", "--recheck")
    assert _status(spec) == runs.VALID
    spec.full_path.unlink()
    assert _status(spec) == runs.UNVERIFIED


def test_a_bare_recorder_line_cannot_replace_a_record_that_selected_the_check(recorder_case):
    spec, recorder, env = recorder_case()
    spec.full_path.write_text(spec.full_path.read_text().replace("GO:0008150", "GO:9999999"))
    result, before = _record(spec, recorder, env)
    assert result.exit_code == 1
    bare = [argument for argument in recorder]
    for flag in ("--render-spec-env", "--render-spec-sha256", "--prompt-text-env"):
        at = bare.index(flag)
        del bare[at:at + 2]
    sent = str(Path(env["D4D_LAUNCH_INSTRUCTION"]))
    refused = CliRunner().invoke(cli, [*bare, "--prompt-text", sent])
    assert refused.exit_code != 0 and "selected the term check" in refused.output
    after = yaml.safe_load(spec.provenance_path.read_text(encoding="utf-8"))
    assert after["validation"] == before["validation"] and _status(spec) == runs.INVALID


def test_the_failed_term_result_is_named_among_the_problems(recorder_case):
    spec, recorder, env = recorder_case()
    spec.full_path.write_text(spec.full_path.read_text().replace("GO:0008150", "GO:9999999"))
    _, record = _record(spec, recorder, env)
    assert [row["check"] for row in record["validation"]["problems"]] == ["term_conformance"]
    assert record["validation"]["passed"] is False


def test_a_terms_check_that_passes_again_lifts_only_its_own_failure(recorder_case):
    spec, recorder, env = recorder_case()
    index = Path(spec.term_conformance_policy["path"]).parent / "go.json"
    kept = index.read_bytes()
    index.unlink()
    result, record = _record(spec, recorder, env)
    assert result.exit_code == 1 and record["validation"]["passed"] is False
    index.write_bytes(kept)
    result, record = _record(spec, recorder, env)
    assert result.exit_code == 0 and "problems" not in record["validation"]
    assert record["validation"]["term_conformance"]["status"] == "pass"


def test_an_unreadable_artifacts_entry_does_not_crash_the_status(recorder_case):
    from data_sheets_schema.schema_cache import forget
    spec, _, _ = _validated(recorder_case)
    record = yaml.safe_load(spec.provenance_path.read_text(encoding="utf-8"))
    record["validation"]["artifacts"] = {"full": "a path, not an entry"}
    spec.provenance_path.write_text(yaml.safe_dump(record, sort_keys=False), encoding="utf-8")
    forget(spec.provenance_path)
    assert _status(spec) != runs.VALID


@pytest.mark.parametrize("runtime", ["Gemini CLI", "Claude  Code", "claude code"])
def test_version_1_is_refused_on_a_runtime_the_code_does_not_know(recorder_case, runtime):
    spec, _, _ = recorder_case()
    with pytest.raises(ValueError, match="requires the complete recorder line"):
        replace(spec, runtime=runtime, complete_recorder_line=False, prompt_text_env=False)


def test_rendering_for_the_api_runtime_is_refused_with_version_1(recorder_case, tmp_path):
    """`prompt render` prints a recorder line for an API runtime name too; it cannot carry the selection."""
    spec, _, _ = recorder_case()
    arguments = ["prompt", "render", "--project", spec.project, "--label", "api_like", "--condition", "generic_v9",
                 "--method", spec.method, "--runtime", "Claude API (direct)", "--bundle", str(spec.bundle),
                 "--manifest", str(spec.manifest), "--chunk-manifest", str(spec.chunk_manifest)]
    version_0 = CliRunner().invoke(cli, [*arguments, "--out", str(tmp_path / "v0.md")])
    assert version_0.exit_code == 0, version_0.output
    version_1 = CliRunner().invoke(cli, [*arguments, "--term-conformance-version", "1",
        "--term-conformance-policy", spec.term_conformance_policy["path"],
        "--term-conformance-policy-sha256", spec.term_conformance_policy["sha256"],
        "--out", str(tmp_path / "v1.md")])
    assert version_1.exit_code != 0 and "carries the specification" in version_1.output
    assert not (tmp_path / "v1.md").exists()


def test_findings_survive_a_recheck_without_the_authority(recorder_case):
    """The files are unchanged and nothing can check them again: what was found about them stands."""
    spec, recorder, env = recorder_case()
    # One invalid and one unverifiable term: the run is judged as unverified, and its report names the first.
    spec.full_path.write_text(spec.full_path.read_text().replace("GO:0008150", "GO:9999999")
                              .replace("EDAM:data_0006", "EXREG_SUBSTRATE:9"))
    result, record = _record(spec, recorder, env)
    assert result.exit_code == 1
    before = record["validation"]["term_conformance"]
    assert before["counts"]["invalid"] == 1 and before["counts"]["unverified"] == 1
    for path in Path(spec.term_conformance_policy["path"]).parent.glob("*.json"):
        path.unlink()
    _run(spec, "runs", "validate", "--recheck")
    after = _verdict(spec)
    assert after["passed"] is False and after["term_conformance"] == before


def test_a_copied_run_is_not_judged_by_its_original_alone(recorder_case, tmp_path):
    """A copied record lists the original files; the edited copy beside it is not what was checked."""
    spec, places = _copied_into_the_corpus(recorder_case, tmp_path)
    places["full"].write_text(places["full"].read_text().replace("GO:0008150", "GO:9999999"))
    assert runs.term_state(spec.method, spec.label, spec.project) == "stale"
    assert _status(spec) != runs.VALID


def test_telemetry_does_not_call_a_run_valid_before_its_structure_is_checked(recorder_case):
    from data_sheets_schema.run_telemetry import run_telemetry
    spec, recorder, env = recorder_case()
    result, _ = _record(spec, recorder, env)
    assert result.exit_code == 0
    report = run_telemetry(spec.core_path.parent, spec.project)
    states = {str(value) for value in (report or {}).values() if value in ("valid", "invalid", "unchecked")}
    assert "valid" not in states, report


def test_telemetry_does_not_call_an_edited_run_valid(recorder_case):
    """The verdict on record is about the files it was reached on; an edit after it is not covered."""
    from data_sheets_schema.run_telemetry import run_telemetry
    spec, _, _ = _validated(recorder_case)
    before = run_telemetry(spec.core_path.parent, spec.project)
    spec.full_path.write_text(spec.full_path.read_text().replace("GO:0008150", "GO:9999999"))
    after = run_telemetry(spec.core_path.parent, spec.project)
    states = lambda report: {value for value in report.values() if value in ("valid", "invalid", "unchecked")}
    assert "valid" in states(before) and "valid" not in states(after), (before, after)
