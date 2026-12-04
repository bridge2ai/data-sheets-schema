#!/usr/bin/env python3
"""Register schema release 3.3.0, 2026-12-03.

Purpose: after the merged schemas are regenerated, record what the release moved.
Appends the slot inventory of each profile's new digest to digest_inventory.yaml, and the
3.3.0 entry with its four file hashes to release_history.yaml. Earlier entries keep their
bytes. Run again after a further source edit, it replaces only the 3.3.0 entry.
Inputs: the schema sources and the regenerated merged schemas. Run from the repository root.
Outputs: the two files above; on stdout, one line per digest (tests/test_schema_sync.py and
tests/test_profiles.py pin the Dataset ones) and the release entry.
"""
import hashlib
from pathlib import Path

from data_sheets_schema import profiles, schema_digest

SCHEMA = Path("src/data_sheets_schema/schema")
HISTORY = SCHEMA / "release_history.yaml"
MARKER = "  - version: 3.3.0\n"
FILES = {"full_source_sha256": "data_sheets_schema.yaml", "full_merged_sha256": "data_sheets_schema_all.yaml",
         "core_source_sha256": "data_sheets_schema_core.yaml",
         "core_merged_sha256": "data_sheets_schema_core_all.yaml"}
NOTE = """\
    note: >-
      Adds alternative_names (d4d:alternativeNames, close to
      schema:alternateName; a list of strings) to Dataset and CoreDataset, for
      the other names of a dataset or its project. DataSubset inherits it.
      Removes the meaning of five file-type values (#6521): the terms do not
      exist or are defined as something else. A record valid under 3.2.1 stays
      valid. Both profiles' digest md5 moved, because the prompt lists the new
      slot. Historical schema hashes stay unchanged.
"""


def main():
    for name, profile in profiles.PROFILES.items():
        added = schema_digest.record_inventory(profile=profile)
        for cls in ("Dataset", "CoreDataset"):
            md5 = schema_digest.fingerprint(schema_digest.digest_text(cls, profile=profile))
            print(name, cls, md5, "inventory added" if added else "inventory already recorded")
    earlier = HISTORY.read_text(encoding="utf-8").split(MARKER, 1)[0]
    hashes = "".join(f"    {key}: {hashlib.sha256((SCHEMA / name).read_bytes()).hexdigest()}\n"
                     for key, name in FILES.items())
    entry = MARKER + "    declared: 2026-12-03\n" + hashes + NOTE
    HISTORY.write_text(earlier + entry, encoding="utf-8")
    print(entry, end="")


if __name__ == "__main__":
    main()
