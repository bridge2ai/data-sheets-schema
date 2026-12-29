# CM4AI reconciliation report

Label: `2026-12-29a_claude-fable-5-2-claudecode-generic-v9_rep2`
Method: `claudecode_release` (four-phase project agent, generic-v9 prompt, BASELINE arm)
Runtime / provider / model: Claude Code (release) / Anthropic / claude-fable-5-2
Temperature: unknown (not observed from the agent runtime). Token usage and
reasoning effort were not observed by the agent and are not stated here.

Files:

- Full: `data/d4d_concatenated/claudecode_release/2026-12-29a_claude-fable-5-2-claudecode-generic-v9_rep2/CM4AI_d4d.yaml`
- Core: `data/d4d_concatenated/claudecode_release_core/2026-12-29a_claude-fable-5-2-claudecode-generic-v9_rep2/CM4AI_d4d_core.yaml`
- Receipt: `data/d4d_concatenated/claudecode_release_core/2026-12-29a_claude-fable-5-2-claudecode-generic-v9_rep2/CM4AI_coverage_receipt.yaml`
- Report: this file

Inputs: bundle `data/release_2026-12/CM4AI_preprocessed.txt` (md5
`984196af408e35a386d939f39778667c`, 28 chunks), chunk manifest
`data/release_2026-12/CM4AI_preprocessed_chunks.yaml`, source manifest
`source_manifest_2026-12.yaml`, and the two schema files. No previously
generated D4D record, evaluation or reconciliation report was read.

## Referent

The declared scope names one referent, "CM4AI (Cell Maps for Artificial
Intelligence) dataset" (`https://cm4ai.org/`), declares no related-but-distinct
dataset, and notes that the four Dataverse records in the bundle are releases
of this dataset. The record holds to that choice in both files:

- the record `id` is `https://cm4ai.org/`; the top-level slots describe the
  dataset in its current state, which is the June 2026 Data Release (Beta);
- the four Dataverse records are `resources`, each identified by its DOI as a
  `doi:` CURIE; the three earlier releases carry their own file collections;
- the top-level `file_collections` lists the ten files of the current release,
  so the core's `distributions` describe what is currently distributed; the
  June 2026 entry under `resources` does not repeat those files;
- no top-level `doi` is given, because each DOI in the bundle names one
  release and none names the release series;
- the Nature publication in the bundle reports a U2OS cell map whose data it
  places in other repositories. No passage states what relation that map has
  to this dataset, so it is not a `related_datasets` entry and none of its
  U2OS figures fill a slot of this record; the article is listed once under
  `external_resources`.

Labels minted for parts of this dataset (file collections, files, the two
subsets) are fragments on the record's own id, `https://cm4ai.org/`. Persons
are identified by the ORCID the bundle states. Two person ids rest on an
identity reading the bundle does not spell out, and each carries a
`source_caveats` saying so: the Data Governance Committee contact "Jillian
Parker" is given the ORCID listed for author "Parker J" (UC San Diego), and
the project-site contact "Swathi Thaker" the ORCID listed for author "Thaker
S" (University of Alabama at Birmingham).

## Phase 1 - full record and coverage receipt

All 28 chunks were read with the file-reading tool and each has one receipt
entry. Departures from the written order, stated as they happened:

- c013 and c014 were read in one window, as were c021 and c022; c025 was read
  before the c024 entry was saved (the first save attempt failed on an
  ambiguous edit anchor). In each case both entries were written before the
  next chunk was read.
- The receipt was first written against a provisional slot layout. After the
  record was written, the first strict receipt check verified all 333
  snippets and reported 6 paths not in the record, 2 paths off by one index,
  1 addressing slip and 94 receiptable leaves without a receipt. The receipt
  was then rewritten once, keeping an entry for every chunk, to carry the
  final addresses and passage-level snippets for the file tables. This is the
  Phase 1 correction loop; the original writes remain in the transcript.
