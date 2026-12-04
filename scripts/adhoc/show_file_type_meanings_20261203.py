#!/usr/bin/env python3
"""Show what reads the meaning of a file-type value, 2026-12-03.

Purpose: schema 3.3.0 removes the meaning of five file-type values (issue 6521). Two places use a
meaning: RDF export, and the prompts that copy whole permissible values (schema_semantics.py and
fitness_schema.py). This prints both for three values, so two checkouts can be compared.
Inputs: the merged schema and the Python model of the checkout it is run from (repository root).
Outputs: on stdout, one line per value. Reads only.
"""
import importlib.util
import json
import sys

from linkml_runtime import SchemaView
from linkml_runtime.dumpers import rdflib_dumper

from data_sheets_schema.schema_semantics import _plain

MODEL = "src/data_sheets_schema/datamodel/data_sheets_schema.py"
view = SchemaView("src/data_sheets_schema/schema/data_sheets_schema_all.yaml")
spec = importlib.util.spec_from_file_location("model", MODEL)
model = importlib.util.module_from_spec(spec)
sys.modules["model"] = model
spec.loader.exec_module(model)

for value in ("documentation_file", "metadata_file", "code_file"):
    graph = rdflib_dumper.as_rdf_graph(model.File(id="https://example.org/f", file_type=value), schemaview=view)
    rdf = [o.n3() for _, p, o in graph if str(p).endswith("fileType")]
    print(value, "| RDF", *rdf, "| prompt entry", json.dumps(_plain(view.get_enum("FileTypeEnum").permissible_values[value])))
