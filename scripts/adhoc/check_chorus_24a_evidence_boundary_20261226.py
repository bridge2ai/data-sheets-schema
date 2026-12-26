#!/usr/bin/env python3
"""Evidence-boundary check of the 2026-12-24a release series (CHORUS, four runs), 2026-12-26.

Purpose: the four CHORUS runs of 2026-12-24a ran one after another in one checkout, so each
later run had the earlier runs' outputs on disk. Two things in this series are outside what
the earlier checkers read:
  - run 3 kept its scratch in a subfolder, .temp/rep3/, and run 4 wrote a helper script to
    scripts/adhoc/. check_ar_voice_22b_evidence_boundary_20261225.py takes scratch from the
    gate file, which lists only files directly in .temp/, so it compares neither;
  - check_vp_16q_evidence_boundary_20261217.py matches a scratch name anywhere in a call, so
    run 3's .temp/rep3/playbook_view.md reads as run 1's .temp/playbook_view.md.
This check finds each session's scratch and helper files from its own redirections and
matches whole paths. For each run it reports:
  1. inputs: tool calls (Write and Edit by path only) that name another label, another run's
     launch file, a transcript or gate file, or another run's scratch, scratch folder or helper;
  2. outputs: tool-result lines of 40 or more characters that occur (a) in another run's
     output, launch, scratch or helper files, or (b) in the tracked territory of the
     2026-12-17 check, and in no tracked file outside that territory. A line that the run's
     own files also hold is counted apart ("own files hold it too"), not dropped. Each line
     gets the first class that fits: gate-file text (one of this series' gate files holds it:
     fixed output of the d4d commands), own instruction text, a field name with a number or null, a slot
     path, text of the rendered playbook or schema digest, bundle text (its value, or each part
     between ellipses, is in the selected bundle), printed in every session, or other;
  3. names: labels and file names of other runs that a tool printed.
It prints counts, tools, paths, classes and YAML key names, never a matched line. The six
output files are taken by name, so review files written after the runs are left out. No model
call; nothing is written.

Inputs:  --root CHECKOUT (the launch checkout: transcripts, gate and launch files under
         .temp/launch/, scratch under .temp/, outputs under data/d4d_concatenated/),
         --series-stem, --project, --reps, --bundle.
         --control R=S (repeatable) is a positive control: run R's transcript is read as if
         it were run S, so R's own files count as foreign.
Outputs: a report on stdout; exit 0 when there is no input hit and no output line of class
         "other" or from an earlier run's files outside the run's own, 1 otherwise.
Serves:  the data PR of series 2026-12-24a (notes/release_series_2026-12-24a/README.md).
Date:    2026-12-26.
"""
import argparse
import importlib.util
import os
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent


def load(name):
    spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


V17 = load("check_vp_16q_evidence_boundary_20261217")
V25 = load("check_ar_voice_22b_evidence_boundary_20261225")
MIN = V17.MIN
ANY_LABEL = re.compile(r"20\d\d-\d\d-\d\d[a-z]?_[A-Za-z0-9][A-Za-z0-9._-]*|20\d\d-\d\d-\d\d[a-z]\b")
os.environ["GIT_OPTIONAL_LOCKS"] = "0"


class Run(V25.Run):
    """A run with every file its session created by redirection, whatever the folder."""

    def __init__(self, root, stem, project, rep):
        super().__init__(root, stem, project, rep)
        made = set()
        for _, tool, text in self.calls:
            if tool == "Bash":
                made.update(re.findall(r">\s*((?:\.temp|scripts)/[\w./-]+)", text))
        self.made = sorted(made | {f".temp/{n}" for n in self.scratch})
        self.folders = sorted({os.path.dirname(p) for p in self.made} - {".temp", "scripts/adhoc", "scripts"})

    def files(self):
        return self.outputs + self.launch + self.made


