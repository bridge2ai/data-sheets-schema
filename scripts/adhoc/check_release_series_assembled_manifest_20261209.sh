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
#       terms: the name of a regular file at the worktree root, a single path component, not
#       absolute, without .. or an empty or . component, not a symlink. A nested manifest is
#       refused, as the driver refuses it (#6680): the package anchors its inputs and its record
#       directory at the manifest's own directory, which the driver never launches with;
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
#       manifest; for a manifest at the worktree root, the only kind either script accepts,
#       both anchor the record directory at the worktree root. The render gate is inline Python,
#       not a d4d command: it re-renders the specification the record carries and runs as before;
#     - every project argument must match ^[A-Za-z0-9][A-Za-z0-9_]*$, checked before any path
#       is built from it or any file opened (#6670), and none may be given twice (#6696);
#     - the interpreter's import of the package must be a physical file below the physical src of
#       the worktree, not a string prefix of its path (#6694);
#     - the derivation resolves the manifest, the bundle and the chunk manifest to their
#       physical targets, which must lie inside the worktree's physical root; a derived
#       absolute path that resolves inside is spelled relative to the root (#6668; the same
#       code as the driver's);
#     - before any other gate of a record, the record's provenance (inputs.source_manifest,
#       inputs.bundle_path with bundle_md5 and/or bundle_sha256, inputs.chunks) must name the
#       selected source manifest, bundle and chunk manifest and carry their hashes; otherwise
#       the record FAILs with the mismatch named (inputs=1) and none of its other gates runs
#       (#6667; the same code as the driver's gate); a selected file that resolves outside the
#       worktree is such a mismatch too (#6685);
#     - D4D_MANIFEST is unset, so neither the gates given --manifest nor the render gate, which
#       takes none, can read the caller's selection (#6673). This check reads no transcript, so
#       the driver's transcript gate on study-corpus paths (#6669) has no counterpart here.
# Inputs:  <assembled worktree> <python of an environment with the project's dependencies>
#          <series> <model> <replicate count> <project> ...
#          Environment: D4D_SERIES_MANIFEST (required: the file name of the source manifest at
#          the worktree root, e.g. source_manifest_2026-12.yaml), D4D_SERIES_CONDITION (default
#          generic_v9), D4D_SERIES_METHOD (default claudecode_release).
# Outputs: one line per project naming its derived bundle and chunk manifest, then one line
#          per record and check on stdout, then a total; exit 0 when all pass.
# Serves:  the 2026-12 data release (source_manifest_2026-12.yaml). Refs #6665. Date: 2026-12-09.
set -u
W=${1:?assembled worktree}; PY=${2:?python}; SERIES=${3:?series}; MODEL=${4:?model}; REPS=${5:?replicates}; shift 5
[ $# -ge 1 ] || { echo "no projects given" >&2; exit 2; }
# Every project argument is a plain token before anything is built from it (#6670).
SEEN=" "
for P in "$@"; do
  [[ "$P" =~ ^[A-Za-z0-9][A-Za-z0-9_]*$ ]] \
    || { echo "STOP: a project name takes letters, digits and '_', starting with a letter or digit, not '$P'"; exit 2; }
  case "$SEEN" in
    *" $P "*) echo "STOP: the project $P is given more than once"; exit 2;;
  esac
  SEEN="$SEEN$P "
