"""Fixed engine boundary and old facade fault-seam preservation; no child calls."""
from copy import deepcopy
from dataclasses import replace
from types import ModuleType, SimpleNamespace
import sys

import pytest

from data_sheets_schema import native_execution as old
from data_sheets_schema import native_attribution_controller as v1_composition
from data_sheets_schema import native_attribution_results as v1_replay
from data_sheets_schema import native_execution_authority as v1_authority
from data_sheets_schema import native_execution_gates as v1_gates
from data_sheets_schema import native_execution_registration as v1_registration
from data_sheets_schema import native_supervisor_gates as v1_shared
from data_sheets_schema import native_execution_orchestration as engine
from data_sheets_schema import native_execution_authority_v2 as authority
from data_sheets_schema import native_shared_execution_orchestration as native


def legacy_contract():
    """Exercise the extracted contract without refactoring the current legacy facade."""
    # The retired v1 kind literal; native_execution no longer carries it.
    return engine.ExecutionContract(kind='d4d_native_attribution_attempt', registration=v1_registration,
        composition=v1_composition, authority=v1_authority, gates=v1_gates,
        replay=v1_replay, shared=v1_shared)


def test_old_facade_keeps_current_effect_functions(monkeypatch):
    # The v1 launch is retired (#6615): it refuses before verifying anything.
    seen = []
    monkeypatch.setattr(v1_registration, 'verified', lambda raw: seen.append(raw))
    with pytest.raises(ValueError) as caught:
        old.launch(b'exact registration', review_path='r', ci_path='c', launch_word_path='w')
    assert str(caught.value) == old.RETIRED_LAUNCH
    assert seen == []
    for name, effect in (('_file', 'file'), ('durable_new', 'durable_new'),
            ('_sync_directory', 'sync_directory'), ('_mkdir_durable', 'mkdir_durable'),
            ('_signals', 'signals'), ('_now', 'now'), ('_probe_runtime', 'probe_runtime'),
            ('expected_runtime_observation', 'expected_runtime_observation'),
            ('authorizations', 'authorizations'), ('_unchanged', 'unchanged')):
        unique = lambda *a, **k: None
        monkeypatch.setattr(native, name, unique)
        assert getattr(native._engine_bindings()[1], effect) is unique


def test_fixed_contract_cannot_select_foreign_semantic_module():
    contract, _ = native._engine_bindings()
    contract.require_fixed()
    for field in ('registration', 'composition', 'authority', 'gates', 'replay', 'shared'):
        with pytest.raises(ValueError, match='fixed package'):
            replace(contract, **{field: ModuleType('foreign_plugin')}).require_fixed()
    with pytest.raises(ValueError, match='fixed package'):
        replace(contract, kind='caller_chosen_kind').require_fixed()


def test_proposal_gate_census_uses_the_real_fixed_engine_contract():
    from data_sheets_schema import native_shared_registration_orchestration as proposal
    assert proposal._require_integrated_gate_implementation() is None


def test_wrong_engine_layer_refuses_before_input_reads_or_c_loading(monkeypatch):
    from data_sheets_schema import native_shared_registration as consumer
    from data_sheets_schema import native_shared_registration_orchestration as proposal
    touched = []

    def forbidden(*args, **kwargs):
        touched.append(True)
        pytest.fail('wrong engine contract reached input reads or C loading')

    # A real module from the wrong layer, never a fake classifier carrier.
    monkeypatch.setattr(native, 'registration', consumer)
    monkeypatch.setattr(consumer, '_read', forbidden)
    monkeypatch.setattr(proposal.permission_inputs, 'loaded_permission_inputs', forbidden)
    with pytest.raises(ValueError, match='fixed package execution contract'):
        proposal._registration_body('/unused/composition', '/unused/system',
            permission_probe_path='/unused/probe', attempt_id='attempt',
            attempt_directory='/unused/attempt', evidence_directory='/unused/evidence',
            max_draft_checks=2)
    assert touched == []


def test_new_engine_does_not_accept_the_frozen_legacy_contract():
    contract = legacy_contract()
    with pytest.raises(ValueError, match='fixed package'):
        contract.require_fixed()


