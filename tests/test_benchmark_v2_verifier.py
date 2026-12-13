"""Tests for the benchmark v2 verifier (scripts/adhoc/verify_benchmark_v2_20261211.py).

Two kinds of test live here:
  - mechanics the lead owns, each checked against an outside reference or the filesystem: the registry against
    the spec's pin table, the schema walker against LinkML's SchemaView, DOI normalization against v1's
    function, duplicate-key detection against ruamel.yaml, the workspace boundary, the process's standard
    output and the counts-only summary;
  - the fixture cases under tests/fixtures/benchmark_v2/cases/, whose cases and expected answers were chosen
    by a fresh session blind to target outputs (spec section 5). A disagreement between a case and the
    verifier is fixed in the verifier or filed as a finding; an expected answer is never edited.
Serves: benchmark v2 step 2, the verifier PR (#6781; review issues #6782-#6826); follow-up issues 6808, 6834, 6871,
6882. Date: 2026-12-11; revised 2026-12-12.
"""

from __future__ import annotations

import ast
import contextlib
import dataclasses
import errno
import hashlib
import importlib.util
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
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


def test_registry_schema_version_is_the_spec_release():
    """Issue 6868: the registry's schema version is the release the spec names, checked on every checkout; the test
    below adds the schema file's own version where this checkout still holds the pinned bytes (issue 6866)."""
    m = re.search(r"^- \*\*Schema:\*\* release (\d+(?:\.\d+)+)\.", SPEC.read_text(encoding="utf-8"), re.M)
    assert m, "the spec names no schema release"
    assert m.group(1) == v.REGISTRY.schema_version


def test_registry_schema_version_is_the_pinned_schemas_own():
    """Issue 6866: the interface states no rule tying a schema's version field to the registry, so the verifier no
    longer checks it at run time. The real registry is checked here instead, on the pinned schema bytes."""
    raw = SCHEMA.read_bytes()
    if hashlib.sha256(raw).hexdigest() != v.REGISTRY.schema.sha256:
        pytest.skip("this checkout's merged schema is not the pinned bytes")
    assert str(yaml.safe_load(raw)["version"]) == v.REGISTRY.schema_version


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
# Count test only: where YAML 1.1 (PyYAML, the verifier's loader) and YAML 1.2 (ruamel) read keys differently,
# and keys whose identity matters (issue 6826).
COUNT_ONLY_SNIPPETS = {
    "yes and true": "m: {yes: a, true: b}\n",
    "octal and decimal": "m: {010: a, 8: b}\n",
    "value-tagged key": "m: {!!value amber: 1, amber: 2}\n",
    "two nan keys": "m: {.nan: 1, .nan: 2}\n",
}
MERGE_TAG = "tag:yaml.org,2002:merge"


def _reference_duplicate_count(text: str) -> int:
    """Duplicates counted on PyYAML's own node graph, apart from the verifier's loader (issue 6797): in each
    mapping node, every merge key after the first, and every stated key that is, as the Python value SafeLoader
    builds, an earlier stated key of the same node (list membership: identity, then equality; issue 6826)."""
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
                    # SafeLoader reads a value-tagged key as its own text.
                    key = k.value if k.tag == "tag:yaml.org,2002:value" else loader.construct_object(k, deep=True)
                    count += key in keys
                    keys.append(key)
                count += max(0, merges - 1)
            elif isinstance(node, yaml.SequenceNode):
                todo.extend(node.value)
        return count
    finally:
        loader.dispose()


@pytest.mark.parametrize("name", sorted({**YAML_SNIPPETS, **COUNT_ONLY_SNIPPETS}))
def test_duplicate_key_count_matches_a_node_reference(name: str):
    """Issue 6797: how many duplicates, not only whether, against the reference above."""
    text = {**YAML_SNIPPETS, **COUNT_ONLY_SNIPPETS}[name]
    _, dups = v.load_yaml(text.encode("utf-8"))
    assert len(dups) == _reference_duplicate_count(text)


def test_the_node_reference_counts_repeated_merges():
    """Positive controls for the reference: three merge keys are two duplicates; PyYAML itself keeps one key
    where the reference counts one duplicate (issue 6826)."""
    assert _reference_duplicate_count(YAML_SNIPPETS["three merge keys"]) == 2
    for name in ("value-tagged key", "two nan keys"):
        assert len(yaml.safe_load(COUNT_ONLY_SNIPPETS[name])["m"]) == 1
        assert _reference_duplicate_count(COUNT_ONLY_SNIPPETS[name]) == 1


PARSE_FAILURES = {
    "tagged bool after a bare = key": "zz_extra: {=: !!bool maybe}\n",
    "tagged bool": "zz_extra: !!bool maybe\n",
    "deep nesting": "zz_extra: " + "[" * 3000 + "]" * 3000 + "\n",
}


@pytest.mark.parametrize("name", sorted(PARSE_FAILURES))
def test_whatever_pyyaml_cannot_load_is_a_parse_error(name: str, tmp_path: Path):
    """Issue 6822: where PyYAML itself fails to load the text, the verifier reports E_PARSE, never an internal error."""
    snippet = PARSE_FAILURES[name]
    with pytest.raises(Exception):
        yaml.safe_load(snippet)  # the outside reference: PyYAML's own loader fails here
    case, ws, registry = _prepare(CASES / "clean-items", tmp_path)
    p = ws / case["items"]
    assert p.read_bytes().endswith(b"\n")
    p.write_bytes(p.read_bytes() + snippet.encode("utf-8"))
    code, out = _invoke(registry, _argv(case, ws))
    summary = json.loads(out)
    assert "internal_error" not in summary
    assert code == 2 and summary["findings_by_code"].get("E_PARSE") == 1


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
    # Read a pin's file only at a plain relative path, so setup never reads outside the copy (issue 6820). Any other
    # path can be pinned only explicitly: "auto" there would pin bytes the harness never read (issue 6833).
    # Section 1's path rule: no leading "/", no backslash or NUL, no empty, "." or ".." part (issue 6883).
    plain = (
        isinstance(path, str)
        and bool(path)
        and "\\" not in path
        and "\x00" not in path
        and all(p not in ("", ".", "..") for p in path.split("/"))
    )
    if not plain and "auto" in (d.get("sha256", "auto"), d.get("bytes", "auto")):
        pytest.fail(f"pin path {path!r} is not a plain relative path, so it cannot be pinned automatically")
    raw = (ws / path).read_bytes() if plain and (ws / path).is_file() else b""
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


@contextlib.contextmanager
def _all_stdout():
    """Everything written to standard output while open, through sys.stdout, the interpreter's original stream or
    file descriptor 1 (issue 6875)."""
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


def _invoke(registry, argv: list[str]):
    """Run the verifier on its normal output path and return everything it wrote to standard output, by any route
    (issue 6875)."""
    with _all_stdout() as got:
        code = v.main(argv, registry=registry)
    return code, got["text"]


