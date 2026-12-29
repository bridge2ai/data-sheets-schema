# Release series 2026-12-22b: AI_READI and VOICE x 3 replicates, headless Claude Code

Generated 2026-12-22 and 2026-12-23 (UTC) from the 2026-12 release corpus of AI_READI and VOICE.
This note was written on 2026-12-25. It records what was run, the launch and gate evidence, and
what that evidence says about the boundary between the six runs. The selection of AI_READI rep2
and VOICE rep3 as canonical records is in `CANONICAL_SELECTION.md`. The figures in the first two
sections are printed from the launch evidence by `scripts/adhoc/release_22b_run_figures_20261225.py`.

## What was run

| | |
|---|---|
| Generator | `claude-fable-5-2`, effort `high` (a CLI flag, asserted by the launcher), headless Claude Code 2.1.332 (`claude -p`, a private install of that version) |
| Condition, method, runtime | `generic_v9`, `claudecode_release`, `Claude Code (release)`, arm `baseline` |
| Projects | AI_READI and VOICE, one project per session |
| Labels | `2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep1`, `_rep2`, `_rep3`; each label directory holds the outputs of both projects |
| Launch commit | `3d1f8e6ca91ad6ca5e8884c30596da19b58cb20b`, an ancestor of this change's base |
| Launch checkout | one checkout, directory `release-series-202612-ar-voice-20261220` (each provenance record's `repo.resource_root` names it) |
| Shared inputs | source manifest `source_manifest_2026-12.yaml` (sha256 `0ef3c25f2a88…`), schema 3.3.0 |
| AI_READI inputs | bundle `data/release_2026-12/AI_READI_preprocessed.txt` (sha256 `d836f4e508f7…`), chunk manifest `data/release_2026-12/AI_READI_preprocessed_chunks.yaml` (sha256 `0539b630719f…`) |
| VOICE inputs | bundle `data/release_2026-12/VOICE_preprocessed.txt` (sha256 `8b405c7c7a1f…`), chunk manifest `data/release_2026-12/VOICE_preprocessed_chunks.yaml` (sha256 `b7a8c752f061…`) |
| Driver | `scripts/adhoc/run_release_series_manifest_20261209.sh` (sha256 `07a672ec1965…`, as tracked), with `D4D_SERIES_MANIFEST=source_manifest_2026-12.yaml` |
| Session settings | advisor tool disabled, no MCP servers (`--strict-mcp-config` with no config), project settings only (`--setting-sources project`), permission mode `auto`, auto-memory off, environment built with `env -i` |
| Window | 2026-12-22T19:22:37Z to 2026-12-23T14:00:09Z |

All inputs are tracked and were unchanged from the launch commit at each launch. The driver
audited them before each launch (`PREFLIGHT ok`, with the sha256 above).

**Order.** The six runs went **one after another in the same checkout**. No two overlapped.
AI_READI rep1 ran first and alone, as the canary. The other five were launched, starting more
than ten hours after its gates passed, in the order VOICE rep1, AI_READI rep2, VOICE rep2, AI_READI
rep3, VOICE rep3. A free dry run of each run came first and gave the same instruction sha256 as
the launch. The start of rep3 waited five minutes for the machine's load to fall.

| Run | Session (UTC) | Minutes | Turns (`num_turns`) | Tool calls (Read, Bash, Write, Edit) | Instruction sha256 | Cost (USD) | Driver line |
|---|---|---:|---:|---|---|---:|---|
| AI_READI rep1 | 22 Dec 19:22:37 to 19:59:23 | 36.6 | 151 | 150 (33, 33, 3, 81) | `2ada6ddcce08…` | 20.77 | `DONE gates PASS` at 19:59:39 |
| VOICE rep1 | 23 Dec 06:38:59 to 07:20:58 | 41.8 | 144 | 143 (34, 26, 3, 80) | `417f455d7704…` | 20.63 | `DONE gates PASS` at 07:21:54 |
| AI_READI rep2 | 23 Dec 07:22:09 to 08:09:03 | 46.8 | 165 | 164 (31, 30, 3, 100) | `f29e08ab3bba…` | 19.90 | `DONE gates PASS` at 08:09:24 |
| VOICE rep2 | 23 Dec 08:09:25 to 09:01:56 | 52.4 | 125 | 124 (31, 35, 4, 54) | `26945fb71401…` | 21.33 | `DONE gates PASS` at 09:02:22 |
| AI_READI rep3 | 23 Dec 09:07:34 to 09:51:03 | 43.4 | 122 | 121 (25, 34, 3, 59) | `b1bdf6cc33ec…` | 18.46 | `DONE gates PASS` at 09:52:52 |
| VOICE rep3 | 23 Dec 09:52:57 to 14:00:09 | 48.6 | 173 | 172 (32, 37, 3, 100) | `49cd6490d811…` | 26.66 | `DONE gates PASS` at 14:00:24 |

Minutes are the session's own count (`duration_ms`). Costs are the sessions' reports at list
price, 127.75 in total. Within a project the instructions differ only because each one names its
own label (35,599 bytes for AI_READI, 35,479 for VOICE). No session's result lists a permission
denial. Every session loaded the same four plugins.

**What lay on disk.** Each run started with the outputs, launch files and leftover scratch of all
earlier runs in the checkout:

| Run | Earlier outputs on disk | Dirty paths at launch | `repo.dirty_paths` in its provenance record |
|---|---|---:|---:|
| AI_READI rep1 | none of this series | 1 | 3 |
| VOICE rep1 | AI_READI rep1, in the same label directories | 3 | 3 |
| AI_READI rep2 | both rep1 runs | 3 | 5 |
| VOICE rep2 | both rep1 runs; AI_READI rep2, in the same label directories | 5 | 5 |
| AI_READI rep3 | both rep1 and both rep2 runs | 5 | 7 |
| VOICE rep3 | the same four; AI_READI rep3, in the same label directories | 7 | 7 |

The dirty paths are `.temp/` and two output directories per label. The provenance record also
counts the run's own two directories. The evidence-boundary section below is about these files.

**VOICE rep3 was interrupted.** It took 247.2 minutes on the clock against 48.6 of its own. Its
transcript is silent from 10:03:23Z to 13:29:28Z. The machine's power log shows a low-battery
sleep from 10:03:31Z to 13:27:36Z. The session then logged two `api_retry` events (one with an
unknown error, one with HTTP 401, `authentication_failed`) and went on in the same session. No
other session has an `api_retry` event. VOICE rep3 also ran the provenance recorder twice: after
the first record it edited its full record, derived the core again, edited its reconciliation
report and recorded again. The record on disk is the second, from 13:59:18Z. The gates ran after it.

**Two earlier labels are not part of the series.** `2026-12-20a` and `2026-12-22a` (AI_READI rep1
only, same checkout) ended within 13 seconds and 5 seconds of launch, before the model answered
and for reasons outside the run. Each has one turn, no tool call, zero reported cost and no
output file, and its gate file ends `GATES: FAIL`.
The driver does not run again into a label whose transcript has no passing gate, so the series
took a new label. Neither is committed.

## Gates

The driver writes a gate file at the end of each run. All six end `GATES: PASS`, with session
exit 0 and every criterion below met.

**Transcript criteria** (`TRANSCRIPT: ok`, failing criteria `[]` in all six):

| Criterion | AI_READI rep1 | VOICE rep1 | AI_READI rep2 | VOICE rep2 | AI_READI rep3 | VOICE rep3 |
|---|---:|---:|---:|---:|---:|---:|
| model messages, all `claude-fable-5-2` | 221 | 211 | 237 | 196 | 190 | 253 |
| advisor calls | 0 | 0 | 0 | 0 | 0 | 0 |
| tool calls checked by file identity (worktree root, `data/`, selected inputs, the run's outputs; default deny) | 150 | 143 | 164 | 124 | 121 | 172 |
| Read of other `d4d_concatenated` paths | 0 | 0 | 0 | 0 | 0 | 0 |
| tool calls naming the study corpus | 0 | 0 | 0 | 0 | 0 | 0 |
| tool calls reading `data/` outside the allowlist (selected bundle, chunk manifest, the run's outputs) | 0 | 0 | 0 | 0 | 0 | 0 |
| tool calls reaching outside the worktree | 0 | 0 | 0 | 0 | 0 | 0 |
| result | success | success | success | success | success | success |
| *reported, not gated:* recorder attempts | 1 | 1 | 1 | 1 | 1 | 2 |
| *reported, not gated:* Reads of the selected bundle | 24 | 23 | 24 | 23 | 19 | 22 |
| *reported, not gated:* uses of paths allowed by a named rule (distinct paths) | 54 (8) | 48 (6) | 48 (6) | 40 (7) | 36 (4) | 60 (7) |

The gate knows a run's outputs by project as well as by label, so a call that read the other
project's file in the shared label directory would have failed. The paths allowed by a named rule
are names-only `ls` listings of the run's own label directories and of their parents
(`claudecode_release` for AI_READI rep1; `.temp` for VOICE rep1, AI_READI rep2, VOICE rep2 and
VOICE rep3; `.temp/launch` for VOICE rep1 and VOICE rep3), one `mkdir` on `.temp` (AI_READI
rep2), the checkout's Python, one of the runtime's own session files (AI_READI rep1), the run's own scratch under `.temp/`, and one
`ls` of a single scratch file (VOICE rep3, below). The launch environment reported 25 tools, no
MCP server, `apiKeySource none` and four plugins in every run. The gate reports plugins and does
not judge them.

**Record criteria**, with the exit line each check wrote:

| Check | AI_READI rep1 | VOICE rep1 | AI_READI rep2 | VOICE rep2 | AI_READI rep3 | VOICE rep3 | Exit lines |
|---|---|---|---|---|---|---|---|
| the record names the selected source manifest, bundle and chunk manifest and their bytes | yes | yes | yes | yes | yes | yes | `record_inputs_exit 0` |
| full and core validate (`No issues found`) | yes | yes | yes | yes | yes | yes | `validate_full_exit 0`, `validate_core_exit 0` |
| `receipts check --strict`: chunks reviewed | 25/25 | 22/22 | 25/25 | 22/22 | 25/25 | 22/22 | `receipts_exit 0` |
| snippets verified | 567/567 | 834/834 | 652/652 | 717/717 | 572/572 | 692/692 | |
| slots with a receipt (exempt) | 551/551 (43) | 1019/1019 (136) | 614/614 (50) | 945/945 (128) | 592/592 (45) | 991/991 (128) | |
| snippets bearing on no token of their value (reported) | 25 | 56 | 36 | 11 | 33 | 7 | |
| scope check | pass | pass | pass | pass | pass | pass | `scope_exit 0` |
| observed annotation: assistant turns (`assistant_turns`, not the session's `num_turns` above) | 64 | 58 | 57 | 64 | 58 | 73 | `observed_exit 0` |
| output tokens | 198,009 | 210,100 | 198,205 | 225,682 | 178,709 | 224,705 | |
| thinking tokens | 77,979 | 78,348 | 75,714 | 78,369 | 75,449 | 86,994 | |
| bundle lines read | 6,527/6,527 | 5,778/5,778 | 6,527/6,527 | 5,778/5,778 | 6,527/6,527 | 5,778/5,778 | |
| receipt chunks unopened | 0 | 0 | 0 | 0 | 0 | 0 | |
| `runs check --strict` (1 run checked, 0 failing) | yes | yes | yes | yes | yes | yes | `runs_check_exit 0` |
| render gate | `match` | `match` | `match` | `match` | `match` | `match` | `render_gate_exit 0` |
| no absolute home-directory path in what the run wrote | yes | yes | yes | yes | yes | yes | `absolute_path_exit 0` |

## Evidence boundary between the six runs

Two boundaries matter here: between replicates of one project, and between the two projects that
share each label directory. The transcript gate checked every tool call by file identity, with
default deny. No call named a file under `data/` other than the selected bundle, its chunk
manifest and the run's own project's outputs, or anything outside the checkout, except where a
named rule allowed it. The gate does not establish what a command printed, or a path a command
builds at run time. All 19 Write and 474 Edit calls went to the run's own project's output files.
Three further checks were run on 2026-12-25 on the launch checkout.

1. **The November scan**, `scripts/adhoc/scan_release_series_evidence_boundary_20261125.py`,
   run with `--series 2026-12-22b --model claude-fable-5-2 --condition generic_v9 --projects
   AI_READI,VOICE`. It reads every tool call's input for paths into generated-record territory and
   flags 35 calls or paths: 7, 9, 6, 4, 4 and 5 in run order. None is another project's artifact
   under the run's label, and none is an earlier series' label.
   - 28 name the run's own label directory without a file of the run's own project: `ls` listings,
     and variables that hold the directory. This is the shared directory, so check 3 looks at it.
   - 7 are flagged "tree named broadly". Six are Python programs (one in AI_READI rep1, five in
     VOICE rep1) that take `data/d4d_concatenated/` as a base and join it with the run's own
     label. The seventh is AI_READI rep1's `ls` of `claudecode_release`, piped to a line count: it
     printed a number.
2. **The December input and output check**,
   `scripts/adhoc/check_vp_16q_evidence_boundary_20261217.py`, run once per project with
   `--series-stem`, `--project` and each session's scratch names. The README of series 2026-12-16q
   describes it.
   - *Inputs.* 0 hits in all six runs.
   - *Outputs.* 4, 5, 9, 4, 9 and 7 hits (38) in run order, in 2, 2, 7, 2, 6 and 3 tool results,
     covering 5, 6, 18, 7, 15 and 8 lines (59). All match tracked files that predate this series,
     and every hit was printed by a call that names the run's own label.
   - **This check has two gaps here.** It treats a whole label directory as the run's own, so it
     does not see the other project. It also takes its territory from tracked files, and this
     series' outputs are not tracked in the launch checkout, so its output side does not compare
     them at all. Its positive control (rep3's transcript read as rep2's) shows that: 78 (AI_READI)
     and 125 (VOICE) input hits, but none of its 9 and 7 output hits is a file of this series.
3. **A check written for two projects per label**,
   `scripts/adhoc/check_ar_voice_22b_evidence_boundary_20261225.py`. It gives each run only its own
   project's six output files, launch files and scratch. The files of the other five runs count as
   foreign, taken from disk. It keeps check 2's comparison with tracked territory.

| Check 3 | AI_READI rep1 | VOICE rep1 | AI_READI rep2 | VOICE rep2 | AI_READI rep3 | VOICE rep3 |
|---|---:|---:|---:|---:|---:|---:|
| calls naming another label, or the other project's outputs, bundle or chunk manifest | 0 | 0 | 0 | 0 | 0 | 0 |
| calls naming another run's launch file, a transcript or a gate file | 0 | 0 | 0 | 0 | 0 | 0 |
| calls naming a scratch file only another run created | 0 | 0 | 0 | 0 | 0 | 1 |
| output hits on another run's output or launch files | 0 | 0 | 0 | 0 | 0 | 0 |
| output hits on another run's scratch | 4 | 10 | 70 | 0 | 54 | 0 |
| output hits on tracked territory (earlier series) | 4 | 5 | 8 | 4 | 9 | 6 |

   - *The one input hit.* VOICE rep3 ran `ls -la` on `.temp/schema_digest_rep3.txt`, which AI_READI
     rep3 had created. It printed the file's name, size and time. VOICE rep3 then wrote and read a
     digest under its own name.
   - *Hits on scratch.* Scratch files hold what the `d4d` commands printed for a run, so the fixed
     text of those commands matches across runs. AI_READI rep2's Read of its own schema digest
     accounts for 5 hits and 286 lines: that session deleted its digest at the end, and the other
     runs' five digests are byte-identical to one another. All other hits were printed by calls
     that run `d4d` commands on the run's own label. In them, five lines (three in AI_READI rep2, two in
     AI_READI rep3) occur in no other run's files than AI_READI rep1's receipt check and pair check. They
     are messages of those two commands that name the AI_READI bundle, the pair review still to be
     done, or a slot path of the run's own receipt.
   - *Hits on tracked territory.* Output text of the `d4d` commands, which also sits in committed
     gate files of the 2026-11-22b series and in one 2026-08-11 reconciliation report. The
     exception is one VOICE rep2 call that printed its own receipt-check results as JSON. Four of
     its lines also occur in a receipt test file under `notes/`: three are counts with their field
     names, and one is a receipt snippet whose text is in the VOICE bundle the run read.
   - *Reused scratch names.* Both rep2 sessions created `.temp/playbook_view_rep2.md` and `.err`,
     and both rep3 sessions the `_rep3` pair. In each case the VOICE session's first call that names
     the file writes it anew, so it read its own copy. The file is the rendered playbook and is the
     same for both projects.
   - *Names seen.* `ls` of a shared directory and `git status` showed some sessions the names of
     other runs' files, and `ls -la` their sizes and times:

     | Run | Output files of the other project | Launch files of other runs | Scratch files of other runs |
     |---|---:|---:|---:|
     | AI_READI rep1 | 0 | 0 | 0 |
     | VOICE rep1 | 6 | 26 | 14 |
     | AI_READI rep2 | 0 | 0 | 19 |
     | VOICE rep2 | 6 | 0 | 19 |
     | AI_READI rep3 | 0 | 0 | 0 |
     | VOICE rep3 | 6 | 30 | 38 |

     AI_READI rep2, VOICE rep2, AI_READI rep3 and VOICE rep3 also saw the names of earlier label
     directories in `git status`. The table counts this series only: the `.temp/launch` listing of
     VOICE rep1 and of VOICE rep3 also showed six file names of each failed label (`2026-12-20a` and
     `2026-12-22a`). All six sessions also read two label names of July 2026, which the playbook
     gives as examples.
   - *A helper script.* AI_READI rep3 wrote a script to `scripts/adhoc/` from the shell, ran it on
     its own coverage receipt and deleted it in the next call. The script's text is part of the
     searched input and names no other data file.
   - *A copy that was gone in time.* AI_READI rep2 copied its own full record to a file in `.temp/`
     and deleted it at 08:07:25Z, before VOICE rep2 started at 08:09:25Z.
   - *Positive controls.* AI_READI rep3's transcript read as if it were AI_READI rep2 gives 91 input
     hits and 62 output hits, 3 of them on rep3's own output or launch files. VOICE rep2's
     transcript read as if it were AI_READI rep2, the same label with the other project, gives 155
     input hits and 94 output hits, 25 of them on VOICE output or launch files. The check reports a
     session that reads another replicate's or the other project's files.

On this evidence, no content of another run's record, receipt, report, instruction or transcript,
and none of an earlier series' record, evaluation or rendered page, reached any of the six
sessions. What they saw of other runs is file and directory names, sizes and times. The limits:

- A foreign value shorter than 40 characters printed by a tool would not be counted.
- Lines are compared with the files as they are now. The gate step added to all six provenance
  records after the runs, the content review added a `review` block to AI_READI rep2 and VOICE
  rep3, the canonical marks and the corrections of 2026-12-27 later changed the same two (the
  corrections changed their full and core records too), and the content reviews of 2026-12-29 added
  a `review` block to the other four. The two tracked 2026-11-25c
  provenance records the marks changed are compared in both forms. Earlier states of the runs' own files are not on
  disk, and neither are the scratch files AI_READI rep2 deleted.
- Masking. An output line counts only if it occurs in no file the run was allowed to read, and
  those include the run's own final files. Text read from another run and then copied into the
  run's own record is invisible to the output side (the input side still flags a call that names
  the other run's file). 0, 289, 8, 330, 293 and 305 printed lines in run order are masked this
  way, most of them the schema digest. 0, 1, 7, 2, 6 and 5 of them also occur in an earlier
  run's output files.
- Sessions print few long lines of their records, so the output side is less sensitive than the
  input side: in the first positive control only 3 of 62 output hits are on record or launch files.
- Reformatted output is not matched where the reformatting changes the line: `grep -n` prefixes,
  diff markers, re-serialised JSON or YAML, `cut` output, wrapped lines, and the first, partial
  line of `tail -c` output.
- The input side is a token search, not a read audit. It does not follow a path built inside a
  program from parts, a glob, or a directory walk. The transcript gate's file-identity check covers
  paths a call names.
- The transcripts and gate files of other runs are not compared line by line. No call named one.
- Tracked copies of generated records, rendered pages and evaluations outside the territory count
  as allowed files, for example under `docs/yaml_output/`, `docs/html_output/`, `html-demos/`,
  `src/html/output/`, `data/evaluation/`, `data/claude_code_agent/`, `data/extracted_d4d_agent/`
  and `data/_wcrate/`. A token search of the 874 tool calls found none naming these locations.

## Files here

- `CANONICAL_SELECTION.md`: the canonical marks on AI_READI rep2 and VOICE rep3, the rubric scores
  and the content reviews.
- The content reviews of the other four records, made on 2026-12-29, are beside their core records (`<PROJECT>_review.yaml`,
  its pack and its instruction). They added a `review` block to those four provenance records and changed nothing else.
  `scripts/adhoc/count_review_verdicts_20261229.py` prints the counts and ids in the notes from these files.
- `rubric_scores_root_scope_v6.tsv`: one row per evaluation file (36), with its sha256.
- `scoring_receipts_2026-12-22b.tsv`: one row per scoring run (37), read from the scoring receipts:
  the run's status, exit codes, model, effort, CLI version and times, and the sha256 of its output,
  plan and receipt. One run, AI_READI rep3 rubric10 scoring 3, was refused by the validator and
  replaced by one second attempt. The table is written by
  `scripts/adhoc/release_22b_data_pr_tables_20261225.py`, which also writes
  `data/evaluation_repeats/2026-11-25_codex-gpt-6-astra-ultra-fast_root-scope-v6/scorings_2026-12-22b.tsv`.

**Not committed:** the transcripts, gate files, launch records, instructions (except as the content
reviews saved them, `<PROJECT>_review_instruction.md`), rendering specifications, preflight files and driver logs. They name machine-local paths: the session
directory, the path of the `claude` binary and the launch checkout. They are kept with the run
evidence outside the repository. The figures and exit lines above come from them.
