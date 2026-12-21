#!/usr/bin/env python3
"""Classify what a re-render changed on release datasheet pages (issue 7166), 2026-12-21.

Purpose: issue 7166 re-renders the CM4AI and VOICE release pages with the current page
renderer. This counts, per page, what changed between a base ref and the working tree,
without printing any page text. Each page is split into tokens (a tag, or the text between
two tags) and the two token lists are compared; each contiguous run of differing tokens is
one change. Each change falls in the first class that applies:
  (d) generated_on: on each side the change is one text token holding "Generated on", and the
      two are equal once every date or date and time (YYYY-MM-DD, optionally followed by
      HH:MM or HH:MM:SS) is masked, so they differ in the date and time alone;
  (a) escaping_only: both sides have the same tag structure, the same sequence of tag and
      text tokens, and each pair is equal after html.unescape decodes its character
      references (in a tag too, so an href whose ampersand is escaped counts); raw markup on
      one side and the same markup as escaped text on the other is not escaping only;
  (b) link_markup: the <a> start tags of the change differ (an <a> added or removed, or an
      href changed);
  (c) distribution_table: the change lies inside a demographic distribution table, a table
      whose first header cell reads "Split Type" (the renderer's _format_distribution_table),
      on either side, or adds or removes such a table;
  (e) other.
The line hunks git would show (no context) are counted too, each with the set of classes of
the changes on it. For (e) only the tag names involved are reported: those inside the change,
else the innermost open element around it. Tokenising with <[^>]*> assumes no ">" inside an
attribute value, which holds for both sides alike; a raw "<" in text is read as the start of a
tag token, so a change that escapes it is never counted as (a).
Changed on 2026-12-21 after review 1 of PR 7169 (issue 7170): rule (d) no longer takes a
whole line that carries "Generated on", and rule (a) no longer compares the joined text of a
change with its tags, which counted markup against the same markup escaped; see (d) and (a).
Inputs: repository root (cwd); --base REF (default origin/main); page paths (default the
CM4AI and VOICE flat pages and their copies under the 2026-11-25c rep2 label).
Outputs: JSON on stdout (counts, line numbers, tag names); --output FILE writes it too.
Writes nothing else. Reads the pages only. --self-test classifies synthetic pages, one or
more per class and the cases of issue 7170, and reads no repository file.
Serves: issues 7166 and 7170. Date: 2026-12-21.
"""
import argparse
from collections import Counter
import difflib
import html
import json
from pathlib import Path
import re
import subprocess

RELEASE = 'data/d4d_html/concatenated/claudecode_release'
LABEL = '2026-11-25c_claude-fable-5-2-claudecode-generic-v9_rep2'
DEFAULT_PAGES = tuple(f'{RELEASE}/{prefix}{project}_d4d.html'
                      for project in ('CM4AI', 'VOICE') for prefix in ('', LABEL + '/'))
TOKEN = re.compile(r'<[^>]*>|[^<]+')
TAG = re.compile(r'<\s*(/?)\s*([A-Za-z][A-Za-z0-9-]*)')
HREF = re.compile(r'''href\s*=\s*("[^"]*"|'[^']*'|[^\s>]+)''', re.I)
VOID = {'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'param',
        'source', 'track', 'wbr'}
GENERATED = 'Generated on'
DATE_TIME = re.compile(r'\d{4}-\d{2}-\d{2}(?:[ T]\d{2}:\d{2}(?::\d{2})?)?')
CLASSES = ('escaping_only', 'link_markup', 'distribution_table', 'generated_on', 'other')


def tag_of(token):
    match = TAG.match(token) if token.startswith('<') else None
    if not match or token.startswith('<!'):
        return None, None
    return match.group(2).lower(), bool(match.group(1))


def tokens_with_context(text):
    """Tokens, the line each starts on, the open-element stack and distribution-table depth."""
    tokens = TOKEN.findall(text)
    lines, stacks, in_dist = [], [], []
    line, stack, dist_tables = 1, [], []
    for index, token in enumerate(tokens):
        lines.append(line)
        name, closing = tag_of(token)
        stacks.append(tuple(stack))
        in_dist.append(any(dist_tables))
        if name and not closing and name not in VOID and not token.endswith('/>'):
            stack.append(name)
            if name == 'table':
                dist_tables.append(is_distribution_table(tokens, index))
        elif name and closing:
            for depth in range(len(stack) - 1, -1, -1):
                if stack[depth] == name:
                    del dist_tables[len(dist_tables) - stack[depth:].count('table'):]
                    del stack[depth:]
                    break
        line += token.count('\n')
    return tokens, lines, stacks, in_dist


def is_distribution_table(tokens, start):
    """Whether the table opening at start has "Split Type" as its first header cell."""
    for index in range(start + 1, min(len(tokens), start + 40)):
        name, closing = tag_of(tokens[index])
        if name == 'th' and not closing:
            following = tokens[index + 1] if index + 1 < len(tokens) else ''
            return not following.startswith('<') and following.strip() == 'Split Type'
        if name == 'table' and closing:
            return False
    return False


