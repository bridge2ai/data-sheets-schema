# VOICE_PEDIATRIC reconciliation report

- Label: `2026-12-16q_claude-fable-5-2-claudecode-generic-v9_rep2`
- Method: `claudecode_release` (four-phase project agent, generic-v9 prompt, BASELINE arm)
- Agent runtime: Claude Code (release); provider Anthropic; model claude-fable-5-2
- Temperature: unknown (not observed from the agent runtime)
- Source bundle: `data/release_2026-12/VOICE_PEDIATRIC_preprocessed.txt` (md5 `e7ca700ac02130da12e879be349ceb28`, 3433 lines, 15 chunks)
- Chunk manifest: `data/release_2026-12/VOICE_PEDIATRIC_preprocessed_chunks.yaml`
- Source manifest: `source_manifest_2026-12.yaml`
- Repository commit at run time: `d0bebe7a83065b337c05ae3bde500181c9d14cf9`
- Full record: `data/d4d_concatenated/claudecode_release/2026-12-16q_claude-fable-5-2-claudecode-generic-v9_rep2/VOICE_PEDIATRIC_d4d.yaml` (md5 `9ecbf47186fec2c159d454b7216f645d`)
- Core record: `data/d4d_concatenated/claudecode_release_core/2026-12-16q_claude-fable-5-2-claudecode-generic-v9_rep2/VOICE_PEDIATRIC_d4d_core.yaml` (md5 `7abeb810f840f5640de8e419ced16dd7`)
- Coverage receipt: `data/d4d_concatenated/claudecode_release_core/2026-12-16q_claude-fable-5-2-claudecode-generic-v9_rep2/VOICE_PEDIATRIC_coverage_receipt.yaml` (md5 `93767e81d8e8c23d949bacf6ee8c300c`)

This report was written before the provenance record, the `receipts check --write`
step, `runs validate` and `runs check --strict`. Their results are therefore not in
this file; they are in the provenance record beside it.

## Referent and scope

The record describes one referent: the Bridge2AI-Voice Pediatric Dataset on
PhysioNet, at its release 2.0.0. The manifest's scope declaration names this
dataset (project-level DOI 10.13026/mf9s-5r03) and declares the adult
Bridge2AI-Voice dataset related but distinct, to be expressed through
`related_datasets`. The record's `id` is the release DOI the page's own citation
uses, `doi:10.13026/3ymv-t964`; the project-level DOI is carried in
`version_access.latest_version_doi`. Both records hold to this referent.

Source ranking used (from the manifest): tier 1 the PhysioNet release page; tier 2
the PhysioNet license page, the PhysioNet data use agreement page, the IRB protocol
and the Data Transfer and Use Agreement; tier 3 the project documentation; tier 4
the NIH RePORTER page.

Passages whose subject is not the referent were kept out of the referent's own
slots:

- The project documentation's Study Metadata and Healthsheet sections state "The
  current v.2.0.0 dataset contains only adult populations" and "There are currently
  around 833 instances". They describe the adult dataset. Their de-identification
  levels, consent type, device and site descriptions, compensation amounts, Health
  Data Nexus hosting, update cadence, retention statement and discouraged uses are
  not in this record.
- The IRB protocol is the University of South Florida single-IRB protocol for the
  whole study. Only its pediatric-specific statements (vulnerable populations,
  assent and parental permission, compensation for adults only, the separate
  Canadian ethics review, the background on pediatric voice data) and its
  investigator roster were used, each attributed to the protocol and worded as the
  protocol words it.
- The Data Transfer and Use Agreement concerns the controlled-access raw audio. It
  is used only in `raw_sources`.
- The PhysioNet page footer (platform maintainer, platform grants) describes
  PhysioNet, not this dataset.

## Phase 1 — full generation

All 15 manifest chunks were read with the file-reading tool in manifest order, and
each chunk's receipt entry was written before the next chunk was read. Chunk c011
was read in two windows (lines 2441–2610 and 2611–2774) and receipted after the
second.

Receipt dispositions: 11 chunks `extracted` (c002–c009, c011–c014 less c010),
1 `redundant_with` (c010, the data use agreement page, whose terms repeat the
license page c009 and whose title is receipted from c004), 2 `nothing_relevant`
(c001 the concatenation preamble; c015 the closing clauses of the Data Transfer and
Use Agreement).

