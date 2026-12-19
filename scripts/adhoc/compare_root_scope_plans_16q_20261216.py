#!/usr/bin/env python3
"""Purpose: summarise root-scope v6 scorer plans (score_semantic_rubric_codex_20261125.py --plan
output, or a retained run's plan.json) and compare each 2026-12-16q VOICE_PEDIATRIC plan
with retained November VOICE_PEDIATRIC plans, field by field, without exposing record content.

A plan embeds the scored record verbatim in its `prompt`, and the record's dataset id in
deterministic_fields.evaluation_scope.units[].id. This helper never prints either: the prompt
is split into its fixed preamble, its JSON descriptor and its BEGIN/END input segments, and only
names, byte lengths, sha256 values and equality flags are reported. Unit ids are reported only
as equal/different. Paths under a plan's run directory or repository root are shaped to RUN/ROOT
before comparison, as the November repeat helper does (_command_shape).

Also reads, when given, a retained receipt.json's evaluation_model session-log cli_version values
(metadata, not response content).

Inputs: --pair NEW_PLAN BASELINE_PLAN (repeatable): a plan.json written in plan mode for a
2026-12-16q VOICE_PEDIATRIC cell, and the plan.json of the retained November run of the same
rubric on a 2026-11-25c VOICE_PEDIATRIC record; --receipt PATH (repeatable, optional): a retained
receipt.json; --out JSON path. Neither the plans, nor the receipts, nor the report is committed:
plans embed the record and machine-local paths, and they stay with the scoring evidence outside
the repository.
Outputs: the JSON report at --out (per pair: each side's summary and the fields that differ,
with record content withheld) and a short text summary on stdout.
Serves: the 18 root-scope v6 scorings of the 2026-12-16q VOICE_PEDIATRIC records (PR 7012): the
plan-mode comparison, made before any live scoring, of the new plans with the November plans of
the same instrument.
Date: 2026-12-16. Author: Claude preparation agent for the 2026-12-16q VP scoring."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

sys.dont_write_bytecode = True
HEADER = re.compile(rb"\nBEGIN ([A-Za-z0-9_.-]+) \((\d+) bytes; sha256 ([0-9a-f]{64})\)\n")
WITHHELD = "<withheld: record content>"


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def load(path):
    return json.loads(Path(path).read_text())


def shape(value, plan):
    """Replace the plan's run directory and repository root prefixes in a string."""
    if not isinstance(value, str):
        return value
    for prefix, name in ((plan["run_directory"], "RUN"), (plan["repo_root"], "ROOT")):
        if value == prefix or value.startswith(prefix + "/"):
            return name + value[len(prefix):]
    return value


def split_prompt(plan):
    """Return preamble bytes, descriptor object, segment list and trailing bytes."""
    raw = plan["prompt"].encode("utf-8")
    first = raw.index(b"\n{")  # preamble ends with a newline, then the sorted JSON descriptor
    end = raw.index(b"\n", first + 1)
    preamble = raw[:first + 1]
    descriptor = json.loads(raw[first + 1:end])
    position = end + 1
    segments = []
    while True:
        match = HEADER.match(raw, position)
        if match is None:
            break
        name, length, digest = match.group(1).decode(), int(match.group(2)), match.group(3).decode()
        body_start = match.end()
        body = raw[body_start:body_start + length]
        footer = b"\nEND " + name.encode() + b"\n"
        if raw[body_start + length:body_start + length + len(footer)] != footer:
            raise ValueError(f"segment {name} is not closed where its header says")
        segments.append({"name": name, "bytes": length, "header_sha256": digest,
                         "body_sha256": sha(body), "consistent": sha(body) == digest})
        position = body_start + length + len(footer)
    trailing = raw[position:]
    return preamble, descriptor, segments, trailing


def redact_descriptor(descriptor):
    copy = json.loads(json.dumps(descriptor))
    scope = copy.get("required_deterministic_fields", {}).get("evaluation_scope", {})
    for unit in scope.get("units", []):
        if "id" in unit:
            unit["id"] = WITHHELD
    return copy