- Before that second check, per-collection `file_count` values under the
  three earlier releases and the label "Release-level files" on two
  collections were taken out of the full record: they were this record's own
  counts and wording, with no passage to receipt them. The top-level
  `file_count` and `total_file_count` (10), which the source states, stayed.

Receipt check before Phase 2: chunks 28/28 reviewed, snippets 399/399
verified, slots 601/601 with a receipt (71 exempt), exit 0.

Chunk dispositions: 18 `extracted` (c002, c003, c007, c008, c010, c011, c012,
c014, c015, c016, c017, c018, c020, c021, c023, c024, c026, c027) and 10
`nothing_relevant` (c001, c004, c005, c006, c009, c013, c019, c022, c025,
c028).

## Phase 2 - core derivation

The core was derived by `derive core` from the validated full record; no
model wrote any core value. The command printed, on the final derivation:

```json
{"derived": true, "rule": "shared slots copied from the full record; resources projected by id with full-only nested slots dropped; distributions built from file_collections (one per collection over the shared slots, total_bytes as bytes) and from each collection's File entries (one per file over the slots CoreDistribution and File share); dialect from the File entries when they agree on one value, else absent", "from": {"path": "data/d4d_concatenated/claudecode_release/2026-12-29a_claude-fable-5-2-claudecode-generic-v9_rep2/CM4AI_d4d.yaml", "md5": "018e0c14b41d27a4372cf20eb7dadda7"}, "identity_slots": 80, "projected_slots": ["resources"], "distribution_slots": {"collection": ["compression", "conforms_to", "conforms_to_standard", "description", "id", "name", "notes", "path", "source_caveats"], "file": ["bytes", "compression", "conforms_to", "conforms_to_standard", "description", "encoding", "format", "hash", "id", "md5", "media_type", "name", "notes", "path", "sha256", "source_caveats"]}, "conditional": {"dialect": "derived only when every File-level dialect in the full record agrees on one value"}}
```

The first derivation (before Phase 3) read the full record at md5
`17dbdfab1cf7395549fe16f4134568d2`; the two later derivations read the
corrected record at md5 `018e0c14b41d27a4372cf20eb7dadda7`.

## Phase 3 - source and provenance audit

Provenance: the read history of this run contains the bundle, the chunk
manifest, the source manifest, the two schemas, the playbook, the provenance
guard, the uniform rules and this run's own outputs. No earlier D4D record,
evaluation or report was opened. Directory names of another label were
visible in the initial repository status; no file under them was read.

Source conflicts and how each was handled (all recorded in the full record's
`source_caveats`):

| Subject | Sources | Handling |
|---|---|---|
| Date of the June 2026 release | data release page (documentation, tier 2): "Released on: June 17, 2025"; Dataverse record (data resource, tier 1): Publication Date 2026-06-17 | Genuine conflict on one date; the higher-ranked Dataverse value is stated and the disagreement recorded |
| Collaborating institutions | data release page lists UT Austin; March 2025 release description does not | Different dates, not shown to be a conflict; the page's list is stated and the difference noted |
| Project end | NIH RePORTER: 2026-08-31 for project 3OT2OD032742-01S2; release records: "end of the project in November 2026" | Possibly different subjects (award record, maintenance plan); both kept, neither preferred |
| Proteins imaged by IF | 563 (March 2025 file descriptions), 464 (June 2025 revision, October 2025), 523 (data release page) | Release-scoped observations, each kept with its release; no count stated for the June 2026 images, whose files carry no description |
| AP-MS availability | data release page: "coming soon"; June 2026 release: AP-MS data listed | Each stated with its source; the release record governs the release's content |

Findings (7, counted from the entries below): 4 omissions back-ported, 3
corrections, 0 unsupported assertions found.

1. Omission. The embargo on perturb-seq data and the "temporary
   pre-publication embargo" statement were only in `known_limitations` and a
   resource description. Back-ported to `confidential_elements[0]`, receipt
   in c026.
