"""Offline fabricated authority + ordinary Python CLI, never live permission.

The public verifier/consumer are real. Fabricated saved native observations,
review/CI/owner evidence and a patched private auth observation are test data,
not evidence authorizing any real launch. Every generation helper is genuine.
"""
from copy import deepcopy
from dataclasses import replace
import builtins
import io
from pathlib import Path
import subprocess
import sys

import pytest

from data_sheets_schema import native_attribution_registration as draft
from data_sheets_schema import native_attribution_controller as composition
from data_sheets_schema import native_execution as execute
from data_sheets_schema import native_execution_registration as registration
from data_sheets_schema import native_execution_authority as authority
from tests.test_native_attempt_supervisor import make_case
from tests.test_native_execution_permissions import fabricated_manifest

# Check names of the retired v1 CI evidence fixture; the v1 module no longer carries them.
REQUIRED_CHECKS = tuple(f'Python 3.12 / shard {n}' for n in range(1, 7)) + (
    'Python 3.12 / offline audit and finalization', 'Python 3.12 / offline evaluation', 'test', 'large-files')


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
        for name in REQUIRED_CHECKS}}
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


@pytest.fixture
def no_io(monkeypatch):
    # #6702: a refusal must not run a subprocess or open any file.
    def trap(*a,**k):pytest.fail('a retired command reached a subprocess or a file open')
    # #6723: Path reads reach io.open, so trap that and the pathlib read and write methods too.
    for owner,name in ((subprocess,'run'),(subprocess,'Popen'),(builtins,'open'),(io,'open'),(Path,'open'),
                       (Path,'read_bytes'),(Path,'read_text'),(Path,'write_bytes'),(Path,'write_text')):
        monkeypatch.setattr(owner,name,trap)


def test_v1_launch_is_retired_and_refuses_before_any_effect(case,monkeypatch,no_io):
    # #6615: the owner retired the version 1 launch route on 2026-12-07.
    def forbidden(*a,**k):pytest.fail('retired v1 launch reached a check or an effect')
    monkeypatch.setattr(registration,'verified',forbidden)
    before={str(p) for p in case['root'].rglob('*')}
    with pytest.raises(ValueError) as caught:execute.launch(case['raw'],**case['kwargs'])
    assert str(caught.value)==execute.RETIRED_LAUNCH
    assert {str(p) for p in case['root'].rglob('*')}==before
    assert not (case['root']/'native-attempt').exists() and not (case['root']/'native-evidence').exists()


def test_v1_launch_command_refuses_before_reading_any_file(tmp_path,capsys,no_io):
    argv=['launch']
    for name in ('registration','review','ci','launch-word'):argv+=['--'+name,str(tmp_path/('absent-'+name))]
    assert execute.main(argv)==2
    assert capsys.readouterr().err=='native execution refused: ValueError: '+execute.RETIRED_LAUNCH+'\n'
    assert list(tmp_path.iterdir())==[]


def test_v1_prepare_command_is_retired_and_refuses_before_any_effect(tmp_path,capsys,monkeypatch,no_io):
    # #6618: version 1 preparation is retired with the launch it prepared for.
    def forbidden(*a,**k):pytest.fail('retired v1 prepare reached a check or an effect')
    monkeypatch.setattr(registration,'write_registration',forbidden)
    argv=['prepare']
    for name in ('composition','system','permission-probe','runtime','attempt-id','attempt-directory',
                 'evidence-directory','output'):argv+=['--'+name,str(tmp_path/('absent-'+name))]
    # Old full, bare and out-of-range invocations all get the retirement message (#6648).
    for args in (argv,['prepare'],['prepare','--receipt-origin-version','2']):
        assert execute.main(args)==2
        assert capsys.readouterr().err=='native execution refused: ValueError: '+execute.RETIRED_PREPARE+'\n'
    assert list(tmp_path.iterdir())==[]


@pytest.mark.parametrize('args,message',[
    (['prepare','--help=1'],execute.RETIRED_PREPARE),
    (['--composition','x','prepare'],execute.RETIRED_PREPARE),
    (['--composition','x','launch','--registration','y'],execute.RETIRED_LAUNCH),
    (['--registration','x','read-final'],execute.RETIRED_READ_FINAL),
    (['launch','--help=1'],execute.RETIRED_LAUNCH)])
def test_v1_retired_command_in_any_spelling_gets_its_retirement_message(args,message,capsys,no_io):
    # #6662: a value before the command and `--help=1` are not help requests.
    assert execute.main(args)==2
    assert capsys.readouterr().err=='native execution refused: ValueError: '+message+'\n'


@pytest.mark.parametrize('args,word',[([],'retired'),(['prepare'],'retired (#6618)'),
    (['launch'],'retired (#6615)'),(['read-final'],'retired (#6618)')])
def test_v1_help_flags_print_help_that_says_the_command_is_retired(args,word,capsys):
    for flag in ('-h','--help'):
        with pytest.raises(SystemExit) as caught:execute.main(args+[flag])
        assert caught.value.code==0
        printed=capsys.readouterr()
        assert word in printed.out.replace('\n',' ') and printed.err==''


ALL_THREE=''.join('native execution refused: ValueError: '+m+'\n' for m in
                  (execute.RETIRED_PREPARE,execute.RETIRED_LAUNCH,execute.RETIRED_READ_FINAL))


@pytest.mark.parametrize('args,expected',[
    (['--composition','launch','prepare'],ALL_THREE),
    (['--composition','prepare','prepare'],'native execution refused: ValueError: '+execute.RETIRED_PREPARE+'\n'),
    (['bogus','--x','prepare'],'native execution refused: ValueError: '+execute.RETIRED_PREPARE+'\n'),
    (['--composition','x','prepare','--','-h'],'native execution refused: ValueError: '+execute.RETIRED_PREPARE+'\n'),
    (['prepare','--hel'],'native execution refused: ValueError: '+execute.RETIRED_PREPARE+'\n'),
    ([],ALL_THREE)])
def test_v1_ambiguous_or_non_help_invocations_refuse_with_exit_2(args,expected,capsys,no_io):
    # #6699, #6700: several or no retired names print all three messages; a literal -h after -- is not help.
    assert execute.main(args)==2
    assert capsys.readouterr().err==expected


def test_v1_read_final_is_retired_and_refuses_before_reading(tmp_path,capsys,monkeypatch,no_io):
    # #6618: no saved version 1 result outside software tests was found in the searched roots.
    def forbidden(*a,**k):pytest.fail('retired v1 readback reached a check or a read')
    monkeypatch.setattr(registration,'verified',forbidden)
    with pytest.raises(ValueError) as caught:execute.read_final(b'{}')
    assert str(caught.value)==execute.RETIRED_READ_FINAL
    for args in (['read-final','--registration',str(tmp_path/'absent-registration')],['read-final']):
        assert execute.main(args)==2
        assert capsys.readouterr().err=='native execution refused: ValueError: '+execute.RETIRED_READ_FINAL+'\n'
    assert list(tmp_path.iterdir())==[]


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


def test_registration_output_cannot_consume_its_own_future_attempt(case):
    value=case['value']
    with pytest.raises(ValueError,match='reservation'):
        registration.write_registration(case['root']/'native-attempt',composition_path=value['composition'],
            system_path=value['system_path'],permission_probe_path=value['permission_probe'],
            attempt_id=value['attempt_id'],attempt_directory=value['attempt_directory'],
            evidence_directory=value['evidence_directory'],runtime=value['runtime'])
    assert not (case['root']/'native-attempt').exists()


pytestmark = pytest.mark.usefixtures("journal_launch_monitor")
