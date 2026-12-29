#!/usr/bin/env python3
"""Measure the tables of datasheet pages in a browser, without showing any text (issue 6506), 2026-12-29.

Purpose: the page cuts off whatever a table holds beyond the right edge of its section. For each page and window
  width this says how many tables reach past that edge and by how much, how many wide tables scroll instead, how
  narrow the narrowest laid-out nested cell is, and how tall the page is, so that two renderings of a page can be
  compared by numbers alone.
Inputs: --chrome PATH; --width W (repeatable); one or more page files, each beside its datasheet-common.css.
Outputs: one JSON line per page and width on stdout: tables, tables cut off at the edge, the largest cut in
  pixels, tables that scroll, the smallest nested cell's width, the page's height. No page text is printed. Works on copies in a temporary
  folder, removed afterwards; the browser profile is there too. Writes nothing in the repository.
Limit: headless Chrome gives no window narrower than 500 pixels, so a width below that is set on the page's
  frame: the page is shown in an inline frame of that width, which media queries follow.
Serves: issue 6506 item 1.
"""
import argparse
import html
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

SCRIPT = """<script>
window.addEventListener('load', function () {
  var tables = Array.from(document.querySelectorAll('table.data-table')), past = 0, scrolled = 0, most = 0;
  tables.forEach(function (table) {
    var box = table.parentElement;
    while (box && getComputedStyle(box).overflowX === 'visible') box = box.parentElement;
    var edge = (box || document.documentElement).getBoundingClientRect().right;
    var scrolls = !box || ['auto', 'scroll'].indexOf(getComputedStyle(box).overflowX) >= 0;
    var excess = table.getBoundingClientRect().right - edge;
    table.querySelectorAll('td, td *').forEach(function (part) {
      excess = Math.max(excess, part.getBoundingClientRect().right - edge);
    });
    if (excess > 0.5 && scrolls) scrolled += 1;
    if (excess > 0.5 && !scrolls) { past += 1; most = Math.max(most, excess); }
  });
  var cells = Array.from(document.querySelectorAll('td > div.nested-cell'));
  var widths = cells.map(function (cell) { return Math.round(cell.getBoundingClientRect().width); });
  parent.postMessage({tables: tables.length, cut_off: past, largest_cut: Math.round(most), scrolling: scrolled,
    nested_cells: cells.length, narrowest_nested_cell: widths.length ? Math.min.apply(null, widths) : null,
    page_height: Math.round(document.documentElement.scrollHeight)}, '*');
});
</script></body>"""
FRAME = """<!doctype html><body style="margin:0"><pre id="out">none</pre>
<script>window.addEventListener('message', function (event) {
  document.getElementById('out').textContent = JSON.stringify(event.data); });</script>
<iframe src="page.html" style="border:0;width:%dpx;height:900px"></iframe></body>"""


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--chrome', required=True)
    parser.add_argument('--width', type=int, action='append', required=True)
    parser.add_argument('pages', nargs='+')
    args = parser.parse_args()
    for page in map(Path, args.pages):
        for width in args.width:
            with tempfile.TemporaryDirectory() as folder:
                raw = page.read_text(encoding='utf-8')
                if raw.count('</body>') != 1:
                    raise SystemExit(f'{page}: expected one closing body tag')
                (Path(folder) / 'page.html').write_text(raw.replace('</body>', SCRIPT), encoding='utf-8')
                (Path(folder) / 'frame.html').write_text(FRAME % width, encoding='utf-8')
                shutil.copy(page.with_name('datasheet-common.css'), folder)
                done = subprocess.run([args.chrome, '--headless=new', '--disable-gpu', '--no-first-run',
                                       '--allow-file-access-from-files', f'--user-data-dir={folder}/profile',
                                       f'--window-size={max(width, 500) + 50},1000', '--virtual-time-budget=4000',
                                       '--dump-dom', f'file://{folder}/frame.html'],
                                      capture_output=True, text=True, timeout=120)
                found = re.search(r'<pre id="out">(\{.*?\})</pre>', done.stdout)
                numbers = json.loads(html.unescape(found.group(1))) if found else {'error': 'no measurement'}
            print(json.dumps({'page': page.parent.name + '/' + page.name, 'width': width, **numbers}), flush=True)


main()
