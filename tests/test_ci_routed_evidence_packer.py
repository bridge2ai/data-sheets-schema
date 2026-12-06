"""Raw routed CI job evidence for C19. Inputs and outputs are local synthetic API rows."""

from copy import deepcopy
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

from scripts.adhoc import pack_native_ci_routed_v1 as pack
from tests.test_native_execution_ci_v2 import local_ci_git


REPO = "https://github.com/example/project"
HEAD = "a" * 40
RUN = {"id": 55, "run_attempt": 2, "path": ".github/workflows/main.yaml",
       "url": "https://api.github.com/repos/example/project/actions/runs/55",
       "html_url": REPO + "/actions/runs/55",
       "name": "Build and test data_sheets_schema", "head_sha": HEAD, "event": "pull_request"}
STEP = "Inspect the PR diff using the base revision's classifier"


def row(name, number, result="success", run=RUN):
    return {"id": number, "run_id": run["id"], "run_attempt": run["run_attempt"],
            "name": name, "workflow_name": run["name"], "head_sha": HEAD,
            "url": f"https://api.github.com/repos/example/project/actions/jobs/{number}",
            "run_url": f"https://api.github.com/repos/example/project/actions/runs/{run['id']}",
            "html_url": f"{REPO}/actions/runs/{run['id']}/job/{number}",
            "status": "completed", "conclusion": result,
            "runner_id": 10 if result == "success" else None,
            "runner_name": "runner" if result == "success" else None,
            "steps": [{"name": STEP, "status": "completed", "conclusion": "success"},
                      {"name": "Validate prose report", "status": "completed", "conclusion": "skipped"}]
            if result == "success" and name == "Classify pull request" else
            [{"name": "Require every applicable job to pass", "status": "completed", "conclusion": "success"}]
            if result == "success" and name == "test" else []}


def event_count_step(count):
    return {"name": f"Record full CI route for {count} changed files", "status": "completed", "conclusion": "success"}


def project(jobs, event="pull_request", mixed=False):
    run = {**RUN, "event": event}
    return pack.full_run_jobs([(run, jobs)], event, HEAD, REPO,
                              get_change_bounds=lambda: (2, 2) if mixed else (1, 1))[0][1]


def test_routed_full_pr_omits_only_the_auxiliary_row():
    jobs = [row("Classify pull request", 101), row("test", 102)]
    retained = deepcopy(jobs)
    assert project(jobs) == jobs[1:]
    assert jobs == retained


@pytest.mark.parametrize("event,mixed", [("push", False), ("workflow_dispatch", False), ("pull_request", True)])
def test_skipped_unassigned_classifier_is_permitted_for_proven_routes(event, mixed):
    jobs = [row("Classify pull request", 101, "skipped"), row("test", 102)]
    if event == "pull_request":
        jobs[1]["steps"].append(event_count_step(2))
    assert project(jobs, event, mixed) == jobs[1:]


@pytest.mark.parametrize("adjust", [
    {"run_id": 56}, {"run_attempt": 1}, {"head_sha": "b" * 40},
    {"html_url": REPO + "/actions/runs/55/job/999"}, {"status": "queued"},
    {"workflow_name": "companion"}, {"conclusion": "failure"}, {"runner_id": 0},
    {"steps": []}, {"id": 102},
    {"steps": [{"name": STEP, "status": "completed", "conclusion": "success"},
               {"name": "Validate prose report", "status": "completed", "conclusion": "success"}]},
])
def test_mismatched_or_report_only_classifier_refuses(adjust):
    jobs = [{**row("Classify pull request", 101), **adjust}, row("test", 102)]
    with pytest.raises(pack.PackRefusal):
        project(jobs)


@pytest.mark.parametrize("adjust", [{"steps": [{"name": "Start", "status": "completed"}]}, {"runner_id": 1},
                                    {"runner_name": "assigned"}])
def test_skipped_classifier_must_be_unassigned_without_steps(adjust):
    jobs = [{**row("Classify pull request", 101, "skipped"), **adjust}, row("test", 102)]
    with pytest.raises(pack.PackRefusal):
        project(jobs, "push")


def test_missing_duplicate_and_unproven_skip_refuse():
    aux = row("Classify pull request", 101, "skipped")
    green = row("test", 102)
    for jobs in ([green], [aux, green], [aux, {**aux, "id": 103}, green]):
        with pytest.raises(pack.PackRefusal):
            project(jobs)


