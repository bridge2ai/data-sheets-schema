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
   and the latest version's funding or none (issue 7151), read through the
   records API (issue 7155).
   Then it removes the inherited files, uploads the source archive, writes the
   metadata, writes the funding and publishes.
6. Checks that the concept DOI now resolves to the new version.

The metadata sent is an allowlist (issue 7087): the licence, access, custom
fields and related identifiers are the latest version's, as the deposit API
returns them before any write, and never a draft's, which an earlier run that
stopped part way may have left with less (issue 7158); title, description (the
abstract, as HTML paragraphs), creators and keywords from CITATION.cff; version
and publication date from the release. In the related identifiers every earlier
link to this repository's source tree is replaced by the one for this ref
(issue 7088). Everything else the latest version carries is left out: Zenodo's
legacy format returns some fields, such as a date without its value, that it
refuses to take back. Fields left out that had a value are listed in the log
(issue 7106). On a first run the draft holds the latest version's values anyway;
a reused draft that holds others is named in the log.

The funding (issue 7145) is the latest version's, never a draft's (issue 7150),
and it is not sent through the deposit API (issue 7155). That API turns each
grant into an award id that must be on Zenodo's award list, and so refuses an
award typed in by hand (a funder and an award number), which is how this record
carries its award. After the metadata, the funding is written through Zenodo's
InvenioRDM records API (/api/records/{id}/draft), on the same draft: the draft
is read in the InvenioRDM format, its metadata.funding is replaced, and its whole
metadata and custom fields are written back as read, except that each entry
chosen from a vocabulary is given by its id alone, the form the API keeps (it
refuses a licence given by both id and title). The run stops before publishing
unless Zenodo answers 200 with no errors and the draft, read again afterwards,
holds exactly that funding and, compared with the read before the write, the same
other metadata, custom fields, access, identifiers, parent and file options
(funding_write_problems lists what is compared).

The funding written is the latest version's as the records API returns it: each
funder by its id (or its name, if it has no id), and each award by its id if it
was chosen from Zenodo's award list, or else by the number, title, identifiers,
acronym and program the record holds. The script adds no award title of its
own: the title, if any, is the record's, and must be a mapping of language to
text. Zenodo's award schema has needed only one of a number and a title since
2024 (record 13964136's award had a number and no title on 2026-12-19).
Funding that names no award is carried too (issue 7147). The grants the deposit
API lists for the latest version serve only as a check: the funding read through
the records API must hold each of their awards.

Environment: ZENODO_TOKEN, a personal token with the deposit:write and
deposit:actions scopes. The records API calls on the draft (its reads and the
funding write) use the same token, and Zenodo's code asks for no particular
scope on them (issue 7155); the latest version is read through the records API
anonymously. Only the Python standard library and PyYAML are needed.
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
# The latest version's fields kept as they are, never a draft's (issue 7158); the
# release's own fields are set below. Funding is carried too, but through the
# records API: see write_funding.
INHERITED_FIELDS = ("license", "access_right", "custom")
# Fields of the previous version that are system-assigned or replaced, so not
# reported as dropped: identifiers, version links and type labels; and the
# grants, which are carried as funding through the records API (issue 7155).
NOT_CARRIED_OVER = {"doi", "prereserve_doi", "relations", "resource_type", "conceptdoi", "conceptrecid",
                    "grants"}
# The records API answers in Zenodo's legacy format unless asked for this one (issue 7155).
RDM_JSON = "application/vnd.inveniordm.v1+json"
# An award not chosen from Zenodo's award list is kept by these fields (issue 7155).
AWARD_FIELDS = ("number", "title", "identifiers", "acronym", "program")
# Parts of the draft the funding write must leave as they were, compared in stored
# form, and the files options it sends back as read and compares (issue 7160).
KEPT_PARTS = ("custom_fields", "access", "pids", "parent")
FILE_OPTIONS = ("enabled", "default_preview", "order")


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
             length: int | None = None, accept: str | None = None) -> tuple[int, Any]:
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
        if accept is not None:
            request.add_header("Accept", accept)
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


def listed_grant_ids(inherited: dict) -> list[str]:
    """Identifiers of the grants the legacy formats list for a version (issue 7145).

    The deposit API returns each grant as {"id": "<funder>::<award number>"}; the
    public records API returns the award in full, with the same identifier as
    "internal_id" and no "id". They are no longer sent (issue 7155), only checked
    against the funding read through the records API, so a grant with neither
    stops the run rather than going unchecked.
    """
    result: list[str] = []
    for grant in inherited.get("grants") or []:
        grant_id = None
        if isinstance(grant, dict):
            grant_id = grant.get("id") if isinstance(grant.get("id"), str) else grant.get("internal_id")
        if not isinstance(grant_id, str) or not grant_id.strip():
            raise ReleaseError(f"a grant of the latest version has no identifier to check: {grant!r}")
        if grant_id not in result:
            result.append(grant_id)
    return result


