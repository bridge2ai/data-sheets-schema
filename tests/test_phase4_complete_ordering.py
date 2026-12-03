"""Regression test for #6535: Phase 4 must stamp --phase4-complete only after checks pass.

Note: `.claude/commands/d4d-full-core-v2.md` is pin-locked for the v2/v10 track and is
intentionally left untouched here.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_phase4_complete_is_deferred_until_after_checks_and_repair() -> None:
    text = (ROOT / ".claude/commands/d4d-full-core.md").read_text(encoding="utf-8")
    p4_start = text.index("## Phase 4 - Re-derivation, checks, report, repair")
    prov_start = text.index("## Provenance record (required, per project)", p4_start)
    p4 = text[p4_start:prov_start]

    step1_idx = p4.index("1. **Re-derive the core from the corrected full record**")
    step5_idx = p4.index("5. **Repair, then re-report")
    step6_idx = p4.index("6. **Stamp Phase 4 completion on the core header.**")

    step1_body = p4[step1_idx:step5_idx]
    step6_body = p4[step6_idx:]

    assert "**without** `--phase4-complete` yet" in step1_body
    assert "now with `--phase4-complete`" not in step1_body
    assert "**with `--phase4-complete`**" in step6_body
    assert "Only after steps 1–5 have" in step6_body