def _tree(ws: Path) -> dict[str, bytes]:
    """Every file in the workspace and its bytes (a symlink as its target text)."""
    return {
        p.relative_to(ws).as_posix(): (os.readlink(p).encode() if p.is_symlink() else p.read_bytes())
        for p in ws.rglob("*")
        if p.is_symlink() or p.is_file()
    }


def _run_case(case_dir: Path, tmp_path: Path):
    case, ws, registry = _prepare(case_dir, tmp_path)
    tree = _tree(ws)
    before = tree.get("diagnostics.tsv")
    code, out = _invoke(registry, _argv(case, ws))
    after = (ws / "diagnostics.tsv").read_bytes() if (ws / "diagnostics.tsv").exists() else None
    # Nothing in the workspace but the diagnostics file may change, appear or go (issue 6875).
    others = {k: b for k, b in _tree(ws).items() if k != "diagnostics.tsv"}
    assert others == {k: b for k, b in tree.items() if k != "diagnostics.tsv"}, "a workspace file other than the diagnostics file changed"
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
    one_line = out.count("\n") == 1 and out.endswith("\n")  # never echoed: it might hold item text (issue 6875)
    assert one_line, "standard output is not exactly one line"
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
        # On a clean run every count is fixed by the files themselves; compared as JSON, so true is not 1 (issue 6799).
        assert json.dumps(summary["projects"], sort_keys=True) == json.dumps(_expected_counts(case, ws), sort_keys=True)


@pytest.mark.parametrize("case_dir", _cases(), ids=lambda p: p.name)
def test_fixture_summary_carries_counts_only(case_dir: Path, tmp_path: Path):
    """Standard output is one JSON line whose keys come from a fixed vocabulary and whose leaves are numbers."""
    case, _ws, code, out, _before, _after = _run_case(case_dir, tmp_path)
    one_line = out.count("\n") == 1 and out.endswith("\n")  # the whole capture, never echoed (issue 6875)
    assert one_line, "standard output is not exactly one line"
    summary = json.loads(out)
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
            # Counts are ints, never booleans; the one boolean is the usage-error flag (issue 6799).
            assert (
                (path == ["verifier"] and node == "benchmark_v2")
                or (path == ["usage_error"] and node is True)
                or (type(node) is int)
            ), (path, node)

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
    """Control for the test above: a destination holding an earlier run's diagnostics is replaced, here by the
    empty diagnostics of a clean run (issue 6819)."""
    case, ws, registry = _prepare(CASES / "clean-items", tmp_path)
    p = ws / case["items"]
    clean = p.read_bytes()
    assert clean.endswith(b"\n")
    p.write_bytes(clean + b"zz_extra: 1\n")
    first = _codes(registry, _argv(case, ws))
    assert first[0] == 1 and (ws / "diagnostics.tsv").stat().st_size > 0
    p.write_bytes(clean)
    assert _codes(registry, _argv(case, ws)) == (0, {})
    assert (ws / "diagnostics.tsv").read_bytes() == b""


def test_diagnostics_fields_are_escaped(tmp_path: Path):
    """Issue 6792: a key holding a tab, CR, LF and a Unicode line separator still gives one three-field row per finding."""
    case, ws, registry = _prepare(CASES / "clean-items", tmp_path)
    path = ws / case["items"]
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    odd = "odd" + "\t" + "key" + "\r" + "x" + "\n" + "y" + chr(0x2028) + "z" + "\\" + "end"
    data[odd] = 1
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    (loaded,) = [k for k in yaml.safe_load(path.read_text(encoding="utf-8")) if isinstance(k, str) and k.startswith("odd")]
    code, out = _invoke(registry, _argv(case, ws))
    summary = json.loads(out)
    assert code == 1 and summary["findings"] >= 1
    text = (ws / "diagnostics.tsv").read_text(encoding="utf-8")
    assert "\r" not in text and chr(0x2028) not in text
    rows = text[:-1].split("\n")
    assert len(rows) == summary["findings"]
    assert all(len(row.split("\t")) == 3 for row in rows)
    # Round trip through Python's unicode_escape codec, the outside reference for the escapes (issue 6819).
    decoded = [field.encode("ascii").decode("unicode_escape") for row in rows for field in row.split("\t") if "odd" in field]
    assert any(loaded in d for d in decoded), decoded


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
    code, got = _codes(registry, _argv(case, ws))
    assert code == 1 and got.get("E_MANIFEST_PATH") == 1, (code, sorted(got))  # sections 5 and 6 (issue 6884)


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


def test_the_diagnostics_test_accepts_exactly_what_the_verifier_writes():
    """Issue 6821: every line tsv_field can produce is accepted; a raw control character or line separator inside a
    field, or a missing final newline, is not."""
    for s in ["plain", "tab\there", "cr\rx", "nul\x00", "sep" + chr(0x2028), "back\\slash", "caf" + chr(0xE9)]:
        assert v.diagnostics_shaped(f"E_INPUT\t{v.tsv_field(s)}\tm\n".encode()), s
    for raw in ["E_INPUT\tloc\tmsg\rorphan\n", "E_INPUT\tl" + chr(0x2028) + "\tm\n", "E_INPUT\tl\x00\tm\n", "E_INPUT\tloc\tmsg"]:
        assert not v.diagnostics_shaped(raw.encode()), repr(raw)


def test_every_code_can_be_replaced_by_a_later_run():
    """Issue 6784: an existing destination is replaced only when it is a diagnostics file; every code qualifies."""
    for c in v.ALL_CODES:
        assert v.diagnostics_shaped(f"{c}\tlocator\tmessage\n".encode()), c
    assert not v.diagnostics_shaped(b"items: []\n")  # positive control


def test_a_stale_schema_copy_does_not_expose_a_row_file(tmp_path: Path):
    """Issue 6784, first route the re-checks found: the schema copy fails its pin. The destination is a file a
    manifest row names, so the row-name check refuses it before the run; the empty-row tests below reach the same
    refusal with a file that would also pass the content check (issue 6833)."""
    case, ws, registry, _mpath, text = _manifest_case(tmp_path)
    schema = ws / registry.schema.path
    schema.write_bytes(schema.read_bytes() + b"# stale\n")
    row = json.loads(text)["files"][0]["file"]
    before = (ws / row).read_bytes()
    assert _codes(registry, _argv(case, ws, diagnostics=row)) == (2, {"E_OUTPUT": 1})
    assert (ws / row).read_bytes() == before


