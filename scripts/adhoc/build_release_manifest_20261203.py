"""Write the source manifest of the December 2026 datasheets from the study manifest.

Purpose: the datasets released new versions after the study's corpus was captured.
  Records of the study name that corpus by hash, and the study's manifest is pinned by
  hash elsewhere, so the new selection is a manifest of its own. Entries that did not
  change are copied from the study manifest as text, never retyped.
Inputs: data/preprocessed/source_manifest.yaml (read only); with --copy-raw, the raw files
  of the unchanged sources under data/raw (read only)
Outputs: source_manifest_2026-12.yaml at the repository root (a standalone manifest
  resolves its paths from its own directory, so it has to be at the root); with --copy-raw,
  copies of those raw files under data/release_2026-12/raw, so the release's corpus is in
  one folder that no directory-based command scans. The manifest is rewritten each time; no
  raw file is overwritten.
Serves: the source refresh the owner approved on 2026-12-03 (item 5). Date: 2026-12-03.
"""
from __future__ import annotations

import argparse
import re
import shutil
from pathlib import Path

import yaml

STUDY = Path("data/preprocessed/source_manifest.yaml")
OUT = Path("source_manifest_2026-12.yaml")
CAPTURED = "2026-12-03"
CORPUS = "data/release_2026-12"

HEADER = f'''# Source selection for the datasheets of December 2026.
#
# Three datasets published new releases after the study's corpus was captured on
# 2026-07-24: AI-READI 4.0.0 (2026-11-30) and Bridge2AI-Voice 4.0.0 with Bridge2AI-Voice
# Pediatric 2.0.0 (2026-10-19). This manifest selects the documents that describe the
# releases current on {CAPTURED}; the study's manifest (data/preprocessed/source_manifest.yaml)
# is not changed, because finished runs name its bytes and its bundles by hash. No newer
# release of the other two datasets was found when this was captured.
#
# It is a standalone manifest: its paths resolve from this directory, so it lives at the
# repository root. Select it with `--manifest {OUT}`. Entries marked "unchanged" are the
# study's entries; the comments that explain them stay in the study's manifest. Built by
# scripts/adhoc/build_release_manifest_20261203.py; {CORPUS}/captures.tsv says where and
# when each new file was captured.
version: 1
profile: bridge2ai
generated_at: "{CAPTURED}"
selection_policy: >-
  The documents that describe the current release of each dataset, plus the literature,
  protocols and funder records that do not change with a release. Pages of a release that
  a newer one replaced are left out (their files stay in data/raw), except where the study's
  selection keeps earlier releases because the record lists them, as it does for one dataset.
'''

