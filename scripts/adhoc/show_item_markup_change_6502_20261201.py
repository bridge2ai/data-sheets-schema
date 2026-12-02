#!/usr/bin/env python3
"""Show how one page item's markup differs between the base renderer and the working tree's (issue 6502), 2026-12-01.

Purpose: follow-up to compare_renderers_on_other_records_6502_20261201.py, to see why an
item outside funders and creators changed. Prints a unified diff of the two markups, split
at tags so that the changed elements stand out.
Inputs: repository root (cwd); --base REF; a record path; the item's key.
Outputs: a diff on stdout. Writes nothing in the repository.
"""
import argparse
import difflib
import importlib.util
from pathlib import Path
import re
import subprocess
import sys
import tempfile

import yaml

sys.dont_write_bytecode = True
RENDERER = 'src/data_sheets_schema/rendering/human_readable_renderer.py'


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', required=True)
    parser.add_argument('record')
    parser.add_argument('key')
    args = parser.parse_args()
    source = subprocess.run(['git', 'show', f'{args.base}:{RENDERER}'], capture_output=True, check=True).stdout
    with tempfile.TemporaryDirectory() as scratch:
        path = Path(scratch) / 'renderer_at_base.py'
        path.write_bytes(source)
        old = load(path, 'renderer_at_base').HumanReadableRenderer()
    new = load(Path(RENDERER), 'renderer_in_tree').HumanReadableRenderer()
    record = yaml.safe_load(Path(args.record).read_text(encoding='utf-8'))
    for items in new.categorize_data(record).values():
        for item in items:
            if item['key'] != args.key:
                continue
            before = re.sub(r'(<)', r'\n\1', old.format_value(item['value'])).splitlines()
            after = re.sub(r'(<)', r'\n\1', new.format_item(item['key'], item['value'])).splitlines()
            for line in difflib.unified_diff(before, after, 'base', 'working tree', lineterm='', n=1):
                print(line[:200])


if __name__ == '__main__':
    main()
