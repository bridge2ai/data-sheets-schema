# Canonical selection, CHORUS, release runtime, 2026-12-26

Dates here are UTC. From 2026-12-26 the canonical CHORUS datasheet of the release runtime (`Claude Code (release)`, method
`claudecode_release`) is **run 2 (rep2)** of the series `2026-12-24a_claude-fable-5-2-claudecode-generic-v9`.

The series has one project and four runs: generic_v9 prompt, claude-fable-5-2, reasoning effort recorded as high, headless
Claude Code, repository commit `60078272e`, bundle `data/release_2026-12_chorus/CHORUS_preprocessed.txt` of
`source_manifest_2026-12_chorus.yaml`. `README.md` here has the run, gate and evidence-boundary record.

| Record | Populated slots | Validation | Transcript and record gates | Adverse review verdicts | Combined score (mean of 3 scorings) |
|---|---|---|---|---|---|
| rep1 | 36 | valid | pass | not reviewed | 63.62 |
| **rep2** | **44** | valid | pass | 2 | **68.09** |
| rep3 | 42 | valid | **fail** | not reviewed | not scored |
| rep4 | 44 | valid | pass | not reviewed | 69.46 |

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
- The owner approved the mark on 2026-12-26, with the record text unchanged, after seeing the slot counts, the rubric scores and
  the review findings below.

Only run 2 was reviewed, after the slot counts and scores had named it. The other three records have no content review, so their
adverse counts are unknown, not zero, and no comparison between the runs was made on content.

**The command also demoted the previous mark.** The release-runtime mark on `2026-11-25c…_rep2` moved to that record's
`canonical_history`, and it gained `canonical_superseded_by`. The agentic canonical (series 2026-11-22b) and the API canonical are
kept, as the command's output says.

**The site is unchanged.** The CHORUS page still shows the 2026-11-25c record. Rendering the new record is a separate decision, and
until it is made the canonical record and the site page differ.

## Rubric scores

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

A second, independent check tested both findings, read the whole bundle, and compared every statement of the record on nine topics
with its sources: privacy, access, consent, permitted uses, license, size, who is in the data, version and dates, and funding. **It
found no false and no unsupported statement on these topics, and none that follows a lower-ranked source against a higher one.** It
found nine further points; one of them matters to a reader. **The record is unchanged and no disposition has been recorded for any
finding.**

| # | From | Slot | Result of the independent check |
|---|---|---|---|
| **N1** | check | `license_and_use_terms.license_terms`, `prohibited_uses` | **Confirmed. A condition of the data access agreement is left out; matters to a reader: see below and issue #7188** |
| R1 | review, rule-08 | `variables[3].description`, `variables[3].derivation` | Partly: the content is in the description and its own field is empty; nothing is lost |
| R2 | review, rule-22 | `data_collectors[0]` | Partly: one entry stands for several organizations; no source names them, and the entry says so |
| N2 | check | `license_and_use_terms.license_terms` | Confirmed: two reporting duties with different timing are joined in one sentence |
| N3 | check | `license_and_use_terms.license_terms` | Confirmed: several standard legal clauses are left out, and the summary does not say that it is partial |
| N4 | check | `is_deidentified` | Confirmed as a gap: empty, because no source states the status of the released data as a whole; the record does not say that the question is open |
| N5 | check | `instances[0].counts` | Partly: on another base than the other counts; disclosed beside the number, except that the date of one source is unknown |
| N6 | check | `splits[1].split_details`, `splits[2].split_details` | Confirmed, slight: stated more firmly than in the source |
| N7 | check | `intended_uses[1].description` | Confirmed: the end date that the source gives, now past, is left out |
| N8 | check | `keywords[6]`, `keywords[11]` | Partly: terms of the funded project that the current release does not cover |
| N9 | check | `source_caveats`, core record | Confirmed: explains `variables`, a slot the core record does not have |

**N1, the missing condition.** Clause 4 of the CHoRUS Data Access Agreement (version 1.0.0, source `data_agreement`, tier 2) requires
the data user to take care not to disclose the identity of any person or institution in a publication or other communication. Neither
the full nor the core record mentions it. The neighboring clauses are all summarized, so the summary reads as complete. The present
CHORUS site page lacks it too, and does not name the agreement. Issue #7188 holds the decision, to be made before that page is next
updated. The other points are in issue #7189.

The check also noted three minor points that it did not number: one use limit is in three slots but not in the top-level
`description`; the records do not say that the sources are silent on consent and ethics approval; and a lower-ranked funding page
words the planned size differently, which the record does not mention.

## Not in this change

- HTML pages, and any edit of a record.
- The launch and gate evidence itself, the scoring receipts and plans, and the wrappers that bind machine-local paths. They are
  kept outside the repository; `scoring_receipts_2026-12-24a.tsv` lists the receipts' hashes.
- The independent check's own reports, which stay with the review files outside the repository.
- Presence evaluation: not run for this series.
