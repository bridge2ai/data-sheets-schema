# CHORUS reconciliation report

Run label: 2026-12-24a_claude-fable-5-2-claudecode-generic-v9_rep1
Method: claudecode_release. Mode: four-phase project agent, generic-v9 prompt. Arm: BASELINE (input documents only).
Agent runtime: Claude Code (release). Provider: Anthropic. Model: claude-fable-5-2.
Temperature: unknown (not observed from the agent runtime). This workflow does not observe the native runtime's sampling settings; none is inferred.
Generated: 2026-12-24. Repository commit at run time: 60078272e573c6f408787a34d7d91da7f2c1609f. Interpreter: .venv/bin/python (Python 3.13.12).

## Inputs and outputs

- Source bundle (the only source of dataset facts): data/release_2026-12_chorus/CHORUS_preprocessed.txt, bundle md5 d93f20cb3f87ec3863b4dc0006b5cd57.
- Chunk manifest: data/release_2026-12_chorus/CHORUS_preprocessed_chunks.yaml, 11 chunks; the strict chunk check reported it current.
- Source manifest: source_manifest_2026-12_chorus.yaml (naming, ranking and scope).
- Schemas: src/data_sheets_schema/schema/data_sheets_schema_all.yaml (class Dataset) and src/data_sheets_schema/schema/data_sheets_schema_core_all.yaml (class CoreDataset).
- Full record: data/d4d_concatenated/claudecode_release/2026-12-24a_claude-fable-5-2-claudecode-generic-v9_rep1/CHORUS_d4d.yaml
- Core record: data/d4d_concatenated/claudecode_release_core/2026-12-24a_claude-fable-5-2-claudecode-generic-v9_rep1/CHORUS_d4d_core.yaml
- Coverage receipt: data/d4d_concatenated/claudecode_release_core/2026-12-24a_claude-fable-5-2-claudecode-generic-v9_rep1/CHORUS_coverage_receipt.yaml
- This report: data/d4d_concatenated/claudecode_release_core/2026-12-24a_claude-fable-5-2-claudecode-generic-v9_rep1/CHORUS_reconciliation.md

The prompt pin check reported src/download/prompts/d4d_generic_arm_prompt_v9.md as canonical.

## Referent

The scope declaration names one referent, the CHoRUS dataset, identified by https://chorus4ai.org/, with no release identifier and no dataset declared related but distinct. Both records describe that referent: the CHoRUS dataset as the project site documents it under "Version 1.0 Dataset Documentation". Its own id is the project site URL the scope declares; no source in the bundle gives a DOI. Sources about the funded project (the NIH RePORTER page), about a training program that uses the dataset (the September 2025 webinar) and about the project's GitHub organization (captured November 2025) are used only for what they state about the dataset or the study that produced it, with their date and subject kept in the value.

## Phase 1 - full record and coverage receipt

All 11 chunks were read with the file-reading tool at the manifest's line windows, in manifest order, and the receipt carries one entry per chunk: 10 extracted, 1 nothing_relevant (c001, the bundle preamble).

Deviations from the receipt protocol, recorded as they happened:

