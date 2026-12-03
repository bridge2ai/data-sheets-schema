#!/usr/bin/env python3
"""Scan one commit with the specificity scanner, as the D128 gate does (PR 6510), 2026-12-02.

Purpose: to classify what PR 6510 changes in the scanner's arrays, a scan of main is needed
beside the scan of the candidate. This exports the gate's scan paths at a commit with the
gate's own exporter (scripts/adhoc/native_u5_inputs_20261108.py), runs the scanner taken
from that export with the gate's own scan() (tests/test_native_d128_scanner_comparison.py),
and leaves scan.json under the output directory. It changes nothing in the repository and
does not move HEAD.
Inputs: argv[1], a full commit id; argv[2], an output directory that does not exist yet
(outside the repository). Run from the repository root.
Outputs: <output>/exports/... (the export), <output>/scan/scan.json and run.json; one line
of JSON on stdout with the counts of the three arrays and their digests.
"""
import hashlib
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path.cwd()))

from scripts.adhoc import native_u5_inputs_20261108 as inputs  # noqa: E402
from tests.test_native_d128_scanner_comparison import ARRAYS, SKILL, complete_arrays, digest, scan  # noqa: E402


def main():
    commit, output = sys.argv[1], Path(sys.argv[2]).resolve()
    output.mkdir(parents=True)
    exports = output / 'exports'
    exports.mkdir()
    inputs.SCRATCH = exports
    label = 'scanner-candidate-' + commit[:9]
    inputs.materialize(label, commit, inputs.BASE_SCAN_PATHS)
    tree, manifest = inputs.checked_scanner_input(label, commit)
    tool = tree / SKILL / 'scan.py'
    names = inputs.git('ls-tree', '-r', '--name-only', commit, '--', SKILL).decode().splitlines()
    assets = {name: hashlib.sha256((tree / name).read_bytes()).hexdigest() for name in names}
    run = scan(tree, manifest, tool, assets, output / 'scan')
    arrays = complete_arrays(run)
    print(json.dumps({'commit': commit, 'counts': {name: len(arrays[name]) for name in ARRAYS},
                      'sha256': {name: digest(arrays[name]) for name in ARRAYS}}))


if __name__ == '__main__':
    main()
