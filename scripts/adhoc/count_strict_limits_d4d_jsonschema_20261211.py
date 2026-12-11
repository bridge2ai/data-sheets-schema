# count_strict_limits_d4d_jsonschema_20261211.py
# Purpose: count, for a JSON Schema rooted at one $def, what the Claude structured-outputs explicit limits count:
#   optional parameters (properties not in required) and union-type parameters (anyOf or type arrays), over every
#   object reachable from the root; also per-$def counts and the properties that form reference cycles.
# Inputs: schema path, root $def name. Output: JSON on stdout. Serves: structured-outputs investigation, 2026-12-11.
import json, sys
p, root = sys.argv[1], sys.argv[2]
S = json.load(open(p)); D = S.get('$defs') or {}
def refs(n, out):
    if isinstance(n, dict):
        r = n.get('$ref')
        if isinstance(r, str) and r.startswith('#/'): out.add(r.split('/')[-1])
        for v in n.values(): refs(v, out)
    elif isinstance(n, list):
        for v in n: refs(v, out)
    return out
seen = set(); st = [root]
while st:
    v = st.pop()
    if v in seen or v not in D: continue
    seen.add(v); st.extend(refs(D[v], set()))
per = {}; tot_opt = tot_union = tot_props = 0; cyc = []
for d in sorted(seen):
    node = D[d]; props = node.get('properties') or {}; req = set(node.get('required') or [])
    opt = [k for k in props if k not in req]
    uni = [k for k, s in props.items() if isinstance(s, dict) and ('anyOf' in s or isinstance(s.get('type'), list) or (isinstance(s.get('items'), dict) and ('anyOf' in s['items'] or isinstance(s['items'].get('type'), list))))]
    per[d] = {'props': len(props), 'optional': len(opt), 'union': len(uni), 'required': len(req)}
    tot_opt += len(opt); tot_union += len(uni); tot_props += len(props)
    for k, s in props.items():
        r = refs(s, set())
        if d == 'DataSubset' and 'Dataset' in r or d == 'Dataset' and 'DataSubset' in r: cyc.append(f'{d}.{k} -> {sorted(r)}')
big = sorted(per.items(), key=lambda kv: -kv[1]['props'])[:12]
print(json.dumps({'root': root, 'reachable_object_defs': sum(1 for d in seen if D[d].get('type') == 'object' or 'properties' in D[d]),
  'reachable_defs': len(seen), 'properties': tot_props, 'optional_parameters': tot_opt, 'union_parameters': tot_union,
  'root_direct': per.get(root), 'largest_defs': big, 'cycle_edges': cyc,
  'defs_within_limits': sum(1 for v in per.values() if v['optional'] <= 24 and v['union'] <= 16 and v['props'] > 0),
  'defs_with_props': sum(1 for v in per.values() if v['props'] > 0)}, indent=1))
