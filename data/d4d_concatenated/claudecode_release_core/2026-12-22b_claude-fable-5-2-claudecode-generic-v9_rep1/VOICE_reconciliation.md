# VOICE reconciliation report

Run label: `2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep1` · method `claudecode_release` · arm BASELINE (input documents only) · mode four-phase project agent, generic-v9 prompt.

- Full record: `data/d4d_concatenated/claudecode_release/2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep1/VOICE_d4d.yaml`
- Core record: `data/d4d_concatenated/claudecode_release_core/2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep1/VOICE_d4d_core.yaml`
- Coverage receipt: `data/d4d_concatenated/claudecode_release_core/2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep1/VOICE_coverage_receipt.yaml`
- Source bundle: `data/release_2026-12/VOICE_preprocessed.txt` (md5 `560259db8ec6daa73067facdaffb89b4`, 5778 lines, 22 chunks)
- Chunk manifest: `data/release_2026-12/VOICE_preprocessed_chunks.yaml` · source manifest: `source_manifest_2026-12.yaml`

Temperature is unknown: it was not observed from the agent runtime, and nothing in this run establishes a sampling setting.

## Referent

The declared scope names the referent as the Bridge2AI-Voice dataset (adult), `https://doi.org/10.13026/37yb-1t42`, and declares the Bridge2AI-Voice Pediatric Dataset (`https://doi.org/10.13026/mf9s-5r03`) related but distinct, to be expressed as `related_datasets`, with its documentation in bundle source `physionet_pediatric_2_0_0`.

The record describes the adult dataset as PhysioNet release 4.0.0 (published Oct. 19, 2026). Its `id` is the project-level DOI the release page shows as "DOI (latest)", written as the CURIE `doi:10.13026/37yb-1t42`; `doi` carries the version DOI `10.13026/hh2a-kn84` that the recommended citation uses. The choice is held across both records. Chunks c005–c007 (the pediatric release page) supply only the one `related_datasets` entry; no pediatric fact fills any of the referent's own slots.

## Evidence boundary

- Factual inputs read: the declared bundle (every chunk, through the file-reading tool, in manifest order), the selected source manifest, the chunk manifest, the two schemas and the schema digest, the playbook, the provenance guard and the uniform rules.
- No previously generated D4D record was opened, searched or consulted. The run's output directories already held another project's files under this label; their names were listed once to confirm no VOICE artifact existed and none was opened.
- No live web content was fetched.
- Scratch files written outside the declared outputs, all under `.temp/`: the playbook view, the schema digest and one captured receipt-check output. They carry no dataset facts.
- Diagnostics on the receipt (which slots lacked a receipt, which snippets were unattesting) were run as inline read-only calls to `data_sheets_schema.receipts`; no helper script was saved.

## Phase 1 — full record and coverage receipt

All 22 chunks were read and receipted in order: 18 `extracted`, 1 `redundant_with` (c013, the data use agreement, which repeats the license in c012), 3 `nothing_relevant` (c001 preamble, c016 PMC page tail, c022 agreement closing clauses).

The first strict receipt check, run before Phase 2, passed its floors (22/22 chunks, 789/790 snippets verified, 963/1019 slots with a receipt). Before deriving the core the receipt and record were corrected, using only chunks already read:

- scalar-list slots were re-addressed from indexed paths to the list path the validator counts (`keywords`, `alternative_names`, `release_dates`, `versions_available`, `data_use_permission`, `restrictions`, `irb_approval`, `regulatory_compliance`, `annotator_demographics`, and each `external_resources` link list);
- one unattesting snippet (`file_collections[6].name`) was replaced with a longer quotation;
- receipts were added for entry names and collection paths the sources supply;
- six entry names that were this run's own labels, with no source wording behind them, were removed from the full record (rows in `## Claims`); three others were reworded to the sources' wording (`data_collectors[0].name`, `external_resources[4].name`, `external_resources[5].name`).

The check was re-run after each change. Final Phase 1 state: 22/22 chunks reviewed, 823/823 snippets verified, 1013/1013 receiptable slots with a receipt.

## Phase 2 — derivation

The core was derived by projection from the validated full record; no model judgment was involved. The command printed:

```json
{"derived": true, "rule": "shared slots copied from the full record; resources projected by id with full-only nested slots dropped; distributions built from file_collections (one per collection over the shared slots, total_bytes as bytes) and from each collection's File entries (one per file over the slots CoreDistribution and File share); dialect from the File entries when they agree on one value, else absent", "from": {"path": "data/d4d_concatenated/claudecode_release/2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep1/VOICE_d4d.yaml", "md5": "3f345e8980bb29abbdb9ea836a80f9a5"}, "identity_slots": 80, "projected_slots": ["resources"], "distribution_slots": {"collection": ["compression", "conforms_to", "conforms_to_standard", "description", "id", "name", "notes", "path", "source_caveats"], "file": ["bytes", "compression", "conforms_to", "conforms_to_standard", "description", "encoding", "format", "hash", "id", "md5", "media_type", "name", "notes", "path", "sha256", "source_caveats"]}, "conditional": {"dialect": "derived only when every File-level dialect in the full record agrees on one value"}}
```

