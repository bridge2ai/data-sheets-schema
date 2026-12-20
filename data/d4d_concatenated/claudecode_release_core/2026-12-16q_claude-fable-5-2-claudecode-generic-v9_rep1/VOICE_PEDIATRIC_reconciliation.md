# VOICE_PEDIATRIC reconciliation report

- Version label: `2026-12-16q_claude-fable-5-2-claudecode-generic-v9_rep1`
- Method: `claudecode_release`; arm BASELINE (input documents only)
- Agent runtime: Claude Code (release); provider Anthropic; model claude-fable-5-2
- Mode: four-phase project agent, generic-v9 prompt (`src/download/prompts/d4d_generic_arm_prompt_v9.md`; `api prompts check` reports it canonical)
- Source bundle: `data/release_2026-12/VOICE_PEDIATRIC_preprocessed.txt` (md5 `e7ca700ac02130da12e879be349ceb28`, 3433 lines, 15 chunks)
- Source manifest: `source_manifest_2026-12.yaml`
- Temperature: unknown. This workflow does not observe the native runtime's sampling setting, and none is inferred.
- Date: 2026-12-16

## Outputs

| File | Path |
|---|---|
| Full record | `data/d4d_concatenated/claudecode_release/2026-12-16q_claude-fable-5-2-claudecode-generic-v9_rep1/VOICE_PEDIATRIC_d4d.yaml` |
| Core record | `data/d4d_concatenated/claudecode_release_core/2026-12-16q_claude-fable-5-2-claudecode-generic-v9_rep1/VOICE_PEDIATRIC_d4d_core.yaml` |
| Coverage receipt | `data/d4d_concatenated/claudecode_release_core/2026-12-16q_claude-fable-5-2-claudecode-generic-v9_rep1/VOICE_PEDIATRIC_coverage_receipt.yaml` |
| This report | `data/d4d_concatenated/claudecode_release_core/2026-12-16q_claude-fable-5-2-claudecode-generic-v9_rep1/VOICE_PEDIATRIC_reconciliation.md` |

## Referent and scope

The record describes release 2.0.0 of the Bridge2AI-Voice Pediatric Dataset on
PhysioNet, the referent the manifest scope declares. The landing page states
two DOIs: 10.13026/3ymv-t964 for v2.0.0 and 10.13026/mf9s-5r03 as the
latest-version DOI. The record's `id` and `doi` use the v2.0.0 DOI, because
the version, counts, dates and citation in the record are those of that
release; the latest-version DOI is carried in
`version_access.latest_version_doi`. Both records hold to that choice.

The manifest declares the adult Bridge2AI-Voice dataset related but distinct,
to be expressed in `related_datasets`. The record carries one
`related_datasets` entry for it, with the target URL the landing page states.
No source states a typed relation, so `relationship_type` is `references`
(the pediatric landing page points to the adult dataset) and the entry's
`source_caveats` says so. The adult dataset's DOI is in the manifest only, not
in the bundle, and is not written into the record.

