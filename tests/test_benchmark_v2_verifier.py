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
import os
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


def test_reachable_classes_and_ranges_match_schemaview():
    """The walker does not check the last segment's range (issue 6801). In the pinned schema every range reachable
    from Dataset is defined, by SchemaView's own account, and the walker reaches exactly the classes SchemaView does."""
    from linkml_runtime.utils.schemaview import SchemaView

    sv = SchemaView(str(SCHEMA))
    classes, enums, types = set(sv.all_classes()), set(sv.all_enums()), set(sv.all_types())
    default = (sv.schema.default_range if sv.schema else None) or "string"
    theirs, todo, undefined = set(), ["Dataset"], []
    while todo:
        cname = todo.pop()
        if cname in theirs:
            continue
        theirs.add(cname)
        for s in sv.class_induced_slots(cname):
            rng = str(s.range or default)
            if rng in classes:
                todo.append(rng)
            elif rng not in enums and rng not in types:
                undefined.append((cname, s.name, rng))
    assert not undefined, undefined[:5]
    model = v.SchemaModel(yaml.safe_load(SCHEMA.read_text(encoding="utf-8")))
    ours, todo = set(), ["Dataset"]
    while todo:
        cname = todo.pop()
        if cname in ours:
            continue
        ours.add(cname)
        todo.extend(rng for rng, _ in model.induced(cname).values() if model.kind(rng) == "class")
    assert ours == theirs
    assert len(theirs) > 50  # positive control: the walk reached the schema's classes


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
    "three merge keys": "m:\n  <<: {x: 1}\n  <<: {y: 2}\n  <<: {z: 3}\n",
    "bare = key": "r: {=: amber}\n",
}
# Where YAML 1.1 (PyYAML, the verifier's loader) and YAML 1.2 (ruamel) read keys differently; count test only.
YAML11_SNIPPETS = {
    "yes and true": "m: {yes: a, true: b}\n",
    "octal and decimal": "m: {010: a, 8: b}\n",
}
MERGE_TAG = "tag:yaml.org,2002:merge"


def _reference_duplicate_count(text: str) -> int:
    """Duplicates counted on PyYAML's own node graph, apart from the verifier's loader (issue 6797): in each
    mapping node, every merge key after the first, and every stated key equal, as the Python value SafeLoader
    builds, to an earlier stated key of the same node."""
    loader = yaml.SafeLoader(text)
    try:
        root = loader.get_single_node()
        count, seen, todo = 0, set(), [root]
        while todo:
            node = todo.pop()
            if node is None or id(node) in seen:
                continue
            seen.add(id(node))
            if isinstance(node, yaml.MappingNode):
                keys, merges = [], 0
                for k, val in node.value:
                    todo.extend([k, val])
                    if k.tag == MERGE_TAG:
                        merges += 1
                        continue
                    key = "=" if k.tag == "tag:yaml.org,2002:value" else loader.construct_object(k, deep=True)
                    count += any(key == other for other in keys)
                    keys.append(key)
                count += max(0, merges - 1)
            elif isinstance(node, yaml.SequenceNode):
                todo.extend(node.value)
        return count
    finally:
        loader.dispose()


@pytest.mark.parametrize("name", sorted({**YAML_SNIPPETS, **YAML11_SNIPPETS}))
def test_duplicate_key_count_matches_a_node_reference(name: str):
    """Issue 6797: how many duplicates, not only whether, against the reference above."""
    text = {**YAML_SNIPPETS, **YAML11_SNIPPETS}[name]
    _, dups = v.load_yaml(text.encode("utf-8"))
    assert len(dups) == _reference_duplicate_count(text)


def test_the_node_reference_counts_repeated_merges():
    """Positive control for the reference: three merge keys are two duplicates."""
    assert _reference_duplicate_count(YAML_SNIPPETS["three merge keys"]) == 2


@pytest.mark.parametrize("name", sorted(YAML_SNIPPETS))
def test_duplicate_key_detection_agrees_with_ruamel(name: str):
    """Issue 6797: duplicates are judged on a mapping's own keys, before merges, as the Python keys PyYAML builds.

    ruamel.yaml is the reference on these snippets, where its YAML 1.2 reading and PyYAML's YAML 1.1 reading
    agree. They differ on yes/true and 010/8; there the verifier follows PyYAML, whose loading is what would
    drop a value. Issue 6811: a bare = key must still load."""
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


def _no_symlinks(root: Path) -> bool:
    if root.is_symlink():
        return False
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        if any(os.path.islink(os.path.join(dirpath, n)) for n in dirnames + filenames):
            return False
    return True


