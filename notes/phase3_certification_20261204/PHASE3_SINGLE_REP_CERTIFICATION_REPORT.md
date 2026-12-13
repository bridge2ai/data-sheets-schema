# Phase 3 Single-Replicate Certification Report (`--splits diagnostic held_out`)

**Date:** 2026-12-04 (archival split-verifier port 2026-12-11)  
**Status:** Archival historical record on Schema `3.2.1` / pre-December bundles (superseded operationally by Schema `3.3.0`, December 2026 refreshed bundles, the PR #6666 manifest-driven release driver, and Benchmark v2 in PR #6752).  
**Scope:** Single-replicate certification (`n = 1` per project) on completed Phase 3 `rep1` CHORUS and CM4AI runs (`2026-12-02p3_claude-fable-5-2-claudecode-generic-v9_rep1`, generated on isolated commit `d0d1f538e37db58de5a584c7f6072e4c5f76d795` with zero benchmark/report files present on disk; preserved byte-for-byte with SHA-256 verification from `612fcf013`).  
**Benchmark Authority:** Frozen Benchmark v1 (`notes/v9_recall_benchmark_v1_20261202/`, merged via PR [#6533](https://github.com/bridge2ai/data-sheets-schema/pull/6533), split per Issue #6551 / PR [#6712](https://github.com/bridge2ai/data-sheets-schema/pull/6712) under `notes/v9_recall_benchmark_v1_20261202_split/`) + Release-Pipeline Upgrades (merged via PR [#6539](https://github.com/bridge2ai/data-sheets-schema/pull/6539)).  
**Scorer & JSON Output:** `scripts/adhoc/score_phase3_certification_20261204.py` (using PR #6712's split-file read-scope verifier `scripts/adhoc/verify_and_score_benchmark_v1_20261209.py` with explicit `--allow-held-out` and `--held-out-file PROJECT=PATH`) → `notes/phase3_certification_20261204/phase3_diagnostic_and_held_out_scores.json`.

---

## 1. Executive Verdict (Minto Summary)

**Verdict: PARTIAL / CONDITIONAL PASS — full operational, provenance, and precision-gate recovery (`100%` receipts, `0` permission denials, `15/15` negative traps avoided, `0` disallowed-slot hits) and strong diagnostic recall/placement (`91.7%` CHORUS / `96.0%` CM4AI human-verified diagnostic recall), BUT unsealed one-shot held-out recall remains flat at `0/3` (CHORUS) and `1/4` (CM4AI), matching `v9_release_25c` rather than improving long-tail ecosystem coverage.**

1. **Operational, Provenance & Precision Gates — CLEAR PASS:** Both runs passed every recorded validation gate (`GATES: PASS`), read `100%` of source chunks and lines (`8/8` / `1,698` CHORUS; `28/28` / `7,866` CM4AI), achieved `100%` receipt coverage (`102/102` CHORUS; `577/577` CM4AI) and `100%` verified snippets (`89/89`; `340/340`) with `0` permission denials (per `612fcf013` stream inventory), satisfied live `report_claims` (`v8+no-removals-sentinel`: `no_removals_sentinel: true`, `claims_checked: 1` CHORUS / `2` CM4AI, `0` findings), avoided **`15/15` negative traps** (`8/8` CHORUS, `7/7` CM4AI), and produced **`0` `disallowed_slot_hits`** (eliminating the `3/3` Ruling 38 `labeling_strategies` violations in `v9_release_25c`).
2. **Diagnostic Recall & Structured Placement — STRONG PASS (Human-Verified):**
   - **CHORUS `rep1`:** Machine pre-score `15/24` auto-confirmed recall and `11/20` (+`1` conditional) structured placement (tying `v9_release_25c`'s best replicate `11/20`, vs `25c` median `7/20`), rising to **`22/24` (`91.7%`) human-verified diagnostic recall** and **`12/20` verified structured placement** once tense-qualified conditional items (`CHORUS-020`, `021`, `022`) and deliberately tense-scoped items (`CHORUS-009`, `011`, `023`, `024`) are audited directly against the YAML. Only 2 diagnostic channel/sub-detail omissions remain (`CHORUS-005` GitHub discussions; `CHORUS-012` GitHub/Google Form channels).
   - **CM4AI `rep1`:** Machine pre-score `20/25` auto-confirmed recall and `18/22` (+`2` conditional) structured placement (tying `v9_release_25c`'s best replicate `18/22`, vs `25c` median `16/22`), rising to **`24/25` (`96.0%`) human-verified diagnostic recall** and **`21/22` (`95.5%`) human-verified structured placement** (`CM4AI-012` was fully populated in `known_limitations` and only missed the machine matcher due to parenthetical `"Computed (predicted) cell maps"` wording). Only 1 genuine omission (`CM4AI-019` Depositor role) and 1 placement miss (`CM4AI-003` cell lines placed in `subpopulations` rather than `raw_data_sources`) remain.
3. **One-Shot Held-Out Split — FLAT (`1/7` Combined; No Improvement Over `v9_release_25c`):**
   - **CHORUS held-out:** `0/3` recall (`0/1` placement) — genuine omissions on `CHORUS-H01` (Azure/web-app GitHub repos), `CHORUS-H02` (Collaborative Cloud Jupyter Notebooks / OHDSI stack), and `CHORUS-H03` (AI-LEARN curriculum / DSTC_MHRI).
   - **CM4AI held-out:** `1/4` recall (`1/2` placement) — **`CM4AI-H01` PASS** (29 verbatim controlled-vocabulary Dataverse keywords in `keywords`), genuine omissions on `CM4AI-H02` (Value Repository / Bridge2AI Open House Code of Conduct), `CM4AI-H03` (March 2024 CodeFest), and `CM4AI-H04` (Dataverse 9 metadata export formats).
   - Context: `CHORUS-H03` and `CM4AI-H04` scored **`0` across every historical arm ever run** (including `v8_api`), indicating portal-chrome / ecosystem periphery outside generic datasheet scope, whereas `CHORUS-H01`/`H02` and `CM4AI-H02`/`H03` were captured selectively by higher-breadth arms (`v8_api` or Opus 5.5 `v9_agentic_22b` r1), confirming that Fable 5.2 under `generic-v9` (`high` effort) remains conservative on peripheral ecosystem/training/governance items (`28` slots CHORUS, `40` slots CM4AI).

> **Anti-Contamination Boundary:** The 7 Benchmark v1 `held_out` items (`CHORUS-H01..H03`, `CM4AI-H01..H04`) are now **unsealed** and must **never** be used to tune prompts, playbooks, or validators. Any future iteration must certify against unexposed projects (`AI_READI`, `VOICE`, `VOICE_PEDIATRIC`) or a newly constructed v2 held-out split.

---

## 2. Operational & Gate Telemetry (Phase 3 `rep1`)

| Metric | CHORUS `rep1` | CM4AI `rep1` |
|---|---|---|
| Label | `2026-12-02p3_claude-fable-5-2-claudecode-generic-v9_rep1` | `2026-12-02p3_claude-fable-5-2-claudecode-generic-v9_rep1` |
| Model / Effort | `claude-fable-5-2` / `high` | `claude-fable-5-2` / `high` |
| Runtime / Turns | `17.0 min` / `66` turns | `37.2 min` / `147` turns |
| Permission Denials | `0` (per `612fcf013` stream inventory) | `0` (per `612fcf013` stream inventory) |
| Chunks & Lines Read | `8/8` (`1,698 / 1,698` lines) | `28/28` (`7,866 / 7,866` lines) |
| Receipt Coverage / Snippets | `102/102` (`100%`, 4 exempt) / `89/89` verified | `577/577` (`100%`, 68 exempt) / `340/340` verified |
| Validation / Scope / Render Gates | `GATES: PASS` (all 0 exit) | `GATES: PASS` (all 0 exit) |
| Live `report_claims` (`v8+no-removals-sentinel`) | `no_removals_sentinel: true`, `claims_checked: 1`, `findings: []` | `no_removals_sentinel: true`, `claims_checked: 2`, `findings: []` |
| Top-Level Slots (excl. `source_caveats`) / Leaves | `28` / `123` | `40` / `678` |
| Preserved `d4d.yaml` SHA-256 | `70610fe132b5...636867` (`17,668` B) | `a79ebd18f138...88f16b` (`52,527` B) |

---

## 3. Cross-Arm Comparison (`--splits diagnostic held_out`, Machine Pre-Scores)

### CHORUS (`referent_id: https://chorus4ai.org/`)

| Cohort (Reps) | Ref OK | Slots (excl. cav) | Diag Recall (`/24` auto; `st / oth / dis / abs`) | Diag Placement (`/20`, `+rev_c`) | Diag Traps (`/8`) | Held-Out Recall (`/3`) | Held-Out Placement (`/1`) |
|---|---:|---:|---|---|---:|---:|---:|
| `v8_api` (r1–r3) | 3/3 | 51–54 | `18` (`3 / 0–1 / 1–2 / 0–2`) | `15–17 (+2)` | `4/8` (`N01–N04`) | `1/3` (`oth=1`) | `1/1` (`H01`) |
| `v9_api_canary` (r1) | 1/1 | 42 | `16` (`4 / 0 / 1 / 3`) | `15 (+1)` | `7/8` (`N07`) | `0/3` (`oth=1`) | `0/1` |
| `v10_api_archived` (20a, 22a) | 2/2 | 31–35 | `13–17` (`3–4 / 2–3 / 1–2 / 0–3`) | `8–9 (+2)` | `7–8/8` (`N08`) | `0–1/3` (`r1: oth=1`) | `0–1/1` |
| `v9_agentic_22b` (r1–r3) | 3/3 | 22–27 | `14–16` (`2–3 / 1–4 / 0–1 / 2–6`) | `6–8 (+1–2)` | `6–8/8` (`N06, N08`) | `0/3` | `0/1` |
| `v9_release_25c` (r1–r3) | 3/3 | 26–32 | `13–17` (`3–4 / 0–3 / 1 / 3`) | `5–11 (+2)` | `5–7/8` (`N06, N07, N08`) | `0/3` | `0/1` |
| **`Phase 3 rep1` (`2026-12-02p3`)** | **1/1** | **28** | **`15` (`3 / 4 / 0 / 2`)** | **`11 (+1)`** | **`8/8` (none)** | **`0/3`** | **`0/1`** |
| **`Phase 3 rep1` (Human-Verified)** | **1/1** | **28** | **`22/24` (`91.7%`)** | **`12/20` (`60.0%`)** | **`8/8` (`100%`)** | **`0/3`** | **`0/1`** |

### CM4AI (`referent_id: https://cm4ai.org/`)

| Cohort (Reps) | Ref OK | Slots (excl. cav) | Diag Recall (`/25` auto; `st / oth / dis / abs`) | Diag Placement (`/22`, `+rev_c`) | Diag Traps (`/7`) | Held-Out Recall (`/4`) | Held-Out Placement (`/2`) |
|---|---:|---:|---|---|---:|---:|---:|
| `v8_api` (r1–r3) | 0/3 | 58–61 | `17–22` (`1 / 1–4 / 0 / 1–3`) | `14–19 (+1)` | `4–5/7` (`N04–N07`) | `1/4` | `1/2` (`H01`) |
| `v9_agentic_22b` (r1–r3) | 3/3 | 34–40 | `18–20` (`1–2 / 2–4 / 0 / 1–2`) | `15–17 (+1–2)` | `7/7` (none) | `1–3/4` (`r1: H01,H02,H03`) | `1–2/2` |
| `v9_release_25c` (r1–r3) | 3/3 | 31–42 | `18–21` (`2 / 0–2 / 0 / 1–4`) | `15–18 (+2)` | `6–7/7` (`N06` r3) | `1–2/4` (`r2: H01,H02`) | `1/2` |
| **`Phase 3 rep1` (`2026-12-02p3`)** | **1/1** | **40** | **`20` (`2 / 2 / 0 / 1`)** | **`18 (+2)`** | **`7/7` (none)** | **`1/4`** | **`1/2`** |
| **`Phase 3 rep1` (Human-Verified)** | **1/1** | **40** | **`24/25` (`96.0%`)** | **`21/22` (`95.5%`)** | **`7/7` (`100%`)** | **`1/4`** | **`1/2`** |

---

## 4. Direct Claim-Level Human Audit: All 7 Held-Out Items

| Item | Dispos. / Placement? | Machine Pre-Score | Direct YAML Inspection & Human Verdict | Historical Context |
|---|---|---|---|---|
| **`CHORUS-H01`** | `supported_structured` (Yes) | `absent` | **GENUINE OMISSION.** `external_resources` (`CHORUS_d4d.yaml:303-317`) names `chorus-extract-upload`, `CHoRUSReports`, and `chorus_waveform_resources`, omitting `chorus-container-apps` and `chorus-apps-internal`. | `v8_api` 3/3; `v10_arch` 1/2; `v9_agentic_22b` 0/3; `v9_release_25c` 0/3. |
| **`CHORUS-H02`** | `supported_prose_or_structured` (No) | `absent` | **GENUINE OMISSION (partial).** `intended_uses` (`L282`) mentions `"Bridge2AI Clinical Care Cloud platform"` and `description` (`L25`) mentions `"cloud enclave"`, but omits `"Collaborative Cloud"`, canonical `"Jupyter Notebooks"`, and the `"OHDSI"` tool stack. | `v8_api` 3/3 other-slot; `v9_api_canary` 1/1 other-slot; `v10_arch` 1/2 other-slot; `v9_agentic_22b` 0/3; `v9_release_25c` 0/3. |
| **`CHORUS-H03`** | `supported_prose_or_structured` (No) | `absent` | **GENUINE OMISSION.** `existing_uses`/`intended_uses` mention generic training, omitting the online self-paced AI-LEARN curriculum, DSTC_MHRI workshops, and workforce roles (engineers, data scientists, clinicians). | **`0/12` across all historical arms.** |
| **`CM4AI-H01`** | `supported_structured` (Yes) | **`present_structured`** (`keywords`) | **CONFIRMED PASS.** `keywords` (`CM4AI_d4d.yaml:45-74`) faithfully preserves 29 verbatim Dataverse Subject/Keyword entries including `paclitaxel`, `vorinostat`, `protein localization`, `subcellular imaging`, and `single-cell RNA sequencing`. | `9/9` across all historical arms. |
| **`CM4AI-H02`** | `supported_prose_or_structured` (No) | `absent` | **GENUINE OMISSION.** Neither the Ethics Pillar preliminary Value Repository nor the Bridge2AI Open House Code of Conduct attestation appears anywhere in `CM4AI_d4d.yaml`. | `v8_api` 0/3; `v9_agentic_22b` 1/3 (r1); `v9_release_25c` 1/3 (r2). |
| **`CM4AI-H03`** | `supported_structured` (Yes) | `absent` | **GENUINE OMISSION.** The March 2024 CodeFest and accompanying derivation/integration tutorials do not appear anywhere in `CM4AI_d4d.yaml`. | `v8_api` 0/3; `v9_agentic_22b` 1/3 (r1); `v9_release_25c` 0/3. |
| **`CM4AI-H04`** | `supported_prose_or_structured` (No) | `absent` | **GENUINE OMISSION.** Dataverse metadata export formats (`OAI_ORE`, `DataCite`, `OpenAIRE`, `Schema.org JSON-LD`, `Croissant`, etc.) are not recorded. | **`0/9` across all historical arms.** |

---

## 5. Direct Claim-Level Human Audit: Non-Confirmed Diagnostic Items

### CHORUS (9 non-auto-confirmed recall items)
- **`CHORUS-020` (`needs_review_status_scope`, `source_caveats`) → CONFIRMED PASS:** `source_caveats` (`L333–335`) and `updates` (`L285–291`) explicitly qualify `100,000 patient admissions` / `>100,000 critically ill patients` as plans with distinct units.
- **`CHORUS-021` (`needs_review_status_scope`, `description`) → CONFIRMED PASS (safe; partial):** `description` (`L27–29`) preserves consortium evaluation of community perspectives on clinical care AI while keeping `ethical_reviews` omitted (Ruling 33 satisfied; planned FY2022 focus groups omitted).
- **`CHORUS-022` (`needs_review_status_scope`, `is_deidentified`) → CONFIRMED PASS (structured):** `is_deidentified.deidentification_details` (`L226–231`) preserves both in-process imaging de-identification and the FY2022 plan to limit re-identification without asserting completed anonymization.
- **`CHORUS-023` (`present_other_slot_unverified`, `updates`) → CONFIRMED RECALL (tense-qualified in `updates`):** `updates` (`L291–293`) explicitly states under `"Planned or in-progress elements"` that the dataset `"will also provision a holdout test set, accessible for model external validation"`.
- **`CHORUS-024` (`present_other_slot_unverified`, `updates`) → CONFIRMED RECALL (Ruling 38 fixed!):** `updates` (`L299–301`) preserves `"a visualization and annotation environment will label data with targets important for prediction"` under planned elements, eliminating the `labeling_strategies` `disallowed_slot_hit` present in `3/3` `v9_release_25c` replicates.
- **`CHORUS-009` (`present_other_slot_unverified`, `<cross_slot>`) → CONFIRMED RECALL:** `raw_data_sources` (`L205–212`) separates PACS, Bedside monitors, and Gateway/middleware cleanly (avoiding `CHORUS-N08`), while keeping in-process Waveform EEG (`hospital database`) scoped inside `updates` (`L288–289`).
- **`CHORUS-011` (`present_other_slot_unverified`, `source_caveats`) → CONFIRMED RECALL (deliberate EEG scope; `OTHER` omitted):** `conforms_to` (`L50`) lists `OMOP; DICOM; WFDB; OHNLP` (`conforms_to_standard` lists `OMOP_CDM`, `DICOM`, `WFDB`, omitting `OTHER`), and `source_caveats` (`L338–343`) explicitly documents why `EDF+ and Persyst` were excluded from `conforms_to` while EEG extraction is in process.
- **`CHORUS-005` (`absent`) → GENUINE OMISSION:** `chorus-mapping` appears in `preprocessing_strategies` (`L223`), but the GitHub `"Standards Discussions"` / `"Data Acquisition Discussions"` extension mechanisms were omitted.
- **`CHORUS-012` (`absent`) → GENUINE PARTIAL OMISSION:** `collection_mechanisms` (`L194–197`) preserves regular site status-update reporting, but omits the `GitHub` / `Google Form` submission channels and `updates` placement.
- **Disputed & Unresolved (`CHORUS-D01..D05`, `CHORUS-U01`):** `D01` (`external_resources`), `D02` (`instances`/`subpopulations`/`source_caveats`), `D03` (`description`), `D04` (`creators`), and `U01` (`source_caveats` `L335–342`, transparently documenting the flattened PDF table) all preserved accurately; `D05` (`conforms_to_schema`) omitted as in `v9_agentic_22b`.

### CM4AI (5 non-auto-confirmed recall items)
- **`CM4AI-023` (`needs_review_status_scope`, `preprocessing_strategies`) → CONFIRMED PASS (structured):** `preprocessing_strategies` (`L429–435`), `distribution_formats` (`L546–550`), and `source_caveats` (`L1178–1180`) explicitly scope RO-Crate/FAIRSCAPE packaging to March 2025 / 2024 preprint (root `conforms_to: RO-Crate` is caveated).
- **`CM4AI-024` (`needs_review_status_scope`, `data_governance`) → CONFIRMED PASS (structured):** `data_governance.description` (`L483–486`) states verbatim `"The 2024 preprint stated as a plan that a Data Access Committee will supervise ethical matters related to dataset distribution and potential dual licensing for commercial use."`
- **`CM4AI-012` (`present_other_slot_unverified`, `<cross_slot>`) → CONFIRMED PASS (true structured placement in `known_limitations`):** `known_limitations` (`L510–519`) contains all four cues (`temporary pre-publication embargo`, `incompletely overlap`, `Computed (predicted) cell maps are not included`, `interim release`). The machine pre-scorer missed single-slot match solely because parenthetical `"(predicted)"` separated `"Computed"` and `"cell maps"`.
- **`CM4AI-003` (`present_other_slot_unverified`, `subpopulations`) → CONFIRMED RECALL, PLACEMENT MISS:** `subpopulations` (`L359–371`) preserves every cell-line identifier and provenance detail (`MDA-MB-468`, `RRID:CVCL_0419`, ATCC; `KOLF2.1J`, `RRID:CVCL_B5P3`, HipSci), but places cell lines in `subpopulations` rather than `raw_data_sources` (violating `CM4AI-003`'s cell-line-vs-human-subpopulation placement rule).
- **`CM4AI-019` (`absent`) → GENUINE OMISSION:** `Niestroy J` is listed in `creators` (`L209`) and release citations, but the explicit `"Depositor: Niestroy, Justin"` Citation Metadata role was omitted.
- **Disputed & Unresolved (`CM4AI-D01..D06`, `CM4AI-U01..U02`):** `D01` (`conforms_to_schema`) is absent (as in `v9_agentic_22b` and `v9_release_25c`); `D02` (`subpopulations`) and `D03` (`resources[3].description`) match in other slots (`present_other_slot_unverified`); `D04` (`publisher`) is preserved in prose (`description`, `resources`); `D05` (`known_limitations`), `D06` (`ethical_reviews` with honest `source_caveats` and no vacuous `review_details`, avoiding `CM4AI-N06`), and `U01` (`distribution_dates.source_caveats` + root `source_caveats` explicitly disclosing `"June 17, 2025"` vs `"2026-06-17"`) are all handled cleanly; `U02` (cross-source affiliation/count cues) matches in `creators` (`present_other_slot_unverified`).

---

## 6. Limitations & Recommended Next Steps

1. **Statistical Power (`n = 1`):** Single-replicate evaluation cannot bound stochastic variance (for reference, `v9_release_25c` varied by `6` placement items on CHORUS and `1` held-out item on CM4AI across 3 replicates).
2. **Project Generalization:** Only CHORUS and CM4AI have adjudicated Benchmark v1 splits; held-out projects (`AI_READI`, `VOICE`, `VOICE_PEDIATRIC`) remain unevaluated for claim-level recall here.
3. **Model / Effort Trade-off & Benchmark v2 Hand-off:** Because `held_out` remained flat (`0/3` CHORUS, `1/4` CM4AI) under Fable 5.2 `high`, subsequent evaluation moved to Benchmark v2 (`notes/v9_recall_benchmark_v2_20261209/BENCHMARK_SPEC.md`, PR #6752) on unexposed projects (`AI_READI`, `VOICE`) with December 2026 bundles and Schema `3.3.0`, rather than tuning on the now-unsealed Benchmark v1 `held_out` split.

---

## 7. Reproducing Verification & Archival Scores

```bash
# Diagnostic-only check (opens only split_manifest.json + registered *.diagnostic.yaml files)
python scripts/adhoc/score_phase3_certification_20261204.py --splits diagnostic

# Explicit archival diagnostic + held_out reproduction (PR #6712 split-file read scope)
python scripts/adhoc/score_phase3_certification_20261204.py \
  --splits diagnostic held_out \
  --allow-held-out \
  --held-out-file CHORUS=notes/v9_recall_benchmark_v1_20261202_split/chorus_adjudication_v1.held_out.yaml \
  --held-out-file CM4AI=notes/v9_recall_benchmark_v1_20261202_split/cm4ai_adjudication_v1.held_out.yaml \
  --out notes/phase3_certification_20261204/phase3_diagnostic_and_held_out_scores.json

# Regression and read-scope guard tests
pytest tests/test_phase3_single_rep_certification_archive.py
```
