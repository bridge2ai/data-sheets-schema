"""Issue 6619 chained D128 successor evidence, 2026-12-09.

Purpose: issue 6619 removes four dropped native lane names (native-capacity-01 to -04) from the
module constant _COMMON_CHECKS in src/data_sheets_schema/native_execution_registration_v2.py and
updates the generation-specificity scanner's v3 copy of that module statement (scan.py, the v3
template of _native_producer_module_matches). The scanner's bytes change, and the D128 gate
(tests/test_native_d128_scanner_comparison.py) refuses any scanner but the approved one until a
reviewed successor ledger is pinned. This helper prepares that ledger as a seventh successor,
chained after the PR6698 one. It is derived from compare_pr6698_d128_successor_20261209.py, which
is unchanged, as are the historical D128 fixture and the six earlier successors.

The expected delta, enumerated (anything else stops with no proposal):
- Scanner assets: exactly one changes, scan.py, from SCANNER_BEFORE_SHA256 to
  SCANNER_AFTER_SHA256. Its text changes in one line only, the v3 copy of the statement (the
  second of the two lines that begin with STATEMENT_LINE_START, line SCANNER_EDIT_LINE), by
  losing REMOVED_TEXT and nothing else. The v2 copy is the historical version 2 module kept
  verbatim (it equals the statement of the module at f5c7c312f, which
  test_6246_v3_real_source_and_crossed_templates requires to match it), so it does not change.
- The module: its statement loses REMOVED_TEXT and nothing else, and the scanner's v3 copy is
  that new statement as ast.unparse writes it.
- Arrays: no change at all. The rows this edit could reach are (a) rows on one of the two edited
  files, which a line-only move could shift, and (b) rows whose text carries one of the four names,
  the constant's name or an edited path. The arrays the PR6698 successor approved carry 0 rows of
  either kind in hits, violations and test_dependencies (AFFECTED_ROWS), and so must the
  candidate's. So every row is an exact match in order: no relocation, no changed field, no
  removed row, no added row. A row of kind (a) or (b) on either side stops.

Departure from the PR6698 procedure: the edited scanner refuses the predecessor tree, whose module
still carries the four names (scan.py exits 2: "v2 producer module execution is not exact"). The
predecessor is therefore scanned with its own committed scanner, whose assets must be the ones the
PR6698 successor approved. The baseline and the candidate are scanned with the candidate's scanner,
as the gate scans them. The gate never scans the predecessor: it rebuilds the predecessor's arrays
from the baseline scan and the PR6698 ledger, as before.

Assignment: the lead's brief of 2026-12-09 for issue 6619 reports the owner's approval, by name, of
this scanner edit and this D128 link. Inputs: immutable local commits (the historical baseline, the
predecessor main commit whose arrays the PR6698 successor approved, and the candidate), complete Git
exports, the unchanged historical approval with its exact retained evidence, and the unchanged PR6698
successor fixture. Outputs (all under the external --output directory): a plan, three serial scan
records, the full comparisons and a proposal that confers no approval. Line numbers that a row's
text quotes are masked with chr(0), ASCII digits only, when rows are paired; the stop rule itself
admits exact matches only.

No native binary, generation code, provider, network or Git mutation is used.
Each prepare/scan/compare invocation is separate; there is no batch/approval mode.
Serves: issue 6619.
"""

import argparse
import ast
from collections import defaultdict, deque
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time


ROOT = Path(__file__).resolve().parents[2]
SELF = 'scripts/adhoc/compare_pr6619_d128_successor_20261209.py'
EXPORTER = 'scripts/adhoc/native_u5_inputs_20261108.py'
HISTORICAL_FIXTURE = 'tests/fixtures/native_d128_approved.json'
HISTORICAL_SHA = 'b54b057ab074e1154ff05cceddc27e96fe980ad340d9ebf97669e82aca3c2373'
EVIDENCE_SHA = '16b09d196f13addd5b4b15eac3baf86d328ff3cd76131649dbca60d2e6d6f69a'
PREDECESSOR_FIXTURE = 'tests/fixtures/native_d128_pr6698_successor.json'
PREDECESSOR_SHA = 'e4207eea17c7c2205537bf84bd2cab79606ecfa5801a29a40765e3baf4f0aa2e'
PREDECESSOR_KIND = 'pr6698_d128_reviewed_successor'
BASELINE = 'cf50d9a1c059f3b5030103378ccef33619475dde'
REFERENCE = '1de1d0ff67f8e622ce14862effcba9050d5147c2'
FROZEN = ROOT.parent / 'scratch-d128-1de1d0ff6-20261119/itemized-scanner-comparison.json'
SKILL = '.claude/skills/d4d-generation-specificity-audit'
ARRAYS = ('hits', 'violations', 'test_dependencies')
KINDS = ('relocations', 'changed_fields', 'removed', 'added')
ASSIGNMENT = ('Issue 6619 assignment 2026-12-09: four dropped native lane names leave _COMMON_CHECKS and the '
              "scanner's v3 copy of that statement; one scanner asset changes, no array changes; historical "
              'D128 decision and the six earlier successors unchanged')
# The one scanner asset this assignment may change, and its exact before and after bytes.
SCANNER = SKILL + '/scan.py'
SCANNER_BEFORE_SHA256 = '886a281fabdf1ab39cc281325205dd4f3640eb2c9b67055bd1ae245d6fe3503f'
SCANNER_AFTER_SHA256 = '92ae3d9cf93383d4c3966c9c4a35259918f3de4cc6d64742b6532d4e39ac54ef'
# The edited statement and what leaves it.
MODULE = 'src/data_sheets_schema/native_execution_registration_v2.py'
EDITED_PATHS = (MODULE, SCANNER)
STATEMENT_NAME = '_COMMON_CHECKS'
STATEMENT_LINE_START = '        "' + STATEMENT_NAME + ' = '
REMOVED_NAMES = ('native-capacity-01', 'native-capacity-02', 'native-capacity-03', 'native-capacity-04')
REMOVED_TEXT = ''.join(repr(name) + ', ' for name in REMOVED_NAMES)
V2_COPY, V3_COPY = 0, 1
SCANNER_EDIT_LINE = 13248
SCANNER_EDIT = dict(path=SCANNER, before_sha256=SCANNER_BEFORE_SHA256, after_sha256=SCANNER_AFTER_SHA256,
                    line=SCANNER_EDIT_LINE, copy='v3', removed_text=REMOVED_TEXT)
