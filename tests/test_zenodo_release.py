"""Tests for scripts/zenodo_release.py and the workflow that runs it (issue 7029).

Zenodo is replaced by a fake client that answers by method and path and records
every call, so these tests make no network request. Each endpoint answers in the
shape Zenodo gives it (issue 7107): the public records API in the shape of record
13964136 as read on 2026-12-17 (licence object, resource type, version relations,
a date without its value), and the legacy deposition API in its own shape
(licence string, upload type, reserved DOI, submitted flag). Names and text are
replaced, and two related identifiers are added. The fake behaves as Zenodo's
current software does where the script once assumed otherwise: its metadata
update refuses a date without a value (issue 7087), its draft listing ignores
the status filter, and newversion hands back an existing draft (issue 7104).
Its records API (issue 7155) saves the parts of a draft update that pass the
schema and reports the rest as errors, refuses the whole update with HTTP 400
when an award id is not on the award list (checked when the draft is committed,
so nothing is saved), and unsets the default preview when that file is removed,
as InvenioRDM does (issue 7160). Its legacy metadata update replaces the draft's
metadata, custom fields and access as a whole, gives a draft sent no licence
Zenodo's default one and unsets the default preview (issue 7162); and its
deposition read answers with the latest version's open edit, marked
"inprogress", when a test opens one (issue 7161).
"""
from __future__ import annotations

import copy
import importlib.util
import json
import os
import re
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("zenodo_release", ROOT / "scripts" / "zenodo_release.py")
assert spec is not None and spec.loader is not None
zr = importlib.util.module_from_spec(spec)
sys.modules["zenodo_release"] = zr
spec.loader.exec_module(zr)

API = zr.ZENODO_API
CONCEPT = "900"
LATEST = "901"
LATEST_URL = f"{API}/deposit/depositions/{LATEST}"
DRAFT = f"{API}/deposit/depositions/950"
BUCKET = f"{API}/files/bucket-950"
REPO = "example-org/example"
LATEST_FILE = "example-1.0.0.tar.gz"
ARCHIVE = "example-2.0.0.tar.gz"

CITATION = {
    "cff-version": "1.2.0",
    "title": "Example schema",
    "abstract": "An example abstract.",
    "version": "2.0.0",
    "doi": "10.5281/zenodo.900",
    "keywords": ["one", "two"],
    "authors": [
        {"family-names": "Doe", "given-names": "Jane Q.",
         "orcid": "https://orcid.org/0000-0002-1825-0097", "affiliation": "Example Lab"},
        {"family-names": "Roe", "given-names": "Rick"},
    ],
}
SCHEMA = {"id": "https://example.org/schema", "version": "2.0.0"}
RELATED = [
    {"identifier": "https://example.org/paper", "relation": "isCitedBy"},
    {"identifier": f"https://github.com/{REPO}/tree/1.0.0", "relation": "isSupplementTo"},
]
CUSTOM = {"code:codeRepository": f"https://github.com/{REPO}",
          "code:developmentStatus": {"id": "active", "title": {"en": "Active"}}}
CREATORS = [{"name": "doe, jane", "affiliation": "Example Lab", "orcid": "0000-0002-1825-0097"}]
# GET /records/{id}: the public records API.
RECORD_MD = {
    "title": "Old title", "description": "<p>Old description.</p>", "version": "1.0.0",
    "publication_date": "2024-10-21", "doi": "10.5281/zenodo.901", "access_right": "open",
    "license": {"id": "mit-license"}, "resource_type": {"title": "Software", "type": "software"},
    "creators": CREATORS, "dates": [{"type": "created"}], "custom": CUSTOM,
    "relations": {"version": [{"index": 0, "is_last": True,
                               "parent": {"pid_type": "recid", "pid_value": CONCEPT}}]},
    "related_identifiers": RELATED,
}
# GET /deposit/depositions/{id}: the legacy deposition API.
DEPOSITION_MD = {
    "title": "Old title", "description": "<p>Old description.</p>", "version": "1.0.0",
    "publication_date": "2024-10-21", "doi": "10.5281/zenodo.901",
    "prereserve_doi": {"doi": "10.5281/zenodo.901", "recid": 901}, "upload_type": "software",
    "access_right": "open", "license": "mit-license", "creators": CREATORS,
    "dates": [{"type": "created"}], "custom": CUSTOM, "related_identifiers": RELATED,
}
FRESH_DRAFT_MD = dict(DEPOSITION_MD, version=None, publication_date=None, doi=None,
                      prereserve_doi={"doi": "10.5281/zenodo.950", "recid": 950})
# Funding (issues 7145, 7155); funder and awards invented. The records API in the
# InvenioRDM format returns it as record 13964136 did on 2026-12-19: an award
# typed in by hand, a funder id and an award number without a title. The legacy
# formats as zenodo-rdm's serializers write it (site/zenodo_rdm/legacy, read
# 2026-12-18): the deposit API returns only the identifier, the public records
# API the award in full, with the identifier as internal_id and no id.
FUNDER_ID = "0abcd1234"
FUNDER = {"id": FUNDER_ID, "name": "Example Funder"}
FUNDING = [{"funder": FUNDER, "award": {"number": "EX0001"}}]
FUNDING_SENT = [{"funder": {"id": FUNDER_ID}, "award": {"number": "EX0001"}}]
GRANT_ID = f"{FUNDER_ID}::EX0001"
DEPOSITION_GRANTS = [{"id": GRANT_ID}]
RECORD_GRANTS = [{"code": "EX0001", "internal_id": GRANT_ID, "funder": {"name": "Example Funder"}}]
# Zenodo's award list: an award chosen from it is returned with its labels and kept by its id.
LISTED_AWARD_ID = f"{FUNDER_ID}::EX0002-01"
AWARDS = {LISTED_AWARD_ID: {"number": "EX0002-01", "title": {"en": "Example listed award"},
                            "identifiers": [{"identifier": "https://example.org/award", "scheme": "url"}]}}
LISTED_FUNDING = [{"funder": FUNDER, "award": {"id": LISTED_AWARD_ID, **AWARDS[LISTED_AWARD_ID]}}]
LISTED_FUNDING_SENT = [{"funder": {"id": FUNDER_ID}, "award": {"id": LISTED_AWARD_ID}}]

# The InvenioRDM format, in the shape of record 13964136 as read on 2026-12-19
# (GET /records/{id} with Accept: application/vnd.inveniordm.v1+json). The draft is
# kept as InvenioRDM keeps it (entries chosen from a vocabulary by id alone) and
# returned with their labels filled in from these tables.
RDM = zr.RDM_JSON
LABELS = {
    "rights": {"mit": {"title": {"en": "MIT License"}, "description": {"en": "A short licence."},
                       "props": {"url": "https://opensource.org/licenses/MIT", "scheme": "spdx"}}},
    "resource_type": {"software": {"title": {"en": "Software"}}},
    "affiliations": {"0lab00001": {"name": "Example Lab",
                                   "identifiers": [{"identifier": "0lab00001", "scheme": "ror"}]}},
    "dates": {"created": {"title": {"en": "Created"}}},
    "code:developmentStatus": {"active": {"title": {"en": "Active"}}},
}
RDM_STORED_MD = {
    "resource_type": {"id": "software"},
    "creators": [{"person_or_org": {"type": "personal", "name": "doe, jane", "given_name": "jane",
                                    "family_name": "doe",
                                    "identifiers": [{"identifier": "0000-0002-1825-0097", "scheme": "orcid"}]},
                  "affiliations": [{"id": "0lab00001"}]}],
    "title": "Old title", "publisher": "Zenodo", "publication_date": "2024-10-21",
    "subjects": [{"subject": "one"}],
    "dates": [{"date": "2024-10-21", "type": {"id": "created"}}],
    "version": "1.0.0", "rights": [{"id": "mit"}], "description": "<p>Old description.</p>",
}
RDM_STORED_CUSTOM = {"code:codeRepository": f"https://github.com/{REPO}",
                     "code:developmentStatus": {"id": "active"}}
RDM_ACCESS = {"record": "public", "files": "public", "embargo": {"active": False, "reason": None},
              "status": "open"}


def rdm_labelled(value, field=None):
    """A stored InvenioRDM value as the records API returns it: vocabulary entries labelled."""
    if isinstance(value, list):
        return [rdm_labelled(item, field) for item in value]
    if not isinstance(value, dict):
        return value
    if field == "funding":
        entry = dict(value)
        if isinstance(entry.get("funder"), dict) and entry["funder"].get("id") == FUNDER_ID:
            entry["funder"] = dict(entry["funder"], name=FUNDER["name"])
        award = entry.get("award")
        if isinstance(award, dict) and award.get("id") in AWARDS:
            entry["award"] = {"id": award["id"], **AWARDS[award["id"]]}
        return entry
    if "id" in value and field in LABELS:
        return {"id": value["id"], **LABELS[field].get(value["id"], {})}
    if field == "dates":
        return {**value, "type": rdm_labelled(value["type"], "dates")}
    return {key: rdm_labelled(item, key) for key, item in value.items()}


def rdm_stored(value):
    """What InvenioRDM keeps of a validated value: each vocabulary entry by its id."""
    if isinstance(value, dict):
        return {"id": value["id"]} if value.get("id") else {k: rdm_stored(v) for k, v in value.items()}
    if isinstance(value, list):
        return [rdm_stored(item) for item in value]
    return value


def rdm_metadata_problems(metadata: dict) -> list[dict]:
    """What InvenioRDM's draft schema refuses in a draft update, as its errors list."""
    errors = []
    for i, right in enumerate(metadata.get("rights") or []):
        if right.get("id") and len(right) > 1:  # RightsSchema.validate_rights
            errors.append({"field": f"metadata.rights.{i}", "messages": [
                "Only an existing id or free text title/description/link is accepted, "
                "but not both cases at the same time"]})
    for i, entry in enumerate(metadata.get("funding") or []):
        funder, award = entry.get("funder") or {}, entry.get("award")
        if not (funder.get("id") or funder.get("name")):
            errors.append({"field": f"metadata.funding.{i}.funder",
                           "messages": ["An existing id or a free text name must be present."]})
        elif award is not None and not (award.get("id") or award.get("number") or award.get("title")):
            errors.append({"field": f"metadata.funding.{i}.award",
                           "messages": ["An existing id or either number or title must be present."]})
    return errors


def rdm_relation_problem(metadata: dict) -> str | None:
    """An award id not on the award list. InvenioRDM checks relations when it commits
    the draft (RelationsField.pre_commit), so the whole update fails with HTTP 400 and
    nothing is saved; this is how the deposit API's refusal arose too (issue 7160)."""
    for entry in metadata.get("funding") or []:
        award = entry.get("award") if isinstance(entry, dict) else None
        if isinstance(award, dict) and award.get("id") and award["id"] not in AWARDS:
            return f"Invalid value {award['id']}."
    return None


def legacy_put_problem(metadata: dict) -> str | None:
    """What Zenodo's legacy deserializer would refuse in a metadata update."""
    for date in metadata.get("dates") or []:
        if not (date.get("start") or date.get("end")):
            return "Invalid date provided."
    for grant in metadata.get("grants") or []:
        # load_funding reads each grant's id and refuses an entry without one.
        if not (isinstance(grant, dict) and isinstance(grant.get("id"), str)):
            return "Invalid grant value provided"
        # ...and turns it into an award id, which must be on the award list (issue 7155).
        if grant["id"] not in AWARDS:
            return f'{{"status": 400, "message": "Invalid value {grant["id"]}."}}'
    licence = metadata.get("license")
    if licence is not None and not (isinstance(licence, str) or (isinstance(licence, dict) and "id" in licence)):
        return "Invalid license value provided"
    return None


# Legacy licence ids and the InvenioRDM ids Zenodo's legacy deserializer turns them into.
LEGACY_LICENCES = {"mit-license": "mit", "CC-BY-4.0": "cc-by-4.0"}


