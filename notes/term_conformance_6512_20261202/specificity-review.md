# Finite specificity comparison review — 2026-12-02

Candidate: `47f13fe529ed8cd36ba430a5fc37bc5986f6852e`.
Predecessor: `936158f3925b4da5cb896f9d27e2c667e21f093a`.
Plan SHA-256: `5499723162dbcd4151181a16954ae5271218446fb4a690e78860072b29d08948`.
Comparison SHA-256: `5d4a642f163ef6666594783f0f8de7a7a2398f683aa7f07c6db7f6b65cb9a604`.
Proposal SHA-256: `9a513d5f7fc2f38b399529c0a94dc0840fc8b8b42b009379a684c5e20f46f0a5`.

Full reports, exported sources, logs, and the unapproved proposal are retained at
`/Users/marcin/agent-work/data-sheets-schema/term-conformance-6512-comparison-47f13fe52-20261202`.
The comparison helper and this review's read-only verifier are committed under
`scripts/adhoc/`. The verifier SHA-256 is
`1c2a2584a01e60bd9166fb233bf3d32ad705f5e20f97137dec2d141b357efe7f`.

The primary agent ran four bounded immutable scans, verifying the baseline
canary's durable output before the remaining scans. All four completed with
exit 1, successful self-tests, unchanged sources, and the exact nine historical
violation objects. Exit 1 is a completed scan with findings, not a clean scan.

Independent read-only reviews by the provenance and budget agents checked the
raw evidence hashes, full source inventories, scanner assets, and changed
objects. Both executed the corrected read-only verifier without output-file
writes. It independently accounts for all ordered occurrences, including
duplicates, and recomputes all six comparison legs. Neither reviewer activated
a fixture or modified the reviewed source. The provenance reviewer also
reviewed the scanner proof and successor gate and returned APPROVE for these
exact evidence identities. The budget reviewer found no evidence blockers.

The frozen historical baseline reproduces exactly. The active approved arrays
reproduce exactly on the predecessor. Applying the candidate scanner to that
same predecessor changes no arrays. Against that active approval, the candidate
has 5,289 exact hits, 57 line-only relocations, and one location-string change;
there are no added or removed occurrences. All 103 test dependencies and nine
full violation objects remain exact, including duplicate occurrences.

The changed hit at index 802 moves `api_runner.py` line 2421 to 2447, and its
embedded `PhaseRequest` location moves from 3458 to 3484. Independent inspection
of both immutable Git sources confirms the same delivery operation. Text,
classification, model-facing status, gates, and violation status are unchanged.
Earlier approved differences remain present in the cumulative baseline ledger;
they are not new additions from this implementation.

Only `scan.py` and `SKILL.md` differ among scanner assets. Tokens, exceptions,
historical approval fixtures, and scientific decisions retain their exact pins.
The extension recognizes five complete literal producer bodies, retains the
module-shape and source-binding checks, and admits no generic fallback. The
successor gate reconstructs the existing chain and checks actual ordered arrays.

The review filed issue 6523 for two unchecked fields displayed by the read-only
verifier. Both are corrected: the asset delta is derived from checked maps and
bound to both evidence documents, and the six semantic labels must match in
order. Both reviewers reran the corrected verifier successfully. Issue 6522's
test-only diagnostic correction preserves all six negative mutations and
baseline-success assertions; all six pass. Neither correction changes scanner
bytes or the frozen comparison candidate.

This review accepts only the finite transport-proof comparison and its exact
occurrence ledger. Final committed-HEAD qualification and repository CI remain
required. It does not establish production ontology completeness, schema enum
meaning correctness, paid execution readiness, or permission to merge. Issue
6521 and the production authority freeze remain separate release prerequisites.

APPROVE
