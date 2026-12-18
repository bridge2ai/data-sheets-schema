"""Capture one file of the CHORUS project site into the CHORUS release corpus and record it.

Purpose: bring one page or file of the CHORUS project site into the corpus of
  source_manifest_2026-12_chorus.yaml (data/release_2026-12_chorus) and append its row to that
  corpus's captures.tsv, taking the status and the Date header from the captured response headers
  and the size and sha256 from the bytes. Without --fetch it imports a capture made earlier (the
  2026-12-17 pages, captured with curl into a folder outside the repository); with --fetch it
  first makes the capture itself: one curl GET of --url into --capture-dir, following redirects.
Inputs: --capture-dir DIR (outside the repository); --page NAME and --headers NAME, the body and
  its header dump inside DIR; --source-id ID, the manifest id the file is declared under; --url
  URL, the requested address; --raw-name NAME, the file name in the corpus's raw folder;
  --expect-sha256 HEX (required without --fetch), the sha256 the capture was reported with;
  --fetch, make the capture now. Run from the repository root.
Fetch: exactly one curl invocation, never retried: curl -q (no .curlrc), GET, at most 5
  redirects, https only (also for redirects), no cookie, credential or header beyond curl's
  defaults, 120 s limit. It refuses a capture folder that already holds --page or --headers. A
  response that is not what the checks below require is reported and nothing is imported.
Outputs: data/release_2026-12_chorus/raw/CHORUS/<raw-name> (never overwritten: an existing file
  must be byte-identical) and one appended captures.tsv row (skipped when a row for the file is
  already there; the table is created with its header when absent).
Checks (each stops the run before anything is written to the corpus):
  - every response in the header dump is read, not only the last (issue 7050): each one before
    the last is a redirect (301, 302, 303, 307 or 308) carrying a Location; the last has status
    200 and no Location; every address in the chain is https. The final address, the requested
    one with each Location resolved in turn, is recorded as final_url; with --fetch it must
    equal the address curl reports;
  - the last response carries a parseable Date header, recorded as fetched_at_utc (a missing one
    stops the run with a message instead of raising, issue 7050);
  - the body's sha256 is --expect-sha256 when given;
  - a .html raw name decodes as UTF-8; a .pdf raw name starts with %PDF- and the last response's
    Content-Type is application/pdf; no other suffix is accepted;
  - the raw name is a single file name; captures.tsv has the expected columns.
Runs: 2026-12-18, importing the two pages captured 2026-12-17
  (--capture-dir <capture folder> --page dataset_page.html --headers headers.txt --source-id
  dataset_page_2026_12 --url https://chorus4ai.org/dataset/ --raw-name
  chorus4ai_org_dataset_2026-12-17.html; and --page version1_page.html --headers
  version1_headers.txt --source-id dataset_documentation_v1 --url
  https://chorus4ai.org/version-1-dataset/ --raw-name
  chorus4ai_org_version-1-dataset_2026-12-17.html, each with the sha256 it was captured with),
  then fetching the access agreement the documentation page links (--fetch --source-id
  data_agreement --url https://chorus4ai.org/wp-content/uploads/2026/03/CHoRUS_Data_Agreement.pdf).
Serves: PR 7035 (CHORUS sources in a manifest of their own), issues 7050, 7052 and 7114. Date:
  2026-12-17, amended 2026-12-18 (redirect chain, Date header, --fetch, PDF, the new corpus; the
  captures.tsv column check and the raw-file comparison moved before the first write, issue 7114).
"""
from __future__ import annotations

import argparse
import email.utils
import hashlib
import shutil
import subprocess
from pathlib import Path
from urllib.parse import urljoin, urlsplit

PROJECT = "CHORUS"
CORPUS = Path("data/release_2026-12_chorus")
COLUMNS = ["project", "source", "file", "requested_url", "final_url", "http_status",
           "fetched_at_utc", "page_last_modified", "bytes", "sha256"]
REDIRECTS = {301, 302, 303, 307, 308}


def responses(path: Path) -> list[tuple[int, dict[str, str]]]:
    """Every response in a curl header dump, in order: its status and its headers."""
    out = []
    text = path.read_text(encoding="latin-1").replace("\r\n", "\n")
    for block in (b for b in text.split("\n\n") if b.strip()):
        lines = block.strip().split("\n")
        parts = lines[0].split()
        if len(parts) < 2 or not parts[0].startswith("HTTP/") or not parts[1].isdigit():
            raise SystemExit(f"{path}: not a status line: {lines[0]!r}")
        status = int(parts[1])
        if 100 <= status < 200:
            continue                    # an interim response, not part of the chain
        fields: dict[str, str] = {}
        for line in lines[1:]:
            name, _, value = line.partition(":")
            fields[name.strip().lower()] = value.strip()
        out.append((status, fields))
    if not out:
        raise SystemExit(f"{path}: no response in the header dump")
    return out


