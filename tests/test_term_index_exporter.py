"""Offline SQLite identity export rejects ambiguity only when it is consumed."""

import importlib.util
from pathlib import Path
import sqlite3
import sys

import pytest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts/adhoc/build_term_indices_6512_20261202.py"
SPEC = importlib.util.spec_from_file_location("term_index_exporter_6512", SCRIPT)
exporter = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(exporter)


def database(tmp_path):
    path = tmp_path / "edam.db"
    with sqlite3.connect(path) as connection:
        connection.executescript("""
            CREATE TABLE prefix (prefix TEXT, base TEXT);
            CREATE TABLE statements (subject TEXT, predicate TEXT, object TEXT, value TEXT);
            CREATE VIEW class_node AS SELECT DISTINCT subject AS id FROM statements
                WHERE predicate='rdf:type' AND object='owl:Class';
            CREATE VIEW ontology_node AS SELECT DISTINCT subject AS id FROM statements
                WHERE predicate='rdf:type' AND object='owl:Ontology';
        """)
        connection.executemany("INSERT INTO prefix VALUES (?, ?)", [
            ("EDAM", "http://edamontology.org/"),
            ("unused", "https://example.test/first/"),
            ("unused", "https://example.test/second/"),
        ])
        connection.executemany("INSERT INTO statements VALUES (?, ?, ?, ?)", [
            ("<http://edamontology.org>", "rdf:type", "owl:Ontology", None),
            ("<http://edamontology.org>", "doap:Version", None, "synthetic-1"),
            ("EDAM:data_0006", "rdf:type", "owl:Class", None),
            ("EDAM:data_0007", "rdf:type", "owl:Class", None),
            ("EDAM:data_0007", "owl:deprecated", None, "true"),
            ("EDAM:format_1915", "rdf:type", "owl:Class", None),
        ])
    return path


database = pytest.fixture(database)


def _main_args(monkeypatch, database, tmp_path):
    output, receipt = tmp_path / "index.json", tmp_path / "receipt.json"
    monkeypatch.setattr(sys, "argv", [str(SCRIPT), "--source", "edam-data",
        "--database", str(database), "--output", str(output), "--receipt", str(receipt)])
    return output, receipt


def test_unused_conflicts_are_disclosed_without_changing_membership(database):
    before = database.read_bytes()
    index, receipt = exporter.build_index("edam-data", database)
    assert index["identifiers"] == ["0006", "0007"]
    assert index["obsolete_identifiers"] == ["0007"]
    assert index["complete"] is True
    assert receipt["unconsumed_ambiguous_prefixes"] == {"unused": [
        "https://example.test/first/", "https://example.test/second/"]}
    assert receipt["source_sha256"] == receipt["source_sha256_after"]
    assert database.read_bytes() == before
    assert exporter.build_index("edam-data", database) == (index, receipt)


def test_identical_duplicate_mappings_are_unambiguous(database):
    with sqlite3.connect(database) as connection:
        connection.execute("INSERT INTO prefix VALUES (?, ?)", ("EDAM", "http://edamontology.org/"))
    index, receipt = exporter.build_index("edam-data", database)
    assert index["complete"] is True
    assert index["identifiers"] == ["0006", "0007"]
    assert "EDAM" not in receipt["unconsumed_ambiguous_prefixes"]


def test_used_conflict_refuses_before_writing_artifacts(database, tmp_path, monkeypatch):
    with sqlite3.connect(database) as connection:
        connection.execute("INSERT INTO prefix VALUES (?, ?)", ("EDAM", "https://example.test/other/"))
    before = database.read_bytes()
    output, receipt = _main_args(monkeypatch, database, tmp_path)
    with pytest.raises(ValueError, match="consumed identifier: 'EDAM'"):
        exporter.main()
    assert not output.exists() and not receipt.exists()
    assert database.read_bytes() == before


