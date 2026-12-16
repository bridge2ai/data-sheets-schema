#!/usr/bin/env python3
# Purpose: audit the machine-readable event log of a blind Codex key-builder or
#   key-reviewer session against the benchmark v2 allowed-command list (spec
#   section 4, Audit; owner decision of 2026-12-16). The audit is default-deny:
#   a command passes only when it is Codex's shell wrapper around one allowed
#   program, or a pipeline of them joined by `|`, whose options are on that
#   program's list and whose every file argument is a literal path that
#   resolves inside the workspace. Everything else is a finding: another
#   program or option, an inline program or script other than the pinned
#   verifier, any shell syntax beyond words, quotes and `|`, a path outside
#   the workspace, a read of the Codex session directory or a custody folder,
#   network and git use, a file change outside the workspace, a file
#   change, or a verifier --diagnostics path, that is the verifier or lies
#   anywhere in its directory (#6936), and one that is, or lies under, a file
#   read as project configuration: AGENTS.md, AGENTS.override.md, .codex,
#   .agents or .git, or rg's .rgignore or .ignore, at any depth and in any
#   case (#6977, #6989). An inner script that ends, after any trailing blanks,
#   in an odd run of backslashes is refused: shells disagree on it (#6981).
# Inputs: --events PATH (the JSONL written by `codex exec --json`), --workspace
#   DIR, --codex-home DIR, and --custody DIR (repeatable). Two files are read:
#   the event log, and the session's own rollout, found by thread id under
#   <codex-home>/sessions/ (#6945, #6946). The rollout records what the event
#   log does not: each command's working directory and argv, and each file
#   change's shape and move destination. The two must agree, every record of
#   a paired item id with its rollout record (#6971), in one combined order
#   (#6986), and the rollout must come from a pinned Codex version whose
#   shapes the audit knows; any other shape is a finding. An item id names one
#   item: it is a non-empty string, and nothing is recorded under it after it
#   completed (#6984, #6986). Paths are resolved (lstat and readlink, as
#   realpath does) on the filesystem as it is when the audit runs (#6937).
# Outputs: stdout only, in a closed vocabulary. One
#   `FINDING<TAB>category<TAB>event line<TAB>detail` line per finding, one
#   `INCOMPLETE<TAB>reason<TAB>event line` line per turn-order gap, then summary
#   counts (`commands_refused` is the number of command items with at least
#   one finding), then exactly one verdict: `AUDIT: CLEAN`, `AUDIT: FINDINGS n`,
#   `AUDIT: INCOMPLETE` or `AUDIT: CANNOT AUDIT`. A detail is a fixed reason
#   from FIXED_DETAILS; `add` refuses any other. No string from the log is
#   printed: no path (inside or outside the workspace), command text, output,
#   message, heredoc body, file content, event or item type, or id (#6932,
#   #6933), from either file, because both are item-bearing. A finding on line
#   0 is not tied to an event-log line: a rollout record, a recorded session
#   or turn directory, or the workspace walk (#6949), which lstat-walks the
#   workspace and finds any symbolic link, hard link or special file, a
#   directory it cannot list, anything in the verifier's directory (found by
#   identity) but the verifier, a verifier that is not a regular file
#   (#6968), and any project-configuration entry (#6977). A path is resolved
#   component by component, as realpath does, following links and applying
#   `..` to the path resolved so far; before each lstat and readlink the path
#   is tested against the network and volume mount points AUTOMOUNT_ROOTS
#   lists, and a path whose resolution reaches one is outside, with nothing
#   under it looked up (#6956, #6967, #6975, #6983). The codex-session and
#   custody test applies to every path looked up on the way, so a detour
#   through a protected tree and back is a finding (#6988).
#   Containment is decided by filesystem identity (device and inode), not by
#   spelling (#6932); a path that does not exist is placed by its nearest
#   existing ancestor (#6943). A control character anywhere in a command is a
#   finding, so the audit splits words as the shell does (#6944).
#   Completeness (#6938): every turn.started is closed by turn.completed or a
#   failure event (turn.failed, error) before the next turn.started, the
#   log ends on a completed turn, and every command or file change it shows
#   starting or updating also completes, since only a completed item has a
#   rollout record to place it (#6964). Exit 0 clean, 1 findings, 2
#   incomplete or cannot audit (a fixed ERROR from ERRORS: the workspace, the
#   event log or the rollout missing, unreadable, ambiguous, unpinned or
#   disagreeing, the event log or codex home inside the workspace (#6976),
#   codex home, its sessions or archived sessions, a custody folder or the
#   rollout physically inside the workspace, or the event log inside codex
#   home (#6982), a rollout search that cannot finish (#6985), invalid
#   arguments, printed without their text (#6990), or an internal error).
# Serves: issue #6771 (rules 1 and 3), #6934, #6935, #6936, #6937, #6939, #6941,
#   the review findings #6944-#6957, #6964-#6970, #6971-#6974,
#   #6975-#6980 and #6981-#6990, and section 4 (Audit) of
#   notes/v9_recall_benchmark_v2_20261209/BENCHMARK_SPEC.md.
# Date: 2026-12-15; default-deny revision for the owner decision of 2026-12-16;
#   rollout, control-character and workspace-walk revision of 2026-12-16;
#   unfinished-item and verifier-kind revision of 2026-12-16; every-record
#   agreement revision of 2026-12-16; spelled never-stat, event-log location
#   and project-configuration revision of 2026-12-16; resolution, physical
#   location, item-id, combined-order and final-escape revision of 2026-12-16.
#   Python 3.10+, standard library only.
"""Default-deny command audit of a Codex `exec --json` event log (#6771)."""
from __future__ import annotations

import argparse
import json
import os
import re
import stat
import sys
from urllib.parse import unquote, urlsplit

CATEGORIES = (
    "not_allowed", "unresolvable", "outside_workspace", "codex_sessions", "custody",
    "network", "git", "unparseable", "unknown_item",
)

PLAIN_ITEM_TYPES = {"agent_message", "reasoning", "error", "todo_list"}
NETWORK_ITEM_TYPES = {"web_search", "mcp_tool_call"}
PAIRED_ITEM_TYPES = frozenset({"command_execution", "file_change"})  # must complete (#6964)

# -- the session's own rollout (#6945, #6946) ---------------------------------
# The shapes below are the ones measured on the two fixture rollouts (Codex
# 0.174.0, 2026-12-11 and 2026-12-12). A rollout from another version cannot be
# audited until a canary measures its shapes and this list grows.
PINNED_CODEX_VERSIONS = frozenset({"0.174.0"})
THREAD_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,79}")
ROLLOUT_RECORDS = {  # record type -> known payload types (None: not typed)
    "session_meta": None, "turn_context": None, "token_usage_record": None,
    "world_state": None,
    "event_msg": frozenset({"item_completed", "task_complete", "task_started",
                            "thread_settings_applied", "token_count"}),
    "response_item": frozenset({"additional_tools", "custom_tool_call",
                                "custom_tool_call_output", "message", "reasoning"}),
}
ROLLOUT_ITEMS = frozenset({"AgentMessage", "CommandExecution", "FileChange", "Reasoning",
                           "UserMessage"})
ROLLOUT_TOOLS = frozenset({"exec"})  # the custom tool the session called
COMMAND_KEYS = frozenset({"aggregated_output", "command", "cwd", "duration", "exit_code",
                          "id", "parsed_cmd", "process_id", "source", "status", "type"})
COMMAND_SOURCES = frozenset({"unified_exec_startup"})
COMMAND_STATUSES = frozenset({"completed", "failed"})
FILE_CHANGE_KEYS = frozenset({"changes", "id", "status", "stderr", "stdout", "type"})
FILE_CHANGE_STATUSES = frozenset({"completed"})
CHANGE_SHAPES = {"add": frozenset({"content", "type"}),  # a delete was never measured
                 "update": frozenset({"move_path", "type", "unified_diff"})}
