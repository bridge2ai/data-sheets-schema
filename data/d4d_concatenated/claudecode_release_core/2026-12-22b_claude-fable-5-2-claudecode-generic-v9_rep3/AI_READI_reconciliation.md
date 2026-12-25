# AI_READI reconciliation report

- Label: `2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep3`
- Method: `claudecode_release` (four-phase project agent, generic-v9 prompt, BASELINE arm)
- Agent runtime: Claude Code (release); provider Anthropic; model claude-fable-5-2
- Temperature: unknown (not observed from the agent runtime). No sampling setting was inferred from the prompt, the model name or the effort level.
- Source bundle: `data/release_2026-12/AI_READI_preprocessed.txt` (md5 `61452f9a97b7bc0fe1d17c643382609e`, 25 chunks)
- Chunk manifest: `data/release_2026-12/AI_READI_preprocessed_chunks.yaml`; source manifest: `source_manifest_2026-12.yaml`
- Full record: `data/d4d_concatenated/claudecode_release/2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep3/AI_READI_d4d.yaml`
- Core record: `data/d4d_concatenated/claudecode_release_core/2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep3/AI_READI_d4d_core.yaml`
- Coverage receipt: `data/d4d_concatenated/claudecode_release_core/2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep3/AI_READI_coverage_receipt.yaml`
- Generated: 2026-12-23

## Referent

The declared scope names one referent, the AI-READI dataset at `https://doi.org/10.60775/fairhub.5`, and declares no related dataset. Both records describe that referent: version 4.0.0 of the publicly accessible dataset on FAIRhub ("Flagship Dataset of Type 2 Diabetes from the AI-READI Project"). Earlier versions (3.0.0, 2.0.0, 1.0.0) and the controlled-access dataset are treated as other datasets: their facts sit only in `related_datasets`, and statements about earlier versions elsewhere carry their version scope.

## Phase 1 — full generation

- The chunk manifest was read first; `bundle chunk --check --strict` reported 25 canonical chunks, current.
- All 25 chunks were read with the file-reading tool in manifest order, and each chunk's receipt entry was written before the next chunk was read. Chunks read in one window with a neighbor: c008 with c009; c010 with c011 and c012; c016 with c017; c018 with c019 and c020. In those cases the receipt entries for the chunks of one window were written together, after that window and before the next read.
- Structure came from `schema digest --class Dataset` and the full schema file.
- Receipt corrections before Phase 2 (addresses and quotations only, all from chunks already read):
  - after the record was drafted, receipt pairs whose planned slot path had changed were re-addressed to the paths the record uses (for example the principal-investigator objects moved from `creators[0]` to `creators[1]`, list entries under `creators[17]` to `creators[27]` and `funders[1]` were addressed at entry level, and pairs for values that were not written were dropped);
  - the first strict check reported two findings, both corrected: a `funders[0].description` snippet filed under c005 that lies in c006 (moved to c006), and a `known_biases[1].bias_description` snippet that began on a word hyphenated across a line break in the source (re-quoted from the following syllable).
- Phase 1 gate before Phase 2: schema validation `No issues found`; term validation passed; `receipts check --strict` exit 0 with `chunks 25/25 reviewed · snippets 567/567 verified · slots 594/594 with a receipt (45 exempt)`.

## Phase 2 — core derivation

`derive core` was run on the validated Phase 1 file and involved no model judgment. The JSON the command printed on the final (Phase 4, stamped) run:

```json
{"derived": true, "rule": "shared slots copied from the full record; resources projected by id with full-only nested slots dropped; distributions built from file_collections (one per collection over the shared slots, total_bytes as bytes) and from each collection's File entries (one per file over the slots CoreDistribution and File share); dialect from the File entries when they agree on one value, else absent", "from": {"path": "data/d4d_concatenated/claudecode_release/2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep3/AI_READI_d4d.yaml", "md5": "82d8e942867828e12a4d343d76a25bcf"}, "identity_slots": 80, "projected_slots": ["resources"], "distribution_slots": {"collection": ["compression", "conforms_to", "conforms_to_standard", "description", "id", "name", "notes", "path", "source_caveats"], "file": ["bytes", "compression", "conforms_to", "conforms_to_standard", "description", "encoding", "format", "hash", "id", "md5", "media_type", "name", "notes", "path", "sha256", "source_caveats"]}, "conditional": {"dialect": "derived only when every File-level dialect in the full record agrees on one value"}}
```

The first derivation (on the Phase 1 file, md5 `390d023b0c56abe1e7926d88c95c8268`) printed the same rule and slot lists and validated; it was superseded by the re-derivation after Phase 3.

