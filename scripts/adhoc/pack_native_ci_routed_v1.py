#!/usr/bin/env python3
"""Collect canonical native CI evidence for full runs on routing version 1.

Reads live or saved GitHub Actions run/job responses and a reviewed checkout.
Writes registration-bound CI evidence after its validator accepts the full roster.
The predecessor's SHA-256 is 687afe8ae18df2da9261a495f9bdc72244175af917bec8fafecb4375a6a7d836.
See utils/ci_routed_evidence.md for CLI usage and historical replay.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile


KIND = "d4d_native_execution_ci_v2"
VERSION = 2
HEX64_RE = re.compile(r"[0-9a-f]{64}")
HEX40_OR_64_RE = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
REPO_HTTPS_RE = re.compile(r"https://github\.com/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)")
# Workflow jobs in .github/workflows/main.yaml gated by
# `if: github.event_name != 'pull_request'` appear as completed/skipped entries
# on pull_request runs; no other non-required job names are permitted.
PR_EVENT_SKIPPED_MAIN_JOBS = frozenset((
    "schema-examples",
    "Python 3.12 / native case ${{ matrix.case }}",
))


class PackRefusal(ValueError):
    """Fail-closed refusal raised before any output file is created or modified."""

    def __init__(self, message: str, details: dict | None = None) -> None:
        super().__init__(message)
        self.details = details or {}


def _scrub_at(text: str) -> str:
    return text.replace(chr(64), "(at)")


def _load_checkout_validators(checkout: Path):
    try:
        root = checkout.resolve(strict=True)
    except OSError as exc:
        raise PackRefusal(f"checkout path is unavailable: {checkout}") from exc
    src_dir = root / "src"
    target_mod = src_dir / "data_sheets_schema" / "native_execution_registration_v2.py"
    if not root.is_dir() or not target_mod.is_file():
        raise PackRefusal(
            f"checkout lacks src/data_sheets_schema/native_execution_registration_v2.py: {root}"
        )
    cleaned_sys_path: list[str] = [str(src_dir)]
    for entry in sys.path:
        if not entry:
            continue
        try:
            resolved = Path(entry).resolve()
        except OSError:
            cleaned_sys_path.append(entry)
            continue
        if resolved != src_dir and (resolved / "data_sheets_schema").is_dir():
            continue
        cleaned_sys_path.append(entry)
    sys.path[:] = cleaned_sys_path
    for mod_name in list(sys.modules):
        if mod_name == "data_sheets_schema" or mod_name.startswith("data_sheets_schema."):
            del sys.modules[mod_name]

    from data_sheets_schema import native_execution_registration_v2 as reg
    from data_sheets_schema import native_launch_review as launch_review
    from data_sheets_schema import native_shared_contract as contract

    loaded_file = Path(reg.__file__).resolve(strict=True)
    if loaded_file != target_mod.resolve(strict=True):
        raise PackRefusal(
            f"validator module loaded from unexpected path: {loaded_file} != {target_mod}"
        )
    reg.authority.ROOT = root
    return root, reg, contract, launch_review


def _resolve_bindings(args, reg, contract, launch_review) -> tuple[dict, bytes | None, dict | None, str]:
    reg_raw: bytes | None = None
    reg_value: dict | None = None
    from_reg: dict | None = None

    if args.registration is not None:
        try:
            reg_path = args.registration.resolve(strict=True)
            captured = reg._read(reg_path, "registration")
            reg_raw = captured.raw
            reg_value = launch_review.registration_fields(reg_raw)
            from_reg = {
                "registration_sha256": contract.sha(reg_raw),
                "attempt_id": reg_value["attempt_id"],
                "source_commit": reg_value["dependencies"]["base"]["source_commit"],
                "dependencies_sha256": contract.sha(contract.canonical(reg_value["dependencies"])),
            }
        except (OSError, KeyError, TypeError, ValueError) as exc:
            raise PackRefusal(f"invalid --registration file: {exc}") from exc

    cli_map = {
        "registration_sha256": args.registration_sha256,
        "attempt_id": args.attempt_id,
        "source_commit": args.source_commit,
        "dependencies_sha256": args.dependencies_sha256,
    }
    cli_supplied = {k: v for k, v in cli_map.items() if v is not None}

    if from_reg is None:
        missing = [k for k, v in cli_map.items() if v is None]
        if missing:
            flags = [f"--{k.replace('_', '-')}" for k in missing]
            raise PackRefusal(
                "missing required binding inputs (supply --registration or all four explicit CLI flags): "
                + ", ".join(flags),
                {"missing_binding_keys": missing},
            )
        binding = dict(cli_map)
        source_label = "cli"
    else:
        mismatches = {}
        for key, cli_val in cli_supplied.items():
            if cli_val != from_reg[key]:
                mismatches[key] = {"cli": cli_val, "registration": from_reg[key]}
        if mismatches:
            raise PackRefusal(
                "explicit CLI binding input differs from --registration bytes",
                {"binding_mismatches": mismatches},
            )
        binding = dict(from_reg)
        source_label = "registration+cli_verified" if cli_supplied else "registration"

    for hex_key in ("registration_sha256", "dependencies_sha256"):
        val = binding[hex_key]
        if type(val) is not str or HEX64_RE.fullmatch(val) is None:
            raise PackRefusal(f"{hex_key} must be a 64-character lowercase hex sha256")
    try:
        reg._text(binding["attempt_id"], "attempt_id")
        reg._ci_commit(binding["source_commit"], "CI source commit")
    except ValueError as exc:
        raise PackRefusal(str(exc)) from exc
    if chr(64) in binding["attempt_id"]:
        raise PackRefusal("attempt_id must not contain an at-sign character")

    return binding, reg_raw, reg_value, source_label


def _gh_api_json(endpoint: str):
    env = {k: v for k, v in os.environ.items() if k != "GH_PAGER"}
    env["GH_PAGER"] = "cat"
    try:
        proc = subprocess.run(
            ["gh", "api", "-X", "GET", endpoint],
            env=env,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise PackRefusal(f"read-only gh api request failed for {endpoint}: {exc}") from exc
    if proc.returncode != 0:
        stderr = _scrub_at(proc.stderr.strip() or proc.stdout.strip())
        raise PackRefusal(
            f"read-only gh api GET {endpoint} exited {proc.returncode}: {stderr}"
        )
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise PackRefusal(f"invalid JSON from gh api GET {endpoint}: {exc}") from exc


def _fetch_paginated_jobs_live(owner_repo: str, run: dict) -> list[dict]:
    run_id, attempt = run["id"], run.get("run_attempt")
    if not _positive_id(attempt):
        raise PackRefusal(f"run {run_id} lacks a positive attempt number")
    accumulated: list[dict] = []
    expected_total: int | None = None
    page = 1
    while True:
        endpoint = f"repos/{owner_repo}/actions/runs/{run_id}/attempts/{attempt}/jobs?per_page=100&page={page}"
        payload = _gh_api_json(endpoint)
        if (
            type(payload) is not dict
            or type(payload.get("total_count")) is not int
            or payload["total_count"] < 0
            or type(payload.get("jobs")) is not list
        ):
            raise PackRefusal(
                f"unexpected /jobs response structure for run {run_id} page {page}"
            )
        if expected_total is None:
            expected_total = payload["total_count"]
        elif payload["total_count"] != expected_total:
            raise PackRefusal(
                f"run {run_id} job total_count changed mid-pagination "
                f"({expected_total} -> {payload['total_count']}); retry after run settles"
            )
        batch = payload["jobs"]
        if not batch:
            break
        accumulated.extend(batch)
        if len(batch) < 100 and len(accumulated) == expected_total:
            break
        page += 1
        if page > 200:
            raise PackRefusal(f"run {run_id} exceeded 200 job pages")
    if expected_total is None or len(accumulated) != expected_total:
        raise PackRefusal(
            f"run {run_id} paginated jobs count ({len(accumulated)}) != total_count ({expected_total})"
        )
    return accumulated


def _parse_saved_jobs_json(path: Path, label: str) -> list[dict]:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise PackRefusal(f"failed to read {label} {path}: {exc}") from exc
    pages = raw if type(raw) is list else [raw]
    if not pages:
        raise PackRefusal(f"{label} {path} contains zero job pages")
    accumulated: list[dict] = []
    expected_total: int | None = None
    for idx, page in enumerate(pages, start=1):
        if (
            type(page) is not dict
            or type(page.get("total_count")) is not int
            or page["total_count"] < 0
            or type(page.get("jobs")) is not list
        ):
            raise PackRefusal(f"{label} {path} page {idx} lacks integer total_count and jobs list")
        if expected_total is None:
            expected_total = page["total_count"]
        elif page["total_count"] != expected_total:
            raise PackRefusal(
                f"{label} {path} has inconsistent total_count across pages "
                f"({expected_total} vs {page['total_count']})"
            )
        accumulated.extend(page["jobs"])
    if expected_total is None or len(accumulated) != expected_total:
        raise PackRefusal(
            f"{label} {path} has incomplete pagination: {len(accumulated)} jobs != total_count {expected_total}"
        )
    return accumulated


def _discover_companion_runs_live(
    owner_repo: str, source_commit: str, workflow_event: str, missing_workflows: set[str]
) -> list[int]:
    accumulated: list[dict] = []
    expected_total: int | None = None
    page = 1
    while True:
        endpoint = (
            f"repos/{owner_repo}/actions/runs"
            f"?head_sha={source_commit}&event={workflow_event}&per_page=100&page={page}"
        )
        payload = _gh_api_json(endpoint)
        if (
            type(payload) is not dict
            or type(payload.get("total_count")) is not int
            or type(payload.get("workflow_runs")) is not list
        ):
            raise PackRefusal("unexpected /actions/runs listing structure")
        if expected_total is None:
            expected_total = payload["total_count"]
        batch = payload["workflow_runs"]
        if not batch:
            break
        accumulated.extend(batch)
        if len(batch) < 100 and len(accumulated) >= expected_total:
            break
        page += 1
        if page > 50:
            raise PackRefusal("exceeded 50 pages listing companion workflow runs")
    companion_ids: list[int] = []
    for wf_path in sorted(missing_workflows):
        matches = [
            r for r in accumulated
            if type(r) is dict
            and r.get("path") == wf_path
            and r.get("event") == workflow_event
            and r.get("head_sha") == source_commit
            and type(r.get("id")) is int
        ]
        if len(matches) != 1:
            found_ids = [r.get("id") for r in matches]
            raise PackRefusal(
                f"expected unique companion run for {wf_path} on ({workflow_event}, {source_commit}), "
                f"found {len(matches)} runs {found_ids}; disambiguate with --companion-run-id",
                {"workflow_path": wf_path, "matching_run_ids": found_ids},
            )
        companion_ids.append(matches[0]["id"])
    return companion_ids


def _collect_runs_and_jobs(args, reg, owner_repo: str, source_commit: str):
    bundles: list[tuple[dict, list[dict]]] = []
    if args.run_id is not None:
        if args.run_id <= 0:
            raise PackRefusal("--run-id must be a positive integer")
        primary_run = _gh_api_json(f"repos/{owner_repo}/actions/runs/{args.run_id}")
        if type(primary_run) is not dict or primary_run.get("id") != args.run_id:
            raise PackRefusal(f"unexpected workflow run payload for run {args.run_id}")
        primary_jobs = _fetch_paginated_jobs_live(owner_repo, primary_run)
        bundles.append((primary_run, primary_jobs))

        event = args.workflow_event or primary_run.get("event")
        try:
            expected_workflows = set(reg._workflow_paths(event))
        except ValueError as exc:
            raise PackRefusal(str(exc)) from exc
        primary_path = primary_run.get("path")
        if primary_path not in expected_workflows:
            raise PackRefusal(
                f"run {args.run_id} workflow path {primary_path!r} is not in {sorted(expected_workflows)}"
            )
        missing_workflows = expected_workflows - {primary_path}
        companion_ids = list(args.companion_run_id or [])
        if missing_workflows and not companion_ids:
            companion_ids = _discover_companion_runs_live(
                owner_repo, source_commit, event, missing_workflows
            )
        for cid in companion_ids:
            if cid <= 0:
                raise PackRefusal("--companion-run-id must be a positive integer")
            c_run = _gh_api_json(f"repos/{owner_repo}/actions/runs/{cid}")
            if type(c_run) is not dict or c_run.get("id") != cid:
                raise PackRefusal(f"unexpected workflow run payload for companion run {cid}")
            c_jobs = _fetch_paginated_jobs_live(owner_repo, c_run)
            bundles.append((c_run, c_jobs))
    else:
        if args.run_json is None or args.jobs_json is None:
            raise PackRefusal("supply either --run-id <INT> or both --run-json and --jobs-json")
        try:
            primary_run = json.loads(args.run_json.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise PackRefusal(f"failed to read --run-json {args.run_json}: {exc}") from exc
        if type(primary_run) is not dict or type(primary_run.get("id")) is not int:
            raise PackRefusal(f"--run-json {args.run_json} is not a GitHub workflow run object")
        primary_jobs = _parse_saved_jobs_json(args.jobs_json, "--jobs-json")
        bundles.append((primary_run, primary_jobs))

        c_run_paths = list(args.companion_run_json or [])
        c_job_paths = list(args.companion_jobs_json or [])
        if len(c_run_paths) != len(c_job_paths):
            raise PackRefusal(
                "--companion-run-json and --companion-jobs-json must be given the same number of times"
            )
        for r_path, j_path in zip(c_run_paths, c_job_paths):
            try:
                c_run = json.loads(r_path.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise PackRefusal(f"failed to read --companion-run-json {r_path}: {exc}") from exc
            if type(c_run) is not dict or type(c_run.get("id")) is not int:
                raise PackRefusal(f"--companion-run-json {r_path} is not a GitHub workflow run object")
            c_jobs = _parse_saved_jobs_json(j_path, "--companion-jobs-json")
            bundles.append((c_run, c_jobs))

    return bundles


def _resolve_event_ref_and_tested_commit(args, reg, primary_run: dict, source_commit: str):
    run_event = primary_run.get("event")
    if args.workflow_event is not None and run_event != args.workflow_event:
        raise PackRefusal(
            f"run event {run_event!r} differs from --workflow-event {args.workflow_event!r}"
        )
    workflow_event = args.workflow_event if args.workflow_event is not None else run_event
    try:
        reg.required_checks(workflow_event)
    except ValueError as exc:
        raise PackRefusal(str(exc)) from exc

    if workflow_event == "push":
        head_branch = primary_run.get("head_branch")
        default_ref = f"refs/heads/{head_branch}" if type(head_branch) is str and head_branch else "refs/heads/main"
        workflow_ref = args.workflow_ref if args.workflow_ref is not None else default_ref
        tested_commit = args.tested_commit if args.tested_commit is not None else source_commit
    elif workflow_event == "workflow_dispatch":
        head_branch = primary_run.get("head_branch")
        if args.workflow_ref is not None:
            workflow_ref = args.workflow_ref
            if type(head_branch) is str and head_branch and workflow_ref != f"refs/heads/{head_branch}":
                raise PackRefusal(
                    f"--workflow-ref {workflow_ref!r} differs from run head_branch 'refs/heads/{head_branch}'"
                )
        else:
            if type(head_branch) is not str or not head_branch:
                raise PackRefusal("workflow_dispatch run lacks head_branch; supply --workflow-ref")
            workflow_ref = f"refs/heads/{head_branch}"
        tested_commit = args.tested_commit if args.tested_commit is not None else source_commit
    else:
        pr_numbers = [
            pr.get("number")
            for pr in (primary_run.get("pull_requests") or [])
            if type(pr) is dict and type(pr.get("number")) is int and pr["number"] > 0
        ]
        if args.pr_number is not None:
            if args.pr_number <= 0:
                raise PackRefusal("--pr-number must be a positive integer")
            derived_pr_ref = f"refs/pull/{args.pr_number}/merge"
            if pr_numbers and args.pr_number not in pr_numbers:
                raise PackRefusal(
                    f"--pr-number {args.pr_number} differs from run pull_requests {pr_numbers}"
                )
        elif len(set(pr_numbers)) == 1:
            derived_pr_ref = f"refs/pull/{pr_numbers[0]}/merge"
        else:
            derived_pr_ref = None

        if args.workflow_ref is not None:
            workflow_ref = args.workflow_ref
            if derived_pr_ref is not None and workflow_ref != derived_pr_ref:
                raise PackRefusal(
                    f"--workflow-ref {workflow_ref!r} differs from PR ref {derived_pr_ref!r}"
                )
        elif derived_pr_ref is not None:
            workflow_ref = derived_pr_ref
        else:
            raise PackRefusal(
                "pull_request run payload has empty pull_requests[]; supply --workflow-ref "
                "refs/pull/<N>/merge (or --pr-number <N>)"
            )

        if args.tested_commit is not None:
            tested_commit = args.tested_commit
        else:
            local_ref_raw = reg._ci_git(
                "rev-parse", "--verify", workflow_ref + "^{commit}", absent=True
            )
            if local_ref_raw is None:
                raise PackRefusal(
                    f"pull_request CI requires --tested-commit <40-hex PR merge commit SHA> "
                    f"(local ref {workflow_ref!r} is not present in checkout)"
                )
            tested_commit = local_ref_raw.decode("ascii").strip()

    try:
        reg._ci_tested_commit(source_commit, tested_commit, workflow_event, workflow_ref)
    except ValueError as exc:
        raise PackRefusal(f"_ci_tested_commit refused: {exc}") from exc

    return workflow_event, workflow_ref, tested_commit


MAIN_WORKFLOW = ".github/workflows/main.yaml"
LARGE_FILES_WORKFLOW = ".github/workflows/large-files.yaml"
CLASSIFY = "Classify pull request"
INSPECT_STEP = "Inspect the PR diff using the base revision's classifier"
REPORT_STEP = "Validate prose report"


def verify_run_pr_links(bundles, workflow_ref, base, head):
    """Check each run's reported PR number and revisions against the tested merge."""
    pr_number = int(workflow_ref.split("/")[2])
    for run, _ in bundles:
        linked = run.get("pull_requests")
        if not isinstance(linked, list) or any(
            not isinstance(pr, dict) or not _positive_id(pr.get("number")) for pr in linked
        ):
            raise PackRefusal("invalid pull request associations in the workflow run")
        # GitHub can return an empty list for an archived or closed PR.
        # The explicit merge ref and tested commit still bind that replay.
        matches = [pr for pr in linked if pr["number"] == pr_number]
        if linked and len(matches) != 1:
            raise PackRefusal("workflow run is associated with a different pull request")
        for pr in matches:
            for side, revision in (("base", base), ("head", head)):
                if side in pr and (not isinstance(pr[side], dict) or pr[side].get("sha") != revision):
                    raise PackRefusal(f"workflow run pull request {side} differs from the tested merge")


