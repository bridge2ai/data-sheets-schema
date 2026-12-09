#!/bin/bash
# run_release_series_manifest_20261209.sh
# Purpose: run one replicate of a release series of D4D generations (d4d-full-core playbook),
#   one project after another, each in a fresh headless Claude Code session on one of the
#   owner's two subscription accounts, then run the completion gates and record what was observed,
#   on the corpus a source manifest declares rather than the study's.
#   Successor of run_release_series_20261124.sh, which is kept unchanged as the record of the
#   series it ran. That driver hardcodes the study's corpus (data/preprocessed/concatenated/
#   <P>_preprocessed.txt, data/preprocessed/chunks/<P>_chunks.yaml and
#   data/preprocessed/source_manifest.yaml) and renders with no --manifest. Differences:
#     - a source manifest is required (D4D_SERIES_MANIFEST, no default): a repository-relative
#       path to a regular file inside the worktree; an absolute path, a path with .. or with an
#       empty or . component, a symlink and a missing file are refused, so every run names the
#       corpus it reads;
#     - before the first launch, for every requested project: a project the manifest does not
#       declare is refused; its bundle and chunk manifest are derived with the package's own
#       resolution, the calls d4d prompt render --manifest makes (registry.select_manifest,
#       Registry.bundle, chunking.manifest_for; cli/api.py _spec and RunSpec.__post_init__),
#       never by a rule written here; a missing file or a derived path that is not relative to
#       the worktree stops the replicate; d4d download audit-bundles --manifest M --project P
#       --strict and d4d bundle chunk --check --strict on the exact bundle and chunk manifest
#       must pass;
#     - prompt render gets --manifest, --bundle and --chunk-manifest (the instruction and the
#       specification are byte-identical to a render given only --manifest; checked 2026-12-09),
#       and the specification it writes must name the same three paths;
#     - receipts check and download scope get --manifest M; receipts check, and
#       scripts/agentic_observed.py (whose --manifest is the chunk manifest; it takes no source
#       manifest), get the derived bundle and chunk manifest;
#     - the launch record adds the source manifest and the chunk manifest, with sha256 and git
#       state, beside the bundle, and names this driver by basename and sha256, because it may
#       be run against a worktree at an older commit that does not contain it;
#     - D4D_SERIES_DRY_RUN=1: validation, derivation, audit, rendering, the render checks and a
#       launch record marked DRY RUN, then "DRY RUN: not launched" for the project; no account
#       is needed, claude is neither looked up nor run, no transcript or gate file is written,
#       and the exit status is 0 when every project got that far. Any other value is refused.
#   Every other behaviour and gate is the predecessor's, unchanged. Nothing here chooses the
#   series, the model, the effort or the manifest: all four are arguments or environment.
# Inputs:  <worktree> <series> <model> <effort> <replicate number> <project> [<project> ...]
#   <series>  a label prefix not used before, e.g. 2026-12-10a
#   <model>   the model id passed to `claude --model` and stated in the instruction
#   <effort>  the level passed to `claude --effort` and asserted in the record
#   The worktree must be a checkout of this repository with its own .venv (poetry install),
#   and this script must be started with that worktree as the working directory's root. It
#   may be at an older commit than this script (for example b6d582f53, the merge of PR 6546,
#   which carries the 2026-12 manifest and bundles but predates PR 6539): every command and
#   option used here exists there.
#   Environment: D4D_SERIES_MANIFEST (required): the source manifest, relative to the worktree,
#   e.g. source_manifest_2026-12.yaml. D4D_SERIES_DRY_RUN (optional): 1 for a dry run.
#   The account, one of three ways (required unless D4D_SERIES_DRY_RUN=1): D4D_SERIES_CONFIG_DIR and D4D_SERIES_OAUTH_TOKEN (the Claude Code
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
#   .temp/launch/<PROJECT>_<label>.launch.txt    what was launched (or, in a dry run, what
#                                                would have been), with hashes
#   .temp/launch/<PROJECT>_<label>.preflight.txt the derivation and the bundle audit
#   .temp/launch/transcripts/<label>/<PROJECT>.stream.jsonl   the session's stream-json
#   .temp/launch/gates/<PROJECT>_<label>.txt     gate results, ending "GATES: PASS" or FAIL
#   stdout: one line per event, "<UTC> <rep> <project> <event>"
# Stops the replicate (exit 3) when a session fails outright, so a credential or rate-limit
#   failure is not repeated on every remaining project, and when a project's gates read
#   "GATES: FAIL", so a systematic defect (a render gate reading mismatch on every record,
#   the path gate firing on every record) is not paid for on every remaining project,
#   unless D4D_SERIES_CONTINUE_AFTER_GATE_FAIL=1 (review 2 of PR #6325, SF2). Also stops a
#   project before launch when the render warns that the method and runtime disagree (MN4),
#   and stops before the first launch when any requested project fails the manifest preflight.
# The gate file also reports, without changing PASS/FAIL, what the session's system/init
#   event says about its launch environment: permission mode, API key source, auto-memory
#   paths, and the skills, agents, slash commands and plugins it listed (SF1, recording only).
# Canary first: run one project of one replicate through this script and require
#   "GATES: PASS" with no re-record before starting any other run. A dry run is not a canary.
# Serves: the 2026-12 data release for AI-READI and VOICE (source_manifest_2026-12.yaml).
#   Refs: (issue number to be added). Date: 2026-12-09.
set -u
W=${1:?worktree}; SERIES=${2:?series}; MODEL=${3:?model}; EFFORT=${4:?effort}; REP=${5:?replicate number}; shift 5
[ $# -ge 1 ] || { echo "no projects given" >&2; exit 2; }
# This driver, by name and hash: it may be run against a worktree that does not contain it.
SELF_NAME=$(basename "${BASH_SOURCE[0]}")
SELF_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P) || exit 2
SELF_SHA=$(shasum -a 256 < "$SELF_DIR/$SELF_NAME" | cut -d' ' -f1)
# A dry run is asked for with exactly 1. Any other value is refused rather than read as "not a
# dry run", so a typo such as D4D_SERIES_DRY_RUN=true can never start a session.
DRY_RUN=${D4D_SERIES_DRY_RUN:-}
case "$DRY_RUN" in ""|1) ;; *) echo "STOP: D4D_SERIES_DRY_RUN takes 1 or nothing, not '$DRY_RUN'" >&2; exit 2;; esac
# The source manifest is required, with no default: a run must say which corpus it reads.
MANIFEST=${D4D_SERIES_MANIFEST:-}
[ -n "$MANIFEST" ] || { echo "STOP: no source manifest chosen: set D4D_SERIES_MANIFEST to the repository-relative path of the manifest this series reads, e.g. source_manifest_2026-12.yaml (there is no default)" >&2; exit 2; }
case "$MANIFEST" in /*) echo "STOP: D4D_SERIES_MANIFEST must be relative to the worktree, not absolute: $MANIFEST" >&2; exit 2;; esac
case "/$MANIFEST/" in */../*) echo "STOP: D4D_SERIES_MANIFEST must not contain ..: $MANIFEST" >&2; exit 2;; esac
case "/$MANIFEST/" in *//*|*/./*) echo "STOP: D4D_SERIES_MANIFEST must be written without empty or . components: $MANIFEST" >&2; exit 2;; esac
case "$MANIFEST" in *[!A-Za-z0-9._/-]*) echo "STOP: D4D_SERIES_MANIFEST takes letters, digits, '.', '_', '-' and '/' only: $MANIFEST" >&2; exit 2;; esac
CONDITION=${D4D_SERIES_CONDITION:-generic_v9}
METHOD=${D4D_SERIES_METHOD:-claudecode_release}
RUNTIME=${D4D_SERIES_RUNTIME:-Claude Code (release)}
# The account is not chosen in this file (edited 2026-11-27): the caller's environment gives the configuration directory, the token where the login is one, or both, or says that the default login is meant.
ACCOUNT_DIR=${D4D_SERIES_CONFIG_DIR:-}
ACCOUNT_TOKEN=${D4D_SERIES_OAUTH_TOKEN:-}
[ -z "${D4D_SERIES_ACCOUNT:-}" ] || { echo "STOP: D4D_SERIES_ACCOUNT is no longer read; set D4D_SERIES_CONFIG_DIR, D4D_SERIES_OAUTH_TOKEN or both, or D4D_SERIES_DEFAULT_LOGIN=1 for the login of the default configuration directory" >&2; exit 2; }
[ -n "$ACCOUNT_DIR$ACCOUNT_TOKEN" ] || [ "${D4D_SERIES_DEFAULT_LOGIN:-}" = 1 ] || [ "$DRY_RUN" = 1 ] || { echo "STOP: no account chosen: set D4D_SERIES_CONFIG_DIR, D4D_SERIES_OAUTH_TOKEN or both, or D4D_SERIES_DEFAULT_LOGIN=1 for the login of the default configuration directory" >&2; exit 2; }; [ "${D4D_SERIES_DEFAULT_LOGIN:-}" != 1 ] || [ -z "$ACCOUNT_DIR$ACCOUNT_TOKEN" ] || { echo "STOP: D4D_SERIES_DEFAULT_LOGIN=1 contradicts a configuration directory or a token; give one or the other" >&2; exit 2; }
case "$ACCOUNT_DIR" in ""|/*) ;; *) echo "STOP: D4D_SERIES_CONFIG_DIR must be an absolute path" >&2; exit 2 ;; esac
[ -z "$ACCOUNT_DIR" ] || [ -d "$ACCOUNT_DIR" ] || { echo "STOP: D4D_SERIES_CONFIG_DIR is not a directory" >&2; exit 2; }
case "$SERIES$MODEL$EFFORT$REP$CONDITION$METHOD" in *[!A-Za-z0-9._-]*) echo "series, model, effort, replicate, condition and method take plain tokens" >&2; exit 2;; esac
case "$RUNTIME" in *[!A-Za-z0-9\ \(\)._-]*) echo "the runtime takes letters, digits, spaces and parentheses" >&2; exit 2;; esac
LABEL="${SERIES}_${MODEL}-claudecode-${CONDITION//_/-}_rep${REP}"
cd "$W" || exit 2
W=$(pwd -P)
# The manifest must be a regular file of this worktree, read where it is (not through a symlink:
# the package resolves a standalone manifest's paths from the directory the file really is in).
[ -e "$MANIFEST" ] || { echo "STOP: D4D_SERIES_MANIFEST names no file in the worktree: $MANIFEST" >&2; exit 2; }
[ ! -L "$MANIFEST" ] && [ -f "$MANIFEST" ] || { echo "STOP: D4D_SERIES_MANIFEST must be a regular file, not a symlink or a directory: $MANIFEST" >&2; exit 2; }
case "$(cd "$(dirname "$MANIFEST")" && pwd -P)/" in "$W"/*) ;; *) echo "STOP: D4D_SERIES_MANIFEST resolves outside the worktree: $MANIFEST" >&2; exit 2;; esac
case "$SELF_DIR/" in "$W"/*) SELF_WHERE="in the launch worktree";; *) SELF_WHERE="outside the launch worktree";; esac
PY="$W/.venv/bin/python"
D4D=("$PY" -m data_sheets_schema.cli)
[ -x "$PY" ] || { echo "no .venv in $W" >&2; exit 2; }
"$PY" -c "import data_sheets_schema.api_runner as m,sys; sys.exit(0 if m.__file__.startswith('$W/') else 1)" \
  || { echo "the .venv does not import this worktree's source" >&2; exit 2; }
if [ "$DRY_RUN" = 1 ]; then
  # A dry run writes no transcript and no gate file, and neither looks up nor runs claude.
  mkdir -p .temp/launch
  CLAUDE_BIN=""
else
  mkdir -p .temp/launch/gates ".temp/launch/transcripts/$LABEL"
  # The file on PATH, never a shell function or alias of the same name.
  CLAUDE_BIN=$(type -P claude) || { echo "no claude binary on PATH" >&2; exit 2; }
  case "$CLAUDE_BIN" in /*) ;; *) echo "claude does not resolve to a file path: $CLAUDE_BIN" >&2; exit 2;; esac
fi
say() { echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) rep$REP $*"; }
git_state() {
  git ls-files --error-unmatch -- "$1" >/dev/null 2>&1 || { echo "not tracked by git"; return; }
  if git diff --quiet HEAD -- "$1" 2>/dev/null; then echo "tracked, unchanged from HEAD"; else echo "tracked, differs from HEAD"; fi
}

# ---- preflight: every requested project, before the first launch -------------------------
# The bundle and the chunk manifest come from the package's own resolution, the calls
# `d4d prompt render --manifest M` makes: select_manifest and Registry.bundle in cli/api.py
# _spec, then chunking.manifest_for in RunSpec.__post_init__ (an agentic renderer always
# freezes a chunk manifest). Nothing here restates the rule. Declared-ness is checked first,
# because Registry.bundle falls back to a conventional path for any name.
DERIVE_PY='
import sys
from pathlib import Path
manifest, project = Path(sys.argv[1]), sys.argv[2]
try:
    from data_sheets_schema.registry import load_registry, select_manifest
    from data_sheets_schema.chunking import manifest_for
    declared = load_registry(manifest).projects()
    if project not in declared:
        sys.exit("not declared by %s, which declares %s" % (manifest, ", ".join(declared) or "no projects"))
    selected = select_manifest(project, None, manifest)
    bundle = load_registry(selected).bundle(project)
    chunks = manifest_for(bundle, source_manifest=selected)
except Exception as exc:
    sys.exit("the manifest could not be resolved: %s" % (getattr(exc, "message", None) or exc))
for name, path in (("bundle", bundle), ("chunk manifest", chunks)):
    text = str(path)
    if path.is_absolute() or ".." in path.parts or "\t" in text or "\n" in text:
        sys.exit("the derived %s %s is not a plain path relative to the worktree "
                 "(the manifest does not resolve its corpus from the worktree root)" % (name, text))
print("%s\t%s" % (bundle, chunks))
'
BUNDLES=(); CHUNK_MANIFESTS=()
for P in "$@"; do
  PRE=".temp/launch/${P}_${LABEL}.preflight.txt"
  DERIVED=$("$PY" -c "$DERIVE_PY" "$MANIFEST" "$P" 2>"$PRE.err") \
    || { say "$P STOP: $(tail -1 "$PRE.err")"; exit 3; }
  rm -f "$PRE.err"
  BUNDLE=${DERIVED%%$'\t'*}; CHUNKS=${DERIVED#*$'\t'}
  [ -n "$BUNDLE" ] && [ -n "$CHUNKS" ] && [ "$BUNDLE" != "$DERIVED" ] \
    || { say "$P STOP: the derivation returned no bundle and chunk manifest"; exit 3; }
  [ -s "$BUNDLE" ] && [ -s "$CHUNKS" ] || { say "$P STOP: bundle or chunk manifest missing ($BUNDLE, $CHUNKS)"; exit 3; }
  {
    echo "source manifest: $MANIFEST"
    echo "derived bundle: $BUNDLE"
    echo "derived chunk manifest: $CHUNKS"
    echo "--- download audit-bundles --manifest $MANIFEST --project $P --strict"
    "${D4D[@]}" download audit-bundles --manifest "$MANIFEST" --project "$P" --strict 2>&1
    echo "audit_bundles_exit $?"
    echo "--- bundle chunk --check --strict on the derived bundle and chunk manifest"
    "${D4D[@]}" bundle chunk --manifest "$MANIFEST" --bundle "$BUNDLE" --chunk-manifest "$CHUNKS" --check --strict 2>&1
    echo "chunk_check_exit $?"
  } > "$PRE" 2>&1
  if ! grep -q "^audit_bundles_exit 0$" "$PRE" || ! grep -q "^chunk_check_exit 0$" "$PRE"; then
    say "$P STOP: the bundle or chunk manifest is not current under $MANIFEST (see $PRE)"; exit 3
  fi
  say "$P PREFLIGHT ok: bundle $BUNDLE, chunk manifest $CHUNKS"
  BUNDLES+=("$BUNDLE"); CHUNK_MANIFESTS+=("$CHUNKS")
done

I=0
for P in "$@"; do
  BUNDLE=${BUNDLES[$I]}; CHUNKS=${CHUNK_MANIFESTS[$I]}; I=$((I + 1))
  FULL="data/d4d_concatenated/$METHOD/$LABEL/${P}_d4d.yaml"
  CORE="data/d4d_concatenated/${METHOD}_core/$LABEL/${P}_d4d_core.yaml"
  INSTR=".temp/launch/${P}_${LABEL}.md"
  SPEC=".temp/launch/${P}_${LABEL}.render_spec.json"
  STREAM=".temp/launch/transcripts/$LABEL/${P}.stream.jsonl"
  GATE=".temp/launch/gates/${P}_${LABEL}.txt"
  if [ -e "$FULL" ] || [ -e "$CORE" ] || [ -e "$STREAM" ]; then
    # Never rerun into a populated label. A project that already passed is skipped; one that
    # stopped or failed its gates stops the rerun too, so the same command run again cannot
    # walk past it to the next project (review 3, S2).
    if [ -e "$GATE" ] && grep -q "^GATES: PASS" "$GATE"; then
      say "$P SKIPPED: already run under this label with gates PASS"
      continue
    fi
    if [ "${D4D_SERIES_CONTINUE_AFTER_GATE_FAIL:-}" = 1 ]; then
      say "$P SKIPPED: outputs or a transcript exist for this label without a passing gate file; continuing because D4D_SERIES_CONTINUE_AFTER_GATE_FAIL=1"
      continue
    fi
    say "$P STOP: outputs or a transcript exist for this label without a passing gate file (see $GATE); use a new series label, not a rerun"
    exit 3
  fi
  # Derived and audited in the preflight above; checked again here, just before rendering.
  [ -s "$BUNDLE" ] && [ -s "$CHUNKS" ] || { say "$P STOP: bundle or chunk manifest missing"; exit 3; }
  # Rendered from the worktree root with the worktree's own interpreter: the renderer spells
  # a toolchain location relative only when it lies under the launch directory (#6314).
  "${D4D[@]}" prompt render --project "$P" --label "$LABEL" \
      --condition "$CONDITION" --method "$METHOD" --runtime "$RUNTIME" \
      --manifest "$MANIFEST" --bundle "$BUNDLE" --chunk-manifest "$CHUNKS" \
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
  # The specification the session's recorder line carries must name the inputs derived above.
  SPEC_INPUTS=$("$PY" -c 'import json, sys
s = json.load(open(sys.argv[1], encoding="utf-8"))
print("\t".join(str(s.get(k)) for k in ("manifest", "bundle", "chunk_manifest")))' "$SPEC" 2>&1)
  if [ "$SPEC_INPUTS" != "$MANIFEST"$'\t'"$BUNDLE"$'\t'"$CHUNKS" ]; then
    say "$P STOP: the rendering specification names other inputs than the derived ones (manifest, bundle, chunk manifest: $(printf '%s' "$SPEC_INPUTS" | tr '\t' ' ' | cut -c1-300))"; exit 3
  fi
  SHA=$(shasum -a 256 "$INSTR" | cut -d' ' -f1)
  START=$(date -u +%Y-%m-%dT%H:%M:%SZ)
  {
    [ "$DRY_RUN" = 1 ] && echo "DRY RUN: not launched (D4D_SERIES_DRY_RUN=1): everything below was prepared and checked; no session was started"
    echo "Launch record: release series $SERIES (headless, advisor off, no MCP servers)"
    echo "launched_at_utc: $START  (date -u)"
    echo "project: $P   replicate: $REP   label: $LABEL"
    echo "condition: $CONDITION   method: $METHOD   runtime: $RUNTIME   arm: baseline"
    echo "instruction: $INSTR"
    echo "instruction_sha256: $SHA ($(wc -c < "$INSTR" | tr -d ' ') bytes)"
    echo "worktree: (the launch directory)   commit: $(git rev-parse HEAD)   tree dirty paths: $(git status --short | wc -l | tr -d ' ')"
    echo "schema: $(grep -m1 '^version:' src/data_sheets_schema/schema/data_sheets_schema.yaml)"
    echo "source manifest: $MANIFEST sha256 $(shasum -a 256 "$MANIFEST" | cut -d' ' -f1) ($(git_state "$MANIFEST"))"
    echo "bundle: $BUNDLE sha256 $(shasum -a 256 "$BUNDLE" | cut -d' ' -f1) ($(git_state "$BUNDLE"))"
    echo "chunk manifest: $CHUNKS sha256 $(shasum -a 256 "$CHUNKS" | cut -d' ' -f1) ($(git_state "$CHUNKS"))"
    echo "inputs: derived from the source manifest by the package (registry.select_manifest, Registry.bundle, chunking.manifest_for), audited before launch (see .temp/launch/${P}_${LABEL}.preflight.txt), and named by the rendering specification"
    echo "model: $MODEL   effort: $EFFORT (CLI flags; both stated in the rendering specification, the effort asserted by the launcher)"
    echo "recorder line: complete (D4D_RENDER_SPEC and D4D_LAUNCH_INSTRUCTION); toolchain: checkout-relative"
    echo "render specification: $SPEC sha256 $(shasum -a 256 "$SPEC" | cut -d' ' -f1)"
    if [ "$DRY_RUN" = 1 ]; then
      echo "claude code: not looked up or run (DRY RUN)"
      echo "account: none used (DRY RUN)"
    else
    echo "claude code: $("$CLAUDE_BIN" --version 2>/dev/null) ($(h=${HOME%/}; b=$CLAUDE_BIN; case $h:$b in (?*:"$h"/*) b="~/${b#"$h"/}";; esac; printf '%s' "$b" | sed -E 's#^.*/(Users|home)/[^/]+/#~/#'))"
    echo "account: a Claude subscription account (not named in the launch record)"
    fi
    echo "advisor tool: disabled with CLAUDE_CODE_DISABLE_ADVISOR_TOOL=1"
    echo "MCP servers: none (--strict-mcp-config with no config)"
    echo "settings: project only (--setting-sources project): no user-level hooks, allow rules, skills, agents or plugins of the account"
    echo "permission mode: auto (--permission-mode auto, stated because the user settings that set it are not loaded)"
    echo "auto-memory: off (CLAUDE_CODE_DISABLE_AUTO_MEMORY=1)"
    echo "environment: constructed with env -i (HOME, PATH, USER, LOGNAME, SHELL, LANG, TMPDIR, the two CLAUDE_CODE_DISABLE switches, the two D4D variables, and, where the launcher was given them, the configuration directory and the token of the account); nothing else of the launching shell reaches the session"
    echo "delivery: the instruction file's text is the single prompt of a headless session (claude -p)"
    echo "launched by: $SELF_NAME (sha256 $SELF_SHA, $SELF_WHERE) $SERIES $MODEL $EFFORT $REP with D4D_SERIES_MANIFEST=$MANIFEST"
  } > ".temp/launch/${P}_${LABEL}.launch.txt"
  if [ "$DRY_RUN" = 1 ]; then
    say "$P DRY RUN: not launched (instruction $SHA; launch record .temp/launch/${P}_${LABEL}.launch.txt)"
    continue
  fi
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
    echo "--- receipts check --strict"
    "${D4D[@]}" --manifest "$MANIFEST" receipts check --method "$METHOD" --label "$LABEL" \
      --project "$P" --bundle "$BUNDLE" --chunk-manifest "$CHUNKS" --strict 2>&1 | tail -4
    echo "receipts_exit ${PIPESTATUS[0]}"
    echo "--- scope check"
    "${D4D[@]}" download scope --manifest "$MANIFEST" --project "$P" --check \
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
if [ "$DRY_RUN" = 1 ]; then
  say "DRY RUN FINISHED: every requested project was prepared and checked; no session was launched"
  exit 0
fi
say "ALL REQUESTED PROJECTS FINISHED"
