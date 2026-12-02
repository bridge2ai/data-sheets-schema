"""U5 source-only v2 CLI/producer proofs, 2026-11-08; no generation imports.

Fixtures preserve the real route, then change one authority/dataflow edge.
They prove source derivation only, never the absent protected U1 installation.
"""
import ast

import pytest

from tests.test_generation_specificity_delegated import ROOT, RUNNER, scan
from tests.test_native_u1_scanner_contracts import _native_route_root

CLI = 'src/data_sheets_schema/cli/prompt.py'
PREPARER = 'src/data_sheets_schema/native_execution_registration_v2.py'
STAGE = 'src/data_sheets_schema/native_shared_stage/__init__.py'


def copied_route(tmp_path):
    # The complete source-bound U3-F2 authority closure is part of the proof.
    return _native_route_root(tmp_path)


def _producer_source(path, producer):
    """Select one exact hook owner while preserving every surrounding byte."""
    assert producer in ('prepare', '_prepare')
    source = path.read_bytes()
    definitions = [node for node in ast.parse(source).body
                   if isinstance(node, ast.FunctionDef) and node.name == producer]
    assert len(definitions) == 1
    function = definitions[0]
    lines = source.splitlines(keepends=True)
    return (b''.join(lines[:function.lineno - 1]),
            b''.join(lines[function.lineno - 1:function.end_lineno]),
            b''.join(lines[function.end_lineno:]))


@pytest.mark.parametrize('relative,producer,before,after', [
    (CLI, None, '@prompt.command("render-native-shared")', '@wrap_consumer\n@prompt.command("render-native-shared")'),
    (CLI, None, 'native_execution_registration_v2 as preparation', 'foreign_preparer as preparation'),
    (CLI, None, 'preparation.prepare(selection, runtime_declaration, job_id=job_id,',
     'preparation.prepare(runtime_declaration, selection, job_id=job_id,'),
    (CLI, None, 'job_id=job_id,', 'job_id="other-job",'),
    (CLI, None, "run_date=run_date.strftime('%Y-%m-%d'),", 'run_date="2026-01-01",'),
    (CLI, None, 'max_draft_checks=max_draft_checks)', 'max_draft_checks=1)'),
    (CLI, None, "body = envelope['registration']", "body = envelope['other']"),
    (CLI, None, "text = body['instruction']", "text = 'replacement instruction'"),
    (CLI, None, "stream.write(text)", "stream.write('replacement instruction')"),
    (CLI, None, '        body = envelope', '        preparation.prepare = replacement\n        body = envelope'),
    (CLI, None, '    raw = text.encode', '    launch()\n    raw = text.encode'),
    (PREPARER, None, 'from . import native_shared_selection as selection', 'from . import foreign_selection as selection'),
    *[(PREPARER, producer, before, after)
      for producer in ('prepare', '_prepare')
      for before, after in [
          ('captured = selection.capture(selection_path)', 'captured = selection.capture(runtime_path)'),
          ('native_shared_generation_version=1,', 'native_shared_generation_version=0,'),
          ('spec._native_shared_runtime_capture = runtime_capture', 'spec._native_shared_runtime_capture = replacement'),
          ('spec._native_shared_max_draft_checks = max_draft_checks', 'spec._native_shared_max_draft_checks = 1'),
          ('    instruction = spec.instruction', '    instruction = "replacement instruction"'),
          ("'instruction': instruction,", "'instruction': 'replacement',"),
          ('    return _envelope(body, dependencies)', '    return _envelope({}, dependencies)'),
      ]],
    (PREPARER, None, 'wire.envelope(body)', 'wire.envelope({})'),
    (PREPARER, None, '\nVERSION = 3', '\nVERSION = 2'),
])
def test_v2_route_refuses_one_changed_producer_or_consumer(tmp_path, relative, producer, before, after):
    root = copied_route(tmp_path)
    assert scan.derive_native_shared_route(root, scan._tree(root / RUNNER))['enabled_values'] == [1]
    path = root / relative
    if producer is None:
        prefix, source, suffix = b'', path.read_bytes(), b''
    else:
        prefix, source, suffix = _producer_source(path, producer)
    assert source.count(before.encode('utf-8')) == 1
    path.write_bytes(prefix + source.replace(before.encode('utf-8'), after.encode('utf-8'), 1) + suffix)
    diagnostic = ('CLI uses an unproved constructor, contract or runtime binding'
                  if (relative, before, after) == (CLI,
                      'native_execution_registration_v2 as preparation',
                      'foreign_preparer as preparation')
                  else 'v2 render|v2 preparation|v2 producer')
    with pytest.raises(scan.ConfigError, match=diagnostic):
        scan.derive_native_shared_route(root, scan._tree(root / RUNNER))


