#!/usr/bin/env python3
"""Integrity verifier for source-backed recall benchmark v2 (AI-READI and VOICE, December 2026 documents).

Purpose: verify a v2 items file and sweep file (or a v2 split manifest and the files it pins) against the
  pinned authorities, and report findings with stable codes. The rules, formats and codes are defined in
  notes/v9_recall_benchmark_v2_20261209/VERIFIER_INTERFACE.md; the protocol is
  notes/v9_recall_benchmark_v2_20261209/BENCHMARK_SPEC.md (sections 3 to 5).
Runs: inside the key builder's workspace, outside every checkout. Standard library and PyYAML only; no git,
  no network, no import from this repository. Every path is relative to --workspace and must stay inside it.
Inputs: --project P --items REL --sweep REL, or --split-manifest REL; the authorities pinned in REGISTRY.
Outputs: the --diagnostics file inside the workspace (one finding per line, may quote item text); one JSON
  line of counts on standard output (no ids, quotes, facts, reasons or paths); exit 0 clean, 1 findings,
  2 could not verify.
Serves: benchmark v2 step 2, the verifier PR #6781 (spec section 8). Issues 6753, 6755, 6758, 6763, 6766, 6770;
  review issues 6782 to 6884; follow-up issues 6834, 6882, 6885 and review issues 6887 to 6901.
Requires: PyYAML, and a Python 3.10 or later whose sys module has the integer-string limit it sets and restores
  (sys.get_int_max_str_digits and sys.set_int_max_str_digits; issues 6874, 6885, 6901). Run on CPython 3.10.16,
  3.12 and 3.13.
Date: 2026-12-11; revised 2026-12-12 (version 7).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any, NoReturn, TypeGuard

import yaml

VERIFIER_VERSION = 7

# The longest decimal integer an input may hold, in digits, a sign and YAML's "_" separators not counted: the
# interpreter's default integer-string limit, applied for the run whatever limit the interpreter was started with
# (issue 6874).
MAX_INT_DIGITS = 4300


@dataclass(frozen=True)
class Pin:
    path: str
    sha256: str
    bytes: int


@dataclass(frozen=True)
class ProjectPins:
    bundle: Pin
    chunk_manifest: Pin


@dataclass(frozen=True)
class Registry:
    pinned_authority_commit: str
    schema_version: str
    schema: Pin
    projects: dict[str, ProjectPins]


# Spec section 2, read from main at 47498a53d. The command line cannot override these.
REGISTRY = Registry(
    pinned_authority_commit="47498a53d1d5eba57937116e74021817c1b52e52",
    schema_version="3.3.0",
    schema=Pin(
        "src/data_sheets_schema/schema/data_sheets_schema_all.yaml",
        "3a819105c4ada1b90c2e1c82a925493a4f673a07d7a1d15e5b1aff491aa0ccb6",
        1447525,
    ),
    projects={
        "AI_READI": ProjectPins(
            Pin(
                "data/release_2026-12/AI_READI_preprocessed.txt",
                "d836f4e508f7ee13e429112973992be1b02dfbf1f376c11a7c7457e0fea2c38a",
                436690,
            ),
            Pin(
                "data/release_2026-12/AI_READI_preprocessed_chunks.yaml",
                "0539b630719fe2cd0d8185fafd355384799b884e29daf3f0e263b911dc163c77",
                5117,
            ),
        ),
        "VOICE": ProjectPins(
            Pin(
                "data/release_2026-12/VOICE_preprocessed.txt",
                "8b405c7c7a1f82e8d70efd0a7144b806281952f554602485769007e8d9b77be7",
                357936,
            ),
            Pin(
                "data/release_2026-12/VOICE_preprocessed_chunks.yaml",
                "b7a8c752f0617b902dacfa3c59f3611a982b0c5aa13b8b4e4e152814c0523aa4",
                4738,
            ),
        ),
    },
)

# Codes that mean the run could not verify (exit 2). Every other code is a finding (exit 1).
FATAL_CODES = frozenset({"E_AUTH_MISSING", "E_AUTH_PIN", "E_AUTH_INCONSISTENT", "E_INPUT", "E_PARSE", "E_OUTPUT"})
FINDING_CODES = frozenset(
    {
        "E_DUPLICATE_KEY",
        "E_TOP_KEY",
        "E_ITEM_KEY",
        "E_BENCHMARK_VERSION",
        "E_PROJECT",
        "E_PIN_FIELD",
        "E_ID_MISSING",
        "E_ID_DUPLICATE",
        "E_SPLIT",
        "E_HISTORICAL_TRANSITION",
        "E_HISTORICAL_SLOT",
        "E_ORIGIN",
        "E_DISPOSITION",
        "E_ORIGIN_DISPOSITION",
        "E_OP_STATUS",
        "E_CONDITIONAL_STATUS",
        "E_RESOURCE_DOI",
        "E_REQUIRED_TEXT",
        "E_FIELD_TYPE",
        "E_SLOT_OVERLAP",
        "E_EVIDENCE_EMPTY",
        "E_EVIDENCE_KEY",
        "E_CHUNK_UNKNOWN",
        "E_CHUNK_PREAMBLE",
        "E_LINES_INVALID",
        "E_LINES_OUTSIDE_CHUNK",
        "E_QUOTE_EMPTY",
        "E_QUOTE_NOT_VERBATIM",
        "E_MATCH_SPEC",
        "E_TRAP_SPEC",
        "E_TRAP_SPEC_KEY",
        "E_PATH_SYNTAX",
        "E_PATH_UNKNOWN_SLOT",
        "E_PATH_THROUGH_SCALAR",
        "E_PATH_LIST_MARKER",
        "E_PATH_FORM",
        "E_SWEEP_FORMAT",
        "E_SWEEP_PROJECT",
        "E_SWEEP_PIN",
        "E_SWEEP_CHUNK_MISSING",
        "E_SWEEP_CHUNK_DUPLICATE",
        "E_SWEEP_CHUNK_UNKNOWN",
        "E_SWEEP_PREAMBLE",
        "E_SWEEP_ENTRY",
        "E_SWEEP_REASON",
        "E_OMISSION_FORMAT",
        "E_SWEEP_ITEM_UNKNOWN",
        "E_LINK_NOT_LISTED",
        "E_LINK_NOT_CITED",
        "E_MANIFEST_FORMAT",
        "E_MANIFEST_VERSION",
        "E_MANIFEST_PREDECESSOR",
        "E_MANIFEST_SPLIT",
        "E_MANIFEST_PROJECTS",
        "E_MANIFEST_FILES",
        "E_MANIFEST_AUTHORITY",
        "E_MANIFEST_PATH",
        "E_MANIFEST_HASH",
        "E_MANIFEST_COUNT",
    }
)
ALL_CODES = FATAL_CODES | FINDING_CODES

VALID_ORIGINS = {"source_first", "negative_trap"}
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
TRAP_DISPOSITIONS = {"must_omit_inference", "must_omit_wrong_scope_or_absence"}
VALID_OP_STATUS = {"current", "planned", "in_progress", "historical", "unstated"}
CONDITIONAL_ALLOWED_OP_STATUS = {"planned", "in_progress", "historical"}
VALID_TRAP_KEYS = {
    "forbid_slot_populated",
    "forbid_nested_key_populated",
    "forbid_slot_values",
    "forbid_terms_in_slot",
    "forbid_terms_in_nested_key",
    "forbid_route_only_distribution_format",
}
SLOT_LIST_FIELDS = ("allowed_structured_slots", "acceptable_prose_slots", "forbidden_slots", "disallowed_slots")

TOP_REQUIRED = {"benchmark_version", "project", "schema_version", "pinned_authority_commit", "bundle", "chunk_manifest", "items"}
TOP_OPTIONAL = {"referent", "notes"}
ITEM_REQUIRED = {
    "id",
    "origin",
    "split",
    "disposition",
    "operational_status",
    "fact_summary",
    "rationale",
    "referent_scope",
    "required_qualifiers",
    "allowed_structured_slots",
    "acceptable_prose_slots",
    "evidence",
    "historical_transition",
    "historical_slot",
}
ITEM_OPTIONAL = {"forbidden_slots", "disallowed_slots", "match_spec", "trap_spec", "schema_evidence", "resource_match_doi", "notes"}
EVIDENCE_KEYS = {"source_id", "chunk_id", "lines", "quote"}
BUNDLE_FIELD_KEYS = {"path", "sha256", "md5", "bytes", "lines"}
CHUNK_FIELD_KEYS = {"path", "sha256", "chunk_count"}
SWEEP_REQUIRED = {"sweep_version", "project", "chunk_manifest", "chunks"}
SWEEP_OPTIONAL = {"notes"}

ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
SEGMENT_RE = re.compile(r"^([a-z][a-z0-9_]*)(\[\])?$")
DOI_PREFIX_RE = re.compile(r"^(?:(?:https?://)?(?:dx\.)?doi\.org/|doi:\s*)", re.IGNORECASE)
DOI_CANONICAL_RE = re.compile(r"^10\.\d{4,9}/\S+$", re.IGNORECASE)
HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
PREAMBLE_SOURCE = "<preamble>"
PREDECESSOR_KEYS = {"source_file", "source_sha256", "source_item_count", "tool"}
SYMLINK_DIR = "a directory component is a symlink"


class Abort(Exception):
    """The run cannot continue (a fatal code was recorded)."""


class Findings:
    def __init__(self) -> None:
        self.rows: list[tuple[str, str, str]] = []

    def add(self, code: str, loc: str, msg: str) -> None:
        if code not in ALL_CODES:
            raise ValueError(f"unknown finding code {code}")
        self.rows.append((code, loc, msg))

    def fatal(self, code: str, loc: str, msg: str) -> NoReturn:
        self.add(code, loc, msg)
        raise Abort(code)

    def by_code(self) -> Counter[str]:
        return Counter(code for code, _, _ in self.rows)


# ---------------------------------------------------------------------------------------------- files


def norm_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def same(got: Any, want: Any) -> bool:
    """Equality that also requires the JSON/YAML type: 2.0 is not 2 and true is not 1 (issue 6786)."""
    if isinstance(want, bool) or isinstance(got, bool):
        return isinstance(got, bool) and isinstance(want, bool) and got == want
    if isinstance(want, int):
        return isinstance(got, int) and got == want
    if isinstance(want, dict):
        return isinstance(got, dict) and set(got) == set(want) and all(same(got[k], want[k]) for k in want)
    if isinstance(want, list):
        return isinstance(got, list) and len(got) == len(want) and all(same(a, b) for a, b in zip(got, want))
    return type(got) is type(want) and got == want


def key_text(v: Any) -> str:
    """str() of a loaded key or value, for a locator, a message or a sort. Python refuses to write an integer of
    more than 4,300 digits as text; such a value is shortened, and its finding is still reported (issue 6832)."""
    try:
        return str(v)
    except ValueError:
        return f"<{type(v).__name__} too long to show>"


def shown(v: Any) -> str:
    """repr() of a loaded key or value, shortened like key_text (issue 6832)."""
    try:
        return repr(v)
    except ValueError:
        return f"<{type(v).__name__} too long to show>"


def tsv_field(s: str) -> str:
    """One diagnostics field: a backslash and every non-printable character escaped, so a row stays one line (issue 6792)."""
    return "".join(c if c.isprintable() and c != "\\" else repr(c)[1:-1] for c in s)


def split_lines(text: str) -> list[str]:
    """The chunker's rule (src/data_sheets_schema/chunking.py _split_lines): split on newline, drop one trailing empty."""
    lines = text.split("\n")
    if lines[-1] == "":
        lines.pop()
    return lines


