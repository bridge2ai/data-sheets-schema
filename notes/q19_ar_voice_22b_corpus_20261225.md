# Q19 corpus measurement for the 2026-12-22b AI_READI and VOICE scorings

Purpose: record the measurement behind the Q19 rationale-lint pins that the data pull request
for the 2026-12-22b release series moves, 2026-12-25. The series' 36 scorings add twelve JSON
documents to the measured corpus: one rubric10 and one rubric20 scoring-1 evaluation per
project and replicate under
`data/evaluation_llm/{rubric10,rubric20}_semantic/label_aware/2026-11-25_codex-gpt-6-astra-ultra-fast_root-scope-v6/`.
Scorings 2 and 3, under `data/evaluation_repeats/`, are outside the measured corpus, as they
were for the earlier series. No linter, classification list or earlier note changes; the
[Part 1](q19_root_scope_v6_corpus_20261126.md), [Part 2](q19_root_scope_v6_22b_corpus_20261126.md),
[completion](q19_root_scope_v6_22b_completion_corpus_20261127.md) and
[2026-12-16q](q19_vp_16q_corpus_20261217.md) notes stand.

The unchanged [measurement helper](../scripts/adhoc/measure_q19_root_scope_v6_corpus_20261126.py)
compared baseline `60078272e573c6f408787a34d7d91da7f2c1609f` (the branch base) with head
`4873613a0b5ecc2d654a19d136a30ac1625871d4`, at process niceness 10. Its JSON output has SHA256
`01125d100dcd1b72d46dd931928e6cdb850a64a14e9ac03fcc5056b01459149f` and is kept with
the series' work files outside the repository. The helper SHA256 is
`7885270d3ee9f2a148ddac4eebd2bdd12ca50526f9e57b26068015b01bb459c1` and the linter SHA256
`74c7dbcdab98bd77ae486b9818af8fb09f81e4628987e2e4a81084b552998744`, both as in the 2026-12-16q note.

Reproduce from the checkout, with `SCORING_PY` naming the repository Python environment:

```sh
env PYTHONDONTWRITEBYTECODE=1 nice -n 10 "${SCORING_PY:?set the repository Python path}" -B scripts/adhoc/measure_q19_root_scope_v6_corpus_20261126.py --baseline 60078272e573c6f408787a34d7d91da7f2c1609f
```

## Files and mechanical measurements

The twelve added documents are below; no baseline JSON document changed.

| Rubric directory | File | SHA256 |
| --- | --- | --- |
| `rubric10_semantic` | `AI_READI_2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep1_evaluation.json` | `00d0b1ce7e59b2d595a478e14064ec1cdf412f36e2b34cf49feb8f1db9015d02` |
| `rubric10_semantic` | `AI_READI_2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep2_evaluation.json` | `4eb202037bbb44eeece9dafe7b5b5c9f42d6aa5fcd063a07a4c4c9bf6ae3ca28` |
| `rubric10_semantic` | `AI_READI_2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep3_evaluation.json` | `e206bb1e5831dc8e9e062c871afdf00a69c74c0a2396442a256d36c69cc76b6d` |
| `rubric10_semantic` | `VOICE_2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep1_evaluation.json` | `bb2f9ac97998de281066ec42dfa00587f60b3a3a5515326a7689f8a37739230c` |
| `rubric10_semantic` | `VOICE_2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep2_evaluation.json` | `9f8f6b790ec5ea6195e7dd9f55d62d136a3521c8204a7289fdbf4a49a56be006` |
| `rubric10_semantic` | `VOICE_2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep3_evaluation.json` | `aff141fc8d52a2ba46dc17162cd35935a948243bddc29050061ce867254c9344` |
| `rubric20_semantic` | `AI_READI_2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep1_evaluation.json` | `57acacf076146ad3e7a747a755df81928e885666c31904eb6c05be568589e6f1` |
| `rubric20_semantic` | `AI_READI_2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep2_evaluation.json` | `82aca2635c2f9c1904506f76b611b754c32222ae43fe28653f3bf5668f26c784` |
| `rubric20_semantic` | `AI_READI_2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep3_evaluation.json` | `b92488598013a645fad0de65156e454c4cb11e37ca6daec1dc4a3048b55827e1` |
| `rubric20_semantic` | `VOICE_2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep1_evaluation.json` | `9879a7cb8c9642d94399fbe6cf9ffccdc6a37265173802b03522b56f6e62480b` |
| `rubric20_semantic` | `VOICE_2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep2_evaluation.json` | `5673083d1dabb86ea0380fc99f2dbc0a1050863085a66733be114b46bc2f3341` |
| `rubric20_semantic` | `VOICE_2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep3_evaluation.json` | `783292631cba46a7cf91ba44dec08800c091c3ec9e584e71e103eca7bd8a948b` |

