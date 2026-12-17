"""Negative controls for tests/test_zenodo_release.py (issue 7029), 2026-12-17.

Purpose: show that the tests fail when scripts/zenodo_release.py or the workflow
loses each safeguard, and pass when nothing is changed.
Inputs:  argv[1] = repository root (a checkout of the PR branch),
         argv[2] = an empty scratch directory (copies are made there; the
         checkout is never modified).
Output:  one line per control, "ok" or "BAD"; exit 1 if any control is BAD.
Serves:  the PR that adds the Zenodo release workflow.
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
                                       "    if version in archived_versions(client, concept):",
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
    "sandbox token falls back": (".github/workflows/zenodo-release.yaml",
                                 'export ZENODO_TOKEN="$SANDBOX_TOKEN"; else',
                                 'export ZENODO_TOKEN="${SANDBOX_TOKEN:-$PRODUCTION_TOKEN}"; else',
                                 "test_each_token_goes_only_to_its_own_zenodo"),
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