# Rows of kind (a) or (b) above, counted on the PR6698-approved arrays and on the candidate's.
AFFECTED_ROWS = {'hits': 0, 'violations': 0, 'test_dependencies': 0}
# Kept from the PR6519 helper so a row's identity is computed the same way: line numbers a text quotes
# are masked, ASCII digits only ([0-9], never \d), with a character no scanned text holds.
QUOTED_LINE = re.compile(r'(\.py):[0-9]+')
DELTA_LABEL = 'predecessor_main_to_current_candidate'
ENV = {'PATH': '/usr/bin:/bin:/usr/sbin:/sbin', 'GIT_NO_LAZY_FETCH': '1',
       'GIT_ALLOW_PROTOCOL': '', 'GIT_CONFIG_GLOBAL': '/dev/null',
       'GIT_CONFIG_SYSTEM': '/dev/null', 'GIT_CONFIG_NOSYSTEM': '1',
       'GIT_OPTIONAL_LOCKS': '0', 'GIT_TERMINAL_PROMPT': '0'}


def need(condition, message):
    if not condition:
        raise ValueError(message)


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'),
                      ensure_ascii=False, allow_nan=False).encode('utf-8')


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def same(left, right):
    return encoded(left) == encoded(right)


def decode(raw):
    def pairs(rows):
        result = {}
        for key, value in rows:
            need(key not in result, 'duplicate JSON key')
            result[key] = value
        return result
    def invalid(value):
        raise ValueError('nonfinite JSON value: ' + value)
    return json.loads(raw, object_pairs_hook=pairs, parse_constant=invalid)


def save(path, value):
    raw = (json.dumps(value, indent=2, sort_keys=True, ensure_ascii=True, allow_nan=False)
           .replace(chr(64), '\\u0040') + '\n').encode('utf-8')
    need(not path.exists() and not path.is_symlink(), 'preserve existing output: ' + str(path))
    with path.open('xb') as stream:
        stream.write(raw)
    need(path.read_bytes() == raw, 'persisted output differs')
    return {'path': str(path), 'bytes': len(raw), 'sha256': sha(raw)}


def full_sha(value):
    need(type(value) is str and re.fullmatch('[0-9a-f]{40}', value) is not None,
         'full immutable commit required')
    return value


def git(repo, *args):
    completed = subprocess.run(['/usr/bin/git', '--no-replace-objects', '-c',
        'core.hooksPath=/dev/null', '-c', 'core.fsmonitor=false', '-c',
        'protocol.allow=never', *args], cwd=repo, env=ENV,
        capture_output=True, timeout=120)
    need(completed.returncode == 0, 'local Git read failed: ' + completed.stderr.decode(errors='replace'))
    return completed.stdout


def array_shape(arrays):
    need(type(arrays) is dict and set(arrays) == set(ARRAYS), 'complete array roster required')
    need(all(type(rows) is list and all(type(row) is dict for row in rows)
             for rows in arrays.values()), 'complete object arrays required')


def fields(before, after):
    return sorted(key for key in set(before) | set(after)
        if (key in before) != (key in after) or not same(before.get(key), after.get(key)))


def positions(before, after):
    rows = []
    for index in range(max(len(before), len(after))):
        left, right = index < len(before), index < len(after)
        if left and right and same(before[index], after[index]):
            continue
        row = dict(index=index, before_present=left, after_present=right)
        if left: row['before'] = before[index]
        if right: row['after'] = after[index]
        if left and right: row['differing_fields'] = fields(before[index], after[index])
        rows.append(row)
    return rows


def diff_array(before, after):
    """Occurrence accounting from the reviewed H1 v3 comparator; types survive."""
    need(type(before) is list and type(after) is list
         and all(type(row) is dict for row in before + after), 'object arrays required')
    old, new = set(range(len(before))), set(range(len(after)))
    def pair(key):
        available = defaultdict(deque)
        for index in sorted(new):
            available[key(after[index])].append(index)
        pairs = []
        for index in sorted(old):
            matches = available[key(before[index])]
            if matches:
                pairs.append((index, matches.popleft()))
        for left, right in pairs:
            old.remove(left)
            new.remove(right)
        return pairs
    exact = pair(encoded)
    moved = pair(lambda row: encoded({key: value for key, value in row.items() if key != 'line'}))
    anchor = ('path', 'category', 'pattern', 'match', 'context', 'snippet')
    changed = pair(lambda row: encoded({key: row[key] for key in anchor if key in row}))
    def record(indices):
        left, right = indices
        return dict(before_index=left, after_index=right, before=before[left], after=after[right],
                    differing_fields=fields(before[left], after[right]))
    relocations = [record(indices) for indices in moved]
    need(all(row['differing_fields'] == ['line'] for row in relocations), 'non-coordinate relocation')
    ledger = dict(before_count=len(before), after_count=len(after),
        before_sha256=sha(encoded(before)), after_sha256=sha(encoded(after)),
        exact_matches=[[left, right] for left, right in exact], relocations=relocations,
        changed_fields=[record(indices) for indices in changed],
        removed=[dict(before_index=index, before=before[index]) for index in sorted(old)],
        added=[dict(after_index=index, after=after[index]) for index in sorted(new)],
        positional_differences=positions(before, after), exact_arrays_equal=same(before, after))
    validate_array(before, after, ledger)
    return ledger


def validate_array(before, after, ledger):
    need(type(ledger['before_count']) is int and type(ledger['after_count']) is int
         and ledger['before_count'] == len(before) and ledger['after_count'] == len(after),
         'complete array counts differ')
    need(sha(encoded(before)) == ledger['before_sha256']
         and sha(encoded(after)) == ledger['after_sha256'], 'ordered full-array hashes differ')
    old, new = [], []
    def index(value, rows):
        need(type(value) is int and 0 <= value < len(rows), 'invalid occurrence index')
        return value
    for pair in ledger['exact_matches']:
        need(type(pair) is list and len(pair) == 2, 'invalid exact pair')
        left, right = index(pair[0], before), index(pair[1], after)
        need(same(before[left], after[right]), 'exact occurrence changed')
        old.append(left); new.append(right)
    for kind in ('relocations', 'changed_fields'):
        for row in ledger[kind]:
            left, right = index(row['before_index'], before), index(row['after_index'], after)
            need(same(before[left], row['before']) and same(after[right], row['after']), 'changed occurrence differs')
            changed = fields(before[left], after[right])
            need(changed == row['differing_fields'] and bool(changed), 'changed-field ledger differs')
            if kind == 'relocations': need(changed == ['line'], 'relocation changed another field')
            old.append(left); new.append(right)
    for row in ledger['removed']:
        left = index(row['before_index'], before)
        need(same(before[left], row['before']), 'removed occurrence differs')
        old.append(left)
    for row in ledger['added']:
        right = index(row['after_index'], after)
        need(same(after[right], row['after']), 'added occurrence differs')
        new.append(right)
    need(sorted(old) == list(range(len(before))) and sorted(new) == list(range(len(after))),
         'duplicate, missing or extra occurrence accounting')
    if 'positional_differences' in ledger:
        need(same(ledger['positional_differences'], positions(before, after)), 'positional ledger differs')
    if 'exact_arrays_equal' in ledger:
        need(type(ledger['exact_arrays_equal']) is bool and ledger['exact_arrays_equal'] == same(before, after),
             'ordered array equality differs')


