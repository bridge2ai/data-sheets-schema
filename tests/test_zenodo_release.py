"""Tests for scripts/zenodo_release.py and the workflow that runs it (issue 7029).

Zenodo is replaced by a fake client that answers by method and path and records
every call, so these tests make no network request.
"""
from __future__ import annotations

import importlib.util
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
DRAFT = f"{API}/deposit/depositions/950"
BUCKET = f"{API}/files/bucket-950"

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
INHERITED = {
    "title": "Old title", "description": "<p>old</p>", "version": "1.0.0",
    "license": "mit-license", "access_right": "open", "upload_type": "software",
    "doi": "10.5281/zenodo.951", "prereserve_doi": {"doi": "10.5281/zenodo.951"},
    "related_identifiers": [{"identifier": "https://example.org/paper", "relation": "isCitedBy"}],
}


class FakeClient:
    def __init__(self, api=API, token: str | None = "secret", versions=("1.0.0",), newversion_status=201,
                 drafts=None, verify=None, initial=None):
        self.api = api
        self.token = token
        self.calls = []
        self.versions = list(versions)
        self.newversion_status = newversion_status
        self.drafts = drafts or []
        self.verify = list(verify or [])
        self.initial = initial
        self.resolves = 0
        self.uploaded: tuple | None = None
        self.metadata: dict = {}

    def call(self, method, url, data=None, *, content_type="application/json", auth=True, length=None):
        path = url[len(self.api):] if url.startswith(self.api) else url
        self.calls.append((method, path))
        if method == "GET" and path == f"/records/{CONCEPT}":
            self.resolves += 1
            if self.resolves == 1 and self.initial:
                return self.initial
            if self.resolves > 1 and self.verify:
                return self.verify.pop(0)
            return 200, {"id": int(LATEST), "conceptrecid": CONCEPT, "doi": "10.5281/zenodo.901",
                         "metadata": {"version": "1.0.0", "title": "Old title"}}
        if method == "GET" and path.startswith("/records?q=conceptrecid:"):
            size = int(path.split("size=")[1].split("&")[0])
            if size > 25:  # zenodo.org answers 400 to larger pages
                return 400, {"error": "Page size cannot be greater than 25."}
            hits = [{"metadata": {"version": v}} for v in self.versions]
            return 200, {"hits": {"hits": hits, "total": len(hits)}}
        if method == "GET" and path == f"/deposit/depositions/{LATEST}":
            return 200, {"id": int(LATEST), "metadata": dict(INHERITED)}
        if method == "POST" and path.endswith("/actions/newversion"):
            if self.newversion_status in (200, 201):
                return self.newversion_status, {"links": {"latest_draft": DRAFT}}
            return self.newversion_status, {"error": "a draft already exists"}
        if method == "GET" and path.startswith("/deposit/depositions?status=draft"):
            return 200, self.drafts
        if method == "GET" and url == DRAFT:
            return 200, {"id": 950, "links": {"bucket": BUCKET},
                         "files": [{"id": "f1", "filename": "old.tar.gz"}],
                         "metadata": dict(INHERITED)}
        if method == "DELETE" and url == f"{DRAFT}/files/f1":
            return 204, {}
        if method == "PUT" and url.startswith(BUCKET + "/"):
            assert data is not None
            self.uploaded = (url, data.read(), length, content_type)
            return 201, {}
        if method == "PUT" and url == DRAFT:
            assert isinstance(data, dict)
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
    archive = tmp_path / "example-2.0.0.tar.gz"
    archive.write_bytes(b"archive bytes")
    return citation, schema, archive


def args(files, *extra, ref="2.0.0"):
    citation, schema, archive = files
    return zr.parse_args(["--ref", ref, "--archive", str(archive), "--date", "2026-12-18",
                          "--citation", str(citation), "--schema", str(schema),
                          "--repository", "example-org/example", "--verify-wait", "0", *extra])


def published_version_record(version="2.0.0"):
    return 200, {"id": 950, "conceptrecid": CONCEPT, "doi": "10.5281/zenodo.950",
                 "metadata": {"version": version}}


def test_full_release_opens_a_new_version_and_publishes_in_order(files):
    client = FakeClient(verify=[published_version_record()])
    message = zr.run(args(files), client, sleep=lambda s: None)
    assert message.startswith("2.0.0 archived on Zenodo: https://doi.org/10.5281/zenodo.950")
    assert [m for m, _ in client.writes()] == ["POST", "DELETE", "PUT", "PUT", "POST"]
    assert client.writes()[0] == ("POST", f"/deposit/depositions/{LATEST}/actions/newversion")
    assert client.uploaded is not None
    url, body, length, content_type = client.uploaded
    assert url == f"{BUCKET}/example-2.0.0.tar.gz"
    assert body == b"archive bytes" and length == len(b"archive bytes")
    assert content_type == "application/octet-stream"


def test_metadata_takes_citation_fields_and_keeps_the_inherited_rest(files):
    client = FakeClient(verify=[published_version_record()])
    zr.run(args(files), client, sleep=lambda s: None)
    md = client.metadata
    assert md["title"] == "Example schema"
    assert md["description"] == "An example abstract."
    assert md["version"] == "2.0.0"
    assert md["publication_date"] == "2026-12-18"
    assert md["keywords"] == ["one", "two"]
    assert md["creators"] == [
        {"name": "Doe, Jane Q.", "affiliation": "Example Lab", "orcid": "0000-0002-1825-0097"},
        {"name": "Roe, Rick"}]
    assert md["license"] == "mit-license" and md["access_right"] == "open"
    assert "doi" not in md and "prereserve_doi" not in md
    source = {"identifier": "https://github.com/example-org/example/tree/2.0.0",
              "relation": "isSupplementTo", "resource_type": "software", "scheme": "url"}
    assert md["related_identifiers"] == [INHERITED["related_identifiers"][0], source]


