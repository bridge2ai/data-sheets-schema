#!/bin/bash
# run_release_series_terms_20261202.sh
# Purpose: run one replicate of a release series of D4D generations (d4d-full-core playbook),
#   one project after another, each in a fresh headless Claude Code session on one of the
#   owner's two subscription accounts, then run the completion gates and record what was observed.
#   Issue 6512 successor: require an explicit term policy/profile, retain the pinned
#   manifest and indices beside the launch specs, preflight before every provider launch,
#   and require a fresh version-1 term receipt before GATES: PASS. No historical script,
#   specification, record or receipt is rewritten. Creating this helper is not permission
#   to launch a provider; the owner must separately authorize the canary and series.
#   Successor of run_agentic_fanout_20261122.sh, which is kept (edited 2026-11-27) as the record of
#   series 2026-11-22b. Differences, each for a defect that series had:
#     - the instruction is rendered with the complete recorder line, so the session's
#       record carries the launcher's specification, the instruction, the asserted effort,
#       the receipt expectation and the prompt files without the session adding them (#6320);
#     - the launcher exports D4D_RENDER_SPEC and D4D_LAUNCH_INSTRUCTION, which that line
#       reads, so the session never has to reproduce the specification;
#     - toolchain locations are rendered relative to the worktree, so neither the datasheet
#       header nor the commands carry the operator's path (#6314);
#     - the model is stated in the rendering specification, not by editing the shared
#       configuration on a branch (#6311, #6312);
#     - two more gates: the render gate must read "match", and no file the run wrote may
#       contain an absolute home-directory path, apart from repo.resource_root (#1550);
#     - the gate file reports how many times the session ran the recorder (the complete
#       line is refused once if the session appends no --phase).
#   Nothing here chooses the series, the model or the effort: all three are arguments.
# Inputs: <worktree> <series> <model> <effort> <replicate number>
#         <profile> <relative policy JSON path> <policy SHA256> <project> [<project> ...]
#   The policy and all its referenced indices must be local, inside the worktree.
#   The explicit profile replaces ambient profile selection for prompt rendering.
#   Retain/copy .temp/launch/term-authority/<series>/ and the .render_spec.json files
#   at their identical relative paths when assembling a data tree. The assembled
#   successor refuses missing authority; it never substitutes a historical v0 check.
#   <series>  a label prefix not used before, e.g. 2026-11-25a
#   <model>   the model id passed to `claude --model` and stated in the instruction
#   <effort>  the level passed to `claude --effort` and asserted in the record
#   The worktree must be a checkout of this repository with its own .venv (poetry install),
#   and this script must be started with that worktree as the working directory's root.
#   Environment: the account, one of three ways (required): D4D_SERIES_CONFIG_DIR and D4D_SERIES_OAUTH_TOKEN (the Claude Code
#   configuration directory and the login token of the account to run on), either or both, or D4D_SERIES_DEFAULT_LOGIN=1
#   for that directory's own login (give it per invocation, not exported for good); a canary and its series use the same. Optional: D4D_SERIES_CONDITION (default generic_v9), D4D_SERIES_METHOD
#   (default claudecode_release), D4D_SERIES_RUNTIME (default "Claude Code (release)"): a
#   release series is filed under its own method directory and runtime string, apart from
#   the agentic arm and the direct arm (#6324). D4D_SERIES_CONTINUE_AFTER_GATE_FAIL=1 lets
#   the replicate go on to the next project after a project's gates read FAIL; without it
#   (the default) a gate FAIL stops the replicate (exit 3), see below.
# Outputs (all under <worktree>):
#   data/d4d_concatenated/<method>{,_core}/<label>/<PROJECT>_*   the records
#   .temp/launch/<PROJECT>_<label>.md            the rendered launch instruction
#   .temp/launch/<PROJECT>_<label>.launch.txt    what was launched, with hashes
#   .temp/launch/transcripts/<label>/<PROJECT>.stream.jsonl   the session's stream-json
#   .temp/launch/gates/<PROJECT>_<label>.txt     gate results, ending "GATES: PASS" or FAIL
#   .temp/launch/<PROJECT>_<label>.term_preflight.json       authority readiness
#   .temp/launch/gates/<PROJECT>_<label>.term_conformance.json  final term receipt
#   .temp/launch/term-authority/<series>/        retained exact manifest/index bytes
#   stdout: one line per event, "<UTC> <rep> <project> <event>"
# Stops the replicate (exit 3) when a session fails outright, so a credential or rate-limit
#   failure is not repeated on every remaining project, and when a project's gates read
#   "GATES: FAIL", so a systematic defect (a render gate reading mismatch on every record,
#   the path gate firing on every record) is not paid for on every remaining project,
#   unless D4D_SERIES_CONTINUE_AFTER_GATE_FAIL=1 (review 2 of PR #6325, SF2). Also stops a
#   project before launch when the render warns that the method and runtime disagree (MN4).
# The gate file also reports, without changing PASS/FAIL, what the session's system/init
#   event says about its launch environment: permission mode, API key source, auto-memory
#   paths, and the skills, agents, slash commands and plugins it listed (SF1, recording only).
# Canary first: run one project of one replicate through this script and require
#   "GATES: PASS" with no re-record before starting any other run.
# Serves: issue 6512, preserving prior release gates. Date: 2026-12-02.
set -u
W=${1:?worktree}; SERIES=${2:?series}; MODEL=${3:?model}; EFFORT=${4:?effort}; REP=${5:?replicate number}
TERM_PROFILE=${6:?explicit profile}; INPUT_POLICY=${7:?relative term policy}; TERM_SHA=${8:?policy SHA256}; shift 8
[ $# -ge 1 ] || { echo "no projects given" >&2; exit 2; }
CONDITION=${D4D_SERIES_CONDITION:-generic_v9}
METHOD=${D4D_SERIES_METHOD:-claudecode_release}
RUNTIME=${D4D_SERIES_RUNTIME:-Claude Code (release)}
# The account is not chosen in this file (edited 2026-11-27): the caller's environment gives the configuration directory, the token where the login is one, or both, or says that the default login is meant.
ACCOUNT_DIR=${D4D_SERIES_CONFIG_DIR:-}
ACCOUNT_TOKEN=${D4D_SERIES_OAUTH_TOKEN:-}
[ -z "${D4D_SERIES_ACCOUNT:-}" ] || { echo "STOP: D4D_SERIES_ACCOUNT is no longer read; set D4D_SERIES_CONFIG_DIR, D4D_SERIES_OAUTH_TOKEN or both, or D4D_SERIES_DEFAULT_LOGIN=1 for the login of the default configuration directory" >&2; exit 2; }
[ -n "$ACCOUNT_DIR$ACCOUNT_TOKEN" ] || [ "${D4D_SERIES_DEFAULT_LOGIN:-}" = 1 ] || { echo "STOP: no account chosen: set D4D_SERIES_CONFIG_DIR, D4D_SERIES_OAUTH_TOKEN or both, or D4D_SERIES_DEFAULT_LOGIN=1 for the login of the default configuration directory" >&2; exit 2; }; [ "${D4D_SERIES_DEFAULT_LOGIN:-}" != 1 ] || [ -z "$ACCOUNT_DIR$ACCOUNT_TOKEN" ] || { echo "STOP: D4D_SERIES_DEFAULT_LOGIN=1 contradicts a configuration directory or a token; give one or the other" >&2; exit 2; }
case "$ACCOUNT_DIR" in ""|/*) ;; *) echo "STOP: D4D_SERIES_CONFIG_DIR must be an absolute path" >&2; exit 2 ;; esac
[ -z "$ACCOUNT_DIR" ] || [ -d "$ACCOUNT_DIR" ] || { echo "STOP: D4D_SERIES_CONFIG_DIR is not a directory" >&2; exit 2; }
case "$SERIES$MODEL$EFFORT$REP$CONDITION$METHOD$TERM_PROFILE" in *[!A-Za-z0-9._-]*) echo "series, model, effort, replicate, condition, method and profile take plain tokens" >&2; exit 2;; esac
for P in "$@"; do
  case "$P" in ""|.|..|*[!A-Za-z0-9._-]*) echo "projects take nonempty plain tokens" >&2; exit 2;; esac
done
case "$RUNTIME" in *[!A-Za-z0-9\ \(\)._-]*) echo "the runtime takes letters, digits, spaces and parentheses" >&2; exit 2;; esac
LABEL="${SERIES}_${MODEL}-claudecode-${CONDITION//_/-}_rep${REP}"
cd "$W" || exit 2
W=$(pwd -P)
PY="$W/.venv/bin/python"
D4D=("$PY" -m data_sheets_schema.cli)
[ -x "$PY" ] || { echo "no .venv in $W" >&2; exit 2; }
"$PY" -c 'import data_sheets_schema.api_runner as m,sys; sys.exit(0 if m.__file__.startswith(sys.argv[1] + "/") else 1)' "$W" \
  || { echo "the .venv does not import this worktree's source" >&2; exit 2; }
mkdir -p .temp/launch/gates ".temp/launch/transcripts/$LABEL"
TERM_DIRECTORY=".temp/launch/term-authority/$SERIES"
TERM_POLICY="$TERM_DIRECTORY/${INPUT_POLICY##*/}"
# Capture exact bytes once. A later project/canary continuation may reuse only
# byte-identical retained authority. Symlink escapes and rewritten sources refuse.
"$PY" - "$INPUT_POLICY" "$TERM_SHA" "$TERM_PROFILE" "$TERM_DIRECTORY" <<'PYTERMS'
import json
from pathlib import Path
import sys
from data_sheets_schema.term_conformance import capture_policy

