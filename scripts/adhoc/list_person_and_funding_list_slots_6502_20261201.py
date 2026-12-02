#!/usr/bin/env python3
"""List the schema's multivalued slots that hold people or funding entries (issue 6502), 2026-12-01.

Purpose: the page renderer gives a list a person table or a funding table by its slot
name. This prints the slots the merged schema declares with a range of Creator, Person or
FundingMechanism (or a class derived from one), so that the renderer's two slot sets can be
compared with the schema; tests/test_human_readable_tables.py makes the same comparison.
Inputs: src/data_sheets_schema/schema/data_sheets_schema_all.yaml (cwd: repository root).
Outputs: JSON on stdout. Reads only.
"""
import json

from linkml_runtime.utils.schemaview import SchemaView

SCHEMA = 'src/data_sheets_schema/schema/data_sheets_schema_all.yaml'
ROOTS = {'person': ('Creator', 'Person'), 'funding': ('FundingMechanism',)}


def main():
    view = SchemaView(SCHEMA)
    out = {}
    for kind, roots in ROOTS.items():
        ranges = set()
        for root in roots:
            if root in view.all_classes():
                ranges.add(root)
                ranges.update(view.class_descendants(root))
        found = {}
        for class_name in view.all_classes():
            for slot in view.class_induced_slots(class_name):
                if slot.multivalued and slot.range in ranges:
                    found.setdefault(slot.name, set()).add(f'{class_name} -> {slot.range}')
        out[kind] = {name: sorted(owners)[:6] for name, owners in sorted(found.items())}
    print(json.dumps(out, indent=1))


if __name__ == '__main__':
    main()
