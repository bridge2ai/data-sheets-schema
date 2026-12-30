#!/usr/bin/env python3
"""Collect the 30 scorings of the five corrected December datasheets into the data change, and tabulate them.

Purpose: scoring 1 was written into this checkout by the scorer. Copy scorings 2 and 3 from their checkouts to
  data/evaluation_repeats/<instrument>/scoring_rep{2,3}/ (byte for byte, never replacing a file that differs), bind every
  file to exactly one accepted scorer receipt, write the score and receipt tables, and print the means and the registered
  score_gap_v1 spread (notes/score_selection_policy_2026-11-26.md) with the published scores of the uncorrected texts
  beside them. Those come from another evaluator (gpt-6-astra at ultra): a difference between the two mixes the
  correction of the text with the change of evaluator, so none is printed.
Reads only overall_score numbers, hashes and receipt/plan metadata, never evaluation text or record content.
Inputs: --root CHECKOUT (default .; the -s2 and -s3 checkouts lie beside it); --receipts DIR, the scorer's run root.
Outputs: the copies; notes/corrected_december_scores_2026-12-30/{rubric_scores,scoring_receipts}.tsv; a summary on stdout.
  An existing table that differs is replaced only with --replace.
Serves: the owner's choice of evaluator in the lead tab, 2026-12-30T02:21:11Z; issue 7248. Date: 2026-12-30.
"""
import argparse, hashlib, json, math, re, statistics
from pathlib import Path
from typing import NoReturn

INSTR = "2026-12-30_codex-gpt-6.3-astra-xhigh_root-scope-v6"
OLD = "2026-11-25_codex-gpt-6-astra-ultra-fast_root-scope-v6"
TAIL = "_claude-fable-5-2-claudecode-generic-v9_rep"
RECORDS = (("AI_READI", "2026-12-22b", 2), ("CHORUS", "2026-12-24a", 2), ("CM4AI", "2026-12-29a", 2),
           ("VOICE", "2026-12-22b", 3), ("VOICE_PEDIATRIC", "2026-12-16q", 1))
FAMS, SCORINGS = ("rubric10", "rubric20"), (1, 2, 3)
RUN = re.compile(r"^s([123])-(.+)-(\d\d[a-z])-rep(\d)-(rubric10|rubric20)-(\d\d)$")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def fail(message) -> NoReturn:
    raise SystemExit("refused: " + message)


ap = argparse.ArgumentParser()
ap.add_argument("--root", default=".")
ap.add_argument("--receipts", required=True)
ap.add_argument("--replace", action="store_true")
args = ap.parse_args()
root = Path(args.root).resolve()

runs = {}
for directory in sorted(p for p in Path(args.receipts).iterdir() if p.is_dir()):
    m = RUN.match(directory.name) or fail(f"unexpected run directory {directory.name}")
    plan_bytes, receipt_bytes = (directory / "plan.json").read_bytes(), (directory / "receipt.json").read_bytes()
    plan, receipt = json.loads(plan_bytes), json.loads(receipt_bytes)
    k, project, g, fam = int(m[1]), m[2].replace("-", "_").upper(), int(m[4]), m[5]
    series = "2026-12-" + m[3]
    if (project, series, g) not in RECORDS:
        fail(f"{directory.name}: not one of the five records")
    label = f"{series}{TAIL}{g}"
    record = f"data/d4d_concatenated/claudecode_release/{label}/{project}_d4d.yaml"
    want = {"project": project, "label": label, "rubric": f"{fam}-semantic", "instrument_id": INSTR, "d4d_file": record}
    if any(plan["identity"].get(key) != value for key, value in want.items()):
        fail(f"{directory.name}: plan identity is not the cell its name says")
    if plan["deterministic_fields"]["metadata"]["input_sha256"] != sha((root / record).read_bytes()):
        fail(f"{directory.name}: plan names other record bytes than the committed record")
    model = receipt.get("evaluation_model") or {}
    accepted = (receipt.get("status") == "VALIDATED_AND_PUBLISHED" and receipt.get("codex_exit") == 0
                and receipt.get("validator_exit") == 0 and receipt.get("auth_copy_absent") is True
                and receipt.get("plan_sha256") == sha(json.dumps(plan, sort_keys=True).encode())
                and receipt.get("output_sha256") == receipt.get("validator_input_sha256")
                and (model.get("name"), model.get("effort")) == ("gpt-6.3-astra", "xhigh"))
    runs.setdefault((project, series, g, fam, k), []).append(dict(
        job=directory.name, attempt=int(m[6]), accepted=accepted, r=receipt, model=model,
        cli=",".join(sorted({str(log.get("cli_version")) for log in model.get("session_logs", [])})),
        plan_sha=sha(plan_bytes), receipt_sha=sha(receipt_bytes)))

