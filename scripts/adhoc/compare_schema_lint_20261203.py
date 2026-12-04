#!/usr/bin/env python3
"""Compare linkml-lint findings of every schema source file with an earlier commit, 2026-12-03.

Purpose: `make lint-modules` stops at the first module with warnings, so it cannot show whether a
change adds findings elsewhere. This lints each D4D module and both entry points at both commits.
Inputs: argv[1], the earlier commit; the checkout it is run from (repository root).
Outputs: on stdout, findings present on one side only and the totals. About two minutes. Reads only.
"""
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

SCHEMA = Path("src/data_sheets_schema/schema")
LINT = Path(sys.executable).parent / "linkml-lint"


def findings(path):
    out = subprocess.run([LINT, path], capture_output=True, text=True).stdout
    return Counter(line.strip() for line in out.splitlines() if line.lstrip().startswith(("warning", "error")))


totals = Counter()
files = [*sorted(SCHEMA.glob("D4D_*.yaml")), SCHEMA / "data_sheets_schema.yaml", SCHEMA / "data_sheets_schema_core.yaml"]
with tempfile.TemporaryDirectory() as folder:
    for path in files:
        before = Path(folder) / path.name
        before.write_bytes(subprocess.check_output(["git", "show", f"{sys.argv[1]}:{path}"]))
        old, new = findings(before), findings(path)
        totals.update(before=sum(old.values()), now=sum(new.values()))
        for sign, only in (("-", old - new), ("+", new - old)):
            for text in only.elements():
                print(sign, path.name, text)
print(len(files), "files;", totals["before"], "findings before,", totals["now"], "now")
