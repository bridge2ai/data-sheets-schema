#!/usr/bin/env python3
"""Compare successor diagnostic pre-scores with the committed v1 baseline scores.

Purpose: Issue #6551 acceptance check that scoring from the per-split diagnostic files
  (verify_and_score_benchmark_v1_20261209.py) reproduces the diagnostic scores committed in
  notes/v9_recall_benchmark_v1_20261202/benchmark_v1_baseline_scores.json.
Inputs: --baseline (committed JSON), --successor (JSON written by the successor with --out).
Outputs: stdout only: whether each top-level key and the whole projects mapping are equal,
  and the paths of any differences (never item content).
Exit status: 0 when the projects scores are equal, 1 when they differ (issue 6738). Differences
  elsewhere (the verification block's documented ones) are printed and do not change it.
Date: 2026-12-09
"""
import argparse
import json
from pathlib import Path


def diff_paths(a, b, path=""):
    if type(a) is not type(b):
        return [path or "/"]
    if isinstance(a, dict):
        out = []
        for k in sorted(set(a) | set(b)):
            if k not in a or k not in b:
                out.append(f"{path}/{k}")
            else:
                out += diff_paths(a[k], b[k], f"{path}/{k}")
        return out
    if isinstance(a, list):
        if len(a) != len(b):
            return [path]
        return [p for i, (x, y) in enumerate(zip(a, b)) for p in diff_paths(x, y, f"{path}[{i}]")]
    return [] if a == b else [path]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--baseline", type=Path, required=True)
    ap.add_argument("--successor", type=Path, required=True)
    args = ap.parse_args(argv)
    a = json.loads(args.baseline.read_text(encoding="utf-8"))
    b = json.loads(args.successor.read_text(encoding="utf-8"))
    print("projects equal:", a["projects"] == b["projects"])
    for k in sorted(set(a) | set(b)):
        if k == "projects":
            continue
        print(f"{k}:", "equal" if a.get(k) == b.get(k) else "DIFFERS")
    d = diff_paths(a, b)
    print("differing paths:", len(d))
    for p in d[:40]:
        print("  ", p)
    return 0 if a["projects"] == b["projects"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
