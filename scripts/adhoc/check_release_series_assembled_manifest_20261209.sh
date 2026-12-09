#!/bin/bash
# check_release_series_assembled_manifest_20261209.sh
# Purpose: after the records of a release series run by run_release_series_manifest_20261209.sh
#   are copied by label from their launch worktrees into one tree (the data branch), rerun
#   there the record gates of that driver that do not need the transcript: schema validation
#   of the full and core record, receipts check --strict, scope check, runs check --strict and
#   the render gate. A record that passed in its launch worktree and fails here was changed by
#   the copy or depends on something the launch worktree had and the branch does not.
#   No model call; nothing under data/ is written.
#   Successor of check_release_series_assembled_20261125.sh, which is kept unchanged as the
#   record of the series it checked. That script hardcodes the study's corpus
#   (data/preprocessed/source_manifest.yaml, data/preprocessed/concatenated/<P>_preprocessed.txt
#   and data/preprocessed/chunks/<P>_chunks.yaml). Differences, and nothing else:
#     - a source manifest is required (D4D_SERIES_MANIFEST, no default; environment, as the
#       driver takes it and as this script takes its other options), refused on the driver's
#       terms: a repository-relative path to a regular file inside the worktree, not absolute,
#       without .. or an empty or . component, not a symlink;
#     - before any record is checked, each project's bundle and chunk manifest are derived
#       with the driver's own code (registry.select_manifest, Registry.bundle,
#       chunking.manifest_for; the calls d4d prompt render --manifest makes), run with the
#       given interpreter on this worktree's source; a project the manifest does not declare,
#       a derivation that fails, a derived path that is not relative to the worktree, or a
#       derived file that is missing or empty stops the check (exit 2); one line per project
#       names what was derived; the worktree is read at its physical path (W=$(pwd -P), as in
#       the driver) for the check that the manifest lies inside it;
#     - every d4d command here gets --manifest M: download scope its own option, receipts check
#       and runs check the root one (runs check has none of its own but reads the root
#       selection, through corpus.anchored, for the record directory); receipts check also gets
#       the derived bundle and chunk manifest. The driver's own runs check gate passes no
#       manifest; for a manifest at the worktree root, as source_manifest_2026-12.yaml is, both
#       anchor the record directory at the worktree root. The render gate is inline Python, not
#       a d4d command: it re-renders the specification the record carries and runs as before.
# Inputs:  <assembled worktree> <python of an environment with the project's dependencies>
#          <series> <model> <replicate count> <project> ...
#          Environment: D4D_SERIES_MANIFEST (required: the source manifest, relative to the
#          worktree, e.g. source_manifest_2026-12.yaml), D4D_SERIES_CONDITION (default
#          generic_v9), D4D_SERIES_METHOD (default claudecode_release).
# Outputs: one line per project naming its derived bundle and chunk manifest, then one line
#          per record and check on stdout, then a total; exit 0 when all pass.
# Serves:  the 2026-12 data release (source_manifest_2026-12.yaml). Refs #6665. Date: 2026-12-09.
set -u
W=${1:?assembled worktree}; PY=${2:?python}; SERIES=${3:?series}; MODEL=${4:?model}; REPS=${5:?replicates}; shift 5
[ $# -ge 1 ] || { echo "no projects given" >&2; exit 2; }
CONDITION=${D4D_SERIES_CONDITION:-generic_v9}
METHOD=${D4D_SERIES_METHOD:-claudecode_release}
# The source manifest is required, with no default, and refused on the driver's terms.
MANIFEST=${D4D_SERIES_MANIFEST:-}
[ -n "$MANIFEST" ] || { echo "STOP: no source manifest chosen: set D4D_SERIES_MANIFEST to the repository-relative path of the manifest the series read, e.g. source_manifest_2026-12.yaml (there is no default)"; exit 2; }
case "$MANIFEST" in /*) echo "STOP: D4D_SERIES_MANIFEST must be relative to the worktree, not absolute: $MANIFEST"; exit 2;; esac
case "/$MANIFEST/" in */../*) echo "STOP: D4D_SERIES_MANIFEST must not contain ..: $MANIFEST"; exit 2;; esac
case "/$MANIFEST/" in *//*|*/./*) echo "STOP: D4D_SERIES_MANIFEST must be written without empty or . components: $MANIFEST"; exit 2;; esac
case "$MANIFEST" in *[!A-Za-z0-9._/-]*) echo "STOP: D4D_SERIES_MANIFEST takes letters, digits, '.', '_', '-' and '/' only: $MANIFEST"; exit 2;; esac
cd "$W" || exit 2
W=$(pwd -P)
[ -e "$MANIFEST" ] || { echo "STOP: D4D_SERIES_MANIFEST names no file in the worktree: $MANIFEST"; exit 2; }
[ ! -L "$MANIFEST" ] && [ -f "$MANIFEST" ] || { echo "STOP: D4D_SERIES_MANIFEST must be a regular file, not a symlink or a directory: $MANIFEST"; exit 2; }
case "$(cd "$(dirname "$MANIFEST")" && pwd -P)/" in "$W"/*) ;; *) echo "STOP: D4D_SERIES_MANIFEST resolves outside the worktree: $MANIFEST"; exit 2;; esac
export PYTHONPATH="$W/src"
SRC=$("$PY" -c "import data_sheets_schema.api_runner as m; print(m.__file__)")
case "$SRC" in "$(pwd -P)"/*) ;; *) echo "STOP: the interpreter imports '$SRC', not this worktree"; exit 2;; esac
D4D=("$PY" -m data_sheets_schema.cli)
# Each project's bundle and chunk manifest, derived once with the driver's code (copied from
# run_release_series_manifest_20261209.sh unchanged), before any record is checked.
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
  DERIVED=$("$PY" -c "$DERIVE_PY" "$MANIFEST" "$P") \
    || { echo "STOP: $P: the source manifest $MANIFEST did not resolve its inputs (the reason is on stderr)"; exit 2; }
  BUNDLE=${DERIVED%%$'\t'*}; CHUNKS=${DERIVED#*$'\t'}
  [ -n "$BUNDLE" ] && [ -n "$CHUNKS" ] && [ "$BUNDLE" != "$DERIVED" ] \
    || { echo "STOP: $P: the derivation returned no bundle and chunk manifest"; exit 2; }
  [ -s "$BUNDLE" ] && [ -s "$CHUNKS" ] || { echo "STOP: $P: bundle or chunk manifest missing ($BUNDLE, $CHUNKS)"; exit 2; }
  echo "inputs $P: bundle $BUNDLE, chunk manifest $CHUNKS (derived from $MANIFEST)"
  BUNDLES+=("$BUNDLE"); CHUNK_MANIFESTS+=("$CHUNKS")
done
BAD=0; N=0
for REP in $(seq 1 "$REPS"); do
  LABEL="${SERIES}_${MODEL}-claudecode-${CONDITION//_/-}_rep${REP}"
  I=0
  for P in "$@"; do
    BUNDLE=${BUNDLES[$I]}; CHUNKS=${CHUNK_MANIFESTS[$I]}; I=$((I + 1))
    N=$((N + 1))
    FULL="data/d4d_concatenated/$METHOD/$LABEL/${P}_d4d.yaml"
    CORE="data/d4d_concatenated/${METHOD}_core/$LABEL/${P}_d4d_core.yaml"
    R=""
    "$PY" -c 'from linkml.validator.cli import cli; cli()' -s src/data_sheets_schema/schema/data_sheets_schema_all.yaml -C Dataset "$FULL" > /dev/null 2>&1; R="$R full=$?"
    "$PY" -c 'from linkml.validator.cli import cli; cli()' -s src/data_sheets_schema/schema/data_sheets_schema_core_all.yaml -C CoreDataset "$CORE" > /dev/null 2>&1; R="$R core=$?"
    RECEIPTS=$("${D4D[@]}" --manifest "$MANIFEST" receipts check --method "$METHOD" --label "$LABEL" \
      --project "$P" --bundle "$BUNDLE" --chunk-manifest "$CHUNKS" --strict 2>&1); R="$R receipts=$?"
    "${D4D[@]}" download scope --manifest "$MANIFEST" --project "$P" --check \
      --record "$FULL" --record "$CORE" --strict > /dev/null 2>&1; R="$R scope=$?"
    # `runs check` exits 0 when no run matches its filters (review 1 of PR 6349, F1), so the
    # exit code alone would pass a record it never selected: require that it checked one.
    RUNS=$("${D4D[@]}" --manifest "$MANIFEST" runs check --method "$METHOD" --label "$LABEL" --project "$P" --strict 2>&1); RUNS_RC=$?
    if [ $RUNS_RC -eq 0 ] && ! printf '%s\n' "$RUNS" | grep -q "^1 run(s) checked, 1 subject to the requirement, 0 failing"; then RUNS_RC=9; fi
    R="$R runs_check=$RUNS_RC"
    RENDER=$("$PY" -c "import sys; from data_sheets_schema import runs; s = runs.verify_request(sys.argv[1], sys.argv[2], sys.argv[3]); print(s[0]); sys.exit(0 if s[0] == 'match' else 1)" "$METHOD" "$LABEL" "$P" 2>&1 | tail -1); R="$R render=$RENDER"
    COUNTS=$(printf '%s\n' "$RECEIPTS" | grep -o 'chunks [0-9/]* reviewed.*slots [0-9/]* with a receipt' | head -1)
    case "$R" in " full=0 core=0 receipts=0 scope=0 runs_check=0 render=match") VERDICT=ok;; *) VERDICT=FAIL; BAD=$((BAD + 1));; esac
    echo "$VERDICT $P rep$REP:$R | $COUNTS"
  done
done
echo "records checked: $N; failing: $BAD"
[ "$BAD" -eq 0 ]
