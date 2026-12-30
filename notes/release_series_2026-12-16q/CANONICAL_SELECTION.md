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

## The site's page (2026-12-20)

The change that recorded the mark rendered no HTML, and the site's VOICE_PEDIATRIC page was still
the 2026-11-25c rep2 page. On 2026-12-20 UTC a later change rendered the page again from rep1 of
this series, so the site's page and the canonical record are now the same record:

- `data/d4d_html/concatenated/claudecode_release/2026-12-16q_claude-fable-5-2-claudecode-generic-v9_rep1/VOICE_PEDIATRIC_d4d.html`
  is the page as rendered, and the flat `VOICE_PEDIATRIC_d4d.html` beside it in
  `claudecode_release/` is the page `make gendoc` copies to the site. The 2026-11-25c rep2
  per-label copy is kept as it was.
- The flat page's selection-record note links to this record on main, in words written for a
  one-dataset series of three replicates. The notes of the other four pages, which then linked to
  `notes/release_series_2026-11-25/CANONICAL_SELECTION.md`, were unchanged (since 2026-12-29
  none links there).
- `VOICE_PEDIATRIC_evaluation.html`, `_evaluation_rubric10.html` and `_evaluation_rubric20.html`
  show scoring 1 of rep1, the root-scope v6 evaluations in `data/evaluation_llm/` (since 2026-12-30
  those of the corrected text, by another evaluator: `notes/corrected_december_scores_2026-12-30/README.md`).

Commands, from the repository root:

```
d4d render generate-all --method claudecode_release \
    --label 2026-12-16q_claude-fable-5-2-claudecode-generic-v9_rep1 \
    --project VOICE_PEDIATRIC --publish            # listed first, then run with --execute
python scripts/adhoc/link_selection_record_from_release_pages_6499_20261201.py
python scripts/adhoc/render_release_evaluation_pages_20261130.py --project VOICE_PEDIATRIC
```

The link script, its verifier and the verifier's negative cases were changed in place for this
page, each with a dated paragraph in its docstring: the page is checked against this record, the
other four against the 2026-11-25 record (since 2026-12-29 none). `find_pins_of_release_pages_6502_20261201.sh` now
exits 2 only when it finds fewer than ten files, since the per-label copy added here is an
eleventh (a dated comment says so). It checks that at least ten files are found, not which.

Checks, on all five pages, with `--base origin/main` (`3d1f8e6ca`) where a base is needed:

| Check | Result |
|---|---|
| `find_pins_of_release_pages_6502_20261201.sh origin/main`, before any change | 10 files searched, 0 pins |
| `find_pins_of_release_pages_6502_20261201.sh HEAD`, with this change | 11 files searched, 0 pins |
| the three earlier VOICE_PEDIATRIC evaluation pages: their digests searched at origin/main | 0 pins |
| `link_selection_record_from_release_pages_6499_20261201.py --check` | 5 pages, 0 notes missing; a second run inserts 0 |
| `verify_selection_record_link_pages_6499_20261201.py --rendered-after-base` | 5 of 5 pages pass |
| `negative_cases_verify_selection_record_link_pages_6503_20261201.py --rendered-after-base` | both unbroken pages pass; 21 of 21 cases fail as expected (9 VOICE, 12 VOICE_PEDIATRIC) |
| `audit_release_page_value_coverage_6502_20261201.py --compare-with-render` | 0 of 2,708 record values absent, 0 table problems; per-label copy equals a render made now on 3 of 5 pages |
| `verify_release_evaluation_pages_6484_20261130.py` | 15 of 15 pages pass, 6,378 checks (VOICE_PEDIATRIC: 3 pages, 1,250 checks) |

The two pages whose per-label copy differs from a render made now are CM4AI and VOICE, which this
change does not touch: the page renderer changed after their render of 2026-12-01 (issues 6520,
6542 and 6543).

## Rubric scores