def verify_routing_version(reg, workflow_sha256, tested_commit, event):
    """Select the raw collector from workflow bytes bound by the checkout validator."""
    workflow = reg._ci_git("show", f"{tested_commit}:{MAIN_WORKFLOW}")
    marker = b"  # ci-routing-evidence: 1\n  ci-profile:\n"
    versions = [line.strip() for line in workflow.splitlines() if b"# ci-routing-evidence:" in line]
    if (versions != [b"# ci-routing-evidence: 1"] or workflow.count(marker) != 1
            or workflow_sha256.get(MAIN_WORKFLOW) != hashlib.sha256(workflow).hexdigest()
            or CLASSIFY in reg.required_checks(event)):
        raise PackRefusal("unsupported workflow routing version or incompatible registration roster")


def tested_pr_base(reg, tested_commit, head):
    parents = reg._ci_git("rev-list", "--parents", "-n", "1", tested_commit).decode("ascii").split()
    if len(parents) != 3 or parents[0] != tested_commit or parents[2] != head:
        raise PackRefusal("cannot identify the two parents of the tested PR merge")
    return parents[1]


def changed_file_bounds(reg, base, head):
    """Bound the event count from the tested PR's diff without assuming GitHub rename rules."""
    bases = reg._ci_git("merge-base", "--all", base, head).decode("ascii").split()
    if len(bases) != 1:
        raise PackRefusal("tested PR does not have one merge base")
    changes = reg._ci_git("diff", "--no-renames", "--no-ext-diff", "--ignore-submodules=none",
                          "--name-status", "-z", bases[0], head, "--")
    if not changes:
        return (0, 0)
    parts = changes.split(b"\0")
    if parts.pop() or len(parts) % 2 or not all(parts[1::2]):
        raise PackRefusal("cannot parse the tested PR's changed paths")
    statuses = parts[::2]
    if any(status not in {b"A", b"D", b"M", b"T"} for status in statuses):
        raise PackRefusal("unexpected change in the tested PR's diff")
    # GitHub can count one addition and one deletion as a single rename.
    adds, deletes = statuses.count(b"A"), statuses.count(b"D")
    return len(statuses) - min(adds, deletes), len(statuses)


