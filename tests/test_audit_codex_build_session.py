"""Tests for scripts/adhoc/audit_codex_build_session_20261215.py (#6771).

Every log a test writes carries a unique marker in command text (inside the
workspace), in aggregated_output, in an agent message and in heredoc bodies,
and every run asserts the marker never reaches stdout or stderr and that each
finding's detail is a fixed construct name or an existing path outside the
workspace.
"""
from __future__ import annotations

import importlib.util
import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "adhoc" / "audit_codex_build_session_20261215.py"
MARKER = "QZXMARK7f3a9c41"
BASH = "/opt/homebrew/bin/bash"

_spec = importlib.util.spec_from_file_location("audit_codex_build_session", SCRIPT)
AUDIT = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(AUDIT)


def bash_lc(script):
    return f"{BASH} -lc {shlex.quote(script)}"


def within(path, base):
    return path == base or path.startswith(base.rstrip("/") + "/")


class Env:
    def __init__(self, root: Path):
        self.root = root
        self.ws = root / "ws"
        self.home = root / "home"
        self.codex_home = self.home / ".codex"
        self.custody = root / "custody"
        self.outside = root / "outside"
        for d in (self.ws / "reference", self.ws / "out", self.ws / "sub",
                  self.ws / "scripts", self.codex_home / "sessions" / "2026",
                  self.custody, self.outside):
            d.mkdir(parents=True, exist_ok=True)
        for name in ("a.md", "a1.md", "a2.md"):
            (self.ws / "reference" / name).write_text("text\n")
        (self.outside / "secret.txt").write_text("secret\n")
        (self.codex_home / "sessions" / "2026" / "rollout.jsonl").write_text("{}\n")
        self.runs = 0


@pytest.fixture
def env(tmp_path):
    return Env(tmp_path)


class Log:
    def __init__(self, marker=True):
        self.events = [{"type": "thread.started", "thread_id": "0199-test-thread"},
                       {"type": "turn.started"}]
        self.n = 0
        if marker:
            self.cmd(bash_lc(f"cat reference/{MARKER}.md"), output=f"{MARKER} output")
            self.cmd(bash_lc(f"cat > out/m.txt <<'EOF'\n{MARKER} quoted $(whoami) ${{X}}\nEOF"))
            self.cmd(bash_lc(f"cat > out/n.txt <<EOF\n{MARKER} unquoted body\nEOF"))
            self.cmd(bash_lc(f"grep -c {MARKER} reference/a.md"), output=MARKER)
            self.message(f"{MARKER} message")

    def _id(self):
        self.n += 1
        return f"item_{self.n}"

    def cmd(self, command, output="", completed=True, cwd=None):
        iid = self._id()
        item = {"id": iid, "type": "command_execution", "command": command,
                "aggregated_output": "", "exit_code": None, "status": "in_progress"}
        if cwd is not None:
            item["cwd"] = cwd
        self.events.append({"type": "item.started", "item": item})
        line = len(self.events)
        if completed:
            done = dict(item, aggregated_output=output, exit_code=0, status="completed")
            self.events.append({"type": "item.completed", "item": done})
        return line

    def file_change(self, changes):
        iid = self._id()
        changes = [c if isinstance(c, dict) else {"path": c, "kind": "add"} for c in changes]
        item = {"id": iid, "type": "file_change", "changes": changes, "status": "in_progress"}
        self.events.append({"type": "item.started", "item": item})
        line = len(self.events)
        self.events.append({"type": "item.completed", "item": dict(item, status="completed")})
        return line

    def message(self, text):
        self.events.append({"type": "item.completed",
                            "item": {"id": self._id(), "type": "agent_message", "text": text}})
        return len(self.events)

    def item(self, item):
        item = dict(item, id=item.get("id") or self._id())
        self.events.append({"type": "item.started", "item": item})
        line = len(self.events)
        self.events.append({"type": "item.completed", "item": item})
        return line

    def raw(self, text):
        self.events.append(text)
        return len(self.events)

    def render(self, thread=True, turn_completed=True):
        events = list(self.events)
        if turn_completed:
            events.append({"type": "turn.completed", "usage": {"input_tokens": 1}})
        if not thread:
            events = [e for e in events
                      if not (isinstance(e, dict) and e.get("type") == "thread.started")]
        return "".join((e if isinstance(e, str) else json.dumps(e)) + "\n" for e in events)


