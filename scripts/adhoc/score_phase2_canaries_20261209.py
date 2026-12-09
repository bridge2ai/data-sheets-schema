#!/usr/bin/env python3
"""Score Phase 2 claudecode_release CHORUS & CM4AI canaries offline on Benchmark v1 (diagnostic ONLY).

Successor of score_phase2_canaries_20261202.py (kept unchanged as the record of what ran).
Changes, Issue #6551, 2026-12-09:
  - The 20261202 script called verify_benchmark_file() on the complete mixed-split benchmark
    files, so held_out items were opened, parsed and validated although only the diagnostic
    split was scored. "Never read" was therefore inaccurate; "never scored" was accurate.
  - This version loads the 20261209 verifier from this script's own repository (any other
    --bench-root is refused) and opens only the diagnostic files its REGISTRY pins, by
    project name; there is no path or hash override (issue 6714). It has no held_out option
    and never resolves a held_out path.
  - Every live-run file it reads (record, provenance, gate, transcript) is refused when it is
    a symlink or resolves inside a benchmark directory, and --out is refused where the
    verifier refuses its outputs; all before any benchmark file is opened (issue 6729).
    Each live file is then read through the verifier's read_input: opened without following a
    link, and read only if the descriptor is the file its check saw (issue 6736). --out is
    compared by device and inode with the benchmark files, every live input and this script,
    before the run and again at the write (issue 6737).
  - "held_out_accessed" and "benchmark_files_read" in the payload are derived from the
    verifier's own access log, not written as constants.
  - Another project with a registered diagnostic file can be scored through --extra-live
    PROJECT=DIR::LABEL (live-run scoring only; baselines exist only for CHORUS and CM4AI).
  - The scoring and report logic is otherwise unchanged.

Purpose:
  Evaluate the Phase 2 claudecode_release canaries (commit 35edf2e38, label
  2026-12-02p2a_claude-fable-5-2-claudecode-generic-v9_rep1) for CHORUS and CM4AI
  strictly against the frozen Phase 0 Benchmark v1 diagnostic split ONLY
  (`splits=("diagnostic",)`; `held_out` is explicitly asserted excluded and never
  read or scored). Compares:
    - CHORUS Phase 2 vs Phase 1 controlled 3-arm CHORUS canaries (Arm 1 generic_v9
      control, Arm 2 generic_v8 prompt, Arm 3 generic_v9 + depth-2 schema_digest)
      and pinned historical CHORUS baselines at 936158f39.
    - CM4AI Phase 2 vs pinned historical CM4AI baselines (v8_api, v9_agentic_22b,
      v9_release_25c) at 936158f39.
  Also summarizes structural slot/leaf diffs, gate verdicts, receipt/provenance
  telemetry, and transcript metrics (cost, runtime, permission denials, digest calls).

Inputs:
  - This repository's benchmark files and verifier (--bench-root, optional, must be this repository)
  - Isolated Phase 2 launch worktree (--phase2-dir, --phase2-label)
  - Isolated Phase 1 CHORUS launch worktrees (--arm1-dir/--arm1-label,
    --arm2-dir/--arm2-label, --arm3-dir/--arm3-label)

Outputs:
  - Detailed diagnostic comparison tables & per-item matrices to stdout
  - Sanitized JSON report (zero operator home paths, zero held_out items; held_out files never opened) to --out

Serves: Issue #6524 / PR #6528 / PR #6533 / PR #6536 / Phase 2 claudecode_release canary; successor change Issue #6551.
Date: 2026-12-09 (derived from the 2026-12-02 script)
"""
from __future__ import annotations

import argparse
import importlib.util
import io
import json
import os
import sys
from pathlib import Path
from typing import Any

import yaml

sys.dont_write_bytecode = True


def count_nonempty_leaves(obj: Any) -> int:
    if obj is None:
        return 0
    if isinstance(obj, bool):
        return 1
    if isinstance(obj, (int, float)):
        return 1
    if isinstance(obj, str):
        return 1 if obj.strip() else 0
    if isinstance(obj, list):
        return sum(count_nonempty_leaves(x) for x in obj)
    if isinstance(obj, dict):
        return sum(count_nonempty_leaves(v) for v in obj.values())
    return 1