The receipt entries were written chunk by chunk before the record existed, so their
slot addresses were provisional. After the record was written, and before Phase 2,
the receipt's addresses were corrected to the record's actual paths (for list
entries, an entry-level path where one passage attests the entry), using only
chunks already read. The first strict receipt check then reported one
`snippet_adjacent_chunk` finding: a snippet for `distribution_formats[1]` filed
under c003 that sits in c002. It was moved to the c002 entry. Twelve affiliation
receipts were extended to quote the passage that defines the abbreviation "USF".
The check was re-run and passed before Phase 2 began. The original writes and the
corrections are in the run transcript.

Validation of the Phase 1 file: schema validation `No issues found`; term
validation `Validation passed`.

Process notes:

- The schema digest was saved to `.temp/vp_rep2_schema_digest.txt` and the stamp
  command's JSON to `.temp/vp_rep2_derive_stamp.json`, both in the checkout's
  untracked `.temp/` directory. These two scratch files are outside the declared
  output paths. They hold no dataset facts.
- Read-only inline Python was used to print schema class shapes, to list
  receipt pairs with no token overlap, and to count top-level slots. No helper
  script was written.
- One compound command for the stamp step was first run with its output piped to
  `head`; the pipe gave that command a non-zero status although the header line
  was written. It was re-run without a pipe and exited 0 with identical core bytes.

## Phase 2 — core derivation

The core was derived by `derive core` from the validated full record. No model
judgment was involved. The command was run three times in all: once in Phase 2,
once in Phase 4 after the Phase 3 corrections, and once with `--phase4-complete`.
The JSON it printed on the final bytes:

```json
{"derived": true, "rule": "shared slots copied from the full record; resources projected by id with full-only nested slots dropped; distributions built from file_collections (one per collection over the shared slots, total_bytes as bytes) and from each collection's File entries (one per file over the slots CoreDistribution and File share); dialect from the File entries when they agree on one value, else absent", "from": {"path": "data/d4d_concatenated/claudecode_release/2026-12-16q_claude-fable-5-2-claudecode-generic-v9_rep2/VOICE_PEDIATRIC_d4d.yaml", "md5": "9ecbf47186fec2c159d454b7216f645d"}, "identity_slots": 80, "projected_slots": ["resources"], "distribution_slots": {"collection": ["compression", "conforms_to", "conforms_to_standard", "description", "id", "name", "notes", "path", "source_caveats"], "file": ["bytes", "compression", "conforms_to", "conforms_to_standard", "description", "encoding", "format", "hash", "id", "md5", "media_type", "name", "notes", "path", "sha256", "source_caveats"]}, "conditional": {"dialect": "derived only when every File-level dialect in the full record agrees on one value"}}
```

The Phase 2 run printed the same JSON with the Phase 1 full-record md5
`a3c4863e62b685a69eb4eeda5379b2d8`.

## Phase 3 — source and provenance audit

Provenance boundary: the factual inputs read in this run were the declared bundle,
its chunk manifest and the source manifest. Structure came from the full schema and
the schema digest. No previously generated D4D record, evaluation or reconciliation
report was opened, from any arm, label or date. The directory listing made before
generation named only this run's own (then absent) output directories. The
same-run core was opened only after derivation.

Findings on the full record, each with its severity:

1. Medium. Two creator affiliations rested on a name the sources spell
   differently. The project documentation lists "Don Bolser, PhD (University of
   Florida)" and "Jennifer Sui, MD (Hospital for Sick Children)"; the release
   page's author list has "Donald Bolser" and "Jennifer Siu". Treating each pair as
   one person was an inference.
2. Low. A subpopulation presence boolean on the age entry was not stated by any
   passage. The sources say pediatric participants are grouped by age; they do not
   say the dataset identifies age groups.
3. Low. The missing-data entry for the SPARC features said the SPARC files "hold
   41,828 rows". The source gives "n=41,828" and does not say rows.
4. Low. The access-committee name stood without a statement of its reach. The
   sources name the DACO for raw audio and for access questions; for the released
   files they describe PhysioNet credentialing and a signed agreement.
5. Medium. An existing-use entry was built on the page's statement that one
   publication cites the project. A citation does not attest a use of the data.
6. Low. Omission. The sources state that the released audio data are derived
   features and that the phenotype information was collected from the participant
   or a parent or guardian, and no acquisition entry recorded either.
7. Low. Commentary. The record did not say why the PhysioNet footer's maintainer
   and grant statements are absent from it.

Counted from the seven entries above: 7 findings in total, 0 high, 2 medium,
5 low.

