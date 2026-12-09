# Source-backed recall benchmark v2: AI-READI and VOICE validation on the December 2026 documents

**Date:** 2026-12-09
**Status:** protocol draft. It contains no benchmark items and no facts about either dataset.
**Lineage:** benchmark v1 (`notes/v9_recall_benchmark_v1_20261202/`, PR #6533), the held-out read-scope fix #6551 (PR #6712), the release-series driver (PR #6666), and the owner decision of 2026-12-09 that AI-READI and VOICE arms are validation-only under a new benchmark version pinned to the December documents.

## 1. What v2 measures, and what it does not

v2 is a validation measurement. It applies the v1 instrument to two projects v1 never itemized, AI_READI and VOICE, using the documents captured for their December 2026 releases. It scores each selected generated record once, against answer keys that were frozen before any of those records existed.

- **Metrics:** the same three as v1, with the same denominators. These are supported-fact recall, structured-slot placement and negative-trap avoidance (v1 spec, sections 1 and 3).
- **No tuning:** v2 is not a development set. No prompt, playbook, pipeline, schema or key may be changed in response to a v2 result before every selected record has been scored. After that, any change is a new condition, measured on new data.
- **Not certification:** v2 does not certify anything. The #6548 gates still apply to any certification claim.
- **VOICE_PEDIATRIC:** it is out of scope. It gets a new datasheet only, with no arms and no items.
- **v1 stays frozen:** v1 and its CHORUS and CM4AI items are untouched.

## 2. Pinned authorities

Keys are adjudicated only against these bytes, read from main at `47498a53d`. The freeze manifest (section 7) records each one again with its source.

| Path | sha256 | Bytes |
|---|---|---:|
| `source_manifest_2026-12.yaml` | `0ef3c25f2a8895613df2858f6f887f516a4c6702e38106c677d7e57178910a8b` | 25,314 |
| `data/release_2026-12/AI_READI_preprocessed.txt` | `d836f4e508f7ee13e429112973992be1b02dfbf1f376c11a7c7457e0fea2c38a` | 436,690 |
| `data/release_2026-12/AI_READI_preprocessed_chunks.yaml` | `0539b630719fe2cd0d8185fafd355384799b884e29daf3f0e263b911dc163c77` | 5,117 |
| `data/release_2026-12/VOICE_preprocessed.txt` | `8b405c7c7a1f82e8d70efd0a7144b806281952f554602485769007e8d9b77be7` | 357,936 |
| `data/release_2026-12/VOICE_preprocessed_chunks.yaml` | `b7a8c752f0617b902dacfa3c59f3611a982b0c5aa13b8b4e4e152814c0523aa4` | 4,738 |
| `src/data_sheets_schema/schema/data_sheets_schema_all.yaml` | `3a819105c4ada1b90c2e1c82a925493a4f673a07d7a1d15e5b1aff491aa0ccb6` | 1,447,525 |
| `notes/adjudication_rulings_2026-09-01.md` | `5124a97376f7371b09b7f0c04ba4e0e9103e5186c0b8d90f57ed4181f6e19bdb` | 14,445 |

- **Schema:** release 3.3.0. Every slot named in an item must be an induced slot on `Dataset` in that schema.
- **Referent and scope:** each project's `scope:` block in `source_manifest_2026-12.yaml` defines what the record is about and which datasets are related but distinct. The key builder reads it there. This spec does not restate it.
- **Policies carried over from v1:** the closed disposition taxonomy (v1 spec section 3), the referent and disallowed-slot rules (v1 spec section 4, items 1, 2 and 4, applied to these projects' declared scopes), and the owner's human-subjects policy of 2026-12-02 (v1 spec section 4, item 3).
- **Rulings file:** `notes/adjudication_rulings_2026-09-01.md` was written while adjudicating reviews of generated records, so the builder gets a redacted copy. A script removes every paragraph that names AI-READI, VOICE or either dataset's identifiers; it records the removed line ranges and hashes; and a person checks the result by counts, not by reading the removed text. The redacted copy is pinned by its own hash.
- **Bundle pin is a scoring precondition:** a record is scored only if its provenance records the pinned bundle's sha256 and the pinned chunk manifest. Any other record is refused, not scored.

## 3. Items

- **Format:** the v1 item format. The builder gets one v1 `*.diagnostic.yaml` file as a format example, never an unsplit or held-out v1 file.
- **Origins:** `source_first` and `negative_trap` only. No `historical_transition` items: no generated record of these projects may nominate an item.
- **Split:** every v2 item is `split: held_out`, so the v2 key files are held-out files. They are read only through the explicit held-out path from #6551: `--allow-held-out` plus `--held-out-file PROJECT=PATH`.
- **Evidence:** every quote is verbatim, after whitespace normalization, in the cited chunk and line span of the pinned bundle.
- **Sweep rule:** every non-preamble chunk in the pinned chunk manifest gets exactly one recorded chunk disposition. Either it lists the item ids it backs, or it says `no_items` with a one-line reason. The denominator is therefore a function of the sweep, not of discretion. There are 25 chunks for AI_READI and 22 for VOICE, including each preamble.
- **Traps:** negative traps follow the v1 categories: unsupported inference, wrong scope or referent, plans stated as current, absence written as an entry, merged entities, route-only distribution formats and admissions-only human-subjects claims. They must be grounded in the pinned bundle and the declared scope, never in what any model has written.

## 4. Who builds the keys, and how blindness is kept

- **Builder:** a fresh Codex or claude-work session that has never seen a generated AI-READI or VOICE datasheet, including the #6550 pilot records, the live pages and any review of them. The lead session is not the builder and writes no items.
- **Workspace:** a directory outside every checkout of this repository. It holds only:
  - the pinned bundles and chunk manifests;
  - `source_manifest_2026-12.yaml`;
  - the pinned merged schema;
  - the redacted rulings file;
  - this spec and the v1 spec;
  - one v1 diagnostic item file as a format example.
- **Network:** off for the build, confirmed by a failed probe at the start of the session, not assumed.
- **Prompt:** this spec and the list of workspace files, nothing else.
- **Audit:** the session log is checked mechanically for any path outside the workspace, any `data/d4d_concatenated`, `data/d4d_html`, `src/html/output` or `docs/` path, any GitHub or site URL, and any git command. Any hit voids the build.
- **Key review:** a second fresh session, blind in the same way, reviews the items against the same workspace. It reports findings; the builder answers them. The lead runs only the mechanical verifier (section 5) and never edits an item.

## 5. Verifier and scorer

- **Verifier:** v2 gets its own verifier, adapted from the v1 verifier and pinned to the section 2 authorities. It checks:
  - verbatim quotes and line spans;
  - slot validity against schema 3.3.0;
  - the closed enums and the status rules;
  - unique ids and non-empty rationales;
  - that every chunk has exactly one disposition;
  - that every item is `held_out` with `historical_transition: null`.
- **Scorer:** the #6551 read path in a v2 entry of the registry, plus the v1 pre-scoring logic.
  - Before freezing, it is tested on invented fixture records, never on a real record of either project.
  - Its result is non-certifying, as in v1.
- **What "scored once" means:**
  - **Machine pre-score:** each selected record gets one pre-score from the frozen scorer.
  - **Adjudication:** a fresh adjudicator who is blind to arm identity then reviews it claim by claim. The record files are relabelled with neutral ids, and the mapping is kept away from the adjudicator.
  - **Reported score:** the adjudicated result, with the pre-score beside it.
- **Defect rule:** if a scorer or key defect is found after scoring, it is filed as an issue. The original scores stay on record and corrected scores are reported beside them, each defect named. Keys are never edited to fit a result.

## 6. Arms and replicates

The arm list is an owner decision; see section 9.

- **Launch requirements:** each arm must launch through a driver that takes the December manifest, as the PR #6666 driver does. It must not be one that hardcodes the study corpus.
- **Bundle check:** every selected record must pass the bundle-pin precondition in section 2.

## 7. Sequence and freeze

1. This spec merges.
2. The blind build happens in its workspace. The audited session log is kept as evidence.
3. The lead runs the verifier. Failures go back to the builder.
4. The blind key review happens and the builder answers it.
5. **Freeze PR:** commits the v2 verifier, scorer, fixtures, redacted rulings and a freeze manifest. The manifest records the sha256 of every key file and of every authority in section 2. The key files themselves are not in this PR; see the next step.
6. **Sealing the keys until scoring.** The PR #6666 transcript gate protects only `data/` and `.temp/`, so a generation session could read keys under `notes/` without being caught. Until every selected record is generated:
   - the key files stay out of every launch worktree, sealed on a separate pushed branch (see section 9);
   - each run's transcript is checked for that branch name and the key file names.
7. Runs, starting with the canary.
8. **Scoring:** once all selected records exist, the key files are committed next to the freeze manifest, their hashes are verified against it, and every selected record is scored once.

## 8. Reporting

The report gives, per project and per arm:
- the counts and the denominators;
- the pre-score and the adjudicated score;
- disputed and unresolved items, kept separate;
- any refused record, with the reason.

With one record per arm per project, differences are descriptive. They are not tested for significance.

## 9. Open owner decisions

1. **Arms and replicates.** Recommendation:
   - score the three release-series replicates per project, which use the current pipeline;
   - score one v9-control replicate per project, which uses the pipeline before #6539.
   - That is 8 scored records.
   - The v8-prompt and v9+digest arms from v1 Phase 1 would each need a launcher that takes the December manifest at an older commit. Add them only if that comparison matters to you.
2. **Sealing the keys.** Recommendation: a separate pushed branch holding only the key files, with the freeze manifest on main and a transcript check for the branch name. The alternative is a folder outside the repository. It is lost if the disk fails, and it has no remote copy.
3. **Who builds and who reviews the keys.** Recommendation: a fresh Codex session builds them and a second fresh Codex session reviews them, both with network off. Neither runs on your personal Claude allowance.