def test_a_dotted_row_spelling_does_not_expose_the_row_file(tmp_path: Path):
    """Issue 6784, second route: the manifest spells a row ./name, the destination is the plain name. The row-name
    check compares the spellings after normalization and refuses it (issue 6833)."""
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
    """Issue 6785: each row file is read once, and the very bytes object read is the one hashed and the one the YAML
    loader gets, decoded to the text it parses, so nothing can change or re-read them between the hash and the parse
    (issues 6819, 6833, 6868)."""
    case, ws, registry, _mpath, text = _manifest_case(tmp_path)
    rows = [r["file"] for r in json.loads(text)["files"]]
    calls: Counter = Counter()
    read: dict = {}
    hashed: list = []
    loaded: list = []
    streams: list = []
    real_read, real_load, real_init = v.read_regular, v.load_yaml, v._DupKeyLoader.__init__

    def counting(workspace, rel, *a, **k):
        got = real_read(workspace, rel, *a, **k)
        calls[rel] += 1
        if not isinstance(got, str):
            read[rel] = got[0]
        return got

    class Recording:
        def __getattr__(self, name):
            return getattr(hashlib, name)

        def sha256(self, data=b"", *a, **k):
            hashed.append(data)
            return hashlib.sha256(data, *a, **k)

    def load_recording(raw, *a, **k):
        loaded.append(raw)
        return real_load(raw, *a, **k)

    def loading(self, stream, *a, **k):
        streams.append(stream)
        real_init(self, stream, *a, **k)

    monkeypatch.setattr(v, "read_regular", counting)
    monkeypatch.setattr(v, "hashlib", Recording())
    monkeypatch.setattr(v, "load_yaml", load_recording)
    monkeypatch.setattr(v._DupKeyLoader, "__init__", loading)
    assert _codes(registry, _argv(case, ws)) == (0, {})
    assert rows and all(calls[r] == 1 for r in rows), calls
    assert all(any(h is read[r] for h in hashed) for r in rows)
    assert all(any(x is read[r] for x in loaded) for r in rows)
    assert all(read[r].decode("utf-8") in streams for r in rows)


def _empty_row(ws: Path, mpath: Path, text: str, spell=None, nested: bool = False) -> str:
    """Make the manifest's first row an empty file, pinned as such, optionally moved one directory down and spelled
    another way."""
    m = json.loads(text)
    row = m["files"][0]
    rel = row["file"]
    if nested:
        rel = "keys/" + rel.rsplit("/", 1)[-1]
        (ws / "keys").mkdir(exist_ok=True)
        row["file"] = rel
    (ws / rel).write_bytes(b"")
    row["bytes"], row["sha256"] = 0, hashlib.sha256(b"").hexdigest()
    if spell:
        row["file"] = spell(rel)
    mpath.write_text(json.dumps(m), encoding="utf-8")
    return rel


def test_an_empty_row_file_is_protected_when_the_run_stops_early(tmp_path: Path):
    """Issue 6784: an empty row file passes the content check, so only the row names read before the authority
    checks protect it when a stale schema copy stops the run."""
    case, ws, registry, mpath, text = _manifest_case(tmp_path)
    rel = _empty_row(ws, mpath, text)
    schema = ws / registry.schema.path
    schema.write_bytes(schema.read_bytes() + b"# stale\n")
    assert _codes(registry, _argv(case, ws, diagnostics=rel)) == (2, {"E_OUTPUT": 1})
    assert (ws / rel).read_bytes() == b""


@pytest.mark.parametrize(
    "spell,nested",
    [(lambda r: "./" + r, False), (lambda r: "x/../" + r, False), (lambda r: r.replace("/", "//", 1), True)],
    ids=["dot", "dotdot", "slashes"],
)
def test_an_empty_row_file_is_protected_whatever_its_spelling(tmp_path: Path, spell, nested):
    """Issue 6784: a row spelled another way is refused as a row, but its file is still never the destination. The
    repeated-slash spelling needs a row one directory down (issue 6833)."""
    case, ws, registry, mpath, text = _manifest_case(tmp_path)
    rel = _empty_row(ws, mpath, text, spell, nested)
    assert "/" not in rel or nested
    assert _codes(registry, _argv(case, ws, diagnostics=rel)) == (2, {"E_OUTPUT": 1})
    assert (ws / rel).read_bytes() == b""


def test_a_failed_close_is_a_failed_read(tmp_path: Path, monkeypatch):
    """Issue 6798: a close that fails after a complete read is not a clean verification. Only the items file's close
    fails, once, so the run reaches it and reports exactly that file (issue 6833)."""
    case, ws, registry = _prepare(CASES / "clean-items", tmp_path)
    real_open, real_close = os.open, os.close
    items_fds: set = set()

    def tracking_open(path, flags, *a, **k):
        fd = real_open(path, flags, *a, **k)
        if os.fspath(path).endswith("/" + case["items"]):
            items_fds.add(fd)
        return fd

    def failing_close(fd):
        real_close(fd)
        if fd in items_fds:
            items_fds.discard(fd)
            raise OSError(errno.EIO, "injected")

    monkeypatch.setattr(v.os, "open", tracking_open)
    monkeypatch.setattr(v.os, "close", failing_close)
    code, out = _invoke(registry, _argv(case, ws))
    monkeypatch.undo()
    summary = json.loads(out)
    assert code == 2 and "internal_error" not in summary and summary["findings_by_code"] == {"E_INPUT": 1}
    rows = (ws / "diagnostics.tsv").read_text(encoding="utf-8").splitlines()
    assert len(rows) == 1 and rows[0].startswith("E_INPUT\t" + case["project"] + ":items\t")


def test_an_unexpected_read_error_still_closes_the_file(tmp_path: Path, monkeypatch):
    """Issue 6835: an exception that is not an OSError while reading an input still closes its descriptor."""
    case, ws, registry = _prepare(CASES / "clean-items", tmp_path)
    real_open, real_read, real_close = os.open, os.read, os.close
    live: dict = {}

    inside = os.path.realpath(ws) + os.sep

    def tracking_open(path, flags, *a, **k):
        # Only the verifier's reads in the workspace: the harness's own capture file opens through os.open too.
        fd = real_open(path, flags, *a, **k)
        if os.path.realpath(os.fspath(path)).startswith(inside):
            live[fd] = os.fspath(path)
        return fd

    def failing_read(fd, n):
        if live.get(fd, "").endswith("/" + case["items"]):
            raise MemoryError
        return real_read(fd, n)

    def tracking_close(fd):
        live.pop(fd, None)
        return real_close(fd)

    monkeypatch.setattr(v.os, "open", tracking_open)
    monkeypatch.setattr(v.os, "read", failing_read)
    monkeypatch.setattr(v.os, "close", tracking_close)
    code, out = _invoke(registry, _argv(case, ws))
    monkeypatch.undo()
    leaked = dict(live)
    for fd in leaked:
        os.close(fd)
    assert code == 2 and json.loads(out)["internal_error"] == "MemoryError"
    assert not leaked, leaked


