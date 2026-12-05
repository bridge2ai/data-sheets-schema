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


def test_a_text_that_spells_out_the_mask_is_another_row():
    assert rule.row_identity(row(30, 'quoted', model_text_function='TEXT (sent at beta.py:N)')) != rule.row_identity(OLD[2])
    spelled = [dict(item, model_text_function='TEXT (sent at beta.py:N)') if item['match'] == 'quoted' else item for item in NEW]
    with pytest.raises(ValueError):
        rule.require_stop_rule(delta(spelled))


def test_the_approved_row_still_quotes_a_number():
    value = delta()
    silent = dict(OLD[2], model_text_function='TEXT (sent at beta.py)')
    value['hits']['changed_fields'][0].update(after=silent, differing_fields=['line', 'model_text_function'])
    value['hits']['changed_fields'][0]['after_index'] = 2
    with pytest.raises(ValueError):
        rule.require_stop_rule(value)


def test_a_line_that_is_not_a_whole_number_is_refused():
    for odd in (None, '23', 23.0, True, 0):
        value = delta()
        moved = value['hits']['relocations'][0]
        moved['after'] = dict(moved['after'], line=odd)
        with pytest.raises(ValueError):
            rule.require_stop_rule(value)


def test_the_quoted_number_is_written_in_ascii_digits():
    arabic = row(33, 'quoted', model_text_function='TEXT (sent at beta.py:' + chr(0x0663) + chr(0x0660) + ')')
    assert rule.row_identity(arabic) != rule.row_identity(quoting(33, 30))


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
