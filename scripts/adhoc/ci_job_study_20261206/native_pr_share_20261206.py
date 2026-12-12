#!/usr/bin/env python3
"""Share of recently merged PRs that touch native-relevant paths.

Purpose: estimate how many PRs would want pre-merge native signal if the 65 native
cases leave pull-request CI (CI job consolidation design study, option 2, 2026-12-06).
Input: gh pr list (read-only) for the repository named on the command line; the last
60 merged PRs and their changed files (gh returns at most 100 files per PR).
Output: JSON on stdout. Run with python3 -I -B; needs an authenticated gh.
"""
import json, re, subprocess, sys

PATTERNS = [r'^src/data_sheets_schema/native_', r'^tests/test_native_', r'^tests/native_',
            r'^tests/fixtures/native_', r'^utils/native_', r'^utils/pytest_shard\.py$',
            r'^\.github/workflows/main\.yaml$', r'^\.github/actions/',
            r'^src/data_sheets_schema/api_runner\.py$', r'^pyproject\.toml$', r'^poetry\.lock$']
repo = sys.argv[1]
raw = subprocess.run(['gh', 'pr', 'list', '-R', repo, '--state', 'merged', '--limit', '60',
                      '--json', 'number,mergedAt,files'], check=True, capture_output=True, text=True).stdout
prs = json.loads(raw)
hit = []
for p in prs:
    paths = [f['path'] for f in p.get('files') or []]
    if any(re.search(rx, path) for rx in PATTERNS for path in paths):
        hit.append(p['number'])
json.dump({'merged_prs': len(prs), 'touching': len(hit), 'share': round(len(hit) / len(prs), 2) if prs else None,
           'oldest_merged': min(p['mergedAt'] for p in prs) if prs else None,
           'newest_merged': max(p['mergedAt'] for p in prs) if prs else None,
           'patterns': PATTERNS, 'touching_prs': sorted(hit)}, sys.stdout, indent=1)
