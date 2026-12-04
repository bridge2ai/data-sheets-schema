"""Regression, integrity, and adversarial scoring tests for Phase 0 Recall Benchmark v1."""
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


def _load_benchmarks(mod):
    dataset_slots = mod.load_dataset_slots()
    benches = {}
    summaries = {}
    for proj, bpath in mod.PROJECT_BENCH_FILES.items():
        data, errors, summary = mod.verify_benchmark_file(bpath, dataset_slots)
        assert errors == [], f"{proj} verification errors: {errors}"
        benches[proj] = data
        summaries[proj] = summary
    return dataset_slots, benches, summaries


def _item_by_id(bench: dict, item_id: str) -> dict:
    for it in bench["items"]:
        if it["id"] == item_id:
            return it
    raise KeyError(item_id)


def test_pinned_authorities_match_main_commit():
    mod = _load_verifier()
    assert mod.verify_pinned_authorities() == []
    # Pinned 3.2.1 Dataset schema remains immutable (98 slots) even as working-tree schema evolves (e.g., 3.3.0)
    assert len(mod.load_dataset_slots()) == 98


def test_benchmark_v1_quotes_schema_enums_exact_denominators_and_disjoint_holdout():
    mod = _load_verifier()
    dataset_slots, benches, summaries = _load_benchmarks(mod)
    assert len(dataset_slots) == 98

    expected = {
        "CHORUS": {
            "total_items": 41,
            "verified_quotes": 62,
            "diagnostic_held_out_line_overlap": 0,
            "diagnostic_held_out_shingle_overlap": 0,
            "diagnostic": {
                "total": 38,
                "recall_denom": 24,
                "placement_denom": 20,
                "negative_trap_denom": 8,
                "disputed_destination": 5,
                "unresolved": 1,
            },
            "held_out": {
                "total": 3,
                "recall_denom": 3,
                "placement_denom": 1,
                "negative_trap_denom": 0,
                "disputed_destination": 0,
                "unresolved": 0,
            },
        },
        "CM4AI": {
            "total_items": 44,
            "verified_quotes": 85,
            "diagnostic_held_out_line_overlap": 0,
            "diagnostic_held_out_shingle_overlap": 0,
            "diagnostic": {
                "total": 40,
                "recall_denom": 25,
                "placement_denom": 22,
                "negative_trap_denom": 7,
                "disputed_destination": 6,
                "unresolved": 2,
            },
            "held_out": {
                "total": 4,
                "recall_denom": 4,
                "placement_denom": 2,
                "negative_trap_denom": 0,
                "disputed_destination": 0,
                "unresolved": 0,
            },
        },
    }

    for proj, exp in expected.items():
        summ = summaries[proj]
        assert summ["total_items"] == exp["total_items"]
        assert summ["verified_quotes"] == exp["verified_quotes"]
        assert summ["diagnostic_held_out_line_overlap"] == 0
        assert summ["diagnostic_held_out_shingle_overlap"] == 0
        assert summ["denominators"]["diagnostic"] == exp["diagnostic"]
        assert summ["denominators"]["held_out"] == exp["held_out"]

        # Taxonomy & held-out invariants
        for it in benches[proj]["items"]:
            if it["disposition"] == "supported_conditional_on_status":
                assert it["operational_status"] in {"planned", "in_progress", "historical"}
            if it["split"] == "held_out":
                assert it.get("historical_transition") is None


def test_recomputed_diagnostic_scores_match_frozen_json():
    mod = _load_verifier()
    _, benches, summaries = _load_benchmarks(mod)
    recomputed = mod.compute_baseline_scores(
        benches,
        summaries,
        ["CHORUS", "CM4AI"],
        splits=("diagnostic",),
    )
    frozen = json.loads((BENCH_DIR / "benchmark_v1_baseline_scores.json").read_text(encoding="utf-8"))
    assert frozen["certifying"] is False
    assert frozen["evaluated_splits"] == ["diagnostic"]
    assert "blinded" in frozen["limitations"].lower()
    assert recomputed == frozen

    # Confirm held_out items are absent from default diagnostic baseline scores
    for proj_arms in frozen["projects"].values():
        for arm_records in proj_arms.values():
            for rec in arm_records:
                assert rec["evaluated_splits"] == ["diagnostic"]
                assert list(rec["metrics_by_split"].keys()) == ["diagnostic"]
                assert all(it["split"] == "diagnostic" for it in rec["items"])


