# section_closure_limits_d4d_20261211.py
# Purpose: for each top-level property of a root $def (Dataset, CoreDataset), total over the property's whole
#   reference closure the parameters the Claude structured-outputs limits count, split into list vs scalar optionals
#   and null-only vs real unions. Shows how many strict requests a sectioned design needs. Root is excluded from
#   closures (self/parent cycles). Inputs: schema path, root. Output: JSON. Structured-outputs investigation, 2026-12-11.
import json, sys
p, root = sys.argv[1], sys.argv[2]
S = json.load(open(p)); D = S['$defs']
def refs(n, out):
    if isinstance(n, dict):
        r = n.get('$ref')
        if isinstance(r, str) and r.startswith('#/'): out.add(r.split('/')[-1])
        for v in n.values(): refs(v, out)
    elif isinstance(n, list):
        for v in n: refs(v, out)
    return out
def kind(s):
    # returns (is_list, union_kind) union_kind in {None,'null','real'}
    is_list = isinstance(s, dict) and (s.get('type') == 'array' or (isinstance(s.get('type'), list) and 'array' in s['type']))
    t = s.get('items', s) if is_list and isinstance(s.get('items'), dict) else s
    u = None
    for node in (s, t):
        if not isinstance(node, dict): continue
        ty = node.get('type')
        if isinstance(ty, list):
            nn = [x for x in ty if x != 'null']
            u = 'real' if len(nn) > 1 else (u or 'null')
        if 'anyOf' in node:
            alts = node['anyOf']; nn = [a for a in alts if not (isinstance(a, dict) and a.get('type') == 'null')]
            u = 'real' if len(nn) > 1 else (u or 'null')
    return is_list, u
def closure(start_defs):
    seen = set(); st = list(start_defs)
    while st:
        v = st.pop()
        if v in seen or v not in D or v == root: continue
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
rows = []
for k, s in R['properties'].items():
    tot = count_props({k: s}, req)
    for d in closure(refs(s, set())):
        node = D[d]
        if 'properties' in node:
            c = count_props(node['properties'], set(node.get('required') or []))
            for x in tot: tot[x] += c[x]
    tot['slot'] = k; tot['refs_root'] = root in refs(s, set())
    tot['fits_explicit_limits'] = (tot['opt_list'] + tot['opt_scalar']) <= 24 and (tot['union_null'] + tot['union_real']) <= 16
    tot['fits_if_lists_required_and_scalars_sentinel'] = tot['union_real'] <= 16
    rows.append(tot)
rows.sort(key=lambda r: -r['params'])
summ = {'root': root, 'top_level_slots': len(rows),
  'slots_fitting_as_is': sum(r['fits_explicit_limits'] for r in rows),
  'slots_over': [r['slot'] for r in rows if not r['fits_explicit_limits']][:40],
  'real_union_total_root_direct': sum(1 for s in R['properties'].values() if kind(s)[1] == 'real'),
  'max_real_unions_in_one_slot': max(r['union_real'] for r in rows),
  'largest': rows[:10], 'slots_referencing_root': [r['slot'] for r in rows if r['refs_root']]}
print(json.dumps(summ, indent=1))
