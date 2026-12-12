"""Check the full-route ownership audits on the workflow and unsafe mutations (#6596).

Since Design B (2026-12-06) these are the dated 20261206 audit copies, which own
all native lanes (64 since #6615) in the main/manual-only native-public-long matrix; the
20261129 audits stay unchanged as historical records.
"""

from collections import Counter
from types import SimpleNamespace

import pytest
import yaml

from scripts.adhoc import audit_replacement_signal_partition_6454_20261206 as replacement
from scripts.adhoc import audit_stalled_admission_lanes_6458_20261206 as admission
from tests import test_native_execution_ci_v2 as oracle
from utils import pytest_shard as shard


def admission_plan(workflow):
    return admission.workflow_roster(
        workflow, shard.DEDICATED_CASE_LANES, shard.SIGNAL_LANE, shard.SIGNAL_FILE
    )


@pytest.fixture(autouse=True)
def baseline_workflow(monkeypatch):
    """Supply only the historical comparison normally read from origin/main."""
    baseline = oracle._workflow(oracle.WORKFLOW)

    def git_show(command, *, cwd, timeout):
        assert command == ["git", "show", "origin/main:" + oracle.WORKFLOW]
        assert cwd == oracle.ROOT
        return yaml.safe_dump(baseline).encode()

    monkeypatch.setattr(replacement, "subprocess", SimpleNamespace(check_output=git_show))
    return baseline


@pytest.mark.parametrize("same_aggregate", [True, False])
def test_both_audits_accept_full_workflow_and_identify_the_actual_aggregate(baseline_workflow, same_aggregate):
    if not same_aggregate:
        baseline_workflow["jobs"]["test"]["if"] = "always()"
    current = oracle._workflow(oracle.WORKFLOW)
    _, admission_indices = admission_plan(current)
    replacement_plan, proof = replacement.workflow_ownership(shard)
    assert proof["aggregate_unchanged"] is same_aggregate
    assert proof["profile"] == "full"
    for event, count in (("pull_request", 12), ("push", 8), ("workflow_dispatch", 8)):
        assert admission_indices[event] == replacement_plan[event]["indices"] == list(range(1, count + 1))
        assert Counter(proof["check_names"][event]["actual"]) == Counter(proof["check_names"][event]["required"])


@pytest.mark.parametrize("mutation", [
    "disabled_signal", "missing_classifier", "missing_router_dependency", "unconditional_offline_worker",
    "changed_event_identity", "disabled_main_only_worker", "missing_aggregate_dependency",
    "misbound_worker_result", "ignored_main_only_worker", "ignored_common_worker",
    "partial_native_matrix",
])
def test_both_audits_reject_incomplete_full_workflows(monkeypatch, mutation):
    original_reader = oracle._workflow
    workflow = original_reader(oracle.WORKFLOW)
    jobs = workflow["jobs"]
    verify = jobs["test"]["steps"][0]
    if mutation == "disabled_signal":
        signal, = [step for step in jobs["python-tests"]["steps"]
                   if "--ci-lane=" + shard.SIGNAL_LANE in step.get("run", "")]
        signal["if"] = "false"
    elif mutation == "missing_classifier":
        del jobs["ci-profile"]
    elif mutation == "missing_router_dependency":
        del jobs["api-completion"]["needs"]
    elif mutation == "unconditional_offline_worker":
        del jobs["offline-evaluation"]["if"]
    elif mutation == "changed_event_identity":
        verify["env"]["EVENT_NAME"] = "push"
    elif mutation == "disabled_main_only_worker":
        jobs["native-public-long"]["if"] = "false"
    elif mutation == "missing_aggregate_dependency":
        jobs["test"]["needs"].remove("offline-audit")
    elif mutation == "misbound_worker_result":
        verify["env"]["AUDIT_RESULT"] = verify["env"]["API_RESULT"]
    elif mutation == "ignored_main_only_worker":
        verify["run"] = verify["run"].replace('test "$BUILD_RESULT" = skipped', "true")
    elif mutation == "ignored_common_worker":
        verify["run"] = verify["run"].replace('test "$SG2_RESULT" = success', "true")
    elif mutation == "partial_native_matrix":
        jobs["native-public-long"]["strategy"]["matrix"]["case"].remove("native-failure-01")

    monkeypatch.setattr(oracle, "_workflow", lambda path: workflow if path == oracle.WORKFLOW else original_reader(path))
    with pytest.raises(ValueError):
        admission_plan(workflow)
    with pytest.raises((AssertionError, ValueError)):
        replacement.workflow_ownership(shard)
