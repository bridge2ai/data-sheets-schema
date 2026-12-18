"""Track and compare parallel D4D generation runs.

Naming convention
-----------------
``data/d4d_concatenated/{METHOD}/{DATE}_{MODEL}_r{N}/{PROJECT}_d4d[_core].yaml``

- **METHOD** encodes the arm (``claudecode_agent`` = baseline — both
  runtimes through generic_v7; ``claudecode_api`` = the API runtime's
  baseline from generic_v8 (#690); ``claudecode_agent_crate`` = de novo,
  ``claudecode_agent_healthsheet`` = healthsheet-only, plus their ``_core``
  counterparts).
- **{DATE}_{MODEL}** identifies the configuration.
- **r{N}** is the replicate index.

The label is therefore *identical across arms of the same round*: hold the label
constant and vary METHOD to compare arms; hold METHOD constant and vary ``r{N}``
to compare replicates.

Why "replicate" and not "seed"
------------------------------
These runs expose no seed. Temperature 0.0 does not make an agentic run
deterministic — tool-call ordering, retrieval order and context assembly all
vary between runs. ``r{N}`` therefore labels an independent sample from an
uncontrolled process. Calling it a seed would imply a reproducibility guarantee
that does not exist here.

Deterministic arms (``rocrate_mapped``, ``rocrate_static_map``) are excluded
from the replicate convention on purpose: re-running them over unchanged inputs
is idempotent, so a replicate index would imply sampling that does not happen.
"""

from __future__ import annotations

from data_sheets_schema.schema_cache import load_yaml as _cached_yaml  # one parse per file per process (#1203)
import re
from dataclasses import dataclass, field
import shutil
from pathlib import Path

import yaml

CONCAT_DIR = Path("data/d4d_concatenated")
# Replicate marker is `_rep{N}` — deliberately NOT `_r{N}`.
#
# Historical runs use `-r{N}` to mean a *revision* (a changed pipeline), e.g.
# 2026-07-23_gpt-5.5-high-fast-r2 switched from Claude Code to Codex CLI. An
# earlier version of this module used `_r{N}` for *replicate*, leaving the two
# opposite meanings separated by a single character. `_rep{N}` cannot be
# confused with `-r{N}` at a glance or under a typo.
REPLICATE_RE = re.compile(r"^(?P<config>.+?)_rep(?P<replicate>\d+)$")
LEGACY_REVISION_RE = re.compile(r"^(?P<config>.+?)-r(?P<revision>\d+)$")

ARM_BY_METHOD = {
    "claudecode_agent": "baseline",
    "claudecode_agent_core": "baseline",
    # The API runtime's baseline directory from generic_v8 on (#690, v8 plan
    # D6). Up to v7 the API and agentic runtimes shared `claudecode_agent`
    # and were told apart only by the label and `model.agent_runtime`.
    "claudecode_api": "baseline",
    "claudecode_api_core": "baseline",
    # The third runtime path (#2202): Claude Code on the maintainer's
    # subscription, direct to Anthropic. Same baseline inputs; the arm
    # differs in transport, which its distinct runtime string reports.
    "claudecode_direct": "baseline",
    "claudecode_direct_core": "baseline",
    # A release series (#6324): headless Claude Code on the maintainer's
    # subscription with no native controller and no registration. Same
    # baseline inputs. It shares the direct arm's transport and the agentic
    # arm's playbook, and is neither: its own directory and runtime string
    # keep its records, and its canonical marks, out of both arms'.
    "claudecode_release": "baseline",
    "claudecode_release_core": "baseline",
    "claudecode_agent_crate": "de_novo",
    "claudecode_agent_crate_core": "de_novo",
    "claudecode_agent_healthsheet": "healthsheet_only",
    "claudecode_agent_healthsheet_core": "healthsheet_only",
    "claudecode_agent_crate_only": "crate_only",
    "claudecode_agent_crate_only_core": "crate_only",
    "rocrate_mapped": "deterministic_upstream",
    "rocrate_static_map": "deterministic_ours",
}
DETERMINISTIC = {"rocrate_mapped", "rocrate_static_map"}
#: Method-directory prefixes that hold model-generated agent-family runs.
AGENT_FAMILY = ("claudecode_agent", "claudecode_api", "claudecode_direct", "claudecode_release")

#: `model.agent_runtime` as the records write it, folded to a runtime key.
#: The direct arm writes a distinct runtime string on purpose (#2202): a
#: subscription record reading plain "Claude Code" would be scoped with the
#: CBORG-proxied agentic canonicals and could supersede them.
#: A release series writes a fourth (#6324): the 2026-11-22 series ran on the
#: subscription with no proxy, was recorded as plain "Claude Code", and its
#: canonical marks superseded the agentic arm's, which is the hazard above.
RUNTIME_KEYS = {"claude code": "agentic", "claude api (direct)": "api",
                "claude code (direct)": "direct", "claude code (release)": "release"}
#: Every runtime key, in the order the reports list them: what `--runtime`
#: admits and what `canonical_sets` enumerates (#2211, #2210).
RUNTIME_CHOICES = ("api", "agentic", "direct", "release")
#: The spelling each key is recorded under. `RunSpec.is_agentic`,
#: `AGENTIC_RUNTIMES` and the rendered text compare exact strings.
CANONICAL_RUNTIMES = {"agentic": "Claude Code", "api": "Claude API (direct)",
                      "direct": "Claude Code (direct)", "release": "Claude Code (release)"}
#: The keys whose executing program is the Claude Code binary, whatever
#: transport reaches the model (#2202): the agentic arm through the local
#: proxy to CBORG, the direct arm on the maintainer's subscription. Both read
#: the playbooks, neither writes a reasoning log of its own, and a header
#: temperature or effort on either is the generating agent's assertion.
#: A release series is the same binary on the subscription with no
#: controller (#6324), and the same holds for it.
CLAUDE_CODE_KEYS = ("agentic", "direct", "release")


def is_claude_code_runtime(runtime: str | None) -> bool:
    """Is this runtime string one of the Claude Code arms (#2212, #2213)?"""
    if not isinstance(runtime, str):
        return False
    return RUNTIME_KEYS.get(runtime.strip().lower()) in CLAUDE_CODE_KEYS


def canonical_runtime(runtime: str | None) -> str | None:
    """A `--runtime` in the spelling the records use (#5089 F2, #5091 R1).

    `RUNTIME_KEYS` folds case and whitespace, but the rendered text keys on
    exact membership, so `'claude code'` once rendered API text with agentic
    paths. The render and the recorder both pass their `--runtime` through
    here, so a pair given the same spelling builds the same spec. A runtime
    with no key (`Codex CLI`, a double space) is returned as given."""
    if not isinstance(runtime, str):
        return runtime
    return CANONICAL_RUNTIMES.get(RUNTIME_KEYS.get(runtime.strip().lower()), runtime)


def runtime_of(record: dict) -> str | None:
    """`api`, `agentic`, `direct`, `release`, or None when the record does not say (#690, #6324)."""
    model = record.get("model") if isinstance(record, dict) else None
    value = (model or {}).get("agent_runtime") if isinstance(model, dict) else None
    if not isinstance(value, str):
        return None
    return RUNTIME_KEYS.get(value.strip().lower())


@dataclass
class Run:
    method: str
    label: str
    arm: str
    config: str | None
    replicate: int | None
    projects: list[str] = field(default_factory=list)
    is_core: bool = False
    deterministic: bool = False
    legacy_revision: int | None = None
    corpus_dir: Path | None = field(default=None, repr=False)

    @property
    def path(self) -> Path:
        return (self.corpus_dir or _corpus_dir(CONCAT_DIR)) / self.method / self.label


_DEFAULT_CONCAT = CONCAT_DIR


def _corpus_dir(path: Path) -> Path:
    from data_sheets_schema.corpus import anchored
    return anchored(path) if path == CONCAT_DIR else path


def method_for_label(label: str, project: str | None = None,
                     concat_dir: Path | None = None) -> str:
    """Which agent-family method directory holds `label` (#934).

    Through generic_v7 both runtimes wrote under ``claudecode_agent``; from
    v8 the API baseline writes under ``claudecode_api`` (#690). Every
    downstream command used to default to the first, which is silently the
    wrong directory for a v8 run. `label` is an exact label or a prefix: an
    exact directory anywhere in the family wins over prefix matches, so
    ``x_rep1`` under one family is not confused with ``x_rep10`` under the
    other (#970). `project` prefers the directory holding that project's
    provenance record, falling back to the directory that exists when no
    record has been written yet — the receipt check runs before the record
    (#730). Exactly one match is an answer; none or two is a LookupError
    that names them, so a caller passes ``--method`` rather than guesses.
    """
    if concat_dir is None:
        # The corpus root in effect: this module's and `provenance`'s are the
        # same path unless a caller (a test, a tool) redirected one of them,
        # in which case the redirected one is the corpus meant.
        from data_sheets_schema import provenance as _pv
        roots = [r for r in (globals()["CONCAT_DIR"], _pv.CONCAT_DIR) if r != _DEFAULT_CONCAT] or [_DEFAULT_CONCAT]
    else:
        roots = [concat_dir]
    roots = [_corpus_dir(path) for path in roots]
    exact: dict[str, list[Path]] = {}
    prefix: dict[str, list[Path]] = {}
    for root in roots:
        for method in AGENT_FAMILY:
            core = root / f"{method}_core"
            if not core.is_dir():
                continue
            if (core / label).is_dir():
                exact.setdefault(method, []).append(core / label)
            else:
                dirs = [d for d in sorted(core.glob(f"{label}*")) if d.is_dir()]
                if dirs:
                    prefix.setdefault(method, []).extend(dirs)
    concat_dir = roots[0]
    candidates = exact or prefix
    if project is not None:
        with_record = {m: [d for d in ds if (d / f"{project}_provenance.yaml").exists()]
                       for m, ds in candidates.items()}
        with_record = {m: ds for m, ds in with_record.items() if ds}
        if with_record:
            candidates = with_record
    hits = sorted(candidates)
    if len(hits) == 1:
        # The same label under a crate/healthsheet arm too (the 2026-07-31
        # series is under four): a default that quietly picked the baseline
        # could point a write-capable command at the wrong arm (#973).
        others = sorted(d.parent.name[:-5] for d in concat_dir.glob(f"*_core/{label}")
                        if d.is_dir() and d.parent.name[:-5] not in AGENT_FAMILY)
        if others:
            raise LookupError(f"label {label!r} also exists under {', '.join(others)}; pass --method")
        return hits[0]
    if not hits:
        raise LookupError(f"no run labelled {label!r}"
                          + (f" for {project}" if project else "")
                          + f" under {' or '.join(m + '_core' for m in AGENT_FAMILY)}")
    raise LookupError(f"label {label!r} exists under both {' and '.join(hits)}; pass --method")


def discover(concat_dir: Path = CONCAT_DIR) -> list[Run]:
    """Find every run directory on disk."""
    concat_dir = _corpus_dir(concat_dir)
    runs: list[Run] = []
    for method_dir in sorted(p for p in concat_dir.iterdir() if p.is_dir()):
        method = method_dir.name
        for label_dir in sorted(p for p in method_dir.iterdir() if p.is_dir()):
            records = sorted(label_dir.glob("*_d4d*.yaml"))
            if not records:
                continue
            m = REPLICATE_RE.match(label_dir.name)
            legacy = LEGACY_REVISION_RE.match(label_dir.name)
            implicit_first = (m is None and legacy is None
                              and method not in DETERMINISTIC)
            projects = []
            for r in records:
                name = r.stem
                for suffix in ("_d4d_core", "_d4d"):
                    if name.endswith(suffix):
                        projects.append(name[: -len(suffix)])
                        break
            runs.append(Run(
                method=method,
                corpus_dir=concat_dir,
                label=label_dir.name,
                arm=ARM_BY_METHOD.get(method, "unknown"),
                config=m.group("config") if m else (
                    label_dir.name if implicit_first else None),
                replicate=int(m.group("replicate")) if m else (
                    1 if implicit_first else None),
                legacy_revision=int(legacy.group("revision")) if legacy else None,
                projects=sorted(set(projects)),
                is_core=method.endswith("_core"),
                deterministic=method in DETERMINISTIC,
            ))
    return runs


# Header fields that define the *procedure*. Two runs are replicates only if
# these agree; if they differ, the runs used different pipelines and their
# difference measures the pipeline change, not sampling variance.
PROCEDURE_FIELDS = ("Generation Method", "Agent runtime", "Provider", "Model",
                    "Reasoning effort", "Mode")

# Values that carry no procedural information. Agents invent wording for any
# header field the prompt does not pin down — "Reasoning effort" came back as
# "default" from one run and "not applicable" from another on an identical
# configuration. Treating those as a procedure change is a false positive.
# A field with a real value (e.g. "high") still discriminates.
PLACEHOLDER_VALUES = {"", "-", "n/a", "na", "none", "null", "default",
                      "not applicable", "unspecified", "not specified"}


def procedure_fingerprint(path: Path) -> dict[str, str]:
    """Extract the procedure-defining header fields from a generated record."""
    out: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.startswith("#"):
            break
        body = line.lstrip("#").strip()
        key, _, value = body.partition(":")
        if key.strip() in PROCEDURE_FIELDS:
            v = value.strip()
            if v.lower() not in PLACEHOLDER_VALUES:
                out[key.strip()] = v
    return out


def slots(path: Path) -> set[str]:
    return set(_cached_yaml(path) or {})


def record_path(method: str, label: str, project: str,
                concat_dir: Path = CONCAT_DIR) -> Path | None:
    concat_dir = _corpus_dir(concat_dir)
    core = method.endswith("_core")
    name = f"{project}_d4d_core.yaml" if core else f"{project}_d4d.yaml"
    p = concat_dir / method / label / name
    return p if p.exists() else None


def is_complete(method: str, label: str, project: str,
                concat_dir: Path = CONCAT_DIR) -> bool:
    """A run is complete only when full, core and report all exist.

    Phases 3-4 back-port corrections into the full record, so a full record
    that exists is not necessarily a finished one. Comparing mid-flight output
    silently measures an unfinished run.
    """
    concat_dir = _corpus_dir(concat_dir)
    base = method[:-5] if method.endswith("_core") else method
    full = concat_dir / base / label / f"{project}_d4d.yaml"
    core = concat_dir / f"{base}_core" / label / f"{project}_d4d_core.yaml"
    report = concat_dir / f"{base}_core" / label / f"{project}_reconciliation.md"
    return full.exists() and core.exists() and report.exists()


VALID, INVALID, UNVERIFIED, STALE = "valid", "invalid", "unverified", "stale"


def term_state(method: str, label: str, project: str, concat_dir: Path = CONCAT_DIR) -> str | None:
    """What a run's recorded term result says about its files; None for a run that did not select the check.

    One of 'pass', 'fail', 'stale' and 'unverified'. For a reader that judges the structure
    itself: a run that selected the check is judged on both.
    """
    from data_sheets_schema.provenance import record_path_for
    from data_sheets_schema.term_conformance import record_state, selects_check
    rec = record_path_for(project, method, label, concat_dir)
    try:
        data = _cached_yaml(rec) if rec.exists() else None
    except Exception:                                        # noqa: BLE001
        return None
    if not selects_check(data):
        return None
    verdict = data.get("validation")
    return record_state(data, verdict.get("artifacts") if isinstance(verdict, dict) else None, rec)


