#!/usr/bin/env python3
"""Lead check of review 4, finding 1 (pull request 6510), 2026-12-02.

Purpose: (1) reproduce the reviewer's inputs on the base and head renderers; (2) run, on both,
  the same payload in the nearest shape that the base renderer did render (a text key, a list of
  mappings as resources, a list without a trigger word), to see whether the exposure is new or
  the generic formatter's known one (issue 6506 item 2); (3) count, in the five release records,
  the string values that hold a character with a meaning in HTML, and, in the ten committed
  pages, the tags and attributes, so that record text acting as markup on a published page
  would show.
Inputs: argv[1] an export of the base (src is enough); argv[2] an export of the head (src, the
  five release records, the ten pages). Read only. Synthetic payloads only: prints counts,
  exception names, tag and attribute names, never record text.
Outputs: JSON on stdout.
Serves: the review-4 issue of pull request 6510.
"""
import collections
import hashlib
import json
import os
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path

P = '<img src=x onerror=alert(1)>'
URL = 'https://example.invalid/" onmouseover="alert(1)'
CASES = {
    # the reviewer's inputs
    'r1_resources_string': {'DatasetCollection': {'resources': P}},
    'r2_resources_scalar_entry': {'DatasetCollection': {'resources': [P]}},
    'r3_resources_mapping': {'DatasetCollection': {'resources': {'note': P}}},
    'r4_integer_top_key': {1: P},
    'r5_integer_nested_key': {'note': {1: P}},
    'r6_list_with_trigger_word': {'informed_consent': [{'consent_type': 'authorization ' + P}]},
    'r7_resources_url_attribute': {'DatasetCollection': {'resources': URL}},
    # the nearest shapes that the base renderer renders
    'n1_text_top_key': {'note': P},
    'n2_text_nested_key': {'note': {'inner': P}},
    'n3_resources_list_of_mappings': {'DatasetCollection': {'resources': [{'description': P}]}},
    'n4_list_without_trigger_word': {'informed_consent': [{'consent_type': 'consent ' + P}]},
    'n5_text_key_url_attribute': {'note': URL},
    'n6_list_of_strings': {'keywords': [P]},
}


def one():
    from data_sheets_schema.rendering import human_readable_renderer as module
    path = Path(module.__file__)
    out = {'renderer': str(path), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest(), 'cases': {}}
    renderer = module.HumanReadableRenderer()
    for name, record in CASES.items():
        try:
            page = renderer.render_to_html(record, 'Synthetic')
            out['cases'][name] = {'raw': P in page, 'escaped': '&lt;img src=x' in page,
                                  'attribute': 'onmouseover="alert(1)' in page}
        except Exception as exc:  # the class name is the result
            out['cases'][name] = {'exception': type(exc).__name__}
    print(json.dumps(out))


class Vocabulary(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tags = collections.Counter()
        self.attributes = collections.Counter()
        self.schemes = collections.Counter()

    def handle_starttag(self, tag, attrs):
        self.tags[tag] += 1
        for name, value in attrs:
            self.attributes[name] += 1
            if name in ('href', 'src') and value:
                self.schemes[value.split(':', 1)[0].lower() if ':' in value.split('/', 1)[0] else '(relative)'] += 1


def leaves(value):
    if isinstance(value, dict):
        for key, item in value.items():
            yield str(key)
            yield from leaves(item)
    elif isinstance(value, list):
        for item in value:
            yield from leaves(item)
    elif isinstance(value, str):
        yield value


def committed(head):
    import re
    import yaml
    label = '2026-11-25c_claude-fable-5-2-claudecode-generic-v9_rep'
    projects = {'AI_READI': '1', 'CHORUS': '2', 'CM4AI': '2', 'VOICE': '2', 'VOICE_PEDIATRIC': '2'}
    out = {'records': {}, 'pages': {}}
    taglike = re.compile(r'<[A-Za-z/!]')
    for project, rep in projects.items():
        record = head / 'data/d4d_concatenated/claudecode_release' / (label + rep) / (project + '_d4d.yaml')
        texts = list(leaves(yaml.safe_load(record.read_text(encoding='utf-8'))))
        out['records'][project] = {'strings': len(texts),
                                   'with_less_than': sum('<' in t for t in texts),
                                   'with_greater_than': sum('>' in t for t in texts),
                                   'tag_like': sum(bool(taglike.search(t)) for t in texts),
                                   'with_ampersand': sum('&' in t for t in texts),
                                   'with_double_quote': sum('"' in t for t in texts),
                                   'with_apostrophe': sum("'" in t for t in texts)}
        for kind, page in (('flat', head / 'data/d4d_html/concatenated/claudecode_release' / (project + '_d4d.html')),
                           ('label', head / 'data/d4d_html/concatenated/claudecode_release' / (label + rep) / (project + '_d4d.html'))):
            parser = Vocabulary()
            parser.feed(page.read_text(encoding='utf-8'))
            out['pages'][project + ':' + kind] = {
                'tags': dict(sorted(parser.tags.items())),
                'attributes': dict(sorted(parser.attributes.items())),
                'event_attributes': sum(n for a, n in parser.attributes.items() if a.startswith('on')),
                'schemes': dict(sorted(parser.schemes.items()))}
    return out


def main():
    if len(sys.argv) == 2 and sys.argv[1] == '--one':
        return one()
    base, head = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    result = {}
    for name, root in (('base', base), ('head', head)):
        env = dict(os.environ, PYTHONPATH=str(root / 'src'))
        done = subprocess.run([sys.executable, '-B', __file__, '--one'], cwd=root, env=env,
                              capture_output=True, text=True, check=True)
        result[name] = json.loads(done.stdout.strip().splitlines()[-1])
        assert result[name]['renderer'].startswith(str(root)), (name, result[name]['renderer'])
    result['committed'] = committed(head)
    print(json.dumps(result, indent=1))


if __name__ == '__main__':
    main()
