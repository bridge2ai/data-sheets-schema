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
#     - a source manifest is required (D4D_SERIES_MANIFEST, no default): the name of a regular
#       file at the worktree root, a single path component (#6680). The package's RunSpec spells
#       the three input paths absolute for a manifest below the root and anchors the outputs at
#       that manifest's own directory, which this driver could neither match nor find, so a
#       nested manifest is refused, as are an absolute path, a path with .., /, or an empty or .
#       component, a symlink and a missing file: every run names the corpus it reads. The study's
#       data/preprocessed/source_manifest.yaml is nested and so refused too; the transcript gate
#       keeps its branch for that manifest, which no run of this driver now reaches;
#     - before the first launch, for every requested project: a project the manifest does not
#       declare is refused; its bundle and chunk manifest are derived with the package's own
#       resolution, the calls d4d prompt render --manifest makes (registry.select_manifest,
#       Registry.bundle, chunking.manifest_for; cli/api.py _spec and RunSpec.__post_init__),
#       never by a rule written here; a missing file or a derived path that resolves outside
#       the worktree stops the replicate; d4d download audit-bundles --manifest M --project P
#       --strict and d4d bundle chunk --check --strict on the exact bundle and chunk manifest
#       must pass; and a populated label is decided (an earlier pass reused, or the replicate
#       stopped), for every requested project before any project is rendered or launched (#6678);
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
#       and the exit status is 0 when every project got that far. Any other value, the empty
#       string included, is refused (#6676);
#     - every project argument must match ^[A-Za-z0-9][A-Za-z0-9_]*$, checked before any path is
#       built from it or any file opened (#6670);
#     - the bundle and chunk manifest the package derives are resolved to their physical targets
#       (realpath), as is the manifest, and each must lie inside the worktree's physical root;
#       a derived absolute path that resolves inside it is accepted and spelled relative to the
#       root, one that resolves outside (itself or through a symlinked parent) is refused (#6668);
#     - each preflight command's exit status is read directly, not grepped from a log; the
#       sha256 of the manifest, the bundle and the chunk manifest are taken before the audit,
#       must be unchanged after it, and are compared again before each render, before the
#       launch record (which states them) and immediately before each launch (#6672); each of
#       these later checks resolves the path again, which must still lead inside the worktree
#       and to the physical file audited, not only to equal bytes (#6685), and the record-inputs
#       gate requires each selected file to resolve inside the worktree;
#     - one preflight log per invocation, named with the UTC time and the process id, so an
#       earlier one is kept, never overwritten (#6671);
#     - a project of a populated label whose gate file reads GATES: PASS is skipped only when its
#       launch record is a live one naming the selected source manifest, bundle and chunk
#       manifest with the sha256 audited now; otherwise the replicate stops (exit 3) and nothing
#       is relaunched over it (#6671). This is decided in the all-project preflight, so a
#       project listed after one that would launch is checked before anything launches (#6678);
#     - D4D_MANIFEST is unset for everything this script runs, so no gate inherits the caller's
#       selection (#6673); runs check must report exactly one checked run (#6673);
#     - the worktree-import check runs under env -i with the session's own base environment
#       (the variables the launch sets, apart from its two D4D variables and the account's)
#       (#6674), and also in the driver's own environment, in which PYTHONPATH and PYTHONHOME
#       are unset for every Python command this script runs; the worktree path reaches the
#       check as an argument, never inside the Python text (#6681);
#     - a gate reads the run's provenance record first: its recorded source manifest
#       (inputs.source_manifest: path, md5), bundle (inputs.bundle_path, bundle_md5 and/or
#       bundle_sha256) and chunk manifest (inputs.chunks: path, sha256) must be the selected
#       files and their bytes; otherwise the gates read FAIL, naming the mismatch, and no other
#       record gate runs, so nothing is written into that record (#6667);
#     - the transcript gate, when the selected manifest is not data/preprocessed/source_manifest.yaml,
#       fails on any tool call with a path-valued field (file_path, path, notebook_path, glob,
#       and a Glob's pattern) that resolves against the worktree root to, or below,
#       data/preprocessed/concatenated, data/preprocessed/chunks or data/preprocessed/individual,
#       or to data/preprocessed/source_manifest.yaml, or that names one of them literally (a
#       study path in another checkout); a Grep's pattern is a regular expression and is not
#       read; a command fails when it names one literally (#6669, #6679). A path that resolves to
#       one of the selected inputs is never failed by the literal match, whatever its spelling.
#       A Grep or a Glob also fails when its search root (its path, else the worktree root)
#       resolves to a study path, to a place below one or to an ancestor of one (data/preprocessed,
#       data, the root), unless its glob (a Glob's pattern) has no .. component and a leading
#       literal part that, taken from that root, touches no study path (#6687). It also fails on
#       any Read of a file the observer would credit to the bundle by its basename that is not the
#       selected bundle; it counts the Reads of the bundle by its exact selected path (#6669);
#     - the transcript gate is read before anything is written from the transcript: when it does
#       not read ok, the observer and provenance annotate-observed are not run, the gate file
#       says so, and the provenance record is left as the session wrote it (#6688);
#     - one run of a label at a time, dry or live: .temp/launch/<label>.lock, a directory made
#       atomically after the argument checks, removed on every exit path of the run that made it
#       and never otherwise; a run that finds it exits 3 naming it. The instruction and the
#       specification are pinned by sha256 when rendered and compared again immediately before the
#       launch, which stops (exit 3) when either changed (#6689);
#     - D4D_SERIES_EXPECT_INPUTS, optional: a file of the sha256 of the manifest and of each
#       project's bundle and chunk manifest as a stream's whole-list dry run saw them (one
#       tab-separated line each: manifest NAME SHA, bundle P PATH SHA, chunks P PATH SHA); the
#       preflight refuses any difference or a project missing from it. A pass is reused only
#       after the current files are compared with the audited hashes again (#6690);
#     - the PREFLIGHT ok line states the sha256 of the bundle, the chunk manifest and the source
#       manifest (the stream reads them from it);
#     - the worktree-import check compares the physical file of the module with the physical src
#       of the worktree, not a string prefix (#6694);
#     - the evidence a run writes is checked: the evidence directories, the launch record, the
#       transcript, stderr and gate files (opened before the launch), and the verdict written into
#       the gate file; a failed write stops the replicate (exit 3, or 2 for the directories)
#       instead of reading as success (#6695);
#     - a project given twice is refused before anything is built (#6696), where the predecessor
#       would have collided on its own preflight log.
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
#   Environment: D4D_SERIES_MANIFEST (required): the file name of the source manifest at the
#   worktree root, e.g. source_manifest_2026-12.yaml. D4D_SERIES_DRY_RUN (optional): 1 for a dry run.
#   D4D_SERIES_EXPECT_INPUTS (optional): the file of audited hashes a stream passes, see above.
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
#   .temp/launch/<PROJECT>_<label>.preflight.<UTC>-<pid>.txt   the derivation and the bundle
#                                                audit, one per invocation
#   .temp/launch/<label>.lock                           the run's lock (a directory), present while it runs
#   .temp/launch/transcripts/<label>/<PROJECT>.stream.jsonl   the session's stream-json
#   .temp/launch/transcripts/<label>/<PROJECT>.transcript-gate.txt   the transcript gate's output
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
#   Refs #6665. Date: 2026-12-09.
set -u
W=${1:?worktree}; SERIES=${2:?series}; MODEL=${3:?model}; EFFORT=${4:?effort}; REP=${5:?replicate number}; shift 5
[ $# -ge 1 ] || { echo "no projects given" >&2; exit 2; }
# Every project argument is a plain token before anything is built from it (#6670): it becomes
# part of file names under .temp/launch and of the label's record paths, and registry
# membership alone would admit a key with a separator.
# A project named twice is refused (#6696): the second occurrence would collide with the first on
# its preflight log and could never run, so the request is wrong before anything is built.
SEEN=" "
for P in "$@"; do
  [[ "$P" =~ ^[A-Za-z0-9][A-Za-z0-9_]*$ ]] \
    || { echo "STOP: a project name takes letters, digits and '_', starting with a letter or digit, not '$P'" >&2; exit 2; }
  case "$SEEN" in
    *" $P "*) echo "STOP: the project $P is given more than once" >&2; exit 2;;
  esac
  SEEN="$SEEN$P "