def unit_ids(plan):
    return [unit.get("id") for unit in plan["deterministic_fields"]["evaluation_scope"]["units"]]


def summary(plan):
    preamble, descriptor, segments, trailing = split_prompt(plan)
    scope = plan["deterministic_fields"]["evaluation_scope"]
    self_checks = {
        "prompt_sha256_matches": sha(plan["prompt"].encode()) == plan["prompt_sha256"],
        # plan.json is written with sorted keys, so compare names as a set, not in order
        "segments_match_inputs": sorted(s["name"] for s in segments) == sorted(plan["inputs"]) and all(
            s["consistent"] and s["body_sha256"] == plan["inputs"][s["name"]]["sha256"] for s in segments),
        "descriptor_hashes_match_inputs": {k: v["sha256"] for k, v in descriptor["input_hashes"].items()}
        == {k: v["sha256"] for k, v in plan["inputs"].items()},
        "trailing_bytes": len(trailing),
    }
    return {
        "instrument": plan["instrument"], "identity": plan["identity"],
        "runner": shape(plan["runner"], plan), "runner_sha256": plan["runner_sha256"],
        "repo_root": plan["repo_root"], "run_directory": plan["run_directory"],
        "output": shape(plan["output"], plan),
        "inputs": {k: {"source": shape(v["source"], plan), "sha256": v["sha256"]} for k, v in plan["inputs"].items()},
        "definition_provenance": plan.get("definition_provenance"),
        "prompt_sha256": plan["prompt_sha256"], "prompt_bytes": len(plan["prompt"].encode()),
        "prompt_preamble_sha256": sha(preamble), "prompt_descriptor_sha256": sha(
            json.dumps(descriptor, sort_keys=True).encode()),
        "prompt_segments": segments,
        "deterministic_metadata": plan["deterministic_fields"]["metadata"],
        "evaluation_scope": {"policy": scope.get("policy"), "selection_policy": scope.get("selection_policy"),
                             "collection_metadata_inherited": scope.get("collection_metadata_inherited"),
                             "unit_paths": [u.get("path") for u in scope["units"]],
                             "unit_id_sha256": [sha(json.dumps(i).encode()) for i in unit_ids(plan)]},
        "applicability_context_sha256": sha(json.dumps(plan["deterministic_fields"]["applicability_context"],
                                                       sort_keys=True).encode()),
        "command": [shape(a, plan) for a in plan["command"]],
        "validation_command": [shape(a, plan) for a in plan["validation_command"]],
        "validation_cwd": shape(plan["validation_cwd"], plan), "validation_venv": plan["validation_venv"],
        "auth_file": plan["auth_file"],
        "validation_sha256": {shape(k, plan): v for k, v in plan["validation_sha256"].items()},
        "executable_sha256": plan["executable_sha256"], "requested": plan["requested"],
        "self_checks": self_checks,
    }


def diff(a, b, path=""):
    """List leaf differences between two JSON values; values are already redacted."""
    out = []
    if isinstance(a, dict) and isinstance(b, dict):
        for key in sorted(set(a) | set(b)):
            if key not in a or key not in b:
                out.append({"path": f"{path}.{key}", "new": a.get(key, "<absent>"), "baseline": b.get(key, "<absent>")})
            else:
                out.extend(diff(a[key], b[key], f"{path}.{key}"))
    elif isinstance(a, list) and isinstance(b, list) and len(a) == len(b) and not (
            a and isinstance(a[0], dict) and "header_sha256" in a[0]):
        for index, (x, y) in enumerate(zip(a, b)):
            out.extend(diff(x, y, f"{path}[{index}]"))
    elif a != b:
        out.append({"path": path, "new": a, "baseline": b})
    return out


