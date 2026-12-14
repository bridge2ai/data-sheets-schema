"""Issue #6551, PR 6712 review findings 6713-6717, 6727-6729, 6736-6738: diagnostic scoring never opens held-out data.

Offline. Synthetic benchmark items (invented text; project names are labels) quote the CHORUS bundle pinned at the
verifier's MAIN_COMMIT, so the production modules run unpatched, the Phase 2 loader included. The spy is an audit
hook on the "open" event, which every route raises (builtins.open, io.open, os.open, pathlib), and on the process
events (subprocess.Popen, os.system, os.posix_spawn, os.exec, os.spawn), so a git show is recorded too (issue 6738).
It is installed at the top of this module, before the modules under test are imported, and its log is never
cleared: each test asserts on the slice after a mark. During each test the spy also records every lstat/stat/realpath
path and the sha256 of every input to hashlib.sha256, json.loads and yaml.safe_load. A refusal test asserts on the
refused path itself: never opened, its bytes never hashed and never parsed (the wrong-project case parses the selected
diagnostic file before refusing it; it asserts that on the held-out files).
"""
from __future__ import annotations

import builtins
import hashlib
import importlib.util
import io
import json
import os
import pathlib
import subprocess
import sys
from collections import defaultdict
from typing import Any

import pytest
import yaml

LOG: list[tuple[str, str]] = []  # ("open" | "meta", absolute path), ("hash" | "parse", input sha256), ("run", argv)
_RECORDING = [False]  # on while the modules under test are imported and during each test of this module
_RUN_EVENTS = {"subprocess.Popen": 1, "os.system": 0, "os.posix_spawn": 1, "os.exec": 1, "os.spawn": 2}  # argv index
_ON_OPEN: dict[str, Any] = {}  # absolute path -> one-shot callback run in the hook just before that path is opened


def _audit(event: str, args: tuple) -> None:
    if not _RECORDING[0]:
        return
    try:
        if event == "open" and args and isinstance(args[0], (str, bytes, os.PathLike)):
            path = os.path.abspath(os.fsdecode(os.fspath(args[0])))
            LOG.append(("open", path))
            callback = _ON_OPEN.pop(path, None)
            if callback is not None:  # a race staged by a test, between whatever check preceded and this open
                callback()
        elif event in _RUN_EVENTS:
            argv = args[_RUN_EVENTS[event]]
            argv = [argv] if isinstance(argv, (str, bytes, os.PathLike)) else argv
            LOG.append(("run", " ".join(a if isinstance(a, str) else os.fsdecode(a) for a in argv)))
    except Exception:  # an audit hook must never make the audited call fail
        pass


sys.addaudithook(_audit)  # before the modules under test are imported; an audit hook cannot be removed

_REAL_SHA256, _REAL_JSON, _REAL_YAML = hashlib.sha256, json.loads, yaml.safe_load
_REAL_LSTAT, _REAL_STAT, _REAL_REALPATH = os.lstat, os.stat, os.path.realpath

ROOT = pathlib.Path(__file__).resolve().parents[1]
ADHOC = ROOT / "scripts" / "adhoc"
sys.dont_write_bytecode = True
NAMES = (
    "split_benchmark_by_split_20261209",
    "verify_and_score_benchmark_v1_20261209",
    "score_phase2_canaries_20261209",
    "compare_split_scores_to_v1_baseline_20261209",
)

_RECORDING[0] = True
_IMPORT_START = len(LOG)
subprocess.run([sys.executable, "-c", "pass"], check=True)  # harmless process in the import window (issue 6745)
_MODS = {}
for _name in NAMES:  # loaded the way the Phase 2 production loader loads the verifier: from the file, no sys.modules entry
    _spec = importlib.util.spec_from_file_location(f"read_scope_{_name}", ADHOC / f"{_name}.py")
    _mod = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(_mod)
    _MODS[_name] = _mod
_IMPORT_END = len(LOG)
_RECORDING[0] = False
SPLITTER, VERIFIER, PHASE2, COMPARATOR = (_MODS[n] for n in NAMES)

REAL_BENCH_DIRS = tuple(_REAL_REALPATH(ROOT / d) for d in (VERIFIER.BENCH_REL, VERIFIER.SPLIT_REL))
# Real files no test may touch: the mixed benchmark files and the held-out split files (named here, never opened).
REAL_FORBIDDEN = frozenset(
    _REAL_REALPATH(ROOT / rel)
    for rel in (
        f"{VERIFIER.BENCH_REL}/chorus_adjudication_v1.yaml",
        f"{VERIFIER.BENCH_REL}/cm4ai_adjudication_v1.yaml",
        f"{VERIFIER.SPLIT_REL}/chorus_adjudication_v1.held_out.yaml",
        f"{VERIFIER.SPLIT_REL}/cm4ai_adjudication_v1.held_out.yaml",
    )
)
BUNDLE_REL = "data/preprocessed/concatenated/CHORUS_preprocessed.txt"
CHUNKS_REL = "data/preprocessed/chunks/CHORUS_chunks.yaml"
LABEL = "synthetic-label"


def _digest(data: Any) -> str:
    if isinstance(data, str):
        data = data.encode("utf-8")
    return _REAL_SHA256(bytes(data)).hexdigest()


def _abs(p: Any) -> str:
    return os.path.abspath(os.fsdecode(os.fspath(p)))


@pytest.fixture(autouse=True)
def spy(monkeypatch):
    """Per-test recording of stat/realpath paths and hash and parse inputs; the hook records opens and subprocesses."""

    def hashed(*a, **k):
        data = a[0] if a else k.get("data", k.get("string"))
        if isinstance(data, (bytes, bytearray, memoryview)):
            LOG.append(("hash", _digest(data)))
        return _REAL_SHA256(*a, **k)

    def parsed(real):
        def inner(s, *a, **k):
            if isinstance(s, (str, bytes, bytearray)):
                LOG.append(("parse", _digest(s)))
            return real(s, *a, **k)

        return inner

    def meta(real):
        def inner(p, *a, **k):
            if isinstance(p, (str, bytes, os.PathLike)):
                LOG.append(("meta", _abs(p)))
            return real(p, *a, **k)

        return inner

    monkeypatch.setattr(hashlib, "sha256", hashed)
    monkeypatch.setattr(json, "loads", parsed(_REAL_JSON))
    monkeypatch.setattr(yaml, "safe_load", parsed(_REAL_YAML))
    monkeypatch.setattr(os, "lstat", meta(_REAL_LSTAT))
    monkeypatch.setattr(os, "stat", meta(_REAL_STAT))
    monkeypatch.setattr(os.path, "realpath", meta(_REAL_REALPATH))
    start = len(LOG)
    _RECORDING[0] = True
    try:
        yield
    finally:
        _RECORDING[0] = False
        _ON_OPEN.clear()
    window = list(LOG[start:])
    touched = {v for k, v in window if k in ("open", "meta")} | opened_real(window)
    assert not touched & REAL_FORBIDDEN, "a real mixed or held-out benchmark file was touched"
    assert not [v for k, v in window if k == "run" and VERIFIER.BENCH_REL in v], "git read a benchmark path"


class Mark:
    """A position in the append-only log; snap() copies what was logged after it."""

    def __init__(self) -> None:
        self.start = len(LOG)

    def snap(self) -> list[tuple[str, str]]:
        return list(LOG[self.start :])


def opened_real(snap: list[tuple[str, str]]) -> set[str]:
    return {_REAL_REALPATH(v) for k, v in snap if k == "open"}


def _under(paths: set[str], *dirs: Any) -> set[str]:
    roots = [_REAL_REALPATH(d) for d in dirs]
    return {p for p in paths if any(p == r or p.startswith(r + os.sep) for r in roots)}


def assert_untouched(snap: list[tuple[str, str]], path: Any, data: bytes | None = None, *, meta: bool = True) -> None:
    """The exact path was never opened under any name resolving to it, not even lstat'ed or resolved when meta is
    set, and its bytes (when given) were never hashed and never parsed."""
    name = pathlib.Path(path).name
    targets = {_abs(path), _REAL_REALPATH(path)}
    assert not targets & ({v for k, v in snap if k == "open"} | opened_real(snap)), f"{name} was opened"
    if meta:
        assert not targets & {v for k, v in snap if k == "meta"}, f"{name} was lstat'ed or resolved"
    if data is not None:
        assert ("hash", _digest(data)) not in snap, f"{name}: its bytes were hashed"
        assert ("parse", _digest(data)) not in snap, f"{name}: its bytes were parsed"


