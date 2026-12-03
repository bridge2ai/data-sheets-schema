"""Preserve historical v8 facts and publication identity (#5055, #5056)."""

import hashlib
import json
from pathlib import Path

import pytest
import yaml

from scripts.adhoc.render_v8_standards_explorer import (
    CSS,
    PublicationRenderer,
    verify_values,
)


def test_recursive_display_preserves_mixed_lists_false_null_and_markup():
    renderer = object.__new__(PublicationRenderer)
    data = {
        "funders": [{"grantor": "NIH", "grants": [{"grant_number": "OT2-123"}], "source_caveats": "Keep <id> & caveats"}],
        "creators": [{"name": "Consortium", "notes": "All fields stay"}],
        "mixed": [{"id": "first"}, {"id": "second"}, {"id": "third"}, "fourth"],
        "values": [False, True, None, 0, "", "false", "null"],
        "<script>": '<img src=x onerror="alert(1)">',
    }
    output = renderer.format_value(data)
    verify_values(data, output)
    assert "<script>" not in output
    assert "<img" not in output
    assert "Keep &lt;id&gt; &amp; caveats" in output
    assert "Grant Number" in output
    assert "Source Caveats" in output
    with pytest.raises(ValueError, match="HTML changed source values"):
        verify_values(data, output.replace("OT2-123", "OT2-999"))


def test_url_attribute_is_escaped():
    renderer = object.__new__(PublicationRenderer)
    value = 'https://example.org/"onmouseover="alert(1)'
    output = renderer.format_value(value)
    assert 'href="https://example.org/&quot;onmouseover=&quot;alert(1)"' in output
    verify_values(value, output)


@pytest.mark.corpus
def test_published_bundle_matches_historical_sources_and_all_scalar_values():
    root = Path(__file__).resolve().parents[1]
    manifest = json.loads((root / "src/html/output/v8-publication.json").read_text())
    expected = {"AI_READI": ("04g", 2), "CM4AI": ("04g", 3), "CHORUS": ("04f", 2), "VOICE": ("04f", 1)}
    assert len(manifest["records"]) == 4
    assert {r["project"] for r in manifest["records"]} == set(expected)
    for record in manifest["records"]:
        source = (root / record["source"]).read_bytes()
        provenance = (root / record["provenance"]).read_bytes()
        output = (root / record["html"]).read_bytes()
        assert hashlib.sha256(source).hexdigest() == record["source_sha256"]
        assert hashlib.sha256(provenance).hexdigest() == record["provenance_sha256"]
        assert hashlib.sha256(output).hexdigest() == record["html_sha256"]
        date_suffix, replicate = expected[record["project"]]
        assert record["run_label"] == f'2026-09-{date_suffix}_claude-opus-5-api-generic-v8_rep{replicate}'
        assert record["replicate"] == replicate
        assert record["recorded_canonical_decision"] == yaml.safe_load(provenance)["canonical"]
        html = output.decode("utf-8")
        assert verify_values(yaml.safe_load(source), html) == record["source_scalar_count"]
        assert f"Historical v8 datasheet · Replicate {replicate} · Generation schema 2.0.0" in html
        assert "previously selected v8 canonical" in html
        assert "HTML rendered on 2026-10-16" in html
        assert "<style>\n" + CSS + "</style>" in html
        assert '<div class="d4d-v8">' in html
        assert 'rel="stylesheet"' not in html  # Embedded portal has no relative CSS asset.
        assert f'/blob/{manifest["source_commit"]}/{record["source"]}' in html
    css = (root / manifest["css"]["path"]).read_bytes()
    assert hashlib.sha256(css).hexdigest() == manifest["css"]["sha256"]
    assert css.decode() == CSS


@pytest.mark.corpus
def test_voice_placeholders_and_aireadi_grants_survive_publication():
    output = Path(__file__).resolve().parents[1] / "src/html/output"
    voice = (output / "D4D_-_VOICE_v8_human_readable.html").read_text()
    assert "sub-&lt;id&gt;/ses-&lt;id&gt;/audio" in voice
    ai_readi = (output / "D4D_-_AI-READI_v8_human_readable.html").read_text()
    assert "OT2OD032644" in ai_readi
    assert "Source Caveats" in ai_readi


def test_the_publication_class_formats_every_item_of_a_rendered_page():
    """The page template must ask this class for lists too (#6502; review 4 of pull request 6510)."""
    data = {"title": "Example dataset", "keywords": ["first", "second"],
            "creators": [{"name": "Person A", "notes": "All fields stay"}],
            "funders": [{"grantor": "Fund A", "grants": [{"grant_number": "EX-0001"}]}]}
    page = PublicationRenderer().render_to_html(data, "Example dataset")
    assert verify_values(data, page) == 7  # every scalar of the record, counted by the class's own check
    assert "<table" not in page


def test_a_title_taken_from_a_collection_is_escaped_for_this_class_as_for_every_class():
    """The class passes an escaped title; a title that the renderer takes from the record is escaped there (#6520)."""
    page = PublicationRenderer().render_to_html({"DatasetCollection": {"resources": [{"title": "A & B <x>"}]}}, "Example dataset")
    assert "<h1>A &amp; B &lt;x&gt;</h1>" in page


def test_labels_are_escaped_once_for_this_class():
    """The page template escapes an item's label, so this class hands it plain text (#6542)."""
    data = {"participant's note": "x", "a & b": {"c < d": "y"}}
    page = PublicationRenderer().render_to_html(data, "Example dataset")
    assert "Participant's Note" in page
    assert "A &amp; B" in page
    assert "<dt>C &lt; D</dt>" in page
    assert "&amp;amp;" not in page and "&amp;lt;" not in page and "&amp;#x27;" not in page
    assert verify_values(data, page) == 2