def test_new_transport_requires_truthful_axis_and_mandatory_policy_observer():
    contract, _ = native._engine_bindings()
    checked=[]
    adapter=SimpleNamespace(spec=SimpleNamespace(render_version=26, native_shared_generation_version=1),
        policy={'registered': True}, classify=lambda:None, observe=lambda:None,
        require_phase_authority=lambda:checked.append(True))
    assert contract.transport_phase_spec(adapter) is None
    assert checked == [True]
    for name, value in (('render_version', 25), ('render_version', 26.0),
                        ('native_shared_generation_version', True), ('native_shared_generation_version', 0)):
        before=getattr(adapter.spec,name)
        setattr(adapter.spec,name,value)
        with pytest.raises(ValueError,match='selected policy and phase'):
            contract.transport_phase_spec(adapter)
        setattr(adapter.spec,name,before)
    adapter.policy={}
    with pytest.raises(ValueError,match='selected policy and phase'):
        contract.transport_phase_spec(adapter)


def test_engine_in_actual_source_closure_and_foreign_loaded_origin_refused(monkeypatch):
    identity=authority.dependency_identity()
    assert 'src/data_sheets_schema/native_execution_orchestration.py' in identity['base']['package_sources']
    foreign=ModuleType('data_sheets_schema.native_execution_orchestration')
    foreign.__file__='/outside-selected-package/native_execution_orchestration.py'
    monkeypatch.setitem(sys.modules, foreign.__name__, foreign)
    with pytest.raises(ValueError,match='another origin'):
        authority.dependency_identity()


LIFECYCLE = {
    'runtime_observation': ('runtime-observation.json', 'runtime_authority',
        'runtime observation, captured authority gate and lifecycle record disagree',
        'runtime observation fallback requires an unchecked failed gate and no artifact'),
    'keep_awake': ('keep-awake.json', 'keep_awake',
        'cleanup evidence, observed release outcome and gate disagree',
        'cleanup fallback requires an unchecked failed gate and no artifact'),
}


@pytest.mark.parametrize('observation_passes',[False,True])
@pytest.mark.parametrize('present',[
    ('runtime-observation.json',), ('keep-awake.json',),
    ('runtime-observation.json','keep-awake.json'),
])
def test_v2_lifecycle_check_recomputes_each_present_artifact(tmp_path,present,observation_passes):
    """#6646, #6655: the v2 check recomputes the runtime and cleanup gates from saved bytes.

    Ported from the version 1 readback test removed with that reader (#6618). The
    check runs with the fixed v2 effects on synthetic lifecycle bytes; nothing is
    launched and no auth or runtime process runs.
    """
    from data_sheets_schema import native_attribution_registration as encoding
    from data_sheets_schema import native_execution_gates as checks
    _, effects = native._engine_bindings()
    attempt=tmp_path/'attempt';attempt.mkdir()
    executable=tmp_path/'synthetic-runtime-file';executable.write_bytes(b'never executed\n');executable.chmod(0o700)
    policy={'policy':'not_applicable','host_platform':sys.platform,'basis':'synthetic readback only'}
    value={'runtime':{'executable':{'path':str(executable),'sha256':encoding._sha(executable.read_bytes()),
        'version':'synthetic'},'auth':{'loggedIn':True,'authMethod':'synthetic',
        'apiProvider':'synthetic','subscriptionType':'synthetic'},'keep_awake':policy},'environment':{}}
    identity=effects.expected_runtime_observation(value)
    observation=({'checked':True,'passed':True,**identity} if observation_passes
                 else {'checked':False,'passed':False,'reason':'synthetic auth refusal'})
    awake={'passed':True,'policy':policy,'state':'explicitly_not_applicable','signals_received':[]}
    lifecycle_raw={'runtime-observation.json':encoding._encoded(observation),
                   'keep-awake.json':encoding._encoded(awake)}
    gates={name:{'checked':False,'passed':False,'reason':'synthetic incomplete run'} for name in engine.GATES}
    if 'runtime-observation.json' in present:
        gates['runtime_authority']=checks.runtime_observation_result(lifecycle_raw['runtime-observation.json'],
            observation,identity)
        assert gates['runtime_authority']['passed'] is observation_passes
    if 'keep-awake.json' in present:
        gates['keep_awake']=checks.cleanup_result(lifecycle_raw['keep-awake.json'],awake,policy)
        assert gates['keep_awake']['passed'] is True
    result={'gates':gates,'runtime_observation':observation,'keep_awake':awake,
        'lifecycle_artifacts':{name:{'path':str(attempt/name),'sha256':encoding._sha(lifecycle_raw[name])} for name in present}}
    for name in present:(attempt/name).write_bytes(lifecycle_raw[name])

    def check(candidate):
        return engine._check_lifecycle(value,candidate,attempt,effects.file,effects.expected_runtime_observation,
                                       completion=False)

    assert check(result) is None
    for field,(name,gate,mismatch,fallback) in LIFECYCLE.items():
        if name in present:
            # A rewritten outcome, or a rewritten gate, is compared with the gate
            # recomputed from the saved bytes.
            for forge in ('outcome','gate'):
                forged=deepcopy(result)
                target=forged[field] if forge=='outcome' else forged['gates'][gate]
                target['passed']=not target['passed']
                with pytest.raises(ValueError,match=mismatch):
                    check(forged)
        else:
            # Without a pinned artifact the gate must stay unchecked and failed,
            # and nothing may sit at the artifact's path, not even a symlink.
            (attempt/name).write_bytes(lifecycle_raw[name])
            with pytest.raises(ValueError,match=fallback):
                check(result)
            (attempt/name).unlink()
            (attempt/name).symlink_to(tmp_path/'absent-target')
            with pytest.raises(ValueError,match=fallback):
                check(result)
            (attempt/name).unlink()
            for shape in ({'checked':True,'passed':False,'reason':'forged'},
                          {'checked':False,'passed':True,'reason':'forged'},
                          {'checked':False,'passed':False,'reason':'forged','basis':'forged'}):
                forged=deepcopy(result)
                forged['gates'][gate]=shape
                with pytest.raises(ValueError,match=fallback):
                    check(forged)
    assert check(result) is None


