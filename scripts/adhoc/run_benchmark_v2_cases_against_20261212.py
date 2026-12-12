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
  last line with the totals.
Date: 2026-12-12.
"""
import argparse
import hashlib
import importlib.util
import io
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

import yaml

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
    plain = isinstance(path, str) and bool(path) and not path.startswith("/") and not {".", ".."} & set(path.split("/"))
    if not plain and "auto" in (d.get("sha256", "auto"), d.get("bytes", "auto")):
        raise Refused(f"pin path {path!r} is not a plain relative path")
    raw = (ws / path).read_bytes() if plain and (ws / path).is_file() else b""
    sha = hashlib.sha256(raw).hexdigest() if d.get("sha256", "auto") == "auto" else d["sha256"]
    size = len(raw) if d.get("bytes", "auto") == "auto" else d["bytes"]
    return v.Pin(path, sha, size)


def run_case(v, case_dir: Path, schema: Path):
    if not no_symlinks(case_dir):
        raise Refused("the case holds a symlink")
    case = yaml.safe_load((case_dir / "case.yaml").read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as td:
        ws = Path(td) / "ws"
        shutil.copytree(case_dir, ws, symlinks=True)
        r = case["registry"]
        projects = {n: v.ProjectPins(pin(v, ws, p["bundle"], schema), pin(v, ws, p["chunk_manifest"], schema)) for n, p in r["projects"].items()}
        registry = v.Registry(r["pinned_authority_commit"], str(r["schema_version"]), pin(v, ws, r["schema"], schema), projects)
        argv = ["--workspace", str(ws), "--diagnostics", "diagnostics.tsv"]
        if case["mode"] == "items":
            argv += ["--project", case["project"], "--items", case["items"], "--sweep", case["sweep"]]
        else:
            argv += ["--split-manifest", case["split_manifest"]]
        out = io.StringIO()
        try:
            code = v.main(argv, registry=registry, out=out)
            got = json.loads(out.getvalue().splitlines()[0])["findings_by_code"]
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