The md5 above is the Phase 1 full record. After the Phase 3 corrections the full record's md5 is `34445f790c9eaedbbcd15468df250d51`, and the Phase 4 re-derivations (below) report that value with the same rule and slot lists.

## Phase 3 — source and provenance audit

Schema and term validation of the full record were re-run and passed. The read history confirms the evidence boundary above. The full record was then checked against the bundle value by value; the core, being a projection, was not audited as a second source.

### Findings

Ten findings were recorded, all in the full record. Severity is this audit's own grading: 3 medium, 7 low, 0 high.

| # | Severity | Slot | Finding | Source | Correction |
|---|---|---|---|---|---|
| 1 | medium | `data_governance.committee_name` | Mis-scoped role. The Data Access Compliance Office reviews requests for raw audio; for this release the PhysioNet team reviews credentialing. c002: "Please reach out to the access committee if you are interested in access" follows "Accessing raw audio is a more involved process". | c002, c008 | Slot emptied; the office stays named in `data_governance.access_review_process` and `raw_sources[0].raw_data_details`, where its scope is stated. |
| 2 | medium | `raw_data_sources[0].raw_data_format` | Not stated as a raw form. The only support was the `.wav` extension in the documentation's folder layout of the audio dataset, which is the extension distributed files carry, not a statement of the form before processing. | c010 | Slot emptied; the `.wav` observation stays in `raw_data_sources[0].source_description`. |
| 3 | medium | `data_collectors[0].collector_details` | Lost qualifier. "Data is collected in the clinic" read as true of every recording, while the same passage limits the absence of remote collection to the initial release and the 4.0.0 participant table records "whether any data was collected remotely". | c008, c003 | Value now attributes the statement to the documentation, quotes its limit, and states what the 4.0.0 table records. |
| 4 | low | `sampling_strategies[0].why_not_representative` | Lost scope. The reason comes from the Healthsheet, written for an earlier release. | c009 | Scope stated in the value itself. |
| 5 | low | `known_limitations[1]` to `known_limitations[4]` | Lost scope. Four Healthsheet statements were written as current facts. | c009, c010 | Each value now names the Healthsheet as its source and, where it describes a state, the earlier release. |
| 6 | low | `known_biases[0]` to `known_biases[3]` | Lost scope, as above. | c008, c010 | Each value now names its source. |
| 7 | low | `anomalies[1]` | Lost scope, as above. | c009 | Scope stated in the value. |
| 8 | low | `missing_data_documentation[3]` | Lost scope, as above (two leaves). | c009 | Source named in both leaves. |
| 9 | low | `machine_annotation_tools` | Omission. The automatic transcription tools were recorded only under preprocessing and cleaning software. | c003 | Back-ported: one entry listing Whisper large-v3-turbo, CrisperWhisper and Qwen3-ASR, with receipts. |
| 10 | low | `variables` | Omission. Three session columns the release notes name were not listed. | c004 | Back-ported: `session_index`, `session_local_hour`, `session_seconds_since_first_session`, each with its own receipt. |

Every corrected or added value carries a receipt in the existing entry of the chunk its passage sits in; no chunk has a second entry. After the corrections: schema and term validation passed, and the strict receipt check reported 22/22 chunks reviewed, 834/834 snippets verified and 1019/1019 receiptable slots with a receipt (136 exempt).

### Source disagreements examined

These were checked for comparability before any ranking was applied; the manifest ranks the release page first (tier 1), the license, data use agreements and IRB protocol second, the documentation site, feasibility article and white paper third, and the NIH project page fourth.

- **Earlier-release documentation.** The documentation site's Healthsheet and study-metadata sections describe earlier releases ("the current v.2.0.0 dataset", "around 833 instances", version 3.0.0). Where the 4.0.0 release page contradicts them, the documentation's statement was not carried: English as the only language, no cleaning and no excluded instances, removal of narrative text and household income, Health Data Nexus hosting, a 12-month collection period, and transcriptions of free speech. Top-level `source_caveats` lists each.
- **Planned size.** IRB protocol and white paper: 30,000; documentation: 10,000 voices, 10,000 anticipated by 2027. These may be targets for different dates, so comparability is uncertain; the higher-ranked protocol's figure is stated and both are kept in `purposes[1].source_caveats`. Neither is the size of this release.
- **Standards.** Release page: "BIDS-like folder structure"; documentation: converted "to be compliant with the Brain Imaging Data Structure v1.9.0". The higher-ranked page does not claim conformance, so `conforms_to` and `conforms_to_standard` are empty and the disagreement is in `source_caveats`.
- **Affiliations.** Frank Rudzicz and Alistair Johnson: the IRB protocol's value is stated and the feasibility article's differing value is in the entry's caveat. Vardit Ravitsky: the three sources share a rank, so both affiliations are kept.
- **Collection device.** Tablet (release page), iPad app (Healthsheet), smartphone application (documentation overview, feasibility article). Not established as a conflict; all are kept in `collection_mechanisms[0]`.
- **High volume expert clinics.** More than 50 patients per month (documentation) and over 1000 patients per year (IRB protocol) are different definitions, not comparable counts; the difference is noted in `sampling_strategies[0].source_caveats`.

