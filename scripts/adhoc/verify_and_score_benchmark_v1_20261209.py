#!/usr/bin/env python3
"""Strict integrity verifier and machine-assisted pre-scorer for Recall Benchmark v1 (split-file read path).

Successor of verify_and_score_benchmark_v1_20261202.py (kept unchanged as the record of what ran).
Changes, Issue #6551, 2026-12-09:
  - The 20261202 verifier parsed the complete mixed-split benchmark file and validated
    every item, including held_out items, before score_record() filtered to the
    requested splits. "held_out is never scored" was true; "never read" was not.
  - This version reads ONLY per-split files written by split_benchmark_by_split_20261209.py
    and registered in split_manifest.json. read_split_benchmark() checks the requested path
    against the manifest BEFORE opening it, refuses mixed or unregistered files and files
    registered for another split, checks the sha256 before parsing, and refuses held_out
    unless allow_held_out is set. The CLI needs --allow-held-out AND --held-out-file
    PROJECT=PATH for held_out; diagnostic mode never resolves or opens a held_out path.
  - Cross-split line and 8-gram overlap needs both splits in one process, so it is no
    longer computed here (reported as cross_split_overlap_checked: false). Its result
    (0 overlap) was established at freeze by the 20261202 verifier; the split tool
    records the source sha256 that result applies to.
  - Any project the split manifest declares is accepted. BASELINE_ARMS still lists only
    the v1 baselines; a project without baseline arms scores no baselines.
  - Scoring logic is unchanged and reproduces the committed v1 diagnostic baseline scores.

Purpose:
  1. Mechanically verify every adjudication YAML in
     notes/v9_recall_benchmark_v1_20261202/ against:
       - pinned adjudication authorities at pinned origin/main commit
         936158f3925b4da5cb896f9d27e2c667e21f093a (schema 3.2.1, source_manifest.yaml,
         notes/adjudication_rulings_2026-09-01.md) — loaded from immutable Git blobs
         so frozen Benchmark v1 remains stable as main evolves,
       - pinned source bundles & chunk manifests at pinned origin/main commit
         (SHA-256 + MD5 verified against the frozen Git blobs),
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
  - notes/v9_recall_benchmark_v1_20261202_split/split_manifest.json and the per-split files it registers
  - data/preprocessed/concatenated/{CHORUS,CM4AI}_preprocessed.txt
  - data/preprocessed/chunks/{CHORUS,CM4AI}_chunks.yaml
  - src/data_sheets_schema/schema/data_sheets_schema_all.yaml
  - data/preprocessed/source_manifest.yaml
  - notes/adjudication_rulings_2026-09-01.md
  - Pinned historical D4D YAML blobs at commit 936158f3925b4da5cb896f9d27e2c667e21f093a

Outputs:
  - Verification summary to stdout (non-zero exit on any integrity failure).
  - Optional pre-score JSON (--out) and freeze manifest (--write-manifest).

Serves: Issue #6524 / PR #6528 / Phase 0 Diagnostic Benchmark v1; successor change Issue #6551.
Date: 2026-12-09 (derived from the 2026-12-02 verifier)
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
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from linkml_runtime.utils.schemaview import SchemaView

sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parents[2]
BENCH_DIR = ROOT / "notes" / "v9_recall_benchmark_v1_20261202"
SPLIT_DIR = ROOT / "notes" / "v9_recall_benchmark_v1_20261202_split"
SPLIT_MANIFEST_NAME = "split_manifest.json"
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
PINNED_AUTHORITY_SHA256 = {
    SCHEMA_REL: "bc560a3cd5d04c49e95fcbf33fa8ac349171df1a877e7e0882827bd526a95214",
    SOURCE_MANIFEST_REL: "b28c300596cc9be964e93f1a21609f24a8b53d55302abc5fb45a29681e55cea8",
    RULINGS_REL: "5124a97376f7371b09b7f0c04ba4e0e9103e5186c0b8d90f57ed4181f6e19bdb",
}

VALID_SPLITS = {"diagnostic", "held_out"}


class SplitReadScopeError(RuntimeError):
    """Raised when a benchmark read would exceed the requested split's authority."""