def rdm_access_from_legacy(access_right) -> dict:
    """The access InvenioRDM keeps after a legacy update (LegacySchema.load_access), as the API returns it."""
    files = "public" if access_right in (None, "open") else "restricted"
    return {"record": "public", "files": files, "embargo": {"active": False, "reason": None},
            "status": "open" if files == "public" else "restricted"}


def rdm_from_legacy(metadata: dict) -> dict:
    """The draft metadata InvenioRDM keeps after a legacy update: replaced as a whole.

    A legacy update that names no licence for an open record is given CC-BY-4.0
    (LegacySchema.load_default_license, issue 7162).
    """
    stored = {"resource_type": {"id": "software"}, "title": metadata["title"], "publisher": "Zenodo",
              "publication_date": metadata["publication_date"], "version": metadata["version"],
              "description": metadata["description"],
              "creators": [{"person_or_org": {"type": "personal", "name": c["name"]},
                            **({"affiliations": [{"name": c["affiliation"]}]} if c.get("affiliation") else {})}
                           for c in metadata["creators"]]}
    licence = metadata.get("license")
    if "license" not in metadata and metadata.get("access_right", "open") in ("open", "embargoed"):
        licence = "CC-BY-4.0"
    if licence:
        licence_id = licence["id"] if isinstance(licence, dict) else licence
        stored["rights"] = [{"id": LEGACY_LICENCES.get(licence_id, licence_id)}]
    if metadata.get("keywords"):
        stored["subjects"] = [{"subject": k} for k in metadata["keywords"]]
    if metadata.get("grants"):
        stored["funding"] = [{"funder": {"id": g["id"].split("::")[0]}, "award": {"id": g["id"]}}
                             for g in metadata["grants"]]
    return stored


UNSET = object()


class FakeClient:
    def __init__(self, api=API, token: str | None = "secret", versions=("1.0.0",), newversion_status=201,
                 drafts=None, draft_files=(LATEST_FILE,), draft_metadata=None, verify=None, initial=None,
                 deposition_metadata=None, funding=None, draft_funding=UNSET, funding_put=None,
                 latest_state="done", latest_md=None, latest_custom=None, after_legacy_put=None):
        self.api = api
        self.token = token
        self.calls = []
        self.accepts = []
        self.versions = list(versions)
        self.newversion_status = newversion_status
        self.drafts = drafts or []
        self.draft_files = list(draft_files)
        self.draft_metadata = dict(FRESH_DRAFT_MD if draft_metadata is None else draft_metadata)
        self.deposition_metadata = dict(DEPOSITION_MD if deposition_metadata is None else deposition_metadata)
        self.verify = list(verify or [])
        self.initial = initial
        self.resolves = 0
        self.uploaded: tuple | None = None
        self.metadata: dict = {}
        # The deposition's state: "inprogress" when the latest version has an open
        # edit, whose metadata (deposition_metadata) the deposit API then returns (issue 7161).
        self.latest_state = latest_state
        # The records API (issue 7155): the latest version's funding as it returns
        # it, and the draft as InvenioRDM keeps it; newversion copies the funding,
        # the metadata and the custom fields. latest_md changes the latest
        # version's stored metadata (None removes a field), latest_custom adds to
        # its custom fields (issue 7162).
        self.funding = funding
        self.latest_md = {k: v for k, v in {**RDM_STORED_MD, **(latest_md or {})}.items() if v is not None}
        self.latest_custom = dict(RDM_STORED_CUSTOM, **(latest_custom or {}))
        self.after_legacy_put = after_legacy_put
        self.files_held = list(self.draft_files)
        self.rdm_draft = {"metadata": {k: v for k, v in self.latest_md.items()
                                       if k not in ("version", "publication_date")},
                          "custom_fields": dict(self.latest_custom), "access": dict(RDM_ACCESS),
                          "pids": {"doi": {"identifier": "10.5281/zenodo.950", "provider": "datacite"}},
                          "parent": {"id": CONCEPT, "access": {"owned_by": {"user": "1"}}, "communities": {},
                                     "pids": {"doi": {"identifier": f"10.5281/zenodo.{CONCEPT}",
                                                      "provider": "datacite"}}},
                          "files": {"enabled": True, "order": []},
                          "media_files": {"enabled": False, "order": []}}
        if LATEST_FILE in self.files_held:  # newversion copies the latest version's default preview
            self.rdm_draft["files"]["default_preview"] = LATEST_FILE
        held = funding if draft_funding is UNSET else draft_funding
        if held is not None:
            self.rdm_draft["metadata"]["funding"] = rdm_stored(held)
        # How the records API answers the draft update: None as InvenioRDM does,
        # else (status, body) or a function of the body it was sent.
        self.funding_put = funding_put
        self.funding_body: dict | None = None

    def latest_deposition(self):
        return {"id": int(LATEST), "conceptrecid": CONCEPT, "submitted": True, "state": self.latest_state,
                "metadata": dict(self.deposition_metadata),
                "files": [{"id": "f0", "filename": LATEST_FILE}], "links": {"self": LATEST_URL}}

    def rdm_draft_dump(self):
        dump = {"id": "950", "is_draft": True, "links": {"self": f"{API}/records/950/draft"},
                "ui": {"publication_date_l10n_long": "None"},
                **{k: rdm_labelled(v) for k, v in self.rdm_draft.items() if k not in ("files", "media_files")}}
        dump["metadata"] = {k: rdm_labelled(v, k) for k, v in self.rdm_draft["metadata"].items()}
        names = self.files_held
        dump["files"] = dict(self.rdm_draft["files"], count=len(names), entries={n: {"key": n} for n in names})
        dump["media_files"] = dict(self.rdm_draft["media_files"], count=0, entries={})
        return copy.deepcopy(dump)

    def rdm_update(self, body):
        """InvenioRDM's draft update: validated parts replace the draft, the rest are errors."""
        self.funding_body = body
        if callable(self.funding_put):
            return self.funding_put(self, body)
        if self.funding_put is not None:
            return self.funding_put
        problem = rdm_relation_problem(body.get("metadata") or {})
        if problem:  # the whole update fails and nothing is saved
            return 400, {"error": json.dumps({"status": 400, "message": problem})}
        metadata = dict(body.get("metadata") or {})
        errors = rdm_metadata_problems(metadata)
        for error in errors:  # a lax load leaves out what failed
            metadata.pop(error["field"].split(".")[1], None)
        self.rdm_draft["metadata"] = rdm_stored(metadata)
        self.rdm_draft["custom_fields"] = rdm_stored(body.get("custom_fields") or {})
        for key in ("files", "media_files", "access", "pids"):
            if key in body:
                self.rdm_draft[key] = dict(body[key])
        dump = self.rdm_draft_dump()
        if errors:
            dump["errors"] = errors
        return 200, dump

    def call(self, method, url, data=None, *, content_type="application/json", auth=True, length=None,
             accept=None):
        path = url[len(self.api):] if url.startswith(self.api) else url
        self.calls.append((method, path))
        self.accepts.append(accept)
        if auth:
            assert self.token, "an authenticated call was made without a token"
        if path in (f"/records/{LATEST}", "/records/950/draft") and accept != RDM:
            # The records API answers in Zenodo's legacy format unless asked for InvenioRDM's.
            return 200, {"id": 950, "metadata": {"grants": RECORD_GRANTS}, "conceptrecid": CONCEPT}
        if method == "GET" and path == f"/records/{LATEST}":
            metadata = {k: rdm_labelled(v, k) for k, v in self.latest_md.items()}
            if self.funding is not None:
                metadata["funding"] = self.funding
            return 200, {"id": LATEST, "is_draft": False, "metadata": metadata, "access": dict(RDM_ACCESS),
                         "custom_fields": rdm_labelled(self.latest_custom),
                         "pids": {"doi": {"identifier": "10.5281/zenodo.901", "provider": "datacite"}}}
        if method == "GET" and path == "/records/950/draft":
            return 200, self.rdm_draft_dump()
        if method == "PUT" and path == "/records/950/draft":
            assert auth and isinstance(data, dict)
            return self.rdm_update(data)
        if method == "GET" and path == f"/records/{CONCEPT}":
            self.resolves += 1
            if self.resolves == 1 and self.initial:
                return self.initial
            if self.resolves > 1 and self.verify:
                return self.verify.pop(0)
            return 200, {"id": int(LATEST), "conceptrecid": CONCEPT, "doi": "10.5281/zenodo.901",
                         "metadata": dict(RECORD_MD), "files": [{"key": LATEST_FILE, "size": 10}]}
        if method == "GET" and path.startswith("/records?q=conceptrecid:"):
            size = int(path.split("size=")[1].split("&")[0])
            if size > 25:  # zenodo.org answers 400 to larger anonymous pages
                return 400, {"error": "Page size cannot be greater than 25."}
            hits = [{"metadata": {"version": v}} for v in self.versions]
            return 200, {"hits": {"hits": hits, "total": len(hits)}}
        if method == "GET" and path == f"/deposit/depositions/{LATEST}":
            return 200, self.latest_deposition()
        if method == "POST" and path.endswith("/actions/newversion"):
            if self.newversion_status in (200, 201):
                # Zenodo returns the existing next-version draft if there is one.
                return self.newversion_status, {"links": {"latest_draft": DRAFT}}
            return self.newversion_status, {"error": "Please remove all files first."}
        if method == "GET" and path.startswith("/deposit/depositions?status=draft"):
            # The status filter is ignored: published versions are listed too.
            return 200, [*self.drafts, self.latest_deposition()]
        if method == "GET" and url == DRAFT:
            files = [{"id": f"f{i + 1}", "filename": name} for i, name in enumerate(self.draft_files)]
            return 200, {"id": 950, "conceptrecid": CONCEPT, "submitted": False, "state": "unsubmitted",
                         "links": {"bucket": BUCKET, "self": DRAFT}, "files": files,
                         "metadata": dict(self.draft_metadata)}
        if method == "DELETE" and url.startswith(f"{DRAFT}/files/"):
            name = self.draft_files[int(url.rsplit("/f", 1)[1]) - 1]
            self.files_held.remove(name)
            # FilesManager.delete unsets the default preview when that file is removed.
            if self.rdm_draft["files"].get("default_preview") == name:
                del self.rdm_draft["files"]["default_preview"]
            if name in self.rdm_draft["files"]["order"]:
                self.rdm_draft["files"]["order"].remove(name)
            return 204, {}
        if method == "DELETE" and url.startswith(f"{LATEST_URL}/files/"):
            return 403, {"error": "You don't have the permission to access the requested resource."}
        if method == "PUT" and url.startswith(BUCKET + "/"):
            assert data is not None
            self.uploaded = (url, data.read(), length, content_type)
            self.files_held.append(url.rsplit("/", 1)[1])
            return 201, {}
        if method == "PUT" and url == DRAFT:
            assert isinstance(data, dict)
            problem = legacy_put_problem(data["metadata"])
            if problem:
                return 400, {"error": problem}
            self.metadata = data["metadata"]
            # InvenioRDM replaces the draft's metadata as a whole, funding included,
            # and its custom fields and access with what the legacy format carries;
            # the legacy files option {"enabled": true} unsets the default preview.
            self.rdm_draft["metadata"] = rdm_from_legacy(data["metadata"])
            self.rdm_draft["custom_fields"] = rdm_stored(data["metadata"].get("custom") or {})
            self.rdm_draft["access"] = rdm_access_from_legacy(data["metadata"].get("access_right"))
            self.rdm_draft["files"] = {k: v for k, v in self.rdm_draft["files"].items() if k != "default_preview"}
            self.rdm_draft["files"]["enabled"] = True
            if self.after_legacy_put:
                self.after_legacy_put(self)
            return 200, {}
        if method == "POST" and url == f"{DRAFT}/actions/publish":
            return 202, {"id": 950, "doi": "10.5281/zenodo.950"}
        raise AssertionError(f"unexpected call {method} {url}")

    def writes(self):
        return [c for c in self.calls if c[0] != "GET"]

    def written_funding(self):
        """The funding the records API was sent, or None if it was sent nothing."""
        return None if self.funding_body is None else self.funding_body["metadata"].get("funding")


