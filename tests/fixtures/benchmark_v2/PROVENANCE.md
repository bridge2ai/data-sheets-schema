# Provenance of the benchmark v2 verifier fixtures

Written by the lead session, 2026-12-11. The cases, their expected answers and `README.md` in this folder were
written by a fresh Codex session; the lead copied them here unchanged (`diff -rq` empty) and wrote only this file.

- **Session:** `codex exec` (codex-cli 0.174.0, model gpt-6.2-astra, reasoning effort max, sandbox
  `workspace-write` with network access off), thread `01a26421-8994-70a1-928b-9929587955c3`, started
  2026-12-11T08:04:06Z, ended 08:16:26Z, exit 0. It was not the key builder or the key reviewer, and it was
  never shown a generated AI-READI or VOICE record, a review of one, or the verifier's code.
- **Owner word:** "1 yes 2 yes", typed in the lead session on 2026-12-11, approving this session.
- **Network probe (before launch):** `codex sandbox -P :workspace` running `curl https://example.com` failed
  (exit 6, host not resolved); the same command under `-P :danger-full-access` returned HTTP 200.
- **Workspace:** a directory outside every checkout holding only `BRIEF.md` (sha256 `3b760023…aab689`) and
  `reference/`: the v2 spec (`313e3b9a…114527`), the v1 spec (`7dd00036…3b6fd1`), the verifier interface as
  it stood then (`5924ef31…c628`), the merged schema pinned in spec section 2 (`3a819105…0ccb6`) and the CHORUS
  chunk manifest as a format example (`ec9d81c5…108a`).
- **Audit of the session's commands:** 51 commands, all `bash -lc` inside the workspace (`cat`, `sed`, `rg`,
  `wc`, `nl`, `shasum`, `find`, `ls`, `ruby`); none named a path outside the workspace, none was a network
  or git command, and every file change was inside the workspace. Residuals: `bash -lc` reads the login
  shell's startup files; Codex tried to start three configured MCP servers, which were unavailable and were
  omitted from the turn (no MCP call appears in the log).
- **Its scripts:** `scripts/adhoc/build_benchmark_v2_fixtures.rb` and `check_benchmark_v2_fixtures.rb` are the
  session's own generator and checker, copied unchanged. `python3` in its sandbox had no `yaml` module, so it
  used Ruby's Psych.
- **Logs kept outside the repository:** the event log (`728b60b2…0aa0`), the final message (`2630928c…74b7`),
  stderr, the probe record and the Codex rollout file for the thread above.
- **Interface edits after the fixtures:** the session marked three cases ambiguous (a rejected citation and
  the link rules; an unknown listed id and the link rules; a predecessor key and the format rule). The
  interface now states the reading those cases expect. No expected answer was changed; one verifier rule
  (the predecessor key also failing the format rule) was changed to match its case.

## After the read-only reviews of c4d82da4b (2026-12-11)

Two read-only reviews (a fresh Codex session and a Claude subagent, each on an archive copy outside the
repository) found defects that became issues #6782 to #6810. The fixes in this PR changed the verifier and
the interface; **no case and no expected answer was changed**, and all 69 cases pass unchanged after every fix.

Interface edits, each stating a reading the cases did not settle or a defect the reviews found:

- section 1: the verifier assumes no concurrent writer in the workspace; a swap is left to the command audit (#6803);
- section 2: the five codes the verifier already emitted are named (`E_TOP_KEY`, `E_ITEM_KEY`, `E_BENCHMARK_VERSION`,
  `E_PROJECT`, `E_PIN_FIELD`; #6809); integers are integers (#6786); patterns match whole strings (#6782);
  `referent` and `notes` are type-checked (#6787);
- section 4: an item's citations count under its id whether or not the id passes the id rule (#6794); "line break"
  means any character `str.splitlines` splits on (#6788); sweep `notes` is a string (#6787);
- section 5: a symlinked directory component is a path finding (#6795); projects are verified from the hashed
  bytes (#6785) and only when every manifest check passed (#6796); `E_MANIFEST_COUNT` is checked when the
  items file is parsed;
- section 6: what a duplicate key is (#6797); what the diagnostics destination may not be (#6784); how
  diagnostics fields are escaped (#6792) and written (#6783); no help option (#6791);
- section 7: v1's DOI normalization, step for step (#6789).

After the scoped re-checks of a06db4a7f (issues #6811 to #6816 and round-2 notes on #6784, #6790, #6796, #6797,
#6798, #6799), with the 69 cases again unchanged and passing:

- section 2: an unknown `--project` is `E_INPUT`, as section 6 says (#6816);
- section 5: a duplicate key in the manifest also stops project verification (#6796);
- section 6: an existing destination is replaced only when it is empty or a diagnostics file (#6784, #6815); the
  temp file has a short name and mode 0600 (#6783, #6814); an internal error still gives the one
  summary line, with `internal_error` and exit 2 (#6798). The verifier version is now 3.

After the scoped re-checks of 848390502 (issues #6817 to #6826 and round-3 notes on #6784, #6798, #6799), with the
69 cases again unchanged and passing:

- section 1: the existing destination is a file the verifier reads (#6824);
- section 4: a non-string sweep project differs (#6825);
- section 6: the manifest's row names are read first and spellings compared after normalization (#6784); the
  diagnostics-file test is exact (#6821); the temp name is never the destination's and the mode is set to 0600
  (#6818, #6823); an internal error writes nothing (#6817); any loading error is `E_PARSE` (#6822). The verifier version is
  now 4.

Not changed, pending the owner: #6804 (trap evidence), #6805 (empty trap lists), #6806 (crossed specs),
#6807 (`.` components and symlinked directories), #6808 (code counts under structural errors). Cases for the
fixes and for the five named codes would come from a second blind fixture session (#6809), which needs the
owner's word.

## Second blind fixture session (2026-12-12)

- **Authority:** owner words "give recommendations and proceed to address", typed in the watcher tab at about
  2026-12-11T23:54:39Z and relayed by the watcher at 23:57:40Z. The watcher read them as approving this session
  (issue 6809) and the rule decisions below; they were not typed in the lead session.
- **Session:** `codex exec` (codex-cli 0.174.0, model gpt-6.2-astra, sandbox `workspace-write` with network
  access off), thread `01a26797-453e-78e1-8ccf-95f20070dc80`, started 2026-12-12T00:11:33Z, ended 00:13:25Z, exit 0. **Reasoning
  effort low:** the Codex configuration's default had changed since the first session (which ran at max); the
  lead did not edit it and did not pin the effort on the command line. Tokens: 298990 input
  (262144 cached), 6052 output, 177 reasoning.
  It was not the key builder or the key reviewer, and was never shown a generated record, a review of one, the
  verifier's code, the review reports or the existing cases (only their ids).
- **Network probe (before launch):** `codex sandbox -P :workspace` running `curl https://example.com` failed
  (exit 6, host not resolved); the same command under `-P :danger-full-access` returned HTTP 200.
- **Workspace:** a new directory outside every checkout holding only `BRIEF.md` (sha256 `7223369a…bd37fd7`)
  and `reference/`: the v2 and v1 specs and the merged schema (the same bytes as the first session's), the
  chunk manifest example, the verifier interface at commit 5d59a470b (`3fa08737…54c2d587`) and
  `existing_case_ids.txt` (the 69 ids).
- **Audit of the session's commands:** 9 commands, all `bash` inside the workspace (`cat`, `ls`, `rg`,
  `head`, `sed`, `xxd`, `python3`); none named a path outside the workspace, none was a network or git
  command. Its builder, `scripts/adhoc/build_reed_fixtures.py` (copied unchanged), uses relative paths only,
  reads only `reference/existing_case_ids.txt` and writes only under `out/` and its inventory,
  `fixture-inventory.txt`, in its working directory. `python3` had PyYAML this
  time. Residuals as before: one `bash -lc` reads the login shell's startup files; three configured MCP
  servers were unavailable and omitted.
- **Output:** 75 cases (ids `reed-*`), copied unchanged (`diff -rq` empty), and its index as
  `README_session2.md`. The 69 earlier cases are unchanged.
- **Agreement:** 70 of the 75 failed at first on one verifier check the interface never stated (the schema's
  own `version` against the registry; issue 6866); the other 5 stop on the destination rule before the schema is
  read, and agreed. That check was dropped (verifier version 5); then all 75 agree, and the 69 still do. No
  expected answer was changed.
- **Teeth** (`scripts/adhoc/run_benchmark_v2_cases_against_20261212.py`, with the dropped check removed from
  each earlier verifier): against 95a95f1ae, 7 of the 75 fail, each on a rule this round changed (6828 three
  times, 6806 twice, 6805, 6830); against c4d82da4b, 28 fail.
- **Coverage gaps** (recorded on issue 6809, not filled by the lead): `reed-long-integer` puts the long integer
  where no message names it, so it does not exercise 6832 (a lead test does); no case has a backslash in a
  manifest row (one has it on the command line) or a UTF-16 input.
- **Ambiguity:** the session marked `reed-row-scalar` ambiguous (does a non-mapping `files` element take part
  in the row accounting?). The interface now states the reading the case expects, which is the verifier's
  behaviour since issue 6790.

Rule decisions written into the interface before the session (5d59a470b): 6805 (an effective trap rule), 6806
(crossed specs checked where given), 6830 (scalars), 6828 (strict JSON), 6827 (a count failure stops nothing),
6829 (UTF-8), 6831 and 6807 (path spellings), 6804 (empty evidence on traps), 6832 (overlong values). Issue
6808 (code counts under structural errors) is still open. The verifier version is now 5.

Interface edits after the session, each describing what the verifier already does (no case or expected answer
changed):

- in 7b113f1d7: section 5, a non-mapping `files` element is one `E_MANIFEST_FORMAT` and takes no part in the
  row accounting (the reading `reed-row-scalar` expects; #6790), reworded after round 5 to say that any
  number of them give one (#6869); section 6, the schema's own
  `version` is not compared with the registry (#6866); section 8, `README_session2.md`;
- after the round-5 re-check (verifier unchanged since 7b113f1d7): section 1, a bundle's byte-order mark is
  kept as the chunker keeps it (#6869); section 2, the effective-rule counts for a rule of the wrong type and
  for `trap_spec: {}` (#6869); section 6, a decimal integer of more than 4,300 digits does not load (#6869),
  and a manifest that does not parse yields no row names (#6870);
- after the round-6 review of bb41c5ebb (verifier version 6, which changes behaviour on these inputs only;
  every case still agrees): section 1, the manifest row files are read (#6879) and Python 3.11 or later is
  required (#6874); section 6, the 4,300-digit bound holds whatever the interpreter's own limit (#6874), every
  `file` member counts as a row name (#6876), an absolute spelling under the workspace as given is matched
  (#6880), an empty option value is given (#6881), and `quotes_checked` counts every comparison (#6878);
- in the follow-up after PR 6781 merged (PR 6886; verifier version 7, which changes behaviour on these inputs
  only; every case still agrees): section 1, the Python requirement is stated as the capability the verifier
  checks (#6885, #6893); section 2, which items are trap and non-trap items (#6871) and which codes a
  structural error leaves unreported (#6808); section 4, the link rules for a chunk with no entry or an
  invalid entry (#6808, #6893); section 6, a pinned schema or chunk manifest that does not load, or a schema
  value the walker reads that does not have its type, is `E_AUTH_INCONSISTENT` at load (#6882, #6887, #6889,
  #6891, #6897, #6899; the rule is stated as narrower than what LinkML loads, #6898), a spelling that follows
  section 1's path rule is matched to the destination by file identity in its collapsed form too (#6834), and a
  spelling that does not follow it but reaches the destination is a stated limit (#6888).
