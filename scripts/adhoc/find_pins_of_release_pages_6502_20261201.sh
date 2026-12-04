#!/usr/bin/env bash
# Purpose: before the five release datasheet pages and their per-label copies are rendered
# again (issue 6502), look for anything in the repository that pins their present bytes:
# the sha256, md5, sha1 or git blob id of each of the ten files as they are at a ref.
# Inputs: $1, the ref holding the pages before the re-render (for example origin/main).
# Run from the repository root.
# Outputs: for each file its four digests and the tracked files at that ref that contain
# any of them (git grep, so ignored files are not searched; the pages are tracked, and a
# pin that matters to CI would be tracked too). Whole digests are searched, in lower case.
# Exit status: 0 when the ten files were searched and no pin was found, 1 when a pin was
# found, 2 when the ref is not a commit or the ten files were not all found there. Reads only.
# Date: 2026-12-01.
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
if [ "$searched" != "10" ]; then exit 2; fi
exit "$found"
