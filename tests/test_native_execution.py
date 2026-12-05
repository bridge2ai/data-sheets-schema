"""Offline fabricated authority + ordinary Python CLI, never live permission.

The public verifier/consumer are real. Fabricated saved native observations,
review/CI/owner evidence and a patched private auth observation are test data,
not evidence authorizing any real launch. Every generation helper is genuine.
"""
from copy import deepcopy
from dataclasses import replace
import json
import os
from pathlib import Path
import sys

import pytest

from data_sheets_schema import native_attribution_registration as draft
from data_sheets_schema import native_attribution_controller as composition
from data_sheets_schema import native_execution as execute
from data_sheets_schema import native_execution_registration as registration
from data_sheets_schema import native_execution_authority as authority
from tests.test_native_attempt_supervisor import make_case
from tests.test_native_execution_permissions import fabricated_manifest
from tests.test_native_saved_file_unchanged import replace_with_copies


def make_native_case(root, mode='correction', awake=False):
    case=make_case(root)
    spec=replace(case['spec'],reasoning_effort='medium')
    instruction=root/'instruction.md';instruction.write_text(spec.instruction)
    selected=composition.composition(draft._encoded(draft.registration(spec)),instruction)
    composition_path=root/'composition.json';composition_path.write_bytes(draft._encoded(selected))
    fake=root/'python-fake-cli'
    fake.write_bytes(('#!'+sys.executable+'\n').encode()+(
        Path(__file__).parent/'fixtures/native_execution/fake_cli.py').read_bytes())
    fake.chmod(0o700)
    (root/'test-mode.txt').write_text(mode)
    runtime={'route':registration.ROUTE,'executable':{'path':str(fake),
        'sha256':draft._sha(fake.read_bytes()),'version':'SYNTHETIC TEST CLI ONLY','init_version':'synthetic-test-1'},
        'model':'synthetic-test-model','auxiliary_models':[],'effort':spec.reasoning_effort,
        'limits':{'contextWindow':100000,'maxOutputTokens':10000},'limits_basis':'Synthetic software test assertion',
        'provider':spec.provider,'auth':{'loggedIn':True,'authMethod':'claude.ai','apiProvider':'firstParty',
            'subscriptionType':'synthetic-test-subscription','expected_api_key_source':'none'},
        'environment':{'PATH':str(Path(sys.executable).parent)+':/usr/bin:/bin','HOME':str(root),
            'LANG':'en_US.UTF-8','CLAUDE_SECURESTORAGE_CONFIG_DIR':'','CLAUDE_CODE_DISABLE_1M_CONTEXT':'1'},
        # Real offline helpers and captured-source checks can exceed 180s on
        # a contended CI host. This remains a bounded synthetic test choice;
        # production registrations still require their own explicit deadline.
        'deadline_seconds':300,'budget_guard_usd':'1.0',
        'keep_awake':{'policy':'macos_iokit_ims_v1' if awake else 'not_applicable','host_platform':'darwin' if awake else sys.platform,
            'basis':'Ordinary local Python fixture, not a production native or paid generation run'}}
    system=root/'system.txt';system.write_text('Explicitly synthetic software test. No actual native executable or provider.\n')
    controls=composition.load_controls()
    effective=system.read_text()+controls['native_command_policy'].command_guidance(selected['policy'])
    expected=registration.permission_expectation(runtime,selected,spec,effective,root/'native-attempt/cli_config')
    fabricated=fabricated_manifest(expected,root/'fabricated-probe',spec.bundle.read_bytes())
    probe=root/'fabricated-permission.json';probe.write_bytes(draft._encoded(fabricated['manifest']))
    value=registration.registration(composition_path,system,permission_probe_path=probe,
        attempt_id='native-attempt',attempt_directory=root/'native-attempt',evidence_directory=root/'native-evidence',runtime=runtime)
    assert value['argv'].count('--input-format') == 1  # supplied by the frozen permission helper
    raw=draft._encoded(value)
    binding={'registration_sha256':draft._sha(raw),'attempt_id':value['attempt_id'],
        'source_commit':value['dependencies']['base']['source_commit'],
        'dependencies_sha256':draft._sha(draft._encoded(value['dependencies']))}
    review={**binding,'kind':'d4d_native_execution_review','version':1,'reviewer':'synthetic-independent-reviewer',
        'author':'synthetic-author','independent':True,'decision':'approved','reviewed_at':'synthetic-time',
        'evidence':'Invented software test, NOT an actual independent review'}
    ci={**binding,'kind':'d4d_native_execution_ci','version':1,'checks':{name:{
        'head_sha':binding['source_commit'],'status':'completed','conclusion':'success',
        'details_url':'https://github.com/bridge2ai/data-sheets-schema/actions/SYNTHETIC-NOT-A-REAL-RUN'}
        for name in execute.REQUIRED_CHECKS}}
    review_path=root/'fabricated-review.json';review_path.write_bytes(draft._encoded(review))
    ci_path=root/'fabricated-ci.json';ci_path.write_bytes(draft._encoded(ci))
    word={**binding,'kind':'d4d_native_execution_launch_authorization','version':1,
        'owner':'synthetic-test-owner','authorized_at':'synthetic-time','word':'AUTHORIZE_ONE_NATIVE_ATTEMPT',
        'review_sha256':draft._sha(review_path.read_bytes()),'ci_sha256':draft._sha(ci_path.read_bytes()),
        'permission_probe_sha256':value['permission_probe_sha256']}
    launch_path=root/'fabricated-owner.json';launch_path.write_bytes(draft._encoded(word))
    return {**case,'spec':spec,'value':value,'raw':raw,'kwargs':{
        'review_path':review_path,'ci_path':ci_path,'launch_word_path':launch_path}}


