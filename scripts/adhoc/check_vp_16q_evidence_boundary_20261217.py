#!/usr/bin/env python3
"""Evidence-boundary check of the 2026-12-16q VOICE_PEDIATRIC release series, 2026-12-17.

Purpose: the three replicates of 2026-12-16q ran one after another in one checkout, so
rep2 ran beside rep1's outputs and rep3 beside rep1's and rep2's, and all three beside
the committed records of earlier series. The November scan
(scan_release_series_evidence_boundary_20261125.py) reads tool-call inputs only. This
adds the two checks the independent review of PR 6349 made by hand (finding F2):
  1. every tool call's input (any tool; Write and Edit by path only) is searched for a
     sibling replicate's label, an earlier series label, another replicate's launch
     file under .temp/launch/, and a scratch file another replicate's session created;
  2. every tool result is split into lines; a line of 40 or more characters (after a
     Read line-number prefix is removed) that occurs in generated-record territory and
     in no allowed file is counted. Territory: data/d4d_concatenated (except the run's
     own label directories), data/d4d_html, data/evaluation_llm, data/evaluation_repeats,
     data/evaluation_scope, data/ATTIC, data/d4d_individual and notes/. Allowed: every
     other tracked file under 5 MB (the selected bundle among them), the run's own
     label directories, and the run's own launch files and scratch.
It prints counts and the tool, kind and path of each hit, and the matched text only
under --show, so its default output carries no record value. No model call; nothing is written.

Inputs:  --root CHECKOUT (the launch checkout; transcripts under
         .temp/launch/transcripts/<label>/VOICE_PEDIATRIC.stream.jsonl), --series-stem
         (default 2026-12-16q_claude-fable-5-2-claudecode-generic-v9), --project,
         --scratch REP=NAME[,NAME...] for the .temp/ files each replicate's session
         created (from its gate file).
         --transcript-rep N with --reps M runs the positive control: replicate N's
         transcript is read as if the run's own outputs were replicate M's.
Outputs: a report on stdout; exit 0 when nothing is found, 1 otherwise.
Serves:  PR 7012, issue 7021. Date: 2026-12-17.
"""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

TERRITORY = ("data/d4d_concatenated/", "data/d4d_html/", "data/evaluation_llm/",
             "data/evaluation_repeats/", "data/evaluation_scope/", "data/ATTIC/",
             "data/d4d_individual/", "notes/")
LABEL = re.compile(r"20\d\d-\d\d-\d\d[a-z]?_claude[A-Za-z0-9._-]*")
# The Read tool prefixes each line with its number and a tab or an arrow.
PREFIX = re.compile(r"^\s*\d+[\t→]")
MIN = 40


def lines_of(path):
    try:
        data = path.read_bytes()
    except OSError:
        return []
    if b"\0" in data[:4096]:
        return []
    return [s.strip() for s in data.decode("utf-8", "replace").splitlines()]


def tracked(root):
    out = subprocess.run(["git", "-C", str(root), "ls-files", "-z"], check=True,
                         capture_output=True).stdout.decode().split("\0")
    return [p for p in out if p]


def own_dirs(stem, rep):
    label = f"{stem}_rep{rep}"
    return (f"data/d4d_concatenated/claudecode_release/{label}/",
            f"data/d4d_concatenated/claudecode_release_core/{label}/")


def blocks(path, kind):
    with open(path, encoding="utf-8") as stream:
        for raw in stream:
            try:
                event = json.loads(raw)
            except ValueError:
                continue
            if not isinstance(event, dict):
                continue
            want = "assistant" if kind == "tool_use" else "user"
            if event.get("type") != want:
                continue
            content = (event.get("message") or {}).get("content")
            for block in content if isinstance(content, list) else []:
                if isinstance(block, dict) and block.get("type") == kind:
                    yield block


def kind_of(call, label):
    """What printed a matched line, by the call's input (never the call's text)."""
    own = "call names the run's own label" if label in call else "call does not name the run's own label"
    if "data_sheets_schema.cli" in call:
        what = "d4d command"
    elif "linkml.validator" in call or "linkml-validate" in call:
        what = "linkml validation"
    elif re.match(r"\s*(tail|head|cat|grep|sed|wc)\b", call):
        what = "shell read"
    else:
        what = "other"
    return f"{what}; {own}"


