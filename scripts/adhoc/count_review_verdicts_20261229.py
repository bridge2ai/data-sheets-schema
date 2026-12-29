#!/usr/bin/env python3
"""Count the verdicts of content reviews, without printing any evidence, value or quotation.

Purpose: compare the content reviews of a series (issue 7248). Inputs: review files (argv).
Outputs: per file the verdict counts by kind, the adverse rule and slot ids with the paths named for them, the
reviewer's model, time, instrument and pack hash as written there. Date: 2026-12-29.
"""
import collections
import sys
from pathlib import Path

import yaml

GOOD = {'followed', 'passed', 'supported', 'not_applicable', 'pass', 'ok', 'supports', 'confirmed', 'consistent'}
for name in sys.argv[1:]:
    p = Path(name)
    d = yaml.safe_load(p.read_text(encoding='utf-8'))
    print('==', p.parent.name[:11], p.parent.name[-4:], p.name, 'keys', sorted(d)[:14])
    print('  ', {k: str(d.get(k))[:40] for k in ('model', 'reviewed_at', 'instrument_sha256', 'pack_sha256') if k in d})
    for key, val in d.items():
        rows = val if isinstance(val, list) else list(val.values()) if isinstance(val, dict) else []
        rows = [r for r in rows if isinstance(r, dict) and 'verdict' in r]
        if rows:
            print('  ', key, dict(collections.Counter(str(r['verdict']) for r in rows)))
            for r in rows:
                if str(r['verdict']) not in GOOD:
                    print('     ', r.get('id') or r.get('rule') or r.get('item'), r['verdict'], r.get('slot') or r.get('path') or r.get('slot_path') or '')