def lexical_inside(workspace: Path, rel: Any) -> Path | None:
    """The workspace path for a relative spelling, or None if the spelling could leave the workspace."""
    if not isinstance(rel, str) or not rel or rel.startswith("/") or "\\" in rel or "\x00" in rel:
        return None
    try:
        os.fsencode(rel)
    except UnicodeError:
        return None  # the filesystem cannot name it (issue 6813)
    parts = rel.split("/")
    if any(p in ("", ".", "..") for p in parts):
        return None
    return workspace.joinpath(*parts)


def no_symlink_components(workspace: Path, path: Path) -> bool:
    """True when no component between the (real) workspace and path is a symlink."""
    cur = workspace
    for part in path.relative_to(workspace).parts:
        cur = cur / part
        try:
            if stat.S_ISLNK(os.lstat(cur).st_mode):
                return False
        except (OSError, ValueError):
            # A missing or non-directory component: the file cannot be there, and the caller's lstat says so.
            return True
    return True


def read_regular(workspace: Path, rel: Any) -> tuple[bytes, os.stat_result] | str:
    """Bytes of a regular, non-symlink file inside the workspace, or a reason string."""
    path = lexical_inside(workspace, rel)
    if path is None:
        return "path is not a plain relative path inside the workspace"
    if not no_symlink_components(workspace, path.parent):
        return SYMLINK_DIR
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        return "file not found"
    except OSError as exc:
        return f"cannot stat: {exc.strerror}"
    if not stat.S_ISREG(st.st_mode):
        return "not a regular file (a symlink, a directory or a special file)"
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    except OSError as exc:
        return f"cannot open: {exc.strerror}"
    result: tuple[bytes, os.stat_result] | str | None = None
    try:
        fst = os.fstat(fd)
        if (fst.st_dev, fst.st_ino) != (st.st_dev, st.st_ino) or not stat.S_ISREG(fst.st_mode):
            result = "file changed while opening"
        else:
            chunks = []
            while True:
                block = os.read(fd, 1 << 20)
                if not block:
                    break
                chunks.append(block)
            result = (b"".join(chunks), fst)
    except OSError as exc:
        result = f"cannot read: {exc.strerror}"
    finally:
        # Closed whatever happened, an unexpected exception included (issue 6835).
        try:
            os.close(fd)
        except OSError as exc:
            # A failed close is a failed read of that file: its bytes are not used (issue 6798).
            if isinstance(result, tuple):
                result = f"cannot close: {exc.strerror}"
    assert result is not None
    return result


MERGE_TAG = "tag:yaml.org,2002:merge"
VALUE_TAG = "tag:yaml.org,2002:value"
STR_TAG = "tag:yaml.org,2002:str"


class _DupKeyLoader(yaml.SafeLoader):
    """safe_load, recording every mapping key that a mapping states twice (issue 6797).

    Each mapping node's own pairs are checked once, before YAML merges are inlined: a key given explicitly
    beside a merge overrides it and is not a duplicate, while a repeated merge key is. Keys are compared as
    the Python values safe_load builds, so two spellings that become one dict key (true and 1, 1 and 1.0)
    count as a duplicate: loading would keep only one of the values. Sets (!!set) go through the same check.
    """

    def __init__(self, stream: Any) -> None:
        super().__init__(stream)
        self.duplicates: list[tuple[str, int]] = []
        self._checked: set[int] = set()

    def flatten_mapping(self, node: yaml.MappingNode) -> None:
        if id(node) not in self._checked:
            self._checked.add(id(node))
            seen: set[Any] = set()
            merges = 0
            for key_node, _ in node.value:
                if key_node.tag == MERGE_TAG:
                    merges += 1
                    if merges >= 2:
                        self.duplicates.append(("<<", key_node.start_mark.line + 1))
                    continue
                if key_node.tag == VALUE_TAG:
                    key_node.tag = STR_TAG  # what SafeLoader.flatten_mapping does with a bare "=" key (issue 6811)
                key = self.construct_object(key_node, deep=True)
                try:
                    hash(key)
                except TypeError:
                    continue
                if key in seen:
                    self.duplicates.append((key_text(key), key_node.start_mark.line + 1))
                seen.add(key)
        super().flatten_mapping(node)


def load_yaml(raw: bytes) -> tuple[Any, list[tuple[str, int]]]:
    loader = _DupKeyLoader(raw.decode("utf-8"))
    try:
        data = loader.get_single_data()
    finally:
        loader.dispose()
    return data, loader.duplicates


def _not_json(token: str) -> Any:
    """Python's json reads NaN, Infinity and -Infinity, which are not JSON: refuse them (issue 6828)."""
    raise ValueError(f"not a JSON value: {token}")