def _positive_id(value):
    return type(value) is int and value > 0


def _verify_raw_identity(run, job, head, repo, seen):
    rid, jid, attempt = run.get("id"), job.get("id"), run.get("run_attempt")
    api = repo.replace("https://github.com/", "https://api.github.com/repos/", 1)
    if (not _positive_id(rid) or not _positive_id(jid) or jid in seen
            or not _positive_id(attempt) or type(job.get("run_attempt")) is not int
            or type(job.get("run_id")) is not int or job["run_id"] != rid
            or job["run_attempt"] != attempt or job.get("head_sha") != head
            or job.get("html_url") != f"{repo}/actions/runs/{rid}/job/{jid}"
            or job.get("url") != f"{api}/actions/jobs/{jid}"
            or run.get("url") != f"{api}/actions/runs/{rid}"
            or run.get("html_url") != f"{repo}/actions/runs/{rid}"
            or job.get("run_url") != run["url"]
            or not isinstance(run.get("name"), str) or not run["name"]
            or job.get("workflow_name") != run["name"]):
        raise PackRefusal(f"job identity or attempt mismatch in run {rid}")
    seen.add(jid)


def _step_completed(job, name, conclusion):
    steps = job.get("steps")
    if type(steps) is not list:
        return False
    matching = [step for step in steps if type(step) is dict and step.get("name") == name]
    return (len(matching) == 1 and matching[0].get("status") == "completed"
            and matching[0].get("conclusion") == conclusion)


