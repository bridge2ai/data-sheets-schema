#!/usr/bin/env python3
"""Write the score tables of the VOICE_PEDIATRIC 2026-12-16q data PR from the published evaluation files.

Purpose: list the 18 root-scope v6 scorings of the three 2026-12-16q VOICE_PEDIATRIC records
  (3 generation replicates x rubric10/rubric20 x 3 scorings) in two tables, and print the
  registered score_gap_v1 quantities (notes/score_selection_policy_2026-11-26.md).
  Reads only overall_score numbers and file hashes, never evaluation text or record content.
Inputs: a checkout (--root, default .) holding scoring 1 under
  data/evaluation_llm/{rubric10,rubric20}_semantic/label_aware/<instrument>/ and scorings 2
  and 3 under data/evaluation_repeats/<instrument>/scoring_rep{2,3}/{family}_semantic/.
Outputs (refuses to overwrite either):
  data/evaluation_repeats/<instrument>/scorings_2026-12-16q.tsv, in the columns of that
  folder's scorings.tsv;
  notes/release_series_2026-12-16q/rubric_scores_root_scope_v6.tsv, one row per file;
  a summary on stdout.
Serves: the VOICE_PEDIATRIC 2026-12-16q canonical selection data PR (owner decision of
  2026-12-17). Date: 2026-12-17.
"""
import argparse, hashlib, json, math, statistics
from pathlib import Path

INSTR = "2026-11-25_codex-gpt-6-astra-ultra-fast_root-scope-v6"
LABEL = "2026-12-16q_claude-fable-5-2-claudecode-generic-v9_rep"
PROJECT = "VOICE_PEDIATRIC"

ap = argparse.ArgumentParser()
ap.add_argument("--root", default=".")
root = Path(ap.parse_args().root)
cells = []
for g in (1, 2, 3):
    for fam in ("rubric10", "rubric20"):
        for k in (1, 2, 3):
            name = f"{PROJECT}_{LABEL}{g}_evaluation.json"
            rel = (f"data/evaluation_llm/{fam}_semantic/label_aware/{INSTR}/{name}" if k == 1 else
                   f"data/evaluation_repeats/{INSTR}/scoring_rep{k}/{fam}_semantic/{name}")
            data = (root / rel).read_bytes()
            o = json.loads(data)["overall_score"]
            cells.append(dict(g=g, fam=fam, k=k, pts=o["total_points"], mx=o["max_points"],
                              pct=100.0 * o["total_points"] / o["max_points"],
                              sha=hashlib.sha256(data).hexdigest(), rel=rel))
scor = root / f"data/evaluation_repeats/{INSTR}/scorings_2026-12-16q.tsv"
tab = root / "notes/release_series_2026-12-16q/rubric_scores_root_scope_v6.tsv"
tab.parent.mkdir(parents=True, exist_ok=True)
with scor.open("x") as fh:
    fh.write("project\tgeneration_rep\trubric\tscoring\tstate\tpublished_attempt\tpoints\tmax_points\tsha256\tpath\trefused_attempts\trefusal_reason\n")
    for c in cells:
        fh.write(f"{PROJECT}\t{c['g']}\t{c['fam']}\t{c['k']}\tmeasured\t1\t{c['pts']}\t{c['mx']}\t{c['sha']}\t{c['rel']}\t0\t\n")
with tab.open("x") as fh:
    fh.write("project\treplicate\trubric\tscoring\ttotal_points\tmax_points\tpercent\tinstrument\tsha256\n")
    for c in cells:
        fh.write(f"{PROJECT}\t{c['g']}\t{c['fam']}\t{c['k']}\t{c['pts']}\t{c['mx']}\t{round(c['pct'], 1)}\t{INSTR}\t{c['sha']}\n")
pct = {(c["g"], c["fam"], c["k"]): c["pct"] for c in cells}
comb = {g: [(pct[(g, "rubric10", k)] + pct[(g, "rubric20", k)]) / 2 for k in (1, 2, 3)] for g in (1, 2, 3)}
ss = sum(sum((x - statistics.mean(v)) ** 2 for x in v) for v in comb.values())
df = sum(len(v) - 1 for v in comb.values())
s = math.sqrt(ss / df)
print(f"wrote {scor.relative_to(root)} and {tab.relative_to(root)}")
for g in (1, 2, 3):
    m10 = statistics.mean(pct[(g, "rubric10", k)] for k in (1, 2, 3))
    m20 = statistics.mean(pct[(g, "rubric20", k)] for k in (1, 2, 3))
    print(f"rep{g}: rubric10 mean {m10:.2f}%, rubric20 mean {m20:.2f}%, combined mean {statistics.mean(comb[g]):.2f}")
print(f"pooled s = {s:.3f} pp (df {df}); T = 2 s sqrt(2/3) = {2 * s * math.sqrt(2 / 3):.3f} pp")
