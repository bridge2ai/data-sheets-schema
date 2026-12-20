"""Provenance commands for the D4D CLI."""

from __future__ import annotations

import functools
from dataclasses import dataclass

import os
import click

from data_sheets_schema.corpus import anchored as _corpus_path

from data_sheets_schema.cli.api import ARMS as _ARMS
from data_sheets_schema.provenance import SOURCE_MANIFEST as SOURCE_MANIFEST_DEFAULT
from pathlib import Path

#: The effort ladder, duplicated here so the CLI keeps its lazy imports and
#: does not pull in `provenance` just to build a decorator. It is the same
#: vocabulary `_effort_from_route` matches routes against, and
#: `test_effort_ladder_matches_the_recorder` fails if the two drift apart.
EFFORT_CHOICES = ("minimal", "low", "medium", "high", "xhigh", "max")


@click.group()
def provenance():
    """Generation provenance records — live capture and retroactive backfill."""
    pass


#: The names a phase log may carry: the API runtime's phases (the six
#: generation phases, the repair phases, the post-repair report rewrite) and
#: the agentic playbook's own names — which are NOT a subset by name. The
#: first version of this check assumed they were and refused every name the
#: playbook itself instructs (`d4d-full-core.md` says --phase generate_full /
#: generate_core / source_audit / reconcile), which would have broken the
#: next agentic run's completion criterion — the #672 review read the
#: template this comment's author had not.
AGENTIC_PHASES = frozenset({"generate_full", "generate_core", "derive_core",
                            "source_audit", "reconcile", "repair"})
# `derive_core`: the core produced by `d4d derive core` from the audited full
# (#694) — a deterministic step, recorded as a phase so the log says the core
# was derived and not generated. `generate_core` stays for pre-#694 runs.
# `repair` is the agentic analogue of the API pipeline's repair_full +
# repair_core rounds: one phase covering both records, whose fix-validate
# loop may iterate (`iterations` counts those loops). `report` and
# `report_after_repair` need no entry here — _known_phases() already carries
# them (`report` from api_runner.PHASES, `report_after_repair` from the
# repair-name set below), so both runtimes may record them.


# What the orchestrator can honestly observe about a phase-subagent it ran:
# the runner reports total tokens, tool-use count and wall duration when the
# agent completes. Aggregate only — no input/output split, not billing-grade —
# so the shape is deliberately different from api_usage and never merges with
# it. The subagent itself must not estimate these (#400); only the launcher
# that observed them may record them.
_OBSERVED_FIELDS = frozenset({"total_tokens", "tool_uses", "duration_ms",
                              "bundle_lines_read", "bundle_lines_total",
                              "receipt_chunks_total", "receipt_chunks_unopened"})
#: Run level only (#1000/#1012): the transcript's reasoning measure is one
#: number per run, like the rest of `run_observed`; a per-phase `observed`
#: block must not carry `output_tokens`, which the basis says no phase can
#: report.
_RUN_OBSERVED_FIELDS = _OBSERVED_FIELDS | frozenset({
    "assistant_turns", "output_tokens", "thinking_blocks", "thinking_text_chars",
    "visible_text_chars", "tool_input_chars", "reasoning_tokens_estimate",
    "thinking_tokens", "turns_with_thinking_tokens",
    # #1931/#1933: how many invocations' totals came from the runtime's own
    # terminal result rather than per-message snapshots, and how many
    # assistant/user events were malformed — an observation carrying the
    # latter is refused by every writer below (#1934).
    "usage_from_terminal_result", "terminal_results_excluded_by_cut", "malformed_message_events",
    "overlapping_evidence", "thinking_from_terminal_results", "terminal_results_without_usage",
    # #5047: how many invocations' per-message output is a truncated
    # streaming snapshot, so the reasoning measure is a lower bound.
    "invocations_snapshot_lower_bound"})
#: Accounting metadata the observer writes beside the reasoning keys (#1947):
#: how many sessions' totals are the runtime's own terminal result, and how
#: many such results the cut excluded. An extension carries them with the
#: values they qualify.
_ACCOUNTING_KEYS = frozenset({"usage_from_terminal_result", "terminal_results_excluded_by_cut",
                              "thinking_from_terminal_results", "terminal_results_without_usage",
                              "invocations_snapshot_lower_bound"})
# receipt_chunks_total / receipt_chunks_unopened (#709): of the chunks the
# coverage receipt marks reviewed, how many the transcript shows no file-tool
# window over. The receipt is the agent's claim and the windows are the
# observation; a reviewed-but-unopened chunk is the laziness the receipt
# exists to make deliberate rather than easy.
# bundle_lines_read / bundle_lines_total: how much of the declared bundle the
# run actually opened through its file-reading tool, as the union of its read
# windows over the bundle's line count (#700). The API path has the whole
# bundle in context on every call; the agentic path reads it piecewise, and
# an unread window is indistinguishable in the record from "the bundle does
# not support it" unless this is recorded. scripts/agentic_observed.py
# computes both from the runner's transcript.

# api_usage fields no agentic phase may carry: a phase log that looks
# comparable to the API path's accounting and is not would be worse than the
# gap it fills (#400).
_API_ONLY_PHASE_FIELDS = frozenset({"seconds", "input_tokens",
                                    "output_tokens", "stop_reason"})

# Every key a --phase object may carry. A whitelist, not a blacklist: any
# other key is refused, because a key the parser drops makes the record
# differ silently from what the caller typed ("a malformed value raises
# rather than being dropped", above), and a key it passes through enters the
# record unvalidated (#681 review).
_PHASE_KEYS = frozenset({"name", "completed", "iterations", "artifacts",
                         "notes", "ordinal", "observed"})


def _known_phases() -> frozenset[str]:
    from data_sheets_schema.api_runner import PHASES
    return frozenset(PHASES) | {"repair_full", "repair_core",
                                "report_after_repair", "full_readdress",
                                "report_regate"} | AGENTIC_PHASES


def _recorded_receipt_origin(path: Path):
    """The `receipts.origin` a record on disk carries, or None (#2933): read
    before a re-record rewrites the file, because no recorder can read the
    transcript it was measured from again."""
    import yaml as _yaml

    from data_sheets_schema.backfill_checks import _split_header
    try:
        data = _yaml.safe_load(_split_header(path.read_text(encoding="utf-8"))[1]) if path.exists() else None
    except (OSError, UnicodeDecodeError, _yaml.YAMLError):
        return None
    receipts = data.get("receipts") if isinstance(data, dict) else None
    return receipts.get("origin") if isinstance(receipts, dict) else None


def _inline_checks(path: Path, *, origin_prior=None) -> None:
    """Write the four deterministic check blocks into a just-written record.

    The API runner computes pair consistency, report claims, grounding and
    form in-process; this recorder did not, so every agentic record depended
    on a separate `backfill-checks --execute` the playbook never named (#687)
    and a launcher that forgot it shipped records without the metrics the
    canary gate reads. Computed here from the same functions, marked as
    recorded by this command rather than by a retroactive backfill. A failure
    to compute is reported on stdout with exit 0 and does not un-write the
    record: a record without its check blocks is recoverable by backfill; a
    run without a record is not. Downstream, the canary gate reads
    report_claims and refuses a record that lacks it, so the gap cannot pass
    silently into a fan-out. The one exception is an artifact that does not
    parse, which is re-raised. `origin_prior` is the receipt origin the
    record carried before a re-record rewrote it (#2933).
    """
    import yaml as _yaml

    from data_sheets_schema import backfill_checks as bc
    try:
        blocks = bc.compute(path, origin_prior=origin_prior, recognize_no_removals_sentinel=True)
    except _yaml.YAMLError:
        # An artifact that does not parse is a run failure, not a checks
        # failure; hiding it behind a ⚠️ would let a launcher ship it.
        raise
    except Exception as exc:  # noqa: BLE001 — reported on stdout, exit 0
        click.echo(f"  ⚠️  deterministic checks not computed ({exc}); the "
                   "record stands — run `d4d provenance backfill-checks "
                   "--execute` once the cause is fixed")
        return
    for block in blocks.values():
        if isinstance(block, dict):
            block["recorded_by"] = "d4d provenance record"
    bc.apply(path, blocks, overwrite=True)
    click.echo("  " + bc.summarise(blocks))


def _CONDITIONS_FOR_RECORD() -> list[str]:
    """The registry's names, so a typo (`generic-v9`) is refused at the
    keystroke rather than recorded and failed by `runs check` (#1130 round 2)."""
    from data_sheets_schema.api_runner import CONDITION_PROMPTS
    return list(CONDITION_PROMPTS)


def _require_corpus_root(command: str) -> None:
    """An implicit corpus target — a project's bundles, its chunk manifests,
    the trap inventory — is written under the checkout the corpus is
    anchored on (`chunking.corpus_root`). Only that directory may write it:
    a subdirectory would write above itself and a directory outside every
    checkout would write into the importing checkout without naming it
    (#1714, #1721). Explicit `--bundle`/`--output` paths are the caller's."""
    from data_sheets_schema.chunking import corpus_root
    _require_repo_root_cwd(command)
    root = corpus_root()
    if root is None:
        return
    try:
        here = Path.cwd().resolve()
    except OSError:
        here = None
    if here != root.resolve():
        raise click.ClickException(
            f"{command}: its implicit corpus targets are written under {root}, not {Path.cwd()}; "
            "run from that checkout root, or name every bundle explicitly (#1714)")


def _require_repo_root_cwd(command: str) -> None:
    """Refuse to record from a directory inside the checkout that is not its
    root (#672 review; narrowed by #1301).

    #659's resolution fix turned an outside-the-root recorder from a loud
    FileNotFoundError into a quietly degraded record: playbook hashes
    exists:false, a null manifest md5 with no unrecoverable entry, repo facts
    from whatever git repo the cwd happens to be in, and the record itself
    written under <cwd>/data/ where no check ever reads it — with a ✓ printed.
    A recorder that cannot see its inputs must say so, not improvise. The
    cwd-relative constants this codebase runs on make "the repo root" the
    only cwd a record can honestly be written from.
    """
    # Since #1301 the playbooks, schemas and prompts resolve from any
    # directory, and the record is written into the caller's own tree —
    # which is right for a user of the installed package and wrong for a
    # shell that wandered into a subdirectory of the checkout: that record
    # would land under <subdir>/data/ where no check reads it. Refuse
    # exactly that case.
    # Any checkout of this project, not only the one the code is imported
    # from (#1588): a worktree's subdirectory is as wrong a place as the
    # primary's.
    from data_sheets_schema.resources import ResourceRootError, checkout_at
    cwd = Path.cwd().resolve()
    try:
        root = checkout_at(cwd)
    except ResourceRootError as exc:
        raise click.ClickException(f"{command}: {exc}; a record cannot say whose resources it hashed (#1619)")
    if root is not None and cwd != root:
        raise click.ClickException(
            f"{command} must run from the data-sheets-schema repository root ({root}), "
            f"not a directory inside it: output paths resolve relative to the "
            f"working directory, and a record written from {cwd} would land "
            "where no check reads it. cd to the repo root and re-run.")


def _parse_phases(specs) -> list[dict]:
    """`--phase` values into phase dicts, in the order given (#562).

    Two forms, because the caller is sometimes a person and sometimes an agent
    writing a shell command: a bare name, or a JSON object for the cases where
    completion, iteration count or artifacts are worth stating.

    A malformed value raises rather than being dropped. A phase log missing one
    phase is worse than no phase log: it reads as a run that skipped a step.

    The name must be a phase the pipeline has (#642). This log is the agentic
    arm's *only* phase attestation — that runtime cannot observe its own calls
    (#400) — so before this check a typo (`recncile_full`) entered the record
    as an accomplished phase and nothing downstream could tell it from a real
    one. The API arm's phases are attested by the calls themselves, which is
    why the same laxity there would merely be untidy; here it was the whole
    record. Refused rather than marked: the caller is present and can fix a
    typo now, whereas a marked-dubious phase in the record helps nobody later.
    """
    import json

    known = _known_phases()
    out = []
    for raw in specs or ():
        text = str(raw).strip()
        if not text:
            continue
        if text.startswith("{"):
            try:
                obj = json.loads(text)
            except json.JSONDecodeError as exc:
                raise click.BadParameter(
                    f"--phase {text!r} is not valid JSON: {exc}") from exc
            if not isinstance(obj, dict) or not obj.get("name"):
                raise click.BadParameter(
                    f"--phase {text!r} must be an object with a 'name'")
            if obj["name"] not in known:
                raise click.BadParameter(
                    f"--phase name {obj['name']!r} is not a phase this "
                    f"pipeline has. Known: {', '.join(sorted(known))}")
            forbidden = _API_ONLY_PHASE_FIELDS & obj.keys()
            if forbidden:
                raise click.BadParameter(
                    f"--phase {obj['name']!r} carries "
                    f"{sorted(forbidden)}: these are api_usage fields this "
                    "runtime cannot measure (#400). Aggregate totals the "
                    "orchestrator observed go under 'observed', e.g. "
                    '{"name": "generate_full", '
                    '"observed": {"total_tokens": 48211}}, '
                    "which is deliberately not shaped like api_usage.")
            misplaced = _OBSERVED_FIELDS & obj.keys()
            if misplaced:
                raise click.BadParameter(
                    f"--phase {obj['name']!r} carries {sorted(misplaced)} at "
                    "the phase's top level; observed totals go under "
                    "'observed': {…}. Refused rather than moved, so the "
                    "record never differs from what was typed.")
            unknown = obj.keys() - _PHASE_KEYS
            if unknown:
                raise click.BadParameter(
                    f"--phase {obj['name']!r} carries unknown keys "
                    f"{sorted(unknown)}; allowed: {sorted(_PHASE_KEYS)}. "
                    "A dropped key would make the record differ silently "
                    "from what was typed, and an invented one would enter "
                    "the record unvalidated.")
            observed = obj.get("observed")
            if observed is not None:
                if (not isinstance(observed, dict) or not observed
                        or not set(observed) <= _OBSERVED_FIELDS):
                    raise click.BadParameter(
                        f"--phase {obj['name']!r} 'observed' must be a "
                        f"non-empty object with keys from "
                        f"{sorted(_OBSERVED_FIELDS)}")
                bad = {k: v for k, v in observed.items()
                       if not isinstance(v, int) or isinstance(v, bool)
                       or v < 0}
                if bad:
                    raise click.BadParameter(
                        f"--phase {obj['name']!r} 'observed' values must be "
                        f"non-negative integers as measured, got {bad}. "
                        "Coercion is refused: a truncated float or a "
                        "true-as-1 is a measurement the orchestrator did "
                        "not make, and no measurement is negative.")
            out.append(obj)
        else:
            if text not in known:
                raise click.BadParameter(
                    f"--phase {text!r} is not a phase this pipeline has. "
                    f"Known: {', '.join(sorted(known))}")
            out.append({"name": text, "completed": True})
    return out


def _generated_date(text: str) -> str | None:
    """The date in an instruction's `# Generated: YYYY-MM-DD` header, or None.
    The header is indented in the generic prompts' example blocks, so the
    pattern is the renderer's own (`api_runner._render`; #5049 review, F6)."""
    import re
    from datetime import date
    m = re.search(r"^\s*#\s*Generated:\s*(\d{4}-\d{2}-\d{2})\b", text, re.MULTILINE)
    if not m:
        return None
    try:
        date.fromisoformat(m.group(1))
    except ValueError:
        return None
    return m.group(1)


@provenance.command()
@click.option('--project', required=True)
@click.option('--method', required=True, help='e.g. claudecode_agent')
@click.option('--label', required=True, help='run label, e.g. 2026-07-27_claude-opus-5_rep1')
@click.option('--input-bundle', type=click.Path(), default=None)
@click.option('--prompt', 'prompts', multiple=True,
              type=click.Path(exists=True, dir_okay=False),
              help='Prompt file this run was launched with; may repeat. '
                   'Hashed into the record.')
@click.option('--prompt-text', 'prompt_text',
              type=click.Path(exists=True, dir_okay=False),
              help='The instruction as actually sent, e.g. from '
                   '`d4d api render-prompt --out`. Hashed as prompts.request. '
                   'The file is what an instruction was built from; this is '
                   'what it became.')
@click.option('--prompt-text-env', 'prompt_text_env', default=None, metavar='D4D_LAUNCH_INSTRUCTION',
              help='Read the --prompt-text path from the D4D_LAUNCH_INSTRUCTION environment '
                   'variable, so a prescribed command carries no shell expansion; Claude Code '
                   'refuses one under dontAsk (#2282). No other variable is read, and its value '
                   'is never printed. Exclusive with --prompt-text.')
@click.option('--condition', default=None, type=click.Choice(sorted(_CONDITIONS_FOR_RECORD())),
              help='Condition the instruction was rendered under. With --arm '
                   'and --runtime this reconstructs the render spec, so the '
                   'render gate can re-render and compare instead of reporting '
                   '`unverifiable` (#497).')
@click.option('--render-spec-json', default=None,
              help='Exact registered native renderer-9-or-newer specification as JSON. Requires --prompt-text; '
                   'the recorder must reproduce its exact bytes before writing provenance.')
@click.option('--render-spec-env', default=None,
              help='Read the exact registered specification from D4D_RENDER_SPEC. '
                   'Exclusive with --render-spec-json; the recorder reads the variable itself.')
@click.option('--render-spec-sha256', default=None,
              help='SHA-256 of the environment specification bytes, bound into the registered recorder line.')
@click.option('--arm', type=click.Choice(sorted(_ARMS)), default='baseline',
              show_default=True,
              help='Arm the instruction was rendered for. Expanded to the same '
                   'display name `render-prompt` substitutes, so the two '
                   'commands cannot disagree and the render gate cannot report '
                   'a false mismatch (#500).')
@click.option('--runtime', default=None,
              help='Runtime the instruction declared, e.g. "Claude Code".')
@click.option('--provider', default=None, help='Provider the spec declared.')
@click.option('--bundle-for-spec', 'bundle_for_spec', default=None,
              type=click.Path(),
              help='Spelling of the same input bundle used by the instruction; '
                   'must identify the same file as --input-bundle.')
@click.option('--reasoning-effort', 'reasoning_effort', default=None,
              type=click.Choice(EFFORT_CHOICES),
              help='Reasoning effort this run was launched at, where the '
                   'runtime does not expose it. Recorded as asserted, not '
                   'observed. Omit it rather than guessing: an absent effort '
                   'is reported as a gap, and "default" is not a value — the '
                   'choice list refuses it rather than trusting the reader '
                   '(#450), because `PLACEHOLDER_VALUES` in runs.py would '
                   'discard it downstream and the record and the analysis '
                   'would then disagree.')
@click.option('--phase', 'phase_specs', multiple=True,
              help='a phase this run performed, in order. Either a bare name '
                   '("reconcile") or a JSON object '
                   '(\'{"name":"reconcile","completed":true,"iterations":3}\'). '
                   'Repeat once per phase. Records what the API path records '
                   'as api_usage and the agentic path recorded nowhere (#562).')
@click.option('--phase-skipped', 'phases_skipped', multiple=True,
              help='a phase a resumed run did not repeat because its artifact '
                   'already existed and validated — the same field the API '
                   'path\'s resumed runs carry. Repeat once per skipped '
                   'phase; names are validated like --phase.')
@click.option('--profile', 'stated_profile', default=None,
              type=click.Choice(sorted(__import__("data_sheets_schema.profiles", fromlist=["PROFILES"]).PROFILES)),
              help='the profile the launch instruction was rendered under (the rendered `d4d provenance record` '
                   'line carries it); recorded with the basis `rendered instruction`, over what the manifest '
                   'or this process\'s environment would select (#1581)')
@click.option('--manifest', default=None,
              help='the source manifest this run selected: its `profile:` decides the digest '
                   'and, unless the output header declares its context unused, it is attested '
                   'as an input; default: the manifest selected by the resolved bundle and '
                   'output header; `none` for a run that selected no manifest (#621, #1461)')
@click.option('--chunk-manifest', type=click.Path(exists=True, dir_okay=False),
              help='the exact chunk manifest consumed by this run; default: discover beside the bundle')
@click.option('--receipt-expected', 'receipt_expected', is_flag=True, default=False,
              help='this run\'s procedure wrote a coverage receipt (#708); the '
                   'canary gate then treats a missing or failing one as a stop '
                   'rather than as not-applicable. Implied by a --render-spec-json '
                   'specification that binds a receipt (#2350)')
@click.option('--run-date', 'run_date', default=None,
              help='the # Generated: YYYY-MM-DD date the instruction was rendered under (#5049); '
                   'default: extracted from --prompt-text or verified across ±2 days')