def _prepare(case_dir: Path, tmp_path: Path):
    """Copy a case into tmp_path/ws and build its registry.

    The case is checked for symlinks before anything in it is read, so setup reads nothing outside it (issue 6799)."""
    assert _no_symlinks(case_dir), "a fixture case holds a symlink"
    case = yaml.safe_load((case_dir / "case.yaml").read_text(encoding="utf-8"))
    assert case.get("case_version") == 1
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


def _expected_counts(case: dict, ws: Path) -> dict:
    """Per-project counts of a clean run, computed from the items, sweep and chunk manifest themselves."""
    if case["mode"] == "items":
        files = {case["project"]: (case["items"], case["sweep"])}
    else:
        m = json.loads((ws / case["split_manifest"]).read_text(encoding="utf-8"))
        by = {(r["project"], r["role"]): r["file"] for r in m["files"]}
        files = {p: (by[(p, "items")], by[(p, "sweep")]) for p in m["projects"]}
    out = {}
    for project, (items_rel, sweep_rel) in files.items():
        items = yaml.safe_load((ws / items_rel).read_text(encoding="utf-8"))["items"]
        chunks = yaml.safe_load((ws / sweep_rel).read_text(encoding="utf-8"))["chunks"]
        cm_rel = case["registry"]["projects"][project]["chunk_manifest"]["path"]
        manifest_chunks = yaml.safe_load((ws / cm_rel).read_text(encoding="utf-8"))["chunks"]
        out[project] = {
            "items": len(items),
            "by_disposition": dict(sorted(Counter(it["disposition"] for it in items).items())),
            "quotes_checked": sum(len(it.get("evidence") or []) for it in items),
            "chunks": sum(1 for c in manifest_chunks if c.get("source") != v.PREAMBLE_SOURCE),
            "chunks_with_items": sum(1 for e in chunks if "items" in e),
            "chunks_no_items": sum(1 for e in chunks if "no_items" in e),
            "omissions": sum(len(e.get("omissions") or []) for e in chunks),
        }
    return out


@pytest.mark.parametrize("case_dir", _cases(), ids=lambda p: p.name)
def test_fixture_case(case_dir: Path, tmp_path: Path):
    case, ws, code, out, before, after = _run_case(case_dir, tmp_path)
    summary = json.loads(out)
    got = summary["findings_by_code"]
    assert (code, got) == (case["expected_exit"], dict(case.get("expected_codes") or {})), (after or b"").decode("utf-8", "replace")
    assert summary["findings"] == sum(got.values())
    assert not list(ws.glob(".v2diag-*")), "a temporary file was left behind"
    if "E_OUTPUT" in got:
        # A refused destination is never written: whatever was there stays byte for byte (issue 6799).
        assert after == before
        return
    assert after is not None, "the diagnostics file was not written"
    assert v.diagnostics_shaped(after), "the verifier could not replace its own diagnostics file"
    text = after.decode("utf-8")
    assert text == "" or text.endswith("\n"), "the diagnostics file does not end with a newline"
    rows = text[:-1].split("\n") if text else []
    assert all(len(row.split("\t")) == 3 for row in rows), "a diagnostics row does not have three fields"
    assert dict(Counter(row.split("\t", 1)[0] for row in rows)) == got
    if code == 0:
        # On a clean run every count is fixed by the files themselves (issue 6799).
        assert summary["projects"] == _expected_counts(case, ws)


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


def test_no_workspace_file_is_ever_overwritten(tmp_path: Path):
    """Issues 6784 and 6815: naming any existing file that is not a diagnostics file as the destination is refused,
    whatever its spelling, and the file is left byte for byte."""
    case, ws, registry = _prepare(CASES / "clean-manifest", tmp_path)
    files = sorted(p.relative_to(ws).as_posix() for p in ws.rglob("*") if p.is_file())
    assert len(files) >= 6  # the manifest, the two rows, the bundle, the chunk manifest, the schema
    for rel in files + ["./" + files[0]]:
        target = ws / rel
        before = target.read_bytes()
        code, got = _codes(registry, _argv(case, ws, diagnostics=rel))
        assert (code, got) == (2, {"E_OUTPUT": 1}), rel
        assert target.read_bytes() == before, rel


