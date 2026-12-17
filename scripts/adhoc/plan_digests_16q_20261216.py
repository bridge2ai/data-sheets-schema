#!/usr/bin/env python3
"""Purpose: print, for each given scorer plan file, the file's sha256 and the canonical plan digest
that score_semantic_rubric_codex_20261125.py writes into its receipt as plan_sha256
(sha256 of json.dumps(plan, sort_keys=True)). A live run whose receipt carries the same digest
executed exactly the reviewed plan. Prints hashes only; plans embed the record and are never shown.
Inputs: one or more scorer plan files, each the plan.json that
  score_semantic_rubric_codex_20261125.py writes in plan mode or keeps in a run directory. The
  plans are not committed: each embeds the scored record and the machine-local run and
  repository paths. They are kept with the scoring evidence outside the repository.
Outputs: on stdout, one tab-separated line per plan: the file name, the sha256 of the file bytes
  and the canonical plan digest. Nothing is written.
Serves: the 18 root-scope v6 scorings of the 2026-12-16q VOICE_PEDIATRIC records (PR 7012): the
  digest of each reviewed plan, which a live run's receipt carries as plan_sha256, so that a
  receipt can be matched to the plan it executed. Date: 2026-12-16.
Author: Claude preparation agent for the 2026-12-16q VP scoring."""
import hashlib, json, pathlib, sys
for name in sys.argv[1:]:
    raw = pathlib.Path(name).read_bytes()
    plan = json.loads(raw)
    print(pathlib.Path(name).name, hashlib.sha256(raw).hexdigest(),
          hashlib.sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest(), sep="\t")
