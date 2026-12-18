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
"""
from __future__ import annotations

import importlib.util
import os
import re
import subprocess
import sys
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
# Funding (issue 7145), in each API's shape as zenodo-rdm's legacy serializers
# write it (site/zenodo_rdm/legacy, read 2026-12-18); funder and award invented.
# The deposit API returns only the identifier; the records API the award in full,
# with the identifier as internal_id and no id.
GRANT_ID = "10.13039/999999999::EX0001"
DEPOSITION_GRANTS = [{"id": GRANT_ID}]
RECORD_GRANTS = [{"code": "EX0001", "internal_id": GRANT_ID, "title": "Example award",
                  "funder": {"name": "Example Funder", "doi": "10.13039/999999999"}}]


def legacy_put_problem(metadata: dict) -> str | None:
    """What Zenodo's legacy deserializer would refuse in a metadata update."""
    for date in metadata.get("dates") or []:
        if not (date.get("start") or date.get("end")):
            return "Invalid date provided."
    for grant in metadata.get("grants") or []:
        # load_funding reads each grant's id and refuses an entry without one.
        if not (isinstance(grant, dict) and isinstance(grant.get("id"), str)):
            return "Invalid grant value provided"
    licence = metadata.get("license")
    if licence is not None and not (isinstance(licence, str) or (isinstance(licence, dict) and "id" in licence)):
        return "Invalid license value provided"
    return None


class FakeClient:
    def __init__(self, api=API, token: str | None = "secret", versions=("1.0.0",), newversion_status=201,
                 drafts=None, draft_files=(LATEST_FILE,), draft_metadata=None, verify=None, initial=None,
                 deposition_metadata=None):
        self.api = api
        self.token = token
        self.calls = []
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

    def latest_deposition(self):
        return {"id": int(LATEST), "conceptrecid": CONCEPT, "submitted": True, "state": "done",
                "metadata": dict(self.deposition_metadata),
                "files": [{"id": "f0", "filename": LATEST_FILE}], "links": {"self": LATEST_URL}}

    def call(self, method, url, data=None, *, content_type="application/json", auth=True, length=None):
        path = url[len(self.api):] if url.startswith(self.api) else url
        self.calls.append((method, path))
        if auth:
            assert self.token, "an authenticated call was made without a token"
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
            return 204, {}
        if method == "DELETE" and url.startswith(f"{LATEST_URL}/files/"):
            return 403, {"error": "You don't have the permission to access the requested resource."}
        if method == "PUT" and url.startswith(BUCKET + "/"):
            assert data is not None
            self.uploaded = (url, data.read(), length, content_type)
            return 201, {}
        if method == "PUT" and url == DRAFT:
            assert isinstance(data, dict)
            problem = legacy_put_problem(data["metadata"])
            if problem:
                return 400, {"error": problem}
            self.metadata = data["metadata"]
            return 200, {}
        if method == "POST" and url == f"{DRAFT}/actions/publish":
            return 202, {"id": 950, "doi": "10.5281/zenodo.950"}
        raise AssertionError(f"unexpected call {method} {url}")

    def writes(self):
        return [c for c in self.calls if c[0] != "GET"]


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
    client = FakeClient(deposition_metadata=extra)
    zr.run(args(files, "--dry-run"), client)
    assert "Not carried over from the previous version: dates, notes" in capsys.readouterr().out


def test_funding_is_carried_to_the_new_version(files, capsys):
    # Issue 7145: the release used to list grants as not carried over and drop them.
    client = FakeClient(deposition_metadata=dict(DEPOSITION_MD, grants=DEPOSITION_GRANTS),
                        draft_metadata=dict(FRESH_DRAFT_MD, grants=DEPOSITION_GRANTS),
                        verify=[published_version_record()])
    zr.run(args(files), client, sleep=lambda _: None)
    assert client.metadata["grants"] == [{"id": GRANT_ID}]
    assert "Not carried over" not in capsys.readouterr().out


