#!/usr/bin/env python3
"""Replay the release driver's transcript gate offline over finished sessions.

Purpose: run the transcript gate of scripts/adhoc/run_release_series_manifest_20261209.sh, the
same Python text the driver feeds to its interpreter after a session (taken from the driver's
heredoc, as the tests take it), over stream-json transcripts of earlier sessions, each judged
against its own worktree, and write one table row per transcript: project, replicate, label,
calls checked, verdict, failing criteria, paths allowed by a named rule, and every rejected path
finding (tool, path field, reason; one call can contribute several). Per transcript it also counts, from the transcript itself, the tool
calls that mention .temp/launch and .temp/launch/transcripts, and says for each Read of a
tool-results file whether an earlier tool result in the same session named that path (a boolean).
Nothing is launched and no transcript content is printed: the gate prints tool names, path-like
fields and verdicts only, and this script prints counts and booleans.
Inputs: --case REP ROOT TRANSCRIPT_DIR (repeatable; the label is the directory name, as the
driver writes it), --projects (the transcripts are <PROJECT>.stream.jsonl), the selected source
manifest and the bundle and chunk manifest it selects for each project (defaults: the layout
data/preprocessed/{source_manifest.yaml,concatenated/<P>_preprocessed.txt,chunks/<P>_chunks.yaml});
--selected-project judges every transcript against one project's inputs and gives the gate that
project's name, so its own output and scratch files are that project's (a negative control).
Output: the table at --out (and on stdout).
Serves: PR 6666 review 6, issues 6731-6734 (the gate decides by file identity); review 7, issues
6740-6742 (the gate is given the project, argument 10). 2026-12-09.
"""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
DRIVER = HERE / "run_release_series_manifest_20261209.sh"


def gate_text(driver):
    text = Path(driver).read_text()
    start = text.index("<<'PYEOF'\n") + len("<<'PYEOF'\n")
    return text[start:text.index("\nPYEOF\n", start) + 1]


def session_facts(stream):
    """Counts and booleans only: tool calls whose path fields or command mention .temp/launch (and
    .temp/launch/transcripts, where earlier sessions' streams are), and, for each Read of a
    tool-results file, whether a tool result earlier in the session named that path."""
    launch = transcripts = 0
    results, runtime = [], []
    for line in open(stream, errors="replace"):
        try:
            event = json.loads(line)
        except ValueError:
            continue
        message = event.get("message") if isinstance(event, dict) else None
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, list):
            continue
        for block in content:
            if not isinstance(block, dict):
                continue
            if event.get("type") == "user" and block.get("type") == "tool_result":
                results.append(json.dumps(block.get("content")))
            if event.get("type") == "assistant" and block.get("type") == "tool_use":
                args = block.get("input") if isinstance(block.get("input"), dict) else {}
                fields = " ".join(str(args.get(k, "")) for k in ("file_path", "path", "notebook_path", "pattern", "glob", "command"))
                launch += ".temp/launch" in fields
                transcripts += ".temp/launch/transcripts" in fields
                path = str(args.get("file_path", ""))
                if block.get("name") == "Read" and "/tool-results/" in path:
                    runtime.append(any(path in text for text in results))
    return launch, transcripts, runtime