def record(project, method, label, input_bundle, prompts, prompt_text,
           condition, arm, runtime, provider, bundle_for_spec,
           reasoning_effort, phase_specs, phases_skipped, manifest, chunk_manifest, receipt_expected,
           stated_profile=None, render_spec_json=None, prompt_text_env=None, run_date=None,
           render_spec_env=None, render_spec_sha256=None):
    """Write a LIVE provenance record for a run just produced.

    Refuses to run from anywhere but the repository root — see
    _require_repo_root_cwd.

    Hardware, software versions and current input hashes are observed here.
    Bundle consumption remains caller-asserted unless an admitted instruction
    binds absolute paths and its chunk manifest attests the hashed bundle
    digest. Chunk/source-manifest consumption retains separate evidence gaps.
    Use this inside generation.

    Pass --prompt for every prompt file the run consumed. Without it the
    record's `prompts` block is null, which is what the agentic path produced
    for its whole history while `d4d api run` hashed its prompts via
    `prompt_paths`: the same procedure was reproducible from an API record and
    not from a Claude Code one. A prompt is a generation input like the bundle,
    and the prompt-condition study is precisely a comparison between prompts,
    so a record that cannot identify its own prompt cannot be placed in it.

    \f

    RunSpec boundary: validated-caller

    RunSpec precondition: Explicit CLI paths and instruction evidence are admitted through
    the recorder identity and full-instruction checks before publication; any constructed or
    restored spec remains local to that verification, not an execution authority.
    """
    _require_repo_root_cwd("d4d provenance record")
    if render_spec_sha256 is not None and render_spec_env is None:
        raise click.ClickException('--render-spec-sha256 requires --render-spec-env')
    if render_spec_env is not None:
        if render_spec_json is not None:
            raise click.ClickException('--render-spec-json and --render-spec-env are exclusive')
        if render_spec_env != 'D4D_RENDER_SPEC':
            raise click.ClickException('--render-spec-env accepts only D4D_RENDER_SPEC')
        render_spec_json = os.environ.get(render_spec_env, '')
        if not render_spec_json.strip():
            raise click.ClickException('--render-spec-env: D4D_RENDER_SPEC is not set; '
                                       'the launcher supplies the exact registered specification')
        import hashlib
        import re
        if (not isinstance(render_spec_sha256, str)
                or re.fullmatch(r'[0-9a-f]{64}', render_spec_sha256) is None
                or hashlib.sha256(render_spec_json.encode('utf-8')).hexdigest() != render_spec_sha256):
            raise click.ClickException('environment render specification differs from --render-spec-sha256')
    recording_cwd = Path.cwd()
    from datetime import date, timedelta
    import hashlib
    import re
    from data_sheets_schema import schema_digest
    from data_sheets_schema.provenance import build_record, record_path_for
    if run_date is not None:
        # `fromisoformat` also takes `20261014` and `2026-W42-3`, which would
        # be stored and rendered as typed and never reproduce a `# Generated:`
        # line (#5049 review, F10).
        try:
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", run_date):
                raise ValueError(run_date)
            date.fromisoformat(run_date)
        except ValueError as exc:
            raise click.BadParameter(f"{run_date!r} is not an ISO date (YYYY-MM-DD)", param_hint="'--run-date'") from exc
        if not condition and render_spec_json is None:
            # Read only where a spec is built; silently ignoring it would let
            # the caller believe a date was recorded (#5049 review, F11).
            raise click.BadParameter("applies only with --condition or --render-spec-json",
                                     param_hint="'--run-date'")
    from data_sheets_schema.runs import canonical_runtime
    runtime = canonical_runtime(runtime)   # as render-prompt reads it (#5091 R1)
    registered = None
    if prompt_text_env is not None:
        # The path comes from the named variable, not from the shell (#2282).
        if prompt_text is not None:
            raise click.ClickException("--prompt-text and --prompt-text-env are exclusive")
        from data_sheets_schema.api_runner import LAUNCH_INSTRUCTION_VARIABLE
        if prompt_text_env != LAUNCH_INSTRUCTION_VARIABLE:
            # One variable only, so the recorder cannot be pointed at another
            # (a key, a token) and made to read or print it (#2312).
            raise click.ClickException(f"--prompt-text-env accepts only {LAUNCH_INSTRUCTION_VARIABLE}")
        value = os.environ.get(prompt_text_env, "")
        if not value.strip():
            raise click.ClickException(f"--prompt-text-env: {prompt_text_env} is not set; the launcher sets it "
                                       "to the exact saved launch instruction")
        if not Path(value).is_file():
            raise click.ClickException(f"--prompt-text-env: {prompt_text_env} does not name an existing file")
        prompt_text = value
    supplied_text = ((Path(prompt_text).read_bytes().decode("utf-8") if render_spec_json is not None
                      else Path(prompt_text).read_text(encoding="utf-8")) if prompt_text else None)
    if render_spec_json is not None:
        from data_sheets_schema.api_runner import RunSpec
        from data_sheets_schema.evidence_assertions import load_json
        try:
            supplied = load_json(render_spec_json)
            if isinstance(supplied, dict) and supplied.get("prompt_text_env") is True and prompt_text_env is None:
                # Name the line's own ending, not a flag the binding below refuses (#2344).
                raise ValueError("the registered specification renders --prompt-text-env "
                                 "D4D_LAUNCH_INSTRUCTION; run the recorder line as written")
            if not isinstance(supplied, dict) or supplied_text is None:
                raise ValueError("--render-spec-json requires an object and --prompt-text or --prompt-text-env")
            registered = RunSpec.from_render_spec(supplied, project=project, method=method, label=label)
            if not registered.is_agentic or (registered.render_version < 9
                                             and not registered.complete_recorder_line):
                # Renderers 9 and later carry the specification on the line;
                # an earlier agentic renderer does only where the launcher
                # rendered the complete recorder line (#6320).
                raise ValueError("--render-spec-json requires a native renderer-9-or-newer specification, "
                                 "or an agentic one rendered with the complete recorder line")
            if registered.complete_recorder_line and not phase_specs:
                # `--phase-skipped` names what a resume skipped; alone it
                # leaves no phase log either (#6325 review, S3).
                # No launcher records this run's phase history: the session
                # is its only attester, and a record without it fails
                # `annotate-observed` and reads `missing` afterwards (#6320).
                raise ValueError(
                    "this recorder line requires the run's phase history: run it again as written and append "
                    "one --phase flag for each phase you performed, in order, in the JSON form the playbook's "
                    "provenance template gives, for example --phase '{\"name\":\"generate_full\",\"completed\":true}'")
            if registered.prompt_text_env and prompt_text_env is None:
                # One way only (#2314): a line rendered with the env form is
                # run as written. The other direction stays open, so an
                # expansion-form run can still be re-recorded by hand.
                raise ValueError("the registered specification renders --prompt-text-env "
                                 "D4D_LAUNCH_INSTRUCTION; run the recorder line as written")
            if registered.render_spec() != supplied or registered.instruction != supplied_text:
                raise ValueError("registered rendering specification does not reproduce the supplied instruction")
            # The registered specification is the launcher's assertion; a
            # flag that disagrees with it, the effort included (#2216), is
            # refused rather than recorded.
            for name, explicit in (("condition", condition), ("runtime", runtime),
                                   ("provider", provider), ("profile", stated_profile),
                                   ("reasoning_effort", reasoning_effort), ("run_date", run_date)):
                if name == "reasoning_effort" and registered.reasoning_effort is None:
                    # A specification that asserts no effort binds none: a
                    # launcher may still state one, recorded as its own
                    # assertion, as before this gate existed (#2225).
                    continue
                if explicit is not None and explicit != getattr(registered, name):
                    # The flag's own spelling, not the parameter's (#2224).
                    raise ValueError(f"--{name.replace('_', '-')} conflicts with the registered specification")
            if (click.get_current_context().get_parameter_source("arm") == click.core.ParameterSource.COMMANDLINE
                    and registered.arm not in {arm, _ARMS[arm][0]}):
                raise ValueError("--arm conflicts with the registered specification")
        except (ValueError, KeyError, TypeError) as exc:
            raise click.ClickException(str(exc)) from exc
        condition, stated_profile = registered.condition, registered.profile
        # Taken from the specification like the fields above: the recorder
        # line is copied by hand, and a dropped flag must not drop the
        # effort the launcher asserted (#2216).
        reasoning_effort = reasoning_effort or registered.reasoning_effort
        # Likewise the receipt expectation: the registered line is run as
        # written and carries no flag, and a specification that binds the
        # receipt's destination is a procedure that writes one (#2350).
        receipt_expected = receipt_expected or registered.writes_receipt
        if registered.complete_recorder_line and not prompts:
            # The prompt files the specification selects are the ones the
            # launcher rendered into the instruction; the line carries no
            # --prompt, so a copied line cannot drop them (#6320).
            from data_sheets_schema.resources import resource_path
            prompts = tuple(str(resource_path(path)) for path in registered.prompt_files)
        if manifest is None:
            manifest = str(registered.manifest) if registered.manifest is not None else "none"
        if chunk_manifest is None:
            chunk_manifest = str(registered.chunk_manifest) if registered.chunk_manifest is not None else None

    # The schema is on disk and the run has just been validated against it, so
    # the digest is observed rather than asserted. `d4d api run` has always
    # recorded it and this path never could, which left the agentic arm off the
    # axis the whole prompt comparison is stratified by — and unable to go
    # STALE when the schema moves (#426, #433, #497). Rendered under the
    # profile the selected manifest declares, once the manifest is selected
    # below (#1438).

    # Reconstruct the render spec, so the gate can re-render and compare rather
    # than reporting `unverifiable`. Only when the caller says which condition
    # was rendered: guessing it would assert a condition the run may not have
    # used, which is the failure the gate exists to catch.
    from data_sheets_schema.registry import AUTO, select_manifest, manifest_declared_unused
    requested = (None if (manifest and str(manifest).lower() == "none")
                 else Path(manifest) if manifest else AUTO)
    from data_sheets_schema.corpus import AUTO as NO_OVERRIDE, manifest_override
    if requested is AUTO:
        explicit = manifest_override()
        if explicit is not NO_OVERRIDE:
            requested = explicit
    from data_sheets_schema.provenance import CONCAT_DIR as _CD, parse_header
    base = method[:-5] if method.endswith("_core") else method
    # An explicit external bundle can select no manifest even below another
    # corpus. Resolve that namespace before reading any output header (#1735).
    selected_manifest = select_manifest(project, input_bundle, requested)
    for _ in range(2):
        concat_dir = _corpus_path(_CD, selected_manifest)
        full_out = concat_dir / base / label / f"{project}_d4d.yaml"
        if registered is not None:
            full_out = Path(registered._agentic_artifact_paths["full"])
        h = parse_header(full_out) if full_out.exists() else {}
        header_bundle = h.get("Source bundle") or h.get("Source")
        resolved_bundle = (input_bundle or
                           (_corpus_path(Path(header_bundle), selected_manifest)
                            if header_bundle else None))
        header_manifest = h.get("Source manifest", "").strip()
        header_unused = manifest_declared_unused(header_manifest)
        header_selection = requested
        if requested is AUTO:
            if header_unused and "no manifest selected" in header_manifest.lower():
                header_selection = None
            elif header_manifest and not header_unused:
                header_selection = _corpus_path(Path(header_manifest), selected_manifest)
        # Unused context does not erase the selected output namespace.
        selected_manifest = (None if header_selection is AUTO and resolved_bundle is None
                             else select_manifest(project, resolved_bundle, header_selection))
        if _corpus_path(_CD, selected_manifest).resolve() == concat_dir.resolve():
            break
        # A header selecting another owner must be read from that owner too.
    else:
        raise click.ClickException(
            "output headers disagree about the corpus owner; pass --manifest to select it")
    from data_sheets_schema.profiles import select_profile
    if stated_profile:
        # The instruction's profile is authoritative (#1581); what this
        # process would have selected is a diagnostic, and a process whose
        # own selection is invalid — `D4D_PROFILE=typo` — still records the
        # profile it was told (#1606).
        from data_sheets_schema.profiles import Selection, profile_named
        stated = profile_named(stated_profile)
        basis = "rendered instruction"
        try:
            ambient = select_profile(selected_manifest)
        except ValueError as exc:
            basis += f" (this process could not select one: {exc})"
        else:
            if stated is not ambient.profile:
                basis += f" (this process would select {ambient.name}: {ambient.basis})"
        profile_selection = Selection(stated, basis)
    else:
        try:
            profile_selection = select_profile(selected_manifest)
        except ValueError as exc:                # a manifest declaring a profile this code does not know (#1630)
            raise click.ClickException(str(exc))
    # … and the header governs what the input block attests.
    selected = None if header_unused else selected_manifest
    manifest_basis = ("the output header declares the source manifest unused"
                      if header_unused else None)
    digest = schema_digest.fingerprint(
        schema_digest.digest_text("Dataset", profile=profile_selection.profile))
    from data_sheets_schema.corpus import root as corpus_root
    from data_sheets_schema.chunking import manifest_for
    record_owner = corpus_root(selected_manifest)
    # Supplied relative inputs belong to the recording cwd, even when the
    # manifest owns outputs elsewhere. Capture once before trying spellings.
    record_bundle = _record_input_anchor(resolved_bundle, recording_cwd)
    discovered_chunks = (Path(chunk_manifest) if chunk_manifest else
                         manifest_for(record_bundle.address, source_manifest=selected_manifest)
                         if record_bundle is not None else None)
    record_inputs = {
        "bundle": record_bundle,
        "manifest": _record_input_anchor(selected_manifest, recording_cwd),
        "chunk_manifest": _record_input_anchor(discovered_chunks, recording_cwd),
    }
    if bundle_for_spec is not None and not _record_matches_input(
            bundle_for_spec, recording_cwd, record_bundle):
        raise click.ClickException("rendering bundle conflicts with the selected recording input")

    def spec_agrees(candidate):
        return all(
            (name == "chunk_manifest" and candidate.get(name) is None and chunk_manifest is None)
            or _record_matches_input(candidate.get(name), record_owner, anchor)
            for name, anchor in record_inputs.items())

    spec = None
    instruction_admitted = False
    if registered is not None:
        spec = registered.render_spec()
        if not spec_agrees(spec):
            raise click.ClickException("selected inputs conflict with the registered rendering specification")
        instruction_admitted = True  # exact supplied bytes were checked above
        selected = selected_manifest if registered.manifest_used else None
        manifest_basis = None if registered.manifest_used else "the registered instruction declares manifest context unused"
    elif condition:
        if runtime is None:
            # The renderer substitutes the runtime into the header, so a spec
            # without one cannot render: it used to fail inside the renderer
            # as a TypeError that the date search below then recorded as "no
            # request spec", which `runs check --strict` passes (#6318).
            raise click.ClickException(
                f"--condition {condition} requires --runtime: the render specification names the runtime "
                'the instruction declared (for example --runtime "Claude Code"), and none was given')
        from data_sheets_schema.api_runner import RunSpec, resolve_prompt
        bundle = bundle_for_spec or resolved_bundle

        def _make_run_spec(candidate_date: str | None) -> RunSpec:
            # `render-prompt` substitutes `ARMS[arm][0]`, the display name, not the
            # token. Storing the token here produced a spec that could never
            # re-render to what was sent, and the gate blamed an unchanged prompt
            # file for it (#500). Expanded through the same table, so the two
            # commands cannot drift apart.
            return RunSpec(
                project=project, arm=_ARMS[arm][0], method=method,
                bundle=Path(bundle) if bundle else None, label=label,
                condition=condition, runtime=runtime, provider=provider,
                manifest_line=_ARMS[arm][3],
                manifest=selected_manifest,  # what was selected; `manifest_used` reads the header (#1367 review, must-fix 3; #1461)
                chunk_manifest=Path(chunk_manifest) if chunk_manifest else None,
                # The spec the gate re-renders carries the profile the record
                # states, not a second selection of this process's own (#1606).
                profile=profile_selection.name, profile_basis=profile_selection.basis,
                **({"run_date": candidate_date} if candidate_date else {}),
            )

        def _candidate_specs(candidate_date: str | None):
            current = _make_run_spec(candidate_date)
            yield current
            current_literal = current.render_spec()
            # Recording and rendering may run on either side of the corpus
            # root/subdirectory boundary. Keep the current CLI spelling first,
            # then the supplied inputs and their bounded owner counterparts.
            # Both the anchored file identity and the complete instruction
            # SHA must admit an alternative.
            literal = dict(current_literal)
            literal.update(
                bundle=str(bundle) if bundle is not None else None,
                manifest=str(selected_manifest) if selected_manifest is not None else None,
            )
            if chunk_manifest is not None:
                literal["chunk_manifest"] = str(chunk_manifest)
            discovered = literal.get("chunk_manifest")
            bundle_spellings = _record_input_spellings(
                Path(bundle) if bundle is not None else None, record_inputs["bundle"], record_owner)
            manifest_spellings = _record_input_spellings(
                selected_manifest, record_inputs["manifest"], record_owner)
            # Explicit and discovered chunk locators need the same bounded
            # counterpart. Never search for another file or resolve symlinks.
            chunk_spellings = (_record_input_spellings(
                Path(chunk_manifest) if chunk_manifest is not None else record_inputs["chunk_manifest"].address,
                record_inputs["chunk_manifest"], record_owner)
                if discovered is not None and record_inputs["chunk_manifest"] is not None else (None,))
            # The nested renderer also froze absolute output destinations.
            # Change their spelling together, only within the known owner;
            # every complete instruction still has to match the supplied SHA.
            destination_choices = _record_artifact_spellings(
                literal.get("agentic_artifact_paths"), current._corpus_root)
            seen = [current_literal]
            from itertools import product
            for candidate_bundle, candidate_manifest, candidate_chunk, destinations in product(
                    bundle_spellings, manifest_spellings, chunk_spellings, destination_choices):
                candidate = {**literal,
                             "bundle": str(candidate_bundle) if candidate_bundle is not None else None,
                             "manifest": str(candidate_manifest) if candidate_manifest is not None else None,
                             "chunk_manifest": str(candidate_chunk) if candidate_chunk is not None else None}
                if _ARMS[arm][3] == RunSpec.__dataclass_fields__["manifest_line"].default:
                    candidate["manifest_line"] = RunSpec.header_for_manifest(candidate_manifest)
                if destinations is not None:
                    candidate["agentic_artifact_paths"] = destinations
                if candidate not in seen:
                    seen.append(candidate)
                    yield RunSpec.from_render_spec(candidate, project=project, method=method, label=label)

        target_sha = (hashlib.sha256(supplied_text.encode("utf-8")).hexdigest()
                      if supplied_text is not None else None)

        def _reproduces(cand_spec: RunSpec) -> bool:
            return (spec_agrees(cand_spec.render_spec())
                    and hashlib.sha256(resolve_prompt(cand_spec).encode("utf-8")).hexdigest() == target_sha)

        if supplied_text is None:
            run_spec = _make_run_spec(run_date)
        elif run_date is not None:
            # An explicit date is checked against the text it claims to have
            # rendered, as the search below checks its candidates (#5049
            # review, F9): a wrong one would fail the render gate as a
            # `mismatch` blamed on an unchanged prompt.
            run_spec = next((candidate for candidate in _candidate_specs(run_date)
                             if _reproduces(candidate)), None)
            if run_spec is None:
                raise click.ClickException(
                    f"--run-date {run_date} does not reproduce --prompt-text under --condition {condition}; "
                    "pass the date the instruction was rendered under, or omit --run-date to search for it")
        else:
            # An agentic run that renders before UTC midnight and records after
            # midnight carries the launch date in its `# Generated: YYYY-MM-DD`
            # header and in its label (#5049). Extract that header date and
            # verify candidate dates across ±2 days against the supplied
            # instruction digest so midnight-crossing runs record the date they
            # were actually rendered under.
            extracted_date = _generated_date(supplied_text)
            # Local today, while the fallback spec's date is UTC; the two
            # can differ by a day, which is harmless only because every
            # candidate is checked against the hash (#5049 review, F12).
            base_dates = [date.today()]
            try:
                base_dates.append(date.fromisoformat(label[:10]))
            except ValueError:
                pass
            candidate_dates: list[str] = []
            if extracted_date is not None:
                candidate_dates.append(extracted_date)
            for base in base_dates:
                for delta in (0, -1, 1, -2, 2):
                    iso = (base + timedelta(days=delta)).isoformat()
                    if iso not in candidate_dates:
                        candidate_dates.append(iso)
            matched_spec: RunSpec | None = None
            render_error: Exception | None = None
            for cand_date in candidate_dates:
                try:
                    matched_spec = next((candidate for candidate in _candidate_specs(cand_date)
                                         if _reproduces(candidate)), None)
                except (ValueError, OSError, RuntimeError, click.ClickException) as exc:
                    # A stated refusal is the same for every date. A defect in
                    # the renderer itself is not "the text does not reproduce"
                    # and is raised, not recorded as a missing spec (#6318).
                    render_error = exc
                    break
                if matched_spec is not None:
                    break
            run_spec = matched_spec
            if matched_spec is None:
                why = (f"rendering failed: {type(render_error).__name__}: {render_error}"
                       if render_error is not None else
                       f"no date of {', '.join(candidate_dates)} reproduces --prompt-text")
                if extracted_date is not None and render_error is None:
                    # The text names the date it was rendered under, so the
                    # spec at that date is the one it claims, never a guess:
                    # the gate then reports the edit as a `mismatch`. With no
                    # spec it would be `unverifiable`, which `runs check
                    # --strict` passes (#5068).
                    run_spec = _make_run_spec(extracted_date)
                    click.echo(f"⚠️  --prompt-text does not reproduce under --condition {condition}: {why}. "
                               f"The spec is recorded at its # Generated: date {extracted_date}, so the "
                               "render gate will report a mismatch.", err=True)
                else:
                    # No date to claim: no spec rather than a wrong one
                    # (#5049 review, F8); the gate reports it unverifiable.
                    click.echo(f"⚠️  no request spec recorded for --condition {condition}: {why}. "
                               "Pass --run-date with the date the instruction was rendered under.", err=True)

        if run_spec is None:
            spec = None
            manifest_unused_line = _make_run_spec(None)
        else:
            spec = run_spec.render_spec()
            manifest_unused_line = run_spec
            if not spec_agrees(spec):
                raise click.ClickException("request specification does not name the selected recording inputs")
            instruction_admitted = supplied_text is not None and _reproduces(run_spec)
        if not manifest_unused_line.manifest_used:
            selected = None
            manifest_basis = f"the arm's header declares the source manifest unused ({manifest_unused_line.manifest_line})"

    # Admitted paths identify the selected files, not their earlier contents.
    # Require the instruction-bound chunk manifest to attest the exact bundle
    # digest captured above. Missing, stale or malformed evidence remains an
    # assertion; the post-build anchor/digest checks below still reject races.
    from data_sheets_schema.chunking import chunks_input
    chunk_anchor = record_inputs["chunk_manifest"]
    input_verified = (
        instruction_admitted
        and _record_absolute_input_declarations(spec, supplied_text, selected is not None)
        and record_bundle is not None and chunk_anchor is not None
        and chunks_input(record_bundle.address, record_bundle.md5,
                         manifest=chunk_anchor.address,
                         source_manifest=selected_manifest) is not None)
    rec = build_record(project, method, label, mode="live",
                       # The selected manifest owns outputs even when this
                       # arm consumes none of its context blocks.
                       concat_dir=concat_dir,
                       outputs=({key: Path(value) for key, value in registered._agentic_artifact_paths.items()
                                 if key in {"full", "core", "report"}} if registered is not None else None),
                       input_bundle=Path(input_bundle) if input_bundle else None,
                       input_verified=input_verified, input_asserted=not input_verified,
                       input_sidecars_asserted=True,
                       prompt_paths=[Path(p) for p in prompts] or None,
                       prompt_request=supplied_text,
                       prompt_request_spec=spec,
                       schema_digest_md5=digest,
                       profile=profile_selection,
                       reasoning_effort=reasoning_effort,
                       phases=_parse_phases(phase_specs),
                       receipt_expected=receipt_expected,
                       condition=condition,                  # the launcher's own claim (#1094)
                       manifest=selected, manifest_basis=manifest_basis,
                       selected_manifest=selected_manifest,
                       chunk_manifest=Path(chunk_manifest) if chunk_manifest else None)
    if registered is not None and registered.native_shared_generation_version:
        from data_sheets_schema.native_shared_capture_orchestration import live_provenance_block
        from data_sheets_schema.native_shared_render import validate_spec
        native_selection = validate_spec(registered)
        rec.data["native_shared_generation"] = live_provenance_block(
            native_selection["registration_path"])
    # Check the actual recorded identities too, before any write. A matching
    # prompt SHA cannot authorize another file, including a same-byte alias.
    recorded_inputs = rec.data["inputs"]
    recorded_paths = {
        "bundle": recorded_inputs.get("bundle_path"),
        "manifest": (recorded_inputs.get("source_manifest") or {}).get("path"),
        "chunk_manifest": (recorded_inputs.get("chunks") or {}).get("path"),
    }
    for name, anchor in record_inputs.items():
        if anchor is not None and _record_input_anchor(anchor.address, recording_cwd) != anchor:
            raise click.ClickException(f"{name} changed while recording provenance")
        if name == "manifest" and selected is None:
            continue  # selected namespace is not consumed manifest context
        if name == "chunk_manifest" and recorded_paths[name] is None:
            continue  # missing/stale chunk evidence stays null, never verified
        if not _record_matches_input(recorded_paths[name], record_owner, anchor):
            raise click.ClickException(f"recorded {name} differs from the selected recording input")
    if record_bundle is not None and recorded_inputs.get("bundle_md5") != record_bundle.md5:
        raise click.ClickException("recorded bundle digest differs from the selected recording input")
    if phases_skipped:
        known = _known_phases()
        bad = [n for n in phases_skipped if n not in known]
        if bad:
            raise click.BadParameter(
                f"--phase-skipped {bad}: not phases this pipeline has. "
                f"Known: {', '.join(sorted(known))}")
        rec.data["phases_skipped"] = list(phases_skipped)
    # Freeze the write destination so record_path_for cannot rediscover an
    # ambient owner; the record itself keeps portable paths at its own root.
    destination = (Path(registered._agentic_artifact_paths["core"]).resolve().parent / f"{project}_provenance.yaml"
                   if registered is not None else record_path_for(project, method, label, concat_dir=concat_dir.absolute()))
    origin_prior = _recorded_receipt_origin(destination)        # a re-record keeps it (#2933)
    from data_sheets_schema.term_conformance import selects_check
    already = _existing_record(destination)
    checks_terms = registered is not None and registered.term_conformance_version == 1
    if not checks_terms and selects_check(already):
        # The run's record selected the term check. Recording it again without the specification
        # would drop the selection and its result, and a failed run would then read as one that
        # was never asked to be checked.
        raise click.ClickException(
            "this run selected the term check (version 1): record it again with its complete recorder line, "
            "which carries its specification")
    term_failed = False
    if checks_terms:
        from data_sheets_schema.api_runner import apply_term_result, term_conformance_check
        from data_sheets_schema.provenance import preservable_validation
        try:
            term_check = term_conformance_check(registered)
        except (ValueError, OSError, TypeError) as exc:
            term_check = {"version": 1, "checked": False, "passed": False,
                          "status": "unverified", "reason": str(exc)}
        if not isinstance(term_check, dict):
            term_check = {"version": 1, "checked": False, "passed": False,
                          "status": "unverified", "reason": "term check returned no result"}
        term_failed = (term_check.get("checked") is not True
                       or term_check.get("passed") is not True
                       or term_check.get("status") not in {"pass", "not_applicable"})
        # Attaching this new check must not discard an earlier validation
        # whose artifact and schema pins still hold. A term-only pass does
        # not claim that the other validation checks have passed.
        if "validation" not in rec.data:
            carried = preservable_validation(destination, rec.data)
            rec.data["validation"] = dict(carried) if carried is not None else {}
            if carried is not None:
                rec.validation_carried = True
            elif _structural_verdict(already):
                rec.validation_carried = False          # say so: the files changed since it was reached
        apply_term_result(rec.data["validation"], term_check, "fail" if term_failed else "pass")
    out = rec.write(destination)
    if term_failed:
        raise click.ClickException(
            f"term conformance did not pass; failed-attempt provenance written to {out}")
    click.echo(f"✓ {out}")
    # Evidence pins retain the same portable spelling as the record's
    # outputs. Reuse the resolved address without another corpus selection.
    inline_address = out if registered is not None or concat_dir.is_absolute() else out.relative_to(Path.cwd())
    if (registered is not None and registered.complete_recorder_line
            and not Path(registered._agentic_artifact_paths["core"]).is_absolute()):
        # A complete-line specification rendered at the corpus root names its
        # outputs relative to it, and the check blocks keep that spelling as
        # the bare route's do. The resolved address above put the checkout's
        # absolute path into seven block fields (#6314; #6325 review, M2).
        try:
            inline_address = out.relative_to(Path.cwd())
        except ValueError:
            pass
    _inline_checks(inline_address, origin_prior=origin_prior)

    # Say it here, but do not refuse. Recording an uncanonical prompt is the
    # honest act — it is what puts the evidence in the record for `d4d runs
    # check` to fail on (#432). Refusing would reward not recording at all,
    # which is the state this whole thread has been climbing out of.
    from data_sheets_schema import prompt_registry as _pr
    for p in prompts:
        st, why = _pr.disk_status(p)
        if st != _pr.CANONICAL:
            click.echo(f"  ⚠️  prompt {st}: {why}")
            click.echo("      This is recorded, and `d4d runs check` reports "
                       "it. If the text is intentional, declare it with "
                       "`d4d api prompts pin`.")
    # Say what happened to any prior verdict. Re-recording used to delete it
    # silently and the run then failed `--strict` with "nothing to verify",
    # while this command printed a tick and exited 0 (#396).
    if rec.validation_carried is True:
        click.echo("  validation: carried forward — the artifacts it names "
                   "still hash to what it recorded")
    elif rec.validation_carried is False:
        click.echo("  ⚠️  validation: dropped — the artifacts changed since it "
                   "was recorded, so the verdict is about bytes that no longer "
                   "exist.\n      Re-run `d4d runs validate --label "
                   f"{label} --project {project}` before `d4d runs check`.")


