# CHORUS reconciliation report

- Version label: `2026-12-24a_claude-fable-5-2-claudecode-generic-v9_rep2`
- Mode: four-phase project agent, generic-v9 prompt, BASELINE arm (input documents only)
- Agent runtime: Claude Code (release); provider: Anthropic; model: claude-fable-5-2
- Source bundle: `data/release_2026-12_chorus/CHORUS_preprocessed.txt` (md5 `d93f20cb3f87ec3863b4dc0006b5cd57`, 11 chunks)
- Source manifest: `source_manifest_2026-12_chorus.yaml`; chunk manifest: `data/release_2026-12_chorus/CHORUS_preprocessed_chunks.yaml`
- Temperature: unknown (not observed from the agent runtime). No sampling setting was inferred from the prompt, the model name or the effort level.
- Reasoning effort: this agent did not observe one. The launcher's recorder line asserts `high`; the report repeats that as the launcher's assertion only.
- Generated: 2026-12-24

## Referent

The record describes the CHoRUS dataset, the referent the manifest's scope declares
(`https://chorus4ai.org/`, release null, no related-but-distinct dataset declared). The
record's `id` is that URL. The bundle gives no DOI. The Version 1.0 documentation and the
dataset page describe one dataset with a public portion and two holdout portions; these are
recorded under `splits` and not as separate datasets. Passages whose subject is the
AIM-AHEAD training program (most of chunks c007 and c008) were not used for the dataset's
own slots, except where they state how the dataset is accessed or used.

## Phase 1 - full generation

- Chunk check: `bundle chunk --check --strict` reported 11 canonical chunks, current.
- Scope read: `CHoRUS dataset <https://chorus4ai.org/>`, no related dataset declared.
- All 11 chunks were read with the file-reading tool in manifest order, and each chunk's
  receipt entry was written before the next chunk was opened.
- Receipt corrections before Phase 2: the entries written during reading used provisional
  slot paths, because the record did not exist yet. After the record was written the receipt
  was rewritten once with the record's final paths and with snippets from the same chunks.
  The first strict check then passed its floors with 235 of 240 slots receipted; the five
  unreceipted slots were scalar lists addressed with an index (`alternative_names`,
  `conforms_to_standard`, `license_and_use_terms.data_use_permission`,
  `ip_restrictions.restrictions`, `regulatory_restrictions.regulatory_restrictions`). Their
  paths were corrected to the list path and the check then reported 240 of 240.
- Validation of the Phase 1 file: schema validation "No issues found"; term validation passed.

## Phase 2 - core derivation

The core was derived by `derive core` from the validated full record; no model wrote it.
JSON printed by the final derivation (the Phase 4 completion stamp, on the final full record):

```json
{"derived": true, "rule": "shared slots copied from the full record; resources projected by id with full-only nested slots dropped; distributions built from file_collections (one per collection over the shared slots, total_bytes as bytes) and from each collection's File entries (one per file over the slots CoreDistribution and File share); dialect from the File entries when they agree on one value, else absent", "from": {"path": "data/d4d_concatenated/claudecode_release/2026-12-24a_claude-fable-5-2-claudecode-generic-v9_rep2/CHORUS_d4d.yaml", "md5": "e412f9c10e95f2603f3ddcc3560ff420"}, "identity_slots": 80, "projected_slots": ["resources"], "distribution_slots": {"collection": ["compression", "conforms_to", "conforms_to_standard", "description", "id", "name", "notes", "path", "source_caveats"], "file": ["bytes", "compression", "conforms_to", "conforms_to_standard", "description", "encoding", "format", "hash", "id", "md5", "media_type", "name", "notes", "path", "sha256", "source_caveats"]}, "conditional": {"dialect": "derived only when every File-level dialect in the full record agrees on one value"}}
```