# Identity of the registered split manifest (issue 6714). Checked on the bytes before decoding, so a
# benchmark file passed as the manifest is refused on its hash and name, never parsed.
SPLIT_MANIFEST_SHA256 = "c617fdbda18436942265f6d0ca4b94f2de72453b349f907071381a98499e3fa5"
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


def load_split_manifest_bytes(
    manifest_path: Path, expected_sha256: str = SPLIT_MANIFEST_SHA256
) -> tuple[dict[str, Any], bytes]:
    """Read the split manifest after pinning its identity; returns (manifest, raw bytes).

    Refused before any open: a path whose name is not split_manifest.json, and (for the default pin)
    a directory other than the registered one. Refused after the read and before decoding: bytes whose
    sha256 differs from the pin. The rows are then checked for shape; no benchmark file is opened.
    """
    path = Path(manifest_path)
    if not isinstance(expected_sha256, str) or not _SHA256_RE.match(expected_sha256):
        raise SplitReadScopeError("expected split manifest sha256 must be 64 lowercase hex characters")
    if path.name != SPLIT_MANIFEST_NAME:
        raise SplitReadScopeError(f"{path.name}: not the split manifest ({SPLIT_MANIFEST_NAME}); refusing to open")
    if expected_sha256 == SPLIT_MANIFEST_SHA256 and path.resolve().parent.name != SPLIT_DIR.name:
        raise SplitReadScopeError(f"{path.name}: not inside the registered directory {SPLIT_DIR.name}; refusing to open")
    raw = path.read_bytes()
    if sha256_bytes(raw) != expected_sha256:
        raise SplitReadScopeError(f"{path.name}: sha256 does not match the pinned split manifest identity")
    manifest = json.loads(raw.decode("utf-8"))
    if (
        not isinstance(manifest, dict)
        or manifest.get("split_manifest_version") != 1
        or not isinstance(manifest.get("files"), list)
    ):
        raise SplitReadScopeError(f"{path.name}: not a split manifest")
    seen: set[tuple[str, str]] = set()
    for e in manifest["files"]:
        required = ("project", "split", "file", "sha256", "bytes", "item_count", "source_file", "source_sha256")
        if not isinstance(e, dict) or any(k not in e for k in required):
            raise SplitReadScopeError(f"{path.name}: malformed row")
        if e["split"] not in VALID_SPLITS or Path(e["file"]).name != e["file"] or e["file"] in ("", ".", ".."):
            raise SplitReadScopeError(f"{path.name}: malformed row for project {e['project']!r}")
        key = (e["project"], e["split"])
        if key in seen:
            raise SplitReadScopeError(f"{path.name}: duplicate row for {key}")
        seen.add(key)
    return manifest, raw


def load_split_manifest(manifest_path: Path, expected_sha256: str = SPLIT_MANIFEST_SHA256) -> dict[str, Any]:
    return load_split_manifest_bytes(manifest_path, expected_sha256)[0]


def manifest_projects(manifest: dict[str, Any]) -> list[str]:
    return sorted({e["project"] for e in manifest["files"]})


def manifest_entry_for(manifest: dict[str, Any], project: str, split: str) -> dict[str, Any]:
    """Select the row by (project, split). Resolves and opens nothing."""
    for entry in manifest["files"]:
        if entry["project"] == project and entry["split"] == split:
            return entry
    raise SplitReadScopeError(f"no {split} split file registered for project {project!r}")


