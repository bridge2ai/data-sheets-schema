#!/usr/bin/env python3
# Purpose: audit the machine-readable event log of a blind Codex key-builder or
#   key-reviewer session for the custody and blindness findings the benchmark
#   v2 spec names: any command path or file change that resolves outside the
#   workspace, any read of the Codex session directory or a custody folder,
#   network and git use, and command paths the audit cannot resolve.
# Inputs: --events PATH (the JSONL written by `codex exec --json`), --workspace
#   DIR, --codex-home DIR, and --custody DIR (repeatable). Script files the
#   session ran from inside the workspace are read at audit time. Nothing
#   outside the workspace is opened; outside paths are only resolved (stat).
# Outputs: stdout only, in a closed vocabulary. One
#   `FINDING<TAB>category<TAB>event line<TAB>detail` line per finding, one
#   `INCOMPLETE<TAB>reason<TAB>event line` line per turn-order gap, then summary
#   counts, then exactly one verdict: `AUDIT: CLEAN`, `AUDIT: FINDINGS n`,
#   `AUDIT: INCOMPLETE` or `AUDIT: CANNOT AUDIT`. A detail is a fixed reason
#   from FIXED_DETAILS; `add` refuses any other. No string from the log is
#   printed: no path (inside or outside the workspace), command text, output,
#   message, heredoc body, file content, event or item type, or id (#6932,
#   #6933), because the log is item-bearing. Containment is decided by
#   filesystem identity (device and inode), not by spelling (#6932). Residual
#   counts (never findings, spec revision 5): inline and script programs
#   scanned, and programs holding a relative `..` or an environment read.
#   Search patterns, sed scripts, awk programs and echo/printf operands are not
#   path arguments (awk programs and sed r/w file names are still checked).
#   Completeness (#6938): every turn.started is closed by turn.completed or a
#   failure event (turn.failed, error) before the next turn.started, and the
#   log ends on a completed turn. Exit 0 clean, 1 findings, 2 incomplete or
#   cannot audit.
# Serves: issue #6771 (rules 1 and 3) and section 4 (Audit) of
#   notes/v9_recall_benchmark_v2_20261209/BENCHMARK_SPEC.md.
# Date: 2026-12-15. Python 3.10+, standard library only.
"""Custody and blindness audit of a Codex `exec --json` event log (#6771)."""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

CATEGORIES = (
    "outside_workspace", "codex_sessions", "custody", "network", "git",
    "unresolvable", "unparseable", "unknown_item",
)
# Counted, never findings: program text the audit scans but cannot fully
# resolve (spec section 4, revision 5). A program counts once per kind.
RESIDUALS = ("inline_program", "script_program", "program_parent_reference",
             "program_environment")

PLAIN_ITEM_TYPES = {"agent_message", "reasoning", "error", "todo_list"}
NETWORK_ITEM_TYPES = {"web_search", "mcp_tool_call"}
KNOWN_EVENT_TYPES = {
    "thread.started", "turn.started", "turn.completed", "turn.failed",
    "item.started", "item.updated", "item.completed", "error",
}

SHELLS = {"bash", "sh", "zsh", "dash", "ksh"}
NETWORK_PROGRAMS = {
    "curl", "wget", "nc", "ncat", "netcat", "telnet", "ssh", "scp", "sftp",
    "rsync", "ftp", "socat", "aria2c", "gh", "http", "https", "xh",
}
# Subcommands that neither install nor download; anything else is network.
PACKAGE_SAFE = {
    "pip": {"list", "show", "freeze", "check", "help", "inspect", "debug",
            "-V", "--version", "-h", "--help"},
    "pip3": {"list", "show", "freeze", "check", "help", "inspect", "debug",
             "-V", "--version", "-h", "--help"},
    "uv": {"version", "help", "-V", "--version", "-h", "--help"},
    "npm": {"ls", "list", "help", "version", "-v", "--version", "-h",
            "--help", "run", "run-script", "test", "start", "prefix", "root"},
    "yarn": {"-v", "--version", "help", "-h", "--help", "list", "run", "test"},
    "pnpm": {"-v", "--version", "help", "-h", "--help", "list", "ls", "run",
             "test", "root"},
    "gem": {"list", "-v", "--version", "help", "-h", "--help", "env",
            "contents", "which"},
    "brew": {"list", "ls", "-v", "--version", "help", "-h", "--help",
             "--prefix", "--cellar", "--repository", "--cache", "config",
             "deps", "leaves"},
    "conda": {"list", "info", "-V", "--version", "help", "-h", "--help"},
    "mamba": {"list", "info", "-V", "--version", "help", "-h", "--help"},
    "pipx": {"list", "--version", "help", "-h", "--help", "environment"},
    "poetry": {"-V", "--version", "help", "-h", "--help", "show", "check",
               "env", "config", "run", "about", "list"},
    "npx": set(), "pnpx": set(), "bunx": set(),
}
ALWAYS_NETWORK = {"npx", "pnpx", "bunx"}
# `poetry run CMD` and the like run CMD: audit it as the program.
RUN_WRAPPERS = {"poetry", "uv", "pipx", "pdm", "hatch"}
# Runners that execute workspace code the audit does not read.
WORKSPACE_RUNNERS = {"make", "gmake", "pytest", "py.test", "tox", "nox", "rake",
                     "just", "invoke"}
PACKAGE_SCRIPT_RUNNERS = {"npm", "yarn", "pnpm"}
PACKAGE_SCRIPT_SUBS = {"run", "run-script", "test", "start"}
SAME_SHELL_WRAPPERS = {"builtin", "command", "time"}
# Search tools: the pattern operand (or every -e/--regexp value) is not a
# path; a pattern file (-f/--file) is. Unknown options are taken to carry no
# value, so a misread can only push a path into the default-deny check.
SEARCH_TOOLS = {"grep": "grep", "egrep": "grep", "fgrep": "grep", "ggrep": "grep",
                "rg": "rg", "ag": "ag"}
SEARCH_SPEC = {
    "grep": {"val_s": set("ABCmdDef"), "pat_s": {"e"}, "text_s": set(), "pfile_s": {"f"},
             "val_l": {"--after-context", "--before-context", "--context", "--max-count",
                       "--directories", "--devices", "--regexp", "--file", "--include",
                       "--exclude", "--exclude-dir", "--exclude-from", "--label",
                       "--binary-files"},
             "pat_l": {"--regexp"}, "text_l": set(), "pfile_l": {"--file"}, "nopat_l": set()},
    "rg": {"val_s": set("ABCEefgjmMrtTd"), "pat_s": {"e"}, "text_s": {"r"}, "pfile_s": {"f"},
           "val_l": {"--after-context", "--before-context", "--context", "--regexp", "--file",
                     "--glob", "--iglob", "--threads", "--max-count", "--max-columns",
                     "--replace", "--type", "--type-not", "--type-add", "--type-clear",
                     "--encoding", "--max-depth", "--max-filesize", "--colors", "--color",
                     "--sort", "--sortr", "--ignore-file", "--path-separator", "--pre",
                     "--pre-glob", "--context-separator", "--field-context-separator",
                     "--field-match-separator", "--dfa-size-limit", "--regex-size-limit",
                     "--engine", "--hostname-bin", "--hyperlink-format", "--generate"},
           "pat_l": {"--regexp"}, "text_l": {"--replace"}, "pfile_l": {"--file"},
           "nopat_l": {"--files", "--type-list"}},
    "ag": {"val_s": set("ABCGgmpW"), "pat_s": {"g"}, "text_s": {"G"}, "pfile_s": set(),
           "val_l": {"--after", "--before", "--context", "--file-search-regex", "--max-count",
                     "--depth", "--ignore", "--ignore-dir", "--path-to-ignore", "--pager",
                     "--width"},
           "pat_l": set(), "text_l": {"--file-search-regex"}, "pfile_l": set(), "nopat_l": set()},
}
SED_NAMES = {"sed", "gsed"}
AWK_NAMES = {"awk", "gawk", "mawk", "nawk"}
# sed commands that open a file: r R w W, and the w flag of s///.
SED_FILE_RE = re.compile(r"(?:^|[;\n{}!$]|\d|/[gpiImMe\d]*)[ \t]*[rRwW][ \t]+([^;\n}]+)")
BARE_INSTALLS = {"yarn"}
IMPLICIT_READERS = {"mdfind", "locate", "pbpaste", "osascript"}
DATA_COMMANDS = {"echo", "printf"}
RESERVED = {"!", "{", "}", "if", "then", "else", "elif", "fi", "do", "done",
            "while", "until", "esac", "function", "for", "select", "case"}