def validation_status(method: str, label: str, project: str,
                      concat_dir: Path = CONCAT_DIR) -> str:
    """Whether a run's records are known to validate against the schema.

    Three states, deliberately — `is_complete()` only checks that three files
    exist, so a record that fails LinkML validation is "complete" and gets
    analysed. But validating on demand is not an option either: the corpus holds
    100+ records and each validation costs seconds, so calling the validator
    from an analysis hot path would make `compare()` unusable.

    So the answer is read from the run's own provenance record, which
    `api_runner.execute()` now writes. A run whose record predates that, or was
    produced by the agent path, reports UNVERIFIED — not VALID. Treating absence
    of evidence as validity is how an invalid record enters an analysis, which
    is exactly what this exists to prevent. Populate it with `d4d runs validate`.
    """
    from data_sheets_schema.provenance import record_path_for
    rec = record_path_for(project, method, label, concat_dir)
    if not rec.exists():
        return UNVERIFIED
    try:
        data = _cached_yaml(rec) or {}
    except Exception:                                        # noqa: BLE001
        return UNVERIFIED
    # A record that parses but is not a mapping is as unusable as one that does
    # not parse, and treating it as usable crashed here with a bare
    # AttributeError from `.get` (#311).
    if not isinstance(data, dict):
        return UNVERIFIED
    v = data.get("validation")
    if not isinstance(v, dict) or "passed" not in v:
        return UNVERIFIED

    # A verdict is about specific bytes. Re-hash the artifacts it was reached
    # on: if a record was edited since, the recorded `passed` is a claim about
    # a file that no longer exists in that form. STALE rather than UNVERIFIED
    # because the diagnosis differs — "validated, then changed" is a different
    # problem from "never checked" — and both mean do not rely on it.
    from data_sheets_schema.provenance import verify_entry
    artifacts = v.get("artifacts")
    if isinstance(artifacts, dict) and artifacts:
        for entry in artifacts.values():
            if not isinstance(entry, dict):
                continue
            # Verified with whichever algorithm the record carries. Records
            # predating the sha256 unification hold md5, and refusing to read it
            # would turn every historical verdict unverifiable — the opposite of
            # what binding them to a hash was for.
            ok = verify_entry(entry, record=rec)
            if ok is False:
                return STALE
            if ok is None and entry.get("path") and (entry.get("sha256") or entry.get("md5")):
                return UNVERIFIED

    # And a verdict is about a schema. Pinning only the artifacts let one
    # survive a schema change that would have failed it: the record was
    # unchanged, so it reported VALID for a check that no longer existed
    # (#426). Verdicts written before the pin carry no schema block and are
    # left alone — absent is not stale, and failing them would discard every
    # verdict in the corpus to enforce a rule that postdates them.
    from data_sheets_schema.provenance import CORE_SCHEMA, FULL_SCHEMA, _sha256
    pinned = v.get("schema")
    if isinstance(pinned, dict):
        for key, path in (("full_sha256", FULL_SCHEMA),
                          ("core_sha256", CORE_SCHEMA)):
            recorded = pinned.get(key)
            if recorded and _sha256(path) != recorded:
                return STALE

    if not v["passed"]:
        return INVALID
    # A run that selected the term check is not valid without it: a passing
    # structural verdict says nothing about the terms, and the commands that
    # rewrite a verdict re-run only the structure (review of PR 6519).
    from data_sheets_schema.term_conformance import record_state, selects_check
    if selects_check(data):
        state = record_state(data, artifacts, rec)
        return {"pass": VALID, "fail": INVALID, "stale": STALE}.get(state, UNVERIFIED)
    return VALID


def generation_digest(method: str, label: str, project: str,
                      concat_dir: Path = CONCAT_DIR) -> str | None:
    """The schema digest this run was *generated* against, or None.

    Distinct from `validation.schema`, which pins the schema a verdict was
    *reached* against. The two legitimately differ: validation is a later act,
    so a record generated before a schema change and validated after it names
    one digest here and the current schema there. That is not a discrepancy —
    it is the only way to state both facts.
    """
    from data_sheets_schema.provenance import record_path_for
    path = record_path_for(project, method, label, concat_dir)
    if not path.exists():
        return None
    data = _cached_yaml(path) or {}
    return ((data.get("schema") or {}).get("digest_md5")) or None


def schema_straddle(rows: list[dict], concat_dir: Path = CONCAT_DIR
                    ) -> dict[str, dict[str, list[str]]]:
    """Replicate series whose members were generated against different schemas.

    A cross-record property, which is why nothing caught it (#517): every
    record of the 2026-08-11 v1 arm is individually sound and `check --strict`
    exits 0 on all fifteen, because each correctly names the schema it saw.
    The defect only exists between records — rep1 predates #503 and cannot
    populate a class that did not exist yet, so a slot-count difference that
    reads as replicate variance is partly a schema change.

    Reported, never fatal. A straddled series is usable if it is known to be
    straddled and misleading if it is not, and that distinction is what a
    warning preserves and a gate would collapse.

    Returns ``{series: {digest: [labels]}}`` for series with more than one
    digest. Records carrying no digest are ignored rather than counted as a
    distinct value: absent is not a different schema, it is no claim.
    """
    import collections
    seen: dict[str, dict[str, set]] = collections.defaultdict(
        lambda: collections.defaultdict(set))
    for r in rows:
        digest = generation_digest(r["method"], r["label"], r["project"],
                                   concat_dir)
        if not digest:
            continue
        m = REPLICATE_RE.match(r["label"])
        if not m:
            continue
        seen[f"{r['method']}/{m.group('config')}"][digest].add(r["label"])
    return {series: {d: sorted(labels) for d, labels in by_digest.items()}
            for series, by_digest in seen.items() if len(by_digest) > 1}


VERDICT_PINNED, VERDICT_UNPINNED, VERDICT_ABSENT = "pinned", "unpinned", "absent"


def verdict_schema_pin(method: str, label: str, project: str,
                       concat_dir: Path = CONCAT_DIR) -> str:
    """Does this run's verdict say which schema it was reached against? (#433)

    `validation_status` returns STALE when a pinned schema has moved, and
    leaves an unpinned verdict alone — absent is not stale, and failing every
    verdict written before the pin existed would discard evidence rather than
    check it.

    The cost of that correct choice is that `VALID` means two different things
    depending on when it was written, and nothing distinguishes them without
    reading the YAML. `d4d runs validate` will not close the gap on its own:
    it skips a run already VALID, which is the whole point of caching a
    verdict.

    So this reports rather than repairs. Three outcomes:

    - ``pinned``   — the verdict names the schema, and a schema change makes
      it STALE.
    - ``unpinned`` — a verdict exists and names no schema. It is not wrong; it
      is unfalsifiable by a schema change.
    - ``absent``   — no verdict at all, which is a different gap and counted
      separately so the two cannot be confused.
    """
    import yaml as _yaml

    from data_sheets_schema.provenance import record_path_for
    path = record_path_for(project, method, label, concat_dir)
    if not path.exists():
        return VERDICT_ABSENT
    try:
        data = _cached_yaml(path) or {}
    except (_yaml.YAMLError, OSError, UnicodeDecodeError):
        return VERDICT_ABSENT
    verdict = data.get("validation")
    if not isinstance(verdict, dict) or "passed" not in verdict:
        return VERDICT_ABSENT
    pinned = verdict.get("schema")
    if isinstance(pinned, dict) and any(
            pinned.get(k) for k in ("full_sha256", "core_sha256")):
        return VERDICT_PINNED
    return VERDICT_UNPINNED


#: The schema and class a deterministic-arm record is judged against: the
#: merged full schema, and the class the mappers target (`rocrate_map`).
DETERMINISTIC_SCHEMA = "src/data_sheets_schema/schema/data_sheets_schema_all.yaml"
DETERMINISTIC_CLASS = "Dataset"


def _validate_deterministic(path: Path) -> tuple[list[str] | None, str | None]:
    """(findings, failure) for one deterministic-arm record under today's schema.

    The instrument every recorded verdict uses (`api_runner._validator_lines`,
    as `recheck-validation` and `trap-inventory` call it), plus the
    duplicate-key reading the loader-based validator cannot see (#1029).
    The duplicates are read off the text first, as `api_runner.
    validate_outputs` does, so a validator that could not run still leaves
    a known duplicate on record (#1032; review #3610): the record is then
    invalid, with `failure` saying the schema itself was not checked.
    `findings` is None exactly when the validator could not run and the
    text shows no duplicate, which is not a record that passed. A record
    that cannot be read at all — permission denied, or a directory named
    like a record — is the same: not measured, never a crash, as
    `api_runner.validation_block`'s `_dupes` treats it (#1190; review
    #3616), so the section stays reported and never fatal.
    """
    from data_sheets_schema.api_runner import _validator_lines
    from data_sheets_schema.duplicate_keys import describe, duplicate_keys_in
    try:
        text_dups = duplicate_keys_in(path)
    except OSError as exc:
        return None, f"record could not be read: {exc}"
    dups = [describe(d) for d in [text_dups] if d]
    lines, failure = _validator_lines(path, DETERMINISTIC_SCHEMA, DETERMINISTIC_CLASS)
    if failure is not None:
        return (dups or None), failure
    return dups + list(lines), None


def deterministic_validity(concat_dir: Path = CONCAT_DIR, *, method: str | None = None,
                           label: str | None = None, project: str | None = None,
                           validate=None, workers: int = 4) -> list[dict]:
    """Validity of each deterministic-arm record under the current schema (#2970).

    `rocrate_mapped` and `rocrate_static_map` write no `<method>_core`
    provenance record, so `validation_status` calls them UNVERIFIED and
    neither `runs check` nor `recheck-validation --all` ever judged them:
    records failed schema 3.0.0 with nothing saying so (#2916). This judges
    each one now, against the merged schema on disk.

    Read-only. The published labels stay as published (#426/#520), so the
    answer is a stated fact about those arms, never a rewrite and never a
    gate. Each row is ``{method, label, project, path, status, findings,
    failure}``; ``status`` is VALID, INVALID, or UNVERIFIED where the
    validator could not run, or the record could not be read, and the text
    shows no duplicate key — never read as valid. An INVALID row may carry a ``failure`` too: a duplicate
    key read off the text when the validator could not run, so its
    findings are not the schema's full account (#3610).
    """
    validate = validate or _validate_deterministic
    targets = []
    for run in discover(concat_dir):
        if not run.deterministic:
            continue
        if (method and run.method != method) or (label and run.label != label):
            continue
        for proj in run.projects:
            if project and proj != project:
                continue
            path = run.path / f"{proj}_d4d.yaml"
            if path.exists():
                targets.append((run, proj, path))

    def _judge(target):
        run, proj, path = target
        findings, failure = validate(path)
        status = (UNVERIFIED if findings is None
                  else INVALID if findings else VALID)
        return {"method": run.method, "label": run.label, "project": proj,
                "path": str(path), "status": status,
                "findings": list(findings or []), "failure": failure}

    # One validator subprocess per record, about two seconds each; a small
    # pool keeps the report's cost near one record's rather than the arm's.
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        return list(pool.map(_judge, targets))


class AmbiguousCanonical(RuntimeError):
    """A project carries a canonical mark under more than one configuration."""


def _canonical_artifact_path(entry: dict | None, record: Path) -> str | None:
    """Return a usable address; an unknown relative base is unavailable."""
    from data_sheets_schema.provenance import artifact_root
    value = (entry or {}).get("path")
    if not value:
        return None
    path = Path(value)
    if path.is_absolute():
        return str(path)
    owner = artifact_root(record)
    return str(owner / path) if owner is not None else None


def canonical_runs(concat_dir: Path | None = None,
                   config: str | None = None,
                   runtime: str | None = None) -> dict[str, dict]:
    """project -> the run marked canonical for it, and where its records are.

    A canonical mark is scoped to a runtime (#690, v8 plan D6): the API
    and agentic arms each keep one canonical per project, side by side.
    `runtime` (one of `RUNTIME_CHOICES`: `api`, `agentic`, `direct`, `release`) picks
    one; without it a project marked
    under both runtimes is ambiguous and refused, naming both, exactly as a
    project marked under two configurations is.

    `d4d runs select` writes a `canonical` block and nothing read it (#306). A
    mark with no reader answers "which record *is* the CHORUS datasheet" only
    for someone who already knows to go looking in provenance, which is not an
    answer a pipeline can use — and #287's scoping needs to *enumerate* the
    canonical set before it can be evaluated.

    A project with no eligible replicate is simply absent. VOICE is the live
    case: no replicate validates (#292), so it has no canonical record and any
    count over projects is three of four, not four.
    """
    # Resolved at call time, not bound as a default. A default argument freezes
    # CONCAT_DIR at import, which makes the corpus root unpatchable and the
    # function untestable against a fixture.
    concat_dir = _corpus_dir(Path(concat_dir) if concat_dir is not None else CONCAT_DIR)
    out: dict[str, dict] = {}
    seen: dict[str, list[str]] = {}
    for prov in sorted(concat_dir.rglob("*_provenance.yaml")):
        try:
            data = _cached_yaml(prov) or {}
        except (yaml.YAMLError, OSError, UnicodeDecodeError):
            continue
        if not isinstance(data, dict) or "canonical" not in data:
            continue
        run = data.get("run") or {}
        project, label = run.get("project"), run.get("label")
        if not project or not label:
            continue
        if config and not label.startswith(config):
            continue
        outputs = data.get("outputs") or {}
        rt = runtime_of(data)
        if runtime and rt != runtime:
            continue
        seen.setdefault(project, []).append(f"{label} [{rt or 'runtime unknown'}]")
        out[project] = {
            "project": project,
            "label": label,
            "runtime": rt,
            "method": run.get("method"),
            "criterion": (data["canonical"] or {}).get("criterion"),
            "candidates": len((data["canonical"] or {}).get("selected_from") or []),
            "full": _canonical_artifact_path(outputs.get("full"), prov),
            "core": _canonical_artifact_path(outputs.get("core"), prov),
            "provenance": str(prov),
        }
    # Refuse rather than pick. `select --execute` does not clear a previous
    # mark, so re-selecting under a new config leaves a project with two — and
    # the dict build above would keep whichever label sorted last, which is a
    # property of the string rather than of anything meaningful (#308).
    ambiguous = {p: labels for p, labels in seen.items() if len(labels) > 1}
    if ambiguous:
        detail = "; ".join(f"{p}: {', '.join(sorted(labels))}"
                           for p, labels in sorted(ambiguous.items()))
        hint = ("" if runtime else " or runtime= ("
                + " / ".join(repr(k) for k in RUNTIME_CHOICES)
                + ") where the marks belong to different runtimes")
        raise AmbiguousCanonical(
            f"more than one canonical record per project ({detail}). "
            f"Pass config= to say which configuration you mean{hint}.")
    return dict(sorted(out.items()))