def _text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _title(value: Any) -> bool:
    """A title as InvenioRDM keeps one: a non-empty mapping of language to non-empty text."""
    return isinstance(value, dict) and bool(value) and all(_text(k) and _text(v) for k, v in value.items())


def write_funding(entries: Any, whose: str) -> list[dict]:
    """Funding as the records API returns it, in the form it takes back (issue 7155).

    The API returns each funder and each award chosen from Zenodo's lists with
    their names and titles filled in, and keeps only their ids; they are sent back
    by id alone, a form it takes. An award typed in by hand has no id and is kept
    by its own fields, as the record holds them: nothing is added, so its title is
    the record's or none. An entry that names no funder, an award with neither id,
    number nor title, or an award title that is not a non-empty mapping of
    language to non-empty text (issue 7160) stops the run rather than being
    dropped without a word or refused by Zenodo after the upload.
    """
    if entries is None or entries == []:
        return []
    if not isinstance(entries, list):
        raise ReleaseError(f"the funding of {whose} is not a list: {entries!r}")
    result: list[dict] = []
    for entry in entries:
        funder = entry.get("funder") if isinstance(entry, dict) else None
        if isinstance(funder, dict) and _text(funder.get("id")):
            item: dict = {"funder": {"id": funder["id"]}}
        elif isinstance(funder, dict) and _text(funder.get("name")):
            item = {"funder": {"name": funder["name"]}}
        else:
            raise ReleaseError(f"a funding entry of {whose} names no funder: {entry!r}")
        award = entry.get("award")
        if isinstance(award, dict) and _text(award.get("id")):
            item["award"] = {"id": award["id"]}
        elif isinstance(award, dict) and (_text(award.get("number")) or award.get("title") is not None):
            if award.get("title") is not None and not _title(award["title"]):
                raise ReleaseError(f"an award title of {whose} is not a mapping of language to text: {entry!r}")
            item["award"] = {key: award[key] for key in AWARD_FIELDS if award.get(key)}
        elif award not in (None, {}):
            raise ReleaseError(f"an award of {whose} has no id, number or title: {entry!r}")
        if item not in result:
            result.append(item)
    return result


def funding_key(funding: list[dict]) -> list[str]:
    """The same funding in any order compares equal."""
    return sorted(json.dumps(entry, sort_keys=True) for entry in funding)


def check_funding_read(inherited: dict, funding: Any) -> None:
    """Stop if the records API's funding lacks an award the legacy formats list (issue 7155).

    Both describe the same version, so a difference means the records API was not
    read as expected, and carrying what it returned would drop an award.
    """
    held = set()
    for entry in funding or []:
        award = entry.get("award") if isinstance(entry, dict) else None
        if isinstance(award, dict):
            held.add(str(award.get("number") or str(award.get("id") or "").rsplit("::", 1)[-1]))
    missing = [g for g in listed_grant_ids(inherited) if g.rsplit("::", 1)[-1] not in held]
    if missing:
        raise ReleaseError(f"the latest version's funding read through the records API lacks the "
                           f"grants {missing} that the deposit API lists (issue 7155)")


def build_metadata(inherited: dict, citation: dict, version: str, date: str,
                   repository: str, ref: str) -> dict:
    """The metadata to send: an allowlist, never the draft's metadata as a whole.

    It carries no grants: the funding is written through the records API (issue 7155).
    """
    abstract = citation.get("abstract")
    if not isinstance(abstract, str) or not abstract.strip():
        raise ReleaseError("CITATION.cff has no abstract; Zenodo needs a description")
    metadata = {key: inherited[key] for key in INHERITED_FIELDS if inherited.get(key)}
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