def anchors(segment):
    found = []
    for token in segment:
        name, closing = tag_of(token)
        if name == 'a' and not closing:
            href = HREF.search(token)
            found.append(href.group(1) if href else None)
        elif name == 'a':
            found.append('</a>')
    return Counter(found)


def adds_or_removes_distribution_table(old_seg, new_seg, old_tokens, new_tokens, i1, j1):
    def tables(segment, tokens, offset):
        return sum(1 for k, token in enumerate(segment)
                   if tag_of(token) == ('table', False)
                   and is_distribution_table(tokens, offset + k))
    return tables(old_seg, old_tokens, i1) != tables(new_seg, new_tokens, j1)


def first_differing_line(lines, start, segment, other):
    """The line of the first character where segment differs from other."""
    if start >= len(lines):
        return lines[-1] + 1 if lines else 1
    mine, theirs = ''.join(segment), ''.join(other)
    prefix = 0
    while prefix < min(len(mine), len(theirs)) and mine[prefix] == theirs[prefix]:
        prefix += 1
    return lines[start] + mine[:prefix].count('\n')


def is_generated_on(old_seg, new_seg):
    """One text token holding "Generated on" on each side, differing in the date and time alone."""
    if len(old_seg) != 1 or len(new_seg) != 1:
        return False
    old, new = old_seg[0], new_seg[0]
    if old.startswith('<') or new.startswith('<') or GENERATED not in old or GENERATED not in new:
        return False
    return DATE_TIME.sub('<date>', old) == DATE_TIME.sub('<date>', new)


def decoded_structure(segment):
    """Each token as (is a tag token, its text with character references decoded)."""
    return [(token.startswith('<'), html.unescape(token)) for token in segment]


def classify_page(old, new):
    old_tokens, old_lines, old_stacks, old_dist = tokens_with_context(old)
    new_tokens, new_lines, new_stacks, new_dist = tokens_with_context(new)
    matcher = difflib.SequenceMatcher(None, old_tokens, new_tokens, autojunk=False)
    changes = []
    for op, i1, i2, j1, j2 in matcher.get_opcodes():
        if op == 'equal':
            continue
        old_seg, new_seg = old_tokens[i1:i2], new_tokens[j1:j2]
        old_line = first_differing_line(old_lines, i1, old_seg, new_seg)
        new_line = first_differing_line(new_lines, j1, new_seg, old_seg)
        inside = ((old_dist[i1] if i1 < len(old_dist) else False)
                  or (new_dist[j1] if j1 < len(new_dist) else False)
                  or adds_or_removes_distribution_table(old_seg, new_seg, old_tokens,
                                                        new_tokens, i1, j1))
        if is_generated_on(old_seg, new_seg):
            kind = 'generated_on'
        elif decoded_structure(old_seg) == decoded_structure(new_seg):
            kind = 'escaping_only'
        elif anchors(old_seg) != anchors(new_seg):
            kind = 'link_markup'
        elif inside:
            kind = 'distribution_table'
        else:
            kind = 'other'
        tags = sorted({tag_of(t)[0] for t in old_seg + new_seg if tag_of(t)[0]})
        if not tags:
            stack = (old_stacks[i1] if i1 < len(old_stacks) else ()) or \
                    (new_stacks[j1] if j1 < len(new_stacks) else ())
            tags = [f'(text in {stack[-1]})' if stack else '(text at top level)']
        changes.append({'class': kind, 'old_line': old_line, 'new_line': new_line,
                        'old_tokens': i2 - i1, 'new_tokens': j2 - j1,
                        'old_chars': len(''.join(old_seg)), 'new_chars': len(''.join(new_seg)),
                        'in_distribution_table': bool(inside), 'tags': tags})
    return changes


def line_hunks(old, new):
    old_lines, new_lines = old.split('\n'), new.split('\n')
    matcher = difflib.SequenceMatcher(None, old_lines, new_lines, autojunk=False)
    return [(i1 + 1, i2, j1 + 1, j2) for op, i1, i2, j1, j2 in matcher.get_opcodes()
            if op != 'equal']


def summarise(path, old, new):
    changes = classify_page(old, new)
    hunks = []
    for o1, o2, n1, n2 in line_hunks(old, new):
        kinds = sorted({c['class'] for c in changes
                        if o1 <= c['old_line'] <= max(o1, o2)
                        or n1 <= c['new_line'] <= max(n1, n2)})
        hunks.append({'old_lines': [o1, o2], 'new_lines': [n1, n2],
                      'lines_removed': o2 - o1 + 1, 'lines_added': n2 - n1 + 1,
                      'classes': kinds})
    other_tags = Counter(tag for c in changes if c['class'] == 'other' for tag in c['tags'])
    return {'page': path, 'old_bytes': len(old.encode()), 'new_bytes': len(new.encode()),
            'changes': len(changes),
            'changes_by_class': {kind: sum(c['class'] == kind for c in changes)
                                 for kind in CLASSES},
            'changes_in_distribution_table_any_class': sum(c['in_distribution_table']
                                                           for c in changes),
            'other_tag_names': dict(sorted(other_tags.items())),
            'line_hunks': len(hunks),
            'line_hunks_by_class_set': dict(Counter('+'.join(h['classes']) or 'none'
                                                    for h in hunks)),
            'hunk_detail': hunks,
            'change_detail': changes}


