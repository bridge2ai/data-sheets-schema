# count_strict_limits_d4d_jsonschema_20261211.py
# Purpose: for a JSON Schema rooted at one definition, count what the Claude structured-outputs limits count -
#   optional parameters (properties not in required) and union-type parameters (anyOf or type arrays) - over every
#   definition reachable from the root, assuming nested properties count once per definition; list the reference
#   edges that lie on a cycle (from strongly connected components, self-loops included); and count the reachable
#   scalar properties that have no natural empty value (boolean, integer, number, enum, date/date-time, single object).
# Inputs: schema path, root definition name. Output: JSON on stdout.
# Serves: PR 6836 (structured-outputs investigation note); review issues 6837-6858. Written 2026-12-11.
import json, math, sys
def load_schema(path):
    with open(path, encoding='utf-8') as fh:
        s = json.load(fh)
    return s, (s.get('$defs') or s.get('definitions') or {})
def refs(n, out):
    if isinstance(n, dict):
        r = n.get('$ref')
        if isinstance(r, str) and r.startswith('#/'): out.add(r.split('/')[-1])
        for v in n.values(): refs(v, out)
    elif isinstance(n, list):
        for v in n: refs(v, out)
    return out
p, root = sys.argv[1], sys.argv[2]
S, D = load_schema(p)
G = {d: refs(D[d], set()) & set(D) for d in D}
seen = set(); st = [root]
while st:
    v = st.pop()
    if v in seen or v not in D: continue
    seen.add(v); st.extend(G[v])
# strongly connected components (iterative Tarjan)
index, low, on, stack, comp_of, counter = {}, {}, set(), [], {}, [0]
def tarjan(v0):
    work = [(v0, iter(sorted(G[v0])))]
    index[v0] = low[v0] = counter[0]; counter[0] += 1; stack.append(v0); on.add(v0)
    while work:
        v, it = work[-1]
        nxt = next(it, None)
        if nxt is not None:
            if nxt not in index:
                index[nxt] = low[nxt] = counter[0]; counter[0] += 1; stack.append(nxt); on.add(nxt)
                work.append((nxt, iter(sorted(G[nxt]))))
            elif nxt in on:
                low[v] = min(low[v], index[nxt])
            continue
        work.pop()
        if work: low[work[-1][0]] = min(low[work[-1][0]], low[v])
        if low[v] == index[v]:
            members = []
            while True:
                w = stack.pop(); on.discard(w); members.append(w)
                if w == v: break
            for w in members: comp_of[w] = v
for v in sorted(G):
    if v not in index: tarjan(v)
def is_union(s):
    if not isinstance(s, dict): return False
    if 'anyOf' in s or isinstance(s.get('type'), list): return True
    it = s.get('items')
    return isinstance(it, dict) and ('anyOf' in it or isinstance(it.get('type'), list))
def is_list(s):
    t = s.get('type')
    return t == 'array' or (isinstance(t, list) and 'array' in t)
def scalar_kind(s):
    if not isinstance(s, dict) or is_list(s): return None
    tgt = set()
    refs({k: v for k, v in s.items() if k in ('$ref', 'anyOf')}, tgt)
    for t in tgt:
        node = D.get(t, {})
        if 'enum' in node: return 'enum'
        if 'properties' in node or node.get('type') == 'object': return 'single_object'
    if 'enum' in s: return 'enum'
    if s.get('format') in ('date', 'date-time'): return 'date_or_datetime'
    t = s.get('type'); ts = [x for x in (t if isinstance(t, list) else [t]) if x and x != 'null']
    for x in ('boolean', 'integer', 'number'):
        if x in ts: return x
    return None
per = {}; tot = {'props': 0, 'optional': 0, 'union': 0}; edges = []; census = {}
for d in sorted(seen):
    props = D[d].get('properties') or {}; req = set(D[d].get('required') or [])
    o = sum(1 for k in props if k not in req); u = sum(1 for s in props.values() if is_union(s))
    per[d] = {'props': len(props), 'optional': o, 'union': u, 'required': len(req)}
    tot['props'] += len(props); tot['optional'] += o; tot['union'] += u
    for k, s in props.items():
        for t in sorted(refs(s, set()) & set(D)):
            # same strongly connected component: the edge lies on a cycle (t == d is a self-loop)
            if comp_of.get(t) == comp_of.get(d): edges.append(f'{d}.{k} -> {t}')
        kind = scalar_kind(s)
        if kind: census[kind] = census.get(kind, 0) + 1
print(json.dumps({'schema': p, 'root': root, 'reachable_defs': len(seen), 'properties': tot['props'],
  'optional_parameters': tot['optional'], 'union_parameters': tot['union'], 'root_direct': per.get(root),
  'times_over_optional_limit': round(tot['optional'] / 24, 1), 'times_over_union_limit': round(tot['union'] / 16, 1),
  'requests_lower_bound_union': math.ceil(tot['union'] / 16), 'requests_lower_bound_optional': math.ceil(tot['optional'] / 24),
  'cycle_edges_reachable': [e for e in edges if e.split('.')[0] in seen],
  'no_empty_value_scalars': dict(sorted(census.items())), 'no_empty_value_scalars_total': sum(census.values()),
  'largest_defs': sorted(per.items(), key=lambda kv: -kv[1]['props'])[:8],
  'defs_with_props': sum(1 for v in per.values() if v['props'] > 0),
  'defs_within_limits_alone': sum(1 for v in per.values() if v['props'] > 0 and v['optional'] <= 24 and v['union'] <= 16)}, indent=1))
