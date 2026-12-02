#!/usr/bin/env bash
# Purpose: show that verify_selection_record_link_pages_6499_20261201.py fails when the
# selection record in the working tree differs from HEAD although git status reports
# nothing, because the index entry carries the assume-unchanged bit (follow-up check of
# review 3 of PR 6501, new finding 4; issue 6503). Date: 2026-12-01.
# What it does: sets the bit on the record, rewrites the VOICE row to name rep3, runs the
# verify script for VOICE without --allow-uncommitted, then writes the record back from
# HEAD and clears the bit (also on an error, an interrupt or a termination signal).
# Inputs: $1, the Python to use; $2, the base ref for the verify script. Run from the
# repository root with the record unchanged from HEAD.
# Outputs: the number of git status lines for the record while the bit is set, the lines
# of the verify script's JSON that name the checks concerned, its exit status, and the
# state afterwards.
# Expected: no status line in the middle, exit status 1 with "bytes differ from HEAD" for
# the record, and at the end a record equal to HEAD with index flag H.
set -u
python="$1"; base="$2"
record=notes/release_series_2026-11-25/CANONICAL_SELECTION.md
if [ -n "$(git status --porcelain -- "$record")" ]; then echo "the record differs from HEAD; restore it first"; exit 2; fi
out="$(mktemp)"
restore() { git show "HEAD:$record" > "$record"; git update-index --no-assume-unchanged -- "$record"; rm -f "$out" "$record.bak"; }
trap restore EXIT
trap 'exit 130' INT TERM HUP
git update-index --assume-unchanged -- "$record"
LC_ALL=C sed -i.bak 's/^\(| VOICE | `2026-11-25c_.*\)_rep2`/\1_rep3`/' "$record"
echo "record changed in the working tree: $(cmp -s "$record" "$record.bak" && echo no || echo yes)"
echo "git status lines for the record while the bit is set: $(git status --porcelain -- "$record" | wc -l | tr -d ' ')"
"$python" -B scripts/adhoc/verify_selection_record_link_pages_6499_20261201.py --base "$base" --project VOICE > "$out"
code=$?
grep -E '"(checked_files_unchanged_from_head|page_label_matches_selection_table|ok)"|bytes differ' "$out"
echo "verify exit status: $code"
restore
trap - EXIT
echo "record equals HEAD afterwards: $(git diff --quiet HEAD -- "$record" && echo yes || echo no)"
echo "index flag afterwards: $(git ls-files -v -- "$record" | cut -c1)"