def _existing_record(path):
    """The record a write would replace, or None when there is none or it cannot be read."""
    import yaml
    try:
        found = yaml.safe_load(Path(path).read_text(encoding="utf-8")) if Path(path).exists() else None
    except (OSError, UnicodeError, yaml.YAMLError):
        return None
    return found if isinstance(found, dict) else None


def _structural_verdict(record):
    """Whether a record holds a verdict about its artifacts, not only a term result."""
    verdict = record.get("validation") if isinstance(record, dict) else None
    return isinstance(verdict, dict) and "passed" in verdict and bool(verdict.get("artifacts"))


@dataclass(frozen=True)
class _RecorderInput:
    address: Path
    identity: tuple | None
    md5: str | None


def _record_file_identity(path: Path) -> tuple | None:
    """Physical identity without replacing the spelling used to open a file."""
    try:
        entry, target = path.lstat(), path.stat()
        return (str(path.resolve(strict=True)), entry.st_dev, entry.st_ino, entry.st_mode,
                target.st_size, target.st_mtime_ns, target.st_ctime_ns)
    except (OSError, RuntimeError):
        return None


def _record_input_anchor(value, base: Path) -> _RecorderInput | None:
    if value is None:
        return None
    path = Path(value)
    address = path if path.is_absolute() else base / path
    identity = _record_file_identity(address)
    try:
        import hashlib
        digest = hashlib.md5(address.read_bytes()).hexdigest()
    except OSError:
        digest = None
    return _RecorderInput(address, identity, digest)


def _record_matches_input(value, base: Path, anchor: _RecorderInput | None) -> bool:
    if value is None or anchor is None:
        return value is None and anchor is None
    path = _recorded_path(value)                  # a record's `~/…` expands; None: cannot here (issue 7057)
    address = None if path is None else path if path.is_absolute() else base / path
    identity = None if address is None else _record_file_identity(address)
    if anchor.identity is None:
        # An absent optional sidecar can retain only its literal address;
        # absence supplies no identity evidence for a different spelling.
        return address == anchor.address and identity is None
    return identity == anchor.identity


def _record_input_spellings(value, anchor: _RecorderInput | None, owner: Path) -> tuple:
    """Recorder-only counterparts of the cwd-anchored file, never owner/value."""
    if value is None or anchor is None:
        return (value,)
    value = Path(value)
    choices = [value]
    if (anchor.identity is not None and owner.is_absolute()
            and ".." not in owner.parts and ".." not in value.parts
            and ".." not in anchor.address.parts):
        choices.append(anchor.address)
        try:
            choices.append(anchor.address.relative_to(owner))
        except ValueError:
            pass
    return tuple(dict.fromkeys(path for path in choices
                              if _record_matches_input(path, owner, anchor)))


def _record_absolute_input_declarations(spec, instruction, manifest_used: bool) -> bool:
    """Recognize the admitted renderer's explicit absolute input declarations.

    These declarations bind paths, not the bytes previously consumed.
    Older/other renderers and missing instructions remain caller assertions.
    No ledger, progress file, receipt or freshly computed identity is treated
    as evidence of what the earlier run consumed by this recorder.
    """
    if not isinstance(spec, dict) or not isinstance(instruction, str):
        return False
    bundle, chunks = spec.get("bundle"), spec.get("chunk_manifest")
    if not all(isinstance(path, str) and Path(path).is_absolute() for path in (bundle, chunks)):
        return False
    declaration = (f"Read only this source bundle: `{bundle}`. Read this chunk manifest first: "
                   f"`{chunks}`. Use its ordered chunk IDs and line windows.")
    if declaration not in instruction:
        return False
    manifest = spec.get("manifest")
    return (not manifest_used or isinstance(manifest, str) and Path(manifest).is_absolute()
            and f"The only source manifest for this run is `{manifest}`. Its declarations" in instruction)


def _record_artifact_spellings(
    destinations: dict[str, str] | None, owner: Path | None,
) -> tuple[dict[str, str] | None, ...]:
    """Keep the whole output map first, then one known-owner counterpart.

    Only homogeneous relative paths or absolute paths inside the owner may
    change spelling. Unknown owners, traversal, foreign paths and mixed maps
    stay literal. No symlink resolution or filesystem search is performed;
    the caller admits a candidate only by its complete instruction SHA.
    """
    original = (destinations,)
    if (not isinstance(destinations, dict) or not destinations or owner is None
            or not owner.is_absolute() or ".." in owner.parts
            or any(not isinstance(value, str) or not value for value in destinations.values())):
        return original
    paths = {key: Path(value) for key, value in destinations.items()}
    if any(".." in value.parts for value in paths.values()):
        return original
    if all(not value.is_absolute() for value in paths.values()):
        alternate = {key: str(owner / value) for key, value in paths.items()}
    elif all(value.is_absolute() for value in paths.values()):
        try:
            alternate = {key: str(value.relative_to(owner)) for key, value in paths.items()}
        except ValueError:
            return original
    else:
        return original
    return original if alternate == destinations else (destinations, alternate)


def _backfill_input_spellings(value: Path | None, owner: Path | None) -> tuple[Path | None, ...]:
    """Bounded lexical candidates; only the complete original hash admits one.

    The caller supplies the owner; this helper never infers one. The recorder's
    RunSpec may use cwd as that owner when no manifest selects a corpus. Never
    resolve symlinks, erase traversal components or search disk for a replacement.
    Original spellings remain candidates, including historical '..' spellings.
    """
    if value is None:
        return (None,)
    value = Path(value)
    if owner is None or not owner.is_absolute() or ".." in owner.parts or ".." in value.parts:
        return (value,)
    if value.is_absolute():
        try:
            alternate = value.relative_to(owner)
        except ValueError:
            return (value,)
    else:
        alternate = owner / value
    return (value,) if alternate == value else (value, alternate)


@provenance.command("backfill-spec")
@click.option("--project", required=True)
@click.option("--method", default=None, help="run directory family; defaults to the one the label lives in (claudecode_agent or claudecode_api, #934)")
@click.option("--label", required=True)
@click.option("--condition", required=True, help="the condition the instruction was rendered under")
@click.option("--runtime", default="Claude Code", show_default=True)
@click.option("--arm", type=click.Choice(sorted(_ARMS)), default="baseline", show_default=True)
@click.option("--manifest", "selected_manifest_opt", default=None,
              help="the manifest the run selected, for a record whose attested path is null (an arm whose header "
                   "declares it unused) and whose selection was not the study default — tried first, proven only "
                   "by the hash (#1654)")
@click.option("--execute", is_flag=True, help="write the spec; without it, report only")
def backfill_spec(project, method, label, condition, runtime, arm, execute, selected_manifest_opt=None):
    """Attach the render spec to a record that recorded its request hash
    without one (#772).

    A launcher that passes --prompt-text but not --condition leaves the record
    `unverifiable`: the hash of what was sent is there, the spec that would
    re-render it is not. This reconstructs the spec from the arguments given
    and the record's own inputs, and writes it **only when re-rendering it
    reproduces the recorded hash** — the same test `d4d runs check` applies —
    trying the record's own date and its neighbours for the `# Generated:`
    line. A spec that does not re-render to the hash is not written: that
    would assert a condition the run may not have used.

    \f

    RunSpec boundary: validated-caller

    RunSpec precondition: The caller selects a saved provenance record and literal
    instruction for reconstruction; a locally reconstructed RunSpec is only evidence for a
    matching render specification, never permission to execute.
    """
    from data_sheets_schema.cli.method import resolve_method
    method = method or resolve_method(label, project)
    import hashlib
    from datetime import date, timedelta

    import yaml as _yaml

    from data_sheets_schema import provenance as pv
    from data_sheets_schema.api_runner import RunSpec, resolve_prompt

    path = pv.record_path_for(project, method, label, pv.CONCAT_DIR)   # resolved at call time
    if not path.exists():
        raise click.ClickException(f"no provenance record at {path}")
    try:
        data = _yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, _yaml.YAMLError) as exc:
        raise click.ClickException(f"cannot read provenance record {path}: {exc}") from exc
    if data is None:
        data = {}
    malformed = pv.record_mapping_problem(data)
    if malformed:
        raise click.ClickException(malformed)
    req = ((data.get("prompts") or {}).get("request")) or {}
    if not req.get("sha256"):
        raise click.ClickException("the record carries no request hash; nothing to attach a spec to")
    if isinstance(req.get("spec"), dict) and req["spec"].get("condition"):
        click.echo(f"   · {label}/{project}: spec already present ({req['spec']['condition']})")
        return
    bundle = ((data.get("inputs") or {}).get("bundle_path"))
    if not bundle:
        raise click.ClickException("the record names no input bundle; the spec needs one")
    stamp = data.get("record_generated_at")
    if isinstance(stamp, date):
        stamp = stamp.isoformat()
    if stamp is not None and not isinstance(stamp, str):
        raise click.ClickException("record_generated_at must be an ISO date/time string or null")
    try:
        base = date.fromisoformat(stamp[:10]) if stamp else date.today()
    except ValueError as exc:
        raise click.ClickException(f"record_generated_at is not a valid ISO date/time: {stamp!r}") from exc
    # The provider the record itself states — `d4d prompt render` writes the
    # runtime's provider (Anthropic for Claude Code), not the proxy identity
    # the API path's default spec carries, and the header line differs.
    provider = (data.get("model") or {}).get("provider") or None
    # Historical candidates never consult today's registry. A recorded path
    # is authoritative; a pre-field record can match either legacy convention
    # only by reproducing the complete original instruction hash.
    from data_sheets_schema.registry import DEFAULT_MANIFEST, default_manifest_path
    sm = ((data.get("inputs") or {}).get("source_manifest")) or {}
    # A recorded path is authoritative. A null path says the manifest's
    # blocks were not consumed — an arm whose header declares it unused,
    # or none selected — but the renderer still names the *selected*
    # manifest in the recording command, so every way it could have been
    # selected is tried, proven by the hash alone (#1607).
    manifest_choices = ([p for p in [_recorded_path(sm["path"])] if p is not None] if sm.get("path")   # an unexpandable `~`: none (issue 7123)
                        else [None, DEFAULT_MANIFEST, default_manifest_path()])
    if selected_manifest_opt:
        manifest_choices = [Path(selected_manifest_opt)] + manifest_choices   # the caller's candidate first (#1654)
    # An arm that declares its own header keeps it — the crate-only and
    # healthsheet arms say "not used" whatever was selected — and the
    # default header follows the selection (#1607).
    arm_header = _ARMS[arm][3]
    own_header = "not used" in arm_header.lower()
    from itertools import product
    chunks = ((data.get("inputs") or {}).get("chunks") or {}).get("path")
    # A discovered sidecar is attested as an input too. Only an explicit
    # selection belongs in the rendered recording command (#1408).
    chunk_choices = (None, *[p for p in [_recorded_path(chunks)] if p is not None]) if chunks else (None,)   # issue 7123
    outputs = data.get("outputs") or {}
    destinations = {key: value["path"] for key, value in outputs.items()
                    if key in {"full", "core", "report"} and isinstance(value, dict)
                    and isinstance(value.get("path"), str) and value["path"]}
    if set(destinations) == {"full", "core", "report"}:
        destinations["receipt"] = str(Path(destinations["report"]).parent / f"{project}_coverage_receipt.yaml")
    else:
        destinations = None
    destination_choices = [destinations]
    owner = pv.artifact_root(path)
    if destinations and owner is not None:
        absolute = {key: str(owner / Path(value)) for key, value in destinations.items()}
        if absolute != destinations:
            destination_choices.append(absolute)
        try:
            relative = {key: str(Path(value).relative_to(owner))
                        for key, value in destinations.items()}
        except ValueError:
            pass
        else:
            if relative != destinations:
                destination_choices.append(relative)
    # The profile the record states is the one its instruction was rendered
    # under: the recording command carries `--profile <name>` whenever the
    # run had one, and a record from before profiles carries neither. The
    # candidate restates the record rather than selecting live (#1438).
    schema_block = data.get("schema") if isinstance(data.get("schema"), dict) else {}
    if "profile" in schema_block and schema_block["profile"] is not None:
        from data_sheets_schema.profiles import PROFILES as _known
        if not isinstance(schema_block["profile"], str) or schema_block["profile"] not in _known:
            raise click.ClickException(f"the record's schema.profile is {schema_block['profile']!r}, not a profile "
                                       f"this code knows ({', '.join(sorted(_known))}); nothing can be re-rendered under it (#1702)")
        profile_choices: list[dict[str, str]] = [
            {k: schema_block[k] for k in ("profile", "profile_basis") if schema_block.get(k)}]
    else:
        # A record that states no profile is from before profiles — or from
        # a writer that did not record one: no `--profile` line first, then
        # each profile this code knows, proven only by the hash.
        from data_sheets_schema.profiles import PROFILES
        profile_choices = [{}] + [
            {"profile": name,
             "profile_basis": "re-rendered to the recorded hash by d4d provenance backfill-spec (#772)"}
            for name in PROFILES]
    backfill_basis = "re-rendered to the recorded hash by d4d provenance backfill-spec (#772)"
    current_toolchain = None
    from data_sheets_schema.api_runner import AGENTIC_RUNTIMES   # the same set `is_agentic` reads (#2226)
    if runtime in AGENTIC_RUNTIMES:
        from data_sheets_schema.agentic_runtime import toolchain
        from data_sheets_schema.resources import ResourceRootError
        try:
            current_toolchain = toolchain()
        except (OSError, ValueError, ResourceRootError):
            # Current resources may be gone while older renderer hashes
            # still reproduce. Only this candidate becomes unavailable.
            pass
    def candidates():
        # Finish the entire original traversal before adding spelling alternatives.
        # This preserves historical first-match ordering and profile decisions.
        # Three input axes have at most two spellings each: on a complete miss
        # the second pass adds at most seven renders per original candidate.
        # Malformed historical bundle values, and a `~/…` one this process cannot expand
        # (issue 7123), have no candidate: the diagnostic below says which.
        if not isinstance(bundle, str) or _recorded_path(bundle) is None:
            return
        for alternate in (False, True):
            for delta, version, selected_chunks, selected_manifest, selected_profile, selected_destinations, scoped in product(
                    (0, -1, 1, -2, 2), (8, 7, 6, 5, 4, 3, 2, 1), chunk_choices,
                    manifest_choices, profile_choices, destination_choices, (True, False)):
                original = (_recorded_path(bundle), selected_chunks, selected_manifest)
                spellings = (product(*(_backfill_input_spellings(value, owner) for value in original))
                             if alternate else (original,))
                for selected_bundle, candidate_chunks, candidate_manifest in spellings:
                    if alternate and (selected_bundle, candidate_chunks, candidate_manifest) == original:
                        continue
                    yield (delta, version, selected_bundle, candidate_chunks, candidate_manifest,
                           selected_profile, selected_destinations, scoped)

    for delta, render_version, selected_bundle, selected_chunks, selected_manifest, selected_profile, destinations, scoped_chunks in candidates():
        if render_version == 1 and selected_profile and not schema_block.get("profile"):
            continue  # renderer 1 cannot prove a profile (#1678)
        if scoped_chunks and (render_version < 5 or runtime not in AGENTIC_RUNTIMES):
            continue
        api_headers = {}
        if render_version >= 8 and runtime not in AGENTIC_RUNTIMES:
            # Recover displayed values from the recorded execution, never
            # today's config. The final instruction hash must still agree.
            model = data.get("model") or {}
            if not isinstance(model, dict) or not model.get("model") or "temperature" not in model:
                continue
            from data_sheets_schema.api_runner import request_header_values
            api_headers = {"api_header_values": request_header_values({
                "name": model["model"], "temperature": model["temperature"],
                "temperature_applies": model["temperature"] is not None,
                "effort": model.get("reasoning_effort")})}
        # This is only a candidate: current installed paths may recover an
        # unrecorded renderer6 toolchain only if the complete original hash
        # agrees. A different installation cannot silently reinterpret it.
        environment = {}
        if render_version >= 6 and runtime in AGENTIC_RUNTIMES:
            if current_toolchain is None:
                continue
            environment["agentic_toolchain"] = current_toolchain
        spec = RunSpec.from_render_spec({
            **environment,
            "arm": _ARMS[arm][0], "bundle": str(selected_bundle), "condition": condition,
            "runtime": runtime, "provider": provider,
            "manifest": str(selected_manifest) if selected_manifest is not None else None,
            "manifest_line": arm_header if own_header else RunSpec.header_for_manifest(selected_manifest),
            "render_version": render_version,
            **api_headers,
            **({"chunk_check_uses_manifest": True} if scoped_chunks else {}),
            **({"agentic_artifact_paths": destinations} if destinations is not None
               and render_version >= 5 and runtime in AGENTIC_RUNTIMES else {}),
            "chunk_manifest": str(selected_chunks) if selected_chunks is not None else None,
            "run_date": (base + timedelta(days=delta)).isoformat(),
            **selected_profile,
        }, project=project, method=method, label=label)
        got = hashlib.sha256(resolve_prompt(spec).encode("utf-8")).hexdigest()
        if got == req["sha256"]:
            rendered = spec.render_spec()
            from copy import deepcopy
            proposed = deepcopy(data)
            proposed["prompts"]["request"]["spec"] = rendered
            proposed["prompts"]["request"]["spec_basis"] = (
                "backfilled by d4d provenance backfill-spec: verified by re-rendering to the recorded hash (#772)"
                + ("" if render_version > 1 else
                   "; render version 1 does not hash the profile, which is restated"))
            if rendered.get("profile") and not schema_block.get("profile") and render_version > 1:
                if not isinstance(proposed.get("schema"), dict):
                    proposed["schema"] = {}
                proposed["schema"]["profile"] = rendered["profile"]
                proposed["schema"]["profile_basis"] = backfill_basis
            problems = pv.profile_problems(proposed)
            if problems:
                raise click.ClickException("reconstructed spec conflicts with recorded instrument evidence; "
                                           "not written: " + "; ".join(problems))
            click.echo(f"   ✓ {label}/{project}: {condition} on {rendered['run_date']} re-renders to the recorded hash")
            if execute:
                pv.ProvenanceRecord(data=proposed).write(path)
                click.echo(f"     written to {path}")
            return
    raise click.ClickException(
        f"{label}/{project}: no spec under {condition}/{runtime}/{arm}/provider {provider!r} "
        f"(from the record's model.provider) re-renders to the recorded hash "
        f"{req['sha256'][:12]}… on {base}±2 days; not written. A run under another arm "
        f"needs its --method too (the {{METHOD}} substitution differs)." + _unexpanded_inputs_note(data))