The first derivation (Phase 2 proper) read the full record at md5
`ba2a80fca9ee67a72ad0e676fb0e7c50`; the re-derivation after the Phase 3 corrections read
`27d3cc1608a42a0da02579e9f168195c`; the final one read `e412f9c10e95f2603f3ddcc3560ff420`.

## Phase 3 - source and provenance audit

### Provenance boundary

- Files read for facts: the declared bundle only. Files read for structure and procedure: the
  two schemas (through `schema digest` and direct reads of
  `data_sheets_schema_all.yaml`), the provenance guard, the playbook and its executable
  view, the uniform rules, `d4d-agent.md`, the chunk manifest, the source manifest, and
  `src/data_sheets_schema/receipts.py` (for the receipt shape and normalization rule).
- No previously generated D4D record, evaluation or reconciliation report was read. The only
  generated YAML read was this run's own pair and receipt.
- No identifier was supplied from outside the bundle. No ROR, ORCID or DOI appears in the
  record because the bundle states none.

### Findings (5: 2 medium, 3 low)

| # | Severity | Slot | Finding | Source | Correction |
|---|---|---|---|---|---|
| 1 | medium | `data_collectors[0]` | The role and the count were receipted from the "Anticipated Dataset" block of the dataset page, and the GitHub sentence was written as "14 contribute" where the source says "14 will contribute". | c002, c003, c006, c010 | Role reworded to "Data contributing institution"; the count is now supported by "standardized across 14 different health care institutions" (c003), "14 US institutions" (c004) and "covers 14 different hospitals" (c006); the GitHub sentence keeps its future tense. |
| 2 | medium | `confidential_elements` | Omission: the access agreement designates the dataset "Restricted Data" and the documentation gives linkage as the reason no data can be downloaded, but the dedicated slot was empty. | c003, c004 | Added one entry with its receipts. |
| 3 | low | `conforms_to_standard` | The OMOP value was receipted from the NIH RePORTER abstract, which states a plan ("standardize data to the OMOP Common Data Model"). | c002, c003, c005 | The plan snippet was dropped from the receipt and replaced by current-state passages (c002 "Electronic health records standardized in OMOP Standards", c003 "Demographics OMOP"). The value did not change. |
| 4 | low | `license_and_use_terms.license_terms` | The summary of the agreement left out that the requester's obligations continue after termination. | c004 | Sentence added, with its receipt. |
| 5 | low | `source_caveats` | The caveat did not say that the webinar's data-type table was extracted with its cells out of row order, which is why its metadata and published-schema columns were not recorded. | c006 | Caveat added, with its receipt. |

### Reviewed and kept

- Admission counts. The Version 1.0 documentation says the CHoRUS dataset "has a current
  total of 50,000 admissions" and that the public dataset provides 60% of it. Under
  "Current Released Dataset" the dataset page gives 26,000 and the front page gives 50,000.
  The three pages share one manifest rank, so the ranking does not decide.
  `instances[0].counts` is 50000, the documentation page's total for the full dataset; the
  two released-dataset figures are reported with their sources and neither is selected.
  The webinar's "over 45K unique admissions" as of August 2025 is a dated, lower-ranked
  observation and is compatible with the later total.
- Non-medical human factors. The documentation page lists "non-human medical factor data"
  as included; the dataset page lists "Non-medical human factors" under future releases.
  Same rank; both are kept as written in `source_caveats` and `updates`, and the data type
  is not listed as current content.
- Email requirement. The September 2025 webinar says a ".edu" address is needed; the dataset
  page says institutional or company addresses. The dataset page ranks higher and is later;
  its statement is recorded and the webinar's is in `data_governance.source_caveats`.
- MIT License. The GitHub overview's license sentence concerns the GitHub project. It is
  not the dataset's license; `license` names the access agreement.
- `principal_investigator`. NIH RePORTER designates "ROSENTHAL, ERIC S." principal
  investigator of the funded project; he is recorded as such. The other five people on the
  webinar's "Bridge2AI CHoRUS Leadership Team" slide are recorded as creators with that
  stated role and are not promoted.
