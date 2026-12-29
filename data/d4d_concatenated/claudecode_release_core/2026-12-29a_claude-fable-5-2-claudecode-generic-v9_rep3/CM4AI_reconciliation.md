# CM4AI reconciliation report

- Version label: 2026-12-29a_claude-fable-5-2-claudecode-generic-v9_rep3
- Arm: BASELINE (input documents only)
- Mode: four-phase project agent, generic-v9 prompt
- Agent runtime: Claude Code (release); provider Anthropic; model claude-fable-5-2
- Temperature: unknown (not observed from the agent runtime)
- Source bundle: data/release_2026-12/CM4AI_preprocessed.txt (md5 984196af408e35a386d939f39778667c)
- Chunk manifest: data/release_2026-12/CM4AI_preprocessed_chunks.yaml (28 chunks, reported current under the selected rule)
- Source manifest: source_manifest_2026-12.yaml
- Full record: data/d4d_concatenated/claudecode_release/2026-12-29a_claude-fable-5-2-claudecode-generic-v9_rep3/CM4AI_d4d.yaml (md5 3fc9c488da44117605168af016cc4048)
- Core record: data/d4d_concatenated/claudecode_release_core/2026-12-29a_claude-fable-5-2-claudecode-generic-v9_rep3/CM4AI_d4d_core.yaml (md5 7f4357b84bc84c931fb28000bb3e57b3)
- Coverage receipt: data/d4d_concatenated/claudecode_release_core/2026-12-29a_claude-fable-5-2-claudecode-generic-v9_rep3/CM4AI_coverage_receipt.yaml

## Referent

The declared scope names one referent, the CM4AI (Cell Maps for Artificial Intelligence)
dataset, identified by https://cm4ai.org/, and declares no related-but-distinct dataset. The
scope note says the Dataverse releases in the bundle are releases of this dataset.

The record therefore describes the dataset as a release series and holds to that in both
records:

- The record's own identifier is https://cm4ai.org/.
- Each dated data release is one entry under resources, identified by its own DOI, with its
  version, dates, citation and file inventory. Five releases are listed: the release the May 2024
  preprint cites (10.18130/V3/DXWOS5) and the March 2025, June 2025, October 2025 and June 2026
  Dataverse releases.
- Top-level slots describe the series and take their current state from the June 2026 release
  (ranked highest by the manifest and not superseded) and the project website. Statements taken
  from the May 2024 preprint or from an earlier release are dated in the value that uses them.
- A fact about one release stays with that release.

The Nature article in the bundle describes a U2OS cell map built from that study's own data. It
does not name CM4AI and states no fact about the data releases. Its passages are used for one
external resource entry that names the article and its funding acknowledgement, and for nothing
else. No related dataset entry was written for the U2OS map because no passage states what its
relation to this dataset is.

## Phase 1 - full record

- All 28 chunks were read with the file-reading tool in manifest order, and each has one receipt
  entry.
- Schema validation and term validation passed.
- The strict receipt check passed before Phase 2: 28 of 28 chunks reviewed, 332 of 332 snippets
  verified, 618 of 618 receiptable slots with a receipt, 63 exempt.

Deviations from the Phase 1 protocol, stated plainly:

- The entry for chunk c017 was written after chunk c018 had been read. The first write of the
  c017 entry failed on a non-unique match, and the c018 read had been issued in the same step.
  Every other entry was written before the next chunk was read.
- Entries were written with provisional slot paths while reading. After the full record was
  written the receipt was rewritten once so that every path names the final record structure,
  and the dispositions of chunks c002, c005, c007, c008, c021 and c024 were revised to match what
  the record uses. Every snippet comes from a chunk already read. This is the Phase 1 correction
  loop; it does not repair the order deviation above.

## Phase 2 - core derivation

The core was derived by the registered command from the validated full record. Output of the
first derivation:

```json
{"derived": true, "rule": "shared slots copied from the full record; resources projected by id with full-only nested slots dropped; distributions built from file_collections (one per collection over the shared slots, total_bytes as bytes) and from each collection's File entries (one per file over the slots CoreDistribution and File share); dialect from the File entries when they agree on one value, else absent", "from": {"path": "data/d4d_concatenated/claudecode_release/2026-12-29a_claude-fable-5-2-claudecode-generic-v9_rep3/CM4AI_d4d.yaml", "md5": "d80462567b139b78c70ac6cf2d0410eb"}, "identity_slots": 80, "projected_slots": ["resources"], "distribution_slots": {"collection": ["compression", "conforms_to", "conforms_to_standard", "description", "id", "name", "notes", "path", "source_caveats"], "file": ["bytes", "compression", "conforms_to", "conforms_to_standard", "description", "encoding", "format", "hash", "id", "md5", "media_type", "name", "notes", "path", "sha256", "source_caveats"]}, "conditional": {"dialect": "derived only when every File-level dialect in the full record agrees on one value"}}
```

The derived core passed schema validation and term validation.

## Phase 3 - source and provenance audit

### Provenance boundary

- Files read for facts: the declared bundle only.
- Files read for structure and procedure: the provenance guard, the executable playbook view, the
  uniform rules, the full-generation method file, the chunk manifest, the selected source
  manifest, the schema digest, the full schema, and the receipt and report checker sources (for
  the receipt shape and the claim forms).
- No previously generated D4D record, evaluation or reconciliation report was opened. The names
  of two sibling output directories and of earlier launch files were visible in directory
  listings; none was opened.

### Findings

Eight findings were recorded. Two are medium (F1, F8) and six are low (F2 to F7). All eight were
corrected in the full record, each with a receipt.

| ID | Severity | Kind | Finding | Correction |
|---|---|---|---|---|
| F1 | medium | mis-scoped assertion | RO-Crate conformance was asserted at the top level for the whole series. Its support is a statement in the March 2025 release and one in the 2024 preprint; the June 2026 release page does not restate it. | Relocated from the top level to the March 2025 release entry, where it is stated. Receipt in c018. |
| F2 | low | omission | The recommended citation of the latest release sat only under the June 2026 release entry; the top-level citation was empty. | Top-level citation added from the June 2026 release page. Receipt in c026. |
| F3 | low | structured placement | The June 2025 release states that its published version includes corrections to ro-crate metadata; this sat only in that release's description. | An erratum entry was added under the June 2025 release. Receipt in c020. |
| F4 | low | omission | The data release page states that the datasets focus on chromatin modifiers, metabolic enzymes and other proteins linked to cancer, neuropsychiatric and cardiac disorders; the record omitted it. | Added to the top-level description. Receipt in c016. |
| F5 | low | omission | The 2024 preprint's statement that input data streams are integrated by the MuSIC pipeline and that output cell maps are packaged in RO-Crate format was omitted. | Added to the top-level description, attributed to the preprint and dated. Receipts in c010. |
| F6 | low | omission | The 2024 preprint's statement about the Code of Conduct for Bridge2AI Open House access was omitted. | Added to the data governance description. Receipt in c012. |
| F7 | low | attribution | The two copyright statements were attributed to the 2024 preprint alone, though the March 2025 release states both. | Attribution widened to both sources. Receipt in c018. |
| F8 | medium | unsupported negative | The external resource entry for the Nature article said its data sit outside the CM4AI data releases, a negative the article does not state. | Replaced by the list of locations the article's data availability statement names. Receipts in c005. |

The top-level evidence commentary was updated to match F1, F2 and F8.

### Reviewed and retained

These were examined and left as written. Each rests on a judgment a reviewer may want to check.

- **Affiliation names beside an identifier.** For five authors the June 2026 release gives the
  affiliation only as https://ror.org/0153tk833. The record adds the name University of
  Virginia, which the October 2025 release states for the same five authors, and says so in each
  entry's evidence commentary. No single passage states the name and the identifier together.
- **Identifier of the governance contact.** The June 2026 release names Jillian Parker, with a
  UC San Diego address, as the Data Governance Committee contact, and lists an ORCID for author
  Parker J of UC San Diego. The record uses that ORCID for the contact and states in the entry
  that the match rests on surname, initial and institution.
- **Ethical review entries.** The June 2026 release lists two people under the heading Ethical
  Review. The record enters each as a contact person and asserts no review outcome, date or
  reviewing body.
- **Principal investigator.** Recorded from the NIH RePORTER record, which uses that title for
  Trey Ideker; the ORCID is the one the June 2026 release lists for author Ideker T.