def canonical_sets(concat_dir: Path | None = None,
                   config: str | None = None) -> dict[str, dict[str, dict]]:
    """runtime -> project -> canonical run, for callers that want every arm's
    canonical set rather than one answer per project (#690). Keys are the
    runtime keys in `RUNTIME_CHOICES` (#2210); a mark whose record names no
    runtime is under none of them."""
    out: dict[str, dict[str, dict]] = {}
    for rt in RUNTIME_CHOICES:
        found = canonical_runs(concat_dir=concat_dir, config=config, runtime=rt)
        if found:
            out[rt] = found
    return out

def record_mode(method: str, label: str, project: str,
                concat_dir: Path = CONCAT_DIR) -> str:
    """`live`, `reconstructed`, or `none` — how a run's provenance was obtained.

    A `live` record was written *by the run*, so it observed the model, prompt
    and inputs. A `reconstructed` one was backfilled afterwards from whatever the
    headers preserved, with the rest marked `unrecoverable`. Reconstructed does
    not mean wrong; it means nobody observed it at the time.
    """
    import yaml as _yaml
    from data_sheets_schema.provenance import record_path_for
    p = record_path_for(project, method, label, concat_dir)
    if not p.exists():
        return "none"
    data = _cached_yaml(p) or {}
    return str(data.get("record_mode") or "none")


# What a record must pin for its run to be re-identifiable. Deliberately not
# "everything a live record captures": hardware and software versions do not
# determine a D4D generation, and 56 of 59 reconstructed records name `system`
# as their only gap. Gating on completeness would reject them for missing a
# field that changes nothing.
# Either hash satisfies these: a record written before the sha256 unification
# pins its inputs just as firmly as one written after.
ATTESTING_FIELDS = (("inputs.bundle_sha256", "inputs.bundle_md5"),
                    ("schema.full_sha256", "schema.full_md5"),
                    ("model.model",))

# Recognised `hash_basis` values, matched exactly. A substring test cannot be
# used here: `"verified" in "unverified"` is True, and so is `"verified" in
# "not verified against the run"` — the two phrasings most likely to describe an
# *unverified* hash would both promote the record. `UNVERIFIED` is already part
# of this module's vocabulary, so that is a phrasing waiting to be written.
VERIFIED_HASH_BASES = frozenset({
    "verified identical to the bytes consumed",
})

LIVE, ATTESTED, PARTIAL, NO_RECORD = "live", "attested", "partial", "none"
# A derived record is not a generation, so it cannot be graded as one. It has no
# model, no prompt and no input bundle *by design* — they are marked
# `not_applicable` — and grading it against ATTESTING_FIELDS reports a correctly
# formed derived record as a defective generation. What makes it placeable is
# different: its sources pinned by md5, the rule that combined them, and its own
# output hashed.
DERIVED = "derived"
DERIVED_FIELDS = ("sources", "derivation")


# From this date a run is required to write its own provenance. Dated rather
# than applied to the whole corpus on purpose: 59 existing records were
# reconstructed after the fact, and 33 of those are fully attested — the
# 2026-07-27 tuned arm pins its bundle, schema, model and outputs, and lacks only
# the hardware. Failing them retroactively would discard placeable evidence to
# enforce a rule that did not exist when they ran. The requirement is about
# stopping the ratio worsening, so it applies going forward.
LIVE_REQUIRED_FROM = "2026-07-30"

# A label dated before the project existed is not a date, it is a malformed
# label. Without a floor, `0001-01-01_x` or a mistyped `2016-07-30` exempts a run
# from the requirement — an exemption anyone can take by writing one. The
# unparseable case was already handled; this closes the parseable-nonsense case.
EARLIEST_PLAUSIBLE_RUN = "2024-01-01"


#: From this date an agentic run must record the instruction it was sent, not
#: only the file it was built from. Dated rather than corpus-wide, for the same
#: reason `LIVE_REQUIRED_FROM` is: 158 records predate the field, and failing
#: them retroactively would discard placeable evidence to enforce a rule that
#: postdates them (#419).
#:
#: Today rather than tomorrow. A cutoff set a day ahead leaves a window in
#: which a run escapes the rule for no reason, and there was nothing to
#: protect: no run is labelled 2026-08-10 or later, and none is in flight, so
#: taking effect immediately fails nothing that exists.
REQUEST_REQUIRED_FROM = "2026-08-10"


def requires_request(label: str, method: str) -> bool:
    """Whether this run must record the instruction it was sent.

    Agentic methods only. `d4d api run` builds its instruction with
    `resolve_prompt` and records it in the same process, so it cannot omit one;
    the agentic path can, because the launcher is a person or another agent and
    `--prompt-text` is a flag they may simply not pass. That asymmetry is the
    whole reason this requirement exists on one path and not the other.

    Same date-prefix rule as `requires_live`, including that an unparseable
    label counts as subject: a run that cannot say when it happened is a new
    run for this purpose.
    """
    # Every agent-family layout starts with one of these prefixes — `_crate`,
    # `_crate_only`, `_healthsheet` and the `_core` companions are variants
    # of the first; `claudecode_api` is the API runtime's directory (#690).
    if not method.startswith(AGENT_FAMILY):
        return False
    m = re.match(r"(\d{4}-\d{2}-\d{2})", label or "")
    if not m:
        return True
    dated = m.group(1)
    if dated < EARLIEST_PLAUSIBLE_RUN:
        return True
    return dated >= REQUEST_REQUIRED_FROM


def requires_live(label: str) -> bool:
    """Whether this run is subject to the live-provenance requirement.

    Read from the label's date prefix, which every run label carries by
    convention (`{YYYY-MM-DD}_{provider-model-settings}`). A label with no
    parseable date is treated as subject to the rule: a run that cannot say when
    it happened is a new run for this purpose, and the alternative — exempting
    anything unparseable — is an exemption anyone could take by accident.
    """
    m = re.match(r"(\d{4}-\d{2}-\d{2})", label or "")
    if not m:
        return True
    dated = m.group(1)
    if dated < EARLIEST_PLAUSIBLE_RUN:
        return True          # malformed, not old
    return dated >= LIVE_REQUIRED_FROM


def check_provenance(method: str, label: str, project: str,
                     concat_dir: Path = CONCAT_DIR,
                     record: Path | None = None) -> dict:
    """Whether a run satisfies the live-provenance requirement.

    Separate from `is_complete()` deliberately. Folding this into completeness
    would reclassify every pre-cutoff run in one step and change every
    downstream count as a side effect of adding a rule.
    """
    # A caller that just wrote the record passes its path. Re-deriving it has
    # now been wrong twice — once for the assistant's flat layout, once outside
    # the repository root — and the writer always knows where it wrote.
    if record is not None:
        # Unparseable is "no usable record", not an exception. This is called at
        # the end of `execute()`, after all six phases are billed, so a record
        # truncated by a full disk or an interrupted write used to turn a
        # completed run into a traceback — when the gate's whole job is to turn
        # "cannot be attested" into a clean failure carrying a reason.
        data = {}
        unreadable = None
        if record.exists():
            try:
                data = _cached_yaml(record) or {}
            except (yaml.YAMLError, OSError, UnicodeDecodeError) as exc:
                unreadable = f"{type(exc).__name__}: {str(exc).splitlines()[0][:90]}"
            if not isinstance(data, dict):
                unreadable = unreadable or (
                    f"expected a mapping, found {type(data).__name__}")
                data = {}
        if unreadable:
            return {"method": method, "label": label, "project": project,
                    "record_mode": "none", "attestation": NO_RECORD,
                    "drifted": [], "unverifiable": ["(unreadable record)"],
                    "required": requires_live(label), "ok": False,
                    "reason": (f"provenance record at {record} could not be read "
                               f"({unreadable}). A run whose record cannot be "
                               "parsed cannot state the conditions it ran under.")}
        # Knowing where the record is does not establish that it is *this*
        # run's record. Without this check a valid live record for some other
        # run satisfies the gate, and the artifact hashes verify — against that
        # other run's files. The result is a false attribution that every
        # downstream count inherits.
        identity = data.get("run") or {}
        wanted = {"method": method, "label": label, "project": project}
        mismatch = {k: (identity.get(k), v) for k, v in wanted.items()
                    if identity.get(k) != v}
        if data and mismatch:
            # `unverifiable` answers "which artifacts could not be checked", so
            # run-identity field names do not belong in it — anything counting
            # unverifiable artifacts would silently include them. The mismatch
            # gets its own key, and the reason states it in full.
            return {**wanted, "record_mode": str(data.get("record_mode") or "none"),
                    "attestation": NO_RECORD, "drifted": [],
                    "unverifiable": [], "identity_mismatch": sorted(mismatch),
                    "required": requires_live(label),
                    "ok": False,
                    "reason": (
                        "provenance record does not identify which run it "
                        "describes (no `run` block), so it cannot be attributed "
                        "to this one." if not identity else
                        "provenance record describes a different run: "
                        + "; ".join(f"{k} is {got!r}, expected {exp!r}"
                                    for k, (got, exp) in sorted(mismatch.items())))}
        mode = str(data.get("record_mode") or "none")
        level = LIVE if mode == "live" else NO_RECORD if not data else PARTIAL
        artifacts = ((data.get("validation") or {}).get("artifacts") or {})
    else:
        mode = record_mode(method, label, project, concat_dir)
        level = attestation(method, label, project, concat_dir)
        artifacts = (((_prov(method, label, project, concat_dir) or {})
                      .get("validation") or {}).get("artifacts") or {})
    required = requires_live(label)

    # Re-verify, do not merely note the presence of a hash. The agent path
    # records provenance as a step separate from writing the artifacts, so a
    # hash can describe a state the file passed through — one reconciliation
    # report was pinned before its closing rows were appended. The API path
    # cannot do this, because it writes provenance in-process after all phases.
    # Checking at the end of a run gives the agent path the same property.
    from data_sheets_schema.provenance import record_path_for
    owner_record = record if record is not None else record_path_for(project, method, label, concat_dir)
    drifted = [k for k, e in artifacts.items()
               if isinstance(e, dict) and _verify(e, record=owner_record) is False]
    # Three outcomes, not two. `verify_entry` returns None when a file is absent
    # — unknowable is not mismatched, and conflating them would report a moved
    # file as tampering. But treating unknowable as *fine* inverts the gate: it
    # gave its strongest assurance exactly where there was least to go on, so a
    # run with no validation block, or whose artifacts were deleted, passed.
    unverifiable = [k for k, e in artifacts.items()
                    if isinstance(e, dict) and _verify(e, record=owner_record) is None]
    # No exemption for a caller-supplied path. The reasoning for one was that a
    # record written moments ago has no validation block yet — but `execute()`
    # writes its validation block before it calls this, so the exemption bought
    # nothing and cost the gate its point: a file containing the single line
    # `record_mode: live` passed, which is the absence-of-evidence pass the
    # `unverifiable` branch exists to stop.
    if not artifacts:
        unverifiable = ["(no validation block)"]

    ok = (((not required) or mode == "live")
          and not drifted and not unverifiable)
    # Ordered by how fundamental the condition is, because the remedies differ.
    # A record that does not exist is not the same as one with nothing to
    # verify: the first needs a record written, the second needs it validated.
    if mode == "none":
        reason = ("no provenance record. The run cannot state the conditions it "
                  "ran under, and nobody can reconstruct them later with "
                  "certainty.")
    elif unverifiable and not drifted:
        reason = (f"nothing to verify: {', '.join(unverifiable)}. A run that "
                  "cannot be checked is not a run that passed — record "
                  "validation with `d4d runs validate`.")
    elif drifted:
        reason = (f"artifacts changed after provenance was recorded: "
                  f"{', '.join(drifted)}. The record pins bytes the files no "
                  "longer have — re-run `d4d runs validate` so the record "
                  "describes what actually shipped.")
    elif ok:
        reason = ("live provenance present" if mode == "live"
                  else f"predates {LIVE_REQUIRED_FROM}; not required")
    else:
        reason = (f"provenance is {mode}, not live. It was assembled after the "
                  "fact, so it reports what could be recovered rather than what "
                  "was observed.")
    return {"method": method, "label": label, "project": project,
            "record_mode": mode, "attestation": level, "drifted": drifted,
            "unverifiable": unverifiable,
            "required": required, "ok": ok, "reason": reason}


def stale_output_sizes(record: dict) -> list[dict]:
    """Output entries whose recorded size is not the file's size (#1021):
    every API-path record before the fix described its outputs before
    repair and the regate rewrote them. Reported, never fatal — the hashes
    are what attest the bytes; the size only describes them."""
    out = []
    for name, entry in (record.get("outputs") or {}).items():
        if not isinstance(entry, dict) or not entry.get("path") or entry.get("bytes") is None:
            continue
        p = Path(entry["path"])
        if p.exists() and p.stat().st_size != entry["bytes"]:
            out.append({"artifact": name, "recorded": entry["bytes"], "on_disk": p.stat().st_size})
    return out


def _prov(method: str, label: str, project: str,
          concat_dir: Path = CONCAT_DIR) -> dict | None:
    import yaml as _yaml
    from data_sheets_schema.provenance import record_path_for
    p = record_path_for(project, method, label, concat_dir)
    if not p.exists():
        return None
    try:
        data = _cached_yaml(p) or {}
    except (_yaml.YAMLError, OSError, UnicodeDecodeError):
        return None
    # The annotation said `dict | None` and the code returned whatever YAML
    # parsed, so a list-shaped record reached callers that call `.get` on it and
    # crashed with a bare AttributeError pointing at this module rather than at
    # the file (#311). `check_provenance` already treats a non-mapping as "no
    # usable record"; this is the same read without the same care.
    return data if isinstance(data, dict) else None


def _verify(entry: dict, *, record: Path | None = None) -> bool | None:
    from data_sheets_schema.provenance import verify_entry
    return verify_entry(entry, record=record)


def attestation(method: str, label: str, project: str,
                concat_dir: Path = CONCAT_DIR) -> str:
    """How well a run's conditions can be established — four levels, not two.

    `record_mode` alone is too blunt to gate on. A reconstructed record can pin
    the bundle by verified md5, the schema by md5, the model, and every output
    hash — the 2026-07-27 tuned arm does exactly that, and names hardware as its
    sole gap. Excluding it as "not live" would drop 24 records for missing a
    field that cannot affect a generation.

    - ``live``     — written by the run, which observed its own conditions.
    - ``attested`` — reconstructed, but every output-determining field is
      present and the input bytes were *verified*, not assumed.
    - ``partial``  — reconstructed with a gap in something that determines the
      output, most often an unverifiable input bundle.
    - ``none``     — no record at all.

    `attested` is the level worth gating on. `live` is stronger evidence about
    *how* the record came to exist, but for the question "can this run be placed
    and reproduced?" the two are equivalent.
    """
    import yaml as _yaml
    from data_sheets_schema.provenance import record_path_for
    p = record_path_for(project, method, label, concat_dir)
    if not p.exists():
        return NO_RECORD
    data = _cached_yaml(p) or {}
    if data.get("record_mode") == "live":
        return LIVE

    if data.get("record_mode") == "derived":
        if not all(data.get(f) for f in DERIVED_FIELDS):
            return PARTIAL
        outputs = data.get("outputs") or {}
        if not any(isinstance(a, dict) and (a.get("sha256") or a.get("md5"))
                   for a in outputs.values() if a):
            return PARTIAL
        return DERIVED

    def _get(dotted: str) -> Any:
        node: Any = data
        for part in dotted.split("."):
            node = (node or {}).get(part) if isinstance(node, dict) else None
        return node

    for alternatives in ATTESTING_FIELDS:
        if not any(_get(d) for d in alternatives):
            return PARTIAL

    # The pinning artifact hash lives in `validation.artifacts`, not `outputs`.
    # `outputs` used to carry one, recorded before the artifacts were final, and
    # 77 live records pinned a state their files merely passed through. Hashing
    # moved to after the run; `outputs` now describes rather than asserts, so a
    # record is attested when *something* pins its artifacts, wherever that is.
    pinned = data.get("outputs") or {}
    validated = ((data.get("validation") or {}).get("artifacts") or {})
    if not any(isinstance(a, dict) and (a.get("sha256") or a.get("md5"))
               for a in list(pinned.values()) + list(validated.values()) if a):
        return PARTIAL

    # A bundle md5 computed today from a file that may have changed says nothing
    # about the bytes the run consumed. Only a recognised, explicitly verified
    # basis counts; anything unrecognised is treated as unverified.
    basis = ((data.get("inputs") or {}).get("hash_basis") or "").strip().lower()
    return ATTESTED if basis in VERIFIED_HASH_BASES else PARTIAL


