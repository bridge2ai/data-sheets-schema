# VOICE reconciliation report

- Label: `2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep3`
- Arm: BASELINE (input documents only)
- Mode: four-phase project agent, generic-v9 prompt (`src/download/prompts/d4d_generic_arm_prompt_v9.md`, reported `canonical` by `api prompts check`)
- Agent runtime: Claude Code (release); Provider: Anthropic; Model: claude-fable-5-2
- Temperature: unknown (not observed from the agent runtime). No sampling setting was inferred from the prompt, the model name or the effort level.
- Source bundle: `data/release_2026-12/VOICE_preprocessed.txt` (md5 `560259db8ec6daa73067facdaffb89b4`, 22 chunks)
- Chunk manifest: `data/release_2026-12/VOICE_preprocessed_chunks.yaml`
- Source manifest: `source_manifest_2026-12.yaml`
- Full record: `data/d4d_concatenated/claudecode_release/2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep3/VOICE_d4d.yaml`
- Core record: `data/d4d_concatenated/claudecode_release_core/2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep3/VOICE_d4d_core.yaml`
- Coverage receipt: `data/d4d_concatenated/claudecode_release_core/2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep3/VOICE_coverage_receipt.yaml`

## Referent

The declared scope (`download scope --project VOICE`) names the referent as the Bridge2AI-Voice
dataset (adult), project-level DOI 10.13026/37yb-1t42, and declares the Bridge2AI-Voice Pediatric
Dataset related but distinct, to be expressed under related datasets. The record describes the
adult dataset at its current release, version 4.0.0. Its identifier is the project-level DOI as a
CURIE; the DOI slot and the citation carry the DOI of version 4.0.0 (10.13026/hh2a-kn84). Both
records hold to this referent. Facts from the pediatric release page (chunks c005 to c007) appear
only in the first related-dataset entry.

The relation type chosen for the pediatric dataset is `is_supplemented_by`. The passage behind it
is the adult release page's statement that patients were selected by membership to five
predetermined groups and that the pediatric group is released as a separate dataset. The enum has
no value for a sibling cohort release; this value is a judgment and a reviewer may prefer another.

## Phase 1 — Full record

The bundle was read chunk by chunk with the file-reading tool in manifest order, and each chunk's
receipt entry was written before the next chunk was opened. Receipt addresses were then corrected
against the written record before Phase 2 (indices re-addressed, scalar-list paths written at the
list, one snippet moved to the chunk that holds it, one mistyped snippet corrected). Those
corrections are in the transcript.

- Chunk statuses: 19 extracted, 1 redundant with other chunks (c013, the data use agreement,
  whose text repeats the license in c012), 2 nothing relevant (c001 preamble, c016 article page
  footer).
- Schema validation of the full record: no issues. Term validation: passed.
- Receipt check before Phase 2 (`receipts check --strict`): exit 0, 22/22 chunks reviewed,
  694/694 snippets verified, 992/992 receiptable slots with a receipt.

## Phase 2 — Core derivation

The core was derived with `derive core` from the validated full record. JSON printed by the final
derivation (the stamped one, from the audited full record):

```json
{"derived": true, "rule": "shared slots copied from the full record; resources projected by id with full-only nested slots dropped; distributions built from file_collections (one per collection over the shared slots, total_bytes as bytes) and from each collection's File entries (one per file over the slots CoreDistribution and File share); dialect from the File entries when they agree on one value, else absent", "from": {"path": "data/d4d_concatenated/claudecode_release/2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep3/VOICE_d4d.yaml", "md5": "853a1cab3f17605d89dd8554297ed0b0"}, "identity_slots": 80, "projected_slots": ["resources"], "distribution_slots": {"collection": ["compression", "conforms_to", "conforms_to_standard", "description", "id", "name", "notes", "path", "source_caveats"], "file": ["bytes", "compression", "conforms_to", "conforms_to_standard", "description", "encoding", "format", "hash", "id", "md5", "media_type", "name", "notes", "path", "sha256", "source_caveats"]}, "conditional": {"dialect": "derived only when every File-level dialect in the full record agrees on one value"}}
```