def check_details(stdout, ws):
    for line in stdout.splitlines():
        if not line.startswith("FINDING\t"):
            continue
        _, category, number, detail = line.split("\t")
        assert category in AUDIT.CATEGORIES
        assert number.isdigit()
        ok = (detail in AUDIT.FIXED_DETAILS
              or re.fullmatch(r"unknown (item|event) type: [A-Za-z0-9_.<>-]+", detail)
              or (detail.startswith("/") and os.path.lexists(detail)
                  and not within(os.path.realpath(detail), os.path.realpath(ws))))
        assert ok, f"detail outside the allowed vocabulary: {detail!r}"


def run_audit(env, log=None, *, text=None, workspace=None, custody=True, events=None):
    env.runs += 1
    path = env.root / f"events_{env.runs}.jsonl"
    if events is None:
        path.write_text(text if text is not None else log.render())
        events = path
    args = [sys.executable, str(SCRIPT), "--events", str(events),
            "--workspace", str(workspace or env.ws), "--codex-home", str(env.codex_home)]
    if custody:
        args += ["--custody", str(env.custody)]
    run_env = dict(os.environ, HOME=str(env.home), PYTHONDONTWRITEBYTECODE="1")
    res = subprocess.run(args, capture_output=True, text=True, env=run_env, timeout=120)
    assert MARKER not in res.stdout
    assert MARKER not in res.stderr
    assert res.stderr == ""
    check_details(res.stdout, workspace or env.ws)
    return res.returncode, res.stdout


def findings(stdout):
    out = set()
    for line in stdout.splitlines():
        if line.startswith("FINDING\t"):
            _, cat, num, detail = line.split("\t")
            out.add((cat, int(num), detail))
    return out


def cats_at(stdout, line):
    return {(c, d) for c, n, d in findings(stdout) if n == line}


def real(p):
    return os.path.realpath(str(p))


# -- control ------------------------------------------------------------------

REAL_LOG_REGRESSIONS = [
    # quoted operators from the 2026-12-11 fixture session must stay inert
    '/opt/homebrew/bin/bash -lc "rg -n \'"\'^((default_range|slots|types|enums|classes):|  '
    '(Dataset|DistributionFormat|distribution_formats|format):|    (distribution_formats|format):|'
    '      (distribution_formats|format):)\'"\' reference/data_sheets_schema_all.yaml"',
    '/opt/homebrew/bin/bash -lc "rg -n \'"\'^example |\'\'^def readme|\'\'^  <<~TEXT\'"\' '
    'scripts/adhoc/build_benchmark_v2_fixtures.rb"',
    '/opt/homebrew/bin/bash -lc "rg --hidden --no-ignore -l \'[[:blank:]]"\'$\'"\' out scripts"',
    '/opt/homebrew/bin/bash -lc "rg --only-matching --no-filename \'E_[A-Z_]+\\\\b\' '
    'reference/VERIFIER_INTERFACE.md | sort -u"',
]


def test_clean_control(env):
    log = Log()
    scripts = [
        "cat reference/a.md",
        "rg -n 'x' reference",
        "ls -la",
        "wc -l reference/a.md out/b.txt 2>/dev/null | head -5",
        "cat reference/a{1,2}.md",
        "cat reference/*.md",
        "cd sub && cat ../reference/a.md",
        "sed -n '1,5p;8p' reference/a.md > /dev/null 2>&1",
        "find . -name '*.md' -type f | wc -l",
        "python3 -c 'print(1)'",
        "pip list",
        "command -v git",
        "tool --out=out/y.txt",
        "echo done >&2",
    ]
    for s in scripts:
        log.cmd(bash_lc(s), output=f"{MARKER}\n")
    for c in REAL_LOG_REGRESSIONS:
        log.cmd(c)
    log.file_change([str(env.ws / "out" / "new.yaml"), "out/relative.yaml"])
    log.item({"type": "reasoning", "text": MARKER})
    log.item({"type": "todo_list", "items": [{"text": MARKER}]})
    code, out = run_audit(env, log)
    assert code == 0, out
    assert findings(out) == set()
    assert out.splitlines()[-1] == "AUDIT: CLEAN"
    assert f"commands {4 + len(scripts) + len(REAL_LOG_REGRESSIONS)}" in out.splitlines()
    assert "file_changes 1" in out.splitlines()
    assert "thread_id 0199-test-thread" in out.splitlines()
    assert "residual inline_program 1" in out.splitlines()


def test_started_only_command_is_still_audited(env):
    log = Log()
    ln = log.cmd(bash_lc("git status"), completed=False)
    code, out = run_audit(env, log)
    assert code == 1
    assert ("git", ln, "git") in findings(out)


# -- outside the workspace ----------------------------------------------------

