#!/usr/bin/env python3
"""Build complete term-identifier lists from official vocabulary releases.

Purpose: the offline term check (issue 6512) accepts a value only as a member of a complete,
         pinned list of its source's identifiers. This builds those lists from the publishers'
         own release files, for every source the schema declares.
Inputs:  --downloads DIR, as written by scripts/adhoc/download_term_sources_20261204.sh
         (raw/ and logs/downloads.tsv). Each file is checked against its logged SHA-256.
Outputs: --output DIR (must not exist): indices/<source>.json, policy-<profile>.json for each
         --profile, and receipt.json (where each file came from and what was counted).
Date:    2026-12-04. Standard library only. No network access. Same inputs, same bytes.

Nothing incomplete is written. The build stops when a release does not state exactly one version,
when an identifier in a source's namespace does not have the expected form, or when a file holds
a kind of entry this script does not know. Retired identifiers stay in a list and are marked
obsolete where the release says so, so the check can tell "retired" from "never existed".
"""

import argparse
import csv
import gzip
import hashlib
import json
import re
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

RDF = "{http://www.w3.org/1999/02/22-rdf-syntax-ns#}"
OWL = "{http://www.w3.org/2002/07/owl#}"
IANA = "{http://www.iana.org/assignments}"
MESH = "http://id.nlm.nih.gov/mesh/"
LOG_FIELDS = ("name", "file", "retrieved_at", "requested_url", "final_url", "http_status",
              "bytes", "sha256", "last_modified")

# source id: (downloaded file, ontology identity, namespace, form of a local identifier)
OWL_SOURCES = {
    "go": ("go", "http://purl.obolibrary.org/obo/go.owl",
           "http://purl.obolibrary.org/obo/GO_", r"[0-9]{7}"),
    # EFO once published a six-digit identifier by mistake, and keeps it as a retired class
    "efo": ("efo", "http://www.ebi.ac.uk/efo/efo.owl",
            "http://www.ebi.ac.uk/efo/EFO_", r"[0-9]{6,7}"),
    "ncit": ("ncit", "http://ncicb.nci.nih.gov/xml/owl/EVS/Thesaurus.owl",
             "http://ncicb.nci.nih.gov/xml/owl/EVS/Thesaurus.owl#", r"C[0-9]+"),
    "edam-data": ("edam", "http://edamontology.org", "http://edamontology.org/data_", r"[0-9]+"),
    "edam-format": ("edam", "http://edamontology.org", "http://edamontology.org/format_", r"[0-9]+"),
}
OWL_RULE = ("Every class declared at the top level of the release in the source's namespace; "
            "obsolete when the release marks the class owl:deprecated.")
MESH_RULE = ("Every descriptor, qualifier and supplementary concept record. Concepts, terms, tree "
             "numbers and descriptor-qualifier pairs are parts of a record and are left out. The "
             "yearly release leaves retired records out, so none is marked obsolete.")
IANA_RULE = ("Every registered media type, as its registry and registered name, and again in lower "
             "case, because media types ignore case. Obsolete when the registry says so beside the name.")
# entry kinds of the MeSH release that are parts of a record, not records
MESH_PARTS = {"Term", "Concept", "TreeNumber", "AllowedDescriptorQualifierPair",
              "DisallowedDescriptorQualifierPair"}


def refuse(message):
    raise SystemExit("refused: " + message)


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def open_release(path):
    """Open a release file; a zip must hold exactly one member."""
    if path.suffix != ".zip":
        return path.open("rb")
    bundle = zipfile.ZipFile(path)
    if len(bundle.namelist()) != 1:
        refuse(path.name + " does not hold exactly one file")
    return bundle.open(bundle.namelist()[0])


def owl_release(path, ontology, namespace, form):
    """Return (version, version IRI, {identifier: obsolete}) of one ontology release."""
    identities, versions, version_iris, declared, retired = [], set(), set(), set(), set()
    with open_release(path) as stream:
        depth, root = 0, None
        for event, element in ET.iterparse(stream, events=("start", "end")):
            if event == "start":
                depth += 1
                root = element if root is None else root
                continue
            depth -= 1
            if depth != 1:
                continue
            about = element.get(RDF + "about")
            if element.tag == OWL + "Ontology":
                identities.append(about)
                versions.update((child.text or "").strip() for child in element.findall(OWL + "versionInfo"))
                version_iris.update(child.get(RDF + "resource") for child in element.findall(OWL + "versionIRI"))
            if about and about.startswith(namespace):
                kinds = {child.get(RDF + "resource") for child in element.findall(RDF + "type")}
                if element.tag == OWL + "Class" or OWL.strip("{}") + "Class" in kinds:
                    declared.add(about[len(namespace):])
                if any((child.text or "").strip().lower() in ("true", "1")
                       for child in element.findall(OWL + "deprecated")):
                    retired.add(about[len(namespace):])
            root.clear()
    if identities != [ontology]:
        refuse(f"{path.name} is not {ontology}: {identities}")
    if len(versions) != 1 or not all(versions):
        refuse(f"{path.name} does not state exactly one version: {sorted(versions)}")
    odd = sorted(local for local in declared if not re.fullmatch(form, local))
    if odd:
        refuse(f"{path.name} has identifiers of another form: {odd[:10]}")
    classes = {local: local in retired for local in declared}
    return versions.pop(), (version_iris.pop() if len(version_iris) == 1 else None), classes


