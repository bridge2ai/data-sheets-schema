#!/usr/bin/env python3
"""Export one offline identity index from an existing Semantic SQL database.

Purpose: reproducible local ontology membership inputs for issue 6512.
Inputs: --source, --database (an existing OAK SQLite snapshot).
Outputs: fresh --output index JSON and --receipt provenance JSON.
Date: 2026-12-02. No network access, labels, or database modifications.

The source hash identifies SQLite bytes, not downloaded OWL bytes. Completeness
means a full census of named classes in the selected namespace of this snapshot,
with recognized ontology identity and an embedded version. It does not establish
that the snapshot is current or reproduce an upstream acquisition receipt.
Unknown ontology/version metadata makes the index diagnostic-only (incomplete).
"""

import argparse
import hashlib
import json
from pathlib import Path
import re
import sqlite3


SOURCES = {
    "go": {
        "namespace": "http://purl.obolibrary.org/obo/GO_",
        "local": r"[0-9]{7}",
        "ontologies": (
            "http://purl.obolibrary.org/obo/go/extensions/go-plus.ofn",
            "http://purl.obolibrary.org/obo/go.owl",
            "http://purl.obolibrary.org/obo/go/go-basic.owl",
        ),
    },
    "mesh": {
        "namespace": "http://id.nlm.nih.gov/mesh/",
        "local": r"[A-Z][0-9]+",
        "ontologies": ("http://purl.obolibrary.org/obo/mesh.owl",),
    },
    "ncit": {
        "namespace": "http://purl.obolibrary.org/obo/NCIT_",
        "local": r"C[0-9]+",
        "ontologies": ("http://purl.obolibrary.org/obo/ncit.owl",),
    },
    "edam-data": {
        "namespace": "http://edamontology.org/data_",
        "local": r"[0-9]+",
        "ontologies": ("http://edamontology.org", "http://edamontology.org/"),
    },
    "edam-format": {
        "namespace": "http://edamontology.org/format_",
        "local": r"[0-9]+",
        "ontologies": ("http://edamontology.org", "http://edamontology.org/"),
    },
}
VERSION_PREDICATES = ("owl:versionInfo", "doap:Version", "owl:versionIRI")
OWL_DEPRECATED = "http://www.w3.org/2002/07/owl#deprecated"


def fingerprint(path):
    stat = path.stat()
    return (stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns)


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def expand(identifier, prefixes):
    if identifier.startswith("<") and identifier.endswith(">"):
        return identifier[1:-1]
    if identifier.startswith(("http://", "https://")):
        return identifier
    prefix, separator, local = identifier.partition(":")
    if separator and prefix in prefixes:
        bases = prefixes[prefix]
        if len(bases) != 1:
            raise ValueError(f"ambiguous prefix expansion for consumed identifier: {prefix!r}")
        return next(iter(bases)) + local
    return identifier