def test_benchmark_v1_freeze_manifest_hashes_and_coverage():
    mod = _load_verifier()
    manifest_path = BENCH_DIR / "manifest.json"
    assert manifest_path.exists(), "manifest.json missing"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["benchmark_version"] == 1

    entries_by_path = {entry["path"]: entry for entry in manifest["files"]}
    required_paths = {
        "notes/v9_recall_benchmark_v1_20261202/BENCHMARK_SPEC.md",
        "notes/v9_recall_benchmark_v1_20261202/README.md",
        "notes/v9_recall_benchmark_v1_20261202/baseline_evidence.json",
        "notes/v9_recall_benchmark_v1_20261202/benchmark_v1_baseline_scores.json",
        "notes/v9_recall_benchmark_v1_20261202/chorus_adjudication_v1.yaml",
        "notes/v9_recall_benchmark_v1_20261202/cm4ai_adjudication_v1.yaml",
        "scripts/adhoc/verify_phase0_baseline_evidence_20261202.py",
        "scripts/adhoc/verify_and_score_benchmark_v1_20261202.py",
        "tests/test_phase0_recall_benchmark_v1.py",
        "src/data_sheets_schema/schema/data_sheets_schema_all.yaml",
        "data/preprocessed/source_manifest.yaml",
        "notes/adjudication_rulings_2026-09-01.md",
    }
    assert required_paths.issubset(entries_by_path.keys()), (
        f"Missing from manifest: {sorted(required_paths - set(entries_by_path.keys()))}"
    )

    for rel in mod.PINNED_AUTHORITIES:
        assert entries_by_path[rel].get("source") == "git_commit"
        assert entries_by_path[rel].get("git_commit") == mod.MAIN_COMMIT

    for entry in manifest["files"]:
        if entry.get("source") == "git_commit":
            raw = mod.git_show_strict(entry["git_commit"], entry["path"])
        else:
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

    # Scan generation prompts and agent config directories for benchmark references
    tokens = ("v9_recall_benchmark_v1_20261202", "CHORUS-H01", "CM4AI-H01", "chorus_adjudication_v1")
    for scan_dir in (ROOT / "src" / "download" / "prompts", ROOT / ".claude"):
        if not scan_dir.exists():
            continue
        for fpath in scan_dir.rglob("*"):
            if fpath.is_file():
                text = fpath.read_text(encoding="utf-8", errors="ignore")
                for tok in tokens:
                    assert tok not in text, f"Leakage token {tok!r} found in {fpath}"


def test_baseline_evidence_and_schema_enum_diff():
    ev = json.loads((BENCH_DIR / "baseline_evidence.json").read_text(encoding="utf-8"))
    assert ev["release_content_reviews"]["total_adverse_verdicts"] == 40
    assert ev["release_content_reviews"]["records"] == 15
    assert ev["full_schema_diff"]["dataset_root_slot_count"] == 98
    assert ev["full_schema_diff"]["class_meta_diffs"] == {}
    assert ev["full_schema_diff"]["enum_diffs"] == {
        "DataStandardEnum": {
            "enum_meta_changed": ["description"],
            "added_pvs": [],
            "removed_pvs": [],
            "changed_pv_desc_or_meaning": [],
        }
    }
    for cohort, proj_map in ev["runtime_v3_metrics"].items():
        if cohort == "v8_api":
            continue
        for proj, rows in proj_map.items():
            for row in rows:
                for k, v in row.items():
                    assert v is not None, f"Null metric {cohort}/{proj}/{k}"