def funded(**kwargs):
    """A fake whose latest version carries FUNDING, as each API returns it.

    A draft newversion opened holds it too, which the deposit API lists as grants.
    """
    kwargs.setdefault("draft_metadata", dict(FRESH_DRAFT_MD, grants=DEPOSITION_GRANTS))
    return FakeClient(deposition_metadata=dict(DEPOSITION_MD, grants=DEPOSITION_GRANTS), funding=FUNDING,
                      **kwargs)


@pytest.fixture
def files(tmp_path):
    citation = tmp_path / "CITATION.cff"
    citation.write_text(yaml.safe_dump(CITATION), encoding="utf-8")
    schema = tmp_path / "schema.yaml"
    schema.write_text(yaml.safe_dump(SCHEMA), encoding="utf-8")
    archive = tmp_path / ARCHIVE
    archive.write_bytes(b"archive bytes")
    return citation, schema, archive


def args(files, *extra, ref="2.0.0"):
    citation, schema, archive = files
    return zr.parse_args(["--ref", ref, "--archive", str(archive), "--date", "2026-12-18",
                          "--citation", str(citation), "--schema", str(schema),
                          "--repository", REPO, "--verify-wait", "0", *extra])


def published_version_record(version="2.0.0"):
    return 200, {"id": 950, "conceptrecid": CONCEPT, "doi": "10.5281/zenodo.950",
                 "metadata": {"version": version}}


def this_runs_metadata():
    return zr.build_metadata(DEPOSITION_MD, CITATION, "2.0.0", "2026-12-18", REPO, "2.0.0")


def test_full_release_opens_a_new_version_and_publishes_in_order(files):
    client = FakeClient(verify=[published_version_record()])
    message = zr.run(args(files), client, sleep=lambda _: None)
    assert message.startswith("2.0.0 archived on Zenodo: https://doi.org/10.5281/zenodo.950")
    assert [m for m, _ in client.writes()] == ["POST", "DELETE", "PUT", "PUT", "POST"]
    assert client.writes()[0] == ("POST", f"/deposit/depositions/{LATEST}/actions/newversion")
    assert client.uploaded is not None
    url, body, length, content_type = client.uploaded
    assert url == f"{BUCKET}/{ARCHIVE}"
    assert body == b"archive bytes" and length == len(b"archive bytes")
    assert content_type == "application/octet-stream"


def test_the_draft_metadata_sent_back_whole_is_refused_like_zenodo_does():
    # Why the script sends an allowlist (issue 7087): the inherited date has no value.
    assert legacy_put_problem(dict(FRESH_DRAFT_MD)) == "Invalid date provided."


def test_metadata_is_an_allowlist_with_citation_fields_and_inherited_licence(files):
    client = FakeClient(verify=[published_version_record()])
    zr.run(args(files), client, sleep=lambda _: None)
    md = client.metadata
    assert set(md) == {"upload_type", "title", "description", "creators", "keywords", "version",
                       "publication_date", "license", "access_right", "custom", "related_identifiers"}
    assert md["title"] == "Example schema"
    assert md["description"] == "<p>An example abstract.</p>"
    assert md["version"] == "2.0.0"
    assert md["publication_date"] == "2026-12-18"
    assert md["keywords"] == ["one", "two"]
    assert md["creators"] == [
        {"name": "Doe, Jane Q.", "affiliation": "Example Lab", "orcid": "0000-0002-1825-0097"},
        {"name": "Roe, Rick"}]
    assert md["license"] == "mit-license" and md["access_right"] == "open"
    assert md["custom"] == CUSTOM
    assert md["related_identifiers"] == [
        {"identifier": "https://example.org/paper", "relation": "isCitedBy"},
        {"identifier": f"https://github.com/{REPO}/tree/2.0.0", "relation": "isSupplementTo",
         "resource_type": "software", "scheme": "url"}]


def test_source_tree_links_do_not_pile_up_across_versions():
    md = dict(RECORD_MD)
    for version in ("2.0.0", "2.1.0", "2.2.0"):
        md = zr.build_metadata(md, CITATION, version, "2026-12-18", REPO, version)
    trees = [r["identifier"] for r in md["related_identifiers"] if "/tree/" in r["identifier"]]
    assert trees == [f"https://github.com/{REPO}/tree/2.2.0"]
    assert {"identifier": "https://example.org/paper", "relation": "isCitedBy"} in md["related_identifiers"]


def test_nothing_of_the_real_record_shapes_is_reported_as_dropped():
    for inherited in (RECORD_MD, DEPOSITION_MD):
        assert zr.dropped_fields(inherited, zr.build_metadata(inherited, CITATION, "2.0.0", "d", REPO, "r")) == []


def test_fields_left_out_by_the_allowlist_are_reported(files, capsys):
    extra = dict(DEPOSITION_MD, notes="A note.", grants=DEPOSITION_GRANTS,
                 dates=[{"type": "created"}, {"type": "valid", "start": "2025-01-01"}])
    client = FakeClient(deposition_metadata=extra, funding=FUNDING)
    zr.run(args(files, "--dry-run"), client)
    assert "Not carried over from the previous version: dates, notes" in capsys.readouterr().out


def test_funding_is_carried_to_the_new_version_through_the_records_api(files, capsys):
    # Issue 7145: the release used to list grants as not carried over and drop them.
    # Issue 7155: the deposit API refuses the carried grant, so it writes no grants.
    client = funded(verify=[published_version_record()])
    zr.run(args(files), client, sleep=lambda _: None)
    assert "grants" not in client.metadata
    assert client.written_funding() == FUNDING_SENT
    assert client.rdm_draft["metadata"]["funding"] == FUNDING_SENT
    assert "Not carried over" not in capsys.readouterr().out


def test_the_carried_grant_is_refused_by_the_deposit_api_like_zenodo_does():
    # Issue 7155, sandbox rehearsal of 2026-12-19: why the deposit API sends no grants.
    assert legacy_put_problem({"grants": DEPOSITION_GRANTS}) == (
        f'{{"status": 400, "message": "Invalid value {GRANT_ID}."}}')
    assert legacy_put_problem({"grants": [{"id": LISTED_AWARD_ID}]}) is None


def test_the_metadata_write_carries_no_grants_whatever_the_latest_version_holds(files):
    for client in (funded(verify=[published_version_record()]),
                   FakeClient(deposition_metadata=dict(DEPOSITION_MD, grants=[{"id": LISTED_AWARD_ID}]),
                              funding=LISTED_FUNDING, verify=[published_version_record()])):
        zr.run(args(files), client, sleep=lambda _: None)
        assert "grants" not in client.metadata
        assert "grants" not in zr.build_metadata(dict(DEPOSITION_MD, grants=DEPOSITION_GRANTS), CITATION,
                                                 "2.0.0", "d", REPO, "r")


def test_the_funding_is_written_after_the_metadata_and_before_publishing(files):
    client = funded(verify=[published_version_record()])
    zr.run(args(files), client, sleep=lambda _: None)
    assert [m for m, _ in client.writes()] == ["POST", "DELETE", "PUT", "PUT", "PUT", "POST"]
    legacy = client.calls.index(("PUT", DRAFT[len(API):]))
    funding = client.calls.index(("PUT", "/records/950/draft"))
    publish = client.calls.index(("POST", "/deposit/depositions/950/actions/publish"))
    assert legacy < client.calls.index(("GET", "/records/950/draft"), legacy) < funding
    # The draft is read again after the write, and that read is what is checked (issue 7160).
    assert funding < client.calls.index(("GET", "/records/950/draft"), funding) < publish
    # Every records API call asks for the InvenioRDM format: the latest version, the
    # draft before the checks, before the write, the write and after it.
    rdm_paths = (f"/records/{LATEST}", "/records/950/draft")
    asked = [a for (_, p), a in zip(client.calls, client.accepts) if p in rdm_paths]
    assert len(asked) == 5 and set(asked) == {RDM}


def test_the_records_api_body_is_the_draft_as_read_with_its_funding_replaced(files):
    client = funded(verify=[published_version_record()])
    zr.run(args(files), client, sleep=lambda _: None)
    body = client.funding_body
    assert body is not None
    assert set(body) == {"metadata", "custom_fields", "files", "media_files"}  # access and pids kept as they are
    # The metadata the deposit API wrote, each vocabulary entry by its id alone.
    expected = rdm_from_legacy(client.metadata)
    assert body["metadata"] == dict(expected, funding=FUNDING_SENT)
    assert body["metadata"]["rights"] == [{"id": "mit"}]
    assert body["custom_fields"] == RDM_STORED_CUSTOM
    # Removing the previewed file unset the default preview (issue 7160), so none is sent.
    assert body["files"] == {"enabled": True, "order": []}
    assert body["media_files"] == {"enabled": False, "order": []}


def test_a_default_preview_the_draft_holds_is_sent_back_as_read():
    dump = funded(draft_files=(ARCHIVE,)).rdm_draft_dump()
    dump["files"].update(default_preview=ARCHIVE, order=[ARCHIVE])
    body = zr.funding_body(dump, FUNDING_SENT)
    assert body["files"] == {"enabled": True, "default_preview": ARCHIVE, "order": [ARCHIVE]}


def test_removing_the_previewed_file_unsets_the_default_preview_like_zenodo_does():
    # InvenioRDM's FilesManager.delete (issue 7160); the fake must not keep a preview of a removed file.
    client = FakeClient()
    assert client.rdm_draft_dump()["files"]["default_preview"] == LATEST_FILE
    client.call("DELETE", f"{DRAFT}/files/f1")
    files = client.rdm_draft_dump()["files"]
    assert "default_preview" not in files and files["entries"] == {}


def test_the_draft_sent_back_with_its_labels_would_lose_its_licence():
    # Why funding_body gives each vocabulary entry by its id: a licence returned
    # with its title is refused, and a lax draft update leaves it out.
    client = funded()
    dump = client.rdm_draft_dump()
    _, answer = client.rdm_update({"metadata": dump["metadata"], "custom_fields": dump["custom_fields"]})
    assert [e["field"] for e in answer["errors"]] == ["metadata.rights.0"]
    assert "rights" not in client.rdm_draft["metadata"]
    client = funded()
    _, answer = client.rdm_update(zr.funding_body(client.rdm_draft_dump(), FUNDING_SENT))
    assert "errors" not in answer and client.rdm_draft["metadata"]["rights"] == [{"id": "mit"}]


@pytest.mark.parametrize("funding, sent", [
    (FUNDING, FUNDING_SENT),  # typed in by hand: funder id and number, no title (record 13964136)
    (LISTED_FUNDING, LISTED_FUNDING_SENT),  # chosen from the award list: by its id alone
    ([{"funder": FUNDER}], [{"funder": {"id": FUNDER_ID}}]),  # no award (issue 7147)
    ([{"funder": {"name": "Free Funder"}, "award": {"title": {"en": "T"}, "number": "N1", "acronym": "A",
                                                     "identifiers": [{"identifier": "https://x.org", "scheme": "url"}]}}],
     [{"funder": {"name": "Free Funder"}, "award": {"number": "N1", "title": {"en": "T"},
                                                     "identifiers": [{"identifier": "https://x.org", "scheme": "url"}],
                                                     "acronym": "A"}}]),
    (FUNDING + FUNDING, FUNDING_SENT),  # the same entry once
    (None, []), ([], []),
])
def test_funding_is_sent_in_the_form_the_records_api_takes_back(funding, sent):
    assert zr.write_funding(funding, "the latest version") == sent


