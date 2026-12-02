#!/usr/bin/env python3
"""Strict integrity verifier and machine-assisted pre-scorer for Recall Benchmark v1.

Purpose:
  1. Mechanically verify every adjudication YAML in
     notes/v9_recall_benchmark_v1_20261202/ against:
       - pinned adjudication authorities on disk vs pinned origin/main commit
         936158f3925b4da5cb896f9d27e2c667e21f093a (schema, source_manifest.yaml,
         notes/adjudication_rulings_2026-09-01.md),
       - pinned source bundles & chunk manifests (SHA-256 + MD5 on disk and at
         pinned origin/main commit),
       - exact whitespace-normalized verbatim quote presence inside each cited
         chunk_id and 1-based inclusive line span,
       - strict zero line-span overlap between diagnostic and held_out evidence,
       - induced LinkML Dataset slots in data_sheets_schema_all.yaml (3.2.1),
       - closed disposition / split / origin / operational_status enums,
         conditional-on-status taxonomy invariant, and trap_spec/match_spec schemas.
  2. Run transparent, non-certifying machine-assisted pre-scoring against pinned
     baseline cohorts across three orthogonal metrics (Supported-Fact Recall,
     Structured-Slot Placement, Negative-Trap Avoidance):
       - defaults to --splits diagnostic (held_out is reserved for explicit
         Phase 3 evaluation via --splits diagnostic held_out),
       - enforces release identity on supported_nested_resource items (root
         single-release slots never receive credit under overarching referents,
         and single-release root matching requires the record's own id/doi to
         match resource_match_doi),
       - evaluates negative traps recursively across root and nested resources[],
       - enforces disallowed_slots and single-slot scoping on conditional items,
       - separates auto_confirmed recall from needs_review / unverified lexical
         mentions and disallowed_slot_hit violations.
  3. Optionally emit a deterministic SHA-256 freeze manifest covering benchmark
     artifacts, executable scripts, tests, and pinned adjudication authorities.

Inputs:
  - notes/v9_recall_benchmark_v1_20261202/{chorus,cm4ai}_adjudication_v1.yaml
  - data/preprocessed/concatenated/{CHORUS,CM4AI}_preprocessed.txt
  - data/preprocessed/chunks/{CHORUS,CM4AI}_chunks.yaml
  - src/data_sheets_schema/schema/data_sheets_schema_all.yaml
  - data/preprocessed/source_manifest.yaml
  - notes/adjudication_rulings_2026-09-01.md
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
from collections import Counter, defaultdict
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
SOURCE_MANIFEST_REL = "data/preprocessed/source_manifest.yaml"
RULINGS_REL = "notes/adjudication_rulings_2026-09-01.md"

PINNED_AUTHORITIES = (
    SCHEMA_REL,
    SOURCE_MANIFEST_REL,
    RULINGS_REL,
)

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
CONDITIONAL_ALLOWED_OP_STATUS = {"planned", "in_progress", "historical"}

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
VALID_TRAP_KEYS = {
    "forbid_slot_populated",
    "forbid_nested_key_populated",
    "forbid_slot_values",
    "forbid_terms_in_slot",
    "forbid_terms_in_nested_key",
    "forbid_route_only_distribution_format",
}
SINGLE_RELEASE_ROOT_SLOTS = {
    "doi",
    "version",
    "issued",
    "created_on",
    "citation",
    "total_file_count",
}
MULTI_RELEASE_SUMMARY_SLOTS = {
    "version_access",
    "distribution_dates",
    "file_collections",
}
NESTED_KEY_RE = re.compile(r"^([a-z0-9_]+)\[\]\.([a-z0-9_]+)$")
DOI_PREFIX_RE = re.compile(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", re.IGNORECASE)
DOI_CANONICAL_RE = re.compile(r"^10\.\d{4,9}/\S+$", re.IGNORECASE)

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


def verify_pinned_authorities() -> list[str]:
    """Verify schema, source_manifest.yaml, and rulings match MAIN_COMMIT byte-for-byte."""
    errors: list[str] = []
    for rel in PINNED_AUTHORITIES:
        fpath = ROOT / rel
        if not fpath.exists():
            errors.append(f"Pinned authority missing on disk: {rel}")
            continue
        disk = fpath.read_bytes()
        pinned = git_show_strict(MAIN_COMMIT, rel)
        if disk != pinned:
            errors.append(
                f"Pinned authority {rel} on disk differs from pinned commit {MAIN_COMMIT} "
                f"(disk={sha256_bytes(disk)[:12]}, pinned={sha256_bytes(pinned)[:12]})"
            )
    return errors


def load_dataset_slots() -> set[str]:
    disk = (ROOT / SCHEMA_REL).read_bytes()
    pinned = git_show_strict(MAIN_COMMIT, SCHEMA_REL)
    if disk != pinned:
        raise RuntimeError(f"{SCHEMA_REL} on disk differs from pinned commit {MAIN_COMMIT}")
    sv = SchemaView(disk.decode("utf-8"))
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


def iter_dataset_nodes(record: dict[str, Any], prefix: str = "") -> list[tuple[str, dict[str, Any]]]:
    """Yield (path_prefix, node) for root Dataset and recursively for nested resources[]."""
    nodes: list[tuple[str, dict[str, Any]]] = [(prefix, record)]
    res_list = record.get("resources")
    if isinstance(res_list, list):
        for idx, entry in enumerate(res_list):
            if isinstance(entry, dict):
                nodes.extend(iter_dataset_nodes(entry, f"{prefix}resources[{idx}]."))
    return nodes


def normalize_doi(raw: Any) -> str | None:
    """Normalize a standalone DOI / DOI CURIE / doi.org URL to canonical lowercase 10.xxxx/suffix."""
    if not isinstance(raw, str):
        return None
    s = norm_ws(raw).strip()
    if not s:
        return None
    s = DOI_PREFIX_RE.sub("", s).strip().rstrip("/")
    if not DOI_CANONICAL_RE.match(s):
        return None
    return s.lower()


def record_matches_doi(node: dict[str, Any], target_doi: str) -> bool:
    """Check whether a Dataset node's own id or doi equals the normalized target_doi exactly."""
    td = normalize_doi(target_doi)
    if not td:
        return False
    for key in ("id", "doi"):
        val = node.get(key)
        if isinstance(val, str):
            if normalize_doi(val) == td:
                return True
        elif isinstance(val, list):
            if any(isinstance(v, str) and normalize_doi(v) == td for v in val):
                return True
    return False


