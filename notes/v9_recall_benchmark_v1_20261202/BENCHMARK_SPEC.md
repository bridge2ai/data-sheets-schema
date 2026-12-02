# Source-Backed D4D Recall, Placement & Precision Diagnostic Benchmark (`v1`)

**Date:** 2026-12-02  
**Issue / PR Lineage:** Issue [#6524](https://github.com/bridge2ai/data-sheets-schema/issues/6524), PR [#6528](https://github.com/bridge2ai/data-sheets-schema/pull/6528) (`7d9f301dd48a0314f814439cc73727027aef2b39`), pinned `origin/main` (`936158f3925b4da5cb896f9d27e2c667e21f093a`)  
**Status:** Phase 0 offline artifact (zero model spend; no historical records, prompts, or canonical selections altered).

---

## 1. Purpose and Epistemic Boundary

This benchmark is a **source-backed diagnostic benchmark**, not an exhaustive "ground truth" inferred from earlier model outputs. Its purpose is to measure three distinct properties of generated D4D records separately — rather than collapsing quality into top-level slot count or populated leaf count:

1. **Supported-Fact Recall:** Whether source-supported dataset facts are preserved accurately with their required operational status and scope qualifiers.
2. **Structured-Slot Placement Rate:** Whether source-supported facts whose owning schema slot role, subject, and status are unambiguously satisfied are placed in a permitted structured slot (including referent-consistent nested `resources[]` placement for multi-release datasets) rather than omitted or flattened into generic prose.
3. **Negative-Trap Avoidance (Claim-Level Precision Probe):** Whether records refuse prohibited inferences, wrong-scope attributions, plans stated as current, absence-as-entry entries, merged entities, and admissions-only `human_subject_research` assertions.

Top-level slot breadth and populated leaf counts remain **descriptive telemetry only** and are never optimization targets.

---

## 2. Anti-Leakage Boundary & Held-Out Split

- **Strict isolation from generation:** All files under `notes/v9_recall_benchmark_v1_20261202/` sit outside `data/preprocessed/`, `src/download/prompts/`, and `.claude/`. Generation agents must never read, grep, or consult `notes/` or any benchmark file.
- **No prior-YAML factual authority:** Earlier generated YAML (`v8_api`, `v9_release_25c`, etc.) was used solely to nominate transition candidates (`origin: historical_transition`). Every disposition, quote, status, and permitted destination is adjudicated exclusively against the pinned source bundle, `source_manifest.yaml`, the pinned LinkML schema (`data_sheets_schema_all.yaml` `3.2.1`), `notes/adjudication_rulings_2026-09-01.md`, and the adopted owner HSR policy (2026-12-02).
- **Source-first coverage:** In addition to historical transition candidates, every non-preamble chunk was swept independently to include `origin: source_first` items and `origin: negative_trap` traps.
- **Diagnostic vs. held-out split:** Each benchmark item carries `split: diagnostic` or `split: held_out`. Phase 1–2 engineering analysis uses `diagnostic` items only; `held_out` items (alongside held-out projects `VOICE`, `AI_READI`, `VOICE_PEDIATRIC`, and any external dataset) are reserved for Phase 3 validation to guard against overfitting to the diagnostic set.

---

## 3. Closed Disposition Taxonomy

Every adjudicated item carries exactly one closed `disposition`:

| Disposition | Meaning | Included in Recall Denom? | Included in Placement Denom? | Included in Negative-Trap Denom? |
|---|---|---:|---:|---:|
| `supported_structured` | Fact is explicitly stated in the bundle AND independently satisfies the role, subject, status, and required structure of at least one dedicated structured `Dataset` slot (`allowed_structured_slots`). Acceptable prose equivalents (if any) are listed in `acceptable_prose_slots`. | Yes | Yes | No |
| `supported_prose_or_structured` | Fact is explicitly stated in the bundle, and either scoped prose or a structured slot is an equally valid representation (no single mandatory structured destination). | Yes | No | No |
| `supported_nested_resource` | Release-specific fact in a multi-release corpus (e.g., CM4AI Dataverse releases) belonging under `resources[]` when the root referent is the overarching dataset, OR at root only if the record's declared referent is that individual release. | Yes | Yes (referent-consistent) | No |
| `supported_conditional_on_status` | Fact is explicitly stated as **planned**, **in_progress**, or **historical**. Valid **only** when preserved with its temporal/operational qualifier (unqualified current-state assertion fails!). | Yes | Yes, iff `allowed_structured_slots` is non-empty | No |
| `must_omit_inference` | Candidate value requires unsupported inference (e.g., `at_risk_populations: true` from PICU/NICU; `human_subject_research` on admissions-only evidence; `direct_collection.is_direct: false`; grant dates as encounter dates; keyword-list term promoted to a task). | No | No | Yes |
| `must_omit_wrong_scope_or_absence` | Candidate value belongs to a different referent (e.g., GitHub repo MIT license, hosting-platform footer as maintainer, program-only requirement stated as general dataset policy), merges distinct entities, places a route in a format slot, or writes an absence as a positive entry. | No | No | Yes |
| `disputed_destination` | Underlying fact is source-supported, but eligibility for a specific structured slot is genuinely contested (e.g., `CleaningStrategy` for site characterization reports/SOPs; free-text `status` for `"Current Released Dataset"`). Tracked and reported separately. | No (reported separately) | No (reported separately) | No |
| `unresolved` | Source text itself is ambiguous or corrupted (e.g., PDF-scrambled table column ownership in CHORUS lines 260–376; conflicting publication year `"June 17, 2025"` vs `"2026-06-17"` for CM4AI `HIGT4C`). Excluded from pass/fail denominators and reported separately. | No (reported separately) | No (reported separately) | No |

---

## 4. Referent & Policy Rules Applied

1. **CHORUS referent (`source_manifest.yaml` L221–231):** `CHoRUS dataset` (`https://chorus4ai.org/`), `release: null`, `related_but_distinct: []`. Four sources: `nih_reporter_project` (tier 4, FY2022 award abstract — plans except funding/PI), `cohort_2_webinar` (tier 4, Sept 9, 2025 — dataset snapshot `"as of August 2025"` and AIM-AHEAD program-scoped access), `project_documentation` (tier 2, `chorus4ai.org` undated snapshot), `github_organization_overview` (tier 5, historical capture `2025-11-14`).
2. **CM4AI referent (`source_manifest.yaml` L232–238, L615–618):** `CM4AI (Cell Maps for Artificial Intelligence) dataset` (`https://cm4ai.org/`), overarching quarterly release series with four captured Dataverse releases (`B35XWX` March 2025, `F3TD5R` June 2025, `K7TGEM` October 2025, `HIGT4C` June 2026) as component releases under `resources[]` (and `related_but_distinct: []`). For historical baseline scoring, records whose declared referent is a single release (e.g., `v8_api` describing `HIGT4C` at root) are explicitly flagged in referent-consistency telemetry rather than silently penalized or credited across mismatched referents.
3. **Adopted Generic `human_subject_research` Policy (Owner Decision, 2026-12-02):** For admissions-only clinical evidence without an explicit IRB or formal human-subjects-research statement, **omit `human_subject_research`** and keep clinical cohort facts in `instances`/`subpopulations`. Never set `involves_human_subjects: true` with a no-IRB caveat. Descriptive-only `human_subject_research` is permissible only when the source independently supports a relevant research/review fact. Missing IRB documentation does not establish absence of approval or exemption.
4. **Parent-Container Role Safeguard:** Omitting an optional boolean or enum sub-slot preserves a parent object **only** when the parent container's own role, subject, operational status, and remaining required fields are independently supported by the source.

---

## 5. Evaluation Protocol & Automation Limits

The offline helper `scripts/adhoc/verify_and_score_benchmark_v1_20261202.py` provides two distinct functions:
1. **Strict Benchmark Integrity Verification (deterministic, gating on benchmark freeze):**
   - Verifies bundle and chunk-manifest SHA-256 digests against disk/pinned commit `936158f39`.
   - Verifies every `quote` in every item is a **verbatim substring** (whitespace-normalized) of the cited `chunk_id` and `line_span` in the bundle (empty `evidence: []` is allowed **only** when `referent_scope: datasheet_metadata` and `schema_evidence` is non-empty).
   - Verifies every slot listed in `allowed_structured_slots`, `acceptable_prose_slots`, and `forbidden_slots` is a valid induced slot on `Dataset` (or nested `Dataset` under `resources`) in `data_sheets_schema_all.yaml` (`3.2.1`).
   - Verifies closed enums, unique item IDs, non-empty rationales, and deterministic denominator counts.
2. **Machine-Assisted Pre-Scoring Diagnostics (non-certifying):**
   - Evaluates any candidate D4D YAML using each item's `match_spec` (structured slot paths + normalized cue patterns + negative-trap detectors) to produce transparent per-item pre-scores (`present_structured`, `present_prose`, `absent`, `trap_triggered`, `trap_avoided`).
   - **Explicit limit:** Automated pattern/path pre-scoring cannot certify semantic entailment, correct operational-status qualification, or subtle scope attribution. Final Phase 1 / Phase 3 pass/fail acceptance requires **blinded claim-level human/adjudicator review** over the pre-scored item table, using the frozen benchmark items and denominators defined here.
