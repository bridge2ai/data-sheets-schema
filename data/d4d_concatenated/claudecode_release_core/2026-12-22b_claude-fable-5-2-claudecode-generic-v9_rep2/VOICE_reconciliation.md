# VOICE reconciliation report

Label: `2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep2`
Method: `claudecode_release` · Arm: BASELINE (input documents only) · Mode: four-phase project agent, generic-v9 prompt
Runtime: Claude Code (release) · Provider: Anthropic · Model: claude-fable-5-2
Temperature: unknown (not observed from the agent runtime). The workflow does not observe the native runtime's sampling settings; no value is inferred.
Date: 2026-12-23

## Inputs and outputs

| Role | Path |
|---|---|
| Source bundle (only factual input) | `data/release_2026-12/VOICE_preprocessed.txt` |
| Chunk manifest | `data/release_2026-12/VOICE_preprocessed_chunks.yaml` (22 chunks, `current` under the selected rule) |
| Source manifest | `source_manifest_2026-12.yaml` |
| Full schema | `src/data_sheets_schema/schema/data_sheets_schema_all.yaml` (class `Dataset`) |
| Core schema | `src/data_sheets_schema/schema/data_sheets_schema_core_all.yaml` (class `CoreDataset`) |
| Full record | `data/d4d_concatenated/claudecode_release/2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep2/VOICE_d4d.yaml` |
| Core record | `data/d4d_concatenated/claudecode_release_core/2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep2/VOICE_d4d_core.yaml` |
| Coverage receipt | `data/d4d_concatenated/claudecode_release_core/2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep2/VOICE_coverage_receipt.yaml` |

## Referent

The declared scope names the referent as the Bridge2AI-Voice dataset (adult), project-level DOI 10.13026/37yb-1t42, and declares the Bridge2AI-Voice Pediatric Dataset (10.13026/mf9s-5r03) related but distinct, to be expressed under related datasets.

The record holds to that referent. Its identifier is the project-level DOI as a CURIE; its version, issue date, DOI slot, counts, files and license describe release 4.0.0, the current release in the bundle. The two pediatric chunks (c005 to c007) supply only the first related-dataset entry. Earlier adult releases appear only in the version history, the release dates and the second related-dataset entry (version 1.0 on Health Data Nexus).

## Phase 1 — full record

- All 22 manifest chunks were read with the file-reading tool, in manifest order, and each chunk's receipt entry was written before the next chunk was read.
- Receipt entries were first written with provisional slot paths, because the record's list indices were not fixed until every chunk had been read. After the full record was written, the receipt was rewritten once with the final paths (a correction of addresses and of which passage sits under which path, from the chunks already read; no chunk was re-read and no entry lost its chunk). After the first strict check passed with 10 list-valued slots reported without a receipt, the receipts for those lists were re-addressed from indexed paths to the list path the checker counts, and five snippets naming the University of South Florida were added.
- Schema validation: `No issues found`. Term validation: `Validation passed`.
- Strict receipt check before Phase 2: `chunks 22/22 reviewed · snippets 719/719 verified · slots 948/948 with a receipt (124 exempt)`, exit 0. Reported diagnostics, not gated: 11 snippets bear on no token of their value (classification slots and affiliation abbreviations) and 49 entry-level receipts overlap one leaf (file entries receipted by file name).

## Phase 2 — core derivation

Command:

```
.venv/bin/python -m data_sheets_schema.cli derive core --full data/d4d_concatenated/claudecode_release/2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep2/VOICE_d4d.yaml --out data/d4d_concatenated/claudecode_release_core/2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep2/VOICE_d4d_core.yaml
```

Output of the first derivation (from the Phase 1 full record, md5 `0f6740e06acc23df07c9cf8a8bed1a7b`):

