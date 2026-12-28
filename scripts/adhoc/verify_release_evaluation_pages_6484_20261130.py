"""PR 6483 / issue 6484 release-page verification, 2026-11-30.

Inputs: the generator's unchanged canonical selection, evaluation JSON and HTML.
Outputs: a fresh JSON receipt with per-page checks and input/output hashes.
--project and --rubric permit the same selection used for a generation canary;
without selectors all 15 pages and 10 JSON inputs are checked. --compare checks
byte-identical pages and inputs against an earlier successful receipt. This
helper only reads those inputs: it does not render, score, launch tests or browse.
Text checks parse HTML entities and normalize whitespace, excluding scripts,
styles and explicitly hidden nodes. Rubric10 sub-element and Rubric20 question
applicability are checked within their own item containers. Applicability
counts report displayed page instances, including the Rubric10 alias pages.
Changed on 2026-12-28: a Rubric20 issue's type and severity are compared with underscores read as
spaces on both sides. The page shows the value as written, so a type with an underscore (first met
on the CHORUS 2026-12-24a rep2 page) failed although it was shown. Each page must also be as
note_corrections_on_release_evaluation_pages_20261228.py expects it: with that script's note when
the record was corrected after the scoring, and without it otherwise (review 1, issue 7243).
"""
import argparse
import functools
import hashlib
from html.parser import HTMLParser
import importlib.util
import json
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[2]
GENERATOR = ROOT / 'scripts/adhoc/render_release_evaluation_pages_20261130.py'
NOTES = ROOT / 'scripts/adhoc/note_corrections_on_release_evaluation_pages_20261228.py'
VOID = {'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'param', 'source', 'track', 'wbr'}


def norm(value):
    return ' '.join(str(value).split())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class Node:
    def __init__(self, tag, attrs=(), line=0):
        self.tag, self.attrs, self.line, self.children = tag, dict(attrs), line, []

    def hidden(self):
        style = self.attrs.get('style', '').replace(' ', '').lower()
        return (self.tag in {'head', 'script', 'style', 'template'} or 'hidden' in self.attrs
                or self.attrs.get('aria-hidden') == 'true' or 'display:none' in style)

    def text(self):
        if self.hidden():
            return ''
        return norm(' '.join(child.text() if isinstance(child, Node) else child for child in self.children))

    def descendants(self):
        for child in self.children:
            if isinstance(child, Node) and not child.hidden():
                yield child
                yield from child.descendants()

    def find(self, class_name):
        return [node for node in self.descendants() if class_name in node.attrs.get('class', '').split()]


class Document(HTMLParser):
    def __init__(self, raw):
        super().__init__(convert_charrefs=True)
        self.root = Node('document')
        self.stack = [self.root]
        self.feed(raw)
        self.close()

    def handle_starttag(self, tag, attrs):
        node = Node(tag, attrs, self.getpos()[0])
        self.stack[-1].children.append(node)
        if tag not in VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        for index in range(len(self.stack) - 1, 0, -1):
            if self.stack[index].tag == tag:
                del self.stack[index:]
                break

    def handle_data(self, data):
        self.stack[-1].children.append(data)


def one(node, class_name):
    values = node.find(class_name)
    if len(values) != 1:
        raise ValueError(f'Expected one {class_name}, found {len(values)}')
    return values[0]


def labeled_values(node, label):
    """Read separate detail rows, not matching words elsewhere on the page."""
    values = []
    for child in node.descendants():
        if child.tag not in {'div', 'p', 'li'}:
            continue
        text = child.text()
        if text.startswith(label + ':'):
            values.append(text[len(label) + 1:].strip())
        elif 'detail' in child.attrs.get('class', '').split():
            labels = child.find('detail-label')
            if len(labels) == 1 and labels[0].text().rstrip(':') == label:
                values.append(text[len(labels[0].text()):].strip())
    return values


def score_label(total, maximum, prefix):
    percent = f' ({100 * total / maximum:.1f}%)' if maximum else ' (undefined)'
    return f'{prefix}: {total:g}/{maximum:g}' + percent


def applicability_counts(checks):
    counts = {}
    for field in ('applicability_status', 'applicability_evidence'):
        selected = [check for check in checks if check['check'].endswith('_' + field)]
        passed = sum(check['passed'] for check in selected)
        counts[field] = {'checked': len(selected), 'passed': passed, 'failed': len(selected) - passed}
    return counts


@functools.lru_cache(maxsize=None)
def correction_notes():
    spec = importlib.util.spec_from_file_location('correction_notes_7243', NOTES)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def audit_page(project, rubric, page, source, label, instrument):
    row = {'page': str(page.relative_to(ROOT)), 'source': str(source.relative_to(ROOT)),
           'project': project, 'rubric': rubric, 'checks': [], 'passed': False}

    def check(name, actual, expected):
        row['checks'].append({'check': name, 'actual': actual, 'expected': expected,
                              'passed': actual == expected})

    def present(name, value, node):
        check(name, norm(value) in node.text(), True)

    try:
        row.update(page_sha256=sha(page), source_sha256=sha(source))
        data = json.loads(source.read_text(encoding='utf-8'))
        doc = Document(page.read_text(encoding='utf-8')).root
        check('json_identity', [data.get(key) for key in ('project', 'label', 'rubric', 'instrument_id')],
              [project, label, rubric + '-semantic', instrument])
        metadata = one(doc, 'metadata')
        card = one(doc, 'score-card')
        check('identity_in_header_before_scores', metadata.line < card.line, True)
        values = {}
        for item in metadata.find('metadata-item'):
            key, value = one(item, 'metadata-label').text(), one(item, 'metadata-value').text()
            values.setdefault(key, []).append(value)
        expected = {'Record Label': label, 'Instrument ID': instrument,
                    'Evaluation JSON': str(source.relative_to(ROOT)), 'Rubric Type': data['rubric'],
                    'Evaluation Date': data['evaluation_timestamp']}
        expected['Dataset' if rubric == 'rubric10' else 'Project'] = project
        expected['Evaluator' if rubric == 'rubric10' else 'Evaluator Model'] = data['model']['name']
        temperature = data['model'].get('temperature', 'N/A')
        expected['Temperature'] = 'Not exposed' if temperature is None else str(temperature)
        if data['model'].get('temperature_note'):
            expected['Temperature Note'] = data['model']['temperature_note']
        for key, value in expected.items():
            check('header_' + key, values.get(key, []), [norm(value)])
        overall = data['overall_score']
        row['overall_score'] = overall
        maximum = overall['max_points']
        adjusted = overall.get('adjusted_max_points', maximum - overall.get('excluded_max_points', 0))
        check('overall_fixed', one(card, 'score-large').text(), score_label(overall['total_points'], maximum, 'Fixed'))
        check('overall_adjusted', one(card, 'score-subtitle').text(), score_label(overall['total_points'], adjusted, 'N/A-adjusted'))
        totals, adjusted_totals = [], []
        if rubric == 'rubric10':
            groups, containers = data['elements'], doc.find('element')
            check('element_count', len(containers), len(groups))
            for group, container in zip(groups, containers):
                key = 'element_' + str(group['id'])
                subs = group['sub_elements']
                total = sum(item['score'] or 0 for item in subs)
                fixed_max = group.get('element_max', len(subs))
                adjusted_max = sum(item['score'] is not None for item in subs)
                totals.append(total)
                adjusted_totals.append(adjusted_max)
                check(key + '_title', one(container, 'element-title').text(), f"Element {group['id']}: {group['name']}")
                check(key + '_json_total', total, group['element_score'])
                check(key + '_scores', one(container, 'element-score').text(),
                      score_label(total, fixed_max, 'Fixed') + ' ' + score_label(total, adjusted_max, 'N/A-adjusted'))
                children = container.find('sub-element')
                check(key + '_item_count', len(children), len(subs))
                for item, child in zip(subs, children):
                    item_key = item['item_id']
                    present(item_key + '_name', item['name'], child)
                    check(item_key + '_score', one(child, 'sub-element-score').text(),
                          'N/A (excluded)' if item['score'] is None else f"{item['score']}/1")
                    for field, title in (('evidence', 'Evidence'), ('quality_note', 'Quality Note'),
                                         ('applicability_status', 'Applicability Status'),
                                         ('applicability_evidence', 'Applicability Evidence')):
                        if field in item and item[field] is not None:
                            check(item_key + '_' + field, labeled_values(child, title), [norm(item[field])])
        else:
            groups, cards, sections = data['categories'], doc.find('category-card'), doc.find('category-section')
            check('category_count', len(cards), len(groups))
            check('category_section_count', len(sections), len(groups))
            for index, (group, category, section) in enumerate(zip(groups, cards, sections), 1):
                key = 'category_' + str(index)
                questions = group['questions']
                total = sum(question['score'] or 0 for question in questions)
                fixed_max = sum(question['max_score'] for question in questions)
                adjusted_max = sum(question['max_score'] for question in questions if question['score'] is not None)
                totals.append(total)
                adjusted_totals.append(adjusted_max)
                check(key + '_title', one(category, 'category-title').text(), group['name'])
                check(key + '_json_total', total, group['category_score'])
                check(key + '_json_maximum', fixed_max, group['category_max'])
                check(key + '_fixed', one(category, 'category-score').text(), score_label(total, fixed_max, 'Fixed'))
                check(key + '_adjusted', one(category, 'category-percentage').text(), score_label(total, adjusted_max, 'N/A-adjusted'))
                children = section.find('question')
                check(key + '_question_count', len(children), len(questions))
                for question, child in zip(questions, children):
                    key = 'Q' + str(question['id'])
                    check(key + '_id', one(child, 'question-number').text(), key + '.')
                    present(key + '_name', question['name'], child)
                    check(key + '_score', one(child, 'question-score').text(),
                          'N/A (excluded)' if question['score'] is None else f"{question['score']}/{question['max_score']}")
                    for field, title in (('evidence', 'Evidence Found'), ('quality_note', 'Assessment'),
                                         ('applicability_status', 'Applicability Status'),
                                         ('applicability_evidence', 'Applicability Evidence')):
                        if field in question and question[field] is not None:
                            check(key + '_' + field, labeled_values(child, title), [norm(question[field])])
        check('overall_sum_from_items', sum(totals), overall['total_points'])
        check('adjusted_maximum_from_items', sum(adjusted_totals), adjusted)
        issues = data.get('semantic_analysis', {}).get('issues_detected', [])
        containers = doc.find('semantic-issue' if rubric == 'rubric10' else 'issue-item')
        check('issue_count', len(containers), len(issues))
        row['issue_count'] = len(issues)
        for index, (issue, container) in enumerate(zip(issues, containers), 1):
            key = 'issue_' + str(index)
            for field in ('type', 'severity'):
                if field in issue:
                    if rubric == 'rubric10':
                        check(key + '_' + field, labeled_values(container, field.title()), [norm(issue[field])])
                    else:
                        visible = one(container, 'issue-' + field).text().casefold()
                        check(key + '_' + field, norm(issue[field]).replace('_', ' ').casefold()
                              in visible.replace('_', ' '), True)
            for field, title in (('description', 'Description'), ('recommendation', 'Recommendation')):
                value = issue.get(field, issue.get('recommendations') if field == 'recommendation' else None)
                if value is not None:
                    rendered = labeled_values(container, title)
                    pieces = value if isinstance(value, list) else [value]
                    check(key + '_' + field + '_row_count', len(rendered), 1)
                    for part, text in enumerate(pieces):
                        check(key + '_' + field + '_' + str(part),
                              bool(rendered) and norm(text) in rendered[0], True)
            fields = issue.get('fields_involved', issue.get('field', []))
            fields = fields if isinstance(fields, list) else [fields]
            if fields:
                rendered = (labeled_values(container, 'Fields') + labeled_values(container, 'Field')
                            + labeled_values(container, 'Field(s)'))
                check(key + '_fields_row_count', len(rendered), 1)
                for field in fields:
                    check(key + '_field_' + field, bool(rendered) and norm(field) in rendered[0], True)
        check('volatile_footer_absent', 'Generated on' in doc.text(), False)
        raw = page.read_bytes()
        check('correction_note_as_expected',
              correction_notes().expected_bytes(raw, project, label, rubric) == raw, True)
        row['passed'] = all(check['passed'] for check in row['checks'])
    except (OSError, ValueError, KeyError, TypeError) as error:
        row['error'] = {'type': type(error).__name__, 'message': str(error)}
    row['applicability_checks'] = applicability_counts(row['checks'])
    return row


def main():
    # Import the actual selection helper without creating a sibling pyc file.
    spec = importlib.util.spec_from_file_location('release_selection_6484', GENERATOR)
    generator = importlib.util.module_from_spec(spec)
    previous = sys.dont_write_bytecode
    try:
        sys.dont_write_bytecode = True
        spec.loader.exec_module(generator)
    finally:
        sys.dont_write_bytecode = previous
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project', choices=generator.PROJECTS)
    parser.add_argument('--rubric', choices=generator.OUTPUTS)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--compare', type=Path)
    args = parser.parse_args()
    if Path.cwd().resolve() != ROOT:
        parser.error('run from the repository root, as required by the release generator')
    if args.output.exists() or args.output.is_symlink():
        parser.error('verification output must be fresh')
    projects = [args.project] if args.project else list(generator.PROJECTS)
    rubrics = [args.rubric] if args.rubric else list(generator.OUTPUTS)
    selections, inputs = [], {str(path.relative_to(ROOT)): sha(path) for path in (GENERATOR, NOTES)}
    for rubric in rubrics:
        path = ROOT / 'src/data_sheets_schema/rendering' / (rubric + '_semantic.py')
        inputs[str(path.relative_to(ROOT))] = sha(path)
    for project in projects:
        label = generator.page_label(project)
        datasheet = ROOT / generator.RELEASE / (project + '_d4d.html')
        inputs[str(datasheet.relative_to(ROOT))] = sha(datasheet)
        for rubric in rubrics:
            source = ROOT / f'data/evaluation_llm/{rubric}_semantic/label_aware/{generator.INSTRUMENT}/{project}_{label}_evaluation.json'
            inputs[str(source.relative_to(ROOT))] = sha(source)
            for suffix in generator.OUTPUTS[rubric]:
                selections.append((project, rubric, ROOT / generator.RELEASE / (project + suffix + '.html'),
                                   source, label, generator.INSTRUMENT))
    pages = [audit_page(*selection) for selection in selections]
    hashes = {page['page']: page.get('page_sha256') for page in pages}
    unchanged = all(sha(ROOT / path) == digest for path, digest in {**inputs, **hashes}.items() if digest)
    aliases = {project: hashes[str(generator.RELEASE / (project + '_evaluation.html'))]
               == hashes[str(generator.RELEASE / (project + '_evaluation_rubric10.html'))]
               for project in projects} if 'rubric10' in rubrics else {}
    result = {'source_commit': subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip(),
              'projects': projects, 'rubrics': rubrics, 'page_count': len(pages),
              'distinct_json_count': len({page['source'] for page in pages}),
              'input_sha256': inputs, 'page_sha256': hashes,
              'inputs_and_pages_unchanged_during_verification': unchanged,
              'rubric10_aliases_byte_identical': aliases, 'pages': pages,
              'check_count': sum(len(page['checks']) for page in pages),
              'applicability_checks_by_rubric': {
                  rubric: applicability_counts([check for page in pages if page['rubric'] == rubric
                                                for check in page['checks']])
                  for rubric in rubrics},
              'passed': unchanged and all(page['passed'] for page in pages) and all(aliases.values())}
    if args.compare:
        prior = json.loads(args.compare.read_text())
        comparison = {'prior_receipt': str(args.compare), 'prior_receipt_sha256': sha(args.compare),
                      'prior_passed': prior.get('passed') is True,
                      'same_input_hashes': inputs == prior.get('input_sha256'),
                      'same_page_hashes': hashes == prior.get('page_sha256')}
        comparison['passed'] = all(comparison[key] for key in ('prior_passed', 'same_input_hashes', 'same_page_hashes'))
        result['comparison'] = comparison
        result['passed'] = result['passed'] and comparison['passed']
    with args.output.open('x', encoding='utf-8') as stream:
        json.dump(result, stream, indent=2, sort_keys=True)
        stream.write('\n')
    print(json.dumps({'passed': result['passed'], 'pages': len(pages),
                      'checks': result['check_count'], 'receipt': str(args.output)}))
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
