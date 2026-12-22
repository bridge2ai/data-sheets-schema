#!/usr/bin/env bash
# Purpose: before the five release datasheet pages and their per-label copies are rendered
# again (issue 6502), look for anything in the repository that pins their present bytes:
# the sha256, md5, sha1 or git blob id of every such file found at a ref (at least ten).
# Inputs: $1, the ref holding the pages before the re-render (for example origin/main).
# Run from the repository root.
# Outputs: for each file its four digests and the tracked files at that ref that contain
# any of them (git grep, so ignored files are not searched; the pages are tracked, and a
# pin that matters to CI would be tracked too). Whole digests are searched, in lower case.
# Exit status: 0 when every file found (at least ten) was searched and no pin was found, 1 when
# one was, 2 when the ref is not a commit or fewer than ten files were found there. Reads only.
# Date: 2026-12-01.
# Changed on 2026-12-20 (PR 7165, issue 7167): exit 2 only when fewer than ten files are found.
# PR 7165 adds a per-label copy of the VOICE_PEDIATRIC page (2026-12-16q rep1) beside the kept
# 2026-11-25c rep2 copy, so at a ref after it the glob finds 11 files, and the exact count of ten
# made such a ref exit 2. At least ten files must be found; every file found is searched. Their
# names are not checked.
# Changed on 2026-12-21: wording corrected per issues 7168 and 7170 (no behaviour change).
set -u
ref="$1"
release=data/d4d_html/concatenated/claudecode_release
found=0
searched=0
git rev-parse --verify -q "$ref^{commit}" >/dev/null || { echo "not a commit: $ref"; exit 2; }
for path in $(git ls-tree -r --name-only "$ref" -- "$release" | grep -E '(^|/)(AI_READI|CHORUS|CM4AI|VOICE|VOICE_PEDIATRIC)_d4d\.html$'); do
  searched=$((searched + 1))
  blob=$(git rev-parse "$ref:$path")
  sha256=$(git show "$ref:$path" | shasum -a 256 | cut -d' ' -f1)
  sha1=$(git show "$ref:$path" | shasum -a 1 | cut -d' ' -f1)
  md5=$(git show "$ref:$path" | md5 -q)
  hits=$(git grep -l -I -e "$blob" -e "$sha256" -e "$sha1" -e "$md5" "$ref" -- . | wc -l | tr -d ' ')
  echo "$path blob=${blob:0:12} sha256=${sha256:0:12} sha1=${sha1:0:12} md5=${md5:0:12} files_naming_a_digest=$hits"
  if [ "$hits" != "0" ]; then found=1; git grep -l -I -e "$blob" -e "$sha256" -e "$sha1" -e "$md5" "$ref" -- . | head -n 5; fi
done
echo "files searched: $searched; any pin found: $found"
if [ "$searched" -lt 10 ]; then exit 2; fi
exit "$found"