def draft_problems(draft: dict, inherited: dict, target: dict, allowed_files: set[str],
                   draft_funding: Any, funding: list[dict]) -> list[str]:
    """Why a draft is not one this script opened or left (issues 7091, 7104); empty if it is.

    A draft opened for a new version holds the previous version's files and
    metadata; one left by a failed run of this release may also hold this archive
    or this run's metadata. Anything else is left alone. draft_funding is the
    draft's metadata.funding as the records API returns it, and funding the latest
    version's in the form write_funding gives (issue 7155).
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
    # The latest version's funding is what is written (issue 7150), so a draft may
    # hold that funding or none (left by an earlier run after its metadata was
    # written); other funding would be overwritten (issue 7151). It may have been
    # changed on Zenodo, or left by an earlier run that stopped while Zenodo had
    # saved only part of the funding write (issue 7160).
    try:
        held = funding_key(write_funding(draft_funding, "the draft"))
    except ReleaseError:
        held = None
    if held != [] and held != funding_key(funding):
        problems.append("its funding is not the latest version's (an earlier run that stopped "
                        "while writing the funding may have left it so)")
    return problems


def rdm_read(client: Client, path: str, what: str, auth: bool = True) -> dict:
    """A record or draft read through the records API in the InvenioRDM format (issue 7155)."""
    status, body = client.call("GET", path, auth=auth, accept=RDM_JSON)
    need(status, body, (200,), what)
    if not (isinstance(body, dict) and isinstance(body.get("metadata"), dict)
            and isinstance(body.get("access"), dict) and "grants" not in body["metadata"]):
        raise ReleaseError(f"{what} failed: the answer is not in the InvenioRDM format")
    return body


def stored_form(value: Any) -> Any:
    """A records API value as the API keeps it: each vocabulary entry by its id alone (issue 7155).

    The API fills in the title and other labels of an entry chosen from a
    vocabulary (a licence, an affiliation, a resource type) when it returns it,
    and some fields refuse it back that way: a licence must be given by its id or
    by text, not both.
    """
    if isinstance(value, dict):
        if _text(value.get("id")):
            return {"id": value["id"]}
        return {key: stored_form(item) for key, item in value.items()}
    if isinstance(value, list):
        return [stored_form(item) for item in value]
    return value


def stored_part(value: Any) -> Any:
    """A top-level part of a records API draft (metadata, access, ...) with each field in stored form.

    Applied field by field, so a part that carries an id of its own, as the
    parent record does, keeps its other fields.
    """
    if isinstance(value, dict):
        return {key: stored_form(item) for key, item in value.items()}
    return stored_form(value)


def funding_body(draft: dict, funding: list[dict]) -> dict:
    """The draft as read, with its funding replaced, in the form the records API takes back.

    The API replaces the metadata and custom fields as a whole, so both are sent
    in full; the files options are sent as read, so the default preview is kept;
    access, identifiers and the parent record are left out, which leaves them as
    they are.
    """
    metadata = {key: stored_form(value) for key, value in draft["metadata"].items() if key != "funding"}
    if funding:
        metadata["funding"] = funding
    body = {"metadata": metadata, "custom_fields": stored_form(draft.get("custom_fields") or {})}
    for key in ("files", "media_files"):
        options = draft.get(key)
        if isinstance(options, dict):
            body[key] = {k: options[k] for k in FILE_OPTIONS if k in options}
    return body


def funding_write_problems(before: dict, after: dict, funding: list[dict]) -> list[str]:
    """Why the draft read after the funding write is not the draft read before it plus that funding.

    before and after are both GET answers in the InvenioRDM format (issue 7160),
    never the PUT answer. Compared, each in stored form, so that labels Zenodo
    fills in do not count: every metadata field but funding, and custom_fields,
    access, pids and parent (absent on both sides counts as the same). Compared as
    read: the files and media_files options enabled, default_preview and order.
    The funding afterwards must be the funding written, in any order. Not
    compared: the file entries, links, revision, timestamps and anything else.
    """
    problems = []
    try:
        held = funding_key(write_funding(after["metadata"].get("funding"), "the draft"))
    except ReleaseError:
        held = None
    if held != funding_key(funding):
        problems.append(f"the draft holds the funding {after['metadata'].get('funding')!r}")
    old, new = stored_part(before["metadata"]), stored_part(after["metadata"])
    changed = [f"metadata.{key}" for key in sorted(set(old) | set(new))
               if key != "funding" and old.get(key) != new.get(key)]
    changed += [key for key in KEPT_PARTS if stored_part(before.get(key)) != stored_part(after.get(key))]
    for part in ("files", "media_files"):
        was = before.get(part) if isinstance(before.get(part), dict) else {}
        now = after.get(part) if isinstance(after.get(part), dict) else {}
        changed += [f"{part}.{option}" for option in FILE_OPTIONS if was.get(option) != now.get(option)]
    if changed:
        problems.append("the write also changed " + ", ".join(changed))
    return problems


def write_draft_funding(client: Client, path: str, funding: list[dict]) -> None:
    """Write the funding on the draft through the records API, changing nothing else (issue 7155).

    The PUT answer is used only for its status and the errors it reports: the
    draft is read again with GET and compared with the read made before the write
    (funding_write_problems), so the check does not rest on what the answer holds
    (issue 7160).
    """
    before = rdm_read(client, path, "reading the draft before writing its funding (issue 7155)")
    status, answer = client.call("PUT", path, funding_body(before, funding), accept=RDM_JSON)
    need(status, answer, (200,), "writing the funding through the records API (issue 7155)")
    problems = []
    if isinstance(answer, dict) and answer.get("errors"):
        problems.append("Zenodo reported " + json.dumps(answer["errors"], ensure_ascii=False)[:600])
    try:
        after = rdm_read(client, path, "reading the draft after writing its funding (issue 7155)")
    except ReleaseError as error:
        problems.append(str(error))
    else:
        problems += funding_write_problems(before, after, funding)
    if problems:
        raise ReleaseError("writing the funding through the records API (issue 7155) did not hold: "
                           + "; ".join(problems) + "; the draft was not published: look at it on Zenodo, "
                           "then run this again, which uploads the archive and writes the metadata and the "
                           "funding again, the licence, access and custom fields from the latest version "
                           "(issue 7158); if that run refuses the draft, discard it on Zenodo first")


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

    # The funding is the latest version's (issue 7150), read in the InvenioRDM
    # format, the only one that keeps an award typed in by hand (issue 7155).
    latest_rdm = rdm_read(client, f"/records/{latest}",
                          "reading the latest version's funding through the records API (issue 7155)", auth=False)
    check_funding_read(inherited, latest_rdm["metadata"].get("funding"))
    funding = write_funding(latest_rdm["metadata"].get("funding"), "the latest version")
    # So are the licence, access, custom fields and related identifiers: the
    # latest version's, read before any write, never a reused draft's (issue 7158).
    metadata = build_metadata(inherited, citation, version, args.date, args.repository, args.ref)
    size = args.archive.stat().st_size
    print(f"Archive: {args.archive.name} ({size} bytes)")
    print(json.dumps(metadata, indent=1, ensure_ascii=False))
    print("The licence, access, custom fields and related identifiers above are taken from the latest "
          "version (with this ref's source tree link), never from a draft (issue 7158).")
    if funding:
        print("Funding, written after the metadata through the records API as metadata.funding (issue 7155). "
              "That write sends the draft's whole metadata and custom fields back as it reads them, each "
              "vocabulary entry (licence, resource type, affiliation, ...) by its id alone. The funding:")
        print(json.dumps(funding, indent=1, ensure_ascii=False))
    else:
        print("Funding: none; the latest version has none, so the records API is not written (issue 7155).")
    dropped = dropped_fields(inherited, metadata)
    if dropped:
        print("Not carried over from the previous version: " + ", ".join(dropped))
    if args.dry_run:
        message = f"Dry run: {version} would be archived under {concept_doi}; nothing was created."
        print(message)
        return message

    draft_url, listed = open_draft(client, latest, concept)
    status, draft = client.call("GET", draft_url)
    need(status, draft, (200,), "reading the draft")
    records_draft = f"/records/{draft['id']}/draft"
    draft_rdm = rdm_read(client, records_draft, "reading the draft's funding through the records API (issue 7155)")
    problems = draft_problems(draft, inherited, metadata, latest_files | {args.archive.name},
                              draft_rdm["metadata"].get("funding"), funding)
    if problems:
        raise ReleaseError(f"the draft {draft_url} on Zenodo cannot be reused ("
                           + "; ".join(problems) + "), so it was left alone; finish or "
                           "discard it on Zenodo, then run this again")
    if listed:
        print(f"Reusing the draft {draft.get('id')} left by an earlier run")
    from_draft = build_metadata(draft.get("metadata", {}), citation, version, args.date,
                                args.repository, args.ref)
    differs = sorted(k for k in set(from_draft) | set(metadata) if from_draft.get(k) != metadata.get(k))
    if differs:
        print(f"The draft does not hold the latest version's {', '.join(differs)}; the latest version's "
              "are written (issue 7158).")
    for inherited_file in draft.get("files") or []:
        status, body = client.call("DELETE", f"{draft_url}/files/{inherited_file['id']}")
        need(status, body, (204,), "removing the file " + str(inherited_file.get("filename")))
    with open(args.archive, "rb") as handle:
        status, body = client.call("PUT", f"{draft['links']['bucket']}/{args.archive.name}",
                                   handle, content_type="application/octet-stream", length=size)
    need(status, body, (200, 201), "uploading " + args.archive.name)
    status, body = client.call("PUT", draft_url, {"metadata": metadata})
    need(status, body, (200,), "writing the metadata")
    # The metadata write replaces the draft's funding with none, so the funding is
    # written after it: the latest version's, as previewed and checked before any
    # write, never the draft's (issues 7150, 7155).
    if funding:
        write_draft_funding(client, records_draft, funding)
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
