"""PR 6483 / issue 6484: retain v6 interpretation and identity in Rubric20 HTML."""
from copy import deepcopy
from datetime import datetime
import json
from types import SimpleNamespace

from bs4 import BeautifulSoup

from data_sheets_schema.rendering import rubric20_semantic as renderer
from tests.test_evaluation.test_semantic_evaluation_contract import _rubric20_record


def _record():
    result = _rubric20_record(label='release-<record> & "rep2"', instrument_id='scope-v6<&>')
    result['model'].update(temperature=None,
        temperature_note='Runtime temperature is not exposed; <no> deterministic-score guarantee.')
    return result


def _metadata(page):
    return {row.select_one('.metadata-label').get_text(strip=True):
            row.select_one('.metadata-value').get_text(' ', strip=True)
            for row in page.select('.metadata-item')}


def test_v6_file_header_retains_identity_source_and_temperature_note(tmp_path, monkeypatch):
    repository = tmp_path / 'checkout'
    source = repository / 'data/evaluations/score & example.json'
    source.parent.mkdir(parents=True)
    record = _record()
    source.write_text(json.dumps(record), encoding='utf-8')
    original = source.read_bytes()
    monkeypatch.setattr(renderer, '__file__',
        str(repository / 'src/data_sheets_schema/rendering/rubric20_semantic.py'))
    monkeypatch.chdir(tmp_path)
    output = tmp_path / 'report.html'

    renderer.render_evaluation_file(source, output)

    text = output.read_text(encoding='utf-8')
    header = BeautifulSoup(text.split('<div class="score-card">', 1)[0], 'html.parser')
    metadata = _metadata(header)
    assert metadata['Record Label'] == record['label']
    assert metadata['Instrument ID'] == record['instrument_id']
    assert metadata['Evaluation JSON'] == 'data/evaluations/score & example.json'
    assert metadata['Temperature'] == 'Not exposed'
    assert metadata['Temperature Note'] == record['model']['temperature_note']
    assert metadata['Evaluation Date'] == record['evaluation_timestamp']
    assert header.find('record') is None and header.find('no') is None
    assert 'score &amp; example.json' in text
    assert str(tmp_path) not in text
    assert source.read_bytes() == original


def test_v6_issues_keep_each_description_and_recommendation_as_text(tmp_path):
    record = _record()
    record['semantic_analysis']['issues_detected'] = [
        {'type': '<completeness>', 'severity': 'high', 'fields_involved': ['<root>', 'other'],
         'description': '<script>invented()</script> & missing documentation',
         'recommendation': 'Document the <missing> evidence.',
         'recommendations': 'Old wording must not override the singular value.'},
        {'type': 'legacy', 'severity': 'low" onclick="invented()', 'field': 'legacy.field',
         'description': 'Independent second issue.',
         'recommendations': ['First legacy action <one>.', 'Second legacy action & detail.']},
    ]
    original = deepcopy(record)
    output = tmp_path / 'issues.html'
    renderer.generate_evaluation_html(record, output)
    page = BeautifulSoup(output.read_text(encoding='utf-8'), 'html.parser')
    issues = page.select('.issue-item')
    assert len(issues) == 2
    for issue, expected in zip(issues, record['semantic_analysis']['issues_detected']):
        visible = issue.get_text(' ', strip=True)
        assert expected['type'] in visible
        assert expected['severity'].upper() in visible
        assert expected['description'] in visible
        recommendations = expected.get('recommendation', expected['recommendations'])
        if isinstance(recommendations, str):
            recommendations = [recommendations]
        assert all(recommendation in visible for recommendation in recommendations)
    assert 'Old wording must not override' not in issues[0].get_text()
    assert '<root>, other' in issues[0].get_text()
    assert 'legacy.field' in issues[1].get_text()
    assert page.find('script') is None and page.find('missing') is None
    assert issues[1].select_one('.issue-severity').get('onclick') is None
    assert record == original