EXEC_CHANGE_KEYS = frozenset({"path", "kind"})  # the event log's change shape
EXEC_CHANGE_KINDS = frozenset({"add", "update"})

# -- the allowed list (spec section 4; owner decision of 2026-12-16) ----------

# The wrapper Codex runs every command in: <shell> -lc '<command>' or -c. The
# shell is named bare or by one of these absolute paths; nothing else.
WRAPPER_SHELLS = frozenset(
    ["bash", "zsh", "sh"]
    + [d + "/" + n for d in ("/bin", "/usr/bin", "/opt/homebrew/bin", "/usr/local/bin")
       for n in ("bash", "zsh", "sh")])
WRAPPER_FLAGS = frozenset({"-lc", "-c"})

# The one script the session may run, by its workspace-relative path, run as
# `python3 <path>` with no interpreter option (VERIFIER_INTERFACE.md section 6).
VERIFIER = "scripts/adhoc/verify_benchmark_v2_20261211.py"
VERIFIER_INTERPRETER = "python3"
VERIFIER_OPTIONS = frozenset({"--project", "--items", "--sweep", "--split-manifest",
                              "--diagnostics"})
VERIFIER_FORMS = (frozenset({"--project", "--items", "--sweep", "--diagnostics"}),
                  frozenset({"--split-manifest", "--diagnostics"}))


class Spec:
    """One allowed program's options. `flags` take no value; `values` (short)
    and `long_values` take one data value, attached or as the next word;
    `long_optional` take a value only after `=`. A value is data, never a
    path. Every other option is a finding. An option the audit lists as a
    flag but some implementation reads as taking a value is the safe
    direction: the word after it is still checked as a path."""

    def __init__(self, flags="", values="", longs=(), long_values=(), long_optional=(),
                 numeric=False, pattern=False, pattern_opts=(), no_pattern=()):
        self.flags, self.values = frozenset(flags), frozenset(values)
        self.longs, self.long_values = frozenset(longs), frozenset(long_values)
        self.long_optional = frozenset(long_optional)
        self.numeric = numeric            # `-20` as a line count (head, tail)
        self.pattern = pattern            # the first operand is a search pattern
        self.pattern_opts = frozenset(pattern_opts)  # options that give the pattern
        self.no_pattern = frozenset(no_pattern)      # flags that take no pattern


# The table in spec section 4 states these lists; a test compares the two.
RG_LONGS = (
    "--line-number", "--ignore-case", "--smart-case", "--word-regexp", "--line-regexp",
    "--invert-match", "--count", "--count-matches", "--files-with-matches",
    "--files-without-match", "--only-matching", "--fixed-strings", "--multiline",
    "--with-filename", "--no-filename", "--no-heading", "--hidden", "--no-ignore",
    "--files", "--quiet", "--text", "--column", "--trim", "--no-messages")
RG_LONG_VALUES = (
    "--regexp", "--after-context", "--before-context", "--context", "--max-count",
    "--glob", "--type", "--max-columns", "--replace", "--max-depth", "--sort")
GREP_LONGS = (
    "--line-number", "--with-filename", "--no-filename", "--ignore-case", "--word-regexp",
    "--line-regexp", "--invert-match", "--count", "--files-with-matches",
    "--files-without-match", "--only-matching", "--fixed-strings", "--extended-regexp",
    "--recursive", "--quiet")
PROGRAMS = {
    "cat": Spec(flags="benstuvAET", longs=("--number",)),
    "head": Spec(flags="qv", values="nc", long_values=("--lines", "--bytes"), numeric=True),
    "tail": Spec(flags="qvr", values="nc", long_values=("--lines", "--bytes"), numeric=True),
    "wc": Spec(flags="lwcmL", longs=("--lines", "--words", "--bytes", "--chars")),
    "ls": Spec(flags="1aAlhRrtSdFpsinGgo", longs=("--all", "--recursive", "--reverse")),
    "sort": Spec(flags="bdfghinMrsuVcC", values="kt",
                 longs=("--numeric-sort", "--reverse", "--unique", "--ignore-case", "--stable"),
                 long_values=("--key", "--field-separator")),
    "nl": Spec(flags="p", values="bdfhilnsvw"),
    "diff": Spec(flags="abBcEiNpqrstTuwy", values="UCxI",
                 longs=("--brief", "--recursive", "--ignore-all-space", "--ignore-case"),
                 long_optional=("--unified",)),
    "rg": Spec(flags="nNiSswxvcloFUHIqaubpP0", values="eABCmgtMrd", longs=RG_LONGS,
               long_values=RG_LONG_VALUES, pattern=True, pattern_opts=("e", "--regexp"),
               no_pattern=("--files",)),
    # not -C: BSD grep (macOS) may read its count as optional, so the word
    # after it could be the pattern and the pattern a file it reads
    "grep": Spec(flags="nHhiwxvclLoFEGPsqraIbU", values="eABm", longs=GREP_LONGS,
                 long_values=("--regexp", "--max-count", "--include", "--exclude",
                              "--exclude-dir"),
                 pattern=True, pattern_opts=("e", "--regexp")),
}
# `sed -n 'SCRIPT' FILE...`: SCRIPT is one or more print commands, each an
# optional address or address range then `p`, joined by `;` or a newline. An
# address is a line number, `$` or a /regex/ (a `/` inside it escaped).
_SED_ADDR = r"(?:[0-9]+|\$|/(?:[^/\\\n]|\\[^\n])+/)"
_SED_CMD = (r"[ \t]*(?:" + _SED_ADDR + r"[ \t]*(?:,[ \t]*" + _SED_ADDR + r"[ \t]*)?)?p[ \t]*")
SED_SCRIPT_RE = re.compile(r"(?:" + _SED_CMD + r")(?:[;\n](?:" + _SED_CMD + r"))*[;\n]?")
NUMERIC_OPT_RE = re.compile(r"-[0-9]+")

# Not on the list, named for the operator: git, network programs, cd, and
# interpreters (an inline program or a script other than the verifier).
NETWORK_PROGRAMS = {
    "curl", "wget", "nc", "ncat", "netcat", "telnet", "ssh", "scp", "sftp",
    "rsync", "ftp", "socat", "aria2c", "gh", "http", "https", "xh",
}
CD_PROGRAMS = {"cd", "pushd", "popd"}
INTERPRETERS = {
    "bash", "sh", "zsh", "dash", "ksh", "fish", "tcsh", "csh", "awk", "gawk", "mawk",
    "nawk", "ruby", "irb", "node", "nodejs", "deno", "bun", "perl", "php", "lua",
    "Rscript", "R", "osascript", "tclsh", "wish", "swift", "java", "jshell", "pwsh",
}
PYTHON_RE = re.compile(r"^(?:python(?:\d+(?:\.\d+)?)?|pypy3?)$")

