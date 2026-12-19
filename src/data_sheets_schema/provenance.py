"""Provenance records for D4D generation runs.

Every generation run should leave a machine-readable record of what produced it:
the schema it was built against, the model that wrote it, the exact input bytes,
the software and hardware, and the validation results.

Two modes, and the distinction is load-bearing:

- ``live`` — written as part of the generation run. Every field is observed.
- ``reconstructed`` — derived afterwards from artefacts on disk. Some fields are
  recoverable (model, from the record header), some are not (the byte state of
  an input bundle that has since been regenerated).

A reconstructed record **must not** present a present-day observation as if it
were the run's own. A source may have changed since the run; its current hash
does not establish the consumed bytes. Unverified fields are listed under
``unrecoverable`` with the reason, never silently filled.
"""

from __future__ import annotations

import functools
import hashlib
import itertools
import os
import platform
import re
import subprocess
import sys
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from data_sheets_schema.registry import AUTO, manifest_declared_unused
from data_sheets_schema.corpus import AUTO as SOURCE_MANIFEST_AUTO

RECORD_VERSION = 1
CONCAT_DIR = Path("data/d4d_concatenated")
FULL_SCHEMA = Path("src/data_sheets_schema/schema/data_sheets_schema_all.yaml")
CORE_SCHEMA = Path("src/data_sheets_schema/schema/data_sheets_schema_core_all.yaml")
SOURCE_MANIFEST = Path("data/preprocessed/source_manifest.yaml")
SOURCE_SCHEMA = Path("src/data_sheets_schema/schema/data_sheets_schema.yaml")
CORE_SOURCE_SCHEMA = Path("src/data_sheets_schema/schema/data_sheets_schema_core.yaml")

# The GitHub D4D assistant already centralises model settings here, and hashes
# its prompts. Both generation paths read this file rather than each declaring
# its own model and temperature, so the two cannot drift into being different
# procedures that claim to be the same one.
DETERMINISTIC_CONFIG = Path(".github/workflows/d4d_assistant_deterministic.config")

# The assistant hashes with SHA-256; the 33 run records written before this
# module existed use md5 for input bundles. Rather than silently mixing them,
# each hash field names its algorithm: prompts (new) use sha256, input bundles
# keep md5 so existing records stay comparable. Unifying on sha256 means
# rewriting those records and is deliberately left as a separate decision.
# One algorithm. The record format previously used sha256 for prompts and md5
# for inputs, artifacts and schemas — deliberate at the time (the GitHub
# assistant used sha256; 33 existing records used md5) but historical rather than
# principled, and md5 is not a defensible integrity hash in 2026.
#
# Switching the writer alone would have been a silent corpus-wide regression: 82
# of 89 records carry md5-bound validation verdicts, and `validation_status`
# re-hashes to detect staleness, so every one would have reported STALE. Readers
# are therefore algorithm-agnostic — they verify with whichever hash the record
# carries — and existing records are migrated only after their recorded md5 is
# confirmed to still match, which proves the bytes are the ones it described.
HASH_ALGORITHM = "sha256"
PROMPT_HASH = "sha256"
INPUT_HASH = "md5"

# Header fields carrying model/runtime identity.
HEADER_FIELDS = ("Generation Method", "Agent runtime", "Provider", "Model",
                 "Reasoning effort", "Mode", "Temperature", "Generated",
                 "Source bundle", "Source", "Source manifest", "Schema",
                 "Prior D4D factual reuse", "Arm",
                 # `Prompt` was absent, so `parse_header` silently discarded
                 # the one field a historical prompt could be recovered from
                 # (#399). 15 records carry it and read as carrying nothing.
                 "Prompt", "Prompt components",
                 # The core record's link to the full record it was projected
                 # from (#515). Present in substance in every core record and
                 # discarded by `parse_header` in all of them, because the key
                 # was never listed — the same silent drop `Prompt` suffered
                 # until #399. It was also spelled four ways across one arm,
                 # which is what "use exactly, except add two lines" produces
                 # when fifteen runs each resolve the contradiction alone.
                 "Sources", "Phase 4 reconciliation")


def _resource(path):
    """A resource constant resolved for reading (#1301); anything else as is."""
    if not path:
        return path
    from data_sheets_schema.resources import resource_path
    return resource_path(path)


def _md5(path: Path) -> str | None:
    path = _resource(path)
    if not path or not path.exists():
        return None
    h = hashlib.md5()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _sha256(path: Path) -> str | None:
    path = _resource(path)
    if not path or not path.exists():
        return None
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_generation_config(path: Path = DETERMINISTIC_CONFIG) -> dict[str, Any]:
    """Model settings shared with the GitHub assistant.

    Returning the file's own values rather than defaults matters: if the two
    paths disagree about the model or temperature they are different
    procedures, and the fingerprint should say so rather than paper over it.
    """
    path = _resource(path)                  # shipped with the package (#1529)
    if not path.exists():
        return {}
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except Exception:
        return {}


#: Instruction files an agentic run reads for itself, rather than being sent.
#: They carry decision rules — `d4d-agent.md` holds the slot-filling contract
#: that produces v3 behaviour — and were hashed nowhere, so two runs following
#: different playbook content were indistinguishable afterwards (#420).
AGENT_PLAYBOOKS = (
    Path(".claude/commands/d4d-full-core.md"),
    Path(".claude/commands/d4d-agent.md"),
    Path(".claude/agents/d4d-provenance-guard.md"),
    # The uniform decision rules, extracted from d4d-full-core.md so that both
    # entry points read one copy (#563). Hashed like the rest: it is now where
    # the rules live, so a record that did not hash it could not show which
    # rules it followed.
    Path(".claude/commands/d4d-uniform-rules.md"),
)


#: Fields the API path records per phase that an agentic run cannot supply.
#: Named rather than omitted, so a reader sees a limit instead of a gap — the
#: same three-way distinction `d4d provenance reasoning` draws (#400).
PHASE_FIELDS_UNAVAILABLE_TO_AGENTS = ("seconds", "input_tokens",
                                      "output_tokens", "stop_reason")


def phase_facts(phases: list[dict[str, Any]],
                runtime: str | None = None) -> dict[str, Any] | None:
    """What an agentic run can honestly say about its own phases (#562).

    The API path records eight `api_usage` entries per run — phase, attempt,
    seconds, tokens, stop reason. The agentic path recorded nothing, so its
    phase structure existed only as prose in the reconciliation report, which
    #546 showed cannot be trusted as an account of what happened. Every arm
    comparison was therefore one-sided in a way easy to miss: #544's finding
    was about a phase, and the same question could not be asked of the other
    arm from the record.

    This is not the #400 limitation. A Claude Code subagent cannot report its
    own token accounting, which is why no reasoning log is written for it —
    but *which phase ran*, *whether it completed* and *how many times a loop
    iterated* are things the agent knows, and the playbook already tells it to
    write them into the report in prose.

    So timing and tokens are named as unavailable rather than left absent,
    because an absent field reads as an oversight and a named one reads as a
    limit.
    """
    if not phases:
        return None
    out = []
    for i, ph in enumerate(phases, start=1):
        entry: dict[str, Any] = {"phase": ph.get("name") or f"phase_{i}",
                                 "ordinal": int(ph.get("ordinal") or i)}
        if "completed" in ph:
            entry["completed"] = bool(ph["completed"])
        # Only when a phase actually loops. `iterations: 1` on a phase that
        # cannot iterate would imply the number was measured.
        if ph.get("iterations") is not None:
            entry["iterations"] = int(ph["iterations"])
        if ph.get("artifacts"):
            entry["artifacts"] = list(ph["artifacts"])
        if ph.get("notes"):
            entry["notes"] = str(ph["notes"])
        if ph.get("observed"):
            entry["observed"] = dict(ph["observed"])
        out.append(entry)
    block = {"phases": out,
             "recorded_by": "the run itself, as the playbook directs",
             "unavailable": list(PHASE_FIELDS_UNAVAILABLE_TO_AGENTS),
             "unavailable_basis": (
                 "this runtime has no access to its own token accounting or "
                 "per-call timing (#400); these are named rather than omitted "
                 "so the gap reads as a limit and not an oversight")}
    if any("observed" in e for e in out):
        block["observed_basis"] = (
            "aggregate totals the orchestrator observed from the subagent "
            "runner's completion report — total tokens, tool uses, wall "
            "duration. Not the runtime's own accounting: no input/output "
            "split, no per-call timing, not billing-grade. Deliberately not "
            "shaped like api_usage, so the two can never be averaged into "
            "one figure (#400).")
    return block


def repo_relative(path: Path | str) -> str:
    """A path as this repository names it, whatever the caller passed (#398).

    Every other path-like field in a record is repo-relative by construction —
    `inputs.bundle_path`, `schema.full_path`, `outputs.*.path` — because they
    are built from module constants. Prompt paths came from the command line
    and were recorded verbatim, so the same file recorded as
    `src/download/prompts/d4d_generic_arm_prompt.md` and as
    `/Users/…/data-sheets-schema/src/download/prompts/d4d_generic_arm_prompt.md`
    describes one condition under two strings. The sha256 still matches, so
    integrity is unaffected — but anything grouping runs *by prompt path* sees
    two conditions where there is one, and the absolute form leaks a local
    filesystem layout into a checked-in artifact.

    A path outside the repository keeps its absolute form: rewriting it would
    assert a location that does not exist here, which is worse than a long
    string. Callers can tell the two apart because only the latter is absolute.

    Resolved either way, not just when it turns out to be inside. Resolving one
    branch and not the other would leave the same class of defect in place for
    outside paths — `/var/…` and `/private/var/…` are one file on macOS — and a
    function that normalises inconsistently is harder to reason about than one
    that does not normalise at all.
    """
    from data_sheets_schema.resources import repo_relative as _rr
    return _rr(path, cwd=False)         # checkout, package data, install root; never cwd (#398, #1301)


#: Runtimes that open the playbooks for themselves. The agentic path does,
#: because the launch instruction's first lines tell it to; `d4d api run`
#: renders a condition prompt and sends nothing else (#545).
PLAYBOOK_READING_RUNTIMES = ("claude code", "codex cli")


def runtime_reads_playbooks(runtime: str | None) -> bool | None:
    """Does this runtime open the playbook files? None when unstated."""
    if not runtime:
        return None
    return any(r in runtime.lower() for r in PLAYBOOK_READING_RUNTIMES)


def playbook_facts(paths: tuple[Path, ...] = AGENT_PLAYBOOKS,
                   consumed: bool | None = None) -> dict[str, Any]:
    """Hash the instruction files an agentic run follows.

    The launch prompt is sent to the agent; these it opens itself, because the
    prompt's first line tells it to. They are as much a generation input as the
    prompt is — `.claude/commands/d4d-agent.md` is where the v2/v3 slot-filling
    rules actually reach the agentic path, mirrored there by #394 rather than
    read from the versioned prompt file.

    Recorded for every run, not just agentic ones: an API run does not read
    them, and a record showing they were unchanged is how you can later tell
    that it did not.

    ``consumed`` says which case this run is, so a reader does not have to
    already know that the API path skips them (#545). Without it the block is
    three files with hashes and no statement about their role, and the obvious
    reading — that the run followed them — is wrong for every API record. The
    four uniform decision rules reach the API path only because the *condition
    prompt* carries its own copy; the two added to the playbook since (#502's
    American English, and the CURIE rule) reach it not at all.

    None means the runtime was not stated, which is a third case and not the
    same as False.
    """
    out: list[dict[str, Any]] = []
    for p in paths:
        p = Path(p)
        q = _resource(p)                    # read from wherever it is (#1301)
        out.append({"path": repo_relative(p), "sha256": _sha256(p),
                    "bytes": q.stat().st_size if q.exists() else None,
                    "exists": q.exists()})
    block: dict[str, Any] = {"hash_algorithm": PROMPT_HASH, "files": out}
    if consumed is not None:
        block["consumed"] = consumed
        block["consumed_basis"] = (
            "the runtime opens these files itself, as the launch instruction "
            "directs" if consumed else
            "this runtime renders a condition prompt and sends nothing else, "
            "so these were not read; they are hashed so an unchanged hash "
            "shows that (#545)")
    return block


def prompt_facts(prompt_paths: list[Path] | None,
                 request_text: str | None = None,
                 request_spec: dict[str, Any] | None = None) -> dict[str, Any]:
    """Hash every prompt file a run consumed, and the instruction it was sent.

    The prompt is a generation input as much as the bundle is, and until now it
    was the one input this record did not name. A condition whose prompt cannot
    be identified cannot be replicated — which is exactly why the 2026-07-27
    tuned prompts, written inline and never saved, are unreproducible.

    **The file is not the instruction.** Substitution turns one into the other,
    and on the agentic path a human turned it into something else again: the
    VOICE run of 2026-08-07 was sent a project-specific scope paragraph that
    appears in no prompt file, while this block recorded the file and the
    record header said "identical for all projects" (#419).

    So `request` records the resolved text as sent. Both are kept — knowing
    what an instruction was built from and what it became is the useful pair,
    and a mismatch between them is the thing worth being able to detect. The
    text itself is not stored, only its hash and length; the point is to be
    able to prove sameness, and a record is not an archive.
    """
    if not prompt_paths:
        facts: dict[str, Any] = {
            "paths": None,
            "note": ("no prompt files declared; the prompt was supplied "
                     "inline and is not recoverable from this record")}
    else:
        out = []
        for p in prompt_paths:
            p = Path(p)
            q = _resource(p)                # read from wherever it is (#1479)
            out.append({"path": home_relative_input(repo_relative(p)), "sha256": _sha256(p),   # `~/…` outside the checkout (issue 7057)
                        "bytes": q.stat().st_size if q.exists() else None,
                        "exists": q.exists()})
        facts = {"hash_algorithm": PROMPT_HASH, "files": out}

    if request_text is not None:
        facts["request"] = {
            "sha256": hashlib.sha256(request_text.encode("utf-8")).hexdigest(),
            "bytes": len(request_text.encode("utf-8")),
            "note": ("the instruction as sent, after substitution; the files "
                     "above are what it was built from"),
        }
        if request_spec:
            # Everything `resolve_prompt` reads, so the claim can be re-derived
            # from the record alone rather than from scattered fields that were
            # written for other purposes. `manifest_line` and `run_date` are
            # here because nothing else records them, and both change the
            # rendered bytes.
            facts["request"]["spec"] = dict(request_spec)
    return facts