def comparable(row):
    """A row without its line number, and with the line numbers its text quotes masked.

    The mask is a character no scanned text holds, so a text that merely says something where another
    row quotes a number is a different row (the first review of the PR6519 ledger, kept unchanged here).
    """
    value = {key: item for key, item in row.items() if key != 'line'}
    if type(value.get('model_text_function')) is str:
        value['model_text_function'] = QUOTED_LINE.sub(r'\1:' + chr(0), value['model_text_function'])
    return value


def row_identity(row):
    """One hash for a row's content, whatever line numbers it or its text carries."""
    return sha(encoded(comparable(row)))


def align_array(before, after):
    """Pair two arrays in order: each new row with the next old row that says the same thing.

    The PR6698 helper's alignment, unchanged. Rows are many and most are alike, so pairing by content
    alone (diff_array) can cross. The PR6519 alignment let a new row that did not continue the old sequence be an added one and refused a
    removal; this one is its mirror. A new row keeps its place, an old row that the new sequence does
    not continue is a removed one, and any new row left once the old rows are spent is an added one.
    Every occurrence is accounted, so a ledger exists for any two arrays and the stop rule, not this
    pairing, decides what passes. A pair that differs in its line only is a relocation; any other
    difference is a changed row.
    """
    need(type(before) is list and type(after) is list
         and all(type(row) is dict for row in before + after), 'object arrays required')
    left_keys = [encoded(comparable(row)) for row in before]
    right_keys = [encoded(comparable(row)) for row in after]
    pairs, removed, right = [], [], 0
    for left, key in enumerate(left_keys):
        if right < len(right_keys) and right_keys[right] == key:
            pairs.append((left, right))
            right += 1
        else:
            removed.append(left)
    added = list(range(right, len(after)))
    def record(left, right):
        return dict(before_index=left, after_index=right, before=before[left], after=after[right],
                    differing_fields=fields(before[left], after[right]))
    exact = [[left, right] for left, right in pairs if same(before[left], after[right])]
    moved = [record(left, right) for left, right in pairs if not same(before[left], after[right])]
    ledger = dict(before_count=len(before), after_count=len(after),
        before_sha256=sha(encoded(before)), after_sha256=sha(encoded(after)), exact_matches=exact,
        relocations=[row for row in moved if row['differing_fields'] == ['line']],
        changed_fields=[row for row in moved if row['differing_fields'] != ['line']],
        removed=[dict(before_index=index, before=before[index]) for index in removed],
        added=[dict(after_index=index, after=after[index]) for index in added])
    validate_array(before, after, ledger)
    return ledger


def compare(label, before, after):
    array_shape(before); array_shape(after)
    ledgers = {name: diff_array(before[name], after[name]) for name in ARRAYS}
    return {'label': label, 'arrays': ledgers,
            'exact_arrays_equal': all(row['exact_arrays_equal'] for row in ledgers.values())}


def historical(fixture_raw, evidence_raw):
    need(sha(fixture_raw) == HISTORICAL_SHA and sha(evidence_raw) == EVIDENCE_SHA,
         'historical fixture or evidence changed')
    approved, evidence = decode(fixture_raw), decode(evidence_raw)
    need(approved['decision'] == 'D128' and type(approved['version']) is int and approved['version'] == 1
         and approved['source_evidence_sha256'] == EVIDENCE_SHA
         and approved['baseline']['commit'] == BASELINE
         and approved['reference_candidate']['commit'] == REFERENCE
         and approved['tool_commit'] == REFERENCE, 'historical approval identity differs')
    frozen = {}
    for label, role in (('saved_main_cf50', 'baseline'), ('candidate', 'reference_candidate')):
        matches = [row for row in evidence['inputs'] if row['label'] == label]
        need(len(matches) == 1, 'historical input is not unique')
        value = matches[0]
        need(value['derivation_complete'] is True and same(value['source'], approved[role])
             and value['tool_commit'] == REFERENCE
             and same(value['tool_assets_sha256'], approved['tool_assets_sha256']),
             'historical source/tool pins differ')
        array_shape(value['arrays'])
        frozen[role] = value
    before, after = frozen['baseline']['arrays'], frozen['reference_candidate']['arrays']
    for name in ARRAYS:
        validate_array(before[name], after[name], approved['arrays'][name])
    need(len(approved['exact_violations']) == 9
         and same(before['violations'], approved['exact_violations'])
         and same(after['violations'], approved['exact_violations']), 'historical violation objects differ')
    return approved, frozen


def predecessor_successor(raw, approved_for_plan):
    """The unchanged PR6698 successor, read without importing its helper."""
    need(sha(raw) == PREDECESSOR_SHA, 'PR6698 successor fixture changed')
    value = decode(raw)
    need(value.get('kind') == PREDECESSOR_KIND and type(value.get('version')) is int and value['version'] == 1
         and value.get('historical_fixture_sha256') == HISTORICAL_SHA
         and value.get('historical_evidence_sha256') == EVIDENCE_SHA
         and value.get('historical_owner_decision_changed') is False, 'PR6698 successor identity differs')
    need(type(value.get('arrays')) is dict and set(value['arrays']) == set(ARRAYS), 'PR6698 successor lacks complete arrays')
    need(type(value.get('tool_assets_sha256')) is dict
         and value['tool_assets_sha256'].get(SCANNER) == SCANNER_BEFORE_SHA256,
         'the PR6698 successor did not approve the scanner this edit starts from')
    if approved_for_plan is not None:
        need(same(value.get('baseline'), approved_for_plan['baseline'])
             and same(value.get('exact_violations'), approved_for_plan['exact_violations']),
             'PR6698 successor differs from the historical approval')
    return value


def require_tool_assets(previous, current):
    """The scanner assets differ from the approved ones in scan.py alone, by the pinned bytes."""
    need(type(previous) is dict and type(current) is dict and set(previous) == set(current)
         and SCANNER in current and all(type(digest) is str and re.fullmatch('[0-9a-f]{64}', digest)
                                        for digest in list(previous.values()) + list(current.values())),
         'scanner asset roster differs')
    need(previous[SCANNER] == SCANNER_BEFORE_SHA256 and current[SCANNER] == SCANNER_AFTER_SHA256,
         'scan.py is not the pinned before/after pair')
    need(all(current[name] == digest for name, digest in previous.items() if name != SCANNER),
         'a scanner asset other than scan.py changed')
    delta = [dict(path=path, before_sha256=previous[path], after_sha256=current[path])
             for path in sorted(previous) if previous[path] != current[path]]
    need(delta == [dict(path=SCANNER, before_sha256=SCANNER_BEFORE_SHA256, after_sha256=SCANNER_AFTER_SHA256)],
         'scanner asset delta differs')
    return delta


