# Repeat scorings on `2026-11-25_codex-gpt-6-astra-ultra-fast_root-scope-v6`

Scorings 2 and 3 of the 15 records of `2026-11-25c_claude-fable-5-2-claudecode-generic-v9`,
30 files each, in `scoring_rep2/` and `scoring_rep3/` by rubric family. Scoring 1 is in
`data/evaluation_llm/{rubric10,rubric20}_semantic/label_aware/2026-11-25_codex-gpt-6-astra-ultra-fast_root-scope-v6/` and is not copied
here. Existing readers of `data/evaluation_llm` do not look in this directory, so no
scoring is counted twice.

- Every file here was written by the same measured scorer, prompt and inputs as
  scoring 1, validated by the strict exact-file validator, and published byte for byte
  from the validated copy.
- `scorings.tsv` lists all 90 cells: state, published attempt, points, maximum, sha256
  and path, and for a replaced cell the reason attempt 1 was refused. It is written by
  `scripts/adhoc/root_scope_triplicate_manifest_20261126.py` from the result of
  `scripts/adhoc/verify_root_scope_repeats_20261126.py`.
- Three scoring-3 cells are replacements (attempt 2) of refused runs. See
  `notes/root_scope_v6_scoring_variation_2026-11-26.md`, which also reports the
  run-to-run variation.
- The repeat and replacement paths are described in
  `notes/root_scope_repeat_scoring_20261126.md`.
- The launch wrappers bind machine-local paths and are kept with the run evidence, not
  in this repository; the commands they run are those of
  `scripts/adhoc/repeat_root_scope_scoring_20261126.py`.

## VOICE_PEDIATRIC 2026-12-16q (added 2026-12-17)

Scorings 2 and 3 of the three records of `2026-12-16q_claude-fable-5-2-claudecode-generic-v9`
(VOICE_PEDIATRIC only), 6 files each in `scoring_rep2/` and `scoring_rep3/`. Scoring 1 is in
`data/evaluation_llm/{rubric10,rubric20}_semantic/label_aware/2026-11-25_codex-gpt-6-astra-ultra-fast_root-scope-v6/`.

- Same instrument and scorer as above, through Codex CLI 0.172.0. All 18 runs were validated and
  published byte for byte from the validated copy; none was refused.
- `scorings_2026-12-16q.tsv` lists the 18 cells in the columns of `scorings.tsv`. It is written by
  `scripts/adhoc/vp_16q_data_pr_tables_20261217.py --receipts DIR`, which takes each cell's
  state, published attempt and refusals from the scoring receipts under `DIR`. A cell counts
  only with exactly one accepted run (`VALIDATED_AND_PUBLISHED`, both exit codes 0, plan hash
  bound, output hash equal to the validated input), and the output of that run must be the
  committed file; the script stops on a cell without one. Any earlier run of a cell is listed
  as a refused attempt with its reason (none in this series); a refused attempt numbered after
  the accepted one, or a run directory without `plan.json` or `receipt.json`, stops the
  script. The receipts and plans bind machine-local paths and are kept with the
  run evidence, not in this repository.
  `notes/release_series_2026-12-16q/scoring_receipts_2026-12-16q.tsv` lists each run with the
  sha256 of its output, plan and receipt.
- `scorings.tsv` still lists only the 90 cells of the 2026-11-25c series. The three 2026-11-26
  scripts named above (`root_scope_triplicate_manifest_20261126.py`,
  `verify_root_scope_repeats_20261126.py`, `repeat_root_scope_scoring_20261126.py`) were written
  for that series, and `check_ci_data_corpus_preservation_20261126.py --part 1` checks it (its
  `--part 2` checks the 2026-11-22b corpus and selects nothing here). Two of these four scripts,
  `verify_root_scope_repeats_20261126.py` and `check_ci_data_corpus_preservation_20261126.py
  --part 1`, select every `*_evaluation.json` in this directory, not only November's, so they fail on a tree that holds
  the 12 files of the 2026-12-16q series: `check_ci_data_corpus_preservation_20261126.py --part 1`
  counts 104 files where it expects 92 and stops, and `verify_root_scope_repeats_20261126.py` finds 72
  evaluations where it expects 60 and exits 1 (counted by replaying their selection code, issue
  7067). Both are historical checks of the November series, kept as its record; no test or
  workflow runs them.