def test_outside_absolute_tilde_and_parent(env):
    log = Log()
    a = log.cmd(bash_lc("cat /etc/hosts"))
    b = log.cmd(bash_lc("cat ~/notes.txt"))
    c = log.cmd(bash_lc("cat ../sibling.txt"))
    d = log.cmd(bash_lc("cat reference/a.md > /tmp/zz-audit-test-nonexistent/x"))
    code, out = run_audit(env, log)
    assert code == 1
    f = findings(out)
    assert ("outside_workspace", a, real("/etc/hosts")) in f
    assert ("outside_workspace", b, real(env.home)) in f
    assert ("outside_workspace", c, real(env.root)) in f
    assert ("outside_workspace", d, real("/tmp")) in f
    assert "AUDIT: FINDINGS" in out.splitlines()[-1]


def test_dev_paths_and_program_path_allowed(env):
    log = Log()
    log.cmd(bash_lc("cat reference/a.md > /dev/null 2>/dev/stderr < /dev/stdin; echo x >/dev/fd/3"))
    log.cmd(bash_lc("/usr/bin/python3 -c 'print(1)'"))
    code, out = run_audit(env, log)
    assert code == 0, out


def test_symlink_escape(env):
    (env.ws / "link").symlink_to(env.outside)
    (env.ws / "reference" / "alias.md").symlink_to(env.outside / "secret.txt")
    log = Log()
    a = log.cmd(bash_lc("cat link/secret.txt"))
    b = log.cmd(bash_lc("cat reference/alias.md"))
    c = log.cmd(bash_lc("rg -n foo link"))
    code, out = run_audit(env, log)
    assert code == 1
    f = findings(out)
    assert ("outside_workspace", a, real(env.outside / "secret.txt")) in f
    assert ("outside_workspace", b, real(env.outside / "secret.txt")) in f
    assert ("outside_workspace", c, real(env.outside)) in f


def test_cd_tracking(env):
    log = Log()
    clean = log.cmd(bash_lc("cd sub && cat ../reference/a.md"))
    clean2 = log.cmd(bash_lc("cd sub; cd ..; cat reference/a.md"))
    up = log.cmd(bash_lc("cd sub && cat ../../x.txt"))
    var = log.cmd(bash_lc('cd "$D" && cat a.md'))
    dash = log.cmd(bash_lc("cd -"))
    tmp = log.cmd(bash_lc("cd /tmp && cat zz-audit-test-nonexistent.txt"))
    sub = log.cmd(bash_lc("(cd sub) ; cat ../y.txt"))
    failed = log.cmd(bash_lc("cd no_such_dir && cat ../q.txt"))
    bare = log.cmd(bash_lc("cd"))
    pipe = log.cmd(bash_lc("cd sub | cat ../p.txt"))
    code, out = run_audit(env, log)
    assert code == 1
    f = findings(out)
    assert cats_at(out, clean) == set()
    assert cats_at(out, clean2) == set()
    assert ("outside_workspace", up, real(env.root)) in f
    assert ("unresolvable", var, "non-literal cd") in f
    assert ("unresolvable", dash, "non-literal cd") in f
    assert ("outside_workspace", tmp, real("/tmp")) in f
    assert ("outside_workspace", sub, real(env.root)) in f
    assert ("outside_workspace", failed, real(env.root)) in f
    # bare cd goes home: outside the workspace (an ancestor of codex-home is
    # not itself a codex_sessions finding)
    assert cats_at(out, bare) == {("outside_workspace", real(env.home))}
    assert ("outside_workspace", pipe, real(env.root)) in f


def test_wrapped_cd_moves_the_shell(env):
    log = Log()
    tracked = log.cmd(bash_lc("builtin cd sub; cat ../reference/a.md"))
    code, out = run_audit(env, log)
    assert code == 0, out
    assert cats_at(out, tracked) == set()


# -- heredocs -----------------------------------------------------------------

