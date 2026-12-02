"""Issue 6512 finite native term-transport source proofs, 2026-12-02.

Copied source trees and in-memory ASTs only: no generation imports, provider
calls, launch approval or D128 successor approval are exercised here.
"""
import ast
import subprocess
import sys

import pytest

from tests.test_generation_specificity_delegated import ROOT
from tests.test_native_u5_scanner import PREPARER, RUNNER, copied_route, scan


PRE_TERM = '936158f3925b4da5cb896f9d27e2c667e21f093a'
HISTORICAL_V2 = 'f5c7c312f'
PRODUCERS = ('prepare', '_prepare', 'prepare_synthetic', 'verify_preparer', '_term_policy_pins')


def _historical(commit):
    return subprocess.check_output(['git', 'show', commit + ':' + PREPARER], cwd=ROOT).decode()


def _part(source, name):
    found = [node for node in ast.parse(source).body
             if isinstance(node, ast.FunctionDef) and node.name == name]
    assert len(found) == 1
    node = found[0]
    lines = source.splitlines(keepends=True)
    return (''.join(lines[:node.lineno - 1]),
            ''.join(lines[node.lineno - 1:node.end_lineno]),
            ''.join(lines[node.end_lineno:]))


def _mutate(path, name, before, after):
    prefix, body, suffix = _part(path.read_text(), name)
    assert body.count(before) == 1
    path.write_text(prefix + body.replace(before, after, 1) + suffix)


def _derive(root):
    return scan.derive_native_shared_route(root, scan._tree(root / RUNNER))


def test_complete_optional_term_family_derives_without_execution_or_ast_mutation(tmp_path):
    root = copied_route(tmp_path)
    tree = scan._tree(root / PREPARER)
    before = ast.dump(tree, include_attributes=True)
    imported = {name for name in sys.modules if name == 'data_sheets_schema'
                or name.startswith('data_sheets_schema.')}
    assert scan._native_term_producer_bodies_match(tree)
    assert scan._native_producer_module_matches(tree, v3=True)
    assert not scan._native_producer_module_matches(tree, v3=False)
    result = _derive(root)
    assert result['enabled_values'] == [1]
    assert result['cli'] == 'd4d prompt render-native-shared'
    # Existing required-zero companions do not incorrectly describe optional
    # term version 1 as forbidden, or claim the unchanged CLI exposes it.
    assert 'term_conformance_version' not in result['companion_axes']
    helper = next(node for node in tree.body if isinstance(node, ast.FunctionDef)
                  and node.name == '_term_policy_pins')
    assert PREPARER + ':' + str(helper.lineno) in result['evidence']
    assert ast.dump(tree, include_attributes=True) == before
    assert {name for name in sys.modules if name == 'data_sheets_schema'
            or name.startswith('data_sheets_schema.')} == imported


def test_historical_v3_route_and_v2_shape_remain_supported(tmp_path):
    root = copied_route(tmp_path)
    (root / PREPARER).write_text(_historical(PRE_TERM))
    old_v3 = scan._tree(root / PREPARER)
    assert not scan._native_term_producer_bodies_match(old_v3)
    assert scan._native_producer_module_matches(old_v3, v3=True)
    assert not scan._native_producer_module_matches(old_v3, v3=False)
    assert _derive(root)['enabled_values'] == [1]
    old_v2 = ast.parse(_historical(HISTORICAL_V2))
    assert scan._native_producer_module_matches(old_v2, v3=False)
    assert not scan._native_producer_module_matches(old_v2, v3=True)


def test_crossed_optional_and_historical_producer_families_refuse(tmp_path, name, legacy_base):
    root = copied_route(tmp_path)
    path = root / PREPARER
    current, legacy = path.read_text(), _historical(PRE_TERM)
    base, donor = (legacy, current) if legacy_base else (current, legacy)
    prefix, _, suffix = _part(base, name)
    path.write_text(prefix + _part(donor, name)[1] + suffix)
    assert not scan._native_term_producer_bodies_match(scan._tree(path))
    with pytest.raises(scan.ConfigError, match='v2 render|v2 preparation|v2 producer'):
        _derive(root)


