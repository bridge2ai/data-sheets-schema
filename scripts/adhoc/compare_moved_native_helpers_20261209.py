# Purpose: check that every top-level definition moved from native_execution.py (base commit)
#   into native_shared_execution_support.py is byte-identical in source text to the base.
# Inputs: git object BASE:src/data_sheets_schema/native_execution.py and the working-tree
#   src/data_sheets_schema/native_shared_execution_support.py (run from the repository root).
# Output: one line per moved definition (SAME/DIFFERENT/MISSING); exit 1 on any difference.
# Serves: #6618 (retire v1 native residue), #6703 (PR 6698 review 1). Date: 2026-12-09.
import ast
import subprocess
import sys

BASE = sys.argv[1] if len(sys.argv) > 1 else '3520b5664'
OLD_PATH = 'src/data_sheets_schema/native_execution.py'
NEW_PATH = 'src/data_sheets_schema/native_shared_execution_support.py'


def definitions(text):
    out = {}
    for node in ast.parse(text).body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names = [node.name]
        elif isinstance(node, ast.Assign):
            names = [t.id for t in node.targets if isinstance(t, ast.Name)]
        else:
            continue
        # include decorators (lineno of a decorated def starts at the def line)
        start = min([node.lineno] + [d.lineno for d in getattr(node, 'decorator_list', [])])
        segment = '\n'.join(text.splitlines()[start - 1:node.end_lineno])
        for name in names:
            out[name] = segment
    return out


old = definitions(subprocess.run(['git', 'show', f'{BASE}:{OLD_PATH}'], capture_output=True,
                                 text=True, check=True).stdout)
new = definitions(open(NEW_PATH, encoding='utf-8').read())
# #6725: the seven moved names must exist on both sides, and the destination must hold exactly them.
EXPECTED = {'UNASSESSED', '_mkdir_durable', '_now', '_platform', '_probe_runtime', '_signals',
            'expected_runtime_observation'}
bad = 0
for name in sorted(EXPECTED - set(old)):
    print(f'MISSING-IN-BASE   {name}')
    bad += 1
for name in sorted(EXPECTED - set(new)):
    print(f'MISSING-IN-NEW    {name}')
    bad += 1
for name in sorted(set(new) - EXPECTED):
    print(f'EXTRA-IN-NEW      {name}')
    bad += 1
for name in sorted(EXPECTED & set(old) & set(new)):
    same = old[name] == new[name]
    bad += not same
    print(f"{'SAME' if same else 'DIFFERENT':10} {name}")
sys.exit(1 if bad else 0)