def test_an_unexpected_write_error_leaves_no_temp_file(tmp_path: Path, monkeypatch):
    """Issue 6835: an exception that is not an OSError while publishing still removes the temp file."""
    case, ws, registry = _prepare(CASES / "clean-items", tmp_path)

    def failing(_src, _dst):
        raise RuntimeError("injected")

    monkeypatch.setattr(v.os, "replace", failing)
    code, out = _invoke(registry, _argv(case, ws))
    monkeypatch.undo()
    assert code == 2 and json.loads(out)["internal_error"] == "RuntimeError"
    assert not [p for p in ws.iterdir() if "v2diag" in p.name]
    assert not (ws / "diagnostics.tsv").exists()


LONG_INT = "0x" + "f" * 4000  # 16,000 bits: more than the 4,300 decimal digits Python will write as text
SHORT_INT = "0x1f"
# Keys use YAML's explicit form ("? key" then ": value"): an implicit key is limited to 1,024 characters.
OVERLONG_PLACES = {
    "top_key": ("items.yaml", None, "? {t}\n: 1\n"),
    "duplicate_key": ("items.yaml", None, "? {t}\n: 1\n? {t}\n: 2\n"),
    "item_key": ("items.yaml", "  origin: source_first\n", "  origin: source_first\n  ? {t}\n  : 1\n"),
    "trap_key": ("items.yaml", "  origin: source_first\n", "  origin: source_first\n  trap_spec:\n    forbid_route_only_distribution_format: true\n    ? {t}\n    : 1\n"),
    "trap_path": ("items.yaml", "  origin: source_first\n", "  origin: source_first\n  trap_spec:\n    forbid_slot_values:\n      ? {t}\n      :\n      - x\n"),
    "lines": ("items.yaml", "    - 5\n    quote:", "    - {t}\n    quote:"),
    "sweep_key": ("sweep.yaml", None, "? {t}\n: 1\n"),
}


@pytest.mark.parametrize("where", sorted(OVERLONG_PLACES))
def test_an_overlong_integer_is_reported_like_a_short_one(tmp_path: Path, where: str):
    """Issue 6832: wherever a finding names a loaded key or value, an integer too long to write as text gets the same
    codes as a short one in the same place, never an internal error."""
    name, anchor, insert = OVERLONG_PLACES[where]
    results = []
    for n, token in enumerate((SHORT_INT, LONG_INT)):
        case, ws, registry = _prepare(CASES / "clean-items", tmp_path / str(n))
        target = ws / name
        text = target.read_text(encoding="utf-8")
        new = text + insert.format(t=token) if anchor is None else text.replace(anchor, insert.format(t=token), 1)
        assert new != text
        target.write_text(new, encoding="utf-8")
        code, out = _invoke(registry, _argv(case, ws))
        summary = json.loads(out)
        assert "internal_error" not in summary, (where, token[:6])
        results.append((code, summary["findings_by_code"]))
    assert results[0] == results[1] and results[0][0] == 1, results


def test_the_harness_sees_every_write_to_standard_output(tmp_path: Path, monkeypatch):
    """Issue 6875: the harness reads standard output itself, so text a verifier writes there by any route (print,
    the interpreter's original stream, the file descriptor) reaches the one-line checks above."""
    case, ws, registry = _prepare(CASES / "clean-items", tmp_path)
    real = v._main

    def noisy(argv, registry, out):
        print("MARKER-6875-print")
        assert sys.__stdout__ is not None
        sys.__stdout__.write("MARKER-6875-dunder\n")
        os.write(1, b"MARKER-6875-fd\n")
        return real(argv, registry, out)

    monkeypatch.setattr(v, "_main", noisy)
    code, out = _invoke(registry, _argv(case, ws))
    lines = out.splitlines()
    assert code == 0
    assert sorted(x for x in lines if x.startswith("MARKER-6875")) == ["MARKER-6875-dunder", "MARKER-6875-fd", "MARKER-6875-print"]
    assert sum(1 for x in lines if x.startswith("{")) == 1


@pytest.mark.parametrize("limit", [None, 640, 5000, 0], ids=["default", "lowered", "raised", "unlimited"])
@pytest.mark.parametrize("digits", [4300, 4301])
@pytest.mark.parametrize("kind", ["yaml", "json"])
def test_the_decimal_integer_bound_ignores_the_interpreter_limit(tmp_path: Path, kind: str, digits: int, limit):
    """Issue 6874: a decimal integer of 4,300 digits loads and one of 4,301 is E_PARSE (exit 2), whatever integer-
    string limit the interpreter runs with; the caller's limit is restored afterwards."""
    token = "9" * digits
    if kind == "yaml":
        case, ws, registry = _prepare(CASES / "clean-items", tmp_path)
        p = ws / case["items"]
        p.write_text(p.read_text(encoding="utf-8") + f"? {token}\n: 1\n", encoding="utf-8")
        loaded = (1, {"E_TOP_KEY": 1})
    else:
        case, ws, registry, mpath, text = _manifest_case(tmp_path)
        new, n = re.subn(r'"item_count":\s*\d+', f'"item_count": {token}', text, count=1)
        assert n == 1
        mpath.write_text(new, encoding="utf-8")
        loaded = (1, {"E_MANIFEST_COUNT": 1})
    before = sys.get_int_max_str_digits()
    try:
        if limit is not None:
            sys.set_int_max_str_digits(limit)
        caller = sys.get_int_max_str_digits()
        got = _codes(registry, _argv(case, ws))
        after = sys.get_int_max_str_digits()
    finally:
        sys.set_int_max_str_digits(before)
    assert after == caller
    assert got == ((2, {"E_PARSE": 1}) if digits > 4300 else loaded)


@pytest.mark.parametrize("how", ["repeated_file", "repeated_files"])
def test_a_repeated_manifest_member_still_protects_its_row_file(tmp_path: Path, how: str):
    """Issue 6876: a file named only in an earlier occurrence of a repeated JSON member (a row's file, or the whole
    files array) is still protected from the diagnostics write: E_OUTPUT, exit 2, the file left as it was."""
    case, ws, registry, mpath, text = _manifest_case(tmp_path)
    (ws / "named.tsv").write_bytes(b"")
    if how == "repeated_file":
        new = text.replace('"file":', '"file": "named.tsv", "file":', 1)
    else:
        assert text.lstrip().startswith("{")
        new = text.replace("{", '{"files": [{"file": "named.tsv"}], ', 1)
    assert new != text
    mpath.write_text(new, encoding="utf-8")
    code, got = _codes(registry, _argv(case, ws, diagnostics="named.tsv"))
    assert (code, got) == (2, {"E_OUTPUT": 1})
    assert (ws / "named.tsv").read_bytes() == b""