# Award titles Zenodo's award schema refuses: keys must be two lower-case letters and
# values strings (i18n_strings); anything not a mapping is refused (issues 7160, 7162).
BAD_TITLES = ["A title", {"": "T"}, {"en": 5}, {"en": None}, ["A title"], {"eng": "T"}, {"EN": "T"},
              {"e1": "T"}, []]
# Empty titles, which are no title (issue 7162), and titles Zenodo stores as they are.
EMPTY_TITLES = [{}, "", None]
STORED_TITLES = [{"en": ""}, {"en": " "}, {"en": "T", "fr": ""}]


@pytest.mark.parametrize("funding", [
    [{"award": {"number": "EX0001"}}], [{"funder": {}}], [{"funder": {"id": " "}}], ["EX0001"],
    [{"funder": FUNDER, "award": {"acronym": "A"}}], [{"funder": FUNDER, "award": "EX0001"}], {"funder": FUNDER},
    *([{"funder": FUNDER, "award": {"number": "EX0001", "title": title}}] for title in BAD_TITLES),
    [{"funder": FUNDER, "award": {"title": "A title"}}],
])
def test_funding_that_cannot_be_sent_stops_before_any_write(files, funding):
    client = FakeClient(funding=funding)
    with pytest.raises(zr.ReleaseError, match="the latest version"):
        zr.run(args(files), client, sleep=lambda _: None)
    assert client.writes() == []


@pytest.mark.parametrize("title", BAD_TITLES)
def test_an_award_title_must_map_languages_to_text(title):
    with pytest.raises(zr.ReleaseError, match="an award title of the latest version is not a mapping"):
        zr.write_funding([{"funder": FUNDER, "award": {"number": "EX0001", "title": title}}], "the latest version")
    with pytest.raises(zr.ReleaseError, match="an award title of the latest version is not a mapping"):
        zr.write_funding([{"funder": FUNDER, "award": {"title": title}}], "the latest version")
    # A listed award is sent by its id, so the label Zenodo fills in is not checked.
    assert zr.write_funding([{"funder": FUNDER, "award": {"id": LISTED_AWARD_ID, "title": title}}],
                            "the latest version") == LISTED_FUNDING_SENT


@pytest.mark.parametrize("title", EMPTY_TITLES)
def test_an_empty_award_title_is_no_title(title):
    # Issue 7162: {}, "" and None are no title, so an award with a number is sent without one...
    assert zr.write_funding([{"funder": FUNDER, "award": {"number": "EX0001", "title": title}}],
                            "the latest version") == FUNDING_SENT
    # ...and an award with nothing else has neither id, number nor title.
    with pytest.raises(zr.ReleaseError, match="an award of the latest version has no id, number or title"):
        zr.write_funding([{"funder": FUNDER, "award": {"title": title}}], "the latest version")


@pytest.mark.parametrize("title", STORED_TITLES)
def test_an_award_title_zenodo_stores_is_sent_as_it_is(title):
    # Issue 7162: Zenodo's i18n_strings takes empty and blank texts; round 2 refused them.
    assert zr.write_funding([{"funder": FUNDER, "award": {"number": "EX0001", "title": title}}],
                            "the latest version") == [{"funder": {"id": FUNDER_ID},
                                                       "award": {"number": "EX0001", "title": title}}]
    assert zr.write_funding([{"funder": FUNDER, "award": {"title": title}}], "the latest version") == [
        {"funder": {"id": FUNDER_ID}, "award": {"title": title}}]


@pytest.mark.parametrize("title, sent", [*((t, FUNDING_SENT) for t in EMPTY_TITLES),
                                         *((t, [{"funder": {"id": FUNDER_ID},
                                                 "award": {"number": "EX0001", "title": t}}]) for t in STORED_TITLES)])
def test_a_run_carries_an_award_title_as_zenodo_holds_it(files, title, sent):
    # Issue 7162: the latest version's award holds the title; the run neither stops nor invents one.
    client = FakeClient(deposition_metadata=dict(DEPOSITION_MD, grants=DEPOSITION_GRANTS),
                        funding=[{"funder": FUNDER, "award": {"number": "EX0001", "title": title}}],
                        verify=[published_version_record()])
    zr.run(args(files), client, sleep=lambda _: None)
    assert client.written_funding() == sent
    assert ("POST", "/deposit/depositions/950/actions/publish") in client.calls


def test_the_dry_run_prints_exactly_the_funding_it_would_write(files, capsys):
    client = funded()
    zr.run(args(files, "--dry-run"), client)
    out = capsys.readouterr().out
    marker = "through the records API as metadata.funding (issue 7155). "
    assert marker in out
    printed = out.split(marker, 1)[1]
    # It says that the write also sends the draft's metadata back in id form (issue 7160).
    assert printed.startswith("That write sends the draft's whole metadata and custom fields back as it "
                              "reads them, each vocabulary entry (licence, resource type, affiliation, ...) "
                              "by its id alone. The funding:\n"
                              + json.dumps(FUNDING_SENT, indent=1, ensure_ascii=False) + "\n")
    assert "custom fields and related identifiers above are taken from the latest version" in out
    assert client.writes() == [] and client.funding_body is None
    zr.run(args(files, "--dry-run"), FakeClient())
    assert "Funding: none; the latest version has none, so the records API is not written" in capsys.readouterr().out


def test_a_dry_run_without_a_token_reads_the_funding_anonymously(files, capsys):
    client = FakeClient(token=None, funding=FUNDING,
                        initial=(200, {"id": int(LATEST), "conceptrecid": CONCEPT, "doi": "10.5281/zenodo.901",
                                       "metadata": dict(RECORD_MD, grants=RECORD_GRANTS), "files": []}))
    zr.run(args(files, "--dry-run", "--allow-no-token"), client)
    assert json.dumps(FUNDING_SENT, indent=1) in capsys.readouterr().out


@pytest.mark.parametrize("grants", [DEPOSITION_GRANTS, [{"id": f"{FUNDER_ID}::OTHER"}]])
def test_funding_read_without_an_award_the_deposit_api_lists_stops_before_any_write(files, grants):
    # The records API read must hold every award the legacy formats list (issue 7155).
    client = FakeClient(deposition_metadata=dict(DEPOSITION_MD, grants=grants),
                        funding=None if grants == DEPOSITION_GRANTS else FUNDING)
    with pytest.raises(zr.ReleaseError, match="lacks the grants .* that the deposit API lists"):
        zr.run(args(files), client, sleep=lambda _: None)
    assert client.writes() == []


def test_the_records_api_award_check_reads_both_legacy_forms():
    zr.check_funding_read(dict(DEPOSITION_MD, grants=DEPOSITION_GRANTS), FUNDING)
    zr.check_funding_read(dict(RECORD_MD, grants=RECORD_GRANTS), FUNDING)
    zr.check_funding_read(dict(DEPOSITION_MD, grants=[{"id": "10.13039/1::EX0002-01"}]), LISTED_FUNDING)
    zr.check_funding_read(DEPOSITION_MD, [])


def test_an_answer_not_in_the_inveniordm_format_stops_before_any_write(files):
    class LegacyOnly(FakeClient):
        def call(self, method, url, data=None, **kwargs):
            kwargs["accept"] = None  # as if Zenodo ignored the Accept header
            return super().call(method, url, data, **kwargs)
    client = LegacyOnly(funding=FUNDING)
    with pytest.raises(zr.ReleaseError, match="not in the InvenioRDM format"):
        zr.run(args(files), client, sleep=lambda _: None)
    assert client.writes() == []


def claims_the_funding_but_saves_nothing(fake, body):
    """An answer that shows the funding written while the draft keeps none (issue 7160)."""
    dump = fake.rdm_draft_dump()
    return 200, dict(dump, metadata=dict(dump["metadata"], funding=FUNDING))


@pytest.mark.parametrize("answer, match", [
    ((403, {"error": "Permission denied."}), "writing the funding through the records API .* failed: HTTP 403"),
    ((500, {"error": "Internal error."}), "failed: HTTP 500"),
    # A draft update saves what passes the schema and reports the rest (issue 7155).
    (lambda fake, body: (200, dict(fake.rdm_draft_dump(), errors=[
        {"field": "metadata.rights.0", "messages": ["Only an existing id or free text title/description/link "
                                                    "is accepted, but not both cases at the same time"]}])),
     "Zenodo reported"),
    (lambda fake, body: (200, fake.rdm_draft_dump()), "the draft holds the funding None"),
    # Only the draft read again after the write counts, not the answer (issue 7160).
    (lambda fake, body: (200, {"status": 200}), "the draft holds the funding None"),
    (claims_the_funding_but_saves_nothing, "the draft holds the funding None"),
])
def test_a_funding_write_that_fails_stops_before_publishing(files, answer, match):
    client = funded(funding_put=answer)
    with pytest.raises(zr.ReleaseError, match=match) as stopped:
        zr.run(args(files), client, sleep=lambda _: None)
    assert "issue 7155" in str(stopped.value)
    assert ("PUT", "/records/950/draft") in client.calls
    assert ("POST", "/deposit/depositions/950/actions/publish") not in client.calls


def test_a_funding_write_that_changes_anything_else_stops_before_publishing(files):
    def loses_two_parts(fake, body):
        fake.funding_put = None  # InvenioRDM's answer to a body missing two parts
        return fake.rdm_update(dict(body, custom_fields={}, metadata=dict(body["metadata"], subjects=[])))
    client = funded(funding_put=loses_two_parts)
    with pytest.raises(zr.ReleaseError, match="also changed metadata.subjects, custom_fields"):
        zr.run(args(files), client, sleep=lambda _: None)
    assert ("POST", "/deposit/depositions/950/actions/publish") not in client.calls


@pytest.mark.parametrize("part, change", [
    ("metadata.subjects", lambda draft: draft["metadata"].pop("subjects")),
    ("metadata.rights", lambda draft: draft["metadata"].update(rights=[{"id": "cc-by-4.0"}])),
    ("custom_fields", lambda draft: draft["custom_fields"].pop("code:developmentStatus")),
    ("access", lambda draft: draft["access"].update(record="restricted")),
    ("pids", lambda draft: draft.update(pids={})),
    ("parent", lambda draft: draft["parent"].update(communities={"ids": ["c1"]})),
    ("files.enabled", lambda draft: draft["files"].update(enabled=False)),
    ("files.default_preview", lambda draft: draft["files"].update(default_preview=ARCHIVE)),
    ("files.order", lambda draft: draft["files"].update(order=[ARCHIVE])),
    ("media_files.enabled", lambda draft: draft["media_files"].update(enabled=True)),
])
def test_the_draft_read_again_after_the_write_is_compared_with_the_draft_before_it(files, part, change):
    # Issue 7160: the answer to the write looks right; only the draft read again shows the change.
    def answers_then_changes(fake, body):
        fake.funding_put = None
        answer = fake.rdm_update(body)
        change(fake.rdm_draft)
        return answer
    client = funded(funding_put=answers_then_changes)
    with pytest.raises(zr.ReleaseError, match=rf"the write also changed {re.escape(part)}(;|$)"):
        zr.run(args(files), client, sleep=lambda _: None)
    assert ("POST", "/deposit/depositions/950/actions/publish") not in client.calls


def test_labels_alone_are_not_a_change():
    # Both reads are compared in stored form: a label Zenodo fills in or rewords does not count.
    client = funded()
    before = client.rdm_draft_dump()
    before["metadata"]["funding"] = FUNDING
    after = copy.deepcopy(before)
    after["metadata"]["rights"][0]["title"] = {"en": "MIT"}
    after["custom_fields"]["code:developmentStatus"]["title"] = {"en": "Active (reworded)"}
    assert zr.funding_write_problems(before, after, FUNDING_SENT) == []
    after["metadata"]["rights"][0]["id"] = "apache-2.0"
    assert zr.funding_write_problems(before, after, FUNDING_SENT) == ["the write also changed metadata.rights"]