*(2026-12-30:)* rep1's scores here are those of its text before the later corrections; rep2 and rep3 were not corrected. Rep1 was
scored again as corrected, by another evaluator, so the two sets cannot be compared:
`notes/corrected_december_scores_2026-12-30/README.md`.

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
  validator and published byte for byte; none was refused. `scoring_receipts_2026-12-16q.tsv`
  gives each run's receipt status and exit codes, with the sha256 of its output, plan and
  receipt. `vp_16q_data_pr_tables_20261217.py --receipts DIR` reads the receipts and refuses a
  cell without exactly one accepted run whose output is the committed file.
- Scoring 1 is in `data/evaluation_llm/{rubric10,rubric20}_semantic/label_aware/<instrument>/`,
  scorings 2 and 3 in `data/evaluation_repeats/<instrument>/scoring_rep{2,3}/`, and
  `data/evaluation_repeats/<instrument>/scorings_2026-12-16q.tsv` lists all 18 cells.
- The combined score is the mean of the two rubric percentages, scoring k paired with scoring k.
- **Which noise estimate gives 1.615.** `score_gap_v1` (`notes/score_selection_policy_2026-11-26.md`)
  pools the within-record standard deviation over the records of the series being selected.
  For this series that is three records: s = 0.989 points with 6 degrees of freedom, so the
  threshold for a gap between two means of three scorings is T = 2 s sqrt(2/3) = 1.615 points.
  The November scorings on the same instrument give larger estimates
  (`notes/root_scope_v6_scoring_variation_2026-11-26.md`):
  - all 15 records of 2026-11-25c: s = 1.26 with 30 degrees of freedom, so T = 2.06 from
    the rounded s (that note prints 2.05, from the unrounded s);
  - its three VOICE_PEDIATRIC records alone: s = 1.84 with 6 degrees of freedom, so T is
    about 3.0.

  Rep1 leads rep2 by 2.05 points. That is more than this series' threshold, not more than the
  November all-project one and well short of the November VOICE_PEDIATRIC one. Whether the gap
  exceeds scoring noise therefore depends on the estimate, and this series' three records give
  the smallest one. **The pick does not depend on it.** The rule replaces the command's pick
  only when another replicate's mean exceeds the pick's by more than T. Rep1 is both the pick
  and the highest mean, so no replicate replaces it under any of the three estimates. Rep1 is
  also at least equal on each rubric's mean.
- The mark was recorded without `--score-policy`, so its `canonical` block names the command's
  criterion and carries no score block.
- These scores describe different records of a different bundle from the 2026-11-25c scorings, so
  a difference between the two series is not a measurement of one input.

## Content reviews

