"""Tests for the benchmark v2 verifier (scripts/adhoc/verify_benchmark_v2_20261211.py).

Two kinds of test live here:
  - mechanics the lead owns: the registry against the spec's pin table, the schema walker against LinkML's
    SchemaView for every class, the verifier's import surface, and the counts-only summary;
  - the fixture cases under tests/fixtures/benchmark_v2/cases/, whose cases and expected answers were chosen
    by a fresh session blind to target outputs (spec section 5). A disagreement between a case and the
    verifier is fixed in the verifier or filed as a finding; an expected answer is never edited.
Serves: benchmark v2 step 2, the verifier PR. Date: 2026-12-11.
"""

from __future__ import annotations

import ast
import hashlib
import importlib.util
import io
import json
import re
import shutil
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
VERIFIER = ROOT / "scripts" / "adhoc" / "verify_benchmark_v2_20261211.py"
SPEC = ROOT / "notes" / "v9_recall_benchmark_v2_20261209" / "BENCHMARK_SPEC.md"
SCHEMA = ROOT / "src" / "data_sheets_schema" / "schema" / "data_sheets_schema_all.yaml"
CASES = ROOT / "tests" / "fixtures" / "benchmark_v2" / "cases"


def _load_verifier():
    spec = importlib.util.spec_from_file_location("verify_benchmark_v2_20261211", VERIFIER)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


v = _load_verifier()


def _spec_pins() -> dict[str, tuple[str, int]]:
    rows = {}
    for line in SPEC.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^\| \x60([^\x60]+)\x60 \| \x60([0-9a-f]{64})\x60 \| ([\d,]+) \|$", line)
        if m:
            rows[m.group(1)] = (m.group(2), int(m.group(3).replace(",", "")))
    return rows


def test_registry_matches_spec_pin_table():
    pins = _spec_pins()
    reg = v.REGISTRY
    wanted = [reg.schema] + [p for pp in reg.projects.values() for p in (pp.bundle, pp.chunk_manifest)]
    for pin in wanted:
        assert pins[pin.path] == (pin.sha256, pin.bytes), pin.path
    assert set(reg.projects) == {"AI_READI", "VOICE"}
    assert reg.pinned_authority_commit.startswith("47498a53d")
    assert re.fullmatch(r"[0-9a-f]{40}", reg.pinned_authority_commit)


def test_verifier_imports_only_stdlib_and_yaml():
    tree = ast.parse(VERIFIER.read_text(encoding="utf-8"))
    allowed = {
        "__future__", "argparse", "hashlib", "json", "os", "re", "stat", "sys",
        "collections", "dataclasses", "pathlib", "typing", "yaml",
    }
    seen = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            seen.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            seen.add((node.module or "").split(".")[0])
    assert seen <= allowed, seen - allowed
    text = VERIFIER.read_text(encoding="utf-8")
    for banned in ("subprocess", "socket", "urllib", "http.client", "git show", "importlib"):
        assert banned not in text, banned


def test_schema_walker_matches_schemaview_for_every_class():
    from linkml_runtime.utils.schemaview import SchemaView

    doc = yaml.safe_load(SCHEMA.read_text(encoding="utf-8"))
    model = v.SchemaModel(doc)
    sv = SchemaView(str(SCHEMA))
    mismatches = []
    for cname in sorted(doc["classes"]):
        ours = model.induced(cname)
        theirs = {s.name: (str(s.range or doc.get("default_range") or "string"), bool(s.multivalued)) for s in sv.class_induced_slots(cname)}
        if ours != theirs:
            names = set(ours) ^ set(theirs)
            diff = {n: (ours.get(n), theirs.get(n)) for n in set(ours) | set(theirs) if ours.get(n) != theirs.get(n)}
            mismatches.append((cname, sorted(names)[:5], dict(list(diff.items())[:5])))
    assert not mismatches, mismatches[:5]


def test_path_positive_control_from_the_spec():
    doc = yaml.safe_load(SCHEMA.read_text(encoding="utf-8"))
    model = v.SchemaModel(doc)
    f = v.Findings()
    v.check_path(f, model, "x", "distribution_formats[].format", "any")
    assert f.rows == []


