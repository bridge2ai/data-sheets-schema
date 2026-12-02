"""Issue 6512: opt-in term gates preserve legacy selection and block completion."""
from copy import deepcopy
from dataclasses import replace
import hashlib
import json
from pathlib import Path

import pytest
import yaml

from data_sheets_schema import api_runner as api
from data_sheets_schema import native_shared_schema_gates as native_gates
from data_sheets_schema import native_shared_selection
from data_sheets_schema import term_conformance as terms
from data_sheets_schema.native_shared_receipts import schema_snapshot
from data_sheets_schema.schema_snapshot import capture_schema
from tests.test_native_shared_selection import declaration, pin, save
from tests.test_native_shared_render import native_spec
from tests.test_generation_manifest_identity import external


def term_authority(tmp_path, monkeypatch, *, profile='neutral', complete=True):
    """Small retained policy plus nested full/core schemas; no network or provider."""
    index = {'kind': 'd4d_term_index', 'version': 1, 'source_id': 'example',
             'source': {'uri': 'https://example.org/terms', 'version': 'fixture-1',
                        'sha256': hashlib.sha256(b'synthetic term source').hexdigest()},
             'complete': complete, 'identifiers': ['known'], 'obsolete_identifiers': []}
    index_path = tmp_path / 'example-index.json'
    index_path.write_text(json.dumps(index), encoding='utf-8')
    policy = {'kind': 'd4d_term_policy', 'version': 1, 'profile': profile,
              'sources': [{'source_id': 'example', 'path': index_path.name,
                           'sha256': hashlib.sha256(index_path.read_bytes()).hexdigest()}]}
    path = tmp_path / 'term-policy.json'
    path.write_text(json.dumps(policy), encoding='utf-8')
    forms = {'version': 1, 'sources': [{'id': 'example', 'label': 'Example',
              'curies': [{'prefix': 'EX', 'local_prefix': ''}],
              'iri_bases': ['https://example.org/terms/']}]}
    for kind, cls, constant in [('full', 'Dataset', 'FULL_SCHEMA_PATH'),
                                ('core', 'CoreDataset', 'CORE_SCHEMA_PATH')]:
        schema = {'id': 'https://example.org/' + kind, 'name': kind,
                  'prefixes': {'ex': 'https://example.org/', 'xsd': 'http://www.w3.org/2001/XMLSchema#'},
                  'default_prefix': 'ex', 'types': {'string': {'base': 'str', 'uri': 'xsd:string'}},
                  'classes': {cls: {'attributes': {'id': {'range': 'string'},
                      'instances': {'range': 'Instance', 'multivalued': True, 'inlined_as_list': True}}},
                      'Instance': {'attributes': {'term': {'range': 'string', 'values_from': ['EX'],
                          'annotations': {'d4d:termSources': 'Example',
                              'd4d:termSourceIdentifierForms': json.dumps(forms)}}}}}}
        selected = tmp_path / (kind + '.yaml')
        selected.write_text(yaml.safe_dump(schema), encoding='utf-8')
        monkeypatch.setattr(api, constant, selected)
    return {'path': str(path), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}


def selected_spec(tmp_path, policy=None, **extra):
    bundle = tmp_path / 'bundle.txt'
    bundle.write_text('Synthetic source.\n', encoding='utf-8')
    return api.RunSpec(project='EXAMPLE', arm='baseline', method='claudecode_api',
        bundle=bundle, label='term-test', manifest=None, profile='neutral',
        run_date='2026-12-02', provider='fixture', out_dir=tmp_path / 'out',
        term_conformance_version=1 if policy is not None else 0,
        term_conformance_policy=policy, **extra)


def write_pair(spec, full='EX:known', core='EX:known'):
    for path, value in [(spec.full_path, full), (spec.core_path, core)]:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(yaml.safe_dump({'id': 'example:1', 'instances': [{'term': value}]}), encoding='utf-8')


