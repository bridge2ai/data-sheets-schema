"""Type fuzz of the benchmark v2 verifier's schema shape check against its walker.

Purpose: every schema the shape check accepts must walk without an exception, and every induced slot must have a
  non-empty string range and a multivalued value that is a real boolean or null before bool() (issues 6897, 6899).
  Adapted from the Claude reviewer's round-2 probe of PR 6886 (probe_r2d.py), with the stricter checks added.
Inputs: <verifier .py> [count, default 40000]. Seeded, so a run is repeatable.
Outputs: one count line (refused, walked, failed) and the first failure; exit 0 when nothing failed, 1 otherwise.
Serves: PR 6886, issues 6897 and 6899. Date: 2026-12-12.
"""

import datetime
import importlib.util
import random
import sys
from typing import Any

spec = importlib.util.spec_from_file_location("verifier", sys.argv[1])
assert spec is not None and spec.loader is not None
v = importlib.util.module_from_spec(spec)
sys.modules["verifier"] = v
spec.loader.exec_module(v)
count = int(sys.argv[2]) if len(sys.argv) > 2 else 40000

rng = random.Random(6886)
names = ["Dataset", "A", "B", "C", "D"]
snames = ["s0", "s1", "s2", "s3"]
pool = [None, "", "Dataset", "A", "string", 0, 7, True, False, 1.5, [], ["A"], [1], [None], {}, {"range": "A"},
        {"a": 1}, datetime.date(2020, 1, 1), 10 ** 5000, [[]], [{}], "xxx", "false", "no", ["false"]]


def valid(kind):
    if kind == "name":
        return rng.choice([None, "", "A", "B", "Dataset", "Missing", "string", "s0", "s1"])
    if kind == "names":
        return rng.choice([None, [], [rng.choice(names + ["Missing"]) for _ in range(rng.randint(1, 3))],
                           [rng.choice(snames + ["sx"])]])
    return rng.choice([True, False, None])


def maybe(kind):
    return valid(kind) if rng.random() < 0.85 else rng.choice(pool)


def show(x, n=300):
    """repr(x) cut to n characters; a value too long to show (the pool's 10 ** 5000) does not end the run (issue 6903)."""
    try:
        return repr(x)[:n]
    except ValueError:
        return "<a value too long to show>"


refused = walked = failed = 0
first = None
for _ in range(count):
    classes = {}
    for n in rng.sample(names, rng.randint(1, 5)) + ["Dataset"]:
        if rng.random() < 0.03:
            classes[n] = rng.choice(pool)
            continue
        cd = {}
        if rng.random() < 0.5:
            cd["is_a"] = maybe("name")
        if rng.random() < 0.5:
            cd["mixins"] = maybe("names")
        if rng.random() < 0.5:
            cd["slots"] = valid("names") if rng.random() < 0.85 else rng.choice(pool)
        if rng.random() < 0.1:
            cd[rng.choice([1, True, "note"])] = rng.choice(pool)
        for blk in ("attributes", "slot_usage"):
            if rng.random() < 0.5:
                if rng.random() < 0.05:
                    cd[blk] = rng.choice(pool)
                    continue
                ent = {}
                for _k in range(rng.randint(0, 2)):
                    key = rng.choice(snames + [None, 3, True, "", datetime.date(2020, 1, 1)])
                    if rng.random() < 0.05:
                        ent[key] = rng.choice(pool)
                    else:
                        e = {}
                        if rng.random() < 0.6:
                            e["range"] = maybe("name")
                        if rng.random() < 0.6:
                            e["multivalued"] = maybe("bool")
                        ent[key] = e if e or rng.random() < 0.5 else None
                cd[blk] = ent
        classes[n] = cd if cd or rng.random() < 0.5 else None
    slots = {}
    for s in snames:
        if rng.random() < 0.03:
            slots[s] = rng.choice(pool)
            continue
        sd = {}
        if rng.random() < 0.5:
            sd["is_a"] = maybe("name")
        if rng.random() < 0.5:
            sd["mixins"] = maybe("names")
        if rng.random() < 0.5:
            sd["range"] = maybe("name")
        if rng.random() < 0.5:
            sd["multivalued"] = maybe("bool")
        slots[s] = sd if sd or rng.random() < 0.5 else None
    d: dict[str, Any] = {"classes": classes, "slots": slots}
    for k in ("enums", "types"):
        if rng.random() < 0.3:
            d[k] = rng.choice([None, {}, {"E": None}, {"string": {}}]) if rng.random() < 0.85 else rng.choice(pool)
    if rng.random() < 0.3:
        d["default_range"] = maybe("name")
    try:
        if v.schema_shape_problem(d) is not None:
            refused += 1
            continue
        m = v.SchemaModel(d)
        for c in list(m.classes):
            chain = m.mro(c)
            for n, (r, mv) in m.induced(c).items():
                raw = m._prop(chain, n, "multivalued")
                if not (isinstance(r, str) and r):
                    raise TypeError(f"range {r!r}")
                if raw is not None and not isinstance(raw, bool):
                    raise TypeError(f"multivalued {raw!r}")
                if not isinstance(mv, bool):
                    raise TypeError("flag not bool")
                m.kind(r)
        walked += 1
    except Exception as exc:  # any failure is what this fuzz looks for
        failed += 1
        first = first or (type(exc).__name__, show(exc), show(d))
print(f"type fuzz {count}: refused {refused}, walked {walked}, failed {failed}; first {first}")
sys.exit(1 if failed else 0)