def _verify_classifier(job, aggregate, event, bounds):
    if job.get("status") != "completed":
        raise PackRefusal("routing classifier is incomplete")
    result = job.get("conclusion")
    if result == "skipped":
        runner = job.get("runner_id")
        if (not {"runner_id", "runner_name", "steps"} <= job.keys()
                or not (runner is None or type(runner) is int and runner == 0)
                or job["runner_name"] not in (None, "") or job["steps"] != []):
            raise PackRefusal("classifier skip lacks proof of an unassigned full route")
        if event == "pull_request":
            names = [step.get("name") for step in aggregate["steps"]
                     if type(step) is dict and isinstance(step.get("name"), str)
                     and step["name"].startswith("Record full CI route for ")]
            match = re.fullmatch(r"Record full CI route for ([1-9][0-9]{0,18}) changed files", names[0]) if len(names) == 1 else None
            if not match or not _step_completed(aggregate, names[0], "success"):
                raise PackRefusal("aggregate lacks a unique successful event count for the classifier skip")
            count = int(match[1])
            if bounds is None or count <= 1 or not bounds[0] <= count <= bounds[1]:
                raise PackRefusal("aggregate event count does not prove a multi-file tested PR diff")
        return
    if (event != "pull_request" or result != "success" or not _positive_id(job.get("runner_id"))
            or not isinstance(job.get("runner_name"), str) or not job["runner_name"]
            or type(job.get("steps")) is not list):
        raise PackRefusal("full PR classifier did not finish on an assigned runner")
    for name, conclusion in ((INSPECT_STEP, "success"), (REPORT_STEP, "skipped")):
        if not _step_completed(job, name, conclusion):
            raise PackRefusal("classifier steps do not demonstrate the full PR route")


