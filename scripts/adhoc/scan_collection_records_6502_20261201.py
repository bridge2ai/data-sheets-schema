#!/usr/bin/env python3
"""Count what the page layout skips in records whose top level is a collection (issue 6502), 2026-12-01.

Purpose: the page lays a DatasetCollection out by the fields of each mapping under its
resources. This counts, over the full records given, the collections that hold a field
besides resources, a resources value that is not a list, or a resources entry that is not
a mapping: values the layout would not show. Counts only; no record text is printed.
Inputs: repository root (cwd); record paths or globs.
Outputs: JSON on stdout. Reads only.
"""
import glob
import json
from pathlib import Path
import sys

import yaml


def main():
    out = {'records': 0, 'collections': 0, 'with_other_fields': 0, 'other_field_names': {},
           'resources_not_a_list': 0, 'entries_not_mappings': 0}
    for path in sorted({p for pattern in sys.argv[1:] for p in glob.glob(pattern)}):
        try:
            record = yaml.safe_load(Path(path).read_text(encoding='utf-8'))
        except yaml.YAMLError:
            continue
        if not isinstance(record, dict):
            continue
        out['records'] += 1
        collection = record.get('DatasetCollection')
        if not isinstance(collection, dict):
            continue
        out['collections'] += 1
        others = [key for key in collection if key != 'resources']
        if others:
            out['with_other_fields'] += 1
            for key in others:
                out['other_field_names'][str(key)] = out['other_field_names'].get(str(key), 0) + 1
        resources = collection.get('resources')
        if not isinstance(resources, list):
            out['resources_not_a_list'] += 1
        else:
            out['entries_not_mappings'] += sum(1 for entry in resources if not isinstance(entry, dict))
    print(json.dumps(out, indent=1))


if __name__ == '__main__':
    main()
