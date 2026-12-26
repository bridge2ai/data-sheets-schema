# Q19 corpus measurement for the 2026-12-24a CHORUS scorings

Purpose: record the measurement behind the Q19 rationale-lint pins that the data pull request
for the 2026-12-24a CHORUS release series moves, 2026-12-26. The series' 18 scorings add six JSON
documents to the measured corpus: one rubric10 and one rubric20 scoring-1 evaluation for each of
runs 1, 2 and 4 (run 3 was not scored) under
`data/evaluation_llm/{rubric10,rubric20}_semantic/label_aware/2026-11-25_codex-gpt-6-astra-ultra-fast_root-scope-v6/`.
Scorings 2 and 3, under `data/evaluation_repeats/`, are outside the measured corpus, as they
were for the earlier series. No linter, classification list or earlier note changes; the
[Part 1](q19_root_scope_v6_corpus_20261126.md), [Part 2](q19_root_scope_v6_22b_corpus_20261126.md),
[completion](q19_root_scope_v6_22b_completion_corpus_20261127.md),
[2026-12-16q](q19_vp_16q_corpus_20261217.md) and
[2026-12-22b](q19_ar_voice_22b_corpus_20261225.md) notes stand.

The unchanged [measurement helper](../scripts/adhoc/measure_q19_root_scope_v6_corpus_20261126.py)
compared baseline `7ac96b1d336b31d9ba6f59845a2cc22cc2a4ae9a` (the branch base) with head
`21f1eb46e8ffd30946b4d6fa79fe46941b1d25cd`, at process niceness 10. Its JSON output has SHA256
`f4d1145cfe927f3e78322e3af7df968e5e176bee455446f0a7eec0513de3751b` and is kept with
the series' work files outside the repository. The output names the head commit, so this hash
reproduces only at that commit; at a later head of the branch the rest of the output is the same.
The helper SHA256 is
`7885270d3ee9f2a148ddac4eebd2bdd12ca50526f9e57b26068015b01bb459c1` and the linter SHA256
`74c7dbcdab98bd77ae486b9818af8fb09f81e4628987e2e4a81084b552998744`, both as in the 2026-12-22b note.

Reproduce from the checkout, with `SCORING_PY` naming the repository Python environment:

```sh
env PYTHONDONTWRITEBYTECODE=1 nice -n 10 "${SCORING_PY:?set the repository Python path}" -B scripts/adhoc/measure_q19_root_scope_v6_corpus_20261126.py --baseline 7ac96b1d336b31d9ba6f59845a2cc22cc2a4ae9a
```

## Files and mechanical measurements

The six added documents are below; no baseline JSON document changed.

| Rubric directory | File | SHA256 |
| --- | --- | --- |
| `rubric10_semantic` | `CHORUS_2026-12-24a_claude-fable-5-2-claudecode-generic-v9_rep1_evaluation.json` | `b052110762c159a5d08a7bc025ccc4228aec82e4a92cbf36158977334930d0e5` |
| `rubric10_semantic` | `CHORUS_2026-12-24a_claude-fable-5-2-claudecode-generic-v9_rep2_evaluation.json` | `22d45ebd4fc1e682de2c1d8c552d5d9cfd782d53849136588a95a5237fdea6d3` |
| `rubric10_semantic` | `CHORUS_2026-12-24a_claude-fable-5-2-claudecode-generic-v9_rep4_evaluation.json` | `c401f08ffd90d25795ab779c49f698b649559b6553173d1f91495e200ea5c42b` |
| `rubric20_semantic` | `CHORUS_2026-12-24a_claude-fable-5-2-claudecode-generic-v9_rep1_evaluation.json` | `2f718fbd5d010d27e3cc08cc25fec6008fdae942fde60c1395b475f0ae45c34d` |
| `rubric20_semantic` | `CHORUS_2026-12-24a_claude-fable-5-2-claudecode-generic-v9_rep2_evaluation.json` | `2c15a4619b4b44fb63730da59a0baaf04d175d8cdc89850b3a1957a9ba5cbd6d` |
| `rubric20_semantic` | `CHORUS_2026-12-24a_claude-fable-5-2-claudecode-generic-v9_rep4_evaluation.json` | `3bdf55119cc082044a3a2cc30f4c43f3d3d4891ea1dcfa73df53d93dc13f59a7` |