def read_split_benchmark(
    project: str,
    split: str,
    manifest_path: Path,
    *,
    path: Path | None = None,
    allow_held_out: bool = False,
    expected_manifest_sha256: str = SPLIT_MANIFEST_SHA256,
) -> dict[str, Any]:
    """Open exactly the one benchmark file the manifest registers for (project, split).

    Order matters: the manifest's identity is checked first; the row is selected by (project, split)
    before any path is resolved; a caller-supplied path must equal the registered one before it is opened;
    sha256 is checked before decoding; project and split are checked before items are parsed.
    """
    if split not in VALID_SPLITS:
        raise SplitReadScopeError(f"invalid split {split!r}")
    if split == "held_out" and not allow_held_out:
        raise SplitReadScopeError("held_out access requires an explicit allow_held_out / --allow-held-out")
    manifest = load_split_manifest(manifest_path, expected_manifest_sha256)
    entry = manifest_entry_for(manifest, project, split)
    registered = (Path(manifest_path).resolve().parent / entry["file"]).resolve()
    if path is not None and Path(path).resolve() != registered:
        raise SplitReadScopeError(
            f"{Path(path).name}: not the file registered for ({project!r}, {split!r}); refusing to open"
        )
    raw = registered.read_bytes()
    if sha256_bytes(raw) != entry["sha256"] or len(raw) != entry["bytes"]:
        raise SplitReadScopeError(f"{registered.name}: sha256 or size does not match the split manifest")
    data = yaml.safe_load(raw.decode("utf-8"))
    meta = data.get("split_file") if isinstance(data, dict) else None
    if not isinstance(meta, dict) or meta.get("holds_split") != split:
        raise SplitReadScopeError(f"{registered.name}: split_file.holds_split is not {split!r}")
    if data.get("project") != project:
        raise SplitReadScopeError(f"{registered.name}: registered project is not {project!r}")
    if meta.get("source_sha256") != entry["source_sha256"]:
        raise SplitReadScopeError(f"{registered.name}: source sha256 differs from the split manifest")
    items = data.get("items")
    if not isinstance(items, list) or any(not isinstance(it, dict) or it.get("split") != split for it in items):
        raise SplitReadScopeError(f"{registered.name}: contains items outside split {split!r}")
    if len(items) != entry["item_count"] or meta.get("item_count") != len(items):
        raise SplitReadScopeError(f"{registered.name}: item count differs from the split manifest")
    return data


def merge_split_benchmarks(parts: list[dict[str, Any]]) -> dict[str, Any]:
    """Combine per-split documents of one project (used only when both splits were explicitly requested)."""
    first = parts[0]
    merged = {k: v for k, v in first.items() if k not in ("items", "split_file")}
    for other in parts[1:]:
        if {k: v for k, v in other.items() if k not in ("items", "split_file")} != merged:
            raise SplitReadScopeError("split files of one project disagree on their shared header")
    merged["items"] = [it for part in parts for it in part["items"]]
    merged["splits_loaded"] = sorted({part["split_file"]["holds_split"] for part in parts})
    return merged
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
MULTI_RELEASE_SUMMARY_SLOTS = {
    "version_access",
    "distribution_dates",
    "file_collections",
}
NESTED_KEY_RE = re.compile(r"^([a-z0-9_]+)\[\]\.([a-z0-9_]+)$")
DOI_PREFIX_RE = re.compile(r"^(?:(?:https?://)?(?:dx\.)?doi\.org/|doi:\s*)", re.IGNORECASE)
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
    """Verify schema (3.2.1), source_manifest.yaml, and rulings at MAIN_COMMIT match frozen digests."""
    errors: list[str] = []
    for rel in PINNED_AUTHORITIES:
        try:
            pinned = git_show_strict(MAIN_COMMIT, rel)
        except RuntimeError as exc:
            errors.append(str(exc))
            continue
        actual_sha = sha256_bytes(pinned)
        expected_sha = PINNED_AUTHORITY_SHA256[rel]
        if actual_sha != expected_sha:
            errors.append(
                f"Pinned authority {rel} at {MAIN_COMMIT} SHA-256 mismatch "
                f"(actual={actual_sha[:12]}, expected={expected_sha[:12]})"
            )
    return errors


def load_dataset_slots() -> set[str]:
    pinned = git_show_strict(MAIN_COMMIT, SCHEMA_REL)
    actual_sha = sha256_bytes(pinned)
    expected_sha = PINNED_AUTHORITY_SHA256[SCHEMA_REL]
    if actual_sha != expected_sha:
        raise RuntimeError(
            f"{SCHEMA_REL} at {MAIN_COMMIT} SHA-256 mismatch "
            f"(actual={actual_sha[:12]}, expected={expected_sha[:12]})"
        )
    sv = SchemaView(pinned.decode("utf-8"))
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
        parts = []
        for k, v in obj.items():
            if isinstance(v, bool):
                parts.append(f"{k}: {'true' if v else 'false'}")
            else:
                parts.append(f"{k} {flatten_text(v)}")
        return " ".join(parts)
    return str(obj)


ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


