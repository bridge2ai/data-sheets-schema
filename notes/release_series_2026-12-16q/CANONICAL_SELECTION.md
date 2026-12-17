# Canonical selection, VOICE_PEDIATRIC, release runtime, 2026-12-17

Dates here are UTC. From 2026-12-17 the canonical VOICE_PEDIATRIC datasheet of the release
runtime (`Claude Code (release)`, method `claudecode_release`) is rep1 of the series
`2026-12-16q_claude-fable-5-2-claudecode-generic-v9`. The series has VOICE_PEDIATRIC only, three
replicates: generic_v9 prompt, claude-fable-5-2, reasoning effort recorded as high, headless Claude
Code, repository commit `d0bebe7a8`, bundle `data/release_2026-12/VOICE_PEDIATRIC_preprocessed.txt`.
The 2026-11-25c series read `data/preprocessed/concatenated/VOICE_PEDIATRIC_preprocessed.txt`.

| Replicate | Populated slots | Validation | Adverse review verdicts | Combined score (mean of 3 scorings) |
|---|---|---|---|---|
| **rep1** | **62** | valid | 4 | **79.54** |
| rep2 | 52 | valid | 0 | 77.49 |
| rep3 | 54 | valid | 5 | 72.46 |

## How it was chosen

Recorded at 05:07 on 2026-12-17 with
`d4d runs select --method claudecode_release --project VOICE_PEDIATRIC --config 2026-12-16q_claude-fable-5-2-claudecode-generic-v9 --execute`.
The pick is the command's own rule: full and core both validate, then most populated slots,
then lowest label. Rep1 leads the runner-up by 8 slots, which the command calls a thin margin.
The owner approved recording rep1 on 2026-12-17, in the lead's session, after seeing the slot
counts, the rubric scores, the review counts and the sibling comparison below.

**The command also demoted the previous mark.** The release-runtime mark on
`2026-11-25c_claude-fable-5-2-claudecode-generic-v9_rep2` moved to that record's
`canonical_history`, and the record gained `canonical_superseded_by` naming 2026-12-16q rep1.
That is how the command keeps one canonical record per project and runtime. The agentic
canonical (`2026-11-22b_claude-opus-5-5-claudecode-generic-v9_rep2`) is kept, as the command's
output says.

## The site is not changed

This change renders no HTML. The site's VOICE_PEDIATRIC page comes from the committed
`data/d4d_html/concatenated/claudecode_release/VOICE_PEDIATRIC_d4d.html`, which is still the
2026-11-25c rep2 page. Until the page is rendered again from the new record, which needs its own
decision, the repository's canonical VOICE_PEDIATRIC release record and the site's page are
different records.

## Rubric scores

`rubric_scores_root_scope_v6.tsv` has one row per evaluation file with its sha256. It is written by
`scripts/adhoc/vp_16q_data_pr_tables_20261217.py`, which reads only the `overall_score` numbers.
Rubric10 is out of 50, rubric20 out of 88.

| Replicate | rubric10, scorings 1/2/3 | rubric20, scorings 1/2/3 | rubric10 mean | rubric20 mean | combined mean |
|---|---|---|---|---|---|
| **rep1** | 40 / 41 / 40 | 69 / 69 / 69 | 80.67% | 78.41% | **79.54** |
| rep2 | 39 / 37 / 40 | 67 / 69 / 69 | 77.33% | 77.65% | 77.49 |
| rep3 | 35 / 38 / 37 | 65 / 61 / 63 | 73.33% | 71.59% | 72.46 |

- Instrument: `2026-11-25_codex-gpt-6-astra-ultra-fast_root-scope-v6`, the instrument of the
  2026-11-25c scorings: gpt-6-astra through the Codex CLI at effort ultra, scorer at `9452a5c49`.
  The CLI was Codex 0.172.0, installed privately for these scorings; its entry point has the same
  sha256 as the one the November scorings ran. All 18 runs were validated by the strict exact-file
  validator and published byte for byte; none was refused.
- Scoring 1 is in `data/evaluation_llm/{rubric10,rubric20}_semantic/label_aware/<instrument>/`,
  scorings 2 and 3 in `data/evaluation_repeats/<instrument>/scoring_rep{2,3}/`, and
  `data/evaluation_repeats/<instrument>/scorings_2026-12-16q.tsv` lists all 18 cells.
- The combined score is the mean of the two rubric percentages, scoring k paired with scoring k.
  The pooled within-record standard deviation of one combined scoring is 0.989 percentage points
  (6 degrees of freedom), so the `score_gap_v1` threshold for a gap between two means of three
  scorings is 2 s sqrt(2/3) = 1.615 points (`notes/score_selection_policy_2026-11-26.md`). Under
  that rule rep1, the command's pick, is also the highest mean, so no replicate replaces it. Rep1
  leads rep2 by 2.05 points, more than the threshold, and is at least equal on each rubric's mean.
  The mark was recorded without `--score-policy`, so its `canonical` block names the command's
  criterion and carries no score block.
- These scores describe different records of a different bundle from the 2026-11-25c scorings, so
  a difference between the two series is not a measurement of one input.

## Content reviews

Each record has one `d4d-review-record` review: `VOICE_PEDIATRIC_review.yaml` beside the core
record, with its pack and instruction. Adverse verdicts are 4 for rep1, 0 for rep2 and 5 for rep3.
They are reported only (#835) and did not decide the pick.

A subagent compared each charged slot with the sibling records and reported only whether each
sibling holds the same value, a different one or none. The lead read no record value.

| Charged replicate | Rule | Slot | rep1 | rep2 | rep3 |
|---|---|---|---|---|---|
| rep1 | rule-05 | `collection_mechanisms[1]` | charged | different | same, charged |
| rep1 | rule-08 | `sampling_strategies[0].source_data`, `human_subject_research.irb_approval` | charged | different | different |
| rep1 | rule-10 | `publisher` | charged | absent | same, charged |
| rep1 | rule-22 | `collection_mechanisms[1].name` | charged | different | same, charged |
| rep3 | rule-01 | `preprocessing_strategies[0].used_software[0].license` | same, passed | absent | charged |
| rep3 | rule-05, rule-22 | `collection_mechanisms[1]` and its `name` | same, charged | different | charged |
| rep3 | rule-05, rule-22 | `collection_mechanisms[2]` and its `name` | different | different | charged |
| rep3 | rule-07 | `data_collectors[0].collector_details` | same, passed | absent | charged |
| rep3 | rule-07 | `data_collectors[0].name` | different | absent | charged |
| rep3 | rule-10 | `publisher` | same, charged | absent | charged |

- Three of rep1's four findings are shared with rep3, whose review charged them too. Rule 08 is
  rep1's alone: it leaves empty two slots that both siblings fill.
- Rep2 holds none of the charged values.
- The same value was passed in one review and charged in another twice: rep3's rule 01 and the
  `collector_details` part of rule 07.
- No finding concerns the core record.
- `notes/score_selection_policy_2026-11-26.md` lets a finding count against a replicate where its
  siblings differ, but only by the owner's ruling. The owner has made no such ruling on these
  findings, and none moved the pick.

## Not in this change

- HTML pages (see above).
- The launch and gate evidence of the series, and the launch and scoring wrappers that bind
  machine-local paths (`plan_vp_16q_root_scope_scoring_20261216.sh`,
  `vp_16q_scoring_codex0172_20261217.sh`, `vp_16q_score_summary_20261217.py`). They are kept
  with the run evidence outside the repository. The scoring commands are those of
  `scripts/adhoc/score_semantic_rubric_codex_20261125.py` at `9452a5c49`.
- Presence evaluation: not run for this series.
