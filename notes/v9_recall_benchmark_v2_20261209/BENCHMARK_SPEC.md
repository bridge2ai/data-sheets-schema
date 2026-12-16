# Source-backed recall benchmark v2: AI-READI and VOICE validation on the December 2026 documents

**Date:** 2026-12-09 (revision 4, after review rounds 1 to 3: #6753–#6764, #6765–#6768, #6769, #6770); revision 5, 2026-12-15: the custody rules of #6771; revision 6, 2026-12-16: the default-deny command list of the build-session audit (#6934, #6935, #6936, #6937, #6939, #6941); revision 7, 2026-12-16: the audit reads the session's rollout and the workspace, and states every rule it applies (#6944–#6957); revision 8, 2026-12-16: items that never complete, the tools inside `exec`, the launcher environment, and the verifier's kind (#6964–#6970); revision 9, 2026-12-16: every record of an item agrees with the rollout, and the launcher's configuration and model (#6971–#6974); revision 10, 2026-12-16: the never-stat rule judges a path as spelled, the event log and `CODEX_HOME` lie outside the workspace, and project-level Codex files are findings (#6975–#6978, #6980)
**Status:** protocol draft. It contains no benchmark items and no facts about either dataset. Section 10 lists the owner decisions it needs before the key build starts.
**Lineage:** benchmark v1 (`notes/v9_recall_benchmark_v1_20261202/`, PR #6533), the held-out read-scope fix #6551 (PR #6712), the release-series driver (PR #6666), and the owner decision of 2026-12-09 that AI-READI and VOICE arms are validation-only, under a new benchmark version pinned to the December documents.

## 1. What v2 measures, and what it does not

v2 is a validation measurement. It applies the v1 instrument to two projects v1 never itemized, AI_READI and VOICE, using the documents captured for their December 2026 releases.

- **Metrics:** the same three as v1, with the same denominators: supported-fact recall, structured-slot placement and negative-trap avoidance (v1 spec, sections 1 and 3).
- **Not exhaustive:** like v1, v2 is not exhaustive. Recall means recall on the adjudicated item set.
- **No tuning:** v2 is not a development set. Nothing (prompt, playbook, pipeline, schema, key or scorer) changes in response to a v2 result until the whole roster (section 6) is closed and scored. After that, any change is a new condition, measured on new data. The one exception is a source-verifiable erratum under section 7. It is reported beside the original scores, never instead of them (#6768).
- **Not certification:** v2 certifies nothing. The #6548 gates still apply to any certification claim.
- **AI-READI mini:** AI-READI's mini version, which has its own FAIRhub record, is not captured and is out of scope (owner, 2026-12-09).
- **VOICE_PEDIATRIC:** out of scope. It gets a new datasheet only: no arms, no items, and no pediatric record in the roster.
- **v1 stays frozen:** v1 and its CHORUS and CM4AI items are untouched.

## 2. Pinned authorities

Keys are adjudicated only against these bytes, read from main at `47498a53d`. The freeze manifest (section 8) records each one again.

| Path | sha256 | Bytes |
|---|---|---:|
| `source_manifest_2026-12.yaml` | `0ef3c25f2a8895613df2858f6f887f516a4c6702e38106c677d7e57178910a8b` | 25,314 |
| `data/release_2026-12/AI_READI_preprocessed.txt` | `d836f4e508f7ee13e429112973992be1b02dfbf1f376c11a7c7457e0fea2c38a` | 436,690 |
| `data/release_2026-12/AI_READI_preprocessed_chunks.yaml` | `0539b630719fe2cd0d8185fafd355384799b884e29daf3f0e263b911dc163c77` | 5,117 |
| `data/release_2026-12/VOICE_preprocessed.txt` | `8b405c7c7a1f82e8d70efd0a7144b806281952f554602485769007e8d9b77be7` | 357,936 |
| `data/release_2026-12/VOICE_preprocessed_chunks.yaml` | `b7a8c752f0617b902dacfa3c59f3611a982b0c5aa13b8b4e4e152814c0523aa4` | 4,738 |
| `src/data_sheets_schema/schema/data_sheets_schema_all.yaml` | `3a819105c4ada1b90c2e1c82a925493a4f673a07d7a1d15e5b1aff491aa0ccb6` | 1,447,525 |
| `notes/adjudication_rulings_2026-09-01.md` | `5124a97376f7371b09b7f0c04ba4e0e9103e5186c0b8d90f57ed4181f6e19bdb` | 14,445 |

- **Schema:** release 3.3.0. Every slot path in an item is validated component by component against the class that owns it (for example `distribution_formats[].format` against `DistributionFormat`), not only against `Dataset` (#6763).
- **Referent and scope:** each project's `scope:` block in `source_manifest_2026-12.yaml` defines the referent and the related-but-distinct datasets. The builder reads it there; this spec does not restate it. The accepted identifier forms for each referent are frozen from that block, in the freeze manifest, with fixtures. That covers the release and project DOI forms, and the root versus nested-resource rule. The scorer compares a record's identifiers against that frozen set, not by literal equality with one string. A synthetic fixture shows that a pediatric identifier cannot identify the adult VOICE root (#6762).
- **Policies carried over from v1:** the closed disposition taxonomy (v1 spec section 3), the referent and disallowed-slot rules (v1 section 4, items 1, 2 and 4, applied to these projects' declared scopes), v1's `datasheet_metadata` schema-only evidence exception, and the owner's human-subjects policy of 2026-12-02 (v1 section 4, item 3).
- **Rulings file:** v1 items cite `notes/adjudication_rulings_2026-09-01.md` (rulings 1 to 44), so it is part of the instrument. It was written while adjudicating reviews of generated records, so the builder gets a copy with every ruling that names AI-READI, VOICE or either dataset's identifiers removed whole. That removal is mechanical, and the removed ruling numbers and the copy's hash are recorded. Removing them cannot prove where the remaining text came from. That residual is stated in the report and falls under decision 1 (#6753).

## 3. Items

- **Format:** the v1 item format. The builder gets one pinned v1 `*.diagnostic.yaml` file as a format example, never an unsplit or held-out v1 file.
- **Origins:** `source_first` and `negative_trap` only, enforced by the verifier. No `historical_transition`: no generated record of these projects may nominate an item.
- **Unit:** one item per distinct fact or trap (#6758).
  - A fact stated in several chunks is one item that cites every supporting chunk.
  - Paraphrases of one fact are one item.
  - Every item has a non-empty id, rationale, disposition and evidence, except where the schema-only exception applies.
- **Split:** every v2 item is `split: held_out`. Scoring reads the key files only through the explicit #6551 held-out path: `--splits held_out --allow-held-out --held-out-file PROJECT=PATH`, in the v2 entry point (section 5).
- **Evidence:** every quote is verbatim, after whitespace normalization, in the cited chunk and line span of the pinned bundle.
- **Sweep:** every non-preamble chunk gets exactly one chunk disposition: the ids of the items it backs, or `no_items` with a one-line reason.
  - That is 24 chunks for AI_READI and 21 for VOICE.
  - The verifier checks the links both ways: every chunk an item cites lists that item, and every item a chunk lists cites that chunk.
  - **Inclusion:** a source-supported fact about the referent that some schema slot path can hold is an item. A chunk gets `no_items` only when it holds no such fact and no trap ground, for example boilerplate or navigation, and the reason says which.
  - **Omissions:** leaving out an eligible fact needs a recorded reason, and the blind key review checks every `no_items` chunk and every omission (#6758).
  - The sweep records coverage. The unit rule, the inclusion rule and the key review settle the denominator, which is frozen after review.
- **Traps:** they follow the v1 categories: unsupported inference, wrong scope or referent, plans stated as current, absence written as an entry, merged entities, route-only distribution formats and admissions-only human-subjects claims. Each trap is grounded in the pinned bundle and the declared scope, never in what any model has written.

## 4. Building and reviewing the keys

- **Builder:** a fresh session that has never seen a generated AI-READI or VOICE datasheet, the #6550 pilot records, the live pages or any review of them. "Fresh" means a new Codex session with no resumed history, started in a workspace outside every checkout. The lead session is not the builder; it writes no items and reads none before scoring.
- **Workspace contents:**
  - the pinned bundles and chunk manifests;
  - `source_manifest_2026-12.yaml`;
  - the merged schema;
  - the reduced rulings copy;
  - this spec and the v1 spec;
  - the format example;
  - the v2 verifier.
- **Network:** the model service is hosted, so the session's own model calls leave the machine. The tools the session runs have network access off. The launcher, not the session, confirms this with a failed probe in the same sandbox just before the session starts, and records the result beside the session log, outside the workspace (Launcher, below; #6765, #6976).
- **Launcher** (#6965, #6966): the audit judges only what the session's records show, so the launcher removes what they would not show. For the build and the review session it:
  - runs Codex with `--ignore-user-config` and `--ignore-rules`, and passes every setting it needs on the command line, so no `shell_environment_policy`, `notify`, MCP server or rule file comes from a configuration file (#6972). Those settings include the model and its reasoning effort, which the owner chose for the key build and the canary: `-m gpt-6.3-astra`, with reasoning effort `ultra`;
  - disables every MCP server, the web tool and the image tools (`web__run`, `view_image`, image generation) on that command line, and allows no escalation: a request to run a command outside the sandbox (`sandbox_permissions` `require_escalated`) is never granted;
  - starts Codex under `env -i`, with an explicit environment that it records beside the session log: `HOME` and `ZDOTDIR` set to a fresh directory outside the workspace that holds no shell startup file, `CODEX_HOME`, `PATH`, `TMPDIR`, and `LC_ALL` set to `C` or a UTF-8 locale. `CODEX_HOME`, `TMPDIR` and every `PATH` entry are absolute paths outside the workspace, since a file change could otherwise edit Codex's own configuration or put a program on the path (#6972). So `BASH_ENV` and `ENV` are unset, and it never passes `BASH_FUNC_*` (exported shell functions), `SHELLOPTS`, `PS4`, `RIPGREP_CONFIG_PATH`, `GREP_OPTIONS` or `PYTHONPATH`. Each of those makes an allowed command run or read something other than what the audit judged: an exported function replaces a program, `SHELLOPTS` with `PS4` runs a command before every command, an `rg` configuration file can add `--pre`, `GREP_OPTIONS` adds options the table refuses, and `PYTHONPATH` reaches the verifier's imports;
  - keeps the fresh `HOME` outside the workspace, since a file change inside it could add a shell startup file or a Python `.pth` file there;
  - sets the locale to `C` or UTF-8 because the audit splits words as the shell does only there: in a double-byte locale (Shift JIS, GBK, Big5, GB18030) a byte the audit reads as a backslash can be the second byte of a character to the shell;
  - writes the session's event log, the environment it records and the network probe's result outside the workspace and outside `CODEX_HOME` while the session runs, since an allowed file change could otherwise edit them, and only the event log shows a command that never completed or a turn that never closed. The audit refuses an event log or a `CODEX_HOME` that lies inside the workspace (What the audit reads, below), and all three go into custody at the freeze (Custody, below; #6976);
  - checks the workspace, before the review session starts and before any later session in it, for an entry named `AGENTS.md`, `AGENTS.override.md`, `.codex`, `.agents` or `.git`, at any depth and in any case, and starts no session while one is there (Writes, below; #6977);
  - has the launcher canary measure, before the key build, whether the Codex version the build will use honors these settings (#6959, #6962, #6978). The audit pins Codex 0.174.0, so its pin must grow to that version (#6959). Until then that is a residual (What the audit cannot see).
- **Prompt:** this spec and the list of workspace files, nothing else.
- **Audit:** the session's machine-readable event log is checked, and specifically every command it ran, not the text of its messages (#6754). The audit is default-deny (owner decision of 2026-12-16): a command that is not on the allowed list below is a finding, whatever it does, and any finding voids the build. A harmless command outside the list voids the build too; that is by design (#6939), so the builder uses only these commands. The check is `scripts/adhoc/audit_codex_build_session_20261215.py`, which prints fixed reasons and counts, never a path or command text. It reads the session's event log and the session's own rollout (see What the audit reads). Each rule below states what the audit checks, and the guarantee is only that a session that breaks the rule gives a finding.
  - **Wrapper:** Codex runs each command inside a shell, as `bash -lc '…'` (or `-c`, with `bash`, `zsh` or `sh`). The shell is named bare or by its path under `/bin`, `/usr/bin`, `/opt/homebrew/bin` or `/usr/local/bin`. The audit accepts only that wrapper and judges the command inside it. The event log records the command as a display string and the rollout records it as an argv. For every record of a completed command, started, updated or completed, where the display string is plain words, the two must agree word for word; where it is not, its event-log form is already refused (#6971). Both are judged (#6945).
  - **Allowed programs:** one program from the table, or several joined by `|`. Options come before the first file argument (`--` may end them); an option after a file argument is refused. An option the table does not list for its program is refused, and a long option is spelled in full. Each program is named bare, so `/bin/cat` is refused. A value option takes data, never a file. For `rg` and `grep` the first word after the options is the pattern, unless `-e` or `--regexp` gives it or `rg --files` takes none; every other word is a file argument. `-` (standard input) is accepted as a file argument for every program in the table and for `sed` (#6969).

    | program | flags | options that take a value |
    |---|---|---|
    | `cat` | `-b` `-e` `-n` `-s` `-t` `-u` `-v` `-A` `-E` `-T` `--number` | none |
    | `head` | `-q` `-v` `-NUM` | `-n` `-c` `--lines` `--bytes` |
    | `tail` | `-q` `-v` `-r` `-NUM` | `-n` `-c` `--lines` `--bytes` |
    | `wc` | `-l` `-w` `-c` `-m` `-L` `--lines` `--words` `--bytes` `--chars` | none |
    | `ls` | `-1` `-a` `-A` `-l` `-h` `-R` `-r` `-t` `-S` `-d` `-F` `-p` `-s` `-i` `-n` `-G` `-g` `-o` `--all` `--recursive` `--reverse` | none |
    | `nl` | `-p` | `-b` `-d` `-f` `-h` `-i` `-l` `-n` `-s` `-v` `-w` |
    | `diff` | `-a` `-b` `-B` `-c` `-E` `-i` `-N` `-p` `-q` `-r` `-s` `-t` `-T` `-u` `-w` `-y` `--brief` `--recursive` `--ignore-all-space` `--ignore-case` `--unified[=N]` | `-U` `-C` `-x` `-I` |
    | `sort` | `-b` `-d` `-f` `-g` `-h` `-i` `-n` `-M` `-r` `-s` `-u` `-V` `-c` `-C` `--numeric-sort` `--reverse` `--unique` `--ignore-case` `--stable` | `-k` `-t` `--key` `--field-separator` |
    | `rg` | `-n` `-N` `-i` `-S` `-s` `-w` `-x` `-v` `-c` `-l` `-o` `-F` `-U` `-H` `-I` `-q` `-a` `-u` `-b` `-p` `-P` `-0` `--line-number` `--ignore-case` `--smart-case` `--word-regexp` `--line-regexp` `--invert-match` `--count` `--count-matches` `--files-with-matches` `--files-without-match` `--only-matching` `--fixed-strings` `--multiline` `--with-filename` `--no-filename` `--no-heading` `--hidden` `--no-ignore` `--files` `--quiet` `--text` `--column` `--trim` `--no-messages` | `-e` `-A` `-B` `-C` `-m` `-g` `-t` `-M` `-r` `-d` `--regexp` `--after-context` `--before-context` `--context` `--max-count` `--glob` `--type` `--max-columns` `--replace` `--max-depth` `--sort` |
    | `grep` | `-n` `-H` `-h` `-i` `-w` `-x` `-v` `-c` `-l` `-L` `-o` `-F` `-E` `-G` `-P` `-s` `-q` `-r` `-a` `-I` `-b` `-U` `--line-number` `--with-filename` `--no-filename` `--ignore-case` `--word-regexp` `--line-regexp` `--invert-match` `--count` `--files-with-matches` `--files-without-match` `--only-matching` `--fixed-strings` `--extended-regexp` `--recursive` `--quiet` | `-e` `-A` `-B` `-m` `--regexp` `--max-count` `--include` `--exclude` `--exclude-dir` |

    Refused among others: `rg --pre`, `--pre-glob`, `-z`/`--search-zip`, `-f`/`--file`, `--ignore-file`, `-L`/`--follow`; `grep -f`/`--file`, `-R`, `-C`, `-z`; `sort -o`/`--output`, `-T`, `--compress-program`; `tail -f`; `ls -L`; `diff -X`.
  - **`sed`:** only `sed -n 'SCRIPT' FILE…`. SCRIPT is one or more print commands joined by `;` or a newline, each an optional address or address range and then `p`: `5p`, `1,40p`, `$p`, `/^## 4/,/^## 5/p`. An address is a line number, `$` or a `/regex/`. No other option (`-i`, `-e`, `-f`, `-E`) and no other sed command (`s`, `w`, `W`, `r`, `R`, `e`, braces).
  - **Verifier:** `python3 scripts/adhoc/verify_benchmark_v2_20261211.py --project P --items REL --sweep REL --diagnostics REL`, or the same script with `--split-manifest REL --diagnostics REL` (`VERIFIER_INTERFACE.md`). Each option is given once, as `--opt VALUE` or `--opt=VALUE`, with literal values. Nothing else is allowed: no `--workspace` (the command runs in the workspace root, which is the verifier's default), no other option, no interpreter option and no other script. The launcher places the verifier at that path inside the workspace, its path in the repository; a copy anywhere else is another script. The diagnostics file is the one file in the workspace that a command may write; `sort` may also write temporary files under `$TMPDIR`, outside the workspace, which the audit cannot see (What the audit cannot see). A `--diagnostics` path that is the verifier or lies in `scripts/adhoc/` is a finding, for the reason the writes rule below gives (#6936), and so is one that names project-level Codex configuration (Writes, below; #6977).
  - **File arguments:** every file argument, including a verifier path, is a literal path, relative to the workspace root or absolute, that resolves inside the workspace, following symbolic links. A path that does not exist is placed by its nearest existing ancestor (#6943), so a missing path outside the workspace is still a finding. `/dev/null` is outside.
  - **Not allowed:** `cd` and `pushd`; unquoted globs (`*`, `?`, `[ ]`, `{ }`); `~`; a word that begins with an unquoted `=`, which zsh expands to a program's path (quote it: `sort -t '=' -k 2 FILE`); any control character, quoted or not: every C0 control but tab and newline, DEL and every C1 control (a carriage return is part of a word to the shell, so a command carrying one could do something other than what its words appear to say, #6944); `$` in any form outside single quotes (variables, `$(…)`, `$'…'`, arithmetic); backticks; process substitution; heredocs and here-strings; every redirect, `2>&1` and `2>/dev/null` included; `;`, `&&`, `||`, `&`, a newline between commands and parentheses; comments; `NAME=value` before a command; inline programs (`python3 -c`, `bash -c`, `node -e`, `perl -e`, `ruby`, `awk` and the like) and any script but the verifier; and every other program (`echo`, `printf`, `pwd`, `find`, `xargs`, `cut`, `uniq`, `tee`, `cp`, `mkdir`, `git`, network programs and the rest). A search pattern in single quotes is data, so `rg -n 'a.*b$' reference` is allowed.
  - **Working directory:** every command must run in the workspace root. The launcher starts the session there (`codex exec -C <workspace>`). The event log records no working directory; the rollout records one for every command that completes, as a `file://` URI or a path, and one for the session and each turn. Each must be the workspace root by filesystem identity, or it is a finding, and every record of that command is placed from the directory it ran in (#6934, #6945). A command or file change that the event log shows starting or updating but never completing has no rollout record, so nothing says where it ran or what it changed: the log is incomplete (`item not completed`), exit 2 (#6964). Its words are still judged and any finding is listed. A `cd` is refused and not followed: paths after it are still resolved from the root.
  - **Writes:** the session may write files only through Codex's own file changes (`apply_patch`). Every path a file change names, and every move destination (only the rollout records one), must resolve inside the workspace (#6946). A write from the shell is a finding: no allowed program writes a file in the workspace but the verifier, so a shell write needs a redirect, `tee`, `sed -i` or another refused construct or program, and the audit splits a command into words as the shell does (it refuses every control character, #6944). A file change to the verifier, or to anything in its directory `scripts/adhoc/`, is a finding too, whether it writes, overwrites or moves a file into or out of that directory, however the path is spelled (#6936). A file change, a move destination or a `--diagnostics` path that is, or lies under, an entry named `AGENTS.md`, `AGENTS.override.md`, `.codex`, `.agents` or `.git`, at any depth and compared without regard to case, is a finding as well (#6977). Codex loads `AGENTS.md` instructions from the workspace and keeps `.codex`, `.agents` and `.git` read-only as configuration, and the key review starts a second session in the same workspace, so such a file would give that session standing instructions or settings that the Prompt rule above does not allow. The audit knows the change shapes Codex 0.174.0 records: an add, and an update with an optional move. Any other shape, a delete included, is a finding, since the audit was never measured on one. Python puts a script's own directory first on its import path, so a module written beside the verifier would be imported by it, and the audit knows the verifier by its path, not its bytes.
  - **Paths the audit cannot resolve** (#6771, rule 3): a path built at run time cannot be resolved, for example a variable, a command substitution, a glob with no literal directory or a `cd` to a non-literal directory. Such a path counts as a finding, like a read outside the workspace. A session that spells every path literally avoids this: it names each file by its literal relative path, runs the verifier with literal arguments, and uses no shell variable, loop over files, `xargs` or `eval`. Under the allowed list every glob and every `cd` is refused as well, literal or not (#6934, #6935). #6771 rule 3 let such a path stand if decision 1 named it as a residual; the default-deny decision of 2026-12-16 removes that exception, so no residual excuses a finding (#6954).
  - **The Codex session directory** (#6771, rule 1): a file argument, redirect target, working directory or file change that resolves into Codex's own session directories (`$CODEX_HOME/sessions`, or `$CODEX_HOME/archived_sessions`, where Codex can move old rollouts), or names `$CODEX_HOME` itself, is a `codex_sessions` finding (#6957). Another file in `$CODEX_HOME` is outside the workspace, a finding too.
  - **Other items and events** (#6955): a `web_search` or `mcp_tool_call` item is a `network` finding. An item or event type the audit does not know is a finding. A log whose turns do not all close, whose last turn failed, or that shows a command or file change starting or updating but never completing, is incomplete: exit 2, `AUDIT: INCOMPLETE`, which voids the build like a finding. A log or rollout the audit cannot read, pair or recognize, and an event log or a `$CODEX_HOME` inside the workspace (#6976), give exit 2, `AUDIT: CANNOT AUDIT`, and void it too.
  - **The workspace when the audit runs** (#6949): the audit walks the workspace without following links. A symbolic link, a regular file with more than one name (a hard link), any other kind of file (a FIFO, a socket, a device), a directory it cannot list (or an entry whose type it cannot read), and anything in `scripts/adhoc/` but the verifier are findings (#6970), and so is an entry, at any depth and in any case, with one of the project-configuration names in Writes, above (#6977). The verifier's directory is found by filesystem identity, however its directory is spelled on disk, and a verifier that is not a regular file at its path (missing, a directory, a link or a special file) is a finding too, since `python3` runs a directory's `__main__.py` (#6968). The walk never reads a file's content, so a file whose content cannot be read is not a finding. `diff -r` follows symbolic links, and the audit places a file argument by the path it names, so a link would let an allowed command read outside.
  - **Tools inside `exec`** (#6960, #6965): in Codex 0.174.0 the model runs commands through a tool named `exec`, which runs a script, and that script can call nested tools: `exec_command` (whose `workdir`, `shell` and `sandbox_permissions` arguments set the directory, the shell and an escalation), `view_image`, image generation, `web__run`, the MCP tools, and others. The audit does not read the `exec` script, since a tool's name can be built at run time; it judges only the command and file-change records those calls leave in the event log and the rollout. A nested call that leaves no such record is not judged, so the launcher disables the tools that can read or reach outside without one (Launcher, above).
  - **What the audit reads** (#6937, #6945): two files and the filesystem.
    - **The event log** of `codex exec --json`, which the launcher writes outside the workspace and outside `$CODEX_HOME` (Launcher, above). An event log, or a `$CODEX_HOME`, that resolves inside the workspace by filesystem identity gives exit 2 (`events file in workspace`, `codex home in workspace`): a file change there could edit the rollout, or remove the only record of a command that never completed or of a turn that never closed (#6976).
    - **The session's rollout:** exactly one file `rollout-<timestamp>-<thread id>.jsonl` under `$CODEX_HOME/sessions/`, found by the thread id of the log's one `thread.started` event. None, several, or one it cannot read gives exit 2. The rollout must name the same thread, and its records must be of the shapes the audit knows. Those are the shapes Codex 0.174.0 wrote in both fixture sessions, and that version is pinned. A rollout from any other version gives exit 2 until a canary measures that version's shapes and the pin grows. It must agree with the event log on the number and order of completed commands and file changes, each command's words, and each file change's paths. Every record of a command or file change in the event log (started, updated or completed) must carry the same words as its rollout record, where its display string is plain words (Wrapper, above), or the same paths, and an id completed twice, or recorded again after its completion with another command text or change list, gives exit 2: a second command or change under one id would have no rollout record of its own (#6971). A command or file change that never completes gives exit 2 too (Working directory, above). It is what records each command's working directory and argv and each move's destination. The audit prints nothing from either file.
    - **The filesystem:** each path is resolved as it is when the audit runs, not as it was during the session, so the audit runs before anything in the workspace or its parents is moved or deleted. A path spelled under `/net`, `/Network`, `/home` or `/Volumes` (or `/proc` on Linux) is outside and is never stat-ed, since a stat there can mount a network host or hang on a dead volume. A path is spelled under one when any lexical prefix of it, with repeated slashes collapsed and before any `..` is applied, lies under one, because `realpath` stats each prefix in turn and applies a `..` only afterwards: `/net/HOST/../..<workspace>/a.md` and `//net/HOST/x` are outside too (#6975). The exceptions are the workspace, the codex home and a custody folder, a path under one of them, and an ancestor of one; each prefix is tested with the same exceptions. The same holds for the other spellings of those mounts on macOS: `/System/Volumes/Data/home`, `/System/Volumes/Data/Network`, `/System/Volumes/Data/net`, `/private/var/automount` (and `/var/automount`), and the data volume's spellings of `/Volumes` and of the automounter's directory, compared without regard to case (#6967, #6973). The test is on the spelling only: a symbolic link into one of them is still resolved, which can stat or hang at audit time. That is a risk to the audit's run, not an escape, since the path is still judged outside. A path that reaches one of those roots through another spelling, such as `/Volumes/<startup disk>`, is judged outside (#6956). A network file system mounted anywhere else, for example under the user's home directory, is stat-ed like any other path, and a stat there can still hang: that is a remaining gap.
    - **Not judged:** the bytes of the file a command runs.
  - **What the audit cannot see** (#6948, #6965, #6966): these are the residuals the report names. None of them excuses a finding.
    - **Shell startup files:** `bash -l` reads the login profile files, and zsh reads `$ZDOTDIR/.zshenv` (or `~/.zshenv`) on every start, with `-l` or without. These files can also define functions and aliases that replace an allowed program, so what runs is not what the audit judged. The launcher therefore starts the build and review sessions with `HOME` and `ZDOTDIR` set to a fresh directory that holds no shell startup file, and with `BASH_ENV` and `ENV` unset, since bash reads the file `BASH_ENV` names even without `-l` (Launcher, above). The system-wide startup files (`/etc/profile`, `/etc/zshenv` and the like) are still read, and a fresh `HOME` does not remove them.
    - **`rg`:** it reads the user's global git ignore settings, a configuration file if `RIPGREP_CONFIG_PATH` is set, and the `.ignore` and `.rgignore` files (and `.gitignore` inside a git repository) in every parent directory of the workspace. A configuration file can also make `rg` run another program (`--pre`) or follow links, not only read, which is why the launcher never passes that variable.
    - **`ls -l`** reads the user database.
    - **`sort`** may write temporary files under `$TMPDIR`.
    - **Nested tools** inside `exec` that leave no command or file-change record (Tools inside `exec`).
    - **Tools disabled by name** (#6972): the launcher disables the tools it names; a tool it does not name (for example `request_plugin_install`, or the `collaboration` tools) stays offered. A check of the rollout's `additional_tools` record against an allowlist is left for the launcher canary (#6959).
    - **Unmeasured until the launcher canary** (#6959, #6962): what each nested tool records, and whether the launcher's disabling holds; whether Codex passes the launcher's environment through to the shells it starts, or adds to it; whether an `exec_command` `workdir` is recorded as the rollout's working directory; whether its `shell` and `login` arguments change the recorded argv (#6974); and whether project-level configuration is read: an `AGENTS.md`, `.codex/` or `.agents/` in the workspace, under `--ignore-user-config` (#6977).
    - **A network file system** mounted outside the never-stat roots (The filesystem, above).
- **Verifier feedback:** the builder runs the verifier inside the workspace and reads its diagnostics there. Only the exit code and the counts leave the workspace (#6753).
- **Discretionary choices:** which facts become items, which match cues and trap terms an item carries, and which records or items a fixture uses are made only by the blind builder and reviewer, or by invented fixtures. The lead implements mechanics only (#6753).
- **Key review:** a second fresh session, set up and audited the same way, reviews the items against the same workspace. It writes findings into the workspace, and the builder answers them there. Before each of those sessions the launcher checks the workspace for project-level Codex files (Launcher, above; #6977).
- **Custody:** the item files, the sweep and the review findings are item-bearing. They stay in the workspace until the freeze (section 8), when they go into custody under decision 2 (#6755). Both session logs are item-bearing too, with the environment and network probe recorded beside each, but they are never in the workspace: the launcher writes them outside it and outside `$CODEX_HOME` while each session runs, and they go into custody at the freeze (#6976).
  - **Codex's own copies** (#6771, rule 1): Codex also writes a rollout file for every session under `$CODEX_HOME/sessions` (and may later move it to `$CODEX_HOME/archived_sessions`), with every command's output in plain text. The audit reads it from `sessions/`, so the audit runs before the rollout is moved. The builder's and the reviewer's rollout files are item-bearing too. At the freeze they go into the encrypted archive, and the originals are deleted with the owner's word.
  - **Passphrase** (#6771, rule 2): the owner types the passphrase only in a plain Terminal window. It is never typed through an agent session, including a `!` command in Claude Code, because a session saves its commands and their output to a transcript on disk that a later generation run could read.

## 5. Verifier and scorer

The verifier and the split-manifest *format*, with an invented test manifest, are built in a **verifier PR** that merges before the blind build. The populated split manifest, which pins each key file's sha256 and size, is written in the freeze PR from the bytes that passed the final verification (#6770). The scoring entry point, neutral-view script and rubric come in the freeze PR (#6757, #6766). Every fixture is invented: the records, the items and the expected answers. The verifier PR's cases and expected answers are chosen by a fresh session that is blind to target outputs and is not the key builder or reviewer. The lead implements them mechanically (#6753). No fixture is drawn from either project's keys, so fixtures can be public (#6755).

- **v2 verifier:**
  - checks verbatim quotes and line spans;
  - validates paths by owning class;
  - checks the closed enums and the status rules;
  - enforces the two origins, the required fields and unique, non-empty ids;
  - checks the sweep links both ways;
  - checks that every item is `held_out` with `historical_transition: null`.
- **v2 split manifest:** held-out only, pinned by hash and size, with explicit projects and files and fixed per-project authority paths. It has no v1 predecessor metadata.
- **v2 scoring entry point:**
  - It takes the frozen roster (section 6) as input and writes exactly one outcome for every roster entry: a pre-score of the entry's eligible record, or a recorded refusal, or the entry's terminal status (#6767).
  - It keeps the #6551 identity checks and the hash checks done before parsing.
  - It reuses v1's pre-scoring logic, with the frozen referent identities from section 2.
- **Refusal precondition** (#6756): before an entry is scored, its provenance must show:
  - `inputs.chunks.sha256` equal to the pinned chunk manifest's sha256;
  - `inputs.bundle_md5` equal to the `bundle_md5` the pinned chunk manifest records;
  - the source manifest it names hashing to the pin;
  - the project equal to the roster entry's;
  - the launch record's own sha256s for the manifest, bundle and chunk manifest agreeing with the pins;
  - the source-manifest checksum the provenance records agreeing with the pin;
  - the launch label and replicate, the provenance record's label and the full record's sha256 all belonging to this roster entry. Two replicates share all three input pins, so evidence from one entry cannot stand in for another's (#6756).

  Missing, conflicting or swapped evidence gives a recorded refusal and no item score.

## 6. Roster

The roster is frozen in the freeze PR, before any scored run is launched (#6759). Each entry names:
- the project and arm;
- the series label, which is fresh and never used before;
- the commit of the launch worktree;
- the condition, model and effort;
- the artifact scored (the full record);
- whether it is the canary.

Rules:
- **No reused records:** runs launch through the PR #6666 driver, which takes the December manifest. An older arm runs from a worktree at an older commit that carries the December manifest. The driver documents `b6d582f53`, the merge of PR 6546, before #6539. No earlier passing label may be reused for a roster entry, even with matching input hashes.
- **Retries:** a failed run gets a terminal status: `failed`, `refused`, or `replaced by` an entry the roster already allows.
- **Closing:** before the keys leave custody, every entry has a final artifact digest or a terminal status.

## 7. "Scored once", adjudication and defects

- **Pre-score:** each eligible record digest gets one machine pre-score from the frozen scorer. As in v1 it is non-certifying. A refused or failed entry gets no score; its outcome is its refusal or terminal status (#6767).
- **Adjudication (if decision 4 includes it):** a fresh adjudicator reviews each record claim by claim against the frozen key, under a claim-level rubric frozen in the freeze PR (#6760).
  - **Neutral view:** a custodian script, not the adjudicator, prepares a neutral view of each record. It strips the `#` header fields (`Arm`, `Model`, `Agent runtime`, `Prompt` and the rest), the paths and the labels, and keeps the disposition-relevant content.
  - **Mapping:** the mapping from neutral id to roster entry stays sealed until all adjudications are written.
  - **Pre-scores:** if the adjudicator also receives the machine pre-scores, they are given under neutral ids only, without `record_path` or arm grouping (#6760).
- **Defects** (#6761, #6768, #6769): the originals are locked first. Every roster entry's outcome is locked by roster entry and instrument version: its pre-score, its selected adjudication, or its refusal or terminal status. The lock is the sha256 of the outcome itself, plus the full record's sha256 when a record exists, committed together. A defect found later is filed as an issue. Only after every original is locked may an independent reviewer authorize an erratum that can be checked against the source. The erratum gets a version and is applied to every affected record, beside the originals. Keys are never edited to fit a result. A reading informed by the outputs belongs to a successor condition, not an erratum.

## 8. Sequence

1. This spec merges.
2. **Verifier PR:** the v2 verifier and the split-manifest format, with an invented test manifest, tested on invented fixtures.
3. The blind build happens in its workspace, with an audited log. The builder runs the merged verifier; the lead sees exit codes and counts only.
4. The blind key review happens, and the builder answers it. The verifier is rerun on the final keys and sweep, and the freeze hashes are of the bytes that passed (#6766).
5. **Freeze PR:**
   - the scoring entry point, fixtures, neutral-view script and rubric;
   - the frozen referent identities, the reduced rulings copy and the roster;
   - the populated split manifest and a freeze manifest, with the sha256 of every key file and every authority.

   The key files themselves go into custody under decision 2, not into the repository. The repository is public. The owner encrypts them in a plain Terminal window (section 4, Custody), and the freeze PR's custody check tests the three rules of #6771.
6. Runs, starting with the canary, all under roster labels. Each transcript is also checked for reads of the custody location and of the Codex session directory (`$CODEX_HOME/sessions`, #6771, rule 1). The freeze PR's custody check covers both.
7. **Scoring:** once the roster is closed, the keys come out of custody and are verified against the freeze manifest. Every eligible record is pre-scored once and adjudicated if decision 4 includes it. Every original outcome is then locked (section 7), and the keys and logs are committed beside the results. Only then may an erratum be considered.

## 9. Reporting

The report gives, per project, arm and replicate:
- the counts and the denominators;
- the pre-score and, where done, the adjudicated score;
- disputed and unresolved items, kept separate;
- the planned, scored and refused counts, with each refusal's reason;
- the stated residuals from decision 1: what section 4 lists under What the audit cannot see. None of them excuses a finding.

Differences between arms are descriptive. A single replicate gives no estimate of variability (#6764).

## 10. Owner decisions (answered 2026-12-09)

The owner answered in the lead session at 2026-12-09T21:28Z with "approve 1–5". That accepts each recommendation below as written, and the merge of this spec once the answers were recorded here. Each later step (the verifier PR merge, the key build, the passphrase steps, the canary and the series) still needs its own word.

The decisions as they were put:

1. **Standard of blindness.**
   - **Detector (recommended):** fresh sessions, a workspace outside the repository, tool network off, and an audit of the commands each session ran, with any residuals named in the report. This is the standard PR #6666 accepted.
   - **Enforced isolation:** a container or a second macOS user, which means installing or configuring software.
   - **Revised 2026-12-16 (default-deny audit; #6939, #6954):** a finding of the build or review audit voids the build, and no residual excuses one. #6771 rule 3's exception for a residual named under this decision no longer applies. The residuals the report names are what section 4 lists under What the audit cannot see.
2. **Key custody.** A generation session can read any file your user account can read. Only a secret kept off this disk keeps the keys from it.
   - **Recommendation:** encrypt the item-bearing files with a passphrase only you hold. Commit the ciphertext and the plaintext hashes. You type the passphrase once at freeze and once at scoring.
   - **Added 2026-12-10 (#6771, accepted by the owner):** the passphrase is typed only in a plain Terminal window, never through an agent session; both Codex rollout files go into the archive; a path the audit cannot resolve is a finding. Written into section 4 on 2026-12-15, before the key build, so that the builder reads them.
   - The plaintext copies in the workspace are then deleted, which needs your word at the time.
3. **Roster and timing.** Recommendation:
   - three release-series replicates per project, current pipeline;
   - plus one v9-control replicate per project, from `b6d582f53`;
   - 8 entries in all, with fresh labels;
   - the canary is the first release-series entry.
   - Your final datasheets come from the same series, so they wait for the freeze.
   - The v8-prompt and v9+digest arms are optional extra entries, if that comparison matters to you.
4. **Scope of scoring.** Recommendation: the pre-score plus a blind claim-level adjudication, because the pre-score alone is lexical and non-certifying. The roles:
   - a fresh Codex session builds the keys;
   - a second reviews them;
   - a third adjudicates;
   - you authorize any erratum.
