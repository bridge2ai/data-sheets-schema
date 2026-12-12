"""The seventh D128 successor (issue 6619) admits its one enumerated scanner edit and no array change."""
import copy
import hashlib

import pytest

from scripts.adhoc import compare_pr6619_d128_successor_20261209 as rule


def row(line, match, path='alpha.py', **extra):
    return {'path': path, 'line': line, 'match': match, 'violation': False, **extra}


ROWS = [row(10, 'one'), row(20, 'two'), row(30, 'three'), row(40, 'one'), row(50, 'four')]
FIXED = [row(1, 'kept'), row(2, 'kept', path='beta.py'), row(3, 'held')]


def delta(hits=None, violations=None, dependencies=None, before=None):
    return {'hits': rule.align_array(before or ROWS, hits if hits is not None else ROWS),
            'violations': rule.align_array(FIXED, violations if violations is not None else FIXED),
            'test_dependencies': rule.align_array(FIXED, dependencies if dependencies is not None else FIXED)}


def test_an_unchanged_set_of_arrays_passes():
    value = delta()
    rule.require_stop_rule(value)
    assert value['hits']['exact_matches'] == [[index, index] for index in range(len(ROWS))]
    for name in rule.ARRAYS:
        assert all(value[name][kind] == [] for kind in ('relocations', 'changed_fields', 'added', 'removed'))


def test_a_line_only_move_is_refused_even_on_an_edited_file(path):
    moved = [ROWS[0], dict(ROWS[1], path=path, line=21), ROWS[2], ROWS[3], ROWS[4]]
    before = [ROWS[0], dict(ROWS[1], path=path), ROWS[2], ROWS[3], ROWS[4]]
    with pytest.raises(ValueError, match='a relocated row'):
        rule.require_stop_rule(delta(hits=moved, before=before))


test_a_line_only_move_is_refused_even_on_an_edited_file = pytest.mark.parametrize(
    'path', ['alpha.py', rule.MODULE, rule.SCANNER])(test_a_line_only_move_is_refused_even_on_an_edited_file)


def test_a_changed_row_is_refused():
    with pytest.raises(ValueError, match='an added row|a changed field|a removed row'):
        rule.require_stop_rule(delta(hits=[ROWS[0], dict(ROWS[1], violation=True), ROWS[2], ROWS[3], ROWS[4]]))
    quoting = row(20, 'two', model_text_function='TEXT (sent at beta.py:12)')
    before = [ROWS[0], quoting, ROWS[2], ROWS[3], ROWS[4]]
    after = [ROWS[0], dict(quoting, model_text_function='TEXT (sent at beta.py:13)'), ROWS[2], ROWS[3], ROWS[4]]
    with pytest.raises(ValueError, match='a changed field'):
        rule.require_stop_rule(delta(hits=after, before=before))


def test_a_removed_or_added_row_is_refused(hits, message):
    with pytest.raises(ValueError, match=message):
        rule.require_stop_rule(delta(hits=hits))


test_a_removed_or_added_row_is_refused = pytest.mark.parametrize('hits, message', [
    (ROWS[:4], 'a removed row'),
    ([ROWS[0], ROWS[2], ROWS[3], ROWS[4]], 'a removed row'),
    (ROWS + [row(60, 'new')], 'an added row'),
    ([ROWS[0], ROWS[1], row(25, 'new'), ROWS[2], ROWS[3], ROWS[4]], 'an added row'),
    (ROWS + [copy.deepcopy(ROWS[3])], 'an added row'),
])(test_a_removed_or_added_row_is_refused)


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


def test_a_ledger_that_declares_anything_else_is_refused(kind):
    value = delta()
    hits = value['hits']
    if kind == 'reordered':
        hits['exact_matches'][0][1], hits['exact_matches'][1][1] = hits['exact_matches'][1][1], hits['exact_matches'][0][1]
    elif kind == 'duplicated':
        hits['exact_matches'].append(list(hits['exact_matches'][0]))
    elif kind == 'missing':
        hits['exact_matches'].pop()
    elif kind == 'count_changed':
        hits['after_count'] = hits['before_count'] - 1
    elif kind == 'hash_changed':
        hits['after_sha256'] = '0' * 64
    elif kind == 'malformed_pair':
        hits['exact_matches'][0] = [0, True]
    elif kind == 'declared_relocation':
        hits['relocations'] = [{'before_index': 0, 'after_index': 0, 'before': ROWS[0],
                                'after': dict(ROWS[0], line=11), 'differing_fields': ['line']}]
    elif kind == 'declared_change':
        value['test_dependencies']['changed_fields'] = [{'before_index': 0, 'after_index': 0, 'before': FIXED[0],
                                                         'after': dict(FIXED[0], match='x'), 'differing_fields': ['match']}]
    elif kind == 'declared_addition':
        value['violations']['added'] = [{'after_index': 0, 'after': FIXED[0]}]
    elif kind == 'declared_removal':
        hits['removed'] = [{'before_index': 2, 'before': ROWS[2]}]
    else:
        del value['test_dependencies']
    with pytest.raises(ValueError):
        rule.require_stop_rule(value)