def quote_shingles(text: str, width: int = 8) -> set[tuple[str, ...]]:
    """Return word n-gram shingles for detecting duplicated passages across splits."""
    words = re.findall(r"[a-z0-9]+", text.lower())
    if len(words) < width:
        return set()
    return {tuple(words[i : i + width]) for i in range(len(words) - width + 1)}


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
    lines_by_split: dict[str, dict[int, set[str]]] = {
        "diagnostic": defaultdict(set),
        "held_out": defaultdict(set),
    }
    shingles_by_split: dict[str, dict[tuple[str, ...], set[str]]] = {
        "diagnostic": defaultdict(set),
        "held_out": defaultdict(set),
    }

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
        if split == "held_out" and item.get("historical_transition") is not None:
            errors.append(
                f"{proj}/{iid}: held_out items must set historical_transition: null (no baseline outcome annotations)"
            )
        if origin not in VALID_ORIGINS:
            errors.append(f"{proj}/{iid}: invalid origin {origin!r}")
        if disp not in VALID_DISPOSITIONS:
            errors.append(f"{proj}/{iid}: invalid disposition {disp!r}")
        if op_status not in VALID_OP_STATUS:
            errors.append(f"{proj}/{iid}: invalid operational_status {op_status!r}")
        if disp == "supported_conditional_on_status" and op_status not in CONDITIONAL_ALLOWED_OP_STATUS:
            errors.append(
                f"{proj}/{iid}: supported_conditional_on_status requires operational_status in "
                f"{sorted(CONDITIONAL_ALLOWED_OP_STATUS)}, got {op_status!r}"
            )
        if disp == "supported_nested_resource" and not normalize_doi(item.get("resource_match_doi")):
            errors.append(f"{proj}/{iid}: supported_nested_resource requires valid resource_match_doi")
        if not item.get("fact_summary") or not item.get("rationale"):
            errors.append(f"{proj}/{iid}: missing fact_summary or rationale")

        counts_by_split_disp[(str(split), str(disp))] += 1

        # Validate schema slots
        for list_field in ("allowed_structured_slots", "acceptable_prose_slots", "forbidden_slots", "disallowed_slots"):
            for sl in item.get(list_field) or []:
                if sl not in dataset_slots:
                    errors.append(f"{proj}/{iid}: {list_field} contains invalid Dataset slot {sl!r}")

        disallowed_set = set(item.get("disallowed_slots") or [])
        permitted_set = set(item.get("allowed_structured_slots") or []) | set(item.get("acceptable_prose_slots") or [])
        conflict_slots = sorted(disallowed_set & permitted_set)
        if conflict_slots:
            errors.append(f"{proj}/{iid}: disallowed_slots overlaps permitted slots: {conflict_slots}")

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
                errors.append(
                    f"{proj}/{iid}: empty evidence only permitted for referent_scope=datasheet_metadata with schema_evidence"
                )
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
                if split in lines_by_split:
                    for ln in range(lstart, lend + 1):
                        lines_by_split[split][ln].add(iid)
                    for sh in quote_shingles(qnorm):
                        shingles_by_split[split][sh].add(iid)

        # Validate match_spec / trap_spec requirements
        if disp in TRAP_DISPOSITIONS:
            ts = item.get("trap_spec")
            if not isinstance(ts, dict) or not ts:
                errors.append(f"{proj}/{iid}: negative trap missing trap_spec")
            else:
                unknown_keys = sorted(set(ts.keys()) - VALID_TRAP_KEYS)
                if unknown_keys:
                    errors.append(f"{proj}/{iid}: trap_spec has unknown keys {unknown_keys}")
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
                    m = NESTED_KEY_RE.match(expr)
                    if not m or m.group(1) not in dataset_slots:
                        errors.append(f"{proj}/{iid}: trap_spec.forbid_nested_key_populated invalid expr {expr!r}")
                for expr in (ts.get("forbid_terms_in_nested_key") or {}).keys():
                    m = NESTED_KEY_RE.match(expr)
                    if not m or m.group(1) not in dataset_slots:
                        errors.append(f"{proj}/{iid}: trap_spec.forbid_terms_in_nested_key invalid expr {expr!r}")
                if "forbid_route_only_distribution_format" in ts and not isinstance(
                    ts["forbid_route_only_distribution_format"], bool
                ):
                    errors.append(f"{proj}/{iid}: forbid_route_only_distribution_format must be bool")
        else:
            ms = item.get("match_spec")
            if not isinstance(ms, dict) or not ms.get("any_terms_all_groups"):
                errors.append(f"{proj}/{iid}: non-trap item missing match_spec.any_terms_all_groups")

    # Enforce strict zero line-span overlap and zero duplicated-passage shingle overlap between diagnostic and held_out
    overlap_lines = sorted(set(lines_by_split["diagnostic"].keys()) & set(lines_by_split["held_out"].keys()))
    if overlap_lines:
        diag_ids = sorted({iid for ln in overlap_lines for iid in lines_by_split["diagnostic"][ln]})
        held_ids = sorted({iid for ln in overlap_lines for iid in lines_by_split["held_out"][ln]})
        errors.append(
            f"{proj}: diagnostic/held_out evidence line overlap on {len(overlap_lines)} line(s) "
            f"(sample={overlap_lines[:10]}): diagnostic={diag_ids} vs held_out={held_ids}"
        )
    overlap_shingles = sorted(set(shingles_by_split["diagnostic"].keys()) & set(shingles_by_split["held_out"].keys()))
    if overlap_shingles:
        diag_ids = sorted({iid for sh in overlap_shingles for iid in shingles_by_split["diagnostic"][sh]})
        held_ids = sorted({iid for sh in overlap_shingles for iid in shingles_by_split["held_out"][sh]})
        errors.append(
            f"{proj}: diagnostic/held_out quote shingle overlap ({len(overlap_shingles)} shared 8-grams, "
            f"sample={' '.join(overlap_shingles[0])!r}): diagnostic={diag_ids} vs held_out={held_ids}"
        )

    summary = {
        "project": proj,
        "total_items": len(items),
        "verified_quotes": quote_count,
        "diagnostic_held_out_line_overlap": len(overlap_lines),
        "diagnostic_held_out_shingle_overlap": len(overlap_shingles),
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
    """Evaluate a negative trap recursively across root Dataset and all nested resources[]."""
    ts = item["trap_spec"]
    triggers: list[str] = []

    for prefix, node in iter_dataset_nodes(record):
        for sl in ts.get("forbid_slot_populated") or []:
            if sl in node and not is_empty(node[sl]):
                triggers.append(f"slot_populated:{prefix}{sl}")

        for expr in ts.get("forbid_nested_key_populated") or []:
            m = NESTED_KEY_RE.match(expr)
            if not m:
                raise ValueError(f"Unsupported nested expression: {expr}")
            root_sl, sub_k = m.group(1), m.group(2)
            val = node.get(root_sl)
            if isinstance(val, list):
                for idx, entry in enumerate(val):
                    if isinstance(entry, dict) and sub_k in entry and not is_empty(entry[sub_k]):
                        triggers.append(f"nested_key_populated:{prefix}{root_sl}[{idx}].{sub_k}")

        for dotted, bad_vals in (ts.get("forbid_slot_values") or {}).items():
            parts = dotted.split(".")
            cur: Any = node
            for p in parts:
                if isinstance(cur, dict) and p in cur:
                    cur = cur[p]
                else:
                    cur = None
                    break
            if cur is not None and any(type(cur) is type(bv) and cur == bv for bv in bad_vals):
                triggers.append(f"forbidden_value:{prefix}{dotted}={cur!r}")

        for sl, terms in (ts.get("forbid_terms_in_slot") or {}).items():
            slot_val = node.get(sl)
            hay = norm_ws(flatten_text(slot_val)).lower()
            for t in terms:
                if norm_ws(t).lower() in hay:
                    triggers.append(f"forbidden_term:{prefix}{sl}~={t!r}")

        for expr, terms in (ts.get("forbid_terms_in_nested_key") or {}).items():
            m = NESTED_KEY_RE.match(expr)
            if not m:
                raise ValueError(f"Unsupported nested expression: {expr}")
            root_sl, sub_k = m.group(1), m.group(2)
            val = node.get(root_sl)
            if isinstance(val, list):
                for idx, entry in enumerate(val):
                    if isinstance(entry, dict) and sub_k in entry and not is_empty(entry[sub_k]):
                        hay = norm_ws(flatten_text(entry[sub_k])).lower()
                        for t in terms:
                            if norm_ws(t).lower() in hay:
                                triggers.append(f"forbidden_nested_term:{prefix}{root_sl}[{idx}].{sub_k}~={t!r}")

        if ts.get("forbid_route_only_distribution_format"):
            df_list = node.get("distribution_formats")
            if isinstance(df_list, list):
                for idx, entry in enumerate(df_list):
                    if isinstance(entry, dict):
                        if is_empty(entry.get("format")) and is_empty(entry.get("media_type")):
                            triggers.append(f"route_only_distribution_format:{prefix}distribution_formats[{idx}]")

    return {
        "id": item["id"],
        "split": item["split"],
        "disposition": item["disposition"],
        "status": "trap_triggered" if triggers else "trap_avoided",
        "triggers": triggers,
    }


def eval_positive_item(record: dict[str, Any], item: dict[str, Any], referent_id: str) -> dict[str, Any]:
    """Evaluate a positive/disputed/unresolved benchmark item with strict placement and review semantics."""
    groups = item["match_spec"]["any_terms_all_groups"]
    disp = item["disposition"]
    allowed = list(item.get("allowed_structured_slots") or [])
    prose = list(item.get("acceptable_prose_slots") or [])
    disallowed = list(item.get("disallowed_slots") or [])
    rec_id = str(record.get("id") or "")
    ref_consistent = rec_id == referent_id

    # 1. Check disallowed_slots across root and nested resources[] first
    matched_disallowed: list[str] = []
    if disallowed:
        for prefix, node in iter_dataset_nodes(record):
            for sl in disallowed:
                if sl in node and not is_empty(node[sl]) and matches_groups(flatten_text(node[sl]), groups):
                    matched_disallowed.append(f"{prefix}{sl}")

    if matched_disallowed:
        return {
            "id": item["id"],
            "split": item["split"],
            "disposition": disp,
            "operational_status": item["operational_status"],
            "status": "disallowed_slot_hit",
            "candidate_placement": "disallowed",
            "auto_confirmed_recall": False,
            "needs_human_review": True,
            "lexical_candidate_hit": False,
            "placed_structured": False,
            "matched_structured_slots": [],
            "matched_prose_slots": [],
            "disallowed_slot_hits": matched_disallowed,
        }

    matched_structured: list[str] = []
    matched_prose: list[str] = []
    matched_other: list[str] = []
    matched_nested_resource = False
    status = "absent"
    candidate_placement = "none"

    if disp == "supported_nested_resource":
        target_doi = str(item.get("resource_match_doi") or "")
        res_list = record.get("resources") or []
        if isinstance(res_list, list):
            for idx, r in enumerate(res_list):
                if not isinstance(r, dict):
                    continue
                if not record_matches_doi(r, target_doi):
                    continue
                if "created_on" in allowed:
                    if not is_empty(r.get("created_on")) and matches_groups(flatten_text(r.get("created_on")), groups):
                        matched_nested_resource = True
                        matched_structured.append(f"resources[{idx}].created_on")
                elif matches_groups(flatten_text(r), groups):
                    matched_nested_resource = True
                    matched_structured.append(f"resources[{idx}]")

        if ref_consistent:
            # Under overarching referent, NEVER credit single-release root slots;
            # only explicit multi-release root summary slots in allowed may match.
            root_summary = [
                sl
                for sl in allowed
                if sl in MULTI_RELEASE_SUMMARY_SLOTS and sl in record and not is_empty(record[sl])
            ]
            for sl in root_summary:
                if matches_groups(flatten_text(record[sl]), groups):
                    matched_structured.append(sl)
        else:
            # Under single-release referent, ONLY allow root credit if this record's
            # own id or doi matches target_doi!
            if record_matches_doi(record, target_doi):
                if "created_on" in allowed:
                    if not is_empty(record.get("created_on")) and matches_groups(
                        flatten_text(record.get("created_on")), groups
                    ):
                        matched_structured.append("created_on")
                else:
                    root_allowed = [
                        sl for sl in allowed if sl != "resources" and sl in record and not is_empty(record[sl])
                    ]
                    for sl in root_allowed:
                        if matches_groups(flatten_text(record[sl]), groups):
                            matched_structured.append(sl)
                    if not matched_structured:
                        root_agg = " ".join(
                            flatten_text(record.get(s))
                            for s in (
                                "id",
                                "doi",
                                "version",
                                "issued",
                                "created_on",
                                "citation",
                                "description",
                                "total_file_count",
                                "file_collections",
                                "version_access",
                                "distribution_dates",
                            )
                            if not is_empty(record.get(s))
                        )
                        if matches_groups(root_agg, groups):
                            matched_structured.append("root_single_release")
            else:
                # Non-matching single-release record may still match multi-release summary slots if explicitly allowed
                root_summary = [
                    sl
                    for sl in allowed
                    if sl in MULTI_RELEASE_SUMMARY_SLOTS and sl in record and not is_empty(record[sl])
                ]
                for sl in root_summary:
                    if matches_groups(flatten_text(record[sl]), groups):
                        matched_structured.append(sl)

        for sl in prose:
            if sl in record and not is_empty(record[sl]) and matches_groups(flatten_text(record[sl]), groups):
                matched_prose.append(sl)

        if matched_nested_resource:
            status = "present_nested_resource"
            candidate_placement = "structured"
        elif matched_structured:
            status = "present_structured_root" if ref_consistent else "present_single_release_root"
            candidate_placement = "structured"
        elif matched_prose:
            status = "present_prose"
            candidate_placement = "prose"
        elif matches_groups(flatten_text(record), groups):
            status = "present_other_slot_unverified"
            candidate_placement = "other"

    elif disp == "supported_conditional_on_status":
        # Strict single-slot / single-resource scoping: never stitch tense/status cues
        # across unrelated fields, and always require human review before certifying.
        for sl in allowed:
            if sl == "resources":
                res_list = record.get("resources") or []
                if isinstance(res_list, list):
                    for idx, r in enumerate(res_list):
                        if isinstance(r, dict) and matches_groups(flatten_text(r), groups):
                            matched_structured.append(f"resources[{idx}]")
            elif sl in record and not is_empty(record[sl]) and matches_groups(flatten_text(record[sl]), groups):
                matched_structured.append(sl)

        for sl in prose:
            if sl in record and not is_empty(record[sl]) and matches_groups(flatten_text(record[sl]), groups):
                matched_prose.append(sl)

        if matched_structured:
            status = "needs_review_status_scope"
            candidate_placement = "structured"
        elif matched_prose:
            status = "needs_review_status_scope"
            candidate_placement = "prose"
        else:
            # Check individual remaining root slots (never whole-record cross-slot stitching)
            excluded = set(allowed) | set(prose) | set(disallowed)
            for sl, val in record.items():
                if sl in excluded or is_empty(val):
                    continue
                if matches_groups(flatten_text(val), groups):
                    matched_other.append(sl)
            if matched_other:
                status = "present_other_slot_unverified"
                candidate_placement = "other"

    else:
        # supported_structured / supported_prose_or_structured / disputed_destination / unresolved
        for sl in allowed:
            if sl in record and not is_empty(record[sl]) and matches_groups(flatten_text(record[sl]), groups):
                matched_structured.append(sl)
        # Allow multi-slot structured facts (e.g., funders+creators, human_subject_research+is_deidentified+data_governance)
        # to match jointly across their explicitly allowed structured slots.
        if not matched_structured and len(allowed) > 1:
            present_allowed = [sl for sl in allowed if sl in record and not is_empty(record[sl])]
            if present_allowed:
                joint_text = " ".join(flatten_text(record[sl]) for sl in present_allowed)
                if matches_groups(joint_text, groups):
                    matched_structured.extend(present_allowed)

        # Prose slots are evaluated individually (never stitched across unrelated prose slots)
        for sl in prose:
            if sl in record and not is_empty(record[sl]) and matches_groups(flatten_text(record[sl]), groups):
                matched_prose.append(sl)

        if matched_structured:
            status = "present_structured"
            candidate_placement = "structured"
        elif matched_prose:
            status = "present_prose"
            candidate_placement = "prose"
        elif matches_groups(flatten_text(record), groups):
            status = "present_other_slot_unverified"
            candidate_placement = "other"

    auto_confirmed_recall = status in {
        "present_structured",
        "present_nested_resource",
        "present_structured_root",
        "present_single_release_root",
        "present_prose",
    }
    placed_structured = status in {
        "present_structured",
        "present_nested_resource",
        "present_structured_root",
        "present_single_release_root",
    }
    needs_human_review = status in {
        "needs_review_status_scope",
        "present_other_slot_unverified",
        "disallowed_slot_hit",
    }
    lexical_candidate_hit = status != "absent"

    return {
        "id": item["id"],
        "split": item["split"],
        "disposition": disp,
        "operational_status": item["operational_status"],
        "status": status,
        "candidate_placement": candidate_placement,
        "auto_confirmed_recall": auto_confirmed_recall,
        "needs_human_review": needs_human_review,
        "lexical_candidate_hit": lexical_candidate_hit,
        "placed_structured": placed_structured,
        "matched_structured_slots": matched_structured,
        "matched_prose_slots": matched_prose,
        "matched_other_slots": matched_other,
        "disallowed_slot_hits": [],
    }


def score_record(
    record: dict[str, Any],
    bench: dict[str, Any],
    rel_path: str,
    splits: tuple[str, ...] = ("diagnostic",),
) -> dict[str, Any]:
    referent_id = bench["referent"]["id"]
    rec_id = str(record.get("id") or "")
    eval_splits = set(splits)
    item_results = []
    for it in bench["items"]:
        if it["split"] not in eval_splits:
            continue
        if it["disposition"] in TRAP_DISPOSITIONS:
            item_results.append(eval_trap_item(record, it))
        else:
            item_results.append(eval_positive_item(record, it, referent_id))

    by_split: dict[str, Any] = {}
    for sp in splits:
        sp_items = [it for it in bench["items"] if it["split"] == sp]
        res_by_id = {r["id"]: r for r in item_results if r["split"] == sp}

        rec_items = [it for it in sp_items if it["disposition"] in RECALL_DISPOSITIONS]
        plc_items = [it for it in sp_items if is_in_placement_denom(it)]
        trp_items = [it for it in sp_items if it["disposition"] in TRAP_DISPOSITIONS]
        dsp_items = [it for it in sp_items if it["disposition"] == "disputed_destination"]
        unr_items = [it for it in sp_items if it["disposition"] == "unresolved"]

        rec_auto = sum(1 for it in rec_items if res_by_id[it["id"]]["auto_confirmed_recall"])
        rec_rev_status = sum(1 for it in rec_items if res_by_id[it["id"]]["status"] == "needs_review_status_scope")
        rec_rev_other = sum(1 for it in rec_items if res_by_id[it["id"]]["status"] == "present_other_slot_unverified")
        rec_disallowed_ids = [it["id"] for it in rec_items if res_by_id[it["id"]]["status"] == "disallowed_slot_hit"]
        rec_absent_ids = [it["id"] for it in rec_items if res_by_id[it["id"]]["status"] == "absent"]
        rec_lex_cand = sum(1 for it in rec_items if res_by_id[it["id"]]["lexical_candidate_hit"])

        plc_auto = sum(1 for it in plc_items if res_by_id[it["id"]]["placed_structured"])
        plc_rev_cand = sum(
            1
            for it in plc_items
            if res_by_id[it["id"]]["status"] == "needs_review_status_scope"
            and res_by_id[it["id"]]["candidate_placement"] == "structured"
        )
        trp_avoid = sum(1 for it in trp_items if res_by_id[it["id"]]["status"] == "trap_avoided")
        dsp_hits = sum(1 for it in dsp_items if res_by_id[it["id"]]["auto_confirmed_recall"])
        unr_hits = sum(1 for it in unr_items if res_by_id[it["id"]]["auto_confirmed_recall"])

        by_split[sp] = {
            "recall": {
                "auto_confirmed": rec_auto,
                "needs_review_status_scope": rec_rev_status,
                "present_other_slot_unverified": rec_rev_other,
                "disallowed_slot_hits": len(rec_disallowed_ids),
                "disallowed_slot_hit_ids": rec_disallowed_ids,
                "lexical_candidate_hits": rec_lex_cand,
                "absent": len(rec_absent_ids),
                "absent_ids": rec_absent_ids,
                "denom": len(rec_items),
                "auto_confirmed_rate": round(rec_auto / len(rec_items), 4) if rec_items else None,
            },
            "structured_placement": {
                "auto_confirmed": plc_auto,
                "needs_review_structured_candidate": plc_rev_cand,
                "denom": len(plc_items),
                "auto_confirmed_rate": round(plc_auto / len(plc_items), 4) if plc_items else None,
            },
            "negative_trap_avoidance": {
                "avoided": trp_avoid,
                "denom": len(trp_items),
                "rate": round(trp_avoid / len(trp_items), 4) if trp_items else None,
                "triggered_ids": [
                    it["id"] for it in trp_items if res_by_id[it["id"]]["status"] == "trap_triggered"
                ],
            },
            "disputed_destination_present": {"auto_confirmed": dsp_hits, "denom": len(dsp_items)},
            "unresolved_disclosed": {"auto_confirmed": unr_hits, "denom": len(unr_items)},
        }

    return {
        "record_path": rel_path,
        "declared_id": rec_id,
        "expected_referent_id": referent_id,
        "referent_consistent": rec_id == referent_id,
        "evaluated_splits": list(splits),
        "metrics_by_split": by_split,
        "items": item_results,
    }


def compute_baseline_scores(
    verified_benchmarks: dict[str, dict[str, Any]],
    verification_summaries: dict[str, Any],
    projects: list[str],
    splits: tuple[str, ...] = ("diagnostic",),
) -> dict[str, Any]:
    scores: dict[str, Any] = {
        "benchmark_version": 1,
        "certifying": False,
        "evaluated_splits": list(splits),
        "limitations": (
            "Machine-assisted cue/path pre-scoring is a transparent diagnostic aid only. "
            "It CANNOT certify semantic entailment, exact operational-status/tense qualification, "
            "or subtle scope attribution. Conditional-on-status items and unverified other-slot "
            "mentions are separated as needs_review rather than auto-confirmed recall. Final "
            "Phase 1 / Phase 3 pass/fail decisions require blinded claim-level human/adjudicator "
            "review over the per-item outputs."
        ),
        "pinned_main_commit": MAIN_COMMIT,
        "pinned_pr6528_commit": PR6528_COMMIT,
        "verification": verification_summaries,
        "projects": {},
    }
    for proj in projects:
        bench = verified_benchmarks[proj]
        proj_scores: dict[str, list[dict[str, Any]]] = {}
        for arm_name, paths in BASELINE_ARMS[proj].items():
            arm_results = []
            for rel in paths:
                raw = git_show_strict(MAIN_COMMIT, rel)
                rec = yaml.safe_load(raw.decode("utf-8"))
                arm_results.append(score_record(rec, bench, rel, splits=splits))
            proj_scores[arm_name] = arm_results
        scores["projects"][proj] = proj_scores
    return scores


def default_freeze_files(scores_out: Path | None) -> list[Path]:
    files: list[Path] = [
        BENCH_DIR / "BENCHMARK_SPEC.md",
        BENCH_DIR / "README.md",
        BENCH_DIR / "baseline_evidence.json",
        BENCH_DIR / "chorus_adjudication_v1.yaml",
        BENCH_DIR / "cm4ai_adjudication_v1.yaml",
        ROOT / "scripts" / "adhoc" / "verify_phase0_baseline_evidence_20261202.py",
        ROOT / "scripts" / "adhoc" / "verify_and_score_benchmark_v1_20261202.py",
        ROOT / "tests" / "test_phase0_recall_benchmark_v1.py",
        *(ROOT / rel for rel in PINNED_AUTHORITIES),
    ]
    if scores_out is not None and scores_out.exists():
        files.append(scores_out)
    else:
        default_scores = BENCH_DIR / "benchmark_v1_baseline_scores.json"
        if default_scores.exists():
            files.append(default_scores)
    return files


def write_freeze_manifest(manifest_path: Path, files: list[Path]) -> dict[str, Any]:
    entries = []
    seen: set[str] = set()
    for p in sorted(files, key=lambda x: str(x.resolve())):
        rp = p.resolve()
        rel = str(rp.relative_to(ROOT))
        if rel in seen:
            continue
        seen.add(rel)
        raw = rp.read_bytes()
        entries.append({
            "path": rel,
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
    ap.add_argument(
        "--splits",
        nargs="+",
        choices=("diagnostic", "held_out"),
        default=["diagnostic"],
        help="Splits to evaluate (default: diagnostic only; pass diagnostic held_out explicitly for Phase 3).",
    )
    ap.add_argument("--out", type=Path, default=None, help="Output JSON path for pre-scores.")
    ap.add_argument(
        "--write-manifest",
        type=Path,
        default=None,
        help="Write frozen SHA-256 manifest JSON for benchmark artifacts, scripts, tests, and authorities.",
    )
    args = ap.parse_args()
    splits = tuple(dict.fromkeys(args.splits))

    auth_errors = verify_pinned_authorities()
    if auth_errors:
        print(f"AUTHORITY VERIFICATION FAILED ({len(auth_errors)} errors):", file=sys.stderr)
        for e in auth_errors:
            print(f"  - {e}", file=sys.stderr)
        return 1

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

    print("BENCHMARK INTEGRITY VERIFICATION PASSED (0 errors; pinned authorities match MAIN_COMMIT)")
    for proj, summ in verification_summaries.items():
        d_diag = summ["denominators"]["diagnostic"]
        d_held = summ["denominators"]["held_out"]
        print(
            f"  {proj}: {summ['total_items']} items, {summ['verified_quotes']} exact verbatim quotes, "
            f"diag/held overlap={summ['diagnostic_held_out_line_overlap']} | "
            f"diagnostic(recall={d_diag['recall_denom']}, placement={d_diag['placement_denom']}, "
            f"traps={d_diag['negative_trap_denom']}, disputed={d_diag['disputed_destination']}, "
            f"unresolved={d_diag['unresolved']}) | "
            f"held_out(recall={d_held['recall_denom']}, placement={d_held['placement_denom']})"
        )

    scores = compute_baseline_scores(verified_benchmarks, verification_summaries, args.projects, splits=splits)
    for proj in args.projects:
        print(f"\nBaseline pre-scores (NON-CERTIFYING diagnostic; splits={list(splits)}) — {proj}:")
        for arm_name, arm_results in scores["projects"][proj].items():
            for res in arm_results:
                rel = res["record_path"]
                parts = []
                for sp in splits:
                    m = res["metrics_by_split"][sp]
                    r = m["recall"]
                    p = m["structured_placement"]
                    t = m["negative_trap_avoidance"]
                    parts.append(
                        f"{sp}: recall_ok={r['auto_confirmed']:2d}/{r['denom']:2d} "
                        f"(rev_st={r['needs_review_status_scope']} rev_oth={r['present_other_slot_unverified']} "
                        f"disall={r['disallowed_slot_hits']} abs={r['absent']}) "
                        f"place_ok={p['auto_confirmed']:2d}/{p['denom']:2d} "
                        f"(rev_c={p['needs_review_structured_candidate']}) "
                        f"traps={t['avoided']:2d}/{t['denom']:2d} trig={t['triggered_ids']}"
                    )
                print(
                    f"  {arm_name:16s} {Path(rel).parent.name[-4:]:4s} "
                    f"ref_ok={str(res['referent_consistent']):5s} | " + " || ".join(parts)
                )

    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(scores, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print(f"\nWrote pre-score diagnostics to {args.out} ({args.out.stat().st_size} bytes)")

    if args.write_manifest is not None:
        freeze_files = default_freeze_files(args.out)
        m = write_freeze_manifest(args.write_manifest, freeze_files)
        print(f"Wrote freeze manifest to {args.write_manifest} ({len(m['files'])} files)")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
