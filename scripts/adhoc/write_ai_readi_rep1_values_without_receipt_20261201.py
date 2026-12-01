#!/usr/bin/env python3
"""Write the table of AI_READI rep1 values without a receipt, with who checked each and the bundle lines.

Purpose: the owner asked on 2026-12-01 whether to keep AI_READI rep1 as the release canonical.
Its provenance lists 39 receiptable values without a receipt. The content review of
2026-11-26 sampled 25 (pack items of kind slot_receiptless); their rows carry the review's
verdict and evidence, and every line number that evidence mentions (including a line it
cites against the value). The other 14 were read by
the lead on 2026-12-01 against the bundle the record hashed; the LEAD table below pairs each
cited line with a phrase that must occur on that line. The script refuses unless every
pair holds, every cited line is in the bundle, and the 25 and the 14 are exactly the
provenance list (no duplicates, list not truncated). The as_written column says whether the
value itself (underscores read as spaces) occurs on one of its cited lines; otherwise the
value is a label the record gives to what those lines state.
Inputs: repository root (default "."). Reads the rep1 provenance, review pack, review and
full record, and the bundle the provenance names (refused unless its md5 equals the
record's bundle_md5).
Outputs: notes/release_series_2026-11-25/ai_readi_rep1_values_without_receipt.tsv
Serves: PR 6491 (issue 6490 is its companion). Candidate lines were found with
scripts/adhoc/trace_unreceipted_values_ai_readi_rep1_20261201.py.
Date: 2026-12-01.
"""

import hashlib
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
LABEL = "2026-11-25c_claude-fable-5-2-claudecode-generic-v9_rep1"
CORE = ROOT / "data/d4d_concatenated/claudecode_release_core" / LABEL
FULL = ROOT / "data/d4d_concatenated/claudecode_release" / LABEL / "AI_READI_d4d.yaml"
OUT = ROOT / "notes/release_series_2026-11-25/ai_readi_rep1_values_without_receipt.tsv"

# path: ([(bundle line, phrase that must occur on that line), ...], what the lines say)
LEAD = {
    "subpopulations[0].name": ([(4344, "identify any demographic sub-populations"), (4345, '"response": "no"')],
        "the healthsheet question this entry answers, and its answer No"),
    "subpopulations[1].name": ([(4878, "recruited into one of four groups"), (5442, "recruited into one of four groups")],
        "the four study groups by diabetes status that the entry lists"),
    "known_biases[0].bias_type": ([(333, "there is selection bias"), (334, "known as volunteer bias")],
        "the protocol publication names the bias selection bias (volunteer bias)"),
    "sampling_strategies[1].name": ([(294, "participants are recruited in waves"), (305, "for each recruitment wave, a contact pool is identified"), (306, "by screening electronic health records")],
        "recruitment in waves, each wave's pool found by screening electronic health records"),
    "collection_mechanisms[1].name": ([(3091, "12 lead protocol"), (5642, "12-lead ecg")],
        "ECG data collected with the 12 lead protocol"),
    "collection_mechanisms[4].name": ([(458, "visual acuity and contrast sensitivity are assessed"), (461, "photopic letter visual acuity is measured")],
        "visual acuity is measured"),
    "collection_mechanisms[7].name": ([(119, "blood and urine collection for laboratory testing")],
        "the same words"),
    "collection_mechanisms[18].name": ([(377, "systolic blood pressure, diastolic blood pressure"), (4326, "blood pressure")],
        "systolic and diastolic blood pressure are measured; the device list (one long line) names the blood pressure devices"),
    "collection_mechanisms[19].name": ([(1814, "lensometer"), (4326, "nidek lm-600p auto lensometer")],
        "lensometer measurement; the device list (one long line) names the lensometers"),
    "direct_collection[0].collection_details": ([(4456, "the data was collected directly from participants across the three recruiting sites")],
        "the same sentence, in the healthsheet"),
    "prohibited_uses[0].name": ([(2530, "make clinical treatment decisions based on the data")],
        "licence clause A"),
    "prohibited_uses[1].name": ([(2548, "infringe the confidentiality"), (2550, "invade or compromise the privacy"), (2551, "attempt to identify or contact any data subject"), (2554, "cause harm or injury to any data subject")],
        "licence clause B"),
    "external_resources[0].name": ([(2240, "this is the documentation for the ai-readi dataset")],
        "the documentation site's own description"),
    "external_resources[7].name": ([(1716, "ai-readi: rethinking ai data collection"), (1720, "10.1038/s42255-024-01165-x")],
        "the title and DOI of the article the entry cites (Nat Metab 2024), which is in the bundle as its own file"),
}


