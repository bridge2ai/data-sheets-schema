# draft7_and_baseline_check_20261211.py
# Purpose: (1) re-declare LinkML-generated JSON Schemas as draft-07 (the version Claude Code's --json-schema accepts),
#   rooted at a definition; check the result with Python jsonschema's Draft7Validator.check_schema; validate committed
#   records named on the command line against it; and report its size as written, minified, and minified with the
#   annotation keywords description/title/$comment/examples removed (keys inside properties/$defs maps are names and
#   are kept). (2) Count, over every committed provenance record at --ref, the recorded validation outcome and whether
#   api_usage carries repair rows, split by directory and model.agent_runtime. Counts only.
# Inputs: --repo, --ref (default origin/main), --full-schema, --core-schema, --out (created if missing),
#   repeatable --full-record/--core-record git paths at --ref. Output: JSON summary on stdout.
# Serves: PR 6836 (structured-outputs investigation note); review issues 6837-6858. Written 2026-12-11.
import argparse, collections, copy, json, os, subprocess
import jsonschema, yaml
ap = argparse.ArgumentParser()
ap.add_argument('--repo', required=True); ap.add_argument('--ref', default='origin/main')
ap.add_argument('--full-schema', required=True); ap.add_argument('--core-schema', required=True)
ap.add_argument('--out', required=True)
ap.add_argument('--full-record', action='append', default=[]); ap.add_argument('--core-record', action='append', default=[])
a = ap.parse_args()
os.makedirs(a.out, exist_ok=True)
class L(yaml.SafeLoader):
    pass
L.add_constructor('tag:yaml.org,2002:timestamp', lambda loader, node: loader.construct_scalar(node))  # type: ignore[arg-type]
def git(*args):
    return subprocess.run(['git', '-C', a.repo, *args], capture_output=True, text=True, check=True).stdout
commit = git('rev-parse', a.ref).strip()
def show(path):
    return git('show', f'{commit}:{path}')
ANNOTATIONS = ('description', 'title', '$comment', 'examples')
NAME_MAPS = ('properties', '$defs', 'definitions')
def strip(node, parent=None):
    if isinstance(node, dict):
        if parent in NAME_MAPS:
            return {k: strip(v) for k, v in node.items()}
        return {k: strip(v, k) for k, v in node.items() if k not in ANNOTATIONS}
    if isinstance(node, list):
        return [strip(v) for v in node]
    return node
def as07(path, root):
    with open(path, encoding='utf-8') as fh:
        s = copy.deepcopy(json.load(fh))
    s['$schema'] = 'http://json-schema.org/draft-07/schema#'
    s['$ref'] = '#/$defs/' + root
    for k in ('properties', 'required', 'additionalProperties', 'type'):
        s.pop(k, None)
    target = f'{a.out}/{root}.draft07.schema.json'
    with open(target, 'w', encoding='utf-8') as fh:
        json.dump(s, fh)
    jsonschema.Draft7Validator.check_schema(s)
    sizes = {'written_bytes': os.path.getsize(target),
             'minified_bytes': len(json.dumps(s, separators=(',', ':'))),
             'minified_no_annotations_bytes': len(json.dumps(strip(s), separators=(',', ':')))}
    return s, sizes
out = {'ref': a.ref, 'commit': commit}
for path, root, records in ((a.full_schema, 'Dataset', a.full_record), (a.core_schema, 'CoreDataset', a.core_record)):
    s, sizes = as07(path, root)
    v = jsonschema.Draft7Validator(s)
    out[root + '_draft07_check_schema'] = 'ok'
    out[root + '_sizes'] = sizes
    out[root + '_record_errors'] = [len(list(v.iter_errors(yaml.load(show(r), Loader=L)))) for r in records]
    if records:
        # Positive control: an unknown top-level key on the first record must be reported.
        doc = yaml.load(show(records[0]), Loader=L)
        doc['positive_control_unknown_key'] = 1
        out[root + '_positive_control_errors'] = len(list(v.iter_errors(doc)))
provs = [x for x in git('ls-tree', '-r', '--name-only', commit, '--', 'data/d4d_concatenated').split() if x.endswith('_provenance.yaml')]
passed = collections.Counter(); repair = collections.Counter()
for x in provs:
    d = yaml.load(show(x), Loader=L) or {}
    model = d.get('model') if isinstance(d.get('model'), dict) else {}
    key = f"{x.split('/')[2]}|runtime={model.get('agent_runtime')}"
    v = d.get('validation')
    passed[f'{key}|' + (f"passed={v.get('passed')}" if isinstance(v, dict) else 'no_validation_block')] += 1
    usage = [u for u in (d.get('api_usage') or []) if isinstance(u, dict)]
    if usage:
        repair[f'{key}|' + ('repair_rows' if any('repair' in str(u.get('phase')) for u in usage) else 'no_repair_rows')] += 1
out['provenance_records'] = len(provs)
out['validation'] = dict(sorted(passed.items()))
out['api_usage_repair'] = dict(sorted(repair.items()))
print(json.dumps(out, indent=1))