def test_a_quote_that_does_not_match_is_still_counted(tmp_path: Path):
    """Issue 6878: quotes_checked counts every comparison made, so changing only a quote's text, so that it no
    longer matches, leaves the count as it was on the clean run."""
    counts = []
    for n, changed in enumerate((False, True)):
        case, ws, registry = _prepare(CASES / "clean-items", tmp_path / str(n))
        if changed:
            p = ws / case["items"]
            text = p.read_text(encoding="utf-8")
            new, k = re.subn(r'(?m)^(\s*quote:) .*$', r'\1 "ZZZ text that is not in the bundle"', text, count=1)
            assert k == 1
            p.write_text(new, encoding="utf-8")
        code, out = _invoke(registry, _argv(case, ws))
        summary = json.loads(out)
        counts.append((code, summary["findings_by_code"], summary["projects"][case["project"]]["quotes_checked"]))
    (clean_code, clean_codes, clean_n), (code, codes, n) = counts
    assert (clean_code, clean_codes) == (0, {}) and clean_n >= 1
    assert (code, codes) == (1, {"E_QUOTE_NOT_VERBATIM": 1})
    assert n == clean_n


@pytest.mark.parametrize("mode", ["manifest_row", "items_input"])
def test_a_spelling_through_the_given_workspace_path_is_matched(tmp_path: Path, mode: str):
    """Issue 6880: when --workspace is spelled through a symlink, an absolute spelling under that given path names
    the same file as the resolved one, so it is still matched to the destination: E_OUTPUT, exit 2, the file left
    as it was."""
    link = tmp_path / "link"
    spelled = f"{link}/named.tsv"
    if mode == "manifest_row":
        case, ws, registry, mpath, text = _manifest_case(tmp_path)
        m = json.loads(text)
        m["files"][0]["file"] = spelled
        mpath.write_text(json.dumps(m), encoding="utf-8")
    else:
        case, ws, registry = _prepare(CASES / "clean-items", tmp_path)
    link.symlink_to(ws, target_is_directory=True)
    (ws / "named.tsv").write_bytes(b"")
    argv = _argv(case, ws, diagnostics="named.tsv")
    argv[argv.index("--workspace") + 1] = str(link)
    if mode == "items_input":
        argv[argv.index("--items") + 1] = spelled
    assert _codes(registry, argv) == (2, {"E_OUTPUT": 1})
    assert (ws / "named.tsv").read_bytes() == b""


@pytest.mark.parametrize("extra", [["--split-manifest", ""], ["--project", ""]], ids=["empty_manifest", "empty_project"])
def test_an_empty_option_value_counts_as_given(tmp_path: Path, extra: list[str]):
    """Issue 6881: an option given with an empty value is given, so adding --split-manifest "" to an items run
    mixes the modes (a usage error, exit 2), and an empty --project is refused as an input (E_INPUT, exit 2)."""
    case, ws, registry = _prepare(CASES / "clean-items", tmp_path)
    argv = _argv(case, ws)
    if extra[0] in argv:
        argv[argv.index(extra[0]) + 1] = extra[1]
    else:
        argv += extra
    code, out = _invoke(registry, argv)
    summary = json.loads(out)
    if extra[0] == "--split-manifest":
        assert (code, summary.get("usage_error"), summary["findings_by_code"]) == (2, True, {})
    else:
        assert (code, summary["findings_by_code"]) == (2, {"E_INPUT": 1})


@pytest.mark.parametrize("path", ["sub//x.yaml", "a\\b.yaml", "a\x00b.yaml", "/abs.yaml", "./x.yaml"])
def test_the_harness_refuses_to_auto_pin_a_path_outside_the_rule(tmp_path: Path, path: str):
    """Issue 6883: the fixture helper pins automatically only a path that follows section 1's rule."""
    with pytest.raises(pytest.fail.Exception):
        _pin(tmp_path, {"path": path, "sha256": "auto", "bytes": "auto"})


def _with_authority(tmp_path: Path, which: str, text: str):
    """clean-items with its schema or chunk manifest replaced by text, pinned to the new bytes."""
    case, ws, registry = _prepare(CASES / "clean-items", tmp_path)
    project = case["project"]
    old = registry.schema if which == "schema" else registry.projects[project].chunk_manifest
    raw = text.encode("utf-8")
    (ws / old.path).write_bytes(raw)
    new = v.Pin(old.path, hashlib.sha256(raw).hexdigest(), len(raw))
    if which == "schema":
        return case, ws, dataclasses.replace(registry, schema=new)
    projects = dict(registry.projects)
    projects[project] = dataclasses.replace(projects[project], chunk_manifest=new)
    return case, ws, dataclasses.replace(registry, projects=projects)


_UNLOADABLE = {
    "bool_maybe": "x: !!bool maybe\n",
    "deep_nesting": "[" * 3000 + "\n",
    "long_integer": "x: " + "9" * 4500 + "\n",
}
_MISSHAPEN_SCHEMA = {
    "classes_list": "classes: [Dataset]\n",
    "class_not_mapping": "classes:\n  Dataset: oops\n",
    "slots_list": "classes:\n  Dataset: {}\nslots: [foo]\n",
    "enums_list": "classes:\n  Dataset: {}\nenums: [foo]\n",
    "class_slots_mapping": "classes:\n  Dataset:\n    slots: {foo: 1}\n",
    "long_hex_range": "classes:\n  Dataset:\n    attributes:\n      distribution_formats:\n        range: 0x"
    + "f" * 4000
    + "\n        multivalued: true\n",
}
# The reason each is refused with, pinned so a finding at another place or for another cause fails (issue 6891).
_MISSHAPEN_REASON = {
    "classes_list": "schema defines no Dataset class",
    "class_not_mapping": "schema shape: a class is not a mapping",
    "slots_list": "schema shape: slots is not a mapping of names",
    "enums_list": "schema shape: enums is not a mapping of names",
    "class_slots_mapping": "schema shape: a class's is_a, mixins or slots is not a name or a list of names",
    "long_hex_range": "schema shape: a range in an entry of a class's attributes is not a name",
}


