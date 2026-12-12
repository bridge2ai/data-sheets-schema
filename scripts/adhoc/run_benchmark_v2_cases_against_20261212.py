#!/usr/bin/env python3
"""Run benchmark v2 fixture cases against a given verifier file and report agreement per case.

Purpose: the "teeth" check for the second blind fixture session (PR 6781, issue 6809): which cases a given
  (earlier) verifier would fail. Each case is run as tests/test_benchmark_v2_verifier.py runs it: copied to a
  temporary directory, registry built from its case.yaml ("auto" pins taken from the copy, "@repo" replaced by
  the merged schema), and the verifier's main() called with --diagnostics diagnostics.tsv.
Inputs: --verifier PATH (a verifier source file, for example from git show <commit>:<path>), --cases DIR (case
  folders), --schema PATH (the merged schema used for "@repo"), optional --drop-schema-version-check (removes the
  runtime schema-version check that verifier version 5 drops, so earlier versions are compared on the other
  rules; refuses when the check's text is not found).
Outputs: one TSV line per case on stdout (case, expected exit, got exit, agree, expected codes, got codes) and a
  last line with the totals. The verifier's standard output is read whole (sys.stdout, the original stream and
  file descriptor 1); anything but one counts-only JSON line is !STDOUT_REJECTED, never agreement, and is never
  printed (issue 6875). The test harness's invariants are checked too, each failure added to the codes by name
  (!SUMMARY_EXIT, !SUMMARY_FINDINGS, !WORKSPACE_CHANGED, !DESTINATION_CHANGED, !DIAGNOSTICS), so it never agrees.
  Refused cases (issues 6867, 6883) are REFUSED.
Serves: PR 6781; issues 6809, 6867, 6875, 6877, 6883.
Date: 2026-12-12.
"""
import argparse
import contextlib
import hashlib
import importlib.util
import json
import os
import shutil
import sys
import tempfile
from collections import Counter
from pathlib import Path

import yaml

DIAG = "diagnostics.tsv"

CHECK = '''    if str(doc.get("version")) != registry.schema_version:
        f.fatal("E_AUTH_INCONSISTENT", "schema", "schema version differs from the registry")
'''


class Refused(Exception):
    """The test harness would refuse this case before running it."""


def load(path: Path, drop: bool):
    src = path.read_text(encoding="utf-8")
    if drop:
        if CHECK not in src:
            sys.exit("the schema-version check's text is not in this verifier")
        src = src.replace(CHECK, "")
    with tempfile.TemporaryDirectory(prefix="v2verifier-") as td:
        tmp = Path(td) / "verifier_under_test.py"
        tmp.write_text(src, encoding="utf-8")
        spec = importlib.util.spec_from_file_location("verifier_under_test", tmp)
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = mod
        spec.loader.exec_module(mod)
    return mod


def no_symlinks(root: Path) -> bool:
    """The harness's own check (tests/test_benchmark_v2_verifier.py _no_symlinks): a case may hold no symlink."""
    if root.is_symlink():
        return False
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        if any(os.path.islink(os.path.join(dirpath, n)) for n in dirnames + filenames):
            return False
    return True