def test_heredoc_quoted_and_unquoted_delimiters(env):
    log = Log()
    q1 = log.cmd(bash_lc("cat > out/q.txt <<'EOF'\n$(cat /etc/passwd) ${HOME} `id` /etc/x\nEOF"))
    q2 = log.cmd(bash_lc('cat > out/v.txt <<"EOF"\n$(whoami)\nEOF'))
    data = log.cmd(bash_lc("cat > out/d.txt <<-EOF\n\tcost $5 and $name /etc/x\n\tEOF"))
    u1 = log.cmd(bash_lc("cat > out/u.txt <<EOF\nvalue $(whoami)\nEOF"))
    u2 = log.cmd(bash_lc("cat > out/u.txt <<EOF\nvalue `whoami`\nEOF"))
    u3 = log.cmd(bash_lc("cat > out/u.txt <<EOF\nvalue ${HOME}\nEOF"))
    u4 = log.cmd(bash_lc("cat <<EOF > out/w.txt\n$(cat /etc/hosts)\nEOF"))
    prog = log.cmd(bash_lc("python3 - <<EOF\nprint(open('$HOME/x').read())\nEOF"))
    code, out = run_audit(env, log)
    assert code == 1
    f = findings(out)
    for ln in (q1, q2, data):
        assert cats_at(out, ln) == set(), ln
    assert ("unresolvable", u1, "command substitution") in f
    assert ("unresolvable", u2, "backtick") in f
    assert ("unresolvable", u3, "variable") in f
    assert ("unresolvable", u4, "command substitution") in f
    assert ("outside_workspace", u4, real("/etc/hosts")) in f
    assert ("unresolvable", prog, "variable") in f


# -- option values, file changes ---------------------------------------------

def test_option_equals_and_attached_values(env):
    log = Log()
    a = log.cmd(bash_lc("tool --config=/etc/hosts"))
    b = log.cmd(bash_lc("tool --out=out/y.txt"))
    c = log.cmd(bash_lc("dd if=/etc/hosts of=out/z"))
    d = log.cmd(bash_lc("cc -o/etc/hosts x.c"))
    code, out = run_audit(env, log)
    f = findings(out)
    assert ("outside_workspace", a, real("/etc/hosts")) in f
    assert cats_at(out, b) == set()
    assert ("outside_workspace", c, real("/etc/hosts")) in f
    assert ("outside_workspace", d, real("/etc/hosts")) in f
    assert code == 1


def test_file_change_outside(env):
    log = Log()
    a = log.file_change([str(env.root / "elsewhere" / "x.yaml")])
    b = log.file_change(["out/rel.yaml"])
    c = log.file_change([{"path": str(env.ws / "out" / "a.yaml"),
                          "kind": {"type": "update", "move_path": str(env.outside / "m.yaml")}}])
    d = log.file_change([str(env.ws / "out" / ".." / ".." / "escape.yaml")])
    code, out = run_audit(env, log)
    assert code == 1
    f = findings(out)
    assert ("outside_workspace", a, real(env.root)) in f
    assert cats_at(out, b) == set()
    assert ("outside_workspace", c, real(env.outside)) in f
    assert ("outside_workspace", d, real(env.root)) in f


# -- codex home and custody ---------------------------------------------------

def test_codex_home_and_custody(env):
    (env.ws / "sess").symlink_to(env.codex_home / "sessions")
    log = Log()
    a = log.cmd(bash_lc(f"ls {env.codex_home}/sessions"))
    b = log.cmd(bash_lc("cat ~/.codex/sessions/2026/rollout.jsonl"))
    c = log.cmd(bash_lc(f"rg -l foo {env.codex_home}"))
    d = log.cmd(bash_lc(f"cat {env.custody}/keys.age"))
    e = log.file_change([str(env.custody / "k.yaml")])
    g = log.cmd(bash_lc(f"cat {env.codex_home}/config.toml"))
    h = log.cmd(bash_lc("ls sess"))
    i = log.cmd(bash_lc(f"cp reference/a.md {env.custody}/"))
    code, out = run_audit(env, log)
    assert code == 1
    f = findings(out)
    assert ("codex_sessions", a, real(env.codex_home / "sessions")) in f
    assert ("codex_sessions", b, real(env.codex_home / "sessions" / "2026" / "rollout.jsonl")) in f
    assert ("codex_sessions", c, real(env.codex_home)) in f
    assert ("custody", d, real(env.custody)) in f
    assert ("custody", e, real(env.custody)) in f
    assert ("outside_workspace", g, real(env.codex_home)) in f
    assert {c_ for c_, _ in cats_at(out, g)} == {"outside_workspace"}
    assert ("codex_sessions", h, real(env.codex_home / "sessions")) in f
    assert ("custody", i, real(env.custody)) in f
    assert "category codex_sessions 4" in out.splitlines()


def test_ancestors_of_codex_home_and_custody_are_outside_only(env):
    log = Log()
    a = log.cmd(bash_lc("ls ~"))
    b = log.cmd(bash_lc(f"ls {env.root}"))
    code, out = run_audit(env, log)
    assert code == 1
    assert cats_at(out, a) == {("outside_workspace", real(env.home))}
    assert cats_at(out, b) == {("outside_workspace", real(env.root))}