def test_auxiliary_row_cannot_come_from_a_companion_or_replace_a_full_verdict():
    companion = {**RUN, "path": ".github/workflows/large-files.yaml", "id": 77}
    aux = row("Classify pull request", 101)
    with pytest.raises(pack.PackRefusal):
        pack.full_run_jobs([(RUN, [row("test", 102)]), (companion, [aux])],
                           "pull_request", HEAD, REPO, get_change_bounds=lambda: (1, 1))
    with pytest.raises(pack.PackRefusal):
        project([aux, row("test", 102, "skipped")])


@pytest.mark.parametrize("change", [
    {"url": REPO + "/actions/jobs/101"}, {"run_url": REPO + "/actions/runs/55"},
    {"id": True}, {"run_attempt": True}, {"run_id": True},
])
def test_raw_identity_must_include_exact_api_urls_and_typed_ids(change):
    with pytest.raises(pack.PackRefusal):
        project([{**row(pack.CLASSIFY, 101), **change}, row("test", 102)])


def test_companion_cannot_supply_a_correctly_bound_aggregate():
    companion = {**RUN, "id": 77, "path": pack.LARGE_FILES_WORKFLOW,
                 "url": RUN["url"].replace("55", "77"), "html_url": RUN["html_url"].replace("55", "77")}
    bundles = [(RUN, [row(pack.CLASSIFY, 101)]), (companion, [row("test", 103, run=companion)])]
    with pytest.raises(pack.PackRefusal, match="wrong workflow"):
        pack.full_run_jobs(bundles, "pull_request", HEAD, REPO, get_change_bounds=lambda: (2, 2))


def test_green_aggregate_without_its_verification_step_refuses():
    with pytest.raises(pack.PackRefusal, match="verification step"):
        project([row(pack.CLASSIFY, 101), {**row("test", 102), "steps": []}])


@pytest.mark.parametrize("event", ["push", "workflow_dispatch"])
def test_main_manual_refuse_classifier_that_ran(event):
    with pytest.raises(pack.PackRefusal):
        project([row(pack.CLASSIFY, 101), row("test", 102)], event)


@pytest.mark.parametrize("body,roster,admitted", [
    (b"jobs:\n  # ci-routing-evidence: 1\n  ci-profile:\n", ("test",), True),
    (b"jobs:\n  ci-profile:\n", ("test",), False),
    (b"jobs:\n  # ci-routing-evidence: 2\n  ci-profile:\n", ("test",), False),
    (b"jobs:\n  # ci-routing-evidence: 1\n  ci-profile:\n", (pack.CLASSIFY, "test"), False),
    (b"jobs:\n  # ci-routing-evidence: 1\n  ci-profile:\n  # ci-routing-evidence: 2\n", ("test",), False),
])
def test_versioned_workflow_selects_the_collector(body, roster, admitted):
    import hashlib
    from types import SimpleNamespace
    reg = SimpleNamespace(_ci_git=lambda *_: body, required_checks=lambda _: roster)
    digest = {pack.MAIN_WORKFLOW: hashlib.sha256(body).hexdigest()}
    if admitted:
        pack.verify_routing_version(reg, digest, HEAD, "pull_request")
    else:
        with pytest.raises(pack.PackRefusal):
            pack.verify_routing_version(reg, digest, HEAD, "pull_request")
    with pytest.raises(pack.PackRefusal):
        pack.verify_routing_version(reg, {pack.MAIN_WORKFLOW: "0" * 64}, HEAD, "pull_request")


@pytest.mark.parametrize("changes,mixed", [
    (b"", False), (b"M\0one\0", False), (b"D\0before\0A\0after\0", False),
    (b"A\0one\0A\0two\0", True), (b"M\0one\0T\0two\0", True),
    (b"D\0before\0A\0after\0M\0three\0", True),
])
def test_mixed_pr_proof_compares_unique_merge_base_to_head(changes, mixed):
    from types import SimpleNamespace
    merge, base, fork = "b" * 40, "c" * 40, "d" * 40

    def git(*args):
        if args[0] == "rev-list":
            assert args[-1] == merge
            return f"{merge} {base} {HEAD}\n".encode()
        if args[0] == "merge-base":
            assert args == ("merge-base", "--all", base, HEAD)
            return f"{fork}\n".encode()
        assert args[-3:] == (fork, HEAD, "--")
        return changes

    reg = SimpleNamespace(_ci_git=git)
    assert pack.tested_pr_base(reg, merge, HEAD) == base
    assert (pack.changed_file_bounds(reg, base, HEAD)[0] > 1) is mixed


