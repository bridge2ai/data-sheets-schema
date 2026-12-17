# Releasing data-sheets-schema

Each GitHub release is archived on Zenodo as a new version under the concept DOI
[10.5281/zenodo.13964135](https://doi.org/10.5281/zenodo.13964135), by the
workflow [`zenodo-release.yaml`](.github/workflows/zenodo-release.yaml) and
[`scripts/zenodo_release.py`](scripts/zenodo_release.py). Zenodo's own GitHub
switch stays **off** for this repository: it cannot attach to the record that was
uploaded by hand in 2024, so its first release would mint a second concept DOI
([issue 7029](https://github.com/bridge2ai/data-sheets-schema/issues/7029)).

## Once, before the first release

A repository admin does the following.

1. **Environment.** In [Settings → Environments → New environment](https://github.com/bridge2ai/data-sheets-schema/settings/environments/new),
   create an environment named `zenodo`. Under **Deployment branches and tags**
   choose **Selected branches and tags** and add two rules: branch `main` and
   tag `*.*.*`. Only runs from `main` or from a version tag can then use it.
2. **Production token.** On [zenodo.org → Applications → New token](https://zenodo.org/account/settings/applications/tokens/new/),
   signed in as an owner of the Zenodo record, make a token with the scopes
   `deposit:write` and `deposit:actions`. Store it in the `zenodo` environment
   (**Add environment secret**) as `ZENODO_TOKEN`. Do not store it as a
   repository secret: a workflow on any branch can read those
   ([issue 7089](https://github.com/bridge2ai/data-sheets-schema/issues/7089)).
3. **Sandbox token.** Make the same kind of token on
   [sandbox.zenodo.org](https://sandbox.zenodo.org/account/settings/applications/tokens/new/)
   and store it under [Settings → Secrets and variables → Actions](https://github.com/bridge2ai/data-sheets-schema/settings/secrets/actions/new)
   as the repository secret `ZENODO_SANDBOX_TOKEN`.

Every run of the workflow uses the `zenodo` environment, so start manual runs
from `main` (the **Use workflow from** menu), whatever `ref` they archive.

## Rehearse on the Zenodo sandbox

1. On [sandbox.zenodo.org](https://sandbox.zenodo.org/uploads/new), publish a
   stand-in record by hand (any small file, resource type Software). Its
   "all versions" DOI (`10.5072/zenodo.N`) plays the part of the real concept DOI.
2. In [Actions → Archive release on Zenodo → Run workflow](https://github.com/bridge2ai/data-sheets-schema/actions/workflows/zenodo-release.yaml),
   set `ref` to `main`, untick `dry_run`, tick `sandbox`, and put the stand-in's
   DOI in `concept_doi`.
3. The run should end with "archived on Zenodo", and the stand-in record should
   show the new version with the source archive and the metadata from
   `CITATION.cff`.

A run with `dry_run` ticked (the default) checks the token and the versions and
prints the metadata without creating anything, on either Zenodo. If the token is
missing, the dry run fails rather than skipping the check.

## Make the release

1. Check that `CITATION.cff` (`version`) and both schema entry points
   (`version` in `data_sheets_schema.yaml` and `data_sheets_schema_core.yaml`)
   carry the version you are releasing, with no `v` in front, and that it is
   higher than the last version on Zenodo (a lower one is refused).
2. Open [Releases → Draft a new release](https://github.com/bridge2ai/data-sheets-schema/releases/new).
3. **Choose a tag**: type the version (for example `3.3.0`) and click
   **Create new tag**. **Target**: `main`. **Previous tag**: the last release.
4. **Release title**: the version. **Describe this release**: a short summary;
   add `Full changelog: https://github.com/bridge2ai/data-sheets-schema/compare/<previous>...<version>`
   if you want the whole history linked. The Zenodo description is the
   `abstract` in `CITATION.cff`, not these notes.
5. Leave **This is a pre-release** unticked and tick **Set as latest release**.
6. Click **Publish release**.

GitHub's guide: [Creating a release](https://docs.github.com/en/repositories/releasing-projects-on-github/managing-releases-in-a-repository#creating-a-release).

What starts the workflow: publishing a release, or later changing a pre-release
into a full release. Saving a draft, publishing a pre-release and editing a
published release do not. Runs go one at a time; if three releases are published
in quick succession, the waiting run can be cancelled by the third, so check each
tag was archived and run any missed one by hand (below).

## After publishing

- [Actions](https://github.com/bridge2ai/data-sheets-schema/actions/workflows/zenodo-release.yaml):
  the run for the tag should be green. Its summary names the new version DOI.
- [doi.org/10.5281/zenodo.13964135](https://doi.org/10.5281/zenodo.13964135)
  should open the new version.

## If the run failed

Do not delete the release or the tag. The log names the step that stopped.

- **Something outside the tagged files** (a missing or wrong token, a Zenodo
  outage, a timeout, the concept DOI not yet showing the new version): fix it,
  then run the workflow by hand from `main` with `ref` set to the tag and
  `dry_run` unticked. A draft the failed run left on Zenodo is reused if it
  holds only the previous version's files or this archive; a version Zenodo
  already holds is skipped. If the run stops because a draft holds other files,
  that draft is someone's own work in progress on Zenodo: finish or discard it
  there first. If the run published but stopped because the concept DOI did
  not yet open the new version, wait an hour and check
  [doi.org](https://doi.org/10.5281/zenodo.13964135) before re-running; Zenodo
  may only have been slow to update.
- **Something inside the tagged files** (the versions disagree, `CITATION.cff`
  has no abstract or no authors): a re-run reads the same files and fails the
  same way. Fix it on `main` and make a new release with the next version.
  Mark the failed one as a pre-release or add a note to it, so readers know it
  was not archived.
- **The concept DOI**: the workflow reads it from `CITATION.cff` at the tag. A
  manual run can give it in `concept_doi` instead.

The PyPI workflow no longer runs on releases; it waits for a PyPI project and a
publishing credential ([issue 5737](https://github.com/bridge2ai/data-sheets-schema/issues/5737)).
