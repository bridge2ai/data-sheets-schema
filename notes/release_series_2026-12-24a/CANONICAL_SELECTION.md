# Canonical selection, CHORUS, release runtime, 2026-12-26

Dates here are UTC. From 2026-12-26 the canonical CHORUS datasheet of the release runtime (`Claude Code (release)`, method
`claudecode_release`) is **run 2 (rep2)** of the series `2026-12-24a_claude-fable-5-2-claudecode-generic-v9`.

The series has one project and four runs: generic_v9 prompt, claude-fable-5-2, reasoning effort recorded as high, headless
Claude Code, repository commit `60078272e`, bundle `data/release_2026-12_chorus/CHORUS_preprocessed.txt` of
`source_manifest_2026-12_chorus.yaml`. `README.md` here has the run, gate and evidence-boundary record.

| Record | Populated slots | Validation | Transcript and record gates | Adverse review verdicts | Combined score (mean of 3 scorings) |
|---|---|---|---|---|---|
| rep1 | 36 | valid | pass | 3 (after the selection) | 63.62 |
| **rep2** | **44** | valid | pass | 2 | **68.09** |
| rep3 | 42 | valid | **fail** | not reviewed | not scored |
| rep4 | 44 | valid | pass | 3 (after the selection) | 69.46 |

**Run 3 failed one gate** (`README.md`). The gate was not relaxed. The owner approved one replacement, run 4. Run 3's record is
kept here as evidence and was not scored.

## How it was chosen

Recorded on 2026-12-26 with
`d4d runs select --method claudecode_release --project CHORUS --config 2026-12-24a_claude-fable-5-2-claudecode-generic-v9 --execute`.
The pick is the command's own rule: full and core both validate, then most populated slots, then lowest label.

- **Run 2 and run 4 tie on 44 slots, and the label broke the tie.** The command itself calls the choice between them arbitrary on
  this criterion.
- The command lists run 3 as a valid candidate, because it reads schema validation and not the transcript gates. With 42 slots
  run 3 did not affect the pick.
- The owner approved the mark on 2026-12-26, with the record text unchanged, after seeing the slot counts, the rubric scores, the
  missing clause (N1), a summary of the review's two findings and two examples of the eight other points. The full list of findings
  below and the comparison with the other runs were written after that approval.
