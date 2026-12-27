#!/bin/bash
# Purpose: run the tests that read the committed corpus in each correction checkout, one after another
#   (pull requests for issues 7188, 7173 and 7187).
# Inputs: PYTHON OUTDIR CHECKOUT...   Outputs: OUTDIR/<checkout name>.log. Date: 2026-12-26.
set -u
PY=$1; OUT=$2; shift 2
for w in "$@"; do
  n=$(basename "$w"); cd "$w" || exit 2
  files=$(grep -rlE "claudecode_release|CONCAT_DIR|d4d_concatenated|canonical_runs|report_claims_origins|evaluation_instruments|pytest.mark.corpus" tests --include='test_*.py' | grep -vE 'test_native_|test_installed_wheel')
  PYTHONPATH=$w/src PYTHONDONTWRITEBYTECODE=1 nice -n 10 "$PY" -m pytest -q -n 4 -p no:cacheprovider --basetemp="$OUT/bt-$n" $files > "$OUT/$n.log" 2>&1
  echo "$(date -u +%FT%TZ) $n exit $? $(tail -1 "$OUT/$n.log")"
done