@pytest.fixture(scope="module")
def bundle() -> dict[str, Any]:
    """The pinned CHORUS bundle and chunk manifest (input documents, not benchmark items) and one quotable line per chunk."""
    braw = VERIFIER.git_show_strict(VERIFIER.MAIN_COMMIT, BUNDLE_REL)
    craw = VERIFIER.git_show_strict(VERIFIER.MAIN_COMMIT, CHUNKS_REL)
    lines = braw.decode("utf-8").splitlines()
    chunks = _REAL_YAML(craw.decode("utf-8"))["chunks"]
    picks = []
    for c in chunks:
        lo, hi = c["lines"]
        for n in range(lo, hi + 1):
            text = VERIFIER.norm_ws(lines[n - 1])
            if len(text) >= 30:
                picks.append((c["id"], n, text[:30].strip()))
                break
    assert len(picks) >= 5
    return {
        "meta": {"path": BUNDLE_REL, "sha256": _digest(braw), "md5": hashlib.md5(braw).hexdigest(),
                 "lines": len(lines), "bytes": len(braw)},
        "chunks": {"path": CHUNKS_REL, "sha256": _digest(craw), "chunk_count": len(chunks)},
        "picks": picks,
    }


def _mixed(project: str, bundle: dict[str, Any]) -> dict[str, Any]:
    def item(iid, split, pick, term):
        cid, line, quote = pick
        return {
            "id": iid, "split": split, "origin": "source_first", "disposition": "supported_structured",
            "operational_status": "current", "fact_summary": "synthetic fact", "rationale": "synthetic rationale",
            "allowed_structured_slots": ["description"], "historical_transition": None,
            "evidence": [{"chunk_id": cid, "lines": [line, line], "quote": quote}],
            "match_spec": {"any_terms_all_groups": [[term]]},
        }

    p = bundle["picks"]
    items = [item(f"{project}-D{i}", "diagnostic", p[i - 1], f"item-{i}") for i in (1, 2, 3)]
    items += [item(f"{project}-H{i}", "held_out", p[i - 1], f"item-{i}") for i in (4, 5)]
    items.insert(1, items.pop())  # interleave
    return {
        "benchmark_version": 1, "project": project,
        "pinned_main_commit": VERIFIER.MAIN_COMMIT, "pinned_pr6528_commit": VERIFIER.PR6528_COMMIT,
        "referent": {"id": f"doi:10.0000/synthetic-{project.lower()}"},
        "bundle": dict(bundle["meta"]), "chunk_manifest": dict(bundle["chunks"]),
        "items": items,
    }


def _registered(name: str, data: bytes):
    return VERIFIER.RegisteredFile(f"{VERIFIER.SPLIT_REL}/{name}", _digest(data), len(data))


def registry_for(root: pathlib.Path, files: dict[str, bytes], entries: list[dict[str, Any]], **diagnostic):
    """A synthetic registry, passed through the library API (never the CLI)."""
    diag = {e["project"]: _registered(e["file"], files[e["file"]]) for e in entries if e["split"] == "diagnostic"}
    diag.update(diagnostic)
    return VERIFIER.BenchmarkRegistry(
        root=root, split_manifest=_registered("split_manifest.json", files["split_manifest.json"]), diagnostic=diag
    )


class Tree:
    """A synthetic repository: mixed sources in the benchmark directory, split outputs and manifest beside them."""

    def __init__(self, tmp_path: pathlib.Path, bundle: dict[str, Any], projects: tuple[str, ...]) -> None:
        self.root = tmp_path / "repo"
        self.bench = self.root / VERIFIER.BENCH_REL
        self.split = self.root / VERIFIER.SPLIT_REL
        self.bench.mkdir(parents=True)
        self.sources, self.source_bytes = {}, {}
        for p in projects:
            f = self.bench / f"{p.lower()}_adjudication_v1.yaml"
            self.source_bytes[p] = yaml.safe_dump(_mixed(p, bundle)).encode("utf-8")
            f.write_bytes(self.source_bytes[p])
            self.sources[p] = f
        self.plan = SPLITTER.plan_batch(list(self.sources.values()), self.split)
        SPLITTER.write_plan(self.split, self.plan)
        self.files: dict[str, bytes] = dict(self.plan["files"])  # the bytes written; digests never re-read the files
        self.manifest = self.split / "split_manifest.json"
        self.registry = registry_for(self.root, self.files, self.plan["entries"])

    def path(self, project: str, split: str) -> pathlib.Path:
        return self.split / f"{project.lower()}_adjudication_v1.{split}.yaml"

    def data(self, project: str, split: str) -> bytes:
        return self.files[self.path(project, split).name]

    def rel(self, path: pathlib.Path) -> str:
        return f"{VERIFIER.SPLIT_REL}/{path.name}"


@pytest.fixture
def tree(tmp_path, bundle):
    return Tree(tmp_path, bundle, ("ALPHA", "BETA"))  # invented labels


@pytest.fixture
def real_names(tmp_path, bundle):
    return Tree(tmp_path, bundle, ("CHORUS", "CM4AI"))  # the Phase 2 scorer requires these two labels


# --- the spy itself -------------------------------------------------------------------------------------------------


def test_spy_sees_every_route_and_was_live_while_the_modules_were_imported(tmp_path):
    f = tmp_path / "probe.json"
    f.write_bytes(b'{"a": 1}')
    mark = Mark()
    with builtins.open(f, "rb"):
        pass
    with io.open(f, "rb"):
        pass
    os.close(os.open(f, os.O_RDONLY))
    f.read_bytes()
    f.read_text()
    with f.open("rb"):
        pass
    os.lstat(f)
    os.path.realpath(f)
    hashlib.sha256(b"probe")
    json.loads('{"a": 1}')
    yaml.safe_load("a: 1")
    subprocess.run([sys.executable, "-c", ""], check=True)
    snap = mark.snap()
    assert [v for k, v in snap if k == "open"].count(_abs(f)) >= 6
    assert ("meta", _abs(f)) in snap
    assert {("hash", _digest(b"probe")), ("parse", _digest('{"a": 1}')), ("parse", _digest("a: 1"))} <= set(snap)
    assert ("run", f"{sys.executable} -c ") in snap
    imported = {v for k, v in LOG[_IMPORT_START:_IMPORT_END] if k == "open"}
    assert {_abs(ADHOC / f"{n}.py") for n in NAMES} <= imported  # the hook saw the imports
    assert not _under(imported, *REAL_BENCH_DIRS)  # and importing opened no benchmark file
    assert ("run", f"{sys.executable} -c pass") in LOG[_IMPORT_START:_IMPORT_END]  # recording was live at import
    # The run above was recorded by the hook (there is no per-test subprocess spy), which was live during the imports:
    # no import ran a process naming a benchmark path (issue 6738).
    assert not [v for k, v in LOG[_IMPORT_START:_IMPORT_END] if k == "run" and VERIFIER.BENCH_REL in v]


# --- the registry (issue 6714) --------------------------------------------------------------------------------------


def test_real_registry_pins_the_committed_files_and_names_no_held_out_file():
    reg = VERIFIER.REGISTRY
    manifest, raw = VERIFIER.load_split_manifest()
    assert _digest(raw) == reg.split_manifest.sha256 and len(raw) == reg.split_manifest.size
    for proj, pinned in reg.diagnostic.items():
        row = VERIFIER.manifest_entry_for(manifest, proj, "diagnostic")
        assert tuple(pinned) == (f"{VERIFIER.SPLIT_REL}/{row['file']}", row["sha256"], row["bytes"])
        assert VERIFIER.read_split_benchmark(proj, "diagnostic")["project"] == proj
    held = {f"{VERIFIER.SPLIT_REL}/{e['file']}" for e in manifest["files"] if e["split"] == "held_out"}
    named = {reg.split_manifest.path, *(f.path for f in reg.diagnostic.values())}
    assert held and not held & named and not [p for p in named if "held_out" in p]


def test_diagnostic_read_opens_only_the_manifest_and_the_requested_file(tree):
    mark = Mark()
    data = VERIFIER.read_split_benchmark("BETA", "diagnostic", registry=tree.registry)
    snap = mark.snap()
    assert data["project"] == "BETA" and all(it["split"] == "diagnostic" for it in data["items"])
    assert _under(opened_real(snap), tree.root, *REAL_BENCH_DIRS) == {
        _REAL_REALPATH(tree.manifest), _REAL_REALPATH(tree.path("BETA", "diagnostic"))}
    for p in ("ALPHA", "BETA"):
        assert_untouched(snap, tree.path(p, "held_out"), tree.data(p, "held_out"))
        assert_untouched(snap, tree.sources[p], tree.source_bytes[p])
    assert_untouched(snap, tree.path("ALPHA", "diagnostic"), tree.data("ALPHA", "diagnostic"))


def _phase2_argv(live: pathlib.Path, out: pathlib.Path, **dirs: pathlib.Path) -> list[str]:
    args = ["--bench-root", str(ROOT), "--out", str(out), "--phase2-label", LABEL]
    for k in ("phase2", "arm1", "arm2", "arm3"):
        args += [f"--{k}-dir", str(dirs.get(k, live))] + ([f"--{k}-label", LABEL] if k != "phase2" else [])
    return args


