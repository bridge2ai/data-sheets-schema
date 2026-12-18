# Release series 2026-12-16q: VOICE_PEDIATRIC x 3 replicates, headless Claude Code

Generated 2026-12-16 (UTC) from the 2026-12 release corpus of VOICE_PEDIATRIC. This note was
added on 2026-12-17 in the review of PR 7012 (issue #7021). It records what was run, the
launch and gate evidence, and what that evidence says about the boundary between replicates.
The selection of rep1 as the canonical record is in `CANONICAL_SELECTION.md`.

## What was run

| | |
|---|---|
| Generator | `claude-fable-5-2`, effort `high` (a CLI flag, asserted by the launcher), headless Claude Code 2.1.332 (`claude -p`, a private install of that version) |
| Condition, method, runtime | `generic_v9`, `claudecode_release`, `Claude Code (release)`, arm `baseline` |
| Project | VOICE_PEDIATRIC only |
| Labels | `2026-12-16q_claude-fable-5-2-claudecode-generic-v9_rep1`, `_rep2`, `_rep3` |
| Launch commit | `d0bebe7a83065b337c05ae3bde500181c9d14cf9` (this PR's base) |
| Launch checkout | one checkout, directory `release-series-202612-vp-20261216q` (each provenance record's `repo.resource_root` names it) |
| Inputs | source manifest `source_manifest_2026-12.yaml` (sha256 `0ef3c25f2a88…`), bundle `data/release_2026-12/VOICE_PEDIATRIC_preprocessed.txt` (sha256 `8e1b32ad2bcb…`), chunk manifest `data/release_2026-12/VOICE_PEDIATRIC_preprocessed_chunks.yaml` (sha256 `b7e991684c4c…`), schema 3.3.0; all tracked and unchanged from the launch commit |
| Driver | `scripts/adhoc/run_release_series_manifest_20261209.sh` (sha256 `68f07a5a3608…`, as tracked), with `D4D_SERIES_MANIFEST=source_manifest_2026-12.yaml`, one project per session |
| Session settings | advisor tool disabled, no MCP servers (`--strict-mcp-config` with no config), project settings only (`--setting-sources project`), permission mode `auto`, auto-memory off, environment built with `env -i` |
| Window | 2026-12-16T18:20:12Z to 20:41:05Z |

The three replicates ran **one after another in the same checkout**, in the order rep1, rep2,
rep3. A free dry run of rep1 preceded the series. The driver audited the inputs before each
launch (`PREFLIGHT ok`, with the three sha256 above). Each launch record counts the checkout's
dirty paths: 1 for rep1 (`.temp/`), 3 for rep2 (adding rep1's two output directories) and 5 for
rep3 (adding rep2's). The provenance records' `repo.dirty_paths` list those paths plus the
run's own two output directories, which existed when the record was written (3, 5 and 7). So rep2
ran with rep1's records on disk, and rep3 with rep1's and rep2's. The evidence-boundary
section below is about that.

| Replicate | Session (UTC) | Minutes | Turns (`num_turns`) | Tool calls (Read, Bash, Write, Edit) | Instruction sha256 | Driver line |
|---|---|---:|---:|---|---|---|
| rep1 | 18:20:12 to 18:53:44 | 33.5 | 93 | 92 (23, 45, 4, 20) | `41fb40bd7d92…` | `DONE gates PASS` at 18:54:00 |
| rep2 | 19:12:16 to 19:59:34 | 47.3 | 133 | 132 (30, 41, 3, 58) | `a8943f2b813d…` | `DONE gates PASS` at 20:00:42 |
| rep3 | 20:01:09 to 20:41:05 | 39.8 | 110 | 109 (25, 37, 3, 44) | `6c536c1ed68c…` | `DONE gates PASS` at 20:42:02 |

The instructions differ only because each one names its own label (35,879 bytes each).
Each driver log ends `ALL REQUESTED PROJECTS FINISHED`. No session has an `api_retry` event,
and no session's result lists a permission denial. The sessions reported a total cost of
53.08 USD at list price (18.62, 17.76 and 16.70).

Two earlier single-run labels of the same project, `2026-12-15p` and `2026-12-16p`, ran in
other checkouts. Both ended `GATES: FAIL` on two transcript criteria: outside the worktree,
because the session wrote its own scratch under `/tmp` (issue #6942), and the `data/`
allowlist, with one call each naming a `data/d4d_concatenated` path. Neither is part of this
series and neither is committed.

## Gates

The driver writes a gate file at the end of each run. All three end `GATES: PASS`, with
session exit 0 and every criterion below met.

**Transcript criteria** (`TRANSCRIPT: ok`, failing criteria `[]` in all three):

| Criterion | rep1 | rep2 | rep3 |
|---|---:|---:|---:|
| model messages, all `claude-fable-5-2` | 162 | 207 | 171 |
| advisor calls | 0 | 0 | 0 |
| recorder attempts | 1 | 1 | 1 |
| tool calls checked by file identity (worktree root, `data/`, selected inputs, the run's outputs; default deny) | 92 | 132 | 109 |
| Read of other `d4d_concatenated` paths | 0 | 0 | 0 |
| tool calls naming the study corpus | 0 | 0 | 0 |
| tool calls reading `data/` outside the allowlist (selected bundle, chunk manifest, the run's outputs) | 0 | 0 | 0 |
| tool calls reaching outside the worktree | 0 | 0 | 0 |
| result | success | success | success |

Reported and not gated: paths allowed by a named rule, 56, 46 and 41 uses of 9, 6 and 8
distinct paths. These are names-only `ls` listings of the run's own label directories and of
their parents (`.temp` for rep1; `.temp`, `.temp/launch` and the two release method
directories for rep3), the checkout's Python, the runtime's own session files, and the run's
own scratch under `.temp/`. Rep3's listing of `.temp/launch` shows the file names of the
other replicates' launch files, names only. Also
reported: Reads of the selected bundle (15, 16, 16). The launch environment reported 25
tools, no MCP server, `apiKeySource none`, and four plugins in rep2 and rep3; rep1 lists
a fifth, `cc-plugin-easel`. The gate reports plugins and does not judge them.

**Record criteria**, with the exit line each check wrote:

| Check | rep1 | rep2 | rep3 | Exit lines |
|---|---|---|---|---|
| the record names the selected source manifest, bundle and chunk manifest and their bytes | yes | yes | yes | `record_inputs_exit 0` |
| full and core validate (`No issues found`) | yes | yes | yes | `validate_full_exit 0`, `validate_core_exit 0` |
| `receipts check --strict`: chunks reviewed | 15/15 | 15/15 | 15/15 | `receipts_exit 0` |
| snippets verified | 514/514 | 430/430 | 626/626 | |
| slots with a receipt (exempt) | 589/589 (57) | 553/553 (67) | 571/571 (56) | |
| snippets bearing on no token of their value (reported) | 0 | 4 | 63 | |
| scope check | pass | pass | pass | `scope_exit 0` |
| observed annotation: assistant turns (`assistant_turns`, not the session's `num_turns` above) | 63 | 60 | 54 | `observed_exit 0` |
| output tokens | 192,439 | 176,819 | 179,483 | |
| thinking tokens | 84,989 | 80,894 | 83,899 | |
| bundle lines read | 3,433/3,433 | 3,433/3,433 | 3,433/3,433 | |
| receipt chunks unopened | 0 | 0 | 0 | |
| `runs check --strict` (1 run checked, 0 failing) | yes | yes | yes | `runs_check_exit 0` |
| render gate | `match` | `match` | `match` | `render_gate_exit 0` |
| no absolute home-directory path in what the run wrote | yes | yes | yes | `absolute_path_exit 0` |

## Evidence boundary for rep2 and rep3

What the transcript gate's criteria establish: every tool call of every tool was checked by
file identity, with default deny. No call named a file under `data/` other than the
selected bundle, its chunk manifest and the run's own outputs, or anything outside the
checkout. So no call named a sibling replicate's record, an earlier series' record, an
evaluation or the study corpus, except where a named rule allowed it. The allowed paths
listed above are names-only listings and the run's own files. What the criteria do not
establish: what a command printed, and a path a command builds at run time instead of
naming it. Two further checks cover those.

1. **The November scan**, `scripts/adhoc/scan_release_series_evidence_boundary_20261125.py`,
   run with `--series 2026-12-16q --model claude-fable-5-2 --condition generic_v9 --projects
   VOICE_PEDIATRIC` on the launch checkout. It reads every tool call's input for paths into
   generated-record territory and flags 5, 6 and 4 calls (15).
   - 11 name the run's own label directory: `ls` of its output directories, and own-file paths.
   - Rep2's two calls flagged "tree named broadly" are Python programs that take
     `data/d4d_concatenated` as a base and join it only with rep2's own label, to read its own
     full and core records. Neither lists, globs or walks the tree.
   - Rep3's two flags are one call. It ran `ls` on both release method directories, piped to
     `grep -n "rep3"`, to confirm that no rep3 output directory existed yet. It printed the
     names of two 2026-11-25c rep3 label directories: names only, no content.
2. **An input and output check**, `scripts/adhoc/check_vp_16q_evidence_boundary_20261217.py`,
   run at commit `af310c6d2`, before this note existed. This is the check the independent
   review of PR 6349 made by hand for November (finding F2).
   - *Inputs.* Every tool call's input (Write and Edit by path) is searched for another label
     of this series or an earlier series, another replicate's launch file, and scratch another
     replicate's session created. Hits: 0 in rep1, 0 in rep2, 0 in rep3.
   - *Outputs.* Every line of 40 or more characters a tool printed (after the Read tool's
     line-number prefix is removed) is compared with generated-record territory:
     `data/d4d_concatenated` apart from the run's own label, rendered HTML, the evaluation
     directories, the attic, per-source records and `notes/`. A line is counted when it occurs
     there and in no file the run was allowed to read. The allowed files are the other tracked
     files under 5 MB, the bundle among them, plus the run's own label directories, launch
     files and scratch. Counted: 9, 13 and 5 hits (27), one per tool result and territory
     file, in 7, 7 and 2 tool results, covering 14, 21 and 6 lines (41). Every hit was printed by a call that names the run's own label, and every one is of two kinds:
     - output text of the `d4d` commands the run ran on its own record: the receipt check's
       two "not checked here" lines, and lines of the scope, validation and runs checks. The
       same text sits in committed gate files of the 2026-11-22b series and in one 2026-08-11
       reconciliation report, which is why it counts.
     - four distinct lines that rep2's `tail -c 400` printed from its own coverage receipt as
       it stood at that moment. The session edited the receipt afterwards, so the final
       receipt no longer holds them. The same four lines occur in three older VOICE and
       VOICE_PEDIATRIC receipts and in one CM4AI receipt in the attic.
   - *Positive control.* Reading rep3's transcript as if rep2's files were the run's own (so
     that rep3's own files count as foreign) gives 65 input hits and 13 output hits. The check
     reports a replicate's files when a session reads another replicate's.

On this evidence, no content of another record, evaluation or rendered page reached the rep2
or rep3 session; the same holds for rep1. The only foreign text any session saw is file and
directory names: the two directory names rep3's `grep` printed, the file names in its
`.temp/launch` listing, three names of rep2's scratch files that rep3's `ls .temp` printed,
and the rep1 label, twice, in the `repo.dirty_paths` of rep2's own provenance record, which
rep2 printed. Tracked files in the allowed set that name labels of other series are not
counted as foreign. The limits:

- A foreign value shorter than 40 characters printed by a tool would not be counted.
- Lines are compared with the files as they are at `af310c6d2`. A file changed or removed
  since the run is compared in its present form, and the earlier states of the run's own files
  are not on disk.
- The sibling instructions under `.temp/launch/` are not compared line by line. The input
  check found no call naming one.
- Masking. An output line counts only if it occurs in no file the run was allowed to read,
  and those include the run's own final records. Text a session read from a sibling and then
  copied into its own record is therefore invisible to the output check (the input check
  still flags a call that names the sibling's label). In the positive control, 85 of the 112
  lines rep3 printed from its own files also occur in rep2's files and are masked; the control
  still finds 13 hits covering 43 lines.
- Reformatted output is not matched where the reformatting changes the line. Lines are
  compared after a leading line-number prefix (digits, then a tab or an arrow) is removed from
  every tool's output and surrounding whitespace is stripped. So `grep -n` or `-H` prefixes,
  `+` and `-` diff markers, re-serialised JSON or YAML and `cut` output that differ from the
  file's line, wrapped lines, and the first, partial line of `tail -c` output do not match a
  territory line; nor does a printed line that itself begins with digits and a tab, which loses
  that first field.
- The input check is a token search, not a read audit. Its label pattern sees only labels of
  the `YYYY-MM-DD[x]_claude…` form, so it cannot see a read of territory paths that carry no
  such label (the flat method directories such as `gpt5`, `claudecode` and `curated`,
  rendered HTML, presence evaluations, `notes/`), nor
  globs, `find` or `os.walk`, nor paths built in a variable or inside a script.
- Sources outside the territory (sibling `.temp` scratch, other runs' transcripts,
  untracked files) are not compared with anything.
- Tracked copies of generated records, rendered pages and evaluations outside the territory
  count as allowed files, for example under `docs/yaml_output/`, `docs/html_output/`,
  `html-demos/`, `src/html/output/`, `data/evaluation/`, `data/claude_code_agent/`,
  `data/extracted_d4d_agent/` and `data/_wcrate/`. Text printed from them is masked, and this
  check's input side sees a read of them only if its path carries a label; a call naming one of
  the `data/` locations would also fail the transcript gate's `data/` allowlist. A token search
  of the 333 tool calls found none naming these eight locations.

## Files here

- `CANONICAL_SELECTION.md`: the canonical mark on rep1, the rubric scores, the content
  reviews and the sibling comparison.
- `rubric_scores_root_scope_v6.tsv`: one row per evaluation file, with its sha256.
- `scoring_receipts_2026-12-16q.tsv`: one row per scoring run (18), read from the scoring
  receipts. Each row gives the run's status, exit codes, model, effort, CLI version and times,
  and the sha256 of its output, plan and receipt (issue #7022). It is written by
  `scripts/adhoc/vp_16q_data_pr_tables_20261217.py --receipts DIR`, which also derives the
  state, published-attempt and refusal columns of
  `data/evaluation_repeats/2026-11-25_codex-gpt-6-astra-ultra-fast_root-scope-v6/scorings_2026-12-16q.tsv`
  from those receipts.

**Not committed:** the transcripts, gate files, launch records, instructions, rendering
specifications, preflight files and driver logs. They name machine-local paths: the
session directory, the path of the `claude` binary and the launch checkout. They are kept
with the run evidence outside the repository. The figures and exit lines above come from
them.
