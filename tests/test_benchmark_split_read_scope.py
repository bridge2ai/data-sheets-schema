"""Issue #6551 (and review findings 6713-6717): diagnostic benchmark scoring must not open held_out data.

Offline, synthetic fixtures only (invented text; project names are labels). The file spy is installed BEFORE the
modules under test are imported, and both entry points (the verifier CLI with --write-manifest and the Phase 2 CLI)
are run successfully under it with an exact allowlist of the benchmark files they may open.
"""
import builtins
import hashlib
import importlib.util
import io
import json
import pathlib
import sys

import pytest
import yaml

ROOT = pathlib.Path(__file__).resolve().parents[1]
ADHOC = ROOT / "scripts" / "adhoc"
sys.dont_write_bytecode = True

NAMES = ("split_benchmark_by_split_20261209", "verify_and_score_benchmark_v1_20261209", "score_phase2_canaries_20261209")
BUNDLE_LINES = [f"synthetic bundle line {i} mentions item-{i}" for i in range(1, 9)]
BUNDLE = ("\n".join(BUNDLE_LINES) + "\n").encode()
CHUNKS = yaml.safe_dump({"chunks": [{"id": "c001", "lines": [1, 8]}]}).encode()
BUNDLE_REL, CHUNKS_REL = "synthetic/bundle.txt", "synthetic/chunks.yaml"
LABEL = "synthetic-label"


def _sha(b):
    return hashlib.sha256(b).hexdigest()


class Spy:
    def __init__(self):
        self.opened, self.resolved, self.parsed = [], [], []

    def under(self, *dirs):
        return {p for p in self.opened if any(p.startswith(str(d) + "/") for d in dirs)}


@pytest.fixture
def spy(monkeypatch):
    s = Spy()
    real_open, real_io_open = builtins.open, io.open
    real_rb, real_rt, real_po, real_res = (
        pathlib.Path.read_bytes, pathlib.Path.read_text, pathlib.Path.open, pathlib.Path.resolve,
    )
    real_json_loads, real_safe_load = json.loads, yaml.safe_load

    def rec(p):
        if isinstance(p, (str, bytes, pathlib.PurePath)):
            s.opened.append(str(real_res(pathlib.Path(p))))

    def w(real, getp):
        def inner(*a, **k):
            rec(getp(*a))
            return real(*a, **k)
        return inner

    monkeypatch.setattr(builtins, "open", w(real_open, lambda f, *a: f))
    monkeypatch.setattr(io, "open", w(real_io_open, lambda f, *a: f))
    monkeypatch.setattr(pathlib.Path, "read_bytes", w(real_rb, lambda self, *a: self))
    monkeypatch.setattr(pathlib.Path, "read_text", w(real_rt, lambda self, *a: self))
    monkeypatch.setattr(pathlib.Path, "open", w(real_po, lambda self, *a: self))

    def resolve(self, *a, **k):
        out = real_res(self, *a, **k)
        s.resolved.append(str(out))
        return out

    monkeypatch.setattr(pathlib.Path, "resolve", resolve)
    monkeypatch.setattr(json, "loads", lambda *a, **k: (s.parsed.append("json"), real_json_loads(*a, **k))[1])
    monkeypatch.setattr(yaml, "safe_load", lambda *a, **k: (s.parsed.append("yaml"), real_safe_load(*a, **k))[1])
    return s


@pytest.fixture
def mods(spy, monkeypatch):
    """The modules are imported here, after the spy is installed."""
    out = {}
    for name in NAMES:
        spec = importlib.util.spec_from_file_location(name, ADHOC / f"{name}.py")
        mod = importlib.util.module_from_spec(spec)
        monkeypatch.setitem(sys.modules, name, mod)
        spec.loader.exec_module(mod)
        out[name] = mod
    return out


@pytest.fixture
def splitter(mods):
    return mods[NAMES[0]]


@pytest.fixture
def verifier(mods, monkeypatch):
    v = mods[NAMES[1]]
    real = v.git_show_strict

    def fake(commit, rel):  # the synthetic bundle and chunk manifest stand in for the pinned git blobs
        return {BUNDLE_REL: BUNDLE, CHUNKS_REL: CHUNKS}.get(rel) or real(commit, rel)

    monkeypatch.setattr(v, "git_show_strict", fake)
    return v