def test_legacy_metadata_numeric_temperature_and_plural_string_still_render(tmp_path):
    record = _rubric20_record()
    record['semantic_analysis']['issues_detected'] = [
        {'type': 'legacy', 'severity': 'medium', 'fields_involved': 'legacy.field',
         'recommendations': 'Retain this older recommendation.'}]
    output = tmp_path / 'legacy.html'
    renderer.generate_evaluation_html(record, output)
    page = BeautifulSoup(output.read_text(encoding='utf-8'), 'html.parser')
    metadata = _metadata(page)
    assert metadata['Temperature'] == '0.0'
    assert 'Record Label' not in metadata and 'Instrument ID' not in metadata
    assert 'Evaluation JSON' not in metadata and 'Temperature Note' not in metadata
    assert 'Retain this older recommendation.' in page.select_one('.issue-item').get_text()
    assert 'Fixed: 83/88 (94.3%)' in page.get_text()
    assert 'N/A-adjusted: 83/83 (100.0%)' in page.get_text()


def test_null_temperature_without_note_is_distinct_from_missing_temperature(tmp_path):
    record = _rubric20_record()
    record['model']['temperature'] = None
    output = tmp_path / 'temperature.html'
    renderer.generate_evaluation_html(record, output)
    metadata = _metadata(BeautifulSoup(output.read_text(encoding='utf-8'), 'html.parser'))
    assert metadata['Temperature'] == 'Not exposed'
    assert 'Temperature Note' not in metadata
    del record['model']['temperature']
    renderer.generate_evaluation_html(record, output)
    metadata = _metadata(BeautifulSoup(output.read_text(encoding='utf-8'), 'html.parser'))
    assert metadata['Temperature'] == 'N/A'


def test_external_input_displays_basename_without_private_parent_path(tmp_path, monkeypatch):
    repository = tmp_path / 'checkout'
    monkeypatch.setattr(renderer, '__file__',
        str(repository / 'src/data_sheets_schema/rendering/rubric20_semantic.py'))
    source = tmp_path / 'private-parent/evaluation.json'
    source.parent.mkdir()
    source.write_text(json.dumps(_record()), encoding='utf-8')
    output = tmp_path / 'external.html'
    renderer.render_evaluation_file(source, output)
    text = output.read_text(encoding='utf-8')
    metadata = _metadata(BeautifulSoup(text, 'html.parser'))
    assert metadata['Evaluation JSON'] == 'evaluation.json'
    assert 'private-parent' not in text and str(tmp_path) not in text


def _question_details(question):
    return {detail.select_one('.detail-label').get_text(strip=True):
            detail.select_one('.detail-content').get_text(' ', strip=True)
            for detail in question.select('.detail')}


def test_applicability_remains_question_local_and_preserves_presence(tmp_path):
    record = _record()
    questions = [q for category in record['categories'] for q in category['questions']]
    questions[0].update(applicability_status='unknown',
        applicability_evidence='The caller did not independently declare human-subject applicability.')
    questions[1].update(applicability_status='', applicability_evidence='')
    questions[2].update(applicability_status=None, applicability_evidence=None)
    original = deepcopy(record)
    output = tmp_path / 'applicability.html'
    renderer.generate_evaluation_html(record, output)
    page = BeautifulSoup(output.read_text(encoding='utf-8'), 'html.parser')
    rendered = page.select('.question')
    assert len(rendered) == len(questions) == 20
    for question, expected in zip(rendered, questions):
        details = _question_details(question)
        for key, label in [('applicability_status', 'Applicability Status'),
                           ('applicability_evidence', 'Applicability Evidence')]:
            if expected.get(key) is None:
                assert label not in details
            else:
                assert details[label] == expected[key]
    assert 'N/A (excluded)' in rendered[10].select_one('.question-score').get_text()
    assert 'Fixed: 83/88 (94.3%)' in page.select_one('.score-card').get_text()
    assert 'N/A-adjusted: 83/83 (100.0%)' in page.select_one('.score-card').get_text()
    assert record == original


