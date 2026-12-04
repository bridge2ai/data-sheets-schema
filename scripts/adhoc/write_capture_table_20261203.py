"""Turn the fetch log into a table of the captured files.

Purpose: say where and when each new source file came from, with its checksum, so the
  capture can be checked without the session that made it. A source fetched twice (two
  pages came back decoded with the wrong character set) shows its last fetch.
Inputs: the JSON-lines log of fetch_release_sources_20261203.py (argv[1]); the raw folder
  the files now live in (argv[2])
Outputs: a tab-separated table (argv[3]). The checksum of every file is recomputed from
  the file on disk and must equal the one in the log.
Serves: the source refresh of 2026-12-03. Date: 2026-12-03.
"""
import csv
import hashlib
import json
import sys
from pathlib import Path

log, raw, out = (Path(a) for a in sys.argv[1:4])
responses, last = [], {}
for line in log.read_text(encoding="utf-8").splitlines():
    row = json.loads(line)
    if "status" in row:
        responses.append(row)
        continue
    if row["result"] == "fetched":
        last[row["id"]] = (row, responses)
    responses = []
rows = []
for source_id, (row, chain) in last.items():
    path = next(raw.rglob(Path(row["detail"]).name))
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != row["sha256"]:
        raise SystemExit(f"{path.name}: file is {digest}, the log says {row['sha256']}")
    final = next(r for r in reversed(chain) if not r["location"])
    rows.append({
        "project": row["project"], "source": source_id, "file": path.relative_to(raw.parent).as_posix(),
        "requested_url": chain[0]["url"], "final_url": final["url"], "http_status": final["status"],
        "fetched_at_utc": row["at"], "page_last_modified": final["last_modified"] or "",
        "bytes": row["bytes"], "sha256": digest})
with out.open("w", encoding="utf-8", newline="") as fh:
    writer = csv.DictWriter(fh, fieldnames=list(rows[0]), delimiter="\t", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
print(len(rows), "captures written")