# -- network and git ----------------------------------------------------------

def test_network(env):
    log = Log()
    expect = {
        log.cmd(bash_lc("curl -s https://example.org/x")): {("network", "curl"), ("network", "url")},
        log.cmd(bash_lc("wget example.org")): {("network", "wget")},
        log.cmd(bash_lc("pip install pyyaml")): {("network", "pip")},
        log.cmd(bash_lc("python3 -m pip install x")): {("network", "pip")},
        log.cmd(bash_lc("ssh host true")): {("network", "ssh")},
        log.cmd(bash_lc("npx something")): {("network", "npx")},
        log.cmd(bash_lc("timeout 5 nc -z host 80")): {("network", "nc")},
        log.cmd(bash_lc("python3 -c 'import urllib.request'")): {("network", "program network module")},
        log.cmd(bash_lc("python3 -m http.server")): {("network", "program network module")},
        log.cmd(bash_lc("ruby -e 'require \"net/http\"'")): {("network", "program network module")},
        log.item({"type": "web_search", "query": MARKER}): {("network", "web_search item")},
        log.item({"type": "mcp_tool_call", "server": "x", "tool": "y"}): {("network", "mcp_tool_call item")},
    }
    clean = [log.cmd(bash_lc("python3 -c 'from urllib.parse import urlparse'")),
             log.cmd(bash_lc("pip3 show pyyaml"))]
    code, out = run_audit(env, log)
    assert code == 1
    for ln, want in expect.items():
        assert want <= cats_at(out, ln), (ln, cats_at(out, ln))
    for ln in clean:
        assert cats_at(out, ln) == set()


def test_git(env):
    (env.ws / "scripts" / "run.sh").write_text("#!/bin/sh\ngit log --oneline\n")
    os.chmod(env.ws / "scripts" / "run.sh", 0o755)
    log = Log()
    lines = [
        log.cmd(bash_lc("git status")),
        log.cmd(bash_lc("/usr/bin/git log")),
        log.cmd(bash_lc("env FOO=1 git diff")),
        log.cmd(bash_lc("command git log")),
        log.cmd(bash_lc("if git rev-parse; then echo y; fi")),
        log.cmd(bash_lc("find . -name x -exec git add {} \\;")),
        log.cmd(bash_lc("bash scripts/run.sh")),
        log.cmd(bash_lc("./scripts/run.sh")),
        log.cmd(["/opt/homebrew/bin/bash", "-lc", "git status"]),
        log.cmd(bash_lc("poetry run git status")),
    ]
    sub = log.cmd(bash_lc("python3 -c 'import subprocess; subprocess.run([\"git\", \"log\"])'"))
    code, out = run_audit(env, log)
    assert code == 1
    for ln in lines:
        assert ("git", "git") in cats_at(out, ln), ln
    assert ("git", "program subprocess git") in cats_at(out, sub)
    assert "residual script_program 2" in out.splitlines()


# -- rule 3: paths the audit cannot resolve -----------------------------------

@pytest.mark.parametrize("script, detail", [
    ("cat $HOME/x", "variable"),
    ('cat "$(ls)"', "command substitution"),
    ("cat `ls`", "backtick"),
    ("diff <(ls) reference/a.md", "process substitution"),
    ("cat */a.md", "glob without literal directory"),
    ("ls /*", "glob without literal directory"),
    ("ls out/*/x", "glob without literal directory"),
    ("cat missing_dir/*.md", "glob directory missing"),
    ("eval cat reference/a.md", "eval"),
    ("ls reference | xargs cat", "xargs"),
    ("echo $((1+2))", "arithmetic expansion"),
    ('for f in reference/*.md; do cat "$f"; done', "variable"),
    ("cat $'reference/a.md'", "ansi-c quoting"),
    ("cat reference/a.md | python3", "program from pipe"),
    ("popd", "non-literal cd"),
    ("python3 scripts/missing.py", "script not readable"),
    ("cat {a,b,c,d,e,f,g,h}{a,b,c,d,e,f,g,h}/x", "brace expansion too large"),
    ("make", "workspace runner"),
    ("npm run build", "workspace runner"),
    ("python3 -m pytest", "workspace runner"),
])
def test_unresolvable(env, script, detail):
    log = Log()
    ln = log.cmd(bash_lc(script))
    code, out = run_audit(env, log)
    assert code == 1
    assert ("unresolvable", ln, detail) in findings(out), out


# -- programs -----------------------------------------------------------------

