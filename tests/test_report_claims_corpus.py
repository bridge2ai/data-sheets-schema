"""Recorded report measurements must reproduce, including snapshot evidence."""
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path

import pytest
import yaml

from data_sheets_schema import backfill_checks as bc, report_claims as rc


RELEASE_HISTORY = Path("src/data_sheets_schema/schema/release_history.yaml")


def registered_schema_pairs() -> list[dict]:
    """The merged-schema hash pairs a checked block may attest (#1874).

    A block records the hashes of the schema files its check ran under. A
    schema release moves them, and the historical blocks are never rewritten
    (#1362, #1363), so a block may attest any registered release and a fresh
    recompute must attest the newest one.
    """
    releases = yaml.safe_load(RELEASE_HISTORY.read_text(encoding="utf-8"))["releases"]
    return [{"full_sha256": r["full_merged_sha256"], "core_sha256": r["core_merged_sha256"]}
            for r in releases]


#: The marker `d4d provenance record` writes on the check blocks it computes
#: inline for an agentic run (cli/provenance.py). Admitted only for the
#: inventory entries that name it (the 2026-11-22 extension of
#: tests/data/report_claims_origins.json), and compared by
#: `assert_recorded_schema_replay_matches`, never by the default comparison.
PROVENANCE_RECORD_ORIGIN = "d4d provenance record"

#: The instrument label `report_claims.check_report` writes on a v8 block
#: computed with the #684 `No slots were removed.` recognizer, which
#: `d4d provenance record` has enabled since 2026-12-02 (82eb1cb14). Admitted
#: only for the paths `v8_no_removals_sentinel` lists in
#: tests/data/report_claims_origins.json (the 2026-12-17 extension); every
#: listed block must carry the `no_removals_sentinel` key and no other may.
V8_SENTINEL_INSTRUMENT = ("v8+no-removals-sentinel (#684): recognizes `No slots were removed.` "
                          "under `## Claims`; " + rc.REPORT_CLAIMS_INSTRUMENT)


def recorded_origin(record: dict) -> str:
    """The marker on the check block of a record registered as `d4d provenance record` (#7224).

    `d4d review disposition` recomputes the check blocks after a correction, so the record whose own
    log names an amendment carries the backfill marker, and only that record may. The log is read,
    never the block whose marker is being checked (#1363).
    """
    amended = any(entry.get("disposition") == "amend" for entry in record.get("dispositions") or [])
    return bc.RECORDED_BY if amended else PROVENANCE_RECORD_ORIGIN


def assert_measurement_matches(stored, fresh, context, expected_origin, *, schemas=None):
    """Compare measurements without recasting original-run checks as backfills.

    The runner omits recorded_by; compute() necessarily adds its own origin.
    Only this documented difference is allowed. The stored origin must match
    the frozen path inventory, and every other value and key must reproduce.
    Work on a copy so even an in-memory comparison preserves the attestation.

    With `schemas` (the registered release pairs, newest last) the `schema`
    block is compared against the registry instead of byte-for-byte: the
    stored pair must be a registered release and the fresh pair the newest
    one, so a registered schema release does not read as a measurement
    change and an unregistered schema still does. Without it the block is
    compared exactly, like every other field.
    """
    assert fresh.get("recorded_by") == bc.RECORDED_BY, context
    assert expected_origin in (None, bc.RECORDED_BY), context
    if expected_origin is None:
        assert "recorded_by" not in stored, context
    else:
        assert stored.get("recorded_by") == expected_origin, context
    expected = {**stored, "recorded_by": bc.RECORDED_BY}
    if schemas is None:
        assert fresh == expected, context
        return
    assert ("schema" in stored) == ("schema" in fresh), context
    if "schema" in stored:
        assert stored["schema"] in schemas, f"{context}: unregistered schema attested"
        assert fresh["schema"] == schemas[-1], f"{context}: recompute is not under the newest release"
    expected = {k: v for k, v in expected.items() if k != "schema"}
    assert {k: v for k, v in fresh.items() if k != "schema"} == expected, context


