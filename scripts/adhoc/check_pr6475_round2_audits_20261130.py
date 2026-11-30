"""Issues 6478/6479, PR 6475 round 2 audit proof, 2026-11-30.

Inputs: current committed checkout and --round2-audit-output fresh JSON path.
Output: exclusive JSON receipt proving both actual workflow checks accept the
current workflow and reject an in-memory copy missing the isolated step's if.
Run this one pytest case with the existing process-group-bounded validator.
No suite collection audit, native launch, source mutation or alarm wrapper.
"""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import subprocess

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = '.github/workflows/main.yaml'
STEP = 'Run replacement controls with one ambient OS thread'
CONDITION = '${{ !cancelled() && matrix.shard == 1 }}'
PROTECTED = (
    'src', 'utils', '.github/workflows',
    'tests/test_native_execution_ci_v2.py',
    'tests/test_native_admission_failure.py',
    'tests/test_first_root_scope_replacement.py',
    'scripts/adhoc/replace_first_root_scope_scoring_20261126.py',
    'scripts/adhoc/audit_replacement_signal_partition_6454_20261129.py',
    'scripts/adhoc/audit_stalled_admission_lanes_6458_20261129.py',
    'scripts/adhoc/check_pr6475_round2_audits_20261130.py',
)


def git(*arguments):
    return subprocess.check_output(['git', *arguments], cwd=ROOT, timeout=20)


def protected_hashes():
    paths = git('ls-files', '-z', '--', *PROTECTED).decode().split('\0')
    return {path: hashlib.sha256((ROOT / path).read_bytes()).hexdigest()
            for path in sorted(paths) if path}


def signal_step(workflow):
    candidates = [step for step in workflow['jobs']['python-tests']['steps']
                  if step.get('name') == STEP]
    assert len(candidates) == 1
    return candidates[0]


def pytest_addoption(parser):
    parser.addoption('--round2-audit-output', help='Fresh workflow-audit proof receipt path')


def test_current_and_missing_condition_workflow_audits(monkeypatch, request):
    from scripts.adhoc import audit_replacement_signal_partition_6454_20261129 as replacement
    from scripts.adhoc import audit_stalled_admission_lanes_6458_20261129 as admission
    from tests import test_native_execution_ci_v2 as oracle
    from utils import pytest_shard as shard

    selected = request.config.getoption('--round2-audit-output')
    if not selected:
        raise pytest.UsageError('--round2-audit-output is required for this proof')
    output = Path(selected).absolute()
    output = output.parent.resolve(strict=True) / output.name
    if output.exists() or output.is_symlink():
        raise pytest.UsageError('audit proof receipt must be fresh')
    assert replacement.ROOT == admission.ROOT == oracle.ROOT == ROOT
    assert Path(shard.__file__).resolve() == ROOT / 'utils/pytest_shard.py'
    head = git('rev-parse', 'HEAD').decode().strip()
    baseline = git('rev-parse', 'origin/main').decode().strip()
    before = protected_hashes()
    assert before and all(path in before for path in PROTECTED if Path(path).suffix)
    assert not git('diff', '--name-only', 'HEAD', '--', *PROTECTED), 'protected inputs differ from HEAD'
    current = yaml.load((ROOT / WORKFLOW).read_text(), Loader=yaml.BaseLoader)
    assert signal_step(current)['if'] == CONDITION
    mutant = deepcopy(current)
    removed = signal_step(mutant).pop('if')
    restored = deepcopy(mutant)
    signal_step(restored)['if'] = removed
    assert restored == current and removed == CONDITION
    original_reader = oracle._workflow
    rows = []
    receipt = {'head_before': head, 'origin_main': baseline,
               'scope': 'Actual workflow-check functions; no full-suite collection or admission/signal test execution.',
               'mutation': 'Remove only the isolated signal step if key from an in-memory copy.',
               'input_sha256_before': before, 'results': rows, 'passed': False}
    try:
        checks = (
            ('replacement.workflow_ownership',
             lambda workflow: replacement.workflow_ownership(shard), AssertionError,
             'signal step must run on shard 1 with strict isolation and timeout'),
            ('admission.workflow_roster',
             lambda workflow: admission.workflow_roster(
                 deepcopy(workflow), shard.DEDICATED_CASE_LANES, shard.SIGNAL_LANE, shard.SIGNAL_FILE),
             ValueError, 'isolated signal owner must follow the shard with its guard and step limit'),
        )
        # Positive controls read the real current file through the real oracle.
        for name, invoke, _, _ in checks:
            result = invoke(current)
            rows.append({'function': name, 'workflow': 'current', 'accepted': True,
                         'returned_proof': result})
        # Only the main workflow read is replaced; other workflow readers and
        # native check-roster comparisons remain the original implementations.
        with monkeypatch.context() as patch:
            def mutated_reader(path):
                return deepcopy(mutant) if path == WORKFLOW else original_reader(path)
            patch.setattr(oracle, '_workflow', mutated_reader)
            for name, invoke, error_type, message in checks:
                with pytest.raises(error_type) as raised:
                    invoke(mutant)
                assert str(raised.value) == message
                rows.append({'function': name, 'workflow': 'missing_step_condition',
                             'accepted': False, 'error_type': type(raised.value).__name__,
                             'error': str(raised.value)})
        assert oracle._workflow is original_reader
        receipt['passed'] = True
    finally:
        after = protected_hashes()
        receipt.update(input_sha256_after=after,
                       head_after=git('rev-parse', 'HEAD').decode().strip(),
                       oracle_reader_restored=oracle._workflow is original_reader,
                       protected_inputs_unchanged=after == before)
        receipt['passed'] = (receipt['passed'] and after == before
                             and receipt['head_after'] == head and receipt['oracle_reader_restored'])
        with output.open('x', encoding='utf-8') as stream:
            json.dump(receipt, stream, indent=2, sort_keys=True)
            stream.write('\n')
    assert receipt['passed'], receipt
