#!/usr/bin/env python3
"""Write the score tables of the VOICE_PEDIATRIC 2026-12-16q data PR from the published evaluation files
and the scorer's receipts.

Purpose: list the 18 root-scope v6 scorings of the three 2026-12-16q VOICE_PEDIATRIC records
  (3 generation replicates x rubric10/rubric20 x 3 scorings) in two tables, take each cell's
  state, published attempt and refusals from the scorer's run receipts, list those receipts by
  hash, and print the registered score_gap_v1 quantities (notes/score_selection_policy_2026-11-26.md).
  Reads only overall_score numbers, file hashes and receipt/plan metadata, never evaluation
  text or record content.
Inputs:
  --root CHECKOUT (default .) holding scoring 1 under
    data/evaluation_llm/{rubric10,rubric20}_semantic/label_aware/<instrument>/ and scorings 2
    and 3 under data/evaluation_repeats/<instrument>/scoring_rep{2,3}/{family}_semantic/;
  --receipts DIR, the scorer's retained run root (kept outside the repository): one directory
    per run, named voice-pediatric-16q-rep<g>-<rubric>-<NN> for scoring 1 and with the prefix
    s2- or s3- for scorings 2 and 3 (NN is the attempt), each holding plan.json and receipt.json.
    Every run directory there must have that form and hold both files, and every cell must have
    exactly one accepted run, its last attempt, whose validated output hash equals the committed
    file's (issue 7075).
Outputs (an existing file that differs is replaced only with --replace):
  data/evaluation_repeats/<instrument>/scorings_2026-12-16q.tsv, in the columns of that
    folder's scorings.tsv, state/published_attempt/refused_attempts/refusal_reason from the
    receipts;
  notes/release_series_2026-12-16q/rubric_scores_root_scope_v6.tsv, one row per file;
  notes/release_series_2026-12-16q/scoring_receipts_2026-12-16q.tsv, one row per run: the
    receipt's acceptance fields and the sha256 of its plan.json and receipt.json bytes, so the
    retained receipts can be matched to the cells later (no machine-local path);
  a summary on stdout.
Serves: the VOICE_PEDIATRIC 2026-12-16q canonical selection data PR 7012 (owner decision of
  2026-12-17); the receipt reading is issue 7022. Date: 2026-12-17.
"""
import argparse, hashlib, json, math, re, statistics
from pathlib import Path
from typing import NoReturn

INSTR = "2026-11-25_codex-gpt-6-astra-ultra-fast_root-scope-v6"
LABEL = "2026-12-16q_claude-fable-5-2-claudecode-generic-v9_rep"
PROJECT = "VOICE_PEDIATRIC"
METHOD = "claudecode_release"
RUN = re.compile(r"^(?:s(?P<k>[23])-)?voice-pediatric-16q-rep(?P<g>[123])-(?P<fam>rubric10|rubric20)-(?P<n>\d\d)$")
ACCEPTED = "VALIDATED_AND_PUBLISHED"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def fail(message) -> NoReturn:
    raise SystemExit("refused: " + message)


ap = argparse.ArgumentParser()
ap.add_argument("--root", default=".")
ap.add_argument("--receipts", required=True)
ap.add_argument("--replace", action="store_true")
args = ap.parse_args()
root = Path(args.root)

