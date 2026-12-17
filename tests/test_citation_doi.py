"""The repository cites one Zenodo concept DOI, in CITATION.cff and in the README.

The software was archived on Zenodo by hand in 2024 (version 0.1.0). Its concept
DOI resolves to the latest version, so it is the one identifier to cite, and
later releases are meant to be added as new versions under it (issue 7029).
Zenodo's own GitHub integration cannot attach a release to a record it did not
create, so a release archived that way would start a second concept DOI. These
tests pin the concept DOI where readers and GitHub's "Cite this repository" find
it, and fail if the places that cite the software name a different Zenodo record
without it being listed here.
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
CITING_HEADING = "## Citing this repository"

# A Zenodo record named as a DOI (any case, bare or in a doi.org or zenodo.org/doi
# URL) or as a record URL (zenodo.org/record/<id> or zenodo.org/records/<id>).
ZENODO_DOI_RE = re.compile(r"10\.5281/zenodo\.(\d+)", re.IGNORECASE)
ZENODO_RECORD_URL_RE = re.compile(r"zenodo\.org/records?/(\d+)", re.IGNORECASE)
# The badge Zenodo's GitHub integration hands out names a repository, not a
# record: it appears only when that integration has started its own lineage.
INTEGRATION_BADGE_RE = re.compile(r"zenodo\.org/badge/latestdoi/", re.IGNORECASE)
# A badge image of any provider whose link target is the concept DOI.
CONCEPT_BADGE_RE = re.compile(
    r"\[!\[[^\]]*\]\([^)\s]+\)\]\(https://doi\.org/" + re.escape(CONCEPT_DOI) + r"\)",
    re.IGNORECASE,
)


def _citation() -> dict:
    data = yaml.safe_load((ROOT / "CITATION.cff").read_text(encoding="utf-8"))
    assert isinstance(data, dict), "CITATION.cff must be a mapping"
    return data


def _readme_parts() -> tuple[str, str]:
    """The README above its first section heading, and its citing section."""
    lines = (ROOT / "README.md").read_text(encoding="utf-8").splitlines()
    first_section = next((i for i, line in enumerate(lines) if line.startswith("## ")), len(lines))
    head = "\n".join(lines[:first_section])
    assert CITING_HEADING in lines, f"README.md has no {CITING_HEADING!r} section"
    start = lines.index(CITING_HEADING)
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    return head, "\n".join(lines[start:end])


def _zenodo_records(text: str) -> set[str]:
    ids = set(ZENODO_DOI_RE.findall(text)) | set(ZENODO_RECORD_URL_RE.findall(text))
    return {f"10.5281/zenodo.{i}" for i in ids}


def test_citation_doi_is_the_concept_doi():
    assert str(_citation().get("doi", "")).lower() == CONCEPT_DOI


def test_citation_doi_identifiers_list_the_concept_doi_first():
    identifiers = _citation().get("identifiers")
    assert isinstance(identifiers, list), "identifiers must be a list"
    dois = [e for e in identifiers if isinstance(e, dict) and e.get("type") == "doi"]
    assert dois, "identifiers must list the concept DOI"
    assert str(dois[0].get("value", "")).lower() == CONCEPT_DOI
    for entry in dois:
        assert isinstance(entry.get("description"), str) and entry["description"].strip(), entry


def test_readme_links_the_concept_doi():
    head, citing = _readme_parts()
    assert CONCEPT_BADGE_RE.search(head), "README.md needs a DOI badge linking the concept DOI above its first section"
    assert f"https://doi.org/{CONCEPT_DOI}" in citing


def test_no_other_zenodo_record_is_cited():
    allowed = {CONCEPT_DOI} | VERSION_DOIS
    head, citing = _readme_parts()
    texts = {
        "CITATION.cff": (ROOT / "CITATION.cff").read_text(encoding="utf-8"),
        "README.md (above the first section and the citing section)": head + "\n" + citing,
    }
    for name, text in texts.items():
        assert not INTEGRATION_BADGE_RE.search(text), f"{name} carries the Zenodo GitHub integration badge"
        found = _zenodo_records(text)
        assert found <= allowed, (
            f"{name} cites Zenodo records other than the software's concept and listed versions: "
            f"{sorted(found - allowed)}"
        )