def _mixed(project, pins):
    def item(iid, split, line):
        return {
            "id": iid, "split": split, "origin": "source_first", "disposition": "supported_structured",
            "operational_status": "current", "fact_summary": "synthetic fact", "rationale": "synthetic rationale",
            "allowed_structured_slots": ["description"], "historical_transition": None,
            "evidence": [{"chunk_id": "c001", "lines": [line, line], "quote": f"mentions item-{line}"}],
            "match_spec": {"any_terms_all_groups": [[f"item-{line}"]]},
        }

    items = [item(f"{project}-D{i}", "diagnostic", i) for i in (1, 2, 3)]
    items += [item(f"{project}-H{i}", "held_out", i) for i in (6, 7)]
    items.insert(1, items.pop())  # interleave
    return {
        "benchmark_version": 1, "project": project, "pinned_main_commit": pins[0], "pinned_pr6528_commit": pins[1],
        "referent": {"id": f"doi:10.0000/synthetic-{project.lower()}"},
        "bundle": {"path": BUNDLE_REL, "sha256": _sha(BUNDLE), "md5": hashlib.md5(BUNDLE).hexdigest(),
                   "lines": len(BUNDLE_LINES), "bytes": len(BUNDLE)},
        "chunk_manifest": {"path": CHUNKS_REL, "sha256": _sha(CHUNKS), "chunk_count": 1},
        "items": items,
    }


def _build(tmp_path, splitter, verifier, projects):
    src, out = tmp_path / "src", tmp_path / "split"
    src.mkdir()
    sources, entries = {}, []
    for p in projects:
        f = src / f"{p.lower()}_adjudication_v1.yaml"
        f.write_text(yaml.safe_dump(_mixed(p, (verifier.MAIN_COMMIT, verifier.PR6528_COMMIT))), encoding="utf-8")
        sources[p] = f
        entries += splitter.split_one(f, out)
    splitter.write_manifest(out, entries)
    return src, out, sources, _sha((out / "split_manifest.json").read_bytes())


@pytest.fixture
def alpha(tmp_path, splitter, verifier, spy):
    r = _build(tmp_path, splitter, verifier, ("ALPHA", "BETA"))  # invented names: any project is accepted
    spy.opened.clear(), spy.parsed.clear(), spy.resolved.clear()
    return r


@pytest.fixture
def real_names(tmp_path, splitter, verifier, spy):
    r = _build(tmp_path, splitter, verifier, ("CHORUS", "CM4AI"))  # Phase 2 requires these two labels
    spy.opened.clear(), spy.parsed.clear(), spy.resolved.clear()
    return r


def test_registered_manifest_digest_matches_pin(mods):
    v = mods[NAMES[1]]
    assert _sha((v.SPLIT_DIR / v.SPLIT_MANIFEST_NAME).read_bytes()) == v.SPLIT_MANIFEST_SHA256


def test_split_partitions_input_exactly(alpha):
    _, out, sources, _ = alpha
    for p, f in sources.items():
        mixed = yaml.safe_load(f.read_text())
        got = {sp: yaml.safe_load((out / f"{f.stem}.{sp}.yaml").read_text()) for sp in ("diagnostic", "held_out")}
        for sp, doc in got.items():
            assert doc["split_file"]["holds_split"] == sp
            assert all(it["split"] == sp for it in doc["items"])
            assert {k: v for k, v in doc.items() if k not in ("items", "split_file")} == {
                k: v for k, v in mixed.items() if k != "items"
            }
        merged = got["diagnostic"]["items"] + got["held_out"]["items"]
        by_id = {i["id"]: i for i in mixed["items"]}
        assert sorted(by_id) == sorted(i["id"] for i in merged)
        assert all(by_id[i["id"]] == i for i in merged)


