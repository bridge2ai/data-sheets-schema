# CHORUS reconciliation report

Run label: `2026-12-24a_claude-fable-5-2-claudecode-generic-v9_rep3`
Method: `claudecode_release` · Mode: four-phase project agent, generic-v9 prompt · Arm: BASELINE (input documents only)
Agent runtime: Claude Code (release) · Provider: Anthropic · Model: claude-fable-5-2
Temperature: unknown (not observed from the agent runtime). The native runtime's
sampling setting was not observed by this workflow and none is inferred.

Files:

- Full: `data/d4d_concatenated/claudecode_release/2026-12-24a_claude-fable-5-2-claudecode-generic-v9_rep3/CHORUS_d4d.yaml`
- Core: `data/d4d_concatenated/claudecode_release_core/2026-12-24a_claude-fable-5-2-claudecode-generic-v9_rep3/CHORUS_d4d_core.yaml`
- Receipt: `data/d4d_concatenated/claudecode_release_core/2026-12-24a_claude-fable-5-2-claudecode-generic-v9_rep3/CHORUS_coverage_receipt.yaml`
- Bundle: `data/release_2026-12_chorus/CHORUS_preprocessed.txt` (md5 `d93f20cb3f87ec3863b4dc0006b5cd57`)
- Chunk manifest: `data/release_2026-12_chorus/CHORUS_preprocessed_chunks.yaml` (11 chunks, reported `current` under the selected rule)
- Source manifest: `source_manifest_2026-12_chorus.yaml` (profile `bridge2ai`)

## Referent and scope

The scope declaration names one referent, "CHoRUS dataset"
(`https://chorus4ai.org/`), and lists no dataset as related but distinct. The
record is about that referent: the CHoRUS dataset as its own pages describe it,
at Dataset Version 1.0. Its `id` is the project site, because the bundle states
no DOI. The scope check on the final pair reports that neither record is about
a dataset the project declares distinct.

Passages whose subject is something else were kept out of the referent's
slots: the AIM-AHEAD training program (eligibility, stipend, curriculum, dates),
the AIM-AHEAD and NIH leadership rosters, and the software repositories of the
GitHub organization, which establish what tools exist and not that they
processed this dataset. No entry was written to `related_datasets`, because no
passage states a typed relation to another dataset.

## Phase 1 — full record

All 11 chunks were read in manifest order with the file-reading tool, and each
chunk's receipt entry was written before the next chunk was read. The record
was validated (schema and terms) before the receipt check.

The first strict receipt check exited 0 with 185 of 208 receiptable slots
receipted and one addressing slip. The receipt was then corrected, using the
chunks already read, before Phase 2:

- receipts for lists of scalars (`alternative_names`, `keywords`,
  `conforms_to_standard`, `license_and_use_terms.data_use_permission`,
  `regulatory_restrictions.regulatory_restrictions`, the `examples` lists and
  each `external_resources[].external_resources`) were re-addressed from an
  indexed path to the list path the validator resolves;
- the receipt written for `instances[0].counts`, a value the record does not
  carry, was re-addressed to `instances[0].description`;
- receipts were written for slots that had none (`license`,
  `funders[0].description`, the four leaves of `instances[3]`, the two
  `distribution_formats[].description` values, `regulatory_restrictions.description`,
  `prohibited_uses[0].prohibition_reason`, `intended_uses[1].use_category`,
  `external_resources[2]`).

The second check reported `chunks 11/11 reviewed`, `snippets 238/238 verified`
and `slots 208/208 with a receipt`.

## Phase 2 — core derivation

The core was derived from the validated full record with `derive core`; no
model judgment was involved. The command printed, on the final derivation:

```json
{"derived": true, "rule": "shared slots copied from the full record; resources projected by id with full-only nested slots dropped; distributions built from file_collections (one per collection over the shared slots, total_bytes as bytes) and from each collection's File entries (one per file over the slots CoreDistribution and File share); dialect from the File entries when they agree on one value, else absent", "from": {"path": "data/d4d_concatenated/claudecode_release/2026-12-24a_claude-fable-5-2-claudecode-generic-v9_rep3/CHORUS_d4d.yaml", "md5": "dc0f2296892fbde3980201c713863c08"}, "identity_slots": 80, "projected_slots": ["resources"], "distribution_slots": {"collection": ["compression", "conforms_to", "conforms_to_standard", "description", "id", "name", "notes", "path", "source_caveats"], "file": ["bytes", "compression", "conforms_to", "conforms_to_standard", "description", "encoding", "format", "hash", "id", "md5", "media_type", "name", "notes", "path", "sha256", "source_caveats"]}, "conditional": {"dialect": "derived only when every File-level dialect in the full record agrees on one value"}}
```

The first derivation (before Phase 3) read the full record at md5
`53b4c689b1a7f970e6e746f3b7a386f6`; the final one reads it at md5
`dc0f2296892fbde3980201c713863c08`.

