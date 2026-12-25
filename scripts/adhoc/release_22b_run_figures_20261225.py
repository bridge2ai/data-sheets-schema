#!/usr/bin/env python3
"""Run figures of the 2026-12-22b release series (AI_READI and VOICE), 2026-12-25.

Purpose: print the figures of notes/release_series_2026-12-22b/README.md from the files that
hold them, so each can be checked: session times, minutes, turns, tool calls by tool,
instruction hash and size, launch record facts, reported cost, retries, permission denials,
plugins, and every number of the gate tables. Also the longest silence in each transcript
(two consecutive events, both with a timestamp), where the retries fell, which runs' files lay
on disk at each launch, and whether the output sizes in each provenance record equal the
files' sizes today.
It reads no record text beyond the provenance record's own fields. No model call; nothing
is written.

Inputs:  --root CHECKOUT (the launch checkout: .temp/launch/ gate files, launch records,
         instructions and transcripts; the runs' provenance records under
         data/d4d_concatenated/claudecode_release_core/), --series-stem, --projects, --reps.
Outputs: one block per run on stdout, in the order the runs started, then the total cost.
Serves:  the data PR of series 2026-12-22b (notes/release_series_2026-12-22b/README.md).
Date:    2026-12-25.
"""
import argparse
import ast
import hashlib
import json
import re
from collections import Counter
from datetime import datetime
from pathlib import Path

import yaml


def one(pattern, text, default="absent"):
    found = re.search(pattern, text, re.M)
    return default if not found else found.group(1) if len(found.groups()) == 1 else found.groups()