- `d4d runs score-variation` reads neither TSV. It measures a cell only from accepted scoring
  receipts (scoring 1) and accepted repeat export manifests (scorings 2 and 3), under the roots
  given with `--score-receipts`; no repository path is searched. Run from the repository alone,
  it reports every 2026-11-25c cell as not measured, and every cell of this series too. Given
  the six scoring-1 run directories as roots, it measures the six scoring-1 cells of this
  series. The twelve repeat cells stay not measured, because scorings 2 and 3 were run as
  first scorings in separate checkouts and copied here, so no repeat export manifest exists
  for them.
- See `notes/release_series_2026-12-16q/README.md` and `CANONICAL_SELECTION.md` there.

## AI_READI and VOICE 2026-12-22b (added 2026-12-25)

Scorings 2 and 3 of the six records of `2026-12-22b_claude-fable-5-2-claudecode-generic-v9` (AI_READI and VOICE, three
replicates each), 12 files each in `scoring_rep2/` and `scoring_rep3/`. Scoring 1 is in `data/evaluation_llm/`, as above.

- Same instrument, scorer and Codex CLI (0.172.0) as the 2026-12-16q section. 36 of 36 cells are measured.
- One cell was published by a second attempt: AI_READI rep3, rubric10, scoring 3. The exact-file validator refused the first
  attempt; `scorings_2026-12-22b.tsv` gives it in `refused_attempts` and `refusal_reason`.
- `scorings_2026-12-22b.tsv` lists the 36 cells in the columns of `scorings.tsv`. It is written by
  `scripts/adhoc/release_22b_data_pr_tables_20261225.py --receipts DIR`, with the refusals described above for the 2026-12-16q
  helper. `notes/release_series_2026-12-22b/scoring_receipts_2026-12-22b.tsv` lists all 37 runs by hash.
- The limits given above also hold for these files: the November scripts select the whole directory and describe their own
  series only, and `d4d runs score-variation` cannot measure these repeat cells from the repository.
- See `notes/release_series_2026-12-22b/CANONICAL_SELECTION.md` and the `README.md` there.

## CHORUS 2026-12-24a (added 2026-12-26)

Scorings 2 and 3 of three records of `2026-12-24a_claude-fable-5-2-claudecode-generic-v9` (CHORUS runs 1, 2 and 4), 6 files each in
`scoring_rep2/` and `scoring_rep3/`. Scoring 1 is in `data/evaluation_llm/`, as above. Run 3 of the series failed a transcript gate
and was not scored.

- Same instrument, scorer and Codex CLI (0.172.0) as the 2026-12-22b section. 18 of 18 cells are measured, each at the first attempt.
- `scorings_2026-12-24a.tsv` lists the 18 cells in the columns of `scorings.tsv`. It is written by
  `scripts/adhoc/release_chorus_24a_data_pr_tables_20261226.py --receipts DIR`, with the refusals described above for the 2026-12-16q
  helper. `notes/release_series_2026-12-24a/scoring_receipts_2026-12-24a.tsv` lists the 18 runs by hash.
- The limits given above also hold for these files.
- See `notes/release_series_2026-12-24a/CANONICAL_SELECTION.md` and the `README.md` there.

## CM4AI 2026-12-29a (added 2026-12-29)

Scorings 2 and 3 of the three records of `2026-12-29a_claude-fable-5-2-claudecode-generic-v9` (CM4AI), 6 files each in `scoring_rep2/`
and `scoring_rep3/`. Scoring 1 is in `data/evaluation_llm/`, as above.

- Same instrument, scorer and Codex CLI (0.172.0) as the 2026-12-22b section. 18 of 18 cells are measured. One, rep3 rubric10 scoring 3,
  was refused by the validator at the first attempt and replaced once on the owner's word.
- `scorings_2026-12-29a.tsv` lists the 18 cells in the columns of `scorings.tsv`. It is written by
  `scripts/adhoc/release_cm4ai_29a_data_pr_tables_20261229.py --receipts DIR`, with the refusals described above for the 2026-12-16q
  helper. `notes/release_series_2026-12-29a/scoring_receipts_2026-12-29a.tsv` lists the 19 runs by hash.
- The limits given above also hold for these files.
- See `notes/release_series_2026-12-29a/CANONICAL_SELECTION.md` and the `README.md` there.
