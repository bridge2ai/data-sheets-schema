"""The sixth D128 successor (the version 1 native residue, part 2) admits one named removal, and nothing else."""
import copy

import pytest

from scripts.adhoc import compare_pr6698_d128_successor_20261209 as rule


def row(line, match, path='alpha.py', **extra):
    return {'path': path, 'line': line, 'match': match, 'violation': False, **extra}


OLD = [row(10, 'one'), row(20, 'two'), row(30, 'gone'), row(40, 'one'), row(50, 'three')]
NEW = [OLD[0], OLD[1], OLD[3], OLD[4]]
FIXED = [row(1, 'kept'), row(2, 'kept', path='beta.py'), row(3, 'held')]


def delta(after=None, before=None, violations=None, dependencies=None, old_violations=None):
    return {'hits': rule.align_array(before or OLD, after if after is not None else NEW),
            'violations': rule.align_array(old_violations or FIXED, violations if violations is not None else FIXED),
            'test_dependencies': rule.align_array(FIXED, dependencies if dependencies is not None else FIXED)}


# Fixtures and parameters are applied as calls rather than decorators, so the file carries no at-sign.
def the_removed_row_is_approved(monkeypatch):
    monkeypatch.setattr(rule, 'REMOVED_SHA256', rule.row_identity(OLD[2]))


the_removed_row_is_approved = pytest.fixture(autouse=True)(the_removed_row_is_approved)


def test_the_approved_removal_passes():
    value = delta()
    rule.require_stop_rule(value)
    hits = value['hits']
    assert hits['removed'] == [{'before_index': 2, 'before': OLD[2]}]
    assert hits['exact_matches'] == [[0, 0], [1, 1], [3, 2], [4, 3]]
    assert hits['relocations'] == hits['changed_fields'] == hits['added'] == []
    assert (hits['before_count'], hits['after_count']) == (5, 4)
    for name in ('violations', 'test_dependencies'):
        assert value[name]['exact_matches'] == [[0, 0], [1, 1], [2, 2]]
        assert all(value[name][kind] == [] for kind in ('relocations', 'changed_fields', 'added', 'removed'))


def test_the_identity_leaves_out_the_line_and_keeps_the_rest():
    assert rule.row_identity(row(30, 'gone')) == rule.row_identity(row(99, 'gone'))
    assert rule.row_identity(row(30, 'gone')) != rule.row_identity(row(30, 'other'))
    assert rule.row_identity(row(30, 'gone')) != rule.row_identity(row(30, 'gone', path='gamma.py'))
    assert rule.row_identity(row(30, 'gone')) != rule.row_identity(row(30, 'gone', violation=True))
    assert rule.row_identity(row(30, 'gone')) != rule.row_identity(row(30, 'gone', extra=None))


def test_the_approved_row_is_named_by_content_not_by_line():
    before = [OLD[0], OLD[1], dict(OLD[2], line=33), OLD[3], OLD[4]]
    rule.require_stop_rule(delta(before=before))


def test_an_identical_neighbour_does_not_hide_the_removal():
    before = [OLD[0], OLD[2], copy.deepcopy(OLD[2]), OLD[4]]
    value = delta(after=[OLD[0], OLD[2], OLD[4]], before=before)
    rule.require_stop_rule(value)
    assert len(value['hits']['removed']) == 1 and value['hits']['added'] == []


def test_no_removal_is_refused():
    with pytest.raises(ValueError, match='exactly one removed row'):
        rule.require_stop_rule(delta(after=list(OLD)))


def test_a_second_removal_is_refused():
    with pytest.raises(ValueError, match='exactly one removed row'):
        rule.require_stop_rule(delta(after=[OLD[0], OLD[3], OLD[4]]))
    with pytest.raises(ValueError, match='exactly one removed row'):
        rule.require_stop_rule(delta(after=[OLD[0], OLD[1], OLD[3]]))
    value = delta()
    value['hits']['removed'].append(copy.deepcopy(value['hits']['removed'][0]))
    with pytest.raises(ValueError):
        rule.require_stop_rule(value)


def test_the_removal_of_another_row_is_refused():
    with pytest.raises(ValueError, match='not the one approved'):
        rule.require_stop_rule(delta(after=[OLD[0], OLD[2], OLD[3], OLD[4]]))
    like = [OLD[0], OLD[1], row(30, 'gone', path='gamma.py'), OLD[3], OLD[4]]
    with pytest.raises(ValueError, match='not the one approved'):
        rule.require_stop_rule(delta(before=like))


def test_only_the_pinned_row_may_be_removed(monkeypatch):
    monkeypatch.setattr(rule, 'REMOVED_SHA256', rule.row_identity(OLD[1]))
    with pytest.raises(ValueError, match='not the one approved'):
        rule.require_stop_rule(delta())


def test_an_added_row_is_refused(after):
    with pytest.raises(ValueError, match='an added row'):
        rule.require_stop_rule(delta(after=after))


test_an_added_row_is_refused = pytest.mark.parametrize('after', [
    NEW + [row(60, 'new')],
    [OLD[0], OLD[1], row(35, 'new'), OLD[3], OLD[4]],
    [OLD[0], OLD[1], row(30, 'replacement'), OLD[3], OLD[4]],
    [OLD[0], OLD[1], OLD[3], copy.deepcopy(OLD[3]), OLD[4]],
])(test_an_added_row_is_refused)


def test_a_relocation_is_refused(after):
    with pytest.raises(ValueError, match='a relocated row'):
        rule.require_stop_rule(delta(after=after))


test_a_relocation_is_refused = pytest.mark.parametrize('after', [
    [OLD[0], dict(OLD[1], line=21), OLD[3], OLD[4]],
    [OLD[0], OLD[1], dict(OLD[3], line=39), dict(OLD[4], line=49)],
])(test_a_relocation_is_refused)


