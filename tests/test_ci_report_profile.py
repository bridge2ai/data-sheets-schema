"""Check the small report-only CI exception against real Git trees and workflow steps."""

import json
import os
from pathlib import Path
import subprocess

import pytest
import yaml

from utils.ci_report_profile import REPORT, report_only

ROOT = Path(__file__).resolve().parents[1]


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def commit():
    git("add", "-A")
    git("-c", "commit.gpgsign=false", "commit", "-qm", "Fixture")
    return git("rev-parse", "HEAD")


@pytest.fixture
def history(tmp_path, monkeypatch):
    repo = tmp_path / "repository"
    repo.mkdir()
    monkeypatch.chdir(repo)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    for role in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{role}_NAME", "Fixture")
        monkeypatch.setenv(f"GIT_{role}_EMAIL", "")
    git("init", "-q", "-b", "base")
    Path("source.py").write_text("value = 1\n")
    base = commit()
    report = Path(REPORT)
    report.parent.mkdir(parents=True)
    report.write_text("# Report\n")
    head = commit()
    return base, head, report


def test_add_and_edit_only_the_report(history):
    base, head, report = history
    assert report_only(base, head)
    report.write_text("# Updated report\n")
    assert report_only(head, commit())


def test_compare_against_the_actual_stacked_base_and_its_merge_base(history):
    base, head, report = history
    Path("source.py").write_text("value = 2\n")
    stack_base = commit()
    git("switch", "-qc", "stack")
    report.write_text("# Updated report\n")
    stack_head = commit()
    git("switch", "-q", "base")
    Path("base-only.txt").write_text("New upstream text\n")
    advanced_base = commit()
    assert report_only(stack_base, stack_head)
    assert report_only(advanced_base, stack_head)
    assert not report_only(base, stack_head)
    assert not report_only(head, head)


@pytest.mark.parametrize("content", [b"\n \t\n", b"\xff\n", b"# text\0\n", b"# text \n", b"# text\n\n"])
def test_unusable_report_falls_back_to_full(history, content):
    _, head, report = history
    report.write_bytes(content)
    assert not report_only(head, commit())


@pytest.mark.parametrize("mutation", ["delete", "rename", "executable", "symlink", "mixed", "unknown", "newline"])
def test_other_changes_fall_back_to_full(history, mutation):
    _, head, report = history
    if mutation == "delete":
        report.unlink()
    elif mutation == "rename":
        report.rename(report.with_name("other.md"))
    elif mutation == "executable":
        report.chmod(0o755)
    elif mutation == "symlink":
        report.unlink()
        report.symlink_to("../../source.py")
    elif mutation == "mixed":
        report.write_text("# Revised report\n")
        Path("source.py").write_text("value = 2\n")
    elif mutation == "unknown":
        Path("notes/test_report.py").write_text("def test_a(): pass\n")
    else:
        report.with_name("README.md\nextra").write_text("text\n")
    assert not report_only(head, commit())


def test_invalid_missing_or_unrelated_objects_fall_back_to_full(history):
    base, head, _ = history
    assert not report_only("base", head)
    assert not report_only(base, "1" * 40)
    assert not report_only(git("rev-parse", head + "^{tree}"), head)
    git("switch", "-q", "--orphan", "other")
    Path("unrelated").touch()
    assert not report_only(commit(), head)


