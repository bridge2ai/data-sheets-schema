"""The fourth D128 successor (schema release 3.3.0) admits line moves and five named rows, and nothing else."""
import copy

import pytest

from scripts.adhoc import compare_pr6557_d128_successor_20261204 as rule


def row(line, match, path='alpha.yaml'):
    return {'path': path, 'line': line, 'match': match, 'violation': False}


OLD = [row(line, match) for line, match in ((10, 'one'), (20, 'two'), (30, 'one'), (40, 'three'), (50, 'two'))]
NEW_ROWS = [row(line, 'generated') for line in (12, 14, 16, 32, 34)]


def scanned(extra=()):
    """The old rows moved down by three lines after the first, with five new rows among them."""
    moved = [OLD[0]] + [dict(item, line=item['line'] + 3) for item in OLD[1:]]
    return sorted(moved + NEW_ROWS + list(extra), key=lambda item: item['line'])


def delta(after=None, before=None):
    before, after = before or OLD, after if after is not None else scanned()
    fixed = [row(1, 'kept')]
    return {'hits': rule.align_array(before, after),
            'violations': rule.align_array(fixed, fixed), 'test_dependencies': rule.align_array(fixed, fixed)}


@pytest.fixture(autouse=True)
def five_rows_approved(monkeypatch):
    monkeypatch.setattr(rule, 'ADDED_COUNT', 5)
    monkeypatch.setattr(rule, 'ADDED_SHA256', rule.rows_identity(NEW_ROWS))


def test_line_moves_and_the_approved_rows_pass():
    value = delta()
    rule.require_stop_rule(value)
    assert len(value['hits']['relocations']) == 4 and len(value['hits']['added']) == 5
    assert value['hits']['removed'] == value['hits']['changed_fields'] == []


def test_the_approved_rows_are_named_by_content_not_by_line():
    moved = [dict(item, line=item['line'] + 100) for item in NEW_ROWS]
    assert rule.rows_identity(moved) == rule.rows_identity(NEW_ROWS)
    assert rule.rows_identity([dict(item, match='other') for item in NEW_ROWS]) != rule.rows_identity(NEW_ROWS)


def test_a_sixth_or_another_row_is_refused():
    with pytest.raises(ValueError, match='not the five approved ones'):
        rule.require_stop_rule(delta(scanned([row(60, 'generated')])))
    with pytest.raises(ValueError, match='not the five approved ones'):
        others = [item for item in scanned() if item is not NEW_ROWS[-1]]
        rule.require_stop_rule(delta(sorted(others + [row(34, 'else')], key=lambda item: item['line'])))


def test_a_removed_row_is_refused():
    with pytest.raises(ValueError, match='no counterpart in its place'):
        delta(after=[item for item in scanned() if item['match'] != 'three'])
    value = delta()
    value['hits']['removed'] = [{'before_index': 0, 'before': OLD[0]}]
    with pytest.raises(ValueError, match='removed row'):
        rule.require_stop_rule(value)


@pytest.mark.parametrize('kind', ['changed', 'reordered', 'duplicated', 'count', 'violation', 'dependency'])
def test_any_other_change_is_refused(kind):
    value = delta()
    hits = value['hits']
    if kind == 'changed':
        moved = hits['relocations'][0]
        moved['after'] = dict(moved['after'], match='changed')
    elif kind == 'reordered':
        first, second = hits['relocations'][0], hits['relocations'][1]
        first['after_index'], second['after_index'] = second['after_index'], first['after_index']
    elif kind == 'duplicated':
        hits['exact_matches'].append(list(hits['exact_matches'][0]))
    elif kind == 'count':
        hits['after_count'] += 1
    elif kind == 'violation':
        value['violations']['relocations'] = [copy.deepcopy(hits['relocations'][0])]
    else:
        value['test_dependencies']['added'] = [copy.deepcopy(hits['added'][0])]
    with pytest.raises(ValueError):
        rule.require_stop_rule(value)
