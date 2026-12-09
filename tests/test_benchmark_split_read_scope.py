"""Issue #6551: diagnostic benchmark scoring must not open held_out data. Offline, synthetic fixtures only."""
import builtins
import importlib.util
import json
import pathlib
import sys

import pytest
import yaml

ROOT = pathlib.Path(__file__).resolve().parents[1]
ADHOC = ROOT / "scripts" / "adhoc"
sys.dont_write_bytecode = True


def _load(name):
    spec = importlib.util.spec_from_file_location(name, ADHOC / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


splitter = _load("split_benchmark_by_split_20261209")
verifier = _load("verify_and_score_benchmark_v1_20261209")

PROJECTS = ("ALPHA", "BETA")  # invented names: any project is accepted


def _mixed(project, n_diag=3, n_held=2):
    items = [{"id": f"{project}-D{i}", "split": "diagnostic", "extra": {"k": [i, "x"]}} for i in range(n_diag)]
    items += [{"id": f"{project}-H{i}", "split": "held_out", "extra": {"k": [i, "y"]}} for i in range(n_held)]
    items.insert(1, items.pop())  # interleave
    return {"benchmark_version": 1, "project": project, "note": "hdr", "items": items}


@pytest.fixture
def split_dir(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    sources = {}
    for p in PROJECTS:
        f = src / f"{p.lower()}_adjudication_v1.yaml"
        f.write_text(yaml.safe_dump(_mixed(p)), encoding="utf-8")
        sources[p] = f
    out = tmp_path / "split"
    entries = []
    for f in sources.values():
        entries += splitter.split_one(f, out)
    splitter.write_manifest(out, entries)
    return out, sources


def test_split_partitions_input_exactly(split_dir):
    out, sources = split_dir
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
        assert len(merged) == len(mixed["items"])
        assert sorted(i["id"] for i in merged) == sorted(i["id"] for i in mixed["items"])
        by_id = {i["id"]: i for i in mixed["items"]}
        assert all(by_id[i["id"]] == i for i in merged)  # every field preserved
    manifest = json.loads((out / "split_manifest.json").read_text())
    assert sorted({e["project"] for e in manifest["files"]}) == sorted(PROJECTS)


def test_split_refuses_invalid_split_and_already_split(tmp_path, split_dir):
    out, _ = split_dir
    bad = tmp_path / "bad.yaml"
    bad.write_text(yaml.safe_dump({"project": "P", "items": [{"id": "a", "split": "other"}]}))
    with pytest.raises(splitter.SplitError):
        splitter.split_one(bad, tmp_path / "o")
    with pytest.raises(splitter.SplitError):
        splitter.split_one(out / "alpha_adjudication_v1.diagnostic.yaml", tmp_path / "o2")


def _spy_open(monkeypatch):
    opened = []
    real_open = builtins.open
    real_rb = pathlib.Path.read_bytes
    real_rt = pathlib.Path.read_text
    real_po = pathlib.Path.open

    def rec(p):
        opened.append(pathlib.Path(p).name)

    monkeypatch.setattr(builtins, "open", lambda f, *a, **k: (rec(f), real_open(f, *a, **k))[1])
    monkeypatch.setattr(pathlib.Path, "read_bytes", lambda self, *a, **k: (rec(self), real_rb(self, *a, **k))[1])
    monkeypatch.setattr(pathlib.Path, "read_text", lambda self, *a, **k: (rec(self), real_rt(self, *a, **k))[1])
    monkeypatch.setattr(pathlib.Path, "open", lambda self, *a, **k: (rec(self), real_po(self, *a, **k))[1])
    return opened


def test_diagnostic_mode_never_opens_held_out(split_dir, monkeypatch):
    out, _ = split_dir
    manifest = out / "split_manifest.json"
    opened = _spy_open(monkeypatch)
    for p in PROJECTS:
        path = out / f"{p.lower()}_adjudication_v1.diagnostic.yaml"
        data = verifier.read_split_benchmark(path, "diagnostic", manifest)
        assert all(it["split"] == "diagnostic" for it in data["items"])
    # the CLI-level loader with held_out files absent: any held_out open would raise or be recorded
    benches, summaries, _ = None, None, None
    try:
        benches, summaries, _ = verifier.load_verified_benchmarks(
            list(PROJECTS), ("diagnostic",), manifest, set(), {}, False
        )
    except Exception:
        pass  # synthetic items fail item verification; the open() record below is what matters
    assert opened, "spy recorded nothing"
    assert not [n for n in opened if "held_out" in n]


def test_held_out_requires_flag_and_is_refused_before_open(split_dir, monkeypatch):
    out, _ = split_dir
    manifest = out / "split_manifest.json"
    held = out / "alpha_adjudication_v1.held_out.yaml"
    opened = _spy_open(monkeypatch)
    with pytest.raises(verifier.SplitReadScopeError):
        verifier.read_split_benchmark(held, "held_out", manifest)
    assert not [n for n in opened if "held_out" in n]
    # explicit authority works
    data = verifier.read_split_benchmark(held, "held_out", manifest, allow_held_out=True)
    assert all(it["split"] == "held_out" for it in data["items"])


def test_held_out_file_refused_as_diagnostic_before_open(split_dir, monkeypatch):
    out, _ = split_dir
    opened = _spy_open(monkeypatch)
    with pytest.raises(verifier.SplitReadScopeError):
        verifier.read_split_benchmark(out / "beta_adjudication_v1.held_out.yaml", "diagnostic", out / "split_manifest.json")
    assert not [n for n in opened if "held_out" in n]


def test_mixed_and_unregistered_files_refused(split_dir, tmp_path):
    out, sources = split_dir
    manifest = out / "split_manifest.json"
    for sp in ("diagnostic", "held_out"):
        with pytest.raises(verifier.SplitReadScopeError):
            verifier.read_split_benchmark(sources["ALPHA"], sp, manifest, allow_held_out=True)


def test_tampered_split_file_refused(split_dir):
    out, _ = split_dir
    f = out / "alpha_adjudication_v1.diagnostic.yaml"
    f.write_text(f.read_text() + "\n# tamper\n")
    with pytest.raises(verifier.SplitReadScopeError):
        verifier.read_split_benchmark(f, "diagnostic", out / "split_manifest.json")


def test_cli_refuses_held_out_without_flag_or_with_stray_flag(split_dir, capsys):
    out, _ = split_dir
    m = str(out / "split_manifest.json")
    assert verifier.main(["--split-manifest", m, "--splits", "held_out"]) == 2
    assert verifier.main(["--split-manifest", m, "--allow-held-out"]) == 2
    assert verifier.main(["--split-manifest", m, "--splits", "held_out", "--allow-held-out"]) == 2  # no --held-out-file
    assert verifier.main(["--split-manifest", m, "--projects", "NOPE"]) == 2
