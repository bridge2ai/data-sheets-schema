# Release series 2026-12-29a: CM4AI x 3 runs, headless Claude Code

Generated on 2026-12-29 (UTC) from the 2026-12 release corpus of CM4AI (ten sources). This note was written
on the same day. It records what was run, the launch and gate evidence, and what that evidence says about
the boundary between the three runs. The selection of the canonical record is in `CANONICAL_SELECTION.md`.
The session and gate figures are printed from the launch evidence by
`scripts/adhoc/release_22b_run_figures_20261225.py`, run with `--projects CM4AI --reps 1,2,3` and this
series' stem. Dry runs, waits and driver lines are from the driver logs.

## What run 1's gate did not see

All three runs ended `GATES: PASS`. **Run 1 (rep1) passed although it did what failed run 3 of CHORUS in
series 2026-12-24a.** It made a subfolder, `.temp/run/`, and wrote one scratch file into it. The driver
admits a session's own scratch only when the file lies directly in `.temp/`.

- Run 1 made the folder in its fourth tool call and removed the file and the folder in its fifth. The gate
  runs after the session. It judges a word of a Bash command only if that word names a path that exists at
  that moment, and it does not list the words it skips. So its count of 0 rejected uses says nothing about
  this folder. The driver's header lists "what changed on disk between the session and the gate" among the
  things the gate does not see (it refers to issue #6711).
- A replay shows the difference. `scripts/adhoc/replay_cm4ai_29a_gate_subfolder_20261229.py` runs the driver's
  gate twice on run 1's transcript in a scratch clone. Without the folder it rejects no use of `.temp/`. With
  the folder and a stand-in file in place it rejects five (`mkdir`, `python`, `diff`, `rm`, `rmdir`), each with
  the reason `.temp/ path outside the allowlist`, the reason that failed the CHORUS run. In both passes it also
  rejects 91 uses as outside the worktree, because the transcript names the launch checkout and not the clone.
- The file was the rendered playbook. Run 1 created it itself, and no other run's file was involved. It was
  gone before run 2 started.
- Run 2 also removed its one scratch file before its gate ran. That file lay directly in `.temp/`, which
  the driver allows.
- The gate was not changed, and no run was re-judged. Run 1 was the test run whose passed gate released
  runs 2 and 3.

The check written for this series (below) reads the commands and not the disk. It lists scratch that a
session made and removed.

## What was run

| | |
|---|---|
| Generator | `claude-fable-5-2`, effort `high` (a CLI flag, asserted by the launcher), headless Claude Code 2.1.332 (`claude -p`, a private install of that version) |
| Condition, method, runtime | `generic_v9`, `claudecode_release`, `Claude Code (release)`, arm `baseline` |
| Project | CM4AI, one session per run |
| Labels | `2026-12-29a_claude-fable-5-2-claudecode-generic-v9_rep1`, `_rep2`, `_rep3` |
| Launch commit | `9188bf94ca7be77515e977b92c04d3306d65a954`, the base of this change |
| Launch checkout | one checkout, directory `release-series-202612-cm4ai-20261229` (each provenance record's `repo.resource_root` names it) |
| Inputs | source manifest `source_manifest_2026-12.yaml` (sha256 `0ef3c25f2a88…`), bundle `data/release_2026-12/CM4AI_preprocessed.txt` (sha256 `b81aaee154ae…`), chunk manifest `data/release_2026-12/CM4AI_preprocessed_chunks.yaml` (sha256 `ff24e68da15d…`), schema 3.3.0 |
| Driver | `scripts/adhoc/run_release_series_manifest_20261209.sh` (sha256 `07a672ec1965…`, as tracked), with `D4D_SERIES_MANIFEST=source_manifest_2026-12.yaml` |
| Session settings | advisor tool disabled, no MCP servers (`--strict-mcp-config` with no config), project settings only (`--setting-sources project`), permission mode `auto`, auto-memory off, environment built with `env -i` |
| Window | 2026-12-29T02:52:29Z to 2026-12-29T04:28:15Z |

All inputs are tracked and were unchanged from the launch commit at each launch. The driver audited
them before each launch (`PREFLIGHT ok`, with the sha256 above).

**Compared with the November runs.** CM4AI was last run in series 2026-11-25c.

- *Bundle.* The two bundles have 7,866 lines each and differ in one, line 8, which names the source
  manifest: `data/preprocessed/source_manifest.yaml` then, `source_manifest_2026-12.yaml` now. The
  source texts are the same. The November bundle is
  `data/preprocessed/concatenated/CM4AI_preprocessed.txt` at commit `edd279fd2` (sha256
  `5f81bb53f43f…`). Its md5 is the one all three November records name.
- *Schema.* The November records name schema 3.2.1. These name 3.3.0.
- *Instructions.* The condition prompt has the same bytes. Three of the four files the records list under
  `playbooks` have changed since (`d4d-full-core.md`, `d4d-agent.md`, `d4d-provenance-guard.md`), and so
  has the schema digest. A difference between the two series can come from any of these, or from the
  variation between runs.

**Order.** The three runs went **one after another in the same checkout**. No two overlapped. Run 1 ran
first and alone, as the test run. Run 2 started 48 seconds after run 1 ended, with its gates passed, and run
3 started 17 seconds after run 2.

| Run | Session (UTC, 29 Dec) | Minutes | Turns (`num_turns`) | Tool calls (Read, Bash, Write, Edit) | Instruction sha256 | Cost (USD) | Driver line |
|---|---|---:|---:|---|---|---:|---|
| rep1 | 02:52:29 to 03:26:16 | 33.7 | 131 | 130 (35, 38, 4, 53) | `266f030406ea…` | 20.01 | `DONE gates PASS` at 03:26:33 |
| rep2 | 03:27:04 to 03:55:24 | 28.3 | 101 | 100 (34, 28, 4, 34) | `37d401d1541f…` | 17.84 | `DONE gates PASS` at 03:55:38 |
| rep3 | 03:55:41 to 04:28:15 | 32.5 | 123 | 122 (40, 34, 4, 44) | `c5427b25634f…` | 21.34 | `DONE gates PASS` at 04:28:29 |

Minutes are the session's own count (`duration_ms`). Costs are the sessions' reports at list price,
59.19 in total. No session logged an `api_retry` event or a permission denial, and none was silent for
more than 5.0 minutes. Every session loaded the same four plugins. Each ran the provenance recorder
once.

**Instructions.** All three are 35,479 bytes. They differ in the label and in the sha256 of the rendering
specification, which holds the label. Run 1 had a free dry run first, which gave the same sha256 as its
launch. Runs 2 and 3 had no dry run.

**What lay on disk.** Each run started with the outputs and launch evidence of all earlier runs in the
checkout:

| Run | Earlier outputs on disk | Earlier scratch on disk | Dirty paths at launch | `repo.dirty_paths` in its provenance record |
|---|---|---|---:|---:|
| rep1 | none of this series | none | 1 | 3 |
| rep2 | rep1 | none (run 1 removed its file and folder) | 3 | 5 |
| rep3 | rep1, rep2 | none (run 2 removed its file) | 5 | 7 |

The dirty paths are `.temp/` and two output directories per label. The provenance record also counts
the run's own two directories. The transcripts, gate files and launch files of earlier runs were on disk
too.

## Gates

The driver writes a gate file at the end of each run. All three end `GATES: PASS`, with session exit 0.
The first section says what run 1's gate could not see.

**Transcript criteria** (`TRANSCRIPT: ok`, failing criteria `[]` in all three):

| Criterion | rep1 | rep2 | rep3 |
|---|---:|---:|---:|
| model messages, all `claude-fable-5-2` | 201 | 163 | 189 |
| advisor calls | 0 | 0 | 0 |
| tool calls checked by file identity (worktree root, `data/`, selected inputs, the run's outputs; default deny) | 130 | 100 | 122 |
| Read of other `d4d_concatenated` paths | 0 | 0 | 0 |
| tool calls naming the study corpus | 0 | 0 | 0 |
| path uses in `data/` or `.temp/` outside the allowlist, among paths that existed when the gate ran | 0 | 0 | 0 |
| tool calls reaching outside the worktree | 0 | 0 | 0 |
| result | success | success | success |
| *reported, not gated:* recorder attempts | 1 | 1 | 1 |
| *reported, not gated:* Reads of the selected bundle | 28 | 28 | 28 |
| *reported, not gated:* uses of paths allowed by a named rule (distinct paths) | 43 (7) | 45 (4) | 47 (6) |

The paths allowed by a named rule are names-only `ls` listings of the run's own label directories (rep1), of
`.temp` (all three) and of `.temp/launch` (rep3), one `mkdir` on `.temp` (rep2), the checkout's Python and
one of the runtime's own session files (all three), and the run's own scratch in `.temp/` (rep3).

The launch environment reported 25 tools, no MCP server, `apiKeySource none` and four plugins in every
run. The gate reports plugins and does not judge them.

**Record criteria**, with the exit line each check wrote:

| Check | rep1 | rep2 | rep3 | Exit lines |
|---|---|---|---|---|
| the record names the selected source manifest, bundle and chunk manifest and their bytes | yes | yes | yes | `record_inputs_exit 0` |
| full and core validate (`No issues found`) | yes | yes | yes | `validate_full_exit 0`, `validate_core_exit 0` |
| `receipts check --strict`: chunks reviewed | 28/28 | 28/28 | 28/28 | `receipts_exit 0` |
| snippets verified | 298/298 | 409/409 | 340/340 | |
| slots with a receipt (exempt) | 641/641 (67) | 607/607 (71) | 620/620 (63) | |
| snippets bearing on no token of their value (reported) | 2 | 5 | 3 | |
| scope check | pass | pass | pass | `scope_exit 0` |
| observed annotation: assistant turns (`assistant_turns`, not the session's `num_turns` above) | 74 | 60 | 84 | `observed_exit 0` |
| output tokens | 189,833 | 176,273 | 198,275 | |
| thinking tokens | 85,773 | 61,204 | 89,318 | |
| bundle lines read | 7,866/7,866 | 7,866/7,866 | 7,866/7,866 | |
| receipt chunks unopened | 0 | 0 | 0 | |
| `runs check --strict` (1 run checked, 0 failing) | yes | yes | yes | `runs_check_exit 0` |
| render gate | `match` | `match` | `match` | `render_gate_exit 0` |
| no absolute home-directory path in what the run wrote | yes | yes | yes | `absolute_path_exit 0` |

For rep3 the receipt check also reports one receipt on an entry that overlaps a receipt on one of its
leaves. It does not gate that.

## Evidence boundary between the three runs

The transcript gate checked every tool call by file identity, with default deny. Among paths that existed when
it ran, no call named a file under `data/` or `.temp/` other than the selected bundle, its chunk manifest,
the run's own outputs and what a named rule allowed. The gate does not establish what a command printed, or a
path a command builds at run time. All 12 Write and 131 Edit calls went to the run's own output files. Three
further checks were run on 2026-12-29 on the launch checkout.

1. **The November scan**, `scripts/adhoc/scan_release_series_evidence_boundary_20261125.py`, run with
   `--series 2026-12-29a --model claude-fable-5-2 --condition generic_v9 --projects CM4AI`. It reads every
   tool call's input for paths into generated-record territory and flags 12 paths, four per run, all in Bash
   calls. None is an earlier series' label or another run's label.
   - 10 name the run's own label directory without a file in it: 8 in `ls` listings, and 2 variables that
     hold a directory (one in rep2, one in rep3).
   - 2 are flagged "tree named broadly". Both are inline Python programs of rep2 that take
     `data/d4d_concatenated` as a base and join it with the run's own label.
2. **The December input and output check**,
   `scripts/adhoc/check_vp_16q_evidence_boundary_20261217.py`, run with `--series-stem`, `--project CM4AI`,
   `--reps 1,2,3` and the scratch names of rep2 and rep3 (rep1's file is covered by check 3 only). The README of
   series 2026-12-16q describes it.
   - *Inputs.* 0 hits in all three runs.
   - *Outputs.* 6, 9 and 9 hits (24) in 4, 6 and 5 tool results, covering 11, 20 and 15 lines (46). All match
     tracked files that predate this series. The next table lists them.
   - *Its gap here.* It takes its territory from tracked files, and this series' outputs are not tracked in
     the launch checkout. So its output side does not compare the three runs with one another. Check 3 does.
3. **A check written for this series**, `scripts/adhoc/check_cm4ai_29a_evidence_boundary_20261229.py`,
   adapted from the one of series 2026-12-24a. It takes each session's scratch from its own commands, matches
   whole paths, compares every run with the files of the other two on disk, and sorts each matched line into a
   class. New in this version: it also compares the tracked copies of generated records and reports that lie
   outside the territory, it reads the line breaks inside printed JSON, and it lists scratch that was gone
   when the gate ran.

**Every output hit of check 2**, as hits (lines). The file is the first tracked file that holds the line.

| Tool and kind of call | Matched file | rep1 | rep2 | rep3 |
|---|---|---:|---:|---:|
| Bash, `d4d` command on the run's own label | `notes/final_agentic_2026-11-22/gates/AI_READI_2026-11-22b_claude-opus-5-5-claudecode-generic-v9_rep1.txt` | 4 (9) | 5 (11) | 4 (9) |
| Bash, `d4d` command on the run's own label | `notes/final_agentic_2026-11-22/gates/VOICE_PEDIATRIC_2026-11-22b_claude-opus-5-5-claudecode-generic-v9_rep2.txt` | 1 (1) | 1 (1) | 1 (1) |
| Bash, `d4d` command on the run's own label | `data/d4d_concatenated/claudecode_agent_core/2026-08-11_claude-opus-5-claudecode-generic_rep1/CM4AI_reconciliation.md` | 1 (1) | 1 (1) | 1 (1) |
| Bash, rep2's receipt check on its own label, printed as JSON | `notes/receipts_v5_ci_validation_2026-10-29/inertness/raw/corpus_base.json` | | 2 (7) | |
| Read of the run's own coverage receipt | three coverage receipts of earlier series, listed below | | | 3 (4) |
| **total** | | **6 (11)** | **9 (20)** | **9 (15)** |

The three receipts are two of CM4AI (the archived first attempt of `2026-08-31` v7 rep1, two lines, and
`2026-08-28` v6 rep1, one line) and one of AI_READI (`2026-11-25c` rep3, one line).

Check 3 counts 13, 25 and 17 lines on the same territory (55). The nine more are two lines per run that the
run's own files hold too, and three slot paths of rep2 that also stand in tracked report files, which check 2
takes as allowed. What the 55 lines are:

- 32 are fixed output of the `d4d` commands. This series' own gate files hold the same lines.
- 3 are one line that the same command printed in every one of the three sessions.
- 6 are text of the run's own instruction (two per run).
- 10 are text of the bundle the run read, which earlier records and receipts quote too (7 in rep2, 3 in rep3).
- 3 are slot paths (rep2).
- 1 is a sentence of rep3's own coverage receipt. Rep3 had written it itself, in an earlier Write or Edit call,
  before the Read printed it. The same sentence stands in the 2026-11-25c AI_READI receipt. No call of rep3
  names that file.

| Check 3 | rep1 | rep2 | rep3 |
|---|---:|---:|---:|
| calls naming another label, another run's launch file, a transcript or a gate file | 0 | 0 | 0 |
| calls naming another run's scratch file or scratch folder | 0 | 0 | 0 |
| output lines found in an earlier run's files and not in the run's own | none on disk | 0 | 0 |
| distinct output lines found in an earlier run's output files and also in the run's own | none on disk | 3 | 3 |
| lines on tracked territory of earlier series | 13 | 25 | 17 |
| lines on tracked copies outside that territory | 0 | 1 | 0 |

   - *The lines that both runs hold.* In rep2 and in rep3, two of the three are text of the run's own
     instruction and one is text of the bundle. With the earlier runs' launch files, each shares three distinct
     lines: two of the instruction and one printed in every session.
   - *The one line on a copy* is one of rep2's three slot paths.
   - *The November records of CM4AI.* They are part of the territory (8,054 of its 852,687 lines). Six, six and
     seven distinct lines of the three sessions also stand in them: six of `d4d` command output in every run,
     and one quotation of the bundle in rep3. No call names a file of that series.
   - *A name under `notes/`.* Rep3 ran `ls` on `notes/receipts_pattern_2026-08-27.md`, a file the playbook
     mentions. It printed the name. No call opened the file.
   - *Names seen.* `ls` of a shared directory and `git status` showed some sessions the names of other runs'
     files:

     | Run | Label directories of this series | Launch files of other runs | Labels of other series |
     |---|---|---|---|
     | rep1 | its own | none | `2026-07-23_claude-opus-4.6-high`, `2026-07-23_gpt-5.6-sol-ultra-fast` |
     | rep2 | rep1 | none | the same two |
     | rep3 | rep1, rep2 | nine names in `.temp/launch` (six of rep1, three of rep2) | the same two |

     The two labels of July 2026 are examples in the playbook.
   - *Positive controls.* Each control reads one run's transcript as if it were another run's. Check 2 with
     rep3 read as rep2 gives 68 input hits and 9 output hits, and with rep2 read as rep1 54 and 9. Its output hits
     are tracked files only, which shows the gap named there. Check 3 gives:

     | Read as | Input hits | Distinct output lines on the run's own output or launch files that the other run's files do not hold |
     |---|---:|---:|
     | rep3 as rep2 | 75 | 10 |
     | rep3 as rep1 | 75 | 10 |
     | rep2 as rep1 | 56 | 3 |

     Two more controls test the row "found in an earlier run's files and not in the run's own". Rep2 read as
     rep3 gives 56 input hits and 6 such matches, and rep1 read as rep2 gives 77 and 5. The checks report a
     session that reads another run's files.

**On this evidence, no session read another run's output.** No content of another run's record, receipt,
report, instruction or transcript, and none of an earlier series' record, evaluation or rendered page,
reached any of the three sessions. What they saw of other runs is directory and file names. The limits:

- A foreign value shorter than 40 characters printed by a tool would not be counted.
- Lines are compared with the files as they were when the checks ran. The gate step and the content review had
  added to the three provenance records by then; the canonical mark changed rep2's later (see "Added after the
  runs"). Earlier states of the runs' own files are not
  on disk, and neither are the scratch files rep1 and rep2 removed.
- Masking. Text read from another run and then copied into the run's own record would show only in the row of
  lines that both runs hold. Those lines are accounted for above, and the input side finds no call that names
  another run's file.
- Sessions print few long lines of their records, so the output side is less sensitive than the input side:
  rep2 read as rep1 gives only three distinct output lines on rep2's own files.
- Reformatted output is not matched where the reformatting changes the line: `grep -n` prefixes, diff
  markers, re-serialized JSON or YAML, `cut` output, wrapped lines, and the first, partial line of
  `tail -c` output.
- The input side is a token search, not a read audit. It does not follow a path built inside a program
  from parts, a glob, or a directory walk. The transcript gate's file-identity check covers paths a call
  names, if they exist when it runs.
- The transcripts and gate files of other runs are not compared line by line. No call named one.
- A tracked file that repeats record text counts as an allowed file if it lies outside both the territory and
  the copies that check 3 lists (`COPIES` in the script).

## Programs the sessions ran

No session wrote a script file. The sessions ran short inline Python programs besides the validators, in 2, 8
and 7 Bash calls. A pattern search of them found one that writes a file: rep2's program that makes six text
replacements in rep2's own full record and writes it back. The call names no other file except the merged
schema, which its validator reads. Both the full and the core record validate at the gate. The other corrections to the records are Edit calls.

## Added after the runs

- The gate step wrote the `run_observed` entry into the three provenance records.
- The content reviews of all three runs added `CM4AI_review.yaml`, its pack `CM4AI_review_pack.yaml` and its
  instruction `CM4AI_review_instruction.md` to each run, and a `review` block to each provenance record. The
  reviewer model is `claude-opus-5-6`. The three reviews are dated 04:37:52Z, 04:39:14Z and 04:39:51Z on
  2026-12-29.
- The canonical mark added a `canonical` block to rep2's provenance record. The previous mark, on
  `2026-11-25c_claude-fable-5-2-claudecode-generic-v9_rep2`, moved to that record's `canonical_history`,
  and that record gained `canonical_superseded_by` (`CANONICAL_SELECTION.md`).
- Three logged corrections of 2026-12-29 changed the text of rep2's full and core record (issue #7253). Its
  provenance record holds the old and the new wording under `dispositions`; `CANONICAL_SELECTION.md` says what they are.

The size of each full record, core record and reconciliation report still equals the size its provenance
record gives.

## Files here

- `CANONICAL_SELECTION.md`: the canonical mark on rep2, the rubric scores and the content review findings.
- `rubric_scores_root_scope_v6.tsv`: one row per evaluation file (18), with its sha256.
- `scoring_receipts_2026-12-29a.tsv`: one row per scoring run (19), read from the scoring receipts: the run's
  status, exit codes, model, effort, CLI version and times, and the sha256 of its output, plan and receipt. One
  run, rep3 rubric10 scoring 3, was refused by the validator and replaced by one second attempt. The two tables
  are written by `scripts/adhoc/release_cm4ai_29a_data_pr_tables_20261229.py`, which also writes
  `data/evaluation_repeats/2026-11-25_codex-gpt-6-astra-ultra-fast_root-scope-v6/scorings_2026-12-29a.tsv`.

The scope files were checked with `scripts/adhoc/build_root_scope_declarations_cm4ai_29a_20261229.py`, and the test
registries were extended with `scripts/adhoc/register_cm4ai_29a_series_in_test_registries_20261229.py`.

The records were copied from the launch checkout by
`scripts/adhoc/copy_cm4ai_29a_series_into_data_pr_20261229.sh`, which compares every copy byte for byte.

**Not committed:** the transcripts, gate files, launch records, rendering specifications, preflight files,
driver logs and the sessions' scratch. The launched instructions are not committed as such, but each review
saved a byte-identical copy as `CM4AI_review_instruction.md`. Four helper scripts are also left out, because
they bind machine-local paths: `run_cm4ai_2026-12-29a_20261229.sh`, the wrapper that called the driver, and
`cm4ai_29a_scoring_codex0172_20261229.sh`, `run_cm4ai_29a_scoring_rest_20261229.sh` and
`cm4ai_29a_score_summary_20261229.py`. All of this is run evidence and is kept outside the repository. The
transcripts and gate files name machine-local paths: the session directory, the path of the `claude` binary
and the launch checkout. The figures and exit lines above come from these files.
