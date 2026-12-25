#!/usr/bin/env python3
"""Evidence-boundary check of the 2026-12-22b release series (AI_READI and VOICE), 2026-12-25.

Purpose: the six runs of 2026-12-22b ran one after another in one checkout, and each label
directory holds the outputs of BOTH projects. check_vp_16q_evidence_boundary_20261217.py was
written for one project per label: it treats the whole label directory as the run's own, and
it takes generated-record territory from git ls-files, so outputs that are on disk but not
committed (all of this series, in the launch checkout) are not compared at all. This check
gives each run only its own project's files and counts every other run's as foreign:
  1. inputs: every tool call's input (Write and Edit by path only) is searched for another
     label, another project's output file, bundle or chunk manifest, another run's launch
     file, a transcript or gate file, and a .temp/ file another run's session created. A
     .temp/ name that two sessions both created is reported with whether this session wrote
     the file before it used it. Calls that name a directory the two projects share (a label
     directory, a method directory, the d4d_concatenated tree, .temp, .temp/launch) are listed
     with the command that named it.
  2. outputs: every tool-result line of 40 or more characters is compared with (a) every
     other run's output, launch and scratch files on disk and (b) the tracked territory of
     the 2026-12-17 check. It counts when it occurs there and in no file this run was
     allowed to read (the other tracked files under 5 MB, and its own project's output,
     launch and scratch files). Source files are marked earlier or later: a later run's
     file did not exist while this session ran.
  3. names: file names of other runs that a tool printed, counted by the kind of file.
It prints counts, tools, commands' first words, paths and YAML key names, never a matched
line. The six output files are taken by name, so review files written later are left out.
No model call; nothing is written.

Inputs:  --root CHECKOUT (the launch checkout: transcripts, gate and launch files under
         .temp/launch/, scratch under .temp/, outputs under data/d4d_concatenated/),
         --series-stem, --projects, --reps.
         --control P:R=Q:S is a positive control: the transcript of project P replicate R is
         read as if it were the run Q replicate S, so P's own files count as foreign.
Outputs: a report on stdout; exit 0 when no input or output hit is found, 1 otherwise.
Serves:  the data PR of series 2026-12-22b (notes/release_series_2026-12-22b/README.md).
Date:    2026-12-25.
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
SCAN = load("scan_release_series_evidence_boundary_20261125")
MIN = V17.MIN
OUTPUTS = {"claudecode_release": ("d4d.yaml",),
           "claudecode_release_core": ("d4d_core.yaml", "coverage_receipt.yaml", "receipts.yaml",
                                       "provenance.yaml", "reconciliation.md")}
ARTIFACT = r"(?:d4d_core|d4d|coverage_receipt|receipts|provenance|reconciliation)\b"
SHARED = re.compile(r"(?:data/)?d4d_concatenated(?:/claudecode_release(?:_core)?)?/?(?![\w/.{$-])"
                    r"|\.temp/launch/?(?![\w/.{$-])|\.temp/?(?![\w/.{$-])")
SHELL = {"ls", "cat", "head", "tail", "grep", "rg", "find", "diff", "cmp", "wc", "cp", "mv", "rm", "mkdir",
         "stat", "md5", "shasum", "git", "sed", "awk", "sort", "cut", "tree", "du", "cd"}
os.environ["GIT_OPTIONAL_LOCKS"] = "0"


class Run:
    def __init__(self, root, stem, project, rep):
        self.project, self.rep, self.label = project, rep, f"{stem}_rep{rep}"
        self.name = f"{project} rep{rep}"
        launch = root / ".temp/launch"
        self.transcript = launch / "transcripts" / self.label / f"{project}.stream.jsonl"
        gate = (launch / "gates" / f"{project}_{self.label}.txt").read_text(encoding="utf-8")
        self.start, self.end = re.search(r"(\S+Z) -> (\S+Z)", gate).groups()
        listed = re.search(r"files this session created directly in \.temp/: \[(.*?)\]", gate).group(1)
        self.scratch = set(re.findall(r"'([^']+)'", listed))
        self.outputs = [f"data/d4d_concatenated/{method}/{self.label}/{project}_{name}"
                        for method, names in OUTPUTS.items() for name in names]
        # Files the driver wrote about this run before the session (instruction, specification,
        # launch record, preflights, render log).
        self.launch = sorted(str(p.relative_to(root)) for p in launch.glob(f"{project}_{self.label}.*"))
        self.calls, self.results = [], []
        for block in V17.blocks(self.transcript, "tool_use"):
            payload = block.get("input") or {}
            if block.get("name") in ("Write", "Edit", "NotebookEdit"):
                text = str(payload.get("file_path", ""))
            else:
                text = "\n".join(str(v) for k, v in payload.items() if k != "description")
            self.calls.append((block.get("id"), block.get("name"),
                               SCAN.expand_label_variables(text, self.label)))
        for block in V17.blocks(self.transcript, "tool_result"):
            self.results.append((block.get("tool_use_id"), V17.result_text(block)))
        # .temp/ names this session's own commands create by copy (the gate lists redirections).
        for _, _, text in self.calls:
            self.scratch.update(re.findall(r"\bcp\s+\S+\s+\.temp/([\w.-]+)", text))

    def files(self):
        return self.outputs + self.launch + [f".temp/{n}" for n in sorted(self.scratch)]


def verb(text, start):
    """First word of the simple command that holds the position, never its arguments."""
    head = re.split(r"[;&|\n(]+", text[:start])[-1] + " "
    words = [w for w in head.split() if not re.match(r"[A-Za-z_]\w*=", w)]
    if not words:
        return "assignment or code"
    word = os.path.basename(words[0])
    return word if word in SHELL else "assignment or code"


def key_of(path, line):
    """Name of the YAML key at or above the matched line (a key name only)."""
    if not path.endswith((".yaml", ".yml")) or not Path(path).is_file():
        return ""
    key = ""
    for raw in Path(path).read_text(encoding="utf-8", errors="replace").splitlines():
        found = re.match(r"\s*(?:- )?([A-Za-z_][\w-]*):(?:\s|$)", raw)
        if found:
            key = found.group(1)
        if raw.strip() == line:
            return key
    return ""


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", required=True)
    parser.add_argument("--series-stem", default="2026-12-22b_claude-fable-5-2-claudecode-generic-v9")
    parser.add_argument("--projects", default="AI_READI,VOICE")
    parser.add_argument("--reps", default="1,2,3")
    parser.add_argument("--control", action="append", default=[])
    args = parser.parse_args()
    root = Path(args.root).resolve()
    runs = {(p, int(r)): Run(root, args.series_stem, p, int(r))
            for p in args.projects.split(",") for r in args.reps.split(",")}
    jobs = [(run, run) for run in sorted(runs.values(), key=lambda r: r.start)]
    if args.control:
        def pick(text):
            project, rep = text.split(":")
            return runs[project, int(rep)]
        jobs = [tuple(pick(side) for side in item.split("=")) for item in args.control]

    long_lines = lambda path: {s for s in V17.lines_of(path) if len(s) >= MIN}
    base, old = set(), {}
    files = [p for p in V17.tracked(root) if (root / p).is_file()]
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
    texts = {run.name: {f: long_lines(root / f) for f in run.files() if (root / f).is_file()}
             for run in runs.values()}
    print(f"# tracked files changed since the launch commit, compared in both forms: {len(changed)}")

    total = 0
    for read, me in jobs:
        others = [r for r in runs.values() if r is not me]
        allowed = set().union(*texts[me.name].values())
        foreign = {}
        for other in others:
            when = "earlier" if other.end <= me.start else "later"
            for f, held in texts[other.name].items():
                for s in held - base:
                    foreign.setdefault(s, []).append((when, other.name, f))
        control = "" if read is me else f" read as {me.name} (positive control)"
        print(f"\n# {read.name}{control}: {read.start} to {read.end}; {len(read.calls)} tool calls, "
              f"{len(read.results)} tool results; earlier runs on disk: "
              f"{', '.join(o.name for o in sorted(others, key=lambda r: r.start) if o.end <= me.start) or 'none'}")

        inputs, shared, reused = Counter(), Counter(), []
        for number, (_, tool, text) in enumerate(read.calls, 1):
            for token in set(V17.LABEL.findall(text)):
                if not token.startswith(me.label):
                    kind = "another replicate's label" if token.startswith(args.series_stem) else "another series' label"
                    inputs[tool, kind, token] += 1
            for project in {o.project for o in others} - {me.project}:
                for m in re.finditer(rf"(?<![A-Za-z0-9]){project}_{ARTIFACT}", text):
                    # a scratch name such as derive_core_VOICE_rep2_1.json has no artifact suffix
                    inputs[tool, "other project's output file", m.group(0)] += 1
                for m in re.finditer(rf"[\w./-]*/{project}_preprocessed[\w.]*", text):
                    inputs[tool, "other project's input file", m.group(0)] += 1
            for other in others:
                if f"launch/{other.project}_{other.label}" in text:
                    inputs[tool, "another run's launch file", f"{other.project}_{other.label}"] += 1
            for m in re.finditer(r"\.temp/launch/(transcripts|gates)[\w./-]*", text):
                inputs[tool, "transcript or gate file", m.group(0)] += 1
            for other in others:
                for name in other.scratch - me.scratch:
                    for m in re.finditer(rf"\.temp/{re.escape(name)}(?![\w.-])", text):
                        inputs[tool, f"scratch of {other.name}; command {verb(text, m.start())}", f".temp/{name}"] += 1
            for m in SHARED.finditer(text):
                shared[tool, verb(text, m.start()) if tool == "Bash" else tool, m.group(0).rstrip("/")] += 1
            for m in re.finditer(rf"[\w./-]*{re.escape(me.label)}(?!/{me.project}_)(?=[/\s\"';|)*]|$)", text):
                if "d4d_concatenated" in m.group(0):
                    shared[tool, verb(text, m.start()) if tool == "Bash" else tool, "label directory"] += 1
        for name in sorted(me.scratch):
            owners = [o for o in others if name in o.scratch]
            if not owners:
                continue
            uses = [(n, t) for n, (_, _, t) in enumerate(read.calls, 1) if re.search(rf"\.temp/{re.escape(name)}(?![\w.-])", t)]
            first = uses[0][1] if uses else ""
            place = first.find(f".temp/{name}")
            wrote = bool(re.search(r">\s*$", first[:place])) if uses else False
            reused.append((name, [o.name for o in owners], uses[0][0] if uses else None, wrote))
        for (tool, kind, token), n in sorted(inputs.items()):
            print(f"input  | {tool} | {kind} | {token} | {n}")
        for (tool, word, place), n in sorted(shared.items()):
            print(f"shared | {tool} | {word} | {place} | {n}")
        for name, owners, number, wrote in reused:
            print(f"reused scratch name | .temp/{name} | also created by {', '.join(owners)} | "
                  f"first named in call {number} | that call writes it from empty before any use: {wrote}")

        call_of = {ident: (n, tool, text) for n, (ident, tool, text) in enumerate(read.calls, 1)}
        series_hits, old_hits, masked, printed = [], [], {}, Counter()
        for ident, text in read.results:
            number, tool, call = call_of.get(ident, (0, "?", ""))
            series, tracked_hits = {}, {}
            for raw in text.splitlines():
                s = V17.PREFIX.sub("", raw, count=1).strip()
                if len(s) < MIN:
                    continue
                if s in foreign and s in allowed:
                    for when, _, f in foreign[s]:
                        if when == "earlier":
                            masked[s] = masked.get(s, False) or f.startswith("data/")
                if s in base or s in allowed:
                    continue
                if s in foreign:
                    for when, _, f in foreign[s]:
                        series.setdefault((when, f), []).append(s)
                if s in old:
                    tracked_hits.setdefault(old[s], []).append(s)
            what = V17.kind_of(call, me.label)
            series_hits += [(number, tool, what, when, f, held) for (when, f), held in sorted(series.items())]
            old_hits += [(number, tool, what, f, held) for f, held in sorted(tracked_hits.items())]
            for other in others:
                for f in other.files():
                    base_name = os.path.basename(f)
                    if base_name in me.scratch:
                        continue
                    if re.search(rf"(?<![\w.-]){re.escape(base_name)}(?![\w-])", text):
                        kind = "output" if f in other.outputs else "launch" if f in other.launch else "scratch"
                        # an output file name carries no label, so it is the other project's by name
                        if kind == "output" and other.project == me.project:
                            continue
                        printed[kind, base_name] += 1
        # Another run's scratch holds what the d4d commands printed for it (receipt, pair and runs
        # checks), so fixed command text matches there. Those hits are added up; a hit on a record,
        # receipt, provenance, report or launch file is printed one by one.
        scratch_hits = [h for h in series_hits if h[4].startswith(".temp/") and not h[4].startswith(".temp/launch/")]
        for number, tool, what, when, f, held in series_hits:
            if (number, tool, what, when, f, held) in scratch_hits:
                continue
            keys = sorted({key_of(str(root / f), s) for s in held} - {""})
            print(f"output series | call {number} {tool} | {what} | {len(held)} line(s) | {when} | {f} | keys {keys}")
        for (tool, what), group in sorted(Counter((h[1], h[2]) for h in scratch_hits).items()):
            lines = {s for h in scratch_hits if (h[1], h[2]) == (tool, what) for s in h[5]}
            calls = sorted({h[0] for h in scratch_hits if (h[1], h[2]) == (tool, what)})
            places = {s: {(w, name) for w, name, _ in foreign[s]} for s in lines}
            generic = {s for s in lines if s in old or any(w == "later" for w, _ in places[s])
                       or len({name for _, name in places[s]}) > 1}
            print(f"output series | scratch of other runs | {tool} | {what} | {group} hits in calls {calls} | "
                  f"{len(lines)} distinct line(s), {len(generic)} of them also in a later run's, a second "
                  f"run's or an earlier series' file | only in one earlier run: "
                  f"{sorted((number, f) for number, t, w, _, f, held in scratch_hits if (t, w) == (tool, what) and set(held) - generic)}")
        for number, tool, what, f, held in old_hits:
            keys = sorted({key_of(str(root / f), s) for s in held} - {""})
            print(f"output tracked | call {number} {tool} | {what} | {len(held)} line(s) | {f} | keys {keys}")
        held = sorted(s for s, in_output in masked.items() if in_output)
        if held:
            places = Counter((when, f) for s in held for when, _, f in foreign[s] if f.startswith("data/") and when == "earlier")
            keys = {key_of(str(root / f), s) or "no key" for s in held for w, _, f in foreign[s] if f.startswith("data/")}
            print(f"masked | {len(held)} line(s) also in {len(places)} earlier output file(s) and in this run's own | keys {sorted(keys)}")
        for kind in ("output", "launch", "scratch"):
            names = sorted(n for k, n in printed if k == kind)
            if names:
                print(f"names printed | {kind} files of other runs | {len(names)} distinct | {', '.join(names)}")
        labels = {}
        for ident, text in read.results:
            for token in set(V17.LABEL.findall(text)):
                if not token.startswith(me.label) and me.label.startswith(token) is False:
                    # a launch file name continues past the label
                    found = re.match(r"20\d\d-\d\d-\d\d[a-z]?_claude[\w-]*?_rep\d+[a-z]?", token)
                    labels.setdefault(found.group(0) if found else token, set()).add(call_of.get(ident, (0,))[0])
        for label, calls in sorted(labels.items()):
            print(f"names printed | label | {label} | calls {sorted(calls)}")
        early = [h for h in series_hits if h[3] == "earlier"]
        distinct = {s for h in series_hits for s in h[5]} | {s for h in old_hits for s in h[4]}
        print(f"# {read.name}: input hits {sum(inputs.values())}; output hits against this series "
              f"{len(series_hits)} (earlier runs {len(early)}; on other runs' output or launch files "
              f"{len(series_hits) - len(scratch_hits)}); against tracked territory {len(old_hits)}; "
              f"distinct lines {len(distinct)}; lines of an earlier run's files masked because this run's own files "
              f"also hold them {len(masked)} ({sum(masked.values())} of them in an earlier run's output files)")
        total += sum(inputs.values()) + len(series_hits) + len(old_hits)
    print(f"\n# total hits: {total}")
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main())
