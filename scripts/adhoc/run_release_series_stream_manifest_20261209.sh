#!/bin/bash
# run_release_series_stream_manifest_20261209.sh
# Purpose: run one replicate stream of a release series, one project at a time, through the
#   manifest-driven driver run_release_series_manifest_20261209.sh, taken from the directory
#   this script is in, with three rules the driver does not have because they span streams:
#     - a stop file, checked before every project, ends the stream cleanly;
#     - a budget check before every project (release_series_budget_manifest_20261209.py, beside this
#       script) creates that stop file when the series' estimated share of the account's weekly
#       Fable allowance would pass the limit, so no stream starts another project;
#     - a run that never got a model turn because the provider was overloaded (HTTP 529,
#       nothing written) is retried under the same label after its attempt files are moved
#       out as evidence, at most MAX_OVERLOAD_TRIES times, ten minutes apart. Any other
#       failure stops the stream; the driver already stops on a gate failure.
#   A series' first run (the canary) must go through the driver directly, not through this
#   stream: the budget check below scales its estimate from a finished run of the series, so on
#   a fresh series it writes the STOP file and the stream exits 0 before its first attempt
#   (inherited from the predecessor, and intended). Run the canary with the driver, then start
#   the streams (#6707).
#   No model call of its own. The series, model, effort, account and source manifest are
#   arguments or environment, as for the driver.
#   Successor of run_release_series_stream_20261125.sh, which is kept unchanged as the record
#   of the series it ran. Differences, and nothing else:
#     - the driver is run_release_series_manifest_20261209.sh from beside this script, not
#       scripts/adhoc/run_release_series_20261124.sh from the launch worktree, so a stream can
#       run against a worktree at an older commit that does not contain the new driver (for
#       example b6d582f53); the existence check and the account-line check read that file;
#     - D4D_SERIES_MANIFEST is required, with no default: unset, empty, or naming no file in
#       the launch worktree stops the stream (exit 2) before the state directory is created;
#       otherwise it is passed to the driver, which validates it in full and derives each
#       project's bundle and chunk manifest from it;
#     - the budget check is release_series_budget_manifest_20261209.py, which scales its
#       estimate from any finished run of the series; the predecessor's needed a finished
#       CHORUS run and so could never start a second run of a series without CHORUS;
#     - every project argument must match ^[A-Za-z0-9][A-Za-z0-9_]*$, and D4D_SERIES_DRY_RUN must
#       be unset or exactly 1 (the empty string is refused), both checked before the state
#       directory is created or anything is run (#6670, #6676);
#     - before the first budget check and the first launch, the whole project list goes through
#       the driver once in dry-run mode (D4D_SERIES_DRY_RUN=1, all projects in one call), so an
#       undeclared or unsafe project, an input outside the worktree or not current, or a pass
#       made from other inputs stops the stream before anything is spent (#6672); that dry run
#       writes the driver's dry-run files (instructions, specifications, launch records marked
#       DRY RUN and preflight logs) under .temp/launch, which a live run of the project replaces
#       or, for the logs, keeps beside its own;
#     - a project already passed is skipped only after the driver, in dry-run mode for that
#       project, has compared the pass's launch record with the current selection (#6671);
#     - D4D_MANIFEST is unset, as in the driver (#6673);
#     - with D4D_SERIES_DRY_RUN=1 the budget check is not run: nothing is launched, and a dry
#       run must not write the shared STOP file (#6676);
#     - the STOP file is read before the whole-list dry run, so a stopped stream audits,
#       renders and writes nothing (#6682);
#     - an attempt that the provider overloaded (529) before any model turn, left unarchived by
#       a stream that was interrupted, is archived before the whole-list dry run, by the code
#       the retry branch uses, so the dry run does not stop on its transcript (#6682); a dry-run
#       stream moves nothing and leaves such a project out of its dry run and its loop, saying
#       so. An archived attempt goes to the next free <P>-attempt<T> directory, so a restarted
#       stream never moves files into an earlier attempt's;
#     - a dry-run stream writes nothing to its state file (stream_rep<N>.state), which a live
#       stream of the same replicate may hold a reservation in and the budget check reads, and
#       does not create the state directory (#6683).
#     - the label's parts (series, model, effort, replicate, condition, method) are plain tokens
#       and the manifest is refused on the driver's terms (a regular file at the worktree root,
#       one path component, not a symlink), both before anything is moved or run (#6691);
#     - a dry-run stream that left a project out because an overloaded attempt awaits archiving
#       exits 3 after checking the rest, naming each such project: it validated nothing for them
#       (#6692);
#     - the budget check runs before every start, a retry after an overload included, the attempt
#       just archived being spend (#6693);
#     - the hashes of the manifest and of each project's bundle and chunk manifest, read from the
#       PREFLIGHT lines of the whole-list dry run, are written to a snapshot (live:
#       <state dir>/expected-inputs_rep<N>.txt; dry run: a file in the worktree's .temp/launch,
#       removed at the end, since a dry run writes nothing to the state directory) and passed to
#       every later driver invocation in D4D_SERIES_EXPECT_INPUTS, which refuses any difference
#       (#6690);
#     - an archive moves each attempt file on its own and fails on any move that fails or any file
#       left behind; the STOP file and the state file are written with their status read (#6695);
#     - a project given twice is refused before anything runs (#6696).
#   D4D_SERIES_DRY_RUN reaches the driver unchanged; D4D_SERIES_EXPECT_INPUTS is the stream's own
#   (a caller's value is dropped).
# Inputs:  <launch worktree> <series> <model> <effort> <replicate number> <state dir> <project> ...
#   Environment: D4D_SERIES_MANIFEST (required; the file name of the source manifest at the
#   launch worktree's root, e.g. source_manifest_2026-12.yaml, passed to the driver, which
#   refuses a nested one),
#   D4D_SERIES_CONFIG_DIR, D4D_SERIES_OAUTH_TOKEN and D4D_SERIES_DEFAULT_LOGIN (read by the
#   driver), D4D_SERIES_TREES (the launch worktrees of all streams, colon-separated, for the
#   budget check), and the budget check's calibration: D4D_BUDGET_BASE_PERCENT and
#   D4D_BUDGET_POINTS_PER_USD (both required) and D4D_BUDGET_ALREADY_COUNTED (optional); see
#   release_series_budget_manifest_20261209.py. Without the two required values, or with a value that
#   is not valid, the first budget check answers stop: this script then writes the stop file,
#   every stream ends at its next check, and the exit status is 0.
# Outputs: the driver's outputs in the worktree; <state dir>/stream_rep<N>.state and .log;
#   overload evidence under <state dir>/overload-attempts/rep<N>/<PROJECT>-attempt<T>/, which
#   release_series_budget_manifest_20261209.py reads as spend.
# Serves:  the 2026-12 data release (source_manifest_2026-12.yaml). Refs #6665. Date: 2026-12-09.
set -u
W=${1:?launch worktree}; SERIES=${2:?series}; MODEL=${3:?model}; EFFORT=${4:?effort}; REP=${5:?replicate}; STATE=${6:?state dir}; shift 6
[ $# -ge 1 ] || { echo "no projects given" >&2; exit 2; }
# Every project argument is a plain token before anything is built from it (#6670), and none is
# given twice (#6696).
SEEN=" "
for P in "$@"; do
  [[ "$P" =~ ^[A-Za-z0-9][A-Za-z0-9_]*$ ]] \
    || { echo "STOP: a project name takes letters, digits and '_', starting with a letter or digit, not '$P'" >&2; exit 2; }
  case "$SEEN" in
    *" $P "*) echo "STOP: the project $P is given more than once" >&2; exit 2;;
  esac
  SEEN="$SEEN$P "