def test_a_changed_field_is_refused():
    with pytest.raises(ValueError, match='an added row|a changed field'):
        rule.require_stop_rule(delta(after=[OLD[0], dict(OLD[1], violation=True), OLD[3], OLD[4]]))
    quoting = row(20, 'two', model_text_function='TEXT (sent at beta.py:12)')
    before = [OLD[0], quoting, OLD[2], OLD[3], OLD[4]]
    after = [OLD[0], dict(quoting, model_text_function='TEXT (sent at beta.py:13)'), OLD[3], OLD[4]]
    with pytest.raises(ValueError, match='a changed field'):
        rule.require_stop_rule(delta(after=after, before=before))


def test_a_changed_violation_or_test_dependency_is_refused(name, kind):
    changed = {'removed': FIXED[:2], 'added': FIXED + [row(4, 'new')],
               'relocated': [FIXED[0], dict(FIXED[1], line=5), FIXED[2]],
               'changed': [FIXED[0], dict(FIXED[1], violation=True), FIXED[2]],
               'reordered': [FIXED[1], FIXED[0], FIXED[2]]}[kind]
    with pytest.raises(ValueError):
        rule.require_stop_rule(delta(**{'violations' if name == 'violations' else 'dependencies': changed}))


test_a_changed_violation_or_test_dependency_is_refused = pytest.mark.parametrize(
    'name', ['violations', 'test_dependencies'])(pytest.mark.parametrize(
    'kind', ['removed', 'added', 'relocated', 'changed', 'reordered'])(test_a_changed_violation_or_test_dependency_is_refused))


def test_the_approved_row_removed_from_another_array_is_refused():
    with pytest.raises(ValueError, match='a removed row stops'):
        rule.require_stop_rule(delta(violations=FIXED, old_violations=FIXED + [OLD[2]]))
    with pytest.raises(ValueError, match='exactly one removed row'):
        rule.require_stop_rule(delta(after=list(OLD), violations=FIXED, old_violations=FIXED + [OLD[2]]))


def test_a_ledger_that_declares_anything_else_is_refused(kind):
    value = delta()
    hits = value['hits']
    if kind == 'reordered':
        hits['exact_matches'][0][1], hits['exact_matches'][1][1] = hits['exact_matches'][1][1], hits['exact_matches'][0][1]
    elif kind == 'duplicated':
        hits['exact_matches'].append(list(hits['exact_matches'][0]))
    elif kind == 'missing':
        hits['exact_matches'].pop()
    elif kind == 'count_unchanged':
        hits['after_count'] = hits['before_count']
    elif kind == 'index_out_of_range':
        hits['removed'][0]['before_index'] = 99
    elif kind == 'index_of_a_kept_row':
        hits['removed'][0]['before_index'] = 1
    elif kind == 'malformed':
        hits['removed'][0] = {'before_index': 2}
    elif kind == 'declared_relocation':
        hits['relocations'] = [{'before_index': 0, 'after_index': 0, 'before': OLD[0],
                                'after': dict(OLD[0], line=11), 'differing_fields': ['line']}]
    elif kind == 'declared_change':
        value['test_dependencies']['changed_fields'] = [{'before_index': 0, 'after_index': 0, 'before': FIXED[0],
                                                         'after': dict(FIXED[0], match='x'), 'differing_fields': ['match']}]
    elif kind == 'declared_addition':
        value['violations']['added'] = [{'after_index': 0, 'after': FIXED[0]}]
    else:
        del value['test_dependencies']
    with pytest.raises(ValueError):
        rule.require_stop_rule(value)


test_a_ledger_that_declares_anything_else_is_refused = pytest.mark.parametrize('kind', [
    'reordered', 'duplicated', 'missing', 'count_unchanged', 'index_out_of_range', 'index_of_a_kept_row', 'malformed',
    'declared_relocation', 'declared_change', 'declared_addition', 'incomplete'])(test_a_ledger_that_declares_anything_else_is_refused)


def test_the_removed_row_carries_a_whole_line_number(odd):
    value = delta()
    value['hits']['removed'][0]['before'] = dict(OLD[2], line=odd)
    with pytest.raises(ValueError, match='whole line number'):
        rule.require_stop_rule(value)


test_the_removed_row_carries_a_whole_line_number = pytest.mark.parametrize(
    'odd', [None, '30', 30.0, True, 0])(test_the_removed_row_carries_a_whole_line_number)


def predecessor_for(arrays):
    """A stand-in predecessor whose approved arrays are `arrays`, from a baseline equal to them."""
    ledgers = {}
    for name, rows in arrays.items():
        ledger = rule.diff_array(rows, rows)
        ledgers[name] = {key: item for key, item in ledger.items()
                         if key not in ('positional_differences', 'exact_arrays_equal')}
    return {'kind': rule.PREDECESSOR_KIND, 'arrays': ledgers}


def test_the_delta_is_bound_to_the_scanned_arrays():
    before = {'hits': OLD, 'violations': FIXED, 'test_dependencies': FIXED}
    after = {'hits': NEW, 'violations': FIXED, 'test_dependencies': FIXED}
    predecessor = predecessor_for(before)
    rule.require_delta_on_arrays({'predecessor': {'delta': delta()}}, predecessor, before, after)
    with pytest.raises(ValueError):
        rule.require_delta_on_arrays({'predecessor': {'delta': delta()}}, predecessor, before,
                                     dict(after, hits=[OLD[0], OLD[3], OLD[4]]))
    with pytest.raises(ValueError):
        rule.require_delta_on_arrays({'predecessor': {'delta': delta()}}, predecessor, before,
                                     dict(after, violations=FIXED[:2]))