def test_split_refuses_invalid_split_and_already_split(tmp_path, alpha, splitter):
    _, out, _, _ = alpha
    bad = tmp_path / "bad.yaml"
    bad.write_text(yaml.safe_dump({"project": "P", "items": [{"id": "a", "split": "other"}]}))
    with pytest.raises(splitter.SplitError):
        splitter.split_one(bad, tmp_path / "o")
    with pytest.raises(splitter.SplitError):
        splitter.split_one(out / "alpha_adjudication_v1.diagnostic.yaml", tmp_path / "o2")


def test_split_refuses_stem_collision_and_existing_destination(tmp_path, alpha, splitter):
    src, out, sources, _ = alpha
    other = tmp_path / "other"
    other.mkdir()
    twin = other / sources["ALPHA"].name  # same stem, different directory, different project label
    twin.write_text(yaml.safe_dump(_mixed("GAMMA", ("a", "b"))), encoding="utf-8")
    fresh = tmp_path / "fresh"
    with pytest.raises(splitter.SplitError, match="stem collision"):
        splitter.main(["--source", str(sources["ALPHA"]), str(twin), "--out-dir", str(fresh)])
    assert not fresh.exists() or not any(fresh.iterdir())
    before = {p.name: p.read_bytes() for p in out.iterdir()}
    with pytest.raises(splitter.SplitError, match="destination exists"):
        splitter.split_one(sources["ALPHA"], out)  # destination already holds ALPHA's split files
    with pytest.raises(splitter.SplitError, match="exists"):
        splitter.main(["--source", str(twin), "--out-dir", str(out)])
    assert {p.name: p.read_bytes() for p in out.iterdir()} == before  # nothing overwritten


def test_split_refuses_two_sources_for_one_project(tmp_path, alpha, splitter):
    _, _, sources, _ = alpha
    twin = tmp_path / "twin_adjudication_v1.yaml"
    twin.write_bytes(sources["ALPHA"].read_bytes())
    fresh = tmp_path / "fresh2"
    with pytest.raises(splitter.SplitError, match="same project"):
        splitter.main(["--source", str(sources["ALPHA"]), str(twin), "--out-dir", str(fresh)])
    assert not (fresh / "split_manifest.json").exists()


def test_diagnostic_read_opens_only_manifest_and_requested_file(alpha, spy, verifier):
    src, out, _, sha = alpha
    manifest = out / "split_manifest.json"
    data = verifier.read_split_benchmark("BETA", "diagnostic", manifest, expected_manifest_sha256=sha)
    assert data["project"] == "BETA" and all(it["split"] == "diagnostic" for it in data["items"])
    assert spy.under(src, out) == {str((out / n).resolve()) for n in ("split_manifest.json", "beta_adjudication_v1.diagnostic.yaml")}
    # the row was selected by (project, split) before any path was resolved: no other project's file was resolved
    assert not [r for r in spy.resolved if "alpha_" in r or "held_out" in r]


def _cli_args(out, sha, **extra):
    return ["--split-manifest", str(out / "split_manifest.json"), "--split-manifest-sha256", sha]


def test_verifier_cli_with_write_manifest_opens_only_diagnostic_files(real_names, spy, verifier, tmp_path):
    src, out, sources, sha = real_names
    outdir = tmp_path / "outputs"
    outdir.mkdir()
    rc = verifier.main(
        _cli_args(out, sha)
        + ["--projects", "CHORUS", "CM4AI", "--out", str(outdir / "scores.json"), "--write-manifest", str(outdir / "freeze.json")]
    )
    assert rc == 0
    expected = {str((out / n).resolve()) for n in (
        "split_manifest.json", "chorus_adjudication_v1.diagnostic.yaml", "cm4ai_adjudication_v1.diagnostic.yaml")}
    assert spy.under(src, out) == expected  # exactly these benchmark files, no mixed or held_out file
    assert not [p for p in spy.opened if "held_out" in pathlib.Path(p).name or "_adjudication_v1.yaml" in p]
    freeze = json.loads((outdir / "freeze.json").read_text())
    by_source = {}
    for e in freeze["files"]:
        by_source.setdefault(e["source"], []).append(e["path"])
    assert freeze["split_manifest_sha256"] == sha and freeze["splits_recorded"] == ["diagnostic"]
    assert sorted(pathlib.Path(p).name for p in by_source["split_manifest_record"]) == [
        "chorus_adjudication_v1.diagnostic.yaml", "cm4ai_adjudication_v1.diagnostic.yaml"]
    assert sorted(by_source["recorded_in_split_manifest_not_opened"]) == [
        "chorus_adjudication_v1.yaml", "cm4ai_adjudication_v1.yaml"]
    assert not [e for e in freeze["files"] if "held_out" in e["path"]]
    hashes = {pathlib.Path(e["path"]).name: e["sha256"] for e in freeze["files"] if e["source"] == "split_manifest_record"}
    assert hashes["chorus_adjudication_v1.diagnostic.yaml"] == _sha((out / "chorus_adjudication_v1.diagnostic.yaml").read_bytes())


