"""Controls for the chained PR6510 D128 successor helper (2026-12-02).

Invented small arrays only; never D128 source evidence. The helper's stop rule
is the lead's line-only rule of 2026-11-24 (STATUS 20:59:12Z), applied to PR 6510
with no exception row: against the predecessor's approved arrays only line-only
relocations pass. Derived from tests/test_native_d128_pr6325_successor.py.
"""
from copy import deepcopy

import pytest

from scripts.adhoc import compare_pr6510_d128_successor_20261202 as helper

SENT = "INSTRUCTIONS (sent in a request at src/x.py:{})"


def _arrays():
    hit = dict(path="src/x.py", line=10, match="token", snippet="text", category="c", pattern="p", context="string_literal")
    second = dict(hit, line=20, snippet="other")
    violation = dict(path="notes/y.py", line=3, match="NAME", snippet="v", category="gc_project", pattern="q", context="code_table")
    dependency = dict(path="tests/test_z.py", line=7, match="NAME", snippet="assert", category="gc_project", context="test_assertion")
    before = dict(hits=[hit, second], violations=[violation], test_dependencies=[dependency])
    after = deepcopy(before)
    after["hits"][0]["line"] = 12
    after["hits"][1]["line"] = 22
    after["test_dependencies"][0]["line"] = 9
    return before, after


def _delta(before, after):
    return {name: {key: value for key, value in ledger.items() if key not in ("positional_differences", "exact_arrays_equal")}
            for name, ledger in helper.compare("toy", before, after)["arrays"].items()}


def test_line_only_moves_pass():
    before, after = _arrays()
    delta = _delta(before, after)
    assert [len(delta["hits"][kind]) for kind in ("relocations", "changed_fields")] == [2, 0]
    assert len(delta["test_dependencies"]["relocations"]) == 1
    assert all(row["differing_fields"] == ["line"] for row in delta["hits"]["relocations"])
    helper.require_stop_rule(delta)


@pytest.mark.parametrize("change", ["added_hit", "removed_hit", "snippet", "moved_description", "other_field",
                                    "violation_line", "dependency_text"])
def test_anything_else_stops_with_no_proposal(change):
    before, after = _arrays()
    if change == "added_hit": after["hits"].append(dict(after["hits"][0], line=99, snippet="new text"))
    elif change == "removed_hit": after["hits"].pop(0)
    elif change == "snippet": after["hits"][0]["snippet"] = "edited"
    elif change == "moved_description":
        # the one kind of row the PR6325 assignment excepted; this assignment has no exception
        before["hits"][1]["model_text_function"] = SENT.format(300)
        after["hits"][1]["model_text_function"] = SENT.format(302)
    elif change == "other_field": after["hits"][0]["role"] = "another role"
    elif change == "violation_line": after["violations"][0]["line"] = 4
    else: after["test_dependencies"][0]["snippet"] = "assert other"
    with pytest.raises(ValueError):
        helper.require_stop_rule(_delta(before, after))


def test_a_changed_field_is_named_as_the_reason():
    before, after = _arrays()
    before["hits"][1]["model_text_function"] = SENT.format(300)
    after["hits"][1]["model_text_function"] = SENT.format(302)
    delta = _delta(before, after)
    assert delta["hits"]["changed_fields"][0]["differing_fields"] == ["line", "model_text_function"]
    with pytest.raises(ValueError, match="a changed field other than a line"):
        helper.require_stop_rule(delta)


def test_the_helper_pins_the_unchanged_pr6325_successor_and_its_own_assignment():
    import hashlib
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    assert hashlib.sha256((root / helper.PREDECESSOR_FIXTURE).read_bytes()).hexdigest() == helper.PREDECESSOR_SHA
    from tests import test_native_d128_scanner_comparison as gate
    assert gate.PR6325_SUCCESSOR_SHA256 == helper.PREDECESSOR_SHA
    assert helper.PREDECESSOR_KIND == "pr6325_d128_reviewed_successor"
    assert helper.ASSIGNMENT.startswith("PR6510 lead assignment 2026-12-02: line-only relocations")
    assert helper.ASSIGNMENT.endswith("historical D128 decision and the two earlier successors unchanged")


# Nothing a ledger declares is taken on trust (review 2 of the PR6325 helper, D1 to D3).

def _honest():
    before, after = _arrays()
    return before, after, _delta(before, after)


def test_a_delta_that_declares_nothing_does_not_pass():
    """D1: right counts and hashes with empty lists accounted no occurrence."""
    _, _, delta = _honest()
    for ledger in delta.values():
        ledger.update(exact_matches=[], relocations=[], changed_fields=[])
    with pytest.raises(ValueError, match="occurrence accounting"):
        helper.require_stop_rule(delta)


