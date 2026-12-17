#!/usr/bin/env python3
"""Negative and positive controls for tests/test_citation_doi.py.

Purpose: show that each test fails on the defect it guards against (including the
cases the read-only review of #7036 found missed: an upper-case DOI, a record URL,
the GitHub-integration badge) and passes on legitimate edits the review found were
wrongly rejected (a non-DOI identifier, a dataset DOI outside the citing section,
another badge provider).
Inputs: argv[1] = tests/test_citation_doi.py; argv[2] = an empty scratch directory
into which the repository's CITATION.cff and README.md are copied (argv[3] = the
repository root holding them).
Outputs: one line per control; exit 1 if any control behaves wrongly.
Serves: #7036 and its review issues #7037-#7041. Date: 2026-12-17.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

TESTS = (
    "test_citation_doi_is_the_concept_doi",
    "test_citation_doi_identifiers_list_the_concept_doi_first",
    "test_readme_links_the_concept_doi",
    "test_no_other_zenodo_record_is_cited",
)
BADGE = "[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.13964135.svg)](https://doi.org/10.5281/zenodo.13964135)"
SHIELDS = "[![DOI](https://img.shields.io/badge/DOI-10.5281%2Fzenodo.13964135-blue)](https://doi.org/10.5281/zenodo.13964135)"
CITING = "## Citing this repository"

# (label, file, old, new, the tests expected to fail; empty when every test must pass)
CASES = [
    ("doi changed", "CITATION.cff", "doi: 10.5281/zenodo.13964135", "doi: 10.5281/zenodo.99999999", {TESTS[0], TESTS[3]}),
    ("concept demoted", "CITATION.cff", "value: 10.5281/zenodo.13964135", "value: 10.5281/zenodo.13964136", {TESTS[1]}),
    ("badge removed", "README.md", BADGE, "", {TESTS[2]}),
    ("unlisted DOI in citing section", "README.md", CITING, CITING + "\n\nSee 10.5281/zenodo.20000001.", {TESTS[3]}),
    ("upper-case unlisted DOI", "README.md", CITING, CITING + "\n\nSee 10.5281/ZENODO.99999999.", {TESTS[3]}),
    ("record URL", "README.md", CITING, CITING + "\n\nSee https://zenodo.org/records/99999999.", {TESTS[3]}),
    ("integration badge", "README.md", BADGE, BADGE + "\n[![DOI](https://zenodo.org/badge/latestdoi/12345)](https://zenodo.org/badge/latestdoi/12345)", {TESTS[3]}),
    ("unlisted DOI in CITATION.cff", "CITATION.cff", "archived on 2024-10-21.\"", "archived on 2024-10-21.\"\n  - type: doi\n    value: 10.5281/zenodo.20000001\n    description: x", {TESTS[3]}),
    ("swh identifier allowed", "CITATION.cff", "identifiers:", "identifiers:\n  - type: swh\n    value: swh:1:dir:bc286860f423ea7ced246ba7458eef4b4541cf2d\n    description: x", set()),
    ("dataset DOI outside citing section allowed", "README.md", "## Offline API registration partitions", "## Offline API registration partitions\n\nA dataset at 10.5281/zenodo.20000002.", set()),
    ("other badge provider allowed", "README.md", BADGE, SHIELDS, set()),
]


def main(argv: list[str]) -> int:
    spec = importlib.util.spec_from_file_location("citation_doi_tests", argv[1])
    assert spec is not None and spec.loader is not None, argv[1]
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    scratch, source = Path(argv[2]), Path(argv[3])
    originals = {n: (source / n).read_text(encoding="utf-8") for n in ("CITATION.cff", "README.md")}
    setattr(module, "ROOT", scratch)
    bad = 0

    def outcome() -> dict[str, bool]:
        result = {}
        for name in TESTS:
            try:
                getattr(module, name)()
                result[name] = True
            except AssertionError:
                result[name] = False
        return result

    for label, name, old, new, expect_fail in [("unmutated", "README.md", "", "", set())] + CASES:
        for n, text in originals.items():
            (scratch / n).write_text(text, encoding="utf-8")
        if old:
            assert old in originals[name], f"control {label!r}: anchor not found in {name}"
            (scratch / name).write_text(originals[name].replace(old, new, 1), encoding="utf-8")
        result = outcome()
        failed = sorted(t for t, ok in result.items() if not ok)
        ok = set(failed) == expect_fail
        bad += not ok
        print("ok  " if ok else "BAD ", label, "-> failed:", failed or "none")
    for n in originals:
        (scratch / n).unlink()
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