def _run_result(cmd: list[str], *, strip: bool = True, cwd: Path | None = None) -> tuple[bool, str]:
    """`(ok, output)`: `ok` only when the command ran and exited 0, so an
    empty successful output and a failure are told apart (#1621)."""
    try:
        # Bytes, decoded with a reversible escape (#1045): a path git prints
        # verbatim under -z that is not UTF-8 must neither turn the whole
        # status into None (a dirty tree recorded as clean) nor collapse
        # into U+FFFD (two files recorded as one); and no newline
        # translation, so a `\r` in a name is kept.
        env = None
        if cmd and cmd[0] == "git":
            from data_sheets_schema.resources import git_env
            env = git_env()                  # never a borrowed GIT_DIR (#1684, #1728)
        r = subprocess.run(cmd, capture_output=True, timeout=30, cwd=str(cwd) if cwd else None, env=env)
    except Exception:
        return False, ""
    text = r.stdout.decode("utf-8", errors="backslashreplace")
    return r.returncode == 0, (text.strip() if strip else text)


def _run(cmd: list[str], *, strip: bool = True, cwd: Path | None = None) -> str | None:
    """The output of a command that exited 0, else None — never the output
    of one that failed (#1621)."""
    ok, out = _run_result(cmd, strip=strip, cwd=cwd)
    return out or None if ok else None


#: `xhigh` and `max` are Claude Code session levels (#2202); no CBORG route
#: names them, so they reach a record only as an asserted launcher value.
_EFFORT_LADDER = ("minimal", "low", "medium", "high", "xhigh", "max")


def _effort_from_route(model_name: str | None) -> tuple[str | None, str | None]:
    """Reasoning effort read off the model route, where the route carries it.

    CBORG exposes effort as a model-name suffix rather than a parameter, because
    this family rejects `temperature` outright — `google/claude-opus-5-high` is
    the high-effort route and `claude-opus-5` is the same model with no ladder
    on offer. The route is therefore evidence about effort, and it is the only
    evidence either path currently produces.

    Returns (effort, basis), or (None, None) when the route names none. A route
    without a suffix is not "default": it is a route on which no effort was
    selected, which `build_record` reports as a gap rather than a value.
    """
    name = (model_name or "").strip().lower()
    for effort in _EFFORT_LADDER:
        if name.endswith(f"-{effort}"):
            return effort, ("read from the model route; the provider exposes "
                            "effort as a model-name suffix, not a parameter")
    return None, None


def observed_effort_gap(path: Path) -> dict[str, Any] | None:
    """Could this record carry an effort its own route already names? (#448)

    `_effort_from_route` only runs when a record is *built*, so 49 records
    written before it existed name `google/claude-opus-5-high` and carry no
    `reasoning_effort`. The information was in the route all along; nothing read
    it. They are not wrong today — an absent field is the honest state — but
    they are less placeable than they need to be, and #400 wants exactly this
    field to compare the agentic and API arms on reasoning spend.

    Returns None when there is nothing to do, which covers three distinct
    situations that must not be conflated:

    - the route names no effort (`claude-opus-5`, `claude-opus-5[1m]`). Not
      "default" — a route on which no ladder was offered, which stays a gap.
    - the record already carries an effort.
    - there is no model block to read.

    Returns a dict describing the change otherwise. Never writes: a pass that
    rewrites 49 records should be a deliberate, reviewable commit rather than a
    side effect of some other command.
    """
    if not path.exists():
        return None
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except (yaml.YAMLError, OSError, UnicodeDecodeError):
        # All three, not just YAMLError (#472). This runs once per record over
        # 162 records, so one unreadable file aborting the pass is the failure
        # #444 fixed for the scope sweep — and it is worse under --execute,
        # which writes as it goes and would stop partway with no report of
        # where. `read_text` raises OSError and UnicodeDecodeError, neither of
        # which YAMLError covers.
        return None
    model = data.get("model")
    if not isinstance(model, dict):
        return None
    if model.get("reasoning_effort"):
        return None
    effort, basis = _effort_from_route(model.get("model"))
    if not effort:
        return None
    return {"path": path, "route": model.get("model"),
            "effort": effort, "basis": basis}


def apply_observed_effort(path: Path) -> dict[str, Any] | None:
    """Write the route-derived effort into a record that lacks it (#448).

    Rewrites only `model.reasoning_effort` and `model.reasoning_effort_basis`,
    and only where `observed_effort_gap` says the route names an effort the
    record does not carry.

    The value is **observed**, not asserted: it is read off the route the record
    itself already records, so it is not new evidence and does not belong in
    `unverified`. That is the whole reason this pass is safe to run in bulk —
    it adds no claim the record was not already making, it makes an existing
    one legible.
    """
    change = observed_effort_gap(path)
    if change is None:
        return None
    text = path.read_text(encoding="utf-8")
    # Preserve the leading comment block verbatim. It carries record_version and
    # a pointer to this module, and safe_dump would silently drop it.
    preamble = "".join(itertools.takewhile(lambda ln: ln.startswith("#"),
                                           text.splitlines(keepends=True)))
    data = yaml.safe_load(text) or {}
    data["model"]["reasoning_effort"] = change["effort"]
    data["model"]["reasoning_effort_basis"] = change["basis"]

    # Written atomically, unlike `Record.write`, and the difference is the
    # point: that method creates a record for a run that just happened, so a
    # failed write loses something not yet relied on. This mutates 49 records
    # that already exist and are already attested — a truncated write here
    # destroys provenance rather than failing to add it. Rename is atomic
    # within a filesystem, so a record is either its old bytes or its new ones.
    new = path.with_suffix(path.suffix + ".tmp")
    new.write_text(
        preamble + yaml.safe_dump(data, sort_keys=False, allow_unicode=True),
        encoding="utf-8")
    new.replace(path)
    return change


#: Values that name no effort. CLAUDE.md forbids writing any of them: "a run
#: that did not choose an effort is a different claim from a run whose effort is
#: unknown, and neither is a run at high." The correct state is an absent field
#: and a named gap.
PLACEHOLDER_EFFORTS = {"default", "unspecified", "n/a", "none", "unknown"}


def effort_basis_gap(path: Path) -> dict[str, Any] | None:
    """Does this record state an effort without saying where it came from? (#470)

    Every honestly-derived effort carries a `reasoning_effort_basis` — read from
    the route, observed against `CLAUDE_EFFORT`, or asserted by the generating
    agent. A value with no basis cannot be placed on that ladder, and anything
    grouping runs by effort reads it as a third condition.

    Two distinct defects, returned with different `action`s because they need
    opposite fixes:

    - ``record_basis`` — the value is a real ladder value with no basis. The
      2026-08-07 sweep's 15 records are this: their header says `high`, the
      runtime does expose `CLAUDE_EFFORT` (#449), and the basis field simply
      postdates them. The value stays; what is added is where it came from.
    - ``drop_placeholder`` — the value is one of `PLACEHOLDER_EFFORTS`, which
      names no effort at all. The value goes and the gap is named. This is a
      deletion, so it is reported separately and never bundled with the above.
    """
    if not path.exists():
        return None
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except (yaml.YAMLError, OSError, UnicodeDecodeError):
        return None
    model = data.get("model")
    if not isinstance(model, dict):
        return None
    effort = model.get("reasoning_effort")
    if not effort or str(effort).strip().lower() == "not applicable":
        return None
    if model.get("reasoning_effort_basis"):
        return None

    value = str(effort).strip().lower()
    if value in PLACEHOLDER_EFFORTS:
        return {"path": path, "action": "drop_placeholder", "effort": effort,
                "route": model.get("model")}
    return {"path": path, "action": "record_basis", "effort": effort,
            "route": model.get("model")}


def apply_effort_basis(path: Path) -> dict[str, Any] | None:
    """Record the missing basis, or drop the placeholder that names none (#470).

    The basis written for a surviving value is the same string `build_record`
    writes in the same situation — "asserted by the generating agent, not
    observed" — because that is exactly what is known: the header carries the
    value and nothing here observed it. Claiming more would be the fabrication
    the recorder exists to prevent.
    """
    change = effort_basis_gap(path)
    if change is None:
        return None
    text = path.read_text(encoding="utf-8")
    preamble = "".join(itertools.takewhile(lambda ln: ln.startswith("#"),
                                           text.splitlines(keepends=True)))
    data = yaml.safe_load(text) or {}
    model = data["model"]
    unverified = data.setdefault("unverified", []) or []
    if not isinstance(unverified, list):
        unverified = []

    if change["action"] == "drop_placeholder":
        dropped = model.pop("reasoning_effort")
        model.pop("reasoning_effort_basis", None)
        unverified.append({
            "field": "model.reasoning_effort",
            "value": None,
            "reason": (f"the record carried {dropped!r}, which names no effort; "
                       f"the route {change['route'] or 'unknown'!r} exposes no "
                       "effort ladder, so nothing was chosen. Removed rather "
                       "than kept: a run that did not choose an effort is a "
                       "different claim from one at any level (#470)."),
        })
    else:
        model["reasoning_effort_basis"] = (
            "asserted by the generating agent, not observed")
        unverified.append({
            "field": "model.reasoning_effort",
            "value": model["reasoning_effort"],
            "reason": ("recorded from the generation header; the basis field "
                       "postdates this run, so nothing observed the value at "
                       "the time. The runtime does expose CLAUDE_EFFORT, so it "
                       "is confirmable in principle but was not confirmed here "
                       "(#449, #470)."),
        })

    data["unverified"] = unverified
    new = path.with_suffix(path.suffix + ".tmp")
    new.write_text(
        preamble + yaml.safe_dump(data, sort_keys=False, allow_unicode=True),
        encoding="utf-8")
    new.replace(path)
    return change