def final_address(url: str, chain: list[tuple[int, dict[str, str]]]) -> str:
    """Check the whole redirect chain and return the address of its last response."""
    address = url
    for i, (status, fields) in enumerate(chain):
        if urlsplit(address).scheme != "https":
            raise SystemExit(f"response {i + 1}: {address} is not https")
        last = i == len(chain) - 1
        if not last:
            if status not in REDIRECTS or not fields.get("location"):
                raise SystemExit(f"response {i + 1} of {len(chain)}: status {status} "
                                 f"{'without' if not fields.get('location') else 'with'} a Location "
                                 "before the last response")
            address = urljoin(address, fields["location"])
        elif status != 200:
            raise SystemExit(f"last response: status {status}, not 200")
        elif "location" in fields:
            raise SystemExit("last response: status 200 with a Location header")
    return address


def fetch(url: str, page: Path, headers: Path) -> str:
    """One curl GET; returns the address curl reports for the last response."""
    for path in (page, headers):
        if path.exists():
            raise SystemExit(f"{path} exists; a capture folder is written once")
    page.parent.mkdir(parents=True, exist_ok=True)
    done = subprocess.run(
        ["curl", "-q", "--silent", "--show-error", "--location", "--max-redirs", "5",
         "--proto", "=https", "--proto-redir", "=https", "--max-time", "120",
         "--dump-header", str(headers), "--output", str(page),
         "--write-out", "%{url_effective}\n%{http_code}\n%{num_redirects}\n%{content_type}\n", url],
        capture_output=True, text=True, check=False)
    print(f"curl exit {done.returncode}; reported: {done.stdout.strip()!r}")
    if done.stderr.strip():
        print(f"curl stderr: {done.stderr.strip()}")
    if done.returncode != 0:
        raise SystemExit("the fetch failed; not retried")
    return done.stdout.split("\n", 1)[0].strip()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--capture-dir", type=Path, required=True)
    ap.add_argument("--page", required=True, help="the body's file name inside --capture-dir")
    ap.add_argument("--headers", required=True, help="the header dump's file name inside --capture-dir")
    ap.add_argument("--source-id", required=True)
    ap.add_argument("--url", required=True)
    ap.add_argument("--raw-name", required=True)
    ap.add_argument("--expect-sha256")
    ap.add_argument("--fetch", action="store_true", help="make the capture now (one curl GET)")
    args = ap.parse_args()
    if Path(args.raw_name).name != args.raw_name or args.raw_name in ("", ".", ".."):
        raise SystemExit(f"--raw-name {args.raw_name!r} is not a single file name")
    kind = Path(args.raw_name).suffix.lower()
    if kind not in (".html", ".pdf"):
        raise SystemExit(f"--raw-name {args.raw_name!r}: only .html and .pdf are handled")
    if not args.fetch and not args.expect_sha256:
        raise SystemExit("--expect-sha256 is required when importing an earlier capture")
    page, dump = args.capture_dir / args.page, args.capture_dir / args.headers
    reported = fetch(args.url, page, dump) if args.fetch else None

    chain = responses(dump)
    final_url = final_address(args.url, chain)
    if reported is not None and reported != final_url:
        raise SystemExit(f"curl reports {reported} as the last address; the header chain gives {final_url}")
    status, fields = chain[-1]
    if not fields.get("date"):
        raise SystemExit("the last response carries no Date header; fetched_at_utc cannot be recorded")
    try:
        fetched = email.utils.parsedate_to_datetime(fields["date"]).strftime("%Y-%m-%dT%H:%M:%SZ")
    except (TypeError, ValueError) as exc:
        raise SystemExit(f"the last response's Date header {fields['date']!r} does not parse: {exc}")
    data = page.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if args.expect_sha256 and digest != args.expect_sha256:
        raise SystemExit(f"{page}: sha256 {digest}, expected {args.expect_sha256}")
    if kind == ".html":
        data.decode("utf-8")    # a page that is not UTF-8 would need the encoding check first
    else:
        content_type = fields.get("content-type", "").split(";")[0].strip().lower()
        if not data.startswith(b"%PDF-") or content_type != "application/pdf":
            raise SystemExit(f"not a PDF: Content-Type {content_type!r}, first bytes {data[:16]!r}")
    print(f"{len(chain)} response(s); final {final_url} status {status}; {len(data)} bytes; sha256 {digest}")

    # Every check on the corpus side runs before the first write (issue 7114).
    target = CORPUS / "raw" / PROJECT / args.raw_name
    if target.exists() and target.read_bytes() != data:
        raise SystemExit(f"{target} exists with other bytes; not overwritten")
    table = CORPUS / "captures.tsv"
    text = table.read_text(encoding="utf-8") if table.exists() else "\t".join(COLUMNS) + "\n"
    if text.split("\n", 1)[0].split("\t") != COLUMNS:
        raise SystemExit(f"{table}: unexpected columns")

    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(page, target)
    rel = f"raw/{PROJECT}/{args.raw_name}"
    if any(line.split("\t")[2:3] == [rel] for line in text.splitlines()[1:]):
        print(f"{table}: a row for {rel} is already there")
        return
    row = [PROJECT, args.source_id, rel, args.url, final_url, str(status), fetched,
           fields.get("last-modified", ""), str(len(data)), digest]
    if not text.endswith("\n"):
        text += "\n"
    table.write_text(text + "\t".join(row) + "\n", encoding="utf-8")
    print("\t".join(row))


if __name__ == "__main__":
    main()