def test_an_earlier_diagnostics_file_is_replaced(tmp_path: Path):
    """Control for the test above: a destination holding an earlier run's diagnostics is replaced."""
    case, ws, registry = _prepare(CASES / "two-bad-quotes", tmp_path)
    first = _codes(registry, _argv(case, ws))
    assert first[0] == 1 and (ws / "diagnostics.tsv").stat().st_size > 0
    assert _codes(registry, _argv(case, ws)) == first


def test_diagnostics_fields_are_escaped(tmp_path: Path):
    """Issue 6792: a key holding a tab, CR, LF and a Unicode line separator still gives one three-field row per finding."""
    case, ws, registry = _prepare(CASES / "clean-items", tmp_path)
    path = ws / case["items"]
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    odd = "odd" + "\t" + "key" + "\r" + "x" + "\n" + "y" + chr(0x2028) + "z"
    data[odd] = 1
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    code, out = _invoke(registry, _argv(case, ws))
    summary = json.loads(out)
    assert code == 1 and summary["findings"] >= 1
    text = (ws / "diagnostics.tsv").read_text(encoding="utf-8")
    assert "\r" not in text and chr(0x2028) not in text
    rows = text[:-1].split("\n")
    assert len(rows) == summary["findings"]
    assert all(len(row.split("\t")) == 3 for row in rows)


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


def _manifest_case(tmp_path: Path):
    case, ws, registry = _prepare(CASES / "clean-manifest", tmp_path)
    mpath = ws / case["split_manifest"]
    return case, ws, registry, mpath, mpath.read_text(encoding="utf-8")


def test_a_duplicate_manifest_key_stops_project_verification(tmp_path: Path):
    """Issue 6796: a manifest with a duplicate key verifies no project, as a wrong manifest version does."""
    case, ws, registry, mpath, text = _manifest_case(tmp_path)
    assert text.lstrip().startswith("{")
    mpath.write_text(text.replace("{", '{"benchmark_version": 2, ', 1), encoding="utf-8")
    code, out = _invoke(registry, _argv(case, ws))
    summary = json.loads(out)
    assert code == 1
    assert summary["findings_by_code"].get("E_DUPLICATE_KEY") == 1
    assert not summary["projects"]


def test_a_non_mapping_row_adds_only_its_own_finding(tmp_path: Path):
    """Issue 6790: a non-mapping element in files is reported, and the rows are still counted as for files: []."""
    case, ws, registry, mpath, text = _manifest_case(tmp_path)
    m = json.loads(text)
    m["files"] = []
    mpath.write_text(json.dumps(m), encoding="utf-8")
    _, empty = _codes(registry, _argv(case, ws))
    assert empty.get("E_MANIFEST_FILES")  # positive control
    m["files"] = [None]
    mpath.write_text(json.dumps(m), encoding="utf-8")
    _, null_row = _codes(registry, _argv(case, ws))
    assert null_row == {**empty, "E_MANIFEST_FORMAT": empty.get("E_MANIFEST_FORMAT", 0) + 1}


def test_a_self_referential_project_does_not_crash(tmp_path: Path):
    """Issue 6812: a project value that refers to itself is a finding, not a crash."""
    case, ws, registry = _prepare(CASES / "clean-items", tmp_path)
    for rel in (case["items"], case["sweep"]):
        p = ws / rel
        lines = p.read_text(encoding="utf-8").splitlines(keepends=True)
        hits = [i for i, line in enumerate(lines) if line.startswith("project:")]
        assert len(hits) == 1
        lines[hits[0]] = "project: &p [*p]\n"
        p.write_text("".join(lines), encoding="utf-8")
    code, got = _codes(registry, _argv(case, ws))
    assert code == 1 and got.get("E_PROJECT")


def test_an_unencodable_row_name_does_not_crash(tmp_path: Path):
    """Issue 6813: a row name the filesystem cannot encode is a finding, also in the final destination check."""
    case, ws, registry, mpath, text = _manifest_case(tmp_path)
    assert _codes(registry, _argv(case, ws)) == (0, {})  # leaves an earlier diagnostics file
    m = json.loads(text)
    m["files"] = [None, {"file": chr(0xD800)}]
    mpath.write_text(json.dumps(m), encoding="utf-8")  # json.dumps writes the lone surrogate as an escape
    code, out = _invoke(registry, _argv(case, ws))
    assert code in (1, 2) and json.loads(out)["findings"] >= 1


def test_any_legal_diagnostics_name_works(tmp_path: Path):
    """Issue 6814: a long but legal destination name gives the same result as the default name."""
    case, ws, registry = _prepare(CASES / "clean-items", tmp_path)
    name = "q" * 236 + ".tsv"
    assert len(name.encode()) == 240
    assert _codes(registry, _argv(case, ws, diagnostics=name)) == _codes(registry, _argv(case, ws)) == (0, {})
    assert (ws / name).exists()