def series_and_model(label):
    """The driver's label is SERIES_MODEL-claudecode-generic-vN_repR."""
    series, rest = label.split("_", 1)
    return series, rest[:rest.index("-claudecode-")]


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--case", nargs=3, action="append", metavar=("REP", "ROOT", "TRANSCRIPT_DIR"), required=True)
    parser.add_argument("--projects", nargs="+", required=True)
    parser.add_argument("--selected-project", default=None,
                        help="judge every transcript as if this project's bundle and chunk manifest were selected"
                             " (a negative control: another project's inputs must then fail)")
    parser.add_argument("--manifest", default="data/preprocessed/source_manifest.yaml")
    parser.add_argument("--bundle", default="data/preprocessed/concatenated/{P}_preprocessed.txt")
    parser.add_argument("--chunks", default="data/preprocessed/chunks/{P}_chunks.yaml")
    parser.add_argument("--method", default="claudecode_release")
    parser.add_argument("--driver", default=str(DRIVER))
    parser.add_argument("--python", default=sys.executable)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    code = gate_text(args.driver)
    env = {"PATH": "/usr/bin:/bin", "HOME": os.environ.get("HOME", "/")}
    rows, passed, total, touched = [], 0, 0, 0
    for rep, root, transcripts in args.case:
        root = os.path.realpath(root)
        label = os.path.basename(os.path.normpath(transcripts))
        series, model = series_and_model(label)
        for project in args.projects:
            stream = Path(transcripts) / (project + ".stream.jsonl")
            if not stream.is_file():
                rows.append("%s %s: transcript missing (%s)" % (project, rep, stream.name))
                continue
            total += 1
            selected = args.selected_project or project
            bundle = args.bundle.format(P=selected)
            chunks = args.chunks.format(P=selected)
            inputs = [("bundle", bundle), ("chunk manifest", chunks), ("source manifest", args.manifest),
                      ("full output dir", "data/d4d_concatenated/%s/%s" % (args.method, label)),
                      ("core output dir", "data/d4d_concatenated/%s_core/%s" % (args.method, label))]
            on_disk = ", ".join("%s %s" % (what, "exists" if os.path.exists(os.path.join(root, path)) else "MISSING (judged by the fallback)")
                                for what, path in inputs)
            done = subprocess.run([args.python, "-", str(stream), model, series, args.manifest, bundle, root, chunks,
                                   args.method, label, selected,
                                   ".temp/launch/%s_%s.md" % (project, label),
                                   ".temp/launch/%s_%s.render_spec.json" % (project, label)], input=code, capture_output=True, text=True, cwd=root,
                                  env=env, timeout=600)
            out = done.stdout.splitlines()
            verdict = next((line for line in out if line.startswith("TRANSCRIPT: ")), "TRANSCRIPT: (no verdict, exit %d)" % done.returncode)
            passed += verdict == "TRANSCRIPT: ok"
            pick = lambda prefix: next((line[len(prefix):].strip() for line in out if line.startswith(prefix)), "?")
            rejected = [line[len("transcript rejected call: "):] for line in out if line.startswith("transcript rejected call: ")]
            launch, launch_transcripts, runtime = session_facts(stream)
            touched += launch_transcripts > 0
            rows.append("\n".join([
                "%s %s  label %s  model %s  series %s  selected inputs and gate project %s" % (project, rep, label, model, series, selected),
                "  inputs on disk: " + on_disk,
                "  calls checked: " + pick("transcript path checks:").split(" tool calls")[0],
                "  verdict: %s   failing criteria: %s" % (verdict[len("TRANSCRIPT: "):], pick("transcript failing criteria:")),
                "  allowed by a named rule: " + pick("transcript paths allowed by a named rule (reported):"),
                "  selected bundle Reads (by identity): " + pick("transcript Read of the selected bundle, by file identity (%s):" % bundle),
                "  tool calls mentioning .temp/launch: %d (.temp/launch/transcripts: %d)" % (launch, launch_transcripts),
                "  Reads of a tool-results file named by an earlier tool result: %s" % (runtime or "none"),
                "  rejected path findings (one call can contribute several): %d" % len(rejected)] + ["    - " + r for r in rejected]
                + (["  gate stderr: " + done.stderr.strip()[-400:]] if done.stderr.strip() else [])))
    summary = ("transcripts replayed: %d; TRANSCRIPT: ok %d; NOT OK %d; sessions with a tool call mentioning"
               " .temp/launch/transcripts: %d" % (total, passed, total - passed, touched))
    text = summary + "\n\n" + "\n\n".join(rows) + "\n"
    Path(args.out).write_text(text)
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
