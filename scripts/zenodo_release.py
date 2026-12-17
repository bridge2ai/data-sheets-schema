"""Archive a release on Zenodo as a new version of an existing concept record.

Zenodo's own GitHub integration cannot attach a repository to a record that was
uploaded by hand: its first release would start a second concept DOI. This
script does what the integration would do, through Zenodo's deposit API, so every
release becomes a new version under the concept DOI that CITATION.cff and the
README cite (issue 7029). It is run by .github/workflows/zenodo-release.yaml.

What it does, in order:

1. Version check: the release tag, the version in CITATION.cff and the version
   of every schema file named with --schema must be the same string. In a
   rehearsal (--rehearsal) the source may be any git ref, so the tag is not
   compared, but CITATION.cff and the schema versions still must agree.
2. Resolves the concept DOI (CITATION.cff's top-level doi unless --concept-doi
   is given) to its latest version, and refuses a version DOI or a DOI whose
   prefix does not belong to the chosen Zenodo (10.5281 for zenodo.org, 10.5072
   for sandbox.zenodo.org).
3. Checks that the token can read that latest version as a deposition, which
   means it belongs to an owner of the record.
4. Stops with success if a version with this version string is already there,
   so running it twice is harmless.
5. Unless --dry-run: opens a new-version draft (or reuses the one draft a failed
   run left for this concept), removes the files the draft inherited, uploads the
   source archive, writes the metadata and publishes.
6. Checks that the concept DOI now resolves to the new version.

The metadata is the draft's inherited metadata (so the licence, access and
anything else set by hand are kept) with these fields replaced from CITATION.cff
and the release: title, description (the abstract), creators, keywords, version
and publication date; a link to the source tree of the tag is added once as a
related identifier.

Environment: ZENODO_TOKEN, a personal token with the deposit:write and
deposit:actions scopes. Only the Python standard library and PyYAML are needed.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable

import yaml

ZENODO_API = "https://zenodo.org/api"
SANDBOX_API = "https://sandbox.zenodo.org/api"
DOI_PREFIX = {ZENODO_API: "10.5281", SANDBOX_API: "10.5072"}
CONCEPT_DOI_RE = re.compile(r"^(10\.\d+)/zenodo\.(\d+)$")


class ReleaseError(Exception):
    """A check failed or Zenodo refused a step; nothing after it was done."""


class Client:
    """Minimal JSON client for the Zenodo API. Tests replace it with a fake."""

    def __init__(self, api: str, token: str | None, timeout: int = 900):
        self.api = api.rstrip("/")
        self.token = token
        self.timeout = timeout

    def call(self, method: str, url: str, data: Any = None, *,
             content_type: str = "application/json", auth: bool = True,
             length: int | None = None) -> tuple[int, Any]:
        if not url.startswith("http"):
            url = self.api + url
        if isinstance(data, (dict, list)):
            data = json.dumps(data).encode("utf-8")
        request = urllib.request.Request(url, data=data, method=method)
        if auth:
            if not self.token:
                raise ReleaseError("ZENODO_TOKEN is not set")
            request.add_header("Authorization", "Bearer " + self.token)
        if data is not None:
            request.add_header("Content-Type", content_type)
        if length is not None:
            request.add_header("Content-Length", str(length))
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                body = response.read()
                return response.status, (json.loads(body) if body else {})
        except urllib.error.HTTPError as error:
            text = error.read().decode("utf-8", "replace")[:800]
            return error.code, {"error": text}


def need(status: int, body: Any, ok: tuple[int, ...], what: str) -> None:
    if status not in ok:
        detail = body.get("error", "") if isinstance(body, dict) else ""
        raise ReleaseError(f"{what} failed: HTTP {status} {detail}".rstrip())


def read_yaml(path: Path) -> dict:
    with open(path, encoding="utf-8") as handle:
        value = yaml.safe_load(handle)
    if not isinstance(value, dict):
        raise ReleaseError(f"{path} is not a YAML mapping")
    return value


def check_versions(tag: str | None, citation: dict, schemas: dict[str, dict]) -> str:
    """The version every source agrees on, or ReleaseError naming each value."""
    version = citation.get("version")
    if not isinstance(version, str) or not version:
        raise ReleaseError("CITATION.cff has no version")
    found = {"CITATION.cff": version}
    found.update({name: str(schema.get("version")) for name, schema in schemas.items()})
    if tag is not None:
        found["tag"] = tag
    if len(set(found.values())) != 1:
        listing = ", ".join(f"{name} {value}" for name, value in found.items())
        raise ReleaseError(f"versions disagree: {listing}")
    return version


def concept_record_id(doi: str | None, api: str) -> str:
    match = CONCEPT_DOI_RE.match(doi or "")
    if not match:
        raise ReleaseError(f"{doi!r} is not a Zenodo DOI (10.NNNN/zenodo.N)")
    prefix, record = match.groups()
    expected = DOI_PREFIX.get(api.rstrip("/"))
    if expected and prefix != expected:
        raise ReleaseError(f"{doi} does not belong to {api} (its DOIs start {expected})")
    return record


def creators(citation: dict) -> list[dict]:
    result = []
    for author in citation.get("authors") or []:
        family, given = author.get("family-names"), author.get("given-names")
        name = f"{family}, {given}" if family and given else (family or author.get("name"))
        if not name:
            raise ReleaseError(f"CITATION.cff author without a name: {author}")
        entry = {"name": name}
        if author.get("affiliation"):
            entry["affiliation"] = author["affiliation"]
        orcid = str(author.get("orcid") or "").rstrip("/").rsplit("/", 1)[-1]
        if orcid:
            entry["orcid"] = orcid
        result.append(entry)
    if not result:
        raise ReleaseError("CITATION.cff has no authors")
    return result


def build_metadata(inherited: dict, citation: dict, version: str, date: str,
                   source_url: str) -> dict:
    """The draft's inherited metadata with the release's fields replaced."""
    abstract = citation.get("abstract")
    if not abstract:
        raise ReleaseError("CITATION.cff has no abstract; Zenodo needs a description")
    metadata = dict(inherited)
    metadata.pop("doi", None)  # the draft's own reserved DOI is managed by Zenodo
    metadata.pop("prereserve_doi", None)
    metadata.update({
        "upload_type": "software",
        "title": citation["title"],
        "description": abstract,
        "creators": creators(citation),
        "version": version,
        "publication_date": date,
    })
    if citation.get("keywords"):
        metadata["keywords"] = list(citation["keywords"])
    related = [r for r in metadata.get("related_identifiers") or []
               if r.get("identifier") != source_url]
    related.append({"identifier": source_url, "relation": "isSupplementTo",
                    "resource_type": "software", "scheme": "url"})
    metadata["related_identifiers"] = related
    return metadata


def archived_versions(client: Client, concept: str) -> list[str]:
    """Version strings of every published version under the concept record.

    Zenodo refuses pages larger than 25 records.
    """
    seen: list[str] = []
    page = 1
    while True:
        status, body = client.call(
            "GET", f"/records?q=conceptrecid:{concept}&allversions=true&size=25&page={page}",
            auth=False)
        need(status, body, (200,), "listing the versions")
        hits = body["hits"]["hits"]
        seen += [str(hit.get("metadata", {}).get("version")) for hit in hits]
        if not hits or len(seen) >= body["hits"]["total"]:
            return seen
        page += 1


def open_draft(client: Client, latest: str, concept: str) -> str:
    """URL of a new-version draft, or of the one draft a failed run left."""
    status, body = client.call("POST", f"/deposit/depositions/{latest}/actions/newversion")
    if status in (200, 201):
        return body["links"]["latest_draft"]
    status2, drafts = client.call("GET", "/deposit/depositions?status=draft&size=100")
    need(status2, drafts if isinstance(drafts, dict) else {}, (200,), "listing the drafts")
    mine = [d for d in drafts if str(d.get("conceptrecid")) == concept]
    if len(mine) != 1:
        detail = body.get("error", "") if isinstance(body, dict) else ""
        raise ReleaseError(f"opening a new version failed: HTTP {status} {detail}".rstrip())
    print(f"Reusing the draft {mine[0]['id']} left by an earlier run")
    return mine[0]["links"]["self"]


def run(args: argparse.Namespace, client: Client,
        sleep: Callable[[float], None] = time.sleep) -> str:
    citation = read_yaml(args.citation)
    schemas = {str(path): read_yaml(path) for path in args.schema}
    version = check_versions(None if args.rehearsal else args.tag, citation, schemas)
    concept_doi = args.concept_doi or citation.get("doi")
    concept = concept_record_id(concept_doi, client.api)
    print(f"Version {version}; concept DOI {concept_doi} on {client.api}")

    status, record = client.call("GET", f"/records/{concept}", auth=False)
    need(status, record, (200,), "resolving the concept record")
    if str(record.get("conceptrecid")) != concept:
        raise ReleaseError(f"{concept_doi} is a version DOI, not a concept DOI")
    latest = str(record["id"])
    print(f"Latest version on Zenodo: {record['metadata'].get('version')} ({record.get('doi')})")

    inherited = record.get("metadata", {})
    if args.dry_run and not client.token:
        print("Dry run without a token: the token was not checked.")
    else:
        status, deposition = client.call("GET", f"/deposit/depositions/{latest}")
        need(status, deposition, (200,), "reading the latest version with the token")
        inherited = deposition.get("metadata", {})
        print("The token can edit the record.")

    if version in archived_versions(client, concept):
        message = f"{version} is already on Zenodo under {concept_doi}; nothing to do."
        print(message)
        return message

    source_url = f"https://github.com/{args.repository}/tree/{args.ref}"
    preview = build_metadata(inherited, citation, version, args.date, source_url)
    size = args.archive.stat().st_size
    print(f"Archive: {args.archive.name} ({size} bytes)")
    shown = ("title", "version", "publication_date", "creators", "license", "access_right",
             "related_identifiers")
    print(json.dumps({k: preview[k] for k in shown if k in preview}, indent=1, ensure_ascii=False))
    if args.dry_run:
        message = f"Dry run: {version} would be archived under {concept_doi}; nothing was created."
        print(message)
        return message

    draft_url = open_draft(client, latest, concept)
    status, draft = client.call("GET", draft_url)
    need(status, draft, (200,), "reading the draft")
    for inherited_file in draft.get("files") or []:
        status, body = client.call("DELETE", f"{draft_url}/files/{inherited_file['id']}")
        need(status, body, (204,), "removing the inherited file " + str(inherited_file.get("filename")))
    with open(args.archive, "rb") as handle:
        status, body = client.call("PUT", f"{draft['links']['bucket']}/{args.archive.name}",
                                   handle, content_type="application/octet-stream", length=size)
    need(status, body, (200, 201), "uploading " + args.archive.name)
    metadata = build_metadata(draft.get("metadata", {}), citation, version, args.date, source_url)
    status, body = client.call("PUT", draft_url, {"metadata": metadata})
    need(status, body, (200,), "writing the metadata")
    status, published = client.call("POST", f"{draft_url}/actions/publish")
    need(status, published, (202,), "publishing")
    new_id, new_doi = str(published["id"]), published.get("doi")

    for _ in range(args.verify_attempts):
        status, record = client.call("GET", f"/records/{concept}", auth=False)
        if status == 200 and str(record.get("id")) == new_id:
            break
        sleep(args.verify_wait)
    else:
        raise ReleaseError(f"published {new_doi}, but {concept_doi} does not resolve to it yet")
    if record.get("metadata", {}).get("version") != version:
        raise ReleaseError(f"{concept_doi} resolves to {new_doi}, whose version is not {version}")
    message = f"{version} archived on Zenodo: https://doi.org/{new_doi} (all versions: https://doi.org/{concept_doi})"
    print(message)
    return message


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    parser.add_argument("--ref", required=True, help="git ref archived: the release tag, or any ref in a rehearsal")
    parser.add_argument("--archive", type=Path, required=True, help="source archive to upload (git archive of --ref)")
    parser.add_argument("--date", required=True, help="publication date, YYYY-MM-DD")
    parser.add_argument("--citation", type=Path, default=Path("CITATION.cff"))
    parser.add_argument("--schema", type=Path, action="append", default=[],
                        help="schema file whose top-level version must match (repeatable)")
    parser.add_argument("--concept-doi", help="concept DOI to add a version to (default: CITATION.cff doi)")
    parser.add_argument("--sandbox", action="store_true", help="use sandbox.zenodo.org")
    parser.add_argument("--rehearsal", action="store_true",
                        help="the ref need not be a tag equal to the version (sandbox or dry run only)")
    parser.add_argument("--dry-run", action="store_true", help="check and print; create nothing")
    parser.add_argument("--repository", default=os.environ.get("GITHUB_REPOSITORY", ""))
    parser.add_argument("--verify-attempts", type=int, default=12)
    parser.add_argument("--verify-wait", type=float, default=10.0)
    args = parser.parse_args(argv)
    args.tag = args.ref
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", args.date):
        parser.error("--date must be YYYY-MM-DD")
    if args.rehearsal and not (args.sandbox or args.dry_run):
        parser.error("--rehearsal archives an arbitrary ref, so it is allowed only with --sandbox or --dry-run")
    if not args.repository:
        parser.error("--repository (or GITHUB_REPOSITORY) is required")
    return args


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    client = Client(SANDBOX_API if args.sandbox else ZENODO_API, os.environ.get("ZENODO_TOKEN") or None)
    try:
        message = run(args, client)
    except ReleaseError as error:
        print(f"Stopped: {error}", file=sys.stderr)
        return 1
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as handle:
            handle.write(message + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
