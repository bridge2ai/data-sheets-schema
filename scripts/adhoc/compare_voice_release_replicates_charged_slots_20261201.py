#!/usr/bin/env python3
"""Print the slots the VOICE rep2-against-rep3 comparison names, for replicates 1, 2 and 3.

Those are the slots the rep2 and rep3 content reviews charged, and the tool name of README
item 8 (machine_annotation_tools), which no review charged. rep1's two charged slots (rules
07 and 29) are not printed. It prints selected fields of each entry, and an absent slot prints
as [] or null, like an empty one.

Purpose: the owner asked on 2026-12-01 about VOICE rep2's versions_available (it lists 1.1,
whose files the source says are no longer available). Under the content-review rule of
notes/score_selection_policy_2026-11-26.md a finding counts against a replicate only where
its siblings carry a different value, and only by the owner's ruling. This script prints the
values the comparison in notes/release_series_2026-11-25/CANONICAL_SELECTION.md ("Questions
of 2026-12-01") rests on. It judges nothing.
Inputs: repository root (default "."). Reads the three VOICE full records of the release
series 2026-11-25c_claude-fable-5-2-claudecode-generic-v9 (method claudecode_release).
Outputs: JSON on stdout.
Serves: PR 6491; issue 6495 (the owner's ruling).
Date: 2026-12-01.
"""

import json
import sys
from pathlib import Path

import yaml

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
LABEL = "2026-11-25c_claude-fable-5-2-claudecode-generic-v9_rep"
PEOPLE = ("Rudzicz", "Ravitsky", "Jenkins", "Awan")


def person(entry):
    inner = entry.get("principal_investigator") if isinstance(entry.get("principal_investigator"), dict) else entry
    return inner, str(inner.get("name") or entry.get("name") or "")


def main():
    out = {}
    for rep in ("1", "2", "3"):
        path = ROOT / "data/d4d_concatenated/claudecode_release" / f"{LABEL}{rep}" / "VOICE_d4d.yaml"
        doc = yaml.safe_load(path.read_text(encoding="utf-8"))
        creators = {}
        for entry in doc.get("creators") or []:
            if not isinstance(entry, dict):
                continue
            inner, name = person(entry)
            if any(p in name for p in PEOPLE):
                creators[name] = {"affiliations": inner.get("affiliations") or entry.get("affiliations"),
                                  "source_caveats": entry.get("source_caveats") or inner.get("source_caveats")}
        out[f"rep{rep}"] = {
            "versions_available": (doc.get("version_access") or {}).get("versions_available"),
            "language": doc.get("language"),
            "maintainers": [m.get("name") for m in doc.get("maintainers") or [] if isinstance(m, dict)],
            "machine_annotation_tools": [t.get("tools") for t in doc.get("machine_annotation_tools") or [] if isinstance(t, dict)],
            "related_datasets_relationship_type": [r.get("relationship_type") for r in doc.get("related_datasets") or [] if isinstance(r, dict)],
            "collection_mechanisms": [{"name": c.get("name"), "text": " ".join(str(c.get("description") or c.get("mechanism_details") or "").split())}
                                      for c in doc.get("collection_mechanisms") or [] if isinstance(c, dict)],
            "subpopulations": [{"name": s.get("name"), "identification": s.get("identification")}
                               for s in doc.get("subpopulations") or [] if isinstance(s, dict)],
            "creators_named_in_rep3_review": creators,
        }
    print(json.dumps(out, indent=1, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main()