def fake_observation(value):
    """The ONLY auth/version test seam; no native subprocess is invoked."""
    runtime=value['runtime']
    return {'checked':True,'passed':True,'observed_at':'EXPLICITLY SYNTHETIC TEST ONLY',
        'binary':registration.executable_identity(runtime['executable']['path']),
        'version':runtime['executable']['version'],
        'auth':{k:runtime['auth'][k] for k in ('loggedIn','authMethod','apiProvider','subscriptionType')},
        'environment_sha256':draft._sha(draft._encoded(value['environment'])),
        'scope':'FABRICATED OFFLINE TEST observation, never real permission/auth/provider evidence.'}


@pytest.fixture
def case(tmp_path,monkeypatch):
    monkeypatch.chdir(authority.ROOT)
    return make_native_case(tmp_path/'native')


@pytest.mark.parametrize('mode',['correction','no_correction'])
def test_actual_closed_consumer_real_helpers_complete(case,monkeypatch,mode):
    (case['root']/'test-mode.txt').write_text(mode)
    monkeypatch.setattr(execute,'_probe_runtime',fake_observation)
    with authority.loaded_dependencies(case['value']['dependencies']) as modules:
        def trap(*a,**k):pytest.fail('historical launcher, auth, or provider factory invoked')
        for name,attrs in [('prepare_direct',['auth_evidence']),('run_direct_canary',['main']),
                           ('run_api_canary',['main']),('budgeted_cborg',['cborg_client'])]:
            for attr in attrs:
                if hasattr(modules[name],attr):monkeypatch.setattr(modules[name],attr,trap)
        result=execute.launch(case['raw'],**case['kwargs'])
    assert result['runtime_gates_passed'],json.dumps(result,indent=2)
    assert result['state']=='completed_pending_independent_review'
    assert set(result['gates'])==set(execute.gates.GATES)
    assert result['gates']['live_attribution']['result']['checks']==(2 if mode=='correction' else 1)
    assert not any(result['gates']['receipts']['floors'].values())
    assert execute.read_final(case['raw'])==result
    assert replace_with_copies(result,case['root'])
    assert execute.read_final(case['raw'])==result
    alias=case['root']/'added-hard-link'
    os.link(case['spec']._agentic_artifact_paths['full'],alias)
    with pytest.raises(ValueError,match='metadata changed'):
        execute.read_final(case['raw'])
    alias.unlink()
    assert result['scientific_acceptance']=='not_assessed'
    with pytest.raises(ValueError,match='new|resume'):
        execute.launch(case['raw'],**case['kwargs'])
    if mode=='no_correction':
        # Every validation gate must consume sealed captured bytes or exact
        # private projections, not silently reread the original input files.
        with authority.loaded_dependencies(case['value']['dependencies']) as modules:
            prepared=execute.gates.capture(case['value'],modules,registration_raw=case['raw'],
                authority_inputs={**{k:str(v) for k,v in case['kwargs'].items()},
                                  'system':case['value']['system_path'],'permission':case['value']['permission_probe']})
            projections=execute.shared.project(prepared,case['root']/'sealed-check-projections')
            cleanup_raw=Path(result['lifecycle_artifacts']['keep-awake.json']['path']).read_bytes()
            original_read=Path.read_bytes
            def trapped(path):
                if str(path.resolve()) in prepared['snapshot'].raw:
                    raise AssertionError('uncaptured original file read during gate validation')
                return original_read(path)
            with monkeypatch.context() as local:
                local.setattr(Path,'read_bytes',trapped)
                checked=execute.gates.check(prepared,projections,{**case['value']['runtime'],
                    'attempt_directory':case['value']['attempt_directory']},modules,
                    exit_code=result['child_exit_code'],shutdown=result['shutdown'],
                    live=result['gates']['live_attribution']['result'],first_stop=None,
                    runtime_authority=result['runtime_observation'],keep_awake=result['keep_awake'],
                    runtime_authority_expected=execute.expected_runtime_observation(case['value']),
                    keep_awake_raw=cleanup_raw)
            assert all(row['checked'] and row['passed'] for row in checked.values()),checked
        generated=Path(result['additional_report']['path'])
        generated.write_bytes(generated.read_bytes()+b'\n')
        with pytest.raises(ValueError,match='replay report'):execute.read_final(case['raw'])


