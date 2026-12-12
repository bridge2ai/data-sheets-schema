"""Offline, adversarial acceptance tests for term conformance (issue 6512)."""

from copy import deepcopy
import hashlib
import json
from pathlib import Path

import pytest
import yaml

from data_sheets_schema import term_conformance
from data_sheets_schema.schema_snapshot import capture_schema


def _raw(value):
    return yaml.safe_dump(value, sort_keys=False).encode("utf-8")


def _source(source_id, label, prefix, local_prefix, iri):
    return {
        "id": source_id,
        "label": label,
        "curies": [{"prefix": prefix, "local_prefix": local_prefix}],
        "iri_bases": [iri],
    }


def _term_slot(vocabulary, sources, *, multivalued=False):
    return {
        "range": "uriorcurie",
        "multivalued": multivalued,
        "values_from": [vocabulary],
        "annotations": {
            "d4d:termSources": ", ".join(source["label"] for source in sources),
            "d4d:termSourceIdentifierForms": json.dumps({"version": 1, "sources": sources}),
        },
    }


def _schema_document():
    topic = [_source("go", "GO", "GO", "", "http://purl.obolibrary.org/obo/GO_")]
    substrate = [
        _source("edam-data", "EDAM Data", "EDAM", "data_", "http://edamontology.org/data_"),
        _source("edam-format", "EDAM Format", "EDAM", "format_", "http://edamontology.org/format_"),
    ]
    instances = {"range": "Instance", "multivalued": True, "inlined_as_list": True}
    return {
        "id": "https://example.test/term-conformance",
        "name": "term_conformance_fixture",
        "prefixes": {
            "xsd": "http://www.w3.org/2001/XMLSchema#",
            "GO": "http://purl.obolibrary.org/obo/GO_",
            "EDAM": "http://edamontology.org/",
        },
        "default_range": "string",
        "types": {
            "string": {"base": "str", "uri": "xsd:string"},
            "uriorcurie": {"base": "str", "uri": "xsd:anyURI"},
        },
        "classes": {
            "RootSlots": {"attributes": {"instances": deepcopy(instances)}},
            "Dataset": {
                "is_a": "RootSlots",
                "attributes": {
                    "name": {},
                    "description": {},
                    "part": {"range": "Part", "inlined": True},
                },
            },
            "CoreDataset": {"attributes": {"name": {}, "instances": deepcopy(instances)}},
            "Part": {"attributes": {"instances": deepcopy(instances)}},
            "Instance": {
                "attributes": {
                    "data_topic": _term_slot("EXREG_TOPIC", topic),
                    "data_substrate": _term_slot("EXREG_SUBSTRATE", substrate),
                    "other_topics": _term_slot("EXREG_TOPIC", topic, multivalued=True),
                    "description": {},
                },
            },
        },
    }


def _capture(tmp_path, document, name="schema.yaml"):
    path = tmp_path / name
    path.write_bytes(_raw(document))
    return capture_schema(path, strict=True)


@pytest.fixture
def schema_snapshot(tmp_path):
    return _capture(tmp_path, _schema_document())


@pytest.fixture
def vocabulary_raw():
    return _raw({"vocabularies": {
        "EXREG_TOPIC": {"EXREG_TOPIC:1": "Synthetic topic"},
        "EXREG_SUBSTRATE": {"EXREG_SUBSTRATE:1": "Synthetic substrate"},
    }})


