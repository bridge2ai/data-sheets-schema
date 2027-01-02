# CI test partitioning

## Pull-request report validation

When GitHub reports two or more changed files, full CI can start immediately.
The workflow skips the classifier before allocating a runner. A single changed
file or an unavailable or unusable count runs `Classify pull request`, which
compares the PR head with its merge base against the actual target branch.
The report profile covers an addition or edit to
`notes/phase3_diagnostic_pilot/README.md` as a regular, non-executable text
file. It checks the report blob and Git whitespace rules. All other changes
and uncertain comparisons use full CI. The classifier runs from the target
revision. Introducing it on a branch whose base lacks it therefore uses full CI.

The report profile runs the classifier and the PR large-file check. The full
`test` aggregate independently verifies the classifier result or its expected
skip, along with every required worker. Native launch admission uses the full
check roster, including `test`, of a push or manual run only (see
[Native cases on main and manual runs only](#native-cases-on-main-and-manual-runs-only-design-b-2026-12-06)).
The classifier is auxiliary routing evidence.
For a mixed PR, the successful aggregate records GitHub's event-time file count
in its step names so the evidence can be verified after the run.
Main pushes and manual dispatches skip the classifier and run the full profile.

For launch evidence, see [Collect native CI evidence](ci_routed_evidence.md).
To measure how long the final job waits after the workers finish, see the
[worker verdict pilot](ci_worker_verdict.md).

## Replacement signal controls (6454, 2026-11-29)

Both the 12-shard PR partition and the 8-shard main/manual partition exclude
every test in `tests/test_first_root_scope_replacement.py` from the ordinary
xdist workers. `DEDICATED_FILE_LANES` assigns the entire collected module,
including future tests, to `first-scoring-signals`. A step of the existing
`python-tests` job runs that lane only on shard 1, after ordinary pytest exits,
on every event. It collects only that module, with plugin autoload disabled and
`-p no:xdist`; unrelated test imports cannot start receiver threads in its
process. Failure fails shard 1 and the aggregate `test` check. The owner's
option-B decision (6461) replaces the standalone job without adding a check
name or changing the native launch roster.

The dedicated lane checks ambient threads immediately before and after each
test call. Linux requires `/proc/self/task` to contain only the main task and
fails closed if that evidence cannot be read. This permits the module's explicit
sender threads during their test calls while guarding the finalization tests
against a persistent receiver thread. Local non-Linux runs report the weaker
Python-thread check explicitly. Every collected case must pass setup, call and
teardown; selection, skip, xfail, or collection-only cannot satisfy the step.

The test step has a three-minute limit within the existing shard job budget.
Its separate `replacement-signals.xml` and `replacement-signals.log` files are
retained for 14 days in the shard-1 artifact. The common untouched-paths check
and artifact upload run even after failure. The replacement helper and its
test file remain byte-identical to their landed provenance; this change
isolates their signal semantics in the CI harness.

The offline diagnostic
`scripts/adhoc/reproduce_replacement_signal_race_6454_20261129.py` executes the
helper's exact nested `observe_interruptions` function with minimal closure
state and a controlled receiver-thread interleaving. Its subprocess timeout is
not a signal alarm. A no-race control and structured signal events distinguish
a confirmed stale pending snapshot from a platform that does not reproduce the
interleaving. It never invokes scoring or a model.

## Early feedback on playbook changes

From the repository root, run the playbook command-policy checks before pushing
changes to the shared playbook or its native command roster.

```sh
poetry run python -B scripts/adhoc/check_playbook_feedback.py
```

The offline canary runs the same four tests first and retains their JUnit report.
They check prescribed commands against the native policy, exercise the command
extractor, and verify that the release digest exception stays within its stated
scope, preserves the native fallback, and exposes unsupported prescriptions.
Its full native controls still run after a passing preflight. Once CI starts,
`gh pr checks --watch --fail-fast` reports a failed check as soon as GitHub
records its result. Use `gh pr checks` to see which checks are still pending.
A cancelled `test` is not a pass: `gh pr checks` exits 0 when the remaining
checks are cancelled, so confirm that `test` and `large-files` show pass
(#6571). A report-only PR skips `test` by design; there, confirm that
`Classify pull request` and `large-files` show pass.
For timing, run `python utils/ci_feedback_scorecard.py --since <UTC> --count 20`.
For an older sample, add `--until <UTC>` to bound the search by build creation
time. Both endpoints are inclusive. The scorecard records each attempt's route
and counts runner time from every attempt, including a failed classifier
followed by full CI or a retry that took a different route.

## Existing shard and case lanes

Full-profile pull requests run the collected PR suite, including corpus tests,
on twelve Python 3.12 shards. Main and manual runs use eight Python 3.12 shards
(D147, which replaced D81's eight and six) and one separate schema/example build. Three additional Python 3.12 jobs run the
complete offline canary, audit/finalization and evaluation suites alongside the
shards. Budget and native transport controls run once in the canary job, with
its own 60-minute job limit and existing test deadlines, rather than sharing
the time left after a full suite shard (#4466). Four more jobs each run one required long offline API case, with a
45-minute limit (#4517). Three run the SG2 root launches. Main and manual runs
also execute the native matrix: 64 cases (17 failure, 41 capacity, three
retention and the three long native public-path cases). Pull requests run no
native case (Design B, 2026-12-06).
Ordinary shards run under a 120-minute job limit on every event (D75's 45/60 minutes for PR and main/manual, raised to 60/80 by D159, to 90/120 for issue 6289, and to 120 on PRs too for issue 6467 on 2026-12-27).
There are 22 Python jobs on full-profile PRs (12 + 4 + 3 + 3)
and 82 on main/manual runs (8 + 4 + 3 + 3 + 64),
plus the aggregate `test` job. The aggregate
requires every applicable job to succeed; failure, cancellation or an unexpected
skip in any offline lane also fails it. When the whole run is cancelled, as
after a newer push to the PR, `test` is cancelled with it (#6571). Package metadata still permits Python
3.9 and newer; this CI configuration does not independently check compatibility
on other interpreters.

The offline jobs retain their existing pytest arguments and `PYTHONPATH`, full
checkout history, FAIRSCAPE submodule initialization and cached project setup.
They upload `budget.xml` and `native.xml` as `tests-py3.12-offline-canary`, and
`audit-controls.xml` and `evaluation-controls.xml` under separate
`tests-py3.12-offline-audit` and `tests-py3.12-offline-evaluation` artifacts, all
with the same 14-day retention. Core shard artifacts and the `pytest.xml` files used
for scheduling estimates are unchanged. Extra jobs add setup and runner demand;
compare complete PR/main timings and total runner time before claiming a speedup.

Each shard uses `-n logical --maxprocesses=4 --dist load --maxschedchunk=1`: up to four
workers on the standard public Linux runner, rather than the two physical
cores selected by `-n auto`. The subprocess coverage proof uses two workers with this scheduling policy and
both partition sizes. Every applicable collected occurrence remains included:
PRs omit the full stalled-admission test and all 64 native cases; the signal
module has its own isolated step on every event.

Within a shard, files with the largest estimated time per collected case run
first. A stable sort keeps the existing order within each file. Small xdist
scheduling chunks distribute those checks as workers become available, so a
single worker does not retain a long queue while the others finish. The timing
file still controls only scheduling, never collection or test outcomes.

Tests, schema/example builds and both documentation workflows share
`.github/actions/setup-project`. Poetry 2.4.3 has its own cached environment;
the project environment is keyed by exact Python version, runner architecture,
the lockfile, project metadata and setup action. Every job still installs the
current checkout on cache hits. A cold cache may take longer; use recorded
Actions timings to assess both cold and warm runs.

The workflow supplies `--ci-shard-timings=utils/ci_test_durations.json` to the
pytest partition plugin. It assigns the actual collected file set using
largest estimated durations first, placing each file on the least loaded
shard. Sorted file paths and shard indices break ties, so all xdist workers
produce the same assignment. Every ordinary test in a file remains together; the ten separately scheduled
API, SG2 and native public-path cases are removed by the explicit lane partition before file balancing.

The ordinary lane explicitly using this repository's
`utils/ci_test_durations.json` also loads its required sibling
`utils/ci_scheduling_estimates.json`. This separate document records conservative
scheduling estimates and their provenance without rewriting measured history.
Its schema version must be 1 and its `base_sha256` must match the exact measured
file bytes. Missing or malformed estimates, duplicate keys, invalid durations,
noncanonical paths, and a stale base digest refuse before tests run. Refresh the
measured file through the timing updater, then deliberately rederive or review
the estimates and rebind their digest; a refresh never silently approves them.

The estimates apply only in `--ci-lane=ordinary` with the repository timing path.
Unlaned sharding and custom timing files retain their standalone behavior.
Dedicated lanes forbid timing options and cannot activate these estimates.
No workflow change or additional timing authority is implicit in other modes.

### Full stalled-admission coverage (issues 6453, 6458, 6461)

The workflow explicitly passes `--ci-event` to the ordinary lane. On pull
requests it omits only
`tests/test_native_admission_failure.py::test_shared_engine_stalled_admission_publishes_and_stops_timing_full_shared_path`.
Main (`push`) and manual (`workflow_dispatch`) runs include that restored full
test once, with its existing thread watchdog. The focused fast test remains
ordinary on every event. The full node must be collected exactly once before
the event filter applies; a missing or duplicated target refuses collection.
Standalone runs without an event retain the original selection behavior.

The owner chose option B in issue 6461, so this test has no dedicated matrix
case and introduces no new CI check name. On main/manual, existing ordinary
shard 1 is reserved for its physical admission-test file. The other files are
balanced across shards 2 through 8. This avoids assigning a queue of unrelated
work beside the long test. Its file receives a conservative minimum 6,000-second
(100-minute) scheduling estimate in this event policy; a larger recorded weight
is retained. The isolated signal step shares this same shard-1 job and has a
180-second limit. With the current weights, 6,000 + 180 = 6,180 seconds
(103 minutes) leaves 1,020 seconds (17 minutes) of the 120-minute job budget
for setup, collection, cleanup, artifacts and variation. The observed CI call times
were 3,410, 3,562 and 4,994 seconds (57–83 minutes). The estimate is not a new
measurement or a runtime guarantee; actual main/manual CI remains the check
of completion under runner load. Historical timing and bound-overlay files
are unchanged. PR balancing retains their existing weights.

The observed 3,410–4,994 seconds cover the full test's call, not every case or
the entire job. Adding the signal step's 180-second bound gives 3,590–5,174
seconds before setup, the other admission cases and finishing work. The
6,000-second file estimate is the more conservative planning basis. On PR,
the full admission test is absent; the isolated step consumes at most three
minutes of the 120-minute shard-1 budget, leaving at most 117 minutes
for ordinary tests and all other work before measured setup is subtracted.
Actual collection receipts report shard-1 ordinary estimates separately from
elapsed-time limits. Four-worker case-second averages are not runtime bounds.

Completed main run `46260321535` at `228960019` provides a setup reference:
shard-1 job `141338260692` started at `2026-11-29T13:52:49Z`, and ordinary
pytest started at `13:53:13Z`, a 24-second interval including checkout,
submodule and environment setup. Across its eight ordinary shards the
intervals were 23–29 seconds. The maximum observed setup across that run and
PR references `46310065159` and `46326228072` is 40 seconds. Using that larger
reference, the current main/manual planning sum is 6,000 + 180 + 40 = 6,220
seconds (103m40s), leaving 980 seconds (16m20s). The corresponding PR allowance
for ordinary work and finishing overhead is 5,400 - 180 - 40 = 5,180 seconds
(86m20s). Historical setup is not a cold-cache bound or evidence that the newly
combined job has completed. Collection, cleanup, artifact upload and runner
variation must fit within the remainder. These PR figures use the 90-minute PR
limit of that date; since 2026-12-27 the PR limit is 120 minutes, which adds
1,800 seconds to the PR allowance.

On PR reference `46326228072` at `4c866d548`, shard 1 used 29 seconds before
ordinary pytest, 2,307 seconds for ordinary pytest and 15 seconds for the
isolated signal step; the complete job took 2,354 seconds (39m14s). The merged
collection changes ordinary membership, so that observation is a reference,
not a measured result for this merge. Issue 6467's separate near-limit
Bash-prescribed denial case remains outside this reconciliation's scope.

`scripts/adhoc/audit_stalled_admission_lanes_6458_20261129.py` collects the actual
suite and checks event ownership as a multiset, including repeated node-label
occurrences. Its receipt shows fast/full counts of 1/0 on PR and 1/1 on
main/manual, the reserved shard's membership, estimated loads of the remaining
shards, and the unchanged native required-check roster. The existing three
`native-public-long` cases remain main/manual-only. The aggregate `test` job
still requires that matrix to succeed on main/manual and to be skipped on PR,
retaining repair 1's issue 6462 fix. Since Design B (2026-12-06) its dated copy
`scripts/adhoc/audit_stalled_admission_lanes_6458_20261206.py` checks the
current ownership, with every native case in that matrix (64 since #6615); the 20261129 audit
is kept as the historical record.

Timings are scheduling hints. They cannot select or omit tests. Newly collected
files use the median duration of known collected files (one second if none are
known), and entries for removed files are ignored. Malformed explicitly supplied
timing data produces a pytest usage error. Without the timing option, the
existing SHA-256 file partition remains available.

The first timing snapshot comes from successful run
[35009501429](https://github.com/bridge2ai/data-sheets-schema/actions/runs/35009501429)
at `893e9e941d3ea860c3c0f8861cc1ba64432dd4ae`: 4,964 recorded cases in 277 files.
Recorded case times sum to 887.1, 471.5, 999.5 and 431.2 seconds under the hash
partition, compared with approximately 697.3 seconds per weighted shard.
These are estimates of test work, not wall-clock predictions; fixture reuse,
runner load and changed tests can affect the actual result.

The latest complete refresh uses successful PR run
[42916359440](https://github.com/bridge2ai/data-sheets-schema/actions/runs/42916359440)
at `6792947ea6558d10c85106065b023cb57838835a`: all eight ordinary-shard
JUnit artifacts, with 23,270 testcase occurrences in 676 files (23,222 passes
and 48 skips). The two PR5808 readiness files are included in the measurements;
the base main checkout has 674 of these measured files. Obsolete entries are
ignored by the scheduler, and genuinely new collected files retain its median
fallback. The dedicated cases stay in their lanes.

The [refresh helper](../scripts/adhoc/refresh_ci_timings_42916359440_20261111.py)
uses the existing updater and preserves the prior weights and provenance. Its
new source block distinguishes locally computed XML hashes from API-reported
archive digests. Replaying this run's measured work with the previous weights
assigns approximately 4,514–8,125 case-seconds per PR shard; the refreshed
assignment is approximately 6,390 per shard. These sums overlap across workers
and do not predict wall time. A subsequent CI run must establish the observed
effect on completion time. Shard counts, test collection and required checks
are unchanged.

The November 4 snapshot uses PR run
[41438863804](https://github.com/bridge2ai/data-sheets-schema/actions/runs/41438863804)
at `80fbca8b746ac411bbe96ea9de8543a6f3a7b821`: 21,882 ordinary testcase
occurrences in 607 files. Five shards supplied completed JUnit files. Shard 4
was cancelled at the job deadline with 3,975 passes, 11 skips and one case
without a completed result. Its available timings are estimates from consecutive
result timestamps on each worker, including setup, prior teardown and scheduling
delay. The one unfinished case uses its completed local JUnit duration, 200.986
seconds; `source.supplement` identifies that case and hashes both supplemental
inputs. This mixed snapshot is not evidence that the cancelled CI run passed.

The [round-8 refresh helper](../scripts/adhoc/refresh_pr5212_ci_timings_20261102.py)
checks each input's node multiset against the plugin's old partition and passes
the observations through the unchanged timing updater. It adds 32 previously
unweighted files and retains any unmeasured old entries. The resulting six-way
partition has about 6,408 case-seconds per shard; the four-way partition has
about 9,612. These totals overlap across four workers. A simple scheduling model
with an empirical startup/overhead allowance projects about 29.4 and 42.8 minutes
respectively, below 80% of the existing limits. These are estimates, particularly
for the incomplete shard; subsequent CI must establish actual completion times.
The [collection checker](../scripts/adhoc/check_pr5212_ci_partition_20261102.py)
verifies both real layouts without executing full shards. Tests, lanes, deadlines
and the partition algorithm are unchanged.

The preceding snapshot comes from successful main run
[41148135309](https://github.com/bridge2ai/data-sheets-schema/actions/runs/41148135309)
at `4c07980399d47d77b64c9f2bff7a50bfc5cc6ddf`: 20,801 testcase occurrences in
575 files, including 51 files absent from the previous snapshot. Recorded case
times sum to 27,148.941 seconds. The four core XML hashes, saved archive digests,
run provenance and occurrence counts are recorded in the
[refresh evidence](../notes/ci_timing_refresh_2026-10-31/timing-refresh.json).
Report admission now has a 2,697.097-second weight, and the API-runner weight is
2,988.490 seconds. For the collected main ordinary lane, the refreshed assignment
estimates about 6,787.2 case-seconds per four-way shard or 4,524.8 per six-way
shard. These are scheduling estimates, not wall-time predictions. The
[offline comparison](../notes/ci_timing_refresh_2026-10-31/README.md) also adds
the ten v5 test files from #5364 using the median fallback. Tests, lane boundaries,
deadlines and gates are unchanged; CI runtime improvement remains unmeasured.

An earlier snapshot comes from successful run
[38158491197](https://github.com/bridge2ai/data-sheets-schema/actions/runs/38158491197)
at `df2aa6c663c8d5712e3bd51885a6806f00982d79`: 18,848 testcase occurrences in
524 files, including 243 files absent from the previous snapshot. One legitimate
parameter-label collision contributes both occurrences and both durations. The
four core artifact hashes and source provenance are recorded in the
[refresh evidence](../notes/agent_performance_2026-10-12/timing-refresh.json).
Recorded case times sum to 22,354.104 seconds. The six-shard weighted assignment
estimates about 3,726 case seconds per shard; these totals overlap across workers
and are not wall-clock predictions. Tests added or changed after this run may
have different costs. The prior 5,209-case/281-file snapshot and earlier optimization
are documented in the [dated review](../notes/ci_efficiency_review_2026-09-15.md).

To update after a successful run, download all of that run's shard artifacts for a
single Python version into a fresh directory. Verify the completed run, commit,
interpreter and complete artifact roster against GitHub's metadata, and retain
the archive/XML hashes with the refresh evidence. For example:

```sh
gh run download 35009501429 --repo bridge2ai/data-sheets-schema \
  --dir /tmp/d4d-ci-timing-snapshot
python utils/update_ci_shard_timings.py /tmp/d4d-ci-timing-snapshot \
  --run-id 35009501429 --commit 893e9e941d3ea860c3c0f8861cc1ba64432dd4ae
```

The updater maps JUnit class names to repository test files, retains artifact
hashes and the supplied source run identity, and refuses failed or unmappable
cases. Parameterized cases can share a JUnit label within one artifact; each
occurrence contributes its recorded time and counts toward `source.test_cases`
(#5020). A label appearing in different artifacts, repeated resolved input paths,
or copied XML bytes is rejected. Do not deduplicate or rename downloaded records.

The run ID and commit arguments are caller-supplied labels, not authentication.
Duplicate checks do not detect disjoint XML files mixed from different runs or
interpreters, so the external provenance check above remains necessary. Offline
lane XML is retained separately and is not included in this core refresh: the
updater reads only files named `pytest.xml`.

Review and commit the resulting timing snapshot. Refreshing it is optional for
new tests; coverage never depends on a timing entry.


## Required long API, SG2 and native cases

The workflow opts into `--ci-lane=ordinary` for the existing shards and a
dedicated lane for each long offline API, SG2 and native case. One worker,
`native-capacity-05`, measures collection from the modules that own every
dedicated case and file lane, including the signal tests
(`--ci-collect-dedicated-modules`, PR 6609). Since Design B (2026-12-06) that
lane runs only on push and manual runs, so its push and manual evidence now
comes from this restricted collection rather than from collecting the whole
`tests` directory. The other workers collect the full `tests` directory.
Applying the option to other lanes is a separate change.
`utils.pytest_shard.API_CASE_LANES` is the single exact node roster for dispatch,
portable completed capture, regated report, and default-layout completion.
`DEDICATED_CASE_LANES` combines that roster with `SG2_CASE_LANES` and
`NATIVE_CASE_LANES` (public-path, failure, capacity and retention cases).
`partition_lanes` requires each exact node once before returning singleton
case lanes and the complete ordinary complement. A missing, renamed or repeated dedicated
target fails collection. Ordinary parameter IDs may collide: every occurrence
is retained, with its original order and one owning shard, and coverage is
compared as a multiset rather than a mapping. Newly added tests stay ordinary automatically, including
new tests in the same API file. Timing data cannot select or omit a case.

No `--ci-lane` means the original full/default or file-sharded behavior. The
ordinary lane requires a shard; dedicated lanes forbid shard/timing flags and
multiple workers. Each dedicated case must pass setup, call and teardown without
skip or xfail (including non-strict XPASS). Collection alone cannot pass a case
lane. The existing skip and failure behavior of ordinary tests is unchanged.

Dedicated jobs preserve checkout history, submodule setup, the Python 3.12 project
environment and bytecode prefix. They retain JUnit plus streamed text output in
separate `tests-py3.12-api-<lane>`, `-sg2-<lane>` and `-native-<lane>` artifacts for 14 days, even when a failed test
does not complete JUnit. A hard runner cancellation can still prevent upload.
The aggregate requires the API and SG2 matrices to succeed on full-profile PRs,
main and manual runs, and the native matrix to succeed on main and manual runs
and to be skipped on PRs. The schema/example build and the native matrix run on
main and manual events. See
[Existing shard and case lanes](#existing-shard-and-case-lanes) for the worker totals.

## Native cases (#6191, 2026-11-13)

`NATIVE_FAILURE_CASE_LANES` isolates all seventeen cases in
`tests/test_native_shared_execution_failure.py` as `native-failure-01` through
`native-failure-17`. Each builds the expensive native fixture.
`NATIVE_CASE_LANES` puts the three public-path cases first, then these failure
cases and the capacity cases below, in the existing `native-public-completion` matrix. Display names are
`Python 3.12 / native case <lane>` and match the v2 launch-evidence roster.
The aggregate dependency list and its exhaustive truth-table size are unchanged.
Design B (2026-12-06, next section) later moved these cases into the
main/manual-only `native-public-long` matrix and removed that job.
The failure file has no ordinary cases; its retained historical weight is ignored
by ordinary partitioning. Isolation does not fix failures within those tests.

Run 43536007079 (2026-11-14) has 100 ordinary-shard JUnit cases over 120 seconds.
`NATIVE_CAPACITY_CASE_LANES` moves all 33 native runtime cases in that population
to `native-capacity-01` through `native-capacity-33`. It also moves the three
public retention cases from cancelled shard 6 to `native-retention-stable`,
`native-retention-changing` and `native-retention-final-floor`. That shard has no
completed JUnit, so those three are not counted as measured cases. Its public
retention path was the reported timeout tail after module isolation made it run.
Lanes `native-capacity-01` to `native-capacity-04` ran version 1 launch tests in
`tests/test_native_execution.py`; they were dropped when the owner retired that
launch on 2026-12-07 (#6615), and the other lane names were kept.

The remaining 67 measured slow cases stay ordinary: native scanner fixtures
have no runtime freshness window; the non-native cases' owning shards completed
within the 45-minute budget. Keeping their files together preserves module
fixture reuse. Their durations remain file scheduling hints, with no guarantee
of future runner wall time. The inventory script
`scripts/adhoc/audit_ci_capacity_20261114.py` records each case, shard, measured
duration and disposition from the downloaded XML. Dedicated lane isolation
adds runner jobs and setup overhead in exchange for removing competing workers.
The aggregate job dependencies and all deadlines remain unchanged.

The successful ordinary shards of that run (2, 3, 4, 5, 7, 9, 11 and 12) provide
a partial timing refresh. Failed shards 1, 8 and 10, cancelled shard 6, and all
dedicated cases are excluded. The unchanged updater consumes filtered XML;
lossless compressed originals in `tests/fixtures/ci_timings/43536007079` allow
the test contract to reconstruct the measured layer independently. The previous
full map, all historical provenance and unmeasured file weights are retained.
This is evidence from successful shards of an overall failed run.

`NATIVE_PUBLIC_CASE_LANES` names three tests that each drive one complete
synthetic native launch: capture, guard preparation, admission, reservation,
dispatch and the completion gates. In ordinary shards beside xdist workers they
missed the 900-second capture-to-reservation window (the 1,200-second maximum
capture age less the 300-second margin) and starved their shard: shard 4 of run
43394245660 was cancelled at 45.4 minutes. Alone on
the lead's macOS host at load average 31, capture to reservation took 246 s and
the whole test 512 s. Each case now runs in its own job and one process, like
the API and SG2 cases. Their files' other tests stay in the ordinary shards;
the partial timing refresh updates successful ordinary remainders. Files absent
from its successful shards keep their previous estimates until remeasured.

This change responds to the actual 45-minute PR shard timeout in run37452512623.
All four cases passed concurrently in manual run37452622408; their per-test times
must not be added as wall time. The longest observed case took about 36 minutes,
so isolation reduces job competition without guaranteeing success under any
runner load. Test bodies, runtime deadlines and scientific/provider settings are
unchanged. Validate actual subsequent CI before claiming a speedup or completion.

## Native cases on main and manual runs only (Design B, 2026-12-06)

Pull requests no longer run the native failure, capacity and retention
cases. The `native-public-completion` job is gone; its lanes, in their previous
order, now open the `native-public-long` matrix, followed by the three long
public-path cases. That job keeps its `github.event_name != 'pull_request'`
condition, so all native cases (64 since #6615) run on push to main and on manual
(`workflow_dispatch`) runs only. Its timeout depends on the case: 300 minutes
for the three `native-public-*` cases (240 before #6634; see #6477) and 60 minutes for the others. On a
full-profile PR the native matrix appears as one skipped job, and the run has 22
Python jobs besides the classifier and `test`. The aggregate's `LONG_NATIVE_RESULT` covers all of them:
skipped on PRs, success on main and manual runs.

A native regression in a PR is caught by the push run after merge. For native
signal before merge, a reviewer can ask for a manual run on the PR branch,
which runs the full main/manual roster.

Native launch CI evidence must come from a push run on main or a
`workflow_dispatch` run on a branch whose tested commit is the source commit.
On those runs the `native-capacity-05` result comes from the
restricted collection described under
[Required long API, SG2 and native cases](#required-long-api-sg2-and-native-cases).
`required_checks('pull_request')` omits every native case name, so it still
matches what a PR run produces, and admission refuses `pull_request` evidence
before checking its roster. Since #6615 (2026-12-07) the push and manual
rosters omit `native-capacity-01` to `native-capacity-04`, and the collection
canary moved from `native-capacity-02` to `native-capacity-05` (a workflow
edit). #6615 dropped the four names inside `required_checks`; #6619 then
removed them from `_COMMON_CHECKS` itself and from the specificity scanner's
v3 copy of that statement, so `required_checks` no longer filters them.
`_LONG_CHECKS` is unchanged. The dated ownership audits
`audit_stalled_admission_lanes_6458_20261206.py` and
`audit_replacement_signal_partition_6454_20261206.py` compare module shape
against their own base, so after #6619 their source-shape check reports a
difference; the roster test, which derives check names from the workflow, is
the current check.

## SG2 isolation and #5213 CI refresh (2026-11-05)

Three additional 45-minute jobs select exactly `sg2-none`, `sg2-conventional`
and `sg2-explicit`. Each runs one root-launch registration case, subject to the
same no-skip/no-xfail/no-collection-only outcome gate as the API lanes. Their
`tests-py3.12-sg2-<lane>` artifacts retain JUnit and streamed output for 14 days.
The aggregate requires both dedicated matrices. That refresh left the ordinary
shards and their limits unchanged; the current numbers are under "Existing shard
and case lanes".

`refresh_5213_weights_ci_20261105.py` uses retained run 41990198212 artifacts.
Of 25 local-override files, 18 have CI JUnit sums (the lead's 14 counted only
files whose previous weights exceeded one second). Seven unmeasured files use
local time times 2.1033. Registration first subtracts its three original local
SG2 durations because these cases now have dedicated jobs. All 635 other weights
and historical provenance remain unchanged. The new provenance records input
hashes and every before/after value. These estimates do not turn the cancelled
shard into successful-run evidence. Predict ordinary loads as case-seconds / 4;
use 0.92 for the historical main-weight sensitivity and do not multiply newly
CI-measured or already-scaled weights by 2.1 again. Single-case duration and
setup/scheduling overhead can dominate that idealized average.