done
# This driver, by name and hash: it may be run against a worktree that does not contain it.
SELF_NAME=$(basename "${BASH_SOURCE[0]}")
SELF_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P) || exit 2
SELF_SHA=$(shasum -a 256 < "$SELF_DIR/$SELF_NAME" | cut -d' ' -f1)
# A dry run is asked for with exactly 1. Any other value, the empty string included, is refused
# rather than read as "not a dry run", so a typo such as D4D_SERIES_DRY_RUN=true, or an exported
# empty value, can never start a session (#6676).
if [ -n "${D4D_SERIES_DRY_RUN+set}" ] && [ "$D4D_SERIES_DRY_RUN" != 1 ]; then
  echo "STOP: D4D_SERIES_DRY_RUN takes 1 or is left unset, not '$D4D_SERIES_DRY_RUN'" >&2; exit 2
fi
DRY_RUN=${D4D_SERIES_DRY_RUN:-}
# The inputs a stream's whole-list dry run saw (#6690): when given, every input this run audits
# must be the one recorded there. A file the stream wrote; this driver only reads it.
EXPECT=${D4D_SERIES_EXPECT_INPUTS:-}
if [ -n "${D4D_SERIES_EXPECT_INPUTS+set}" ] && { [ -z "$EXPECT" ] || [ ! -f "$EXPECT" ] || [ ! -r "$EXPECT" ]; }; then
  echo "STOP: D4D_SERIES_EXPECT_INPUTS names no readable file: $EXPECT" >&2; exit 2
fi
# The driver changes into the worktree before it opens the file again, so a relative name would
# name another file there (#6708): the caller states an absolute path.
case "$EXPECT" in ""|/*) ;; *) echo "STOP: D4D_SERIES_EXPECT_INPUTS must be an absolute path, not $EXPECT" >&2; exit 2;; esac
# No command run here inherits the caller's manifest selection (#6673): every d4d command is
# given the manifest explicitly or reads none, as the session (env -i) does.
unset D4D_MANIFEST
# No Python command run here takes its import path from the caller (#6681): the session gets
# neither variable (env -i), so the driver's own derivation, audit, render and gates must not
# either, or they could read another checkout's package while the session reads this one.
unset PYTHONPATH PYTHONHOME
# The source manifest is required, with no default: a run must say which corpus it reads.
MANIFEST=${D4D_SERIES_MANIFEST:-}
[ -n "$MANIFEST" ] || { echo "STOP: no source manifest chosen: set D4D_SERIES_MANIFEST to the repository-relative path of the manifest this series reads, e.g. source_manifest_2026-12.yaml (there is no default)" >&2; exit 2; }
case "$MANIFEST" in /*) echo "STOP: D4D_SERIES_MANIFEST must be relative to the worktree, not absolute: $MANIFEST" >&2; exit 2;; esac
case "/$MANIFEST/" in */../*) echo "STOP: D4D_SERIES_MANIFEST must not contain ..: $MANIFEST" >&2; exit 2;; esac
case "/$MANIFEST/" in *//*|*/./*) echo "STOP: D4D_SERIES_MANIFEST must be written without empty or . components: $MANIFEST" >&2; exit 2;; esac
case "$MANIFEST" in *[!A-Za-z0-9._/-]*) echo "STOP: D4D_SERIES_MANIFEST takes letters, digits, '.', '_', '-' and '/' only: $MANIFEST" >&2; exit 2;; esac
# A file at the worktree root, one path component (#6680): for a manifest below the root the
# package's RunSpec spells the bundle, the chunk manifest and the manifest absolute and anchors
# the record directory at the manifest's directory, so the specification and the outputs would
# not be the paths this driver checks and gates.
case "$MANIFEST" in */*) echo "STOP: D4D_SERIES_MANIFEST must name a file at the worktree root (one path component, no /), not $MANIFEST: the package anchors a nested manifest's inputs and outputs elsewhere" >&2; exit 2;; esac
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
# The session's base environment, built once: the worktree-import check runs in it, and each
# launch adds the instruction, the specification and the account's variables to it (#6674).
# What the driver's own shell exports (PYTHONPATH, a virtual environment) does not reach the
# session, so it must not decide this check either.
BASE_ENV=("HOME=$HOME" "PATH=$PATH" "USER=${USER:-$(id -un)}" "LOGNAME=${LOGNAME:-${USER:-$(id -un)}}"
          "SHELL=/bin/bash" "LANG=${LANG:-en_US.UTF-8}" "TMPDIR=${TMPDIR:-/tmp}"
          "CLAUDE_CODE_DISABLE_ADVISOR_TOOL=1" "CLAUDE_CODE_DISABLE_AUTO_MEMORY=1")
# The worktree path is an argument, never part of the Python text (#6681): a quote in the path
# cannot change the code. Checked in the driver's own environment (PYTHONPATH and PYTHONHOME
# unset above), where the derivation, the audit, the render and the gates run, and in the
# session's. The module's physical file must lie below the physical src of this worktree, not
# merely under a path that spells like it (#6694): a symlinked source or a stale copy installed
# in the .venv would pass a string-prefix test.
IMPORT_PY='import os, sys
import data_sheets_schema.api_runner as m
src = os.path.join(os.path.realpath(sys.argv[1]), "src", "")
sys.exit(0 if os.path.realpath(m.__file__).startswith(src) else 1)'
"$PY" -c "$IMPORT_PY" "$W" \
  || { echo "the .venv does not import this worktree's source in the driver's own environment (PYTHONPATH and PYTHONHOME unset)" >&2; exit 2; }
/usr/bin/env -i "${BASE_ENV[@]}" "$PY" -c "$IMPORT_PY" "$W" \
  || { echo "the .venv does not import this worktree's source in the session's environment (env -i, as the launch builds it)" >&2; exit 2; }
say() { echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) rep$REP $*"; }
# One run of a label at a time, dry or live (#6689): a second invocation (a dry run beside a live
# one included) would write the same instruction, specification and launch record, and the
# launcher reopens them. The lock is a directory made atomically, removed on every exit path of
# the run that made it and never otherwise: a lock another run made is named and left alone.
mkdir -p .temp/launch || { echo "STOP: cannot create .temp/launch in $W" >&2; exit 2; }
LOCK=".temp/launch/$LABEL.lock"; LOCK_HELD=0
release_lock() {
  if [ "$LOCK_HELD" = 1 ]; then rm -f "$LOCK/pid"; rmdir "$LOCK"; LOCK_HELD=0; fi
}
trap release_lock EXIT
trap 'exit 129' HUP; trap 'exit 130' INT; trap 'exit 143' TERM
if mkdir "$LOCK" 2>/dev/null; then
  LOCK_HELD=1
  echo "$$" > "$LOCK/pid" || { say "STOP: cannot write $LOCK/pid"; exit 3; }
