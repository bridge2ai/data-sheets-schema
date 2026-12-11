# check_new_files_against_specificity_tokens_20261211.py
# Purpose: apply the generation-specificity scanner's own token patterns (tokens.yaml plus the imported neutrality
#   lists, via scan.load_tokens) to named files, including .md and .sh files outside the scanner's module scope.
# Inputs: repo root (worktree), then file paths. Output: hits per file on stdout, and a positive control.
# Serves: PR 6836 (structured-outputs investigation note); review issue 6858. Written 2026-12-11.
import sys, importlib.util
from pathlib import Path
root = Path(sys.argv[1])
spec = importlib.util.spec_from_file_location('scan', root / '.claude/skills/d4d-generation-specificity-audit/scan.py')
scan = importlib.util.module_from_spec(spec); sys.modules['scan'] = scan; spec.loader.exec_module(scan)
tokens = scan.load_tokens(root)
print('tokens loaded:', len(tokens))
# Positive control: the scanner's own token file must produce hits.
control = (root / '.claude/skills/d4d-generation-specificity-audit/tokens.yaml').read_text(encoding='utf-8')
print('positive control (tokens.yaml) distinct patterns hit:', sum(1 for t in tokens if t.regex.search(control)))
for f in sys.argv[2:]:
    text = Path(f).read_text(encoding='utf-8')
    hits = []
    for i, line in enumerate(text.splitlines(), 1):
        for ig in scan.IGNORE:  # the scanner ignores the matched span, not the whole line
            line = ig.sub(' ', line)
        for t in tokens:
            m = t.regex.search(line)
            if m: hits.append((i, t.category, m.group(0)))
    print(Path(f).name, 'hits:', hits)
