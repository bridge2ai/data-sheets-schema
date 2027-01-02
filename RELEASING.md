# Releasing data-sheets-schema

Each GitHub release is archived on Zenodo as a new version under the concept DOI
[10.5281/zenodo.13964135](https://doi.org/10.5281/zenodo.13964135), by the
workflow [`zenodo-release.yaml`](.github/workflows/zenodo-release.yaml) and
[`scripts/zenodo_release.py`](scripts/zenodo_release.py). Zenodo's own GitHub
switch stays **off** for this repository: it cannot attach to the record that was
uploaded by hand in 2024, so its first release would mint a second concept DOI
([issue 7029](https://github.com/bridge2ai/data-sheets-schema/issues/7029)).

The archive leaves out documents that belong to others and files that hold full,
or nearly full, copies of them, because the record's license does not cover them. The paths are in
[`.github/zenodo-archive-leave-out.txt`](.github/zenodo-archive-leave-out.txt)
([issue 7272](https://github.com/bridge2ai/data-sheets-schema/issues/7272)).
GitHub's own "Source code" downloads of a release still hold everything.

## Once, before the first release

A repository admin does the following.

1. **Environment.** In [Settings → Environments → New environment](https://github.com/bridge2ai/data-sheets-schema/settings/environments/new),
   create an environment named `zenodo`.
   - Tick **Required reviewers** and add the maintainers who approve releases.
     Leave **Prevent self-review** unticked if the person releasing may approve
     their own run.
   - Under **Deployment branches and tags** choose **Selected branches and
     tags** and add two rules: branch `main` and tag `*.*.*`.

   The branch and tag rules limit which refs can use the environment, not who:
   anyone who can push to `main` or create a version tag could otherwise run a
   changed workflow there and read its secret. The reviewers close that
   ([issues 7089 and 7102](https://github.com/bridge2ai/data-sheets-schema/issues/7102)).
2. **Production token.** On [zenodo.org → Applications → New token](https://zenodo.org/account/settings/applications/tokens/new/),
   signed in as an owner of the Zenodo record, make a token with the scopes
   `deposit:write` and `deposit:actions`. Store it in the `zenodo` environment
   (**Add environment secret**) as `ZENODO_PRODUCTION_TOKEN`. Keep no
   zenodo.org token among the [repository secrets](https://github.com/bridge2ai/data-sheets-schema/settings/secrets/actions)
   (delete any there): a workflow on any branch can read those. The workflow
   reads only the environment secret's name, so a repository secret is never
   used in its place ([issue 7101](https://github.com/bridge2ai/data-sheets-schema/issues/7101)).
3. **Sandbox token.** Make the same kind of token on
   [sandbox.zenodo.org](https://sandbox.zenodo.org/account/settings/applications/tokens/new/)
   and store it under [Settings → Secrets and variables → Actions](https://github.com/bridge2ai/data-sheets-schema/settings/secrets/actions/new)
   as the repository secret `ZENODO_SANDBOX_TOKEN`.

Every run of the workflow uses the `zenodo` environment, so start manual runs
from `main` (the **Use workflow from** menu), whatever `ref` they archive. Each
run waits until a reviewer approves it: open the run and click **Review
deployments**, tick `zenodo` and **Approve and deploy**.

## Rehearse on the Zenodo sandbox

1. On [sandbox.zenodo.org](https://sandbox.zenodo.org/uploads/new), publish a
   stand-in record by hand: any small file, resource type Software, and what the
   real record carries that the run writes back
   ([issue 7159](https://github.com/bridge2ai/data-sheets-schema/issues/7159)):
   - its licence (MIT License);
   - its software fields: the repository URL and the development status
     (Active), stored as `code:codeRepository` and `code:developmentStatus`;
   - its funding, entered as the real record enters it (on 2026-12-19, a funder
     and an award number typed in, not an award chosen from Zenodo's list).

   Or recreate the stand-in from the real record's metadata. The stand-in used
   on 2026-12-19 has the funding but another licence and no software fields, so
   edit it to match, or make a new one, before the next rehearsal. The
   stand-in's "all versions" DOI (`10.5072/zenodo.N`) plays the part of the
   real concept DOI.
2. In [Actions → Archive release on Zenodo → Run workflow](https://github.com/bridge2ai/data-sheets-schema/actions/workflows/zenodo-release.yaml),
   set `ref` to `main`, untick `dry_run`, tick `sandbox`, and put the stand-in's
   DOI in `concept_doi`.
3. The run should end with "archived on Zenodo", and the stand-in record should
   show the new version with the source archive, the metadata from
   `CITATION.cff`, and the stand-in's licence, software fields and funding.

The run writes the funding through Zenodo's records API after the rest of the
metadata, because the deposit API refuses an award typed in by hand
([issue 7155](https://github.com/bridge2ai/data-sheets-schema/issues/7155)).
That write sends the draft's whole metadata and custom fields back, each licence,
development status and other entry chosen from a list by its id alone. A
rehearsal against a bare stand-in (another licence, no software fields) does not
show that Zenodo takes the real record's licence and development status back in
that form, or that they come through the write unchanged: the first production
release would be the first run to try it. If Zenodo refused them there, the run
would stop before publishing and leave a draft (see "If the run failed" below).
Before publishing, every run, with funding to write or without, reads the draft
back and compares it with the published latest version: its licence, access and
custom fields must be the latest version's and its funding the latest version's
(or none). On any difference it stops and leaves the draft
([issues 7161 and 7162](https://github.com/bridge2ai/data-sheets-schema/issues/7161)).

A run with `dry_run` ticked (the default) checks the token and the versions and
prints the metadata without creating anything, on either Zenodo. If the token is
missing, the dry run fails rather than skipping the check. When `ref` is a
version tag (digits and dots, such as `3.3.0`), the tag is compared with the
versions as a release would compare it; any other ref is not. A dry run shows
that the token can read the record, but not that it has the `deposit:actions`
scope, which only opening a draft would show. It prints the funding a real run
would write, but only a real run shows that Zenodo accepts it. Like a real run,
it stops if an edit of the latest version is open on Zenodo (see "If the run
failed"); a local dry run without a token cannot see one, and says so.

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
published release do not. The run then waits for a reviewer's approval.

Publish one release at a time and wait for its run to finish. Runs go one at a
time, and a run still waiting is cancelled when a third starts. A version missed
that way cannot be archived afterwards: once a later version is on Zenodo, the
workflow refuses an older one, because the concept DOI always opens the version
published last ([issue 7103](https://github.com/bridge2ai/data-sheets-schema/issues/7103)).
Its content is in the later versions.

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
  holds only the previous version's files or this archive and nobody changed
  its title, creators, version or funding; a version Zenodo already holds is
  skipped.

  What a reused draft gets overwritten with
  ([issue 7162](https://github.com/bridge2ai/data-sheets-schema/issues/7162)):
  its licence, access, custom fields (such as the repository URL and the
  development status) and related identifiers are replaced by the latest
  version's, with this release's source tree link in place of the earlier one,
  whatever the draft holds; the log names each of these fields that the draft
  held differently ("The draft does not hold the latest version's ..."). An
  earlier run that stopped part way can leave a draft with less than the latest
  version ([issue 7158](https://github.com/bridge2ai/data-sheets-schema/issues/7158)),
  and these fields go out in the deposit API's metadata write, which replaces
  the draft's metadata as a whole on every run, so taking them from the draft
  would publish whatever it lost. Funding is treated differently
  ([issue 7151](https://github.com/bridge2ai/data-sheets-schema/issues/7151)):
  it is written in a separate step, through the records API, and a draft that
  holds funding other than the latest version's or none was changed on Zenodo
  or by a funding write that Zenodo saved only in part, so the run leaves that
  draft alone for someone to look at rather than overwrite it.

  If the run stopped at "reading the draft before writing its funding",
  "writing the funding through the records API" or "reading the draft after
  writing its funding" (each names issue 7155), at "reading the draft before
  publishing it" (issue 7161), or because the draft "does not carry what the
  latest version carries" (issues 7161 and 7162), nothing was published, and
  the draft holds this release's archive and metadata, perhaps without its
  funding. Run it again once: the rerun uploads the archive and
  writes the metadata again, with the licence, access, custom fields and related
  identifiers taken from the latest version and not from the draft, and then the
  funding. If it stops at the same step again, do not run it again: discard the
  draft on Zenodo and report it. If the message says that a rerun would not set
  some part of the draft again (the funding write also changed its pids, parent,
  file order, or media files setting or order), discard the draft on Zenodo
  before running again; a change to the parent record is shared by every
  version, so report that too.

  For some latest versions a rerun cannot help, because every run stops at the
  same step: one that the deposit API's legacy format, in which the metadata is
  written, cannot carry back whole (no licence, or a licence with no legacy id,
  several licences, custom fields under `journal:`, `imprint:`, `meeting:`,
  `thesis:`, `legacy:` or `part_of:`, a restricted record) stops because the
  draft "does not carry what the latest version carries", and an embargoed one
  stops at "writing the metadata", which sends its access right without the
  embargo date. Such a record needs this script changed before it can be
  released: discard the draft the run left on Zenodo and report it.

  If the run stops because an edit of the latest version is open on Zenodo
  ([issue 7161](https://github.com/bridge2ai/data-sheets-schema/issues/7161)),
  someone has an edit of the published latest version open (its Edit button was
  used, and the edit was neither published nor discarded), whether or not they
  changed anything in it: publish or discard that edit on Zenodo, then run
  again. While such an edit is open, the deposit API answers with its values in
  place of the published ones, so the new version could carry values that were
  never published. If the run stops because the draft cannot be reused, someone
  else has a draft of a new version open on Zenodo, or an earlier run left one
  this run cannot take over (for example one whose funding Zenodo saved only in
  part): look at it there, then finish or
  discard it before running again. If the run published but stopped because
  the concept DOI did not yet open the new version, wait an hour and check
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
