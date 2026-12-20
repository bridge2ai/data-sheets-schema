"""Negative controls for the funding tests in tests/test_zenodo_release.py (issue 7155), 2026-12-20.

Purpose: show that the tests fail when scripts/zenodo_release.py loses each
safeguard of the funding write through Zenodo's records API, and pass when
nothing is changed. Modelled on zenodo_release_test_controls_20261217.py.
Inputs:  argv[1] = repository root (a checkout of the fix branch),
         argv[2] = an empty scratch directory (copies are made there; the
         checkout is never modified).
Output:  one line per control, "ok" or "BAD"; exit 1 if any control is BAD.
Serves:  issue 7155 (Zenodo refuses the carried NIH grant through the deposit API).
Round 2 (2026-12-20, review of PR 7157): controls for issues 7158 (the licence,
access, custom fields and related identifiers come from the latest version, not a
reused draft) and 7160 (the draft is read again after the funding write and
compared in stored form, with the files options, access, pids and parent; award
titles are checked before any write); anchors the round moved were updated.
Round 3 (2026-12-20, review of PR 7157 round 2): controls for issues 7161 (a
latest version with an open edit stops the run; the draft is compared with the
published latest version before publishing, with or without funding, and not
falsely on what Zenodo derives) and 7162 (award titles as Zenodo's schema takes
them; the advice after a failed funding write); anchors the round moved were
updated.
Round 4 (2026-12-20, review of PR 7157 round 3, issue 7163): a control for the
rerun advice when the draft read before the funding write fails (N2); the
tokenless dry run's anchor moved with its wording (N1).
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
SCRIPT = "scripts/zenodo_release.py"

# name -> ([(old text, new text), ...] in SCRIPT, a test that must then fail)
CONTROLS = {
    "unmutated": None,
    "grants sent through the deposit API again": ([(
        "    metadata = {key: inherited[key] for key in INHERITED_FIELDS if inherited.get(key)}\n",
        "    metadata = {key: inherited[key] for key in INHERITED_FIELDS if inherited.get(key)}\n"
        "    if inherited.get(\"grants\"):\n"
        "        metadata[\"grants\"] = [{\"id\": i} for i in listed_grant_ids(inherited)]\n")],
        "test_funding_is_carried_to_the_new_version_through_the_records_api"),
    "no funding write": ([(
        "    if funding:\n        final = write_draft_funding(client, records_draft, funding)",
        "    if False:\n        final = write_draft_funding(client, records_draft, funding)")],
        "test_funding_is_carried_to_the_new_version_through_the_records_api"),
    "funding written before the metadata": ([
        ("    status, body = client.call(\"PUT\", draft_url, {\"metadata\": metadata})\n",
         "    if funding:\n        write_draft_funding(client, records_draft, funding)\n"
         "    status, body = client.call(\"PUT\", draft_url, {\"metadata\": metadata})\n"),
        ("        final = write_draft_funding(client, records_draft, funding)\n",
         "        final = rdm_read(client, records_draft, \"reading the draft\")\n")],
        "test_the_funding_is_written_after_the_metadata_and_before_publishing"),
    "funding write status not checked": ([(
        "        need(status, answer, (200,), \"writing the funding through the records API (issue 7155)\")",
        "        pass")],
        "test_a_funding_write_that_fails_stops_before_publishing"),
    "funding write result not checked": ([(
        "    if problems:\n        raise ReleaseError(\"writing the funding through the records API (issue 7155) did not hold: \"",
        "    if False:\n        raise ReleaseError(\"writing the funding through the records API (issue 7155) did not hold: \"")],
        "test_a_funding_write_that_fails_stops_before_publishing"),
    "errors Zenodo reports not checked": ([(
        "    if isinstance(answer, dict) and answer.get(\"errors\"):", "    if False:")],
        "test_a_funding_write_that_fails_stops_before_publishing"),
    # Round 2, issue 7160 N1: the answer to the PUT is not trusted; the draft is read again.
    "the PUT answer trusted, no second read": ([(
        "        after = rdm_read(client, path, \"reading the draft after writing its funding (issue 7155)\")",
        "        after = answer")],
        "test_the_draft_read_again_after_the_write_is_compared_with_the_draft_before_it"),
    "files options not compared": ([(
        "    for part in (\"files\", \"media_files\"):", "    for part in ():")],
        "test_the_draft_read_again_after_the_write_is_compared_with_the_draft_before_it"),
    "access, pids and parent not compared": ([(
        "KEPT_PARTS = (\"custom_fields\", \"access\", \"pids\", \"parent\")",
        "KEPT_PARTS = (\"custom_fields\",)")],
        "test_the_draft_read_again_after_the_write_is_compared_with_the_draft_before_it"),
    "labels compared, not stored forms": ([(
        "    old, new = stored_part(before[\"metadata\"]), stored_part(after[\"metadata\"])",
        "    old, new = before[\"metadata\"], after[\"metadata\"]")],
        "test_labels_alone_are_not_a_change"),
    # Round 2, issue 7158: the licence, access, custom fields and related identifiers
    # come from the latest version, never from a reused draft.
    "fields taken from the reused draft (7158)": ([(
        "    status, body = client.call(\"PUT\", draft_url, {\"metadata\": metadata})\n",
        "    status, body = client.call(\"PUT\", draft_url, {\"metadata\": build_metadata(\n"
        "        draft.get(\"metadata\", {}), citation, version, args.date, args.repository, args.ref)})\n")],
        "test_a_reused_draft_that_lost_fields_is_published_with_the_latest_versions"),
    "draft difference not logged (7158)": ([(
        "    if differs:\n", "    if False:\n")],
        "test_a_reused_draft_that_lost_fields_is_published_with_the_latest_versions"),
    # Round 2, issue 7160 N6 (anchor moved in round 3): an award title is checked before any write.
    "award title not checked": ([(
        "            title = award_title(award.get(\"title\"), whose, entry)",
        "            title = award.get(\"title\")")],
        "test_an_award_title_must_map_languages_to_text"),
    # Round 3, issue 7162 N2: award titles as Zenodo's award schema (i18n_strings) takes them.
    "empty award title not read as none (7162)": ([(
        "    if value is None or value == \"\" or value == {}:\n        return None",
        "    if value is None:\n        return None")],
        "test_an_empty_award_title_is_no_title"),
    "award title keys not checked (7162)": ([(
        "isinstance(key, str) and LANGUAGE.fullmatch(key) and isinstance(text, str)",
        "isinstance(key, str) and isinstance(text, str)")],
        "test_an_award_title_must_map_languages_to_text"),
    "empty texts refused in an award title (7162)": ([(
        "LANGUAGE.fullmatch(key) and isinstance(text, str)", "LANGUAGE.fullmatch(key) and _text(text)")],
        "test_an_award_title_zenodo_stores_is_sent_as_it_is"),
    # Round 3, issue 7161: a latest version with an open edit, and the end-state check.
    "edit draft on the latest version not refused (7161)": ([(
        "    if edit_open:\n", "    if False:\n")],
        "test_a_latest_version_with_unpublished_edits_stops_before_any_write"),
    "tokenless dry run silent on edits (7161)": ([(
        "the token was not checked, and whether an edit of the latest version \"\n"
        "              \"is open on Zenodo cannot be seen without it (issue 7161).\")",
        "the token was not checked.\")")],
        "test_a_dry_run_without_a_token_cannot_see_unpublished_edits_and_says_so"),
    "no end-state check (7161)": ([(
        "    problems = end_state_problems(final, latest_rdm, funding)\n", "    problems = []\n")],
        "test_the_draft_is_compared_with_the_published_latest_version_before_publishing"),
    "end-state check only when funding is written (7162 N1)": ([(
        "    problems = end_state_problems(final, latest_rdm, funding)\n",
        "    problems = end_state_problems(final, latest_rdm, funding) if funding else []\n")],
        "test_a_licence_the_metadata_write_supplies_stops_before_publishing"),
    "end-state access not compared (7161)": ([(
        "        \"access\": access_form(record.get(\"access\")),\n", "")],
        "test_the_draft_is_compared_with_the_published_latest_version_before_publishing"),
    "end-state custom fields not compared (7161)": ([(
        "        \"custom_fields\": settled(stored_part(record.get(\"custom_fields\"))),\n", "")],
        "test_a_custom_field_the_deposit_api_cannot_carry_stops_before_publishing"),
    "end-state funding not compared (7161)": ([(
        "    if held != funding_key(funding):\n        problems.append(f\"funding: the draft holds",
        "    if False:\n        problems.append(f\"funding: the draft holds")],
        "test_a_draft_left_holding_funding_the_latest_version_lacks_stops_before_publishing"),
    "access status compared at the end state (false stop)": ([(
        "    form = {key: value for key, value in access.items() if key != \"status\"}",
        "    form = dict(access)")],
        "test_the_end_state_check_ignores_what_zenodo_sets_per_version_or_derives"),
    "inactive embargo compared at the end state (false stop)": ([(
        "    form[\"embargo\"] = None if isinstance(embargo, dict) and not embargo.get(\"active\") else embargo",
        "    form[\"embargo\"] = embargo")],
        "test_the_end_state_check_ignores_what_zenodo_sets_per_version_or_derives"),
    "labels compared at the end state (false stop)": ([(
        "        \"metadata.rights\": settled(stored_form((record.get(\"metadata\") or {}).get(\"rights\"))),",
        "        \"metadata.rights\": settled((record.get(\"metadata\") or {}).get(\"rights\")),")],
        "test_the_end_state_check_ignores_what_zenodo_sets_per_version_or_derives"),
    "empty values not settled at the end state (false stop)": ([(
        "    return None if value in ({}, []) else value", "    return value")],
        "test_the_end_state_check_ignores_what_zenodo_sets_per_version_or_derives"),
    # Round 3, issue 7162 N4: the advice after a failed funding write.
    "rerun advice ignores what a rerun does not set again (7162)": ([(
        "    kept = [part for part in changed if part in NOT_WRITTEN_AGAIN]", "    kept = []")],
        "test_the_stop_after_the_funding_write_says_whether_to_rerun_once_or_discard_first"),
    "no rerun advice on a refused funding write (7162)": ([(
        "    except ReleaseError as error:\n        raise ReleaseError(f\"{error}; the draft was not published. "
        "{RERUN_ONCE}\") from None\n    problems: list[str] = []",
        "    except ReleaseError:\n        raise\n    problems: list[str] = []")],
        "test_a_refused_funding_write_says_to_rerun_once_then_discard"),
    # Round 4, issue 7163 N2: only the read before the funding write loses the advice.
    "no rerun advice on a failed read before the funding write (7163)": ([(
        "    try:\n        before = rdm_read(client, path, \"reading the draft before writing its funding "
        "(issue 7155)\")\n",
        "    before = rdm_read(client, path, \"reading the draft before writing its funding (issue 7155)\")\n"
        "    try:\n")],
        "test_a_draft_that_cannot_be_read_before_its_funding_write_says_to_rerun_once_then_discard"),
    "funding read back not checked": ([(
        "    if held != funding_key(funding):\n        problems.append(f\"the draft holds",
        "    if False:\n        problems.append(f\"the draft holds")],
        "test_a_funding_write_that_fails_stops_before_publishing"),
    "other changes not checked": ([(
        "    if changed:\n        problems.append(\"the write also changed \"",
        "    if False:\n        problems.append(\"the write also changed \"")],
        "test_a_funding_write_that_changes_anything_else_stops_before_publishing"),
    "labels sent back": ([(
        "    metadata = {key: stored_form(value) for key, value in draft[\"metadata\"].items() if key != \"funding\"}",
        "    metadata = {key: value for key, value in draft[\"metadata\"].items() if key != \"funding\"}")],
        "test_funding_is_carried_to_the_new_version_through_the_records_api"),
    "files options not sent": ([(
        "    for key in (\"files\", \"media_files\"):", "    for key in ():")],
        "test_the_records_api_body_is_the_draft_as_read_with_its_funding_replaced"),
    "no Accept header": ([(
        "    status, body = client.call(\"GET\", path, auth=auth, accept=RDM_JSON)",
        "    status, body = client.call(\"GET\", path, auth=auth)")],
        "test_funding_is_carried_to_the_new_version_through_the_records_api"),
    "no format check": ([(
        "        raise ReleaseError(f\"{what} failed: the answer is not in the InvenioRDM format\")",
        "        pass")],
        "test_an_answer_not_in_the_inveniordm_format_stops_before_any_write"),
    "no check of the funding read": ([(
        "    check_funding_read(inherited, latest_rdm[\"metadata\"].get(\"funding\"))", "    pass")],
        "test_funding_read_without_an_award_the_deposit_api_lists_stops_before_any_write"),
    "listed award sent with its labels": ([(
        "            item[\"award\"] = {\"id\": award[\"id\"]}", "            item[\"award\"] = dict(award)")],
        "test_funding_is_sent_in_the_form_the_records_api_takes_back"),
    "award title invented": ([(
        "            item[\"award\"] = {key: fields[key] for key in AWARD_FIELDS if fields.get(key)}",
        "            item[\"award\"] = {\"title\": {\"en\": \"Award\"}, "
        "**{key: fields[key] for key in AWARD_FIELDS if fields.get(key)}}")],
        "test_funding_is_sent_in_the_form_the_records_api_takes_back"),
    "funder-only funding dropped (7147)": ([(
        "        if item not in result:\n            result.append(item)\n    return result",
        "        if item not in result and \"award\" in item:\n            result.append(item)\n    return result")],
        "test_funding_is_sent_in_the_form_the_records_api_takes_back"),
    "draft funding not checked (7151)": ([(
        "    if held != [] and held != funding_key(funding):", "    if False:")],
        "test_a_draft_whose_funding_someone_changed_is_left_alone"),
    "draft funding compared in order": ([
        ("        held = funding_key(write_funding(draft_funding, \"the draft\"))",
         "        held = write_funding(draft_funding, \"the draft\")"),
        ("    if held != [] and held != funding_key(funding):", "    if held != [] and held != funding:")],
        "test_draft_problems_reads_funding_as_the_records_api_returns_it"),
    "draft funding read from the deposit API": ([(
        "                              draft_rdm[\"metadata\"].get(\"funding\"), funding)",
        "                              draft.get(\"metadata\", {}).get(\"grants\"), funding)")],
        "test_the_draft_the_sandbox_rehearsal_left_is_reused"),
    # Replaces the control of the same name in zenodo_release_test_controls_20261217.py,
    # whose anchor this change moved (the call gained the funding arguments).
    "draft checked only when listed (7104)": ([(
        "                              draft_rdm[\"metadata\"].get(\"funding\"), funding)\n",
        "                              draft_rdm[\"metadata\"].get(\"funding\"), funding) if listed else []\n")],
        "test_a_draft_someone_changed_is_left_alone"),
    "dry run does not print the funding": ([(
        "        print(json.dumps(funding, indent=1, ensure_ascii=False))", "        pass")],
        "test_the_dry_run_prints_exactly_the_funding_it_would_write"),
}


def run_control(name, control):
    work = SCRATCH / name.replace(" ", "_").replace("(", "").replace(")", "")
    for rel in FILES:
        target = work / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / rel, target)
    expected_failure = None
    if control:
        pairs, expected_failure = control
        path = work / SCRIPT
        text = path.read_text(encoding="utf-8")
        for old, new in pairs:
            assert text.count(old) == 1, f"{name}: mutation anchor not found exactly once: {old!r}"
            text = text.replace(old, new)
        path.write_text(text, encoding="utf-8")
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
