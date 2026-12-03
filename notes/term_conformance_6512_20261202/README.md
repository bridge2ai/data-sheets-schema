# Term conformance implementation evidence

Implementation of issue 6512, based on main
`936158f3925b4da5cb896f9d27e2c667e21f093a`.
The contract and commands are in [the term-conformance documentation](../../docs/term-conformance-v1.md).

The work is isolated on `fix/term-conformance-6512-20261202`. It adds an explicit
version 1 authority selection and full/core identity checking. Version 0 keeps
historical behavior. No provider generation or schema semantic migration was
performed to produce this evidence.

## State after 2026-12-03

The work was taken over by another session at head `b16c5cd52`. CI on that
head (run 46961215650) ended with 28 failures, 27 of them from the native part
of this change. That part was taken out in the commit that follows and is
recorded in issue 6534:

- the three native modules, the specificity scanner and its skill file are as
  on main again;
- a run specification that selects native shared generation together with
  version 1 is refused when it is constructed;
- the closed roster of run-specification fields classifies the eight term fields.

A review of `8f8e03d39` found that the term verdict could be lost or turned
into a pass after the run: `d4d runs validate` and `d4d provenance
recheck-validation` rewrote a record's verdict without the term result, so a run
whose terms had failed read as valid. `tests/test_term_conformance_record_commands.py`
holds these cases (14 of its 15 tests fail on the source before the fix). Version 1
now counts as valid only with a passing term result about the current files, and is
refused on an agentic run whose recorder line cannot carry the selection.

What is said below about the finite native specificity contract, the four
scanner runs, the six comparisons and the compact successor ledger applies to
`b16c5cd52` only; those files are in that commit. The D128 ledger of this
change is rebuilt after pull request 6510 is on main. Issues 6513, 6517, 6522
and 6523 concern the native part and are no longer closed by this change.

## Evidence at `b16c5cd52`

Independent read-only review produced issues 6513 through 6518. The fixes cover
native schema restoration, shared manifest restoration, registry-only preflight
coverage, continuation rechecks, the finite native specificity contract, and
exact final-artifact binding. Issue 6517 also tracks the complete scanner
comparison and successor review. Historical approval fixtures remain unchanged.

The frozen compatibility rerun passed: 295 tests passed and 11 skipped. The
earlier run had the same assertion result but was rejected by the preservation
guard because this evidence directory was created concurrently. The rerun held
`notes/` fixed and completed with exit 0. Its receipt is
`.temp/term-conformance/checks/legacy-and-neutral-frozen.json`.

The final-path suite passed all 47 tests. The finite scanner-contract suite
passed 35 cases. The real API execution canary passed, and its completed-resume
case plus 57 strict successor-validator cases passed in the next bounded run.
The whole-audit canary also passed. The historical native contract group had
149 passes and three safe-refusal diagnostic mismatches; issue 6522 records the
test-only correction, and all six affected rejection cases then passed.

The four immutable scanner runs and six complete ordered-array comparison legs
have received independent review. The review record (`specificity-review.md` in this directory at commit `b16c5cd52`)
pins the complete evidence and describes the finite source-location changes.
The frozen baseline, active approval, and nine historical violation objects
remain unchanged. The compact successor is selected only after that review;
its final committed-HEAD qualification and the full skill regression run are
recorded separately when complete. Issue 6523 records the corrected read-only
verifier metadata checks; both independent evidence reviewers reran it.

## Export canary

`edam-data-canary/index.json` and `receipt.json` are the successful single-source
offline export. They contain 1,493 identifiers and 544 obsolete identifiers from
the embedded EDAM 1.25 snapshot, dated 2020-06-18. The index SHA-256 is
`ed3d951388ca7a54a31811accbbded361d4e84825c6a9977b06720a5683821cb`.
The source SQLite SHA-256 before and after export was
`b349e90656551d5e01a8f94d16bb79009b037bdcf021f50a66cff175723b3c06`.

The initial attempt refused conflicting global prefix aliases. The corrected
exporter resolves only consumed identifiers and still refuses any consumed
ambiguous prefix. The receipt discloses seven unused conflicts. The canary
proves extraction, persistence, counts, and readback hashes. It does not prove
source freshness, all-source coverage, or final-generation readiness.

These files are diagnostic evidence, not the selected final-generation policy.
The exporter is committed at
`scripts/adhoc/build_term_indices_6512_20261202.py`. All earlier failed checks
remain in the working checkout's `.temp/term-conformance/` evidence directory.

## Validation scope

Local checks use Python 3.13 and the existing shared dependency installation,
through a private environment prepared by the tracked environment helper.
Pytest runs use the bounded receipt-producing validation helper, one controller
and no xdist workers. The release simulation executes the actual shell scripts
with real policy retention/preflight and explicit fake rendering, provider,
unrelated legacy gates, and final check boundaries. It establishes shell
admission and receipt requirements, not a successful provider generation.

The complete repository CI, native admission, and final-generation authority
freeze remain separate acceptance requirements. A passing focused test or a
candidate scanner proposal is not a substitute for those gates. The dated
release successors are available for a separately authorized real canary after
review and the owner's merge decision.

Issue [6521](https://github.com/bridge2ai/data-sheets-schema/issues/6521) tracks
the separate schema enum-meaning audit and coordinated schema-product update.
No schema meanings or release versions were changed in this implementation.
