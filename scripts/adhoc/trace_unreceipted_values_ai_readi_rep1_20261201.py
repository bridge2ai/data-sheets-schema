#!/usr/bin/env python3
"""Find bundle lines for the AI_READI rep1 values that have no receipt and that no review sampled.

Purpose: the owner asked (2026-12-01) whether to keep AI_READI rep1 as the release
canonical. Its provenance lists 39 receiptable values without a receipt; its content
review sampled 25 of them. This script lists the other values with the lines of the
bundle the record hashed that mention them, so that a person can judge support. It
judges nothing itself.
Inputs: the repository root (default "."), and a full run label (default the rep1 label);
the AI_READI record paths are fixed.
Outputs: TSV on stdout (path, value, entry context, exact-match lines, candidate lines)
and a JSON summary on stderr (bundle basis, counts).
Serves: PR 6491 (VOICE versions_available, AI_READI pick); issue 6490 is its companion.
Date: 2026-12-01.
"""

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
LABEL = sys.argv[2] if len(sys.argv) > 2 else "2026-11-25c_claude-fable-5-2-claudecode-generic-v9_rep1"
CORE = ROOT / "data/d4d_concatenated/claudecode_release_core" / LABEL
FULL = ROOT / "data/d4d_concatenated/claudecode_release" / LABEL / "AI_READI_d4d.yaml"
STOP = set("about after also among and are been being both data from have into more most other over such than that their them then there these they this those through using were what when where which while with within would your".split())


def load(path):
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def resolve(doc, path):
    node, parent = doc, None
    for name, index in re.findall(r"([^.\[\]]+)|\[(\d+)\]", path):
        parent = node
        node = node[int(index)] if index else node[name]
    return node, parent


def bundle_bytes(rel_path, md5):
    disk = ROOT / rel_path
    if disk.exists():
        data = disk.read_bytes()
        if hashlib.md5(data).hexdigest() == md5:
            return data, {"basis": "bundle on disk", "path": rel_path}
    commits = subprocess.run(["git", "-C", str(ROOT), "log", "--format=%H", "--", rel_path],
                             capture_output=True, text=True, check=True).stdout.split()
    for commit in commits:
        blob = subprocess.run(["git", "-C", str(ROOT), "show", f"{commit}:{rel_path}"], capture_output=True)
        if blob.returncode == 0 and hashlib.md5(blob.stdout).hexdigest() == md5:
            return blob.stdout, {"basis": "git blob", "commit": commit, "path": rel_path}
    raise SystemExit(f"no version of {rel_path} has md5 {md5}")


def norm(text):
    return " ".join(str(text).lower().split())


def main():
    prov = load(CORE / "AI_READI_provenance.yaml")
    receipts = prov["receipts"]
    without = list(receipts["slots"]["without_receipt"])
    pack = load(CORE / "AI_READI_review_pack.yaml")
    review = load(CORE / "AI_READI_review.yaml")
    verdict = {i["id"]: i.get("verdict") for i in review.get("items") or [] if isinstance(i, dict)}
    sampled = {i["slot"]: i["id"] for i in pack.get("items") or []
               if isinstance(i, dict) and i.get("kind") == "slot_receiptless"}
    rest = [p for p in without if p not in sampled]
    inputs = prov["inputs"]
    data, basis = bundle_bytes(inputs["bundle_path"], inputs["bundle_md5"])
    lines = data.decode("utf-8").splitlines()
    low = [norm(line) for line in lines]
    full = load(FULL)
    out = ["path\tvalue\tentry_context\texact_match_lines\tcandidate_lines"]
    for path in rest:
        value, parent = resolve(full, path)
        context = ""
        if isinstance(parent, dict):
            context = " | ".join(f"{k}={str(v)[:160]}" for k, v in parent.items()
                                 if k != path.rsplit(".", 1)[-1] and isinstance(v, (str, bool, int)))[:400]
        target = norm(value)
        exact = [str(n + 1) for n, line in enumerate(low) if target and target in line] if not isinstance(value, bool) else []
        tokens = [t for t in re.findall(r"[a-z0-9][a-z0-9-]{3,}", target) if t not in STOP]
        scored = []
        for n, line in enumerate(low):
            hits = sum(1 for t in set(tokens) if t in line)
            if hits:
                scored.append((hits, n))
        scored.sort(key=lambda x: (-x[0], x[1]))
        cand = "; ".join(f"{n + 1}:{lines[n].strip()[:140]}" for _, n in scored[:6])
        out.append("\t".join([path, str(value).replace("\t", " ").replace("\n", " "), context.replace("\t", " ").replace("\n", " "),
                              ",".join(exact[:20]), cand.replace("\t", " ")]))
    print("\n".join(out))
    summary = {"label": LABEL, "without_receipt": len(without), "sampled_by_review": len(sampled),
               "sampled_verdicts": {p: verdict.get(i) for p, i in sorted(sampled.items())},
               "not_sampled": len(rest), "bundle": basis, "bundle_md5": inputs["bundle_md5"]}
    print(json.dumps(summary, indent=1), file=sys.stderr)


if __name__ == "__main__":
    main()