@pytest.mark.parametrize('mode',['protected_correction','contradictory_exit','unknown_usage'])
def test_real_callback_and_usage_failures_stay_failed(case,monkeypatch,mode):
    (case['root']/'test-mode.txt').write_text(mode)
    monkeypatch.setattr(execute,'_probe_runtime',fake_observation)
    result=execute.launch(case['raw'],**case['kwargs'])
    assert result['runtime_gates_passed'] is False
    assert result['state']=='failed'
    assert (case['root']/'native-attempt/transcript.jsonl').is_file()
    assert execute.read_final(case['raw'])==result
    if mode=='unknown_usage':
        assert not result['gates']['accounting']['passed']
        assert result['gates']['terminal']['terminal']['usage']['input_tokens'] is None
    else:assert result['first_stop'] is not None


@pytest.mark.parametrize('missing',['review_path','ci_path','launch_word_path'])
def test_missing_authority_refuses_before_any_reservation(case,monkeypatch,missing):
    case['kwargs'][missing].write_text('{}')
    monkeypatch.setattr(execute,'_probe_runtime',lambda v:pytest.fail('runtime observation called'))
    with pytest.raises(ValueError):execute.launch(case['raw'],**case['kwargs'])
    assert not (case['root']/'native-attempt').exists()


@pytest.mark.parametrize('mutation',['wrong_head','pending','missing_check','independence','owner_word','probe_pin'])
def test_exact_authority_cannot_be_weakened(case,monkeypatch,mutation):
    key='ci_path' if mutation in ('wrong_head','pending','missing_check') else 'review_path' if mutation=='independence' else 'launch_word_path'
    path=case['kwargs'][key];data=draft._json(path.read_bytes())
    if mutation=='wrong_head':data['source_commit']='f'*40
    elif mutation=='pending':data['checks']['test']['status']='pending'
    elif mutation=='missing_check':del data['checks']['test']
    elif mutation=='independence':data['independent']=False
    elif mutation=='owner_word':data['word']='approved in general'
    elif mutation=='probe_pin':data['permission_probe_sha256']='0'*64
    path.write_bytes(draft._encoded(data))
    monkeypatch.setattr(execute,'_probe_runtime',lambda v:pytest.fail('native call before authority'))
    with pytest.raises(ValueError):execute.launch(case['raw'],**case['kwargs'])
    assert not (case['root']/'native-attempt').exists()


@pytest.mark.parametrize('key',['route','model','effort','limits','limits_basis','auth','environment',
                                'deadline_seconds','budget_guard_usd','keep_awake','provider','executable','auxiliary_models'])
def test_missing_runtime_choice_has_no_default(case,key):
    runtime=deepcopy(case['value']['runtime']);del runtime[key]
    with pytest.raises(ValueError):registration.validate_runtime(runtime)


@pytest.mark.parametrize('change',['deadline_bool','context_bool','negative_budget','budget_nan','budget_number',
    'runtime_flag','model_flag','aux_duplicate','unknown_env','relative_path','auth_false','auth_bool_alias',
    'awake_unknown','source_hash','source_symlink','version_blank'])
def test_runtime_contract_rejects_ambiguous_or_unpinned_choices(case,change,tmp_path):
    runtime=deepcopy(case['value']['runtime'])
    if change=='deadline_bool':runtime['deadline_seconds']=True
    elif change=='context_bool':runtime['limits']['contextWindow']=True
    elif change=='negative_budget':runtime['budget_guard_usd']='-1'
    elif change=='budget_nan':runtime['budget_guard_usd']='NaN'
    elif change=='budget_number':runtime['budget_guard_usd']=1
    elif change=='runtime_flag':runtime['argv']=['--dangerously-skip-permissions']
    elif change=='model_flag':runtime['model']='--other-flag'
    elif change=='aux_duplicate':runtime['auxiliary_models']=['same','same']
    elif change=='unknown_env':runtime['environment']['ANTHROPIC_BASE_URL']='http://elsewhere'
    elif change=='relative_path':runtime['environment']['PATH']='relative:/bin'
    elif change=='auth_false':runtime['auth']['loggedIn']=False
    elif change=='auth_bool_alias':runtime['auth']['loggedIn']=1
    elif change=='awake_unknown':runtime['keep_awake']['policy']='best_effort'
    elif change=='source_hash':runtime['executable']['sha256']='a'*64
    elif change=='source_symlink':
        target=tmp_path/'alias';target.symlink_to(runtime['executable']['path']);runtime['executable']['path']=str(target)
    elif change=='version_blank':runtime['executable']['version']=''
    with pytest.raises(ValueError):registration.validate_runtime(runtime)


