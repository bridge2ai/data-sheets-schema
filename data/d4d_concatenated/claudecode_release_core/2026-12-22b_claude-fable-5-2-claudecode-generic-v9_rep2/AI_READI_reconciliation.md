# AI_READI reconciliation report

- Version label: `2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep2`
- Method: `claudecode_release`; mode: four-phase project agent, generic-v9 prompt; arm: BASELINE (input documents only)
- Agent runtime: Claude Code (release); provider: Anthropic; model: claude-fable-5-2
- Source bundle: `data/release_2026-12/AI_READI_preprocessed.txt` (md5 `61452f9a97b7bc0fe1d17c643382609e`, 6527 lines, 25 chunks)
- Chunk manifest: `data/release_2026-12/AI_READI_preprocessed_chunks.yaml`; source manifest: `source_manifest_2026-12.yaml`
- Full record: `data/d4d_concatenated/claudecode_release/2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep2/AI_READI_d4d.yaml`
- Core record: `data/d4d_concatenated/claudecode_release_core/2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep2/AI_READI_d4d_core.yaml`
- Coverage receipt: `data/d4d_concatenated/claudecode_release_core/2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep2/AI_READI_coverage_receipt.yaml`
- Temperature: unknown (not observed from the agent runtime). This workflow does not observe the native runtime's sampling settings; nothing here establishes an effective temperature or deterministic generation.
- Generated: 2026-12-23

## Referent

The manifest's scope declaration names one referent and no related-but-distinct dataset:
`AI-READI dataset <https://doi.org/10.60775/fairhub.5>`. Both records describe that referent:
version 4.0.0 of the public AI-READI dataset on FAIRhub (`id: doi:10.60775/fairhub.5`).

Consequences held throughout both records:

- Earlier versions (1.0.0, 2.0.0, 3.0.0) are stated as facts about those versions only, in
  `distribution_dates`, `version_access`, `errata` and `related_datasets`.
- The controlled-access dataset is a separate release with no identifier in the bundle. It has no
  `related_datasets` entry (the slot requires a target identifier) and is described only where a
  source describes it, in `license_and_use_terms.description` and
  `sensitive_elements[0].sensitivity_details`, never as content of the referent.
- The IRB protocol application and parts of the publications state plans. They are written as
  plans, in the source's tense, or left out.

## Phase 1 notes (generation and receipt)

- Chunk manifest check before reading: `current`, 25 canonical chunks under the selected rule.
- Every chunk was read with the file-reading tool and given a receipt entry. Three chunks are
  `nothing_relevant` (c001 preamble, c017 reference list, c019 author-list tail), 22 are `extracted`.
- **Order deviation, stated plainly:** chunks c019 (lines 5040-5095) and c020 (lines 5096-5132) were
  opened in one read window, so c020 was read before c019's receipt entry was written. Every other
  entry was written before the next chunk was opened.
- Receipt entries were written chunk by chunk before the record file existed, against a planned
  slot layout. The first strict receipt check, run before Phase 2, verified all 599 snippets but
  reported 9 slot addresses not in the record and 75 populated slots without a receipt. Both were
  address problems, corrected in the receipt before Phase 2:
  list-valued scalar slots are addressed at the list rather than by index; nine planned addresses
  were re-pointed at the slot that actually holds the value; and receipts were added from chunks
  already read. One value was added to the full record in that loop
  (`file_collections[9].resources[6].description`, the participants.tsv description, receipted from
  c006). The strict check then passed with 648/648 snippets verified and 614/614 slots receipted,
  and Phase 2 started only after that.
- No slot was populated from schema examples, model memory or any prior record.

## Phase 3 - Source and provenance audit

### Provenance boundary

- Factual inputs read: the declared bundle only. Structural inputs: the full schema (through
  `schema digest` and schema introspection). Also read: the provenance guard, the playbook and its
  executable view, the uniform rules, `d4d-agent.md`, the chunk manifest, and the manifest's scope,
  ranking and canonical label through the CLI.
- No previously generated D4D record, evaluation or reconciliation report was read, opened or
  searched. Output directories were touched only to confirm that this label's two directories did
  not yet exist.