def test_a_draft_that_cannot_be_read_after_the_write_stops_before_publishing(files):
    class NoSecondRead(FakeClient):
        def call(self, method, url, data=None, **kwargs):
            if method == "GET" and url == "/records/950/draft" and ("PUT", url) in self.calls:
                self.calls.append((method, url))
                return 500, {"error": "Internal error."}
            return super().call(method, url, data, **kwargs)
    client = NoSecondRead(deposition_metadata=dict(DEPOSITION_MD, grants=DEPOSITION_GRANTS), funding=FUNDING,
                          draft_metadata=dict(FRESH_DRAFT_MD, grants=DEPOSITION_GRANTS))
    with pytest.raises(zr.ReleaseError, match="reading the draft after writing its funding .* failed: HTTP 500"
                                              ".*the draft was not published"):
        zr.run(args(files), client, sleep=lambda _: None)
    assert ("POST", "/deposit/depositions/950/actions/publish") not in client.calls


def test_an_award_id_not_on_the_list_is_refused_whole_and_nothing_is_saved():
    # Issue 7160: InvenioRDM checks relations when it commits the draft, so the
    # answer is HTTP 400 and the draft keeps what it held, unlike a schema error.
    client = funded()
    held = copy.deepcopy(client.rdm_draft)
    body = zr.funding_body(client.rdm_draft_dump(), [{"funder": {"id": FUNDER_ID}, "award": {"id": "0abcd1234::GONE"}}])
    status, answer = client.rdm_update(body)
    assert status == 400 and "Invalid value 0abcd1234::GONE." in answer["error"]
    assert client.rdm_draft == held


def test_a_run_whose_award_id_zenodo_refuses_stops_before_publishing(files):
    gone = [{"funder": FUNDER, "award": {"id": f"{FUNDER_ID}::GONE"}}]
    client = FakeClient(deposition_metadata=dict(DEPOSITION_MD, grants=[{"id": f"{FUNDER_ID}::GONE"}]),
                        funding=gone, draft_funding=None)
    with pytest.raises(zr.ReleaseError, match=r"records API \(issue 7155\) failed: HTTP 400 .*Invalid value"):
        zr.run(args(files), client, sleep=lambda _: None)
    assert "funding" not in client.rdm_draft["metadata"]  # the metadata write cleared it; nothing was saved
    assert ("POST", "/deposit/depositions/950/actions/publish") not in client.calls


def test_a_partial_save_stops_and_a_rerun_publishes_the_latest_versions_licence(files, capsys):
    # The scenario of issue 7158. A schema error is saved around (InvenioRDM's
    # update_draft, raise_errors=False): here a licence sent with its label.
    def sends_the_licence_labelled(fake, body):
        fake.funding_put = None
        labelled = [{"id": "mit", **LABELS["rights"]["mit"]}]
        return fake.rdm_update(dict(body, metadata=dict(body["metadata"], rights=labelled)))
    client = funded(funding_put=sends_the_licence_labelled)
    with pytest.raises(zr.ReleaseError, match="Zenodo reported .*metadata.rights.0.*also changed metadata.rights"):
        zr.run(args(files), client, sleep=lambda _: None)
    assert "rights" not in client.rdm_draft["metadata"]
    assert client.rdm_draft["metadata"]["funding"] == FUNDING_SENT
    # The rerun reuses that draft, whose legacy form has lost its licence, and
    # writes the latest version's licence, not the draft's none.
    lost = {k: v for k, v in this_runs_metadata().items() if k != "license"}
    rerun = funded(newversion_status=400, drafts=[LEFTOVER], draft_files=(ARCHIVE,), draft_metadata=lost,
                   draft_funding=FUNDING, verify=[published_version_record()])
    capsys.readouterr()
    zr.run(args(files), rerun, sleep=lambda _: None)
    assert rerun.metadata["license"] == DEPOSITION_MD["license"]
    assert rerun.rdm_draft["metadata"]["rights"] == [{"id": "mit"}]
    assert "The draft does not hold the latest version's license; the latest version's are written" in \
        capsys.readouterr().out


def test_no_funding_on_the_latest_version_writes_none(files):
    client = FakeClient(verify=[published_version_record()])
    zr.run(args(files), client, sleep=lambda _: None)
    assert "grants" not in client.metadata
    assert client.funding_body is None and ("PUT", "/records/950/draft") not in client.calls
    assert "funding" not in client.rdm_draft["metadata"]


# Issue 7161: an open edit of the latest version. The deposit API answers its read
# with the edit, so these values were never published.
EDITED = dict(DEPOSITION_MD, license="cc-by-4.0", access_right="restricted",
              custom={"code:codeRepository": "https://example.org/elsewhere"})


@pytest.mark.parametrize("extra", [[], ["--dry-run"]], ids=["run", "dry-run"])
@pytest.mark.parametrize("make", [
    lambda: FakeClient(latest_state="inprogress", deposition_metadata=EDITED),
    # An owner part-way through changing the funding (issue 7156) used to meet the grants cross-check.
    lambda: FakeClient(latest_state="inprogress", funding=FUNDING,
                       deposition_metadata=dict(EDITED, grants=[{"id": f"{FUNDER_ID}::OTHER"}])),
    # An edit that changed nothing is still open, and Zenodo marks it the same way (issue 7163).
    lambda: FakeClient(latest_state="inprogress"),
], ids=["edited-fields", "edited-funding", "edit-with-no-change"])
def test_a_latest_version_with_unpublished_edits_stops_before_any_write(files, extra, make):
    client = make()
    with pytest.raises(zr.ReleaseError, match=r"^an edit of the latest version is open on Zenodo \(its Edit button "
                                              r"was used and the edit was neither published nor discarded\), .*issue "
                                              r"7161\); publish or discard the edit, then run this again$") as stopped:
        zr.run(args(files, *extra), client, sleep=lambda _: None)
    assert "lacks the grants" not in str(stopped.value)
    assert client.writes() == []
    assert ("GET", f"/records/{LATEST}") not in client.calls  # it stops before the funding is read


def test_a_dry_run_without_a_token_cannot_see_unpublished_edits_and_says_so(files, capsys):
    client = FakeClient(token=None, latest_state="inprogress")
    assert zr.run(args(files, "--dry-run", "--allow-no-token"), client).startswith("Dry run")
    out = capsys.readouterr().out
    assert ("Dry run without a token: the token was not checked, and whether an edit of the latest version is "
            "open on Zenodo cannot be seen without it (issue 7161).") in out
    assert out.count("is open on Zenodo") == 1  # it says nothing else about an edit
    assert "unpublished" not in out
    assert ("GET", f"/deposit/depositions/{LATEST}") not in client.calls


def test_a_version_already_on_zenodo_is_skipped_even_with_an_edit_open(files):
    client = FakeClient(versions=("1.0.0", "2.0.0"), latest_state="inprogress")
    assert "already on Zenodo" in zr.run(args(files), client)
    assert client.writes() == []


# Issues 7161 and 7162: ways the draft can differ from the published latest version
# after the metadata write, applied to the draft right after that write. Both reads
# the funding write compares already hold the difference, and with no funding to
# write there is no such read at all.
END_STATE_DAMAGE = [
    ("metadata.rights", lambda fake: fake.rdm_draft["metadata"].pop("rights")),
    ("metadata.rights", lambda fake: fake.rdm_draft["metadata"].update(rights=[{"id": "cc-by-4.0"}])),
    ("custom_fields", lambda fake: fake.rdm_draft["custom_fields"].pop("code:developmentStatus")),
    ("custom_fields", lambda fake: fake.rdm_draft["custom_fields"].update(
        {"code:developmentStatus": {"id": "inactive"}})),
    ("access", lambda fake: fake.rdm_draft["access"].update(files="restricted", status="restricted")),
    ("access", lambda fake: fake.rdm_draft["access"].update(
        embargo={"active": True, "until": "2099-01-01", "reason": None}, status="embargoed")),
]


@pytest.mark.parametrize("with_funding", [False, True], ids=["no-funding", "funding"])
@pytest.mark.parametrize("part, damage", END_STATE_DAMAGE)
def test_the_draft_is_compared_with_the_published_latest_version_before_publishing(files, part, damage,
                                                                                   with_funding):
    client = (funded if with_funding else FakeClient)(after_legacy_put=damage)
    with pytest.raises(zr.ReleaseError, match=rf"does not carry what the latest version carries \(issues 7161, "
                                              rf"7162\): {re.escape(part)}: the draft holds") as stopped:
        zr.run(args(files), client, sleep=lambda _: None)
    assert str(stopped.value).endswith("the draft was not published. " + zr.RERUN_ONCE)
    # With funding, the funding write was made and passed its own, relative check.
    assert (("PUT", "/records/950/draft") in client.calls) == with_funding
    assert ("POST", "/deposit/depositions/950/actions/publish") not in client.calls


def test_a_draft_left_holding_funding_the_latest_version_lacks_stops_before_publishing(files):
    client = FakeClient(after_legacy_put=lambda fake: fake.rdm_draft["metadata"].update(funding=FUNDING_SENT))
    with pytest.raises(zr.ReleaseError, match=r"\(issues 7161, 7162\): funding: the draft holds .*0abcd1234.*, "
                                              r"the latest version's funding as written is none"):
        zr.run(args(files), client, sleep=lambda _: None)
    assert ("POST", "/deposit/depositions/950/actions/publish") not in client.calls


def test_a_licence_the_metadata_write_supplies_stops_before_publishing(files):
    # Issue 7162: sent no licence, Zenodo's legacy update gives an open record
    # CC-BY-4.0, which the latest version does not have.
    client = FakeClient(deposition_metadata={k: v for k, v in DEPOSITION_MD.items() if k != "license"},
                        latest_md={"rights": None})
    with pytest.raises(zr.ReleaseError, match=r'metadata.rights: the draft holds \[\{"id": "cc-by-4.0"\}\], '
                                              r"the latest version none"):
        zr.run(args(files), client, sleep=lambda _: None)
    assert "license" not in client.metadata
    assert ("POST", "/deposit/depositions/950/actions/publish") not in client.calls


@pytest.mark.parametrize("make", [FakeClient, funded], ids=["no-funding", "funding"])
def test_a_custom_field_the_deposit_api_cannot_carry_stops_before_publishing(files, make):
    # Zenodo's legacy format leaves out the journal:, thesis:, imprint:, meeting:,
    # legacy: and part_of: custom fields, and its update replaces the custom fields
    # whole, so the new version would lose them (issue 7162).
    client = make(latest_custom={"journal:journal": {"title": "A journal"}})
    with pytest.raises(zr.ReleaseError, match=r"custom_fields: the draft holds .*, the latest version .*journal:journal"):
        zr.run(args(files), client, sleep=lambda _: None)
    assert ("POST", "/deposit/depositions/950/actions/publish") not in client.calls


def test_the_end_state_check_ignores_what_zenodo_sets_per_version_or_derives():
    client = funded()
    _, latest = client.call("GET", f"/records/{LATEST}", accept=RDM)
    draft = client.rdm_draft_dump()  # newversion's copy, with this draft's own identifiers, files and parent
    # What each version has of its own, and what the release sets.
    draft["metadata"].update(version="2.0.0", publication_date="2026-12-18", title="Example schema",
                             related_identifiers=[{"identifier": f"https://github.com/{REPO}/tree/2.0.0"}])
    # Labels reworded, an empty value Zenodo may give or leave out, an access status
    # it computes, and an embargo that is not active given in full.
    draft["metadata"]["rights"][0]["title"] = {"en": "MIT"}
    draft["custom_fields"]["code:developmentStatus"]["title"] = {"en": "Active (reworded)"}
    draft["custom_fields"]["code:programmingLanguage"] = []
    draft["access"] = {"record": "public", "files": "public", "status": "metadata-only",
                       "embargo": {"active": False, "until": None, "reason": None}}
    assert zr.end_state_problems(draft, latest, FUNDING_SENT) == []
    del draft["access"]["embargo"]
    assert zr.end_state_problems(draft, latest, FUNDING_SENT) == []
    # A lifted embargo keeps its date and reason, and restricts nothing.
    draft["access"]["embargo"] = {"active": False, "until": "2020-01-01", "reason": "Lifted."}
    assert zr.end_state_problems(draft, latest, FUNDING_SENT) == []
    # A real difference counts, and so does funding other than the funding written.
    draft["access"]["files"] = "restricted"
    assert zr.end_state_problems(draft, latest, FUNDING_SENT) == [
        'access: the draft holds {"files": "restricted", "record": "public"}, '
        'the latest version {"files": "public", "record": "public"}']
    draft["access"]["files"] = "public"
    assert [p.split(":")[0] for p in zr.end_state_problems(draft, latest, [])] == ["funding"]