# Fixed detail vocabulary. A finding's detail is always one of these or a
# network program name from the fixed set above; Auditor.add refuses anything
# else, so no string from the log is printed.
D = {
    # the command and its wrapper
    "command not wrapped", "command cwd", "command not a string", "empty command",
    "control character",
    # shell syntax outside the list
    "separator", "subshell", "redirect", "heredoc", "comment", "variable assignment",
    "tilde",
    # constructs that hide what a word names (#6771, rule 3)
    "variable", "dollar", "command substitution", "backtick", "process substitution",
    "arithmetic expansion", "ansi-c quoting", "glob", "equals expansion",
    "nesting too deep",
    # text the audit cannot split into words
    "unterminated quote", "unterminated substitution", "unterminated backtick",
    "unterminated expansion", "missing redirect target", "missing heredoc delimiter",
    # programs and options outside the list
    "cd", "interpreter not allowed", "program not allowed", "option not allowed",
    "sed script not allowed", "git",
    # paths
    "path argument", "redirect target", "file change path", "path not resolvable",
    # a file written beside the verifier would be imported by it (#6936)
    "file change in verifier directory", "diagnostics in verifier directory",
    # items and events
    "item without fields", "file change without paths", "web_search item",
    "mcp_tool_call item", "unknown item type", "unknown event type",
    # shapes the audit does not know (#6946)
    "unknown rollout record", "unknown file change shape",
    # the workspace as it is when the audit runs, on line 0 (#6949)
    "symbolic link in workspace", "hard link in workspace", "special file in workspace",
    "verifier directory holds another file", "workspace entry not readable",
    "verifier not a regular file",
    # files Codex reads as project configuration (#6977)
    "file change to project configuration", "diagnostics to project configuration",
    "project configuration in workspace",
}
FIXED_DETAILS = frozenset(D | NETWORK_PROGRAMS)
# Why a session cannot be audited; printed as ERROR<TAB>text, followed by
# <TAB>line for a malformed line. The audit exits 2 (#6945, #6976).
ERRORS = ("invalid arguments", "workspace missing", "events file unreadable",
          "events file in workspace", "codex home in workspace", "custody in workspace",
          "events file in codex home", "malformed event",
          "no thread.started", "thread id not unique", "thread id not usable",
          "rollout not found", "rollout search failed", "rollout not unique",
          "rollout unreadable", "rollout malformed record", "rollout session_meta not unique",
          "codex version not pinned", "rollout thread mismatch", "rollout turn without context",
          "rollout disagrees with event log", "internal error")
ITEM_EVENTS = ("item.started", "item.updated", "item.completed")
# Why a log is incomplete (#6938); printed as INCOMPLETE<TAB>reason<TAB>line.
INCOMPLETE_REASONS = ("turn not closed", "last turn failed", "no turn", "item not completed")
COUNT_KEYS = ("events", "threads", "turns", "commands", "commands_refused",
              "file_changes", "agent_messages")

OPERATORS = ("&>>", "<<<", "<<-", ";;&", "&&", "||", ";;", ";&", "|&", "&>",
             ">>", ">|", "<<", "<>", "<&", ">&", "<", ">", "|", "&", ";",
             "(", ")")
REDIRECT_OPS = {"<", ">", ">>", ">|", "<>", "&>", "&>>", ">&", "<&", "<<",
                "<<-", "<<<"}
HEREDOC_OPS = {"<<", "<<-"}
PIPES = {"|", "|&"}
GLOB_CHARS = frozenset("*?[]{}")
# Every C0 control but tab and newline, DEL and every C1 control: refused
# anywhere in a command, quoted or not, so that no verdict depends on how a
# shell or a program treats them. A carriage return is a word character to
# bash, zsh and sh, and was a blank to this audit before #6944.
CONTROL_RE = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")
FD_TARGET_RE = re.compile(r"\d+-?|-")
ASSIGN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*\+?=")
MAX_DEPTH = 5


class ParseError(Exception):
    """Raised with a fixed construct name from D; never carries command text."""


# Mount points under which a stat can mount a network host or hang on a dead
# volume (#6956). A path whose resolution, component by component as realpath
# reads it, would look up a path under one is outside, and that path is not
# looked up, unless it is the workspace, codex home or a custody folder, under
# one, or an ancestor of one (#6975, #6983). Compared casefolded, so a
# doubtful spelling is never looked up.
AUTOMOUNT_ROOTS = (
    "/net", "/network", "/home", "/volumes",
    # other spellings of the same mounts on macOS (#6967): the data volume's
    # own paths, where auto_home and the Network map are mounted, the
    # automounter's directory, and the /var and /Volumes firmlink spellings
    "/system/volumes/data/home", "/system/volumes/data/network",
    "/private/var/automount", "/var/automount",
    "/system/volumes/data/private/var/automount", "/system/volumes/data/volumes",
    "/system/volumes/data/net",  # #6973
) + (("/proc",) if sys.platform.startswith("linux") else ())


def lexically_under(p, root):
    p, root = p.casefold(), root.casefold().rstrip("/")
    return p == root or p.startswith(root + "/") or root == ""


# Names read as project configuration (#6977): AGENTS.md (and its override)
# are loaded as instructions, and Codex's own sandbox policy keeps .codex,
# .agents and .git read-only as configuration. rg skips what a .rgignore or
# .ignore names (#6989). The key review starts a second session in the same
# workspace, so a file the builder wrote there under one of these names would
# give that session standing instructions or settings, or hide files from its
# searches. Compared casefolded, on every component below the workspace.
PROJECT_NAMES = frozenset({"agents.md", "agents.override.md", ".codex", ".agents", ".git",
                           ".rgignore", ".ignore"})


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


class Tok:
    __slots__ = ("kind", "value", "fd", "word", "delim", "strip_tabs", "body",
                 "body_quoted")

    def __init__(self, kind, value=None, fd=None, word=None):
        self.kind, self.value, self.fd, self.word = kind, value, fd, word
        self.delim, self.strip_tabs, self.body, self.body_quoted = "", False, None, False


class Lexer:
    """A bash tokenizer that keeps quoting per character (for globs and ~).

    It records every `$` outside single quotes as a construct, and counts the
    comments it drops, so that both can be refused."""

    def __init__(self, s, pos=0):
        self.s, self.i, self.n = s, pos, len(s)
        self.pending = []
        self.want_delim = None
        self.comments = 0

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
                self.comments += 1
                j = s.find("\n", self.i)
                self.i = self.n if j < 0 else j
                continue
            if c in " \t":  # only space and tab are blanks (#6944)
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
            if self.i + 1 >= self.n:
                # a final unpaired backslash: sh, zsh and the system bash drop
                # it under -c and Homebrew's bash keeps it, so no split of
                # this word is safe (#6981)
                raise ParseError("unterminated quote")
            w.chars.append((s[self.i + 1], False))
            self.i += 2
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
        w.dynamic = True  # every `$` outside single quotes is refused
        if nxt == "(":
            if s.startswith("((", i + 1):
                w.constructs.append("arithmetic expansion")
                self.i = self.skip_parens(i + 1)
                return
            w.constructs.append("command substitution")
            self.i = i + 2
            w.subs.append(self.lex(stop=")"))
            return
        if nxt == "{":
            w.constructs.append("variable")
            self.i = self.skip_braces(i + 1)
            return
        if nxt and (nxt.isalnum() or nxt == "_" or nxt in "@*#?$!-"):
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
            w.quoted_syntax = True
            w.constructs.append("ansi-c quoting")
            j = i + 2
            while j < self.n and s[j] != "'":
                j += 2 if s[j] == "\\" else 1
            if j >= self.n:
                raise ParseError("unterminated quote")
            self.i = j + 1
            return
        w.constructs.append("dollar")
        if not in_double and nxt == '"':  # $"..." (locale translation)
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


def trim_newlines(toks):
    """Leading and trailing newlines end nothing; one between words separates."""
    a, b = 0, len(toks)
    while a < b and toks[a].kind == "NL":
        a += 1
    while b > a and toks[b - 1].kind == "NL":
        b -= 1
    return toks[a:b]


def is_assignment(w):
    m = ASSIGN_RE.match(w.text)
    return m is not None and all(unq for _, unq in w.chars[:m.end()])


