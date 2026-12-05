"""The committed term authorities are whole, cover the schema and answer for real terms (issue 6512)."""
import json
from pathlib import Path

import pytest
import yaml
from click.testing import CliRunner

from data_sheets_schema import term_conformance
from data_sheets_schema.cli.terms import terms
from data_sheets_schema.constants import SCHEMA_DIR
from data_sheets_schema.schema_snapshot import capture_schema

AUTHORITIES = Path(__file__).resolve().parents[1] / "data" / "term_authorities" / "2026-12-04"
RECEIPT = json.loads((AUTHORITIES / "receipt.json").read_text(encoding="utf-8"))

# current, retired and unknown identifiers, by slot; the retired ones are marked by their publishers.
# A retired term must read as retired, not as unknown: a list that lost it would only say "not in the list".
CURRENT, RETIRED, UNKNOWN = ("valid", "member"), ("invalid", "obsolete_identifier"), ("invalid", "not_in_snapshot")
TERMS = [
    ("data_topic", "GO:0008150", CURRENT),
    ("data_topic", "GO:0000005", RETIRED),
    ("data_topic", "GO:9999999", UNKNOWN),
    ("data_topic", "MESH:D012119", CURRENT),
    ("data_topic", "MESH:D999999999", UNKNOWN),
    ("data_topic", "EFO:0001444", CURRENT),
    ("data_topic", "EFO:000910", RETIRED),
    ("data_topic", "NCIT:C25464", CURRENT),
    ("data_topic", "http://purl.obolibrary.org/obo/NCIT_C25464", CURRENT),
    ("data_topic", "NCIT:C100067", RETIRED),
    ("data_substrate", "EDAM:data_2526", CURRENT),
    ("data_substrate", "EDAM:data_0007", RETIRED),
    ("data_substrate", "EDAM:format_3752", CURRENT),
    ("data_substrate", "mediatypes:text/csv", CURRENT),
    ("data_substrate", "mediatypes:application/A2L", CURRENT),
    ("data_substrate", "mediatypes:application/a2l", CURRENT),
    ("data_substrate", "mediatypes:application/javascript", RETIRED),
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


@pytest.mark.parametrize("profile", sorted(RECEIPT["policy_sha256"]))
def test_the_lists_cover_every_source_the_schema_declares(profile):
    """The README's preflight command, for each profile, over the full and the core schema."""
    result = CliRunner().invoke(terms, [
        "preflight", "--profile", profile, "--policy", str(AUTHORITIES / f"policy-{profile}.json"),
        "--policy-sha256", RECEIPT["policy_sha256"][profile]])
    assert result.exit_code == 0, result.output
    assert json.loads(result.output)["ready"] is True


def test_current_retired_and_unknown_terms_are_told_apart(core_schema):
    record = {"id": "https://example.org/dataset",
              "instances": [{slot: value} for slot, value, _ in TERMS]}
    report = term_conformance.check_record(
        yaml.safe_dump(record).encode("utf-8"), schema_snapshot=core_schema, target_class="CoreDataset",
        profile_name="neutral", vocabulary_raw=None, policy_capture=captured("neutral"))
    found = {row["value"]: (row["status"], row["reason"])
             for row in report["findings"] if row["status"] != "not_applicable"}
    assert found == {value: outcome for _, value, outcome in TERMS}