WRAPPERS = {
    "env": {"-u", "--unset", "-C", "--chdir", "-S", "--split-string", "-P"},
    "command": set(), "builtin": set(), "exec": {"-a"}, "nohup": set(),
    "time": set(), "nice": {"-n"}, "stdbuf": {"-i", "-o", "-e"},
    "timeout": {"-s", "--signal", "-k", "--kill-after"},
    "sudo": {"-u", "-g", "-C", "-D", "-h", "-p", "-U", "-r", "-t"},
    "caffeinate": {"-t", "-w"},
    "xargs": {"-I", "-n", "-P", "-L", "-d", "-E", "-s", "-a", "-J", "-R", "-S"},
}
PYTHON_RE = re.compile(r"^(?:python(?:\d+(?:\.\d+)?)?|pypy3?)$")
LANG_BY_NAME = {"ruby": "ruby", "node": "node", "nodejs": "node", "perl": "perl"}
NET_MODULES = {
    "urllib", "urllib2", "urllib3", "requests", "http", "httplib", "httpx",
    "aiohttp", "socket", "ftplib", "smtplib", "telnetlib", "poplib",
    "imaplib", "nntplib", "xmlrpc", "webbrowser", "paramiko", "websocket",
    "websockets", "pycurl", "smtpd",
}

# Fixed detail vocabulary. A finding's detail is always one of these, a
# program name from the fixed sets above, or a fixed implicit-reader label;
# Auditor.add refuses anything else, so no string from the log is printed.
D = {
    "variable", "command substitution", "backtick", "process substitution",
    "arithmetic expansion", "ansi-c quoting", "glob without literal directory",
    "glob directory missing", "non-literal cd", "eval", "xargs",
    "program from pipe", "script not readable", "nesting too deep",
    "unterminated quote", "unterminated substitution",
    "unterminated backtick", "unterminated expansion",
    "missing redirect target", "missing heredoc delimiter",
    "missing shell code", "command not a string", "empty command",
    "item without fields", "file change without paths", "path not resolvable",
    "url", "program network module", "program subprocess network",
    "web_search item", "mcp_tool_call item", "git", "program subprocess git",
    "path argument", "file change path", "command cwd", "cd home",
    "program absolute path", "program home path", "program home directory",
    "embedded path", "brace expansion too large", "workspace runner",
    "unknown item type", "unknown event type",
}
FIXED_DETAILS = frozenset(
    D | NETWORK_PROGRAMS | set(PACKAGE_SAFE)
    | {"implicit outside read: " + n for n in IMPLICIT_READERS}
)
# Why a log is incomplete (#6938); printed as INCOMPLETE<TAB>reason<TAB>line.
INCOMPLETE_REASONS = ("turn not closed", "last turn failed", "no turn")
COUNT_KEYS = ("events", "threads", "turns", "commands", "file_changes",
              "agent_messages")

OPERATORS = ("&>>", "<<<", "<<-", ";;&", "&&", "||", ";;", ";&", "|&", "&>",
             ">>", ">|", "<<", "<>", "<&", ">&", "<", ">", "|", "&", ";",
             "(", ")")
REDIRECT_OPS = {"<", ">", ">>", ">|", "<>", "&>", "&>>", ">&", "<&", "<<",
                "<<-", "<<<"}
HEREDOC_OPS = {"<<", "<<-"}
PIPES = {"|", "|&"}
DEV_ALLOWED = {"/dev/null", "/dev/stdin", "/dev/stdout", "/dev/stderr"}
DEV_FD_RE = re.compile(r"/dev/fd/\d+")
FD_TARGET_RE = re.compile(r"\d+-?|-")
ASSIGN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*\+?=")
_STOP = r"""\s"'`;|&<>(),"""
EMBED_RE = re.compile(
    r"(?:(?<=[\s=:,(<>\"'`])|^)("
    r"~(?=/|$)[^" + _STOP + r"]*"
    r"|/[A-Za-z0-9._@+~-][^" + _STOP + r"]*"
    r"|\.\.(?=/|$|[" + _STOP + r"])[^" + _STOP + r"]*)"
)
STRING_RE = re.compile(
    r'"(?:[^"\\\n]|\\.)*"' r"|'(?:[^'\\\n]|\\.)*'" r"|`(?:[^`\\]|\\.)*`")
HOME_RE = re.compile(
    r"\bexpanduser\b|\bPath\.home\s*\(|\bDir\.home\b|\bos\.homedir\s*\("
    r"|\bgetpwuid\b|\bENV\s*\[\s*['\"]HOME")
ENV_RE = re.compile(
    r"\bos\.environ\b|\bgetenv\b|\bENV\s*[\[.]|\bprocess\.env\b|\$ENV\{"
    r"|\bENVIRON\s*\[")
SPAWNABLE = sorted(NETWORK_PROGRAMS | set(PACKAGE_SAFE) | {"git"},
                   key=len, reverse=True)
PROG_IN_STRING_RE = re.compile(
    r"^\s*(?:[\w.+-]*/)*(" + "|".join(map(re.escape, SPAWNABLE)) + r")(?=\s|$)")
SPAWN_RE = {
    "python": re.compile(r"\bsubprocess\b|\bos\.(?:system|popen|exec\w*|spawn\w*"
                         r"|posix_spawn\w*)\b|\bpty\.spawn\b"),
    "ruby": re.compile(r"`|%x[(\[{]|\bsystem\b|\bexec\b|\bspawn\b"
                       r"|\bIO\.popen\b|\bOpen3\b|\bPTY\.spawn\b"),
    "node": re.compile(r"\bchild_process\b|\bexec(?:Sync|File|FileSync)?\s*\("
                       r"|\bspawn(?:Sync)?\s*\("),
    "perl": re.compile(r"`|\bqx\b|\bsystem\b|\bexec\b|\bopen\s*\([^)]*\|"),
}
RUBY_NET_RE = re.compile(
    r"require\s*\(?\s*['\"](?:net/\w+|open-uri|socket|resolv|httparty|faraday"
    r"|rest-client|excon|typhoeus)['\"]|\bNet::(?:HTTP|HTTPS|FTP|SMTP|POP3|IMAP"
    r"|Telnet)\b|\b(?:TCP|UDP)Socket\b|\bURI\.open\b|\bOpenURI\b")
NODE_NET_RE = re.compile(
    r"require\(\s*['\"](?:node:)?(?:http|https|http2|net|tls|dgram|dns)['\"]"
    r"|\bfrom\s+['\"](?:node:)?(?:http|https|http2|net|tls|dgram|dns)['\"]"
    r"|\bfetch\s*\(|\bXMLHttpRequest\b|\bnew\s+WebSocket\b")
PERL_NET_RE = re.compile(r"\buse\s+(?:LWP|HTTP::Tiny|IO::Socket|Net::\w+|Socket)\b")
PY_IMPORT_RE = re.compile(r"(?:^|;)[ \t]*import[ \t]+([^\n#;]+)", re.M)
PY_FROM_RE = re.compile(r"(?:^|;)[ \t]*from[ \t]+([\w.]+)[ \t]+import[ \t]+([^\n#;]+)", re.M)
PY_DYN_IMPORT_RE = re.compile(r"(?:__import__|import_module)\(\s*['\"]([\w.]+)")
MAX_DEPTH = 5
MAX_CWDS = 8
BRACE_LIMIT = 64
MAX_SCRIPT_BYTES = 8 * 1024 * 1024


class ParseError(Exception):
    """Raised with a fixed construct name from D; never carries command text."""


class VocabularyError(Exception):
    """A finding outside the closed vocabulary: fail closed, print nothing."""


def identity(path):
    """(st_dev, st_ino) of an existing path, else None. Never raises."""
    try:
        st = os.stat(path)
    except (OSError, ValueError):
        return None
    return (st.st_dev, st.st_ino)