def test_neither_cli_takes_a_path_or_hash_override(tree, tmp_path):
    decoy = tmp_path / "split_manifest.json"
    held_bytes = tree.data("ALPHA", "held_out")
    decoy.write_bytes(held_bytes)  # held-out bytes under the manifest's name
    mark = Mark()
    for extra in (["--split-manifest", str(decoy)], ["--split-manifest-sha256", _digest(held_bytes)]):
        with pytest.raises(SystemExit) as exc:
            VERIFIER.main(extra, registry=tree.registry)
        assert exc.value.code == 2
        with pytest.raises(SystemExit) as exc:
            PHASE2.main(_phase2_argv(tmp_path, tmp_path / "o.json") + extra, registry=tree.registry)
        assert exc.value.code == 2
    with pytest.raises(VERIFIER.SplitReadScopeError, match="takes no file path"):
        VERIFIER.read_split_benchmark("ALPHA", "diagnostic", held_out_file=decoy, registry=tree.registry)
    snap = mark.snap()
    assert_untouched(snap, decoy, held_bytes)
    assert not _under(opened_real(snap), tree.root, *REAL_BENCH_DIRS)


def test_registered_name_replaced_by_a_symlink_is_refused_unopened(tree):
    """The review's case: a link at a registered name (the manifest, or a diagnostic file) pointing to held-out data."""
    held, held_bytes = tree.path("ALPHA", "held_out"), tree.data("ALPHA", "held_out")
    for victim in (tree.path("BETA", "diagnostic"), tree.manifest):
        saved = victim.with_name(victim.name + ".orig")
        victim.rename(saved)
        victim.symlink_to(held)
        mark = Mark()
        with pytest.raises(VERIFIER.SplitReadScopeError, match="symlink"):
            VERIFIER.read_split_benchmark("BETA", "diagnostic", registry=tree.registry)
        snap = mark.snap()
        assert_untouched(snap, held, held_bytes)
        assert_untouched(snap, victim, meta=False)  # lstat'ed to see the link, never opened
        victim.unlink()
        saved.rename(victim)


def test_registered_name_in_a_symlinked_directory_is_refused_unopened(tree, tmp_path):
    """A directory of that name elsewhere: the realpath must equal the registered path under the real root."""
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    moved = elsewhere / tree.split.name
    tree.split.rename(moved)
    tree.split.symlink_to(moved, target_is_directory=True)
    mark = Mark()
    with pytest.raises(VERIFIER.SplitReadScopeError, match="not the registered file"):
        VERIFIER.read_split_benchmark("ALPHA", "diagnostic", registry=tree.registry)
    snap = mark.snap()
    for name, data in tree.files.items():
        assert_untouched(snap, moved / name, data, meta=name != "split_manifest.json")


def test_held_out_bytes_under_the_manifest_name_are_refused_before_the_open(tree):
    """The renamed-manifest case, at the registered path: refused on size, before the open."""
    held_bytes = tree.data("ALPHA", "held_out")
    assert len(held_bytes) != len(tree.files["split_manifest.json"])
    tree.manifest.write_bytes(held_bytes)
    mark = Mark()
    with pytest.raises(VERIFIER.SplitReadScopeError, match="size"):
        VERIFIER.read_split_benchmark("ALPHA", "diagnostic", registry=tree.registry)
    snap = mark.snap()
    assert_untouched(snap, tree.manifest, held_bytes, meta=False)
    assert_untouched(snap, tree.path("ALPHA", "held_out"), held_bytes)


def test_same_size_substitution_is_refused_on_sha256_before_any_parse(tree):
    f, orig = tree.path("ALPHA", "diagnostic"), tree.data("ALPHA", "diagnostic")
    tampered = orig.replace(b"synthetic fact", b"synthetic FACT", 1)
    assert len(tampered) == len(orig) and tampered != orig
    f.write_bytes(tampered)
    mark = Mark()
    with pytest.raises(VERIFIER.SplitReadScopeError, match="sha256"):
        VERIFIER.read_split_benchmark("ALPHA", "diagnostic", registry=tree.registry)
    snap = mark.snap()
    assert ("hash", _digest(tampered)) in snap  # the registered path is read and hashed ...
    assert ("parse", _digest(tampered)) not in snap  # ... and never parsed


def test_file_replaced_between_the_check_and_the_open_is_refused_before_the_read(tree, monkeypatch):
    f, orig = tree.path("ALPHA", "diagnostic"), tree.data("ALPHA", "diagnostic")
    swap = orig.replace(b"synthetic fact", b"synthetic FACT", 1)  # same size, so lstat's checks pass
    staged = f.with_name("staged.tmp")
    staged.write_bytes(swap)
    real_open = os.open

    def racing_open(path, *a, **k):  # another process renames a file over the checked path just before the open
        if _abs(path) == _abs(f) and staged.exists():
            os.replace(staged, f)
        return real_open(path, *a, **k)

    monkeypatch.setattr(os, "open", racing_open)
    mark = Mark()
    with pytest.raises(VERIFIER.SplitReadScopeError, match="replaced between"):
        VERIFIER.read_split_benchmark("ALPHA", "diagnostic", registry=tree.registry)
    snap = mark.snap()
    assert ("hash", _digest(swap)) not in snap and ("parse", _digest(swap)) not in snap


def test_registry_entry_naming_a_held_out_file_is_refused_unopened(tree):
    """Since issue 6920 the manifest load refuses this (the held_out row names a registered diagnostic file), before
    the registry/manifest agreement check below would."""
    held, held_bytes = tree.path("ALPHA", "held_out"), tree.data("ALPHA", "held_out")
    bad = registry_for(tree.root, tree.files, tree.plan["entries"], ALPHA=_registered(held.name, held_bytes))
    mark = Mark()
    with pytest.raises(VERIFIER.SplitReadScopeError, match="registered diagnostic file of ALPHA"):
        VERIFIER.read_split_benchmark("ALPHA", "diagnostic", registry=bad)
    assert_untouched(mark.snap(), held, held_bytes)


def test_registry_and_manifest_disagreeing_on_a_diagnostic_file_is_refused_unopened(tree):
    """The registry pins ALPHA's diagnostic file under a name no manifest row uses: the agreement check refuses it."""
    diag, diag_bytes = tree.path("ALPHA", "diagnostic"), tree.data("ALPHA", "diagnostic")
    other = tree.split / "alpha_other.diagnostic.yaml"
    other.write_bytes(diag_bytes)  # the wrongly pinned file exists, so an lstat or open of it would show
    bad = registry_for(tree.root, tree.files, tree.plan["entries"], ALPHA=_registered(other.name, diag_bytes))
    mark = Mark()
    with pytest.raises(VERIFIER.SplitReadScopeError, match="disagree"):
        VERIFIER.read_split_benchmark("ALPHA", "diagnostic", registry=bad)
    snap = mark.snap()
    assert_untouched(snap, diag, diag_bytes)
    assert_untouched(snap, other)


def test_embedded_project_is_checked_before_items_are_used(tree):
    """A pinned manifest whose ALPHA diagnostic row names a copy of BETA's file under a new name: the file's own
    project field refuses it. (Naming BETA's file itself is refused earlier, by the issue 6920 name check.)"""
    m = _REAL_JSON(tree.files["split_manifest.json"])
    rows = {(e["project"], e["split"]): e for e in m["files"]}
    beta = rows[("BETA", "diagnostic")]
    copy_name, beta_bytes = "alpha_copy_of_beta.diagnostic.yaml", tree.files[beta["file"]]
    (tree.split / copy_name).write_bytes(beta_bytes)
    rows[("ALPHA", "diagnostic")].update({k: beta[k] for k in ("sha256", "bytes", "item_count", "source_sha256")})
    rows[("ALPHA", "diagnostic")]["file"] = copy_name
    raw = (json.dumps(m, indent=2, sort_keys=True) + "\n").encode("utf-8")
    tree.manifest.write_bytes(raw)
    files = dict(tree.files, **{"split_manifest.json": raw, copy_name: beta_bytes})
    reg = registry_for(tree.root, files, m["files"], ALPHA=_registered(copy_name, beta_bytes))
    mark = Mark()
    with pytest.raises(VERIFIER.SplitReadScopeError, match="registered project"):
        VERIFIER.read_split_benchmark("ALPHA", "diagnostic", registry=reg)
    snap = mark.snap()
    for p in ("ALPHA", "BETA"):
        assert_untouched(snap, tree.path(p, "held_out"), tree.data(p, "held_out"))


# --- held-out mode (issue 6727) -------------------------------------------------------------------------------------


