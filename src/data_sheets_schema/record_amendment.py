"""One literal edit of a saved record, made in its raw text and proven by its parse (#903, #7205).

A record is the model's own YAML and no dumper round-trips it, so the edit is made in the text.
The text to replace, and its replacement, are given as a reader sees the value: the file may wrap
it over lines and, inside quotation marks, write a character in two.
"""
from __future__ import annotations

import re
from collections import Counter
from typing import Any

import yaml

from data_sheets_schema.receipts import _resolve_value, populated_leaves

#: How a file writes text in a plain or block, a single-quoted and a double-quoted scalar.
_SPELLINGS = (lambda t: t, lambda t: t.replace("'", "''"), lambda t: t.replace("\\", "\\\\").replace('"', '\\"'))


class AmendmentRefused(ValueError):
    """The edit cannot be made, or cannot be proven to be the one asked for."""


class TextNotThere(AmendmentRefused):
    """The value does not hold the text to replace; `elsewhere` names the values that do."""

    def __init__(self, path: str, elsewhere: list[str]):
        super().__init__(f"the value at {path} does not hold the text to replace"
                         + (f"; it stands at {', '.join(elsewhere)}" if elsewhere else ""))
        self.elsewhere = elsewhere


def _flat(value: Any) -> str:
    return " ".join(str(value).split())


def _members(value: Any) -> list[Any]:
    return value if isinstance(value, list) else [value]


def _kind(value: Any) -> type:
    """The value's type; whole and decimal numbers are one kind."""
    return float if type(value) is int else type(value)


def _parsed(text: str) -> Any:
    try:
        return yaml.safe_load(text)
    except (yaml.YAMLError, ValueError) as exc:             # ValueError: a date that does not exist
        raise AmendmentRefused(f"the record does not parse as YAML: {exc}") from exc


def _count(value: Any, text: str) -> int:
    """How often the value holds the text: in its entries, else, for a list, in its printed form."""
    return (sum(_flat(v).count(text) for v in _members(value))
            or (_flat(value).count(text) if isinstance(value, list) else 0))


def _is_the_edit(before: Any, after: Any, old: str, new: str) -> bool:
    """`after` is `before` with the replacement applied, and no type is changed.

    A list is read entry by entry, since its printed form changes its quotation marks with the
    text inside. An edit of the printed form itself can drop entries (`, 'x'` to nothing), which
    `removals` reads back from the log (#3835).
    """
    if _kind(before) is not _kind(after):
        return False
    b, a = _members(before), _members(after)
    kinds, now = [_kind(v) for v in b], [_kind(v) for v in a]
    if kinds == now and [_flat(v).replace(old, new) for v in b] == [_flat(v) for v in a]:
        return True
    # Entries may go or come, but one type gaining an entry as another loses one is a change of type.
    had, has = Counter(kinds), Counter(now)
    return (isinstance(before, list) and set(has) <= set(had) and (has <= had or had <= has)
            and _flat(before).count(old) == 1 and _flat(before).replace(old, new) == _flat(after))


def refuse_unless_same_value(text: str, path: str, other: str, old: str) -> bool:
    """Refuse an edit at `path` that the record `other` cannot follow there; say whether its value differs.

    A core list can be shorter than the full one or in another order, and core keeps some values in
    other slots. The edit would then leave the old value standing in `other`, or change another
    entry of it. So `other` must hold the same value at `path`, for a plain list the same member, and
    every list entry on the way there must be the same entry: what both hold is equal, class names
    apart. Only a text outside any list is one value in both also where `other` words it differently.
    """
    old, full, core = _flat(old), _parsed(text), _parsed(other)
    value, there = _resolve_value(full, path)[1], dict(populated_leaves(core))
    entry = next((_flat(v) for v in _members(value) if old in _flat(v)), None)     # the member that holds the text
    wanted = _flat(value) if entry is None else entry
    places = [p for p, v in there.items() if wanted in map(_flat, (v, *_members(v)))]
    if places and path not in places:
        raise AmendmentRefused(f"the value that the full record has at {path} stands at {', '.join(places)} here; "
                               "an amendment names one path for both records")
    if not _count(there.get(path, ""), old):
        return False                                        # nothing here to edit
    if not places and ("[" in path or not isinstance(value, str) or not isinstance(there[path], str)):
        raise AmendmentRefused(f"there is another value at {path} here than in the full record, and it holds the text too")
    for end in (m.end() for m in re.finditer(r"\]", path)):
        ours, theirs = (dict(populated_leaves(_resolve_value(doc, path[:end])[1])) for doc in (full, core))
        apart = [k for k in ours if k in theirs and _flat(ours[k]) != _flat(theirs[k])
                 and k != path[end:].lstrip(".") and not k.endswith(("conforms_to_class", "conforms_to_schema"))]
        if apart:
            raise AmendmentRefused(f"{path[:end]} here may be another entry than in the full record; "
                                   f"not the same in both: {', '.join(apart)}")
    return _flat(there[path]) != _flat(value)


def amend_text(text: str, path: str, old: str, new: str) -> tuple[str, list[str]]:
    """(the record's text with `old` replaced by `new` in the value at `path`, the other values
    that hold `old` and keep it).

    The value must hold `old` once. Of the places where the file writes it, the one is taken whose
    edit changes that value alone, by exactly this replacement, and keeps its type and its
    members' types. Raises AmendmentRefused when there is none.
    """
    flat_old, flat_new = _flat(old), _flat(new)
    before = _parsed(text)
    leaves = dict(populated_leaves(before))
    elsewhere = [p for p, v in leaves.items() if p != path and _count(v, flat_old)]
    found, value = _resolve_value(before, path)
    count = _count(value, flat_old) if found else 0
    if not count:
        raise TextNotThere(path, elsewhere)
    if count > 1:
        raise AmendmentRefused(f"the text to replace occurs {count} times in the value at {path}; "
                               "an amendment names one place")
    why, rank = "the file does not write the text in a form this command can match", 0
    for raw_old, raw_new in dict.fromkeys((spell(old), spell(new)) for spell in _SPELLINGS):
        for hit in re.finditer(r"\s+".join(map(re.escape, raw_old.split())), text):
            amended = text[:hit.start()] + raw_new + text[hit.end():]
            try:
                after = _parsed(amended)
            except AmendmentRefused:
                if rank < 1:
                    why, rank = "with the new text the file does not parse as YAML", 1
                continue
            now = dict(populated_leaves(after))
            changed = {p for p in {*leaves, *now} if leaves.get(p) != now.get(p)}
            if changed == {path} and _is_the_edit(value, _resolve_value(after, path)[1], flat_old, flat_new):
                return amended, elsewhere
            # Of the reasons, the one about the named value is told, not one about the same text elsewhere.
            level = 3 if changed == {path} else 2 if path in changed else 1
            if level > rank:
                rank, why = level, (
                    "it would change the type of the value, or more of it than the replacement" if level == 3 else
                    f"the edit changes {sorted(changed) or 'nothing'}, not exactly {path!r}; "
                    "the replacement crosses a value boundary or names the wrong path")
    raise AmendmentRefused(f"the edit at {path} is refused: {why}")
