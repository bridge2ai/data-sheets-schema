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
   published last, issue 7095). Then stops if an edit of the latest version is
   open on Zenodo (its Edit button was used and the edit was neither published
   nor discarded), whether or not the edit changed anything: the latest
   version's deposition, read with the token, then has the state "inprogress",
   and the deposit API answers that read with the open edit, not the published
   version, so the edit's values would reach the new version (issue 7161). A dry
   run with a token stops on it too; a dry run without a token cannot see it.
5. Unless --dry-run: opens a new-version draft, or reuses the one draft a failed
   run left for this concept. Zenodo hands back an existing draft whichever way
   it is asked, so every draft is checked before it is changed: it must hold
   only the latest version's files or this archive, and keep the latest
   version's title, creators and version or this run's (issues 7091, 7104),
   and the latest version's funding or none (issue 7151), read through the
   records API (issue 7155).
   Then it removes the inherited files, uploads the source archive, writes the
   metadata, writes the funding, compares the draft with the published latest
   version (issues 7161, 7162) and publishes.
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
a reused draft that holds others is overwritten with the latest version's, and
the fields that differed are named in the log (issue 7162).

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
holds exactly that funding and, compared with the read just before the funding
write, the same other metadata, custom fields, access, identifiers, parent and
file options (funding_write_problems lists what is compared). That check is
relative: it shows what the funding write changed, not what the metadata write
before it lost.

Then, on every run, whether or not funding was written, the draft about to be
published is read in the InvenioRDM format and compared with the published
latest version as the records API returned it before any write
(end_state_problems, issues 7161 and 7162): its licence (metadata.rights),
custom fields and access, in stored form, must be the latest version's, and its
funding the funding written, or none if the latest version has none. Any
difference stops the run before publishing. Related identifiers are not
compared: this ref's source tree link replaces the earlier one by design.
A latest version that the deposit API's legacy format cannot carry back whole
(no licence, or a licence with no legacy id, several licences, journal:,
imprint:, meeting:, thesis:, legacy: or part_of: custom fields, a restricted
record) therefore stops at this check on every run, and an embargoed one at the
metadata write, which sends its access right without the embargo date; such a
record needs this script changed before it can be released.

The funding written is the latest version's as the records API returns it: each
funder by its id (or its name, if it has no id), and each award by its id if it
was chosen from Zenodo's award list, or else by the number, title, identifiers,
acronym and program the record holds. The script adds no award title of its
own: the title, if any, is the record's. An empty title ({}, "" or none) counts
as none; any other must map two-letter language codes to text, as Zenodo's
award schema requires (issue 7162). That schema has needed only one of a number
and a title since 2024 (record 13964136's award had a number and no title on
2026-12-19).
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
# Parts of the draft the funding write could change that a rerun does not set
# again (issue 7162): the deposit API's metadata write replaces the metadata,
# custom fields and access, and sets the files' enabled and default preview
# options (InvenioRDM unsets a default preview it is not sent); nothing else.
NOT_WRITTEN_AGAIN = ("pids", "parent", "files.order", "media_files.enabled", "media_files.order")
# The keys of an award title in Zenodo's award schema, i18n_strings (issue 7162).
LANGUAGE = re.compile(r"[a-z]{2}")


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


def award_title(value: Any, whose: str, entry: Any) -> dict | None:
    """An award title in the form the records API takes back, or None for none (issue 7162).

    An empty title ({}, "" or None) is none. Any other must be a mapping whose
    keys are two lower-case letters and whose values are strings, empty ones
    included, as Zenodo's award schema (i18n_strings) takes them; anything else
    stops the run rather than being refused by Zenodo after the upload.
    """
    if value is None or value == "" or value == {}:
        return None
    if isinstance(value, dict) and all(isinstance(key, str) and LANGUAGE.fullmatch(key) and isinstance(text, str)
                                       for key, text in value.items()):
        return value
    raise ReleaseError(f"an award title of {whose} is not a mapping of two-letter language codes to text: "
                       f"{entry!r}")


