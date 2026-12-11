# Why v9 fills fewer top-level fields

Investigation requested 2026-12-02, against repository commit
`936158f3925b4da5cb896f9d27e2c667e21f093a`. Historical records, prompts,
schemas, selections, and reviews are unchanged. No generation or rescoring ran.

The reported decline is reproducible. Its measured outcome is top-level field
breadth. The evidence identifies stricter treatment of inferred or out-of-scope
values and changes in where information is represented. It does not establish
a uniform loss of factual content, or isolate a causal effect of the v9 prompt,
model, runtime, or schema. CHORUS merits the first source-backed recall audit:
it loses both breadth and populated leaves on an unchanged input bundle.

## What was compared

The retained v8 cohort uses the September 4f labels for CHORUS and VOICE and
September 4g for AI_READI and CM4AI, each with three replicates. The rejected
AI_READI September 4f attempt is excluded. The two v9 cohorts are the November
22b agentic series and the November 25c release series, also three replicates.
VOICE_PEDIATRIC is recorded as an extra six records; it has no paired v8 baseline.

| Property | v8 API | v9 agentic, November 22b | v9 release, November 25c |
|---|---|---|---|
| Recorded model | claude-opus-5 | claude-opus-5-5 | claude-fable-5-2 |
| Execution | runner-controlled API phases | headless Claude Code | headless Claude Code release driver |
| Prompt | generic_v8 | generic_v9 | generic_v9 |
| Recorded schema version | 2.0.0 | 3.2.1 | 3.2.1 |

The later two cohorts share the exact prompt, full/core schemas, and four
playbook hashes. They still differ in model, Claude Code version, and launch
environment. They are a useful additional observation, not a controlled model
experiment. CHORUS, CM4AI, and VOICE have the same recorded input bundle bytes
in all three cohorts, according to their recorded bundle identities. These
provenance assertions do not independently establish which bytes the model
consumed. AI_READI's bundle changed, so it is excluded from any
claim that holds source evidence constant.

## Reproduced measurements

Values below are replicate 1 / 2 / 3, in the 97-slot universe used by the
repository's figure. `source_caveats` is excluded. The figure's exact pure
classification functions were reused, including its caveat-only distinction.

| Project | v8 API | v9 agentic | v9 release |
|---|---|---|---|
| AI_READI | 78 / 79 / 78 | 63 / 64 / 61 | 68 / 68 / 64 |
| CHORUS | 51 / 54 / 54 | 22 / 27 / 23 | 29 / 32 / 26 |
| CM4AI | 58 / 61 / 58 | 40 / 36 / 34 | 38 / 42 / 31 |
| VOICE | 79 / 77 / 79 | 60 / 58 / 62 | 64 / 69 / 69 |

This reproduces **51–79 for v8 and 26–69 for the final release series**.
Recovering each generation schema from its recorded Git commit and checking
its recorded SHA-256 shows that both historical schemas induce the same
97 Dataset slots. Restricting the counts to their intersection changes none
of the 42 measurements. A changed denominator or removal of top-level schema
slots therefore does not explain this result. This does not rule out effects
of changed descriptions, nested classes, validation constraints, or execution.

The canonical-selection note's raw key counts include `source_caveats`, which
explains its one-higher release counts. On these records the figure count and
simple nonempty count agree; that agreement is a measured property of this
cohort, not an assumption about the two classifiers.

The existing `receipts.populated_leaves` counter gives a different perspective:

| Project | v8 populated leaves | v9 release populated leaves |
|---|---|---|
| AI_READI | 525 / 525 / 449 | 493 / 560 / 463 |
| CHORUS | 235 / 278 / 251 | 104 / 106 / 117 |
| CM4AI | 422 / 473 / 479 | 669 / 377 / 620 |
| VOICE | 386 / 297 / 432 | 876 / 1,045 / 894 |

VOICE therefore has fewer root fields and substantially more populated leaf
values. CM4AI varies with representation and replicate. Neither counter is
unique supported-fact recall: leaves include identifiers, metadata, repeated
values, and commentary, and a root field can contain one or many entities.
The larger leaf counts do not establish improved accuracy either.

