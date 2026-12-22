#!/usr/bin/env python3
"""Classify what a re-render changed on release datasheet pages (issue 7166), 2026-12-21.

Purpose: issue 7166 re-renders the CM4AI and VOICE release pages with the current page
renderer. This counts, per page, what changed between a base ref and the working tree,
without printing any page text. Each page is split into tokens (a tag, or the text between
two tags) and the two token lists are compared; each contiguous run of differing tokens is
one change. Each change falls in the first class that applies:
  (d) generated_on: on each side the change is one text token holding "Generated on" and
      exactly one date or date and time (YYYY-MM-DD, optionally followed by a space or "T"
      and HH:MM or HH:MM:SS), and the two are equal once each digit inside that match is
      masked. The match keeps its shape, so a change of its format (a time or seconds added,
      the separator changed) is not generated_on, nor is a change whose token holds a
      second date;
  (a) escaping_only: both sides have the same sequence of tag and text tokens, and each pair
      is equal once character references are decoded: a text token as text, a tag token both
      as html.parser reads it (start, end or start-end tag, the tag name, and the attribute
      names in order with their values decoded) and as a string. So an href whose ampersand
      is escaped counts, while an attribute gained or lost (markup against the same markup
      escaped inside one attribute value), raw markup against the same markup as escaped
      text, and a change of quoting or letter case in a tag do not. The string comparison
      decodes with html.unescape, which applies the rules for text inside a tag too, so
      escaping a reference without its semicolon in an attribute value (as in "&copy="),
      which a browser reads alike either way, is not counted as escaping only;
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
Changed on 2026-12-21 after reviews 1 and 2 of PR 7169 (issues 7170 and 7171): rule (d) no
longer takes a whole line that carries "Generated on" and keeps the shape of its one date and
time, and rule (a) no longer compares the joined text of a change with its tags, nor a tag as
one decoded string, each of which counted markup against the same markup escaped; see (d) and
(a). Each self-test case labelled with an issue fails with the classifier as it was before
that issue's fix (scripts/adhoc/check_classifier_selftest_at_parents_7171_20261221.py shows it).
Inputs: repository root (cwd); --base REF (default origin/main); page paths (default the
CM4AI and VOICE flat pages and their copies under the 2026-11-25c rep2 label).
Outputs: JSON on stdout (counts, line numbers, tag names); --output FILE writes it too.
Writes nothing else. Reads the pages only. --self-test classifies synthetic pages, one or
more per class, the cases of issues 7170 and 7171 and some guards, and reads no repository file.
Serves: issues 7166, 7170 and 7171. Date: 2026-12-21.
"""
import argparse
from collections import Counter
import difflib
import html
from html.parser import HTMLParser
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
DIGIT = re.compile(r'\d')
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


def masked_date_time(text):
    """The text with each digit inside a date-time match masked; the match keeps its shape."""
    return DATE_TIME.sub(lambda match: DIGIT.sub('#', match.group()), text)


def is_generated_on(old_seg, new_seg):
    """One text token holding "Generated on" and exactly one date or date and time on each side,
    equal once the digits inside that match are masked, so they differ in those digits alone."""
    if len(old_seg) != 1 or len(new_seg) != 1:
        return False
    old, new = old_seg[0], new_seg[0]
    if old.startswith('<') or new.startswith('<') or GENERATED not in old or GENERATED not in new:
        return False
    if len(DATE_TIME.findall(old)) != 1 or len(DATE_TIME.findall(new)) != 1:
        return False
    return masked_date_time(old) == masked_date_time(new)


