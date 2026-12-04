# PR 6539 / issue 6547 acceptance ledger

2026-12-03. Owner: Codex tab 196; implementation and checks by its budget
subagent, separate read-only review by its provenance subagent. This ledger
records the local test-only repair for [issue 6547](https://github.com/bridge2ai/data-sheets-schema/issues/6547).

The shared-native command-coverage test incorrectly treated two conditional
release/interactive `schema digest` references as shared-native prescriptions.
The repair recognizes only the exact conditional paragraph, including its
strict-native schema-reading fallback, together with the exact later inventory
reference. Both passages must occur once. Other invocations remain visible to
the existing command extractor. Regressions require an added unconditional
digest command and a different unsupported command to remain unsupported, and
require loss of the scope or fallback text to fail closed.

Only `test_native_launch.py` changes existing repository behavior. The shared
`PLAYBOOK_COMMANDS` roster, `native_command_policy.py`, `build_command_policy`,
and `.claude/commands/d4d-full-core.md` remain byte-identical to the base.
No generation source, scanner, approval fixture, prompt pin, production record,
or frozen Phase 3 checkout was changed. No provider or generation command was
run, and no held-out content was read.

## Source and environment

- Branch: `fix/pr6539-digest-policy-6547-20261203`.
- Base: `081bd2bbbad522964ad4e1223e34c1152f2b0c8f`. Checks ran against the
  uncommitted test delta captured in every receipt's `.diff` file.
- Worktree: `/Users/marcin/agent-work/data-sheets-schema/codex196-pr6539-ci-6547-20261203`.
- Test SHA-256: `27b0414551b68387ea54048b9bae2ade7c45e378d065ba57d431fb71ab9b2c3e`.
- Runner: [`check_native_digest_scope_6547_20261203.py`](../../scripts/adhoc/check_native_digest_scope_6547_20261203.py),
  SHA-256 `5c65ea5ee5fb8c4c6347627461d3ba0975ea10e40c00c55b600463f361fc3b53`.
- Captured tracked diff SHA-256:
  `70817b869b273054a539a4a5184dbf48ee114406766005feb03ad4a62130558e`.
- Local environment: macOS 26.7.3 arm64, Python 3.13.12 from conda-forge.
  **CI uses Ubuntu / Python 3.12**, so this is local acceptance evidence rather
  than a claim that the remote CI check has rerun or passed.
- A fresh `.venv` was created with `python3.13 -m venv --without-pip .venv`.
  Its new `.pth` selects this worktree's `src` and the existing primary checkout's
  Python 3.13 dependency site-packages. No dependency download or alteration of
  the primary environment was performed. Every JSON receipt retains the complete
  package-name/version inventory, Python/platform identity, lock/config hashes,
  and selected source hashes.
- `PYTHONDONTWRITEBYTECODE=1`; no `PYTHONPYCACHEPREFIX`. `PYTHONPATH` selects this
  worktree's `src`, budget controls, and native controls, matching the native CI
  step. Parent provider credentials/endpoints are removed. All runs were serial;
  neither the environment nor project configuration supplied pytest worker options.

## Commands and results

Each row links the complete child argument vector and environment in JSON, its
log, JUnit XML, and captured source diff. The runner was invoked through
`.venv/bin/python -B scripts/adhoc/check_native_digest_scope_6547_20261203.py`
with `--output .temp/issue6547/checks`, the row's label/bound, and a fresh absolute
`--basetemp` under `/Users/marcin/agent-work/data-sheets-schema/`. Pytest receives
the selected paths followed by `-q -p no:cacheprovider`, that basetemp, and the
recorded JUnit destination. A timeout terminates only the owned process group.

| Label / selection | Bound | Result | Wrapper seconds | Evidence |
|---|---:|---|---:|---|
| `canary`: `test_native_launch.py -k 'playbook_prescribes or release_digest_exception or extractor_reads_inline'` | 300 s | 4 passed, 109 deselected | 2.73 | [JSON](checks/canary.json), [log](checks/canary.log), [XML](checks/canary.xml), [diff](checks/canary.diff) |
| `command-policy`: complete `test_native_command_policy.py` | 900 s | 96 passed | 11.92 | [JSON](checks/command-policy.json), [log](checks/command-policy.log), [XML](checks/command-policy.xml), [diff](checks/command-policy.diff) |
| `schema-digest-cli`: complete `tests/test_schema_digest_cli.py` | 300 s | 4 passed | 9.92 | [JSON](checks/schema-digest-cli.json), [log](checks/schema-digest-cli.log), [XML](checks/schema-digest-cli.xml), [diff](checks/schema-digest-cli.diff) |
| `ci-budget`: all six files in the workflow's experimental-canary admission step | 900 s | 396 passed, 12 skipped | 22.59 | [JSON](checks/ci-budget.json), [log](checks/ci-budget.log), [XML](checks/ci-budget.xml), [diff](checks/ci-budget.diff) |
| `ci-native`: all 17 files in the workflow's native transport/shutdown step | 2400 s | 1017 passed, no skips | 1474.44 | [JSON](checks/ci-native.json), [log](checks/ci-native.log), [XML](checks/ci-native.xml), [diff](checks/ci-native.diff) |

Both complete groups use the exact file selections from
[the offline-canary job](../../.github/workflows/main.yaml). The focused canary
completed and its nonempty artifacts were checked before broader validation.
The command-policy suite includes exact policy rebuilding before launch,
rejection of added permission rules, and registered-spelling coverage. The
budget skips are existing parameter exclusions: four report "first audit has
no predecessor file" and eight report "audit identities are never reentered".
Every run reported zero failures/errors and one existing dateutil deprecation
warning. No local failed or superseded validation invocation is omitted; these
are all five invocations. The upstream failure remains recorded in issue 6547.

The long native run took 24 minutes 34 seconds locally, exceeding the earlier
CI timing estimate but remaining within its original 40-minute bound. Its
pytest-reported duration is 1473.16 seconds. No timing equivalence between
platforms is claimed.

## Preservation, review and handoff

Every receipt reports `inputs_unchanged=true`, `notes_preserved=true`,
`timed_out=false`, and `passed=true`. Notes preservation compares the before/after
status and permits only child-created bytecode directories, as the CI job does.
The original modified test is recorded in both statuses; no additional note
changes occurred during testing. This ledger and the evidence export were
created only after the final receipt completed.

After completion, a scoped process inspection found neither the owned launcher
PID 35277, pytest process/group 36566, nor another process naming this validation
environment or native basetemp; only the inspection itself matched. No heavy
validation process remains from this task, and no further test run is planned.

All 20 log/XML/JSON/diff files were copied byte-for-byte from the retained
`.temp/issue6547/checks/` originals into `checks/`; `diff -qr` reported no
differences. The exported directory occupies approximately 448 KiB on disk.
[SHA256SUMS](SHA256SUMS) records every exported artifact. Verify it from this
directory with `shasum -a 256 -c SHA256SUMS`.
Its SHA-256 is `81f0416d6781b36ec0d08a8fb267dca761e3c7d884b2535ede2d59777a0c89e5`.
Absolute local paths in receipts intentionally retain the original execution
identity; exported bytes have not been rewritten to simulate another run.

The separate read-only review of the frozen test and runner found no actionable
defect. Commit, PR update, and remote CI remain the lead's next steps; this
subagent performed no commit or push. The separate D128 successor-chain
integration with PR 6519 remains outside this repair: this base activates the
PR 6510 chain, and these tests do not establish a combined scanner approval.

The exported `.diff` files preserve Git patch context lines, including a single
space on otherwise blank context lines. A blanket staged whitespace check flags
those evidence bytes. They are retained unchanged to preserve their receipt
hashes; the staged whitespace check excludes only these five `.diff` artifacts.