@pytest.mark.parametrize('binding', ['prepare = lambda *args: {}',
                                    'def prepare(*args):\n    return {}',
                                    'prepare.__code__ = replacement',
                                    'setattr(prepare, "__code__", replacement)',
                                    'selection = replacement'])
def test_v2_route_refuses_rebound_preparer_authority(tmp_path, binding):
    root = copied_route(tmp_path)
    path = root / PREPARER
    path.write_text(path.read_text() + '\n' + binding + '\n')
    with pytest.raises(scan.ConfigError, match='v2 render|v2 preparation|v2 producer'):
        scan.derive_native_shared_route(root, scan._tree(root / RUNNER))


@pytest.mark.parametrize('mutation', [
    'selection.capture = replacement',
    'authority.loaded_dependencies = replacement',
    'c.canonical = replacement',
    "c.HARD_LIMITS['input_bytes'] = 1",
    'del selection.capture',
    "setattr(selection, 'capture', replacement)",
    "delattr(authority, 'loaded_dependencies')",
    'alias = selection\nalias.capture = replacement',
    'alias = selection.capture\nalias.__code__ = replacement',
    "alias = c.HARD_LIMITS\nalias['input_bytes'] = 1",
    "selection.__dict__['capture'] = replacement",
    "vars(selection)['capture'] = replacement",
    "c.HARD_LIMITS.update({'input_bytes': 1})",
    "setattr(Path, 'cwd', replacement)",
    'alias = validate_runtime\nalias.__code__ = replacement',
])
def test_v2_route_refuses_imported_authority_mutations_and_escapes(tmp_path, mutation):
    root = copied_route(tmp_path)
    assert scan.derive_native_shared_route(root, scan._tree(root / RUNNER))['enabled_values'] == [1]
    path = root / PREPARER
    path.write_text(path.read_text() + '\n' + mutation + '\n')
    with pytest.raises(scan.ConfigError, match='v2 preparation imported authority'):
        scan.derive_native_shared_route(root, scan._tree(root / RUNNER))


def copied_procedure(tmp_path):
    for relative in (STAGE, 'src/data_sheets_schema/native_shared_stage/__main__.py',
                     'src/data_sheets_schema/native_shared_receipts.py',
                     'src/data_sheets_schema/typed_audit.py',
                     'src/data_sheets_schema/audit_omissions.py',
                     'src/data_sheets_schema/native_shared_render.py'):
        path = tmp_path / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes((ROOT / relative).read_bytes())
    return tmp_path


@pytest.mark.parametrize('before,after', [
    ('            environment_manifest_path=environment_manifest,\n', ''),
    ('environment_manifest_path=environment_manifest,', 'manifest_path=environment_manifest,'),
    ('environment_manifest_path=environment_manifest,',
     'environment_manifest_path=environment_manifest, unchecked=True,'),
    ('@click.option("--environment-manifest", required=True,',
     '@click.option("--environment-manifest", required=False,'),
])
def test_v3_cli_manifest_argument_is_exact(tmp_path, before, after):
    root = copied_route(tmp_path)
    assert scan.derive_native_shared_route(root, scan._tree(root / RUNNER))['renderer'] == 26
    path = root / CLI
    source = path.read_text()
    assert source.count(before) == 1
    path.write_text(source.replace(before, after, 1))
    with pytest.raises(scan.ConfigError, match='unsupported v2 render producer: render_native_shared'):
        scan.derive_native_shared_route(root, scan._tree(root / RUNNER))


@pytest.mark.parametrize('producer', ['prepare', '_prepare'])
@pytest.mark.parametrize('before,after', [
    ("'environment_manifest': environment_pin,", "'manifest': environment_pin,"),
    ('environment_pin = _environment_pin(environment_manifest_path, pins)', 'environment_pin = {}'),
    ('    native_environment_manifest.verify(environment_pin, mode=native_environment_manifest.preparation_mode())\n', ''),
])
def test_v3_preparer_manifest_field_and_fresh_checks_are_exact(tmp_path, producer, before, after):
    root = copied_route(tmp_path)
    assert scan.derive_native_shared_route(root, scan._tree(root / RUNNER))['renderer'] == 26
    path = root / PREPARER
    prefix, source, suffix = _producer_source(path, producer)
    assert source.count(before.encode()) == 1
    path.write_bytes(prefix + source.replace(before.encode(), after.encode(), 1) + suffix)
    # A changed helper rejects the complete term-enabled family, so the
    # historical-template fallback may refuse its entry producer first (#6522).
    with pytest.raises(scan.ConfigError, match=r'unsupported v2 render producer: (?:prepare|_prepare)'):
        scan.derive_native_shared_route(root, scan._tree(root / RUNNER))