1. The first write of the c010 entry failed (the edit's anchor text matched two places in the receipt) in the same tool batch that read c011. The c010 and c011 entries were therefore written together, after c011 had been read. For c010 the rule to write a chunk's entry before reading the next chunk was not met; every other entry was written before the next chunk was read.
2. The receipt entries were written before the full record existed, with provisional slot paths. After the full record was written and validated, the receipt was rewritten once in full to address the paths the record actually carries, keeping all 11 entries and their statuses. One provisional path named a title and one named an IP restriction; the record as first written carried neither, so those two pairs were re-addressed or left out.
3. The first strict receipt check exited 0 and reported 226 of 228 receiptable slots with a receipt. The two without one were lists of strings addressed by element; eleven pairs were re-addressed to the list path, and the check then reported 228 of 228.

Schema validation and term validation of the full record passed before Phase 2.

Decisions held in Phase 1 and unchanged afterwards:

- Admission counts. The version 1.0 documentation states a current total of 50,000 admissions and that the public dataset provides 60% of the full dataset. The front page of the project site gives 50,000 patient admissions as the current released dataset, and the dataset page gives 26,000 under the same heading. The three pages hold the same rank in the source manifest, so the ranking does not decide. The count on the admissions instance is the total the documentation states for the dataset; the two released figures are both stated in that instance's description; and the record's own computation from the documentation's two figures (0.60 x 50,000 = 30,000, which differs from 26,000 by 4,000 and from 50,000 by 20,000) is stated only in the top-level source caveats, as a computation, with neither stated figure adjusted.
- Non-medical human factors. The documentation page lists this data type as included and the dataset page lists it under future data releases; the two pages hold the same rank. The modality is recorded under the update plan and the disagreement in the source caveats; no instance entry asserts it as present.
- Email requirement. The dataset page (rank 2) requires an institutional or company address; the September 2025 webinar (rank 4) stated a ".edu" address for training-program participants. The higher-ranked statement is given first and the webinar's is kept with its date and scope.
- De-identification. No source states that de-identification has been applied to the released data, so the de-identification slot stays empty and the evidence that exists (time shifting, a "limited dataset", imaging de-identification in process in September 2025, a planned approach in the 2022 abstract) is listed in the source caveats.
- Principal investigator. The NIH RePORTER page designates one principal investigator for the funded project; that person is recorded once, under the creator entry for the same person. The other five members of the leadership team are recorded as the webinar lists them and are given no such role.
- Data collectors. The sources give the number of data contributing institutions (14) and name none of them. A single entry standing for all of them would name a class of organizations where the slot asks for one, so no data collector entry is written; the count is stated in the description and the collection mechanism.
- Keywords. The only keyword line in the bundle is the "Preferred terms" line of the NIH RePORTER page, which indexes the funded project. It is not transcribed, and the record carries no keywords value.
- Distribution formats. The sources state an access route (a cloud enclave on Azure, no download) and data standards (OMOP, DICOM, WFDB). The standards are recorded as the standards the content conforms to; no distribution format entry is written from a route.
- License. The MIT License stated in the GitHub organization overview concerns the software project; the dataset's license value is the CHoRUS Data Access Agreement.
- Variables. The 23 variables are the columns of the data dictionary printed on the version 1.0 documentation page. Each data type value restates the type the dictionary prints (varchar and text as string, integer as integer, float8 as float); the printed type is kept in each description. One column has no printed type and carries none.
- Topic and substrate terms on four instance entries (EHR, image, waveform, text; DICOM and waveform data) are schema vocabulary terms chosen from the passage that names the data type; the receipt check reports their snippets as sharing no token with the term code, which is expected for a code.

## Phase 2 - core derivation

The core was derived from the validated full record with the derive command; no model wrote any part of it. The command printed, on the first derivation:

```json
{"derived": true, "rule": "shared slots copied from the full record; resources projected by id with full-only nested slots dropped; distributions built from file_collections (one per collection over the shared slots, total_bytes as bytes) and from each collection's File entries (one per file over the slots CoreDistribution and File share); dialect from the File entries when they agree on one value, else absent", "from": {"path": "data/d4d_concatenated/claudecode_release/2026-12-24a_claude-fable-5-2-claudecode-generic-v9_rep1/CHORUS_d4d.yaml", "md5": "4ac9adb7d44866c597efd2aa20f3995c"}, "identity_slots": 80, "projected_slots": ["resources"], "distribution_slots": {"collection": ["compression", "conforms_to", "conforms_to_standard", "description", "id", "name", "notes", "path", "source_caveats"], "file": ["bytes", "compression", "conforms_to", "conforms_to_standard", "description", "encoding", "format", "hash", "id", "md5", "media_type", "name", "notes", "path", "sha256", "source_caveats"]}, "conditional": {"dialect": "derived only when every File-level dialect in the full record agrees on one value"}}
```

The re-derivations in Phase 4 printed the same JSON with the md5 of the audited full record, d9a276fcd076d63a1250ce65b20faa2d.

## Phase 3 - source and provenance audit

Provenance boundary: no previously generated D4D record, evaluation or reconciliation report was read. The output directory of the method was listed once to count its entries and confirm that this label's directory did not exist; no file under another label was opened. The factual inputs were the declared bundle, its chunk manifest and the source manifest; structure came from the two schemas and the schema digest.

Schema and term validation of the full record were re-run after the corrections below and passed.

Findings, each against the full record only (the core is its projection):

| No. | Location | Finding | Severity | Correction |
|---|---|---|---|---|
| 1 | creators, first entry | The webinar's "Eric Rosenthal" and the NIH RePORTER page's "ROSENTHAL, ERIC S." were treated as one person without saying so. | low | A source caveat on the entry now states the two spellings and the shared institution. |
| 2 | instances, waveform entry | The instance type said "recording", a word no source uses. | low | Reworded to "waveform telemetry data". |
| 3 | raw data sources, second entry | One entry joined two sources the webinar lists separately (bedside monitors; gateway/middleware), and the source type values restated the names. | medium | Split into one entry per source; the source type values were taken out of both original entries. |
| 4 | data governance | An accountable organization was named, but no source states which organization is accountable for the dataset over time; the agreement states only that MGH maintains the platform and makes the data available. | medium | The accountable organization object was taken out (first row of the Claims table); the supported facts stay in the governance description and the maintainer entry, and the gap is stated in the source caveats. |
| 5 | intended uses, third entry | The value left out a qualifier of the source sentence. | low | The source's wording is now quoted. |
| 6 | existing uses, first entry | A future-tense statement about an announced training cohort was written in the present tense. | medium | Reworded so the statement that the datasets are being used for training stays present and the cohort's training is stated as announced. |
| 7 | relationships | Omission: two sources state that all datasets are linked to each patient, and the record had no relationships entry. | low | Added one relationships entry, receipted from c002 and c003. |
| 8 | description | Omission: the site's count of consortium members and institutions was not recorded. | low | Added to the description with the heading it appears under, receipted from c002. |
| 9 | top-level source caveats | The caveats did not say why the creators are the leadership team, why no data collector is listed, or that accountability is unstated. | low | Added. |

Totals counted from the nine rows above: 9 findings; 3 medium (rows 3, 4, 6) and 6 low (rows 1, 2, 5, 7, 8, 9); 0 high. Seven corrected an existing value or caveat and two (rows 7 and 8) back-ported an omission.

Every back-ported or changed value carries its receipt: the receipt gained pairs for the third raw data source, the relationships entry and the added description sentence, and lost the two pairs for the removed accountable organization. The strict receipt check after these edits: chunks 11/11 reviewed, snippets 199/199 verified, slots 228/228 with a receipt (12 exempt), exit 0. Its two reported diagnostics, neither gated: 8 snippets share no token with their value (four topic codes, two substrate codes and two enumeration values) and 5 entry-level receipts overlap one leaf of their entry (four data dictionary rows and one external resource).

Checked and left unchanged: every count is paired with the unit its source counts (admissions; rows of EHR OMOP data; admissions with radiology data, not images); the 1.6 billion row figure is marked as a rounded transcription; values taken from the September 2025 webinar and the November 2025 GitHub overview carry their dates; plans from the fiscal year 2022 project abstract are stated as plans; the webinar's table of access control and metadata per data type was used only where a cell is printed beside its row label, because the extracted order does not preserve the rest.

## Phase 4 - re-derivation, checks, report

1. The core was re-derived from the audited full record and the pair checker run: PASS, 80 schema-identical slots, projected slots resources, per-record slots conforms_to_class and conforms_to_schema. The checker emitted no semantic-review-required warning.
2. Identifier grounding against the bundle: grounded 0, minted_fragment 0, absent 0. The two labels this record mints (one person, one software tool) are fragments on the record's own id.
3. Schema and term validation passed for both records. The core was then re-derived with the phase 4 completion flag, which wrote the completion line of its header without changing projected data, and schema and term validation of the core passed again, as did the pair checker.
4. The scope check of the pair against the declaration: 2 records checked, none is about a dataset its project declares distinct.
5. This report was written and checked with the report-claims checker; its result is recorded in the provenance record.

No finding of the Phase 4 checkers required a change to the full record, so no repair phase ran. The reconcile loop ran once.

## Claims

| Slot | Change | Reason |
|---|---|---|
| `data_governance.accountable_organization` | Removed | Phase 3 finding 4: no source states which organization is accountable for the dataset over time. Taken out of the full record; the re-derived core does not carry it. |
| `raw_data_sources[*].source_type` | Removed | Phase 3 finding 3: the values restated the entry names, and one merged two sources. Taken out of the full record; the re-derived core does not carry it. |

## Semantic review

- `file_collections` and `distributions`: the pair checker emitted no warning; the full record has no file collection and the core no distribution, because the bundle names no file of the release. reviewed: consistent
- Counts and sizes against the entries beneath them: neither record carries a total file count or a total size, and there are no file entries to sum. reviewed: consistent
- `dialect` and `is_tabular` against the files: neither record carries either slot and there are no file entries. reviewed: consistent
- Historical release against the current one: the record describes the dataset as the version 1.0 documentation and the dataset page present it; the September 2025 webinar's figures (over 45K admissions, 1000 images) and the November 2025 GitHub overview's statements are worded as observations of those dates, and the three admission figures of the project site are all stated without choosing one. reviewed: consistent
- Shared slots between the two records: identical by projection, as the pair checker's PASS shows; each kept value was checked in Phase 3 against the subject of the passage behind it, not only against the other record. reviewed: consistent

## Files changed

- Written: the full record, the core record (derived), the coverage receipt and this report, all under this run's label.
- The provenance record is written by the recorder after this report.
- Scratch captures of two command outputs (the executable playbook view and the schema digest) were written under .temp/ during setup and deleted at the end of the run; they held no dataset facts.

## Commands

```
.venv/bin/python -m data_sheets_schema.cli agents playbook --relative-toolchain
.venv/bin/python -m data_sheets_schema.cli bundle chunk --bundle data/release_2026-12_chorus/CHORUS_preprocessed.txt --chunk-manifest data/release_2026-12_chorus/CHORUS_preprocessed_chunks.yaml --manifest source_manifest_2026-12_chorus.yaml --check --strict
.venv/bin/python -m data_sheets_schema.cli download scope --manifest source_manifest_2026-12_chorus.yaml --project CHORUS
.venv/bin/python -m data_sheets_schema.cli --manifest source_manifest_2026-12_chorus.yaml schema digest --class Dataset
.venv/bin/python -c 'from linkml.validator.cli import cli; cli()' -s src/data_sheets_schema/schema/data_sheets_schema_all.yaml -C Dataset data/d4d_concatenated/claudecode_release/2026-12-24a_claude-fable-5-2-claudecode-generic-v9_rep1/CHORUS_d4d.yaml
.venv/bin/python -c 'from linkml_term_validator.cli import main; main()' validate-data data/d4d_concatenated/claudecode_release/2026-12-24a_claude-fable-5-2-claudecode-generic-v9_rep1/CHORUS_d4d.yaml --schema src/data_sheets_schema/schema/data_sheets_schema_all.yaml --target-class Dataset
.venv/bin/python -m data_sheets_schema.cli --manifest source_manifest_2026-12_chorus.yaml receipts check --method claudecode_release --label 2026-12-24a_claude-fable-5-2-claudecode-generic-v9_rep1 --project CHORUS --bundle data/release_2026-12_chorus/CHORUS_preprocessed.txt --chunk-manifest data/release_2026-12_chorus/CHORUS_preprocessed_chunks.yaml --strict
.venv/bin/python -m data_sheets_schema.cli derive core --full data/d4d_concatenated/claudecode_release/2026-12-24a_claude-fable-5-2-claudecode-generic-v9_rep1/CHORUS_d4d.yaml --out data/d4d_concatenated/claudecode_release_core/2026-12-24a_claude-fable-5-2-claudecode-generic-v9_rep1/CHORUS_d4d_core.yaml
.venv/bin/python -m data_sheets_schema.d4d_pair_consistency --full data/d4d_concatenated/claudecode_release/2026-12-24a_claude-fable-5-2-claudecode-generic-v9_rep1/CHORUS_d4d.yaml --core data/d4d_concatenated/claudecode_release_core/2026-12-24a_claude-fable-5-2-claudecode-generic-v9_rep1/CHORUS_d4d_core.yaml
.venv/bin/python -c "... data_sheets_schema.grounding.check_run ..."   (the playbook's grounding program, on this pair and bundle)
.venv/bin/python -c 'from linkml.validator.cli import cli; cli()' -s src/data_sheets_schema/schema/data_sheets_schema_core_all.yaml -C CoreDataset data/d4d_concatenated/claudecode_release_core/2026-12-24a_claude-fable-5-2-claudecode-generic-v9_rep1/CHORUS_d4d_core.yaml
.venv/bin/python -c 'from linkml_term_validator.cli import main; main()' validate-data data/d4d_concatenated/claudecode_release_core/2026-12-24a_claude-fable-5-2-claudecode-generic-v9_rep1/CHORUS_d4d_core.yaml --schema src/data_sheets_schema/schema/data_sheets_schema_core_all.yaml --target-class CoreDataset
.venv/bin/python -m data_sheets_schema.cli derive core --full data/d4d_concatenated/claudecode_release/2026-12-24a_claude-fable-5-2-claudecode-generic-v9_rep1/CHORUS_d4d.yaml --out data/d4d_concatenated/claudecode_release_core/2026-12-24a_claude-fable-5-2-claudecode-generic-v9_rep1/CHORUS_d4d_core.yaml --phase4-complete
.venv/bin/python -m data_sheets_schema.cli download scope --manifest source_manifest_2026-12_chorus.yaml --project CHORUS --check --record data/d4d_concatenated/claudecode_release/2026-12-24a_claude-fable-5-2-claudecode-generic-v9_rep1/CHORUS_d4d.yaml --record data/d4d_concatenated/claudecode_release_core/2026-12-24a_claude-fable-5-2-claudecode-generic-v9_rep1/CHORUS_d4d_core.yaml --strict
.venv/bin/python -m data_sheets_schema.cli api prompts check
.venv/bin/python -c "... data_sheets_schema.report_claims.check_report ..."   (the playbook's report-claims program, on this report and pair)
```

Read-only inspection programs were also run inline to list the nested slots and enumeration values of the schema and to print the receipt check's findings; they wrote nothing.

## Final results

- Full record: 36 populated top-level slots; schema validation passed; term validation passed.
- Core record: 35 populated top-level slots (33 shared with the full record, plus conforms_to_schema and conforms_to_class); schema validation passed; term validation passed; header carries the phase 4 completion line.
- Three top-level slots of the full record are outside the core projection: relationships, splits and variables.
- Pair checker: PASS. Grounding: 0 absent. Scope check: in scope. Receipt check (strict): exit 0, 11/11 chunks, 199/199 snippets, 228/228 slots.
- Reconciliation outcome: completed; 9 Phase 3 findings, all corrected in the full record; no Phase 4 repair.
