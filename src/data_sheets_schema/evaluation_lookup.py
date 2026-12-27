"""Which saved rubric evaluations scored one record (#7205, #6494).

An evaluation is matched on what it says it scored, never on its file name: names are
shortened, one project's name can begin with another's, and instruments and repeat scorings
keep their files in directories of their own. Only `*_evaluation.json` files are read; score
summaries of many records are not.
"""
from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path

from data_sheets_schema import corpus

#: Where evaluations are saved, searched at every depth, under the corpus root.
EVALUATION_ROOTS = (Path("data/evaluation_llm"), Path("data/evaluation_repeats"))


def evaluations_of_record(files: Mapping[Path, str], *, project: str, label: str) -> tuple[list[str], list[str]]:
    """(the evaluations of these files of one record, the evaluation files that could not be read).

    `files` gives each file of the record with the method directory it lies under. The file an
    evaluation names as scored (`d4d_file`) decides; where that is not on disk, its project,
    method and label do, all three. A file that is not a JSON object is returned apart:
    whether it scored the record is unknown, which is not a no.
    """
    root = corpus.root()
    wanted, methods = {path.resolve() for path in files}, set(files.values())
    found, unreadable = [], []
    for path in sorted(p for r in EVALUATION_ROOTS for p in corpus.anchored(r).rglob("*_evaluation.json")):
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
            scored = (root / doc["d4d_file"]).resolve() if doc.get("d4d_file") else None
            on_disk = scored is not None and scored.is_file()
            match = scored in wanted if on_disk else (
                doc.get("project") == project and doc.get("label") == label and doc.get("method") in methods)
        except (OSError, ValueError, TypeError, AttributeError, RecursionError):
            unreadable.append(str(path))
            continue
        if match:
            found.append(str(path))
    return found, unreadable
