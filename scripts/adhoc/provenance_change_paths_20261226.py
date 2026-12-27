#!/usr/bin/env python3
"""List which fields of a provenance record a correction changed, without printing any record text.

Purpose: check of the correction pull requests for issues 7173, 7187 and 7188.
Inputs: run at a checkout's root. argv: BASE_COMMIT PROVENANCE_FILE...
Outputs: one line per changed leaf outside `dispositions` (values are shown only when they are numbers, hashes,
true/false, dates or short tokens without a space), and the keys of each new log entry.
Date: 2026-12-26.
"""
import re
import subprocess
import sys
from pathlib import Path

import yaml


def leaves(node, at=""):
    if isinstance(node, dict):
        for k, v in node.items():
            yield from leaves(v, f"{at}.{k}" if at else str(k))
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from leaves(v, f"{at}[{i}]")
    else:
        yield at, node


def shown(v):
    s = str(v)
    return s[:44] if not isinstance(v, str) or re.fullmatch(r"\S{1,80}", s) else f"<text, {len(s)} characters>"


for f in sys.argv[2:]:
    old = yaml.safe_load(subprocess.run(["git", "show", f"{sys.argv[1]}:{f}"], capture_output=True, text=True, check=True).stdout)
    new = yaml.safe_load(Path(f).read_text(encoding="utf-8"))
    log_old, log_new = old.pop("dispositions", None) or [], new.pop("dispositions", None) or []
    a, b = dict(leaves(old)), dict(leaves(new))
    print("==", Path(f).name, "| log entries", len(log_old), "to", len(log_new))
    for k in sorted({*a, *b}):
        if a.get(k, "<none>") != b.get(k, "<none>"):
            print("  ", k, ":", shown(a.get(k, "<none>")), "->", shown(b.get(k, "<none>")))
    for e in log_new[len(log_old):]:
        print("   entry:", sorted(e), "| finding", e.get("finding", {}).get("issue"), "|", e.get("path"), "|",
              e.get("validation_after"), "| scores", len(e.get("evaluations_predating", [])), "| reviews", len(e.get("reviews_predating", [])))
