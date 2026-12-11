# draft7_and_baseline_check_20261211.py
# Purpose: (1) rewrite the LinkML-generated JSON Schemas to draft-07 (the version Claude Code's --json-schema
#   validator accepts), check the rewritten schemas, and validate the committed records named on the command line
#   against the root defs; (2) count, over every committed provenance record, the recorded validation outcome
#   and whether api_usage carries repair rows, split by directory and model.agent_runtime. Counts only.
# Inputs: --repo, --full-schema, --core-schema, --out (directory for the draft-07 schemas), --full-record and
#   --core-record (repeatable git paths on origin/main). Output: JSON summary on stdout.
# Serves: the structured-outputs investigation note, notes/structured_outputs_investigation_2026-12-11.md.
import argparse, collections, copy, json, subprocess
import jsonschema, yaml
ap = argparse.ArgumentParser()
ap.add_argument('--repo', required=True); ap.add_argument('--full-schema', required=True)
ap.add_argument('--core-schema', required=True); ap.add_argument('--out', required=True)
ap.add_argument('--full-record', action='append', default=[]); ap.add_argument('--core-record', action='append', default=[])
a = ap.parse_args()
class L(yaml.SafeLoader):
    pass
L.add_constructor('tag:yaml.org,2002:timestamp', lambda loader, node: loader.construct_scalar(node))
def git_show(path):
    return subprocess.run(['git', '-C', a.repo, 'show', 'origin/main:' + path], capture_output=True, text=True, check=True).stdout
def as07(path, root):
    s = copy.deepcopy(json.load(open(path)))
    s['$schema'] = 'http://json-schema.org/draft-07/schema#'
    s['$ref'] = '#/$defs/' + root
    for k in ('properties', 'required', 'additionalProperties', 'type'):
        s.pop(k, None)
    json.dump(s, open(f'{a.out}/{root}.draft07.schema.json', 'w'))
    jsonschema.Draft7Validator.check_schema(s)
    return s
out = {}
for path, root, records in ((a.full_schema, 'Dataset', a.full_record), (a.core_schema, 'CoreDataset', a.core_record)):
    v = jsonschema.Draft7Validator(as07(path, root))
    out[root + '_draft07_check_schema'] = 'ok'
    out[root + '_record_errors'] = [len(list(v.iter_errors(yaml.load(git_show(r), Loader=L)))) for r in records]
ls = subprocess.run(['git', '-C', a.repo, 'ls-tree', '-r', '--name-only', 'origin/main', '--', 'data/d4d_concatenated'],
                    capture_output=True, text=True, check=True).stdout.split()
provs = [x for x in ls if x.endswith('_provenance.yaml')]
passed = collections.Counter(); repair = collections.Counter()
for x in provs:
    d = yaml.load(git_show(x), Loader=L) or {}
    method = x.split('/')[2]
    runtime = (d.get('model') or {}).get('agent_runtime') if isinstance(d.get('model'), dict) else None
    method = f'{method}|runtime={runtime}'
    v = d.get('validation')
    passed[f'{method}|' + (f"passed={v.get('passed')}" if isinstance(v, dict) else 'no_validation_block')] += 1
    usage = [u for u in (d.get('api_usage') or []) if isinstance(u, dict)]
    if usage:
        repair[f'{method}|' + ('repair_rows' if any('repair' in str(u.get('phase')) for u in usage) else 'no_repair_rows')] += 1
out['provenance_records'] = len(provs)
out['validation'] = dict(sorted(passed.items()))
out['api_usage_repair'] = dict(sorted(repair.items()))
print(json.dumps(out, indent=1))
