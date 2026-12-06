"""Regression tests for the native collection measurement receipts (#6612, #6613)."""

import json
import subprocess
from unittest.mock import MagicMock

import pytest

from scripts.adhoc import measure_native_lane_collection_20261205 as measurement
from utils.pytest_shard import DEDICATED_CASE_LANES


def git(root, *args):
    return subprocess.check_output(
        ["git", "-c", "core.hooksPath=/dev/null", "-c", "commit.gpgsign=false",
         "-c", "protocol.file.allow=always", *args],
        cwd=root, text=True, timeout=15,
    ).strip()


@pytest.fixture
def checkout(tmp_path, monkeypatch):
    # Both repositories and the submodule remote exist only inside this fixture.
    for variable in ("GIT_CONFIG_GLOBAL", "GIT_CONFIG_SYSTEM"):
        monkeypatch.setenv(variable, "/dev/null")
    for role in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{role}_NAME", "Fixture")
        monkeypatch.setenv(f"GIT_{role}_EMAIL", "fixture@example.invalid")
    root = tmp_path / "checkout"
    origin = tmp_path / "submodule-source"
    for repo in (root, origin):
        repo.mkdir()
        git(repo, "init", "-q")
        (repo / "source.py").write_text("VALUE = 1\n")
        git(repo, "add", "source.py")
        git(repo, "commit", "-qm", "Add fixture source")
    git(root, "submodule", "add", "-q", str(origin), "fairscape_models")
    git(root, "commit", "-qm", "Pin the submodule")
    return root


def test_identity_records_both_commits(checkout):
    assert measurement.checkout_identity(checkout) == {
        "head": git(checkout, "rev-parse", "HEAD"),
        "fairscape": git(checkout, "rev-parse", "HEAD:fairscape_models"),
        "source_dirty": False,
        "fairscape_dirty": False,
    }


def test_identity_rejects_git_walking_up_from_an_empty_submodule(checkout):
    git(checkout, "submodule", "deinit", "-q", "--", "fairscape_models")
    submodule = checkout / "fairscape_models"
    assert not any(submodule.iterdir())
    assert git(submodule, "rev-parse", "HEAD") == git(checkout, "rev-parse", "HEAD")
    with pytest.raises(ValueError):
        measurement.checkout_identity(checkout)


def test_identity_rejects_submodule_at_another_commit(checkout):
    git(checkout / "fairscape_models", "commit", "--allow-empty", "-qm", "Different revision")
    with pytest.raises(ValueError):
        measurement.checkout_identity(checkout)


@pytest.mark.parametrize("relative, in_submodule", [
    ("source.py", False), ("new.py", False),
    ("fairscape_models/source.py", True), ("fairscape_models/new.py", True),
])
def test_identity_identifies_edited_or_untracked_source(checkout, relative, in_submodule):
    (checkout / relative).write_text("VALUE = 2\n")
    result = measurement.checkout_identity(checkout)
    assert result["source_dirty"] is (not in_submodule)
    assert result["fairscape_dirty"] is in_submodule


def test_successful_case_and_timeout_with_complete_artifacts(tmp_path):
    expected = "tests/test_fixture.py::test_case"
    (tmp_path / "selected.json").write_text(json.dumps([expected]))
    (tmp_path / "case.xml").write_text('<testsuite><testcase name="test_case"/></testsuite>')
    (tmp_path / "pytest.log").touch()

    result = measurement.measurement_outcome(tmp_path, expected, "canary", True, 0, False)
    assert result["selected"] == [expected]
    assert result["accepted"] is True
    assert not measurement.measurement_outcome(tmp_path, expected, "canary", True, 0, True)["accepted"]


def test_missing_signal_control_accepts_its_expected_diagnostic_without_selected_json(tmp_path):
    (tmp_path / "pytest.log").write_text("dedicated file nonempty, disjoint\n")
    result = measurement.measurement_outcome(tmp_path, "unused", "missing-signal", False, 4, False)
    assert result["selected"] is None
    assert result["accepted"] is True


@pytest.mark.parametrize("damaged", ["selected.json", "case.xml"])
def test_partial_artifact_survives_and_receives_rejected_result(tmp_path, monkeypatch, damaged):
    root = tmp_path / "checkout"
    root.mkdir()
    (root / "poetry.lock").touch()
    output = tmp_path / "result"
    expected = DEDICATED_CASE_LANES[measurement.LANE]
    artifacts = {
        "selected.json": json.dumps([expected]),
        "case.xml": f'<testsuite><testcase name="{expected.split("::")[-1]}"/></testsuite>',
    }
    artifacts[damaged] = artifacts[damaged][:1]

    def interrupted_pytest(command, **kwargs):
        for name, content in artifacts.items():
            (output / name).write_text(content)
        child = MagicMock()
        child.__enter__.return_value = child
        child.returncode = -9
        child.wait.side_effect = subprocess.TimeoutExpired(command, 900)
        child.poll.return_value = -9
        return child

    monkeypatch.setattr(measurement, "ROOT", root)
    monkeypatch.setattr(measurement, "checkout_identity", lambda root: {"head": "abc", "fairscape": "def"})
    monkeypatch.setattr(measurement, "distributions", lambda: [])
    monkeypatch.setattr(measurement.subprocess, "Popen", interrupted_pytest)
    monkeypatch.setattr(measurement.sys, "argv", ["measure", "canary", str(output), str(tmp_path / "cache"), "--execute"])

    assert measurement.main() == 1
    result = json.loads((output / "result.json").read_text())
    assert result["accepted"] is False
    assert damaged in result["artifact_error"]
    assert result["returncode"] == -9
    assert result["timed_out"] is True
    assert result["seconds"] >= 0
    assert (output / damaged).read_text() == artifacts[damaged]
