"""Tests for scripts/zenodo_release.py and the workflow that runs it (issue 7029).

Zenodo is replaced by a fake client that answers by method and path and records
every call, so these tests make no network request. The inherited metadata has
the fields Zenodo's legacy JSON gave for record 13964136 on 2026-12-17 (a date
without its value, custom fields, a licence object, version relations), with the
text and names replaced and two related identifiers added. The fake refuses a
date without a value the way Zenodo's legacy deserializer does (issue 7087).
"""
from __future__ import annotations

import importlib.util
import re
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
REPO = "example-org/example"
LATEST_FILE = "example-1.0.0.tar.gz"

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
# The fields of Zenodo's legacy JSON for a hand-made software record.
INHERITED = {
    "title": "Old title",
    "description": "<p>v1.0.0</p><p>Old description.</p>",
    "version": "1.0.0",
    "publication_date": "2024-10-21",
    "doi": "10.5281/zenodo.951",
    "access_right": "open",
    "license": {"id": "mit-license"},
    "resource_type": {"title": "Software", "type": "software"},
    "creators": [{"name": "doe, jane", "affiliation": "Example Lab", "orcid": "0000-0002-1825-0097"}],
    "dates": [{"type": "created"}],
    "custom": {"code:codeRepository": f"https://github.com/{REPO}",
               "code:developmentStatus": {"id": "active", "title": {"en": "Active"}}},
    "relations": {"version": [{"index": 0, "is_last": True,
                               "parent": {"pid_type": "recid", "pid_value": CONCEPT}}]},
    "related_identifiers": [
        {"identifier": "https://example.org/paper", "relation": "isCitedBy"},
        {"identifier": f"https://github.com/{REPO}/tree/1.0.0", "relation": "isSupplementTo"},
    ],
}


def legacy_put_problem(metadata: dict) -> str | None:
    """What Zenodo's legacy deserializer would refuse in a metadata update."""
    for date in metadata.get("dates") or []:
        if not (date.get("start") or date.get("end")):
            return "Invalid date provided."
    licence = metadata.get("license")
    if licence is not None and not (isinstance(licence, str) or (isinstance(licence, dict) and "id" in licence)):
        return "Invalid license value provided"
    return None


class FakeClient:
    def __init__(self, api=API, token: str | None = "secret", versions=("1.0.0",), newversion_status=201,
                 drafts=None, draft_files=(LATEST_FILE,), verify=None, initial=None):
        self.api = api
        self.token = token
        self.calls = []
        self.versions = list(versions)
        self.newversion_status = newversion_status
        self.drafts = drafts or []
        self.draft_files = list(draft_files)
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
                         "metadata": dict(INHERITED), "files": [{"key": LATEST_FILE, "size": 10}]}
        if method == "GET" and path.startswith("/records?q=conceptrecid:"):
            size = int(path.split("size=")[1].split("&")[0])
            if size > 25:  # zenodo.org answers 400 to larger pages
                return 400, {"error": "Page size cannot be greater than 25."}
            hits = [{"metadata": {"version": v}} for v in self.versions]
            return 200, {"hits": {"hits": hits, "total": len(hits)}}
        if method == "GET" and path == f"/deposit/depositions/{LATEST}":
            return 200, {"id": int(LATEST), "metadata": dict(INHERITED),
                         "files": [{"id": "f0", "filename": LATEST_FILE}]}
        if method == "POST" and path.endswith("/actions/newversion"):
            if self.newversion_status in (200, 201):
                return self.newversion_status, {"links": {"latest_draft": DRAFT}}
            return self.newversion_status, {"error": "Please remove all files first."}
        if method == "GET" and path.startswith("/deposit/depositions?status=draft"):
            return 200, self.drafts
        if method == "GET" and url == DRAFT:
            files = [{"id": f"f{i + 1}", "filename": name} for i, name in enumerate(self.draft_files)]
            return 200, {"id": 950, "links": {"bucket": BUCKET}, "files": files,
                         "metadata": dict(INHERITED, version=None, publication_date=None)}
        if method == "DELETE" and url.startswith(f"{DRAFT}/files/"):
            return 204, {}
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
    archive = tmp_path / "example-2.0.0.tar.gz"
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


def test_full_release_opens_a_new_version_and_publishes_in_order(files):
    client = FakeClient(verify=[published_version_record()])
    message = zr.run(args(files), client, sleep=lambda _: None)
    assert message.startswith("2.0.0 archived on Zenodo: https://doi.org/10.5281/zenodo.950")
    assert [m for m, _ in client.writes()] == ["POST", "DELETE", "PUT", "PUT", "POST"]
    assert client.writes()[0] == ("POST", f"/deposit/depositions/{LATEST}/actions/newversion")
    assert client.uploaded is not None
    url, body, length, content_type = client.uploaded
    assert url == f"{BUCKET}/example-2.0.0.tar.gz"
    assert body == b"archive bytes" and length == len(b"archive bytes")
    assert content_type == "application/octet-stream"


def test_the_draft_metadata_sent_back_whole_is_refused_like_zenodo_does():
    # Why the script sends an allowlist (issue 7087): the inherited date has no value.
    assert legacy_put_problem(dict(INHERITED)) == "Invalid date provided."


