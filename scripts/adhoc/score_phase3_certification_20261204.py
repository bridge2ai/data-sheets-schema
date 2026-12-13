#!/usr/bin/env python3
"""Single-replicate Phase 3 diagnostic + held-out archival certification scorer (CHORUS, CM4AI).

Purpose:
  Reproduce the archival single-replicate evaluation of the completed Phase 3 rep1
  CHORUS and CM4AI runs (`2026-12-02p3_claude-fable-5-2-claudecode-generic-v9_rep1`,
  source commit `d0d1f538e37db58de5a584c7f6072e4c5f76d795`) alongside all pinned
  historical baseline arms (`v8_api`, `v9_api_canary`, `v10_api_archived`,
  `v9_agentic_22b`, `v9_release_25c`) against Benchmark v1 using PR #6712's
  split-file read-scope verifier (`scripts/adhoc/verify_and_score_benchmark_v1_20261209.py`).

  Read-scope contract (Issue #6551 / PR #6712 / Issue #6905):
    - Defaults strictly to `--splits diagnostic`; diagnostic mode opens only the
      split manifest and registered diagnostic files (never any held-out file).
    - Evaluating `held_out` requires BOTH `--allow-held-out` AND explicit
      `--held-out-file PROJECT=PATH` for every project, checked before opening any file.
    - Every preserved input record is alias-checked before I/O, read once via
      `verifier.read_input()` (refusing symlinks and benchmark-directory aliases),
      verified by SHA-256, and passed in-memory to YAML parsing and `report_claims`
      (zero unguarded re-opens from disk).
    - `report_claims` checks run with `recognize_no_removals_sentinel=True` against
      pinned Schema `3.2.1` blobs at `MAIN_COMMIT = 936158f39` (never working-tree schema).
    - Output JSON is guarded via `verifier.check_output_destination()` before reads,
      again before `mkdir`, and again inside `verifier.write_output()`.
    - Each invocation loads a fresh verifier module (never cached, never clearing
      `verifier.ACCESS_LOG`), and derives `held_out_accessed` and `benchmark_files_read`
      directly from `verifier.ACCESS_LOG`.

Inputs:
  - Split Benchmark v1 files under `notes/v9_recall_benchmark_v1_20261202_split/`
    via `scripts/adhoc/verify_and_score_benchmark_v1_20261209.py`
  - Preserved Phase 3 rep1 records in `notes/phase3_certification_20261204/records/`
    (extracted byte-for-byte from preservation commit `612fcf013` with SHA-256 check)
  - Pinned historical baseline YAMLs and Schema 3.2.1 blobs at
    `MAIN_COMMIT = 936158f3925b4da5cb896f9d27e2c667e21f093a`

Outputs:
  - Optional pre-score JSON (`--out`, e.g.
    `notes/phase3_certification_20261204/phase3_diagnostic_and_held_out_scores.json`)
  - Console summary of requested splits plus per-item breakdown for human claim-level review.

Serves: Issue #6524 / #6548 / #6551 / #6905 / PR #6533 / PR #6539 / PR #6712 / PR #6904.
Date: 2026-12-04 (ported to split-file read-scope verifier 2026-12-11; hardened 2026-12-12)
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

import yaml

sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parents[2]
CERT_DIR = ROOT / "notes" / "phase3_certification_20261204"
RECORDS_DIR = CERT_DIR / "records"
VERIFIER_REL = "scripts/adhoc/verify_and_score_benchmark_v1_20261209.py"
VERIFIER_PATH = ROOT / VERIFIER_REL
PROJECTS: tuple[str, ...] = ("CHORUS", "CM4AI")

CORE_SCHEMA_REL = "src/data_sheets_schema/schema/data_sheets_schema_core_all.yaml"
PINNED_CORE_SCHEMA_SHA256 = "e174a7a6ec1b5eccef5ee4a8b9f8f773f48243c2d6012ff8a1b846b45a40d088"

PHASE3_SOURCE_COMMIT = "d0d1f538e37db58de5a584c7f6072e4c5f76d795"
PHASE3_PRESERVATION_COMMIT = "612fcf013c652ac11429b6e9cfb4352e57951289"
PHASE3_LABEL = "2026-12-02p3_claude-fable-5-2-claudecode-generic-v9_rep1"

EXPECTED_SHA256 = {
    "CHORUS_d4d.yaml": "70610fe132b5d4fc7412922d71ddb46b4b80b957cb3658b2a65cf40988636867",
    "CHORUS_d4d_core.yaml": "6f29f932dd63a0dbb75c0e0126516d59754167f4e48c4a565a60af5656efc4d3",
    "CHORUS_reconciliation.md": "ee1b45ce17185af39fc5cef7159e46df32b795b76c79d61d829e12e116661945",
    "CHORUS_gates.txt": "dcc2b31f58979c50a12f997380432431ce641399bffe37261774e43ccc53819c",
    "CM4AI_d4d.yaml": "a79ebd18f1389446653ee0ba486d6b558857a8c5e0a4e2d5b70e19660088f16b",
    "CM4AI_d4d_core.yaml": "fa995bd62cdddffd4e8604960b509bab81240954cbde9e03fede2cb9b1c84bb7",
    "CM4AI_reconciliation.md": "487406a1726f5e4f8c1ec339f58ffc1dde12d548b471d13dbabfb77a557deff3",
    "CM4AI_gates.txt": "f29e836820567c75770d91a1210739282609100e10c4e9547a24c0361f71f4d4",
}


def load_verifier():
    """Load a fresh PR #6712 split-file verifier module per invocation (never cached)."""
    spec = importlib.util.spec_from_file_location("verify_bench_v1_split", VERIFIER_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Could not load split verifier from {VERIFIER_PATH}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def load_pinned_schema_321(mod: Any) -> tuple[set[str], dict[str, set[str]], dict[str, dict[str, str | None]]]:
    """Load pinned Schema 3.2.1 full & core views from immutable MAIN_COMMIT Git blobs."""
    full_raw = mod.git_show_strict(mod.MAIN_COMMIT, mod.SCHEMA_REL)
    full_sha = mod.sha256_bytes(full_raw)
    expected_full = mod.PINNED_AUTHORITY_SHA256[mod.SCHEMA_REL]
    if full_sha != expected_full:
        raise RuntimeError(
            f"{mod.SCHEMA_REL} at {mod.MAIN_COMMIT} SHA-256 mismatch "
            f"(actual={full_sha[:12]}, expected={expected_full[:12]})"
        )

    core_raw = mod.git_show_strict(mod.MAIN_COMMIT, CORE_SCHEMA_REL)
    core_sha = mod.sha256_bytes(core_raw)
    if core_sha != PINNED_CORE_SCHEMA_SHA256:
        raise RuntimeError(
            f"{CORE_SCHEMA_REL} at {mod.MAIN_COMMIT} SHA-256 mismatch "
            f"(actual={core_sha[:12]}, expected={PINNED_CORE_SCHEMA_SHA256[:12]})"
        )

    full_view = mod.SchemaView(full_raw.decode("utf-8"))
    core_view = mod.SchemaView(core_raw.decode("utf-8"))
    dataset_slots = {sl.name for sl in full_view.class_induced_slots("Dataset")}

    if str(ROOT / "src") not in sys.path:
        sys.path.insert(0, str(ROOT / "src"))
    from data_sheets_schema.report_claims import declared_ranges_of, declared_slots_of

    declared = declared_slots_of(full_view, core_view)
    ranges = declared_ranges_of(core_view)
    return dataset_slots, declared, ranges


def count_leaves(obj: Any, is_empty_fn) -> int:
    if is_empty_fn(obj):
        return 0
    if isinstance(obj, dict):
        return sum(count_leaves(v, is_empty_fn) for v in obj.values())
    if isinstance(obj, list):
        return sum(count_leaves(x, is_empty_fn) for x in obj)
    return 1


def telemetry_for(doc: dict[str, Any], is_empty_fn) -> dict[str, int]:
    slots = [k for k, v in doc.items() if k != "source_caveats" and not is_empty_fn(v)]
    return {
        "top_slots_excl_caveats": len(slots),
        "raw_leaves": count_leaves(doc, is_empty_fn),
    }


def access_summary(access_log: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "held_out_accessed": any(e.get("split") == "held_out" for e in access_log),
        "benchmark_files_read": sorted({e["path"] for e in access_log}),
    }


def compute_certification_payload(
    *,
    splits: tuple[str, ...],
    allow_held_out: bool,
    held_out_files: dict[str, Path],
    out_path: Path | None = None,
    verifier: Any = None,
) -> tuple[dict[str, Any], Any, list[Path]]:
    mod = verifier if verifier is not None else load_verifier()
    log_start = len(mod.ACCESS_LOG)
    reg = mod.REGISTRY
    input_paths = [RECORDS_DIR / fname for fname in sorted(EXPECTED_SHA256)]
    protected = [*input_paths, *held_out_files.values(), Path(__file__)]

    # Decide split validity, held_out authority, input alias safety, and output
    # destination safety BEFORE opening any file or running git show.
    if not splits or any(sp not in mod.VALID_SPLITS for sp in splits):
        raise mod.SplitReadScopeError(f"invalid splits requested: {list(splits)!r}")
    if "held_out" not in splits and (held_out_files or allow_held_out):
        raise mod.SplitReadScopeError(
            "--held-out-file / --allow-held-out given but held_out was not requested"
        )
    if "held_out" in splits:
        if not allow_held_out:
            raise mod.SplitReadScopeError(
                "held_out access requires explicit --allow-held-out (Issue #6551 / PR #6712)"
            )
        missing = sorted(set(PROJECTS) - set(held_out_files))
        extra = sorted(set(held_out_files) - set(PROJECTS))
        if missing or extra:
            raise mod.SplitReadScopeError(
                f"held_out --held-out-file missing for {missing} / given for unrequested {extra}"
            )
    if out_path is not None:
        mod.check_output_destination(out_path, reg, protected)
    for fpath in input_paths:
        mod.refuse_benchmark_alias(fpath, reg)

    auth_errs = mod.verify_pinned_authorities()
    if auth_errs:
        raise RuntimeError(f"Pinned authority verification failed: {auth_errs}")
    dataset_slots, declared_321, ranges_321 = load_pinned_schema_321(mod)
    if len(dataset_slots) != 98:
        raise RuntimeError(f"Expected 98 Dataset slots at 3.2.1, got {len(dataset_slots)}")

    # Verify preserved Phase 3 rep1 records once via guarded read_input + SHA-256 check
    file_hashes: dict[str, dict[str, Any]] = {}
    record_bytes: dict[str, bytes] = {}
    for fname, expected in EXPECTED_SHA256.items():
        fpath = RECORDS_DIR / fname
        raw = mod.read_input(fpath, reg)
        actual = hashlib.sha256(raw).hexdigest()
        if actual != expected:
            raise RuntimeError(f"SHA-256 mismatch for {fname}: actual={actual}, expected={expected}")
        file_hashes[fname] = {"bytes": len(raw), "sha256": actual}
        record_bytes[fname] = raw

    benches, summaries, errs = mod.load_verified_benchmarks(
        list(PROJECTS),
        splits,
        dataset_slots,
        held_out_files,
        allow_held_out=allow_held_out,
        registry=reg,
    )
    if errs:
        raise RuntimeError(f"Benchmark verification failed: {errs}")

    # Check report_claims (PR #6539 live sentinel, pinned Schema 3.2.1) on in-memory verified text
    if str(ROOT / "src") not in sys.path:
        sys.path.insert(0, str(ROOT / "src"))
    from data_sheets_schema.report_claims import check_report, has_no_removals_sentinel

    # Compute baseline scores on requested splits
    baseline_scores = mod.compute_baseline_scores(benches, summaries, list(PROJECTS), splits=splits)

    # Evaluate Phase 3 rep1 on requested splits
    phase3_results: dict[str, dict[str, Any]] = {}
    for proj in PROJECTS:
        doc = yaml.safe_load(record_bytes[f"{proj}_d4d.yaml"].decode("utf-8"))
        core_doc = yaml.safe_load(record_bytes[f"{proj}_d4d_core.yaml"].decode("utf-8"))
        rec_text = record_bytes[f"{proj}_reconciliation.md"].decode("utf-8")
        scored = mod.score_record(
            doc,
            benches[proj],
            f"notes/phase3_certification_20261204/records/{proj}_d4d.yaml",
            splits=splits,
        )
        scored["telemetry"] = telemetry_for(doc, mod.is_empty)
        sentinel_ok = has_no_removals_sentinel(rec_text)
        rc_result = check_report(
            rec_text,
            doc,
            core_doc,
            declared=declared_321,
            ranges=ranges_321,
            recognize_no_removals_sentinel=True,
        )
        rc_sentinel = bool(rc_result.get("no_removals_sentinel", False))
        if rc_sentinel != sentinel_ok:
            raise RuntimeError(
                f"{proj} report_claims sentinel disagreement: "
                f"has_no_removals_sentinel={sentinel_ok}, check_report={rc_sentinel}"
            )
        scored["report_claims_check"] = {
            "instrument": rc_result.get("instrument"),
            "no_removals_sentinel": rc_sentinel,
            "claims_checked": rc_result.get("claims_checked", 0),
            "findings": rc_result.get("findings") or [],
            "removals_unrecorded_count": rc_result.get("removals_unrecorded_count", 0),
        }
        phase3_results[proj] = scored

    # Add telemetry to baseline records for complete comparison
    for proj in PROJECTS:
        for arm_name, paths in mod.BASELINE_ARMS[proj].items():
            for rel, rec_score in zip(paths, baseline_scores["projects"][proj][arm_name]):
                raw = mod.git_show_strict(mod.MAIN_COMMIT, rel)
                doc = yaml.safe_load(raw.decode("utf-8"))
                rec_score["telemetry"] = telemetry_for(doc, mod.is_empty)

    payload: dict[str, Any] = {
        "kind": "phase3_single_replicate_certification_prescore",
        "benchmark_version": 1,
        "benchmark_verifier": VERIFIER_REL,
        "split_read_scope": True,
        "certifying": False,
        "note": (
            "Machine-assisted pre-scores via PR #6712 split-file read-scope verifier for the "
            "archived Phase 3 rep1 CHORUS + CM4AI runs alongside pinned historical baselines. "
            "Final certification verdicts pair these deterministic pre-scores with direct "
            "claim-level human inspection of every held_out item and every non-confirmed "
            "diagnostic item."
        ),
        "evaluated_splits": list(splits),
        "held_out_evaluated": "held_out" in splits,
        "phase3_run": {
            "label": PHASE3_LABEL,
            "model": "claude-fable-5-2",
            "reasoning_effort": "high",
            "source_commit": PHASE3_SOURCE_COMMIT,
            "preservation_commit": PHASE3_PRESERVATION_COMMIT,
            "records": file_hashes,
        },
        "pinned_main_commit": mod.MAIN_COMMIT,
        "verification": summaries,
        "phase3_rep1": phase3_results,
        "historical_baselines": baseline_scores["projects"],
    }
    payload.update(access_summary(mod.ACCESS_LOG[log_start:]))
    return payload, mod, protected


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Reproduce archival Phase 3 rep1 CHORUS + CM4AI Benchmark v1 pre-scores (split-file read scope)."
    )
    ap.add_argument(
        "--splits",
        nargs="+",
        choices=("diagnostic", "held_out"),
        default=["diagnostic"],
        help="Splits to evaluate (default: diagnostic only; held_out requires --allow-held-out and --held-out-file).",
    )
    ap.add_argument(
        "--allow-held-out",
        action="store_true",
        help="Explicitly authorize opening per-split held_out files.",
    )
    ap.add_argument(
        "--held-out-file",
        action="append",
        default=None,
        metavar="PROJECT=PATH",
        help="Held-out split file for a project (required for CHORUS and CM4AI when held_out is requested).",
    )
    ap.add_argument(
        "--out",
        type=Path,
        default=None,
        help="Optional output JSON path (guarded against aliasing benchmark or input files).",
    )
    args = ap.parse_args(argv)
    splits = tuple(dict.fromkeys(args.splits))

    mod = load_verifier()
    try:
        raw_pairs = args.held_out_file or []
        held_out_files = mod.parse_project_paths(raw_pairs)
        if len(held_out_files) != len(raw_pairs):
            raise mod.SplitReadScopeError("duplicate project given in --held-out-file")
        payload, mod, protected = compute_certification_payload(
            splits=splits,
            allow_held_out=args.allow_held_out,
            held_out_files=held_out_files,
            out_path=args.out,
            verifier=mod,
        )
    except mod.SplitReadScopeError as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 2
    except RuntimeError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    if args.out is not None:
        try:  # repeat output check before mkdir and again at write time (Issue #6737 parity)
            mod.check_output_destination(args.out, mod.REGISTRY, protected)
            out_raw = (json.dumps(payload, indent=2, sort_keys=True) + "\n").encode("utf-8")
            args.out.parent.mkdir(parents=True, exist_ok=True)
            mod.write_output(args.out, out_raw, mod.REGISTRY, protected)
            print(f"Wrote {args.out} ({len(out_raw)} bytes)\n")
        except mod.SplitReadScopeError as exc:
            print(f"REFUSED: {exc}", file=sys.stderr)
            return 2

    phase3_results = payload["phase3_rep1"]
    historical = payload["historical_baselines"]
    for proj in PROJECTS:
        print(f"================ {proj} (splits={list(splits)}, held_out_accessed={payload['held_out_accessed']}) ================")
        all_rows = []
        for arm_name, arm_recs in historical[proj].items():
            for idx, r in enumerate(arm_recs, start=1):
                all_rows.append((f"{arm_name} r{idx}", r))
        all_rows.append(("PHASE3_REP1 (p3)", phase3_results[proj]))

        for label, r in all_rows:
            t = r["telemetry"]
            parts = []
            if "diagnostic" in splits:
                d = r["metrics_by_split"]["diagnostic"]
                dr, dp, dt = d["recall"], d["structured_placement"], d["negative_trap_avoidance"]
                parts.append(
                    f"DIAG rec={dr['auto_confirmed']:2d}/{dr['denom']:2d} "
                    f"(st={dr['needs_review_status_scope']} oth={dr['present_other_slot_unverified']} "
                    f"dis={dr['disallowed_slot_hits']} abs={dr['absent']}) "
                    f"plc={dp['auto_confirmed']:2d}/{dp['denom']:2d}(+{dp['needs_review_structured_candidate']}) "
                    f"trp={dt['avoided']}/{dt['denom']} {dt['triggered_ids']}"
                )
            if "held_out" in splits:
                h = r["metrics_by_split"]["held_out"]
                hr, hp = h["recall"], h["structured_placement"]
                parts.append(
                    f"HELD rec={hr['auto_confirmed']}/{hr['denom']} "
                    f"(oth={hr['present_other_slot_unverified']} abs={hr['absent']}) "
                    f"plc={hp['auto_confirmed']}/{hp['denom']}"
                )
            print(
                f"  {label:20s} ref={str(r['referent_consistent']):5s} "
                f"slots={t['top_slots_excl_caveats']:2d} leaves={t['raw_leaves']:4d} | "
                + " | ".join(parts)
            )
        print(f"  --- {proj} REPORT_CLAIMS CHECK: {phase3_results[proj]['report_claims_check']}\n")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