def _live_dir(root, label):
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


def test_phase2_cli_opens_only_diagnostic_files(real_names, spy, mods, verifier, tmp_path, monkeypatch):
    src, out, _, sha = real_names
    p2 = mods[NAMES[2]]
    monkeypatch.setattr(p2, "load_phase0_scorer", lambda bench_root: verifier)  # the patched, spied verifier instance
    live = tmp_path / "live"
    _live_dir(live, LABEL)
    outfile = tmp_path / "outputs" / "phase2.json"
    args = ["--bench-root", str(ROOT), "--out", str(outfile), "--phase2-label", LABEL,
            "--split-manifest", str(out / "split_manifest.json"), "--split-manifest-sha256", sha]
    for k in ("phase2", "arm1", "arm2", "arm3"):
        args += [f"--{k}-dir", str(live)] + ([f"--{k}-label", LABEL] if k != "phase2" else [])
    assert p2.main(args) == 0
    expected = {str((out / n).resolve()) for n in (
        "split_manifest.json", "chorus_adjudication_v1.diagnostic.yaml", "cm4ai_adjudication_v1.diagnostic.yaml")}
    assert spy.under(src, out) == expected
    payload = json.loads(outfile.read_text())
    assert payload["held_out_accessed"] is False and payload["evaluated_splits"] == ["diagnostic"]


def test_held_out_requires_flag_and_is_refused_before_any_open(alpha, spy, verifier):
    src, out, _, sha = alpha
    with pytest.raises(verifier.SplitReadScopeError, match="allow_held_out"):
        verifier.read_split_benchmark("ALPHA", "held_out", out / "split_manifest.json", expected_manifest_sha256=sha)
    assert spy.under(src, out) == set()
    data = verifier.read_split_benchmark(
        "ALPHA", "held_out", out / "split_manifest.json", allow_held_out=True, expected_manifest_sha256=sha)
    assert all(it["split"] == "held_out" for it in data["items"])


def test_held_out_file_as_manifest_is_refused_before_any_open(alpha, spy, verifier, tmp_path):
    src, out, _, sha = alpha
    held = out / "alpha_adjudication_v1.held_out.yaml"
    with pytest.raises(verifier.SplitReadScopeError):
        verifier.load_split_manifest(held, sha)
    assert verifier.main(["--split-manifest", str(held), "--split-manifest-sha256", sha]) == 2
    assert spy.under(src, out) == set() and spy.parsed == []
    with pytest.raises(verifier.SplitReadScopeError):
        verifier.verify_benchmark_file("ALPHA", set(), "diagnostic", held, expected_manifest_sha256=sha)
    assert spy.under(src, out) == set() and spy.parsed == []


def test_renamed_foreign_manifest_is_refused_on_hash_before_decoding(alpha, spy, verifier, tmp_path):
    src, out, _, sha = alpha
    fake = tmp_path / "elsewhere" / "split_manifest.json"
    fake.parent.mkdir()
    fake.write_bytes((out / "alpha_adjudication_v1.held_out.yaml").read_bytes())  # not the pinned bytes
    spy.opened.clear()
    with pytest.raises(verifier.SplitReadScopeError, match="sha256"):
        verifier.load_split_manifest(fake, sha)
    assert spy.parsed == []  # neither json nor yaml decoded anything
    assert spy.under(src, out) == set()


