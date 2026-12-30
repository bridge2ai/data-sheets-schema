# Scores of the five corrected December datasheets, 2026-12-30

The five canonical December records were corrected between 2026-12-27 and 2026-12-29, after they had been scored. This
folder records the scorings of the corrected texts: three per rubric for each record, 30 in all. The evaluation pages of
the site show scoring 1 of these.

**These scores cannot be compared with those of the `2026-11-25_codex-gpt-6-astra-ultra-fast_root-scope-v6` instrument.**
The owner chose another evaluator for them. A difference between a record's two sets of scores mixes the correction of
the text with the change of evaluator, and nothing here separates the two. The five records can be compared with each
other. The canonical selections do not change: each was made among the runs of one project with the earlier instrument,
and the runs that were not selected were not scored with this one.

## Scores

Points in scorings 1, 2 and 3. Rubric10 is out of 50, rubric20 out of 88; the combined mean is the mean of the two percentages.

| Project | Record | rubric10, scorings 1/2/3 | rubric20, scorings 1/2/3 | rubric10 mean | rubric20 mean | combined mean |
|---|---|---|---|---|---|---|
| AI_READI | 2026-12-22b rep2 | 44 / 44 / 45 | 72 / 72 / 72 | 88.67% | 81.82% | **85.24** |
| CHORUS | 2026-12-24a rep2 | 33 / 33 / 34 | 62 / 62 / 60 | 66.67% | 69.70% | **68.18** |
| CM4AI | 2026-12-29a rep2 | 31 / 33 / 29 | 66 / 66 / 64 | 62.00% | 74.24% | **68.12** |
| VOICE | 2026-12-22b rep3 | 45 / 45 / 45 | 68 / 70 / 68 | 90.00% | 78.03% | **84.02** |
| VOICE_PEDIATRIC | 2026-12-16q rep1 | 40 / 40 / 40 | 67 / 65 / 65 | 80.00% | 74.62% | **77.31** |

The spread between scorings of the same record, pooled over the five, is s = 1.257 points of the combined score (10 degrees
of freedom), which gives T = 2 s sqrt(2/3) = 2.053, the quantity that `notes/score_selection_policy_2026-11-26.md`
registers for a gap between two three-scoring means. So AI_READI and VOICE are level here, and so are CHORUS and CM4AI.

## What was run

| | |
|---|---|
| Instrument | `2026-12-30_codex-gpt-6.3-astra-xhigh_root-scope-v6` |
| Evaluator | gpt-6.3-astra at effort xhigh, as each Codex session log records it; the model has no service tier |
| Scorer | `scripts/adhoc/score_semantic_rubric_codex_20261230.py`: the scorer of 2026-11-25 with another model and effort, no service tier and its own instrument id |
| Rubrics, agent definitions, output schemas | those of the earlier instrument, pinned by the same hashes |
| Command line | Codex CLI 0.172.0, the version of the other December scorings |
| Records | the full records on `main` at `6bd90b6cc`; each plan and each evaluation names the record's sha256 |
| Scope declarations | `data/evaluation_scope/corrected-2026-12-30/`, in the words of the earlier ones |
| Window | 2026-12-30T02:30:58Z to 04:10:26Z |

- One scoring (CHORUS, rubric10, scoring 1) was run and checked before the other 29 were started.
- All 30 were accepted at the first attempt. No session used a tool or a subagent.
- The prompt of a cell is the same in its three scorings.
- The scorer passes the 23 offline tests of the earlier scorer's root-scope mode and session reader, run against it with
  `scripts/adhoc/redirect_scorer_tests_plugin_20261230.py`.

## Files

- Scoring 1: `data/evaluation_llm/{rubric10,rubric20}_semantic/label_aware/2026-12-30_codex-gpt-6.3-astra-xhigh_root-scope-v6/`.
- Scorings 2 and 3: `data/evaluation_repeats/2026-12-30_codex-gpt-6.3-astra-xhigh_root-scope-v6/`.
- `rubric_scores.tsv`: one row per scoring, with the sha256 of its file. `scoring_receipts.tsv`: one row per run, with
  the hashes of its plan and receipt. Both are written by `scripts/adhoc/corrected_december_scores_tables_20261230.py`,
  which accepts a file only if exactly one accepted run produced its bytes. `scripts/adhoc/check_corrected_scoring_run_20261230.py`
  checks the runs against their session logs and validates each file a second time.
- The runs themselves, and the wrappers that started them, bind machine-local paths and are kept outside the repository.

## Pages

`scripts/adhoc/render_release_evaluation_pages_20261130.py` now names this instrument. The 15 evaluation pages were rendered
again. The note "Scored before later corrections" is gone from them, because the scored text is the present one;
`note_corrections_on_release_evaluation_pages_20261228.py` puts it back if a record is corrected again.