## Mechanisms supported by the retained evidence

**Stricter evidence handling removes some v8 field populations.** The v9
prompt adds rules R6–R14 to the v8 body, explicitly addressing dataset scope,
entity separation, inferred enum classifications, and absence statements
written as positive entries. Its header describes these as enforcement of
existing rules after adverse v8 reviews. In CHORUS v8 replicate 1,
`at_risk_populations` is true while its own caveat says that the value is an
inference from PICU/NICU admissions (full record lines 443–450). All three
release replicates omit that root field; release replicate 1 still names the
PICU/NICU admissions in `description` (lines 25–26). This Boolean example
reflects stricter application of the inherited general inference restriction,
not a new explicit Boolean rule in the added block. Restoring a slot solely to
increase the count would undo the evidence policy.

**Some losses are relocation and improved scoping.** CHORUS v8 replicate 1
puts planned community ethics focus groups in `ethical_reviews` and writes
that the project performs them (lines 424–432). The unchanged bundle's NIH
abstract says the project *will* perform them (line 45). Release replicate 1
preserves the planned focus groups and community perspectives in `description`
(lines 35–39); its reconciliation explicitly records that backport. The
`ethical_reviews` slot disappears without that source content disappearing.

VOICE release replicate 1 is another direct example. Its report says `errata`
was left empty, but its `updates` text retains the broken-parquet and diagnosis
corrections, and `version_access` retains the authorship correction (full
record lines 758–760 and 785). Release replicate 2 uses `errata` for those
corrections. Counting root fields separates these representations even when
the substantive correction is present in both.

**A changed root referent affects CM4AI.** The v8 replicate 1 root describes
the June release, while v9 replicate 1 describes the project dataset and places
release-specific metadata under `resources` (from line 644). DOI, version,
publication date, and citation can therefore occur below the root. The
transition table records all same-key nested occurrences, but those matches
are only leads for checking referent and value equivalence. They are not
automatically credited as the same fact.

**There are also bounded candidates for lost source detail.** The unchanged
CHORUS bundle names Standards and Data Acquisition discussion routes (lines
1279–1284) and a contributor/developer guide (lines 1349–1355). V8 replicate 1
includes these under `extension_mechanism` (lines 543–550). Ignore-inclusive
searches of the three release full records found no named discussion routes;
the guide is retained only in replicate 3 (lines 317–320). Mapping information
itself remains in all three. This is compression of supporting detail, not
loss of the whole subject; it also does not establish that software-support
routes belong in a slot about extending the dataset.

The CM4AI source's February 27, 2025 creation/deposit date (bundle lines
7646–7655), present in v8 replicate 1, has no matching date representation in
release replicate 1 after an ignore-inclusive search of ISO, natural-language,
and common numeric variants. Release replicates 2 and 3 retain it in caveats
and a resource respectively. This is a replicate-specific omission candidate,
not proof of a cohort-wide loss or an adjudicated important missing fact.

**The decline predates the release model switch.** The earlier Opus v9 cohort
already has lower root coverage in every project than v8. For CHORUS it fills
22–27 fields, compared with 26–32 for the later Fable release cohort. The
Fable change cannot by itself explain the v8-to-v9 drop. This comparison still
does not separate prompt, runtime, schema semantics, and model-generation
effects; Opus 5 and Opus 5.5 are different recorded models.

**The retained runtime evidence does not identify a simple cutoff failure.**
All 30 v9 transcripts were found at their recorded paths and parsed without
malformed lines. Each records one successful terminal result with `end_turn`.
Their provenance reports full bundle read coverage, zero unopened chunks,
and a source-audit attestation. These are recorded observations and attestations,
not proof of attention or exhaustive extraction. Per-message stop reasons are
absent, and complete capture of compaction events is not established. Thus the
logs do not justify ruling out earlier truncation or hidden compaction.

V8 used separately budgeted API phases; v9 used a native session spanning the
phases. The native provenance's shared-config `max_tokens: 16000` is not an
observed native cap and must not be treated as evidence of truncation. Token
snapshots in the runtime inventory are labeled lower bounds, not comparable
per-phase totals. The two execution designs remain a plausible contributor
that requires a controlled comparison. For CHORUS, the retained reconciliation
reports describe source backports and no removed slots, suggesting the narrow
root coverage arose during initial selection/representation rather than bulk
deletion during reconciliation.