## Phase 3 — source and provenance audit

Read history: the only factual inputs opened were the declared bundle, its chunk
manifest and the selected source manifest. No previously generated D4D record,
evaluation or reconciliation report was read; the only generated YAML read was
this run's own pair and receipt. Structure was taken from the schema digest and
the full schema.

Schema and term validation of the full record passed before and after the
corrections below.

### Findings

Six findings were recorded: three of medium severity and three of low severity.

| # | Severity | Location | Finding | Correction |
|---|---|---|---|---|
| 1 | medium | top-level description | The sentence listing the data types attached the five OMOP domains (demographics, medication administration, procedures, nursing flowsheets, diagnoses) to the unqualified inventory of what the dataset provides. Their only support is the standardization table of the Version 1.0 documentation and the webinar's data-type table; a table of standards does not by itself establish released availability of each member. | The domains are now attributed to the standardization table, and the two parenthetical descriptions to the webinar. |
| 2 | medium | fifth entry of the raw data sources | Electronic health records are named in the bundle as a data type of the dataset, standardized in OMOP, and not as a raw source in the way PACS, bedside monitors, gateway/middleware and the hospital database are ("from PACS"). The entry also described the released form. | The entry was deleted; four entries remain. |
| 3 | medium | examples under the second intended use | The two examples were trainee objectives of the AIM-AHEAD training program. Their subject is the program, not the dataset. | The examples were deleted; the entry keeps its description and category. |
| 4 | low | de-identification | Omission: the webinar states that de-identification of imaging was in process for a larger cohort, a fact the record held only inside a limitation. | Back-ported to `is_deidentified.deidentification_details`, dated and with its in-process status; no boolean, method or identifier list is asserted, and the caveat says why. Receipt added to chunk c006. |
| 5 | low | top-level source caveats | The signatory of the access agreement for MGH (name, title, date) is content about the agreement, not commentary on evidence. | The fact now sits in `license_and_use_terms.description`, with the run-together source line quoted in that object's caveat. Receipt added to chunk c004. |
| 6 | low | top-level source caveats | The webinar's data-type table has access-control, metadata and published-metadata-schema columns whose cells cannot be assigned to rows in the extracted text; the record was silent about leaving them out. | A sentence stating the limitation was added to the top-level caveat. |

### Checks that found nothing to change

- **Admissions figures.** The dataset page gives 26,000 patient admissions and
  the project front page 50,000, both under "Current Released Dataset"; the
  Version 1.0 documentation gives a current total of 50,000 for the CHoRUS
  dataset, of which the public dataset provides 60%. All three are
  documentation in the manifest's ranking, which therefore does not decide.
  The record asserts no value in `instances[0].counts`, states the three
  figures in that entry's description, and records in its caveat the record's
  own computation (60% of 50,000 is 30,000, differing from 26,000 by 4,000)
  without adjusting either figure. The webinar's "over 45K unique admissions"
  as of August 2025 is kept as a dated observation.
- **Non-medical human factors.** The Version 1.0 documentation lists them among
  included data; the dataset page lists them under future releases. Both are
  stated, with the disagreement in the top-level caveat; no presence is
  asserted.
- **Email requirement.** The dataset page (documentation) accepts institutional
  or company emails; the September 2025 webinar (tutorial) asked for a ".edu"
  address for the training program. Both are stated, the higher-ranked first.
- **Plans kept as plans.** The anticipated final dataset, future data types,
  the holdout test set for external validation, the annotation environment and
  waveform EEG are stated in the tense their sources use, in `updates`,
  `intended_uses` and the fourth raw data source. No labeling, ethical-review,
  consent or human-subjects slot was populated from a plan.
- **Privacy fields.** Time shifting, tokenization and controlled access are
  recorded as processing and access facts. None is recorded as
  de-identification.
- **Principal investigator.** NIH RePORTER designates Eric S. Rosenthal with
  that title for the award. The other five members of the leadership team are
  recorded as creators with the role their source states and are not given
  that title.
- **Identifiers.** No registry identifier was supplied from outside the bundle.
  The two minted labels (the person and the software tool) sit on the record's
  own id, an absolute URL.
- **Enumerations.** `data_type` restates the documentation's stated column
  types and is empty where none is stated; `limitation_type`, the maintainer
  `role`, `hipaa_compliant` and `collection_type` are empty because no passage
  states the category. `confidentiality_level` restates the agreement's own
  term, "Restricted Data". `data_use_permission` restates two clauses of the
  agreement (use solely for the Project; no access by others).
- **Prompt canonical status.** Not checked by this agent; the recorder and
  `runs check` compare the prompt hash.

## Phase 4 — re-derivation and checks

1. The core was re-derived from the corrected full record, without the
   completion flag. The pair checker reported: `PASS: 80 schema-identical
   slots; projected slots=['resources']; per-record slots (exempt, must
   differ)=['conforms_to_class', 'conforms_to_schema']`.
