#!/usr/bin/env bash
# Purpose: show that verify_selection_record_link_pages_6499_20261201.py fails when the
# selection record in the working tree differs from HEAD although git status reports
# nothing, because the index entry carries the assume-unchanged bit (follow-up check of
# review 3 of PR 6501, new finding 4; issue 6503). Date: 2026-12-01.
# What it does: sets the bit on the record, rewrites its selection sentence and bold rows to
# name rep3, runs the verify script for CM4AI without --allow-uncommitted, then writes the record
# back from HEAD and clears the bit (also on an error, an interrupt or a termination signal).
# Changed on 2026-12-29: the verify script no longer reads the 2026-11-25 record, whose VOICE row
# this probe used to rewrite. It now rewrites the 2026-12-29a record, and passes
# --rendered-after-base, so that nothing but the changed record makes the script fail.
# Inputs: $1, the Python to use; $2, the base ref for the verify script (one that holds the record). Run from the
# repository root with the record unchanged from HEAD, and with no other git process at work in
# the checkout: if one holds the index lock at the end, the bit stays set (the last line then says h).
# Outputs: the number of git status lines for the record while the bit is set, the lines
# of the verify script's JSON that name the checks concerned, its exit status, and the
# state afterwards.
# Expected: no status line in the middle, exit status 1 with "bytes differ from HEAD" for
# the record, and at the end a record equal to HEAD with index flag H.
set -u
python="$1"; base="$2"
record=notes/release_series_2026-12-29a/CANONICAL_SELECTION.md
if [ -n "$(git status --porcelain -- "$record")" ]; then echo "the record differs from HEAD; restore it first"; exit 2; fi
out="$(mktemp)"
restore() { git show "HEAD:$record" > "$record"; git update-index --no-assume-unchanged -- "$record"; rm -f "$out" "$record.bak"; }
trap restore EXIT
trap 'exit 130' INT TERM HUP
git update-index --assume-unchanged -- "$record"
LC_ALL=C sed -i.bak -e 's/is \*\*run 2 (rep2)\*\* of the series/is **run 3 (rep3)** of the series/' -e 's/^| \*\*rep2\*\* |/| **rep3** |/' "$record"
echo "record changed in the working tree: $(cmp -s "$record" "$record.bak" && echo no || echo yes)"
echo "git status lines for the record while the bit is set: $(git status --porcelain -- "$record" | wc -l | tr -d ' ')"
"$python" -B scripts/adhoc/verify_selection_record_link_pages_6499_20261201.py --base "$base" --rendered-after-base --project CM4AI > "$out"
code=$?
grep -E '"(checked_files_unchanged_from_head|page_label_matches_selection_table|ok)"|bytes differ' "$out"
echo "verify exit status: $code"
restore
trap - EXIT
echo "record equals HEAD afterwards: $(git diff --quiet HEAD -- "$record" && echo yes || echo no)"
echo "index flag afterwards: $(git ls-files -v -- "$record" | cut -c1)"
