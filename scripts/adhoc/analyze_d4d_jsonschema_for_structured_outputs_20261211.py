# analyze_d4d_jsonschema_for_structured_outputs_20261211.py
# Purpose: measure a LinkML-generated JSON Schema against the Claude structured-outputs subset
#   (recursion, unsupported keywords, additionalProperties, minItems, formats, size) so we know what a
#   strict output_config.format / --json-schema run would need to drop or rewrite.
# Inputs: path to a JSON Schema file; optional root $def name. Output: JSON report on stdout.
#   Keys directly under properties, $defs or definitions are names, not keywords, and are not counted.
# Serves: PR 6836 (structured-outputs investigation note); review issues 6837-6858. Written 2026-12-11.
import json, sys, collections
p = sys.argv[1]; root = sys.argv[2] if len(sys.argv) > 2 else None
with open(p, encoding='utf-8') as fh:
    S = json.load(fh)
with open(p, 'rb') as fh:
    n_bytes = len(fh.read())
defs = S.get('$defs') or S.get('definitions') or {}
kw = collections.Counter(); fmt = collections.Counter(); minItems = collections.Counter(); addl = collections.Counter()
pattern_n = 0; enum_sizes = []; props_total = 0
NAME_MAPS = ('properties', '$defs', 'definitions')
def walk(node, path):
    global pattern_n, props_total
    if isinstance(node, dict):
        if path and path[-1] in NAME_MAPS:
            for k, v in node.items(): walk(v, path + [k, None])
            return
        for k, v in node.items():
            if k in ('oneOf','not','minimum','maximum','exclusiveMinimum','exclusiveMaximum','multipleOf','minLength','maxLength','pattern','patternProperties','if','then','else','anyOf','allOf','$ref','enum','const','format','minItems','maxItems','uniqueItems','additionalProperties','dependentRequired','propertyNames','minProperties','maxProperties','contains','prefixItems','unevaluatedProperties'):
                kw[k] += 1
            if k == 'format': fmt[str(v)] += 1
            if k == 'minItems': minItems[str(v)] += 1
            if k == 'additionalProperties': addl[json.dumps(v)[:30]] += 1
            if k == 'enum' and isinstance(v, list): enum_sizes.append(len(v))
            if k == 'properties' and isinstance(v, dict): props_total += len(v)
            walk(v, path + [k])
    elif isinstance(node, list):
        for i, v in enumerate(node): walk(v, path + [i])
walk(S, [])
def refs(node, out):
    if isinstance(node, dict):
        r = node.get('$ref')
        if isinstance(r, str) and r.startswith('#/'): out.add(r.split('/')[-1])
        for v in node.values(): refs(v, out)
    elif isinstance(node, list):
        for v in node: refs(v, out)
    return out
G = {d: refs(defs[d], set()) for d in defs}
# Tarjan SCC
idx = {}; low = {}; st = []; on = set(); sccs = []; c = [0]
sys.setrecursionlimit(100000)
def sc(v):
    idx[v] = low[v] = c[0]; c[0] += 1; st.append(v); on.add(v)
    for w in G.get(v, ()):
        if w not in G: continue
        if w not in idx: sc(w); low[v] = min(low[v], low[w])
        elif w in on: low[v] = min(low[v], idx[w])
    if low[v] == idx[v]:
        comp = []
        while True:
            w = st.pop(); on.discard(w); comp.append(w)
            if w == v: break
        if len(comp) > 1 or v in G.get(v, ()): sccs.append(sorted(comp))
for v in G:
    if v not in idx: sc(v)
top_ref = refs({k: v for k, v in S.items() if k not in ('$defs', 'definitions')}, set())
roots = [root] if root else sorted(top_ref)
def reach(starts):
    seen = set(); stack = list(starts)
    while stack:
        v = stack.pop()
        if v in seen or v not in G: continue
        seen.add(v); stack.extend(G[v])
    return seen
R_ = reach(roots)
cyc_nodes = set(x for comp in sccs for x in comp)
print(json.dumps({
  'file': p, 'bytes': n_bytes, 'defs': len(defs), 'top_level_keys': sorted(k for k in S if k not in ('$defs','definitions'))[:20],
  'top_level_refs': sorted(top_ref)[:20], 'root_used': roots, 'defs_reachable_from_root': len(R_),
  'properties_total': props_total, 'keyword_counts': dict(kw), 'formats': dict(fmt), 'minItems_values': dict(minItems),
  'additionalProperties_values': dict(addl), 'enum_count': len(enum_sizes), 'enum_max_size': max(enum_sizes) if enum_sizes else 0,
  'enum_total_values': sum(enum_sizes), 'recursive_sccs': len(sccs), 'largest_scc': max((len(x) for x in sccs), default=0),
  'scc_samples': [x[:12] for x in sorted(sccs, key=len, reverse=True)[:5]],
  'reachable_defs_in_cycles': len(R_ & cyc_nodes),
}, indent=1))