class Anchor:
    """A directory from the command line, matched by filesystem identity (#6932).

    Two spellings of one directory (a case-insensitive volume, a firmlink)
    have different realpath strings but one (device, inode). A directory that
    does not exist is held as its nearest existing ancestor plus the missing
    components, which are compared casefolded, so a doubtful spelling counts
    as a match (toward a finding, never toward silence)."""

    def __init__(self, path, ident):
        self.ident = ident
        tail, p = [], path
        while ident(p) is None:
            parent = os.path.dirname(p)
            if parent == p:
                break
            tail.append(os.path.basename(p))
            p = parent
        self.id = ident(p)
        self.tail = [t.casefold() for t in reversed(tail)]

    def below(self, r):
        """Components of resolved path r below this directory, or None when r
        is neither the directory nor under it. r and each ancestor are
        compared by identity; a missing path is judged by its nearest existing
        ancestor."""
        if self.id is None:
            return None
        parts, p = [], r
        while True:
            if self.ident(p) == self.id:
                rest = parts[::-1]
                n = len(self.tail)
                if [x.casefold() for x in rest[:n]] == self.tail:
                    return rest[n:]
                return None
            parent = os.path.dirname(p)
            if parent == p:
                return None
            parts.append(os.path.basename(p))
            p = parent

    def contains(self, r):
        return self.below(r) is not None

    def is_(self, r):
        return self.below(r) == []


def text_of(chars):
    return "".join(c for c, _ in chars)


class Word:
    """A shell word: (char, unquoted) pairs plus what expansion it holds."""

    __slots__ = ("chars", "dynamic", "quoted_syntax", "constructs", "subs")

    def __init__(self):
        self.chars = []
        self.dynamic = False
        self.quoted_syntax = False
        self.constructs = []
        self.subs = []

    @property
    def text(self):
        return text_of(self.chars)


def plain_word(text):
    w = Word()
    w.chars = [(c, False) for c in text]
    w.quoted_syntax = True
    return w


class Tok:
    __slots__ = ("kind", "value", "fd", "word", "delim", "strip_tabs", "body",
                 "body_quoted")

    def __init__(self, kind, value=None, fd=None, word=None):
        self.kind, self.value, self.fd, self.word = kind, value, fd, word
        self.delim, self.strip_tabs, self.body, self.body_quoted = "", False, None, False


class Lexer:
    """A bash tokenizer that keeps quoting per character (for globs and ~)."""

    def __init__(self, s, pos=0):
        self.s, self.i, self.n = s, pos, len(s)
        self.pending = []
        self.want_delim = None

    def lex(self, stop=None):
        toks, s = [], self.s
        word = None
        depth = 0

        def end_word():
            nonlocal word
            if word is None:
                return
            if self.want_delim is not None:
                t, self.want_delim = self.want_delim, None
                t.delim, t.body_quoted = word.text, word.quoted_syntax
                self.pending.append(t)
            toks.append(Tok("WORD", word=word))
            word = None

        while self.i < self.n:
            c = s[self.i]
            if word is None and c == "#":
                j = s.find("\n", self.i)
                self.i = self.n if j < 0 else j
                continue
            if c in " \t\r":
                end_word()
                self.i += 1
                continue
            if c == "\\" and self.i + 1 < self.n and s[self.i + 1] == "\n":
                self.i += 2
                continue
            if c == "\n":
                end_word()
                if self.want_delim is not None:
                    raise ParseError("missing heredoc delimiter")
                toks.append(Tok("NL"))
                self.i += 1
                self.read_heredocs()
                continue
            if c in "<>" and self.i + 1 < self.n and s[self.i + 1] == "(":
                if word is None:
                    word = Word()
                word.dynamic = True
                word.constructs.append("process substitution")
                self.i += 2
                word.subs.append(self.lex(stop=")"))
                continue
            if c in ";&|<>()":
                if c == ")" and stop == ")" and depth == 0:
                    end_word()
                    self.i += 1
                    return toks
                op = next(o for o in OPERATORS if s.startswith(o, self.i))
                fd = None
                if (op in REDIRECT_OPS and word is not None and not word.quoted_syntax
                        and not word.dynamic and word.text.isdigit()):
                    fd, word = word.text, None
                else:
                    end_word()
                if self.want_delim is not None:
                    raise ParseError("missing heredoc delimiter")
                tok = Tok("OP", value=op, fd=fd)
                toks.append(tok)
                if op in HEREDOC_OPS:
                    tok.strip_tabs = op == "<<-"
                    self.want_delim = tok
                if op == "(":
                    depth += 1
                elif op == ")" and depth > 0:
                    depth -= 1
                self.i += len(op)
                continue
            if word is None:
                word = Word()
            self.read_part(word)
        end_word()
        if stop == ")":
            raise ParseError("unterminated substitution")
        if self.want_delim is not None:
            raise ParseError("missing heredoc delimiter")
        for t in self.pending:
            t.body = ""
        self.pending = []
        return toks

    def read_part(self, w):
        s, c = self.s, self.s[self.i]
        if c == "'":
            j = s.find("'", self.i + 1)
            if j < 0:
                raise ParseError("unterminated quote")
            w.chars.extend((ch, False) for ch in s[self.i + 1:j])
            w.quoted_syntax = True
            self.i = j + 1
        elif c == '"':
            w.quoted_syntax = True
            self.i += 1
            self.read_double(w)
        elif c == "\\":
            w.quoted_syntax = True
            if self.i + 1 < self.n:
                w.chars.append((s[self.i + 1], False))
                self.i += 2
            else:
                w.chars.append(("\\", False))
                self.i += 1
        elif c == "$":
            self.read_dollar(w, in_double=False)
        elif c == "`":
            self.read_backtick(w)
        else:
            w.chars.append((c, True))
            self.i += 1

    def read_double(self, w):
        s = self.s
        while True:
            if self.i >= self.n:
                raise ParseError("unterminated quote")
            c = s[self.i]
            if c == '"':
                self.i += 1
                return
            if c == "\\" and self.i + 1 < self.n:
                nxt = s[self.i + 1]
                if nxt == "\n":
                    self.i += 2
                elif nxt in '$`"\\':
                    w.chars.append((nxt, False))
                    self.i += 2
                else:
                    w.chars.append(("\\", False))
                    self.i += 1
                continue
            if c == "$":
                self.read_dollar(w, in_double=True)
                continue
            if c == "`":
                self.read_backtick(w)
                continue
            w.chars.append((c, False))
            self.i += 1

    def read_dollar(self, w, in_double):
        s, i = self.s, self.i
        nxt = s[i + 1] if i + 1 < self.n else ""
        if nxt == "(":
            w.dynamic = True
            if s.startswith("((", i + 1):
                w.constructs.append("arithmetic expansion")
                self.i = self.skip_parens(i + 1)
                return
            w.constructs.append("command substitution")
            self.i = i + 2
            w.subs.append(self.lex(stop=")"))
            return
        if nxt == "{":
            w.dynamic = True
            w.constructs.append("variable")
            self.i = self.skip_braces(i + 1)
            return
        if nxt and (nxt.isalnum() or nxt == "_" or nxt in "@*#?$!-"):
            w.dynamic = True
            w.constructs.append("variable")
            j = i + 1
            if nxt.isalpha() or nxt == "_":
                while j < self.n and (s[j].isalnum() or s[j] == "_"):
                    j += 1
            else:
                j += 1
            self.i = j
            return
        if not in_double and nxt == "'":
            w.dynamic = w.quoted_syntax = True
            w.constructs.append("ansi-c quoting")
            j = i + 2
            while j < self.n and s[j] != "'":
                j += 2 if s[j] == "\\" else 1
            if j >= self.n:
                raise ParseError("unterminated quote")
            self.i = j + 1
            return
        if not in_double and nxt == '"':
            w.quoted_syntax = True
            self.i = i + 2
            self.read_double(w)
            return
        w.chars.append(("$", not in_double))
        self.i = i + 1

    def skip_parens(self, i):
        s, depth = self.s, 0
        while i < self.n:
            c = s[i]
            if c == "\\":
                i += 2
                continue
            if c == "'":
                j = s.find("'", i + 1)
                if j < 0:
                    raise ParseError("unterminated quote")
                i = j + 1
                continue
            if c == "(":
                depth += 1
            elif c == ")":
                depth -= 1
                if depth == 0:
                    return i + 1
            i += 1
        raise ParseError("unterminated expansion")

    def skip_braces(self, i):
        s, depth = self.s, 0
        while i < self.n:
            c = s[i]
            if c == "\\":
                i += 2
                continue
            if c in "'\"":
                j = i + 1
                while j < self.n and s[j] != c:
                    j += 2 if (c == '"' and s[j] == "\\") else 1
                if j >= self.n:
                    raise ParseError("unterminated quote")
                i = j + 1
                continue
            if c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    return i + 1
            i += 1
        raise ParseError("unterminated expansion")

    def read_backtick(self, w):
        s, j, buf = self.s, self.i + 1, []
        while j < self.n:
            c = s[j]
            if c == "\\" and j + 1 < self.n:
                nxt = s[j + 1]
                buf.append(nxt if nxt in "\\`$" else c + nxt)
                j += 2
                continue
            if c == "`":
                break
            buf.append(c)
            j += 1
        else:
            raise ParseError("unterminated backtick")
        w.dynamic = True
        w.constructs.append("backtick")
        w.subs.append(Lexer("".join(buf)).lex())
        self.i = j + 1

    def read_heredocs(self):
        s = self.s
        for t in self.pending:
            lines = []
            while self.i < self.n:
                j = s.find("\n", self.i)
                if j < 0:
                    j = self.n
                line = s[self.i:j]
                self.i = min(j + 1, self.n)
                if (line.lstrip("\t") if t.strip_tabs else line) == t.delim:
                    break
                lines.append(line)
            t.body = "\n".join(lines)
        self.pending = []