def test_ambiguous_version_identifier_is_also_refused(database):
    with sqlite3.connect(database) as connection:
        connection.executemany("INSERT INTO prefix VALUES (?, ?)", [
            ("REL", "https://example.test/releases/"),
            ("REL", "https://example.test/other/"),
        ])
        connection.execute("INSERT INTO statements VALUES (?, ?, ?, ?)",
            ("<http://edamontology.org>", "owl:versionIRI", "REL:synthetic-1", None))
    with pytest.raises(ValueError, match="consumed identifier: 'REL'"):
        exporter.build_index("edam-data", database)


def test_full_iris_do_not_depend_on_unused_compact_prefixes(database):
    with sqlite3.connect(database) as connection:
        connection.execute("INSERT INTO prefix VALUES (?, ?)", ("EDAM", "https://example.test/other/"))
        connection.execute("UPDATE statements SET subject=replace(subject, 'EDAM:', 'http://edamontology.org/')")
    index, receipt = exporter.build_index("edam-data", database)
    assert index["identifiers"] == ["0006", "0007"]
    assert index["obsolete_identifiers"] == ["0007"]
    assert index["complete"] is True
    assert len(receipt["unconsumed_ambiguous_prefixes"]["EDAM"]) == 2


def test_missing_version_never_claims_complete(database):
    with sqlite3.connect(database) as connection:
        connection.execute("DELETE FROM statements WHERE predicate='doap:Version'")
    index, receipt = exporter.build_index("edam-data", database)
    assert index["complete"] is False and index["source"]["version"] == "unknown"
    assert receipt["incomplete_reasons"] == ["missing or ambiguous embedded ontology version"]


def test_source_byte_change_aborts_before_artifacts(database, tmp_path, monkeypatch):
    real_hash = exporter.sha256_file
    calls = []

    def changed_hash(path):
        calls.append(path)
        if len(calls) == 2:
            with sqlite3.connect(path) as connection:
                connection.execute("INSERT INTO prefix VALUES (?, ?)", ("new", "https://example.test/new/"))
        return real_hash(path)

    monkeypatch.setattr(exporter, "sha256_file", changed_hash)
    output, receipt = _main_args(monkeypatch, database, tmp_path)
    with pytest.raises(ValueError, match="changed during index extraction"):
        exporter.main()
    assert len(calls) == 2
    assert not output.exists() and not receipt.exists()


@pytest.mark.parametrize("spelling", ["<http://www.w3.org/2002/07/owl#deprecated>",
                                      "http://www.w3.org/2002/07/owl#deprecated"])
def test_deprecation_written_as_a_full_iri_is_still_obsolete(database, spelling):
    """A database may spell the property in full; the class must not become a valid member."""
    with sqlite3.connect(database) as connection:
        connection.execute("UPDATE statements SET predicate = ? WHERE predicate = 'owl:deprecated'", (spelling,))
    index, receipt = exporter.build_index("edam-data", database)
    assert index["identifiers"] == ["0006", "0007"] and index["obsolete_identifiers"] == ["0007"]
    assert receipt["deprecated_predicate_spellings"] == [spelling]


def test_deprecation_under_a_prefix_that_expands_to_it_is_still_obsolete(database):
    """The spelling need not contain the word: any prefix may expand to the property."""
    with sqlite3.connect(database) as connection:
        connection.execute("INSERT INTO prefix VALUES (?, ?)", ("retirement", "http://www.w3.org/2002/07/owl#depre"))
        connection.execute("UPDATE statements SET predicate = 'retirement:cated' WHERE predicate = 'owl:deprecated'")
    index, receipt = exporter.build_index("edam-data", database)
    assert index["obsolete_identifiers"] == ["0007"]
    assert receipt["deprecated_predicate_spellings"] == ["retirement:cated"]


def test_an_ambiguous_deprecation_prefix_is_refused(database):
    with sqlite3.connect(database) as connection:
        connection.executemany("INSERT INTO prefix VALUES (?, ?)", [
            ("retirement", "http://www.w3.org/2002/07/owl#depre"), ("retirement", "https://example.test/other/")])
        connection.execute("UPDATE statements SET predicate = 'retirement:cated' WHERE predicate = 'owl:deprecated'")
    with pytest.raises(ValueError, match="ambiguous prefix"):
        exporter.build_index("edam-data", database)