def test_auth_failure_keeps_one_spent_attempt_and_known_evidence(case,monkeypatch):
    def fail(value):raise RuntimeError('mock auth failed; no native subprocess invoked')
    monkeypatch.setattr(execute,'_probe_runtime',fail)
    result=execute.launch(case['raw'],**case['kwargs'])
    assert not result['runtime_gates_passed'] and result['first_stop']
    assert (case['root']/'native-attempt/started.json').exists()
    assert (case['root']/'native-attempt/runtime-observation.json').exists()
    assert execute.read_final(case['raw'])==result
    with pytest.raises(ValueError,match='new|resume'):execute.launch(case['raw'],**case['kwargs'])


@pytest.mark.parametrize('boundary',['attempt_parent','registration.json','started.json','evidence_parent'])
def test_reservation_failures_never_dispatch_and_never_resume(case,monkeypatch,boundary):
    real_write=execute.durable_new;real_sync=execute._sync_directory
    count=0
    def sync(path):
        nonlocal count
        count+=1
        if boundary=='attempt_parent' and count==1 or boundary=='evidence_parent' and count==2:
            raise OSError('injected parent durability failure')
        return real_sync(path)
    def write(path,raw):
        if Path(path).name==boundary:raise OSError('injected start durability failure')
        return real_write(path,raw)
    monkeypatch.setattr(execute,'_sync_directory',sync)
    monkeypatch.setattr(execute,'durable_new',write)
    monkeypatch.setattr(execute,'_probe_runtime',lambda v:pytest.fail('dispatch admission before durable start'))
    with pytest.raises(OSError,match='durability'):execute.launch(case['raw'],**case['kwargs'])
    assert (case['root']/'native-attempt').exists()
    with pytest.raises(ValueError,match='new|resume'):execute.launch(case['raw'],**case['kwargs'])


def test_actual_historical_launcher_refuses_new_kind_before_native_or_auth(case,tmp_path):
    import subprocess
    directory=tmp_path/'old-guard';directory.mkdir()
    value={**draft._json(case['raw']),'code_commit':case['value']['dependencies']['base']['source_commit']}
    raw=draft._encoded(value);digest=draft._sha(raw)
    (directory/'registration.json').write_bytes(raw)
    (directory/'review.json').write_bytes(draft._encoded({'verdict':'approve','ci_conclusion':'success',
        'registration_sha256':digest,'allowed_jobs':['test_job'],'ci_head':value['code_commit'],
        'ci_run_id':1,'independent_review_sha256':'a'*64}))
    (directory/'word.json').write_bytes(draft._encoded({'registration_sha256':digest,'exact_response':'synthetic only'}))
    before={str(p):p.read_bytes() for p in directory.iterdir()}
    program=r'''
import runpy,sys,subprocess
from pathlib import Path
root,folder=map(Path,sys.argv[1:]);sys.path.insert(0,str(root/'notes/claudecode_direct'))
ns=runpy.run_path(str(root/'notes/claudecode_direct/run_direct_canary.py'));g=ns['main'].__globals__
def trap(*a,**k):raise AssertionError('historical launcher reached native/auth/child path')
g['verify_environment']=lambda:None
for module,name in [(g['preparation'],'auth_evidence'),(g['native'],'execute_child'),
                     (subprocess,'Popen'),(subprocess,'check_output')]:setattr(module,name,trap)
try:ns['main'](['--registration',str(folder/'registration.json'),'--review',str(folder/'review.json'),
               '--job','test_job','--launch-word',str(folder/'word.json')])
except g['BudgetStop'] as exc:assert str(exc)=='not a direct-arm registration',str(exc)
else:raise AssertionError('historical launcher admitted the new kind')
'''
    proc=subprocess.run([sys.executable,'-c',program,str(authority.ROOT),str(directory)],
                        cwd=authority.ROOT,capture_output=True,text=True)
    assert proc.returncode==0,(proc.stdout,proc.stderr)
    assert {str(p):p.read_bytes() for p in directory.iterdir()}==before


def test_api_and_neutral_consumers_keep_explicit_refusals(case):
    from data_sheets_schema import api_runner as api
    from data_sheets_schema import native_attempt_supervisor as neutral
    with pytest.raises(ValueError,match='offline-only'):api.execute(case['spec'],client=object())
    with pytest.raises(ValueError,match='neutral-only'):neutral.verified(case['raw'])


@pytest.mark.parametrize('failure',['acquire','release','none'])
def test_keep_awake_actual_consumer_lifecycle_uses_only_fake_iokit(tmp_path,monkeypatch,failure):
    monkeypatch.chdir(authority.ROOT)
    case=make_native_case(tmp_path/'awake',mode='no_correction',awake=True)
    monkeypatch.setattr(execute,'_platform',lambda:'darwin')
    monkeypatch.setattr(execute,'_probe_runtime',fake_observation)
    events=[]
    class FakeIOKit:
        def create(self,kind):
            events.append(('create',kind))
            if failure=='acquire' and len(events)==2:raise RuntimeError('synthetic acquisition refusal')
            return len(events)
        def release(self,identity):
            # Acquisition failure has no child; successful acquisition must
            # remain held until actual child shutdown and transcript capture.
            if failure!='acquire':
                transcript=case['root']/'native-attempt/transcript.jsonl'
                assert transcript.exists() and '"type": "result"' in transcript.read_text()
                assert (case['root']/'native-evidence/attribution-replay.json').exists()
            events.append(('release',identity))
            return 7 if failure=='release' else 0
    with authority.loaded_dependencies(case['value']['dependencies']) as modules:
        monkeypatch.setattr(modules['run_direct_canary_awake'],'_IOKit',FakeIOKit)
        result=execute.launch(case['raw'],**case['kwargs'])
    assert result['runtime_gates_passed'] is (failure=='none'),json.dumps(result,indent=2)
    assert any(e[0]=='release' for e in events)
    assert result['keep_awake']['releases']
    assert execute.read_final(case['raw'])==result