def compare(method: str, project: str, labels: list[str],
            concat_dir: Path = CONCAT_DIR,
            exclude_invalid: bool = True,
            require_live: bool = False,
            require_attested: bool = False) -> dict:
    """Slot-level agreement across runs of one method for one project.

    Records known to fail validation are excluded by default: comparing slot
    sets between a valid record and a broken one measures the breakage. Records
    of unknown validity are included but counted, so the caller can see how much
    of the result rests on unchecked input.

    Two gates, and ``require_attested`` is the one worth using.

    ``require_live`` keeps only runs that wrote their own provenance. That sounds
    like the strict choice and is mostly the wrong one: it drops the entire
    2026-07-27 tuned arm, whose records pin the bundle by *verified* md5, the
    schema by md5, the model, and every output hash, and whose sole gap is the
    hardware — which cannot affect a generation. 24 records excluded over a field
    that changes nothing.

    ``require_attested`` keeps `live` and `attested` alike, dropping only runs
    with a gap in something that determines the output. On this corpus that is
    82 runs kept and 23 dropped, and the dropped ones are the 2026-04 and
    2026-07-23 series whose bundles were only committed on 2026-07-28 — their
    consumed bytes are genuinely unverifiable, not merely unrecorded.

    Both are off by default, and `attestations` is returned either way, so a
    permissive result can never look uniform. The strict view is one flag away;
    the loose view never lies about what it rests on.
    """
    present: dict[str, set[str]] = {}
    incomplete: list[str] = []
    invalid: list[str] = []
    unverified: list[str] = []
    modes: dict[str, str] = {}
    levels: dict[str, str] = {}
    not_live: list[str] = []
    unattested: list[str] = []
    derived: list[str] = []
    for label in labels:
        # Derived first, *before* completeness. A merged record has no core and
        # no reconciliation report — it is a union of full records, not a
        # generation run, so it has neither by construction. Testing
        # completeness first bucketed it as "still running / incomplete", which
        # sent the reader looking for a run that will never arrive and made the
        # exclusion an accident of its artifact set rather than a property of
        # what it is.
        level = attestation(method, label, project, concat_dir)
        # The playbook's fifth carve-out condition, enforced rather than stated:
        # a derived record is an order statistic over the runs being measured, so
        # including it in an agreement figure would bias the very variance it was
        # built from. Excluded unconditionally — there is no flag for this,
        # because there is no analysis for which it is correct.
        if level == DERIVED:
            derived.append(label)
            continue
        if not is_complete(method, label, project, concat_dir):
            incomplete.append(label)
            continue
        modes[label] = record_mode(method, label, project, concat_dir)
        levels[label] = level
        if levels[label] != LIVE:
            not_live.append(label)
            if require_live:
                continue
        if levels[label] in (PARTIAL, NO_RECORD):
            unattested.append(f"{label} ({levels[label]})")
            if require_attested:
                continue
        status = validation_status(method, label, project, concat_dir)
        if status == INVALID:
            invalid.append(label)
            if exclude_invalid:
                continue
        elif status in (UNVERIFIED, STALE):
            # STALE is grouped with UNVERIFIED for reporting: both mean the
            # record's validity is unknown *now*, whatever was true before.
            unverified.append(f"{label} ({status})" if status == STALE else label)
        p = record_path(method, label, project, concat_dir)
        if p:
            present[label] = slots(p)
    if len(present) < 2:
        return {"error": f"need >=2 COMPLETE runs with {project} under {method}; "
                         f"found {len(present)}"
                         + (f"; excluded as incomplete: {incomplete}" if incomplete else "")
                         + (f"; excluded as invalid: {invalid}" if invalid else "")}
    sets = list(present.values())
    stable = set.intersection(*sets)
    union = set.union(*sets)

    # Replicate comparison is only meaningful across an identical procedure.
    prints = {}
    for label in present:
        p = record_path(method, label, project, concat_dir)
        if p:
            prints[label] = procedure_fingerprint(p)
    distinct = {tuple(sorted(fp.items())) for fp in prints.values()}
    same_procedure = len(distinct) <= 1

    return {
        "project": project,
        "method": method,
        "labels": list(present),
        "counts": {k: len(v) for k, v in present.items()},
        "stable": sorted(stable),
        "varying": sorted(union - stable),
        "agreement": len(stable) / len(union) if union else 1.0,
        "same_procedure": same_procedure,
        "procedures": prints,
        "excluded_incomplete": incomplete,
        "excluded_invalid": invalid,
        # Always reported, whether or not require_live is set: an agreement
        # figure over reconstructed records is a claim resting on conditions
        # nobody observed, and the caller should be able to see that without
        # having asked.
        "provenance_modes": modes,
        "attestations": levels,
        "reconstructed": not_live,
        "unattested": unattested,
        "excluded_derived": derived,
        "excluded_not_live": not_live if require_live else [],
        "excluded_unattested": unattested if require_attested else [],
        "all_live": not not_live,
        # The figure that matters: every run can be placed and reproduced, even
        # where its provenance was recovered afterwards rather than observed.
        "all_attested": not unattested,
        # Not a warning to be ignored: an agreement figure computed over
        # unverified records is a claim about records nobody has checked.
        "unverified": unverified,
        "all_verified": not unverified and not invalid,
    }


class ReplicateMismatch(RuntimeError):
    """A new replicate does not share the established procedure."""


def input_fingerprint(method: str, label: str, project: str,
                      concat_dir: Path = CONCAT_DIR) -> str | None:
    """The md5 of the input bundle a run actually consumed.

    Read from the run's provenance record, not the file header: the header
    names a *path*, and the same path can hold different bytes on different
    days. CM4AI_crate_only.txt changed size by 31% between two crate-only
    conditions while keeping its name, so a path comparison would have called
    those runs replicates of each other.

    Returns None when the record is absent or its input hash was withheld as
    unrecoverable — in which case identity cannot be established and the caller
    must not assume a match.
    """
    from data_sheets_schema.provenance import record_path_for
    rec = record_path_for(project, method, label, concat_dir)
    if not rec.exists():
        return None
    try:
        data = _cached_yaml(rec) or {}
    except Exception:
        return None
    return (data.get("inputs") or {}).get("bundle_md5")


def check_replicate(method: str, config: str, new_label: str, project: str,
                    concat_dir: Path = CONCAT_DIR) -> dict:
    """Verify a new replicate matches the procedure AND input of the existing.

    Call this when a replicate is *written*, not only when it is compared —
    catching a change at creation is what stops a revision being mislabelled as
    a replicate in the first place.

    Two runs are replicates only if BOTH their procedure fingerprint and their
    input bytes agree. Procedure alone is insufficient: an identical prompt over
    a changed bundle is a different condition.
    """
    new = record_path(method, new_label, project, concat_dir)
    if new is None:
        raise FileNotFoundError(f"no {project} record under {method}/{new_label}")
    new_fp = procedure_fingerprint(new)

    siblings = [r for r in discover(concat_dir)
                if r.method == method and r.config == config
                and r.label != new_label and r.replicate is not None]
    if not siblings:
        return {"status": "first", "fingerprint": new_fp, "compared_to": []}

    mismatches: list[dict] = []
    variance: list[dict] = []
    for s in siblings:
        p = record_path(method, s.label, project, concat_dir)
        if p is None:
            continue
        fp = procedure_fingerprint(p)
        # Only fields present in BOTH headers can evidence a procedure change.
        # A field emitted by one run and omitted by the other is header
        # formatting variance — agents word optional lines differently — and
        # must not be read as a changed pipeline.
        shared = set(fp) & set(new_fp)
        diff = {k: (fp[k], new_fp[k]) for k in shared if fp[k] != new_fp[k]}
        only_one = sorted((set(fp) ^ set(new_fp)))
        if diff:
            mismatches.append({"label": s.label, "differs": diff})
        elif only_one:
            variance.append({"label": s.label, "fields": only_one})
    if mismatches:
        raise ReplicateMismatch(
            f"{new_label} does not share the procedure of "
            f"{[m['label'] for m in mismatches]}: {mismatches[0]['differs']}. "
            "A changed pipeline is a revision, not a replicate — give it a new "
            "config label instead of a _rep index."
        )

    # Input identity. Unknown hashes are reported, never treated as agreement.
    new_input = input_fingerprint(method, new_label, project, concat_dir)
    input_unknown: list[str] = []
    for s in siblings:
        sib_input = input_fingerprint(method, s.label, project, concat_dir)
        if new_input is None or sib_input is None:
            input_unknown.append(s.label)
        elif sib_input != new_input:
            raise ReplicateMismatch(
                f"{new_label} consumed different input bytes from {s.label} "
                f"({new_input[:12]}… vs {sib_input[:12]}…). Same prompt over a "
                "changed bundle is a different condition, not a replicate — "
                "give it a new config label."
            )
    return {"status": "ok", "fingerprint": new_fp,
            "compared_to": [s.label for s in siblings],
            "header_variance": variance,
            "input_md5": new_input,
            "input_unverified_against": input_unknown or None}


def verify_request(method: str, label: str, project: str,
                   concat_dir: Path = CONCAT_DIR) -> tuple[str, str | None]:
    """Does the instruction a run recorded match what its spec renders?

    The gate the whole prompt-provenance thread is for. Rendering the
    instruction (#425) made hand-editing avoidable; this makes it *detectable*,
    which is the difference between a convention and a control.

    Four outcomes, and the two negative ones are deliberately distinct:

    - ``match``       — re-rendering the recorded spec reproduces the recorded
      hash. The run received what its spec says it should have.
    - ``mismatch``    — it does not. Something was edited between rendering and
      sending, or the prompt file has changed since. Either way the record's
      condition label no longer describes what was sent.
    - ``unverifiable`` — the record has a request hash but no spec, or the spec
      is incomplete. Common for records written before the spec was stored.
    - ``absent``      — no request hash at all. Every record written before
      #425, which is all of them.

    `absent` is not `mismatch`. Failing history for a field that postdates it is
    the same error the live-provenance cutoff exists to avoid.

    RunSpec boundary: validated-caller

    RunSpec precondition: The caller selects a saved request record for verification; this
    function reconstructs its literal RunSpec and compares request evidence without granting
    execution authority.
    """
    import yaml as _yaml
    from data_sheets_schema.provenance import record_path_for

    p = record_path_for(project, method, label, concat_dir)
    if not p.exists():
        return "absent", "no provenance record"
    data = _cached_yaml(p) or {}
    req = ((data.get("prompts") or {}).get("request")) or {}
    if not req.get("sha256"):
        return "absent", None
    spec_d = req.get("spec")
    if not isinstance(spec_d, dict) or not spec_d.get("condition"):
        return "unverifiable", "request hash recorded without the spec that produced it"

    try:
        import hashlib
        from data_sheets_schema.api_runner import RunSpec, resolve_prompt
        spec = RunSpec.from_render_spec(spec_d, project=project, method=method, label=label)
        got = hashlib.sha256(resolve_prompt(spec).encode("utf-8")).hexdigest()
    except Exception as exc:                                 # noqa: BLE001
        return "unverifiable", f"could not re-render: {exc}"

    if got == req["sha256"]:
        return "match", None

    # A differing hash has two causes and they are not the same finding: the
    # instruction was edited, or the prompt file has moved since the run and
    # re-rendering no longer reproduces what was sent. The second is ordinary
    # evolution — v4 exists, v5 will — and reporting it as `mismatch` would make
    # `--strict` fail every historical record the first time anyone edits a
    # prompt. So establish which, from the file hashes the record already
    # carries. Raised reviewing the gate.
    drifted = _prompt_files_drifted(data)
    if drifted is True:
        return "unverifiable", ("the prompt file has changed since this run, so "
                                "the instruction it produced cannot be "
                                "re-rendered; the recorded hash still stands, "
                                "it just cannot be re-derived here")
    if drifted is None:
        return "unverifiable", ("the recorded hash and a fresh render differ, "
                                "but the record does not pin the prompt file, "
                                "so an edited instruction cannot be told from a "
                                "changed prompt")
    return "mismatch", (f"recorded {req['sha256'][:12]}… but the spec renders "
                        f"{got[:12]}… from an unchanged prompt file; the "
                        "instruction sent was not the one this spec produces")


def _prompt_files_drifted(record: dict) -> bool | None:
    """Have the prompt files this record hashed changed on disk since?

    True if any differs, False if all still match, None if it cannot be told —
    no files recorded, none of them present, or an entry without a hash.
    """
    from data_sheets_schema.provenance import _sha256, recorded_input_path

    files = (record.get("prompts") or {}).get("files") or []
    seen = False
    for entry in files:
        if not isinstance(entry, dict):
            continue
        path, recorded = entry.get("path"), entry.get("sha256")
        if not path or not recorded:
            continue
        current = _sha256(recorded_input_path(path))    # `~/…` expands; None: unknowable (issue 7057)
        if current is None:
            continue
        seen = True
        if current != recorded:
            return True
    return False if seen else None


BUNDLE_CURRENT, BUNDLE_DRIFTED = "current", "drifted"
BUNDLE_ABSENT, BUNDLE_UNRECORDED = "absent", "unrecorded"
BUNDLE_UNRESOLVED = "unresolved"