# --------------------------------------------------------------------------------------- fixture cases


def _cases() -> list[Path]:
    return sorted(p.parent for p in CASES.glob("*/case.yaml")) if CASES.is_dir() else []


def _pin(case_dir: Path, ws: Path, d: dict):
    path = d["path"]
    if path == "@repo":
        path = "src/data_sheets_schema/schema/data_sheets_schema_all.yaml"
        target = ws / path
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(SCHEMA, target)
    raw = (ws / path).read_bytes() if (ws / path).is_file() else b""
    sha = hashlib.sha256(raw).hexdigest() if d.get("sha256", "auto") == "auto" else d["sha256"]
    size = len(raw) if d.get("bytes", "auto") == "auto" else d["bytes"]
    return v.Pin(path, sha, size)


def _run_case(case_dir: Path, tmp_path: Path):
    case = yaml.safe_load((case_dir / "case.yaml").read_text(encoding="utf-8"))
    assert case.get("case_version") == 1
    ws = tmp_path / "ws"
    shutil.copytree(case_dir, ws, symlinks=True)
    r = case["registry"]
    schema_pin = _pin(case_dir, ws, r["schema"])
    projects = {
        name: v.ProjectPins(_pin(case_dir, ws, p["bundle"]), _pin(case_dir, ws, p["chunk_manifest"]))
        for name, p in r["projects"].items()
    }
    registry = v.Registry(r["pinned_authority_commit"], str(r["schema_version"]), schema_pin, projects)
    argv = ["--workspace", str(ws), "--diagnostics", "diagnostics.tsv"]
    if case["mode"] == "items":
        argv += ["--project", case["project"], "--items", case["items"], "--sweep", case["sweep"]]
    else:
        argv += ["--split-manifest", case["split_manifest"]]
    before = (ws / "diagnostics.tsv").read_bytes() if (ws / "diagnostics.tsv").exists() else None
    out = io.StringIO()
    code = v.main(argv, registry=registry, out=out)
    after = (ws / "diagnostics.tsv").read_bytes() if (ws / "diagnostics.tsv").exists() else None
    # A refused destination (E_OUTPUT) is never written; whatever was there stays as it was.
    diag = after.decode("utf-8") if after is not None and after != before else ""
    return case, code, out.getvalue(), diag


@pytest.mark.parametrize("case_dir", _cases(), ids=lambda p: p.name)
def test_fixture_case(case_dir: Path, tmp_path: Path):
    case, code, out, diag = _run_case(case_dir, tmp_path)
    summary = json.loads(out)
    got = summary["findings_by_code"]
    assert (code, got) == (case["expected_exit"], dict(case.get("expected_codes") or {})), diag
    if "E_OUTPUT" not in got:
        # The diagnostics file carries the same findings, one per line.
        in_file = {}
        for line in diag.splitlines():
            c = line.split("\t", 1)[0]
            in_file[c] = in_file.get(c, 0) + 1
        assert in_file == got


@pytest.mark.parametrize("case_dir", _cases(), ids=lambda p: p.name)
def test_fixture_summary_carries_counts_only(case_dir: Path, tmp_path: Path):
    """Standard output is one JSON line whose keys come from a fixed vocabulary and whose leaves are numbers."""
    case, code, out, diag = _run_case(case_dir, tmp_path)
    lines = out.splitlines()
    assert len(lines) == 1
    summary = json.loads(lines[0])
    assert summary["exit"] == code
    vocab = set(v.ALL_CODES) | set(case["registry"]["projects"]) | set(v.VALID_DISPOSITIONS) | {
        "verifier", "version", "projects", "exit", "findings", "findings_by_code", "usage_error",
        "items", "by_disposition", "quotes_checked", "chunks", "chunks_with_items", "chunks_no_items", "omissions",
    }

    def walk(node, path):
        if isinstance(node, dict):
            for k, val in node.items():
                assert k in vocab, (path, k)
                walk(val, path + [k])
        else:
            assert path == ["verifier"] and node == "benchmark_v2" or (isinstance(node, (int, bool)) and not isinstance(node, str)), (path, node)

    walk(summary, [])
