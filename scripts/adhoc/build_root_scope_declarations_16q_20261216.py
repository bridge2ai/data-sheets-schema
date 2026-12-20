#!/usr/bin/env python3
"""Purpose: write the root-scope declarations that the root-scope v6 instrument needs
for the 3 VOICE_PEDIATRIC records of series 2026-12-16q (claudecode_release, labels
2026-12-16q_claude-fable-5-2-claudecode-generic-v9_rep1..3), one per record:
data/evaluation_scope/2026-12-16q/<label>/VOICE_PEDIATRIC.scope.json with exactly the keys
policy (root_dataset_v1), input_sha256 (sha256 of the record's bytes) and reason.
The reason is the 2026-11-22b builder's (build_root_scope_declarations_22b_20261126.py)
word for word except for the series name, so the series' scope inputs differ only where
they must. The JSON serialization is that builder's too. Refuses to overwrite an existing
declaration. The record is hashed, never parsed or printed.
Authorization: the lead's brief of 2026-12-16 (scoring_2026-12-16q/brief_prepare.md) states
that the owner has approved the scoring of these three records; this script prepares inputs
only and starts no scoring.
Inputs: argv[1] repository root (the scoring checkout). Outputs: 3 files; a line per file on stdout.
Date: 2026-12-16. Author: Claude preparation agent for the 2026-12-16q VP scoring."""
import hashlib, json, pathlib, sys
root = pathlib.Path(sys.argv[1])
LABEL = "2026-12-16q_claude-fable-5-2-claudecode-generic-v9_rep"
REASON = ("The owner selected the complete submitted datasheet as the common comparison unit for every record of "
          "series 2026-12-16q. Component entries remain part of that unmodified record; this declaration does not "
          "assert identical underlying release coverage or infer applicability predicates.")
for g in (1, 2, 3):
    for project in ("VOICE_PEDIATRIC",):
        record = root / "data/d4d_concatenated/claudecode_release" / f"{LABEL}{g}" / f"{project}_d4d.yaml"
        out = root / "data/evaluation_scope/2026-12-16q" / f"{LABEL}{g}" / f"{project}.scope.json"
        if out.exists(): raise SystemExit(f"refusing to overwrite {out.relative_to(root)}")
        digest = hashlib.sha256(record.read_bytes()).hexdigest()
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps({"input_sha256": digest, "policy": "root_dataset_v1", "reason": REASON}, indent=2, sort_keys=True) + "\n")
        print(out.relative_to(root), digest[:16])
