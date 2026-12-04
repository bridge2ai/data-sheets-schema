# Collect native CI evidence

Use the routed collector for full CI runs whose reviewed `.github/workflows/main.yaml` contains
`# ci-routing-evidence: 1`. Check out the exact source revision, install the project dependencies,
and supply the corresponding native registration and the completed build run ID. For example,

```sh
poetry run python -B scripts/adhoc/pack_native_ci_routed_v1.py \
  --checkout . --run-id "$BUILD_RUN" --registration "$REGISTRATION" --output "$EVIDENCE_DIR/ci.json"
```

The collector uses read-only GitHub API calls. A pull request also needs its large-files run
and the **actual tested two-parent merge commit** available in local Git. Use `--companion-run-id`,
`--pr-number` and `--tested-commit` to supply those identities explicitly. Obtain the merge SHA
from the recorded checkout of that run if the PR merge ref has advanced. Both workflow runs
must match the PR number and merge parents when GitHub supplies their associations. GitHub
can return an empty association list for closed PRs. In that case retain the original run's
checkout and companion-run provenance with the replay inputs. For offline replay,
use `--run-json` and `--jobs-json` for the build and the paired `--companion-run-json` and
`--companion-jobs-json` options for the PR companion. Save complete GitHub job pages, including
runner identity, attempt, URLs and steps. The collector checks relationships within supplied
records. Offline callers establish their provenance from the corresponding GitHub run.

The classifier is auxiliary to native registration. On the full PR route it must have classified
successfully with the report validation step skipped, or have been skipped without a runner for
a multi-file change. The successful aggregate records GitHub's event-time changed-file count in
a step name. The collector checks that this count exceeds one and falls within the possible
counts from the Git merge base to the PR head, allowing for GitHub's rename detection. On main and manual runs the classifier must be skipped without a
runner. Every required worker and the full aggregate must succeed in their owning workflow,
on the same reviewed source and at the matching workflow attempt. Live collection reads each
run's attempt-specific pages. A partial rerun that omits a full worker cannot supply native CI
evidence. Each PR build must also contain one skipped placeholder for the main-only schema
examples and one for the main-only native matrix. Report-only CI cannot produce native
admission evidence.

The collector checks the canonical version 2 evidence before publishing it. Choose one
verification mode.

- For CI evidence alone, supply the registration or all four explicit binding inputs shown in
  `--help`. The summary names the registration-bound or CLI-binding self-check it performed.
- For current authorization, supply all three files using `--registration`, `--review` and
  `--launch-word`. The checkout's validator checks the actual review and authorization against
  the CI evidence. Incomplete combinations are refused before collection.

Keep the run inputs and the collector summary alongside the private evidence.

For workflows predating routing, use their archived `pack_native_ci_v2_20261119.py` and the
reviewed historical checkout. Its source SHA-256 is
`687afe8ae18df2da9261a495f9bdc72244175af917bec8fafecb4375a6a7d836`.
Unknown routing versions require a reviewed collector for that version.
