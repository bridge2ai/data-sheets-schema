#!/usr/bin/env python3
"""Strict integrity verifier and machine-assisted pre-scorer for Recall Benchmark v1 (split-file read path).

Successor of verify_and_score_benchmark_v1_20261202.py (kept unchanged as the record of what ran).
Changes, Issue #6551, 2026-12-09:
  - The 20261202 verifier parsed the complete mixed-split benchmark file and validated
    every item, including held_out items, before score_record() filtered to the
    requested splits. "held_out is never scored" was true; "never read" was not.
  - This version reads ONLY per-split files written by split_benchmark_by_split_20261209.py.
    Diagnostic mode takes project names only. REGISTRY (in this file) pins the split
    manifest and each project's diagnostic file by repository-relative path, size and
    sha256; neither CLI accepts a path or hash override (issue 6714). Before any open, a
    registered file must be a regular file, not a symlink, of the pinned size, and its
    realpath must equal the registered path under the real repository root; the open does
    not follow links; the sha256 is checked before parsing; the embedded split and project
    are checked before items are used. Held-out files are not in the registry and
    diagnostic mode never resolves a held_out path.
  - Held-out mode needs --allow-held-out AND --held-out-file PROJECT=PATH (library:
    allow_held_out and held_out_file, issue 6727). The file must be the one the pinned
    manifest's held_out row names and is checked the same way.
  - load_verified_benchmarks (the CLI's loader) checks the metadata of every requested file,
    held_out and diagnostic, for every project before it opens the first benchmark item file:
    the manifest row, lstat (regular file, not a symlink, pinned size) and realpath, and that no
    two requested pairs reach the same file; and, by name, that no manifest row names the split
    manifest, another row's file or another project's registered diagnostic file. The split
    manifest is opened for this. So a request whose second
    held-out file is the wrong file, or missing, when the check runs opens no item file. Names are
    compared by Unicode canonical caseless matching. The preflight and the name checks never
    examine unrequested files, so a hard link from a requested file to an unrequested role's file
    under another name is not detected. (The CLI's output guard does stat every registered
    diagnostic path, without opening it, to refuse it as an output destination.) The name checks
    cover the whole manifest, so a manifest with one bad row refuses every read, single-file reads
    included. The checks see the files as they are at that moment. Each file is checked again, in
    full, when it is read (path, type, size, descriptor identity, digest); a refusal at that point
    comes after the files read before it.
    Content checks (sha256, embedded split, project, source hash) need the bytes and still run
    on each file as it is read, so a file that passes its metadata check but fails a content
    check is refused after the files before it were opened. The library refuses an empty or
    repeated split and a repeated project; the CLI removes repeated splits and projects
    (issues 6910, 6913, 6916, 6917, 6919, 6920, 6922 to 6925, 6927, 6928; 2026-12-14).
  - --out and --write-manifest are refused when they are, or lie inside, a benchmark
    directory, or name a registered input or a code file the freeze records, and they replace
    the destination rather than truncate it. The freeze records the scores bytes this run
    wrote, never a file it did not write (issue 6729). The comparison is by device and inode,
    not by spelling, and write_output repeats it, so every write path is guarded (issue 6737).
  - Non-benchmark inputs (the freeze's code files, Phase 2's live-run files) are read by
    read_input: no symlink, nothing inside a benchmark directory, opened without following a
    link and read only if the descriptor is the file the check saw (issue 6736).
  - Cross-split line and 8-gram overlap needs both splits in one process, so it is no
    longer computed here (reported as cross_split_overlap_checked: false). Its result
    (0 overlap) was established at freeze by the 20261202 verifier; the split tool
    records the source sha256 that result applies to.
  - The projects are those REGISTRY pins (CHORUS, CM4AI); another project needs a
    registry entry in this file. BASELINE_ARMS lists only the v1 baselines.
  - Scoring logic is unchanged and reproduces the committed v1 diagnostic baseline scores.

Purpose:
  1. Mechanically verify the requested per-split files of the adjudication YAMLs in
     notes/v9_recall_benchmark_v1_20261202/ (split under ..._split/) against:
       - pinned adjudication authorities at pinned origin/main commit
         936158f3925b4da5cb896f9d27e2c667e21f093a (schema 3.2.1, source_manifest.yaml,
         notes/adjudication_rulings_2026-09-01.md) — loaded from immutable Git blobs
         so frozen Benchmark v1 remains stable as main evolves,
       - pinned source bundles & chunk manifests at pinned origin/main commit
         (SHA-256 + MD5 verified against the frozen Git blobs),
       - exact whitespace-normalized verbatim quote presence inside each cited
         chunk_id and 1-based inclusive line span,
       - (cross-split line-span overlap is not recomputed here; see the changes above),
       - induced LinkML Dataset slots in data_sheets_schema_all.yaml (3.2.1),
       - closed disposition / split / origin / operational_status enums,
         conditional-on-status taxonomy invariant, and trap_spec/match_spec schemas.
  2. Run transparent, non-certifying machine-assisted pre-scoring against pinned
     baseline cohorts across three orthogonal metrics (Supported-Fact Recall,
     Structured-Slot Placement, Negative-Trap Avoidance):
       - defaults to --splits diagnostic (held_out is reserved for explicit
         Phase 3 evaluation via --splits diagnostic held_out --allow-held-out
         --held-out-file PROJECT=PATH),
       - enforces release identity on supported_nested_resource items (root
         single-release slots never receive credit under overarching referents,
         and single-release root matching requires the record's own id/doi to
         match resource_match_doi),
       - evaluates negative traps recursively across root and nested resources[],
       - enforces disallowed_slots and single-slot scoping on conditional items,
       - separates auto_confirmed recall from needs_review / unverified lexical
         mentions and disallowed_slot_hit violations.
  3. Optionally emit a deterministic SHA-256 freeze manifest covering the split manifest,
     the split files read, executable scripts, tests, pinned adjudication authorities
     and the scores this run wrote.

Inputs:
  - notes/v9_recall_benchmark_v1_20261202_split/split_manifest.json and the diagnostic files REGISTRY pins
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
import errno
import hashlib
import json
import os
import posixpath
import re
import stat
import subprocess
import sys
import unicodedata
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path
from typing import Any, NamedTuple

import yaml
from linkml_runtime.utils.schemaview import SchemaView

sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parents[2]
BENCH_REL = "notes/v9_recall_benchmark_v1_20261202"
SPLIT_REL = "notes/v9_recall_benchmark_v1_20261202_split"
BENCH_DIR = ROOT / BENCH_REL
SPLIT_DIR = ROOT / SPLIT_REL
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


class RegisteredFile(NamedTuple):
    """A repository-relative path pinned by sha256 and size."""

    path: str
    sha256: str
    size: int


class BenchmarkRegistry(NamedTuple):
    """Everything diagnostic mode may open (issue 6714): the split manifest and one diagnostic file per project.

    Held-out files are never listed here. Held-out mode takes an explicit path, checked against the held_out row of
    the pinned split manifest. Neither CLI accepts a path or hash override; tests pass a synthetic registry to the
    library functions and to main().
    """

    root: Path
    split_manifest: RegisteredFile
    diagnostic: dict[str, RegisteredFile]
    protected_dirs: tuple[str, ...] = (BENCH_REL, SPLIT_REL)


REGISTRY = BenchmarkRegistry(
    root=ROOT,
    split_manifest=RegisteredFile(
        f"{SPLIT_REL}/{SPLIT_MANIFEST_NAME}",
        "c617fdbda18436942265f6d0ca4b94f2de72453b349f907071381a98499e3fa5",
        1795,
    ),
    diagnostic={
        "CHORUS": RegisteredFile(
            f"{SPLIT_REL}/chorus_adjudication_v1.diagnostic.yaml",
            "8d9c0c681b840e3b4e4c392b5551fc7b0d77bda8f2889a47672882f36a7ecec0",
            58795,
        ),
        "CM4AI": RegisteredFile(
            f"{SPLIT_REL}/cm4ai_adjudication_v1.diagnostic.yaml",
            "e9cff9eb4d6a884a4ea50b6b91f118bfcc5311ceb1c237887544d538c8a50460",
            73453,
        ),
    },
)
SPLIT_MANIFEST_SHA256 = REGISTRY.split_manifest.sha256

# Every benchmark file this module opened, in order: repository-relative path, split and role.
# The Phase 2 scorer derives held_out_accessed from it (issue 6729).
ACCESS_LOG: list[dict[str, Any]] = []


def _registered_real(registry: BenchmarkRegistry, rel: str) -> str:
    """The registry root's realpath joined with the lexical relative path, so a symlink anywhere in rel breaks equality."""
    parts = rel.split("/")
    if rel.startswith("/") or any(p in ("", ".", "..") for p in parts):
        raise SplitReadScopeError(f"{rel!r}: a registered path must be repository-relative")
    return os.path.join(os.path.realpath(registry.root), *parts)


