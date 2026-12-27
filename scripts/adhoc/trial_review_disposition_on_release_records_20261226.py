#!/usr/bin/env python3
"""Try `d4d review disposition --disposition amend --issue ...` on real release records in a throwaway clone.

Purpose: issue 7205. The command was written for API and agentic records; this shows what it does to a
release-runtime record (validation verdict, check blocks, evaluations it names) before a real correction.
It appends " (trial)" after the first words of one text value chosen by position, never printing any text.
Inputs: run in a scratch clone's root, with PYTHONPATH at the code under test; argv: METHOD LABEL PROJECT.
Outputs: value-free lines on stdout; the clone's records are changed. Never run it in a real checkout.
Date: 2026-12-26.
"""
import re
import sys
from pathlib import Path

import yaml
from click.testing import CliRunner

method, label, project = sys.argv[1:4]
if not Path.cwd().name.startswith('trial'):
    sys.exit('refused: not a trial clone')
from data_sheets_schema.backfill_checks import _split_header, record_paths  # noqa: E402
from data_sheets_schema.cli.review import review  # noqa: E402
from data_sheets_schema.receipts import populated_leaves  # noqa: E402

prov = Path('data/d4d_concatenated') / f'{method}_core' / label / f'{project}_provenance.yaml'
paths = record_paths(prov)
full, core = (paths[k].read_text(encoding='utf-8') for k in ('full', 'core'))


def load():
    return yaml.safe_load(_split_header(prov.read_text(encoding='utf-8'))[1])


def pick():
    for path, value in populated_leaves(yaml.safe_load(full)):
        if isinstance(value, str) and len(value.split()) > 12 and re.fullmatch(r"[\w ,.-]+", value):
            old = ' '.join(value.split()[:6])
            pattern = re.compile(r'\s+'.join(map(re.escape, old.split())))
            if len(pattern.findall(full)) == 1 and len(pattern.findall(core)) == 1:
                return path, old
    sys.exit('no suitable value')


before = load()
path, old = pick()
out = CliRunner().invoke(review, ['disposition', '--method', method, '--label', label, '--project', project,
                                  '--issue', '7205', '--found-by', 'trial', '--disposition', 'amend', '--note', 'trial',
                                  '--path', path, '--replace', old, '--with', old + ' (trial)', '--execute'])
print('exit', out.exit_code, '| slot', path)
for line in out.output.splitlines():
    if old not in line:
        print('  out:', line[:300])
if out.exception and not isinstance(out.exception, SystemExit):
    print('  exception:', type(out.exception).__name__, str(out.exception)[:300])
after = load()
entry = after['dispositions'][-1]
print('entry keys:', sorted(entry), '| validation_after:', entry.get('validation_after'), '| error:', entry.get('error'))
print('evaluations_predating:', len(entry['evaluations_predating']))
for p in entry['evaluations_predating']:
    print('   ', p)
print('reviews_predating:', entry['reviews_predating'])
for key in sorted(set(before) | set(after)):
    if before.get(key) != after.get(key):
        a, b = before.get(key), after.get(key)
        subs = sorted(k for k in set(a or {}) | set(b or {}) if (a or {}).get(k) != (b or {}).get(k)) \
            if isinstance(a or {}, dict) and isinstance(b or {}, dict) else type(b).__name__
        print('changed block:', key, subs)
for name, rec in (('before', before), ('after', after)):
    v = rec.get('validation') or {}
    print(name, 'validation:', {k: v.get(k) for k in ('passed', 'valid', 'status', 'recorded_by') if k in v},
          'problems', len(v.get('problems') or []),
          'terms', (v.get('term_conformance') or {}).get('status') if isinstance(v.get('term_conformance'), dict) else None)