Earlier derivations printed the same rule and slot lists and differ only in the md5 of the full
record they read: `a46aeb1190e0ed8a3102a20a74d9beb0` after Phase 1, before the audit;
`d8e1d694c40e9075856b08befe9d0926` after the Phase 3 corrections; `853a1cab3f17605d89dd8554297ed0b0`
after the Phase 4 repair, which is the full record as it now stands. The core was never edited by
hand.

## Phase 3 — Source and provenance audit

### Provenance boundary

- Factual inputs read: the declared bundle, its chunk manifest, the source manifest (scope,
  naming and ranking declarations), the two schema files and the repository's generation and
  validation instructions.
- No previously generated D4D record, evaluation or reconciliation report was opened. The output
  directories of this label already held files of another project's run; only their names were
  listed, and none was read.
- The only generated YAML read after Phase 1 was this run's own pair and receipt.

### Findings

Ten findings were recorded. All concern the full record; the core is its projection.

| # | Severity | Location in the full record | Finding | Action |
|---|---|---|---|---|
| F1 | medium | first existing-use entry | The entry listed the publications that cite the project as uses of the dataset. The PhysioNet page attests citation, and says itself that papers using the project without citing it may be missing; it does not attest what each citing paper did with the data. | The citation tracking was relocated from the first existing-use entry to a new use-repository entry that states what the page states (citation data from OpenAlex, 25 citing publications). The five listed titles are no longer carried. The summer school and hackathon entry is now the only existing use. |
| F2 | medium | third sampling-strategy entry | The entry recorded recruitment through flyers and social media, which the IRB protocol states only in the future tense, as a strategy by which instances were selected. A plan does not attest an executed procedure. | The entry was withdrawn. Recruitment at specialty clinics, which the release page states in the past tense, stays in the first entry. |
| F3 | medium | raw data source entry, raw format | The value gave WAV as the form of the raw data. The passage behind it is the documentation's folder listing for the audio dataset after conversion to a BIDS layout, which describes a converted product and does not state the form the recordings took before processing. | See the Claims table. The folder listing is now quoted in the entry's description as what it is. |
| F4 | low | creators 15 and 58 (Frank Rudzicz, Alistair Johnson), caveats | The caveats said the disagreeing sources share one rank. The IRB protocol, which ranks higher, also states an affiliation for each. | Caveats rewritten to name the IRB protocol and to say that both affiliations may be true at different times; both are kept, the higher-ranked first. Receipts from the IRB protocol chunk were added. |
| F5 | low | participant compensation | The amounts were stated without the IRB protocol's revision history, which records that the amount changed twice in 2024. | A caveat was added to the entry. |
| F6 | low | sensitive elements | The three entries stated the documentation's answers as plain facts about the current release. The datasheet section they come from is undated and refers to earlier releases. | Each entry now attributes the statement to the project documentation. |
| F7 | low | update plan; top-level caveats | The update notice was attributed to "the hosting platform" although the passage names Health Data Nexus, where only version 1.0 was released. The caveat on planned scale did not say which source ranks higher. | Both reworded. |
| F8 | low | distribution dates (omission) | The release dates of the six versions listed on the PhysioNet page had a dedicated slot that was empty. | Back-ported as one distribution-date entry, with its receipt in chunk c004. |
| F9 | low | first preprocessing entry (omission) | The release page's statement that acoustic features were computed with senselab was not recorded. | Added to the entry, with its receipt in chunk c003. |
| F10 | low | first sampling-strategy entry | The reason the data are not representative was stated without attribution to the documentation's datasheet. | Attribution added. |

Totals, counted from the ten rows above: 0 high, 3 medium (F1, F2, F3), 7 low (F4 to F10);
3 + 7 = 10.

### Checked and left unchanged

- Counts and their units: 48,226 is a count of recordings and 1,370 a count of participants, both
  from the v4.0.0 page; 263 controls and 23 Spanish-protocol participants are participant counts;
  783 is a recording count. The per-file `n=` figures are row counts as the page gives them and
  sit in the file descriptions. No total file count or total size is asserted, because the bundle
  states none.
