"""Keep one checkout's src on sys.path when a worktree shares the primary venv.

Purpose: the primary checkout's virtual environment installs this project in
editable mode through a .pth file that puts the primary checkout's src
directory on sys.path. src/data_sheets_schema has no __init__.py, so a second
worktree run with PYTHONPATH=<worktree>/src imports the package as a namespace
spanning both checkouts, and the native tests that pin the exact project
namespace refuse it ("own distribution exclusion requires the exact pinned
project namespace"). Python imports sitecustomize after the .pth files run, in
every interpreter that inherits PYTHONPATH (pytest, its xdist workers and test
subprocesses that keep the environment), so this module drops every other
sys.path entry that holds a data_sheets_schema directory.
Inputs: D4D_WORKTREE_SRC, the src directory to keep; without it this is a no-op.
Outputs: none; it edits sys.path only. A local test-harness shim, not used by CI.
Never place this directory on a CI PYTHONPATH: Python imports a sitecustomize
module from any sys.path entry at startup.
Serves: the Design B change (native cases on main/manual runs only), 2026-12-06.
Usage: PYTHONPATH=<wt>/scripts/adhoc/worktree_site_20261206:<wt>/src
       D4D_WORKTREE_SRC=<wt>/src python -m pytest ...
"""
import os
import sys
from pathlib import Path

_KEEP = os.environ.get("D4D_WORKTREE_SRC")
if _KEEP:
    _KEEP = Path(_KEEP).resolve()
    _kept = []
    for _entry in sys.path:
        try:
            _resolved = Path(_entry or ".").resolve()
        except OSError:
            _kept.append(_entry)
            continue
        if _resolved != _KEEP and (_resolved / "data_sheets_schema").is_dir():
            continue
        _kept.append(_entry)
    sys.path[:] = _kept