def moment(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", required=True)
    parser.add_argument("--series-stem", default="2026-12-22b_claude-fable-5-2-claudecode-generic-v9")
    parser.add_argument("--projects", default="AI_READI,VOICE")
    parser.add_argument("--reps", default="1,2,3")
    args = parser.parse_args()
    root = Path(args.root).resolve()
    launch = root / ".temp/launch"
    rows = []
    for project in args.projects.split(","):
        for rep in args.reps.split(","):
            label = f"{args.series_stem}_rep{rep}"
            gate = (launch / "gates" / f"{project}_{label}.txt").read_text(encoding="utf-8")
            record = (launch / f"{project}_{label}.launch.txt").read_text(encoding="utf-8")
            instruction = (launch / f"{project}_{label}.md").read_bytes()
            start, end = one(r"(\S+Z) -> (\S+Z)", gate)
            rows.append((start, end, project, rep, label, gate, record, instruction))
    cost = 0.0
    for start, end, project, rep, label, gate, record, instruction in sorted(rows):
        print(f"\n== {project} rep{rep}  {start} to {end}  "
              f"({(moment(end) - moment(start)).total_seconds() / 60:.1f} minutes on the clock)")
        print("on disk at launch, from the gate files' times:",
              ", ".join(f"{r[2]} rep{r[3]}" for r in sorted(rows) if r[1] <= start) or "no run of this series",
              "| still running at launch:",
              ", ".join(f"{r[2]} rep{r[3]}" for r in sorted(rows) if r[0] < start < r[1]) or "none")
        sha = hashlib.sha256(instruction).hexdigest()
        print("instruction", sha[:12], len(instruction), "bytes; equals the launch record:",
              sha == one(r"^instruction_sha256: (\w+)", record))
        print("launch record: commit", one(r"commit: (\w+)", record)[:9], "| dirty paths", one(r"tree dirty paths: (\d+)", record),
              "| claude code", one(r"^claude code: (\S+)", record), "| driver sha256", one(r"\.sh \(sha256 (\w+)", record)[:12],
              "|", one(r"^schema: (.*)", record))
        for name in ("source manifest", "bundle", "chunk manifest"):
            print("  input:", name, one(rf"^{name}: (\S+) sha256 (\w{{12}})", record))
        events, tools, retries, stamps, result, init = Counter(), Counter(), [], [], None, {}
        with open(launch / "transcripts" / label / f"{project}.stream.jsonl", encoding="utf-8") as stream:
            for raw in stream:
                event = json.loads(raw)
                events[event.get("type"), event.get("subtype")] += 1
                if event.get("timestamp"):
                    stamps.append(event["timestamp"])
                if event.get("subtype") == "api_retry":
                    retries.append((event.get("error_status"), event.get("error"), "after " + stamps[-1]))
                if event.get("subtype") == "init":
                    init = event
                if event.get("type") == "result":
                    result = event
                content = (event.get("message") or {}).get("content") if event.get("type") == "assistant" else None
                for block in content if isinstance(content, list) else []:
                    if isinstance(block, dict) and block.get("type") == "tool_use":
                        tools[block.get("name")] += 1
        cost += result["total_cost_usd"]
        print(f"session: minutes {result['duration_ms'] / 60000:.1f} | num_turns {result['num_turns']} | tool calls "
              f"{sum(tools.values())} {dict(tools)} | cost {result['total_cost_usd']:.2f} USD "
              f"({', '.join(v.get('costBasis', '?') for v in result['modelUsage'].values())})")
        print("session: api_retry", retries or 0, "| permission denials", len(result["permission_denials"]),
              "| plugins", [p.get("name") for p in init.get("plugins", [])], "| tools", len(init.get("tools", [])),
              "| mcp servers", len(init.get("mcp_servers", [])), "| apiKeySource", init.get("apiKeySource"))
        gap, before, after = max(((moment(b) - moment(a)).total_seconds(), a, b) for a, b in zip(stamps, stamps[1:]))
        print(f"longest silence: {gap / 60:.1f} minutes, {before} to {after}")
        print("gate:", one(r"^GATES: (.*)", gate), "| session exit", one(r"session exit (\d+)", gate),
              "| transcript", one(r"^TRANSCRIPT: (.*)", gate), "| failing", one(r"^transcript failing criteria: (.*)", gate))
        print("gate: models", one(r"^transcript models: (.*)", gate), "| advisor", one(r"advisor calls: (\d+)", gate),
              "| recorder attempts", one(r"recorder attempts: (\d+)", gate), "| calls checked", one(r"path checks: (\d+)", gate),
              "| other d4d_concatenated Reads", one(r"Read of other d4d_concatenated paths: (.*)", gate),
              "| study corpus", one(r"study corpus \([^)]*\): (\d+)", gate), "| data/ outside", one(r"this run's outputs\): (\d+)", gate),
              "| outside worktree", one(r"reaching outside the worktree: (\d+)", gate),
              "| bundle Reads", one(r"Read of the selected bundle.*: (\d+)$", gate))
        uses, listed = one(r"allowed by a named rule \(reported\): (\d+) (\[.*\])$", gate)
        print("gate: allowed by a named rule", uses, "uses of", len(ast.literal_eval(listed)), "distinct paths")
        print("gate: chunks", one(r"chunks (\d+/\d+) reviewed", gate), "| snippets", one(r"snippets (\d+/\d+) verified", gate),
              "| no token", one(r"\((\d+) bearing on no token", gate, "0"),
              "| slots", one(r"slots (\d+/\d+) with a receipt \((\d+) exempt\)", gate))
        print("gate: observed", one(r"^observed: (.*)", gate))
        print("gate: runs check", one(r"^(\d+ run\(s\) checked.*)", gate), "| render gate", one(r"^render gate: (.*)", gate))
        print("gate: exits", dict(re.findall(r"^(\w+_exit) (\d+)$", gate, re.M)))
        path = root / f"data/d4d_concatenated/claudecode_release_core/{label}/{project}_provenance.yaml"
        provenance = yaml.safe_load(path.read_text(encoding="utf-8"))
        repo = provenance["repo"]
        print("provenance: generated", provenance["record_generated_at"], "| dirty paths", len(repo["dirty_paths"]),
              "| commit", repo["commit_short"])
        outputs = [item for item in provenance["outputs"].values() if item]
        equal = [(root / item["path"]).stat().st_size == item["bytes"] for item in outputs]
        print("provenance: output sizes equal to the files on disk:", f"{sum(equal)}/{len(equal)}")
    print(f"\n== total cost {cost:.2f} USD")


if __name__ == "__main__":
    main()
