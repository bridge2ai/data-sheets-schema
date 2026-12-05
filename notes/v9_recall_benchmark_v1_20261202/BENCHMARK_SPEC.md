# Source-Backed D4D Recall, Placement & Precision Diagnostic Benchmark (`v1`)

**Date:** 2026-12-02  
**Issue / PR Lineage:** Issue [#6524](https://github.com/bridge2ai/data-sheets-schema/issues/6524), PR [#6528](https://github.com/bridge2ai/data-sheets-schema/pull/6528) (`7d9f301dd48a0314f814439cc73727027aef2b39`), pinned `origin/main` (`936158f3925b4da5cb896f9d27e2c667e21f093a`)  
**Status:** Phase 0 offline artifact (zero model spend; no historical records, prompts, or canonical selections altered).

---

## 1. Purpose and Epistemic Boundary

This benchmark is a **source-backed diagnostic benchmark**, not an exhaustive "ground truth" inferred from earlier model outputs. Its purpose is to measure three distinct properties of generated D4D records separately — rather than collapsing quality into top-level slot count or populated leaf count:

1. **Supported-Fact Recall:** Whether source-supported dataset facts are preserved accurately with their required operational status and scope qualifiers.
2. **Structured-Slot Placement Rate:** Whether source-supported facts whose owning schema slot role, subject, and status are unambiguously satisfied are placed in a permitted structured slot (including referent-consistent nested `resources[]` placement for multi-release datasets) rather than omitted, flattened into generic prose, or placed in a disallowed slot.
3. **Negative-Trap Avoidance (Claim-Level Precision Probe):** Whether records refuse prohibited inferences, wrong-scope attributions, plans stated as current, absence-as-entry entries, merged entities, route-only `distribution_formats` entries, and admissions-only `human_subject_research` assertions — checked **recursively** across both the root `Dataset` and every nested `Dataset` in `resources[]`.

Top-level slot breadth and populated leaf counts remain **descriptive telemetry only** and are never optimization targets.

---

## 2. Anti-Leakage Boundary & Strictly Disjoint Held-Out Split

- **Strict isolation from generation:** All files under `notes/v9_recall_benchmark_v1_20261202/` sit outside `data/preprocessed/`, `src/download/prompts/`, and `.claude/`. Generation agents must never read, grep, or consult `notes/` or any benchmark file.
- **No prior-YAML factual authority:** Earlier generated YAML (`v8_api`, `v9_release_25c`, etc.) was used solely to nominate transition candidates (`origin: historical_transition`). Every disposition, quote, status, and permitted destination is adjudicated exclusively against the pinned source bundle, `source_manifest.yaml`, the pinned LinkML schema (`data_sheets_schema_all.yaml` `3.2.1`), `notes/adjudication_rulings_2026-09-01.md`, and the adopted owner HSR policy (2026-12-02).
- **Source-first coverage:** In addition to historical transition candidates, every non-preamble chunk was swept independently to include `origin: source_first` items and `origin: negative_trap` traps.
- **Strictly disjoint diagnostic vs. held-out splits:** Each benchmark item carries `split: diagnostic` or `split: held_out`.
  - Connected facts, shared evidence lines, duplicated source passages, and paired positive/negative items (e.g., compliance banners paired with `status` traps) remain in the same split.
  - The verifier mechanically enforces **zero bundle line-span overlap**, **zero 8-word quote-shingle overlap** between `diagnostic` and `held_out` evidence quotes per project, and **`historical_transition: null`** on every `held_out` item (no baseline outcome annotations).
  - Development pre-scoring defaults strictly to `--splits diagnostic`. Held-out items (alongside held-out projects `VOICE`, `AI_READI`, `VOICE_PEDIATRIC`, and any external dataset) are reserved for explicit Phase 3 validation (`--splits diagnostic held_out`) and are excluded from Phase 0–2 error analysis.

---

## 3. Closed Disposition Taxonomy

Every adjudicated item carries exactly one closed `disposition`:

| Disposition | Meaning | Included in Recall Denom? | Included in Placement Denom? | Included in Negative-Trap Denom? |
|---|---|---:|---:|---:|
| `supported_structured` | Fact is explicitly stated in the bundle AND independently satisfies the role, subject, status, and required structure of at least one dedicated structured `Dataset` slot (`allowed_structured_slots`). Acceptable prose equivalents (if any) are listed in `acceptable_prose_slots`. | Yes | Yes | No |
| `supported_prose_or_structured` | Fact is explicitly stated in the bundle, and either scoped prose or a structured slot is an equally valid representation (no single mandatory structured destination). | Yes | No | No |
| `supported_nested_resource` | Release-specific fact in a multi-release corpus (e.g., CM4AI Dataverse releases) carrying an explicit `resource_match_doi`. Under an overarching referent, valid structured placement requires a `resources[]` entry whose own normalized `id`/`doi` equals `resource_match_doi` exactly (no prefix/substring match; or an explicitly allowed multi-release root summary slot such as `version_access`/`distribution_dates`); single-release root slots (`doi`, `version`, `issued`, `created_on`, `citation`, `total_file_count`) never receive structured credit under an overarching referent. Under a single-release referent, root placement receives credit **only** if the record's own normalized `id`/`doi` equals `resource_match_doi` exactly. | Yes | Yes (referent- and release-identity consistent) | No |
| `supported_conditional_on_status` | Fact is explicitly stated as **`planned`**, **`in_progress`**, or **`historical`** (mechanically validated; `current` is rejected). Valid **only** when preserved with its temporal/operational qualifier inside the same permitted slot (no cross-slot cue stitching). Machine pre-scoring marks matches `needs_review_status_scope` rather than auto-confirmed recall so human adjudicators verify tense/status fidelity. | Yes | Yes, iff `allowed_structured_slots` is non-empty | No |
| `must_omit_inference` | Candidate value requires unsupported inference (e.g., `at_risk_populations: true` from PICU/NICU; `human_subject_research` on admissions-only evidence; `direct_collection.is_direct: false`; grant dates as encounter dates; keyword-list term promoted to a task). | No | No | Yes |
| `must_omit_wrong_scope_or_absence` | Candidate value belongs to a different referent (e.g., GitHub repo MIT license, hosting-platform footer as maintainer, program-only requirement stated as general dataset policy), merges distinct entities, emits a route-only `distribution_formats` entry lacking `format`/`media_type`, or writes an absence as a positive entry. | No | No | Yes |
| `disputed_destination` | Underlying fact is source-supported, but eligibility for a specific structured slot is genuinely contested (e.g., `CleaningStrategy` for site characterization reports/SOPs; free-text `status` for `"Current Released Dataset"`; `ethical_reviews` for two named ethics contacts without stated conducted reviews). Tracked and reported separately. | No (reported separately) | No (reported separately) | No |
| `unresolved` | Source text itself is ambiguous or corrupted (e.g., PDF-scrambled table column ownership in CHORUS lines 260–376; conflicting publication year `"June 17, 2025"` vs `"2026-06-17"` for CM4AI `HIGT4C`). Excluded from pass/fail denominators and reported separately. | No (reported separately) | No (reported separately) | No |

---

## 4. Referent, Disallowed-Slot & Policy Rules Applied

1. **CHORUS referent (`source_manifest.yaml` L221–231):** `CHoRUS dataset` (`https://chorus4ai.org/`), `release: null`, `related_but_distinct: []`. Four sources: `nih_reporter_project` (tier 4, FY2022 award abstract — plans except funding/PI), `cohort_2_webinar` (tier 4, Sept 9, 2025 — dataset snapshot `"as of August 2025"` and AIM-AHEAD program-scoped access), `project_documentation` (tier 2, `chorus4ai.org` undated snapshot), `github_organization_overview` (tier 5, historical capture `2025-11-14`).
2. **CM4AI referent (`source_manifest.yaml` L232–238, L615–618):** `CM4AI (Cell Maps for Artificial Intelligence) dataset` (`https://cm4ai.org/`), overarching quarterly release series with four captured Dataverse releases (`B35XWX` March 2025, `F3TD5R` June 2025, `K7TGEM` October 2025, `HIGT4C` June 2026) as component releases under `resources[]` (and `related_but_distinct: []`). Historical single-release baselines (e.g., `v8_api` declaring `id: doi:10.18130/V3/HIGT4C`) are flagged `referent_consistent: false` and can only match root single-release slots for the specific `resource_match_doi` matching their own `id`/`doi`.
3. **Adopted Generic `human_subject_research` Policy (Owner Decision, 2026-12-02):** For admissions-only clinical evidence without an explicit IRB or formal human-subjects-research statement, **omit `human_subject_research`** and keep clinical cohort facts in `instances`/`subpopulations`. Never set `involves_human_subjects: true` with a no-IRB caveat. Descriptive-only `human_subject_research` is permissible only when the source independently supports a relevant research/review fact. Missing IRB documentation does not establish absence of approval or exemption.
4. **Parent-Container Role Safeguard & `disallowed_slots`:** Omitting an optional boolean or enum sub-slot preserves a parent object **only** when the parent container's own role, subject, operational status, and remaining required fields are independently supported by the source. Items may declare `disallowed_slots` (disjoint from `allowed_structured_slots` and `acceptable_prose_slots`). For `supported_conditional_on_status` items, any populated disallowed slot (e.g., `ethical_reviews` for `CHORUS-021` or `labeling_strategies` for `CHORUS-024`, whether phrased in future or present tense) yields `status: disallowed_slot_hit`; for non-conditional items sharing general slots (e.g., compliance banners in `status`), cue-matched content inside the disallowed slot yields `disallowed_slot_hit` (`auto_confirmed_recall: false`, `placed_structured: false`, `needs_human_review: true`).

---

## 5. Evaluation Protocol & Automation Limits

The offline helper `scripts/adhoc/verify_and_score_benchmark_v1_20261202.py` provides two distinct functions:
1. **Strict Benchmark Integrity Verification (deterministic, gating on benchmark freeze):**
   - Verifies pinned adjudication authorities (`data_sheets_schema_all.yaml` `3.2.1`, `source_manifest.yaml`, `notes/adjudication_rulings_2026-09-01.md`), source bundles, and chunk manifests from immutable Git blobs at pinned commit `936158f39` against their frozen SHA-256 digests (so Benchmark v1 remains immutable even as `main` upgrades to newer schema versions such as `3.3.0`).
   - Verifies every `quote` in every item is a **verbatim substring** (whitespace-normalized) of the cited `chunk_id` and `line_span` in the bundle (empty `evidence: []` is allowed **only** when `referent_scope: datasheet_metadata` and `schema_evidence` is non-empty).
   - Verifies **zero bundle line-span overlap** between `diagnostic` and `held_out` evidence quotes.
   - Verifies every slot listed in `allowed_structured_slots`, `acceptable_prose_slots`, `forbidden_slots`, and `disallowed_slots` is a valid induced slot on `Dataset` in `data_sheets_schema_all.yaml` (`3.2.1`), with no overlap between `disallowed_slots` and permitted slots.
   - Verifies closed enums, `supported_conditional_on_status` operational-status invariant (`planned`/`in_progress`/`historical`), `supported_nested_resource` `resource_match_doi` requirement, valid `trap_spec` keys, unique item IDs, non-empty rationales, and deterministic denominator counts.
2. **Machine-Assisted Pre-Scoring Diagnostics (non-certifying, diagnostic split by default):**
   - Evaluates candidate D4D YAML records on `--splits diagnostic` by default (pass `--splits diagnostic held_out` explicitly only for Phase 3 validation), using alphanumeric token-boundary term matching (`term_in_text`) across both positive `match_spec` groups and negative `trap_spec` terms, and key-qualified boolean flattening (`<key>: true|false`).
   - Separates `auto_confirmed_recall` (`present_structured`, `present_nested_resource`, `present_structured_root`, `present_single_release_root`, `present_prose`) from items requiring human review (`needs_review_status_scope`, `present_other_slot_unverified`, `disallowed_slot_hit`) and `absent`.
   - Evaluates negative traps recursively across root `Dataset` and all nested `resources[]`, including Ruling 16's `forbid_route_only_distribution_format` and `forbid_terms_in_nested_key` checks.
   - **Explicit limit:** Automated lexical/path pre-scoring is **non-certifying** (`certifying: false`). It cannot certify semantic entailment, exact operational-status qualification, or subtle scope attribution. Final Phase 1 and Phase 3 pass/fail decisions require **blinded claim-level human/adjudicator review** over the per-item outputs, using the frozen benchmark items, scripts, authorities, and denominators recorded in `manifest.json`.