Passages whose subject is the adult dataset were not used for the referent's
own slots. This covers the project documentation's Study Metadata and
Healthsheet sections (which state "The current v.2.0.0 dataset contains only
adult populations"), its adult disease-cohort and questionnaire tables, its
adult folder listing and its "Methods of De-identification for v3.0.0"
section. The record's top-level `source_caveats` states this.

The study protocol in the bundle is the University of South Florida
single-IRB protocol. It states that the Canadian institutions, including the
Hospital for Sick Children, apply for a separate research ethics board review.
Its provisions are therefore written in the record as that protocol's
statements, in its tense, and not as practice confirmed at the collection
site.

Scope check (`download scope --check --strict` on the pair): 2 records
checked; none is about a dataset its project declares distinct.

## Phase 1 — full generation

All 15 manifest chunks were read with the file-reading tool in manifest
order, and each chunk's receipt entry was written before the next chunk was
read. `bundle chunk --check --strict` reported the selected chunk manifest
current (15 canonical chunks) before reading began.

The full record passed schema validation and term validation on first
writing.

Phase 1 receipt correction loop: the first strict receipt check failed with
`slot_not_in_record` on `distribution_dates[2]` and reported 527 of 588
receiptable slots covered. The receipt entries had been addressed while
reading, before the record's final layout existed. The receipt was corrected
(addresses re-pointed to the final record paths, scalar-list slots addressed
at the list, and snippets added from chunks already read) with an entry kept
for every chunk. The re-run passed: 15/15 chunks reviewed, 510/510 snippets
verified, 588/588 slots with a receipt.

Chunk dispositions: 12 `extracted` (c002–c009, c011–c014), 2
`nothing_relevant` (c001 the concatenation preamble; c015 closing clauses of
the Data Transfer and Use Agreement template), 1 `redundant_with` (c010, the
data use agreement, whose text repeats the license in c009 and whose title is
receipted from c004).

## Phase 2 — core derivation

The core was derived from the validated full record with `derive core`; no
model judgment was involved. The command printed (first derivation, before
the Phase 3 corrections):

```json
{"derived": true, "rule": "shared slots copied from the full record; resources projected by id with full-only nested slots dropped; distributions built from file_collections (one per collection over the shared slots, total_bytes as bytes) and from each collection's File entries (one per file over the slots CoreDistribution and File share); dialect from the File entries when they agree on one value, else absent", "from": {"path": "data/d4d_concatenated/claudecode_release/2026-12-16q_claude-fable-5-2-claudecode-generic-v9_rep1/VOICE_PEDIATRIC_d4d.yaml", "md5": "9f628256e3dd897535b84eee9d95eb66"}, "identity_slots": 80, "projected_slots": ["resources"], "distribution_slots": {"collection": ["compression", "conforms_to", "conforms_to_standard", "description", "id", "name", "notes", "path", "source_caveats"], "file": ["bytes", "compression", "conforms_to", "conforms_to_standard", "description", "encoding", "format", "hash", "id", "md5", "media_type", "name", "notes", "path", "sha256", "source_caveats"]}, "conditional": {"dialect": "derived only when every File-level dialect in the full record agrees on one value"}}
```

The derived core passed schema validation, and the pair checker passed.

## Phase 3 — source and provenance audit

### Provenance

- Factual inputs read: the declared bundle only. Structural and procedural
  inputs read: the two schema files (through the schema digest, the
  validators and direct reads of class definitions), the selected source
  manifest, the provenance guard, the playbook and uniform rules, and
  repository checker code.
- No previously generated D4D record, evaluation or reconciliation report was
  read, opened or searched. Output directory names were listed once, to
  confirm that this label's two directories did not yet exist.
- The core's only input is this run's full record under the same label.

### Source conflicts and how they were handled

Source ranking from the manifest (strongest first): PhysioNet landing page
(tier 1); license, data use agreement, study protocol, Data Transfer and Use
Agreement (tier 2); project documentation (tier 3); NIH RePORTER page
(tier 4).

| Subject | What the sources say | Handling |
|---|---|---|
| Affiliation of Jordan Lerner-Ellis | Study protocol: Mount Sinai Hospital. Project documentation: Sinai Health. | Protocol ranks higher; its value is stated and the entry's `source_caveats` records both. |
| Spelling of two creators' names | Landing page: Jennifer Siu, Frank Rudzicz. Project documentation: Jennifer Sui, Frank Rudzizc. | Landing page ranks higher; its spellings are used and the entries' `source_caveats` record the difference. |
| Grant number | Landing page: 3OT2OD032720-01S1. RePORTER page: 3OT2OD032720-01S3, core project OT2OD032720. Project documentation: OT2OD032720 and two garbled award strings. | Not a conflict between comparable claims: two project numbers under one core project. Both are recorded as separate grants; the garbled strings are not recorded as grant numbers; `funders[0].source_caveats` explains. |
| Participant age | Abstract: aged 2–17. Eligibility text: 2 to 18 years of age. | Compatible (observed range against inclusion criterion). Each is kept in its own slot; noted in top-level `source_caveats`. |
| Principal investigator | License: Yael Bensoussan and Olivier Elemento are the Principal Investigators of the consortium. Project documentation: co-principal investigators. Study protocol and RePORTER: Yael Bensoussan. | Compatible. Both are recorded as `principal_investigator` on their own creator entries; noted in `creators[0].source_caveats`. |
| Commercial use | License for this dataset: exclusively non-commercial research. Project documentation Healthsheet: commercial and non-commercial research. | Different subjects: the Healthsheet describes the adult dataset. The pediatric license governs this record. |

### Findings and corrections

Nine findings were recorded and all nine were corrected in the full record.
By severity: 3 moderate (F1, F5, F6) and 6 minor (F2, F3, F4, F7, F8, F9);
3 + 6 = 9. By kind: 5 unsupported or mis-scoped assertions (F1, F2, F5, F6,
F9), 1 wording (F3), 1 missing evidence commentary (F4), 2 omissions
back-ported (F7, F8); 5 + 1 + 1 + 2 = 9.

| Finding | Slot | Change | Reason |
|---|---|---|---|
| F1 | `conforms_to_standard` | Removed | The enumerated value BIDS rested on a project-documentation sentence in a section whose folder listing is that of the audio dataset; the landing page describes this release only as "BIDS-like". `conforms_to` keeps the landing page's wording. |
| F2 | `subpopulations[2].subpopulation_elements_present` | Removed | The documentation says pediatric participants are grouped by age; no source states that the released data identifies those groups. The entry's `identification` text stays. |
| F3 | `direct_collection[0].collection_details` | Reworded | "one session per participant" was replaced by the source's sentence that all participants completed the recording and demographic data collection in one session. |
| F4 | `raw_sources[0].source_caveats` | Added | States why the Data Transfer and Use Agreement template's terms are placed with raw-audio access. |
| F5 | `participant_compensation` | Removed | The only evidence was the protocol's statement that compensation will be provided to the adult population only. An absence is not an entry; the statement now sits in top-level `source_caveats`. |
| F6 | `license_and_use_terms.data_use_permission` | Value narrowed | `general_research_use` was taken out; the license states non-commercial research purposes and names no primary permission category. `no_commercial_use` stays. |
| F7 | `use_repository[0]` | Added | The landing page's "Cited by" listing (citation data from OpenAlex, 1 publication at capture) had been omitted. Receipted from c003 and c004. |
| F8 | `file_collections[1].resources[7].description`, `file_collections[1].resources[9].description` | Added | The release notes' statements about the demographics and medical-conditions tables had been omitted. Receipted from c003. |
| F9 | `informed_consent[0].consent_type` | Removed | The value named who consented, not the type of consent the field asks for; no source states the consent modality for this release. |

Every added or changed value has its receipt in the existing entry of the
chunk its passage sits in. After the corrections the full record passed
schema and term validation, and the strict receipt check passed: 15/15
chunks reviewed, 514/514 snippets verified, 589/589 slots with a receipt (57
exempt).

### Decisions held without change

- No slot was filled from the documentation's Table 3 (validated
  questionnaires): the extracted table does not show which column each mark
  belongs to. Questionnaire names come from the landing page.