class Auditor:
    def __init__(self, ws, codex_home, custody, home):
        self.ws = ws
        self.home = home
        self._ids = {}
        self.keep = [ws, codex_home, *custody]
        self.ws_anchor = Anchor(ws, self.ident)
        self.codex_home = Anchor(codex_home, self.ident)
        self.sessions = Anchor(os.path.join(codex_home, "sessions"), self.ident)
        self.archived = Anchor(os.path.join(codex_home, "archived_sessions"), self.ident)
        self.custody = [Anchor(c, self.ident) for c in custody]
        self.verifier = Anchor(os.path.join(ws, VERIFIER), self.ident)
        self.verifier_dir = Anchor(os.path.join(ws, os.path.dirname(VERIFIER)), self.ident)
        self.line = 0
        self.cwd = ws
        self.findings = []
        self._seen = set()

    def automount(self, p):
        """Under a network or volume mount point, and not the workspace, codex
        home or custody, nor under or above one: never looked up (#6956, #6983)."""
        if not any(lexically_under(p, m) for m in AUTOMOUNT_ROOTS):
            return False
        return not any(lexically_under(p, k) or lexically_under(k, p) for k in self.keep)

    def walk_path(self, path, via=None):
        """Resolve absolute `path` as os.path.realpath (non-strict) does,
        component by component, following symbolic links and applying a `..`
        to the path resolved so far, as the kernel does (#6983); but ask
        automount() before each lstat and readlink. When it refuses, nothing
        is looked up and the path is outside: the result is the refused path,
        or the rest of the path normalized onto it when that is still under
        the mount point. Each entry looked up, or for a symbolic link the
        directory that holds it, is appended to `via` (#6988)."""
        rest = path.split("/")[::-1]  # None marks a link whose target follows
        count, resolved, seen = len(rest), "/", {}
        while count:
            name = rest.pop()
            if name is None:  # the link above it is resolved
                seen[rest.pop()] = resolved
                continue
            count -= 1
            if name in ("", "."):
                continue
            if name == "..":
                resolved = resolved[:resolved.rindex("/")] or "/"
                continue
            new = resolved + name if resolved == "/" else resolved + "/" + name
            if self.automount(new):
                left, skip = [], False
                for x in reversed(rest):
                    if skip or x is None:
                        skip = x is None
                        continue
                    left.append(x)
                norm = os.path.normpath("/".join([new] + left))
                return norm if self.automount(norm) else new
            try:
                link = stat.S_ISLNK(os.lstat(new).st_mode)
            except OSError:  # missing or unreadable: kept as spelled, as realpath does
                link = None
            if via is not None:
                # the lookup, for the protected-tree test: the entry, or for a
                # link the directory that holds it, since a stat of the link
                # itself would follow it
                via.append(resolved if link else new)
            if not link:
                resolved = new
                continue
            if new in seen:  # a link met again: resolved, or a loop
                resolved = seen[new] if seen[new] is not None else new
                continue
            try:
                target = os.readlink(new)
            except OSError:  # as realpath does
                resolved = new
                continue
            if target.startswith("/"):
                resolved = "/"
            seen[new] = None
            rest += [new, None]
            parts = target.split("/")[::-1]
            rest += parts
            count += len(parts)
        return resolved

    def project_config(self, r):
        """Resolved path r is, or lies under, a workspace entry named in
        PROJECT_NAMES, at any depth (#6977)."""
        below = self.ws_anchor.below(r)
        return below is not None and any(c.casefold() in PROJECT_NAMES for c in below)

    def ident(self, p):
        if p not in self._ids:
            self._ids[p] = None if self.automount(p) else identity(p)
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

    # -- paths ----------------------------------------------------------------
    def classify(self, r, detail, via=()):
        # codex_sessions: under <codex-home>/sessions or archived_sessions
        # (#6957), or codex-home itself.
        # custody: under (or equal to) a custody dir. An ancestor of either
        # (e.g. the home directory) is an outside_workspace finding only.
        # The same test applies to every path the resolution looked up on
        # the way that is not r or an ancestor of r: a path that enters a
        # protected tree and leaves it through `..` tells the session whether
        # a name exists there (#6988).
        # The detail is a fixed reason; the path itself is never printed.
        # Returns whether the path is outside the workspace or protected.
        tested = [p for p in via if not (r == p or r.startswith(p.rstrip("/") + "/"))] + [r]
        hits = []
        if any(self.sessions.contains(p) or self.archived.contains(p) or self.codex_home.is_(p)
               for p in tested):
            hits.append("codex_sessions")
        if any(c.contains(p) for c in self.custody for p in tested):
            hits.append("custody")
        if not hits and self.in_ws(r):
            return False
        for h in hits or ["outside_workspace"]:
            self.add(h, detail)
        return True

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

    def resolve(self, text, base, via=None):
        """The path text names from base, resolved as realpath resolves it,
        by walk_path: a path whose resolution passes through a mount point is
        outside, and nothing under the mount point is looked up (#6956,
        #6975, #6983). The paths looked up on the way go to `via` (#6988)."""
        try:
            joined = os.path.join(base, text)
            if not joined.startswith("/"):  # as realpath reads a relative path
                joined = os.path.join(os.getcwd(), joined)
            return self.walk_path(joined, via)
        except (OSError, ValueError):
            return None

    def walk_workspace(self):
        """The workspace as it is when the audit runs, without following links
        (#6949): a symbolic link, a regular file with more than one name, or
        any other kind of file is a finding, and so is anything in the
        verifier's directory but the verifier, a verifier that is not a
        regular file (#6968), and an entry named in PROJECT_NAMES (#6977). A
        directory it cannot list is a finding; it never reads a file's
        content. On line 0."""
        self.line = 0
        # The verifier must be a regular file at its path (#6968): python runs
        # a directory's __main__.py, and a link or a missing verifier is not
        # the script the launcher placed.
        try:
            vst = os.lstat(os.path.join(self.ws, VERIFIER))
        except (OSError, ValueError):
            vst = None
        if vst is None or not stat.S_ISREG(vst.st_mode):
            self.add("not_allowed", "verifier not a regular file")
        verifier_id = None if vst is None else (vst.st_dev, vst.st_ino)
        # The verifier's directory, by identity: on a case-insensitive volume
        # it may exist on disk as Scripts/AdHoc, and python still runs the
        # verifier from it (#6968).
        vdir_id = identity(os.path.join(self.ws, os.path.dirname(VERIFIER)))
        stack = [(self.ws, identity(self.ws))]
        while stack:
            d, d_id = stack.pop()
            try:
                with os.scandir(d) as it:
                    entries = list(it)
            except OSError:
                self.add("unparseable", "workspace entry not readable")
                continue
            for e in entries:
                try:
                    st = e.stat(follow_symlinks=False)
                except OSError:
                    self.add("unparseable", "workspace entry not readable")
                    continue
                if (d_id is not None and d_id == vdir_id
                        and (st.st_dev, st.st_ino) != verifier_id):
                    self.add("not_allowed", "verifier directory holds another file")
                if e.name.casefold() in PROJECT_NAMES:
                    self.add("not_allowed", "project configuration in workspace")
                if stat.S_ISLNK(st.st_mode):
                    self.add("not_allowed", "symbolic link in workspace")
                elif stat.S_ISDIR(st.st_mode):
                    stack.append((e.path, (st.st_dev, st.st_ino)))
                elif not stat.S_ISREG(st.st_mode):
                    self.add("not_allowed", "special file in workspace")
                elif st.st_nlink > 1:
                    self.add("not_allowed", "hard link in workspace")

    def check_text(self, text, base, detail):
        via = []
        r = self.resolve(text, base, via)
        if r is None:
            self.add("unparseable", "path not resolvable")
            return
        self.classify(r, detail, via)

    def check_file_arg(self, w, detail="path argument"):
        """A file argument must be a literal path that resolves inside the
        workspace. Its position comes from the program's grammar, never from
        whether it exists (#6943). An unquoted `~` or glob is already a
        finding; the path it names (or the glob's literal directory) is still
        placed, so that rule 1 reports a read of the session directory."""
        if w.dynamic:
            return  # its construct is already a finding
        chars = list(w.chars)
        text = text_of(chars)
        if chars and chars[0] == ("~", True):
            head = text.partition("/")[0]
            chars = [(c, False) for c in self.expand_tilde(head)] + chars[len(head):]
            text = text_of(chars)
        g = next((k for k, (c, unq) in enumerate(chars) if unq and c in GLOB_CHARS), None)
        if g is not None:
            cut = text.rfind("/", 0, g)
            if cut < 0:
                return
            text = text[:cut] or "/"
        self.check_text(text, self.cwd, detail)

    # -- commands ---------------------------------------------------------------
    def audit_command(self, command, cwd):
        """Accept only Codex's wrapper, `<shell> -lc|-c <command>`, and judge
        the command inside it (#6934-#6937)."""
        self.cwd = cwd
        texts = command if isinstance(command, list) else [command]
        if any(isinstance(x, str) and CONTROL_RE.search(x) for x in texts):
            self.add("not_allowed", "control character")  # and judge the rest too (#6944)
        if isinstance(command, list) and command and all(isinstance(x, str) for x in command):
            if not any(x.strip() for x in command):
                self.add("unparseable", "empty command")
            elif len(command) == 3 and command[0] in WRAPPER_SHELLS and command[1] in WRAPPER_FLAGS:
                self.audit_script(command[2], 0)
            else:
                self.add("not_allowed", "command not wrapped")
            return
        if not isinstance(command, str):
            self.add("unparseable", "command not a string")
            return
        if not command.strip():
            self.add("unparseable", "empty command")  # records nothing (#6938)
            return
        lexer = Lexer(command)
        try:
            toks = trim_newlines(lexer.lex())
        except ParseError as exc:
            self.add("unparseable", exc.args[0])
            return
        words = [t.word for t in toks if t.kind == "WORD"]
        if (lexer.comments or len(toks) != 3 or len(words) != 3
                or any(w.dynamic or w.constructs for w in words)
                or words[0].text not in WRAPPER_SHELLS or words[1].text not in WRAPPER_FLAGS):
            self.add("not_allowed", "command not wrapped")
            return
        self.audit_script(words[2].text, 0)

    def audit_script(self, code, depth):
        # An inner script that ends, after any trailing spaces or tabs, in an
        # odd run of backslashes is refused: under -c, sh, zsh and the system
        # bash drop a final unpaired backslash and Homebrew's bash keeps it,
        # so `..\` is the workspace's parent to one and a missing child of it
        # to another (#6981). The lexer refuses the bare case as well.
        tail = code.rstrip(" \t")
        if (len(tail) - len(tail.rstrip("\\"))) % 2:
            self.add("unparseable", "unterminated quote")
        lexer = Lexer(code)
        try:
            toks = lexer.lex()
        except ParseError as exc:
            self.add("unparseable", exc.args[0])
            return
        if lexer.comments:
            self.add("not_allowed", "comment")
        self.audit_tokens(toks, depth, top=True)

    def audit_tokens(self, toks, depth, top=False):
        """One program, or a pipeline of programs joined by `|`. Any other
        operator is a finding; so is any redirect, whose target is still
        placed (a fd duplication and a here-string are not paths)."""
        if depth > MAX_DEPTH:
            self.add("unresolvable", "nesting too deep")
            return
        toks = trim_newlines(toks)
        segments, cur, after_pipe, k = [], [], False, 0
        while k < len(toks):
            t = toks[k]
            k += 1
            if t.kind == "WORD":
                cur.append(t.word)
                after_pipe = False
                continue
            op = "\n" if t.kind == "NL" else t.value
            if op in REDIRECT_OPS:
                self.add("not_allowed", "heredoc" if op in HEREDOC_OPS else "redirect")
                if k >= len(toks) or toks[k].kind != "WORD":
                    self.add("unparseable", "missing redirect target")
                    continue
                target = toks[k].word
                k += 1
                self.check_word(target, depth)
                if op in HEREDOC_OPS or op == "<<<":
                    continue
                if op in (">&", "<&") and FD_TARGET_RE.fullmatch(target.text):
                    continue
                self.check_file_arg(target, "redirect target")
                continue
            if op in PIPES:
                if op == "|&":
                    self.add("not_allowed", "redirect")
                if not cur:
                    self.add("unparseable", "empty command")
                segments.append(cur)
                cur = []
                after_pipe = True
                continue
            # a newline, ; & && || ;; and parentheses: refused
            if op in ("(", ")"):
                self.add("not_allowed", "subshell")
            else:
                self.add("not_allowed", "separator")
                if after_pipe and not cur:
                    self.add("unparseable", "empty command")
            segments.append(cur)
            cur = []
            after_pipe = False
        if after_pipe and not cur:
            self.add("unparseable", "empty command")
        segments.append(cur)
        if top and not any(segments):
            self.add("unparseable", "empty command")
        for seg in segments:
            for w in seg:
                self.check_word(w, depth)
            if seg:
                self.check_program(seg)

    def check_word(self, w, depth):
        """Constructs, globs, `~` and a leading `=` (zsh) are refused in every
        word, data included; a substitution's own commands are judged too."""
        for name in w.constructs:
            self.add("unresolvable", name)
        for sub in w.subs:
            self.audit_tokens(sub, depth + 1)
        for k, (c, unq) in enumerate(w.chars):
            if not unq:
                continue
            if c in GLOB_CHARS:
                self.add("unresolvable", "glob")
            elif c == "~":
                self.add("not_allowed", "tilde")
            elif c == "=" and k == 0:
                self.add("unresolvable", "equals expansion")

    def check_program(self, words):
        i = 0
        while i < len(words) and is_assignment(words[i]):
            self.add("not_allowed", "variable assignment")
            i += 1
        if i == len(words):
            return
        prog, args = words[i], words[i + 1:]
        if prog.dynamic:
            return  # its construct is already a finding
        name = prog.text
        base = name.rsplit("/", 1)[-1]
        if base == "git":
            self.add("git", "git")
        elif base in NETWORK_PROGRAMS:
            self.add("network", base)
        elif base in CD_PROGRAMS:
            self.add("not_allowed", "cd")
        elif name == VERIFIER_INTERPRETER and self.is_verifier(args):
            self.check_verifier(args[1:])
        elif base in INTERPRETERS or PYTHON_RE.match(base):
            self.add("not_allowed", "interpreter not allowed")
        elif name == "sed":
            self.check_sed(args)
        elif name in PROGRAMS:
            self.check_options(PROGRAMS[name], args)
        else:
            self.add("not_allowed", "program not allowed")

    def is_verifier(self, args):
        """`python3 <verifier>`: the script word, with no interpreter option
        before it, is the workspace's verifier by filesystem identity."""
        if not args or args[0].dynamic or args[0].text.startswith("-"):
            return False
        r = self.resolve(args[0].text, self.cwd)
        return r is not None and self.verifier.is_(r)

    def check_verifier(self, opts):
        """Exactly one of the verifier's two option sets, each option once, as
        `--opt VALUE` or `--opt=VALUE`; every value but --project's is a file
        argument. --workspace is refused: the run is in the workspace root."""
        keys, j = [], 0
        while j < len(opts):
            w = opts[j]
            j += 1
            key, eq, _ = w.text.partition("=")
            if w.dynamic or key not in VERIFIER_OPTIONS:
                self.add("not_allowed", "option not allowed")
                continue
            keys.append(key)
            if eq:
                value = Word()
                value.chars = w.chars[len(key) + 1:]
            elif j < len(opts):
                value = opts[j]
                j += 1
            else:
                self.add("not_allowed", "option not allowed")
                continue
            if key != "--project":
                self.check_file_arg(value)
            if key == "--diagnostics" and not value.dynamic:
                # the verifier writes this file: never beside itself (#6936),
                # nor as a file Codex reads as configuration (#6977)
                r = self.resolve(value.text, self.cwd)
                if r is not None and self.in_verifier_dir(r):
                    self.add("not_allowed", "diagnostics in verifier directory")
                if r is not None and self.project_config(r):
                    self.add("not_allowed", "diagnostics to project configuration")
        if len(keys) != len(set(keys)) or frozenset(keys) not in VERIFIER_FORMS:
            self.add("not_allowed", "option not allowed")

    def check_sed(self, args):
        """`sed -n 'SCRIPT' FILE...` and nothing else; SCRIPT is print-only."""
        if len(args) < 2 or args[0].dynamic or args[0].text != "-n":
            self.add("not_allowed", "option not allowed")
            return
        script = args[1]
        if script.dynamic or not SED_SCRIPT_RE.fullmatch(script.text):
            self.add("not_allowed", "sed script not allowed")
        for w in args[2:]:
            if not w.dynamic and w.text.startswith("-") and w.text != "-":
                self.add("not_allowed", "option not allowed")
            elif w.text != "-":
                self.check_file_arg(w)

    def check_options(self, spec, args):
        """Options first (`--` may end them), then operands. An option after an
        operand is refused: GNU tools would read it as an option and BSD tools
        as a file, so the audit could not say which. Every operand but a
        search pattern and `-` (standard input) is a file argument."""
        operands, pattern_given, no_pattern = [], False, False
        done = after_dashes = False
        j = 0
        while j < len(args):
            w = args[j]
            j += 1
            t = w.text
            if done:
                if not after_dashes and not w.dynamic and t.startswith("-") and t != "-":
                    self.add("not_allowed", "option not allowed")
                else:
                    operands.append(w)
                continue
            if w.dynamic or t == "-" or not t.startswith("-"):
                operands.append(w)
                done = True
                continue
            if t == "--":
                done = after_dashes = True
                continue
            if t.startswith("--"):
                key, eq, _ = t.partition("=")
                if key in spec.longs and not eq:
                    no_pattern = no_pattern or key in spec.no_pattern
                elif key in spec.long_values:
                    pattern_given = pattern_given or key in spec.pattern_opts
                    if not eq:
                        if j >= len(args):
                            self.add("not_allowed", "option not allowed")
                        j += 1
                elif key not in spec.long_optional:
                    self.add("not_allowed", "option not allowed")
                continue
            if spec.numeric and NUMERIC_OPT_RE.fullmatch(t):
                continue
            for k in range(1, len(t)):
                ch = t[k]
                if ch in spec.flags:
                    continue
                if ch in spec.values:
                    pattern_given = pattern_given or ch in spec.pattern_opts
                    if k == len(t) - 1:
                        if j >= len(args):
                            self.add("not_allowed", "option not allowed")
                        j += 1
                    break
                self.add("not_allowed", "option not allowed")
                break
        if spec.pattern and not pattern_given and not no_pattern and operands:
            operands = operands[1:]
        for w in operands:
            if w.text != "-":
                self.check_file_arg(w)

    def check_change_path(self, p):
        """A file change must stay inside the workspace and out of the
        verifier's directory (#6936): Python puts a script's own directory
        first on sys.path, so a module written beside the verifier would be
        imported by it, and the verifier is known by path, not by its bytes.
        Nor may it touch a file Codex reads as project configuration, which
        the review session would load (#6977). The source and the
        destination of a move are both judged."""
        via = []
        r = self.resolve(p, self.ws, via)
        if r is None:
            self.add("unparseable", "path not resolvable")
            return
        self.classify(r, "file change path", via)
        if self.in_verifier_dir(r):
            self.add("not_allowed", "file change in verifier directory")
        if self.project_config(r):
            self.add("not_allowed", "file change to project configuration")

    def in_verifier_dir(self, r):
        """The verifier itself, or anything under its directory, by identity."""
        return self.verifier_dir.contains(r) or self.verifier.is_(r)

    def check_cwd(self, value):
        """A recorded working directory, a path or a file:// URI, must be the
        workspace root by identity (#6934, #6945). Returns the resolved path,
        which paths in the command are then resolved from, or None."""
        path, via = cwd_path(value), []
        r = None if path is None else self.resolve(path, self.ws, via)
        if r is None:
            self.add("unparseable", "path not resolvable")
            return None
        if not self.classify(r, "command cwd", via) and not self.ws_anchor.is_(r):
            self.add("not_allowed", "command cwd")
        return r

    def audit_rollout_changes(self, changes):
        """The rollout's record of a file change: a map from path to a change
        of a known shape. Every path and every move destination is placed
        (#6936, #6946)."""
        if not isinstance(changes, dict) or not changes:
            self.add("unparseable", "file change without paths")
            return
        for path, val in changes.items():
            if not path:
                self.add("unparseable", "file change without paths")
            else:
                self.check_change_path(path)
            kind = val.get("type") if isinstance(val, dict) else None
            if not member(kind, CHANGE_SHAPES) or set(val) != CHANGE_SHAPES[kind]:
                self.add("unknown_item", "unknown file change shape")
            move = val.get("move_path") if isinstance(val, dict) else None
            if isinstance(move, str) and move:
                self.check_change_path(move)
            elif move is not None:
                self.add("unknown_item", "unknown file change shape")

    def audit_file_change(self, changes):
        if not isinstance(changes, list) or not changes:  # [] records nothing (#6938)
            self.add("unparseable", "file change without paths")
            return
        for ch in changes:
            if not isinstance(ch, dict) or not isinstance(ch.get("path"), str) or not ch["path"]:
                self.add("unparseable", "file change without paths")
                continue
            if set(ch) != EXEC_CHANGE_KEYS or not member(ch.get("kind"), EXEC_CHANGE_KINDS):
                self.add("unknown_item", "unknown file change shape")  # (#6946)
            paths = [ch["path"], ch.get("move_path")]
            if isinstance(ch.get("kind"), dict):
                paths.append(ch["kind"].get("move_path"))
            for p in paths:
                if isinstance(p, str) and p:
                    self.check_change_path(p)