- Source disagreements and their resolution are listed in the full record's top-level caveats:
  the documentation's "around 833 instances" against 1,370 participants on the v4.0.0 page; its
  statements on narrative text, cleaning, exclusion, free-speech transcription and language
  against the v4.0.0 page; planned scale; grant number forms; study design wording; BIDS wording.
  Where the v4.0.0 page (ranked highest) disagrees with a lower-ranked source, its value is
  stated.
- Statements of absence fill no slot: no erratum, no export controls, no predefined splits, no
  impact assessment, no repository of uses in the documentation's own answer, and the
  documentation's "No" on confidential data. They are in the top-level caveats.
- No content warning is recorded: the passage that would support one concerns free-speech
  transcripts, which the v4.0.0 page says are empty.
- Plans in the IRB protocol (imaging, genomic and longitudinal at-home collection, a sample of
  30 000) are stated as plans or left out; none is recorded as present data.
- Principal investigators are the two people the license text names as "Principal Investigators of
  the Bridge2AI Voice Consortium"; the IRB protocol and NIH RePORTER give the same title to the
  first. No ORCID appears in the bundle, so their identifiers are fragments on the record's own
  identifier. Site lead roles from the IRB protocol's annex are recorded as roles in prose.
- Registry identifiers: none was supplied from outside the bundle. The publisher is written as the
  PhysioNet site URL; the bundle states an RRID for PhysioNet, but the schema declares no prefix
  for it.
- Enumerations left empty for want of a passage that states the category: bias type, limitation
  type, the registered data standard, the collection type of the phenotype collections.
- The accountable organization (University of South Florida Board of Trustees) is the Provider
  Institution named in the data transfer and use agreement for controlled-access data. The entry
  carries a caveat saying so; the sources do not name the data provider of the PhysioNet release.
- The 12-month collection period comes from the documentation's undated datasheet; the entry and
  its caveat say that it describes an earlier release.

### Validation after the corrections

- Schema validation of the full record: no issues. Term validation: passed.
- `receipts check --strict`: exit 0, 22/22 chunks reviewed, 692/692 snippets verified, 991/991
  receiptable slots with a receipt (128 exempt). Reported and not gated: 7 snippets bear on no
  token of their value (a registry term, two enum values, two role descriptions, the folder
  listing, a grant number written with a space in the source) and 32 entry-level receipts overlap
  a leaf receipt.

## Phase 4 — Re-derivation, checks, report

- Re-derivation from the corrected full record: exit 0; derived core validates.
- Pair checker: `PASS: 80 schema-identical slots; projected slots=['resources']; per-record slots
  (exempt, must differ)=['conforms_to_class', 'conforms_to_schema']`, with one warning,
  `semantic-review-required` on `file_collections` and `distributions` (114 deterministic matches:
  8 at collection level, 106 at file level; no unmatched core distribution).
- Grounding check: `{'grounded': 1, 'minted_fragment': 116, 'absent': 0}`. No identifier is absent
  from the bundle.
- Schema and term validation of both records: no issues; passed.
- Scope check (`download scope --check ... --strict`): exit 0; neither record is about a dataset
  the project declares distinct.
- Completion stamp: the core was re-derived with `--phase4-complete` after the checks above passed;
  its header ends with `# Phase 4 reconciliation: completed`. Core schema and term validation were
  re-run on the stamped file and passed; the pair checker was re-run and passed.
- Iterations of the fix-full, re-derive, re-check loop before the report: 1. At that point no
  Phase 4 checker had reported a finding that required a change.

### Repair after the first provenance record

The first run of `provenance record` printed `pair ok · report 0 · ungrounded 0 · british 2 ·
receipts 22/22 chunks, 692/692 snippets`. Its form block counted two British spellings, one in
each record: the word "totalling" in the description of the first instance entry, which had been
carried over from the release page's own sentence into prose the record states without quotation
marks. That is a defect under the American English rule and it required a change to the full
record, so a repair phase ran, with one fix-validate loop:

- The word was changed to "totaling" in the full record. No fact changed. The receipt for that
  value still quotes the source verbatim, with the source's spelling, and was not edited.