- Slots left empty on purpose: `is_deidentified` (the sources state time shifting and a
  "limited dataset", and that imaging de-identification was in process, but no passage
  states that the released data are de-identified); `human_subject_research`,
  `ethical_reviews`, `informed_consent` and `at_risk_populations` (no review, consent or
  vulnerability statement about the dataset); `data_governance.accountable_organization`
  (MGH is stated to maintain the platform and to make the data available, and is recorded
  under `maintainers`; no passage states who is accountable over time); `file_collections`,
  `total_file_count`, `total_size_bytes`, `download_url`, `doi`, `issued` and
  `distribution_dates` (not stated); `raw_data_format` (no passage states a raw form);
  `limitation_type`, `role` of the maintainer and `collection_type` (no passage states the
  category).
- Enumerations populated: `conforms_to_standard` (OMOP, DICOM and WFDB are named as the
  standards per domain), `data_use_permission: project_specific` ("solely for the Project
  and for no other purpose"), `confidentiality_level: restricted` ("Restricted Data",
  "controlled access so registration is required"), and `variables[].data_type` from the
  dictionary's own Data Type column (restatement noted in `source_caveats`).
- Minted identifiers: `https://chorus4ai.org/#person-eric-s-rosenthal` (a `Person` requires
  an `id`; the bundle states no ORCID) and `https://chorus4ai.org/#software-ohnlp-toolkit`
  (a `Software` requires an `id`). Both are fragments on the record's own `id`.
- Chunk dispositions: c001 (concatenation preamble) and c011 (repository listing of the
  GitHub organization) are `nothing_relevant`; the other nine are `extracted`.

### Validation after corrections

Full record: schema validation "No issues found"; term validation passed. Strict receipt
check: chunks 11/11 reviewed, snippets 221/221 verified, slots 242/242 with a receipt
(7 exempt). Diagnostics reported and not gated: 3 snippets bearing on no token of their
value, 3 entry receipts overlapping one leaf.

## Phase 4 - re-derivation, checks, report

- Re-derivation after Phase 3: core re-derived without the completion flag; derived core
  validated.
- Pair checker: `PASS: 80 schema-identical slots; projected slots=['resources']; per-record
  slots (exempt, must differ)=['conforms_to_class', 'conforms_to_schema']`. It emitted no
  `semantic-review-required` warning; the record has no `file_collections`, so the core has
  no `distributions`.
- Grounding: checked; `{'grounded': 0, 'minted_fragment': 0, 'absent': 0}`. The record
  carries no external registry identifier.
- The semantic review below changed one sentence of `source_caveats` in the full record, so
  the chain was run a second time on the changed file (schema and term validation, strict
  receipt check, re-derivation, pair checker, grounding, core validation); all passed.
- Completion stamp: `derive core --phase4-complete` wrote
  `# Phase 4 reconciliation: completed`; the core was validated again (schema and terms) and
  the pair checker passed again.
- Scope check on the pair: "2 record(s) checked against the declaration; none is about a
  dataset its project declares distinct".
- No repair phase ran: no checker reported a finding that required a change.

## Claims

No slots were removed.

## Semantic review

- `file_collections` ↔ `distributions`: the pair checker emitted no warning; the full record has no file collections and the core has no distributions, because the bundle names no files — reviewed: consistent
- `total_file_count` and `total_size_bytes` against the entries beneath them: neither is populated and there are no entries beneath them; the "23 Tb" of waveform data is stated in prose for one modality and was not converted into a dataset total — reviewed: consistent
- `dialect` and `is_tabular` against the files: neither is populated and the record lists no files — reviewed: consistent
- Historical versus current release: `version` 1.0 and the access terms come from the pages captured in December 2026; statements from the September 2025 webinar and the 2025-11-14 GitHub overview about the dataset's state are dated in their values. The top-level caveat claimed that every statement from those two sources was dated, which was not true of the collection and raw-source entries; the caveat now says which entries come from the webinar table — reviewed: corrected