def test_held_out_needs_the_flag_and_an_explicit_file_in_the_library(tree):
    held, held_bytes = tree.path("ALPHA", "held_out"), tree.data("ALPHA", "held_out")
    mark = Mark()
    with pytest.raises(VERIFIER.SplitReadScopeError, match="allow_held_out"):
        VERIFIER.read_split_benchmark("ALPHA", "held_out", held_out_file=held, registry=tree.registry)
    with pytest.raises(VERIFIER.SplitReadScopeError, match="explicit held-out file"):
        VERIFIER.read_split_benchmark("ALPHA", "held_out", allow_held_out=True, registry=tree.registry)
    with pytest.raises(VERIFIER.SplitReadScopeError, match="explicit held-out file"):
        VERIFIER.load_verified_benchmarks(["ALPHA"], ("held_out",), set(), {}, True, tree.registry)
    snap = mark.snap()
    assert not _under(opened_real(snap), tree.root, *REAL_BENCH_DIRS)  # refused from the arguments alone
    assert_untouched(snap, held, held_bytes)
    mark = Mark()
    data = VERIFIER.read_split_benchmark(
        "ALPHA", "held_out", held_out_file=held, allow_held_out=True, registry=tree.registry)
    assert all(it["split"] == "held_out" for it in data["items"])
    assert _under(opened_real(mark.snap()), tree.root, *REAL_BENCH_DIRS) == {
        _REAL_REALPATH(tree.manifest), _REAL_REALPATH(held)}


def test_held_out_file_must_be_the_file_the_manifest_names(tree, tmp_path):
    alpha_held, alpha_bytes = tree.path("ALPHA", "held_out"), tree.data("ALPHA", "held_out")
    link = tmp_path / "link.yaml"
    link.symlink_to(alpha_held)
    cases = (
        (tree.path("BETA", "held_out"), "not the registered file", tree.data("BETA", "held_out")),
        (tree.sources["ALPHA"], "not the registered file", tree.source_bytes["ALPHA"]),
        (tree.path("ALPHA", "diagnostic"), "not the registered file", tree.data("ALPHA", "diagnostic")),
        (link, "symlink", None),
    )
    for cand, msg, data in cases:
        mark = Mark()
        with pytest.raises(VERIFIER.SplitReadScopeError, match=msg):
            VERIFIER.read_split_benchmark(
                "ALPHA", "held_out", held_out_file=cand, allow_held_out=True, registry=tree.registry)
        snap = mark.snap()
        assert_untouched(snap, cand, data, meta=False)  # examined by lstat and realpath, never opened
        assert_untouched(snap, alpha_held, alpha_bytes)


def test_verifier_cli_held_out_and_project_refusals_open_nothing(tree):
    reg = tree.registry
    a_held, b_held = (str(tree.path(p, "held_out")) for p in ("ALPHA", "BETA"))
    mark = Mark()
    assert VERIFIER.main(["--splits", "held_out"], registry=reg) == 2
    assert VERIFIER.main(["--allow-held-out"], registry=reg) == 2
    assert VERIFIER.main(["--held-out-file", f"ALPHA={a_held}"], registry=reg) == 2
    assert VERIFIER.main(["--splits", "held_out", "--allow-held-out"], registry=reg) == 2
    assert VERIFIER.main(["--splits", "held_out", "--allow-held-out", "--projects", "ALPHA",
                          "--held-out-file", f"BETA={b_held}"], registry=reg) == 2
    assert VERIFIER.main(["--projects", "NOPE"], registry=reg) == 2
    snap = mark.snap()
    assert not _under(opened_real(snap), tree.root, *REAL_BENCH_DIRS)
    for p in ("ALPHA", "BETA"):
        assert_untouched(snap, tree.path(p, "held_out"), tree.data(p, "held_out"))


def _assert_no_benchmark_file_opened(snap: list[tuple[str, str]], tree: Tree, access_before: int) -> None:
    """Only the split manifest may have been opened; every split file was at most lstat'ed and resolved."""
    assert _under(opened_real(snap), tree.root, *REAL_BENCH_DIRS) <= {_REAL_REALPATH(tree.manifest)}
    assert not [e for e in VERIFIER.ACCESS_LOG[access_before:] if e.get("role") == "benchmark"]
    for p in ("ALPHA", "BETA"):
        for sp in ("diagnostic", "held_out"):
            assert_untouched(snap, tree.path(p, sp), tree.data(p, sp), meta=False)


@pytest.mark.parametrize("wrong", ["first_project_file", "own_diagnostic_file", "absent"])
def test_a_wrong_second_held_out_file_is_refused_before_any_benchmark_file_is_opened(tree, wrong):
    """Issue 6910: every requested file is checked before the first open. Before the fix, ALPHA's diagnostic and
    held-out files and BETA's diagnostic file were opened before BETA's wrong held-out path was refused."""
    second = {
        "first_project_file": tree.path("ALPHA", "held_out"),
        "own_diagnostic_file": tree.path("BETA", "diagnostic"),
        "absent": tree.split / "absent.held_out.yaml",  # inside the synthetic root, so an open attempt would show
    }[wrong]
    files = {"ALPHA": tree.path("ALPHA", "held_out"), "BETA": second}
    access_before, mark = len(VERIFIER.ACCESS_LOG), Mark()
    with pytest.raises(VERIFIER.SplitReadScopeError, match="not the registered file|not found"):
        VERIFIER.load_verified_benchmarks(
            ["ALPHA", "BETA"], ("diagnostic", "held_out"), set(), files, True, tree.registry)
    snap = mark.snap()
    _assert_no_benchmark_file_opened(snap, tree, access_before)
    assert_untouched(snap, second, None, meta=False)


@pytest.mark.parametrize("splits", [("held_out", "diagnostic"), ("diagnostic",)])
def test_a_bad_later_diagnostic_file_is_refused_before_any_benchmark_file_is_opened(tree, splits):
    """Issues 6918 and 6921: diagnostic files are in the preflight too, in a held-out-first request and in a
    diagnostic-only one (the CLI's default). BETA's diagnostic file, the last pair, no longer has its pinned size."""
    tree.path("BETA", "diagnostic").write_bytes(tree.data("BETA", "diagnostic") + b"\n")
    held = "held_out" in splits
    files = {p: tree.path(p, "held_out") for p in ("ALPHA", "BETA")} if held else {}
    access_before, mark = len(VERIFIER.ACCESS_LOG), Mark()
    with pytest.raises(VERIFIER.SplitReadScopeError, match="size differs"):
        VERIFIER.load_verified_benchmarks(["ALPHA", "BETA"], splits, set(), files, held, tree.registry)
    _assert_no_benchmark_file_opened(mark.snap(), tree, access_before)


def _rewrite_manifest(tree: Tree, edits: dict[tuple[str, str], dict[str, Any]],
                      extra_files: dict[str, bytes] | None = None, **diagnostic: Any) -> Any:
    """Rewrite rows of the synthetic split manifest and return a registry that pins the rewritten manifest.
    extra_files supplies bytes for a renamed diagnostic row; diagnostic overrides a project's registry pin."""
    manifest = _REAL_JSON(tree.files["split_manifest.json"])
    for e in manifest["files"]:
        e.update(edits.get((e["project"], e["split"]), {}))
    raw = json.dumps(manifest, indent=2, sort_keys=True).encode("utf-8")
    tree.manifest.write_bytes(raw)
    files = dict(tree.files, **(extra_files or {}), **{"split_manifest.json": raw})
    return registry_for(tree.root, files, manifest["files"], **diagnostic)


@pytest.mark.parametrize("route, message", [("same_name", "named by more than one row"),
                                            ("hard_link", "reach the same file")])
def test_two_requested_rows_that_reach_one_file_are_refused_before_it_is_opened(tree, route, message):
    """Issue 6916: before, ALPHA's held-out file was opened and parsed twice and refused only at its embedded project.
    The same name is refused when the manifest is loaded (issue 6920); a hard link, by the preflight's inode check."""
    a_held = tree.path("ALPHA", "held_out")
    if route == "same_name":
        beta_file = a_held
    else:
        beta_file = tree.split / "beta_alias.held_out.yaml"
        os.link(a_held, beta_file)
    a_bytes = tree.data("ALPHA", "held_out")
    registry = _rewrite_manifest(
        tree, {("BETA", "held_out"): dict(file=beta_file.name, sha256=_digest(a_bytes), bytes=len(a_bytes))})
    access_before, mark = len(VERIFIER.ACCESS_LOG), Mark()
    with pytest.raises(VERIFIER.SplitReadScopeError, match=message):
        VERIFIER.load_verified_benchmarks(
            ["ALPHA", "BETA"], ("held_out",), set(), {"ALPHA": a_held, "BETA": beta_file}, True, registry)
    _assert_no_benchmark_file_opened(mark.snap(), tree, access_before)