@pytest.mark.parametrize(
    "which,text",
    [("schema", t) for t in _UNLOADABLE.values()]
    + [("chunk_manifest", t) for t in _UNLOADABLE.values()]
    + [("schema", t) for t in _MISSHAPEN_SCHEMA.values()],
    ids=[f"schema-{k}" for k in _UNLOADABLE]
    + [f"chunk_manifest-{k}" for k in _UNLOADABLE]
    + [f"schema-{k}" for k in _MISSHAPEN_SCHEMA],
)
def test_a_malformed_pinned_authority_is_inconsistent(tmp_path: Path, which: str, text: str):
    """Issue 6882: a pinned authority that does not load, or a schema whose sections or entries do not have the
    shape of a LinkML schema, is E_AUTH_INCONSISTENT with a diagnostics file when it loads, never an internal error.
    A range that is a very long integer is not a name, so it is refused at load too (issue 6891)."""
    case, ws, registry = _with_authority(tmp_path, which, text)
    code, out = _invoke(registry, _argv(case, ws))
    summary = json.loads(out)
    assert "internal_error" not in summary
    assert code == 2 and summary["findings_by_code"].get("E_AUTH_INCONSISTENT") == 1, (code, sorted(summary["findings_by_code"]))
    rows = [r.split("\t") for r in (ws / "diagnostics.tsv").read_text(encoding="utf-8").splitlines()]
    [row] = [r for r in rows if r[0] == "E_AUTH_INCONSISTENT"]
    # Reported when the authority loads, with its locator and reason, not later during the item checks (issues
    # 6882, 6891).
    misshapen = {t: k for k, t in _MISSHAPEN_SCHEMA.items()}
    if which == "schema":
        want = _MISSHAPEN_REASON[misshapen[text]] if text in misshapen else "schema does not parse"
        assert (row[1], row[2]) == ("schema", want), row[1:3]
    else:
        assert (row[1], row[2]) == (f"{case['project']}:chunk_manifest", "chunk manifest does not parse"), row[1:3]


# A small schema that has every key the walker reads, for the shape matrix below (issues 6887, 6889, 6890, 6891).
_WALKER_SCHEMA = {
    "default_range": "string",
    "classes": {
        "Dataset": {
            "is_a": "Base",
            "mixins": ["Mix"],
            "slots": ["distribution_formats"],
            "attributes": {"title": {"range": "string"}},
            "slot_usage": {"distribution_formats": {"multivalued": True}},
        },
        "Base": None,
        "Mix": {},
        "DistributionFormat": {"attributes": {"format": {"range": "string"}}},
    },
    "slots": {
        "distribution_formats": {"is_a": "base_slot", "mixins": ["mix_slot"], "range": "DistributionFormat"},
        "base_slot": {"multivalued": True},
        "mix_slot": None,
    },
    "enums": {"E1": {}},
    "types": {"string": {}},
}
_LONG_HEX = "0x" + "f" * 4000


def _walker_schema_text(path: tuple, value) -> str:
    doc = json.loads(json.dumps(_WALKER_SCHEMA))
    node = doc
    for key in path[:-1]:
        node = node[key]
    node[path[-1]] = "LONG_HEX_PLACEHOLDER" if value == _LONG_HEX else value
    return yaml.safe_dump(doc, sort_keys=False).replace("LONG_HEX_PLACEHOLDER", _LONG_HEX)


def _walker_codes(tmp_path: Path, text: str):
    case, ws, registry = _with_authority(tmp_path, "schema", text)
    code, out = _invoke(registry, _argv(case, ws))
    return code, json.loads(out)


def test_the_walker_schema_is_consistent(tmp_path: Path):
    """The positive control for the shape matrix: the unmutated small schema verifies clean (issue 6900)."""
    code, summary = _walker_codes(tmp_path, yaml.safe_dump(_WALKER_SCHEMA, sort_keys=False))
    assert "internal_error" not in summary and (code, summary["findings_by_code"]) == (0, {}), (code, summary)


_CLASS_NAMES = "a class's is_a, mixins or slots is not a name or a list of names"
_SLOT_NAMES = "a slot's is_a or mixins is not a name or a list of names"
_ATTR = "an entry of a class's attributes"
_USAGE = "an entry of a class's slot_usage"

# (where, wrong value, the reason after "schema shape: ") for each value the walker reads.
_SHAPE_MATRIX = [
    (("classes", "Dataset", "is_a"), 7, _CLASS_NAMES),
    (("classes", "Dataset", "is_a"), ["Base"], _CLASS_NAMES),
    (("classes", "Dataset", "is_a"), "", _CLASS_NAMES),
    (("classes", "Dataset", "mixins"), "Mix", _CLASS_NAMES),
    (("classes", "Dataset", "mixins"), [1], _CLASS_NAMES),
    (("classes", "Dataset", "mixins"), [""], _CLASS_NAMES),
    (("classes", "Dataset", "slots"), "distribution_formats", _CLASS_NAMES),
    (("classes", "Dataset", "slots"), {"distribution_formats": 1}, _CLASS_NAMES),
    (("classes", "Dataset", "attributes"), [], "a class's attributes is not a mapping of names"),
    (("classes", "Dataset", "attributes"), "", "a class's attributes is not a mapping of names"),
    (("classes", "Dataset", "attributes"), {1: {"range": "string"}}, "a class's attributes is not a mapping of names"),
    (("classes", "Dataset", "attributes", "title"), "oops", f"{_ATTR} is not a mapping"),
    (("classes", "Dataset", "attributes", "title"), ["x"], f"{_ATTR} is not a mapping"),
    (("classes", "Dataset", "attributes", "title", "range"), 5, f"a range in {_ATTR} is not a name"),
    (("classes", "Dataset", "attributes", "title", "range"), ["string"], f"a range in {_ATTR} is not a name"),
    (("classes", "Dataset", "attributes", "title", "range"), "", f"a range in {_ATTR} is not a name"),
    (("classes", "Dataset", "attributes", "title", "range"), _LONG_HEX, f"a range in {_ATTR} is not a name"),
    (("classes", "Dataset", "attributes", "title", "multivalued"), {}, f"multivalued in {_ATTR} is not true or false"),
    (("classes", "Dataset", "attributes", "title", "multivalued"), ["false"], f"multivalued in {_ATTR} is not true or false"),
    (("classes", "Dataset", "slot_usage"), ["distribution_formats"], "a class's slot_usage is not a mapping of names"),
    (("classes", "Dataset", "slot_usage"), {"": {}}, "a class's slot_usage is not a mapping of names"),
    (("classes", "Dataset", "slot_usage", "distribution_formats"), "oops", f"{_USAGE} is not a mapping"),
    (("classes", "Dataset", "slot_usage", "distribution_formats", "range"), {"a": 1}, f"a range in {_USAGE} is not a name"),
    (("classes", "Dataset", "slot_usage", "distribution_formats", "multivalued"), "yes", f"multivalued in {_USAGE} is not true or false"),
    (("classes", "Mix"), "oops", "a class is not a mapping"),
    (("classes", "Mix"), "", "a class is not a mapping"),
    (("slots", "distribution_formats"), "oops", "a slot is not a mapping"),
    (("slots", "distribution_formats", "is_a"), 3, _SLOT_NAMES),
    (("slots", "distribution_formats", "is_a"), "", _SLOT_NAMES),
    (("slots", "distribution_formats", "mixins"), [""], _SLOT_NAMES),
    (("slots", "distribution_formats", "mixins"), "mix_slot", _SLOT_NAMES),
    (("slots", "distribution_formats", "range"), 0, "a range in a slot is not a name"),
    (("slots", "distribution_formats", "range"), "", "a range in a slot is not a name"),
    (("slots", "distribution_formats", "range"), _LONG_HEX, "a range in a slot is not a name"),
    (("slots", "distribution_formats", "multivalued"), 1, "multivalued in a slot is not true or false"),
    (("classes",), {7: {}, "Dataset": {}}, "classes is not a mapping of names"),
    (("slots",), {True: {}}, "slots is not a mapping of names"),
    (("types",), {1: {}}, "types is not a mapping of names"),
    (("slots",), [], "slots is not a mapping of names"),
    (("slots",), "", "slots is not a mapping of names"),
    (("enums",), False, "enums is not a mapping of names"),
    (("enums",), {True: {}}, "enums is not a mapping of names"),
    (("types",), 0, "types is not a mapping of names"),
    (("default_range",), 1, "default_range is not a name"),
    (("default_range",), [], "default_range is not a name"),
]


