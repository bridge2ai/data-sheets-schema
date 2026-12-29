# CM4AI reconciliation report

Run label: `2026-12-29a_claude-fable-5-2-claudecode-generic-v9_rep1`
Method: `claudecode_release`. Mode: four-phase project agent, generic-v9 prompt. Arm: BASELINE (input documents only).
Runtime as stated by the launch instruction: Claude Code (release), Anthropic, `claude-fable-5-2`.
Temperature: unknown (not observed from the agent runtime). No sampling setting is inferred here.

## Files

| Artifact | Path |
|---|---|
| Full record | `data/d4d_concatenated/claudecode_release/2026-12-29a_claude-fable-5-2-claudecode-generic-v9_rep1/CM4AI_d4d.yaml` |
| Core record | `data/d4d_concatenated/claudecode_release_core/2026-12-29a_claude-fable-5-2-claudecode-generic-v9_rep1/CM4AI_d4d_core.yaml` |
| Coverage receipt | `data/d4d_concatenated/claudecode_release_core/2026-12-29a_claude-fable-5-2-claudecode-generic-v9_rep1/CM4AI_coverage_receipt.yaml` |
| This report | `data/d4d_concatenated/claudecode_release_core/2026-12-29a_claude-fable-5-2-claudecode-generic-v9_rep1/CM4AI_reconciliation.md` |

Inputs: bundle `data/release_2026-12/CM4AI_preprocessed.txt` (md5 `984196af408e35a386d939f39778667c`, 7866 lines, 28 chunks), chunk manifest `data/release_2026-12/CM4AI_preprocessed_chunks.yaml`, source manifest `source_manifest_2026-12.yaml`, and the two schema files. No previously generated D4D record, evaluation or reconciliation report was read; output directory names were listed once, only to confirm that this label's two directories did not yet exist.

## Referent

The declared scope names the referent as "CM4AI (Cell Maps for Artificial Intelligence) dataset" at `https://cm4ai.org/` and declares no related-but-distinct dataset. The record describes that dataset as a series of data releases:

- Top-level slots describe the series and its current state, taken from the June 2026 Data Release (Beta), the project website and, where marked, the 2024 preprint.
- The five releases the bundle identifies are entries under `resources`, each with its own DOI as id: `doi:10.18130/V3/DXWOS5` (cited by the 2024 preprint), `doi:10.18130/V3/B35XWX` (March 2025), `doi:10.18130/V3/F3TD5R` (June 2025), `doi:10.18130/V3/K7TGEM` (October 2025) and `doi:10.18130/V3/HIGT4C` (June 2026).
- The 2025 Nature article in the bundle describes a U2OS cell map whose data sit in other repositories. No passage states that those data are a CM4AI release, so the article appears only as one `external_resources` entry; none of its dataset facts fill the referent's slots. Two person identifiers from it are used and noted (see "Judgments kept").

## Phase 1 - full record and coverage receipt

- The chunk manifest check reported `current`, 28 canonical chunks.
- All 28 chunks were read with the file-reading tool in manifest order, one window per chunk, each window exactly the chunk's line range.
- A receipt entry was written after each chunk and before the next was read. Those first entries carried provisional slot addresses, because the record did not exist yet. After the record was drafted, the whole receipt was rewritten once with final addresses, keeping one entry per chunk. Most snippets in the final receipt therefore postdate the first draft of the record.
- Dispositions that changed in that rewrite: c005, c007 and c008 went from `nothing_relevant` to `extracted` when the Nature article was admitted as a related publication; every other chunk kept its status.
- 10 chunks are `nothing_relevant` (c001, c003, c004, c006, c009, c013, c019, c022, c025, c028) and 18 are `extracted`, counted from the receipt file. Count check: 10 + 18 = 28.
- Validation after the first draft: schema `No issues found`; term validation passed.
- Strict receipt check before Phase 2: chunks 28/28 reviewed, snippets 290/290 verified, slots 642/642 with a receipt (67 exempt), exit 0.

## Phase 2 - core derivation

The core was derived by projection from the validated full record; no model wrote any core value. The command printed, on its first run:

```json
{"derived": true, "rule": "shared slots copied from the full record; resources projected by id with full-only nested slots dropped; distributions built from file_collections (one per collection over the shared slots, total_bytes as bytes) and from each collection's File entries (one per file over the slots CoreDistribution and File share); dialect from the File entries when they agree on one value, else absent", "from": {"path": "data/d4d_concatenated/claudecode_release/2026-12-29a_claude-fable-5-2-claudecode-generic-v9_rep1/CM4AI_d4d.yaml", "md5": "f88ac0930066f28879fc48ba1e287f94"}, "identity_slots": 80, "projected_slots": ["resources"], "distribution_slots": {"collection": ["compression", "conforms_to", "conforms_to_standard", "description", "id", "name", "notes", "path", "source_caveats"], "file": ["bytes", "compression", "conforms_to", "conforms_to_standard", "description", "encoding", "format", "hash", "id", "md5", "media_type", "name", "notes", "path", "sha256", "source_caveats"]}, "conditional": {"dialect": "derived only when every File-level dialect in the full record agrees on one value"}}
```

After the Phase 3 corrections the same command was run again on the corrected full record (full md5 `61a837ed29265e54217c2925c3ab99a4`); the facts printed were identical apart from that md5. The derived core validated each time.

## Phase 3 - source and provenance audit

Schema and term validation of the full record were re-run and passed. The read history holds no prior-run D4D, evaluation or reconciliation report.

Ten findings were recorded; all ten were corrected in the full record. Severity subtotals from the entries below: high 0, medium 3, low 7; 0 + 3 + 7 = 10.

| # | Severity | Kind | Finding | Correction |
|---|---|---|---|---|
| F1 | medium | mis-scoped assertion | The first draft stated RO-Crate as the standard of the dataset as a whole. The passages that attest RO-Crate packaging concern the 2024 release (preprint, c011), the March 2025 release (c018) and the June 2025 release (its release RO-Crate metadata file, c020). The October 2025 and June 2026 pages do not restate it. | The top-level standard assertion was taken out (two rows under Claims). The March 2025 release entry already carried it; it was added to the 2024 and June 2025 release entries with receipts from c011 and c020. |
| F2 | medium | count without an established owner | The first draft gave the IF image instance a count of 53788 from the website's "Data Insights". That figure is not tied to a release or cell line, so it cannot be claimed as the count of the instance type the record describes. | The count was taken out (one row under Claims); the figure stays in the instance description, attributed to the website, and in the top-level description. |
| F3 | medium | role container | The first draft listed the project's Program Manager, the website's contact for project-related inquiries, as a third maintainer. A project inquiries contact is not stated to maintain the dataset. | The third entry of the maintainers list was taken out; the contact is stated, with the role the website gives, in the top-level description. |
| F4 | low | omission | The preprint's statement that both cell lines were ethically sourced was missing. | Added to the human-subjects description, receipt from c010. |
| F5 | low | placement | The "under review for potential modification in compliance with Administration directives" notice sat in the evidence commentary although it is content the sources state. | Moved into the top-level description, receipts from c015 and c026; the commentary item was dropped and the remaining items renumbered. |
| F6 | low | omission | The release page's statement that the dataset is too large to download as a whole was missing. | Added to the first distribution format's description, receipt from c026. |
| F7 | low | omission | NIH RePORTER award details (organization, fiscal year, amount, project start and end) were missing. | Added as the description of the second grant, receipt from c014. |
| F8 | low | omission | The Data Releases page's statement of which proteins the maps interrogate was missing. | Added to the top-level description, receipt from c016. |
| F9 | low | tense | The first draft said the input streams "are to be integrated" by the MuSIC pipeline; the preprint uses the present tense. | Reworded to the source's tense, still attributed to the 2024 preprint and still followed by the statement that computed cell maps are not in the June 2026 release. |
| F10 | low | qualifier outside the value | Three collection mechanisms took their method from file descriptions of the October 2025 release, with that scope stated only in the commentary beside them. | The release scope now opens each of the three values; the commentary keeps only the reason. |

Source disagreements examined and how they are represented:

- Release date of the June 2026 release: Dataverse metadata give 2026-06-17 (tier 1, data resource); the project's Data Releases page shows "Released on: June 17, 2025" (tier 2, documentation). A genuine conflict about one event. The Dataverse value is stated and the disagreement is recorded beside the date.
- Collaborating institutions: the Data Releases page lists UT Austin; the March 2025 release description does not. Statements from different dates, both retained, not treated as a conflict.
- Project end: Dataverse says the project ends in November 2026; NIH RePORTER gives 2026-08-31 for one award record. Possibly different subjects; the Dataverse statement is the maintenance plan and the other figure is recorded beside it.
- Number of proteins imaged: 563 (March 2025 archives), 464 (June and October 2025 archives), 523 (website), 100 chromatin regulators (2024 preprint). Different releases or dates; not a conflict.
- ORCID for Qian G: Dataverse 0009-0005-4217-2745 (tier 1), Nature article 0000-0001-5068-0399 (tier 3). The Dataverse value is stated; both are recorded beside it.
- Affiliation of Sali A: Dataverse says University of California San Diego (tier 1); the 2024 preprint says University of California San Francisco (tier 3). The Dataverse value is stated; both are recorded beside it.
- Committee naming: release pages name a Data Governance Committee; the 2024 preprint names a Data Access Committee in the future tense. Not merged; the committee name and contact come from the release page and the preprint's plan is described as a plan.

