# Canonical selection, AI_READI and VOICE, release runtime, 2026-12-25

Dates here are UTC. From 2026-12-25 the canonical datasheets of the release runtime (`Claude Code (release)`, method
`claudecode_release`) for two projects come from the series `2026-12-22b_claude-fable-5-2-claudecode-generic-v9`:

- AI_READI: rep2
- VOICE: rep3

The series has these two projects, three replicates each: generic_v9 prompt, claude-fable-5-2, reasoning effort recorded as
high, headless Claude Code, repository commit `3d1f8e6ca`, bundles `data/release_2026-12/{AI_READI,VOICE}_preprocessed.txt`
of `source_manifest_2026-12.yaml`. `README.md` here has the run, gate and evidence-boundary record.

| Record | Populated slots | Validation | Adverse review verdicts | Combined score (mean of 3 scorings) |
|---|---|---|---|---|
| AI_READI rep1 | 70 | valid | 6 (after the selection) | 85.95 |
| **AI_READI rep2** | **74** | valid | 8 | **85.91** |
| AI_READI rep3 | 70 | valid | 5 (after the selection) | 85.91 |
| VOICE rep1 | 69 | valid | 8 (after the selection) | 84.15 |
| VOICE rep2 | 71 | valid | 7 (after the selection) | 87.33 |
| **VOICE rep3** | **74** | valid | 9 | **88.18** |

## How it was chosen

Recorded on 2026-12-25 with
`d4d runs select --method claudecode_release --project P --config 2026-12-22b_claude-fable-5-2-claudecode-generic-v9 --execute`.
Each pick is the command's own rule: full and core both validate, then most populated slots, then lowest label. The margins
are 4 slots (AI_READI) and 3 slots (VOICE); the command calls both thin. The owner approved both marks on 2026-12-25, with
the record text unchanged, after seeing the slot counts, the rubric scores and the review findings below.

When the marks were made only the two picks had been reviewed, after the slot counts and scores had named them, and no
sibling comparison was made.

