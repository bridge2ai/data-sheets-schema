#!/usr/bin/env bash
# Purpose: copy release series 2026-12-29a (CM4AI, runs 1 to 3) into a data PR checkout. Every copy is compared byte for byte.
#   Three stages, so the records can go in before the scorings are complete and before a run is marked canonical:
#   records   the 27 files of the three runs: full record, core record, coverage receipt, claim receipts, reconciliation report,
#             provenance record, and the content review with its pack and instruction (every run has a review)
#   scorings  the 18 scorings and the 3 root-scope declarations. Scoring 1 goes to data/evaluation_llm, scorings 2 and 3 to
#             data/evaluation_repeats. All sources are looked for first; if one is missing, nothing is copied.
#   mark      after "d4d runs select" in the launch checkout: the provenance record of the marked run and that of the demoted
#             2026-11-25c run
# Usage: SCRIPT records RUN DEST | SCRIPT scorings SCORE DEST | SCRIPT mark RUN DEST REP
#   RUN is the launch checkout, SCORE the scoring-1 checkout (its -s2 and -s3 siblings hold scorings 2 and 3), DEST the data PR
#   checkout, REP the number of the marked run.
# Outputs: files under DEST/data; one summary line per kind. Refuses to replace a file that differs, except the two provenance
#   records of the mark stage. The marked run's is replaced only when DEST holds the same bytes without the canonical block. The
#   demoted run's is replaced only when it is unchanged in DEST and both checkouts start from the same committed version.
# Serves: the 2026-12-29a data PR, issue 7248. Date: 2026-12-29. Adapted from copy_chorus_24a_series_into_data_pr_20261226.sh.
set -euo pipefail
STAGE=${1:?stage: records, scorings or mark}; SRC=${2:?source checkout}; DEST=${3:?destination checkout}
LB=2026-12-29a_claude-fable-5-2-claudecode-generic-v9_rep
INST=2026-11-25_codex-gpt-6-astra-ultra-fast_root-scope-v6
OLD=data/d4d_concatenated/claudecode_release_core/2026-11-25c_claude-fable-5-2-claudecode-generic-v9_rep2/CM4AI_provenance.yaml
FULL="CM4AI_d4d.yaml"
CORE="CM4AI_d4d_core.yaml CM4AI_coverage_receipt.yaml CM4AI_receipts.yaml CM4AI_reconciliation.md CM4AI_provenance.yaml CM4AI_review.yaml CM4AI_review_pack.yaml CM4AI_review_instruction.md"
stop() { echo "refused: $1" >&2; exit 1; }
put() { # SRC DST
  [ -s "$1" ] || stop "missing $1"
  if [ -e "$2" ]; then cmp -s "$1" "$2" || stop "differs: $2"; else mkdir -p "$(dirname "$2")"; cp "$1" "$2"; fi
  cmp "$1" "$2"
}
marked() { grep -q '^canonical:' "$1"; }
without_mark() { awk '/^[^ -]/ {skip = ($0 ~ /^canonical:/)} !skip' "$1"; }
for d in "$SRC" "$DEST"; do [ -d "$d/data/d4d_concatenated" ] || stop "not a checkout: $d"; done

case "$STAGE" in
records)
  n=0
  for g in 1 2 3; do for d in claudecode_release claudecode_release_core; do
    dir="data/d4d_concatenated/$d/$LB$g"; want=$FULL; [ "$d" = claudecode_release ] || want=$CORE
    for f in "$SRC/$dir"/* "$SRC/$dir"/.[!.]*; do
      [ -e "$f" ] || continue
      case " $want " in *" $(basename "$f") "*) ;; *) stop "unexpected $f";; esac
    done
    for f in $want; do put "$SRC/$dir/$f" "$DEST/$dir/$f"; n=$((n+1)); done
  done; done
  echo "record files $n"
  for g in 1 2 3; do ! marked "$SRC/data/d4d_concatenated/claudecode_release_core/$LB$g/CM4AI_provenance.yaml" \
    || echo "run $g carries the canonical mark: run the mark stage for the demoted record"; done
  ;;
mark)
  rep=${4:?number of the marked run}
  case "$rep" in 1|2|3) ;; *) stop "no run $rep";; esac
  for g in 1 2 3; do
    p="$SRC/data/d4d_concatenated/claudecode_release_core/$LB$g/CM4AI_provenance.yaml"
    if [ "$g" = "$rep" ]; then marked "$p" || stop "run $g has no canonical mark in the launch checkout"
    else ! marked "$p" || stop "run $g has a canonical mark too"; fi
  done
  ! marked "$SRC/$OLD" || stop "the 2026-11-25c run still has its canonical mark in the launch checkout"
  grep -q "^canonical_superseded_by:" "$SRC/$OLD" || stop "the 2026-11-25c record does not name what superseded it"
  grep -A1 "^canonical_superseded_by:" "$SRC/$OLD" | grep -q "label: $LB$rep\$" || stop "the 2026-11-25c record names another run"
  # Both replacements are checked before either is made.
  w="data/d4d_concatenated/claudecode_release_core/$LB$rep/CM4AI_provenance.yaml"
  [ -s "$DEST/$w" ] || stop "missing $DEST/$w: run the records stage first"
  cmp -s "$SRC/$w" "$DEST/$w" || without_mark "$SRC/$w" | cmp -s - "$DEST/$w" || stop "differs in more than the canonical mark: $DEST/$w"
  if ! cmp -s "$SRC/$OLD" "$DEST/$OLD"; then
    [ -z "$(git -C "$DEST" status --porcelain -- "$OLD")" ] || stop "already changed: $DEST/$OLD"
    [ "$(git -C "$SRC" rev-parse "HEAD:$OLD")" = "$(git -C "$DEST" rev-parse "HEAD:$OLD")" ] || stop "base differs: $OLD"
  fi
  for r in "$w" "$OLD"; do cmp -s "$SRC/$r" "$DEST/$r" || cp "$SRC/$r" "$DEST/$r"; cmp "$SRC/$r" "$DEST/$r"; done
  echo "canonical mark on run $rep; demoted mark of 2026-11-25c"
  ;;
scorings)
  pairs=()
  for g in 1 2 3; do
    s="data/evaluation_scope/2026-12-29a/$LB$g/CM4AI.scope.json"
    for k in "" -s2 -s3; do [ -s "$SRC$k/$s" ] || stop "missing $SRC$k/$s"; cmp "$SRC/$s" "$SRC$k/$s"; done
    pairs+=("$SRC/$s|$DEST/$s")
    for fam in rubric10 rubric20; do
      e="data/evaluation_llm/${fam}_semantic/label_aware/$INST/CM4AI_$LB${g}_evaluation.json"
      pairs+=("$SRC/$e|$DEST/$e")
      for k in 2 3; do pairs+=("$SRC-s$k/$e|$DEST/data/evaluation_repeats/$INST/scoring_rep$k/${fam}_semantic/CM4AI_$LB${g}_evaluation.json"); done
    done
  done
  for p in "${pairs[@]}"; do [ -s "${p%%|*}" ] || stop "missing ${p%%|*}; nothing was copied"; done
  for p in "${pairs[@]}"; do put "${p%%|*}" "${p#*|}"; done
  echo "scorings $((${#pairs[@]} - 3)), scope files 3"
  ;;
*) stop "unknown stage $STAGE";;
esac