def compare(new_plan, base_plan):
    new, base = summary(new_plan), summary(base_plan)
    _, new_descriptor, new_segments, _ = split_prompt(new_plan)
    _, base_descriptor, base_segments, _ = split_prompt(base_plan)
    segment_table = []
    for left, right in zip(new_segments, base_segments):
        segment_table.append({"name": left["name"], "same_name": left["name"] == right["name"],
                              "new_bytes": left["bytes"], "baseline_bytes": right["bytes"],
                              "new_sha256": left["body_sha256"], "baseline_sha256": right["body_sha256"],
                              "equal": left["body_sha256"] == right["body_sha256"]})
    ids_equal = unit_ids(new_plan) == unit_ids(base_plan)
    differences = [d for d in diff({k: v for k, v in new.items() if k != "prompt_segments"},
                                   {k: v for k, v in base.items() if k != "prompt_segments"})]
    for d in differences:
        if d["path"].startswith(".evaluation_scope.unit_id_sha256"):
            d["new"] = d["baseline"] = WITHHELD + " (ids differ)"
    descriptor_diff = diff(redact_descriptor(new_descriptor), redact_descriptor(base_descriptor))
    return {"new": new, "baseline": base, "segment_table": segment_table, "unit_ids_equal": ids_equal,
            "differences": differences, "descriptor_differences": descriptor_diff,
            "preamble_equal": new["prompt_preamble_sha256"] == base["prompt_preamble_sha256"]}


def receipt_versions(path):
    receipt = load(path)
    logs = (receipt.get("evaluation_model") or {}).get("session_logs") or []
    return {"receipt": str(path), "status": receipt.get("status"),
            "cli_versions": sorted({entry.get("cli_version") for entry in logs if isinstance(entry, dict)} - {None}),
            "observed_model": (receipt.get("evaluation_model") or {}).get("name"),
            "codex_started_utc": receipt.get("codex_started_utc"), "codex_finished_utc": receipt.get("codex_finished_utc")}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pair", nargs=2, action="append", default=[], metavar=("NEW", "BASELINE"))
    parser.add_argument("--receipt", action="append", default=[])
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    report = {"pairs": [], "receipts": [receipt_versions(p) for p in args.receipt]}
    for new_path, base_path in args.pair:
        result = compare(load(new_path), load(base_path))
        result.update(new_plan=str(new_path), baseline_plan=str(base_path),
                      new_plan_file_sha256=sha(Path(new_path).read_bytes()),
                      baseline_plan_file_sha256=sha(Path(base_path).read_bytes()))
        report["pairs"].append(result)
        print(f"== {Path(new_path).name}  vs  {base_path}")
        print(f"   new prompt {result['new']['prompt_sha256']}  baseline prompt {result['baseline']['prompt_sha256']}")
        print(f"   self-checks new {result['new']['self_checks']}  baseline {result['baseline']['self_checks']}")
        print(f"   preamble equal {result['preamble_equal']}; unit ids equal {result['unit_ids_equal']}")
        for row in result["segment_table"]:
            print(f"   segment {row['name']:<24} equal={row['equal']!s:<5} new {row['new_bytes']:>7}B {row['new_sha256'][:16]}"
                  f"  baseline {row['baseline_bytes']:>7}B {row['baseline_sha256'][:16]}")
        for d in result["differences"]:
            print(f"   differs {d['path']}: new={json.dumps(d['new'])[:160]} baseline={json.dumps(d['baseline'])[:160]}")
        for d in result["descriptor_differences"]:
            print(f"   descriptor differs {d['path']}: new={json.dumps(d['new'])[:120]} baseline={json.dumps(d['baseline'])[:120]}")
    for row in report["receipts"]:
        print(f"receipt {row['receipt']}: {row['status']} cli {row['cli_versions']} model {row['observed_model']}"
              f" {row['codex_started_utc']} -> {row['codex_finished_utc']}")
    out = Path(args.out)
    with out.open("x") as handle:
        handle.write(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(f"report: {out} sha256 {sha(out.read_bytes())}")


if __name__ == "__main__":
    main()
