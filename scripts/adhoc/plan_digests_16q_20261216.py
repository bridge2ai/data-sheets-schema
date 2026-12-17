#!/usr/bin/env python3
"""Purpose: print, for each given scorer plan file, the file's sha256 and the canonical plan digest
that score_semantic_rubric_codex_20261125.py writes into its receipt as plan_sha256
(sha256 of json.dumps(plan, sort_keys=True)). A live run whose receipt carries the same digest
executed exactly the reviewed plan. Prints hashes only; plans embed the record and are never shown.
Inputs: plan file paths. Outputs: one tab-separated line per plan on stdout.
Serves: lead brief scoring_2026-12-16q/brief_prepare.md, steps 5 and 6. Date: 2026-12-16.
Author: Claude preparation agent for the 2026-12-16q VP scoring."""
import hashlib, json, pathlib, sys
for name in sys.argv[1:]:
    raw = pathlib.Path(name).read_bytes()
    plan = json.loads(raw)
    print(pathlib.Path(name).name, hashlib.sha256(raw).hexdigest(),
          hashlib.sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest(), sep="\t")
