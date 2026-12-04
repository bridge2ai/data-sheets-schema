#!/usr/bin/env python3
"""Check that tests/test_human_readable_tables.py fails when the renderer is broken (issue 6502), 2026-12-01.

Purpose: review 1 of the renderer change found that 15 of 40 small breakages of the renderer
passed every test. This applies each breakage listed below to a copy of the package, runs
the test file against the copy, and reports the breakages that no test fails on. The working
tree is not changed: the package is copied once to a temporary directory, and only the
copy's renderer is rewritten.
Inputs: repository root (cwd); src/data_sheets_schema; tests/test_human_readable_tables.py.
Outputs: JSON on stdout: for each breakage whether a test failed, and a list of survivors;
exit 0 when the unbroken copy passes and every breakage fails a test, 1 otherwise. A breakage
after which pytest ends with a status other than 0 or 1 (it did not get as far as a failing
test) is listed as unusable, and counts against the result.
Serves: issue 6502. Date: 2026-12-01.
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path.cwd()
RENDERER = 'src/data_sheets_schema/rendering/human_readable_renderer.py'
TESTS = 'tests/test_human_readable_tables.py'

# (name, text in the renderer, what replaces it)
BREAKAGES = [
    ('the template does not pass the slot name',
     '{{ format_item(item.key, item.value)|safe }}', '{{ format_value(item.value)|safe }}'),
    ('a nested list is not told its slot name',
     'formatted_value = self.format_value(value, key=key)', 'formatted_value = self.format_value(value)'),
    ('the funders slot name does not select the funding table',
     "_FUNDING_LIST_SLOTS = frozenset({'funders'})", '_FUNDING_LIST_SLOTS = frozenset()'),
    ('the person slot names do not select the person table',
     "_PERSON_LIST_SLOTS = frozenset({'creators', 'committee_members'})", '_PERSON_LIST_SLOTS = frozenset()'),
    ('one of the two person slot names is dropped',
     "_PERSON_LIST_SLOTS = frozenset({'creators', 'committee_members'})", "_PERSON_LIST_SLOTS = frozenset({'creators'})"),
    ('a slot name is compared without regard to case',
     "        if key in self._FUNDING_LIST_SLOTS:\n            return 'funding'",
     "        if key.lower() in self._FUNDING_LIST_SLOTS:\n            return 'funding'"),
    ('the keys of the items select a table again',
     "        if key in self._PERSON_LIST_SLOTS:\n            return 'person'\n        return None",
     "        if key in self._PERSON_LIST_SLOTS:\n            return 'person'\n"
     "        keys = {name for item in lst if isinstance(item, dict) for name in item}\n"
     "        if keys & {'grantor', 'grant', 'grants'}:\n            return 'funding'\n"
     "        if keys & (set(self._ROLE_KEYS) | {'affiliation', 'affiliations', 'orcid'}):\n            return 'person'\n"
     "        return None"),
    ('a table is chosen from text again',
     "        if key in self._PERSON_LIST_SLOTS:\n            return 'person'\n        return None",
     "        if key in self._PERSON_LIST_SLOTS:\n            return 'person'\n"
     "        if any(word in str(lst).lower() for word in ('author', 'creator', 'affiliation')):\n            return 'person'\n"
     "        if any(word in str(lst).lower() for word in ('grantor', 'funding')):\n            return 'funding'\n"
     "        return None"),
    ('a list with no mapping gets a table',
     '        if not any(isinstance(item, dict) for item in lst):\n            return None\n', ''),
    ('field names are not escaped in details',
     'pairs.append((html.escape(self._plain(self._humanize_key(key))), inner))', 'pairs.append((self._humanize_key(key), inner))'),
    ('values are not escaped in details',
     "            return self._orcid_link(value, orcid_id)\n        return html.escape(self._plain(value))",
     "            return self._orcid_link(value, orcid_id)\n        return str(value)"),
    ('scalars are not escaped in cells',
     'return html.escape(self._plain(value)) if self._has(value) else ""', 'return str(value) if self._has(value) else ""'),
    ('a blank string is a value',
     '            return bool(value.strip())', '            return value != ""'),
    ('a false value is left out of details',
     '        if not self._has(value):\n            return ""\n        if isinstance(value, dict):\n            return self._dl(self._details_pairs(value))',
     '        if not value:\n            return ""\n        if isinstance(value, dict):\n            return self._dl(self._details_pairs(value))'),
    ('a mapping in a cell is printed, not laid out',
     "        if isinstance(value, (dict, list)):\n            return self._details_html(value)\n        return self._text(value)",
     '        return self._text(value)'),
    ('a grantor object is printed, not laid out',
     '            label, extra = self._named_parts(grantor)', '            label, extra = self._text(grantor), ""'),
    ('the other fields of a grantor object are set in bold with its label',
     '            label = f"<strong>{label}</strong>" if label else ""\n            other = self._details_html(rest)',
     '            label = f"<strong>{label}{extra}</strong>" if label else ""\n            extra = ""\n            other = self._details_html(rest)'),
    ('the entry name does not stand for a missing grantor',
     "                grantor = rest.pop('name', None)  # the entry's own name stands for a missing grantor", '                pass'),
    ('a blank grantor is not replaced by the entry name',
     "            if not self._has(grantor):\n                grantor = rest.pop('name', None)", "            if grantor is None:\n                grantor = rest.pop('name', None)"),
    ('no dash before the other fields of a funder without a grantor',
     '            first = (label or ("" if extra or not other else "-")) + extra + other', '            first = label + extra + other'),
    ('only the first grant row names its grantor',
     '            again = label or extra', '            again = ""'),
    ("the funder's other fields are repeated in every grant row",
     '                rows.append([first if index == 0 else again] + cells)', '                rows.append([first] + cells)'),
    ('the older single grant is not read',
     "            for key in ('grants', 'grant'):", "            for key in ('grants',):"),
    ('a grants value that is one mapping is ignored',
     '                elif self._has(value):\n                    grants.append(value)', '                elif False:\n                    grants.append(value)'),
    ('an empty grant gets a row',
     '            grants = [grant for grant in grants if self._has(grant)]\n', ''),
    ('a grant given as text goes to the name column',
     '                    cells = ["", self._text(grant), ""]', '                    cells = [self._text(grant), "", ""]'),
    ('a grant id does not stand for a missing number',
     "                    if not self._has(number):\n                        number = grant_rest.pop('id', None)\n", ''),
    ('an empty column is kept',
     'keep = [index for index in range(len(columns)) if index == 0 or any(row[index] for row in rows)]',
     'keep = list(range(len(columns)))'),
    ('the first column is left out when it is empty in every row',
     'keep = [index for index in range(len(columns)) if index == 0 or any(row[index] for row in rows)]',
     'keep = [index for index in range(len(columns)) if any(row[index] for row in rows)] or [0]'),
    ('an empty Details cell shows a dash',
     "_BLANK_CELLS = ('-', '-', '-', '')", "_BLANK_CELLS = ('-', '-', '-', '-')"),
    ('cells carry no column label',
     """f'<td data-label="{columns[index]}">{row[index] or self._BLANK_CELLS[index]}</td>'""",
     """f'<td>{row[index] or self._BLANK_CELLS[index]}</td>'"""),
    ('a name of spaces is not treated as missing',
     '            if not self._has(name):\n                name = None', '            if name == "":\n                name = None'),
    ('a role person never fills the entry',
     "                    stands_for_entry = name is None and self._has(person.get('name'))", '                    continue'),
    ('a role person fills the entry only where it has no name',
     "                    if not (stands_for_entry or self._same_name(name, person.get('name'))\n                            or self._same_id(rest.get('id'), person.get('id'))):",
     '                    if not stands_for_entry:'),
    ('a role person with the entry id alone is not the entry',
     "\n                            or self._same_id(rest.get('id'), person.get('id'))):", '):'),
    ('a role person with the entry name alone is not the entry',
     "                    if not (stands_for_entry or self._same_name(name, person.get('name'))\n", '                    if not (stands_for_entry\n'),
    ('names are compared with case and spacing kept',
     "        return ' '.join(str(first).split()).casefold() == ' '.join(str(second).split()).casefold()",
     '        return str(first) == str(second)'),
    ('identifiers are compared without regard to case',
     '        return str(first).strip() == str(second).strip()', '        return str(first).strip().lower() == str(second).strip().lower()'),
    ('two forms of one iD are not the same identifier',
     '        if ids[0] and ids[1]:\n            return ids[0] == ids[1]\n', ''),
    ("the person's affiliation is not lifted",
     "                            if self._has(person.get(field)):\n                                rest[field] = person.pop(field)", '                            pass'),
    ("the entry's own affiliation is replaced by the person's",
     "                    if not any(self._has(rest.get(field)) for field in ('affiliation', 'affiliations')):", '                    if True:'),
    ("the role person's identifier is not lifted for an entry without a name",
     "                        ident = {field: person.pop(field) for field in ('id', 'orcid') if self._has(person.get(field))}\n",
     '                        ident = {}\n'),
    ("an unnamed entry's own identifier is shown beside the role person's name",
     "                        for field in ('id', 'orcid'):\n                            if not self._has(rest.get(field)) or self._same_id(rest.get(field), ident.get(field)):\n                                rest.pop(field, None)",
     "                        if not ident:\n                            ident = {field: rest.pop(field) for field in ('id', 'orcid') if field in rest}"),
    ('the name that repeats the entry stays in details',
     "                            del person['name']", '                            pass'),
    ('the identifier that repeats the entry stays in details',
     "                            elif self._same_id(ident[field], person[field]):\n                                del person[field]", '                            pass'),
    ('the role label is left out',
     '            pairs = ([("Role", html.escape(self._plain(role)))] if role else []) + self._details_pairs(rest)', '            pairs = self._details_pairs(rest)'),
    ('affiliations are shown before affiliation whatever the record order',
     "for field in [key for key in rest if key in ('affiliation', 'affiliations')])",
     "for field in [key for key in ('affiliations', 'affiliation') if key in rest])"),
    ('other fields of an affiliation object are dropped',
     '            return label, self._details_html(rest)', '            return label, ""'),
    ('an orcid is matched anywhere in a value',
     "match = cls._ORCID.fullmatch(value.strip())", "match = cls._ORCID.search(value.strip())"),
    ('an orcid with spaces around it is not recognised',
     "match = cls._ORCID.fullmatch(value.strip())", "match = cls._ORCID.fullmatch(value)"),
    ('no space is allowed after the orcid prefix',
     r"orcid:\s*)?", "orcid:)?"),
    ('digits that are not ASCII count as an orcid',
     r"(?P<id>[0-9]{4}-[0-9]{4}-[0-9]{4}-[0-9]{3}[0-9X])", r"(?P<id>\d{4}-\d{4}-\d{4}-\d{3}[\dX])"),
    ('an orcid alone is linked in any field',
     "if not match or not (bare or match.group('prefix')):", 'if not match:'),
    ('an orcid alone is never linked',
     "orcid_id = self._orcid_id(orcid, bare=True)\n        cells = []", "orcid_id = self._orcid_id(orcid)\n        cells = []"),
    ('an orcid field that repeats the identifier is shown twice',
     '                orcid = None  # the orcid field repeats the identifier', '                pass'),
    ('a list in an orcid field is not linked',
     "            cells.append(self._details_html(orcid, key='orcid'))", '            cells.append(self._details_html(orcid))'),
    ('an orcid in details is not linked',
     "        orcid_id = self._orcid_id(value, bare=(key == 'orcid'))\n        if orcid_id:\n            return self._orcid_link(value, orcid_id)\n", ''),
    ('the orcid check character is not upper-cased in the address',
     "return match.group('id').upper()", "return match.group('id')"),
    ('a key that is not text raises in a label',
     "key = str(key).replace('_', ' ').replace('-', ' ')", "key = key.replace('_', ' ').replace('-', ' ')"),
    ('keys of mixed types are sorted without text',
     'keys = sorted(all_keys, key=str)', 'keys = sorted(all_keys)'),
    ('a top-level key that is not text stops the page',
     '        field_name = str(field_name)  # a key that is not text is no schema field, and must not stop the page\n', ''),
    ('entries that are not mappings are dropped from the person table',
     '                rows.append([self._cell(item), "", "", ""])\n                continue\n            rest = dict(item)\n            name = rest.pop(\'name\', None)',
     '                continue\n            rest = dict(item)\n            name = rest.pop(\'name\', None)'),
    ('entries that are not mappings are dropped from the funding table',
     '                rows.append([self._cell(item), "", "", ""])\n                continue\n            rest = dict(item)\n            grantor = rest.pop(\'grantor\', None)',
     '                continue\n            rest = dict(item)\n            grantor = rest.pop(\'grantor\', None)'),
    ('an empty entry gets a row in the person table',
     "            if not self._has(item):\n                continue\n            if not isinstance(item, dict):\n                rows.append([self._cell(item), \"\", \"\", \"\"])\n                continue\n            rest = dict(item)\n            name = rest.pop('name', None)",
     "            if not isinstance(item, dict):\n                rows.append([self._cell(item), \"\", \"\", \"\"])\n                continue\n            rest = dict(item)\n            name = rest.pop('name', None)"),
    ('an empty entry gets a row in the funding table',
     "            if not self._has(item):\n                continue\n            if not isinstance(item, dict):\n                rows.append([self._cell(item), \"\", \"\", \"\"])\n                continue\n            rest = dict(item)\n            grantor = rest.pop('grantor', None)",
     "            if not isinstance(item, dict):\n                rows.append([self._cell(item), \"\", \"\", \"\"])\n                continue\n            rest = dict(item)\n            grantor = rest.pop('grantor', None)"),
    ('an empty mapping is a value',
     '        return value is not None and value != [] and value != {}', '        return value is not None and value != []'),
    ('principal_investigator is not a role key',
     "_ROLE_KEYS = ('principal_investigator', 'author', 'creator', 'contributor')", "_ROLE_KEYS = ('author', 'creator', 'contributor')"),
    ('author is not a role key',
     "_ROLE_KEYS = ('principal_investigator', 'author', 'creator', 'contributor')", "_ROLE_KEYS = ('principal_investigator', 'creator', 'contributor')"),
    ('creator is not a role key',
     "_ROLE_KEYS = ('principal_investigator', 'author', 'creator', 'contributor')", "_ROLE_KEYS = ('principal_investigator', 'author', 'contributor')"),
    ('contributor is not a role key',
     "_ROLE_KEYS = ('principal_investigator', 'author', 'creator', 'contributor')", "_ROLE_KEYS = ('principal_investigator', 'author', 'creator')"),
    ('a role given as text is taken for the entry whatever it says',
     '                    if not person.strip() or not (name is None or self._same_name(name, person)):', '                    if not person.strip():'),
    ('a blank role text names an entry',
     '                    if not person.strip() or not (name is None or self._same_name(name, person)):',
     '                    if not (name is None or self._same_name(name, person)):'),
    ('a role given as text does not name an entry without a name',
     '                        name, ident = person, {}  # no identifier is known for a person given as text', '                        ident = {}'),
    ('a role text replaces the spelling of the entry name',
     '                    if name is None:\n                        name, ident = person, {}  # no identifier is known for a person given as text',
     '                    ident = {} if name is None else ident\n                    name = person'),
    ('a role text that repeats the entry name stays in details',
     '                        name, ident = person, {}  # no identifier is known for a person given as text\n                    del rest[role_key]',
     '                        name, ident = person, {}  # no identifier is known for a person given as text\n                        del rest[role_key]'),
    ("an unnamed entry's identifier is shown beside a person given as text",
     '                        name, ident = person, {}  # no identifier is known for a person given as text', '                        name = person'),
    ('every role key that names the entry is taken',
     '                role = self._humanize_key(role_key)\n                break', '                role = self._humanize_key(role_key)'),
    ('an unnamed entry whose role person has no name is taken for that person',
     "                    stands_for_entry = name is None and self._has(person.get('name'))", '                    stands_for_entry = name is None'),
    ("the role person's orcid is not lifted for an entry without a name",
     "                        ident = {field: person.pop(field) for field in ('id', 'orcid') if self._has(person.get(field))}\n",
     "                        ident = {field: person.pop(field) for field in ('id',) if self._has(person.get(field))}\n"),
    ("the role person's orcid is not lifted for a named entry",
     "                        ident = {field: rest.pop(field) for field in ('id', 'orcid') if self._has(rest.get(field))}\n                        for field in ('id', 'orcid'):",
     "                        ident = {field: rest.pop(field) for field in ('id', 'orcid') if self._has(rest.get(field))}\n                        for field in ('id',):"),
    ("the role person's affiliations field is not lifted",
     "                        for field in ('affiliation', 'affiliations'):\n                            if self._has(person.get(field)):",
     "                        for field in ('affiliation',):\n                            if self._has(person.get(field)):"),
    ('identifiers are compared with the spaces around them kept',
     '        return str(first).strip() == str(second).strip()', '        return str(first) == str(second)'),
    ('an iD alone and a prefixed form of it are not the same identifier',
     '        ids = self._orcid_id(str(first), bare=True), self._orcid_id(str(second), bare=True)',
     '        ids = self._orcid_id(str(first)), self._orcid_id(str(second))'),
    ('an orcid field that repeats an identifier that is not an ORCID is shown twice',
     '            if (ident_orcid is not None and ident_orcid == orcid_id) or self._same_id(ident, orcid):',
     '            if ident_orcid is not None and ident_orcid == orcid_id:'),
    ('a collection whose resources value is not a list stops the page or is dropped',
     'isinstance(value, dict) and isinstance(value.get("resources"), list):', 'isinstance(value, dict) and "resources" in value:'),
    ('entries of a resources list that are not mappings are dropped',
     '                    if others:', '                    if False:'),
    ('empty entries of a resources list make an item',
     'if not isinstance(resource, dict) and self._has(resource)]', 'if not isinstance(resource, dict)]'),
    ('a subclass with its own format_value does not format a top-level list',
     '        if isinstance(value, list) and not self._formats_values_itself():', '        if isinstance(value, list):'),
    ('every class is taken for one that formats values itself',
     '        return type(self).format_value is not HumanReadableRenderer.format_value', '        return True'),
    ('every subclass is taken for one that formats values itself',
     '        return type(self).format_value is not HumanReadableRenderer.format_value', '        return type(self) is not HumanReadableRenderer'),
    ('a class that inherits its own format_value from a subclass is not taken for one that formats values itself',
     '        return type(self).format_value is not HumanReadableRenderer.format_value', "        return 'format_value' in vars(type(self))"),
    ('a value of another type is not escaped (#6520)',
     '            return html.escape(self._plain(value), quote=False)\n    \n    def format_item', '            return str(value)\n    \n    def format_item'),
    ('the label of a key in a nested mapping is not escaped (#6520)',
     'formatted_key = html.escape(self._plain(self._humanize_key(key)), quote=False)', 'formatted_key = self._humanize_key(key)'),
    ('the split name of a distribution table is not escaped (#6520)',
     '<td><strong>{html.escape(self._plain(row[0]), quote=False)}</strong></td>', '<td><strong>{row[0]}</strong></td>'),
    ('the header of a generic table is not escaped (#6520)',
     '<th>{html.escape(self._plain(self._humanize_key(key)), quote=False)}</th>', '<th>{self._humanize_key(key)}</th>'),
    ('the target of a doi link is not escaped (#6520)',
     '<a href="{html.escape(url)}" target="_blank">', '<a href="{url}" target="_blank">'),
    ('the text of a doi link is not escaped (#6520)',
     '<a href="{html.escape(url)}" target="_blank">{html.escape(s, quote=False)}</a>', '<a href="{html.escape(url)}" target="_blank">{s}</a>'),
    ('the target of an address link is not escaped (#6520)',
     '<a href="{html.escape(s)}" target="_blank">', '<a href="{s}" target="_blank">'),
    ('the text of an address link is not escaped (#6520)',
     '<a href="{html.escape(s)}" target="_blank">{html.escape(s, quote=False)}</a>', '<a href="{html.escape(s)}" target="_blank">{s}</a>'),
    ('a quote in the target of an address link is not escaped (#6520)',
     '<a href="{html.escape(s)}" target="_blank">', '<a href="{html.escape(s, quote=False)}" target="_blank">'),
    ('the text of a description field is not escaped (#6520)',
     '        if key and str(key).lower() in self._DESCRIPTION_FIELDS:\n            return f\'<div class="long-description">{html.escape(s, quote=False)}</div>\'', '        if key and str(key).lower() in self._DESCRIPTION_FIELDS:\n            return f\'<div class="long-description">{s}</div>\''),
    ('a long text is not escaped (#6520)',
     '        if len(s) > 80:\n            return f\'<div class="long-description">{html.escape(s, quote=False)}</div>\'', '        if len(s) > 80:\n            return f\'<div class="long-description">{s}</div>\''),
    ('a short text is not escaped (#6520)',
     '\n        return html.escape(s, quote=False)\n', '\n        return s\n'),
    ('a quote in text is escaped (#6520)',
     '\n        return html.escape(s, quote=False)\n', '\n        return html.escape(s)\n'),
    ('a title taken from the record is not escaped (#6520)',
     'return html.escape(self._plain(title).strip(), quote=False)  # record text', 'return title.strip()'),
    ('the label of an item is not escaped (#6520)',
     '{{ humanize_key(item.key)|text }}', '{{ humanize_key(item.key) }}'),
    ('the title given by the caller is escaped again (#6520)',
     '<h1>{{ title }}</h1>', '<h1>{{ title|text }}</h1>'),
    ('a provenance row given by the caller is escaped again (#6520)',
     '<tr><th>{{ label }}</th><td>{{ value }}</td></tr>', '<tr><th>{{ label }}</th><td>{{ value|text }}</td></tr>'),
    ('render_yaml_file does not escape the title it passes (#6520)',
     'renderer.render_to_html(data, safe(base_name), css_file=css_name,', 'renderer.render_to_html(data, base_name, css_file=css_name,'),
    ('render_yaml_file does not escape the provenance rows it passes (#6520)',
     '    rows = [(safe(label), safe(value)) for label, value in rows] if rows else rows\n', ''),
    ('render_yaml_file does not escape the unverified rows it passes (#6520)',
     '    unverified = [(safe(field), safe(reason)) for field, reason in unverified] if unverified else unverified\n', ''),
    ('a header of the distribution table is not escaped (#6542)',
     '<th>{html.escape(self._plain(cat_name), quote=False)}</th>', '<th>{cat_name}</th>'),
    ('a cell of the distribution table is not escaped (#6542)',
     '<td>{html.escape(self._plain(row[i]), quote=False)}</td>', '<td>{row[i]}</td>'),
    ('a text is not made a built-in string before it is escaped (#6520)',
     '        s = self._plain(s)  # a built-in string, whatever type of text the caller holds (#6520)\n', '\n'),
    ('the conversion to a built-in string hands back whatever str gives (#6520)',
     '        return str.__str__(str(value))\n', '        return str(value)\n'),
    ('the split name is not made a built-in string (#6520)',
     '{html.escape(self._plain(row[0]), quote=False)}', '{html.escape(row[0], quote=False)}'),
    ('a text in a table cell is not made a built-in string (#6520)',
     '            escaped = html.escape(self._plain(value))\n', '            escaped = html.escape(value)\n'),
    ('a value in a list in a table cell is not made a built-in string (#6520)',
     'return ", ".join(html.escape(self._plain(v)) for v in value)', 'return ", ".join(html.escape(str(v)) for v in value)'),
    ('a value in a mapping in a table cell is not made a built-in string (#6520)',
     '{html.escape(self._plain(v))}"\n', '{html.escape(str(v))}"\n'),
    ('a value of another type in a table cell is not made a built-in string (#6520)',
     '        else:\n            return html.escape(self._plain(value))\n    \n    def _format_list_fallback', '        else:\n            return html.escape(str(value))\n    \n    def _format_list_fallback'),
    ('a scalar in the two tables is not made a built-in string (#6520)',
     '        return html.escape(self._plain(value)) if self._has(value) else ""\n', '        return html.escape(str(value)) if self._has(value) else ""\n'),
    ('another field of a table entry is not made a built-in string (#6520)',
     '        return html.escape(self._plain(value))\n\n    def _cell(self, value):', '        return html.escape(str(value))\n\n    def _cell(self, value):'),
    ('a large number is not escaped (#6520)',
     '            return html.escape(self._plain(f"{n:,}"), quote=False)\n', '            return f"{n:,}"\n'),
    ('the text of a large number is not made a built-in string (#6520)',
     'html.escape(self._plain(f"{n:,}"), quote=False)', 'html.escape(f"{n:,}", quote=False)'),
    ('a number is not escaped (#6520)',
     '        return html.escape(self._plain(n), quote=False)\n', '        return str(n)\n'),
    ('the text of a number is not made a built-in string (#6520)',
     'html.escape(self._plain(n), quote=False)', 'html.escape(str(n), quote=False)'),
    ('a record title is not made a built-in string (#6520)',
     'html.escape(self._plain(title).strip(), quote=False)', 'html.escape(title.strip(), quote=False)'),
    ('the label of an item is not made a built-in string (#6520)',
     'lambda value: html.escape(self._plain(value), quote=False)', 'lambda value: html.escape(str(value), quote=False)'),
    ('the label of a key in a nested mapping is not made a built-in string (#6520)',
     'formatted_key = html.escape(self._plain(self._humanize_key(key)), quote=False)', 'formatted_key = html.escape(self._humanize_key(key), quote=False)'),
    ('the header of a generic table is not made a built-in string (#6520)',
     '<th>{html.escape(self._plain(self._humanize_key(key)), quote=False)}</th>', '<th>{html.escape(self._humanize_key(key), quote=False)}</th>'),
    ('the label of a provenance row given by the caller is escaped again (#6520)',
     '<tr><th>{{ label }}</th>', '<tr><th>{{ label|text }}</th>'),
    ('the field of an unverified row given by the caller is escaped again (#6520)',
     '<li><code>{{ field }}</code>', '<li><code>{{ field|text }}</code>'),
    ('the reason of an unverified row given by the caller is escaped again (#6520)',
     '</code> — {{ reason }}</li>', '</code> — {{ reason|text }}</li>'),
    ('the label of another field of a table entry is not made a built-in string (#6520)',
     'pairs.append((html.escape(self._plain(self._humanize_key(key))), inner))', 'pairs.append((html.escape(self._humanize_key(key)), inner))'),
    ('the label of a key in a mapping in a table cell is not made a built-in string (#6520)',
     '{html.escape(self._plain(self._humanize_key(k)))}:</strong>', '{html.escape(self._humanize_key(k))}:</strong>'),
]


def run_tests(copy):
    env = dict(os.environ, PYTHONPATH=str(copy / 'src'), PYTHONDONTWRITEBYTECODE='1')
    done = subprocess.run([sys.executable, '-B', '-m', 'pytest', TESTS, '-q', '-x', '-p', 'no:cacheprovider'],
                          cwd=ROOT, env=env, capture_output=True, text=True, check=False)
    return done.returncode, (done.stdout.strip().splitlines() or [''])[-1]


def main():
    source = (ROOT / RENDERER).read_text(encoding='utf-8')
    results, survivors, unusable = {}, [], []
    with tempfile.TemporaryDirectory() as scratch:
        copy = Path(scratch)
        shutil.copytree(ROOT / 'src/data_sheets_schema', copy / 'src/data_sheets_schema',
                        ignore=shutil.ignore_patterns('__pycache__'))
        target = copy / RENDERER
        where = subprocess.run([sys.executable, '-B', '-c',
                                'import data_sheets_schema.rendering.human_readable_renderer as m; print(m.__file__)'],
                               cwd=ROOT, env=dict(os.environ, PYTHONPATH=str(copy / 'src')),
                               capture_output=True, text=True, check=True).stdout.strip()
        if Path(where).resolve() != target.resolve():
            raise SystemExit(f'the tests would not import the copy: {where}')
        code, last = run_tests(copy)
        results['unbroken'] = {'exit': code, 'last_line': last}
        for name, old, new in BREAKAGES:
            if source.count(old) != 1:
                unusable.append(name)
                results[name] = {'unusable': f'the text occurs {source.count(old)} times in the renderer'}
                continue
            target.write_text(source.replace(old, new), encoding='utf-8')
            code, last = run_tests(copy)
            results[name] = {'a_test_fails': code == 1, 'exit': code, 'last_line': last}
            if code == 0:
                survivors.append(name)
            elif code != 1:  # pytest did not get as far as a failing test (a collection error, say)
                unusable.append(name)
        target.write_text(source, encoding='utf-8')
    ok = results['unbroken']['exit'] == 0 and not survivors and not unusable
    print(json.dumps({'breakages': len(BREAKAGES), 'survivors': survivors, 'unusable': unusable,
                      'ok': ok, 'results': results}, indent=1))
    return 0 if ok else 1


if __name__ == '__main__':
    raise SystemExit(main())