def project_count(bounds, counts):
    aux, aggregate = row(pack.CLASSIFY, 101, "skipped"), row("test", 102)
    aggregate["steps"].extend(counts)
    return pack.full_run_jobs([(RUN, [aux, aggregate])], "pull_request", HEAD, REPO, get_change_bounds=lambda: bounds)


def test_unrelated_addition_and_deletion_have_two_event_time_changes():
    assert project_count((1, 2), [event_count_step(2)])


def test_true_rename_reported_as_one_change_cannot_skip_classifier():
    with pytest.raises(pack.PackRefusal):
        project_count((1, 2), [event_count_step(1)])


@pytest.mark.parametrize("bounds,steps", [
    ((1, 1), [event_count_step(2)]), ((3, 3), [event_count_step(2)]), ((1, 2), [event_count_step(3)]),
    ((1, 2), []), ((1, 2), [event_count_step(2), event_count_step(2)]), ((1, 2), [event_count_step("02")]),
    ((1, 2), [{**event_count_step(2), "conclusion": "skipped"}]),
])
def test_inconsistent_missing_or_ambiguous_event_count_refuses(bounds, steps):
    with pytest.raises(pack.PackRefusal):
        project_count(bounds, steps)


def test_live_collection_uses_the_attempt_from_each_individual_run(monkeypatch):
    from types import SimpleNamespace
    primary = {**RUN, "run_attempt": 2}
    companion = {**RUN, "id": 77, "run_attempt": 4, "path": pack.LARGE_FILES_WORKFLOW}
    repo = "repos/example/project/actions/runs"
    endpoints = {f"{repo}/55": primary, f"{repo}/77": companion,
                 f"{repo}/55/attempts/2/jobs?per_page=100&page=1": {"total_count": 0, "jobs": []},
                 f"{repo}/77/attempts/4/jobs?per_page=100&page=1": {"total_count": 0, "jobs": []}}
    monkeypatch.setattr(pack, "_gh_api_json", endpoints.pop)
    args = SimpleNamespace(run_id=55, workflow_event=None, companion_run_id=[77])
    reg = SimpleNamespace(_workflow_paths=lambda _: (pack.MAIN_WORKFLOW, pack.LARGE_FILES_WORKFLOW))
    assert pack._collect_runs_and_jobs(args, reg, "example/project", HEAD) == [(primary, []), (companion, [])]
    assert not endpoints


@pytest.mark.parametrize("modifier,diagnostic", [
    ("missing_placeholder", "missing_skipped_placeholders"),
    ("duplicate_placeholder", "duplicated_skipped_placeholders"),
    ("partial_rerun", "missing_required_checks"),
    ("complete", None),
])
def test_pr_evidence_requires_complete_workers_and_exact_skipped_placeholders(modifier, diagnostic):
    from types import SimpleNamespace
    main = {**RUN, "conclusion": "success", "status": "completed"}
    companion = {**main, "id": 77, "path": pack.LARGE_FILES_WORKFLOW}
    reg = SimpleNamespace(required_checks=lambda _: ("test", "worker", "large-files"),
                          _workflow_paths=lambda _: (pack.MAIN_WORKFLOW, pack.LARGE_FILES_WORKFLOW))
    placeholders = [row(name, index, "skipped") for index, name in enumerate(sorted(pack.PR_EVENT_SKIPPED_MAIN_JOBS), 110)]
    jobs = [row("test", 120), row("worker", 121)] + placeholders
    if modifier == "missing_placeholder":
        jobs.pop()
    if modifier == "duplicate_placeholder":
        jobs.append({**placeholders[0], "id": 130})
    if modifier == "partial_rerun":
        jobs.pop(1)
    bundles = [(main, jobs), (companion, [row("large-files", 122, run=companion)])]
    if diagnostic:
        with pytest.raises(pack.PackRefusal) as exc:
            pack._build_and_validate_checks(bundles, reg, "pull_request", HEAD, REPO)
        assert diagnostic in exc.value.details
    else:
        assert list(pack._build_and_validate_checks(bundles, reg, "pull_request", HEAD, REPO)) == ["test", "worker", "large-files"]