def _check_registered(candidate: Path, rel: str, pinned_size: int, registry: BenchmarkRegistry) -> os.stat_result:
    """The checks _read_registered makes before its open, by lstat and realpath only; opens nothing (issue 6910).

    lstat must show a regular file, not a symlink, of the pinned size, and the candidate's realpath must equal
    _registered_real(rel).
    """
    cand = os.fspath(candidate)
    shown = os.path.basename(cand)
    try:
        st = os.lstat(cand)
    except OSError:
        raise SplitReadScopeError(f"{shown}: not found; refusing to open") from None
    if stat.S_ISLNK(st.st_mode):
        raise SplitReadScopeError(f"{shown}: is a symlink; refusing to open")
    if not stat.S_ISREG(st.st_mode):
        raise SplitReadScopeError(f"{shown}: not a regular file; refusing to open")
    if os.path.realpath(cand) != _registered_real(registry, rel):
        raise SplitReadScopeError(f"{shown}: not the registered file {rel}; refusing to open")
    if st.st_size != pinned_size:
        raise SplitReadScopeError(f"{shown}: size differs from the registered size; refusing to open")
    return st


def _read_registered(
    candidate: Path,
    rel: str,
    pinned_sha256: str,
    pinned_size: int,
    registry: BenchmarkRegistry,
    *,
    split: str | None,
    role: str,
) -> bytes:
    """Open one registered file. This is the only route by which this module reads benchmark bytes.

    Before the open: _check_registered. The open does not follow links and must reach the inode lstat saw. The
    sha256 is checked on the bytes before anything parses them.
    """
    cand = os.fspath(candidate)
    shown = os.path.basename(cand)
    st = _check_registered(candidate, rel, pinned_size, registry)
    raw = _open_checked(cand, st, shown, on_open=lambda: ACCESS_LOG.append({"path": rel, "split": split, "role": role}))
    if sha256_bytes(raw) != pinned_sha256:
        raise SplitReadScopeError(f"{shown}: sha256 does not match the registered value; not parsed")
    return raw