def self_test():
    """Synthetic pages, one or more per class and the cases of issue 7170; no repository file is
    read. An expected class alone means every change has it; a tuple, the classes in order."""
    table = ('<table class="data-table"><thead><tr><th>{}</th><th>A</th></tr></thead>'
             '<tbody><tr><td>{}</td></tr></tbody></table>')
    cases = [
        ('escaping_only', '<div>a & b</div>', '<div>a &amp; b</div>'),
        ('link_markup', '<p>see x</p>', '<p>see <a href="x">x</a></p>'),
        ('link_markup', '<p><a href="x">x</a></p>', '<p><a href="y">x</a></p>'),
        ('distribution_table', table.format('Split Type', '1'), table.format('Split Type', '2')),
        ('distribution_table', '<div>' + table.format('Split Type', '1') + '</div>',
         '<div><ul><li>1</li></ul></div>'),
        ('generated_on', '<p>x</p>\n<p>Generated on 2026-12-01</p>',
         '<p>x</p>\n<p>Generated on 2026-12-21</p>'),
        ('other', '<p>x</p>', '<p>y</p>'),
        ('other', table.format('Name', '1'), table.format('Name', '2')),
        # Issue 7170, S1: markup against the same markup as escaped text is not escaping only.
        ('other', '<div>lorem <em>ipsum</em> dolor</div>',
         '<div>lorem &lt;em&gt;ipsum&lt;/em&gt; dolor</div>'),
        ('other', '<div>lorem &lt;b&gt;ipsum&lt;/b&gt;</div>', '<div>lorem <b>ipsum</b></div>'),
        ('other', '<p>aa</p><p>bb</p>', '<p>aa&lt;/p&gt;&lt;p&gt;bb</p>'),
        ('link_markup', '<p><a href="u">t</a></p>', '<p>&lt;a href="u"&gt;t&lt;/a&gt;</p>'),
        ('escaping_only', '<p><a href="/x?a=1&b=2">x</a></p>',
         '<p><a href="/x?a=1&amp;b=2">x</a></p>'),
        # Issue 7170, S2: generated_on only for the one token's date and time.
        ('other', '<div>Generated on 2026-01-01</div>',
         '<div>Generated on 2026-01-02 plus new words</div>'),
        ('link_markup', '<div>Generated on 2026-01-01</div>',
         '<div>Generated on 2026-01-02<a href="u">u</a></div>'),
        (('generated_on', 'other'), '<p>Generated on 2026-01-01</p><p>lorem</p>',
         '<p>Generated on 2026-01-02</p><p>ipsum</p>'),
        (('other', 'generated_on'), '<p>lorem</p><p>a</p><p>b</p><p>Generated on 2026-01-01</p>',
         '<p>ipsum</p><p>a</p><p>b</p><p>Generated on 2026-01-02</p>'),
        ('other', '<p>Generated on 2026-12-01 from 3 files</p>',
         '<p>Generated on 2026-12-21 from 4 files</p>'),
        ('generated_on', '<div class="t">\n  Generated on 2026-12-01 09:15:00 using x\n</div>',
         '<div class="t">\n  Generated on 2026-12-21 18:40:07 using x\n</div>'),
    ]
    for expected, old, new in cases:
        found = [c['class'] for c in classify_page(old, new)]
        if isinstance(expected, tuple):
            assert tuple(found) == expected, (expected, found)
        else:
            assert found and set(found) == {expected}, (expected, found)
    assert classify_page('<p>x</p>', '<p>y</p>')[0]['tags'] == ['(text in p)']
    return len(cases)


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('pages', nargs='*', default=list(DEFAULT_PAGES))
    parser.add_argument('--base', default='origin/main')
    parser.add_argument('--output', type=Path)
    parser.add_argument('--self-test', action='store_true',
                        help='classify synthetic pages and exit')
    args = parser.parse_args()
    if args.self_test:
        print(json.dumps({'self_test_cases_passed': self_test()}))
        return
    result = {'base': args.base,
              'base_commit': subprocess.check_output(['git', 'rev-parse', args.base],
                                                     text=True).strip(),
              'pages': []}
    for path in args.pages:
        old = subprocess.check_output(['git', 'show', f'{args.base}:{path}']).decode('utf-8')
        new = Path(path).read_text(encoding='utf-8')
        result['pages'].append(summarise(path, old, new))
    text = json.dumps(result, indent=1)
    if args.output:
        args.output.write_text(text + '\n', encoding='utf-8')
    print(text)


if __name__ == '__main__':
    main()
