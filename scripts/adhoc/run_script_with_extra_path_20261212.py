"""Run a Python script with one extra import directory first on sys.path.

Purpose: run the benchmark v2 case runner under another interpreter that has no PyYAML installed, by putting a
  directory holding a copy of PyYAML's pure-Python files first on the path (nothing is installed).
Inputs: <dir> <script> [script args...]; run with the target interpreter and -I.
Outputs: whatever the script writes.
Serves: issue 6885 (the verifier's Python requirement), the follow-up PR to #6781: the 144 fixture cases were run
  this way under CPython 3.10.16 with PyYAML 6.0.2's pure-Python files.
Date: 2026-12-12.
"""

import runpy
import sys

sys.path.insert(0, sys.argv[1])
script = sys.argv[2]
sys.argv = [script] + sys.argv[3:]
runpy.run_path(script, run_name="__main__")