def test_default_and_explicit_zero_keep_render_spec_bytes(tmp_path):
    spec = selected_spec(tmp_path)
    again = replace(spec, term_conformance_version=0)
    assert api.render_spec_payload(spec) == api.render_spec_payload(again)
    assert not any(key.startswith('term_conformance') for key in spec.render_spec())
    assert api.term_conformance_check(spec) is None


def test_selected_policy_is_compact_and_replay_requires_exact_authority(tmp_path, monkeypatch):
    policy = term_authority(tmp_path, monkeypatch)
    spec = selected_spec(tmp_path, policy)
    saved = spec.render_spec()
    assert saved['term_conformance_policy'] == policy
    assert 'identifiers' not in json.dumps(saved['term_conformance_policy'])
    assert str(tmp_path) not in json.dumps(saved['term_conformance_schemas'])
    replay = api.RunSpec.from_render_spec(saved, project=spec.project, method=spec.method, label=spec.label)
    assert replay.render_spec() == saved
    policy['sha256'] = '0' * 64
    assert spec.render_spec() == saved  # Caller-owned mapping was copied.
    (tmp_path / 'example-index.json').write_text('{}', encoding='utf-8')
    with pytest.raises(ValueError, match='hash|index'):
        api.RunSpec.from_render_spec(saved, project=spec.project, method=spec.method, label=spec.label)


def test_replay_refuses_changed_schema_members(tmp_path, monkeypatch):
    spec = selected_spec(tmp_path, term_authority(tmp_path, monkeypatch))
    saved = spec.render_spec()
    path = tmp_path / 'core.yaml'
    path.write_text(path.read_text() + '\n# changed selected schema\n', encoding='utf-8')
    with pytest.raises(ValueError, match='schema member hashes'):
        api.RunSpec.from_render_spec(saved, project=spec.project, method=spec.method, label=spec.label)


def test_preflight_refuses_incomplete_lookup_before_client_creation(tmp_path, monkeypatch):
    policy = term_authority(tmp_path, monkeypatch, complete=False)
    monkeypatch.setattr(api, '_client', lambda: pytest.fail('provider client must not be created'))
    with pytest.raises(ValueError, match='complete term index'):
        selected_spec(tmp_path, policy)


@pytest.mark.parametrize('artifact', ['full', 'core'])
def test_each_final_record_blocks_completion_on_invalid_nested_term(tmp_path, monkeypatch, artifact):
    spec = selected_spec(tmp_path, term_authority(tmp_path, monkeypatch))
    write_pair(spec, **{artifact: 'EX:missing'})
    problems = []
    result = api._term_conformance_completion(spec, problems)
    assert result['checked'] is True and result['passed'] is False
    assert result['records'][artifact]['counts']['invalid'] == 1
    assert problems and problems[0]['check'] == 'term_conformance'
    assert '/instances/0/term' in json.dumps(result['records'][artifact]['findings'])


def test_live_check_uses_captured_policy_and_vocabulary(tmp_path, monkeypatch):
    spec = selected_spec(tmp_path, term_authority(tmp_path, monkeypatch))
    write_pair(spec)
    (tmp_path / 'example-index.json').write_text('{}', encoding='utf-8')
    from data_sheets_schema import profiles
    monkeypatch.setattr(profiles, 'vocabulary_bytes', lambda *a: pytest.fail('ambient vocabulary read'))
    result = api.term_conformance_check(spec)
    assert result['checked'] is True and result['passed'] is True
    assert result['counts']['valid'] == 2


def test_downgrade_after_selection_refuses_before_startup(tmp_path, monkeypatch):
    spec = selected_spec(tmp_path, term_authority(tmp_path, monkeypatch))
    spec.term_conformance_version = 0
    spec.term_conformance_policy = spec.term_conformance_vocabulary = spec.term_conformance_schemas = None
    spec.term_conformance_artifacts = None
    monkeypatch.setattr(api, '_prelock_checks', lambda *a, **kw: pytest.fail('startup must not run'))
    with pytest.raises(ValueError, match='changed after construction'):
        api.execute(spec)


