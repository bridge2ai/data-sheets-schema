#!/usr/bin/env python3
"""Show that the workflow test pins PR 6609's collection canary to push/manual for one lane, 2026-12-06.

Purpose: the Design B follow-up (the lead's answer D) makes
--ci-collect-dedicated-modules active on push and workflow_dispatch for the
single native lane native-capacity-02. This helper checks that
tests/test_ci_sharding.py::test_case_workflow_binds_all_lanes_and_retains_budget_setup_and_evidence
passes on the committed workflow and fails on three mutants of its pytest
command: the old pull_request-guarded expression, an expression spread to every
native-capacity lane, and an added event guard.
Inputs: this checkout's .github/workflows/main.yaml and tests/test_ci_sharding.py.
Outputs: a fresh --output directory holding one mutated workflow per variant and
result.json; exit 0 only when the control passes and every mutant fails.
No network, Git mutation or edit of the checkout. Serves: the Design B
follow-up brief of 2026-12-06 (CI job consolidation, PR 6609's canary).
"""

import argparse
import json
from pathlib import Path
import sys
import traceback

ROOT = Path(__file__).resolve().parents[2]
CURRENT = "${{ matrix.case == 'native-capacity-02' && '--ci-collect-dedicated-modules' || '' }}"
MUTANTS = {
    "control": CURRENT,
    "pull_request_guard": ("${{ github.event_name == 'pull_request' && matrix.case == 'native-capacity-02' "
                           "&& '--ci-collect-dedicated-modules' || '' }}"),
    "spread_to_capacity_lanes": ("${{ startsWith(matrix.case, 'native-capacity-') "
                                 "&& '--ci-collect-dedicated-modules' || '' }}"),
    "push_only_guard": ("${{ github.event_name == 'push' && matrix.case == 'native-capacity-02' "
                        "&& '--ci-collect-dedicated-modules' || '' }}"),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    if output.exists() or str(output).startswith(("/tmp", "/private/tmp")):
        parser.error("--output must be a fresh directory outside /tmp")
    sys.path[:0] = [str(ROOT), str(ROOT / "src")]
    from tests import test_ci_sharding as module

    text = (ROOT / ".github/workflows/main.yaml").read_text()
    if text.count(CURRENT) != 1:
        raise SystemExit("the committed workflow does not hold the expected expression once")
    results = {}
    for name, expression in MUTANTS.items():
        root = output / name
        (root / ".github/workflows").mkdir(parents=True)
        (root / ".github/workflows/main.yaml").write_text(text.replace(CURRENT, expression))
        module.ROOT = root
        try:
            module.test_case_workflow_binds_all_lanes_and_retains_budget_setup_and_evidence(
                "native-public-long", module.MAIN_NATIVE_LANES, "native", module.NATIVE_TIMEOUT)
            results[name] = "passed"
        except AssertionError as error:
            frame = traceback.extract_tb(error.__traceback__)[-1]
            results[name] = f"failed at test_ci_sharding.py:{frame.lineno}: {frame.line}"
    passed = results["control"] == "passed" and all(
        value.startswith("failed") for key, value in results.items() if key != "control")
    (output / "result.json").write_text(json.dumps({"results": results, "passed": passed},
                                                   indent=2, sort_keys=True) + "\n")
    print(json.dumps({"results": results, "passed": passed}, sort_keys=True))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