def test_every_run_reads_the_draft_back_before_publishing(files, capsys):
    # With no funding to write, the end-state check makes the only read after the metadata write (issue 7161).
    client = FakeClient(verify=[published_version_record()])
    zr.run(args(files), client, sleep=lambda _: None)
    legacy = client.calls.index(("PUT", DRAFT[len(API):]))
    read = client.calls.index(("GET", "/records/950/draft"), legacy)
    assert read < client.calls.index(("POST", "/deposit/depositions/950/actions/publish"))
    assert client.accepts[read] == RDM
    assert "The draft carries the latest version's licence, access, custom fields and funding (issue 7161)." in \
        capsys.readouterr().out


def test_a_draft_that_cannot_be_read_before_publishing_stops(files):
    class NoReadAfterTheMetadata(FakeClient):
        def call(self, method, url, data=None, **kwargs):
            if method == "GET" and url == "/records/950/draft" and ("PUT", DRAFT[len(API):]) in self.calls:
                self.calls.append((method, url))
                return 500, {"error": "Internal error."}
            return super().call(method, url, data, **kwargs)
    client = NoReadAfterTheMetadata()
    with pytest.raises(zr.ReleaseError, match=r"reading the draft before publishing it \(issue 7161\) failed: "
                                              r"HTTP 500 Internal error\.; the draft was not published\. Run this "
                                              r"again once"):
        zr.run(args(files), client, sleep=lambda _: None)
    assert ("POST", "/deposit/depositions/950/actions/publish") not in client.calls


@pytest.mark.parametrize("change, kept", [
    (lambda draft: draft["metadata"].pop("subjects"), None),
    (lambda draft: draft["files"].update(default_preview=ARCHIVE), None),  # the next metadata write unsets it
    (lambda draft: draft.update(pids={}), "pids"),
    (lambda draft: draft["media_files"].update(enabled=True), "media_files.enabled"),
    (lambda draft: draft["files"].update(order=[ARCHIVE]), "files.order"),
    (lambda draft: draft["parent"].update(communities={"ids": ["c1"]}), "parent"),
])
def test_the_stop_after_the_funding_write_says_whether_to_rerun_once_or_discard_first(files, change, kept):
    # Issue 7162: a rerun writes the metadata, custom fields, access and the files'
    # enabled and default preview options again, and nothing else.
    def answers_then_changes(fake, body):
        fake.funding_put = None
        answer = fake.rdm_update(body)
        change(fake.rdm_draft)
        return answer
    client = funded(funding_put=answers_then_changes)
    with pytest.raises(zr.ReleaseError, match="the draft was not published") as stopped:
        zr.run(args(files), client, sleep=lambda _: None)
    message = str(stopped.value)
    assert " first" not in message
    if kept is None:
        assert message.endswith(zr.RERUN_ONCE)
        assert ("If it stops at this step again, do not run it again: discard the draft on Zenodo and report it"
                in message)
    else:
        assert (f"A rerun would not set {kept} again, so discard the draft on Zenodo before running this again"
                in message)
        assert "Run this again once" not in message
        assert ("The parent record is shared by every version" in message) == (kept == "parent")


@pytest.mark.parametrize("status", [404, 500])
def test_a_draft_that_cannot_be_read_before_its_funding_write_says_to_rerun_once_then_discard(files, status):
    # Issue 7163: the read before the funding write stops with the same advice as the write.
    class NoReadBeforeTheFunding(FakeClient):
        def call(self, method, url, data=None, **kwargs):
            if (method == "GET" and url == "/records/950/draft" and ("PUT", DRAFT[len(API):]) in self.calls
                    and ("PUT", url) not in self.calls):
                self.calls.append((method, url))
                return status, {"error": "Internal error."}
            return super().call(method, url, data, **kwargs)
    client = NoReadBeforeTheFunding(deposition_metadata=dict(DEPOSITION_MD, grants=DEPOSITION_GRANTS),
                                    funding=FUNDING, draft_metadata=dict(FRESH_DRAFT_MD, grants=DEPOSITION_GRANTS))
    with pytest.raises(zr.ReleaseError, match=rf"reading the draft before writing its funding \(issue 7155\) failed: "
                                              rf"HTTP {status} Internal error\.; the draft was not published\. Run "
                                              r"this again once") as stopped:
        zr.run(args(files), client, sleep=lambda _: None)
    assert str(stopped.value).endswith(zr.RERUN_ONCE)
    assert ("PUT", "/records/950/draft") not in client.calls  # the funding was not written
    assert ("POST", "/deposit/depositions/950/actions/publish") not in client.calls


@pytest.mark.parametrize("answer", [(400, {"error": "Invalid value."}), (500, {"error": "Internal error."})])
def test_a_refused_funding_write_says_to_rerun_once_then_discard(files, answer):
    # Issue 7162: a refusal that repeats would stop every rerun at the same place.
    client = funded(funding_put=answer)
    with pytest.raises(zr.ReleaseError, match=rf"failed: HTTP {answer[0]} {answer[1]['error']}; the draft was not "
                                              r"published\. Run this again once") as stopped:
        zr.run(args(files), client, sleep=lambda _: None)
    assert str(stopped.value).endswith(zr.RERUN_ONCE)


def test_rerun_advice_names_what_a_rerun_would_not_set_again():
    rewritten = ["metadata.rights", "custom_fields", "access", "files.enabled", "files.default_preview",
                 "media_files.default_preview"]
    assert zr.rerun_advice([]) == zr.rerun_advice(rewritten) == zr.RERUN_ONCE
    assert zr.rerun_advice(["access", "pids", "media_files.order"]).startswith(
        "A rerun would not set pids, media_files.order again, so discard the draft on Zenodo")


@pytest.mark.parametrize("grant", [{"code": "EX0001"}, {"id": ""}, {"id": 7}, "EX0001", None])
def test_a_grant_without_an_identifier_stops_before_any_write(files, grant):
    client = FakeClient(deposition_metadata=dict(DEPOSITION_MD, grants=[grant]), funding=FUNDING)
    with pytest.raises(zr.ReleaseError, match="no identifier to check"):
        zr.run(args(files), client, sleep=lambda _: None)
    assert client.writes() == []


@pytest.mark.parametrize("abstract, expected", [
    ("One paragraph.", "<p>One paragraph.</p>"),
    # A folded block (>-) turns its blank line into one line break.
    ("First paragraph.\nSecond paragraph.", "<p>First paragraph.</p><p>Second paragraph.</p>"),
    # ...and two blank lines into an empty line, which must not merge the others (issue 7149).
    ("A.\nB.\n\nC.\n", "<p>A.</p><p>B.</p><p>C.</p>"),
    ("Tools & <b>tags</b> aren't markup.", "<p>Tools &amp; &lt;b&gt;tags&lt;/b&gt; aren't markup.</p>"),
])
def test_the_abstract_is_sent_as_html_paragraphs(abstract, expected):
    assert zr.description_html(abstract) == expected


@pytest.mark.parametrize("block, expected", [
    ("abstract: >-\n  First paragraph,\n  still the first.\n\n  Second.\n",
     "<p>First paragraph, still the first.</p><p>Second.</p>"),
    ("abstract: >-\n  A,\n  still A.\n\n  B.\n\n\n  C.\n", "<p>A, still A.</p><p>B.</p><p>C.</p>"),
])
def test_a_folded_abstract_reaches_zenodo_one_paragraph_per_paragraph(files, block, expected):
    citation, _, _ = files
    citation.write_text(block + yaml.safe_dump({k: v for k, v in CITATION.items() if k != "abstract"}),
                        encoding="utf-8")
    client = FakeClient(verify=[published_version_record()])
    zr.run(args(files), client, sleep=lambda _: None)
    assert client.metadata["description"] == expected


@pytest.mark.parametrize("draft_funding", [None, [], FUNDING])
def test_funding_comes_from_the_latest_version_not_the_draft(files, draft_funding):
    # Issue 7150: a draft left by an earlier run after its metadata was written
    # holds no funding; one opened for this version holds the latest version's.
    client = funded(draft_funding=draft_funding, verify=[published_version_record()])
    zr.run(args(files), client, sleep=lambda _: None)
    assert client.written_funding() == FUNDING_SENT


@pytest.mark.parametrize("draft_funding", [
    [{"award": {"number": "EX0001"}}],                            # an entry without a funder
    [{"funder": FUNDER, "award": {"number": "OTHER"}}],            # a different award
    FUNDING + [{"funder": FUNDER, "award": {"number": "ADDED"}}],  # an award added
    [{"funder": FUNDER, "award": {"number": "EX0001", "title": {"en": "A title"}}}],  # a title added
    FUNDING + [{"funder": {"name": "Another Funder"}}],            # funding without an award added
    LISTED_FUNDING,                                                # an award from the list instead
])
def test_a_draft_whose_funding_someone_changed_is_left_alone(files, draft_funding):
    # Issue 7151: writing the latest version's funding would overwrite it.
    client = funded(draft_funding=draft_funding)
    with pytest.raises(zr.ReleaseError, match="cannot be reused .*its funding is not the latest version's"):
        zr.run(args(files), client, sleep=lambda _: None)
    assert [m for m, _ in client.writes()] == ["POST"]  # only newversion


# Issue 7160: the draft's funding may differ because an earlier run stopped part way, so
# the refusal does not say that someone changed it.
FUNDING_DIFFERS = ("its funding is not the latest version's (an earlier run that stopped while writing "
                   "the funding may have left it so)")


def test_draft_problems_reads_funding_as_the_records_api_returns_it():
    draft, allowed, target = {"files": [], "metadata": dict(FRESH_DRAFT_MD)}, {LATEST_FILE}, this_runs_metadata()
    two = FUNDING + [{"funder": {"name": "Another Funder"}}]
    sent = zr.write_funding(two, "the latest version")
    for held in (None, [], two, list(reversed(two)), sent):
        assert zr.draft_problems(draft, DEPOSITION_MD, target, allowed, held, sent) == []
    for held in (FUNDING, [{"funder": {}}], "EX0001", two + LISTED_FUNDING):
        assert zr.draft_problems(draft, DEPOSITION_MD, target, allowed, held, sent) == [FUNDING_DIFFERS]
    # With no funding on the latest version, a draft holding any is refused.
    assert zr.draft_problems(draft, DEPOSITION_MD, target, allowed, FUNDING, []) == [FUNDING_DIFFERS]


@pytest.mark.parametrize("newversion_status", [201, 400])
def test_the_draft_the_sandbox_rehearsal_left_is_reused(files, newversion_status):
    # Issue 7155: the rehearsal of 2026-12-19 uploaded the archive, then the
    # metadata write was refused, so its draft still holds what newversion copied:
    # the latest version's title, creators and funding, and no version.
    client = funded(newversion_status=newversion_status, drafts=[LEFTOVER], draft_files=(ARCHIVE,),
                    draft_metadata=dict(FRESH_DRAFT_MD, grants=DEPOSITION_GRANTS),
                    verify=[published_version_record()])
    zr.run(args(files), client, sleep=lambda _: None)
    assert client.written_funding() == FUNDING_SENT
    assert ("POST", "/deposit/depositions/950/actions/publish") in client.calls