def test_native_schema_gate_enforces_terms_using_captured_pair(declaration, tmp_path, monkeypatch):
    policy = term_authority(tmp_path, monkeypatch)
    for kind, cls in [('full', 'Dataset'), ('core', 'CoreDataset')]:
        snapshot = capture_schema(tmp_path / (kind + '.yaml'), strict=True)
        declaration['inputs'][kind + '_schema'] = {'root': str(snapshot.sources[0][1]),
            'root_class': cls, 'sources': [{'name': name, **pin(path, raw)}
                                        for name, path, raw in snapshot.sources]}
    save(declaration)
    captured = native_shared_selection.capture(declaration['registration_path'])
    capture = terms.capture_policy(Path(policy['path']), policy['sha256'], profile_name='neutral')
    metadata = {'term_conformance_version': 1, 'term_conformance_policy': policy,
                'term_conformance_vocabulary': {'raw': '', 'sha256': hashlib.sha256(b'').hexdigest()},
                'term_conformance_schemas': {kind: api._term_schema_identity(schema_snapshot(captured, kind))
                                             for kind in ('full', 'core')}}
    full = b'id: example:1\ninstances: [{term: EX:known}]\n'
    core = b'id: example:1\ninstances: [{term: EX:missing}]\n'
    assert native_gates.check_schemas(captured, full, core) == {'passed': True, 'problems': []}
    result = native_gates.check_schemas(captured, full, core,
        term_conformance=metadata, term_policy_capture=capture)
    assert result['checked'] is True and result['passed'] is False
    assert result['term_conformance']['records']['core']['counts']['invalid'] == 1
    altered = deepcopy(metadata)
    altered['term_conformance_vocabulary']['sha256'] = '0' * 64
    with pytest.raises(ValueError, match='vocabulary'):
        native_gates.check_schemas(captured, full, core,
            term_conformance=altered, term_policy_capture=capture)


def test_cli_opt_in_requires_policy_and_hash_before_planning(tmp_path, monkeypatch):
    from click.testing import CliRunner
    from data_sheets_schema.cli.api import plan_cmd
    monkeypatch.setattr(api, 'plan', lambda *a, **kw: pytest.fail('planning must not run'))
    bundle = tmp_path / 'input.txt'
    bundle.write_text('source', encoding='utf-8')
    result = CliRunner().invoke(plan_cmd, ['--project', 'EXAMPLE', '--label', 'new',
        '--bundle', str(bundle), '--manifest', 'none', '--term-conformance-version', '1'])
    assert result.exit_code != 0
    assert 'policy and its expected SHA256' in result.output


def test_native_replay_has_pinned_schemas_for_final_recorder(native_spec, tmp_path, monkeypatch):
    from data_sheets_schema import native_shared_contract as contract
    from data_sheets_schema import corpus
    monkeypatch.setattr(corpus, 'root', lambda *args: tmp_path.resolve())
    policy = term_authority(tmp_path, monkeypatch)
    document = native_spec._native_shared_generation_capture.document()
    for kind, cls in [('full', 'Dataset'), ('core', 'CoreDataset')]:
        snapshot = capture_schema(tmp_path / (kind + '.yaml'), strict=True)
        document['inputs'][kind + '_schema'] = {'root': str(snapshot.sources[0][1]),
            'root_class': cls, 'sources': [{'name': name, **pin(path, raw)}
                                        for name, path, raw in snapshot.sources]}
    save(document)
    spec = replace(native_spec,
        native_shared_generation_registration=contract.canonical(document).decode('utf-8'),
        term_conformance_version=1, term_conformance_policy=policy)
    spec._native_shared_runtime_capture = native_spec._native_shared_runtime_capture
    spec._native_shared_max_draft_checks = native_spec._native_shared_max_draft_checks
    assert spec.full_path.is_relative_to(tmp_path) and spec.core_path.is_relative_to(tmp_path)
    write_pair(spec)
    recorded = spec.render_spec()
    # This explicit new check needs retained schemas/policy, not fresh source
    # bundle capture; historical native replay remains independent of live inputs.
    Path(document['inputs']['bundle']['path']).write_text('changed source after rendering')
    restored = api.RunSpec.from_render_spec(recorded, project=spec.project,
                                          method=spec.method, label=spec.label)
    assert restored.render_spec() == recorded
    result = api.term_conformance_check(restored)
    assert result['checked'] is True and result['passed'] is True
    assert result['counts']['valid'] == 2
    (tmp_path / 'core.yaml').write_text((tmp_path / 'core.yaml').read_text() + '\n# changed closure\n')
    with pytest.raises(ValueError, match='schema capture differs'):
        api.RunSpec.from_render_spec(recorded, project=spec.project,
                                    method=spec.method, label=spec.label)