| Measurement | Baseline | With the series |
| --- | ---: | ---: |
| Parsed JSON documents | 723 | 729 |
| Rubric20 ratings | 187 | 190 |
| Empty-slot reasons emitted by the linter | 90 | 90 |
| Reasons whose emptiness is in a neighboring clause | 11 | 11 |
| Q19 sentences naming a slot | 127 | 127 |
| Q19 slot sentences without an emptiness marker | 2 | 2 |
| Distinct outside-field slot sentences | 1192 | 1196 |
| Outside sentences with an emptiness marker | 906 | 910 |
| Unmarked recommendations | 128 | 128 |
| Other unmarked sentences | 158 | 158 |

The test pins move with the corpus: 190 ratings in both tests and `(1196, 910, 128)` outside
sentences, marked ones and unmarked recommendations (`tests/test_q19_rationale_lint.py`). The
`(127, 2)` Q19 slot sentences and unmarked ones, the 90 emitted reasons, the 11
neighboring-clause reasons and the 158 other unmarked sentences are unchanged. The measurement's new
Q19-sentence, new empty-slot-reason and removed outside-sentence lists are empty.

## Manual review

The measurement lists four new sentences, all outside the Q19 fields and all in rubric20
evaluations. Each was read in its enclosing field. All four carry the `_EMPTINESS` word `absent`.
The hand-read registries classify only unmarked sentences, so none of the four belongs in one
and no registry is extended.

None of the four quotes a record value; each names schema slots only.

| Id | Source and pointer | Exact text | Reading |
| --- | --- | --- | --- |
| S001 | rep2, `/categories/0/questions/0/evidence` | DOI, resources and parent_datasets are absent. | Marked by `absent`, which governs the whole list. The Q1 completeness count; the unit's `absent` list names the same three fields. It differs from S004 only in the case of `doi`. |
| S002 | rep1, `/categories/0/questions/0/evidence` | Title, keywords, doi, resources and parent_datasets are absent. | Marked by `absent`, which governs the whole list. The Q1 completeness count; the unit's `absent` list names the same five fields. |
| S003 | rep4, `/semantic_analysis/issues_detected/0/description` | doi, resources and parent_datasets are absent, leaving coverage below the full-score threshold. | Marked by `absent`. The Q1 issue restating S004, with its effect on the score; the issue's `fields_involved` names the same three fields. |
| S004 | rep4, `/categories/0/questions/0/evidence` | doi, resources and parent_datasets are absent. | Marked by `absent`, which governs the whole list. The Q1 completeness count; the unit's `absent` list names the same three fields. |

The other strings in the six files that match the linter's empty-slot vocabulary were already in
the baseline corpus. They are the rubric10 evidence sentence of each replicate, which says that
`parent_datasets` and `related_datasets` are absent, and bare slot names and JSON pointers.

### Q19 parent rationales

The three Q19 parent rationales (`score_label`, `quality_note`, `semantic_analysis`) of the
three new rubric20 ratings were also read. Rep1, rep2 and rep4 each score 3. No sentence in them
matches the empty-slot vocabulary, so the series adds no Q19 slot sentence. All three ratings
accept textual provenance and attribute the deduction to incomplete relationships between source
inputs, processing, responsible agents and released outputs.

The `semantic_analysis` of each of the three states that the deduction is not for a missing graph,
PROV-O syntax or other serialization. The unchanged linter still emits a `graph_form` reason from the
disclaiming clause of each (`scripts/adhoc/q19_linter_reasons_chorus_24a_20261226.py` lists the
reasons; `scripts/adhoc/q19_new_sentences_in_context_chorus_24a_20261226.py` prints the enclosing
fields that were read). This is the same trailing-contrast misread that the 2026-12-22b note
records for two AI_READI ratings, and that the Part 2 note describes for an `empty_slot` reason
([issue 6423](https://github.com/bridge2ai/data-sheets-schema/issues/6423)). For rep2 it is the only
reason the linter emits: the incomplete traceability that the same sentence gives as the shortfall
is not read as a `lineage_content` reason. For rep1 and rep4 the linter also emits substantive
reasons. None of the three sentences names a slot, and the two corpus tests extended here count
`empty_slot` reasons only, so all three are outside the pins. They are recorded here and the linter is
not changed. These counts describe the existing reader, not validated deductions.