- The core was produced only by `derive core` from this run's own full record and was never edited
  by hand.

### Findings

Sixteen findings, all in the full record, all corrected there. Severity counts are computed from
the rows below: 7 medium, 9 low, 0 high.

| # | Slot | Severity | Finding | Correction |
|---|---|---|---|---|
| 1 | `keywords` | medium | One member, "Type 2 Diabetes", came from the DataCite `resourceTypeValue`, which is not a keyword or subject list. | Member dropped; the slot keeps the nine terms the subject and keyword lists state. |
| 2 | `collection_consents[0].consent_details` | medium | IRB-protocol plan written in the present tense. | Restated as what the IRB protocol states will happen. |
| 3 | `collection_consents[0].description` | low | Community advisory board plan written as an existing provision; the protocol paper's report of an 11-person board was left out. | Restated as a plan; the protocol paper's statement back-ported (receipt c013). |
| 4 | `informed_consent[0].consent_scope` | medium | Plan for consent to secondary use written as done. | Restated in the future tense of the IRB protocol. |
| 5 | `informed_consent[0].consent_documentation` | low | Plan to email the signed form written in the present tense. | Restated as a plan. |
| 6 | `human_subject_research.regulatory_compliance` | medium | Plan for HIPAA authorization written as a completed practice. | Restated as what the IRB protocol states subjects will provide. |
| 7 | `participant_compensation[0].description` | low | Stipend timing, proration and travel-cost terms from the IRB protocol written in the present tense. | Restated as plans; the paid amount stays attributed to the healthsheet. |
| 8 | `participant_privacy[0].privacy_techniques` | medium | Storage safeguard from the IRB protocol written as applied. | Restated as what the protocol states will be done. |
| 9 | `participant_privacy[0].data_linkage` | medium | Coded-link storage plan written as applied. | Restated as a plan. |
| 10 | `direct_collection[0].collection_details` | low | IRB-protocol data sources written in the present tense. | Restated as a plan. |
| 11 | `sensitive_elements[0].sensitivity_details` | medium | The controlled-access dataset's contents written as a present fact; the healthsheet says it "will contain" them. | Restated with the source's tense and attribution. |
| 12 | `future_use_impacts[1].impact_details` | low | The source's qualifier "open-source" had been dropped from the quoted plan. | Qualifier restored. |
| 13 | `file_collections[0..8].conforms_to`, `file_collections[0..8].conforms_to_standard` | low | Shape: two standards joined in one scalar `conforms_to` on each of nine collections. | `conforms_to` now names the data-file standard alone with its one term; the CDS directory-naming statement is in each collection's `description`; CDS stays at dataset level. |
| 14 | `file_collections[7].description` | low | Omission: the changelog's version 3.0.0 "timezone" header field in the Garmin JSON files. | Back-ported, scoped to version 3.0.0 (receipt c012). |
| 15 | `file_collections[8].description` | low | Omission: the changelog's version 2.0.0 change to the CGM JSON "body" structure. | Back-ported, scoped to version 2.0.0 (receipt c012). |
| 16 | `source_caveats` | low | The "Exploratory" versus "Equitable" expansion of the acronym was carried in `alternative_names` without a note. | Note added (receipts c013 and the existing c005/c020 name receipts). |

Every changed value has its receipt in the existing entry of the chunk the passage sits in; no
second entry was created for any chunk. After the corrections the strict receipt check reports
652/652 snippets verified and 614/614 slots with a receipt.

### Source disagreements and how each is recorded

- **Release date.** Dataset metadata: made available on FAIRhub 2026-11-28. FAIRhub dataset page,
  README and changelog: version 4.0.0 dated 2026-11-30. An availability date and a version date
  are not shown to be the same event, so both are kept in `distribution_dates[0]`; `issued`
  carries the version date. Recorded in `source_caveats`.
- **De-identification.** Dataset metadata (ranked higher): no identifiers collected, no active
  de-identification needed. Nature Metabolism 2024 (ranked lower): public set stripped of PHI by
  the HIPAA Safe Harbor method. The metadata statement is recorded; no method is asserted;
  `is_deidentified.source_caveats` states both.
