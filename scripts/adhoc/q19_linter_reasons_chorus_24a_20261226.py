# Purpose: linter basis and per-concern reasons for the Q19 item of the three new CHORUS 2026-12-24a ratings and, for
# comparison, the six 2026-12-22b ones. Input: worktree root. Output: text on stdout. 2026-12-26.
import json, subprocess, sys
from collections import Counter
from pathlib import Path
from data_sheets_schema import q19_rationale_lint as lint
root = Path(sys.argv[1])
allb = Counter()
for f in subprocess.run(["git","-C",str(root),"ls-files","-z","data/evaluation_llm"],capture_output=True,text=True,check=True).stdout.split("\0"):
    if not f.endswith("_evaluation.json"): continue
    d = json.loads((root/f).read_text())
    if d.get("rubric") != "rubric20-semantic": continue
    r = lint.lint_q19(lint.q19_item(d)); allb[r.basis] += 1
    if "2026-12-2" in f:
        print(Path(f).name[:22], f.split("_")[-2], r.score, r.basis, [(x.concern, x.field, x.clause[:70]) for x in r.reasons])
print(allb)