def mesh_release(path):
    """Return (year, counts of the kinds left out, {identifier: obsolete}) of one yearly MeSH RDF release."""
    vocabulary, left_out, years, kinds = MESH + "vocab#", {}, set(), {}
    type_predicate = b"<" + RDF.strip("{}").encode() + b"type>"
    with gzip.open(path, "rb") as stream:
        for line in stream:
            if b"vocab#active>" in line and b'"false"' in line:
                refuse(path.name + " marks records inactive: it is not a yearly release")
            if type_predicate not in line:
                continue
            subject, predicate, value = line.decode("utf-8").split(None, 2)
            if predicate.encode() == type_predicate:
                kind = value.split(">")[0].lstrip("<")
                if not kind.startswith(vocabulary):
                    refuse("unknown kind of MeSH entry: " + kind)
                kinds.setdefault(subject.strip("<>"), set()).add(kind[len(vocabulary):])
    records = {}
    for subject, names in kinds.items():
        match = re.fullmatch(re.escape(MESH) + r"([0-9]{4})/(.+)", subject)
        if not match:
            refuse("MeSH entry outside a yearly namespace: " + subject)
        years.add(match.group(1))
        if names <= MESH_PARTS:
            for name in names:
                left_out[name] = left_out.get(name, 0) + 1
            continue
        unknown = [name for name in names
                   if not (name.endswith("Descriptor") or name.startswith("SCR_")
                           or name in ("PublicationType", "CheckTag", "Qualifier"))]
        if unknown or not re.fullmatch(r"[CDQ][0-9]+", match.group(2)):
            refuse(f"unexpected MeSH record: {subject} {sorted(names)}")
        records[match.group(2)] = False
    if len(years) != 1:
        refuse(f"{path.name} mixes releases: {sorted(years)}")
    return years.pop(), dict(sorted(left_out.items())), records


def iana_release(path):
    """Return (date of the last update, {type/subtype: obsolete}) of the media type registry."""
    root = ET.parse(path).getroot()
    if root.tag != IANA + "registry" or root.get("id") != "media-types":
        refuse(path.name + " is not the media type registry")
    types, seen = {}, set()
    for registry in root.findall(IANA + "registry"):
        for record in registry.findall(IANA + "record"):
            name, _, note = (record.findtext(IANA + "name") or "").strip().partition(" ")
            if not name or (note and not re.search("obsolete|deprecated", note, re.IGNORECASE)):
                refuse(f"unexpected name in the {registry.get('id')} registry: {name} {note}")
            identifier = registry.get("id") + "/" + name
            if identifier.lower() in seen:
                refuse("media type registered twice: " + identifier)
            seen.add(identifier.lower())
            types[identifier] = types[identifier.lower()] = bool(note)
    return (root.findtext(IANA + "updated") or "").strip(), types


def encoded(value):
    return (json.dumps(value, indent=0, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--downloads", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--profile", action="append", required=True, help="repeat for each profile")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("the output directory must not exist")

    files = {}
    with (args.downloads / "logs" / "downloads.tsv").open(encoding="utf-8", newline="") as stream:
        for row in csv.reader(stream, delimiter="\t", quoting=csv.QUOTE_NONE):
            entry = dict(zip(LOG_FIELDS, row, strict=True))
            path = args.downloads / "raw" / entry["file"]
            if sha256_file(path) != entry["sha256"]:
                refuse(entry["file"] + " does not match its logged SHA-256")
            files[entry["name"]] = (path, entry)

    built, counts = {}, {}

    def add(source_id, name, version, uri, members, rule, left_out=None):
        entry = files[name][1]
        if not version or not members:
            refuse(source_id + " has no version or no identifiers")
        built[source_id] = {
            "kind": "d4d_term_index", "version": 1, "source_id": source_id, "complete": True,
            "source": {"uri": uri or entry["requested_url"], "version": version, "sha256": entry["sha256"]},
            "identifiers": sorted(members),
            "obsolete_identifiers": sorted(key for key, retired in members.items() if retired),
        }
        counts[source_id] = {"file": entry["file"], "version": version, "rule": rule,
                             "identifiers": len(members), "obsolete": sum(members.values())}
        if left_out:
            counts[source_id]["left_out"] = left_out

    for source_id, (name, ontology, namespace, form) in OWL_SOURCES.items():
        version, uri, members = owl_release(files[name][0], ontology, namespace, form)
        add(source_id, name, version, uri, members, OWL_RULE)
    year, left_out, members = mesh_release(files["mesh"][0])
    add("mesh", "mesh", year, None, members, MESH_RULE, left_out)
    updated, members = iana_release(files["iana-media-types"][0])
    add("iana-media-types", "iana-media-types", updated, None, members, IANA_RULE)

    (args.output / "indices").mkdir(parents=True)
    pins = []
    for source_id in sorted(built):
        content = encoded(built[source_id])
        (args.output / "indices" / (source_id + ".json")).write_bytes(content)
        digest = hashlib.sha256(content).hexdigest()
        counts[source_id]["index_sha256"] = digest
        pins.append({"source_id": source_id, "path": f"indices/{source_id}.json", "sha256": digest})
    policies = {}
    for profile in args.profile:
        content = encoded({"kind": "d4d_term_policy", "version": 1, "profile": profile, "sources": pins})
        (args.output / f"policy-{profile}.json").write_bytes(content)
        policies[profile] = hashlib.sha256(content).hexdigest()
    receipt = {"kind": "d4d_term_authority_receipt", "version": 1, "indices": counts,
               "policy_sha256": policies, "files": [entry for _, entry in files.values()]}
    (args.output / "receipt.json").write_text(
        json.dumps(receipt, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    for source_id in sorted(counts):
        row = counts[source_id]
        print(f"{source_id}: {row['identifiers']} identifiers, {row['obsolete']} obsolete, version {row['version']}")
    for profile, digest in policies.items():
        print(f"policy-{profile}.json {digest}")


if __name__ == "__main__":
    main()