2. Grounding check: `{'grounded': 0, 'minted_fragment': 0, 'absent': 0}`, no
   finding.
3. Receipt check after the Phase 3 corrections: one receipt pair for the
   description had been filed under chunk c004 while its text is in c003
   (`snippet_adjacent_chunk`). It was moved to c003. The check then reported
   `chunks 11/11 reviewed · snippets 238/238 verified · slots 208/208 with a
   receipt (8 exempt)`, exit 0. No change to the full record was needed.
4. Schema and term validation passed for both records.
5. The core was stamped with `derive core --phase4-complete` and validated
   again (schema and terms).
6. Scope check on the pair, strict: neither record is about a dataset the
   project declares distinct.

No checker finding required a change to the full record after Phase 3, so no
repair phase ran.

### Receipt diagnostics reviewed (reported, not gated)

- Four snippets bear on no token of their value. Three sit under ontology
  terms (`instances[1].data_topic`, `instances[3].data_substrate`,
  `instances[3].data_topic`), whose values are CURIEs and share no word with
  the passage by construction. The fourth sits under the `user_specific` value
  of `data_use_permission`, supported by the clause that the Data Requestor
  will not allow others to access or view the data.
- Three entry-level receipts for `variables` (entries 18, 21 and 22) overlap
  one leaf of their entry; leaf-level receipts were added for those entries.

## Claims

| Slot | Action | Reason |
|---|---|---|
| `raw_data_sources[4]` | Removed | Electronic health records are stated as a data type, not as a raw source; finding 2. |
| `intended_uses[1].examples` | Removed | The examples were objectives of the training program, not uses of the dataset; finding 3. |

No top-level slot was taken out of either record. The core differs from the
full record only by projection: `participant_privacy`, `splits` and `variables`
are carried by the full record alone, and `conforms_to_class` and
`conforms_to_schema` by the core alone.

## Semantic review

- `file_collections` ↔ `distributions`: the pair checker emitted no `semantic-review-required` warning; the full record carries no file collection and the core no distribution, because the bundle names no files — reviewed: consistent.
- `total_file_count` and `total_size_bytes` against the entries beneath them: neither is populated in either record, and there are no file entries; the 23 Tb of waveform data is stated in prose and not converted to bytes — reviewed: consistent.
- `dialect` and `is_tabular` against the files: neither is populated; the dataset mixes tabular, waveform, imaging and text data and the bundle names no files — reviewed: consistent.
- Historical versus current release: statements from the September 2025 webinar and the GitHub overview captured in November 2025 are dated in the values that carry them, and the current-state values come from the pages captured in December 2026 — reviewed: consistent.

## Files changed

- Full record: written in Phase 1; corrected in Phase 3 (findings 1 to 6).
- Coverage receipt: written chunk by chunk in Phase 1; addresses corrected
  before Phase 2; pairs added, deleted and moved for the Phase 3 corrections.
- Core record: derived in Phase 2, re-derived in Phase 4, stamped once the
  checks passed. Never edited by hand.
- This report.

## Commands

All run from the checkout root with `.venv/bin/python`.

- `-m data_sheets_schema.cli bundle chunk --bundle … --chunk-manifest … --manifest source_manifest_2026-12_chorus.yaml --check --strict`
- `-m data_sheets_schema.cli download scope --manifest source_manifest_2026-12_chorus.yaml --project CHORUS` and the same with `--check --record <full> --record <core> --strict`
- `-m data_sheets_schema.cli schema digest --class Dataset --manifest source_manifest_2026-12_chorus.yaml`
- `-c 'from linkml.validator.cli import cli; cli()' -s <schema> -C Dataset|CoreDataset <record>`
- `-c 'from linkml_term_validator.cli import main; main()' validate-data <record> --schema <schema> --target-class Dataset|CoreDataset`
- `-m data_sheets_schema.cli --manifest source_manifest_2026-12_chorus.yaml receipts check --method claudecode_release --label <label> --project CHORUS --bundle … --chunk-manifest … --strict`
- `-m data_sheets_schema.cli derive core --full <full> --out <core>` (three times; the last with `--phase4-complete`)
- `-m data_sheets_schema.d4d_pair_consistency --full <full> --core <core>`
- the playbook's grounding program (`data_sheets_schema.grounding.check_run`)
- the playbook's report-claims program (`data_sheets_schema.report_claims.check_report`), after this report was written

## Final results

- Full record: schema validation passed, term validation passed; 42 top-level slots, 582 lines.
- Core record: schema validation passed, term validation passed; 41 top-level slots, 358 lines.
- Pair checker: PASS, no error and no warning.
- Grounding: no identifier absent from the bundle.
- Receipts: 11/11 chunks reviewed, 238/238 snippets verified, 208/208 receiptable slots receipted.
- Scope: in scope.
- Phase 3: six findings, all corrected in the full record. Phase 4: no repair.

Line and slot counts are informational, not a quality measure.