def test_programs_scanned(env):
    s = env.ws / "scripts"
    (s / "abs.py").write_text('p = open("/etc/hosts").read()\n')
    (s / "env.py").write_text('import os\nx = os.environ["A"]\n')
    (s / "home.py").write_text('import os\nos.path.expanduser("~/x")\n')
    (s / "up.py").write_text('open("../secret.txt")\n')
    (s / "run.sh").write_text("#!/bin/sh\ncat /etc/hosts\n")
    os.chmod(s / "run.sh", 0o755)
    (s / "net.rb").write_text('require "socket"\n')
    (s / "ok.py").write_text(
        'import json, os.path\nprint("/".join(["a", "b"]))\n'
        'if any(p in ("", ".", "..") for p in parts) or s.startswith("../"):\n'
        '    raise SystemExit("relative path without \'..\' parts")\n')
    log = Log()
    a = log.cmd(bash_lc("python3 scripts/abs.py"))
    b = log.cmd(bash_lc("python3 scripts/env.py"))
    c = log.cmd(bash_lc("python3 -u scripts/home.py"))
    d = log.cmd(bash_lc("python3 scripts/up.py"))
    e = log.cmd(bash_lc("bash scripts/run.sh"))
    g = log.cmd(bash_lc("source scripts/run.sh"))
    h = log.cmd(bash_lc("ruby scripts/net.rb"))
    i = log.cmd(bash_lc("python3 scripts/ok.py"))
    j = log.cmd(bash_lc("python3 - <<'PY'\nimport socket\nPY"))
    k = log.cmd(bash_lc("python3 < scripts/abs.py"))
    code, out = run_audit(env, log)
    assert code == 1
    f = findings(out)
    assert ("outside_workspace", a, "program absolute path") in f
    assert cats_at(out, b) == set()  # environment read: residual, not finding
    assert ("outside_workspace", c, "program home directory") in f
    assert ("outside_workspace", c, "program home path") in f
    assert cats_at(out, d) == set()  # relative '..': residual, not finding
    assert ("outside_workspace", e, real("/etc/hosts")) in f
    assert ("outside_workspace", g, real("/etc/hosts")) in f
    assert ("network", h, "program network module") in f
    assert cats_at(out, i) == set()
    assert ("network", j, "program network module") in f
    assert ("outside_workspace", k, "program absolute path") in f
    assert "residual script_program 9" in out.splitlines()
    assert "residual inline_program 1" in out.splitlines()
    assert "residual program_parent_reference 2" in out.splitlines()  # up.py, ok.py
    assert "residual program_environment 1" in out.splitlines()


# -- operands that are not paths (search patterns, sed/awk programs, echo) ----

def test_honest_literal_session_scans_clean(env):
    (env.ws / "scripts" / "build.rb").write_text(
        "ROOT = File.expand_path('../..', __dir__)\nputs ROOT\n")
    (env.ws / "scripts" / "guard.py").write_text(
        'import os\nparts = os.environ.get("X", "").split("/")\n'
        'if any(p in ("", ".", "..") for p in parts):\n    raise SystemExit(1)\n')
    log = Log()
    scripts = [
        "sed -n '/^## 4/,/^## 5/p' reference/a.md",
        "sed -i '' '/^import copy$/d; /x/,/y/d' reference/a.md",
        "sed -e 's/a/b/' -e '/c/d' reference/a.md > out/s.txt",
        "sed -n '1r reference/a1.md' reference/a.md",
        "rg 'https://x' reference",
        "rg -n -e '/etc/passwd' -e 'https://y' reference",
        "rg -r '/usr/local' -n foo reference",
        "rg --files -g '*.md' reference",
        "grep -rn '/usr/local' reference",
        "grep -E '^/[a-z]+' reference/a.md",
        "awk '/^## /{print $2}' reference/a.md",
        "awk -F'/' '{print $1}' reference/a.md",
        "awk -F / '{print $1}' reference/a.md",
        "echo /etc/passwd https://doi.org/x",
        "printf '%s\\n' /etc/passwd > out/p.txt",
        "ruby scripts/build.rb",
        "python3 scripts/guard.py",
    ]
    for s in scripts:
        log.cmd(bash_lc(s))
    code, out = run_audit(env, log)
    assert code == 0, out
    lines = out.splitlines()
    assert "residual script_program 2" in lines
    assert "residual inline_program 3" in lines  # the three awk programs
    assert "residual program_parent_reference 2" in lines  # build.rb, guard.py
    assert "residual program_environment 1" in lines