```json
{"derived": true, "rule": "shared slots copied from the full record; resources projected by id with full-only nested slots dropped; distributions built from file_collections (one per collection over the shared slots, total_bytes as bytes) and from each collection's File entries (one per file over the slots CoreDistribution and File share); dialect from the File entries when they agree on one value, else absent", "from": {"path": "data/d4d_concatenated/claudecode_release/2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep2/VOICE_d4d.yaml", "md5": "0f6740e06acc23df07c9cf8a8bed1a7b"}, "identity_slots": 80, "projected_slots": ["resources"], "distribution_slots": {"collection": ["compression", "conforms_to", "conforms_to_standard", "description", "id", "name", "notes", "path", "source_caveats"], "file": ["bytes", "compression", "conforms_to", "conforms_to_standard", "description", "encoding", "format", "hash", "id", "md5", "media_type", "name", "notes", "path", "sha256", "source_caveats"]}, "conditional": {"dialect": "derived only when every File-level dialect in the full record agrees on one value"}}
```

The command validated the derived core (`linkml-validate: No issues found`).

## Phase 3 — source and provenance audit

### Provenance boundary

- Factual inputs read: the declared bundle, the chunk manifest, the source manifest and the two schemas. Instruction files read: the provenance guard, the uniform rules, the playbook (source and executable view) and the full-record method file.
- No previously generated D4D record, evaluation or reconciliation report was opened. The two output directories of this label were listed by name only, to confirm that no VOICE artifact existed under the label; they hold another project's files, which were not read. Scratch files of other runs under `.temp/` were not read.
- No identifier was supplied from memory: the grounding check reports 0 identifiers absent from the bundle.

### Findings

Seven findings, counted from the entries below: 3 moderate, 4 minor. All seven were corrected in the full record.