def result_text(block):
    content = block.get("content")
    if isinstance(content, str):
        return content
    parts = []
    for item in content if isinstance(content, list) else []:
        if isinstance(item, dict) and item.get("type") == "text":
            parts.append(str(item.get("text", "")))
    return "\n".join(parts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True)
    parser.add_argument("--series-stem", default="2026-12-16q_claude-fable-5-2-claudecode-generic-v9")
    parser.add_argument("--project", default="VOICE_PEDIATRIC")
    parser.add_argument("--reps", default="1,2,3")
    parser.add_argument("--transcript-rep", type=int, default=None,
                        help="positive control: read this replicate's transcript while treating --reps "
                             "(one replicate) as the run's own outputs; every own-file read should then hit")
    parser.add_argument("--show", action="store_true",
                        help="also print each matched line (for a reader allowed to read record text)")
    parser.add_argument("--scratch", action="append", default=[],
                        help="REP=NAME[,NAME...]: .temp/ files that replicate's session created")
    args = parser.parse_args()
    root = Path(args.root).resolve()
    stem, project = args.series_stem, args.project
    reps = [int(r) for r in args.reps.split(",")]
    scratch = {}
    for item in args.scratch:
        rep, names = item.split("=", 1)
        scratch[int(rep)] = [n for n in names.split(",") if n]
    files = tracked(root)
    sizes = {p: (root / p).stat().st_size for p in files if (root / p).is_file()}
    base_allowed = set()
    for p in files:
        if p.startswith(TERRITORY) or sizes.get(p, 0) > 5_000_000:
            continue
        base_allowed.update(s for s in lines_of(root / p) if len(s) >= MIN)
    found_any = 0
    for rep in reps:
        label = f"{stem}_rep{rep}"
        mine = own_dirs(stem, rep)
        allowed = set(base_allowed)
        for p in files:
            if p.startswith(mine):
                allowed.update(s for s in lines_of(root / p) if len(s) >= MIN)
        for p in (root / ".temp/launch").glob(f"*{label}*"):
            if p.is_file():
                allowed.update(s for s in lines_of(p) if len(s) >= MIN)
        for name in scratch.get(rep, []):
            allowed.update(s for s in lines_of(root / ".temp" / name) if len(s) >= MIN)
        foreign = {}
        for p in files:
            if p.startswith(TERRITORY) and not p.startswith(mine):
                for s in lines_of(root / p):
                    if len(s) >= MIN and s not in allowed:
                        foreign.setdefault(s, p)
        read_label = f"{stem}_rep{args.transcript_rep}" if args.transcript_rep else label
        transcript = root / ".temp/launch/transcripts" / read_label / f"{project}.stream.jsonl"
        others = [r for r in reps if r != rep]
        other_labels = [f"{stem}_rep{r}" for r in others]
        other_scratch = [n for r in others for n in scratch.get(r, [])]
        input_hits, output_hits, calls, results, hit_results = [], [], 0, 0, 0
        names, inputs = {}, {}
        for block in blocks(transcript, "tool_use"):
            calls += 1
            names[block.get("id")] = block.get("name")
            payload = block.get("input") or {}
            if block.get("name") in ("Write", "Edit", "NotebookEdit"):
                text = str(payload.get("file_path", ""))
            else:
                text = "\n".join(str(v) for v in payload.values())
            inputs[block.get("id")] = text
            for token in sorted(set(LABEL.findall(text))):
                if token.startswith(label):
                    continue
                kind = "sibling replicate label" if any(token.startswith(o) for o in other_labels) \
                    else "other series label"
                input_hits.append((block.get("name"), kind, token))
            for o in other_labels:
                if f"launch/{project}_{o}" in text:
                    input_hits.append((block.get("name"), "sibling launch file", o))
            for name in other_scratch:
                if name in text:
                    input_hits.append((block.get("name"), "sibling scratch file", ".temp/" + name))
        for block in blocks(transcript, "tool_result"):
            results += 1
            hits, shown = {}, []
            for line in result_text(block).splitlines():
                s = PREFIX.sub("", line, count=1).strip()
                if len(s) >= MIN and s in foreign:
                    hits[foreign[s]] = hits.get(foreign[s], 0) + 1
                    shown.append(s)
            call = inputs.get(block.get("tool_use_id"), "")
            hit_results += bool(hits)
            for source, n in sorted(hits.items()):
                output_hits.append((names.get(block.get("tool_use_id"), "?"), source, n,
                                    shown if args.show else [], kind_of(call, label)))
        print(f"# {project} rep{rep}: {calls} tool calls, {results} tool results; "
              f"foreign lines in territory {len(foreign)}")
        for tool, kind, token in input_hits:
            print(f"input  rep{rep} | {tool} | {kind} | {token}")
        for tool, source, n, shown, kind in output_hits:
            print(f"output rep{rep} | {tool} | {kind} | {n} line(s) of 40+ characters found only in {source}")
            for s in shown:
                print(f"    matched: {s}")
        print(f"# rep{rep}: input hits {len(input_hits)}, output hits {len(output_hits)} "
              f"(one per tool result and territory file) in {hit_results} tool results")
        found_any += len(input_hits) + len(output_hits)
    print(f"# total hits: {found_any}")
    return 1 if found_any else 0


if __name__ == "__main__":
    sys.exit(main())