def test_an_overlong_diagnostics_directory_is_an_output_error(tmp_path: Path):
    """Issue 6798: a path the filesystem refuses gives E_OUTPUT and the JSON summary, not an exception."""
    case, ws, registry = _prepare(CASES / "clean-items", tmp_path)
    assert _codes(registry, _argv(case, ws, diagnostics="q" * 600 + "/d.tsv")) == (2, {"E_OUTPUT": 1})


def test_every_code_can_be_replaced_by_a_later_run():
    """Issue 6784: an existing destination is replaced only when it is a diagnostics file; every code qualifies."""
    for c in v.ALL_CODES:
        assert v.diagnostics_shaped(f"{c}\tlocator\tmessage\n".encode()), c
    assert not v.diagnostics_shaped(b"items: []\n")  # positive control


def test_a_stale_schema_copy_does_not_expose_a_row_file(tmp_path: Path):
    """Issue 6784, first route the re-checks found: the schema copy fails its pin, so the run stops before the
    manifest is read; a row file named as the destination is still left byte for byte."""
    case, ws, registry, _mpath, text = _manifest_case(tmp_path)
    schema = ws / registry.schema.path
    schema.write_bytes(schema.read_bytes() + b"# stale\n")
    row = json.loads(text)["files"][0]["file"]
    before = (ws / row).read_bytes()
    code, got = _codes(registry, _argv(case, ws, diagnostics=row))
    assert code == 2 and got.get("E_OUTPUT") == 1
    assert (ws / row).read_bytes() == before


def test_a_dotted_row_spelling_does_not_expose_the_row_file(tmp_path: Path):
    """Issue 6784, second route: the manifest spells a row ./name, the destination is the plain name."""
    case, ws, registry, mpath, text = _manifest_case(tmp_path)
    m = json.loads(text)
    row = m["files"][0]["file"]
    m["files"][0]["file"] = "./" + row
    mpath.write_text(json.dumps(m), encoding="utf-8")
    before = (ws / row).read_bytes()
    code, got = _codes(registry, _argv(case, ws, diagnostics=row))
    assert code == 2 and got.get("E_OUTPUT") == 1
    assert (ws / row).read_bytes() == before


def test_an_internal_error_still_gives_one_json_line(tmp_path: Path, monkeypatch):
    """Issue 6798: an unexpected exception gives exit 2 and the summary line, never its message, and no diagnostics."""
    case, ws, registry = _prepare(CASES / "clean-items", tmp_path)

    def boom(*_a, **_k):
        raise RuntimeError("message that must not reach standard output")

    monkeypatch.setattr(v, "load_schema", boom)
    code, out = _invoke(registry, _argv(case, ws))
    assert code == 2 and out.count("\n") == 1
    summary = json.loads(out)
    assert summary["internal_error"] == "RuntimeError" and summary["exit"] == 2
    assert "must not" not in out
    assert not (ws / "diagnostics.tsv").exists()


def test_the_temp_file_is_never_opened_through_a_symlink(tmp_path: Path, monkeypatch):
    """Issue 6783: a symlink planted at the temp file's name is refused, and nothing is written where it points."""
    case, ws, registry = _prepare(CASES / "clean-items", tmp_path)
    monkeypatch.setattr(v.os, "urandom", lambda n: bytes(n))
    planted = ws / (".v2diag-" + "00" * 8 + ".tmp")
    outside = tmp_path / "outside.txt"
    planted.symlink_to(outside)
    assert _codes(registry, _argv(case, ws)) == (2, {"E_OUTPUT": 1})
    assert not outside.exists() and planted.is_symlink()


def test_manifest_rows_are_read_once(tmp_path: Path, monkeypatch):
    """Issue 6785: each row file is read once, and the bytes hashed are the bytes verified."""
    case, ws, registry, _mpath, text = _manifest_case(tmp_path)
    rows = [r["file"] for r in json.loads(text)["files"]]
    calls: Counter = Counter()
    real = v.read_regular

    def counting(workspace, rel, *a, **k):
        calls[rel] += 1
        return real(workspace, rel, *a, **k)

    monkeypatch.setattr(v, "read_regular", counting)
    assert _codes(registry, _argv(case, ws)) == (0, {})
    assert rows and all(calls[r] == 1 for r in rows), calls