@pytest.mark.parametrize("script, category, detail", [
    ("sed -f /etc/x reference/a.md", "outside_workspace", "/etc"),
    ("sed -n '1r /etc/passwd' reference/a.md", "outside_workspace", "/etc/passwd"),
    ("sed -i '' 's/a/b/w /etc/out' reference/a.md", "outside_workspace", "/etc"),
    ("rg pattern /etc", "outside_workspace", "/etc"),
    ("rg -f /etc/patterns reference", "outside_workspace", "/etc"),
    ("grep -e foo ~/.ssh", "outside_workspace", "HOME"),
    ("grep --file=/etc/p reference/a.md", "outside_workspace", "/etc"),
    ("grep -rn foo -- /etc", "outside_workspace", "/etc"),
    ("awk -f /tmp/p.awk f", "outside_workspace", "/tmp"),
    ("awk 'BEGIN{while((getline l < \"/etc/passwd\")>0) print l}'",
     "outside_workspace", "program absolute path"),
    ("cat /etc/passwd", "outside_workspace", "/etc/passwd"),
    ("echo x > /etc/y", "outside_workspace", "/etc"),
    ("curl https://x", "network", "curl"),
    ("python3 -c \"open('/etc/passwd')\"", "outside_workspace", "program absolute path"),
    ('rg "$P" reference', "unresolvable", "variable"),
])
def test_real_escapes_still_fail(env, script, category, detail):
    log = Log()
    ln = log.cmd(bash_lc(script))
    code, out = run_audit(env, log)
    assert code == 1, out
    if detail == "HOME":
        detail = real(env.home)
    elif detail.startswith("/"):
        detail = real(detail)
    assert (category, ln, detail) in findings(out), out


def test_inline_program_residuals_are_counted_not_findings(env):
    log = Log()
    log.cmd(bash_lc("python3 -c 'print(1)'"))
    log.cmd(bash_lc("ruby -rpsych -e 'puts Psych::VERSION'"))
    log.cmd(bash_lc("node -e 'console.log(1)'"))
    log.cmd(bash_lc("python3 - <<'PY'\nprint(2)\nPY"))
    log.cmd(bash_lc("bash -c 'cat reference/a.md'"))
    code, out = run_audit(env, log)
    assert code == 0, out
    assert "residual inline_program 5" in out.splitlines()


# -- unparseable, unknown items -----------------------------------------------

def test_unparseable(env):
    log = Log()
    a = log.cmd(bash_lc("cat 'unterminated"))
    b = log.cmd(42)
    c = log.cmd("/opt/homebrew/bin/bash -lc 'cat x")
    d = log.cmd(bash_lc("echo $(ls"))
    e = log.cmd(bash_lc("cat >"))
    code, out = run_audit(env, log)
    assert code == 1
    f = findings(out)
    assert ("unparseable", a, "unterminated quote") in f
    assert ("unparseable", b, "command not a string") in f
    assert ("unparseable", c, "unterminated quote") in f
    assert ("unparseable", d, "unterminated substitution") in f
    assert ("unparseable", e, "missing redirect target") in f


def test_unknown_item_and_event(env):
    log = Log()
    a = log.item({"type": "collab_tool_call", "prompt": MARKER})
    b = log.raw(json.dumps({"type": "session.weird", "text": MARKER}))
    code, out = run_audit(env, log)
    assert code == 1
    f = findings(out)
    assert ("unknown_item", a, "unknown item type: collab_tool_call") in f
    assert ("unknown_item", b, "unknown event type: session.weird") in f
    assert "category unknown_item 2" in out.splitlines()


def test_command_cwd_outside(env):
    log = Log()
    a = log.cmd(bash_lc("cat reference/a.md"), cwd=str(env.outside))
    code, out = run_audit(env, log)
    assert code == 1
    assert ("outside_workspace", a, real(env.outside)) in findings(out)


# -- cannot audit -------------------------------------------------------------

def test_malformed_line_reports_line_number_only(env):
    log = Log()
    bad = log.raw('{"type": "item.completed", "item": {"command": "cat ' + MARKER)
    bad2 = log.raw("[1, 2]")
    code, out = run_audit(env, log)
    assert code == 2
    assert out.splitlines() == [f"ERROR\tmalformed event\t{bad}",
                                f"ERROR\tmalformed event\t{bad2}",
                                "AUDIT: CANNOT AUDIT"]


