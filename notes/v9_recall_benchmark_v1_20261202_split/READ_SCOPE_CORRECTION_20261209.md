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

Of the new code, only `scripts/adhoc/split_benchmark_by_split_20261209.py` reads a mixed file. The
2026-12-02 verifier is unchanged and still reads both mixed files, and
`tests/test_phase0_recall_benchmark_v1.py` still runs it.

## How access is now separated

The successors `verify_and_score_benchmark_v1_20261209.py` and `score_phase2_canaries_20261209.py`:

- take project names only in diagnostic mode. They open only the split manifest and the diagnostic
  files that `REGISTRY` in the verifier pins by repository-relative path, size and sha256. There is
  no path or hash override, and held-out files are not in the registry;
- open a registered file only if it is a regular file, not a symlink, of the pinned size, and its
  real path equals the registered path under the real repository root. The open does not follow
  links. The sha256 is checked before parsing, and the embedded split and project before the items
  are used;
- in the verifier only (the Phase 2 scorer has no held-out mode), need both `--allow-held-out` and an
  explicit `--held-out-file PROJECT=PATH` to open held_out data (in the library, `allow_held_out` and
  `held_out_file`). That file must be the one the manifest's
  held_out row names and is checked the same way. Since 2026-12-14 (issues 6910, 6913, 6916, 6917, 6919, 6920, 6922 to 6925, 6927, 6928),
  the verifier's loader checks the metadata of every requested file of every project before it opens the
  first benchmark item file. Those checks are the manifest row, `lstat`, the real path and the size; that
  no two requested pairs reach the same file; and, by name, that no manifest row names the split manifest,
  a file another row names, or another role's registered diagnostic file (issue 6920), and that no two
  projects' diagnostic pins name one file. Names are compared by Unicode canonical caseless matching,
  because two spellings can be one file on a case-insensitive volume. The split manifest is opened for these checks. So
  a request whose second held-out file is the wrong file, or missing, when the check runs opens no item
  file. The preflight and the name checks never examine unrequested files, so a hard link from a requested
  file to an unrequested role's file under another name is not detected. (The CLI's output guard does stat
  every registered diagnostic path, without opening it, to refuse it as an output destination.) The name checks cover the whole manifest,
  so a manifest with one bad row refuses every read, single-file reads included. Each file is checked again,
  in full, when it is read (path, type, size, descriptor identity, digest), so a file that changes after the
  preflight succeeds or fails on those checks; a refusal at that point comes after the files read before it. These pre-open checks are complete for the committed
  registry and manifest, and for any pinned registry and manifest that agree with each other. Pinned
  metadata that contradicts itself can only come from a caller passing its own registry to the library;
  the name checks refuse the cases listed here, and do not claim to refuse every such case. The content checks (sha256,
  embedded split, project and source hash) still run on each file as it is read, so a file that passes its
  metadata check but fails a content check is refused after the files before it were opened. The library
  refuses an empty or repeated split and a repeated project; the CLI removes repeated splits and projects;
- refuse an output path that resolves to or inside a benchmark directory, a registered input or a
  code file. The Phase 2 scorer also refuses live-run files that are symlinks or resolve inside a
  benchmark directory, and it reports `held_out_accessed` from the verifier's own access log.

Cross-split line and 8-gram overlap needs both splits in one process, so the successors do not
recompute it (`cross_split_overlap_checked: false`); the freeze-time result (0 overlap) applies
to the source hashes recorded in the manifest. Regression tests:
`tests/test_benchmark_split_read_scope.py`.

The successor diagnostic scorer reproduces the `projects` mapping of
`notes/v9_recall_benchmark_v1_20261202/benchmark_v1_baseline_scores.json` exactly. The
`verification` block differs in 18 paths, nine per project:

- `total_items` and `verified_quotes` count diagnostic items only;
- `denominators/held_out` and the two `held_out:` entries of `by_split_and_disposition` are absent;
- `diagnostic_held_out_line_overlap` and `diagnostic_held_out_shingle_overlap` (both 0 at freeze)
  are absent, because the overlap is not recomputed;
- `splits_loaded` and `cross_split_overlap_checked` are added.