def statement(raw):
    """The module's one assignment to the constant, as ast.unparse writes it."""
    tree = ast.parse(raw)
    found = [ast.unparse(node) for node in tree.body if isinstance(node, ast.Assign)
             and [ast.unparse(target) for target in node.targets] == [STATEMENT_NAME]]
    need(len(found) == 1, 'the module does not assign the constant exactly once')
    return found[0]


def require_scanner_edit(before, after):
    """scan.py changes in one line, the v3 copy of the statement, which loses REMOVED_TEXT only."""
    need(type(before) is bytes and type(after) is bytes, 'scanner bytes required')
    need(sha(before) == SCANNER_BEFORE_SHA256 and sha(after) == SCANNER_AFTER_SHA256,
         'scan.py is not the pinned before/after pair')
    old, new = before.decode('utf-8').split('\n'), after.decode('utf-8').split('\n')
    need(len(old) == len(new), 'the scanner edit added or removed a line')
    copies = [index for index, line in enumerate(old) if line.startswith(STATEMENT_LINE_START)]
    need(len(copies) == 2 and copies == [index for index, line in enumerate(new) if line.startswith(STATEMENT_LINE_START)],
         'the scanner does not keep exactly two copies of the statement')
    changed = [index for index in range(len(old)) if old[index] != new[index]]
    need(changed == [copies[V3_COPY]] and changed[0] + 1 == SCANNER_EDIT_LINE,
         'the scanner edit is not the v3 copy alone')
    line = old[changed[0]]
    need(line.count(REMOVED_TEXT) == 1 and new[changed[0]] == line.replace(REMOVED_TEXT, '', 1)
         and not any(repr(name) in new[changed[0]] for name in REMOVED_NAMES),
         'the v3 copy changed by more than the four names')
    need(old[copies[V2_COPY]] == new[copies[V2_COPY]] and old[copies[V2_COPY]] == line,
         'the historical v2 copy changed, or the two copies differed before the edit')
    return dict(path=SCANNER, before_sha256=sha(before), after_sha256=sha(after), line=changed[0] + 1,
                copy='v3', removed_text=REMOVED_TEXT)


def require_module_edit(before, after, scanner_after):
    """The module's statement loses REMOVED_TEXT only, and the scanner's v3 copy is the new statement."""
    old, new = statement(before), statement(after)
    need(old.count(REMOVED_TEXT) == 1 and new == old.replace(REMOVED_TEXT, '', 1),
         'the module statement changed by more than the four names')
    lines = [line for line in scanner_after.decode('utf-8').split('\n') if line.startswith(STATEMENT_LINE_START)]
    need(len(lines) == 2 and ast.literal_eval(lines[V3_COPY].strip()) == new + '\n',
         'the scanner v3 copy is not the edited module statement')
    return dict(path=MODULE, before_statement_sha256=sha(old.encode('utf-8')),
                after_statement_sha256=sha(new.encode('utf-8')), removed_text=REMOVED_TEXT)


def affected_rows(arrays):
    """Rows this edit could reach: on an edited file, or whose text carries a removed name, the
    constant's name or an edited path."""
    array_shape(arrays)
    needles = REMOVED_NAMES + (STATEMENT_NAME,) + EDITED_PATHS
    def reached(row):
        return row.get('path') in EDITED_PATHS or any(needle in encoded(row).decode('utf-8') for needle in needles)
    return {name: [index for index, row in enumerate(arrays[name]) if reached(row)] for name in ARRAYS}


def require_unaffected(arrays, label):
    found = affected_rows(arrays)
    need(all(len(found[name]) == AFFECTED_ROWS[name] for name in ARRAYS),
         label + ': rows this edit could reach differ from the enumerated count: '
         + json.dumps({name: found[name] for name in ARRAYS}, sort_keys=True))
    return found


def require_stop_rule(delta):
    """The rule for this assignment, on the predecessor-to-candidate ledgers.

    Nothing a ledger declares is taken on trust: every occurrence is accounted exactly once and
    keeps its place. Whether the objects are the scanned ones is `require_delta_on_arrays`' check.
    The enumerated array delta is empty, so every row is an exact match at its own index; a
    relocation, a changed field, a removed row or an added row stops, in every array.
    """
    need(type(delta) is dict and set(delta) == set(ARRAYS), 'delta lacks complete arrays')
    for name in ARRAYS:
        ledger = delta[name]
        need(type(ledger) is dict and all(type(ledger.get(key)) is list for key in
             ('exact_matches', 'relocations', 'changed_fields', 'added', 'removed')), name + ': incomplete ledger')
        need(ledger['added'] == [], name + ': an added row stops this assignment')
        need(ledger['removed'] == [], name + ': a removed row stops this assignment')
        need(ledger['relocations'] == [], name + ': a relocated row stops this assignment')
        need(ledger['changed_fields'] == [], name + ': a changed field stops this assignment')
        count = ledger.get('before_count')
        need(type(count) is int and count >= 0 and type(ledger.get('after_count')) is int
             and ledger['after_count'] == count, name + ': array length changed')
        need(type(ledger.get('before_sha256')) is str and ledger.get('before_sha256') == ledger.get('after_sha256'),
             name + ': ordered array hash changed')
        pairs = ledger['exact_matches']
        need(all(type(pair) is list and len(pair) == 2 and all(type(value) is int for value in pair) for pair in pairs),
             name + ': malformed exact pair')
        need(pairs == [[index, index] for index in range(count)],
             name + ': an occurrence changed position, or the accounting is duplicate, missing or extra')


