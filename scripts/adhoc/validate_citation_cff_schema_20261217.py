#!/usr/bin/env python3
"""Validate CITATION.cff against the official Citation File Format JSON schema.

Purpose: the offline checker (check_citation_metadata_20261110.py) checks required
fields and project policy but not the whole CFF schema. This adds a one-off check
that the file, with its new doi and identifiers keys, is valid CFF 1.2.0.
Inputs: argv[1] = the CFF 1.2.0 schema.json, downloaded separately from the
citation-file-format repository; argv[2] = the CITATION.cff to check.
Outputs: "valid" or one line per schema error; exit 1 on any error.
Serves: the pull request that adds the Zenodo concept DOI to CITATION.cff and the README.
Date: 2026-12-17.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import jsonschema
import yaml


def main(argv: list[str]) -> int:
    schema = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
    document = yaml.safe_load(Path(argv[2]).read_text(encoding="utf-8"))
    # CFF dates are YAML dates; the schema expects strings.
    document = json.loads(json.dumps(document, default=str))
    validator = jsonschema.Draft7Validator(schema, format_checker=jsonschema.FormatChecker())
    errors = sorted(validator.iter_errors(document), key=lambda e: list(e.path))
    for error in errors:
        print("error", "/".join(str(p) for p in error.path) or "<root>", error.message)
    if not errors:
        print("valid", schema.get("$id", "schema"), argv[2])
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
