#!/usr/bin/env python3
"""Verify historical notices and site links for issue 6485, 2026-11-30.

Inputs: the eight edited historical pages, a baseline Git ref, and the current
release pages at a supplied Git ref (PR 6483 during implementation).
Outputs: an isolated gendoc HTML copy simulation and verification.json under
--output. Checks original bytes, notices, idempotence and all 24 relative links.
No deployment, network calls, or tracked-file writes.
"""
import argparse
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True
HELPER = ROOT / 'scripts/adhoc/mark_historical_evaluation_pages_6485_20261130.py'
SPEC = runpy.run_path(str(HELPER))
RELEASE = 'data/d4d_html/concatenated/claudecode_release'


class Links(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.hrefs = []
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        if tag == 'a':
            self.hrefs.append(dict(attrs).get('href'))


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base-ref', default='origin/main')
    parser.add_argument('--current-pages-ref', required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    base = git('rev-parse', args.base_ref).decode().strip()
    current = git('rev-parse', args.current_pages_ref).decode().strip()
    built = output / 'site/html_output'
    built.mkdir(parents=True)
    sources = {}
    seed = ROOT / 'docs/html_output'
    for path in sorted(seed.rglob('*')):
        if path.is_file():
            target = built / path.relative_to(seed)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, target)
            sources[str(target.relative_to(built))] = str(path.relative_to(ROOT))
    copy_steps = [
        (347, 'src/html/output', '*.html', ''),
        (348, 'src/html/output/concatenated', '*.html', 'concatenated'),
        (349, 'src/html/output', '*.css', ''),
        (350, 'data/d4d_html/concatenated/curated', '*.html', 'concatenated/curated'),
        (351, 'data/d4d_html/concatenated/claudecode', '*.html', 'concatenated/claudecode'),
        (352, 'data/d4d_html/concatenated/claudecode_agent', '*.html', ''),
    ]
    copy_log = []
    for line, directory, pattern, destination in copy_steps:
        paths = sorted((ROOT / directory).glob(pattern))
        target = built / destination
        target.mkdir(parents=True, exist_ok=True)
        if paths:
            subprocess.run(['cp', *map(str, paths), str(target)], check=True)
        for path in paths:
            sources[str((target / path.name).relative_to(built))] = str(path.relative_to(ROOT))
        copy_log.append({'makefile_line': line, 'source_glob': directory + '/' + pattern, 'count': len(paths)})
    release_files = git('ls-tree', '-rz', '--name-only', current, '--', RELEASE).decode().split('\0')
    release_bytes = {}
    for source in sorted(release_files):
        if source and str(Path(source).parent) == RELEASE and source.endswith('.html'):
            data = git('show', current + ':' + source)
            (built / Path(source).name).write_bytes(data)
            release_bytes[Path(source).name] = data
            sources[Path(source).name] = source
    copy_log.append({'makefile_line': 352, 'source_glob': RELEASE + '/*.html', 'count': len(release_bytes), 'ref': current})
    pages = []
    for relative, (project, interleaved) in SPEC['TARGETS'].items():
        before = git('show', base + ':' + relative)
        after = (ROOT / relative).read_bytes()
        start, end = SPEC['START'], SPEC['END']
        assert after.count(start) == after.count(end) == 1, relative
        left = after.index(start) - 1
        right = after.index(end) + len(end) + 1
        assert after[left:left + 1] == after[right - 1:right] == b'\n', relative
        block = after[left:right]
        assert after[:left] + after[right:] == before, 'Original bytes changed: ' + relative
        assert after.index(end) < after.index(b'<h1'), relative
        assert b'an earlier datasheet and evaluation' in block if interleaved else b'an earlier evaluation' in block
        assert b'Rubric20 out of 84' in block and b'kept as a record' in block
        assert bytes([64]) not in block and not re.search(rb'/(?:Users|home|root)/', block)
        assert not re.search(rb'<(?:script|link|img)\b', block) and b'PR ' not in block
        assert SPEC['expected_bytes'](after, project, interleaved) == after, relative
        assert (built / Path(relative).name).read_bytes() == after, relative
        links = Links(block.decode()).hrefs
        expected = [project + suffix for suffix in ('_d4d.html', '_evaluation_rubric10.html', '_evaluation_rubric20.html')]
        assert links == expected, relative
        resolved = []
        for href in links:
            target = built / href
            assert target.is_file() and target.stat().st_size > 0, href
            assert target.read_bytes() == release_bytes[href], href
            resolved.append({'href': href, 'source': sources[href], 'sha256': digest(target.read_bytes())})
        pages.append({'path': relative, 'original_sha256': digest(before), 'updated_sha256': digest(after),
                      'original_bytes_preserved': True, 'inserted_bytes': len(block),
                      'baseline_at_sign_count': before.count(bytes([64])), 'final_at_sign_count': after.count(bytes([64])),
                      'baseline_home_path_count': len(re.findall(rb'/(?:Users|home|root)/', before)),
                      'links': resolved})
    for helper in (HELPER, Path(__file__).resolve()):
        raw = helper.read_bytes()
        assert bytes([64]) not in raw and not re.search(rb'/(?:Users|home|root)/', raw), str(helper)
    result = {'base': base, 'current_pages_head': current, 'copy_steps': copy_log, 'pages': pages,
              'checks': {'pages': len(pages), 'links_resolved': sum(len(page['links']) for page in pages),
                         'original_bytes_preserved': True, 'idempotent_expected_bytes': True,
                         'new_literal_at_signs': 0, 'new_absolute_home_paths': 0}}
    (output / 'verification.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({'base': base, 'current_pages_head': current, **result['checks']}, indent=2))


if __name__ == '__main__':
    main()