def test_registration_output_cannot_consume_its_own_future_attempt(case):
    value=case['value']
    with pytest.raises(ValueError,match='reservation'):
        registration.write_registration(case['root']/'native-attempt',composition_path=value['composition'],
            system_path=value['system_path'],permission_probe_path=value['permission_probe'],
            attempt_id=value['attempt_id'],attempt_directory=value['attempt_directory'],
            evidence_directory=value['evidence_directory'],runtime=value['runtime'])
    assert not (case['root']/'native-attempt').exists()


@pytest.mark.parametrize('boundary',['final.json','published.json'])
@pytest.mark.parametrize('origin',['auth','runtime','observation'])
def test_interrupted_publication_never_certifies_or_reuses_spent_attempt(case,monkeypatch,boundary,origin):
    original_error=OSError('synthetic initial '+origin+' failure, no native call')
    secondary_error=OSError('injected publication interruption')
    dispatched=[]
    def observed(value):
        if origin=='auth':raise original_error
        return fake_observation(value)
    def dispatch(*args,**kwargs):
        dispatched.append(True)
        assert origin=='runtime'
        raise original_error
    monkeypatch.setattr(execute,'_probe_runtime',observed)
    real=execute.durable_new
    observation_failed=False
    def interrupted(path,raw):
        nonlocal observation_failed
        if origin=='observation' and Path(path).name=='runtime-observation.json' and not observation_failed:
            observation_failed=True
            raise original_error
        if Path(path).name==boundary:raise secondary_error
        return real(path,raw)
    monkeypatch.setattr(execute,'durable_new',interrupted)
    with authority.loaded_dependencies(case['value']['dependencies']) as modules:
        monkeypatch.setattr(modules['run_native_canary'],'execute_child',dispatch)
        with pytest.raises(OSError) as caught:
            execute.launch(case['raw'],**case['kwargs'])
    assert caught.value is original_error
    assert caught.value.__cause__ is secondary_error
    assert caught.value.__notes__==['native lifecycle or publication failed after the original error: OSError']
    assert dispatched==([True] if origin=='runtime' else [])
    assert (case['root']/'native-attempt/started.json').is_file()
    assert (case['root']/'native-attempt/runtime-observation.json').is_file()
    assert not (case['root']/'native-evidence/published.json').exists()
    assert (case['root']/'native-evidence/final.json').exists() is (boundary=='published.json')
    with pytest.raises((ValueError,OSError)):execute.read_final(case['raw'])
    with pytest.raises(ValueError,match='new|resume'):execute.launch(case['raw'],**case['kwargs'])


@pytest.mark.parametrize('probe_fails,cleanup_write_fails,release_raises,after_link',[
    (False,False,False,False),(True,False,False,False),(True,True,False,False),
    (False,True,True,False),(False,True,False,True),(False,False,False,True)])