@provenance.command('recheck-validation')
@click.option('--method', default=None, help='required unless --all; with --all, restrict to one base directory and its '
                                           '_core twin (claudecode_agent reaches claudecode_agent_core, not the _crate, '
                                           '_healthsheet or _merged siblings)')
@click.option('--label', default=None)
@click.option('--project', default=None)
@click.option('--all', 'every', is_flag=True,
              help='every record with a validation block (#1033): written only where the verdict, the '
                   "artifacts' recorded hashes and each problem's artifact, class and JSON-pointer paths reproduce; "
                   'a record already carrying `duplicate_keys` is skipped unless its schema pin is not '
                   "this checkout's, which the write repairs")
@click.option('--execute', is_flag=True, help='write the record; without it, report')
def recheck_validation(method, label, project, every, execute):
    """Re-run validation on a record's files and rewrite its `validation` block (#1029).

    Validation is bound to bytes, so re-running it is a legitimate act: the
    block records the artifacts' recorded hashes and the schema digests it was reached
    against, and `recorded_by` names this command. Used to bring a record
    under an instrument revision — duplicate-key detection — without
    touching anything else in the record.

    `--all` (#1033) walks every run on disk and brings each record under
    the instrument on one condition: the recomputed verdict and the
    artifacts' recorded hashes equal the recorded ones and each problem names the same
    artifact, class and JSON-pointer paths, so the only thing the write
    adds is the `duplicate_keys` field and, where it moved, this
    checkout's schema digest. A record already under the instrument is
    skipped unless its schema pin has moved, which the write repairs
    (#1190 round 2). A record whose verdict, artifacts or problems
    would move is named and left alone — rerun it by label to write it
    deliberately.

    \f

    RunSpec boundary: validated-caller

    RunSpec precondition: The command selects saved records. A saved specification is
    restored only to check the terms of a record that selected the term check, and never
    to execute or to generate.
    """
    _require_repo_root_cwd("d4d provenance recheck-validation")
    if every:
        if label or project:
            raise click.ClickException("--all takes no --label or --project; --method may restrict it")
        from data_sheets_schema.provenance import record_path_for
        from data_sheets_schema.runs import discover
        # `discover` yields the base directory and its _core twin as two
        # runs over one record (#1190 review, M1): visits are keyed on the
        # record's path, so each record is rechecked once. `--method`
        # names a base or its _core and reaches exactly that pair — not
        # `_crate`, `_healthsheet` or `_merged` siblings, which are their
        # own bases.
        wanted = None
        if method:
            base = method[:-5] if method.endswith("_core") else method
            wanted = {base, base + "_core"}
        counts: dict[str, int] = {"written": 0, "would write": 0, "already": 0, "held": 0,
                                  "no block": 0, "missing": 0}
        seen: set[str] = set(); considered: set[str] = set()
        for run in discover():
            if wanted is not None and run.method not in wanted:
                continue
            considered.add(run.method)
            for proj in run.projects:
                path = record_path_for(proj, run.method, run.label, run.path.parent.parent)
                if not path.exists() or str(path) in seen:
                    continue
                seen.add(str(path))
                status = _recheck_one(run.method, run.label, proj, execute, gated=True, record_path=path)
                counts[status] = counts.get(status, 0) + 1
        if wanted is not None and not considered:
            raise click.ClickException(f"--method {method!r} matched no run directory")
        click.echo(f"summary over {len(seen)} record(s): " + ", ".join(f"{k} {v}" for k, v in counts.items()))
        return
    if not (method and label and project):
        raise click.ClickException("--method, --label and --project are required without --all")
    _recheck_one(method, label, project, execute, gated=False)


def _schema_pin_moved(block: dict) -> bool:
    """Does the block pin a schema that is no longer this checkout's? A
    record already under the instrument is re-checked only for this
    (#1190 round 2, M1): a corpus pass taken before the branch merged a
    schema change left 48 records pinning the older digest, which
    `runs.validation_status` reads as STALE, and the `already` short
    circuit made it unrepairable. A key the block does not pin is not
    moved, the same rule `runs.validation_status` applies — "absent is not
    stale" (#1190 round 3, S1). A record with no `schema` block at all
    never acquires one this way; it acquires one by being written for the
    duplicate-key field, which is the only claim `--all` exists to add."""
    from data_sheets_schema.provenance import CORE_SCHEMA, FULL_SCHEMA, _sha256
    pinned = block.get("schema")
    # A `schema` that is not a mapping is not a pin. `runs.validation_status`
    # guards the same way; without it a scalar `schema:` in one record raises
    # and aborts the whole `--all` walk, which is the one caller that visits
    # 282 files nobody has audited (#1190 round 4, S1).
    if not isinstance(pinned, dict):
        return False
    live = {"full_sha256": _sha256(FULL_SCHEMA), "core_sha256": _sha256(CORE_SCHEMA)}
    return any(pinned.get(k) and pinned[k] != v for k, v in live.items())


def _problem_shape(block: dict, artifact_aliases: dict | None = None) -> list:
    """What a validation problem names, message wording aside: its artifact,
    its class and the JSON-pointer paths in its message (#1190 review, M3)."""
    import re as _re
    return sorted((str((artifact_aliases or {}).get(str(p.get("artifact")), p.get("artifact"))), str(p.get("class")),
                   tuple(sorted(set(_re.findall(r"\bin (/[^\s|]*)", str(p.get("error") or ""))))))
                  for p in (block.get("problems") or []))


def _recheck_one(method: str, label: str, project: str, execute: bool, gated: bool,
                 record_path: Path | None = None) -> str:
    """One record; returns what happened. Under `gated` the write needs the
    verdict and the artifacts unchanged and the field absent."""
    import yaml as _yaml

    from data_sheets_schema.api_runner import ValidationInputs, revalidation_block, validate_outputs
    from data_sheets_schema.provenance import record_path_for
    path = record_path if record_path is not None else record_path_for(project, method, label)
    if not path.exists():
        raise click.ClickException(f"no record at {path}")
    # The record lives under `{method}_core`; the artifacts under `{method}`
    # and `{method}_core`. A `_core` suffix names the record's directory,
    # not the method (#1032).
    base = method[:-5] if method.endswith("_core") else method
    corpus_dir = path.parent.parent.parent
    spec = ValidationInputs(
        full_path=corpus_dir / base / label / f"{project}_d4d.yaml",
        core_path=path.parent / f"{project}_d4d_core.yaml")
    data = _yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    prior = data.get("validation") or {}
    tag = f"{project} {method} {label}"
    if gated and not prior:
        click.echo(f"{tag}: no validation block; nothing to bring under the instrument")
        return "no block"
    already = gated and "duplicate_keys" in prior
    if already and not _schema_pin_moved(prior):
        click.echo(f"{tag}: already under the instrument")
        return "already"
    missing = [str(q) for q in (spec.full_path, spec.core_path) if not q.exists()]
    if missing and (execute or gated):
        click.echo(f"{tag}: artifact missing, not rechecked: " + ", ".join(missing))
        if gated:
            return "missing"
        raise click.ClickException("refusing to write a verdict over a missing artifact: "
                                   + ", ".join(missing))
    problems = validate_outputs(spec)
    # `prior` makes the write keep whichever algorithm that block recorded
    # (#1190 round 4, M1) — in `validation_block` itself since round 5, so
    # every caller that rewrites an existing block gets it.
    block = revalidation_block(spec, problems, data, recorded_by="d4d provenance recheck-validation",
                               record_path=path, identity=(project, base, label))
    from data_sheets_schema.canary import duplicate_key_count
    click.echo(f"{tag}: passed {prior.get('passed')} → {block['passed']}; "
               f"duplicate keys {duplicate_key_count(prior) if 'duplicate_keys' in prior else 'unmeasured'} → "
               f"{duplicate_key_count(block)}; problems {len(block.get('problems') or [])}")
    if gated:
        # Three things must reproduce for the write to add the field and
        # nothing else: the verdict, the artifacts' recorded hashes, and the problems —
        # each problem by its artifact, its class and the JSON-pointer
        # paths its message names, not by the message text, since a
        # validator message carries today's enum list and moves when the
        # schema does while the failure it names does not; a message whose
        # paths moved names a different failure (#1190 review, M3). The
        # message is `" | ".join(lines[:4])` (`api_runner`), so the gate
        # sees at most four failures per problem and cannot tell a fifth
        # from a fifth that changed — 8 of the corpus's 28 problem strings
        # are exactly four lines and may be truncated (#1190 round 2, S1). The
        # schema digest is restamped on every write — the verdict was
        # recomputed against today's schema — and a digest that moved is
        # said (M4).
        same_verdict = block["passed"] == prior.get("passed")
        # The hashes the prior block records, by whichever algorithm it
        # recorded them: 82 corpus records pin `sha256` only and 196 `md5`
        # only, so comparing `md5` unconditionally held every sha256-only
        # record for a drift that had not happened (#1190 round 3, M1).
        # An artifact still on disk is verified against its own recorded
        # hash, as `provenance.verify_entry` does.
        from data_sheets_schema.provenance import verify_entry
        previous = prior.get("artifacts") or {}
        replacement = block.get("artifacts") or {}
        same_artifacts = (isinstance(previous, dict) and isinstance(replacement, dict)
            and bool(previous) and previous.keys() == replacement.keys()
            and all(isinstance(entry, dict) and isinstance(replacement[name], dict)
                    and verify_entry(entry, record=path) is True
                    and all(replacement[name].get(algorithm) == digest
                            for algorithm, digest in entry.items()
                            if algorithm in ("sha256", "md5") and digest)
                    for name, entry in previous.items()))
        # Equivalent recorded path spellings may become absolute when a
        # recheck runs from a nested directory. Compare problem locations by
        # their artifact only after its recorded hashes have reproduced.
        aliases = ({str(entry.get("path")): replacement[name].get("path")
                    for name, entry in previous.items()
                    if entry.get("path") and replacement[name].get("path")}
                   if same_artifacts else {})
        moved = ("verdict" if not same_verdict else "artifacts" if not same_artifacts
                 else "problems" if _problem_shape(prior, aliases) != _problem_shape(block) else None)
        if moved:
            click.echo(f"   held: the {moved} would move; rerun by label to write it deliberately")
            return "held"
        old_schema, new_schema = prior.get("schema") or {}, block.get("schema") or {}
        moved_keys = [k for k in new_schema if old_schema.get(k) != new_schema.get(k)]
        if old_schema and moved_keys:
            click.echo("   schema digest restamped: the verdict is recomputed against this checkout's schema "
                       + ", ".join(f"{k} {str(old_schema.get(k))[:8]}→{str(new_schema.get(k))[:8]}" for k in moved_keys))
        elif old_schema and old_schema != new_schema:
            click.echo("   schema block changed shape: "
                       f"{sorted(set(old_schema) ^ set(new_schema))}")
    if not execute:
        click.echo("   (report only; --execute writes the block)")
        return "would write" if gated else "reported"
    from data_sheets_schema.provenance import ProvenanceRecord
    rec = ProvenanceRecord(data=data)
    rec.data["validation"] = block
    rec.write(path)
    click.echo(f"   wrote {path}")
    return "written"


#: The keys an extension may add (#1010): the transcript's reasoning
#: measure (#1000/#1011), and nothing else — a coverage claim such as
#: `receipt_chunks_unopened` is a different instrument (#709) and is not
#: added under this one (#1191 review, S2).
_REASONING_KEYS = frozenset({
    "assistant_turns", "output_tokens", "thinking_blocks", "thinking_text_chars",
    "visible_text_chars", "tool_input_chars", "reasoning_tokens_estimate",
    "thinking_tokens", "turns_with_thinking_tokens"})

#: The account every `run_observed` carries (#681/#682), written by
#: `annotate-observed` and supplied by the extension where a record has
#: none (#1191 round 2, S5).
_RUN_OBSERVED_BASIS = (
    "aggregate totals for the whole run, observed by the orchestrator "
    "from the subagent runner's transcript. One number per run, not per "
    "phase: four-phase project-agent mode runs every phase in one "
    "context, so the run is the only observable boundary. No "
    "input/output split, not billing-grade; deliberately not shaped like "
    "api_usage (#681/#682). Accounted per invocation, one transcript "
    "each: where a transcript ends in the runtime's own terminal result "
    "carrying complete usage, inside the observed interval, and no measurement event before that "
    "result falls outside it, its messages take the finalized "
    "total_tokens and output_tokens, with the estimate the subtraction "
    "pooled over them (usage_from_terminal_result counts such "
    "invocations; terminal_results_excluded_by_cut those with a result "
    "the cut set aside while their messages rest on snapshots, "
    "#1931/#1937/#1945/#1962); every other message counts once at its "
    "largest snapshot (a response spans several transcript lines) with a "
    "per-message estimate; evidence two transcripts share is refused, not "
    "reconciled (#1972). duration_ms sums each invocation's own span, so a "
    "resumed run excludes the gap. bundle_lines_read is the union of the run's "
    "successful file-reading windows over the declared bundle (#700): "
    "lines the run never opened, or opened only in a read that errored, "
    "may have been reached by search, but nothing attests that.")
#: The opening paragraph records extended before #1931 carry; recognised
#: whole and replaced by the current one on extension (#1970).
_LEGACY_RUN_OBSERVED_BASIS = (
    "aggregate totals for the whole run, observed by the orchestrator "
    "from the subagent runner's transcript. One number per run, not per "
    "phase: four-phase project-agent mode runs every phase in one "
    "context, so the run is the only observable boundary. Not the "
    "runtime's own accounting, no input/output split, not billing-grade; "
    "deliberately not shaped like api_usage (#681/#682). total_tokens "
    "counts each API message once (a response spans several transcript "
    "lines); duration_ms sums each invocation's own span, so a resumed "
    "run excludes the gap. bundle_lines_read is the union of the run's "
    "successful file-reading windows over the declared bundle (#700): "
    "lines the run never opened, or opened only in a read that errored, "
    "may have been reached by search, but nothing attests that.")
_CUT_BASIS = (" Cut at run_observed_until: the agent kept acting after its run "
              "completed, and the record describes the run.")


#: How many same-named transcripts are worth enumerating exhaustively: the
#: sets are 2**n and each one re-reads every file (#1195 M7).
_MAX_AUTOMATIC_GROUP = 6

_ESTIMATE_KEYS = ("assistant_turns", "output_tokens", "thinking_blocks", "thinking_text_chars",
                  "visible_text_chars", "tool_input_chars", "reasoning_tokens_estimate")