Corrections made to the full record (the core was not edited; it was re-derived):

- Finding 1: `creators[11].affiliations` and `creators[12].affiliations` were
  removed from the full record. Each creator keeps a caveat that quotes the
  documentation's listing. Their two receipt pairs in c006 were deleted.
- Finding 2: `subpopulations[0].subpopulation_elements_present` was removed. The
  entry's identification text is unchanged.
- Finding 3: the entry now reads "listed with n=41,828 where the other feature
  files are listed with n=41,831".
- Finding 4: a caveat was added inside the data governance object. Its other
  values are unchanged.
- Finding 5: `existing_uses` was removed from the full record. Its content, the
  citing publication's title and authors and the count of one, was relocated from
  the first existing-use entry into the repository details text of the first
  use-repository entry, with a caveat that the page does not say the publication
  used the data. The two c003 receipt pairs were re-addressed to that leaf.
- Finding 6: an acquisition methods list with two entries was added (audio
  features, marked as derived; phenotypic information, marked as reported by
  subjects), newly taken from the bundle, with receipts in c002 and c003.
- Finding 7: one sentence was added to the top-level caveat text.

Receipt edits in this phase were made inside the existing chunk entries. Besides
those named above: one pair for the first variable entry was added in c002, and six
affiliation pairs quoting the IRB protocol's institution roster were added in c011.

Other audit checks, with no change needed:

- Counts and their units: 41,831 is a count of recordings and 656 a count of
  participants, both for release 2.0.0. The release notes' own arithmetic (299
  retained plus 357 new gives 656) agrees with the stated total. The record states
  no figure of its own computation.
- Status and tense: the Synapse availability of raw audio, the later-version
  additions, the IRB protocol's assent procedure and its compensation statement are
  each worded as the source words them (future or planned), and the differing
  tenses of the release page and the documentation about Synapse are recorded in a
  caveat.
- Source disagreement: for one creator the IRB protocol gives "Mount Sinai
  Hospital (MSH)" and the documentation gives "Sinai Health". The IRB protocol is
  ranked higher and its name is used, with the disagreement recorded in that
  creator's caveat. The eligibility criterion of 2 to 18 years and the description
  of released participants as aged 2–17 are compatible and both are kept.
- Grant numbers: the release page acknowledges 3OT2OD032720-01S1; the NIH RePORTER
  page in the bundle is for 3OT2OD032720-01S3. They are different supplement
  suffixes of one core number, not a conflict. The first is recorded as a grant;
  the second is mentioned only in a caveat.
- Principal investigators: the data use agreement names Yael Bensoussan and Olivier
  Elemento as the consortium's Principal Investigators, and the IRB protocol and
  the NIH RePORTER page name Yael Bensoussan. Both are recorded as Person objects
  with ids minted on the record's id, since no ORCID is stated for either.
- Enumerations: the collection type on the features collection rests on the
  sentence about code that preprocesses raw audio into the feature files; the
  phenotype and top-level collections carry no collection type. The data use
  permission rests on "exclusively for non-commercial research purposes". The
  confidentiality level rests on "This is a restricted-access resource". The
  related-dataset type is `references`, because the release page points to the
  adult dataset and no passage names a formal relation; a caveat says so.
- No publisher identifier is recorded: the sources name PhysioNet with an RRID,
  whose prefix the schema does not declare, and state no URL for the platform
  itself. No raw data format, collection timeframe, maintainer, erratum, split,
  bias, limitation or sensitive-element entry is recorded, because no passage
  about this dataset states one.
- Instance term slots use B2AI_TOPIC:36 (Voice) and B2AI_SUBSTRATE:30 (Parquet)
  from the profile's registry; the term validator accepts both.

After the corrections: schema validation `No issues found`; term validation
`Validation passed`; strict receipt check passed.

## Phase 4 — re-derivation, checks, completion stamp

- Re-derivation from the corrected full record: succeeded; the derived core
  validates.
- Pair checker: `PASS: 80 schema-identical slots; projected slots=['resources'];
  per-record slots (exempt, must differ)=['conforms_to_class',
  'conforms_to_schema']`, with one warning, `semantic-review-required` on
  `file_collections` and `distributions` (40 deterministic matches: 3 at collection
  level, 37 at nested resource level; no unmatched core distributions).