done
unset D4D_MANIFEST
CONDITION=${D4D_SERIES_CONDITION:-generic_v9}
METHOD=${D4D_SERIES_METHOD:-claudecode_release}
# The source manifest is required, with no default, and refused on the driver's terms.
MANIFEST=${D4D_SERIES_MANIFEST:-}
[ -n "$MANIFEST" ] || { echo "STOP: no source manifest chosen: set D4D_SERIES_MANIFEST to the repository-relative path of the manifest the series read, e.g. source_manifest_2026-12.yaml (there is no default)"; exit 2; }
case "$MANIFEST" in /*) echo "STOP: D4D_SERIES_MANIFEST must be relative to the worktree, not absolute: $MANIFEST"; exit 2;; esac
case "/$MANIFEST/" in */../*) echo "STOP: D4D_SERIES_MANIFEST must not contain ..: $MANIFEST"; exit 2;; esac
case "/$MANIFEST/" in *//*|*/./*) echo "STOP: D4D_SERIES_MANIFEST must be written without empty or . components: $MANIFEST"; exit 2;; esac
case "$MANIFEST" in *[!A-Za-z0-9._/-]*) echo "STOP: D4D_SERIES_MANIFEST takes letters, digits, '.', '_', '-' and '/' only: $MANIFEST"; exit 2;; esac
case "$MANIFEST" in */*) echo "STOP: D4D_SERIES_MANIFEST must name a file at the worktree root (one path component, no /), not $MANIFEST: the package anchors a nested manifest's inputs and outputs elsewhere"; exit 2;; esac
cd "$W" || exit 2
W=$(pwd -P)
[ -e "$MANIFEST" ] || { echo "STOP: D4D_SERIES_MANIFEST names no file in the worktree: $MANIFEST"; exit 2; }
[ ! -L "$MANIFEST" ] && [ -f "$MANIFEST" ] || { echo "STOP: D4D_SERIES_MANIFEST must be a regular file, not a symlink or a directory: $MANIFEST"; exit 2; }
case "$(cd "$(dirname "$MANIFEST")" && pwd -P)/" in "$W"/*) ;; *) echo "STOP: D4D_SERIES_MANIFEST resolves outside the worktree: $MANIFEST"; exit 2;; esac
export PYTHONPATH="$W/src"
# The module's physical file must lie below the physical src of this worktree (#6694): a string
# prefix would accept a symlinked source or a stale copy installed inside the worktree's .venv.
SRC=$("$PY" -c "import os, data_sheets_schema.api_runner as m; print(os.path.realpath(m.__file__))")
case "$SRC" in "$W/src/"*) ;; *) echo "STOP: the interpreter imports '$SRC', not the source of this worktree ($W/src)"; exit 2;; esac
D4D=("$PY" -m data_sheets_schema.cli)
# Each project's bundle and chunk manifest, derived once with the driver's code (copied from
# run_release_series_manifest_20261209.sh unchanged), before any record is checked; the worktree
# is the working directory, as the code requires.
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
# The record's inputs against the selection (#6667), copied from the driver unchanged and run
# before any other gate of a record; given no audited sha256, it compares with the files here.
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
    named = path if isinstance(path, str) and os.path.isabs(path) else None
    if isinstance(path, str) and path.startswith("~"):
        from data_sheets_schema.provenance import recorded_input_path
        named = recorded_input_path(path)
        named = str(named) if named is not None and named.is_absolute() else None
    if not (isinstance(path, str) and (path == want or (named is not None
            and os.path.realpath(named) == os.path.realpath(want)))):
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
    # First the record's own inputs (#6667): a record made from another corpus is not checked further.
    INPUTS=$("$PY" -c "$RECORD_INPUTS_PY" "data/d4d_concatenated/${METHOD}_core/$LABEL/${P}_provenance.yaml" \
               "$MANIFEST" "$BUNDLE" "$CHUNKS" 2>&1); INPUTS_RC=$?
    if [ $INPUTS_RC -ne 0 ]; then
      BAD=$((BAD + 1))
      echo "FAIL $P rep$REP: inputs=$INPUTS_RC (no other gate run: the record does not name the selected inputs)"
      printf '%s\n' "$INPUTS" | grep -v '^$' | head -8 | sed 's/^/  /'
      continue
    fi
    R=" inputs=0"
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
    case "$R" in " inputs=0 full=0 core=0 receipts=0 scope=0 runs_check=0 render=match") VERDICT=ok;; *) VERDICT=FAIL; BAD=$((BAD + 1));; esac
    echo "$VERDICT $P rep$REP:$R | $COUNTS"
  done
done
echo "records checked: $N; failing: $BAD"
[ "$BAD" -eq 0 ]