SCOPE = '''scope:
  # As in the study's manifest, with the identifiers of the releases current on 2026-12-03.
  AI_READI:
    referent: AI-READI dataset
    referent_id: https://doi.org/10.60775/fairhub.5
    referent_note: >-
      fairhub.5 is release 4.0.0. fairhub.1, fairhub.2 and fairhub.3 are earlier releases
      (1.0.0, 2.0.0, 3.0.0) of the same dataset, not separate datasets.
    # The landing page mentions a smaller version of the dataset, which has a FAIRhub record
    # of its own. That record was not captured, so it is not declared here.
    related_but_distinct: []
  CHORUS:
    referent: CHoRUS dataset
    referent_id: https://chorus4ai.org/
    # D04 (#5120): the document corpus carries no release record or dataset DOI
    # for CHORUS (the XNBOPG RO-Crate is excluded by crate_manifest.yaml), so
    # the omission context's release field is null rather than the landing page.
    release: null
    referent_note: >-
      No dataset DOI appears in any CHORUS source document; the project site is
      the identifier the records themselves use.
    related_but_distinct: []
  CM4AI:
    referent: CM4AI (Cell Maps for Artificial Intelligence) dataset
    referent_id: https://cm4ai.org/
    referent_note: >-
      The four Dataverse releases in the bundle (B35XWX, F3TD5R, K7TGEM and the
      June 2026 release) are releases of this dataset, not separate datasets.
    related_but_distinct: []
  VOICE:
    referent: Bridge2AI-Voice dataset (adult)
    referent_id: https://doi.org/10.13026/37yb-1t42
    referent_note: >-
      PhysioNet project-level DOI, which the release page shows as "DOI (latest)".
      Release 4.0.0 has a DOI of its own, 10.13026/hh2a-kn84; it is the same dataset.
    related_but_distinct:
      - id: https://doi.org/10.13026/mf9s-5r03
        name: Bridge2AI-Voice Pediatric Dataset
        also_known_as:
          - https://doi.org/10.13026/3ymv-t964
          - https://physionet.org/content/b2ai-voice-pediatric/2.0.0/
        manifest_key: VOICE_PEDIATRIC
        why: >-
          a separate PhysioNet project with its own DOI, protocol and ethics
          approval, collected from a distinct cohort at a different site — not a
          version of the adult dataset
        in_bundle: physionet_pediatric_2_0_0
        express_as: related_datasets
  VOICE_PEDIATRIC:
    referent: Bridge2AI-Voice Pediatric Dataset
    referent_id: https://doi.org/10.13026/mf9s-5r03
    referent_note: >-
      PhysioNet project-level DOI, which the release page shows as "DOI (latest)".
      Release 2.0.0 has a DOI of its own, 10.13026/3ymv-t964; it is the same dataset.
    related_but_distinct:
      - id: https://doi.org/10.13026/37yb-1t42
        name: Bridge2AI-Voice dataset (adult)
        manifest_key: VOICE
        why: >-
          the adult cohort is a separate PhysioNet project under its own
          protocol; the pediatric bundle shares documents with it, so the overlap
          is in the evidence, not in the referent
        express_as: related_datasets
'''


def new(sid: str, kind: str, url: str, raw: str, *, note: str = "", floor: int | None = None,
        verify: str = "", priority: int | None = None) -> str:
    lines = [f"- id: {sid}", f"  source_type: {kind}", f"  url: {url}", f"  raw_file: {raw}",
             f"  processed_file: {Path(raw).stem}.txt", f'  captured_at: "{CAPTURED}"']
    if verify:
        lines.append(f"  verification_url: {verify}")
    if note:
        lines.append("  curation_note: >-")
        line = "   "
        for word in note.split():
            if len(line) + 1 + len(word) > 88:
                lines.append(line)
                line = "   "
            line += " " + word
        lines.append(line)
    if priority:
        lines.append(f"  priority: {priority}")
    if floor:
        lines.append(f"  minimum_characters: {floor}")
    return "\n".join(lines)


AI_READI_NEW = [
    new("fairhub_dataset_v4_api", "structured metadata", "https://fairhub.io/api/datasets/5",
        "fairhub_api_dataset_5_2026-12-03.json", floor=50000,
        verify="https://doi.org/10.60775/fairhub.5",
        note="Structured metadata of release 4.0.0, served as JSON by the site's API: the healthsheet, "
             "the study and dataset descriptions and the list of releases. Its structure inventory is "
             "bulk and carries little description. Its metadata gives 2026-11-28 as the date the data "
             "became available; the landing page and the changelog give 2026-11-30."),
    new("fairhub_dataset_v4", "data resource", "https://fairhub.io/datasets/5",
        "fairhub_dataset_5_2026-12-03.html", verify="https://doi.org/10.60775/fairhub.5",
        note="The landing page of release 4.0.0. FAIRhub is a JavaScript application, so the static page "
             "holds little text; the API record above holds the content."),
    new("dataset_documentation_v4", "documentation", "https://docs.aireadi.org/docs/4/about",
        "docs_aireadi_org_docs-4_2026-12-03.html"),
    new("dataset_citation_v4", "documentation", "https://docs.aireadi.org/docs/4/citation",
        "docs_aireadi_org_docs-4-citation_2026-12-03.html",
        note="The two references a user of release 4.0.0 must cite."),
    new("dataset_changelog_v4", "documentation", "https://docs.aireadi.org/docs/4/changelog",
        "docs_aireadi_org_docs-4-changelog_2026-12-03.html",
        note="Changes between releases, including the date of release 4.0.0. Its entry for release "
             "2.0.0 gives the DOI of 3.0.0 (fairhub.3). The FAIRhub API record lists fairhub.2 for 2.0.0 "
             "and, as structured metadata, outranks this page."),
]
VOICE_PEDIATRIC_PAGE = new(
    "physionet_pediatric_2_0_0", "data resource", "https://physionet.org/content/b2ai-voice-pediatric/2.0.0/",
    "physionet_b2ai-voice-pediatric_2.0.0_2026-12-03.html",
    verify="https://physionet.org/content/b2ai-voice-pediatric/",
    note="Pediatric release 2.0.0, published 2026-10-19. A separate PhysioNet project from the adult "
         "dataset, not a version of it.")