**The other four records were reviewed on 2026-12-29**, with the same instrument, for the final release (issue #7248).
Every item is answered (59, 57, 59 and 58 items, in table order) and none is "cannot tell". The adverse verdicts, all of them
rules:

| Record | Adverse verdicts |
|---|---|
| AI_READI rep1 | rule-02, rule-05, rule-08, rule-13, rule-22, rule-29 |
| AI_READI rep3 | rule-02, rule-13, rule-16, rule-17, rule-29 |
| VOICE rep1 | rule-05, rule-06, rule-08, rule-13, rule-17, rule-21, rule-22, rule-29 |
| VOICE rep2 | rule-05, rule-07, rule-08, rule-16, rule-17, rule-22, rule-25 |

**The counts are not a ranking of the records.** Each review was made on its own. In six places (AI_READI 2, VOICE 4) the same or nearly
the same text was charged in one record and not in another, in both directions, and one defect can carry several verdicts: the six of
AI_READI rep1 are four defects by the review's own notes. The review of the pull request that added these reviews read 8 of the 26 adverse
verdicts and 8 "supported" ones against the records and the sources (issue #7252): none of the adverse ones is plainly wrong, and the 8
others are right. One more verdict, VOICE rep2's "followed" for rule-21, is contradicted by the record. The rest are untested; of the two
picks' reviews most adverse verdicts were tested (below). They do not change the marks: review counts are reported and do not select a
record (issue #835).

**The command also demoted the previous marks.** The release-runtime marks on `2026-11-25c…_rep1` (AI_READI) and
`2026-11-25c…_rep2` (VOICE) moved to those records' `canonical_history`, and each gained `canonical_superseded_by`. The
agentic canonicals (series 2026-11-22b) and the API canonicals are kept, as the command's output says.

**The site.** The change that recorded the marks rendered no HTML, and the AI_READI and VOICE pages still showed the 2026-11-25c
records. On 2026-12-28 a later change rendered both pages from the records marked here, with their corrections ("HTML" below).

## Rubric scores

*(2026-12-30:)* the scores of AI_READI rep2 and VOICE rep3 here are those of their texts before the later corrections; the other
runs were not corrected. The two were scored again as corrected, by another evaluator, so the two sets cannot be compared:
`notes/corrected_december_scores_2026-12-30/README.md`.

`rubric_scores_root_scope_v6.tsv` has one row per evaluation file with its sha256. It is written by
`scripts/adhoc/release_22b_data_pr_tables_20261225.py`, which reads only the `overall_score` numbers. Rubric10 is out of 50,
rubric20 out of 88.

| Record | rubric10, scorings 1/2/3 | rubric20, scorings 1/2/3 | rubric10 mean | rubric20 mean | combined mean |
|---|---|---|---|---|---|
| AI_READI rep1 | 47 / 45 / 42 | 72 / 74 / 72 | 89.33% | 82.58% | 85.95 |
| **AI_READI rep2** | 43 / 46 / 46 | 72 / 72 / 72 | 90.00% | 81.82% | **85.91** |
| AI_READI rep3 | 46 / 44 / 45 | 72 / 72 / 72 | 90.00% | 81.82% | 85.91 |
| VOICE rep1 | 43 / 44 / 45 | 70 / 70 / 72 | 88.00% | 80.30% | 84.15 |
| VOICE rep2 | 46 / 44 / 47 | 74 / 72 / 74 | 91.33% | 83.33% | 87.33 |
| **VOICE rep3** | 45 / 45 / 45 | 76 / 78 / 74 | 90.00% | 86.36% | **88.18** |

- Instrument: `2026-11-25_codex-gpt-6-astra-ultra-fast_root-scope-v6`, scorer at `9452a5c49`, through Codex CLI 0.172.0, as
  for the 2026-12-16q series. All 36 cells are measured and every published file is byte-identical to the validated output.
- The six scope files (`data/evaluation_scope/2026-12-22b/`) were written by the scoring wrapper, which is kept outside the
  repository. `scripts/adhoc/build_root_scope_declarations_ar_voice_22b_20261225.py` reproduces them byte for byte.
- **One cell is a replacement.** AI_READI rep3, rubric10, scoring 3: the exact-file validator refused the first attempt and
  nothing was published for it. The owner approved one second attempt, before the refused output's score was read; it was
  accepted. Both runs are in `scoring_receipts_2026-12-22b.tsv` (37 runs, 36 accepted, 1 refused).
- **The scores do not change either pick.** `score_gap_v1` (`notes/score_selection_policy_2026-11-26.md`) replaces the
  command's pick only when another replicate's mean exceeds the pick's by more than T. Pooled over the six records,
  s = 1.810 points with 12 degrees of freedom and T = 2.956 points; the projects alone give T = 3.147 (AI_READI) and 2.751
  (VOICE). In AI_READI, rep1's mean is 0.04 points above rep2's, far below any of these. In VOICE, rep3 has the highest mean.
- The marks were recorded without `--score-policy`, so the `canonical` blocks name the command's criterion and carry no
  score block.
- These records describe different bundles from the 2026-11-25c records, so a difference between the two series is not a
  measurement of one input.

## Content review findings

Each pick has one `d4d-review-record` review (`{P}_review.yaml` beside the core record, with its pack and instruction).
The reviewer model is `claude-opus-5-6`, a different one from the `claude-opus-5-5` that reviewed the two earlier release
series, so adverse counts are not comparable with theirs. The counts are reported only (#835) and decided nothing.

The two reviewers classed similar findings differently, so a second, independent check tested findings of both reviews against
the sources. Its verdicts are given below. No tested finding was refuted, and none shows a value that is false outright; one
is borderline (AI_READI problem 1). **This note describes the records as they were selected. Later corrections are
marked below with their dates.**

### AI_READI rep2: 8 adverse verdicts; 7 of them tested, as 8 problems

| # | Verdict | Slot | Independent check |
|---|---|---|---|
| 1 | rule-13 | **`is_deidentified.deidentification_details`** | **Confirmed. Could mislead a reader, narrowly, about privacy: see below and issue #7173** |
| 2 | rule-13 | `sampling_strategies[0].source_data`, `direct_collection[0].collection_details` | Partly: two time windows without a cross-reference; the sources describe different things |
| 3 | rule-13 | `creators[2].affiliations` | Confirmed: the higher-ranked source is followed, the note of the difference is missing |
| 4 | rule-13 | `external_resources[5].description` | Confirmed: follows a lower-ranked source for a paper title, unattributed; the identifier is the same in all sources |
| 5 | rule-17, rule-21 | `license_and_use_terms.description`, `sensitive_elements[0].sensitivity_details`, `raw_sources[0].raw_data_details` | Confirmed for the first two, partly for the third: accurate statements about the companion controlled-access release, placed here |
| 6 | rule-28, rule-29 | `subpopulations[0]` | Confirmed: the entry answers for the whole list and is not a member of it |
| 7 | slot-022 | `publisher` | Confirmed: weak receipt; the value itself is supported |
| 8 | chunk-c019 | `creators[19]`, `creators[20]` | Confirmed: two affiliations the source supports are left out, and the reason that both entries' `source_caveats` give is not supported by the bundle |
| | rule-08 | `at_risk_populations.at_risk_groups_included` | Not part of the independent check |

The check also noted, outside the eight: `raw_sources[0].raw_data_details` drops a time qualifier that its tier-1 source has,
and the caveat on `creators[1]` names only a tier-4 source although a tier-3 source differs too.

**Problem 1, the de-identification statement.** It repeats the release's own page (tier 1) and is supported for the released
files. Its opening clause goes further than the evidence about the study as a whole: other passages of the same page, the
ethics protocol and the dataset documentation (tier 2) and two papers (tier 3) differ. The check classed the finding as
wording, *borderline false*: if the clause is read as a statement about the study, those sources contradict it. The slot's own
`source_caveats` covers only one of the differing sources, and a different point. `participant_privacy[0].data_linkage` partly
corrects the clause in the full record; the core record has no such slot, so the risk is greater there. The same clause was on
the AI_READI site page of that time (the 2026-11-25c record), inside a longer statement. Issue #7173 held the decision, to be made
before that page was next updated.

**Corrected on 2026-12-27 (UTC), on the owner's decision (problem 1, issue #7173).** The clause is now limited to the released files, in the
full and the core record, and so is the caveat beside it. The old and the new wording are in the provenance record under `dispositions`. The rubric scores and the
review above describe the text before this correction. The selection does not change.

### VOICE rep3: 9 adverse verdicts

| # | Verdict | Slot | Independent check |
|---|---|---|---|
| 1 | rule-02, rule-13 | `sampling_strategies[0].strategies` | Confirmed: gives the lower-ranked source's definition of a recruitment term, by name, without the higher-ranked source's stricter one |
| 2 | rule-17, rule-21 | `raw_data_sources[0].source_description` | Confirmed, narrow: one of two retrieval routes belongs to the companion pediatric dataset; the slot also contradicts the record's own top-level `source_caveats` |
| 3 | rule-27 | `human_subject_research.regulatory_compliance[1]` | Confirmed: no source says that this framework governs the research |
| 4 | rule-27 | `is_deidentified.identifiers_removed` | Confirmed: a qualifying phrase of the source is missing; the list is accurate |
| 5 | slot-003 | `data_governance.accountable_organization` | Confirmed as weak: the source names the organization in a contractual role for other data, which the entry's caveat says; that no source names who stays accountable over time, it does not say |
| | rule-05 | `intended_uses[0].examples`, `raw_data_sources[0]` | Not part of the independent check |
| | rule-08 | `preprocessing_strategies[0]`, `[5]`, `[6]`, `[7]`, `[8]`, each `used_software` | Not part of the independent check |
| | rule-22 | `intended_uses[0].examples[0]`, `subpopulations[6].identification`, `collection_mechanisms[3]` | Not part of the independent check |

The check found none of the five tested problems misleading on who is in the data, its size or its terms of use.

The review also noted four points without an adverse verdict of their own, and nobody had tested them when the record was selected:

- **Two statements of the data transfer and use agreement are left out,** although the record uses that agreement's terms.
  This one bears on the terms of use.
- The top-level `source_caveats` and `use_repository` are inconsistent with each other.
- `prohibited_uses` entries have no `prohibition_reason`.
- `maintainers` is empty.

**Corrected on 2026-12-27 (UTC), on the owner's decision (issue #7187).** The four points above were tested against the sources. The
first led to corrections 1 to 3 below. Of its two left-out statements only the one that matters to a reader was added. The other three
points do not matter to a reader. Correction 4 answers problem 3 of the table. All are
in the full and the core record:

1. `source_caveats`: the age and status of the form of the controlled-access agreement;
2. `data_governance.access_review_process`: two more conditions of that agreement;
3. `prohibited_uses[3].description`: the exceptions to the data-transfer rule of the agreement for this release;
4. `human_subject_research.regulatory_compliance[1]`: the claim of problem 3.

**One more correction on 2026-12-27 (UTC), on the owner's decision (issue #7228).** The review of the corrections above found that the
record left out two conditions of the agreement for this release (`physionet_dua_4_0_0`). Correction 5 adds them in the full and the core
record:

5. `license_and_use_terms.license_terms`: what publications may not contain about participants, and the duty to obtain and keep the
   approvals that the data provider requires.

The other two runs leave these out too: neither states the duty, and rep1 states only a part of the publication rule.

The old and the new wording are in the provenance record under `dispositions`. The rubric scores and the review above describe the
text before these corrections. The selection does not change.

**Corrected again on 2026-12-29 (UTC), issues #7236 and #7249.** The owner approved 6 and 7. Numbers 8 to 10 close gaps of the same kind
that were found while those were prepared and checked against the sources. They go beyond that approval; the pull request says so, and the
owner decides on them with its merge. All are in the full and the core record:

6. `ip_restrictions.restrictions[1]` and `[2]` (two logged edits): both conditions come from the documentation site and are not in the
   agreement for this release. Each entry now says so, and says what that agreement states on the point;
7. `retention_limit.retention_details`: the exceptions that the agreement for this release permits to the duty to destroy the data;
8. the same slot: the corresponding exceptions in the form of the controlled-access agreement;
9. `prohibited_uses[3].description`: one more duty in the data-transfer rule, and the full conditions of its exceptions (correction 3 had
   given them in part);
10. `data_governance.access_review_process`: two more requirements of the controlled-access form (correction 2 had given two others).

Correction 7 closes one of the five gaps of issue #7235 (line 91 of the agreement). That issue had recommended leaving the record as it
is and, if one gap is closed, line 56 first; its other four gaps, line 56 among them, stay open. The other two runs were not corrected. The scores and the review describe the text before all ten
corrections.

## HTML

Rendered on 2026-12-28 UTC from the canonical records, after corrections 1 to 5. The VOICE page and its three evaluation pages were
rendered again on 2026-12-29 UTC, after corrections 6 to 10 (the page's own line "Generated on" gives the local date, 2026-12-28):

- `data/d4d_html/concatenated/claudecode_release/2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep2/AI_READI_d4d.html` and
  `…_rep3/VOICE_d4d.html` are the pages as rendered. The flat `AI_READI_d4d.html` and `VOICE_d4d.html` in `claudecode_release/`
  are the pages `make gendoc` copies to the site. The 2026-11-25c per-label copies are kept as they were.
- Each flat page's selection-record note links to this record on main, in words true of this series.
- `<PROJECT>_evaluation.html`, `_evaluation_rubric10.html` and `_evaluation_rubric20.html` show scoring 1 of the canonical
  record. Until 2026-12-30 that was a scoring of the text before the corrections, and a note at the top of each said so. Since then it is
  one of the corrected text, by another evaluator (`notes/corrected_december_scores_2026-12-30/README.md`).

Commands, from the repository root (with `--label …_rep3 --project VOICE` for VOICE):

```
d4d render generate-all --method claudecode_release \
    --label 2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep2 \
    --project AI_READI --publish                   # listed first, then run with --execute
python scripts/adhoc/link_selection_record_from_release_pages_6499_20261201.py
python scripts/adhoc/render_release_evaluation_pages_20261130.py --project AI_READI
python scripts/adhoc/note_corrections_on_release_evaluation_pages_20261228.py
```

The CHORUS page was rendered in the change of 2026-12-28 (`notes/release_series_2026-12-24a/CANONICAL_SELECTION.md`). The checks of all
five pages are in the entries of 2026-12-28 and, after the VOICE corrections, the first of 2026-12-29 under "HTML" in
`notes/release_series_2026-11-25/CANONICAL_SELECTION.md`. Later on 2026-12-29 UTC both datasheet pages were rendered again with a changed
renderer (issue 6506; the third entry of that date there): the layout of nested table cells and of wide tables changed, and no value did.

## Not in the change that recorded the marks

- HTML pages, and any edit of a record. Later corrections are marked above with their dates.
- The launch and gate evidence itself, the scoring receipts and plans, and the wrappers that bind machine-local paths. They
  are kept outside the repository; `scoring_receipts_2026-12-22b.tsv` lists the receipts' hashes.
- The independent check's own reports, which stay with the review files outside the repository.
- Presence evaluation: not run for this series.