def parse_header(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    if not path.exists():
        return out
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        if not line.startswith("#"):
            break
        key, _, value = line.lstrip("#").strip().partition(":")
        if key.strip() in HEADER_FIELDS:
            out[key.strip()] = value.strip()
    return out


def system_facts() -> dict[str, Any]:
    """Hardware and OS. Observed at call time — meaningful only for live records."""
    facts: dict[str, Any] = {
        "platform": platform.platform(),
        "machine": platform.machine(),
        "processor": platform.processor() or None,
        "cpu_count": os.cpu_count(),
        "python": sys.version.split()[0],
    }
    if sys.platform == "darwin":
        brand = _run(["sysctl", "-n", "machdep.cpu.brand_string"])
        mem = _run(["sysctl", "-n", "hw.memsize"])
        facts["cpu_brand"] = brand
        facts["memory_bytes"] = int(mem) if mem and mem.isdigit() else None
    return facts


def software_facts() -> dict[str, Any]:
    import importlib.metadata as md

    def ver(pkg: str) -> str | None:
        try:
            return md.version(pkg)
        except Exception:
            return None

    return {
        "data_sheets_schema": ver("data-sheets-schema"),
        "linkml": ver("linkml"),
        "linkml_runtime": ver("linkml-runtime"),
        "python": sys.version.split()[0],
    }


#: How many dirty paths a record names (#1023): enough to show what differed
#: from the commit, bounded so a stray data directory cannot bloat a record.
DIRTY_PATHS_MAX = 50


#: Only installer-owned metadata files, root-level `.pth` and byte-code
#: caches are bookkeeping. Shipped wheel metadata is measured (#1748).
_LEDGER = "data_sheets_schema/schema/digest_inventory.yaml"


def _is_bookkeeping(name: str) -> bool:
    parts = name.replace("\\", "/").split("/")
    return ((len(parts) == 2 and parts[0].endswith(".dist-info")
             and parts[1] in {"RECORD", "INSTALLER", "REQUESTED", "direct_url.json"})
            or (len(parts) == 1 and parts[0].endswith(".pth"))
            or "__pycache__" in parts[:-1])


def _record_rows() -> list[tuple[str, str | None, str | None, "Path"]] | None:
    """The wheel's RECORD, row by row: `(name, algorithm, value, path)`.
    Read from the distribution's own RECORD text, not through
    `importlib.metadata.files()`, which drops the rows whose files are
    missing on Python 3.12+ — the one case a measurement of an install
    must be able to report (#1727). None when there is no distribution or
    no RECORD."""
    import csv
    from importlib.metadata import PackageNotFoundError, distribution
    try:
        dist = distribution("data-sheets-schema")
    except PackageNotFoundError:
        return None
    text = dist.read_text("RECORD")
    if not text:
        return None
    rows = []
    for row in csv.reader(text.splitlines()):
        if not row or not row[0]:
            continue
        name = row[0]
        spec = row[1] if len(row) > 1 else ""
        algo, _, value = spec.partition("=") if spec else (None, None, None)
        rows.append((name, algo or None, value or None, Path(dist.locate_file(name))))
    return rows


def _installed_files_changed(rows=None) -> tuple[list[str], bool, list[str], bool]:
    """`(changed, measured, unmeasured, ledger_changed)`: the installed files
    whose bytes no longer match the wheel's RECORD or that are gone;
    `measured` False when the RECORD cannot be read or a resource it lists
    carries no usable hash, those listed under `unmeasured` (#1641, #1667,
    #1723). The digest ledger a run appends to (#1537) is reported apart as
    `ledger_changed`: a hash says it differs, not that earlier entries
    survived, so it is neither counted clean nor called an append (#1716).
    Exempt is only the installer's bookkeeping (#1717). Returned, never
    stored on the function (#1720). The RECORD is read as rows, so a
    deleted file is still seen (#1727)."""
    import base64
    if rows is None:
        rows = _record_rows()
    if not rows:
        return [], False, [], False
    changed: list[str] = []
    unmeasured: list[str] = []
    ledger_changed = False
    seen = 0
    for name, algo, value, path in rows:
        bookkeeping = _is_bookkeeping(name)
        is_ledger = name.replace("\\", "/").endswith(_LEDGER)
        try:
            data = Path(path).read_bytes()
        except FileNotFoundError:
            if not bookkeeping:
                changed.append(name)         # gone, hashed or not
            continue
        except (OSError, ValueError):
            changed.append(name)
            continue
        if not algo or not value:
            if not bookkeeping:
                unmeasured.append(name)      # a resource the RECORD does not attest — the ledger included
            continue
        try:
            digest = hashlib.new(algo, data).digest()
        except ValueError:
            unmeasured.append(name)          # an algorithm this interpreter lacks (#1723)
            continue
        same = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii") == value
        if is_ledger:
            ledger_changed = not same
            continue
        seen += 1
        if not same:
            changed.append(name)
    return sorted(changed), seen > 0 and not unmeasured, sorted(unmeasured), ledger_changed


def repo_facts() -> dict[str, Any]:
    """The repository the *resources* came from (#1550, #1588): the working
    directory when it is a checkout of this project — a worktree or a
    second clone, whose files `resource_path` reads first — else the
    checkout this package is imported from, whatever the working directory.
    A record made from a user's own repository used to attest that
    repository's commit beside hashes of the checkout's playbooks and
    schemas, and one made from a worktree with the primary's code attested
    the primary's commit beside the worktree's bytes. From an installed
    package there is no commit; the record names the install root and the
    package version instead. Where git cannot answer at the resource root
    the commit and the dirty state are recorded unknown, never clean
    (#1591). Paths under the home directory are spelled `~/…` (issue 7011)."""
    from data_sheets_schema.resources import resource_root
    at, kind = resource_root()
    if kind == "install":
        from importlib.metadata import PackageNotFoundError, version
        try:
            pkg = version("data-sheets-schema")
        except PackageNotFoundError:
            pkg = None
        changed, measured, unmeasured, ledger_changed = _installed_files_changed()
        return {"commit": None, "commit_short": None, "branch": None,
                **({"ledger_changed": True} if ledger_changed else {}),
                "dirty": (bool(changed) if measured else None),
                "dirty_file_count": (len(changed) if measured else None),
                "dirty_paths": changed[:DIRTY_PATHS_MAX],
                **({"dirty_paths_truncated": len(changed) - DIRTY_PATHS_MAX} if len(changed) > DIRTY_PATHS_MAX else {}),
                **({"unmeasured_paths": unmeasured[:DIRTY_PATHS_MAX]} if unmeasured else {}),
                "resource_root": home_relative(at), "resource_kind": "install", "package_version": pkg,
                "note": ("no checkout: the resources are the installed package's, so there is no commit to name; "
                         + ("the installed files were compared with the wheel's RECORD hashes (#1641)" if measured
                            else ("the wheel's RECORD lists resources it does not hash, so whether the installed files "
                                  "changed is unknown, not clean (#1667)" if unmeasured
                                  else "the wheel's RECORD could not be read, so whether the installed files changed is unknown, not clean (#1641)"))
                         + ("; the digest ledger differs from the shipped one — a run appends to it by design (#1537), and "
                            "whether the shipped entries survived is not established (#1716)" if ledger_changed else ""))}
    commit = _run(["git", "rev-parse", "HEAD"], cwd=at)
    top = _run(["git", "rev-parse", "--show-toplevel"], cwd=at)
    try:
        same_tree = top is not None and Path(top).resolve() == Path(at).resolve()
    except OSError:
        same_tree = False
    if commit is None or not same_tree:
        # No repository there, or git answering for an *enclosing* one — an
        # export placed inside another project's repository would otherwise
        # be attested with that project's commit and called dirty because
        # of itself (#1635): unknown, not clean (#1591).
        why = (f"git answers for {home_relative(top)}, not the resource root" if commit is not None and top is not None
               else "no repository there, or no git")
        return {"commit": None, "commit_short": None, "branch": None, "dirty": None,
                "dirty_file_count": None, "dirty_paths": [],
                "resource_root": home_relative(at), "resource_kind": "checkout",
                "note": f"git could not answer for {home_relative(at)} ({why}): "
                        "the commit and the dirty state are unknown, not clean"}
    ok, dirty = _run_result(["git", "status", "--porcelain", "-z"], strip=False, cwd=at)
    if not ok:
        # The commit is known, the tree's state is not: unknown, not clean (#1621).
        return {
            "commit": commit,
            "commit_short": _run(["git", "rev-parse", "--short", "HEAD"], cwd=at),
            "branch": _run(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=at),
            "resource_root": home_relative(at), "resource_kind": "checkout",
            "dirty": None, "dirty_file_count": None, "dirty_paths": [],
            "note": f"git status failed at {home_relative(at)}: the dirty state is unknown, not clean"}
    # NUL-separated, unstripped (#1039): `_run`'s strip took the leading
    # status space off the first line and `aurelian` was recorded as
    # `urelian`; a path with a space survives -z where a line split does
    # not. Each entry is `XY path`; a rename or copy — staged (X) or in
    # the work tree (Y, `git add -N`) — adds a second entry for the old
    # name, which is skipped; the path recorded is the new one.
    entries = [e for e in dirty.split("\0") if e] if dirty else []
    lines: list[str] = []
    skip_next = False
    for e in entries:
        if skip_next:
            skip_next = False
            continue
        lines.append(e)
        if "R" in e[:2] or "C" in e[:2]:
            skip_next = True
    # The paths, not only their count (#1023): a record that says `dirty:
    # true, 13 files` cannot show that the runner code equalled the commit
    # it names; one that lists `data/.run_locks/x.json`, `aurelian` can.
    paths = [ln[3:] for ln in lines if len(ln) > 3]
    return {
        "commit": commit,
        "commit_short": _run(["git", "rev-parse", "--short", "HEAD"], cwd=at),
        "branch": _run(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=at),
        "resource_root": home_relative(at), "resource_kind": "checkout",
        "dirty": bool(dirty),
        "dirty_file_count": len(lines),
        "dirty_paths": paths[:DIRTY_PATHS_MAX],
        **({"dirty_paths_truncated": len(paths) - DIRTY_PATHS_MAX} if len(paths) > DIRTY_PATHS_MAX else {}),
    }


def refresh_output_sizes(data: dict[str, Any]) -> dict[str, Any]:
    """Re-read each output artifact's size at the moment the record is
    written (#1021). `build_record` describes the outputs when the record
    is first assembled; repair and the report regate then rewrite the files,
    so every API-path record carried the pre-repair sizes while the hashes
    (taken after the last phase, #652) matched the files — a mismatch that
    reads as tampering. Sizes describe, never assert; they should describe
    the same bytes the hashes do."""
    outputs = data.get("outputs") or {}
    for entry in outputs.values():
        if not isinstance(entry, dict) or not entry.get("path"):
            continue
        path = Path(entry["path"])
        if path.exists():
            entry["bytes"] = path.stat().st_size
    return data


def declared_schema_version(source_schema: Path = SOURCE_SCHEMA) -> str | None:
    """The `version:` declared in a source schema, if any.

    Read from the source (`data_sheets_schema.yaml`, or the core entry point
    `data_sheets_schema_core.yaml`) rather than the merged artefacts, because
    the merged files are generated and only pick the field up on the next
    regeneration. Since 3.0.0 (#1874) the core entry point declares its own
    version, which is the full schema's: the core is a projection of the full
    schema's modules and moves with it, and `schema_facts` records both so a
    disagreement is a stated fact rather than an assumption.
    """
    from data_sheets_schema.schema_digest import resolve_schema
    source = resolve_schema(source_schema)
    if not source.exists():
        return None
    for line in source.read_text(encoding="utf-8").splitlines():
        if line.startswith("version:"):
            return line.split(":", 1)[1].strip() or None
        if line and not line.startswith((" ", "-", "#")) and ":" in line:
            continue
    return None


def schema_facts() -> dict[str, Any]:
    """Schema identity: declared version plus content hashes of what was used.

    The schema paths resolve through `schema_digest.resolve_schema` (#659):
    launched outside the repo root, the agentic recorder died on the
    cwd-relative constants with no record written — and a record whose
    `schema` block silently hashed nothing would have been worse.
    """
    from data_sheets_schema.schema_digest import resolve_schema
    full = resolve_schema(FULL_SCHEMA)
    core = resolve_schema(CORE_SCHEMA)
    version = declared_schema_version()
    merged_carries_version = False
    if full.exists():
        head = full.read_text(encoding="utf-8", errors="ignore")[:4000]
        merged_carries_version = any(
            l.startswith("version:") for l in head.splitlines())
    core_version = declared_schema_version(CORE_SOURCE_SCHEMA)
    facts: dict[str, Any] = {
        "declared_version": version,
        "declared_in": str(SOURCE_SCHEMA),
        "core_declared_version": core_version,
        "core_declared_in": str(CORE_SOURCE_SCHEMA),
        "full_path": str(FULL_SCHEMA),
        "full_sha256": _sha256(full),
        "core_path": str(CORE_SCHEMA),
        "core_sha256": _sha256(core),
        "merged_schema_carries_version": merged_carries_version,
    }
    if version and core_version and core_version != version:
        facts["note"] = (
            f"The core entry point declares {core_version} while the full "
            f"schema declares {version}; the core is a projection of the full "
            "schema and is expected to carry the same version (#1874).")
    elif version and not core_version:
        facts["note"] = (
            f"The full schema declares {version} but the core entry point "
            "declares no version; the core is a projection of the full schema "
            "and is expected to carry the same version (#1874).")
    elif version and not merged_carries_version:
        facts["note"] = (
            "The version is declared in the source schema but the merged "
            "artefacts predate it; they will carry it after the next "
            "`make full-schema`. Content md5s identify exactly what was used.")
    elif not version:
        facts["note"] = (
            "No version declared; identity rests on content md5 plus commit.")
    return facts


def _slot_count(path: Path) -> int | None:
    try:
        return len(yaml.safe_load(path.read_text(encoding="utf-8")) or {})
    except Exception:
        return None


def _artifact(path: Path) -> dict[str, Any] | None:
    """Describe an artifact without asserting its integrity.

    No hash, deliberately. A hash is a *claim*, and this one was made at the
    wrong moment: the agent path recorded provenance as a separate step from
    writing the artifacts, so 77 live records hashed a state their files merely
    passed through — one reconciliation report was hashed before its closing
    rows were appended, and the `-deprimed` series was hashed before its headers
    were relabelled. Nothing verified the claim, so it stayed wrong.

    Integrity now lives in exactly one place: `validation.artifacts`, written by
    `d4d runs validate` *after* the run, and re-checked by `validation_status`.
    Hashing after the artifacts are final removes the race rather than
    detecting it.

    `bytes` and `slots` remain. They describe rather than assert, and a
    description that drifts is a stale note, not a false guarantee.
    """
    if not path.exists():
        return None
    return {"path": str(path), "bytes": path.stat().st_size,
            "slots": _slot_count(path) if path.suffix == ".yaml" else None}


def _hashed_artifact(path: Path) -> dict[str, Any] | None:
    """Describe an artifact *and* pin it. Only for use after a run is complete."""
    art = _artifact(path)
    if art is None:
        return None
    return {**art, "sha256": _sha256(path)}


def recorded_hash(entry: dict[str, Any]) -> tuple[str, str] | None:
    """The (algorithm, value) an entry actually carries.

    sha256 preferred, md5 accepted. A record written before the unification is
    still verifiable on its own terms — refusing to read md5 would turn every
    historical verdict into an unverifiable one, which is the opposite of what
    hashing them was for.
    """
    for algo in ("sha256", "md5"):
        if entry.get(algo):
            return algo, entry[algo]
    return None


def hash_file(path: Path, algorithm: str = HASH_ALGORITHM) -> str | None:
    return _sha256(path) if algorithm == "sha256" else _md5(path)


def artifact_root(record: Path) -> Path | None:
    """Resolve relative artifact pins from their record's tree, not an ambient one.

    Conventional records carry a stable ``data/d4d_concatenated`` owner.
    A caller-relative flat record retains caller paths. An absolute flat
    record cannot establish the original base of a relative pin; its writer
    must capture absolute artifact paths instead of guessing an ancestor.
    """
    record = Path(record)
    absolute = record.absolute()
    for parent in absolute.parents:
        if parent.parts[-2:] == ("data", "d4d_concatenated"):
            tail = absolute.relative_to(parent).parts
            if (len(tail) == 3 and tail[0].endswith("_core")
                    and tail[2].endswith("_provenance.yaml")):
                return parent.parent.parent
    return None if record.is_absolute() else Path.cwd()


def _repo_preprocessed_tail(path: Path) -> Path | None:
    """Repository-relative ``data/preprocessed/...`` tail of a worktree-absolute input path."""
    parts = path.parts
    for i in range(len(parts) - 1):
        if parts[i:i + 2] == ("data", "preprocessed"):
            return Path(*parts[i:])
    return None


def _record_resource_root(record: Path | None) -> Path | None:
    if record is None or not Path(record).is_file():
        return None
    try:
        doc = yaml.safe_load(Path(record).read_text(encoding="utf-8"))
    except Exception:
        return None
    if not isinstance(doc, dict):
        return None
    repo = doc.get("repo")
    if not isinstance(repo, dict):
        return None
    rr = repo.get("resource_root")
    if isinstance(rr, str) and rr.strip():
        p = expand_home_relative(rr)  # `~/…` from issue 7011 on, absolute before
        # Declared but not readable here: restrict, never read as absent (issue 7055).
        return p if p is not None else _UNEXPANDABLE_ROOT
    return None


def _allow_preprocessed_remap(path: Path, record: Path | None) -> bool:
    resource_root = _record_resource_root(record)
    if resource_root is None or resource_root is _UNEXPANDABLE_ROOT:
        return resource_root is None
    try:
        path.relative_to(resource_root)
        return True
    except ValueError:
        return False


def resolve_record_input(path: Path, record: Path) -> Path | None:
    """Resolve a recorded input without borrowing an unrelated caller base; `~/…` expands (issue 7057)."""
    path = recorded_input_path(path)    # None: a `~` spelling this process cannot expand
    if path is not None and path.is_absolute():
        if path.exists():
            return path
        tail = _repo_preprocessed_tail(path)
        owner = artifact_root(record) if (tail is not None and _allow_preprocessed_remap(path, record)) else None
        if owner is not None and (owner / tail).exists():
            return owner / tail
        return path
    owner = artifact_root(record) if path is not None else None
    return owner / path if owner is not None else None


def verify_entry(entry: dict[str, Any], *, record: Path | None = None) -> bool | None:
    """Does the file still hash to what the entry recorded? None if unknowable."""
    got = recorded_hash(entry)
    path = recorded_input_path(entry["path"]) if entry.get("path") else None   # `~/…` expands (issue 7057)
    if not got or path is None:
        return None
    from data_sheets_schema.corpus import anchored
    from data_sheets_schema.resources import is_resource, resource_path
    if Path(path).is_absolute():
        resolved = Path(path)
        if not resolved.exists():
            tail = _repo_preprocessed_tail(resolved)
            owner = (
                (artifact_root(record) if record is not None else _REPO_ROOT)
                if (tail is not None and _allow_preprocessed_remap(resolved, record))
                else None
            )
            if owner is not None and (owner / tail).exists():
                resolved = owner / tail
    elif record is not None:
        # A flat override can itself sit inside the conventional directory.
        # Its non-corpus pin must not acquire the containing corpus's base.
        owner = (artifact_root(record) if Path(path).parts[:2] == ("data", "d4d_concatenated")
                 else None if Path(record).is_absolute() else Path.cwd())
        if owner is None:
            return None
        resolved = owner / Path(path)
    elif is_resource(path):
        resolved = resource_path(path)
    else:
        resolved = anchored(Path(path))
    if not resolved.exists():
        return None
    algo, value = got
    return hash_file(resolved, algo) == value


def preservable_validation(path: Path,
                           new_data: dict[str, Any]) -> dict[str, Any] | None:
    """A prior `validation:` block that a re-record may keep, or None.

    `record` rewrites the file from scratch while `d4d runs validate` writes the
    verdict separately, so re-recording used to delete it and the run failed
    `--strict` immediately with "nothing to verify" — while `record` printed a
    tick and exited 0 (#396). Re-recording is the *correct* response to several
    situations (a header field was added, Phase 3 corrected an artifact), so
    this was easy to hit and looked like success.

    A verdict is a claim about specific bytes, and it is still true if those
    bytes have not changed. So the block is carried forward only when every
    artifact it names still hashes to what it recorded. If any differs, or any
    is missing, the verdict is about a file that no longer exists in that form
    and is dropped — the same staleness rule `validation_status` applies.

    **The schema must also be unchanged.** "Validates" is a claim about a
    record *against a schema*, and `validation.artifacts` pins only the record.
    `validation_status` has the same blind spot, but there it is bounded:
    before this function existed, a re-record dropped the verdict and forced a
    re-validation. Carrying it forward would let a verdict outlive the schema
    it was reached against, so the record's own `schema` block is compared too
    and any difference drops it. Raised in review of #396; the gap is #426.

    Returns None when there is nothing to carry, when the caller supplied its
    own block, when the prior one no longer describes the artifacts, or when
    the schema has moved under it.
    """
    if "validation" in new_data:
        return None                      # caller's own verdict wins
    if not path.exists():
        return None
    try:
        prior = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except Exception:                                        # noqa: BLE001
        return None
    if not isinstance(prior, dict):
        return None
    v = prior.get("validation")
    if not isinstance(v, dict) or "passed" not in v:
        return None
    artifacts = v.get("artifacts")
    if not isinstance(artifacts, dict) or not artifacts:
        # A verdict with nothing to re-hash cannot be shown still true.
        return None
    for entry in artifacts.values():
        if not isinstance(entry, dict) or verify_entry(entry, record=path) is not True:
            return None

    # Same record, same bytes, different schema is a different question.
    def _schema_id(d: dict[str, Any]) -> tuple[Any, Any]:
        sch = d.get("schema") or {}
        return (sch.get("full_sha256"), sch.get("core_sha256"))

    if _schema_id(prior) != _schema_id(new_data):
        return None
    return v


#: The schema a generation record must conform to. Not imported by
#: `data_sheets_schema.yaml`: it describes the pipeline rather than a dataset,
#: so importing it would move the `Dataset` digest an arm is frozen against.
#:
#: Repo-relative to match `FULL_SCHEMA` and `CORE_SCHEMA` above, but resolved
#: against the installed package when that does not exist. The others are read
#: by commands run from the repo root; this one is read on the *generation*
#: path, and a gate that silently no-ops when a sweep is launched from
#: elsewhere is the failure mode #582 recorded — a check that exists but is not
#: on the path it guards.
RECORD_SCHEMA = Path("src/data_sheets_schema/schema/d4d_generation_record.yaml")


def record_schema_path() -> Path:
    """`RECORD_SCHEMA` where it is read from (#1301)."""
    # No second, by-name fallback: `resource_path` reaches the package data
    # itself, and a working directory that carries the schema directory
    # without the file is an absence every reader answers alike (#1483).
    return _resource(RECORD_SCHEMA)


def _profile_digest_disagreement(data: dict[str, Any]) -> str | None:
    """A reproducible profile/digest conflict; unavailable history is unknown."""
    from data_sheets_schema.profile_identity import capture
    return capture(data)['finding']


def check_record(data: dict[str, Any]) -> tuple[list[str], str | None]:
    """`(violations, why it could not be checked)` for a record (#605).

    Validation existed only as the manual `d4d provenance validate-records`, so
    a run could declare success having written a record that does not conform —
    the shape #582 fixed for the schema digest, reproduced for the record schema
    in the same week.

    **Exactly one of the two is meaningful, and an empty list alone does not
    mean "conforms".** The first version returned only the list and returned it
    empty when the validator itself could not run, so any dependency conflict or
    schema-compilation error silently disabled the gate for every run in a sweep
    while each printed a tick — "not established" read as "fine", inside the gate
    built to stop exactly that (#613). Two places in this codebase already get
    it right and are the model here: `_validator_lines` in `api_runner`, whose
    `findings` is None precisely when `failure` says why, and `canary.verdict`,
    whose `blind` metrics make a run `UNMEASURABLE` rather than `ok`.

    Raising is still wrong: the record is the run's only account of itself and
    must reach disk. The caller decides what an unverifiable record is worth,
    and `execute()` treats it as a failure.
    """
    schema = record_schema_path()
    if not schema.exists():
        return [], f"the record schema is not at {schema}"
    try:
        validator = _record_validator(schema)
    except Exception as exc:                                   # noqa: BLE001
        return [], f"the linkml validator is unavailable: {exc}"
    try:
        report = validator.validate(data, "GenerationRecord")
    except Exception as exc:                                   # noqa: BLE001
        return [], f"the validator could not run against {schema}: {exc}"
    problems = [str(r.message) for r in getattr(report, "results", [])]
    _pd = _profile_digest_disagreement(data)
    if _pd:
        problems.append(_pd)
    _sp = _spec_profile_disagreement(data)
    if _sp:
        problems.append(_sp)
    return problems, None


def record_mapping_problem(data: Any) -> str | None:
    """Report malformed mapping blocks before profile/audit readers use them."""
    if not isinstance(data, dict):
        return "record must be a mapping"
    for path in ("run", "model", "schema", "inputs", "inputs.source_manifest",
                 "inputs.chunks", "prompts", "prompts.request", "prompts.request.spec"):
        node = data
        for key in path.split("."):
            node = node.get(key)
            if node is None:
                break
        if node is not None and not isinstance(node, dict):
            return f"{path} must be a mapping or null"
    return None


def profile_problems(data: dict[str, Any]) -> list[str]:
    """The profile findings `check_record` appends (#1581, #1678), on their
    own so a gate that does not run the structural validator can still
    fail on them (#1699)."""
    return profile_assessment(data)[0]


def profile_assessment(data: dict[str, Any]) -> tuple[list[str], dict[str, Any]]:
    """Findings and identity context from one record/schema/vocabulary capture.

    Reporting callers reuse this context to disclose unknown history without
    reading mutable schema or vocabulary files a second time (#4061).
    """
    from copy import deepcopy
    from data_sheets_schema.profile_identity import capture
    snapshot = deepcopy(data)
    context = capture(snapshot)
    return [p for p in (context['finding'], _spec_profile_disagreement(snapshot)) if p], context


def _spec_profile_disagreement(data: dict[str, Any]) -> str | None:
    """Compare the stored spec's profile with the one record readers use.

    A missing profile has the dated historical fallback or is neutral; an
    explicit different profile identifies a different instrument (#1740).
    """
    schema = data.get("schema") if isinstance(data, dict) else None
    prompts = data.get("prompts") if isinstance(data, dict) else None
    request = prompts.get("request") if isinstance(prompts, dict) else None
    spec = request.get("spec") if isinstance(request, dict) else None       # any shape short of a mapping is the validator's finding (#1700)
    if not isinstance(spec, dict) or not isinstance(spec.get("profile"), str):
        return None
    if not isinstance(schema, dict):
        schema = {}                        # for_record decides the dated fallback (#1709, F18)
    stated = schema.get("profile")
    from data_sheets_schema.profiles import for_record
    try:
        effective = for_record(data).name if stated is None else stated
    except ValueError as exc:
        return str(exc)
    if effective != spec["profile"]:
        basis = f" (read as {effective!r})" if stated is None else ""
        return (f"prompts.request.spec.profile is {spec['profile']!r} but schema.profile is "
                f"{stated!r}{basis}; the gate and the readers would use different instruments")
    return None


_VALIDATORS: dict[tuple[str, str], Any] = {}


def _record_validator(schema: Path):
    """One linkml ``Validator`` per record-schema content (#944).

    ``linkml.validator.validate`` builds a ``Validator`` per call, and the
    locked linkml builds two SchemaViews inside it — pinned for the life of
    the process by their own method caches (#926) — so every
    ``check_record`` cost ~1.7 MB it never gave back. Keyed like
    ``schema_view.content_key``: the root file's bytes, so an edited record
    schema gets a fresh validator. Compilation uses the bytes that were keyed.
    """
    from linkml.validator import Validator
    from data_sheets_schema.record_schema import RecordValidationPlugin, compile_record_schema

    from data_sheets_schema.schema_view import content_key
    content = schema.read_bytes()
    key = content_key(schema, content=content)
    validator = _VALIDATORS.get(key)
    if validator is None:
        _VALIDATORS.clear()
        # Closed validation plus the schema's required-values policy (#614).
        # The CLI and standalone JSON export use this same compiled contract;
        # raw LinkML's Any range admits null even when a key is required.
        validator = _VALIDATORS[key] = Validator(
            str(schema), validation_plugins=[RecordValidationPlugin(
                compile_record_schema(schema, content=content))])
    return validator


def record_conformance(data: dict[str, Any]) -> list[str]:
    """Violations only, for a caller that has separately handled the failure.

    **Never use this to decide that a record is fine.** An empty list means
    "no violations found", which includes "found nothing because the validator
    could not run" — `check_record` is the only call that distinguishes them,
    and collapsing the two is #613 itself.

    Kept for the narrow case of asking what is wrong with a record already
    known to be checkable — chiefly tests, which assert on findings. The
    CLI validation uses `check_record` directly so validator failures remain
    distinct from a conforming record (#614/#620).
    """
    return check_record(data)[0]


class _NoAliasDumper(yaml.SafeDumper):
    """A record names the same thing twice as two values, never as `*id001`:
    an alias is a reference a reader has to chase, and `grep` never resolves."""

    def ignore_aliases(self, data):                          # noqa: D401
        return True


def dump_yaml(data: Any) -> str:
    return yaml.dump(data, Dumper=_NoAliasDumper, sort_keys=False, allow_unicode=True)


@dataclass
class ProvenanceRecord:
    data: dict[str, Any] = field(default_factory=dict)

    #: Set by :meth:`write`. Schema violations found in what was just written.
    #: Empty when the record conforms *and* when it could not be checked — read
    #: :attr:`conformance_failure` to tell those apart (#613).
    conformance: list[str] = field(default_factory=list)

    #: Set by :meth:`write`. Why conformance could not be established, or None
    #: when it was. A record that could not be checked is not a record that
    #: passed, and this is the field that says which happened.
    conformance_failure: str | None = None

    #: Set by :meth:`write`. True if a prior verdict was carried forward, False
    #: if one was found but dropped as stale, None if there was none. The CLI
    #: reads it to say which happened, because a silently dropped verdict is
    #: what made #396 hard to notice.
    validation_carried: bool | None = None

    def write(self, path: Path) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        data = dict(self.data)
        had_prior = False
        if "validation" not in data and path.exists():
            try:
                prior = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
                had_prior = isinstance(prior, dict) and isinstance(
                    prior.get("validation"), dict)
            except Exception:                                # noqa: BLE001
                had_prior = False
        carried = preservable_validation(path, data)
        if carried is not None:
            data["validation"] = carried
            self.validation_carried = True
        elif had_prior:
            self.validation_carried = False
        # A reviewer's attestations on the prior record survive a re-record
        # (#856/#973): `record` rewrites the file from scratch and the inline
        # checks rebuild the blocks afterwards, which deleted
        # `pair_consistency.semantic_review` on every re-recorded v6 record.
        # Carried with the artifacts guard the backfill uses.
        if path.exists():
            try:
                from data_sheets_schema.backfill_checks import ATTESTATIONS, carry_attestations
                prior_rec = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
                for name in ATTESTATIONS:
                    if isinstance(prior_rec.get(name), dict) and isinstance(data.get(name), dict):
                        data[name] = carry_attestations(name, prior_rec[name], data[name])
            except Exception:                                # noqa: BLE001
                pass
        path.write_text(
            "# D4D generation provenance record\n"
            f"# record_version {RECORD_VERSION} — see src/data_sheets_schema/provenance.py\n"
            + dump_yaml(data),
            encoding="utf-8")
        from data_sheets_schema.schema_cache import forget
        forget(path)                               # a reader must not be served the bytes this just replaced (#1203)
        # Checked here, on the write path, not only by a command someone
        # remembers to run (#605). Reported rather than raised: the record is
        # already on disk and is the run's only account of itself, so losing it
        # to a schema complaint would cost more than the complaint is worth.
        # The caller decides — `d4d api run` fails the run on either outcome.
        self.conformance, self.conformance_failure = check_record(data)
        return path


@dataclass
class Contribution:
    """One generated record that a derived record consumed.

    The hash is the point. A derived record that merely names its sources is not
    reproducible: the sources are themselves stochastic outputs that can be
    regenerated under the same label with different content. Pinning the bytes is
    what makes "this came from those" checkable rather than asserted.
    """

    label: str
    project: str
    method: str
    path: str
    sha256: str
    slots: int | None = None
    contributed_slots: int | None = None   # how many slots this source supplied


def contribution(path: Path, *, label: str, project: str, method: str,
                 contributed_slots: int | None = None) -> Contribution:
    # Hashed: a contributing record must be pinned, or "this came from those"
    # is an assertion rather than something checkable.
    art = _hashed_artifact(path)
    if art is None:
        raise FileNotFoundError(f"contributing record does not exist: {path}")
    return Contribution(label=label, project=project, method=method,
                        path=art["path"], sha256=art["sha256"],
                        slots=art["slots"],
                        contributed_slots=contributed_slots)


def _arm_of_sources(sources: list["Contribution"]) -> str:
    arms = {_arm_for(c.method) for c in sources}
    if len(arms) == 1:
        return arms.pop()
    # A merge across arms is a different object from a merge within one, and
    # flattening that to a single name would hide it.
    return "mixed: " + ", ".join(sorted(arms))


def build_derived_record(project: str, method: str, label: str, *,
                         sources: list[Contribution],
                         derivation: str,
                         outputs: dict[str, Path],
                         concat_dir: Path = CONCAT_DIR,
                         extra_notes: list[str] | None = None
                         ) -> ProvenanceRecord:
    """Provenance for a record built from other generated records.

    A fourth mode alongside `live` and `reconstructed`, rather than a flag on
    either. A merged record did not observe a generation and is not a recovered
    account of one — no model produced it, no bundle was read, no prompt was
    sent. Recording it as `live` would assert a generation that never happened;
    recording it as `reconstructed` would imply an original run to recover.

    So the model, prompt and input-bundle fields are absent by construction, and
    what takes their place is the source list: every contributing record pinned
    by md5, plus a statement of the rule that combined them. That is the whole
    factual content of a derived record, and it is checkable — re-running the
    same rule over the same bytes must reproduce it.

    This is what blocked merged records from shipping: `provenance.py` could not
    express "consumed other generated records", and claiming any existing mode
    would have been a false statement about how the artifact came to exist.
    """
    if not sources:
        raise ValueError(
            "a derived record must name its sources; a merge whose inputs are "
            "unrecorded cannot be reproduced or audited")

    # An absent output is fatal here, unlike in a generation record where a
    # phase may legitimately not have produced a report. The output is the whole
    # reason a derived record exists: one whose artifact is missing describes
    # nothing, yet would still be discovered and counted as provenance.
    missing = [k for k, v in outputs.items() if not Path(v).exists()]
    if missing or not outputs:
        raise FileNotFoundError(
            "a derived record must describe an artifact that exists; missing: "
            + (", ".join(f"{k}={outputs[k]}" for k in missing) or "(no outputs given)"))

    data: dict[str, Any] = {
        "record_version": RECORD_VERSION,
        "record_type": "d4d_derived_provenance",
        "record_mode": "derived",
        "record_generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        # The arm comes from the sources, not from the derived method: a merge
        # of baseline records is still about the baseline arm, and asking
        # `_arm_for` about a merged method only yields "unknown".
        "run": {"label": label, "project": project, "method": method,
                "arm": _arm_of_sources(sources),
                "replicate": None},
        # Stated, not implied. A reader must not have to infer from the absence
        # of a model field that no model was involved.
        "derivation": {
            "rule": derivation,
            "source_count": len(sources),
            "reproducible": ("re-running this rule over the pinned source bytes "
                             "must reproduce this record"),
        },
        "sources": [asdict(c) for c in sources],
        "schema": schema_facts(),
        "software": software_facts(),
        "repo": repo_facts(),
        # Hashed here, unlike a generation record: a derived record has no
        # validation block, its output is written and hashed in one step, and
        # the whole point of the record is to pin what came from what.
        "outputs": {k: _hashed_artifact(v) for k, v in outputs.items()},
        "not_applicable": [
            {"field": "model",
             "reason": "no model produced this record; it combines existing ones"},
            {"field": "prompts",
             "reason": "no prompt was sent"},
            {"field": "inputs.bundle_md5",
             "reason": "no source bundle was read; the inputs are the records "
                       "listed under `sources`"},
        ],
        "notes": list(extra_notes or []) or None,
    }
    return ProvenanceRecord(data=data)


#: Files a run is checked against or writes alongside its records, which the
#: record pointed at only implicitly. A reader had the bundle, the prompts, the
#: playbooks, the schemas and the outputs, and had to know by other means that a
#: reasoning log sat beside the record or which pin registry the prompt hashes
#: were judged against.
#:
#: Referenced with a hash rather than inlined: a registry is shared across runs
#: and appended to over time, so copying it into every record would multiply it
#: and still not say which version was in force. The hash does say.
COMPANION_FILES = (
    ("prompt_registry", Path("src/download/prompts/canonical_hashes.yaml"),
     "the pins the recorded prompt hashes were judged against"),
    ("digest_inventory", Path("src/data_sheets_schema/schema/digest_inventory.yaml"),
     "digest to slot inventory, which decides whether a slot predates a pair"),
)


def companion_facts(project: str, method: str, label: str,
                    concat_dir: Path = CONCAT_DIR,
                    reasoning: Path | None = None) -> dict[str, Any]:
    """Everything else a reader of this record may need, by reference.

    The record already names its bundle, prompts, playbooks, schemas, outputs
    and phase snapshots. This adds what it did not: the reasoning log beside it,
    the registries it was checked against, and the telemetry report derived from
    it. A path that does not exist is recorded with `present: false` rather than
    omitted — an absent reasoning log is a fact about the runtime (#400), not a
    gap in the record.
    """
    out: dict[str, Any] = {}
    label_dir = concat_dir / f"{method}_core" / label
    reasoning = reasoning or label_dir / f"{project}_reasoning.jsonl"
    out["reasoning_log"] = {
        "path": repo_relative(reasoning), "present": reasoning.exists(),
        "md5": _md5(reasoning) if reasoning.exists() else None,
        "note": ("one JSON line per phase; absent for a runtime that cannot "
                 "report its own token accounting (#400)")}
    telemetry = Path("data/run_telemetry") / f"{label.rsplit('_rep', 1)[0]}.yaml"
    out["telemetry_report"] = {
        "path": repo_relative(telemetry), "present": telemetry.exists(),
        "note": ("derived from records like this one, per label rather than "
                 "per run; `d4d runs telemetry` writes it")}
    for name, path, note in COMPANION_FILES:
        q = _resource(path)
        out[name] = {"path": repo_relative(path), "present": q.exists(),
                     "md5": _md5(path) if q.exists() else None,
                     "note": note}
    return out


def _condition_claim(label: str, stated: str | None,
                     prompt_paths=None) -> dict[str, Any]:
    """Three sources, strongest first (#1094 review, M2): the runner's own
    statement; the prompt file the record hashes (the bytes the run
    consumed — 15 #420 records are labelled v3 and hashed v1); the label,
    which is an assertion by whoever typed it. The basis says which."""
    from data_sheets_schema.runs import (condition_from_label,        # lazy: runs imports this module
                                         condition_from_prompt_paths)
    if isinstance(stated, str) and stated.strip():
        return {"condition": stated.strip(), "condition_basis": "stated by the runner"}
    by_prompt = condition_from_prompt_paths(str(p) for p in (prompt_paths or []))
    if by_prompt:
        return {"condition": by_prompt,
                "condition_basis": "read from the prompt file the record hashes; no runner stated it"}
    derived = condition_from_label(label)
    if derived:
        return {"condition": derived,
                "condition_basis": "read from the label; no runner stated it and no prompt file names one"}
    return {"condition": None,
            "condition_basis": "no runner stated it, no prompt file names one, and the label names no registered condition"}


def registered_input_paths(selection: dict[str, Any] | None) -> bool:
    """Whether the selected protocol binds input spellings in a registration.

    This is a spelling policy, not validation or permission to execute. The
    protocol's ordinary registration/policy checks still validate its complete
    authority. Native attribution prepares its registration from the selected
    spec; native execution and the neutral supervisor replay that registration.
    Older registration builders select the explicit registered_input_paths
    flag. Standalone receipt-completion v1 pins only policy/limits, not input paths;
    receipt v2/v3 get input authority from shared generation v1/v2.
    """
    if not isinstance(selection, dict):
        return False
    shared = selection.get("shared_generation_version")
    native = selection.get("native_source_attribution_version")
    return (selection.get("registered_input_paths") is True
            or (type(shared) is int and shared != 0
             and selection.get("shared_generation_registration") is not None)
            or (type(native) is int and native != 0))


def build_record(project: str, method: str, label: str, *, mode: str,
                 input_bundle: Path | None = None,
                 input_verified: bool = False,
                 input_asserted: bool = False,
                 input_sidecars_asserted: bool = False,
                 concat_dir: Path = CONCAT_DIR,
                 prompt_paths: list[Path] | None = None,
                 prompt_request: str | None = None,
                 prompt_request_spec: dict[str, Any] | None = None,
                 schema_digest_md5: str | None = None,
                 profile: Any = None,
                 reasoning_effort: str | None = None,
                 phases: list[dict[str, Any]] | None = None,
                 outputs: dict[str, Path] | None = None,
                 extra_notes: list[str] | None = None,
                 receipt_expected: bool = False,
                 condition: str | None = None,
                 condition_source_paths: list[str] | None = None,
                 condition_mismatch_allowed: bool = False,
                 manifest: Path | None | object = AUTO,
                 selected_manifest: Path | None | object = AUTO,
                 chunk_manifest: Path | None = None,
                 manifest_basis: str | None = None) -> ProvenanceRecord:
    """Assemble a provenance record for one project-run.

    ``mode`` is ``live`` or ``reconstructed``. ``input_verified`` must be True
    only when the input bundle on disk is known to be the same bytes the run
    consumed; otherwise the input hash is withheld as unrecoverable.
    ``input_asserted`` is the live recorder's explicit alternative: hash the
    caller-selected files, but qualify their relationship to the consumed
    inputs under ``hash_basis`` and ``unverified``. It grants no verification.
    ``hash_basis`` describes the bundle digest. ``input_sidecars_asserted``
    separately marks chunk/source-manifest bytes as unverified when the live
    recorder has evidence for the bundle but not those sidecars' consumption.
    It does not change the explicit verification contract of other callers.

    ``manifest`` is the source manifest the run *consulted*: a path, or
    ``None`` for a run that selected none, or ``registry.AUTO`` to decide by
    the one rule (the study's only where the bundle is one it declares for
    the project, #621, #1384) once the bundle is known — which is why the
    selection happens below, after a bundle named only in the record's
    header has been read. Before this the study's manifest was hashed into
    every record with a verified bundle, whether or not the run read it,
    which is a false input claim of the kind #470 and #448 forbid.
    ``manifest_basis`` says why none was consulted where that is not the
    default reason (an arm whose header declares the manifest unused,
    #1395). ``chunk_manifest`` is the chunk manifest the run was given
    explicitly, when discovery beside the bundle is not how it found one
    (#1299).
    ``selected_manifest`` keeps the run's selected corpus namespace separate
    from consumed context: an arm may use that namespace for paths/chunk
    names while declaring its manifest context unused. Omitted, it follows
    ``manifest`` for compatibility with direct callers.
    """
    if input_asserted and (input_verified or mode != "live"):
        raise ValueError("asserted input capture requires live, unverified provenance")
    hash_inputs = input_verified or input_asserted
    if input_sidecars_asserted and (mode != "live" or not hash_inputs):
        raise ValueError("asserted sidecar capture requires live input hashing")
    sidecars_unverified = input_asserted or input_sidecars_asserted
    # Taken from the caller when it knows, reconstructed only when it does not.
    # A run with `--out-dir` writes flat into that directory, and rebuilding the
    # standard layout here made the record name output and companion files that
    # were elsewhere or absent — the GitHub assistant's layout, and the same
    # class as the declared-bundle defect: a path assumed rather than derived
    # from the spec that already knew it (#604).
    from data_sheets_schema.corpus import root, relative_to_root, manifest_override, AUTO as CORPUS_AUTO
    from data_sheets_schema.registry import select_manifest
    base = method[:-5] if method.endswith("_core") else method
    outputs = outputs or {}
    namespace = manifest if selected_manifest is AUTO else selected_manifest
    automatic_namespace = namespace is AUTO
    explicit_namespace = manifest_override() is not CORPUS_AUTO if automatic_namespace else True
    if automatic_namespace:
        namespace = select_manifest(project, input_bundle) if input_bundle is not None or explicit_namespace else None
    owner = root(namespace)
    if automatic_namespace and input_bundle is None and not explicit_namespace:
        # Header-only reconstruction needs the discovered artifact address;
        # an ancestor's manifest cannot establish where this run wrote.
        core_address = outputs.get("core") or (
            concat_dir / f"{base}_core" / label / f"{project}_d4d_core.yaml")
        owner = artifact_root(Path(core_address).absolute().with_name(
            f"{project}_provenance.yaml")) or Path.cwd().resolve()
    if concat_dir == CONCAT_DIR:
        concat_dir = relative_to_root(concat_dir, owner)
    full = outputs.get("full") or concat_dir / base / label / f"{project}_d4d.yaml"
    core = outputs.get("core") or (
        concat_dir / f"{base}_core" / label / f"{project}_d4d_core.yaml")
    report = outputs.get("report") or (
        concat_dir / f"{base}_core" / label / f"{project}_reconciliation.md")
    # A flat record's absolute address does not encode its launch directory.
    # Capture input addresses now, while their caller base is still known.
    output_owner = artifact_root(Path(core).absolute().with_name(f"{project}_provenance.yaml"))
    # D76: registered input identities remain absolute in the record as well
    # as in RunSpec, even when publication runs at the corpus root.
    freeze_inputs = (registered_input_paths(prompt_request_spec)
                     or owner != Path.cwd().resolve() or output_owner is None
                     or output_owner.resolve() != Path.cwd().resolve())

    header = parse_header(full)
    unrecoverable: list[dict[str, str]] = []
    # Distinct from unrecoverable: these fields ARE populated, but the value is
    # asserted rather than observed. Collapsing the two would either hide a
    # claim that was never measured, or imply a field is missing when it is
    # present. Both mislead in different directions.
    unverified: list[dict[str, Any]] = []
    notes = list(extra_notes or [])

    # ---- inputs -------------------------------------------------------
    def _rel_if_owned(p: Path | None) -> Path | None:
        if p is None or freeze_inputs or not Path(p).is_absolute():
            return p
        # Lexical collapse before resolving symlinks can select different bytes.
        if ".." in Path(p).parts:
            return p
        try:
            lex = Path(os.path.abspath(p))
            rel = lex.relative_to(owner)
            lex.resolve().relative_to(owner)
            return rel
        except (OSError, RuntimeError, ValueError):
            return p

    bundle = input_bundle
    if bundle is None:
        declared = header.get("Source bundle") or header.get("Source")
        bundle = relative_to_root(Path(declared), owner) if declared else None
    if bundle is not None and freeze_inputs:
        bundle = Path(bundle).absolute()
    elif bundle is not None:
        bundle = _rel_if_owned(Path(bundle))
    if automatic_namespace and input_bundle is None:
        namespace = select_manifest(project, bundle) if bundle is not None else None

    inputs: dict[str, Any] = {"bundle_path": home_relative_input(bundle) if bundle else None,   # `~/…` (issue 7057)
                              "chunks": None,
                              # Whether the procedure wrote a coverage receipt
                              # (#708) — the run's claim about itself, which the
                              # gate reads to tell an absent receipt from one
                              # that was never part of the procedure.
                              "receipt_expected": bool(receipt_expected)}
    if bundle and bundle.exists() and hash_inputs:
        inputs.update({"bundle_md5": _md5(bundle),
                       "bundle_bytes": bundle.stat().st_size,
                       "hash_basis": ("verified identical to the bytes consumed" if input_verified
                                      else "asserted by the recorder caller; consumed bytes not independently verified")})
        if input_asserted:
            unverified.append({"field": "inputs.bundle_md5",
                               "reason": "the selected file was hashed, but no admitted matching bundle digest "
                                         "establishes the bytes consumed; absolute input paths alone are not byte evidence; "
                                         "this recorder does not consult usage ledgers or progress journals"})
        # The chunk manifest that anchors a coverage receipt's ids to these
        # bytes (#707) — only when one exists for exactly this md5; a manifest
        # of some other version of the bundle would attest the wrong file.
        from data_sheets_schema.chunking import chunks_input
        inputs["chunks"] = chunks_input(bundle, inputs["bundle_md5"], manifest=chunk_manifest,
                                         source_manifest=SOURCE_MANIFEST_AUTO if namespace is AUTO else namespace)
        if freeze_inputs and inputs["chunks"] is not None:
            inputs["chunks"]["path"] = home_relative_input(Path(inputs["chunks"]["path"]).absolute())
        elif inputs["chunks"] is not None and inputs["chunks"].get("path"):
            inputs["chunks"]["path"] = home_relative_input(_rel_if_owned(Path(inputs["chunks"]["path"])))
        if sidecars_unverified:
            unverified.append({"field": "inputs.chunks.sha256",
                               "reason": (
                                   "the selected chunk manifest matches the caller's bundle, but its earlier bytes "
                                   "and consumption by the run are not independently verified"
                                   if inputs["chunks"] is not None else
                                   "no valid chunk manifest attests the selected bundle; "
                                   "the chunk bytes consumed by the run are not independently verified")})
    elif bundle:
        inputs["bundle_md5"] = None
        inputs["chunks"] = None      # nothing anchors chunk ids to unverified bytes (#716)
        if mode == "live":
            # A live run knows its own input. Failing to hash it is a defect in
            # the capture, not an unrecoverable historical fact.
            raise FileNotFoundError(
                f"live provenance requires a readable input bundle; {bundle} "
                "is missing or unverified"
            )
        unrecoverable.append({
            "field": "inputs.bundle_md5",
            "reason": ("the bytes consumed by this run have not been verified; "
                       "hashing a present-day file would not establish the "
                       "historical input identity"),
        })

    if manifest is AUTO:
        from data_sheets_schema.registry import select_manifest
        header_manifest = header.get("Source manifest", "").strip()
        if manifest_declared_unused(header_manifest):
            manifest = None
            manifest_basis = manifest_basis or f"the output header declares the source manifest unused ({header_manifest})"
        elif header_manifest:
            manifest = relative_to_root(Path(header_manifest), owner)
            manifest_basis = manifest_basis or "the output header declares this source manifest"
        else:
            manifest = select_manifest(project, bundle) if bundle is not None else None
    if manifest is None:
        # No manifest was consulted, so none is an input. Stated, not
        # left as the study's path with a null hash, which would read as
        # "the study's manifest, edited since" (#621).
        inputs["source_manifest"] = {
            "path": None, "md5": None,
            "basis": manifest_basis or (
                "no source manifest was selected for this run")}
    else:
        manifest = Path(manifest)
        if freeze_inputs:
            manifest = manifest.absolute()
        else:
            manifest = _rel_if_owned(manifest)
        try:
            manifest_md5 = _md5(manifest)
        except OSError:
            manifest_md5 = None
        if hash_inputs and manifest_md5 is not None:
            inputs["source_manifest"] = {"path": home_relative_input(manifest), "md5": manifest_md5}
            if sidecars_unverified:
                unverified.append({"field": "inputs.source_manifest.md5",
                                   "reason": "the caller-selected source manifest was hashed; "
                                             "the bytes consumed by the run are not independently verified"})
        else:
            inputs["source_manifest"] = {"path": home_relative_input(manifest), "md5": None}
            unrecoverable.append({
                "field": "inputs.source_manifest.md5",
                "reason": ("the selected source manifest is missing or unreadable"
                           if manifest_md5 is None else
                           "the source manifest bytes consumed by this run have not been verified"),
            })
        if manifest_basis:
            inputs["source_manifest"]["basis"] = manifest_basis

    # ---- agent playbooks -------------------------------------------------
    # Hashed only for a live record. A reconstructed one is assembled today,
    # and today's `.claude/` content is not what a historical run followed —
    # recording it would be the fabricated provenance claim this module's
    # docstring forbids, in the same shape as hashing a since-refreshed bundle
    # and attributing it to an April run. Raised reviewing #420.
    if mode == "live":
        runtime = (prompt_request_spec or {}).get("runtime")
        playbooks = playbook_facts(
            consumed=runtime_reads_playbooks(runtime))
    else:
        playbooks = None
        unrecoverable.append({
            "field": "playbooks",
            "reason": ("the instruction files a past run followed cannot be "
                       "recovered; today's .claude/ content is not evidence "
                       "about it"),
        })

    # ---- model identity ------------------------------------------------
    model = {k.lower().replace(" ", "_"): v for k, v in header.items()
             if k in ("Generation Method", "Agent runtime", "Provider", "Model",
                      "Reasoning effort", "Mode", "Temperature")}
    if not model.get("model"):
        unrecoverable.append({
            "field": "model.model",
            "reason": "the record header predates model identity being written into headers",
        })

    # Temperature in a Claude Code header is asserted by the agent because the
    # prompt template says to write it, not observed from a setting the runtime
    # exposes. Recording it as though it were measured would be the same class
    # of false claim this module exists to prevent.
    from data_sheets_schema.agentic_runtime import UNOBSERVED_TEMPERATURE
    from data_sheets_schema.runs import is_claude_code_runtime   # lazy: runs imports this module
    # Either Claude Code arm (#2213): the direct arm's runtime string differs
    # in its transport suffix, and its header values have the same standing.
    claude_code = is_claude_code_runtime(model.get("agent_runtime"))
    if model.get("temperature") == UNOBSERVED_TEMPERATURE:
        model["temperature"] = None
        model["temperature_basis"] = "not observed from the agent runtime"
        unverified.append({
            "field": "model.temperature", "value": None,
            "reason": ("the header declares that the native runtime's temperature "
                       "was not observed; neither a prompt example nor the shared "
                       "API configuration supplies an observed setting"),
        })
    elif model.get("temperature") and claude_code:
        model["temperature_basis"] = "asserted by the generating agent, not observed"
        unverified.append({
            "field": "model.temperature",
            "value": model.get("temperature"),
            "reason": ("the Claude Code runtime does not expose a temperature "
                       "setting to the agent or to this recorder; the header "
                       "value restates the prompt template rather than a "
                       "measured parameter. A direct API run can observe it."),
        })

    # Reasoning effort (#397). No generic prompt names it — `{EFFORT}` appears
    # in none of v1-v4 — so `parse_header` finds nothing and 12 of the 2026-08
    # API records carry no effort at all. The three agentic sweeps that do have
    # it got it because a launch message said to write it by hand, which is the
    # out-of-band intervention #419/#422 exist to remove.
    #
    # Fixed here rather than in the prompt on purpose: adding a header line to
    # v3 would change its bytes, re-baseline the condition for every project,
    # and now require a pin rotation (#432). The recorder can establish the same
    # fact without touching a frozen baseline.
    #
    # Never write "default", "unspecified" or "n/a" as a value. Where no effort
    # can be established the field stays absent and the gap is named in
    # `unverified`, because a run that did not choose an effort is a different
    # claim from a run whose effort is unknown.
    header_effort_value = str(model.get("reasoning_effort") or "").strip().lower() or None
    if not model.get("reasoning_effort"):
        derived, basis = _effort_from_route(model.get("model"))
        if derived and reasoning_effort and derived != reasoning_effort:
            # Keep the route — it is evidence and the flag is a claim — but do
            # not erase the disagreement (#451). Either the run was launched
            # against a route the operator did not intend, or the operator's
            # account of the run is wrong; both are worth catching, and a
            # silent preference reports neither. Same shape as the model
            # mismatch note below.
            notes.append(
                f"Reasoning effort mismatch: the route {model.get('model')!r} "
                f"names {derived!r} while the launcher passed "
                f"{reasoning_effort!r}. The route is recorded; the launcher's "
                "value is not what this run ran at.")
        if derived:
            model["reasoning_effort"] = derived
            model["reasoning_effort_basis"] = basis
        elif reasoning_effort:
            model["reasoning_effort"] = reasoning_effort
            model["reasoning_effort_basis"] = (
                "asserted by the launcher via --reasoning-effort, not observed")
            unverified.append({
                "field": "model.reasoning_effort",
                "value": reasoning_effort,
                "reason": ("supplied on the command line; neither the record "
                           "header nor the model route carries it, so nothing "
                           "here observed it"),
            })
        else:
            unverified.append({
                "field": "model.reasoning_effort",
                "value": None,
                "reason": (f"no effort is recorded: the header carries none and "
                           f"the route {model.get('model') or 'unknown'!r} "
                           "exposes no effort ladder, so the provider default "
                           "applied. That is not a value this run chose, and it "
                           "is not comparable with a run that named one."),
            })
    elif claude_code:
        # Not the same standing as the temperature it sits beside (#449). The
        # Claude Code runtime exposes no temperature knob, so that header value
        # can only ever be a restatement of the prompt template. It *does*
        # expose reasoning effort, as `CLAUDE_EFFORT` — the 2026-08-07 sweep's
        # agents were told where to read the value, not what value to write.
        #
        # Corroborate rather than substitute. `d4d provenance record` can be
        # run from a different session than the one that generated the record,
        # and reading the variable unconditionally would assert the recording
        # session's effort as the generating run's. So the environment can only
        # confirm a header value, never supply or overwrite one.
        env_effort = (os.environ.get("CLAUDE_EFFORT") or "").strip().lower()
        header_effort = str(model["reasoning_effort"]).strip().lower()
        if env_effort and env_effort == header_effort:
            model.setdefault("reasoning_effort_basis",
                             "observed: matches CLAUDE_EFFORT in the recording "
                             "runtime, which is where the generating agent read it")
        elif env_effort:
            model.setdefault("reasoning_effort_basis",
                             "asserted by the generating agent, not observed")
            unverified.append({
                "field": "model.reasoning_effort",
                "value": model["reasoning_effort"],
                "reason": (f"the header says {header_effort!r} while "
                           f"CLAUDE_EFFORT reads {env_effort!r} here. Those "
                           "disagree, but this recorder may be a different "
                           "session than the one that generated the record, so "
                           "the environment does not settle it."),
            })
        else:
            model.setdefault("reasoning_effort_basis",
                             "asserted by the generating agent, not observed")
    if header_effort_value and reasoning_effort and header_effort_value != reasoning_effort.strip().lower():
        # A header effort and a launcher flag that disagree (#2221): the
        # header is what the record says and stays recorded, as the route
        # does above, but the disagreement is not erased. Under a registered
        # specification the flag is the specification's own assertion
        # (#2216), so this is the one route by which a generated header can
        # contradict the launcher unnoticed. The note names the standing the
        # header already has, and the field gets one `unverified` entry at
        # most (#2257): the flag may have been typed, or taken from the
        # registered specification when the copied recorder line dropped it.
        corroborated = str(model.get("reasoning_effort_basis") or "").startswith("observed")
        standing = ("corroborated by CLAUDE_EFFORT in the recording session" if corroborated
                    else "the generating agent's assertion, not observed")
        notes.append(
            f"Reasoning effort mismatch: the record header says "
            f"{header_effort_value!r} ({standing}) while the launcher's flag, "
            f"or the registered specification the copied recorder line "
            f"carries, says {reasoning_effort!r}. The header is recorded; the "
            "launcher's value is what the run was declared to run at.")
        reason = (f"the header says {header_effort_value!r} while the launcher's "
                  f"flag or the registered specification says {reasoning_effort!r}; "
                  + ("the header is corroborated by the recording session's CLAUDE_EFFORT and the flag is not"
                     if corroborated else "the two disagree and neither observed the runtime"))
        existing = next((u for u in unverified if u.get("field") == "model.reasoning_effort"), None)
        if existing is None:
            unverified.append({"field": "model.reasoning_effort", "value": model.get("reasoning_effort"),
                               "reason": reason})
        else:
            existing["reason"] = existing["reason"].rstrip(".") + ". Also, " + reason

    cfg = load_generation_config()
    declared = (cfg.get("model") or {}) if isinstance(cfg, dict) else {}
    if declared:
        model["shared_config"] = {
            "path": str(DETERMINISTIC_CONFIG),
            "name": declared.get("name"),
            "temperature": declared.get("temperature"),
            "max_tokens": declared.get("max_tokens"),
        }
        # Exact inequality, not substring (#349). The pin `claude-opus-5` is a
        # substring of every family variant — `claude-opus-5[1m]`,
        # `google/claude-opus-5-high` — so a containment test can never fire
        # for route drift, which is precisely what this note exists to record.
        if declared.get("name") and model.get("model") and \
                str(declared["name"]) != str(model["model"]):
            notes.append(
                f"Model mismatch: this run used {model['model']!r} while "
                f"{DETERMINISTIC_CONFIG} pins {declared['name']!r}. The two "
                "generation paths are not running the same model.")

    # ---- system --------------------------------------------------------
    if mode == "live":
        system = system_facts()
    else:
        system = {"note": ("not recorded at run time; the current machine is "
                           "not evidence of what produced this run")}
        unrecoverable.append({
            "field": "system",
            "reason": "hardware was not captured when this run executed",
        })

    data: dict[str, Any] = {
        "record_version": RECORD_VERSION,
        "record_type": "d4d_generation_provenance",
        "record_mode": mode,
        "record_generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "run": {"label": label, "project": project, "method": method,
                "arm": _arm_for(base),
                "replicate": _replicate_for(label),
                # The condition the run claims, so a record can be
                # contradicted by its label the way `uncanonical` contradicts
                # a prompt (#1094): stated by the runner where it knows it,
                # read off the label otherwise, and the basis says which.
                **_condition_claim(label, condition,
                                   condition_source_paths if condition_source_paths is not None
                                   else [str(p) for p in (prompt_paths or [])]),
                **({"condition_mismatch_allowed": True} if condition_mismatch_allowed else {})},
        "model": model or None,
        "prompts": prompt_facts(prompt_paths, prompt_request,
                                prompt_request_spec),
        "playbooks": playbooks,
        # The agentic path's answer to the API path's `api_usage` (#562).
        # None when the run said nothing, which is honest: the phases are not
        # inferred from the artifacts on disk, because a phase that ran and a
        # phase whose output happens to exist are different claims.
        "phase_log": phase_facts(phases or []),
        # The digest md5 names the instrument; the profile and the basis of
        # its selection say why it is that one (#1443) — two records made
        # under different profiles differ only here and in the md5.
        "schema": schema_facts() | (
            {"digest_md5": schema_digest_md5} if schema_digest_md5 else {}) | (
            {"profile": profile.name, "profile_basis": profile.basis} if profile else {}),
        "software": software_facts() if mode == "live" else {
            "note": "reconstructed; versions are today's, not the run's"},
        "repo": repo_facts(),
        "system": system,
        "inputs": inputs,
        "outputs": {"full": _artifact(full), "core": _artifact(core),
                    "report": _artifact(report)},
        # Everything else a reader may need, by reference rather than by copy.
        "companions": companion_facts(project, method, label, concat_dir,
                                      reasoning=outputs.get("reasoning")),
        "unrecoverable": unrecoverable or None,
        "unverified": unverified or None,
        "notes": notes or None,
    }
    return ProvenanceRecord(data)


