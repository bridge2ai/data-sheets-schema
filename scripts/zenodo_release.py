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
   means it belongs to an owner of the record. A dry run without a token fails
   unless --allow-no-token is given (for local read-only checks).
4. Stops with success if a version with this version string is already there,
   so running it twice is harmless, and refuses a version lower than one already
   there unless --allow-older is given (the concept DOI resolves to the version
   published last, issue 7095).
5. Unless --dry-run: opens a new-version draft, or reuses the one draft a failed
   run left for this concept. Zenodo hands back an existing draft whichever way
   it is asked, so every draft is checked before it is changed: it must hold
   only the latest version's files or this archive, and keep the latest
   version's title, creators and version or this run's (issues 7091, 7104),
   and the latest version's funding or none (issue 7151).
   Then it removes the inherited files, uploads the source archive, writes the
   metadata and publishes.
6. Checks that the concept DOI now resolves to the new version.

The metadata sent is an allowlist (issue 7087): the licence, access and custom
fields are taken from the draft, which inherited them from the latest version;
the funding (grants, issue 7145) from the latest version itself, never from a
draft (issue 7150), sent as each grant's identifier alone, the form the deposit
API returns and takes back; title, description (the
abstract, as HTML paragraphs), creators and keywords from CITATION.cff; version
and publication date from the release; and the draft's related identifiers with
every earlier link to this repository's source tree replaced by the one for this
ref (issue 7088). Everything else the draft carries is left out: Zenodo's legacy
format returns some fields, such as a date without its value, that it refuses to
take back. Fields left out that had a value are listed in the log (issue 7106).
Zenodo's legacy format cannot express funding that names no award, so a
funder-only entry on the record is not carried; an award typed in by hand rather
than chosen from Zenodo's award list has not been tried yet (issue 7145).

