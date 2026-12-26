# Purpose: print the enclosing fields, Q19 parents, linter reasons and slot-vocabulary strings of the six
# CHORUS 2026-12-24a scoring-1 evaluations, for the hand reading behind the Q19 corpus note. Input: the worktree
# evaluations and q19_measurement.json. Output: JSON on stdout. 2026-12-26.
import json, sys
from pathlib import Path
from data_sheets_schema import q19_rationale_lint as lint
root, meas = Path(sys.argv[1]), json.load(open(sys.argv[2]))
slot = lint.REPRESENTATION_CONCERNS["empty_slot"]
def strings(v, p=""):
    if isinstance(v, str): yield p, v
    elif isinstance(v, dict):
        for k, c in v.items(): yield from strings(c, p + "/" + str(k))
    elif isinstance(v, list):
        for i, c in enumerate(v): yield from strings(c, p + "/" + str(i))
added = {a["sentence"] for a in meas["added_outside_sentences"]}
out = {}
for name in meas["added_documents"]:
    d = json.loads((root / name).read_text())
    key = d["rubric"] + " " + name.split("_")[-2]
    row = {"slot_strings": []}
    for p, t in strings(d):
        for s in lint._SENTENCE.split(t):
            s = s.strip()
            if s and slot.search(s):
                row["slot_strings"].append({"p": p, "s": s, "match": slot.search(s).group(0),
                    "marker": [m.group(0) for m in lint._EMPTINESS.finditer(s)], "new": s in added})
    if d["rubric"] == "rubric20-semantic":
        row["q1"] = d["categories"][0]["questions"][0]
        row["issues"] = d["semantic_analysis"]["issues_detected"]
        item = lint.q19_item(d)
        row["q19"] = item
        r = lint.lint_q19(item)
        row["q19_lint"] = [{"concern": x.concern, "sentence": x.sentence, "clause": x.clause} for x in r.reasons]
        row["q19_lint_obj"] = repr(r)[:3000]
    out[key] = row
print(json.dumps(out, indent=1, ensure_ascii=False))