@lru_cache(maxsize=2048)
def _compile_term_pattern(term_norm: str) -> re.Pattern[str]:
    esc = re.escape(term_norm)
    prefix = r"(?<![a-z0-9])" if term_norm and term_norm[0].isalnum() else ""
    if ISO_DATE_RE.fullmatch(term_norm):
        suffix = r"(?=(?:t\d{2}:)|[^a-z0-9]|$)"
    else:
        suffix = r"(?![a-z0-9])" if term_norm and term_norm[-1].isalnum() else ""
    return re.compile(f"{prefix}{esc}{suffix}")


def term_in_text(term: str, hay: str) -> bool:
    """Match a normalized term against lowercased normalized text with alphanumeric token boundaries."""
    tn = norm_ws(term).lower()
    if not tn or not hay:
        return False
    return _compile_term_pattern(tn).search(hay) is not None


def matches_groups(text: str, groups: list[list[str]]) -> bool:
    hay = norm_ws(text).lower()
    if not hay:
        return False
    for grp in groups:
        if not any(term_in_text(term, hay) for term in grp):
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


def verify_benchmark_file(
    project: str,
    dataset_slots: set[str],
    requested_split: str = "diagnostic",
    manifest_path: Path | None = None,
    allow_held_out: bool = False,
    *,
    path: Path | None = None,
    expected_manifest_sha256: str = SPLIT_MANIFEST_SHA256,
) -> tuple[dict[str, Any], list[str], dict[str, Any]]:
    """Verify the one benchmark file registered for (project, split); see read_split_benchmark.

    `path`, when given, must be the registered file (it is compared, not opened, before the read).
    """
    errors: list[str] = []
    data = read_split_benchmark(
        project,
        requested_split,
        manifest_path or (SPLIT_DIR / SPLIT_MANIFEST_NAME),
        path=path,
        allow_held_out=allow_held_out,
        expected_manifest_sha256=expected_manifest_sha256,
    )
    proj = data.get("project")
    name = f"{project}.{requested_split}"

    if data.get("benchmark_version") != 1:
        errors.append(f"{name}: expected benchmark_version == 1")
    if data.get("pinned_main_commit") != MAIN_COMMIT:
        errors.append(f"{name}: pinned_main_commit mismatch")
    if data.get("pinned_pr6528_commit") != PR6528_COMMIT:
        errors.append(f"{name}: pinned_pr6528_commit mismatch")

    # Verify bundle at pinned MAIN_COMMIT (immutable against future source refreshes on main)
    bmeta = data["bundle"]
    brel = bmeta["path"]
    bgit = git_show_strict(MAIN_COMMIT, brel)
    if sha256_bytes(bgit) != bmeta["sha256"]:
        errors.append(f"{proj}: bundle sha256 mismatch (git={sha256_bytes(bgit)}, yaml={bmeta['sha256']})")
    if md5_bytes(bgit) != bmeta["md5"]:
        errors.append(f"{proj}: bundle md5 mismatch (git={md5_bytes(bgit)}, yaml={bmeta['md5']})")
    blines = bgit.decode("utf-8").splitlines()
    if len(blines) != bmeta["lines"]:
        errors.append(f"{proj}: bundle lines mismatch (git={len(blines)}, yaml={bmeta['lines']})")
    if len(bgit) != bmeta["bytes"]:
        errors.append(f"{proj}: bundle bytes mismatch (git={len(bgit)}, yaml={bmeta['bytes']})")

    # Verify chunk manifest at pinned MAIN_COMMIT
    cmeta = data["chunk_manifest"]
    crel = cmeta["path"]
    cgit = git_show_strict(MAIN_COMMIT, crel)
    if sha256_bytes(cgit) != cmeta["sha256"]:
        errors.append(f"{proj}: chunk manifest sha256 mismatch (git={sha256_bytes(cgit)}, yaml={cmeta['sha256']})")
    cm_yaml = yaml.safe_load(cgit.decode("utf-8"))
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

    # Cross-split overlap needs both splits in one process, which this read path forbids by design.
    # It was verified at freeze (0 line and 0 8-gram overlap) against the source sha256 recorded in
    # the split manifest; it is not recomputed here.
    summary = {
        "project": proj,
        "total_items": len(items),
        "verified_quotes": quote_count,
        "split": requested_split,
        "cross_split_overlap_checked": False,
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
    for sp in sorted({it["split"] for it in items}):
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
                if term_in_text(t, hay):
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
                            if term_in_text(t, hay):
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

    # 1. Check disallowed_slots across root and nested resources[] first.
    # For supported_conditional_on_status items, any populated disallowed slot triggers
    # disallowed_slot_hit (preventing unqualified present-tense assertions from escaping
    # future-tense match_spec qualifiers). For non-conditional items sharing general slots
    # (e.g., status for compliance banners), require the item's cue match inside the slot.
    matched_disallowed: list[str] = []
    if disallowed:
        for prefix, node in iter_dataset_nodes(record):
            for sl in disallowed:
                if sl not in node or is_empty(node[sl]):
                    continue
                if disp == "supported_conditional_on_status" or matches_groups(flatten_text(node[sl]), groups):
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
            "matched_other_slots": [],
            "disallowed_slot_hits": matched_disallowed,
        }

    matched_structured: list[str] = []
    matched_prose: list[str] = []
    matched_other: list[str] = []
    matched_nested_resource = False
    status = "absent"
    candidate_placement = "none"

    def _collect_other_matches(excluded_slots: set[str]) -> list[str]:
        found: list[str] = []
        for prefix, node in iter_dataset_nodes(record):
            if "resources" in excluded_slots and prefix.startswith("resources["):
                continue
            for sl, val in node.items():
                if (not prefix and sl in excluded_slots) or sl == "resources" or is_empty(val):
                    continue
                if matches_groups(flatten_text(val), groups):
                    found.append(f"{prefix}{sl}")
        return found

    if disp == "supported_nested_resource":
        target_doi = str(item.get("resource_match_doi") or "")
        for prefix, r in iter_dataset_nodes(record)[1:]:
            r_label = prefix.rstrip(".")
            if not record_matches_doi(r, target_doi):
                continue
            if "created_on" in allowed:
                if not is_empty(r.get("created_on")) and matches_groups(flatten_text(r.get("created_on")), groups):
                    matched_nested_resource = True
                    matched_structured.append(f"{r_label}.created_on")
            elif matches_groups(flatten_text(r), groups):
                matched_nested_resource = True
                matched_structured.append(r_label)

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
            matched_other = _collect_other_matches(set(prose) | set(disallowed)) or ["<cross_slot>"]
            status = "present_other_slot_unverified"
            candidate_placement = "other"

    elif disp == "supported_conditional_on_status":
        # Strict single-slot / single-resource scoping: never stitch tense/status cues
        # across unrelated fields, and always require human review before certifying.
        for sl in allowed:
            if sl == "resources":
                for prefix, r in iter_dataset_nodes(record)[1:]:
                    if matches_groups(flatten_text(r), groups):
                        matched_structured.append(prefix.rstrip("."))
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
            # Check individual remaining slots across root and nested resources[] (never cross-slot stitching)
            excluded = set(allowed) | set(prose) | set(disallowed)
            matched_other = _collect_other_matches(excluded)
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
            excluded = set(allowed) | set(prose) | set(disallowed)
            matched_other = _collect_other_matches(excluded) or ["<cross_slot>"]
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
        for arm_name, paths in BASELINE_ARMS.get(proj, {}).items():
            arm_results = []
            for rel in paths:
                raw = git_show_strict(MAIN_COMMIT, rel)
                rec = yaml.safe_load(raw.decode("utf-8"))
                arm_results.append(score_record(rec, bench, rel, splits=splits))
            proj_scores[arm_name] = arm_results
        scores["projects"][proj] = proj_scores
    return scores