def test_fixed_shared_activation_requires_new_phase_authority():
    contract, _ = native._engine_bindings()
    calls=[]
    adapter=SimpleNamespace(spec=SimpleNamespace(render_version=26,native_shared_generation_version=1),
        policy={'selected':True},classify=lambda:None,observe=lambda:None,
        require_phase_authority=lambda:calls.append('phase'),
        activate_before_dispatch=lambda raw:calls.append(raw))
    contract.activate_before_dispatch(adapter,b'new exact started bytes')
    assert calls==['phase',b'new exact started bytes']
    adapter.spec.render_version=25
    with pytest.raises(ValueError):contract.activate_before_dispatch(adapter,b'foreign')
    assert calls[-1]=='phase' and b'foreign' not in calls


@pytest.mark.parametrize('wire', [
    b'{"schema_version":1}',
    b'{"authority_version":true,"controller_sources_sha256":"wrong","registration":{}}',
    b'{"authority_version":2,"controller_sources_sha256":"wrong","registration":{"schema_version":2}}',
])
def test_shared_front_door_refuses_foreign_authority_before_any_effect(tmp_path, monkeypatch, wire):
    def forbidden(*args, **kwargs):
        pytest.fail('invalid v2 authority reached an effect')
    for name in ('durable_new', '_mkdir_durable', '_probe_runtime'):
        monkeypatch.setattr(native, name, forbidden)
    from data_sheets_schema import native_subscription_guard
    monkeypatch.setattr(native_subscription_guard, 'load_guard', forbidden)
    before = tuple(tmp_path.iterdir())
    with pytest.raises(ValueError):
        native.launch(wire, review_path=tmp_path/'review', ci_path=tmp_path/'ci',
            launch_word_path=tmp_path/'word', subscription_guard_path=tmp_path/'guard',
            subscription_guard_sha256='f'*64)
    assert tuple(tmp_path.iterdir()) == before


# The pinned v1 and v2 closures intentionally share bare module names. Isolate
# each case from collection imports and earlier v1 cases without relaxing the
# production origin check (including deliberate foreign imports in test bodies).
from tests.test_native_execution_registration_v2 import isolated_modules  # noqa: E402,F401
import pytest as _origin_pytest  # noqa: E402

pytestmark = _origin_pytest.mark.usefixtures("isolated_modules")