@pytest.mark.parametrize(
    "path,value,reason",
    _SHAPE_MATRIX,
    ids=[f"{i}-" + ".".join(p) + "-" + type(val).__name__ for i, (p, val, _r) in enumerate(_SHAPE_MATRIX)],
)
def test_every_value_the_walker_reads_is_checked_for_its_type(tmp_path: Path, path: tuple, value, reason: str):
    """Issues 6887, 6889 and 6891: a null section or property counts as not given, and any other value the walker
    reads must have its type (a name is a non-empty string, a flag true or false, and the keys of a section and of a
    class's attributes and slot_usage are names). So each wrong type here is E_AUTH_INCONSISTENT when the schema
    loads, at the schema and for that reason, never an internal error or a silent skip."""
    code, summary = _walker_codes(tmp_path, _walker_schema_text(path, value))
    assert "internal_error" not in summary
    assert code == 2 and summary["findings_by_code"].get("E_AUTH_INCONSISTENT") == 1, (code, sorted(summary["findings_by_code"]))
    ws = tmp_path / "ws"
    rows = [r.split("\t") for r in (ws / "diagnostics.tsv").read_text(encoding="utf-8").splitlines()]
    [row] = [r for r in rows if r[0] == "E_AUTH_INCONSISTENT"]
    assert (row[1], row[2]) == ("schema", "schema shape: " + reason), row[1:3]


@pytest.mark.parametrize(
    "path,value",
    [
        (("classes", "DistributionFormat", "attributes", "format"), None),
        (("classes", "Mix"), None),
        (("slots", "mix_slot"), None),
        (("classes", "Dataset", "mixins"), None),
        (("classes", "Dataset", "attributes", "title", "multivalued"), False),
        (("enums",), {}),
        (("classes", "Mix"), {1: 2}),
        (("slots", "mix_slot"), {True: "x"}),
    ],
    ids=["null-attribute", "null-class", "null-slot", "null-mixins", "multivalued-false", "empty-enums",
         "class-definition-other-key", "slot-definition-other-key"],
)
def test_a_null_definition_or_property_is_accepted(tmp_path: Path, path: tuple, value):
    """Issue 6889, the other side: a null definition counts as an empty one, a null property counts as not given,
    false is a flag, and a key the walker does not read inside a definition is not checked, so each of these verifies
    clean. The null attribute is the one the item's path ends at (distribution_formats[].format), so it must still
    declare its name (issue 6902)."""
    code, summary = _walker_codes(tmp_path, _walker_schema_text(path, value))
    assert "internal_error" not in summary and (code, summary["findings_by_code"]) == (0, {}), (code, summary)


@pytest.mark.parametrize("used", [False, True], ids=["unused", "used"])
@pytest.mark.parametrize("kind", ["class", "slot"])
def test_a_deep_inheritance_chain_resolves(tmp_path: Path, kind: str, used: bool):
    """Issue 6890: a valid, acyclic is_a chain of 1,101 classes or slots resolves whether or not an item's path walks
    it: clean, as the small schema alone is. In the used class chain everything Dataset declared sits at the far end,
    so a walk that stopped early would lose its slots (issue 6900)."""
    doc = json.loads(json.dumps(_WALKER_SCHEMA))
    depth = 1100
    if kind == "class":
        doc["classes"].update({f"C{i}": {"is_a": f"C{i + 1}"} for i in range(depth)})
        doc["classes"][f"C{depth}"] = {}
        if used:
            # Everything Dataset declared moves to the far end of the chain, so its slots resolve only through it.
            doc["classes"][f"C{depth}"] = doc["classes"]["Dataset"]
            doc["classes"]["Dataset"] = {"is_a": "C0"}
    else:
        doc["slots"].update({f"s{i}": {"is_a": f"s{i + 1}"} for i in range(depth)})
        doc["slots"][f"s{depth}"] = {"range": "DistributionFormat", "multivalued": True}
        if used:
            doc["slots"]["distribution_formats"] = {"is_a": "s0"}
    code, summary = _walker_codes(tmp_path, yaml.safe_dump(doc, sort_keys=False))
    assert "internal_error" not in summary and (code, summary["findings_by_code"]) == (0, {}), (code, summary)


def _volume_ignores(tmp_path: Path, a: str, b: str) -> bool:
    """True when this volume names one file by both spellings."""
    probe = tmp_path / "probe"
    probe.mkdir()
    (probe / a).write_bytes(b"")
    return (probe / b).exists()


@pytest.mark.parametrize("variant", ["case", "unicode_form"])
def test_a_row_spelled_in_another_form_still_protects_its_file(tmp_path: Path, variant: str):
    """Issue 6834: a row refused for its spelling ("./" and another case or Unicode form) is matched to the
    destination by file identity, so where the volume names one file by both spellings the empty file is left as
    it was (E_OUTPUT, exit 2). Where the volume tells them apart they are two files: the row is reported and the
    destination written."""
    # The two forms of "cafe" with an acute accent, written by code point so no editor can merge them (issue 6892).
    dest, row = ("named.tsv", "NAMED.TSV") if variant == "case" else ("caf" + chr(0xE9) + ".tsv", "cafe" + chr(0x301) + ".tsv")
    assert dest != row
    same_file = _volume_ignores(tmp_path, dest, row)
    case, ws, registry, mpath, text = _manifest_case(tmp_path)
    (ws / dest).write_bytes(b"")
    m = json.loads(text)
    m["files"][0]["file"] = "./" + row
    mpath.write_text(json.dumps(m), encoding="utf-8")
    code, got = _codes(registry, _argv(case, ws, diagnostics=dest))
    if same_file:
        assert (code, got) == (2, {"E_OUTPUT": 1})
        assert (ws / dest).read_bytes() == b""
    else:
        assert code == 1 and "E_OUTPUT" not in got and got.get("E_MANIFEST_PATH") == 1, (code, sorted(got))
        written = (ws / dest).read_text(encoding="utf-8").splitlines()
        assert sum(r.startswith("E_MANIFEST_PATH\t") for r in written) == 1  # the destination was written (issue 6892)