def _arm_for(method: str) -> str:
    from data_sheets_schema.runs import ARM_BY_METHOD
    return ARM_BY_METHOD.get(method, "unknown")


def _replicate_for(label: str) -> int | None:
    from data_sheets_schema.runs import REPLICATE_RE
    m = REPLICATE_RE.match(label)
    return int(m.group("replicate")) if m else None


def record_path_for(project: str, method: str, label: str,
                    concat_dir: Path = CONCAT_DIR) -> Path:
    if concat_dir == CONCAT_DIR:
        from data_sheets_schema.corpus import anchored
        concat_dir = anchored(concat_dir)
    base = method[:-5] if method.endswith("_core") else method
    return concat_dir / f"{base}_core" / label / f"{project}_provenance.yaml"


def migrate_record_hashes(path: Path, *, dry_run: bool = True) -> dict[str, Any]:
    """Replace md5 with sha256 in one record, but only where verifiable.

    The verification order is the point. An entry is re-hashed only after its
    recorded md5 is confirmed to still match the file, which proves the bytes are
    the ones that hash described. Re-hashing without that check would launder a
    *stale* verdict into a fresh-looking one — the record would gain a correct
    sha256 for content that no longer matches the verdict attached to it, and the
    staleness that `validation_status` exists to surface would be erased.

    Entries that cannot be verified keep their md5 and are reported, not
    rewritten.
    """
    import yaml as _yaml

    data = _yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    migrated: list[str] = []
    skipped: list[dict[str, str]] = []

    def _walk(node: Any, trail: str = "") -> None:
        if isinstance(node, dict):
            if node.get("md5") and node.get("path") and not node.get("sha256"):
                p = recorded_input_path(node["path"])          # `~/…` expands (issue 7057)
                if p is None or not p.exists():
                    skipped.append({"at": trail, "why": "file absent"})
                elif _md5(p) != node["md5"]:
                    skipped.append({"at": trail, "why": "recorded md5 no longer "
                                    "matches; the entry is stale and must not "
                                    "be re-hashed"})
                else:
                    node["sha256"] = _sha256(p)
                    node.pop("md5")
                    migrated.append(trail)
            for k, v in node.items():
                _walk(v, f"{trail}.{k}" if trail else k)
        elif isinstance(node, list):
            for i, v in enumerate(node):
                _walk(v, f"{trail}[{i}]")

    _walk(data)

    # Scalar hash fields, which carry no path of their own.
    for section, key, target in (("inputs", "bundle_md5", "bundle_sha256"),
                                 ("inputs", "source_manifest", None)):
        node = data.get(section) or {}
        if key == "bundle_md5" and node.get(key) and not node.get(target):
            bundle = recorded_input_path(node["bundle_path"]) if node.get("bundle_path") else None
            if bundle is not None and bundle.exists() and _md5(bundle) == node[key]:
                node[target] = _sha256(bundle)
                node.pop(key)
                migrated.append(f"{section}.{key}")
            else:
                skipped.append({"at": f"{section}.{key}",
                                "why": "bundle absent or no longer matches"})

    if migrated and not dry_run:
        if skipped:
            data.setdefault("notes", None)
        ProvenanceRecord(data=data).write(path)

    return {"path": str(path), "migrated": migrated, "skipped": skipped,
            "dry_run": dry_run}