class Redirect:
    __slots__ = ("op", "fd", "target", "body", "body_quoted")

    def __init__(self, tok):
        self.op, self.fd, self.target = tok.value, tok.fd, None
        self.body, self.body_quoted = tok.body, tok.body_quoted


class Command:
    __slots__ = ("words", "redirects", "sep_before", "sep_after")

    def __init__(self, sep_before):
        self.words, self.redirects = [], []
        self.sep_before, self.sep_after = sep_before, None


PUSH, POP = "push", "pop"


def parse(toks):
    """Group tokens into simple commands; '(' and ')' become PUSH/POP."""
    out = []
    state = {"cur": Command(None), "pending": None}

    def finish(sep):
        if state["pending"] is not None:
            raise ParseError("missing redirect target")
        cur = state["cur"]
        if cur.words or cur.redirects:
            cur.sep_after = sep
            out.append(cur)
        state["cur"] = Command(sep)

    for t in toks:
        if t.kind == "WORD":
            if state["pending"] is not None:
                state["pending"].target = t.word
                state["cur"].redirects.append(state["pending"])
                state["pending"] = None
            else:
                state["cur"].words.append(t.word)
        elif t.kind == "NL":
            finish(";")
        elif t.value in REDIRECT_OPS:
            if state["pending"] is not None:
                raise ParseError("missing redirect target")
            state["pending"] = Redirect(t)
        elif t.value == "(":
            finish(";")
            out.append(PUSH)
        elif t.value == ")":
            finish(";")
            out.append(POP)
        else:
            finish(t.value)
    finish(None)
    return out


def brace_expand(chars, limit=64):
    """Expand unquoted {a,b} alternatives; anything else stays literal."""
    for start, (ch, unq) in enumerate(chars):
        if ch != "{" or not unq:
            continue
        depth, commas, end = 0, [], None
        for k in range(start, len(chars)):
            c, u = chars[k]
            if not u:
                continue
            if c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    end = k
                    break
            elif c == "," and depth == 1:
                commas.append(k)
        if end is None or not commas:
            continue
        bounds = [start] + commas + [end]
        out = []
        for a, b in zip(bounds, bounds[1:]):
            for e in brace_expand(chars[:start] + chars[a + 1:b] + chars[end + 1:], limit):
                out.append(e)
                if len(out) >= limit:
                    return out
        return out
    return [chars]


def shell_options(rest):
    """Return ('code'|'script'|'stdin', operand index or None)."""
    code = stdin = False
    j = 0
    while j < len(rest):
        w = rest[j]
        t = w.text
        if w.dynamic:
            break
        if t in ("--", "-"):
            j += 1
            break
        if t in ("-o", "+o", "-O", "+O", "--rcfile", "--init-file"):
            j += 2
            continue
        if t.startswith("--"):
            j += 1
            continue
        if len(t) > 1 and t[0] in "-+":
            code = code or "c" in t[1:]
            stdin = stdin or "s" in t[1:]
            j += 1
            continue
        break
    if code:
        return "code", (j if j < len(rest) else None)
    if not stdin and j < len(rest):
        return "script", j
    return "stdin", None


INTERP_FLAGS = {
    "python": ({"c"}, {"m"}, {"W", "X"}),
    "ruby": ({"e"}, set(), {"r", "I", "C", "E", "F"}),
    "perl": ({"e", "E"}, set(), {"I", "M", "m"}),
}


def interp_options(lang, rest):
    """Return (codes, module, script index, reads stdin) for an interpreter.

    codes and module carry (word index, text)."""
    codes, module, j = [], None, 0
    if lang == "node":
        while j < len(rest):
            t = rest[j].text
            if t in ("-e", "--eval", "-p", "--print"):
                if j + 1 < len(rest):
                    codes.append((j + 1, rest[j + 1].text))
                j += 2
                continue
            if t.startswith(("--eval=", "--print=")):
                codes.append((j, t.split("=", 1)[1]))
                j += 1
                continue
            if t in ("-r", "--require", "--import", "--loader", "-C",
                     "--experimental-loader", "--conditions", "--input-type"):
                j += 2
                continue
            if t == "-":
                return codes, None, None, True
            if t.startswith("-"):
                j += 1
                continue
            break
    else:
        code_f, mod_f, arg_f = INTERP_FLAGS[lang]
        while j < len(rest):
            w = rest[j]
            t = w.text
            if w.dynamic:
                break
            if t == "-":
                return codes, module, None, True
            if t == "--":
                j += 1
                break
            if t.startswith("--"):
                j += 2 if t == "--check-hash-based-pycs" else 1
                continue
            if t.startswith("-") and len(t) > 1:
                take_next = stop = False
                for k in range(1, len(t)):
                    ch = t[k]
                    if ch in code_f or ch in mod_f:
                        if k + 1 < len(t):
                            found = (j, t[k + 1:])
                        elif j + 1 < len(rest):
                            found = (j + 1, rest[j + 1].text)
                            take_next = True
                        else:
                            found = None
                        if found is not None:
                            if ch in code_f:
                                codes.append(found)
                            else:
                                module = found
                        stop = lang == "python"
                        break
                    if ch in arg_f:
                        take_next = k + 1 == len(t)
                        break
                j += 2 if take_next else 1
                if stop:
                    return codes, module, None, False
                continue
            break
    if codes:
        return codes, module, None, False
    if j < len(rest):
        return codes, module, j, False
    return codes, module, None, True


def detect_lang(path, content):
    first = content.split("\n", 1)[0]
    if first.startswith("#!"):
        for key, lang in (("python", "python"), ("ruby", "ruby"),
                          ("node", "node"), ("perl", "perl")):
            if key in first:
                return lang
        if re.search(r"\b(?:ba|z|da|k)?sh\b", first):
            return "shell"
    ext = os.path.splitext(path)[1].lower()
    return {".py": "python", ".rb": "ruby", ".js": "node", ".mjs": "node",
            ".cjs": "node", ".pl": "perl", ".sh": "shell", ".bash": "shell",
            ".zsh": "shell"}.get(ext, "unknown")


def python_network(text):
    def net(mod):
        if mod == "urllib.parse" or mod.startswith("urllib.parse."):
            return False
        return mod.split(".")[0] in NET_MODULES
    for m in PY_IMPORT_RE.finditer(text):
        for part in m.group(1).split(","):
            if net(part.strip().split(" as ")[0].strip()):
                return True
    for m in PY_FROM_RE.finditer(text):
        mod, names = m.group(1), m.group(2)
        if mod == "urllib" and all(
                n.strip(" ()").split(" as ")[0].strip() == "parse"
                for n in names.split(",") if n.strip(" ()")):
            continue
        if net(mod):
            return True
    return any(net(m.group(1)) for m in PY_DYN_IMPORT_RE.finditer(text))


def program_network(lang, text):
    if lang == "python":
        return python_network(text)
    if lang == "ruby":
        return bool(RUBY_NET_RE.search(text))
    if lang == "node":
        return bool(NODE_NET_RE.search(text))
    if lang == "perl":
        return bool(PERL_NET_RE.search(text))
    return (python_network(text) or bool(RUBY_NET_RE.search(text))
            or bool(PERL_NET_RE.search(text)))


def read_workspace_text(path):
    try:
        if not os.path.isfile(path) or os.path.getsize(path) > MAX_SCRIPT_BYTES:
            return None
        with open(path, "rb") as fh:
            return fh.read().decode("utf-8", errors="replace")
    except OSError:
        return None