def _open_checked(cand: str, st: os.stat_result, shown: str, on_open: Any = None) -> bytes:
    """Open cand without following a link; read it only if the descriptor is the regular file lstat saw (issue 6736).

    O_NOFOLLOW refuses a link at the last component. The fstat comparison (device and inode) refuses any other file the
    name reaches by the time of the open, including one reached through a parent directory swapped after the check.
    Known limits (accepted in PR 6712 review 3): a writer that truncates and refills this same inode between the lstat
    and the read is not seen, because device and inode still match. A registered file's sha256 then refuses those bytes
    before any parse; an input with no pinned hash (a live-run or code file) is read as found. A hard link to protected
    data at an input's path is not seen either.
    """
    try:
        fd = os.open(cand, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    except OSError as exc:
        why = "is now a symlink" if exc.errno in (errno.ELOOP, errno.EMLINK) else "could not be opened"
        raise SplitReadScopeError(f"{shown}: {why}; refusing to read") from None
    if on_open is not None:
        on_open()
    with os.fdopen(fd, "rb") as fh:
        fst = os.fstat(fh.fileno())
        if not stat.S_ISREG(fst.st_mode) or (fst.st_dev, fst.st_ino) != (st.st_dev, st.st_ino):
            raise SplitReadScopeError(f"{shown}: replaced between the check and the open; refusing to read")
        return fh.read()


def _split_dir_rel(registry: BenchmarkRegistry) -> str:
    return posixpath.dirname(registry.split_manifest.path)


def load_split_manifest(registry: BenchmarkRegistry = REGISTRY) -> tuple[dict[str, Any], bytes]:
    """Read the registered split manifest and return (manifest, raw bytes); nothing else is opened.

    Its rows are shape-checked, and checked by name against the registry: no row may name the split manifest, a file
    another row names, or a registered diagnostic file other than its own (issue 6920); no two projects' diagnostic
    pins may name one file (issue 6924). Names are compared by canonical caseless matching (issues 6923, 6927).
    These checks cover the whole manifest, so a manifest with one bad row refuses every read, single-file reads
    included.
    """
    m = registry.split_manifest
    raw = _read_registered(
        Path(registry.root) / m.path, m.path, m.sha256, m.size, registry, split=None, role="split_manifest"
    )
    manifest = json.loads(raw.decode("utf-8"))
    if (
        not isinstance(manifest, dict)
        or manifest.get("split_manifest_version") != 1
        or not isinstance(manifest.get("files"), list)
    ):
        raise SplitReadScopeError(f"{SPLIT_MANIFEST_NAME}: not a split manifest")
    seen: set[tuple[str, str]] = set()
    for e in manifest["files"]:
        required = ("project", "split", "file", "sha256", "bytes", "item_count", "source_file", "source_sha256")
        if not isinstance(e, dict) or any(k not in e for k in required):
            raise SplitReadScopeError(f"{SPLIT_MANIFEST_NAME}: malformed row")
        if e["split"] not in VALID_SPLITS or Path(e["file"]).name != e["file"] or e["file"] in ("", ".", ".."):
            raise SplitReadScopeError(f"{SPLIT_MANIFEST_NAME}: malformed row for project {e['project']!r}")
        key = (e["project"], e["split"])
        if key in seen:
            raise SplitReadScopeError(f"{SPLIT_MANIFEST_NAME}: duplicate row for {key}")
        seen.add(key)
    # Issue 6920: by name only, so no row can send a read to a file the registry gives another role. A row may not
    # name the split manifest, a file another row names, or a registered diagnostic file other than its own. Names are
    # compared by canonical caseless matching (issues 6923, 6927): on a case-insensitive volume two spellings are one
    # file, and these checks never examine unrequested files, so the name is all they can compare for them.
    split_dir = _split_dir_rel(registry)
    manifest_key = _name_key(m.path)
    owner_of: dict[str, tuple[str, str]] = {}
    for proj, pin in registry.diagnostic.items():
        k = _name_key(pin.path)
        if k == manifest_key:
            raise SplitReadScopeError(f"the registry pins the split manifest as the diagnostic file of {proj}")
        if k in owner_of:  # issue 6924: one owner per file, whatever the registry's order
            raise SplitReadScopeError(
                f"the registry pins one diagnostic file for both {owner_of[k][0]} and {proj}; refusing to open"
            )
        owner_of[k] = (proj, "diagnostic")
    named: set[str] = set()
    for e in manifest["files"]:
        k = _name_key(f"{split_dir}/{e['file']}")
        key = (e["project"], e["split"])
        if k == manifest_key:
            raise SplitReadScopeError(f"{SPLIT_MANIFEST_NAME}: the {key} row names the split manifest")
        if k in named:
            raise SplitReadScopeError(f"{SPLIT_MANIFEST_NAME}: {e['file']} is named by more than one row")
        if k in owner_of and owner_of[k] != key:
            raise SplitReadScopeError(
                f"{SPLIT_MANIFEST_NAME}: the {key} row names the registered diagnostic file of {owner_of[k][0]}"
            )
        named.add(k)
    return manifest, raw


def _name_key(rel: str) -> str:
    """A path as the name checks compare it, by Unicode canonical caseless matching, NFD(casefold(NFD(rel))): two
    spellings a case-insensitive, normalization-insensitive volume treats as one file compare equal (issue 6923).
    Canonical, not compatibility, decomposition, so a superscript digit stays distinct from the digit (issue 6927).
    Full case folding still equates a few names that differ by more than case, such as the ff ligature and ff, or the
    sharp s and ss. Where a volume keeps such names apart, the check refuses them, which is the safe direction."""
    return unicodedata.normalize("NFD", unicodedata.normalize("NFD", rel).casefold())


def manifest_entry_for(manifest: dict[str, Any], project: str, split: str) -> dict[str, Any]:
    """Select the row by (project, split). Resolves and opens nothing."""
    for entry in manifest["files"]:
        if entry["project"] == project and entry["split"] == split:
            return entry
    raise SplitReadScopeError(f"no {split} split file registered for project {project!r}")


def _locate_split_file(
    project: str,
    split: str,
    *,
    held_out_file: Path | None,
    allow_held_out: bool,
    registry: BenchmarkRegistry,
) -> tuple[Path, str, dict[str, Any]]:
    """Decide which file (project, split) may open: (candidate, registered relative path, manifest row).

    These refusals come from the arguments alone, before anything is opened: an invalid split; in diagnostic mode, a
    path argument or a project with no registered diagnostic file; in held-out mode, a request without permission or
    without a path. Otherwise the split manifest is opened, and a path that is not the manifest row's file is refused
    by the caller's identity check after that. No benchmark item file is examined here.
    """
    if split not in VALID_SPLITS:
        raise SplitReadScopeError(f"invalid split {split!r}")
    pinned = None
    if split == "diagnostic":
        if held_out_file is not None:
            raise SplitReadScopeError("diagnostic mode takes no file path; it opens only the registered file")
        pinned = registry.diagnostic.get(project)
        if pinned is None:
            raise SplitReadScopeError(f"no diagnostic file registered for project {project!r}")
    else:
        if not allow_held_out:
            raise SplitReadScopeError("held_out access requires an explicit allow_held_out / --allow-held-out")
        if held_out_file is None:
            raise SplitReadScopeError("held_out access requires an explicit held-out file (--held-out-file PROJECT=PATH)")
    manifest, _ = load_split_manifest(registry)
    entry = manifest_entry_for(manifest, project, split)
    rel = f"{_split_dir_rel(registry)}/{entry['file']}"
    if pinned is not None:
        if (pinned.path, pinned.sha256, pinned.size) != (rel, entry["sha256"], entry["bytes"]):
            raise SplitReadScopeError(f"{project}: the registry and the split manifest disagree; refusing to open")
        return Path(registry.root) / pinned.path, rel, entry
    assert held_out_file is not None
    return Path(held_out_file), rel, entry


def preflight_split_files(
    projects: list[str],
    splits: tuple[str, ...],
    held_out_files: dict[str, Path],
    allow_held_out: bool,
    registry: BenchmarkRegistry = REGISTRY,
) -> None:
    """Check every requested (project, split) file's metadata before any benchmark item file is opened (issue 6910).

    The checks are those of _locate_split_file and _check_registered: the split manifest is opened (once per pair),
    and each benchmark file is examined by lstat and realpath only. No two requested pairs may reach the same file,
    by registered path or by device and inode (issue 6916). An empty split tuple, a split named twice and a project
    named twice are refused (issues 6913, 6919). Content checks (sha256, embedded split, project and source hash) need
    the bytes, so they still run on each file as it is read: a file that passes these checks and fails a content
    check is refused after the files read before it (issue 6917).
    """
    if not splits:
        raise SplitReadScopeError("no split requested")
    if len(set(splits)) != len(splits):
        raise SplitReadScopeError(f"a split is requested more than once: {list(splits)}")
    if len(set(projects)) != len(projects):
        raise SplitReadScopeError(f"a project is requested more than once: {list(projects)}")
    by_rel: dict[str, tuple[str, str]] = {}
    by_inode: dict[tuple[int, int], tuple[str, str]] = {}
    for proj in projects:
        for sp in splits:
            candidate, rel, entry = _locate_split_file(
                proj,
                sp,
                held_out_file=held_out_files.get(proj) if sp == "held_out" else None,
                allow_held_out=allow_held_out,
                registry=registry,
            )
            st = _check_registered(candidate, rel, entry["bytes"], registry)
            inode = (st.st_dev, st.st_ino)
            other = by_rel.get(rel) or by_inode.get(inode)
            if other is not None:
                raise SplitReadScopeError(
                    f"{proj} {sp} and {other[0]} {other[1]} reach the same file {posixpath.basename(rel)}; refusing to open"
                )
            by_rel[rel] = by_inode[inode] = (proj, sp)


def read_split_benchmark(
    project: str,
    split: str,
    *,
    held_out_file: Path | None = None,
    allow_held_out: bool = False,
    registry: BenchmarkRegistry = REGISTRY,
) -> dict[str, Any]:
    """Open exactly one benchmark file for (project, split).

    diagnostic: the file the registry pins for the project, which must also be the split manifest's diagnostic row.
    No path argument is accepted. held_out: needs allow_held_out AND an explicit held_out_file, which must be the
    file the manifest's held_out row names (issue 6727). A missing permission or path is refused from the arguments
    alone, before anything is opened; a path that is not the row's file is refused after the split manifest is read
    and before the file is opened. _read_registered checks identity before the open and sha256 before the parse. The embedded split,
    project and source hash are checked before the items are used. load_verified_benchmarks calls
    preflight_split_files before its reads. A caller that reads several files in turn without it (the Phase 2 scorer
    reads diagnostic files only) gets each file's own checks at its read, not a check of all of them first.
    """
    candidate, rel, entry = _locate_split_file(
        project, split, held_out_file=held_out_file, allow_held_out=allow_held_out, registry=registry
    )
    raw = _read_registered(candidate, rel, entry["sha256"], entry["bytes"], registry, split=split, role="benchmark")
    data = yaml.safe_load(raw.decode("utf-8"))
    name = posixpath.basename(rel)
    meta = data.get("split_file") if isinstance(data, dict) else None
    if not isinstance(meta, dict) or meta.get("holds_split") != split:
        raise SplitReadScopeError(f"{name}: split_file.holds_split is not {split!r}")
    if data.get("project") != project:
        raise SplitReadScopeError(f"{name}: registered project is not {project!r}")
    if meta.get("source_sha256") != entry["source_sha256"]:
        raise SplitReadScopeError(f"{name}: source sha256 differs from the split manifest")
    items = data.get("items")
    if not isinstance(items, list) or any(not isinstance(it, dict) or it.get("split") != split for it in items):
        raise SplitReadScopeError(f"{name}: contains items outside split {split!r}")
    if len(items) != entry["item_count"] or meta.get("item_count") != len(items):
        raise SplitReadScopeError(f"{name}: item count differs from the split manifest")
    return data


def _code_files() -> list[Path]:
    return [
        Path(__file__).resolve(),
        ROOT / "scripts" / "adhoc" / "split_benchmark_by_split_20261209.py",
        ROOT / "tests" / "test_benchmark_split_read_scope.py",
    ]


def _protected_files() -> list[Path]:
    """Files no output may replace (issue 6744): the freeze's code inputs and the Phase 2 scorer, so the shared guard
    (--out and a direct freeze) refuses it as well as Phase 2's own guard. Not the freeze's recorded set."""
    return [*_code_files(), ROOT / "scripts" / "adhoc" / "score_phase2_canaries_20261209.py"]


def _identity(path: Any) -> tuple[int, int] | None:
    """(device, inode) of what path names, following links; None when nothing is there."""
    try:
        st = os.stat(path)
    except OSError:
        return None
    return st.st_dev, st.st_ino


def _ancestor_identities(path: Any) -> set[tuple[int, int]]:
    """Identities of path's nearest existing ancestor and of every directory above it (issue 6737).

    Each parent is taken by the kernel's own '..', and the path is not normalised lexically, so no spelling of a
    directory (letter case, a symlink) changes the answer.
    """
    p = os.fspath(path)
    p = os.path.dirname(p if os.path.isabs(p) else os.path.join(os.getcwd(), p))
    while _identity(p) is None and os.path.dirname(p) != p:
        p = os.path.dirname(p)
    ids: set[tuple[int, int]] = set()
    while (key := _identity(p)) is not None and key not in ids:
        ids.add(key)
        p = os.path.join(p, "..")
    return ids


def _protected_dir_ids(registry: BenchmarkRegistry) -> set[tuple[int, int]]:
    return {i for reg in (REGISTRY, registry) for d in reg.protected_dirs if (i := _identity(Path(reg.root) / d))}


def _inside_protected_dir(path: Any, registry: BenchmarkRegistry) -> bool:
    """path is a benchmark directory or lies at any depth inside one, compared by device and inode (issue 6737)."""
    dirs = _protected_dir_ids(registry)
    return _identity(path) in dirs or bool(dirs & _ancestor_identities(path))


def refuse_benchmark_alias(path: Path, registry: BenchmarkRegistry = REGISTRY) -> None:
    """Refuse a non-benchmark input (a live record, provenance, gate or transcript file) before it is opened when it
    is a symlink or lies inside a benchmark directory (issues 6729, 6737). A hard link cannot be seen this way."""
    p = os.fspath(path)
    if os.path.islink(p):
        raise SplitReadScopeError(f"{os.path.basename(p)}: is a symlink; refusing to read")
    if _inside_protected_dir(p, registry):
        raise SplitReadScopeError(f"{os.path.basename(p)}: resolves inside a benchmark directory; refusing to read")


def read_input(path: Path, registry: BenchmarkRegistry = REGISTRY) -> bytes:
    """Read a non-benchmark input (a live-run file, a freeze code file) through the checked open (issue 6736).

    lstat must show a regular file, not a symlink, outside every benchmark directory; the open does not follow links
    and the descriptor must be the file lstat saw. See _open_checked for the known limits.
    """
    p = os.fspath(path)
    shown = os.path.basename(p)
    try:
        st = os.lstat(p)
    except OSError:
        raise SplitReadScopeError(f"{shown}: not found; refusing to read") from None
    if stat.S_ISLNK(st.st_mode):
        raise SplitReadScopeError(f"{shown}: is a symlink; refusing to read")
    if not stat.S_ISREG(st.st_mode):
        raise SplitReadScopeError(f"{shown}: not a regular file; refusing to read")
    if _inside_protected_dir(p, registry):
        raise SplitReadScopeError(f"{shown}: resolves inside a benchmark directory; refusing to read")
    return _open_checked(p, st, shown)


def check_output_destination(dest: Path, registry: BenchmarkRegistry = REGISTRY, inputs: Any = ()) -> None:
    """Refuse an output path that is or lies inside a benchmark directory, or that names a registered input, a given
    input or a code file the freeze records (issues 6729, 6737).

    Compared by device and inode: the destination (when it exists) and its nearest existing ancestor and every
    directory above it, against every protected directory and file, so no other spelling (letter case, a symlink, a
    hard link) passes. '..' is refused, since a directory created later could change where it leads. Called before
    anything is read or created, and again by write_output.
    """
    p = os.fspath(dest)
    name = os.path.basename(p)
    if ".." in Path(p).parts:
        raise SplitReadScopeError(f"{name}: an output path may not contain '..'")
    dirs = _protected_dir_ids(registry)
    registered = [
        Path(reg.root) / f.path for reg in (REGISTRY, registry) for f in (reg.split_manifest, *reg.diagnostic.values())
    ]
    files = {_identity(f) for f in (*registered, *_protected_files(), *inputs)}
    own = _identity(p)
    if (own is not None and (own in dirs or own in files)) or dirs & _ancestor_identities(p):
        raise SplitReadScopeError(f"{name}: output would overwrite or write inside a protected input or directory")


def write_output(dest: Path, data: bytes, registry: BenchmarkRegistry = REGISTRY, inputs: Any = ()) -> None:
    """Check dest with check_output_destination, then write a new temporary file beside it and rename it over dest: an
    existing dest is replaced, never truncated in place, so a hard link at dest cannot carry the write into another
    file."""
    check_output_destination(dest, registry, inputs)
    dest = Path(dest)
    tmp = dest.with_name(f".{dest.name}.{os.getpid()}.tmp")
    with open(tmp, "xb") as fh:
        fh.write(data)
    os.replace(tmp, dest)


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
    *,
    allow_held_out: bool = False,
    held_out_file: Path | None = None,
    registry: BenchmarkRegistry = REGISTRY,
) -> tuple[dict[str, Any], list[str], dict[str, Any]]:
    """Verify the one benchmark file for (project, split); see read_split_benchmark for what may be opened."""
    errors: list[str] = []
    data = read_split_benchmark(
        project,
        requested_split,
        held_out_file=held_out_file,
        allow_held_out=allow_held_out,
        registry=registry,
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
    manifest: dict[str, Any],
    manifest_raw: bytes,
    used: list[tuple[str, str]],
    scores: tuple[Path, bytes] | None = None,
    registry: BenchmarkRegistry = REGISTRY,
    inputs: Any = (),
) -> dict[str, Any]:
    """Freeze manifest for a split-file run (issues 6713, 6729, 6736, 6737).

    Records: the split manifest (bytes already read and checked), the split files this run read and the mixed sources
    (both from the hashes the split manifest holds; not opened here), the code files (read by read_input), the three
    pinned authorities (from git), and the scores output from the bytes this run wrote (scores = (path, bytes)); an
    existing file at that path is never opened. out_path is checked before anything is read; the scores path and
    inputs are protected as well.
    """
    protected = (*inputs, *([scores[0]] if scores is not None else []))
    check_output_destination(out_path, registry, protected)
    entries: list[dict[str, Any]] = [{
        "path": registry.split_manifest.path,
        "source": "working_tree",
        "bytes": len(manifest_raw),
        "sha256": sha256_bytes(manifest_raw),
    }]
    split_dir = _split_dir_rel(registry)
    sources: dict[str, str] = {}
    for proj, sp in sorted(set(used)):
        e = manifest_entry_for(manifest, proj, sp)
        entries.append({
            "path": f"{split_dir}/{e['file']}",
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
    for p in _code_files():
        if not os.path.lexists(p):
            continue
        raw = read_input(p, registry)
        entries.append({"path": _rel_to_root(p), "source": "working_tree", "bytes": len(raw), "sha256": sha256_bytes(raw)})
    if scores is not None:
        scores_path, scores_raw = scores
        entries.append({
            "path": _rel_to_root(scores_path),
            "source": "written_by_this_run",
            "bytes": len(scores_raw),
            "sha256": sha256_bytes(scores_raw),
        })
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
    write_output(out_path, (json.dumps(result, indent=2, sort_keys=True) + "\n").encode("utf-8"), registry, protected)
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
    dataset_slots: set[str],
    held_out_files: dict[str, Path],
    allow_held_out: bool,
    registry: BenchmarkRegistry = REGISTRY,
) -> tuple[dict[str, dict[str, Any]], dict[str, Any], list[str]]:
    """Load and verify per-split files; only the requested splits are touched.

    held_out needs allow_held_out and an explicit file for every project, refused before anything is opened (issue 6727).
    Every requested file is then checked by preflight_split_files before the first one is opened, and a split named
    twice is refused (issues 6910, 6913).
    """
    if "held_out" in splits:
        if not allow_held_out:
            raise SplitReadScopeError("held_out access requires an explicit allow_held_out / --allow-held-out")
        missing = sorted(set(projects) - set(held_out_files))
        if missing:
            raise SplitReadScopeError(f"held_out access requires an explicit held-out file for {missing}")
    preflight_split_files(projects, splits, held_out_files, allow_held_out, registry)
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
                allow_held_out=allow_held_out,
                held_out_file=held_out_files[proj] if sp == "held_out" else None,
                registry=registry,
            )
            errors.extend(errs)
            parts.append(data)
            proj_summaries[sp] = summ
        benchmarks[proj] = merge_split_benchmarks(parts)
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