def test_pr_uses_classifier_from_immutable_base_and_defaults_to_full(history, tmp_path):
    base, head, report = history
    workflow = yaml.safe_load((ROOT / ".github/workflows/main.yaml").read_text())
    job = workflow["jobs"]["ci-profile"]
    checkout, classify, validate = job["steps"]
    assert job["permissions"] == {"contents": "read"}
    assert job["outputs"]["profile"] == "${{ steps.classify.outputs.profile }}"
    assert checkout["with"]["fetch-depth"] == 0
    assert classify["env"] == {"BASE_SHA": "${{ github.event.pull_request.base.sha }}",
                               "HEAD_SHA": "${{ github.event.pull_request.head.sha }}"}
    assert validate["if"] == "steps.classify.outputs.profile == 'report'"
    assert validate["env"] == classify["env"]

    def check(base_sha, head_sha):
        output = tmp_path / "step-output"
        output.write_text("")
        env = dict(os.environ, RUNNER_TEMP=str(tmp_path), GITHUB_OUTPUT=str(output),
                   BASE_SHA=base_sha, HEAD_SHA=head_sha)
        subprocess.run(["bash", "-eo", "pipefail", "-c", classify["run"]], env=env, check=True)
        return output.read_text().strip()

    # The PR introducing the router must take full CI on its old base.
    assert check(base, head) == "profile=full"
    helper = Path("utils/ci_report_profile.py")
    helper.parent.mkdir()
    helper.write_bytes((ROOT / helper).read_bytes())
    with_classifier = commit()
    report.write_text("# Valid report\n")
    assert check(with_classifier, commit()) == "profile=report"
    # A changed head classifier must never be executed to decide its own scope.
    helper.write_text("print('report')\n")
    assert check(with_classifier, commit()) == "profile=full"
    # An absent or symbolic base must never select code from the index or head.
    for unusable in ("", "HEAD", "f" * 40, git("rev-parse", with_classifier + "^{tree}")):
        assert check(unusable, head) == "profile=full"
        assert check(with_classifier, unusable) == "profile=full"


@pytest.mark.parametrize("changed_files", [None, 0, 1, -3, True, False, "2", "10", 1.5, 2.5, [], {}, 2, 12])
@pytest.mark.parametrize("result,profile", [
    ("success", "full"), ("success", ""), ("success", "report"),
    ("skipped", ""), ("skipped", "full"), ("failure", "full"), ("cancelled", ""),
])
def test_pr_aggregate_requires_the_applicable_routing_outcome(changed_files, result, profile):
    mixed = type(changed_files) is int and changed_files > 1
    expected = (result, profile) == (("skipped", "") if mixed else ("success", "full"))
    assert full_aggregate("pull_request", changed_files, result, profile) == expected


@pytest.mark.parametrize("event", ["push", "workflow_dispatch", "unexpected"])
@pytest.mark.parametrize("result,profile", [("skipped", ""), ("skipped", "full"), ("success", "full"),
                                             ("failure", ""), ("cancelled", "")])
def test_other_events_require_an_inapplicable_classifier(event, result, profile):
    expected = event in {"push", "workflow_dispatch"} and (result, profile) == ("skipped", "")
    assert full_aggregate(event, None, result, profile) == expected


def full_aggregate(event, changed_files, result, profile):
    workflow = yaml.safe_load((ROOT / ".github/workflows/main.yaml").read_text())
    aggregate = workflow["jobs"]["test"]["steps"][0]
    env = {key: "success" for key in aggregate["env"]}
    if event == "pull_request":
        env.update(BUILD_RESULT="skipped", LONG_NATIVE_RESULT="skipped")
    assert aggregate["env"]["CHANGED_FILES_JSON"] == "${{ toJSON(github.event.pull_request.changed_files) }}"
    env.update(PROFILE_RESULT=result, PROFILE=profile, EVENT_NAME=event, CHANGED_FILES_JSON=json.dumps(changed_files))
    actual = subprocess.run(["bash", "-e", "-c", aggregate["run"]], env=env)
    return actual.returncode == 0


def test_successful_mixed_aggregate_records_its_validated_event_count_in_steps():
    workflow = yaml.safe_load((ROOT / ".github/workflows/main.yaml").read_text())
    verify, evidence, revision = workflow["jobs"]["test"]["steps"]
    assert verify["name"] == "Require every applicable job to pass"
    assert revision["name"] == "Record tested revision ${{ github.ref }} ${{ github.sha }}"
    count = "${{ toJSON(github.event.pull_request.changed_files) }}"
    assert evidence["name"] == f"Record full CI route for {count} changed files"
    assert evidence["if"] == "success() && github.event_name == 'pull_request' && needs.ci-profile.result == 'skipped'"
    assert evidence["env"] == {"CHANGED_FILES_JSON": count}
    for value in (2, 12, 1, 0, -3, 2.5, "2", None, True):
        outcome = subprocess.run(["bash", "-e", "-c", evidence["run"]], env={"CHANGED_FILES_JSON": json.dumps(value)})
        assert (outcome.returncode == 0) == (type(value) is int and value > 1)