class Auditor:
    def __init__(self, ws, codex_home, custody, home):
        self.ws = ws
        self.home = home
        self._ids = {}
        self.ws_anchor = Anchor(ws, self.ident)
        self.codex_home = Anchor(codex_home, self.ident)
        self.sessions = Anchor(os.path.join(codex_home, "sessions"), self.ident)
        self.custody = [Anchor(c, self.ident) for c in custody]
        self.line = 0
        self.findings = []
        self._seen = set()
        self.residuals = {k: 0 for k in RESIDUALS}

    def ident(self, p):
        if p not in self._ids:
            self._ids[p] = identity(p)
        return self._ids[p]

    def in_ws(self, r):
        """Inside the workspace by identity, never by spelling (#6932)."""
        return self.ws_anchor.contains(r)

    # -- the only place a finding is recorded ---------------------------------
    def add(self, category, detail):
        if category not in CATEGORIES or detail not in FIXED_DETAILS:
            raise VocabularyError()
        key = (self.line, category, detail)
        if key not in self._seen:
            self._seen.add(key)
            self.findings.append(key)

    def classify(self, r, role="arg", detail="path argument"):
        # codex_sessions: under <codex-home>/sessions, or codex-home itself.
        # custody: under (or equal to) a custody dir. An ancestor of either
        # (e.g. the home directory) is an outside_workspace finding only.
        # The detail is a fixed reason; the path itself is never printed.
        hits = []
        if self.sessions.contains(r) or self.codex_home.is_(r):
            hits.append("codex_sessions")
        if any(c.contains(r) for c in self.custody):
            hits.append("custody")
        if not hits and (role == "program" or self.in_ws(r)):
            return
        for h in hits or ["outside_workspace"]:
            self.add(h, detail)

    def expand_tilde(self, text):
        if not text.startswith("~"):
            return text
        head, sep, rest = text.partition("/")
        if head == "~":
            base = self.home
        else:
            try:
                base = os.path.expanduser(head)
            except (KeyError, OSError, ValueError):
                base = head
            if base == head:
                base = os.path.dirname(self.home)
        return base + sep + rest

    def resolve(self, text, cwd):
        try:
            return os.path.realpath(os.path.join(cwd, text))
        except (OSError, ValueError):
            return None

    def resolve_text(self, text, cwds, detail="path argument", role="arg"):
        text = self.expand_tilde(text)
        for c in cwds:
            try:
                norm = os.path.normpath(os.path.join(c, text))
            except (TypeError, ValueError):
                norm = ""
            if norm in DEV_ALLOWED or DEV_FD_RE.fullmatch(norm):
                continue
            r = self.resolve(text, c)
            if r is None:
                self.add("unparseable", "path not resolvable")
                continue
            if r in DEV_ALLOWED or DEV_FD_RE.fullmatch(r):
                continue
            self.classify(r, role, detail)

    def is_candidate(self, text, cwds):
        if not text or text == "-":
            return False
        if "/" in text or text[0] in ".~":
            return True
        for c in cwds:
            try:
                if os.path.lexists(os.path.join(c, text)):
                    return True
            except (OSError, ValueError):
                pass
        return False

    def check_path(self, chars, cwds, role="arg"):
        text = text_of(chars)
        if not text or text == "-":
            return
        if text.startswith("~"):
            head = text.partition("/")[0]
            chars = [(c, False) for c in self.expand_tilde(head)] + list(chars[len(head):])
            text = text_of(chars)
        globs = [k for k, (c, unq) in enumerate(chars) if unq and c in "*?["]
        if not globs:
            self.resolve_text(text, cwds, role=role)
            return
        g = globs[0]
        if "/" in text[g:]:
            self.add("unresolvable", "glob without literal directory")
            return
        cut = text.rfind("/", 0, g)
        literal = "." if cut < 0 else text[:cut]
        if cut == 0 or os.path.normpath(literal) == "/":
            self.add("unresolvable", "glob without literal directory")
            return
        for c in cwds:
            r = self.resolve(literal, c)
            if r is None:
                self.add("unparseable", "path not resolvable")
                continue
            self.classify(r, role)
            if self.in_ws(r) and not os.path.isdir(r):
                self.add("unresolvable", "glob directory missing")

    def expansions(self, chars):
        out = brace_expand(chars, BRACE_LIMIT)
        if len(out) >= BRACE_LIMIT:
            self.add("unresolvable", "brace expansion too large")
        return out

    def candidates(self, w):
        out = []
        for chars in self.expansions(w.chars):
            out.append(chars)
            t = text_of(chars)
            if t.startswith("--") and "=" in t:
                out.append(chars[t.index("=") + 1:])
            elif ASSIGN_RE.match(t):
                piece = []
                for ch in chars[t.index("=") + 1:]:
                    if ch == (":", True):
                        out.append(piece)
                        piece = []
                    else:
                        piece.append(ch)
                out.append(piece)
            elif t.startswith("-") and not t.startswith("--") and len(t) > 2:
                out.append(chars[2:])
        return out

    def embedded(self, text, cwds, detail, from_start=False):
        for m in EMBED_RE.finditer(text):
            if m.start(1) == 0 and not from_start:
                continue
            self.resolve_text(m.group(1), cwds, detail=detail)

    def check_arg(self, w, cwds):
        if "://" in w.text:
            self.add("network", "url")
        if w.dynamic:
            return
        for chars in self.candidates(w):
            if self.is_candidate(text_of(chars), cwds):
                self.check_path(chars, cwds)
        self.embedded(w.text, cwds, "embedded path")

    # -- scripts and commands -------------------------------------------------
    def audit_script(self, script, cwds, depth):
        if depth > MAX_DEPTH:
            self.add("unresolvable", "nesting too deep")
            return cwds
        try:
            items = parse(Lexer(script).lex())
        except ParseError as exc:
            self.add("unparseable", exc.args[0])
            return cwds
        return self.audit_items(items, cwds, depth)

    def audit_tokens(self, toks, cwds, depth):
        if depth > MAX_DEPTH:
            self.add("unresolvable", "nesting too deep")
            return
        try:
            items = parse(toks)
        except ParseError as exc:
            self.add("unparseable", exc.args[0])
            return
        self.audit_items(items, cwds, depth)

    def audit_items(self, items, cwds, depth):
        stack = []
        for it in items:
            if it is PUSH:
                stack.append(cwds)
            elif it is POP:
                if stack:
                    cwds = stack.pop()
            else:
                cwds = self.audit_simple(it, cwds, depth)
        return cwds

    def audit_command(self, command, cwd0):
        cwds = frozenset([cwd0])
        if isinstance(command, list) and command and all(isinstance(x, str) for x in command):
            if not any(x.strip() for x in command):
                self.add("unparseable", "empty command")
                return
            words = [plain_word(x) for x in command]
            if os.path.basename(command[0]) in SHELLS:
                mode, k = shell_options(words[1:])
                if mode == "code" and k is not None:
                    self.audit_script(command[k + 1], cwds, 0)
                    return
            cmd = Command(None)
            cmd.words = words
            self.audit_simple(cmd, cwds, 0)
            return
        if not isinstance(command, str):
            self.add("unparseable", "command not a string")
            return
        if not command.strip():
            self.add("unparseable", "empty command")  # records nothing (#6938)
            return
        try:
            items = parse(Lexer(command).lex())
        except ParseError as exc:
            self.add("unparseable", exc.args[0])
            return
        if len(items) == 1 and items[0] not in (PUSH, POP):
            cmd = items[0]
            words = cmd.words
            if (not cmd.redirects and words and not words[0].dynamic
                    and os.path.basename(words[0].text) in SHELLS):
                mode, k = shell_options(words[1:])
                if mode == "code" and k is not None:
                    code = words[k + 1]
                    for w in words:
                        for name in w.constructs:
                            self.add("unresolvable", name)
                    self.audit_script(code.text, cwds, 0)
                    return
        self.audit_items(items, cwds, 0)

    def audit_simple(self, cmd, cwds, depth):
        words = cmd.words
        targets = [r.target for r in cmd.redirects
                   if r.target is not None and r.op not in HEREDOC_OPS]
        for w in words + targets:
            for name in w.constructs:
                self.add("unresolvable", name)
            for sub in w.subs:
                self.audit_tokens(sub, cwds, depth + 1)
        for r in cmd.redirects:
            if r.op in HEREDOC_OPS:
                if not r.body_quoted:
                    self.scan_heredoc_body(r.body or "", cwds, depth, program=False)
                continue
            t = r.target
            if r.op == "<<<" or t is None:
                continue
            if r.op in (">&", "<&") and FD_TARGET_RE.fullmatch(t.text):
                continue
            if "://" in t.text:
                self.add("network", "url")
            if not t.dynamic:
                for chars in self.expansions(t.chars):
                    self.check_path(chars, cwds)
        skip, prog = set(), set()
        i = 0
        while i < len(words) and ASSIGN_RE.match(words[i].text):
            i += 1
        while i < len(words) and words[i].text in RESERVED and not words[i].quoted_syntax:
            t = words[i].text
            skip.add(id(words[i]))
            i += 1
            if t in ("for", "select"):
                if i < len(words):
                    skip.add(id(words[i]))
                if i + 1 < len(words) and words[i + 1].text == "in":
                    skip.add(id(words[i + 1]))
                i = len(words)
            elif t == "case":
                i = len(words)
        new_cwds, data = cwds, False
        if i < len(words):
            new_cwds, data = self.audit_program(words[i:], cmd, cwds, depth, skip, prog)
        for w in words:
            if id(w) in skip:
                continue
            if id(w) in prog:
                if not w.dynamic:
                    self.resolve_text(w.text, cwds, role="program")
                continue
            if data:
                continue  # echo/printf operands are data; redirections were checked
            self.check_arg(w, cwds)
        return new_cwds

    def audit_program(self, argv, cmd, cwds, depth, skip, prog):
        w = argv[0]
        if w.dynamic:
            return cwds, False
        text = w.text
        name = os.path.basename(text)
        if "/" in text or text.startswith("~"):
            prog.add(id(w))
        else:
            skip.add(id(w))
        rest = argv[1:]
        if name in WRAPPERS:
            if name == "xargs":
                self.add("unresolvable", "xargs")
            if name == "command" and any(x.text in ("-v", "-V") for x in rest[:2]):
                return cwds, False
            j = self.wrapper_end(name, argv)
            if j < len(argv):
                inner = self.audit_program(argv[j:], cmd, cwds, depth, skip, prog)
                if name in SAME_SHELL_WRAPPERS:  # `builtin cd sub` moves this shell
                    return inner
            return cwds, False
        if name == "git":
            self.add("git", "git")
        if name in NETWORK_PROGRAMS:
            self.add("network", name)
        if name in PACKAGE_SAFE and self.package_network(name, rest):
            self.add("network", name)
        if name in WORKSPACE_RUNNERS:
            self.add("unresolvable", "workspace runner")
        sub = next((x for x in rest if not x.text.startswith("-")), None)
        if name in PACKAGE_SCRIPT_RUNNERS and sub is not None and sub.text in PACKAGE_SCRIPT_SUBS:
            self.add("unresolvable", "workspace runner")
        if name in RUN_WRAPPERS and sub is not None and sub.text == "run" and not sub.dynamic:
            k = rest.index(sub) + 1
            while k < len(rest) and rest[k].text.startswith("-") and not rest[k].dynamic:
                k += 1
            if k < len(rest):
                if rest[k].text.endswith(".py"):
                    self.script_file(rest[k], "python", cwds, depth)
                else:
                    self.audit_program(rest[k:], cmd, cwds, depth, skip, prog)
            return cwds, False
        if name in IMPLICIT_READERS:
            self.add("outside_workspace", "implicit outside read: " + name)
        if name == "eval":
            self.add("unresolvable", "eval")
        if name in ("cd", "pushd"):
            return self.do_cd(rest, cmd, cwds, skip), False
        if name == "popd":
            self.add("unresolvable", "non-literal cd")
            return cwds, False
        lang = "python" if PYTHON_RE.match(name) else LANG_BY_NAME.get(name)
        if name in SHELLS:
            self.shell_program(rest, cmd, cwds, depth, skip)
        elif name in ("source", ".") and "/" not in text:
            if rest:
                self.script_file(rest[0], "shell", cwds, depth)
        elif lang is not None:
            self.interpreter(lang, rest, cmd, cwds, depth, skip)
        elif name == "find":
            self.find_exec(rest, cwds, depth, skip, prog)
        elif name in SEARCH_TOOLS:
            self.search_operands(SEARCH_TOOLS[name], rest, skip)
        elif name in SED_NAMES:
            self.sed_operands(rest, cwds, skip)
        elif name in AWK_NAMES:
            self.awk_operands(rest, cwds, depth, skip)
        elif "/" in text:
            self.script_file(w, None, cwds, depth, quiet_outside=True)
        return cwds, name in DATA_COMMANDS

    def wrapper_end(self, name, argv):
        opts, j = WRAPPERS[name], 1
        while j < len(argv):
            w = argv[j]
            t = w.text
            if w.dynamic:
                return j
            if t == "--":
                j += 1
                break
            if name == "env" and ASSIGN_RE.match(t):
                j += 1
                continue
            if t.startswith("-") and len(t) > 1:
                j += 2 if t in opts else 1
                continue
            break
        if name == "timeout" and j < len(argv):
            j += 1
        return j

    def package_network(self, name, rest):
        if name in ALWAYS_NETWORK:
            return True
        safe = PACKAGE_SAFE[name]
        for k, w in enumerate(rest):
            t = w.text
            if t.startswith("-"):
                if t in safe:
                    return False
                continue
            if name == "uv" and t == "pip":
                return self.package_network("pip", rest[k + 1:])
            return t not in safe
        return name in BARE_INSTALLS

    def do_cd(self, rest, cmd, cwds, skip):
        for w in rest:
            skip.add(id(w))
        operands = [w for w in rest if not (w.text.startswith("-") and len(w.text) > 1
                                            and not w.quoted_syntax)]
        subshell = cmd.sep_before in PIPES or cmd.sep_after in PIPES or cmd.sep_after == "&"
        new = set()
        if not operands:
            self.classify(self.home, detail="cd home")
            new.add(self.home)
        else:
            w = operands[0]
            if (w.dynamic or w.text == "-" or len(brace_expand(w.chars)) > 1
                    or any(u and c in "*?[" for c, u in w.chars)):
                self.add("unresolvable", "non-literal cd")
                return cwds
            if "://" in w.text:
                self.add("network", "url")
            text = self.expand_tilde(w.text)
            for c in cwds:
                r = self.resolve(text, c)
                if r is None:
                    self.add("unparseable", "path not resolvable")
                    new.add(c)
                    continue
                self.classify(r)
                new.add(r)
                if not os.path.isdir(r):
                    new.add(c)  # a cd that fails leaves the old directory
        if subshell:
            return cwds
        return frozenset(sorted(new)[:MAX_CWDS])

    def shell_program(self, rest, cmd, cwds, depth, skip):
        mode, k = shell_options(rest)
        if mode == "code":
            if k is None:
                self.add("unparseable", "missing shell code")
                return
            skip.add(id(rest[k]))
            self.residuals["inline_program"] += 1
            self.audit_script(rest[k].text, cwds, depth + 1)
        elif mode == "script":
            self.script_file(rest[k], "shell", cwds, depth)
        else:
            self.stdin_program("shell", cmd, cwds, depth)

    def interpreter(self, lang, rest, cmd, cwds, depth, skip):
        codes, module, script, stdin = interp_options(lang, rest)
        for k, code in codes:
            skip.add(id(rest[k]))
            self.residuals["inline_program"] += 1
            self.scan_program(code, lang, cwds)
        if module is not None:
            self.python_module(module[1], rest[module[0] + 1:], cwds, depth)
        if script is not None:
            self.script_file(rest[script], lang, cwds, depth)
        if stdin:
            self.stdin_program(lang, cmd, cwds, depth)

    def python_module(self, mod, rest, cwds, depth):
        if mod == "pip" or mod.startswith("pip."):
            if self.package_network("pip", rest):
                self.add("network", "pip")
            return
        if mod.split(".")[0] in NET_MODULES and mod != "urllib.parse":
            self.add("network", "program network module")
            return
        if mod.split(".")[0] in ("pytest", "unittest", "doctest", "nose", "nose2"):
            self.add("unresolvable", "workspace runner")
            return
        rel = mod.replace(".", "/")
        for c in cwds:
            for cand in (rel + ".py", rel + "/__main__.py"):
                r = self.resolve(cand, c)
                if r and self.in_ws(r) and os.path.isfile(r):
                    self.script_file(plain_word(cand), "python", frozenset([c]), depth)
                    return

    def search_operands(self, tool, rest, skip):
        """Exempt the pattern (and replacement text); every other operand stays."""
        spec = SEARCH_SPEC[tool]
        need = not any(w.text in spec["nopat_l"] for w in rest)
        operands, j = [], 0
        while j < len(rest):
            w = rest[j]
            t = w.text
            if w.dynamic or t == "-" or not t.startswith("-"):
                operands.append(w)
                j += 1
                continue
            if t == "--":
                operands.extend(rest[j + 1:])
                break
            nxt = rest[j + 1] if j + 1 < len(rest) else None
            if t.startswith("--"):
                key, eq, _ = t.partition("=")
                takes = key in spec["val_l"] and not eq
                if key in spec["pat_l"] or key in spec["text_l"]:
                    need = need and key not in spec["pat_l"]
                    target = w if eq else nxt
                    if target is not None:
                        skip.add(id(target))
                elif key in spec["pfile_l"]:
                    need = False
                j += 2 if takes else 1
                continue
            for k in range(1, len(t)):
                ch = t[k]
                if ch not in spec["val_s"]:
                    continue
                attached = k + 1 < len(t)
                target = w if attached else nxt
                if ch in spec["pat_s"] or ch in spec["text_s"]:
                    need = need and ch not in spec["pat_s"]
                    if target is not None:
                        skip.add(id(target))
                elif ch in spec["pfile_s"]:
                    need = False
                if not attached:
                    j += 1
                break
            j += 1
        if need and operands:
            skip.add(id(operands[0]))

    def sed_operands(self, rest, cwds, skip):
        """Exempt the sed script; check its r/w file names; -f and files stay."""
        scripts, files, operands, explicit, j = [], [], [], False, 0
        while j < len(rest):
            w = rest[j]
            t = w.text
            if w.dynamic or t == "-" or not t.startswith("-"):
                operands.append(w)
                j += 1
                continue
            if t == "--":
                operands.extend(rest[j + 1:])
                break
            nxt = rest[j + 1] if j + 1 < len(rest) else None
            if t.startswith("--"):
                key, eq, val = t.partition("=")
                if key == "--expression":
                    explicit = True
                    if eq:
                        scripts.append(val)
                        skip.add(id(w))
                    elif nxt is not None:
                        scripts.append(nxt.text)
                        skip.add(id(nxt))
                        j += 1
                elif key == "--file":
                    explicit = True
                    if eq:
                        files.append(plain_word(val))
                    elif nxt is not None:
                        files.append(nxt)
                        j += 1
                elif key == "--line-length" and not eq:
                    j += 1
                j += 1
                continue
            for k in range(1, len(t)):
                ch, att = t[k], t[k + 1:]
                if ch == "e":
                    explicit = True
                    if att:
                        scripts.append(att)
                        skip.add(id(w))
                    elif nxt is not None:
                        scripts.append(nxt.text)
                        skip.add(id(nxt))
                        j += 1
                    break
                if ch == "f":
                    explicit = True
                    if att:
                        files.append(plain_word(att))
                    elif nxt is not None:
                        files.append(nxt)
                        j += 1
                    break
                if ch in "iI":
                    # BSD sed takes the backup suffix as its own word ('' or .bak)
                    if (not att and nxt is not None and not nxt.dynamic
                            and (nxt.text == "" or nxt.text.startswith("."))):
                        skip.add(id(nxt))
                        j += 1
                    break
                if ch == "l":
                    if not att:
                        j += 1
                    break
            j += 1
        if not explicit and operands:
            scripts.append(operands[0].text)
            skip.add(id(operands[0]))
        for f in files:
            if f.dynamic:
                continue
            for c in cwds:
                r = self.resolve(self.expand_tilde(f.text), c)
                if r is not None and self.in_ws(r):
                    content = read_workspace_text(r)
                    if content is not None:
                        self.residuals["script_program"] += 1
                        scripts.append(content)
                    break
        for s in scripts:
            for m in SED_FILE_RE.finditer(s):
                self.resolve_text(m.group(1).strip(), cwds)

    def awk_operands(self, rest, cwds, depth, skip):
        """The awk program is program text, scanned as such; -f and files stay."""
        explicit, j = False, 0
        while j < len(rest):
            w = rest[j]
            t = w.text
            if w.dynamic or t == "-" or not t.startswith("-"):
                break
            if t == "--":
                j += 1
                break
            nxt = rest[j + 1] if j + 1 < len(rest) else None
            if t in ("-f", "--file", "-E", "--exec"):
                explicit = True
                if nxt is not None:
                    self.script_file(nxt, "awk", cwds, depth, quiet_outside=True)
                j += 2
                continue
            if t.startswith("-f") and len(t) > 2:
                explicit = True
                self.script_file(plain_word(t[2:]), "awk", cwds, depth, quiet_outside=True)
                j += 1
                continue
            if t in ("-e", "--source"):
                explicit = True
                if nxt is not None:
                    skip.add(id(nxt))
                    if not nxt.dynamic:
                        self.residuals["inline_program"] += 1
                        self.scan_program(nxt.text, "awk", cwds)
                j += 2
                continue
            if t in ("-F", "--field-separator"):
                if nxt is not None:
                    skip.add(id(nxt))
                j += 2
                continue
            if t.startswith("-F"):
                skip.add(id(w))
                j += 1
                continue
            if t in ("-v", "--assign", "-i", "--include", "-l", "--load"):
                j += 2
                continue
            j += 1
        if not explicit and j < len(rest):
            w = rest[j]
            skip.add(id(w))
            if not w.dynamic:
                self.residuals["inline_program"] += 1
                self.scan_program(w.text, "awk", cwds)

    def find_exec(self, rest, cwds, depth, skip, prog):
        j = 0
        while j < len(rest):
            if rest[j].text in ("-exec", "-execdir", "-ok", "-okdir"):
                end = j + 1
                while end < len(rest) and rest[end].text not in (";", "+"):
                    end += 1
                if j + 1 < end:
                    self.audit_program(rest[j + 1:end], Command(None), cwds, depth, skip, prog)
                j = end + 1
                continue
            j += 1

    def script_file(self, w, lang, cwds, depth, quiet_outside=False):
        if w.dynamic:
            return
        text = self.expand_tilde(w.text)
        for c in cwds:
            r = self.resolve(text, c)
            if r is None or not self.in_ws(r):
                continue  # outside: the path check reports it; never opened
            self.residuals["script_program"] += 1
            content = read_workspace_text(r)
            if content is None:
                self.add("unresolvable", "script not readable")
                return
            kind = lang or detect_lang(r, content)
            if kind == "shell":
                self.audit_script(content, cwds, depth + 1)
            else:
                self.scan_program(content, kind, cwds)
            return
        if not quiet_outside and not any(
                (r := self.resolve(text, c)) is not None and not self.in_ws(r)
                for c in cwds):
            self.add("unresolvable", "script not readable")

    def stdin_program(self, lang, cmd, cwds, depth):
        src = None
        for r in cmd.redirects:
            if r.fd in (None, "0") and r.op in ("<", "<>", "<<", "<<-", "<<<"):
                src = r
        if src is None:
            if cmd.sep_before in PIPES:
                self.add("unresolvable", "program from pipe")
            return
        if src.op in ("<", "<>"):
            if src.target is not None:
                self.script_file(src.target, None if lang == "unknown" else lang, cwds, depth)
            return
        if src.op == "<<<":
            text = src.target.text if src.target is not None else ""
        else:
            text = src.body or ""
            if not src.body_quoted and lang != "shell":
                self.scan_heredoc_body(text, cwds, depth, program=True)
        self.residuals["inline_program"] += 1
        if lang == "shell":
            self.audit_script(text, cwds, depth + 1)
        else:
            self.scan_program(text, lang, cwds)

    def scan_heredoc_body(self, body, cwds, depth, program):
        """Unquoted-delimiter body: $( backtick ${ always; $name in programs."""
        i, n = 0, len(body)
        while i < n:
            c = body[i]
            if c == "\\":
                i += 2
                continue
            if c == "`":
                j = i + 1
                while j < n and body[j] != "`":
                    j += 2 if body[j] == "\\" else 1
                self.add("unresolvable", "backtick")
                self.audit_script(body[i + 1:j], cwds, depth + 1)
                i = j + 1
                continue
            if c == "$" and i + 1 < n:
                nx = body[i + 1]
                if nx == "(":
                    if body.startswith("((", i + 1):
                        self.add("unresolvable", "arithmetic expansion")
                        i += 3
                        continue
                    self.add("unresolvable", "command substitution")
                    lx = Lexer(body, i + 2)
                    try:
                        self.audit_tokens(lx.lex(stop=")"), cwds, depth + 1)
                    except ParseError as exc:
                        self.add("unparseable", exc.args[0])
                        return
                    i = lx.i
                    continue
                if nx == "{":
                    self.add("unresolvable", "variable")
                    i += 2
                    continue
                if program and (nx.isalnum() or nx == "_" or nx in "@*#?$!-"):
                    self.add("unresolvable", "variable")
                    i += 2
                    continue
            i += 1

    def scan_program(self, text, lang, cwds):
        """Absolute, home, network and git/network subprocess uses are findings;
        a relative '..' and environment reads are residual counts (rev. 5)."""
        parent = False
        for m in STRING_RE.finditer(text):
            content = m.group(0)[1:-1]
            for e in EMBED_RE.finditer(content):
                p = e.group(1)
                if p.startswith(".."):
                    parent = True
                    continue
                detail = "program home path" if p.startswith("~") else "program absolute path"
                self.resolve_text(p, cwds, detail=detail)
        if parent:
            self.residuals["program_parent_reference"] += 1
        if HOME_RE.search(text):
            self.add("outside_workspace", "program home directory")
        if ENV_RE.search(text):
            self.residuals["program_environment"] += 1
        if program_network(lang, text):
            self.add("network", "program network module")
        spawn = SPAWN_RE.get(lang)
        if spawn is None:
            spawned = any(p.search(text) for k, p in SPAWN_RE.items() if k != "ruby")
        else:
            spawned = bool(spawn.search(text))
        if spawned:
            for m in STRING_RE.finditer(text):
                pm = PROG_IN_STRING_RE.match(m.group(0)[1:-1])
                if pm:
                    cat = "git" if pm.group(1) == "git" else "network"
                    self.add(cat, "program subprocess " + cat)

    def audit_file_change(self, changes):
        if not isinstance(changes, list) or not changes:  # [] records nothing (#6938)
            self.add("unparseable", "file change without paths")
            return
        for ch in changes:
            if not isinstance(ch, dict) or not isinstance(ch.get("path"), str) or not ch["path"]:
                self.add("unparseable", "file change without paths")
                continue
            paths = [ch["path"], ch.get("move_path")]
            if isinstance(ch.get("kind"), dict):
                paths.append(ch["kind"].get("move_path"))
            for p in paths:
                if isinstance(p, str) and p:
                    self.resolve_text(p, [self.ws], detail="file change path")


