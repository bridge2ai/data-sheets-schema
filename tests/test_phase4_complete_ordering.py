"""Regression tests for #6535 and #6537: Phase 4 `--phase4-complete` ordering and alignment.

Verifies that:
- Phases 1-3 and Phase 4 Steps 1-2 do not instruct running `--phase4-complete`;
- Phase 4 Step 3 stamps `--phase4-complete` (writing `# Phase 4 reconciliation: completed`)
  only after Steps 1-3 checks pass and *before* Step 4 reporting / native `draft` / `final_evidence`;
- Phase 4 Step 5 re-stamps only after full-record repairs (never for report-only fixes);
- The `--phase` mapping covers the stamp under `reconcile` with no invented phase name;
- `.claude/agents/d4d-provenance-guard.md` Phase 4 allowlist names both plain and stamped forms;
- Pin-locked `.claude/commands/d4d-full-core-v2.md` stays at its canonical hash.
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent


def _plain(text: str) -> str:
    """Normalize Markdown emphasis and whitespace so prose reflows do not break assertions."""
    return re.sub(r"\s+", " ", text.replace("**", "").replace("*", "")).strip()


def test_phase4_complete_ordering_and_step_alignment() -> None:
    text = (ROOT / ".claude/commands/d4d-full-core.md").read_text(encoding="utf-8")
    p4_start = text.index("## Phase 4 - Re-derivation, checks, report, repair")
    prov_start = text.index("## Provenance record (required, per project)", p4_start)

    pre_p4 = text[:p4_start]
    assert "--phase4-complete" not in pre_p4, "Phases 1-3 must never instruct --phase4-complete"

    p4 = text[p4_start:prov_start]
    step1_idx = p4.index("\n1. ")
    step2_idx = p4.index("\n2. ", step1_idx + 1)
    step3_idx = p4.index("\n3. ", step2_idx + 1)
    step4_idx = p4.index("\n4. ", step3_idx + 1)
    step5_idx = p4.index("\n5. ", step4_idx + 1)
    assert step1_idx < step2_idx < step3_idx < step4_idx < step5_idx

    s1 = _plain(p4[step1_idx:step2_idx])
    s2 = _plain(p4[step2_idx:step3_idx])
    s3 = _plain(p4[step3_idx:step4_idx])
    s4 = _plain(p4[step4_idx:step5_idx])
    s5 = _plain(p4[step5_idx:])

    # Step 1: plain re-derivation only, no premature completion stamp
    assert "without `--phase4-complete`" in s1
    assert "now with `--phase4-complete`" not in s1
    # Step 2: checks only
    assert "--phase4-complete" not in s2
    # Step 3: stamp after Steps 1-3 pass, before reporting / native draft & final_evidence
    assert "with `--phase4-complete`" in s3
    assert "# Phase 4 reconciliation: completed" in s3
    assert "schema and term validation" in s3
    assert "before writing" in s3
    assert "draft" in s3 and "final_evidence" in s3
    # Step 4: report writes after core is stamped (no post-report stamp instruction)
    assert "--phase4-complete" not in s4
    # Step 5: full-record repair re-stamps at end of Step 3; report-only fix does not rewrite core
    assert "--phase4-complete" in s5
    assert "report-only" in s5 and "without rewriting the core" in s5

    # Provenance --phase mapping covers the stamp under `reconcile` (no separate --phase entry)
    prov_sec = _plain(text[prov_start:])
    assert "closing `--phase4-complete` header stamp" in prov_sec
    assert "separate `--phase` entry" in prov_sec


def test_provenance_guard_allows_plain_and_stamped_derive_core() -> None:
    guard = (ROOT / ".claude/agents/d4d-provenance-guard.md").read_text(encoding="utf-8")
    p4_start = guard.index("### Phase 4:")
    p4_end = guard.index("## Runtime-Specific Controls", p4_start)
    p4_guard = _plain(guard[p4_start:p4_end])

    assert "`d4d derive core`" in p4_guard
    assert "`d4d derive core --phase4-complete`" in p4_guard


def test_pinned_v2_playbook_remains_at_canonical_hash() -> None:
    registry = yaml.safe_load(
        (ROOT / "src/download/prompts/canonical_hashes.yaml").read_text(encoding="utf-8")
    )
    v2_rel = ".claude/commands/d4d-full-core-v2.md"
    expected = registry["files"][v2_rel]["sha256"]
    actual = hashlib.sha256((ROOT / v2_rel).read_bytes()).hexdigest()
    assert actual == expected