@pytest.mark.parametrize('relative,before,after', [
    ('native_shared_authority_wire.py', "value['registration']['schema_version'] != VERSION",
     "value['registration']['schema_version'] == VERSION"),
    ('native_shared_authority_wire.py', "value['controller_sources_sha256'] != CONTROLLER_SOURCES_SHA256",
     "value['controller_sources_sha256'] == CONTROLLER_SOURCES_SHA256"),
    ('native_environment_manifest.py', '\nVERSION = 1', '\nVERSION = 2'),
    ('native_environment_manifest.py', 'for attempt in range(3):', 'for attempt in range(4):'),
])
def test_v3_wire_and_manifest_callees_are_source_bound(tmp_path, relative, before, after):
    root = copied_route(tmp_path)
    route = scan.derive_native_shared_route(root, scan._tree(root / RUNNER))
    relative = 'src/data_sheets_schema/' + relative
    assert relative in route['evidence']
    path = root / relative
    source = path.read_text()
    prefix = suffix = ''
    if relative.endswith('/native_shared_authority_wire.py'):
        # The historical read-only parser also compares the controller pin.
        # Mutate only the current parser; preserve the historical fixture bytes.
        function = next(n for n in ast.parse(source).body
                        if isinstance(n, ast.FunctionDef) and n.name == 'require_envelope')
        lines = source.splitlines(keepends=True)
        prefix = ''.join(lines[:function.lineno - 1])
        suffix = ''.join(lines[function.end_lineno:])
        source = ''.join(lines[function.lineno - 1:function.end_lineno])
    assert source.count(before) == 1
    path.write_text(prefix + source.replace(before, after, 1) + suffix)
    with pytest.raises(scan.ConfigError, match='v2 envelope authority source changed: ' + relative):
        scan.derive_native_shared_route(root, scan._tree(root / RUNNER))


@pytest.mark.parametrize('statement', [
    'from . import native_environment_manifest as unchecked',
    'from .native_shared_authority_wire import require_envelope as unchecked',
    'import data_sheets_schema.native_shared_authority_wire as unchecked',
])
def test_v3_extra_callee_alias_import_refuses(tmp_path, statement):
    root = copied_route(tmp_path)
    assert scan.derive_native_shared_route(root, scan._tree(root / RUNNER))['renderer'] == 26
    path = root / PREPARER
    path.write_text(path.read_text() + '\n' + statement + '\n')
    with pytest.raises(scan.ConfigError, match='v2 preparation profile authority has an unsupported import'):
        scan.derive_native_shared_route(root, scan._tree(root / RUNNER))


def test_stage_package_and_private_options_derive_current_response_roster(tmp_path):
    root = copied_procedure(tmp_path)
    result = scan.derive_native_shared_procedure(root)
    assert result['protocol_responses']['formula'] == 'R + W + 2'
    assert result['model_calls_minimum'] is None
    assert [stage['kind'] for stage in result['stages']] == [
        'receipt', 'worker', 'omission', 'integration']
    # Calibrated refusal: retain the original private-association check with a
    # real broken consumer instead of asserting the now-repaired producer fails.
    path = root / STAGE
    source = path.read_text()
    before = "max_request_bytes=limits['max_request_bytes'], **self.options)"
    assert source.count(before) == 1
    path.write_text(source.replace(before, before.replace('**self.options', '**{}'), 1))
    with pytest.raises(scan.ConfigError, match='native packet lacks its fixed private receipt-catalog association'):
        scan.derive_native_shared_procedure(root)


def test_stage_package_wrong_relative_import_does_not_derive(tmp_path):
    root = copied_procedure(tmp_path)
    path = root / STAGE
    source = path.read_text()
    before = 'from .. import native_shared_receipts as nr'
    assert source.count(before) == 1
    path.write_text(source.replace(before, 'from . import native_shared_receipts as nr'))
    with pytest.raises(scan.ConfigError, match='missing fixed producer import nr'):
        scan.derive_native_shared_procedure(root)


def test_stage_procedure_never_falls_back_to_legacy_module(tmp_path):
    root = copied_procedure(tmp_path)
    path = root / STAGE
    legacy = root / 'src/data_sheets_schema/native_shared_stage.py'
    legacy.write_bytes(path.read_bytes())
    path.unlink()
    with pytest.raises(scan.ConfigError, match='cannot be read or parsed'):
        scan.derive_native_shared_procedure(root)
