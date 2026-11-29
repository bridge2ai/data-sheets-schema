"""Run the genuine prepared verifier with issue 6453's synthetic test inputs.

Purpose: preserve a fresh isolated interpreter while mounting the same small
installed-dependency and schema inputs as the admission failure test.
Inputs: existing installation and schema paths, plus the unchanged canonical
verifier request on stdin. Output: the genuine verifier's canonical stdout.
Issue: 6453. Date: 2026-11-29. No fixture file is created or rewritten here.
"""
from pathlib import Path
import sys
from types import SimpleNamespace


def main():
    if len(sys.argv) != 3 or not sys.flags.isolated or not sys.dont_write_bytecode:
        raise ValueError('fixture verifier requires -I -B and installation/schema paths')
    root = Path(__file__).resolve().parents[2]
    selected = (root / 'src').resolve()
    installation, schema = (Path(value).resolve() for value in sys.argv[1:])
    if not installation.is_dir() or not schema.is_file():
        raise ValueError('fixture verifier inputs must already exist')
    if 'data_sheets_schema' in sys.modules:
        raise ValueError('fixture verifier requires an unimported package')
    # A shared venv may expose another editable worktree. Select this worktree
    # before the first import; the production package-root guard still runs.
    paths = [entry for entry in sys.path
             if not (Path(entry) / 'data_sheets_schema').is_dir()
             and Path(entry).resolve() != root]
    sys.path[:] = [str(selected), str(root), *paths]
    from tests.utils.native_small_environment import mount_small_environment
    # These bindings live only in this fresh interpreter; normal process exit
    # owns their cleanup. Mounting does not change any captured input bytes.
    mount_small_environment(SimpleNamespace(setattr=setattr), installation, schema=schema)
    from data_sheets_schema.native_prepared_verifier import main as verify_main
    verify_main()


if __name__ == '__main__':
    main()