## Phase 3 — source and provenance audit

### Provenance findings

- No prior generated D4D record, evaluation or reconciliation report was opened, searched or consulted. The only contact with other runs was directory names shown by `git status` and by an `ls -d` of this run's own (then absent) output directories.
- Factual inputs were the declared bundle and the manifest's declarations (scope, ranking, naming). Structure came from the schema files and digest.
- Two procedural notes for the reviewer: (1) one ad hoc inline Python snippet was run early in the session to print the resolved slot lists of a few nested schema classes; it read only the full schema file, produced no record value, and was not saved; (2) scratch copies of the playbook view and the schema digest were written under `.temp/`, outside the three declared outputs. Neither is an input to any value in the records.

### Source findings and corrections (full record)

Each row is one recorded finding. Totals below are counted from these rows.

| # | Kind | Slot | Finding | Action on the full record | Receipt |
|---|---|---|---|---|---|
| 1 | unsupported classification | `at_risk_populations` | `at_risk_groups_included: false` was inferred from IRB-protocol answers about minors, prisoners and adults unable to consent; no passage classifies the cohort as free of at-risk groups | slot deleted; the answers are kept as a statement in `source_caveats` | pairs re-addressed to `source_caveats` in c022, c023, c024 |
| 2 | mis-scoped assertion | `collection_mechanisms[1].mechanism_details` | "the data are housed in the UW REDCap system" came from a passage about the recruitment contact dataset, not the study data | sentence deleted | pair deleted from c022 |
| 3 | shape | `collection_mechanisms[3].name` | modality and manufacturer joined with a comma inside a name | renamed to the source's own wording, "FLIO (Heidelberg Engineering)" | unchanged |
| 4 | overstated content | `collection_mechanisms[4].mechanism_details` | asserted OCTA data from the Spectralis device, while the OCTA device-directory descriptions speak of IR images | reworded to OCT data, IR images and the presence of device directories under the OCTA modalities | pair added to c004 |
| 5 | temporal status | `related_datasets[3].description` | an IRB-protocol plan was stated in the present tense | reworded as planned | unchanged |
| 6 | shape | `collection_mechanisms[23].name` | two specimen types joined with "and" in a name | renamed "Biospecimen collection for laboratory testing" | unchanged |
| 7 | omission | `version_access.version_details` | the landing page's "A smaller version is available for pipeline development" and the documentation's "mini-subset version of the dataset" were not recorded | sentence added | pairs added to c009, c010 |
| 8 | omission | `file_collections[4].description` | version 4.0.0 changelog: new radial OCT files under the structural OCT modality | sentence added | pair added to c012 |
| 9 | omission | `file_collections[6].description` | version 4.0.0 changelog: new radial OCT files under the infrared photography modality | sentence added | pair added to c012 |
| 10 | omission | `data_governance.access_review_process` | the access type `PublicDownloadSelfAttestationRequired` was not recorded | sentence added | pair added to c002 |
| 11 | omission | `description` | the study type "Observational" was not recorded | word added | pair added to c007 |

Finding totals (counted from the rows above): 11 findings — 6 corrections of existing values (rows 1–6) and 5 back-ported omissions (rows 7–11). By severity, as judged in this audit: 2 substantive (rows 1–2, an unsupported classification and a mis-scoped assertion) and 9 minor (rows 3–11). Every correction and back-port was made in the full record only; the core was re-derived.

After the corrections: schema validation `No issues found`, term validation passed, and `receipts check --strict` exit 0 with `chunks 25/25 reviewed · snippets 572/572 verified · slots 592/592 with a receipt (45 exempt)`. The check also reports, as ungated diagnostics, 33 snippets bearing on no token of their value (boolean and enumeration leaves, CURIE forms of resolver URLs, and values receipted by a JSON key or a question whose answer is a single word) and 51 entry receipts overlapping one leaf.

### Source conflicts and how they were represented