def assert_recorded_schema_replay_matches(stored, fresh, context, *, schemas, origin=PROVENANCE_RECORD_ORIGIN):
    """Compare a block `d4d provenance record` wrote with its replay under
    the run's own recorded schema (`schema_policy="recorded"`, #4062).

    Unlike a `legacy_current` replay, this one is not recomputed under
    today's schema: its hashes describe the bytes the run itself used. So
    the fresh pair must equal the stored pair, and the stored pair must be
    a registered release, whichever release is newest. The basis is
    compared on what it identifies (path and hash); its `source` says where
    the bytes were recovered from, which moves from "on disk" to a git blob
    at the next release, and must never be the today's-schema fallback.
    Every other key and value must reproduce exactly. `origin` is the marker
    the stored block must carry (`recorded_origin`).
    """
    from data_sheets_schema.run_schema import TODAY
    assert fresh.get("recorded_by") == bc.RECORDED_BY, context
    assert stored.get("recorded_by") == origin, context
    assert stored["schema"] in schemas, f"{context}: unregistered schema attested"
    assert fresh["schema"] == stored["schema"], f"{context}: replay is not under the run's own schema"
    assert set(fresh["schema_basis"]) == set(stored["schema_basis"]) == {"full", "core"}, context
    for kind in ("full", "core"):
        was, now = stored["schema_basis"][kind], fresh["schema_basis"][kind]
        for basis in (was, now):
            assert basis["source"] != TODAY and basis["source"].startswith("the run's schema"), \
                f"{context}: {kind} schema fell back to today's"
        assert (now["path"], now["sha256"]) == (was["path"], was["sha256"]), context
        assert now["sha256"] == stored["schema"][f"{kind}_sha256"], context
    apart = {"schema", "schema_basis", "recorded_by"}
    assert ({k: v for k, v in fresh.items() if k not in apart}
            == {k: v for k, v in stored.items() if k not in apart}), context


def _recorded_replay_pair():
    pair = {"full_sha256": "a" * 64, "core_sha256": "b" * 64}
    basis = {kind: {"source": "the run's schema, on disk", "path": f"{kind}.yaml",
                    "sha256": pair[f"{kind}_sha256"]} for kind in ("full", "core")}
    stored = {"checked": True, "claims_checked": 3, "findings": [], "schema": dict(pair),
              "schema_basis": basis, "recorded_by": PROVENANCE_RECORD_ORIGIN}
    fresh = {**deepcopy(stored), "recorded_by": bc.RECORDED_BY}
    return pair, stored, fresh


def test_a_recorded_schema_replay_survives_a_later_release():
    """Review of #6309 (F5): the replay was compared with the newest release,
    which holds only while the run's release is the newest one."""
    pair, stored, fresh = _recorded_replay_pair()
    assert_recorded_schema_replay_matches(stored, fresh, "synthetic", schemas=[pair])
    later = {"full_sha256": "c" * 64, "core_sha256": "d" * 64}
    for kind in ("full", "core"):
        fresh["schema_basis"][kind]["source"] = "the run's schema, a git blob"
        fresh["schema_basis"][kind]["commit"] = "0" * 40
    assert_recorded_schema_replay_matches(stored, fresh, "synthetic", schemas=[pair, later])


@pytest.mark.parametrize("defect", ["unregistered", "other_schema", "today_fallback",
                                    "other_bytes", "measurement", "origin"])
def test_a_recorded_schema_replay_that_differs_is_rejected(defect):
    pair, stored, fresh = _recorded_replay_pair()
    schemas = [pair]
    if defect == "unregistered":
        schemas = [{"full_sha256": "c" * 64, "core_sha256": "d" * 64}]
    elif defect == "other_schema":
        fresh["schema"] = {"full_sha256": "c" * 64, "core_sha256": "d" * 64}
    elif defect == "today_fallback":
        fresh["schema_basis"]["core"]["source"] = "today's schema"
    elif defect == "other_bytes":
        fresh["schema_basis"]["full"]["sha256"] = "c" * 64
    elif defect == "measurement":
        fresh["claims_checked"] = 4
    else:
        stored["recorded_by"] = bc.RECORDED_BY
    with pytest.raises(AssertionError):
        assert_recorded_schema_replay_matches(stored, fresh, "synthetic", schemas=schemas)


def test_only_a_record_whose_log_names_a_correction_carries_the_backfill_marker():
    pair, stored, fresh = _recorded_replay_pair()
    amended = {"dispositions": [{"disposition": "retain"}, {"disposition": "amend"}]}
    for record, marker in ((amended, bc.RECORDED_BY), ({"dispositions": [{"disposition": "retain"}]},
                           PROVENANCE_RECORD_ORIGIN), ({}, PROVENANCE_RECORD_ORIGIN)):
        for written in (bc.RECORDED_BY, PROVENANCE_RECORD_ORIGIN):
            block = {**stored, "recorded_by": written}
            if written == marker:
                assert_recorded_schema_replay_matches(block, fresh, "synthetic", schemas=[pair],
                                                      origin=recorded_origin(record))
            else:
                with pytest.raises(AssertionError):
                    assert_recorded_schema_replay_matches(block, fresh, "synthetic", schemas=[pair],
                                                          origin=recorded_origin(record))


