# Purpose: linter basis and per-concern reasons for the Q19 item of the ratings of one evaluation instrument, for the
# hand reading behind notes/q19_corrected_december_corpus_20261230.md. Copy of q19_linter_reasons_chorus_24a_20261226.py,
# whose fixed "2026-12-2" filter leaves out VOICE_PEDIATRIC 2026-12-16q and prints the ratings of both instruments.
# Input: worktree root and, optionally, the instrument folder. Output: text on stdout. Issue 7262, 2026-12-30.
import json, subprocess, sys
from collections import Counter
from pathlib import Path
from data_sheets_schema import q19_rationale_lint as lint
root = Path(sys.argv[1])
instrument = sys.argv[2] if len(sys.argv) > 2 else "2026-12-30_codex-gpt-6.3-astra-xhigh_root-scope-v6"
allb = Counter()
for f in subprocess.run(["git","-C",str(root),"ls-files","-z","data/evaluation_llm"],capture_output=True,text=True,check=True).stdout.split("\0"):
    if not f.endswith("_evaluation.json"): continue
    d = json.loads((root/f).read_text(encoding="utf-8"))
    if d.get("rubric") != "rubric20-semantic": continue
    r = lint.lint_q19(lint.q19_item(d)); allb[r.basis] += 1
    if Path(f).parent.name == instrument:
        print(Path(f).name.split("_claude-")[0], f.split("_")[-2], r.score, r.basis, r.verdict, [(x.concern, x.field, x.clause) for x in r.reasons])
print(allb)