- **Version 2.0.0 DOI.** FAIRhub versions list and page: 10.60775/fairhub.2. Documentation
  changelog: 10.60775/fairhub.3 under its 2.0.0 heading. FAIRhub is ranked higher and is recorded;
  `related_datasets[1].source_caveats` states both.
- **Grant number spelling.** OT2OD032644 (structured funding reference, study identification, NIH
  RePORTER), 1OT2OD032644 (README), OT2ODO32644 (healthsheet, once). Recorded with the caveat.
- **Principal investigator's organization.** NIH RePORTER fiscal year 2022: University of
  Washington. Version 4.0.0 study metadata: Washington University in St. Louis. Different dates,
  so not treated as a conflict; the study metadata value is recorded with the caveat.
- **Enrollment target.** 4,000 (README, protocol paper), "4,000+" (NIH RePORTER), 4600 (IRB
  protocol). These are plans, not the dataset size of 4048 participants; recorded in
  `sampling_strategies[0].source_caveats`.
- **Visit length.** IRB protocol: approximately 3-4 hours. Protocol paper: 2.5 to 4 hours.
  Overlapping ranges; both stated in `acquisition_methods[0].source_caveats`.
- **License name.** "AI-READI custom license v2.0" (metadata), "AI-READI DATA LICENSE AGREEMENT
  (Version 2.0)" (license text), "Health Data License" (FAIRhub page). Recorded in
  `license_and_use_terms.source_caveats`.

### Derived figures

- `file_collections[9].file_count: 9` is this record's count of the nine root-level metadata files
  the dataset structure description lists. No source states it; the collection's
  `source_caveats` says so.
- The nine datatype directories' stated file counts sum to 704,813; with the 9 root-level files
  that equals the stated total of 704,822.
- The nine directories' stated sizes sum to 8,284,221,822,198 bytes against a stated total of
  8,284,222,452,564 bytes, a difference of 630,366 bytes. Neither figure was adjusted; both and
  the difference are in `source_caveats`.

### Reviewed and left as written

- `funders[2..6]` (Microsoft AI for Good Lab; Topcon Corporation; Optomed; iCare World; Carl
  Zeiss): the Nature Metabolism acknowledgement states cloud services support and device loans at
  no cost. They are kept as resource support, each with the support the source states. This is a
  judgment a reviewer may weigh differently; companies thanked only for research discounts are not
  listed.
- `creators[17..20]`: four people listed under "Principal Investigators" in the 2024 Nature
  Metabolism author list but not in the version 4.0.0 study metadata. Kept with that caveat, with
  no affiliation, because the extracted author list does not map affiliations reliably. Their
  `Person` ids are fragments on this record's own id; the other sixteen carry the ORCIDs the study
  metadata states.
- `variables` is empty. The bundle's two variable lists are the protocol paper's laboratory table,
  whose extracted text separates test names from units, and the IRB protocol's planned variable
  list, which includes controlled-access items. Neither states the released columns.
- `raw_data_sources[3..5]` carry no `raw_data_format`: the protocol paper's device table is
  scrambled in extraction, so the format-to-device mapping is not asserted
  (`preprocessing_strategies[1].source_caveats`).
- Enumeration slots left empty where no passage states the category: `bias_type` on three of four
  biases, `limitation_type`, the maintainers' `role`, `collection_type` on the nine datatype
  collections.
- Statements of absence (no retention limit, no extension mechanism, no data protection impact
  analysis, no external audit, no existing uses, no use repository, erratum "N/A") fill no slot
  and are kept in `source_caveats`. The four `errata` entries come from the changelog's version
  3.0.0 corrections and are scoped to that version.
- `at_risk_populations` carries a description only; no boolean is asserted from the IRB protocol's
  answers.

## Phase 4 - Re-derivation, checks, report

### Derivation

Phase 2 ran once on the validated Phase 1 record. After the Phase 3 corrections the core was
re-derived, and after the checks passed it was re-derived once more with `--phase4-complete` to
stamp the header. Output of the final derivation:

```json
{"derived": true, "rule": "shared slots copied from the full record; resources projected by id with full-only nested slots dropped; distributions built from file_collections (one per collection over the shared slots, total_bytes as bytes) and from each collection's File entries (one per file over the slots CoreDistribution and File share); dialect from the File entries when they agree on one value, else absent", "from": {"path": "data/d4d_concatenated/claudecode_release/2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep2/AI_READI_d4d.yaml", "md5": "aa645ebfdbb7516de6ca97865c0fed8a"}, "identity_slots": 80, "projected_slots": ["resources"], "distribution_slots": {"collection": ["compression", "conforms_to", "conforms_to_standard", "description", "id", "name", "notes", "path", "source_caveats"], "file": ["bytes", "compression", "conforms_to", "conforms_to_standard", "description", "encoding", "format", "hash", "id", "md5", "media_type", "name", "notes", "path", "sha256", "source_caveats"]}, "conditional": {"dialect": "derived only when every File-level dialect in the full record agrees on one value"}}
```

### Deterministic checks (final bytes)

- Pair checker: `PASS: 80 schema-identical slots; projected slots=['resources']`; one warning,
  `semantic-review-required` on `file_collections` and `distributions` (28 deterministic matches:
  10 at collection level, 18 at nested resource level; no unmatched core distribution). No errors.
- Identifier grounding: 28 grounded, 32 minted fragments on this record's own id, 0 absent.
- Schema validation: full record `No issues found`; core record `No issues found`.
- Term validation: full record passed; core record passed.
- Receipt check (`--strict`): 25/25 chunks reviewed, 652/652 snippets verified, 614/614 slots with
  a receipt (50 exempt); exit 0. Reported diagnostics, not gated: 36 snippets bear on no token of
  their value, and 76 entry-level receipts overlap one leaf.
- Scope check (`--check --strict` on the pair): neither record is about a dataset the project
  declares distinct.
- Reconcile loop: one pass. No checker finding required a change to the full record, so no repair
  phase ran.

### Informational counts

- Full record: 74 populated top-level slots. Core record: 64 populated top-level slots, of which
  `distributions`, `conforms_to_schema` and `conforms_to_class` are core-only.
- These are observations, not targets.

## Claims

No slots were removed.

## Semantic review

- `file_collections` and `distributions` (pair checker warning `semantic-review-required`): the ten collections and eighteen files project to 28 distributions with the same ids, names, standards and byte sizes; the root-level metadata collection carries no size in either record because no source states one - reviewed: consistent
- `total_file_count` against the entries beneath it: the ten collections' `file_count` values sum to 704,822, the stated total; nine of those values are stated and the tenth (9) is this record's count of the listed root-level files - reviewed: consistent
- `total_size_bytes` against the entries beneath it: the nine stated `total_bytes` values sum to 8,284,221,822,198 against a stated total of 8,284,222,452,564; the 630,366-byte difference is recorded in `source_caveats` and neither figure was adjusted - reviewed: consistent
- `dialect` and `is_tabular` against the files: no file states a dialect and the core derives none; `is_tabular` is left empty because the release mixes tabular files with imaging and waveform files and no passage classifies the dataset as tabular - reviewed: consistent
- Historical versus current release: version, counts, sizes, dates and collection period in the referent's own slots are the version 4.0.0 values; statements about versions 1.0.0 to 3.0.0 appear only in `distribution_dates`, `version_access`, `errata`, `related_datasets` and two version-scoped sentences in collection descriptions - reviewed: consistent

## Files changed

- Written: the full record, the core record (derived), the coverage receipt, this report.
- The provenance record `AI_READI_provenance.yaml` is written beside the core by the recorder
  after this report.
- Scratch files used during the run (rendered playbook view, schema digest, first receipt-check
  output, a copy of the Phase 1 full record for comparison) were kept under `.temp/` and deleted at
  the end of the run.

## Commands