else
  say "STOP: $LOCK exists: another run of the label $LABEL holds it (pid $(cat "$LOCK/pid" 2>/dev/null || echo unknown)); nothing was written; remove the directory only once no run of this label is live"
  exit 3
fi
if [ "$DRY_RUN" = 1 ]; then
  # A dry run writes no transcript and no gate file, and neither looks up nor runs claude.
  CLAUDE_BIN=""
else
  mkdir -p .temp/launch/gates ".temp/launch/transcripts/$LABEL" \
    || { echo "STOP: cannot create the evidence directories under .temp/launch" >&2; exit 2; }
  # The file on PATH, never a shell function or alias of the same name.
  CLAUDE_BIN=$(type -P claude) || { echo "no claude binary on PATH" >&2; exit 2; }
  case "$CLAUDE_BIN" in /*) ;; *) echo "claude does not resolve to a file path: $CLAUDE_BIN" >&2; exit 2;; esac
fi
git_state() {
  git ls-files --error-unmatch -- "$1" >/dev/null 2>&1 || { echo "not tracked by git"; return; }
  if git diff --quiet HEAD -- "$1" 2>/dev/null; then echo "tracked, unchanged from HEAD"; else echo "tracked, differs from HEAD"; fi
}

# ---- preflight: every requested project, before the first launch -------------------------
# The bundle and the chunk manifest come from the package's own resolution, the calls
# `d4d prompt render --manifest M` makes: select_manifest and Registry.bundle in cli/api.py
# _spec, then chunking.manifest_for in RunSpec.__post_init__ (an agentic renderer always
# freezes a chunk manifest). Nothing here restates the rule. Declared-ness is checked first,
# because Registry.bundle falls back to a conventional path for any name. Each derived path
# is then resolved to its physical target, which must lie inside the worktree's physical root
# (#6668): a relative path through a symlink, or a symlinked parent, pointing outside is
# refused; an absolute path the package returns for a file inside (one the manifest declares
# absolute; a manifest below the root, which would make the package return them, is refused
# above, #6680) is accepted and spelled relative to the root, as the instruction, the
# specification and the record need it.
DERIVE_PY='
import os, sys
from pathlib import Path
manifest, project = Path(sys.argv[1]), sys.argv[2]
root = os.path.realpath(os.getcwd())
def inside(real):
    return real.startswith(root + os.sep)
if not inside(os.path.realpath(str(manifest))):
    sys.exit("the source manifest %s resolves outside the worktree %s" % (manifest, root))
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
spelled = []
for name, path in (("bundle", bundle), ("chunk manifest", chunks)):
    text = str(path)
    if "\t" in text or "\n" in text or (not path.is_absolute() and ".." in path.parts):
        sys.exit("the derived %s %s is not a plain path" % (name, text))
    real = os.path.realpath(text)
    if not inside(real):
        sys.exit("the derived %s %s resolves outside the worktree (to %s); every input must lie inside %s"
                 % (name, text, real, root))
    if not os.path.isfile(real) or os.path.getsize(real) == 0:
        sys.exit("the derived %s %s is missing or empty" % (name, text))
    if not path.is_absolute():
        spelled.append(text)
    elif ".." not in path.parts and text.startswith(root + os.sep):
        spelled.append(text[len(root) + 1:])
    else:
        spelled.append(os.path.relpath(real, root))
print("%s\t%s" % tuple(spelled))
'
# The run's provenance record against the selection (#6667), the first record gate after a
# session (and in the assembled check): its source manifest (inputs.source_manifest: path and
# md5, which is what the recorder writes, or sha256), its bundle (inputs.bundle_path with
# bundle_md5 and/or bundle_sha256) and its chunk manifest (inputs.chunks: path and sha256) must
# name the selected files, every hash it carries must be that of the selected file's bytes, and
# at least one must be there. A recorded absolute path counts when it resolves to the selected
# file. Optional arguments 5 to 7: the sha256 the preflight audited, which the files must still
# have. Prints one line per mismatch and exits 1 on any.
RECORD_INPUTS_PY='
import hashlib, os, sys
record = sys.argv[1]
root = os.path.realpath(os.getcwd())
names = ("source manifest", "bundle", "chunk manifest")
selected = dict(zip(names, sys.argv[2:5]))
audited = dict(zip(names, sys.argv[5:8]))
try:
    import yaml
    with open(record, encoding="utf-8") as stream:
        data = yaml.safe_load(stream)
except Exception as exc:
    print("record inputs MISMATCH: the provenance record %s could not be read: %s" % (record, exc))
    sys.exit(1)
inputs = data.get("inputs") if isinstance(data, dict) else None
if not isinstance(inputs, dict):
    print("record inputs MISMATCH: the provenance record %s has no inputs block" % record)
    sys.exit(1)
def block(key):
    value = inputs.get(key)
    return value if isinstance(value, dict) else {}
manifest, chunks = block("source_manifest"), block("chunks")
recorded = {
    "source manifest": (manifest.get("path"), {"md5": manifest.get("md5"), "sha256": manifest.get("sha256")}),
    "bundle": (inputs.get("bundle_path"), {"md5": inputs.get("bundle_md5"), "sha256": inputs.get("bundle_sha256")}),
    "chunk manifest": (chunks.get("path"), {"md5": chunks.get("md5"), "sha256": chunks.get("sha256")}),
}
problems = []
for name in names:
    path, hashes = recorded[name]
    want = selected[name]
    if not (isinstance(path, str) and (path == want or (os.path.isabs(path)
            and os.path.realpath(path) == os.path.realpath(want)))):
        problems.append("%s: the record names %s, the selection %s" % (name, path, want))
        continue
    present = dict((algorithm, value) for algorithm, value in hashes.items() if value is not None)
    if not present:
        problems.append("%s: the record carries no md5 or sha256 of %s" % (name, want))
        continue
    real = os.path.realpath(want)
    if not real.startswith(root + os.sep):
        problems.append("%s: the selected %s resolves outside the worktree" % (name, want))
        continue
    try:
        with open(real, "rb") as stream:
            content = stream.read()
    except OSError as exc:
        problems.append("%s: the selected %s cannot be read: %s" % (name, want, exc))
        continue
    for algorithm in sorted(present):
        actual = hashlib.new(algorithm, content).hexdigest()
        if str(present[algorithm]).lower() != actual:
            problems.append("%s: the record gives %s %s, the selected %s has %s"
                            % (name, algorithm, present[algorithm], want, actual))
    if audited.get(name) and hashlib.sha256(content).hexdigest() != audited[name]:
        problems.append("%s: %s no longer has the sha256 the preflight audited (%s)" % (name, want, audited[name]))
for problem in problems:
    print("record inputs MISMATCH:", problem)
if problems:
    sys.exit(1)
print("record inputs: the record names the selected source manifest, bundle and chunk manifest, and their bytes")
'
# The inputs as audited and as checked later (#6672, #6685). "record ROOT PATH..." prints, per
# path, its physical target and the sha256 of its bytes; "check ROOT [PATH TARGET SHA256]..."
# resolves each path again and requires it to lead inside the worktree, to the same physical
# file and to the same bytes, printing the first difference and exiting 1. Paths are relative
# to the worktree root, which is an argument; no message names an absolute path.
INPUTS_PY='
import hashlib, os, sys
mode, root, rest = sys.argv[1], os.path.realpath(sys.argv[2]), sys.argv[3:]
def resolve(path):
    real = os.path.realpath(os.path.join(root, path))
    if not real.startswith(root + os.sep):
        sys.exit("%s resolves outside the worktree" % path)
    if "\t" in real or "\n" in real or not os.path.isfile(real):
        sys.exit("%s does not resolve to a regular file with a plain path" % path)
    with open(real, "rb") as stream:
        return real, hashlib.sha256(stream.read()).hexdigest()
if mode == "record":
    for path in rest:
        print("%s\t%s" % resolve(path))
elif mode == "check" and rest and len(rest) % 3 == 0:
    for path, target, sha in zip(rest[0::3], rest[1::3], rest[2::3]):
        real, actual = resolve(path)
        if real != target:
            sys.exit("%s now resolves to another file than the one audited" % path)
        if actual != sha:
            sys.exit("%s no longer has the sha256 audited (%s)" % (path, sha))
else:
    sys.exit("usage: record ROOT PATH... | check ROOT [PATH TARGET SHA256]...")
'
# The audited inputs, compared again before each render and each launch (#6672), each path
# resolved again (#6685): the manifest, then the triples given (path, physical target, sha256).
# The first difference is left in INPUTS_PROBLEM.
inputs_unchanged() {
  INPUTS_PROBLEM=$("$PY" -c "$INPUTS_PY" check "$W" "$MANIFEST" "$MANIFEST_REAL" "$MANIFEST_SHA" "$@" 2>&1)
}
# Whether a line of file $1 starts with the fixed text $2.
line_starts() { LINE_START="$2" awk 'index($0, ENVIRON["LINE_START"]) == 1 { found = 1 } END { exit !found }' "$1"; }
# What project $1 already has under this label, against the inputs audited now (bundle $2 with
# sha256 $3, chunk manifest $4 with sha256 $5): "new" (no record and no transcript); "reuse" (a
# GATES: PASS whose launch record is a live one naming the selected source manifest, bundle and
# chunk manifest with these sha256, #6671); "other inputs" (a GATES: PASS whose launch record
# does not); "unpassed" (a record or a transcript without a passing gate file). Decided for
# every requested project in the preflight, before anything is launched (#6678), and again
# before each project.
label_state() {
  local full="data/d4d_concatenated/$METHOD/$LABEL/${1}_d4d.yaml"
  local core="data/d4d_concatenated/${METHOD}_core/$LABEL/${1}_d4d_core.yaml"
  local stream=".temp/launch/transcripts/$LABEL/${1}.stream.jsonl"
  local gate=".temp/launch/gates/${1}_${LABEL}.txt" record=".temp/launch/${1}_${LABEL}.launch.txt"
  if [ ! -e "$full" ] && [ ! -e "$core" ] && [ ! -e "$stream" ]; then echo new; return; fi
  if [ -e "$gate" ] && grep -q "^GATES: PASS" "$gate"; then
    if [ -f "$record" ] && ! line_starts "$record" "DRY RUN" \
       && line_starts "$record" "source manifest: $MANIFEST sha256 $MANIFEST_SHA (" \
       && line_starts "$record" "bundle: $2 sha256 $3 (" \
       && line_starts "$record" "chunk manifest: $4 sha256 $5 ("; then
      echo reuse
    else
      echo "other inputs"
    fi
    return
  fi
  echo unpassed
}
# Stops the replicate, with the predecessor's messages, when project $1's label state $2 does
# not allow it to go on: a pass made from other inputs, or outputs without a pass (unless
# D4D_SERIES_CONTINUE_AFTER_GATE_FAIL=1). Bundle $3 with sha256 $4, chunk manifest $5 with $6.
refuse_label_state() {
  case "$2" in
    "other inputs")
      say "$1 STOP: already run under this label with gates PASS, but its launch record (.temp/launch/${1}_${LABEL}.launch.txt) does not name the selected inputs with the sha256 audited now (source manifest $MANIFEST $MANIFEST_SHA, bundle $3 $4, chunk manifest $5 $6); the label would mix inputs, so nothing is relaunched over it; use a new series label"
      exit 3;;
    unpassed)
      if [ "${D4D_SERIES_CONTINUE_AFTER_GATE_FAIL:-}" != 1 ]; then
        say "$1 STOP: outputs or a transcript exist for this label without a passing gate file (see .temp/launch/gates/${1}_${LABEL}.txt); use a new series label, not a rerun"
        exit 3
      fi;;
  esac
}
MANIFEST_REC=$("$PY" -c "$INPUTS_PY" record "$W" "$MANIFEST" 2>&1) \
  || { say "STOP: the source manifest $MANIFEST cannot be read inside the worktree: $MANIFEST_REC"; exit 3; }
IFS=$'\t' read -r MANIFEST_REAL MANIFEST_SHA <<< "$MANIFEST_REC"
[[ "$MANIFEST_SHA" =~ ^[0-9a-f]{64}$ ]] || { say "STOP: the source manifest $MANIFEST could not be hashed"; exit 3; }
# The inputs a stream's whole-list dry run saw (#6690), one tab-separated line each: "manifest NAME
# SHA256" and, per project, "bundle P PATH SHA256" and "chunks P PATH SHA256". Prints the line this
# run must match for kind $1 (bundle or chunks) and project $2, or nothing.
expected_line() {
  awk -F'\t' -v kind="$1" -v name="$2" '$1 == kind && $2 == name { print $3 "\t" $4 }' "$EXPECT"
}
if [ -n "$EXPECT" ]; then
  GOT=$(awk -F'\t' '$1 == "manifest" { print $2 "\t" $3 }' "$EXPECT")
  [ "$GOT" = "$MANIFEST"$'\t'"$MANIFEST_SHA" ] \
    || { say "STOP: the source manifest $MANIFEST (sha256 $MANIFEST_SHA) is not the one the stream's whole-list check saw ($(printf '%s' "$GOT" | tr '\t' ' ')); not running"; exit 3; }
fi
# One preflight log per project and invocation, never overwritten: an earlier invocation's log
# stays as its evidence (#6671).
STAMP="$(date -u +%Y%m%dT%H%M%SZ)-$$"
BUNDLES=(); CHUNK_MANIFESTS=(); BUNDLE_SHAS=(); CHUNK_SHAS=(); BUNDLE_REALS=(); CHUNK_REALS=(); PREFLIGHTS=()
for P in "$@"; do
  PRE=".temp/launch/${P}_${LABEL}.preflight.${STAMP}.txt"
  if [ -e "$PRE" ] || [ -e "$PRE.err" ]; then say "$P STOP: a preflight log named $PRE already exists; not overwriting it"; exit 3; fi
  DERIVED=$("$PY" -c "$DERIVE_PY" "$MANIFEST" "$P" 2>"$PRE.err") \
    || { say "$P STOP: $(tail -1 "$PRE.err" 2>/dev/null)"; exit 3; }
  rm -f "$PRE.err"
  BUNDLE=${DERIVED%%$'\t'*}; CHUNKS=${DERIVED#*$'\t'}
  [ -n "$BUNDLE" ] && [ -n "$CHUNKS" ] && [ "$BUNDLE" != "$DERIVED" ] \
    || { say "$P STOP: the derivation returned no bundle and chunk manifest"; exit 3; }
  [ -s "$BUNDLE" ] && [ -s "$CHUNKS" ] || { say "$P STOP: bundle or chunk manifest missing ($BUNDLE, $CHUNKS)"; exit 3; }
  # The bytes audited are the bytes hashed: hashed before the audit, required unchanged after it,
  # and compared again before each render and each launch (#6672), with each path resolved again
  # to the physical file recorded here (#6685).
  REC=$("$PY" -c "$INPUTS_PY" record "$W" "$BUNDLE" "$CHUNKS" 2>&1) \
    || { say "$P STOP: the bundle or chunk manifest cannot be read ($BUNDLE, $CHUNKS): $REC"; exit 3; }
  { IFS=$'\t' read -r B_REAL B_SHA; IFS=$'\t' read -r C_REAL C_SHA; } <<< "$REC"
  [[ "$B_SHA" =~ ^[0-9a-f]{64}$ ]] && [[ "$C_SHA" =~ ^[0-9a-f]{64}$ ]] \
    || { say "$P STOP: the bundle or chunk manifest could not be hashed ($BUNDLE, $CHUNKS)"; exit 3; }
  AUDIT_RC=""; CHUNK_RC=""
  {
    echo "source manifest: $MANIFEST sha256 $MANIFEST_SHA"
    echo "derived bundle: $BUNDLE sha256 $B_SHA"
    echo "derived chunk manifest: $CHUNKS sha256 $C_SHA"
    echo "--- download audit-bundles --manifest $MANIFEST --project $P --strict"
    "${D4D[@]}" download audit-bundles --manifest "$MANIFEST" --project "$P" --strict 2>&1
    AUDIT_RC=$?
    echo "audit_bundles_exit $AUDIT_RC"
    echo "--- bundle chunk --check --strict on the derived bundle and chunk manifest"
    "${D4D[@]}" bundle chunk --manifest "$MANIFEST" --bundle "$BUNDLE" --chunk-manifest "$CHUNKS" --check --strict 2>&1
    CHUNK_RC=$?
    echo "chunk_check_exit $CHUNK_RC"
  } > "$PRE" 2>&1
  # Each command's own exit status, not a line grepped from the log: a log that could not be
  # written leaves both unset, and that stops the replicate too (#6672).
  if [ "$AUDIT_RC" != 0 ] || [ "$CHUNK_RC" != 0 ]; then
    say "$P STOP: the bundle or chunk manifest is not current under $MANIFEST (audit-bundles exit ${AUDIT_RC:-not run}, chunk check exit ${CHUNK_RC:-not run}; see $PRE)"; exit 3
  fi
  if ! inputs_unchanged "$BUNDLE" "$B_REAL" "$B_SHA" "$CHUNKS" "$C_REAL" "$C_SHA"; then
    say "$P STOP: the bundle or chunk manifest changed while it was audited (see $PRE): $INPUTS_PROBLEM"; exit 3
  fi
  if [ -n "$EXPECT" ]; then
    for KIND_PATH_SHA in "bundle:$BUNDLE:$B_SHA" "chunks:$CHUNKS:$C_SHA"; do
      KIND=${KIND_PATH_SHA%%:*}; REST=${KIND_PATH_SHA#*:}; GOT_SHA=${REST##*:}; GOT_PATH=${REST%:*}
      WANT=$(expected_line "$KIND" "$P")
      [ "$WANT" = "$GOT_PATH"$'\t'"$GOT_SHA" ] \
        || { say "$P STOP: the $KIND $GOT_PATH (sha256 $GOT_SHA) is not the one the stream's whole-list check saw ($(printf '%s' "$WANT" | tr '\t' ' ')); not running"; exit 3; }
    done
  fi
  say "$P PREFLIGHT ok: bundle $BUNDLE, chunk manifest $CHUNKS (bundle sha256 $B_SHA, chunk manifest sha256 $C_SHA, source manifest sha256 $MANIFEST_SHA)"
  # An earlier run of this project under this label is decided here, before anything of any
  # project is rendered or launched (#6678): reused only for the inputs audited now, or the
  # replicate stops.
  STATE_NOW=$(label_state "$P" "$BUNDLE" "$B_SHA" "$CHUNKS" "$C_SHA")
  refuse_label_state "$P" "$STATE_NOW" "$BUNDLE" "$B_SHA" "$CHUNKS" "$C_SHA"
  BUNDLES+=("$BUNDLE"); CHUNK_MANIFESTS+=("$CHUNKS"); BUNDLE_SHAS+=("$B_SHA"); CHUNK_SHAS+=("$C_SHA")
  BUNDLE_REALS+=("$B_REAL"); CHUNK_REALS+=("$C_REAL"); PREFLIGHTS+=("$PRE")
done
inputs_unchanged \
  || { say "STOP: the source manifest $MANIFEST changed during the preflight: $INPUTS_PROBLEM"; exit 3; }

I=0
for P in "$@"; do
  BUNDLE=${BUNDLES[$I]}; CHUNKS=${CHUNK_MANIFESTS[$I]}; B_SHA=${BUNDLE_SHAS[$I]}; C_SHA=${CHUNK_SHAS[$I]}
  B_REAL=${BUNDLE_REALS[$I]}; C_REAL=${CHUNK_REALS[$I]}; PRE=${PREFLIGHTS[$I]}; I=$((I + 1))
  FULL="data/d4d_concatenated/$METHOD/$LABEL/${P}_d4d.yaml"
  CORE="data/d4d_concatenated/${METHOD}_core/$LABEL/${P}_d4d_core.yaml"
  INSTR=".temp/launch/${P}_${LABEL}.md"
  SPEC=".temp/launch/${P}_${LABEL}.render_spec.json"
  STREAM=".temp/launch/transcripts/$LABEL/${P}.stream.jsonl"
  GATE=".temp/launch/gates/${P}_${LABEL}.txt"
  LAUNCH_RECORD=".temp/launch/${P}_${LABEL}.launch.txt"
  # Never rerun into a populated label. A project that already passed is skipped, but only for
  # the inputs it was made from (#6671); one that stopped or failed its gates stops the rerun
  # too, so the same command run again cannot walk past it to the next project (review 3, S2).
  # Decided in the preflight for every project (#6678) and read again here by the same code.
  STATE_NOW=$(label_state "$P" "$BUNDLE" "$B_SHA" "$CHUNKS" "$C_SHA")
  refuse_label_state "$P" "$STATE_NOW" "$BUNDLE" "$B_SHA" "$CHUNKS" "$C_SHA"
  case "$STATE_NOW" in
    reuse)
      # The files are read again before a pass is reused (#6690): a pass is for the inputs as they
      # are now, not as the preflight hashed them some projects ago.
      inputs_unchanged "$BUNDLE" "$B_REAL" "$B_SHA" "$CHUNKS" "$C_REAL" "$C_SHA" \
        || { say "$P STOP: the source manifest, bundle or chunk manifest changed after the preflight audited it (see $PRE): $INPUTS_PROBLEM; not reusing the pass"; exit 3; }
      say "$P SKIPPED: already run under this label with gates PASS, on the selected source manifest, bundle and chunk manifest"
      continue;;
    unpassed)
      say "$P SKIPPED: outputs or a transcript exist for this label without a passing gate file; continuing because D4D_SERIES_CONTINUE_AFTER_GATE_FAIL=1"
      continue;;
  esac
  # Derived and audited in the preflight above; checked again here, just before rendering.
  [ -s "$BUNDLE" ] && [ -s "$CHUNKS" ] || { say "$P STOP: bundle or chunk manifest missing"; exit 3; }
  inputs_unchanged "$BUNDLE" "$B_REAL" "$B_SHA" "$CHUNKS" "$C_REAL" "$C_SHA" \
    || { say "$P STOP: the source manifest, bundle or chunk manifest changed after the preflight audited it (see $PRE): $INPUTS_PROBLEM; not rendering"; exit 3; }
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
  # The instruction and the specification as rendered, pinned here and compared again just before
  # the launch (#6689).
  SHA=$(shasum -a 256 "$INSTR" | cut -d' ' -f1)
  # What the session is sent is "$(cat "$INSTR")", as in the predecessor: the file without its
  # trailing newline(s). Its hash is stated beside the file's (#6705); the delivery itself is unchanged.
  DELIVERED_SHA=$(printf '%s' "$(cat "$INSTR")" | shasum -a 256 | cut -d' ' -f1)
  SPEC_SHA=$(shasum -a 256 "$SPEC" | cut -d' ' -f1)
  # The launch record states the audited sha256, so the bytes are compared with them first.
  inputs_unchanged "$BUNDLE" "$B_REAL" "$B_SHA" "$CHUNKS" "$C_REAL" "$C_SHA" \
    || { say "$P STOP: the source manifest, bundle or chunk manifest changed after the preflight audited it (see $PRE): $INPUTS_PROBLEM; no launch record written"; exit 3; }
  START=$(date -u +%Y-%m-%dT%H:%M:%SZ)
  {
    [ "$DRY_RUN" = 1 ] && echo "DRY RUN: not launched (D4D_SERIES_DRY_RUN=1): everything below was prepared and checked; no session was started"
    echo "Launch record: release series $SERIES (headless, advisor off, no MCP servers)"
    echo "launched_at_utc: $START  (date -u)"
    echo "project: $P   replicate: $REP   label: $LABEL"
    echo "condition: $CONDITION   method: $METHOD   runtime: $RUNTIME   arm: baseline"
    echo "instruction: $INSTR"
    echo "instruction_sha256: $SHA ($(wc -c < "$INSTR" | tr -d ' ') bytes)"
    echo "delivered_prompt_sha256: $DELIVERED_SHA (the text of the instruction file without its trailing newline(s), which is what \"\$(cat file)\" passes to claude, as in run_release_series_20261124.sh; the sha256 above is of the whole file)"
    echo "worktree: (the launch directory)   commit: $(git rev-parse HEAD)   tree dirty paths: $(git status --short | wc -l | tr -d ' ')"
    echo "schema: $(grep -m1 '^version:' src/data_sheets_schema/schema/data_sheets_schema.yaml)"
    echo "source manifest: $MANIFEST sha256 $MANIFEST_SHA ($(git_state "$MANIFEST"))"
    echo "bundle: $BUNDLE sha256 $B_SHA ($(git_state "$BUNDLE"))"
    echo "chunk manifest: $CHUNKS sha256 $C_SHA ($(git_state "$CHUNKS"))"
    echo "inputs: derived from the source manifest by the package (registry.select_manifest, Registry.bundle, chunking.manifest_for), audited before launch (see $PRE), and named by the rendering specification; the sha256 above are of the audited bytes, compared again before rendering, before this record and immediately before the launch"
    echo "model: $MODEL   effort: $EFFORT (CLI flags; both stated in the rendering specification, the effort asserted by the launcher)"
    echo "recorder line: complete (D4D_RENDER_SPEC and D4D_LAUNCH_INSTRUCTION); toolchain: checkout-relative"
    echo "render specification: $SPEC sha256 $SPEC_SHA"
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
  } > "$LAUNCH_RECORD" || { say "$P STOP: could not write the launch record $LAUNCH_RECORD"; exit 3; }
  [ -s "$LAUNCH_RECORD" ] || { say "$P STOP: the launch record $LAUNCH_RECORD is empty"; exit 3; }
  if [ "$DRY_RUN" = 1 ]; then
    say "$P DRY RUN: not launched (instruction $SHA; launch record $LAUNCH_RECORD)"
    continue
  fi
  # Immediately before the launch, the paths still lead to the audited files and bytes (#6672,
  # #6685).
  if ! inputs_unchanged "$BUNDLE" "$B_REAL" "$B_SHA" "$CHUNKS" "$C_REAL" "$C_SHA"; then
    echo "NOT LAUNCHED: the source manifest, bundle or chunk manifest changed after the preflight audited it: $INPUTS_PROBLEM" >> "$LAUNCH_RECORD"
    say "$P STOP: the source manifest, bundle or chunk manifest changed after the preflight audited it (see $PRE): $INPUTS_PROBLEM; not launched"; exit 3
  fi
  # The instruction and the specification the launch reads are the ones rendered and recorded
  # (#6689), and the files the session's transcript and gate are written to can be opened (#6695):
  # checked here, before anything is spent.
  if [ "$(shasum -a 256 < "$INSTR" | cut -d' ' -f1)" != "$SHA" ] || [ "$(shasum -a 256 < "$SPEC" | cut -d' ' -f1)" != "$SPEC_SHA" ]; then
    echo "NOT LAUNCHED: the instruction or the rendering specification changed after it was rendered and recorded" >> "$LAUNCH_RECORD"
    say "$P STOP: the instruction $INSTR or the specification $SPEC changed after it was rendered and recorded; not launched"; exit 3
  fi
  # Opened here, before anything is spent. A file this run created is removed when one of them
  # cannot be opened, so the retry does not find an earlier unpassed run (#6709); one that was
  # there already is left alone.
  ERRF=".temp/launch/transcripts/$LABEL/${P}.stderr"; CREATED=(); OPEN_OK=1
  for f in "$STREAM" "$ERRF" "$GATE"; do
    if [ -e "$f" ] || [ -L "$f" ]; then WAS=1; else WAS=0; fi
    if : > "$f"; then [ $WAS -eq 0 ] && CREATED+=("$f"); else OPEN_OK=0; [ $WAS -eq 0 ] && CREATED+=("$f"); break; fi
  done
  if [ $OPEN_OK -ne 1 ]; then
    [ ${#CREATED[@]} -gt 0 ] && rm -f "${CREATED[@]}"
    say "$P STOP: cannot open the transcript, stderr or gate file; not launched (files this run created were removed)"; exit 3
  fi
  say "$P LAUNCHED instruction $SHA"
  # The session gets a constructed environment, not the launching shell's: what a shell or
  # a parent Claude Code session exports (keys, base URLs, model and provider overrides,
  # experimental switches, messaging sockets) cannot reach it (review 2 MN6, review 3 S1).
  # Owner decision 2026-11-25: a generation session also loads nothing of the account beyond
  # its login. `--bare` would do that but reads no subscription login, so the same is stated
  # piecewise: project settings only, the permission mode named, auto-memory off.
  # The base environment (HOME, PATH, USER, LOGNAME, SHELL, LANG, TMPDIR and the two
  # CLAUDE_CODE_DISABLE switches) is the one the worktree-import check ran in (#6674).
  LAUNCH_ENV=("${BASE_ENV[@]}"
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
      > "$STREAM" 2> "$ERRF" < /dev/null
  RC=$?
  END=$(date -u +%Y-%m-%dT%H:%M:%SZ)

  # ---- gates -------------------------------------------------------------------------
  {
    echo "Gates for $P $LABEL   session exit $RC   $START -> $END"
    # The transcript gate's verdict is read before anything is written from the transcript (#6688):
    # its output goes to a file beside the transcript, then into this gate file.
    TRF=".temp/launch/transcripts/$LABEL/${P}.transcript-gate.txt"
    # A gate file from an earlier attempt is removed before the gate runs: only a file this attempt's
    # writer wrote, with exit status 0, can read ok (#6721).
    rm -f "$TRF" 2>/dev/null
    "$PY" - "$STREAM" "$MODEL" "$SERIES" "$MANIFEST" "$BUNDLE" "$W" "$CHUNKS" "$METHOD" "$LABEL" > "$TRF" 2>&1 <<'PYEOF'
import json, os, sys, collections
models = collections.Counter(); tools = collections.Counter(); advisor = 0; result = None; recorder = 0
reads = collections.Counter(); init = None
# #6669: with any manifest but the study's selected, a tool call naming the study corpus fails
# the gate, and a Read is matched to the bundle by its exact selected path. The observer credits
# any Read whose path contains the bundle's basename, so a Read of another file with that name
# (the study copy of a release bundle shares it) fails the gate rather than be counted as coverage.
manifest, bundle, root = sys.argv[4], sys.argv[5], sys.argv[6]
chunks = sys.argv[7] if len(sys.argv) > 7 else ""
# #6719/#6720: under data/ the gate is an allowlist. A path, a search root or a glob that resolves
# below data/ is allowed only when it is the selected bundle, the selected chunk manifest, the
# source manifest if it lies there, or inside this run's own output directories (the full record's
# and the core's, which the rendered instruction names as the run's destinations). The instruction
# names no other data/ path for reading; it names data/d4d_concatenated/ and data/ro-crate_packages/
# only to prohibit them. Everything else under data/ fails with a named reason.
method = sys.argv[8] if len(sys.argv) > 8 else ""
label = sys.argv[9] if len(sys.argv) > 9 else ""
STUDY_CORPUS = ("data/preprocessed/concatenated", "data/preprocessed/chunks",
                "data/preprocessed/individual", "data/preprocessed/source_manifest.yaml")
study_selected = manifest == "data/preprocessed/source_manifest.yaml"
study_calls = []
# #6679: a path-valued field is resolved against the worktree root (an absolute value stays
# itself) and fails when it is, or lies below, one of the study corpus paths resolved the same
# way, whatever its spelling (./, .., a symlink inside the worktree); it also fails when it names
# one literally, which is how a study path in another checkout shows. A Glob's pattern is a path;
# a Grep's pattern is a regular expression and is not read. A command is matched literally.
STUDY_REAL = [(s, os.path.realpath(os.path.join(root, s))) for s in STUDY_CORPUS]
PATH_FIELDS = ("file_path", "path", "notebook_path", "glob")
# #6687: a path that resolves to one of the selected inputs is this run's to read, however it is
# spelled (data/preprocessed/chunks/../../release_2026-12/X is the release bundle): the literal
# match never fails it.
SELECTED_REAL = set(os.path.realpath(os.path.join(root, p)) for p in (manifest, bundle, chunks) if p)
def study_named(value):
    try:
        real = os.path.realpath(os.path.join(root, value))
    except (OSError, ValueError):
        return [s for s in STUDY_CORPUS if s in value]
    if real in SELECTED_REAL:
        return []
    named = [s for s in STUDY_CORPUS if s in value]
    return named + [s for s, r in STUDY_REAL
                    if s not in named and (real == r or real.startswith(r + os.sep))]
# #6687: a Grep or a Glob also searches below a root (its path, else the worktree root). The root
# fails when it is a study path, below one, or an ancestor of one (data/preprocessed, data, the
# worktree root), unless the glob confines the search: no .. component and a literal leading
# part (the components before the first one with a wildcard) that, taken from the root, resolves
# to a place that touches no study path. A glob that starts with a wildcard, or has no slash, confines nothing.
def touches_study(real):
    return any(real == r or real.startswith(r + os.sep) or r.startswith(real + os.sep)
               for s, r in STUDY_REAL)
def confined(base, pattern):
    parts = str(pattern or "").split("/")
    # A glob with no slash is applied at every depth below the root (ripgrep), so it confines
    # nothing: the decision rests on the root alone (#6706).
    if not pattern or "/" not in str(pattern) or ".." in parts:
        return False
    literal = []
    for part in parts:
        if any(c in part for c in "*?[]{}!"):
            break
        literal.append(part)
    if not literal or literal == [""]:
        return False
    try:
        return not touches_study(os.path.realpath(os.path.join(base, "/".join(literal))))
    except (OSError, ValueError):
        return False
DATA_REAL = os.path.realpath(os.path.join(root, "data"))
OUT_REAL = [os.path.realpath(os.path.join(root, "data/d4d_concatenated", d, label))
            for d in (method, method + "_core") if method and label]
def touches_data(real):
    return real == DATA_REAL or real.startswith(DATA_REAL + os.sep) or DATA_REAL.startswith(real + os.sep)
def in_out(real):
    return any(real == o or real.startswith(o + os.sep) for o in OUT_REAL)
def allowed(real):
    return real in SELECTED_REAL or in_out(real)
def base_ok(real):
    return not touches_data(real) or allowed(real)
def scope_ok(base, scope):
    """Whether a search below base, limited by scope (a glob), reaches only allowed files."""
    if scope is None or str(scope) == "":
        return base_ok(base)
    scope = str(scope)
    parts = scope.split("/")
    if ".." in parts:
        return False
    if not scope.startswith("/") and base_ok(base):
        return True
    # A glob with no slash is applied at every depth below the root and confines nothing (#6706).
    if "/" not in scope:
        return False
    literal = []
    for part in parts:
        if any(c in part for c in "*?[]{}!"):
            break
        literal.append(part)
    try:
        if len(literal) == len(parts):
            target = os.path.realpath(os.path.join(base, scope))
            return not touches_data(target) or allowed(target)
        if not literal or literal == [""]:
            return False
        prefix = os.path.realpath(os.path.join(base, "/".join(literal)))
        return not touches_data(prefix) or in_out(prefix)
    except (OSError, ValueError):
        return False
data_calls = []
bundle_name = os.path.basename(bundle)
bundle_real = os.path.realpath(os.path.join(root, bundle))
bundle_reads = 0; other_bundle_reads = []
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
                    path = str((b.get("input") or {}).get("file_path", ""))
                    if bundle_name and bundle_name in path:
                        if os.path.realpath(os.path.join(root, path)) == bundle_real:
                            bundle_reads += 1
                        else:
                            other_bundle_reads.append(path)
                # #6719/#6720: every tool whose input names a file_path, notebook_path, path, glob or
                # pattern (a Grep's pattern is a regular expression and is not read); Bash is matched
                # literally (documented limit, #6711).
                targs = b.get("input") or {}
                if isinstance(targs, dict) and name != "Bash":
                    scopes = [targs[k] for k in ("glob", "pattern")
                              if targs.get(k) is not None and not (k == "pattern" and name == "Grep")]
                    texts = [str(targs[k]) for k in ("file_path", "notebook_path", "path") if targs.get(k)]
                    if scopes or texts or any(targs.get(k) is not None for k in ("file_path", "notebook_path", "path")):
                        bases = []
                        for text in texts or [""]:
                            try:
                                bases.append((text, os.path.realpath(os.path.join(root, text))))
                            except (OSError, ValueError):
                                bases.append((text, os.path.realpath(root)))
                        for text, base in bases:
                            for scope in (scopes or [None]):
                                if not scope_ok(base, scope):
                                    data_calls.append("%s: data/ path outside the allowlist (%s%s), not confined by its glob to the selected bundle, the selected chunk manifest or this run's own outputs" % (
                                        name, text or "<worktree root>", (" with " + str(scope)) if scope else ""))
                if not study_selected:
                    # Only the fields that name what a call opens, lists, writes or runs: a Write's
                    # or an Edit's content may mention a study path in prose without reading it.
                    arguments = b.get("input") or {}
                    if not isinstance(arguments, dict):
                        arguments = {}
                    paths = [str(arguments[k]) for k in PATH_FIELDS if arguments.get(k) is not None]
                    if name == "Glob" and arguments.get("pattern") is not None:
                        paths.append(str(arguments["pattern"]))
                    named = []
                    for value in paths:
                        named += [s for s in study_named(value) if s not in named]
                    if name in ("Grep", "Glob"):
                        root_text = str(arguments["path"]) if arguments.get("path") else ""
                        try:
                            base = os.path.realpath(os.path.join(root, root_text))
                        except (OSError, ValueError):
                            base = os.path.realpath(root)
                        scope = arguments.get("glob") if name == "Grep" else arguments.get("pattern")
                        if touches_study(base) and not confined(base, scope):
                            named.append("search root %s, not confined by its glob" % (root_text or "<worktree root>"))
                    if arguments.get("command") is not None:
                        named += [s for s in STUDY_CORPUS if s in str(arguments["command"]) and s not in named]
                    if named:
                        study_calls.append("%s: %s" % (name, ", ".join(named)))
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
if study_selected:
    print("transcript tool calls naming the study corpus: not checked (the study manifest is selected)")
else:
    print("transcript tool calls naming the study corpus (%s selected): %d %s" % (manifest, len(study_calls), study_calls[:5]))
print("transcript tool calls reading data/ outside the allowlist (selected bundle, chunk manifest, this run's outputs): %d %s" % (
    len(data_calls), data_calls[:5]))
print("transcript Read of the bundle by its exact selected path (%s): %d" % (bundle, bundle_reads))
print("transcript Read of other files the observer would credit to the bundle (%s):" % bundle_name,
      other_bundle_reads[:5])
if result is None:
    print("transcript result: MISSING")
else:
    print("transcript result:", result.get("subtype"), "| is_error", result.get("is_error"),
          "| turns", result.get("num_turns"), "| minutes", round((result.get("duration_ms") or 0) / 60000, 1),
          "| models used", list((result.get("modelUsage") or {}).keys()))
ok = (result is not None and result.get("subtype") == "success" and not result.get("is_error")
      and advisor == 0 and set(models) <= {sys.argv[2], "<synthetic>"} and not prior
      and not study_calls and not other_bundle_reads and not data_calls)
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
    # The gate's output file is checked before it is read: a gate that wrote nothing is not a pass (#6709).
    TRF_RC=$?
    TRF_OK=0
    [ $TRF_RC -eq 0 ] && [ -s "$TRF" ] && TRF_OK=1
    if [ $TRF_OK -ne 1 ]; then
      echo "transcript gate wrote no output to $TRF (exit $TRF_RC)"; echo "TRANSCRIPT: NOT OK"
    else
      cat "$TRF"
    fi
    for f in "$FULL" "$CORE" "data/d4d_concatenated/${METHOD}_core/$LABEL/${P}_coverage_receipt.yaml" \
             "data/d4d_concatenated/${METHOD}_core/$LABEL/${P}_reconciliation.md" \
             "data/d4d_concatenated/${METHOD}_core/$LABEL/${P}_provenance.yaml"; do
      if [ -s "$f" ]; then echo "file ok: $f ($(wc -c < "$f" | tr -d ' ') bytes)"; else echo "FILE MISSING: $f"; fi
    done
    echo "--- record inputs (the provenance record must name the selected source manifest, bundle and chunk manifest, and their bytes; #6667)"
    "$PY" -c "$RECORD_INPUTS_PY" "data/d4d_concatenated/${METHOD}_core/$LABEL/${P}_provenance.yaml" \
      "$MANIFEST" "$BUNDLE" "$CHUNKS" "$MANIFEST_SHA" "$B_SHA" "$C_SHA" 2>&1 | tail -8
    RECORD_INPUTS_RC=${PIPESTATUS[0]}
    echo "record_inputs_exit $RECORD_INPUTS_RC"
    if [ "$RECORD_INPUTS_RC" -ne 0 ]; then
      # A record of other inputs is not this selection's: no other record gate reads it or
      # writes into it (the observed annotation would), and the gates read FAIL.
      echo "record gates not run: the record does not name the selected inputs (validation, receipts, scope, the observed annotation, runs check, the render gate and the absolute-path search are skipped)"
    else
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
      if [ $TRF_OK -ne 1 ] || ! grep -q "^TRANSCRIPT: ok" "$TRF"; then
        # The observer credits a Read to the bundle by its basename, and the annotation writes what
        # it counted into the provenance record: a transcript the gate rejected is never measured
        # into the record (#6688).
        echo "observed annotation skipped: the transcript gate did not read ok, so nothing from this transcript was written into the provenance record"
        echo "observed_exit 1 (skipped: transcript gate not ok)"
      else
      echo "observer bundle (the exact selected path): $BUNDLE sha256 $B_SHA"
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
      fi
      echo "--- runs check --strict"
      RUNS=$("${D4D[@]}" runs check --method "$METHOD" --label "$LABEL" --project "$P" --strict 2>&1); RUNS_RC=$?
      printf '%s\n' "$RUNS" | grep -E "failing|satisfy|unverifiable|FAIL|✗" | head -6
      # `runs check` exits 0 when no run matches its filters, so the exit status alone would pass
      # a record it never selected: require exactly one checked run, as the assembled check does (#6673).
      if [ $RUNS_RC -eq 0 ] && ! printf '%s\n' "$RUNS" | grep -q "^1 run(s) checked, 1 subject to the requirement, 0 failing"; then
        echo "runs check did not report exactly one checked run for $P $LABEL"; RUNS_RC=9
      fi
      echo "runs_check_exit $RUNS_RC"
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
    fi
  } >> "$GATE" 2>&1
  # The gate file was opened before the launch; a gate run that wrote nothing into it stops the
  # replicate rather than read as a pass or a fail (#6695).
  [ -s "$GATE" ] || { say "$P STOP: the gate file $GATE is empty or could not be written"; exit 3; }
  if grep -q "TRANSCRIPT: ok" "$GATE" && ! grep -q "FILE MISSING" "$GATE" \
     && grep -q "^record_inputs_exit 0" "$GATE" \
     && grep -q "^validate_full_exit 0" "$GATE" && grep -q "^validate_core_exit 0" "$GATE" \
     && grep -q "^receipts_exit 0" "$GATE" && grep -q "^scope_exit 0" "$GATE" \
     && grep -q "^observed_exit 0" "$GATE" && grep -q "^runs_check_exit 0" "$GATE" \
     && grep -q "^render_gate_exit 0" "$GATE" && grep -q "^absolute_path_exit 0" "$GATE"; then
    echo "GATES: PASS" >> "$GATE" || { say "$P STOP: could not write the verdict into $GATE"; exit 3; }
    say "$P DONE gates PASS ($START -> $END)"; GATES_FAILED=0
  else
    echo "GATES: FAIL" >> "$GATE" || { say "$P STOP: could not write the verdict into $GATE"; exit 3; }
    say "$P DONE gates FAIL (see $GATE)"; GATES_FAILED=1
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