@pytest.mark.parametrize("forgery", ["duplicate_index", "missing_index", "index_out_of_range"])
def test_every_occurrence_is_accounted_exactly_once(forgery):
    before, after = _arrays()
    before["hits"].append(dict(before["hits"][0], line=50, snippet="plain"))
    after["hits"].append(deepcopy(before["hits"][2]))
    delta = _delta(before, after)
    assert delta["hits"]["exact_matches"] == [[2, 2]]
    helper.require_stop_rule(delta)
    if forgery == "duplicate_index": delta["hits"]["exact_matches"].append([2, 2])
    elif forgery == "missing_index": delta["hits"]["exact_matches"] = []
    else: delta["hits"]["exact_matches"] = [[3, 3]]
    with pytest.raises(ValueError, match="occurrence accounting"):
        helper.require_stop_rule(delta)


def test_declared_differing_fields_are_recomputed_from_the_row_objects():
    """D2: a content change declared as a line-only move."""
    _, _, delta = _honest()
    row = delta["hits"]["relocations"][0]
    row["after"]["snippet"] = "edited"
    assert row["differing_fields"] == ["line"]
    with pytest.raises(ValueError, match="declares other fields"):
        helper.require_stop_rule(delta)


def test_a_pure_reorder_stops():
    """D3: the same objects in another order are not line-only relocations."""
    before, _ = _arrays()
    before["hits"].append(dict(before["hits"][0], line=50, snippet="plain"))
    after = deepcopy(before)
    after["hits"][0], after["hits"][2] = after["hits"][2], after["hits"][0]
    with pytest.raises(ValueError, match="changed position"):
        helper.require_stop_rule(_delta(before, after))


def test_a_cross_index_row_stops():
    """Two relocations that swap their after indexes, accounting otherwise consistent."""
    _, _, delta = _honest()
    first, second = delta["hits"]["relocations"]
    assert (first["before_index"], second["before_index"]) == (0, 1)
    first["after_index"], second["after_index"] = 1, 0     # both sides still a permutation of 0..1
    with pytest.raises(ValueError, match="changed position"):
        helper.require_stop_rule(delta)


@pytest.mark.parametrize("fields", [["line", "snippet"], []])
def test_a_relocation_must_differ_in_line_alone(fields):
    """A relocation row whose recomputed differing fields, declared honestly, are not exactly ['line']."""
    _, _, delta = _honest()
    row = delta["hits"]["relocations"][0]
    if fields:
        row["after"]["snippet"] = "edited"
    else:
        row["after"] = deepcopy(row["before"])
    row["differing_fields"] = helper.fields(row["before"], row["after"])
    assert row["differing_fields"] == fields
    with pytest.raises(ValueError, match="non-coordinate relocation"):
        helper.require_stop_rule(delta)


def _chain():
    """A toy baseline, the arrays a toy PR6325 successor approved, and a candidate."""
    middle, after = _arrays()
    baseline = deepcopy(middle)
    baseline["hits"][0]["line"] = 8                      # a relocation the earlier successor approved
    baseline["hits"].pop(1)                              # and a hit it approved as added
    predecessor = dict(kind=helper.PREDECESSOR_KIND, arrays=_delta(baseline, middle))
    return baseline, middle, after, predecessor


def test_the_predecessor_arrays_are_rebuilt_from_the_baseline_and_its_ledger():
    baseline, middle, _, predecessor = _chain()
    assert [len(predecessor["arrays"]["hits"][kind]) for kind in ("relocations", "added")] == [1, 1]
    assert helper.same(helper.predecessor_arrays(predecessor, baseline), middle)
    other = deepcopy(baseline)
    other["hits"][0]["snippet"] = "not the baseline"
    with pytest.raises(ValueError, match="starts from"):
        helper.predecessor_arrays(predecessor, other)
    forged = deepcopy(predecessor)
    forged["arrays"]["hits"]["added"][0]["after"]["snippet"] = "edited"
    with pytest.raises(ValueError, match="cannot be rebuilt"):
        helper.predecessor_arrays(forged, baseline)
    with pytest.raises(ValueError, match="not the PR6325 successor"):
        helper.predecessor_arrays(dict(predecessor, kind="pr6302_d128_reviewed_successor"), baseline)


def test_the_chained_delta_is_bound_to_the_scanned_arrays():
    baseline, middle, after, predecessor = _chain()
    value = dict(predecessor=dict(delta=_delta(middle, after)))
    helper.require_delta_on_arrays(value, predecessor, baseline, after)
    # The candidate's content changes with the count kept, and the delta is the honest one
    # of other arrays or declares an in-place exact match.
    changed = deepcopy(after)
    changed["hits"][0]["snippet"] = "edited"
    with pytest.raises(ValueError):
        helper.require_delta_on_arrays(value, predecessor, baseline, changed)
    declared = deepcopy(value)
    ledger = declared["predecessor"]["delta"]["hits"]
    ledger.update(exact_matches=[[0, 0], [1, 1]], relocations=[], changed_fields=[],
                  after_sha256=helper.sha(helper.encoded(changed["hits"])))
    helper.require_stop_rule(declared["predecessor"]["delta"])   # self-consistent as declared
    with pytest.raises(ValueError, match="exact occurrence changed"):
        helper.require_delta_on_arrays(declared, predecessor, baseline, changed)
    with pytest.raises(ValueError):
        helper.require_delta_on_arrays(dict(predecessor=dict()), predecessor, baseline, after)