def test_observation_persistence_failure_always_releases_acquired_assertions(
        tmp_path,monkeypatch,probe_fails,cleanup_write_fails,release_raises,after_link):
    monkeypatch.chdir(authority.ROOT)
    case=make_native_case(tmp_path/'observation-io',awake=True)
    monkeypatch.setattr(execute,'_platform',lambda:'darwin')
    events=[]
    class FakeIOKit:
        def create(self,kind):
            identity=1+sum(row[0]=='acquire' for row in events)
            events.append(('acquire',identity));return identity
        def release(self,identity):
            events.append(('release',identity))
            if release_raises and identity==3:raise RuntimeError('synthetic release failure')
            return 0
    class LegacyPersistenceError(OSError):
        # Python 3.9/3.10 do not supply BaseException.add_note.
        add_note=None
    observation_error=LegacyPersistenceError('synthetic observation persistence failure')
    auth_error=RuntimeError('synthetic auth failure')
    real_write=execute.durable_new
    from data_sheets_schema import native_attempt_supervisor as durable
    from data_sheets_schema import native_shared_callback_io as callback_io
    # #6237: durable_new is the shared callback-IO writer, which syncs through
    # its own module; inject the after-link failure wherever a sync can run.
    real_syncs={durable:durable._sync_directory,callback_io:callback_io._sync_directory}
    observation_link_failed=False
    def failing_sync(module):
        def sync(path):
            nonlocal observation_link_failed
            target=case['root']/'native-attempt/runtime-observation.json'
            if after_link and target.exists() and not observation_link_failed:
                observation_link_failed=True
                events.append(('observation_link_fsync',));raise observation_error
            return real_syncs[module](path)
        return sync
    for module in real_syncs:monkeypatch.setattr(module,'_sync_directory',failing_sync(module))
    def interrupted(path,raw):
        if Path(path).name=='runtime-observation.json' and not after_link:
            events.append(('observation_write',));raise observation_error
        if cleanup_write_fails and Path(path).name=='keep-awake.json':
            events.append(('cleanup_write',));raise OSError('synthetic cleanup persistence failure')
        return real_write(path,raw)
    def observed(value):
        if probe_fails:raise auth_error
        return fake_observation(value)
    def no_dispatch(*args,**kwargs):pytest.fail('dispatch before durable runtime observation')
    monkeypatch.setattr(execute,'durable_new',interrupted)
    monkeypatch.setattr(execute,'_probe_runtime',observed)
    with authority.loaded_dependencies(case['value']['dependencies']) as modules:
        guard=modules['run_direct_canary_awake'].KeepAwake(api=FakeIOKit())
        monkeypatch.setattr(modules['run_direct_canary_awake'],'KeepAwake',lambda:guard)
        monkeypatch.setattr(modules['run_native_canary'],'execute_child',no_dispatch)
        class LegacySys:
            def __getattr__(self,name):
                if name=='exception':raise AttributeError(name)
                return getattr(sys,name)
        with monkeypatch.context() as legacy:
            # Restrict this module's API surface, not Python 3.13 stdlib sys.
            legacy.setattr(execute,'sys',LegacySys())
            # #6237: a directory-sync failure after the link leaves a readable,
            # single-link observation, so without a cleanup-write failure the
            # stopped attempt is published instead of being lost to a refused
            # read. Every other variant still raises the original error.
            published=after_link and not cleanup_write_fails
            if published:
                final=execute.launch(case['raw'],**case['kwargs'])
            else:
                with pytest.raises(OSError) as caught:
                    execute.launch(case['raw'],**case['kwargs'])
    attempt=case['root']/'native-attempt'
    if published:
        assert final['state']=='failed' and final['runtime_gates_passed'] is False
        assert final['first_stop']=='launch or runtime failed: LegacyPersistenceError'
    else:
        assert caught.value is observation_error
    if after_link:
        assert observation_link_failed
        assert (attempt/'runtime-observation.json').is_file()
        assert (attempt/'runtime-observation.json').stat().st_nlink==1
        assert not list(attempt.glob('.runtime-observation.json.pending-*'))
    if probe_fails:assert caught.value.__context__ is auth_error
    assert [row[1] for row in events if row[0]=='release']==[3,2,1]
    assert guard.active==[] and len(guard.releases)==3
    if release_raises:assert guard.releases[0]['error_type']=='RuntimeError'
    assert (attempt/'registration.json').read_bytes()==case['raw']
    assert (attempt/'started.json').is_file()
    assert not (attempt/'transcript.jsonl').exists()
    assert (case['root']/'native-evidence/final.json').exists() is published
    assert (case['root']/'native-evidence/published.json').exists() is published
    if cleanup_write_fails:
        assert caught.value.__notes__==['keep-awake cleanup evidence failed: OSError']
        assert not (attempt/'keep-awake.json').exists()
    else:
        receipt=draft._json((attempt/'keep-awake.json').read_bytes())
        if after_link:
            assert receipt['passed'] is True and receipt['state']=='released'
        else:
            assert receipt['passed'] is False and receipt['state']=='released_after_failure'
        assert receipt['releases']==guard.releases
    if published:
        assert execute.read_final(case['raw'])==final
    else:
        with pytest.raises((ValueError,OSError)):execute.read_final(case['raw'])
    with pytest.raises(ValueError,match='new|resume'):execute.launch(case['raw'],**case['kwargs'])