**Passing the gates does not establish exhaustive extraction.** Receipts
check evidence attached to emitted values and record chunk dispositions. The
validator explicitly excludes proving that a `nothing_relevant` chunk truly
contains nothing relevant, or that a matched snippet entails its value
(`receipts.py`, `NON_CHECKS`). A sparse record can pass schema, pair, scope,
and receipt checks. The retained reviews also contain omissions and placement
defects. Those observations motivate a recall audit, but neither the gate
result nor the count of adverse review findings quantifies a paired factual
regression from v8.

## Recommended next work

1. **Adjudicate source-backed omissions before changing generation.** Start
   with CHORUS, then CM4AI: the former has the clearest contraction and a small,
   unchanged bundle; the latter tests nested release representation. Review
   each persistent and intermittent lost field using the bundle and schema.
   Record one disposition: supported fact missing, retained elsewhere,
   wrong-subject or wrong-release v8 value, unsupported inference, nonapplicable,
   or unresolved. Prior generated YAML can identify a candidate for review;
   it must not become factual authority for a new generation.
2. **Freeze a small source-backed benchmark.** Preserve source spans, referent,
   release, intended destination, and adjudication. Measure supported-fact
   recall, unsupported/wrong-scope claims, and structural placement separately.
   Keep top-level coverage and leaf counts as descriptive measures. Do not set
   a target of filling all 97 slots or treat v8 as a gold standard.
3. **Test the prompt contribution first under fixed conditions.** Prepare a
   registered v8-body versus v9-body comparison on CHORUS, holding the model
   revision, provider route, runtime, schema, bundle, budgets, and audit policy
   fixed. After explicit authorization, run one end-to-end canary through the
   intended launcher and verify persisted records and benchmark scoring before
   admitting the remaining runs. Use three independent replicates per condition;
   the canary counts as one of them. Test runtime and model in separate contrasts
   only if the first comparison leaves an actionable uncertainty.
4. **Trial an omission-focused audit while retaining evidence restrictions.**
   Have the audit map the benchmark's supported source facts to structured
   fields, scoped prose, or an explicit justified exclusion. Recheck the final
   full/core artifacts after reconciliation. Compare this against the unchanged
   v9 workflow; do not weaken scope, inference, absence, or term rules to recover
   density. Accept the candidate only when it recovers the adjudicated important
   omissions without adding unsupported or wrong-scope claims.

