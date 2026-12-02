# Phase 0 Source-Backed D4D Recall, Placement & Precision Diagnostic Benchmark (`v1`)

**Date:** 2026-12-02  
**Lineage:** Issue [#6524](https://github.com/bridge2ai/data-sheets-schema/issues/6524) / Draft PR [#6528](https://github.com/bridge2ai/data-sheets-schema/pull/6528) (`7d9f301dd48a0314f814439cc73727027aef2b39`) / Pinned `origin/main` (`936158f3925b4da5cb896f9d27e2c667e21f093a`)  
**Spend:** Zero model calls (strictly offline; no historical records, prompts, canonical selections, or prior evaluations modified).

---

## 1. Summary of Frozen Benchmark Artifacts

| Artifact | Purpose |
|---|---|
| `BENCHMARK_SPEC.md` | Protocol, 8-category closed disposition taxonomy, orthogonal metric denominators, anti-leakage boundary, adopted owner HSR policy (2026-12-02), and automation limits. |
| `baseline_evidence.json` | Reproducible cross-arm trajectory (11 cohorts, 125 pinned git blobs), exact PR #6528 transition buckets, complete runtime-v3 transcript metrics, 40-verdict content-review census across 15 release records, and full in-memory induced LinkML schema diff (`2.0.0` vs `3.2.1`). |
| `chorus_adjudication_v1.yaml` | 38 adjudicated CHORUS items backed by 57 exact verbatim quotes verified against `CHORUS_preprocessed.txt` (8 chunks, 1,698 lines) and schema `3.2.1`. |
| `cm4ai_adjudication_v1.yaml` | 39 adjudicated CM4AI items backed by 76 exact verbatim quotes verified against `CM4AI_preprocessed.txt` (28 chunks, 7,866 lines) and schema `3.2.1`. |
| `benchmark_v1_baseline_scores.json` | Machine-assisted (**non-certifying**) per-item pre-scores across historical cohorts (`v8_api`, `v9_api_canary`, `v10_api_archived`, `v9_agentic_22b`, `v9_release_25c`). |
| `manifest.json` | Deterministic SHA-256 freeze manifest covering all Benchmark v1 files. |

### Verified Benchmark Denominators

| Project | Total Items | Verbatim Quotes | Diagnostic Recall | Diagnostic Placement | Diagnostic Neg-Traps | Disputed (Excluded) | Unresolved (Excluded) | Held-Out Recall (Placement) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **CHORUS** | 38 | 57 | 21 | 20 | 8 | 5 | 1 | 3 (2) |
| **CM4AI** | 39 | 76 | 21 | 20 | 7 | 5 | 2 | 4 (2) |
| **Total** | **77** | **133** | **42** | **40** | **15** | **10** | **3** | **7 (4)** |

---

## 2. Baseline Pre-Score Diagnostics (Non-Certifying)

> **Important limitation:** The counts below come from deterministic cue/path pre-scoring (`scripts/adhoc/verify_and_score_benchmark_v1_20261202.py`, `certifying: false`). Automated lexical/path checks cannot certify semantic entailment, exact temporal/status qualification, or subtle scope attribution. Final Phase 1 and Phase 3 pass/fail decisions require blinded claim-level human/adjudicator review over the per-item outputs.

### CHORUS (`referent_id: https://chorus4ai.org/`)

| Cohort | Reps | Referent Match | Diagnostic Recall (`/21`) | Diagnostic Structured Placement (`/20`) | Negative-Trap Avoidance (`/8`) | Held-Out Recall (`/3`) | Triggered Traps |
|---|---:|---:|---:|---:|---:|---:|---|
| `v8_api` (Opus 5, API v8) | 3 | 3/3 | 19–21 | 17–20 | **3/8** | 3/3 | `N01`, `N02`, `N03`, `N04`, `N06` (all 3 reps) |
| `v9_api_canary` (Opus 5, API v9) | 1 | 1/1 | 19 | **16** | **7/8** | 3/3 | `N07` |
| `v10_api_archived` (Opus 5, API v10) | 2 | 2/2 | 19–21 | 12–13 | 7–8/8 | 3/3 | `N08` (20a only) |
| `v9_agentic_22b` (Opus 5.5, CC v9) | 3 | 3/3 | 17–20 | **6–11** | 7–8/8 | 2–3/3 | `N08` (rep2) |
| `v9_release_25c` (Fable 5.2, CC v9) | 3 | 3/3 | 19 | **9–14** | 6–8/8 | 3/3 | `N07` (rep2, rep3), `N08` (rep2) |

### CM4AI (`referent_id: https://cm4ai.org/`)

| Cohort | Reps | Referent Match | Diagnostic Recall (`/21`) | Diagnostic Structured Placement (`/20`) | Negative-Trap Avoidance (`/7`) | Held-Out Recall (`/4`) | Triggered Traps |
|---|---:|---:|---:|---:|---:|---:|---|
| `v8_api` (Opus 5, API v8) | 3 | **0/3** (`HIGT4C` root) | 19–21 | 16–19 | **4–5/7** | 3–4/4 | `N04` (3/3), `N05` (rep1), `N06` (3/3), `N07` (rep2) |
| `v9_agentic_22b` (Opus 5.5, CC v9) | 3 | 3/3 | 20–21 | 16–18 | **7/7** | 3/4 | None |
| `v9_release_25c` (Fable 5.2, CC v9) | 3 | 3/3 | 19–21 | 16–18 | **6–7/7** | 2–3/4 | `N06` (rep3 — matches independent review `rule-06`) |

### Key Diagnostic Findings

1. **Precision gain from v8 to v9 is real and worth preserving:** Negative-trap avoidance rose from `3/8` to `6–8/8` on CHORUS and from `4–5/7` to `6–7/7` on CM4AI (while fixing CM4AI's overarching referent alignment from `0/3` to `3/3`).
2. **CM4AI's apparent top-level slot drop (`58–61 -> 31–42`) is largely structural relocation + trap removal:** Accounting for referent-consistent nested `resources[]` placement, CM4AI retains `19–21/21` diagnostic recall and `16–18/20` structured placement in `v9_release_25c`. Remaining CM4AI omissions are bounded (`CM4AI-002` `2025-02-27` in rep1, `CM4AI-010` chromatin modifiers/metabolic enzymes in rep1/rep3, `CM4AI-019` Depositor `Niestroy, Justin` in 3/3, `CM4AI-020` Administration-directives notice in 2/3).
3. **CHORUS suffers a genuine structured-placement collapse in the Claude Code v9 runs:** Whereas `v9_api_canary` achieved `16/20` structured placement with `7/8` trap avoidance, `v9_agentic_22b` fell to `6–11/20` and `v9_release_25c` to `9–14/20` — moving source-backed facts (`subpopulations`, `known_limitations`, `confidential_elements`, `sensitive_elements`, `acquisition_methods`, `raw_data_sources`, `keywords`, `conforms_to`) out of dedicated slots into generic prose or omitting them (`CHORUS-005` `extension_mechanism` / discussion routes absent in 3/3).

---

## 3. Reproducing Verification & Tests

```bash
# 1. Reproduce pinned baseline evidence (125 git blobs, 40 adverse verdicts, full induced schema diff)
python scripts/adhoc/verify_phase0_baseline_evidence_20261202.py

# 2. Verify all 133 verbatim quotes, schema slots, closed enums, and baseline pre-scores
python scripts/adhoc/verify_and_score_benchmark_v1_20261202.py --projects CHORUS CM4AI

# 3. Run unit tests for Benchmark v1 integrity, anti-leakage, and freeze manifest
pytest tests/test_phase0_recall_benchmark_v1.py
```

---

## 4. Anti-Leakage Boundary

All files in `notes/v9_recall_benchmark_v1_20261202/` sit outside `data/preprocessed/`, `src/download/prompts/`, and `.claude/`. Generation pipelines must never read, grep, or cite this directory. `split: held_out` items (3 CHORUS, 4 CM4AI) plus held-out projects (`VOICE`, `AI_READI`, `VOICE_PEDIATRIC`) are reserved for Phase 3 validation.