def strip_output_hashes(path: Path, *, dry_run: bool = True) -> dict[str, Any]:
    """Remove integrity claims from `outputs`, keeping the description.

    Not a cover-up of the 89 stale hashes: it is the removal of a claim that was
    made at the wrong moment and never checked. The artifacts themselves are
    pinned by `validation.artifacts`, written after the run and verified
    164/164. Keeping a second, earlier, unverified hash meant maintaining two
    claims about the same bytes and believing the wrong one.

    `bytes` and `slots` stay. A stale description is a note that has drifted; a
    stale hash is a guarantee that is false.
    """
    import yaml as _yaml

    data = _yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if data.get("record_mode") == "derived":
        # A derived record has no validation block; its outputs are the only
        # pinning it has, and they are written and hashed in one step.
        return {"path": str(path), "removed": [], "skipped": "derived record"}

    removed = []
    for key, entry in (data.get("outputs") or {}).items():
        if not isinstance(entry, dict):
            continue
        for algo in ("sha256", "md5"):
            if entry.pop(algo, None) is not None:
                removed.append(f"outputs.{key}.{algo}")
    if removed and not dry_run:
        ProvenanceRecord(data=data).write(path)
    return {"path": str(path), "removed": removed, "dry_run": dry_run}


HISTORICAL_RECOVERED = "recovered"
HISTORICAL_NO_HEADER = "no_prompt_header"
HISTORICAL_NO_COMMIT = "no_commit_at_or_before_run"
HISTORICAL_ALREADY = "already_recorded"


