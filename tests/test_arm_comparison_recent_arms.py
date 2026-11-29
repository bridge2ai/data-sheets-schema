"""The two descriptive arms added to the arm comparison on 2026-11-26.

They are registered like any other arm, a fifth project that only they cover is
reported in its own section and never pooled, and what differs between them is
read from the records.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "arm_comparison.py"
NOTE = ROOT / "notes" / "arm_comparison.md"


def _module():
    spec = importlib.util.spec_from_file_location("arm_comparison", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_the_recent_arms_are_registered_and_the_project_list_is_unchanged():
    m = _module()
    keys = [key for key, *_ in m.ARMS]
    assert set(m.RECENT_ARMS) <= set(keys)
    assert len(m.PROJECTS) == 4
    assert not set(m.RECENT_ONLY_PROJECTS) & set(m.PROJECTS)
    for first, second in m.RECENT_PAIRS:
        assert first in keys and second in keys


def test_the_section_is_empty_without_a_collected_replicate_and_reads_nothing(monkeypatch):
    m = _module()
    from data_sheets_schema import runs

    monkeypatch.setattr(m, "run_metrics", lambda *a, **k: pytest.fail("the corpus was read for fixture data"))
    monkeypatch.setattr(runs, "arm_facts", lambda *a, **k: pytest.fail("the records were read for fixture data"))
    empty = {key: {project: [] for project in m.PROJECTS} for key, *_ in m.ARMS}

    assert m.recent_arms_section(empty) == []


def test_the_section_is_empty_when_the_arms_are_not_registered(monkeypatch):
    """Data under the recent arms' keys, but the arms not registered: the
    registration guard, not the no-data guard, must return nothing."""
    m = _module()
    from data_sheets_schema import runs

    monkeypatch.setattr(m, "ARMS", (("fixture", "fixture", "fixture", "offline", "reps"),))
    monkeypatch.setattr(m, "run_metrics", lambda *a, **k: pytest.fail("the corpus was read for fixture data"))
    monkeypatch.setattr(runs, "arm_facts", lambda *a, **k: pytest.fail("the records were read for fixture data"))
    data = {key: {project: [{"pair": 0, "rec": {"run": {"method": key}}}] for project in m.PROJECTS}
            for key in ("fixture", *m.RECENT_ARMS)}

    assert m.recent_arms_section(data) == []


def test_the_section_states_differences_from_the_records_and_reports_the_extra_project(monkeypatch):
    m = _module()
    from data_sheets_schema import runs

    prefixes = {key: prefix for key, _d, prefix, *_ in m.ARMS}
    recent = [prefixes[key] for key in m.RECENT_ARMS]

    def facts(prefix, method=None, concat_dir=None):
        # the second recent arm alone records a reviewer; no arm disagrees on it
        return {"prefix": prefix, "values": {"reviewer": ["judge-x"] if prefix == recent[1] else ["None"]}}

    def confounds(a, b):
        if {a["prefix"], b["prefix"]} == {dict((k, p) for k, _d, p, *_ in m.ARMS)[key] for key in m.RECENT_ARMS}:
            return [{"field": "model", a["prefix"]: "model-a", b["prefix"]: "model-b"}]
        return []

    monkeypatch.setattr(runs, "arm_facts", facts)
    monkeypatch.setattr(runs, "arm_confounds", confounds)
    seen = []

    def metrics(label, project):
        seen.append((label, project))
        return {"pair": 1, "receiptable": 10, "withreceipt": 9, "snippets": 4, "wrongchunk": 0}

    monkeypatch.setattr(m, "run_metrics", metrics)
    monkeypatch.setattr(m, "RECENT_LAUNCH_DIRS", {})          # no launch record is read for fixture data
    data = {key: {project: [] for project in m.PROJECTS} for key, *_ in m.ARMS}
    first, second = m.RECENT_ARMS
    one, two = m.PROJECTS[0], m.PROJECTS[1]
    data[first][one] = [{"pair": 0, "rec": {"inputs": {"bundle_md5": "a" * 32},
                                              "report_claims": {"instrument": "v7 (#1): the history follows"},
                                              "form": {"british_instrument": "v4 (#3)", "count": 2,
                                                       "prefix_instrument": "v3 (#4): one wording",
                                                       "instrument_note": "recomputed under v3, then under v4"},
                                              "run": {"method": "method-a"}}}]
    data[second][one] = [{"pair": 0, "rec": {"inputs": {"bundle_md5": "b" * 32},
                                               "report_claims": {"instrument": "v8 (#2): then v7 (#1)"},
                                               "form": {"british_instrument": "v4 (#3)",
                                                        "prefix_instrument": "v3 (#4): another wording"},
                                               "receipts": {"origin": {"instrument": "origin v6 (#5, #6)"},
                                                            "instruments_listed": ["never entered"]},
                                               "prompts": {"request": {"spec": {"render_version": 7}}},
                                               "run": {"method": "method-b"},
                                               "model": {"reasoning_effort": "high"}}}]
    data[first][two] = [{"pair": 0, "rec": {"inputs": {"bundle_md5": "c" * 32}}}]
    data[second][two] = [{"pair": 0, "rec": {"inputs": {"bundle_md5": "c" * 32}}}]

    text = "\n".join(m.recent_arms_section(data))
    stated, _, one_sided = text.partition("Recorded by one arm of a pair only")

    assert "| model | model-a | model-b |" in text
    assert f"| input bundle, {one} (md5) | aaaaaaaa | bbbbbbbb |" in stated     # the bundles the records pinned
    assert f"input bundle, {two}" not in text                                   # the same bundle is no row
    assert "| `report_claims.instrument` | v7 | v8 |" in stated                 # the version, not its history
    assert "| method | method-a | method-b |" in stated
    # one version over two texts is still a stated difference, and says which kind
    assert "| `form.prefix_instrument` | v3 | v3 (the same version; the text after it differs) |" in stated
    displays = {key: display for key, display, *_ in m.ARMS}
    between = [line for line in text.splitlines() if line.startswith(f"| {displays[first]} / {displays[second]} |")]
    assert not any("british_instrument" in line for line in between)            # the same on both sides: no row
    assert "| reviewer | not recorded | judge-x |" in one_sided                 # an absence is not a difference
    assert "| reasoning effort | not recorded | high |" in one_sided
    # an instrument field is found wherever the mappings carry it, not listed by hand
    assert "| `receipts.origin.instrument` | not recorded | origin v6 |" in one_sided
    assert "| render specification version | not recorded | 7 |" in one_sided
    assert "are read from `prompts.request.spec`" in one_sided
    assert "instruments_listed" not in text and "count" not in text             # a list is not entered; a count is no instrument
    assert "instrument_note" not in text and "recomputed under" not in text     # a recompute history is no instrument
    assert "reviewer" not in stated and "reasoning effort |" not in stated
    assert "launch record" not in text
    assert "no recorded procedure field differs" in text          # the pairs the stub says are alike
    assert {project for _label, project in seen} == set(m.RECENT_ONLY_PROJECTS)
    assert len(seen) == 3 * len(m.RECENT_ARMS) * len(m.RECENT_ONLY_PROJECTS)
    assert f"### {m.RECENT_ONLY_PROJECTS[0]}, the two v9 arms only" in text
    assert "27/30 = 90.0%" in text                                  # pooled over three replicates, not a mean of rates


def test_the_launch_lines_are_read_from_the_launch_records_and_never_print_the_account(tmp_path, monkeypatch):
    m = _module()
    arms = {key: (display, prefix) for key, display, prefix, *_ in m.ARMS}
    first, second = m.RECENT_ARMS
    monkeypatch.setattr(m, "RECENT_LAUNCH_DIRS", {first: "one", second: "two"})
    address = "someone" + "\x40" + "example.org"
    for directory, key, body in (
            ("one", first, "claude code: 9.9.1 (Claude Code)\naccount: someone\ndelivery: one prompt (claude -p)\n"
                           "environment: HOME=/Users/someone/elsewhere, nothing else\n"
                           'advisor tool: off, as "/home/someone/.config" says\n'),
            ("two", second, "claude code: 9.9.2 (Claude Code) (/opt/tool/bin/claude)\naccount: someone-else\n"
                            "settings: project only (--setting-sources project): nothing else\n"
                            f"auto-memory: kept by {address}\n"
                            "launched by: bash scripts/adhoc/run_fixture.sh 2026-01-01 model-x high 1\n")):
        (tmp_path / directory).mkdir()
        (tmp_path / directory / f"P_{arms[key][1]}_rep1.launch.txt").write_text(body, encoding="utf-8")

    text = "\n".join(m.recent_launch_lines(arms, root=tmp_path))

    assert "| Claude Code version | 9.9.1 | 9.9.2 |" in text         # the number, not the path beside it
    assert "| settings sources | not stated | project only |" in text
    assert "| delivery | one prompt | not stated |" in text
    assert "| launcher | not stated | scripts/adhoc/run_fixture.sh |" in text   # the script, not its arguments
    # a value outside the parentheses that names a home directory or carries an address is withheld
    assert "| environment | withheld (names a home directory or an address) | not stated |" in text
    assert "| advisor tool | withheld (names a home directory or an address) | not stated |" in text  # quoted
    assert "| auto-memory | not stated | withheld (names a home directory or an address) |" in text
    assert "someone" not in text and "/opt/tool" not in text and "account" not in text
    assert "/Users/" not in text and "\x40" not in text and "model-x" not in text
    assert m.recent_launch_lines(arms, root=tmp_path / "absent") == []


def test_the_figures_are_drawn_for_every_registered_arm(tmp_path, monkeypatch):
    """The default invocation writes figures; an arm added without a colour made it raise."""
    pytest.importorskip("matplotlib")
    m = _module()
    metric = next(iter(m.METRICS))
    monkeypatch.setattr(m, "METRICS", {metric: m.METRICS[metric]})
    monkeypatch.setattr(m, "ROOT", tmp_path)
    monkeypatch.setattr(m, "OUT_FIG", tmp_path / "figures")
    data = {key: {project: [{metric: 1}, {metric: 3}] for project in m.PROJECTS} for key, *_ in m.ARMS}
    scores = {"rubric10": {key: {project: [{"total": 10, "max": 50}] for project in m.PROJECTS}
                           for key, *_ in m.ARMS}}

    m.write_figures(data, scores)

    assert (tmp_path / "figures" / f"arm_comparison_{metric}.png").stat().st_size > 0
    assert (tmp_path / "figures" / "arm_comparison_rubric10.png").stat().st_size > 0


def test_the_figures_are_drawn_for_an_arm_registered_without_a_colour(tmp_path, monkeypatch):
    """An arm added to ARMS and to nothing else is drawn in the fallback colour, not refused."""
    pytest.importorskip("matplotlib")
    m = _module()
    metric = next(iter(m.METRICS))
    monkeypatch.setattr(m, "METRICS", {metric: m.METRICS[metric]})
    monkeypatch.setattr(m, "ROOT", tmp_path)
    monkeypatch.setattr(m, "OUT_FIG", tmp_path / "figures")
    monkeypatch.setattr(m, "ARMS", (*m.ARMS, ("uncoloured", "an arm without a colour", "fixture-prefix", "offline", "reps")))
    data = {key: {project: [{metric: 1}, {metric: 3}] for project in m.PROJECTS} for key, *_ in m.ARMS}
    scores = {"rubric10": {key: {project: [{"total": 10, "max": 50}] for project in m.PROJECTS}
                           for key, *_ in m.ARMS}}

    m.write_figures(data, scores)

    assert (tmp_path / "figures" / f"arm_comparison_{metric}.png").stat().st_size > 0


def test_the_score_note_names_where_the_evaluations_are_and_only_while_every_cell_is_empty(tmp_path):
    m = _module()
    arms = {key: (display, prefix) for key, display, prefix, *_ in m.ARMS}
    first, second = m.RECENT_ARMS
    tag = arms[first][1].split("_", 1)[0]
    elsewhere = tmp_path / "data" / "evaluation_llm" / "rubric10_semantic" / "another_instrument"
    repeats = tmp_path / "data" / "evaluation_repeats" / "instrument" / "scoring_rep2" / "rubric10_semantic"
    tables = tmp_path / m.EVAL_DIRS["rubric10"].relative_to(m.ROOT)
    for directory, name in ((elsewhere, f"AI_READI_{tag}_rep1_evaluation.json"),        # the short form
                            (elsewhere, f"CHORUS_{tag}_rep2_evaluation.json"),
                            (repeats, f"AI_READI_{arms[second][1]}_rep1_evaluation.json"),  # the full prefix
                            (tables, f"AI_READI_{arms[second][1]}_rep9_evaluation.json"),   # the tables' own: not listed
                            (elsewhere, "AI_READI_2000-01-01_other_rep1_evaluation.json")):  # another series
        directory.mkdir(parents=True, exist_ok=True)
        (directory / name).write_text("{}", encoding="utf-8")
    empty = {"rubric10": {key: {project: [] for project in m.PROJECTS} for key, *_ in m.ARMS}}

    text = "\n".join(m.recent_score_note(empty, root=tmp_path))

    assert m.RECENT_SCORE_OPENING in text
    assert f"- `data/evaluation_llm/rubric10_semantic/another_instrument/`: 2 of {arms[first][0]}" in text
    assert ("- `data/evaluation_repeats/instrument/scoring_rep2/rubric10_semantic/`: "
            f"1 of {arms[second][0]}") in text
    assert "label_aware/`:" not in text                 # the tables' own directory is not listed
    assert text.count("\n- `") == 2                     # two directories; the other series' file is in neither count
    scored = {"rubric10": {key: {project: [] for project in m.PROJECTS} for key, *_ in m.ARMS}}
    scored["rubric10"][second][m.PROJECTS[0]] = [{"total": 1, "max": 50}]
    assert m.recent_score_note(scored, root=tmp_path) == []              # a score in a cell: no "no score" sentence
    assert "No rubric evaluation of these arms is under" in "\n".join(m.recent_score_note(empty, root=tmp_path / "absent"))


def test_the_bases_name_each_arms_evaluators_from_the_scores_and_the_arms_without_a_score(monkeypatch):
    m = _module()
    monkeypatch.setattr(m, "ARMS", (("a", "arm A", "a-prefix", "offline", "reps"),
                                    ("b", "arm B", "b-prefix", "offline", "reps"),
                                    ("c", "arm C", "c-prefix", "offline", "reps"),
                                    ("d", "arm D", "d-prefix", "offline", "reps")))
    one, two = m.PROJECTS[0], m.PROJECTS[1]
    scores = {rubric: {key: {project: [] for project in m.PROJECTS} for key in "abcd"} for rubric in ("rubric10", "rubric20")}
    scores["rubric10"]["a"][one] = [{"evaluator": "judge-1"}]
    scores["rubric20"]["b"][two] = [{"evaluator": "judge-2"}]
    scores["rubric10"]["c"][one] = [{"evaluator": "judge-1"}, {"evaluator": "judge-2"}]

    clause = m._evaluators_clause(scores)

    assert " Scored by `judge-1`: arm A." in clause
    assert " Scored by `judge-2`: arm B." in clause                  # a score on another project and rubric counts
    assert " Scored by `judge-1` and `judge-2`: arm C." in clause
    assert clause.endswith(" No score is shown for: arm D.")
    assert "Fable" not in clause                                       # no evaluator is typed


@pytest.mark.corpus
def test_the_extra_project_is_the_one_the_records_hold():
    """A sixth project in either series must fail here, not be dropped in silence."""
    m = _module()
    from data_sheets_schema.runs import arm_facts

    prefixes = {key: prefix for key, _d, prefix, *_ in m.ARMS}
    for key in m.RECENT_ARMS:
        held = set(arm_facts(prefixes[key], concat_dir=m.CONCAT)["projects"])
        assert held - set(m.PROJECTS) == set(m.RECENT_ONLY_PROJECTS)


@pytest.mark.corpus
def test_the_committed_note_carries_the_section_and_says_why_the_score_cells_are_empty():
    m = _module()
    text = NOTE.read_text(encoding="utf-8")
    start = text.index("## Arms added 2026-11-26")
    end = text.find("\n## ", start + 1)
    section = text[start: end if end != -1 else len(text)]
    displays = {key: display for key, display, *_ in m.ARMS}
    pair = f"| {displays[m.RECENT_ARMS[0]]} / {displays[m.RECENT_ARMS[1]]} |"
    stated, _, rest = section.partition("Recorded by one arm of a pair only")

    def fields(block):
        return sorted(line.split("|")[2].strip() for line in block.splitlines() if line.startswith(pair))

    assert fields(stated) == ["method", "model", "runtime"]  # what the two series' own records state differently
    # one series was reviewed, and one records how its instruction was rendered and that it consumed its playbooks
    assert fields(rest) == ["checkout-relative toolchain", "complete recorder line", "playbooks consumed",
                            "render specification version", "reviewer"]
    assert "| Claude Code version |" in rest       # how the sessions were started, from the launch records
    # the sentence is in the note exactly when every v9 cell of both rubric tables is a dash
    heading, columns, cells_seen = "", None, []
    for line in text.splitlines():
        if line.startswith("## "):
            heading, columns = line, None
        elif "-semantic scores" in heading and line.startswith("| project | "):
            header = [cell.strip() for cell in line.strip("|").split("|")]
            columns = [header.index(displays[key]) for key in m.RECENT_ARMS]
        elif columns and line.startswith("| ") and not line.startswith("|---"):
            cells = [cell.strip() for cell in line.strip("|").split("|")]
            cells_seen += [cells[i] for i in columns]
        elif not line.startswith("|"):
            columns = None
    assert len(cells_seen) >= 2 * len(m.PROJECTS) * len(m.RECENT_ARMS)     # both rubric tables, every project row
    assert (m.RECENT_SCORE_OPENING in text) == all(cell == "–" for cell in cells_seen)
    for project in m.RECENT_ONLY_PROJECTS:
        assert f"### {project}, the two v9 arms only" in section
        before = text[:start]
        assert f"| {project} |" not in before      # the project is in no earlier table