def predecessor_arrays(predecessor, before):
    """The arrays the PR6698 successor approved, rebuilt from the baseline arrays and its ledger.

    The gate scans the historical baseline and the candidate, never the
    predecessor commit. Every approved occurrence is an exact match of a
    baseline object or a row that carries its object, so the arrays follow
    from the two, and their hashes must be the ones that successor pinned.
    """
    need(type(predecessor) is dict and predecessor.get('kind') == PREDECESSOR_KIND, 'predecessor is not the PR6698 successor')
    array_shape(before)
    rebuilt = {}
    for name in ARRAYS:
        ledger, old = predecessor['arrays'][name], before[name]
        need(len(old) == ledger['before_count'] and sha(encoded(old)) == ledger['before_sha256'],
             name + ': baseline arrays are not the ones the PR6698 successor starts from')
        need(type(ledger['after_count']) is int and ledger['after_count'] >= 0, name + ': invalid PR6698 successor count')
        rows = [None] * ledger['after_count']
        def place(index, row):
            need(type(index) is int and 0 <= index < len(rows) and rows[index] is None and type(row) is dict,
                 name + ': the PR6698 successor arrays cannot be rebuilt')
            rows[index] = row
        for pair in ledger['exact_matches']:
            need(type(pair) is list and len(pair) == 2 and type(pair[0]) is int and 0 <= pair[0] < len(old),
                 name + ': the PR6698 successor arrays cannot be rebuilt')
            place(pair[1], old[pair[0]])
        for kind in ('relocations', 'changed_fields', 'added'):
            for row in ledger[kind]:
                place(row['after_index'], row['after'])
        need(all(row is not None for row in rows) and sha(encoded(rows)) == ledger['after_sha256'],
             name + ': the PR6698 successor arrays cannot be rebuilt')
        rebuilt[name] = rows
    return rebuilt


def require_delta_on_arrays(value, predecessor, before, after):
    """Bind the chained delta to the scanned arrays (review 2, D1).

    `before` and `after` are the complete baseline and candidate arrays of the
    two scans the gate already makes. The delta must account every occurrence
    between the rebuilt PR6698 successor arrays and the candidate's, object by
    object, and still satisfy the stop rule. A delta that merely declares
    nothing changed does not pass.
    """
    array_shape(after)
    middle = predecessor_arrays(predecessor, before)
    chain = value.get('predecessor') if type(value) is dict else None
    need(type(chain) is dict and type(chain.get('delta')) is dict and set(chain['delta']) == set(ARRAYS),
         'successor lacks the chained delta')
    for name in ARRAYS:
        validate_array(middle[name], after[name], chain['delta'][name])
    require_stop_rule(chain['delta'])


def require_successor(raw, expected_sha, historical_approval, predecessor):
    """The generation helper cannot approve its own proposal; this pin is reviewed.

    `predecessor` is the value the PR6698 helper returned for its own fixture:
    this successor is chained after it and changes nothing but the enumerated scanner asset.
    """
    need(type(expected_sha) is str and re.fullmatch('[0-9a-f]{64}', expected_sha) is not None,
         'reviewed successor pin is not supplied')
    need(sha(raw) == expected_sha, 'reviewed successor bytes changed')
    value = decode(raw)
    need(value.get('kind') == 'pr6619_d128_reviewed_successor' and type(value.get('version')) is int
         and value['version'] == 1 and value.get('assignment') == ASSIGNMENT,
         'successor is not the exact issue 6619 review scope')
    need(value.get('historical_fixture_sha256') == HISTORICAL_SHA
         and value.get('historical_evidence_sha256') == EVIDENCE_SHA
         and value.get('historical_owner_decision_changed') is False,
         'successor changed historical approval')
    need(type(value.get('review_reference')) is str and bool(value['review_reference'].strip())
         and re.fullmatch('[0-9a-f]{64}', value.get('comparison_evidence_sha256', '')) is not None,
         'successor lacks explicit review/evidence identity')
    need(same(value.get('baseline'), historical_approval['baseline'])
         and same(value.get('exact_violations'), historical_approval['exact_violations']),
         'successor widened baseline or violation approval')
    need(value.get('frozen_baseline_unchanged') is True, 'current tool changed the frozen baseline')
    need(type(value.get('arrays')) is dict and set(value['arrays']) == set(ARRAYS), 'successor lacks complete arrays')
    for name in ARRAYS:
        ledger = value['arrays'][name]
        need(ledger.get('before_sha256') == historical_approval['arrays'][name]['before_sha256']
             and type(ledger.get('before_count')) is int
             and ledger['before_count'] == historical_approval['arrays'][name]['before_count'],
             'successor baseline array differs')
    full_sha(value['reference_candidate']['commit']); full_sha(value['tool_commit'])
    need(value['reference_candidate']['commit'] == value['tool_commit'], 'successor source/tool commits differ')
    identity = value['reference_candidate']
    need(set(identity) == set(historical_approval['reference_candidate'])
         and same(identity.get('physical_input_mask'), historical_approval['baseline']['physical_input_mask']),
         'successor source inventory scope differs')
    full_sha(identity['tree'])
    need(all(type(identity.get(key)) is str and re.fullmatch('[0-9a-f]{64}', identity[key])
             for key in ('committed_roster_sha256', 'physical_inputs_sha256')),
         'successor source inventory pins are incomplete')
    # Chained after the PR6698 successor: its scanner but for the one enumerated edit, and every
    # array starts from exactly what that successor approved.
    need(type(predecessor) is dict and predecessor.get('kind') == PREDECESSOR_KIND, 'predecessor is not the PR6698 successor')
    chain = value.get('predecessor')
    need(type(chain) is dict and set(chain) == {'successor_sha256', 'commit', 'identity', 'delta'}
         and chain['successor_sha256'] == PREDECESSOR_SHA, 'successor is not chained after the PR6698 successor')
    full_sha(chain['commit'])
    need(type(chain['identity']) is dict and chain['identity'].get('commit') == chain['commit'], 'predecessor identity differs')
    require_tool_assets(predecessor['tool_assets_sha256'], value.get('tool_assets_sha256'))
    need(same(value.get('scanner_edit'), SCANNER_EDIT), 'successor does not carry the enumerated scanner edit')
    require_stop_rule(chain['delta'])
    for name in ARRAYS:
        delta, ledger, before = chain['delta'][name], value['arrays'][name], predecessor['arrays'][name]
        need(delta['before_sha256'] == before['after_sha256'] and delta['before_count'] == before['after_count'],
             name + ': the delta does not start from the PR6698 successor arrays')
        need(delta['after_sha256'] == ledger['after_sha256'] and delta['after_count'] == ledger['after_count'],
             name + ': the delta does not end at this successor arrays')
    return value