source, digest, profile, directory = sys.argv[1:]
root = Path.cwd().resolve()
relative = Path(source)
if (relative.is_absolute() or ".." in relative.parts or str(relative) != source
        or not relative.resolve().is_relative_to(root)):
    raise SystemExit("STOP: the selected term policy must be a relative path inside this worktree")
captured = capture_policy(relative, digest, profile_name=profile)
destination = Path(directory)
if not destination.resolve().is_relative_to(root):
    raise SystemExit("STOP: retained term authority directory escapes this worktree")
manifest_path = destination / relative.name
if destination.exists() or destination.is_symlink():
    if capture_policy(manifest_path, digest, profile_name=profile) != captured:
        raise SystemExit("STOP: retained term authority differs from selected policy")
else:
    destination.mkdir(parents=True, exist_ok=False)
    manifest = json.loads(captured["manifest"]["raw"])
    for pin, row in zip(manifest["sources"], captured["sources"]):
        target = destination / pin["path"]
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("x", encoding="utf-8") as stream:
            stream.write(row["raw"])
    with manifest_path.open("x", encoding="utf-8") as stream:
        stream.write(captured["manifest"]["raw"])
    if capture_policy(manifest_path, digest, profile_name=profile) != captured:
        raise SystemExit("STOP: retained term authority failed readback")
