# Source-backed recall benchmark v2: AI-READI and VOICE validation on the December 2026 documents

**Date:** 2026-12-09 (revision 4, after review rounds 1 to 3: #6753–#6764, #6765–#6768, #6769, #6770); revision 5, 2026-12-15: the custody rules of #6771
**Status:** protocol draft. It contains no benchmark items and no facts about either dataset. Section 10 lists the owner decisions it needs before the key build starts.
**Lineage:** benchmark v1 (`notes/v9_recall_benchmark_v1_20261202/`, PR #6533), the held-out read-scope fix #6551 (PR #6712), the release-series driver (PR #6666), and the owner decision of 2026-12-09 that AI-READI and VOICE arms are validation-only, under a new benchmark version pinned to the December documents.

## 1. What v2 measures, and what it does not

v2 is a validation measurement. It applies the v1 instrument to two projects v1 never itemized, AI_READI and VOICE, using the documents captured for their December 2026 releases.

- **Metrics:** the same three as v1, with the same denominators: supported-fact recall, structured-slot placement and negative-trap avoidance (v1 spec, sections 1 and 3).
- **Not exhaustive:** like v1, v2 is not exhaustive. Recall means recall on the adjudicated item set.
- **No tuning:** v2 is not a development set. Nothing (prompt, playbook, pipeline, schema, key or scorer) changes in response to a v2 result until the whole roster (section 6) is closed and scored. After that, any change is a new condition, measured on new data. The one exception is a source-verifiable erratum under section 7. It is reported beside the original scores, never instead of them (#6768).
- **Not certification:** v2 certifies nothing. The #6548 gates still apply to any certification claim.
- **AI-READI mini:** AI-READI's mini version, which has its own FAIRhub record, is not captured and is out of scope (owner, 2026-12-09).
- **VOICE_PEDIATRIC:** out of scope. It gets a new datasheet only: no arms, no items, and no pediatric record in the roster.
- **v1 stays frozen:** v1 and its CHORUS and CM4AI items are untouched.

## 2. Pinned authorities

Keys are adjudicated only against these bytes, read from main at `47498a53d`. The freeze manifest (section 8) records each one again.

| Path | sha256 | Bytes |
|---|---|---:|
| `source_manifest_2026-12.yaml` | `0ef3c25f2a8895613df2858f6f887f516a4c6702e38106c677d7e57178910a8b` | 25,314 |
| `data/release_2026-12/AI_READI_preprocessed.txt` | `d836f4e508f7ee13e429112973992be1b02dfbf1f376c11a7c7457e0fea2c38a` | 436,690 |
| `data/release_2026-12/AI_READI_preprocessed_chunks.yaml` | `0539b630719fe2cd0d8185fafd355384799b884e29daf3f0e263b911dc163c77` | 5,117 |
| `data/release_2026-12/VOICE_preprocessed.txt` | `8b405c7c7a1f82e8d70efd0a7144b806281952f554602485769007e8d9b77be7` | 357,936 |
| `data/release_2026-12/VOICE_preprocessed_chunks.yaml` | `b7a8c752f0617b902dacfa3c59f3611a982b0c5aa13b8b4e4e152814c0523aa4` | 4,738 |
| `src/data_sheets_schema/schema/data_sheets_schema_all.yaml` | `3a819105c4ada1b90c2e1c82a925493a4f673a07d7a1d15e5b1aff491aa0ccb6` | 1,447,525 |
| `notes/adjudication_rulings_2026-09-01.md` | `5124a97376f7371b09b7f0c04ba4e0e9103e5186c0b8d90f57ed4181f6e19bdb` | 14,445 |

- **Schema:** release 3.3.0. Every slot path in an item is validated component by component against the class that owns it (for example `distribution_formats[].format` against `DistributionFormat`), not only against `Dataset` (#6763).
- **Referent and scope:** each project's `scope:` block in `source_manifest_2026-12.yaml` defines the referent and the related-but-distinct datasets. The builder reads it there; this spec does not restate it. The accepted identifier forms for each referent are frozen from that block, in the freeze manifest, with fixtures. That covers the release and project DOI forms, and the root versus nested-resource rule. The scorer compares a record's identifiers against that frozen set, not by literal equality with one string. A synthetic fixture shows that a pediatric identifier cannot identify the adult VOICE root (#6762).
- **Policies carried over from v1:** the closed disposition taxonomy (v1 spec section 3), the referent and disallowed-slot rules (v1 section 4, items 1, 2 and 4, applied to these projects' declared scopes), v1's `datasheet_metadata` schema-only evidence exception, and the owner's human-subjects policy of 2026-12-02 (v1 section 4, item 3).
- **Rulings file:** v1 items cite `notes/adjudication_rulings_2026-09-01.md` (rulings 1 to 44), so it is part of the instrument. It was written while adjudicating reviews of generated records, so the builder gets a copy with every ruling that names AI-READI, VOICE or either dataset's identifiers removed whole. That removal is mechanical, and the removed ruling numbers and the copy's hash are recorded. Removing them cannot prove where the remaining text came from. That residual is stated in the report and falls under decision 1 (#6753).

## 3. Items

- **Format:** the v1 item format. The builder gets one pinned v1 `*.diagnostic.yaml` file as a format example, never an unsplit or held-out v1 file.
- **Origins:** `source_first` and `negative_trap` only, enforced by the verifier. No `historical_transition`: no generated record of these projects may nominate an item.
- **Unit:** one item per distinct fact or trap (#6758).
  - A fact stated in several chunks is one item that cites every supporting chunk.
  - Paraphrases of one fact are one item.
  - Every item has a non-empty id, rationale, disposition and evidence, except where the schema-only exception applies.
- **Split:** every v2 item is `split: held_out`. Scoring reads the key files only through the explicit #6551 held-out path: `--splits held_out --allow-held-out --held-out-file PROJECT=PATH`, in the v2 entry point (section 5).
- **Evidence:** every quote is verbatim, after whitespace normalization, in the cited chunk and line span of the pinned bundle.
- **Sweep:** every non-preamble chunk gets exactly one chunk disposition: the ids of the items it backs, or `no_items` with a one-line reason.
  - That is 24 chunks for AI_READI and 21 for VOICE.
  - The verifier checks the links both ways: every chunk an item cites lists that item, and every item a chunk lists cites that chunk.
  - **Inclusion:** a source-supported fact about the referent that some schema slot path can hold is an item. A chunk gets `no_items` only when it holds no such fact and no trap ground, for example boilerplate or navigation, and the reason says which.
  - **Omissions:** leaving out an eligible fact needs a recorded reason, and the blind key review checks every `no_items` chunk and every omission (#6758).
  - The sweep records coverage. The unit rule, the inclusion rule and the key review settle the denominator, which is frozen after review.
- **Traps:** they follow the v1 categories: unsupported inference, wrong scope or referent, plans stated as current, absence written as an entry, merged entities, route-only distribution formats and admissions-only human-subjects claims. Each trap is grounded in the pinned bundle and the declared scope, never in what any model has written.

## 4. Building and reviewing the keys

- **Builder:** a fresh session that has never seen a generated AI-READI or VOICE datasheet, the #6550 pilot records, the live pages or any review of them. "Fresh" means a new Codex session with no resumed history, started in a workspace outside every checkout. The lead session is not the builder; it writes no items and reads none before scoring.
- **Workspace contents:**
  - the pinned bundles and chunk manifests;
  - `source_manifest_2026-12.yaml`;
  - the merged schema;
  - the reduced rulings copy;
  - this spec and the v1 spec;
  - the format example;
  - the v2 verifier.
- **Network:** the model service is hosted, so the session's own model calls leave the machine. The tools the session runs have network access off. The launcher, not the session, confirms this with a failed probe in the same sandbox just before the session starts, and records the result beside the session log (#6765).
- **Prompt:** this spec and the list of workspace files, nothing else.
- **Audit:** the session's machine-readable event log is checked, and specifically every command it ran, not the text of its messages (#6754). Each command's path arguments are resolved and must stay inside the workspace. Any command reading outside it, any network command and any git command is a finding. A finding voids the build unless decision 1 allows it as a named residual.
  - **Paths the audit cannot resolve** (#6771, rule 3): a path built at run time cannot be resolved, for example a variable, a command substitution, a glob with no literal directory or a `cd` to a non-literal directory. Such a path counts as a finding, like a read outside the workspace. A session that spells every path literally avoids this: it names each file by its literal relative path, runs the verifier with literal arguments, and uses no shell variable, loop over files, `xargs` or `eval`.
  - **The Codex session directory** (#6771, rule 1): any command that reads Codex's own session directory (`$CODEX_HOME/sessions`) is a finding.
  - **Programs:** paths named only inside program text (an inline `python3 -c` or a script the session runs) are scanned, but cannot be fully resolved. That residual is counted and stated in the report.
- **Verifier feedback:** the builder runs the verifier inside the workspace and reads its diagnostics there. Only the exit code and the counts leave the workspace (#6753).
- **Discretionary choices:** which facts become items, which match cues and trap terms an item carries, and which records or items a fixture uses are made only by the blind builder and reviewer, or by invented fixtures. The lead implements mechanics only (#6753).
- **Key review:** a second fresh session, set up and audited the same way, reviews the items against the same workspace. It writes findings into the workspace, and the builder answers them there.
- **Custody:** the item files, the sweep, the review findings and both session logs are item-bearing. They stay in the workspace until the freeze (section 8), when they go into custody under decision 2 (#6755).
  - **Codex's own copies** (#6771, rule 1): Codex also writes a rollout file for every session under `$CODEX_HOME/sessions`, with every command's output in plain text. The builder's and the reviewer's rollout files are item-bearing too. At the freeze they go into the encrypted archive, and the originals are deleted with the owner's word.
  - **Passphrase** (#6771, rule 2): the owner types the passphrase only in a plain Terminal window. It is never typed through an agent session, including a `!` command in Claude Code, because a session saves its commands and their output to a transcript on disk that a later generation run could read.

## 5. Verifier and scorer

The verifier and the split-manifest *format*, with an invented test manifest, are built in a **verifier PR** that merges before the blind build. The populated split manifest, which pins each key file's sha256 and size, is written in the freeze PR from the bytes that passed the final verification (#6770). The scoring entry point, neutral-view script and rubric come in the freeze PR (#6757, #6766). Every fixture is invented: the records, the items and the expected answers. The verifier PR's cases and expected answers are chosen by a fresh session that is blind to target outputs and is not the key builder or reviewer. The lead implements them mechanically (#6753). No fixture is drawn from either project's keys, so fixtures can be public (#6755).

- **v2 verifier:**
  - checks verbatim quotes and line spans;
  - validates paths by owning class;
  - checks the closed enums and the status rules;
  - enforces the two origins, the required fields and unique, non-empty ids;
  - checks the sweep links both ways;
  - checks that every item is `held_out` with `historical_transition: null`.
- **v2 split manifest:** held-out only, pinned by hash and size, with explicit projects and files and fixed per-project authority paths. It has no v1 predecessor metadata.
- **v2 scoring entry point:**
  - It takes the frozen roster (section 6) as input and writes exactly one outcome for every roster entry: a pre-score of the entry's eligible record, or a recorded refusal, or the entry's terminal status (#6767).
  - It keeps the #6551 identity checks and the hash checks done before parsing.
  - It reuses v1's pre-scoring logic, with the frozen referent identities from section 2.
- **Refusal precondition** (#6756): before an entry is scored, its provenance must show:
  - `inputs.chunks.sha256` equal to the pinned chunk manifest's sha256;
  - `inputs.bundle_md5` equal to the `bundle_md5` the pinned chunk manifest records;
  - the source manifest it names hashing to the pin;
  - the project equal to the roster entry's;
  - the launch record's own sha256s for the manifest, bundle and chunk manifest agreeing with the pins;
  - the source-manifest checksum the provenance records agreeing with the pin;
  - the launch label and replicate, the provenance record's label and the full record's sha256 all belonging to this roster entry. Two replicates share all three input pins, so evidence from one entry cannot stand in for another's (#6756).

  Missing, conflicting or swapped evidence gives a recorded refusal and no item score.

## 6. Roster

The roster is frozen in the freeze PR, before any scored run is launched (#6759). Each entry names:
- the project and arm;
- the series label, which is fresh and never used before;
- the commit of the launch worktree;
- the condition, model and effort;
- the artifact scored (the full record);
- whether it is the canary.

Rules:
- **No reused records:** runs launch through the PR #6666 driver, which takes the December manifest. An older arm runs from a worktree at an older commit that carries the December manifest. The driver documents `b6d582f53`, the merge of PR 6546, before #6539. No earlier passing label may be reused for a roster entry, even with matching input hashes.
- **Retries:** a failed run gets a terminal status: `failed`, `refused`, or `replaced by` an entry the roster already allows.
- **Closing:** before the keys leave custody, every entry has a final artifact digest or a terminal status.

## 7. "Scored once", adjudication and defects

- **Pre-score:** each eligible record digest gets one machine pre-score from the frozen scorer. As in v1 it is non-certifying. A refused or failed entry gets no score; its outcome is its refusal or terminal status (#6767).
- **Adjudication (if decision 4 includes it):** a fresh adjudicator reviews each record claim by claim against the frozen key, under a claim-level rubric frozen in the freeze PR (#6760).
  - **Neutral view:** a custodian script, not the adjudicator, prepares a neutral view of each record. It strips the `#` header fields (`Arm`, `Model`, `Agent runtime`, `Prompt` and the rest), the paths and the labels, and keeps the disposition-relevant content.
  - **Mapping:** the mapping from neutral id to roster entry stays sealed until all adjudications are written.
  - **Pre-scores:** if the adjudicator also receives the machine pre-scores, they are given under neutral ids only, without `record_path` or arm grouping (#6760).
- **Defects** (#6761, #6768, #6769): the originals are locked first. Every roster entry's outcome is locked by roster entry and instrument version: its pre-score, its selected adjudication, or its refusal or terminal status. The lock is the sha256 of the outcome itself, plus the full record's sha256 when a record exists, committed together. A defect found later is filed as an issue. Only after every original is locked may an independent reviewer authorize an erratum that can be checked against the source. The erratum gets a version and is applied to every affected record, beside the originals. Keys are never edited to fit a result. A reading informed by the outputs belongs to a successor condition, not an erratum.

## 8. Sequence

1. This spec merges.
2. **Verifier PR:** the v2 verifier and the split-manifest format, with an invented test manifest, tested on invented fixtures.
3. The blind build happens in its workspace, with an audited log. The builder runs the merged verifier; the lead sees exit codes and counts only.
4. The blind key review happens, and the builder answers it. The verifier is rerun on the final keys and sweep, and the freeze hashes are of the bytes that passed (#6766).
5. **Freeze PR:**
   - the scoring entry point, fixtures, neutral-view script and rubric;
   - the frozen referent identities, the reduced rulings copy and the roster;
   - the populated split manifest and a freeze manifest, with the sha256 of every key file and every authority.

   The key files themselves go into custody under decision 2, not into the repository. The repository is public. The owner encrypts them in a plain Terminal window (section 4, Custody), and the freeze PR's custody check tests the three rules of #6771.
6. Runs, starting with the canary, all under roster labels. Each transcript is also checked for reads of the custody location and of the Codex session directory (`$CODEX_HOME/sessions`, #6771, rule 1). The freeze PR's custody check covers both.
7. **Scoring:** once the roster is closed, the keys come out of custody and are verified against the freeze manifest. Every eligible record is pre-scored once and adjudicated if decision 4 includes it. Every original outcome is then locked (section 7), and the keys and logs are committed beside the results. Only then may an erratum be considered.

## 9. Reporting

The report gives, per project, arm and replicate:
- the counts and the denominators;
- the pre-score and, where done, the adjudicated score;
- disputed and unresolved items, kept separate;
- the planned, scored and refused counts, with each refusal's reason;
- the stated residuals from decision 1.

Differences between arms are descriptive. A single replicate gives no estimate of variability (#6764).

## 10. Owner decisions (answered 2026-12-09)

The owner answered in the lead session at 2026-12-09T21:28Z with "approve 1–5". That accepts each recommendation below as written, and the merge of this spec once the answers were recorded here. Each later step (the verifier PR merge, the key build, the passphrase steps, the canary and the series) still needs its own word.

The decisions as they were put:

1. **Standard of blindness.**
   - **Detector (recommended):** fresh sessions, a workspace outside the repository, tool network off, and an audit of the commands each session ran, with any residuals named in the report. This is the standard PR #6666 accepted.
   - **Enforced isolation:** a container or a second macOS user, which means installing or configuring software.
2. **Key custody.** A generation session can read any file your user account can read. Only a secret kept off this disk keeps the keys from it.
   - **Recommendation:** encrypt the item-bearing files with a passphrase only you hold. Commit the ciphertext and the plaintext hashes. You type the passphrase once at freeze and once at scoring.
   - **Added 2026-12-10 (#6771, accepted by the owner):** the passphrase is typed only in a plain Terminal window, never through an agent session; both Codex rollout files go into the archive; a path the audit cannot resolve is a finding. Written into section 4 on 2026-12-15, before the key build, so that the builder reads them.
   - The plaintext copies in the workspace are then deleted, which needs your word at the time.
3. **Roster and timing.** Recommendation:
   - three release-series replicates per project, current pipeline;
   - plus one v9-control replicate per project, from `b6d582f53`;
   - 8 entries in all, with fresh labels;
   - the canary is the first release-series entry.
   - Your final datasheets come from the same series, so they wait for the freeze.
   - The v8-prompt and v9+digest arms are optional extra entries, if that comparison matters to you.
4. **Scope of scoring.** Recommendation: the pre-score plus a blind claim-level adjudication, because the pre-score alone is lexical and non-certifying. The roles:
   - a fresh Codex session builds the keys;
   - a second reviews them;
   - a third adjudicates;
   - you authorize any erratum.
