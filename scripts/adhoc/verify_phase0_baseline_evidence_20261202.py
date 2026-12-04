#!/usr/bin/env python3
"""Pinned, fail-fast baseline evidence verifier for Phase 0 (Issue #6524 / PR #6528).

Purpose: Reproduce and cross-verify all baseline quantitative tables cited in the
Phase 0 v9 recall/placement benchmark plan directly from immutable Git commits:
  1. Cross-arm top-level slot & leaf trajectory across 11 cohorts (including
     v5_api vs v5_agentic, v9_api_canary, and archived v10 diagnostic artifacts).
  2. Exact transition breakdown (3->0, other->0, intermittent) from PR #6528.
  3. Complete runtime-v3 transcript metrics (fixed JSON keys, zero None gaps).
  4. Exact 40-verdict content-review census across all 15 2026-11-25c records,
     cross-checked between content_reviews.tsv and each *_review.yaml.
  5. Full in-memory induced-schema comparison (Dataset + all reachable classes,
     slots, enums, annotations, and examples) between v8 (2.0.0) and v9 (3.2.1).
Inputs:
  - Pinned Git commits:
      MAIN_COMMIT     = 936158f3925b4da5cb896f9d27e2c667e21f093a
      PR6528_COMMIT   = 7d9f301dd48a0314f814439cc73727027aef2b39
      SCHEMA_V8       = 26f7e4cd0b6063b102202ed31d557cfd050e7827
      SCHEMA_V9       = a93fa7ca296db67a9650225186f4701c317bfc48
Outputs:
  - Machine-readable JSON written to --out (optional, refuses overwrite) and
    human-readable summary to stdout. Strictly read-only on repository inputs.
Serves: Issue #6524 / Phase 0 Diagnostic Benchmark v1.
Date: 2026-12-02
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import yaml
from linkml_runtime.utils.schemaview import SchemaView

sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parents[2]
MAIN_COMMIT = "936158f3925b4da5cb896f9d27e2c667e21f093a"
PR6528_COMMIT = "7d9f301dd48a0314f814439cc73727027aef2b39"
SCHEMA_V8_COMMIT = "26f7e4cd0b6063b102202ed31d557cfd050e7827"
SCHEMA_V9_COMMIT = "a93fa7ca296db67a9650225186f4701c317bfc48"
SCHEMA_REL = "src/data_sheets_schema/schema/data_sheets_schema_all.yaml"


def sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def git_show_strict(commit: str, rel_path: str, ledger: dict[str, dict[str, Any]]) -> bytes:
    """Read an immutable blob from a pinned commit; fail fast if absent."""
    spec = f"{commit}:{rel_path}"
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "GIT_CONFIG_GLOBAL": "/dev/null",
        "GIT_CONFIG_NOSYSTEM": "1",
    }
    proc = subprocess.run(
        ["git", "-C", str(ROOT), "show", spec],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=env,
        timeout=30,
    )
    if proc.returncode != 0:
        err = proc.stderr.decode("utf-8", errors="replace").strip()
        if commit == PR6528_COMMIT:
            raise RuntimeError(
                f"Missing required pinned git object {spec}: {err}. "
                f"PR6528_COMMIT ({PR6528_COMMIT}) resides on draft PR #6528; run "
                f"'git fetch origin pull/6528/head' to re-verify from raw PR #6528 blobs "
                f"(CI tests validate the frozen baseline_evidence.json without fetching PR #6528)."
            )
        raise RuntimeError(f"Missing required pinned git object {spec}: {err}")
    raw = proc.stdout
    digest = sha256_bytes(raw)
    if spec in ledger and ledger[spec]["sha256"] != digest:
        raise RuntimeError(f"Non-deterministic read for {spec}")
    ledger[spec] = {"bytes": len(raw), "sha256": digest}
    return raw


def is_empty(val: Any) -> bool:
    if val is None:
        return True
    if isinstance(val, str):
        return not val.strip()
    if isinstance(val, (list, dict)):
        return len(val) == 0
    return False


def count_leaves(obj: Any) -> int:
    if is_empty(obj):
        return 0
    if isinstance(obj, dict):
        return sum(count_leaves(v) for v in obj.values())
    if isinstance(obj, list):
        return sum(count_leaves(v) for v in obj)
    return 1


def verify_cross_arm_trajectory(ledger: dict[str, dict[str, Any]]) -> dict[str, Any]:
    arms = [
        ("v4_api", "data/d4d_concatenated/claudecode_agent/2026-08-13_claude-opus-5-api-generic-v4_rep{r}/{p}_d4d.yaml", ["AI_READI", "CHORUS", "CM4AI", "VOICE"], [1, 2, 3]),
        ("v5_api", "data/d4d_concatenated/claudecode_agent/2026-08-22c_claude-opus-5-api-generic-v5_rep{r}/{p}_d4d.yaml", ["AI_READI", "CHORUS", "CM4AI", "VOICE"], [1, 2, 3]),
        ("v5_agentic", "data/d4d_concatenated/claudecode_agent/2026-08-24_claude-opus-5-claudecode-generic-v5_rep{r}/{p}_d4d.yaml", ["AI_READI", "CHORUS", "CM4AI", "VOICE"], [1, 2, 3]),
        ("v6_agentic", "data/d4d_concatenated/claudecode_agent/2026-08-28_claude-opus-5-claudecode-generic-v6_rep{r}/{p}_d4d.yaml", ["AI_READI", "CHORUS", "CM4AI", "VOICE"], [1, 2, 3]),
        ("v7_api", "data/d4d_concatenated/claudecode_agent/2026-09-01_claude-opus-5-api-generic-v7_rep{r}/{p}_d4d.yaml", ["AI_READI", "CHORUS", "CM4AI", "VOICE"], [1, 2, 3]),
        ("v8_api", "V8_SPECIAL", ["AI_READI", "CHORUS", "CM4AI", "VOICE"], [1, 2, 3]),
        ("v9_api_canary", "data/d4d_concatenated/claudecode_api/2026-09-12_claude-opus-5-api-generic-v9_rep{r}/{p}_d4d.yaml", ["CHORUS"], [1]),
        ("v10_api_arch_20a", "data/ATTIC/d4d_concatenated_archived/claudecode_api/2026-10-20a_claude-opus-5-api-generic-v10_rep{r}/{p}_d4d.yaml", ["CHORUS"], [1]),
        ("v10_api_arch_22a", "data/ATTIC/d4d_concatenated_archived/claudecode_api/2026-10-22a_claude-opus-5-api-generic-v10_rep{r}/{p}_d4d.yaml", ["CHORUS"], [1]),
        ("v9_agentic_22b", "data/d4d_concatenated/claudecode_agent/2026-11-22b_claude-opus-5-5-claudecode-generic-v9_rep{r}/{p}_d4d.yaml", ["AI_READI", "CHORUS", "CM4AI", "VOICE", "VOICE_PEDIATRIC"], [1, 2, 3]),
        ("v9_release_25c", "data/d4d_concatenated/claudecode_release/2026-11-25c_claude-fable-5-2-claudecode-generic-v9_rep{r}/{p}_d4d.yaml", ["AI_READI", "CHORUS", "CM4AI", "VOICE", "VOICE_PEDIATRIC"], [1, 2, 3]),
    ]
    out: dict[str, Any] = {}
    for arm_name, tmpl, projects, reps in arms:
        arm_rows: dict[str, list[dict[str, Any]]] = {}
        for p in projects:
            rep_list = []
            for r in reps:
                if tmpl == "V8_SPECIAL":
                    prefix = "2026-09-04f" if p in ("CHORUS", "VOICE") else "2026-09-04g"
                    rel = f"data/d4d_concatenated/claudecode_api/{prefix}_claude-opus-5-api-generic-v8_rep{r}/{p}_d4d.yaml"
                else:
                    rel = tmpl.format(r=r, p=p)
                raw = git_show_strict(MAIN_COMMIT, rel, ledger)
                doc = yaml.safe_load(raw)
                if not isinstance(doc, dict):
                    raise RuntimeError(f"Expected YAML mapping in {rel}")
                slots = sorted(k for k, v in doc.items() if k != "source_caveats" and not is_empty(v))
                rep_list.append({
                    "rep": r,
                    "path": rel,
                    "top_slots_excl_caveats": len(slots),
                    "raw_leaves": count_leaves(doc),
                })
            arm_rows[p] = rep_list
        out[arm_name] = arm_rows
    return out


def verify_pr6528_transitions(ledger: dict[str, dict[str, Any]]) -> dict[str, Any]:
    raw = git_show_strict(
        PR6528_COMMIT,
        "notes/v9_coverage_diagnosis_20261202/metrics-v2/full/slot_transitions.tsv",
        ledger,
    )
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8")), delimiter="\t")
    summary: dict[str, dict[str, dict[str, list[str]]]] = {}
    for row in reader:
        target = row["after"]
        proj = row["project"]
        b = int(row["before_populated_replicates"])
        a = int(row["after_populated_replicates"])
        s = row["slot"]
        bucket = summary.setdefault(target, {}).setdefault(
            proj,
            {"all_three_lost_3_to_0": [], "other_zero_in_target": [], "intermittent_lower": [], "gained": []},
        )
        if b == 3 and a == 0:
            bucket["all_three_lost_3_to_0"].append(s)
        elif b > a and a == 0:
            bucket["other_zero_in_target"].append(f"{s} ({b}->0)")
        elif b > a and a > 0:
            bucket["intermittent_lower"].append(f"{s} ({b}->{a})")
        elif a > b:
            bucket["gained"].append(f"{s} ({b}->{a})")
    return summary


def verify_runtime_v3(ledger: dict[str, dict[str, Any]]) -> dict[str, Any]:
    raw = git_show_strict(
        PR6528_COMMIT,
        "notes/v9_coverage_diagnosis_20261202/runtime/cohort-inventory-v3.json",
        ledger,
    )
    inv = json.loads(raw.decode("utf-8"))
    by_cp: dict[str, dict[str, list[dict[str, Any]]]] = defaultdict(lambda: defaultdict(list))
    for rec in inv["records"]:
        cohort = rec["cohort"]
        proj = rec["run"]["project"]
        if cohort == "v8_api":
            by_cp[cohort][proj].append({
                "rep": rec["run"]["replicate"],
                "schema_version": rec["schema"]["declared_version"],
                "schema_sha256": rec["schema"]["full_sha256"][:12],
                "api_usage_calls": len(rec.get("api_usage") or []),
            })
        else:
            tr = rec["transcript"]
            term = (tr.get("terminal_results") or [{}])[0]
            msg_cnt = tr.get("unique_message_count")
            out_lb = tr.get("largest_observed_message_snapshot_output_tokens_lower_bound")
            turns = term.get("num_turns")
            dur_ms = term.get("duration_ms")
            if msg_cnt is None or turns is None or dur_ms is None:
                raise RuntimeError(f"Unexpected None runtime metric for {cohort}/{proj}")
            by_cp[cohort][proj].append({
                "rep": rec["run"]["replicate"],
                "num_turns": turns,
                "unique_message_count": msg_cnt,
                "duration_min": round(dur_ms / 60000.0, 2),
                "largest_msg_out_tokens_lb": out_lb,
                "compactions": len(tr.get("explicit_compaction_events") or []),
                "malformed_lines": tr.get("malformed_lines", 0),
            })
    return {c: dict(ps) for c, ps in by_cp.items()}


def verify_release_reviews(ledger: dict[str, dict[str, Any]]) -> dict[str, Any]:
    tsv_raw = git_show_strict(MAIN_COMMIT, "notes/release_series_2026-11-25/content_reviews.tsv", ledger)
    tsv_rows = list(csv.DictReader(io.StringIO(tsv_raw.decode("utf-8")), delimiter="\t"))
    if len(tsv_rows) != 15:
        raise RuntimeError(f"Expected 15 rows in content_reviews.tsv, found {len(tsv_rows)}")

    tsv_adverse_total = 0
    yaml_adverse_total = 0
    by_verdict: Counter[str] = Counter()
    by_rule: Counter[str] = Counter()
    per_record = []

    adverse_verdicts = {"violated", "weak", "missed_content", "unsupported", "contradicted", "inconsistent"}
    for row in tsv_rows:
        proj = row["project"]
        rep = row["replicate"]
        tsv_adv = int(row["adverse"])
        tsv_adverse_total += tsv_adv
        rel = f"data/d4d_concatenated/claudecode_release_core/2026-11-25c_claude-fable-5-2-claudecode-generic-v9_rep{rep}/{proj}_review.yaml"
        rev_raw = git_show_strict(MAIN_COMMIT, rel, ledger)
        if sha256_bytes(rev_raw) != row["review_sha256"]:
            raise RuntimeError(f"Review SHA mismatch for {rel}")
        rev = yaml.safe_load(rev_raw)
        items = [it for it in rev["items"] if it.get("verdict") in adverse_verdicts]
        if len(items) != tsv_adv:
            raise RuntimeError(f"Adverse count mismatch on {proj} rep{rep}: tsv={tsv_adv} yaml={len(items)}")
        yaml_adverse_total += len(items)
        for it in items:
            by_verdict[it["verdict"]] += 1
            key = "slot_receipted" if str(it["id"]).startswith("slot-") else str(it["id"])
            by_rule[f"{key}:{it['verdict']}"] += 1
        per_record.append({"project": proj, "rep": int(rep), "adverse": len(items)})

    if tsv_adverse_total != 40 or yaml_adverse_total != 40:
        raise RuntimeError(f"Expected 40 adverse verdicts, got tsv={tsv_adverse_total}, yaml={yaml_adverse_total}")

    return {
        "records": len(tsv_rows),
        "total_adverse_verdicts": yaml_adverse_total,
        "by_verdict": dict(by_verdict),
        "by_item_and_verdict": dict(by_rule.most_common()),
        "per_record": per_record,
        "note": "Total counts adverse review verdicts; overlapping rules can charge the same record entry.",
    }


def verify_full_schema_diff(ledger: dict[str, dict[str, Any]]) -> dict[str, Any]:
    raw8 = git_show_strict(SCHEMA_V8_COMMIT, SCHEMA_REL, ledger)
    raw9 = git_show_strict(SCHEMA_V9_COMMIT, SCHEMA_REL, ledger)
    sv8 = SchemaView(raw8.decode("utf-8"))
    sv9 = SchemaView(raw9.decode("utf-8"))

    # Find all classes reachable from Dataset in either schema
    def reachable(sv: SchemaView, start: str) -> tuple[set[str], set[str]]:
        classes, enums = set(), set()
        stack = [start]
        all_c = set(sv.all_classes())
        all_e = set(sv.all_enums())
        while stack:
            cname = stack.pop()
            if cname in classes or cname not in all_c:
                continue
            classes.add(cname)
            for sl in sv.class_induced_slots(cname):
                r = sl.range
                if r in all_c and r not in classes:
                    stack.append(r)
                elif r in all_e:
                    enums.add(r)
        return classes, enums

    c8, e8 = reachable(sv8, "Dataset")
    c9, e9 = reachable(sv9, "Dataset")

    def slot_sig(sl: Any) -> dict[str, Any]:
        anns = {}
        raw_anns = getattr(sl, "annotations", None)
        if raw_anns:
            ann_items = raw_anns.items() if isinstance(raw_anns, dict) else raw_anns._items()
            for k, v in ann_items:
                anns[str(k)] = str(getattr(v, "value", v))
        examples = [str(getattr(ex, "value", ex)) for ex in (getattr(sl, "examples", None) or [])]
        return {
            "range": sl.range,
            "multivalued": bool(sl.multivalued),
            "required": bool(sl.required),
            "inlined": sl.inlined,
            "inlined_as_list": sl.inlined_as_list,
            "description": sl.description,
            "pattern": sl.pattern,
            "deprecated": sl.deprecated,
            "annotations": anns,
            "examples": examples,
        }

    root_diffs = {}
    nested_diffs = {}
    for cname in sorted(c8 & c9):
        s8 = {s.name: slot_sig(s) for s in sv8.class_induced_slots(cname)}
        s9 = {s.name: slot_sig(s) for s in sv9.class_induced_slots(cname)}
        added = sorted(set(s9) - set(s8))
        removed = sorted(set(s8) - set(s9))
        changed = {}
        for sname in sorted(set(s8) & set(s9)):
            ch_keys = [k for k in s8[sname] if s8[sname][k] != s9[sname][k]]
            if ch_keys:
                changed[sname] = ch_keys
        if added or removed or changed:
            entry = {"added_slots": added, "removed_slots": removed, "changed_slots": changed}
            if cname == "Dataset":
                root_diffs = entry
            else:
                nested_diffs[cname] = entry

    def raw_anns_dict(obj: Any) -> dict[str, str]:
        anns: dict[str, str] = {}
        raw_anns = getattr(obj, "annotations", None)
        if raw_anns:
            ann_items = raw_anns.items() if isinstance(raw_anns, dict) else raw_anns._items()
            for k, v in ann_items:
                anns[str(k)] = str(getattr(v, "value", v))
        return anns

    class_meta_diffs = {}
    for cname in sorted(c8 & c9):
        co8, co9 = sv8.get_class(cname), sv9.get_class(cname)
        ch = []
        if co8.description != co9.description:
            ch.append("description")
        if raw_anns_dict(co8) != raw_anns_dict(co9):
            ch.append("annotations")
        if ch:
            class_meta_diffs[cname] = ch

    enum_diffs = {}
    for ename in sorted(e8 & e9):
        eo8, eo9 = sv8.get_enum(ename), sv9.get_enum(ename)
        p8 = eo8.permissible_values or {}
        p9 = eo9.permissible_values or {}
        added_pv = sorted(set(p9) - set(p8))
        removed_pv = sorted(set(p8) - set(p9))
        desc_changed = [
            pv for pv in sorted(set(p8) & set(p9))
            if (p8[pv].description, p8[pv].meaning, raw_anns_dict(p8[pv]))
            != (p9[pv].description, p9[pv].meaning, raw_anns_dict(p9[pv]))
        ]
        enum_meta_changed = []
        if eo8.description != eo9.description:
            enum_meta_changed.append("description")
        if raw_anns_dict(eo8) != raw_anns_dict(eo9):
            enum_meta_changed.append("annotations")
        if added_pv or removed_pv or desc_changed or enum_meta_changed:
            enum_diffs[ename] = {
                "enum_meta_changed": enum_meta_changed,
                "added_pvs": added_pv,
                "removed_pvs": removed_pv,
                "changed_pv_desc_or_meaning": desc_changed,
            }

    return {
        "v8_commit": SCHEMA_V8_COMMIT,
        "v9_commit": SCHEMA_V9_COMMIT,
        "v8_version": sv8.schema.version,
        "v9_version": sv9.schema.version,
        "reachable_classes_v8": len(c8),
        "reachable_classes_v9": len(c9),
        "added_classes": sorted(c9 - c8),
        "removed_classes": sorted(c8 - c9),
        "reachable_enums_v8": len(e8),
        "reachable_enums_v9": len(e9),
        "added_enums": sorted(e9 - e8),
        "removed_enums": sorted(e8 - e9),
        "dataset_root_slot_count": len(sv9.class_induced_slots("Dataset")),
        "dataset_root_diffs": root_diffs,
        "nested_class_diffs_count": len(nested_diffs),
        "nested_class_diffs": nested_diffs,
        "class_meta_diffs": class_meta_diffs,
        "enum_diffs": enum_diffs,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=None, help="JSON output path (refuses overwrite unless --overwrite is passed)")
    parser.add_argument("--overwrite", action="store_true", help="Allow overwriting an existing --out file")
    args = parser.parse_args()

    ledger: dict[str, dict[str, Any]] = {}
    result = {
        "kind": "phase0_baseline_evidence_verification",
        "version": 1,
        "pinned_commits": {
            "main": MAIN_COMMIT,
            "pr6528": PR6528_COMMIT,
            "schema_v8": SCHEMA_V8_COMMIT,
            "schema_v9": SCHEMA_V9_COMMIT,
        },
        "cross_arm_trajectory": verify_cross_arm_trajectory(ledger),
        "pr6528_transitions": verify_pr6528_transitions(ledger),
        "runtime_v3_metrics": verify_runtime_v3(ledger),
        "release_content_reviews": verify_release_reviews(ledger),
        "full_schema_diff": verify_full_schema_diff(ledger),
        "input_blob_count": len(ledger),
        "inputs": ledger,
    }

    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        mode = "w" if args.overwrite else "x"
        with args.out.open(mode, encoding="utf-8") as fh:
            json.dump(result, fh, indent=2, sort_keys=True)
            fh.write("\n")

    # Compact console summary
    rev = result["release_content_reviews"]
    sd = result["full_schema_diff"]
    tr = result["pr6528_transitions"]["v9_release"]
    print(f"Verified {len(ledger)} pinned git blobs (0 missing, 0 hash mismatches).")
    print(f"Release content reviews: {rev['total_adverse_verdicts']} adverse verdicts across {rev['records']} records -> {rev['by_verdict']}")
    print("v8_api -> v9_release transition buckets:")
    for p in ("CHORUS", "CM4AI", "VOICE", "AI_READI"):
        b = tr[p]
        print(
            f"  {p:<9} 3->0={len(b['all_three_lost_3_to_0']):>2}  "
            f"other->0={len(b['other_zero_in_target']):>2}  "
            f"intermittent={len(b['intermittent_lower']):>2}  "
            f"gained={len(b['gained']):>2}"
        )
    print(
        f"Full induced schema diff ({sd['v8_version']} -> {sd['v9_version']}): "
        f"reachable_classes={sd['reachable_classes_v8']}->{sd['reachable_classes_v9']} (+{sd['added_classes']} -{sd['removed_classes']}), "
        f"Dataset root changed={sd['dataset_root_diffs'].get('changed_slots')}, "
        f"nested classes with diffs={sd['nested_class_diffs_count']}, "
        f"enums with diffs={len(sd['enum_diffs'])}"
    )
    for cname, info in sd["nested_class_diffs"].items():
        print(f"  nested class {cname}: {info['changed_slots']}")
    for ename, info in sd["enum_diffs"].items():
        print(f"  enum {ename}: {info}")
    print("Runtime v3 metrics (CHORUS & CM4AI):")
    for cohort in ("v9_agentic", "v9_release"):
        for proj in ("CHORUS", "CM4AI"):
            rows = result["runtime_v3_metrics"][cohort][proj]
            print(f"  {cohort:<11} {proj:<7} turns={[r['num_turns'] for r in rows]} msgs={[r['unique_message_count'] for r in rows]} dur_min={[r['duration_min'] for r in rows]} max_out_lb={[r['largest_msg_out_tokens_lb'] for r in rows]}")


if __name__ == "__main__":
    main()