def write_funding(entries: Any, whose: str) -> list[dict]:
    """Funding as the records API returns it, in the form it takes back (issue 7155).

    The API returns each funder and each award chosen from Zenodo's lists with
    their names and titles filled in, and keeps only their ids; they are sent back
    by id alone, a form it takes. An award typed in by hand has no id and is kept
    by its own fields, as the record holds them: nothing is added, so its title is
    the record's or none, and an empty one is none (award_title). An entry that
    names no funder, an award with neither id, number nor title, or an award
    title Zenodo would refuse (issues 7160, 7162) stops the run rather than being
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
        elif isinstance(award, dict) and award:
            title = award_title(award.get("title"), whose, entry)
            if not (_text(award.get("number")) or title):
                raise ReleaseError(f"an award of {whose} has no id, number or title: {entry!r}")
            fields = dict(award, title=title)
            item["award"] = {key: fields[key] for key in AWARD_FIELDS if fields.get(key)}
        elif award is not None and award != {}:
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


def changed_parts(before: dict, after: dict) -> list[str]:
    """The parts of the draft, other than its funding, that differ between two reads (issue 7160).

    Compared, each in stored form, so that labels Zenodo fills in do not count:
    every metadata field but funding, and custom_fields, access, pids and parent
    (absent on both sides counts as the same). Compared as read: the files and
    media_files options enabled, default_preview and order.
    """
    old, new = stored_part(before["metadata"]), stored_part(after["metadata"])
    changed = [f"metadata.{key}" for key in sorted(set(old) | set(new))
               if key != "funding" and old.get(key) != new.get(key)]
    changed += [key for key in KEPT_PARTS if stored_part(before.get(key)) != stored_part(after.get(key))]
    for part in ("files", "media_files"):
        was = before.get(part) if isinstance(before.get(part), dict) else {}
        now = after.get(part) if isinstance(after.get(part), dict) else {}
        changed += [f"{part}.{option}" for option in FILE_OPTIONS if was.get(option) != now.get(option)]
    return changed


def funding_write_problems(before: dict, after: dict, funding: list[dict]) -> list[str]:
    """Why the draft read after the funding write is not the draft read before it plus that funding.

    before and after are both GET answers in the InvenioRDM format (issue 7160),
    never the PUT answer. The funding afterwards must be the funding written, in
    any order, and nothing else may have changed (changed_parts lists what is
    compared). Not compared: the file entries, links, revision, timestamps and
    anything else. This check is relative: what the metadata write before it
    lost is missing from both reads and passes, which end_state_problems, a
    comparison with the published latest version, is there to catch (issue 7162).
    """
    problems = []
    try:
        held = funding_key(write_funding(after["metadata"].get("funding"), "the draft"))
    except ReleaseError:
        held = None
    if held != funding_key(funding):
        problems.append(f"the draft holds the funding {after['metadata'].get('funding')!r}")
    changed = changed_parts(before, after)
    if changed:
        problems.append("the write also changed " + ", ".join(changed))
    return problems


# What to do after a stop that left a draft whose metadata a rerun writes again (issue 7162).
RERUN_ONCE = ("Run this again once: it uploads the archive and writes the metadata and any funding again, "
              "with the licence, access, custom fields and related identifiers from the latest version "
              "(issue 7158). If it stops at this step again, do not run it again: discard the draft on "
              "Zenodo and report it (issue 7162).")


def rerun_advice(changed: list[str]) -> str:
    """What to do after the funding write changed the parts named (issue 7162).

    A rerun writes the metadata, custom fields, access and the files' enabled and
    default preview options again, so a change to those is undone by it; a change
    to anything in NOT_WRITTEN_AGAIN would be in the rerun's own read before its
    funding write, pass its check and be published, so the draft is discarded first.
    """
    kept = [part for part in changed if part in NOT_WRITTEN_AGAIN]
    if not kept:
        return RERUN_ONCE
    advice = (f"A rerun would not set {', '.join(kept)} again, so discard the draft on Zenodo before "
              "running this again (issue 7162).")
    if "parent" in kept:
        advice += (" The parent record is shared by every version, and discarding the draft does not undo a "
                   "change to it: look at the record on Zenodo and report it.")
    return advice


def write_draft_funding(client: Client, path: str, funding: list[dict]) -> dict:
    """Write the funding on the draft through the records API, changing nothing else (issue 7155).

    The PUT answer is used only for its status and the errors it reports: the
    draft is read again with GET and compared with the read made just before the
    write (funding_write_problems), so the check does not rest on what the answer
    holds (issue 7160). Returns that second read, which the caller compares with
    the published latest version (end_state_problems). Every stop here says
    whether to run again or discard the draft first (issue 7162).
    """
    try:
        before = rdm_read(client, path, "reading the draft before writing its funding (issue 7155)")
        status, answer = client.call("PUT", path, funding_body(before, funding), accept=RDM_JSON)
        need(status, answer, (200,), "writing the funding through the records API (issue 7155)")
    except ReleaseError as error:
        raise ReleaseError(f"{error}; the draft was not published. {RERUN_ONCE}") from None
    problems: list[str] = []
    changed: list[str] = []
    if isinstance(answer, dict) and answer.get("errors"):
        problems.append("Zenodo reported " + json.dumps(answer["errors"], ensure_ascii=False)[:600])
    try:
        after = rdm_read(client, path, "reading the draft after writing its funding (issue 7155)")
    except ReleaseError as error:
        problems.append(str(error))
    else:
        problems += funding_write_problems(before, after, funding)
        changed = changed_parts(before, after)
    if problems:
        raise ReleaseError("writing the funding through the records API (issue 7155) did not hold: "
                           + "; ".join(problems) + "; the draft was not published. " + rerun_advice(changed))
    return after


def settled(value: Any) -> Any:
    """A value with None, empty mappings and empty lists left out of every mapping in it.

    So that a field Zenodo leaves out and one it gives as null or empty compare
    the same; an empty value on its own becomes None.
    """
    if isinstance(value, dict):
        kept = {key: settled(item) for key, item in value.items()}
        value = {key: item for key, item in kept.items() if item is not None}
    elif isinstance(value, list):
        value = [settled(item) for item in value]
    return None if value in ({}, []) else value


def access_form(access: Any) -> Any:
    """A records API access block as it bears on a version (issue 7161).

    The status is left out: Zenodo computes it when it returns a record, from
    the record and files protection and the embargo, which are compared, and
    from whether the record holds files, which is not. An embargo that is not
    active is no embargo: it restricts nothing, and the date and reason Zenodo
    keeps for a lifted one are not carried by the deposit API's access_right.
    """
    if not isinstance(access, dict):
        return settled(access)
    form = {key: value for key, value in access.items() if key != "status"}
    embargo = settled(form.get("embargo"))
    form["embargo"] = None if isinstance(embargo, dict) and not embargo.get("active") else embargo
    return settled(form)


def end_state(record: dict) -> dict:
    """The parts of a records API record the end-state check compares, each in stored form."""
    return {
        "metadata.rights": settled(stored_form((record.get("metadata") or {}).get("rights"))),
        "custom_fields": settled(stored_part(record.get("custom_fields"))),
        "access": access_form(record.get("access")),
    }


def _shown(value: Any) -> str:
    return "none" if value is None else json.dumps(value, ensure_ascii=False, sort_keys=True)[:300]


def end_state_problems(draft: dict, latest: dict, funding: list[dict]) -> list[str]:
    """Why the draft about to be published does not carry what the latest version carries (issues 7161, 7162).

    draft is the draft read through the records API after every write; latest
    is the published latest version read through the records API before any
    write. Compared, in stored form and with an absent, null or empty value
    counting as none (settled): metadata.rights, custom_fields, and access
    without its status (access_form). The draft's funding must be the funding
    written, in any order, or none if the latest version has none. Not compared:
    what the release sets itself (title, description, creators, keywords,
    version, dates), the related identifiers (this ref's source tree link
    replaces the earlier one by design), and what Zenodo sets for each version
    (identifiers, files, links, revision, timestamps).
    """
    mine, theirs = end_state(draft), end_state(latest)
    problems = [f"{part}: the draft holds {_shown(mine[part])}, the latest version {_shown(theirs[part])}"
                for part in mine if mine[part] != theirs[part]]
    held_funding = draft["metadata"].get("funding")
    try:
        held = funding_key(write_funding(held_funding, "the draft"))
    except ReleaseError:
        held = None
    if held != funding_key(funding):
        problems.append(f"funding: the draft holds {_shown(held_funding)}, the latest version's funding as "
                        f"written is {_shown(funding or None)}")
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
    edit_open = False
    if not client.token:
        if not (args.dry_run and args.allow_no_token):
            raise ReleaseError("ZENODO_TOKEN is not set, so the token cannot be checked")
        print("Dry run without a token: the token was not checked, and whether an edit of the latest version "
              "is open on Zenodo cannot be seen without it (issue 7161).")
    else:
        status, deposition = client.call("GET", f"/deposit/depositions/{latest}")
        need(status, deposition, (200,), "reading the latest version with the token")
        inherited = deposition.get("metadata", {})
        latest_files |= {f.get("filename") for f in deposition.get("files") or []}
        # Zenodo answers this read with the record's open edit, if it has one,
        # marked "inprogress", rather than with the published version (issue 7161).
        edit_open = deposition.get("state") == "inprogress"
        print("The token can edit the record.")

    archived = archived_versions(client, concept)
    if version in archived:
        message = f"{version} is already on Zenodo under {concept_doi}; nothing to do."
        print(message)
        return message
    check_order(version, archived, args.allow_older)
    if edit_open:
        raise ReleaseError("an edit of the latest version is open on Zenodo (its Edit button was used and the "
                           "edit was neither published nor discarded), and the deposit API returns the edit's "
                           "values in place of the published ones (issue 7161); publish or discard the edit, "
                           "then run this again")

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
        final = write_draft_funding(client, records_draft, funding)
    else:
        try:
            final = rdm_read(client, records_draft, "reading the draft before publishing it (issue 7161)")
        except ReleaseError as error:
            raise ReleaseError(f"{error}; the draft was not published. {RERUN_ONCE}") from None
    # Whatever was written, the draft must carry the published latest version's
    # licence, access, custom fields and funding (issues 7161, 7162).
    problems = end_state_problems(final, latest_rdm, funding)
    if problems:
        raise ReleaseError(f"the draft {draft_url} does not carry what the latest version carries (issues 7161, "
                           "7162): " + "; ".join(problems) + "; the draft was not published. " + RERUN_ONCE)
    print("The draft carries the latest version's licence, access, custom fields and funding (issue 7161).")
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