def load(path):
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def norm(text):
    return " ".join(str(text).lower().split())


def scalar(value):
    if isinstance(value, bool):
        return "true" if value else "false"
    return " ".join(str(value).split())


LINE_REF = re.compile(r"\blines?\s+(\d+(?:\s*[-–]\s*\d+)?(?:(?:\s*,\s*|\s+and\s+)\d+(?:\s*[-–]\s*\d+)?)*)", re.I)


def evidence_lines(evidence):
    refs = []
    for match in LINE_REF.finditer(evidence):
        for part in re.split(r"\s*,\s*|\s+and\s+", match.group(1)):
            part = re.sub(r"\s*[-–]\s*", "-", part.strip())
            if part and part not in refs:
                refs.append(part)
    return ",".join(refs)


def resolve(doc, path):
    node = doc
    for name, index in re.findall(r"([^.\[\]]+)|\[(\d+)\]", path):
        node = node[int(index)] if index else node[name]
    return node


def main():
    prov = load(CORE / "AI_READI_provenance.yaml")
    slots = prov["receipts"]["slots"]
    if slots.get("without_receipt_truncated"):
        raise SystemExit("the provenance list of values without a receipt is truncated")
    without = list(slots["without_receipt"])
    if len(set(without)) != len(without):
        raise SystemExit("the provenance list of values without a receipt has duplicates")
    data = (ROOT / prov["inputs"]["bundle_path"]).read_bytes()
    if hashlib.md5(data).hexdigest() != prov["inputs"]["bundle_md5"]:
        raise SystemExit("the bundle on disk is not the bytes the record hashed")
    lines = data.decode("utf-8").splitlines()
    pack = load(CORE / "AI_READI_review_pack.yaml")
    review = {i["id"]: i for i in load(CORE / "AI_READI_review.yaml")["items"] if isinstance(i, dict)}
    sampled = {i["slot"]: i["id"] for i in pack["items"] if isinstance(i, dict) and i.get("kind") == "slot_receiptless"}
    if set(sampled) | set(LEAD) != set(without) or set(sampled) & set(LEAD):
        raise SystemExit("the review's sample and the lead's table do not partition the provenance list")
    full = load(FULL)
    rows = ["path\tvalue\tchecked_by\tverdict\tas_written\tbundle_lines\tbasis"]
    written = 0
    for path in without:
        value = scalar(resolve(full, path))
        if path in sampled:
            item = review[sampled[path]]
            evidence = " ".join(str(item.get("evidence", "")).split()).replace("\t", " ")
            rows.append("\t".join([path, value, f"content review {sampled[path]} (2026-11-26)", str(item.get("verdict")),
                                   "", evidence_lines(evidence), evidence]))
            continue
        pairs, basis = LEAD[path]
        for number, phrase in pairs:
            if not 1 <= number <= len(lines):
                raise SystemExit(f"{path}: line {number} is not in the bundle")
            if phrase not in norm(lines[number - 1]):
                raise SystemExit(f"{path}: {phrase!r} is not on line {number}")
        cited = sorted({number for number, _ in pairs})
        as_written = any(norm(value.replace("_", " ")) in norm(lines[n - 1]) for n in cited)
        written += as_written
        rows.append("\t".join([path, value, "lead's reading (2026-12-01)", "bundle_supports",
                               "yes" if as_written else "no (a label)", ",".join(map(str, cited)), basis]))
    OUT.write_text("\n".join(rows) + "\n", encoding="utf-8")
    print(f"wrote {OUT} ({len(rows) - 1} rows: {len(sampled)} reviewed, {len(LEAD)} read by the lead, "
          f"{written} of those as written on a cited line)")


if __name__ == "__main__":
    main()