- Re-run after the change: full schema and term validation (no issues; passed);
  `receipts check --strict` (exit 0, 22/22 chunks, 692/692 snippets, 991/991 slots); `derive core`
  (exit 0); pair checker (pass, same single warning); grounding
  (`{'grounded': 1, 'minted_fragment': 116, 'absent': 0}`); core schema and term validation (no
  issues; passed); `derive core --phase4-complete` (exit 0, header stamped); core validation, term
  validation and pair checker on the stamped file (all passed); scope check (exit 0).
- This report was then rewritten to describe the records as they now stand, and the report-claims
  check was re-run on it.

The recorder's form block also reports, without gating, how often variants of the project label
occur (`Bridge2AI-Voice` 21, `Bridge2AI Voice` 11, `B2AI-Voice` 2). These are the dataset's title
and name, the names of the license, agreement, apps and consortium as the sources write them, and
one alternative name; the record's own references to the project use "the Voice project" or "the
project".

## Claims

| Slot | Change | Record | Reason |
|---|---|---|---|
| `raw_data_sources[0].raw_data_format` | Removed | full | Finding F3: the passage describes the converted audio dataset, not the form of the raw data. The core never carried this path. |
| `sampling_strategies[2]` | Removed | full | Finding F2: planned recruitment channels are not an executed sampling strategy. The list keeps its first two entries. |

## Semantic review

- `file_collections` ↔ `distributions` (pair checker warning `semantic-review-required`): the eight
  collections and their 106 files in the full record each have one core distribution with the same
  identifier, name, path, description, format and media type. The collection type and file type of
  the full record are not core distribution slots and do not appear in the core. The entries
  describe files and collections, not access routes. reviewed: consistent
- Total file count and total size against the entries beneath them: neither record asserts a total
  file count, a total size, or a per-collection file count or size. The listing is not a complete
  inventory of the release (the JSON dictionaries of the feature files are described but not
  listed one by one, as the page names only one of them), so no count was derived. reviewed:
  consistent
- `dialect` and `is_tabular` against the files: no file carries a dialect and none is derived in
  the core. `is_tabular` is true in both records; the listed data files are TSV tables and Parquet
  files whose rows the page describes, while the JSON dictionaries and the one HTML page are
  documentation of those tables. reviewed: consistent
- Historical release against the current one: the record's counts, file listing, de-identification
  steps and version are those of version 4.0.0. Statements taken from documentation written for
  earlier releases are attributed and scoped (collection period, sensitive elements, update
  notices, the version 1.0 entry under related datasets); three of those attributions were added
  in Phase 3 (F6, F7, F10). reviewed: corrected — attribution to the earlier-release documentation
  added to the sensitive-element entries, the update plan and the representativeness reason.

## Files changed

- Full record: written in Phase 1; edited in Phase 3 for findings F1 to F10; one word respelled in
  the Phase 4 repair.
- Coverage receipt: written chunk by chunk in Phase 1; addresses corrected before Phase 2; receipts
  for the Phase 3 back-ports and repairs edited into the existing chunk entries (c003, c004, c009,
  c010, c015, c017, c019).
- Core record: written only by `derive core` (five runs: after Phase 1, after Phase 3, the first
  stamped run, after the repair, and the final stamped run).
- This report: written after the Phase 4 checks, rewritten after the repair.
- Provenance record: written by `provenance record`, and written again after the repair.

## Commands

All commands were run from the checkout root with the registered interpreter.

