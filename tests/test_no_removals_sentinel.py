"""Tests for #684 `No slots were removed.` sentinel in `report_claims`."""
from __future__ import annotations

from data_sheets_schema import report_claims as rc

DECLARED = {
    "Dataset": {"notes", "keywords", "subpopulations"},
    "CoreDataset": {"notes", "keywords", "subpopulations"},
}


def test_default_check_report_preserves_historical_behavior() -> None:
    md = "## Claims\n\nNo slots were removed.\n"
    out = rc.check_report(md, {"notes": "x"}, {"notes": "x"}, DECLARED)
    assert out["claims_checked"] == 0
    assert "no_removals_sentinel" not in out
    assert out["findings"] == []


def test_opt_in_sentinel_measures_clean_no_removal_declaration() -> None:
    md = "## Claims\n\nNo slots were removed.\n\n## Semantic review\n\n- ok\n"
    assert rc.has_no_removals_sentinel(md) is True
    out = rc.check_report(
        md, {"notes": "x"}, {"notes": "x"}, DECLARED, recognize_no_removals_sentinel=True
    )
    assert out["no_removals_sentinel"] is True
    assert out["claims_checked"] == 1
    assert out["findings"] == []


def test_sentinel_ignored_outside_claims_or_inside_code_fence() -> None:
    md_other = "## Summary\n\nNo slots were removed.\n\n## Claims\n\nNothing listed.\n"
    md_fence = "## Claims\n\n```text\nNo slots were removed.\n```\n"
    assert rc.has_no_removals_sentinel(md_other) is False
    assert rc.has_no_removals_sentinel(md_fence) is False


def test_sentinel_contradicting_removal_row_or_snapshot_flags_finding() -> None:
    md_both = (
        "## Claims\n\n"
        "| Slot | Action | Reason |\n|---|---|---|\n"
        "| `notes` | Removed | unsupported |\n\n"
        "No slots were removed.\n"
    )
    out_both = rc.check_report(
        md_both, {}, {}, DECLARED, recognize_no_removals_sentinel=True
    )
    assert any(f["kind"] == "false_no_removals_claim" for f in out_both["findings"])

    md_snap = "## Claims\n\nNo slots were removed.\n"
    out_snap = rc.check_report(
        md_snap,
        {"notes": "kept"},
        {"notes": "kept"},
        DECLARED,
        snapshot={"notes": "kept", "keywords": ["a"]},
        recognize_no_removals_sentinel=True,
    )
    assert any(
        f["kind"] == "false_no_removals_claim" and f["slot"] == "keywords"
        for f in out_snap["findings"]
    )
