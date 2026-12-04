# CM4AI reconciliation report

- Version label: `2026-12-02p3_claude-fable-5-2-claudecode-generic-v9_rep1`
- Arm: BASELINE (input documents only)
- Mode: four-phase project agent (Phase 1 full generation, Phase 2 core derivation, Phase 3 source audit, Phase 4 reconciliation), one agent session
- Full record: `data/d4d_concatenated/claudecode_release/2026-12-02p3_claude-fable-5-2-claudecode-generic-v9_rep1/CM4AI_d4d.yaml` (md5 `499b51015efd87cbff9fabe5d634c4e4`)
- Core record: `data/d4d_concatenated/claudecode_release_core/2026-12-02p3_claude-fable-5-2-claudecode-generic-v9_rep1/CM4AI_d4d_core.yaml` (md5 `930ef14f669632325e65f4c8379cf43a`)
- Coverage receipt: `data/d4d_concatenated/claudecode_release_core/2026-12-02p3_claude-fable-5-2-claudecode-generic-v9_rep1/CM4AI_coverage_receipt.yaml`
- Input bundle: `data/preprocessed/concatenated/CM4AI_preprocessed.txt` (bundle md5 `50037fc631eafda807e19f83f6579818`, 28 chunks)
- Report date: 2026-12-03

## Outcome

Both records validate against their schemas and pass term validation. The pair
checker passes (79 schema-identical slots, `resources` projected). The
identifier grounding check reports 43 grounded identifiers and 0 absent. The
strict receipt check passes (28/28 chunks, 340/340 snippets, 577/577 slots, 68
exempt). The scope check passes. Phase 3 recorded 6 findings (2 substantive, 4
minor), all corrected in the full record before the final derivation. No repair
phase was needed after Phase 4.

Top-level populated slots: 41 in the full record, 41 in the core record
(counted with `yaml.safe_load` and `len()` on each file).

## Referent

The record is about the referent the source manifest declares: "CM4AI (Cell
Maps for Artificial Intelligence) dataset", `referent_id` `https://cm4ai.org/`.
The record's `id` is that URL. The manifest states that the four Dataverse
releases in the bundle are releases of this dataset, not separate datasets, and
declares no related-but-distinct dataset. The four releases are therefore
entries under `resources` (ids `doi:10.18130/V3/B35XWX`,
`doi:10.18130/V3/F3TD5R`, `doi:10.18130/V3/K7TGEM`, `doi:10.18130/V3/HIGT4C`),
and top-level values describe the current June 2026 Data Release (Beta) unless
a value names another release or source. No top-level `doi` is given, because
no source states one DOI for the dataset as a whole.

## Phase 1 and Phase 2 notes

- All 28 chunks were read with the Read tool at the line windows of the chunk
  manifest. The chunk check (`bundle chunk ... --check --strict`) passed before
  reading.
- Receipt write order: the edit that added the receipt entry for chunk c005
  failed (its match text occurred twice), and chunk c006 was read in the same
  turn before the failure was visible. The entries for c005 and c006 were then
  written together before c007 was read. Every other entry was written before
  the next chunk was read.
- Receipt addresses: entries written during reading used provisional slot
  paths, because the record did not yet exist. After the full record was
  written, the receipt was rewritten once with final slot paths, before the
  Phase 1 receipt check. Passages were re-read from the bundle to quote them
  verbatim. Chunk dispositions changed for two chunks in that rewrite: c002 and
  c008 went from `extracted` to `nothing_relevant`, because the publication
  they belong to was not entered in the record (next point).
- The Nature publication (chunks c002 to c009) reports a cell map of U2OS
  cells. Its text never names CM4AI or the CM4AI data releases; its only link
  is an acknowledgement of the Bridge2AI award OT2 OD032742. No Dataverse
  release lists it as a Related Publication. It is not entered in
  `external_resources`, and its eight chunks are receipted `nothing_relevant`.
  A reviewer who considers it a related publication of the dataset should
  treat this as a deliberate omission to revisit.
- The session's context was summarized once during Phase 1 (after all chunks
  were read and before the record was written). The record was written from
  the bundle passages re-read afterwards and from the notes carried across.
- No previously generated D4D record, evaluation or reconciliation report was
  read. The same-label output directories also hold files of another project
  from another session; none was opened.
- Phase 2 derived the core with `derive core` from the validated Phase 1 file
  (full md5 at that point `d4f60b5ed356f86cc12270a731e73d61`); the core
  validated.

## Phase 3 - source and provenance audit

### Source conflicts and how they are recorded

1. Release date of the June 2026 release. The Dataverse record (tier 1) gives
   "Publication Date 2026-06-17"; the data-releases page (tier 2) shows
   "Released on: June 17, 2025". Genuine conflict. The higher-ranked value is
   used in `distribution_dates[3]` and `resources[3].issued`; the other is
   kept in `source_caveats`.
