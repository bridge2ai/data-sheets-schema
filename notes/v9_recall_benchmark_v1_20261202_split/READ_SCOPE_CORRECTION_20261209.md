# Read-scope correction for the Phase 2 canary report (2026-12-09, issue #6551)

## Correction

The Phase 2 canary report produced by `scripts/adhoc/score_phase2_canaries_20261202.py` states
"zero held_out items read" and records `held_out_evaluated: false`. The second statement is
accurate. The first is not: it meant **not evaluated (not scored)**, not **not accessed**.

`score_phase2_canaries_20261202.py` calls `verify_benchmark_file()` from
`scripts/adhoc/verify_and_score_benchmark_v1_20261202.py` on the complete mixed-split files
`notes/v9_recall_benchmark_v1_20261202/chorus_adjudication_v1.yaml` and
`cm4ai_adjudication_v1.yaml`. That function opens and parses the whole file, validates every
item including `held_out` items, and checks diagnostic/held_out overlap, before scoring
filters to the diagnostic split. Held-out items were therefore opened, parsed and validated
(accessed) but never scored (evaluated). Access and evaluation are different events, and
only the second was withheld.

The original files are unchanged and remain the record of what ran. The frozen benchmark
files and the 2026-12-02 scripts are not edited by this change.

## What exists now

`notes/v9_recall_benchmark_v1_20261202_split/` holds the same items split by their `split`
field, with every other field preserved:

- `{chorus,cm4ai}_adjudication_v1.diagnostic.yaml` (CHORUS 38 items, CM4AI 40)
- `{chorus,cm4ai}_adjudication_v1.held_out.yaml` (CHORUS 3 items, CM4AI 4)
- `split_manifest.json`: sha256, byte size and item counts of every output, and the sha256 of each source file

`scripts/adhoc/split_benchmark_by_split_20261209.py` is the only code that reads a mixed file.

## How access is now separated

The successors `verify_and_score_benchmark_v1_20261209.py` and `score_phase2_canaries_20261209.py`:

- open only a file registered in `split_manifest.json`; a mixed or unregistered file is refused;
- refuse a file registered for a split other than the one requested, before opening it;
- check the file's sha256 against the manifest before parsing;
- open diagnostic files in diagnostic mode and never resolve a held_out path;
- need both `--allow-held-out` and an explicit `--held-out-file PROJECT=PATH` to open held_out data.

Cross-split line and 8-gram overlap needs both splits in one process, so the successors do not
recompute it (`cross_split_overlap_checked: false`); the freeze-time result (0 overlap) applies
to the source hashes recorded in the manifest. Regression tests:
`tests/test_benchmark_split_read_scope.py`. The successor diagnostic scorer reproduces the
`projects` mapping of `notes/v9_recall_benchmark_v1_20261202/benchmark_v1_baseline_scores.json`
exactly; only the `verification` block differs, by dropping held_out counts.