def exporter(repo, output):
    path = ROOT / EXPORTER
    spec = importlib.util.spec_from_file_location('pr6619_d128_exporter', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.ROOT, module.SCRATCH = repo, output / 'exports'
    module.git = lambda *args: git(repo, *args)
    return module


def source_identity(repo, manifest):
    rows = [dict(path=path, mode=row['mode'], kind='blob', git_oid=row['git_blob'],
                 bytes=row['bytes'], sha256=row['sha256']) for path, row in sorted(manifest['files'].items())]
    return dict(commit=manifest['commit'], tree=manifest['commit_tree'],
        physical_input_mask=manifest['path_mask'],
        committed_roster_sha256=sha(git(repo, 'ls-tree', '-r', '-z', manifest['commit'])),
        physical_inputs_sha256=sha(encoded(rows)))


def assets(repo, commit):
    names = git(repo, 'ls-tree', '-r', '--name-only', commit, '--', SKILL).decode().splitlines()
    need(names and len(set(names)) == len(names), 'scanner assets missing or duplicated')
    return {name: sha(git(repo, 'show', commit + ':' + name)) for name in names}


def checked_plan(args):
    raw = (args.output / 'plan.json').read_bytes()
    need(type(args.plan_sha256) is str and sha(raw) == args.plan_sha256, 'explicit plan pin differs')
    plan = decode(raw)
    need(plan.get('kind') == 'pr6619_d128_successor_plan' and type(plan.get('version')) is int
         and plan['version'] == 1 and plan.get('assignment') == ASSIGNMENT, 'plan scope differs')
    need(plan['candidate_commit'] == args.candidate and plan['predecessor_commit'] == args.predecessor
         and plan['repository'] == str(args.repository), 'plan source differs')
    previous = predecessor_successor((ROOT / PREDECESSOR_FIXTURE).read_bytes(), approved_for_plan=None)
    need(set(plan['helper_assets_sha256']) == {SELF, EXPORTER, HISTORICAL_FIXTURE, PREDECESSOR_FIXTURE}, 'plan helper roster differs')
    for relative, digest in plan['helper_assets_sha256'].items():
        need(sha((ROOT / relative).read_bytes()) == digest
             and sha(git(args.repository, 'show', args.candidate + ':' + relative)) == digest,
             'helper differs from the immutable candidate: ' + relative)
    approved, frozen = historical((ROOT / HISTORICAL_FIXTURE).read_bytes(), args.frozen_evidence.read_bytes())
    need(same(plan['historical_approval'], approved), 'plan historical approval differs')
    need(same(plan['historical_evidence'], {'path': str(args.frozen_evidence), 'sha256': EVIDENCE_SHA}),
         'plan frozen evidence differs')
    inputs = exporter(args.repository, args.output)
    need(set(plan['sources']) == {'baseline', 'predecessor', 'candidate'}, 'plan source roster differs')
    for name, commit in (('baseline', BASELINE), ('predecessor', args.predecessor), ('candidate', args.candidate)):
        selected = plan['sources'][name]
        need(selected['identity']['commit'] == commit and selected['label'] == 'scanner-candidate-' + commit[:9],
             'plan source role differs')
        tree, manifest = inputs.checked_scanner_input(selected['label'], selected['identity']['commit'])
        need(selected['tree'] == str(tree), 'plan physical tree differs')
        need(same(source_identity(args.repository, manifest), selected['identity']), 'source inventory changed')
        need(sha((tree.parent / 'manifest.json').read_bytes()) == selected['manifest_sha256'], 'export manifest changed')
    need(same(assets(args.repository, args.candidate), plan['tool_assets_sha256']), 'current scanner changed')
    need(same(assets(args.repository, args.predecessor), plan['predecessor_tool_assets_sha256'])
         and same(plan['predecessor_tool_assets_sha256'], previous['tool_assets_sha256']),
         'the predecessor scanner is not the one the PR6698 successor approved')
    need(same(plan['tool_asset_delta'], require_tool_assets(plan['predecessor_tool_assets_sha256'], plan['tool_assets_sha256'])),
         'plan scanner asset delta differs')
    need(same(plan['scan_tools'], SCAN_TOOLS), 'plan scan tool roles differ')
    need(same(plan['edit_checks'], edit_checks(args.repository, args.predecessor, args.candidate)), 'plan edit checks differ')
    return plan, inputs, approved, frozen


# Which export's scanner scans which source: the predecessor's own (the PR6698-approved scanner), since
# the edited scanner refuses the predecessor tree; the candidate's for the baseline and the candidate.
SCAN_TOOLS = {'baseline': 'candidate', 'predecessor': 'predecessor', 'candidate': 'candidate'}


def tool_assets_for(plan, name):
    return plan['predecessor_tool_assets_sha256'] if SCAN_TOOLS[name] == 'predecessor' else plan['tool_assets_sha256']


def edit_checks(repo, predecessor, candidate):
    scanner_before = git(repo, 'show', predecessor + ':' + SCANNER)
    scanner_after = git(repo, 'show', candidate + ':' + SCANNER)
    observed = require_scanner_edit(scanner_before, scanner_after)
    need(same(observed, SCANNER_EDIT), 'the scanner edit is not the enumerated one')
    return dict(scanner=observed,
                module=require_module_edit(git(repo, 'show', predecessor + ':' + MODULE),
                                           git(repo, 'show', candidate + ':' + MODULE), scanner_after))


def prepare(args):
    need(not args.output.exists() and not args.output.is_symlink(), 'prepare requires a fresh output root')
    need(args.output == args.output.resolve() and not args.output.is_relative_to(args.repository),
         'output must be a physical external directory')
    need(git(args.repository, 'rev-parse', args.candidate + '^{commit}').decode().strip() == args.candidate,
         'candidate is not the explicit local commit')
    need(git(args.repository, 'rev-parse', args.predecessor + '^{commit}').decode().strip() == args.predecessor
         and args.predecessor not in (args.candidate, BASELINE)
         and git(args.repository, 'merge-base', args.predecessor, args.candidate).decode().strip() == args.predecessor,
         'predecessor must be a distinct ancestor of the candidate')
    helper_pins = {}
    for relative in (SELF, EXPORTER, HISTORICAL_FIXTURE, PREDECESSOR_FIXTURE):
        raw = (ROOT / relative).read_bytes()
        need(raw == git(args.repository, 'show', args.candidate + ':' + relative), 'commit helper before preparing')
        helper_pins[relative] = sha(raw)
    approved, frozen = historical((ROOT / HISTORICAL_FIXTURE).read_bytes(), args.frozen_evidence.read_bytes())
    previous = predecessor_successor((ROOT / PREDECESSOR_FIXTURE).read_bytes(), approved_for_plan=approved)
    need(same(assets(args.repository, REFERENCE), approved['tool_assets_sha256']), 'frozen tool Git bytes differ')
    for value in frozen.values():
        source = value['source']
        need(git(args.repository, 'rev-parse', source['commit'] + '^{tree}').decode().strip() == source['tree']
             and sha(git(args.repository, 'ls-tree', '-r', '-z', source['commit'])) == source['committed_roster_sha256'],
             'frozen Git source identity differs')
    predecessor_tools, candidate_tools = assets(args.repository, args.predecessor), assets(args.repository, args.candidate)
    need(same(predecessor_tools, previous['tool_assets_sha256']),
         'the predecessor scanner is not the one the PR6698 successor approved')
    tool_delta = require_tool_assets(predecessor_tools, candidate_tools)
    edits = edit_checks(args.repository, args.predecessor, args.candidate)
    args.output.mkdir()
    (args.output / 'exports').mkdir()
    inputs = exporter(args.repository, args.output)
    sources = {}
    for name, commit in (('baseline', BASELINE), ('predecessor', args.predecessor), ('candidate', args.candidate)):
        label = 'scanner-candidate-' + commit[:9]
        inputs.materialize(label, commit, inputs.BASE_SCAN_PATHS)
        tree, manifest = inputs.checked_scanner_input(label, commit)
        sources[name] = dict(label=label, tree=str(tree), identity=source_identity(args.repository, manifest),
            manifest_sha256=sha((tree.parent / 'manifest.json').read_bytes()))
    need(same(sources['baseline']['identity'], approved['baseline']), 'baseline export differs from historical source')
    plan = dict(kind='pr6619_d128_successor_plan', version=1, assignment=ASSIGNMENT,
        repository=str(args.repository), candidate_commit=args.candidate,
        predecessor_commit=args.predecessor, predecessor_successor_sha256=PREDECESSOR_SHA, sources=sources,
        helper_assets_sha256=helper_pins, historical_approval=approved,
        historical_evidence={'path': str(args.frozen_evidence), 'sha256': EVIDENCE_SHA},
        tool_assets_sha256=candidate_tools, predecessor_tool_assets_sha256=predecessor_tools,
        tool_asset_delta=tool_delta, edit_checks=edits, scan_tools=SCAN_TOOLS,
        scope=('Three new scans (the baseline and the candidate with the candidate scanner, the predecessor with its '
               'own PR6698-approved scanner) plus exact retained frozen evidence and the unchanged PR6698 successor; '
               'no approval or native acceptance.'))
    print(json.dumps(save(args.output / 'plan.json', plan), sort_keys=True))


def load_scan(args, name, plan):
    directory = args.output / name
    run = decode((directory / 'run.json').read_bytes())
    need(type(run.get('returncode')) is int and run['returncode'] in (0, 1)
         and run.get('derivation_complete') is True and run.get('source_unchanged') is True,
         'scan is incomplete or failed')
    need(run.get('plan_sha256') == args.plan_sha256 and run.get('source') == name
         and run.get('tool_source') == SCAN_TOOLS[name]
         and same(run.get('source_identity'), plan['sources'][name]['identity'])
         and same(run.get('tool_assets_sha256'), tool_assets_for(plan, name)), 'scan source/tool binding differs')
    raw = (directory / 'scan.json').read_bytes()
    need(sha(raw) == run['scan_sha256'], 'complete scanner report changed')
    document = decode(raw)
    need(document.get('self_test', {}).get('passed') is True, 'scanner self-test did not pass')
    arrays = {key: document[key] for key in ARRAYS}
    array_shape(arrays)
    need(same(arrays, run['arrays']), 'persisted full arrays differ')
    return run


def scan(args):
    plan, inputs, _, _ = checked_plan(args)
    name = args.scan
    if name in ('predecessor', 'candidate'):
        load_scan(args, 'baseline', plan)
    if name == 'candidate':
        load_scan(args, 'predecessor', plan)
    selected = plan['sources'][name]
    tree, _ = inputs.checked_scanner_input(selected['label'], selected['identity']['commit'])
    tool_tree = Path(plan['sources'][SCAN_TOOLS[name]]['tree'])
    expected_tools = tool_assets_for(plan, name)
    need({relative: sha((tool_tree / relative).read_bytes()) for relative in expected_tools} == expected_tools,
         'the exported scanner differs from its pinned assets')
    tool = tool_tree / SKILL / 'scan.py'
    directory = args.output / name
    directory.mkdir()
    command = [sys.executable, '-P', '-B', str(tool), '--root', str(tree),
        '--report', str(directory / 'scan.md'), '--json', str(directory / 'scan.json'),
        '--tokens', str(tool.with_name('tokens.yaml')), '--exceptions', str(tool.with_name('exceptions.yaml')), '--full-json']
    environment = dict(ENV, PYTHONDONTWRITEBYTECODE='1', PYTHONNOUSERSITE='1',
                       PIP_NO_INDEX='1', UV_OFFLINE='1')
    for key in ('HOME', 'TMPDIR', 'VIRTUAL_ENV'):
        if key in os.environ: environment[key] = os.environ[key]
    started = time.monotonic()
    record = dict(source=name, plan_sha256=args.plan_sha256, command=command, tool_source=SCAN_TOOLS[name],
        source_identity=selected['identity'], tool_assets_sha256=expected_tools,
        returncode=None, derivation_complete=False, source_unchanged=False,
        interpreter={'executable': sys.executable, 'version': sys.version})
    error = None
    stdout, stderr = b'', b''
    try:
        result = subprocess.run(command, cwd=tree, env=environment, capture_output=True, timeout=600)
        stdout, stderr = result.stdout, result.stderr
        record['returncode'] = result.returncode
        if type(result.returncode) is int and result.returncode in (0, 1):
            raw = (directory / 'scan.json').read_bytes()
            document = decode(raw)
            arrays = {key: document[key] for key in ARRAYS}
            array_shape(arrays)
            need(document.get('self_test', {}).get('passed') is True, 'scanner self-test failed')
            record.update(arrays=arrays, scan_sha256=sha(raw), derivation_complete=True)
    except BaseException as caught:
        error = caught
        if isinstance(caught, subprocess.TimeoutExpired):
            stdout, stderr = caught.stdout or b'', caught.stderr or b''
        record['failure'] = type(caught).__name__ + ': ' + str(caught)
    try:
        checked_plan(args)
        record['source_unchanged'] = True
    except BaseException as caught:
        record['source_check_failure'] = type(caught).__name__ + ': ' + str(caught)
        if error is None: error = caught
    record.update(seconds=time.monotonic() - started, stdout_sha256=sha(stdout), stderr_sha256=sha(stderr))
    (directory / 'stdout.txt').write_bytes(stdout)
    (directory / 'stderr.txt').write_bytes(stderr)
    receipt = save(directory / 'run.json', record)
    if error is not None: raise error
    need(record['derivation_complete'], 'scanner did not produce complete arrays')
    print(json.dumps(dict(receipt, counts={key: len(rows) for key, rows in record['arrays'].items()}), sort_keys=True))


def compare_runs(args):
    plan, _, approved, frozen = checked_plan(args)
    previous = predecessor_successor((ROOT / PREDECESSOR_FIXTURE).read_bytes(), approved_for_plan=approved)
    before, after = load_scan(args, 'baseline', plan), load_scan(args, 'candidate', plan)
    middle = load_scan(args, 'predecessor', plan)
    legs = [compare(label, left, right) for label, left, right in (
        ('current_tool_baseline_to_current_candidate', before['arrays'], after['arrays']),
        ('frozen_tool_baseline_to_current_tool_baseline', frozen['baseline']['arrays'], before['arrays']),
        ('frozen_reference_to_current_candidate', frozen['reference_candidate']['arrays'], after['arrays']))]
    legs.append({'label': DELTA_LABEL, 'arrays': {name: align_array(middle['arrays'][name], after['arrays'][name])
                                                 for name in ARRAYS}, 'exact_arrays_equal': None})
    affected = {'predecessor': affected_rows(middle['arrays']), 'candidate': affected_rows(after['arrays'])}
    report = dict(kind='pr6619_d128_successor_comparison', version=1,
        status='complete_diagnostic_pending_review', assignment=ASSIGNMENT,
        plan_sha256=args.plan_sha256, historical_fixture_sha256=HISTORICAL_SHA,
        predecessor_successor_sha256=PREDECESSOR_SHA, predecessor_commit=args.predecessor,
        source_manifests=plan['sources'], helper_assets_sha256=plan['helper_assets_sha256'],
        historical_evidence_sha256=EVIDENCE_SHA, historical_owner_decision_changed=False,
        frozen_inputs=frozen, new_runs={'baseline': before, 'predecessor': middle, 'candidate': after},
        comparisons=legs, fresh_scan_count=3, frozen_runs_reexecuted=False, scan_tools=SCAN_TOOLS,
        tool_asset_delta=[dict(path=path, before_sha256=previous['tool_assets_sha256'].get(path),
                             after_sha256=plan['tool_assets_sha256'].get(path))
            for path in sorted(set(previous['tool_assets_sha256']) | set(plan['tool_assets_sha256']))
            if previous['tool_assets_sha256'].get(path) != plan['tool_assets_sha256'].get(path)],
        edit_checks=plan['edit_checks'], affected_rows=affected, expected_affected_rows=AFFECTED_ROWS,
        interpretation=('All ordered objects and duplicate occurrences retained. New differences require explicit '
                        'issue 6619 review; neither the historical approval nor an earlier successor is rewritten.'))
    receipt = save(args.output / 'comparison.json', report)
    need(legs[1]['exact_arrays_equal'], 'current scanner changed the historical baseline; no proposal emitted')
    need(report['tool_asset_delta'] == require_tool_assets(previous['tool_assets_sha256'], plan['tool_assets_sha256']),
         'scanner assets differ from the PR6698 successor beyond the enumerated edit; no proposal emitted')
    need(same(before['arrays']['violations'], approved['exact_violations'])
         and same(after['arrays']['violations'], approved['exact_violations']),
         'unreviewed violation objects; no proposal emitted')
    # The predecessor commit, scanned with its own approved scanner, must carry exactly the arrays the
    # PR6698 successor approved.
    for name in ARRAYS:
        need(sha(encoded(middle['arrays'][name])) == previous['arrays'][name]['after_sha256']
             and len(middle['arrays'][name]) == previous['arrays'][name]['after_count'],
             name + ': the predecessor commit does not carry the PR6698 successor arrays; no proposal emitted')
    # The gate rebuilds those arrays from the baseline scan and the PR6698 ledger;
    # the rebuilt objects must be the scanned ones.
    need(same(predecessor_arrays(previous, before['arrays']), middle['arrays']),
         'the PR6698 successor arrays rebuilt from the baseline differ from the predecessor scan; no proposal emitted')
    require_unaffected(middle['arrays'], 'predecessor')
    require_unaffected(after['arrays'], 'candidate')
    delta = {name: {key: value for key, value in ledger.items()
                    if key not in ('positional_differences', 'exact_arrays_equal')}
             for name, ledger in legs[3]['arrays'].items()}
    require_stop_rule(delta)
    require_delta_on_arrays(dict(predecessor=dict(delta=delta)), previous, before['arrays'], after['arrays'])
    proposal = dict(kind='pr6619_d128_successor_proposal', version=1, assignment=ASSIGNMENT,
        review_reference=None, comparison_evidence_sha256=receipt['sha256'],
        historical_fixture_sha256=HISTORICAL_SHA, historical_evidence_sha256=EVIDENCE_SHA,
        historical_owner_decision_changed=False, frozen_baseline_unchanged=True,
        baseline=approved['baseline'], reference_candidate=plan['sources']['candidate']['identity'],
        tool_commit=args.candidate, tool_assets_sha256=plan['tool_assets_sha256'], scanner_edit=dict(SCANNER_EDIT),
        predecessor=dict(successor_sha256=PREDECESSOR_SHA, commit=args.predecessor,
                         identity=plan['sources']['predecessor']['identity'], delta=delta),
        arrays={name: {key: value for key, value in ledger.items()
                      if key not in ('positional_differences', 'exact_arrays_equal')}
                for name, ledger in legs[0]['arrays'].items()}, exact_violations=approved['exact_violations'])
    summary = {name: dict(relocations=len(delta[name]['relocations']), changed_fields=len(delta[name]['changed_fields']),
                          exact_matches=len(delta[name]['exact_matches']), removed=len(delta[name]['removed']),
                          added=len(delta[name]['added'])) for name in ARRAYS}
    print(json.dumps({'comparison': receipt, 'proposal': save(args.output / 'successor-proposal.json', proposal),
                      'delta_from_predecessor': summary, 'tool_asset_delta': report['tool_asset_delta'],
                      'approved': False}, sort_keys=True))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repository', type=Path, default=ROOT)
    parser.add_argument('--candidate', required=True)
    parser.add_argument('--predecessor', required=True,
                        help='the main commit the candidate is based on; its arrays must be the PR6698 successor\'s approved ones')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--frozen-evidence', type=Path, default=FROZEN)
    parser.add_argument('--plan-sha256')
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--prepare', action='store_true')
    mode.add_argument('--scan', choices=('baseline', 'predecessor', 'candidate'))
    mode.add_argument('--compare', action='store_true')
    args = parser.parse_args()
    args.repository, args.output = args.repository.absolute(), args.output.absolute()
    full_sha(args.candidate); full_sha(args.predecessor)
    need(args.repository == args.repository.resolve(), 'repository is an alias')
    if args.prepare: prepare(args)
    elif args.scan: scan(args)
    else: compare_runs(args)


if __name__ == '__main__':
    main()
