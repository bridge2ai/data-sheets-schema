"""Fetch new source documents into a staging directory, with a log of each response.

Purpose: download the documents a staging manifest declares, through the repository's
  own page handlers (`data_sheets_schema.fetch`), under a generic client name: the
  handlers' default names this project in the User-Agent header.
Inputs: --manifest FILE (a source manifest whose projects declare raw_dir; the release
  manifest source_manifest_2026-12.yaml works, and a staging copy of its new entries was
  used for the capture), --only ID (repeatable), --dry-run
Outputs: the raw files under the manifest's raw_dir, and one JSON line per HTTP response
  (time, requested and final URL, status, Last-Modified) plus one per saved file (bytes,
  sha256) in --log. Nothing already present is overwritten.
Serves: the source refresh the owner approved on 2026-12-03 (item 5). Date: 2026-12-03.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path

GENERIC_CLIENT = "Mozilla/5.0 (compatible; document-fetch)"


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--manifest", type=Path, required=True)
    ap.add_argument("--only", action="append", default=[])
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--log", type=Path, required=True)
    args = ap.parse_args()

    from src.download import organized_dataset_extractor as handlers
    from data_sheets_schema import fetch

    handlers.USER_AGENT = GENERIC_CLIENT
    sources = [s for s in fetch.load_sources(args.manifest)
               if not args.only or s.id in args.only]
    unknown = set(args.only) - {s.id for s in sources}
    if unknown:
        raise SystemExit(f"not in the staging manifest: {sorted(unknown)}")

    def write(row: dict) -> None:
        with args.log.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, sort_keys=True) + "\n")

    def seen(response, *_args, **_kwargs):
        # A server that names no charset makes `requests` decode a UTF-8 page as Latin-1.
        if "charset" not in (response.headers.get("Content-Type") or "").lower():
            try:
                response.content.decode("utf-8")
                response.encoding = "utf-8"
            except UnicodeDecodeError:
                pass
        write({"at": now(), "status": response.status_code, "url": response.request.url,
               "client": response.request.headers.get("User-Agent"),
               "content_type": response.headers.get("Content-Type"),
               "last_modified": response.headers.get("Last-Modified"),
               "location": response.headers.get("Location")})

    extractor = None
    if not args.dry_run:
        scratch = args.log.parent / "handler_output"
        extractor = handlers.OrganizedDatasetExtractor(output_dir=str(scratch))
        extractor.session.hooks["response"].append(seen)
    failed = 0
    for source in sources:
        result = fetch.fetch_source(source, dry_run=args.dry_run, extractor=extractor)
        failed += result.status in {"failed", "no_url"}
        row = {"at": now(), "project": source.project, "id": source.id, "result": result.status,
               "detail": result.detail}
        if result.status == "fetched":
            data = source.raw_path.read_bytes()
            row |= {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
        if not args.dry_run:
            write(row)
        print(json.dumps(row, sort_keys=True))
    raise SystemExit(1 if failed else 0)


if __name__ == "__main__":
    main()
