"""Count what the entry rule of `refuse_unless_same_value` refuses in the saved records (PR 7208, issue 7223).

Purpose: for every value under a list that the full and the core record hold at one path, ask the old
  check (argv SRC_OLD) and the new one (argv SRC_NEW) whether an edit of the whole value is refused.
Inputs: SRC_OLD SRC_NEW DATA_ROOT (a checkout that holds data/d4d_concatenated).
Outputs: counts per method directory on stdout, and the paths refused by the new check alone, without any
  text of a record, in argv[4] if given. Date: 2026-12-27.
"""
import collections
import importlib.util
import json
import sys
from pathlib import Path

import yaml

old_src, new_src, root = map(Path, sys.argv[1:4])
sys.path.insert(0, str(new_src))
from data_sheets_schema.receipts import populated_leaves  # noqa: E402


def module(src, name):
    spec = importlib.util.spec_from_file_location(name, src / "data_sheets_schema/record_amendment.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


OLD, NEW = module(old_src, "ra_old"), module(new_src, "ra_new")
cache = {}


def parsed(text):
    if text not in cache:
        cache[text] = yaml.load(text, Loader=getattr(yaml, "CSafeLoader", yaml.SafeLoader))
    return cache[text]


OLD._parsed = NEW._parsed = parsed
_leaves = {}


def leaves(doc):
    key = id(doc)
    if key not in _leaves:
        _leaves[key] = (doc, list(populated_leaves(doc)))
    return _leaves[key][1]


OLD.populated_leaves = NEW.populated_leaves = leaves
counts, extra = collections.defaultdict(collections.Counter), []
for core in sorted((root / "data/d4d_concatenated").glob("*_core/*/*_d4d_core.yaml")):
    method = core.parent.parent.name.removesuffix("_core")
    full = core.parent.parent.parent / method / core.parent.name / core.name.replace("_d4d_core", "_d4d")
    if not full.exists():
        continue
    a, b = full.read_text(encoding="utf-8"), core.read_text(encoding="utf-8")
    cache.clear(), _leaves.clear()
    try:
        fa, fb = dict(leaves(parsed(a))), dict(leaves(parsed(b)))
    except (yaml.YAMLError, ValueError, AttributeError):
        counts[method]["unreadable pairs"] += 1
        continue
    counts[method]["pairs"] += 1
    for path, value in fa.items():
        for member in (value if isinstance(value, list) else [value]):
            text = NEW._flat(member)
            if not text or path not in fb:
                continue
            kind = "under a list" if "[" in path else "outside"
            counts[method][f"{kind}: values tried"] += 1
            verdict = {}
            for name, mod in (("old", OLD), ("new", NEW)):
                try:
                    mod.refuse_unless_same_value(a, path, b, text)
                    verdict[name] = True
                except mod.AmendmentRefused:
                    verdict[name] = False
            if not verdict["old"]:
                counts[method][f"{kind}: refused by both" if not verdict["new"] else f"{kind}: refused by old alone"] += 1
            elif not verdict["new"]:
                counts[method][f"{kind}: refused by new alone"] += 1
                extra.append([method, core.parent.name, core.name.replace("_d4d_core.yaml", ""), path])
print(json.dumps(counts, indent=1))
print("records with a value refused by the new check alone:", len({tuple(e[:3]) for e in extra}))
if len(sys.argv) > 4:
    Path(sys.argv[4]).write_text(json.dumps(extra, indent=0), encoding="utf-8")