URI_SCHEME_RE = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*:")
ROLLOUT_STAMP_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}-[0-9]{2}-[0-9]{2}")


def member(value, known):
    """`value in known` for a value from a log, which may not be hashable."""
    return isinstance(value, str) and value in known


def cwd_path(value):
    """The path a recorded working directory names: a plain path, or a
    file:// URI with no host. None for anything else."""
    if not isinstance(value, str) or not value:
        return None
    if not URI_SCHEME_RE.match(value):
        return value
    if not value.startswith("file:") or CONTROL_RE.search(value) or any(c in value for c in "\t\n"):
        return None
    try:
        u = urlsplit(value)
    except ValueError:
        return None
    if u.scheme != "file" or u.netloc not in ("", "localhost") or u.query or u.fragment:
        return None
    return unquote(u.path) or None


def lex_words(command):
    """The words a recorded command is, for comparing the event log with the
    rollout: an argv list as it is; a display string as the shell splits it,
    when it is only plain words; None when the two cannot be compared."""
    if isinstance(command, list):
        return command
    if not isinstance(command, str):
        return None
    try:
        toks = trim_newlines(Lexer(command).lex())  # as audit_command reads it
    except ParseError:
        return None
    if any(t.kind != "WORD" or t.word.dynamic or t.word.constructs for t in toks):
        return None
    return [t.word.text for t in toks] or None


