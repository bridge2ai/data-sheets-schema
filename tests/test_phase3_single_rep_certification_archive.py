"""Regression and read-scope tests for the archival Phase 3 single-replicate certification record."""
from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CERT_DIR = ROOT / "notes" / "phase3_certification_20261204"
SPLIT_DIR = ROOT / "notes" / "v9_recall_benchmark_v1_20261202_split"
SCORER_PATH = ROOT / "scripts" / "adhoc" / "score_phase3_certification_20261204.py"


def _load_scorer():
    spec = importlib.util.spec_from_file_location("score_phase3_cert_20261204", SCORER_PATH)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_preserved_phase3_rep1_records_match_pinned_sha256():
    mod = _load_scorer()
    for fname, expected in mod.EXPECTED_SHA256.items():
        fpath = CERT_DIR / "records" / fname
        assert fpath.exists(), f"Missing preserved record: {fname}"
        assert not fpath.is_symlink(), f"Preserved record must not be a symlink: {fname}"
        actual = hashlib.sha256(fpath.read_bytes()).hexdigest()
        assert actual == expected, f"SHA-256 drift on {fname}"


def test_held_out_refused_without_explicit_flag_and_files(tmp_path):
    mod = _load_scorer()
    out_file = tmp_path / "refused.json"

    # Missing --allow-held-out
    rc_no_flag = mod.main(["--splits", "diagnostic", "held_out", "--out", str(out_file)])
    assert rc_no_flag == 2
    assert not out_file.exists()

    # --allow-held-out without --held-out-file
    rc_no_files = mod.main(["--splits", "diagnostic", "held_out", "--allow-held-out", "--out", str(out_file)])
    assert rc_no_files == 2
    assert not out_file.exists()

    # --allow-held-out with only one project's held-out file
    rc_partial = mod.main([
        "--splits", "diagnostic", "held_out",
        "--allow-held-out",
        "--held-out-file", f"CHORUS={SPLIT_DIR / 'chorus_adjudication_v1.held_out.yaml'}",
        "--out", str(out_file),
    ])
    assert rc_partial == 2
    assert not out_file.exists()

    # --allow-held-out / --held-out-file when held_out was NOT requested
    rc_unexpected_flag = mod.main(["--splits", "diagnostic", "--allow-held-out", "--out", str(out_file)])
    assert rc_unexpected_flag == 2
    assert not out_file.exists()

    rc_unexpected_file = mod.main([
        "--splits", "diagnostic",
        "--held-out-file", f"CHORUS={SPLIT_DIR / 'chorus_adjudication_v1.held_out.yaml'}",
        "--out", str(out_file),
    ])
    assert rc_unexpected_file == 2
    assert not out_file.exists()

    # Extra unrequested project in --held-out-file
    rc_extra = mod.main([
        "--splits", "diagnostic", "held_out",
        "--allow-held-out",
        "--held-out-file", f"CHORUS={SPLIT_DIR / 'chorus_adjudication_v1.held_out.yaml'}",
        "--held-out-file", f"CM4AI={SPLIT_DIR / 'cm4ai_adjudication_v1.held_out.yaml'}",
        "--held-out-file", f"VOICE={SPLIT_DIR / 'chorus_adjudication_v1.held_out.yaml'}",
        "--out", str(out_file),
    ])
    assert rc_extra == 2
    assert not out_file.exists()


def test_diagnostic_mode_never_accesses_held_out_files(tmp_path):
    mod = _load_scorer()
    out_file = tmp_path / "diag_only.json"
    rc = mod.main(["--splits", "diagnostic", "--out", str(out_file)])
    assert rc == 0
    data = json.loads(out_file.read_text(encoding="utf-8"))
    assert data["evaluated_splits"] == ["diagnostic"]
    assert data["held_out_evaluated"] is False
    assert data["held_out_accessed"] is False
    assert all("held_out" not in p for p in data["benchmark_files_read"])


def test_recomputed_split_diagnostic_and_held_out_scores_match_committed_archive(tmp_path):
    mod = _load_scorer()
    out_file = tmp_path / "recomputed.json"
    rc = mod.main([
        "--splits", "diagnostic", "held_out",
        "--allow-held-out",
        "--held-out-file", f"CHORUS={SPLIT_DIR / 'chorus_adjudication_v1.held_out.yaml'}",
        "--held-out-file", f"CM4AI={SPLIT_DIR / 'cm4ai_adjudication_v1.held_out.yaml'}",
        "--out", str(out_file),
    ])
    assert rc == 0
    recomputed = json.loads(out_file.read_text(encoding="utf-8"))
    committed = json.loads((CERT_DIR / "phase3_diagnostic_and_held_out_scores.json").read_text(encoding="utf-8"))
    assert recomputed == committed
    assert committed["split_read_scope"] is True
    assert committed["held_out_accessed"] is True
    assert committed["held_out_evaluated"] is True
    assert committed["benchmark_verifier"] == "scripts/adhoc/verify_and_score_benchmark_v1_20261209.py"


def test_output_destination_inside_benchmark_dir_refused():
    mod = _load_scorer()
    bad_out = SPLIT_DIR / "should_not_write.json"
    rc = mod.main(["--splits", "diagnostic", "--out", str(bad_out)])
    assert rc == 2
    assert not bad_out.exists()
