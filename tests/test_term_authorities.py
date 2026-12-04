"""The committed term authorities are whole, cover the schema and answer for real terms (issue 6512)."""
import json
from pathlib import Path

import pytest
import yaml

from data_sheets_schema import term_conformance
from data_sheets_schema.constants import SCHEMA_DIR
from data_sheets_schema.profiles import profile_named
from data_sheets_schema.schema_snapshot import capture_schema

AUTHORITIES = Path(__file__).resolve().parents[1] / "data" / "term_authorities" / "2026-12-04"
RECEIPT = json.loads((AUTHORITIES / "receipt.json").read_text(encoding="utf-8"))

# one current, one retired and one unknown identifier, by slot; the retired ones are marked by their publishers
TERMS = [
    ("data_topic", "GO:0008150", "valid"),
    ("data_topic", "GO:0000005", "invalid"),
    ("data_topic", "GO:9999999", "invalid"),
    ("data_topic", "MESH:D012119", "valid"),
    ("data_topic", "MESH:D999999999", "invalid"),
    ("data_topic", "EFO:0001444", "valid"),
    ("data_topic", "EFO:000910", "invalid"),
    ("data_topic", "NCIT:C25464", "valid"),
    ("data_topic", "http://purl.obolibrary.org/obo/NCIT_C25464", "valid"),
    ("data_topic", "NCIT:C100067", "invalid"),
    ("data_substrate", "EDAM:data_2526", "valid"),
    ("data_substrate", "EDAM:data_0007", "invalid"),
    ("data_substrate", "EDAM:format_3752", "valid"),
    ("data_substrate", "mediatypes:text/csv", "valid"),
    ("data_substrate", "mediatypes:application/A2L", "valid"),
    ("data_substrate", "mediatypes:application/a2l", "valid"),
    ("data_substrate", "mediatypes:application/javascript", "invalid"),
]


def captured(profile):
    return term_conformance.capture_policy(
        AUTHORITIES / f"policy-{profile}.json", RECEIPT["policy_sha256"][profile], profile_name=profile)


@pytest.fixture(scope="module")
def core_schema():
    return capture_schema(SCHEMA_DIR / "data_sheets_schema_core_all.yaml", strict=True)


@pytest.mark.parametrize("profile", sorted(RECEIPT["policy_sha256"]))
def test_every_list_is_complete_and_unchanged(profile):
    indices = {row["source_id"]: json.loads(row["raw"]) for row in captured(profile)["sources"]}
    assert set(indices) == set(RECEIPT["indices"])
    for source_id, index in indices.items():
        stated = RECEIPT["indices"][source_id]
        assert index["complete"] is True
        assert (len(index["identifiers"]), len(index["obsolete_identifiers"])) == (
            stated["identifiers"], stated["obsolete"])


def test_the_lists_cover_every_source_the_schema_declares(core_schema):
    profile = "bridge2ai"
    term_conformance.preflight_policy(
        policy_capture=captured(profile), profile_name=profile,
        vocabulary_raw=profile_named(profile).pin_path.read_bytes(),
        schemas=((core_schema, "CoreDataset"),))


def test_current_retired_and_unknown_terms_are_told_apart(core_schema):
    record = {"id": "https://example.org/dataset",
              "instances": [{slot: value} for slot, value, _ in TERMS]}
    report = term_conformance.check_record(
        yaml.safe_dump(record).encode("utf-8"), schema_snapshot=core_schema, target_class="CoreDataset",
        profile_name="neutral", vocabulary_raw=None, policy_capture=captured("neutral"))
    found = {row["value"]: row["status"] for row in report["findings"] if row["status"] != "not_applicable"}
    assert found == {value: status for _, value, status in TERMS}