@pytest.mark.parametrize("conflict, message", [
    ("split_manifest", "names the split manifest"),
    ("own_diagnostic_row_file", "named by more than one row"),
    ("registered_diagnostic_file", "registered diagnostic file of BETA"),
])
def test_a_held_out_row_naming_another_roles_file_is_refused_before_any_open(tree, conflict, message):
    """Issue 6920: BETA's held_out row names a file the pinned metadata gives another role, and only held_out is
    requested. Before, ALPHA's held-out file was opened, then that file, before the refusal."""
    b_diag = tree.path("BETA", "diagnostic")
    diag_bytes = tree.data("BETA", "diagnostic")
    pins: dict[str, Any] = {}
    extra: dict[str, bytes] = {}
    if conflict == "split_manifest":  # the row pins the manifest's own size, as the round-2 reproduction did
        target = tree.manifest
        size = 0
        for _ in range(5):
            edits = {("BETA", "held_out"): dict(file=target.name, bytes=size)}
            got = _rewrite_manifest(tree, edits).split_manifest.size
            if got == size:
                break
            size = got
        assert size == len(tree.manifest.read_bytes())
    elif conflict == "own_diagnostic_row_file":
        target = b_diag
        edits = {("BETA", "held_out"): dict(file=target.name, sha256=_digest(diag_bytes), bytes=len(diag_bytes))}
    else:  # the diagnostic row is renamed, so only the registry still names BETA's diagnostic file
        target = b_diag
        edits = {("BETA", "held_out"): dict(file=target.name, sha256=_digest(diag_bytes), bytes=len(diag_bytes)),
                 ("BETA", "diagnostic"): dict(file="beta_renamed.diagnostic.yaml")}
        extra = {"beta_renamed.diagnostic.yaml": diag_bytes}
        pins = {"BETA": _registered(b_diag.name, diag_bytes)}
    registry = _rewrite_manifest(tree, edits, extra, **pins)
    files = {"ALPHA": tree.path("ALPHA", "held_out"), "BETA": target}
    access_before, mark = len(VERIFIER.ACCESS_LOG), Mark()
    with pytest.raises(VERIFIER.SplitReadScopeError, match=message):
        VERIFIER.load_verified_benchmarks(["ALPHA", "BETA"], ("held_out",), set(), files, True, registry)
    _assert_no_benchmark_file_opened(mark.snap(), tree, access_before)
    with pytest.raises(VERIFIER.SplitReadScopeError, match=message):  # a single-file read is refused the same way
        VERIFIER.read_split_benchmark("BETA", "held_out", held_out_file=target, allow_held_out=True, registry=registry)
    _assert_no_benchmark_file_opened(mark.snap(), tree, access_before)


@pytest.mark.parametrize("direction", ["held_out_row_spelled_as_diagnostic", "diagnostic_pin_spelled_as_held_out"])
def test_names_that_differ_only_in_case_are_one_file_to_the_name_checks(tree, capsys, direction):
    """Issue 6923: on a case-insensitive volume two spellings are one file. Before, a held-out row spelled as BETA's
    diagnostic file in another case opened ALPHA's held-out file first; and a diagnostic pin and row spelled as BETA's
    held-out file let diagnostic mode parse held-out bytes, logged as diagnostic."""
    b_diag, b_held = tree.path("BETA", "diagnostic"), tree.path("BETA", "held_out")
    if direction == "held_out_row_spelled_as_diagnostic":
        alias, data = b_diag.name.upper(), tree.data("BETA", "diagnostic")
        registry = _rewrite_manifest(
            tree, {("BETA", "held_out"): dict(file=alias, sha256=_digest(data), bytes=len(data))})
        args = (["ALPHA", "BETA"], ("held_out",), set(),
                {"ALPHA": tree.path("ALPHA", "held_out"), "BETA": tree.split / alias}, True, registry)
    else:
        alias, data = b_held.name.upper(), tree.data("BETA", "held_out")
        registry = _rewrite_manifest(
            tree, {("BETA", "diagnostic"): dict(file=alias, sha256=_digest(data), bytes=len(data))},
            {alias: data}, BETA=_registered(alias, data))
        args = (["ALPHA", "BETA"], ("diagnostic",), set(), {}, False, registry)
    access_before, mark = len(VERIFIER.ACCESS_LOG), Mark()
    with pytest.raises(VERIFIER.SplitReadScopeError, match="named by more than one row"):
        VERIFIER.load_verified_benchmarks(*args)
    _assert_no_benchmark_file_opened(mark.snap(), tree, access_before)
    if direction == "diagnostic_pin_spelled_as_held_out":  # the default CLI request, diagnostic only
        assert VERIFIER.main([], registry=registry) == 2
        assert "named by more than one row" in capsys.readouterr().err
        _assert_no_benchmark_file_opened(mark.snap(), tree, access_before)


def test_names_distinct_under_canonical_caseless_matching_are_accepted(tree):
    """Issue 6927: a self-consistent registry whose diagnostic files differ only by a superscript digit verifies; NFKD
    would have refused every read. (Full case folding still equates some other compatibility forms, such as the ff
    ligature and ff; see _name_key.)"""
    names = {"ALPHA": "cohort2.diagnostic.yaml", "BETA": "cohort\u00b2.diagnostic.yaml"}
    edits, extra, pins = {}, {}, {}
    for proj, name in names.items():
        data = tree.data(proj, "diagnostic")
        (tree.split / name).write_bytes(data)
        edits[(proj, "diagnostic")] = dict(file=name)
        extra[name] = data
        pins[proj] = _registered(name, data)
    registry = _rewrite_manifest(tree, edits, extra, **pins)
    benchmarks, _summaries, errors = VERIFIER.load_verified_benchmarks(
        ["ALPHA", "BETA"], ("diagnostic",), {"description"}, {}, False, registry)
    assert sorted(benchmarks) == ["ALPHA", "BETA"]
    assert errors == []


@pytest.mark.parametrize("order", [("ALPHA", "BETA"), ("BETA", "ALPHA")])
def test_two_projects_pinning_one_diagnostic_file_is_refused_in_either_order(tree, order):
    """Issue 6924: the verdict must not depend on the registry's dictionary order."""
    b_diag, b_bytes = tree.path("BETA", "diagnostic"), tree.data("BETA", "diagnostic")
    pins = {proj: _registered(b_diag.name, b_bytes) for proj in order}
    registry = VERIFIER.BenchmarkRegistry(root=tree.root, split_manifest=tree.registry.split_manifest, diagnostic=pins)
    access_before, mark = len(VERIFIER.ACCESS_LOG), Mark()
    with pytest.raises(VERIFIER.SplitReadScopeError, match="pins one diagnostic file for both"):
        VERIFIER.read_split_benchmark("BETA", "diagnostic", registry=registry)
    _assert_no_benchmark_file_opened(mark.snap(), tree, access_before)


def test_verifier_cli_refuses_a_wrong_second_held_out_file_before_any_benchmark_open(tree, capsys):
    a_held = str(tree.path("ALPHA", "held_out"))
    access_before, mark = len(VERIFIER.ACCESS_LOG), Mark()
    rc = VERIFIER.main(["--splits", "diagnostic", "held_out", "--allow-held-out",
                        "--held-out-file", f"ALPHA={a_held}", "--held-out-file", f"BETA={a_held}"], registry=tree.registry)
    assert rc == 2
    assert "not the registered file" in capsys.readouterr().err
    _assert_no_benchmark_file_opened(mark.snap(), tree, access_before)


@pytest.mark.parametrize(
    "projects, splits, message",
    [
        (["ALPHA", "BETA"], ("diagnostic", "diagnostic"), "split is requested more than once"),
        (["ALPHA", "BETA"], ("held_out", "diagnostic", "held_out"), "split is requested more than once"),
        (["ALPHA", "ALPHA"], ("diagnostic",), "project is requested more than once"),
        (["ALPHA"], (), "no split requested"),
    ],
)
def test_an_empty_or_repeated_request_is_refused_before_anything_is_opened(tree, projects, splits, message):
    """Issues 6913 and 6919: a repeated split loaded its items twice but kept one summary, and an empty split tuple
    reached an IndexError."""
    files = {p: tree.path(p, "held_out") for p in set(projects)} if "held_out" in splits else {}
    access_before, mark = len(VERIFIER.ACCESS_LOG), Mark()
    with pytest.raises(VERIFIER.SplitReadScopeError, match=message):
        VERIFIER.load_verified_benchmarks(projects, splits, set(), files, "held_out" in splits, tree.registry)
    snap = mark.snap()
    assert not _under(opened_real(snap), tree.root, *REAL_BENCH_DIRS)
    assert not [e for e in VERIFIER.ACCESS_LOG[access_before:] if e.get("role") == "benchmark"]
    for p in ("ALPHA", "BETA"):
        for sp in ("diagnostic", "held_out"):
            assert_untouched(snap, tree.path(p, sp), tree.data(p, sp))


def test_preflight_passes_every_requested_file_then_the_load_opens_each_once(tree):
    files = {p: tree.path(p, "held_out") for p in ("ALPHA", "BETA")}
    mark = Mark()
    benchmarks, _summaries, errors = VERIFIER.load_verified_benchmarks(
        ["ALPHA", "BETA"], ("diagnostic", "held_out"), {"description"}, files, True, tree.registry)
    assert sorted(benchmarks) == ["ALPHA", "BETA"]
    assert errors == []
    opened = [_REAL_REALPATH(v) for k, v in mark.snap() if k == "open"]
    for p in ("ALPHA", "BETA"):
        for sp in ("diagnostic", "held_out"):
            assert opened.count(_REAL_REALPATH(tree.path(p, sp))) == 1


