"""Ask the correction command to edit one value of a saved record and report whether core refuses it (issue 7223).

Purpose: show that a core entry which is another entry than the full record's is refused, and nothing is written.
Inputs: METHOD LABEL PROJECT PATH, run in a throwaway clone. The whole value (for a list its first member) is
  the text to replace; no text of the record is printed, only the reason with quoted text left out.
Outputs: exit code, reason and whether the three files kept their bytes. Date: 2026-12-27.
"""
import hashlib
import sys
from pathlib import Path

import yaml
from click.testing import CliRunner

from data_sheets_schema.cli.review import review
from data_sheets_schema.receipts import _resolve_value

method, label, project, path = sys.argv[1:5]
base = Path("data/d4d_concatenated")
files = [base / method / label / f"{project}_d4d.yaml", base / f"{method}_core" / label / f"{project}_d4d_core.yaml",
         base / f"{method}_core" / label / f"{project}_provenance.yaml"]
value = _resolve_value(yaml.safe_load(files[0].read_text(encoding="utf-8")), path)[1]
value = value[0] if isinstance(value, list) else value
before = [hashlib.sha256(f.read_bytes()).hexdigest() for f in files]
out = CliRunner().invoke(review, ["disposition", "--method", method, "--label", label, "--project", project,
                                  "--issue", "7223", "--found-by", "trial", "--disposition", "amend", "--note", "trial",
                                  "--path", path, "--replace", str(value), "--with", "Trial value", "--execute"])
reason = [line for line in out.output.splitlines() if line.startswith("Error")]
same = before == [hashlib.sha256(f.read_bytes()).hexdigest() for f in files]
print(path, "| exit", out.exit_code, "| files unchanged:", same, "|", " ".join(reason).replace(str(value), "<value>"))
