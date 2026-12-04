"""Check that the playbook preflight verifies execution of both selected tests (issue 6547)."""

from pathlib import Path
import os
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/adhoc/check_playbook_feedback.py"
CONTROLS = Path("notes/matched_cborg_2026-09-13/native_controls")


@pytest.mark.parametrize(("decorator", "options", "passes"), [
    ("", "", True),
    ("@pytest.mark.skip(reason='skip control')", "", False),
    ("@pytest.mark.xfail(strict=False)", "", False),
    ("", "--collect-only", False),
    ("", "-k extractor_reads_inline", False),
])
def test_preflight_requires_both_expected_tests_to_run(tmp_path, decorator, options, passes):
    controls = tmp_path / CONTROLS
    controls.mkdir(parents=True)
    (tmp_path / "pytest.ini").write_text("[pytest]\n")
    (controls / "test_native_launch.py").write_text(
        "import pytest\n"
        f"{decorator}\n"
        "def test_every_command_the_playbook_prescribes_is_allowed():\n    pass\n"
        "def test_the_extractor_reads_inline_fenced_and_nested_forms():\n    pass\n"
    )
    result = subprocess.run(
        [sys.executable, "-B", str(SCRIPT), "--junitxml=report.xml"], cwd=tmp_path,
        env={**os.environ, "PYTEST_ADDOPTS": options, "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1"},
        capture_output=True, text=True, timeout=60,
    )
    assert (result.returncode == 0) is passes, result.stdout + result.stderr
    assert (tmp_path / "report.xml").is_file()
    if not passes:
        assert "requires both named tests to execute and pass" in result.stderr
