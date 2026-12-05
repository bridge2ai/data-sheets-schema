#!/usr/bin/env python3
"""Run pytest with data_sheets_schema resolving to this checkout only, 2026-12-03.

Purpose: a second worktree that borrows the main checkout's environment sees two package paths,
because the environment's editable install adds the main checkout's src. Native-arm tests refuse
that ("exact pinned project namespace"). This drops the other src for pytest and for the processes
it starts. It changes no environment and no checkout.
Inputs: pytest arguments. Run from the repository root with the shared environment's python.
Outputs: pytest's own output and exit status.
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

FILTER = """\
import os, sys
own = os.environ["D4D_ONLY_SRC"]
sys.path[:] = [p for p in sys.path if os.path.realpath(p) == own
               or not (os.path.basename(p) == "src" and os.path.isdir(os.path.join(p, "data_sheets_schema")))]
"""
own = str((Path.cwd() / "src").resolve())
with tempfile.TemporaryDirectory() as folder:
    (Path(folder) / "sitecustomize.py").write_text(FILTER, encoding="utf-8")
    paths = [folder, own, *filter(None, [os.environ.get("PYTHONPATH")])]
    env = dict(os.environ, D4D_ONLY_SRC=own, PYTHONPATH=os.pathsep.join(paths))
    sys.exit(subprocess.run([sys.executable, "-m", "pytest", *sys.argv[1:]], env=env).returncode)