def main(argv: list[str] | None = None, *, registry: BenchmarkRegistry | None = None) -> int:
    """CLI. Diagnostic mode takes project names only; the files come from REGISTRY. `registry` is for tests."""
    registry = REGISTRY if registry is None else registry
    ap = argparse.ArgumentParser(description="Verify and pre-score Recall Benchmark v1 from per-split files.")
    ap.add_argument(
        "--projects",
        nargs="+",
        default=None,
        help="Projects to verify and score (default: every project with a registered diagnostic file).",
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
    ap.add_argument(
        "--out",
        type=Path,
        default=None,
        help="Output JSON path for pre-scores. Refused inside a benchmark directory or on a registered input or code file.",
    )
    ap.add_argument(
        "--write-manifest",
        type=Path,
        default=None,
        help="Write a SHA-256 freeze manifest: the split manifest, the split files this run read and the mixed "
        "sources (hashes from the split manifest; not opened), the code files, the pinned authorities and the "
        "scores this run wrote. Refused where --out is refused, and equal to --out.",
    )
    args = ap.parse_args(argv)
    splits = tuple(dict.fromkeys(args.splits))
    try:
        held_out_files = parse_project_paths(args.held_out_file)
    except SplitReadScopeError as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 2
    # Decide held_out authority from the arguments alone, before any file is touched.
    if "held_out" in splits and not args.allow_held_out:
        print("REFUSED: held_out requires --allow-held-out", file=sys.stderr)
        return 2
    if "held_out" not in splits and (held_out_files or args.allow_held_out):
        print("REFUSED: --held-out-file / --allow-held-out given but held_out was not requested", file=sys.stderr)
        return 2
    projects = list(dict.fromkeys(args.projects)) if args.projects else sorted(registry.diagnostic)
    if "diagnostic" in splits:
        unknown = sorted(set(projects) - set(registry.diagnostic))
        if unknown:
            print(f"REFUSED: no diagnostic file registered for {unknown}", file=sys.stderr)
            return 2
    if "held_out" in splits:
        missing = sorted(set(projects) - set(held_out_files))
        extra = sorted(set(held_out_files) - set(projects))
        if missing or extra:
            print(f"REFUSED: --held-out-file missing for {missing} / given for unrequested {extra}", file=sys.stderr)
            return 2
    dests = [d for d in (args.out, args.write_manifest) if d is not None]
    try:
        for d in dests:
            check_output_destination(d, registry, inputs=held_out_files.values())
        if len(dests) == 2 and os.path.realpath(dests[0]) == os.path.realpath(dests[1]):
            raise SplitReadScopeError("--out and --write-manifest name the same file")
    except SplitReadScopeError as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 2

    auth_errors = verify_pinned_authorities()
    if auth_errors:
        print(f"AUTHORITY VERIFICATION FAILED ({len(auth_errors)} errors):", file=sys.stderr)
        for e in auth_errors:
            print(f"  - {e}", file=sys.stderr)
        return 1

    dataset_slots = load_dataset_slots()
    try:
        manifest, manifest_raw = load_split_manifest(registry)
        verified_benchmarks, verification_summaries, all_errors = load_verified_benchmarks(
            projects, splits, dataset_slots, held_out_files, args.allow_held_out, registry
        )
    except SplitReadScopeError as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 2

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

    scores_raw: bytes | None = None
    try:  # every write repeats the output check (issue 6737)
        if args.out is not None:
            scores_raw = (json.dumps(scores, indent=2, sort_keys=True) + "\n").encode("utf-8")
            args.out.parent.mkdir(parents=True, exist_ok=True)
            write_output(args.out, scores_raw, registry, held_out_files.values())
            print(f"\nWrote pre-score diagnostics to {args.out} ({len(scores_raw)} bytes)")

        if args.write_manifest is not None:
            used = [(proj, sp) for proj in projects for sp in splits]
            args.write_manifest.parent.mkdir(parents=True, exist_ok=True)
            m = write_split_freeze_manifest(
                args.write_manifest,
                manifest,
                manifest_raw,
                used,
                scores=(args.out, scores_raw) if scores_raw is not None else None,
                registry=registry,
                inputs=held_out_files.values(),
            )
            print(f"Wrote freeze manifest to {args.write_manifest} ({len(m['files'])} files)")
    except SplitReadScopeError as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 2

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