- Grounding check: distinct identifiers grounded 2, minted fragments 47, absent 0.
- Full record: schema `No issues found`; terms `Validation passed`.
- Core record after the `--phase4-complete` stamp: header line 16 reads
  `# Phase 4 reconciliation: completed`; schema `No issues found`; terms
  `Validation passed`. The stamp did not change the projected data.
- Strict receipt check on the final bytes: `chunks 15/15 reviewed · snippets
  430/430 verified (4 bearing on no token of their value) (26 entry receipt(s)
  overlapping one leaf) · slots 553/553 with a receipt (67 exempt)`, exit 0.
- Scope check: `2 record(s) checked against the declaration`; `none is about a
  dataset its project declares distinct`; exit 0.

The four receipt pairs with no token overlap are reported diagnostics, reviewed
here: the two instance term codes (a code shares no token with the sentence that
names voice or Parquet), the collection type `processed_data` (the sentence says
"preprocess"), and the funder name beside the sentence that abbreviates it "NIH"
(a second pair quotes the spelled-out name). The entry receipts that overlap one
leaf are file and variable entries receipted by the line naming the file or
column; the entry's format and type leaves are read from the file name, as the
rules allow.

The reconcile step ran once: no checker finding required a change to the full
record, so there was no fix-and-re-derive loop and no repair phase.

## Claims

| Slot | Action | Reason |
|---|---|---|
| `existing_uses` | Removed | the page attests a citation, not a use of the data |
| `creators[11].affiliations` | Removed | the source spells the person's name differently |
| `creators[12].affiliations` | Removed | the source spells the person's surname differently |
| `subpopulations[0].subpopulation_elements_present` | Removed | no passage states that the dataset identifies age groups |

All four removals were made in the full record in Phase 3. The core carries none of
them because it was re-derived afterwards.

## Semantic review

- `file_collections` ↔ `distributions` (the pair checker's
  `semantic-review-required` warning): the 3 collections and 37 files of the full
  record appear as 40 core distributions with the same ids, names, paths, formats,
  media types and descriptions; nothing in the core is unmatched. reviewed:
  consistent
- Counts and sizes against the entries beneath them: neither record states a total
  file count, a total size, a per-collection file count or a per-file size, because
  the bundle states none, so there is no total to compare with its parts. The
  feature data dictionaries other than the one named example are described in
  prose and not listed, and the collection states no count that would imply
  otherwise. reviewed: consistent
- `dialect` and `is_tabular` against the files: no file carries a dialect, the
  core derives none, and neither record states whether the dataset is tabular.
  reviewed: consistent
- Historical versus current release: every count, file and layout statement in the
  referent's own slots is for release 2.0.0. Facts about v1.1 and v1.0 appear only
  as version history in `version_access`, in the recomputation and REDCap entries
  where the source itself contrasts the versions, and in one variable description
  that explains the mapping between versions. reviewed: consistent

## Files changed

- Written: the full record, the core record, the coverage receipt and this report,
  at the paths listed at the top.
- Scratch, outside the declared outputs: `.temp/vp_rep2_schema_digest.txt`,
  `.temp/vp_rep2_derive_stamp.json`.
- To be written after this report: the provenance record and the claim-receipt
  sidecar that `receipts check --write` places beside it.

## Commands

Run from the checkout root, in this order (repeats omitted where the command and
its inputs were unchanged):

