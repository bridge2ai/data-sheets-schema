#!/usr/bin/env python3
"""List the .temp/ scratch and label-output basenames that real release sessions touched.

Purpose: derive, from finished stream-json transcripts, which file names directly in .temp/ and in the
label's output directories (data/d4d_concatenated/<method>[_core]/<label>/) each session's tool calls
named, so the transcript gate's per-project allowlist (exact basenames) is taken from what real sessions
did and not guessed. Only path-shaped tokens are printed: the path fields of file tools (file_path, path,
notebook_path, glob, pattern) and, from a Bash command, the whitespace/quote-delimited tokens that contain
".temp" or "d4d_concatenated" (reduced to the part from that marker on). No Write/Edit content and no tool
result is read or printed. With --commands TEXT it also prints each Bash command containing TEXT, cut to
300 characters: a model-written command, which can include a here-document body; that output is meant
for the terminal and is not written to --out.
Inputs: --case REP TRANSCRIPT_DIR (repeatable; transcripts are <PROJECT>.stream.jsonl), --projects.
Output: one block per transcript on stdout (or --out): tool, field and the path token, with a count.
Serves: PR 6666 review 7, issues 6741 and 6742. 2026-12-09.
"""

import argparse
import collections
import json
import re
from pathlib import Path

MARK = re.compile(r"(?i)(\.temp/[^\s'\"`;|&<>()]*|d4d_concatenated/[^\s'\"`;|&<>()]*)")


def tokens(stream):
    seen = collections.Counter()
    for line in open(stream, errors="replace"):
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if not isinstance(event, dict) or event.get("type") != "assistant":
            continue
        for block in (event.get("message") or {}).get("content") or []:
            if not isinstance(block, dict) or block.get("type") != "tool_use":
                continue
            name = block.get("name") or ""
            args = block.get("input") if isinstance(block.get("input"), dict) else {}
            if name == "Bash":
                for match in MARK.findall(str(args.get("command") or "")):
                    seen[(name, "command", match[:200])] += 1
                continue
            for key in ("file_path", "path", "notebook_path", "glob", "pattern"):
                if key == "pattern" and name == "Grep":
                    continue
                value = args.get(key)
                if value is None:
                    continue
                for match in MARK.findall(str(value)):
                    seen[(name, key, match[:200])] += 1
    return seen


def commands(stream, text):
    found = []
    for line in open(stream, errors="replace"):
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if not isinstance(event, dict) or event.get("type") != "assistant":
            continue
        for block in (event.get("message") or {}).get("content") or []:
            if isinstance(block, dict) and block.get("type") == "tool_use" and block.get("name") == "Bash":
                command = str((block.get("input") or {}).get("command") or "")
                if text in command:
                    found.append(" ".join(command.split())[:300])
    return found


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--case", nargs=2, action="append", metavar=("REP", "TRANSCRIPT_DIR"), required=True)
    parser.add_argument("--projects", nargs="+", required=True)
    parser.add_argument("--out", default=None)
    parser.add_argument("--commands", default=None, metavar="TEXT",
                        help="also print, cut to 300 characters, each Bash command that contains TEXT (model-written"
                             " commands only; no tool result or Write/Edit content)")
    args = parser.parse_args()
    blocks, shown = [], []
    for rep, directory in args.case:
        label = Path(directory).name
        for project in args.projects:
            stream = Path(directory) / (project + ".stream.jsonl")
            if not stream.is_file():
                blocks.append("%s %s: transcript missing" % (project, rep))
                continue
            rows = ["%s %s  label %s" % (project, rep, label)]
            for (name, key, value), n in sorted(tokens(stream).items()):
                rows.append("  %-6s %-9s %3d  %s" % (name, key, n, value))
            blocks.append("\n".join(rows))
            if args.commands:
                shown.append("\n".join([rows[0]] + ["  command: " + c for c in commands(stream, args.commands)]))
    text = "\n\n".join(blocks) + "\n"
    if args.out:
        Path(args.out).write_text(text)
    print(text)
    if shown:
        print("\n\n".join(shown))


if __name__ == "__main__":
    main()