#: Sentences `_reasoning_basis` can emit, recognised whole rather than by
#: their opening words, so a recomputation strips its own earlier
#: statements (#1191 round 3, M1) and never a sentence a curator wrote
#: that happens to begin the same way (round 4, S3). Every sentence the
#: function can produce for any key set is generated and matched exactly,
#: and the literal forms earlier code wrote are listed beside them. Which
#: round wrote which is recorded where it could be established from git;
#: the first entry and the "round 3" variant in
#: `_superseded_reasoning_basis` match no round's output that a replay of
#: this branch's history could find (#1191 rounds 8 and 9, S1). They stay,
#: because an over-wide strip of text this module could have written costs
#: nothing while a missing one doubles a paragraph — but neither is
#: evidence that a record says it.
_LEGACY_REASONING_SENTENCES = (
    "assistant_turns, output_tokens, thinking_blocks, thinking_text_chars, visible_text_chars, "
    "tool_input_chars and reasoning_tokens_estimate (output tokens minus a 4-chars-per-token estimate "
    "of the text and tool-call payloads — a subtraction, an upper bound, not a measurement) are the "
    "transcript's reasoning measure (#1000/#1011), added after the run under run_observed_extended; "
    "comparable in kind with the API path's reasoning log, never to be averaged with it.",
    "assistant_turns, output_tokens, thinking_blocks, thinking_text_chars, visible_text_chars, "
    "tool_input_chars and reasoning_tokens_estimate (output tokens minus a 4-chars-per-token estimate "
    "of the text and tool-call payloads) are the transcript's reasoning measure (#1000), thinking_tokens "
    "and turns_with_thinking_tokens the runtime's own count where the transcript carries "
    "usage.output_tokens_details; comparable in kind with the API path's reasoning log, never to be "
    "averaged with it.",
    "thinking_tokens and turns_with_thinking_tokens are the runtime's own count on the turns whose "
    "transcript line carries usage.output_tokens_details; where turns_with_thinking_tokens is fewer "
    "than assistant_turns the count is partial (a resumed run whose earlier transcript predates the "
    "detail).",
    "thinking_tokens and turns_with_thinking_tokens are the runtime's own count on the turns whose "
    "transcript line carries usage.output_tokens_details; where turns_with_thinking_tokens is fewer "
    "than the run's turns the count is partial (a resumed run whose earlier transcript predates the "
    "detail).",
    "These were added after the run, under run_observed_extended, which names their source.",
    # Round 2 (da720634) wrote one block naming every key unconditionally,
    # with the comparability clause as a second sentence; round 3 (d1b24ea5)
    # the same list with that clause folded in. Neither is reachable from
    # today's function, so the enumeration cannot find them and a record
    # extended by either doubles its paragraph (#1195 M1).
    "assistant_turns, output_tokens, thinking_blocks, thinking_text_chars, visible_text_chars, "
    "tool_input_chars and reasoning_tokens_estimate (output tokens minus a 4-chars-per-token estimate "
    "of the text and tool-call payloads \u2014 a subtraction, an upper bound, not a measurement) are the "
    "transcript's reasoning measure (#1000/#1011), added after the run under run_observed_extended; "
    "thinking_tokens and turns_with_thinking_tokens are the runtime's own count on the turns whose "
    "transcript line carries usage.output_tokens_details, and where turns_with_thinking_tokens is "
    "fewer than assistant_turns the count is partial (a resumed run whose earlier transcript predates "
    "the detail).",
    "Comparable in kind with the API path's reasoning log, never to be averaged with it.",
    "assistant_turns, output_tokens, thinking_blocks, thinking_text_chars, visible_text_chars, "
    "tool_input_chars and reasoning_tokens_estimate (output tokens minus a 4-chars-per-token estimate "
    "of the text and tool-call payloads \u2014 a subtraction, an upper bound, not a measurement) are the "
    "transcript's reasoning measure (#1000/#1011), comparable in kind with the API path's reasoning "
    "log, never to be averaged with it.",
    # Round 5 emitted the extension clause with an empty name list when the
    # extended set named no key the observation still carried.
    "Of these,  was added after the run, under run_observed_extended, which names the source.",
)


def _superseded_reasoning_basis(keys: set) -> str:
    """The sentences rounds 3 and 4 emitted for the same key set — both are
    key-set-dependent, so a literal cannot cover them (#1191 round 5, S2;
    round 6, S2), and a record written by either must not double its
    paragraph on the next recomputation. Round 3 named every estimate key
    unconditionally and put the after-the-run clause inside the sentence;
    round 4 enumerated the keys present and carried the subtraction as an
    aside. Both negatives are here too, and round 4's
    `turns_with_thinking_tokens`-only sentence."""
    present = [k for k in _ESTIMATE_KEYS if k in keys]
    out = []
    if present:
        # round 4
        out.append(
            " Of the transcript's reasoning measure (#1000/#1011) the observation carries "
            + ", ".join(present)
            + (" — reasoning_tokens_estimate is output tokens minus a 4-chars-per-token estimate of the text "
               "and tool-call payloads: a subtraction, an upper bound, not a measurement"
               if "reasoning_tokens_estimate" in present else "")
            + "; comparable in kind with the API path's reasoning log, never to be averaged with it.")
        # A variant no round is known to have emitted: round 3's own sentence
        # carries no "added after the run" clause and is in
        # `_LEGACY_REASONING_SENTENCES` as the literal it was. This one is
        # kept because an over-wide strip of text this module could have
        # written costs nothing, while a missing one doubles a paragraph —
        # but it is not evidence that any record says this (#1191 round 8, S1).
        out.append(
            " " + ", ".join(_ESTIMATE_KEYS[:-1]) + " and " + _ESTIMATE_KEYS[-1]
            + " (output tokens minus a 4-chars-per-token estimate of the text and tool-call payloads — a "
              "subtraction, an upper bound, not a measurement) are the transcript's reasoning measure "
              "(#1000/#1011), added after the run under run_observed_extended; comparable in kind with the "
              "API path's reasoning log, never to be averaged with it.")
    if "thinking_tokens" not in keys and present:
        out.append(" No thinking_tokens: the observation carries none, so the runtime's own count is not "
                   "measured for this run.")
        out.append(" No thinking_tokens: no line of the transcript carries usage.output_tokens_details, so "
                   "the runtime's own count is not measured for this run.")
    if "turns_with_thinking_tokens" in keys and "thinking_tokens" not in keys:
        out.append(" turns_with_thinking_tokens counts the turns whose transcript line carries "
                   "usage.output_tokens_details; the observation carries no thinking_tokens.")
    return "".join(out)


@functools.lru_cache(maxsize=1)
def _own_sentences() -> frozenset:
    """Every sentence `_reasoning_basis` can emit, for any key set, plus the
    forms earlier rounds wrote — the exact strings a recomputation strips.
    Cached: the enumeration is exponential in the key count and the answer
    never changes within a process (#1191 round 5, NOTES)."""
    import itertools
    out = set(_LEGACY_REASONING_SENTENCES)
    keys = list(_REASONING_KEYS | _ACCOUNTING_KEYS)
    for n in range(len(keys) + 1):
        for combo in itertools.combinations(keys, n):
            # `named` is `extended ∩ keys`, so a superset of `combo` yields the
            # same text as `combo` itself and the complement yields `None`'s
            # (#1191 round 6, S3). Enumerating the subsets of `combo` covers
            # every clause the function can emit.
            for ext in (None, set(combo)):
                for s in _split_sentences(_reasoning_basis(set(combo), extended=ext)):
                    out.add(s)
            for s in _split_sentences(_superseded_reasoning_basis(set(combo))):
                out.add(s)
    return frozenset(out)


#: A sentence ends at `.`, `!` or `?` and takes any closing quote or bracket
#: with it. `_basis_with` has always accepted all three as terminal, while the
#: split looked only for a full stop, so a basis ending `checked!` was not
#: idempotent and a quoted or bracketed ending could not be separated from the
#: sentence appended after it (#1195 M3).
_SENTENCE_END = __import__("re").compile(r"[.!?][\"\'\u2019\u201d)\]]*(?=\s)")


def _split_sentences(text: str) -> list:
    """Sentences, split after terminal punctuation and any closer that
    follows it, before any non-space. Three of the four sentences
    `_reasoning_basis` emits begin with a lower-case identifier, so a
    boundary requiring a capital could not find them and a curator's
    lower-case sentence beside one was never separable (#1191 round 5, S4).

    An abbreviation or an ellipsis followed by a space still splits here:
    the boundary is a heuristic, which is why the sentences this module
    writes are stripped by the exact text recorded for them (#1195 M2) and
    the heuristic is left to reach only the records that predate that.
    """
    text = text.strip()
    out, start = [], 0
    for m in _SENTENCE_END.finditer(text):
        s = text[start:m.end()].strip()
        if s:
            out.append(s)
        start = m.end()
    tail = text[start:].strip()
    if tail:
        out.append(tail)
    return out


def _reasoning_basis(keys: set, *, extended: set | None = None) -> str:
    """What the reasoning keys mean — the ones present, and no others
    (#1191 round 2, S1; round 3, S3): the record's own account describes
    every number it carries and none it does not. The negative is a fact
    about the observation, not about a transcript this command may not
    have read (round 3, S1)."""
    present = [k for k in _ESTIMATE_KEYS if k in keys]
    parts = []
    if present:
        parts.append(
            " Of the transcript's reasoning measure (#1000/#1011) the observation carries "
            + ", ".join(present)
            + "; comparable in kind with the API path's reasoning log, never to be averaged with it.")
        if "reasoning_tokens_estimate" in present:
            parts.append(" reasoning_tokens_estimate is output tokens minus a 4-chars-per-token estimate of "
                         "the text and tool-call payloads: a subtraction, "
                         + ("not a measurement, and an upper bound only where no invocation is counted below."
                            if "invocations_snapshot_lower_bound" in keys else
                            "an upper bound, not a measurement."))
    thinking = [k for k in ("thinking_tokens", "turns_with_thinking_tokens") if k in keys]
    if "thinking_from_terminal_results" in keys and "thinking_tokens" in keys:
        parts.append(" thinking_tokens is the runtime's own count: the session total from the terminal result "
                     "of each invocation thinking_from_terminal_results counts, plus whatever per-turn counts the "
                     "other invocations carry, which may be none; thinking no invocation reported stays unmeasured, "
                     "and no turn coverage is claimed (#1978/#1982/#1994/#1997).")
    elif thinking:
        parts.append(
            " " + " and ".join(thinking) + (" are" if len(thinking) > 1 else " is")
            + " the runtime's own count on the turns whose transcript line carries "
            "usage.output_tokens_details"
            + ("; where turns_with_thinking_tokens is fewer than the run's turns the rest of the run's "
               "thinking is unmeasured, so the count is partial."
               if "turns_with_thinking_tokens" in thinking else
               "; the observation carries no turns_with_thinking_tokens, so how much of the run it covers "
               "is not stated."))
    elif present:
        parts.append(" No thinking_tokens: the observation carries none, so the runtime's own count is not "
                     "measured for this run.")
    if "usage_from_terminal_result" in keys:
        parts.append(" usage_from_terminal_result counts the sessions in which a transcript's own terminal result "
                     "finalizes the total_tokens and output_tokens of the messages that transcript recorded, with "
                     "the estimate for those messages the subtraction pooled over them; a message no result covers "
                     "keeps per-message accounting (#1931/#1957/#1962).")
    if "terminal_results_without_usage" in keys:
        parts.append(" terminal_results_without_usage counts the invocations whose terminal result carried no "
                     "usage, so their totals are per-message snapshots with no finalized accounting (#2002).")
    if "terminal_results_excluded_by_cut" in keys:
        parts.append(" terminal_results_excluded_by_cut counts the sessions with a finalized result the "
                     "run_observed_until cut set aside while messages no surviving result covers rest on "
                     "per-message snapshots, so the totals are incomplete (#1945).")
    if "invocations_snapshot_lower_bound" in keys:
        parts.append(" invocations_snapshot_lower_bound counts the invocations whose per-message usage is a "
                     "truncated streaming snapshot no terminal result replaced: for those, output_tokens"
                     + (", reasoning_tokens_estimate and thinking_tokens are" if "thinking_tokens" in keys else
                        " and reasoning_tokens_estimate are")
                     + " lower bounds (#5047/#5068).")
    named = sorted(k for k in (extended or ()) if k in keys)
    if parts and named:
        # No clause where the extension names no key the observation still
        # carries: "Of these,  was added…" was unstrippable and doubled the
        # paragraph on every recomputation (#1191 round 5, S3).
        parts.append(f" Of these, {', '.join(named)} " + ("were" if len(named) > 1 else "was")
                     + " added after the run, under run_observed_extended, which names the source.")
    return "".join(parts)


#: Does the text already end a sentence? Terminal punctuation, optionally
#: followed by the closers `_SENTENCE_END` also takes — so a curator's
#: `… said "checked."` is finished, and is not given a second full stop
#: outside its own quotation marks (#1191 round 8, M1).
_ENDS_A_SENTENCE = __import__("re").compile(r"[.!?][\"\'\u2019\u201d)\]]*\s*$")


def _recorded_additions(log: dict) -> list:
    """The exact text each prior extension recorded appending, newest first.

    Authorship cannot be read off a sentence: a curator sentence that
    happens to match this module's is deleted, and one of this module's
    that a curator edited by a word survives beside its replacement
    (#1195 M2). So an extension writes down what it appended, and the next
    one removes that string and nothing else."""
    out = []
    for e in (log.get("run_observed_extended") or []):
        added = e.get("basis_added") if isinstance(e, dict) else None
        # `.strip()`, not truthiness: a whitespace-only value passes a truthy
        # test, `prior.rstrip()` is then the empty string, `b.endswith("")` is
        # True for every string, and `b[: -len("")]` is `b[:0]` — the whole
        # account, curator prose included, silently wiped (#1191 round 8, M2).
        # No caller can produce one today; the mechanism exists so that
        # nothing is destroyed by guesswork, and this was the one path that
        # could destroy everything.
        if isinstance(added, str) and added.strip():
            out.append(added)
    return list(reversed(out))


def _basis_parts(log: dict, keys: set) -> tuple:
    """`(basis, appended, terminated, edited)` — the recomputed account, the
    text this call appends to it, whether a full stop was supplied because
    the account carried no terminal punctuation of its own, and whether a
    previous extension's recorded text is no longer where it was written.

    The account is the record's, the standard one where it has none, plus
    the cut sentence where the record carries a cut and does not say so.
    What earlier extensions appended is removed by the text they recorded
    (#1195 M2); the sentence-matching strip is kept only for a record
    written before that text was recorded, which is a bounded set that
    shrinks to nothing as they are re-extended."""
    b = str(log.get("run_observed_basis") or "").rstrip() or _RUN_OBSERVED_BASIS
    if b.startswith(_LEGACY_RUN_OBSERVED_BASIS):
        # This module's own earlier opening paragraph, which said the values
        # are not the runtime's accounting; replaced whole, so an extension
        # that adds the finalized-accounting keys does not contradict its own
        # opening (#1970). A curator's text never starts with it.
        b = _RUN_OBSERVED_BASIS + b[len(_LEGACY_RUN_OBSERVED_BASIS):]
    recorded = _recorded_additions(log)
    edited = False
    for prior in recorded:
        if b.endswith(prior):
            b = b[: -len(prior)].rstrip()
        elif b.endswith(prior.rstrip()):
            b = b[: -len(prior.rstrip())].rstrip()
        else:
            # The account no longer ends with what that extension recorded
            # appending, so it was edited since. Removing an approximation of
            # it would be guessing at a curator's text, which is the thing
            # #1195 M2 says this must not do; leaving it doubles the
            # paragraph, so the doubling is stated in the record instead.
            edited = True
    if not recorded:
        mine = _own_sentences()
        b = " ".join(s for s in _split_sentences(b) if s not in mine).rstrip()
    terminated = not _ENDS_A_SENTENCE.search(b)
    if terminated:
        # Recorded, not silent (#1195 M3): the account is a curator's text
        # and an edit to it is a fact about the record, small as it is.
        b += "."
    if log.get("run_observed_until") and "Cut at run_observed_until" not in b:
        b += _CUT_BASIS
    added = {k for e in (log.get("run_observed_extended") or []) if isinstance(e, dict)
             for k in (e.get("keys_added") or [])}
    appended = _reasoning_basis(keys, extended=added)
    return b + appended, appended, terminated, edited


def _basis_with(log: dict, keys: set) -> str:
    """The recomputed `run_observed_basis` alone."""
    return _basis_parts(log, keys)[0]


def _refuse_malformed_observation(observed: dict) -> None:
    """An observation that saw malformed measurement events is not evidence
    of the run (#1930/#1934): the numbers beside the counter were computed
    over a transcript the observer could not fully read, so no writer
    records or matches them. The native controller refuses completion on
    the same key; this is the guard for the provenance commands."""
    n = observed.get("malformed_message_events")
    if n:
        raise click.ClickException(
            f"refusing: the observation carries malformed_message_events={n} — {n} assistant/user "
            "transcript event(s) whose message is not a mapping, or result event(s) whose usage is not "
            "complete accounting; the totals beside it were measured over a transcript the observer could "
            "not fully read, so nothing is recorded (#1934/#2004)")
    n = observed.get("overlapping_evidence")
    if n:
        raise click.ClickException(
            f"refusing: the observation carries overlapping_evidence={n} — a message id carried by two "
            "transcripts, a message after a transcript's result, or a repeated result; the files given are "
            "not one invocation each, so nothing is recorded: name one file per invocation (#1972)")
    zero = sorted(k for k in _ACCOUNTING_KEYS | {"malformed_message_events", "overlapping_evidence"}
                  if k in observed and not observed[k])
    if zero:
        raise click.ClickException(
            f"refusing: {zero} at zero — these optional counters are omitted when they count nothing; "
            "leave them out rather than writing 0 (#1998/#2001)")
    tft = observed.get("thinking_from_terminal_results")
    if tft:
        if "turns_with_thinking_tokens" in observed:
            raise click.ClickException(
                "refusing: thinking_from_terminal_results beside turns_with_thinking_tokens — a session total from a "
                "terminal result claims no turn coverage, so the observer never writes both (#1998)")
        if "thinking_tokens" not in observed or tft > (observed.get("usage_from_terminal_result") or 0):
            raise click.ClickException(
                "refusing: thinking_from_terminal_results needs thinking_tokens and cannot exceed "
                "usage_from_terminal_result — an invocation's thinking comes from its terminal result only where "
                "that result finalized its usage (#2000)")


def _extend_run_observed(log: dict, observed: dict, *, recorded_by: str, instrument: str,
                         basis: dict | None = None) -> list[str]:
    """The reviewed route #1010 asked for: a prior observation is extended
    only when every key it already carries recomputes to the same value
    from the same transcripts — the proof that the new keys describe the
    observation on record, not another run — and the extension is written
    down beside it, under `run_observed_extended`, a list so that a second
    extension keeps the first one's trace (#1191 review, S4). Only the
    reasoning keys are added (S2); `instrument` is the caller's statement
    of where the numbers came from (M2), and the record's
    `run_observed_basis` gains the sentence that describes them (M3).
    Returns the keys added."""
    from datetime import datetime, timezone
    _refuse_malformed_observation(observed)
    prior = log["run_observed"]
    differ = {k: (v, observed.get(k)) for k, v in prior.items() if observed.get(k) != v}
    if differ:
        raise click.ClickException(
            "refusing to extend: the recomputed observation disagrees with the "
            f"record on {sorted(differ)} ({differ}); a value that does not "
            "reproduce is not the same observation, so nothing is added")
    added = sorted((set(observed) - set(prior)) & (_REASONING_KEYS | _ACCOUNTING_KEYS))
    ignored = sorted((set(observed) - set(prior)) - _REASONING_KEYS - _ACCOUNTING_KEYS)
    if not added:
        raise click.ClickException("nothing to extend: the recomputation carries no reasoning or accounting key "
                                   "the record lacks"
                                   + (f" (not added, another instrument's: {ignored})" if ignored else ""))
    log["run_observed"] = {**prior, **{k: observed[k] for k in added}}
    entries = log.get("run_observed_extended")
    entries = entries if isinstance(entries, list) else ([entries] if isinstance(entries, dict) else [])
    entry = {"keys_added": added, "instrument": instrument, **(basis or {}),
             "recorded_by": recorded_by,
             "recorded_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat()}
    entries.append(entry)
    log["run_observed_extended"] = entries
    text, appended, terminated, edited = _basis_parts(log, set(log["run_observed"]) & (_REASONING_KEYS | _ACCOUNTING_KEYS))
    # What this extension appended, so the next one removes this text and
    # not a sentence that merely reads like it (#1195 M2).
    entry["basis_added"] = appended
    if terminated:
        entry["basis_terminated"] = "a full stop was added: the account carried no terminal punctuation"
    if edited:
        entry["basis_prior_edited"] = (
            "the account no longer ends with the text a previous extension recorded appending, so it was "
            "edited after that extension; that paragraph is left exactly as it stands and this one is "
            "added after it, rather than guess at which words are the curator's (#1195)")
    log["run_observed_basis"] = text
    return added


#: How launchers have named a project in a subagent's name: the project
#: itself with its underscore dropped, and the abbreviations on disk.
def _transcript_candidates(project: str, label: str, roots: list[Path] | None = None, *, profile=None) -> list[Path]:
    """Subagent transcripts that could be this run's, by name (#1010): a
    launcher names its subagent after the project and the replicate
    (`agent-run-COHORT_X-rep1-…`, `agent-batch-cohortx-rep3-…`) or, for
    the canary that opened an arm, after the project and the word canary
    (`agent-acanary-chorus-agentic-…`). Both config directories are
    searched — the two hold identical copies of some transcripts (#688) —
    and a copy whose bytes another candidate already has is dropped. The
    name is a lead, not a proof: the caller recomputes every prior key
    from each candidate, and only the one that reproduces them is the run."""
    import hashlib as _h
    import re as _re
    # The config directories key their transcripts by the main checkout's
    # path; a worktree's cwd is not it, so the path comes from git.
    import subprocess as _sp
    try:
        common = _sp.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
                         capture_output=True, text=True, check=True).stdout.strip()
        repo = Path(common).parent
    except (OSError, _sp.CalledProcessError):
        repo = Path.cwd().resolve()
    repo_dir = "-" + str(repo).strip("/").replace("/", "-")
    roots = roots if roots is not None else [Path.home() / ".claude" / "projects" / repo_dir,
                                             Path.home() / ".claude-work" / "projects" / repo_dir]
    m = _re.search(r"_rep(\d+)$", label)
    rep = m.group(1) if m else None
    from data_sheets_schema.profiles import active_profile
    aliases = (profile if profile is not None else active_profile()).transcript_name_keys
    keys = aliases.get(project, (project.lower().replace("_", "").replace("-", ""),))
    # A sibling project's longer alias must not be offered as this run.
    others = [k for p, ks in aliases.items() if p != project for k in ks
              if any(key in k and key != k for key in keys)]
    out: list[Path] = []; seen: set[str] = set()
    for root in roots:
        for f in sorted(root.glob("*/subagents/agent-*.jsonl")):
            name = _re.sub(r"-[0-9a-f]{16}$", "", f.stem).lower().replace("_", "").replace("-", "")
            if not any(k in name for k in keys) or any(o in name for o in others):
                continue
            if rep is not None and not _re.search(rf"rep{rep}(?!\d)", name) and not ("canary" in name and rep == "1"):
                continue
            digest = _h.sha256(f.read_bytes()).hexdigest()
            if digest in seen:
                continue
            seen.add(digest); out.append(f)
    return out