Judgments kept after review, stated so a reviewer can disagree:

- `principal_investigator` is populated for Trey Ideker because NIH RePORTER uses that title for the award that funds this dataset. The Dataverse "Point of Contact" role is recorded as a maintenance contact, not as a principal investigator.
- The persons named under "Ethical Review" and "Data Governance Committee" are given by full name and email on the release page. Their ORCID and affiliation come from the same page's author list, matched by surname, initial and (through the preprint's author list) institution. Each match is noted beside the person.
- Two ethical review entries exist because the slot holds one contact person per entry; the source lists two persons under one heading and describes no review procedure. Each entry says so.
- Five creators carry an organization identifier and no organization name, because the June 2026 author list gives only `https://ror.org/0153tk833` for them. Earlier releases print "University of Virginia" for the same authors; the name was not joined to the identifier.
- `data_substrate` uses four terms from the vocabulary the schema digest lists (56, 58, 59, 64) where the release's own wording names the data type. `data_topic` is left empty.
- Enumerations without a stating passage are empty: limitation types, bias types, maintainer roles, collection types.
- File sizes are kept as the page prints them ("Listed size: 3.8 GB") in each file's description. `bytes` is empty because the page gives rounded sizes.
- The June 2025 capture shows 10 of 21 files; the 11 others are absent from the bundle and from the record, and the stated total of 21 is recorded with that note.
- The governance, completeness, maintenance, intended-use, limitation, prohibited-use and bias sections are worded identically on the June 2025, October 2025 and June 2026 pages. They are recorded once, at the top level, from the current release.

## Phase 4 - re-derivation, checks, repair

1. Core re-derived from the corrected full record, without the completion flag. Pair checker: `PASS: 80 schema-identical slots; projected slots=['resources']; per-record slots (exempt, must differ)=['conforms_to_class', 'conforms_to_schema']`, exit 0.
2. Identifier grounding against the bundle: `{'grounded': 44, 'minted_fragment': 0, 'absent': 0}`. No identifier in either record is missing from the bundle. Fragment ids minted on the record's own id (`https://cm4ai.org/#...`) label file collections, files and the two subsets.
3. Schema and term validation passed for both records. The core was then stamped with the completion header and validated again (schema `No issues found`, terms passed, pair checker PASS).
4. Strict receipt check after the Phase 3 corrections: chunks 28/28 reviewed, snippets 298/298 verified (2 bearing on no token of their value), slots 641/641 with a receipt (67 exempt), exit 0.
5. Scope check on the pair: 2 records checked, neither is about a dataset its project declares distinct, exit 0.
6. Prompt pin: `src/download/prompts/d4d_generic_arm_prompt_v9.md` reported canonical.

No Phase 4 checker required a change to the full record, so no repair phase ran. The reconcile loop ran once.

## Claims

| Slot | Change | Reason |
|---|---|---|
| `conforms_to` | Removed | Top level of both records only (F1): no passage attests a packaging standard for the dataset as a whole or for its current release. The same slot stays populated on three release entries under resources. |
| `conforms_to_standard` | Removed | Top level of both records only (F1), same reason; stays populated on the same three release entries. |
| `instances[3].counts` | Removed | F2: the website figure is not tied to a release or cell line. |

One list entry also left the full record and the core: the third entry of the maintainers list (F3). It is an entry, not a slot; the list keeps two entries in both records.

## Semantic review

The pair checker emitted no `semantic-review-required` warning: the record has no top-level file collections, so the core has no top-level distributions. The reviews below were performed regardless.