```
.venv/bin/python -m data_sheets_schema.cli agents playbook --relative-toolchain
.venv/bin/python -m data_sheets_schema.cli bundle chunk --bundle data/release_2026-12/VOICE_preprocessed.txt --chunk-manifest data/release_2026-12/VOICE_preprocessed_chunks.yaml --manifest source_manifest_2026-12.yaml --check --strict
.venv/bin/python -m data_sheets_schema.cli download scope --manifest source_manifest_2026-12.yaml --project VOICE
.venv/bin/python -m data_sheets_schema.cli --manifest source_manifest_2026-12.yaml download priority --project VOICE
.venv/bin/python -m data_sheets_schema.cli --manifest source_manifest_2026-12.yaml schema digest --class Dataset
.venv/bin/python -c 'from linkml.validator.cli import cli; cli()' -s src/data_sheets_schema/schema/data_sheets_schema_all.yaml -C Dataset <full>
.venv/bin/python -c 'from linkml_term_validator.cli import main; main()' validate-data <full> --schema src/data_sheets_schema/schema/data_sheets_schema_all.yaml --target-class Dataset
.venv/bin/python -m data_sheets_schema.cli --manifest source_manifest_2026-12.yaml receipts check --method claudecode_release --label 2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep3 --project VOICE --bundle data/release_2026-12/VOICE_preprocessed.txt --chunk-manifest data/release_2026-12/VOICE_preprocessed_chunks.yaml --strict
.venv/bin/python -m data_sheets_schema.cli derive core --full <full> --out <core>
.venv/bin/python -c 'from linkml.validator.cli import cli; cli()' -s src/data_sheets_schema/schema/data_sheets_schema_core_all.yaml -C CoreDataset <core>
.venv/bin/python -c 'from linkml_term_validator.cli import main; main()' validate-data <core> --schema src/data_sheets_schema/schema/data_sheets_schema_core_all.yaml --target-class CoreDataset
.venv/bin/python -m data_sheets_schema.d4d_pair_consistency --full <full> --core <core>
.venv/bin/python -c "... data_sheets_schema.grounding.check_run(<full>, <core>, <bundle>, uriorcurie_slots()) ..."
.venv/bin/python -m data_sheets_schema.cli download scope --manifest source_manifest_2026-12.yaml --project VOICE --check --record <full> --record <core> --strict
.venv/bin/python -m data_sheets_schema.cli derive core --full <full> --out <core> --phase4-complete
.venv/bin/python -m data_sheets_schema.cli api prompts check
```

Read-only diagnostics were also run inline with the same interpreter to list the receipt checker's
uncovered leaves and the top-level slots of the pair; they wrote no file and produced no value in
either record.

```
.venv/bin/python -c "... data_sheets_schema.report_claims.check_report(<report>, full, core, declared_slots()) ..."
.venv/bin/python -m data_sheets_schema.cli provenance record --project VOICE --method claudecode_release --label 2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep3 --input-bundle data/release_2026-12/VOICE_preprocessed.txt --manifest source_manifest_2026-12.yaml --profile bridge2ai --chunk-manifest data/release_2026-12/VOICE_preprocessed_chunks.yaml --reasoning-effort high --render-spec-env D4D_RENDER_SPEC --render-spec-sha256 885b142ded6ca38d7dc16716f7978f69d996d38c2b77bd0364a15008dc1517b6 --prompt-text-env D4D_LAUNCH_INSTRUCTION --phase <one per phase performed>
```

The report-claims check on the first version of this report returned no findings (2 claims
checked, 1 counted unnamed because its path ends in a list index). The recorder line was run as
the launch instruction gives it, with only the `--phase` flags appended; neither environment
variable it names was read, printed or expanded by the agent.

Run after this rewritten report: the report-claims check again, `provenance record` again with the
`repair` and `report_after_repair` phases added, `receipts check --strict --write`, `runs validate`
and `runs check --strict`. Their results are returned with the run summary and recorded in the
provenance file, not in this report.

## Limits

- Temperature and other sampling settings of the agent runtime were not observed.
- The agent has no access to its own token or timing accounting and records none. The transcript
  audit (`data_sheets_schema.agentic_observed`) belongs to the launcher and was not run by the
  agent.
- The receipt check verifies that snippets occur in their chunks; it does not judge that a snippet
  supports its value or that a chunk marked nothing relevant held nothing. Those judgments are the
  agent's and are open to review by chunk id and slot path.

## Final results

- Full record: schema valid, terms valid. 74 top-level slots populated; 1394 lines
  (informational).
- Core record: schema valid, terms valid, header stamped. 64 top-level slots populated; 1523 lines
  (informational).
- Pair checker: pass. Grounding: 0 absent. Scope check: in scope. Receipts: strict check passed.
- Reconciliation outcome: completed, with ten Phase 3 findings corrected in the full record and
  one Phase 4 repair (a spelling, one fix-validate loop), after which every check above was re-run
  and passed.
