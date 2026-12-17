# Releasing data-sheets-schema

Each published GitHub release is archived on Zenodo as a new version under the
concept DOI [10.5281/zenodo.13964135](https://doi.org/10.5281/zenodo.13964135),
by the workflow [`zenodo-release.yaml`](.github/workflows/zenodo-release.yaml)
and [`scripts/zenodo_release.py`](scripts/zenodo_release.py). Zenodo's own
GitHub switch stays **off** for this repository: it cannot attach to the record
that was uploaded by hand in 2024, so its first release would mint a second
concept DOI ([issue 7029](https://github.com/bridge2ai/data-sheets-schema/issues/7029)).

## Once, before the first release

A repository admin stores two secrets under
[Settings → Secrets and variables → Actions](https://github.com/bridge2ai/data-sheets-schema/settings/secrets/actions):

| Secret | Where the token comes from |
|---|---|
| `ZENODO_TOKEN` | [zenodo.org → Applications → New token](https://zenodo.org/account/settings/applications/tokens/new/), signed in as an owner of the Zenodo record; scopes `deposit:write` and `deposit:actions` |
| `ZENODO_SANDBOX_TOKEN` | the same page on [sandbox.zenodo.org](https://sandbox.zenodo.org/account/settings/applications/tokens/new/), for rehearsals |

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
prints the metadata without creating anything, on either Zenodo.

## Make the release

1. Check that `CITATION.cff` (`version`) and both schema entry points
   (`version` in `data_sheets_schema.yaml` and `data_sheets_schema_core.yaml`)
   carry the version you are releasing, with no `v` in front.
2. Open [Releases → Draft a new release](https://github.com/bridge2ai/data-sheets-schema/releases/new).
3. **Choose a tag**: type the version (for example `3.3.0`) and click
   **Create new tag**. **Target**: `main`. **Previous tag**: the last release.
4. **Release title**: the version. **Describe this release**: a short summary;
   add `Full changelog: https://github.com/bridge2ai/data-sheets-schema/compare/<previous>...<version>`
   if you want the whole history linked.
5. Leave **This is a pre-release** unticked (pre-releases are not archived) and
   tick **Set as latest release**.
6. Click **Publish release**. Saving a draft does nothing on Zenodo.

GitHub's guide: [Creating a release](https://docs.github.com/en/repositories/releasing-projects-on-github/managing-releases-in-a-repository#creating-a-release).

## After publishing

- [Actions](https://github.com/bridge2ai/data-sheets-schema/actions/workflows/zenodo-release.yaml):
  the run for the tag should be green. Its summary names the new version DOI.
- [doi.org/10.5281/zenodo.13964135](https://doi.org/10.5281/zenodo.13964135)
  should open the new version.
- If the run failed, do not delete the release or the tag. Fix the cause and run
  the workflow by hand with `ref` set to the tag and `dry_run` unticked; a draft
  left by the failed run is reused, and a version Zenodo already holds is skipped.

The PyPI workflow no longer runs on releases; it waits for a PyPI project and a
publishing credential ([issue 5737](https://github.com/bridge2ai/data-sheets-schema/issues/5737)).
