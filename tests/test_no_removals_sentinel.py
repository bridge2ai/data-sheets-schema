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


def test_backfill_checks_default_and_live_provenance_opt_in(monkeypatch, tmp_path) -> None:
    import inspect
    from data_sheets_schema import backfill_checks as bc
    from data_sheets_schema.cli import provenance as cli_prov

    sig = inspect.signature(bc.compute)
    assert sig.parameters["recognize_no_removals_sentinel"].default is False

    seen: dict[str, object] = {}

    def fake_compute(path, *, origin_prior=None, recognize_no_removals_sentinel=False):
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

    # Explicit required closing `runs validate` right under Provenance record heading
    prov_head = fc.index("## Provenance record (required, per project)")
    prov_snippet = fc[prov_head : prov_head + 900]
    assert "runs validate" in prov_snippet
    assert "validation:" in prov_snippet
    assert "runs check --strict" in prov_snippet
