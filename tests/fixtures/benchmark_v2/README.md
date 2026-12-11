# Benchmark v2 verifier fixtures

Tucklark is an invented paper-tile ledger. Each directory is an independent workspace. The clean items case requests the supplied repository schema through `@repo`. All other cases pin a small paper-sheet schema, including an explicit pin for the missing schema test.

Expectations follow sections 2–6 of the verifier interface. Counts default to one per displayed code. The cover and unknown-chunk evidence cases with matching sweep entries satisfy both link directions. Each necessarily has two findings because section 4 forbids those entries. Their unlisted variants exercise the same evidence faults with an otherwise clean sweep.

Four rows flag an unresolved diagnostic count. For rejected references the table records the explicit reference finding. Each note names the additional pair finding if section 4 includes the rejected reference. A predecessor key necessarily violates the closed row-key set, so its row records both section 5 rules and flags possible suppression of the generic code. The interface also describes a usage error without a diagnostic code. Section 8 supplies valid invocation modes and fixes the diagnostics name, which the output-collision case uses as its sweep filename.

| Case | Exit | Expected codes | What it exercises |
| --- | ---: | --- | --- |
| [clean-items](cases/clean-items/case.yaml) | 0 | ∅ | The repository schema resolves distribution_formats[].format and the two-line quote matches after whitespace normalization. |
| [clean-manifest](cases/clean-manifest/case.yaml) | 0 | ∅ | A pinned split manifest opens a three-item key with a fact cited by two chunks, a six-key trap, and a schema-only item. |
| [clean-lf-lines](cases/clean-lf-lines/case.yaml) | 0 | ∅ | A bare CR and U+2028 occur inside line 3. The last cited line ends at EOF without a final LF. |
| [item-id-empty](cases/item-id-empty/case.yaml) | 1 | `E_ID_MISSING` | A schema-only item has an empty string for its id. |
| [item-id-duplicate](cases/item-id-duplicate/case.yaml) | 1 | `E_ID_DUPLICATE` | Two schema-only items share one id and cite no chunks. |
| [item-split](cases/item-split/case.yaml) | 1 | `E_SPLIT` | A sourced item uses a practice split. |
| [item-history-transition](cases/item-history-transition/case.yaml) | 1 | `E_HISTORICAL_TRANSITION` | The held-out item records a prior transition. |
| [item-history-slot](cases/item-history-slot/case.yaml) | 1 | `E_HISTORICAL_SLOT` | The held-out item names a prior slot. |
| [item-origin](cases/item-origin/case.yaml) | 1 | `E_ORIGIN` | A supported fact names an unrecognized origin. |
| [item-disposition](cases/item-disposition/case.yaml) | 1 | `E_DISPOSITION` | A source-first item uses an unrecognized disposition. |
| [item-origin-pair](cases/item-origin-pair/case.yaml) | 1 | `E_ORIGIN_DISPOSITION` | A source-first item has a trap disposition. Both matching specifications are well formed. |
| [item-status](cases/item-status/case.yaml) | 1 | `E_OP_STATUS` | A structured fact uses a status outside the five permitted values. |
| [item-conditional](cases/item-conditional/case.yaml) | 1 | `E_CONDITIONAL_STATUS` | A conditional fact carries current status. |
| [item-resource-doi](cases/item-resource-doi/case.yaml) | 1 | `E_RESOURCE_DOI` | A nested resource carries an invented identifier with only three registration digits. |
| [item-text](cases/item-text/case.yaml) | 1 | `E_REQUIRED_TEXT` | Only the item rationale is empty. |
| [item-field-type](cases/item-field-type/case.yaml) | 1 | `E_FIELD_TYPE` | The required qualifiers are given as a single string. |
| [item-slot-overlap](cases/item-slot-overlap/case.yaml) | 1 | `E_SLOT_OVERLAP` | One disallowed slot is also an acceptable prose slot. |
| [item-empty-evidence](cases/item-empty-evidence/case.yaml) | 1 | `E_EVIDENCE_EMPTY` | A dataset-scoped item has only schema evidence and has no sweep listings. |
| [item-evidence-key](cases/item-evidence-key/case.yaml) | 1 | `E_EVIDENCE_KEY` | One evidence mapping adds a fifth key. A second, complete citation backs the same link. |
| [item-match-spec](cases/item-match-spec/case.yaml) | 1 | `E_MATCH_SPEC` | The match spec includes an empty term group alongside a valid group. |
| [item-trap-spec](cases/item-trap-spec/case.yaml) | 1 | `E_TRAP_SPEC` | The route-only switch is a string in an otherwise valid trap mapping. |
| [item-trap-key](cases/item-trap-key/case.yaml) | 1 | `E_TRAP_SPEC_KEY` | A complete trap mapping also contains one unrecognized key. |
| [item-duplicate-key](cases/item-duplicate-key/case.yaml) | 1 | `E_DUPLICATE_KEY` | A nested referent mapping repeats an identical key and value in parseable YAML. |
| [evidence-unknown-chunk](cases/evidence-unknown-chunk/case.yaml) | 1 | `E_CHUNK_UNKNOWN`, `E_SWEEP_CHUNK_UNKNOWN` | Evidence and a matching sweep entry name the same invented chunk absent from the manifest. |
| [evidence-preamble](cases/evidence-preamble/case.yaml) | 1 | `E_CHUNK_PREAMBLE`, `E_SWEEP_PREAMBLE` | Evidence and a matching sweep entry both name the cover chunk. |
| [evidence-unknown-unlisted](cases/evidence-unknown-unlisted/case.yaml) | 1 | `E_CHUNK_UNKNOWN` | Only the item cites the absent chunk. Every registered ordinary chunk has a valid sweep entry. **Ambiguous.** Section 2 rejects the unknown chunk. Section 4 leaves open whether that rejected citation also incurs E_LINK_NOT_LISTED. |
| [evidence-preamble-unlisted](cases/evidence-preamble-unlisted/case.yaml) | 1 | `E_CHUNK_PREAMBLE` | Only the item cites the cover. The sweep covers exactly the ordinary chunks. **Ambiguous.** Section 2 rejects preamble evidence. Section 4 forbids listing the cover and leaves open whether that evidence also incurs E_LINK_NOT_LISTED. |
| [evidence-line-arity](cases/evidence-line-arity/case.yaml) | 1 | `E_LINES_INVALID` | A quote supplies only one of the two required line coordinates. |
| [evidence-outside-chunk](cases/evidence-outside-chunk/case.yaml) | 1 | `E_LINES_OUTSIDE_CHUNK` | The tab text is quoted exactly at its actual line number but attributed to the press chunk. |
| [evidence-empty-quote](cases/evidence-empty-quote/case.yaml) | 1 | `E_QUOTE_EMPTY` | One quote is the empty string at an otherwise valid span. |
| [evidence-wrong-quote](cases/evidence-wrong-quote/case.yaml) | 1 | `E_QUOTE_NOT_VERBATIM` | The quote occurs in the cited chunk exactly one line after the cited span. |
| [two-bad-quotes](cases/two-bad-quotes/case.yaml) | 1 | `E_QUOTE_NOT_VERBATIM` × 2 | Two different items each cite one inaccurate quote. |
| [path-syntax](cases/path-syntax/case.yaml) | 1 | `E_PATH_SYNTAX` | A trailing period leaves the final path segment empty. |
| [path-wrong-owner](cases/path-wrong-owner/case.yaml) | 1 | `E_PATH_UNKNOWN_SLOT` | The second segment names a slot on Dataset that its packet class does not own. |
| [path-through-scalar](cases/path-through-scalar/case.yaml) | 1 | `E_PATH_THROUGH_SCALAR` | The path descends through the inherited string slot desk_note. |
| [path-missing-marker](cases/path-missing-marker/case.yaml) | 1 | `E_PATH_LIST_MARKER` | The path omits the list marker on the multivalued packets segment. |
| [path-extra-marker](cases/path-extra-marker/case.yaml) | 1 | `E_PATH_LIST_MARKER` | The path marks a single-valued mixin slot as multivalued. |
| [path-final-marker](cases/path-final-marker/case.yaml) | 1 | `E_PATH_LIST_MARKER` | A terminal multivalued slot has a list marker. |
| [path-trap-form](cases/path-trap-form/case.yaml) | 1 | `E_PATH_FORM` | A schema-valid nested path occupies a trap field that requires a bare slot. |
| [sweep-format](cases/sweep-format/case.yaml) | 1 | `E_SWEEP_FORMAT` | The sweep version is an unsupported integer. |
| [sweep-project](cases/sweep-project/case.yaml) | 1 | `E_SWEEP_PROJECT` | The sweep belongs to a different invented project. |
| [sweep-pin](cases/sweep-pin/case.yaml) | 1 | `E_SWEEP_PIN` | The sweep gives a different digest for the correct chunk-manifest path. |
| [sweep-missing-chunk](cases/sweep-missing-chunk/case.yaml) | 1 | `E_SWEEP_CHUNK_MISSING` | The sweep omits only the uncited index tab. |
| [sweep-duplicate-chunk](cases/sweep-duplicate-chunk/case.yaml) | 1 | `E_SWEEP_CHUNK_DUPLICATE` | Two entries mark the same uncited tab as having no items. |
| [sweep-unknown-chunk](cases/sweep-unknown-chunk/case.yaml) | 1 | `E_SWEEP_CHUNK_UNKNOWN` | An extra no-items entry names a chunk absent from the manifest. |
| [sweep-preamble](cases/sweep-preamble/case.yaml) | 1 | `E_SWEEP_PREAMBLE` | The sweep adds a no-items entry for the cover chunk. |
| [sweep-entry](cases/sweep-entry/case.yaml) | 1 | `E_SWEEP_ENTRY` | The index tab entry contains only its chunk id. |
| [sweep-reason](cases/sweep-reason/case.yaml) | 1 | `E_SWEEP_REASON` | The no-items reason contains an interior line break. |
| [sweep-omission](cases/sweep-omission/case.yaml) | 1 | `E_OMISSION_FORMAT` | A recorded omission has a two-line reason. |
| [sweep-unknown-item](cases/sweep-unknown-item/case.yaml) | 1 | `E_SWEEP_ITEM_UNKNOWN` | A fully covered sweep adds an id absent from the key. **Ambiguous.** Section 4 assigns E_SWEEP_ITEM_UNKNOWN. It leaves open whether an unresolved id also incurs E_LINK_NOT_CITED. |
| [link-not-listed](cases/link-not-listed/case.yaml) | 1 | `E_LINK_NOT_LISTED` | Two citations of the same press chunk face a valid no-items entry, giving one finding for the pair. |
| [link-not-cited](cases/link-not-cited/case.yaml) | 1 | `E_LINK_NOT_CITED` | The tab lists an existing item whose only citation is the press chunk. |
| [manifest-format](cases/manifest-format/case.yaml) | 1 | `E_MANIFEST_FORMAT` | The manifest has an extra top-level key. |
| [manifest-version](cases/manifest-version/case.yaml) | 1 | `E_MANIFEST_VERSION` | Only the split manifest version is unsupported. |
| [manifest-predecessor](cases/manifest-predecessor/case.yaml) | 1 | `E_MANIFEST_PREDECESSOR`, `E_MANIFEST_FORMAT` | One otherwise complete items row carries the forbidden predecessor key tool. **Ambiguous.** Section 5 assigns both the exact-key and predecessor rules to this extra key, without specifying whether the specific diagnostic supersedes E_MANIFEST_FORMAT. |
| [manifest-split](cases/manifest-split/case.yaml) | 1 | `E_MANIFEST_SPLIT` | Only the sweep row carries a practice split. |
| [manifest-projects](cases/manifest-projects/case.yaml) | 1 | `E_MANIFEST_PROJECTS` | The same registered project appears twice in the projects list. |
| [manifest-files](cases/manifest-files/case.yaml) | 1 | `E_MANIFEST_FILES` | The project has its items row but lacks its sweep row. |
| [manifest-authority](cases/manifest-authority/case.yaml) | 1 | `E_MANIFEST_AUTHORITY` | A same-length hexadecimal commit disagrees with the registry. |
| [manifest-path](cases/manifest-path/case.yaml) | 1 | `E_MANIFEST_PATH` | An internal parent segment resolves to the real items file with the correct digest and size. |
| [manifest-hash](cases/manifest-hash/case.yaml) | 1 | `E_MANIFEST_HASH` | The sweep row has the correct file size and the wrong digest. |
| [manifest-count](cases/manifest-count/case.yaml) | 1 | `E_MANIFEST_COUNT` | The authenticated items row overstates its count by one. |
| [manifest-downstream](cases/manifest-downstream/case.yaml) | 1 | `E_SWEEP_REASON` | Every manifest pin agrees, then the referenced sweep fails its one-line reason check. |
| [auth-missing](cases/auth-missing/case.yaml) | 2 | `E_AUTH_MISSING` | The registry explicitly pins a schema file absent from the case. |
| [auth-pin](cases/auth-pin/case.yaml) | 2 | `E_AUTH_PIN` | The schema has the pinned size but different bytes from the pinned digest. |
| [auth-inconsistent](cases/auth-inconsistent/case.yaml) | 2 | `E_AUTH_INCONSISTENT` | The pinned chunk manifest internally misstates the bundle MD5. |
| [input-missing](cases/input-missing/case.yaml) | 2 | `E_INPUT` | The command line names an absent items file. |
| [input-parse](cases/input-parse/case.yaml) | 2 | `E_PARSE` | The items file contains an unterminated YAML flow sequence. |
| [output-collision](cases/output-collision/case.yaml) | 2 | `E_OUTPUT` | A valid sweep occupies the fixed diagnostics destination. |