def build_index(source_id, database):
    database = database.resolve(strict=True)
    if not database.is_file():
        raise ValueError("database must be a regular file")
    for suffix in ("-wal", "-journal"):
        sidecar = Path(str(database) + suffix)
        if sidecar.exists() and sidecar.stat().st_size:
            raise ValueError("refusing database with a nonempty transaction sidecar")
    before = fingerprint(database)
    source_hash = sha256_file(database)
    spec = SOURCES[source_id]
    # immutable avoids creation of SQLite sidecars; reject active journals above.
    connection = sqlite3.connect(database.as_uri() + "?mode=ro&immutable=1", uri=True)
    try:
        connection.execute("PRAGMA query_only=ON")
        connection.execute("BEGIN")
        prefixes = {}
        for prefix, base in connection.execute("SELECT prefix, base FROM prefix"):
            # OAK may retain conflicting aliases for unrelated ontologies.
            # Resolve only identifiers actually read below; a used conflict
            # remains fatal rather than choosing an arbitrary mapping.
            prefixes.setdefault(prefix, set()).add(base)
        ontology_rows = list(connection.execute("SELECT id FROM ontology_node"))
        ontologies = sorted({expand(row[0], prefixes) for row in ontology_rows})
        selected_ontologies = [iri for iri in ontologies if iri in spec["ontologies"]]
        metadata = []
        for (identifier,) in ontology_rows:
            if expand(identifier, prefixes) not in selected_ontologies:
                continue
            for predicate, obj, value in connection.execute(
                "SELECT predicate, object, value FROM statements WHERE subject = ?",
                (identifier,),
            ):
                if predicate in VERSION_PREDICATES or predicate == "obo:date":
                    metadata.append({"ontology": expand(identifier, prefixes),
                                     "predicate": predicate,
                                     "value": value if value is not None else expand(obj, prefixes)})
        metadata.sort(key=lambda row: (row["ontology"], row["predicate"], row["value"]))
        versions = []
        for predicate in VERSION_PREDICATES:
            versions = sorted({row["value"] for row in metadata
                               if row["predicate"] == predicate and row["value"].strip()})
            if versions:
                break
        identifiers = set()
        malformed = set()
        source_classes = set()
        for (identifier,) in connection.execute("SELECT id FROM class_node"):
            iri = expand(identifier, prefixes)
            if not iri.startswith(spec["namespace"]):
                continue
            local = iri[len(spec["namespace"]):]
            source_classes.add(iri)
            if not re.fullmatch(spec["local"], local):
                malformed.add(iri)
                continue
            identifiers.add(local)
        # The deprecation property under every spelling this database could use for it: the
        # usual compact one, the full IRI with or without angle brackets, and any prefix whose
        # base begins the IRI. `expand` refuses a spelling whose prefix is ambiguous.
        spellings = {"owl:deprecated", OWL_DEPRECATED, "<" + OWL_DEPRECATED + ">"}
        spellings.update(prefix + ":" + OWL_DEPRECATED[len(base):]
                         for prefix, bases in prefixes.items() for base in bases
                         if OWL_DEPRECATED.startswith(base))
        deprecated_predicates = sorted(
            spelling for spelling in spellings
            if connection.execute("SELECT 1 FROM statements WHERE predicate = ? LIMIT 1", (spelling,)).fetchone()
            and (spelling == "owl:deprecated" or expand(spelling, prefixes) == OWL_DEPRECATED))
        obsolete = set()
        for predicate in deprecated_predicates:
            for identifier, value in connection.execute(
                "SELECT subject, value FROM statements WHERE predicate = ?", (predicate,)
            ):
                if str(value).lower() not in ("true", "1"):
                    continue
                iri = expand(identifier, prefixes)
                if iri.startswith(spec["namespace"]):
                    local = iri[len(spec["namespace"]):]
                    if local in identifiers:
                        obsolete.add(local)
    finally:
        connection.close()
    after_hash = sha256_file(database)
    if fingerprint(database) != before or after_hash != source_hash:
        raise ValueError("database changed during index extraction")
    for suffix in ("-wal", "-journal"):
        sidecar = Path(str(database) + suffix)
        if sidecar.exists() and sidecar.stat().st_size:
            raise ValueError("database acquired a transaction sidecar during extraction")
    if not identifiers:
        raise ValueError("database has no classes in the requested source namespace")
    reasons = []
    if len(selected_ontologies) != 1:
        reasons.append("expected exactly one recognized ontology identity")
    if len(versions) != 1:
        reasons.append("missing or ambiguous embedded ontology version")
    if malformed:
        reasons.append("source namespace contains class identifiers outside declared identifier syntax")
    uri = selected_ontologies[0] if len(selected_ontologies) == 1 else spec["ontologies"][0]
    index = {
        "kind": "d4d_term_index", "version": 1, "source_id": source_id,
        "source": {"uri": uri, "version": versions[0] if len(versions) == 1 else "unknown",
                   "sha256": source_hash},
        "complete": not reasons,
        "identifiers": sorted(identifiers), "obsolete_identifiers": sorted(obsolete),
    }
    receipt = {
        "kind": "d4d_term_index_export_receipt", "version": 1, "source_id": source_id,
        "source_file": database.name, "source_format": "semantic-sql-sqlite",
        "source_sha256": source_hash, "source_sha256_after": after_hash,
        "source_bytes": before[2],
        "ontology_iris": ontologies, "embedded_metadata": metadata,
        "unconsumed_ambiguous_prefixes": {
            prefix: sorted(bases) for prefix, bases in sorted(prefixes.items()) if len(bases) > 1
        },
        "prefix_policy": "Each consumed compact identifier must have one unique expansion; unrelated conflicting aliases are not resolved.",
        "namespace": spec["namespace"], "class_identifier_count": len(source_classes),
        "identifier_count": len(identifiers), "obsolete_identifier_count": len(obsolete),
        "excluded_malformed_classes": sorted(malformed), "complete": not reasons,
        "incomplete_reasons": reasons,
        "obsolete_policy": "Retain declared owl:Class identities; separately mark owl:deprecated true or 1.",
        "deprecated_predicate_spellings": deprecated_predicates,
        "scope": "Every named owl:Class in the selected namespace of this local snapshot; imports in other namespaces excluded.",
        "limitations": [
            "The source hash identifies the SQLite derivative, not original OWL bytes.",
            "Embedded ontology metadata is not an upstream acquisition receipt or proof of freshness.",
            "Completeness is relative to declared classes in this snapshot, not all registry resource kinds.",
        ],
    }
    return index, receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, choices=sorted(SOURCES))
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--receipt", type=Path, required=True)
    args = parser.parse_args()
    paths = [args.database.resolve(), args.output.resolve(), args.receipt.resolve()]
    if len(set(paths)) != 3:
        parser.error("database, index and receipt must have distinct paths")
    if args.output.exists() or args.receipt.exists():
        parser.error("output and receipt must both be fresh paths")
    index, receipt = build_index(args.source, args.database)
    encoded = (json.dumps(index, indent=2, sort_keys=True) + "\n").encode("utf-8")
    receipt["index_sha256"] = hashlib.sha256(encoded).hexdigest()
    for path in (args.output, args.receipt):
        path.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("xb") as stream:
        stream.write(encoded)
    with args.receipt.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(receipt, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"source_id": args.source, "complete": index["complete"],
                      "identifiers": len(index["identifiers"]),
                      "obsolete_identifiers": len(index["obsolete_identifiers"]),
                      "index_sha256": receipt["index_sha256"]}, sort_keys=True))


if __name__ == "__main__":
    main()
