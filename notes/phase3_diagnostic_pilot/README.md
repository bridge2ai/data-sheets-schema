# Phase 3 diagnostic pilot

This diagnostic snapshot contains 6 completed pilot units out of six planned, plus two retained baseline units.

The baselines used Fable 5.2 with high effort. The pilot uses Opus 5.5 with xhigh effort. Model and reasoning effort changed together.

## Retained baselines

| Dataset | Replicate | Occupied slots | Receipt coverage | Recorded gates | Permission denials |
|---|---:|---:|---:|---|---:|
| CHORUS | 1 | 28/97 | 102/102 | Pass | 0 |
| CM4AI | 1 | 40/97 | 577/577 | Pass | 0 |

## Pilot units

| Dataset | Replicate | Occupied slots | Receipt coverage | Recorded gates | Permission denials |
|---|---:|---:|---:|---|---:|
| CHORUS | 2 | 36/97 | 132/132 | Pass | 0 |
| CM4AI | 2 | 49/97 | 678/678 | Pass | 0 |
| CHORUS | 3 | 37/97 | 142/142 | Pass | 0 |
| CM4AI | 3 | 45/97 | 626/626 | Pass | 0 |
| AI-READI | 1 | 71/97 | 678/678 | Pass | 0 |
| VOICE | 1 | 72/97 | 887/887 | Pass | 0 |

## Interpretation

Occupancy counts root Dataset slots with nonempty values beyond caveat-only entries, against the same fixed universe of 97 slots used in the earlier comparison. The caveat channel itself is excluded. Receipt coverage counts eligible populated leaf values with receipts over all eligible populated leaf values. Its denominator varies by record and excludes exempt values.

Recorded gates are corroborated by retained full/core validation evidence. Permission-denial counts come from retained terminal summaries.

Verified term-conformance results are recorded for 0/8 measured records. Intermediate-snapshot checking is recorded for 0/8 measured records.

Between-run variability and the joint change in model and effort limit causal inference. The design includes one breadth observation each for AI-READI and VOICE, which further limits generalization. Occupancy and receipt coverage describe structure and evidence coverage. Factual entailment and exhaustive recall remain separate evaluation questions.

Certification requires prospective work on the scientific gates. Held-out evaluation is deferred.