def full_run_jobs(bundles, event, head, repo, *, change_bounds):
    """Verify workflow ownership and consume exactly one auxiliary classifier row."""
    filtered = []
    seen_ids = set()
    classifier = None
    aggregate = None
    for run, jobs in bundles:
        main = run.get("path") == MAIN_WORKFLOW
        if not main and run.get("path") != LARGE_FILES_WORKFLOW:
            raise PackRefusal("unexpected workflow path in routed evidence")
        retained = []
        for job in jobs:
            if not isinstance(job, dict) or not isinstance(job.get("name"), str):
                raise PackRefusal("malformed raw job entry")
            _verify_raw_identity(run, job, head, repo, seen_ids)
            name = job["name"]
            expected_workflow = LARGE_FILES_WORKFLOW if name == "large-files" else MAIN_WORKFLOW
            if run["path"] != expected_workflow:
                raise PackRefusal(f"job belongs to the wrong workflow: {name}")
            if name == CLASSIFY:
                if classifier is not None:
                    raise PackRefusal("duplicate routing classifier")
                classifier = job
            else:
                if name == "test":
                    if (job.get("status") != "completed" or job.get("conclusion") != "success"
                            or not _step_completed(job, "Require every applicable job to pass", "success")):
                        raise PackRefusal("full aggregate did not run its successful verification step")
                    if aggregate is not None:
                        raise PackRefusal("duplicate full aggregate")
                    aggregate = job
                retained.append(job)
        filtered.append((run, retained))
    if classifier is None or aggregate is None:
        raise PackRefusal("expected one routing classifier and one successful test aggregate")
    _verify_classifier(classifier, aggregate, event, change_bounds)
    return filtered


def _build_and_validate_checks(
    bundles: list[tuple[dict, list[dict]]],
    reg,
    workflow_event: str,
    source_commit: str,
    repo_url: str,
) -> dict[str, dict]:
    expected_roster = reg.required_checks(workflow_event)
    expected_set = set(expected_roster)
    expected_workflows = set(reg._workflow_paths(workflow_event))
    action_url_re = re.compile(
        re.escape(repo_url) + r"/actions/runs/[1-9][0-9]*(?:/job/[1-9][0-9]*)?"
    )

    seen_workflow_paths: set[str] = set()
    seen_run_ids: set[int] = set()
    incomplete_runs: list[dict] = []
    bad_run_events: list[dict] = []
    bad_run_shas: list[dict] = []
    bad_run_paths: list[dict] = []

    for run_obj, _ in bundles:
        rid = run_obj.get("id")
        if type(rid) is not int or rid in seen_run_ids:
            raise PackRefusal(f"duplicate or invalid workflow run id: {rid!r}")
        seen_run_ids.add(rid)
        if run_obj.get("event") != workflow_event:
            bad_run_events.append({"run_id": rid, "event": run_obj.get("event")})
        if run_obj.get("head_sha") != source_commit:
            bad_run_shas.append({"run_id": rid, "head_sha": run_obj.get("head_sha")})
        wf_path = run_obj.get("path")
        if wf_path not in expected_workflows or wf_path in seen_workflow_paths:
            bad_run_paths.append({"run_id": rid, "path": wf_path})
        else:
            seen_workflow_paths.add(wf_path)
        if run_obj.get("status") != "completed" or run_obj.get("conclusion") != "success":
            incomplete_runs.append({
                "run_id": rid,
                "path": wf_path,
                "status": run_obj.get("status"),
                "conclusion": run_obj.get("conclusion"),
            })

    missing_workflows = sorted(expected_workflows - seen_workflow_paths)

    counts: dict[str, int] = {}
    rows_by_name: dict[str, dict] = {}
    bad_job_shas: list[dict] = []
    unexpected_jobs: list[dict] = []
    not_completed_jobs: list[dict] = []
    not_success_jobs: list[dict] = []
    bad_url_jobs: list[dict] = []

    allowed_skipped = PR_EVENT_SKIPPED_MAIN_JOBS if workflow_event == "pull_request" else frozenset()

    skipped_counts = dict.fromkeys(allowed_skipped, 0)
    for run_obj, jobs in bundles:
        rid = run_obj.get("id")
        for job in jobs:
            if type(job) is not dict or type(job.get("name")) is not str:
                raise PackRefusal(f"malformed job entry in run {rid}")
            name = job["name"]
            head_sha = job.get("head_sha")
            status = job.get("status")
            conclusion = job.get("conclusion")
            details_url = job.get("html_url")

            if head_sha != source_commit:
                bad_job_shas.append({"run_id": rid, "name": name, "head_sha": head_sha})

            if name not in expected_set:
                if name in allowed_skipped and status == "completed" and conclusion == "skipped":
                    skipped_counts[name] += 1
                    continue
                unexpected_jobs.append({
                    "run_id": rid,
                    "name": name,
                    "status": status,
                    "conclusion": conclusion,
                })
                continue

            counts[name] = counts.get(name, 0) + 1
            if status != "completed":
                not_completed_jobs.append({"run_id": rid, "name": name, "status": status})
            elif conclusion != "success":
                not_success_jobs.append({"run_id": rid, "name": name, "conclusion": conclusion})

            if (
                type(details_url) is not str
                or chr(64) in details_url
                or action_url_re.fullmatch(details_url) is None
            ):
                bad_url_jobs.append({"run_id": rid, "name": name, "details_url": _scrub_at(str(details_url))})

            rows_by_name[name] = {
                "head_sha": head_sha,
                "status": status,
                "conclusion": conclusion,
                "details_url": details_url,
            }

    duplicate_checks = sorted(name for name, cnt in counts.items() if cnt > 1)
    missing_checks = [name for name in expected_roster if counts.get(name, 0) == 0]

    problems: dict[str, object] = {}
    missing_skips = sorted(name for name, count in skipped_counts.items() if count == 0)
    duplicate_skips = sorted(name for name, count in skipped_counts.items() if count > 1)
    if missing_skips:
        problems["missing_skipped_placeholders"] = missing_skips
    if duplicate_skips:
        problems["duplicated_skipped_placeholders"] = duplicate_skips
    if bad_run_events:
        problems["bad_run_events"] = bad_run_events
    if bad_run_shas:
        problems["bad_run_head_shas"] = bad_run_shas
    if bad_run_paths:
        problems["bad_or_duplicate_workflow_paths"] = bad_run_paths
    if missing_workflows:
        problems["missing_workflows"] = missing_workflows
    if incomplete_runs:
        problems["incomplete_or_unsuccessful_runs"] = incomplete_runs
    if bad_job_shas:
        problems["mismatched_job_head_shas"] = bad_job_shas
    if unexpected_jobs:
        problems["unexpected_jobs"] = unexpected_jobs
    if duplicate_checks:
        problems["duplicated_required_checks"] = duplicate_checks
    if missing_checks:
        problems["missing_required_checks_count"] = len(missing_checks)
        problems["missing_required_checks"] = missing_checks
    if not_completed_jobs:
        problems["not_completed_required_checks_count"] = len(not_completed_jobs)
        problems["not_completed_required_checks"] = not_completed_jobs
    if not_success_jobs:
        problems["not_success_required_checks_count"] = len(not_success_jobs)
        problems["not_success_required_checks"] = not_success_jobs
    if bad_url_jobs:
        problems["invalid_details_urls"] = bad_url_jobs

    if problems:
        raise PackRefusal(
            "CI evidence validation failed; refusing to write output ci.json",
            problems,
        )

    ordered = {name: rows_by_name[name] for name in expected_roster}
    if set(ordered) != expected_set or len(ordered) != len(expected_roster):
        raise PackRefusal("internal check roster cardinality mismatch")
    return ordered


