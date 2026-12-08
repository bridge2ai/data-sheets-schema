# Sanity check for the #6638 test added on PR 6634 (revised for #6641), 2026-12-08.
# The test in tests/test_native_ci_evidence.py must pass on the committed workflow and limits,
# and fail when LIMITS['runner_seconds'] disagrees with the workflow (14400, the pre-6634
# value, or 18060), when the lanes run in a second job, when the case step carries its own
# timeout-minutes, or when the limit is 0. A capitalised startsWith prefix must still count
# as a match, as it does on GitHub. All changes are in memory; no file is changed.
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


def workflow_variant(change):
    def load(text):
        document = original_load(text)
        if isinstance(document, dict) and 'jobs' in document and 'native-public-long' in document['jobs']:
            document = copy.deepcopy(document)
            change(document['jobs'])
        return document
    return load


def second_job(jobs):
    jobs['native-public-extra'] = copy.deepcopy(jobs['native-public-long'])
    jobs['native-public-extra']['timeout-minutes'] = 340


def step_timeout(jobs):
    jobs['native-public-long']['steps'][-1]['timeout-minutes'] = 200


def capitalised_prefix(jobs):
    jobs['native-public-long']['timeout-minutes'] = "${{ startsWith(matrix.case, 'Native-Public-') && 300 || 60 }}"


def zero_limit(jobs):
    jobs['native-public-long']['timeout-minutes'] = "${{ startsWith(matrix.case, 'native-public-') && 0 || 60 }}"


CASES = (
    ('committed', original_limit, None, True),
    ('runner_seconds=14400', 14400, None, False),
    ('runner_seconds=18060', 18060, None, False),
    ('lanes also in a second job', original_limit, second_job, False),
    ('step-level timeout-minutes', original_limit, step_timeout, False),
    ('limit 0', original_limit, zero_limit, False),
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
