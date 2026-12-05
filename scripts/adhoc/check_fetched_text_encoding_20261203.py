"""Count sequences that show a page was decoded with the wrong character set.

Purpose: a server that names no charset makes `requests` decode a UTF-8 page as
  Latin-1, which turns one accented or typographic character into two or three others.
Inputs: one directory (searched recursively) as the only argument
Outputs: one line per file with the number of such sequences and the file size
Serves: the source refresh of 2026-12-03. Date: 2026-12-03.
"""
import pathlib
import re
import sys

A, C2, C3, EU = chr(0xE2), chr(0xC2), chr(0xC3), chr(0x82)
PATTERN = re.compile(f"{A}{chr(0x80)}|{A}{EU}|[{C2}{C3}][{chr(0x80)}-{chr(0xBF)}]")

for path in sorted(pathlib.Path(sys.argv[1]).rglob("*")):
    if path.is_file():
        text = path.read_text(encoding="utf-8", errors="replace")
        print(f"{len(PATTERN.findall(text)):5d} {path.name} {path.stat().st_size}")
