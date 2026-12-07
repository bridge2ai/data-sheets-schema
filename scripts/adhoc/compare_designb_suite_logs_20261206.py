#!/usr/bin/env python3
"""Compare pytest -v xdist logs for the Design B suite attribution, 2026-12-06.

Purpose: reproduce the numbers in the Design B implementation report (native
cases on main/manual runs only): the failing node ids of a candidate log, how
many fail with the same status in a base log, which fail on one side only, the
outcome of each native case lane in a log, and a parse summary of the workflow.
Inputs: --candidate LOG; optional --base LOG (pytest -v output from xdist runs,
lines like "[gw3] [ 12%] FAILED tests/x.py::test_y"); optional --native to read
utils.pytest_shard.NATIVE_CASE_LANES from this checkout; optional --workflow
PATH to parse a workflow file.
Outputs: one JSON document on stdout; nothing is written.
Serves: the Design B change (native cases on main/manual runs only), 2026-12-06.
"""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
LINE = re.compile(r"^\[gw\d+\] \[ *\d+%\] (PASSED|FAILED|ERROR|SKIPPED|XFAIL|XPASS) (tests/.+?)\s*$")


def outcomes(path):
    seen = defaultdict(list)
    for line in Path(path).read_text(errors="replace").splitlines():
        match = LINE.match(line)
        if match:
            seen[match[2]].append(match[1])
    return seen


def bad(seen):
    return {(status, node) for node, statuses in seen.items()
            for status in statuses if status in ("FAILED", "ERROR")}


def native_lanes(seen):
    sys.path[:0] = [str(ROOT), str(ROOT / "src")]
    from utils.pytest_shard import NATIVE_CASE_LANES
    result = {}
    for lane, selector in NATIVE_CASE_LANES.items():
        nodes = [node for node in seen
                 if node == selector or (selector.endswith("::") and node.startswith(selector))]
        result[lane] = dict(Counter(status for node in nodes for status in seen[node]))
    totals = Counter()
    for counts in result.values():
        key = ("not_run" if not counts else "error" if "ERROR" in counts
               else "failed" if "FAILED" in counts else "passed" if "PASSED" in counts else "other")
        totals[key] += 1
    return {"lanes": len(result), "by_lane_outcome": dict(totals), "lanes_detail": result}


def workflow(path):
    import yaml
    document = yaml.safe_load(Path(path).read_text())
    jobs = document["jobs"]
    native = jobs.get("native-public-long", {})
    return {"parsed": True, "jobs": list(jobs),
            "native_public_completion_present": "native-public-completion" in jobs,
            "native_matrix_lanes": len(native.get("strategy", {}).get("matrix", {}).get("case", [])),
            "native_if": native.get("if"), "native_timeout": native.get("timeout-minutes"),
            "test_needs": jobs["test"].get("needs")}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", required=True)
    parser.add_argument("--base")
    parser.add_argument("--native", action="store_true")
    parser.add_argument("--workflow")
    args = parser.parse_args()
    candidate = outcomes(args.candidate)
    cand_bad = bad(candidate)
    report = {"candidate": {"log": args.candidate, "nodes": len(candidate), "failing": len(cand_bad),
                            "failed": sum(s == "FAILED" for s, _ in cand_bad),
                            "errors": sum(s == "ERROR" for s, _ in cand_bad),
                            "failing_files": len({n.split("::")[0] for _, n in cand_bad})}}
    if args.base:
        base = outcomes(args.base)
        base_bad = bad(base)
        report["base"] = {"log": args.base, "nodes": len(base), "failing": len(base_bad)}
        report["same_status"] = len(cand_bad & base_bad)
        report["candidate_only"] = sorted(
            f"{status} {node} (base: {','.join(base.get(node, [])) or 'not run'})"
            for status, node in cand_bad - base_bad)
        report["base_only"] = sorted(f"{status} {node}" for status, node in base_bad - cand_bad)
    if args.native:
        report["native"] = native_lanes(candidate)
    if args.workflow:
        report["workflow"] = workflow(args.workflow)
    json.dump(report, sys.stdout, indent=2, sort_keys=True)
    print()


if __name__ == "__main__":
    main()
