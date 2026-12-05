"""Check the four required playbook and release digest tests execute in the preflight (#6589)."""

from pathlib import Path
import os
import subprocess
import sys
from xml.etree import ElementTree

import pytest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/adhoc/check_playbook_feedback.py"
CONTROLS = Path("notes/matched_cborg_2026-09-13/native_controls")
EXPECTED_TESTS = (
    "test_every_command_the_playbook_prescribes_is_allowed",
    "test_the_extractor_reads_inline_fenced_and_nested_forms",
    "test_release_digest_exception_does_not_hide_unsupported_prescriptions",
    "test_release_digest_exception_requires_its_scope_and_native_fallback",
)


@pytest.mark.parametrize(("decorator", "options", "passes"), [
    ("", "", True),
    ("@pytest.mark.skip(reason='skip control')", "", False),
    ("@pytest.mark.xfail(strict=False)", "", False),
    ("", "--collect-only", False),
    ("", "-k extractor_reads_inline", False),
    ("", "-k 'not release_digest_exception'", False),
])
def test_preflight_requires_all_four_expected_tests_to_run(tmp_path, decorator, options, passes):
    controls = tmp_path / CONTROLS
    controls.mkdir(parents=True)
    (tmp_path / "pytest.ini").write_text("[pytest]\n")
    definitions = ["import pytest"]
    for name in EXPECTED_TESTS:
        if name == "test_release_digest_exception_requires_its_scope_and_native_fallback":
            definitions.append(decorator)
        definitions.append(f"def {name}():\n    pass")
    (controls / "test_native_launch.py").write_text("\n".join(definitions) + "\n")
    result = subprocess.run(
        [sys.executable, "-B", str(SCRIPT), "--junitxml=report.xml"], cwd=tmp_path,
        env={**os.environ, "PYTEST_ADDOPTS": options, "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1"},
        capture_output=True, text=True, timeout=60,
    )
    assert (result.returncode == 0) is passes, result.stdout + result.stderr
    assert (tmp_path / "report.xml").is_file()
    if passes:
        report = ElementTree.parse(tmp_path / "report.xml")
        assert [case.attrib["name"] for case in report.findall(".//testcase")] == list(EXPECTED_TESTS)
    else:
        assert "requires all 4 named tests to execute and pass" in result.stderr
