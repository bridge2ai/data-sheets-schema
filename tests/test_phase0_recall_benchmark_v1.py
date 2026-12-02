"""Regression and integrity tests for Phase 0 Recall Benchmark v1 (Issue #6524 / PR #6528)."""
from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BENCH_DIR = ROOT / "notes" / "v9_recall_benchmark_v1_20261202"
SCRIPT_PATH = ROOT / "scripts" / "adhoc" / "verify_and_score_benchmark_v1_20261202.py"


def _load_verifier():
    spec = importlib.util.spec_from_file_location("verify_bench_v1", SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_benchmark_v1_quotes_schema_and_enums():
    mod = _load_verifier()
    dataset_slots = mod.load_dataset_slots()
    assert len(dataset_slots) >= 97

    for proj, bpath in mod.PROJECT_BENCH_FILES.items():
        _, errors, summary = mod.verify_benchmark_file(bpath, dataset_slots)
        assert errors == [], f"{proj} verification errors: {errors}"
        assert summary["verified_quotes"] >= 50
        assert summary["denominators"]["diagnostic"]["recall_denom"] > 0
        assert summary["denominators"]["diagnostic"]["placement_denom"] > 0
        assert summary["denominators"]["diagnostic"]["negative_trap_denom"] > 0
        assert summary["denominators"]["held_out"]["recall_denom"] > 0


def test_benchmark_v1_freeze_manifest_hashes_match_disk():
    manifest_path = BENCH_DIR / "manifest.json"
    assert manifest_path.exists(), "manifest.json missing"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["benchmark_version"] == 1
    assert len(manifest["files"]) >= 6

    for entry in manifest["files"]:
        fpath = ROOT / entry["path"]
        assert fpath.exists(), f"Missing frozen file: {entry['path']}"
        raw = fpath.read_bytes()
        assert len(raw) == entry["bytes"], f"Byte size drift on {entry['path']}"
        digest = hashlib.sha256(raw).hexdigest()
        assert digest == entry["sha256"], f"SHA-256 drift on {entry['path']}"


def test_benchmark_v1_anti_leakage_isolation():
    forbidden_roots = (
        ROOT / "data" / "preprocessed",
        ROOT / "src" / "download" / "prompts",
        ROOT / ".claude",
    )
    resolved_bench = BENCH_DIR.resolve()
    for root in forbidden_roots:
        assert not resolved_bench.is_relative_to(root.resolve())


def test_baseline_evidence_and_non_certifying_disclosure():
    ev = json.loads((BENCH_DIR / "baseline_evidence.json").read_text(encoding="utf-8"))
    assert ev["release_content_reviews"]["total_adverse_verdicts"] == 40
    assert ev["release_content_reviews"]["records"] == 15
    assert ev["full_schema_diff"]["dataset_root_slot_count"] == 98
    assert ev["full_schema_diff"]["enum_diffs"] == {}
    for cohort, proj_map in ev["runtime_v3_metrics"].items():
        if cohort == "v8_api":
            continue
        for proj, rows in proj_map.items():
            for row in rows:
                for k, v in row.items():
                    assert v is not None, f"Null metric {cohort}/{proj}/{k}"

    scores = json.loads((BENCH_DIR / "benchmark_v1_baseline_scores.json").read_text(encoding="utf-8"))
    assert scores["certifying"] is False
    assert "blinded" in scores["limitations"].lower()
    assert set(scores["projects"].keys()) == {"CHORUS", "CM4AI"}