# --- outputs and the freeze (issue 6729) ----------------------------------------------------------------------------


def test_output_destinations_that_alias_inputs_are_refused_before_any_read(tree, tmp_path):
    link = tmp_path / "out_link.json"
    link.symlink_to(tree.path("ALPHA", "diagnostic"))
    cases = (
        ["--out", str(tree.split / "new_scores.json")],  # inside a benchmark directory
        ["--out", str(tree.bench / "new_scores.json")],
        ["--write-manifest", str(tree.manifest)],  # a registered input
        ["--out", str(link)],  # a link resolving to a registered input
        ["--out", str(tmp_path / "same.json"), "--write-manifest", str(tmp_path / "same.json")],
    )
    mark = Mark()
    for argv in cases:
        assert VERIFIER.main(argv, registry=tree.registry) == 2, argv
    # Real paths are checked directly, so a regression cannot reach a write into the worktree.
    for real in (ADHOC / "verify_and_score_benchmark_v1_20261209.py", ROOT / VERIFIER.SPLIT_REL / "new_scores.json"):
        with pytest.raises(VERIFIER.SplitReadScopeError, match="overwrite"):
            VERIFIER.check_output_destination(real, tree.registry)
    snap = mark.snap()
    assert not _under(opened_real(snap), tree.root, *REAL_BENCH_DIRS)
    for p in ("ALPHA", "BETA"):
        assert_untouched(snap, tree.path(p, "held_out"), tree.data(p, "held_out"))
    for p in (tree.split / "new_scores.json", tree.bench / "new_scores.json", tmp_path / "same.json"):
        assert not p.exists()
    assert {n: (tree.split / n).read_bytes() for n in tree.files} == tree.files


def test_write_output_replaces_a_hard_link_instead_of_writing_through_it(tmp_path):
    protected = tmp_path / "protected.yaml"
    protected.write_bytes(b"protected\n")
    out = tmp_path / "out.json"
    os.link(protected, out)
    VERIFIER.write_output(out, b"new\n")
    assert protected.read_bytes() == b"protected\n" and out.read_bytes() == b"new\n"


def test_freeze_records_the_bytes_written_and_never_opens_an_existing_scores_file(tree, tmp_path):
    manifest, raw = VERIFIER.load_split_manifest(tree.registry)
    stale = tmp_path / "scores.json"
    stale.write_bytes(b'{"stale": true}\n')
    fresh = b'{"fresh": true}\n'
    mark = Mark()
    frz = VERIFIER.write_split_freeze_manifest(
        tmp_path / "freeze.json", manifest, raw, [("ALPHA", "diagnostic")], scores=(stale, fresh), registry=tree.registry)
    snap = mark.snap()
    assert_untouched(snap, stale, b'{"stale": true}\n', meta=False)
    assert not _under(opened_real(snap), tree.root, *REAL_BENCH_DIRS)
    entry = next(e for e in frz["files"] if e["source"] == "written_by_this_run")
    assert (entry["path"], entry["sha256"], entry["bytes"]) == ("scores.json", _digest(fresh), len(fresh))


def test_freeze_refuses_a_symlinked_code_input_unread(tree, tmp_path, monkeypatch):
    """Issue 6736: a code input the freeze hashes that is a link to held-out data is refused, never read."""
    held, held_bytes = tree.path("ALPHA", "held_out"), tree.data("ALPHA", "held_out")
    link = tmp_path / "split_benchmark_by_split_20261209.py"
    link.symlink_to(held)
    monkeypatch.setattr(VERIFIER, "_code_files", lambda: [link])
    manifest, raw = VERIFIER.load_split_manifest(tree.registry)
    frz = tmp_path / "freeze.json"
    mark = Mark()
    with pytest.raises(VERIFIER.SplitReadScopeError, match="symlink"):
        VERIFIER.write_split_freeze_manifest(frz, manifest, raw, [("ALPHA", "diagnostic")], registry=tree.registry)
    assert_untouched(mark.snap(), held, held_bytes, meta=False)  # the link is examined, its target never opened
    assert not frz.exists()


def test_output_guard_compares_file_identity_on_every_write_path(real_names, tmp_path):
    """Issue 6737: a destination that is another name for a protected file is refused by device and inode on every write
    path: the verifier's outputs, a direct freeze call, and Phase 2's output, whose live inputs and own script are
    protected. A hard link is such a name on any filesystem."""
    t = real_names
    hard = tmp_path / "hard_link.json"
    os.link(t.manifest, hard)  # no string comparison of paths sees this as the split manifest
    manifest, raw = VERIFIER.load_split_manifest(t.registry)
    live = tmp_path / "live"
    _live_dir(live, LABEL)
    record = live / f"data/d4d_concatenated/claudecode_release/{LABEL}/CHORUS_d4d.yaml"
    record_bytes = record.read_bytes()
    empty = tmp_path / "empty"  # no live files: a run past a failed guard stops at its first read, before any write
    empty.mkdir()
    script = ADHOC / "score_phase2_canaries_20261209.py"
    script_bytes = script.read_bytes()
    mark = Mark()
    assert VERIFIER.main(["--out", str(hard)], registry=t.registry) == 2
    assert VERIFIER.main(["--write-manifest", str(hard)], registry=t.registry) == 2
    freeze_mark = Mark()
    for dest in (hard, t.manifest):
        with pytest.raises(VERIFIER.SplitReadScopeError, match="overwrite"):
            VERIFIER.write_split_freeze_manifest(dest, manifest, raw, [("CHORUS", "diagnostic")], registry=t.registry)
        with pytest.raises(VERIFIER.SplitReadScopeError, match="overwrite"):  # the sink itself
            VERIFIER.write_output(dest, b"replacement\n", t.registry)
    freeze_snap = freeze_mark.snap()  # refused before a code input or a git blob was read
    assert not [v for k, v in freeze_snap if k == "run"]
    assert not {_REAL_REALPATH(p) for p in VERIFIER._code_files()} & opened_real(freeze_snap)
    assert PHASE2.main(_phase2_argv(live, record), registry=t.registry) == 2
    assert PHASE2.main(_phase2_argv(empty, script), registry=t.registry) == 2
    snap = mark.snap()
    assert not _under(opened_real(snap), t.root, *REAL_BENCH_DIRS)
    for p in ("CHORUS", "CM4AI"):
        assert_untouched(snap, t.path(p, "held_out"), t.data(p, "held_out"))
    assert {n: (t.split / n).read_bytes() for n in t.files} == t.files and os.path.samefile(hard, t.manifest)
    assert record.read_bytes() == record_bytes and script.read_bytes() == script_bytes


def test_shared_guard_refuses_the_phase2_script_as_a_destination(real_names):
    """Issue 6744: --out and a direct freeze refuse the Phase 2 script, which only Phase 2's own guard protected."""
    t = real_names
    script = ADHOC / "score_phase2_canaries_20261209.py"
    before = script.read_bytes()
    manifest, raw = VERIFIER.load_split_manifest(t.registry)
    assert VERIFIER.main(["--out", str(script)], registry=t.registry) == 2
    with pytest.raises(VERIFIER.SplitReadScopeError, match="overwrite"):
        VERIFIER.write_split_freeze_manifest(script, manifest, raw, [("CHORUS", "diagnostic")], registry=t.registry)
    with pytest.raises(VERIFIER.SplitReadScopeError, match="overwrite"):
        VERIFIER.check_output_destination(script, t.registry)
    assert script.read_bytes() == before


def _case_alias(path: pathlib.Path) -> pathlib.Path | None:
    """The path with its last component's case swapped, if that spelling names the same directory here; else None."""
    alias = path.with_name(path.name.swapcase())
    try:
        return alias if alias.name != path.name and os.path.samefile(path, alias) else None
    except OSError:
        return None


def test_an_alternate_case_spelling_of_the_split_directory_is_refused(real_names, tmp_path):
    """Issue 6737: on a case-insensitive filesystem an alternate-case spelling names the split directory itself."""
    t = real_names
    alias = _case_alias(t.split)
    if alias is None:
        pytest.skip("the test filesystem is case-sensitive: an alternate-case spelling names no existing directory")
    manifest, raw = VERIFIER.load_split_manifest(t.registry)
    live = tmp_path / "live"
    _live_dir(live, LABEL)
    mark = Mark()
    for dest in (alias / "split_manifest.json", alias / "new_scores.json", alias / "new_dir" / "scores.json"):
        assert VERIFIER.main(["--write-manifest", str(dest)], registry=t.registry) == 2, dest.name
        assert VERIFIER.main(["--out", str(dest)], registry=t.registry) == 2, dest.name
        with pytest.raises(VERIFIER.SplitReadScopeError, match="overwrite"):
            VERIFIER.write_split_freeze_manifest(dest, manifest, raw, [("CHORUS", "diagnostic")], registry=t.registry)
        assert PHASE2.main(_phase2_argv(live, dest), registry=t.registry) == 2, dest.name
    real_alias = _case_alias(ROOT / VERIFIER.SPLIT_REL)
    if real_alias is not None:  # the review's case on the real tree: checked only, never written
        with pytest.raises(VERIFIER.SplitReadScopeError, match="overwrite"):
            VERIFIER.check_output_destination(real_alias / "split_manifest.json")
    snap = mark.snap()
    for p in ("CHORUS", "CM4AI"):
        assert_untouched(snap, t.path(p, "held_out"), t.data(p, "held_out"))
    assert sorted(p.name for p in t.split.iterdir()) == sorted(t.files)
    assert {n: (t.split / n).read_bytes() for n in t.files} == t.files


