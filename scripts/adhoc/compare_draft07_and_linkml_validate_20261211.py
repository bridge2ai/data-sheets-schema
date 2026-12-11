# compare_draft07_and_linkml_validate_20261211.py
# Purpose: show, on one committed D4D record, where the draft-07 re-declaration of the LinkML JSON Schema (checked with
#   Python jsonschema and no format checker, as Claude Code does not enforce format) and linkml-validate -C <class>
#   (the repository's D4D record check) disagree. Runs three cases: the record as committed; a malformed date-time
#   value; and a resources item carrying a slot only a subclass declares. Counts errors under each validator.
# Inputs: --repo, --ref, --record (git path at --ref), --class, --date-slot, --subclass-slot, --linkml-schema (schema
#   YAML at the same commit), --draft07 (schema JSON written by draft7_and_baseline_check_20261211.py),
#   --linkml-validate (executable), --out (created). Output: JSON summary on stdout; mutated records under --out.
# Serves: PR 6836 (structured-outputs investigation note); review issues 6837-6858. Written 2026-12-11.
import argparse, copy, json, os, subprocess
import jsonschema, yaml
ap = argparse.ArgumentParser()
for k in ('--repo', '--ref', '--record', '--class', '--date-slot', '--subclass-slot', '--linkml-schema', '--draft07', '--linkml-validate', '--out'):
    ap.add_argument(k, required=True)
a = ap.parse_args()
os.makedirs(a.out, exist_ok=True)
class L(yaml.SafeLoader):
    pass
L.add_constructor('tag:yaml.org,2002:timestamp', lambda loader, node: loader.construct_scalar(node))  # type: ignore[arg-type]
commit = subprocess.run(['git', '-C', a.repo, 'rev-parse', a.ref], capture_output=True, text=True, check=True).stdout.strip()
base = yaml.load(subprocess.run(['git', '-C', a.repo, 'show', f'{commit}:{a.record}'], capture_output=True, text=True, check=True).stdout, Loader=L)
with open(a.draft07, encoding='utf-8') as fh:
    v7 = jsonschema.Draft7Validator(json.load(fh))
cases = {'as_committed': copy.deepcopy(base)}
bad_date = copy.deepcopy(base); bad_date[a.date_slot] = 'not-a-date'; cases['malformed_date'] = bad_date
sub = copy.deepcopy(base)
sub.setdefault('resources', [])
sub['resources'] = list(sub['resources']) + [{'id': 'https://example.org/invented-resource', a.subclass_slot: True}]
cases['resources_item_with_subclass_slot'] = sub
out = {'commit': commit, 'record_class': a.__dict__['class'], 'cases': {}}
for name, doc in cases.items():
    path = f'{a.out}/{name}.yaml'
    with open(path, 'w', encoding='utf-8') as fh:
        yaml.safe_dump(doc, fh, sort_keys=False, allow_unicode=True)
    e7 = list(v7.iter_errors(doc))
    r = subprocess.run([a.linkml_validate, '-s', a.linkml_schema, '-C', a.__dict__['class'], path], capture_output=True, text=True)
    lv = [l for l in (r.stdout + r.stderr).splitlines() if l.strip().startswith('[ERROR]')]
    out['cases'][name] = {'draft07_errors': len(e7), 'draft07_first': e7[0].message[:160] if e7 else None,
                          'linkml_validate_exit': r.returncode, 'linkml_validate_errors': len(lv),
                          'linkml_validate_first': lv[0][:200] if lv else None}
print(json.dumps(out, indent=1))
