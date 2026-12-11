# section_closure_limits_d4d_20261211.py
# Purpose: for each top-level property of a root definition, total over the property's whole reference closure the
#   parameters the Claude structured-outputs limits count (optional; union-type), split into list and scalar optionals
#   and null-only and mixed-type unions, under two closures: root excluded (recursion cut at the root) and root
#   included (a section that re-enters the root carries the whole schema). Also sums ceil(unions/16) over sections (each section sent
#   with its own closure).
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
def kind(s):
    is_list = isinstance(s, dict) and (s.get('type') == 'array' or (isinstance(s.get('type'), list) and 'array' in s['type']))
    t = s['items'] if is_list and isinstance(s.get('items'), dict) else s
    u = None
    for node in (s, t):
        if not isinstance(node, dict): continue
        ty = node.get('type')
        if isinstance(ty, list):
            nn = [x for x in ty if x != 'null']
            u = 'real' if len(nn) > 1 else (u or 'null')
        if 'anyOf' in node:
            nn = [a for a in node['anyOf'] if not (isinstance(a, dict) and a.get('type') == 'null')]
            u = 'real' if len(nn) > 1 else (u or 'null')
    return is_list, u
def closure(starts, include_root):
    seen = set(); st = list(starts)
    while st:
        v = st.pop()
        if v in seen or v not in D or (v == root and not include_root): continue
        seen.add(v); st.extend(refs(D[v], set()))
    return seen
def count_props(props, req):
    c = {'params': 0, 'opt_list': 0, 'opt_scalar': 0, 'union_null': 0, 'union_real': 0}
    for k, s in props.items():
        c['params'] += 1
        is_list, u = kind(s)
        if k not in req: c['opt_list' if is_list else 'opt_scalar'] += 1
        if u: c['union_' + u] += 1
    return c
R = D[root]; req = set(R.get('required') or [])
out = {'schema': p, 'root': root, 'top_level_slots': len(R['properties'])}
for label, inc in (('root_excluded', False), ('root_included', True)):
    rows = []
    for k, s in R['properties'].items():
        tot = count_props({k: s}, req)
        for d in closure(refs(s, set()), inc):
            node = D[d]
            if 'properties' in node:
                c = count_props(node['properties'], set(node.get('required') or []))
                for x in tot: tot[x] += c[x]
        unions = tot['union_null'] + tot['union_real']
        tot.update(slot=k, refs_root=root in refs(s, set()),
                   fits=(tot['opt_list'] + tot['opt_scalar']) <= 24 and unions <= 16,
                   requests_by_union_limit=math.ceil(unions / 16))
        rows.append(tot)
    rows.sort(key=lambda r: -r['params'])
    out[label] = {'slots_fitting': sum(r['fits'] for r in rows),
                  'fitting_slots_that_reference_root': [r['slot'] for r in rows if r['fits'] and r['refs_root']],
                  'union_params_summed_over_sections': sum(r['union_null'] + r['union_real'] for r in rows),
                  'requests_by_union_limit_summed_over_sections': sum(r['requests_by_union_limit'] for r in rows),
                  'mixed_type_unions_max_in_one_slot': max(r['union_real'] for r in rows),
                  'largest': [{x: r[x] for x in ('slot', 'params', 'opt_list', 'opt_scalar', 'union_null', 'union_real')} for r in rows[:3]],
                  'slots_over': [r['slot'] for r in rows if not r['fits']]}
print(json.dumps(out, indent=1))
