#!/usr/bin/env python3
"""Find table text that a reader of a datasheet page cannot reach, without showing any text (issue 6506), 2026-12-29.

Purpose: a page hides whatever lies past the right edge of a section, and in the stacked layout of narrow windows
  past the edge of a table. For each page and window width this measures every piece of text in every table in a
  browser and says in how many tables some text is cut off (hidden, with nothing to scroll), by how many pixels at
  most, how many tables hold text that a reader reaches by scrolling sideways, how many plain words of 4 to 14
  letters are broken over two or more lines in the cells, in how many tables, how narrow the narrowest laid-out nested cell
  is, and how tall the page is.
  In the stacked layout the heading row is moved off the page and each cell is to show its column's name itself. The
  heading's text is not counted as cut off there. Tables whose cells carry no name to show are counted apart, as
  column_names_not_shown.
Inputs: --chrome PATH; --width W (repeatable; the figures in the release notes use 375, 400, 500, 768, 1000 and 1300);
  one or more page files, each beside its datasheet-common.css. --paper applies the rules for printing as well (a sheet
  of A4 leaves 718 pixels, one of Letter 740). --self-test measures invented pages with known answers.
Outputs: one JSON line per page and width on stdout; for --self-test the word "ok" or the wrong answers, exit 1. No page
  text is printed. Works on copies in a temporary folder, removed afterwards; the browser profile is there too.
  Writes nothing in the repository.
Limits: headless Chrome gives no window narrower than 500 pixels, so the page is shown in an inline frame of the
  width asked for, which media queries follow. Only Chrome. --paper shows the layout of the printed page, not its
  division into sheets. Only text cut off at the right edge is found: not text that is cut off at the left or the
  bottom, transparent, not displayed or outside a table.
Serves: issue 6506 item 1.
"""
import argparse
import html
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

SCRIPT = """<script>
window.addEventListener('load', function () {
  var tables = Array.from(document.querySelectorAll('table')), cut = 0, scrolling = 0, most = 0, words = 0, wordy = 0,
    unnamed = 0;
  function broken(node) {  // plain words of one piece of text that are set on more than one line
    var found, count = 0, plain = /(^|\\s)([A-Za-z]{4,14})(?=[\\s,.;:)]|$)/g, range = document.createRange();
    while ((found = plain.exec(node.data))) {
      range.setStart(node, found.index + found[1].length); range.setEnd(node, found.index + found[0].length);
      if (new Set(Array.from(range.getClientRects()).map(function (r) { return Math.round(r.top); })).size > 1) count += 1;
    }
    return count;
  }
  function past(node) {  // [pixels hidden for good, pixels to scroll] of one piece of text
    var range = document.createRange(), hidden = 0, scrolled = 0;
    range.selectNodeContents(node);
    Array.from(range.getClientRects()).forEach(function (rect) {
      var right = rect.right;
      for (var box = node.parentElement; box; box = box.parentElement) {
        var flow = getComputedStyle(box).overflowX;
        if (flow === 'visible' || box === document.body || box === document.documentElement) continue;
        var edge = box.getBoundingClientRect().left + box.clientLeft + box.clientWidth;
        if (right > edge + 1) {
          if (flow === 'auto' || flow === 'scroll') { scrolled = Math.max(scrolled, right - edge); right = edge; }
          else { hidden = Math.max(hidden, right - edge); right = edge; }
        }
      }
    });
    return [hidden, scrolled];
  }
  tables.forEach(function (table) {
    var walk = document.createTreeWalker(table, NodeFilter.SHOW_TEXT), hidden = 0, scrolled = 0, split = 0,
      row = table.querySelector('thead tr'), stacked = row && getComputedStyle(row).position === 'absolute';
    if (stacked && table.querySelector('td:not([data-label])')) unnamed += 1;
    while (walk.nextNode()) {
      var node = walk.currentNode, head = node.parentElement.closest('thead');
      if (!node.data.trim()) continue;
      if (!head) split += broken(node);
      var found = past(node);
      hidden = Math.max(hidden, found[0]); scrolled = Math.max(scrolled, found[1]);
    }
    if (hidden) { cut += 1; most = Math.max(most, hidden); }
    if (scrolled) scrolling += 1;
    words += split; if (split) wordy += 1;
  });
  var widths = Array.from(document.querySelectorAll('td > div.nested-cell')).map(function (cell) {
    return Math.round(cell.getBoundingClientRect().width); });
  parent.postMessage({tables: tables.length, cut_off: cut, largest_cut: Math.round(most), scrolling: scrolling,
    broken_words: words, tables_with_broken_words: wordy, column_names_not_shown: unnamed,
    nested_cells: widths.length, narrowest_nested_cell: widths.length ? Math.min.apply(null, widths) : null,
    page_height: Math.round(document.documentElement.scrollHeight)}, '*');
});
</script></body>"""
FRAME = """<!doctype html><body style="margin:0"><pre id="out">none</pre>
<script>window.addEventListener('message', function (event) {
  document.getElementById('out').textContent = JSON.stringify(event.data); });</script>
<iframe src="page.html" style="border:0;width:%dpx;height:900px"></iframe></body>"""


