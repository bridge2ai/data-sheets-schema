# Compare the worker roster with the CI aggregate

Use this pilot to see when the build's upstream jobs have finished and how long
the named `test` job takes to report the same outcome. It runs on your machine
with the project's Python environment. The existing GitHub checks still govern
merges and native evidence collection. The PR large-file check runs separately.

```sh
poetry run python -m utils.ci_worker_verdict --run "$BUILD_RUN"
```

Save the live JSON while `actual_gate` is queued. Run the same command again
when the gate finishes. Compare the run ID, attempt and head before comparing
the two observations. `observed_at` records when the live read finished.
`workers_complete_at` records when GitHub marked the last upstream job complete.
`seconds_before_gate_completion` measures from that worker timestamp to the
end of the named gate. It includes both queue and execution time.

The pilot checks the exact job names for the build event, their run, attempt,
source revision, and GitHub job identities. A full build needs a result for
every worker and the expected event-specific skips. On a routed PR where
GitHub skipped classification, the Git diff must independently establish that
at least two files changed, including under possible rename detection. A partial
rerun with missing jobs is inconclusive. Report-only and cancelled builds have
no full-worker prediction. `pass` and `fail` describe the prediction, and
`comparison` records agreement with the named job once it finishes. The
command's exit status indicates whether it produced an observation.

Use a checkout containing the run's Git history. The pilot recognizes the
reviewed workflow files listed in the module. If the PR association is absent
from an archived run or both branches edited the workflow, pass the independently
preserved two-parent event merge SHA. For an archived comparison, save the
GitHub run object and the complete job list from that attempt.

```sh
poetry run python -m utils.ci_worker_verdict \
  --snapshot run.json jobs.json --tested-merge "$TESTED_MERGE_SHA"
```

Each observation covers one build attempt. For native evidence use the
[routed evidence collector](ci_routed_evidence.md).