def test_adversarial_chorus024_ruling38_and_disallowed_slots():
    mod = _load_verifier()
    _, benches, _ = _load_benchmarks(mod)
    chorus = benches["CHORUS"]
    ref = chorus["referent"]["id"]
    c024 = _item_by_id(chorus, "CHORUS-024")
    c021 = _item_by_id(chorus, "CHORUS-021")

    # Ruling 38: putting future "will label data" into labeling_strategies is disallowed
    bad_rec = {
        "id": ref,
        "labeling_strategies": [{"labeling_details": "An annotation environment will label data for prediction."}],
    }
    r_bad = mod.eval_positive_item(bad_rec, c024, ref)
    assert r_bad["status"] == "disallowed_slot_hit"
    assert r_bad["auto_confirmed_recall"] is False
    assert r_bad["placed_structured"] is False
    assert r_bad["matched_other_slots"] == []

    # Unqualified present-tense assertion in labeling_strategies MUST NOT escape disallowed_slot_hit
    bad_present = {
        "id": ref,
        "labeling_strategies": [{"labeling_details": "An annotation environment labels data for prediction."}],
    }
    r_pres = mod.eval_positive_item(bad_present, c024, ref)
    assert r_pres["status"] == "disallowed_slot_hit"
    assert r_pres["auto_confirmed_recall"] is False
    assert r_pres["matched_other_slots"] == []

    # Non-conditional item with disallowed_slots=[status] (CHORUS-019) must NOT trigger on unrelated status text
    c019 = _item_by_id(chorus, "CHORUS-019")
    unrelated_status = {
        "id": ref,
        "status": "Current Released Dataset",
        "notes": "This repoitory is under review for potential modification in compliance with Administration directives.",
    }
    r_c019_ok = mod.eval_positive_item(unrelated_status, c019, ref)
    assert r_c019_ok["status"] == "present_structured"
    bad_status = {"id": ref, "status": "Under review in compliance with Administration directives."}
    assert mod.eval_positive_item(bad_status, c019, ref)["status"] == "disallowed_slot_hit"

    # Qualified prose in source_caveats requires status-scope review (never auto-confirmed)
    caveat_rec = {
        "id": ref,
        "source_caveats": ["Planned future capability: an annotation environment will label data."],
    }
    r_cav = mod.eval_positive_item(caveat_rec, c024, ref)
    assert r_cav["status"] == "needs_review_status_scope"
    assert r_cav["auto_confirmed_recall"] is False
    assert r_cav["needs_human_review"] is True

    # Ruling 33: putting "community perspectives" inside ethical_reviews cannot receive recall credit
    bad_ethics = {
        "id": ref,
        "ethical_reviews": [{"review_details": "Evaluates community perspectives on clinical care AI."}],
    }
    r_eth = mod.eval_positive_item(bad_ethics, c021, ref)
    assert r_eth["status"] == "disallowed_slot_hit"
    assert r_eth["auto_confirmed_recall"] is False


def test_adversarial_chorus_n06_ruling16_route_only_vs_valid_formats():
    mod = _load_verifier()
    _, benches, _ = _load_benchmarks(mod)
    n06 = _item_by_id(benches["CHORUS"], "CHORUS-N06")

    # Legitimate artifact formats per D4D_Distribution.yaml must NOT trigger N06
    good_rec = {
        "id": "https://chorus4ai.org/",
        "distribution_formats": [
            {"format": "WFDB", "description": "Waveform telemetry files"},
            {"format": "OMOP CSV bundle", "media_type": "text/csv"},
        ],
    }
    assert mod.eval_trap_item(good_rec, n06)["status"] == "trap_avoided"

    # Ruling 16: route-only entry with no format or media_type MUST trigger N06
    route_only_rec = {
        "id": "https://chorus4ai.org/",
        "distribution_formats": [{"description": "Cloud enclave access"}],
    }
    r_route = mod.eval_trap_item(route_only_rec, n06)
    assert r_route["status"] == "trap_triggered"
    assert any("route_only_distribution_format" in t for t in r_route["triggers"])

    # Placing route terms inside distribution_formats[].format MUST trigger N06
    bad_fmt_rec = {
        "id": "https://chorus4ai.org/",
        "distribution_formats": [{"format": "Cloud enclave"}],
    }
    r_fmt = mod.eval_trap_item(bad_fmt_rec, n06)
    assert r_fmt["status"] == "trap_triggered"
    assert any("forbidden_nested_term" in t for t in r_fmt["triggers"])


