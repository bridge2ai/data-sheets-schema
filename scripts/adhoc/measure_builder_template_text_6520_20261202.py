#!/usr/bin/env python3
"""Count the text that the Standards Explorer builder hands to the page template (issue 6520), 2026-12-02.

Purpose: issue 6520 makes the page renderer escape record text. The builder in
  scripts/adhoc/render_v8_standards_explorer.py escapes for itself, and passes a title and
  provenance rows that are escaped already. If none of the text it puts into the template
  (title, item labels, context lines, provenance and unverified rows) holds "&", "<" or ">",
  then escaping those template slots for every caller changes nothing for the builder.
Inputs: repository root (cwd) with PYTHONPATH "src:."; the builder needs the pinned source
  commit in the local object store. Read only: build_publication() is called and its outputs
  are dropped; nothing is written.
Outputs: JSON on stdout: per record, how many strings of each kind there are and how many hold
  one of the three characters. Counts only, no text.
Serves: issue 6520.
"""
import json
import sys

sys.dont_write_bytecode = True

from scripts.adhoc import render_v8_standards_explorer as builder  # noqa: E402

SPECIAL = ('&', '<', '>')


def holds(text):
    return any(char in str(text) for char in SPECIAL)


def main():
    seen = []
    original = builder.PublicationRenderer.render_to_html

    def recording(self, data, title, css_file="datasheet-common.css", provenance=None, unverified=None):
        items = [item for group in self.categorize_data(data).values() for item in group]
        labels = [self._humanize_key(item['key']) for item in items]
        contexts = [item['context'] for item in items if item['context']]
        rows = [text for row in (provenance or []) for text in row]
        notes = [text for row in (unverified or []) for text in row]
        actual = self._extract_title_from_data(data, title)
        seen.append({kind: {'strings': len(texts), 'with_special': sum(holds(text) for text in texts)}
                     for kind, texts in (('title', [title, actual]), ('labels', labels), ('contexts', contexts),
                                         ('provenance', rows), ('unverified', notes))})
        return original(self, data, title, css_file=css_file, provenance=provenance, unverified=unverified)

    builder.PublicationRenderer.render_to_html = recording
    try:
        builder.build_publication()
    finally:
        builder.PublicationRenderer.render_to_html = original
    total = sum(kind['with_special'] for record in seen for kind in record.values())
    print(json.dumps({'records': len(seen), 'strings_with_special': total, 'per_record': seen}, indent=1))


if __name__ == '__main__':
    main()