def bundle_drift(method: str, label: str, project: str,
                 concat_dir: Path = CONCAT_DIR) -> tuple[str, str | None]:
    """Does the file at ``inputs.bundle_path`` still hash to ``bundle_md5``? (#452)

    A record pins the md5 of the bytes it consumed and asserts ``hash_basis:
    verified identical to the bytes consumed``. Nothing ever re-checked that
    against the file. The record is not wrong — it correctly states what *it*
    read — but the path it names no longer resolves to those bytes, so anyone
    re-reading a record's declared input reads something else.

    This is the mirror of ``d4d download audit-bundles`` (#446), one layer up.
    That command asks whether a derived bundle still matches what its inputs
    produce; this asks whether a *record's* declared input still matches what
    the record consumed. #421 caused most of the current drift by stripping
    curator notes and #445 added to it by stripping ``verification_url``. Both
    strips were correct. The defect is that the corpus absorbed a corpus-wide
    input change with no report.

    Five outcomes, kept distinct because they license different actions:

    - ``current``    — the file still hashes to what the record pinned.
    - ``drifted``    — it does not. The record stays usable and stops being
      re-derivable from the path it names.
    - ``absent``     — the path no longer exists at all.
    - ``unrecorded`` — no ``bundle_md5``, so there is nothing to compare. A
      different claim from ``current`` and never counted as one.
    - ``unresolved`` — a relative path has no known record owner; no caller
      directory can establish whether its bytes match (#1750).

    Scope note. Callers iterating ``discover()`` see 158 runs against 162
    provenance records on disk. The four extra are the ``guarded-union``
    derived merges, which are not runs and which declare ``bundle_md5``
    not-applicable by design (§3) — a derived record consumes replicates, not a
    bundle, so it has no input that could drift. All four fall in
    ``unrecorded``, which is why the drifted and current counts are unaffected
    by the difference and only the ``unrecorded`` denominator moves (82 here
    against the 86 counted over every record in #452).
    """
    status, reason, _declared = bundle_drift_detail(method, label, project,
                                                    concat_dir)
    return status, reason


def bundle_drift_detail(method: str, label: str, project: str,
                        concat_dir: Path = CONCAT_DIR
                        ) -> tuple[str, str | None, str | None]:
    """``bundle_drift``, plus the path the record declared.

    Separate so a caller grouping drift *by bundle* does not have to re-read
    the provenance record or parse the path back out of a human-readable
    reason string.
    """
    # Deliberately un-memoised (#469). Hashing once per record rather than once
    # per bundle is ~20x redundant — 158 records against 12 distinct bundles —
    # and costs 0.77s for a full sweep. A path-keyed cache would report
    # `current` for a file that drifted after its first read, which is the exact
    # failure this function exists to detect; `(path, size, mtime_ns)` narrows
    # that window without closing it, since a same-size edit within one
    # filesystem tick is both plausible for generated bundles and silent. If the
    # corpus ever makes this cost real, scope a cache to a single sweep and pass
    # it in, so it cannot outlive the invocation that built it.
    import hashlib

    from data_sheets_schema.provenance import record_path_for, resolve_record_input
    path = record_path_for(project, method, label, concat_dir)
    if not path.exists():
        return BUNDLE_UNRECORDED, "no provenance record", None
    data = _cached_yaml(path) or {}
    inputs = data.get("inputs") or {}
    recorded = inputs.get("bundle_md5")
    declared = inputs.get("bundle_path")
    if not recorded or not declared:
        return BUNDLE_UNRECORDED, "no bundle hash recorded", declared

    bundle = resolve_record_input(Path(declared), path)
    if bundle is None:
        return BUNDLE_UNRESOLVED, f"cannot resolve {declared}: {_unresolved_input_cause(declared)}", declared
    if not bundle.exists():
        return BUNDLE_ABSENT, f"{declared} does not exist", declared

    current = hashlib.md5(bundle.read_bytes()).hexdigest()
    if current == recorded:
        return BUNDLE_CURRENT, None, declared
    return BUNDLE_DRIFTED, (f"{declared} now hashes {current[:8]}, "
                            f"record pinned {recorded[:8]}"), declared


#: What a record states about how it was produced. Two arms differing on any of
#: these are not measuring one change — and unlike `comparable_conditions`,
#: which reasons from condition *names*, this reads what the runs recorded.
ARM_PROCEDURE_FIELDS = (
    ("schema digest", ("schema", "digest_md5")),
    # Two arms under different profiles differ in the digest too, which a
    # reader would look for in the schema; the profile names it (#1631).
    ("profile", ("schema", "profile")),
    ("assembly digest", ("prompts", "assembly", "sha256")),
    # `run.condition` since #1094; a record that predates it reads its label
    # (`arm_facts` falls back to `condition_from_label`), which is where the
    # value always lived — the old tuple read a top-level key no record had,
    # so `arm_confounds` compared "None" with "None" and never reported a
    # condition difference.
    ("condition", ("run", "condition")),
    ("model", ("model", "model")),
    # The transport is in the runtime string: the direct arm writes `Claude
    # Code (direct)` (#2202). `model.provider` is not compared here (#2214):
    # on the 2026-08 agentic records it is the literal `Anthropic` the old
    # playbook line dictated, while the transport was CBORG through the
    # proxy, so comparing it reported a transport confound between two arms
    # that shared one. It stays a recorded fact; #2215 is its basis.
    ("runtime", ("model", "agent_runtime")),
    # The judge is part of the procedure (#1097). v7 was reviewed by
    # `claude-fable-5` and v8 by `claude-fable-5-1`, and a reader running this
    # tool on exactly the comparison that difference affects got a report that
    # omitted it — the confound lived in prose only. Reviews are not written
    # by the run, so an arm with none reads `None`; `arm_confounds` skips a
    # field either side leaves empty, which keeps "not reviewed" out of the
    # difference list rather than reporting an absence as a change.
    ("reviewer", ("review", "reviewer", "model")),
    # The output cap of the `full` phase (#771): three of the five v7
    # canaries ran at 96k and two at 128k, and nothing read it — a raised
    # cap within a condition is a silent instrument change. Read from the
    # `full` rows of `api_usage` — every distinct cap they carry, since the
    # rows are what each call sent and a resumed run keeps its earlier
    # rows (#1164 review) — else from `model.max_tokens_by_phase`, which
    # is recomputed at record write; an agentic record carries no
    # per-phase cap (`shared_config.max_tokens` is a config assertion, not
    # the runtime's cap) and reads `None`, which `arm_confounds` skips
    # like an absent reviewer.
    ("full max_tokens", ("model", "max_tokens_by_phase", "full")),
    # The output caps of the `reconcile_full` and `report` phases (#5156):
    # shared_generation_version=1 runs both at 128k while legacy API runs ran
    # reconcile_full at 64k and report at 32k; read from `api_usage` rows first
    # (else `model.max_tokens_by_phase`) so `arm_confounds` surfaces the delta.
    ("reconcile_full max_tokens", ("model", "max_tokens_by_phase", "reconcile_full")),
    ("report max_tokens", ("model", "max_tokens_by_phase", "report")),
)


def _dig(record: dict, path: tuple[str, ...]):
    cur = record
    for key in path:
        if not isinstance(cur, dict):
            return None
        cur = cur.get(key)
    return cur


#: `#` header lines the prompt has the model write, and the record field each
#: restates (#1027). The header is what a reader sees first; the record is
#: what the request carried. Where they disagree the header is the error.
HEADER_FIELDS = {"Temperature": "temperature", "Model": "model",
                 "Reasoning effort": "reasoning_effort"}

#: A header value that agrees with a null or absent record value: it states
#: that the setting was not sent or not set, rather than asserting one.
_NOT_ASSERTED = ("not sent", "not set", "not requested", "not applicable")


def full_record_path(method: str, label: str, project: str,
                     concat_dir: Path = CONCAT_DIR) -> Path:
    """`{concat_dir}/{method}/{label}/{project}_d4d.yaml`."""
    return _corpus_dir(concat_dir) / method / label / f"{project}_d4d.yaml"


def core_record_path(method: str, label: str, project: str,
                     concat_dir: Path = CONCAT_DIR) -> Path:
    """`{concat_dir}/{method}_core/{label}/{project}_d4d_core.yaml`."""
    return _corpus_dir(concat_dir) / f"{method}_core" / label / f"{project}_d4d_core.yaml"


def _same_value(said: str, recorded: Any) -> bool:
    """Textual agreement, or numeric where both sides parse as numbers —
    `0` against `0.0` is not a disagreement (#1027 review, note)."""
    if said == str(recorded):
        return True
    try:
        return float(said) == float(recorded)
    except (TypeError, ValueError):
        return False


def header_disagreements(method: str, label: str, project: str,
                         concat_dir: Path = CONCAT_DIR) -> list[dict[str, str]]:
    """Header lines of the full artifact that contradict the provenance record.

    Every v8 full record's header read `Temperature: 0.0`, copied from the
    prompt's example line, while `model.temperature` was null because the
    runner omits a parameter claude-opus-5 rejects. The writer now stamps the
    header from the record (`api_runner.stamp_provenance_header`); this is the
    reader-side check that the two agree, for records written before that and
    for any later drift. Reported, never fatal: the datasheet is not wrong
    about the dataset, it is wrong about itself.
    """
    # `discover()` lists the `_core` directories as methods of their own; the
    # artifacts of such a "method" live under its non-core name, so a direct
    # call with one produced two missing-artifact rows per record (278 each
    # on the corpus, round 3). The record is keyed by the run's method.
    if method.endswith("_core"):
        method = method[:-len("_core")]
    prov = _prov(method, label, project, concat_dir) or {}
    if not prov:
        return []                       # nothing to disagree with: no record at all
    model = prov.get("model") or {}
    out = []
    # Both artifacts: the writer stamps full and core alike, and 278 core
    # records carried the same copied line (#1027 review, finding 3). An
    # artifact the record's own `outputs` names and that is not on disk is
    # reported as that, never as silence; one the record never wrote — the
    # five `claudecode_agent_merged` records (`record_mode: derived`,
    # `outputs: [full]`) predate #694 and never had a core — has no header
    # to disagree, and is not a row (round 3, the round-2 guard tested the
    # sibling, which is exactly the merged shape).
    declared = set((prov.get("outputs") or {}).keys()) or {"full", "core"}
    paths = {"full": full_record_path(method, label, project, concat_dir),
             "core": core_record_path(method, label, project, concat_dir)}
    for artifact, path in paths.items():
        if not path.exists():
            if artifact in declared:
                out.append({"artifact": artifact, "field": "", "header": "",
                            "record": "no artifact on disk", "basis": ""})
            continue
        for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
            if not raw.startswith("#"):
                break
            m = re.match(r"^\s*#\s*([A-Za-z][A-Za-z ]*?)\s*:\s*(.*)$", raw)
            if not m or m.group(1).strip() not in HEADER_FIELDS:
                continue
            field, said = m.group(1).strip(), m.group(2).strip()
            key = HEADER_FIELDS[field]
            row = {"artifact": artifact, "field": field, "header": said}
            from data_sheets_schema.agentic_runtime import UNOBSERVED_TEMPERATURE
            not_asserted = (said.lower().startswith(_NOT_ASSERTED)
                            or (key == "temperature" and said == UNOBSERVED_TEMPERATURE))
            if key not in model:
                # Never recorded is not "recorded as not sent". Four records
                # carry no `temperature` key at all; a header line cannot
                # contradict a record that says nothing, so this is a gap in
                # the record, not a false header, and is reported as that —
                # unless the header itself asserts nothing (a stamped
                # `Reasoning effort: not set by the request` against a record
                # with no such key is agreement).
                if said and not not_asserted:
                    out.append({**row, "record": "not recorded", "basis": ""})
                continue
            recorded = model.get(key)
            if recorded is None:
                # Null may mean not sent or not observed; the basis explains
                # which. Neither supports a numeric header assertion.
                if said and not not_asserted:
                    out.append({**row, "record": "null",
                                "basis": str(model.get(f"{key}_basis") or "")})
            elif not _same_value(said, recorded):
                out.append({**row, "record": str(recorded),
                            "basis": str(model.get(f"{key}_basis") or "")})
    return out


def arm_facts(label_prefix: str, method: str | None = None,
              concat_dir: Path | None = None) -> dict[str, Any]:
    """What every record under a label prefix says about its own procedure."""
    import yaml as _yaml
    if method is None:
        try:
            method = method_for_label(label_prefix, concat_dir=concat_dir)  # #934
        except LookupError:
            method = "claudecode_agent"          # an absent arm reads as empty facts, as before

    base = _corpus_dir(concat_dir or CONCAT_DIR)
    seen: dict[str, set] = {name: set() for name, _ in ARM_PROCEDURE_FIELDS}
    labels, projects = set(), set()
    for path in sorted(base.glob(f"{method}_core/{label_prefix}*/*_provenance.yaml")):
        rec = _cached_yaml(path) or {}
        labels.add(path.parts[-2])
        projects.add(path.name[: -len("_provenance.yaml")])
        for name, field in ARM_PROCEDURE_FIELDS:
            value = _dig(rec, field)
            if field == ("run", "condition") and value is None:
                # Records before #1094: the prompt the record hashed first
                # (the bytes it consumed — 15 #420 records are labelled v3
                # and hashed v1), the label only where no prompt is recorded.
                files = ((rec.get("prompts") or {}).get("files")
                         or (rec.get("prompts") or {}).get("paths") or [])
                value = (condition_from_prompt_paths(f.get("path", "") if isinstance(f, dict) else str(f)
                                                     for f in files)
                         or condition_from_label(path.parts[-2]))
            if len(field) == 3 and field[:2] == ("model", "max_tokens_by_phase"):
                phase_name = field[2]
                caps = {r.get("max_tokens") for r in (rec.get("api_usage") or [])
                        if isinstance(r, dict) and r.get("phase") == phase_name and r.get("max_tokens")}
                if caps:
                    # A record whose own rows disagree is non-constant and
                    # says so; the block is read only where no row exists.
                    seen[name].update(str(c) for c in caps)
                    continue
            seen[name].add(str(value))
    return {"prefix": label_prefix, "labels": sorted(labels),
            "projects": sorted(projects), "records": len(projects) * len(labels),
            "values": {k: sorted(v) for k, v in seen.items()}}


def arm_assembly_digests(label_prefix: str, method: str | None = None,
                         concat_dir: Path | None = None) -> list[str]:
    """The distinct assembly digests the records under a label prefix carry.

    The label-shaped form of `api_runner.assembly_digests` (#1073), so a
    caller holding two label prefixes can pass them to `condition_delta` and
    get the `assembly` axis without opening records itself:

        condition_delta("generic_v8", "generic_v9",
                        arm_assembly_digests(v8_prefix),
                        arm_assembly_digests(v9_prefix))

    Empty for an arm whose records predate the digest, which is what makes
    the axis unavailable rather than falsely equal.
    """
    facts = arm_facts(label_prefix, method, concat_dir)
    if not facts["labels"]:
        # Loudly, because the failure is silent everywhere else (#1092).
        # `arm_facts` swallows the LookupError from `method_for_label` and
        # falls back to a default directory, so a mistyped prefix yields
        # empty facts rather than an error — and an empty side used to make
        # `condition_delta` return exactly the prompt-only answer #1073 was
        # filed against. One capital letter was enough.
        raise LookupError(
            f"no records under label prefix {label_prefix!r}"
            + (f" in method {method!r}" if method else ""))
    return [d for d in facts["values"].get("assembly digest", [])
            if d and d != "None"]


def _short(value: str) -> str:
    """A digest abbreviated, anything else whole (#1097).

    Truncating every value to 12 characters is right for a sha256 and wrong
    for a model name: `claude-fable-5` and `claude-fable-5-1` both render as
    `claude-fable`, so the reviewer row hid the difference it exists to show.
    """
    body = value[:-1] if value.endswith("\u2026") else value
    is_digest = len(body) >= 32 and all(c in "0123456789abcdef" for c in body)
    return (body[:12] + "\u2026") if is_digest else value


