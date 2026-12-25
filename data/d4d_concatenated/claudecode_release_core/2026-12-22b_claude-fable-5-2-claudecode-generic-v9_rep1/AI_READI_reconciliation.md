# AI_READI reconciliation report

- Version label: `2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep1`
- Method: `claudecode_release`; arm: BASELINE (input documents only)
- Agent runtime: Claude Code (release); provider: Anthropic; model: claude-fable-5-2
- Mode: four-phase project agent, generic-v9 prompt (`src/download/prompts/d4d_generic_arm_prompt_v9.md`)
- Source bundle: `data/release_2026-12/AI_READI_preprocessed.txt` (md5 `61452f9a97b7bc0fe1d17c643382609e`, 6527 lines, 25 chunks)
- Chunk manifest: `data/release_2026-12/AI_READI_preprocessed_chunks.yaml`
- Source manifest: `source_manifest_2026-12.yaml`
- Full schema: `src/data_sheets_schema/schema/data_sheets_schema_all.yaml` (class `Dataset`)
- Core schema: `src/data_sheets_schema/schema/data_sheets_schema_core_all.yaml` (class `CoreDataset`)
- Repository commit: `3d1f8e6ca91ad6ca5e8884c30596da19b58cb20b`
- Temperature: unknown (not observed from the agent runtime). No sampling setting was inferred from the prompt, the model name or the effort level.
- Generated: 2026-12-22

## Referent and scope

The declared scope (`download scope --manifest source_manifest_2026-12.yaml --project AI_READI`) names one referent, "AI-READI dataset" (`https://doi.org/10.60775/fairhub.5`), and declares no related-but-distinct dataset.

The record's single referent is the public AI-READI dataset, version 4.0.0, published on FAIRhub under DOI 10.60775/fairhub.5 ("Flagship Dataset of Type 2 Diabetes from the AI-READI Project"). This is the entity the two highest-ranked sources (the FAIRhub API metadata and the FAIRhub landing page) describe, and both records hold to it.

Two other entities appear in the bundle and were kept out of the referent's own slots:

- Earlier versions 1.0.0, 2.0.0 and 3.0.0 (DOIs 10.60775/fairhub.1, .2, .3). They are recorded only with their version named: in `related_datasets`, `version_access` and `distribution_dates`.
- The controlled-access AI-READI dataset (sex, race/ethnicity, medications, zip code, EHR and genomics data under a Data Use Agreement). It has no identifier in the bundle and is not declared in the scope, so no `related_datasets` entry was written for it; the bundle's statements about it are summarized in the top-level `source_caveats` only.

The scope completion check on the final pair reports both records in scope ("none is about a dataset its project declares distinct").

## Phase 1 — full generation

The chunk manifest was checked first (`bundle chunk ... --check --strict`: "current ... 25 canonical chunks under the selected rule"). All 25 chunks were read with the file-reading tool in manifest order, and the receipt entry for each chunk was written before the next chunk was read, with one exception: chunks c019 (lines 5040–5095) and c020 (lines 5096–5132) were read in a single file-tool window, so the c019 entry was written after c020's text had been seen. Both entries were written immediately afterwards and before c021 was read.

Receipt dispositions: 22 chunks `extracted`, 3 chunks `nothing_relevant` (c001 concatenation preamble; c017 tail of the BMJ Open reference list; c019 author roster and affiliation list of the Nature Metabolism comment).

The full record was written after the last chunk and validated (schema and ontology terms) on the first attempt. The first strict receipt check then failed, and the receipt was corrected before Phase 2, as the Phase 1 correction loop allows; the full record was not changed by these corrections:

- 3 snippets did not verify (one quotation interrupted by a page break, one interrupted by an extraction artifact line, one sitting in the adjacent chunk) and were re-quoted from the chunk they belong to;
- 4 receipt paths addressed slots the written record does not have (the receipt was written while reading, before the record's final layout existed) and were re-addressed;
- 52 populated slots had no receipt, most of them because list-valued scalar slots are addressed at the list and not by member index; they were re-addressed or given a snippet from a chunk already read.

After correction: chunks 25/25 reviewed, snippets 553/553 verified, slots 535/535 with a receipt. Phase 2 started only after this check and both validations passed.

A populated-slot diagnostic that lists the uncovered slots was run inline against the installed receipts module (read-only, no file written); it informed the address corrections only.

## Phase 2 — core derivation

The core was derived by `derive core` from the validated full record; no model judgment was involved and nothing was copied by hand. Derivation facts printed by the final (Phase 4 step 3) run of the command:

```json
{"derived": true, "rule": "shared slots copied from the full record; resources projected by id with full-only nested slots dropped; distributions built from file_collections (one per collection over the shared slots, total_bytes as bytes) and from each collection's File entries (one per file over the slots CoreDistribution and File share); dialect from the File entries when they agree on one value, else absent", "from": {"path": "data/d4d_concatenated/claudecode_release/2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep1/AI_READI_d4d.yaml", "md5": "c2485b033cc97ee9308113f5e4e7404c"}, "identity_slots": 80, "projected_slots": ["resources"], "distribution_slots": {"collection": ["compression", "conforms_to", "conforms_to_standard", "description", "id", "name", "notes", "path", "source_caveats"], "file": ["bytes", "compression", "conforms_to", "conforms_to_standard", "description", "encoding", "format", "hash", "id", "md5", "media_type", "name", "notes", "path", "sha256", "source_caveats"]}, "conditional": {"dialect": "derived only when every File-level dialect in the full record agrees on one value"}}
```

The command was run four times in all: once in Phase 2, twice in Phase 4 step 1 (after the Phase 3 corrections and after the Phase 4 caveat addition), and once in Phase 4 step 3 with `--phase4-complete`.

## Phase 3 — source and provenance audit

### Provenance boundary

- Factual inputs read: the declared bundle only. Structural inputs: the full schema (through `schema digest --class Dataset` and direct reads of class definitions) and the playbook, provenance guard and uniform rules.
- The selected source manifest was consulted for the declared scope, the source ranking (`download priority`) and the canonical label ("AI-READI").
- No previously generated D4D record, evaluation or reconciliation report was read, opened or searched. The only contact with `data/d4d_concatenated/` outside this run's own directories was one count of directory names under `claudecode_release/` to confirm that the label directory did not yet exist.
- Every identifier in the record comes from the bundle or is a fragment minted on the record's own id (`doi:10.60775/fairhub.5`); the grounding check below confirms it.

### Source conflicts and how they were handled

Source ranking used (lowest tier strongest): tier 1 FAIRhub API metadata and FAIRhub landing page; tier 2 documentation pages, license, IRB protocol; tier 3 the two publications; tier 4 the NIH RePORTER page.

| Subject | What the sources say | Handling |
|---|---|---|
| Release date of 4.0.0 | FAIRhub API "Available" 2026-11-28; README table, landing page and changelog 2026-11-30 | Different date types, not shown to be the same event; `issued` carries 2026-11-30, `distribution_dates` keeps both, caveat (1) |
| Grant number spelling | one healthsheet answer "OT2ODO32644"; funding reference, README, study description, NIH RePORTER "OT2OD032644" | OT2OD032644 recorded, caveat (2) |
| What 4.0.0 contains | docs "About" page (tier 2): "pilot study phase", "enrollment is ongoing"; FAIRhub metadata (tier 1): final release, 4048 participants | tier 1 followed, caveat (3) |
| DOI of 2.0.0 | changelog (tier 2) links fairhub.3; FAIRhub versions list (tier 1) gives fairhub.2 | tier 1 followed, caveat (4) |
| Expansion of the name | "Exploratory" (FAIRhub, NIH RePORTER, IRB); "Equitable" (both publications) | both listed in `alternative_names`, caveat (5) |
| License label | landing page "Health Data License"; metadata "AI-READI custom license v2.0" | metadata name in `license`, caveat (6) |
| Cohort size and release cadence | publications: target 4000, yearly releases; IRB protocol: planned 4600; FAIRhub: 4048, last release | plans stated as plans or omitted; tier 1 followed, caveat (7) |
| De-identification | FAIRhub: no active de-identification needed, type "NoDeIdentification"; Nature Metabolism: PHI stripped via "Safe Harbor" | tier 1 followed, no `method` recorded, caveat on `is_deidentified` |
| Principal investigators | FAIRhub study description: sixteen "Study Principal Investigator" entries; Nature Metabolism (2024): a different, scrambled roster | FAIRhub roster recorded, caveat (8) |

### Findings and corrections

Six findings required a change to the full record across Phases 3 and 4 (five in Phase 3, one in Phase 4). Counted from the entries below: 3 medium, 3 low, 0 high.

| # | Phase | Severity | Location | Finding | Correction |
|---|---|---|---|---|---|
| F1 | 3 | medium | `collection_mechanisms` | One entry named "Questionnaires" merged eleven instruments the sources name one by one | Replaced by one entry for REDCap and one entry per questionnaire (eleven new entries); descriptions kept only where the scrambled Table 1 text names its own subject or sits beside the questionnaire name |
| F2 | 3 | medium | `raw_data_sources` | `source_type` values ("Electronic data capture system", "Device export", "Laboratory results") were classifications no passage states | Unsupported values taken out; see Claims |
| F3 | 3 | low | `collection_notifications` | A sentence about the return of individual results answered a neighboring question, not notification of data collection | Text shortened to the notification facts |
| F4 | 3 | medium | `sensitive_elements` | The text stated what the controlled-access dataset holds, which is a fact about another dataset | Reworded to what the bundle says about this dataset (sex, race/ethnicity, medications and zip code are not included) |
| F5 | 3 | low | `collection_mechanisms` | Entry name "Blood and urine collection for laboratory testing" joined two things with "and" | Renamed "Clinical laboratory testing", the term the protocol publication uses |
| F6 | 4 | low | `source_caveats` | Per-directory file counts and sizes do not sum to the stated totals (9 files, 630366 bytes) | Both figures and the differences recorded as caveat (14); neither stated total adjusted |

Every corrected or added value has a receipt in the chunk its passage sits in; the strict receipt check after the corrections reports chunks 25/25, snippets 567/567 verified, slots 551/551 with a receipt.

### Reviewed and retained without change

- `funders[0].id` carries the funder's ROR (`ROR:01cwqze88`, stated in the FAIRhub funding reference). The entry names the National Institutes of Health as grantor, and the identifier is the organization's own, taken from the evidence; it is not a minted label.
- Grants P30DK035816 and UL1TR003096 and the funder Research to Prevent Blindness come from the publications' funding statements about the research they report, not from the dataset's FAIRhub metadata; each carries a `source_caveats` saying so.
- `raw_data_sources[4].raw_data_format` (".csv" for the Dexcom G6) is read from a contiguous row of the protocol publication's device table; the other device formats in that table are not mapped to devices because the table is scrambled in the extraction.
- `sampling_strategies[0]` records `is_sample: false` (healthsheet: the dataset contains all enrolled participants) beside `is_random: false` (study description: "Non-Probability Sample"); the entry's caveat explains that the two answer different questions.
- Planned activities from the IRB protocol and the publications are worded as plans or attributed to the document that states them.

### Deliberate omissions

- Statements that something is absent (no data protection impact analysis, no formal external audit, no retention limit, no extension mechanism, no prior uses, no labels, no erratum, no use repository) fill no slot; they are listed in caveat (11).
- `existing_uses`, `errata`, `retention_limit`, `extension_mechanism`, `use_repository`, `data_protection_impacts`, `labeling_strategies`, `variables`, `at_risk_populations`, `is_tabular`, `created_on`, `download_url` and `status` are not populated: the bundle either states an absence or states nothing that answers the field.
- No `principal_investigator` beyond the sixteen persons the FAIRhub study description designates with that title.
- No registry identifier was supplied from outside the bundle.

## Phase 4 — re-derivation, checks, semantic review

Two validate-and-iterate loops were run. The first (after the Phase 3 corrections) passed every deterministic check, and the semantic review of totals found F6. The second (after the caveat was added) passed every check, after which the core was stamped with `--phase4-complete`.

Final check results:

- Full record: schema validation "No issues found"; term validation passed.
- Core record: schema validation "No issues found"; term validation passed.
- Pair checker: PASS, 80 schema-identical slots, projected slots `resources`; one `semantic-review-required` warning on `file_collections` ↔ `distributions` (28 deterministic matches: 10 collections, 18 files; no unmatched core distribution).
- Grounding: 28 identifiers grounded in the bundle, 31 minted fragments on the record's own id, 0 absent.
- Receipts (strict): chunks 25/25 reviewed, snippets 567/567 verified, slots 551/551 with a receipt (43 exempt).
- Scope check (strict): both records in scope.

One term-validation run of the full record ended with an `InterruptedError` raised while the interpreter was importing a package (a filesystem interruption, not a validation result); the same command was repeated at once and passed.

## Claims

| Slot | Change | Reason |
|---|---|---|
| `raw_data_sources[0].source_type` | Removed | Classification not stated by any passage (F2) |
| `raw_data_sources[1].source_type` | Removed | Classification not stated by any passage (F2) |
| `raw_data_sources[2].source_type` | Removed | Classification not stated by any passage (F2) |
| `raw_data_sources[3].source_type` | Removed | Classification not stated by any passage (F2) |
| `raw_data_sources[4].source_type` | Removed | Classification not stated by any passage (F2) |

No top-level slot left either record. The other corrections edited values in place or added entries; they are listed under "Findings and corrections" above.

## Semantic review

- `file_collections` ↔ `distributions` (pair checker warning): the 28 core distributions are the 10 file collections and their 18 files, matched by id, with name, path, description, standard, format and media type identical and each collection's `total_bytes` carried as `bytes`; reviewed: consistent.
- `total_file_count` against the entries beneath it: the nine datatype directories sum to 704813 files, 9 fewer than the stated 704822, and nine root-level metadata files are listed; the root-level collection carries no count of its own; reviewed: corrected (caveat (14) added to the full record's `source_caveats`, totals unchanged).
- `total_size_bytes` against the entries beneath it: the nine datatype directories sum to 8284221822198 bytes, 630366 fewer than the stated 8284222452564; the bundle states no size for the root-level files; reviewed: corrected (same caveat (14), totals unchanged).
- `dialect` and `is_tabular` against the files: neither record populates either slot and no file entry carries a dialect, so nothing was projected; the bundle describes a mix of tabular, imaging and waveform data; reviewed: consistent.
- Historical versus current release: counts, dates and identifiers of versions 1.0.0 to 3.0.0 appear only in `related_datasets`, `version_access` and `distribution_dates`, each with its version named; the referent's own counts (4048 participants, 704822 files, 8284222452564 bytes) and collection period come from the version 4.0.0 FAIRhub metadata; reviewed: consistent.

## Files changed

- `data/d4d_concatenated/claudecode_release/2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep1/AI_READI_d4d.yaml` — written in Phase 1, corrected in Phase 3 (F1–F5) and Phase 4 (F6).
- `data/d4d_concatenated/claudecode_release_core/2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep1/AI_READI_d4d_core.yaml` — derived only, never edited.
- `data/d4d_concatenated/claudecode_release_core/2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep1/AI_READI_coverage_receipt.yaml` — written during Phase 1, addresses corrected before Phase 2, receipts added for the Phase 3 corrections.
- `data/d4d_concatenated/claudecode_release_core/2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep1/AI_READI_reconciliation.md` — this report.
- Scratch output of commands (playbook view, schema digest, command logs) under the checkout's ignored `.temp/` directory; nothing else in the checkout was modified.

## Commands

All run from the checkout root.

```bash
.venv/bin/python -m data_sheets_schema.cli agents playbook --relative-toolchain
.venv/bin/python -m data_sheets_schema.cli bundle chunk --bundle data/release_2026-12/AI_READI_preprocessed.txt --chunk-manifest data/release_2026-12/AI_READI_preprocessed_chunks.yaml --manifest source_manifest_2026-12.yaml --check --strict
.venv/bin/python -m data_sheets_schema.cli download scope --manifest source_manifest_2026-12.yaml --project AI_READI
.venv/bin/python -m data_sheets_schema.cli --manifest source_manifest_2026-12.yaml download priority --project AI_READI
.venv/bin/python -m data_sheets_schema.cli --manifest source_manifest_2026-12.yaml schema digest --class Dataset
.venv/bin/python -c 'from linkml.validator.cli import cli; cli()' -s src/data_sheets_schema/schema/data_sheets_schema_all.yaml -C Dataset data/d4d_concatenated/claudecode_release/2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep1/AI_READI_d4d.yaml
.venv/bin/python -c 'from linkml_term_validator.cli import main; main()' validate-data data/d4d_concatenated/claudecode_release/2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep1/AI_READI_d4d.yaml --schema src/data_sheets_schema/schema/data_sheets_schema_all.yaml --target-class Dataset
.venv/bin/python -m data_sheets_schema.cli --manifest source_manifest_2026-12.yaml receipts check --method claudecode_release --label 2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep1 --project AI_READI --bundle data/release_2026-12/AI_READI_preprocessed.txt --chunk-manifest data/release_2026-12/AI_READI_preprocessed_chunks.yaml --strict
.venv/bin/python -m data_sheets_schema.cli derive core --full data/d4d_concatenated/claudecode_release/2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep1/AI_READI_d4d.yaml --out data/d4d_concatenated/claudecode_release_core/2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep1/AI_READI_d4d_core.yaml
.venv/bin/python -c 'from linkml.validator.cli import cli; cli()' -s src/data_sheets_schema/schema/data_sheets_schema_core_all.yaml -C CoreDataset data/d4d_concatenated/claudecode_release_core/2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep1/AI_READI_d4d_core.yaml
.venv/bin/python -c 'from linkml_term_validator.cli import main; main()' validate-data data/d4d_concatenated/claudecode_release_core/2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep1/AI_READI_d4d_core.yaml --schema src/data_sheets_schema/schema/data_sheets_schema_core_all.yaml --target-class CoreDataset
.venv/bin/python -m data_sheets_schema.d4d_pair_consistency --full data/d4d_concatenated/claudecode_release/2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep1/AI_READI_d4d.yaml --core data/d4d_concatenated/claudecode_release_core/2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep1/AI_READI_d4d_core.yaml
.venv/bin/python -c "<grounding check_run program from the playbook, with this run's full, core and bundle paths>"
.venv/bin/python -m data_sheets_schema.cli derive core --full data/d4d_concatenated/claudecode_release/2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep1/AI_READI_d4d.yaml --out data/d4d_concatenated/claudecode_release_core/2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep1/AI_READI_d4d_core.yaml --phase4-complete
.venv/bin/python -m data_sheets_schema.cli download scope --manifest source_manifest_2026-12.yaml --project AI_READI --check --record data/d4d_concatenated/claudecode_release/2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep1/AI_READI_d4d.yaml --record data/d4d_concatenated/claudecode_release_core/2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep1/AI_READI_d4d_core.yaml --strict
.venv/bin/python -c "<report_claims check_report program from the playbook, with this run's report, full and core paths>"
```

The closing sequence (`provenance record` with one `--phase` flag per phase performed, `receipts check ... --strict --write`, `runs validate`, `runs check --strict`) runs after this report is written, because the provenance record hashes the report.

## Final results

- Full record: 70 top-level slots populated; schema and term validation pass.
- Core record: 59 top-level slots populated; schema and term validation pass; header carries `# Sources:` naming the same-run full record and `# Phase 4 reconciliation: completed`.
- Pair checker: PASS. Grounding: 0 absent identifiers. Receipts: strict check passes. Scope: in scope.
- Reconciliation outcome: completed; six findings, all corrected in the full record, core re-derived; no repair phase was needed after this report.

## Limits of this report

- Temperature and other sampling settings of the agent runtime were not observed.
- The run ran in one shared context, so no per-phase token, tool-use or timing figures exist and none were estimated.
- The receipt check verifies that each snippet is verbatim text of its chunk and that each populated slot has one; whether a snippet supports the value it sits under, and whether the three `nothing_relevant` chunks truly held nothing, remain review judgments.
- Two tables of the BMJ Open protocol publication (Table 1 questionnaires, Table 4 devices) are scrambled in the bundle's text extraction; values depending on their cell ownership were recorded only where the text is unambiguous.
