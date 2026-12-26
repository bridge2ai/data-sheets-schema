#!/usr/bin/env python3
"""Check on real records that `d4d review disposition` refuses an edit when core holds the value only elsewhere.

Purpose: finding B1 of the second review of PR 7208. Takes one word of the value at the path, so no record text is
needed here or printed; prints the command's outcome (slots and counts) and whether any file changed.
Inputs: run at a scratch clone's root with PYTHONPATH at its src. argv: METHOD LABEL PROJECT PATH.
Outputs: none if the command refuses, as expected; use a scratch clone, because it runs with --execute.
Date: 2026-12-26.
"""
import hashlib
import re
import sys
from pathlib import Path

import yaml
from click.testing import CliRunner

from data_sheets_schema.cli.review import review
from data_sheets_schema.receipts import _resolve_value

method, label, project, path = sys.argv[1:]
base = Path("data/d4d_concatenated")
dirs = [base / method / label, base / f"{method}_core" / label]


def digest():
    return {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for d in dirs for p in d.rglob("*") if p.is_file()}


value = str(_resolve_value(yaml.safe_load((dirs[0] / f"{project}_d4d.yaml").read_text(encoding="utf-8")), path)[1])
word = next(w for w in re.findall(r"[A-Za-z]{5,}", value) if value.count(w) == 1)
before = digest()
out = CliRunner().invoke(review, ["disposition", "--method", method, "--label", label, "--project", project,
                                  "--issue", "1", "--found-by", "trial", "--note", "trial", "--disposition", "amend",
                                  "--path", path, "--replace", word, "--with", word + "x", "--execute"])
print(out.output.replace(word, "<word>"), "exit", out.exit_code, "| files changed:", before != digest())
