#!/usr/bin/env python3
"""Strict integrity verifier and machine-assisted pre-scorer for Recall Benchmark v1.

Purpose:
  1. Mechanically verify every adjudication YAML in
     notes/v9_recall_benchmark_v1_20261202/ against:
       - pinned source bundles & chunk manifests (SHA-256 + MD5 on disk and at
         pinned origin/main commit 936158f3925b4da5cb896f9d27e2c667e21f093a),
       - exact whitespace-normalized verbatim quote presence inside each cited
         chunk_id and 1-based inclusive line span,
       - induced LinkML Dataset slots in data_sheets_schema_all.yaml (3.2.1),
       - closed disposition / split / origin / operational_status enums and
         required fields.
  2. Run transparent, non-certifying machine-assisted pre-scoring against pinned
     baseline cohorts (v8_api, v9_api_canary, v9_agentic_22b, v9_release_25c,
     and archived v10_api diagnostic records) across three orthogonal metrics
     (Supported-Fact Recall, Structured-Slot Placement, Negative-Trap Avoidance),
     strictly separating diagnostic vs held_out splits and excluded
     disputed_destination / unresolved items.
  3. Optionally emit a deterministic SHA-256 freeze manifest for Benchmark v1.

Inputs:
  - notes/v9_recall_benchmark_v1_20261202/{chorus,cm4ai}_adjudication_v1.yaml
  - data/preprocessed/concatenated/{CHORUS,CM4AI}_preprocessed.txt
  - data/preprocessed/chunks/{CHORUS,CM4AI}_chunks.yaml
  - src/data_sheets_schema/schema/data_sheets_schema_all.yaml
  - Pinned historical D4D YAML blobs at commit 936158f3925b4da5cb896f9d27e2c667e21f093a

Outputs:
  - Verification summary to stdout (non-zero exit on any integrity failure).
  - Optional pre-score JSON (--out) and freeze manifest (--write-manifest).

Serves: Issue #6524 / PR #6528 / Phase 0 Diagnostic Benchmark v1.
Date: 2026-12-02
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import yaml
from linkml_runtime.utils.schemaview import SchemaView

sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parents[2]
BENCH_DIR = ROOT / "notes" / "v9_recall_benchmark_v1_20261202"
MAIN_COMMIT = "936158f3925b4da5cb896f9d27e2c667e21f093a"
PR6528_COMMIT = "7d9f301dd48a0314f814439cc73727027aef2b39"
SCHEMA_REL = "src/data_sheets_schema/schema/data_sheets_schema_all.yaml"

PROJECT_BENCH_FILES = {
    "CHORUS": BENCH_DIR / "chorus_adjudication_v1.yaml",
    "CM4AI": BENCH_DIR / "cm4ai_adjudication_v1.yaml",
}

VALID_SPLITS = {"diagnostic", "held_out"}
VALID_ORIGINS = {"historical_transition", "source_first", "negative_trap"}
VALID_DISPOSITIONS = {
    "supported_structured",
    "supported_prose_or_structured",
    "supported_nested_resource",
    "supported_conditional_on_status",
    "must_omit_inference",
    "must_omit_wrong_scope_or_absence",
    "disputed_destination",
    "unresolved",
}
VALID_OP_STATUS = {"current", "planned", "in_progress", "historical", "unstated"}

RECALL_DISPOSITIONS = {
    "supported_structured",
    "supported_prose_or_structured",
    "supported_nested_resource",
    "supported_conditional_on_status",
}
TRAP_DISPOSITIONS = {
    "must_omit_inference",
    "must_omit_wrong_scope_or_absence",
}

BASELINE_ARMS: dict[str, dict[str, list[str]]] = {
    "CHORUS": {
        "v8_api": [
            "data/d4d_concatenated/claudecode_api/2026-09-04f_claude-opus-5-api-generic-v8_rep1/CHORUS_d4d.yaml",
            "data/d4d_concatenated/claudecode_api/2026-09-04f_claude-opus-5-api-generic-v8_rep2/CHORUS_d4d.yaml",
            "data/d4d_concatenated/claudecode_api/2026-09-04f_claude-opus-5-api-generic-v8_rep3/CHORUS_d4d.yaml",
        ],
        "v9_api_canary": [
            "data/d4d_concatenated/claudecode_api/2026-09-12_claude-opus-5-api-generic-v9_rep1/CHORUS_d4d.yaml",
        ],
        "v10_api_archived": [
            "data/ATTIC/d4d_concatenated_archived/claudecode_api/2026-10-20a_claude-opus-5-api-generic-v10_rep1/CHORUS_d4d.yaml",
            "data/ATTIC/d4d_concatenated_archived/claudecode_api/2026-10-22a_claude-opus-5-api-generic-v10_rep1/CHORUS_d4d.yaml",
        ],
        "v9_agentic_22b": [
            "data/d4d_concatenated/claudecode_agent/2026-11-22b_claude-opus-5-5-claudecode-generic-v9_rep1/CHORUS_d4d.yaml",
            "data/d4d_concatenated/claudecode_agent/2026-11-22b_claude-opus-5-5-claudecode-generic-v9_rep2/CHORUS_d4d.yaml",
            "data/d4d_concatenated/claudecode_agent/2026-11-22b_claude-opus-5-5-claudecode-generic-v9_rep3/CHORUS_d4d.yaml",
        ],
        "v9_release_25c": [
            "data/d4d_concatenated/claudecode_release/2026-11-25c_claude-fable-5-2-claudecode-generic-v9_rep1/CHORUS_d4d.yaml",
            "data/d4d_concatenated/claudecode_release/2026-11-25c_claude-fable-5-2-claudecode-generic-v9_rep2/CHORUS_d4d.yaml",
            "data/d4d_concatenated/claudecode_release/2026-11-25c_claude-fable-5-2-claudecode-generic-v9_rep3/CHORUS_d4d.yaml",
        ],
    },
    "CM4AI": {
        "v8_api": [
            "data/d4d_concatenated/claudecode_api/2026-09-04g_claude-opus-5-api-generic-v8_rep1/CM4AI_d4d.yaml",
            "data/d4d_concatenated/claudecode_api/2026-09-04g_claude-opus-5-api-generic-v8_rep2/CM4AI_d4d.yaml",
            "data/d4d_concatenated/claudecode_api/2026-09-04g_claude-opus-5-api-generic-v8_rep3/CM4AI_d4d.yaml",
        ],
        "v9_agentic_22b": [
            "data/d4d_concatenated/claudecode_agent/2026-11-22b_claude-opus-5-5-claudecode-generic-v9_rep1/CM4AI_d4d.yaml",
            "data/d4d_concatenated/claudecode_agent/2026-11-22b_claude-opus-5-5-claudecode-generic-v9_rep2/CM4AI_d4d.yaml",
            "data/d4d_concatenated/claudecode_agent/2026-11-22b_claude-opus-5-5-claudecode-generic-v9_rep3/CM4AI_d4d.yaml",
        ],
        "v9_release_25c": [
            "data/d4d_concatenated/claudecode_release/2026-11-25c_claude-fable-5-2-claudecode-generic-v9_rep1/CM4AI_d4d.yaml",
            "data/d4d_concatenated/claudecode_release/2026-11-25c_claude-fable-5-2-claudecode-generic-v9_rep2/CM4AI_d4d.yaml",
            "data/d4d_concatenated/claudecode_release/2026-11-25c_claude-fable-5-2-claudecode-generic-v9_rep3/CM4AI_d4d.yaml",
        ],
    },
}


def sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def md5_bytes(raw: bytes) -> str:
    return hashlib.md5(raw).hexdigest()


def norm_ws(text: str) -> str:
    return re.sub(r"[\s\u00a0]+", " ", text).strip()


def git_show_strict(commit: str, rel_path: str) -> bytes:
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
        raise RuntimeError(f"Missing pinned git blob {spec}: {err}")
    return proc.stdout


def load_dataset_slots() -> set[str]:
    sv = SchemaView(str(ROOT / SCHEMA_REL))
    return {sl.name for sl in sv.class_induced_slots("Dataset")}


def is_empty(val: Any) -> bool:
    if val is None:
        return True
    if isinstance(val, str):
        return not val.strip()
    if isinstance(val, (list, dict)):
        return len(val) == 0
    return False


def flatten_text(obj: Any) -> str:
    if obj is None:
        return ""
    if isinstance(obj, bool):
        return "true" if obj else "false"
    if isinstance(obj, (int, float)):
        return str(obj)
    if isinstance(obj, str):
        return obj
    if isinstance(obj, list):
        return " ".join(flatten_text(x) for x in obj)
    if isinstance(obj, dict):
        return " ".join(f"{k} {flatten_text(v)}" for k, v in obj.items())
    return str(obj)


def matches_groups(text: str, groups: list[list[str]]) -> bool:
    hay = norm_ws(text).lower()
    if not hay:
        return False
    for grp in groups:
        if not any(norm_ws(term).lower() in hay for term in grp):
            return False
    return True


def verify_benchmark_file(path: Path, dataset_slots: set[str]) -> tuple[dict[str, Any], list[str], dict[str, Any]]:
    errors: list[str] = []
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    proj = data.get("project")

    if data.get("benchmark_version") != 1:
        errors.append(f"{path.name}: expected benchmark_version == 1")
    if data.get("pinned_main_commit") != MAIN_COMMIT:
        errors.append(f"{path.name}: pinned_main_commit mismatch")
    if data.get("pinned_pr6528_commit") != PR6528_COMMIT:
        errors.append(f"{path.name}: pinned_pr6528_commit mismatch")

    # Verify bundle on disk and at MAIN_COMMIT
    bmeta = data["bundle"]
    brel = bmeta["path"]
    bdisk = (ROOT / brel).read_bytes()
    bgit = git_show_strict(MAIN_COMMIT, brel)
    if bdisk != bgit:
        errors.append(f"{proj}: bundle on disk differs from pinned commit {MAIN_COMMIT}")
    if sha256_bytes(bdisk) != bmeta["sha256"]:
        errors.append(f"{proj}: bundle sha256 mismatch (disk={sha256_bytes(bdisk)}, yaml={bmeta['sha256']})")
    if md5_bytes(bdisk) != bmeta["md5"]:
        errors.append(f"{proj}: bundle md5 mismatch (disk={md5_bytes(bdisk)}, yaml={bmeta['md5']})")
    blines = bdisk.decode("utf-8").splitlines()
    if len(blines) != bmeta["lines"]:
        errors.append(f"{proj}: bundle lines mismatch (disk={len(blines)}, yaml={bmeta['lines']})")
    if len(bdisk) != bmeta["bytes"]:
        errors.append(f"{proj}: bundle bytes mismatch (disk={len(bdisk)}, yaml={bmeta['bytes']})")

    # Verify chunk manifest on disk and at MAIN_COMMIT
    cmeta = data["chunk_manifest"]
    crel = cmeta["path"]
    cdisk = (ROOT / crel).read_bytes()
    cgit = git_show_strict(MAIN_COMMIT, crel)
    if cdisk != cgit:
        errors.append(f"{proj}: chunk manifest on disk differs from pinned commit {MAIN_COMMIT}")
    if sha256_bytes(cdisk) != cmeta["sha256"]:
        errors.append(f"{proj}: chunk manifest sha256 mismatch (disk={sha256_bytes(cdisk)}, yaml={cmeta['sha256']})")
    cm_yaml = yaml.safe_load(cdisk.decode("utf-8"))
    chunks_by_id = {c["id"]: c for c in cm_yaml["chunks"]}
    if len(chunks_by_id) != cmeta["chunk_count"]:
        errors.append(f"{proj}: chunk_count mismatch")

    seen_ids: set[str] = set()
    items = data.get("items") or []
    counts_by_split_disp: Counter[tuple[str, str]] = Counter()
    quote_count = 0

    for item in items:
        iid = item.get("id", "<missing-id>")
        if iid in seen_ids:
            errors.append(f"{proj}/{iid}: duplicate item id")
        seen_ids.add(iid)

        split = item.get("split")
        origin = item.get("origin")
        disp = item.get("disposition")
        op_status = item.get("operational_status")
        if split not in VALID_SPLITS:
            errors.append(f"{proj}/{iid}: invalid split {split!r}")
        if origin not in VALID_ORIGINS:
            errors.append(f"{proj}/{iid}: invalid origin {origin!r}")
        if disp not in VALID_DISPOSITIONS:
            errors.append(f"{proj}/{iid}: invalid disposition {disp!r}")
        if op_status not in VALID_OP_STATUS:
            errors.append(f"{proj}/{iid}: invalid operational_status {op_status!r}")
        if not item.get("fact_summary") or not item.get("rationale"):
            errors.append(f"{proj}/{iid}: missing fact_summary or rationale")

        counts_by_split_disp[(str(split), str(disp))] += 1

        # Validate schema slots
        for list_field in ("allowed_structured_slots", "acceptable_prose_slots", "forbidden_slots"):
            for sl in item.get(list_field) or []:
                if sl not in dataset_slots:
                    errors.append(f"{proj}/{iid}: {list_field} contains invalid Dataset slot {sl!r}")

        hist_slot = item.get("historical_slot")
        if hist_slot and hist_slot not in dataset_slots:
            errors.append(f"{proj}/{iid}: historical_slot {hist_slot!r} is not a valid Dataset slot")

        # Validate evidence quotes against exact chunk & line span
        ev_list = item.get("evidence")
        if not isinstance(ev_list, list):
            errors.append(f"{proj}/{iid}: evidence must be a list")
            ev_list = []
        if len(ev_list) == 0:
            if item.get("referent_scope") != "datasheet_metadata" or not item.get("schema_evidence"):
                errors.append(f"{proj}/{iid}: empty evidence only permitted for referent_scope=datasheet_metadata with schema_evidence")
        for idx, ev in enumerate(ev_list):
            cid = ev.get("chunk_id")
            if cid not in chunks_by_id:
                errors.append(f"{proj}/{iid}/ev[{idx}]: unknown chunk_id {cid!r}")
                continue
            cstart, cend = chunks_by_id[cid]["lines"]
            lspan = ev.get("lines")
            if not (isinstance(lspan, list) and len(lspan) == 2 and all(isinstance(x, int) for x in lspan)):
                errors.append(f"{proj}/{iid}/ev[{idx}]: invalid lines {lspan!r}")
                continue
            lstart, lend = lspan
            if not (cstart <= lstart <= lend <= cend):
                errors.append(
                    f"{proj}/{iid}/ev[{idx}]: lines [{lstart}, {lend}] outside chunk {cid} [{cstart}, {cend}]"
                )
                continue
            quote = ev.get("quote", "")
            if not quote.strip():
                errors.append(f"{proj}/{iid}/ev[{idx}]: empty quote")
                continue
            span_text = norm_ws(" ".join(blines[lstart - 1 : lend]))
            qnorm = norm_ws(quote)
            if qnorm not in span_text:
                errors.append(
                    f"{proj}/{iid}/ev[{idx}]: quote NOT verbatim substring of {cid} lines [{lstart}, {lend}].\n"
                    f"  quote: {qnorm[:180]!r}\n"
                    f"  span:  {span_text[:240]!r}"
                )
            else:
                quote_count += 1

        # Validate match_spec / trap_spec requirements
        if disp in TRAP_DISPOSITIONS:
            ts = item.get("trap_spec")
            if not isinstance(ts, dict) or not ts:
                errors.append(f"{proj}/{iid}: negative trap missing trap_spec")
            else:
                for sl in ts.get("forbid_slot_populated") or []:
                    if sl not in dataset_slots:
                        errors.append(f"{proj}/{iid}: trap_spec.forbid_slot_populated invalid slot {sl!r}")
                for sl in (ts.get("forbid_terms_in_slot") or {}).keys():
                    if sl not in dataset_slots:
                        errors.append(f"{proj}/{iid}: trap_spec.forbid_terms_in_slot invalid slot {sl!r}")
                for dotted in (ts.get("forbid_slot_values") or {}).keys():
                    root_sl = dotted.split(".", 1)[0]
                    if root_sl not in dataset_slots:
                        errors.append(f"{proj}/{iid}: trap_spec.forbid_slot_values invalid root slot {root_sl!r}")
                for expr in ts.get("forbid_nested_key_populated") or []:
                    root_sl = expr.split("[", 1)[0]
                    if root_sl not in dataset_slots:
                        errors.append(f"{proj}/{iid}: trap_spec.forbid_nested_key_populated invalid root slot {root_sl!r}")
        else:
            ms = item.get("match_spec")
            if not isinstance(ms, dict) or not ms.get("any_terms_all_groups"):
                errors.append(f"{proj}/{iid}: non-trap item missing match_spec.any_terms_all_groups")

    summary = {
        "project": proj,
        "total_items": len(items),
        "verified_quotes": quote_count,
        "by_split_and_disposition": {
            f"{sp}:{dp}": cnt for (sp, dp), cnt in sorted(counts_by_split_disp.items())
        },
        "denominators": compute_denominators(items),
    }
    return data, errors, summary


def is_in_placement_denom(item: dict[str, Any]) -> bool:
    disp = item["disposition"]
    if disp in {"supported_structured", "supported_nested_resource"}:
        return True
    if disp == "supported_conditional_on_status" and bool(item.get("allowed_structured_slots")):
        return True
    return False


def compute_denominators(items: list[dict[str, Any]]) -> dict[str, dict[str, int]]:
    out: dict[str, dict[str, int]] = {}
    for sp in ("diagnostic", "held_out"):
        sp_items = [it for it in items if it["split"] == sp]
        out[sp] = {
            "total": len(sp_items),
            "recall_denom": sum(1 for it in sp_items if it["disposition"] in RECALL_DISPOSITIONS),
            "placement_denom": sum(1 for it in sp_items if is_in_placement_denom(it)),
            "negative_trap_denom": sum(1 for it in sp_items if it["disposition"] in TRAP_DISPOSITIONS),
            "disputed_destination": sum(1 for it in sp_items if it["disposition"] == "disputed_destination"),
            "unresolved": sum(1 for it in sp_items if it["disposition"] == "unresolved"),
        }
    return out


def eval_trap_item(record: dict[str, Any], item: dict[str, Any]) -> dict[str, Any]:
    ts = item["trap_spec"]
    triggers: list[str] = []

    for sl in ts.get("forbid_slot_populated") or []:
        if sl in record and not is_empty(record[sl]):
            triggers.append(f"slot_populated:{sl}")

    for expr in ts.get("forbid_nested_key_populated") or []:
        m = re.match(r"^([a-z0-9_]+)\[\]\.([a-z0-9_]+)$", expr)
        if not m:
            raise ValueError(f"Unsupported nested expression: {expr}")
        root_sl, sub_k = m.group(1), m.group(2)
        val = record.get(root_sl)
        if isinstance(val, list):
            for idx, entry in enumerate(val):
                if isinstance(entry, dict) and sub_k in entry and not is_empty(entry[sub_k]):
                    triggers.append(f"nested_key_populated:{root_sl}[{idx}].{sub_k}")

    for dotted, bad_vals in (ts.get("forbid_slot_values") or {}).items():
        parts = dotted.split(".")
        cur: Any = record
        for p in parts:
            if isinstance(cur, dict) and p in cur:
                cur = cur[p]
            else:
                cur = None
                break
        if cur is not None and cur in bad_vals:
            triggers.append(f"forbidden_value:{dotted}={cur!r}")

    for sl, terms in (ts.get("forbid_terms_in_slot") or {}).items():
        slot_val = record.get(sl)
        hay = norm_ws(flatten_text(slot_val)).lower()
        for t in terms:
            if norm_ws(t).lower() in hay:
                triggers.append(f"forbidden_term:{sl}~={t!r}")

    return {
        "id": item["id"],
        "split": item["split"],
        "disposition": item["disposition"],
        "status": "trap_triggered" if triggers else "trap_avoided",
        "triggers": triggers,
    }


def eval_positive_item(record: dict[str, Any], item: dict[str, Any], referent_id: str) -> dict[str, Any]:
    groups = item["match_spec"]["any_terms_all_groups"]
    disp = item["disposition"]
    allowed = list(item.get("allowed_structured_slots") or [])
    prose = list(item.get("acceptable_prose_slots") or [])
    rec_id = str(record.get("id") or "")
    ref_consistent = rec_id == referent_id

    matched_structured: list[str] = []
    matched_prose: list[str] = []
    matched_nested_resource = False
    placement_detail = "absent"

    if disp == "supported_nested_resource":
        target_doi = (item.get("resource_match_doi") or "").lower()
        res_list = record.get("resources") or []
        if isinstance(res_list, list):
            for idx, r in enumerate(res_list):
                if not isinstance(r, dict):
                    continue
                r_text = flatten_text(r).lower()
                if target_doi and target_doi not in r_text:
                    continue
                if "created_on" in allowed:
                    if not is_empty(r.get("created_on")) and matches_groups(flatten_text(r.get("created_on")), groups):
                        matched_nested_resource = True
                        matched_structured.append(f"resources[{idx}].created_on")
                elif matches_groups(r_text, groups):
                    matched_nested_resource = True
                    matched_structured.append(f"resources[{idx}]")

        # Also check root allowed slots individually and jointly (e.g., version_access, doi+issued+file_collections)
        root_allowed = [sl for sl in allowed if sl != "resources" and sl in record and not is_empty(record[sl])]
        for sl in root_allowed:
            if matches_groups(flatten_text(record[sl]), groups):
                matched_structured.append(sl)
        if not matched_structured and len(root_allowed) > 1:
            joint_root = " ".join(flatten_text(record[sl]) for sl in root_allowed)
            if matches_groups(joint_root, groups):
                matched_structured.extend(root_allowed)

        # Check root aggregate across allowed slots (for multi-token specs spanning doi+issued+description on single-release root)
        if not matched_structured and not ref_consistent:
            root_agg = " ".join(
                flatten_text(record.get(s))
                for s in ("id", "doi", "version", "issued", "created_on", "citation", "description", "total_file_count", "file_collections", "version_access", "distribution_dates")
                if not is_empty(record.get(s))
            )
            if matches_groups(root_agg, groups):
                matched_structured.append("root_single_release")

        for sl in prose:
            if sl in record and not is_empty(record[sl]) and matches_groups(flatten_text(record[sl]), groups):
                matched_prose.append(sl)

        if matched_nested_resource:
            placement_detail = "present_nested_resource"
        elif matched_structured:
            placement_detail = "present_structured_root" if ref_consistent else "present_single_release_root"
        elif matched_prose:
            placement_detail = "present_prose"
        elif matches_groups(flatten_text(record), groups):
            placement_detail = "present_other_slot"
    else:
        # Evaluate allowed_structured_slots individually and jointly (when item spans multiple allowed slots like funders+creators)
        for sl in allowed:
            if sl in record and not is_empty(record[sl]) and matches_groups(flatten_text(record[sl]), groups):
                matched_structured.append(sl)
        if not matched_structured and len(allowed) > 1:
            present_allowed = [sl for sl in allowed if sl in record and not is_empty(record[sl])]
            if present_allowed:
                joint_text = " ".join(flatten_text(record[sl]) for sl in present_allowed)
                if matches_groups(joint_text, groups):
                    matched_structured.extend(present_allowed)

        for sl in prose:
            if sl in record and not is_empty(record[sl]) and matches_groups(flatten_text(record[sl]), groups):
                matched_prose.append(sl)
        if not matched_prose and len(prose) > 1:
            present_prose = [sl for sl in prose if sl in record and not is_empty(record[sl])]
            if present_prose:
                joint_p = " ".join(flatten_text(record[sl]) for sl in present_prose)
                if matches_groups(joint_p, groups):
                    matched_prose.extend(present_prose)

        if matched_structured:
            placement_detail = "present_structured"
        elif matched_prose:
            placement_detail = "present_prose"
        elif matches_groups(flatten_text(record), groups):
            placement_detail = "present_other_slot"

    recalled = placement_detail != "absent"
    placed_structured = placement_detail in {
        "present_structured",
        "present_nested_resource",
        "present_structured_root",
        "present_single_release_root",
    }
    return {
        "id": item["id"],
        "split": item["split"],
        "disposition": disp,
        "operational_status": item["operational_status"],
        "status": placement_detail,
        "recalled": recalled,
        "placed_structured": placed_structured,
        "matched_structured_slots": matched_structured,
        "matched_prose_slots": matched_prose,
    }


def score_record(record: dict[str, Any], bench: dict[str, Any], rel_path: str) -> dict[str, Any]:
    referent_id = bench["referent"]["id"]
    rec_id = str(record.get("id") or "")
    item_results = []
    for it in bench["items"]:
        if it["disposition"] in TRAP_DISPOSITIONS:
            item_results.append(eval_trap_item(record, it))
        else:
            item_results.append(eval_positive_item(record, it, referent_id))

    by_split: dict[str, Any] = {}
    for sp in ("diagnostic", "held_out"):
        sp_items = [it for it in bench["items"] if it["split"] == sp]
        res_by_id = {r["id"]: r for r in item_results if r["split"] == sp}

        rec_items = [it for it in sp_items if it["disposition"] in RECALL_DISPOSITIONS]
        plc_items = [it for it in sp_items if is_in_placement_denom(it)]
        trp_items = [it for it in sp_items if it["disposition"] in TRAP_DISPOSITIONS]
        dsp_items = [it for it in sp_items if it["disposition"] == "disputed_destination"]
        unr_items = [it for it in sp_items if it["disposition"] == "unresolved"]

        rec_hits = sum(1 for it in rec_items if res_by_id[it["id"]]["recalled"])
        plc_hits = sum(1 for it in plc_items if res_by_id[it["id"]]["placed_structured"])
        trp_avoid = sum(1 for it in trp_items if res_by_id[it["id"]]["status"] == "trap_avoided")
        dsp_hits = sum(1 for it in dsp_items if res_by_id[it["id"]]["recalled"])
        unr_hits = sum(1 for it in unr_items if res_by_id[it["id"]]["recalled"])

        by_split[sp] = {
            "recall": {
                "hits": rec_hits,
                "denom": len(rec_items),
                "rate": round(rec_hits / len(rec_items), 4) if rec_items else None,
            },
            "structured_placement": {
                "hits": plc_hits,
                "denom": len(plc_items),
                "rate": round(plc_hits / len(plc_items), 4) if plc_items else None,
            },
            "negative_trap_avoidance": {
                "avoided": trp_avoid,
                "denom": len(trp_items),
                "rate": round(trp_avoid / len(trp_items), 4) if trp_items else None,
                "triggered_ids": [
                    it["id"] for it in trp_items if res_by_id[it["id"]]["status"] == "trap_triggered"
                ],
            },
            "disputed_destination_present": {"hits": dsp_hits, "denom": len(dsp_items)},
            "unresolved_disclosed": {"hits": unr_hits, "denom": len(unr_items)},
        }

    return {
        "record_path": rel_path,
        "declared_id": rec_id,
        "expected_referent_id": referent_id,
        "referent_consistent": rec_id == referent_id,
        "metrics_by_split": by_split,
        "items": item_results,
    }


def write_freeze_manifest(manifest_path: Path, files: list[Path]) -> dict[str, Any]:
    entries = []
    for p in sorted(files, key=lambda x: str(x.resolve())):
        rp = p.resolve()
        raw = rp.read_bytes()
        entries.append({
            "path": str(rp.relative_to(ROOT)),
            "bytes": len(raw),
            "sha256": sha256_bytes(raw),
        })
    manifest = {
        "benchmark_version": 1,
        "pinned_main_commit": MAIN_COMMIT,
        "pinned_pr6528_commit": PR6528_COMMIT,
        "schema_version": "3.2.1",
        "files": entries,
    }
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return manifest


def main() -> int:
    ap = argparse.ArgumentParser(description="Verify and pre-score Phase 0 Recall Benchmark v1.")
    ap.add_argument(
        "--projects",
        nargs="+",
        choices=sorted(PROJECT_BENCH_FILES.keys()),
        default=sorted(PROJECT_BENCH_FILES.keys()),
        help="Projects to verify and score (use --projects CHORUS for single-project canary).",
    )
    ap.add_argument("--out", type=Path, default=None, help="Output JSON path for pre-scores.")
    ap.add_argument(
        "--write-manifest",
        type=Path,
        default=None,
        help="Write frozen SHA-256 manifest JSON for benchmark artifacts.",
    )
    args = ap.parse_args()

    dataset_slots = load_dataset_slots()
    all_errors: list[str] = []
    verified_benchmarks: dict[str, dict[str, Any]] = {}
    verification_summaries: dict[str, Any] = {}

    for proj in args.projects:
        bpath = PROJECT_BENCH_FILES[proj]
        data, errs, summary = verify_benchmark_file(bpath, dataset_slots)
        all_errors.extend(errs)
        verified_benchmarks[proj] = data
        verification_summaries[proj] = summary

    if all_errors:
        print(f"BENCHMARK VERIFICATION FAILED ({len(all_errors)} errors):", file=sys.stderr)
        for e in all_errors:
            print(f"  - {e}", file=sys.stderr)
        return 1

    print("BENCHMARK INTEGRITY VERIFICATION PASSED (0 errors)")
    for proj, summ in verification_summaries.items():
        d_diag = summ["denominators"]["diagnostic"]
        d_held = summ["denominators"]["held_out"]
        print(
            f"  {proj}: {summ['total_items']} items, {summ['verified_quotes']} exact verbatim quotes | "
            f"diagnostic(recall={d_diag['recall_denom']}, placement={d_diag['placement_denom']}, "
            f"traps={d_diag['negative_trap_denom']}, disputed={d_diag['disputed_destination']}, "
            f"unresolved={d_diag['unresolved']}) | "
            f"held_out(recall={d_held['recall_denom']}, placement={d_held['placement_denom']})"
        )

    # Pre-score pinned baseline cohorts
    scores: dict[str, Any] = {
        "benchmark_version": 1,
        "certifying": False,
        "limitations": (
            "Machine-assisted cue/path pre-scoring is a transparent diagnostic aid only. "
            "It CANNOT certify semantic entailment, exact operational-status/tense qualification, "
            "or subtle scope attribution. Final Phase 1 / Phase 3 pass/fail decisions require "
            "blinded claim-level human/adjudicator review over the per-item outputs."
        ),
        "pinned_main_commit": MAIN_COMMIT,
        "pinned_pr6528_commit": PR6528_COMMIT,
        "verification": verification_summaries,
        "projects": {},
    }

    for proj in args.projects:
        bench = verified_benchmarks[proj]
        proj_scores: dict[str, list[dict[str, Any]]] = {}
        print(f"\nBaseline pre-scores (NON-CERTIFYING diagnostic) — {proj}:")
        for arm_name, paths in BASELINE_ARMS[proj].items():
            arm_results = []
            for rel in paths:
                raw = git_show_strict(MAIN_COMMIT, rel)
                rec = yaml.safe_load(raw.decode("utf-8"))
                res = score_record(rec, bench, rel)
                arm_results.append(res)
                diag = res["metrics_by_split"]["diagnostic"]
                held = res["metrics_by_split"]["held_out"]
                print(
                    f"  {arm_name:16s} {Path(rel).parent.name[-4:]:4s} "
                    f"ref_ok={str(res['referent_consistent']):5s} | "
                    f"diag recall={diag['recall']['hits']:2d}/{diag['recall']['denom']:2d} "
                    f"place={diag['structured_placement']['hits']:2d}/{diag['structured_placement']['denom']:2d} "
                    f"traps={diag['negative_trap_avoidance']['avoided']:2d}/{diag['negative_trap_avoidance']['denom']:2d} "
                    f"trig={diag['negative_trap_avoidance']['triggered_ids']} | "
                    f"held recall={held['recall']['hits']}/{held['recall']['denom']}"
                )
            proj_scores[arm_name] = arm_results
        scores["projects"][proj] = proj_scores

    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(scores, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print(f"\nWrote pre-score diagnostics to {args.out} ({args.out.stat().st_size} bytes)")

    if args.write_manifest is not None:
        freeze_files = [
            BENCH_DIR / "BENCHMARK_SPEC.md",
            BENCH_DIR / "baseline_evidence.json",
            BENCH_DIR / "chorus_adjudication_v1.yaml",
            BENCH_DIR / "cm4ai_adjudication_v1.yaml",
        ]
        if args.out is not None and args.out.exists():
            freeze_files.append(args.out)
        readme = BENCH_DIR / "README.md"
        if readme.exists():
            freeze_files.append(readme)
        m = write_freeze_manifest(args.write_manifest, freeze_files)
        print(f"Wrote freeze manifest to {args.write_manifest} ({len(m['files'])} files)")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