def test_a_draft_left_after_its_metadata_but_before_its_funding_is_reused(files):
    # A run that stopped at the funding write leaves this run's metadata and no funding.
    client = funded(newversion_status=400, drafts=[LEFTOVER], draft_files=(ARCHIVE,),
                    draft_metadata=this_runs_metadata(), draft_funding=None,
                    verify=[published_version_record()])
    zr.run(args(files), client, sleep=lambda _: None)
    assert client.written_funding() == FUNDING_SENT


def test_a_version_already_on_zenodo_is_skipped_without_writes(files):
    client = FakeClient(versions=("1.0.0", "2.0.0"))
    message = zr.run(args(files), client)
    assert "already on Zenodo" in message
    assert client.writes() == []


def test_dry_run_checks_the_token_and_writes_nothing(files):
    client = FakeClient()
    message = zr.run(args(files, "--dry-run"), client)
    assert message.startswith("Dry run")
    assert ("GET", f"/deposit/depositions/{LATEST}") in client.calls
    assert client.writes() == []


def test_dry_run_without_a_token_fails_unless_allowed(files):
    with pytest.raises(zr.ReleaseError, match="ZENODO_TOKEN is not set"):
        zr.run(args(files, "--dry-run"), FakeClient(token=None))
    client = FakeClient(token=None)
    zr.run(args(files, "--dry-run", "--allow-no-token"), client)
    assert ("GET", f"/deposit/depositions/{LATEST}") not in client.calls
    assert client.writes() == []


def test_allow_no_token_is_refused_outside_a_dry_run(files):
    with pytest.raises(SystemExit):
        args(files, "--allow-no-token")


@pytest.mark.parametrize("ref, citation_version, schema_version, rehearsal", [
    ("2.0.1", "2.0.0", "2.0.0", False),   # tag differs
    ("v2.0.0", "2.0.0", "2.0.0", False),  # a v prefix is a different string
    ("2.0.0", "2.0.0", "1.9.0", False),   # schema differs
    ("main", "2.0.0", "1.9.0", True),     # a rehearsal still compares CITATION.cff and schema
])
def test_versions_must_agree_before_anything_is_called(files, ref, citation_version, schema_version, rehearsal):
    citation, schema, _ = files
    citation.write_text(yaml.safe_dump(dict(CITATION, version=citation_version)), encoding="utf-8")
    schema.write_text(yaml.safe_dump(dict(SCHEMA, version=schema_version)), encoding="utf-8")
    extra = ["--sandbox", "--rehearsal"] if rehearsal else []
    client = FakeClient(api=zr.SANDBOX_API if rehearsal else API)
    with pytest.raises(zr.ReleaseError, match="versions disagree"):
        zr.run(args(files, *extra, ref=ref), client)
    assert client.calls == []


def test_an_older_version_than_one_on_zenodo_is_refused_unless_allowed(files):
    client = FakeClient(versions=("1.0.0", "2.1.0"))
    with pytest.raises(zr.ReleaseError, match="lower than 2.1.0"):
        zr.run(args(files), client)
    assert client.writes() == []
    message = zr.run(args(files, "--dry-run", "--allow-older"), FakeClient(versions=("1.0.0", "2.1.0")))
    assert message.startswith("Dry run")


def test_numeric_order_is_by_number_not_by_text():
    zr.check_order("2.10.0", ["2.9.0"], allow_older=False)
    with pytest.raises(zr.ReleaseError):
        zr.check_order("2.9.0", ["2.10.0"], allow_older=False)
    zr.check_order("2.0.0-rc1", ["3.0.0"], allow_older=False)  # not dotted numeric: not compared


def test_a_rehearsal_archives_any_ref_under_the_citation_version(files):
    citation = files[0]
    citation.write_text(yaml.safe_dump(dict(CITATION, doi="10.5281/zenodo.1")), encoding="utf-8")
    client = FakeClient(api=zr.SANDBOX_API, verify=[published_version_record()])
    zr.run(args(files, "--sandbox", "--rehearsal", "--concept-doi", f"10.5072/zenodo.{CONCEPT}", ref="main"),
           client, sleep=lambda _: None)
    assert client.metadata["version"] == "2.0.0"
    assert client.metadata["related_identifiers"][-1]["identifier"].endswith("/tree/main")


@pytest.mark.parametrize("doi, api, match", [
    ("10.5072/zenodo.900", API, "does not belong"),
    ("10.5281/zenodo.900", zr.SANDBOX_API, "does not belong"),
    ("10.1234/other.900", API, "not a Zenodo DOI"),
    (None, API, "not a Zenodo DOI"),
])
def test_concept_doi_must_belong_to_the_chosen_zenodo(doi, api, match):
    with pytest.raises(zr.ReleaseError, match=match):
        zr.concept_record_id(doi, api)


def test_a_version_doi_is_refused(files):
    client = FakeClient(initial=(200, {"id": 901, "conceptrecid": "899", "metadata": {}}))
    with pytest.raises(zr.ReleaseError, match="version DOI"):
        zr.run(args(files), client)
    assert client.writes() == []


LEFTOVER = {"id": 950, "conceptrecid": CONCEPT, "submitted": False, "links": {"self": DRAFT}}
OTHER_CONCEPT = {"id": 777, "conceptrecid": "123", "submitted": False,
                 "links": {"self": f"{API}/deposit/depositions/777"}}


@pytest.mark.parametrize("draft_files", [(LATEST_FILE,), (ARCHIVE,), ()])
def test_a_draft_left_by_a_failed_run_is_reused(files, draft_files):
    client = FakeClient(newversion_status=400, drafts=[LEFTOVER, OTHER_CONCEPT], draft_files=draft_files,
                        verify=[published_version_record()])
    zr.run(args(files), client, sleep=lambda _: None)
    assert ("POST", "/deposit/depositions/950/actions/publish") in client.calls


def test_a_draft_left_after_its_metadata_was_written_is_reused(files, capsys):
    client = FakeClient(newversion_status=400, drafts=[LEFTOVER], draft_files=(ARCHIVE,),
                        draft_metadata=this_runs_metadata(), verify=[published_version_record()])
    zr.run(args(files), client, sleep=lambda _: None)
    assert ("POST", "/deposit/depositions/950/actions/publish") in client.calls
    assert "does not hold the latest version's" not in capsys.readouterr().out


@pytest.mark.parametrize("lost", [
    ("license",), ("custom",), ("access_right",), ("related_identifiers",),
    ("license", "custom", "access_right", "related_identifiers"),
])
def test_a_reused_draft_that_lost_fields_is_published_with_the_latest_versions(files, capsys, lost):
    # Issue 7158: the licence, access, custom fields and related identifiers are
    # the latest version's, read before any write, never a reused draft's.
    damaged = {k: v for k, v in this_runs_metadata().items() if k not in lost}
    client = FakeClient(newversion_status=400, drafts=[LEFTOVER], draft_files=(ARCHIVE,),
                        draft_metadata=damaged, verify=[published_version_record()])
    zr.run(args(files), client, sleep=lambda _: None)
    assert client.metadata == this_runs_metadata()
    assert client.metadata["license"] == "mit-license" and client.metadata["access_right"] == "open"
    assert client.metadata["custom"] == CUSTOM
    assert client.metadata["related_identifiers"][0] == RELATED[0]
    out = capsys.readouterr().out
    assert f"The draft does not hold the latest version's {', '.join(sorted(lost))}; the latest" in out


@pytest.mark.parametrize("changed", [{"license": "cc-by-4.0"}, {"access_right": "closed"}, {"custom": {}}])
def test_a_reused_draft_whose_fields_differ_gets_the_latest_versions(files, capsys, changed):
    client = FakeClient(newversion_status=201, draft_files=(ARCHIVE,),
                        draft_metadata=dict(this_runs_metadata(), **changed), verify=[published_version_record()])
    zr.run(args(files), client, sleep=lambda _: None)
    assert client.metadata == this_runs_metadata()
    assert f"The draft does not hold the latest version's {next(iter(changed))};" in capsys.readouterr().out


def test_a_first_run_writes_the_metadata_it_previewed(files, capsys):
    # The draft newversion opens holds the latest version's values, so a first run
    # writes what it would have written from the draft, and says nothing of it.
    client = funded(verify=[published_version_record()])
    zr.run(args(files), client, sleep=lambda _: None)
    out = capsys.readouterr().out
    assert json.dumps(client.metadata, indent=1, ensure_ascii=False) in out
    assert client.metadata == zr.build_metadata(dict(FRESH_DRAFT_MD, grants=DEPOSITION_GRANTS), CITATION,
                                                "2.0.0", "2026-12-18", REPO, "2.0.0")
    assert "does not hold the latest version's" not in out


def test_the_listing_never_yields_the_published_version(files):
    # Only the published latest version is listed; it must not be taken for a draft.
    client = FakeClient(newversion_status=400, drafts=[])
    with pytest.raises(zr.ReleaseError, match="opening a new version failed: HTTP 400"):
        zr.run(args(files), client)
    assert [m for m, _ in client.writes()] == ["POST"]


@pytest.mark.parametrize("newversion_status", [201, 400])
@pytest.mark.parametrize("change, problem", [
    ({"draft_files": (LATEST_FILE, "notes.pdf")}, "other files"),
    ({"draft_metadata": dict(FRESH_DRAFT_MD, title="My new title")}, "title was changed"),
    ({"draft_metadata": dict(FRESH_DRAFT_MD, creators=[{"name": "Someone, Else"}])}, "creators were changed"),
    ({"draft_metadata": dict(FRESH_DRAFT_MD, version="2.1.0-dev")}, "version was set"),
    # Funding the latest version does not have (issue 7151), as the records API returns it (issue 7155).
    ({"draft_funding": FUNDING}, "funding is not the latest version's"),
])
def test_a_draft_someone_changed_is_left_alone(files, newversion_status, change, problem):
    # newversion 201 hands back an existing draft (issue 7104); 400 falls back to the listing.
    client = FakeClient(newversion_status=newversion_status, drafts=[LEFTOVER], **change)
    with pytest.raises(zr.ReleaseError, match=problem):
        zr.run(args(files), client)
    assert [m for m, _ in client.writes()] == ["POST"]  # only newversion


def test_concept_doi_that_does_not_move_to_the_new_version_fails(files):
    stale = (200, {"id": int(LATEST), "conceptrecid": CONCEPT, "metadata": {"version": "1.0.0"}})
    client = FakeClient(verify=[stale] * 3)
    with pytest.raises(zr.ReleaseError, match="does not resolve to it yet"):
        zr.run(args(files, "--verify-attempts", "2"), client, sleep=lambda _: None)


def test_missing_abstract_stops_before_any_write(files):
    citation = files[0]
    citation.write_text(yaml.safe_dump({k: v for k, v in CITATION.items() if k != "abstract"}),
                        encoding="utf-8")
    client = FakeClient()
    with pytest.raises(zr.ReleaseError, match="no abstract"):
        zr.run(args(files), client)
    assert client.writes() == []


def test_rehearsal_is_refused_against_production(files):
    with pytest.raises(SystemExit):
        args(files, "--rehearsal", ref="main")


def test_client_refuses_an_authenticated_call_without_a_token():
    with pytest.raises(zr.ReleaseError, match="ZENODO_TOKEN is not set"):
        zr.Client(API, None).call("GET", "/deposit/depositions/1")


def test_main_reports_a_stop_and_writes_the_summary_on_success(files, monkeypatch, tmp_path):
    argv = ["--ref", "2.0.0", "--archive", str(files[2]), "--date", "2026-12-18",
            "--citation", str(files[0]), "--repository", REPO]
    monkeypatch.delenv("ZENODO_TOKEN", raising=False)
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))

    def stop(*_args, **_kwargs):
        raise zr.ReleaseError("stopped here")
    monkeypatch.setattr(zr, "run", stop)
    assert zr.main(argv) == 1
    assert not summary.exists()
    monkeypatch.setattr(zr, "run", lambda *_a, **_k: "2.0.0 archived")
    assert zr.main(argv) == 0
    assert summary.read_text(encoding="utf-8") == "2.0.0 archived\n"