def _self_check_written_file(
    output_path: Path,
    reg,
    contract,
    binding: dict,
    reg_raw: bytes | None,
    reg_value: dict | None,
    review_path: Path | None,
    launch_word_path: Path | None,
) -> dict:
    """Validate the written ci.json on disk using the checkout's own validators."""
    methods: list[str] = []

    # 1. Exact CI block from native_execution_registration_v2._authorizations
    captured_ci = reg._read(str(output_path), "ci evidence")
    if bytes([64]) in captured_ci.raw:
        raise PackRefusal("written ci.json unexpectedly contains an at-sign byte")
    ci = contract.strict_json(captured_ci.raw, "ci evidence")
    if (
        type(ci) is not dict
        or type(ci.get("version")) is not int
        or ci["version"] != 2
        or any(ci.get(k) != v for k, v in binding.items())
    ):
        raise PackRefusal("self-check failed: ci binding or version mismatch")
    contract.exact(
        ci,
        set(binding) | {
            "kind", "version", "checks", "workflow_event",
            "workflow_ref", "workflow_sha256", "tested_commit",
        },
        "v2 CI evidence",
    )
    if ci["kind"] != KIND:
        raise PackRefusal("self-check failed: v2 CI kind mismatch")
    if type(ci["checks"]) is not dict or set(ci["checks"]) != set(reg.required_checks(ci["workflow_event"])):
        raise PackRefusal("self-check failed: CI check roster mismatch")
    reg._ci_tested_commit(
        binding["source_commit"], ci["tested_commit"], ci["workflow_event"], ci["workflow_ref"]
    )
    if (
        type(ci["workflow_sha256"]) is not dict
        or ci["workflow_sha256"] != reg._workflow_sha(
            binding["source_commit"], ci["tested_commit"], ci["workflow_event"]
        )
    ):
        raise PackRefusal("self-check failed: workflow_sha256 map mismatch")
    action_url = re.escape(reg._ci_repository_url()) + r"/actions/runs/[1-9][0-9]*(?:/job/[1-9][0-9]*)?"
    for row in ci["checks"].values():
        contract.exact(row, {"head_sha", "status", "conclusion", "details_url"}, "v2 CI check")
        if row["head_sha"] != binding["source_commit"]:
            raise PackRefusal("self-check failed: row head_sha mismatch")
        if row["status"] != "completed" or row["conclusion"] != "success":
            raise PackRefusal("self-check failed: row status/conclusion mismatch")
        if type(row["details_url"]) is not str or re.fullmatch(action_url, row["details_url"]) is None:
            raise PackRefusal("self-check failed: row details_url mismatch")
    methods.append("checkout_ci_validator_functions")

    # 2. Call reg._authorizations(...) directly against output_path where registration preimage is known,
    #    or against an in-memory/temp binding mirror when only pre-hashed CLI digests were supplied.
    if reg_raw is not None and reg_value is not None and review_path is not None and launch_word_path is not None:
        captured_all = reg._authorizations(
            reg_raw,
            reg_value,
            review_path=review_path,
            ci_path=output_path,
            launch_word_path=launch_word_path,
            require_current=True,
        )
        if captured_all["ci"].raw != captured_ci.raw:
            raise PackRefusal("self-check failed: _authorizations captured different bytes")
        methods.append("native_execution_registration_v2._authorizations(require_current=True,live_ci_path)")
    elif reg_raw is not None and reg_value is not None:
        with tempfile.TemporaryDirectory(prefix="c19-selfcheck-") as tmp_dir:
            tmp = Path(tmp_dir).resolve(strict=True)
            probe_sha = reg_value.get("permission_probe_sha256")
            if type(probe_sha) is not str or HEX64_RE.fullmatch(probe_sha) is None:
                probe_sha = "0" * 64
            value_for_ci = {
                **reg_value,
                "runtime": {},
                "permission_probe_sha256": probe_sha,
            }
            review_stub = {
                **binding,
                "kind": "d4d_native_execution_review_v2",
                "version": 2,
                "reviewer": "c19-selfcheck-reviewer",
                "author": "c19-selfcheck-author",
                "independent": True,
                "decision": "approved",
                "reviewed_at": "2026-11-19T00:00:00Z",
                "evidence": "ephemeral C19 CI-only self-check stub",
            }
            review_bytes = contract.canonical(review_stub)
            word_stub = {
                **binding,
                "kind": "d4d_native_execution_launch_authorization_v2",
                "version": 2,
                "owner": "c19-selfcheck-owner",
                "authorized_at": "2026-11-19T00:00:01Z",
                "word": "AUTHORIZE_ONE_NATIVE_ATTEMPT",
                "review_sha256": contract.sha(review_bytes),
                "ci_sha256": captured_ci.pin.sha256,
                "permission_probe_sha256": probe_sha,
            }
            review_file = tmp / "review-stub.json"
            word_file = tmp / "word-stub.json"
            review_file.write_bytes(review_bytes)
            word_file.write_bytes(contract.canonical(word_stub))
            captured_all = reg._authorizations(
                reg_raw,
                value_for_ci,
                review_path=review_file,
                ci_path=output_path,
                launch_word_path=word_file,
                require_current=False,
            )
            if captured_all["ci"].raw != captured_ci.raw:
                raise PackRefusal("self-check failed: _authorizations captured different bytes")
        methods.append("native_execution_registration_v2._authorizations(live_ci_path,registration_bound)")
    else:
        with tempfile.TemporaryDirectory(prefix="c19-selfcheck-") as tmp_dir:
            tmp = Path(tmp_dir).resolve(strict=True)
            synth_deps = {"base": {"source_commit": binding["source_commit"]}}
            synth_value = {
                "attempt_id": binding["attempt_id"],
                "dependencies": synth_deps,
                "runtime": {},
                "permission_probe_sha256": "0" * 64,
            }
            synth_raw = contract.canonical({"synthetic_c19_selfcheck": binding["attempt_id"]})
            synth_binding = {
                "registration_sha256": contract.sha(synth_raw),
                "attempt_id": binding["attempt_id"],
                "source_commit": binding["source_commit"],
                "dependencies_sha256": contract.sha(contract.canonical(synth_deps)),
            }
            ci_mirror = {**ci, **synth_binding}
            ci_mirror_file = tmp / "ci-mirror.json"
            ci_mirror_bytes = contract.canonical(ci_mirror)
            ci_mirror_file.write_bytes(ci_mirror_bytes)
            review_stub = {
                **synth_binding,
                "kind": "d4d_native_execution_review_v2",
                "version": 2,
                "reviewer": "c19-selfcheck-reviewer",
                "author": "c19-selfcheck-author",
                "independent": True,
                "decision": "approved",
                "reviewed_at": "2026-11-19T00:00:00Z",
                "evidence": "ephemeral C19 CI-only self-check stub",
            }
            review_bytes = contract.canonical(review_stub)
            word_stub = {
                **synth_binding,
                "kind": "d4d_native_execution_launch_authorization_v2",
                "version": 2,
                "owner": "c19-selfcheck-owner",
                "authorized_at": "2026-11-19T00:00:01Z",
                "word": "AUTHORIZE_ONE_NATIVE_ATTEMPT",
                "review_sha256": contract.sha(review_bytes),
                "ci_sha256": contract.sha(ci_mirror_bytes),
                "permission_probe_sha256": "0" * 64,
            }
            review_file = tmp / "review-stub.json"
            word_file = tmp / "word-stub.json"
            review_file.write_bytes(review_bytes)
            word_file.write_bytes(contract.canonical(word_stub))
            reg._authorizations(
                synth_raw,
                synth_value,
                review_path=review_file,
                ci_path=ci_mirror_file,
                launch_word_path=word_file,
                require_current=False,
            )
        methods.append("native_execution_registration_v2._authorizations(cli_binding_mirror)")

    return {
        "passed": True,
        "validator_module": str(Path(reg.__file__).resolve()),
        "authority_root": str(reg.authority.ROOT),
        "methods": methods,
        "captured_pin": {
            "path": captured_ci.pin.path,
            "bytes": captured_ci.pin.bytes,
            "sha256": captured_ci.pin.sha256,
        },
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Pack and self-check canonical d4d_native_execution_ci_v2 (ci.json) evidence."
    )
    parser.add_argument(
        "--checkout",
        type=Path,
        required=True,
        help="Path to local checkout checked out at source_commit.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        required=True,
        help="Destination path for ci.json (untouched on any refusal).",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Permit replacing an existing --output file after all checks succeed.",
    )

    run_group = parser.add_argument_group("GitHub Actions run inputs")
    run_group.add_argument(
        "--run-id",
        type=int,
        help="Primary GitHub Actions workflow run ID to fetch and page via read-only gh api.",
    )
    run_group.add_argument(
        "--companion-run-id",
        type=int,
        action="append",
        default=[],
        help="Optional companion workflow run ID (e.g. large-files.yaml on pull_request).",
    )
    run_group.add_argument(
        "--run-json",
        type=Path,
        help="Offline mode: saved JSON from /actions/runs/<id>.",
    )
    run_group.add_argument(
        "--jobs-json",
        type=Path,
        help="Offline mode: saved JSON from /actions/runs/<id>/jobs (single page or --paginate --slurp list).",
    )
    run_group.add_argument(
        "--companion-run-json",
        type=Path,
        action="append",
        default=[],
        help="Offline mode: saved JSON for companion workflow run.",
    )
    run_group.add_argument(
        "--companion-jobs-json",
        type=Path,
        action="append",
        default=[],
        help="Offline mode: saved jobs JSON for companion workflow run.",
    )

    bind_group = parser.add_argument_group("Binding inputs (explicit CLI flags and/or --registration)")
    bind_group.add_argument(
        "--registration",
        type=Path,
        help="Optional registration.json path to derive and/or verify all four binding keys.",
    )
    bind_group.add_argument(
        "--source-commit",
        help="Exact 40-hex reviewed Git commit SHA (dependencies.base.source_commit).",
    )
    bind_group.add_argument(
        "--registration-sha256",
        help="Lowercase 64-hex SHA-256 of exact registration.json bytes.",
    )
    bind_group.add_argument(
        "--attempt-id",
        help="Exact attempt_id bound in registration.json.",
    )
    bind_group.add_argument(
        "--dependencies-sha256",
        help="Lowercase 64-hex SHA-256 of canonical registration.dependencies JSON.",
    )

    ref_group = parser.add_argument_group("Workflow event / ref / tested commit")
    ref_group.add_argument(
        "--workflow-event",
        choices=["pull_request", "push", "workflow_dispatch"],
        help="Optional workflow_event assertion (otherwise read from run payload).",
    )
    ref_group.add_argument(
        "--workflow-ref",
        help="Workflow ref (defaults to refs/heads/main for push; required or --pr-number for merged PRs).",
    )
    ref_group.add_argument(
        "--pr-number",
        type=int,
        help="Pull request number N (sets --workflow-ref refs/pull/N/merge for pull_request).",
    )
    ref_group.add_argument(
        "--tested-commit",
        help="Tested Git commit SHA (equals source_commit on push/workflow_dispatch; PR merge commit SHA on pull_request).",
    )

    extra_group = parser.add_argument_group("Optional full-bundle self-check inputs")
    extra_group.add_argument(
        "--review",
        type=Path,
        help="Optional review.json path for full current-bundle self-check when --registration and --launch-word are also supplied.",
    )
    extra_group.add_argument(
        "--launch-word",
        type=Path,
        help="Optional launch_word.json path for full current-bundle self-check.",
    )
    return parser


