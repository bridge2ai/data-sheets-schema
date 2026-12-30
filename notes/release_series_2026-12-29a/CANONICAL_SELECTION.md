# Canonical selection, CM4AI, release runtime, 2026-12-29

Dates here are UTC. From 2026-12-29 the canonical CM4AI datasheet of the release runtime (`Claude Code (release)`, method
`claudecode_release`) is **run 2 (rep2)** of the series `2026-12-29a_claude-fable-5-2-claudecode-generic-v9`.

The series has one project and three runs: generic_v9 prompt, claude-fable-5-2, reasoning effort recorded as high, headless
Claude Code, repository commit `9188bf94c`, bundle `data/release_2026-12/CM4AI_preprocessed.txt` of
`source_manifest_2026-12.yaml`. `README.md` here has the run, gate and evidence-boundary record.

| Record | Populated slots | Validation | Transcript and record gates | Adverse review verdicts | Combined score (mean of 3 scorings) |
|---|---|---|---|---|---|
| rep1 | 42 | valid | pass, but see below | 2 | 68.03 |
| **rep2** | **48** | valid | pass | 4 | **70.83** |
| rep3 | 39 | valid | pass | 4 | 65.36 |

**Run 1 made and removed a scratch subfolder,** the act for which run 3 of the CHORUS series 2026-12-24a failed. Its gate ran after the
removal and could not see it (`README.md`, "What run 1's gate did not see", issue #7250). Run 1 was not judged again. It did not affect
the pick.

## How it was chosen

Recorded on 2026-12-29 with
`d4d runs select --method claudecode_release --project CM4AI --config 2026-12-29a_claude-fable-5-2-claudecode-generic-v9 --execute`.
The pick is the command's own rule: full and core both validate, then most populated slots, then lowest label.

- Run 2 leads by 6 slots. The command calls that a thin margin and reads it as "no reason to prefer another", not as "clearly best".
- Run 2 also has the highest combined score and the highest mean on each rubric ("Rubric scores" below).
- **On content alone the check of the reviews put run 1 first, run 3 close behind, and run 2, the run marked here, last.** Run 2 has
  three points that can mislead a reader, run 1 none and run 3 one ("Content review findings" below). They were corrected in run 2 by
  logged corrections, in a pull request of their own (N1 in `description` only).
- The owner approved the mark on 2026-12-29, after seeing the slot counts, the scores (of run 3 five of six), the three points, their
  number in each run, the check's preference for run 1 and what run 1 did with its scratch folder. That the check put run 2 last was
  said in those words only later, with the question about merging this change. The owner's word also covers the preparation of the three
  corrections. The change that recorded the mark left the record text unchanged.

**The command also demoted the previous mark.** The release-runtime mark on `2026-11-25c…_rep2` moved to that record's
`canonical_history`, and it gained `canonical_superseded_by`. The agentic canonical (series 2026-11-22b) and the API canonical are
kept, as the command's output says.

**The site.** The change that recorded the mark rendered no HTML, and the CM4AI page still showed the 2026-11-25c record. A later change
of the same day rendered the page from the record marked here, with its corrections ("HTML" below).

## Rubric scores

*(2026-12-30:)* run 2's scores here are those of its text before the later corrections; the other runs were not corrected. Run 2 was
scored again as corrected, by another evaluator, so the two sets cannot be compared:
`notes/corrected_december_scores_2026-12-30/README.md`.

`rubric_scores_root_scope_v6.tsv` has one row per evaluation file with its sha256. It is written by
`scripts/adhoc/release_cm4ai_29a_data_pr_tables_20261229.py`, which reads only the `overall_score` numbers. Rubric10 is out of 50,
rubric20 out of 88.

| Record | rubric10, scorings 1/2/3 | rubric20, scorings 1/2/3 | rubric10 mean | rubric20 mean | combined mean |
|---|---|---|---|---|---|
| rep1 | 31 / 32 / 32 | 64 / 64 / 64 | 63.33% | 72.73% | 68.03 |
| **rep2** | 34 / 35 / 31 | 66 / 66 / 66 | 66.67% | 75.00% | **70.83** |
| rep3 | 30 / 27 / 30 | 64 / 64 / 64 | 58.00% | 72.73% | 65.36 |

- Instrument: `2026-11-25_codex-gpt-6-astra-ultra-fast_root-scope-v6`, scorer at `9452a5c49`, through Codex CLI 0.172.0, as for the
  2026-12-22b and 2026-12-24a series. All 18 cells are measured, and every published file is byte-identical to the validated output
  (`scoring_receipts_2026-12-29a.tsv`: 19 runs, 18 accepted).
- **One scoring was refused and replaced once.** The validator refused scoring 3 of run 3 on rubric10, because the evaluation counted a
  list of the record wrongly. The owner approved one replacement; it was accepted, with the same prompt (attempt 02 in the receipts
  table). The lead had not read the refused output's scores. The mark was recorded at 08:39Z, five minutes before the
  replacement was published. The command's rule does not read scores.
- The three scope files (`data/evaluation_scope/2026-12-29a/`) were written by the scoring wrapper, which is kept outside the
  repository. `scripts/adhoc/build_root_scope_declarations_cm4ai_29a_20261229.py` reproduces them byte for byte.
- **The registered score rule agrees with the pick.** `score_gap_v1` (`notes/score_selection_policy_2026-11-26.md`) replaces the
  command's pick only when another record's combined mean exceeds the pick's by more than T. None does. Pooled over the three records,
  s = 1.599 points with 6 degrees of freedom and T = 2.611 points. Run 2 leads run 1 by 2.80 points, more than T, and is ahead on
  both rubrics.
- The mark was recorded without `--score-policy`, so the `canonical` block names the command's criterion and carries no score block.
- The combined means of the 2026-11-25c records are 67.27, 65.99 (the previous canonical record) and 62.75. The bundles differ in one
  line that names the manifest, but the schema, three playbook files and the schema digest changed too (`README.md`), so a difference
  between the two series is not a measurement of one input.

## Content review findings

Each run has one `d4d-review-record` review (`CM4AI_review.yaml` beside the core record, with its pack and instruction). Every item is
answered. The reviewer model is `claude-opus-5-6`, as for the other December series. The counts (2, 4 and 4 adverse verdicts) are
reported only (#835), are not a ranking, and decided nothing.

A second check, by another session of the same model, tested the ten findings against the sources and compared all three records on nine
topics: release identity, license and access, permitted uses, human subjects, cell lines, data types and size, what is not yet released,
funding, and related datasets. **It found no false statement in any run, and none that follows a lower-ranked source against a higher one
without saying so.** Of the ten findings seven are confirmed, three partly, none refuted. The full list, by run, is in issue #7253.

These points can mislead a reader. "Yes" means that the run has the point and it can mislead there, "in part" that the run has some of it
and it does not mislead there, "no" that the run does not have it:

| # | Point | Slot | Run 1 | Run 2 | Run 3 |
|---|---|---|---|---|---|
| **P4** | The rule of a programme event stands as this dataset's access review | `data_governance.access_review_process`; in runs 1 and 3 `data_governance.description` | in part | **yes** | in part |
| **N3** | The access level of the current release's files, and how they must be downloaded, are left out | `distribution_formats[0].description` | no | **yes** | no |
| **N1** | The project page's totals for size and counts are not tied to the files; the files that the current release lists add up to far less | `description`, `instances[0-3].counts` | in part | **yes** | yes |

- **The check's order on content alone is run 1, run 3, run 2.** It calls the gap between runs 1 and 3 small, and N1 borderline. It puts
  run 2 last because of P4 and N3: access is where a reader most needs the statement of the current release.
- As points that can mislead, P4 and N3 are run 2's alone. A finding may count against a run only where the others differ, and only by the owner's
  ruling (`notes/score_selection_policy_2026-11-26.md`). The owner was shown them and chose run 2 with all three corrected.
- The other points in the issue concern slot fit, missing caveats and wording. The check found none of them misleading.

**Corrected on 2026-12-29 (UTC), on the owner's decision (issue #7253).** Three logged edits in run 2 (`d4d review disposition`), each in
the full and the core record:

1. `distribution_formats[0].description` (N3): the access level that the current release gives its files, and how it says they must be
   downloaded;
2. `data_governance.access_review_process` (P4): that the current release does not state the event's rule, and what its page states on
   access instead;
3. `description` (N1): that the totals are those of the project page, and what the files listed by the current release add up to. The sum
   is computed for this datasheet and says so. The other slot of N1, `instances[0-3].counts`, was left as it is: each of the four
   entries has its own caveat.

The wording was drafted from the sources and checked by a second session, which changed edit 2. The old and the new wording are in the
provenance record under `dispositions`. The scores, the review above and the run's report (`CM4AI_reconciliation.md`, with the hashes it
gives) describe the text before these corrections. Line 202 of the report and item `rule-18` of `CM4AI_review.yaml` no longer hold,
because edit 3 added a computed figure. The other points stay as they are. Runs 1 and 3 were not corrected. The selection does not change.

## HTML

Rendered on 2026-12-29 UTC from the canonical record, after the corrections above:

- `data/d4d_html/concatenated/claudecode_release/2026-12-29a_claude-fable-5-2-claudecode-generic-v9_rep2/CM4AI_d4d.html` is the page
  as rendered. The flat `CM4AI_d4d.html` in `claudecode_release/` is the page `make gendoc` copies to the site. The 2026-11-25c
  per-label copy is kept as it was.
- The flat page's selection-record note links to this record on main, in words true of this series.
- `CM4AI_evaluation.html`, `_evaluation_rubric10.html` and `_evaluation_rubric20.html` show scoring 1 of run 2. Until 2026-12-30
  that was a scoring of the text before the corrections, and a note at the top of each said so. Since then it is one of the corrected
  text, by another evaluator (`notes/corrected_december_scores_2026-12-30/README.md`).

Commands, from the repository root:

```
d4d render generate-all --method claudecode_release \
    --label 2026-12-29a_claude-fable-5-2-claudecode-generic-v9_rep2 \
    --project CM4AI --publish                      # listed first, then run with --execute
python scripts/adhoc/link_selection_record_from_release_pages_6499_20261201.py
python scripts/adhoc/render_release_evaluation_pages_20261130.py --project CM4AI
python scripts/adhoc/note_corrections_on_release_evaluation_pages_20261228.py
```

The checks of all five pages are in the second entry of 2026-12-29 under "HTML" in `notes/release_series_2026-11-25/CANONICAL_SELECTION.md`.
Later that day the datasheet page was rendered again with a changed renderer (issue 6506; the third entry of that date there): the
layout of nested table cells and of wide tables changed, and no value did.

## Not in the pull request that selected this record

- HTML pages, and any edit of a record. The corrections listed above came later.
- The launch and gate evidence itself, the scoring receipts and plans, and the wrappers that bind machine-local paths. They are
  kept outside the repository; `scoring_receipts_2026-12-29a.tsv` lists the receipts' hashes.
- The report of the second check, which stays with the review files outside the repository.
- Presence evaluation: not run for this series.