def test_default_pin_refuses_unregistered_directory(alpha, spy, verifier):
    src, out, _, _ = alpha
    with pytest.raises(verifier.SplitReadScopeError, match="registered directory"):
        verifier.load_split_manifest(out / "split_manifest.json")  # default pin, synthetic directory
    assert spy.under(src, out) == set()


def test_project_mismatch_and_held_out_path_for_another_project_refused(alpha, spy, verifier, tmp_path):
    src, out, _, sha = alpha
    manifest = out / "split_manifest.json"
    other_held = out / "beta_adjudication_v1.held_out.yaml"
    with pytest.raises(verifier.SplitReadScopeError, match="not the file registered"):
        verifier.read_split_benchmark("ALPHA", "held_out", manifest, path=other_held, allow_held_out=True,
                                      expected_manifest_sha256=sha)
    assert str(other_held.resolve()) not in spy.opened
    # a manifest that registers BETA's held_out file for ALPHA is refused on the embedded project, before items
    m = json.loads(manifest.read_text())
    row_a = next(e for e in m["files"] if (e["project"], e["split"]) == ("ALPHA", "held_out"))
    row_b = next(e for e in m["files"] if (e["project"], e["split"]) == ("BETA", "held_out"))
    row_a.update({k: row_b[k] for k in ("file", "sha256", "bytes", "item_count", "source_sha256")})
    bad_dir = tmp_path / "badsplit"
    bad_dir.mkdir()
    for p in out.iterdir():
        (bad_dir / p.name).write_bytes(p.read_bytes())
    (bad_dir / "split_manifest.json").write_text(json.dumps(m, indent=2, sort_keys=True))
    bad_sha = _sha((bad_dir / "split_manifest.json").read_bytes())
    spy.opened.clear()
    with pytest.raises(verifier.SplitReadScopeError, match="registered project"):
        verifier.read_split_benchmark("ALPHA", "held_out", bad_dir / "split_manifest.json", allow_held_out=True,
                                      expected_manifest_sha256=bad_sha)
    assert spy.under(bad_dir) == {str((bad_dir / n).resolve()) for n in ("split_manifest.json", row_b["file"])}


def test_mixed_and_unregistered_paths_refused_unopened(alpha, spy, verifier):
    src, out, sources, sha = alpha
    for sp in ("diagnostic", "held_out"):
        with pytest.raises(verifier.SplitReadScopeError, match="not the file registered"):
            verifier.read_split_benchmark("ALPHA", sp, out / "split_manifest.json", path=sources["ALPHA"],
                                          allow_held_out=True, expected_manifest_sha256=sha)
    assert not spy.under(src)  # the mixed source files were never opened
    assert not [p for p in spy.opened if p.endswith("alpha_adjudication_v1.held_out.yaml")]


def test_tampered_split_file_refused_before_parsing(alpha, spy, verifier):
    src, out, _, sha = alpha
    f = out / "alpha_adjudication_v1.diagnostic.yaml"
    f.write_text(f.read_text() + "\n# tamper\n")
    spy.parsed.clear()
    with pytest.raises(verifier.SplitReadScopeError, match="sha256"):
        verifier.read_split_benchmark("ALPHA", "diagnostic", out / "split_manifest.json", expected_manifest_sha256=sha)
    assert spy.parsed == ["json"]  # only the manifest was decoded; the tampered benchmark file never was
    assert not [p for p in spy.opened if "held_out" in p]


def test_cli_refusals_open_nothing(alpha, spy, verifier):
    src, out, _, sha = alpha
    base = _cli_args(out, sha)
    assert verifier.main(base + ["--splits", "held_out"]) == 2
    assert verifier.main(base + ["--allow-held-out"]) == 2
    assert spy.under(src, out) == set()  # refused from the arguments alone
    assert verifier.main(base + ["--splits", "held_out", "--allow-held-out"]) == 2  # no --held-out-file
    assert verifier.main(base + ["--projects", "NOPE"]) == 2  # only the manifest was opened for these two
    assert spy.under(src, out) == {str((out / "split_manifest.json").resolve())}
    assert not [p for p in spy.opened if "held_out" in p or "_adjudication_v1.yaml" in p]
