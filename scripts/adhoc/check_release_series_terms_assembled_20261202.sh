#!/bin/bash
# check_release_series_terms_assembled_20261202.sh
# Purpose: after the records of a release series are copied by label from their launch
#   worktrees into one tree (the data branch), rerun there the record gates of
#   run_release_series_terms_20261202.sh that do not need the transcript: schema validation of the
#   full and core record, receipts check --strict, scope check, runs check --strict and the
#   render gate. A record that passed in its launch worktree and fails here was changed by
#   the copy or depends on something the launch worktree had and the branch does not.
#   Require the saved version-1 specifications and retained policy/index files at
#   their original relative paths. Each final pair receives a fresh check-spec JSON
#   receipt; a historical v0 specification cannot pass. No model call; nothing under
#   data/ is written. The historical assembled checker remains unchanged.
# Inputs:  <assembled worktree> <python of an environment with the project's dependencies>
#          <series> <model> <replicate count> <profile> <retained relative policy JSON>
#          <policy SHA256> <fresh relative receipt directory> <project> ...
#          Environment: D4D_SERIES_CONDITION (default generic_v9), D4D_SERIES_METHOD (default
#          claudecode_release).
# Outputs: preflight JSON, per-record term JSON/logs under the fresh receipt directory;
#          one line per record/check on stdout, then a total; exit 0 only when all pass.
# Serves: issue 6512; offline release assembly acceptance. Date: 2026-12-02.
set -u
W=${1:?assembled worktree}; PY=${2:?python}; SERIES=${3:?series}; MODEL=${4:?model}; REPS=${5:?replicates}
TERM_PROFILE=${6:?explicit profile}; TERM_POLICY=${7:?retained relative term policy}; TERM_SHA=${8:?policy SHA256}
TERM_OUTPUT=${9:?fresh relative receipt directory}; shift 9
[ $# -ge 1 ] || { echo "no projects given" >&2; exit 2; }
CONDITION=${D4D_SERIES_CONDITION:-generic_v9}
METHOD=${D4D_SERIES_METHOD:-claudecode_release}
case "$SERIES$MODEL$CONDITION$METHOD$TERM_PROFILE" in *[!A-Za-z0-9._-]*) echo "series, model, condition, method and profile take plain tokens" >&2; exit 2;; esac
case "$REPS" in ""|*[!0-9]*) echo "replicates must be a positive integer" >&2; exit 2;; esac
[ "$REPS" -gt 0 ] || { echo "replicates must be positive" >&2; exit 2; }
for P in "$@"; do
  case "$P" in ""|.|..|*[!A-Za-z0-9._-]*) echo "projects take nonempty plain tokens" >&2; exit 2;; esac