Environment: ZENODO_TOKEN, a personal token with the deposit:write and
deposit:actions scopes. Only the Python standard library and PyYAML are needed.
"""
from __future__ import annotations

import argparse
import html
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
# Inherited fields kept as they are; the release's own fields are set below.
# Funding (grants) is inherited too, but normalised first: see carried_grants.
INHERITED_FIELDS = ("license", "access_right", "custom")
# Fields of the previous version that are system-assigned or replaced, so not
# reported as dropped: identifiers, version links and type labels.
NOT_CARRIED_OVER = {"doi", "prereserve_doi", "relations", "resource_type", "conceptdoi", "conceptrecid"}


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


def version_key(version: str) -> tuple[int, ...] | None:
    """Dotted numeric versions as a comparable tuple; None for anything else."""
    if re.fullmatch(r"\d+(\.\d+)*", version or ""):
        return tuple(int(part) for part in version.split("."))
    return None


def check_order(version: str, archived: list[str], allow_older: bool) -> None:
    """Refuse a version lower than one already archived, unless allowed."""
    mine = version_key(version)
    others = [v for v in archived if version_key(v) is not None]
    if mine is None or not others:
        if mine is None:
            print(f"Version {version} is not dotted numeric; its order was not checked.")
        return
    newest = max(others, key=lambda v: version_key(v) or ())
    if mine < (version_key(newest) or ()) and not allow_older:
        raise ReleaseError(f"{version} is lower than {newest}, already on Zenodo; archiving it "
                           "would make it the latest version (pass --allow-older to do it anyway)")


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


def description_html(abstract: str) -> str:
    """The abstract as HTML paragraphs, the form Zenodo shows a description in.

    Each line of the parsed abstract is a paragraph, and empty lines are ignored.
    YAML folds the lines inside a paragraph in every style but a literal block
    (|): in the folded block (>-) CITATION.cff uses, a blank line between two
    paragraphs reaches the parsed text as a line break, and extra blank lines as
    empty lines (issue 7149). A literal block would need each paragraph on one line.
    """
    paragraphs = [" ".join(line.split()) for line in abstract.splitlines()]
    return "".join(f"<p>{html.escape(p, quote=False)}</p>" for p in paragraphs if p)


def carried_grants(inherited: dict) -> list[dict]:
    """The previous version's funding, in the form the deposit API takes back (issue 7145).

    The deposit API returns each grant as {"id": "<funder>::<award number>"} and
    its deserializer reads only that id. The public records API returns the award
    in full, with the same identifier as "internal_id" and no "id". A grant with
    neither stops the run rather than being dropped without a word.
    """
    result: list[dict] = []
    for grant in inherited.get("grants") or []:
        grant_id = None
        if isinstance(grant, dict):
            grant_id = grant.get("id") if isinstance(grant.get("id"), str) else grant.get("internal_id")
        if not isinstance(grant_id, str) or not grant_id.strip():
            raise ReleaseError(f"a grant of the previous version has no identifier to carry over: {grant!r}")
        if {"id": grant_id} not in result:
            result.append({"id": grant_id})
    return result


def build_metadata(inherited: dict, citation: dict, version: str, date: str,
                   repository: str, ref: str, grants: list[dict] | None = None) -> dict:
    """The metadata to send: an allowlist, never the draft's metadata as a whole.

    grants, when given, replaces the funding carried from inherited: the run
    passes the latest version's, so a draft's own funding is never what is sent
    (issue 7150).
    """
    abstract = citation.get("abstract")
    if not isinstance(abstract, str) or not abstract.strip():
        raise ReleaseError("CITATION.cff has no abstract; Zenodo needs a description")
    metadata = {key: inherited[key] for key in INHERITED_FIELDS if inherited.get(key)}
    if grants is None:
        grants = carried_grants(inherited)
    if grants:
        metadata["grants"] = grants
    metadata.update({
        "upload_type": "software",
        "title": citation["title"],
        "description": description_html(abstract),
        "creators": creators(citation),
        "version": version,
        "publication_date": date,
    })
    if citation.get("keywords"):
        metadata["keywords"] = list(citation["keywords"])
    tree = f"https://github.com/{repository}/tree/"
    related = [r for r in inherited.get("related_identifiers") or []
               if not str(r.get("identifier", "")).startswith(tree)]
    related.append({"identifier": tree + ref, "relation": "isSupplementTo",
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


def dropped_fields(inherited: dict, metadata: dict) -> list[str]:
    """Non-empty fields of the previous version that the allowlist leaves out (issue 7106)."""
    dropped = []
    for key, value in inherited.items():
        if key in metadata or key in NOT_CARRIED_OVER or not value:
            continue
        if key == "dates" and not any(isinstance(d, dict) and (d.get("start") or d.get("end"))
                                      for d in value):
            continue  # Zenodo's empty creation date, which it refuses to take back (issue 7087)
        dropped.append(key)
    return sorted(dropped)


def creator_names(metadata: dict) -> list[str]:
    return [str(c.get("name", "")).strip() for c in metadata.get("creators") or []]


def draft_problems(draft: dict, inherited: dict, target: dict, allowed_files: set[str]) -> list[str]:
    """Why a draft is not one this script opened or left (issues 7091, 7104); empty if it is.

    A draft opened for a new version holds the previous version's files and
    metadata; one left by a failed run of this release may also hold this archive
    or this run's metadata. Anything else was changed by someone, and is left alone.
    """
    metadata = draft.get("metadata") or {}
    problems = []
    foreign = sorted(str(f.get("filename")) for f in draft.get("files") or []
                     if f.get("filename") not in allowed_files)
    if foreign:
        problems.append(f"it holds other files {foreign}")
    title = str(metadata.get("title", "")).strip()
    if title not in {str(inherited.get("title", "")).strip(), str(target["title"]).strip()}:
        problems.append(f"its title was changed to {title!r}")
    if creator_names(metadata) not in (creator_names(inherited), creator_names(target)):
        problems.append("its creators were changed")
    if metadata.get("version") not in (None, "", inherited.get("version"), target["version"]):
        problems.append(f"its version was set to {metadata.get('version')!r}")
    # The latest version's funding is what is sent (issue 7150), so a draft may
    # hold that funding or none (left by an earlier run); other funding was added
    # or changed by someone and would be overwritten (issue 7151).
    try:
        held = sorted(g["id"] for g in carried_grants(metadata))
    except ReleaseError:
        held = None
    if held != [] and held != sorted(g["id"] for g in target.get("grants") or []):
        problems.append("its funding was changed")
    return problems


def open_draft(client: Client, latest: str, concept: str) -> tuple[str, bool]:
    """URL of a new-version draft, and whether it came from the draft listing.

    Zenodo answers newversion with the existing draft if there is one, so the
    caller checks every draft before changing it (issue 7104).
    """
    status, body = client.call("POST", f"/deposit/depositions/{latest}/actions/newversion")
    if status in (200, 201):
        return body["links"]["latest_draft"], False
    status2, drafts = client.call("GET", "/deposit/depositions?status=draft&size=100")
    need(status2, drafts if isinstance(drafts, dict) else {}, (200,), "listing the drafts")
    # The status filter is not applied on Zenodo's current software, so the
    # listing also holds published versions; keep unsubmitted drafts only.
    mine = [d for d in drafts if str(d.get("conceptrecid")) == concept
            and not d.get("submitted") and str(d.get("id")) != latest]
    if len(mine) != 1:
        detail = body.get("error", "") if isinstance(body, dict) else ""
        raise ReleaseError(f"opening a new version failed: HTTP {status} {detail}".rstrip())
    return mine[0]["links"]["self"], True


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
    latest_files = {f.get("key") or f.get("filename") for f in record.get("files") or []}
    if not client.token:
        if not (args.dry_run and args.allow_no_token):
            raise ReleaseError("ZENODO_TOKEN is not set, so the token cannot be checked")
        print("Dry run without a token: the token was not checked.")
    else:
        status, deposition = client.call("GET", f"/deposit/depositions/{latest}")
        need(status, deposition, (200,), "reading the latest version with the token")
        inherited = deposition.get("metadata", {})
        latest_files |= {f.get("filename") for f in deposition.get("files") or []}
        print("The token can edit the record.")

    archived = archived_versions(client, concept)
    if version in archived:
        message = f"{version} is already on Zenodo under {concept_doi}; nothing to do."
        print(message)
        return message
    check_order(version, archived, args.allow_older)

    preview = build_metadata(inherited, citation, version, args.date, args.repository, args.ref)
    size = args.archive.stat().st_size
    print(f"Archive: {args.archive.name} ({size} bytes)")
    print(json.dumps(preview, indent=1, ensure_ascii=False))
    dropped = dropped_fields(inherited, preview)
    if dropped:
        print("Not carried over from the previous version: " + ", ".join(dropped))
    if args.dry_run:
        message = f"Dry run: {version} would be archived under {concept_doi}; nothing was created."
        print(message)
        return message

    draft_url, listed = open_draft(client, latest, concept)
    status, draft = client.call("GET", draft_url)
    need(status, draft, (200,), "reading the draft")
    problems = draft_problems(draft, inherited, preview, latest_files | {args.archive.name})
    if problems:
        raise ReleaseError(f"the draft {draft_url} on Zenodo was changed by someone ("
                           + "; ".join(problems) + "), so it was left alone; finish or "
                           "discard it on Zenodo, then run this again")
    if listed:
        print(f"Reusing the draft {draft.get('id')} left by an earlier run")
    for inherited_file in draft.get("files") or []:
        status, body = client.call("DELETE", f"{draft_url}/files/{inherited_file['id']}")
        need(status, body, (204,), "removing the file " + str(inherited_file.get("filename")))
    with open(args.archive, "rb") as handle:
        status, body = client.call("PUT", f"{draft['links']['bucket']}/{args.archive.name}",
                                   handle, content_type="application/octet-stream", length=size)
    need(status, body, (200, 201), "uploading " + args.archive.name)
    # Funding comes from the latest version, as previewed and checked before any
    # write, not from the draft, which an earlier run may have left without it (issue 7150).
    metadata = build_metadata(draft.get("metadata", {}), citation, version, args.date,
                              args.repository, args.ref, grants=preview.get("grants", []))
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
    parser.add_argument("--allow-no-token", action="store_true",
                        help="let a dry run without ZENODO_TOKEN pass (local read-only checks only)")
    parser.add_argument("--allow-older", action="store_true",
                        help="archive a version lower than one already on Zenodo")
    parser.add_argument("--repository", default=os.environ.get("GITHUB_REPOSITORY", ""))
    parser.add_argument("--verify-attempts", type=int, default=12)
    parser.add_argument("--verify-wait", type=float, default=10.0)
    args = parser.parse_args(argv)
    args.tag = args.ref
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", args.date):
        parser.error("--date must be YYYY-MM-DD")
    if args.rehearsal and not (args.sandbox or args.dry_run):
        parser.error("--rehearsal archives an arbitrary ref, so it is allowed only with --sandbox or --dry-run")
    if args.allow_no_token and not args.dry_run:
        parser.error("--allow-no-token is only for a dry run")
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