runs = {}
for directory in sorted(Path(args.receipts).iterdir()):
    if not directory.is_dir():
        continue
    m = RUN.match(directory.name)
    if not m:
        fail(f"unexpected run directory in the receipt root: {directory.name}")
    missing = [name for name in ("plan.json", "receipt.json") if not (directory / name).is_file()]
    if missing:
        fail(f"{directory.name}: no {' and no '.join(missing)}")
    plan_bytes = (directory / "plan.json").read_bytes()
    receipt_bytes = (directory / "receipt.json").read_bytes()
    plan, receipt = json.loads(plan_bytes), json.loads(receipt_bytes)
    g, fam, k, n = int(m["g"]), m["fam"], int(m["k"] or 1), int(m["n"])
    record = f"data/d4d_concatenated/{METHOD}/{LABEL}{g}/{PROJECT}_d4d.yaml"
    identity = plan.get("identity") or {}
    want = {"project": PROJECT, "method": METHOD, "label": f"{LABEL}{g}",
            "rubric": f"{fam}-semantic", "instrument_id": INSTR, "d4d_file": record}
    if any(identity.get(key) != value for key, value in want.items()):
        fail(f"{directory.name}: plan identity is not the cell its name says")
    metadata = ((plan.get("deterministic_fields") or {}).get("metadata") or {})
    if metadata.get("input_sha256") != sha((root / record).read_bytes()):
        fail(f"{directory.name}: plan names other record bytes than the committed record")
    accepted = (receipt.get("status") == ACCEPTED
                and receipt.get("codex_exit") == 0 and receipt.get("validator_exit") == 0
                and receipt.get("auth_copy_absent") is True
                and receipt.get("plan_sha256") == sha(json.dumps(plan, sort_keys=True).encode())
                and receipt.get("output") == plan.get("output")
                and receipt.get("output_sha256") == receipt.get("validator_input_sha256"))
    logs = ((receipt.get("evaluation_model") or {}).get("session_logs") or [])
    runs.setdefault((g, fam, k), []).append(dict(
        job=directory.name, attempt=n, accepted=accepted, status=receipt.get("status"),
        codex_exit=receipt.get("codex_exit"), validator_exit=receipt.get("validator_exit"),
        output_sha=receipt.get("output_sha256"), failure=receipt.get("failure"),
        model=(receipt.get("evaluation_model") or {}).get("name"),
        effort=(receipt.get("evaluation_model") or {}).get("effort"),
        cli=",".join(sorted({str(item.get("cli_version")) for item in logs})),
        started=receipt.get("started_utc"), finished=receipt.get("finished_utc"),
        plan_file_sha=sha(plan_bytes), receipt_sha=sha(receipt_bytes)))

cells = []
for g in (1, 2, 3):
    for fam in ("rubric10", "rubric20"):
        for k in (1, 2, 3):
            name = f"{PROJECT}_{LABEL}{g}_evaluation.json"
            rel = (f"data/evaluation_llm/{fam}_semantic/label_aware/{INSTR}/{name}" if k == 1 else
                   f"data/evaluation_repeats/{INSTR}/scoring_rep{k}/{fam}_semantic/{name}")
            data = (root / rel).read_bytes()
            o = json.loads(data)["overall_score"]
            attempts = runs.get((g, fam, k), [])
            good = [r for r in attempts if r["accepted"]]
            if len(good) != 1:
                fail(f"rep{g} {fam} scoring {k}: {len(good)} accepted runs in the receipt root, need 1")
            if good[0]["output_sha"] != sha(data):
                fail(f"rep{g} {fam} scoring {k}: committed bytes differ from the validated output")
            refused = sorted((r for r in attempts if not r["accepted"]), key=lambda r: r["attempt"])
            if any(r["attempt"] > good[0]["attempt"] for r in refused):
                fail(f"rep{g} {fam} scoring {k}: a refused attempt follows the accepted attempt "
                     f"{good[0]['attempt']:02d}; the published attempt must be the last")
            reason = "; ".join(str(r["failure"] or r["status"])[:200].replace("\t", " ").replace("\n", " ")
                               for r in refused)
            cells.append(dict(g=g, fam=fam, k=k, pts=o["total_points"], mx=o["max_points"],
                              pct=100.0 * o["total_points"] / o["max_points"],
                              sha=sha(data), rel=rel, state="measured", attempt=good[0]["attempt"],
                              refused=len(refused), reason=reason))