done
cd "$W" || exit 2
W=$(pwd -P)
export PYTHONPATH="$W/src"
SRC=$("$PY" -c "import data_sheets_schema.api_runner as m; print(m.__file__)")
case "$SRC" in "$(pwd -P)"/*) ;; *) echo "STOP: the interpreter imports '$SRC', not this worktree"; exit 2;; esac
D4D=("$PY" -m data_sheets_schema.cli)
"$PY" - "$TERM_POLICY" "$TERM_OUTPUT" <<'PYPATHS'
from pathlib import Path
import sys
root = Path.cwd().resolve()
for raw in sys.argv[1:]:
    path = Path(raw)
    if (not raw or path.is_absolute() or ".." in path.parts or str(path) != raw
            or not path.resolve().is_relative_to(root)):
        raise SystemExit("STOP: term policy and receipt directory must be relative paths inside the assembled worktree")
output = Path(sys.argv[2])
if output.exists() or output.is_symlink():
    raise SystemExit("STOP: term receipt directory already exists; choose a fresh directory")
PYPATHS
[ $? -eq 0 ] || exit 2
mkdir -p "$(dirname "$TERM_OUTPUT")" || exit 2
mkdir "$TERM_OUTPUT" || exit 2
"${D4D[@]}" terms preflight --policy "$TERM_POLICY" --policy-sha256 "$TERM_SHA" \
    --profile "$TERM_PROFILE" --output "$TERM_OUTPUT/preflight.json" \
  || { echo "STOP: assembled term authority preflight failed" >&2; exit 2; }
[ -s "$TERM_OUTPUT/preflight.json" ] || { echo "STOP: no preflight receipt" >&2; exit 2; }
BAD=0; N=0
for REP in $(seq 1 "$REPS"); do
  LABEL="${SERIES}_${MODEL}-claudecode-${CONDITION//_/-}_rep${REP}"
  for P in "$@"; do
    N=$((N + 1))
    FULL="data/d4d_concatenated/$METHOD/$LABEL/${P}_d4d.yaml"
    CORE="data/d4d_concatenated/${METHOD}_core/$LABEL/${P}_d4d_core.yaml"
    SPEC=".temp/launch/${P}_${LABEL}.render_spec.json"
    TERM_RECEIPT="$TERM_OUTPUT/${P}_${LABEL}.term_conformance.json"
    BUNDLE="data/preprocessed/concatenated/${P}_preprocessed.txt"
    CHUNKS="data/preprocessed/chunks/${P}_chunks.yaml"
    R=""
    # Explicit invocation authority must equal the spec's retained compact pin;
    # neither an unrelated policy nor a historical v0 spec may satisfy this gate.
    "$PY" - "$SPEC" "$TERM_POLICY" "$TERM_SHA" "$TERM_PROFILE" > "$TERM_OUTPUT/${P}_${LABEL}.terms.log" 2>&1 <<'PYSPEC'
from pathlib import Path
import sys
from data_sheets_schema.term_conformance import _json, MAX_CAPTURE_BYTES
path, policy, digest, profile = sys.argv[1:]
value = _json(Path(path).read_bytes(), MAX_CAPTURE_BYTES, "assembled rendering specification")
if (type(value.get("term_conformance_version")) is not int
        or value["term_conformance_version"] != 1
        or value.get("profile") != profile
        or value.get("term_conformance_policy") != {"path": policy, "sha256": digest}):
    raise SystemExit("STOP: assembled specification does not bind the selected version-1 term authority")
PYSPEC
    TERM_RC=$?
    if [ "$TERM_RC" -eq 0 ]; then
      "${D4D[@]}" terms check-spec --render-spec "$SPEC" --project "$P" --method "$METHOD" \
        --label "$LABEL" --output "$TERM_RECEIPT" >> "$TERM_OUTPUT/${P}_${LABEL}.terms.log" 2>&1
      TERM_RC=$?
      [ -s "$TERM_RECEIPT" ] || TERM_RC=9
    fi
    "$PY" -c 'from linkml.validator.cli import cli; cli()' -s src/data_sheets_schema/schema/data_sheets_schema_all.yaml -C Dataset "$FULL" > /dev/null 2>&1; R="$R full=$?"
    "$PY" -c 'from linkml.validator.cli import cli; cli()' -s src/data_sheets_schema/schema/data_sheets_schema_core_all.yaml -C CoreDataset "$CORE" > /dev/null 2>&1; R="$R core=$?"
    RECEIPTS=$("${D4D[@]}" --manifest data/preprocessed/source_manifest.yaml receipts check --method "$METHOD" --label "$LABEL" \
      --project "$P" --bundle "$BUNDLE" --chunk-manifest "$CHUNKS" --strict 2>&1); R="$R receipts=$?"
    "${D4D[@]}" download scope --manifest data/preprocessed/source_manifest.yaml --project "$P" --check \
      --record "$FULL" --record "$CORE" --strict > /dev/null 2>&1; R="$R scope=$?"
    # `runs check` exits 0 when no run matches its filters (review 1 of PR 6349, F1), so the
    # exit code alone would pass a record it never selected: require that it checked one.
    RUNS=$("${D4D[@]}" runs check --method "$METHOD" --label "$LABEL" --project "$P" --strict 2>&1); RUNS_RC=$?
    if [ $RUNS_RC -eq 0 ] && ! printf '%s\n' "$RUNS" | grep -q "^1 run(s) checked, 1 subject to the requirement, 0 failing"; then RUNS_RC=9; fi
    R="$R runs_check=$RUNS_RC"
    RENDER=$("$PY" -c "import sys; from data_sheets_schema import runs; s = runs.verify_request(sys.argv[1], sys.argv[2], sys.argv[3]); print(s[0]); sys.exit(0 if s[0] == 'match' else 1)" "$METHOD" "$LABEL" "$P" 2>&1 | tail -1); R="$R render=$RENDER"
    R="$R terms=$TERM_RC"
    COUNTS=$(printf '%s\n' "$RECEIPTS" | grep -o 'chunks [0-9/]* reviewed.*slots [0-9/]* with a receipt' | head -1)
    case "$R" in " full=0 core=0 receipts=0 scope=0 runs_check=0 render=match terms=0") VERDICT=ok;; *) VERDICT=FAIL; BAD=$((BAD + 1));; esac
    echo "$VERDICT $P rep$REP:$R | $COUNTS"
  done
done
echo "records checked: $N; failing: $BAD"
[ "$BAD" -eq 0 ]
