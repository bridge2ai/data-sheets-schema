#!/usr/bin/env python3
# Purpose: audit the machine-readable event log of a blind Codex key-builder or
#   key-reviewer session against the benchmark v2 allowed-command list (spec
#   section 4, Audit; owner decision of 2026-12-16). The audit is default-deny:
#   a command passes only when it is Codex's shell wrapper around one allowed
#   program, or a pipeline of them joined by `|`, whose options are on that
#   program's list and whose every file argument is a literal relative path
#   with no `..` component (#6993). Everything else is a finding: another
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
#   completed (#6984, #6986). The protected trees are placed on the
#   filesystem as it is when the audit runs (#6937).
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
#   0 is not tied to an event-log line: a rollout record, a recorded session,
#   turn, thread-settings or environment directory (#7004), or the workspace
#   walk (#6949), which lstat-walks the workspace and finds any symbolic link,
#   hard link or special file, a directory it cannot list, anything in the
#   verifier's directory (found by identity) but the verifier, a verifier that
#   is not a regular file (#6968), and any project-configuration entry
#   (#6977).
#   The path rule (#6993): every path the session supplies (a file argument, a
#   redirect target, the verifier's script word and option values, a
#   file-change path and a move destination) is judged by its spelling, after
#   the shell's unquoting, and never resolved, stat-ed or read as a link. It
#   must be relative, with no `..` component; a file-change path may also be
#   the workspace path itself followed by `/` and such a remainder. A path
#   that breaks the rule is outside_workspace, or codex_sessions or custody
#   when its spelling names or passes through one of those trees on the way
#   (#6957, #6988); that category is read from the spelling alone, against the
#   operator's spelling and the realpath of codex home and each custody
#   folder, so an alias or a link's target is outside_workspace (#7005). Every
#   working directory the rollout records (the session's, each turn's, each
#   command's, the thread settings' and each world-state environment's) must
#   equal the workspace path exactly (#7004). The workspace path is one
#   string: the operator's --workspace, which must be an absolute path equal
#   to its own realpath (#7003). The audit resolves only the operator's inputs
#   (realpath, after a test of their spelling) and the protected trees
#   (component by component, as realpath does, testing each path against the
#   never-stat roots before each lstat and readlink: the mount points
#   AUTOMOUNT_ROOTS lists and the kernel's aliases of "/" ALIAS_ROOTS lists);
#   a path that would be looked up under one cannot be audited (#6956, #6967,
#   #6975, #6983, #7000). Placement is decided by filesystem identity (device
#   and inode), not by spelling (#6932). Below sessions/, archived_sessions/
#   and each custody folder the audit follows no link: any link there cannot
#   be audited (#6996). A control character anywhere in a command is a
#   finding, so the audit splits words as the shell does (#6944).
#   Completeness (#6938): every turn.started is closed by turn.completed or a
#   failure event (turn.failed, error) before the next turn.started, the log
#   ends on a completed turn, and every command or file change it shows
#   starting or updating also completes, since only a completed item has a
#   rollout record to place it (#6964). Exit 0 clean, 1 findings, 2 incomplete
#   or cannot audit (a fixed ERROR from ERRORS: a workspace not given as its
#   own realpath (#7003), the workspace, the event log or the rollout missing,
#   unreadable, ambiguous, unpinned or disagreeing, the event log or codex
#   home inside the workspace (#6976), codex home, its sessions or archived
#   sessions, a custody folder or the rollout physically inside the workspace,
#   or the event log inside codex home (#6982), the workspace inside codex
#   home, its sessions or archived sessions, or a custody folder (#7002), a
#   rollout search that cannot finish (#6985), invalid arguments, printed
#   without their text (#6990), an input or a protected tree spelled or linked
#   through a never-stat root (#6993, #7000), a link or an unreadable
#   directory below a protected root (#6996), or an internal error).
# Serves: issue #6771 (rules 1 and 3), #6934, #6935, #6936, #6937, #6939, #6941,
#   the review findings #6944-#6957, #6964-#6970, #6971-#6974,
#   #6975-#6980, #6981-#6990, #6993-#7000 and #7002-#7006, and section 4
#   (Audit) of notes/v9_recall_benchmark_v2_20261209/BENCHMARK_SPEC.md.
# Date: 2026-12-15; default-deny revision for the owner decision of 2026-12-16;
#   rollout, control-character and workspace-walk revision of 2026-12-16;
#   unfinished-item and verifier-kind revision of 2026-12-16; every-record
#   agreement revision of 2026-12-16; spelled never-stat, event-log location
#   and project-configuration revision of 2026-12-16; resolution, physical
#   location, item-id, combined-order and final-escape revision of 2026-12-16;
#   path-rule, alias-root and protected-tree-link revision of 2026-12-16;
#   canonical-workspace, workspace-placement and every-directory revision of
#   2026-12-17 (the owner's structural path decision of 2026-12-17).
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
# Spaces or tabs may follow the last separator (#6999), not another separator.
SED_SCRIPT_RE = re.compile(r"(?:" + _SED_CMD + r")(?:[;\n](?:" + _SED_CMD + r"))*(?:[;\n][ \t]*)?")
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
ERRORS = ("invalid arguments", "path under a never-stat root", "workspace not canonical",
          "workspace missing", "events file unreadable", "events file in workspace",
          "codex home in workspace", "custody in workspace", "events file in codex home",
          "workspace in protected tree", "symbolic link in protected tree",
          "protected tree not readable", "malformed event",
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
# volume (#6956). The audit looks up no path under one, unless it is one of
# the operator's inputs (the workspace, codex home, a custody folder or the
# event log), under one, or an ancestor of one (#6975, #6983). Compared
# casefolded, so a doubtful spelling is never looked up.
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


# The kernel's aliases of "/" on macOS (#6993, #6994): /.nofollow/<path> and
# /.resolve/<flags>/<path> name <path>, and /.vol/<device>/<inode> names a
# file by its identity, after which `..` goes to its physical parent, not to
# the name spelled before it. Never looked up, with no exception. Directly
# under "/", compared casefolded.
ALIAS_ROOTS = ("/.vol", "/.nofollow", "/.resolve")


def lexically_under(p, root):
    p, root = p.casefold(), root.casefold().rstrip("/")
    return p == root or p.startswith(root + "/") or root == ""


def never_stat(p, keep):
    """Absolute path p is never looked up: under an alias of "/", or under a
    mount point and not one of `keep`, under one or above one (#6956, #6983,
    #6993)."""
    if any(lexically_under(p, a) for a in ALIAS_ROOTS):
        return True
    if not any(lexically_under(p, m) for m in AUTOMOUNT_ROOTS):
        return False
    return not any(lexically_under(p, k) or lexically_under(k, p) for k in keep)


def lexical_names(path):
    """The names absolute or relative `path` spells, in order, with empty and
    `.` components dropped and a `..` dropping the name before it; nothing
    is looked up. Each step's names, as the list grows and shrinks."""
    names, steps = [], []
    for name in path.split("/"):
        if name in ("", "."):
            continue
        if name == "..":
            if names:
                names.pop()
        else:
            names.append(name)
        steps.append(list(names))
    return names, steps


def lexical(path):
    """Absolute `path` normalized by its spelling alone (see lexical_names)."""
    return "/" + "/".join(lexical_names(path)[0])


def spelled_never_stat(path, keep):
    """The test of an operator input's spelling, made before any lookup of it
    (#6993, #7000): absolute `path` is walked as lexical_names walks it, and
    is refused when any path on the way is never looked up."""
    return any(never_stat("/" + "/".join(step), keep) for step in lexical_names(path)[1] if step)


class NeverStat(Exception):
    """walk_path would look up a path under a never-stat root: the path cannot
    be placed (#6993)."""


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
    def __init__(self, ws, codex_home, custody, home, codex_home_also=(), custody_also=(),
                 keep_also=()):
        """ws, codex_home and custody resolved; home as `~` expands, unresolved.
        ws is the one workspace path a recorded directory may equal and a
        file-change path may begin with: the operator gives it as its own
        realpath (#7003). The *_also arguments are the protected trees as the
        operator spelled them (#6993)."""
        self.ws = ws
        self.home = home
        self._ids = {}
        # the operator's inputs: never-stat exceptions for the placement walk
        self.keep = [ws, codex_home, *custody, *codex_home_also, *custody_also, *keep_also]
        self.ws_anchor = Anchor(ws, self.ident)
        self.codex_home = Anchor(codex_home, self.ident)
        self.codex_roots = list(dict.fromkeys([codex_home, *codex_home_also]))
        self.session_roots = [os.path.join(h, d) for h in self.codex_roots
                              for d in ("sessions", "archived_sessions")]
        self.custody_roots = list(dict.fromkeys([*custody, *custody_also]))
        self.line = 0
        self.findings = []
        self._seen = set()

    def automount(self, p):
        """Never looked up (#6956, #6983, #6993): see never_stat."""
        return never_stat(p, self.keep)

    def walk_path(self, path):
        """Resolve absolute `path` as os.path.realpath (non-strict) does,
        component by component, following symbolic links and applying a `..`
        to the path resolved so far, as the kernel does (#6983); but ask
        automount() before each lstat and readlink, and raise NeverStat when
        it refuses, with nothing looked up (#6993). Only the protected trees
        are placed this way; no path the session supplies is resolved."""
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
                raise NeverStat()
            try:
                link = stat.S_ISLNK(os.lstat(new).st_mode)
            except OSError:  # missing or unreadable: kept as spelled, as realpath does
                link = None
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

    def ident(self, p):
        if p not in self._ids:
            self._ids[p] = None if self.automount(p) else identity(p)
        return self._ids[p]

    # -- the only place a finding is recorded ---------------------------------
    def add(self, category, detail):
        if category not in CATEGORIES or detail not in FIXED_DETAILS:
            raise VocabularyError()
        key = (self.line, category, detail)
        if key not in self._seen:
            self._seen.add(key)
            self.findings.append(key)

    # -- paths ----------------------------------------------------------------
    # The path rule (#6993): every path the session supplies is judged by its
    # spelling, after the shell's unquoting, and nothing is looked up. It must
    # be relative with no `..` component; a file-change path may also be the
    # workspace path itself, then `/`, then such a remainder (#7003: that one
    # string, no other spelling of it). `-` (standard input), a search
    # pattern and a sed script are not paths.
    def parts_below(self, text, absolute_ok=False):
        """The names below the workspace root that `text` spells, empty and
        `.` components dropped, when it obeys the path rule; else None."""
        rest = text
        if text.startswith("/"):
            if not absolute_ok:
                return None
            w = self.ws
            if not (text.startswith(w + "/") and text[len(w) + 1:][:1] not in ("", "/")):
                return None
            rest = text[len(w) + 1:]
        names = rest.split("/")
        if ".." in names:
            return None
        return [n for n in names if n not in ("", ".")]

    def category(self, text):
        """The categories of a path that breaks the rule, by its spelling alone:
        codex_sessions when a path on the way, or the path it ends at, lies
        under sessions/ or archived_sessions/ or is codex home itself (#6957);
        custody when one lies under a custody folder; else outside_workspace.
        An ancestor of the path it ends at does not count: passing through
        the home directory is not a detour through codex home (#6988). A
        relative path is read from the workspace root. Compared casefolded, so
        a doubtful spelling counts as a match, and by spelling alone: against
        the operator's spelling and the realpath of codex home and of each
        custody folder, sessions/ and archived_sessions/ joined to the former.
        An alias of "/" or the target of a link is not among them, so a path
        spelled that way is outside_workspace, still a finding (#7005)."""
        joined = text if text.startswith("/") else self.ws + "/" + text
        steps = ["/" + "/".join(s) for s in lexical_names(joined)[1]]
        end = steps[-1] if steps else "/"
        tested = [p for p in steps if not lexically_under(end, p)] + [end]
        hits = []
        if any(lexically_under(p, s) for p in tested for s in self.session_roots) or any(
                p.casefold() == lexical(h).casefold() for p in tested for h in self.codex_roots):
            hits.append("codex_sessions")
        if any(lexically_under(p, c) for p in tested for c in self.custody_roots):
            hits.append("custody")
        return hits or ["outside_workspace"]

    def place(self, text, detail, absolute_ok=False):
        """Judge one path the session supplies: a finding when it breaks the
        rule. Returns the names below the root, or None."""
        parts = self.parts_below(text, absolute_ok)
        if parts is None:
            for c in self.category(text):
                self.add(c, detail)
        return parts

    def expand_tilde(self, text):
        """`~` as the shell expands it, by spelling: the home directory as
        `~` gives it, and `~NAME` beside it; no user database is read."""
        head, sep, rest = text.partition("/")
        base = self.home if head == "~" else os.path.join(os.path.dirname(self.home), head[1:])
        return base + sep + rest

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

    def check_file_arg(self, w, detail="path argument"):
        """A file argument must obey the path rule. Its position comes from the
        program's grammar, never from whether it exists (#6943). An unquoted
        `~` or glob is already a finding; the path it names is still placed,
        so that rule 1 reports a read of the session directory."""
        if w.dynamic:
            return  # its construct is already a finding
        text = w.text
        if w.chars and w.chars[0] == ("~", True):
            text = self.expand_tilde(text)
        self.place(text, detail)

    # -- commands ---------------------------------------------------------------
    def audit_command(self, command):
        """Accept only Codex's wrapper, `<shell> -lc|-c <command>`, and judge
        the command inside it (#6934-#6937). Its paths are judged by spelling,
        whatever working directory it records (#6993)."""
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
        elif name == VERIFIER_INTERPRETER:
            # the script word is a path the session supplies (#6995)
            script = (args[0] if args and not args[0].dynamic
                      and not args[0].text.startswith("-") else None)
            if script is not None:
                self.check_file_arg(script)
            if script is not None and self.is_verifier(script):
                self.check_verifier(args[1:])
            else:
                self.add("not_allowed", "interpreter not allowed")
        elif base in INTERPRETERS or PYTHON_RE.match(base):
            self.add("not_allowed", "interpreter not allowed")
        elif name == "sed":
            self.check_sed(args)
        elif name in PROGRAMS:
            self.check_options(PROGRAMS[name], args)
        else:
            self.add("not_allowed", "program not allowed")

    def is_verifier(self, w):
        """`python3 <verifier>`: the script word, with no interpreter option
        before it, spells the verifier's workspace path, name for name, in
        the path rule's terms (#6993, #6995). Another spelling is another
        script."""
        return self.parts_below(w.text) == VERIFIER.split("/")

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
                parts = self.parts_below(value.text)
                if parts is not None and self.in_verifier_dir(parts):
                    self.add("not_allowed", "diagnostics in verifier directory")
                if parts is not None and self.project_config(parts):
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
        """A file change must stay inside the workspace, by the path rule, where
        a path may also be the workspace path itself followed by `/` and a
        relative remainder (#6946, #6993), and out of the verifier's
        directory (#6936): Python puts a script's own directory first on
        sys.path, so a module written beside the verifier would be imported
        by it, and the verifier is known by path, not by its bytes. Nor may
        it touch a file Codex reads as project configuration, which the
        review session would load (#6977). The source and the destination of
        a move are both judged."""
        parts = self.place(p, "file change path", absolute_ok=True)
        if parts is not None and self.in_verifier_dir(parts):
            self.add("not_allowed", "file change in verifier directory")
        if parts is not None and self.project_config(parts):
            self.add("not_allowed", "file change to project configuration")

    @staticmethod
    def in_verifier_dir(parts):
        """The verifier's directory, or anything under it, the verifier
        included: names below the root compared casefolded, since a
        case-insensitive volume resolves Scripts/AdHoc to it (#6968)."""
        vdir = os.path.dirname(VERIFIER).split("/")
        return [c.casefold() for c in parts[:len(vdir)]] == vdir

    @staticmethod
    def project_config(parts):
        """Names below the root that are, or lie under, an entry named in
        PROJECT_NAMES, at any depth (#6977)."""
        return any(c.casefold() in PROJECT_NAMES for c in parts)

    def check_cwd(self, value):
        """A recorded working directory, a path or a file:// URI, must equal
        the workspace path exactly, byte for byte (#6934, #6945, #6993): the
        one string the operator gave, its own realpath (#7003). A
        `..` component or a path outside is placed like a file argument; a
        directory below the root, another spelling of it with repeated or
        trailing slashes, or a relative path is not_allowed."""
        path = cwd_path(value)
        if path is None:
            self.add("unparseable", "path not resolvable")
            return
        if path == self.ws:
            return
        names = path.split("/")
        below = [n for n in names if n not in ("", ".")]
        ws_names = [n for n in self.ws.split("/") if n]
        if ".." not in names and (not path.startswith("/") or below[:len(ws_names)] == ws_names):
            self.add("not_allowed", "command cwd")
            return
        for c in self.category(path):
            self.add(c, "command cwd")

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


def scan_tree(top, fail, on_file=None):
    """Walk the tree under `top` without following links (#6985, #6996). A
    symbolic link anywhere below it, whatever it leads to, raises `symbolic
    link in protected tree`: a link there could put an earlier rollout or a
    key where a search of the workspace reads it, or hide a second rollout.
    A directory it cannot list, or an entry whose type it cannot read,
    raises `fail`. Every entry that is not a directory goes to on_file."""
    stack = [top]
    try:
        while stack:
            with os.scandir(stack.pop()) as it:
                for e in it:
                    if e.is_symlink():
                        raise RolloutError("symbolic link in protected tree")
                    if e.is_dir(follow_symlinks=False):
                        stack.append(e.path)
                    elif on_file is not None:
                        on_file(e)
    except OSError:
        raise RolloutError(fail)


def find_rollout(codex_home, thread):
    """The one rollout file for this thread under <codex-home>/sessions/, by
    name, without following links below it and without a glob built from the
    id. A directory the search cannot list, or an entry whose type it cannot
    read, may hide a second rollout: the search fails (#6985). A link below
    sessions/ cannot be audited (#6996)."""
    prefix, suffix = "rollout-", "-" + thread + ".jsonl"
    top = os.path.join(codex_home, "sessions")
    if not os.path.isdir(top):
        raise RolloutError("rollout not found")
    hits = []

    def hit(e):
        if (e.name.startswith(prefix) and e.name.endswith(suffix)
                and ROLLOUT_STAMP_RE.fullmatch(e.name[len(prefix):-len(suffix)])):
            hits.append(e.path)

    scan_tree(top, "rollout search failed", hit)
    if not hits:
        raise RolloutError("rollout not found")
    if len(hits) > 1:
        raise RolloutError("rollout not unique")
    return hits[0]


class Rollout:
    """What the audit takes from a rollout: its commands and file changes, in
    one order (#6986), and the working directories it records: the session's,
    each turn's, and, where present, the thread settings' and each
    world-state environment's (#7004); each command's is on its item. Records of a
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
        elif rtype == "event_msg" and p.get("type") == "thread_settings_applied":
            settings = p.get("thread_settings")  # (#7004)
            if isinstance(settings, dict) and "cwd" in settings:
                self.cwds.append(settings["cwd"])
        elif rtype == "world_state":
            state = p.get("state")  # every environment's directory, `local` in 0.174.0 (#7004)
            envs = state.get("environments") if isinstance(state, dict) else None
            envs = envs.get("environments") if isinstance(envs, dict) else None
            for entry in envs.values() if isinstance(envs, dict) else ():
                if isinstance(entry, dict) and "cwd" in entry:
                    self.cwds.append(entry["cwd"])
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
    """The paths a file change names, for comparing the two logs: by the names
    below the root where a path obeys the path rule, else as written. Nothing
    is resolved (#6993)."""
    if rollout:
        names = list(changes) if isinstance(changes, dict) else []
    else:
        names = [c.get("path") for c in changes if isinstance(c, dict)] if isinstance(changes, list) else []
    keys = set()
    for x in names:
        if isinstance(x, str) and x:
            parts = aud.parts_below(x, absolute_ok=True)
            keys.add(("raw", x) if parts is None else ("in",) + tuple(parts))
    return keys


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


def spelled_input(path):
    """An operator input as an absolute path, by its spelling: `~` expanded
    from HOME, a relative path joined to the working directory. Nothing is
    looked up."""
    path = os.path.expanduser(path)
    return path if path.startswith("/") else os.path.join(os.getcwd(), path)


def run(args, out):
    # The operator's inputs come from the launcher, not the session, but the
    # audit resolves them, so each is first tested by its spelling, before any
    # realpath, lstat or scandir: one whose spelling passes through a
    # never-stat root other than on the way to one of the inputs cannot be
    # audited (#6993, #7000). Then each is resolved with realpath, which
    # follows the operator's links without the test.
    spelled = {"ws": spelled_input(args.workspace), "home": spelled_input(args.codex_home),
               "events": spelled_input(args.events)}
    spelled_custody = [spelled_input(c) for c in args.custody]
    named = [*spelled.values(), *spelled_custody]
    keep = [lexical(p) for p in named]
    if any(spelled_never_stat(p, keep) for p in named):
        return cannot_audit(out, "path under a never-stat root")
    # A recorded directory and a file-change prefix are compared with one
    # string, so the operator gives the workspace as an absolute path that is
    # its own realpath: no trailing or repeated slash, no `.` or `..`
    # component and no link in it. The lexical form of another spelling can
    # name another directory, as a `..` after a link does (#7003). A spelling
    # that is not absolute is refused before realpath is asked.
    ws = args.workspace
    if not ws.startswith("/") or os.path.realpath(ws) != ws:
        return cannot_audit(out, "workspace not canonical")
    if not os.path.isdir(ws):
        return cannot_audit(out, "workspace missing")
    try:
        with open(spelled["events"], "rb") as fh:
            data = fh.read()
    except OSError:
        return cannot_audit(out, "events file unreadable")
    home = os.path.normpath(os.path.expanduser("~"))  # as `~` expands; not resolved
    codex_home = os.path.realpath(spelled["home"])
    custody = [os.path.realpath(c) for c in spelled_custody]
    aud = Auditor(ws, codex_home, custody, home, codex_home_also=[keep[1]], custody_also=keep[3:],
                  keep_also=[keep[2], os.path.realpath(spelled["events"])])
    # The launcher writes the event log outside the workspace and outside
    # CODEX_HOME, and the rollout lives under CODEX_HOME, outside the
    # workspace too. Inside, an allowed file change could edit either, and
    # remove what only the event log shows: a command that never completed,
    # or a turn that never closed (#6976). Each tree is placed where it
    # physically is, following links, so a sessions/, archived_sessions/,
    # custody folder or rollout that is a link into the workspace is refused
    # as well (#6982). walk_path looks up nothing under a never-stat root:
    # a tree whose place would need such a lookup cannot be audited (#6993).
    try:
        events_at = aud.walk_path(spelled["events"])
        trees = {d: aud.walk_path(os.path.join(codex_home, d)) if d else aud.walk_path(codex_home)
                 for d in ("", "sessions", "archived_sessions")}
        custody_at = [aud.walk_path(c) for c in custody]
    except NeverStat:
        return cannot_audit(out, "path under a never-stat root")
    if aud.ws_anchor.contains(events_at):
        return cannot_audit(out, "events file in workspace")
    if any(aud.ws_anchor.contains(r) for r in trees.values()):
        return cannot_audit(out, "codex home in workspace")
    if any(aud.ws_anchor.contains(r) for r in custody_at):
        return cannot_audit(out, "custody in workspace")
    if aud.codex_home.contains(events_at):
        return cannot_audit(out, "events file in codex home")
    # The reverse too (#7002): a workspace inside codex home, its sessions/
    # or archived_sessions/, or a custody folder, each placed where it
    # physically is and compared by identity. There a relative read of `.`
    # reads that tree's other files, earlier rollouts or keys, and Codex
    # writes its own files under codex home. A tree that is the workspace is
    # refused above, as a tree inside it.
    if any(Anchor(t, aud.ident).contains(ws) for t in [*trees.values(), *custody_at]):
        return cannot_audit(out, "workspace in protected tree")
    # Below those roots the audit follows no link: a link anywhere under
    # archived_sessions/ or a custody folder cannot be audited, and neither
    # can a directory there it cannot list (#6996). sessions/ is walked by
    # the rollout search, with the same rule.
    try:
        for top in [trees["archived_sessions"], *custody_at]:
            if os.path.isdir(top):
                scan_tree(top, "protected tree not readable")
    except RolloutError as exc:
        return cannot_audit(out, exc.args[0])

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
        if aud.ws_anchor.contains(aud.walk_path(path)):  # (#6982)
            return cannot_audit(out, "codex home in workspace")
        rollout = Rollout(path, thread, aud)
    except NeverStat:
        return cannot_audit(out, "path under a never-stat root")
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
                # records, must be the workspace path (#6934, #6945, #6993).
                # Its paths are judged by their spelling, whatever it records.
                if isinstance(cwd, str) and cwd:
                    aud.check_cwd(cwd)
                partner = cmd_partner.get(iid)
                if partner is not None:
                    aud.check_cwd(partner.get("cwd"))
                aud.audit_command(command)
                if partner is not None and iid not in argv_judged:
                    argv_judged.add(iid)  # the argv the rollout records, judged alike
                    aud.audit_command(partner.get("command"))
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
