# CHORUS reconciliation report

Label: `2026-12-24a_claude-fable-5-2-claudecode-generic-v9_rep4`
Mode: four-phase project agent, generic-v9 prompt, BASELINE arm (input documents only)
Runtime: Claude Code (release); provider Anthropic; model claude-fable-5-2
Temperature: unknown (not observed from the agent runtime). This workflow does not observe
the native runtime's sampling settings; none is inferred.

## Files

| Role | Path |
|---|---|
| Full record | `data/d4d_concatenated/claudecode_release/2026-12-24a_claude-fable-5-2-claudecode-generic-v9_rep4/CHORUS_d4d.yaml` |
| Core record | `data/d4d_concatenated/claudecode_release_core/2026-12-24a_claude-fable-5-2-claudecode-generic-v9_rep4/CHORUS_d4d_core.yaml` |
| Coverage receipt | `data/d4d_concatenated/claudecode_release_core/2026-12-24a_claude-fable-5-2-claudecode-generic-v9_rep4/CHORUS_coverage_receipt.yaml` |
| This report | `data/d4d_concatenated/claudecode_release_core/2026-12-24a_claude-fable-5-2-claudecode-generic-v9_rep4/CHORUS_reconciliation.md` |

Inputs: bundle `data/release_2026-12_chorus/CHORUS_preprocessed.txt` (md5
`d93f20cb3f87ec3863b4dc0006b5cd57`, 11 chunks under
`data/release_2026-12_chorus/CHORUS_preprocessed_chunks.yaml`, reported `current` by
`bundle chunk --check --strict`); source manifest `source_manifest_2026-12_chorus.yaml`;
the full and core schemas. No other factual input was used.

## Referent

The declared scope names the referent as the CHoRUS dataset, identified by
`https://chorus4ai.org/`, with no related-but-distinct dataset declared. The record
describes that dataset as a whole; its `id` is the project site because no source in the
bundle gives a DOI or other release identifier, and version 1.0 is the release the
documentation page describes. Both records hold to this referent. Passages about the
AIM-AHEAD training program, the NIH funding project and the GitHub organization were used
only where they state something about the dataset, each with its date or its planned status
kept in the value.

## Phase 1 — full generation

