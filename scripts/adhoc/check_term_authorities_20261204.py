#!/usr/bin/env python3
"""Cross-check the built term lists against independent copies of the same vocabularies.

Purpose: evidence that scripts/adhoc/build_term_authorities_20261204.py lost and invented nothing
         (issue 6512).
Inputs:  --built DIR (the lists), --other DIR with other copies of the vocabularies:
         Thesaurus.FLAT.zip (NCI's flat file of the same release), ncit.owl (the OBO edition),
         mesh.nt.gz (an older release), and --older FILE for lists exported from local databases.
Outputs: one JSON summary on standard output. Read-only. No network access.
Date:    2026-12-04.
"""

import argparse
import gzip
import json
import re
import zipfile
from pathlib import Path


def load(path):
    value = json.loads(path.read_text(encoding="utf-8"))
    return set(value["identifiers"]), set(value["obsolete_identifiers"]), value["source"]["version"]


def differences(left, right, names):
    return {"in both": len(left & right), "only in " + names[0]: len(left - right),
            "only in " + names[1]: len(right - left),
            "examples only in " + names[0]: sorted(left - right)[:6],
            "examples only in " + names[1]: sorted(right - left)[:6]}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--built", type=Path, required=True)
    parser.add_argument("--other", type=Path, required=True)
    parser.add_argument("--older", type=Path, action="append", default=[])
    args = parser.parse_args()
    out = {}

    codes, retired, version = load(args.built / "indices" / "ncit.json")
    flat, flat_status = set(), {}
    with zipfile.ZipFile(args.other / "Thesaurus.FLAT.zip") as bundle, bundle.open("Thesaurus.txt") as stream:
        for line in stream:
            parts = line.decode("utf-8").rstrip("\r\n").split("\t")
            flat.add(parts[0])
            flat_status[parts[0]] = set(parts[6].split("|"))
    out["ncit: release file against the flat file of the same release"] = differences(codes, flat, ("list", "flat file"))
    marked = {code for code, status in flat_status.items() if "Retired_Concept" in status}
    out["ncit: obsolete against the flat file's retired status"] = differences(retired, marked, ("list", "flat file"))
    out["ncit: obsolete status but not retired in the list"] = sum(
        1 for code, status in flat_status.items() if "Obsolete_Concept" in status and code not in retired)

    edition = set()
    pattern = re.compile(rb'<owl:Class rdf:about="http://purl.obolibrary.org/obo/NCIT_(C[0-9]+)"')
    with (args.other / "ncit.owl").open("rb") as stream:
        for line in stream:
            edition.update(match.decode() for match in pattern.findall(line))
    out["ncit: " + version + " against the OBO edition"] = differences(codes, edition, ("list", "OBO edition"))

    records, inactive, year = load(args.built / "indices" / "mesh.json")
    older = set()
    record = re.compile(rb"^<http://id.nlm.nih.gov/mesh/([CDQ][0-9]{6,})>")
    with gzip.open(args.other / "mesh.nt.gz", "rb") as stream:
        for line in stream:
            match = record.match(line)
            if match:
                older.add(match.group(1).decode())
    out["mesh: " + year + " against the older release"] = differences(records, older, ("list", "older release"))

    for path in args.older:
        value = json.loads(path.read_text(encoding="utf-8"))
        target = args.built / "indices" / (value["source_id"] + ".json")
        if target.exists():
            identifiers, _, stated = load(target)
            out[value["source_id"] + ": " + stated + " against an older local list, version "
                + str(value["source"]["version"])] = differences(identifiers, set(value["identifiers"]),
                                                                  ("list", "older list"))
    print(json.dumps(out, indent=1, sort_keys=True))


if __name__ == "__main__":
    main()