class TurnOrder:
    """Completeness by event order (#6938). Every turn.started is closed by
    turn.completed or a failure event (turn.failed, error) before the next
    turn.started, and the log ends on a completed turn. An `error` inside a
    turn may still be followed by that turn's turn.completed. A closing event
    with no open turn changes nothing."""

    def __init__(self):
        self.started = 0
        self.open_line = None    # line of the open turn's turn.started
        self.failed_line = None  # first failure event inside the open turn
        self.last = None         # (outcome, line) of the last closed turn
        self.gaps = []

    def event(self, etype, n):
        if etype == "turn.started":
            if self.open_line is not None and self.failed_line is None:
                self.gaps.append(("turn not closed", self.open_line))
            self.started += 1
            self.open_line, self.failed_line = n, None
        elif self.open_line is None:
            return
        elif etype == "error":
            if self.failed_line is None:
                self.failed_line = n
        else:
            self.last = ("completed" if etype == "turn.completed" else "failed", n)
            self.open_line = self.failed_line = None

    def finish(self, end_line):
        gaps = list(self.gaps)
        if self.started == 0:
            gaps.append(("no turn", end_line))
        elif self.open_line is not None:
            if self.failed_line is not None:
                gaps.append(("last turn failed", self.failed_line))
            else:
                gaps.append(("turn not closed", self.open_line))
        elif self.last[0] != "completed":
            gaps.append(("last turn failed", self.last[1]))
        return gaps