def _rel_to_root(p: Path) -> str:
    rp = Path(p).resolve()
    try:
        return str(rp.relative_to(ROOT))
    except ValueError:
        return rp.name


def write_split_freeze_manifest(
    out_path: Path,
    manifest_path: Path,
    manifest: dict[str, Any],
    manifest_raw: bytes,
    used: list[tuple[str, str]],
    scores_out: Path | None,
) -> dict[str, Any]:
    """Freeze manifest for a split-file run (issue 6713).

    Opens only code (this verifier, the splitter, the read-scope test), the optional scores file and the
    pinned git authorities. The split manifest bytes were already read and hash-checked; the split files
    and the mixed sources are recorded from the hashes the split manifest holds, and are NOT opened here.
    """
    entries: list[dict[str, Any]] = [{
        "path": _rel_to_root(manifest_path),
        "source": "working_tree",
        "bytes": len(manifest_raw),
        "sha256": sha256_bytes(manifest_raw),
    }]
    sources: dict[str, str] = {}
    for proj, sp in sorted(set(used)):
        e = manifest_entry_for(manifest, proj, sp)
        entries.append({
            "path": _rel_to_root(Path(manifest_path).resolve().parent / e["file"]),
            "source": "split_manifest_record",
            "project": proj,
            "split": sp,
            "bytes": e["bytes"],
            "sha256": e["sha256"],
            "item_count": e["item_count"],
        })
        sources[e["source_file"]] = e["source_sha256"]
    for name, sha in sorted(sources.items()):
        entries.append({
            "path": name,
            "source": "recorded_in_split_manifest_not_opened",
            "sha256": sha,
        })
    code = [Path(__file__), ROOT / "scripts" / "adhoc" / "split_benchmark_by_split_20261209.py"]
    code.append(ROOT / "tests" / "test_benchmark_split_read_scope.py")
    if scores_out is not None and Path(scores_out).exists():
        code.append(Path(scores_out))
    for p in code:
        if not p.exists():
            continue
        raw = p.read_bytes()
        entries.append({"path": _rel_to_root(p), "source": "working_tree", "bytes": len(raw), "sha256": sha256_bytes(raw)})
    for rel in sorted(PINNED_AUTHORITIES):
        raw = git_show_strict(MAIN_COMMIT, rel)
        entries.append({
            "path": rel,
            "source": "git_commit",
            "git_commit": MAIN_COMMIT,
            "bytes": len(raw),
            "sha256": sha256_bytes(raw),
        })
    entries.sort(key=lambda e: (e["path"], e["source"]))
    result = {
        "benchmark_version": 1,
        "pinned_main_commit": MAIN_COMMIT,
        "pinned_pr6528_commit": PR6528_COMMIT,
        "schema_version": "3.2.1",
        "split_manifest_sha256": sha256_bytes(manifest_raw),
        "splits_recorded": sorted({sp for _, sp in used}),
        "files": entries,
    }
    Path(out_path).write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return result