def _measured(values: list[str]) -> list[str]:
    """The values that are actual readings, not a stringified absence."""
    return [v for v in values if v not in ("None", "")]


def arm_confounds(a: dict[str, Any], b: dict[str, Any]) -> list[dict[str, str]]:
    """What differs between two arms, one entry per differing field (#576).

    `comparable_conditions` answers from condition names, so it cannot see a
    schema that moved between two arms or a phase instruction that was reworded
    — both of which change what a difference means. This reads the records.

    Every entry is a reason a difference between the arms cannot be attributed
    to the condition alone. It does not follow that the arms are incomparable:
    it follows that the comparison measures their sum, and that saying so is
    the honest form of the result.
    """
    out = []
    for name, _ in ARM_PROCEDURE_FIELDS:
        # `arm_facts` stringifies, so a field no record carries arrives as
        # ["None"] rather than empty. Reporting that against an arm that does
        # carry it would call an absence a difference (#1097) — which is the
        # error this function exists to avoid making about conditions.
        va, vb = (_measured(a["values"].get(name, [])),
                  _measured(b["values"].get(name, [])))
        if va and vb and va != vb:
            out.append({"field": name,
                        a["prefix"]: ", ".join(_short(x) for x in va),
                        b["prefix"]: ", ".join(_short(x) for x in vb)})
    return out


PHASES_RECORDED, PHASES_API = "recorded", "api_usage"
PHASES_ABSENT = "absent"
#: An agentic run made after the phase log existed, which recorded none. Unlike
#: `absent` this is a defect rather than a limit — the playbook directs it and
#: the runtime can supply it (#572).
PHASES_MISSING = "missing"

#: The date `d4d provenance record --phase` landed. A record written before it
#: could not have recorded phases, and calling that a defect would put honest
#: history in the same bucket as a run that skipped the step — the distinction
#: `d4d provenance reasoning` already draws for reasoning logs (#400).
PHASE_LOG_SINCE = "2026-08-15"


def phase_log_status(method: str, label: str, project: str,
                     concat_dir: Path | None = None) -> tuple[str, int]:
    """(status, phase count) for what a run said about its own steps (#562).

    Three answers, not two. `api_usage` and `phase_log` are both real accounts
    of a run's phases, written by different runtimes recording different
    things — the API path can report seconds and tokens, the agentic path
    cannot. Collapsing them would suggest the two are comparable in detail,
    and they are not; counting the agentic path's as absent would be false.
    """
    import yaml as _yaml

    from data_sheets_schema.provenance import record_path_for
    path = record_path_for(project, method, label, concat_dir or CONCAT_DIR)
    if not path.exists():
        return PHASES_ABSENT, 0
    rec = _cached_yaml(path) or {}
    block = rec.get("phase_log")
    if isinstance(block, dict) and block.get("phases"):
        return PHASES_RECORDED, len(block["phases"])
    usage = rec.get("api_usage")
    if isinstance(usage, list) and usage:
        return PHASES_API, len({u.get("phase") for u in usage})
    # An agentic run that could have recorded phases and did not. `consumed`
    # is the #545 flag: true means the runtime opens the playbooks itself,
    # which is what an agentic run is.
    consumed = (rec.get("playbooks") or {}).get("consumed")
    written = str(rec.get("record_generated_at") or "")[:10]
    if (rec.get("record_mode") == "live" and consumed
            and written and written >= PHASE_LOG_SINCE):
        return PHASES_MISSING, 0
    return PHASES_ABSENT, 0


GROUNDED_ALL, GROUNDED_GAPS = "all_grounded", "gaps"
GROUNDED_NOT_RUN, GROUNDED_UNRECORDED = "not_run", "unrecorded"


def grounding_status(method: str, label: str, project: str,
                     concat_dir: Path | None = None) -> tuple[str, int]:
    """(status, count of identifiers absent from the bundle) for a run (#547).

    Read from the record, like the other two. Recomputing would ask about
    today's bundle, and 59 records already name a bundle whose bytes have
    changed — the answer would be about a file the run never saw.
    """
    import yaml as _yaml

    from data_sheets_schema.provenance import record_path_for
    path = record_path_for(project, method, label, concat_dir or CONCAT_DIR)
    if not path.exists():
        return GROUNDED_UNRECORDED, 0
    rec = _cached_yaml(path) or {}
    block = rec.get("grounding")
    if not isinstance(block, dict):
        return GROUNDED_UNRECORDED, 0
    if not block.get("checked"):
        return GROUNDED_NOT_RUN, 0
    # Distinct, not occurrences: the number a reader wants is how many facts
    # rest on nothing, not how many slots repeat them.
    counts = block.get("distinct") or block.get("counts") or {}
    n = int(counts.get("absent") or 0)
    return (GROUNDED_GAPS if n else GROUNDED_ALL), n


CLAIMS_CLEAN, CLAIMS_CONTRADICTED = "clean", "contradicted"
CLAIMS_NOT_RUN, CLAIMS_UNRECORDED = "not_run", "unrecorded"
CLAIMS_STALE = "stale"


def report_claim_status(method: str, label: str, project: str,
                        concat_dir: Path | None = None) -> tuple[str, int]:
    """(status, finding count) for a record's reconciliation report (#546).

    Read from the record, like `pair_status`, and for the same reason: every
    other reporter here reads what a run attested rather than recomputing an
    answer about today's files.
    """
    import yaml as _yaml

    from data_sheets_schema.provenance import record_path_for, verify_entry
    path = record_path_for(project, method, label, concat_dir or CONCAT_DIR)
    if not path.exists():
        return CLAIMS_UNRECORDED, 0
    rec = _cached_yaml(path) or {}
    block = rec.get("report_claims")
    if not isinstance(block, dict):
        return CLAIMS_UNRECORDED, 0
    if not block.get("checked"):
        return CLAIMS_NOT_RUN, 0
    for entry in (block.get("artifacts") or {}).values():
        if not isinstance(entry, dict) or not entry.get("md5"):
            continue
        if verify_entry(entry, record=path) is not True:
            # Distinct from `not_run`, as PAIR_STALE is: a checker that could
            # not run and a verdict about bytes that have changed are different
            # states, and the pair check already draws that line.
            return CLAIMS_STALE, 0
    n = len(block.get("findings") or [])
    return (CLAIMS_CONTRADICTED if n else CLAIMS_CLEAN), n


PAIR_CONSISTENT, PAIR_DIVERGENT = "consistent", "divergent"
PAIR_NOT_RUN, PAIR_UNRECORDED = "not_run", "unrecorded"
PAIR_STALE = "stale"


def pair_status(method: str, label: str, project: str,
                concat_dir: Path | None = None) -> tuple[str, int]:
    """(status, error count) for a record's full/core pair check (#544).

    Read from the record rather than recomputed. Every other reporter here
    reads what a run attested; recomputing would answer a question about
    today's files instead of about the run, and would put a SchemaView load
    per row into a status command.

    `unrecorded` is the honest answer for every record written before the
    runner learned to check — which is the whole corpus as of 2026-08-13,
    including all 12 v4 records. It is not `consistent`.
    """
    import yaml as _yaml

    from data_sheets_schema.provenance import record_path_for
    path = record_path_for(project, method, label, concat_dir or CONCAT_DIR)
    if not path.exists():
        return PAIR_UNRECORDED, 0
    rec = _cached_yaml(path) or {}
    block = rec.get("pair_consistency")
    if not isinstance(block, dict):
        return PAIR_UNRECORDED, 0
    if not block.get("ran"):
        return PAIR_NOT_RUN, 0
    errors = int(block.get("errors") or 0)
    # A verdict about two files, re-checked against those files. Same reason
    # `validation_status` re-hashes: without this, editing either record leaves
    # the pair verdict asserting agreement about bytes that are gone.
    from data_sheets_schema.provenance import verify_entry
    for entry in (block.get("artifacts") or {}).values():
        if not isinstance(entry, dict) or not entry.get("md5"):
            continue
        if verify_entry(entry, record=path) is not True:
            return PAIR_STALE, errors
    return (PAIR_CONSISTENT if block.get("consistent") else PAIR_DIVERGENT,
            errors)


PLAYBOOK_CURRENT, PLAYBOOK_DRIFTED = "current", "drifted"
PLAYBOOK_ABSENT, PLAYBOOK_UNRECORDED = "absent", "unrecorded"


def playbook_drift(method: str, label: str, project: str,
                   concat_dir: Path = CONCAT_DIR
                   ) -> tuple[str, str | None]:
    """Do the playbooks this run read still hash to what it recorded? (#525)

    `bundle_drift` asks this of a record's declared *input*. This asks it of the
    declared *instructions*, which nothing asked before — every agentic record
    hashes its playbooks and no command ever compared them to the files again.

    That matters because the playbook is where the uniform decision rules live:
    prefer omission over inference, represent disagreement rather than selecting
    one source, one referent per `Dataset`. A playbook edit is a change to the
    method exactly as a prompt edit is, and prompt edits are guarded three ways
    while playbook edits were guarded by none.

    Reported, never fatal, for the same reason as bundle drift: a drifted record
    is still valid evidence of what was generated, it simply can no longer be
    re-derived from the files it names. Playbooks are also *expected* to evolve
    — a gate would turn every improvement to the method into a corpus-wide
    failure, which is why this is not prompt-style pinning.
    """
    import hashlib

    from data_sheets_schema.provenance import record_path_for
    path = record_path_for(project, method, label, concat_dir)
    if not path.exists():
        return PLAYBOOK_UNRECORDED, "no provenance record"
    data = _cached_yaml(path) or {}
    block = data.get("playbooks") or {}
    files = block.get("files") if isinstance(block, dict) else None
    if not files:
        return PLAYBOOK_UNRECORDED, "no playbook hashes recorded"

    algorithm = (block.get("hash_algorithm") or "sha256").lower()
    drifted, missing = [], []
    for entry in files:
        if not isinstance(entry, dict):
            continue
        declared, recorded = entry.get("path"), entry.get(algorithm)
        if not declared or not recorded:
            continue
        from data_sheets_schema.resources import resource_path
        playbook = resource_path(Path(declared))       # read from wherever it is (#1479)
        if not playbook.exists():
            # Distinguished from drift: a renamed or deleted playbook is a
            # different diagnosis from an edited one, and #431 was filed
            # because a rename silently became `exists: false` in the record.
            missing.append(declared)
            continue
        digest = (hashlib.sha256 if algorithm == "sha256" else hashlib.md5)(
            playbook.read_bytes()).hexdigest()
        if digest != recorded:
            drifted.append(f"{Path(declared).name} "
                           f"({recorded[:8]} -> {digest[:8]})")

    if missing:
        return PLAYBOOK_ABSENT, f"no longer present: {', '.join(missing)}"
    if drifted:
        return PLAYBOOK_DRIFTED, "; ".join(drifted)
    return PLAYBOOK_CURRENT, None


def canonical_prompt_status(method: str, label: str, project: str,
                            concat_dir: Path = CONCAT_DIR
                            ) -> tuple[str, str | None]:
    """Were the prompt files this run consumed published versions of their
    condition? (#432)

    The third comparison. `verify_request` re-renders the recorded spec and
    compares it to the recorded instruction, which proves they agree *as the
    files stand now* — so an instruction edited into the prompt file before
    rendering re-renders to itself and reports `match`. This asks the question
    that catches it: is the hash the record already carries for each prompt
    file one this repo ever declared canonical for that condition?

    Six outcomes; two are findings:

    - ``canonical``   — every recorded prompt hash is the current pin.
    - ``superseded``  — one or more were pinned once and have since been
      rotated. Ordinary evolution; v4 exists, v5 will.
    - ``uncanonical`` — a hash that was never pinned, or a labelled condition
      whose record hashes no condition prompt at all (#436). The text that
      produced this run was not a published version of its condition.
    - ``missing``     — a pinned path the record hashed nothing for: the run
      named a prompt file it did not read (#437).
    - ``unpinned``    — no pin covers one of the paths. Absence of evidence.
    - ``absent``      — the record hashes no prompt file at all, which is 88 of
      the corpus and predates the pin.
    """
    import yaml as _yaml
    from data_sheets_schema import prompt_registry as _pr
    from data_sheets_schema.provenance import record_path_for

    p = record_path_for(project, method, label, concat_dir)
    if not p.exists():
        return "absent", "no provenance record"
    data = _cached_yaml(p) or {}
    prompts = data.get("prompts") or {}

    # A prompt recovered from git at the run's own commit (#399) is attested by
    # a different instrument than the pin registry, and predates it. Reporting
    # it `uncanonical` would be literally true — the registry never pinned those
    # bytes, because it did not exist — but would put it in the same bucket as
    # the `cp`-to-another-path bypass #436 is about, where the bytes are
    # attested by nothing. These are checkable: `git show <commit>:<path>`
    # reproduces the recorded hash exactly.
    recovery = prompts.get("recovery")
    if isinstance(recovery, dict) and recovery.get("commit"):
        return "pre_registry", (
            f"recovered from {recovery['commit'][:12]} as of "
            f"{recovery.get('as_of')}; the bytes are attested by git rather "
            "than by the pin registry, which postdates this run")

    files = prompts.get("files") or []
    seen: list[tuple[str, str | None]] = []
    paths: set[str] = set()
    for entry in files:
        if not isinstance(entry, dict) or not entry.get("path"):
            continue
        # `~/…` expands (issue 7057); one this process cannot expand is looked up nowhere (issue 7123).
        _note_recorded_prompt(entry["path"], entry.get("sha256"), paths, seen)
    if not seen:
        return "absent", None

    # Coverage, not just agreement (#436). The pin is keyed on the path, so a
    # copy of a prompt at some other path is `unpinned` — reported, not fatal —
    # and `condition_of` cannot name its condition either, because it matches on
    # filename. Three checks, all silent, and the label still claims a
    # condition. So: if the label claims one, the record must hash *some*
    # pinned condition prompt.
    #
    # Deliberately not "the prompt of the condition the label claims". Sixteen
    # records in the corpus are labelled `generic-v3` and hash the pinned v1 —
    # that is #420, it is already reported by `prompt_condition_mismatch`, and
    # it is reported and never fatal on purpose. Requiring the exact file would
    # fail those retroactively through a side door.
    from data_sheets_schema.api_runner import CONDITION_PROMPTS, TUNED_PROMPT
    if condition_from_label(label):
        known = {_pr.normalise(p) for p in
                 (*CONDITION_PROMPTS.values(), TUNED_PROMPT)}
        if not (paths & known):
            return _pr.UNCANONICAL, (
                f"the label claims condition {condition_from_label(label)!r} "
                f"but the record hashes no condition prompt: {sorted(paths)}. "
                "A prompt outside the registry is one nothing vouches for")

    # Worst-first: one uncanonical file is the verdict regardless of how many
    # of its neighbours are fine.
    for wanted in (_pr.UNCANONICAL, _pr.MISSING, _pr.UNPINNED, _pr.SUPERSEDED):
        hits = [why for status, why in seen if status == wanted]
        if hits:
            return wanted, "; ".join(w for w in hits if w) or None
    return _pr.CANONICAL, None


