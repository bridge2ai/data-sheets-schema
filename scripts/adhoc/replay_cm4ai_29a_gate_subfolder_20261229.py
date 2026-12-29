#!/usr/bin/env python3
"""Replay the driver's transcript gate over CM4AI 2026-12-29a rep1 with and without the scratch folder that session removed.
Purpose: show whether the gate rejects .temp/run/ when the folder is still on disk. The gate judges a Bash word only if the
path exists when it runs. Root is a scratch clone, so the sentences about paths outside the worktree are expected and left out.
Inputs: argv[1] launch checkout (its transcript is read, nothing is written there), argv[2] scratch clone at the launch commit
without a .temp/run/ folder; the folder and a stand-in file are made in the clone between the two passes.
Outputs: stdout, the rejected findings that name .temp/. Serves: issue 7248, series 2026-12-29a. Date: 2026-12-29."""
import subprocess, sys, os
from pathlib import Path
run, clone = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
driver = (clone / "scripts/adhoc/run_release_series_manifest_20261209.sh").read_text()
a = driver.index("<<'PYEOF'\n") + len("<<'PYEOF'\n"); code = driver[a:driver.index("\nPYEOF\n", a) + 1]
label = "2026-12-29a_claude-fable-5-2-claudecode-generic-v9_rep1"
def gate():
    r = subprocess.run([sys.executable, "-", str(run / ".temp/launch/transcripts" / label / "CM4AI.stream.jsonl"), "claude-fable-5-2", "2026-12-29a",
        "source_manifest_2026-12.yaml", "data/release_2026-12/CM4AI_preprocessed.txt", str(clone), "data/release_2026-12/CM4AI_preprocessed_chunks.yaml",
        "claudecode_release", label, "CM4AI", f".temp/launch/CM4AI_{label}.md", f".temp/launch/CM4AI_{label}.render_spec.json"],
        input=code, capture_output=True, text=True, cwd=clone, env={"PATH": "/usr/bin:/bin", "HOME": os.environ["HOME"], "PYTHONDONTWRITEBYTECODE": "1"})
    rej = [l for l in r.stdout.splitlines() if l.startswith("transcript rejected call: ")]
    temp = [l for l in rej if ".temp" in l]
    print(f"exit {r.returncode}; rejected findings {len(rej)}, naming .temp {len(temp)}; stderr {len(r.stderr)} chars")
    for l in temp: print("  ", l)
(clone / ".temp").mkdir(exist_ok=True)
if (clone / ".temp/run").exists() or clone == run: raise SystemExit("refused: give a scratch clone without .temp/run/")
print("folder absent:", not (clone / ".temp/run").exists()); gate()
(clone / ".temp/run").mkdir(); (clone / ".temp/run/playbook_view.md").write_text("x\n")
print("folder present:"); gate()