def test_a_row_spelling_is_matched_by_identity_on_any_volume(tmp_path: Path, monkeypatch):
    """Issue 6892: the #6834 match does not depend on the volume. Where lstat says a refused row spelling names the
    destination's file, the empty destination is left as it was (E_OUTPUT, exit 2). Here lstat is made to say that a
    spelling naming no file on any volume names the destination's file, as a volume that folds case or Unicode form
    does for another spelling, so the test runs the same everywhere."""
    case, ws, registry, mpath, text = _manifest_case(tmp_path)
    dest = ws / "named.tsv"
    dest.write_bytes(b"")
    m = json.loads(text)
    m["files"][0]["file"] = "./ELSEWHERE.TSV"
    assert not (ws / "ELSEWHERE.TSV").exists()
    mpath.write_text(json.dumps(m), encoding="utf-8")
    real_lstat = os.lstat

    def folding_lstat(p, *a, **k):
        return real_lstat(dest, *a, **k) if os.fspath(p) == os.fspath(ws / "ELSEWHERE.TSV") else real_lstat(p, *a, **k)

    monkeypatch.setattr(v.os, "lstat", folding_lstat)
    assert _codes(registry, _argv(case, ws, diagnostics="named.tsv")) == (2, {"E_OUTPUT": 1})
    monkeypatch.undo()
    assert dest.read_bytes() == b""


def _first_item_edited(tmp_path: Path, change):
    case, ws, registry = _prepare(CASES / "clean-items", tmp_path)
    path = ws / case["items"]
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    change(doc["items"][0])
    path.write_text(yaml.safe_dump(doc, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return _codes(registry, _argv(case, ws))


def test_match_spec_is_required_only_after_a_valid_non_trap_disposition(tmp_path: Path):
    """Issue 6871: an item whose disposition is not valid is neither a trap nor a non-trap item, so a missing
    match_spec is not reported beside its disposition finding; a valid non-trap disposition requires one."""
    assert _first_item_edited(tmp_path / "a", lambda it: it.pop("match_spec")) == (1, {"E_MATCH_SPEC": 1})

    def invalid(it):
        it.pop("match_spec")
        it["disposition"] = "not_a_disposition"

    assert _first_item_edited(tmp_path / "b", invalid) == (1, {"E_DISPOSITION": 1})

    # Either is still checked where given (issue 6894).
    def invalid_with_empty_match_spec(it):
        invalid(it)
        it["match_spec"] = {}

    def invalid_with_list_trap_spec(it):
        invalid(it)
        it["trap_spec"] = []

    assert _first_item_edited(tmp_path / "c", invalid_with_empty_match_spec) == (1, {"E_DISPOSITION": 1, "E_MATCH_SPEC": 1})
    assert _first_item_edited(tmp_path / "d", invalid_with_list_trap_spec) == (1, {"E_DISPOSITION": 1, "E_TRAP_SPEC": 1})


@pytest.mark.parametrize(
    "key,expected",
    [("split", {"E_ITEM_KEY": 1, "E_SPLIT": 1}), ("historical_slot", {"E_ITEM_KEY": 1}), ("historical_transition", {"E_ITEM_KEY": 1})],
)
def test_a_missing_item_key_is_reported_as_the_interface_states(tmp_path: Path, key: str, expected: dict):
    """Issue 6808: a missing split key fails the split rule too; a missing historical_* key is only a missing key."""
    assert _first_item_edited(tmp_path, lambda it: it.pop(key)) == (1, expected)


def test_a_failed_temp_name_is_an_output_error(tmp_path: Path, monkeypatch):
    """Issue 6798: a failure to make the temp file's name is E_OUTPUT, and nothing is written."""
    case, ws, registry = _prepare(CASES / "clean-items", tmp_path)

    def failing(_n):
        raise OSError(errno.EIO, "injected")

    monkeypatch.setattr(v.os, "urandom", failing)
    assert _codes(registry, _argv(case, ws)) == (2, {"E_OUTPUT": 1})
    assert not (ws / "diagnostics.tsv").exists()


def test_a_failed_replace_leaves_no_temp_file(tmp_path: Path, monkeypatch):
    """Issue 6798: a failure to publish the temp file is E_OUTPUT, and the temp file is removed."""
    case, ws, registry = _prepare(CASES / "clean-items", tmp_path)

    def failing(_src, _dst):
        raise OSError(errno.EIO, "injected")

    monkeypatch.setattr(v.os, "replace", failing)
    assert _codes(registry, _argv(case, ws)) == (2, {"E_OUTPUT": 1})
    assert not (ws / "diagnostics.tsv").exists()
    assert not [p for p in ws.iterdir() if "v2diag" in p.name]


def test_a_late_internal_error_writes_nothing(tmp_path: Path, monkeypatch):
    """Issue 6817: an exception as late as counting the findings still leaves no diagnostics file."""
    case, ws, registry = _prepare(CASES / "clean-items", tmp_path)

    def boom(_self):
        raise RuntimeError("late")

    monkeypatch.setattr(v.Findings, "by_code", boom)
    code, out = _invoke(registry, _argv(case, ws))
    assert code == 2 and json.loads(out)["internal_error"] == "RuntimeError"
    assert not (ws / "diagnostics.tsv").exists()


def test_the_diagnostics_mode_is_0600_whatever_the_umask(tmp_path: Path):
    """Issue 6823: the file is 0600 under a umask that would remove the owner's read bit, and the next run can
    read and replace it."""
    case, ws, registry = _prepare(CASES / "clean-items", tmp_path)
    old = os.umask(0o477)
    try:
        first = _codes(registry, _argv(case, ws))
    finally:
        os.umask(old)
    assert first == (0, {})
    assert stat.S_IMODE((ws / "diagnostics.tsv").stat().st_mode) == 0o600
    assert _codes(registry, _argv(case, ws)) == (0, {})


@pytest.mark.parametrize("name", [".v2diag-" + "00" * 8 + ".tmp", ".V2DIAG-" + "00" * 8 + ".TMP"], ids=["same", "case"])
def test_a_destination_named_like_a_temp_file_works(tmp_path: Path, monkeypatch, name: str):
    """Issue 6818: with the temp name fixed, a destination of that very name, or that name up to case (one file on a
    case-insensitive volume), is still written, twice."""
    case, ws, registry = _prepare(CASES / "clean-items", tmp_path)
    monkeypatch.setattr(v.os, "urandom", lambda n: bytes(n))
    assert _codes(registry, _argv(case, ws, diagnostics=name)) == (0, {})
    assert _codes(registry, _argv(case, ws, diagnostics=name)) == (0, {})
    assert (ws / name).read_bytes() == b""