done
# A dry run is asked for with exactly 1; any other value, the empty string included, is refused (#6676).
if [ -n "${D4D_SERIES_DRY_RUN+set}" ] && [ "$D4D_SERIES_DRY_RUN" != 1 ]; then
  echo "STOP: D4D_SERIES_DRY_RUN takes 1 or is left unset, not '$D4D_SERIES_DRY_RUN'" >&2; exit 2
fi
DRY_RUN=${D4D_SERIES_DRY_RUN:-}
unset D4D_MANIFEST
# The snapshot of audited inputs is this stream's own: the whole-list dry run below is not given
# the caller's (#6690).
unset D4D_SERIES_EXPECT_INPUTS
# The label's parts are plain tokens, as the driver requires, before anything is built from them
# or moved (#6691): recovery below builds paths from the series, the condition and the replicate.
CONDITION=${D4D_SERIES_CONDITION:-generic_v9}
METHOD=${D4D_SERIES_METHOD:-claudecode_release}
case "$SERIES$MODEL$EFFORT$REP$CONDITION$METHOD" in
  *[!A-Za-z0-9._-]*) echo "STOP: series, model, effort, replicate, condition and method take plain tokens (letters, digits, '.', '_', '-')" >&2; exit 2;;
esac
# The state directory is made absolute before use (#6708): the driver changes directory, so the
# snapshot path it is given must not depend on where this stream was started.
case "$STATE" in /*) ;; *) STATE="$PWD/$STATE";; esac
[ -d "$W" ] || { echo "STOP: the launch worktree is not a directory: $W" >&2; exit 2; }
W=$(cd "$W" && pwd -P) || exit 2
HERE=$(cd "$(dirname "$0")" && pwd -P); DRIVER="$HERE/run_release_series_manifest_20261209.sh"; [ -f "$DRIVER" ] || { echo "STOP: no driver beside this script ($DRIVER)" >&2; exit 2; }; grep -q '^\[ -n "$ACCOUNT_DIR$ACCOUNT_TOKEN" \] || \[ "${D4D_SERIES_DEFAULT_LOGIN:-}" = 1 \] || ' "$DRIVER" || { echo "STOP: the driver beside this script does not have the account check this runner relies on ($DRIVER)" >&2; exit 2; }
# The source manifest is required, with no default, and passed to the driver, which validates it in full.
MANIFEST=${D4D_SERIES_MANIFEST:-}
[ -n "$MANIFEST" ] || { echo "STOP: no source manifest chosen: set D4D_SERIES_MANIFEST to the path of the manifest this series reads, relative to the launch worktree, e.g. source_manifest_2026-12.yaml (there is no default)" >&2; exit 2; }
# Refused on the driver's terms before any recovery move (#6691): the name of a regular file at the
# worktree root, a single path component, not a symlink.
case "$MANIFEST" in /*) echo "STOP: D4D_SERIES_MANIFEST must be relative to the worktree, not absolute: $MANIFEST" >&2; exit 2;; esac
case "/$MANIFEST/" in */../*) echo "STOP: D4D_SERIES_MANIFEST must not contain ..: $MANIFEST" >&2; exit 2;; esac
case "/$MANIFEST/" in *//*|*/./*) echo "STOP: D4D_SERIES_MANIFEST must be written without empty or . components: $MANIFEST" >&2; exit 2;; esac
case "$MANIFEST" in *[!A-Za-z0-9._/-]*) echo "STOP: D4D_SERIES_MANIFEST takes letters, digits, '.', '_', '-' and '/' only: $MANIFEST" >&2; exit 2;; esac
case "$MANIFEST" in */*) echo "STOP: D4D_SERIES_MANIFEST must name a file at the worktree root (one path component, no /), not $MANIFEST" >&2; exit 2;; esac
[ -e "$W/$MANIFEST" ] || { echo "STOP: D4D_SERIES_MANIFEST names no file in the launch worktree: $MANIFEST" >&2; exit 2; }
[ ! -L "$W/$MANIFEST" ] && [ -f "$W/$MANIFEST" ] || { echo "STOP: D4D_SERIES_MANIFEST must be a regular file, not a symlink or a directory: $MANIFEST" >&2; exit 2; }
LABEL="${SERIES}_${MODEL}-claudecode-${CONDITION//_/-}_rep${REP}"
MAX_OVERLOAD_TRIES=4
say() { echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) stream rep$REP $*"; }
STOP="$STATE/STOP"
MINE="$STATE/stream_rep$REP.state"
# This stream's reservation, which the budget check reads. A dry run writes none, so it cannot
# erase the reservation of a live stream of the same replicate (#6683).
mark() {
  [ "$DRY_RUN" = 1 ] && return 0
  echo "$1" > "$MINE" || { say "STOP: cannot write $MINE"; exit 3; }
}
# The stop file, before anything else runs, the whole-list dry run included (#6682).
if [ -e "$STOP" ]; then say "STOP file present ($(head -c 200 "$STOP")); not starting"; exit 0; fi
# True when the transcript ends in a 529 result and holds no message from the model itself.
overloaded_before_any_turn() {
  /usr/bin/python3 - "$1" "$MODEL" <<'PYCHECK'
import json, sys
status, turns = None, 0
for line in open(sys.argv[1], encoding="utf-8"):
    try:
        event = json.loads(line)
    except ValueError:
        continue
    if not isinstance(event, dict):
        continue
    if event.get("type") == "assistant" and (event.get("message") or {}).get("model") == sys.argv[2]:
        turns += 1
    if event.get("type") == "result":
        status = event.get("api_error_status")
sys.exit(0 if status == 529 and turns == 0 else 1)
PYCHECK
}
# True when project $1 has, under this label, a transcript overloaded before any model turn and
# neither record: the attempt the retry branch below archives and retries.
recoverable_overload() {
  local stream="$W/.temp/launch/transcripts/$LABEL/${1}.stream.jsonl"
  [ -e "$stream" ] && overloaded_before_any_turn "$stream" \
    && [ ! -e "$W/data/d4d_concatenated/$METHOD/$LABEL/${1}_d4d.yaml" ] \
    && [ ! -e "$W/data/d4d_concatenated/${METHOD}_core/$LABEL/${1}_d4d_core.yaml" ]
}
# Moves project $1's attempt files (launch files, gate file, transcript) into the next free
# <state dir>/overload-attempts/rep<N>/<P>-attempt<T>, named in ARCHIVED; fails when they could
# not all be moved. The retry branch and the archiving before the dry run both use it (#6682).
archive_overload_attempt() {
  local T=1
  while [ -e "$STATE/overload-attempts/rep$REP/${1}-attempt$T" ]; do T=$((T + 1)); done
  ARCHIVED="$STATE/overload-attempts/rep$REP/${1}-attempt$T"
  mkdir -p "$ARCHIVED" || return 1
  # Every file is moved on its own and its status read (#6695): a move that fails stops the
  # archive, and none of the project's attempt files may be left behind.
  local f
  for f in "$W/.temp/launch/${1}_${LABEL}".* "$W/.temp/launch/gates/${1}_${LABEL}.txt" \
           "$W/.temp/launch/transcripts/$LABEL/${1}".*; do
    if [ -e "$f" ] || [ -L "$f" ]; then mv "$f" "$ARCHIVED"/ || return 1; fi
  done
  for f in "$W/.temp/launch/${1}_${LABEL}".* "$W/.temp/launch/gates/${1}_${LABEL}.txt" \
           "$W/.temp/launch/transcripts/$LABEL/${1}".*; do
    if [ -e "$f" ] || [ -L "$f" ]; then return 1; fi
  done
  return 0
}
# An overloaded attempt an interrupted stream left behind would stop the whole-list dry run on
# its transcript (#6682): a live stream archives it first, as the retry branch would have; a dry
# run moves nothing and leaves the project out.
CHECKED=(); UNVALIDATED=()
for P in "$@"; do
  if recoverable_overload "$P"; then
    if [ "$DRY_RUN" = 1 ]; then
      say "$P: an attempt overloaded (529) before any model turn awaits archiving; a dry run moves nothing, so $P is not checked (a live stream archives it, then checks and runs $P)"
      UNVALIDATED+=("$P")
      continue
    fi
    archive_overload_attempt "$P" || { say "$P: could not move the overloaded attempt's files; stopping"; exit 3; }
    say "$P: an attempt overloaded (529) before any model turn, left by an earlier stream; attempt files kept in $ARCHIVED"
  fi
  CHECKED+=("$P")