2. Omission. The cell-line groups the current release distinguishes
   (MDA-MB-468 by treatment; KOLF2.1J by differentiation state) had no
   structured home. Back-ported to `subpopulations[0]` and
   `subpopulations[1]`, receipts in c026. No presence boolean or distribution
   is asserted.
3. Omission. The Dataverse terms' citation norm was missing. Added as one
   sentence of `license_and_use_terms.license_terms`, receipt in c027.
4. Omission. The release record's Production Location was missing. Added as
   one sentence of `description`, receipt in c027.
5. Correction. `data_governance.access_review_process` said the Code of
   Conduct was "developed for" the Bridge2AI Data Sharing and Dissemination
   Working Group; the passage says that working group was developing it.
   Reworded to the passage's reach.
6. Correction (slot filling). The 2024 statement that a Data Access Committee
   "will supervise" distribution matters sat in `data_governance.notes`; it
   is narrative and now sits in `data_governance.description`, in the future
   tense the source uses, receipt in c012.
7. Correction (scope qualifier). `conforms_to` and `distribution_formats[1]`
   state RO-Crate packaging on the strength of the May 2024 preprint and the
   March 2025 release description; the June 2026 record does not restate it.
   That limit is now written in the top-level `source_caveats` and in
   `distribution_formats[1].source_caveats`.

Checked and left unchanged:

- `preprocessing_strategies[0]` describes the MuSIC integration pipeline from
  the preprint and says in its own value that the June 2026 release does not
  include computed cell maps. `labeling_strategies` is empty for the same
  reason: the annotation the preprint describes applies to cell maps the
  releases do not carry.
- `ethical_reviews[0]` records who the release lists under "Ethical Review"
  and asserts no approval or completed review.
- `principal_investigator` sits on one creator and rests on NIH RePORTER's
  "Principal investigator: IDEKER, TREY"; no other person is given the title.
- Enumerations: `data_use_permission: no_commercial_use` rests on the license
  name and its NonCommercial term. `limitation_type`, `bias_type`,
  `collection_type` and maintainer `role` are empty because no passage states
  those categories. File `format`, `media_type`, `file_type` and
  `compression` are read from the file names and the type the page lists.
- "FDA Regulated: No" is a stated absence; it is kept in `source_caveats` and
  fills no slot. `regulatory_restrictions`, `errata` and `raw_data_format`
  are empty.
- The June 2025 release reports 21 files and the capture shows 10; the ten
  are listed and the gap is stated in that resource's `source_caveats`.
- Sizes are given by the source in KB, MB and GB; no byte counts are derived,
  so `bytes`, `total_bytes` and `total_size_bytes` are empty.

After the corrections: schema validation and term validation of the full
record passed; receipt check chunks 28/28, snippets 409/409 verified, slots
607/607 with a receipt (71 exempt), exit 0. Five snippets are reported as
bearing on no token of their value; each was read against its slot
(`preprocessing_strategies[1].preprocessing_details`, `funders[1].description`,
`instances[0].data_substrate`, `data_collectors[1].role`, `status`) and each
passage is about the value it sits under.

## Phase 4 - re-derivation, checks, report

- Core re-derived from the corrected full record; pair checker: PASS, 80
  schema-identical slots, projected slots `resources`, one
  `semantic-review-required` warning.
- Grounding: 43 identifiers grounded, 0 absent, 0 reported as minted
  fragments.
- Scope check: 2 records checked, neither is about a dataset the project
  declares distinct.
- Schema and term validation passed for both records; the core was then
  re-derived with the completion flag, which wrote the
  `# Phase 4 reconciliation: completed` header line, and validated again.
- No checker finding required a change, so no repair phase ran.

Top-level slot counts (informational): full 48, core 47. Full-only:
`citation`, `file_collections`, `subsets`, `total_file_count`. Core-only:
`conforms_to_class`, `conforms_to_schema`, `distributions`.

## Claims