def test_metadata_is_an_allowlist_with_citation_fields_and_inherited_licence(files):
    client = FakeClient(verify=[published_version_record()])
    zr.run(args(files), client, sleep=lambda _: None)
    md = client.metadata
    assert set(md) == {"upload_type", "title", "description", "creators", "keywords", "version",
                       "publication_date", "license", "access_right", "custom", "related_identifiers"}
    assert md["title"] == "Example schema"
    assert md["description"] == "An example abstract."
    assert md["version"] == "2.0.0"
    assert md["publication_date"] == "2026-12-18"
    assert md["keywords"] == ["one", "two"]
    assert md["creators"] == [
        {"name": "Doe, Jane Q.", "affiliation": "Example Lab", "orcid": "0000-0002-1825-0097"},
        {"name": "Roe, Rick"}]
    assert md["license"] == {"id": "mit-license"} and md["access_right"] == "open"
    assert md["custom"] == INHERITED["custom"]
    assert md["related_identifiers"] == [
        {"identifier": "https://example.org/paper", "relation": "isCitedBy"},
        {"identifier": f"https://github.com/{REPO}/tree/2.0.0", "relation": "isSupplementTo",
         "resource_type": "software", "scheme": "url"}]


def test_source_tree_links_do_not_pile_up_across_versions():
    md = dict(INHERITED)
    for version in ("2.0.0", "2.1.0", "2.2.0"):
        md = zr.build_metadata(md, CITATION, version, "2026-12-18", REPO, version)
    trees = [r["identifier"] for r in md["related_identifiers"] if "/tree/" in r["identifier"]]
    assert trees == [f"https://github.com/{REPO}/tree/2.2.0"]
    assert {"identifier": "https://example.org/paper", "relation": "isCitedBy"} in md["related_identifiers"]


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


DRAFTS = [{"id": 950, "conceptrecid": CONCEPT, "links": {"self": DRAFT}},
          {"id": 777, "conceptrecid": "123", "links": {"self": f"{API}/deposit/depositions/777"}}]


@pytest.mark.parametrize("draft_files", [(LATEST_FILE,), ("example-2.0.0.tar.gz",), ()])
def test_a_draft_left_by_a_failed_run_is_reused(files, draft_files):
    client = FakeClient(newversion_status=400, drafts=DRAFTS, draft_files=draft_files,
                        verify=[published_version_record()])
    zr.run(args(files), client, sleep=lambda _: None)
    assert ("POST", "/deposit/depositions/950/actions/publish") in client.calls


def test_a_draft_holding_someone_elses_files_is_left_alone(files):
    client = FakeClient(newversion_status=400, drafts=DRAFTS, draft_files=(LATEST_FILE, "notes.pdf"))
    with pytest.raises(zr.ReleaseError, match="other files"):
        zr.run(args(files), client)
    assert [m for m, _ in client.writes()] == ["POST"]  # only the refused newversion


def test_new_version_failure_without_one_draft_stops(files):
    client = FakeClient(newversion_status=400, drafts=[])
    with pytest.raises(zr.ReleaseError, match="opening a new version failed: HTTP 400"):
        zr.run(args(files), client)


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


def test_repository_citation_has_what_the_release_needs():
    citation = yaml.safe_load((ROOT / "CITATION.cff").read_text(encoding="utf-8"))
    assert citation.get("abstract")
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


def test_zenodo_workflow_runs_on_released_and_by_hand():
    triggers = _triggers(_workflow())
    assert triggers["release"] == {"types": ["released"]}
    assert set(triggers["workflow_dispatch"]["inputs"]) == {"ref", "dry_run", "sandbox", "concept_doi"}
    assert triggers["workflow_dispatch"]["inputs"]["dry_run"]["default"] is True


def test_a_release_event_can_never_be_a_rehearsal_or_reach_the_sandbox():
    env = _workflow()["jobs"]["deposit"]["env"]
    for name in ("DRY_RUN", "SANDBOX"):
        assert env[name].startswith("${{ github.event_name == 'workflow_dispatch' && "), name
        assert env[name].endswith("|| false }}"), name
    text = WORKFLOW.read_text(encoding="utf-8")
    rehearsal_lines = [line.strip() for line in text.splitlines() if "--rehearsal" in line]
    assert rehearsal_lines == [
        'if [ "$SANDBOX" = "true" ]; then args+=(--sandbox --rehearsal); fi',
        'if [ "$DRY_RUN" = "true" ]; then args+=(--dry-run --rehearsal); fi']
    assert "--allow-no-token" not in text and "--allow-older" not in text


def test_the_job_runs_in_the_zenodo_environment_with_pinned_actions():
    job = _workflow()["jobs"]["deposit"]
    assert job["environment"] == "zenodo"
    uses = [step["uses"] for step in job["steps"] if "uses" in step]
    assert uses and all(re.fullmatch(r"[\w-]+/[\w-]+@[0-9a-f]{40}", u) for u in uses), uses
    checkouts = [step for step in job["steps"] if step.get("uses", "").startswith("actions/checkout@")]
    assert len(checkouts) == 2
    assert all(step["with"]["persist-credentials"] is False for step in checkouts)


def test_each_token_goes_only_to_its_own_zenodo():
    text = WORKFLOW.read_text(encoding="utf-8")
    code = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))
    assert re.findall(r"secrets\.\w+", code) == ["secrets.ZENODO_TOKEN", "secrets.ZENODO_SANDBOX_TOKEN"]
    assert code.count("PRODUCTION_TOKEN") == 3 and code.count("SANDBOX_TOKEN:") == 1
    assignments = [line.strip() for line in code.splitlines() if "ZENODO_TOKEN=" in line]
    assert assignments == ['if [ "$SANDBOX" = "true" ]; then export ZENODO_TOKEN="$SANDBOX_TOKEN"; '
                           'else export ZENODO_TOKEN="$PRODUCTION_TOKEN"; fi']
    assert ":-" not in code.split("Deposit on Zenodo")[1]  # no ${X:-fallback} in the deposit step


def test_pypi_workflow_no_longer_runs_on_releases():
    assert set(_triggers(_workflow(ROOT / ".github" / "workflows" / "pypi-publish.yaml"))) == {"workflow_dispatch"}