test_a_ledger_that_declares_anything_else_is_refused = pytest.mark.parametrize('kind', [
    'reordered', 'duplicated', 'missing', 'count_changed', 'hash_changed', 'malformed_pair', 'declared_relocation',
    'declared_change', 'declared_addition', 'declared_removal', 'incomplete'])(test_a_ledger_that_declares_anything_else_is_refused)


def test_quoted_line_numbers_are_masked_with_a_character_no_text_holds():
    quoting = row(20, 'two', model_text_function='TEXT (sent at beta.py:12)')
    assert rule.row_identity(quoting) == rule.row_identity(dict(quoting, model_text_function='TEXT (sent at beta.py:345)'))
    assert rule.comparable(quoting)['model_text_function'] == 'TEXT (sent at beta.py:' + chr(0) + ')'
    # A literal letter or a digit outside ASCII is text, not a masked line number.
    for literal in ('N', 'NN', chr(0x0661) + chr(0x0662), chr(0xFF11) + chr(0xFF12)):
        other = dict(quoting, model_text_function='TEXT (sent at beta.py:' + literal + ')')
        assert rule.row_identity(other) != rule.row_identity(quoting)
    assert rule.row_identity(row(30, 'three')) == rule.row_identity(row(99, 'three'))
    assert rule.row_identity(row(30, 'three')) != rule.row_identity(row(30, 'three', path='gamma.py'))


def assets(scanner):
    return {rule.SKILL + '/SKILL.md': 'a' * 64, rule.SKILL + '/tokens.yaml': 'b' * 64, rule.SCANNER: scanner}


def test_only_the_enumerated_scanner_asset_change_passes():
    expected = [{'path': rule.SCANNER, 'before_sha256': rule.SCANNER_BEFORE_SHA256,
                 'after_sha256': rule.SCANNER_AFTER_SHA256}]
    assert rule.require_tool_assets(assets(rule.SCANNER_BEFORE_SHA256), assets(rule.SCANNER_AFTER_SHA256)) == expected


def test_any_other_scanner_asset_change_is_refused(change):
    before, after = assets(rule.SCANNER_BEFORE_SHA256), assets(rule.SCANNER_AFTER_SHA256)
    if change == 'unchanged':
        after = assets(rule.SCANNER_BEFORE_SHA256)
    elif change == 'other_bytes':
        after = assets('c' * 64)
    elif change == 'other_start':
        before = assets('c' * 64)
    elif change == 'second_asset':
        after[rule.SKILL + '/tokens.yaml'] = 'd' * 64
    elif change == 'added_asset':
        after[rule.SKILL + '/exceptions.yaml'] = 'e' * 64
    elif change == 'removed_asset':
        del after[rule.SKILL + '/SKILL.md']
    else:
        after[rule.SCANNER] = rule.SCANNER_AFTER_SHA256.upper()
    with pytest.raises(ValueError):
        rule.require_tool_assets(before, after)


test_any_other_scanner_asset_change_is_refused = pytest.mark.parametrize('change', [
    'unchanged', 'other_bytes', 'other_start', 'second_asset', 'added_asset', 'removed_asset', 'not_hex'])(
    test_any_other_scanner_asset_change_is_refused)


STATEMENT = ("_COMMON_CHECKS = tuple(('case ' + name for name in ('native-failure-17', "
             + rule.REMOVED_TEXT + "'native-capacity-05')))")
EDITED = STATEMENT.replace(rule.REMOVED_TEXT, '')


def scanner_text(v2, v3, extra=''):
    return ('def proof():\n'
            + '    v2 = (\n' + rule.STATEMENT_LINE_START + v2[len(rule.STATEMENT_NAME) + 3:] + '\\n"\n    )\n'
            + '    v3 = (\n' + rule.STATEMENT_LINE_START + v3[len(rule.STATEMENT_NAME) + 3:] + '\\n"\n    )\n'
            + extra).encode('utf-8')


def pin_scanner(monkeypatch, before, after):
    lines = after.decode('utf-8').split('\n')
    monkeypatch.setattr(rule, 'SCANNER_BEFORE_SHA256', hashlib.sha256(before).hexdigest())
    monkeypatch.setattr(rule, 'SCANNER_AFTER_SHA256', hashlib.sha256(after).hexdigest())
    monkeypatch.setattr(rule, 'SCANNER_EDIT_LINE', [index for index, line in enumerate(lines)
                                                    if line.startswith(rule.STATEMENT_LINE_START)][-1] + 1)