- `raw_data_format`, `collection_timeframes`, `maintainers`, `errata`,
  `retention_limit`, `extension_mechanism`, `known_biases`,
  `sensitive_elements`, `content_warnings`, `existing_uses`,
  `discouraged_uses` and `splits` stay empty: no passage about this dataset
  answers them. They were absent from the first draft as well.
- No contact person is recorded: the landing page directs questions to the
  corresponding author but the capture shows only that login is required.
- `publisher` is the PhysioNet site root, which is the leading part of the
  landing-page URL. The citation identifies PhysioNet by an RRID, whose
  prefix the schema does not declare, so that form was not written.
- Fragment identifiers were minted on the record's own id only where the
  schema requires an `id`: file collections, files, the two person objects
  and software tools for which the bundle states no URL. The two software
  tools with a stated repository URL carry that URL as their id.

## Phase 4 — re-derivation, checks, report

1. Re-derivation from the corrected full record (md5
   `43d974d6f56908efd53e69f4ebf4aa0b`): the command printed the same JSON as in
   Phase 2 with that md5; the derived core passed validation.
2. Pair checker: `PASS: 80 schema-identical slots; projected
   slots=['resources']; per-record slots (exempt, must
   differ)=['conforms_to_class', 'conforms_to_schema']`, with one warning,
   `semantic-review-required` on `file_collections` and `distributions`
   (deterministic matches 39: 3 at collection level, 36 at nested resource
   level; unmatched core distributions none).
3. Grounding: 2 grounded identifiers, 47 minted fragments, 0 absent.
4. Schema and term validation: full record passed both; core record passed
   both.
5. The completion header was stamped with `derive core --phase4-complete`
   after the checks above passed; the core was validated again (schema and
   term) and the pair checker re-run with the same result.

One pass of steps 1–3 was needed; no finding in Phase 4 required a change to
the full record, so no repair phase ran.

## Claims

| Slot | Change | Reason |
|---|---|---|
| `conforms_to_standard` | Removed | F1: the enumerated standard was not supported for this release. |
| `participant_compensation` | Removed | F5: an absence is not an entry; the statement moved to `source_caveats`. |
| `subpopulations[2].subpopulation_elements_present` | Removed | F2: the boolean was not attested for the released data. |
| `informed_consent[0].consent_type` | Removed | F9: the value did not answer the field. |

## Semantic review