@pytest.mark.parametrize('drift',[False,True])
def test_runtime_observation_capture_and_saved_consistency(case,monkeypatch,drift):
    (case['root']/'test-mode.txt').write_text('no_correction')
    monkeypatch.setattr(execute,'_probe_runtime',fake_observation)
    observation_path=case['root']/'native-attempt/runtime-observation.json'
    with authority.loaded_dependencies(case['value']['dependencies']) as modules:
        original=modules['run_native_canary'].execute_child
        def dispatch(*args,**kwargs):
            result=original(*args,**kwargs)
            if drift:
                changed=draft._json(observation_path.read_bytes());changed['passed']=False
                observation_path.write_bytes(draft._encoded(changed))
            return result
        monkeypatch.setattr(modules['run_native_canary'],'execute_child',dispatch)
        result=execute.launch(case['raw'],**case['kwargs'])
    assert result['runtime_gates_passed'] is (not drift)
    gate=result['gates']['runtime_authority']
    assert gate['matches_admitted'] is (not drift)
    assert gate['captured_sha256']==draft._sha(observation_path.read_bytes())
    assert execute.read_final(case['raw'])==result
    if drift:
        assert result['first_stop'].startswith('runtime observation validation failed before publication: ')
        assert result['gates']['first_stop']['passed'] is False
        assert all(row['checked'] and row['passed'] for name,row in result['gates'].items()
                   if name not in ('runtime_authority','first_stop'))
        return
    final_path=case['root']/'native-evidence/final.json'
    marker_path=case['root']/'native-evidence/published.json'
    marker=draft._json(marker_path.read_bytes())
    for mutation in ('top_level','gate','rehashed_captured_file'):
        changed=deepcopy(result)
        if mutation=='top_level':changed['runtime_observation']['passed']=False
        elif mutation=='gate':changed['gates']['runtime_authority']['admitted_observation']['passed']=False
        else:
            observation=draft._json(observation_path.read_bytes());observation['passed']=False
            observation_path.write_bytes(draft._encoded(observation))
            pin=draft._sha(observation_path.read_bytes());path=str(observation_path.resolve())
            changed['captured_files'][path]['sha256']=pin
            info=observation_path.stat()
            changed['captured_metadata'][path].update(size=info.st_size,mtime_ns=info.st_mtime_ns)
            changed['lifecycle_artifacts']['runtime-observation.json']['sha256']=pin
        final_raw=draft._encoded(changed)
        final_path.write_bytes(final_raw)
        marker_path.write_bytes(draft._encoded({**marker,'final_sha256':draft._sha(final_raw)}))
        with pytest.raises(ValueError,match='runtime observation.*disagree'):
            execute.read_final(case['raw'])


@pytest.mark.parametrize('drift',['none','contradiction','whitespace','restore_after_gate'])
def test_cleanup_capture_and_saved_consistency(case,monkeypatch,drift):
    (case['root']/'test-mode.txt').write_text('no_correction')
    monkeypatch.setattr(execute,'_probe_runtime',fake_observation)
    cleanup_path=case['root']/'native-attempt/keep-awake.json'
    real_write=execute.durable_new
    def write(path,raw):
        real_write(path,raw)
        if Path(path)==cleanup_path:
            if drift in ('contradiction','restore_after_gate'):
                changed=draft._json(raw);changed['passed']=False
                cleanup_path.write_bytes(draft._encoded(changed))
            elif drift=='whitespace':cleanup_path.write_bytes(raw+b'\n')
    monkeypatch.setattr(execute,'durable_new',write)
    initial_gates=[]
    real_check=execute.gates.check
    def check(*args,**kwargs):
        result=real_check(*args,**kwargs)
        initial_gates.append(deepcopy(result['keep_awake']))
        if drift=='restore_after_gate':
            assert result['keep_awake']['passed'] is False
            cleanup_path.write_bytes(draft._encoded(kwargs['keep_awake']))
        return result
    monkeypatch.setattr(execute.gates,'check',check)
    result=execute.launch(case['raw'],**case['kwargs'])
    gate=result['gates']['keep_awake']
    assert result['runtime_gates_passed'] is (drift=='none')
    assert gate['matches_observed'] is (drift in ('none','restore_after_gate'))
    assert gate['captured_sha256']==draft._sha(cleanup_path.read_bytes())
    assert result['keep_awake']['state']=='explicitly_not_applicable'
    assert execute.read_final(case['raw'])==result
    if drift!='none':
        prefix='cleanup evidence validation failed before publication: '
        assert result['first_stop'].startswith(prefix)
        observed_failure=draft._json(result['first_stop'][len(prefix):].encode())
        assert observed_failure==initial_gates[0]
        assert observed_failure['passed'] is False
        assert observed_failure['captured_sha256']!=observed_failure['observed_sha256']
        assert result['gates']['first_stop']['passed'] is False
        assert gate['passed'] is (drift=='restore_after_gate')
        assert all(row['checked'] and row['passed'] for name,row in result['gates'].items()
                   if name not in ('keep_awake','first_stop'))
        return
    # Rehashing publication wrappers cannot reconcile contradictory raw,
    # top-level or gate records. These changes make no authenticity claim.
    original_raw=cleanup_path.read_bytes()
    final_path=case['root']/'native-evidence/final.json'
    marker_path=case['root']/'native-evidence/published.json'
    marker=draft._json(marker_path.read_bytes())
    for mutation in ('raw_false','raw_whitespace','top_level','gate_extra','gate_observed','policy'):
        cleanup_path.write_bytes(original_raw)
        changed=deepcopy(result)
        if mutation=='raw_false':
            cleanup=draft._json(original_raw);cleanup['passed']=False
            cleanup['releases']=[{'error_type':'RuntimeError','return_code':None}]
            cleanup_path.write_bytes(draft._encoded(cleanup))
        elif mutation=='raw_whitespace':cleanup_path.write_bytes(original_raw+b'\n')
        elif mutation=='top_level':changed['keep_awake']['passed']=False
        elif mutation=='gate_extra':changed['gates']['keep_awake']['unbound_claim']=True
        elif mutation=='gate_observed':changed['gates']['keep_awake']['observed_cleanup']['passed']=False
        else:changed['gates']['keep_awake']['registered_policy']['basis']='foreign policy'
        changed['lifecycle_artifacts']['keep-awake.json']['sha256']=draft._sha(cleanup_path.read_bytes())
        raw=draft._encoded(changed)
        final_path.write_bytes(raw)
        marker_path.write_bytes(draft._encoded({**marker,'final_sha256':draft._sha(raw)}))
        with pytest.raises(ValueError,match='cleanup.*disagree'):
            execute.read_final(case['raw'])


