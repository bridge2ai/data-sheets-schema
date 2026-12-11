"""Tests for the benchmark v2 verifier (scripts/adhoc/verify_benchmark_v2_20261211.py).

Two kinds of test live here:
  - mechanics the lead owns, each checked against an outside reference or the filesystem: the registry against
    the spec's pin table, the schema walker against LinkML's SchemaView, DOI normalization against v1's
    function, duplicate-key detection against ruamel.yaml, the workspace boundary, the process's standard
    output and the counts-only summary;
  - the fixture cases under tests/fixtures/benchmark_v2/cases/, whose cases and expected answers were chosen
    by a fresh session blind to target outputs (spec section 5). A disagreement between a case and the
    verifier is fixed in the verifier or filed as a finding; an expected answer is never edited.
Serves: benchmark v2 step 2, the verifier PR (#6781; review issues #6782-#6810). Date: 2026-12-11.
"""

from __future__ import annotations

import ast
import hashlib
import importlib.util
import io
import json
import re
import shutil
import subprocess
import sys
from collections import Counter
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


# --------------------------------------------------------------------- mechanics added after the PR 6781 review

V1 = ROOT / "scripts" / "adhoc" / "verify_and_score_benchmark_v1_20261209.py"


def _load_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def test_registry_pins_sit_under_their_project_and_role():
    """Swapping two projects' pins would still pass the table test above (issue 6799)."""
    reg = v.REGISTRY
    assert reg.schema.path == "src/data_sheets_schema/schema/data_sheets_schema_all.yaml"
    for name, pins in reg.projects.items():
        assert pins.bundle.path == f"data/release_2026-12/{name}_preprocessed.txt"
        assert pins.chunk_manifest.path == f"data/release_2026-12/{name}_preprocessed_chunks.yaml"


def test_every_range_reachable_from_dataset_is_defined():
    """The walker does not check the last segment's range (issue 6801); the pinned schema leaves nothing undefined."""
    doc = yaml.safe_load(SCHEMA.read_text(encoding="utf-8"))
    model = v.SchemaModel(doc)
    todo, seen, undefined = ["Dataset"], set(), []
    while todo:
        cname = todo.pop()
        if cname in seen:
            continue
        seen.add(cname)
        for slot, (rng, _) in model.induced(cname).items():
            kind = model.kind(rng)
            if kind == "unknown":
                undefined.append((cname, slot, rng))
            elif kind == "class":
                todo.append(rng)
    assert not undefined, undefined[:5]
    assert len(seen) > 50  # positive control: the walk reached the schema's classes


def test_doi_normalization_matches_v1():
    """Interface section 7 carries v1's DOI rule over (issue 6789); v1's own function is the reference."""
    v1 = _load_module(V1, "verify_and_score_benchmark_v1_20261209")
    values = [
        "10.1234/abc", "doi:10.1234/abc", "doi: 10.1234/abc", "https://doi.org/10.1234/abc", "http://dx.doi.org/10.1234/ABC/",
        "https://doi.org/ 10.1234/strip", "10.1234//", "10.1234/", " 10.12345/x ", "10.123/x", "10.1234/a b",
        "10.1234/x\n", "https://doi.org/10.1234/x//", "", "   ", None, 5, ["10.1234/x"],
    ]
    assert [v.normalize_doi(x) for x in values] == [v1.normalize_doi(x) for x in values]
    assert v.normalize_doi("https://doi.org/10.1234/ABC/") == "10.1234/abc"  # positive control


YAML_SNIPPETS = {
    "plain duplicate": "a: 1\na: 2\n",
    "no duplicate": "a: 1\nb: 2\n",
    "merge then explicit override": "base: &b {x: 1}\nm:\n  <<: *b\n  x: 2\n",
    "repeated merge key": "m:\n  <<: {x: 1}\n  <<: {y: 2}\n",
    "nested duplicate": "outer:\n  inner: {k: 1, k: 2}\n",
    "duplicate in a set": "s: !!set {a: null, a: null}\n",
    "true and 1": "true: 1\n1: 2\n",
    "1 and 1.0": "1: a\n1.0: b\n",
    "separate mappings in a list": "l:\n- {a: 1}\n- {a: 2}\n",
    "merge list with a shared key": "m:\n  <<: [{x: 1}, {x: 2}]\n",
    "alias reused and merged": "b: &b {x: 1, y: 2}\nc: *b\nd:\n  <<: *b\n  x: 3\n",
}