# Every run belongs to a cell: RUN admits only the 18 cells' names, and any other
# directory was refused above (issue 7075).

scor_lines = ["project\tgeneration_rep\trubric\tscoring\tstate\tpublished_attempt\tpoints\tmax_points\tsha256\tpath\trefused_attempts\trefusal_reason\n"]
for c in cells:
    scor_lines.append(f"{PROJECT}\t{c['g']}\t{c['fam']}\t{c['k']}\t{c['state']}\t{c['attempt']}\t{c['pts']}\t{c['mx']}\t{c['sha']}\t{c['rel']}\t{c['refused']}\t{c['reason']}\n")
tab_lines = ["project\treplicate\trubric\tscoring\ttotal_points\tmax_points\tpercent\tinstrument\tsha256\n"]
for c in cells:
    tab_lines.append(f"{PROJECT}\t{c['g']}\t{c['fam']}\t{c['k']}\t{c['pts']}\t{c['mx']}\t{round(c['pct'], 1)}\t{INSTR}\t{c['sha']}\n")
rec_lines = ["project\tgeneration_rep\trubric\tscoring\tjob\tattempt\tstatus\tcodex_exit\tvalidator_exit\tevaluation_model\teffort\tcodex_cli\tstarted_utc\tfinished_utc\toutput_sha256\tplan_json_sha256\treceipt_json_sha256\n"]
for (g, fam, k), attempts in sorted(runs.items()):
    for r in sorted(attempts, key=lambda r: r["attempt"]):
        rec_lines.append(f"{PROJECT}\t{g}\t{fam}\t{k}\t{r['job']}\t{r['attempt']}\t{r['status']}\t{r['codex_exit']}\t{r['validator_exit']}\t{r['model']}\t{r['effort']}\t{r['cli']}\t{r['started']}\t{r['finished']}\t{r['output_sha']}\t{r['plan_file_sha']}\t{r['receipt_sha']}\n")

outputs = {root / f"data/evaluation_repeats/{INSTR}/scorings_2026-12-16q.tsv": "".join(scor_lines),
           root / "notes/release_series_2026-12-16q/rubric_scores_root_scope_v6.tsv": "".join(tab_lines),
           root / "notes/release_series_2026-12-16q/scoring_receipts_2026-12-16q.tsv": "".join(rec_lines)}
for path, text in outputs.items():
    if path.exists() and path.read_text() == text:
        print(f"unchanged {path.relative_to(root)}")
        continue
    if path.exists() and not args.replace:
        fail(f"{path.relative_to(root)} exists and differs; pass --replace to rewrite it")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    print(f"wrote {path.relative_to(root)}")

print(f"receipts: {sum(len(v) for v in runs.values())} runs, "
      f"{sum(r['accepted'] for v in runs.values() for r in v)} accepted, "
      f"{sum(c['refused'] for c in cells)} refused; every cell bound to its committed bytes")
pct = {(c["g"], c["fam"], c["k"]): c["pct"] for c in cells}
comb = {g: [(pct[(g, "rubric10", k)] + pct[(g, "rubric20", k)]) / 2 for k in (1, 2, 3)] for g in (1, 2, 3)}
ss = sum(sum((x - statistics.mean(v)) ** 2 for x in v) for v in comb.values())
df = sum(len(v) - 1 for v in comb.values())
s = math.sqrt(ss / df)
for g in (1, 2, 3):
    m10 = statistics.mean(pct[(g, "rubric10", k)] for k in (1, 2, 3))
    m20 = statistics.mean(pct[(g, "rubric20", k)] for k in (1, 2, 3))
    print(f"rep{g}: rubric10 mean {m10:.2f}%, rubric20 mean {m20:.2f}%, combined mean {statistics.mean(comb[g]):.2f}")
print(f"pooled s = {s:.3f} pp (df {df}); T = 2 s sqrt(2/3) = {2 * s * math.sqrt(2 / 3):.3f} pp")
