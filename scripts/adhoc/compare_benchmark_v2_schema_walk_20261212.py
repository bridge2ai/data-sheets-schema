"""Compare two versions of the benchmark v2 verifier's schema walker on one schema.

Purpose: show that rewriting the class and slot ancestor walks without recursion (issue 6890) changes no answer:
  for every class, the ancestor order (mro) and the induced slots (name, range, multivalued) must be identical.
Inputs: <old verifier .py> <new verifier .py> <schema .yaml>; then, as a second check, 2,000 random small class and
  slot graphs (seeded; mixins, is_a, diamonds, cycles and missing parents) compared the same way.
Outputs: for the pinned schema, one line per class that differs and a count line; for the random graphs, a count line
  only; each count is of classes that differ in mro, induced slots or both. Exit 0 when both counts are 0, 1 otherwise.
  Only the random graphs detect an order change: a walk with the class order reversed gives 2,388 differing classes
  there, the slot order 536, both 2,730; the pinned schema gives 0 for each (issues 6901, 6903).
Serves: the follow-up PR to #6781 (PR 6886), issue 6890. Date: 2026-12-12.
"""

import importlib.util
import sys

import yaml


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


old = load(sys.argv[1], "verifier_old")
new = load(sys.argv[2], "verifier_new")
with open(sys.argv[3], encoding="utf-8") as fh:
    doc = yaml.safe_load(fh)
a, b = old.SchemaModel(doc), new.SchemaModel(doc)
diffs = 0
for cname in a.classes:
    which = [w for w, same in (("mro", a.mro(cname) == b.mro(cname)), ("induced", a.induced(cname) == b.induced(cname))) if not same]
    if which:
        diffs += 1
        print(f"{cname}: {' and '.join(which)} differ")
print(f"classes {len(a.classes)}, classes that differ {diffs}")

import random  # noqa: E402

rng = random.Random(6890)
names = [f"N{i}" for i in range(8)]
rdiffs = 0
for _ in range(2000):
    classes, slots = {}, {}
    for n in rng.sample(names, rng.randint(1, 8)):
        cd = {}
        if rng.random() < 0.6:
            cd["is_a"] = rng.choice(names + ["Missing"])
        if rng.random() < 0.5:
            cd["mixins"] = rng.sample(names + ["Missing"], rng.randint(1, 3))
        cd["attributes"] = {f"a{rng.randint(0, 3)}": {"range": rng.choice(["string", "N1", None])}}
        cd["slots"] = rng.sample(["s0", "s1", "s2", "s3"], rng.randint(0, 3))
        classes[n] = cd
    for s in ["s0", "s1", "s2", "s3"]:
        sd = {}
        if rng.random() < 0.6:
            sd["is_a"] = rng.choice(["s0", "s1", "s2", "s3", "sx"])
        if rng.random() < 0.5:
            sd["mixins"] = rng.sample(["s0", "s1", "s2", "s3", "sx"], rng.randint(1, 3))
        if rng.random() < 0.4:
            sd["range"] = rng.choice(["string", "N2"])
        if rng.random() < 0.4:
            sd["multivalued"] = rng.choice([True, False])
        slots[s] = sd
    d = {"classes": classes, "slots": slots}
    a, b = old.SchemaModel(d), new.SchemaModel(d)
    for cname in classes:
        if a.mro(cname) != b.mro(cname) or a.induced(cname) != b.induced(cname):
            rdiffs += 1  # one per class that differs, as above (issue 6903)
print(f"random graphs 2000, classes that differ {rdiffs}")
sys.exit(1 if diffs or rdiffs else 0)