class TagReader(HTMLParser):
    """What html.parser reads in one tag token, character references decoded: each start, end
    or start-end tag with its name and attribute list, and anything else it reports."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.events = []

    def handle_starttag(self, tag, attrs):
        self.events.append(('start', tag, tuple(attrs)))

    def handle_startendtag(self, tag, attrs):
        self.events.append(('start-end', tag, tuple(attrs)))

    def handle_endtag(self, tag):
        self.events.append(('end', tag))

    def handle_data(self, data):
        if self.events and self.events[-1][0] == 'data':
            self.events[-1] = ('data', self.events[-1][1] + data)
        else:
            self.events.append(('data', data))

    def handle_comment(self, data):
        self.events.append(('comment', data))

    def handle_decl(self, decl):
        self.events.append(('decl', decl))

    def handle_pi(self, data):
        self.events.append(('pi', data))

    def unknown_decl(self, data):
        self.events.append(('unknown_decl', data))


def parsed_tag(token):
    reader = TagReader()
    reader.feed(token)
    reader.close()
    return tuple(reader.events)


def parsed_structure(segment):
    """Each token with its character references decoded: a tag token as what html.parser reads
    in it and as a string, a text token as text."""
    return [('tag', parsed_tag(token), html.unescape(token)) if token.startswith('<')
            else ('text', html.unescape(token)) for token in segment]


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
        elif parsed_structure(old_seg) == parsed_structure(new_seg):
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


def self_test_cases():
    """Synthetic pages as (label, expected, old page, new page); no repository file is read. An
    expected class alone means every change has it; a tuple, the classes in order. "class"
    marks the first version's cases, one or more per class. "issue N ..." marks a case that
    tests the fix of issue N and fails with the classifier as it was before that fix. "guard"
    marks a case that gives the same class before and after both fixes, so that neither makes
    a rule too narrow or too wide."""
    table = ('<table class="data-table"><thead><tr><th>{}</th><th>A</th></tr></thead>'
             '<tbody><tr><td>{}</td></tr></tbody></table>')
    return [
        ('class', 'escaping_only', '<div>a & b</div>', '<div>a &amp; b</div>'),
        ('class', 'link_markup', '<p>see x</p>', '<p>see <a href="x">x</a></p>'),
        ('class', 'link_markup', '<p><a href="x">x</a></p>', '<p><a href="y">x</a></p>'),
        ('class', 'distribution_table', table.format('Split Type', '1'),
         table.format('Split Type', '2')),
        ('class', 'distribution_table', '<div>' + table.format('Split Type', '1') + '</div>',
         '<div><ul><li>1</li></ul></div>'),
        ('class', 'generated_on', '<p>x</p>\n<p>Generated on 2026-12-01</p>',
         '<p>x</p>\n<p>Generated on 2026-12-21</p>'),
        ('class', 'other', '<p>x</p>', '<p>y</p>'),
        ('class', 'other', table.format('Name', '1'), table.format('Name', '2')),
        # Issue 7170, S1: markup against the same markup as escaped text is not escaping only.
        ('issue 7170 S1', 'other', '<div>lorem <em>ipsum</em> dolor</div>',
         '<div>lorem &lt;em&gt;ipsum&lt;/em&gt; dolor</div>'),
        ('issue 7170 S1', 'other', '<div>lorem &lt;b&gt;ipsum&lt;/b&gt;</div>',
         '<div>lorem <b>ipsum</b></div>'),
        ('issue 7170 S1', 'other', '<p>aa<br>bb</p>', '<p>aa&lt;br&gt;bb</p>'),
        ('issue 7170 S1', 'link_markup', '<p><a href="u">t</a></p>',
         '<p>&lt;a href="u"&gt;t&lt;/a&gt;</p>'),
        # Issue 7170, S2: generated_on only for the one token's date and time.
        ('issue 7170 S2', 'other', '<div>Generated on 2026-01-01</div>',
         '<div>Generated on 2026-01-02 plus new words</div>'),
        ('issue 7170 S2', 'link_markup', '<div>Generated on 2026-01-01</div>',
         '<div>Generated on 2026-01-02<a href="u">u</a></div>'),
        ('issue 7170 S2', ('generated_on', 'other'), '<p>Generated on 2026-01-01</p><p>lorem</p>',
         '<p>Generated on 2026-01-02</p><p>ipsum</p>'),
        ('issue 7170 S2', ('other', 'generated_on'),
         '<p>lorem</p><p>a</p><p>b</p><p>Generated on 2026-01-01</p>',
         '<p>ipsum</p><p>a</p><p>b</p><p>Generated on 2026-01-02</p>'),
        ('issue 7170 S2', 'other', '<p>Generated on 2026-12-01 from 3 files</p>',
         '<p>Generated on 2026-12-21 from 4 files</p>'),
        # Issue 7171, F1: a tag is compared as parsed, so an attribute gained or lost is not
        # escaping only, though the token decodes to the same string.
        ('issue 7171 F1', 'link_markup', '<p><a title="x" href="u">t</a></p>',
         '<p><a title="x&quot; href=&quot;u">t</a></p>'),
        ('issue 7171 F1', 'link_markup', '<p><a title="x&quot; href=&quot;u">t</a></p>',
         '<p><a title="x" href="u">t</a></p>'),
        ('issue 7171 F1', 'other', '<p><span title="x&quot; class=&quot;k">t</span></p>',
         '<p><span title="x" class="k">t</span></p>'),
        ('issue 7171 F1', 'other', '<p><span title="x" class="k">t</span></p>',
         '<p><span title="x&quot; class=&quot;k">t</span></p>'),
        # Issue 7171, F2: the one date and time keeps its shape, and a second one is not masked.
        ('issue 7171 F2', 'other', '<p>Generated on 2026-12-01</p>',
         '<p>Generated on 2026-12-21 18:40:07</p>'),
        ('issue 7171 F2', 'other', '<p>Generated on 2026-12-01 09:15</p>',
         '<p>Generated on 2026-12-21 18:40:07</p>'),
        ('issue 7171 F2', 'other', '<p>Generated on 2026-12-01 09:15:00</p>',
         '<p>Generated on 2026-12-21T18:40:07</p>'),
        ('issue 7171 F2', 'other', '<p>Generated on 2026-12-01 from the record of 2026-11-25</p>',
         '<p>Generated on 2026-12-21 from the record of 2026-12-16</p>'),
        # Guards: escaped references in a tag still count, a change of quoting is not escaping,
        # and a timestamp shaped like the renderer's is still generated_on.
        ('guard', 'escaping_only', '<p><a href="/x?a=1&b=2">x</a></p>',
         '<p><a href="/x?a=1&amp;b=2">x</a></p>'),
        ('guard', 'escaping_only', '<p><a href="/x?a=1&b=2">x</a></p>',
         '<p><a href="/x?a=1&#38;b=2">x</a></p>'),
        ('guard', 'escaping_only', '<p title="say &quot;hi&quot;">t</p>',
         '<p title="say &#34;hi&#34;">t</p>'),
        ('guard', 'link_markup', "<p><a href='u'>t</a></p>", '<p><a href="u">t</a></p>'),
        ('guard', 'generated_on',
         '<div class="t">\n  Generated on 2026-12-01 09:15:00 using x\n</div>',
         '<div class="t">\n  Generated on 2026-12-21 18:40:07 using x\n</div>'),
    ]


def passes(expected, found):
    """Whether the classes found are those a self-test case expects."""
    if isinstance(expected, tuple):
        return tuple(found) == expected
    return bool(found) and set(found) == {expected}


def self_test():
    """Every case of self_test_cases() passes; returns their number."""
    cases = self_test_cases()
    for label, expected, old, new in cases:
        found = [c['class'] for c in classify_page(old, new)]
        assert passes(expected, found), (label, expected, found)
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
