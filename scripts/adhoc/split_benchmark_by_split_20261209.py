#!/usr/bin/env python3
"""Split a mixed-split Recall Benchmark file into per-split files (never prints item content).

Purpose:
  Issue #6551: the Phase 2 diagnostic scorer parsed the complete benchmark file,
  so held_out items were accessed (not scored) while the run was described as
  "zero held_out items read". This tool is the ONLY code that reads a mixed-split
  benchmark file. For each source file it writes
    <stem>.diagnostic.yaml   (diagnostic items only)
    <stem>.held_out.yaml     (held_out items only)
  plus split_manifest.json recording the sha256 of the source and of every output.
  The successor scorers (*_20261209.py) open only a file the manifest registers for
  the requested split, so diagnostic scoring never touches held_out bytes.

Inputs:  one or more mixed-split benchmark YAML files (--source), any project.
Outputs: per-split YAML files and split_manifest.json in --out-dir. Stdout shows
  file names, item counts per split and sha256 values only, never item text or ids.
  Every top-level field of the source (everything except items) is copied, and each
  output carries a split_file block naming the split it holds and the source sha256.

Refuses (before writing) two sources with the same stem or project, and any existing destination or
manifest (issue 6717).

Serves: Issue #6551.
Date: 2026-12-09
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

import yaml

sys.dont_write_bytecode = True

SPLITS = ("diagnostic", "held_out")
MANIFEST_NAME = "split_manifest.json"
SPLIT_MANIFEST_VERSION = 1
TOOL_NAME = "split_benchmark_by_split_20261209.py"


class SplitError(RuntimeError):
    pass


def sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def dump_yaml(obj: Any) -> bytes:
    return yaml.safe_dump(obj, sort_keys=False, allow_unicode=True, width=100000).encode("utf-8")


def split_one(source: Path, out_dir: Path, frozen_sha256: str | None = None) -> list[dict[str, Any]]:
    raw = source.read_bytes()
    src_sha = sha256_bytes(raw)
    if frozen_sha256 is not None and frozen_sha256 != src_sha:
        raise SplitError(f"{source.name}: sha256 {src_sha} does not match expected {frozen_sha256}")
    data = yaml.safe_load(raw.decode("utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("items"), list):
        raise SplitError(f"{source.name}: expected a mapping with an items list")
    project = data.get("project")
    if not isinstance(project, str) or not project:
        raise SplitError(f"{source.name}: missing project")
    if "split_file" in data:
        raise SplitError(f"{source.name}: already a split file")
    buckets: dict[str, list[Any]] = {sp: [] for sp in SPLITS}
    for idx, item in enumerate(data["items"]):
        sp = item.get("split") if isinstance(item, dict) else None
        if sp not in buckets:
            raise SplitError(f"{source.name}: item index {idx} has invalid split {sp!r}")
        buckets[sp].append(item)
    header = {k: v for k, v in data.items() if k != "items"}
    out_dir.mkdir(parents=True, exist_ok=True)
    existing = [out_dir / f"{source.stem}.{sp}.yaml" for sp in SPLITS if (out_dir / f"{source.stem}.{sp}.yaml").exists()]
    if existing:
        raise SplitError(f"{source.name}: destination exists, refusing to overwrite: {[p.name for p in existing]}")
    entries = []
    for sp in SPLITS:
        doc = {
            "split_file": {
                "holds_split": sp,
                "source_file": source.name,
                "source_sha256": src_sha,
                "source_item_count": len(data["items"]),
                "item_count": len(buckets[sp]),
                "tool": TOOL_NAME,
            },
            **header,
            "items": buckets[sp],
        }
        payload = dump_yaml(doc)
        # Lossless check: the written bytes re-parse to exactly the source fields.
        back = yaml.safe_load(payload.decode("utf-8"))
        if back["items"] != buckets[sp] or {k: v for k, v in back.items() if k not in ("items", "split_file")} != header:
            raise SplitError(f"{source.name}: {sp} output does not round-trip")
        name = f"{source.stem}.{sp}.yaml"
        (out_dir / name).write_bytes(payload)
        entries.append({
            "project": project,
            "split": sp,
            "file": name,
            "sha256": sha256_bytes(payload),
            "bytes": len(payload),
            "item_count": len(buckets[sp]),
            "source_file": source.name,
            "source_sha256": src_sha,
            "source_item_count": len(data["items"]),
        })
    return entries


def write_manifest(out_dir: Path, entries: list[dict[str, Any]]) -> Path:
    keys = [(e["project"], e["split"]) for e in entries]
    if len(set(keys)) != len(keys):
        raise SplitError("two sources declare the same project; the manifest needs one row per (project, split)")
    if (out_dir / MANIFEST_NAME).exists():
        raise SplitError(f"{MANIFEST_NAME} exists in {out_dir.name}, refusing to overwrite")
    manifest = {
        "split_manifest_version": SPLIT_MANIFEST_VERSION,
        "tool": TOOL_NAME,
        "files": sorted(entries, key=lambda e: (e["project"], e["split"])),
    }
    path = out_dir / MANIFEST_NAME
    path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Split mixed-split benchmark files by split.")
    ap.add_argument("--source", type=Path, nargs="+", required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument(
        "--frozen-manifest",
        type=Path,
        default=None,
        help="Optional frozen manifest.json; each source's sha256 must match its entry (matched by file name).",
    )
    args = ap.parse_args(argv)
    frozen: dict[str, str] = {}
    if args.frozen_manifest is not None:
        fm = json.loads(args.frozen_manifest.read_text(encoding="utf-8"))
        frozen = {Path(e["path"]).name: e["sha256"] for e in fm["files"]}
    stems = [s.stem for s in args.source]
    if len(set(stems)) != len(stems):
        raise SplitError(f"source stem collision: {sorted({s for s in stems if stems.count(s) > 1})}")
    if (args.out_dir / MANIFEST_NAME).exists():
        raise SplitError(f"{MANIFEST_NAME} exists in {args.out_dir.name}, refusing to overwrite")
    entries: list[dict[str, Any]] = []
    for src in args.source:
        if args.frozen_manifest is not None and src.name not in frozen:
            raise SplitError(f"{src.name}: not listed in the frozen manifest")
        entries.extend(split_one(src, args.out_dir, frozen.get(src.name)))
    mpath = write_manifest(args.out_dir, entries)
    for e in sorted(entries, key=lambda e: (e["project"], e["split"])):
        print(f"{e['project']:10s} {e['split']:10s} items={e['item_count']:3d}/{e['source_item_count']:3d} "
              f"sha256={e['sha256'][:16]} {e['file']}")
    print(f"Wrote {len(entries)} split files and {mpath.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