def _prompt_path_from_header(value: str | None) -> str | None:
    """The path out of a `# Prompt:` header line.

    Headers carry a trailing gloss — "… (identical for all projects)" — which
    is prose about the condition, not part of the path.
    """
    if not value:
        return None
    path = value.split("(", 1)[0].strip()
    return path or None


def resolve_historical_prompt(project: str, method: str, label: str,
                              concat_dir: Path = CONCAT_DIR) -> dict[str, Any]:
    """Recover the prompt a pre-#395 agentic run consumed, as of its own commit.

    `d4d provenance record --prompt` records prompts for live runs; `backfill`
    has no equivalent, so every agentic record written before it carries
    ``prompts: null`` (#399).

    This is a resolver rather than a flag, for the reason the issue gives: the
    honest answer differs per run, and an operator asserting a hash by hand is
    exactly what should not be possible.

    **The hash is of the bytes at the run's commit, never today's.** That is not
    a hypothetical precaution here — `d4d_generic_arm_prompt.md` was edited on
    2026-07-29, the day after the 15 runs that name it, and the two versions
    differ by 16 lines:

        at 2026-07-28 (what those runs read)   7e9a67f7…
        at 2026-07-29 and today                0fbc626b…

    Recording today's hash would assert that a 2026-07-28 run used a prompt
    which did not yet exist.

    Four outcomes. Only ``recovered`` carries a hash; the rest say why not,
    because "unrecoverable" and "not looked at" must not read alike.
    """
    from data_sheets_schema.runs import record_path

    record = record_path_for(project, method, label, concat_dir)
    if record.exists():
        try:
            existing = yaml.safe_load(record.read_text(encoding="utf-8")) or {}
        except (yaml.YAMLError, OSError, UnicodeDecodeError):
            existing = {}
        if existing.get("prompts"):
            return {"status": HISTORICAL_ALREADY}

    full = record_path(method, label, project, concat_dir)
    declared = _prompt_path_from_header(parse_header(full).get("Prompt"))
    if not declared:
        return {"status": HISTORICAL_NO_HEADER,
                "note": ("no `# Prompt:` header; the prompt was supplied inline "
                         "and is not recoverable from any artefact")}

    run_date = label[:10]
    try:
        commit = subprocess.run(
            ["git", "log", "-1", "--format=%H",
             f"--until={run_date} 23:59:59", "--", declared],
            capture_output=True, text=True, check=False).stdout.strip()
    except OSError:
        commit = ""
    if not commit:
        return {"status": HISTORICAL_NO_COMMIT, "path": declared,
                "note": (f"{declared} has no commit at or before {run_date}, so "
                         "the bytes that run consumed cannot be recovered")}

    blob = subprocess.run(["git", "show", f"{commit}:{declared}"],
                          capture_output=True, check=False)
    if blob.returncode != 0:
        return {"status": HISTORICAL_NO_COMMIT, "path": declared,
                "note": f"{declared} is absent from {commit[:12]}"}

    return {"status": HISTORICAL_RECOVERED,
            "path": repo_relative(declared),
            "sha256": hashlib.sha256(blob.stdout).hexdigest(),
            "bytes": len(blob.stdout),
            "commit": commit,
            "as_of": run_date}