VOICE_SITE = new("project_documentation_2026_12", "documentation", "https://docs.b2ai-voice.org/",
                 "docs_b2ai-voice_org_2026-12-03.html", priority=3,
                 note="The address redirects to the project's dataset page. It announces adult 4.0.0 and "
                      "pediatric 2.0.0 and has new access instructions, but other sections still describe "
                      "2.0.0 to 3.x (833 participants, use not limited to non-commercial purposes). Ranked "
                      "with the literature for that reason, so the release pages and agreements come first.")
VOICE_NEW = [
    new("physionet_4_0_0", "data resource", "https://physionet.org/content/b2ai-voice/4.0.0/",
        "physionet_b2ai-voice_4.0.0_2026-12-03.html", verify="https://doi.org/10.13026/hh2a-kn84",
        note="Adult release 4.0.0, published 2026-10-19."),
    VOICE_PEDIATRIC_PAGE, VOICE_SITE,
    new("physionet_license_4_0_0", "license", "https://physionet.org/content/b2ai-voice/view-license/4.0.0/",
        "physionet_b2ai-voice_license_4.0.0_2026-12-03.html"),
    new("physionet_dua_4_0_0", "DUA", "https://physionet.org/content/b2ai-voice/view-dua/4.0.0/",
        "physionet_b2ai-voice_dua_4.0.0_2026-12-03.html"),
]
PEDIATRIC_NEW = [
    VOICE_PEDIATRIC_PAGE, VOICE_SITE,
    new("physionet_pediatric_license_2_0_0", "license",
        "https://physionet.org/content/b2ai-voice-pediatric/view-license/2.0.0/",
        "physionet_b2ai-voice-pediatric_license_2.0.0_2026-12-03.html",
        note="Changed with release 2.0.0: the non-commercial registered-access license."),
    new("physionet_pediatric_dua_2_0_0", "DUA",
        "https://physionet.org/content/b2ai-voice-pediatric/view-dua/2.0.0/",
        "physionet_b2ai-voice-pediatric_dua_2.0.0_2026-12-03.html",
        note="Changed with release 2.0.0: the non-commercial registered-access agreement."),
]
KEEP = {
    "AI_READI": ["bmj_protocol_publication", "nature_metabolism_publication", "nih_reporter_project",
                 "dataset_license", "irb_protocol"],
    "VOICE": ["feasibility_publication", "audiomics_white_paper", "nih_reporter_project",
              "irb_protocol", "data_transfer_use_agreement"],
    "VOICE_PEDIATRIC": ["irb_protocol", "nih_reporter_project", "data_transfer_use_agreement"],
}
ADDED = {"AI_READI": AI_READI_NEW, "VOICE": VOICE_NEW, "VOICE_PEDIATRIC": PEDIATRIC_NEW}


def section(lines: list[str], name: str) -> list[str]:
    start = lines.index(f"  {name}:") + 1
    end = next((i for i in range(start, len(lines))
                if re.match(r"  [A-Za-z][A-Za-z0-9_]*:", lines[i])), len(lines))
    return lines[start:end]