def test_question_and_category_text_preserve_literal_markup(tmp_path):
    record = _record()
    probe = 'literal <span data-review-probe="sentinel">annotation</span> & <missing-value>'
    category = record['categories'][0]
    category['name'] = 'Category ' + probe
    question = category['questions'][0]
    for key in ['id', 'name', 'score_type', 'quality_note', 'evidence',
                'semantic_analysis', 'applicability_status', 'applicability_evidence']:
        question[key] = key + ': ' + probe
    original = deepcopy(record)
    output = tmp_path / 'question-markup.html'
    renderer.generate_evaluation_html(record, output)
    page = BeautifulSoup(output.read_text(encoding='utf-8'), 'html.parser')
    section = page.select_one('.category-section')
    rendered = section.select_one('.question')
    assert page.select_one('.category-title').get_text() == category['name']
    assert section.select_one('h3').get_text() == category['name']
    assert rendered.select_one('.question-number').get_text() == 'Q' + question['id'] + '.'
    assert question['name'] in rendered.select_one('.question-title').get_text()
    assert rendered.select_one('.badge').get_text() == question['score_type']
    assert rendered.select_one('.question-score').get_text() == f"{question['score']}/{question['max_score']}"
    details = _question_details(rendered)
    for key, label in [('quality_note', 'Assessment'), ('evidence', 'Evidence Found'),
                       ('semantic_analysis', 'Semantic Analysis'),
                       ('applicability_status', 'Applicability Status'),
                       ('applicability_evidence', 'Applicability Evidence')]:
        assert details[label] == question[key]
    assert page.select('[data-review-probe], missing-value') == []
    assert record == original


def test_metadata_summary_and_overall_text_preserve_literal_markup(tmp_path):
    record = _record()
    probe = '<text-probe>literal & text</text-probe>'
    for key in ['project', 'rubric', 'evaluation_timestamp']:
        record[key] = key + ': ' + probe
    record['d4d_file'] = 'file & <file-probe>.yaml'
    record['model']['name'] = 'Model ' + probe
    record['model']['temperature'] = probe
    summary_key = 'check_<key-probe>'
    record['semantic_analysis']['correctness_checks'] = {summary_key: 'Valid ' + probe}
    record['semantic_analysis']['consistency_checks'] = {
        key: key + ': ' + probe for key in ['passed', 'failed', 'warnings']}
    for key in ['strengths', 'weaknesses', 'recommendations']:
        record['overall_score'][key] = [key + ': ' + probe]
    output = tmp_path / 'summary-markup.html'
    renderer.generate_evaluation_html(record, output)
    page = BeautifulSoup(output.read_text(encoding='utf-8'), 'html.parser')
    metadata = _metadata(page)
    for label, value in [('Project', record['project']), ('Rubric Type', record['rubric']),
                         ('Evaluation Date', record['evaluation_timestamp']),
                         ('D4D File', record['d4d_file']),
                         ('Evaluator Model', record['model']['name']),
                         ('Temperature', probe)]:
        assert metadata[label] == value
    assert page.title.get_text() == 'Rubric20-Semantic Evaluation: ' + record['project']
    sections = page.select('.semantic-section')
    correctness = next(section for section in sections
        if section.select_one('h3').get_text() == 'Correctness Validations')
    assert correctness.select_one('strong').get_text() == summary_key.replace('_', ' ').title() + ':'
    assert 'Valid ' + probe in correctness.get_text()
    consistency = next(section for section in sections
        if section.select_one('h3').get_text() == 'Consistency Checks')
    assert len(consistency.select('.semantic-item')) == 3
    for item, (key, value) in zip(consistency.select('.semantic-item'),
                                record['semantic_analysis']['consistency_checks'].items()):
        assert item.get_text(' ', strip=True) == key.title() + ': ' + value
    for key, css_class in [('strengths', 'strength'), ('weaknesses', 'weakness'),
                           ('recommendations', 'recommendation')]:
        assert page.select_one('.list-item.' + css_class).get_text() == record['overall_score'][key][0]
    assert page.select('text-probe, file-probe, key-probe') == []


def test_identical_input_renders_identical_bytes_despite_render_time(tmp_path, monkeypatch):
    times = iter([datetime(2001, 1, 1), datetime(2031, 1, 1),
                  datetime(2002, 1, 1), datetime(2032, 1, 1)])
    monkeypatch.setattr(renderer, 'datetime', SimpleNamespace(now=lambda: next(times)), raising=False)
    record = _record()
    first, second = tmp_path / 'first.html', tmp_path / 'second.html'
    for has_timestamp in (True, False):
        if not has_timestamp:
            del record['evaluation_timestamp']
        renderer.generate_evaluation_html(record, first)
        renderer.generate_evaluation_html(record, second)
        assert first.read_bytes() == second.read_bytes()
        assert b'Generated on' not in first.read_bytes()
        assert b'Rendered using Datasheets for Datasets' in first.read_bytes()
