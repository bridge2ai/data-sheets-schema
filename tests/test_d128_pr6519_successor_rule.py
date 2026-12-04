"""The fifth D128 successor (the term-identifier check) admits line moves and one quoted line number, and nothing else."""
import copy

import pytest

from scripts.adhoc import compare_pr6519_d128_successor_20261204 as rule


def row(line, match, path='alpha.py', **extra):
    return {'path': path, 'line': line, 'match': match, 'violation': False, **extra}


def quoting(line, number):
    return row(line, 'quoted', model_text_function=f'TEXT (sent at beta.py:{number})')


OLD = [row(10, 'one'), row(20, 'two'), quoting(30, 300), row(40, 'one'), row(50, 'three')]
NEW = [OLD[0], dict(OLD[1], line=23), quoting(33, 303), dict(OLD[3], line=43), dict(OLD[4], line=53)]


def delta(after=None, before=None):
    fixed = [row(1, 'kept')]
    return {'hits': rule.align_array(before or OLD, after if after is not None else NEW),
            'violations': rule.align_array(fixed, fixed), 'test_dependencies': rule.align_array(fixed, fixed)}


@pytest.fixture(autouse=True)
def the_quoted_row_is_approved(monkeypatch):
    monkeypatch.setattr(rule, 'QUOTED_SHA256', rule.row_identity(OLD[2]))


def test_line_moves_and_the_approved_quoted_number_pass():
    value = delta()
    rule.require_stop_rule(value)
    hits = value['hits']
    assert len(hits['relocations']) == 3 and len(hits['changed_fields']) == 1
    assert hits['changed_fields'][0]['differing_fields'] == ['line', 'model_text_function']
    assert hits['added'] == hits['removed'] == []


def test_the_identity_leaves_out_line_numbers_and_keeps_the_rest():
    assert rule.row_identity(quoting(30, 300)) == rule.row_identity(quoting(99, 999))
    assert rule.row_identity(quoting(30, 300)) != rule.row_identity(dict(quoting(30, 300), match='other'))
    assert rule.row_identity(quoting(30, 300)) != rule.row_identity(dict(quoting(30, 300), path='gamma.py'))


def test_another_changed_row_is_refused():
    second = [dict(item, match='other') if item['match'] == 'two' else item for item in NEW]
    with pytest.raises(ValueError, match='no counterpart|not the one approved'):
        rule.require_stop_rule(delta(second))
    value = delta()
    value['hits']['changed_fields'].append(copy.deepcopy(value['hits']['changed_fields'][0]))
    with pytest.raises(ValueError):
        rule.require_stop_rule(value)


def test_only_the_approved_row_may_change(monkeypatch):
    monkeypatch.setattr(rule, 'QUOTED_SHA256', rule.row_identity(quoting(1, 1) | {'match': 'other'}))
    with pytest.raises(ValueError, match='not the one approved'):
        rule.require_stop_rule(delta())


def test_the_quoted_text_may_change_only_in_its_number():
    other = [dict(item, model_text_function='OTHER (sent at beta.py:303)') if item['match'] == 'quoted' else item
             for item in NEW]
    with pytest.raises(ValueError):
        rule.require_stop_rule(delta(other))


@pytest.mark.parametrize('kind', ['none', 'added', 'removed', 'reordered', 'duplicated', 'count', 'violation',
                                  'dependency', 'another_field', 'declared_field'])
def test_any_other_change_is_refused(kind):
    value = delta()
    hits = value['hits']
    if kind == 'none':
        hits['changed_fields'] = []
    elif kind == 'added':
        value = delta(sorted(NEW + [row(34, 'new')], key=lambda item: item['line']))
    elif kind == 'removed':
        hits['removed'] = [{'before_index': 0, 'before': OLD[0]}]
    elif kind == 'reordered':
        first, second = hits['relocations'][0], hits['relocations'][1]
        first['after_index'], second['after_index'] = second['after_index'], first['after_index']
    elif kind == 'duplicated':
        hits['exact_matches'].append(list(hits['exact_matches'][0]))
    elif kind == 'count':
        hits['after_count'] += 1
    elif kind == 'violation':
        value['violations']['relocations'] = [copy.deepcopy(hits['relocations'][0])]
    elif kind == 'dependency':
        value['test_dependencies']['changed_fields'] = [copy.deepcopy(hits['changed_fields'][0])]
    else:
        moved = hits['relocations'][0]
        moved['after'] = dict(moved['after'], match='changed')
        if kind == 'declared_field':                       # the row declares the change truthfully, and is still refused
            moved['differing_fields'] = ['line', 'match']
    with pytest.raises(ValueError):
        rule.require_stop_rule(value)
