#!/usr/bin/env python3
"""Single-replicate Phase 3 diagnostic + held-out certification scorer (CHORUS, CM4AI).

Purpose:
  Evaluate the completed Phase 3 rep1 CHORUS and CM4AI runs
  (`2026-12-02p3_claude-fable-5-2-claudecode-generic-v9_rep1`, source commit
  `d0d1f538e37db58de5a584c7f6072e4c5f76d795`) alongside all pinned historical
  baseline arms (`v8_api`, `v9_api_canary`, `v10_api_archived`, `v9_agentic_22b`,
  `v9_release_25c`) on BOTH `diagnostic` and `held_out` splits of Benchmark v1
  (PR #6533, merged on origin/main `66608aee5`).

Inputs:
  - Frozen Benchmark v1 files in `notes/v9_recall_benchmark_v1_20261202/`
  - Verifier/scorer `scripts/adhoc/verify_and_score_benchmark_v1_20261202.py`
  - Preserved Phase 3 rep1 records in `notes/phase3_certification_20261204/records/`
    (extracted byte-for-byte from preservation commit `612fcf013` with SHA-256 check)
  - Pinned historical baseline YAMLs at `MAIN_COMMIT = 936158f3925b4da5cb896f9d27e2c667e21f093a`

Outputs:
  - `notes/phase3_certification_20261204/phase3_diagnostic_and_held_out_scores.json`
  - Console summary of both `diagnostic` and `held_out` splits, plus item-level
    breakdown of all `held_out` items and non-confirmed `diagnostic` items for
    human claim-level adjudication.

Serves: Phase 3 single-replicate certification (PR #6539 + PR #6533).
Date: 2026-12-04
"""
from __future__ import annotations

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
VERIFIER_PATH = ROOT / "scripts" / "adhoc" / "verify_and_score_benchmark_v1_20261202.py"
OUT_JSON = CERT_DIR / "phase3_diagnostic_and_held_out_scores.json"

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

SPLITS: tuple[str, ...] = ("diagnostic", "held_out")


def load_verifier():
    spec = importlib.util.spec_from_file_location("verify_bench_v1", VERIFIER_PATH)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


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


