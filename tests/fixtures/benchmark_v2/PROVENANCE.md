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