@pytest.mark.parametrize("name", sorted(YAML_SNIPPETS))
def test_duplicate_key_detection_agrees_with_ruamel(name: str):
    """Issue 6797: duplicates are judged on a mapping's own keys, before merges; ruamel.yaml is the reference."""
    from ruamel.yaml import YAML
    from ruamel.yaml.constructor import DuplicateKeyError

    text = YAML_SNIPPETS[name]
    _, dups = v.load_yaml(text.encode("utf-8"))
    try:
        YAML(typ="safe", pure=True).load(text)
        theirs = False
    except DuplicateKeyError:
        theirs = True
    assert bool(dups) == theirs


@pytest.mark.parametrize(
    "args",
    [["-h"], ["--diagnostics", "d.tsv"], ["--project", "AI_READI", "--items", "i.yaml", "--sweep", "s.yaml", "--diagnostics", "d.tsv"]],
    ids=["help", "usage-error", "missing-authorities"],
)
def test_process_stdout_is_one_json_line(tmp_path: Path, args: list[str]):
    """The script as a process: standard output is one JSON line (issue 6791); the harness above never sees it."""
    r = subprocess.run([sys.executable, "-I", str(VERIFIER), "--workspace", str(tmp_path), *args], cwd=tmp_path, capture_output=True, text=True)
    assert r.stdout.count("\n") == 1 and r.stdout.endswith("\n"), r.stdout[:300]
    summary = json.loads(r.stdout)
    assert summary["exit"] == r.returncode == 2


# --------------------------------------------------------------------------------------- fixture cases


def _cases() -> list[Path]:
    return sorted(p.parent for p in CASES.glob("*/case.yaml")) if CASES.is_dir() else []


def _pin(ws: Path, d: dict):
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


def _prepare(case_dir: Path, tmp_path: Path):
    """Copy a case into tmp_path/ws and build its registry. Cases hold no symlinks, so setup reads nothing outside."""
    case = yaml.safe_load((case_dir / "case.yaml").read_text(encoding="utf-8"))
    assert case.get("case_version") == 1
    assert not [p for p in case_dir.rglob("*") if p.is_symlink()], "a fixture case holds a symlink"
    ws = tmp_path / "ws"
    shutil.copytree(case_dir, ws)
    r = case["registry"]
    schema_pin = _pin(ws, r["schema"])
    projects = {name: v.ProjectPins(_pin(ws, p["bundle"]), _pin(ws, p["chunk_manifest"])) for name, p in r["projects"].items()}
    registry = v.Registry(r["pinned_authority_commit"], str(r["schema_version"]), schema_pin, projects)
    return case, ws, registry


def _argv(case: dict, ws: Path, diagnostics: str = "diagnostics.tsv") -> list[str]:
    argv = ["--workspace", str(ws), "--diagnostics", diagnostics]
    if case["mode"] == "items":
        return argv + ["--project", case["project"], "--items", case["items"], "--sweep", case["sweep"]]
    return argv + ["--split-manifest", case["split_manifest"]]


def _invoke(registry, argv: list[str]):
    out = io.StringIO()
    code = v.main(argv, registry=registry, out=out)
    return code, out.getvalue()


def _run_case(case_dir: Path, tmp_path: Path):
    case, ws, registry = _prepare(case_dir, tmp_path)
    before = (ws / "diagnostics.tsv").read_bytes() if (ws / "diagnostics.tsv").exists() else None
    code, out = _invoke(registry, _argv(case, ws))
    after = (ws / "diagnostics.tsv").read_bytes() if (ws / "diagnostics.tsv").exists() else None
    return case, ws, code, out, before, after


def _item_files(case: dict, ws: Path) -> list[Path]:
    if case["mode"] == "items":
        return [ws / case["items"]]
    m = json.loads((ws / case["split_manifest"]).read_text(encoding="utf-8"))
    return [ws / r["file"] for r in m["files"] if r["role"] == "items"]