def _json(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def _sha(raw):
    return hashlib.sha256(raw.encode("utf-8") if isinstance(raw, str) else raw).hexdigest()


def _policy(*, profile="neutral", missing=(), incomplete=(), empty=(), obsolete=()):
    rows = []
    for source_id, identifiers in (
        ("go", ["0008150"]),
        ("edam-data", ["0006"]),
        ("edam-format", ["1915"]),
    ):
        if source_id in missing:
            continue
        raw = _json({
            "kind": "d4d_term_index",
            "version": 1,
            "source_id": source_id,
            "source": {
                "uri": "https://example.test/synthetic/" + source_id,
                "version": "synthetic-fixture-1",
                "sha256": _sha("invented source bytes for " + source_id),
            },
            "complete": source_id not in incomplete,
            "identifiers": [] if source_id in empty else identifiers,
            "obsolete_identifiers": identifiers if source_id in obsolete else [],
        })
        rows.append({"source_id": source_id, "sha256": _sha(raw), "raw": raw})
    manifest = _json({
        "kind": "d4d_term_policy",
        "version": 1,
        "profile": profile,
        "sources": [{"source_id": row["source_id"], "path": row["source_id"] + ".json",
                     "sha256": row["sha256"]} for row in rows],
    })
    return {
        "kind": "d4d_term_policy_capture",
        "version": 1,
        "profile": profile,
        "manifest": {"sha256": _sha(manifest), "raw": manifest},
        "sources": rows,
    }


def _check(raw, snapshot, *, target="Dataset", profile="neutral", vocabulary=None, policy=None):
    return term_conformance.check_record(
        raw,
        schema_snapshot=snapshot,
        target_class=target,
        profile_name=profile,
        vocabulary_raw=vocabulary,
        policy_capture=_policy(profile=profile) if policy is None else policy,
    )


def _assert_counts(report, *, valid=0, invalid=0, unverified=0):
    counts = report["counts"]
    assert counts["valid"] == valid
    assert counts["invalid"] == invalid
    assert counts["unverified"] == unverified
    assert counts["populated"] == valid + invalid + unverified
    assert counts["unpopulated"] >= 0


@pytest.mark.parametrize("target", ["Dataset", "CoreDataset"])
def test_nested_terms_use_their_owning_class_for_both_roots(schema_snapshot, target):
    report = _check(_raw({"instances": [{
        "data_topic": "GO:0008150",
        "data_substrate": "EDAM:format_1915",
    }]}), schema_snapshot, target=target)
    assert report["version"] == 1
    assert report["status"] == "pass"
    assert report["checked"] is True and report["passed"] is True
    _assert_counts(report, valid=2)
    rows = {row["path"]: row for row in report["findings"] if row["status"] == "valid"}
    assert set(rows) == {"/instances/0/data_topic", "/instances/0/data_substrate"}
    assert rows["/instances/0/data_topic"]["class"] == "Instance"
    assert rows["/instances/0/data_topic"]["source_id"] == "go"
    assert rows["/instances/0/data_topic"]["identifier"] == "0008150"


def test_list_single_object_and_repeated_values_are_counted_per_path(schema_snapshot):
    record = {
        "instances": [{"data_topic": "GO:0008150",
                       "other_topics": ["GO:0008150", "GO:0008150"]}],
        "part": {"instances": [{"data_topic": "GO:0008150"}]},
        "description": "GO:9999999 is prose outside a controlled slot.",
    }
    report = _check(_raw(record), schema_snapshot)
    assert report["passed"] is True
    _assert_counts(report, valid=4)
    assert {row["path"] for row in report["findings"] if row["status"] == "valid"} == {
        "/instances/0/data_topic",
        "/instances/0/other_topics/0",
        "/instances/0/other_topics/1",
        "/part/instances/0/data_topic",
    }


@pytest.mark.parametrize("slot,value,source_id,identifier", [
    ("data_topic", "GO:0008150", "go", "0008150"),
    ("data_topic", "http://purl.obolibrary.org/obo/GO_0008150", "go", "0008150"),
    ("data_substrate", "EDAM:data_0006", "edam-data", "0006"),
    ("data_substrate", "http://edamontology.org/data_0006", "edam-data", "0006"),
    ("data_substrate", "EDAM:format_1915", "edam-format", "1915"),
])
def test_declared_identifier_forms_share_exact_source_membership(
        schema_snapshot, slot, value, source_id, identifier):
    report = _check(_raw({"instances": [{slot: value}]}), schema_snapshot)
    assert report["passed"] is True
    _assert_counts(report, valid=1)
    row = next(row for row in report["findings"] if row["status"] == "valid")
    assert (row["source_id"], row["identifier"], row["value"]) == (source_id, identifier, value)


@pytest.mark.parametrize("slot,value", [
    ("data_topic", "EDAM:data_0006"),
    ("data_substrate", "GO:0008150"),
    ("data_substrate", "EDAM:topic_0006"),
    ("data_topic", "GO:"),
    ("data_topic", "GO:0008150 "),
    ("data_topic", " GO:0008150"),
    ("data_topic", "GO:0008150\u200b"),
    ("data_topic", "A prose description"),
])
def test_wrong_source_or_malformed_identifier_cannot_pass(schema_snapshot, slot, value):
    report = _check(_raw({"instances": [{slot: value}]}), schema_snapshot)
    assert report["status"] == "fail"
    assert report["passed"] is False
    _assert_counts(report, invalid=1)
    row = next(row for row in report["findings"] if row["status"] == "invalid")
    assert row["path"] == "/instances/0/" + slot
    assert row["value"] == value
    assert row["reason"]


def test_unknown_identifier_is_invalid_only_with_complete_source_data(schema_snapshot):
    raw = _raw({"instances": [{"data_topic": "GO:9999999"}]})
    complete = _check(raw, schema_snapshot)
    assert complete["status"] == "fail"
    assert complete["checked"] is True and complete["passed"] is False
    _assert_counts(complete, invalid=1)
    for policy in (_policy(missing=("go",)), _policy(incomplete=("go",))):
        missing = _check(raw, schema_snapshot, policy=policy)
        assert missing["status"] == "unverified"
        assert missing["checked"] is False and missing["passed"] is False
        _assert_counts(missing, unverified=1)


def test_known_member_of_incomplete_source_is_not_verified(schema_snapshot):
    """An incomplete index verifies nothing, not even a member it lists (review of PR 6519)."""
    report = _check(_raw({"instances": [{"data_topic": "GO:0008150"}]}),
                    schema_snapshot, policy=_policy(incomplete=("go",)))
    assert report["checked"] is False and report["passed"] is False
    assert report["status"] == "unverified"
    _assert_counts(report, unverified=1)
    assert [row["reason"] for row in report["findings"] if row["status"] == "unverified"] == [
        "member_of_incomplete_source"]


def test_obsolete_member_of_incomplete_source_stays_invalid(schema_snapshot):
    report = _check(_raw({"instances": [{"data_topic": "GO:0008150"}]}),
                    schema_snapshot, policy=_policy(incomplete=("go",), obsolete=("go",)))
    _assert_counts(report, invalid=1)
    assert [row["reason"] for row in report["findings"] if row["status"] == "invalid"] == [
        "obsolete_identifier"]


def test_a_date_valued_term_is_invalid_and_its_report_can_be_written(schema_snapshot):
    """YAML reads an unquoted date as a date object; the finding must stay serializable."""
    report = _check(b"instances:\n  - data_topic: 2026-12-02\n", schema_snapshot)
    _assert_counts(report, invalid=1)
    row = [row for row in report["findings"] if row["status"] == "invalid"][0]
    assert row["reason"] == "malformed_identifier"
    assert row["value"] == {"python_type": "date", "text": "2026-12-02"}
    assert json.loads(json.dumps(report, allow_nan=False))["findings"] == report["findings"]


def test_empty_complete_source_is_not_confused_with_unavailable_source(schema_snapshot):
    report = _check(_raw({"instances": [{"data_topic": "GO:0008150"}]}),
                    schema_snapshot, policy=_policy(empty=("go",)))
    assert report["status"] == "fail" and report["checked"] is True
    _assert_counts(report, invalid=1)


@pytest.mark.parametrize("record", [{}, {"name": "No instances"}, {"instances": []},
    {"instances": [{"data_topic": None, "data_substrate": None, "other_topics": []}]}])
def test_no_populated_terms_reports_vacuous_applicability_honestly(schema_snapshot, record):
    report = _check(_raw(record), schema_snapshot, target="CoreDataset", policy=_policy(missing=("go",)))
    assert report["status"] == "not_applicable"
    assert report["checked"] is True and report["passed"] is True
    _assert_counts(report)


@pytest.mark.parametrize("value", [False, 0, 7, "", {}, ["GO:0008150"]])
def test_falsey_or_wrong_shaped_populated_value_is_not_missing(schema_snapshot, value):
    report = _check(_raw({"instances": [{"data_topic": value}]}), schema_snapshot)
    assert report["passed"] is False
    assert report["status"] != "not_applicable"
    assert report.get("problems") or report["counts"]["invalid"] > 0


@pytest.mark.parametrize("value", [{"data_topic": "GO:0008150"}, ["GO:0008150"]])
def test_malformed_parent_cannot_hide_nested_terms(schema_snapshot, value):
    report = _check(_raw({"instances": value}), schema_snapshot)
    assert report["passed"] is False
    assert report.get("problems")


def test_profile_vocabulary_membership_is_slot_specific(schema_snapshot, vocabulary_raw):
    good = _check(_raw({"instances": [{"data_topic": "EXREG_TOPIC:1"}]}), schema_snapshot,
                  profile="example-profile", vocabulary=vocabulary_raw)
    assert good["passed"] is True
    _assert_counts(good, valid=1)
    wrong = _check(_raw({"instances": [{"data_topic": "EXREG_SUBSTRATE:1"}]}), schema_snapshot,
                   profile="example-profile", vocabulary=vocabulary_raw)
    assert wrong["passed"] is False and wrong["status"] == "fail"
    _assert_counts(wrong, invalid=1)


def test_explicit_missing_vocabulary_cannot_borrow_ambient_profile(schema_snapshot, monkeypatch):
    from data_sheets_schema import profiles, schema_digest

    def ambient(*args, **kwargs):
        pytest.fail("term conformance consulted ambient profile or vocabulary")

    monkeypatch.setenv("D4D_PROFILE", "example-profile")
    monkeypatch.setattr(profiles, "active_profile", ambient)
    monkeypatch.setattr(schema_digest, "vocabularies", ambient)
    report = _check(_raw({"instances": [{"data_topic": "EXREG_TOPIC:1"}]}), schema_snapshot,
                    profile="example-profile", vocabulary=None)
    assert report["status"] == "unverified"
    assert report["checked"] is False and report["passed"] is False
    _assert_counts(report, unverified=1)


@pytest.mark.parametrize("raw", [
    b"instances: []\ninstances:\n- data_topic: GO:0008150\n",
    b"instances:\n- data_topic: GO:9999999\n  data_topic: GO:0008150\n",
    b"instances: [\n",
    b"instances: &loop [*loop]\n",
    b"---\ninstances: []\n---\ninstances: []\n",
])
def test_unreadable_or_ambiguous_yaml_cannot_produce_a_pass(schema_snapshot, raw):
    report = _check(raw, schema_snapshot)
    assert report["passed"] is False
    assert report.get("problems")


def test_duplicate_vocabulary_keys_cannot_certify_membership(schema_snapshot):
    vocabulary = b"vocabularies:\n  EXREG_TOPIC:\n    EXREG_TOPIC:1: Old\n    EXREG_TOPIC:1: New\n"
    with pytest.raises(ValueError):
        _check(_raw({"instances": [{"data_topic": "EXREG_TOPIC:1"}]}), schema_snapshot,
               profile="example-profile", vocabulary=vocabulary)


def test_captured_schema_and_input_objects_are_not_reopened_or_mutated(schema_snapshot):
    policy = _policy()
    before_policy = deepcopy(policy)
    before_snapshot = deepcopy(schema_snapshot)
    raw = _raw({"instances": [{"data_topic": "GO:0008150"}]})
    schema_snapshot.sources[0][1].write_bytes(b"not: the captured schema\n")
    report = _check(raw, schema_snapshot, policy=policy)
    assert report["passed"] is True
    _assert_counts(report, valid=1)
    assert policy == before_policy
    assert schema_snapshot == before_snapshot


def test_slot_usage_override_controls_membership_in_its_owner(tmp_path):
    schema = _schema_document()
    schema["classes"]["BaseInstance"] = schema["classes"].pop("Instance")
    schema["classes"]["Instance"] = {
        "is_a": "BaseInstance",
        "slot_usage": {"data_topic": deepcopy(
            schema["classes"]["BaseInstance"]["attributes"]["data_substrate"])},
    }
    snapshot = _capture(tmp_path, schema)
    report = _check(_raw({"instances": [{"data_topic": "EDAM:data_0006"}]}), snapshot)
    assert report["passed"] is True
    _assert_counts(report, valid=1)


@pytest.mark.parametrize('reference,passed', [(['part:1', 'part:2'], True),
                                             ([{'data_topic': 'GO:9999999'}], False)])
def test_noninline_multivalued_references_are_not_treated_as_objects(tmp_path, reference, passed):
    schema = _schema_document()
    schema['classes']['Reference'] = {'attributes': {'id': {'identifier': True}}}
    schema['classes']['Dataset']['attributes']['references'] = {
        'range': 'Reference', 'multivalued': True, 'inlined': False}
    report = _check(_raw({'references': reference}), _capture(tmp_path, schema))
    assert report['passed'] is passed


def test_registry_only_preflight_requires_every_declared_namespace(tmp_path):
    schema = _schema_document()
    schema['classes']['Instance']['attributes']['registry_only'] = {
        'range': 'uriorcurie', 'values_from': ['AVAILABLE', 'MISSING']}
    snapshot = _capture(tmp_path, schema)
    vocabulary = {'vocabularies': {'AVAILABLE': {'AVAILABLE:1': 'Fixture'}}}
    with pytest.raises(ValueError, match='registry_only: selected vocabulary unavailable'):
        term_conformance.preflight_policy(policy_capture=_policy(), profile_name='neutral',
            vocabulary_raw=_raw(vocabulary), schemas=((snapshot, 'Dataset'),))
    vocabulary['vocabularies']['MISSING'] = {'MISSING:1': 'Other fixture'}
    term_conformance.preflight_policy(policy_capture=_policy(), profile_name='neutral',
        vocabulary_raw=_raw(vocabulary), schemas=((snapshot, 'Dataset'),))


def test_mixed_outcomes_reconcile_every_populated_occurrence(schema_snapshot):
    report = _check(_raw({"instances": [
        {"data_topic": "GO:0008150"},
        {"data_topic": "GO:9999999"},
        {"data_substrate": "EDAM:data_0006"},
        {"data_topic": None},
    ]}), schema_snapshot, policy=_policy(missing=("edam-data",)))
    assert report["checked"] is False and report["passed"] is False
    _assert_counts(report, valid=1, invalid=1, unverified=1)
    assert len([row for row in report["findings"]
                if row["status"] in {"valid", "invalid", "unverified"}]) == 3


@pytest.mark.parametrize("target,filename", [
    ("Dataset", "data_sheets_schema_all.yaml"),
    ("CoreDataset", "data_sheets_schema_core_all.yaml"),
])
def test_actual_schema_roots_reach_nested_instance_terms(target, filename):
    root = Path(__file__).resolve().parents[1]
    snapshot = capture_schema(root / "src/data_sheets_schema/schema" / filename, strict=True)
    report = _check(_raw({"instances": [{"data_topic": "GO:0008150"}]}), snapshot, target=target)
    assert report["passed"] is True
    _assert_counts(report, valid=1)


def test_pair_aggregates_counts_and_does_not_erase_unverified_core(schema_snapshot):
    report = term_conformance.check_pair(
        _raw({"instances": [{"data_substrate": "EDAM:data_0006"}]}),
        _raw({"instances": [{"data_topic": "GO:0008150"}]}),
        full_schema=schema_snapshot,
        core_schema=schema_snapshot,
        profile_name="neutral",
        vocabulary_raw=None,
        policy_capture=_policy(missing=("go",)),
    )
    assert report["checked"] is False and report["passed"] is False
    assert report["records"]["full"]["passed"] is True
    assert report["records"]["core"]["status"] == "unverified"
    _assert_counts(report, valid=1, unverified=1)


@pytest.mark.parametrize("tamper", ["manifest_hash", "source_hash", "source_bytes", "duplicate_source"])
def test_policy_capture_tampering_is_rejected(tamper):
    policy = _policy()
    if tamper == "manifest_hash":
        policy["manifest"]["sha256"] = "0" * 64
    elif tamper == "source_hash":
        policy["sources"][0]["sha256"] = "0" * 64
    elif tamper == "source_bytes":
        policy["sources"][0]["raw"] += " "
    else:
        policy["sources"].append(deepcopy(policy["sources"][0]))
    with pytest.raises(ValueError):
        term_conformance.validate_policy_capture(policy, profile_name="neutral")
