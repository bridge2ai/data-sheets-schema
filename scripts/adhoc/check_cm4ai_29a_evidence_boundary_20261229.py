#!/usr/bin/env python3
"""Evidence-boundary check of the 2026-12-29a release series (CM4AI, three runs), 2026-12-29.

Purpose: the three CM4AI runs of 2026-12-29a ran one after another in one checkout, so each
later run had the earlier runs' outputs on disk, and all three had the committed CM4AI records
of November, which come from the same documents. Adapted from
check_chorus_24a_evidence_boundary_20261226.py, whose comparison it keeps. It finds each
session's scratch files from its own redirections and matches whole paths. For each run it reports:
  1. inputs: tool calls (Write and Edit by path only) that name another label, another run's
     launch file, a transcript or gate file, or another run's scratch file or scratch folder;
  2. outputs: tool-result lines of 40 or more characters that occur (a) in another run's
     output, launch or scratch files, (b) in the tracked territory of the 2026-12-17 check, or
     (c) in a tracked copy of a generated record, page, evaluation or report outside that
     territory (COPIES below; the earlier checks counted those files as allowed), and in no
     other tracked file. A line that the run's own files also hold is counted apart ("own files
     hold it too"), not dropped. Each line gets the first class that fits: gate-file text (one of
     this series' gate files holds it: fixed output of the d4d commands), own instruction text, a
     field name with a number or null, a slot path, text of the rendered playbook or schema
     digest, bundle text (its value, or each part between ellipses, is in the selected bundle),
     printed in every session, written by this session before it was printed (the value is in
     an earlier Write, Edit or Bash input of the same session), or other;
  3. names: labels and file names of other runs that a tool printed. A folder name counts only
     in the output of a call that lists files (ls, find, tree, git status);
  4. calls: where Write and Edit calls went; how many Bash calls ran an inline Python program
     other than the two validator one-liners, and which calls hold an instruction that writes a
     file; paths under notes/ or COPIES that a call names;
  5. scratch the transcript gate did not judge: a file the session made and removed before it
     ended. The gate judges a word of a Bash command only if that path exists when the gate
     runs, after the session.
It prints counts, tools, paths, classes and call numbers, never a matched line. The six output
files are taken by name, so review files written after the runs are left out. No model call;
nothing is written.

Inputs:  --root CHECKOUT (the launch checkout: transcripts, gate and launch files under
         .temp/launch/, scratch under .temp/, outputs under data/d4d_concatenated/),
         --series-stem, --project, --reps, --bundle, --previous (label stem of the series whose
         records of the same project are counted apart).
         --control R=S (repeatable) is a positive control: run R's transcript is read as if
         it were run S, so R's own files count as foreign.
Outputs: a report on stdout; exit 0 when there is no input hit, no output line of class "other"
         and none from an earlier run's files outside the run's own, 1 otherwise.
Serves:  the data PR of series 2026-12-29a (notes/release_series_2026-12-29a/README.md), issue 7248.
Date:    2026-12-29.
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
# Tracked copies of generated records, rendered pages, evaluations and reports outside V17.TERRITORY.
COPIES = ("docs/yaml_output/", "docs/html_output/", "html-demos/", "src/html/output/", "src/renderer/debug/",
          "data/evaluation/", "data/evaluation_individual/", "data/claude_code_agent/", "data/extracted_d4d_agent/",
          "data/_wcrate/", "data/compare/", "data/sheets_d4dassistant/", "reports/", "scripts/adhoc/")
LISTING = re.compile(r"(?:^|[;&|\n(]\s*)(?:ls|find|tree|git\s+status)\b")
VALIDATORS = re.compile(r"python\S*\s+-c\s+'from linkml(?:\.validator\.cli import cli; cli\(\)|_term_validator\.cli import main; main\(\))'")
INLINE = re.compile(r"python\S*\s+(?:-c\b|-\s*<<|<<)")
WRITES = re.compile(r"\.write_(?:text|bytes)\(|\bopen\([^)\n]*,\s*[\"'][wax]|\bshutil\.|\bos\.(?:remove|rename|replace|unlink|makedirs|mkdir)\("
                    r"|\.unlink\(|\bsed\s+-i|\|\s*tee\b")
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
        # Everything the session itself put into a Write, Edit or Bash call, by call number, spaces collapsed.
        self.wrote = []
        for number, block in enumerate(V17.blocks(self.transcript, "tool_use"), 1):
            if block.get("name") in ("Write", "Edit", "NotebookEdit", "Bash"):
                self.wrote.append((number, squeeze("\n".join(str(v) for v in (block.get("input") or {}).values()))))

    def files(self):
        return self.outputs + self.launch + self.made

    def wrote_before(self, number, value):
        return bool(value) and any(n < number and value in text for n, text in self.wrote)


def squeeze(text):
    return re.sub(r"\s+", " ", text)


def bare(line):
    """A line without its YAML key, list dash, quotes and trailing comma; JSON escapes of quotes and line ends undone."""
    text = re.sub(r"^(?:- )?\"?[A-Za-z_][\w-]*\"?:\s+", "", re.sub(r"^- ", "", line))
    text = text.rstrip(",").strip("'\"").replace('\\"', '"').replace("\\n", " ").replace("''", "'")
    return squeeze(text).strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", required=True)
    parser.add_argument("--series-stem", default="2026-12-29a_claude-fable-5-2-claudecode-generic-v9")
    parser.add_argument("--project", default="CM4AI")
    parser.add_argument("--reps", default="1,2,3")
    parser.add_argument("--bundle", default="data/release_2026-12/CM4AI_preprocessed.txt")
    parser.add_argument("--previous", default="2026-11-25c_claude-fable-5-2-claudecode-generic-v9")
    parser.add_argument("--control", action="append", default=[])
    args = parser.parse_args()
    root = Path(args.root).resolve()
    runs = {int(r): Run(root, args.series_stem, args.project, int(r)) for r in args.reps.split(",")}
    jobs = [(run, run) for run in sorted(runs.values(), key=lambda r: r.start)]
    if args.control:
        jobs = [tuple(runs[int(side)] for side in item.split("=")) for item in args.control]

    def long_lines(path):
        return {s for s in V17.lines_of(path) if len(s) >= MIN}

    bundle = squeeze((root / args.bundle).read_text(encoding="utf-8", errors="replace"))
    gates = set()
    for run in runs.values():
        gates |= long_lines(root / ".temp/launch/gates" / f"{args.project}_{run.label}.txt")

    everywhere = set.intersection(*({V17.PREFIX.sub("", raw, count=1).strip() for _, text in run.results
                                     for raw in text.splitlines()} for run in runs.values()))
    instruction = {r: long_lines(root / ".temp/launch" / f"{args.project}_{run.label}.md") for r, run in runs.items()}
    # Every session renders the same playbook and schema digest; those still on disk stand for all.
    rendered = {s for run in runs.values() for f in run.made
                if re.match(r"(?:playbook_view|schema_digest|digest)", os.path.basename(f)) for s in long_lines(root / f)}

    def kind(line, me, read, number):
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
        if line in everywhere:
            return "printed in every session"
        # In a control the session's own words are what must be found, so this class is not used there.
        return "written by this session before it was printed" if read is me and read.wrote_before(number, bare(line)) else "other"

    files = [p for p in V17.tracked(root) if (root / p).is_file()]
    base, old, copies, previous = set(), {}, {}, set()
    apart = V17.TERRITORY + COPIES
    for p in files:
        if not p.startswith(apart) and (root / p).stat().st_size <= 5_000_000:
            base |= long_lines(root / p)
    for p in files:
        if p.startswith(V17.TERRITORY):
            for s in long_lines(root / p) - base:
                old.setdefault(s, p)
                if args.previous in p and os.path.basename(p).startswith(args.project + "_"):
                    previous.add(s)
    for p in files:
        if p.startswith(COPIES):
            for s in long_lines(root / p) - base - set(old):
                copies.setdefault(s, p)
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
    print(f"# lines compared: territory {len(old)}, of them in the {args.project} files of {args.previous[:11]} {len(previous)}; "
          f"copies outside the territory {len(copies)}")
    for r, run in runs.items():
        gone = [f for f in run.made if not (root / f).is_file()]
        print(f"# rep{r} created outside its output directories: {run.made or 'nothing'}; no longer on disk, "
              f"so not judged by the transcript gate: {gone or 'none'}")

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
        inputs, shared, written, named = Counter(), Counter(), Counter(), Counter()
        programs, writers = [], []
        for number, (_, tool, text) in enumerate(read.calls, 1):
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
                        inputs[tool, f"scratch of rep{other.rep}", name] += 1
            for m in V25.SHARED.finditer(text):
                shared[tool, V25.verb(text, m.start()) if tool == "Bash" else tool, m.group(0).rstrip("/")] += 1
            if tool in ("Write", "Edit", "NotebookEdit"):
                own = any(text.endswith("/" + f) or text == f for f in me.outputs)
                written[tool, "own output file" if own else "other path"] += 1
            for m in re.finditer(rf"(?<![\w/])(?:notes/|{'|'.join(map(re.escape, COPIES))})[\w./-]*", text):
                named[number, tool, V25.verb(text, m.start()) if tool == "Bash" else tool, m.group(0)] += 1
            if tool == "Bash":
                rest = VALIDATORS.sub("", text)
                if INLINE.search(rest):
                    programs.append(number)
                if WRITES.search(rest):
                    writers.append(number)
        for (tool, what, token), n in sorted(inputs.items()):
            print(f"input  | {tool} | {what} | {token} | {n}")
        for (tool, word, place), n in sorted(shared.items()):
            print(f"shared | {tool} | {word} | {place} | {n}")
        for (tool, where), n in sorted(written.items()):
            print(f"calls  | {tool} | {where} | {n}")
        for (number, tool, word, path), n in sorted(named.items()):
            print(f"calls  | names a path under notes/ or a copy | call {number} {tool} | {word} | {path} | {n}")
        print(f"calls  | Bash calls with an inline Python program besides the validators | {len(programs)} | "
              f"Bash calls holding an instruction that writes, moves or removes a file from a program | {writers or 'none'}")

        call_of = {ident: (n, tool, text) for n, (ident, tool, text) in enumerate(read.calls, 1)}
        series, tracked, copied, names, labels, totals = Counter(), Counter(), Counter(), {}, {}, Counter()
        lines_seen, before = {}, set()
        for ident, text in read.results:
            number, tool, call = call_of.get(ident, (0, "?", ""))
            for raw in text.splitlines():
                s = V17.PREFIX.sub("", raw, count=1).strip()
                if len(s) < MIN or s in base:
                    continue
                own = "own files hold it too" if s in mine else "not in own files"
                what = kind(s, me, read, number) if s in foreign or s in old or s in copies else ""
                for when, rep, f in foreign.get(s, []):
                    place = "output" if f.startswith("data/") else "launch" if f.startswith(".temp/launch/") else "scratch"
                    series[when, f"rep{rep}", place, own, what] += 1
                    lines_seen.setdefault((when, place, own, what), set()).add(s)
                if s in old:
                    tracked[number, tool, V17.kind_of(call, me.label), own, what, old[s]] += 1
                    if s in previous:
                        before.add((s, what))
                elif s in copies:
                    copied[number, tool, V17.kind_of(call, me.label), own, what, copies[s]] += 1
            for token in set(ANY_LABEL.findall(text)):
                if not token.startswith(me.label) and not me.label.startswith(token):
                    labels.setdefault(re.split(r"\.(?:launch|md|preflight|render|lock)", token)[0], set()).add(number)
            for other in others:
                for f in other.launch + other.made + (other.folders if tool == "Bash" and LISTING.search(call) else []):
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
        for (number, tool, how, own, what, f), n in sorted(copied.items()):
            print(f"output copies  | call {number} {tool} | {how} | {own} | {what} | {n} line(s) | {f}")
        print(f"output tracked | distinct lines that a {args.project} file of {args.previous[:11]} holds | "
              f"{dict(Counter(what for _, what in before)) or 0}")
        for (rep, f), calls in sorted(names.items()):
            print(f"names printed  | {rep} | {f} | calls {sorted(calls)}")
        for token, calls in sorted(labels.items()):
            print(f"labels printed | {token} | calls {sorted(calls)}")
        strict = sum(n for (when, _, _, own, _), n in series.items() if when == "earlier" and own.startswith("not"))
        print(f"# rep{read.rep}{control}: input hits {sum(inputs.values())}; matches in an earlier run's files outside the run's own "
              f"{strict}; tracked territory {sum(totals.values())} line(s) in {len({(k[0], k[5]) for k in tracked})} hits, "
              f"{len({k[0] for k in tracked})} tool results: "
              + "; ".join(f"{own}, {what}: {n}" for (own, what), n in sorted(totals.items()))
              + f"; copies outside the territory {sum(copied.values())} line(s)")
        failed |= bool(inputs) or bool(strict) or any(what == "other" for _, what in totals) \
            or any(k[4] == "other" for k in copied) or written["Write", "other path"] + written["Edit", "other path"] > 0
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