def apply_historical_prompt(project: str, method: str, label: str,
                            concat_dir: Path = CONCAT_DIR) -> dict[str, Any] | None:
    """Write a recovered prompt into a record that carries ``prompts: null``.

    Records what was recovered *and how*: the commit, the date it was resolved
    as of, and a note saying the hash is of the bytes at that commit rather than
    of the file today. Without that a reader cannot tell this apart from a live
    capture, and the two are not the same evidence.
    """
    resolved = resolve_historical_prompt(project, method, label, concat_dir)
    if resolved.get("status") != HISTORICAL_RECOVERED:
        return None

    path = record_path_for(project, method, label, concat_dir)
    text = path.read_text(encoding="utf-8")
    preamble = "".join(itertools.takewhile(lambda ln: ln.startswith("#"),
                                           text.splitlines(keepends=True)))
    data = yaml.safe_load(text) or {}
    data["prompts"] = {
        "hash_algorithm": PROMPT_HASH,
        "files": [{"path": resolved["path"], "sha256": resolved["sha256"],
                   "bytes": resolved["bytes"], "exists": True}],
        "recovery": {
            "method": "resolved from the run's `# Prompt:` header",
            "commit": resolved["commit"],
            "as_of": resolved["as_of"],
            "note": ("hash is of the bytes at that commit, not of the file "
                     "today — this prompt was edited after the run (#399)"),
        },
    }
    new = path.with_suffix(path.suffix + ".tmp")
    new.write_text(
        preamble + yaml.safe_dump(data, sort_keys=False, allow_unicode=True),
        encoding="utf-8")
    new.replace(path)
    return resolved


BUNDLE_MD5_RECOVERED = "recovered"
BUNDLE_MD5_ALREADY = "already_recorded"
BUNDLE_MD5_NO_PATH = "no_bundle_path"
BUNDLE_MD5_NO_SHA256 = "no_bundle_sha256"
BUNDLE_MD5_NO_BLOB = "no_blob_matches_the_recorded_sha256"
BUNDLE_MD5_UNREADABLE = "record_unreadable"
BUNDLE_MD5_GIT_UNAVAILABLE = "git_unavailable"

#: The repository root, so the pathspec resolves the same from any cwd
#: (#1129 review, finding 3: run from a subdirectory, `git log -- <path>`
#: silently listed nothing and the tool reported "in no commit").
_REPO_ROOT = Path(__file__).resolve().parents[2]


class GitUnavailable(RuntimeError):
    """`git log` did not run or did not succeed — absence of evidence is not
    evidence of absence, and the caller must not report the corpus."""


def bundle_bytes_for(bundle_path: str, md5: str | None = None,
                     sha256: str | None = None) -> tuple[bytes, dict[str, str]] | None:
    """The bytes of the newest committed version of a repository file whose
    md5 (or sha256) is the one given, with that version's history entry,
    or None when no committed version matches. Raises `GitUnavailable` as
    `bundle_blob_history` does. Every hash given must match.

    The lookup is by path and hash only, so it serves any committed file;
    `committed_bytes_for` is the same function under a name that says so
    (#3412). Its first use, and the reason for the name, is a record's
    declared bundle (#1140): a receipt was written against the bytes the
    record hashed, and a recompute of its block on today's bundle is a
    recompute against the wrong text; this lets the block be recomputed on
    the right one after the path has drifted. `d4d receipts sources
    --at-run-commit` recovers a run's source manifest the same way (#3050)."""
    if not md5 and not sha256:
        return None
    if "\0" not in bundle_path and (named := recorded_input_path(bundle_path)) is not None and named.is_absolute():
        tail = _repo_preprocessed_tail(named)      # a `~/…` spelling reads as its expansion (issue 7057)
        if tail is not None or is_home_relative(bundle_path):
            bundle_path = tail.as_posix() if tail is not None else str(named)
    for entry in bundle_blob_history(bundle_path):
        # Every hash given must match (#1187 review, S2): a version that
        # matches one and not the other is not the version the record read.
        md5_ok = entry["md5"] == md5 if md5 else None
        sha_ok = entry["sha256"] == sha256 if sha256 else None
        if any(ok is False for ok in (md5_ok, sha_ok)) or not any(ok for ok in (md5_ok, sha_ok)):
            continue
        blob = subprocess.run(["git", "show", f"{entry['commit']}:{bundle_path}"],
                              capture_output=True, check=False, cwd=_REPO_ROOT)
        if blob.returncode != 0:
            raise GitUnavailable(blob.stderr.decode("utf-8", "replace").strip()
                                 or f"git show failed for {entry['commit']}:{bundle_path}")
        matched = [name for name, ok in (("md5", md5_ok), ("sha256", sha_ok)) if ok]
        return blob.stdout, {**entry, "matched_on": matched}
    return None


# Not memoised itself: it expands a `~/…` spelling first, so the memo below keys on the expanded path (issue 7133).
def bundle_blob_history(bundle_path: str) -> tuple[dict[str, str], ...]:
    """Every committed version of a repository file reachable from HEAD
    under this name, on every merged side (`--full-history`; 17 versions
    of the AI_READI bundle against 10 under default simplification),
    newest first: commit, date, and the sha256 and md5 of the bytes at that
    commit. Nothing here is specific to bundles, which were its first
    subject; `committed_blob_history` is the same function under a neutral
    name (#3412). Not across a rename: `--follow` cancels `--full-history`
    and the pre-rename blob lives under a name this function does not read
    (#1132 round 2). Memoised per path, whatever the file (one cache,
    shared by both names): the bundle-md5 backfill asks once per record
    and 82 records name 11 paths. Read-only result — the cached dicts are
    shared. Raises `GitUnavailable` when the log call fails, or when the
    repository is a shallow clone — CI checks out one commit, and a
    one-commit history reads as "no version matches" for every record
    whose bytes an earlier commit holds — rather than returning an empty
    or truncated history."""
    if "\0" not in bundle_path and is_home_relative(bundle_path):
        # A record's `~/…` spelling names its expansion (issue 7057). One
        # this process cannot expand names nothing git can be asked about.
        # Expanded before the memo, never inside it: a cached `~/x` would
        # otherwise outlive a change of home, and answer where the home has
        # since become unusable (issue 7133).
        named = recorded_input_path(bundle_path)
        if named is None:
            raise GitUnavailable(f"{bundle_path} {UNEXPANDABLE_HOME_INPUT}, so no committed version "
                                 "of it can be looked for")
        bundle_path = str(named)
    return _bundle_blob_history_memo(bundle_path)


@functools.lru_cache(maxsize=None)
def _bundle_blob_history_memo(bundle_path: str) -> tuple[dict[str, str], ...]:
    """`bundle_blob_history` for a path already expanded: the memo itself,
    keyed on a spelling that no longer depends on this process's home."""
    if "\0" not in bundle_path and Path(bundle_path).is_absolute():
        tail = _repo_preprocessed_tail(Path(bundle_path))
        if tail is not None:
            bundle_path = tail.as_posix()
    shallow = subprocess.run(["git", "rev-parse", "--is-shallow-repository"],
                             capture_output=True, text=True, check=False, cwd=_REPO_ROOT)
    if shallow.returncode != 0:
        raise GitUnavailable(shallow.stderr.strip() or "git rev-parse failed")
    answer = shallow.stdout.strip()
    if answer not in ("true", "false"):
        # A git older than 2.15 echoes an option it does not know and exits 0
        # (#1132 round 4): a probe that cannot fail must not read as "not shallow".
        raise GitUnavailable(f"git rev-parse --is-shallow-repository answered {answer!r}, not true/false")
    if answer == "true":
        raise GitUnavailable("shallow clone: the history is truncated, so a version that does "
                             "not match is not evidence that none exists (unshallow first)")
    log = subprocess.run(["git", "log", "--full-history", "--format=%H %ad",
                          "--date=short", "--", bundle_path],
                         capture_output=True, text=True, check=False, cwd=_REPO_ROOT)
    if log.returncode != 0:
        raise GitUnavailable(log.stderr.strip() or f"git log failed for {bundle_path}")
    out = []
    for line in log.stdout.splitlines():
        commit, date = line.split(maxsplit=1)
        blob = subprocess.run(["git", "show", f"{commit}:{bundle_path}"], capture_output=True,
                              check=False, cwd=_REPO_ROOT)
        if blob.returncode != 0:
            err = blob.stderr.decode("utf-8", "replace")
            if "does not exist in" in err or "exists on disk, but not in" in err:
                continue                              # not this path at that commit
            # Anything else — an object a partial clone never fetched, a
            # corrupt store — is a tool failure, not a version that does not
            # match (#1132 round 4).
            raise GitUnavailable(f"git show {commit[:12]}:{bundle_path}: {err.strip() or 'failed'}")
        out.append({"commit": commit, "date": date,
                    "sha256": hashlib.sha256(blob.stdout).hexdigest(),
                    "md5": hashlib.md5(blob.stdout).hexdigest()})
    return tuple(out)