- Release date: 2026-11-28 ("Date dataset made available on FAIRhub", FAIRhub dataset description) versus 2026-11-30 (FAIRhub README, landing page, changelog). Same top rank; `issued` carries 2026-11-30, `distribution_dates` carries both, `source_caveats` records the difference.
- License name: "AI-READI custom license v2.0", "Health Data License", "AI-READI DATA LICENSE AGREEMENT (Version 2.0)". `license` uses the FAIRhub dataset description's name; the others are in `source_caveats` and `license_and_use_terms.name`.
- De-identification: the 2024 Nature Metabolism paper (rank 3) names the HIPAA "Safe Harbor" method; the FAIRhub v4.0.0 description (rank 1) says no active de-identification was necessary. FAIRhub preferred; no `method` recorded; caveat on `is_deidentified`.
- Version scope: the documentation "About" page (rank 2) says v4.0 contains pilot-phase data; FAIRhub (rank 1) says 4,048 participants through the end of the study. FAIRhub preferred; caveat recorded.
- Version 2.0.0 identifier: changelog (rank 2) lists fairhub.3; FAIRhub (rank 1) lists fairhub.2. FAIRhub preferred; caveat on `related_datasets[1]`.
- Principal investigator affiliation: FAIRhub (rank 1) gives Washington University in St. Louis; NIH RePORTER fiscal year 2022 (rank 4) and the 2024 paper (rank 3) give the University of Washington. FAIRhub preferred; caveat on `creators[1]`.
- Citation title of the Nature Metabolism paper: documentation citation page (rank 2) versus the paper's own title (rank 3). Documentation preferred; caveat on `external_resources[5]`.
- Acronym expansion ("Exploratory" versus "Equitable"): both recorded under `alternative_names`.
- Grant number spellings and RePORTER links: recorded as a caveat on `funders[0].grants[0]`.
- Derived figures: the nine data-type directories sum to 704,813 files and 8,284,221,822,198 bytes, against stated totals of 704,822 files and 8,284,222,452,564 bytes (differences 9 files and 630,366 bytes). Both are stated as this record's own computation in `source_caveats`; neither stated total was adjusted.

### Judgment calls left in place (for the reviewer)

- `creators[17]` to `creators[27]` come from the BMJ Open paper's list of AI-READI Consortium collaborators; the healthsheet states the dataset was created by the consortium's members. `creators[21]`, `creators[28]`, `creators[29]` and `creators[30]` carry a `principal_investigator` designation taken only from the "Principal Investigators" heading of the 2024 Nature Metabolism author list, whose layout is flattened in the bundle; each carries a caveat. The paper's other role lists (writing committee, staff, project managers, interns, NIH program scientists) were not turned into entries.
- `funders[0].grants[1]`, `funders[0].grants[2]`, `funders[1]` and `funders[2]` come from the funding and acknowledgement statements of the two publications, not from FAIRhub; each says so.
- `sensitive_elements[0]`, `confidential_elements[0]` and `content_warnings[0]` record `false` because the version 4 healthsheet answers those questions "No"; the wording of the source is kept beside each value.
- `variables` is empty: the bundle names measurements and questionnaires but does not state the dataset's variable names, and the IRB protocol's variable table is a plan that includes controlled-access content.
- Device loans and research discounts acknowledged in the Nature Metabolism paper were not recorded as funding.
- Statements of absence in the healthsheet (no erratum, no retention limit, no extension mechanism, no data protection impact analysis, no existing uses, no use repository, no external audit, no labels) are in `source_caveats`, and the corresponding slots are empty.
- Per-device raw formats in Table 4 of the protocol paper were not assigned because the table is flattened in the extracted text; `raw_data_sources` records only formats stated in running prose.

## Phase 4 — re-derivation, checks, report

- Re-derivation after Phase 3: `derive core` (without the completion flag), then the pair checker: `PASS: 80 schema-identical slots; projected slots=['resources']; per-record slots (exempt, must differ)=['conforms_to_class', 'conforms_to_schema']`, with one warning, `semantic-review-required` on `file_collections` ↔ `distributions` (28 deterministic matches, 10 at collection level and 18 at nested resource level, no unmatched core distributions).
- Identifier grounding against the bundle: `{'grounded': 28, 'minted_fragment': 32, 'absent': 0}`; no findings.
- Scope check on the pair: 2 records checked, none is about a dataset the project declares distinct.
- Completion stamp: `derive core --phase4-complete` after the checks passed; the core header ends with `# Phase 4 reconciliation: completed`. Core schema validation `No issues found`; core term validation passed; pair checker PASS again on the stamped core.
- `reconcile` iterations: 1 (one re-derive and re-check pass; no checker finding required a change, so there was no repair phase).

## Claims

| Slot | Action | Reason |
|---|---|---|
| `at_risk_populations` | Removed | from the full record in Phase 3: its only classifying value was an unsupported inference (finding 1); the core is a projection and no longer carries it |

## Semantic review