def parse_project_paths(pairs: list[str] | None) -> dict[str, Path]:
    out: dict[str, Path] = {}
    for pair in pairs or []:
        proj, sep, p = pair.partition("=")
        if not sep or not proj or not p:
            raise SplitReadScopeError(f"expected PROJECT=PATH, got {pair!r}")
        out[proj] = Path(p)
    return out


def load_verified_benchmarks(
    projects: list[str],
    splits: tuple[str, ...],
    manifest_path: Path,
    dataset_slots: set[str],
    held_out_files: dict[str, Path],
    allow_held_out: bool,
    expected_manifest_sha256: str = SPLIT_MANIFEST_SHA256,
) -> tuple[dict[str, dict[str, Any]], dict[str, Any], list[str]]:
    """Load and verify per-split files. A row is selected by (project, split); only requested splits are touched."""
    benchmarks: dict[str, dict[str, Any]] = {}
    summaries: dict[str, Any] = {}
    errors: list[str] = []
    for proj in projects:
        parts = []
        proj_summaries = {}
        for sp in splits:
            data, errs, summ = verify_benchmark_file(
                proj,
                dataset_slots,
                sp,
                manifest_path,
                allow_held_out,
                path=held_out_files.get(proj) if sp == "held_out" else None,
                expected_manifest_sha256=expected_manifest_sha256,
            )
            errors.extend(errs)
            parts.append(data)
            proj_summaries[sp] = summ
        benchmarks[proj] = merge_split_benchmarks(parts)
        first = proj_summaries[splits[0]]
        summaries[proj] = {
            "project": proj,
            "splits_loaded": list(splits),
            "total_items": sum(s["total_items"] for s in proj_summaries.values()),
            "verified_quotes": sum(s["verified_quotes"] for s in proj_summaries.values()),
            "cross_split_overlap_checked": False,
            "by_split_and_disposition": {
                k: v for s in proj_summaries.values() for k, v in s["by_split_and_disposition"].items()
            },
            "denominators": {sp: s["denominators"][sp] for sp, s in proj_summaries.items()},
        }
    return benchmarks, summaries, errors


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Verify and pre-score Recall Benchmark v1 from per-split files.")
    ap.add_argument("--split-manifest", type=Path, default=SPLIT_DIR / SPLIT_MANIFEST_NAME)
    ap.add_argument(
        "--split-manifest-sha256",
        default=SPLIT_MANIFEST_SHA256,
        help="Pinned sha256 of the split manifest (default: the registered one); checked before decoding.",
    )
    ap.add_argument(
        "--projects",
        nargs="+",
        default=None,
        help="Projects to verify and score (default: every project the split manifest declares).",
    )
    ap.add_argument(
        "--splits",
        nargs="+",
        choices=("diagnostic", "held_out"),
        default=["diagnostic"],
        help="Splits to evaluate (default: diagnostic only). held_out also needs --allow-held-out and --held-out-file.",
    )
    ap.add_argument("--allow-held-out", action="store_true", help="Explicitly authorise opening held_out files.")
    ap.add_argument(
        "--held-out-file",
        action="append",
        default=None,
        metavar="PROJECT=PATH",
        help="Held-out split file for a project (required for each project when held_out is requested).",
    )
    ap.add_argument("--out", type=Path, default=None, help="Output JSON path for pre-scores.")
    ap.add_argument(
        "--write-manifest",
        type=Path,
        default=None,
        help="Write a SHA-256 freeze manifest of the split manifest, the split files this run read (hashes from the "
        "split manifest), the scripts and the pinned authorities. Never opens a mixed or unrequested split file.",
    )
    args = ap.parse_args(argv)
    splits = tuple(dict.fromkeys(args.splits))
    held_out_files = parse_project_paths(args.held_out_file)
    # Decide held_out authority before any benchmark file is touched.
    if "held_out" in splits and not args.allow_held_out:
        print("REFUSED: held_out requires --allow-held-out", file=sys.stderr)
        return 2
    if "held_out" not in splits and (held_out_files or args.allow_held_out):
        print("REFUSED: --held-out-file / --allow-held-out given but held_out was not requested", file=sys.stderr)
        return 2

    try:
        manifest, manifest_raw = load_split_manifest_bytes(args.split_manifest, args.split_manifest_sha256)
    except SplitReadScopeError as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 2
    declared = manifest_projects(manifest)
    projects = args.projects or declared
    unknown = sorted(set(projects) - set(declared))
    if unknown:
        print(f"REFUSED: projects not declared in the split manifest: {unknown}", file=sys.stderr)
        return 2
    if "held_out" in splits:
        missing = sorted(set(projects) - set(held_out_files))
        if missing:
            print(f"REFUSED: --held-out-file missing for {missing}", file=sys.stderr)
            return 2

    auth_errors = verify_pinned_authorities()
    if auth_errors:
        print(f"AUTHORITY VERIFICATION FAILED ({len(auth_errors)} errors):", file=sys.stderr)
        for e in auth_errors:
            print(f"  - {e}", file=sys.stderr)
        return 1

    dataset_slots = load_dataset_slots()
    verified_benchmarks, verification_summaries, all_errors = load_verified_benchmarks(
        projects, splits, args.split_manifest, dataset_slots, held_out_files, args.allow_held_out,
        args.split_manifest_sha256,
    )

    if all_errors:
        print(f"BENCHMARK VERIFICATION FAILED ({len(all_errors)} errors):", file=sys.stderr)
        for e in all_errors:
            print(f"  - {e}", file=sys.stderr)
        return 1

    print("BENCHMARK INTEGRITY VERIFICATION PASSED (0 errors; pinned authorities match MAIN_COMMIT)")
    for proj, summ in verification_summaries.items():
        for sp, d in summ["denominators"].items():
            print(
                f"  {proj} [{sp}]: items={d['total']} recall={d['recall_denom']}, placement={d['placement_denom']}, "
                f"traps={d['negative_trap_denom']}, disputed={d['disputed_destination']}, unresolved={d['unresolved']}"
            )
        print(f"  {proj}: {summ['verified_quotes']} exact verbatim quotes (cross-split overlap not recomputed)")

    scores = compute_baseline_scores(verified_benchmarks, verification_summaries, projects, splits=splits)
    for proj in projects:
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
        used = [(proj, sp) for proj in projects for sp in splits]
        m = write_split_freeze_manifest(
            args.write_manifest, args.split_manifest, manifest, manifest_raw, used, args.out
        )
        print(f"Wrote freeze manifest to {args.write_manifest} ({len(m['files'])} files)")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