def test_repository_citation_has_what_the_release_needs():
    text = (ROOT / "CITATION.cff").read_text(encoding="utf-8")
    citation = yaml.safe_load(text)
    assert citation.get("abstract")
    # description_html reads each line as a paragraph, which holds for a folded block (issue 7149).
    assert "\nabstract: >-\n" in text
    assert zr.description_html(citation["abstract"]).startswith("<p>")
    # The abstract describes the schema; a note about one archived version
    # belongs on that version's record only (issue 7145).
    assert "0.1.0" not in citation["abstract"]
    assert zr.concept_record_id(citation.get("doi"), zr.ZENODO_API) == "13964135"
    schemas = [ROOT / "src/data_sheets_schema/schema/data_sheets_schema.yaml",
               ROOT / "src/data_sheets_schema/schema/data_sheets_schema_core.yaml"]
    versions = {str(yaml.safe_load(p.read_text(encoding="utf-8"))["version"]) for p in schemas}
    assert versions == {str(citation["version"])}
    zr.creators(citation)


WORKFLOW = ROOT / ".github" / "workflows" / "zenodo-release.yaml"


def _workflow(path=WORKFLOW):
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _triggers(data):
    return data.get("on", data.get(True))  # PyYAML reads the key `on` as True


def deposit_step_output(**env):
    """Run the deposit step's shell with the release tool replaced by a printout."""
    job = _workflow()["jobs"]["deposit"]
    script = next(step["run"] for step in job["steps"] if step.get("name") == "Deposit on Zenodo")
    lines = script.rstrip("\n").splitlines()
    assert lines[-1].startswith("python tool/scripts/zenodo_release.py ")
    lines[-1] = 'printf "%s\\n" "TOKEN=${ZENODO_TOKEN}" "${args[@]}"'
    base = {"PATH": os.environ["PATH"], "CONCEPT_DOI": "", "ARCHIVE": "a.tar.gz",
            "RELEASE_DATE": "2026-12-18", "PRODUCTION_TOKEN": "prod", "SANDBOX_TOKEN": "sand"}
    result = subprocess.run(["bash", "-c", "\n".join(lines)], env={**base, **env},
                            capture_output=True, text=True, check=True)
    return result.stdout.splitlines()


LEAVE_OUT = ROOT / ".github" / "zenodo-archive-leave-out.txt"
INVENTED = ("tests/fixtures/", "notes/matched_cborg_2026-09-13/external_clinical/SYNTHETIC_")  # our own bundles


def leave_out_paths():
    lines = LEAVE_OUT.read_text(encoding="utf-8").splitlines()
    return [line for line in lines if line and not line.startswith("#")]


def run_archive_step(tmp_path, files, leave_out):
    """Run the archive step's shell on a small repository; return the result and the archive's files."""
    release = tmp_path / "release"
    for name in files:
        (release / name).parent.mkdir(parents=True, exist_ok=True)
        (release / name).write_text("x\n", encoding="utf-8")
    if leave_out is not None:
        (release / ".github").mkdir(parents=True, exist_ok=True)
        (release / ".github" / LEAVE_OUT.name).write_text(leave_out, encoding="utf-8")
    git = ["git", "-C", str(release), "-c", "user.name=t", "-c", "user.email=t", "-c", "commit.gpgsign=false"]
    for command in (["init", "-q"], ["add", "-A", "-f"], ["commit", "-q", "-m", "release"]):
        subprocess.run([*git, *command], check=True, capture_output=True)
    job = _workflow()["jobs"]["deposit"]
    script = next(step["run"] for step in job["steps"] if step.get("name") == "Release date and source archive")
    env = {"PATH": os.environ["PATH"], "HOME": str(tmp_path), "GITHUB_ENV": str(tmp_path / "env"),
           "PUBLISHED_AT": "2027-01-05T00:00:00Z", "REPO_NAME": "repo", "REF": "3.3.0"}
    result = subprocess.run(["bash", "-c", script], cwd=tmp_path, env=env, capture_output=True, text=True)
    archive = tmp_path / "repo-3.3.0.tar.gz"
    if not archive.exists():
        return result, None
    with tarfile.open(archive) as tar:
        return result, {m.name.removeprefix("repo-3.3.0/") for m in tar.getmembers() if m.isfile()}


def example(path):
    """A file name that a line of the leave-out list matches."""
    return path.replace("/**/", "/a/b/").replace("**", "a/f.txt").replace("*", "x")


def test_the_archive_leaves_out_the_listed_files_and_keeps_the_rest(tmp_path):
    left_out = {example(path) for path in leave_out_paths()}
    left_out |= {"data/raw/P/a.pdf", "data/release_2030-01/raw/P/a.html", "data/release_2030-01/P_preprocessed.txt",
                "data/release_2030-01/processed/P/a.txt", "data/preprocessed/concatenated/P_preprocessed.txt",
                "data/ro-crate_packages/P/raw/ro-crate-metadata.json", "data/x/y/P_crate_mapping_sources.json"}
    kept = {"README.md", "data/release_2030-01/captures.tsv", "data/release_2030-01/P_preprocessed_chunks.yaml",
            "data/preprocessed/source_manifest.yaml", "data/ro-crate_packages/P/processed/P_crate_changes.md",
            "src/raw/module.py"}
    result, names = run_archive_step(tmp_path, left_out | kept, LEAVE_OUT.read_text(encoding="utf-8"))
    assert result.returncode == 0, result.stderr
    assert names == kept | {".github/" + LEAVE_OUT.name}


@pytest.mark.parametrize("leave_out", ["# note\n\nb.txt", "# note\r\n\r\nb.txt\r\n"],
                         ids=["no line end at the end", "Windows line ends"])
def test_the_line_ends_of_the_leave_out_list_do_not_matter(tmp_path, leave_out):
    result, names = run_archive_step(tmp_path, {"a.txt", "b.txt"}, leave_out)
    assert result.returncode == 0, result.stderr
    assert "a.txt" in names and "b.txt" not in names


@pytest.mark.parametrize("leave_out", [None, "", "# only a note\n\n"])
def test_no_archive_is_made_without_a_leave_out_list(tmp_path, leave_out):
    result, names = run_archive_step(tmp_path, {"data/raw/P/a.pdf"}, leave_out)
    assert result.returncode != 0
    assert names is None


@pytest.mark.parametrize("line", ["c.txt", " b.txt", "b.txt ", chr(0xFEFF) + "b.txt"],
                         ids=["no such file", "blank before", "blank after", "byte-order mark"])
def test_no_archive_is_made_when_a_line_matches_no_file(tmp_path, line):
    result, names = run_archive_step(tmp_path, {"a.txt", "b.txt"}, f"a.txt\n{line}\n")
    assert result.returncode != 0
    assert "no file matches" in result.stdout
    assert names is None


def tracked(*pathspecs):
    if not (ROOT / ".git").exists():
        pytest.skip("needs the git checkout, not a source archive")
    out = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z", "--", *pathspecs],
                         capture_output=True, text=True, check=True).stdout
    return [name for name in out.split("\0") if name]


def test_every_line_of_the_leave_out_list_matches_a_file():
    unmatched = [path for path in leave_out_paths() if not tracked(f":(glob){path}")]
    assert unmatched == []


def test_no_folder_or_bundle_of_source_documents_is_left_in_the_archive():
    """By name only. Copies elsewhere are found by the scan script that the list names."""
    kept = tracked(".", *(f":(exclude,glob){path}" for path in leave_out_paths()))
    assert [name for name in kept if re.match(r"data/(.+/)?raw/", name)] == []
    bundles = [name for name in kept if re.search(r"_preprocessed(_with_crate)?\.txt$", name)]
    assert [name for name in bundles if not name.startswith(INVENTED)] == []
    assert [name for name in kept if "/kids_first/processed/" in name] == []
    captures = [name for name in kept if re.fullmatch(r"data/release_[^/]+/captures\.tsv", name)]
    assert captures  # the lists of what was collected stay in


def test_zenodo_workflow_runs_on_released_and_by_hand():
    triggers = _triggers(_workflow())
    assert triggers["release"] == {"types": ["released"]}
    assert set(triggers["workflow_dispatch"]["inputs"]) == {"ref", "dry_run", "sandbox", "concept_doi"}
    assert triggers["workflow_dispatch"]["inputs"]["dry_run"]["default"] is True


def test_a_release_event_can_never_be_a_rehearsal_or_reach_the_sandbox():
    env = _workflow()["jobs"]["deposit"]["env"]
    assert env["REF"] == "${{ github.event_name == 'release' && github.event.release.tag_name || inputs.ref }}"
    assert env["DRY_RUN"] == "${{ github.event_name == 'workflow_dispatch' && inputs.dry_run || false }}"
    assert env["SANDBOX"] == "${{ github.event_name == 'workflow_dispatch' && inputs.sandbox || false }}"
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "--allow-no-token" not in text and "--allow-older" not in text


@pytest.mark.parametrize("ref, dry_run, sandbox, expected, unexpected", [
    ("3.3.0", "false", "false", ["TOKEN=prod"], ["--dry-run", "--rehearsal", "--sandbox"]),  # a release
    ("3.3.0", "true", "false", ["TOKEN=prod", "--dry-run"], ["--rehearsal", "--sandbox"]),  # issue 7105
    ("main", "true", "false", ["TOKEN=prod", "--dry-run", "--rehearsal"], ["--sandbox"]),
    ("main", "false", "true", ["TOKEN=sand", "--sandbox", "--rehearsal"], ["--dry-run"]),
])
def test_the_deposit_step_passes_the_right_token_and_flags(ref, dry_run, sandbox, expected, unexpected):
    out = deposit_step_output(REF=ref, DRY_RUN=dry_run, SANDBOX=sandbox)
    assert out[0].startswith("TOKEN=")
    for item in expected:
        assert item in out, (item, out)
    for item in unexpected:
        assert item not in out, (item, out)
    assert out[out.index("--ref") + 1] == ref


def test_a_missing_sandbox_token_never_falls_back_to_production():
    out = deposit_step_output(REF="main", DRY_RUN="false", SANDBOX="true", SANDBOX_TOKEN="")
    assert out[0] == "TOKEN="


def test_the_job_runs_in_the_zenodo_environment_with_pinned_actions():
    job = _workflow()["jobs"]["deposit"]
    assert job["environment"] == "zenodo"
    uses = [step["uses"] for step in job["steps"] if "uses" in step]
    assert uses and all(re.fullmatch(r"[\w-]+/[\w-]+@[0-9a-f]{40}", u) for u in uses), uses
    checkouts = [step for step in job["steps"] if step.get("uses", "").startswith("actions/checkout@")]
    assert len(checkouts) == 2
    assert all(step["with"]["persist-credentials"] is False for step in checkouts)


def test_the_production_token_has_a_name_no_repository_secret_shares():
    text = WORKFLOW.read_text(encoding="utf-8")
    code = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))
    assert re.findall(r"secrets\.\w+", code) == ["secrets.ZENODO_PRODUCTION_TOKEN", "secrets.ZENODO_SANDBOX_TOKEN"]
    assignments = [line.strip() for line in code.splitlines() if "ZENODO_TOKEN=" in line]
    assert assignments == ['if [ "$SANDBOX" = "true" ]; then export ZENODO_TOKEN="$SANDBOX_TOKEN"; '
                           'else export ZENODO_TOKEN="$PRODUCTION_TOKEN"; fi']


def test_pypi_workflow_no_longer_runs_on_releases():
    assert set(_triggers(_workflow(ROOT / ".github" / "workflows" / "pypi-publish.yaml"))) == {"workflow_dispatch"}