def _observe(transcripts: list, bundle, until, receipt, manifest) -> dict:
    """The packaged transcript observer, shared with the command entry point."""
    from data_sheets_schema.agentic_observed import observe
    obs = observe(transcripts, bundle, until, receipt, manifest)
    return {k: v for k, v in obs.items() if not k.startswith("_") and k in _RUN_OBSERVED_FIELDS
            and isinstance(v, int) and not isinstance(v, bool)}


def _observer_sha256() -> str:
    """The instrument's own hash, recorded with every extension (#1191
    review, S1): the observer is what the proof rests on."""
    import hashlib as _h
    from data_sheets_schema import agentic_observed
    return _h.sha256(Path(agentic_observed.__file__).read_bytes()).hexdigest()


@provenance.command('extend-observed')
@click.option('--label', required=True)
@click.option('--project', default=None, help='one project; default every project with a record under the label')
@click.option('--method', default=None, help='run directory family; defaults to the one the label lives in')
@click.option('--transcript', 'given', multiple=True, type=click.Path(exists=True, path_type=Path),
              help='the transcript(s) to read, instead of discovery by name; with --project; at most four, '
                   'every subset of which is tried')
@click.option('--execute', is_flag=True, help='write the extension; without it, report')
def extend_observed(label, project, method, given, execute):
    """Recompute an agentic run's observation from its transcript and the
    bytes it read, and extend `run_observed` with the reasoning keys (#1010).

    Candidates are found by name (`_transcript_candidates`), the bundle is
    the committed version whose md5 the record hashed (`bundle_bytes_for`,
    #1140 — today's file where it still is those bytes), the manifest is
    chunked from it in memory under the record's rule, and the observer is
    `scripts/agentic_observed.py` with the record's own `run_observed_until`
    cut. Exactly one candidate must reproduce every key the record already
    carries; none, or more than one, is a refusal that names them.
    """
    _require_repo_root_cwd("d4d provenance extend-observed")
    from data_sheets_schema.cli.method import resolve_method
    from data_sheets_schema.constants import PROJECTS
    from data_sheets_schema.provenance import record_path_for
    if given and not project:
        raise click.ClickException("--transcript names one run's files; pass --project with it")
    if len(given) > 4:
        raise click.ClickException("--transcript takes at most four files: every subset is tried "
                                   "(a resumed run's pair among them), and 2^n sets is the cost")
    method = method or resolve_method(label, project)
    projects = [project] if project else [p for p in PROJECTS if record_path_for(p, method, label).exists()]
    if not projects:
        raise click.ClickException(f"no record under {method} {label}")
    observer = _observer_sha256()
    for proj in projects:
        try:
            _extend_one(proj, method, label, list(given), execute, observer)
        except click.ClickException as exc:
            # One project's refusal is not another's (#1191 review, S5).
            click.echo(f"{proj} {label}: {exc.message}")


def _extend_one(proj: str, method: str, label: str, given: list, execute: bool, observer: str) -> None:
    import hashlib as _h
    import tempfile as _tf
    from datetime import datetime as _dt

    import yaml as _yaml

    from data_sheets_schema.chunking import dump_manifest, manifest_from_bytes
    from data_sheets_schema.provenance import (GitUnavailable, ProvenanceRecord, bundle_bytes_for,
                                               record_path_for)
    from data_sheets_schema.receipts import receipt_path
    path = record_path_for(proj, method, label)
    data = _yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    tag = f"{proj} {label}"
    if data.get("api_usage"):
        click.echo(f"{tag}: an API-path record; api_usage is its account (#400)"); return
    log = data.get("phase_log") or {}
    prior = log.get("run_observed") if isinstance(log, dict) else None
    if not isinstance(prior, dict) or not prior:
        click.echo(f"{tag}: no run_observed to extend"); return
    # A record carries the measure when it has every estimate key, or when a
    # prior transcript-backed extension added them and found no
    # thinking_tokens to add — the runtime's own count is absent from many
    # transcripts and its absence is a finding, not a gap to retry. Requiring
    # only two of the estimate keys skipped a record for good while it still
    # lacked assistant_turns, thinking_blocks and the character counts
    # (#1195 M4).
    # (#1955: such a record is still observed, because the accounting keys —
    # usage_from_terminal_result, terminal_results_excluded_by_cut — may be
    # what the observation adds; when it adds nothing the command says so.)
    if _REASONING_KEYS <= set(prior) or (
            set(_ESTIMATE_KEYS) <= set(prior) and "thinking_tokens" not in prior
            and any(isinstance(e, dict) and "thinking_tokens" not in (e.get("keys_added") or []) and
                    "transcripts" in e for e in (log.get("run_observed_extended") or []))):
        click.echo(f"{tag}: already carries the reasoning measure; observing for the accounting keys")
    inputs = data.get("inputs") or {}
    bpath, md5 = inputs.get("bundle_path"), inputs.get("bundle_md5")
    if not bpath or not md5:
        click.echo(f"{tag}: the record declares no bundle path and md5; the coverage keys cannot be recomputed"); return
    on_disk = _recorded_path(bpath)               # `~/…` expands (issue 7057)
    if on_disk is not None and on_disk.exists() and _h.md5(on_disk.read_bytes()).hexdigest() == md5:
        raw, basis = on_disk.read_bytes(), {"bundle_basis": {"source": "bundle on disk", "path": bpath}}
    else:
        try:
            found = bundle_bytes_for(bpath, md5=md5, sha256=inputs.get("bundle_sha256"))
        except GitUnavailable as exc:
            click.echo(f"{tag}: bundle drifted and git could not supply the version the record hashed: {exc}"); return
        if found is None:
            click.echo(f"{tag}: bundle drifted and no committed version of {bpath} hashes to the record's md5"); return
        raw, entry = found
        basis = {"bundle_basis": {"source": "git blob", "path": bpath, "commit": entry["commit"],
                                  "md5": entry["md5"], "matched_on": entry.get("matched_on")}}
    rule = ((inputs.get("chunks") or {}).get("rule")) or None
    from data_sheets_schema.profiles import for_record
    # One file under two spellings is one candidate (#1969).
    candidates = list({str(Path(t).resolve()): t for t in given}.values()) if given \
        else _transcript_candidates(proj, label, profile=for_record(data))
    if not candidates:
        click.echo(f"{tag}: no transcript found by name for this project and replicate"); return
    # A killed-and-resumed run has two transcripts under one name and
    # its observation summed them (#688): every single file is tried,
    # then every set of files sharing a name, oldest first.
    sets: list[list[Path]] = [[t] for t in candidates]
    if given:
        # Every subset of the files given, oldest first (#1191 review, S6)
        from itertools import combinations
        ordered = sorted(candidates, key=lambda t: t.stat().st_mtime)
        for n in range(2, len(ordered) + 1):
            sets += [list(c) for c in combinations(ordered, n)]
    else:
        import re as _re
        from itertools import combinations
        by_name: dict[str, list[Path]] = {}
        for t in candidates:
            by_name.setdefault(_re.sub(r"-[0-9a-f]{16}$", "", t.stem), []).append(t)
        for v in by_name.values():
            if len(v) < 2:
                continue
            ordered = sorted(v, key=lambda t: t.stat().st_mtime)
            if len(ordered) <= _MAX_AUTOMATIC_GROUP:
                # Every subset, not only the whole group: three files under
                # one launcher name include a valid resumed pair the group
                # itself is not (#1195 M7).
                for n in range(2, len(ordered) + 1):
                    sets += [list(c) for c in combinations(ordered, n)]
            else:
                sets.append(ordered)
                click.echo(f"{tag}: {len(ordered)} transcripts share the name "
                           f"{_re.sub(r'-[0-9a-f]{16}$', '', ordered[0].stem)}; only each single file and "
                           "the whole group are tried — pass --transcript to try a particular set")
    until_s = log.get("run_observed_until")
    until = _dt.fromisoformat(str(until_s).replace("Z", "+00:00")) if until_s else None
    receipt = receipt_path(path.parent, proj)
    with _tf.TemporaryDirectory() as tmp:
        tb = Path(tmp) / Path(bpath).name; tb.write_bytes(raw)
        tm = Path(tmp) / "chunks.yaml"; tm.write_text(dump_manifest(manifest_from_bytes(raw, tb.name, rule)), encoding="utf-8")
        results = []
        for ts in sets:
            obs = _observe(ts, tb, until, receipt if receipt.exists() else None, tm if receipt.exists() else None)
            differ = sorted(k for k, v in prior.items() if obs.get(k) != v)
            # Not evidence, whatever it reproduces (#1934/#1972); kept apart
            # from the prior-field mismatches the statistics count (#1985).
            refused = [bad for bad in ("malformed_message_events", "overlapping_evidence") if obs.get(bad)]
            results.append((ts, obs, differ, refused))
    matches = [(ts, obs) for ts, obs, differ, refused in results if not differ and not refused]
    if len(matches) != 1:
        click.echo(f"{tag}: {len(matches)} of {len(results)} candidate transcript set(s) reproduce every prior key"
                   + ("; nothing written" if execute else ""))
        for ts, obs, differ, refused in results:
            click.echo(f"   {' + '.join(t.name for t in ts)}: " + ("reproduces" if not differ and not refused else
                       ", ".join(([f"refused: {', '.join(f'{k}={obs[k]}' for k in refused)}"] if refused else [])
                                 + (["differs on " + ", ".join(f"{k} {prior[k]}→{obs.get(k)}" for k in differ)] if differ else []))))
        return
    ts, obs = matches[0]
    results = [(cand, o, differ) for cand, o, differ, _refused in results]
    # What the losing candidates reproduced, so the identification can be
    # audited from the record rather than by replaying a candidate pool that
    # has since changed (#1195 S8). `best_other_reproduces` is how many of the
    # record's prior keys the closest non-matching set got; null where the
    # winner was the only candidate.
    others = [len(prior) - len(differ) for cand, _o, differ in results if cand is not ts]
    # Not every prior key identifies a transcript: `bundle_lines_total` is the
    # bundle's and `receipt_chunks_total` the manifest's, so every candidate
    # reproduces them. A discriminating key is one at least two candidate sets
    # disagree on, and it is the count over those that says how far the winner
    # stood from the field.
    disc = sorted(k for k in prior
                  if len({str(o.get(k)) for _c, o, _d in results}) > 1) if len(results) > 1 else []
    others_disc = [sum(1 for k in disc if o.get(k) == prior[k])
                   for cand, o, _d in results if cand is not ts]
    # Identities, not basenames (#1959): a name is the same under both
    # config roots and identifies no bytes. Hashed once per file and only
    # now that a unique candidate survives (#1971).
    digests: dict = {}
    def _digest(t):
        key = str(Path(t).resolve())
        if key not in digests:
            digests[key] = _h.sha256(t.read_bytes()).hexdigest()
        return digests[key]
    identification = {"sets_tried": len(results), "prior_keys": len(prior),
                      "discriminating_keys": disc,
                      "best_other_reproduces": max(others) if others else None,
                      "best_other_reproduces_discriminating": max(others_disc) if others_disc else None}
    added = sorted((set(obs) - set(prior)) & (_REASONING_KEYS | _ACCOUNTING_KEYS))   # the set --execute writes (round 2, S4; #1956)
    if not added:
        click.echo(f"{tag}: nothing to extend: {' + '.join(t.name for t in ts)} reproduces {len(prior)} prior key(s) "
                   "and adds nothing; the record already carries every reasoning and accounting key the observation has")
        return
    click.echo(f"{tag}: {' + '.join(t.name for t in ts)} reproduces {len(prior)} prior key(s); adds {added}")
    if not execute:
        click.echo("   (report only; --execute writes the extension)"); return
    _extend_run_observed(log, obs, recorded_by="d4d provenance extend-observed (#1010)",
                         instrument="the transcript's reasoning measure (#1000/#1011), recomputed by "
                                    "data_sheets_schema/agentic_observed.py from the transcripts named on the bytes the "
                                    "record hashed, "
                                    + ("under the record's own run_observed_until cut"
                                       if until is not None else
                                       "over the whole transcript: the record records no cut")
                                    + "; every prior key reproduced exactly",
                         # The bytes, not the basename: two different files can
                         # carry one name under the two config roots, and a
                         # name alone neither says which was read nor detects a
                         # later edit (#1195 M6).
                         basis={"identification": identification,
                                "transcripts": [t.name for t in ts],
                                "transcript_sha256": {t.name: _digest(t) for t in ts},
                                "observer_sha256": observer, **basis})
    ProvenanceRecord(data=data).write(path)
    click.echo(f"   wrote {path}")


@provenance.command('annotate-observed')
@click.option('--project', required=True)
@click.option('--method', required=True)
@click.option('--label', required=True)
@click.option('--run', 'run_observed', required=True,
              help='JSON object of aggregate totals the orchestrator observed '
                   'for the whole run, e.g. \'{"total_tokens": 481000, '
                   '"tool_uses": 220, "duration_ms": 5400000}\'. Keys are '
                   'validated like a phase\'s observed block.')
@click.option('--until', 'until', default=None,
              help='ISO timestamp at which the observation was cut, when the '
                   'agent kept acting after its run completed. Recorded as '
                   'run_observed_until so the totals can be reproduced from '
                   'the transcript with the same cut.')
@click.option('--extend', is_flag=True,
              help='extend a prior run_observed with new keys (#1010): every key the '
                   'record already carries must recompute to the same value in --run, '
                   'which is the proof it is the same observation; the extension is recorded')
def annotate_observed(project, method, label, run_observed, until, extend):
    """Add run-level observed totals to an existing record (#681 follow-on).

    The two-speakers model, applied where four-phase project-agent mode leaves
    it: the run records its own phases (which it knows) and cannot know its
    accounting (#400); the orchestrator that launched it as one subagent
    observes aggregate totals for the whole run — a single boundary, so
    per-phase observed blocks would claim a measurement nobody made. This
    command lets the launcher add exactly what it saw, after the run has
    written its own record, without retyping any of the run's flags: it edits
    the phase_log in place. The record's `validation` block rides along
    verbatim — the loaded data already carries it, so the re-record
    carry-forward check never runs on this path; that is safe because
    annotation changes no artifact and staleness is re-derived from the
    artifact hashes at read time, but it is carriage, not re-verification.
    """
    import json

    _require_repo_root_cwd("d4d provenance annotate-observed")
    from data_sheets_schema.provenance import (ProvenanceRecord,
                                               record_path_for)
    try:
        observed = json.loads(run_observed)
    except json.JSONDecodeError as exc:
        raise click.BadParameter(f"--run is not valid JSON: {exc}") from exc
    if (not isinstance(observed, dict) or not observed
            or not set(observed) <= _RUN_OBSERVED_FIELDS):
        raise click.BadParameter(
            f"--run must be a non-empty object with keys from "
            f"{sorted(_RUN_OBSERVED_FIELDS)}")
    bad = {k: v for k, v in observed.items()
           if not isinstance(v, int) or isinstance(v, bool) or v < 0}
    if bad:
        raise click.BadParameter(
            f"--run values must be non-negative integers as measured, "
            f"got {bad}")
    _refuse_malformed_observation(observed)

    path = record_path_for(project, method, label)
    if not path.exists():
        raise click.ClickException(
            f"no record at {path} — annotate after the run has recorded, "
            "not instead of it: this command adds the orchestrator's "
            "observation to the run's own account, it does not create one.")
    import yaml as _yaml
    data = _yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if data.get("api_usage"):
        raise click.ClickException(
            "this is an API-path record: api_usage already accounts for "
            "every call, per phase and with an input/output split. A "
            "run_observed block on top of it would double-count the same "
            "spend under a coarser basis (#400).")
    log = data.get("phase_log")
    if not isinstance(log, dict):
        raise click.ClickException(
            "the record has no phase_log — a run that attested no phases "
            "has no account for this observation to annotate. Have the "
            "run re-record with --phase first (an agentic run; an API "
            "record would have been refused above).")
    prior = log.get("run_observed")
    if observed.get("terminal_results_excluded_by_cut") and not (until or log.get("run_observed_until")):
        raise click.ClickException(
            "terminal_results_excluded_by_cut is positive but no cut is given or recorded: the marker says a "
            "finalized result fell outside run_observed_until, so pass --until or annotate a record that carries "
            "one (#1963)")
    if extend and prior is not None and until and until != log.get("run_observed_until"):
        raise click.ClickException(
            f"--until {until} is not the record's own cut ({log.get('run_observed_until') or 'none'}); an "
            "extension adds keys to the observation on record and keeps its cut (#1191 round 2, S2)")
    if extend and prior is not None and prior == observed:
        click.echo(f"{path}: already carries every key given; nothing to extend and nothing changed")
        return
    if prior is not None and prior != observed and extend:
        _extend_run_observed(log, observed, recorded_by="d4d provenance annotate-observed --extend (#1010)",
                             instrument="values supplied on the command line by the launcher (--run); the prior "
                                        "keys reproduced exactly, which is the only proof this route offers — "
                                        "no transcript was read and no bundle hashed by this command")
        rec = ProvenanceRecord(data=data)
        out = rec.write(path)
        click.echo(f"✓ {out} (extended; run_observed_until and run_observed_basis kept)")
        for v in rec.conformance:
            click.echo(f"  ⚠️  {v}")
        return
    elif prior is not None and prior != observed:
        raise click.ClickException(
            f"the record already carries run_observed {prior}. An "
            "observation is made once; silently replacing it would drop "
            "measurements without trace. If the prior value is wrong, "
            "remove it in a reviewed edit that says why; to add the reasoning "
            "keys to an observation that reproduces, pass --extend (#1010).")
    else:
        log["run_observed"] = observed
    if until:
        log["run_observed_until"] = until
    # A cut the record carries is never removed by a call that did not name
    # one (#1191 rounds 1 and 2, M1): the cut is part of the observation.
    log["run_observed_basis"] = (_RUN_OBSERVED_BASIS + (_CUT_BASIS if log.get("run_observed_until") else "")
                                 + _reasoning_basis(set(observed) & (_REASONING_KEYS | _ACCOUNTING_KEYS),
                                                    extended={k for e in (log.get("run_observed_extended") or [])
                                                              if isinstance(e, dict) for k in (e.get("keys_added") or [])}))
    rec = ProvenanceRecord(data=data)
    out = rec.write(path)
    click.echo(f"✓ {out}")
    for v in rec.conformance:
        click.echo(f"  ⚠️  {v}")
    if rec.conformance_failure:
        click.echo(f"  ⚠️  conformance not established: "
                   f"{rec.conformance_failure} — an unchecked record is "
                   "not a passing one (#613)")


@provenance.command()
@click.option('--verified-label', 'verified', multiple=True,
              help='Run labels whose input bytes are known unchanged; may repeat.')