def condition_from_label(label: str) -> str | None:
    """The prompt condition a label *claims*, or None if it names none.

    Labels spell it with hyphens — `..._claudecode-generic-v3_rep2` — while
    `CONDITION_PROMPTS` keys use underscores, so the two are compared in one
    spelling. Derived from the registry rather than a hardcoded chain, for the
    reason `condition_of` records: a written-out list knew only v1, v2 and
    tuned, and every v3 and v4 run fell through it silently (#340).
    """
    from data_sheets_schema.api_runner import CONDITION_PROMPTS

    hay = label.replace("_", "-").lower()
    # A condition is a delimited token, not a substring (#1094 review, N8):
    # `someone-untuned-thing` is not `tuned`, and a label naming a version
    # the registry does not know yet (`generic-v10` before it is registered)
    # names no registered condition rather than its prefix. Two registered
    # conditions both present as tokens is an ambiguous label, also None.
    matches = [(cond, match.span()) for cond in CONDITION_PROMPTS
               for match in re.finditer(r"(?<![a-z0-9])" + re.escape(cond.replace("_", "-"))
                                        + r"(?![a-z0-9])", hay)]
    versioned = re.finditer(r"(?<![a-z0-9])generic-v\d+(?![a-z0-9])", hay)
    if any(match.group(0).replace("-", "_") not in CONDITION_PROMPTS for match in versioned):
        return None
    # Only discard the overlapping occurrence, not a separate token elsewhere
    # in the label. A routed name contains its base name, but a label explicitly
    # naming both the base and the route is still ambiguous (#4511).
    hits = {cond for cond, (start, end) in matches if not any(
        other_start <= start and end <= other_end and (start, end) != (other_start, other_end)
        for _, (other_start, other_end) in matches)}
    return next(iter(hits)) if len(hits) == 1 else None


def _recorded_routing_condition(record: dict[str, Any]) -> tuple[str | None, str | None]:
    """Attribute a recorded v2 selection, without reopening its authorities.

    This checks the condition-bearing joins in captured metadata. It does not
    verify the whole registration, its historical implementation, execution or
    scientific eligibility. In particular, current installed descriptor hashes
    must not replace the historical ones in a reporting operation (#4511).
    """
    import hashlib
    import json
    import math
    from data_sheets_schema.api_runner import CONDITION_AXES, SOURCE_HEADING_CONDITIONS

    prompts = record.get("prompts")
    request = prompts.get("request") if isinstance(prompts, dict) else None
    spec = request.get("spec") if isinstance(request, dict) else None
    shared = record.get("shared_generation")
    run = record.get("run")
    route_claim = (isinstance(run, dict) and type(run.get("condition")) is str
                   and run["condition"] in SOURCE_HEADING_CONDITIONS)
    if not ((isinstance(spec, dict) and (spec.get("shared_generation_version") == 2
                                        or (type(spec.get("condition")) is str
                                            and spec["condition"] in SOURCE_HEADING_CONDITIONS)))
            or (isinstance(shared, dict) and shared.get("protocol") == "shared_generation_v2")
            or (route_claim and ((isinstance(prompts, dict) and "request" in prompts)
                                 or "shared_generation" in record))):
        return None, None

    def require(ok, message):
        if not ok:
            raise ValueError(message)

    def distinct(pairs):
        value = {}
        for key, item in pairs:
            require(key not in value, "duplicate recorded registration key")
            value[key] = item
        return value

    def nonfinite(value):
        raise ValueError("nonfinite recorded registration value")

    def finite_float(text):
        value = float(text)
        require(math.isfinite(value), "nonfinite recorded registration value")
        return value

    def pinned_json(pin):
        require(type(pin) is dict and set(pin) == {"raw_json", "sha256"},
                "recorded registration requires raw JSON and SHA256")
        require(type(pin["raw_json"]) is str and len(pin["raw_json"]) <= 2_000_000,
                "recorded registration exceeds its text bound")
        raw = pin["raw_json"].encode("utf-8")
        require(0 < len(raw) <= 2_000_000, "recorded registration exceeds its byte bound")
        require(type(pin["sha256"]) is str and hashlib.sha256(raw).hexdigest() == pin["sha256"],
                "recorded registration SHA256 differs from its raw JSON")
        value = json.loads(raw, object_pairs_hook=distinct, parse_constant=nonfinite,
                           parse_float=finite_float)
        require(type(value) is dict, "recorded registration is not an object")
        pending, nodes = [(value, 0)], 0
        while pending:
            item, depth = pending.pop()
            nodes += 1
            require(depth <= 100 and nodes <= 100_000,
                    "recorded registration exceeds its depth or node bound")
            if type(item) is dict:
                pending.extend((child, depth + 1) for child in item.values())
            elif type(item) is list:
                pending.extend((child, depth + 1) for child in item)
        return value

    def exact_int(value, expected):
        return type(value) is int and value == expected

    try:
        require(type(spec) is dict, "selected routing lacks its recorded request specification")
        condition = spec.get("condition")
        require(type(condition) is str and condition in SOURCE_HEADING_CONDITIONS,
                "recorded request does not name a supported routing condition")
        require(all(exact_int(spec.get(key), expected) for key, expected in (
            ("shared_generation_version", 2), ("render_version", 27),
            ("api_playbook_version", 3), ("receipt_completion_version", 3)))
            and spec.get("runtime") == "Claude API (direct)",
            "recorded request differs from the selected API routing tuple")
        pin = spec.get("shared_generation_registration")
        registration = pinned_json(pin)
        require(registration.get("format") == "shared_generation_registration_v2",
                "recorded routing registration has a different format")
        selected = registration.get("selection")
        require(type(selected) is dict, "recorded routing selection is missing")
        require(all(exact_int(selected.get(key), expected) for key, expected in (
            ("version", 2), ("renderer", 27), ("api_playbook_version", 3),
            ("receipt_completion_version", 3)))
            and selected.get("protocol") == "shared_generation_v2"
            and selected.get("runtime") == spec["runtime"]
            and selected.get("condition") == condition,
            "recorded descriptor and request routing selection disagree")
        assets = selected.get("assets")
        require(type(assets) is dict and assets
                and all(type(key) is str and type(value) is str
                        and re.fullmatch(r"[0-9a-f]{64}", value) for key, value in assets.items())
                and spec.get("shared_generation_assets") == assets,
                "recorded descriptor and request asset identities disagree")
        require(spec.get("api_playbook_sha256") == assets.get("src/download/prompts/api_playbook_v3.md")
                and type(spec.get("api_playbook_sha256")) is str
                and spec.get("receipt_completion_policy_sha256")
                == assets.get("src/download/prompts/receipt_completion_runtime_v3.md")
                and type(spec.get("receipt_completion_policy_sha256")) is str,
                "recorded request policy identities differ from the descriptor")
        routing = registration.get("routing")
        require(type(routing) is dict and routing.get("mode") == CONDITION_AXES[condition]["routing"],
                "recorded routing mode and condition disagree")
        run, registered_run = record.get("run"), registration.get("run")
        require(type(run) is dict and type(registered_run) is dict
                and set(registered_run) == {"project", "arm", "method", "label"}
                and all(type(value) is str and value and run.get(key) == value
                        for key, value in registered_run.items()),
                "recorded routing registration belongs to a different run")
        require(type(spec.get("arm")) is str and spec["arm"] == registered_run["arm"],
                "recorded request and routing registration arms disagree")
        receipt = pinned_json(spec.get("receipt_completion_registration"))
        require(receipt.get("format") == "receipt_completion_registration_v3"
                and receipt.get("condition") == condition
                and receipt.get("runtime_policy_sha256") == spec["receipt_completion_policy_sha256"]
                and json.dumps(receipt, sort_keys=True, allow_nan=False)
                == json.dumps(registration.get("receipt"), sort_keys=True, allow_nan=False),
                "recorded receipt and routing registration disagree")
        if "shared_generation" in record:
            require(type(shared) is dict and shared.get("protocol") == "shared_generation_v2"
                    and type(run.get("generation_id")) is str and bool(run["generation_id"])
                    and shared.get("generation_id") == run["generation_id"],
                    "recorded routing summary belongs to a different generation")
            authority = shared.get("authority")
            require(type(authority) is dict and authority.get("registration") == pin,
                    "recorded routing authority differs from the request registration")
            admission = shared.get("routing")
            if "routing" in shared:
                require(type(admission) is dict and admission.get("generation_id") == run["generation_id"]
                        and admission.get("registration_sha256") == pin["sha256"],
                        "recorded routing admissions name a different registration or generation")
        return condition, None
    except (ValueError, TypeError, UnicodeError, RecursionError) as exc:
        return None, str(exc)


def condition_contradiction(record: dict[str, Any], label: str) -> dict[str, Any] | None:
    """A record whose `run.condition` is contradicted by the evidence the
    record itself carries (#1094): the prompt file it hashed (the bytes it
    consumed — the strong comparison, the one #420 is about) or its label
    (the weak one), or a condition the registry does not know. None where
    the record states no condition (records before #1094) or nothing
    disagrees. The finding names which source disagreed."""
    run = record.get("run") if isinstance(record, dict) else None
    if not isinstance(run, dict):
        return None
    stated = run.get("condition")
    if not isinstance(stated, str) or not stated.strip():
        return None
    from data_sheets_schema.api_runner import CONDITION_PROMPTS, SOURCE_HEADING_CONDITIONS
    files = ((record.get("prompts") or {}).get("files") or (record.get("prompts") or {}).get("paths") or []) \
        if isinstance(record.get("prompts"), dict) else []
    by_prompt = condition_from_prompt_paths(f.get("path", "") if isinstance(f, dict) else str(f) for f in files)
    by_label = condition_from_label(label)
    by_selection, selection_problem = _recorded_routing_condition(record)
    disagree = {}
    if stated not in CONDITION_PROMPTS:
        disagree["registry"] = "not a registered condition"
    if selection_problem:
        disagree["selected routing"] = selection_problem
    elif by_selection and by_selection != stated:
        disagree["selected routing"] = by_selection
    if by_prompt and by_prompt != stated and not (
            stated in SOURCE_HEADING_CONDITIONS and by_prompt == "generic_v10"):
        disagree["hashed prompt"] = by_prompt
    if by_label and by_label != stated:
        disagree["label"] = by_label
    if not disagree:
        return None
    # A declared label mismatch (--allow-condition-mismatch) is reported, not
    # failed: the label is the weakest source and the runner said so on
    # purpose. A hashed-prompt or registry disagreement stays fatal.
    declared = bool(run.get("condition_mismatch_allowed")) and set(disagree) == {"label"}
    return {"record": stated, "disagrees_with": disagree, "declared": declared,
            "prompt_condition": by_prompt, "label_condition": by_label,
            "basis": str(run.get("condition_basis") or "")}


def condition_unfalsifiable(record: dict[str, Any], label: str) -> bool:
    """A stated condition that neither the hashed prompt nor the label can
    check (#1094 review, S5): reported, never failed — visible rather than
    silently unfalsifiable."""
    run = record.get("run") if isinstance(record, dict) else None
    if not isinstance(run, dict) or not run.get("condition"):
        return False
    files = ((record.get("prompts") or {}).get("files") or (record.get("prompts") or {}).get("paths") or []) \
        if isinstance(record.get("prompts"), dict) else []
    by_prompt = condition_from_prompt_paths(f.get("path", "") if isinstance(f, dict) else str(f) for f in files)
    from data_sheets_schema.api_runner import SOURCE_HEADING_CONDITIONS
    if type(run["condition"]) is str and run["condition"] in SOURCE_HEADING_CONDITIONS:
        selected, problem = _recorded_routing_condition(record)
        # The base filename alone cannot attest the registered routing choice.
        # Invalid supplied evidence is a contradiction, not a positive match.
        return selected is None and problem is None
    return by_prompt is None and condition_from_label(label) is None


def prompt_condition_mismatch(method: str, label: str, project: str,
                              concat_dir: Path = CONCAT_DIR) -> str | None:
    """Whether its label and recorded condition evidence name the same condition.

    The 2026-08-07 sweep is labelled `generic-v3` and hashes
    `d4d_generic_arm_prompt.md`, which is v1 (#420). v3 adds seven decision
    rules over v1, so the two are different conditions and the label is the
    only place the v3 claim exists — an assertion by whoever typed it.

    Returns a description when they disagree, None when they agree or when
    either cannot be determined. Silence on "cannot determine" is deliberate:
    labels predating the convention name no condition, and failing them would
    punish records for a rule that postdates them.
    """
    claimed = condition_from_label(label)
    recorded = condition_of(method, label, project, concat_dir)
    if not claimed or not recorded or claimed == recorded:
        return None
    from data_sheets_schema.api_runner import CONDITION_PROMPTS, SOURCE_HEADING_CONDITIONS
    if recorded in SOURCE_HEADING_CONDITIONS:
        return (f"label claims {claimed!r} but the captured routing selection is "
                f"{recorded!r}; the two are different conditions")
    return (f"label claims {claimed!r} but the hashed prompt is "
            f"{recorded!r} ({CONDITION_PROMPTS[recorded].name}); "
            "the two are different conditions")


def condition_of(method: str, label: str, project: str,
                 concat_dir: Path = CONCAT_DIR) -> str | None:
    """Read the historical condition attribution from recorded evidence.

    A routed condition needs consistent captured selection metadata; its shared
    base prompt cannot distinguish it. This attribution is separate from the
    contradiction gate, which also compares the run claim and base prompt.
    Legacy conditions retain their prompt-file inference.
    """
    import yaml as _yaml
    from data_sheets_schema.provenance import record_path_for
    p = record_path_for(project, method, label, concat_dir)
    if not p.exists():
        return None
    data = _cached_yaml(p) or {}
    if isinstance(data, dict):
        selected, problem = _recorded_routing_condition(data)
        if selected is not None or problem is not None:
            return selected
        from data_sheets_schema.api_runner import SOURCE_HEADING_CONDITIONS
        run = data.get("run")
        if (isinstance(run, dict) and type(run.get("condition")) is str
                and run["condition"] in SOURCE_HEADING_CONDITIONS):
            return None
    paths = ((data.get("prompts") or {}).get("files")
             or (data.get("prompts") or {}).get("paths") or [])
    # Entries are mappings — `{"path": ..., "sha256": ...}` — not bare strings.
    # Stringifying the mapping happens to contain the path, which is why the
    # previous version worked, but it also drags every other value into the
    # match. Read the field.
    return condition_from_prompt_paths(x.get("path", "") if isinstance(x, dict) else str(x)
                                       for x in paths)


def condition_from_prompt_paths(paths) -> str | None:
    """The condition whose prompt file is among `paths` — the bytes a run
    hashed, which is stronger evidence than its label (#420, #1094)."""
    joined = " ".join(str(x) for x in paths)
    if not joined.strip():
        return None
    # Derived from the registry rather than restated. A hardcoded chain knew
    # only v1, v2 and tuned, so every v3 and v4 run fell through it and returned
    # None — silently, and on the rerun path (#340). `cli/api.py` carries the
    # same lesson from when the condition list was written out three times and
    # left `generic_v2` unreachable.
    from data_sheets_schema.api_runner import CONDITION_PROMPTS, TUNED_PROMPT

    # `tuned` shares v1's generic file and is identified by its own block
    # appearing alongside, so it has to be tested before the generic bases.
    if TUNED_PROMPT.name in joined:
        return "tuned"

    # Longest filename first: `d4d_generic_arm_prompt.md` is not a substring of
    # `..._v2.md`, but ordering by length keeps that true if a future version is
    # ever named in a way that makes it one.
    for condition, path in sorted(CONDITION_PROMPTS.items(),
                                  key=lambda kv: -len(kv[1].name)):
        if condition == "tuned":
            continue
        if path.name in joined:
            return condition
    return None