def test_funding_from_the_records_api_is_sent_as_its_identifier():
    # A dry run without a token reads the records API, whose grants have no id.
    md = zr.build_metadata(dict(RECORD_MD, grants=RECORD_GRANTS), CITATION, "2.0.0", "d", REPO, "r")
    assert md["grants"] == [{"id": GRANT_ID}]
    assert legacy_put_problem(md) is None


def test_the_records_api_grants_sent_back_whole_are_refused_like_zenodo_does():
    # Why carried_grants sends the identifier alone.
    assert legacy_put_problem({"grants": RECORD_GRANTS}) == "Invalid grant value provided"


def test_the_same_grant_is_sent_once():
    md = zr.build_metadata(dict(DEPOSITION_MD, grants=DEPOSITION_GRANTS + [{"id": GRANT_ID}]),
                           CITATION, "2.0.0", "d", REPO, "r")
    assert md["grants"] == [{"id": GRANT_ID}]


@pytest.mark.parametrize("grant", [{"code": "EX0001"}, {"id": ""}, {"id": 7}, "EX0001", None])
def test_a_grant_without_an_identifier_stops_before_any_write(files, grant):
    client = FakeClient(deposition_metadata=dict(DEPOSITION_MD, grants=[grant]))
    with pytest.raises(zr.ReleaseError, match="no identifier to carry over"):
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


@pytest.mark.parametrize("draft_grants", [None, [], DEPOSITION_GRANTS, RECORD_GRANTS])
def test_funding_comes_from_the_latest_version_not_the_draft(files, draft_grants):
    # Issue 7150: a draft left by an earlier run may hold no funding; one opened
    # for this version holds the latest version's.
    draft_md = dict(FRESH_DRAFT_MD)
    if draft_grants is not None:
        draft_md["grants"] = draft_grants
    client = FakeClient(deposition_metadata=dict(DEPOSITION_MD, grants=DEPOSITION_GRANTS),
                        draft_metadata=draft_md, verify=[published_version_record()])
    zr.run(args(files), client, sleep=lambda _: None)
    assert client.metadata["grants"] == [{"id": GRANT_ID}]


@pytest.mark.parametrize("draft_grants", [
    [{"code": "EX0001"}],                            # an entry without an identifier
    [{"id": "10.13039/999999999::OTHER"}],           # a different award
    DEPOSITION_GRANTS + [{"id": "10.13039/999999999::ADDED"}],  # an award added
])
def test_a_draft_whose_funding_someone_changed_is_left_alone(files, draft_grants):
    # Issue 7151: sending the latest version's funding would overwrite it.
    client = FakeClient(deposition_metadata=dict(DEPOSITION_MD, grants=DEPOSITION_GRANTS),
                        draft_metadata=dict(FRESH_DRAFT_MD, grants=draft_grants))
    with pytest.raises(zr.ReleaseError, match="funding was changed"):
        zr.run(args(files), client, sleep=lambda _: None)
    assert [m for m, _ in client.writes()] == ["POST"]  # only newversion


def test_no_funding_on_the_latest_version_sends_none(files):
    client = FakeClient(verify=[published_version_record()])
    zr.run(args(files), client, sleep=lambda _: None)
    assert "grants" not in client.metadata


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


def test_a_draft_left_after_its_metadata_was_written_is_reused(files):
    client = FakeClient(newversion_status=400, drafts=[LEFTOVER], draft_files=(ARCHIVE,),
                        draft_metadata=this_runs_metadata(), verify=[published_version_record()])
    zr.run(args(files), client, sleep=lambda _: None)
    assert ("POST", "/deposit/depositions/950/actions/publish") in client.calls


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
    # Funding the latest version does not have (issue 7151).
    ({"draft_metadata": dict(FRESH_DRAFT_MD, grants=DEPOSITION_GRANTS)}, "funding was changed"),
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