No slots were removed.

## Semantic review

- `file_collections` <-> `distributions` (the pair checker's warning): the core's 11 distributions are the one top-level file collection and its ten files, in the same order and with the same ids, names, formats, media types and hashes; all describe the June 2026 release. reviewed: consistent
- Counts and sizes against the entries beneath them: `total_file_count` 10 and `file_collections[0].file_count` 10 match the ten file entries; resource-level `total_file_count` values are 6 with 6 files listed, 21 with 10 listed (the capture's partial page, stated in `source_caveats`), 8 with 8 listed, and 10 for the current release whose files are the top-level collection; no byte totals are stated anywhere. reviewed: consistent
- `dialect` and `is_tabular` against the files: neither is populated in either record; every listed file is a ZIP, JSON or HTML file and no passage states a dialect or a tabular layout. reviewed: consistent
- Historical versus current release: top-level slots describing the release (version, status, citation, files, intended uses, limitations, biases, prohibited clinical use, governance contacts) come from the June 2026 record; the March 2025, June 2025 and October 2025 records appear only under `resources` and as dated statements inside values that name them (collector laboratories, staining channels, copyright years, RO-Crate packaging). reviewed: consistent

## Files changed

Only the four files listed at the top were written, plus the provenance
record the recorder writes beside them. A scratch copy of the executable
playbook view was written under `.temp/` at the start of the run and deleted
immediately; nothing else outside the output directories was touched. The
Phase 3 corrections to the full record were applied with one inline
string-replacement program rather than the file-editing tool; every receipt
write used the file-writing tools.

## Commands

All run from the checkout root with `.venv/bin/python`:

- `-m data_sheets_schema.cli agents playbook --relative-toolchain`
- `-m data_sheets_schema.cli bundle chunk --bundle ... --chunk-manifest ... --manifest source_manifest_2026-12.yaml --check --strict` (current, 28 canonical chunks)
- `-m data_sheets_schema.cli download scope --manifest source_manifest_2026-12.yaml --project CM4AI`
- `-m data_sheets_schema.cli --manifest source_manifest_2026-12.yaml download priority --project CM4AI`
- `-m data_sheets_schema.cli schema digest --class Dataset --manifest source_manifest_2026-12.yaml`
- `-c 'from linkml.validator.cli import cli; cli()' -s <full schema> -C Dataset <full>` (4 runs, all clean)
- `-c 'from linkml_term_validator.cli import main; main()' validate-data <file> --schema <schema> --target-class <class>` (full 3 runs, core 1 run, all passed)
- `-m data_sheets_schema.cli --manifest source_manifest_2026-12.yaml receipts check --method claudecode_release --label <label> --project CM4AI --bundle ... --chunk-manifest ... --strict` (3 runs: exit 1, exit 0, exit 0)
- `-m data_sheets_schema.cli derive core --full <full> --out <core>` (2 runs), then once more with `--phase4-complete`
- `-c 'from linkml.validator.cli import cli; cli()' -s <core schema> -C CoreDataset <core>` (2 runs, clean)
- `-m data_sheets_schema.d4d_pair_consistency --full <full> --core <core>` (2 runs, PASS)
- the registered grounding program (`check_run`) and the registered report-claims program (`check_report`)
- `-m data_sheets_schema.cli download scope ... --check --record <full> --record <core> --strict`
- read-only inline inspections of the schema (class slots, patterns) and of the receipt block (`receipts.block_for`) to list unreceipted leaves

## Final results

- Full record: schema validation passed, term validation passed.
- Core record: schema validation passed, term validation passed, header
  carries `# Sources:` and `# Phase 4 reconciliation: completed`.
- Pair consistency: PASS. Grounding: 0 absent. Scope: in scope.
- Receipt: 28/28 chunks, 409/409 snippets, 607/607 receiptable slots.
- Reconciliation outcome: 7 Phase 3 findings, all resolved in the full record
  with receipts; no repair phase.
