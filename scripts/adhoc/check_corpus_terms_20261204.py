#!/usr/bin/env python3
"""Judge every topic and format value of the existing records against the committed term lists.

Purpose: shows how the term check behaves on real values before a release run selects it (issue 6512).
Inputs:  --records DIR (searched for *_d4d.yaml and *_d4d_core.yaml), --policy FILE and --profile NAME.
Outputs: a JSON summary on standard output: distinct values by outcome, with the records that hold them.
Date:    2026-12-04. Read-only, no network access. Needs the repository on PYTHONPATH.
"""

import argparse
import collections
import hashlib
import json
from pathlib import Path

import yaml

from data_sheets_schema import term_conformance
from data_sheets_schema.constants import SCHEMA_DIR
from data_sheets_schema.profiles import profile_named
from data_sheets_schema.schema_snapshot import capture_schema

SLOTS = ("data_topic", "data_substrate")


def values(node):
    if isinstance(node, dict):
        for key, value in node.items():
            if key in SLOTS:
                for item in value if isinstance(value, list) else [value]:
                    if item not in (None, ""):
                        yield key, str(item)
            else:
                yield from values(value)
    elif isinstance(node, list):
        for item in node:
            yield from values(item)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--records", type=Path, required=True)
    parser.add_argument("--policy", type=Path, required=True)
    parser.add_argument("--profile", required=True)
    args = parser.parse_args()
    holders = collections.defaultdict(set)
    unreadable, read = 0, 0
    for path in sorted(args.records.rglob("*_d4d*.yaml")):
        if not path.name.endswith(("_d4d.yaml", "_d4d_core.yaml")):
            continue
        try:
            record = yaml.load(path.read_text(encoding="utf-8"), Loader=yaml.CSafeLoader)
        except (yaml.YAMLError, UnicodeDecodeError):
            unreadable += 1
            continue
        read += 1
        for slot, value in values(record):
            holders[slot, value].add(str(path.relative_to(args.records)))
    pairs = sorted(holders)
    record = {"id": "https://example.org/dataset", "instances": [{slot: value} for slot, value in pairs]}
    raw = args.policy.read_bytes()
    capture = term_conformance.capture_policy(args.policy, hashlib.sha256(raw).hexdigest(), profile_name=args.profile)
    pin = profile_named(args.profile).pin_path
    report = term_conformance.check_record(
        yaml.safe_dump(record).encode("utf-8"),
        schema_snapshot=capture_schema(SCHEMA_DIR / "data_sheets_schema_core_all.yaml", strict=True),
        target_class="CoreDataset", profile_name=args.profile,
        vocabulary_raw=pin.read_bytes() if pin else None, policy_capture=capture)
    found = {(row["slot"], row["value"]): row for row in report["findings"] if row["status"] != "not_applicable"}
    out = {"records read": read, "unreadable": unreadable, "distinct values": len(pairs),
           "records that hold a value": len(set().union(*holders.values())) if holders else 0,
           "by outcome": dict(collections.Counter(row["status"] for row in found.values())),
           "by outcome and source": {f"{status} {source}": count for (status, source), count in sorted(
               collections.Counter((row["status"], str(row["source_id"])) for row in found.values()).items())}}
    out["not valid"] = [
        {"slot": slot, "value": value, "reason": found[slot, value]["reason"], "records": len(holders[slot, value])}
        for slot, value in pairs if found[slot, value]["status"] != "valid"]
    print(json.dumps(out, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
