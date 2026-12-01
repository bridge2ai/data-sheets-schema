#!/usr/bin/env python3
"""Write the table of AI_READI rep1 values without a receipt, with who checked each and where the bundle states it.

Purpose: the owner asked on 2026-12-01 whether to keep AI_READI rep1 as the release canonical.
Its provenance lists 39 receiptable values without a receipt. The content review of
2026-11-26 sampled 25 (pack items of kind slot_receiptless); the other 14 were read by the
lead on 2026-12-01 against the bundle the record hashed. The lead's readings are the LEAD
table below (bundle lines and the phrases found there); this script checks that every cited
line holds its phrases, that the 25 and the 14 together are exactly the provenance list,
and writes the table.
Inputs: repository root (default "."). Reads the rep1 provenance, review pack, review and
full record, and data/preprocessed/concatenated/AI_READI_preprocessed.txt (refused unless its
md5 equals the record's bundle_md5).
Outputs: notes/release_series_2026-11-25/ai_readi_rep1_values_without_receipt.tsv
Serves: the release-series decisions PR of 2026-12-01 (issue 6490 is its companion).
Candidate lines were found with scripts/adhoc/trace_unreceipted_values_ai_readi_rep1_20261201.py.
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

# path: (bundle lines, phrases that must occur on those lines, what the lines say)
LEAD = {
    "subpopulations[0].name": ([4344, 4345], ["identify any demographic sub-populations", '"response": "no"'],
        "the healthsheet question this entry answers, and its answer No"),
    "subpopulations[1].name": ([4878, 5442], ["recruited into one of four groups"],
        "the four study groups by diabetes status that the entry lists"),
    "known_biases[0].bias_type": ([333, 334], ["there is selection bias", "known as volunteer bias"],
        "the protocol publication names the bias selection bias (volunteer bias)"),
    "sampling_strategies[1].name": ([288, 294, 305], ["health records for icd- 10", "participants are recruited in waves", "for each recruitment wave"],
        "screening of health records for diagnosis codes, and recruitment in waves"),
    "collection_mechanisms[1].name": ([3091, 5642], ["12 lead protocol", "12-lead ecg"],
        "ECG data collected with the 12 lead protocol"),
    "collection_mechanisms[4].name": ([458, 461, 1618], ["visual acuity and contrast sensitivity are assessed", "photopic letter visual acuity is measured", "visual acuity testing"],
        "visual acuity is measured"),
    "collection_mechanisms[7].name": ([119], ["blood and urine collection for laboratory testing"],
        "the same words"),
    "collection_mechanisms[18].name": ([377, 4326], ["systolic blood pressure, diastolic blood pressure", "blood pressure"],
        "systolic and diastolic blood pressure are measured; the device list names the blood pressure devices"),
    "collection_mechanisms[19].name": ([1814, 4326], ["lensometer", "nidek lm-600p auto lensometer"],
        "lensometer measurement; the device list names the lensometers"),
    "direct_collection[0].collection_details": ([4456], ["the data was collected directly from participants across the three recruiting sites"],
        "the same sentence, in the healthsheet"),
    "prohibited_uses[0].name": ([2530], ["make clinical treatment decisions based on the data"],
        "licence clause A"),
    "prohibited_uses[1].name": ([2548, 2550, 2551, 2554], ["infringe the confidentiality", "invade or compromise the privacy", "attempt to identify or contact any data subject", "cause harm or injury to any data subject"],
        "licence clause B"),
    "external_resources[0].name": ([2240], ["this is the documentation for the ai-readi dataset"],
        "the documentation site's own description"),
    "external_resources[7].name": ([1716, 1720], ["ai-readi: rethinking ai data collection", "10.1038/s42255-024-01165-x"],
        "the bundle holds the article the entry cites (Nat Metab 2024)"),
}


def load(path):
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def norm(text):
    return " ".join(str(text).lower().split())


def resolve(doc, path):
    node = doc
    for name, index in re.findall(r"([^.\[\]]+)|\[(\d+)\]", path):
        node = node[int(index)] if index else node[name]
    return node


def main():
    prov = load(CORE / "AI_READI_provenance.yaml")
    without = list(prov["receipts"]["slots"]["without_receipt"])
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
    rows = ["path\tvalue\tchecked_by\tverdict\tbundle_lines\tbasis"]
    for path in without:
        value = " ".join(str(resolve(full, path)).split())
        if path in sampled:
            item = review[sampled[path]]
            evidence = " ".join(str(item.get("evidence", "")).split())
            rows.append("\t".join([path, value, f"content review {sampled[path]} (2026-11-26)", str(item.get("verdict")),
                                   "", evidence.replace("\t", " ")[:300]]))
            continue
        cited, phrases, basis = LEAD[path]
        text = " ".join(norm(lines[n - 1]) for n in cited)
        missing = [p for p in phrases if p not in text]
        if missing:
            raise SystemExit(f"{path}: {missing} not on lines {cited}")
        rows.append("\t".join([path, value, "lead's reading (2026-12-01)", "stated in the bundle",
                               ",".join(map(str, cited)), basis]))
    OUT.write_text("\n".join(rows) + "\n", encoding="utf-8")
    print(f"wrote {OUT} ({len(rows) - 1} rows: {len(sampled)} reviewed, {len(LEAD)} read by the lead)")


if __name__ == "__main__":
    main()
