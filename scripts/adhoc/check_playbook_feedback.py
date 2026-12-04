"""Run two playbook policy tests from the checkout and optionally emit JUnit (issue 6547, 2026-12-04)."""

import argparse
from collections import Counter
import os
from pathlib import Path
import sys

import pytest


CONTROLS = Path("notes/matched_cborg_2026-09-13/native_controls")
TEST_FILE = (CONTROLS / "test_native_launch.py").as_posix()
NODES = (
    TEST_FILE + "::test_every_command_the_playbook_prescribes_is_allowed",
    TEST_FILE + "::test_the_extractor_reads_inline_fenced_and_nested_forms",
)


class ExecutedTests:
    def __init__(self):
        self.passed = Counter()

    def pytest_runtest_logreport(self, report):
        if report.passed and not hasattr(report, "wasxfail"):
            self.passed[report.nodeid, report.when] += 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--junitxml", type=Path)
    args = parser.parse_args()
    if not Path(TEST_FILE).is_file():
        parser.error("run from the repository root containing the native playbook controls")

    paths = [str(Path.cwd() / directory) for directory in (Path("src"), CONTROLS.parent, CONTROLS)]
    sys.path[:0] = paths
    os.environ["PYTHONPATH"] = os.pathsep.join(paths)
    os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
    os.environ.pop("PYTHONPYCACHEPREFIX", None)
    sys.dont_write_bytecode = True
    sys.pycache_prefix = None

    options = ["-q", "-p", "no:cacheprovider", *NODES]
    if args.junitxml is not None:
        options.append(f"--junitxml={args.junitxml}")
    observed = ExecutedTests()
    status = pytest.main(options, plugins=[observed])
    if status != pytest.ExitCode.OK:
        return status
    expected = Counter((node, phase) for node in NODES for phase in ("setup", "call", "teardown"))
    if observed.passed != expected:
        print("Playbook preflight requires both named tests to execute and pass.", file=sys.stderr)
        return pytest.ExitCode.TESTS_FAILED
    return pytest.ExitCode.OK


if __name__ == "__main__":
    raise SystemExit(main())