- **The owner has ruled on that comparison: run 2 stays** ("The owner's ruling" below, issue #7191).

When the mark was made only run 2 had a content review. The command's rule (slots, then label) named it; the scores put run 4
first, and the score rule kept run 2.

**Runs 1 and 4 were reviewed on 2026-12-29**, with the same instrument, for the final release (issue #7248): 56 of 56 items
answered in each, none "cannot tell". Run 1 has three adverse verdicts (slot-011, rule-08, rule-22) and so has run 4 (slot-023,
rule-08, rule-13); run 2 has two. **These counts are not a ranking.** Each review was made on its own, and in three places the same or
nearly the same text was charged in one run and not in another; one of them is point R2 of the table below, which run 4 shares with
run 2 and which run 4's review passes. The review of the pull request that added the two reviews read 3 of the 6 adverse verdicts and 2 "supported"
ones against the records and the sources (issue #7252): none of the adverse ones is plainly wrong, one is arguable (run 4, slot-023), and
the 2 others are right. The rest are untested. They do not change the mark: review counts are reported and do not select a record (issue #835). Run 3 failed a gate and was not reviewed, so
its count is unknown.

**The command also demoted the previous mark.** The release-runtime mark on `2026-11-25c…_rep2` moved to that record's
`canonical_history`, and it gained `canonical_superseded_by`. The agentic canonical (series 2026-11-22b) and the API canonical are
kept, as the command's output says.

**The site.** The change that recorded the mark rendered no HTML, and the CHORUS page still showed the 2026-11-25c record. On
2026-12-28 a later change rendered the page from the record marked here, with its corrections ("HTML" below).

## Rubric scores

*(2026-12-30:)* run 2's scores here are those of its text before the later corrections; the other runs were not corrected. Run 2 was
scored again as corrected, by another evaluator, so the two sets cannot be compared:
`notes/corrected_december_scores_2026-12-30/README.md`.

`rubric_scores_root_scope_v6.tsv` has one row per evaluation file with its sha256. It is written by
`scripts/adhoc/release_chorus_24a_data_pr_tables_20261226.py`, which reads only the `overall_score` numbers. Rubric10 is out of 50,
rubric20 out of 88.

| Record | rubric10, scorings 1/2/3 | rubric20, scorings 1/2/3 | rubric10 mean | rubric20 mean | combined mean |
|---|---|---|---|---|---|
| rep1 | 31 / 31 / 30 | 58 / 58 / 58 | 61.33% | 65.91% | 63.62 |
| **rep2** | 33 / 35 / 34 | 60 / 60 / 60 | 68.00% | 68.18% | **68.09** |
| rep4 | 33 / 34 / 34 | 63 / 63 / 63 | 67.33% | 71.59% | 69.46 |

- Instrument: `2026-11-25_codex-gpt-6-astra-ultra-fast_root-scope-v6`, scorer at `9452a5c49`, through Codex CLI 0.172.0, as for the
  2026-12-22b series. All 18 cells are measured, each at the first attempt, and every published file is byte-identical to the
  validated output (`scoring_receipts_2026-12-24a.tsv`: 18 runs, 18 accepted).
- The three scope files (`data/evaluation_scope/2026-12-24a/`) were written by the scoring wrapper, which is kept outside the
  repository. `scripts/adhoc/build_root_scope_declarations_chorus_24a_20261226.py` reproduces them byte for byte.
- **Run 4 has the highest combined mean, and the rule still keeps run 2.** `score_gap_v1`
  (`notes/score_selection_policy_2026-11-26.md`) replaces the command's pick only when another record's combined mean exceeds the
  pick's by more than T **and** that record is at least as good on each rubric. Pooled over the three scored records, s = 0.745
  points with 6 degrees of freedom and T = 1.217 points. Run 4 leads run 2 by 1.37 points, more than T, but its rubric10 mean is
  lower (67.33% against 68.00%), so the second condition fails. Independently of that, the rule keeps the command's pick for a
  project in which any candidate lacks three scorings per rubric, and run 3 has none.
- The choice is close: one rubric10 point in one of run 4's scorings would have met the second condition.
- The mark was recorded without `--score-policy`, so the `canonical` block names the command's criterion and carries no score block.
- These records describe a different bundle from the 2026-11-25c records, so a difference between the two series is not a
  measurement of one input.

## Content review findings

Run 2 has one `d4d-review-record` review (`CHORUS_review.yaml` beside the core record, with its pack and instruction): 57 of 57
items answered, 2 adverse verdicts. The reviewer model is `claude-opus-5-6`, as for the 2026-12-22b series. The counts are
reported only (#835) and decided nothing.

A second check, by another session of the same model, tested both findings, read the whole bundle, and compared every statement of
the record on nine topics with its sources: privacy, access, consent, permitted uses, license, size, who is in the data, version and dates, and funding. **It
found no false and no unsupported statement on these topics, and none that follows a lower-ranked source against a higher one.** It
found nine further points; one of them matters to a reader. **The record was unchanged when it was
selected. Later corrections are listed under "The owner's ruling".**

| # | From | Slot | Result of the second check |
|---|---|---|---|
| **N1** | check | `license_and_use_terms.license_terms`, `prohibited_uses` | **Confirmed. A condition of the data access agreement is left out; matters to a reader: see below and issue #7188** |
| R1 | review, rule-08 | `variables[3].description`, `variables[3].derivation` | Partly: the content is in the description and its own field is empty; nothing is lost |
| R2 | review, rule-22 | `data_collectors[0]` | Partly: one entry stands for several organizations; no source names them, and the entry says so |
| N2 | check | `license_and_use_terms.license_terms` | Confirmed: two reporting duties with different timing are joined in one sentence |
| N3 | check | `license_and_use_terms.license_terms` | Confirmed: several standard legal clauses are left out, and the summary does not say that it is partial |
| N4 | check | `is_deidentified` | Confirmed as a gap: empty, because no source states the status of the released data as a whole; the record does not say that the question is open |
| N5 | check | `instances[0].counts` | Partly: the number is for the full dataset, the other counts are for the current release, and the tier-2 sources disagree on the size of that release. All figures are given beside the number, but not that the date of one source is unknown. A program that reads only the number would overstate the release if the dataset page is right |
| N6 | check | `splits[1].split_details`, `splits[2].split_details` | Confirmed, slight: stated more firmly than in the source |
| N7 | check | `intended_uses[1].description` | Confirmed: the end date that the source gives, now past, is left out |
| N8 | check | `keywords[6]`, `keywords[11]` | Partly: terms of the funded project that the current release does not cover |
| N9 | check | `source_caveats`, core record | Confirmed: explains `variables`, a slot the core record does not have |

**N1, the missing condition.** Clause 4 of the CHoRUS Data Access Agreement (version 1.0.0, source `data_agreement`, tier 2) requires
the data user to take care not to disclose the identity of any person or institution in a publication or other communication. Neither
the full nor the core record mentions it. The neighboring clauses are all summarized, so the summary reads as complete. The CHORUS
site page of that time (the 2026-11-25c record) lacked it too, and did not name the agreement. The owner decided that the clause is
added to run 2 as a logged correction before that page is next updated (issue #7188); both were done ("HTML" below). The other points are in issue #7189.

**Points without a number.** The check noted seven more, all minor. Four stand alone: one use limit is in three slots but not in the
top-level `description`; the records do not say that the sources are silent on consent and ethics approval; a lower-ranked funding
page words the planned size differently, which the record does not mention; and two abbreviations of unit types are not spelled out.
Three belong to numbered findings: a separator in `variables[3].description` is left out (R1); the capture date of one source is
missing (N5, also in the table); and the core record gives the size of the public portion but not what the rest is for (N6).

The review adds three remarks that are not adverse verdicts. Two are in its closing notes: `known_limitations[2]`,
`collection_mechanisms` and `raw_data_sources` rest on one tier-4 source alone, a webinar, and the record names that source; and the
project contact is in the top-level `description`. One is under rule-29, which it judged as followed: a remark about the sources in
`data_collectors[0].collector_details` would sit better in `source_caveats`.

### Comparison with the other runs

The registered policy (`notes/score_selection_policy_2026-11-26.md`, "Content-review findings") asks for each finding to be shown
beside the other runs. A finding may count against a run only where the others differ, and only by the owner's ruling. The comparison
was made on 2026-12-26, after the mark, when review 1 of the data pull request found that it was missing (issue #7191). It was made by
one more session of the same model, which was not blind to the run numbers. The lead read no record value.

"Same" means that the run has the same fault, "no" that it does not. F is the full record and C the core record.

| # | Point on run 2 | Run 1 | Run 3 | Run 4 |
|---|---|---|---|---|
| **N1** | **Clause 4 missing (F and C)** | **no** | **F no, C same** | **F no, C same** |
| R1 | `variables[3]`, derivation field empty (F) | same | no | same |
| R2 | `data_collectors[0]`, one entry for several organizations | no: empty, with a reason | same | same |
| N2 | two reporting duties share one time limit | no; one timing left out | F no; C one duty missing | F no; C one duty without timing |
| N3 | legal clauses left out, not marked partial | same | same, more left out | same, one more left out |
| N4 | `is_deidentified` empty, nothing said | no: empty, with a reason | no: filled, supported, and says that the overall status is open | filled and supported, but does not say that the overall status is open |
| N5 | main count on another base | same | no number set | no: separate entries |
| N6 | held-back portions stated too firmly (F) | same | no | no |
| N7 | program without its end date | same, milder | same, no date at all | no |
| N8 | two keywords beyond the release | no: empty, with a reason | same | no |
| N9 | core caveat explains a missing slot (C) | same | same | same |

- **Clause 4.** Run 1 is the only run that states it in both records, in `license_and_use_terms.license_terms`. Runs 3 and 4 state it in
  `participant_privacy`, a slot that the core schema does not have. So in the full records, which the site pages are made from, only run 2
  lacks it, and in the core records run 2 does not differ from runs 3 and 4.
- **In the full records run 2 alone has** N1, N2, N4 in its strict form, and the unmentioned wording of the planned size.
- **Run 4 was also compared with its sources on the same nine topics**, because it ties with run 2 and scores higher. No false and no
  unsupported statement was found. It has gaps of its own: clause 4 is missing in core, `description` leaves out the access limits and
  gives only an older admission total, and `license_terms` does not say that the user's duties continue after termination. Four are
  smaller: a limit on names and logos and a reporting duty are shortened; a contact person is listed as a maintainer; the agreement's
  signature block is repeated in a caveat; and `collection_mechanisms[0]` states as done what the source says sites were asked to do.
- **The comparison's conclusion:** as they stand, run 4's full record is better for a reader by a small margin (about three in four
  sure) and the core records are level (about two in three sure). Both records need a correction in `license_terms`. An amended run 2
  would be at least level with run 4 as it stands (fairly sure). Nobody compared the two with both amended. Run 4 has had one pass of
  this kind and run 2 two, so run 4 may have faults that were not found.
- Runs 1 and 3 were compared on these findings only. Run 1 has 36 populated slots, and run 3 failed a gate.

### The owner's ruling

**On 2026-12-26 the owner ruled that the missing clause does not count against run 2.** Run 2 stays the canonical CHORUS record, and
clause 4 is to be added to it as a logged correction before the CHORUS page is updated.

The lead put this question at 09:24:19Z, after the comparison above, and repeated it unchanged, last at 17:44:18Z:

> Do you want me to (1) keep run 2 as the final CHORUS record, with the missing clause not counting against it and to be added as a
> logged correction before the CHORUS page is updated, and (2) fix the correction command and prepare the text corrections for
> AI-READI, VOICE and CHORUS in separate pull requests, with nothing merged without your approval?

The owner's answer in the lead's session at 18:47:33Z, in full: "yes and yes".

- The lead had recommended it for four reasons: the registered rule keeps run 2; runs 2 and 4 both need a correction; run 4 had had no
  content review at that time (it has one since 2026-12-29); and no registered command can mark a run other than the rule's pick (issue #6497).
- The question names clause 4 only. The other points on which run 2 differs from its siblings are in the table above and in issue
  #7191; none was put to the owner as a reason against run 2.
- The ruling moves no mark and changes no record text. Like the VOICE ruling of 2026-12-01
  (`notes/release_series_2026-11-25/CANONICAL_SELECTION.md`), it is recorded in the note and the issue, not in the `canonical` block.
- The correction waited for a fix of `d4d review disposition` (issue #7205) and came in its own pull request.

**Corrected on 2026-12-27 (UTC).** Three edits in `license_and_use_terms.license_terms`, in the full and the core record:

- clause 4 is added (N1, issue #7188);
- the two reporting duties are stated with their own time limits (N2, issue #7189);
- identifying information that a user finds: the location is to be reported, not the information itself (N10 in issue #7189,
  found by the check of the draft corrections).

The old and the new wording are in the provenance record under `dispositions`. The rubric scores, the review and the comparison above
describe the text before these corrections.

## HTML

Rendered on 2026-12-28 UTC from the canonical record, after the corrections above:

- `data/d4d_html/concatenated/claudecode_release/2026-12-24a_claude-fable-5-2-claudecode-generic-v9_rep2/CHORUS_d4d.html` is the page
  as rendered. The flat `CHORUS_d4d.html` in `claudecode_release/` is the page `make gendoc` copies to the site. The 2026-11-25c
  per-label copy is kept as it was.
- The flat page's selection-record note links to this record on main, in words true of this series.
- `CHORUS_evaluation.html`, `_evaluation_rubric10.html` and `_evaluation_rubric20.html` show scoring 1 of run 2. Until 2026-12-30
  that was a scoring of the text before the corrections, and a note at the top of each said so. Since then it is one of the corrected
  text, by another evaluator (`notes/corrected_december_scores_2026-12-30/README.md`).

Commands, from the repository root:

```
d4d render generate-all --method claudecode_release \
    --label 2026-12-24a_claude-fable-5-2-claudecode-generic-v9_rep2 \
    --project CHORUS --publish                     # listed first, then run with --execute
python scripts/adhoc/link_selection_record_from_release_pages_6499_20261201.py
python scripts/adhoc/render_release_evaluation_pages_20261130.py --project CHORUS
python scripts/adhoc/note_corrections_on_release_evaluation_pages_20261228.py
```

The checks of all five pages are in the entry of 2026-12-28 under "HTML" in `notes/release_series_2026-11-25/CANONICAL_SELECTION.md`.
On 2026-12-29 UTC the datasheet page was rendered again with a changed renderer (issue 6506; the third entry of that date there): the
layout of nested table cells and of wide tables changed, and no value did.

## Not in the pull request that selected this record

- HTML pages, and any edit of a record.
- The launch and gate evidence itself, the scoring receipts and plans, and the wrappers that bind machine-local paths. They are
  kept outside the repository; `scoring_receipts_2026-12-24a.tsv` lists the receipts' hashes.
- The reports of the second check and of the comparison, which stay with the review files outside the repository.
- Presence evaluation: not run for this series.
