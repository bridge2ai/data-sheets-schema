#!/usr/bin/env python3
"""List which leaves of a record differ between a git ref and the working tree, without printing any value.

Purpose: show that logged corrections changed only the named slots (issues 7236 and 7249).
Inputs: argv REF PATH...; run at the checkout's root. Outputs: per file the changed leaf paths with word counts
before and after, and the sha256 (16 characters) of the file now. Date: 2026-12-29.
"""
import hashlib
import subprocess
import sys

import yaml


def leaves(node, path=''):
    if isinstance(node, dict):
        for k, v in node.items():
            yield from leaves(v, f'{path}.{k}' if path else str(k))
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from leaves(v, f'{path}[{i}]')
    else:
        yield path, node


ref, paths = sys.argv[1], sys.argv[2:]
for p in paths:
    old = dict(leaves(yaml.safe_load(subprocess.run(['git', 'show', f'{ref}:{p}'], check=True, capture_output=True).stdout)))
    raw = open(p, 'rb').read()
    new = dict(leaves(yaml.safe_load(raw)))
    changed = [k for k in old if k in new and old[k] != new[k]]
    print(p.split('/')[-1], 'leaves', len(old), len(new), 'added', len(new.keys() - old.keys()), 'removed', len(old.keys() - new.keys()),
          'changed', [(k, len(str(old[k]).split()), len(str(new[k]).split())) for k in changed], hashlib.sha256(raw).hexdigest()[:16])