The follow-up is tracked in [issue 6524](https://github.com/bridge2ai/data-sheets-schema/issues/6524).
A concrete experiment and cost estimate should precede any request to run it.
This investigation changes no generation behavior or canonical selection.

## Evidence and reproduction

The qualitative examples above use these retained sources; line references
are to their bytes at the investigation's source commit.

| Project | Source bundle | v8 full record, replicate 1 | Release full record, replicate 1 |
|---|---|---|---|
| CHORUS | [Bundle](../../data/preprocessed/concatenated/CHORUS_preprocessed.txt) | [v8 record](../../data/d4d_concatenated/claudecode_api/2026-09-04f_claude-opus-5-api-generic-v8_rep1/CHORUS_d4d.yaml) | [Release record](../../data/d4d_concatenated/claudecode_release/2026-11-25c_claude-fable-5-2-claudecode-generic-v9_rep1/CHORUS_d4d.yaml) |
| CM4AI | [Bundle](../../data/preprocessed/concatenated/CM4AI_preprocessed.txt) | [v8 record](../../data/d4d_concatenated/claudecode_api/2026-09-04g_claude-opus-5-api-generic-v8_rep1/CM4AI_d4d.yaml) | [Release record](../../data/d4d_concatenated/claudecode_release/2026-11-25c_claude-fable-5-2-claudecode-generic-v9_rep1/CM4AI_d4d.yaml) |
| VOICE | [Bundle](../../data/preprocessed/concatenated/VOICE_preprocessed.txt) | [v8 record](../../data/d4d_concatenated/claudecode_api/2026-09-04f_claude-opus-5-api-generic-v8_rep1/VOICE_d4d.yaml) | [Release record](../../data/d4d_concatenated/claudecode_release/2026-11-25c_claude-fable-5-2-claudecode-generic-v9_rep1/VOICE_d4d.yaml) |

Additional interpretation comes from the [v9 prompt](../../src/download/prompts/d4d_generic_arm_prompt_v9.md),
the [receipt validator's stated non-checks](../../src/data_sheets_schema/receipts.py),
and the CHORUS [agentic reconciliation](../../data/d4d_concatenated/claudecode_agent_core/2026-11-22b_claude-opus-5-5-claudecode-generic-v9_rep1/CHORUS_reconciliation.md)
and [release reconciliation](../../data/d4d_concatenated/claudecode_release_core/2026-11-25c_claude-fable-5-2-claudecode-generic-v9_rep1/CHORUS_reconciliation.md).

- [Per-record measurements](metrics-v2/full/records.tsv): 42 records with full/core/
  provenance hashes, both numerator definitions, and historical-schema checks.
- [Complete slot transitions](metrics-v2/full/slot_transitions.tsv): 776 project,
  cohort, and slot comparisons, including all-three losses and nested-key paths.
- [Machine-readable diagnosis](metrics-v2/full/diagnostic.json): schema recovery,
  current/intersection slot sets, classifier and input hashes, and limitations.
- [Metric helper](../../scripts/adhoc/diagnose_v9_slot_coverage_20261202.py).
- [Runtime helper](../../scripts/adhoc/diagnose_v9_runtime_20261202.py).
- [Runtime inventory, v3](runtime/cohort-inventory-v3.json): 42 records with
  launch, instruction, schema, budget, observer, and transcript metadata;
  source contents are not copied into the inventory.

The earlier `metrics/` output is preserved but superseded: its `bundle` field
was null because the first helper read the wrong provenance field. Metrics v2
captures the actual recorded identity fields. The earlier runtime inventories
are also preserved but superseded by v3, which parses and hashes the same
captured bytes and rechecks all inputs before publication. These corrections
do not change the structural measurements or runtime conclusions.

Independent read-only review confirmed cohort selection, historical schema
identity, all tabled measurements, transitions, and causal limitations. Its
findings were recorded before correction: [runtime identity capture, 6525](https://github.com/bridge2ai/data-sheets-schema/issues/6525),
[bundle identity output, 6526](https://github.com/bridge2ai/data-sheets-schema/issues/6526),
and [Boolean-rule attribution, 6527](https://github.com/bridge2ai/data-sheets-schema/issues/6527).
The corrected runtime helper and v3 artifacts passed an independent re-review.

The CHORUS canary ran first; nonempty artifacts and hashes were verified before
the complete 42-record analysis. No records or schema sources were edited.
Run from a checkout with the selected cohorts and local dependencies:

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$PWD/src" python -B \
  scripts/adhoc/diagnose_v9_slot_coverage_20261202.py \
  --output .temp/v9-coverage-new-run
```

The output directory must be fresh. The helper refuses foreign source imports,
records the interpreter and relevant dependency versions, verifies input bytes
again before writing, and retains historical schema hashes. Analysis outputs
describe their recorded source commit; later commits that archive them do not
retroactively change that provenance.

Runtime reproduction additionally needs the retained local transcripts at the
paths recorded in provenance. Those transcripts are hashed and summarized,
not copied into this report. Use a fresh output filename:

```bash
PYTHONDONTWRITEBYTECODE=1 python -B \
  scripts/adhoc/diagnose_v9_runtime_20261202.py \
  --out notes/v9_coverage_diagnosis_20261202/runtime/new-inventory.json
```

Acceptance is limited to this offline diagnosis: reproduction of structural
counts, evidence identities, and review of the stated examples and limits.
No provider run, semantic rescore, or production-code test suite was performed.
The remaining scientific uncertainty is source-backed recall and attribution
among the changed generation factors; issue 6524 retains that follow-up.