class RolloutError(Exception):
    """The rollout cannot be audited; carries a fixed ERROR text."""


def find_rollout(codex_home, thread):
    """The one rollout file for this thread under <codex-home>/sessions/, by
    name, without following links below it and without a glob built from the
    id. A directory the search cannot list, or an entry whose type it cannot
    read, may hide a second rollout: the search fails (#6985)."""
    prefix, suffix = "rollout-", "-" + thread + ".jsonl"
    top = os.path.join(codex_home, "sessions")
    if not os.path.isdir(top):
        raise RolloutError("rollout not found")
    hits, stack = [], [top]
    try:
        while stack:
            with os.scandir(stack.pop()) as it:
                for e in it:
                    if e.is_dir(follow_symlinks=False):
                        stack.append(e.path)
                    elif (e.name.startswith(prefix) and e.name.endswith(suffix)
                          and ROLLOUT_STAMP_RE.fullmatch(e.name[len(prefix):-len(suffix)])):
                        hits.append(e.path)
    except OSError:
        raise RolloutError("rollout search failed")
    if not hits:
        raise RolloutError("rollout not found")
    if len(hits) > 1:
        raise RolloutError("rollout not unique")
    return hits[0]


class Rollout:
    """What the audit takes from a rollout: its commands and file changes, in
    one order (#6986), and the working directories it records. Records of a
    shape the audit does not know are findings on line 0; nothing is printed
    from it. Every record that carries a thread_id names the session's
    thread, and every item is in a turn an earlier turn_context records, so
    that the turn's working directory is checked (#6986)."""

    def __init__(self, path, thread, aud):
        try:
            with open(path, "rb") as fh:
                data = fh.read()
        except OSError:
            raise RolloutError("rollout unreadable")
        self.items, self.cwds = [], []  # items: (event-log item type, rollout item)
        self.thread, self.turns, self.turn_missing = thread, set(), False
        metas = []
        aud.line = 0
        for n, raw in enumerate(data.split(b"\n"), 1):
            if not raw.strip():
                continue
            try:
                rec = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, ValueError):
                raise RolloutError("rollout malformed record\t%d" % n)
            if not isinstance(rec, dict) or not isinstance(rec.get("payload"), dict):
                raise RolloutError("rollout malformed record\t%d" % n)
            self.record(rec.get("type"), rec["payload"], metas, aud)
        if len(metas) != 1:
            raise RolloutError("rollout session_meta not unique")
        meta = metas[0]
        if not member(meta.get("cli_version"), PINNED_CODEX_VERSIONS):
            raise RolloutError("codex version not pinned")
        if meta.get("id") != thread:
            raise RolloutError("rollout thread mismatch")
        if self.turn_missing:
            raise RolloutError("rollout turn without context")

    def record(self, rtype, p, metas, aud):
        if "thread_id" in p and p["thread_id"] != self.thread:  # any record (#6986)
            raise RolloutError("rollout thread mismatch")
        known = ROLLOUT_RECORDS.get(rtype, False) if isinstance(rtype, str) else False
        if known is False or (known is not None and not member(p.get("type"), known)):
            aud.add("unknown_item", "unknown rollout record")
            return
        if rtype == "session_meta":
            metas.append(p)
            self.cwds.append(p.get("cwd"))
        elif rtype == "turn_context":
            self.cwds.append(p.get("cwd"))
            if isinstance(p.get("turn_id"), str) and p["turn_id"]:
                self.turns.add(p["turn_id"])
        elif rtype == "response_item" and p.get("type") == "custom_tool_call":
            if not member(p.get("name"), ROLLOUT_TOOLS):
                aud.add("unknown_item", "unknown rollout record")
        elif rtype == "event_msg" and p.get("type") == "item_completed":
            item = p.get("item")
            itype = item.get("type") if isinstance(item, dict) else None
            if p.get("thread_id") != self.thread:
                raise RolloutError("rollout thread mismatch")
            if not member(p.get("turn_id"), self.turns):
                self.turn_missing = True
            if not member(itype, ROLLOUT_ITEMS):
                aud.add("unknown_item", "unknown rollout record")
            elif itype == "CommandExecution":
                self.items.append(("command_execution", item))
                argv = item.get("command")
                if (set(item) != COMMAND_KEYS or not member(item.get("source"), COMMAND_SOURCES)
                        or not member(item.get("status"), COMMAND_STATUSES)
                        or not isinstance(argv, list) or not argv
                        or not all(isinstance(x, str) for x in argv)):
                    aud.add("unknown_item", "unknown rollout record")
            elif itype == "FileChange":
                self.items.append(("file_change", item))
                if set(item) != FILE_CHANGE_KEYS or not member(item.get("status"), FILE_CHANGE_STATUSES):
                    aud.add("unknown_item", "unknown rollout record")