2. Collaborating institutions. The data-releases page (tier 2) lists UT
   Austin; the March 2025 release description (tier 5) does not. The
   higher-ranked list is used in `description`; the difference is in the
   top-level `source_caveats`.
3. Project end. The releases say updates continue "through the end of the
   project in November 2026"; NIH RePORTER lists "Project end: 2026-08-31" for
   award 3OT2OD032742-01S2. These may describe different things (project
   versus award period), so both are kept: the release statement in
   `updates.update_details`, the RePORTER date in `updates.source_caveats`.
4. Number of proteins imaged. The data-releases page says IF images for 523
   proteins; file descriptions say 563 (March 2025) and 464 (June and October
   2025). These describe different releases and are kept with their scope
   (`subsets[1]` and the file descriptions under `resources`).
5. Version labels. Each Dataverse page header gives a version ("1.4", "2.1",
   "2.1", "2.0") while its citation ends in "V1" or "V2". The header value is
   in `version`; the citation is quoted in `citation`; the difference is in
   each release's `source_caveats`.

### Findings (6 recorded: 2 substantive, 4 minor)

1. Substantive, mis-scoped count. `instances[3].counts` held 53,788, the
   "Immunofluorescent Images" figure of the project website's Data Insights
   panel, on the instance type for the IF images of the current release. The
   source does not tie that figure to a release. Corrected: the `counts`
   sub-slot and its caveat were taken out of `instances[3]`; the figure
   remains in `description`, stated as the website panel's figure. The receipt
   pair in chunk c015 now points at `description`.
2. Substantive, role container. `maintainers` held two person entries: the
   Point of Contact of the June 2026 release (Ideker Trey) and the website's
   contact for project-related inquiries (Swathi Thaker). No passage says
   either person maintains the dataset. Corrected: both entries were taken out
   of `maintainers`, which keeps its University of Virginia Dataverse entry;
   the Point of Contact is now stated in `resources[3].description` and the
   inquiries contact in `description`. The receipt pairs in c027 and c015 were
   re-addressed.
3. Minor, historical scope. `preprocessing_strategies[0].preprocessing_details`
   stated RO-Crate packaging in the present tense without naming its source.
   Corrected: it now says the March 2025 release states it.
4. Minor, evidence scope of RO-Crate. `conforms_to`, `conforms_to_standard`
   and `distribution_formats[1]` rest on the March 2025 release description
   and the 2024 preprint; the June 2026 release description does not restate
   the packaging format. Corrected: caveats added to the top-level
   `source_caveats` and to `distribution_formats[1].source_caveats`. The
   values were kept.
5. Minor, wording beyond the passage. `addressing_gaps[0].response` said the
   project "was funded to" address the black-box deficiency. Corrected to what
   the NIH RePORTER abstract says: the project will launch its coordinated
   mapping effort to address it.
6. Minor, omission. The preprint's statement that both cell lines "have been
   ethically sourced" was missing. Added to `description` with a receipt in
   chunk c010.

### Checked and left unchanged

- Planned versus delivered content. The record states cell maps as a plan
  ("will deliver") and as not included in the current release
  (`description`, `known_limitations[2]`, `updates.update_details`). The MuSIC
  pipeline entry in `preprocessing_strategies[1]` is attributed to the 2024
  preprint and carries a caveat that computed cell maps are not in the June
  2026 release.
- Privacy and human-subjects fields. `human_subject_research.involves_human_subjects: false`
  rests on "Human Subjects: No"; `is_deidentified.identifiable_elements_present: false`
  rests on "De-identified Samples: Yes" and the preprint's statement that the
  data cannot be matched to a human subject. No de-identification method is
  stated in the bundle, and none is recorded.
- `ethical_reviews` holds two entries, each with only a `contact_person`. The
  release names two persons under "Ethical Review" without describing a review
  or its outcome; each entry says so in `source_caveats`. No review process or
  approval is asserted.
- `data_governance.committee_contact` is the person the release names for the
  Data Governance Committee. The preprint's Data Access Committee statement is
  kept as a plan in `data_governance.description`.
- Funding. `funders` lists NIH with three grant numbers and the Frederick
  Thomas Fund. The Bridge Center award 5U54HG012513-02 and the Frederick
  Thomas Fund appear only in the 2024 preprint's acknowledgements ("This work
  was funded by"); both carry a caveat saying so.
- Enumerations. `limitation_type` and `bias_type` are left empty: no passage
  names a category. File `format`, `media_type`, `compression` and `file_type`
  are read from file names, extensions and the file table's type labels;
  `file_type` is left empty for the provenance-graph HTML files.