- **Funders named only by the preprint.** The Bridge Center award and the Frederick Thomas Fund
  are named in the preprint's acknowledgements as funding the work the preprint presents. Both
  are kept under funders with that attribution.
- **Instance counts.** The four figures come from the Data Insights block of the project pages.
  The label-then-figure order is unambiguous on the data release page. The pages give no as-of
  date.
- **Processing pipeline.** The MuSIC pipeline and the FAIRSCAPE packaging are described in the
  description and not as preprocessing or annotation steps of the released files, because the
  June 2026 release states that computed cell maps are not included in it.
- **Regulatory statement.** The June 2026 release states that the data are not FDA regulated.
  No regulatory restriction entry was written; the statement is kept in the evidence commentary.

### Source disagreements

- **Release date of the June 2026 release.** The data release page (documentation, tier 2) shows
  Released on June 17, 2025 under the label June 2026 Data Release (Beta). The Dataverse record
  (data resource, tier 1) states Publication Date 2026-06-17. The higher-ranked value is
  recorded and the disagreement is stated in that release's evidence commentary.
- **Project end.** The NIH RePORTER record gives a project end of 2026-08-31; the June 2026
  release places the end of the project in November 2026. The two may concern different things
  (an award record and the project). Both are kept, with the uncertainty stated.
- **Collaborating institutions.** The data release page lists UT Austin; the March 2025 release
  does not. The observations are from different dates and are both compatible; the current page
  is stated.
- **Proteins imaged.** The data release page gives IF images for 523 proteins; the image archive
  descriptions give 464 (June 2025, October 2025) and 563 (March 2025). The figures come from
  different listings and dates and are kept as stated.

### Known gaps in the evidence

- The June 2025 release page states 21 files; the capture shows the first 10. The other 11 are
  not in the bundle and are not recorded.
- The June 2026 release page gives no description for any of its files.
- The page sizes are displayed in rounded units, so no byte counts are recorded.
- The link targets of the external data links were not captured; only their labels are.
- The bundle does not state whether the May 2024 Data Release in the project page's archive list
  is the deposit the preprint cites.

After the corrections the full record passed schema validation and term validation, and the
strict receipt check passed: 28 of 28 chunks reviewed, 340 of 340 snippets verified, 620 of 620
receiptable slots with a receipt, 63 exempt. The checker also reported two diagnostics that are
not gated: 3 snippets bearing on no token of their value, and 1 entry receipt overlapping one
leaf.

## Phase 4 - re-derivation, checks, report

### Re-derivation

The core was re-derived from the corrected full record. Output of the final derivation:

```json
{"derived": true, "rule": "shared slots copied from the full record; resources projected by id with full-only nested slots dropped; distributions built from file_collections (one per collection over the shared slots, total_bytes as bytes) and from each collection's File entries (one per file over the slots CoreDistribution and File share); dialect from the File entries when they agree on one value, else absent", "from": {"path": "data/d4d_concatenated/claudecode_release/2026-12-29a_claude-fable-5-2-claudecode-generic-v9_rep3/CM4AI_d4d.yaml", "md5": "3fc9c488da44117605168af016cc4048"}, "identity_slots": 80, "projected_slots": ["resources"], "distribution_slots": {"collection": ["compression", "conforms_to", "conforms_to_standard", "description", "id", "name", "notes", "path", "source_caveats"], "file": ["bytes", "compression", "conforms_to", "conforms_to_standard", "description", "encoding", "format", "hash", "id", "md5", "media_type", "name", "notes", "path", "sha256", "source_caveats"]}, "conditional": {"dialect": "derived only when every File-level dialect in the full record agrees on one value"}}
```

### Checks

| Check | Result |
|---|---|
| Pair consistency | PASS: 80 schema-identical slots; projected slots: resources. No error and no warning was emitted. |
| Identifier grounding | 44 distinct identifiers grounded in the bundle, 0 absent. |
| Full record, schema validation | No issues found |
| Full record, term validation | Passed |
| Core record, schema validation | No issues found |
| Core record, term validation | Passed |
| Scope | 2 records checked; none is about a dataset the project declares distinct. |
| Completion header | Written by the derivation command after the checks above passed; the core was validated again afterwards. |