PYTERMS
[ $? -eq 0 ] || { echo "STOP: term authority could not be retained" >&2; exit 2; }
# The file on PATH, never a shell function or alias of the same name.
CLAUDE_BIN=$(type -P claude) || { echo "no claude binary on PATH" >&2; exit 2; }
case "$CLAUDE_BIN" in /*) ;; *) echo "claude does not resolve to a file path: $CLAUDE_BIN" >&2; exit 2;; esac
say() { echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) rep$REP $*"; }

for P in "$@"; do
  FULL="data/d4d_concatenated/$METHOD/$LABEL/${P}_d4d.yaml"
  CORE="data/d4d_concatenated/${METHOD}_core/$LABEL/${P}_d4d_core.yaml"
  INSTR=".temp/launch/${P}_${LABEL}.md"
  SPEC=".temp/launch/${P}_${LABEL}.render_spec.json"
  STREAM=".temp/launch/transcripts/$LABEL/${P}.stream.jsonl"
  GATE=".temp/launch/gates/${P}_${LABEL}.txt"
  TERM_PREFLIGHT=".temp/launch/${P}_${LABEL}.term_preflight.json"
  TERM_RECEIPT=".temp/launch/gates/${P}_${LABEL}.term_conformance.json"
  if [ -e "$FULL" ] || [ -e "$CORE" ] || [ -e "$STREAM" ]; then
    # Never rerun into a populated label. A project that already passed is skipped; one that
    # stopped or failed its gates stops the rerun too, so the same command run again cannot
    # walk past it to the next project (review 3, S2).
    if [ -e "$GATE" ] && grep -q "^GATES: PASS" "$GATE" \
        && grep -q "^term_conformance_exit 0$" "$GATE" && [ -s "$TERM_RECEIPT" ]; then
      "$PY" - "$SPEC" "$TERM_POLICY" "$TERM_SHA" "$TERM_PROFILE" <<'PYRECHECK'
from pathlib import Path
import sys
from data_sheets_schema.term_conformance import _json, MAX_CAPTURE_BYTES
path, policy, digest, profile = sys.argv[1:]
value = _json(Path(path).read_bytes(), MAX_CAPTURE_BYTES, "prior release rendering specification")
if (type(value.get("term_conformance_version")) is not int
        or value["term_conformance_version"] != 1
        or value.get("profile") != profile
        or value.get("term_conformance_policy") != {"path": policy, "sha256": digest}):
    raise SystemExit("STOP: prior specification does not bind this version-1 term authority")
PYRECHECK
      [ $? -eq 0 ] || { say "$P STOP: prior term authority mismatch"; exit 3; }
      TERM_RECHECK=$(mktemp -d ".temp/launch/gates/${P}_${LABEL}.term_conformance.recheck.XXXXXX") \
        || { say "$P STOP: cannot retain a fresh continuation check"; exit 3; }
      "${D4D[@]}" terms check-spec --render-spec "$SPEC" --project "$P" --method "$METHOD" \
        --label "$LABEL" --output "$TERM_RECHECK/report.json" > "$TERM_RECHECK/check.log" 2>&1
      TERM_RECHECK_RC=$?
      [ "$TERM_RECHECK_RC" -eq 0 ] && [ -s "$TERM_RECHECK/report.json" ] \
        || { say "$P STOP: prior term check failed (see $TERM_RECHECK)"; exit 3; }
      say "$P SKIPPED: prior gates PASS; current terms rechecked in $TERM_RECHECK"
      continue
    fi
    if [ "${D4D_SERIES_CONTINUE_AFTER_GATE_FAIL:-}" = 1 ]; then
      say "$P SKIPPED: outputs or a transcript exist for this label without a passing gate file; continuing because D4D_SERIES_CONTINUE_AFTER_GATE_FAIL=1"
      continue
    fi
    say "$P STOP: outputs or a transcript exist for this label without a passing gate file (see $GATE); use a new series label, not a rerun"
    exit 3
  fi
  BUNDLE="data/preprocessed/concatenated/${P}_preprocessed.txt"
  CHUNKS="data/preprocessed/chunks/${P}_chunks.yaml"
  [ -s "$BUNDLE" ] && [ -s "$CHUNKS" ] || { say "$P STOP: bundle or chunk manifest missing"; exit 3; }
  for FRESH in "$INSTR" "$SPEC" "$GATE" "$TERM_PREFLIGHT" "$TERM_RECEIPT"; do
    [ ! -e "$FRESH" ] && [ ! -L "$FRESH" ] || { say "$P STOP: prior launch evidence exists at $FRESH; use a new label"; exit 3; }
  done
  "${D4D[@]}" terms preflight --policy "$TERM_POLICY" --policy-sha256 "$TERM_SHA" \
      --profile "$TERM_PROFILE" --output "$TERM_PREFLIGHT" \
    || { say "$P STOP: term authority preflight failed before provider launch"; exit 3; }
  [ -s "$TERM_PREFLIGHT" ] || { say "$P STOP: no term preflight receipt"; exit 3; }
  # Rendered from the worktree root with the worktree's own interpreter: the renderer spells
  # a toolchain location relative only when it lies under the launch directory (#6314).
  D4D_PROFILE="$TERM_PROFILE" "${D4D[@]}" prompt render --project "$P" --label "$LABEL" \
      --condition "$CONDITION" --method "$METHOD" --runtime "$RUNTIME" \
      --term-conformance-version 1 --term-conformance-policy "$TERM_POLICY" \
      --term-conformance-policy-sha256 "$TERM_SHA" \
      --reasoning-effort "$EFFORT" --launcher-model "$MODEL" --complete-recorder-line --relative-toolchain \
      --out "$INSTR" --render-spec-out "$SPEC" >/dev/null 2>".temp/launch/${P}_${LABEL}.render.err" \
    || { say "$P STOP: instruction did not render (see .temp/launch/${P}_${LABEL}.render.err)"; exit 3; }
  if grep -q "keeps its absolute path" ".temp/launch/${P}_${LABEL}.render.err"; then
    say "$P STOP: the instruction still carries an absolute toolchain path (see .temp/launch/${P}_${LABEL}.render.err)"; exit 3
  fi
  # _warn_method_runtime (src/data_sheets_schema/cli/api.py) warns, and does not refuse, when
  # the method and the runtime disagree, e.g. D4D_SERIES_RUNTIME="Claude Code" with the default
  # method: "--runtime 'Claude Code' with method claudecode_release: the instruction names
  # claudecode_release/ output paths; an agentic run writes under claudecode_agent/ — pass
  # --method claudecode_agent (#5046)". Such a record would carry another arm's runtime and its
  # canonical marks would supersede that arm's (#6324). Matched on the ASCII fragment
  # "output paths; " together with "run writes under ", both in that warning (review 2, MN4).
  if grep -F "output paths; " ".temp/launch/${P}_${LABEL}.render.err" | grep -qF "run writes under "; then
    say "$P STOP: the render warns that method $METHOD and runtime '$RUNTIME' disagree (see .temp/launch/${P}_${LABEL}.render.err)"; exit 3
  fi
  [ -s "$SPEC" ] || { say "$P STOP: no rendering specification was written"; exit 3; }
  "$PY" - "$SPEC" "$TERM_POLICY" "$TERM_SHA" "$TERM_PROFILE" <<'PYSPEC'
from pathlib import Path
import sys
from data_sheets_schema.term_conformance import _json, MAX_CAPTURE_BYTES
path, policy, digest, profile = sys.argv[1:]
value = _json(Path(path).read_bytes(), MAX_CAPTURE_BYTES, "release rendering specification")
if (type(value.get("term_conformance_version")) is not int
        or value["term_conformance_version"] != 1
        or value.get("profile") != profile
        or value.get("term_conformance_policy") != {"path": policy, "sha256": digest}):
    raise SystemExit("STOP: rendered specification does not bind the selected version-1 term authority")
PYSPEC
  [ $? -eq 0 ] || { say "$P STOP: term rendering authority mismatch before provider launch"; exit 3; }
  SHA=$(shasum -a 256 "$INSTR" | cut -d' ' -f1)
  START=$(date -u +%Y-%m-%dT%H:%M:%SZ)
  {
    echo "Launch record: release series $SERIES (headless, advisor off, no MCP servers)"
    echo "launched_at_utc: $START  (date -u)"
    echo "project: $P   replicate: $REP   label: $LABEL"
    echo "condition: $CONDITION   method: $METHOD   runtime: $RUNTIME   arm: baseline"
    echo "instruction: $INSTR"
    echo "instruction_sha256: $SHA ($(wc -c < "$INSTR" | tr -d ' ') bytes)"
    echo "worktree: (the launch directory)   commit: $(git rev-parse HEAD)   tree dirty paths: $(git status --short | wc -l | tr -d ' ')"
    echo "schema: $(grep -m1 '^version:' src/data_sheets_schema/schema/data_sheets_schema.yaml)"
    echo "bundle: $BUNDLE sha256 $(shasum -a 256 "$BUNDLE" | cut -d' ' -f1)"
    echo "model: $MODEL   effort: $EFFORT (CLI flags; both stated in the rendering specification, the effort asserted by the launcher)"
    echo "recorder line: complete (D4D_RENDER_SPEC and D4D_LAUNCH_INSTRUCTION); toolchain: checkout-relative"
    echo "render specification: $SPEC sha256 $(shasum -a 256 "$SPEC" | cut -d' ' -f1)"
    echo "term conformance: version 1; profile $TERM_PROFILE; retained policy $TERM_POLICY sha256 $TERM_SHA"
    echo "claude code: $("$CLAUDE_BIN" --version 2>/dev/null) ($(h=${HOME%/}; b=$CLAUDE_BIN; case $h:$b in (?*:"$h"/*) b="~/${b#"$h"/}";; esac; printf '%s' "$b" | sed -E 's#^.*/(Users|home)/[^/]+/#~/#'))"
    echo "account: a Claude subscription account (not named in the launch record)"
    echo "advisor tool: disabled with CLAUDE_CODE_DISABLE_ADVISOR_TOOL=1"
    echo "MCP servers: none (--strict-mcp-config with no config)"
    echo "settings: project only (--setting-sources project): no user-level hooks, allow rules, skills, agents or plugins of the account"
    echo "permission mode: auto (--permission-mode auto, stated because the user settings that set it are not loaded)"
    echo "auto-memory: off (CLAUDE_CODE_DISABLE_AUTO_MEMORY=1)"
    echo "environment: constructed with env -i (HOME, PATH, USER, LOGNAME, SHELL, LANG, TMPDIR, the two CLAUDE_CODE_DISABLE switches, the two D4D variables, and, where the launcher was given them, the configuration directory and the token of the account); nothing else of the launching shell reaches the session"
    echo "delivery: the instruction file's text is the single prompt of a headless session (claude -p)"
    echo "launched by: scripts/adhoc/run_release_series_terms_20261202.sh $SERIES $MODEL $EFFORT $REP"
  } > ".temp/launch/${P}_${LABEL}.launch.txt"
  say "$P LAUNCHED instruction $SHA"
  # The session gets a constructed environment, not the launching shell's: what a shell or
  # a parent Claude Code session exports (keys, base URLs, model and provider overrides,
  # experimental switches, messaging sockets) cannot reach it (review 2 MN6, review 3 S1).
  # Owner decision 2026-11-25: a generation session also loads nothing of the account beyond
  # its login. `--bare` would do that but reads no subscription login, so the same is stated
  # piecewise: project settings only, the permission mode named, auto-memory off.
  LAUNCH_ENV=("HOME=$HOME" "PATH=$PATH" "USER=${USER:-$(id -un)}" "LOGNAME=${LOGNAME:-${USER:-$(id -un)}}"
              "SHELL=/bin/bash" "LANG=${LANG:-en_US.UTF-8}" "TMPDIR=${TMPDIR:-/tmp}"
              "CLAUDE_CODE_DISABLE_ADVISOR_TOOL=1" "CLAUDE_CODE_DISABLE_AUTO_MEMORY=1"
              # The recorder line reads the specification and the instruction from these (#6320).
              "D4D_LAUNCH_INSTRUCTION=$W/$INSTR" "D4D_RENDER_SPEC=$(cat "$SPEC")")
  # The configuration directory and the token of the account, where the caller gave them
  # (D4D_SERIES_CONFIG_DIR, D4D_SERIES_OAUTH_TOKEN; see the header). With env -i below, the
  # session receives them only under Claude Code's own variable names, and nothing else of
  # the caller's environment.
  [ -n "$ACCOUNT_DIR" ] && LAUNCH_ENV+=("CLAUDE_CONFIG_DIR=$ACCOUNT_DIR")
  [ -n "$ACCOUNT_TOKEN" ] && LAUNCH_ENV+=("CLAUDE_CODE_OAUTH_TOKEN=$ACCOUNT_TOKEN")
  /usr/bin/env -i "${LAUNCH_ENV[@]}" "$CLAUDE_BIN" -p --model "$MODEL" --effort "$EFFORT" --strict-mcp-config \
      --setting-sources project --permission-mode auto \
      --output-format stream-json --verbose "$(cat "$INSTR")" \
      > "$STREAM" 2> ".temp/launch/transcripts/$LABEL/${P}.stderr" < /dev/null
  RC=$?
  END=$(date -u +%Y-%m-%dT%H:%M:%SZ)

  # ---- gates -------------------------------------------------------------------------
  {
    echo "Gates for $P $LABEL   session exit $RC   $START -> $END"
    "$PY" - "$STREAM" "$MODEL" "$SERIES" <<'PYEOF'
import json, sys, collections
models = collections.Counter(); tools = collections.Counter(); advisor = 0; result = None; recorder = 0
reads = collections.Counter(); init = None
for line in open(sys.argv[1], errors="replace"):
    try:
        e = json.loads(line)
    except Exception:
        continue
    if init is None and e.get("type") == "system" and e.get("subtype") == "init":
        init = e
    if e.get("type") == "assistant":
        m = e.get("message") or {}
        models[m.get("model")] += 1
        for b in m.get("content") or []:
            if b.get("type") in ("tool_use", "server_tool_use"):
                name = b.get("name") or ""
                tools[name] += 1
                if "advisor" in name.lower():
                    advisor += 1
                if name == "Read":
                    reads[(b.get("input") or {}).get("file_path", "")] += 1
                if name == "Bash" and " provenance record " in str((b.get("input") or {}).get("command", "")):
                    recorder += 1
    if e.get("type") == "result":
        result = e
print("transcript models:", dict(models))
print("transcript tools:", dict(tools))
print("transcript advisor calls:", advisor)
print("transcript recorder attempts:", recorder)
prior = [p for p in reads if "data/d4d_concatenated/" in p and (sys.argv[3] + "_") not in p]
print("transcript Read of other d4d_concatenated paths:", prior[:5])
if result is None:
    print("transcript result: MISSING")
else:
    print("transcript result:", result.get("subtype"), "| is_error", result.get("is_error"),
          "| turns", result.get("num_turns"), "| minutes", round((result.get("duration_ms") or 0) / 60000, 1),
          "| models used", list((result.get("modelUsage") or {}).keys()))
ok = (result is not None and result.get("subtype") == "success" and not result.get("is_error")
      and advisor == 0 and set(models) <= {sys.argv[2], "<synthetic>"} and not prior)
print("TRANSCRIPT:", "ok" if ok else "NOT OK")
# Reported only; these lines change no PASS/FAIL (review 2 of PR #6325, SF1). The selected
# account's configuration directory decides which memory, skills, agents, plugins and allow
# rules enter the session; the init event is where the session says what it loaded.
def reported(value):
    return "not reported" if value is None else value
def count(value):
    return len(value) if isinstance(value, list) else "not reported"
facts = init if isinstance(init, dict) else {}
if init is None:
    print("launch environment (reported only): no system/init event in the transcript")
print("launch environment (reported only): permissionMode", reported(facts.get("permissionMode")))
print("launch environment (reported only): apiKeySource", reported(facts.get("apiKeySource")))
memory = facts.get("memory_paths")
print("launch environment (reported only): memory_paths",
      json.dumps(memory, sort_keys=True) if memory is not None
      else "not reported (the init event carries the key only when auto-memory is on)")
for key in ("skills", "agents", "slash_commands", "plugins", "mcp_servers", "tools"):
    print("launch environment (reported only):", key, "count", count(facts.get(key)))
plugins = facts.get("plugins")
names = ([(p.get("name") if isinstance(p, dict) else p) for p in plugins] if isinstance(plugins, list)
         else "not reported")
print("launch environment (reported only): plugin names", names)
PYEOF
    for f in "$FULL" "$CORE" "data/d4d_concatenated/${METHOD}_core/$LABEL/${P}_coverage_receipt.yaml" \
             "data/d4d_concatenated/${METHOD}_core/$LABEL/${P}_reconciliation.md" \
             "data/d4d_concatenated/${METHOD}_core/$LABEL/${P}_provenance.yaml"; do
      if [ -s "$f" ]; then echo "file ok: $f ($(wc -c < "$f" | tr -d ' ') bytes)"; else echo "FILE MISSING: $f"; fi
    done
    echo "--- validate full"
    "$PY" -c 'from linkml.validator.cli import cli; cli()' -s src/data_sheets_schema/schema/data_sheets_schema_all.yaml -C Dataset "$FULL" 2>&1 | tail -3
    echo "validate_full_exit ${PIPESTATUS[0]}"
    echo "--- validate core"
    "$PY" -c 'from linkml.validator.cli import cli; cli()' -s src/data_sheets_schema/schema/data_sheets_schema_core_all.yaml -C CoreDataset "$CORE" 2>&1 | tail -3
    echo "validate_core_exit ${PIPESTATUS[0]}"
    echo "--- term conformance against the saved version-1 authority"
    "${D4D[@]}" terms check-spec --render-spec "$SPEC" --project "$P" --method "$METHOD" \
      --label "$LABEL" --output "$TERM_RECEIPT" 2>&1
    TERM_RC=$?
    [ -s "$TERM_RECEIPT" ] || TERM_RC=9
    echo "term_conformance_exit $TERM_RC"
    echo "--- the verdict in the run's own record (structure and terms, for the files as they are now)"
    "$PY" -c "import sys; from data_sheets_schema import runs; s = runs.validation_status(sys.argv[1], sys.argv[2], sys.argv[3]); print('record verdict:', s); sys.exit(0 if s == runs.VALID else 1)" "$METHOD" "$LABEL" "$P" 2>&1
    echo "record_verdict_exit $?"
    echo "--- receipts check --strict"
    "${D4D[@]}" --manifest data/preprocessed/source_manifest.yaml receipts check --method "$METHOD" --label "$LABEL" \
      --project "$P" --bundle "$BUNDLE" --chunk-manifest "$CHUNKS" --strict 2>&1 | tail -4
    echo "receipts_exit ${PIPESTATUS[0]}"
    echo "--- scope check"
    "${D4D[@]}" download scope --manifest data/preprocessed/source_manifest.yaml --project "$P" --check \
      --record "$FULL" --record "$CORE" --strict 2>&1 | tail -3
    echo "scope_exit ${PIPESTATUS[0]}"
    echo "--- observed (transcript) annotation"
    OBS=".temp/launch/transcripts/$LABEL/${P}.observed.json"
    if "$PY" scripts/agentic_observed.py --bundle "$BUNDLE" \
         --receipt "data/d4d_concatenated/${METHOD}_core/$LABEL/${P}_coverage_receipt.yaml" \
         --manifest "$CHUNKS" "$STREAM" > "$OBS" 2> "${OBS%.json}.err"; then
      "${D4D[@]}" provenance annotate-observed --project "$P" --method "$METHOD" --label "$LABEL" \
        --run "$("$PY" -c "import json,sys;print(json.dumps(json.load(open(sys.argv[1]))))" "$OBS")" 2>&1 | tail -2
      echo "observed_exit ${PIPESTATUS[0]}"
      "$PY" -c "import json,sys;d=json.load(open(sys.argv[1]));print('observed:',{k:d.get(k) for k in ('assistant_turns','output_tokens','thinking_tokens','receipt_chunks_unopened','receipt_chunks_total','bundle_lines_read','bundle_lines_total')})" "$OBS"
    else
      echo "observed_exit 1 (observer failed; see ${OBS%.json}.err)"
    fi
    echo "--- runs check --strict"
    "${D4D[@]}" runs check --method "$METHOD" --label "$LABEL" --project "$P" --strict 2>&1 | grep -E "failing|satisfy|unverifiable|FAIL|✗" | head -6
    echo "runs_check_exit ${PIPESTATUS[0]}"
    echo "--- render gate (the record's specification must re-render to the instruction sent)"
    "$PY" -c "import sys; from data_sheets_schema import runs; s = runs.verify_request(sys.argv[1], sys.argv[2], sys.argv[3]); print('render gate:', s[0]); sys.exit(0 if s[0] == 'match' else 1)" "$METHOD" "$LABEL" "$P" 2>&1 | tail -2
    echo "render_gate_exit ${PIPESTATUS[0]}"
    echo "--- no absolute home-directory path in what the run wrote"
    # repo.resource_root names the checkout git facts were read from and is absolute by
    # design (#1550); every other occurrence is a defect. The series of 2026-11-22 carried
    # three different roots, so the search is for any path under a home directory, not
    # only this worktree's.
    # A path, not a URL: "/Users/" or "/home/" not preceded by a URL character.
    # The worktree path is matched as a fixed string, apart from that pattern, so a path
    # carrying ERE characters cannot break the search; grep's own failure (exit 2) fails
    # the gate instead of reading as "no hit" (review 2, MN5). Only files that exist are
    # searched, so exit 2 means grep failed, not that a record was never written (FILE
    # MISSING reports that); -H keeps the file name the resource_root exclusion needs.
    SEARCH=()
    for f in "$FULL" "$CORE" "data/d4d_concatenated/${METHOD}_core/$LABEL/${P}_"* "$INSTR" "$SPEC"; do
      [ -e "$f" ] && SEARCH+=("$f")
    done
    if [ ${#SEARCH[@]} -eq 0 ]; then
      echo "absolute-path search: no file to search"; echo "absolute_path_exit 2"
    else
      HOME_HITS=$(grep -HnE "((^|[^A-Za-z0-9:/._-])|file://)/(Users|home)/" "${SEARCH[@]}" 2>&1); HOME_RC=$?
      W_HITS=$(grep -HnF -- "$W" "${SEARCH[@]}" 2>&1); W_RC=$?
      if [ $HOME_RC -ge 2 ] || [ $W_RC -ge 2 ]; then
        echo "absolute-path search failed: grep exit $HOME_RC (home pattern) and $W_RC (worktree path)"
        printf '%s\n%s\n' "$HOME_HITS" "$W_HITS" | grep -v '^$' | cut -c1-200 | head -5
        echo "absolute_path_exit 2"
      else
        HITS=$(printf '%s\n%s\n' "$HOME_HITS" "$W_HITS" | grep -v '^$' \
                 | grep -v "_provenance.yaml:[0-9]*:  resource_root: " | awk '!seen[$0]++' | cut -c1-200 | head -5)
        if [ -z "$HITS" ]; then echo "absolute_path_exit 0"; else echo "$HITS"; echo "absolute_path_exit 1"; fi
      fi
    fi
  } > "$GATE" 2>&1
  if grep -q "TRANSCRIPT: ok" "$GATE" && ! grep -q "FILE MISSING" "$GATE" \
     && grep -q "^validate_full_exit 0" "$GATE" && grep -q "^validate_core_exit 0" "$GATE" \
     && grep -q "^term_conformance_exit 0$" "$GATE" \
     && grep -q "^record_verdict_exit 0$" "$GATE" \
     && grep -q "^receipts_exit 0" "$GATE" && grep -q "^scope_exit 0" "$GATE" \
     && grep -q "^observed_exit 0" "$GATE" && grep -q "^runs_check_exit 0" "$GATE" \
     && grep -q "^render_gate_exit 0" "$GATE" && grep -q "^absolute_path_exit 0" "$GATE"; then
    echo "GATES: PASS" >> "$GATE"; say "$P DONE gates PASS ($START -> $END)"; GATES_FAILED=0
  else
    echo "GATES: FAIL" >> "$GATE"; say "$P DONE gates FAIL (see $GATE)"; GATES_FAILED=1
  fi
  # A session that failed outright (no success result, or no full record) stops the
  # replicate: the cause is usually credentials or a usage limit and would repeat.
  if [ $RC -ne 0 ] || ! grep -q "transcript result: success | is_error False" "$GATE" || [ ! -s "$FULL" ]; then
    say "$P STOP: the session did not complete (exit $RC); not starting the next project"
    exit 3
  fi
  # A completed session whose gates fail stops the replicate too: a systematic defect would
  # otherwise be paid for on every remaining project (review 2, SF2).
  if [ "$GATES_FAILED" -eq 1 ]; then
    if [ "${D4D_SERIES_CONTINUE_AFTER_GATE_FAIL:-}" = 1 ]; then
      say "$P gates FAIL (see $GATE); continuing because D4D_SERIES_CONTINUE_AFTER_GATE_FAIL=1"
    else
      say "$P STOP: gates FAIL (see $GATE); not starting the next project (D4D_SERIES_CONTINUE_AFTER_GATE_FAIL=1 continues)"
      exit 3
    fi
  fi
done
say "ALL REQUESTED PROJECTS FINISHED"
