# Sanity check for the #6638 test added on PR 6634 (revised for #6641 and #6642), 2026-12-08.
# The test in tests/test_native_ci_evidence.py must pass on the committed workflow and limits,
# and in each case below it must pass or fail as marked: wrong runner_seconds (14400, the
# pre-6634 value, or 18060); the lanes also in a second job, listed or added through
# matrix.include; the lanes moved to a job of their own (fails at 18000, passes at 20400);
# a timeout-minutes on the case step; a 0 in the expression, with runner_seconds 0 so that
# only the evaluator's refusal can fail it; a capitalised startsWith prefix, which GitHub
# matches. All changes are in memory; no file is changed.
# Usage: run from the checkout under test with PYTHONPATH=<checkout>/src:<checkout>.
# Output: one line per case on stdout; exit 0 only when every case behaves as expected.
import copy
import sys

import yaml

from utils import native_ci_evidence as evidence
import tests.test_native_ci_evidence as module

test = module.test_declared_runner_limit_is_the_job_limit_of_the_lanes_that_run_its_cases
original_limit = evidence.LIMITS['runner_seconds']
original_load = yaml.safe_load
LONG = ('native-public-correction', 'native-public-variant', 'native-public-pending')
CASE_STEP = 'Run the required offline native public case'


def workflow_variant(change):
    def load(text):
        document = original_load(text)
        if isinstance(document, dict) and 'native-public-long' in document.get('jobs', {}):
            document = copy.deepcopy(document)
            change(document['jobs'])
        return document
    return load


def second_job(jobs):
    jobs['native-public-extra'] = copy.deepcopy(jobs['native-public-long'])
    jobs['native-public-extra']['timeout-minutes'] = 340


def second_job_by_include(jobs):
    extra = copy.deepcopy(jobs['native-public-long'])
    extra['strategy']['matrix'] = {'case': ['native-capacity-05'], 'include': [{'case': lane} for lane in LONG]}
    extra['timeout-minutes'] = 340
    jobs['native-public-extra'] = extra


def own_job(jobs):
    shared = jobs['native-public-long']
    own = copy.deepcopy(shared)
    shared['strategy']['matrix']['case'] = [lane for lane in shared['strategy']['matrix']['case'] if lane not in LONG]
    shared['timeout-minutes'] = 60
    own['strategy']['matrix']['case'] = list(LONG)
    own['timeout-minutes'] = 340
    jobs['native-public-own'] = own


def case_step_timeout(jobs):
    steps = [step for step in jobs['native-public-long']['steps'] if step.get('name') == CASE_STEP]
    assert len(steps) == 1, 'case step not found'
    steps[0]['timeout-minutes'] = 200


def capitalised_prefix(jobs):
    jobs['native-public-long']['timeout-minutes'] = "${{ startsWith(matrix.case, 'Native-Public-') && 300 || 60 }}"


def zero_limit(jobs):
    jobs['native-public-long']['timeout-minutes'] = "${{ startsWith(matrix.case, 'native-public-') && 0 || 60 }}"


CASES = (
    ('committed', original_limit, None, True),
    ('runner_seconds=14400', 14400, None, False),
    ('runner_seconds=18060', 18060, None, False),
    ('lanes also listed in a second job', original_limit, second_job, False),
    ('lanes also added to a second job through matrix.include', original_limit, second_job_by_include, False),
    ('lanes moved to their own 340-minute job, runner_seconds=18000', original_limit, own_job, False),
    ('lanes moved to their own 340-minute job, runner_seconds=20400', 20400, own_job, True),
    ('timeout-minutes on the case step', original_limit, case_step_timeout, False),
    ('0 in the expression, runner_seconds=0', 0, zero_limit, False),
    ('capitalised prefix', original_limit, capitalised_prefix, True),
)
ok = True
for name, limit, change, should_pass in CASES:
    evidence.LIMITS['runner_seconds'] = limit
    yaml.safe_load = workflow_variant(change) if change else original_load
    try:
        test()
        passed = True
    except AssertionError:
        passed = False
    finally:
        yaml.safe_load = original_load
        evidence.LIMITS['runner_seconds'] = original_limit
    print(f'{name}: test {"passed" if passed else "failed"} (expected {"pass" if should_pass else "fail"})')
    ok = ok and passed == should_pass
sys.exit(0 if ok else 1)