def test_source_link_is_added_once_when_the_draft_already_has_it(files):
    source_url = "https://github.com/example-org/example/tree/2.0.0"
    inherited = dict(INHERITED, related_identifiers=[{"identifier": source_url, "relation": "isSupplementTo"}])
    md = zr.build_metadata(inherited, CITATION, "2.0.0", "2026-12-18", source_url)
    assert [r["identifier"] for r in md["related_identifiers"]].count(source_url) == 1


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


def test_dry_run_without_a_token_reads_only_public_records(files):
    client = FakeClient(token=None)
    zr.run(args(files, "--dry-run"), client)
    assert ("GET", f"/deposit/depositions/{LATEST}") not in client.calls
    assert client.writes() == []


@pytest.mark.parametrize("ref, citation_version, schema_version, rehearsal", [
    ("2.0.1", "2.0.0", "2.0.0", False),   # tag differs
    ("v2.0.0", "2.0.0", "2.0.0", False),  # a v prefix is a different string
    ("2.0.0", "2.0.0", "1.9.0", False),   # schema differs
    ("main", "2.0.0", "1.9.0", True),     # a rehearsal still compares CITATION.cff and schema
])
def test_versions_must_agree_before_anything_is_called(files, ref, citation_version, schema_version, rehearsal):
    citation, schema, archive = files
    citation.write_text(yaml.safe_dump(dict(CITATION, version=citation_version)), encoding="utf-8")
    schema.write_text(yaml.safe_dump(dict(SCHEMA, version=schema_version)), encoding="utf-8")
    extra = ["--sandbox", "--rehearsal"] if rehearsal else []
    client = FakeClient(api=zr.SANDBOX_API if rehearsal else API)
    with pytest.raises(zr.ReleaseError, match="versions disagree"):
        zr.run(args(files, *extra, ref=ref), client)
    assert client.calls == []


def test_a_rehearsal_archives_any_ref_under_the_citation_version(files):
    citation = files[0]
    citation.write_text(yaml.safe_dump(dict(CITATION, doi="10.5281/zenodo.1")), encoding="utf-8")
    client = FakeClient(api=zr.SANDBOX_API, verify=[published_version_record()])
    zr.run(args(files, "--sandbox", "--rehearsal", "--concept-doi", f"10.5072/zenodo.{CONCEPT}", ref="main"),
           client, sleep=lambda s: None)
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


def test_a_draft_left_by_a_failed_run_is_reused(files):
    drafts = [{"id": 950, "conceptrecid": CONCEPT, "links": {"self": DRAFT}},
              {"id": 777, "conceptrecid": "123", "links": {"self": f"{API}/deposit/depositions/777"}}]
    client = FakeClient(newversion_status=400, drafts=drafts, verify=[published_version_record()])
    zr.run(args(files), client, sleep=lambda s: None)
    assert ("POST", "/deposit/depositions/950/actions/publish") in client.calls
    assert ("POST", f"/deposit/depositions/{LATEST}/actions/newversion") in client.calls


def test_new_version_failure_without_one_draft_stops(files):
    client = FakeClient(newversion_status=400, drafts=[])
    with pytest.raises(zr.ReleaseError, match="opening a new version failed: HTTP 400"):
        zr.run(args(files), client)


def test_concept_doi_that_does_not_move_to_the_new_version_fails(files):
    stale = (200, {"id": int(LATEST), "conceptrecid": CONCEPT, "metadata": {"version": "1.0.0"}})
    client = FakeClient(verify=[stale] * 3)
    with pytest.raises(zr.ReleaseError, match="does not resolve to it yet"):
        zr.run(args(files, "--verify-attempts", "2"), client, sleep=lambda s: None)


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


def test_repository_citation_has_what_the_release_needs():
    citation = yaml.safe_load((ROOT / "CITATION.cff").read_text(encoding="utf-8"))
    assert citation.get("abstract")
    schemas = [ROOT / "src/data_sheets_schema/schema/data_sheets_schema.yaml",
               ROOT / "src/data_sheets_schema/schema/data_sheets_schema_core.yaml"]
    versions = {str(yaml.safe_load(p.read_text(encoding="utf-8"))["version"]) for p in schemas}
    assert versions == {str(citation["version"])}
    zr.creators(citation)


def _workflow(name):
    text = (ROOT / ".github" / "workflows" / name).read_text(encoding="utf-8")
    data = yaml.safe_load(text)
    return data.get("on", data.get(True))  # PyYAML reads the key `on` as True


def test_zenodo_workflow_runs_on_published_releases_and_by_hand():
    triggers = _workflow("zenodo-release.yaml")
    assert triggers["release"] == {"types": ["published"]}
    assert set(triggers["workflow_dispatch"]["inputs"]) == {"ref", "dry_run", "sandbox", "concept_doi"}
    assert triggers["workflow_dispatch"]["inputs"]["dry_run"]["default"] is True


def test_each_token_goes_only_to_its_own_zenodo():
    text = (ROOT / ".github" / "workflows" / "zenodo-release.yaml").read_text(encoding="utf-8")
    assert "ZENODO_SANDBOX_TOKEN ||" not in text and "ZENODO_TOKEN ||" not in text
    assert 'if [ "$SANDBOX" = "true" ]; then export ZENODO_TOKEN="$SANDBOX_TOKEN"; else export ZENODO_TOKEN="$PRODUCTION_TOKEN"; fi' in text


def test_pypi_workflow_no_longer_runs_on_releases():
    assert set(_workflow("pypi-publish.yaml")) == {"workflow_dispatch"}
