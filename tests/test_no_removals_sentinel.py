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
    assert out["instrument"].startswith("v8+no-removals-sentinel")


def test_sentinel_allows_retention_dispositions_and_prose_retentions_without_false_positive() -> None:
    """Issue #6540 P0-1: non-removal claims must not contradict `No slots were removed.`"""
    md_disp = (
        "## Dispositions\n\n"
        "| Slot | Record | Disposition | Reason |\n|---|---|---|---|\n"
        "| `notes` | both | retained | supported |\n\n"
        "## Claims\n\nNo slots were removed.\n"
    )
    out_disp = rc.check_report(
        md_disp, {"notes": "x"}, {"notes": "x"}, DECLARED, recognize_no_removals_sentinel=True
    )
    assert out_disp["no_removals_sentinel"] is True
    assert out_disp["claims_checked"] == 2
    assert out_disp["findings"] == []

    md_prose = (
        "## Phase 3\n\nThe note remains in `notes` after source review.\n\n"
        "## Claims\n\nNo slots were removed.\n"
    )
    out_prose = rc.check_report(
        md_prose, {"notes": "x"}, {"notes": "x"}, DECLARED, recognize_no_removals_sentinel=True
    )
    assert out_prose["no_removals_sentinel"] is True
    assert out_prose["prose_retention_claims"] == 1
    assert out_prose["claims_checked"] == 2
    assert out_prose["findings"] == []


def test_sentinel_markdown_edge_cases_fences_and_subheadings() -> None:
    """Issue #6540 P2-1: mixed fences, inline backticks, and `###` subheadings."""
    md_other = "## Summary\n\nNo slots were removed.\n\n## Claims\n\nNothing listed.\n"
    md_fence = "## Claims\n\n```text\nNo slots were removed.\n```\n"
    md_mixed_fence = "## Claims\n\n```markdown\n~~~\nNo slots were removed.\n```\n"
    md_inline_backticks = "## Claims\n\n```No slots were removed.```\nNo slots were removed.\n"
    md_subheading = "## Claims\n\n### Full record\n\nNo slots were removed.\n\n## Semantic review\n"
    assert rc.has_no_removals_sentinel(md_other) is False
    assert rc.has_no_removals_sentinel(md_fence) is False
    assert rc.has_no_removals_sentinel(md_mixed_fence) is False
    assert rc.has_no_removals_sentinel(md_inline_backticks) is True
    assert rc.has_no_removals_sentinel(md_subheading) is True


def test_sentinel_contradicting_removal_row_or_snapshot_or_casual_prose_flags_finding() -> None:
    """Issue #6540 P1-2: detect removal rows, unnamed removals, and casual-prose snapshot drops."""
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

    md_unnamed = (
        "## Claims\n\n"
        "| Slot | Action | Reason |\n|---|---|---|\n"
        "| unbackticked | Removed | unsupported |\n\n"
        "No slots were removed.\n"
    )
    out_unnamed = rc.check_report(
        md_unnamed, {}, {}, DECLARED, recognize_no_removals_sentinel=True
    )
    assert any(f["kind"] == "false_no_removals_claim" for f in out_unnamed["findings"])

    md_snap = (
        "## Phase 3 Summary\n\nDuring review we removed `keywords` from the full record.\n\n"
        "## Claims\n\nNo slots were removed.\n"
    )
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


def test_sentinel_refuses_historical_v7_instrument() -> None:
    """Issue #6540 P1-3: never stamp v7 instrument on sentinel-expanded check."""
    import pytest

    with pytest.raises(ValueError, match="instrument_version >= 8"):
        rc.check_report(
            "## Claims\n\nNo slots were removed.\n",
            {"notes": "x"},
            {"notes": "x"},
            DECLARED,
            instrument_version=7,
            recognize_no_removals_sentinel=True,
        )


def test_backfill_checks_default_and_live_provenance_opt_in(monkeypatch, tmp_path) -> None:
    import inspect
    from data_sheets_schema import backfill_checks as bc
    from data_sheets_schema.cli import provenance as cli_prov

    sig = inspect.signature(bc.compute)
    assert sig.parameters["recognize_no_removals_sentinel"].default is None

    seen: dict[str, object] = {}

    def fake_compute(path, *, origin_prior=None, recognize_no_removals_sentinel=None):
        seen["path"] = path
        seen["recognize_no_removals_sentinel"] = recognize_no_removals_sentinel
        return {"report_claims": {"checked": True, "claims_checked": 1, "findings": []}}

    monkeypatch.setattr(bc, "compute", fake_compute)
    monkeypatch.setattr(bc, "apply", lambda path, blocks, overwrite=True: None)
    monkeypatch.setattr(bc, "summarise", lambda blocks: "ok")
    cli_prov._inline_checks(tmp_path / "dummy_provenance.yaml")
    assert seen["recognize_no_removals_sentinel"] is True


def test_phase21_playbook_guardrails_and_closing_sequence() -> None:
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent
    fc = (root / ".claude/commands/d4d-full-core.md").read_text(encoding="utf-8")
    ag = (root / ".claude/commands/d4d-agent.md").read_text(encoding="utf-8")

    # Domain-general guardrails in both playbooks
    for text in (fc, ag):
        assert "distribution_formats" in text and "route-only" in text
        assert "existing_uses" in text and "future-tense" in text
        assert "raw_data_sources" in text and "atomic" in text
        assert "file_collections" in text and "media_type" in text

    # Closing runs validate sequence: root --manifest placement, scoped runs check,
    # and explicit carve-out for renderers 16-23 / native-shared controllers (#6540 P0-2)
    prov_head = fc.index("## Provenance record (required, per project)")
    prov_snippet = fc[prov_head : prov_head + 1300]
    assert "[--manifest {MANIFEST}] runs validate --method {METHOD} --project {PROJECT} --label {VERSION}" in prov_snippet
    assert "[--manifest {MANIFEST}] runs check --strict --method {METHOD} --project {PROJECT} --label {VERSION}" in prov_snippet
    assert "renderers 16" in prov_snippet and "native-shared" in prov_snippet
    assert "validation:" in prov_snippet