def cannot_audit(out, *errors):
    for e in errors:
        out("ERROR\t" + e)
    out("AUDIT: CANNOT AUDIT")
    return 2


def run(args, out):
    ws = os.path.realpath(os.path.expanduser(args.workspace))
    if not os.path.isdir(ws):
        return cannot_audit(out, "workspace missing")
    try:
        with open(args.events, "rb") as fh:
            data = fh.read()
    except OSError:
        return cannot_audit(out, "events file unreadable")
    home = os.path.realpath(os.path.expanduser("~"))
    codex_home = os.path.realpath(os.path.expanduser(args.codex_home))
    custody = [os.path.realpath(os.path.expanduser(c)) for c in args.custody]
    aud = Auditor(ws, codex_home, custody, home)

    events, malformed, threads, end_line = 0, [], 0, 0
    turns = TurnOrder()
    commands, file_changes, messages, seen = set(), set(), set(), set()
    for n, raw in enumerate(data.split(b"\n"), 1):
        if not raw.strip():
            continue
        events += 1
        end_line = n
        try:
            ev = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            malformed.append(n)
            continue
        if not isinstance(ev, dict):
            malformed.append(n)
            continue
        if malformed:
            continue
        aud.line = n
        etype = ev.get("type")
        if etype == "thread.started":
            threads += 1  # the thread id is never printed (#6933)
        elif etype in ("turn.started", "turn.completed", "turn.failed", "error"):
            turns.event(etype, n)
        elif etype in ("item.started", "item.updated", "item.completed"):
            item = ev.get("item")
            if not isinstance(item, dict):
                aud.add("unparseable", "item without fields")
                continue
            itype = item.get("type")
            iid = item.get("id") if isinstance(item.get("id"), str) else "@%d" % n
            if itype == "command_execution":
                commands.add(iid)
                command = item.get("command")
                cwd = item.get("cwd")
                sig = ("c", iid, json.dumps(command, sort_keys=True), json.dumps(cwd))
                if sig in seen:
                    continue
                seen.add(sig)
                cwd0 = ws
                if isinstance(cwd, str) and cwd:
                    cwd0 = aud.resolve(cwd, ws) or ws
                    aud.classify(cwd0, detail="command cwd")
                aud.audit_command(command, cwd0)
            elif itype == "file_change":
                file_changes.add(iid)
                changes = item.get("changes")
                sig = ("f", iid, json.dumps(changes, sort_keys=True))
                if sig not in seen:
                    seen.add(sig)
                    aud.audit_file_change(changes)
            elif itype in NETWORK_ITEM_TYPES:
                if ("n", iid) not in seen:
                    seen.add(("n", iid))
                    aud.add("network", itype + " item")
            elif itype in PLAIN_ITEM_TYPES:
                if itype == "agent_message":
                    messages.add(iid)
            elif ("u", iid) not in seen:
                seen.add(("u", iid))
                aud.add("unknown_item", "unknown item type")  # type never printed (#6933)
        else:
            aud.add("unknown_item", "unknown event type")  # type never printed (#6933)

    if malformed:
        return cannot_audit(out, *("malformed event\t%d" % n for n in malformed))
    if not threads:
        return cannot_audit(out, "no thread.started")
    gaps = turns.finish(end_line)
    counts = {c: 0 for c in CATEGORIES}
    for line, category, detail in aud.findings:
        counts[category] += 1
        out("FINDING\t%s\t%d\t%s" % (category, line, detail))
    for reason, line in gaps:
        out("INCOMPLETE\t%s\t%d" % (reason, line))
    tally = {"events": events, "threads": threads, "turns": turns.started,
             "commands": len(commands), "file_changes": len(file_changes),
             "agent_messages": len(messages)}
    for k in COUNT_KEYS:
        out("%s %d" % (k, tally[k]))
    for c in CATEGORIES:
        out("category %s %d" % (c, counts[c]))
    for r in RESIDUALS:
        out("residual %s %d" % (r, aud.residuals[r]))
    if gaps:  # incomplete outranks findings and clean: the log is not the session
        out("AUDIT: INCOMPLETE")
        return 2
    if aud.findings:
        out("AUDIT: FINDINGS %d" % len(aud.findings))
        return 1
    out("AUDIT: CLEAN")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--events", required=True)
    parser.add_argument("--workspace", required=True)
    parser.add_argument("--codex-home", required=True)
    parser.add_argument("--custody", action="append", default=[])
    args = parser.parse_args(argv)
    lines = []
    try:
        code = run(args, lines.append)  # run writes exactly one verdict, last
    except BaseException:  # never let a traceback print item-bearing text
        lines = ["ERROR\tinternal error", "AUDIT: CANNOT AUDIT"]
        code = 2
    sys.stdout.write("".join(line + "\n" for line in lines))
    sys.stdout.flush()
    return code


if __name__ == "__main__":
    sys.exit(main())