@pytest.mark.parametrize("linked,allowed", [
    ([], True), ([42], True), ([40, 42], True), ([41], False),
])
def test_companion_pr_link_matches_reviewed_ref_when_available(linked, allowed):
    runs = [({"id": 55, "pull_requests": [{"number": 42}]}, []),
            ({"id": 77, "pull_requests": [{"number": n} for n in linked]}, [])]
    if allowed:
        pack.verify_run_pr_links(runs, "refs/pull/42/merge", "b" * 40, HEAD)
    else:
        with pytest.raises(pack.PackRefusal, match="pull request"):
            pack.verify_run_pr_links(runs, "refs/pull/42/merge", "b" * 40, HEAD)


@pytest.mark.parametrize("side", ["base", "head"])
def test_linked_pr_revisions_match_both_parents(side):
    base = "b" * 40
    linked = {"number": 42, "base": {"sha": base}, "head": {"sha": HEAD}}
    primary = {"id": 55, "pull_requests": [linked]}
    companion = {"id": 77, "pull_requests": [deepcopy(linked)]}
    bundles = [(primary, []), (companion, [])]
    pack.verify_run_pr_links(bundles, "refs/pull/42/merge", base, HEAD)
    companion["pull_requests"][0][side]["sha"] = "c" * 40
    with pytest.raises(pack.PackRefusal, match="differs from the tested merge"):
        pack.verify_run_pr_links(bundles, "refs/pull/42/merge", base, HEAD)


@pytest.mark.parametrize("extra,valid", [
    ([], True), (["--registration"], True),
    (["--review"], False), (["--launch-word"], False),
    (["--registration", "--review"], False), (["--registration", "--launch-word"], False),
    (["--review", "--launch-word"], False),
    (["--registration", "--review", "--launch-word"], True),
])
def test_current_authorization_option_combinations_are_checked_before_collection(tmp_path, capsys, extra, valid):
    import json
    output = tmp_path / "ci.json"
    output.write_bytes(b"existing evidence")
    args = ["--checkout", str(tmp_path / "absent-checkout"), "--output", str(output), "--overwrite", "--run-id", "55"]
    for flag in extra:
        args.extend([flag, str(tmp_path / (flag[2:] + ".json"))])
    assert pack.main(args) == 2
    result = json.loads(capsys.readouterr().err)
    assert result["status"] == "refused" and not result["wrote_output"]
    assert ("checkout path is unavailable" if valid else "current authorization requires") in result["error"]
    assert output.read_bytes() == b"existing evidence"


def recorded_verdict(ref, sha, name="test"):
    step = {"name": f"Record tested revision {ref} {sha}", "status": "completed", "conclusion": "success"}
    return {"name": name, "status": "completed", "conclusion": "success", "steps": [step]}


def ref_args(**kwargs):
    return SimpleNamespace(**{"workflow_event": None, "workflow_ref": None, "tested_commit": None,
                              "pr_number": None, **kwargs})


def test_workflow_verdicts_record_github_ref_and_sha():
    root = Path(__file__).resolve().parents[1]
    for workflow, name in [(pack.MAIN_WORKFLOW, "test"), (pack.LARGE_FILES_WORKFLOW, "large-files")]:
        job = yaml.safe_load((root / workflow).read_bytes())["jobs"][name]
        steps = [step for step in job["steps"] if step.get("name", "").startswith("Record tested revision ")]
        assert len(steps) == 1
        assert steps[0]["name"] == "Record tested revision ${{ github.ref }} ${{ github.sha }}"
        assert "if" not in steps[0]