def pin(v, ws: Path, d: dict, schema: Path):
    path = d["path"]
    if path == "@repo":
        path = "src/data_sheets_schema/schema/data_sheets_schema_all.yaml"
        (ws / path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(schema, ws / path)
    # As the harness: read only a plain relative path, and pin any other path only explicitly (issue 6833).
    # Section 1's path rule: no leading "/", no backslash or NUL, no empty, "." or ".." part (issue 6883).
    plain = (
        isinstance(path, str)
        and bool(path)
        and "\\" not in path
        and "\x00" not in path
        and all(p not in ("", ".", "..") for p in path.split("/"))
    )
    if not plain and "auto" in (d.get("sha256", "auto"), d.get("bytes", "auto")):
        raise Refused(f"pin path {path!r} is not a plain relative path")
    raw = (ws / path).read_bytes() if plain and (ws / path).is_file() else b""
    sha = hashlib.sha256(raw).hexdigest() if d.get("sha256", "auto") == "auto" else d["sha256"]
    size = len(raw) if d.get("bytes", "auto") == "auto" else d["bytes"]
    return v.Pin(path, sha, size)


@contextlib.contextmanager
def all_stdout():
    """Everything written to standard output while open, through sys.stdout, the interpreter's original stream or
    file descriptor 1, as the test harness reads it (issue 6875)."""
    got: dict = {}
    for s in (sys.stdout, sys.__stdout__):
        if s is not None:
            s.flush()
    saved = os.dup(1)
    with tempfile.TemporaryFile() as tmp:
        os.dup2(tmp.fileno(), 1)
        stream = open(1, "w", encoding="utf-8", closefd=False)
        try:
            with contextlib.redirect_stdout(stream):
                yield got
        finally:
            for s in (stream, sys.__stdout__):
                if s is not None:
                    s.flush()
            os.dup2(saved, 1)
            os.close(saved)
            tmp.seek(0)
            got["text"] = tmp.read().decode("utf-8", "replace")


def counts_only(v, text: str, projects) -> dict | None:
    """The summary, if standard output is exactly one JSON line of counts (the test harness's vocabulary); else None.
    The text itself is never printed: it may hold item text (issue 6875)."""
    if text.count("\n") != 1 or not text.endswith("\n"):
        return None
    try:
        summary = json.loads(text)
    except ValueError:
        return None
    vocab = set(v.ALL_CODES) | set(projects) | set(v.VALID_DISPOSITIONS) | {
        "verifier", "version", "projects", "exit", "findings", "findings_by_code", "usage_error", "internal_error",
        "items", "by_disposition", "quotes_checked", "chunks", "chunks_with_items", "chunks_no_items", "omissions",
    }

    def ok(node, path) -> bool:
        if isinstance(node, dict):
            return all(k in vocab and ok(val, path + [k]) for k, val in node.items())
        return (
            (path == ["verifier"] and node == "benchmark_v2")
            or (path == ["usage_error"] and node is True)
            or (path == ["internal_error"] and isinstance(node, str) and node.isidentifier())
            or type(node) is int
        )

    return summary if isinstance(summary, dict) and ok(summary, []) else None


def tree(ws: Path) -> dict[str, bytes]:
    """Every file in the workspace and its bytes (a symlink as its target text)."""
    return {
        p.relative_to(ws).as_posix(): (os.readlink(p).encode() if p.is_symlink() else p.read_bytes())
        for p in ws.rglob("*")
        if p.is_symlink() or p.is_file()
    }


def broken_invariants(code, summary: dict, before: dict, after: dict) -> list[str]:
    """The test harness's invariants (issue 6875), by name only: the summary's exit and findings agree with the code
    and the counts; nothing but the diagnostics file changes; a refused destination is left as it was; otherwise
    the diagnostics file is written, one finding per line, with the codes the summary counts."""
    got = summary["findings_by_code"]
    broken = []
    if summary.get("exit") != code:
        broken.append("!SUMMARY_EXIT")
    if summary.get("findings") != sum(got.values()):
        broken.append("!SUMMARY_FINDINGS")
    if {k: b for k, b in after.items() if k != DIAG} != {k: b for k, b in before.items() if k != DIAG}:
        broken.append("!WORKSPACE_CHANGED")
    if "E_OUTPUT" in got:
        if after.get(DIAG) != before.get(DIAG):
            broken.append("!DESTINATION_CHANGED")
    else:
        text = after.get(DIAG)
        rows = None
        if text is not None and (text == b"" or text.endswith(b"\n")):
            rows = [r.split(b"\t") for r in text[:-1].split(b"\n")] if text else []
        if rows is None or any(len(r) != 3 for r in rows) or dict(Counter(r[0].decode("utf-8", "replace") for r in rows)) != got:
            broken.append("!DIAGNOSTICS")
    return broken


def run_case(v, case_dir: Path, schema: Path):
    if not no_symlinks(case_dir):
        raise Refused("the case holds a symlink")
    case = yaml.safe_load((case_dir / "case.yaml").read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as td:
        ws = Path(td) / "ws"
        shutil.copytree(case_dir, ws, symlinks=True)
        r = case["registry"]
        # The schema first: a repository schema is copied into the workspace before any pin can name it (issue 6877).
        schema_pin = pin(v, ws, r["schema"], schema)
        projects = {n: v.ProjectPins(pin(v, ws, p["bundle"], schema), pin(v, ws, p["chunk_manifest"], schema)) for n, p in r["projects"].items()}
        registry = v.Registry(r["pinned_authority_commit"], str(r["schema_version"]), schema_pin, projects)
        argv = ["--workspace", str(ws), "--diagnostics", DIAG]
        if case["mode"] == "items":
            argv += ["--project", case["project"], "--items", case["items"], "--sweep", case["sweep"]]
        else:
            argv += ["--split-manifest", case["split_manifest"]]
        try:
            # The normal output path, read whole (issue 6875): a summary that is not one counts-only line is
            # STDOUT_REJECTED, never agreement.
            before = tree(ws)
            with all_stdout() as cap:
                code = v.main(argv, registry=registry)
            summary = counts_only(v, cap["text"], r["projects"])
            if summary is None:
                got = {"!STDOUT_REJECTED": 1}
            else:
                got = dict(summary["findings_by_code"])
                got.update({name: 1 for name in broken_invariants(code, summary, before, tree(ws))})
        except Exception as exc:  # an earlier verifier may crash where a later one reports
            code, got = "crash", {type(exc).__name__: 1}
    want = dict(case.get("expected_codes") or {})
    return case["expected_exit"], code, want, got


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--verifier", type=Path, required=True)
    ap.add_argument("--cases", type=Path, required=True)
    ap.add_argument("--schema", type=Path, required=True)
    ap.add_argument("--drop-schema-version-check", action="store_true")
    a = ap.parse_args()
    v = load(a.verifier, a.drop_schema_version_check)
    agree = 0
    dirs = sorted(p.parent for p in a.cases.glob("*/case.yaml"))
    for d in dirs:
        try:
            we, ge, want, got = run_case(v, d, a.schema)
        except Refused as exc:
            print("\t".join([d.name, "-", "-", "REFUSED", str(exc), "-"]))
            continue
        ok = (we, want) == (ge, got)
        agree += ok
        print("\t".join([d.name, str(we), str(ge), "agree" if ok else "DIFFER", json.dumps(want, sort_keys=True), json.dumps(got, sort_keys=True)]))
    print(f"TOTAL\t{agree} of {len(dirs)} agree")
    return 0


if __name__ == "__main__":
    sys.exit(main())
