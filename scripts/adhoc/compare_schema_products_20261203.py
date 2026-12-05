#!/usr/bin/env python3
"""Compare the generated schema products with an earlier commit, 2026-12-03.

Purpose: show what schema 3.3.0 changes in the generated files apart from what a rebuild
changes by itself (dates, and the order of OWL blank nodes).
Inputs: argv[1], the earlier commit; the checkout it is run from (repository root).
Outputs: on stdout, per merged schema its slot counts (for CoreDataset also how many have an entry
in the curated SKOS alignment) and parsed differences, per comprehensive SSSOM table the rows that
differ once dates are removed, and the OWL triples found in one graph only. Takes about two
minutes (OWL). Reads only.
"""
import re
import subprocess
import sys
from pathlib import Path

import yaml
from linkml_runtime import SchemaView
from rdflib import Graph
from rdflib.compare import graph_diff, to_isomorphic

SCHEMA = "src/data_sheets_schema/schema/"
EXCHANGE = "src/data_sheets_schema/semantic_exchange/d4d_rocrate_sssom_"
ALIGNMENT = "src/data_sheets_schema/semantic_exchange/d4d_rocrate_skos_alignment.ttl"
CORE_CLASSES = ("CoreDataset", "CoreDatasetCollection", "CoreDistribution")


def earlier(path):
    return subprocess.check_output(["git", "show", f"{sys.argv[1]}:{path}"], text=True)


def differences(old, new, at=""):
    if isinstance(old, dict) and isinstance(new, dict):
        for key in sorted(set(old) | set(new), key=str):
            if key not in new:
                yield f"removed {at}{key}: {str(old[key])[:80]}"
            elif key not in old:
                yield f"added {at}{key}"
            else:
                yield from differences(old[key], new[key], f"{at}{key}.")
    elif old != new:
        yield f"changed {at.rstrip('.')}: {str(old)[:70]!r} -> {str(new)[:70]!r}"


def counts(text):
    view = SchemaView(text)
    names = {c: {s.name for s in view.class_induced_slots(c)} for c in view.all_classes()}
    out = {"slots": len(view.all_slots()), **{c: len(names[c]) for c in ("Dataset", *CORE_CLASSES) if c in names}}
    if "CoreDataset" in names:
        out["the three core classes"] = len(set().union(*(names[c] for c in CORE_CLASSES)))
        aligned = re.findall(r"^d4d:(\w+)\s", Path(ALIGNMENT).read_text(encoding="utf-8"), re.M)
        out["CoreDataset slots in the SKOS alignment"] = len(names["CoreDataset"] & set(aligned))
    return out


for name in ("data_sheets_schema_all.yaml", "data_sheets_schema_core_all.yaml"):
    old, new = earlier(SCHEMA + name), Path(SCHEMA + name).read_text(encoding="utf-8")
    print(f"{name}\n  counts {counts(old)}\n      -> {counts(new)}")
    for line in differences(yaml.safe_load(old), yaml.safe_load(new)):
        print("  " + line)

for name in ("comprehensive.tsv", "uri_comprehensive.tsv"):
    old, new = (re.sub(r"\b20\d\d-\d\d-\d\d\b", "DATE", text).splitlines()
                for text in (earlier(EXCHANGE + name), Path(EXCHANGE + name).read_text(encoding="utf-8")))
    print(f"{EXCHANGE.rsplit('/', 1)[1]}{name}")
    for sign, lines, other in (("-", old, new), ("+", new, old)):
        for line in lines:
            if line not in other:
                print(f"  {sign} {line[:110]}")

OWL = "project/owl/data_sheets_schema.owl.ttl"
old, new = (to_isomorphic(Graph().parse(data=text, format="turtle"))
            for text in (earlier(OWL), Path(OWL).read_text(encoding="utf-8")))
_, removed, added = graph_diff(old, new)
print(f"{OWL}\n  triples {len(old)} -> {len(new)}; in one graph only: {len(removed)} and {len(added)}")
for sign, graph in (("-", removed), ("+", added)):
    for subject in sorted({str(s) for s, _, _ in graph if not str(s).startswith("cb")}):
        print(f"  {sign} {subject}: " + ", ".join(sorted(
            f"{str(p).rsplit('/', 1)[-1].rsplit('#', 1)[-1]} {str(o)[:60]}"
            for s, p, o in graph if str(s) == subject))[:260])
