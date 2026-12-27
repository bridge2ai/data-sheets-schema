"""Write corrected copies of the proposal files: who found each point, and a note without an operator's instruction (issue 7229).

Inputs: IN.json OUT.json INDEX=FOUND_BY ... [--drop-last-sentence INDEX]. Outputs: OUT.json; prints no note and no record text.
Date: 2026-12-27.
"""
import json
import re
import sys
from pathlib import Path

args = sys.argv[1:]
drop = None
if "--drop-last-sentence" in args:
    at = args.index("--drop-last-sentence")
    drop = int(args[at + 1])
    del args[at:at + 2]
edits = json.loads(Path(args[0]).read_text(encoding="utf-8"))
for item in args[2:]:
    index, found_by = item.split("=", 1)
    edits[int(index)]["found_by"] = found_by
if drop is not None:
    parts = re.split(r"(?<=[.!?])\s+", edits[drop]["note"].strip())
    print("note:", len(parts), "sentences; the last starts with", repr(" ".join(parts[-1].split()[:3])), "and has", len(parts[-1].split()), "words")
    edits[drop]["note"] = " ".join(parts[:-1])
Path(args[1]).write_text(json.dumps(edits, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
print([(e["issue"], e["path"], e["found_by"], len(e["note"].split())) for e in edits])
