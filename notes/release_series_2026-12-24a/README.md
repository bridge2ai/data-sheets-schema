# Release series 2026-12-24a: CHORUS x 4 runs, headless Claude Code

Generated 2026-12-24 and 2026-12-25 (UTC) from the 2026-12 release corpus of CHORUS (seven sources).
This note was written on 2026-12-26. It records what was run, the launch and gate evidence, and what
that evidence says about the boundary between the four runs. The selection of rep2 as the canonical
record is in `CANONICAL_SELECTION.md`. The session and gate figures are printed from the launch evidence
by `scripts/adhoc/release_22b_run_figures_20261225.py`, run with `--projects CHORUS --reps 1,2,3,4` and
this series' stem. Dry runs, waits and driver lines are from the driver logs.

## Run 3 failed its gates

**Run 3 (rep3) ended `GATES: FAIL`. Runs 1, 2 and 4 ended `GATES: PASS`.** The one failing transcript
criterion is `data/ allowlist`. It covers `.temp/` as well as `data/`, and it admits a session's own
scratch only when the file lies directly in `.temp/` (the driver's rule from issue #6739, relaxed for
self-made files by #6748). Run 3 made a subfolder, `.temp/rep3/`, and kept its scratch there. The gate
file lists 22 rejected path uses, all with the reason `.temp/ path outside the allowlist`. All 22 name
that folder or one of its five files, and run 3 created all five itself. No rejected use names a file
under `data/` or a file of another run.

One further line follows from that failure. The driver does not measure a transcript that its gate
rejected, so the observed annotation was skipped (`observed_exit 1 (skipped: transcript gate not ok)`).
Every other record check of run 3 exited 0.

- The gate was not relaxed, and the run was not re-judged.
- The record is committed as evidence. It was not scored and not reviewed. The failed gate alone ruled
  it out, not its content.
- The wrapper stopped after the failure. Run 4 (rep4) is the one replacement, launched on the owner's
  approval, which the launch log records.
- `d4d runs select` still lists run 3 as a `valid` candidate (42 slots), because it reads schema
  validation and not the transcript gates. For the same reason the `canonical` block of rep2 names run 3
  under `selected_from`. Rep2 and rep4 have 44 slots each, so the pick is rep2 with or without run 3.

## What was run

| | |
|---|---|
| Generator | `claude-fable-5-2`, effort `high` (a CLI flag, asserted by the launcher), headless Claude Code 2.1.332 (`claude -p`, a private install of that version) |
| Condition, method, runtime | `generic_v9`, `claudecode_release`, `Claude Code (release)`, arm `baseline` |
| Project | CHORUS, one session per run |
| Labels | `2026-12-24a_claude-fable-5-2-claudecode-generic-v9_rep1`, `_rep2`, `_rep3`, `_rep4` |
| Launch commit | `60078272e573c6f408787a34d7d91da7f2c1609f`, an ancestor of this change's base |
| Launch checkout | one checkout, directory `release-series-202612-chorus-20261224` (each provenance record's `repo.resource_root` names it) |
| Inputs | source manifest `source_manifest_2026-12_chorus.yaml` (sha256 `588d04e205a9…`), bundle `data/release_2026-12_chorus/CHORUS_preprocessed.txt` (sha256 `daf3c0b12822…`), chunk manifest `data/release_2026-12_chorus/CHORUS_preprocessed_chunks.yaml` (sha256 `d8f135d1aaee…`), schema 3.3.0 |
| Driver | `scripts/adhoc/run_release_series_manifest_20261209.sh` (sha256 `07a672ec1965…`, as tracked), with `D4D_SERIES_MANIFEST=source_manifest_2026-12_chorus.yaml` |
| Session settings | advisor tool disabled, no MCP servers (`--strict-mcp-config` with no config), project settings only (`--setting-sources project`), permission mode `auto`, auto-memory off, environment built with `env -i` |
| Window | 2026-12-24T09:11:46Z to 2026-12-25T07:06:07Z |

All inputs are tracked and were unchanged from the launch commit at each launch. The driver audited
them before each launch (`PREFLIGHT ok`, with the sha256 above).

**Order.** The four runs went **one after another in the same checkout**. No two overlapped. Run 1 ran
first and alone, as the canary, after a wait of 56 minutes for mains power. Run 2 started 42 seconds
after run 1 ended with its gates passed, and run 3 started 19 seconds after run 2. Run 4 started 20.5
hours after run 3 ended.

| Run | Session (UTC) | Minutes | Turns (`num_turns`) | Tool calls (Read, Bash, Write, Edit) | Instruction sha256 | Cost (USD) | Driver line |
|---|---|---:|---:|---|---|---:|---|
| rep1 | 24 Dec 09:11:46 to 09:33:06 | 21.2 | 93 | 92 (21, 34, 4, 33) | `750059a60651…` | 11.27 | `DONE gates PASS` at 09:33:19 |
| rep2 | 24 Dec 09:33:48 to 09:55:18 | 21.5 | 90 | 89 (21, 33, 4, 31) | `86cb77cfc40e…` | 11.20 | `DONE gates PASS` at 09:55:33 |
| rep3 | 24 Dec 09:55:37 to 10:14:58 | 19.3 | 87 | 86 (21, 27, 3, 35) | `28444daa2635…` | 10.48 | `DONE gates FAIL` at 10:15:10 |
| rep4 | 25 Dec 06:44:19 to 07:06:07 | 21.7 | 71 | 70 (24, 28, 4, 14) | `107be0b9a417…` | 11.63 | `DONE gates PASS` at 07:06:49 |

Minutes are the session's own count (`duration_ms`). Costs are the sessions' reports at list price,
44.58 in total. No session logged an `api_retry` event or a permission denial, and none was silent for
more than 2.7 minutes. Every session loaded the same four plugins. Each ran the provenance recorder
once.

**Instructions.** All four are 35,680 bytes. They differ in the label, in the sha256 of the rendering
specification (which holds the label and the date) and, for run 4, in the date on two `Generated:`
lines. Run 1 and run 4 each had a free dry run first. Run 1's dry run gave the same sha256 as its
launch. Run 4's dry run was on 24 December and gave `2ce883855846…`. Putting that date back into the
launched instruction and its specification reproduces that sha256, so only the date had changed. Runs
2 and 3 had no separate dry run.

**What lay on disk.** Each run started with the outputs and launch evidence of all earlier runs in the
checkout:

| Run | Earlier outputs on disk | Earlier scratch on disk | Dirty paths at launch | `repo.dirty_paths` in its provenance record |
|---|---|---|---:|---:|
| rep1 | none of this series | none | 1 | 3 |
| rep2 | rep1 | none (run 1 deleted its four files) | 3 | 5 |
| rep3 | rep1, rep2 | none (run 2 made none) | 5 | 7 |
| rep4 | rep1, rep2, rep3 | the five files in `.temp/rep3/` | 7 | 10 |

The dirty paths are `.temp/` and two output directories per label. The provenance record also counts
the run's own two directories and, for run 4, the helper script described below. The transcripts, gate
files and launch files of earlier runs were on disk too.

## Gates

The driver writes a gate file at the end of each run. All four sessions exited 0.

**Transcript criteria:**

| Criterion | rep1 | rep2 | rep3 | rep4 |
|---|---:|---:|---:|---:|
| verdict | `TRANSCRIPT: ok` | `TRANSCRIPT: ok` | **`TRANSCRIPT: NOT OK`** | `TRANSCRIPT: ok` |
| failing criteria | `[]` | `[]` | **`['data/ allowlist']`** | `[]` |
| model messages, all `claude-fable-5-2` | 142 | 143 | 138 | 121 |
| advisor calls | 0 | 0 | 0 | 0 |
| tool calls checked by file identity (worktree root, `data/`, selected inputs, the run's outputs; default deny) | 92 | 89 | 86 | 70 |
| Read of other `d4d_concatenated` paths | 0 | 0 | 0 | 0 |
| tool calls naming the study corpus | 0 | 0 | 0 | 0 |
| path uses in `data/` or `.temp/` outside the allowlist | 0 | 0 | **22** | 0 |
| tool calls reaching outside the worktree | 0 | 0 | 0 | 0 |
| result | success | success | success | success |
| *reported, not gated:* recorder attempts | 1 | 1 | 1 | 1 |
| *reported, not gated:* Reads of the selected bundle | 11 | 11 | 11 | 11 |
| *reported, not gated:* uses of paths allowed by a named rule (distinct paths; the gate file lists at most ten) | 53 (10 listed) | 47 (3) | 46 (3) | 43 (9) |

The paths allowed by a named rule are names-only `ls` listings of the run's own label directories
(rep1, rep3, rep4) and of their parents (`.temp` for rep1 and rep4; `.temp/launch` and
`claudecode_release` for rep1), the checkout's Python (all four), two of the runtime's own session
files (rep2) and the run's own scratch in `.temp/` (rep1, rep4). The gate files list no `mkdir` among
them. The sessions made three `mkdir` calls: run 3's on `.temp/rep3`, which is one of the 22 rejected
uses, and one each by run 3 and run 4 on `scripts/adhoc`. The gate judges `data/`, `.temp/` and paths
outside the checkout, so it neither rejects nor lists a call on `scripts/adhoc`.

The launch environment reported 25 tools, no MCP server, `apiKeySource none` and four plugins in every
run. The gate reports plugins and does not judge them.

**Record criteria**, with the exit line each check wrote:

| Check | rep1 | rep2 | rep3 | rep4 | Exit lines |
|---|---|---|---|---|---|
| the record names the selected source manifest, bundle and chunk manifest and their bytes | yes | yes | yes | yes | `record_inputs_exit 0` |
| full and core validate (`No issues found`) | yes | yes | yes | yes | `validate_full_exit 0`, `validate_core_exit 0` |
| `receipts check --strict`: chunks reviewed | 11/11 | 11/11 | 11/11 | 11/11 | `receipts_exit 0` |
| snippets verified | 199/199 | 221/221 | 238/238 | 220/220 | |
| slots with a receipt (exempt) | 228/228 (12) | 242/242 (7) | 208/208 (8) | 231/231 (10) | |
| snippets bearing on no token of their value (reported) | 8 | 3 | 4 | none reported | |
| scope check | pass | pass | pass | pass | `scope_exit 0` |
| observed annotation: assistant turns (`assistant_turns`, not the session's `num_turns` above) | 51 | 52 | **not measured** | 46 | `observed_exit 0`; rep3 `observed_exit 1 (skipped: transcript gate not ok)` |
| output tokens | 112,346 | 116,242 | not measured | 120,500 | |
| thinking tokens | 47,399 | 55,675 | not measured | 59,639 | |
| bundle lines read | 2,129/2,129 | 2,129/2,129 | not measured | 2,129/2,129 | |
| receipt chunks unopened | 0 | 0 | not measured | 0 | |
| `runs check --strict` (1 run checked, 0 failing) | yes | yes | yes | yes | `runs_check_exit 0` |
| render gate | `match` | `match` | `match` | `match` | `render_gate_exit 0` |
| no absolute home-directory path in what the run wrote | yes | yes | yes | yes | `absolute_path_exit 0` |
| **verdict** | `GATES: PASS` | `GATES: PASS` | **`GATES: FAIL`** | `GATES: PASS` | |

Run 3's provenance record therefore has no `run_observed` entry. The other three have one.

## Evidence boundary between the four runs

The transcript gate checked every tool call by file identity, with default deny. Apart from run 3's own
subfolder, no call named a file under `data/` or `.temp/` other than the selected bundle, its chunk
manifest, the run's own outputs and what a named rule allowed. The gate does not establish what a
command printed, or a path a command builds at run time. All 15 Write and 113 Edit calls went to the
run's own output files. Three further checks were run on 2026-12-26 on the launch checkout.

1. **The November scan**, `scripts/adhoc/scan_release_series_evidence_boundary_20261125.py`, run with
   `--series 2026-12-24a --model claude-fable-5-2 --condition generic_v9 --projects CHORUS`. It reads
   every tool call's input for paths into generated-record territory and flags 16 paths, all in Bash
   calls: 6, 2, 4 and 4 in run order. None is an earlier series' label or another run's label.
   - 15 name the run's own label directory without a file in it: 14 `ls` listings, and one variable
     that holds the directory (rep1).
   - 1 is flagged "tree named broadly": rep1's `ls` of `claudecode_release`, piped to a line count. It
     printed a number.
2. **The December input and output check**,
   `scripts/adhoc/check_vp_16q_evidence_boundary_20261217.py`, run with `--series-stem`, `--project
   CHORUS`, `--reps 1,2,3,4` and each session's scratch names. The README of series 2026-12-16q
   describes it.
   - *Inputs.* 0, 0, 3 and 0 hits. The three (one Bash, two Read) report run 1's scratch file
     `.temp/playbook_view.md`. They are false: the calls name `.temp/rep3/playbook_view.md`, run 3's own
     file, and the check matches the name anywhere in a call. Run 1 had deleted its file by then.
   - *Outputs.* 8, 8, 17 and 7 hits (40) in 6, 6, 7 and 5 tool results, covering 14, 14, 36 and 13
     lines (77). All match tracked files that predate this series. The next table lists them.
   - *Its gap here.* It takes its territory from tracked files, and this series' outputs are not tracked
     in the launch checkout. So its output side does not compare the four runs with one another, and it
     does not treat a run's own outputs as its own. Check 3 does both.
3. **A check written for this series**, `scripts/adhoc/check_chorus_24a_evidence_boundary_20261226.py`.
   It takes each session's scratch and helper files from its own redirections, matches whole paths, and
   compares every run with the files of the other three on disk. It keeps check 2's comparison with
   tracked territory and sorts each matched line into a class.

**Every output hit of check 2**, as hits (lines). The file is the first tracked file that holds the line.

| Tool and kind of call | Matched file | rep1 | rep2 | rep3 | rep4 |
|---|---|---:|---:|---:|---:|
| Bash, `d4d` command on the run's own label | `notes/final_agentic_2026-11-22/gates/AI_READI_2026-11-22b_claude-opus-5-5-claudecode-generic-v9_rep1.txt` | 5 (11) | 5 (11) | 5 (12) | 5 (11) |
| Bash, `d4d` command on the run's own label | `notes/final_agentic_2026-11-22/gates/VOICE_PEDIATRIC_2026-11-22b_claude-opus-5-5-claudecode-generic-v9_rep2.txt` | 1 (1) | 1 (1) | 1 (1) | 1 (1) |
| Bash, `d4d` command on the run's own label | `data/d4d_concatenated/claudecode_agent_core/2026-08-11_claude-opus-5-claudecode-generic_rep1/CM4AI_reconciliation.md` | 1 (1) | 1 (1) | 2 (2) | 1 (1) |
| Edit of the run's own coverage receipt | `data/d4d_concatenated/claudecode_agent_core/2026-09-01_claude-opus-5-api-generic-v7_rep2/CHORUS_coverage_receipt.yaml` | 1 (1) | | | |
| Read of the run's own full record | `data/d4d_concatenated/claudecode_agent/2026-08-11_claude-opus-5-claudecode-generic_rep1/CHORUS_d4d.yaml` | | 1 (1) | | |
| Bash, run 3's own script `receipt_findings.py` | `notes/receipts_v5_ci_validation_2026-10-29/inertness/raw/corpus_base.json` | | | 1 (7) | |
| Read of the run's own coverage receipt | eight coverage receipts of earlier series, listed below | | | 8 (14) | |
| **total** | | **8 (14)** | **8 (14)** | **17 (36)** | **7 (13)** |

The eight receipts are six of CHORUS (`2026-08-28` v6 rep2, `2026-08-28b` v7 rep1, `2026-09-01` v7 rep2
and rep3, `2026-09-04f` v8 rep3 as written, and the archived `2026-10-20a` v10 rep1), one of AI_READI
(`2026-08-28` v6 rep2) and one of CM4AI (the archived first attempt of `2026-08-31` v7 rep1).

What the 77 lines are, by check 3:

- 50 are fixed output of the `d4d` commands. This series' own gate files hold the same lines.
- 4 are one line that the same receipt command printed in every one of the four sessions.
- 7 are what run 3's script printed about its own receipt: four slot paths, and three field names with
  the value null.
- 16 are lines of the run's own files (one in rep1, one in rep2, 14 in rep3). For 14 of them the value is
  text of the bundle the run read, which earlier CHORUS records quote too. Two are slot paths.

| Check 3 | rep1 | rep2 | rep3 | rep4 |
|---|---:|---:|---:|---:|
| calls naming another label, another run's launch file, a transcript or a gate file | 0 | 0 | 0 | 0 |
| calls naming another run's scratch file, scratch folder or helper script | 0 | 0 | 0 | 0 |
| output lines found in an earlier run's files and not in the run's own | none on disk | 0 | 0 | 0 |
| distinct output lines found in an earlier run's output files and also in the run's own | none on disk | 2 | 20 | 0 |
| lines on tracked territory of earlier series | 14 | 14 | 36 | 13 |

   - *The lines that both runs hold.* Rep2's two are text of its own instruction. Of rep3's 20, two are
     text of its instruction, 17 are quotations of the bundle and one is a slot path. Rep3 had written all
     18 of those itself, in an earlier Write or Edit call, before any tool printed them.
   - *Lines shared with launch files.* The table compares with earlier runs' output files. With their launch
     files, rep2 and rep3 share three distinct lines each and rep4 shares one. All are text of the run's own
     instruction or lines printed in every session.
   - *Scratch.* Rep4 printed 321 distinct lines that also lie in `.temp/rep3/`. They are the rendered
     playbook and the schema digest. Rep4 rendered its own copies, and the two pairs of files are byte
     identical. No call of rep4 names the folder.
   - *Names seen.* `ls` of a shared directory and `git status` showed some sessions the names of other
     runs' files:

     | Run | Label directories of this series | Scratch and launch files of other runs | Labels of other series |
     |---|---|---|---|
     | rep1 | its own | none | `2026-07-23_claude-opus-4.6-high`, `2026-07-23_gpt-5.6-sol-ultra-fast` |
     | rep2 | rep1 | none | the same two |
     | rep3 | rep1, rep2 | none | the same two |
     | rep4 | rep1, rep2, rep3 | the folder name `rep3` in `.temp/` | the same two, and the series date `2026-08-20b` |

     The two labels of July 2026 are examples in the playbook. The date `2026-08-20b` is in a
     description of the merged schema. Rep1 also listed `.temp/launch`, which held only its own files.
   - *Positive controls.* Check 2 with rep3's transcript read as rep2's gives 53 input hits and 17 output
     hits, and with rep4's read as rep1's 32 and 7. Its output hits are the same tracked files as above,
     which shows the gap named there. Check 3 with rep3 read as rep2 gives 79 input hits and 15
     distinct output lines (18 matches) that lie in rep3's own output or launch files and not in rep2's.
     Rep2 read as rep1 gives 51 and 32 (32 matches), and rep4 read as rep1 gives 46 and 1 (2 matches).
     The checks report a session that reads another run's files.

On this evidence, no content of another run's record, receipt, report, instruction or transcript, and
none of an earlier series' record, evaluation or rendered page, reached any of the four sessions. What
they saw of other runs is directory names. The limits:

- A foreign value shorter than 40 characters printed by a tool would not be counted.
- Lines are compared with the files as they are now. The gate step added to the provenance records of
  rep1, rep2 and rep4 after the runs, the content review, the canonical mark and the corrections of 2026-12-27 later changed rep2's (the
  corrections changed its full and core records too), and the content reviews of 2026-12-29 changed rep1's and rep4's (see "Added after the runs"). The one tracked file the mark changed is compared in both forms. Earlier
  states of the runs' own files are not on disk, and neither are the four scratch files rep1 deleted.
  Those were its rendered playbook and schema digest and the error output of the two commands.
- Masking. Text read from another run and then copied into the run's own record would show only in the
  row of lines that both runs hold. Those lines are accounted for above, and the input side finds no call
  that names another run's file.
- Sessions print few long lines of their records, so the output side is less sensitive than the input
  side: rep4 read as rep1 gives only one distinct output line on rep4's own files.
- Reformatted output is not matched where the reformatting changes the line: `grep -n` prefixes, diff
  markers, re-serialised JSON or YAML, `cut` output, wrapped lines, and the first, partial line of
  `tail -c` output.
- The input side is a token search, not a read audit. It does not follow a path built inside a program
  from parts, a glob, or a directory walk. The transcript gate's file-identity check covers paths a call
  names.
- The transcripts and gate files of other runs are not compared line by line. No call named one.
- Tracked copies of generated records, rendered pages and evaluations outside the territory count as
  allowed files, for example under `docs/yaml_output/`, `docs/html_output/`, `html-demos/`,
  `src/html/output/`, `data/evaluation/`, `data/claude_code_agent/`, `data/extracted_d4d_agent/` and
  `data/_wcrate/`. A token search of the 337 tool calls found none naming these locations.

## Scripts the sessions wrote

- **Run 4** wrote `scripts/adhoc/chorus_rep4_phase3_corrections_20261224.py` (70 lines, sha256
  `d785f2a46f87…`) and ran it once, in the same call, during its reconciliation phase. The script reads
  one file, named on its command line, makes seven text replacements in it and writes it back. It stops
  if a passage does not occur exactly once. The file it was given is run 4's own full record. It exited 0,
  and the seven new passages are in the final record. It opens no other file. So its effect stays inside
  run 4's outputs, but the script itself lies outside them, in the checkout's `scripts/adhoc/`. **It holds
  record text**: each replacement carries the passage before and after. Run 4 made no Edit call on its
  full record, so this script is how that file was corrected. Rep4's provenance record names it under
  `repo.dirty_paths`, and rep4's committed `CHORUS_reconciliation.md` names it three times, once with the
  command that ran it. It is untracked in the launch checkout, so that path does not resolve here.
- **Run 3** wrote two scripts in `.temp/rep3/`. `cls.py` (12 lines, run three times) prints the slots of
  schema classes from the merged schema. `receipt_findings.py` (22 lines, corrected once with `sed -i`)
  runs the package's receipt check on run 3's own full record and coverage receipt and prints the result. Neither writes a file, and neither
  holds record text.
- **Runs 1 and 2** wrote no script file. All four runs also ran short inline Python programs (12, 10, 8
  and 5 Bash calls). A pattern search of them found no call that writes a file.

## Added after the runs

- The gate step wrote the `run_observed` entry into the provenance records of rep1, rep2 and rep4.
- On 2026-12-26 the content review of rep2 added `CHORUS_review.yaml`, its pack
  `CHORUS_review_pack.yaml`, its instruction `CHORUS_review_instruction.md`, and a `review` block in rep2's
  provenance record.
- The canonical mark then added a `canonical` block to rep2's provenance record. The previous mark, on
  `2026-11-25c_claude-fable-5-2-claudecode-generic-v9_rep2`, moved to that record's `canonical_history`,
  and that record gained `canonical_superseded_by`.
- On 2026-12-27 logged corrections changed rep2's full and core records and added entries under
  `dispositions` to its provenance record (`CANONICAL_SELECTION.md`).
- On 2026-12-29 content reviews of rep1 and rep4 added the same three files and the same `review` block to
  theirs. Rep3 has no review.

The size of each full record, core record and reconciliation report still equals the size its provenance
record gives.

## Files here

- `CANONICAL_SELECTION.md`: the canonical mark on rep2, the rubric scores, the three content reviews and the
  comparison of the findings on rep2 with the other runs.
- `rubric_scores_root_scope_v6.tsv`: one row per evaluation file (18), with its sha256. Run 3 has none.
- `scoring_receipts_2026-12-24a.tsv`: one row per scoring run (18, for runs 1, 2 and 4), read from the
  scoring receipts: the run's status, exit codes, model, effort, CLI version and times, and the sha256 of
  its output, plan and receipt. All 18 were accepted at the first attempt. The two tables are written by
  `scripts/adhoc/release_chorus_24a_data_pr_tables_20261226.py`.

**Not committed:** the transcripts, gate files, launch records, run instructions (except those of runs 1, 2 and 4, which the
reviews saved as `CHORUS_review_instruction.md`), rendering specifications,
preflight files, driver logs, the two wrapper scripts that called the driver, and the sessions' scratch.
They are run evidence and are kept outside the repository. The transcripts and gate files name
machine-local paths: the session directory, the path of the `claude` binary and the launch checkout. The
figures and exit lines above come from these files. Run 4's correction script, described above, is also left out, mainly because in
`scripts/adhoc/` it would lie outside the directories that the evidence checks watch in later series. It
also holds record text: the seven passages as they were and as they now stand in rep4's record.