def populated_top_slots(rec: dict[str, Any], exclude_caveats: bool = True) -> list[str]:
    out = []
    for k, v in rec.items():
        if exclude_caveats and k == "source_caveats":
            continue
        if v is None:
            continue
        if isinstance(v, str) and not v.strip():
            continue
        if isinstance(v, (list, dict)) and len(v) == 0:
            continue
        out.append(k)
    return sorted(out)


def load_phase0_scorer(bench_root: Path):
    scorer_path = bench_root / "scripts" / "adhoc" / "verify_and_score_benchmark_v1_20261209.py"
    spec = importlib.util.spec_from_file_location("phase0_scorer", scorer_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Could not load scorer from {scorer_path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def parse_transcript_telemetry(stream_text: str) -> dict[str, Any]:
    result_event = None
    digest_calls: list[dict[str, Any]] = []
    report_claims_sentinel_used = False
    derive_core_calls = 0
    derive_core_stamped_calls = 0
    read_schema_calls = 0
    bash_calls = 0
    tool_use_by_id: dict[str, dict[str, Any]] = {}

    with io.StringIO(stream_text, newline=None) as fh:
        for line in fh:
            try:
                ev = json.loads(line)
            except Exception:
                continue
            etype = ev.get("type")
            if etype == "result":
                result_event = ev
            elif etype == "assistant":
                msg = ev.get("message") or {}
                for block in msg.get("content") or []:
                    if not isinstance(block, dict) or block.get("type") != "tool_use":
                        continue
                    name = block.get("name") or ""
                    inp = block.get("input") or {}
                    tid = block.get("id") or ""
                    if name == "Bash":
                        bash_calls += 1
                        cmd = str(inp.get("command") or "")
                        if "schema digest" in cmd:
                            entry = {"command": cmd, "tool_use_id": tid, "result_len": None, "is_error": None}
                            digest_calls.append(entry)
                            tool_use_by_id[tid] = entry
                        if "derive core" in cmd:
                            derive_core_calls += 1
                            if "--phase4-complete" in cmd:
                                derive_core_stamped_calls += 1
                        if "recognize_no_removals_sentinel=True" in cmd:
                            report_claims_sentinel_used = True
                    elif name == "Read":
                        fp = str(inp.get("file_path") or "")
                        if "data_sheets_schema" in fp and fp.endswith(".yaml"):
                            read_schema_calls += 1
            elif etype == "user":
                msg = ev.get("message") or {}
                for block in msg.get("content") or []:
                    if isinstance(block, dict) and block.get("type") == "tool_result":
                        tid = block.get("tool_use_id") or ""
                        if tid in tool_use_by_id:
                            content = block.get("content")
                            text = content if isinstance(content, str) else json.dumps(content)
                            tool_use_by_id[tid]["result_len"] = len(text)
                            tool_use_by_id[tid]["is_error"] = bool(block.get("is_error"))

    usage = (result_event or {}).get("usage") or {}
    out_details = usage.get("output_tokens_details") or {}
    return {
        "subtype": (result_event or {}).get("subtype"),
        "is_error": (result_event or {}).get("is_error"),
        "num_turns": (result_event or {}).get("num_turns"),
        "duration_min": round(((result_event or {}).get("duration_ms") or 0) / 60000, 2),
        "output_tokens": usage.get("output_tokens"),
        "thinking_tokens": out_details.get("thinking_tokens"),
        "total_cost_usd_list_basis": round(float((result_event or {}).get("total_cost_usd") or 0.0), 2),
        "permission_denials_count": len((result_event or {}).get("permission_denials") or []),
        "bash_calls": bash_calls,
        "schema_yaml_read_calls": read_schema_calls,
        "schema_digest_calls_count": len(digest_calls),
        "schema_digest_calls": [
            {"result_len": c["result_len"], "is_error": c["is_error"]}
            for c in digest_calls
        ],
        "derive_core_calls": derive_core_calls,
        "derive_core_stamped_calls": derive_core_stamped_calls,
        "report_claims_sentinel_optin_used": report_claims_sentinel_used,
    }


def summarize_provenance(prov_text: str) -> dict[str, Any]:
    prov = yaml.safe_load(prov_text)
    rcpt = prov.get("receipts") or {}
    rcpt_chunks = rcpt.get("chunks") or {}
    rcpt_snips = rcpt.get("snippets") or {}
    rcpt_slots = rcpt.get("slots") or {}
    obs = (prov.get("phase_log") or {}).get("run_observed") or {}
    pc = prov.get("pair_consistency") or {}
    rc = prov.get("report_claims") or {}
    gr = prov.get("grounding") or {}
    gr_counts = gr.get("counts") or {}
    gr_distinct = gr.get("distinct") or {}
    val = prov.get("validation") or {}
    return {
        "record_mode": prov.get("record_mode"),
        "commit_short": (prov.get("repo") or {}).get("commit_short"),
        "condition": (prov.get("run") or {}).get("condition"),
        "model": (prov.get("model") or {}).get("model"),
        "reasoning_effort": (prov.get("model") or {}).get("reasoning_effort"),
        "full_slots_recorded": ((prov.get("outputs") or {}).get("full") or {}).get("slots"),
        "full_bytes": ((prov.get("outputs") or {}).get("full") or {}).get("bytes"),
        "core_slots_recorded": ((prov.get("outputs") or {}).get("core") or {}).get("slots"),
        "core_bytes": ((prov.get("outputs") or {}).get("core") or {}).get("bytes"),
        "pair_consistent": pc.get("consistent"),
        "pair_errors": pc.get("errors"),
        "pair_warnings": pc.get("warnings"),
        "grounding_grounded": gr_counts.get("grounded"),
        "grounding_distinct_grounded": gr_distinct.get("grounded"),
        "grounding_absent": gr_counts.get("absent"),
        "report_claims_checked": rc.get("claims_checked"),
        "report_claims_no_removals_sentinel": rc.get("no_removals_sentinel"),
        "report_claims_findings": len(rc.get("findings") or []),
        "validation_block_present": bool(val),
        "validation_passed": val.get("passed"),
        "receipts_chunks_reviewed": rcpt_chunks.get("reviewed"),
        "receipts_chunks_total": rcpt_chunks.get("total"),
        "receipts_snippets_verified": rcpt_snips.get("verified"),
        "receipts_snippets_total": rcpt_snips.get("total"),
        "receipts_slots_with_receipt": rcpt_slots.get("with_receipt"),
        "receipts_slots_receiptable": rcpt_slots.get("receiptable"),
        "receipts_slots_exempt": rcpt_slots.get("exempt"),
        "observed_assistant_turns": obs.get("assistant_turns"),
        "observed_output_tokens": obs.get("output_tokens"),
        "observed_thinking_tokens": obs.get("thinking_tokens"),
        "observed_bundle_lines_read": obs.get("bundle_lines_read"),
        "observed_bundle_lines_total": obs.get("bundle_lines_total"),
        "observed_receipt_chunks_unopened": obs.get("receipt_chunks_unopened"),
    }


def parse_gate_file(text: str) -> dict[str, Any]:
    exits: dict[str, int] = {}
    for line in text.splitlines():
        parts = line.strip().split()
        if len(parts) == 2 and parts[0].endswith("_exit") and parts[1].isdigit():
            exits[parts[0]] = int(parts[1])
    return {
        "gates_pass": any(line.strip() == "GATES: PASS" for line in text.splitlines()),
        "render_gate_match": any(line.strip() == "render gate: match" for line in text.splitlines()),
        "exits": exits,
    }


def live_paths(wdir: Path, label: str, project: str) -> dict[str, str]:
    """Repository-relative paths of the live-run files this script reads (the core record is only named)."""
    return {
        "full": f"data/d4d_concatenated/claudecode_release/{label}/{project}_d4d.yaml",
        "prov": f"data/d4d_concatenated/claudecode_release_core/{label}/{project}_provenance.yaml",
        "gate": f".temp/launch/gates/{project}_{label}.txt",
        "stream": f".temp/launch/transcripts/{label}/{project}.stream.jsonl",
    }


def guard_live_paths(scorer: Any, registry: Any, wdir: Path, label: str, project: str) -> None:
    """Refuse, before it is opened, a live-run file that is a symlink or resolves inside a benchmark directory."""
    for rel in live_paths(wdir, label, project).values():
        scorer.refuse_benchmark_alias(wdir / rel, registry)


def protected_inputs(live_runs: list[tuple[Path, str, str]]) -> list[Path]:
    """What --out must never replace (issue 6737): every live-run file this run reads, and this script."""
    files = [wdir / rel for wdir, run_label, proj in live_runs for rel in live_paths(wdir, run_label, proj).values()]
    return [Path(__file__), *files]


def access_summary(access_log: list[dict[str, Any]]) -> dict[str, Any]:
    """What the verifier's access log says this run opened (issue 6729)."""
    return {
        "held_out_accessed": any(e.get("split") == "held_out" for e in access_log),
        "benchmark_files_read": sorted({e["path"] for e in access_log}),
    }


def evaluate_live_run(
    scorer: Any,
    registry: Any,
    bench: dict[str, Any],
    project: str,
    title: str,
    wdir: Path,
    label: str,
    splits: tuple[str, ...],
) -> dict[str, Any]:
    paths = live_paths(wdir, label, project)
    full_rel = paths["full"]
    core_rel = f"data/d4d_concatenated/claudecode_release_core/{label}/{project}_d4d_core.yaml"
    guard_live_paths(scorer, registry, wdir, label, project)
    # Each file is read without following a link and only if it is the file its check saw (issue 6736).
    raw = {key: scorer.read_input(wdir / rel, registry) for key, rel in paths.items()}

    rec = yaml.safe_load(raw["full"].decode("utf-8"))
    scored = scorer.score_record(rec, bench, full_rel, splits=splits)
    slots_no_caveats = populated_top_slots(rec, exclude_caveats=True)
    slots_all = populated_top_slots(rec, exclude_caveats=False)
    gate_info = parse_gate_file(raw["gate"].decode("utf-8"))

    return {
        "project": project,
        "title": title,
        "label": label,
        "full_rel_path": full_rel,
        "core_rel_path": core_rel,
        "gates_pass": gate_info["gates_pass"],
        "render_gate_match": gate_info["render_gate_match"],
        "gate_exits": gate_info["exits"],
        "top_level_slots_excl_caveats": len(slots_no_caveats),
        "top_level_slots_incl_caveats": len(slots_all),
        "populated_slots": slots_no_caveats,
        "nonempty_leaf_count": count_nonempty_leaves(rec),
        "provenance": summarize_provenance(raw["prov"].decode("utf-8")),
        "transcript": parse_transcript_telemetry(raw["stream"].decode("utf-8", errors="replace")),
        "diagnostic_score": scored,
    }


def evaluate_historical(
    scorer: Any,
    bench: dict[str, Any],
    project: str,
    hist_arms: tuple[str, ...],
    splits: tuple[str, ...],
) -> dict[str, list[dict[str, Any]]]:
    historical: dict[str, list[dict[str, Any]]] = {}
    for hist_arm in hist_arms:
        rows = []
        for rel in scorer.BASELINE_ARMS[project][hist_arm]:
            raw = scorer.git_show_strict(scorer.MAIN_COMMIT, rel)
            rec = yaml.safe_load(raw.decode("utf-8"))
            sc = scorer.score_record(rec, bench, rel, splits=splits)
            rows.append({
                "rel_path": rel,
                "top_level_slots_excl_caveats": len(populated_top_slots(rec, exclude_caveats=True)),
                "populated_slots": populated_top_slots(rec, exclude_caveats=True),
                "nonempty_leaf_count": count_nonempty_leaves(rec),
                "metrics": sc["metrics_by_split"]["diagnostic"],
                "items": {it["id"]: it["status"] for it in sc["items"]},
            })
        historical[hist_arm] = rows
    return historical


def matched_slots_of(item_result: dict[str, Any]) -> list[str]:
    return (
        item_result.get("matched_structured_slots")
        or item_result.get("matched_prose_slots")
        or item_result.get("matched_other_slots")
        or item_result.get("triggered_rules")
        or []
    )


def print_arm_row(name: str, a: dict[str, Any]) -> None:
    m = a["diagnostic_score"]["metrics_by_split"]["diagnostic"]
    r = m["recall"]
    p = m["structured_placement"]
    t = m["negative_trap_avoidance"]
    tr = a["transcript"]
    pr = a["provenance"]
    rcpt_cov = f"{pr['receipts_slots_with_receipt']}/{pr['receipts_slots_receiptable']}"
    print(
        f"{name:22s} {('PASS' if a['gates_pass'] else 'FAIL'):4s} "
        f"{a['top_level_slots_excl_caveats']:5d} {a['nonempty_leaf_count']:6d} "
        f"{r['auto_confirmed']:2d}/{r['denom']:2d} ({r['auto_confirmed_rate']:5.1%}) "
        f"{r['needs_review_status_scope']:5d} {r['present_other_slot_unverified']:6d} {r['absent']:3d} "
        f"{p['auto_confirmed']:2d}/{p['denom']:2d} ({p['auto_confirmed_rate']:5.1%}) "
        f"{t['avoided']:2d}/{t['denom']:2d} "
        f"{tr['duration_min']:5.1f} {tr['total_cost_usd_list_basis']:6.2f} "
        f"{tr['permission_denials_count']:3d} {rcpt_cov:>9s}"
    )


def main(argv: list[str] | None = None, *, registry: Any = None) -> int:
    """CLI. `registry` replaces the verifier's REGISTRY for tests; the CLI has no path or hash override."""
    ap = argparse.ArgumentParser(description="Score Phase 2 CHORUS & CM4AI canaries on diagnostic split ONLY.")
    ap.add_argument(
        "--bench-root",
        type=Path,
        default=None,
        help="This script's repository root (default). Any other root is refused: it would select other pins.",
    )
    ap.add_argument("--phase2-dir", type=Path, required=True)
    ap.add_argument("--phase2-label", type=str, required=True)
    ap.add_argument("--arm1-dir", type=Path, required=True)
    ap.add_argument("--arm1-label", type=str, required=True)
    ap.add_argument("--arm2-dir", type=Path, required=True)
    ap.add_argument("--arm2-label", type=str, required=True)
    ap.add_argument("--arm3-dir", type=Path, required=True)
    ap.add_argument("--arm3-label", type=str, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument(
        "--extra-live",
        action="append",
        default=None,
        metavar="PROJECT=DIR::LABEL",
        help="Score a live run of another project with a registered diagnostic file (diagnostic only).",
    )
    args = ap.parse_args(argv)

    # Strictly diagnostic split ONLY — held_out is reserved for Phase 3
    splits = ("diagnostic",)
    assert "held_out" not in splits

    own_root = Path(__file__).resolve().parents[2]
    bench_root = args.bench_root if args.bench_root is not None else own_root
    if os.path.realpath(bench_root) != os.path.realpath(own_root):
        print("REFUSED: --bench-root must be this script's own repository root", file=sys.stderr)
        return 2
    scorer = load_phase0_scorer(own_root)
    reg = scorer.REGISTRY if registry is None else registry

    extra_live: dict[str, tuple[Path, str]] = {}
    for spec in args.extra_live or []:
        proj, sep, rest = spec.partition("=")
        wdir, sep2, run_label = rest.partition("::")
        if not (sep and sep2 and proj and wdir and run_label):
            print(f"REFUSED: --extra-live expects PROJECT=DIR::LABEL, got {spec!r}", file=sys.stderr)
            return 2
        extra_live[proj] = (Path(wdir), run_label)
    needed = ["CHORUS", "CM4AI", *sorted(extra_live)]
    unknown = sorted(set(needed) - set(reg.diagnostic))
    if unknown:
        print(f"REFUSED: no diagnostic file registered for {unknown}", file=sys.stderr)
        return 2
    live_runs = [
        (args.arm1_dir, args.arm1_label, "CHORUS"),
        (args.arm2_dir, args.arm2_label, "CHORUS"),
        (args.arm3_dir, args.arm3_label, "CHORUS"),
        (args.phase2_dir, args.phase2_label, "CHORUS"),
        (args.phase2_dir, args.phase2_label, "CM4AI"),
        *((wdir, run_label, proj) for proj, (wdir, run_label) in sorted(extra_live.items())),
    ]
    # Every path this run reads or writes is checked before any benchmark file is opened (issues 6729, 6737).
    protected = protected_inputs(live_runs)
    try:
        for wdir, run_label, proj in live_runs:
            guard_live_paths(scorer, reg, wdir, run_label, proj)
        scorer.check_output_destination(args.out, reg, protected)
    except scorer.SplitReadScopeError as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 2

    auth_errors = scorer.verify_pinned_authorities()
    if auth_errors:
        raise RuntimeError(f"Pinned authority errors: {auth_errors}")
    dataset_slots = scorer.load_dataset_slots()

    # Diagnostic files only, selected by project name from the registry; no held_out path is resolved.
    benches: dict[str, Any] = {}
    summaries: dict[str, Any] = {}
    for proj in needed:
        bench, errs, summ = scorer.verify_benchmark_file(proj, dataset_slots, "diagnostic", registry=reg)
        if errs:
            raise RuntimeError(f"{proj} benchmark errors: {errs}")
        benches[proj], summaries[proj] = bench, summ
    chorus_bench, c_summary = benches["CHORUS"], summaries["CHORUS"]
    cm4ai_bench, m_summary = benches["CM4AI"], summaries["CM4AI"]

    # Evaluate CHORUS (Phase 1 arms + Phase 2 + historical)
    chorus_live = {
        "arm1_v9_control": evaluate_live_run(
            scorer, reg, chorus_bench, "CHORUS", "Phase 1 Arm 1 (generic_v9 control)", args.arm1_dir, args.arm1_label, splits
        ),
        "arm2_v8_prompt": evaluate_live_run(
            scorer, reg, chorus_bench, "CHORUS", "Phase 1 Arm 2 (generic_v8 prompt)", args.arm2_dir, args.arm2_label, splits
        ),
        "arm3_v9_digest": evaluate_live_run(
            scorer, reg, chorus_bench, "CHORUS", "Phase 1 Arm 3 (generic_v9 + digest)", args.arm3_dir, args.arm3_label, splits
        ),
        "phase2_claudecode": evaluate_live_run(
            scorer, reg, chorus_bench, "CHORUS", "Phase 2 (claudecode_release upgrades)", args.phase2_dir, args.phase2_label, splits
        ),
    }
    chorus_hist = evaluate_historical(
        scorer, chorus_bench, "CHORUS", ("v8_api", "v9_api_canary", "v9_agentic_22b", "v9_release_25c"), splits
    )

    # Evaluate CM4AI (Phase 2 + historical)
    cm4ai_live = {
        "phase2_claudecode": evaluate_live_run(
            scorer, reg, cm4ai_bench, "CM4AI", "Phase 2 (claudecode_release upgrades)", args.phase2_dir, args.phase2_label, splits
        ),
    }
    cm4ai_hist = evaluate_historical(
        scorer, cm4ai_bench, "CM4AI", ("v8_api", "v9_agentic_22b", "v9_release_25c"), splits
    )

    # CHORUS slot diffs
    s_p1_v9 = set(chorus_live["arm1_v9_control"]["populated_slots"])
    s_p1_dig = set(chorus_live["arm3_v9_digest"]["populated_slots"])
    s_p2_ch = set(chorus_live["phase2_claudecode"]["populated_slots"])
    chorus_slot_diffs = {
        "phase2_gained_vs_arm1_v9": sorted(s_p2_ch - s_p1_v9),
        "phase2_lost_vs_arm1_v9": sorted(s_p1_v9 - s_p2_ch),
        "phase2_gained_vs_arm3_digest": sorted(s_p2_ch - s_p1_dig),
        "phase2_lost_vs_arm3_digest": sorted(s_p1_dig - s_p2_ch),
    }

    # CM4AI slot diffs vs v9_release_25c union/intersection and v8_api intersection
    s_p2_cm = set(cm4ai_live["phase2_claudecode"]["populated_slots"])
    s_25c_union = set().union(*(set(r["populated_slots"]) for r in cm4ai_hist["v9_release_25c"]))
    s_25c_inter = set.intersection(*(set(r["populated_slots"]) for r in cm4ai_hist["v9_release_25c"]))
    s_v8_inter = set.intersection(*(set(r["populated_slots"]) for r in cm4ai_hist["v8_api"]))
    cm4ai_slot_diffs = {
        "phase2_gained_vs_25c_union": sorted(s_p2_cm - s_25c_union),
        "phase2_lost_vs_25c_intersection": sorted(s_25c_inter - s_p2_cm),
        "phase2_gained_vs_v8_intersection": sorted(s_p2_cm - s_v8_inter),
        "v8_intersection_not_in_phase2": sorted(s_v8_inter - s_p2_cm),
    }

    # Diagnostic item matrices (strictly split == "diagnostic")
    chorus_matrix = []
    for it in chorus_bench["items"]:
        if it["split"] != "diagnostic":
            continue
        iid = it["id"]
        st1 = next(x for x in chorus_live["arm1_v9_control"]["diagnostic_score"]["items"] if x["id"] == iid)
        st3 = next(x for x in chorus_live["arm3_v9_digest"]["diagnostic_score"]["items"] if x["id"] == iid)
        stp2 = next(x for x in chorus_live["phase2_claudecode"]["diagnostic_score"]["items"] if x["id"] == iid)
        chorus_matrix.append({
            "id": iid,
            "disposition": it["disposition"],
            "origin": it["origin"],
            "fact_summary": it["fact_summary"],
            "allowed_structured_slots": it.get("allowed_structured_slots") or [],
            "arm1_v9": st1["status"],
            "arm3_v9_digest": st3["status"],
            "phase2": stp2["status"],
            "phase2_slots": matched_slots_of(stp2),
            "v9_api_canary": chorus_hist["v9_api_canary"][0]["items"][iid],
            "v9_release_25c": [r["items"][iid] for r in chorus_hist["v9_release_25c"]],
            "v8_api": [r["items"][iid] for r in chorus_hist["v8_api"]],
        })

    cm4ai_matrix = []
    for it in cm4ai_bench["items"]:
        if it["split"] != "diagnostic":
            continue
        iid = it["id"]
        stp2 = next(x for x in cm4ai_live["phase2_claudecode"]["diagnostic_score"]["items"] if x["id"] == iid)
        cm4ai_matrix.append({
            "id": iid,
            "disposition": it["disposition"],
            "origin": it["origin"],
            "fact_summary": it["fact_summary"],
            "allowed_structured_slots": it.get("allowed_structured_slots") or [],
            "phase2": stp2["status"],
            "phase2_slots": matched_slots_of(stp2),
            "v9_release_25c": [r["items"][iid] for r in cm4ai_hist["v9_release_25c"]],
            "v9_agentic_22b": [r["items"][iid] for r in cm4ai_hist["v9_agentic_22b"]],
            "v8_api": [r["items"][iid] for r in cm4ai_hist["v8_api"]],
        })

    payload = {
        "benchmark_version": 1,
        "evaluated_splits": list(splits),
        "held_out_evaluated": "held_out" in splits,
        "benchmark_read_path": "per-split diagnostic files pinned by the verifier's REGISTRY (issues 6551, 6714)",
        "certifying": False,
        "pinned_main_commit": scorer.MAIN_COMMIT,
        "phase2_label": args.phase2_label,
        "CHORUS": {
            "benchmark_verification_summary": {
                "total_items": c_summary["total_items"],
                "verified_quotes": c_summary["verified_quotes"],
                "diagnostic_denominators": c_summary["denominators"]["diagnostic"],
            },
            "controlled_arms": chorus_live,
            "historical_context": chorus_hist,
            "slot_diffs": chorus_slot_diffs,
            "diagnostic_item_matrix": chorus_matrix,
        },
        "CM4AI": {
            "benchmark_verification_summary": {
                "total_items": m_summary["total_items"],
                "verified_quotes": m_summary["verified_quotes"],
                "diagnostic_denominators": m_summary["denominators"]["diagnostic"],
            },
            "phase2_canary": cm4ai_live,
            "historical_context": cm4ai_hist,
            "slot_diffs": cm4ai_slot_diffs,
            "diagnostic_item_matrix": cm4ai_matrix,
        },
    }

    if extra_live:
        payload["extra_projects"] = {}
        for proj, (wdir, run_label) in sorted(extra_live.items()):
            payload["extra_projects"][proj] = {
                "benchmark_verification_summary": {
                    "total_items": summaries[proj]["total_items"],
                    "verified_quotes": summaries[proj]["verified_quotes"],
                    "diagnostic_denominators": summaries[proj]["denominators"]["diagnostic"],
                },
                "live_run": evaluate_live_run(
                    scorer, reg, benches[proj], proj, f"{proj} live run", wdir, run_label, splits
                ),
            }

    # Derived from what the verifier actually opened in this process, after every benchmark read.
    payload.update(access_summary(scorer.ACCESS_LOG))
    out_raw = (json.dumps(payload, indent=2, sort_keys=True) + "\n").encode("utf-8")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    scorer.write_output(args.out, out_raw, reg, protected)

    # Print crisp terminal tables
    hdr = f"{'Arm':22s} {'Gate':4s} {'Slots':5s} {'Leaves':6s} {'Recall(auto)':14s} {'RevSt':5s} {'RevOth':6s} {'Abs':3s} {'Place(auto)':14s} {'Traps':5s} {'Min':5s} {'Cost$':6s} {'Den':3s} {'Receipts':>9s}"
    print("=== PHASE 2 CANARY — CHORUS DIAGNOSTIC SPLIT ONLY (NON-CERTIFYING PRE-SCORE) ===")
    print(hdr)
    for key in ("arm1_v9_control", "arm2_v8_prompt", "arm3_v9_digest", "phase2_claudecode"):
        print_arm_row(key, chorus_live[key])

    print("\nHistorical CHORUS baselines (pinned 936158f39, diagnostic split ONLY):")
    for hist_arm, rows in chorus_hist.items():
        for idx, row in enumerate(rows, 1):
            m = row["metrics"]
            r, p, t = m["recall"], m["structured_placement"], m["negative_trap_avoidance"]
            print(
                f"  {hist_arm:16s} rep{idx} slots={row['top_level_slots_excl_caveats']:2d} leaves={row['nonempty_leaf_count']:4d} | "
                f"recall={r['auto_confirmed']:2d}/{r['denom']:2d} (rev_st={r['needs_review_status_scope']} rev_oth={r['present_other_slot_unverified']} abs={r['absent']}) "
                f"place={p['auto_confirmed']:2d}/{p['denom']:2d} traps={t['avoided']:2d}/{t['denom']:2d} trig={t['triggered_ids']}"
            )

    print("\n--- CHORUS SLOT DIFFS (excl. source_caveats) ---")
    for k, v in chorus_slot_diffs.items():
        print(f"  {k}: {v}")

    print("\n--- CHORUS DIAGNOSTIC ITEM MATRIX (ALL ITEMS) ---")
    for row in chorus_matrix:
        print(
            f"  {row['id']:10s} [{row['disposition']:30s}] "
            f"p1_v9={row['arm1_v9']:24s} | p1_dig={row['arm3_v9_digest']:24s} | "
            f"p2={row['phase2']:24s} slots={row['phase2_slots']}"
        )

    print("\n=== PHASE 2 CANARY — CM4AI DIAGNOSTIC SPLIT ONLY (NON-CERTIFYING PRE-SCORE) ===")
    print(hdr)
    print_arm_row("phase2_claudecode", cm4ai_live["phase2_claudecode"])

    print("\nHistorical CM4AI baselines (pinned 936158f39, diagnostic split ONLY):")
    for hist_arm, rows in cm4ai_hist.items():
        for idx, row in enumerate(rows, 1):
            m = row["metrics"]
            r, p, t = m["recall"], m["structured_placement"], m["negative_trap_avoidance"]
            print(
                f"  {hist_arm:16s} rep{idx} slots={row['top_level_slots_excl_caveats']:2d} leaves={row['nonempty_leaf_count']:4d} | "
                f"recall={r['auto_confirmed']:2d}/{r['denom']:2d} (rev_st={r['needs_review_status_scope']} rev_oth={r['present_other_slot_unverified']} abs={r['absent']}) "
                f"place={p['auto_confirmed']:2d}/{p['denom']:2d} traps={t['avoided']:2d}/{t['denom']:2d} trig={t['triggered_ids']}"
            )

    print("\n--- CM4AI SLOT DIFFS (excl. source_caveats) ---")
    for k, v in cm4ai_slot_diffs.items():
        print(f"  {k}: {v}")

    print("\n--- CM4AI DIAGNOSTIC ITEM MATRIX (ALL ITEMS) ---")
    for row in cm4ai_matrix:
        print(
            f"  {row['id']:10s} [{row['disposition']:30s}] "
            f"p2={row['phase2']:24s} slots={row['phase2_slots']} | "
            f"25c={row['v9_release_25c']} | v8={row['v8_api']}"
        )

    print(f"\nWrote sanitized Phase 2 diagnostic JSON to {args.out} ({len(out_raw)} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
