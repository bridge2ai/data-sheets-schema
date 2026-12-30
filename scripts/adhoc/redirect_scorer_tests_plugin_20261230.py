"""pytest plugin: run the root-scope and session-reader tests of the Codex scorer against another copy of the scorer.
Purpose: test score_semantic_rubric_codex_20261230.py (GPT-6.3 Astra, xhigh) with the tests written for
  score_semantic_rubric_codex_20261125.py, without copying them. It redirects the path the tests load, gives them the
  new instrument id and lets the stand-in for Codex report the new model and effort; nothing else changes. Inputs: SCORER_UNDER_TEST (path). Outputs: none.
Use: SCORER_UNDER_TEST=scripts/adhoc/score_semantic_rubric_codex_20261230.py pytest -p redirect_scorer_tests_plugin_20261230 ...
Date: 2026-12-30."""
import functools
import importlib.util
import os
from pathlib import Path

_real = importlib.util.spec_from_file_location
TARGET = Path(os.environ["SCORER_UNDER_TEST"]).resolve()
LOADED = []


def _redirect(name, location=None, *args, **kwargs):
    if location is not None and Path(location).name == "score_semantic_rubric_codex_20261125.py":
        LOADED.append(name)
        location = TARGET
    return _real(name, location, *args, **kwargs)


importlib.util.spec_from_file_location = _redirect


def _scenario(original, scorer, directory, rubric="rubric10", context=None, **changes):
    for prefix in ("", "child_"):
        changes.setdefault(prefix + "model", scorer.MODEL)
        changes.setdefault(prefix + "effort", scorer.EFFORT)
    result = original(directory, rubric, context=context, **changes)
    codex = directory / "tools/codex"
    fixed = '"model": "gpt-6-astra", "reasoning_effort": "ultra"'
    text = codex.read_text()
    assert text.count(fixed) == 1, "the stand-in's fixed child settings moved"
    codex.write_text(text.replace(fixed, f'"model": "{scorer.MODEL}", "reasoning_effort": "{scorer.EFFORT}"'))
    return result


def pytest_collection_modifyitems(items):
    for module in {item.module for item in items}:
        if hasattr(module, "INSTRUMENT") and hasattr(module, "scorer"):
            module.INSTRUMENT = module.scorer.ROOT_INSTRUMENT
            # The stand-in for Codex reports gpt-6-astra at ultra unless told otherwise.
            module.scenario = functools.partial(_scenario, module.scenario, module.scorer)


def pytest_terminal_summary(terminalreporter):
    terminalreporter.write_line(f"redirected loads: {LOADED} -> {TARGET.name}")
