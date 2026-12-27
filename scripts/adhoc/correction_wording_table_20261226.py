#!/usr/bin/env python3
"""Write the old and the new wording of logged corrections side by side, for a pull request text.

Purpose: pull requests for issues 7188, 7173 and 7187. Reads the log entries (`dispositions`) of one provenance
record and writes a Markdown section; prints only counts, so the person who runs it need not see record text.
Inputs: run at a checkout's root. argv: PROVENANCE_FILE OUTPUT_FILE. Outputs: OUTPUT_FILE. Date: 2026-12-26.
"""
import re
import sys
from pathlib import Path

import yaml

log = yaml.safe_load(Path(sys.argv[1]).read_text(encoding="utf-8")).get("dispositions") or []
out = []
for n, e in enumerate(log, 1):
    assert e["disposition"] == "amend" and set(e["files"]) == {"full", "core"}, n
    old, new = (re.sub(r"\s+", " ", e[k]).strip() for k in ("replace", "with"))
    out += [f"**{n}. `{e['path']}`** (#{e['finding']['issue']})", "", f"- Old: {old}", f"- New: {new}", ""]
text = "\n".join(out)
Path(sys.argv[2]).write_text(text, encoding="utf-8")
print(len(log), "corrections |", len(text), "characters | at signs", text.count("@"), "| backticks odd", text.count("`") % 2)