def test_shared_replay_restores_manifest_before_term_authority(external, tmp_path, monkeypatch):
    from tests.test_shared_generation_selection import registration_for, selected_spec as shared_spec
    policy = term_authority(tmp_path, monkeypatch)
    base = replace(external, profile='neutral', profile_basis='explicit test caller')
    selected = shared_spec(base, registration_for(base))
    spec = replace(selected, term_conformance_version=1, term_conformance_policy=policy)
    spec.bind_api_header_values(api._model_settings(spec.condition))
    recorded = spec.render_spec()
    assert recorded['manifest'] is not None
    restored = api.RunSpec.from_render_spec(recorded, project=spec.project,
                                          method=spec.method, label=spec.label)
    assert restored.manifest == spec.manifest
    assert restored.render_spec() == recorded
    write_pair(spec)
    result = api.term_conformance_check(restored)
    assert result['checked'] is True and result['passed'] is True
    assert result['counts']['valid'] == 2


def test_api_replay_checks_bound_outputs_instead_of_conventional_decoys(tmp_path, monkeypatch):
    from data_sheets_schema import corpus
    monkeypatch.setattr(corpus, 'root', lambda *args: tmp_path.resolve())
    spec = selected_spec(tmp_path, term_authority(tmp_path, monkeypatch))
    write_pair(spec, full='EX:missing')
    recorded = spec.render_spec()
    assert recorded['term_conformance_artifacts'] == {'full': str(spec.full_path), 'core': str(spec.core_path)}
    restored = api.RunSpec.from_render_spec(recorded, project=spec.project,
                                          method=spec.method, label=spec.label)
    assert restored.out_dir is None and restored.full_path != spec.full_path
    assert restored.full_path.is_relative_to(tmp_path) and restored.core_path.is_relative_to(tmp_path)
    write_pair(restored)  # Valid conventional decoys must not replace selected files.
    assert api.term_conformance_paths(restored) == (spec.full_path, spec.core_path)
    result = api.term_conformance_check(restored)
    assert result['checked'] is True and result['passed'] is False
    assert result['records']['full']['counts']['invalid'] == 1
    assert result['records']['full']['inputs']['record_sha256'] == hashlib.sha256(spec.full_path.read_bytes()).hexdigest()
    incomplete = deepcopy(recorded)
    del incomplete['term_conformance_artifacts']
    with pytest.raises(ValueError, match='complete explicit version 1'):
        api.RunSpec.from_render_spec(incomplete, project=spec.project, method=spec.method, label=spec.label)


def test_live_output_mutation_is_refused_before_startup(tmp_path, monkeypatch):
    spec = selected_spec(tmp_path, term_authority(tmp_path, monkeypatch))
    spec.out_dir = tmp_path / 'different-output'
    monkeypatch.setattr(api, '_prelock_checks', lambda *args, **kwargs: pytest.fail('startup must not run'))
    with pytest.raises(ValueError, match='output paths changed'):
        api.execute(spec)