- File collections and distributions: each of the four Dataverse release entries holds one file collection in the full record and the matching distributions in the core; 34 file entries with md5 in the full record, 34 in the core; ids identical - reviewed: consistent.
- Counts and sizes against the entries beneath them: stated file totals 6, 21, 8 and 10 against 6, 10, 8 and 10 listed files; the one difference (June 2025) is the capture's first page of 21 and is stated beside the total; no byte totals or per-file byte counts are populated - reviewed: consistent.
- Dialect and tabular flag against the files: no file carries a dialect, the core has no dialect, and the tabular flag is unset in both records - reviewed: consistent.
- Historical versus current release: top-level creators, license, citation, governance, uses, limitations, biases and maintenance plan come from the June 2026 release; the three earlier Dataverse releases and the 2024 release carry only their own facts; the packaging standard that the first draft had lifted from earlier releases to the top level was returned to those releases - reviewed: corrected (F1).
- Subject of each passage behind a top-level value: values taken from the Nature article are limited to its own external-resource entry and two person identifiers; values taken from the October 2025 file descriptions say so in the value - reviewed: corrected (F10).

## Limits of this run

- Temperature and other sampling settings were not observed.
- The receipt check verifies that each snippet is in its chunk, not that it supports the value beside it; that judgment is mine and is open to review by slot path.
- Whether a `nothing_relevant` chunk truly holds nothing is likewise a judgment. The Nature article's chunks are the ones to sample: they were excluded because their subject is the U2OS map, not because they were unread.
- A scratch copy of the playbook view was written under `.temp/run/` early in the run and deleted in the next step; nothing else was written outside the run's two output directories.

## Commands

```bash
.venv/bin/python -m data_sheets_schema.cli agents playbook --relative-toolchain
.venv/bin/python -m data_sheets_schema.cli bundle chunk --bundle data/release_2026-12/CM4AI_preprocessed.txt --chunk-manifest data/release_2026-12/CM4AI_preprocessed_chunks.yaml --manifest source_manifest_2026-12.yaml --check --strict
.venv/bin/python -m data_sheets_schema.cli download scope --manifest source_manifest_2026-12.yaml --project CM4AI
.venv/bin/python -m data_sheets_schema.cli --manifest source_manifest_2026-12.yaml download priority --project CM4AI
.venv/bin/python -m data_sheets_schema.cli schema digest --manifest source_manifest_2026-12.yaml --class Dataset
.venv/bin/python -c 'from linkml.validator.cli import cli; cli()' -s src/data_sheets_schema/schema/data_sheets_schema_all.yaml -C Dataset <full>
.venv/bin/python -c 'from linkml_term_validator.cli import main; main()' validate-data <full> --schema src/data_sheets_schema/schema/data_sheets_schema_all.yaml --target-class Dataset
.venv/bin/python -m data_sheets_schema.cli --manifest source_manifest_2026-12.yaml receipts check --method claudecode_release --label 2026-12-29a_claude-fable-5-2-claudecode-generic-v9_rep1 --project CM4AI --bundle data/release_2026-12/CM4AI_preprocessed.txt --chunk-manifest data/release_2026-12/CM4AI_preprocessed_chunks.yaml --strict
.venv/bin/python -m data_sheets_schema.cli derive core --full <full> --out <core>
.venv/bin/python -c 'from linkml.validator.cli import cli; cli()' -s src/data_sheets_schema/schema/data_sheets_schema_core_all.yaml -C CoreDataset <core>
.venv/bin/python -c 'from linkml_term_validator.cli import main; main()' validate-data <core> --schema src/data_sheets_schema/schema/data_sheets_schema_core_all.yaml --target-class CoreDataset
.venv/bin/python -m data_sheets_schema.d4d_pair_consistency --full <full> --core <core>
.venv/bin/python -c "<grounding check_run program from the playbook>"
.venv/bin/python -m data_sheets_schema.cli derive core --full <full> --out <core> --phase4-complete
.venv/bin/python -m data_sheets_schema.cli download scope --manifest source_manifest_2026-12.yaml --project CM4AI --check --record <full> --record <core> --strict
.venv/bin/python -m data_sheets_schema.cli --manifest source_manifest_2026-12.yaml api prompts check
```

Commands run after this report was written (report-claims check, provenance record, receipt check with `--write`, run validation and run check) are reported in the run's final message, because this file is hashed by the provenance record and is not edited afterwards.

## Final results at the time of writing

- Full record: schema valid, terms valid.
- Core record: schema valid, terms valid, completion header present.
- Pair checker: PASS. Grounding: 44 grounded, 0 absent. Receipt check: 28/28, 298/298, 641/641, exit 0. Scope check: in scope.
- Phase 3 findings: 10 (high 0, medium 3, low 7), all corrected in the full record. Phase 4 repair: none needed.
