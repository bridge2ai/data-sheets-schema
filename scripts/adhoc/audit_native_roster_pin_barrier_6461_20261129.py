#!/usr/bin/env python3
"""Issue 6461, 2026-11-29: inspect the roster's scanner barrier without edits.

Inputs: this worktree's scanner and registration source. Outputs: fresh JSON
receipt. Execute only the scanner's two pure AST comparison helpers, then pass
in-memory copies containing each requested roster addition. No registration,
scanner, fixture, launch record or source pin is modified; no provider runs.
"""
import argparse
import ast
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parents[2]
SCANNER = '.claude/skills/d4d-generation-specificity-audit/scan.py'
REGISTRATION = 'src/data_sheets_schema/native_execution_registration_v2.py'
CHANGES = {
    '6457': ('_COMMON_CHECKS', 'Python 3.12 / first-scoring replacement signals'),
    '6455': ('_LONG_CHECKS', 'Python 3.12 / native case native-public-stalled-admission'),
}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    if output.exists():
        parser.error('receipt path must be fresh')
    raw = {name: (ROOT / name).read_bytes() for name in (SCANNER, REGISTRATION)}
    scanner_tree = ast.parse(raw[SCANNER])
    helper_names = {'_without_docstring', '_native_producer_module_matches'}
    helpers = [node for node in scanner_tree.body
               if isinstance(node, ast.FunctionDef) and node.name in helper_names]
    assert {node.name for node in helpers} == helper_names and len(helpers) == 2
    namespace = {'ast': ast}
    exec(compile(ast.Module(body=helpers, type_ignores=[]), str(ROOT / SCANNER), 'exec'), namespace)
    compare = namespace['_native_producer_module_matches']
    tree = ast.parse(raw[REGISTRATION])
    baseline = compare(tree, v3=True)
    assert baseline is True, 'unchanged registration must satisfy the existing scanner proof'
    additions = {}
    for pr, (constant, check) in CHANGES.items():
        candidate = deepcopy(tree)
        selected = [node for node in candidate.body if isinstance(node, ast.Assign)
                    and any(isinstance(target, ast.Name) and target.id == constant
                            for target in node.targets)]
        assert len(selected) == 1
        selected[0].value = ast.BinOp(left=selected[0].value, op=ast.Add(),
                                    right=ast.Tuple(elts=[ast.Constant(value=check)], ctx=ast.Load()))
        ast.fix_missing_locations(candidate)
        accepted = compare(candidate, v3=True)
        assert accepted is False, 'the current scanner unexpectedly accepts the new roster'
        additions[pr] = {'constant': constant, 'check': check,
                         'current_v3_scanner_accepts': accepted,
                         'production_bytes_written': False}
    assert all((ROOT / name).read_bytes() == value for name, value in raw.items())
    result = {'source_commit': subprocess.check_output(
        ['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True, timeout=20).strip(),
        'input_sha256': {name: sha(value) for name, value in raw.items()},
        'baseline_current_v3_scanner_accepts': baseline, 'additions': additions,
        'input_bytes_unchanged': True,
        'status': 'BLOCKED: either roster extension also requires a scanner-template change'}
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open('x') as stream:
        json.dump(result, stream, indent=2, sort_keys=True)
        stream.write('\n')
    print(json.dumps(result, sort_keys=True))


if __name__ == '__main__':
    main()