def arm_delta(baseline_method: str, arm_method: str, project: str,
              config: str, replicates: list[str],
              concat_dir: Path = CONCAT_DIR,
              require_live: bool = False) -> dict:
    """Paired per-replicate delta between two arms, completeness-gated.

    Use this rather than reading record paths directly. Ad-hoc analysis that
    globs the filesystem will happily read a run whose phases 3-4 are still
    executing; twice during the 2026-07-27 series that produced a wrong number
    (a spurious +12 and a spurious -14). The gate belongs in the analysis path,
    not only in the CLI.
    """
    def _ok(method: str, r: str) -> bool:
        label = f"{config}_{r}"
        if not is_complete(method, label, project, concat_dir):
            return False
        # A delta between a valid record and a broken one measures the breakage,
        # not the arm. Excluded here for the same reason incomplete runs are.
        if validation_status(method, label, project, concat_dir) == INVALID:
            return False
        # See compare(): off by default, because on this corpus a hard gate
        # removes the tuned arm and every non-Claude model. Reported either way.
        return not require_live or record_mode(
            method, label, project, concat_dir) == "live"

    usable = [r for r in replicates
              if _ok(baseline_method, r) and _ok(arm_method, r)]
    skipped = [r for r in replicates if r not in usable]
    not_live = [
        r for r in replicates
        if "live" not in {
            record_mode(baseline_method, f"{config}_{r}", project, concat_dir),
            record_mode(arm_method, f"{config}_{r}", project, concat_dir)}]
    unverified = [
        r for r in usable
        if {UNVERIFIED, STALE} & {
            validation_status(baseline_method, f"{config}_{r}", project, concat_dir),
            validation_status(arm_method, f"{config}_{r}", project, concat_dir)}]

    deltas, base_sets, arm_sets = {}, [], []
    for r in usable:
        label = f"{config}_{r}"
        b = slots(record_path(baseline_method, label, project, concat_dir))
        a = slots(record_path(arm_method, label, project, concat_dir))
        deltas[r] = len(a) - len(b)
        base_sets.append(b)
        arm_sets.append(a)

    noise = None
    if len(usable) >= 2:
        # Noise across ALL replicates, not just the first two. A slot counts as
        # varying if it is absent from any run, so this grows with replicate
        # count — the pairwise figure understates it and the two must never be
        # compared with each other.
        def spread(sets):
            return len(set.union(*sets) - set.intersection(*sets))
        noise = max(spread(base_sets), spread(arm_sets))

    verdict = "insufficient replicates"
    if noise is not None and deltas:
        smallest = min(deltas.values())
        verdict = ("real" if smallest > noise
                   else "marginal" if smallest > noise / 2
                   else "not resolvable")

    return {"project": project, "deltas": deltas, "noise": noise,
            "reconstructed": not_live, "all_live": not not_live,
            "verdict": verdict, "skipped_incomplete": skipped,
            "unverified": unverified,
            "all_verified": not unverified}


def needs_replicate_label(runs: list[Run]) -> list[Run]:
    """Model-based runs whose label lacks an r{N} suffix."""
    return [r for r in runs if not r.deterministic and r.replicate is None]


# Archive rather than delete. A run whose provenance was reconstructed is not
# worthless — it is a real generation whose conditions were recovered after the
# fact — so removing it from analysis must not destroy it. ATTIC is the existing
# convention for superseded data (see data/ATTIC/README.md).
ATTIC = Path("data/ATTIC")


def archive_runs(labels: list[str], *, reason: str,
                 projects: list[str] | None = None,
                 concat_dir: Path = CONCAT_DIR,
                 attic: Path = ATTIC,
                 archive_name: str = "d4d_concatenated_archived",
                 dry_run: bool = True,
                 allow_partial_labels: bool = False) -> dict:
    """Move runs out of discovery, preserving their layout.

    `discover()` walks `concat_dir`, so a move to ATTIC removes a run from every
    analysis without any code needing to know about it — archival and exclusion
    are the same operation.

    Operates on **files**, not directories, so whole-label and per-project
    archiving are the same code path. ``projects`` narrows the move to records
    whose filenames carry those project prefixes; without it every file under a
    matching label directory moves.

    Per-project archiving is what a mixed label needs.
    `2026-07-28_claude-opus-5-crateonly` holds CHORUS and VOICE *live* alongside
    CM4AI *partial*; archiving by label would move six placeable records out with
    three unplaceable ones. Naming the project moves only CM4AI's records and
    leaves the label otherwise intact.

    The relative path under `concat_dir` is preserved exactly beneath the archive
    directory, so restoring is the same move reversed rather than a
    reconstruction. When a whole label moves, its `{method}` and `{method}_core`
    directories travel together: separating a full record from its core and
    reconciliation report would leave a run `is_complete()` reports as unfinished
    forever.
    """
    concat_dir = _corpus_dir(concat_dir)
    from data_sheets_schema.corpus import anchored
    attic = anchored(attic) if attic == ATTIC else attic
    wanted = set(projects or [])

    def _files_for(label_dir: Path) -> list[Path]:
        files = [f for f in sorted(label_dir.rglob("*")) if f.is_file()]
        if not wanted:
            return files
        return [f for f in files
                if any(f.name.startswith(f"{proj}_") for proj in wanted)]

    # A label is not a unit of attestation — one run directory holds several
    # projects and they can differ. Checked only when moving whole labels; naming
    # the projects is the precise alternative, so it needs no such guard.
    if not wanted:
        collateral: dict[str, list[str]] = {}
        for label in labels:
            keep = [f"{run.method}/{label}/{proj}"
                    for run in discover(concat_dir) if run.label == label
                    and not run.is_core and not run.deterministic
                    for proj in run.projects
                    if attestation(run.method, label, proj, concat_dir)
                    in (LIVE, ATTESTED)]
            if keep:
                collateral[label] = keep
        if collateral and not allow_partial_labels:
            detail = "; ".join(
                f"{lab} would also move {len(v)} placeable record(s)"
                for lab, v in sorted(collateral.items()))
            raise ValueError(
                "refusing to archive labels whose projects do not agree: "
                + detail + ". A label is not a unit of attestation — archiving "
                "it moves every project it holds. Pass projects=[...] to move "
                "only the unplaceable ones, or allow_partial_labels=True to "
                "accept the collateral.")

    moved: list[tuple[Path, Path]] = []
    for method_dir in sorted(p for p in concat_dir.iterdir() if p.is_dir()):
        for label_dir in sorted(p for p in method_dir.iterdir() if p.is_dir()):
            if label_dir.name not in labels:
                continue
            for f in _files_for(label_dir):
                rel = f.relative_to(concat_dir)
                moved.append((f, attic / archive_name / rel))

    collisions = [str(d) for _, d in moved if d.exists()]
    if collisions and not dry_run:
        raise FileExistsError(
            "refusing to archive over existing archive entries: "
            + ", ".join(collisions[:5]))

    # Reported in both modes, so a dry run previews the whole effect. Moving one
    # project out of a shared label leaves the directory; moving every project
    # removes it. Those are materially different outcomes and a preview that
    # showed only the file moves presented them identically.
    emptied = _would_empty(moved, concat_dir)

    if not dry_run and moved:
        for src, dest in moved:
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(dest))
        _prune(emptied)
        _write_archive_note(attic / archive_name, moved, reason)

    return {"archive": str(attic / archive_name),
            "count": len(moved),
            "labels": sorted(labels),
            "projects": sorted(wanted) or None,
            "collisions": collisions,
            "would_empty": [str(d) for d in emptied],
            # An empty selection is reported rather than treated as success: a
            # mistyped project name otherwise archives nothing and leaves a note
            # claiming otherwise.
            "matched_nothing": not moved,
            "moved": [(str(a), str(b)) for a, b in moved],
            "dry_run": dry_run}


def restore_runs(labels: list[str], *,
                 projects: list[str] | None = None,
                 concat_dir: Path = CONCAT_DIR,
                 attic: Path = ATTIC,
                 archive_name: str = "d4d_concatenated_archived",
                 dry_run: bool = True) -> dict:
    """Move archived records back into discovery — the exact inverse of archiving."""
    concat_dir = _corpus_dir(concat_dir)
    from data_sheets_schema.corpus import anchored
    attic = anchored(attic) if attic == ATTIC else attic
    root = attic / archive_name
    wanted = set(projects or [])
    moved: list[tuple[Path, Path]] = []
    if root.exists():
        for f in sorted(root.rglob("*")):
            if not f.is_file() or f.name == "README.md":
                continue
            rel = f.relative_to(root)
            label = rel.parts[1] if len(rel.parts) > 1 else ""
            if labels and label not in labels:
                continue
            if wanted and not any(f.name.startswith(f"{proj}_")
                                  for proj in wanted):
                continue
            moved.append((f, concat_dir / rel))

    # shutil.move puts a source *inside* an existing destination directory
    # rather than failing; for files it would overwrite. Either way a record
    # regenerated while its predecessor sat in ATTIC would be silently replaced
    # or hidden, with the command reporting success.
    collisions = [str(d) for _, d in moved if d.exists()]
    if collisions and not dry_run:
        raise FileExistsError(
            "refusing to restore over existing records: "
            + ", ".join(collisions[:5])
            + ". Move or remove them first; restoring would overwrite a record "
              "that was regenerated while this one was archived.")

    emptied = _would_empty(moved, root)
    if not dry_run and moved:
        for src, dest in moved:
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(dest))
        _prune(emptied)
    return {"count": len(moved),
            "would_empty": [str(d) for d in emptied],
            "matched_nothing": not moved,
            "collisions": collisions,
            "moved": [(str(a), str(b)) for a, b in moved],
            "dry_run": dry_run}


def _would_empty(moved: list[tuple[Path, Path]], root: Path) -> list[Path]:
    """Directories the move would leave empty, deepest first.

    Scoped to the parents of the files that moved. Pruning the whole corpus root
    instead deleted empty directories the operation never touched — a directory
    someone created ahead of a run would vanish because an unrelated archive
    happened to run, and the resulting corpus depended on what else was empty at
    the time.
    """
    leaving: dict[Path, set[Path]] = {}
    for src, _ in moved:
        leaving.setdefault(src.parent, set()).add(src)

    doomed: list[Path] = []
    for d, going in leaving.items():
        cur = d
        while cur != root and root in cur.parents or cur == d:
            if not cur.exists():
                break
            remaining = [f for f in cur.rglob("*")
                         if f.is_file() and f not in going
                         and not any(str(f).startswith(str(x)) for x in doomed)]
            if remaining:
                break
            doomed.append(cur)
            cur = cur.parent
            if cur == root:
                break
    return sorted(set(doomed), key=lambda p: len(p.parts), reverse=True)


def _prune(dirs: list[Path]) -> None:
    """Remove the named directories, deepest first, if empty."""
    for d in sorted(dirs, key=lambda p: len(p.parts), reverse=True):
        if d.exists():
            try:
                next(d.iterdir())
            except StopIteration:
                d.rmdir()


_ARCHIVE_PREAMBLE = (
    "# Archived runs\n"
    "\nReal generations, moved out of `data/d4d_concatenated/` so `discover()`"
    "\nno longer finds them. Nothing was deleted, and the layout is preserved,"
    "\nso restoring is the same move reversed:\n"
    "\n```bash\nd4d runs restore --label <LABEL> --execute\n```\n"
    "\nOne section per archiving run, appended in order. The reason is a claim"
    "\nabout the runs it names and only about those, so the sections are kept"
    "\nseparate rather than merged into a running total.\n"
)


def _write_archive_note(root: Path, moved: list[tuple[Path, Path]],
                        reason: str) -> None:
    """Say why these runs were archived, at the place they were archived to.

    Without it an ATTIC directory is indistinguishable from abandoned output,
    and the reason for archiving — which is a claim about the runs — is exactly
    what a later reader needs and cannot reconstruct.

    Appends. This used to `write_text` the whole file, so every archiving run
    silently destroyed the record of the one before it: four invocations under
    #408 left a README describing only the fourth, and the rationale for the
    2026-04 and 2026-07-23 series — the thing the file exists to carry — was
    gone. A note that documents only the most recent write is worse than none,
    because it reads as complete.
    """
    from datetime import date

    def _run_dir(dest: Path) -> Path:
        try:
            parts = dest.relative_to(root).parts
            if len(parts) >= 2:
                return root / parts[0] / parts[1]
        except ValueError:
            pass
        return dest.parent

    dirs = sorted({_run_dir(dest) for _, dest in moved})
    heading = (f"{len(moved)} file(s) in {len(dirs)} run "
               f"director{'y' if len(dirs) == 1 else 'ies'}")
    section = [f"\n## Archived {date.today().isoformat()} — {heading}\n",
               f"\n{reason}\n\n"]
    for _, dest in sorted(moved, key=lambda t: str(t[1])):
        # Relative to the archive root, not just the last two segments: the
        # method directory is what distinguishes `claudecode_agent` from
        # `claudecode_agent_core`, and both hold the same label.
        try:
            shown = dest.relative_to(root)
        except ValueError:
            shown = Path(dest.parent.name) / dest.name
        section.append(f"- `{shown}`\n")

    root.mkdir(parents=True, exist_ok=True)
    path = root / "README.md"
    existing = path.read_text(encoding="utf-8") if path.exists() else ""
    if not existing.strip():
        existing = _ARCHIVE_PREAMBLE
    path.write_text(existing.rstrip("\n") + "\n" + "".join(section),
                    encoding="utf-8")


def _note_recorded_prompt(path, sha256, paths: set[str], seen: list) -> None:
    """Add one recorded prompt file's registry key and pin status for
    `canonical_prompt_status` (issues 7057 and 7123). A `~/…` spelling
    expands through `provenance.recorded_input_path` before the lookup. One
    this process cannot expand is looked up nowhere, so no key is anchored
    for it under the working directory: it stands as written and reads
    `unpinned`, naming why."""
    from data_sheets_schema import prompt_registry as _pr
    from data_sheets_schema.provenance import UNEXPANDABLE_HOME_INPUT, recorded_input_path
    declared = recorded_input_path(path)
    if declared is None:
        paths.add(str(path))
        seen.append((_pr.UNPINNED, f"{path} {UNEXPANDABLE_HOME_INPUT}, so no pin was looked up for it"))
        return
    paths.add(_pr.normalise(declared))
    seen.append(_pr.status_of_hash(declared, sha256))


def _unresolved_input_cause(declared) -> str:
    """Why `resolve_record_input` named no file for a recorded input (issue
    7128): a `~/…` spelling this process cannot expand, else a relative path
    whose record owner is unknown."""
    from data_sheets_schema.provenance import UNEXPANDABLE_HOME_INPUT, is_home_relative
    return (f"the home-relative spelling {UNEXPANDABLE_HOME_INPUT}" if is_home_relative(declared)
            else "record owner is unknown")