### Deliberate omissions

- `publisher`: the sources name PhysioNet and give an RRID, a prefix the schema does not declare, and state no other identifier for it.
- Collection sites: the release gives them as pseudonyms (site_A to site_E). The protocol's list of participating institutions describes the study plan, so no institution is recorded as a collector of this release.
- Imaging, genomic and other multimodal data: planned in the protocol and documentation, not mentioned by the 4.0.0 release page.
- `errata`, `data_protection_impacts`, `splits`, export controls: the documentation states their absence; an absence is not an entry.
- Grant strings the documentation prints in damaged form, and the feasibility article's own grant, are not recorded as grants of this dataset.
- `language`: the release holds English and Spanish data and the slot is scalar; the Spanish-language participants are recorded under `subpopulations`.

## Phase 4 — re-derivation, checks and review

1. The core was re-derived from the corrected full record (derivation md5 `34445f790c9eaedbbcd15468df250d51`), without the completion flag.
2. Pair checker: `PASS: 80 schema-identical slots; projected slots=['resources']; per-record slots (exempt, must differ)=['conforms_to_class', 'conforms_to_schema']`, with one warning, `semantic-review-required` on `file_collections` and `distributions` (114 deterministic matches: 8 collections, 106 files; no unmatched core distribution).
3. Identifier grounding against the bundle: `{'grounded': 2, 'minted_fragment': 124, 'absent': 0}`. No identifier in either record is absent from the bundle.
4. Schema and term validation passed for both records.
5. Scope check: 2 records checked; neither is about a dataset the project declares distinct.
6. With steps 1–5 clean, the core was re-derived with `--phase4-complete`, which writes the `# Phase 4 reconciliation: completed` header line; core schema and term validation and the pair checker were run again and passed.

No checker finding required a change to the full record, so no repair phase ran. The fix, re-derive and re-check loop ran once.

## Claims

Every removal below was made in the full record; the core is re-derived and was never edited.

| Slot | Change | Reason |
|---|---|---|
| `data_governance.committee_name` | Removed | Phase 3 finding 1: the office named there decides raw-audio access, not access to this release. |
| `raw_data_sources[0].raw_data_format` | Removed | Phase 3 finding 2: no passage states the raw form. |
| `collection_mechanisms[1].name` | Removed | Phase 1 correction: the name was this run's own label. |
| `preprocessing_strategies[0].name` | Removed | Phase 1 correction: the name was this run's own label. |
| `preprocessing_strategies[1].name` | Removed | Phase 1 correction: the name was this run's own label. |
| `preprocessing_strategies[10].name` | Removed | Phase 1 correction: the name was this run's own label. |
| `cleaning_strategies[0].name` | Removed | Phase 1 correction: the name was this run's own label. |
| `labeling_strategies[0].name` | Removed | Phase 1 correction: the name was this run's own label. |

No slot was removed on the ground that the schema does not declare it.

## Semantic review

