#!/usr/bin/env python3
"""Print where data_sheets_schema is imported from in this checkout (issue 6502), 2026-12-01.

Purpose: tell an environment cause from a code cause when native-arm tests refuse with
"own distribution exclusion requires the exact pinned project namespace", or when
scripts/adhoc/check_synapse_collection_isolation_20261112.py reports
source_origins_verified false. Both require the package to be imported from this checkout
alone. In a second worktree that shares a virtual environment whose editable install points
at another checkout, the package has two locations.
Inputs: none; run with -P -B from the checkout root, with the same PYTHONPATH as the tests.
Outputs: the package's locations, relative to this checkout where they are inside it, and
whether there is exactly one, this checkout's. Reads only.
"""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]


def shown(path):
    path = Path(path).resolve()
    return str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else f'<outside this checkout>/{path.name}'


def main():
    local = [str(ROOT), str(ROOT / 'src')]
    sys.path[:] = local + [value for value in sys.path if value not in local]
    import data_sheets_schema
    locations = [Path(value).resolve() for value in data_sheets_schema.__path__]
    print('package locations:', [shown(value) for value in locations])
    print('only this checkout:', set(locations) == {ROOT / 'src/data_sheets_schema'})


if __name__ == '__main__':
    main()