```bash
.venv/bin/python -m data_sheets_schema.cli agents playbook --relative-toolchain
.venv/bin/python -m data_sheets_schema.cli bundle chunk --bundle data/release_2026-12/AI_READI_preprocessed.txt --chunk-manifest data/release_2026-12/AI_READI_preprocessed_chunks.yaml --manifest source_manifest_2026-12.yaml --check --strict
.venv/bin/python -m data_sheets_schema.cli download scope --manifest source_manifest_2026-12.yaml --project AI_READI
.venv/bin/python -m data_sheets_schema.cli --manifest source_manifest_2026-12.yaml schema digest --class Dataset
.venv/bin/python -m data_sheets_schema.cli --manifest source_manifest_2026-12.yaml download priority --project AI_READI
.venv/bin/python -c 'from linkml.validator.cli import cli; cli()' -s src/data_sheets_schema/schema/data_sheets_schema_all.yaml -C Dataset data/d4d_concatenated/claudecode_release/2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep2/AI_READI_d4d.yaml
.venv/bin/python -c 'from linkml_term_validator.cli import main; main()' validate-data data/d4d_concatenated/claudecode_release/2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep2/AI_READI_d4d.yaml --schema src/data_sheets_schema/schema/data_sheets_schema_all.yaml --target-class Dataset
.venv/bin/python -m data_sheets_schema.cli --manifest source_manifest_2026-12.yaml receipts check --method claudecode_release --label 2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep2 --project AI_READI --bundle data/release_2026-12/AI_READI_preprocessed.txt --chunk-manifest data/release_2026-12/AI_READI_preprocessed_chunks.yaml --strict
.venv/bin/python -m data_sheets_schema.cli derive core --full data/d4d_concatenated/claudecode_release/2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep2/AI_READI_d4d.yaml --out data/d4d_concatenated/claudecode_release_core/2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep2/AI_READI_d4d_core.yaml
.venv/bin/python -m data_sheets_schema.cli derive core --full data/d4d_concatenated/claudecode_release/2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep2/AI_READI_d4d.yaml --out data/d4d_concatenated/claudecode_release_core/2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep2/AI_READI_d4d_core.yaml --phase4-complete
.venv/bin/python -c 'from linkml.validator.cli import cli; cli()' -s src/data_sheets_schema/schema/data_sheets_schema_core_all.yaml -C CoreDataset data/d4d_concatenated/claudecode_release_core/2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep2/AI_READI_d4d_core.yaml
.venv/bin/python -c 'from linkml_term_validator.cli import main; main()' validate-data data/d4d_concatenated/claudecode_release_core/2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep2/AI_READI_d4d_core.yaml --schema src/data_sheets_schema/schema/data_sheets_schema_core_all.yaml --target-class CoreDataset
.venv/bin/python -m data_sheets_schema.d4d_pair_consistency --full data/d4d_concatenated/claudecode_release/2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep2/AI_READI_d4d.yaml --core data/d4d_concatenated/claudecode_release_core/2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep2/AI_READI_d4d_core.yaml
.venv/bin/python -m data_sheets_schema.cli download scope --manifest source_manifest_2026-12.yaml --project AI_READI --check --record data/d4d_concatenated/claudecode_release/2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep2/AI_READI_d4d.yaml --record data/d4d_concatenated/claudecode_release_core/2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep2/AI_READI_d4d_core.yaml --strict
```

The grounding check and the report-claims check were run as the playbook's inline programs
(`data_sheets_schema.grounding.check_run` and `data_sheets_schema.report_claims.check_report`).
Two read-only diagnostics were also run inline and write nothing: schema introspection of nested
class slots, and `data_sheets_schema.receipts.uncovered_receiptable_leaves` to list the slots the
first receipt check counted as unreceipted.

## Final results

- Full record: schema validation passed; term validation passed.
- Core record: schema validation passed; term validation passed; header carries
  `# Sources:` naming this run's full record and `# Phase 4 reconciliation: completed`.
- Pair checker: PASS, no errors, one semantic-review warning reviewed above.
- Grounding: 0 identifiers absent from the bundle.
- Receipts: strict check passed, 25/25 chunks, 614/614 slots.
- Scope: in scope.
- Phase 3: 16 findings, all corrected in the full record. Phase 4: no repair needed.
