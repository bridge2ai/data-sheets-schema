# Phase 2.1 `claudecode_release` Canary Report — CHORUS & CM4AI (`2026-12-02p2b`, Diagnostic Split Only)

**Date:** 2026-12-02  
**Branch / Commit under test:** Isolated launch checkout `687893085` (`35edf2e38` + Phase 2.1 polish `c16633c37` on `feat/phase2-claudecode-release-recall-20261202`, zero benchmark/diagnostic-report files on disk; PR #6536 already merged to `main`).  
**Benchmark Authority:** Frozen Phase 0 Recall/Placement/Precision Benchmark v1 (`d700f5928`, PR #6533) — **`--splits diagnostic` ONLY (`held_out_evaluated: false`, non-certifying)**.  
**Fixed Experimental Controls:** `claude-fable-5-2`, effort `high`, Claude Code `2.1.335` (`--setting-sources project --permission-mode auto`), `generic_v9` (`a14c87159888`), schema `3.2.1`, canonical CHORUS & CM4AI bundles.

---

## 1. Executive Conclusion

**Every single Phase 2.1 fix worked live on both projects.** Both CHORUS and CM4AI achieved **`GATES: PASS`**, **`100.0%` receiptable slot coverage (`133/133` and `511/511`)**, **`100.0%` negative-trap avoidance (`8/8` and `7/7`)**, **`0` disallowed-slot hits**, and **`0` permission denials** on Claude Code `2.1.335`:

1. **CHORUS (`2026-12-02p2b`):** Lifted auto-confirmed structured placement to a **new record `12/20` (`60.0%`)** (vs Arm 1 `7/20`, Arm 3 `8/20`, Phase 2 `11/20`, and beating every historical `claudecode_agent` / `claudecode_release` run) while eliminating all three Phase 2 traps (**`8/8` traps avoided**: no route-only `distribution_formats`, future-tense Cohort 2 training moved to `intended_uses`, and `Bedside monitors` + `Gateway/middleware` emitted as separate atomic `raw_data_sources` entries).
2. **CM4AI (`2026-12-02p2b`):** Fixed **both** Phase 2 operational gaps — stamped `validation:` via `d4d runs validate` (**`runs_check_exit: 0`, `GATES: PASS`**) and jumped receipt slot coverage from **`350/573` (`61.1%`) → `511/511` (`100.0%`, `477/477` verified snippets)** — while holding **`7/7` (`100%`) negative-trap avoidance**, **`20/25` (`80.0%`) auto recall (`24/25` manual, only `CM4AI-019` Depositor omitted)**, **`16/22` (`72.7%`) auto placement**, and **`5/5` nested-release items (`resources[1..4]`)**.
3. **Live `#684` provenance opt-in verified:** `d4d provenance record` wrote `report_claims: {checked: true, claims_checked: 1, no_removals_sentinel: true, findings: []}` directly into `CM4AI_provenance.yaml` (while `backfill_checks.compute` retains default `False` and `test_report_claims_corpus.py` passed `36/36`).

---

## 2. Progression Table — CHORUS (`--splits diagnostic` ONLY)

| Arm / Version | Gates | Slots | Leaves | Auto Recall (24) | RevSt | RevOth | Abs | Auto Place (20) | Traps (8) | Min | Cost ($) | Denials | Receipts |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Phase 1 Arm 1 (`v9` control, `p1a3`) | PASS | 28 | 132 | 15/24 (62.5%) | 3 | 1 | 4 | 7/20 (35.0%) | **8/8** | 20.2 | 9.29 | 0 | 115/115 (100%) |
| Phase 1 Arm 2 (`v8` prompt, `p1b`) | PASS | 25 | 113 | 10/24 (41.7%) | 4 | 6 | 4 | 5/20 (25.0%) | 6/8 | 19.8 | 9.28 | 0 | 90/90 (100%) |
| Phase 1 Arm 3 (`v9+digest`, `p1c`) | PASS | 30 | 204 | 13/24 (54.2%) | 3 | 5 | 2 | 8/20 (40.0%) | **8/8** | 21.8 | 9.86 | 0 | 120/120 (100%) |
| Phase 2 (`35edf2e38`, `p2a`) | PASS | 30 | 132 | 15/24 (62.5%) | 2 | 3 | 4 | 11/20 (55.0%) | 5/8 | 17.7 | 8.14 | 0 | 103/103 (100%) |
| **Phase 2.1 (`687893085`, `p2b`)** | **PASS** | **27** | **155** | **15/24 (62.5%)** | 1 | 5 | **3** | **12/20 (60.0%)** | **8/8 (100%)** | **18.5** | **10.21** | **0** | **133/133 (100%)** |
| *Hist: `v9_release_25c` (reps 1–3)* | — | 26–32 | 106–132 | 13–17/24 | 3–4 | 0–3 | 3 | 5–11/20 | 5–7/8 | — | — | — | — |
| *Hist: `v9_agentic_22b` (reps 1–3)* | — | 22–27 | 89–113 | 14–16/24 | 2–3 | 1–4 | 2–6 | 6–8/20 | 6–8/8 | — | — | — | — |
| *Hist: `v9_api_canary` (rep 1)* | — | 42 | 167 | 16/24 | 4 | 0 | 3 | 15/20 | 7/8 | — | — | — | — |
| *Hist: `v8_api` (reps 1–3)* | — | 51–54 | 254–295 | 18/24 | 3 | 0–1 | 0–2 | 15–17/20 | 4/8 | — | — | — | — |

### CHORUS Phase 2.1 Manual Verification Highlights
- **All 3 Phase 2 traps cleanly resolved:** `distribution_formats` omitted (no route-only `Cloud enclave`), `existing_uses` holds present-tense `"being used for training activities"` while future-tense Cohort 2 training moved to `intended_uses`, and `raw_data_sources` splits `Bedside monitors` and `Gateway/middleware` into separate entries.
- **Additional gains:** `CHORUS-016` (`instances` counts) promoted to auto-confirmed `present_structured`; `CHORUS-021` (community-facing ethics focus groups) recovered in `description`; `CHORUS-005` (`extension_mechanism`, machine `absent` because the Discussions/`chorus-developer` routes were omitted) holds `Chorus_SOP` + `chorus-mapping`; `CHORUS-020`/`023`/`024` all cleanly framed as plans in `updates` (`0` disallowed-slot hits); live `report_claims` recorded `claims_checked: 4, findings: []`.
- **Replicate variance note:** `data_collectors` populated in Phase 2 (`p2a`) and sat in prose (`description`/`instances`/`updates`) in Phase 2.1 (`p2b`), making `CHORUS-010` `present_other_slot_unverified`. Multi-replicate Phase 3 evaluation will measure stability directly.

---

## 3. Progression Table — CM4AI (`--splits diagnostic` ONLY)

| Cohort / Version | Gates | Slots | Leaves | Auto Recall (25) | RevSt | RevOth | Abs | Auto Place (22) | Traps (7) | Min | Cost ($) | Denials | Receipts |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Phase 2 (`35edf2e38`, `p2a`) | FAIL* | 40 | 675 | 22/25 (88.0%) | 2 | 0 | 1 | 17/22 (77.3%) | **7/7** | 34.3 | 17.89 | 0 | 350/573 (61.1%) |
| **Phase 2.1 (`687893085`, `p2b`)** | **PASS** | **39** | **588** | **20/25 (80.0%)** | 2 | 2 | **1** | **16/22 (72.7%)** | **7/7 (100%)** | **40.0** | **22.87** | **0** | **511/511 (100%)** |
| *Hist: `v9_release_25c` (reps 1–3)* | — | 31–42 | 412–706 | 18–21/25 | 2 | 0–2 | 1–4 | 15–18/22 | 6–7/7 | — | — | — | — |
| *Hist: `v9_agentic_22b` (reps 1–3)* | — | 34–40 | 577–639 | 18–20/25 | 1–2 | 2–4 | 1–2 | 15–17/22 | 7/7 | — | — | — | — |
| *Hist: `v8_api` (reps 1–3)* | — | 58–61 | 457–507 | 17–22/25 | 1 | 1–4 | 1–3 | 15–19/22 | 4–5/7 | — | — | — | — |

*\*Phase 2 (`p2a`) failed only `runs_check_exit=1` due to skipped `d4d runs validate`; Phase 2.1 (`p2b`) passed every gate (`runs_check_exit=0`, `render gate: match`, `511/511` receipts).*

### CM4AI Phase 2.1 Manual Verification Highlights
- **100% receipt coverage achieved (`511/511`, `477/477` verified snippets):** The nested file-table receipt guidance closed all 223 previously unreceipted file-table leaves (at ~5.7 min / ~$5 added effort).
- **Live `#684` sentinel recorded in provenance:** `CM4AI_provenance.yaml` contains `report_claims: {checked: true, claims_checked: 1, no_removals_sentinel: true, findings: []}`.
- **Manual claim-level recall remains `24/25` (`96.0%`):** Only `CM4AI-019` (`Depositor: Niestroy, Justin`) is omitted. The two `present_other_slot_unverified` items (`CM4AI-003` cell lines `MDA-MB-468`/`KOLF2.1J` with RRIDs, and `CM4AI-010` flagship iPSC/TNBC datasets + 100 chromatin modifiers) are fully present in YAML (cell lines placed in newly populated `subpopulations` while `raw_data_sources` held the Krogan/Lundberg deposition archives). All 5 nested-release items (`resources[1..4]`), `CM4AI-020` (`updates`), and `7/7` negative traps passed cleanly.

---

## 4. Verification & Reproducibility

- **Offline tests on `c16633c37`:** `249` unit/playbook/backfill tests + `45/45` worktree-root CWD tests (`test_schema_digest_cli`, `test_american_english_rule`, `test_no_removals_sentinel`, `test_phase4_complete_ordering`, `test_backfill_checks`) + `36/36` `test_report_claims_corpus.py` + exact D128 SHA-256 verification (`violations=94d31d83e754`, `test_dependencies=4b3f48b342f9`, zero new hits, all 7 pinned D128 lines unchanged).
- **Scorer:** `scripts/adhoc/score_phase2_canaries_20261202.py`
- **Sanitized Phase 2.1 score JSON:** `notes/phase2_claudecode_release_canary_20261202/phase21_diagnostic_scores.json`
- **Held-out split:** Strictly excluded (`evaluated_splits: ["diagnostic"]`, `held_out_evaluated: false`); zero `held_out` items read or evaluated.