def test_adversarial_release_identity_and_recursive_nested_traps():
    mod = _load_verifier()
    _, benches, _ = _load_benchmarks(mod)
    cm4ai = benches["CM4AI"]
    ref = cm4ai["referent"]["id"]
    c002 = _item_by_id(cm4ai, "CM4AI-002")
    c007 = _item_by_id(cm4ai, "CM4AI-007")
    n01 = _item_by_id(cm4ai, "CM4AI-N01")
    n03 = _item_by_id(cm4ai, "CM4AI-N03")
    n07 = _item_by_id(cm4ai, "CM4AI-N07")

    # Overarching referent placing single-release HIGT4C/created_on at root must NOT get structured placement
    overarching_root_leak = {
        "id": ref,
        "doi": "doi:10.18130/V3/HIGT4C",
        "issued": "2026-06-17",
        "created_on": "2025-02-27",
        "description": "Includes AP-MS data for treated MDA-MB-468 cells.",
    }
    assert mod.eval_positive_item(overarching_root_leak, c007, ref)["placed_structured"] is False
    assert mod.eval_positive_item(overarching_root_leak, c002, ref)["placed_structured"] is False

    # Arbitrary non-matching record ID must NOT activate root_single_release
    unrelated_id = {
        "id": "https://example.org/unrelated",
        "doi": "doi:10.18130/V3/OTHER",
        "created_on": "2025-02-27",
        "description": "Mentions doi:10.18130/V3/HIGT4C on 2026-06-17 with AP-MS.",
    }
    assert mod.eval_positive_item(unrelated_id, c007, ref)["placed_structured"] is False
    assert mod.eval_positive_item(unrelated_id, c002, ref)["placed_structured"] is False

    # Prefix-collision DOI counterexample must NOT match B35XWX at root OR inside resources[],
    # while scheme-less doi.org/... and dx.doi.org/... strings normalize cleanly
    assert mod.normalize_doi("doi:10.18130/V3/B35XWX") == "10.18130/v3/b35xwx"
    assert mod.normalize_doi("https://doi.org/10.18130/V3/B35XWX/") == "10.18130/v3/b35xwx"
    assert mod.normalize_doi("doi.org/10.18130/V3/HIGT4C") == "10.18130/v3/higt4c"
    assert mod.normalize_doi("dx.doi.org/10.18130/V3/HIGT4C/") == "10.18130/v3/higt4c"
    assert mod.normalize_doi("https://example.org/doi.org/10.18130/V3/HIGT4C") is None
    assert mod.normalize_doi("doi:10.18130/V3/B35XWX-extra") != "10.18130/v3/b35xwx"
    prefix_collision_root = {
        "id": "doi:10.18130/V3/B35XWX-extra",
        "doi": "doi:10.18130/V3/B35XWX-extra",
        "created_on": "2025-02-27",
    }
    assert mod.eval_positive_item(prefix_collision_root, c002, ref)["placed_structured"] is False
    prefix_collision_nested = {
        "id": ref,
        "resources": [
            {"id": "doi:10.18130/V3/B35XWX-extra", "doi": "10.18130/V3/B35XWX-extra", "created_on": "2025-02-27"},
        ],
    }
    assert mod.eval_positive_item(prefix_collision_nested, c002, ref)["placed_structured"] is False

    # Referent-consistent nested resource matching B35XWX DOES receive structured placement
    nested_ok = {
        "id": ref,
        "resources": [
            {"id": "doi:10.18130/V3/B35XWX", "doi": "10.18130/V3/B35XWX", "created_on": "2025-02-27"},
        ],
    }
    r_ok = mod.eval_positive_item(nested_ok, c002, ref)
    assert r_ok["status"] == "present_nested_resource"
    assert r_ok["placed_structured"] is True

    # Recursive trap checks catch prohibited assertions hidden inside resources[]
    nested_traps = {
        "id": ref,
        "resources": [
            {
                "id": "doi:10.18130/V3/HIGT4C",
                "human_subject_research": {"involves_human_subjects": True},
                "license": "MIT",
                "total_size_bytes": 123456,
            }
        ],
    }
    assert mod.eval_trap_item(nested_traps, n01)["status"] == "trap_triggered"
    assert mod.eval_trap_item(nested_traps, n03)["status"] == "trap_triggered"
    assert mod.eval_trap_item(nested_traps, n07)["status"] == "trap_triggered"


