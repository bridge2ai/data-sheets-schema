"""One literal edit of a saved record, made in its raw text and proven by its parse (#903, #7205).

A record is the model's own YAML and no dumper round-trips it, so the edit is made in the text.
The text to replace, and its replacement, are given as a reader sees the value: the file may wrap
it over lines and, inside quotation marks, write a character in two.
"""
from __future__ import annotations

import re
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
    if type(before) is not type(after):
        return False
    b, a = _members(before), _members(after)
    if [type(v) for v in b] == [type(v) for v in a] and [_flat(v).replace(old, new) for v in b] == [_flat(v) for v in a]:
        return True
    return (isinstance(before, list) and {type(v) for v in a} <= {type(v) for v in b}
            and _flat(before).count(old) == 1 and _flat(before).replace(old, new) == _flat(after))


def amend_text(text: str, path: str, old: str, new: str) -> tuple[str, list[str]]:
    """(the record's text with `old` replaced by `new` in the value at `path`, the other values
    that hold `old` and keep it).

    The value must hold `old` once. Of the places where the file writes it, the one is taken whose
    edit changes that value alone, by exactly this replacement, and keeps its type and its
    members' types. Raises AmendmentRefused when there is none.
    """
    flat_old, flat_new = _flat(old), _flat(new)
    try:
        before = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise AmendmentRefused(f"the record does not parse as YAML: {exc}") from exc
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
                after = yaml.safe_load(amended)
            except yaml.YAMLError:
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