# --- end-to-end runs ------------------------------------------------------------------------------------------------


def test_verifier_cli_run_opens_only_registered_diagnostic_files(real_names, tmp_path):
    t = real_names
    out = tmp_path / "outputs"
    out.mkdir()
    (out / "scores.json").write_bytes(b"stale\n")  # replaced by the run; the freeze records the new bytes
    mark = Mark()
    rc = VERIFIER.main(["--out", str(out / "scores.json"), "--write-manifest", str(out / "freeze.json")],
                       registry=t.registry)
    snap = mark.snap()
    assert rc == 0
    assert _under(opened_real(snap), t.root, *REAL_BENCH_DIRS) == {
        _REAL_REALPATH(p) for p in (t.manifest, t.path("CHORUS", "diagnostic"), t.path("CM4AI", "diagnostic"))}
    for p in ("CHORUS", "CM4AI"):
        assert_untouched(snap, t.path(p, "held_out"), t.data(p, "held_out"))
        assert_untouched(snap, t.sources[p], t.source_bytes[p])
    assert_untouched(snap, out / "scores.json", b"stale\n", meta=False)
    scores_raw = (out / "scores.json").read_bytes()
    freeze = _REAL_JSON((out / "freeze.json").read_text(encoding="utf-8"))
    by_source = defaultdict(list)
    for e in freeze["files"]:
        by_source[e["source"]].append(e["path"])
    assert freeze["split_manifest_sha256"] == _digest(t.files["split_manifest.json"])
    assert freeze["splits_recorded"] == ["diagnostic"]
    assert sorted(by_source["split_manifest_record"]) == [
        t.rel(t.path("CHORUS", "diagnostic")), t.rel(t.path("CM4AI", "diagnostic"))]
    assert sorted(by_source["recorded_in_split_manifest_not_opened"]) == [
        "chorus_adjudication_v1.yaml", "cm4ai_adjudication_v1.yaml"]
    assert sorted(by_source["git_commit"]) == sorted(VERIFIER.PINNED_AUTHORITIES)
    assert by_source["written_by_this_run"] == ["scores.json"]
    written = next(e for e in freeze["files"] if e["source"] == "written_by_this_run")
    assert written["sha256"] == _digest(scores_raw)
    assert not [e for e in freeze["files"] if "held_out" in e["path"]]
    assert _REAL_JSON(scores_raw)["evaluated_splits"] == ["diagnostic"]


def _live_dir(root: pathlib.Path, label: str) -> None:
    for proj in ("CHORUS", "CM4AI"):
        rec = {"id": f"doi:10.0000/synthetic-{proj.lower()}", "title": "item-1 item-2", "description": "item-3"}
        for rel, text in (
            (f"data/d4d_concatenated/claudecode_release/{label}/{proj}_d4d.yaml", yaml.safe_dump(rec)),
            (f"data/d4d_concatenated/claudecode_release_core/{label}/{proj}_provenance.yaml", "record_mode: native\n"),
            (f".temp/launch/gates/{proj}_{label}.txt", "GATES: PASS\nrender gate: match\n"),
            (f".temp/launch/transcripts/{label}/{proj}.stream.jsonl", ""),
        ):
            p = root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")


def test_phase2_cli_with_the_production_loader_opens_only_registered_diagnostic_files(real_names, tmp_path):
    t = real_names
    live = tmp_path / "live"
    _live_dir(live, LABEL)
    outfile = tmp_path / "outputs" / "phase2.json"
    mark = Mark()
    assert PHASE2.main(_phase2_argv(live, outfile), registry=t.registry) == 0
    snap = mark.snap()
    # The production loader ran: it read the verifier's source in this window.
    assert _REAL_REALPATH(ADHOC / "verify_and_score_benchmark_v1_20261209.py") in opened_real(snap)
    assert _under(opened_real(snap), t.root, *REAL_BENCH_DIRS) == {
        _REAL_REALPATH(p) for p in (t.manifest, t.path("CHORUS", "diagnostic"), t.path("CM4AI", "diagnostic"))}
    for p in ("CHORUS", "CM4AI"):
        assert_untouched(snap, t.path(p, "held_out"), t.data(p, "held_out"))
        assert_untouched(snap, t.sources[p], t.source_bytes[p])
    payload = _REAL_JSON(outfile.read_text(encoding="utf-8"))
    assert payload["held_out_accessed"] is False and payload["held_out_evaluated"] is False
    assert payload["evaluated_splits"] == ["diagnostic"]
    assert payload["benchmark_files_read"] == sorted(
        t.rel(p) for p in (t.manifest, t.path("CHORUS", "diagnostic"), t.path("CM4AI", "diagnostic")))


def test_held_out_accessed_is_derived_from_the_access_log(tree):
    start = len(VERIFIER.ACCESS_LOG)
    VERIFIER.read_split_benchmark(
        "ALPHA", "held_out", held_out_file=tree.path("ALPHA", "held_out"), allow_held_out=True, registry=tree.registry)
    summary = PHASE2.access_summary(VERIFIER.ACCESS_LOG[start:])
    assert summary["held_out_accessed"] is True
    assert summary["benchmark_files_read"] == sorted([tree.rel(tree.manifest), tree.rel(tree.path("ALPHA", "held_out"))])
    assert PHASE2.access_summary(VERIFIER.ACCESS_LOG[:0])["held_out_accessed"] is False


def test_phase2_report_says_held_out_accessed_after_an_authorised_held_out_read(real_names, tmp_path, monkeypatch):
    """Issue 6738: the written report must say true when the process read held-out data; a constant fails here."""
    t = real_names
    real_load = PHASE2.load_phase0_scorer

    def load_then_read_held_out(root):
        scorer = real_load(root)  # a fresh verifier, loaded as production loads it, with an empty access log
        scorer.read_split_benchmark(
            "CHORUS", "held_out", held_out_file=t.path("CHORUS", "held_out"), allow_held_out=True, registry=t.registry)
        return scorer

    monkeypatch.setattr(PHASE2, "load_phase0_scorer", load_then_read_held_out)
    live = tmp_path / "live"
    _live_dir(live, LABEL)
    outfile = tmp_path / "outputs" / "phase2.json"
    assert PHASE2.main(_phase2_argv(live, outfile), registry=t.registry) == 0
    payload = _REAL_JSON(outfile.read_text(encoding="utf-8"))
    assert payload["held_out_accessed"] is True
    assert t.rel(t.path("CHORUS", "held_out")) in payload["benchmark_files_read"]


def test_phase2_refuses_live_files_and_outputs_that_alias_the_benchmark_before_any_read(real_names, tmp_path):
    t = real_names
    target, target_bytes = t.path("CHORUS", "held_out"), t.data("CHORUS", "held_out")
    good = tmp_path / "live"
    _live_dir(good, LABEL)
    linked = tmp_path / "linked"  # the record is a link to benchmark data
    _live_dir(linked, LABEL)
    record = linked / f"data/d4d_concatenated/claudecode_release/{LABEL}/CHORUS_d4d.yaml"
    record.unlink()
    record.symlink_to(target)
    inside = t.split / "run"  # the run directory lies inside a benchmark directory
    _live_dir(inside, LABEL)
    out = tmp_path / "outputs" / "p2.json"
    mark = Mark()
    assert PHASE2.main(_phase2_argv(good, out, phase2=linked), registry=t.registry) == 2
    assert PHASE2.main(_phase2_argv(good, out, arm2=inside), registry=t.registry) == 2
    assert PHASE2.main(_phase2_argv(good, t.split / "p2.json"), registry=t.registry) == 2
    assert PHASE2.main(_phase2_argv(good, out) + ["--bench-root", str(tmp_path)], registry=t.registry) == 2
    snap = mark.snap()
    assert_untouched(snap, target, target_bytes)
    assert_untouched(snap, record, meta=False)
    assert not _under(opened_real(snap), t.root, *REAL_BENCH_DIRS)
    assert not out.exists() and not (t.split / "p2.json").exists()