@pytest.mark.parametrize("backfilled", [False, True])
def test_original_run_and_backfill_measurements_reproduce_without_mutation(backfilled):
    stored = {"checked": True, "claims_checked": 25, "findings": [],
              "artifacts": {"phase1_snapshot": {"sha256": "a" * 64}}}
    if backfilled:
        stored["recorded_by"] = bc.RECORDED_BY
    original = deepcopy(stored)
    fresh = {**deepcopy(stored), "recorded_by": bc.RECORDED_BY}
    assert_measurement_matches(stored, fresh, "synthetic report",
                               bc.RECORDED_BY if backfilled else None)
    assert stored == original


@pytest.mark.parametrize("origin", [None, "", "unknown", "api_runner.execute", PROVENANCE_RECORD_ORIGIN])
@pytest.mark.parametrize("side", ["stored", "fresh"])
def test_unknown_report_origins_are_rejected(origin, side):
    stored = {"checked": True}
    fresh = {"checked": True, "recorded_by": bc.RECORDED_BY}
    (stored if side == "stored" else fresh)["recorded_by"] = origin
    with pytest.raises(AssertionError):
        assert_measurement_matches(stored, fresh, "synthetic report", None)


@pytest.mark.parametrize("expected_origin", [None, bc.RECORDED_BY])
def test_swapping_native_and_historical_origins_is_rejected(expected_origin):
    # This also exercises deletion of a historical marker. Both blocks have
    # exactly the same measurements; only the recorded origin changes.
    stored = {"checked": True, "claims_checked": 25, "findings": []}
    if expected_origin is None:
        stored["recorded_by"] = bc.RECORDED_BY
    fresh = {**stored, "recorded_by": bc.RECORDED_BY}
    with pytest.raises(AssertionError):
        assert_measurement_matches(stored, fresh, "synthetic report", expected_origin)


@pytest.mark.parametrize("changed", [
    {"claims_checked": 26},
    {"findings": [{"kind": "false_schema_claim"}]},
    {"artifacts": {"phase1_snapshot": {"sha256": "b" * 64}}},
    {"schema": {"core_sha256": "b" * 64}},
    {"instrument": "different instrument"},
    {"unexpected": "field"},
])
def test_authorship_handling_does_not_hide_measurement_or_pin_changes(changed):
    stored = {"checked": True, "claims_checked": 25, "findings": [],
              "artifacts": {"phase1_snapshot": {"sha256": "a" * 64}},
              "schema": {"core_sha256": "a" * 64},
              "instrument": "registered instrument"}
    fresh = {**deepcopy(stored), "recorded_by": bc.RECORDED_BY, **changed}
    with pytest.raises(AssertionError):
        assert_measurement_matches(stored, fresh, "synthetic report", None)


@pytest.mark.parametrize("stored_pair,fresh_pair,ok", [
    ("prior", "newest", True),      # a block checked before the 3.0.0 boundary
    ("newest", "newest", True),     # a block checked after it
    ("prior", "prior", False),      # a recompute that is not under the newest release
    ("other", "newest", False),     # a block attesting no registered release
    ("newest", "other", False),     # a recompute under an unregistered schema
])
def test_a_registered_schema_release_is_not_a_measurement_change(stored_pair, fresh_pair, ok):
    """#1874: the blocks attest the schema hashes they were checked under and
    are never rewritten; the release history says which pairs are releases."""
    pairs = {"prior": {"full_sha256": "a" * 64, "core_sha256": "b" * 64},
             "newest": {"full_sha256": "c" * 64, "core_sha256": "d" * 64},
             "other": {"full_sha256": "e" * 64, "core_sha256": "f" * 64}}
    schemas = [pairs["prior"], pairs["newest"]]
    stored = {"checked": True, "claims_checked": 25, "findings": [], "schema": pairs[stored_pair]}
    fresh = {**deepcopy(stored), "schema": pairs[fresh_pair], "recorded_by": bc.RECORDED_BY}
    if ok:
        assert_measurement_matches(stored, fresh, "synthetic report", None, schemas=schemas)
    else:
        with pytest.raises(AssertionError):
            assert_measurement_matches(stored, fresh, "synthetic report", None, schemas=schemas)
    # A measurement change is still a failure under the registry comparison.
    with pytest.raises(AssertionError):
        assert_measurement_matches(stored, {**fresh, "claims_checked": 26}, "synthetic report", None,
                                   schemas=schemas)


