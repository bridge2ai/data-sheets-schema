#!/bin/bash
# Download the official vocabulary releases behind the term-identifier indices.
#
# Purpose: inputs of scripts/adhoc/build_term_authorities_20261204.py (issue 6512).
# Usage:   download_term_sources_20261204.sh OUTPUT_DIR
# Outputs: OUTPUT_DIR/raw/<file> and OUTPUT_DIR/logs/downloads.tsv (name, file, time, requested URL,
#          final URL without its query string, HTTP status, bytes, SHA-256, Last-Modified).
# Date:    2026-12-04. Anonymous requests. Nothing already present is overwritten.
set -u
OUT=${1:?output directory}
mkdir -p "$OUT/raw" "$OUT/logs"
LOG="$OUT/logs/downloads.tsv"
FAILED=0

fetch() {
  local name=$1 url=$2 file=$3 started status code final size sha modified
  [ -s "$OUT/raw/$file" ] && { echo "$name: already present"; return; }
  started=$(date -u +%Y-%m-%dT%H:%M:%SZ)
  curl -sSL --retry 3 --retry-delay 10 --connect-timeout 30 --max-time 3600 \
    -A "Mozilla/5.0 (compatible; document-fetch)" \
    -D "$OUT/logs/$name.headers" -o "$OUT/raw/$file.part" \
    -w '%{http_code} %{url_effective} %{size_download}\n' "$url" > "$OUT/logs/$name.meta"
  status=$?
  read -r code final size < "$OUT/logs/$name.meta"
  final=${final%%\?*}   # a redirect can end at a signed, short-lived link: keep no query string
  if [ "$status" != 0 ] || [ "$code" != 200 ]; then
    echo "$name: FAILED (curl $status, HTTP $code)"; FAILED=1; return
  fi
  mv "$OUT/raw/$file.part" "$OUT/raw/$file"
  sha=$(shasum -a 256 "$OUT/raw/$file" | cut -d' ' -f1)
  modified=$(grep -i '^last-modified:' "$OUT/logs/$name.headers" | tail -n 1 | cut -d' ' -f2- | tr -d '\r')
  rm -f "$OUT/logs/$name.headers" "$OUT/logs/$name.meta"
  printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' \
    "$name" "$file" "$started" "$url" "$final" "$code" "$size" "$sha" "$modified" >> "$LOG"
  echo "$name: $size bytes, $sha"
}

fetch go    http://purl.obolibrary.org/obo/go.owl go.owl
fetch mesh  https://nlmpubs.nlm.nih.gov/projects/mesh/rdf/2026/mesh2026.nt.gz mesh2026.nt.gz
fetch efo   http://www.ebi.ac.uk/efo/efo.owl efo.owl
fetch ncit  https://evs.nci.nih.gov/ftp1/NCI_Thesaurus/Thesaurus_26.11e.OWL.zip Thesaurus_26.11e.OWL.zip
fetch edam  http://edamontology.org/EDAM.owl EDAM.owl
fetch iana-media-types https://www.iana.org/assignments/media-types/media-types.xml media-types.xml
exit $FAILED
