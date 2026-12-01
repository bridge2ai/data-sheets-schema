"""Regression coverage for retained v6 evaluation fields (PR 6483, issue 6484)."""

from collections import defaultdict
from copy import deepcopy
from datetime import datetime
from html import escape
from html.parser import HTMLParser
import json

import pytest

from data_sheets_schema.rendering import rubric10_semantic as renderer


class Sections(HTMLParser):
    """Read visible text inside each report container, including nested details."""

    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.open_divs = []
        self.by_class = defaultdict(list)
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        if tag == "div":
            self.open_divs.append((dict(attrs).get("class", ""), []))

    def handle_data(self, data):
        for _, parts in self.open_divs:
            parts.append(data)

    def handle_endtag(self, tag):
        if tag == "div":
            name, parts = self.open_divs.pop()
            self.by_class[name].append(" ".join(" ".join(parts).split()))


def v6_record():
    return {
        "project": "Example <dataset>",
        "label": 'release-<record>&"rep2"',
        "instrument_id": "judge-<v6>&repeat1",
        "method": "semantic",
        "rubric": "rubric10-semantic",
        "evaluation_timestamp": "2026-11-25T12:34:56Z",
        "model": {
            "name": "judge <model>",
            "temperature": None,
            "temperature_note": "Not exposed & no <determinism> guarantee.",
        },
        "overall_score": {"total_points": 1, "max_points": 50},
        "elements": [{
            "id": 1, "name": "Consent <documentation>", "element_score": 1,
            "element_max": 5,
            "sub_elements": [{
                "name": "Consent <item>", "fields_found": ["consent & scope"],
                "score": 1, "evidence": "Source says <consent> & scope.",
                "quality_note": "Documentation score, not a finding of <improper consent>.",
                "applicability_status": "unknown",
                "applicability_evidence": "Unknown scope remains in the <denominator>.",
            }],
        }],
        "semantic_analysis": {"issues_detected": [{
            "type": "completeness <type>", "severity": "medium & uncertain",
            "fields_involved": ["consent <field>", "scope & context"],
            "description": "An issue <description> & qualification.",
            "recommendation": 'Add evidence, not <script>alert("x")</script>.',
        }]},
    }


def test_v6_identity_qualifications_and_issue_details_are_visible_and_escaped(tmp_path):
    record = v6_record()
    before = deepcopy(record)
    output = tmp_path / "report.html"
    renderer.generate_evaluation_html(record, output)
    html = output.read_text()
    sections = Sections(html).by_class
    metadata = sections["metadata-item"]
    assert "Record Label " + record["label"] in metadata
    assert "Instrument ID " + record["instrument_id"] in metadata
    assert "Temperature Not exposed" in metadata
    assert "Temperature Note " + record["model"]["temperature_note"] in metadata
    assert "Evaluation Date 2026-11-25T12:34:56Z" in metadata
    sub = record["elements"][0]["sub_elements"][0]
    for label, key in (("Evidence", "evidence"), ("Quality Note", "quality_note"),
                       ("Applicability Status", "applicability_status"),
                       ("Applicability Evidence", "applicability_evidence")):
        assert f"{label}: {sub[key]}" in sections["detail"]
    assert not any(row.startswith("Rationale:") for row in sections["detail"])
    issue = record["semantic_analysis"]["issues_detected"][0]
    assert len(sections["semantic-issue"]) == 1
    for label, key in (("Type", "type"), ("Severity", "severity"),
                       ("Description", "description"), ("Recommendation", "recommendation")):
        assert f"{label}: {issue[key]}" in sections["semantic-issue"][0]
    assert "Field(s): " + ", ".join(issue["fields_involved"]) in sections["semantic-issue"][0]
    for value in (record["label"], record["instrument_id"], record["model"]["temperature_note"],
                  sub["evidence"], sub["quality_note"], sub["applicability_evidence"],
                  issue["type"], issue["severity"], issue["description"], issue["recommendation"],
                  *issue["fields_involved"]):
        assert escape(value) in html
        assert value not in html
    assert "Fixed: 1/50 (2.0%)" in html
    assert record == before


def test_file_renderer_shows_repository_relative_json_path(tmp_path, monkeypatch):
    repository = tmp_path / "repository"
    module = repository / "src/data_sheets_schema/rendering/rubric10_semantic.py"
    monkeypatch.setattr(renderer, "__file__", str(module))
    source = repository / "data/evaluation <v6>.json"
    source.parent.mkdir(parents=True)
    source.write_text(json.dumps(v6_record()))
    output = tmp_path / "report.html"
    renderer.render_evaluation_file(source, output)
    html = output.read_text()
    assert "Evaluation JSON data/evaluation <v6>.json" in Sections(html).by_class["metadata-item"]
    assert "data/evaluation &lt;v6&gt;.json" in html
    assert str(repository) not in html