The reconcile loop ran once: one re-derivation and one pass of the checks. No checker finding
required a change, so there was no repair phase.

## Claims

| Slot | Action | Note |
|---|---|---|
| `conforms_to` | Removed | Taken out of the top level of the full record in Phase 3 (F1) and recorded on the March 2025 release entry under resources; the re-derived core follows. |
| `conforms_to_standard` | Removed | Taken out of the top level of the full record in Phase 3 (F1) and recorded on the March 2025 release entry under resources; the re-derived core follows. |

## Semantic review

- File collections and distributions: the pair checker emitted no semantic warning, because the
  top level carries no file collections. The nested projection was reviewed by hand: each
  release's core distributions equal its collections plus its files (4 + 6 = 10, 3 + 10 = 13,
  2 + 8 = 10, 1 + 10 = 11). reviewed: consistent
- File counts against the entries beneath them: the stated counts match the listed files for the
  March 2025 (6), October 2025 (8) and June 2026 (10) releases. The June 2025 release states 21
  and lists 10 because the capture is partial; both figures are source facts and the gap is
  stated in that release's evidence commentary. reviewed: consistent
- Sizes against the entries beneath them: no total size is recorded at any level, and no file
  carries a byte count, because the pages display rounded sizes only. reviewed: consistent
- Dialect and tabular flag against the files: neither is recorded anywhere; every listed file is
  a ZIP archive, a JSON metadata file or an HTML page. reviewed: consistent
- Historical and current release: top-level slots take their current state from the June 2026
  release; each earlier release's facts sit under its own entry. One top-level value that rested
  on an earlier release was relocated in Phase 3 (F1). reviewed: corrected

## Slot counts

- Full record: 39 populated top-level slots.
- Core record: 38 populated top-level slots.

Three top-level slots of the full record have no counterpart in the core schema: the citation,
the subsets and the third-party sharing entry. The core carries two record-level slots of its
own, naming the schema and class it conforms to.

## Files written

- data/d4d_concatenated/claudecode_release/2026-12-29a_claude-fable-5-2-claudecode-generic-v9_rep3/CM4AI_d4d.yaml
- data/d4d_concatenated/claudecode_release_core/2026-12-29a_claude-fable-5-2-claudecode-generic-v9_rep3/CM4AI_d4d_core.yaml (written only by the derivation command)
- data/d4d_concatenated/claudecode_release_core/2026-12-29a_claude-fable-5-2-claudecode-generic-v9_rep3/CM4AI_coverage_receipt.yaml
- data/d4d_concatenated/claudecode_release_core/2026-12-29a_claude-fable-5-2-claudecode-generic-v9_rep3/CM4AI_reconciliation.md

Scratch files outside the output directories, written while reading the instructions: the
rendered playbook view and the schema digest, with their empty error logs, under .temp/
(playbook_view_rep3.md, playbook_view_rep3.err, schema_digest_rep3.txt, schema_digest_rep3.err).
They hold instruction and schema text only.

## Commands

