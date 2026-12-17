"""The repository cites one Zenodo concept DOI, in CITATION.cff and in the README.

The software was archived on Zenodo by hand in 2024 (version 0.1.0). Its concept
DOI resolves to the latest version, so it is the one identifier to cite, and
later releases are meant to be added as new versions under it. Zenodo's own
GitHub integration cannot attach a release to a record it did not create, so a
release archived that way would start a second concept DOI. These tests pin the
concept DOI where readers and GitHub's "Cite this repository" find it, and fail
if a different Zenodo DOI appears in either file without being listed here.
"""
from __future__ import annotations

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
CONCEPT_DOI = "10.5281/zenodo.13964135"
# Version DOIs under the concept DOI that the files may name. Add one here only
# after confirming on Zenodo that its record's concept DOI is CONCEPT_DOI.
VERSION_DOIS = {"10.5281/zenodo.13964136"}  # version 0.1.0, 2024-10-21
ZENODO_DOI_RE = re.compile(r"10\.5281/zenodo\.\d+")


def _citation() -> dict:
    data = yaml.safe_load((ROOT / "CITATION.cff").read_text(encoding="utf-8"))
    assert isinstance(data, dict), "CITATION.cff must be a mapping"
    return data


def test_citation_doi_is_the_concept_doi():
    assert _citation().get("doi") == CONCEPT_DOI


def test_citation_identifiers_list_the_concept_doi_first():
    identifiers = _citation().get("identifiers")
    assert isinstance(identifiers, list) and identifiers, "identifiers must be a non-empty list"
    for entry in identifiers:
        assert isinstance(entry, dict), entry
        assert entry.get("type") == "doi", entry
        assert isinstance(entry.get("description"), str) and entry["description"].strip(), entry
    assert identifiers[0].get("value") == CONCEPT_DOI


def test_readme_links_the_concept_doi():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert f"https://zenodo.org/badge/DOI/{CONCEPT_DOI}.svg" in readme
    assert f"https://doi.org/{CONCEPT_DOI}" in readme


def test_no_other_zenodo_doi_is_named():
    allowed = {CONCEPT_DOI} | VERSION_DOIS
    for name in ("CITATION.cff", "README.md"):
        found = set(ZENODO_DOI_RE.findall((ROOT / name).read_text(encoding="utf-8")))
        assert found <= allowed, f"{name} names Zenodo DOIs outside the concept: {sorted(found - allowed)}"
