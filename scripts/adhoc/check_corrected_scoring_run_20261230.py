#!/usr/bin/env python3
"""Purpose: check finished scorings of the corrected December datasheets from their retained evidence, value-free.
For each job: the receipt's status, the models, efforts and tool names its Codex session logs record, the token counts and
the subscription limits the last log row reports, that the published evaluation is on disk with the receipt's sha256, and
the exit status of the exact-file validator run again outside the scorer. Never prints evaluation or record text.
Inputs: argv SCORING_FOLDER CHECKOUT(scoring 1; -s2 and -s3 beside it) VALIDATION_PYTHON [JOB ...] (default: all jobs with a
receipt). Outputs: lines on stdout; exit 1 when any check fails. Date: 2026-12-30. Author: lead orchestrator session."""
import collections, hashlib, json, os, subprocess, sys
from datetime import datetime
from pathlib import Path

S, D, PY = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
jobs = sys.argv[4:] or sorted(p.parent.name for p in (S / "live-runs").glob("*/receipt.json"))
bad = 0
for job in jobs:
    run = S / "live-runs" / job
    receipt = json.loads((run / "receipt.json").read_text())
    plan = json.loads((run / "plan.json").read_text())
    models, tools, tokens, limits = collections.Counter(), collections.Counter(), 0, None
    for log in sorted((run / "codex-home/sessions").rglob("*.jsonl")):
        last = None
        for line in log.read_text().splitlines():
            row = json.loads(line)
            p = row.get("payload", {})
            if row.get("type") == "turn_context":
                models[f"{p.get('model')}/{p.get('effort')}"] += 1
            if row.get("type") == "response_item" and str(p.get("type", "")).endswith("_call"):
                tools[p.get("name") or p.get("type")] += 1
            if p.get("type") == "token_count":
                last = (p.get("info") or {}).get("total_token_usage") or last
                limits = p.get("rate_limits") or limits
        if last:
            tokens += last.get("total_tokens", 0)
            detail = {k: v for k, v in last.items() if isinstance(v, int)}
            print(f"  {job} session tokens {detail}")
    minutes = (datetime.fromisoformat(receipt["finished_utc"]) - datetime.fromisoformat(receipt["started_utc"])).total_seconds() / 60
    problems = []
    if receipt.get("status") != "VALIDATED_AND_PUBLISHED":
        problems.append(f"status {receipt.get('status')}: {str(receipt.get('failure'))[:160]}")
    if set(models) != {"gpt-6.3-astra/xhigh"}:
        problems.append(f"models {dict(models)}")
    if receipt.get("auth_copy_absent") is not True or list(run.rglob("auth.json")):
        problems.append("a copy of the login file remains")
    out = Path(plan["output"])
    if not out.is_file() or hashlib.sha256(out.read_bytes()).hexdigest() != receipt.get("output_sha256"):
        problems.append("published evaluation missing or changed")
    else:
        doc = json.loads(out.read_bytes())
        if doc.get("scorer_instrument", {}).get("id") != plan["instrument"] or doc.get("instrument_id", plan["instrument"]) != plan["instrument"]:
            problems.append("instrument id differs")
        if doc["metadata"]["input_sha256"] != plan["inputs"]["record.yaml"]["sha256"]:
            problems.append("record hash differs")
        i = plan["identity"]
        root = Path(plan["repo_root"])
        env = {**os.environ, "PYTHONPATH": str(root / "src"), "PYTHONDONTWRITEBYTECODE": "1"}
        v = subprocess.run([PY, "scripts/validate_evaluation_schema.py", "--file", str(out), "--rubric", i["rubric"], "--semantic-version", "6.0",
                            "--scope-context", plan["inputs"]["scope-context.json"]["source"], "--input", plan["inputs"]["record.yaml"]["source"],
                            "--agent-definition", str(run / "working/agent-definition.md")], cwd=root, env=env, capture_output=True, text=True)
        if v.returncode:
            problems.append(f"validator exit {v.returncode}")
    lim = {k: (v.get("used_percent"), v.get("window_minutes")) for k, v in (limits or {}).items() if isinstance(v, dict) and "used_percent" in v}
    print(f"{job}: {'OK' if not problems else 'PROBLEM ' + '; '.join(problems)} | {minutes:.1f} min | {dict(models)} | tools {dict(tools)} | {tokens} tokens | limits used % (window min) {lim}")
    bad += bool(problems)
print(f"{len(jobs)} job(s), {bad} with problems")
sys.exit(1 if bad else 0)