@click.option('--dry-run', is_flag=True)
def backfill(verified, dry_run):
    """Create missing provenance records for runs already on disk.

    Existing records are kept byte-for-byte: reconstruction cannot recover
    their runtime identities, accounting, prompt/phase evidence or receipt
    expectations (#1456). Use the targeted annotation and recovery commands
    to enrich an existing record under their individual evidence checks.
    Missing records with API recovery journals or an active API writer are
    deferred: reconstructing them would discard observed generation evidence.

    Refuses to run from anywhere but the repository root. For a missing
    record, fields that cannot honestly be recovered are listed under
    `unrecoverable`. Pass --verified-label only for runs whose input bytes
    are known unchanged, so their input hashes can be recorded.
    """
    _require_repo_root_cwd("d4d provenance backfill")
    from data_sheets_schema.provenance import build_record, record_path_for
    from data_sheets_schema.runs import discover

    from contextlib import nullcontext
    from data_sheets_schema.usage_ledger import (
        UsageLedgerError, exclusive_outputs, recovery_files,
    )

    written = proposed = kept = deferred = 0
    for run in discover():
        if run.is_core or run.deterministic:
            continue
        for project in run.projects:
            concat_dir = run.path.parent.parent
            target = record_path_for(project, run.method, run.label, concat_dir=concat_dir)
            if target.exists():
                click.echo(f"  kept existing {target}")
                kept += 1
                continue
            try:
                # Share the API writer's provenance lock through publication.
                # A dry run only reads; it never creates a lock or directory.
                with nullcontext() if dry_run else exclusive_outputs((target,)):
                    if target.exists():
                        click.echo(f"  kept existing {target}")
                        kept += 1
                        continue
                    pending = recovery_files(target.parent, project)
                    if pending:
                        click.echo(f"  deferred {target}: API recovery evidence exists "
                                   f"({', '.join(path.name for path in pending)})")
                        deferred += 1
                        continue
                    rec = build_record(project, run.method, run.label,
                                       mode="reconstructed", input_verified=run.label in verified,
                                       concat_dir=concat_dir)
                    n_unrec = len(rec.data.get("unrecoverable") or [])
                    if dry_run:
                        click.echo(f"  would write {target}  ({n_unrec} unrecoverable)")
                        proposed += 1
                    else:
                        # Also preserve a non-cooperating writer's complete record.
                        import os
                        import tempfile
                        target.parent.mkdir(parents=True, exist_ok=True)
                        with tempfile.TemporaryDirectory(prefix=".backfill-", dir=target.parent) as temporary:
                            staged = Path(temporary) / target.name
                            rec.write(staged)
                            try:
                                os.link(staged, target)
                            except FileExistsError:
                                click.echo(f"  kept existing {target}")
                                kept += 1
                                continue
                        from data_sheets_schema.schema_cache import forget
                        forget(target)
                        click.echo(f"  ✓ {target}  ({n_unrec} unrecoverable)")
                        written += 1
            except UsageLedgerError as exc:
                click.echo(f"  deferred {target}: {exc}")
                deferred += 1
    click.echo(f"\n{'would write' if dry_run else 'wrote'} "
               f"{proposed if dry_run else written} record(s); kept {kept} existing record(s); "
               f"deferred {deferred} API generation(s)")


@provenance.command('reasoning')
@click.option('--method', default=None, help='limit to one method')
@click.option('--project', default=None)
@click.option('--label', default=None, help='limit to one run label')
@click.option('--path', type=click.Path(), default=None,
              help='read one reasoning log directly instead of discovering runs')
def reasoning_cmd(method, project, label, path):
    """Summarise captured model reasoning for generation runs.

    Reports presence and availability separately on purpose. A request that
    names no thinking display, as every API-arm request, receives each thinking
    block signed but empty on the Opus 5 family, so a summary that conflated
    the two would read as "no reasoning happened" when what actually happened
    is that no text was requested (#2542). The quantitative traces left are the
    token estimate and, since #999, the endpoint's own thinking-token count
    (#2625).
    """
    from pathlib import Path as _Path

    from data_sheets_schema import reasoning as _reasoning
    from data_sheets_schema.api_runner import CONCAT_DIR
    from data_sheets_schema.runs import discover

    logs: list[_Path] = []
    if path:
        logs = [_Path(path)]
    else:
        for run in discover():
            # `discover` yields the full and _core methods as separate runs
            # over one reasoning log, so counting both doubles every figure.
            if run.is_core or run.deterministic:
                continue
            if method and run.method != method:
                continue
            if label and run.label != label:
                continue
            for proj in run.projects:
                if project and proj != project:
                    continue
                logs.append(_corpus_path(CONCAT_DIR) / f"{run.method}_core" / run.label /
                            f"{proj}_reasoning.jsonl")

    # Classify the runs that produced no log, rather than printing one message
    # for three different situations (#400).
    import collections as _collections

    import yaml as _yaml

    from data_sheets_schema import reasoning as _r
    from data_sheets_schema.provenance import record_path_for
    why: _collections.Counter = _collections.Counter()
    recovered: list = []
    for candidate in logs:
        proj = candidate.name.replace("_reasoning.jsonl", "")
        run_label = candidate.parent.name
        base = candidate.parent.parent.name
        runtime = None
        data: dict = {}
        rec = record_path_for(proj, base, run_label)
        if rec.exists():
            try:
                data = _yaml.safe_load(rec.read_text(encoding="utf-8")) or {}
                runtime = (data.get("model") or {}).get("agent_runtime")
            except (_yaml.YAMLError, OSError, UnicodeDecodeError, AttributeError):
                runtime, data = None, {}
        phase_log = data.get("phase_log") if isinstance(data, dict) else None
        observed = phase_log.get("run_observed") if isinstance(phase_log, dict) else None
        status = _r.log_status(runtime, run_label, candidate.exists(), observed)
        why[status] += 1
        if status == _r.RECOVERED:
            recovered.append((proj, run_label, observed))

    logs = [p for p in logs if p.exists()]
    if recovered:
        from data_sheets_schema.agentic_observed import (
            is_truncated_streaming_snapshot,
            payload_tokens_floor,
        )

        # The agentic arm's measure, read from the orchestrator's transcript
        # observation (#1000): output tokens per run, the runtime's own
        # thinking count where the transcript carries it, the estimate
        # otherwise. Cache-inclusive runner accounting — reported apart from
        # the API path's billed log, never averaged with it.
        click.echo(f"{len(recovered)} agentic run(s) with a transcript-derived reasoning measure "
                   "(run_observed; the runtime's own finalized accounting where the row says so, "
                   "per-message snapshots otherwise):")
        for proj, run_label, obs in recovered:
            counted = obs.get("thinking_tokens")
            parts = [f"{k} {obs[k]}" for k in ("assistant_turns", "output_tokens", "thinking_blocks")
                     if obs.get(k) is not None]
            if obs.get("usage_from_terminal_result"):
                parts.append(f"finalized by the runtime for {obs['usage_from_terminal_result']} session(s)")
            if obs.get("terminal_results_without_usage"):
                parts.append(f"⚠️  {obs['terminal_results_without_usage']} terminal result(s) without usage: those "
                             "invocations rest on snapshots, unfinalized")
            if obs.get("terminal_results_excluded_by_cut"):
                parts.append(f"⚠️  {obs['terminal_results_excluded_by_cut']} finalized result(s) set aside by the "
                             "cut: the messages they would have covered rest on snapshots")
            if counted is not None:
                turns = obs.get("turns_with_thinking_tokens")
                parts.append(f"thinking_tokens {counted} (" + (
                    f"{turns} turn(s) counted" if turns is not None else
                    f"includes the terminal session total of {obs['thinking_from_terminal_results']} invocation(s); no turn coverage"
                    if obs.get("thinking_from_terminal_results") else
                    "no turn coverage recorded") + ")")
            elif obs.get("reasoning_tokens_estimate") is not None:
                parts.append(f"estimate {obs['reasoning_tokens_estimate']} (no thinking_tokens in this transcript)")
            if is_truncated_streaming_snapshot(obs):
                parts.append(
                    (f"⚠️  lower_bound: {obs['invocations_snapshot_lower_bound']} invocation(s) rest on truncated "
                     "streaming snapshots"
                     if obs.get("invocations_snapshot_lower_bound") else
                     f"⚠️  lower_bound: output_tokens ({obs.get('output_tokens')}) < "
                     f"payload floor ({payload_tokens_floor(obs)})")
                    + "; output_tokens, reasoning_tokens_estimate, and thinking_tokens are "
                    "lower bounds (#5047)"
                )
            click.echo(f"   {proj:<9} {run_label}  " + "  ".join(parts))
    if not logs:
        if not recovered:
            click.echo("No reasoning logs found for the selection.")
        if why[_r.OBSERVATION_INVALID]:
            click.echo(f"   ⚠️  {why[_r.OBSERVATION_INVALID]} run(s): the recorded observation saw "
                       "malformed or overlapping transcript events (malformed_message_events, "
                       "overlapping_evidence); its numbers are not a measure of the run and are not "
                       "reported (#1948/#1972).")
        if why[_r.NO_LOG_RUNTIME]:
            click.echo(f"   {why[_r.NO_LOG_RUNTIME]} run(s): a Claude Code "
                       "run with no transcript-derived measure recorded — the "
                       "subagent cannot report its own accounting, but its "
                       "transcript can be read (scripts/agentic_observed.py, "
                       "then `d4d provenance annotate-observed`; #1000). A "
                       "log carrying only the effort level would look "
                       "comparable with the API path's and would not be (#400).")
        if why[_r.NO_LOG_PREDATES]:
            click.echo(f"   {why[_r.NO_LOG_PREDATES]} run(s): predate reasoning "
                       f"capture ({_r.CAPTURE_FROM}). Unrecoverable rather "
                       "than unverified.")
        if why[_r.NO_LOG_MISSING]:
            click.echo(f"   ⚠️  {why[_r.NO_LOG_MISSING]} run(s): an API run "
                       "after capture existed, with no log. That is a defect, "
                       "not a limitation.")
        return
    if why[_r.NO_LOG_RUNTIME] or why[_r.NO_LOG_PREDATES] or why[_r.NO_LOG_MISSING] or recovered \
            or why[_r.OBSERVATION_INVALID]:
        click.echo(f"{len(logs)} log(s); {len(recovered)} agentic run(s) recovered from "
                   f"transcripts, {why[_r.OBSERVATION_INVALID]} with an invalid observation, "
                   f"{why[_r.NO_LOG_RUNTIME]} agentic with no measure, "
                   f"{why[_r.NO_LOG_PREDATES]} predating capture, "
                   f"{why[_r.NO_LOG_MISSING]} missing.")
        click.echo("   A run with no log has not spent zero reasoning; it has "
                   "no measurement. Do not average the two (#400).\n")

    total: list[dict] = []
    skipped = 0
    for p in sorted(logs):
        entries, unreadable = _reasoning.read_lenient(p)
        total.extend(entries)
        skipped += len(unreadable)
        s = _reasoning.summarise(entries)
        click.echo(f"\n{p}")
        if unreadable:
            # A partial line from a run killed mid-write, or a corrupt one (a bad byte,
            # deep nesting, a non-object): named, not fatal (#2695, #2795).
            click.echo(f"  ⚠️  {len(unreadable)} line(s) that are not a readable entry, skipped: "
                       f"{', '.join(map(str, unreadable))}")
        if not entries:
            # A log created but never written, e.g. by a run killed at once (#2667),
            # or one whose only lines are unreadable, named above (#2766).
            click.echo("  entries 0")
            continue
        click.echo(f"  entries {s['entries']}, with a reasoning block "
                   f"{s['with_reasoning_block']}, with reasoning text "
                   f"{s['with_reasoning_text']}")
        if s.get('reasoning_tokens_estimate_total'):
            click.echo(f"  reasoning tokens (estimated) "
                       f"{s['reasoning_tokens_estimate_total']:,} total, "
                       f"{s['reasoning_tokens_estimate_max']:,} max")
        if s['truncated']:
            click.echo(f"  ⚠️  {s['truncated']} response(s) stopped at "
                       f"max_tokens")
        if s.get('with_unusable_counter'):
            click.echo(f"  ⚠️  {s['with_unusable_counter']} entr(y/ies) with a counter that is not "
                       "an integer count; those counters are left out of the sums (#2722)")
        if s.get('phases_without_reasoning'):
            click.echo(f"  no thinking block on: {', '.join(s['phases_without_reasoning'])}")
        if s.get('full_phase_without_reasoning'):
            click.echo("  ⚠️  the full phase returned no thinking block — a legal "
                       "adaptive outcome, and a different generation regime from "
                       "a full phase that thought; mark the row, do not average it "
                       "in silently (#1047)")
        if s.get('estimate_over_observed_zero'):
            click.echo("  ⚠️  estimate over an observed 0 on: "
                       f"{', '.join(s['estimate_over_observed_zero'])} — text-length "
                       "error, not reasoning"
                       + (f"; median |estimate_error| where the count is above 0: "
                          f"{s['estimate_error_median']:,}" if s.get('estimate_error_median') else ""))

    # Every selected log empty: nothing to aggregate (#2692). Logs that hold only
    # unreadable lines are not empty, and the count says so (#2742).
    if len(logs) > 1 and (total or skipped):
        s = _reasoning.summarise(total)
        click.echo(f"\n{len(logs)} log(s), {s['entries']} entries, "
                   f"{s.get('with_reasoning_text', 0)} with reasoning text"
                   + (f", {skipped} unreadable line(s) skipped" if skipped else ""))
    if total and not any(e.get('reasoning_available') for e in total):
        if skipped:
            # A skipped line may have held the block or text the diagnosis below
            # finds absent (#2721).
            click.echo(f"\n{skipped} unreadable line(s) skipped: what follows describes "
                       "the readable entries only.")
        # Only a list of blocks with a text type is scanned; anything else a corrupt line
        # holds is not a block (#2722).
        kinds = {b.get('type') for e in total
                 for b in (e.get('blocks') if isinstance(e.get('blocks'), list) else [])
                 if isinstance(b, dict) and isinstance(b.get('type'), str)}
        if any(e.get('reasoning_present') for e in total) and kinds == {'redacted_thinking'}:
            # Encrypted by the provider's safety redaction whatever the display (#2666).
            click.echo("\nNo reasoning text was available in any entry. The thinking "
                       "blocks were redacted by the provider, which no display recovers.")
        elif any(e.get('reasoning_present') for e in total):
            click.echo("\nNo reasoning text was available in any entry. The blocks "
                       "are signed but empty because the requests named no thinking "
                       "display; a request naming display 'summarized' receives a "
                       "summary, as observed on CBORG's unprefixed claude-opus-5 route; the "
                       "google/ routes have not been sent a display (#2542, #2691, #2703).")
            if 'redacted_thinking' in kinds:
                # Both kinds: say which cause applies to which (#2693).
                click.echo("Some blocks were instead redacted by the provider, which no "
                           "display recovers.")
        else:
            # No block at all: thinking was skipped or not requested, so the
            # display is not why there is no text (#2626).
            click.echo("\nNo entry returned a thinking block, so there is no "
                       "reasoning text to report.")


@provenance.command("backfill-effort")
@click.option('--execute', is_flag=True,
              help='write the records; without it this reports and changes nothing')
@click.option('--method', default=None, help='restrict to one method directory')
@click.option('--label', default=None, help='restrict to one run label')
def backfill_effort(execute, method, label):
    """Record the reasoning effort a run's own model route already names (#448).

    `_effort_from_route` runs only when a record is built, so records written
    before it existed name `google/claude-opus-5-high` and carry no
    `reasoning_effort`. The information was in the route all along; nothing read
    it.

    This adds no claim the record was not already making — the route is in the
    record, and the effort is read off it — so the value is recorded as
    **observed** and does not enter `unverified`. That is what makes a bulk pass
    defensible here and not, say, for temperature.

    Reports by default and writes only under --execute, because rewriting
    records should be a deliberate reviewable commit rather than a side effect.
    """
    from pathlib import Path

    from data_sheets_schema.provenance import (
        CONCAT_DIR, apply_observed_effort, observed_effort_gap,
    )

    paths = sorted(_corpus_path(CONCAT_DIR).glob("*_core/*/*_provenance.yaml"))
    if method:
        base = method[:-5] if method.endswith("_core") else method
        paths = [p for p in paths if p.parts[-3] == f"{base}_core"]
    if label:
        paths = [p for p in paths if p.parts[-2] == label]

    gaps = [g for g in (observed_effort_gap(Path(p)) for p in paths) if g]
    if not gaps:
        click.echo(f"{len(paths)} record(s) examined; none has an effort its "
                   "route names but it does not carry.")
        return

    by_route: dict[str, int] = {}
    for g in gaps:
        by_route[f"{g['route']} -> {g['effort']}"] = (
            by_route.get(f"{g['route']} -> {g['effort']}", 0) + 1)

    verb = "updating" if execute else "would update"
    click.echo(f"{len(paths)} record(s) examined, {len(gaps)} {verb}:")
    for route, n in sorted(by_route.items()):
        click.echo(f"   {route:44} {n}")

    if not execute:
        click.echo("\nNothing written. Re-run with --execute to apply.")
        return

    written = 0
    for g in gaps:
        if apply_observed_effort(g["path"]) is not None:
            written += 1
    click.echo(f"\n{written} record(s) updated. The value is observed — read "
               "from the route the record already carried — so it is not "
               "listed under `unverified`.")


@provenance.command("backfill-effort-basis")
@click.option('--execute', is_flag=True,
              help='write the records; without it this reports and changes nothing')
@click.option('--label', default=None, help='restrict to one run label')
def backfill_effort_basis(execute, label):
    """Say where each recorded reasoning effort came from (#470).

    Every honestly-derived effort carries a basis — read from the route,
    observed against CLAUDE_EFFORT, or asserted by the generating agent. A value
    with no basis cannot be placed on that ladder, and anything grouping runs by
    effort reads it as a third condition alongside `high` and absent.

    Two actions, reported separately because they are opposite:

    \b
      record_basis      the value is real and stays; the basis is added
      drop_placeholder  the value names no effort ('default') and is removed

    The second is a deletion. It is never bundled into the first's count, and it
    writes an `unverified` entry naming the gap it leaves.
    """
    from pathlib import Path

    from data_sheets_schema.provenance import (
        CONCAT_DIR, apply_effort_basis, effort_basis_gap,
    )

    paths = sorted(_corpus_path(CONCAT_DIR).glob("*_core/*/*_provenance.yaml"))
    if label:
        paths = [p for p in paths if p.parts[-2] == label]

    gaps = [g for g in (effort_basis_gap(Path(p)) for p in paths) if g]
    if not gaps:
        click.echo(f"{len(paths)} record(s) examined; every recorded effort "
                   "already says where it came from.")
        return

    by_action: dict[str, list] = {}
    for g in gaps:
        by_action.setdefault(g["action"], []).append(g)

    verb = "applying" if execute else "would apply"
    click.echo(f"{len(paths)} record(s) examined, {len(gaps)} {verb}:")
    for action, items in sorted(by_action.items()):
        routes = sorted({str(i["route"]) for i in items})
        click.echo(f"   {action:18} {len(items):3}   "
                   f"effort={sorted({str(i['effort']) for i in items})}   "
                   f"route={routes}")

    if not execute:
        click.echo("\nNothing written. Re-run with --execute to apply.")
        return

    counts: dict[str, int] = {}
    for g in gaps:
        applied = apply_effort_basis(g["path"])
        if applied:
            counts[applied["action"]] = counts.get(applied["action"], 0) + 1
    for action, n in sorted(counts.items()):
        click.echo(f"\n{n} record(s): {action}")
    if counts.get("drop_placeholder"):
        click.echo("   A value was removed, not corrected. Each such record now "
                   "names the gap under `unverified`.")


@provenance.command("backfill-prompts")
@click.option('--execute', is_flag=True,
              help='write the records; without it this reports and changes nothing')
@click.option('--label', default=None, help='restrict to one run label')
def backfill_prompts(execute, label):
    """Recover prompts for historical runs, as of each run's own commit (#399).

    A resolver, not a --prompt flag. The honest answer differs per run, so an
    operator asserting a hash by hand is exactly what must not be possible.

    \b
      recovered                    the header names a file; bytes taken at the
                                   run's commit
      no_prompt_header             supplied inline, never saved — stays null
      no_commit_at_or_before_run   the file did not exist yet
      already_recorded             left alone

    The hash is of the bytes at the run's commit, never today's:
    `d4d_generic_arm_prompt.md` was edited the day after the runs that name it,
    so today's hash would assert they used a prompt that did not yet exist.
    """
    from data_sheets_schema.provenance import (
        HISTORICAL_RECOVERED, apply_historical_prompt, resolve_historical_prompt,
    )
    from data_sheets_schema.runs import discover, is_complete

    targets = []
    for run in discover():
        if run.is_core or run.deterministic:
            continue
        if label and run.label != label:
            continue
        for proj in run.projects:
            if not is_complete(run.method, run.label, proj):
                continue
            targets.append((proj, run.method, run.label))

    outcomes = {}
    for proj, method, lab in targets:
        r = resolve_historical_prompt(proj, method, lab)
        outcomes.setdefault(r["status"], []).append((proj, method, lab, r))

    verb = "recovering" if execute else "would recover"
    for status, items in sorted(outcomes.items()):
        click.echo(f"   {status:28} {len(items):4}")
    recoverable = outcomes.get(HISTORICAL_RECOVERED, [])
    if not recoverable:
        click.echo("\nNothing to recover.")
        return
    commits = sorted({i[3]['commit'][:12] for i in recoverable})
    click.echo(f"\n{len(recoverable)} record(s) {verb}, from commit(s) "
               f"{', '.join(commits)}")
    if not execute:
        click.echo("Nothing written. Re-run with --execute to apply.")
        return
    n = sum(1 for proj, method, lab, _ in recoverable
            if apply_historical_prompt(proj, method, lab) is not None)
    click.echo(f"{n} record(s) updated, each naming the commit its hash is of.")


@provenance.command("backfill-bundle-md5")
@click.option('--execute', is_flag=True,
              help='write the records; without it this reports and changes nothing')