def change_paths(aud, changes, rollout):
    """The resolved paths a file change names, for comparing the two logs."""
    if rollout:
        names = list(changes) if isinstance(changes, dict) else []
    else:
        names = [c.get("path") for c in changes if isinstance(c, dict)] if isinstance(changes, list) else []
    return {aud.resolve(x, aud.ws) for x in names if isinstance(x, str) and x}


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
        if e.split("\t")[0] not in ERRORS:
            raise VocabularyError()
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
    # The launcher writes the event log outside the workspace and outside
    # CODEX_HOME, and the rollout lives under CODEX_HOME, outside the
    # workspace too. Inside, an allowed file change could edit either, and
    # remove what only the event log shows: a command that never completed,
    # or a turn that never closed (#6976). Each tree is placed where it
    # physically is, following links, so a sessions/, archived_sessions/,
    # custody folder or rollout that is a link into the workspace is refused
    # as well (#6982); walk_path looks up nothing under a mount point.
    def inside(path, anchor):
        r = aud.resolve(path, os.getcwd())
        return r is not None and anchor.contains(r)

    events_path = args.events  # as it was opened
    if inside(events_path, aud.ws_anchor):
        return cannot_audit(out, "events file in workspace")
    if any(inside(os.path.join(codex_home, d), aud.ws_anchor)
           for d in ("", "sessions", "archived_sessions")):
        return cannot_audit(out, "codex home in workspace")
    if any(inside(c, aud.ws_anchor) for c in custody):
        return cannot_audit(out, "custody in workspace")
    if inside(events_path, aud.codex_home):
        return cannot_audit(out, "events file in codex home")

    events, malformed, end_line, parsed = 0, [], 0, []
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
        # An item's id is a non-empty string, so ids are compared as strings
        # only and no other value can stand in for one (#6984).
        item = ev.get("item")
        if (ev.get("type") in ITEM_EVENTS and isinstance(item, dict)
                and not (isinstance(item.get("id"), str) and item["id"])):
            malformed.append(n)
            continue
        parsed.append((n, ev))
    if malformed:
        return cannot_audit(out, *("malformed event\t%d" % n for n in malformed))
    thread_ids = [ev.get("thread_id") for _, ev in parsed if ev.get("type") == "thread.started"]
    threads = len(thread_ids)  # the thread id is never printed (#6933)
    if not threads:
        return cannot_audit(out, "no thread.started")
    if threads != 1:
        return cannot_audit(out, "thread id not unique")
    thread = thread_ids[0]
    if not isinstance(thread, str) or not THREAD_ID_RE.fullmatch(thread):
        return cannot_audit(out, "thread id not usable")
    try:
        path = find_rollout(codex_home, thread)
        if inside(path, aud.ws_anchor):  # a link into the workspace (#6982)
            return cannot_audit(out, "codex home in workspace")
        rollout = Rollout(path, thread, aud)
    except RolloutError as exc:
        return cannot_audit(out, exc.args[0])
    for value in rollout.cwds:  # the session's and each turn's directory (line 0)
        aud.check_cwd(value)
    aud.walk_workspace()  # line 0 (#6949)

    # An item id names one item. Once it completed, no record of that id may
    # follow, whatever its text or type, when either is a command or a file
    # change: a start after the completion would never complete and would
    # inherit it, and a second command or change under one id would have no
    # rollout record of its own, so nothing would say where it ran or what it
    # moved (#6971, #6984, #6986).
    finished = {}  # id -> whether it completed as a command or a file change
    for n, ev in parsed:
        item = ev.get("item")
        if ev.get("type") not in ITEM_EVENTS or not isinstance(item, dict):
            continue
        paired = member(item.get("type"), PAIRED_ITEM_TYPES)
        if item["id"] in finished and (paired or finished[item["id"]]):
            return cannot_audit(out, "rollout disagrees with event log")
        if ev["type"] == "item.completed":
            finished[item["id"]] = paired

    # Pair the event log's completed commands and file changes with the
    # rollout's, in one combined order; the two must describe the same
    # session (#6945, #6986).
    done = [(ev["item"]["type"], ev["item"]["id"]) for _, ev in parsed
            if ev.get("type") == "item.completed" and isinstance(ev.get("item"), dict)
            and member(ev["item"].get("type"), PAIRED_ITEM_TYPES)]
    if [kind for kind, _ in done] != [kind for kind, _ in rollout.items]:
        return cannot_audit(out, "rollout disagrees with event log")
    cmd_partner, change_partner = {}, {}
    for (kind, iid), (_, item) in zip(done, rollout.items):
        (cmd_partner if kind == "command_execution" else change_partner)[iid] = item
    # Every record of a paired id, started, updated or completed, must agree
    # with its rollout record: the same words, or the same path set (#6971).
    sightings = {}
    for n, ev in parsed:
        item = ev.get("item")
        if ev.get("type") in ITEM_EVENTS and isinstance(item, dict) \
                and member(item.get("type"), PAIRED_ITEM_TYPES):
            field = "command" if item["type"] == "command_execution" else "changes"
            sightings.setdefault((item["type"], item["id"]), []).append(item.get(field))
    for iid, item in cmd_partner.items():
        for value in sightings[("command_execution", iid)]:
            words = lex_words(value)  # text that is not plain words is a finding anyway
            if words is not None and words != item.get("command"):
                return cannot_audit(out, "rollout disagrees with event log")
    for iid, item in change_partner.items():
        paths = change_paths(aud, item.get("changes"), True)
        if any(change_paths(aud, value, False) != paths
               for value in sightings[("file_change", iid)]):
            return cannot_audit(out, "rollout disagrees with event log")
    # A command or file change the event log shows starting or updating but
    # never completing has no rollout record, so nothing says where it ran or
    # what it changed: the log is incomplete (#6964). Ids are compared within
    # the event log only; the rollout's ids are different.
    begun, completed = {}, set()
    for n, ev in parsed:
        item = ev.get("item")
        if (ev.get("type") not in ITEM_EVENTS or not isinstance(item, dict)
                or not member(item.get("type"), PAIRED_ITEM_TYPES)):
            continue
        key = (item["type"], item["id"])
        if ev.get("type") == "item.completed":
            completed.add(key)
        elif ev.get("type") in ("item.started", "item.updated"):
            begun.setdefault(key, n)
    not_completed = sorted(n for key, n in begun.items() if key not in completed)

    turns = TurnOrder()
    commands, refused, file_changes, messages, seen = set(), set(), set(), set(), set()
    argv_judged = set()
    for n, ev in parsed:
        aud.line = n
        etype = ev.get("type")
        if etype == "thread.started":
            pass  # counted above; the id is never printed (#6933)
        elif etype in ("turn.started", "turn.completed", "turn.failed", "error"):
            turns.event(etype, n)
        elif etype in ("item.started", "item.updated", "item.completed"):
            item = ev.get("item")
            if not isinstance(item, dict):
                aud.add("unparseable", "item without fields")
                continue
            itype = item.get("type")
            iid = item["id"]  # a non-empty string (#6984)
            if itype == "command_execution":
                commands.add(iid)
                command = item.get("command")
                cwd = item.get("cwd")
                sig = ("c", iid, json.dumps(command, sort_keys=True), json.dumps(cwd))
                if sig in seen:
                    continue
                seen.add(sig)
                before = len(aud.findings)
                # Every command must run in the workspace root: a working
                # directory the event log records, and the one the rollout
                # records, must name it (#6934, #6945). Paths resolve from it.
                cwd0 = ws
                if isinstance(cwd, str) and cwd:
                    cwd0 = aud.check_cwd(cwd) or cwd0
                # every sighting of a paired command is placed from the
                # directory the rollout records for it (#6964)
                partner = cmd_partner.get(iid)
                if partner is not None:
                    cwd0 = aud.check_cwd(partner.get("cwd")) or cwd0
                aud.audit_command(command, cwd0)
                if partner is not None and iid not in argv_judged:
                    argv_judged.add(iid)  # the argv the rollout records, judged alike
                    aud.audit_command(partner.get("command"), cwd0)
                if len(aud.findings) > before:
                    refused.add(iid)
            elif itype == "file_change":
                file_changes.add(iid)
                changes = item.get("changes")
                sig = ("f", iid, json.dumps(changes, sort_keys=True))
                if sig not in seen:
                    seen.add(sig)
                    aud.audit_file_change(changes)
                    partner = change_partner.pop(iid, None)
                    if partner is not None:  # paths, shapes and move destinations
                        aud.audit_rollout_changes(partner.get("changes"))
            elif member(itype, NETWORK_ITEM_TYPES):
                if ("n", iid) not in seen:
                    seen.add(("n", iid))
                    aud.add("network", itype + " item")
            elif member(itype, PLAIN_ITEM_TYPES):
                if itype == "agent_message":
                    messages.add(iid)
            elif ("u", iid) not in seen:
                seen.add(("u", iid))
                aud.add("unknown_item", "unknown item type")  # type never printed (#6933)
        else:
            aud.add("unknown_item", "unknown event type")  # type never printed (#6933)

    gaps = turns.finish(end_line) + [("item not completed", n) for n in not_completed]
    counts = {c: 0 for c in CATEGORIES}
    for line, category, detail in aud.findings:
        counts[category] += 1
        out("FINDING\t%s\t%d\t%s" % (category, line, detail))
    for reason, line in gaps:
        out("INCOMPLETE\t%s\t%d" % (reason, line))
    tally = {"events": events, "threads": threads, "turns": turns.started,
             "commands": len(commands), "commands_refused": len(refused),
             "file_changes": len(file_changes), "agent_messages": len(messages)}
    for k in COUNT_KEYS:
        out("%s %d" % (k, tally[k]))
    for c in CATEGORIES:
        out("category %s %d" % (c, counts[c]))
    if gaps:  # incomplete outranks findings and clean: the log is not the session
        out("AUDIT: INCOMPLETE")
        return 2
    if aud.findings:
        out("AUDIT: FINDINGS %d" % len(aud.findings))
        return 1
    out("AUDIT: CLEAN")
    return 0


class UsageError(Exception):
    """Malformed arguments; carries no argument text (#6990)."""


class Parser(argparse.ArgumentParser):
    """argparse prints a bad argument's text in its usage error on stderr:
    raise instead, so the audit prints one fixed error (#6990)."""

    def error(self, message):
        raise UsageError()


def main(argv=None):
    parser = Parser(description=__doc__, add_help=False)
    parser.add_argument("--events", required=True)
    parser.add_argument("--workspace", required=True)
    parser.add_argument("--codex-home", required=True)
    parser.add_argument("--custody", action="append", default=[])
    lines = []
    try:
        args = parser.parse_args(argv)
    except BaseException:  # nothing from an argument is printed (#6990)
        args = None
    try:
        if args is None:
            code = cannot_audit(lines.append, "invalid arguments")
        else:
            code = run(args, lines.append)  # run writes exactly one verdict, last
    except BaseException:  # never let a traceback print item-bearing text
        lines = ["ERROR\tinternal error", "AUDIT: CANNOT AUDIT"]
        code = 2
    sys.stdout.write("".join(line + "\n" for line in lines))
    sys.stdout.flush()
    return code


if __name__ == "__main__":
    sys.exit(main())
