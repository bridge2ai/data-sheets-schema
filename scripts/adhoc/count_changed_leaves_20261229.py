#!/usr/bin/env python3
"""List which leaves of a record differ between a git ref and the working tree, without printing any value.

Purpose: show that logged corrections changed only the named slots (issues 7236 and 7249).
Inputs: argv REF PATH...; run at the checkout's root. An empty list or object counts as a leaf, and a
value that changes only its type (1 to "1") counts as changed.
Outputs: per file the changed leaf paths with word counts before and after, and the sha256 (16
characters) of the file now; exit 2 without a ref and a path. Date: 2026-12-29.
"""
import hashlib
import subprocess
import sys

import yaml


def leaves(node, path=''):
    if isinstance(node, dict) and node:
        for k, v in node.items():
            yield from leaves(v, f'{path}.{k}' if path else str(k))
    elif isinstance(node, list) and node:
        for i, v in enumerate(node):
            yield from leaves(v, f'{path}[{i}]')
    else:
        yield path, node


def differ(a, b):
    return type(a) is not type(b) or a != b


def main():
    if len(sys.argv) < 3:
        print(__doc__, file=sys.stderr)
        return 2
    ref = sys.argv[1]
    for p in sys.argv[2:]:
        shown = subprocess.run(['git', 'show', f'{ref}:{p}'], check=True, capture_output=True).stdout
        with open(p, 'rb') as handle:
            raw = handle.read()
        old, new = dict(leaves(yaml.safe_load(shown))), dict(leaves(yaml.safe_load(raw)))
        changed = [k for k in old if k in new and differ(old[k], new[k])]
        print(p.split('/')[-1], 'leaves', len(old), len(new), 'added', len(new.keys() - old.keys()),
              'removed', len(old.keys() - new.keys()),
              'changed', [(k, len(str(old[k]).split()), len(str(new[k]).split())) for k in changed],
              hashlib.sha256(raw).hexdigest()[:16])
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