- `file_collections` ↔ `distributions` (pair checker warning `semantic-review-required`): the 8 collections and their 106 files appear in the core as 114 distributions with the same ids, names, paths, formats, media types and descriptions; the 7 data folders and the top-level file match the release page's layout — reviewed: consistent.
- Counts and sizes against the entries beneath them: `total_file_count`, `total_size_bytes`, `file_count`, `total_bytes` and per-file `bytes` are all empty because the sources state none, so there is no total to reconcile. Instance counts agree with the file descriptions (48,226 recordings; 1,370 participants, which the release notes give as 814 plus 556) — reviewed: consistent.
- `dialect` and `is_tabular` against the files: no file carries a `dialect`, so the core has none. `is_tabular` is true; the data files are Parquet and tab-separated tables, and the JSON data dictionaries and the HTML explorer are documentation beside them — reviewed: consistent.
- Historical versus current release: `version`, `issued`, counts and file descriptions are those of release 4.0.0; earlier versions appear only in `version_access` and `distribution_dates`, and Healthsheet statements written for earlier releases now say so in their own values — reviewed: corrected (Phase 3 findings 3 to 8 added the scope).
- Subject of each kept value (rule on the referent's own slots): pediatric passages support only `related_datasets[0]`; data transfer and use agreement terms, which govern controlled access to raw audio, sit only in `raw_sources[0]` — reviewed: corrected (Phase 3 finding 1 removed the one mis-scoped value).

## Files changed

- `VOICE_d4d.yaml` (full): written in Phase 1, corrected in Phase 1 (names) and Phase 3 (findings 1 to 10).
- `VOICE_coverage_receipt.yaml`: written chunk by chunk in Phase 1, corrected in Phase 1 and extended in Phase 3.
- `VOICE_d4d_core.yaml`: written only by `derive core` (Phase 2, Phase 4 step 1, Phase 4 step 3).
- `VOICE_reconciliation.md`: this report.

## Commands

```bash
.venv/bin/python -m data_sheets_schema.cli agents playbook --relative-toolchain
.venv/bin/python -m data_sheets_schema.cli bundle chunk --bundle data/release_2026-12/VOICE_preprocessed.txt --chunk-manifest data/release_2026-12/VOICE_preprocessed_chunks.yaml --manifest source_manifest_2026-12.yaml --check --strict
.venv/bin/python -m data_sheets_schema.cli download scope --manifest source_manifest_2026-12.yaml --project VOICE
.venv/bin/python -m data_sheets_schema.cli --manifest source_manifest_2026-12.yaml download priority --project VOICE
.venv/bin/python -m data_sheets_schema.cli --manifest source_manifest_2026-12.yaml schema digest --class Dataset
.venv/bin/python -c 'from linkml.validator.cli import cli; cli()' -s src/data_sheets_schema/schema/data_sheets_schema_all.yaml -C Dataset <full>
.venv/bin/python -c 'from linkml_term_validator.cli import main; main()' validate-data <full> --schema src/data_sheets_schema/schema/data_sheets_schema_all.yaml --target-class Dataset
.venv/bin/python -m data_sheets_schema.cli --manifest source_manifest_2026-12.yaml receipts check --method claudecode_release --label 2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep1 --project VOICE --bundle data/release_2026-12/VOICE_preprocessed.txt --chunk-manifest data/release_2026-12/VOICE_preprocessed_chunks.yaml --strict
.venv/bin/python -m data_sheets_schema.cli derive core --full <full> --out <core>
.venv/bin/python -c 'from linkml.validator.cli import cli; cli()' -s src/data_sheets_schema/schema/data_sheets_schema_core_all.yaml -C CoreDataset <core>
.venv/bin/python -c 'from linkml_term_validator.cli import main; main()' validate-data <core> --schema src/data_sheets_schema/schema/data_sheets_schema_core_all.yaml --target-class CoreDataset
.venv/bin/python -m data_sheets_schema.d4d_pair_consistency --full <full> --core <core>
.venv/bin/python -c "... data_sheets_schema.grounding.check_run ..."   # identifier grounding, as the playbook gives it
.venv/bin/python -m data_sheets_schema.cli download scope --manifest source_manifest_2026-12.yaml --project VOICE --check --record <full> --record <core> --strict
.venv/bin/python -m data_sheets_schema.cli derive core --full <full> --out <core> --phase4-complete
.venv/bin/python -c "... data_sheets_schema.report_claims.check_report ..."   # report claims, as the playbook gives it
```

The `provenance record`, `receipts check --write`, `runs validate` and `runs check --strict` commands run after this report is final; their outcome is in the provenance record beside this file and in the run's closing summary, not here, so that this file's bytes do not change after it is hashed.

## Final results

| Check | Result |
|---|---|
| Full record, schema validation (`Dataset`) | passed |
| Full record, term validation | passed |
| Core record, schema validation (`CoreDataset`) | passed |
| Core record, term validation | passed |
| Pair consistency | passed: 80 schema-identical slots, 1 semantic warning reviewed above |
| Identifier grounding | 0 absent (2 grounded, 124 minted fragments on the record's own id) |
| Coverage receipt, strict | passed: 22/22 chunks, 834/834 snippets, 1019/1019 slots |
| Scope check | passed |
| Core header `Phase 4 reconciliation: completed` | present |

Receipt diagnostics that are reported and not gated: 56 snippets share no token with the value they sit under (for example enumeration values read from a file extension, and `relationship_type`), and 30 entry-level receipts cover file entries whose leaves were read from the file name. These remain review work by slot path.

Populated top-level slots: 69 in the full record, 61 in the core record (58 shared, plus `distributions`, `conforms_to_schema` and `conforms_to_class`). Line counts, as metadata only: 1975 full, 1543 core.

Reconciliation outcome: completed, with ten Phase 3 corrections applied to the full record, no Phase 4 repair, and the pair consistent.