@click.option('--label', default=None, help='restrict to one run label')
def backfill_bundle_md5(execute, label):
    """Recover `inputs.bundle_md5` for records that predate md5 recording (#1121).

    By proof, not by commit: each such record carries `inputs.bundle_sha256`
    of the bytes it consumed, and the md5 is taken from the committed version
    of the bundle whose sha256 equals it. `repo.commit` is not used — those
    runs read bundles regenerated in a dirty tree, and the bytes at the
    recorded commit are an older version the run never read.

    \b
      recovered                            a committed version matches the sha256
      already_recorded                     left alone
      no_bundle_path / no_bundle_sha256    nothing to prove against
      no_blob_matches_the_recorded_sha256  the bytes are in no reachable commit
      git_unavailable / record_unreadable  the tool could not look, which is
                                           not a finding about the corpus
    Archived records under data/ATTIC are outside CONCAT_DIR and not visited.
    """
    _require_repo_root_cwd("d4d provenance backfill-bundle-md5")   # CONCAT_DIR is repo-relative
    from data_sheets_schema.provenance import (
        BUNDLE_MD5_RECOVERED, CONCAT_DIR, _REPO_ROOT, apply_bundle_md5, resolve_bundle_md5,
    )
    # One root for the whole operation: records are read from the cwd and
    # git history from the package's own checkout; a `d4d` resolving to a
    # worktree's src while run from another checkout would prove one tree's
    # md5 against another's history (#1132 round 2).
    from data_sheets_schema.corpus import root as corpus_root
    if (Path.cwd().resolve() != _REPO_ROOT.resolve()
            or corpus_root().resolve() != _REPO_ROOT.resolve()):
        raise click.ClickException(
            f"the package is installed from {_REPO_ROOT} but the cwd is {Path.cwd()}; "
            "run this from the checkout the package resolves to")
    # Every provenance record on disk, not `discover()`'s view of it: a core
    # record whose full counterpart is absent is invisible to discover()
    # (#1129 review, finding 6 — one such record exists today).
    outcomes: dict[str, list] = {}
    for path in sorted(CONCAT_DIR.glob("*_core/*/*_provenance.yaml")):
        if label and path.parent.name != label:
            continue
        r = resolve_bundle_md5(path)
        outcomes.setdefault(r["status"], []).append((path, r))
    verb = "recovering" if execute else "would recover"
    for status, items in sorted(outcomes.items()):
        click.echo(f"   {status:40} {len(items):4}")
    recoverable = outcomes.get(BUNDLE_MD5_RECOVERED, [])
    if not recoverable:
        click.echo("\nNothing to recover.")
        return
    dates = sorted({r["date"] for _, r in recoverable})
    click.echo(f"\n{len(recoverable)} record(s) {verb}, from bundle versions committed on {', '.join(dates)}")
    if not execute:
        click.echo("Nothing written. Re-run with --execute to apply.")
        return
    n = sum(1 for path, _ in recoverable if apply_bundle_md5(path) is not None)
    click.echo(f"{n} record(s) updated, each naming the commit its md5 is of and the sha256 that proves it.")


@provenance.command("backfill-checks")
@click.option('--execute', is_flag=True,
              help='write the records; without it this reports and changes nothing')
@click.option('--method', default=None, help='restrict to one method directory')
@click.option('--label', default=None, help='restrict to one run label')
@click.option('--project', default=None, help='restrict to one project')
@click.option('--overwrite', is_flag=True,
              help='replace blocks that are already present')
@click.option('--blocks', default=None,
              help='comma-separated subset to write (pair_consistency, report_claims, form, '
                   'grounding, receipts); the others are neither computed for the report '
                   'nor touched — an instrument revision to one block must not overwrite '
                   'a grounding block the run attested on bytes that have since drifted')
def backfill_checks(execute, method, label, project, overwrite, blocks):
    """Recompute the pair, report and grounding checks for older records (#552).

    #544, #546 and #547 each added a block that `d4d api run` writes from then
    on. Nothing gave those blocks to the records already on disk, so `d4d runs
    check` reported the whole corpus as unknown — including the 15 agentic
    records whose playbook does run the pair checker, and whose clean result is
    the arm comparison that motivated #544.

    Every block written here carries `recorded_by: backfill_checks`. A verdict
    the run attested and one recomputed today are different claims, and where
    the bytes have moved they are different answers.

    Grounding is skipped for a record whose bundle has drifted: checking its
    identifiers against today's bundle would answer a question about a file the
    run never read. Reported as such rather than silently omitted.

    RunSpec boundary: validated-caller

    RunSpec precondition: CLI supplies recorded provenance to compute; native receipt reconstruction validates its recorded selection rather than accepting a caller RunSpec.
    """
    from pathlib import Path

    from data_sheets_schema.backfill_checks import apply, compute, summarise
    from data_sheets_schema.provenance import CONCAT_DIR

    paths = sorted(_corpus_path(CONCAT_DIR).glob("*_core/*/*_provenance.yaml"))
    if method:
        base = method[:-5] if method.endswith("_core") else method
        paths = [p for p in paths if p.parts[-3] == f"{base}_core"]
    if label:
        paths = [p for p in paths if p.parts[-2] == label]
    if project:
        # Exact, not a prefix. `VOICE_PEDIATRIC_provenance.yaml` starts with
        # `VOICE_`, so `--project VOICE --overwrite` rewrote records of a
        # different project (#580). A scoped write that is not scoped is only
        # noticed after it matters.
        paths = [p for p in paths
                 if p.name == f"{project}_provenance.yaml"]
    if not paths:
        click.echo("no records matched")
        return

    from data_sheets_schema.backfill_checks import BLOCKS
    wanted = None
    if blocks:
        wanted = {b.strip() for b in blocks.split(",") if b.strip()}
        unknown = wanted - set(BLOCKS)
        if unknown:
            raise click.ClickException(f"unknown block(s) {sorted(unknown)}; choose from {list(BLOCKS)}")

    # Each record selects the full/core schema bytes it was generated under.
    # Supplying one current-schema map to the entire corpus erases that history.
    written = skipped = 0
    import yaml as _yaml
    from datetime import datetime, timezone

    from data_sheets_schema.backfill_checks import _split_header
    from data_sheets_schema.grounding import BRITISH_INSTRUMENT, PREFIX_INSTRUMENT
    for p in paths:
        withheld: list[str] = []
        try:
            blocks = compute(p, only=wanted)
            if "form" in blocks and overwrite:
                # The audit trail of a form recompute (#907 review): the
                # prior instrument note and British count are carried
                # into the new block, so an instrument revision reads as
                # a sequence rather than replacing its own history.
                prior = ((_yaml.safe_load(_split_header(p.read_text(encoding="utf-8"))[1]) or {})
                         .get("form") or {})
                if prior:
                    note = (f"form recomputed {datetime.now(timezone.utc).date().isoformat()} by "
                            f"backfill-checks --overwrite, british instrument {BRITISH_INSTRUMENT}, "
                            f"prefix instrument {PREFIX_INSTRUMENT}; "
                            f"previous british={prior.get('british_spellings')}, "
                            f"previous undeclared_prefixes={prior.get('undeclared_prefix_occurrences')}")
                    if prior.get("instrument_note"):
                        note = f"{prior['instrument_note']} | {note}"
                    blocks["form"]["instrument_note"] = note
            # Inside the same guard as compute: a write that raises halfway
            # through 192 records leaves a corpus in two states, and the reason
            # it raised is exactly the kind a reader needs to see per-record.
            changed = apply(p, blocks, overwrite=overwrite, withheld=withheld) if execute else True
        except Exception as exc:                               # noqa: BLE001
            click.echo(f"   ✗ {p.parts[-2]}/{p.name}: {exc}")
            continue
        if execute and not changed:
            skipped += 1
            continue
        written += 1
        click.echo(f"   {'✔' if execute else '·'} {p.parts[-2][:38]:38} "
                   f"{p.name[:-16]:16} {summarise(blocks)}"
                   + (f" · kept attested {','.join(withheld)} (recomputation could not measure)" if withheld else ""))
    verb = "written" if execute else "would be written"
    click.echo(f"\n{written} record(s) {verb}"
               + (f", {skipped} already carried the blocks" if skipped else ""))
    if not execute:
        click.echo("Nothing was changed. Re-run with --execute to write.")


@provenance.command("backfill-context")
@click.option('--execute', is_flag=True,
              help='write the records; without it this reports and changes nothing')
@click.option('--label', default=None, help='restrict to one run label')
def backfill_context(execute, label):
    """Record the context each API run actually used (#568).

    Adds no claim the record was not already making: `peak_request_tokens` is
    computed from the `api_usage` the run wrote itself, so this is arithmetic
    over existing evidence rather than a new assertion — the same ground on
    which `backfill-effort` is defensible and a temperature backfill would not
    be.

    The *limit* is not backfilled. It was not knowable at the time and is not
    knowable now; recording a guess would make headroom computable and wrong.

    Agentic records have no `api_usage` and are skipped, not filled with zero.
    """
    import yaml as _yaml

    from data_sheets_schema.api_runner import context_facts
    from data_sheets_schema.backfill_checks import _split_header
    from data_sheets_schema.provenance import CONCAT_DIR

    paths = sorted(_corpus_path(CONCAT_DIR).glob("*_core/*/*_provenance.yaml"))
    if label:
        paths = [p for p in paths if p.parts[-2] == label]
    rows, skipped = [], 0
    for p in paths:
        header, body = _split_header(p.read_text(encoding="utf-8"))
        rec = _yaml.safe_load(body)
        if not isinstance(rec, dict):
            continue
        usage = rec.get("api_usage")
        if not isinstance(usage, list) or not usage:
            skipped += 1
            continue
        model = rec.get("model") or {}
        facts = context_facts(str(model.get("model") or ""), usage)
        # Marked, like every other backfill (#552): a value the run wrote and
        # one computed afterwards are different claims even when the arithmetic
        # is the same, and only the record can say which this is.
        facts["recorded_by"] = "backfill_context"
        rows.append((p, facts))
        if execute:
            model["context"] = facts
            rec["model"] = model
            p.write_text(header + _yaml.safe_dump(rec, sort_keys=False,
                                                  allow_unicode=True),
                         encoding="utf-8")
    for p, f in sorted(rows, key=lambda r: -(r[1]["peak_request_tokens"] or 0))[:12]:
        click.echo(f"   {'✔' if execute else '·'} {p.parts[-2][:38]:38} "
                   f"{p.name[:-16]:16} peak {f['peak_request_tokens']:>8,} "
                   f"({f['peak_phase']})")
    click.echo(f"\n{len(rows)} API record(s) {'written' if execute else 'would be written'}"
               f"; {skipped} skipped as having no api_usage (agentic runs)")
    if not execute:
        click.echo("Nothing was changed. Re-run with --execute to write.")


@provenance.command("record-schema")
def record_schema():
    """Print the complete generation-record JSON Schema, including null rules."""
    import json

    from data_sheets_schema.provenance import record_schema_path
    from data_sheets_schema.record_schema import compile_record_schema

    click.echo(json.dumps(compile_record_schema(record_schema_path()), indent=2))


@provenance.command("validate-records")
@click.option('--strict', is_flag=True, help='exit 1 if any record fails')
@click.option('--label', default=None, help='restrict to one run label')
def validate_records(strict, label):
    """Validate generation records against the shared record contract.

    This repository schematises metadata about datasets, and its own generation
    metadata was a hand-built dictionary that nothing could check — 25
    top-level keys and no definition. The one artifact that did have a schema,
    `d4d_run_telemetry.yaml`, is the derived report rather than the
    authoritative record.

    The schema is deliberately not imported by `data_sheets_schema.yaml`: it
    describes the pipeline, not a dataset, so importing it would move the
    `Dataset` digest a generation arm is frozen against.
    """
    import sys
    import yaml

    from data_sheets_schema.provenance import CONCAT_DIR, check_record

    # The same validator and packaged-schema resolution as the runtime gate
    # (#614/#620), including non-null required values and validator failures.
    paths = sorted(_corpus_path(CONCAT_DIR).glob("*_core/*/*_provenance.yaml"))
    if label:
        paths = [p for p in paths if p.parts[-2] == label]
    if not paths:
        click.echo("no records matched")
        return

    failed = []
    for p in paths:
        try:
            data = yaml.safe_load(p.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001
            # PyYAML scalar constructors can raise KeyError, AttributeError,
            # ValueError, etc., not only YAMLError. Isolate file loading as the
            # old per-record subprocess did; interrupts still propagate.
            findings, failure = [], f"{type(exc).__name__}: {exc}"
        else:
            findings, failure = check_record(data)
        if findings or failure:
            failed.append(p)
            click.echo(f"   ❌ {p.parts[-2][:38]:38} {p.name}")
            for line in ([failure] if failure else findings):
                click.echo(f"      {line[:110]}")

    click.echo(f"\n{len(paths)} record(s) checked, {len(failed)} failing")
    if not failed:
        click.echo("Every matched generation record conforms to its schema.")
    if strict and failed:
        sys.exit(1)


@provenance.command("name-grounding")
@click.option('--full', 'record_file', type=click.Path(exists=True, dir_okay=False, path_type=Path), default=None,
              help='a D4D record to check (a full or core record, or a phase-1 snapshot); with --bundle')
@click.option('--bundle', type=click.Path(exists=True, dir_okay=False, path_type=Path), default=None,
              help='with --full: the bundle to check it against, read as given (no record hash is consulted)')
@click.option('--label', default=None,
              help="a run label: check the run's records against the bytes each provenance record hashed")
@click.option('--project', default=None,
              help='with --label: one project; default every project with a provenance record under the label')
@click.option('--method', default=None,
              help='with --label: run directory family; defaults to the one the label lives in (#934)')
@click.option('--record', 'which', type=click.Choice(['phase1', 'full', 'core', 'all']), default=None,
              help="with --label: which of the run's records to check [default: all]")
@click.option('--schema-policy', type=click.Choice(['recorded', 'legacy_current']), default=None,
              help='with --label: captured full/core scope [default: recorded], or exact old current-union replay')
@click.option('--json', 'as_json', is_flag=True, help='emit the result as JSON')
def name_grounding_cmd(record_file, bundle, label, project, method, which, schema_policy, as_json):
    """Classify person-name tokens against the bundle a record read (#2918).

    Every token of two or more letters in a Person- or Creator-ranged name
    (and `principal_investigator`) is `grounded`, `diacritic_dropped`,
    `initial_expanded` or `absent`; every token that is not grounded is
    listed with its path. A whole-bundle token match is a lower bound: a
    given name found anywhere in the bundle, even in another person's
    entry, grounds the token (see `data_sheets_schema.name_grounding`).
    Beside it, report-only, the v2 proximity reading (#2978) lists the
    grounded tokens it would demote: those the bundle never writes near
    another word of the same name, or beside that word's initial.

    With --label, the bytes are the ones each provenance record hashed: the
    bundle on disk only where it matches every recorded hash, otherwise the
    committed version that does (`provenance.bundle_bytes_for`). The record
    scope — phase-1 snapshot, final full record, derived core — is printed
    with each result and each record is reported separately. Recorded schema
    scope selects full for phase1/full and core for core, with an explicit
    corresponding-current fallback. This remains the established slot-name
    inventory, not per-owner validation. --schema-policy legacy_current
    replays the previous current full/core union and output. Read-only:
    nothing is written, and findings never change the exit status.
    """
    import hashlib
    import json

    from data_sheets_schema import name_grounding as ng
    if record_file or bundle:
        if not (record_file and bundle):
            raise click.UsageError("--full and --bundle go together")
        if label or project or method or which or schema_policy:
            raise click.UsageError("--full/--bundle check one file against one bundle; "
                                   "--label, --project, --method, --record and --schema-policy select a run instead")
        raw = bundle.read_bytes()
        text, why = ng.bundle_text(raw)
        if text is None:
            raise click.ClickException(f"{bundle}: {why}")
        doc, why = ng.parse_record(record_file.read_bytes())
        if why:
            raise click.ClickException(f"{record_file} {why}")
        results = [{"instrument": ng.INSTRUMENT, "record_scope": ["given"], "checked": True,
                    "bundle": {"source": "given on the command line", "path": str(bundle),
                               "md5": hashlib.md5(raw).hexdigest()},
                    "records": {"given": {"path": str(record_file), **ng.check_record(doc, text)}}}]
    elif label:
        from data_sheets_schema.cli.method import resolve_method
        from data_sheets_schema.provenance import record_path_for
        method = method or resolve_method(label, project)
        if project:
            paths = [record_path_for(project, method, label)]
            if not paths[0].exists():
                raise click.ClickException(f"no provenance record for {project} under {method} {label}: {paths[0]}")
        else:
            paths = sorted(record_path_for("_", method, label).parent.glob("*_provenance.yaml"))
            if not paths:
                raise click.ClickException(f"no provenance record under {method} {label}")
        records = ng.RECORDS if which in (None, "all") else (which,)
        results = [{**ng.check_run(p, records, schema_policy=schema_policy or "recorded"),
                    "method": method} for p in paths]
    else:
        raise click.UsageError("name a run (--label) or a record and a bundle (--full, --bundle)")

    if as_json:
        click.echo(json.dumps(results, indent=2, default=str))
        return
    click.echo(f"{ng.INSTRUMENT}: whole-bundle token match, a lower bound — a given name found "
               "anywhere in the bundle grounds the token")
    for res in results:
        head = f"{res['project']} {res['label']} [{res['method']}]" if "label" in res else "given record"
        click.echo(f"\n{head}")
        basis = res.get("bundle") or {}
        if basis.get("source") == "git blob":
            where = (f"git blob of {basis['commit'][:12]} ({basis.get('committed_on')}), "
                     f"matched on {', '.join(basis.get('matched_on') or [])}")
        elif basis.get("source") == "bundle on disk":
            where = f"bundle on disk, matched on {', '.join(basis.get('matched_on') or [])}"
        elif basis.get("source"):
            where = basis["source"]
        else:
            where = None
        if where:
            # The md5 of the bytes checked, whichever source supplied them.
            md5 = f"; md5 {basis['md5']}" if basis.get("md5") else ""
            click.echo(f"  bundle: {basis.get('path')} — {where}{md5}")
        click.echo(f"  record scope: {', '.join(res.get('record_scope') or [])} (each reported separately)")
        if not res.get("checked"):
            click.echo(f"  not checked: {res.get('reason')}")
            continue
        for name, rec in res["records"].items():
            authority = rec.get("schema_basis")
            if authority:
                actual = authority.get("actual") or {}
                digest = f"; sha256 {actual['sha256']}" if actual.get("sha256") else ""
                click.echo(f"  {name:6} schema scope: {authority['schema_kind']} "
                           f"{authority['selection']}{digest}")
                click.echo(f"         {authority['scope_rule']}")
                if authority.get("reason"):
                    click.echo(f"         {authority['reason']}")
            if not rec.get("checked"):
                click.echo(f"  {name:6} {rec.get('path') or '—'}: not checked — {rec.get('reason')}")
                continue
            counts, distinct = rec["counts"], rec["distinct"]
            # Occurrences, and distinct tokens beside any class that has some (#556).
            tally = " · ".join(f"{c} {counts[c]}" + (f" ({distinct[c]} distinct)" if counts[c] else "")
                               for c in ng.CLASSES)
            leaves = f"{rec['name_leaves']} name " + ("leaf" if rec['name_leaves'] == 1 else "leaves")
            click.echo(f"  {name:6} {rec['path']}: {leaves}; {tally}")
            for f in rec["findings"]:
                click.echo(f"      {f['path']} {f['name']!r}: {f['token']} ({f['class']})")
            # The v2 proximity reading (#2978), beside v1 and never a finding.
            prox = rec.get("proximity")
            if prox:
                click.echo(f"         v2 proximity (report-only): {prox['judged']} grounded token(s) judged, "
                           f"{prox['near']} near their name, {prox['demoted']} would be demoted "
                           f"({prox['demoted_distinct']} distinct; {prox['demoted_in_clean_leaves']} "
                           "in leaves v1 finds clean)")
                for f in prox["demoted_tokens"]:
                    click.echo(f"      v2 {f['path']} {f['name']!r}: {f['token']} (grounded → {f['class']})")


def _recorded_path(value) -> Path | None:
    """A recorded input path as this command reads it: the shared reader
    `provenance.recorded_input_path` (issue 7057), so a record's `~/…`
    expands against this process's home and one that cannot be expanded here
    is None, never a path relative to some base."""
    from data_sheets_schema.provenance import recorded_input_path
    return recorded_input_path(value)


def _unexpanded_inputs_note(data) -> str:
    """The recorded `~/…` inputs this process cannot expand, which offered no
    candidate to `backfill-spec` (issue 7123): named, so a miss on them does
    not read as a renderer mismatch."""
    from data_sheets_schema.provenance import UNEXPANDABLE_HOME_INPUT, is_home_relative
    inputs = data.get("inputs") if isinstance(data, dict) else None
    inputs = inputs if isinstance(inputs, dict) else {}
    nested = (inputs.get("source_manifest"), inputs.get("chunks"))
    values = (inputs.get("bundle_path"), *(item.get("path") for item in nested if isinstance(item, dict)))
    unexpanded = [v for v in values if is_home_relative(v) and _recorded_path(v) is None]
    return (f" The record's {', '.join(unexpanded)} {UNEXPANDABLE_HOME_INPUT}, so offered no candidate."
            if unexpanded else "")
