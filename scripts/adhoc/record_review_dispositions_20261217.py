#!/usr/bin/env python3
"""Record review dispositions from a proposals file with `d4d review disposition`.

Purpose: apply a reviewer's proposed dispositions (retain or amend) to one record's review
  findings, one `d4d review disposition` call per entry, without printing note text or
  record values (the lead stays blind to record content).
Inputs: argv[1] a proposals YAML with keys label, project, method and proposals (a list of
  {item, rule, disposition, note} and, for amend, {path, replace, with}); --execute to write
  (default: the command's own dry run). Run from the checkout root, with the d4d command as
  argv[2] (default: .venv/bin/d4d).
Outputs: the command's effects (the record's provenance `dispositions` block); on stdout one
  line per entry: item, disposition, exit status, and the number of output lines.
Serves: PR 7012, Voice Pediatric 2026-12-16q rep1's four review findings (watcher-relayed owner
  intent of 2026-12-17: record each answer in the data PR). Date: 2026-12-17.
"""
import subprocess, sys
import yaml

args = [a for a in sys.argv[1:] if a != "--execute"]
execute = "--execute" in sys.argv[1:]
doc = yaml.safe_load(open(args[0], encoding="utf-8"))
d4d = args[1] if len(args) > 1 else ".venv/bin/d4d"
status = 0
for e in doc["proposals"]:
    cmd = [d4d, "review", "disposition", "--method", doc["method"], "--label", doc["label"],
           "--project", doc["project"], "--item", e["item"], "--disposition", e["disposition"],
           "--note", e["note"]]
    if e["disposition"] == "amend":
        cmd += ["--path", e["path"], "--replace", e["replace"], "--with", e["with"]]
    if execute:
        cmd.append("--execute")
    r = subprocess.run(cmd, capture_output=True, text=True)
    print(f"{e['item']}\t{e['disposition']}\texit={r.returncode}\tlines={len((r.stdout + r.stderr).splitlines())}")
    status = status or r.returncode
sys.exit(status)
