#!/bin/bash
# release_offline_checks_20261217.sh
# Purpose: the free, offline checks for one project of a release-series launch on a standalone source
#   manifest, run before any launch word: input derivation and hashes (the driver's own package calls),
#   download audit-bundles --strict, bundle chunk --check --strict, api prompts check --strict, the
#   scope declaration, and a render of the generic_v9 instruction under a throwaway label written
#   outside the checkout, for any project the manifest declares. Self-contained: it depends on no
#   other script (the per-project version first used for VOICE_PEDIATRIC was never committed).
# Inputs: $1 checkout, $2 output directory (outside the checkout; a relative one is taken from the
#   caller's working directory and made absolute before anything runs), $3 project, $4 manifest
#   file name at the checkout root, $5 throwaway label for the render. Environment:
#   D4D_CHECK_PYTHON (required), a Python with the project's dependencies, for example the primary
#   checkout's .venv/bin/python; it runs with PYTHONPATH=<checkout>/src (no install, no account,
#   no model call, no network).
# Outputs: $2/offline_checks.txt, $2/render/{instruction.md,render_spec.json,render.err}.
# Serves: PR 7035, the offline checks of a CHORUS run on source_manifest_2026-12_chorus.yaml before
#   any launch word; issue 7054 (provenance), the relative-directory nit of issue 7049 and issue 7115
#   (an output directory reaching the checkout through a symlink is refused before anything is
#   created). Date: 2026-12-17, amended 2026-12-18.
set -u
W=${1:?checkout}; OUT=${2:?outdir}; P=${3:?project}; M=${4:?manifest}; LABEL=${5:?label}
PY=${D4D_CHECK_PYTHON:?set D4D_CHECK_PYTHON to a Python that has the project dependencies}
case "$OUT" in /*) ;; *) OUT="$PWD/$OUT";; esac        # relative to the caller, not to the checkout
W=$(cd "$W" && pwd -P) || exit 2
case "$OUT/" in "$W"/*) echo "STOP: the output directory $OUT is inside the checkout $W" >&2; exit 2;; esac
# Before creating anything (issue 7115): resolve the nearest existing ancestor physically, so that a
# path reaching the checkout through a symlink is refused, and test it with the part still to create.
A=$OUT; REST=
while [ ! -d "$A" ]; do
  if [ -L "$A" ]; then echo "STOP: $A is a symlink that does not lead to a directory" >&2; exit 2; fi
  REST="/$(basename "$A")$REST"; A=$(dirname "$A")
done
case "$REST/" in */../*|*/./*) echo "STOP: the part of $OUT still to create contains . or .." >&2; exit 2;; esac
A=$(cd "$A" && pwd -P) || exit 2
case "${A%/}$REST/" in "$W"/*) echo "STOP: the output directory $OUT is inside the checkout $W (physically ${A%/}$REST)" >&2; exit 2;; esac
mkdir -p "$OUT/render" || exit 2
OUT=$(cd "$OUT" && pwd -P) || exit 2
case "$OUT/" in "$W"/*) echo "STOP: the output directory $OUT is inside the checkout $W" >&2; exit 2;; esac
cd "$W" || exit 2
export PYTHONPATH="$W/src" PYTHONDONTWRITEBYTECODE=1; unset D4D_MANIFEST
D4D=("$PY" -m data_sheets_schema.cli)
{
  echo "checkout $(git rev-parse HEAD) clean=$([ -z "$(git status --porcelain)" ] && echo yes || echo no)"
  echo "--- derivation (package resolution, as the driver does)"
  "$PY" - "$M" "$P" > "$OUT/derivation.txt" <<'PY'
import sys, hashlib, pathlib
from data_sheets_schema.registry import select_manifest, load_registry
from data_sheets_schema.chunking import manifest_for
m, p = sys.argv[1], sys.argv[2]
sel = select_manifest(p, None, pathlib.Path(m))   # the driver's own calls (run_release_series_manifest_20261209.sh)
b = load_registry(sel).bundle(p)
c = manifest_for(b, source_manifest=sel)
for label, path in (("manifest", m), ("bundle", b), ("chunk manifest", c)):
    path = pathlib.Path(path)
    print(f"{label}: {path} bytes {path.stat().st_size} sha256 {hashlib.sha256(path.read_bytes()).hexdigest()}")
PY
  echo "derivation_exit $?"
  cat "$OUT/derivation.txt"
  B=$(sed -n 's/^bundle: \(.*\) bytes .*/\1/p' "$OUT/derivation.txt")
  C=$(sed -n 's/^chunk manifest: \(.*\) bytes .*/\1/p' "$OUT/derivation.txt")
  echo "--- download audit-bundles --manifest $M --project $P --strict"
  "${D4D[@]}" download audit-bundles --manifest "$M" --project "$P" --strict 2>&1 | tail -8; echo "audit_bundles_exit ${PIPESTATUS[0]}"
  echo "--- bundle chunk --check --strict"
  "${D4D[@]}" bundle chunk --manifest "$M" --bundle "$B" --chunk-manifest "$C" --check --strict 2>&1 | tail -6; echo "chunk_check_exit ${PIPESTATUS[0]}"
  echo "--- api prompts check --strict"
  "${D4D[@]}" api prompts check --strict 2>&1 | tail -4; echo "prompts_check_exit ${PIPESTATUS[0]}"
  echo "--- download scope --project $P --manifest $M (declaration only)"
  "${D4D[@]}" download scope --project "$P" --manifest "$M" 2>&1 | head -30; echo "scope_exit ${PIPESTATUS[0]}"
  echo "--- prompt render (throwaway label $LABEL, output outside the checkout)"
  "${D4D[@]}" prompt render --project "$P" --label "$LABEL" --condition generic_v9 --method claudecode_release \
      --runtime "Claude Code (release)" --manifest "$M" --bundle "$B" \
      --chunk-manifest "$C" --reasoning-effort high \
      --launcher-model claude-fable-5-2 --complete-recorder-line --relative-toolchain \
      --out "$OUT/render/instruction.md" --render-spec-out "$OUT/render/render_spec.json" >/dev/null 2>"$OUT/render/render.err"
  echo "render_exit $?"
  echo "instruction bytes $(wc -c < "$OUT/render/instruction.md" 2>/dev/null) sha256 $(shasum -a 256 "$OUT/render/instruction.md" 2>/dev/null | cut -c1-64)"
  echo "instruction names the selected bundle: $(grep -c -F "$B" "$OUT/render/instruction.md" 2>/dev/null)"
  echo "instruction names the study bundle dir: $(grep -c 'data/preprocessed/concatenated/' "$OUT/render/instruction.md" 2>/dev/null)"
  echo "instruction home paths: $(grep -c '/Users/' "$OUT/render/instruction.md" 2>/dev/null)"
  echo "checkout still clean=$([ -z "$(git status --porcelain)" ] && echo yes || echo no)"
} > "$OUT/offline_checks.txt" 2>&1
grep -E '_exit|^manifest|^bundle|^chunk manifest|instruction|clean=' "$OUT/offline_checks.txt"