def test_the_release_history_ends_at_the_schema_on_disk():
    from data_sheets_schema.provenance import (CORE_SCHEMA, CORE_SOURCE_SCHEMA, FULL_SCHEMA,
                                               declared_schema_version)
    pairs = registered_schema_pairs()
    assert len(pairs) >= 2
    assert pairs[-1] == {"full_sha256": bc._schema_sha(FULL_SCHEMA),
                         "core_sha256": bc._schema_sha(CORE_SCHEMA)}
    assert len({json.dumps(p, sort_keys=True) for p in pairs}) == len(pairs)
    # #1890: a moved schema re-registered under the same label is the #1874
    # drift with a registry entry blessing it. Labels are unique, strictly
    # increasing, and the newest is what both entry points declare.
    releases = yaml.safe_load(RELEASE_HISTORY.read_text(encoding="utf-8"))["releases"]
    versions = [str(r["version"]) for r in releases]
    keys = [tuple(int(x) for x in v.split(".")) for v in versions]
    assert keys == sorted(set(keys)), versions
    assert versions[-1] == declared_schema_version() == declared_schema_version(CORE_SOURCE_SCHEMA)


@pytest.mark.parametrize("side", ["stored", "fresh"])
def test_a_schema_block_present_on_one_side_only_is_a_mismatch(side):
    """#1895: the registry comparison never reaches the lookup when one side
    lacks the block; it fails as any other missing key would."""
    schemas = [{"full_sha256": "a" * 64, "core_sha256": "b" * 64}]
    stored = {"checked": True, "claims_checked": 25, "findings": []}
    fresh = {**stored, "recorded_by": bc.RECORDED_BY}
    (stored if side == "stored" else fresh)["schema"] = schemas[0]
    with pytest.raises(AssertionError):
        assert_measurement_matches(stored, fresh, "synthetic report", None, schemas=schemas)