@pytest.mark.parametrize("case_dir", _cases(), ids=lambda p: p.name)
def test_fixture_case(case_dir: Path, tmp_path: Path):
    case, ws, code, out, before, after = _run_case(case_dir, tmp_path)
    summary = json.loads(out)
    got = summary["findings_by_code"]
    assert (code, got) == (case["expected_exit"], dict(case.get("expected_codes") or {})), (after or b"").decode("utf-8", "replace")
    assert not list(ws.glob(".diagnostics.tsv.tmp-*")), "a temporary file was left behind"
    if "E_OUTPUT" in got:
        # A refused destination is never written: whatever was there stays byte for byte (issue 6799).
        assert after == before
        return
    assert after is not None, "the diagnostics file was not written"
    text = after.decode("utf-8")
    rows = text.split("\n")[:-1] if text else []
    assert all(len(row.split("\t")) == 3 for row in rows), "a diagnostics row does not have three fields"
    assert dict(Counter(row.split("\t", 1)[0] for row in rows)) == got
    if code == 0:
        # Counts on a clean run are fixed by the files themselves.
        items = [it for p in _item_files(case, ws) for it in yaml.safe_load(p.read_text(encoding="utf-8"))["items"]]
        projects = summary["projects"].values()
        assert sum(c["items"] for c in projects) == len(items)
        assert sum(c["quotes_checked"] for c in projects) == sum(len(it.get("evidence") or []) for it in items)
        for c in projects:
            assert sum(c["by_disposition"].values()) == c["items"]
            assert c["chunks_with_items"] + c["chunks_no_items"] == c["chunks"]


@pytest.mark.parametrize("case_dir", _cases(), ids=lambda p: p.name)
def test_fixture_summary_carries_counts_only(case_dir: Path, tmp_path: Path):
    """Standard output is one JSON line whose keys come from a fixed vocabulary and whose leaves are numbers."""
    case, _ws, code, out, _before, _after = _run_case(case_dir, tmp_path)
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


# ------------------------------------------------------------------- workspace boundary, on copies of the cases


def _codes(registry, argv: list[str]):
    code, out = _invoke(registry, argv)
    return code, json.loads(out)["findings_by_code"]


def test_manifest_mode_never_overwrites_a_row_file(tmp_path: Path):
    """Issue 6784: a diagnostics path naming a file the manifest pins is refused and the file is left as it was."""
    case, ws, registry = _prepare(CASES / "clean-manifest", tmp_path)
    m = json.loads((ws / case["split_manifest"]).read_text(encoding="utf-8"))
    for row in m["files"]:
        target = ws / row["file"]
        before = target.read_bytes()
        assert _codes(registry, _argv(case, ws, diagnostics=row["file"])) == (2, {"E_OUTPUT": 1})
        assert target.read_bytes() == before
    assert _codes(registry, _argv(case, ws)) == (0, {})  # control


def test_symlinked_input_is_refused(tmp_path: Path):
    case, ws, registry = _prepare(CASES / "clean-items", tmp_path)
    assert _codes(registry, _argv(case, ws)) == (0, {})  # control
    outside = tmp_path / "outside"
    outside.mkdir()
    real = ws / case["items"]
    shutil.move(str(real), str(outside / real.name))
    real.symlink_to(outside / real.name)
    assert _codes(registry, _argv(case, ws)) == (2, {"E_INPUT": 1})


def test_manifest_row_through_a_symlinked_directory(tmp_path: Path):
    """Issue 6795: a row reached through a symlinked directory is a path finding, not a hash finding."""
    case, ws, registry = _prepare(CASES / "clean-manifest", tmp_path)
    mpath = ws / case["split_manifest"]
    m = json.loads(mpath.read_text(encoding="utf-8"))
    keys = ws / "keys"
    keys.mkdir()
    for row in m["files"]:
        shutil.move(str(ws / row["file"]), str(keys / row["file"]))
        row["file"] = "keys/" + row["file"]
    mpath.write_text(json.dumps(m), encoding="utf-8")
    assert _codes(registry, _argv(case, ws)) == (0, {})  # control: a real directory
    outside = tmp_path / "outside"
    shutil.move(str(keys), str(outside))
    keys.symlink_to(outside, target_is_directory=True)
    assert _codes(registry, _argv(case, ws)) == (1, {"E_MANIFEST_PATH": len(m["files"])})