| # | Severity | Location | Finding | Correction |
|---|---|---|---|---|
| 1 | minor | fourth purpose entry | The value carried a statement about the size of the project team, which is not a purpose. | Value shortened to the stated deliverable and the protocol's sample size; the receipt for the team statement was taken out of the receipt file. |
| 2 | moderate | second subpopulation entry (neurological cohort) | The value placed the three diagnosis tables added in 4.0.0 (ataxia, essential tremor, Huntington's disease) under the neurological cohort; no passage assigns them to a cohort. | Sentence moved to the version history text, where the release notes state it; receipt re-addressed. |
| 3 | minor | acoustic task protocol entry | The value presented a list of 22 task names as the 22 tasks the documentation counts; the match rests on excluding the rows the table marks for the pediatric protocol, which is this record's reading, not a statement of the source. | Reworded to say what the table lists and which rows it does not mark as pediatric, without equating the list with the stated total. |
| 4 | minor (shape) | first raw data source entry, raw format | The value carried evidence commentary inside the format value. | Value reduced to the format; the commentary now sits in that entry's source caveats. |
| 5 | moderate | de-identification details | The value stated that the dataset does not achieve K-anonymization. The only source is a study-metadata section of the project documentation that describes an earlier release and that the 4.0.0 release page contradicts on a neighboring answer (narrative text fields). | Clause taken out of the text; its receipt taken out of the receipt file. |
| 6 | moderate | three sensitive element entries | Each entry asserted presence as a boolean. The only source is the healthsheet, written for an earlier release; the 4.0.0 release page does not state that race or sexual orientation data are in the current release. | The three presence booleans were removed (see Claims); the details now attribute the statement to the healthsheet and each entry carries a caveat. |
| 7 | minor | names of the second related-dataset entry and of the seventh external resource entry | Two names composed for this record used a variant of the project label where the manifest declares a canonical label. | Both names reworded. |

### Checks that needed no correction

- Counts: 48,226 recordings, 189.7 hours, 1,370 participants, five sites and 263 controls are stated by the 4.0.0 release page and are consistent wherever the record repeats them. The project documentation's figure of about 833 instances describes an earlier release; it appears only in a bias entry that names that release, and in the caveats.
- Source ranking: three disagreements were resolved by rank and recorded in caveats (two creator affiliations, where the IRB protocol outranks the 2025 publication, and the definition of high volume expert clinics, where the IRB protocol outranks the project documentation). One affiliation disagreement between sources of equal rank is represented by both values. The target size of the collection (10,000 voices, 30,000 voices, 30 000 participants) is recorded as each source states it.
- Plans: statements taken from the IRB protocol are worded as what the protocol states will happen (recruitment, consent storage, data retention, collection platforms). The timeframe entry reports the protocol's own completion markers and assigns no start or end date.
- Scope: no value in the referent's own slots rests on a pediatric passage. The pediatric task rows of the documentation's task table and the pediatric questionnaires are not listed among the collection mechanisms.
- Principal investigator: the two creators carrying that slot are designated co-principal investigators by the project documentation and Principal Investigators by the license; one is also named by the IRB protocol and the NIH project record. No other role was promoted.
- Enumerations: relationship types, the data use permission and file-level types are each receipted; variable data types, collection types, bias types and limitation types were left empty because no passage states the category.
- Identifiers: the record's identifier, DOI and page are stated by the bundle. Person, file and file collection identifiers are fragments on the record's own identifier. Software identifiers are the repository URLs the bundle states. No organization or person registry identifier appears in the bundle, so none is recorded.

### Slots left empty on the evidence

These were absent from the Phase 1 record and stay absent; they are continued omissions, not removals: publisher (the bundle names PhysioNet but states no identifier form for it), maintainers, download URL, total file count and total size, splits, errata, data protection impact assessments, content warnings, at-risk populations, imputation protocols and annotation analyses. Where the documentation states an absence (no erratum, no impact analysis, no predefined splits, no third-party IP restrictions, no export controls), the statement is kept in the top-level caveats.

### Receipts after Phase 3

Strict receipt check after the corrections: `chunks 22/22 reviewed · snippets 717/717 verified · slots 945/945 with a receipt (128 exempt)`, exit 0. The same two reported diagnostics as in Phase 1 remain (11 and 49).

## Phase 4 — re-derivation, checks and review

One pass; no check required a further change, so there was no repair phase.

1. Re-derived the core from the corrected full record (md5 `8ce6e7b01b20c5f009ccc85519ecb9e5`); the command's JSON is identical to the Phase 2 output above except for that md5.
2. Pair checker: `PASS: 80 schema-identical slots; projected slots=['resources']; per-record slots (exempt, must differ)=['conforms_to_class', 'conforms_to_schema']`, with the one warning `semantic-review-required` on file collections and distributions (114 deterministic matches: 8 at collection level, 106 at file level; no unmatched core distribution).
3. Grounding: distinct identifiers grounded 1, minted fragments 116, absent 0.
4. Validation of both records: schema `No issues found`, terms `Validation passed`, for the full record and for the core record.
5. Completion stamp: the core was re-derived with the completion flag, which wrote the `# Phase 4 reconciliation: completed` header line, and the core was validated again (schema and terms pass; pair checker PASS).
6. Scope check on the pair: `2 record(s) checked against the declaration`, none is about a dataset its project declares distinct, exit 0.

## Claims

| Slot | Action | Reason |
|---|---|---|
| `sensitive_elements[0].sensitive_elements_present` | Removed | Presence in the current release is not established; the only source describes an earlier release (finding 6). |
| `sensitive_elements[1].sensitive_elements_present` | Removed | Same reason (finding 6). |
| `sensitive_elements[2].sensitive_elements_present` | Removed | Same reason (finding 6). |

These three leaves were taken out of the full record in Phase 3 and are therefore absent from the derived core as well. No top-level slot was taken out of either record, and nothing was edited in the core by hand.

## Semantic review

- `file_collections` ↔ `distributions` (the pair checker's `semantic-review-required` warning): the 8 collections and 106 files of the full record each have one core distribution with the same identifier, name, path, description, format and media type; no core distribution lacks a counterpart. reviewed: consistent
- Counts and sizes against the entries beneath them: the record states no total file count, no total size and no per-collection file count or byte size, because the bundle states none; there is no aggregate to compare with the entries. reviewed: consistent
- Dialect and tabular flag against the files: no file entry carries a dialect, so the core carries none; the tabular flag is true, and every data file listed is a Parquet table or a tab-separated table, the remaining entries being JSON data dictionaries and one HTML summary. reviewed: consistent
- Historical versus current release: the version, issue date, DOI, counts, file list and license are those of release 4.0.0; earlier releases appear only in the version history, the release dates, the second related-dataset entry and the caveats. Statements that the documentation makes about earlier releases were qualified or taken out in Phase 3 (findings 5 and 6), before this review. reviewed: consistent

## Files changed

- Full record: written in Phase 1; edited in Phase 3 for findings 1 to 7.
- Coverage receipt: written chunk by chunk in Phase 1; rewritten once with final paths before Phase 2; edited in Phase 3 (two receipts taken out, one re-addressed).
- Core record: derived in Phase 2, re-derived in Phase 4, re-derived with the completion flag; never edited by hand.
- This report.

## Commands

```
.venv/bin/python -m data_sheets_schema.cli agents playbook --relative-toolchain
.venv/bin/python -m data_sheets_schema.cli bundle chunk --bundle data/release_2026-12/VOICE_preprocessed.txt --chunk-manifest data/release_2026-12/VOICE_preprocessed_chunks.yaml --manifest source_manifest_2026-12.yaml --check --strict
.venv/bin/python -m data_sheets_schema.cli download scope --manifest source_manifest_2026-12.yaml --project VOICE
.venv/bin/python -m data_sheets_schema.cli --manifest source_manifest_2026-12.yaml download priority --project VOICE
.venv/bin/python -m data_sheets_schema.cli --manifest source_manifest_2026-12.yaml schema digest --class Dataset
.venv/bin/python -c 'from linkml.validator.cli import cli; cli()' -s src/data_sheets_schema/schema/data_sheets_schema_all.yaml -C Dataset <full>
.venv/bin/python -c 'from linkml_term_validator.cli import main; main()' validate-data <full> --schema src/data_sheets_schema/schema/data_sheets_schema_all.yaml --target-class Dataset
.venv/bin/python -m data_sheets_schema.cli --manifest source_manifest_2026-12.yaml receipts check --method claudecode_release --label 2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep2 --project VOICE --bundle data/release_2026-12/VOICE_preprocessed.txt --chunk-manifest data/release_2026-12/VOICE_preprocessed_chunks.yaml --strict
.venv/bin/python -m data_sheets_schema.cli derive core --full <full> --out <core>
.venv/bin/python -m data_sheets_schema.d4d_pair_consistency --full <full> --core <core>
.venv/bin/python -c "... data_sheets_schema.grounding.check_run(<full>, <core>, <bundle>, uriorcurie_slots()) ..."
.venv/bin/python -c 'from linkml.validator.cli import cli; cli()' -s src/data_sheets_schema/schema/data_sheets_schema_core_all.yaml -C CoreDataset <core>
.venv/bin/python -c 'from linkml_term_validator.cli import main; main()' validate-data <core> --schema src/data_sheets_schema/schema/data_sheets_schema_core_all.yaml --target-class CoreDataset
.venv/bin/python -m data_sheets_schema.cli derive core --full <full> --out <core> --phase4-complete
.venv/bin/python -m data_sheets_schema.cli download scope --manifest source_manifest_2026-12.yaml --project VOICE --check --record <full> --record <core> --strict
```

A read-only inline call of `data_sheets_schema.receipts.check` was also used once in Phase 1 to list which slots the strict check counted without a receipt. The chunk-currency check reported `current ... 22 canonical chunks under the selected rule`.

## Final results

| Item | Result |
|---|---|
| Full record, top-level slots | 71 |
| Core record, top-level slots | 63 |
| Full record validation (schema, terms) | pass, pass |
| Core record validation (schema, terms) | pass, pass |
| Pair checker | PASS, 80 schema-identical slots, 1 semantic-review warning reviewed above |
| Grounding | 0 identifiers absent from the bundle |
| Coverage receipt (strict) | 22/22 chunks, 717/717 snippets, 945/945 slots |
| Scope check | in scope |
| Phase 3 findings | 7 (3 moderate, 4 minor), all corrected |
| Phase 4 | completed in one pass; no repair phase |

Line counts, informational only: full record 1496 lines, core record 1455 lines.

## Limitations

- The runtime's temperature and token usage are not observed by this agent and are not estimated here.
- The receipt validator verifies that each snippet is in its chunk; whether a snippet supports the value above it, and whether the two chunks marked as holding nothing relevant (c001, c016) truly hold nothing, remain review judgments.
- Creator affiliations come from sources dated between 2023 and 2025 and may not be current.
- The provenance record, the written receipt block and the run validation follow this report and are not described in it.
