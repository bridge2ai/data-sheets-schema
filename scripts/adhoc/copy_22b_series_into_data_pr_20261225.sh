#!/usr/bin/env bash
# Purpose: copy release series 2026-12-22b (AI_READI and VOICE, three replicates each) into a data PR checkout: records,
#   receipts, reviews, the two demoted 2026-11-25c marks, scope declarations and the 36 scorings. Scoring 1 goes to
#   data/evaluation_llm, scorings 2 and 3 to data/evaluation_repeats. Every copy is compared byte for byte.
# Inputs: RUN (launch checkout), SCORE (scoring-1 checkout; its -s2 and -s3 siblings hold scorings 2 and 3), DEST.
# Outputs: files under DEST/data; one summary line per kind. Refuses to replace a file that differs.
# Serves: the 2026-12-22b data PR (owner's approval of 2026-12-25). Date: 2026-12-25.
set -euo pipefail
RUN=${1:?launch checkout}; SCORE=${2:?scoring checkout}; DEST=${3:?destination checkout}
LB=2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep
INST=2026-11-25_codex-gpt-6-astra-ultra-fast_root-scope-v6
put() { # SRC DST
  [ -s "$1" ] || { echo "missing $1" >&2; exit 1; }
  if [ -e "$2" ]; then cmp -s "$1" "$2" || { echo "differs: $2" >&2; exit 1; }; else mkdir -p "$(dirname "$2")"; cp "$1" "$2"; fi
  cmp "$1" "$2"
}
n=0
for d in claudecode_release claudecode_release_core; do for g in 1 2 3; do
  for f in "$RUN/data/d4d_concatenated/$d/$LB$g"/*; do
    case "$(basename "$f")" in AI_READI_*|VOICE_*) ;; *) echo "unexpected $f" >&2; exit 1;; esac
    put "$f" "$DEST/data/d4d_concatenated/$d/$LB$g/$(basename "$f")"; n=$((n+1))
  done; done; done
echo "record files $n"
for pair in "1 AI_READI" "2 VOICE"; do set -- $pair
  r="data/d4d_concatenated/claudecode_release_core/2026-11-25c_claude-fable-5-2-claudecode-generic-v9_rep$1/$2_provenance.yaml"
  if ! cmp -s "$RUN/$r" "$DEST/$r"; then
    [ -z "$(git -C "$DEST" status --porcelain -- "$r")" ] || { echo "already changed: $r" >&2; exit 1; }
    [ "$(git -C "$RUN" rev-parse "HEAD:$r")" = "$(git -C "$DEST" rev-parse "HEAD:$r")" ] || { echo "base differs: $r" >&2; exit 1; }
    cp "$RUN/$r" "$DEST/$r"; fi
  cmp "$RUN/$r" "$DEST/$r"; echo "demoted mark $2"
done
m=0
for g in 1 2 3; do for p in AI_READI VOICE; do
  s="data/evaluation_scope/2026-12-22b/$LB$g/$p.scope.json"
  cmp "$SCORE/$s" "$SCORE-s2/$s"; cmp "$SCORE/$s" "$SCORE-s3/$s"; put "$SCORE/$s" "$DEST/$s"
  for fam in rubric10 rubric20; do
    e="data/evaluation_llm/${fam}_semantic/label_aware/$INST/${p}_$LB${g}_evaluation.json"
    put "$SCORE/$e" "$DEST/$e"; m=$((m+1))
    for k in 2 3; do put "$SCORE-s$k/$e" "$DEST/data/evaluation_repeats/$INST/scoring_rep$k/${fam}_semantic/${p}_$LB${g}_evaluation.json"; m=$((m+1)); done
  done; done; done
echo "scorings $m, scope files 6"