- `file_collections` ↔ `distributions` (pair-checker warning `semantic-review-required`): the ten core distributions at collection level and the eighteen at file level carry the same ids, names, paths, descriptions, standards and formats as the full record's ten file collections and eighteen files; each collection's `total_bytes` appears as `bytes`. reviewed: consistent
- `total_file_count` and `total_size_bytes` against the entries beneath them: the nine data-type collections sum to 704,813 files and 8,284,221,822,198 bytes, 9 files and 630,366 bytes below the stated totals of 704,822 and 8,284,222,452,564; the tenth collection lists nine dataset-level metadata files and carries no count or size. The differences are recorded in `source_caveats` and no figure was adjusted. reviewed: consistent
- `dialect` and `is_tabular` against the files: neither is set in either record; the files listed are TSV, JSON, Markdown and text metadata files with no stated dialect, and the dataset mixes tabular, imaging and waveform data. reviewed: consistent
- Historical versus current release: top-level values describe version 4.0.0; counts and dates for versions 1.0.0 to 3.0.0 appear only in `related_datasets`, `distribution_dates` (labeled by version) and `version_access.version_details` (scoped by version); the documentation sentence describing v4.0 as pilot-phase data is recorded as a conflict, not as content. reviewed: consistent

## Files changed

- Written: the full record, the coverage receipt, the core record (by `derive core`) and this report.
- Scratch, outside the declared outputs: `.temp/playbook_view_rep3.md`, `.temp/playbook_view_rep3.err`, `.temp/schema_digest_rep3.txt`.
- No source, schema, prompt or manifest file was modified.

## Commands

```bash
.venv/bin/python -m data_sheets_schema.cli agents playbook --relative-toolchain
.venv/bin/python -m data_sheets_schema.cli bundle chunk --bundle data/release_2026-12/AI_READI_preprocessed.txt --chunk-manifest data/release_2026-12/AI_READI_preprocessed_chunks.yaml --manifest source_manifest_2026-12.yaml --check --strict
.venv/bin/python -m data_sheets_schema.cli download scope --manifest source_manifest_2026-12.yaml --project AI_READI
.venv/bin/python -m data_sheets_schema.cli --manifest source_manifest_2026-12.yaml schema digest --class Dataset
.venv/bin/python -m data_sheets_schema.cli --manifest source_manifest_2026-12.yaml download priority --project AI_READI
.venv/bin/python -c 'from linkml.validator.cli import cli; cli()' -s src/data_sheets_schema/schema/data_sheets_schema_all.yaml -C Dataset <full>
.venv/bin/python -c 'from linkml_term_validator.cli import main; main()' validate-data <full> --schema src/data_sheets_schema/schema/data_sheets_schema_all.yaml --target-class Dataset
.venv/bin/python -m data_sheets_schema.cli --manifest source_manifest_2026-12.yaml receipts check --method claudecode_release --label 2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep3 --project AI_READI --bundle data/release_2026-12/AI_READI_preprocessed.txt --chunk-manifest data/release_2026-12/AI_READI_preprocessed_chunks.yaml --strict
.venv/bin/python -m data_sheets_schema.cli derive core --full <full> --out <core>
.venv/bin/python -m data_sheets_schema.d4d_pair_consistency --full <full> --core <core>
.venv/bin/python -c "<grounding check_run program from the playbook>"
.venv/bin/python -m data_sheets_schema.cli download scope --manifest source_manifest_2026-12.yaml --project AI_READI --check --record <full> --record <core> --strict
.venv/bin/python -m data_sheets_schema.cli derive core --full <full> --out <core> --phase4-complete
.venv/bin/python -c 'from linkml.validator.cli import cli; cli()' -s src/data_sheets_schema/schema/data_sheets_schema_core_all.yaml -C CoreDataset <core>
.venv/bin/python -c 'from linkml_term_validator.cli import main; main()' validate-data <core> --schema src/data_sheets_schema/schema/data_sheets_schema_core_all.yaml --target-class CoreDataset
```

## Final results

- Full record: schema validation passed, term validation passed; 70 populated top-level slots; md5 `82d8e942867828e12a4d343d76a25bcf`.
- Core record: schema validation passed, term validation passed; 60 populated top-level slots; header stamped `Phase 4 reconciliation: completed`.
- Pair consistency: PASS (80 schema-identical slots). Grounding: 0 absent identifiers. Scope: in scope.
- Receipts: 25/25 chunks reviewed, 572/572 snippets verified, 592/592 slots with a receipt (45 exempt).
- Not verified by any check here: that each verified snippet semantically supports the value it sits under, and that the chunk marked `redundant_with` (c017) and the chunk marked `nothing_relevant` (c001) held nothing further; those remain review judgments.
- The provenance record, the `receipts check --write` block, `runs validate` and `runs check --strict` are run after this report is written and are not described here.