- `instances[].data_substrate` uses B2AI_SUBSTRATE registry terms 64
  (Perturb-seq Data), 59 (Size Exclusion Chromatography-Mass Spectrometry
  Data), 58 (Mass Spectrometry Data) and 56 (Immunofluorescence Image).
- Creators. The 47 entries follow the June 2026 author list one by one, each
  with its own receipt. `id` holds the ORCID CURIE where the list gives an
  ORCID; 10 authors have none and carry no `id`. Five authors' affiliation is
  given only as a ROR URL; it is recorded as `ROR:0153tk833` without a name,
  with a caveat that the March 2025 release lists those authors with
  "University of Virginia". The principal investigator designation comes from
  NIH RePORTER.
- June 2025 release. The bundle shows the first 10 of 21 files.
  `resources[1].total_file_count` is 21, the 10 listed files are recorded, and
  the gap is stated in `source_caveats`.
- File sizes. The file tables give rounded sizes (KB, MB, GB). No `bytes`
  value is recorded, and no size is converted.
- Not entered, by decision: the Dataverse Subject line, Production Location,
  Depositor, download counters, metadata export formats and keyword ontology
  links (no fitting slot or no dataset fact); the Bridge2AI Code of Conduct
  passage (it concerns participants of the Bridge2AI Open House); the
  preprint's 2024 data-acquisition progress figures (a 2024 status, not a
  release fact).

### Provenance

Read history for this run: the two playbook files and the uniform rules, the
schema files and schema digest, `src/data_sheets_schema/receipts.py` (receipt
shape only), the source manifest, the chunk manifest, the declared bundle, and
this run's own full record, core record and receipt. No prior-run D4D,
evaluation or reconciliation report was read.

Not verified by any check: that each chunk receipted `nothing_relevant` truly
held nothing for the record, and that each verified snippet supports the value
it is attached to. Both are judgments of this agent. Temperature is unknown
(not observed from the agent runtime).

## Phase 4 - re-derivation, checks, report

### Derivation

The core was re-derived from the corrected full record, then stamped with
`--phase4-complete` after the checks passed. The command printed:

```json
{"derived": true, "rule": "shared slots copied from the full record; resources projected by id with full-only nested slots dropped; distributions built from file_collections (one per collection over the shared slots, total_bytes as bytes) and from each collection's File entries (one per file over the slots CoreDistribution and File share); dialect from the File entries when they agree on one value, else absent", "from": {"path": "data/d4d_concatenated/claudecode_release/2026-12-02p3_claude-fable-5-2-claudecode-generic-v9_rep1/CM4AI_d4d.yaml", "md5": "499b51015efd87cbff9fabe5d634c4e4"}, "identity_slots": 79, "projected_slots": ["resources"], "distribution_slots": {"collection": ["compression", "conforms_to", "conforms_to_standard", "description", "id", "name", "notes", "path", "source_caveats"], "file": ["bytes", "compression", "conforms_to", "conforms_to_standard", "description", "encoding", "format", "hash", "id", "md5", "media_type", "name", "notes", "path", "sha256", "source_caveats"]}, "conditional": {"dialect": "derived only when every File-level dialect in the full record agrees on one value"}}
```

The Phase 2 run printed the same object with full-record md5
`d4f60b5ed356f86cc12270a731e73d61` (the record before the Phase 3
corrections). The core was never edited by hand.

Differences between the two records, all from the projection: the core has
`distributions` (11 entries: 1 collection and 10 files) in place of
`file_collections`, carries `conforms_to_schema` and `conforms_to_class`, and
does not carry `subsets` or `total_file_count`, which the full record has.

### Commands and results

Run from the repository root, in this order.

