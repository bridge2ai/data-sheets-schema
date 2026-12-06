"""The term-list builder counts declarations only, keeps retired identifiers and stops at surprises (issue 6512)."""
import gzip
import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/adhoc/build_term_authorities_20261204.py"
SPEC = importlib.util.spec_from_file_location("term_authority_builder_6512", SCRIPT)
builder = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(builder)

HOME = "https://example.org/terms"
OWL = """<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"
    xmlns:rdfs="http://www.w3.org/2000/01/rdf-schema#" xmlns:owl="http://www.w3.org/2002/07/owl#">
  <owl:Ontology rdf:about="https://example.org/terms"><owl:versionInfo>7</owl:versionInfo></owl:Ontology>
  <owl:Class rdf:about="https://example.org/terms/T_1"/>
  <owl:Class rdf:about="https://example.org/terms/T_2"><owl:deprecated>true</owl:deprecated></owl:Class>
  <owl:Class rdf:about="https://example.org/terms/T_3">
    <rdfs:subClassOf><owl:Class rdf:about="https://example.org/terms/T_9"/></rdfs:subClassOf>
  </owl:Class>
  <rdf:Description rdf:about="https://example.org/terms/T_3"><owl:deprecated>true</owl:deprecated></rdf:Description>
  <rdf:Description rdf:about="https://example.org/terms/T_4">
    <rdf:type rdf:resource="http://www.w3.org/2002/07/owl#Class"/>
  </rdf:Description>
  <owl:Class rdf:about="https://example.org/other/T_5"/>
</rdf:RDF>"""
TYPE = "http://www.w3.org/1999/02/22-rdf-syntax-ns#type"
RELEASE = """<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#" xmlns:owl="http://www.w3.org/2002/07/owl#">
  <owl:Ontology rdf:about="%s"><owl:versionInfo>1</owl:versionInfo></owl:Ontology>%s
</rdf:RDF>"""
# identifier shapes each source's real release holds; EFO also keeps a six-digit class it published by mistake
RELEASE_SHAPES = {"go": ["0008150"], "efo": ["0001444", "000910"], "ncit": ["C25464"],
                  "edam-data": ["2526"], "edam-format": ["3752"]}
IANA = """<registry xmlns="http://www.iana.org/assignments" id="media-types"><updated>2026-01-02</updated>
  <registry id="application"><record><name>A2L</name></record>
    <record><name>old - DEPRECATED in favor of new</name></record>%s</registry></registry>"""


def saved(tmp_path, text, name="release.xml"):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def mesh(tmp_path, *entries, extra=""):
    path = tmp_path / "mesh.nt.gz"
    lines = "".join(f"<http://id.nlm.nih.gov/mesh/{entry}> <{TYPE}> <http://id.nlm.nih.gov/mesh/vocab#{kind}> .\n"
                    for entry, kind in entries)
    path.write_bytes(gzip.compress((lines + extra).encode("utf-8")))
    return path


def test_owl_release_lists_declared_classes_and_marks_retired_ones(tmp_path):
    version, _, members = builder.owl_release(saved(tmp_path, OWL), HOME, HOME + "/T_", "[0-9]+")
    assert version == "7"
    assert members == {"1": False, "2": True, "3": True, "4": False}


@pytest.mark.parametrize("source_id", sorted(builder.OWL_SOURCES))
def test_each_source_form_admits_every_identifier_shape_its_release_holds(tmp_path, source_id):
    """A form narrower than the release stops the build of the real files; the shapes are the source's own."""
    _, ontology, namespace, form = builder.OWL_SOURCES[source_id]
    classes = "".join(f'\n  <owl:Class rdf:about="{namespace}{local}"/>' for local in RELEASE_SHAPES[source_id])
    _, _, members = builder.owl_release(saved(tmp_path, RELEASE % (ontology, classes)), ontology, namespace, form)
    assert members == dict.fromkeys(RELEASE_SHAPES[source_id], False)


@pytest.mark.parametrize("old, new, message", [
    ("T_4", "T_four", "another form"),
    ("<owl:versionInfo>7</owl:versionInfo>", "", "exactly one version"),
    ('rdf:about="https://example.org/terms">', 'rdf:about="https://example.org/fake">', "is not"),
])
def test_owl_release_stops_at_surprises(tmp_path, old, new, message):
    with pytest.raises(SystemExit, match=message):
        builder.owl_release(saved(tmp_path, OWL.replace(old, new)), HOME, HOME + "/T_", "[0-9]+")


def test_mesh_release_keeps_records_and_counts_their_parts(tmp_path):
    year, left_out, members = builder.mesh_release(mesh(
        tmp_path, ("2026/D000001", "TopicalDescriptor"), ("2026/Q000002", "Qualifier"),
        ("2026/C000003", "SCR_Chemical"), ("2026/D01", "TreeNumber"), ("2026/T000004", "Term")))
    assert year == "2026"
    assert left_out == {"Term": 1, "TreeNumber": 1}
    assert members == {"C000003": False, "D000001": False, "Q000002": False}


@pytest.mark.parametrize("entries, extra, message", [
    ([("2026/D000001", "TopicalDescriptor"), ("2025/D000002", "TopicalDescriptor")], "", "mixes releases"),
    ([("2026/D000001", "NewKind")], "", "unexpected MeSH record"),
    ([("D000001", "TopicalDescriptor")], "", "outside a yearly namespace"),
    ([("2026/D000001", "TopicalDescriptor")],
     '<http://id.nlm.nih.gov/mesh/2026/D000002> <http://id.nlm.nih.gov/mesh/vocab#active> "false" .\n',
     "not a yearly release"),
])
def test_mesh_release_stops_at_surprises(tmp_path, entries, extra, message):
    with pytest.raises(SystemExit, match=message):
        builder.mesh_release(mesh(tmp_path, *entries, extra=extra))


def test_media_types_are_listed_as_registered_and_in_lower_case(tmp_path):
    updated, members = builder.iana_release(saved(tmp_path, IANA % ""))
    assert updated == "2026-01-02"
    assert members == {"application/A2L": False, "application/a2l": False, "application/old": True}


@pytest.mark.parametrize("record, message", [
    ("<record><name>a2l</name></record>", "registered twice"),
    ("<record><name>odd (see notes)</name></record>", "unexpected name"),
])
def test_media_types_stop_at_surprises(tmp_path, record, message):
    with pytest.raises(SystemExit, match=message):
        builder.iana_release(saved(tmp_path, IANA % record))