| Measurement | Baseline | With the series |
| --- | ---: | ---: |
| Parsed JSON documents | 711 | 723 |
| Rubric20 ratings | 181 | 187 |
| Empty-slot reasons emitted by the linter | 90 | 90 |
| Reasons whose emptiness is in a neighboring clause | 11 | 11 |
| Q19 sentences naming a slot | 125 | 127 |
| Q19 slot sentences without an emptiness marker | 2 | 2 |
| Distinct outside-field slot sentences | 1187 | 1192 |
| Outside sentences with an emptiness marker | 901 | 906 |
| Unmarked recommendations | 128 | 128 |
| Other unmarked sentences | 158 | 158 |

The test pins move with the corpus: 187 ratings in both tests, `(127, 2)` Q19 slot sentences
and unmarked ones, and `(1192, 906, 128)` outside sentences, marked ones and unmarked
recommendations (`tests/test_q19_rationale_lint.py`). The 90 emitted reasons, the 11
neighboring-clause reasons and the 158 other unmarked sentences are unchanged. The
measurement's new empty-slot-reason and removed outside-sentence lists are empty.

## Manual review

The measurement lists seven new sentences: two in Q19 fields and five outside them. All seven
are in rubric20 evaluations; the six rubric10 evaluations contain no string that matches the
linter's empty-slot vocabulary. Each sentence was read in its enclosing field. All seven carry
an `_EMPTINESS` word. The hand-read registries classify only unmarked sentences, so none of the
seven belongs in one and no registry is extended.

### Q19 fields

Both sentences are in the `semantic_analysis` of a rating that scores Q19 at 5, so the linter
reads no withholding reason from either.

| Source | Text | Reading |
| --- | --- | --- |
| VOICE rep2 (`5673083d1dab`) | Absence of a was_derived_from field or RDF serialization does not erase the documented textual lineage. | Marked by `absence` and `not`. States that the credit for textual lineage does not depend on the slot or a serialization. It is the rubric's accepted textual-provenance reading, not a reason for a deduction. |
| VOICE rep3 (`783292631cba`) | Described, not quoted: it names no schema slot. | Marked by `without`. It matches on the vocabulary's generic `provenance field` alternative. It says that the lineage can be followed with no formal serialization and no particular field name required. The same accepted reading; it does not say that a slot is empty. |

### Outside the Q19 fields

None of the five quotes a record value; each names schema slots only.

| Id | Source and pointer | Exact text | Reading |
| --- | --- | --- | --- |
| S001 | VOICE rep3, `/categories/0/questions/0/no_issue_reason` | Absence of root resources and parent_datasets does not independently establish a substantive defect in this standalone dataset description. | Marked by `absence` and `not`. Explains why the Q1 deduction has no matching issue. It acknowledges the absence and declines to call it a defect. |
| S002 | AI_READI rep3, `/semantic_analysis/issues_detected/0/description` | Four of fourteen Q1 fields are absent at the root: resources, parent_datasets, variables and regulatory_restrictions.confidentiality_level. | Marked by `absent`, which governs the whole list. The Q1 issue; the unit's `absent` list names the same four fields. |
| S003 | AI_READI rep2, `/semantic_analysis/issues_detected/0/description` | Four of fourteen specified root fields are absent: resources, parent_datasets, variables and regulatory_restrictions.confidentiality_level. | Marked by `absent`. The same Q1 issue in other words; the unit's `absent` list names the same four fields. |
| S004 | AI_READI rep1, `/semantic_analysis/issues_detected/0/description` | Four of fourteen specified root fields are unpopulated: resources, parent_datasets, variables and regulatory_restrictions.confidentiality_level. | Marked by `unpopulated`. The same Q1 issue in other words; the unit's `absent` list names the same four fields. |
| S005 | VOICE rep3, `/categories/0/questions/0/evidence` | Root resources and parent_datasets are absent; file entries occur under file_collections. | Marked by `absent`, which governs both root slots; the unit's `absent` list names both. The second clause is a placement statement: entries under `file_collections` are not counted as the root slot. |

The remaining slot-name strings in the twelve files, such as the Q1 evidence sentences of the
other replicates and the bare JSON pointers, were already in the baseline corpus.

### Q19 parent rationales

The three Q19 parent rationales (`score_label`, `quality_note`, `semantic_analysis`) of the
six new rubric20 ratings were also read. AI_READI rep1, rep2 and rep3 each score 3; VOICE rep1,
rep2 and rep3 each score 5. Apart from the two VOICE sentences above, no sentence in them
matches the empty-slot vocabulary. The three AI_READI ratings accept textual provenance and
attribute the deduction to incomplete source-to-output relationships in the text. VOICE rep1
says that the rubric does not require a PROV-O serialization.

The `semantic_analysis` of AI_READI rep2 and of AI_READI rep3 each state that the deduction is
not for an absent graph or PROV-O serialization. The unchanged linter still emits a `graph_form`
reason from the disclaiming clause of each. This is the trailing-contrast misread that the
Part 2 note describes for an `empty_slot` reason
([issue 6423](https://github.com/bridge2ai/data-sheets-schema/issues/6423)). Neither sentence
names a slot, and the two corpus tests extended here count `empty_slot` reasons only, so both
are outside the pins.
They are recorded here and the linter is not changed. These counts describe the existing
reader, not validated deductions.