@pytest.mark.corpus
def test_all_report_measurements_reproduce_with_the_registered_aggregate():
    declared, ranges = rc.declared_slots(), rc.declared_ranges()
    schemas = registered_schema_pairs()
    # #1363: do not infer an origin from a block whose origin is being checked.
    # Null means the marker was absent in the registered original-run block;
    # it never means a null-valued recorded_by field is allowed.
    manifest = json.loads(Path("tests/data/report_claims_origins.json").read_text())
    origins = manifest["origins"]
    v8_origins = manifest["v8_origins"]
    sentinel = set(manifest.get("v8_no_removals_sentinel", []))
    assert sentinel <= {p for p, o in v8_origins.items() if o == PROVENANCE_RECORD_ORIGIN}
    blocks = []
    v8_blocks = []
    recorded_v8_blocks = []
    seen = set()
    v8_seen = set()
    for path in sorted(Path("data/d4d_concatenated").rglob("*_provenance.yaml")):
        record = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        stored = record.get("report_claims") or {}
        if not stored.get("checked"):
            continue
        if v8_origins.get(str(path)) == PROVENANCE_RECORD_ORIGIN:
            # 2026-11-22 extension: an agentic run whose v8 block
            # `d4d provenance record` computed inline, under the run's
            # recorded schema (#4062). Replayed exactly as that command
            # computes it (`bc.compute` defaults: v8, recorded policy, the
            # run's own declared slots and ranges), not as a legacy replay.
            # 2026-12-17: a listed block was computed with the #684 sentinel
            # recognizer; `bc.compute` replays it so because the block
            # carries the key, and the replay must reproduce the label too.
            assert ("no_removals_sentinel" in stored) == (str(path) in sentinel), str(path)
            assert stored["instrument"] == (V8_SENTINEL_INSTRUMENT if str(path) in sentinel
                                            else rc.REPORT_CLAIMS_INSTRUMENT)
            fresh = bc.compute(path, only={"report_claims"}, report_claims_version=8,
                               schema_policy="recorded")["report_claims"]
            assert_recorded_schema_replay_matches(stored, fresh, str(path), schemas=schemas,
                                                  origin=recorded_origin(record))
            recorded_v8_blocks.append(fresh)
            v8_seen.add(str(path))
            continue
        if str(path) in v8_origins:
            assert stored["instrument"] == rc.REPORT_CLAIMS_INSTRUMENT
            fresh = bc.compute(path, only={"report_claims"}, declared=declared, ranges=ranges,
                               report_claims_version=8, schema_policy="legacy_current")["report_claims"]
            assert_measurement_matches(stored, fresh, str(path), v8_origins[str(path)], schemas=schemas)
            v8_blocks.append(fresh)
            v8_seen.add(str(path))
            continue
        assert str(path) in origins, f"unregistered checked report: {path}"
        # These are frozen v7 measurements, not a request to replace them
        # with the current v8 reading (#1808). Keep every field comparable.
        assert stored["instrument"] == rc.REPORT_CLAIMS_INSTRUMENT_V7
        fresh = bc.compute(path, only={"report_claims"}, declared=declared, ranges=ranges,
                           report_claims_version=7, schema_policy="legacy_current")["report_claims"]
        # #1874: a schema release moves the hashes every checked block attests;
        # the blocks stay as written and the release history says which pairs
        # a block may attest. Every measurement must still reproduce exactly.
        assert_measurement_matches(stored, fresh, str(path), origins[str(path)], schemas=schemas)
        blocks.append(fresh)
        seen.add(str(path))
    assert seen == set(origins), "registered report measurements are missing or unchecked"
    assert v8_seen == set(v8_origins), "registered v8 report measurements are missing or unchecked"
    # #1361: the September 12 v9 canary adds one original-run block to the
    # historical 277 backfilled blocks, with 25 claims, one prose-retention
    # claim and one checked snapshot. The historical measurements and all
    # findings remain unchanged; no provenance file is rewritten.
    assert len(blocks) == 278
    assert Counter(f["kind"] for b in blocks for f in b["findings"]) == {
        "removal_not_performed": 41, "false_schema_claim": 23,
        "change_not_shown": 6, "retention_not_shown": 10, "removal_not_recorded": 3,
    }
    assert sum(b["claims_checked"] for b in blocks) == 1058
    assert sum(b["prose_retention_claims"] for b in blocks) == 165
    assert sum(b.get("removals_unrecorded_count") or 0 for b in blocks) == 41
    assert sum(b["snapshot_checked"] for b in blocks) == 87
    # Both October 2026 v10 CHORUS canaries (2026-10-20a and 2026-10-22a) are
    # archived to data/ATTIC/d4d_concatenated_archived/ as evidence-only under
    # Owner Decisions D-F and D40 (#5138, #5115, #5142): 0 live v8 records remain.
    assert len(v8_blocks) == 0
    assert Counter(f["kind"] for b in v8_blocks for f in b["findings"]) == {}
    assert sum(b["claims_checked"] for b in v8_blocks) == 0
    assert sum(b["prose_retention_claims"] for b in v8_blocks) == 0
    assert sum(b.get("removals_unrecorded_count") or 0 for b in v8_blocks) == 0
    assert sum(b["snapshot_checked"] for b in v8_blocks) == 0
    # 2026-11-22: the 16 agentic generic-v9 records (the AI_READI canary and
    # 2026-11-22b reps 1-3 of five projects) carry v8 blocks recorded by
    # `d4d provenance record`: no findings, 9 claims, 4 prose-retention
    # claims, no unrecorded removals and no checked phase-1 snapshot (the
    # agentic path writes none). Kept apart from the 278 and the legacy v8 set.
    # 2026-11-25: the 15 release-runtime generic-v9 records of series
    # 2026-11-25c (reps 1-3 of five projects) add 15 such blocks: no findings,
    # 9 claims, 2 prose-retention claims (16 -> 31, 9 -> 18, 4 -> 6).
    # 2026-12-17: the 3 release-runtime generic-v9 VOICE_PEDIATRIC records of
    # series 2026-12-16q (reps 1-3) add 3 such blocks: no findings, 15 claims,
    # no prose-retention claims (31 -> 34, 18 -> 33, 6 unchanged).
    # 2026-12-25: the 6 release-runtime generic-v9 records of series
    # 2026-12-22b (AI_READI and VOICE, reps 1-3) add 6 such blocks: no
    # findings, 23 claims, 3 prose-retention claims (34 -> 40, 33 -> 56, 6 -> 9).
    # 2026-12-26: the 4 release-runtime generic-v9 records of series
    # 2026-12-24a (CHORUS, runs 1-4) add 4 such blocks: no findings, 6 claims,
    # no prose-retention claims (40 -> 44, 56 -> 62, 9 unchanged).
    # 2026-12-29: the 3 release-runtime generic-v9 records of series
    # 2026-12-29a (CM4AI, runs 1-3) add 3 such blocks: no findings, 7 claims,
    # 1 prose-retention claim (44 -> 47, 62 -> 69, 9 -> 10).
    assert len(recorded_v8_blocks) == 47
    assert Counter(f["kind"] for b in recorded_v8_blocks for f in b["findings"]) == {}
    assert sum(b["claims_checked"] for b in recorded_v8_blocks) == 69
    assert sum(b["prose_retention_claims"] for b in recorded_v8_blocks) == 10
    assert sum(b.get("removals_unrecorded_count") or 0 for b in recorded_v8_blocks) == 0
    assert sum(b["snapshot_checked"] for b in recorded_v8_blocks) == 0