def load_json(raw: bytes) -> tuple[Any, list[tuple[str, int]]]:
    dups: list[tuple[str, int]] = []

    def hook(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for k, v in pairs:
            if k in out:
                dups.append((k, 0))
            out[k] = v
        return out

    return json.loads(raw.decode("utf-8"), object_pairs_hook=hook, parse_constant=_not_json), dups


def parse_input(f: Findings, workspace: Path, src: str | bytes, label: str, kind: str = "yaml") -> tuple[dict[str, Any], bytes]:
    """Parse a file named on the command line, or the exact bytes a split-manifest row pinned (issue 6785)."""
    if isinstance(src, bytes):
        raw = src
    else:
        got = read_regular(workspace, src)
        if isinstance(got, str):
            f.fatal("E_INPUT", label, got)
        raw, _ = got
    try:
        data, dups = (load_json if kind == "json" else load_yaml)(raw)
    except Exception as exc:
        # Any failure while loading is a parse failure, including a constructor's KeyError on a malformed
        # tagged scalar and RecursionError on deep nesting (issue 6822).
        f.fatal("E_PARSE", label, f"cannot parse: {type(exc).__name__}")
    if not isinstance(data, dict):
        f.fatal("E_PARSE", label, "top level is not a mapping")
    for key, line in dups:
        f.add("E_DUPLICATE_KEY", f"{label}:{line}" if line else label, f"duplicate mapping key {key!r}")
    return data, raw


def read_authority(f: Findings, workspace: Path, pin: Pin, label: str) -> bytes:
    got = read_regular(workspace, pin.path)
    if isinstance(got, str):
        f.fatal("E_AUTH_MISSING", label, f"{pin.path}: {got}")
    raw, _ = got
    if len(raw) != pin.bytes or hashlib.sha256(raw).hexdigest() != pin.sha256:
        f.fatal("E_AUTH_PIN", label, f"{pin.path}: size or sha256 differs from the pin")
    return raw


# --------------------------------------------------------------------------------------------- schema


class SchemaModel:
    """Induced slots of the merged LinkML schema, enough to resolve a slot path class by class."""

    def __init__(self, doc: dict[str, Any]) -> None:
        self.classes: dict[str, dict[str, Any]] = {k: (v or {}) for k, v in (doc.get("classes") or {}).items()}
        self.slots: dict[str, dict[str, Any]] = {k: (v or {}) for k, v in (doc.get("slots") or {}).items()}
        self.enums = set((doc.get("enums") or {}).keys())
        self.types = set((doc.get("types") or {}).keys())
        self.default_range = doc.get("default_range") or "string"
        self._cache: dict[str, dict[str, tuple[str, bool]]] = {}

    def mro(self, cname: str) -> list[str]:
        """The class, then its mixins and its is_a ancestor, depth first in that order, each once. An explicit stack
        rather than recursion, so a chain of any depth resolves (issue 6890)."""
        order: list[str] = []
        seen: set[str] = set()
        stack = [cname]
        while stack:
            c = stack.pop()
            if c in seen or c not in self.classes:
                continue
            seen.add(c)
            order.append(c)
            cd = self.classes[c]
            nxt = list(cd.get("mixins") or []) + ([cd["is_a"]] if cd.get("is_a") else [])
            stack.extend(reversed(nxt))
        return order

    def _slot_prop(self, name: str, prop: str) -> Any:
        """The first value of prop on the slot, then its is_a ancestor and its mixins, depth first in that order,
        each once; an explicit stack, as in mro (issue 6890)."""
        seen: set[str] = set()
        stack = [name]
        while stack:
            n = stack.pop()
            if n in seen:
                continue
            seen.add(n)
            sd = self.slots.get(n) or {}
            if sd.get(prop) is not None:
                return sd[prop]
            parents = ([sd["is_a"]] if sd.get("is_a") else []) + list(sd.get("mixins") or [])
            stack.extend(reversed(parents))
        return None

    def induced(self, cname: str) -> dict[str, tuple[str, bool]]:
        if cname in self._cache:
            return self._cache[cname]
        chain = self.mro(cname)
        names: list[str] = []
        for c in chain:
            cd = self.classes[c]
            for n in list(cd.get("slots") or []) + list((cd.get("attributes") or {}).keys()):
                if n not in names:
                    names.append(n)
        out: dict[str, tuple[str, bool]] = {}
        for n in names:
            rng = self._prop(chain, n, "range")
            if rng is None:
                rng = self.default_range
            mv = self._prop(chain, n, "multivalued")
            out[n] = (rng, bool(mv))  # every range is a name: load_schema checks it (issues 6882, 6891)
        self._cache[cname] = out
        return out

    def _prop(self, chain: list[str], name: str, prop: str) -> Any:
        for c in chain:
            cd = self.classes[c]
            for block in ("slot_usage", "attributes"):
                d = (cd.get(block) or {}).get(name)
                if isinstance(d, dict) and d.get(prop) is not None:
                    return d[prop]
        return self._slot_prop(name, prop)

    def kind(self, rng: str) -> str:
        if rng in self.classes:
            return "class"
        if rng in self.enums:
            return "enum"
        if rng in self.types:
            return "type"
        return "unknown"


def check_path(f: Findings, schema: SchemaModel, loc: str, path: Any, form: str) -> None:
    """form: any | single | dotted | nested2 (interface section 3)."""
    if not isinstance(path, str):
        f.add("E_FIELD_TYPE", loc, "a path must be a string")
        return
    segs = path.split(".")
    parsed = []
    for s in segs:
        m = SEGMENT_RE.fullmatch(s)
        if not m:
            f.add("E_PATH_SYNTAX", loc, f"path {shown(path)} does not match the grammar")
            return
        parsed.append((m.group(1), bool(m.group(2))))
    markers = [mk for _, mk in parsed]
    form_ok = {
        "any": True,
        "single": len(parsed) == 1 and not markers[0],
        "dotted": not any(markers),
        "nested2": len(parsed) == 2 and markers == [True, False],
    }[form]
    if not form_ok:
        f.add("E_PATH_FORM", loc, f"path {shown(path)} is not of the form this field takes ({form})")
        return
    cls = "Dataset"
    for i, (name, marker) in enumerate(parsed):
        slots = schema.induced(cls)
        if name not in slots:
            f.add("E_PATH_UNKNOWN_SLOT", loc, f"{name!r} is not a slot of {cls} (path {shown(path)})")
            return
        rng, mv = slots[name]
        last = i == len(parsed) - 1
        if last:
            if marker:
                f.add("E_PATH_LIST_MARKER", loc, f"the last segment of {shown(path)} carries []")
            return
        k = schema.kind(rng)
        if k == "unknown":
            f.fatal("E_AUTH_INCONSISTENT", "schema", f"range {rng!r} of {cls}.{name} is not defined")
        if k != "class":
            f.add("E_PATH_THROUGH_SCALAR", loc, f"{cls}.{name} has range {rng!r} ({k}); path {shown(path)} descends through it")
            return
        if marker != mv:
            f.add("E_PATH_LIST_MARKER", loc, f"{cls}.{name} is {'multivalued' if mv else 'single-valued'}; path {shown(path)} {'lacks' if mv else 'carries'} []")
            return
        cls = rng


# ---------------------------------------------------------------------------------------------- items


def normalize_doi(raw: Any) -> str | None:
    """v1's normalize_doi (verify_and_score_benchmark_v1_20261209.py), step for step (issue 6789)."""
    if not isinstance(raw, str):
        return None
    s = norm_ws(raw).strip()
    if not s:
        return None
    s = DOI_PREFIX_RE.sub("", s).strip().rstrip("/")
    return s.lower() if DOI_CANONICAL_RE.fullmatch(s) else None


def is_nonempty_str(v: Any) -> TypeGuard[str]:
    return isinstance(v, str) and bool(v.strip())


def is_int(v: Any) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


class Authorities:
    def __init__(self, f: Findings, workspace: Path, registry: Registry, project: str) -> None:
        pins = registry.projects[project]
        self.project = project
        self.bundle_raw = read_authority(f, workspace, pins.bundle, f"{project}:bundle")
        self.cm_raw = read_authority(f, workspace, pins.chunk_manifest, f"{project}:chunk_manifest")
        try:
            text = self.bundle_raw.decode("utf-8")
        except UnicodeDecodeError:
            f.fatal("E_AUTH_INCONSISTENT", f"{project}:bundle", "bundle is not UTF-8")
        self.lines = split_lines(text)
        try:
            cm, _ = load_yaml(self.cm_raw)
        except Exception:  # any failure to load, not only a YAML error (issue 6882)
            f.fatal("E_AUTH_INCONSISTENT", f"{project}:chunk_manifest", "chunk manifest does not parse")
        loc = f"{project}:chunk_manifest"
        if not isinstance(cm, dict) or not isinstance(cm.get("chunks"), list):
            f.fatal("E_AUTH_INCONSISTENT", loc, "chunk manifest has no chunk list")
        expect = {
            "bundle": pins.bundle.path.rsplit("/", 1)[-1],
            "bundle_sha256": hashlib.sha256(self.bundle_raw).hexdigest(),
            "bundle_md5": hashlib.md5(self.bundle_raw).hexdigest(),
            "bundle_bytes": len(self.bundle_raw),
            "bundle_lines": len(self.lines),
            "chunk_count": len(cm["chunks"]),
        }
        for k, v in expect.items():
            if not same(cm.get(k), v):
                f.fatal("E_AUTH_INCONSISTENT", loc, f"{k} disagrees with the bundle or the chunk list")
        self.chunks: dict[str, tuple[int, int]] = {}
        self.preamble: set[str] = set()
        self.order: list[str] = []
        for c in cm["chunks"]:
            cid = c.get("id") if isinstance(c, dict) else None
            ln = c.get("lines") if isinstance(c, dict) else None
            if not isinstance(cid, str) or cid in self.chunks or not (isinstance(ln, list) and len(ln) == 2 and all(is_int(x) for x in ln)):
                f.fatal("E_AUTH_INCONSISTENT", loc, "a chunk has no usable id or lines, or a duplicate id")
            a, b = ln
            if not (1 <= a <= b <= len(self.lines)):
                f.fatal("E_AUTH_INCONSISTENT", loc, f"chunk {cid} lines lie outside the bundle")
            self.chunks[cid] = (a, b)
            self.order.append(cid)
            if c.get("source") == PREAMBLE_SOURCE:
                self.preamble.add(cid)
        if len(self.preamble) > 1:
            f.fatal("E_AUTH_INCONSISTENT", loc, "more than one preamble chunk")
        self.md5 = expect["bundle_md5"]
        self.sha256 = expect["bundle_sha256"]


def check_pin_fields(f: Findings, data: dict[str, Any], registry: Registry, auth: Authorities, label: str) -> None:
    pins = registry.projects[auth.project]
    b = data.get("bundle")
    want_b = {"path": pins.bundle.path, "sha256": auth.sha256, "md5": auth.md5, "bytes": len(auth.bundle_raw), "lines": len(auth.lines)}
    if not isinstance(b, dict) or set(b.keys()) != BUNDLE_FIELD_KEYS or any(not same(b.get(k), v) for k, v in want_b.items()):
        f.add("E_PIN_FIELD", f"{label}.bundle", "bundle fields differ from the pinned bundle")
    c = data.get("chunk_manifest")
    want_c = {"path": pins.chunk_manifest.path, "sha256": pins.chunk_manifest.sha256, "chunk_count": len(auth.chunks)}
    if not isinstance(c, dict) or set(c.keys()) != CHUNK_FIELD_KEYS or any(not same(c.get(k), v) for k, v in want_c.items()):
        f.add("E_PIN_FIELD", f"{label}.chunk_manifest", "chunk_manifest fields differ from the pinned chunk manifest")
    if not same(data.get("schema_version"), registry.schema_version):
        f.add("E_PIN_FIELD", f"{label}.schema_version", "schema_version differs from the registry")
    if not same(data.get("pinned_authority_commit"), registry.pinned_authority_commit):
        f.add("E_PIN_FIELD", f"{label}.pinned_authority_commit", "pinned_authority_commit differs from the registry")


def check_trap_spec(f: Findings, schema: SchemaModel, loc: str, ts: Any) -> None:
    if not isinstance(ts, dict) or not ts:
        f.add("E_TRAP_SPEC", loc, "trap_spec must be a non-empty mapping")
        return
    for key in sorted(set(ts) - VALID_TRAP_KEYS, key=key_text):
        f.add("E_TRAP_SPEC_KEY", f"{loc}.{key_text(key)}", f"unknown trap_spec key {shown(key)}")
    # A trap needs at least one effective rule: a non-empty list or mapping, whatever its contents, or the
    # route-only boolean set to true. An empty list or mapping beside an effective rule is allowed (issue 6805).
    effective = False
    for key, form in (("forbid_slot_populated", "single"), ("forbid_nested_key_populated", "nested2")):
        if key in ts:
            val = ts[key]
            if not isinstance(val, list):
                f.add("E_TRAP_SPEC", f"{loc}.{key}", f"{key} must be a list of paths")
                continue
            effective = effective or bool(val)
            for i, p in enumerate(val):
                check_path(f, schema, f"{loc}.{key}[{i}]", p, form)
    for key, form, scalar in (
        ("forbid_slot_values", "dotted", True),
        ("forbid_terms_in_slot", "single", False),
        ("forbid_terms_in_nested_key", "nested2", False),
    ):
        if key not in ts:
            continue
        val = ts[key]
        if not isinstance(val, dict):
            f.add("E_TRAP_SPEC", f"{loc}.{key}", f"{key} must be a mapping")
            continue
        effective = effective or bool(val)
        for p, vals in val.items():
            check_path(f, schema, f"{loc}.{key}.{key_text(p)}", p, form)
            ok = isinstance(vals, list) and bool(vals)
            if ok and scalar:
                # A scalar is a string, a number or a boolean; null, a date, a timestamp and binary data are not (issue 6830).
                ok = all(isinstance(v, (str, int, float, bool)) for v in vals)
            elif ok:
                ok = all(is_nonempty_str(v) for v in vals)
            if not ok:
                f.add("E_TRAP_SPEC", f"{loc}.{key}.{key_text(p)}", f"{key} values must be a non-empty list of {'scalars' if scalar else 'non-empty strings'}")
    if "forbid_route_only_distribution_format" in ts:
        if not isinstance(ts["forbid_route_only_distribution_format"], bool):
            f.add("E_TRAP_SPEC", f"{loc}.forbid_route_only_distribution_format", "must be a boolean")
        elif ts["forbid_route_only_distribution_format"]:
            effective = True
    if not effective:
        f.add("E_TRAP_SPEC", loc, "trap_spec needs at least one effective rule")


def check_match_spec(f: Findings, loc: str, ms: Any) -> None:
    groups = ms.get("any_terms_all_groups") if isinstance(ms, dict) else None
    if not (
        isinstance(groups, list)
        and groups
        and all(isinstance(g, list) and g and all(is_nonempty_str(t) for t in g) for g in groups)
    ):
        f.add("E_MATCH_SPEC", loc, "needs any_terms_all_groups: non-empty lists of non-empty strings")


def check_items(
    f: Findings, schema: SchemaModel, auth: Authorities, registry: Registry, data: dict[str, Any], project: str, label: str
) -> tuple[list[dict[str, Any]], dict[str, set[str]], dict[str, Any]]:
    """Returns (items, cited chunks per item id, counts)."""
    for key in sorted(set(data) - TOP_REQUIRED - TOP_OPTIONAL, key=key_text):
        f.add("E_TOP_KEY", f"{label}.{key_text(key)}", f"unknown top-level key {shown(key)}")
    for key in sorted(TOP_REQUIRED - set(data)):
        f.add("E_TOP_KEY", f"{label}.{key}", f"missing top-level key {key!r}")
    if not same(data.get("benchmark_version"), 2):
        f.add("E_BENCHMARK_VERSION", f"{label}.benchmark_version", "benchmark_version must be the integer 2")
    if "referent" in data and not isinstance(data["referent"], dict):
        f.add("E_FIELD_TYPE", f"{label}.referent", "referent must be a mapping")
    if "notes" in data and not isinstance(data["notes"], str):
        f.add("E_FIELD_TYPE", f"{label}.notes", "notes must be a string")
    if data.get("project") != project:
        f.add("E_PROJECT", f"{label}.project", "project differs from the --project argument")
    check_pin_fields(f, data, registry, auth, label)
    items_raw = data.get("items")
    if not isinstance(items_raw, list):
        f.add("E_FIELD_TYPE", f"{label}.items", "items must be a list")
        items_raw = []
    items: list[dict[str, Any]] = []
    cited: dict[str, set[str]] = {}
    seen: set[str] = set()
    quotes = 0
    by_disp: Counter[str] = Counter()
    for idx, item in enumerate(items_raw):
        if not isinstance(item, dict):
            f.add("E_FIELD_TYPE", f"{label}.items[{idx}]", "an item must be a mapping")
            continue
        iid = item.get("id")
        loc = f"{label}.items[{idx}]"
        if not (isinstance(iid, str) and ID_RE.fullmatch(iid)):
            f.add("E_ID_MISSING", loc, "id must be a non-empty string of letters, digits, '_', '.', '-'")
        else:
            loc = f"{label}.items[{idx}]({iid})"
            if iid in seen:
                f.add("E_ID_DUPLICATE", loc, f"duplicate id {iid!r}")
            seen.add(iid)
        items.append(item)
        for key in sorted(set(item) - ITEM_REQUIRED - ITEM_OPTIONAL, key=key_text):
            f.add("E_ITEM_KEY", f"{loc}.{key_text(key)}", f"unknown item key {shown(key)}")
        for key in sorted(ITEM_REQUIRED - set(item)):
            f.add("E_ITEM_KEY", f"{loc}.{key}", f"missing item key {key!r}")
        if item.get("split") != "held_out":
            f.add("E_SPLIT", f"{loc}.split", "split must be held_out")
        if "historical_transition" in item and item["historical_transition"] is not None:
            f.add("E_HISTORICAL_TRANSITION", f"{loc}.historical_transition", "must be null")
        if "historical_slot" in item and item["historical_slot"] is not None:
            f.add("E_HISTORICAL_SLOT", f"{loc}.historical_slot", "must be null")
        origin, disp, op = item.get("origin"), item.get("disposition"), item.get("operational_status")
        origin_ok = isinstance(origin, str) and origin in VALID_ORIGINS
        disp_ok = isinstance(disp, str) and disp in VALID_DISPOSITIONS
        if not origin_ok:
            f.add("E_ORIGIN", f"{loc}.origin", f"origin must be one of {sorted(VALID_ORIGINS)}")
        if not disp_ok:
            f.add("E_DISPOSITION", f"{loc}.disposition", "disposition is not one of the eight dispositions")
        else:
            by_disp[str(disp)] += 1
        if origin_ok and disp_ok and ((origin == "negative_trap") != (disp in TRAP_DISPOSITIONS)):
            f.add("E_ORIGIN_DISPOSITION", loc, "negative_trap pairs exactly with the two must_omit dispositions")
        if not (isinstance(op, str) and op in VALID_OP_STATUS):
            f.add("E_OP_STATUS", f"{loc}.operational_status", "operational_status is not one of the five values")
        elif disp == "supported_conditional_on_status" and op not in CONDITIONAL_ALLOWED_OP_STATUS:
            f.add("E_CONDITIONAL_STATUS", f"{loc}.operational_status", "supported_conditional_on_status needs planned, in_progress or historical")
        if disp == "supported_nested_resource" and not normalize_doi(item.get("resource_match_doi")):
            f.add("E_RESOURCE_DOI", f"{loc}.resource_match_doi", "supported_nested_resource needs a valid resource_match_doi")
        for key in ("fact_summary", "rationale", "referent_scope"):
            if key in item and not is_nonempty_str(item[key]):
                f.add("E_REQUIRED_TEXT", f"{loc}.{key}", f"{key} must be a non-empty string")
        rq = item.get("required_qualifiers")
        if "required_qualifiers" in item and not (isinstance(rq, list) and all(isinstance(x, str) for x in rq)):
            f.add("E_FIELD_TYPE", f"{loc}.required_qualifiers", "must be a list of strings")
        if "schema_evidence" in item and not isinstance(item["schema_evidence"], (list, dict)):
            f.add("E_FIELD_TYPE", f"{loc}.schema_evidence", "must be a list or a mapping")
        if "notes" in item and not isinstance(item["notes"], str):
            f.add("E_FIELD_TYPE", f"{loc}.notes", "notes must be a string")
        slot_sets: dict[str, set[str]] = {}
        for fld in SLOT_LIST_FIELDS:
            if fld not in item:
                continue
            val = item[fld]
            if not (isinstance(val, list) and all(isinstance(x, str) for x in val)):
                f.add("E_FIELD_TYPE", f"{loc}.{fld}", "must be a list of strings")
                continue
            slot_sets[fld] = set(val)
            for i, p in enumerate(val):
                check_path(f, schema, f"{loc}.{fld}[{i}]", p, "any")
        overlap = slot_sets.get("disallowed_slots", set()) & (
            slot_sets.get("allowed_structured_slots", set()) | slot_sets.get("acceptable_prose_slots", set())
        )
        if overlap:
            f.add("E_SLOT_OVERLAP", f"{loc}.disallowed_slots", f"shares {len(overlap)} path(s) with the permitted slots")
        ev = item.get("evidence")
        my_cited: set[str] = set()
        if "evidence" in item and not isinstance(ev, list):
            f.add("E_FIELD_TYPE", f"{loc}.evidence", "evidence must be a list")
        elif isinstance(ev, list):
            if not ev:
                se = item.get("schema_evidence")
                if item.get("referent_scope") != "datasheet_metadata" or not (isinstance(se, (list, dict)) and se):
                    f.add("E_EVIDENCE_EMPTY", f"{loc}.evidence", "empty evidence needs referent_scope datasheet_metadata and schema_evidence")
            for j, e in enumerate(ev):
                quotes += check_evidence(f, auth, f"{loc}.evidence[{j}]", e, my_cited)
        if isinstance(iid, str):
            # Every string id, valid or not, so citations and listings use the same ids (issue 6794).
            cited.setdefault(iid, set()).update(my_cited)
        # A trap needs trap_spec and any other item match_spec; either one given where it is not needed is checked
        # the same way, and a null value counts as not given (issue 6806).
        is_trap = disp_ok and disp in TRAP_DISPOSITIONS
        if is_trap or item.get("trap_spec") is not None:
            check_trap_spec(f, schema, f"{loc}.trap_spec", item.get("trap_spec"))
        if (disp_ok and not is_trap) or item.get("match_spec") is not None:
            check_match_spec(f, f"{loc}.match_spec", item.get("match_spec"))
    counts = {"items": len(items_raw), "by_disposition": dict(sorted(by_disp.items())), "quotes_checked": quotes}
    return items, cited, counts


def check_evidence(f: Findings, auth: Authorities, loc: str, e: Any, my_cited: set[str]) -> int:
    if not isinstance(e, dict) or set(e.keys()) != EVIDENCE_KEYS or not is_nonempty_str(e.get("source_id")):
        f.add("E_EVIDENCE_KEY", loc, "an evidence entry has exactly source_id (non-empty), chunk_id, lines and quote")
        if not isinstance(e, dict):
            return 0
    cid = e.get("chunk_id")
    if not isinstance(cid, str) or cid not in auth.chunks:
        f.add("E_CHUNK_UNKNOWN", f"{loc}.chunk_id", "chunk_id is not a chunk of the pinned manifest")
        return 0
    if cid in auth.preamble:
        f.add("E_CHUNK_PREAMBLE", f"{loc}.chunk_id", "evidence may not cite the preamble chunk")
        return 0
    my_cited.add(cid)
    ln = e.get("lines")
    if not (isinstance(ln, list) and len(ln) == 2 and all(is_int(x) for x in ln) and 1 <= ln[0] <= ln[1]):
        f.add("E_LINES_INVALID", f"{loc}.lines", "lines must be [a, b] integers with 1 <= a <= b")
        return 0
    a, b = ln
    ca, cb = auth.chunks[cid]
    if not (ca <= a and b <= cb):
        f.add("E_LINES_OUTSIDE_CHUNK", f"{loc}.lines", f"[{key_text(a)}, {key_text(b)}] lies outside chunk {cid} [{ca}, {cb}]")
        return 0
    q = e.get("quote")
    if not is_nonempty_str(q):
        f.add("E_QUOTE_EMPTY", f"{loc}.quote", "quote must be a non-empty string")
        return 0
    span = norm_ws(" ".join(auth.lines[a - 1 : b]))
    # Counted once compared, whatever the result (issue 6878).
    if norm_ws(q) not in span:
        f.add("E_QUOTE_NOT_VERBATIM", f"{loc}.quote", f"not verbatim in {cid} lines [{a}, {b}]: {norm_ws(q)[:160]!r}")
    return 1


# ---------------------------------------------------------------------------------------------- sweep


def is_one_line(v: Any) -> TypeGuard[str]:
    """Non-empty and free of every line break str.splitlines knows, not only LF and CR (issue 6788)."""
    return is_nonempty_str(v) and v.splitlines() == [v]


def check_sweep(
    f: Findings,
    auth: Authorities,
    registry: Registry,
    data: dict[str, Any],
    items: list[dict[str, Any]],
    cited: dict[str, set[str]],
    project: str,
    label: str,
    items_project: Any,
) -> dict[str, int]:
    for key in sorted(set(data) - SWEEP_REQUIRED - SWEEP_OPTIONAL, key=key_text):
        f.add("E_SWEEP_FORMAT", f"{label}.{key_text(key)}", f"unknown sweep key {shown(key)}")
    for key in sorted(SWEEP_REQUIRED - set(data)):
        f.add("E_SWEEP_FORMAT", f"{label}.{key}", f"missing sweep key {key!r}")
    if "sweep_version" in data and not same(data.get("sweep_version"), 1):
        f.add("E_SWEEP_FORMAT", f"{label}.sweep_version", "sweep_version must be the integer 1")
    if "notes" in data and not isinstance(data["notes"], str):
        f.add("E_SWEEP_FORMAT", f"{label}.notes", "notes must be a string")
    # Section 4: the sweep's project equals the items file's project (issue 6793).
    sp = data.get("project")
    if "project" in data and not (isinstance(sp, str) and isinstance(items_project, str) and sp == items_project):  # issue 6812
        f.add("E_SWEEP_PROJECT", f"{label}.project", "project differs from the items file")
    pin = registry.projects[project].chunk_manifest
    cmf = data.get("chunk_manifest")
    if "chunk_manifest" in data and not same(cmf, {"path": pin.path, "sha256": pin.sha256}):
        f.add("E_SWEEP_PIN", f"{label}.chunk_manifest", "chunk_manifest differs from the pinned chunk manifest")
    entries = data.get("chunks")
    counts = {"chunks": len(auth.chunks) - len(auth.preamble), "chunks_with_items": 0, "chunks_no_items": 0, "omissions": 0}
    if not isinstance(entries, list):
        if "chunks" in data:
            f.add("E_SWEEP_FORMAT", f"{label}.chunks", "chunks must be a list")
        return counts
    item_ids: set[str] = {iid for it in items if isinstance((iid := it.get("id")), str)}
    listed: dict[str, set[str]] = {}
    seen_chunks: set[str] = set()
    for idx, ent in enumerate(entries):
        loc = f"{label}.chunks[{idx}]"
        if not isinstance(ent, dict):
            f.add("E_SWEEP_ENTRY", loc, "an entry must be a mapping")
            continue
        cid = ent.get("chunk_id")
        if not isinstance(cid, str) or cid not in auth.chunks:
            f.add("E_SWEEP_CHUNK_UNKNOWN", loc, "chunk_id is not a chunk of the pinned manifest")
            continue
        loc = f"{label}.chunks[{idx}]({cid})"
        if cid in auth.preamble:
            f.add("E_SWEEP_PREAMBLE", loc, "the preamble chunk takes no sweep entry")
            continue
        if cid in seen_chunks:
            f.add("E_SWEEP_CHUNK_DUPLICATE", loc, "a second entry for this chunk")
            continue
        seen_chunks.add(cid)
        extra = set(ent) - {"chunk_id", "items", "no_items", "omissions"}
        has_items, has_none = "items" in ent, "no_items" in ent
        if extra or has_items == has_none:
            f.add("E_SWEEP_ENTRY", loc, "an entry has chunk_id, exactly one of items and no_items, and optional omissions")
        if has_items and not has_none:
            its = ent["items"]
            if not (isinstance(its, list) and its and all(isinstance(x, str) for x in its) and len(set(its)) == len(its)):
                f.add("E_SWEEP_ENTRY", f"{loc}.items", "items must be a non-empty list of distinct ids")
            else:
                counts["chunks_with_items"] += 1
                for x in its:
                    if x not in item_ids:
                        f.add("E_SWEEP_ITEM_UNKNOWN", f"{loc}.items", f"item {x!r} is not in the items file")
                    else:
                        listed.setdefault(cid, set()).add(x)
        if has_none and not has_items:
            if not is_one_line(ent["no_items"]):
                f.add("E_SWEEP_REASON", f"{loc}.no_items", "no_items must be a one-line, non-empty reason")
            else:
                counts["chunks_no_items"] += 1
        if "omissions" in ent:
            om = ent["omissions"]
            if not isinstance(om, list):
                f.add("E_OMISSION_FORMAT", f"{loc}.omissions", "omissions must be a list")
            else:
                for j, o in enumerate(om):
                    if not (isinstance(o, dict) and set(o) == {"fact", "reason"} and is_one_line(o.get("fact")) and is_one_line(o.get("reason"))):
                        f.add("E_OMISSION_FORMAT", f"{loc}.omissions[{j}]", "an omission has exactly fact and reason, each one non-empty line")
                    else:
                        counts["omissions"] += 1
    for cid in auth.order:
        if cid not in auth.preamble and cid not in seen_chunks:
            f.add("E_SWEEP_CHUNK_MISSING", f"{label}.chunks", f"chunk {cid} has no entry")
    for iid in sorted(cited):
        for cid in sorted(cited[iid]):
            if cid in seen_chunks and iid not in listed.get(cid, set()):
                f.add("E_LINK_NOT_LISTED", f"{label}({cid})", f"item {iid} cites {cid} but {cid} does not list it")
    for cid in sorted(listed):
        for iid in sorted(listed[cid]):
            if cid not in cited.get(iid, set()):
                f.add("E_LINK_NOT_CITED", f"{label}({cid})", f"{cid} lists {iid} but {iid} does not cite {cid}")
    return counts


# --------------------------------------------------------------------------------------- split manifest


MANIFEST_TOP = {"split_manifest_version", "benchmark_version", "pinned_authority_commit", "projects", "authorities", "files"}
PIN3 = {"path", "sha256", "bytes"}


def _pin_ok(d: Any) -> bool:
    return (
        isinstance(d, dict)
        and set(d) == PIN3
        and isinstance(d.get("path"), str)
        and isinstance(d.get("sha256"), str)
        and HEX64_RE.fullmatch(d["sha256"]) is not None
        and is_int(d.get("bytes"))
    )


def _key(v: Any) -> Any:
    """A set or counter key for a value of any JSON type (a list or mapping becomes a marker, never a crash: issue 6790)."""
    try:
        hash(v)
    except TypeError:
        return ("<unhashable>", type(v).__name__)
    return v


def manifest_row_files(m: Any) -> list[str]:
    """Every row's file spelling in a parsed manifest, whatever its other checks say (issue 6784)."""
    rows = m.get("files") if isinstance(m, dict) else None
    if not isinstance(rows, list):
        return []
    return [r["file"] for r in rows if isinstance(r, dict) and isinstance(r.get("file"), str)]


def check_manifest(
    f: Findings, workspace: Path, registry: Registry, m: dict[str, Any], label: str
) -> list[tuple[str, bytes, bytes, int]] | None:
    """Returns [(project, items bytes, sweep bytes, item_count)] to verify next, or None when any manifest check failed.

    The bytes are those whose size and sha256 matched the rows, so what is verified is what the manifest pins
    (issue 6785). Projects are verified only after every check here passes (section 5; issue 6796).
    """
    if set(m) != MANIFEST_TOP:
        f.add("E_MANIFEST_FORMAT", label, "top-level keys differ from the v2 format")
    if not same(m.get("split_manifest_version"), 2) or not same(m.get("benchmark_version"), 2):
        f.add("E_MANIFEST_VERSION", label, "split_manifest_version and benchmark_version must be the integer 2")
    files = m.get("files")
    if not isinstance(files, list):
        f.add("E_MANIFEST_FORMAT", f"{label}.files", "files must be a list of mappings")
        return None
    indexed = [(i, r) for i, r in enumerate(files) if isinstance(r, dict)]
    rows = [r for _, r in indexed]
    if len(rows) != len(files):
        # Report it and go on checking the mapping rows, so every declared project's rows are still counted (issue 6790).
        f.add("E_MANIFEST_FORMAT", f"{label}.files", "files must be a list of mappings")
    auth = m.get("authorities")
    if not (isinstance(auth, dict) and set(auth) == {"schema", "projects"} and _pin_ok(auth.get("schema")) and isinstance(auth.get("projects"), dict)
            and all(isinstance(v, dict) and set(v) == {"bundle", "chunk_manifest"} and _pin_ok(v.get("bundle")) and _pin_ok(v.get("chunk_manifest")) for v in auth["projects"].values())):
        f.add("E_MANIFEST_FORMAT", f"{label}.authorities", "authorities differ from the v2 format")
        auth = None
    for i, r in indexed:
        loc = f"{label}.files[{i}]"
        pred = set(r) & PREDECESSOR_KEYS
        if pred:
            f.add("E_MANIFEST_PREDECESSOR", loc, f"carries v1 predecessor metadata {sorted(pred)}")
        role = r.get("role")
        want = {"project", "split", "role", "file", "sha256", "bytes"} | ({"item_count"} if role == "items" else set())
        if set(r) != want or role not in ("items", "sweep") or not isinstance(r.get("project"), str) or not isinstance(r.get("file"), str) \
                or not (isinstance(r.get("sha256"), str) and HEX64_RE.fullmatch(r["sha256"])) or not is_int(r.get("bytes")) \
                or (role == "items" and not is_int(r.get("item_count"))):
            f.add("E_MANIFEST_FORMAT", loc, "row keys or types differ from the v2 format")
        if r.get("split") != "held_out":
            f.add("E_MANIFEST_SPLIT", f"{loc}.split", "split must be held_out")
    projects = m.get("projects")
    declared = {_key(p) for p in projects} if isinstance(projects, list) else set()
    row_projects = {_key(r.get("project")) for r in rows}
    auth_projects = set(auth["projects"]) if auth else row_projects
    if not (isinstance(projects, list) and projects and all(isinstance(p, str) for p in projects) and len(set(projects)) == len(projects)
            and set(projects) <= set(registry.projects) and set(projects) == row_projects == auth_projects):
        f.add("E_MANIFEST_PROJECTS", f"{label}.projects", "projects must be distinct registry projects matching the rows and authorities")
    roles: Counter[tuple[Any, Any]] = Counter((_key(r.get("project")), _key(r.get("role"))) for r in rows)
    per_project: Counter[Any] = Counter(_key(r.get("project")) for r in rows)
    for p in sorted(row_projects | declared, key=str):
        if roles[(p, "items")] != 1 or roles[(p, "sweep")] != 1 or per_project[p] != 2:
            f.add("E_MANIFEST_FILES", f"{label}.files", f"project {p!r} needs exactly one items row and one sweep row")
    if not same(m.get("pinned_authority_commit"), registry.pinned_authority_commit):
        f.add("E_MANIFEST_AUTHORITY", f"{label}.pinned_authority_commit", "differs from the registry")
    if auth:
        if not same(auth["schema"], {"path": registry.schema.path, "sha256": registry.schema.sha256, "bytes": registry.schema.bytes}):
            f.add("E_MANIFEST_AUTHORITY", f"{label}.authorities.schema", "differs from the registry")
        for p, v in sorted(auth["projects"].items()):
            pins = registry.projects.get(p)
            if pins is None:
                continue
            for role_name, pin in (("bundle", pins.bundle), ("chunk_manifest", pins.chunk_manifest)):
                if not same(v[role_name], {"path": pin.path, "sha256": pin.sha256, "bytes": pin.bytes}):
                    f.add("E_MANIFEST_AUTHORITY", f"{label}.authorities.projects.{p}.{role_name}", "differs from the registry")
    raws: dict[int, bytes] = {}
    for i, r in indexed:
        loc = f"{label}.files[{i}]"
        rel = r.get("file")
        if lexical_inside(workspace, rel) is None:
            f.add("E_MANIFEST_PATH", f"{loc}.file", "file must be a relative path without '..' or empty parts")
            continue
        got = read_regular(workspace, rel)
        if isinstance(got, str):
            # A symlinked directory can lead outside the workspace: section 5's path rule (issue 6795).
            f.add("E_MANIFEST_PATH" if got == SYMLINK_DIR else "E_MANIFEST_HASH", f"{loc}.file", got)
            continue
        raw, _ = got
        if not same(len(raw), r.get("bytes")) or hashlib.sha256(raw).hexdigest() != r.get("sha256"):
            f.add("E_MANIFEST_HASH", f"{loc}.file", "size or sha256 differs from the row")
            continue
        raws[i] = raw
    # A duplicate key leaves the manifest ambiguous: it stops project verification too (issue 6796).
    if any(code.startswith("E_MANIFEST_") or (code == "E_DUPLICATE_KEY" and (loc == label or loc.startswith(label + ":"))) for code, loc, _ in f.rows):
        return None
    assert isinstance(projects, list)
    out = []
    for p in projects:
        ii = next(i for i, r in indexed if r["project"] == p and r["role"] == "items")
        si = next(i for i, r in indexed if r["project"] == p and r["role"] == "sweep")
        out.append((p, raws[ii], raws[si], files[ii]["item_count"]))
    return out


# ------------------------------------------------------------------------------------------------ run


def verify_project(
    f: Findings, workspace: Path, registry: Registry, schema: SchemaModel, project: str, items: str | bytes, sweep: str | bytes
) -> dict[str, Any]:
    """items and sweep are workspace paths (items mode) or the exact bytes a manifest row pinned (manifest mode)."""
    if project not in registry.projects:
        f.fatal("E_INPUT", "--project", "not a registry project")
    auth = Authorities(f, workspace, registry, project)
    idata, _ = parse_input(f, workspace, items, f"{project}:items")
    sdata, _ = parse_input(f, workspace, sweep, f"{project}:sweep")
    item_list, cited, counts = check_items(f, schema, auth, registry, idata, project, f"{project}:items")
    counts.update(check_sweep(f, auth, registry, sdata, item_list, cited, project, f"{project}:sweep", idata.get("project")))
    return counts


def load_schema(f: Findings, workspace: Path, registry: Registry) -> SchemaModel:
    raw = read_authority(f, workspace, registry.schema, "schema")
    try:
        doc, _ = load_yaml(raw)
    except Exception:  # any failure to load, not only a YAML error (issue 6882)
        f.fatal("E_AUTH_INCONSISTENT", "schema", "schema does not parse")
    if not isinstance(doc, dict) or not isinstance(doc.get("classes"), dict) or "Dataset" not in doc["classes"]:
        f.fatal("E_AUTH_INCONSISTENT", "schema", "schema defines no Dataset class")
    # The registry's schema_version is a property of the registry, checked by a test on the real registry; the
    # interface states no rule tying it to the schema's own version field, so none is applied here.
    # Every value the walker reads is checked for its type here, so a schema of the wrong shape is an inconsistent
    # authority at load rather than an internal error or a silent skip during the item checks (issues 6882, 6887,
    # 6889, 6891, 6897, 6899). A range that is a name but is not defined is still reported where a path walks
    # through it.
    problem = schema_shape_problem(doc)
    if problem is not None:
        f.fatal("E_AUTH_INCONSISTENT", "schema", f"schema shape: {problem}")
    return SchemaModel(doc)


def schema_shape_problem(doc: dict[str, Any]) -> str | None:
    """Why a value the walker reads does not have its type, or None. A name is a non-empty string, a flag is true or
    false, and the keys of a section and of a class's attributes and slot_usage are names. A null section or property
    counts as not given, and a null definition counts as an empty one; any other value must have its type (issues
    6882, 6887, 6889, 6891, 6897, 6899, 6903)."""

    def is_name(x: Any) -> bool:
        return isinstance(x, str) and x != ""

    def name(x: Any) -> bool:
        return x is None or is_name(x)

    def names(x: Any) -> bool:
        return x is None or (isinstance(x, list) and all(is_name(i) for i in x))

    def mapping(x: Any) -> bool:
        return x is None or isinstance(x, dict)

    def named_mapping(x: Any) -> bool:
        """A mapping whose keys are names: a section, or a class's attributes or slot_usage."""
        return x is None or (isinstance(x, dict) and all(is_name(k) for k in x))

    def flag(x: Any) -> bool:
        return x is None or isinstance(x, bool)

    def definition(d: Any, what: str) -> str | None:
        """A slot, attribute or slot_usage definition: its range is a name and its multivalued a boolean."""
        if not mapping(d):
            return f"{what} is not a mapping"
        if not name((d or {}).get("range")):
            return f"a range in {what} is not a name"
        if not flag((d or {}).get("multivalued")):
            return f"multivalued in {what} is not true or false"
        return None

    for section in ("classes", "slots", "enums", "types"):
        if not named_mapping(doc.get(section)):
            return f"{section} is not a mapping of names"
    if not name(doc.get("default_range")):
        return "default_range is not a name"
    for cd in (doc.get("classes") or {}).values():
        if not mapping(cd):
            return "a class is not a mapping"
        cd = cd or {}
        if not (name(cd.get("is_a")) and names(cd.get("mixins")) and names(cd.get("slots"))):
            return "a class's is_a, mixins or slots is not a name or a list of names"
        for block in ("attributes", "slot_usage"):
            if not named_mapping(cd.get(block)):
                return f"a class's {block} is not a mapping of names"
            for entry in (cd.get(block) or {}).values():
                problem = definition(entry, f"an entry of a class's {block}")
                if problem is not None:
                    return problem
    for sd in (doc.get("slots") or {}).values():
        problem = definition(sd, "a slot")
        if problem is not None:
            return problem
        if not (name((sd or {}).get("is_a")) and names((sd or {}).get("mixins"))):
            return "a slot's is_a or mixins is not a name or a list of names"
    return None


def diagnostics_shaped(raw: bytes) -> bool:
    """True when the bytes are empty or every line is a diagnostics row this verifier could have written."""
    if not raw:
        return True
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return False
    if not text.endswith("\n"):
        return False
    for line in text[:-1].split("\n"):
        # Exactly what tsv_field writes: three fields, a known code first, every character printable (issue 6821).
        fields = line.split("\t")
        if len(fields) != 3 or fields[0] not in ALL_CODES or not all(x.isprintable() for x in fields):
            return False
    return True


def _alias(workspace: Path, rel: Any, given: Path | None = None) -> str | None:
    """A lexical normal form of a spelling, used only to refuse a destination, never to read: '.', '..' and
    repeated slashes collapse, and an absolute path is made relative to the workspace (issue 6784), as resolved or
    as the caller spelled it, which differ when that spelling passes through a symlink (issue 6880)."""
    if not isinstance(rel, str) or not rel or "\x00" in rel:
        return None
    try:
        os.fsencode(rel)
    except UnicodeError:
        return None
    if os.path.isabs(rel) and given is not None:
        for base in (workspace, given):
            inside = os.path.relpath(os.path.normpath(rel), str(base))
            if inside != ".." and not inside.startswith("../"):
                return inside
    return os.path.relpath(os.path.normpath(os.path.join(str(workspace), rel)), str(workspace))


def manifest_row_names(workspace: Path, rel: Any) -> list[str]:
    """The row files a split manifest names, read before any other check so that a run that stops early (a
    stale authority, say) still protects them from the diagnostics write (issue 6784). Every string value of a
    `file` member anywhere in the manifest counts, an earlier occurrence of a repeated member included, since
    the parsed mapping keeps only the last (issue 6876). Best effort: a manifest that cannot be read or parsed
    gives no names (issue 6870), and nothing is reported here; the manifest's own checks come later."""
    try:
        got = read_regular(workspace, rel)
        if isinstance(got, str):
            return []
        names: list[str] = []

        def every_pair(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
            names.extend(val for key, val in pairs if key == "file" and isinstance(val, str))
            return dict(pairs)

        json.loads(got[0].decode("utf-8"), object_pairs_hook=every_pair, parse_constant=_not_json)
        return names
    except Exception:
        return []


def output_destination(workspace: Path, rel: Any, forbidden: list[Any], given: Path | None = None) -> Path | str:
    """The diagnostics path, or why it is refused (issue 6784).

    Refused: a path that is not plain and relative, passes through or is a symlink, is not a regular file,
    names an input, an authority or a split-manifest row's file (by spelling or by identity), or is an
    existing file that is not empty and not a diagnostics file. The last rule protects every key, manifest
    and authority whatever its spelling and wherever the run stopped. Called before the run and again
    just before the write; any filesystem error is a refusal (issues 6798, 6813).
    """
    try:
        return _output_destination(workspace, rel, forbidden, given)
    except (OSError, ValueError) as exc:
        return f"cannot check the diagnostics path: {type(exc).__name__}"


def _output_destination(workspace: Path, rel: Any, forbidden: list[Any], given: Path | None = None) -> Path | str:
    path = lexical_inside(workspace, rel)
    if path is None:
        return "diagnostics path is not a plain relative path inside the workspace"
    if not no_symlink_components(workspace, path):
        return "diagnostics path passes through a symlink"
    if not path.parent.is_dir():
        return "diagnostics directory does not exist"
    try:
        st: os.stat_result | None = os.lstat(path)
    except FileNotFoundError:
        st = None
    if st is not None and not stat.S_ISREG(st.st_mode):
        return "diagnostics path is not a regular file"
    mine = _alias(workspace, rel, given)
    for other in forbidden:
        if _alias(workspace, other, given) == mine:
            return "diagnostics path names an input, an authority or a manifest row's file"
        if st is None:
            continue
        # By file identity, as written and in its collapsed form, so a spelling refused as a row ("./KEYS/ITEMS.YAML")
        # still matches the destination's file on a volume where case or Unicode form does not tell names apart
        # (issue 6834). A spelling that leaves the workspace or passes through a symlink is not followed.
        other_alias = _alias(workspace, other, given)
        for spelling in (other, other_alias):
            o = lexical_inside(workspace, spelling)
            if o is None or not no_symlink_components(workspace, o):
                continue
            try:
                ost = os.lstat(o)
            except OSError:
                continue
            if (ost.st_dev, ost.st_ino) == (st.st_dev, st.st_ino):
                return "diagnostics path names an input, an authority or a manifest row's file"
    if st is not None:
        got = read_regular(workspace, rel)
        if isinstance(got, str):
            return f"cannot read the existing diagnostics file: {got}"
        if not diagnostics_shaped(got[0]):
            return "an existing file that is not empty and not a diagnostics file is never replaced"
    return path


def write_atomic(path: Path, data: bytes) -> str | None:
    """Write through a new, exclusive temp file beside the destination; None on success, else why not.

    The temp name is short and fixed in shape, so any legal destination name works (issues 6783, 6814).
    """
    try:
        name = f".v2diag-{os.urandom(8).hex()}.tmp"
        if name.casefold() == path.name.casefold():
            name = "." + name  # never the destination itself, also on a case-insensitive volume (issue 6818)
        tmp = path.with_name(name)
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
    except (OSError, ValueError, NotImplementedError) as exc:
        return f"cannot create a temporary file: {type(exc).__name__}"
    published = False
    try:
        try:
            fh = os.fdopen(fd, "wb")
        except BaseException:
            os.close(fd)
            raise
        with fh:
            os.fchmod(fh.fileno(), 0o600)  # exactly 0600, whatever the umask (issue 6823)
            fh.write(data)
        os.replace(tmp, path)
        published = True
    except (OSError, ValueError) as exc:
        return f"cannot write the diagnostics: {type(exc).__name__}"
    finally:
        # Any failure, an unexpected exception included, leaves no temp file behind (issue 6835).
        if not published:
            try:
                os.unlink(tmp)
            except OSError:
                pass
    return None


class _UsageError(Exception):
    pass


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:  # type: ignore[override]
        raise _UsageError(message)


def build_parser() -> argparse.ArgumentParser:
    # No help action: -h is a usage error, so standard output stays one JSON line (issue 6791).
    p = _Parser(description="Verify benchmark v2 items and sweep files, or a v2 split manifest.", add_help=False)
    p.add_argument("--workspace", default=".")
    p.add_argument("--project")
    p.add_argument("--items")
    p.add_argument("--sweep")
    p.add_argument("--split-manifest")
    p.add_argument("--diagnostics", required=True)
    return p


def main(argv: list[str] | None = None, *, registry: Registry | None = None, out: Any = None) -> int:
    out = out or sys.stdout
    try:
        # Python's integer-string limit is set to MAX_INT_DIGITS for the run and the caller's restored afterwards,
        # so the same bytes load (or fail to) whatever limit the interpreter was started with (issue 6874).
        get = getattr(sys, "get_int_max_str_digits", None)
        put = getattr(sys, "set_int_max_str_digits", None)
        if get is None or put is None:
            raise RuntimeError("this Python has no sys.set_int_max_str_digits, which the verifier needs (issue 6885)")
        before = get()
        put(MAX_INT_DIGITS)
        try:
            return _main(argv, registry or REGISTRY, out)
        finally:
            put(before)
    except Exception as exc:
        # Last resort: whatever fails, standard output still carries the one summary line, exit 2 and no
        # diagnostics. Only the exception's type is reported; its message may quote item text (issue 6798).
        summary = {
            "verifier": "benchmark_v2", "version": VERIFIER_VERSION, "projects": {}, "exit": 2,
            "findings": 0, "findings_by_code": {}, "internal_error": type(exc).__name__,
        }
        out.write(json.dumps(summary, sort_keys=True) + "\n")
        return 2


def _main(argv: list[str] | None, registry: Registry, out: Any) -> int:
    parser = build_parser()
    f = Findings()
    summary: dict[str, Any] = {"verifier": "benchmark_v2", "version": VERIFIER_VERSION, "projects": {}}
    try:
        args = parser.parse_args(argv)
    except _UsageError:
        summary.update({"exit": 2, "findings": 0, "findings_by_code": {}, "usage_error": True})
        out.write(json.dumps(summary, sort_keys=True) + "\n")
        return 2
    # An option given with an empty value is given: its value is then refused as an input (issue 6881).
    items_opts = (args.project, args.items, args.sweep)
    items_mode = any(x is not None for x in items_opts)
    if items_mode == (args.split_manifest is not None) or (items_mode and any(x is None for x in items_opts)):
        summary.update({"exit": 2, "findings": 0, "findings_by_code": {}, "usage_error": True})
        out.write(json.dumps(summary, sort_keys=True) + "\n")
        return 2
    workspace = Path(os.path.realpath(args.workspace))
    given = Path(os.path.abspath(args.workspace))  # the caller's spelling, for matching absolute spellings (issue 6880)
    inputs = [args.items, args.sweep, args.split_manifest, registry.schema.path] + [
        p.path for pins in registry.projects.values() for p in (pins.bundle, pins.chunk_manifest)
    ]
    if args.split_manifest is not None:
        inputs += manifest_row_names(workspace, args.split_manifest)
    dest = output_destination(workspace, args.diagnostics, [x for x in inputs if x], given)
    if isinstance(dest, str):
        f.add("E_OUTPUT", "--diagnostics", dest)
        summary.update({"exit": 2, "findings": 1, "findings_by_code": {"E_OUTPUT": 1}})
        out.write(json.dumps(summary, sort_keys=True) + "\n")
        return 2
    m: Any = None
    try:
        schema = load_schema(f, workspace, registry)
        if items_mode:
            summary["projects"][args.project] = verify_project(f, workspace, registry, schema, args.project, args.items, args.sweep)
        else:
            assert args.split_manifest is not None  # the mode check above
            m, _ = parse_input(f, workspace, args.split_manifest, "split_manifest", kind="json")
            plan = check_manifest(f, workspace, registry, m, "split_manifest")
            for project, items_raw, sweep_raw, item_count in plan or []:
                counts = verify_project(f, workspace, registry, schema, project, items_raw, sweep_raw)
                if counts["items"] != item_count:
                    f.add("E_MANIFEST_COUNT", f"split_manifest({project})", "item_count differs from the items file")
                summary["projects"][project] = counts
    except Abort:
        pass
    # Check the destination again now that the manifest's rows are known.
    final = output_destination(workspace, args.diagnostics, [x for x in inputs + manifest_row_files(m) if x], given)
    if isinstance(final, str):
        f.add("E_OUTPUT", "--diagnostics", final)
        line, code = summary_line(summary, dict(f.by_code()), len(f.rows))
        out.write(line)
        return code
    data = "".join("\t".join(tsv_field(x) for x in row) + "\n" for row in f.rows).encode("utf-8")
    # Both possible summaries are built before the write, so nothing that can fail runs after it but printing
    # the chosen line: an internal error never leaves a diagnostics file written (issue 6817).
    by_code = dict(f.by_code())
    ok_line, ok_code = summary_line(summary, by_code, len(f.rows))
    fail_line, fail_code = summary_line(summary, {**by_code, "E_OUTPUT": by_code.get("E_OUTPUT", 0) + 1}, len(f.rows) + 1)
    if write_atomic(final, data):
        out.write(fail_line)
        return fail_code
    out.write(ok_line)
    return ok_code


def summary_line(summary: dict[str, Any], by_code: dict[str, int], findings: int) -> tuple[str, int]:
    code = 2 if any(c in FATAL_CODES for c in by_code) else (1 if by_code else 0)
    done = dict(summary, exit=code, findings=findings, findings_by_code=dict(sorted(by_code.items())))
    return json.dumps(done, sort_keys=True) + "\n", code


if __name__ == "__main__":
    sys.exit(main())
