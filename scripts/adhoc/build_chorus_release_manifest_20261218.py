"""Write source_manifest_2026-12_chorus.yaml: CHORUS's December sources with its project-site additions.

Purpose: on 2026-12-17 two pages of the CHORUS project site that the study's selection never
  declared were captured (the dataset page and the documentation page it links), and on
  2026-12-18 the access agreement that documentation page links. Finished runs name the bytes of
  source_manifest_2026-12.yaml and of its bundles by hash, so the additions are declared in a
  manifest of their own, with a CHORUS bundle of their own under data/release_2026-12_chorus,
  and source_manifest_2026-12.yaml is not changed. The source ranking, the default minimum
  length, CHORUS's naming and scope and its four unchanged sources are copied from
  source_manifest_2026-12.yaml as text, never retyped.
Inputs: source_manifest_2026-12.yaml (read only); with --copy-raw, the raw files of the four
  unchanged CHORUS sources under data/raw/CHORUS (read only).
Outputs: source_manifest_2026-12_chorus.yaml at the repository root (a standalone manifest
  resolves its paths from its own directory, so it has to be at the root); with --copy-raw,
  copies of those raw files under data/release_2026-12_chorus/raw/CHORUS, never overwriting a
  file with other bytes. The manifest is rewritten each time. The three new raw files are
  brought in by scripts/adhoc/add_chorus_dataset_page_capture_20261217.py, which records them in
  data/release_2026-12_chorus/captures.tsv.
Then: d4d download preprocess, concatenate and bundle chunk, each with
  --manifest source_manifest_2026-12_chorus.yaml --project CHORUS.
Serves: PR 7035 (the owner's decisions of 2026-12-17: a new manifest file with its own CHORUS
  bundle; the dataset page classed as documentation, tier 2; the access agreement added as a
  source), issues 7043, 7044, 7051 and 7052. Date: 2026-12-18.
"""
from __future__ import annotations

import argparse
import re
import shutil
from pathlib import Path

import yaml

DECEMBER = Path("source_manifest_2026-12.yaml")
OUT = Path("source_manifest_2026-12_chorus.yaml")
CORPUS = "data/release_2026-12_chorus"
PROJECT = "CHORUS"
KEEP = ["nih_reporter_project", "cohort_2_webinar", "project_documentation", "github_organization_overview"]

HEADER = f'''# Source selection for the CHORUS datasheet of December 2026, with the pages of the project
# site and the access agreement that {DECEMBER} does not declare.
#
# {DECEMBER} keeps CHORUS's study sources unchanged: no newer CHORUS
# release was found on 2026-12-03. On 2026-12-17 two pages of the project site that the study's
# selection never declared were captured, the dataset page and the documentation page it links,
# and on 2026-12-18 the access agreement that documentation page links. They are declared here,
# in a manifest of their own with a bundle of its own: finished runs name the bytes of
# {DECEMBER} and of its bundles by hash, so that manifest is not changed.
#
# It declares CHORUS only. A run consults one manifest, and a bundle's header names the manifest
# it was built under, so declaring the other datasets here would either point at bundles that
# name {DECEMBER} (which audit-bundles under this manifest reports stale)
# or need copies of them. The source ranking, the default minimum length, CHORUS's naming and
# scope and its four unchanged sources are copied from {DECEMBER}.
#
# It is a standalone manifest: its paths resolve from this directory, so it lives at the
# repository root. Select it with `--manifest {OUT}`. Built by
# scripts/adhoc/build_chorus_release_manifest_20261218.py; {CORPUS}/captures.tsv
# says where and when each new file was captured. The bundle's first version is the one built
# with this manifest; a rebuild adds a bundle_hash_history event, as the study's manifest
# records them.
version: 1
profile: bridge2ai
generated_at: "2026-12-18"
selection_policy: >-
  CHORUS's sources in {DECEMBER}, which describe the project and are
  unchanged, plus the dataset's page on the project site, that page's documentation page and
  the access agreement the documentation page links, captured on 2026-12-17 and 2026-12-18.
'''

SCOPE_NOTE = '''    # The pages and the agreement added here give no DOI or other release identifier, so
    # release stays null here too.'''


def new(sid: str, kind: str, url: str, raw: str, captured: str, note: str) -> str:
    lines = [f"- id: {sid}", f"  source_type: {kind}", f"  url: {url}", f"  raw_file: {raw}",
             f"  processed_file: {Path(raw).stem}.txt", f'  captured_at: "{captured}"',
             "  curation_note: >-"]
    line = "   "
    for word in note.split():
        if len(line) + 1 + len(word) > 88:
            lines.append(line)
            line = "   "
        line += " " + word
    lines.append(line)
    return "\n".join(lines)


ADDED = [
    new("dataset_page_2026_12", "documentation", "https://chorus4ai.org/dataset/",
        "chorus4ai_org_dataset_2026-12-17.html", "2026-12-17",
        "The dataset's own page on the project site, linked from the front page as Dataset; the "
        "study's selection does not declare it. It states the dataset's version, its size and how "
        "access is granted. Documentation, tier 2: the project describing its own release in prose. The "
        "site carries no repository record of the release, and the page gives no DOI. The front page (project_documentation), this page and "
        "its documentation page (dataset_documentation_v1) are one tier, so the declared ranking "
        "does not settle a disagreement among them. The front page's title carries the site's "
        "notice that the site is under review for potential modification; this page's title does "
        "not."),
    new("dataset_documentation_v1", "documentation", "https://chorus4ai.org/version-1-dataset/",
        "chorus4ai_org_version-1-dataset_2026-12-17.html", "2026-12-17",
        "The dataset's documentation page on the project site, which the study's selection does "
        "not declare. It was found as the documentation link on the dataset page (the entry "
        "above); the front page does not link to it."),
    new("data_agreement", "DUA",
        "https://chorus4ai.org/wp-content/uploads/2026/03/CHoRUS_Data_Agreement.pdf",
        "CHoRUS_Data_Agreement_2026-12-18.pdf", "2026-12-18",
        "The access agreement the documentation page (the entry above) links and says must be "
        "signed and uploaded with a registration request; that page also calls it the dataset's "
        "licence terms. It is an agreement the requester signs, so it is declared as a DUA, as the "
        "other datasets' signed agreements are. Fetched once, without a login, from the address "
        "that page links."),
]