## Files changed

- `data/d4d_concatenated/claudecode_release/2026-12-24a_claude-fable-5-2-claudecode-generic-v9_rep2/CHORUS_d4d.yaml` (written in Phase 1; corrected in Phase 3 and once in Phase 4)
- `data/d4d_concatenated/claudecode_release_core/2026-12-24a_claude-fable-5-2-claudecode-generic-v9_rep2/CHORUS_d4d_core.yaml` (derived; never edited by hand)
- `data/d4d_concatenated/claudecode_release_core/2026-12-24a_claude-fable-5-2-claudecode-generic-v9_rep2/CHORUS_coverage_receipt.yaml`
- `data/d4d_concatenated/claudecode_release_core/2026-12-24a_claude-fable-5-2-claudecode-generic-v9_rep2/CHORUS_reconciliation.md`

## Commands

All run from the checkout root with `.venv/bin/python`.

- `-m data_sheets_schema.cli agents playbook --relative-toolchain`
- `-m data_sheets_schema.cli bundle chunk --bundle data/release_2026-12_chorus/CHORUS_preprocessed.txt --chunk-manifest data/release_2026-12_chorus/CHORUS_preprocessed_chunks.yaml --manifest source_manifest_2026-12_chorus.yaml --check --strict`
- `-m data_sheets_schema.cli download scope --manifest source_manifest_2026-12_chorus.yaml --project CHORUS`
- `-m data_sheets_schema.cli schema digest --class Dataset --manifest source_manifest_2026-12_chorus.yaml`
- `-c 'from linkml.validator.cli import cli; cli()' -s src/data_sheets_schema/schema/data_sheets_schema_all.yaml -C Dataset <full>`
- `-c 'from linkml_term_validator.cli import main; main()' validate-data <full> --schema src/data_sheets_schema/schema/data_sheets_schema_all.yaml --target-class Dataset` (and the same for the core with the core schema and `CoreDataset`)
- `-m data_sheets_schema.cli --manifest source_manifest_2026-12_chorus.yaml receipts check --method claudecode_release --label 2026-12-24a_claude-fable-5-2-claudecode-generic-v9_rep2 --project CHORUS --bundle data/release_2026-12_chorus/CHORUS_preprocessed.txt --chunk-manifest data/release_2026-12_chorus/CHORUS_preprocessed_chunks.yaml --strict`
- `-m data_sheets_schema.cli derive core --full <full> --out <core>` (three times; the last with `--phase4-complete`)
- `-c 'from linkml.validator.cli import cli; cli()' -s src/data_sheets_schema/schema/data_sheets_schema_core_all.yaml -C CoreDataset <core>`
- `-m data_sheets_schema.d4d_pair_consistency --full <full> --core <core>`
- the playbook's inline `grounding.check_run` program
- `-m data_sheets_schema.cli download scope --manifest source_manifest_2026-12_chorus.yaml --project CHORUS --check --record <full> --record <core> --strict`
- One read-only inline call of `data_sheets_schema.receipts.block_for` to list the slots the receipt check counted without a receipt (the check prints the count, not the paths). It wrote nothing.

## Final results

- Full record: valid against `Dataset`; terms valid; 44 top-level slots populated.
- Core record: valid against `CoreDataset`; terms valid; 42 top-level slots populated
  (40 shared with the full record plus `conforms_to_class` and `conforms_to_schema`;
  `relationships`, `splits`, `third_party_sharing` and `variables` are full-only).
- Pair checker: pass, no errors, no warnings.
- Grounding: 0 absent identifiers.
- Receipt: strict check passes; chunks 11/11, snippets 221/221, slots 242/242.
- Scope: in scope.
- Reconciliation outcome: completed with no open discrepancy; 5 Phase 3 findings, all
  corrected in the full record; no repair phase.