def top_level(lines: list[str], key: str) -> str:
    start = next(i for i, line in enumerate(lines) if line.startswith(f"{key}:"))
    end = next((i for i in range(start + 1, len(lines)) if re.match(r"[a-z_]+:", lines[i])), len(lines))
    block = lines[start:end]
    while block and (not block[-1].strip() or block[-1].startswith("#")):
        block.pop()
    return "\n".join(block)


def without_comments(text: str) -> str:
    """The study's copied blocks without their comments; the reasons stay in the study's manifest."""
    return "\n".join(x for x in text.split("\n") if not x.lstrip().startswith("#"))


def entries(lines: list[str]) -> dict[str, str]:
    """Each source entry of a project as text, indented to its first column."""
    out, current = {}, []
    for line in lines + ["    - id: __end__"]:
        if re.match(r"\s*- id:", line):
            if current:
                pad = re.match(r"\s*", current[0]).end()
                while current and (not current[-1].strip() or current[-1].lstrip().startswith("#")):
                    current.pop()
                text = "\n".join(x[pad:] for x in current)
                out[re.match(r"- id:\s*(\S+)", text).group(1)] = text
            current = [line]
        elif current:
            current.append(line)
    return out


def indent(text: str, by: int) -> str:
    return "\n".join((" " * by + x if x.strip() else x) for x in text.split("\n"))


def raw_owner(project: str) -> str:
    """The pediatric dataset is documented inside the adult dataset's downloads."""
    return project.removesuffix("_PEDIATRIC")


def copy_raw(data: dict) -> None:
    """Copy the unchanged sources' raw files next to the new ones, without overwriting."""
    for project in KEEP:
        owner = raw_owner(project)
        target = Path(CORPUS, "raw", owner)
        target.mkdir(parents=True, exist_ok=True)
        for source in data["projects"][project]["sources"]:
            destination = target / source["raw_file"]
            origin = Path("data/raw", owner, source["raw_file"])
            if not destination.exists():
                if not origin.exists():
                    raise SystemExit(f"{project}: no raw file for {source['id']}: {origin}")
                shutil.copy2(origin, destination)
            elif origin.exists() and origin.read_bytes() != destination.read_bytes():
                raise SystemExit(f"{destination} differs from {origin}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--copy-raw", action="store_true")
    args = ap.parse_args()
    lines = STUDY.read_text(encoding="utf-8").split("\n")
    projects = lines[lines.index("projects:"):]
    parts = [HEADER.rstrip(), "", SCOPE.rstrip(), "", "# Unchanged: source ranking and naming.",
             without_comments(top_level(lines, "source_priority")), "",
             top_level(lines, "default_minimum_characters"), "",
             without_comments(top_level(lines, "naming")), "", "projects:"]
    for project in ("AI_READI", "CHORUS", "CM4AI", "VOICE", "VOICE_PEDIATRIC"):
        if project in KEEP:
            found = entries(section(projects, project))
            parts += [f"  {project}:",
                      f"    raw_dir: {CORPUS}/raw/{raw_owner(project)}",
                      f"    source_dir: {CORPUS}/processed/{project}",
                      f"    bundle: {CORPUS}/{project}_preprocessed.txt",
                      "    sources:", f"      # Captured {CAPTURED}: the current release."]
            parts += [indent(text, 6) for text in ADDED[project]]
            parts += ["      # Unchanged."] + [indent(without_comments(found[i]), 6) for i in KEEP[project]]
        else:
            parts += ["  # Unchanged: no newer release was found on " + CAPTURED + ". The study's sources; only",
                      "  # the bundle's header differs, because it names this manifest.",
                      f"  {project}:", f"    bundle: {CORPUS}/{project}_preprocessed.txt", "    sources:"]
            parts += [indent(without_comments(text), 6)
                      for text in entries(section(projects, project)).values()]
        parts.append("")
    text = "\n".join(parts).rstrip() + "\n"
    OUT.write_text(text, encoding="utf-8")
    if args.copy_raw:
        copy_raw(yaml.safe_load(text))


if __name__ == "__main__":
    main()
