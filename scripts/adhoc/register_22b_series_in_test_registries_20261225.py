#!/usr/bin/env python3
"""Purpose: register the committed data of release series 2026-12-22b (AI_READI and VOICE, three replicates each) in the
test registries: instrument manifest (+12 scoring-1 files, copied from the 2026-12-16q entries of the same instrument),
report-claims origins (+6 blocks written by `d4d provenance record`) and the reviewer basis (the two reviews' own model).
Inputs: the checkout given as argument 1 (default .). Outputs: tests/data/{evaluation_instruments,report_claims_origins,
reviewer_basis}.json, changed in place; a second run changes nothing. Serves: the 2026-12-22b data PR. Date: 2026-12-25.
"""
import json, sys
from pathlib import Path
import yaml

root = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
STEM = "2026-12-22b_claude-fable-5-2-claudecode-generic-v9"
OLD = "VOICE_PEDIATRIC_2026-12-16q_claude-fable-5-2-claudecode-generic-v9_rep"
CORE = "data/d4d_concatenated/claudecode_release_core"
cells = [(p, g) for p in ("AI_READI", "VOICE") for g in (1, 2, 3)]


def load(name):
    text = (root / "tests/data" / name).read_text()
    return text, json.loads(text)


def save(name, old, data, indent, ascii_):
    text = json.dumps(data, indent=indent, ensure_ascii=ascii_) + ("\n" if old.endswith("\n") else "")
    (root / "tests/data" / name).write_text(text)
    print(name, "changed" if text != old else "unchanged")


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
walk(data); assert added == 12, added
save("evaluation_instruments.json", text, data, *fmt)

text, data = load("report_claims_origins.json"); fmt = style(text, data)
paths = [f"{CORE}/{STEM}_rep{g}/{p}_provenance.yaml" for g in (1, 2, 3) for p in ("AI_READI", "VOICE")]
for p in paths:
    block = yaml.safe_load((root / p).read_text())["report_claims"]
    assert block["recorded_by"] == "d4d provenance record" and "no_removals_sentinel" in block, p
insert_sorted(data["v8_origins"], {p: "d4d provenance record" for p in paths})
data["v8_no_removals_sentinel"] += [p for p in paths if p not in data["v8_no_removals_sentinel"]]
note = (" Extension of 2026-12-25: v8_origins and v8_no_removals_sentinel register the 6 release-runtime generic-v9 records of "
        "series 2026-12-22b (claudecode_release_core, AI_READI and VOICE, reps 1-3), written inline by `d4d provenance record` "
        "in the same way and carrying the same key and label.")
if note not in data["scope"]: data["scope"] += note
save("report_claims_origins.json", text, data, *fmt)

text, data = load("reviewer_basis.json"); fmt = style(text, data)
models = {yaml.safe_load((root / CORE / f"{STEM}_rep{g}" / f"{p}_review.yaml").read_text())["model"] for p, g in (("AI_READI", 2), ("VOICE", 3))}
data["arms"][STEM] = {"a": sorted(models)}
save("reviewer_basis.json", text, data, *fmt)
print("reviewer", sorted(models))