test_crossed_optional_and_historical_producer_families_refuse = pytest.mark.parametrize(
    'name,legacy_base', [(name, legacy) for name in PRODUCERS[:-1] for legacy in (False, True)]
)(test_crossed_optional_and_historical_producer_families_refuse)


def test_optional_term_transport_mutations_refuse(tmp_path, name, before, after):
    root = copied_route(tmp_path)
    path = root / PREPARER
    _mutate(path, name, before, after)
    assert not scan._native_term_producer_bodies_match(scan._tree(path))
    with pytest.raises(scan.ConfigError, match='v2 render|v2 preparation|v2 producer'):
        _derive(root)


test_optional_term_transport_mutations_refuse = pytest.mark.parametrize('name,before,after', [
    *[(name, 'term_conformance_version=0', 'term_conformance_version=1')
      for name in ('prepare', '_prepare', 'prepare_synthetic')],
    *[(name, 'term_conformance_version=term_conformance_version,', 'term_conformance_version=0,')
      for name in ('prepare', '_prepare', 'prepare_synthetic')],
    *[(name, 'term_conformance_policy=term_conformance_policy,', 'term_conformance_policy=None,')
      for name in ('prepare', '_prepare', 'prepare_synthetic')],
    *[(name, '    _term_policy_pins(spec, pins)\n', '') for name in ('prepare', '_prepare')],
    ('verify_preparer', ', **term_args)', ')'),
    ('verify_preparer', "('term_conformance_version', 'term_conformance_policy')",
     "('term_conformance_version', 'term_conformance_policy', 'foreign_authority')"),
    ('verify_preparer', "if 'term_conformance_version' in body['render_spec']:", 'if False:'),
    ('_term_policy_pins', 'if not spec.term_conformance_version:', 'if spec.term_conformance_version:'),
    ('_term_policy_pins', '    import json\n', '    import foreign_json as json\n'),
    ('_term_policy_pins', "for item in manifest['sources']", 'for item in ()'),
    ('_term_policy_pins', 'pins.setdefault(str(path), digest) != digest', 'False'),
    ('_term_policy_pins', 'c.sha(path.read_bytes()) != digest', 'False'),
    ('_term_policy_pins', '    policy = spec.term_conformance_policy\n',
     '    launch()\n    policy = spec.term_conformance_policy\n'),
])(test_optional_term_transport_mutations_refuse)


def test_exact_term_bodies_do_not_waive_surrounding_execution_or_source_pins(tmp_path, mutation):
    root = copied_route(tmp_path)
    path = root / PREPARER
    if mutation == 'extra_module_execution':
        path.write_text(path.read_text() + '\nunexpected_call()\n')
    elif mutation == 'helper_rebinding':
        path.write_text(path.read_text() + '\n_term_policy_pins = lambda spec, pins: None\n')
    elif mutation == 'helper_alias':
        path.write_text(path.read_text() + '\nterm_pin_alias = _term_policy_pins\n')
    elif mutation == 'extra_top_level_import':
        path.write_text(path.read_text() + '\nimport foreign_authority\n')
    else:
        authority = root / 'src/data_sheets_schema/native_execution_authority_v2.py'
        authority.write_text(authority.read_text() + '\n# changed source authority\n')
    # Full literal body matches alone grant no surrounding-module exception.
    assert scan._native_term_producer_bodies_match(scan._tree(path))
    with pytest.raises(scan.ConfigError, match='v2 render|v2 preparation|v2 producer|authority source changed'):
        _derive(root)


test_exact_term_bodies_do_not_waive_surrounding_execution_or_source_pins = pytest.mark.parametrize(
    'mutation', ['extra_module_execution', 'helper_rebinding', 'helper_alias',
                 'extra_top_level_import', 'source_pin']
)(test_exact_term_bodies_do_not_waive_surrounding_execution_or_source_pins)