All 11 chunks were read with the file-reading tool in manifest order, and each chunk's
receipt entry was written before the next chunk was read. Slot addresses in the receipt were
provisional while reading (the record's list order was not yet fixed); after the record was
written the receipt was rewritten once to carry the final addresses, and one snippet too
short to attest its value (`distribution_formats[2]`, chunk c003) was lengthened. These are
corrections of addresses and quotations from chunks already read; the reading order is as the
transcript shows it. The strict receipt check passed before Phase 2.

## Phase 2 — core derivation

The core was derived by `derive core` from the validated full record; no model judgment was
involved. Derivation facts printed by the final (stamped) run:

```json
{"derived": true, "rule": "shared slots copied from the full record; resources projected by id with full-only nested slots dropped; distributions built from file_collections (one per collection over the shared slots, total_bytes as bytes) and from each collection's File entries (one per file over the slots CoreDistribution and File share); dialect from the File entries when they agree on one value, else absent", "from": {"path": "data/d4d_concatenated/claudecode_release/2026-12-24a_claude-fable-5-2-claudecode-generic-v9_rep4/CHORUS_d4d.yaml", "md5": "d73fab2d652e48933eaa65e4cc67ce75"}, "identity_slots": 80, "projected_slots": ["resources"], "distribution_slots": {"collection": ["compression", "conforms_to", "conforms_to_standard", "description", "id", "name", "notes", "path", "source_caveats"], "file": ["bytes", "compression", "conforms_to", "conforms_to_standard", "description", "encoding", "format", "hash", "id", "md5", "media_type", "name", "notes", "path", "sha256", "source_caveats"]}, "conditional": {"dialect": "derived only when every File-level dialect in the full record agrees on one value"}}
```

The first derivation (before the Phase 3 corrections) read the full record at md5
`1010f2442ff7bf554f8f6916fe1eb83b`; the shipped core is derived from the corrected full
record at md5 `d73fab2d652e48933eaa65e4cc67ce75`.

## Phase 3 — source and provenance audit

Provenance boundary: no prior full or core D4D record, evaluation or reconciliation report
was opened, searched or consulted in this run. The only generated YAML read is this run's own
pair. Directory names under `data/d4d_concatenated/` were listed only to confirm that this
label's directories did not exist.

Schema and term validation of the full record were re-run before and after the corrections
and passed each time.

### Findings

Five findings were recorded, all against the full record; counted from the entries below
(1 lost qualifier, 1 unsupported wording, 2 omissions, 1 missing evidence commentary).

| # | Slot | Finding | Source | Correction |
|---|---|---|---|---|
| F1 | `subpopulations[0..2].identification` | The wording called ICU, PICU and NICU "care units"; the bundle never expands PICU or NICU | c002, c009: "Patient admissions from ICU, PICU, and NICU" | Reworded to "sources of patient admissions the dataset snapshot names" |
| F2 | `data_collectors[0].collector_details` | "14 data contributing hospitals" was stated without its governing heading, which is "Anticipated Dataset" / "Anticipated Final Dataset" | c002, c009 | The present-tense front-page statement ("across 14 different hospitals") now carries the claim; the anticipated snapshot is cited as anticipated |
| F3 | `distribution_formats[0].description` | Omission: the webinar's descriptors of medication administration and nursing flowsheets were not recorded | c006 | Added, dated to the webinar, with receipts |
| F4 | `license_and_use_terms.license_terms` | Omission: the agreement's safeguard and security terms (clauses 2 and 6) were not recorded | c004 | Added, with receipts |
| F5 | `source_caveats` | The caveat did not say that the keywords come from the funding project's preferred terms, nor that the documentation page writes "imagining data" | c005, c003 | Added |

The corrections were applied by `scripts/adhoc/chorus_rep4_phase3_corrections_20261224.py`
(exact, once-only replacements). Receipts for F2, F3 and F4 were added to the existing
entries of chunks c009, c006 and c004.

### Source disagreements and how the record states them

- **Admissions in the current released dataset.** The dataset page gives 26,000 and the
  project front page gives 50,000 under the same heading. Both are documentation in the same
  tier of the manifest's ranking, so the ranking cannot decide; `instances[0]` asserts no
  count and states both figures. The documentation page gives a current total of 50,000
  admissions for the CHoRUS dataset (`instances[3]`) and says the public dataset provides
  60% of the full dataset. 60% of 50,000 is 30,000 — this record's own computation from
  those two stated inputs — which differs from 26,000 by 4,000. No figure was adjusted; the
  top-level `source_caveats` records all of this.
- **Non-human medical factor data.** The documentation page says the dataset includes it;
  the dataset page lists non-medical human factors among future releases. Same tier; both
  statements are kept, in `description` and `updates`.
- **Email requirement for access.** The dataset page (documentation, tier 2) says emails must
  come from institutions or companies; the September 2025 training-program webinar (tutorial,
  tier 4) says a ".edu" address is needed. The dataset page is ranked higher and is stated as
  the requirement; the webinar's statement is kept as that program's dated description, and
  the disagreement is recorded in `data_governance.source_caveats`.
- **Over 45K unique admissions as of August 2025** (webinar) is an earlier observation, not a
  conflict with the current total; it is stated with its date in `description`.

### Judgments a reviewer may want to revisit

- `creators` lists the six people a webinar names as the Bridge2AI CHoRUS Leadership Team. No
  source calls them creators or authors of the dataset; the caveat says so. Only Eric S.
  Rosenthal is designated principal investigator (NIH project page), and only he is recorded
  under `principal_investigator`.
- `variables` transcribes the 23-column table that follows the standardization table on the
  documentation page, in the position of its Data Dictionary section. The columns describe a
  mapping of source terms to OMOP concepts, and the page does not say which table of the
  dataset it documents. `data_type` restates "varchar" and "text" as string; "float8" is left
  unclassified and `reviewer_specialty` has no stated type.
- `instances[1].counts` writes the stated "1.6 Billion" as an integer, with a caveat that it
  is a rounded figure.
- `conforms_to_standard` records OMOP_CDM for what the current pages call "OMOP" and "OMOP
  Standards".
- `data_collectors[0]` describes the 14 institutions together because the bundle does not
  name them.
- `is_deidentified` carries details only (imaging de-identification in process as of August
  2025; the agreement's provision for reporting identifying information). No boolean and no
  method is asserted, because no passage states that de-identification was completed or by
  what method. "Time shifted" and tokenization are recorded as processing, not as privacy
  methods.
- The webinar's table is flattened in the bundle; its access control, metadata and published
  metadata schema columns could not be assigned to rows and were not used.
- Planned content (anticipated final dataset, future releases, waveform EEG, the 2022 project
  plans, the Cohort 2 training program, the holdout for external validation) is stated as
  planned, in `updates`, `intended_uses` and the closing sentences of `description`.
- Not recorded: any DOI, ROR or ORCID (the bundle states none); a dataset license other than
  the access agreement (the MIT statement concerns the GitHub project); human-subjects or IRB
  determinations (none is stated); the two "Request access" addresses in the GitHub overview
  (the overview does not say what the access is to).

## Phase 4 — re-derivation, checks, repair

1. The core was re-derived from the corrected full record without the completion stamp; the
   pair checker reported `PASS: 80 schema-identical slots; projected slots=['resources'];
   per-record slots (exempt, must differ)=['conforms_to_class', 'conforms_to_schema']` and
   emitted no `semantic-review-required` warning.
2. Identifier grounding: `{'grounded': 0, 'minted_fragment': 0, 'absent': 0}` — the pair
   carries no ROR, ORCID, DOI or ARK. Its only minted identifiers are two labels on the
   record's own id (`#person-eric-s-rosenthal`, `#software-ohnlp-toolkit`).
3. Schema and term validation passed for both records. The strict receipt check passed after
   the corrections: chunks 11/11 reviewed, snippets 220/220 verified, slots 231/231 with a
   receipt (10 exempt).
4. With steps 1–3 clean, the core was re-derived with `--phase4-complete`, which wrote the
   `# Phase 4 reconciliation: completed` header line, and the core was validated again.
5. The scope check reports that neither record is about a dataset the project declares
   distinct.

No finding from the Phase 4 checkers required a change, so there was no repair phase. The
`reconcile` phase ran its derive-and-check sequence once.

The prompt file `src/download/prompts/d4d_generic_arm_prompt_v9.md` is reported `canonical`
by `api prompts check`.

## Claims

No slots were removed.

## Semantic review

- `file_collections` ↔ `distributions`: the pair checker emitted no warning; the full record has no `file_collections` and the core has no `distributions` — reviewed: consistent
- `total_file_count` and `total_size_bytes` against the entries beneath them: neither slot is populated and there are no file entries; the 23 Tb waveform figure is stated in `description` only — reviewed: consistent
- `dialect` and `is_tabular` against the files: neither is populated and no files are listed — reviewed: consistent
- Historical versus current release: `version` 1.0 is the release the current documentation page describes; statements from the September 2025 webinar, the 11/14/25 GitHub overview and the fiscal-year 2022 project abstract carry their dates or planned status in the values themselves — reviewed: consistent

## Files changed

- Full record: written in Phase 1, corrected in Phase 3 (F1–F5).
- Core record: derived in Phase 2, re-derived in Phase 4 (twice: unstamped, then stamped).
- Coverage receipt: written chunk by chunk in Phase 1, re-addressed once, extended in Phase 3.
- Helper script: `scripts/adhoc/chorus_rep4_phase3_corrections_20261224.py`.
- Scratch, outside the outputs: `.temp/playbook_view_rep4.md`, `.temp/schema_digest_rep4.txt`
  and two filtered views of the schema YAML (structure only, no dataset facts).

## Commands

```bash
.venv/bin/python -m data_sheets_schema.cli agents playbook --relative-toolchain
.venv/bin/python -m data_sheets_schema.cli bundle chunk --bundle data/release_2026-12_chorus/CHORUS_preprocessed.txt --chunk-manifest data/release_2026-12_chorus/CHORUS_preprocessed_chunks.yaml --manifest source_manifest_2026-12_chorus.yaml --check --strict
.venv/bin/python -m data_sheets_schema.cli download scope --manifest source_manifest_2026-12_chorus.yaml --project CHORUS
.venv/bin/python -m data_sheets_schema.cli schema digest --manifest source_manifest_2026-12_chorus.yaml --class Dataset
.venv/bin/python -c 'from linkml.validator.cli import cli; cli()' -s src/data_sheets_schema/schema/data_sheets_schema_all.yaml -C Dataset <full>
.venv/bin/python -c 'from linkml_term_validator.cli import main; main()' validate-data <full> --schema src/data_sheets_schema/schema/data_sheets_schema_all.yaml --target-class Dataset
.venv/bin/python -m data_sheets_schema.cli --manifest source_manifest_2026-12_chorus.yaml receipts check --method claudecode_release --label 2026-12-24a_claude-fable-5-2-claudecode-generic-v9_rep4 --project CHORUS --bundle data/release_2026-12_chorus/CHORUS_preprocessed.txt --chunk-manifest data/release_2026-12_chorus/CHORUS_preprocessed_chunks.yaml --strict
.venv/bin/python -m data_sheets_schema.cli derive core --full <full> --out <core>
.venv/bin/python scripts/adhoc/chorus_rep4_phase3_corrections_20261224.py <full>
.venv/bin/python -m data_sheets_schema.d4d_pair_consistency --full <full> --core <core>
.venv/bin/python -c "... data_sheets_schema.grounding.check_run ..."   # the playbook's grounding program
.venv/bin/python -c 'from linkml.validator.cli import cli; cli()' -s src/data_sheets_schema/schema/data_sheets_schema_core_all.yaml -C CoreDataset <core>
.venv/bin/python -c 'from linkml_term_validator.cli import main; main()' validate-data <core> --schema src/data_sheets_schema/schema/data_sheets_schema_core_all.yaml --target-class CoreDataset
.venv/bin/python -m data_sheets_schema.cli derive core --full <full> --out <core> --phase4-complete
.venv/bin/python -m data_sheets_schema.cli download scope --manifest source_manifest_2026-12_chorus.yaml --project CHORUS --check --record <full> --record <core> --strict
.venv/bin/python -m data_sheets_schema.cli api prompts check
.venv/bin/python -c "... data_sheets_schema.report_claims.check_report ..."   # the playbook's report-claims program
```

## Final results

- Full record: schema validation passed; term validation passed.
- Core record: schema validation passed; term validation passed; header carries
  `# Sources:` naming the same-run full record and `# Phase 4 reconciliation: completed`.
- Pair checker: PASS, no errors, no warnings.
- Receipt check (strict): passed.
- Scope check (strict): passed.
- Reconciliation outcome: five Phase 3 findings corrected in the full record; no Phase 4
  repair needed.