Each record has one `d4d-review-record` review: `VOICE_PEDIATRIC_review.yaml` beside the core
record, with its pack and instruction. Adverse verdicts are 4 for rep1, 0 for rep2 and 5 for rep3.
They are reported only (#835) and did not decide the pick. All three reviews record the reviewer
model `claude-opus-5-5`, the reviewer of the 2026-11-25c reviews too; since 2026-12-17
`tests/data/reviewer_basis.json` declares it for this arm.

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
| rep3 | rule-07 | `data_collectors[0].name` | different | absent | absent; the charge says no collector is named |
| rep3 | rule-10 | `publisher` | same, charged | absent | charged |

- Three of rep1's four findings are shared with rep3, whose review charged them too. Rule 08 is
  rep1's alone: it leaves empty two slots that both siblings fill.
- Rep2 holds none of the charged values.
- The same value was passed in one review and charged in another twice: rep3's rule 01 and the
  `collector_details` part of rule 07.
- Rep3's rule-07 evidence was checked against this table on 2026-12-17 (issue #7023). It names
  two slots. It charges `data_collectors[0].collector_details`, which names no collector and
  carries recruitment facts. It names `sampling_strategies[0].source_data` only as the
  neighboring slot those facts answer, where in rep3 the same text already sits; that slot is
  not charged and has no row. In rep1 that slot is empty (rep1's rule 08). The evidence does
  not name `data_collectors[0].name`; that row records the "names no collector" half of the
  charge. Rep3 has no name there, rep1 has one, and rep2 has no `data_collectors`. Rep1's
  "passed" for `collector_details` is rep1's overall rule-07 verdict; its rule-07 evidence does
  not mention `data_collectors`.
- The review findings name full-record paths. The core record carries the same values for all
  four rep1 findings: the same `publisher`, the same `collection_mechanisms[1]` entry with its
  `name`, and the same `sampling_strategies[0]` and `human_subject_research`, each without the
  slot rule 08 finds empty. Each rep1 finding therefore applies to the core record too.
- `notes/score_selection_policy_2026-11-26.md` lets a finding count against a replicate where its
  siblings differ, but only by the owner's ruling. The owner has made no such ruling on these
  findings, and none moved the pick.

## Dispositions

All four rep1 findings (rule 05, 08, 10 and 22) were recorded as `retain` on 2026-12-17, under
`dispositions` in rep1's provenance record, by `d4d review disposition`. Retain was chosen
because the one-leaf `amend` route cannot express these corrections: rule 05 and rule 22
would split an entry, rule 08 would add slots the record lacks, and rule 10 would remove a
value. Each `retain` documents the finding and leaves the record as generated. Correcting
any of them would need another recorded route; that is the owner's call.

## Corrections of 2026-12-29

The corrections made to the VOICE record on 2026-12-27 had not been checked against this record,
which uses the same kind of agreements. A check on 2026-12-29 found most of the same gaps, and one
more that VOICE also had (issue #7249).
On the owner's word, five logged corrections (`d4d review disposition`, UTC dates) were made in
rep1, each in the full and the core record:

1. `license_and_use_terms.license_terms`: what publications may not contain about participants, and
   the duty to obtain and keep the approvals that the data provider requires;
2. `prohibited_uses[3].description`: the exceptions to the data-transfer rule, with their conditions;
3. `raw_sources[0].source_caveats`: the date and status of the controlled-access form;
4. `raw_sources[0].raw_data_details`: the conditions of that form on persons and project, and on the
   ethics review and its proof;
5. `license_and_use_terms.license_terms` again: the permitted exceptions to the duty to destroy the
   data.

The old and the new wording are in rep1's provenance record under `dispositions`. The rubric scores
and the review findings on this page describe the text before these corrections. The selection does
not change. Rep2 and rep3 have some of the same gaps and were not corrected; they are not shown on
the site. One statement on missing data was left as it is, because its source contradicts itself.
The VOICE record states more of the same controlled-access form than this record does. At least five
points were left out here: what happens to the data when the agreement ends; that the date on the form
is more than a year before the release; and the terms that VOICE gives in
`third_party_sharing[0].description`, in `confidential_elements[1].confidentiality_details` and, as one
clause, in `data_governance.access_review_process`.

The site's VOICE_PEDIATRIC page and its three evaluation pages were rendered again from the corrected
record on 2026-12-29 UTC (the page's own line "Generated on" gives the local date, 2026-12-28). A note
at the top of each evaluation page says that its scores predate the corrections. The commands are those
above, and then `python scripts/adhoc/note_corrections_on_release_evaluation_pages_20261228.py`. The
checks are in the first entry of 2026-12-29 under "HTML" in
`notes/release_series_2026-11-25/CANONICAL_SELECTION.md`. Later that day the datasheet page was
rendered again with a changed renderer (issue 6506; the third entry of that date there): the layout of
nested table cells and of wide tables changed, and no value did. On 2026-12-30 the three evaluation
pages were rendered again with scores of the corrected text, and their note is gone (`notes/corrected_december_scores_2026-12-30/README.md`).

## Not in this change

- HTML pages, and any edit of a record: made by later changes (see above).
- The launch and gate evidence itself (transcripts, gate files, launch records, driver logs).
  `README.md` here summarizes it, with each gate's exit lines and an evidence-boundary
  statement for rep2 and rep3. The files carry machine-local paths and stay outside the
  repository.
- The launch and scoring wrappers that bind machine-local paths
  (`plan_vp_16q_root_scope_scoring_20261216.sh`, `vp_16q_scoring_codex0172_20261217.sh`,
  `vp_16q_score_summary_20261217.py`), and the scoring receipts and plans. They are kept with
  the run evidence outside the repository; `scoring_receipts_2026-12-16q.tsv` lists the
  receipts' hashes. The scoring commands are those of
  `scripts/adhoc/score_semantic_rubric_codex_20261125.py` at `9452a5c49`.
- Presence evaluation: not run for this series.