def test_failed_publication_lifecycle_gates_cannot_skip_canonical_readback(case,monkeypatch):
    def refused(value):raise OSError('synthetic auth failure; no native or provider call')
    monkeypatch.setattr(execute,'_probe_runtime',refused)
    result=execute.launch(case['raw'],**case['kwargs'])
    assert result['state']=='failed' and result['runtime_gates_passed'] is False
    assert execute.read_final(case['raw'])==result
    final_path=case['root']/'native-evidence/final.json'
    marker_path=case['root']/'native-evidence/published.json'
    marker=draft._json(marker_path.read_bytes())
    for gate_name,filename in [('runtime_authority','runtime-observation.json'),('keep_awake','keep-awake.json')]:
        assert result['gates'][gate_name]['basis']
        for mutation in ('no_basis','unchecked','omit_artifact'):
            changed=deepcopy(result)
            if mutation=='no_basis':del changed['gates'][gate_name]['basis']
            else:changed['gates'][gate_name]={'checked':False,'passed':False,'reason':'claimed unavailable'}
            if mutation=='omit_artifact':del changed['lifecycle_artifacts'][filename]
            raw=draft._encoded(changed)
            final_path.write_bytes(raw)
            marker_path.write_bytes(draft._encoded({**marker,'final_sha256':draft._sha(raw)}))
            with pytest.raises(ValueError,match='runtime observation|cleanup'):
                execute.read_final(case['raw'])
        artifact=case['root']/'native-attempt'/filename
        assert str(artifact) not in result['captured_files']  # stopped before the complete native capture
        retained=case['root']/('retained-'+filename)
        artifact.rename(retained)
        try:
            changed=deepcopy(result)
            del changed['lifecycle_artifacts'][filename]
            changed['gates'][gate_name]={'checked':False,'passed':False,'reason':'artifact unavailable'}
            for invalid in (None,'checked','passed','basis'):
                current=deepcopy(changed)
                if invalid=='basis':current['gates'][gate_name]['basis']='claimed captured evidence'
                elif invalid:current['gates'][gate_name][invalid]=True
                raw=draft._encoded(current)
                final_path.write_bytes(raw)
                marker_path.write_bytes(draft._encoded({**marker,'final_sha256':draft._sha(raw)}))
                if invalid is None:assert execute.read_final(case['raw'])==current
                else:
                    with pytest.raises(ValueError,match='runtime observation|cleanup'):
                        execute.read_final(case['raw'])
        finally:
            retained.rename(artifact)
    runtime_path=case['root']/'native-attempt/runtime-observation.json'
    original_runtime_raw=runtime_path.read_bytes()
    selected=execute.expected_runtime_observation(case['value'])
    try:
        for mutation in ('binary_sha','version','auth_method','environment'):
            changed=deepcopy(result)
            observed=fake_observation(case['value'])
            if mutation=='binary_sha':observed['binary']['sha256']='0'*64
            elif mutation=='version':observed['version']='foreign-version'
            elif mutation=='auth_method':observed['auth']['authMethod']='foreign-auth'
            else:observed['environment_sha256']='0'*64
            body=draft._encoded(observed)
            runtime_path.write_bytes(body)
            gate=execute.gates.runtime_observation_result(body,observed,selected)
            assert gate['matches_admitted'] is True and gate['passed'] is False
            gate.update(passed=True,matches_selected_identity=True)
            changed['runtime_observation']=observed
            changed['gates']['runtime_authority']=gate
            changed['lifecycle_artifacts']['runtime-observation.json']['sha256']=draft._sha(body)
            raw=draft._encoded(changed)
            final_path.write_bytes(raw)
            marker_path.write_bytes(draft._encoded({**marker,'final_sha256':draft._sha(raw)}))
            with pytest.raises(ValueError,match='runtime observation.*disagree'):
                execute.read_final(case['raw'])
    finally:
        runtime_path.write_bytes(original_runtime_raw)
    final_path.write_bytes(draft._encoded(result))
    marker_path.write_bytes(draft._encoded(marker))
    assert execute.read_final(case['raw'])==result


# D57: retain externally observed journal heads across fixture resumes.
pytestmark = pytest.mark.usefixtures("journal_launch_monitor")
