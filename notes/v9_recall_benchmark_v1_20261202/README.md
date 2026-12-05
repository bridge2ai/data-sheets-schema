# Phase 0 Source-Backed D4D Recall, Placement & Precision Diagnostic Benchmark (`v1`)

**Date:** 2026-12-02  
**Lineage:** Issue [#6524](https://github.com/bridge2ai/data-sheets-schema/issues/6524) / Draft PR [#6528](https://github.com/bridge2ai/data-sheets-schema/pull/6528) (`7d9f301dd48a0314f814439cc73727027aef2b39`) / Pinned `origin/main` (`936158f3925b4da5cb896f9d27e2c667e21f093a`)  
**Spend:** Zero model calls (strictly offline; no historical records, prompts, canonical selections, or prior evaluations modified).

---

## 1. Summary of Frozen Benchmark Artifacts

| Artifact | Purpose |
|---|---|
| `BENCHMARK_SPEC.md` | Protocol, 8-category closed disposition taxonomy, orthogonal metric denominators, strict diagnostic/held-out separation, release-identity and `disallowed_slots` semantics, adopted owner HSR policy (2026-12-02), and automation limits. |
| `baseline_evidence.json` | Reproducible cross-arm trajectory (11 cohorts, 125 pinned git blobs), exact PR #6528 transition buckets, complete runtime-v3 transcript metrics, 40-verdict content-review census across 15 release records, and induced LinkML schema diff (`2.0.0` vs `3.2.1`: 73 reachable classes, 98 induced `Dataset` slots, 43 nested classes with slot-metadata diffs, 0 class-metadata diffs, and 1 enum metadata diff — `DataStandardEnum.description`, with 0 added/removed/changed permissible values). |
| `chorus_adjudication_v1.yaml` | 41 adjudicated CHORUS items backed by 62 exact verbatim quotes verified against `CHORUS_preprocessed.txt` (8 chunks, 1,698 lines) and schema `3.2.1` (0 diagnostic/held-out line or 8-gram quote overlap). |
| `cm4ai_adjudication_v1.yaml` | 44 adjudicated CM4AI items backed by 85 exact verbatim quotes verified against `CM4AI_preprocessed.txt` (28 chunks, 7,866 lines) and schema `3.2.1` (0 diagnostic/held-out line or 8-gram quote overlap). |
| `benchmark_v1_baseline_scores.json` | Machine-assisted (**non-certifying**) diagnostic-split-only per-item pre-scores across historical cohorts (`v8_api`, `v9_api_canary`, `v10_api_archived`, `v9_agentic_22b`, `v9_release_25c`). |
| `manifest.json` | Deterministic SHA-256 freeze manifest covering all Benchmark v1 data/docs, executable verification/scoring scripts, regression tests (`source: working_tree`), and pinned adjudication authorities at `MAIN_COMMIT` `936158f39` (`source: git_commit` — `data_sheets_schema_all.yaml` `3.2.1`, `source_manifest.yaml`, `notes/adjudication_rulings_2026-09-01.md`). |

### Verified Benchmark Denominators

| Project | Total Items | Verbatim Quotes | Diag/Held Overlap (Lines / 8-grams) | Diagnostic Recall | Diagnostic Placement | Diagnostic Neg-Traps | Disputed (Excluded) | Unresolved (Excluded) | Held-Out Recall (Placement) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **CHORUS** | 41 | 62 | 0 / 0 | 24 | 20 | 8 | 5 | 1 | 3 (1) |
| **CM4AI** | 44 | 85 | 0 / 0 | 25 | 22 | 7 | 6 | 2 | 4 (2) |
| **Total** | **85** | **147** | **0 / 0** | **49** | **42** | **15** | **11** | **3** | **7 (3)** |

---

## 2. Diagnostic-Split Baseline Pre-Scores (Non-Certifying)

> **Important limitation:** The counts below come from deterministic cue/path pre-scoring (`scripts/adhoc/verify_and_score_benchmark_v1_20261202.py`, `certifying: false`, `--splits diagnostic` only). Automated lexical/path checks cannot certify semantic entailment, exact temporal/status qualification, or subtle scope attribution. Conditional-on-status matches (`rev_st`), unverified other-slot mentions (`rev_oth`), and disallowed-slot hits (`disall`) are reported separately from `auto_confirmed` recall rather than counted as positive hits. Final Phase 1 and Phase 3 pass/fail decisions require **blinded claim-level human/adjudicator review** over the per-item outputs. Held-out items are **not** evaluated or analyzed here.

### CHORUS (`referent_id: https://chorus4ai.org/`, diagnostic split only)

| Cohort | Reps | Referent Match | Auto-Confirmed Recall (`/24`) | Needs Review (`st / oth / disall`) | Absent | Auto-Confirmed Placement (`/20`, +`rev_c`) | Neg-Trap Avoidance (`/8`) | Triggered Traps |
|---|---:|---:|---:|---|---:|---|---:|---|
| `v8_api` (Opus 5, API v8) | 3 | 3/3 | 18 | `3 / 0–1 / 1–2` | 0–2 | 15–17 (+2) | 4/8 | `N01`, `N02`, `N03`, `N04` (all 3 reps) |
| `v9_api_canary` (Opus 5, API v9) | 1 | 1/1 | 16 | `4 / 0 / 1` | 3 | 15 (+1) | 7/8 | `N07` |
| `v10_api_archived` (Opus 5, API v10) | 2 | 2/2 | 13–17 | `3–4 / 2–3 / 1–2` | 0–3 | 8–9 (+2) | 7–8/8 | `N08` (20a only) |
| `v9_agentic_22b` (Opus 5.5, CC v9) | 3 | 3/3 | 14–16 | `2–3 / 1–4 / 0–1` | 2–6 | 6–8 (+1–2) | 6–8/8 | `N06`, `N08` (rep2) |
| `v9_release_25c` (Fable 5.2, CC v9) | 3 | 3/3 | 13–17 | `3–4 / 0–3 / 1` | 3 | 5–11 (+2) | 5–7/8 | `N06` (rep1, rep2), `N07` (rep2, rep3), `N08` (rep2) |

### CM4AI (`referent_id: https://cm4ai.org/`, diagnostic split only)

| Cohort | Reps | Referent Match | Auto-Confirmed Recall (`/25`) | Needs Review (`st / oth / disall`) | Absent | Auto-Confirmed Placement (`/22`, +`rev_c`) | Neg-Trap Avoidance (`/7`) | Triggered Traps |
|---|---:|---:|---:|---|---:|---|---:|---|
| `v8_api` (Opus 5, API v8) | 3 | 0/3 (`HIGT4C` root) | 17–22 | `1 / 1–4 / 0` | 1–3 | 14–19 (+1) | 4–5/7 | `N04` (3/3), `N05` (rep1), `N06` (3/3), `N07` (rep2) |
| `v9_agentic_22b` (Opus 5.5, CC v9) | 3 | 3/3 | 18–20 | `1–2 / 2–4 / 0` | 1–2 | 15–17 (+1–2) | 7/7 | None |
| `v9_release_25c` (Fable 5.2, CC v9) | 3 | 3/3 | 18–21 | `2 / 0–2 / 0` | 1–4 | 15–18 (+2) | 6–7/7 | `N06` (rep3 — matches independent review `rule-06`) |

### Preliminary Diagnostic Pre-Score Observations (Pending Blinded Review)

1. **Higher negative-trap avoidance in v9, with specific remaining traps to target:** Automated trap detectors flag fewer inference/scope traps in v9 cohorts than in `v8_api` (`5–8/8` vs `4/8` on CHORUS; `6–7/7` vs `4–5/7` on CM4AI) while shifting CM4AI from single-release `HIGT4C` roots (`0/3`) to the overarching `https://cm4ai.org/` referent (`3/3`). On CHORUS, however, `v9_release_25c` still triggers `CHORUS-N06` (route-only `distribution_formats` without `format`/`media_type`, Ruling 16) in 2/3 replicates, `CHORUS-N07` (future Cohort 2 start date in `existing_uses`, Ruling 36) in 2/3, and `CHORUS-N08` (merged `raw_data_sources`) in 1/3, plus `disallowed_slot_hit` on `CHORUS-024` (`labeling_strategies` for future `"will label data"`, Ruling 38) in 3/3 replicates.
2. **CM4AI diagnostic pre-scores point primarily to structural relocation plus bounded diagnostic omissions:** Under normalized release-identity-enforced scoring, `v9_release_25c` retains `18–21/25` auto-confirmed diagnostic recall (+2 conditional items needing status review) and `15–18/22` auto-confirmed structured placement (+2 conditional candidates). Diagnostic items flagged as absent or unverified in `v9_release_25c` include `CM4AI-002` (`2025-02-27` absent in rep1), `CM4AI-010` (chromatin modifiers / metabolic enzymes absent in rep1 and rep3), `CM4AI-019` (Depositor `Niestroy, Justin` absent in 3/3), `CM4AI-020` (Administration-directives notice absent in rep1 and rep3), and `CM4AI-007` (unverified in rep2 because single-release `HIGT4C` `doi` was placed at root under an overarching `https://cm4ai.org/` `id` rather than under `resources[]`).
3. **CHORUS pre-scores show the sharpest structured-placement drop between API v9 and Claude Code v9:** In pre-scoring, `v9_api_canary` reaches `15/20` (+1 conditional) structured placement at `7/8` trap avoidance, whereas `v9_agentic_22b` scores `6–8/20` and `v9_release_25c` scores `5–11/20`. Many source-backed CHORUS facts (`subpopulations`, `known_limitations`, `confidential_elements`, `sensitive_elements`, `acquisition_methods`, `raw_data_sources`, `data_collectors`) shift to prose or other slots, while `CHORUS-005` (`extension_mechanism` / discussion routes) and `CHORUS-012` (GitHub / Google Form site status-update reporting procedure, Ruling 2) are absent across all 3 `v9_release_25c` replicates. Blinded claim-level review in Phase 1 is required to confirm whether these pre-score gaps reflect true recall/placement losses under controlled model/runtime runs.

---

## 3. Reproducing Verification & Tests

```bash
# 1. Reproduce pinned baseline evidence (125 git blobs, 40 adverse verdicts, induced schema + enum metadata diff)
# Note: requires draft PR #6528 commit 7d9f301dd locally (run `git fetch origin pull/6528/head` if absent);
# commands 2 and 3 depend only on MAIN_COMMIT (936158f39, ancestor of main) and frozen baseline_evidence.json.
python scripts/adhoc/verify_phase0_baseline_evidence_20261202.py

# 2. Verify pinned authorities, all 147 verbatim quotes, zero diag/held overlap, and diagnostic pre-scores
python scripts/adhoc/verify_and_score_benchmark_v1_20261202.py --projects CHORUS CM4AI

# 3. Run regression and adversarial unit tests for Benchmark v1 integrity, scoring, anti-leakage, and freeze manifest
pytest tests/test_phase0_recall_benchmark_v1.py
```

---

## 4. Anti-Leakage Boundary

All files in `notes/v9_recall_benchmark_v1_20261202/` sit outside `data/preprocessed/`, `src/download/prompts/`, and `.claude/`. Generation pipelines must never read, grep, or cite this directory. Strictly disjoint `split: held_out` items (3 CHORUS, 4 CM4AI) plus held-out projects (`VOICE`, `AI_READI`, `VOICE_PEDIATRIC`) are excluded from default scoring and reserved for Phase 3 validation.