```bash
.venv/bin/python -m data_sheets_schema.cli agents playbook --relative-toolchain
.venv/bin/python -m data_sheets_schema.cli bundle chunk --bundle data/release_2026-12/VOICE_PEDIATRIC_preprocessed.txt --chunk-manifest data/release_2026-12/VOICE_PEDIATRIC_preprocessed_chunks.yaml --manifest source_manifest_2026-12.yaml --check --strict
.venv/bin/python -m data_sheets_schema.cli download scope --manifest source_manifest_2026-12.yaml --project VOICE_PEDIATRIC
.venv/bin/python -m data_sheets_schema.cli --manifest source_manifest_2026-12.yaml download priority --project VOICE_PEDIATRIC
.venv/bin/python -m data_sheets_schema.cli --manifest source_manifest_2026-12.yaml schema digest --class Dataset
.venv/bin/python -c 'from linkml.validator.cli import cli; cli()' -s src/data_sheets_schema/schema/data_sheets_schema_all.yaml -C Dataset data/d4d_concatenated/claudecode_release/2026-12-16q_claude-fable-5-2-claudecode-generic-v9_rep2/VOICE_PEDIATRIC_d4d.yaml
.venv/bin/python -c 'from linkml_term_validator.cli import main; main()' validate-data data/d4d_concatenated/claudecode_release/2026-12-16q_claude-fable-5-2-claudecode-generic-v9_rep2/VOICE_PEDIATRIC_d4d.yaml --schema src/data_sheets_schema/schema/data_sheets_schema_all.yaml --target-class Dataset
.venv/bin/python -m data_sheets_schema.cli --manifest source_manifest_2026-12.yaml receipts check --method claudecode_release --label 2026-12-16q_claude-fable-5-2-claudecode-generic-v9_rep2 --project VOICE_PEDIATRIC --bundle data/release_2026-12/VOICE_PEDIATRIC_preprocessed.txt --chunk-manifest data/release_2026-12/VOICE_PEDIATRIC_preprocessed_chunks.yaml --strict
.venv/bin/python -m data_sheets_schema.cli derive core --full data/d4d_concatenated/claudecode_release/2026-12-16q_claude-fable-5-2-claudecode-generic-v9_rep2/VOICE_PEDIATRIC_d4d.yaml --out data/d4d_concatenated/claudecode_release_core/2026-12-16q_claude-fable-5-2-claudecode-generic-v9_rep2/VOICE_PEDIATRIC_d4d_core.yaml
.venv/bin/python -m data_sheets_schema.d4d_pair_consistency --full data/d4d_concatenated/claudecode_release/2026-12-16q_claude-fable-5-2-claudecode-generic-v9_rep2/VOICE_PEDIATRIC_d4d.yaml --core data/d4d_concatenated/claudecode_release_core/2026-12-16q_claude-fable-5-2-claudecode-generic-v9_rep2/VOICE_PEDIATRIC_d4d_core.yaml
.venv/bin/python -c "<the playbook's grounding check_run program, with this run's full, core and bundle paths>"
.venv/bin/python -m data_sheets_schema.cli derive core --full data/d4d_concatenated/claudecode_release/2026-12-16q_claude-fable-5-2-claudecode-generic-v9_rep2/VOICE_PEDIATRIC_d4d.yaml --out data/d4d_concatenated/claudecode_release_core/2026-12-16q_claude-fable-5-2-claudecode-generic-v9_rep2/VOICE_PEDIATRIC_d4d_core.yaml --phase4-complete
.venv/bin/python -c 'from linkml.validator.cli import cli; cli()' -s src/data_sheets_schema/schema/data_sheets_schema_core_all.yaml -C CoreDataset data/d4d_concatenated/claudecode_release_core/2026-12-16q_claude-fable-5-2-claudecode-generic-v9_rep2/VOICE_PEDIATRIC_d4d_core.yaml
.venv/bin/python -c 'from linkml_term_validator.cli import main; main()' validate-data data/d4d_concatenated/claudecode_release_core/2026-12-16q_claude-fable-5-2-claudecode-generic-v9_rep2/VOICE_PEDIATRIC_d4d_core.yaml --schema src/data_sheets_schema/schema/data_sheets_schema_core_all.yaml --target-class CoreDataset
.venv/bin/python -m data_sheets_schema.cli download scope --manifest source_manifest_2026-12.yaml --project VOICE_PEDIATRIC --check --record data/d4d_concatenated/claudecode_release/2026-12-16q_claude-fable-5-2-claudecode-generic-v9_rep2/VOICE_PEDIATRIC_d4d.yaml --record data/d4d_concatenated/claudecode_release_core/2026-12-16q_claude-fable-5-2-claudecode-generic-v9_rep2/VOICE_PEDIATRIC_d4d_core.yaml --strict
```

## Final results

- Full record: valid against `Dataset` (schema and terms); 52 top-level slots;
  1211 lines.
- Core record: valid against `CoreDataset` (schema and terms); 49 top-level slots;
  926 lines; header carries `# Sources:` naming the same-run full record and
  `# Phase 4 reconciliation: completed`.
- Pair checker: PASS, no errors.
- Grounding: 0 absent identifiers.
- Receipts: 15/15 chunks, 430/430 snippets verified, 553/553 receiptable slots
  with a receipt.
- Scope: in scope.
- Phase 3: 7 findings (2 medium, 5 low), all corrected in the full record.
- Phase 4: no repair phase.

Line and slot counts are informational, not a quality measure.

Unverified by any check in this run: that the two `nothing_relevant` chunks hold
nothing the record should carry, and that each verified snippet supports the value
it is filed under. Both were judged by the generating agent only.
