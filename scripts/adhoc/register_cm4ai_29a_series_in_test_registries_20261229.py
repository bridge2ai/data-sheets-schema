#!/usr/bin/env python3
"""Purpose: register the committed data of release series 2026-12-29a (CM4AI, runs 1 to 3) in the test registries:
instrument manifest (+6 scoring-1 files, copied from the 2026-12-24a entries of the same instrument), report-claims origins
(+3 blocks written by `d4d provenance record`) and the reviewer basis (the three reviews' own model).
Inputs: the checkout given as argument 1 (default .), with the records and the scorings already copied in.
Outputs: tests/data/{evaluation_instruments,report_claims_origins,reviewer_basis}.json, changed in place; a second run
changes nothing. All three are computed before any is written. The pinned corpus counts in tests/*.py are not touched.
Serves: the 2026-12-29a data PR, issue 7248. Date: 2026-12-29.
Adapted from register_chorus_24a_series_in_test_registries_20261226.py.
"""
import json, sys
from pathlib import Path
import yaml

root = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
STEM = "2026-12-29a_claude-fable-5-2-claudecode-generic-v9"
OLD = "CHORUS_2026-12-24a_claude-fable-5-2-claudecode-generic-v9_rep"
CORE = "data/d4d_concatenated/claudecode_release_core"
cells = [("CM4AI", g) for g in (1, 2, 3)]


def load(name):
    text = (root / "tests/data" / name).read_text()
    return text, json.loads(text)


pending = []


def save(name, old, data, indent, ascii_):
    """Keep the new text; the files are written together at the end."""
    pending.append((name, old, json.dumps(data, indent=indent, ensure_ascii=ascii_) + ("\n" if old.endswith("\n") else "")))


def style(text, data):
    for indent in (1, 2, 4):
        for ascii_ in (True, False):
            if json.dumps(data, indent=indent, ensure_ascii=ascii_) == text.rstrip("\n"):
                return indent, ascii_
    raise SystemExit("cannot reproduce the file's own JSON style")


def insert_sorted(mapping, new):
    """Add keys, each before the first existing key that sorts after it, keeping the existing order."""
    items = [(k, v) for k, v in mapping.items() if k not in new]
    for k, v in sorted(new.items()):
        at = next((i for i, (e, _) in enumerate(items) if e > k), len(items))
        items.insert(at, (k, v))
    mapping.clear(); mapping.update(items)


text, data = load("evaluation_instruments.json"); fmt = style(text, data)
added = 0
def walk(node):
    global added
    if not isinstance(node, dict): return
    old = [k for k in node if OLD in k]
    if old:
        folder, value = old[0].split(OLD)[0], node[old[0]]
        fam = "rubric10_semantic" if value["composition"]["source_path"].endswith("rubric10-semantic.md") else "rubric20_semantic"
        new = {}
        for p, g in cells:
            f = root / "data/evaluation_llm" / fam / (folder + f"{p}_{STEM}_rep{g}_evaluation.json")
            assert f.is_file(), f
            new[folder + f.name] = value
        insert_sorted(node, new); added += len(new); return
    for v in node.values(): walk(v)
walk(data); assert added == 6, added
save("evaluation_instruments.json", text, data, *fmt)

text, data = load("report_claims_origins.json"); fmt = style(text, data)
paths = [f"{CORE}/{STEM}_rep{g}/{p}_provenance.yaml" for g in (1, 2, 3) for p in ("CM4AI",)]
for p in paths:
    block = yaml.safe_load((root / p).read_text())["report_claims"]
    assert block["recorded_by"] == "d4d provenance record" and "no_removals_sentinel" in block, p
insert_sorted(data["v8_origins"], {p: "d4d provenance record" for p in paths})
data["v8_no_removals_sentinel"] += [p for p in paths if p not in data["v8_no_removals_sentinel"]]
note = (" Extension of 2026-12-29: v8_origins and v8_no_removals_sentinel register the 3 release-runtime generic-v9 records of "
        "series 2026-12-29a (claudecode_release_core, CM4AI, runs 1-3), written inline by `d4d provenance record` "
        "in the same way and carrying the same key and label.")
if note not in data["scope"]: data["scope"] += note
save("report_claims_origins.json", text, data, *fmt)

text, data = load("reviewer_basis.json"); fmt = style(text, data)
models = {yaml.safe_load((root / CORE / f"{STEM}_rep{g}" / f"{p}_review.yaml").read_text())["model"] for p, g in cells}
data["arms"][STEM] = {"a": sorted(models)}
save("reviewer_basis.json", text, data, *fmt)

for name, old, text in pending:
    (root / "tests/data" / name).write_text(text)
    print(name, "changed" if text != old else "unchanged")
print("reviewer", sorted(models))