def test_external_json_path_uses_only_basename(tmp_path, monkeypatch):
    repository = tmp_path / "repository"
    module = repository / "src/data_sheets_schema/rendering/rubric10_semantic.py"
    monkeypatch.setattr(renderer, "__file__", str(module))
    source = tmp_path / "private-location" / "evaluation & source.json"
    source.parent.mkdir()
    source.write_text(json.dumps(v6_record()))
    output = tmp_path / "report.html"
    renderer.render_evaluation_file(source, output)
    html = output.read_text()
    assert "Evaluation JSON evaluation & source.json" in Sections(html).by_class["metadata-item"]
    assert str(source.parent) not in html


def test_rendering_is_byte_deterministic_across_wall_clock_changes(tmp_path, monkeypatch):
    moments = iter((datetime(2001, 1, 1), datetime(2031, 2, 3)))

    class ChangingClock:
        def now():
            return next(moments)

    # The previous renderer read this clock for each output. No sleep is needed
    # to expose dependence on render time, even within one wall-clock second.
    monkeypatch.setattr(renderer, "datetime", ChangingClock, raising=False)
    record = v6_record()
    record.pop("evaluation_timestamp")
    outputs = (tmp_path / "first.html", tmp_path / "second.html")
    for output in outputs:
        renderer.generate_evaluation_html(record, output)
    assert outputs[0].read_bytes() == outputs[1].read_bytes()
    assert "Generated on" not in outputs[0].read_text()


@pytest.mark.parametrize("layout", ["dictionary", "hybrid", "direct"])
def test_legacy_subelement_and_semantic_layouts_remain_supported(tmp_path, layout):
    sub = {"name": "Legacy item", "score": 1, "field": "old <field>",
           "rationale": "Legacy <rationale>", "semantic_note": "Legacy <note>"}
    group = {"element_id": 1, "element_name": "Legacy element", "element_score": 1}
    if layout == "direct":
        elements = [dict(group, sub_element_scores=[sub])]
    elif layout == "hybrid":
        elements = [dict(group, sub_elements={"1.1_legacy_item": sub})]
    else:
        elements = {"element_1": dict(group, sub_elements={"1.1_legacy_item": sub})}
    record = {
        "evaluation_metadata": {"dataset_id": "Legacy dataset", "temperature": 0},
        "summary_scores": {"total_score": 1, "total_max_score": 50},
        "element_scores": elements,
        "semantic_analysis": {
            "identifier_validation": {"doi": "Legacy identifier"},
            "completeness_gaps": {"high_priority_missing": ["Legacy gap"]},
            "strengths": ["Legacy strength"], "weaknesses": ["Legacy weakness"],
            "issues_detected": [{"field": "legacy field", "description": "Legacy issue",
                                 "recommendations": ["First remedy", "Second remedy"]}],
        },
        "recommendations": {"critical": ["Legacy recommendation"]},
    }
    output = tmp_path / "legacy.html"
    renderer.generate_evaluation_html(record, output)
    html = output.read_text()
    sections = Sections(html).by_class
    assert "Rationale: Legacy <rationale>" in sections["detail"]
    assert "Semantic Notes: Legacy <note>" in sections["detail"]
    assert "Fields: old <field>" in sections["detail"]
    assert "Recommendation: First remedy, Second remedy" in sections["semantic-issue"][0]
    for text in ("Legacy identifier", "Legacy gap", "Legacy strength", "Legacy weakness",
                 "Legacy recommendation", "Fixed: 1/50 (2.0%)"):
        assert text in html
    assert "Legacy &lt;rationale&gt;" in html
    assert "Record Label" not in html and "Instrument ID" not in html


@pytest.mark.parametrize("temperature, expected", [(None, "Not exposed"), (0, "0"), (0.2, "0.2")])
def test_metadata_temperature_values_and_note_are_preserved(tmp_path, temperature, expected):
    record = v6_record()
    record["evaluation_metadata"] = {
        "dataset_id": "Legacy metadata", "temperature": temperature,
        "temperature_note": "Recorded <temperature> limitation",
    }
    output = tmp_path / "temperature.html"
    renderer.generate_evaluation_html(record, output)
    metadata = Sections(output.read_text()).by_class["metadata-item"]
    assert "Temperature " + expected in metadata
    assert "Temperature Note Recorded <temperature> limitation" in metadata
