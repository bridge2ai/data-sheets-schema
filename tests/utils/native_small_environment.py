"""Tiny installed-dependency and schema inputs for issue 6453, 2026-11-29.

Inputs: a monkeypatch fixture and a private directory. Output: a real hashed
installation, schemas and observations of use by ambient and source-loaded
modules. These are synthetic inputs, not full-environment/D4D-schema integration;
the real census, source loaders, engine, publisher and readers remain intact.
"""
import base64
import hashlib
from pathlib import Path
import sys


class _CensusSys:
    """Change only census import paths and isolate its process-local memo."""

    def __init__(self, installation, memo_name):
        self.path = [str(installation)]
        self._memo_name = memo_name

    def __getattr__(self, name):
        if name == self._memo_name:
            # _process_state stores the shared test memo in this proxy's own
            # __dict__; never adopt the real interpreter's environment memo.
            raise AttributeError(name)
        return getattr(sys, name)


class _PreparedSubprocess:
    """Mount the same test inputs in an otherwise genuine fresh verifier."""

    def __init__(self, subprocess, state):
        self._subprocess = subprocess
        self._state = state

    def __getattr__(self, name):
        return getattr(self._subprocess, name)

    def Popen(self, argv, *args, **kwargs):
        expected = [sys.executable, '-I', '-B', '-m',
                    'data_sheets_schema.native_prepared_verifier']
        if list(argv) == expected:
            bootstrap = (Path(__file__).resolve().parents[2] / 'scripts' / 'adhoc'
                         / 'admission_fixture_verifier_6453_20261129.py')
            argv = [sys.executable, '-I', '-B', str(bootstrap),
                    str(self._state['installation']), str(self._state['schema'])]
            self._state['verifier_launches'] += 1
        # Preserve actual pipes, communicate timeout, start_new_session and
        # process cleanup; every unrelated command is passed through unchanged.
        return self._subprocess.Popen(argv, *args, **kwargs)


def mount_small_environment(monkeypatch, installation, *, schema=None):
    """Mount existing synthetic files without creating or changing their bytes.

    Both the test and its isolated verifier use these exact input paths. Ambient
    bindings use the caller's restoration scope; fresh source-loaded modules are
    owned and removed by their genuine loader scope.
    """
    from data_sheets_schema import native_environment_manifest as environment
    from data_sheets_schema import native_execution_authority_v2 as authority
    from data_sheets_schema import native_prepared_worker as worker

    proxy = _CensusSys(installation, environment._PROCESS_STATE_NAME)
    state = {'installation': Path(installation), 'sys_path_before': tuple(sys.path),
             'source_loaded_modules': [], 'proxy': proxy, 'verifier_launches': 0}
    if schema is not None:
        from data_sheets_schema import api_runner
        state['schema'] = Path(schema)
        monkeypatch.setattr(api_runner, 'FULL_SCHEMA_PATH', state['schema'])
        monkeypatch.setattr(api_runner, 'CORE_SCHEMA_PATH', state['schema'])
    prepared_subprocess = _PreparedSubprocess(worker.subprocess, state)
    monkeypatch.setattr(environment, 'sys', proxy)
    monkeypatch.setattr(worker, 'subprocess', prepared_subprocess)
    original = authority._VerifiedBytesLoader.exec_module

    def load(self, module):
        original(self, module)
        name = module.__name__
        if name not in ('data_sheets_schema.api_runner',
                        'data_sheets_schema.native_environment_manifest',
                        'data_sheets_schema.native_prepared_worker'):
            return
        before = authority._own_callables(module)
        real_path = tuple(sys.path)
        if name == 'data_sheets_schema.api_runner' and 'schema' in state:
            module.FULL_SCHEMA_PATH = state['schema']
            module.CORE_SCHEMA_PATH = state['schema']
        elif name == 'data_sheets_schema.native_environment_manifest':
            module.sys = proxy
            state['source_loaded_modules'].append(id(module))
        elif name == 'data_sheets_schema.native_prepared_worker':
            module.subprocess = prepared_subprocess
        assert authority._own_callables(module) == before
        authority.module_source_identity(module)
        assert tuple(sys.path) == real_path

    monkeypatch.setattr(authority._VerifiedBytesLoader, 'exec_module', load)
    return state


def configure_small_environment(monkeypatch, tmp_path):
    """Create one real hashed test distribution and mount its census inputs."""
    installation = tmp_path / 'synthetic-installation'
    metadata = installation / 'admission_fixture-1.0.dist-info'
    metadata.mkdir(parents=True)
    files = {
        'admission_fixture.py': b'SYNTHETIC_ADMISSION_FIXTURE = True\n',
        'admission_fixture-1.0.dist-info/METADATA': (
            b'Metadata-Version: 2.1\nName: admission-fixture\nVersion: 1.0\n'),
    }
    records = []
    for name, raw in files.items():
        (installation / name).write_bytes(raw)
        digest = base64.urlsafe_b64encode(hashlib.sha256(raw).digest()).rstrip(b'=').decode()
        records.append(f'{name},sha256={digest},{len(raw)}\n')
    records.append('admission_fixture-1.0.dist-info/RECORD,,\n')
    (metadata / 'RECORD').write_text(''.join(records), encoding='utf-8')
    return mount_small_environment(monkeypatch, installation)


def configure_small_schemas(monkeypatch, tmp_path):
    """Capture real small schemas for the fictional admission record, not D4D."""
    from data_sheets_schema import api_runner
    schema = tmp_path / 'admission-schema.yaml'
    schema.write_text('''id: https://example.org/admission-schema
name: admission_schema
prefixes:
  xsd: http://www.w3.org/2001/XMLSchema#
default_range: string
types:
  string: {base: str, uri: xsd:string}
slots:
  id: {identifier: true}
  name: {}
  title: {}
  description: {}
  version: {}
  keywords: {multivalued: true}
  creators: {range: Creator, multivalued: true, inlined_as_list: true}
  conforms_to_class: {}
  conforms_to_schema: {}
classes:
  Dataset:
    slots: [id, name, title, description, version, keywords, creators]
  CoreDataset:
    slots: [id, name, title, description, version, keywords, creators,
            conforms_to_class, conforms_to_schema]
  Creator: {slots: [name]}
  FileCollection: {}
  File: {}
  CoreDistribution: {}
''', encoding='utf-8')
    monkeypatch.setattr(api_runner, 'FULL_SCHEMA_PATH', schema)
    monkeypatch.setattr(api_runner, 'CORE_SCHEMA_PATH', schema)
    return schema
