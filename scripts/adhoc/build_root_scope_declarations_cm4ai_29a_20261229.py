#!/usr/bin/env python3
"""Purpose: write, or check, the root-scope declarations of the three CM4AI records of series 2026-12-29a
(claudecode_release, runs 1 to 3), one per record: data/evaluation_scope/2026-12-29a/<label>/CM4AI.scope.json with
exactly the keys policy (root_dataset_v1), input_sha256 (sha256 of the record's bytes) and reason.
The files in the scoring checkouts were written by the scoring wrapper, which binds machine-local paths and is kept
outside the repository. This script holds the same reason text and serialization, so it reproduces them byte for byte.
Adapted from build_root_scope_declarations_chorus_24a_20261226.py; the reason differs only in the series name.
A record is hashed, never parsed or printed. An existing file is never overwritten.
Inputs: argv[1] repository root. Outputs: a line per file on stdout ("identical" or "written");
exit 1 if an existing file differs or a record is missing.
Serves: the 2026-12-29a data PR, issue 7248. Date: 2026-12-29."""
import hashlib
import json
import pathlib
import sys

SERIES = "2026-12-29a"
LABEL = SERIES + "_claude-fable-5-2-claudecode-generic-v9_rep"
REASON = ("The owner selected the complete submitted datasheet as the common comparison unit for every record of "
          f"series {SERIES}. Component entries remain part of that unmodified record; this declaration does not "
          "assert identical underlying release coverage or infer applicability predicates.")


def main(root):
    failed = False
    for project in ("CM4AI",):
        for replicate in (1, 2, 3):
            label = f"{LABEL}{replicate}"
            record = root / "data/d4d_concatenated/claudecode_release" / label / f"{project}_d4d.yaml"
            out = root / "data/evaluation_scope" / SERIES / label / f"{project}.scope.json"
            if not record.is_file():
                print("MISSING RECORD", record.relative_to(root))
                failed = True
                continue
            digest = hashlib.sha256(record.read_bytes()).hexdigest()
            text = json.dumps({"input_sha256": digest, "policy": "root_dataset_v1", "reason": REASON},
                              indent=2, sort_keys=True) + "\n"
            if out.exists():
                same = out.read_bytes() == text.encode()
                failed = failed or not same
                state = "identical" if same else "DIFFERS"
            else:
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_text(text)
                state = "written"
            print(state, out.relative_to(root), digest[:16])
    return 1 if failed else 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: build_root_scope_declarations_cm4ai_29a_20261229.py REPOSITORY_ROOT")
    sys.exit(main(pathlib.Path(sys.argv[1]).resolve()))