done
# The whole list, before the first budget check and the first launch (#6672): the driver in
# dry-run mode checks every project's name, declaration, inputs and audit, and any earlier pass,
# and launches nothing.
if [ ${#CHECKED[@]} -gt 0 ]; then
  say "checking the project list with the driver in dry-run mode: ${CHECKED[*]}"
  LIST_OUT=$(D4D_SERIES_DRY_RUN=1 D4D_SERIES_MANIFEST="$MANIFEST" bash "$DRIVER" "$W" "$SERIES" "$MODEL" "$EFFORT" "$REP" "${CHECKED[@]}"); VRC=$?
  printf '%s\n' "$LIST_OUT"
  if [ $VRC -ne 0 ]; then
    say "the project list did not pass the driver's dry run (exit $VRC); no project started"
    [ $VRC -eq 2 ] && exit 2
    exit 3
  fi
  # The hashes that dry run audited, read from its PREFLIGHT lines, are what every later driver
  # invocation must find (#6690): a manifest and inputs updated between projects would otherwise
  # give one label records of two revisions, each passing every gate against its own.
  SNAP_BODY=""; PRE_RE='^[^ ]+ rep[^ ]+ ([A-Za-z0-9_]+) PREFLIGHT ok: bundle (.+), chunk manifest (.+) \(bundle sha256 ([0-9a-f]{64}), chunk manifest sha256 ([0-9a-f]{64}), source manifest sha256 ([0-9a-f]{64})\)$'
  MANIFEST_SNAP_SHA=""
  for P in "${CHECKED[@]}"; do
    FOUND=0
    while IFS= read -r LINE; do
      if [[ "$LINE" =~ $PRE_RE ]] && [ "${BASH_REMATCH[1]}" = "$P" ]; then
        FOUND=1; MANIFEST_SNAP_SHA=${BASH_REMATCH[6]}
        SNAP_BODY="$SNAP_BODY$(printf 'bundle\t%s\t%s\t%s\nchunks\t%s\t%s\t%s' "$P" "${BASH_REMATCH[2]}" "${BASH_REMATCH[4]}" "$P" "${BASH_REMATCH[3]}" "${BASH_REMATCH[5]}")"$'\n'
      fi
    done <<< "$LIST_OUT"
    [ $FOUND -eq 1 ] || { say "$P: the driver's dry run reported no audited inputs for $P; no project started"; exit 3; }
  done
  SNAP_BODY=$(printf 'manifest\t%s\t%s\n' "$MANIFEST" "$MANIFEST_SNAP_SHA")$'\n'"$SNAP_BODY"
fi
if [ "$DRY_RUN" != 1 ]; then mkdir -p "$STATE" || exit 2; fi
if [ -n "${SNAP_BODY:-}" ]; then
  # A dry-run stream writes nothing to its state directory (#6683): its snapshot is a file beside
  # the driver's own dry-run files, removed when the stream ends.
  if [ "$DRY_RUN" = 1 ]; then
    SNAP="$W/.temp/launch/$LABEL.expected-inputs.$$.txt"; trap 'rm -f "$SNAP"' EXIT
  else
    SNAP="$STATE/expected-inputs_rep$REP.txt"
  fi
  printf '%s' "$SNAP_BODY" > "$SNAP" || { say "STOP: cannot write $SNAP"; exit 3; }
  export D4D_SERIES_EXPECT_INPUTS="$SNAP"
fi
IFS=: read -r -a TREES <<< "${D4D_SERIES_TREES:-$W}"
mark idle

# Whether the series may start another run of $1 (#6693): the budget check, before every start,
# a retry after an overload included. On stop, writes the shared STOP file and returns 1.
budget_check() {
  if [ "$DRY_RUN" = 1 ]; then
    # Nothing is launched in a dry run, so it neither spends nor writes the shared STOP file (#6676).
    say "budget: not checked (D4D_SERIES_DRY_RUN=1)"; return 0
  fi
  BUDGET=$(/usr/bin/python3 "$HERE/release_series_budget_manifest_20261209.py" --series "$SERIES" --model "$MODEL" \
             --condition "$CONDITION" --state-dir "$STATE" --next "$1" --rep "$REP" "${TREES[@]}"); BRC=$?
  say "budget: $BUDGET"
  if [ $BRC -ne 0 ]; then
    echo "budget check before $1 of rep$REP: $BUDGET" > "$STOP" || { say "STOP: cannot write $STOP"; exit 3; }
    say "budget stop written; not starting $1"; mark idle; return 1
  fi
}

for P in "$@"; do
  if [ -e "$STOP" ]; then say "STOP file present ($(head -c 200 "$STOP")); not starting $P"; mark idle; exit 0; fi
  if [ "$DRY_RUN" = 1 ] && recoverable_overload "$P"; then
    say "$P: not checked (an overloaded attempt awaits archiving by a live stream)"; continue
  fi
  FULL="$W/data/d4d_concatenated/$METHOD/$LABEL/${P}_d4d.yaml"
  GATE="$W/.temp/launch/gates/${P}_${LABEL}.txt"
  if [ -s "$FULL" ] && [ -e "$GATE" ] && grep -q "^GATES: PASS" "$GATE"; then
    # Reused only for the inputs it was made from (#6671): the driver, in dry-run mode for this
    # project, compares the pass's launch record with the current selection and stops if they differ.
    D4D_SERIES_DRY_RUN=1 D4D_SERIES_MANIFEST="$MANIFEST" bash "$DRIVER" "$W" "$SERIES" "$MODEL" "$EFFORT" "$REP" "$P" \
      || { say "$P passed under this label, but not on the selected inputs (see the driver's message above); stream stops here"; exit 3; }
    say "$P already passed; skipping"; continue
  fi
  budget_check "$P" || exit 0
  TRY=1
  while :; do
    mark "running $P"
    say "$P attempt $TRY"
    D4D_SERIES_MANIFEST="$MANIFEST" bash "$DRIVER" "$W" "$SERIES" "$MODEL" "$EFFORT" "$REP" "$P"; RC=$?
    mark idle
    [ $RC -eq 0 ] && break
    # Overloaded before any model turn: a 529 result, no message from the model, nothing written.
    # A dry run launches nothing and so never archives.
    if [ "$DRY_RUN" != 1 ] && recoverable_overload "$P" && [ $TRY -lt $MAX_OVERLOAD_TRIES ]; then
      archive_overload_attempt "$P" || { say "$P: could not move the overloaded attempt's files; stopping"; exit 3; }
      say "$P: provider overloaded (529) before any model turn; attempt files kept in $ARCHIVED; retrying in 10 minutes"
      TRY=$((TRY + 1)); sleep 600
      if [ -e "$STOP" ]; then say "STOP file present; not retrying $P"; exit 0; fi
      # The retry is a start like any other: the attempt just archived is spend (#6693).
      budget_check "$P" || exit 0
      continue
    fi
    say "$P: driver exit $RC; stream stops here (see $GATE)"
    exit 3
  done
done
if [ ${#UNVALIDATED[@]} -gt 0 ]; then
  say "DRY RUN INCOMPLETE: not validated, because an overloaded attempt awaits archiving by a live stream: ${UNVALIDATED[*]}"
  exit 3
fi
say "ALL PROJECTS OF THIS STREAM FINISHED"
