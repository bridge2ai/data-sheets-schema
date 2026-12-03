# Offline term conformance for final generation

Issue [6512](https://github.com/bridge2ai/data-sheets-schema/issues/6512)
documents that `linkml-term-validator validate-data` does not check D4D record
terms: the schema has no dynamic enums or bindings for that command. A zero
exit code from it is not evidence that the identifiers in a record exist.

The opt-in `term_conformance_version=1` adds an offline identity check to the
existing structural validation. It reads the selected schema's `values_from`,
`d4d:termSources`, and `d4d:termSourceIdentifierForms` declarations, follows
inline objects using their owning classes, and checks both final full and core
records. It accepts only membership in the selected profile vocabulary or a
declared external source. Prefix syntax alone does not establish membership.

This check does not establish scientific appropriateness, source-document
support, or completeness of the generated description. LinkML structural and
enum validation, evidence checks, reconciliation, and scientific review remain
separate requirements. Schema enum `meaning` mappings also require their own
release audit; this record checker does not validate those mappings.

## Selection and retained evidence

Version 0 remains the historical default and adds no term report. New runs
must explicitly select version 1 and a manifest path plus its SHA-256:

```text
--term-conformance-version 1
--term-conformance-policy path/to/term-policy.json
--term-conformance-policy-sha256 <sha256-of-manifest-bytes>
```

These options are available on API planning/execution and prompt rendering.
The run specification records the compact policy path/hash, selected profile
vocabulary bytes/hash, full/core schema member hashes, and exact final artifact
paths. Replay checks those saved paths even for custom output directories.
Index bytes are
captured before admission and held for that execution. They are not embedded
in the render-spec environment variable. Checking a saved selection requires the
retained policy and index files with their exact hashes and the schema it selected;
it never substitutes an ambient cache or downloads a replacement. Restoring a
saved specification opens none of these files, so a record can still be re-rendered
after a schema release, or where the retained files are not at hand.

The policy manifest has this exact structure (hashes below are placeholders):

```json
{
  "kind": "d4d_term_policy",
  "version": 1,
  "profile": "neutral",
  "sources": [
    {"source_id": "go", "path": "indices/go.json", "sha256": "<64 lowercase hex digits>"}
  ]
}
```

Each referenced index contains:

```json
{
  "kind": "d4d_term_index",
  "version": 1,
  "source_id": "go",
  "source": {
    "uri": "<source artifact or version IRI>",
    "version": "<selected source version>",
    "sha256": "<sha256 of the source artifact>"
  },
  "complete": true,
  "identifiers": ["0008150"],
  "obsolete_identifiers": []
}
```

This is an illustrative one-identifier index, not a usable release authority.
Identifiers are local suffixes after the schema-declared CURIE/IRI form, so
`GO:0008150` becomes `0008150`, while `EDAM:data_0006` becomes `0006` in the
separate `edam-data` index. No cross-ontology fallback or term replacement is
performed. Manifest member paths must stay within its directory. Duplicate
keys, duplicate identities, missing files, changed hashes, unsupported versions,
and profile mismatches are refused.

`complete` asserts a census of the declared source's eligible identifiers at
that snapshot. It is not inferred from a successful download or from the terms
that happen to occur in D4D records. An index's bytes and source provenance need
review before the index can be selected for final generation. Synthetic test
indices must never be used as release authorities.

## Offline commands

```bash
d4d terms preflight --profile PROFILE --policy POLICY --policy-sha256 SHA \
  --output fresh-preflight.json
d4d terms check --profile PROFILE --policy POLICY --policy-sha256 SHA \
  --full full.yaml --core core.yaml --output fresh-report.json
d4d terms check-spec --render-spec saved.render_spec.json \
  --project PROJECT --method METHOD --label LABEL --output fresh-report.json
```

Preflight requires complete lookup coverage for the selected schema before
generation. Diagnostic `check` can report unavailable/incomplete sources;
invalid or unverified populated terms return nonzero. `check-spec` uses only
the saved v1 authority and bound artifact paths, refuses a v0 specification,
and requires exact restoration of the saved specification. Report output paths
must be fresh. The commands make no provider or ontology-network calls.

A registry-only slot requires every referenced namespace in the selected
vocabulary. A slot with external identifier forms can use those complete
authorities when the selected profile intentionally has no registry vocabulary.
This keeps the neutral profile independent of study-specific pins. A selected
profile's missing vocabulary file is an error at the selection boundary.

Each record report binds the exact record, schema members, profile vocabulary,
policy, and term-index hashes. Findings include the JSON pointer, owning class,
slot, identifier, source, outcome, and reason. Aggregate counts reconcile the
full/core results:

| Outcome | Meaning | Final-generation result |
|---|---|---|
| valid | Identifier is a member of the selected profile vocabulary, or of a complete index of an allowed source that does not mark it obsolete | Term occurrence passes |
| invalid | Malformed identifier, wrong source, absent from a complete snapshot, or marked obsolete | Fail |
| unverified | Required vocabulary/source data or machine-readable source forms are unavailable, or the index of the source is incomplete (whether or not it lists the identifier) | Fail |
| not_applicable | Controlled slot is absent, null, or an empty list (an empty string is an invalid identifier) | No term claim; populated/valid counts stay zero |

Reports also reject unreadable/ambiguous YAML and inline structures whose
terms cannot be traversed reliably. These traversal checks do not replace
LinkML validation. An empty record cannot satisfy structural or publication
gates merely because it contains no terms.

## Completion and release boundary

API completion runs this check after structural repair, records it under
`validation.term_conformance`, and includes a failure in `validation_problems`.
It does not launch an extra paid repair call for term failures. Completed-run
resume recomputes the check and compares the saved term evidence. Registered
agentic provenance recording writes rejected-attempt evidence and exits
nonzero on invalid/unverified terms. The native arm does not carry this axis:
a run specification that selects native shared generation together with
version 1 is refused when it is constructed, and native runs stay on
version 0 (issue 6534).

A run that selected version 1 counts as valid only with a term result that was
checked, passed and was reached on the full and core files as they are now.
Comparing runs, selecting a canonical run and planning an evaluation apply that rule.
(`d4d runs check --strict` asks for an attested verdict, not for a passing one.)
`d4d runs validate`, `d4d provenance recheck-validation` and `d4d review disposition`
re-run the structural check and keep the term result while the files are unchanged.
When they have changed, the terms are checked again with the authority the saved
specification names; where that is not at hand, or the schema it selected has changed,
the terms are unverified, which does not pass. A run that selected version 1 cannot be
recorded again without its specification: the bare recorder line is refused, because it
would drop the selection and its result.

A verdict rests on what the record says. A run whose first record is written without its
specification (a bare recorder line, or `d4d provenance backfill`) says nothing about the
term check, so no reader can know it was selected; the release launcher's gates and
`d4d runs check --strict` fail such a run.

An agentic run takes version 1 only with the complete recorder line. The bare line
cannot carry the selection to the recorder, so the check would not run; it is refused
when the specification is built. A runtime the code does not know is refused the same way.

The result in the record is the durable evidence; it names the schema members it was
reached against, and a later schema release does not repeat the check. The check itself can
be repeated only while the selected schema and the authority files exist unchanged, so
freeze the schema before the final series, and commit the policy and its indices to the
repository. The release launcher binds each run to the copy it keeps under
`.temp/launch/term-authority/`, which nothing preserves: restore that copy from the
committed files to repeat a check later.

The dated term-aware release successors require explicit authority selection,
preflight, retained policy resources, and a fresh saved-spec report before a
release gate can pass. Copy the retained authority and render specifications
with the generated artifacts when assembling a series; a detached record and
an old PASS log do not establish v1 conformance.

Before final generation, the release owner must freeze complete authorities for
all sources declared by the selected schemas (currently GO, MeSH, EFO, NCIT,
EDAM Data, EDAM Format, and IANA media types), together with the selected
profile vocabulary and full/core schema releases. The helper
`scripts/adhoc/build_term_indices_6512_20261202.py` can export one local OAK
Semantic SQL source at a time and records its derivative/source limitations.
It does not certify freshness or supply missing authorities. A missing or
incomplete authority blocks v1 admission rather than weakening the check.

Release sequence: review implementation and authority provenance; resolve the
separate schema-mapping audit; obtain the owner's merge decision; run one
authorized generation through the actual final launcher; inspect persisted
full/core reports and failure behavior; only then admit a batch. Keep failed
attempts and historical v0 evidence unchanged.