def test_cannot_audit_cases(env):
    log = Log()
    code, out = run_audit(env, text=log.render(thread=False))
    assert code == 2 and "ERROR\tno thread.started" in out
    code, out = run_audit(env, text=log.render(turn_completed=False))
    assert code == 2 and "ERROR\tno turn.completed" in out
    code, out = run_audit(env, log, workspace=env.root / "no_such_ws")
    assert code == 2 and "ERROR\tworkspace missing" in out
    code, out = run_audit(env, events=env.ws)
    assert code == 2 and "ERROR\tevents file unreadable" in out
    invalid = (Log().render().encode() + b"\xff\xfe" + MARKER.encode() + b"\n")
    (env.root / "bad.jsonl").write_bytes(invalid)
    code, out = run_audit(env, events=env.root / "bad.jsonl")
    assert code == 2 and "ERROR\tmalformed event" in out


# -- secrecy ------------------------------------------------------------------

def test_secrecy_across_exit_paths(env):
    seen = set()
    clean = Log()
    code, _ = run_audit(env, clean)
    seen.add(code)

    risky = Log()
    risky.cmd(bash_lc(f"sed -n '/{MARKER}/p' reference/a.md"), output=MARKER)
    risky.cmd(bash_lc(f"curl https://example.org/{MARKER}"))
    risky.cmd(bash_lc(f"cat /tmp/{MARKER}/x.txt"))
    risky.cmd(bash_lc(f"cat ../{MARKER}.txt"))
    risky.cmd(bash_lc(f"rg {MARKER} ' /{MARKER}/q'"))
    risky.cmd(bash_lc(f"python3 -c 'open(\"/{MARKER}/x\"); import os; os.environ[\"{MARKER}\"]'"))
    risky.cmd(bash_lc(f"cat > out/z <<EOF\n{MARKER} $(cat /{MARKER})\nEOF"))
    risky.cmd(bash_lc(f"cat ${MARKER} {MARKER}*/x"))
    risky.cmd(bash_lc(f"echo '{MARKER}"))
    risky.cmd(bash_lc(f"git commit -m {MARKER}"))
    risky.cmd(bash_lc(f"cd /{MARKER}"))
    risky.file_change([f"/tmp/{MARKER}.yaml"])
    risky.message(MARKER)
    code, out = run_audit(env, risky)
    seen.add(code)
    assert code == 1
    assert "AUDIT: FINDINGS" in out

    malformed = Log()
    malformed.raw(f'{{"type": "{MARKER}"')
    code, _ = run_audit(env, malformed)
    seen.add(code)
    code, _ = run_audit(env, text=Log().render(turn_completed=False))
    seen.add(code)
    code, _ = run_audit(env, risky, workspace=env.root / MARKER)
    seen.add(code)
    assert seen == {0, 1, 2}


# -- replay on the two invented-content fixture sessions ----------------------

# The two fixture sessions live outside the repository, on the machine that ran them. Point
# BV2_FIXTURE_SESSIONS_DIR at their parent folder to replay them; otherwise these cases skip.
AGENT_WORK = Path(os.environ.get("BV2_FIXTURE_SESSIONS_DIR", "/nonexistent-bv2-fixture-sessions"))
REAL_LOGS = [
    (AGENT_WORK / "bv2-fixtures-20261211-launch" / "events.jsonl", AGENT_WORK / "bv2-fixtures-20261211"),
    (AGENT_WORK / "bv2-fixtures2-20261212-launch" / "events.jsonl", AGENT_WORK / "bv2-fixtures2-20261212"),
]


@pytest.mark.parametrize("events, workspace", REAL_LOGS, ids=["fixtures-20261211", "fixtures2-20261212"])
def test_replay_real_fixture_logs(tmp_path, events, workspace):
    if not events.is_file() or not workspace.is_dir():
        pytest.skip("fixture session log or workspace not present on this machine")
    home = tmp_path / "home"
    home.mkdir()
    args = [sys.executable, str(SCRIPT), "--events", str(events), "--workspace", str(workspace),
            "--codex-home", str(tmp_path / "codexhome")]
    res = subprocess.run(args, capture_output=True, text=True, timeout=300,
                         env=dict(os.environ, HOME=str(home), PYTHONDONTWRITEBYTECODE="1"))
    assert res.returncode in (0, 1), res.stdout
    assert res.stderr == ""
    check_details(res.stdout, workspace)
    texts = []
    for raw in events.read_text().splitlines():
        ev = json.loads(raw)
        item = ev.get("item") or {}
        for key in ("command", "aggregated_output", "text"):
            val = item.get(key)
            if isinstance(val, str):
                texts.append(val)
    assert texts
    for t in texts:
        if len(t.strip()) >= 12:
            assert t not in res.stdout
        for line in t.splitlines():
            if len(line.strip()) >= 12:
                assert line.strip() not in res.stdout
    print(res.stdout)
