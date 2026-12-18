"""Negative controls for tests/test_zenodo_release.py (issue 7029), 2026-12-17.

Purpose: show that the tests fail when scripts/zenodo_release.py or the workflow
loses each safeguard, and pass when nothing is changed.
Inputs:  argv[1] = repository root (a checkout of the PR branch),
         argv[2] = an empty scratch directory (copies are made there; the
         checkout is never modified).
Output:  one line per control, "ok" or "BAD"; exit 1 if any control is BAD.
Serves:  the PR that adds the Zenodo release workflow.
         Controls named with an issue number were added for that review finding.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve()
SCRATCH = Path(sys.argv[2]).resolve()
assert SCRATCH.is_dir() and not any(SCRATCH.iterdir()), "scratch directory must exist and be empty"

FILES = ["scripts/zenodo_release.py", "tests/test_zenodo_release.py", "CITATION.cff",
         ".github/workflows/zenodo-release.yaml", ".github/workflows/pypi-publish.yaml",
         "src/data_sheets_schema/schema/data_sheets_schema.yaml",
         "src/data_sheets_schema/schema/data_sheets_schema_core.yaml"]

# name -> (file, old text, new text, a test that must then fail)
CONTROLS = {
    "unmutated": None,
    "no version check": ("scripts/zenodo_release.py",
                         "    if len(set(found.values())) != 1:",
                         "    if False:",
                         "test_versions_must_agree_before_anything_is_called"),
    "no skip of an archived version": ("scripts/zenodo_release.py",
                                       "    if version in archived:",
                                       "    if False:",
                                       "test_a_version_already_on_zenodo_is_skipped_without_writes"),
    "dry run writes": ("scripts/zenodo_release.py",
                       "    if args.dry_run:\n        message = f\"Dry run:",
                       "    if False:\n        message = f\"Dry run:",
                       "test_dry_run_checks_the_token_and_writes_nothing"),
    "page size 100": ("scripts/zenodo_release.py", "allversions=true&size=25&", "allversions=true&size=100&",
                      "test_full_release_opens_a_new_version_and_publishes_in_order"),
    "no DOI prefix check": ("scripts/zenodo_release.py", "    if expected and prefix != expected:",
                            "    if False:", "test_concept_doi_must_belong_to_the_chosen_zenodo"),
    "version DOI accepted": ("scripts/zenodo_release.py",
                             "    if str(record.get(\"conceptrecid\")) != concept:",
                             "    if False:", "test_a_version_doi_is_refused"),
    "no publish check": ("scripts/zenodo_release.py",
                         "        if status == 200 and str(record.get(\"id\")) == new_id:",
                         "        if True:",
                         "test_concept_doi_that_does_not_move_to_the_new_version_fails"),
    "inherited files kept": ("scripts/zenodo_release.py",
                             "    for inherited_file in draft.get(\"files\") or []:",
                             "    for inherited_file in []:",
                             "test_full_release_opens_a_new_version_and_publishes_in_order"),
    "whole draft metadata sent back (7087)": ("scripts/zenodo_release.py",
        "    metadata = {key: inherited[key] for key in INHERITED_FIELDS if inherited.get(key)}",
        "    metadata = dict(inherited)",
        "test_full_release_opens_a_new_version_and_publishes_in_order"),
    "source tree links pile up (7088)": ("scripts/zenodo_release.py",
        "               if not str(r.get(\"identifier\", \"\")).startswith(tree)]",
        "               if True]",
        "test_source_tree_links_do_not_pile_up_across_versions"),
    "draft files not checked (7091)": ("scripts/zenodo_release.py",
        "    if foreign:", "    if False:",
        "test_a_draft_someone_changed_is_left_alone"),
    "draft title not checked (7104)": ("scripts/zenodo_release.py",
        "    if title not in {", "    if False and title not in {",
        "test_a_draft_someone_changed_is_left_alone"),
    "draft creators not checked (7104)": ("scripts/zenodo_release.py",
        "    if creator_names(metadata) not in (creator_names(inherited), creator_names(target)):",
        "    if False:",
        "test_a_draft_someone_changed_is_left_alone"),
    "draft version not checked (7104)": ("scripts/zenodo_release.py",
        "    if metadata.get(\"version\") not in (None, \"\", inherited.get(\"version\"), target[\"version\"]):",
        "    if False:",
        "test_a_draft_someone_changed_is_left_alone"),
    "draft checked only when listed (7104)": ("scripts/zenodo_release.py",
        "    problems = draft_problems(draft, inherited, preview, latest_files | {args.archive.name})",
        "    problems = draft_problems(draft, inherited, preview, latest_files | {args.archive.name}) if listed else []",
        "test_a_draft_someone_changed_is_left_alone"),
    "listing takes published versions (7104)": ("scripts/zenodo_release.py",
        "            and not d.get(\"submitted\") and str(d.get(\"id\")) != latest]",
        "            ]",
        "test_the_listing_never_yields_the_published_version"),
    "dropped fields not reported (7106)": ("scripts/zenodo_release.py",
        "    if dropped:", "    if False:",
        "test_fields_left_out_by_the_allowlist_are_reported"),
    "dry run of a tag skips the tag check (7105)": (".github/workflows/zenodo-release.yaml",
        '          if [ "$DRY_RUN" = "true" ] && ! [[ "$REF" =~ ^[0-9]+(\\.[0-9]+)*$ ]]; then args+=(--rehearsal); fi',
        '          if [ "$DRY_RUN" = "true" ]; then args+=(--rehearsal); fi',
        "test_the_deposit_step_passes_the_right_token_and_flags"),
    "production token under the repository name (7101)": (".github/workflows/zenodo-release.yaml",
        "secrets.ZENODO_PRODUCTION_TOKEN", "secrets.ZENODO_TOKEN",
        "test_the_production_token_has_a_name_no_repository_secret_shares"),
    "dry run passes without a token (7092)": ("scripts/zenodo_release.py",
        "        if not (args.dry_run and args.allow_no_token):", "        if False:",
        "test_dry_run_without_a_token_fails_unless_allowed"),
    "no version order check (7095)": ("scripts/zenodo_release.py",
        "    if mine < (version_key(newest) or ()) and not allow_older:", "    if False:",
        "test_an_older_version_than_one_on_zenodo_is_refused_unless_allowed"),
    "versions ordered as text (7095)": ("scripts/zenodo_release.py",
        "        return tuple(int(part) for part in version.split(\".\"))",
        "        return tuple(version.split(\".\"))",
        "test_numeric_order_is_by_number_not_by_text"),
    "runs on published, pre-releases too (7094)": (".github/workflows/zenodo-release.yaml",
        "    types: [released]", "    types: [published]",
        "test_zenodo_workflow_runs_on_released_and_by_hand"),
    "a release event can be a dry run": (".github/workflows/zenodo-release.yaml",
        "      DRY_RUN: ${{ github.event_name == 'workflow_dispatch' && inputs.dry_run || false }}",
        "      DRY_RUN: ${{ inputs.dry_run || false }}",
        "test_a_release_event_can_never_be_a_rehearsal_or_reach_the_sandbox"),
    "no environment (7089)": (".github/workflows/zenodo-release.yaml",
        "    environment: zenodo\n", "",
        "test_the_job_runs_in_the_zenodo_environment_with_pinned_actions"),
    "action pinned to a tag (7089)": (".github/workflows/zenodo-release.yaml",
        "uses: actions/setup-python@0b93645e9fea7318ecaed2b359559ac225c90a2b  # v5.3.0",
        "uses: actions/setup-python@v5",
        "test_the_job_runs_in_the_zenodo_environment_with_pinned_actions"),
    "checkout keeps credentials (7089)": (".github/workflows/zenodo-release.yaml",
        "          path: tool\n          persist-credentials: false",
        "          path: tool\n          persist-credentials: true",
        "test_the_job_runs_in_the_zenodo_environment_with_pinned_actions"),
    "sandbox token falls back": (".github/workflows/zenodo-release.yaml",
                                 'export ZENODO_TOKEN="$SANDBOX_TOKEN"; else',
                                 'export ZENODO_TOKEN="${SANDBOX_TOKEN:-$PRODUCTION_TOKEN}"; else',
                                 "test_a_missing_sandbox_token_never_falls_back_to_production"),
    "pypi back on releases": (".github/workflows/pypi-publish.yaml",
                              "on:\n  workflow_dispatch:\n",
                              "on:\n  workflow_dispatch:\n  release:\n    types: [created]\n",
                              "test_pypi_workflow_no_longer_runs_on_releases"),
}


def run_control(name, control):
    work = SCRATCH / name.replace(" ", "_")
    for rel in FILES:
        target = work / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / rel, target)
    expected_failure = None
    if control:
        rel, old, new, expected_failure = control
        path = work / rel
        text = path.read_text(encoding="utf-8")
        assert text.count(old) == 1, f"{name}: mutation anchor not found exactly once"
        path.write_text(text.replace(old, new), encoding="utf-8")
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-rf",
         f"--basetemp={work / '.pt'}", str(work / "tests/test_zenodo_release.py")],
        cwd=work, env=env, capture_output=True, text=True)
    failed = {line.split("::")[1].split(" ")[0].split("[")[0]
              for line in result.stdout.splitlines() if line.startswith("FAILED")}
    if control is None:
        good = result.returncode == 0 and not failed
    else:
        good = expected_failure in failed
    print(f"{'ok ' if good else 'BAD'} {name}: exit {result.returncode}, failed {sorted(failed)}")
    return good


results = [run_control(name, control) for name, control in CONTROLS.items()]
sys.exit(0 if all(results) else 1)
