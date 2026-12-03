#!/usr/bin/env python3
"""Compare what the v8 Standards Explorer builder would write with the committed files, 2026-12-02.

Purpose: review 4 of pull request 6510 found that scripts/adhoc/render_v8_standards_explorer.py,
  which renders four historical records through a subclass of the page renderer, raises at the
  reviewed head. This runs its build_publication() with whatever renderer is on PYTHONPATH and
  reports, per output file, whether the bytes equal the committed file, how many lines differ,
  and whether the two are equal once every "ORCID" in both reads "Orcid" (the renderer's label
  for an orcid field changed with issue 6502; this does not show that only labels differ).
Inputs: repository root (cwd), with PYTHONPATH set to "<a src directory>:." so that the renderer
  under test and the script are both importable. Read only: nothing is written.
Outputs: JSON on stdout; the name of an exception if the build raises. Counts only, no page text.
Serves: the review-4 issue of pull request 6510.
"""
import hashlib
import json
import sys

sys.dont_write_bytecode = True  # read only: no bytecode cache beside the files it imports

import data_sheets_schema.rendering.human_readable_renderer as renderer_module  # noqa: E402
from scripts.adhoc.render_v8_standards_explorer import build_publication  # noqa: E402


def main():
    source = open(renderer_module.__file__, 'rb').read()
    out = {'renderer': renderer_module.__file__, 'renderer_sha256': hashlib.sha256(source).hexdigest(), 'files': {}}
    try:
        outputs = build_publication()
    except Exception as error:  # the class of the failure is the result
        out['raised'] = type(error).__name__
        print(json.dumps(out, indent=1))
        return
    for path, content in outputs.items():
        committed = path.read_bytes() if path.exists() else None
        row = {'equal': committed == content}
        if committed is not None and committed != content and path.suffix == '.html':
            old, new = committed.decode('utf-8').split('\n'), content.decode('utf-8').split('\n')
            row['lines'] = [len(old), len(new)]
            row['differing_lines'] = sum(a != b for a, b in zip(old, new)) + abs(len(old) - len(new))
            row['equal_once_every_ORCID_reads_Orcid'] = content.decode('utf-8').replace('ORCID', 'Orcid') == committed.decode('utf-8').replace('ORCID', 'Orcid')
        out['files'][str(path)] = row
    print(json.dumps(out, indent=1))


if __name__ == '__main__':
    main()