def measure(chrome, raw, stylesheet, width, paper=False):
    for_paper = (lambda text: re.sub(r'@media print\b', '@media all', text)) if paper else str
    if raw.count('</body>') != 1:
        raise SystemExit('expected one closing body tag')
    with tempfile.TemporaryDirectory() as folder:
        (Path(folder) / 'page.html').write_text(for_paper(raw.replace('</body>', SCRIPT)), encoding='utf-8')
        (Path(folder) / 'frame.html').write_text(FRAME % width, encoding='utf-8')
        if stylesheet:
            (Path(folder) / stylesheet.name).write_text(for_paper(stylesheet.read_text(encoding='utf-8')), encoding='utf-8')
        done = subprocess.run([chrome, '--headless=new', '--disable-gpu', '--no-first-run',
                               '--allow-file-access-from-files', f'--user-data-dir={folder}/profile',
                               f'--window-size={max(width, 500) + 50},1000', '--virtual-time-budget=4000',
                               '--dump-dom', f'file://{folder}/frame.html'], capture_output=True, text=True, timeout=120)
    found = re.search(r'<pre id="out">(\{.*?\})</pre>', done.stdout)
    if not found:
        raise SystemExit('the browser gave no measurement')
    return json.loads(html.unescape(found.group(1)))


def self_test(chrome):
    word = 'x' * 250
    page = ('<!doctype html><html><head><link rel="stylesheet" href="rules.css"><style>body {{ margin: 0; font: 16px monospace; }} {rules}</style></head><body>'
            '<div style="overflow: hidden; width: 90vw"><div class="item"><table>{head}<tbody><tr><td{label}>{text}</td></tr></tbody></table>'
            '</div></div></body></html>')
    head = '<thead><tr><th>measurement</th></tr></thead>'
    away = 'thead tr { position: absolute; left: -9999px; }'
    narrow = '{ display: block; width: 60px; overflow-wrap: anywhere; }'
    cases = [('a short word', '', 'short', (0, 0)), ('a long word', '', word, (1, 0)),
             ('a long word in an item that scrolls', '.item { overflow-x: auto; }', word, (0, 1)),
             ('a long word that wraps', 'td { overflow-wrap: anywhere; }', word, (0, 0)),
             ('a long word in a table that hides it', '.item { overflow-x: auto; } table { display: block; overflow: hidden; }',
              word, (1, 0)),
             ('plain words in a narrow cell', 'td { width: 60px; }', 'one measurement, two measurements', (0, 0)),
             ('the same where words may break', 'td ' + narrow,
              'one measurement, two measurements', (0, 0, 2, 1)),
             ('a heading that is shown', '', 'short', (0, 0), head),
             ('a word broken in a heading', 'th ' + narrow, 'short', (0, 0), head),
             ('a heading moved off the page', away, 'short', (0, 0, 0, 0, 1), head),
             ('the same with the name in the cell', away, 'short', (0, 0), head, ' data-label="measurement"')]
    wrong = []
    fields = ('cut_off', 'scrolling', 'broken_words', 'tables_with_broken_words', 'column_names_not_shown')
    for name, rules, text, answer, *more in cases:
        heading, label = (more + ['', ''])[:2]
        for width in (400, 1000):
            got = measure(chrome, page.format(rules=rules, text=text, head=heading, label=label), None, width)
            if tuple(got[field] for field in fields) != answer + (0,) * (5 - len(answer)):
                wrong.append([name, width, got])
    rule = '@media print { td { overflow-wrap: anywhere; } }'
    with tempfile.TemporaryDirectory() as folder:
        sheet = Path(folder) / 'rules.css'
        for place, rules, in_sheet in (('page', rule, ''), ('stylesheet', '', rule)):
            sheet.write_text(in_sheet, encoding='utf-8')
            for paper, answer in ((False, 1), (True, 0)):
                got = measure(chrome, page.format(rules=rules, text=word, head='', label=''), sheet, 718, paper=paper)
                if got['cut_off'] != answer:
                    wrong.append([f'a rule for paper in the {place}', paper, got])
    print(json.dumps(wrong) if wrong else 'ok')
    return 1 if wrong else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--chrome', required=True)
    parser.add_argument('--self-test', action='store_true')
    parser.add_argument('--paper', action='store_true')
    parser.add_argument('--width', type=int, action='append', default=[])
    parser.add_argument('pages', nargs='*')
    args = parser.parse_args()
    if args.self_test:
        sys.exit(self_test(args.chrome))
    for page in map(Path, args.pages):
        for width in args.width:
            numbers = measure(args.chrome, page.read_text(encoding='utf-8'), page.with_name('datasheet-common.css'), width,
                              args.paper)
            print(json.dumps({'page': page.parent.name + '/' + page.name, 'width': width, 'paper': args.paper, **numbers}),
                  flush=True)


main()