def run_packer(args: argparse.Namespace) -> dict:
    if args.review is not None or args.launch_word is not None:
        if args.registration is None or args.review is None or args.launch_word is None:
            raise PackRefusal("current authorization requires --registration, --review and --launch-word together")
    output_path = args.output.resolve()
    if output_path.exists() and not args.overwrite:
        raise PackRefusal(
            f"output file already exists (pass --overwrite to replace): {output_path}"
        )
    if args.run_id is not None and (args.run_json is not None or args.jobs_json is not None):
        raise PackRefusal("cannot combine --run-id with offline --run-json / --jobs-json")

    checkout, reg, contract, launch_review = _load_checkout_validators(args.checkout)
    binding, reg_raw, reg_value, binding_source = _resolve_bindings(
        args, reg, contract, launch_review
    )
    source_commit = binding["source_commit"]

    head_sha = reg._ci_git("rev-parse", "--verify", "HEAD^{commit}").decode("ascii").strip()
    if head_sha != source_commit:
        raise PackRefusal(
            f"checkout HEAD ({head_sha}) differs from source_commit ({source_commit})"
        )

    try:
        repo_url = reg._ci_repository_url()
    except ValueError as exc:
        raise PackRefusal(
            f"_ci_repository_url refused on checkout {checkout}: {exc}. "
            f"Ensure checkout .git/config sets local d4d.ciRepositoryUrl or remote.origin.url."
        ) from exc
    repo_match = REPO_HTTPS_RE.fullmatch(repo_url)
    if repo_match is None:
        raise PackRefusal(f"unexpected canonical repository URL: {_scrub_at(repo_url)}")
    owner_repo = repo_match.group(1)

    bundles = _collect_runs_and_jobs(args, reg, owner_repo, source_commit)
    primary_run = bundles[0][0]
    workflow_event, workflow_ref, tested_commit = _resolve_event_ref_and_tested_commit(
        args, reg, primary_run, source_commit
    )

    try:
        workflow_sha256 = reg._workflow_sha(source_commit, tested_commit, workflow_event)
    except ValueError as exc:
        raise PackRefusal(f"_workflow_sha refused: {exc}") from exc

    verify_routing_version(reg, workflow_sha256, tested_commit, workflow_event)
    bounds = None
    if workflow_event == "pull_request":
        base = tested_pr_base(reg, tested_commit, source_commit)
        verify_run_pr_links(bundles, workflow_ref, base, source_commit)
        bounds = changed_file_bounds(reg, base, source_commit)
    bundles = full_run_jobs(bundles, workflow_event, source_commit, repo_url, change_bounds=bounds)
    checks = _build_and_validate_checks(
        bundles, reg, workflow_event, source_commit, repo_url
    )

    ci_doc = {
        "kind": KIND,
        "version": VERSION,
        **binding,
        "workflow_event": workflow_event,
        "workflow_ref": workflow_ref,
        "tested_commit": tested_commit,
        "workflow_sha256": workflow_sha256,
        "checks": checks,
    }
    raw_bytes = contract.canonical(ci_doc)
    if bytes([64]) in raw_bytes:
        raise PackRefusal("serialized ci.json unexpectedly contains an at-sign character")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_fd, tmp_name = tempfile.mkstemp(
        prefix=".ci-v2-tmp-", suffix=".json", dir=str(output_path.parent)
    )
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(tmp_fd, "wb") as handle:
            handle.write(raw_bytes)
            handle.flush()
            os.fsync(handle.fileno())
        self_check = _self_check_written_file(
            output_path=tmp_path,
            reg=reg,
            contract=contract,
            binding=binding,
            reg_raw=reg_raw,
            reg_value=reg_value,
            review_path=args.review.resolve() if args.review is not None else None,
            launch_word_path=args.launch_word.resolve() if args.launch_word is not None else None,
        )
        if args.overwrite:
            os.replace(tmp_path, output_path)
        else:
            try:
                os.link(tmp_path, output_path)
            except FileExistsError as exc:
                raise PackRefusal(f"output file appeared concurrently: {output_path}") from exc
        self_check["captured_pin"]["path"] = str(output_path)
    finally:
        tmp_path.unlink(missing_ok=True)

    digest = hashlib.sha256(raw_bytes).hexdigest()
    return {
        "status": "ok",
        "output": {
            "path": str(output_path),
            "bytes": len(raw_bytes),
            "sha256": digest,
        },
        "ci_sha256": digest,
        "kind": KIND,
        "version": VERSION,
        "collector": "ci-routing-evidence-v1",
        "repository_url": repo_url,
        "run_ids": [r["id"] for r, _ in bundles],
        "workflow_event": workflow_event,
        "workflow_ref": workflow_ref,
        "source_commit": source_commit,
        "tested_commit": tested_commit,
        "workflow_sha256": workflow_sha256,
        "check_count": len(checks),
        "binding_source": binding_source,
        "binding": binding,
        "self_check": self_check,
    }


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        summary = run_packer(args)
    except (ValueError, OSError) as exc:
        err_payload = {
            "status": "refused",
            "wrote_output": False,
            "output_exists": args.output.resolve().exists(),
            "error": _scrub_at(str(exc)),
            "details": json.loads(_scrub_at(json.dumps(getattr(exc, "details", {}), sort_keys=True))),
        }
        sys.stderr.write(json.dumps(err_payload, indent=2, sort_keys=True) + "\n")
        return 2
    sys.stdout.write(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