cells = []
for project, series, g in RECORDS:
    name = f"{project}_{series}{TAIL}{g}_evaluation.json"
    for fam in FAMS:
        first = f"data/evaluation_llm/{fam}_semantic/label_aware/{INSTR}/{name}"
        for k in SCORINGS:
            attempts = runs.get((project, series, g, fam, k), [])
            good = [r for r in attempts if r["accepted"]]
            if len(good) != 1 or any(r["attempt"] > good[0]["attempt"] for r in attempts):
                fail(f"{project} {fam} scoring {k}: {len(good)} accepted runs of {len(attempts)}, need one, the last")
            rel = first if k == 1 else f"data/evaluation_repeats/{INSTR}/scoring_rep{k}/{fam}_semantic/{name}"
            if k > 1:
                data, target = (Path(f"{root}-s{k}") / first).read_bytes(), root / rel
                if target.exists() and target.read_bytes() != data:
                    fail(f"{rel} exists and differs")
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
            data = (root / rel).read_bytes()
            if sha(data) != good[0]["r"]["output_sha256"]:
                fail(f"{rel}: bytes differ from the validated output")
            o = json.loads(data)["overall_score"]
            old = root / (first if k == 1 else rel).replace(INSTR, OLD)
            before = json.loads(old.read_bytes())["overall_score"]
            cells.append(dict(p=project, s=series, g=g, fam=fam, k=k, pts=o["total_points"], mx=o["max_points"],
                              pct=100 * o["total_points"] / o["max_points"], sha=sha(data), rel=rel, attempt=good[0]["attempt"],
                              refused=len(attempts) - 1, old=100 * before["total_points"] / before["max_points"]))

out = root / "notes/corrected_december_scores_2026-12-30"
out.mkdir(parents=True, exist_ok=True)
scores = "project\tseries\tgeneration_rep\trubric\tscoring\tpublished_attempt\trefused_attempts\ttotal_points\tmax_points\tpercent\tinstrument\tsha256\tpath\n" + "".join(
    f"{c['p']}\t{c['s']}\t{c['g']}\t{c['fam']}\t{c['k']}\t{c['attempt']}\t{c['refused']}\t{c['pts']}\t{c['mx']}\t{round(c['pct'], 1)}\t{INSTR}\t{c['sha']}\t{c['rel']}\n" for c in cells)
receipts = "project\tseries\tgeneration_rep\trubric\tscoring\tjob\tattempt\tstatus\tcodex_exit\tvalidator_exit\tevaluation_model\teffort\tcodex_cli\tstarted_utc\tfinished_utc\toutput_sha256\tplan_json_sha256\treceipt_json_sha256\n" + "".join(
    f"{p}\t{s}\t{g}\t{fam}\t{k}\t{r['job']}\t{r['attempt']}\t{r['r'].get('status')}\t{r['r'].get('codex_exit')}\t{r['r'].get('validator_exit')}\t{r['model'].get('name')}\t{r['model'].get('effort')}\t{r['cli']}\t{r['r'].get('started_utc')}\t{r['r'].get('finished_utc')}\t{r['r'].get('output_sha256')}\t{r['plan_sha']}\t{r['receipt_sha']}\n"
    for (p, s, g, fam, k), attempts in sorted(runs.items()) for r in sorted(attempts, key=lambda r: r["attempt"]))
for path, text in ((out / "rubric_scores.tsv", scores), (out / "scoring_receipts.tsv", receipts)):
    if path.exists() and path.read_text() != text and not args.replace:
        fail(f"{path.relative_to(root)} exists and differs; pass --replace to rewrite it")
    path.write_text(text)
    print(f"wrote {path.relative_to(root)}")
print(f"{len(cells)} scorings, {sum(c['refused'] for c in cells)} refused attempts, every file bound to its receipt")


def spread(groups):
    ss = sum(sum((x - statistics.mean(v)) ** 2 for x in v) for v in groups)
    return math.sqrt(ss / sum(len(v) - 1 for v in groups))


for key, title in (("pct", f"corrected texts, {INSTR}"), ("old", f"texts before the corrections, {OLD} (another evaluator: do not subtract)")):
    combined = []
    print(f"== {title}")
    for project, series, g in RECORDS:
        val = {(c["fam"], c["k"]): c[key] for c in cells if c["p"] == project}
        combined.append([(val["rubric10", k] + val["rubric20", k]) / 2 for k in SCORINGS])
        print(f"{project} {series} rep{g}: " + "; ".join(
            f"{fam} {[round(val[fam, k], 1) for k in SCORINGS]} mean {statistics.mean(val[fam, k] for k in SCORINGS):.1f}%" for fam in FAMS)
            + f"; combined mean {statistics.mean(combined[-1]):.2f}")
    s = spread(combined)
    print(f"pooled s of the combined score {s:.3f} points (df {2 * len(combined)}); T = 2 s sqrt(2/3) = {2 * s * math.sqrt(2 / 3):.3f}")