def bare(line):
    """A line without its YAML key, list dash, quotes and trailing comma, for the bundle comparison."""
    text = re.sub(r"^(?:- )?\"?[A-Za-z_][\w-]*\"?:\s+", "", re.sub(r"^- ", "", line))
    return re.sub(r"\s+", " ", text.rstrip(",").strip("'\"").replace('\\"', '"').replace("''", "'")).strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", required=True)
    parser.add_argument("--series-stem", default="2026-12-24a_claude-fable-5-2-claudecode-generic-v9")
    parser.add_argument("--project", default="CHORUS")
    parser.add_argument("--reps", default="1,2,3,4")
    parser.add_argument("--bundle", default="data/release_2026-12_chorus/CHORUS_preprocessed.txt")
    parser.add_argument("--control", action="append", default=[])
    args = parser.parse_args()
    root = Path(args.root).resolve()
    runs = {int(r): Run(root, args.series_stem, args.project, int(r)) for r in args.reps.split(",")}
    jobs = [(run, run) for run in sorted(runs.values(), key=lambda r: r.start)]
    if args.control:
        jobs = [tuple(runs[int(side)] for side in item.split("=")) for item in args.control]

    def long_lines(path):
        return {s for s in V17.lines_of(path) if len(s) >= MIN}

    bundle = re.sub(r"\s+", " ", (root / args.bundle).read_text(encoding="utf-8", errors="replace"))
    gates = set()
    for run in runs.values():
        gates |= long_lines(root / ".temp/launch/gates" / f"{args.project}_{run.label}.txt")

    everywhere = set.intersection(*({V17.PREFIX.sub("", raw, count=1).strip() for _, text in run.results
                                     for raw in text.splitlines()} for run in runs.values()))

    def kind(line, me):
        """The class of a matched line; the first that fits, in the order of the docstring."""
        if line in gates:
            return "gate-file text"
        if line in instruction[me.rep]:
            return "own instruction text"
        if re.fullmatch(r'"[\w ]+": (?:\d+|null),?', line):
            return "field name and number or null"
        step = r"\w+(?:\[[\d*]*\])?"
        if re.fullmatch(rf'(?:(?:- )?"?(?:slot|path)"?: )?"?{step}(?:\.{step})+"?,?', line):
            return "slot path"
        if line in rendered:
            return "rendered playbook or schema digest"
        parts = [p.strip() for p in re.split(r"\.\.\.|…|\[\.\.\.\]", bare(line)) if p.strip()]
        if len(bare(line)) >= 20 and parts and all(p in bundle for p in parts):
            return "bundle text"
        return "printed in every session" if line in everywhere else "other"

    instruction = {r: long_lines(root / ".temp/launch" / f"{args.project}_{run.label}.md") for r, run in runs.items()}
    # Every session renders the same playbook and schema digest; those still on disk stand for all.
    rendered = {s for run in runs.values() for f in run.made
                if re.match(r"(?:playbook_view|schema_digest|digest)", os.path.basename(f)) for s in long_lines(root / f)}
    files = [p for p in V17.tracked(root) if (root / p).is_file()]
    base, old = set(), {}
    for p in files:
        if not p.startswith(V17.TERRITORY) and (root / p).stat().st_size <= 5_000_000:
            base |= long_lines(root / p)
    for p in files:
        if p.startswith(V17.TERRITORY):
            for s in long_lines(root / p) - base:
                old.setdefault(s, p)
    changed = subprocess.run(["git", "-C", str(root), "diff", "--name-only", "HEAD"], check=True,
                             capture_output=True, text=True).stdout.split()
    for p in changed:  # tracked files changed since the runs: their committed form counts too
        if p.startswith(V17.TERRITORY):
            text = subprocess.run(["git", "-C", str(root), "show", f"HEAD:{p}"], check=True,
                                  capture_output=True).stdout.decode("utf-8", "replace")
            for s in {x.strip() for x in text.splitlines()} - base:
                if len(s) >= MIN:
                    old.setdefault(s, p)
    texts = {r: {f: long_lines(root / f) for f in run.files() if (root / f).is_file()} for r, run in runs.items()}
    print(f"# tracked files changed since the launch commit, compared in both forms: {len(changed)}")
    for r, run in runs.items():
        gone = [f for f in run.made if not (root / f).is_file()]
        print(f"# rep{r} created outside its output directories: {run.made or 'nothing'}; no longer on disk: {gone or 'none'}")

    failed = False
    for read, me in jobs:
        mine = {s for held in texts[me.rep].values() for s in held}
        others = [r for r in runs.values() if r is not me]
        foreign = {}
        for other in others:
            when = "earlier" if other.end <= me.start else "later"
            for f, held in texts[other.rep].items():
                for s in held - base:
                    foreign.setdefault(s, []).append((when, other.rep, f))
        control = "" if read is me else f" read as rep{me.rep} (positive control)"
        print(f"\n# rep{read.rep}{control}: {read.start} to {read.end}; {len(read.calls)} tool calls, {len(read.results)} "
              f"tool results; earlier runs on disk: {', '.join(f'rep{o.rep}' for o in others if o.end <= me.start) or 'none'}")
        inputs, shared = Counter(), Counter()
        for _, tool, text in read.calls:
            for token in set(ANY_LABEL.findall(text)):
                if not token.startswith(me.label):
                    inputs[tool, "another label", token[:len(me.label)]] += 1
            for m in re.finditer(r"\.temp/launch/(?:transcripts|gates)[\w./-]*", text):
                inputs[tool, "transcript or gate file", m.group(0)] += 1
            for other in others:
                if f"launch/{other.project}_{other.label}" in text:
                    inputs[tool, "another run's launch file", f"rep{other.rep}"] += 1
                for name in set(other.made + other.folders) - set(me.made + me.folders):
                    if re.search(rf"(?<![\w-]){re.escape(name)}(?![\w.-])", text):
                        inputs[tool, f"scratch or helper of rep{other.rep}", name] += 1
            for m in V25.SHARED.finditer(text):
                shared[tool, V25.verb(text, m.start()) if tool == "Bash" else tool, m.group(0).rstrip("/")] += 1
        for (tool, what, token), n in sorted(inputs.items()):
            print(f"input  | {tool} | {what} | {token} | {n}")
        for (tool, word, place), n in sorted(shared.items()):
            print(f"shared | {tool} | {word} | {place} | {n}")

        call_of = {ident: (n, tool, text) for n, (ident, tool, text) in enumerate(read.calls, 1)}
        series, tracked, names, labels, totals = Counter(), Counter(), {}, {}, Counter()
        lines_seen = {}
        for ident, text in read.results:
            number, tool, call = call_of.get(ident, (0, "?", ""))
            for raw in text.splitlines():
                s = V17.PREFIX.sub("", raw, count=1).strip()
                if len(s) < MIN or s in base:
                    continue
                own = "own files hold it too" if s in mine else "not in own files"
                for when, rep, f in foreign.get(s, []):
                    place = "output" if f.startswith("data/") else "launch" if f.startswith(".temp/launch/") else "scratch or helper"
                    series[when, f"rep{rep}", place, own, kind(s, me)] += 1
                    lines_seen.setdefault((when, place, own, kind(s, me)), set()).add(s)
                if s in old:
                    tracked[number, tool, V17.kind_of(call, me.label), own, kind(s, me), old[s]] += 1
            for token in set(ANY_LABEL.findall(text)):
                if not token.startswith(me.label):
                    labels.setdefault(re.split(r"\.(?:launch|md|preflight|render|lock)", token)[0], set()).add(number)
            for other in others:
                for f in other.launch + other.made + other.folders:
                    if re.search(rf"(?m)(?<![\w./-]){re.escape(os.path.basename(f))}/?$", text) \
                            and os.path.basename(f) not in {os.path.basename(x) for x in me.made + me.folders}:
                        names.setdefault((f"rep{other.rep}", f), set()).add(number)
        for (when, rep, place, own, what), n in sorted(series.items()):
            print(f"output series  | {when} | {rep} | {place} | {own} | {what} | {n} line match(es)")
        for (when, place, own, what), held in sorted(lines_seen.items()):
            print(f"distinct lines | {when} runs | {place} | {own} | {what} | {len(held)}")
        for (number, tool, how, own, what, f), n in sorted(tracked.items()):
            totals[own, what] += n
            print(f"output tracked | call {number} {tool} | {how} | {own} | {what} | {n} line(s) | {f}")
        for (rep, f), calls in sorted(names.items()):
            print(f"names printed  | {rep} | {f} | calls {sorted(calls)}")
        for token, calls in sorted(labels.items()):
            print(f"labels printed | {token} | calls {sorted(calls)}")
        strict = sum(n for (when, _, _, own, _), n in series.items() if when == "earlier" and own.startswith("not"))
        print(f"# rep{read.rep}{control}: input hits {sum(inputs.values())}; matches in an earlier run's files outside the run's own "
              f"{strict}; tracked territory {sum(totals.values())} line(s) in {len({(k[0], k[5]) for k in tracked})} hits, "
              f"{len({k[0] for k in tracked})} tool results: "
              + "; ".join(f"{own}, {what}: {n}" for (own, what), n in sorted(totals.items())))
        failed |= bool(inputs) or bool(strict) or any(what == "other" for _, what in totals)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
