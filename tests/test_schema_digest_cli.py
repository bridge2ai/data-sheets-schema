"""Tests for `d4d schema digest` CLI exposure and playbook integration."""
from __future__ import annotations

from click.testing import CliRunner

from data_sheets_schema import schema_digest
from data_sheets_schema.agentic_runtime import checkout_relative, playbook_text, toolchain
from data_sheets_schema.cli import cli
from data_sheets_schema.profiles import profile_named


def test_schema_digest_cli_matches_library_dataset_and_core():
    runner = CliRunner()
    for cls in ("Dataset", "CoreDataset"):
        for prof_name in ("neutral", "bridge2ai"):
            res = runner.invoke(cli, ["schema", "digest", "--class", cls, "--profile", prof_name])
            assert res.exit_code == 0, res.output
            expected = schema_digest.digest_text(cls, profile=profile_named(prof_name))
            assert res.output == expected


def test_schema_digest_cli_honors_manifest_none_for_neutral():
    runner = CliRunner()
    for val in ("none", "NONE"):
        res = runner.invoke(cli, ["--manifest", val, "schema", "digest", "--class", "Dataset"])
        assert res.exit_code == 0, res.output
        expected = schema_digest.digest_text("Dataset", profile=profile_named("neutral"))
        assert res.output == expected


def test_schema_digest_cli_rejects_missing_manifest_and_empty_profile(tmp_path):
    runner = CliRunner()
    missing = tmp_path / "does_not_exist_manifest.yaml"
    res_missing = runner.invoke(cli, ["schema", "digest", "--manifest", str(missing)])
    assert res_missing.exit_code != 0
    assert "manifest not found" in res_missing.output.lower()

    res_empty_prof = runner.invoke(cli, ["schema", "digest", "--profile", ""])
    assert res_empty_prof.exit_code != 0


def test_playbook_view_exposes_relative_schema_digest_command():
    text = playbook_text(checkout_relative(toolchain()))
    assert "-m data_sheets_schema.cli schema digest --class Dataset" in text
    assert "strict native-controller rosters" in text