- `file_collections` and `distributions` (the pair checker's `semantic-review-required` warning): the 3 collections and 36 files of the full record appear in the core as 39 distributions with the same ids; name, path, format, media type and description agree on every file; the core carries no distribution the full record lacks. reviewed: consistent
- Counts and sizes against the entries beneath them: neither record carries `total_file_count`, `total_size_bytes`, `file_count` or `total_bytes`, because the bundle states no file sizes and no file totals; the per-file row counts sit in file descriptions as the source states them. reviewed: consistent
- `dialect` and `is_tabular` against the files: no file carries a `dialect`, so the core derives none. `is_tabular` is true; the data files are 9 Parquet files whose rows hold identifiers and tensor data and 14 tab-separated tables, beside 12 JSON data dictionaries and 1 HTML summary. reviewed: consistent
- Historical and current release: the counts, date, DOI and file layout in the referent's own slots are those of v2.0.0. Statements about v1.0 and v1.1 appear only where they are labeled as such (`version_access`, `distribution_dates`, `anomalies`, `known_limitations` and two variable and two file descriptions). Statements about adult releases were not used. reviewed: consistent

## Slot counts

| Record | Top-level slots populated | Populated leaves |
|---|---|---|
| Full | 62 | 646 |
| Core | 57 | 571 |

These are observations, not targets. The full record lists 120 creators, 16
variables and 36 files in 3 file collections.

## Deviations from the prescribed procedure

- The Phase 3 corrections to the full record were applied with one inline
  script and not with the file-editing tool. The nine changes it made are the
  ones listed under Findings and corrections.
- The same script first applied the six matching receipt changes through the
  shell. Those were reverted to the receipt's last file-tool state and then
  made again with the file-editing tool, so the receipt's tool history replays
  to the bytes on disk.
- The Phase 2 `derive core` command was run inside a compound shell command
  with a variable assignment. The Phase 4 re-derivation and the
  completion-header stamp were each run as a single command.
- Inline read-only diagnostics were run to list unreceipted slots and to
  compare file collections with core distributions. No helper script was
  saved, because the run's instruction restricts written files to its declared
  outputs.

## Commands

```
.venv/bin/python -m data_sheets_schema.cli agents playbook --relative-toolchain
.venv/bin/python -m data_sheets_schema.cli bundle chunk --bundle data/release_2026-12/VOICE_PEDIATRIC_preprocessed.txt --chunk-manifest data/release_2026-12/VOICE_PEDIATRIC_preprocessed_chunks.yaml --manifest source_manifest_2026-12.yaml --check --strict
.venv/bin/python -m data_sheets_schema.cli download scope --manifest source_manifest_2026-12.yaml --project VOICE_PEDIATRIC
.venv/bin/python -m data_sheets_schema.cli schema digest --manifest source_manifest_2026-12.yaml --class Dataset
.venv/bin/python -m data_sheets_schema.cli --manifest source_manifest_2026-12.yaml download priority --project VOICE_PEDIATRIC
.venv/bin/python -c 'from linkml.validator.cli import cli; cli()' -s src/data_sheets_schema/schema/data_sheets_schema_all.yaml -C Dataset <full>
.venv/bin/python -c 'from linkml_term_validator.cli import main; main()' validate-data <full> --schema src/data_sheets_schema/schema/data_sheets_schema_all.yaml --target-class Dataset
.venv/bin/python -m data_sheets_schema.cli --manifest source_manifest_2026-12.yaml receipts check --method claudecode_release --label 2026-12-16q_claude-fable-5-2-claudecode-generic-v9_rep1 --project VOICE_PEDIATRIC --bundle data/release_2026-12/VOICE_PEDIATRIC_preprocessed.txt --chunk-manifest data/release_2026-12/VOICE_PEDIATRIC_preprocessed_chunks.yaml --strict
.venv/bin/python -m data_sheets_schema.cli derive core --full <full> --out <core>
.venv/bin/python -c 'from linkml.validator.cli import cli; cli()' -s src/data_sheets_schema/schema/data_sheets_schema_core_all.yaml -C CoreDataset <core>
.venv/bin/python -c 'from linkml_term_validator.cli import main; main()' validate-data <core> --schema src/data_sheets_schema/schema/data_sheets_schema_core_all.yaml --target-class CoreDataset
.venv/bin/python -m data_sheets_schema.d4d_pair_consistency --full <full> --core <core>
.venv/bin/python -c "... data_sheets_schema.grounding.check_run ..."   (the playbook's grounding program)
.venv/bin/python -m data_sheets_schema.cli derive core --full <full> --out <core> --phase4-complete
.venv/bin/python -m data_sheets_schema.cli download scope --manifest source_manifest_2026-12.yaml --project VOICE_PEDIATRIC --check --record <full> --record <core> --strict
.venv/bin/python -m data_sheets_schema.cli api prompts check
```

`<full>` and `<core>` stand for the two record paths under Outputs.

## Final results

- Full record: schema validation passed; term validation passed.
- Core record: schema validation passed; term validation passed; header
  carries `# Sources:` naming this run's full record and
  `# Phase 4 reconciliation: completed`.
- Pair checker: PASS, 80 schema-identical slots, one semantic-review warning,
  reviewed above.
- Grounding: 0 absent identifiers.
- Coverage receipt: strict check passed, 15/15 chunks, 514/514 snippets,
  589/589 slots.
- Scope check: passed.
- Reconciliation outcome: 9 Phase 3 findings, all corrected in the full
  record; core re-derived; no Phase 4 repair.

Written after this report, and therefore not described by it: the report-claims
check of this file, the live provenance record, the receipt check with
`--write`, and the `runs validate` and `runs check --strict` gates.