1. `.venv/bin/python -m data_sheets_schema.cli bundle chunk --bundle data/preprocessed/concatenated/CM4AI_preprocessed.txt --chunk-manifest data/preprocessed/chunks/CM4AI_chunks.yaml --manifest data/preprocessed/source_manifest.yaml --check --strict` - passed (before reading).
2. `.venv/bin/python -c 'from linkml.validator.cli import cli; cli()' -s src/data_sheets_schema/schema/data_sheets_schema_all.yaml -C Dataset <full>` - "No issues found" (Phase 1, Phase 3 after corrections, Phase 4).
3. `.venv/bin/python -c 'from linkml_term_validator.cli import main; main()' validate-data <full> --schema src/data_sheets_schema/schema/data_sheets_schema_all.yaml --target-class Dataset` - "Validation passed" (same three points).
4. `.venv/bin/python -m data_sheets_schema.cli --manifest data/preprocessed/source_manifest.yaml receipts check --method claudecode_release --label 2026-12-02p3_claude-fable-5-2-claudecode-generic-v9_rep1 --project CM4AI --bundle data/preprocessed/concatenated/CM4AI_preprocessed.txt --chunk-manifest data/preprocessed/chunks/CM4AI_chunks.yaml --strict` - exit 0. Phase 1: chunks 28/28, snippets 339/339, slots 582/582 (68 exempt). After Phase 3: chunks 28/28, snippets 340/340, slots 577/577 (68 exempt).
5. `.venv/bin/python -m data_sheets_schema.cli derive core --full <full> --out <core>` - exit 0 (Phase 2, and again in Phase 4 step 1).
6. `.venv/bin/python -c 'from linkml.validator.cli import cli; cli()' -s src/data_sheets_schema/schema/data_sheets_schema_core_all.yaml -C CoreDataset <core>` - "No issues found" (Phase 2, Phase 4 before and after the stamp).
7. `.venv/bin/python -c 'from linkml_term_validator.cli import main; main()' validate-data <core> --schema src/data_sheets_schema/schema/data_sheets_schema_core_all.yaml --target-class CoreDataset` - "Validation passed" (Phase 4 before and after the stamp).
8. `.venv/bin/python -m data_sheets_schema.d4d_pair_consistency --full <full> --core <core>` - exit 0: "PASS: 79 schema-identical slots; projected slots=['resources']; per-record slots (exempt, must differ)=['conforms_to_class', 'conforms_to_schema']", with one warning, `semantic-review-required` on `$.file_collections <-> $.distributions` (deterministic matches=11, unmatched core distributions=[]). `--sync-core` was never passed.
9. Grounding check (`data_sheets_schema.grounding.check_run` as written in the playbook) - `{'grounded': 43, 'minted_fragment': 0, 'absent': 0}`, no findings.
10. `.venv/bin/python -m data_sheets_schema.cli derive core --full <full> --out <core> --phase4-complete` - exit 0; the core header now ends with the Phase 4 completion line.
11. `.venv/bin/python -m data_sheets_schema.cli download scope --manifest data/preprocessed/source_manifest.yaml --project CM4AI --check --record <full> --record <core> --strict` - exit 0: "none is about a dataset its project declares distinct".
12. Report-claims check (`data_sheets_schema.report_claims.check_report` as written in the playbook) - run after this report was written: no findings, `claims_checked: 1`. This line was added afterwards and the check was run again with the same result.

### Files changed

- Full record: written in Phase 1, corrected in Phase 3 (findings 1 to 6).
- Coverage receipt: written during Phase 1 reading, rewritten with final slot
  paths before the Phase 1 check, edited in place in Phase 3 (four pairs in
  chunks c010, c015 and c027).
- Core record: written by `derive core` three times (Phase 2, Phase 4 step 1,
  Phase 4 step 3 with the completion stamp).
- This report.

### Repair

No checker finding required a change after Phase 4 step 1. There is no repair
phase.

## Claims

No slots were removed.

## Semantic review

- `file_collections` <-> `distributions` (the pair checker's `semantic-review-required` warning): the core's 11 distributions are the June 2026 file-table collection and its 10 ZIP files, each matched to its full-record entry by the checker, with the same names, formats, media types, compression and md5 hashes; no unmatched core distribution. **reviewed: consistent**
- Counts and sizes against the entries beneath them: top-level `total_file_count` 10 equals `file_collections[0].file_count` 10 and its 10 File entries; `resources[0]` 6, 6 and 6; `resources[2]` 8, 8 and 8; `resources[1].total_file_count` 21 with 10 File entries, no `file_count`, and the gap stated in `source_caveats`; `resources[3].total_file_count` 10 with its files listed in the top-level collection. No `total_size_bytes`, `total_bytes` or `bytes` value is recorded. The Phase 3 audit took the project-level image count out of `instances[3]`. **reviewed: corrected** (finding 1: `instances[3].counts` taken out; no file count changed)
- `dialect` and `is_tabular` against the files: neither slot is populated in either record; the listed files are ZIP, JSON and HTML, and no passage describes a tabular layout or dialect. **reviewed: consistent**
- Historical versus current release: top-level slots describe the June 2026 Data Release (Beta); the March 2025, June 2025 and October 2025 releases sit under `resources` with their own versions, dates, citations and file tables. Values taken from an earlier release or from the 2024 preprint name that source in the value (`ip_restrictions.restrictions`, `license_and_use_terms.license_terms`, `data_collectors`, `collection_mechanisms[0]`, `preprocessing_strategies`, `data_governance.description`). The Phase 3 audit made the scope explicit in one value that lacked it. **reviewed: corrected** (finding 3: `preprocessing_strategies[0].preprocessing_details` now names the March 2025 release; finding 4: caveats added for RO-Crate)