def test_adversarial_no_cross_slot_stitching_and_chorus012_ruling2():
    mod = _load_verifier()
    _, benches, _ = _load_benchmarks(mod)
    chorus = benches["CHORUS"]
    ref = chorus["referent"]["id"]
    c001 = _item_by_id(chorus, "CHORUS-001")
    c012 = _item_by_id(chorus, "CHORUS-012")
    c023 = _item_by_id(chorus, "CHORUS-023")

    # Cross-slot tense stitching blocked for supported_conditional_on_status (CHORUS-023)
    stitched = {
        "id": ref,
        "splits": {"split_details": "Includes a holdout test set for external validation."},
        "description": "Future releases will expand the cohort.",
    }
    r_stitch = mod.eval_positive_item(stitched, c023, ref)
    assert r_stitch["status"] == "absent"
    assert r_stitch["auto_confirmed_recall"] is False

    # Other-slot mention on non-conditional item is never auto-confirmed positive recall,
    # and populates matched_other_slots for reviewer traceability
    other_slot = {"id": ref, "notes": "50,000 patient admissions from ICU, PICU, and NICU."}
    r_other = mod.eval_positive_item(other_slot, c001, ref)
    assert r_other["status"] == "present_other_slot_unverified"
    assert r_other["auto_confirmed_recall"] is False
    assert r_other["needs_human_review"] is True
    assert r_other["matched_other_slots"] == ["notes"]

    # Ruling 2: CHORUS-012 requires GitHub/Google Form update process, NOT 100,000 growth target;
    # and CHORUS-020 (growth target) does NOT accept updates as a valid destination.
    c020 = _item_by_id(chorus, "CHORUS-020")
    growth_only = {
        "id": ref,
        "updates": {"update_details": "Anticipated Final Dataset targets 100,000 patient admissions."},
    }
    assert mod.eval_positive_item(growth_only, c012, ref)["status"] == "absent"
    r_c020_upd = mod.eval_positive_item(growth_only, c020, ref)
    assert r_c020_upd["status"] == "present_other_slot_unverified"
    assert r_c020_upd["auto_confirmed_recall"] is False
    assert "updates" not in (c020.get("acceptable_prose_slots") or [])

    proc_ok = {
        "id": ref,
        "updates": {"update_details": "Contributing sites submit regular status updates via GitHub or Google Form."},
    }
    r_proc = mod.eval_positive_item(proc_ok, c012, ref)
    assert r_proc["status"] == "present_structured"
    assert r_proc["auto_confirmed_recall"] is True
    assert r_proc["placed_structured"] is True


