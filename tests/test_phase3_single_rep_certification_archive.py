"""Regression, provenance, and PR #6712 split read-scope tests for the archival Phase 3 certification record."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import shutil
import sys
from contextlib import contextmanager
from pathlib import Path

import pytest

_LOG: list[tuple[str, str]] = []
_RECORDING = [False]
_RUN_EVENTS = {
    "subprocess.Popen": 1,
    "os.system": 0,
    "os.posix_spawn": 1,
    "os.exec": 1,
    "os.spawn": 2,
}


def _audit(event: str, args: tuple) -> None:
    if not _RECORDING[0]:
        return
    try:
        if event == "open" and args and isinstance(args[0], (str, bytes, os.PathLike)):
            _LOG.append(("open", os.path.abspath(os.fsdecode(os.fspath(args[0])))))
        elif event in _RUN_EVENTS:
            argv = args[_RUN_EVENTS[event]]
            argv = [argv] if isinstance(argv, (str, bytes, os.PathLike)) else argv
            _LOG.append(("run", " ".join(a if isinstance(a, str) else os.fsdecode(a) for a in argv)))
    except Exception:
        pass


sys.addaudithook(_audit)

ROOT = Path(__file__).resolve().parents[1]
CERT_DIR = ROOT / "notes" / "phase3_certification_20261204"
RECORDS_DIR = CERT_DIR / "records"
BENCH_DIR = ROOT / "notes" / "v9_recall_benchmark_v1_20261202"
SPLIT_DIR = ROOT / "notes" / "v9_recall_benchmark_v1_20261202_split"
SCORER_PATH = ROOT / "scripts" / "adhoc" / "score_phase3_certification_20261204.py"
SCHEMA_DIR = ROOT / "src" / "data_sheets_schema" / "schema"

FORBIDDEN_HELD_OUT_AND_MIXED = frozenset(
    os.path.realpath(p)
    for p in (
        BENCH_DIR / "chorus_adjudication_v1.yaml",
        BENCH_DIR / "cm4ai_adjudication_v1.yaml",
        SPLIT_DIR / "chorus_adjudication_v1.held_out.yaml",
        SPLIT_DIR / "cm4ai_adjudication_v1.held_out.yaml",
    )
)
WORKING_TREE_SCHEMAS = frozenset(
    os.path.realpath(p)
    for p in (
        SCHEMA_DIR / "data_sheets_schema_all.yaml",
        SCHEMA_DIR / "data_sheets_schema_core_all.yaml",
    )
)
EXPECTED_DIAGNOSTIC_FILES = [
    "notes/v9_recall_benchmark_v1_20261202_split/chorus_adjudication_v1.diagnostic.yaml",
    "notes/v9_recall_benchmark_v1_20261202_split/cm4ai_adjudication_v1.diagnostic.yaml",
    "notes/v9_recall_benchmark_v1_20261202_split/split_manifest.json",
]


@contextmanager
def _capture_audit():
    start = len(_LOG)
    prev = _RECORDING[0]
    _RECORDING[0] = True
    events: list[tuple[str, str]] = []
    try:
        yield events
    finally:
        _RECORDING[0] = prev
        events.extend(_LOG[start:])


def _load_scorer():
    spec = importlib.util.spec_from_file_location("score_phase3_cert_20261204", SCORER_PATH)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _real_opens(events: list[tuple[str, str]]) -> list[str]:
    return [os.path.realpath(p) for kind, p in events if kind == "open"]


def test_preserved_phase3_rep1_records_match_pinned_sha256():
    mod = _load_scorer()
    for fname, expected in mod.EXPECTED_SHA256.items():
        fpath = RECORDS_DIR / fname
        assert fpath.exists(), f"Missing preserved record: {fname}"
        assert not fpath.is_symlink(), f"Preserved record must not be a symlink: {fname}"
        actual = hashlib.sha256(fpath.read_bytes()).hexdigest()
        assert actual == expected, f"SHA-256 drift on {fname}"


def test_default_cli_diagnostic_open_spy_never_opens_held_out_or_rereads_records(tmp_path):
    mod = _load_scorer()
    v1 = mod.load_verifier()
    v2 = mod.load_verifier()
    assert v1 is not v2, "load_verifier() must return a fresh verifier module per call"

    out_file = tmp_path / "default_diag_only.json"
    with _capture_audit() as events:
        rc = mod.main(["--out", str(out_file)])  # omit --splits to exercise default CLI
    assert rc == 0

    opened_real = _real_opens(events)
    assert not (set(opened_real) & FORBIDDEN_HELD_OUT_AND_MIXED)
    assert not (set(opened_real) & WORKING_TREE_SCHEMAS)

    # Every preserved record is opened exactly once (through verifier.read_input; zero re-reads by report_claims)
    for fname in mod.EXPECTED_SHA256:
        rec_real = os.path.realpath(RECORDS_DIR / fname)
        assert opened_real.count(rec_real) == 1, f"{fname} opened {opened_real.count(rec_real)} times"

    data = json.loads(out_file.read_text(encoding="utf-8"))
    assert data["evaluated_splits"] == ["diagnostic"]
    assert data["held_out_evaluated"] is False
    assert data["held_out_accessed"] is False
    assert data["benchmark_files_read"] == EXPECTED_DIAGNOSTIC_FILES


def test_held_out_refusals_open_nothing(tmp_path):
    mod = _load_scorer()
    out_file = tmp_path / "refused.json"
    chorus_ho = SPLIT_DIR / "chorus_adjudication_v1.held_out.yaml"
    cm4ai_ho = SPLIT_DIR / "cm4ai_adjudication_v1.held_out.yaml"

    arg_refusals = [
        # Missing --allow-held-out
        ["--splits", "diagnostic", "held_out", "--out", str(out_file)],
        # --allow-held-out without --held-out-file
        ["--splits", "diagnostic", "held_out", "--allow-held-out", "--out", str(out_file)],
        # Only one project's --held-out-file
        [
            "--splits", "diagnostic", "held_out",
            "--allow-held-out",
            "--held-out-file", f"CHORUS={chorus_ho}",
            "--out", str(out_file),
        ],
        # --allow-held-out when held_out was NOT requested
        ["--splits", "diagnostic", "--allow-held-out", "--out", str(out_file)],
        # --held-out-file when held_out was NOT requested
        ["--splits", "diagnostic", "--held-out-file", f"CHORUS={chorus_ho}", "--out", str(out_file)],
        # Extra unrequested project in --held-out-file
        [
            "--splits", "diagnostic", "held_out",
            "--allow-held-out",
            "--held-out-file", f"CHORUS={chorus_ho}",
            "--held-out-file", f"CM4AI={cm4ai_ho}",
            "--held-out-file", f"VOICE={chorus_ho}",
            "--out", str(out_file),
        ],
        # Malformed --held-out-file (no '=' separator)
        [
            "--splits", "diagnostic", "held_out",
            "--allow-held-out",
            "--held-out-file", "CHORUS_NO_EQUALS",
            "--out", str(out_file),
        ],
        # Duplicate project in --held-out-file
        [
            "--splits", "diagnostic", "held_out",
            "--allow-held-out",
            "--held-out-file", f"CHORUS={chorus_ho}",
            "--held-out-file", f"CHORUS={chorus_ho}",
            "--held-out-file", f"CM4AI={cm4ai_ho}",
            "--out", str(out_file),
        ],
    ]

    split_real = os.path.realpath(SPLIT_DIR)
    bench_real = os.path.realpath(BENCH_DIR)
    records_real = os.path.realpath(RECORDS_DIR)
    for argv in arg_refusals:
        with _capture_audit() as events:
            rc = mod.main(argv)
        assert rc == 2, f"Expected exit 2 for argv={argv}"
        assert not out_file.exists()
        opened_real = _real_opens(events)
        assert not any(
            p.startswith((split_real, bench_real, records_real)) for p in opened_real
        ), f"Arg-level refusal opened protected path: {opened_real}"

    # Mismatched held-out files (swapped projects) and symlinked held-out file must never open held_out
    sym_ho = tmp_path / "sym_chorus.held_out.yaml"
    sym_ho.symlink_to(chorus_ho)
    path_refusals = [
        [
            "--splits", "diagnostic", "held_out",
            "--allow-held-out",
            "--held-out-file", f"CHORUS={cm4ai_ho}",
            "--held-out-file", f"CM4AI={chorus_ho}",
            "--out", str(out_file),
        ],
        [
            "--splits", "diagnostic", "held_out",
            "--allow-held-out",
            "--held-out-file", f"CHORUS={sym_ho}",
            "--held-out-file", f"CM4AI={cm4ai_ho}",
            "--out", str(out_file),
        ],
    ]
    for argv in path_refusals:
        with _capture_audit() as events:
            rc = mod.main(argv)
        assert rc == 2, f"Expected exit 2 for path refusal argv={argv}"
        assert not out_file.exists()
        assert not (set(_real_opens(events)) & FORBIDDEN_HELD_OUT_AND_MIXED)


def test_output_destination_guards_cover_benchmark_dirs_records_scorer_held_out_and_traversal(tmp_path, monkeypatch):
    mod = _load_scorer()
    chorus_ho = SPLIT_DIR / "chorus_adjudication_v1.held_out.yaml"
    cm4ai_ho = SPLIT_DIR / "cm4ai_adjudication_v1.held_out.yaml"
    scorer_sha_before = hashlib.sha256(SCORER_PATH.read_bytes()).hexdigest()

    # Copy records into tmp_path so hard-link testing works across filesystems without mutating repo
    fake_records = tmp_path / "records_copy"
    shutil.copytree(RECORDS_DIR, fake_records)
    monkeypatch.setattr(mod, "RECORDS_DIR", fake_records)

    sym_record = tmp_path / "sym_record.yaml"
    sym_record.symlink_to(fake_records / "CHORUS_d4d.yaml")
    hard_record = tmp_path / "hard_record.yaml"
    os.link(fake_records / "CHORUS_d4d.yaml", hard_record)
    traversal_out = tmp_path / "sub" / ".." / "escaped.json"

    bad_cases = [
        (["--splits", "diagnostic", "--out", str(SPLIT_DIR / "should_not_write.json")], SPLIT_DIR / "should_not_write.json"),
        (["--splits", "diagnostic", "--out", str(BENCH_DIR / "should_not_write.json")], BENCH_DIR / "should_not_write.json"),
        (["--splits", "diagnostic", "--out", str(fake_records / "CHORUS_d4d.yaml")], None),
        (["--splits", "diagnostic", "--out", str(sym_record)], None),
        (["--splits", "diagnostic", "--out", str(hard_record)], None),
        (["--splits", "diagnostic", "--out", str(SCORER_PATH)], None),
        (["--splits", "diagnostic", "--out", str(traversal_out)], tmp_path / "escaped.json"),
        (
            [
                "--splits", "diagnostic", "held_out",
                "--allow-held-out",
                "--held-out-file", f"CHORUS={chorus_ho}",
                "--held-out-file", f"CM4AI={cm4ai_ho}",
                "--out", str(chorus_ho),
            ],
            None,
        ),
    ]

    for argv, must_not_exist in bad_cases:
        with _capture_audit() as events:
            rc = mod.main(argv)
        assert rc == 2, f"Expected exit 2 for bad --out argv={argv}"
        if must_not_exist is not None:
            assert not must_not_exist.exists()
        assert not (set(_real_opens(events)) & FORBIDDEN_HELD_OUT_AND_MIXED)

    assert hashlib.sha256(SCORER_PATH.read_bytes()).hexdigest() == scorer_sha_before
    assert hashlib.sha256((fake_records / "CHORUS_d4d.yaml").read_bytes()).hexdigest() == mod.EXPECTED_SHA256["CHORUS_d4d.yaml"]


def test_direct_payload_invalid_splits_and_record_tamper_or_symlink_guards(tmp_path, monkeypatch):
    mod = _load_scorer()
    verifier = mod.load_verifier()

    for bad_splits in ((), ("bogus",), ("diagnostic", "bogus")):
        with _capture_audit() as events:
            with pytest.raises(verifier.SplitReadScopeError):
                mod.compute_certification_payload(
                    splits=bad_splits,
                    allow_held_out=False,
                    held_out_files={},
                    verifier=verifier,
                )
        assert not [e for e in events if e[0] == "run"], f"Unexpected subprocess on invalid splits {bad_splits}"

    # Symlinked preserved record refused before any git show (exit 2)
    sym_records = tmp_path / "sym_records"
    shutil.copytree(RECORDS_DIR, sym_records)
    target = tmp_path / "outside.yaml"
    shutil.copyfile(RECORDS_DIR / "CHORUS_d4d.yaml", target)
    (sym_records / "CHORUS_d4d.yaml").unlink()
    (sym_records / "CHORUS_d4d.yaml").symlink_to(target)
    monkeypatch.setattr(mod, "RECORDS_DIR", sym_records)
    with _capture_audit() as events:
        rc_sym = mod.main(["--splits", "diagnostic"])
    assert rc_sym == 2
    assert not [e for e in events if e[0] == "run"]

    # Tampered preserved record returns exit 1 cleanly (caught RuntimeError)
    tampered_records = tmp_path / "tampered_records"
    shutil.copytree(RECORDS_DIR, tampered_records)
    (tampered_records / "CHORUS_gates.txt").write_text("tampered\n", encoding="utf-8")
    monkeypatch.setattr(mod, "RECORDS_DIR", tampered_records)
    rc_tamper = mod.main(["--splits", "diagnostic"])
    assert rc_tamper == 1


def test_recomputed_split_diagnostic_and_held_out_scores_match_committed_archive_and_report(tmp_path):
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
    assert committed["benchmark_files_read"] == sorted([
        *EXPECTED_DIAGNOSTIC_FILES,
        "notes/v9_recall_benchmark_v1_20261202_split/chorus_adjudication_v1.held_out.yaml",
        "notes/v9_recall_benchmark_v1_20261202_split/cm4ai_adjudication_v1.held_out.yaml",
    ])

    chorus_rc = committed["phase3_rep1"]["CHORUS"]["report_claims_check"]
    cm4ai_rc = committed["phase3_rep1"]["CM4AI"]["report_claims_check"]
    assert chorus_rc["instrument"].startswith("v8+no-removals-sentinel")
    assert cm4ai_rc["instrument"].startswith("v8+no-removals-sentinel")
    assert chorus_rc["no_removals_sentinel"] is True and chorus_rc["claims_checked"] == 1 and chorus_rc["findings"] == []
    assert cm4ai_rc["no_removals_sentinel"] is True and cm4ai_rc["claims_checked"] == 2 and cm4ai_rc["findings"] == []

    # Cross-check report markdown against committed JSON values
    report_text = (CERT_DIR / "PHASE3_SINGLE_REP_CERTIFICATION_REPORT.md").read_text(encoding="utf-8")
    assert "`no_removals_sentinel: true`, `claims_checked: 1`, `findings: []`" in report_text
    assert "`no_removals_sentinel: true`, `claims_checked: 2`, `findings: []`" in report_text
    assert "`28` / `123`" in report_text
    assert "`40` / `678`" in report_text
    assert "`v10_arch` 1/2 other-slot" in report_text
    assert committed["phase3_rep1"]["CHORUS"]["telemetry"] == {"top_slots_excl_caveats": 28, "raw_leaves": 123}
    assert committed["phase3_rep1"]["CM4AI"]["telemetry"] == {"top_slots_excl_caveats": 40, "raw_leaves": 678}
    assert committed["phase3_rep1"]["CHORUS"]["metrics_by_split"]["diagnostic"]["recall"]["auto_confirmed"] == 15
    assert committed["phase3_rep1"]["CM4AI"]["metrics_by_split"]["diagnostic"]["recall"]["auto_confirmed"] == 20
    assert committed["phase3_rep1"]["CHORUS"]["metrics_by_split"]["held_out"]["recall"]["auto_confirmed"] == 0
    assert committed["phase3_rep1"]["CM4AI"]["metrics_by_split"]["held_out"]["recall"]["auto_confirmed"] == 1