def test_run_revision_rejects_another_merge_with_the_same_parents(local_ci_git, monkeypatch):
    from data_sheets_schema import native_execution_registration_v2 as reg

    git, base, head, merge = (local_ci_git[k] for k in ("git", "base", "source", "merge"))
    alternate = git("commit-tree", local_ci_git["tree"], "-p", base, "-p", head, "-m", "Another merge")
    assert alternate != merge
    monkeypatch.setattr(reg.authority, "ROOT", local_ci_git["root"])
    ref = "refs/pull/42/merge"
    archived = {"event": "pull_request", "pull_requests": []}
    main = ({**archived, "path": pack.MAIN_WORKFLOW}, [recorded_verdict(ref, merge)])
    large = ({**archived, "path": pack.LARGE_FILES_WORKFLOW}, [recorded_verdict(ref, merge, "large-files")])
    bundles = [main, large]
    pack.verify_run_pr_links(bundles, ref, base, head)
    assert pack._resolve_event_ref_and_tested_commit(ref_args(), reg, bundles, head) == ("pull_request", ref, merge)
    for wrong in [ref_args(tested_commit=alternate), ref_args(pr_number=43), ref_args(workflow_ref="refs/pull/43/merge")]:
        with pytest.raises(pack.PackRefusal, match="differs from the recorded"):
            pack._resolve_event_ref_and_tested_commit(wrong, reg, bundles, head)
    for other in [recorded_verdict(ref, alternate, "large-files"), recorded_verdict("refs/pull/43/merge", merge, "large-files")]:
        with pytest.raises(pack.PackRefusal, match="disagree about"):
            pack._resolve_event_ref_and_tested_commit(ref_args(), reg, [main, (large[0], [other])], head)


@pytest.mark.parametrize("fault", ["absent", "skipped", "duplicate", "conflicting", "bad_sha", "wrong_job"])
def test_bad_event_revision_step_refuses(fault):
    verdict = recorded_verdict("refs/heads/main", HEAD)
    steps = verdict["steps"]
    if fault == "absent":
        steps.clear()
    elif fault == "skipped":
        steps[0]["conclusion"] = "skipped"
    elif fault in ("duplicate", "conflicting"):
        steps.append({**steps[0], "name": steps[0]["name"] if fault == "duplicate" else "Record tested revision other"})
    elif fault == "bad_sha":
        steps[0]["name"] = "Record tested revision refs/heads/main invalid"
    else:
        verdict["name"] = "unrelated"
    with pytest.raises(pack.PackRefusal):
        pack._recorded_event_identity([({"path": pack.MAIN_WORKFLOW}, [verdict])])


@pytest.mark.parametrize("event,branch", [("push", "main"), ("workflow_dispatch", "review")])
def test_non_pr_assertions_match_recorded_event_and_reported_branch(local_ci_git, monkeypatch, event, branch):
    from data_sheets_schema import native_execution_registration_v2 as reg

    head = local_ci_git["source"]
    monkeypatch.setattr(reg.authority, "ROOT", local_ci_git["root"])
    run = {"path": pack.MAIN_WORKFLOW, "event": event, "head_branch": branch}
    ref = "refs/heads/" + branch
    bundles = [(run, [recorded_verdict(ref, head)])]
    resolve = pack._resolve_event_ref_and_tested_commit
    assert resolve(ref_args(), reg, bundles, head) == (event, ref, head)
    for wrong in [ref_args(pr_number=1), ref_args(workflow_ref="refs/heads/other"), ref_args(tested_commit=HEAD)]:
        with pytest.raises(pack.PackRefusal):
            resolve(wrong, reg, bundles, head)
    run["head_branch"] = "other"
    with pytest.raises(pack.PackRefusal, match="head_branch"):
        resolve(ref_args(workflow_ref=ref), reg, bundles, head)


@pytest.mark.parametrize("flags", [
    ["--run-id", "1", "--companion-run-json", "run"], ["--run-id", "1", "--companion-jobs-json", "jobs"],
    ["--run-id", "1", "--run-json", "run", "--jobs-json", "jobs"],
    ["--run-json", "run", "--jobs-json", "jobs", "--companion-run-id", "2"],
    ["--run-json", "run", "--jobs-json", "jobs", "--companion-jobs-json", "extra"],
    ["--run-id", "1", "--companion-run-id", "1"], ["--run-id", "1", "--companion-run-id", "0"],
    ["--run-id", "0"], ["--run-json", "run"], ["--jobs-json", "jobs"],
])
def test_inconsistent_run_inputs_refuse_before_loading_checkout(tmp_path, monkeypatch, flags):
    monkeypatch.setattr(pack, "_load_checkout_validators", lambda _: pytest.fail("invalid mode reached collection"))
    output = tmp_path / "ci.json"
    assert pack.main(["--checkout", str(tmp_path), "--output", str(output), *flags]) == 2
    assert not output.exists()


ADMISSION_REFUSAL = ("v2 CI evidence must come from a push or workflow_dispatch run; "
                     "pull_request runs omit the native cases")