def main() -> int:
    mod = load_verifier()

    auth_errs = mod.verify_pinned_authorities()
    if auth_errs:
        raise RuntimeError(f"Pinned authority verification failed: {auth_errs}")
    dataset_slots = mod.load_dataset_slots()
    if len(dataset_slots) != 98:
        raise RuntimeError(f"Expected 98 Dataset slots at 3.2.1, got {len(dataset_slots)}")

    benches: dict[str, dict[str, Any]] = {}
    summaries: dict[str, dict[str, Any]] = {}
    for proj in ("CHORUS", "CM4AI"):
        data, errs, summary = mod.verify_benchmark_file(mod.PROJECT_BENCH_FILES[proj], dataset_slots)
        if errs:
            raise RuntimeError(f"{proj} benchmark verification failed: {errs}")
        benches[proj] = data
        summaries[proj] = summary

    # Verify SHA-256 of all preserved Phase 3 rep1 records
    file_hashes: dict[str, dict[str, Any]] = {}
    for fname, expected in EXPECTED_SHA256.items():
        fpath = RECORDS_DIR / fname
        raw = fpath.read_bytes()
        actual = hashlib.sha256(raw).hexdigest()
        if actual != expected:
            raise RuntimeError(f"SHA-256 mismatch for {fname}: actual={actual}, expected={expected}")
        file_hashes[fname] = {"bytes": len(raw), "sha256": actual}

    # Check report_claims (PR #6539 live sentinel) on reconciliation reports
    sys.path.insert(0, str(ROOT / "src"))
    from data_sheets_schema.report_claims import check_report, has_no_removals_sentinel

    # Compute baseline scores on BOTH diagnostic and held_out
    baseline_scores = mod.compute_baseline_scores(benches, summaries, ["CHORUS", "CM4AI"], splits=SPLITS)

    # Evaluate Phase 3 rep1 on BOTH diagnostic and held_out
    phase3_results: dict[str, dict[str, Any]] = {}
    for proj in ("CHORUS", "CM4AI"):
        d4d_path = RECORDS_DIR / f"{proj}_d4d.yaml"
        core_path = RECORDS_DIR / f"{proj}_d4d_core.yaml"
        rec_path = RECORDS_DIR / f"{proj}_reconciliation.md"
        doc = yaml.safe_load(d4d_path.read_text(encoding="utf-8"))
        core_doc = yaml.safe_load(core_path.read_text(encoding="utf-8"))
        scored = mod.score_record(
            doc,
            benches[proj],
            f"notes/phase3_certification_20261204/records/{proj}_d4d.yaml",
            splits=SPLITS,
        )
        scored["telemetry"] = telemetry_for(doc, mod.is_empty)
        sentinel_ok = has_no_removals_sentinel(rec_path)
        rc_result = check_report(rec_path, doc, core_doc)
        scored["report_claims_check"] = {
            "instrument": rc_result.get("instrument"),
            "has_no_removals_sentinel": sentinel_ok,
            "claims_checked": rc_result.get("claims_checked", 0),
            "findings": rc_result.get("findings") or [],
            "removals_unrecorded_count": rc_result.get("removals_unrecorded_count", 0),
        }
        phase3_results[proj] = scored

    # Also add telemetry to baseline records for complete comparison
    for proj in ("CHORUS", "CM4AI"):
        for arm_name, paths in mod.BASELINE_ARMS[proj].items():
            for rel, rec_score in zip(paths, baseline_scores["projects"][proj][arm_name]):
                raw = mod.git_show_strict(mod.MAIN_COMMIT, rel)
                doc = yaml.safe_load(raw.decode("utf-8"))
                rec_score["telemetry"] = telemetry_for(doc, mod.is_empty)

    payload = {
        "kind": "phase3_single_replicate_certification_prescore",
        "benchmark_version": 1,
        "certifying": False,
        "note": (
            "Machine-assisted pre-scores on BOTH diagnostic and held_out splits for the completed "
            "Phase 3 rep1 CHORUS + CM4AI runs alongside pinned historical baselines. Final certification "
            "verdicts pair these deterministic pre-scores with direct claim-level human inspection of "
            "every held_out item and every non-confirmed diagnostic item."
        ),
        "evaluated_splits": list(SPLITS),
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

    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    print(f"Wrote {OUT_JSON} ({OUT_JSON.stat().st_size} bytes)\n")
    for proj in ("CHORUS", "CM4AI"):
        print(f"================ {proj} ================")
        all_rows = []
        for arm_name, arm_recs in baseline_scores["projects"][proj].items():
            for idx, r in enumerate(arm_recs, start=1):
                all_rows.append((f"{arm_name} r{idx}", r))
        all_rows.append(("PHASE3_REP1 (p3)", phase3_results[proj]))

        for label, r in all_rows:
            d = r["metrics_by_split"]["diagnostic"]
            h = r["metrics_by_split"]["held_out"]
            t = r["telemetry"]
            dr, dp, dt = d["recall"], d["structured_placement"], d["negative_trap_avoidance"]
            hr, hp = h["recall"], h["structured_placement"]
            print(
                f"  {label:20s} ref={str(r['referent_consistent']):5s} "
                f"slots={t['top_slots_excl_caveats']:2d} leaves={t['raw_leaves']:4d} | "
                f"DIAG rec={dr['auto_confirmed']:2d}/{dr['denom']:2d} "
                f"(st={dr['needs_review_status_scope']} oth={dr['present_other_slot_unverified']} "
                f"dis={dr['disallowed_slot_hits']} abs={dr['absent']}) "
                f"plc={dp['auto_confirmed']:2d}/{dp['denom']:2d}(+{dp['needs_review_structured_candidate']}) "
                f"trp={dt['avoided']}/{dt['denom']} {dt['triggered_ids']} | "
                f"HELD rec={hr['auto_confirmed']}/{hr['denom']} "
                f"(oth={hr['present_other_slot_unverified']} abs={hr['absent']}) "
                f"plc={hp['auto_confirmed']}/{hp['denom']}"
            )

        p3 = phase3_results[proj]
        print(f"\n  --- {proj} PHASE 3 REP 1: ALL HELD-OUT ITEMS ---")
        for it in p3["items"]:
            if it["split"] == "held_out":
                print(f"    {it['id']}: status={it['status']} auto={it['auto_confirmed_recall']} "
                      f"plc={it['placed_structured']} struct={it['matched_structured_slots']} "
                      f"prose={it['matched_prose_slots']} other={it['matched_other_slots']}")
        print(f"  --- {proj} PHASE 3 REP 1: NON-CONFIRMED DIAGNOSTIC ITEMS ---")
        for it in p3["items"]:
            if it["split"] == "diagnostic":
                if it["disposition"] in mod.TRAP_DISPOSITIONS:
                    if it["status"] != "trap_avoided":
                        print(f"    TRAP {it['id']}: {it['status']} triggers={it['triggers']}")
                elif not it["auto_confirmed_recall"] or it["disposition"] in ("disputed_destination", "unresolved"):
                    print(f"    {it['id']} ({it['disposition']}): status={it['status']} "
                          f"struct={it['matched_structured_slots']} prose={it['matched_prose_slots']} "
                          f"other={it['matched_other_slots']} disall={it.get('disallowed_slot_hits')}")
        print(f"  --- {proj} REPORT_CLAIMS CHECK: {p3['report_claims_check']}\n")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