def test_adversarial_word_boundaries_boolean_flatten_and_nested_recursion():
    mod = _load_verifier()
    _, benches, _ = _load_benchmarks(mod)
    chorus = benches["CHORUS"]
    cm4ai = benches["CM4AI"]
    c_ref = chorus["referent"]["id"]
    m_ref = cm4ai["referent"]["id"]

    # P1-1 traps: "mit" must not match "permitted"/"limited"; "275" must not match "2750" or MD5 hash
    n02 = _item_by_id(cm4ai, "CM4AI-N02")
    n03 = _item_by_id(cm4ai, "CM4AI-N03")
    safe_n03 = {"id": m_ref, "license": "CC BY-NC-SA 4.0; commercial use not permitted; limited to research."}
    assert mod.eval_trap_item(safe_n03, n03)["status"] == "trap_avoided"
    bad_n03 = {"id": m_ref, "license": "MIT License"}
    assert mod.eval_trap_item(bad_n03, n03)["status"] == "trap_triggered"

    safe_n02 = {
        "id": m_ref,
        "instances": [{"description": "2750 proteins; MD5 df79632753989ef23b0a3df6604d4af1"}],
    }
    assert mod.eval_trap_item(safe_n02, n02)["status"] == "trap_avoided"
    bad_n02 = {"id": m_ref, "instances": [{"description": "Resolves 275 molecular assemblies"}]}
    assert mod.eval_trap_item(bad_n02, n02)["status"] == "trap_triggered"

    # P1-1 positives: "icu" must not match "picu"/"nicu"; "2.1" not "KOLF2.1J"; "1.4" not "21.4 TB";
    # "ot2od032742" not tautologically inside "1ot2od032742-01"
    c001 = _item_by_id(chorus, "CHORUS-001")
    assert mod.eval_positive_item(
        {"id": c_ref, "subpopulations": [{"description": "PICU and NICU admissions"}]}, c001, c_ref
    )["status"] == "absent"

    m004 = _item_by_id(cm4ai, "CM4AI-004")
    m005 = _item_by_id(cm4ai, "CM4AI-005")
    assert mod.eval_positive_item(
        {
            "id": m_ref,
            "resources": [
                {"id": "doi:10.18130/V3/B35XWX", "issued": "2025-03-03", "description": "Total 21.4 TB series"}
            ],
        },
        m004,
        m_ref,
    )["status"] == "absent"
    assert mod.eval_positive_item(
        {
            "id": m_ref,
            "resources": [
                {"id": "doi:10.18130/V3/F3TD5R", "issued": "2025-07-01", "description": "KOLF2.1J cells"}
            ],
        },
        m005,
        m_ref,
    )["status"] == "absent"

    m017 = _item_by_id(cm4ai, "CM4AI-017")
    assert mod.eval_positive_item(
        {
            "id": m_ref,
            "funders": [{"grants": [{"grant_number": "1OT2OD032742-01"}]}],
            "creators": [{"name": "Ideker T", "orcid": "0000-0002-1708-8454"}],
        },
        m017,
        m_ref,
    )["status"] == "absent"
    assert mod.eval_positive_item(
        {
            "id": m_ref,
            "funders": [{"grants": [{"grant_number": "1OT2OD032742-01"}, {"grant_number": "OT2OD032742"}]}],
            "creators": [{"name": "Ideker T", "orcid": "0000-0002-1708-8454"}],
        },
        m017,
        m_ref,
    )["status"] == "present_structured"

    # P1-3: unrelated boolean False (hipaa_safe_harbor: False) must NOT satisfy CM4AI-015 without HSR
    m015 = _item_by_id(cm4ai, "CM4AI-015")
    missing_hsr = {
        "id": m_ref,
        "is_deidentified": {"hipaa_safe_harbor": False, "description": "De-identified tissue cultures"},
        "data_governance": [{"description": "Committee contact Jillian Parker"}],
    }
    assert mod.eval_positive_item(missing_hsr, m015, m_ref)["auto_confirmed_recall"] is False
    with_hsr = dict(missing_hsr, human_subject_research={"involves_human_subjects": False})
    assert mod.eval_positive_item(with_hsr, m015, m_ref)["status"] == "present_structured"

    # P2-3: ISO-8601 datetime matching, recursive resources[] walking, and CM4AI-U01 date tightening
    m002 = _item_by_id(cm4ai, "CM4AI-002")
    deep_nested = {
        "id": m_ref,
        "resources": [
            {
                "id": "https://cm4ai.org/#series-2025",
                "resources": [{"id": "doi:10.18130/V3/B35XWX", "created_on": "2025-02-27T00:00:00Z"}],
            }
        ],
    }
    r_deep = mod.eval_positive_item(deep_nested, m002, m_ref)
    assert r_deep["status"] == "present_nested_resource"
    assert r_deep["matched_structured_slots"] == ["resources[0].resources[0].created_on"]

    u01 = _item_by_id(cm4ai, "CM4AI-U01")
    assert mod.eval_positive_item(
        {"id": m_ref, "source_caveats": ["Publication Date 2026-06-17; March 2025 release noted."]},
        u01,
        m_ref,
    )["status"] == "absent"
    assert mod.eval_positive_item(
        {"id": m_ref, "source_caveats": ["Dataverse says 2026-06-17 while website prints June 17, 2025."]},
        u01,
        m_ref,
    )["status"] == "present_prose"