def test_collect_classified_full_run_with_two_merge_bases(local_ci_git, tmp_path, monkeypatch, capsys):
    from data_sheets_schema import native_execution_registration_v2 as reg, native_launch_review, native_shared_contract

    git, tree, base = (local_ci_git[k] for k in ("git", "tree", "base"))
    left = git("commit-tree", tree, "-p", base, "-m", "Left")
    right = git("commit-tree", tree, "-p", base, "-m", "Right")
    target = git("commit-tree", tree, "-p", left, "-p", right, "-m", "Base merge")
    head = git("commit-tree", tree, "-p", right, "-p", left, "-m", "Head merge")
    merge = git("commit-tree", tree, "-p", target, "-p", head, "-m", "Tested merge")
    assert set(git("merge-base", "--all", target, head).split()) == {left, right}
    git("checkout", "--detach", "-q", head)
    git("config", "--local", "remote.origin.url", REPO)
    root = local_ci_git["root"]
    monkeypatch.setattr(reg.authority, "ROOT", root)
    monkeypatch.setattr(pack, "_load_checkout_validators",
                        lambda _: (root, reg, native_shared_contract, native_launch_review))

    pr_ref = "refs/pull/42/merge"
    main = {**RUN, "head_sha": head, "pull_requests": [], "conclusion": "success", "status": "completed"}
    companion = {**main, "path": pack.LARGE_FILES_WORKFLOW, "id": 77, "name": "Large files",
                 "url": RUN["url"].replace("/55", "/77"), "html_url": RUN["html_url"].replace("/55", "/77")}
    main_jobs = []
    for index, name in enumerate(reg.required_checks("pull_request"), 400):
        if name == "large-files":
            continue
        job = {**row(name, index), "head_sha": head}
        if name == "test":
            job["steps"].extend(recorded_verdict(pr_ref, merge)["steps"])
        main_jobs.append(job)
    for index, name in enumerate(pack.PR_EVENT_SKIPPED_MAIN_JOBS, 200):
        main_jobs.append({**row(name, index, "skipped"), "head_sha": head})
    main_jobs.append({**row(pack.CLASSIFY, 300), "head_sha": head})
    other_jobs = [{**row("large-files", 301, run=companion), "head_sha": head,
                   "steps": recorded_verdict(pr_ref, merge)["steps"]}]

    def save(name, value):
        path = tmp_path / name
        path.write_text(json.dumps(value))
        return str(path)

    def jobs_page(jobs):
        return {"total_count": len(jobs), "jobs": jobs}

    args = ["--checkout", str(root), "--run-json", save("build.json", main),
            "--jobs-json", save("jobs.json", jobs_page(main_jobs)),
            "--companion-run-json", save("large.json", companion),
            "--companion-jobs-json", save("large-jobs.json", jobs_page(other_jobs)),
            "--source-commit", head, "--registration-sha256", "0"*64, "--dependencies-sha256", "1"*64,
            "--attempt-id", "synthetic-routing-test"]
    evidence = tmp_path / "ci.json"
    # Design B (2026-12-06): this PR run routes, matches the PR roster and binds
    # its tested merge, then the packer's own self-check refuses it through
    # _authorizations, because admission no longer accepts pull_request evidence.
    capsys.readouterr()
    assert pack.main([*args, "--output", str(evidence)]) == 2
    assert not evidence.exists()
    assert json.loads(capsys.readouterr().err)["error"] == ADMISSION_REFUSAL
    # With only that admission call bypassed, the routed document is unchanged.
    with monkeypatch.context() as bypass:
        bypass.setattr(reg, "_authorizations", lambda *args, **kwargs: None)
        assert pack.main([*args, "--output", str(evidence)]) == 0
    document = json.loads(evidence.read_bytes())
    assert document["tested_commit"] == merge and document["workflow_ref"] == pr_ref
    assert set(document["checks"]) == set(reg.required_checks("pull_request"))

    main_jobs[-1] = {**row(pack.CLASSIFY, 300, "skipped"), "head_sha": head}
    next(job for job in main_jobs if job["name"] == "test")["steps"].append(event_count_step(2))
    save("jobs.json", jobs_page(main_jobs))
    refused = tmp_path / "refused.json"
    capsys.readouterr()
    assert pack.main([*args, "--output", str(refused)]) == 2
    assert not refused.exists()
    # Routing refuses this run before the self-check reaches admission.
    assert json.loads(capsys.readouterr().err)["error"] == "tested PR does not have one merge base"