def block(lines: list[str], key: str) -> list[str]:
    """A top-level key's lines, without trailing blank or comment lines."""
    start = next(i for i, line in enumerate(lines) if line.startswith(f"{key}:"))
    end = next((i for i in range(start + 1, len(lines)) if re.match(r"[a-z_]+:", lines[i])), len(lines))
    out = lines[start:end]
    while out and (not out[-1].strip() or out[-1].startswith("#")):
        out.pop()
    return out


def section(lines: list[str], name: str) -> list[str]:
    """The lines under a two-space key inside a block, without trailing blank or comment lines."""
    start = lines.index(f"  {name}:") + 1
    end = next((i for i in range(start, len(lines)) if re.match(r"  [A-Za-z][A-Za-z0-9_]*:", lines[i])),
               len(lines))
    out = lines[start:end]
    while out and (not out[-1].strip() or out[-1].lstrip().startswith("#")):
        out.pop()
    return out


def entries(lines: list[str]) -> dict[str, str]:
    """Each source entry of a project as text, indented to its first column."""
    out, current = {}, []
    for line in lines + ["      - id: __end__"]:
        if re.match(r"\s*- id:", line):
            if current:
                pad = len(current[0]) - len(current[0].lstrip())
                while current and (not current[-1].strip() or current[-1].lstrip().startswith("#")):
                    current.pop()
                text = "\n".join(x[pad:] for x in current)
                found = re.match(r"- id:\s*(\S+)", text)
                if found is None:
                    raise SystemExit(f"an entry without its id on its first line: {text[:60]!r}")
                out[found.group(1)] = text
            current = [line]
        elif current:
            current.append(line)
    return out


def indent(text: str, by: int) -> str:
    return "\n".join((" " * by + x if x.strip() else x) for x in text.split("\n"))


def copy_raw(data: dict) -> None:
    """Copy the unchanged sources' raw files next to the new ones, without overwriting."""
    target = Path(CORPUS, "raw", PROJECT)
    target.mkdir(parents=True, exist_ok=True)
    for source in data["projects"][PROJECT]["sources"]:
        if source["id"] not in KEEP:
            continue
        destination = target / source["raw_file"]
        origin = Path("data/raw", PROJECT, source["raw_file"])
        if not destination.exists():
            if not origin.exists():
                raise SystemExit(f"no raw file for {source['id']}: {origin}")
            shutil.copy2(origin, destination)
        elif origin.exists() and origin.read_bytes() != destination.read_bytes():
            raise SystemExit(f"{destination} differs from {origin}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--copy-raw", action="store_true")
    args = ap.parse_args()
    lines = DECEMBER.read_text(encoding="utf-8").split("\n")
    scope = section(block(lines, "scope"), PROJECT)
    release = next(i for i, line in enumerate(scope) if line == "    release: null")
    found = entries(section(block(lines, "projects"), PROJECT))
    if sorted(found) != sorted(KEEP):
        raise SystemExit(f"{DECEMBER} declares CHORUS sources {sorted(found)}, not {sorted(KEEP)}")
    parts = [HEADER.rstrip(), "",
             "scope:", f"  # As in {DECEMBER}.", f"  {PROJECT}:",
             *scope[:release], SCOPE_NOTE, *scope[release:], "",
             f"# Unchanged from {DECEMBER}: source ranking and naming.",
             *block(lines, "source_priority"), "", *block(lines, "default_minimum_characters"), "",
             "naming:", f"  {PROJECT}:", *section(block(lines, "naming"), PROJECT), "",
             "projects:", f"  {PROJECT}:",
             f"    raw_dir: {CORPUS}/raw/{PROJECT}",
             f"    source_dir: {CORPUS}/processed/{PROJECT}",
             f"    bundle: {CORPUS}/{PROJECT}_preprocessed.txt",
             "    sources:",
             "      # Captured 2026-12-17 and 2026-12-18: the dataset's page, its documentation page and the",
             "      # access agreement; no newer release was found.",
             *[indent(text, 6) for text in ADDED],
             "      # Unchanged.", *[indent(found[i], 6) for i in KEEP]]
    text = "\n".join(parts).rstrip() + "\n"
    data = yaml.safe_load(text)
    copied = yaml.safe_load("\n".join(lines))
    for key in ("source_priority", "default_minimum_characters"):
        if data[key] != copied[key]:
            raise SystemExit(f"{key} differs from {DECEMBER}")
    for key in ("naming", "scope"):
        if data[key][PROJECT] != copied[key][PROJECT]:
            raise SystemExit(f"{key}.{PROJECT} differs from {DECEMBER}")
    if data["projects"][PROJECT]["sources"][len(ADDED):] != copied["projects"][PROJECT]["sources"]:
        raise SystemExit(f"the unchanged sources differ from {DECEMBER}")
    OUT.write_text(text, encoding="utf-8")
    if args.copy_raw:
        copy_raw(data)


if __name__ == "__main__":
    main()
