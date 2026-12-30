# Q19 corpus measurement for the scorings of the corrected December records

Purpose: record the measurement behind the Q19 rationale-lint pins that the pull request with the
scores of the corrected December records moves, 2026-12-30
([issue 7262](https://github.com/bridge2ai/data-sheets-schema/issues/7262)). The five canonical
December records were scored again after their correction. The 30 scorings add ten JSON documents to
the measured corpus: one rubric10 and one rubric20 scoring-1 evaluation for each record under
`data/evaluation_llm/{rubric10,rubric20}_semantic/label_aware/2026-12-30_codex-gpt-6.3-astra-xhigh_root-scope-v6/`.
Scorings 2 and 3, under `data/evaluation_repeats/`, are outside the measured corpus, as they
were for the earlier series. No linter, classification list or earlier note changes; the
[Part 1](q19_root_scope_v6_corpus_20261126.md), [Part 2](q19_root_scope_v6_22b_corpus_20261126.md),
[completion](q19_root_scope_v6_22b_completion_corpus_20261127.md),
[2026-12-16q](q19_vp_16q_corpus_20261217.md),
[2026-12-22b](q19_ar_voice_22b_corpus_20261225.md),
[2026-12-24a](q19_chorus_24a_corpus_20261226.md) and
[2026-12-29a](q19_cm4ai_29a_corpus_20261229.md) notes stand.

**These are the texts of another evaluator.** The earlier root-scope v6 evaluations in the corpus
were written by gpt-6-astra at effort ultra; these ten were written by gpt-6.3-astra at effort xhigh
(instrument `2026-12-30_codex-gpt-6.3-astra-xhigh_root-scope-v6`; see the
[scores note](corrected_december_scores_2026-12-30/README.md)). They also rate other bytes than the
December evaluations of the same five labels, which stay in the corpus. The corpus counts pool all
evaluators, and a difference between this series and an earlier one is not a measure of either
change.

The unchanged [measurement helper](../scripts/adhoc/measure_q19_root_scope_v6_corpus_20261126.py)
compared baseline `1d4909ae4dcb5bc340cd6219978670ec9b4ef4c8` (the branch base) with head
`bf0d403e61273e9e32a1516ac2e8bf2df7a37973`, at process niceness 10. Its JSON output has SHA256
`90bfa8bad9747a7f0776a0f3028147b665d83cc83a733825fe4427e7c8adc7f9` and is kept with
the work files outside the repository. The output names the head commit, so this hash
reproduces only at that commit; at a later head of the branch with the same evaluation files the
rest of the output is the same. The helper SHA256 is
`7885270d3ee9f2a148ddac4eebd2bdd12ca50526f9e57b26068015b01bb459c1` and the linter SHA256
`74c7dbcdab98bd77ae486b9818af8fb09f81e4628987e2e4a81084b552998744`, both as in the 2026-12-29a note.

Reproduce from the checkout, with `SCORING_PY` naming the repository Python environment:

```sh
env PYTHONDONTWRITEBYTECODE=1 nice -n 10 "${SCORING_PY:?set the repository Python path}" -B scripts/adhoc/measure_q19_root_scope_v6_corpus_20261126.py --baseline 1d4909ae4dcb5bc340cd6219978670ec9b4ef4c8
```

## Files and mechanical measurements

The ten added documents are below; no baseline JSON document changed.

| Rubric directory | File | SHA256 |
| --- | --- | --- |
| `rubric10_semantic` | `AI_READI_2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep2_evaluation.json` | `34a0ac38831bd5488fee1cca750a3360db48d5a9aa260793e89a42f1a343fcaa` |
| `rubric10_semantic` | `CHORUS_2026-12-24a_claude-fable-5-2-claudecode-generic-v9_rep2_evaluation.json` | `df1385b4b73f3ab96d84e893fa6e3601eb4923f88ceb5aa3b81451c3f78970ab` |
| `rubric10_semantic` | `CM4AI_2026-12-29a_claude-fable-5-2-claudecode-generic-v9_rep2_evaluation.json` | `9b78199ec182f10686742cf241468410c1af705d51e0679cc3e84d4b6f3ce7c1` |
| `rubric10_semantic` | `VOICE_2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep3_evaluation.json` | `27905bc8eaa2eab42e3cfa1e61b7e55ed209048456d3118255605d6e10067fbf` |
| `rubric10_semantic` | `VOICE_PEDIATRIC_2026-12-16q_claude-fable-5-2-claudecode-generic-v9_rep1_evaluation.json` | `7f013e1ab6ff109463bf7f49971bb3bec6442783c0d0a78af08e0728ce4a60ba` |
| `rubric20_semantic` | `AI_READI_2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep2_evaluation.json` | `67bf7b5a1d0bd2180625faef921ce384697d4a9db0fd2bb1529ffdb59b97321e` |
| `rubric20_semantic` | `CHORUS_2026-12-24a_claude-fable-5-2-claudecode-generic-v9_rep2_evaluation.json` | `414dc18d03ba7e2f1c1a674da2e8fe3612155388726f581e32e20af90aae3764` |
| `rubric20_semantic` | `CM4AI_2026-12-29a_claude-fable-5-2-claudecode-generic-v9_rep2_evaluation.json` | `c6657608749284606ae0a719911be7b216425740426db93e486226dcf49f7518` |
| `rubric20_semantic` | `VOICE_2026-12-22b_claude-fable-5-2-claudecode-generic-v9_rep3_evaluation.json` | `68e976d12a504ab0f77d2c7cc202acb36ece0aa2e003a53d9a5fd86fdcd71259` |
| `rubric20_semantic` | `VOICE_PEDIATRIC_2026-12-16q_claude-fable-5-2-claudecode-generic-v9_rep1_evaluation.json` | `9b7b441ad10a23cf2c3ba2dea50081398f9a71d0c57f518d37b6a888e3865d06` |

| Measurement | Baseline | With the scorings |
| --- | ---: | ---: |
| Parsed JSON documents | 735 | 745 |
| Rubric20 ratings | 193 | 198 |
| Empty-slot reasons emitted by the linter | 90 | 90 |
| Reasons whose emptiness is in a neighboring clause | 11 | 11 |
| Q19 sentences naming a slot | 127 | 127 |
| Q19 slot sentences without an emptiness marker | 2 | 2 |
| Distinct outside-field slot sentences | 1197 | 1202 |
| Outside sentences with an emptiness marker | 911 | 915 |
| Unmarked recommendations | 128 | 128 |
| Other unmarked sentences | 158 | 159 |

The test pins move with the corpus: 198 ratings in both tests, `(1202, 915, 128)` outside
sentences, marked ones and unmarked recommendations, and 159 other unmarked sentences, 110 of them
credit (`tests/test_q19_rationale_lint.py`). The `(127, 2)` Q19 slot sentences and unmarked ones,
the 90 emitted reasons, the 11 neighboring-clause reasons, the 49 classified non-recommendations and
the 32 absences the vocabulary misses among them are unchanged. The measurement's new Q19-sentence,
new empty-slot-reason and removed outside-sentence lists are empty.

## Manual review

The measurement lists five new sentences, all outside the Q19 fields; each occurs once. Each was read
in its enclosing field and against the record it rates. The `input_sha256` of each evaluation is
the SHA256 of that record under `data/d4d_concatenated/claudecode_release/`. None of the five
quotes a record value.

| Id | Source and pointer | Exact text | Reading |
| --- | --- | --- | --- |
| S001 | R10 VOICE 2026-12-22b rep3, `/elements/9/sub_elements/1/quality_note` | Its DOI agrees with the dedicated field, and the cited RRID follows the expected resource identifier syntax. | **Credit**, unmarked. See below. |
| S002 | R20 CM4AI 2026-12-29a rep2, `/categories/0/questions/0/evidence` | The missing fields are doi, parent_datasets, variables and regulatory_restrictions.confidentiality_level. | Marked by `missing`, which governs the whole list. The Q1 completeness count; the unit's `absent` list names the same four fields. |
| S003 | R20 CHORUS 2026-12-24a rep2, `/categories/0/questions/0/evidence` | The missing fields are doi, resources and parent_datasets. | Marked by `missing`, which governs the whole list. The Q1 completeness count; the unit's `absent` list names the same three fields. |
| S004 | R20 AI_READI 2026-12-22b rep2, `/categories/0/questions/0/evidence` | The missing fields are root resources, parent_datasets, variables and regulatory_restrictions.confidentiality_level. | Marked by `missing`, which governs the whole list. The Q1 completeness count; the unit's `absent` list names the same four fields. |
| S005 | R10 CM4AI 2026-12-29a rep2, `/elements/0/sub_elements/4/evidence` | The root contains nested resources but supplies neither parent_datasets nor related_datasets. | Marked by `neither` and `nor`, which govern both slots. The evidence for item E1.5 (hierarchical structure), scored 0; the unit's `absent` list names the same two fields. |

### The unmarked sentence is credit

S001 matches the slot vocabulary by "dedicated field". It belongs to item E10.2 (citation and DOI),
scored 1. The field it means is `doi`: the unit cites `doi` and `citation` and lists nothing as
absent. In the record both are populated, and the DOI in `citation` is the one in `doi`. The
record's `id` is another DOI, which the sentence does not speak of.

The ordered test in the linter's docstring gives no other class. The sentence names no absence
(step 1). It says that two slots agree, not that the content of one is held elsewhere instead
(step 2). It objects to nothing, and its item faults neither value (step 3). It is not a count, a
qualification, a bare name or the criterion's wording either. It credits a populated slot, so it
joins the credit sentences, which are now 110. The test pins every class except that one by
a fragment and takes credit as the remainder, so no registry is extended. The missing emptiness word
is right here: the vocabulary misses no absence in this sentence.

### The four marked sentences are true of the records

The hand-read registries classify only unmarked sentences, so none of the four belongs in one. The
absence that each states is real:

- S002 and S005: the root of the CM4AI record has no `doi`, `parent_datasets`, `variables`,
  `regulatory_restrictions` or `related_datasets` key. Each of the four entries of its `resources`
  has a `doi` of its own; S002 is about the root field, as Q1 counts it.
- S003: the CHORUS record has no `doi`, `resources` or `parent_datasets` key at any depth.
- S004: the root of the AI_READI record has no `resources`, `parent_datasets` or `variables` key.
  Its `resources` keys are inside `file_collections`. `regulatory_restrictions` is populated but has
  no `confidentiality_level`.

The other strings in the ten files that match the linter's empty-slot vocabulary were already in
the baseline corpus. They are the E1.5 evidence sentence of rubric10 CHORUS, the Q1 evidence sentence
that rubric20 VOICE and VOICE_PEDIATRIC share, both true of their records, and bare slot names and
JSON pointers. The rubric10 evaluations of AI_READI and VOICE_PEDIATRIC have no such string.

### Q19 parent rationales

The Q19 parent rationales (`score_label`, `quality_note`, `semantic_analysis`) of the five new
rubric20 ratings were also read. Each rating scores 3. No sentence in them matches the empty-slot
vocabulary, so the scorings add no Q19 slot sentence. All five credit partial provenance in the
record's text and attribute the deduction to incomplete connections between sources, processing,
responsible agents and released outputs.

None of them gives the lint a stated basis for the score. The unchanged linter emits these reasons:

| Rating | Reasons | Reading |
| --- | --- | --- |
| AI_READI rep2 | `graph_form` | A misread. The sentence says that missing connections prevent textual provenance as much as graph-based provenance. |
| CHORUS rep2 | `artifact_granularity` | The shortfall that the rating states. |
| CM4AI rep2 | `artifact_granularity`, `lineage_content`, `graph_form` | The first is the shortfall. The second comes from the clause that credits partial lineage. The third comes from a closing clause that names a full graph as what the text does not support, as in the 2026-12-29a rep3 rating. |
| VOICE rep3 | none | A miss. See below. |
| VOICE_PEDIATRIC rep1 | `graph_form` | A misread. The shortfall is the missing links; the next sentence says that textual provenance would suffice. |

In AI_READI and VOICE_PEDIATRIC `graph_form` is the only reason, so the linter grades both
`representation_only`, although both ratings name missing content. The form is not the trailing
contrast that [issue 6423](https://github.com/bridge2ai/data-sheets-schema/issues/6423) describes:
here the graph is what the missing content prevents.

For VOICE the linter returns `reason_not_determined`. The rating does say what is missing. One
sentence says so with the word `unavailable`, which is not among the linter's gap words (`_GAP`);
another has a gap word but matches no concern. This is a limit of the reader on the wording of a
new evaluator, and not an unexplained score.

The reasons are listed by `scripts/adhoc/q19_linter_reasons_corrected_december_20261230.py`, and the
enclosing fields that were read are printed by
`scripts/adhoc/q19_new_sentences_in_context_corrected_december_20261230.py`. Both are copies of the
2026-12-24a scripts. The first of those filters on a date fragment in the path, which leaves out the
VOICE_PEDIATRIC file; the second keys its output by rubric and run number, which keeps six of these
ten files.

None of these Q19 sentences names a slot, and the two corpus tests extended here count `empty_slot`
reasons only, so all are outside the pins. They are recorded here and the linter is not changed. These
counts describe the existing reader, not validated deductions.