```bash
.venv/bin/python -m data_sheets_schema.cli agents playbook --relative-toolchain
.venv/bin/python -m data_sheets_schema.cli bundle chunk --bundle data/release_2026-12/CM4AI_preprocessed.txt --chunk-manifest data/release_2026-12/CM4AI_preprocessed_chunks.yaml --manifest source_manifest_2026-12.yaml --check --strict
.venv/bin/python -m data_sheets_schema.cli download scope --manifest source_manifest_2026-12.yaml --project CM4AI
.venv/bin/python -m data_sheets_schema.cli --manifest source_manifest_2026-12.yaml download priority --project CM4AI
.venv/bin/python -m data_sheets_schema.cli schema digest --class Dataset --manifest source_manifest_2026-12.yaml
.venv/bin/python -c 'from linkml.validator.cli import cli; cli()' -s src/data_sheets_schema/schema/data_sheets_schema_all.yaml -C Dataset data/d4d_concatenated/claudecode_release/2026-12-29a_claude-fable-5-2-claudecode-generic-v9_rep3/CM4AI_d4d.yaml
.venv/bin/python -c 'from linkml_term_validator.cli import main; main()' validate-data data/d4d_concatenated/claudecode_release/2026-12-29a_claude-fable-5-2-claudecode-generic-v9_rep3/CM4AI_d4d.yaml --schema src/data_sheets_schema/schema/data_sheets_schema_all.yaml --target-class Dataset
.venv/bin/python -m data_sheets_schema.cli --manifest source_manifest_2026-12.yaml receipts check --method claudecode_release --label 2026-12-29a_claude-fable-5-2-claudecode-generic-v9_rep3 --project CM4AI --bundle data/release_2026-12/CM4AI_preprocessed.txt --chunk-manifest data/release_2026-12/CM4AI_preprocessed_chunks.yaml --strict
.venv/bin/python -m data_sheets_schema.cli derive core --full data/d4d_concatenated/claudecode_release/2026-12-29a_claude-fable-5-2-claudecode-generic-v9_rep3/CM4AI_d4d.yaml --out data/d4d_concatenated/claudecode_release_core/2026-12-29a_claude-fable-5-2-claudecode-generic-v9_rep3/CM4AI_d4d_core.yaml
.venv/bin/python -c 'from linkml.validator.cli import cli; cli()' -s src/data_sheets_schema/schema/data_sheets_schema_core_all.yaml -C CoreDataset data/d4d_concatenated/claudecode_release_core/2026-12-29a_claude-fable-5-2-claudecode-generic-v9_rep3/CM4AI_d4d_core.yaml
.venv/bin/python -c 'from linkml_term_validator.cli import main; main()' validate-data data/d4d_concatenated/claudecode_release_core/2026-12-29a_claude-fable-5-2-claudecode-generic-v9_rep3/CM4AI_d4d_core.yaml --schema src/data_sheets_schema/schema/data_sheets_schema_core_all.yaml --target-class CoreDataset
.venv/bin/python -m data_sheets_schema.d4d_pair_consistency --full data/d4d_concatenated/claudecode_release/2026-12-29a_claude-fable-5-2-claudecode-generic-v9_rep3/CM4AI_d4d.yaml --core data/d4d_concatenated/claudecode_release_core/2026-12-29a_claude-fable-5-2-claudecode-generic-v9_rep3/CM4AI_d4d_core.yaml
.venv/bin/python -c "<grounding check_run program from the playbook, with this run's full, core and bundle paths>"
.venv/bin/python -m data_sheets_schema.cli derive core --full data/d4d_concatenated/claudecode_release/2026-12-29a_claude-fable-5-2-claudecode-generic-v9_rep3/CM4AI_d4d.yaml --out data/d4d_concatenated/claudecode_release_core/2026-12-29a_claude-fable-5-2-claudecode-generic-v9_rep3/CM4AI_d4d_core.yaml --phase4-complete
.venv/bin/python -m data_sheets_schema.cli download scope --manifest source_manifest_2026-12.yaml --project CM4AI --check --record data/d4d_concatenated/claudecode_release/2026-12-29a_claude-fable-5-2-claudecode-generic-v9_rep3/CM4AI_d4d.yaml --record data/d4d_concatenated/claudecode_release_core/2026-12-29a_claude-fable-5-2-claudecode-generic-v9_rep3/CM4AI_d4d_core.yaml --strict
```

Read-only inline Python was also used to inspect class shapes in the full schema and to confirm
that every checksum, ORCID, DOI and email address in the full record occurs in the bundle (34
checksums, 38 ORCIDs, 8 DOIs, none missing). No helper script was saved, and none produced record
content.

The report-claims check, the provenance record, the receipt check with its write option and the
run validation follow this report; their results are in the provenance record.

## Final results

- Full record: valid against the full schema (class Dataset); terms valid.
- Core record: valid against the core schema (class CoreDataset); terms valid; header carries
  the Phase 4 completion line.
- Pair consistency: PASS.
- Identifier grounding: 0 absent.
- Receipts: strict check passed, 28 of 28 chunks reviewed.
- Scope: in scope.
- Reconciliation outcome: 8 audit findings, all corrected in the full record; 0 checker findings;
  no repair phase.

Not done by this agent: the whole-run transcript observation. The agent cannot observe its own
token use, tool-use totals or duration, and the transcript is still being written while it runs,
so that annotation is left to the launcher.
