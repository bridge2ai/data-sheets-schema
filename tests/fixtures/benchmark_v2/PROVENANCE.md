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