# The memo's controls, under the name callers have always used (issue 7133).
bundle_blob_history.cache_clear = _bundle_blob_history_memo.cache_clear
bundle_blob_history.cache_info = _bundle_blob_history_memo.cache_info


# Neutral names for the two lookups above (#3412): they recover any
# committed file by path and hash, not only a bundle. Aliases, not wrappers,
# so behaviour and the memo cache are one. A caller resolves the name it
# imports at call time, so a test patches the name its code calls.
committed_bytes_for = bundle_bytes_for
committed_blob_history = bundle_blob_history


def resolve_bundle_md5(record_path: Path,
                       history=bundle_blob_history) -> dict[str, Any]:
    """Recover `inputs.bundle_md5` for a record that predates md5 recording
    (#1121), by proof rather than by guess: the 82 such records carry
    `inputs.bundle_sha256` of the bytes they consumed, and the md5 is taken
    from the committed version of the bundle whose sha256 equals it.

    Not from `repo.commit`: those runs read bundles regenerated in a dirty
    tree (`repo.dirty: true`), and the bytes at the recorded commit are an
    older version — recovering by commit would have written a hash the run
    never read for 27 of the 82. The sha256 match is the evidence.
    """
    try:
        text = record_path.read_text(encoding="utf-8")
        data = yaml.safe_load(text) or {}
    except (OSError, yaml.YAMLError, UnicodeDecodeError) as exc:
        return {"status": BUNDLE_MD5_UNREADABLE, "note": f"record unreadable: {type(exc).__name__}"}
    inputs = data.get("inputs") or {}
    if inputs.get("bundle_md5"):
        return {"status": BUNDLE_MD5_ALREADY}
    if not inputs.get("bundle_path"):
        return {"status": BUNDLE_MD5_NO_PATH, "note": "the record names no bundle"}
    sha = inputs.get("bundle_sha256")
    if not sha:
        return {"status": BUNDLE_MD5_NO_SHA256,
                "note": "the record carries no sha256 of the bytes it read, so nothing can prove a recovered md5"}
    try:
        versions = list(history(inputs["bundle_path"]))
    except GitUnavailable as exc:
        return {"status": BUNDLE_MD5_GIT_UNAVAILABLE, "path": inputs["bundle_path"], "note": str(exc)}
    matches = [b for b in versions if b["sha256"] == sha]
    if matches:
        # The OLDEST matching commit — when the bytes entered history — not
        # the newest: identical content re-committed (merge sides under
        # --full-history) would otherwise name an arbitrary later commit.
        # By date, with list position (git's reverse-chronological order)
        # as the tie-break, so the intent does not rest on that order.
        blob = min(reversed(matches), key=lambda b: b["date"])
        return {"status": BUNDLE_MD5_RECOVERED, "md5": blob["md5"], "commit": blob["commit"],
                "date": blob["date"], "path": inputs["bundle_path"], "matches": len(matches)}
    return {"status": BUNDLE_MD5_NO_BLOB, "path": inputs["bundle_path"],
            "note": (f"none of the {len(versions)} committed version(s) of the bundle hashes to the "
                     "record's bundle_sha256")}


def apply_bundle_md5(record_path: Path, history=bundle_blob_history) -> dict[str, Any] | None:
    """Write the recovered md5 and its basis, keeping the `#` header (#1121).

    The write is `safe_load` → `safe_dump(sort_keys=False)`, the path
    `apply_historical_prompt` uses. Non-destructive here because these
    records were emitted by that same dumper, so the round-trip is a fixed
    point (verified: 4 lines added, 0 deleted, on all 82). A record carrying
    interior comments, anchors or non-canonical scalars would be reformatted
    — a property of this population, not of the method (#1129 review)."""
    resolved = resolve_bundle_md5(record_path, history)
    if resolved.get("status") != BUNDLE_MD5_RECOVERED:
        return None
    text = record_path.read_text(encoding="utf-8")
    preamble = "".join(itertools.takewhile(lambda ln: ln.startswith("#"),
                                           text.splitlines(keepends=True)))
    data = yaml.safe_load(text) or {}
    data["inputs"]["bundle_md5"] = resolved["md5"]
    data["inputs"]["bundle_md5_basis"] = (
        f"recovered (#1121): the md5 of the bundle at commit {resolved['commit'][:12]} "
        f"({resolved['date']}), whose sha256 equals this record's bundle_sha256 — "
        "the bytes the run read, not the file today")
    new = record_path.with_suffix(record_path.suffix + ".tmp")
    new.write_text(preamble + yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
    new.replace(record_path)
    return resolved


_PLAYBOOK_REF = re.compile(r"\.claude/[A-Za-z0-9_/.-]*\.md")

#: Where the reference chain starts. The launch instruction's first lines name
#: the guard and the playbook; everything else is reached from those.
PLAYBOOK_ROOTS = (Path("src/download/prompts/d4d_generic_arm_prompt.md"),)


def referenced_playbooks(roots: tuple[Path, ...] = PLAYBOOK_ROOTS
                         ) -> tuple[Path, ...]:
    """Every `.claude/*.md` reachable from the launch instruction (#431).

    `AGENT_PLAYBOOKS` is a claim about which files carry decision rules, and it
    was maintained by hand with nothing checking it against the tree. Two
    failures follow. A **renamed** playbook silently becomes `exists: false`,
    so the record attests that a file the agent actually read was absent. A
    **new** playbook is invisible: add a fourth instruction file, tell the
    agent to read it, and no record mentions it.

    Both are the original problem one level up — instructions reaching the
    model through files nobody tracks — which is what hashing playbooks exists
    to stop.

    Derived by following references rather than globbing `.claude/`: a glob
    would hash files no run reads, and a record's playbook list would then
    change whenever an unrelated command was added. The prompt body names the
    guard and the playbook; the playbook names the agent file. That closure is
    the set, and a test asserts `AGENT_PLAYBOOKS` equals it.

    Sorted for determinism — a record's playbook list must not depend on
    filesystem or traversal order.
    """
    seen: set[str] = set()
    queue = [Path(r) for r in roots]
    while queue:
        current = _resource(queue.pop())        # (#1479)
        if not current.exists():
            continue
        try:
            text = current.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for ref in _PLAYBOOK_REF.findall(text):
            if ref not in seen:
                seen.add(ref)
                queue.append(Path(ref))
    return tuple(Path(p) for p in sorted(seen))


# A `repo.resource_root` the record declares but this process cannot read
# back (`~` with no usable home directory, a malformed value): the reader
# restricts the worktree remap for it instead of reading the declaration as
# absent, which would allow it (issue 7055).
_UNEXPANDABLE_ROOT = Path("<unexpandable repo.resource_root>")


def _account_home() -> Path | None:
    """The password database's home directory for this process's user, or
    None where there is no such entry (or no password database)."""
    try:
        import pwd
        return Path(pwd.getpwuid(os.getuid()).pw_dir)
    except (ImportError, AttributeError, KeyError, OSError):
        return None


def _usable_home() -> Path | None:
    """The home directory a record's `~` stands for, resolved, or None where
    none can be used to spell a path (issue 7011): the account's home in the
    password database, else `HOME` (issue 7056). The account's comes first
    because it is what carries the account name: a recorder whose `HOME` is
    an isolated directory would otherwise write the account's absolute home
    path, and a reader would expand `~` against a different directory than
    the writer did. A candidate is unusable when it is undeterminable, not
    absolute (an empty or relative `HOME`), or the filesystem root, under
    which every path would be "home-relative"."""
    for candidate in (_account_home, Path.home):
        try:
            home = candidate()
            if home is None or not home.is_absolute():
                continue
            home = home.resolve()
        except (RuntimeError, KeyError, OSError):
            continue
        if home != Path(home.anchor):
            return home
    return None


def home_relative(path: str | Path) -> str:
    """`path` as a record spells it (issue 7011): `~` or `~/…` when it is
    the home directory or inside it, compared after resolving both, so
    neither a symbolic link nor a second spelling hides it. An absolute
    path outside the home directory is returned as given, except that one
    spelled inside it but resolving outside it is returned resolved, so the
    home path does not leak through the spelling (issue 7060). A relative
    path is returned as given and never resolved against the working
    directory (issue 7061). `repo.resource_root` (#1550) used to carry the
    launch checkout's absolute path, the account name with it, into every
    record. Records made before keep that path; `expand_home_relative`
    reads both forms."""
    given = Path(path)
    home = _usable_home()
    if home is None or not given.is_absolute():
        return str(path)
    try:
        resolved = given.resolve()
    except (OSError, RuntimeError):
        return str(path)
    try:
        rest = resolved.relative_to(home)
    except ValueError:
        return str(resolved) if given.is_relative_to(home) else str(path)
    return "~/" + rest.as_posix() if rest.parts else "~"


def expand_home_relative(value: Any) -> Path | None:
    """A recorded root read back as a path, or None where it names none.

    `~` and `~/…` (written from issue 7011 on) expand against this
    process's home directory, resolved as `home_relative` resolved it, so a
    record reads back to the root it was written from on the account that
    wrote it — `os.path.expanduser` would keep a symbolic link in the home
    directory's spelling, which the lexical comparison in
    `_allow_preprocessed_remap` would then miss. An absolute path (every
    record made before) reads as written. `~user`, which the recorder never
    writes, and any relative value name no root; nor does a `~/…` whose
    remainder is absolute (`~//etc`) or steps up with `..` (issue 7062).
    The home directory is `_usable_home`'s, the account's before `HOME`."""
    if not isinstance(value, str) or not value.strip():
        return None
    if value == "~" or value.startswith("~/"):
        rest = value[2:]
        if rest.startswith("/") or ".." in Path(rest).parts:
            return None
        home = _usable_home()
        return None if home is None else home / rest
    p = Path(value)
    return p if p.is_absolute() else None



def is_home_relative(value: Any) -> bool:
    """Whether a recorded path is spelled home-relative (`~` or `~/…`), the
    form `home_relative` writes (issues 7011 and 7057). `~user` is not: the
    recorder never writes it, and no reader expands it."""
    text = str(value) if isinstance(value, (str, Path)) else None
    return text is not None and (text == "~" or text.startswith("~/"))


def recorded_input_path(value: str | Path) -> Path | None:
    """A recorded input-file or prompt path (`inputs.bundle_path`,
    `inputs.chunks.path`, `inputs.source_manifest.path`,
    `prompts.files[].path`) as this process reads it (issue 7057).

    From issue 7057 on a record writes those paths home-relative when they
    are under the account's home directory, as it writes
    `repo.resource_root`. `~` and `~/…` expand as `expand_home_relative`
    expands them, against this process's home, so a record made on one
    account reads back on another account, or in CI, to the same place
    under that account's home. A spelling this process cannot expand (no
    usable home directory, `~//…`, a `..` step) returns None: the caller
    treats the input as unknowable, never as a path to anchor or remap.
    Every other value, the absolute and relative paths every earlier record
    carries, is returned as `Path(value)`, exactly as the readers read it
    before. The one shared reader; callers do not expand `~` themselves."""
    if is_home_relative(value):
        return expand_home_relative(str(value))
    return Path(value)


def same_recorded_input(recorded: Any, selected: Any) -> bool:
    """Whether a recorded input path names the selected one, by spelling alone
    and on any host (issues 7057 and 7124): equal values, or a record's
    `~/rest` and an absolute, lexically clean selected path, anchored at a
    single `/`, that ends in `/rest` below a non-root prefix (a leading `//`
    names the root on macOS and Linux, so `//rest` is refused like `/rest`;
    issue 7140). No home directory is consulted: the account that reads a
    record need not be the one that wrote it. Identity is therefore the same
    trailing path components below any non-root prefix, not the same file,
    with the bytes bound by the hash checks beside each comparison in its
    caller (issue 7144). Nothing is resolved or read, so a pure reader can
    ask it about a captured path. An absolute or relative recorded value
    compares exactly, as before; `~` alone, `~user` and a malformed
    remainder (`~//…`, a `.` or `..` step) match only an equal value."""
    if recorded == selected:
        return True
    if not (isinstance(recorded, str) and isinstance(selected, str) and recorded.startswith("~/")):
        return False
    rest = recorded[2:]
    steps = rest.split("/")
    if not rest or rest.startswith("/") or Path(rest).as_posix() != rest or "." in steps or ".." in steps:
        return False
    given = Path(selected)
    if (not given.is_absolute() or given.anchor != "/" or given.as_posix() != selected
            or ".." in given.parts):
        return False
    return selected.endswith("/" + rest) and len(selected) > len(rest) + 1


#: Why a reader names no file for a recorded `~/…` input (issues 7123, 7128):
#: `recorded_input_path` returned None for it.
UNEXPANDABLE_HOME_INPUT = "cannot be expanded here (no usable home directory, or a malformed spelling)"


def home_relative_input(path: str | Path) -> str:
    """An input-file or prompt path as a record spells it (issue 7057):
    `~/…` when it is spelled inside the home directory, the remainder kept
    as written. Unlike `home_relative`, which spells `repo.resource_root`,
    nothing is resolved: the recorded spelling of a registered input is part
    of its identity (D76), and a pure reader must not touch the file. So
    `recorded_input_path` expands the value back to exactly the string the
    recorder was given. Returned as given, today's value: a relative path, a
    path with no usable home directory, one not spelled under the home
    directory (a symbolic-link spelling included), one whose remainder steps
    up with `..` (no reader expands that), and one pathlib would respell."""
    text = str(path)
    given = Path(text)
    home = _usable_home()
    if home is None or not given.is_absolute() or given.as_posix() != text:
        return text
    try:
        rest = given.relative_to(home)
    except ValueError:
        return text
    if ".." in rest.parts:
        return text
    return "~/" + rest.as_posix() if rest.parts else "~"
