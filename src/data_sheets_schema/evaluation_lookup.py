"""Which saved rubric evaluations scored one record (#7205, #6494).

An evaluation is matched on what it says it scored, never on its file name: names are
shortened, one project's name can begin with another's, and instruments and repeat scorings
keep their files in directories of their own.
"""
from __future__ import annotations

import json
from pathlib import Path

#: Where evaluations are saved, searched at every depth, under the working directory.
EVALUATION_ROOTS = (Path("data/evaluation_llm"), Path("data/evaluation_repeats"))


def evaluations_of_record(full: Path, core: Path, *, project: str, method: str, label: str,
                          roots: tuple[Path, ...] = EVALUATION_ROOTS) -> tuple[list[str], list[str]]:
    """(the evaluations of this full or core record, the files that could not be read).

    An evaluation is the record's when its `d4d_file` is one of the two files, or when its
    project, method and label are all the record's. A file that is not a JSON object is
    returned apart: whether it scored the record is unknown, which is not a no.
    """
    files = {full.resolve(), core.resolve()}
    found, unreadable = [], []
    for path in sorted(p for root in roots for p in root.rglob("*_evaluation.json")):
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            doc = None
        if not isinstance(doc, dict):
            unreadable.append(str(path))
            continue
        scored = doc.get("d4d_file")
        if (isinstance(scored, str) and scored and Path(scored).resolve() in files) or (
                doc.get("project") == project and doc.get("label") == label
                and doc.get("method") in (method, f"{method}_core")):
            found.append(str(path))
    return found, unreadable