def test_phase2_live_file_swapped_after_its_check_is_refused_unparsed(real_names, tmp_path):
    """Issue 6736: a record or provenance file replaced, between its check and its open, by a link to held-out data or
    by another file holding its bytes. The hook stages the swap just before the open, whatever route opens the file."""
    t = real_names
    target, target_bytes = t.path("CHORUS", "held_out"), t.data("CHORUS", "held_out")
    record = f"data/d4d_concatenated/claudecode_release/{LABEL}/CHORUS_d4d.yaml"
    prov = f"data/d4d_concatenated/claudecode_release_core/{LABEL}/CHORUS_provenance.yaml"
    cases = (
        (record, "symlink", "is now a symlink"),
        (prov, "symlink", "is now a symlink"),
        (record, "rename", "replaced between"),
    )
    for n, (rel, how, refusal) in enumerate(cases):
        live = tmp_path / f"live{n}"
        _live_dir(live, LABEL)
        victim = live / rel
        saved = victim.with_name(victim.name + ".orig")
        swapped: list[bool] = []

        def swap(victim=victim, saved=saved, how=how, swapped=swapped):
            if how == "symlink":
                victim.rename(saved)
                victim.symlink_to(target)
            else:
                staged = victim.with_name("staged.tmp")
                staged.write_bytes(target_bytes)
                os.link(victim, saved)
                os.replace(staged, victim)
            swapped.append(True)

        _ON_OPEN[_abs(victim)] = swap
        out = tmp_path / f"out{n}.json"
        mark = Mark()
        with pytest.raises(RuntimeError, match=refusal):  # O_NOFOLLOW refuses a link; fstat refuses another inode
            PHASE2.main(_phase2_argv(live, out), registry=t.registry)
        snap = mark.snap()
        victim.unlink()  # restored before the assertions resolve the logged paths
        saved.rename(victim)
        assert swapped == [True], how
        assert ("parse", _digest(target_bytes)) not in snap and ("hash", _digest(target_bytes)) not in snap, (rel, how)
        assert_untouched(snap, target, target_bytes)
        assert not out.exists()


# --- the split tool (issues 6717, 6728) -----------------------------------------------------------------------------


def test_split_partitions_input_exactly(tree):
    for p in tree.sources:
        mixed = _REAL_YAML(tree.source_bytes[p].decode("utf-8"))
        got = {sp: _REAL_YAML(tree.data(p, sp).decode("utf-8")) for sp in ("diagnostic", "held_out")}
        for sp, doc in got.items():
            assert tree.path(p, sp).read_bytes() == tree.data(p, sp)
            assert doc["split_file"]["holds_split"] == sp
            assert all(it["split"] == sp for it in doc["items"])
            assert {k: v for k, v in doc.items() if k not in ("items", "split_file")} == {
                k: v for k, v in mixed.items() if k != "items"}
        merged = got["diagnostic"]["items"] + got["held_out"]["items"]
        by_id = {i["id"]: i for i in mixed["items"]}
        assert sorted(by_id) == sorted(i["id"] for i in merged)
        assert all(by_id[i["id"]] == i for i in merged)


def test_split_refuses_invalid_split_and_already_split(tmp_path, tree):
    bad = tmp_path / "bad.yaml"
    bad.write_text(yaml.safe_dump({"project": "P", "items": [{"id": "a", "split": "other"}]}), encoding="utf-8")
    with pytest.raises(SPLITTER.SplitError, match="invalid split"):
        SPLITTER.plan_batch([bad], tmp_path / "o")
    with pytest.raises(SPLITTER.SplitError, match="already a split file"):
        SPLITTER.plan_batch([tree.path("ALPHA", "diagnostic")], tmp_path / "o2")
    assert not (tmp_path / "o").exists() and not (tmp_path / "o2").exists()


def test_refused_split_batch_writes_nothing(tree, tmp_path):
    alpha = tree.sources["ALPHA"]
    other = tmp_path / "other"
    other.mkdir()
    same_stem = other / alpha.name  # same stem, another project
    same_stem.write_bytes(tree.source_bytes["BETA"])
    same_project = tmp_path / "twin_adjudication_v1.yaml"  # another stem, same project
    same_project.write_bytes(tree.source_bytes["ALPHA"])
    fresh = tmp_path / "fresh"
    with pytest.raises(SPLITTER.SplitError, match="stem collision"):
        SPLITTER.main(["--source", str(alpha), str(same_stem), "--out-dir", str(fresh)])
    with pytest.raises(SPLITTER.SplitError, match="same project"):
        SPLITTER.main(["--source", str(alpha), str(same_project), "--out-dir", str(fresh)])
    assert not fresh.exists()
    partial = tmp_path / "partial"  # a later source's destination exists: the earlier source writes nothing either
    partial.mkdir()
    (partial / "beta_adjudication_v1.held_out.yaml").write_bytes(b"pre-existing\n")
    with pytest.raises(SPLITTER.SplitError, match="destination exists"):
        SPLITTER.main(["--source", str(alpha), str(tree.sources["BETA"]), "--out-dir", str(partial)])
    assert [p.name for p in partial.iterdir()] == ["beta_adjudication_v1.held_out.yaml"]
    assert (partial / "beta_adjudication_v1.held_out.yaml").read_bytes() == b"pre-existing\n"
    mdir = tmp_path / "mdir"  # an existing manifest alone blocks the batch
    mdir.mkdir()
    (mdir / "split_manifest.json").write_bytes(b"{}\n")
    with pytest.raises(SPLITTER.SplitError, match="destination exists"):
        SPLITTER.main(["--source", str(alpha), "--out-dir", str(mdir)])
    assert [p.name for p in mdir.iterdir()] == ["split_manifest.json"]
    assert {n: (tree.split / n).read_bytes() for n in tree.files} == tree.files


def test_split_creates_exclusively_and_removes_its_own_files_after_a_race(tree, tmp_path):
    out = tmp_path / "race"
    plan = SPLITTER.plan_batch(list(tree.sources.values()), out)
    out.mkdir()
    racer = out / "beta_adjudication_v1.diagnostic.yaml"  # created after validation, before the write
    racer.write_bytes(b"created by someone else\n")
    with pytest.raises(FileExistsError):
        SPLITTER.write_plan(out, plan)
    assert [p.name for p in out.iterdir()] == [racer.name]
    assert racer.read_bytes() == b"created by someone else\n"


def test_split_refuses_stems_that_differ_only_in_case(tree, tmp_path):
    """Issue 6738: on a case-insensitive filesystem such stems would collide only after writing had started."""
    other = tmp_path / "other"
    other.mkdir()
    upper = other / tree.sources["ALPHA"].name.upper()
    upper.write_bytes(tree.source_bytes["BETA"])  # another project, so only the stems collide
    fresh = tmp_path / "fresh"
    with pytest.raises(SPLITTER.SplitError, match="stem collision"):
        SPLITTER.main(["--source", str(tree.sources["ALPHA"]), str(upper), "--out-dir", str(fresh)])
    assert not fresh.exists()


def test_split_rollback_removes_only_files_whose_inode_it_created(tree, tmp_path, monkeypatch):
    """Issue 6738: another writer replaces an output this run created, then a later create fails; the rollback keeps
    the replacement, because it is not the file this run created."""
    out = tmp_path / "race2"
    plan = SPLITTER.plan_batch(list(tree.sources.values()), out)
    first, second = (out / name for name in list(plan["files"])[:2])
    real_open = builtins.open

    def racing_open(path, mode="r", *a, **k):
        if pathlib.Path(path) == second:
            staged = out / "staged.tmp"
            staged.write_bytes(b"replacement by someone else\n")
            os.replace(staged, first)
            second.write_bytes(b"created by someone else\n")  # so this create fails
        return real_open(path, mode, *a, **k)

    monkeypatch.setattr(SPLITTER, "open", racing_open, raising=False)
    with pytest.raises(FileExistsError):
        SPLITTER.write_plan(out, plan)
    assert sorted(p.name for p in out.iterdir()) == sorted([first.name, second.name])
    assert first.read_bytes() == b"replacement by someone else\n"
    assert second.read_bytes() == b"created by someone else\n"


def test_comparator_exit_status_depends_on_the_projects_scores_only(tmp_path):
    """Issue 6738: differing projects scores exit 1; the expected verification differences alone exit 0."""
    base = {"projects": {"P": [1, 2]}, "verification": {"P": 1}}
    docs = {"base": base, "same": dict(base, verification={"P": 2}), "other": dict(base, projects={"P": [1, 3]})}
    for name, doc in docs.items():
        (tmp_path / f"{name}.json").write_text(json.dumps(doc), encoding="utf-8")

    def argv(name):
        return ["--baseline", str(tmp_path / "base.json"), "--successor", str(tmp_path / f"{name}.json")]

    assert COMPARATOR.main(argv("same")) == 0
    assert COMPARATOR.main(argv("other")) == 1
    cmd = [sys.executable, str(ADHOC / f"{NAMES[3]}.py")]  # the process exit status, not the return value (issue 6745)
    same = subprocess.run(cmd + argv("same"), capture_output=True, text=True)
    other = subprocess.run(cmd + argv("other"), capture_output=True, text=True)
    assert (same.returncode, other.returncode) == (0, 1), (same.stderr, other.stderr)
