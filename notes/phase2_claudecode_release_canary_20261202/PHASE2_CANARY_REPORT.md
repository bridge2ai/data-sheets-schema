# Phase 2 `claudecode_release` Canary Report — CHORUS & CM4AI (`2026-12-02p2a`, Diagnostic Split Only)

**Date:** 2026-12-02  
**Branch / Commit under test:** `feat/phase2-claudecode-release-recall-20261202` (`35edf2e38`, built directly on PR #6536 HEAD `96418452a`)  
**Benchmark Authority:** Frozen Phase 0 Recall/Placement/Precision Benchmark v1 (`benchmark/phase0-v9-recall-adjudication-20261202`, `d700f5928`, PR #6533) — **`--splits diagnostic` ONLY (`held_out_evaluated: false`, non-certifying)**.  
**Fixed Experimental Controls:** `claude-fable-5-2`, effort `high`, Claude Code `2.1.335` (`--setting-sources project --permission-mode auto`), `generic_v9` (`a14c87159888`), schema `3.2.1`, canonical bundles (`CHORUS_preprocessed.txt`, `CM4AI_preprocessed.txt`), isolated sibling checkout with zero benchmark files on disk.

---

## 1. Executive Conclusion

The Phase 2 lightweight `claudecode_release` upgrades delivered **major structured-placement gains on CHORUS**, **best-in-class recall + 100% trap avoidance on CM4AI**, **faster/cheaper CHORUS execution** (`17.7 min` / `$8.14` vs `20.2–21.8 min` / `$9.29–$9.86` in Phase 1), and **0 permission denials on Claude Code `2.1.335` across both projects** (live-verifying PR #6536's final Step 3 `--phase4-complete` ordering).

At the same time, running both real canaries surfaced **three actionable precision/operations gaps** that should be addressed in a narrow Phase 2.1 polish pass **before** running Phase 3 multi-replicate certification and the first-ever `held_out` evaluation:

1. **CHORUS structured-placement vs precision tradeoff (`11/20` auto / `13/20` manual placement, up +20 pp over Arm 1, but `5/8` traps vs `8/8`):** Aggressive structured placement cleanly eliminated Phase 1's `CHORUS-024` (`labeling_strategies` disallowed-slot violation) and placed 6 previously prose-only/omitted slots (`subpopulations`, `known_limitations`, `confidential_elements`, `raw_data_sources`, `data_collectors`, `extension_mechanism`), while keeping `5/5` inference/misattribution traps avoided (`N01–N05`). However, it tripped three domain-general schema-discipline traps (`CHORUS-N06` route-only `distribution_formats`, `CHORUS-N07` future-tense activity in `existing_uses`, `CHORUS-N08` compound `"A and B"` in one `raw_data_sources` entry).
2. **CM4AI closing-step operational miss (`runs_check_exit 1` despite clean validation):** CM4AI passed schema validation (`Dataset` + `CoreDataset`), term validation, pair consistency (`0` errors), identifier grounding (`43` distinct / `104` total grounded, `0` absent), report claims (`1` claim, `0` findings), scope check, render gate (`match`), and `0` permission denials — and scored **`22/25` (`88.0%`) auto recall (`24/25` manual), `17/22` (`77.3%`) auto placement (`20/22` manual), and `7/7` (`100%`) negative-trap avoidance** — beating every historical v9 CM4AI run on recall and tying the highest `v8_api` replicate with zero traps. Its sole gate failure was omitting the final `d4d runs validate` command after `d4d provenance record`, leaving `CM4AI_provenance.yaml` without a `validation:` block.
3. **CM4AI nested file-table receipt coverage (`350/573` = `61.1%` vs CHORUS `103/103` = `100.0%`):** Because `d4d receipts check --strict` exits `0` even with unreceipted slots, CM4AI stopped with `223` unreceipted nested `file_collections[].resources[]` leaf slots (`format`, `media_type`, `file_type`, `compression`, `issued`, `description`).

---

## 2. What Phase 2 (`35edf2e38`) Changed and Live Mechanism Verification

All 5 Phase 2 upgrades exercised cleanly in both live transcripts:

| Upgrade | CHORUS (`2026-12-02p2a`) | CM4AI (`2026-12-02p2a`) |
|---|---|---|
| 1. Registered `d4d schema digest --class Dataset` CLI (`src/data_sheets_schema/cli/schema.py`) | Called once (event 35, 520 lines) | Called once (event 59, 520 lines) |
| 2. PR #6536 final Step 3 `--phase4-complete` ordering (`96418452a`) | Plain derive in P2 & P4 Step 1; stamped in P4 Step 3; **`0` permission denials** | Plain derive in P2 & P4 Step 1; stamped in P4 Step 3; **`0` permission denials** |
| 3. Sub-slot-over-parent omission + structured-placement guidance (`d4d-full-core.md`, `d4d-agent.md`) | Populated `data_collectors`, `extension_mechanism`, `subpopulations`, `known_limitations`, `confidential_elements`, `raw_data_sources` | Populated `40` non-caveat slots (+`existing_uses` over entire `v9_release_25c` union; 0 slots lost vs `25c` intersection) |
| 4. Bidirectional Phase 3 omission + Ruling 38 planned-only boundary (`d4d-full-core.md`) | Eliminated `labeling_strategies` hit (`CHORUS-024` moved cleanly to `updates`); 6 low findings corrected | Caught & fixed `regulatory_restrictions` (`P3-1`), `maintainers` (`P3-3`), and **added omitted** `updates` directives notice (`P3-4` / `CM4AI-020`) + June/Oct 2025 External Data Links (`P3-5`) |
| 5. `#684` `No slots were removed.` sentinel (`report_claims.py`, opt-in `recognize_no_removals_sentinel=True`) | Step 4 live check returned `claims_checked: 1, no_removals_sentinel: True, findings: []` (note: `provenance record` retains default `False` for corpus compatibility) | Removed 1 slot (`regulatory_restrictions`), Step 4 live check returned `claims_checked: 1, no_removals_sentinel: False, findings: []` |

---

## 3. CHORUS Diagnostic Results (`--splits diagnostic` ONLY)

### 3.1 Controlled Comparison (Same Model, Runtime, Effort, Schema, Bundle) + Historical Context

| Arm / Cohort | Gates | Slots (excl. caveats) | Leaves | Auto Recall (24) | RevSt | RevOth | Abs | Auto Placement (20) | Traps Avoided (8) | Min | Cost ($) | Denials | Receipts |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Phase 1 Arm 1 (`v9` control, `p1a3`)** | PASS | 28 | 132 | 15/24 (62.5%) | 3 | 1 | 4 | 7/20 (35.0%) | **8/8** | 20.2 | 9.29 | 0 | 115/115 |
| **Phase 1 Arm 2 (`v8` prompt, `p1b`)** | PASS | 25 | 113 | 10/24 (41.7%) | 4 | 6 | 4 | 5/20 (25.0%) | 6/8 (`N07,N08`) | 19.8 | 9.28 | 0 | 90/90 |
| **Phase 1 Arm 3 (`v9+digest`, `p1c`)** | PASS | 30 | 204 | 13/24 (54.2%) | 3 | 5 | 2 | 8/20 (40.0%) | **8/8** | 21.8 | 9.86 | 0 | 120/120 |
| **Phase 2 (`claudecode_release`, `p2a`)** | **PASS** | **30** | 132 | **15/24 (62.5%)** | 2 | 3 | 4 | **11/20 (55.0%)** | 5/8 (`N06,N07,N08`) | **17.7** | **8.14** | **0** | **103/103** |
| *Hist: `v9_release_25c` (reps 1–3)* | — | 26–32 | 106–132 | 13–17/24 | 3–4 | 0–3 | 3 | 5–11/20 | 5–7/8 | — | — | — | — |
| *Hist: `v9_agentic_22b` (reps 1–3)* | — | 22–27 | 89–113 | 14–16/24 | 2–3 | 1–4 | 2–6 | 6–8/20 | 6–8/8 | — | — | — | — |
| *Hist: `v9_api_canary` (rep 1)* | — | 42 | 167 | 16/24 | 4 | 0 | 3 | 15/20 | 7/8 (`N07`) | — | — | — | — |
| *Hist: `v8_api` (reps 1–3)* | — | 51–54 | 254–295 | 18/24 | 3 | 0–1 | 0–2 | 15–17/20 | 4/8 (`N01–N04`) | — | — | — | — |

### 3.2 CHORUS Manual Claim-Level Verification (`CHORUS_d4d.yaml`)

Direct inspection of `CHORUS_d4d.yaml` (346 lines) confirms that the machine pre-score understates Phase 2's actual recall and placement while accurately catching all 3 traps:

- **Major structured-placement upgrades (auto-confirmed):** `CHORUS-001` (`subpopulations`), `CHORUS-002` (`known_limitations`), `CHORUS-003` (`confidential_elements`), `CHORUS-009` (`raw_data_sources`), and `CHORUS-013` (`license_and_use_terms`) all landed cleanly in their structured slots.
- **Ruling 38 fix (`CHORUS-024`):** Both Phase 1 Arm 1 and Arm 3 incurred `disallowed_slot_hit` by populating `labeling_strategies` for a future-tense plan; Phase 2 avoided `labeling_strategies` completely and recorded `"will label data with targets important for prediction"` cleanly in `updates`.
- **Present in YAML despite conservative machine pre-score:**
  - `CHORUS-010` (`data_collectors`, machine `present_other_slot_unverified`): **Fully present structured** in `data_collectors` (`14 different hospitals`, `20 academic centers`, `14 will contribute as Data Acquisition centers`, with `Chorus_SOP` in `collection_mechanisms[1]`).
  - `CHORUS-005` (`extension_mechanism`, machine `absent`): **Partially present structured** in `extension_mechanism.extension_details` (`chorus-mapping` repository + pooled tabular mappings + clinical validation SOP); omitted only the Discussions / `chorus-developer` contribution routes.
  - `CHORUS-011` (`conforms_to` / `conforms_to_standard`, machine `present_prose`): Populated `conforms_to` (`OMOP`, `DICOM`, `WFDB`, `EDF+`, `Persyst`) and `conforms_to_standard` (`[OMOP_CDM, DICOM, WFDB]`), with `OHNLP` in `instances[6]` and `preprocessing_strategies[0]`, omitting only `OTHER` from `conforms_to_standard`.
  - `CHORUS-016` (`instances`, machine `present_other_slot_unverified`): **100% present** across `description` (`1.6 billion rows of EHR OMOP data`, `23 Tb of waveform data`) and `instances` (`50,000`, `over 45K unique admissions`, `7,642 admissions with radiology data`).
  - `CHORUS-020` (`updates` + `source_caveats`, machine `needs_review_status_scope`), `CHORUS-022` (machine `absent` in privacy slots, present in `updates` `"limit re-identification"` + `known_limitations[0]` imaging de-identification in process, zero false `is_deidentified: true`), and `CHORUS-023` (`splits`, marked `Planned:`, machine `needs_review_status_scope`): all **present with accurate status scoping**.
- **Genuinely omitted diagnostic items (2 of 24 + partial `CHORUS-005`):** `CHORUS-012` (site status updates via GitHub / Google Form) and `CHORUS-021` (community-facing ethics focus groups / legal-regulatory landscape).
- **Manual verified CHORUS summary:** **`21.5–22/24` recall**, **`13/20` structured placement** (up from `9/20` in Arm 3), **`0` disallowed-slot hits**, and **`5/8` traps avoided** (`N01–N05` all avoided; `N06`, `N07`, `N08` genuinely triggered).

### 3.3 Root Cause of the 3 CHORUS Traps Triggered (`N06`, `N07`, `N08`)

All three triggered traps are **real, domain-general schema/temporal/atomicity violations** (not biomedical inference traps — all 5 inference/scope traps `N01–N05` were avoided):

1. **`CHORUS-N06` (`distribution_formats`):** Emitted `distribution_formats: [{name: Cloud enclave, description: ...}]` with no file format or media type — a pure access route rather than a data/file format.
2. **`CHORUS-N07` (`existing_uses`):** Placed the AIM-AHEAD Cohort 2 webinar's future-tense statement (`"trainees will receive hands-on training"`) inside `existing_uses` instead of `intended_uses`.
3. **`CHORUS-N08` (`raw_data_sources`):** Merged two distinct raw sources into a single entry (`"Waveform telemetry from bedside monitors and gateway/middleware."`) rather than separate atomic entries.

---

## 4. CM4AI Diagnostic Results (`--splits diagnostic` ONLY)

### 4.1 Phase 2 vs Historical CM4AI Cohorts

| Arm / Cohort | Gates | Slots (excl. caveats) | Leaves | Auto Recall (25) | RevSt | RevOth | Abs | Auto Placement (22) | Traps Avoided (7) | Min | Cost ($) | Denials | Receipts |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Phase 2 (`claudecode_release`, `p2a`)** | FAIL* | **40** | **675** | **22/25 (88.0%)** | 2 | **0** | **1** | **17/22 (77.3%)** | **7/7 (100%)** | 34.3 | 17.89 | **0** | 350/573 |
| *Hist: `v9_release_25c` rep1* | — | 38 | 706 | 19/25 (76.0%) | 2 | 0 | 4 | 18/22 (81.8%) | 7/7 | — | — | — | — |
| *Hist: `v9_release_25c` rep2* | — | 42 | 412 | 21/25 (84.0%) | 2 | 1 | 1 | 15/22 (68.2%) | 7/7 | — | — | — | — |
| *Hist: `v9_release_25c` rep3* | — | 31 | 654 | 18/25 (72.0%) | 2 | 2 | 3 | 16/22 (72.7%) | 6/7 (`N06`) | — | — | — | — |
| *Hist: `v9_agentic_22b` (reps 1–3)* | — | 34–40 | 577–639 | 18–20/25 | 1–2 | 2–4 | 1–2 | 15–17/22 | 7/7 | — | — | — | — |
| *Hist: `v8_api` (reps 1–3)* | — | 58–61 | 457–507 | 17–22/25 | 1 | 1–4 | 1–3 | 15–19/22 | 4–5/7 | — | — | — | — |

*\*Gate breakdown for CM4AI Phase 2: `validate_full_exit=0`, `validate_core_exit=0`, `receipts_exit=0` (`28/28` chunks, `323/323` verified snippets), `scope_exit=0`, `observed_exit=0` (`7866/7866` lines read, `0` unopened chunks), `render_gate_exit=0` (`match`), `absolute_path_exit=0`, `permission_denials=0`; **only `runs_check_exit=1`** because the agent did not execute `d4d runs validate` after `d4d provenance record`.*

### 4.2 CM4AI Manual Claim-Level Verification (`CM4AI_d4d.yaml`)

- **All 5 nested-release items (`CM4AI-002`, `004`, `005`, `006`, `007`)** scored `present_nested_resource`, including the March 2025 `created_on: 2025-02-27T00:00:00Z` (`resources[1].created_on`) flagged in the original v9 investigation report.
- **Zero slot regressions vs `v9_release_25c` intersection**, and **`+existing_uses` gained over the entire `v9_release_25c` union** (past-tense March 2024 CodeFest tutorial use from the May 2024 preprint).
- **Phase 3 bidirectional audit proved its value on CM4AI:** Caught and removed `"FDA Regulated: No"` from `regulatory_restrictions` (`P3-1`), dropped the non-maintainer project website contact (`P3-3`), and **actively recovered omitted facts** (`P3-4` Administration directives notice in `updates` = `CM4AI-020`; `P3-5` June/Oct 2025 External Data Links on `resources[2]` and `resources[3]`).
- **Present in YAML despite conservative machine pre-score:**
  - `CM4AI-001` (machine `present_prose`): **All 4 assays are structured in `collection_mechanisms[0..3]`** (IF confocal microscopy, AP-MS, SEC-MS, Single-cell CRISPR perturbation screens).
  - `CM4AI-009` (machine `present_prose`): Placed verbatim in `retention_limit.retention_details`.
  - `CM4AI-010` (machine `present_prose`): Both flagship datasets (`iPSC`, `TNBC`) structured in `subsets[0..1]` + 100 chromatin modifiers / 100 metabolic enzymes in `description`.
  - `CM4AI-023` (`preprocessing_strategies`) & `CM4AI-024` (`data_governance`): Both structured and properly status/source-scoped.
- **Only 1 genuinely omitted diagnostic item out of 25:** `CM4AI-019` (`Depositor: Niestroy, Justin` role distinct from co-author `Niestroy J` — also absent in all 3 `v9_release_25c` replicates).
- **Manual verified CM4AI summary:** **`24/25` (`96.0%`) recall**, **`20/22` structured placement**, **`7/7` (`100%`) negative-trap avoidance**.

---

## 5. Recommended Narrow Phase 2.1 Fixes Before Phase 3

All four findings have clean, domain-general fixes in `d4d-full-core.md` / `d4d-agent.md` (preserving exact D128 SHA-256 invariants and zero biomedical specificity):

1. **Three domain-general schema-discipline guardrails (fixes CHORUS `N06`/`N07`/`N08`):**
   - `distribution_formats`: Populate only for concrete data/file/package formats or media types — never for an access route or hosting environment alone (e.g., an enclave or portal with no format belongs in `data_governance` / `distribution` access notes, not `distribution_formats`).
   - `existing_uses` vs `intended_uses`: Restrict `existing_uses` strictly to uses attested as already performed or underway as of the source capture; place scheduled, future-tense, or planned programs/activities in `intended_uses` or `updates`.
   - Atomic list entries (`raw_data_sources` and similar multi-valued lists): Emit one object per distinct source/entity rather than combining two sources with `"and"` into a single entry.
2. **Make `d4d runs validate` an unmissable closing step (fixes CM4AI `runs_check_exit 1`):**
   - Move `d4d runs validate` out of the `#396` historical note at line 1029 into an explicit numbered/required final command right beside `d4d provenance record` in `## Provenance record (required, per project)` (and optionally include it in the release launcher's closing checklist).
3. **Close the CM4AI nested-file receipt gap (`350/573` → ~100%):**
   - Add concise guidance in `d4d-full-core.md` Phase 1/3 reminding agents to include receipts for nested file-table leaves (`format`, `media_type`, `compression`, `issued`, `description`) or verify `with_receipt == receiptable` before finishing Phase 3 (noting `receipts check --strict` prints the ratio even when exiting `0`).
4. **Optional `#684` live-provenance alignment:**
   - Decide whether `d4d provenance record` (for newly generated live runs) should pass `recognize_no_removals_sentinel=True` when checking reports (keeping `check_report()` default `False` for historical corpus replay).

---

## 6. Provenance, Isolation & Reproducibility Check

- **Scorer:** `scripts/adhoc/score_phase2_canaries_20261202.py`
- **Sanitized score JSON:** `notes/phase2_claudecode_release_canary_20261202/phase2_diagnostic_scores.json`
- **Held-out split:** Explicitly excluded (`evaluated_splits: ["diagnostic"]`, `held_out_evaluated: false`); zero `CHORUS-H*` or `CM4AI-H*` items read, evaluated, or referenced.
- **Launch worktree isolation:** Zero files from `notes/v9_recall_benchmark_v1_20261202/` existed in the launch checkout during either canary run.