def test_the_v3_copy_alone_may_lose_the_four_names(monkeypatch):
    before, after = scanner_text(STATEMENT, STATEMENT), scanner_text(STATEMENT, EDITED)
    pin_scanner(monkeypatch, before, after)
    assert rule.require_scanner_edit(before, after)['line'] == rule.SCANNER_EDIT_LINE
    module_before = ('X = 1\n' + STATEMENT + '\n').encode('utf-8')
    module_after = ('X = 1\n# a comment the statement does not carry\n' + EDITED + '\n').encode('utf-8')
    assert rule.require_module_edit(module_before, module_after, after)['removed_text'] == rule.REMOVED_TEXT


def test_any_other_scanner_edit_is_refused(monkeypatch, case):
    before = scanner_text(STATEMENT, STATEMENT)
    after = {'v2_copy': scanner_text(EDITED, STATEMENT),
             'both_copies': scanner_text(EDITED, EDITED),
             'three_names': scanner_text(STATEMENT, STATEMENT.replace(repr(rule.REMOVED_NAMES[0]) + ', ', '')),
             'more_than_the_names': scanner_text(STATEMENT, EDITED.replace("'native-capacity-05'", "'native-capacity-06'")),
             'another_line': scanner_text(STATEMENT, EDITED, extra='pass\n'),
             'unchanged': before}[case]
    pin_scanner(monkeypatch, before, after)
    with pytest.raises(ValueError):
        rule.require_scanner_edit(before, after)


test_any_other_scanner_edit_is_refused = pytest.mark.parametrize('case', [
    'v2_copy', 'both_copies', 'three_names', 'more_than_the_names', 'another_line', 'unchanged'])(
    test_any_other_scanner_edit_is_refused)


def test_the_scanner_bytes_must_be_the_pinned_pair(monkeypatch):
    before, after = scanner_text(STATEMENT, STATEMENT), scanner_text(STATEMENT, EDITED)
    pin_scanner(monkeypatch, before, after)
    with pytest.raises(ValueError, match='pinned before/after pair'):
        rule.require_scanner_edit(before + b'\n', after)


def test_a_module_or_copy_that_differs_is_refused():
    module_before = (STATEMENT + '\n').encode('utf-8')
    scanner_after = scanner_text(STATEMENT, EDITED)
    with pytest.raises(ValueError, match='more than the four names'):
        rule.require_module_edit(module_before, (EDITED.replace('17', '18') + '\n').encode('utf-8'), scanner_after)
    with pytest.raises(ValueError, match='not the edited module statement'):
        rule.require_module_edit(module_before, (EDITED + '\n').encode('utf-8'), scanner_text(STATEMENT, STATEMENT))
    with pytest.raises(ValueError, match='exactly once'):
        rule.require_module_edit(module_before, (EDITED + '\n' + EDITED + '\n').encode('utf-8'), scanner_after)


def test_rows_the_edit_could_reach_are_counted():
    reached = [row(5, 'x', path=rule.MODULE), row(6, 'x', path=rule.SCANNER),
               row(7, 'x', snippet="'native-capacity-03',"), row(8, 'x', snippet='_COMMON_CHECKS = ('),
               row(9, 'x', loaded_in=[rule.MODULE])]
    arrays = {'hits': ROWS + reached, 'violations': FIXED, 'test_dependencies': FIXED}
    found = rule.affected_rows(arrays)
    assert found == {'hits': [5, 6, 7, 8, 9], 'violations': [], 'test_dependencies': []}
    with pytest.raises(ValueError, match='enumerated count'):
        rule.require_unaffected(arrays, 'candidate')
    assert rule.require_unaffected({'hits': ROWS, 'violations': FIXED, 'test_dependencies': FIXED}, 'candidate') == {
        'hits': [], 'violations': [], 'test_dependencies': []}


def predecessor_for(arrays):
    """A stand-in predecessor whose approved arrays are `arrays`, from a baseline equal to them."""
    ledgers = {}
    for name, rows in arrays.items():
        ledger = rule.diff_array(rows, rows)
        ledgers[name] = {key: item for key, item in ledger.items()
                         if key not in ('positional_differences', 'exact_arrays_equal')}
    return {'kind': rule.PREDECESSOR_KIND, 'arrays': ledgers}


def test_the_delta_is_bound_to_the_scanned_arrays():
    arrays = {'hits': ROWS, 'violations': FIXED, 'test_dependencies': FIXED}
    predecessor = predecessor_for(arrays)
    rule.require_delta_on_arrays({'predecessor': {'delta': delta()}}, predecessor, arrays, arrays)
    with pytest.raises(ValueError):
        rule.require_delta_on_arrays({'predecessor': {'delta': delta()}}, predecessor, arrays,
                                     dict(arrays, hits=ROWS[:4]))
    with pytest.raises(ValueError):
        rule.require_delta_on_arrays({'predecessor': {'delta': delta()}}, predecessor, arrays,
                                     dict(arrays, hits=[ROWS[0], dict(ROWS[1], line=21)] + ROWS[2:]))
