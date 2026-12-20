"""Four-phase D4D generation over the Anthropic API.

Why this exists alongside the Claude Code path: the agent runtime is metered
against a subscription, and the API is cheaper to run at the scale this study
needs. But it is emphatically *not* the same procedure — `PROCEDURE_FIELDS`
includes `Agent runtime`, so `check_replicate()` will refuse to pool API runs
with Claude Code runs, which is correct. They are different methods, and the
generic prompt run under both is the control that measures the difference.

Three things this path does better than the agent path, all of which were
weaknesses the study hit:

- **The prompt is injected, not read.** A Claude Code agent is told to read a
  prompt file; nothing guarantees it uses the text verbatim. Here the resolved
  text is the request, and its hash goes in the provenance record.
- **Temperature is real.** Claude Code exposes no temperature setting, so every
  existing header's `Temperature: 0.0` is an assertion. Here it is a parameter.
- **Provenance cannot be skipped.** The orchestrator writes the record, not the
  model, so a run cannot finish without one.

Settings come from the GitHub assistant's deterministic config, so the two
paths cannot drift into different procedures claiming to be the same one.

Cost: the schema digest replaces the merged schema (254 KB -> 18 KB), and the
bundle plus digest form a cached prefix reused across all six phases.
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import re
import subprocess
import tempfile
import time
import uuid
import weakref
from dataclasses import dataclass, field
from functools import cached_property, lru_cache
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from data_sheets_schema import provenance, reasoning, schema_digest
from data_sheets_schema.stream_evidence import StreamTrace
from data_sheets_schema.corpus import AUTO as SOURCE_MANIFEST_AUTO
from data_sheets_schema.registry import AUTO, DEFAULT_MANIFEST, select_manifest, manifest_declared_unused
from data_sheets_schema.usage_ledger import (
    UsageLedgerError,
    append_usage as _append_usage,
    begin_call as _begin_usage_call,
    cancel_call as _cancel_usage_call,
    exclusive_run as _exclusive_run,
    generation_id as _usage_generation,
    identity_is_foreign as _foreign_usage_identity,
    merge_usage as merge_completed_rows,
    persist_usage as _persist_usage,
    prior_generation_ids as _prior_usage_generations,
    prepare_usage as _prepare_usage,
    record_matches as _usage_record_matches,
    require_resolved as _require_resolved_usage,
    run_identity as _usage_identity,
    same_generation as _same_usage_generation,
)
from data_sheets_schema.provenance import (
    DETERMINISTIC_CONFIG,
    load_generation_config,
    repo_relative,
)

PROMPTS = Path("src/download/prompts")
GENERIC_PROMPT = PROMPTS / "d4d_generic_arm_prompt.md"
# v2 is v1 plus three uniform decision rules correcting schema-usage failures
# that fitness scoring found in every project. A separate file rather than an
# edit: v1 produced the 2026-07-28 series and is the baseline v2 is measured
# against, so editing it in place would silently redefine that baseline.
GENERIC_PROMPT_V2 = PROMPTS / "d4d_generic_arm_prompt_v2.md"
# v3 is v2 plus one rule. v2's first rule stopped the model collapsing several
# entities into one object and left objects of the right cardinality whose
# declared fields are empty because the content sits in `description`
# (notes/form_defect_split_2026-08-03.md). A third file for the same reason v2
# was one: v2 produced the 2026-07-31 series and is the baseline v3 is measured
# against. The comparison that isolates the companion rule is v2 against v3.
GENERIC_PROMPT_V3 = PROMPTS / "d4d_generic_arm_prompt_v3.md"
# v4 carries the scalar-range companion to v3's class-range rule. It is a
# separate version rather than a second rule inside v3 because v3's value is
# isolating one change, and `notes/generic_v3_analysis_plan.md` was registered
# before any run naming that one rule (#338).
GENERIC_PROMPT_V4 = PROMPTS / "d4d_generic_arm_prompt_v4.md"
GENERIC_PROMPT_V5 = PROMPTS / "d4d_generic_arm_prompt_v5.md"
# v6 (#685): v5 plus a minting density norm, and the core header rewritten
# for the derived core (#694). Two counted differences; see the file.
GENERIC_PROMPT_V6 = PROMPTS / "d4d_generic_arm_prompt_v6.md"
GENERIC_PROMPT_V7 = PROMPTS / "d4d_generic_arm_prompt_v7.md"
# v8: v7 plus one block of four rules (R1-R4 of the v8 plan) — inlined vs
# reference ranges read off the digest's marking, tense and scope, derived
# figures, receipts per roster entry. Registered as one configuration with
# the depth-two digest (#916) and the inlined Person slots (#805).
GENERIC_PROMPT_V8 = PROMPTS / "d4d_generic_arm_prompt_v8.md"
GENERIC_PROMPT_V9 = PROMPTS / "d4d_generic_arm_prompt_v9.md"
GENERIC_PROMPT_V10 = PROMPTS / "d4d_generic_arm_prompt_v10.md"
#: Conditions whose `full` phase emits a coverage receipt (#710). The bundle
#: they see carries chunk markers and the phase instruction asks for the
#: second document, so this is a condition boundary, never a flag on an
#: existing condition.
from .source_heading_runtime import MODES as SOURCE_HEADING_MODES
SOURCE_HEADING_CONDITIONS = frozenset({"generic_v10_source_heading_routing_v1", "generic_v10_source_heading_span_v1"})
RECEIPT_CONDITIONS = frozenset({"generic_v7", "generic_v8", "generic_v9", "generic_v10",
    "generic_v10_source_heading_routing_v1", "generic_v10_source_heading_span_v1"})
RECEIPT_MARK = "--- COVERAGE RECEIPT ---"
CONDITION_PROMPTS = {"generic": GENERIC_PROMPT,
                     "generic_v2": GENERIC_PROMPT_V2,
                     "generic_v3": GENERIC_PROMPT_V3,
                     "generic_v4": GENERIC_PROMPT_V4,
                     "generic_v5": GENERIC_PROMPT_V5,
                     "generic_v6": GENERIC_PROMPT_V6,
                     "generic_v7": GENERIC_PROMPT_V7,
                     "generic_v8": GENERIC_PROMPT_V8,
                     "generic_v9": GENERIC_PROMPT_V9,
                     "generic_v10": GENERIC_PROMPT_V10,
                     "tuned": GENERIC_PROMPT,
                     "generic_v10_source_heading_routing_v1": GENERIC_PROMPT_V10,
                     "generic_v10_source_heading_span_v1": GENERIC_PROMPT_V10}

# Which generic base each condition is built on. The generic/tuned comparison
# assumes both arms share a base and differ only in the project-specific block;
# once a second generic base exists that assumption stops holding silently.
# `tuned` is pinned to v1 because the 2026-07-27 tuned series was produced under
# it — so comparing `generic_v2` against `tuned` would measure the three added
# decision rules *and* the tuned block together while appearing to measure only
# tuning. Recorded here so the pairing is checkable rather than implied.
# Each condition on two axes: which generic base it is built on, and whether it
# carries project-specific tuning. A comparison is interpretable when the two
# conditions differ on *one* axis — that is the thing being measured.
CONDITION_AXES = {
    "generic":    {"base": "v1", "tuned": False},
    "generic_v2": {"base": "v2", "tuned": False},
    "generic_v3": {"base": "v3", "tuned": False},
    "generic_v4": {"base": "v4", "tuned": False},
    "generic_v5": {"base": "v5", "tuned": False},
    "generic_v6": {"base": "v6", "tuned": False},
    "generic_v7": {"base": "v7", "tuned": False},
    "generic_v8": {"base": "v8", "tuned": False},
    "generic_v9": {"base": "v9", "tuned": False},
    "generic_v10": {"base": "v10", "tuned": False},
    "tuned":      {"base": "v1", "tuned": True},
    "generic_v10_source_heading_routing_v1": {"base": "v10", "tuned": False, "routing": "captured_json_values_v1"},
    "generic_v10_source_heading_span_v1": {"base": "v10", "tuned": False, "routing": "declared_heading_spans_v1"},
}


#: A sha256 as the provenance records write it. Checked rather than assumed
#: because every other shape reaching this function is a caller mistake worth
#: seeing: a path passed where a digest was meant used to become a digest of
#: its own, and two different paths reported two arms as differing on
#: assembly (#1092).
_DIGEST = re.compile(r"\A[0-9a-f]{64}\Z")


def _dig(record: Any, *keys: str) -> Any:
    """`record[k1][k2]…`, or None the moment it is not a mapping.

    The same walk as `runs._dig`, and for the same reason: a record whose
    `prompts` is a list or whose `assembly` is a string is malformed, and
    reading it must contribute nothing rather than raise (#1092).
    """
    cur = record
    for key in keys:
        if not isinstance(cur, dict):
            return None
        cur = cur.get(key)
    return cur


def assembly_digests(source: Any) -> frozenset[str]:
    """The `prompts.assembly.sha256` values in whatever it is given (#1073).

    Accepts a provenance record, an iterable of them, a mapping of them by
    project, a digest string, or an iterable of digest strings — the shapes a
    caller already has. Anything it cannot read as a digest contributes
    nothing, which `condition_delta` reports as *unmeasured* rather than as
    agreement: an arm whose records predate the digest (#353) and an arm
    whose records were never found must not look like an arm that matched.
    """
    if source is None:
        return frozenset()
    if isinstance(source, str):
        return frozenset({source}) if _DIGEST.match(source) else frozenset()
    if isinstance(source, dict):
        # A `prompts` key is what makes it a record. Without one it is a
        # mapping of records — keyed by project or by label, the natural
        # in-memory shape here. With one, a malformed record contributes
        # nothing rather than being re-read as a mapping.
        if "prompts" in source:
            digest = _dig(source, "prompts", "assembly", "sha256")
            if not isinstance(digest, str) or not _DIGEST.match(digest):
                return frozenset()
            return frozenset({digest})
        source = source.values()
    if isinstance(source, (bytes, bytearray)):
        return frozenset()
    out: set[str] = set()
    try:
        for item in source:
            out |= assembly_digests(item)
    except TypeError:
        # Not iterable at all, or a lazy sequence that failed partway. What
        # was read before the failure is still evidence; discarding it would
        # put a half-read arm in the same bucket as an unread one.
        pass
    return frozenset(out)


def condition_delta(a: str, b: str, records_a: Any = None,
                    records_b: Any = None) -> list[str]:
    """Which axes two conditions differ on.

    Base and tuning are properties of the **prompt**. Selected source-heading
    conditions also declare a routing axis; an absent routing value means no
    selected routing. These software axes do not establish scientific
    comparability. A change to how
    the runner assembles a request is invisible to them. That is not
    hypothetical: the declared-scope block (#932) landed after every v8
    record was generated, so a v9 run differs from the retained v8 corpus by
    that block *and* the two prompt rules, while this function returned
    `["base"]` and a PR body written from it claimed the comparison measured
    the rules alone (#1073).

    Pass each side's records — or its assembly digests — and an `assembly`
    axis is added when they differ. The axis is only ever reported from
    evidence: with nothing passed, or with an arm whose records carry no
    digest, it is unavailable and the answer is the prompt-only one, because
    the assembly of a run that has not happened yet is not knowable from a
    condition name. That is why the axes were prompt-only to begin with.

    An arm whose own records disagree on the digest has **no value** on this
    axis rather than a differing one, and is reported as
    `assembly not constant` (#1092). `d4d runs compare-arms` has always said
    this separately — "is not constant within this arm" — and folding it into
    a difference would have `confounded_note` assert that the runner built
    the two arms differently when in fact it built one arm two ways.

    **This is one field of the `runs.ARM_PROCEDURE_FIELDS` names**, and
    a delta carrying it is not the record-based answer: `runs.arm_confounds`
    reads every field and is what governs interpretation. On the v7-against-v8
    pair this axis reports `assembly` while the records also differ on the
    schema digest, so the delta still under-reports the evidence — it is a
    narrower instrument that no longer *claims* the prompt is all that moved.
    """
    ax, bx = CONDITION_AXES.get(a), CONDITION_AXES.get(b)
    if ax is None or bx is None:
        return ["unknown condition"]
    delta = [k for k in ("base", "tuned") if ax[k] != bx[k]]
    if ax.get("routing") != bx.get("routing"):
        delta.append("routing")
    if records_a is None and records_b is None:
        return delta
    # Asked and could not answer is a third state, not agreement (#1092).
    # Gating the axis on `if da and db` made an empty side — an arm whose
    # records predate the digest, a mistyped label prefix, a shape the
    # extractor could not read — return exactly the prompt-only answer that
    # #1073 was filed against, with nothing saying so. The repository's own
    # precedent is that an absent measurement is its own answer:
    # `pre_registry` beside `uncanonical`, `runtime_cannot_capture` beside
    # `missing`, UNMEASURABLE beside a held floor.
    da, db = assembly_digests(records_a), assembly_digests(records_b)
    if not da or not db:
        delta.append("assembly unmeasured")
    elif len(da) > 1 or len(db) > 1:
        # Not a difference: an arm built two ways has no value here. Set
        # equality would have called two equally inconsistent arms a match
        # (#1092).
        delta.append("assembly not constant")
    elif da != db:
        delta.append("assembly")
    return delta


#: Bases whose step added several rules at once, and how many. Both were
#: deliberate change-sets registered before the run — v2's three, v5's five — so
#: comparing across them is legitimate; what is unavailable is attributing a
#: difference to one rule inside the set. Recorded so an analysis can say which
#: it is doing.
MULTI_RULE_BASES = {"v2": 3, "v5": 5}


def _base_step(base: str) -> int:
    """`v3` -> 3. Bases are an ordered series, each adding one rule."""
    try:
        return int(base.lstrip("v"))
    except ValueError:
        return -1


def comparable_conditions(a: str, b: str, records_a: Any = None,
                          records_b: Any = None) -> bool:
    """True when registered condition metadata differs on one software axis.

    Base changes must be adjacent; routing is a categorical selection, not an
    ordered prompt revision. This is not scientific comparability. Two arms can
    satisfy it and still be uncomparable, because a schema digest, a phase
    instruction or a runtime can change between them — none of which is visible
    in a condition name. `runs.arm_confounds` reads what the records state and
    is the check that governs interpretation; #576 exists because this function
    reported v4-against-v5 as isolating while the schema had moved underneath it
    (`622e6d03` to `44d29023`) and `reconcile_full` had gained an input.

    A True here also does not mean one *rule* changed: see `MULTI_RULE_BASES`,
    where v2's step is three rules and v5's is five.

    `generic` vs `generic_v2` differs only in base — that is the v2 experiment.
    `generic` vs `tuned` differs only in tuning — that is the study's main
    comparison. `generic_v2` vs `tuned` differs in **both**, so a difference
    between them measures the added decision rules and the tuned block together
    while appearing to measure only tuning.

    Differing on the base axis is not sufficient once there are more than two
    bases. Each version adds exactly one rule to the one before, so `v2` against
    `v4` spans **two** additions while `condition_delta` reports the single axis
    `base` — one axis, two changes. Adjacency is what makes the delta
    attributable, and v4's arrival is what made that distinction load-bearing
    (it was already latent for v1 against v3).
    """
    delta = condition_delta(a, b, records_a, records_b)
    if len(delta) != 1:
        return False
    if delta == ["base"]:
        steps = [_base_step(CONDITION_AXES[c]["base"]) for c in (a, b)]
        return -1 not in steps and abs(steps[0] - steps[1]) == 1
    return True


def confounded_note(a: str, b: str, records_a: Any = None,
                    records_b: Any = None) -> str | None:
    """Why a comparison would confound two changes, when it would."""
    delta = condition_delta(a, b, records_a, records_b)
    if len(delta) <= 1:
        return None
    note = (f"{a} and {b} differ on {' and '.join(delta)}. A difference between "
            "them cannot be attributed to either alone. Compare each condition "
            "against one that differs from it on a single axis — a tuned arm "
            "needs a tuned counterpart on the same generic base.")
    if "assembly" in delta:
        note += (" The assembly axis is read from the records' own "
                 "`prompts.assembly.sha256` (#353, #1073): the runner built "
                 "the two arms' requests differently, which no condition name "
                 "states.")
    if "assembly not constant" in delta:
        note += (" At least one arm's own records carry more than one "
                 "assembly digest (#1092), so it has no value on that axis: "
                 "it was not generated under one assembly. `d4d runs "
                 "compare-arms` names which.")
    if "assembly unmeasured" in delta:
        note += (" The assembly axis was asked for and could not be read on at "
                 "least one side — records that predate the digest, or a "
                 "source this could not read (#1092). That is not agreement: "
                 "whether the runner built the two arms' requests the same way "
                 "is unknown.")
    return note
TUNED_PROMPT = PROMPTS / "d4d_tuned_arm_prompt.md"
COMPONENTS = PROMPTS / "components"
CONCAT_DIR = Path("data/d4d_concatenated")

RUNTIME = "Claude API (direct)"
PROVIDER = "Anthropic"

# One artifact per call. An earlier design had a single `reconcile` phase return
# full + core + report in one JSON object; measured against 112 real records
# that demands 31k-68k output tokens in a single response, which is not a limit
# to raise but a shape to abandon. Splitting it also means every phase writes
# something, so a failure costs one call rather than the whole run.
PHASES = ("full", "core", "audit", "reconcile_full", "reconcile_core", "report")

#: The core record is derived from the full record, not generated (#694).
#: The `core` and `reconcile_core` phases keep their names and their place in
#: the dataflow — they still produce the core artifact that `audit` and
#: `report` consume — but they are deterministic projections of the full
#: record as it stands at that point (`core` from the completed full,
#: `reconcile_core` from the reconciled full), and `repair_core` re-derives
#: after `repair_full` instead of calling the model. No API call, no usage
#: entry; the record carries `core_derivation` instead. On the 2026-08-24
#: arm a projection reproduced 98.5% of the generated cores' top-level slot
#: values (the differences sat in distributions and resources); on the API arm the
#: generated core is where 0–18 pair errors and the #675 spelling splits came
#: from. Pair consistency now holds by construction.
CORE_DERIVED = True
DERIVED_PHASES = frozenset({"core", "reconcile_core"})

# Derived from the largest artifact of each kind across 112 full, 104 core and
# 97 report records already generated, plus ~40% headroom. A guessed ceiling is
# how the previous design truncated five of six projects mid-YAML.
#: Under a receipt condition the `full` phase emits the record *and* its
#: coverage receipt: on the first v7 AI_READI run that was 95,342 output
#: tokens against a 96,000 cap, after an attempt truncated at the cap (#768).
#: The reasoning log says what filled it: thinking was 65–68k of the 95k
#: (~72%), the record ~18k and the receipt ~9k — so the receipt is the
#: smaller part and 128,000 leaves about a third of headroom; a further
#: overrun needs a shorter receipt or a thinking budget, not a higher cap
#: (#770). Raised to the route's ceiling for that phase only; every other
#: phase and condition keeps the budget below. Clamped by `output_limit()`
#: like the rest. Within v7 this is a silent instrument change — earlier
#: records carry 96000 on the full phase — and no check flags it (#771).
#: D4D_RECEIPT_FULL_MAX_TOKENS overrides the full budget per launch (#777);
#: the record carries whatever value a run used, clamped to the route.
RECEIPT_PHASE_MAX_TOKENS = {"full": 128000}

#: generic_v10 (shared generation 1) report and reconcile room (D-C, owner
#: decision 2026-10-23). The 2026-10-22a CHORUS canary's report used 83,367
#: of 96,000 tokens (87%), the tightest margin of the run, and the regate
#: shares the report budget; a report cut off at its ceiling costs a billed
#: regate. Raised to the route's ceiling for shared generation 1 only: every
#: earlier renderer and condition keeps its recorded budget, and the value a
#: run used is in its api_usage rows and `max_tokens_by_phase`.
#: `dollar_readout.SHARED_V1_PHASE_OUTPUT_CAPS` mirrors this; a test keeps
#: them equal. Every request sent at these caps is counted and admitted
#: before dispatch (`SHARED_ADMITTED_PHASES`, #5157).
SHARED_PHASE_MAX_TOKENS = {"report": 128000, "reconcile_full": 128000}


def phase_max_tokens(spec: "RunSpec", ph: str, default: int, *,
                     model: str | None = None) -> int:
    """RunSpec boundary: validated-caller

    RunSpec precondition: The plan/execute admission caller has validated this RunSpec
    before resolving model/configuration limits; this helper only derives the selected phase
    cap.
    """
    value = PHASE_MAX_TOKENS.get(ph, default)
    # Complete source reviews repeat every scalar plus its quotations and
    # judgments. The opt-in v3 audit/report needs room beyond the historical
    # finding-only response. Keep earlier renderers' recorded limits intact.
    if spec.render_version >= 12 and ph in {"audit", "report"}:
        value = 96000
    if getattr(spec, "shared_generation_version", 0) in (1, 2):
        if os.environ.get("D4D_RECEIPT_FULL_MAX_TOKENS", "").strip():
            raise ValueError("D4D_RECEIPT_FULL_MAX_TOKENS is not permitted for shared-generation runs")
    if getattr(spec, "shared_generation_version", 0) == 1 and ph in SHARED_PHASE_MAX_TOKENS:
        value = SHARED_PHASE_MAX_TOKENS[ph]
    if spec.condition in RECEIPT_CONDITIONS and ph in RECEIPT_PHASE_MAX_TOKENS:
        # Env-overridable (#777): three consecutive full-phase stalls on the
        # AI_READI v7 re-canary followed the raise to 128k, where two runs at
        # 96k had completed; the value a run used is in its api_usage either
        # way, so the override changes nothing about what the record attests.
        raw = os.environ.get("D4D_RECEIPT_FULL_MAX_TOKENS", "")
        value = RECEIPT_PHASE_MAX_TOKENS[ph]
        try:
            if ph == "full" and int(raw) > 0:
                value = int(raw)
        except ValueError:
            pass
    # Every phase and condition must report the cap actually sent, including
    # non-receipt runs on prefixed routes (#1167). The sender also clamps, but
    # that alone leaves the usage and provenance records overstating the cap.
    return min(value, output_limit(model or _model_settings()["name"]))


PHASE_MAX_TOKENS = {
    # 96000, not 64000. The v3 prompt roughly doubled full-phase thinking spend
    # (35.7k-48.7k tokens observed on AI-READI, vs 14.7k-29.3k under v1/v2),
    # and thinking and record share this budget — two of three 2026-08-05
    # AI-READI full attempts died at 64000 with the record truncated. The value
    # is clamped per route by `output_limit()`, so on a 64k route (the
    # `google/…` rebroadcasts) the request still asks for exactly 64000.
    "full": 96000, "reconcile_full": 96000, "repair_full": 96000,
    "core": 56000, "reconcile_core": 56000, "repair_core": 56000,
    # 24000, not 12000. The original was derived from records generated before
    # the v2 rules existed, and two AI-READI runs truncated mid-audit — a phase
    # that fails at its ceiling costs the whole run, since the phases before it
    # are already billed.
    # Report raised for the same reason as full: under v3 the report phase
    # spent 6.6k-6.8k tokens thinking and hit 12000 twice on 2026-08-05 before
    # a third sample fit at 10.5k. The ceiling was derived from pre-v2 records
    # and left no room for the thinking share.
    "audit": 24000, "report": 24000,
}
DEFAULT_MAX_TOKENS = 64000

# The API is called at least six times per run (one per phase, plus
# phase-level retries) over minutes; transient 429s and
# 5xx are expected rather than exceptional.
MAX_ATTEMPTS = 5
BACKOFF_BASE_SECONDS = 2


#: The runtime strings that follow the shared agentic playbook: the two
#: Claude Code arms (#2202) and Codex. One set, read by `RunSpec.is_agentic`
#: and by `backfill-spec`'s candidate loop, so a runtime admitted here is
#: admitted there (#2226). The renderer-3 receipt-manifest section is the
#: one site that reads the narrower `CLAUDE_CODE_RUNTIMES` (#2259): it was
#: never rendered for Codex, and stays that way.
AGENTIC_RUNTIMES = frozenset({"Claude Code", "Claude Code (direct)", "Claude Code (release)", "Codex CLI"})
CLAUDE_CODE_RUNTIMES = frozenset({"Claude Code", "Claude Code (direct)", "Claude Code (release)"})
#: The variable a launcher sets to the exact saved launch instruction; the
#: recorder reads it with `--prompt-text-env` (#2282).
LAUNCH_INSTRUCTION_VARIABLE = "D4D_LAUNCH_INSTRUCTION"
#: The variable a launcher sets to the exact rendering specification; the
#: recorder reads it with `--render-spec-env` and checks it against the
#: `--render-spec-sha256` on the line (#6065).
RENDER_SPEC_VARIABLE = "D4D_RENDER_SPEC"

#: Appended to an instruction rendered with `complete_recorder_line` (#6320).
#: Part of the instruction, so part of its hash; changing it changes every
#: instruction rendered under the key.
COMPLETE_RECORDER_LINE_NOTE = (
    "\n\n## The provenance record line of this run (complete recorder line)\n\n"
    "The `provenance record` line above is complete. It names two variables the launcher has "
    "set: `" + RENDER_SPEC_VARIABLE + "` holds the launcher's rendering specification, which "
    "the hash on the line binds, and `" + LAUNCH_INSTRUCTION_VARIABLE + "` names the file "
    "holding this instruction. The recorder reads the condition, runtime, provider, date, "
    "asserted reasoning effort, receipt expectation and prompt files from that specification.\n\n"
    "Run the line as written, with one addition and no other change: append one `--phase` "
    "flag for each phase you actually performed, in order, in the JSON form the playbook's "
    "provenance template gives (`generate_full`, `derive_core`, `source_audit`, `reconcile`, "
    "`report`, and `repair` and `report_after_repair` only if a repair ran). Do not add "
    "`--prompt`, `--prompt-text`, `--condition`, `--runtime`, `--reasoning-effort` or "
    "`--receipt-expected`, and do not read, print, expand or replace either variable in the "
    "shell. The playbook's rule to add nothing to a registered recorder line describes runs "
    "whose launcher records the phase history; no launcher does so for this run. The recorder "
    "refuses this line without `--phase` and says what to append: that refusal is part of "
    "this procedure, not a failure of the run, and the line is then run again with the flags.\n"
)


def render_spec_payload(spec: "RunSpec") -> str:
    """The bytes a launcher puts in `D4D_RENDER_SPEC` for a complete recorder line (#6320).

    One serialization for the hash the line carries, the file `d4d prompt
    render --render-spec-out` writes and the value the recorder reads: ASCII,
    sorted keys, no whitespace, no trailing newline.

    RunSpec boundary: validated-caller

    RunSpec precondition: The rendering caller has validated the current RunSpec; serializing
    its rendering selection neither admits a launch nor changes the specification.
    """
    return json.dumps(spec.render_spec(), sort_keys=True, separators=(",", ":"))



_REGISTERED_INPUT_FIELDS = ("bundle", "manifest", "chunk_manifest")
_INPUT_BINDING_SELECTORS = ("registered_input_paths", "native_source_attribution_version",
                            "shared_generation_version", "shared_generation_registration")
_PLATFORM_PATH_TYPE = type(Path())


@dataclass(frozen=True)
class _RegisteredInputBinding:
    spellings: tuple[tuple[str, str | None], ...] | None
    selectors: tuple[tuple[str, type, Any], ...]
    registration_inputs: tuple[tuple[str, str | None], ...] | None
    historical_replay: bool = False


# RunSpec is an unhashable mutable dataclass, so use object identity plus a weak
# reference rather than its equality/hash. Neither the binding nor the cleanup
# closure retains the spec. This is an API invariant, not a security boundary
# against arbitrary Python that can rewrite this module or its registry.
_REGISTERED_INPUT_BINDINGS: dict[int, tuple[weakref.ReferenceType, _RegisteredInputBinding]] = {}


def _remember_input_binding(spec, binding: _RegisteredInputBinding) -> None:
    identity = id(spec)

    def forget(reference):
        saved = _REGISTERED_INPUT_BINDINGS.get(identity)
        if saved is not None and saved[0] is reference:
            del _REGISTERED_INPUT_BINDINGS[identity]

    _REGISTERED_INPUT_BINDINGS[identity] = (weakref.ref(spec, forget), binding)


def _input_binding(spec) -> _RegisteredInputBinding | None:
    saved = _REGISTERED_INPUT_BINDINGS.get(id(spec))
    return saved[1] if saved is not None and saved[0]() is spec else None


def _remember_replay_origin(spec) -> None:
    # Missing registry state is never evidence of historical construction.
    # Only the explicit constructor/factory establishes this inspection origin.
    _remember_input_binding(spec, _RegisteredInputBinding(None, (), None, historical_replay=True))


def _registered_input_spellings(spec) -> tuple[tuple[str, str | None], ...]:
    result = []
    for name in _REGISTERED_INPUT_FIELDS:
        value = getattr(spec, name)
        if value is not None and type(value) not in (str, _PLATFORM_PATH_TYPE):
            raise ValueError(f"registered input {name} requires an exact str or "
                             f"{_PLATFORM_PATH_TYPE.__name__}; construct a new validated RunSpec")
        result.append((name, None if value is None else os.fspath(value)))
    return tuple(result)


def _freeze_input_binding(spec, registration: dict | None) -> None:
    selected = provenance.registered_input_paths(vars(spec))
    spellings = _registered_input_spellings(spec) if selected else None
    selectors = tuple((name, type(getattr(spec, name)), getattr(spec, name))
                      for name in _INPUT_BINDING_SELECTORS) if selected else ()
    registered = None
    if registration is not None:
        inputs = registration['inputs']
        registered = tuple((name, None if inputs[pin] is None else inputs[pin]['path'])
                           for name, pin in (("bundle", "bundle"), ("manifest", "source_manifest"),
                                             ("chunk_manifest", "chunk_manifest")))
        if spellings != registered:
            raise ValueError("registered input spellings differ from parsed registration")
    spec._registered_input_spellings = spellings
    _remember_input_binding(spec, _RegisteredInputBinding(spellings, selectors, registered))


@dataclass
class RunSpec:
    project: str
    arm: str                 # display name for the header
    method: str              # output directory, e.g. claudecode_agent
    bundle: Path
    label: str
    condition: str = "generic"          # generic | tuned
    # False when the launcher chose nothing and the default above applies:
    # the record then derives its condition from the prompt file it hashes,
    # never recording a dataclass default as "stated by the runner" (#1094
    # review, S3 — the effort recorder's own rule, #470).
    condition_stated: bool = True
    # True when the launcher passed --allow-condition-mismatch: the label
    # names another condition and the runner's statement wins; recorded so
    # `runs check` reports the label disagreement instead of failing it.
    condition_mismatch_allowed: bool = False
    manifest_line: str = "# Source manifest: data/preprocessed/source_manifest.yaml"
    # The source manifest this run consults for its context blocks and
    # attests as an input — the study's by default, another file for a
    # dataset declared elsewhere, None for an explicit external bundle with
    # no declaration (#621, #623). `manifest_line` is the header the model
    # sees; `__post_init__` derives it from here unless an arm set its own.
    # `AUTO` — the constructor did not choose — is resolved by
    # `registry.select_manifest` in `__post_init__`, so a spec built
    # directly is under the same rule as one the CLI builds (#1367 review,
    # must-fix 2).
    manifest: Path | None | object = AUTO
    # The chunk manifest the run was given explicitly, when it is not the
    # one discovered beside the bundle (#1299). None means discover.
    chunk_manifest: Path | None = None
    # The profile every digest of this run is rendered under (#1302,
    # #1438): resolved once in `__post_init__` from the selected manifest
    # — its `profile:` key, else neutral, `D4D_PROFILE` overriding — and
    # recorded with the basis of that selection beside the digest md5
    # (#1443). The manifest's *blocks* may be declared unused by an arm's
    # header; the profile is the study's whenever the study's manifest
    # was selected, blocks or no blocks.
    profile: str | None = None
    profile_basis: str | None = None
    # Version 5 binds output destinations to the selected corpus root.
    # Historical render specs omit this field and replay under version 1.
    # Version 6 additionally binds the installed agentic toolchain.
    render_version: int | object = AUTO
    # Frozen when the run is specified, not read from the clock on each use.
    # A six-phase run takes tens of minutes and this study's sweep genuinely
    # ran past midnight UTC, so recomputing per call gave phases of one run
    # different `# Generated:` dates — and made the provenance digest, which is
    # computed after the last phase, attest a prompt that was never sent.
    run_date: str | object = AUTO
    # The study writes into the run-labelled layout under data/d4d_concatenated.
    # The GitHub assistant writes flat into data/sheets_d4dassistant. Rather than
    # two runners, the layout is a parameter — everything else is identical.
    out_dir: Path | None = None
    # Which runtime the rendered instruction should declare. Defaults to this
    # module's own, so the API path is unchanged. It is a parameter because the
    # agentic path needs the same instruction rendered for `Claude Code`: the
    # whole point of rendering is that nobody types the header by hand, and a
    # hardcoded runtime would force exactly that (#419).
    runtime: str = RUNTIME
    # Likewise the provider. `provider_identity()` reports the endpoint *this
    # process* is configured against, which is the right answer for a run this
    # process is about to make and the wrong one for rendering an instruction
    # another runtime will execute — it rendered "LBL CBORG (proxy to
    # Anthropic)" into a Claude Code header, a provider that run never touches.
    provider: str | None = None
    # The effort the launcher asserts for a runtime that does not expose it
    # in a route suffix (#2202). Rendered into the recorder line as
    # `--reasoning-effort`, so the model never edits a prescribed command;
    # the recorder still marks it asserted, not observed. None renders
    # nothing, which keeps every existing render spec byte-identical.
    reasoning_effort: str | None = None
    # Render the agentic recorder line's launch instruction as the name of
    # the variable that carries it (`--prompt-text-env D4D_LAUNCH_INSTRUCTION`)
    # rather than as the shell expansion `"${D4D_LAUNCH_INSTRUCTION:?...}"`
    # (#2282). Claude Code refuses a command carrying a parameter expansion
    # under `--permission-mode dontAsk` whatever the allow rules say, so the
    # expansion form can never run on a Claude Code arm; observed offline
    # with the pinned binary. False renders the expansion, which keeps every
    # existing render spec byte-identical; True is emitted into the spec.
    prompt_text_env: bool = False
    # Render the recorder line of an agentic renderer 6 to 8 instruction as
    # a complete command (#6320): it names the variable that holds this
    # specification, bound by its sha256 on the line (`--render-spec-env`,
    # `--render-spec-sha256`, #6065), and the variable that names the launch
    # instruction, as the native controller's registered line does. The
    # specification is not printed into the command, so a session that
    # appends its phases never has to reproduce it. The
    # recorder then takes the condition, runtime, provider, date, asserted
    # effort, receipt expectation and prompt files from the specification
    # the launcher rendered, so a session that copies the line cannot drop
    # them; the session adds only its own phase history. Fifteen runs of
    # series 2026-11-22b were sent the bare line, seven wrote a record that
    # failed its gates and all sixteen records misstated the effort. False
    # renders the bare line, which keeps every existing render spec
    # byte-identical; True is emitted into the spec and requires
    # `prompt_text_env`.
    complete_recorder_line: bool = False
    # Spell the bound toolchain of an agentic renderer 6 to 8 instruction
    # relative to the checkout it is launched from (#6314). The instruction
    # prints those locations into the datasheet's `# Schema:` header and into
    # every command; the absolute form put the operator's worktree path into
    # all 16 datasheets of 2026-11-22. False keeps the absolute spelling and
    # every existing render spec byte-identical; True is emitted into the spec.
    relative_toolchain: bool = False
    # The model the launcher will start an agentic renderer 6 to 8 session
    # on, where that is not the shared configuration's (#6311, #6312). The
    # header's `# Model:` line otherwise comes from that file, so a session
    # launched on another model was told to head its records with a model it
    # did not run on; the 2026-11-22 series worked around it with a
    # branch-only commit to the configuration file, which no commit on main
    # carries. Stated here it is part of the rendering specification the
    # record keeps, and the recorder's own note still reports the difference
    # from the shared configuration. None renders the configuration's name
    # and keeps every existing render spec byte-identical.
    launcher_model: str | None = None
    # Explicit term-conformance axis. Historical specs omit every term field.
    term_conformance_version: int = 0
    term_conformance_policy: dict | None = None
    term_conformance_vocabulary: dict | None = None
    term_conformance_schemas: dict | None = None
    term_conformance_artifacts: dict | None = None
    _term_policy_capture: bytes | None = field(default=None, init=False, repr=False)
    _term_conformance_snapshots: tuple | None = field(default=None, init=False, repr=False)
    _term_conformance_binding: bytes | None = field(default=None, init=False, repr=False)
    # Independent opt-in instruction axis; absent/zero preserves every historical renderer.
    api_playbook_version: int = 0
    native_source_attribution_version: int = 0
    native_source_attribution_max_checks: int | None = None
    # Separately selected restore-only runtime condition, never inferred from a label.
    removal_repair_version: int = 0
    receipt_completion_version: int = 0
    receipt_completion_registration: str | None = None
    shared_generation_version: int = 0
    shared_generation_registration: str | None = None
    native_shared_generation_version: int = 0
    native_shared_generation_registration: str | None = None
    _native_shared_generation_capture: Any = field(default=None, init=False, repr=False)
    _native_shared_generation_metadata: bytes | None = field(default=None, init=False, repr=False)
    _native_shared_runtime_capture: Any = field(default=None, init=False, repr=False)
    _native_shared_max_draft_checks: int | None = field(default=None, init=False, repr=False)
    # Explicit binding for input-pinning registration builders that predate
    # shared generation/native attribution. A spelling contract only; it
    # grants no execution authority and changes none of their identity gates.
    registered_input_paths: bool = False
    _registered_input_spellings: tuple[tuple[str, str | None], ...] | None = field(
        default=None, init=False, repr=False)
    bounded_carry_version: int = 0
    _shared_generation_capture: Any = field(default=None, init=False, repr=False)
    _replay_only: bool = field(default=False, repr=False)
    _automatic_run_date: str | None = field(default=None, init=False, repr=False)
    _agentic_artifact_paths: dict[str, str] | None = field(default=None, init=False, repr=False)
    _agentic_toolchain: dict | None = field(default=None, init=False, repr=False)
    _chunk_check_uses_manifest: bool = field(default=False, init=False, repr=False)
    _corpus_root: Path | None = field(default=None, init=False, repr=False)
    _api_header_values: dict[str, str] | None = field(default=None, init=False, repr=False)

    def __post_init__(self):
        if self.condition == "tuned" and not self._replay_only:
            raise ValueError("tuned is retired for new registrations (D67); historical records may only be replayed for reading")
        if type(self.registered_input_paths) is not bool:
            raise ValueError("registered_input_paths must be a boolean")
        if self.out_dir is not None:
            # An explicit override belongs to the launch directory. Freeze
            # it so later provenance readers cannot adopt an ancestor corpus.
            self.out_dir = Path(self.out_dir).absolute()
            if type(self.shared_generation_version) is int and self.shared_generation_version == 2:
                # The selected v2 captured contract requires a normalized
                # identity before any call, including symlink/.. spellings.
                self.out_dir = self.out_dir.resolve()
        if self.run_date is AUTO:
            self.run_date = datetime.now(timezone.utc).date().isoformat()
            self._automatic_run_date = self.run_date
        if self.render_version is AUTO:
            self.render_version = 7 if self.is_agentic else 8
        if self.render_version not in (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27):
            raise ValueError(f"unsupported prompt render version: {self.render_version}")
        from .native_shared_render import validate_spec as validate_native_shared
        validate_native_shared(self)
        from data_sheets_schema.native_source_attribution import validate as validate_native_attribution
        validate_native_attribution(self.native_source_attribution_version, native=_native_attribution_runtime(self),  # SF3
                                    renderer=self.render_version, max_checks=self.native_source_attribution_max_checks)
        if self.render_version == 24 and self.is_agentic:
            raise ValueError("renderer 24 is an API-only offline receipt boundary")
        if type(self.shared_generation_version) is not int or self.shared_generation_version not in (0, 1, 2):
            raise ValueError("shared_generation_version must be 0, 1 or 2")
        from .bc1_selection import validate_spec_mode
        validate_spec_mode(self)
        if self.condition == "generic_v10" and self.shared_generation_version != 1 and self.native_shared_generation_version != 1:
            raise ValueError("generic_v10 requires shared generation 1")
        if self.render_version == 25 and self.shared_generation_version != 1:
            raise ValueError("renderer 25 requires shared generation 1")
        if self.condition in SOURCE_HEADING_CONDITIONS or self.render_version == 27:
            if self.shared_generation_version != 2:
                raise ValueError("routing/API27 requires shared generation 2")
        if self.shared_generation_version:
            from .shared_generation import select
            select(self)
        if type(self.api_playbook_version) is not int or self.api_playbook_version not in (0, 1, 2, 3):
            raise ValueError("api_playbook_version must be 0, 1, 2 or 3")
        if self.api_playbook_version == 2 and self.shared_generation_version != 1:
            raise ValueError("api_playbook_version 2 requires shared_generation_version 1")
        if self.api_playbook_version == 3 and self.shared_generation_version != 2:
            raise ValueError("playbook3 requires shared generation 2")
        if self.api_playbook_version == 1 and (self.is_agentic or self.render_version != 8):
            raise ValueError("API playbook v1 supports only API renderer 8")
        if type(self.removal_repair_version) is not int or self.removal_repair_version not in (0, 1):
            raise ValueError("removal_repair_version must be 0 or 1")
        if self.removal_repair_version and (self.is_agentic or self.render_version != 8):
            raise ValueError("removal repair v1 requires API renderer 8")
        if type(self.receipt_completion_version) is not int or self.receipt_completion_version not in (0, 1, 2, 3):
            raise ValueError("receipt_completion_version must be 0, 1, 2 or 3")
        if self.receipt_completion_version == 2 and self.shared_generation_version != 1:
            raise ValueError("receipt_completion_version 2 requires shared_generation_version 1")
        if self.receipt_completion_version == 3 and self.shared_generation_version != 2:
            raise ValueError("receipt3 requires shared generation 2")
        if self.receipt_completion_version == 1 and (self.is_agentic or self.render_version != 8):
            raise ValueError("receipt completion v1 requires API renderer 8")
        if self.receipt_completion_version:
            from data_sheets_schema.receipt_completion import registration
            registration(self)
            if self.condition not in RECEIPT_CONDITIONS:
                raise ValueError("receipt completion requires a receipt-producing condition")
        elif self.receipt_completion_registration is not None:
            raise ValueError("receipt completion registration requires opt-in version 1")
        if type(self.complete_recorder_line) is not bool:
            raise ValueError("complete_recorder_line must be a boolean")
        if self.complete_recorder_line:
            # Renderer 6 is the first whose recorder line names the bound
            # interpreter, which is the spelling the specification is
            # appended to; renderers 9 and later already carry it (#6320).
            if not (self.is_agentic and self.render_version in (6, 7, 8)):
                raise ValueError("complete_recorder_line applies only to agentic renderers 6 to 8")
            if not self.prompt_text_env:
                # The line names the variable and never a shell expansion,
                # which Claude Code refuses under dontAsk (#2282).
                raise ValueError("complete_recorder_line requires prompt_text_env")
        if self.launcher_model is not None:
            if (type(self.launcher_model) is not str
                    or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/:\[\]-]{0,127}", self.launcher_model) is None):
                # One header token: the name is substituted into a `# Model:`
                # line and a shell-quoted command, never free text.
                raise ValueError(f"invalid launcher_model: {self.launcher_model!r}")
            if not (self.is_agentic and self.render_version in (6, 7, 8)):
                # The API path sends its own model and records it from the
                # response; the native controller registers its own.
                raise ValueError("launcher_model applies only to agentic renderers 6 to 8")
        if type(self.relative_toolchain) is not bool:
            raise ValueError("relative_toolchain must be a boolean")
        if (self.relative_toolchain or self.launcher_model is not None) and not self.complete_recorder_line:
            # The bare recorder line rebuilds the specification from flags,
            # and no flag states either key: the record's specification would
            # re-render another instruction and the render gate would read
            # `mismatch`, which is #6311 again (#6325 review, S2).
            raise ValueError("relative_toolchain and launcher_model require complete_recorder_line: "
                             "only the complete recorder line carries the specification that states them")
        if self.relative_toolchain and not (self.is_agentic and self.render_version in (6, 7, 8)):
            # Renderer 6 is the first to bind a toolchain; renderers 9 and
            # later are the native controller's, whose registration and
            # permission checks bind absolute locations (#6314).
            raise ValueError("relative_toolchain applies only to agentic renderers 6 to 8")
        if self.prompt_text_env and not (self.is_agentic and (self.render_version >= 9
                                                              or self.complete_recorder_line)):
            # Only agentic renderers 9 and later, and an earlier one rendering
            # the complete recorder line (#6320), carry the recorder line the
            # key changes; elsewhere it would be recorded and do nothing (#2313).
            raise ValueError("prompt_text_env applies only to agentic renderers 9 and later")
        self._chunk_check_uses_manifest = self.render_version >= 5 and self.is_agentic
        default_line = type(self).__dataclass_fields__["manifest_line"].default
        if self.native_shared_generation_version == 1 and self._replay_only:
            # Native replay restores captured paths below, without live discovery.
            self._corpus_root = None
        else:
            self.manifest = select_manifest(self.project, self.bundle, self.manifest)
            if self.manifest is not None:
                self.manifest = Path(self.manifest)
            from data_sheets_schema.corpus import root
            self._corpus_root = root(self.manifest)
            if self._corpus_root != Path.cwd().resolve():
                # CLI input paths belong to the launch directory, not to the
                # manifest's output tree. Preserve that identity in the record.
                if self.bundle is not None:
                    self.bundle = Path(self.bundle).absolute()
                if self.manifest is not None:
                    self.manifest = self.manifest.absolute()
                if self.chunk_manifest is not None:
                    self.chunk_manifest = Path(self.chunk_manifest).absolute()
            elif not self._replay_only and not provenance.registered_input_paths(vars(self)):
                # Replay preserves the recorded spelling, even when inputs moved
                # or the caller now runs from the original corpus root (#5213).
                # D76 also preserves registered input spellings: the registration
                # and completed-capture/native permission checks bind them exactly.
                for _attr in ("bundle", "manifest", "chunk_manifest"):
                    _val = getattr(self, _attr)
                    if _val is not None and Path(_val).is_absolute():
                        # A symlink before parent traversal can change the input
                        # selected by abspath; preserve the original spelling.
                        if ".." in Path(_val).parts:
                            continue
                        try:
                            _lex = Path(os.path.abspath(_val))
                            _rel = _lex.relative_to(self._corpus_root)
                            _lex.resolve().relative_to(self._corpus_root)
                            setattr(self, _attr, _rel)
                        except (OSError, RuntimeError, ValueError):
                            pass
        if self.chunk_manifest is not None:
            self.chunk_manifest = Path(self.chunk_manifest)
        elif ((self.render_version >= 4 and self.is_agentic)
              or (self.render_version >= 5 and self.manifest is not None
                  and self.condition in RECEIPT_CONDITIONS)):
            # The agentic playbook reads a chunk mapping even when discovery
            # chose it. Freeze that path for instruction replay (#1507).
            from data_sheets_schema.chunking import manifest_for
            self.chunk_manifest = manifest_for(self.bundle, source_manifest=self.manifest)
        if not self._replay_only and provenance.registered_input_paths(vars(self)):
            # Bind every fresh registered locator before headers, instructions
            # or capture: an unregistered base or conventional chunk discovery
            # can supply relative inputs even when the registration pins them
            # absolute (D76). absolute() preserves symlink/.. semantics; exact
            # registration and canonical-path guards remain responsible for
            # refusing mismatched or ambiguous authority. Replay stays literal.
            for _attr in ("bundle", "manifest", "chunk_manifest"):
                _val = getattr(self, _attr)
                if _val is not None:
                    setattr(self, _attr, Path(_val).absolute())
        if self.render_version >= 4 and self.is_agentic:
            self._agentic_artifact_paths = {
                "full": str(self.full_path), "core": str(self.core_path),
                "receipt": str(self.report_path.parent / f"{self.project}_coverage_receipt.yaml")}
            if self.render_version >= 5:
                self._agentic_artifact_paths["report"] = str(self.report_path)
        if self.render_version >= 6 and self.is_agentic and not self._replay_only:
            from data_sheets_schema.agentic_runtime import toolchain
            self._agentic_toolchain = toolchain()
            if self.relative_toolchain:
                from data_sheets_schema.agentic_runtime import checkout_relative
                self._agentic_toolchain = checkout_relative(self._agentic_toolchain)
        if self.manifest_line == default_line:   # an arm that declares its own header keeps it
            self.manifest_line = self.header_for_manifest(self.manifest)
        if self.profile is None:
            self._select_profile()
        else:
            from data_sheets_schema.profiles import profile_named
            profile_named(self.profile)                              # unknown names fail here, not mid-batch (#1585)
            if self.profile_basis is None:
                self.profile_basis = "stated by the caller"       # the record says why, always (#1549)

        from .shared_generation import select as select_shared
        select_shared(self)
        registration = None
        if self.shared_generation_version:
            from .shared_generation import parse_registration, capture
            registration = parse_registration(self.shared_generation_registration.encode("utf-8"))
            if not self._replay_only:
                capture(self)
        if self.native_shared_generation_version:
            from .native_shared_render import bind_selection
            bind_selection(self)
        if not self._replay_only:
            _bind_term_conformance(self)
        if not self._replay_only:
            # Retain the construction decision independently of mutable spec
            # attributes. Keep a private mirror for inspection, never authority.
            _freeze_input_binding(self, registration)
        else:
            _remember_replay_origin(self)

    def __copy__(self):
        # Shallow copying preserves the original binding, including any drift;
        # only dataclasses.replace performs a fresh validated construction.
        copied = object.__new__(type(self))
        copied.__dict__.update(self.__dict__)
        binding = _input_binding(self)
        if binding is not None:
            _remember_input_binding(copied, binding)
        return copied

    def __deepcopy__(self, memo):
        # Preserve original construction evidence, never recapture current
        # fields. Memoize before copying dynamic state, which may refer to self.
        copied = object.__new__(type(self))
        memo[id(self)] = copied
        copied.__dict__.update(copy.deepcopy(self.__dict__, memo))
        binding = _input_binding(self)
        if binding is not None:
            _remember_input_binding(copied, binding)
        return copied

    def _select_profile(self) -> None:
        from data_sheets_schema.profiles import select_profile
        sel = select_profile(self.manifest)
        self.profile, self.profile_basis = sel.name, sel.basis

    @property
    def profile_obj(self):
        """The `Profile` the digest is rendered under.

        RunSpec boundary: validated-caller

        RunSpec precondition: The RunSpec is under construction or its caller has validated the
        current binding before profile lookup; this property is not generation admission.
        """
        from data_sheets_schema.profiles import profile_named
        return profile_named(self.profile) if self.profile else None

    @property
    def profile_selection(self):
        """What the record states: the profile and why (#1443).

        RunSpec boundary: validated-caller

        RunSpec precondition: The RunSpec is under construction or its caller has validated the
        current binding before presenting the selected profile and basis.
        """
        from data_sheets_schema.profiles import Selection
        return Selection(self.profile_obj, self.profile_basis) if self.profile else None

    @staticmethod
    def header_for_manifest(manifest: Path | None) -> str:
        """RunSpec boundary: validated-caller

        RunSpec precondition: The constructor or validated rendering caller supplies the
        selected manifest path; this static helper formats metadata without reading inputs or
        authorizing execution.
        """
        if manifest is None:
            return ("# Source manifest: not used (no manifest selected; "
                    "the bundle was passed explicitly)")
        return f"# Source manifest: {manifest}"

    @property
    def is_agentic(self) -> bool:
        """Whether the runtime follows the shared agentic playbook.

        RunSpec boundary: validated-caller

        RunSpec precondition: The caller is constructing the RunSpec or has validated it before
        route selection; this property only classifies stored fields.
        """
        return self.runtime in AGENTIC_RUNTIMES

    @property
    def writes_receipt(self) -> bool:
        """Whether this run's procedure writes a coverage receipt (#2350).

        An agentic specification that binds the receipt's destination
        (renderer 4 and later) prescribes the receipt check whatever its
        condition, as the playbook does (#709). Any other run writes one only
        under a receipt condition (#710). One answer for the record the
        recorder writes and the block the launcher recomputes, so the two
        agree by construction.

        RunSpec boundary: validated-caller

        RunSpec precondition: The caller is constructing the RunSpec or has validated it before
        receipt-route selection; this property only classifies stored fields.
        """
        if self.is_agentic and self._agentic_artifact_paths is not None:
            return "receipt" in self._agentic_artifact_paths
        return self.condition in RECEIPT_CONDITIONS

    @classmethod
    def from_render_spec(cls, recorded: dict[str, Any], *, project: str,
                         method: str, label: str) -> "RunSpec":
        """Restore recorded substitutions without consulting live declarations.

        The source manifest contributes a recorded path/header, not bytes to
        this instruction. It may have moved since the run. Execution still
        requires a freshly validated spec; this object is only for replay.

        RunSpec boundary: validated-caller

        RunSpec precondition: The caller supplies a literal saved renderer specification for
        inspection; this factory validates/restores it and establishes replay origin, which
        never authorizes execution.
        """
        if "registered_input_paths" in recorded and recorded["registered_input_paths"] is not True:
            raise ValueError("registered_input_paths is recorded only as true")
        term_keys = {key for key in recorded if key.startswith("term_conformance_")}
        if term_keys and (term_keys != _TERM_CONFORMANCE_KEYS
                or type(recorded.get("term_conformance_version")) is not int
                or recorded["term_conformance_version"] != 1):
            raise ValueError("term conformance replay requires the complete explicit version 1 authority")
        if any(k.startswith("native_shared_") for k in recorded):
            from .native_shared_render import validate_metadata
            validate_metadata(recorded)
        if any(k.startswith("receipt_completion_") for k in recorded):
            from data_sheets_schema.receipt_completion_policy import select_policy
            select_policy(render_spec=recorded)
        if "launcher_model" in recorded and not isinstance(recorded["launcher_model"], str):
            # Emitted only when stated; a null would restore "not stated" and
            # then fail to round-trip (#2315).
            raise ValueError(f"invalid recorded launcher_model: {recorded['launcher_model']!r}; "
                             "the key is recorded only as a model name")
        if "relative_toolchain" in recorded and recorded["relative_toolchain"] is not True:
            # Emitted only as true (#2315, #6314).
            raise ValueError(f"invalid recorded relative_toolchain: {recorded['relative_toolchain']!r}; "
                             "the key is recorded only as true")
        if "complete_recorder_line" in recorded and recorded["complete_recorder_line"] is not True:
            # Emitted only as true, like `prompt_text_env` (#2315, #6320).
            # Checked before construction: the key licenses the env form
            # below renderer 9, so a misspelt one would otherwise be refused
            # as a misplaced `prompt_text_env`, which names the wrong cause.
            raise ValueError(f"invalid recorded complete_recorder_line: {recorded['complete_recorder_line']!r}; "
                             "the key is recorded only as true")
        spec = cls(project=project, method=method, label=label,
                   profile=recorded.get("profile") or "neutral",   # never live selection (#1468); the recorded values are restored below
                   profile_basis=recorded.get("profile_basis") or "replay",
                   arm=recorded.get("arm", ""), bundle=Path(recorded.get("bundle", "")),
                   condition=recorded["condition"],
                   render_version=recorded.get("render_version", 1),
                   chunk_manifest=Path(recorded["chunk_manifest"]) if recorded.get("chunk_manifest") else None,
                   manifest_line=recorded.get("manifest_line", ""),
                   manifest=None,
                   run_date=recorded.get("run_date", ""), runtime=recorded.get("runtime", ""),
                   provider=recorded.get("provider"),
                   reasoning_effort=recorded.get("reasoning_effort"),
                   prompt_text_env=recorded.get("prompt_text_env") is True,
                   complete_recorder_line=recorded.get("complete_recorder_line") is True,
                   relative_toolchain=recorded.get("relative_toolchain") is True,
                   launcher_model=recorded.get("launcher_model"),
                   term_conformance_version=recorded.get("term_conformance_version", 0),
                   term_conformance_policy=recorded.get("term_conformance_policy"),
                   term_conformance_vocabulary=recorded.get("term_conformance_vocabulary"),
                   term_conformance_schemas=recorded.get("term_conformance_schemas"),
                   term_conformance_artifacts=recorded.get("term_conformance_artifacts"),
                   native_source_attribution_version=recorded.get("native_source_attribution_version", 0),
                   native_source_attribution_max_checks=recorded.get("native_source_attribution_max_checks"),
                   api_playbook_version=recorded.get("api_playbook_version", 0),
                   removal_repair_version=recorded.get("removal_repair_version", 0),
                   receipt_completion_version=recorded.get("receipt_completion_version", 0),
                   receipt_completion_registration=(recorded.get("receipt_completion_registration") or {}).get("raw_json"),
                   shared_generation_version=recorded.get("shared_generation_version", 0),
                   shared_generation_registration=(recorded.get("shared_generation_registration") or {}).get("raw_json"),
                   native_shared_generation_version=recorded.get("native_shared_generation_version", 0),
                   native_shared_generation_registration=(recorded.get("native_shared_generation_registration") or {}).get("raw_json"),
                   registered_input_paths=recorded.get("registered_input_paths", False),
                   bounded_carry_version=recorded.get("bounded_carry_version", 0),
                   _replay_only=True)
        if spec.native_source_attribution_version:
            if {k for k in recorded if k.startswith("native_source_attribution_")} != {
                    "native_source_attribution_version", "native_source_attribution_max_checks",
                    "native_source_attribution_sha256"}:
                raise ValueError("invalid native source attribution render metadata")
            from data_sheets_schema.native_source_attribution import POLICY_SHA256, policy_text
            policy_text()
            if recorded.get("native_source_attribution_sha256") != POLICY_SHA256:
                raise ValueError("invalid recorded native source attribution policy SHA256")
        elif any(k.startswith("native_source_attribution_") for k in recorded):
            raise ValueError("historical specs omit native source attribution metadata")
        if spec.api_playbook_version:
            from data_sheets_schema.api_playbook import policy_identity
            if recorded.get("api_playbook_sha256") != policy_identity(version=spec.api_playbook_version)["sha256"]:
                raise ValueError("invalid recorded API playbook SHA256")
        elif "api_playbook_sha256" in recorded or "api_playbook_version" in recorded:
            raise ValueError("API playbook metadata is recorded only for opt-in version 1")
        if spec.shared_generation_version:
            from .shared_generation import descriptor, parse_registration, sha
            raw = spec.shared_generation_registration.encode("utf-8")
            parse_registration(raw)
            if (recorded.get("shared_generation_assets") != descriptor(version=spec.shared_generation_version, condition=spec.condition)["assets"]
                    or recorded.get("shared_generation_registration") != {"sha256": sha(raw), "raw_json": raw.decode("utf-8")}):
                raise ValueError("invalid recorded shared-generation authority")
        elif any(key.startswith("shared_generation_") for key in recorded):
            raise ValueError("historical specs omit shared-generation metadata")
        if spec.bounded_carry_version:
            from .bc1_selection import identity as bc1_identity
            if ({key for key in recorded if key.startswith("bounded_carry")}
                    != {"bounded_carry", "bounded_carry_version"}
                    or recorded.get("bounded_carry") != bc1_identity(spec)):
                raise ValueError("invalid recorded BC1 contract identity")
        elif any(key.startswith("bounded_carry") for key in recorded):
            raise ValueError("historical specs omit BC1 metadata")
        if spec.removal_repair_version:
            from data_sheets_schema.removal_repair import POLICY_SHA256
            if recorded.get("removal_repair_sha256") != POLICY_SHA256:
                raise ValueError("recorded removal repair policy digest differs")
        elif "removal_repair_sha256" in recorded or "removal_repair_version" in recorded:
            raise ValueError("historical specs omit removal repair policy keys")
        if "prompt_text_env" in recorded and recorded["prompt_text_env"] is not True:
            # `render_spec` emits the key only as true; any other spelling
            # would not round-trip and would be refused later as a changed
            # instruction, which names the wrong cause (#2315).
            raise ValueError(f"invalid recorded prompt_text_env: {recorded['prompt_text_env']!r}; "
                             "the key is recorded only as true")
        if spec.reasoning_effort is not None and spec.reasoning_effort not in provenance._EFFORT_LADDER:
            # The recorder's flag is a closed choice; the specification route
            # must not admit what the flag refuses (#2255).
            raise ValueError(f"invalid recorded reasoning effort: {spec.reasoning_effort!r}")
        manifest = recorded.get("manifest")
        spec.manifest = Path(manifest) if manifest else None
        spec.manifest_line = recorded.get("manifest_line", "")
        chunk_check_uses_manifest = recorded.get("chunk_check_uses_manifest", False)
        if not isinstance(chunk_check_uses_manifest, bool):
            raise ValueError("invalid recorded chunk-check manifest selection")
        # Older instructions omitted the command's manifest option. Retain
        # those exact bytes during replay; new specifications bind it (#1650).
        spec._chunk_check_uses_manifest = chunk_check_uses_manifest
        if "agentic_artifact_paths" in recorded:
            paths = recorded["agentic_artifact_paths"]
            expected = {"full", "core", "receipt"} | ({"report"} if spec.render_version >= 5 else set())
            if (not isinstance(paths, dict) or set(paths) != expected
                    or any(not isinstance(value, str) or not value for value in paths.values())):
                raise ValueError("invalid recorded agentic artifact paths")
            spec._agentic_artifact_paths = dict(paths)
        if spec.render_version >= 6 and spec.is_agentic:
            from data_sheets_schema.agentic_runtime import validate_toolchain
            spec._agentic_toolchain = validate_toolchain(recorded.get("agentic_toolchain"),
                                                         relative=spec.relative_toolchain)
        if spec.render_version >= 8 and not spec.is_agentic:
            spec._api_header_values = validate_api_header_values(recorded.get("api_header_values"))
        # A replay reads no live declaration — the manifest may be gone or
        # malformed since — so the profile is not resolved here either;
        # a replay never renders the digest (#1438).
        spec.profile = recorded.get("profile")                    # what was recorded, or None for an older spec
        spec.profile_basis = recorded.get("profile_basis")
        spec._replay_only = True
        # Completed-capture subclasses intentionally skip live __post_init__.
        # Successful literal restoration establishes their origin here too.
        _remember_replay_origin(spec)
        if spec.native_shared_generation_version:
            from .native_shared_render import restore
            restore(spec, recorded)
        # Selected term authority may reopen only its pinned retained inputs.
        # Restore saved manifest/native metadata first; construction deliberately
        # uses manifest=None while those literal replay fields are incomplete.
        _bind_term_conformance(spec)
        return spec

    @property
    def api_header_values(self) -> dict[str, str]:
        """Freeze the displayed request settings, independently of live config (#1809).

        RunSpec boundary: validated-caller

        RunSpec precondition: The caller has validated this RunSpec before observing or freezing
        request settings; recorded replay headers remain literal inspection data.
        """
        if self._api_header_values is None:
            if self._replay_only:
                raise ValueError("renderer v8 requires recorded API header values")
            self._api_header_values = request_header_values(_model_settings(self.condition))
        return dict(self._api_header_values)

    def bind_api_header_values(self, settings: dict[str, Any]) -> None:
        """Before planning or spending, bind the instruction to request settings.

        RunSpec boundary: validated-caller

        RunSpec precondition: The planning or execution caller has validated this RunSpec before
        this method reads selected policy/shared authority and binds request settings.
        """
        if self.render_version < 8 or self.is_agentic:
            return
        if self.api_playbook_version:
            from data_sheets_schema.api_playbook import policy_text
            policy_text(version=self.api_playbook_version)
        if self.removal_repair_version:
            from data_sheets_schema.removal_repair import policy_text as removal_policy_text
            removal_policy_text()
        if self.receipt_completion_version:
            from data_sheets_schema.receipt_completion import preflight
            preflight(self, settings)
        if self.shared_generation_version:
            from .shared_generation import preflight as shared_preflight
            shared_preflight(self, settings)
        actual = request_header_values(settings)
        if self._api_header_values is None and not self._replay_only:
            self._api_header_values = actual
        if self.api_header_values != actual:
            raise ValueError("API request settings differ from the pinned renderer v8 header values; "
                             "create a new run specification for the changed settings")

    @property
    def manifest_used(self) -> bool:
        """Whether the run consults a manifest at all: one is selected and
        the arm's header does not declare it unused (#603).

        RunSpec boundary: validated-caller

        RunSpec precondition: The caller is constructing the RunSpec or has validated it before
        consuming the selected manifest/header declaration; this property only classifies stored
        fields.
        """
        return self.manifest is not None and not manifest_declared_unused(self.manifest_line)

    def input_identity(self) -> dict[str, Any]:
        """Current bundle and manifest bytes, separate from billing identity.

        Keeping the ledger filename stable preserves old charges when a
        caller changes inputs. Stored pins, not renamed accounts, refuse
        mixing generations (#1402).

        RunSpec boundary: validated-caller

        RunSpec precondition: The planning/execution caller has validated the RunSpec
        immediately before hashing its selected inputs and shared authority; this method is not
        an independent admission gate.
        """
        from data_sheets_schema.chunking import manifest_for
        if self.api_playbook_version:
            from data_sheets_schema.api_playbook import policy_text
            policy_text(version=self.api_playbook_version)
        if self.removal_repair_version:
            from data_sheets_schema.removal_repair import policy_text as removal_policy_text
            removal_policy_text()

        def entry(path):
            if path is None:
                return None
            path = Path(path)
            return {"path": str(path.resolve()),
                    "sha256": hashlib.sha256(path.read_bytes()).hexdigest()
                    if path.is_file() else None}

        chunks = (self.chunk_manifest or manifest_for(self.bundle, source_manifest=self.manifest)) if self.bundle else None
        # The instrument is an input too (#1460): a resumed run under
        # another profile would render another digest for its remaining
        # phases and record only that one.
        digest = (schema_digest.fingerprint(schema_digest.digest_text("Dataset", profile=self.profile_obj))
                  if self.profile else None)
        completion = {}
        if self.receipt_completion_version:
            from data_sheets_schema.receipt_completion import schema_identity
            completion["receipt_completion_schema"] = schema_identity(self) if self.shared_generation_version else schema_identity()
        if self.shared_generation_version:
            from .shared_generation import assert_current
            completion["shared_generation"] = assert_current(self).identity()
        return {**completion, "bundle": entry(self.bundle),
                "source_manifest": entry(self.manifest) if self.manifest_used else None,
                "chunks": entry(chunks),
                "profile": {"name": self.profile, "digest_md5": digest},
                # The basis says *why* a profile was selected; the identity
                # carries *what* — the profile and its digest above and the
                # instruction hash below — so a comment edit to a manifest
                # an arm never consumed, or the same profile reached by
                # another route, does not refuse a resume (#1626).
                "instruction": {"render_version": self.render_version,
                                "spec": {k: v for k, v in self.render_spec().items() if k != "profile_basis"},
                                "sha256": hashlib.sha256(self.instruction.encode()).hexdigest()}}

    def render_spec(self) -> dict[str, Any]:
        """Everything `resolve_prompt` reads, for the record to keep.

        A record that stores only the resolved hash can say the instruction
        changed but not what it should have been. Storing the spec beside it
        lets `verify_request()` re-render and compare, which is what turns
        "do not intervene" from a rule into something detectable (#420).

        RunSpec boundary: validated-caller

        RunSpec precondition: The caller has validated the current RunSpec or is inspecting a
        genuine literal replay before serializing its rendering selection; serialization never
        authorizes execution.
        """
        policy_metadata = {}
        policy_metadata.update(_term_conformance_metadata(self))
        if self.native_shared_generation_version:
            from .native_shared_render import metadata
            policy_metadata.update(metadata(self))
        if self.bounded_carry_version:
            from .bc1_selection import identity as bc1_identity
            policy_metadata.update(bounded_carry_version=self.bounded_carry_version,
                                   bounded_carry=bc1_identity(self))
        if self.native_source_attribution_version:
            from data_sheets_schema.native_source_attribution import policy_identity
            policy_metadata.update(native_source_attribution_version=1,
                native_source_attribution_max_checks=self.native_source_attribution_max_checks,
                native_source_attribution_sha256=policy_identity()["sha256"])
        if self.api_playbook_version:
            from data_sheets_schema.api_playbook import policy_identity
            policy_metadata.update(api_playbook_version=self.api_playbook_version,
                                   api_playbook_sha256=policy_identity(version=self.api_playbook_version)["sha256"])
        if self.removal_repair_version:
            from data_sheets_schema.removal_repair import POLICY_SHA256 as REMOVAL_POLICY_SHA256
            policy_metadata.update(removal_repair_version=1, removal_repair_sha256=REMOVAL_POLICY_SHA256)
        if self.receipt_completion_version:
            from data_sheets_schema.receipt_completion import policy_identity, registration_identity
            policy_metadata.update(receipt_completion_version=self.receipt_completion_version,
                receipt_completion_policy_sha256=policy_identity(version=self.receipt_completion_version)["sha256"],
                receipt_completion_registration=registration_identity(self))
        if self.shared_generation_version:
            from .shared_generation import descriptor, parse_registration, sha
            raw = self.shared_generation_registration.encode("utf-8")
            parse_registration(raw)
            policy_metadata.update(shared_generation_version=self.shared_generation_version,
                shared_generation_registration={"sha256": sha(raw), "raw_json": raw.decode("utf-8")},
                shared_generation_assets=descriptor(version=self.shared_generation_version, condition=self.condition)["assets"])
        return {**policy_metadata,
                **({"registered_input_paths": True} if self.registered_input_paths else {}),
                **({"agentic_artifact_paths": dict(self._agentic_artifact_paths)}
                   if self.render_version >= 4 and self._agentic_artifact_paths is not None else {}),
                **({"agentic_toolchain": {"python": self._agentic_toolchain["python"],
                                         "resources": dict(self._agentic_toolchain["resources"])}}
                   if self.render_version >= 6 and self._agentic_toolchain is not None else {}),
                **({"chunk_check_uses_manifest": True} if self._chunk_check_uses_manifest else {}),
                **({"api_header_values": self.api_header_values}
                   if self.render_version >= 8 and not self.is_agentic else {}),
                "render_version": self.render_version,
                "chunk_manifest": str(self.chunk_manifest) if self.chunk_manifest is not None else None,
                "condition": self.condition, "arm": self.arm,
                "manifest_line": self.manifest_line, "run_date": self.run_date,
                "manifest": str(self.manifest) if self.manifest is not None else None,
                **({"profile": self.profile, "profile_basis": self.profile_basis} if self.profile else {}),   # the gate re-renders under them (#1581); absent on an older spec
                "runtime": self.runtime,
                "provider": self.provider or provider_identity()["provider"]
                or PROVIDER,
                **({"reasoning_effort": self.reasoning_effort} if self.reasoning_effort else {}),
                **({"prompt_text_env": True} if self.prompt_text_env else {}),
                **({"complete_recorder_line": True} if self.complete_recorder_line else {}),
                **({"relative_toolchain": True} if self.relative_toolchain else {}),
                **({"launcher_model": self.launcher_model} if self.launcher_model else {}),
                "bundle": str(self.bundle)}

    @cached_property
    def instruction(self) -> str:
        """The resolved instruction, rendered once per spec.

        `resolve_prompt` was called at send time and again when the provenance
        record was built after the last phase. It reads `provider_identity()`
        and `_model_settings()`, so anything that moved in between — an edited
        deterministic config, a changed endpoint — would have the record attest
        a prompt that was never sent.

        That is the same failure `run_date` is frozen to avoid, and the comment
        there says so: recomputing per call "made the provenance digest, which
        is computed after the last phase, attest a prompt that was never sent".
        A six-phase run takes tens of minutes, which is long enough for it to
        happen. Resolving once closes it for the whole spec rather than for one
        field of it.

        RunSpec boundary: validated-caller

        RunSpec precondition: Consumers must validate the same RunSpec before using cached
        instruction text with current inputs; uncached rendering checks the invariant, while the
        cached text remains inspectable evidence.
        """
        return resolve_prompt(self)

    @property
    def output_root(self) -> Path:
        """RunSpec boundary: validated-caller

        RunSpec precondition: The caller is constructing the RunSpec or has validated it before
        using derived output locations; deriving a path does not authorize writes.
        """
        if self.shared_generation_version == 2:
            # Keep the ordinary destination but freeze its absolute identity;
            # later cwd changes must not change selected output ownership.
            return self._corpus_root / CONCAT_DIR
        from data_sheets_schema.corpus import relative_to_root
        return (relative_to_root(CONCAT_DIR, self._corpus_root)
                if self._corpus_root is not None else CONCAT_DIR)

    @property
    def full_path(self) -> Path:
        """RunSpec boundary: validated-caller

        RunSpec precondition: The caller is constructing the RunSpec or has validated it before
        using the full-output location; deriving a path does not authorize writes.
        """
        if self.out_dir:
            return self.out_dir / f"{self.project}_d4d.yaml"
        return self.output_root / self.method / self.label / f"{self.project}_d4d.yaml"

    @property
    def core_path(self) -> Path:
        """RunSpec boundary: validated-caller

        RunSpec precondition: The caller is constructing the RunSpec or has validated it before
        using the core-output location; deriving a path does not authorize writes.
        """
        if self.out_dir:
            return self.out_dir / f"{self.project}_d4d_core.yaml"
        return (self.output_root / f"{self.method}_core" / self.label /
                f"{self.project}_d4d_core.yaml")

    @property
    def report_path(self) -> Path:
        """RunSpec boundary: validated-caller

        RunSpec precondition: The caller is constructing the RunSpec or has validated it before
        using the report location; deriving a path does not authorize writes.
        """
        if self.out_dir:
            return self.out_dir / f"{self.project}_reconciliation.md"
        return (self.output_root / f"{self.method}_core" / self.label /
                f"{self.project}_reconciliation.md")

    @property
    def metadata_dir(self) -> Path:
        """Where a run's *metadata* lives — provenance and resume state.

        One rule for both layouts, alongside the reconciliation report. This
        used to be three rules: provenance named `_provenance.yaml` in the study
        layout but `_d4d_metadata.yaml` in the assistant layout, and the
        progress file landing beside the *full* record while provenance landed
        in the `_core` directory. Reading a run's state then meant knowing which
        of three conventions applied.

        RunSpec boundary: validated-caller

        RunSpec precondition: The caller is constructing the RunSpec or has validated it before
        using the metadata directory; deriving a path does not authorize writes.
        """
        return self.out_dir or self.report_path.parent

    @property
    def provenance_path(self) -> Path:
        """RunSpec boundary: validated-caller

        RunSpec precondition: The caller is constructing the RunSpec or has validated it before
        using the provenance location; deriving a path does not authorize writes.
        """
        return self.metadata_dir / f"{self.project}_provenance.yaml"

    @property
    def base_prompt(self) -> Path:
        """RunSpec boundary: guarded
        """
        _require_registered_input_spellings(self)
        try:
            return CONDITION_PROMPTS[self.condition]
        except KeyError:
            raise ValueError(
                f"unknown prompt condition {self.condition!r}; expected one of "
                f"{sorted(CONDITION_PROMPTS)}. A run under an unrecognised "
                "condition cannot be placed in the study.") from None

    @property
    def prompt_files(self) -> list[Path]:
        """RunSpec boundary: validated-caller

        RunSpec precondition: The rendering/provenance caller has validated the current RunSpec
        before enumerating selected prompt assets; this list is not independent input or launch
        admission.
        """
        if self.native_shared_generation_version:
            from .native_shared_selection import capture_assets
            return [Path(a.pin.role[len("asset:"):]) for a in capture_assets()]
        if self.shared_generation_version:
            from .shared_generation import captured_assets
            return [Path(name) for name in sorted(captured_assets())]
        files = [self.base_prompt]
        if self.native_source_attribution_version:
            from data_sheets_schema.native_source_attribution import POLICY_PATH
            files.append(POLICY_PATH)
        if self.api_playbook_version:
            from data_sheets_schema.api_playbook import POLICY_PATH
            files.append(POLICY_PATH)
        if self.condition == "tuned":
            files += [TUNED_PROMPT, COMPONENTS / f"{self.project}.md"]
        if self.removal_repair_version:
            from data_sheets_schema.removal_repair import POLICY_PATH as REMOVAL_POLICY_PATH
            files.append(REMOVAL_POLICY_PATH)
        if self.receipt_completion_version:
            from data_sheets_schema.receipt_completion import POLICY_PATH as RECEIPT_POLICY_PATH
            files.append(RECEIPT_POLICY_PATH)
        return files


def prompt_body(path: Path = GENERIC_PROMPT) -> str:
    from data_sheets_schema.resources import resource_path
    text = resource_path(path).read_text(encoding="utf-8")
    if "## Prompt body" not in text:
        raise ValueError(f"{path} has no '## Prompt body' section")
    return text.split("## Prompt body", 1)[1].strip()


# Updated by hand when build_phase() reorders its parts; the instruction texts
# are hashed mechanically below, so wording changes cannot go unrecorded, but
# nothing derives this ordering from the code — keep it true.
ASSEMBLY_LAYOUT = ("schema digest, input bundle, source ranking, "
                   "declared naming, declared scope (#932), arm prompt, "
                   "carried artifacts, computed audit counts and core inventory "
                   "for reports, phase instruction; audit counts come from the "
                   "structured entries, never their prose summary (#1802); "
                   "core derived from the full record, not generated (#694); "
                   "audit and reconcile_full address the full record only, the "
                   "core being its projection (#705); "
                   "under a receipt condition the bundle carries [cNNN] chunk "
                   "markers and the full phase instruction asks for the "
                   "coverage receipt after the record (#710); a receipt entry "
                   "whose slot is not a path in the record just written gets "
                   "one follow-up turn — the full-phase exchange replayed as an "
                   "assistant turn, then the unresolved entries with their "
                   "chunk and ordinal and the re-addressing instruction — whose "
                   "answer moves the entry only to a resolving path or drops it "
                   "(#952); the report phase ends with a dispositions table, "
                   "checked against the records before the run completes, and "
                   "a report with contradictory claims, unrecorded changes or "
                   "a missing dispositions table is regenerated once with the "
                   "discrepancies named (#929, #1181); the report phase "
                   "carries the core class's top-level slot inventory before "
                   "its instruction, so the model can see which slots the core "
                   "declares — the gate still judges presence in the two "
                   "records, and the inventory decides only whether a finding "
                   "carries the 'core class declares no such slot' cause (#998)")


def context_blocks(spec: "RunSpec") -> dict[str, Any]:
    """Which manifest-derived blocks this run actually sent (#1069 review).

    The ranking (#596), naming (#668) and scope (#932) blocks each return
    None for a reason — the arm declares the manifest unused, or the project
    declares nothing — and each also returns None when the manifest cannot be
    read at all, which from a working directory other than the repository
    root is silent. Nothing else in provenance distinguishes those cases:
    `assembly_digest` hashes constants and `resolved_prompt_digest` hashes the
    arm instruction, both identical across projects. So a run that sent no
    scope block looked exactly like one that sent it.

    Recorded per block: whether it was sent and how many bytes, so a run whose
    rule refers to a declaration it never received says so in its own record.

    RunSpec boundary: validated-caller

    RunSpec precondition: The generation/provenance caller supplies the unchanged validated
    spec or its literal recorded rendering selection before manifest-derived context
    inspection; these observations do not independently prove consumption.
    """
    out: dict[str, Any] = {}
    # A spec that predates the field (a reconstructed one, a duck-typed one
    # in a test) consulted the study's manifest, which is what the default
    # says.
    manifest = getattr(spec, "manifest", DEFAULT_MANIFEST)
    for name, fn in (("source_ranking", source_ranking_block),
                     ("declared_naming", naming_block),
                     ("declared_scope", scope_block)):
        try:
            text = fn(spec.project, spec.manifest_line, manifest=manifest)
        except Exception:                                      # noqa: BLE001
            out[name] = {"sent": False, "basis": "renderer raised"}
            continue
        out[name] = ({"sent": True, "bytes": len(text.encode("utf-8"))}
                     if text else
                     {"sent": False,
                      "basis": ("no manifest was selected for this run"
                                if manifest is None else
                                "arm declares the manifest unused"
                                if spec.manifest_line
                                and manifest_declared_unused(spec.manifest_line)
                                else "project declares none, or the manifest "
                                     "was not readable")})
    return out


def assembly_digest(render_version: int = 8, *, api_playbook_version: int = 0, removal_repair_version: int = 0, receipt_completion_version: int = 0, native_source_attribution_version: int = 0, shared_generation_version: int = 0, bounded_carry_version: int = 0, native_shared_generation_version: int = 0) -> dict[str, Any]:
    """Fingerprint of how requests are assembled, for provenance (#353).

    The prompt-file and resolved-text hashes witness the arm prompt only. #352
    moved the phase instruction after the carried artifacts and reworded two
    instructions — a change that materially altered every request — yet a
    record made the day before and the day after carried byte-identical prompt
    evidence. This digest covers what those hashes do not: the phase
    instruction texts, report re-check headers and the order the parts are
    assembled in.
    """
    if type(native_shared_generation_version) is not int or native_shared_generation_version not in (0, 1):
        raise ValueError('unsupported native shared assembly version')
    if native_shared_generation_version or render_version == 26:
        axes = (api_playbook_version, removal_repair_version, receipt_completion_version,
                native_source_attribution_version, shared_generation_version, bounded_carry_version)
        if (native_shared_generation_version != 1 or type(render_version) is not int
                or render_version != 26 or any(type(axis) is not int or axis != 0 for axis in axes)):
            raise ValueError('native shared assembly requires its exact selected axes')
        from .native_shared_render import assembly_digest as native_assembly
        return native_assembly()
    instructions = {phase: phase_instruction(phase, render_version)
                    for phase in PHASE_INSTRUCTIONS}
    layout = ASSEMBLY_LAYOUT
    if render_version >= 12:
        from data_sheets_schema.source_review import INVENTORY_HEADER
        layout += "; hash-bound source-review inventory before audit/report instruction: " + INVENTORY_HEADER
    parts = [layout, instructions, REGATE_HEADERS]
    if render_version >= 13:
        parts.append({"native_phase1_receipts": NATIVE_PHASE1_RECEIPTS,
                      "native_source_stop": NATIVE_SOURCE_STOP,
                      "native_evidence_stop": NATIVE_EVIDENCE_STOP})
    if render_version >= 16:
        parts.append({"source_metadata_header": SOURCE_METADATA_HEADER_V16})
    if render_version >= 19:
        parts.append({"audit_schema_semantics_header": SCHEMA_SEMANTICS_HEADER_V19})
    if render_version >= 24:
        from data_sheets_schema.rereceipt import HEADER, INSTRUCTION, POLICY
        from data_sheets_schema.receipts import RERECEIPTS_INSTRUMENT
        parts.append({"full_rereceipt_header": HEADER, "full_rereceipt_instruction": INSTRUCTION,
                      "full_rereceipt_policy": POLICY, "receipts_instrument": RERECEIPTS_INSTRUMENT})
    if api_playbook_version:
        if type(api_playbook_version) is not int or (api_playbook_version, render_version) not in ((1, 8), (2, 25), (3, 27)):
            raise ValueError("API playbook v1 supports only API renderer 8")
        from data_sheets_schema.api_playbook import policy_identity
        parts.append({"api_playbook_version": api_playbook_version, "api_playbook_sha256": policy_identity(version=api_playbook_version)["sha256"],
                      "adaptation": "API policy + declarations + full header + selected decision rules + phase return"})
    if type(removal_repair_version) is not int or removal_repair_version not in (0, 1):
        raise ValueError("unsupported removal repair assembly version")
    if removal_repair_version:
        if render_version != 8:
            raise ValueError("removal repair v1 requires API renderer 8")
        from data_sheets_schema.removal_repair import policy_identity
        parts.append({"removal_repair": policy_identity()})
    if type(receipt_completion_version) is not int or receipt_completion_version not in (0, 1, 2, 3):
        raise ValueError("unsupported receipt completion assembly version")
    if receipt_completion_version:
        if (receipt_completion_version, render_version) not in ((1, 8), (2, 25), (3, 27)):
            raise ValueError("receipt completion requires API renderer 8")
        from data_sheets_schema.receipt_completion import policy_identity
        parts.append({"receipt_completion": policy_identity(version=receipt_completion_version)})
    if type(native_source_attribution_version) is not int or native_source_attribution_version not in (0, 1):
        raise ValueError("unsupported native source attribution assembly version")
    if native_source_attribution_version:
        if type(render_version) is not int or render_version not in range(16, 24):
            raise ValueError("native source attribution assembly requires renderer 16 through 23")
        from data_sheets_schema.native_source_attribution import policy_identity
        parts.append({"native_source_attribution": policy_identity(),
                      "ordering": "saved report draft preflight before unchanged terminal evidence check"})
    if shared_generation_version or render_version in (25, 27):
        if (type(shared_generation_version) is not int
                or (shared_generation_version, render_version, api_playbook_version, receipt_completion_version)
                   not in ((1, 25, 2, 2), (2, 27, 3, 3))
                or native_source_attribution_version or removal_repair_version):
            raise ValueError("shared-generation assembly requires its exact selected axes")
        from .shared_generation import descriptor
        layout += "; shared_generation_v1: common contracts once; typed workers + source-first omission + integration; checked exact audit carry; bound terminal reconstruction"
        parts[0] = layout
        if shared_generation_version == 1:
            parts.append({"shared_generation": descriptor()})
        else:
            layout += "; source-heading routing: complete captured projection and ordinary counted request journal"
            parts[0] = layout
            parts.append({"shared_generation": {name: descriptor(version=2, condition=name)
                                                for name in SOURCE_HEADING_MODES.values()}})
    if type(bounded_carry_version) is not int or bounded_carry_version not in (0, 1):
        raise ValueError("unsupported BC1 assembly version")
    if bounded_carry_version:
        if (shared_generation_version, render_version, api_playbook_version, receipt_completion_version) != (1, 25, 2, 2):
            raise ValueError("BC1 assembly requires its explicit shared1/API25/playbook2/receipt2 tuple")
        from .bc1_selection import contract_identity
        layout += "; BC1: lossless workers; preplanned bounded groups; final cross-group check; separate model projection"
        parts[0] = layout
        parts.append({"bounded_carry": contract_identity()})
    basis = json.dumps(parts, sort_keys=True)
    return {"sha256": hashlib.sha256(basis.encode("utf-8")).hexdigest(),
            "layout": layout}


def resolved_prompt_digest(spec: RunSpec) -> dict[str, Any]:
    """A hash of the text the model is actually sent.

    The module docstring claimed the resolved text's hash goes into provenance.
    It did not: only the *file* was hashed, so two runs whose requests differed
    in project, arm, label, model, provider or date were indistinguishable by
    their recorded prompt evidence. Substitution is exactly what makes the file
    and the request different objects, so the request needs its own hash.

    RunSpec boundary: validated-caller

    RunSpec precondition: The generation/provenance caller has validated the current spec
    before combining its cached instruction digest with current inputs; hashing cached text
    is not fresh input admission.
    """
    text = spec.instruction
    return {"sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
            "bytes": len(text.encode("utf-8"))}


def agentic_selected_inputs(spec: RunSpec) -> str:
    """Bind every manifest-dependent playbook step to this run's inputs.

    RunSpec boundary: validated-caller

    RunSpec precondition: resolve_prompt has validated this RunSpec before deriving its
    manifest, bundle and artifact command arguments; this formatter does not admit
    execution.
    """
    import shlex
    paths = spec._agentic_artifact_paths
    def command(*args):
        return shlex.join(["poetry", "run", "d4d", *map(str, args)])

    chunk_selection = (["--manifest", spec.manifest if spec.manifest is not None else "none"]
                       if spec._chunk_check_uses_manifest else [])

    text = (
        "\n\n## Selected inputs for all four phases (renderer v4)\n\n"
        "This section overrides the input paths and manifest-dependent commands in "
        "d4d-full-core.md. Keep its evidence boundary, receipt protocol and phase order. "
        "Apply these selections in every phase and in the orchestrator's transcript audit.\n\n"
        f"Read only this source bundle: `{spec.bundle}`. Read this chunk manifest first: "
        f"`{spec.chunk_manifest}`. Use its ordered chunk IDs and line windows. "
        "Replace the playbook's default chunk-path read and bundle-chunk check with:\n\n"
        + command("bundle", "chunk", "--bundle", spec.bundle, "--chunk-manifest", spec.chunk_manifest,
                  *chunk_selection, "--check", "--strict") + "\n\n"
        "Require current canonical coverage under the selected rule. Stop on failure; "
        "do not regenerate or replace the selected manifest during this run.\n\n"
    )
    if spec.manifest_used:
        text += (
            f"The only source manifest for this run is `{spec.manifest}`. Its declarations "
            "supply naming, ranking and scope. Replace the playbook's scope read with:\n\n"
            + command("download", "scope", "--manifest", spec.manifest, "--project", spec.project)
            + "\n\nAfter generating and validating the pair, replace the scope completion check with "
            "this check of the current pair only:\n\n"
            + command("download", "scope", "--manifest", spec.manifest, "--project", spec.project,
                      "--check", "--record", paths["full"], "--record", paths["core"], "--strict")
            + "\n\nIf no scope is declared, report that no scope declaration was available. "
            "For every other command using --project, pass this selected source manifest through "
            "the command's own --manifest option when present, or through the root "
            "`d4d --manifest PATH <command>` option otherwise.\n\n"
        )
    else:
        text += (
            "No source manifest is used. Do not read the playbook's default source manifest "
            "or run its manifest-dependent scope commands. Report scope as undeclared; "
            "do not infer declarations from another dataset or from an ambient registry.\n\n"
        )
    text += (
        "Before Phase 2, use this exact receipt check, then repeat it with --write after provenance recording:\n\n"
        + command(*(["--manifest", spec.manifest if spec.manifest is not None else "none"]
                    if spec.render_version >= 5 else
                    ["--manifest", spec.manifest] if spec.manifest_used else []),
                  "receipts", "check", "--method", spec.method, "--label", spec.label,
                  "--project", spec.project, "--bundle", spec.bundle,
                  "--chunk-manifest", spec.chunk_manifest, "--strict") + "\n\n"
        "For scripts/agentic_observed.py, replace its --bundle and --manifest values with "
        f"`{spec.bundle}` and `{spec.chunk_manifest}` respectively; its --receipt names this "
        f"run's `{paths['receipt']}`. "
        "Supply only the actual transcripts of this run. Do not read any default chunk mapping.\n"
    )
    return text


def resolve_prompt(spec: RunSpec, *, _include_shared: bool = True, _omit_phase_contract: str | None = None) -> str:
    """The exact instruction text this run will receive.

    Built here rather than handed to the model as a file reference, so the text
    in the request is the text that was hashed.

    RunSpec boundary: guarded
    """
    if getattr(spec, "native_shared_generation_version", 0) or spec.render_version == 26:
        from .native_shared_render import instruction
        return instruction(spec)
    body = prompt_body(spec.base_prompt)
    if spec.api_playbook_version:
        from data_sheets_schema.api_playbook import adapt_template
        body = adapt_template(body, version=spec.api_playbook_version)
    ident = provider_identity()
    api_values = spec.api_header_values if spec.render_version >= 8 and not spec.is_agentic else None
    settings = _model_settings(spec.condition) if api_values is None else None
    subs = {
        "{PROJECT}": spec.project,
        "{ARM}": spec.arm,
        "{METHOD}": spec.method,
        "{BUNDLE}": str(spec.bundle),
        "{LABEL}": spec.label,
        "{MANIFEST_LINE}": spec.manifest_line,
        # Substituted, not hardcoded. The first live API run emitted records
        # headed "Agent runtime: Claude Code" on "claude-opus-5[1m]" because
        # this prompt was written for the agent path and reused verbatim — the
        # artifact asserted a runtime and model it never touched.
        "{RUNTIME}": spec.runtime,
        "{PROVIDER}": spec.provider or ident["provider"] or PROVIDER,
        "{MODEL}": (api_values["Model"] if api_values is not None
                    else spec.launcher_model or settings["name"]),
        # v2 introduced `{DATE}` but nothing substituted it, so the literal
        # string reached the model. Its records carry the right date only
        # because the model read it off `{LABEL}` and guessed correctly.
        "{DATE}": spec.run_date,
    }
    # Keep pinned templates intact. Version 2 emits a complete shell command
    # with the same selected inputs, quoting paths and labels independently
    # of their human-readable header substitutions (#1403).
    if spec.render_version >= 2:
        import shlex
        def recording_command(match):
            command = match.group(1)
            for key, value in subs.items():
                command = command.replace(key, shlex.quote(value))
            # The manifest that was *selected*, even when the arm's header
            # declares its context blocks unused: the recorder selects the
            # profile from it, and the header still governs what the input
            # block attests (#1461). `none` means none was selected.
            command += " --manifest " + shlex.quote(str(spec.manifest) if spec.manifest is not None else "none")
            if spec.profile:
                # The profile this instruction was rendered under: the
                # recorder runs in another process, where the environment
                # that may have selected it is not set (#1581).
                command += " --profile " + shlex.quote(spec.profile)
            if spec.chunk_manifest is not None:
                command += " --chunk-manifest " + shlex.quote(str(spec.chunk_manifest))
            if spec.reasoning_effort:
                command += " --reasoning-effort " + shlex.quote(spec.reasoning_effort)
            return command
        body = re.sub(r"(?m)^([ \t]*(?:poetry run )?d4d provenance record[^\n]*)$",
                      recording_command, body)
    for k, v in subs.items():
        body = body.replace(k, v)

    if spec.render_version >= 3:
        # Keep replay/backfill unambiguous even when no explicit chunk
        # selection needs the new pre-provenance receipt command.
        body += f"\n\n<!-- D4D prompt renderer version {spec.render_version} -->\n"
    if spec.render_version == 3 and spec.runtime in CLAUDE_CODE_RUNTIMES and spec.chunk_manifest is not None:
        import shlex
        args = ["poetry", "run", "d4d"]
        if spec.manifest is not None:
            args += ["--manifest", str(spec.manifest)]
        args += ["receipts", "check", "--method", spec.method, "--label", spec.label,
                 "--project", spec.project, "--bundle", str(spec.bundle),
                 "--chunk-manifest", str(spec.chunk_manifest), "--strict"]
        body += ("\n\n## Selected Phase-1 receipt manifest (renderer v3)\n\n"
                 "Before Phase 2 and before provenance exists, use this receipt-check command "
                 "for the selected inputs when following d4d-full-core.md:\n\n"
                 + shlex.join(args) + "\n")
    if spec.render_version >= 4 and spec.is_agentic:
        body += agentic_selected_inputs(spec)
    if spec.render_version >= 5 and spec.is_agentic:
        paths = spec._agentic_artifact_paths
        conventional = {
            "full": CONCAT_DIR / spec.method / spec.label / f"{spec.project}_d4d.yaml",
            "core": CONCAT_DIR / f"{spec.method}_core" / spec.label / f"{spec.project}_d4d_core.yaml",
            "report": CONCAT_DIR / f"{spec.method}_core" / spec.label / f"{spec.project}_reconciliation.md",
            "receipt": CONCAT_DIR / f"{spec.method}_core" / spec.label / f"{spec.project}_coverage_receipt.yaml",
        }
        # Replace only the historical template's paths, not occurrences in
        # the already-rooted selected-input appendices.
        head, marker, tail = body.partition("\n\n## Selected inputs for all four phases")
        for key, old in conventional.items():
            head = head.replace(str(old), paths[key])
        body = head + marker + tail
        body += "\n\n## Authoritative output destinations (renderer v5)\n\n"
        body += "Use these destinations in every phase and every playbook command:\n\n"
        body += "\n".join(f"- {key}: `{paths[key]}`" for key in ("full", "core", "receipt", "report")) + "\n"

    # v1 hardcodes `# Generated: 2026-07-28` where every neighbouring header
    # line takes a placeholder, so every record produced under it since that
    # date carries a false one — the twelve baseline-generic runs made on
    # 2026-07-31 all claim 2026-07-28. Normalising the resolved text fixes it
    # without editing v1, whose bytes are pinned as the published baseline for
    # the 2026-07-28 series. See #214.
    body = re.sub(r"(?m)^(\s*#\s*Generated:).*$", rf"\1 {spec.run_date}", body)

    if spec.condition == "tuned":
        from data_sheets_schema.resources import resource_path
        comp = resource_path(COMPONENTS / f"{spec.project}.md")
        block = comp.read_text(encoding="utf-8") if comp.exists() else ""
        body = body.replace(
            "# Mode: four-phase project agent, generic prompt",
            "# Mode: four-phase project agent, tuned prompt")
        if spec.api_playbook_version:
            body = body.replace("# Mode: API phase controller, generic prompt",
                                "# Mode: API phase controller, tuned prompt")
        body = body.replace(
            "# Prompt: src/download/prompts/d4d_generic_arm_prompt.md "
            "(identical for all projects)",
            f"# Prompt: {TUNED_PROMPT}\n    # Prompt components: {comp}")
        body = body.replace(
            "RETURN:",
            "PROJECT-SPECIFIC EVIDENCE — the following statements describe this "
            "project's input set. They are factual claims about the corpus. They "
            "state nothing about what the output should contain, how many slots "
            "to populate, or how this record should compare to any other.\n\n"
            f"{block}\n\nRETURN:", 1)
    if spec.render_version >= 6 and spec.is_agentic:
        from data_sheets_schema.agentic_runtime import portable_text, instruction_adapter
        body = portable_text(body, spec._agentic_toolchain) + instruction_adapter(spec)
    if spec.render_version >= 7 and spec.is_agentic:
        from data_sheets_schema.agentic_runtime import temperature_instructions
        body = temperature_instructions(body)
    if spec.relative_toolchain:
        from data_sheets_schema.agentic_runtime import RELATIVE_TOOLCHAIN_NOTE
        body += RELATIVE_TOOLCHAIN_NOTE
    if spec.complete_recorder_line:
        # After every text adapter, as renderers 9 and later do: the
        # serialized specification must never be rewritten by one (#6320).
        digest = hashlib.sha256(render_spec_payload(spec).encode("utf-8")).hexdigest()
        body, lines = re.subn(
            r"(?m)^([^\n]* -m data_sheets_schema\.cli provenance record[^\n]*)$",
            lambda match: (match.group(1) + " --render-spec-env " + RENDER_SPEC_VARIABLE
                           + " --render-spec-sha256 " + digest
                           + " --prompt-text-env " + LAUNCH_INSTRUCTION_VARIABLE),
            body)
        if lines != 1:
            # A template with no recorder line, or with two, would render an
            # instruction whose record nothing binds.
            raise ValueError(f"complete_recorder_line found {lines} provenance record lines to complete, not one")
        body += COMPLETE_RECORDER_LINE_NOTE
    if spec.render_version >= 8 and not spec.is_agentic:
        body = api_header_instructions(body, api_values)
    if spec.render_version >= 9:
        from data_sheets_schema.resources import resource_path
        from data_sheets_schema.evidence_assertions import protocol_for_renderer
        protocol = protocol_for_renderer(spec.render_version)
        evidence_text = resource_path(
            Path(f"src/download/prompts/evidence_protocol_v{protocol}.md")).read_text(encoding="utf-8")
        if spec.is_agentic and spec.render_version >= 13:
            # Keep the published protocol and renderer <=12 byte-replayable.
            # v13 narrows the native stop instruction to the checks it governs.
            historical = ("results and confirm the agent stopped on any failed check, as well as verifying\n"
                          "the original-freeze hashes and final artifacts. Current-file validation alone\n"
                          "cannot establish that tool-history requirement.")
            if evidence_text.count(historical) != 1:
                raise ValueError("native source-review stop instruction cannot be resolved")
            evidence_text = evidence_text.replace(historical, NATIVE_SOURCE_STOP)
            body += "\n\n" + NATIVE_PHASE1_RECEIPTS
        body += "\n\n" + evidence_text
        if spec.render_version >= 16:
            body += "\n\n" + source_metadata_block(spec)
        if spec.is_agentic:
            body += native_evidence_instructions(spec)
            # Add this after portable command/path adaptation: the serialized
            # specification itself must never be rewritten by a text adapter.
            import shlex
            payload = shlex.quote(json.dumps(spec.render_spec(), sort_keys=True, separators=(",", ":")))
            source = (" --prompt-text-env " + LAUNCH_INSTRUCTION_VARIABLE if spec.prompt_text_env
                      else ' --prompt-text "${D4D_LAUNCH_INSTRUCTION:?Set D4D_LAUNCH_INSTRUCTION to the exact saved launch instruction}"')
            body = re.sub(
                r"(?m)^([^\n]* -m data_sheets_schema\.cli provenance record[^\n]*)$",
                lambda match: match.group(1) + " --render-spec-json " + payload + source,
                body)
            body += ("\nThe launcher must set D4D_LAUNCH_INSTRUCTION to the exact saved instruction "
                     "file supplied on stdin. The provenance command verifies that file against "
                     "the registered rendering specification. Do not reconstruct or edit it.\n")
            if spec.prompt_text_env:
                body += ("The provenance command reads that variable itself: run the line exactly as "
                         "written, and do not expand or replace the variable in the shell.\n")
    if spec.render_version >= 10:
        # Both arms receive the same complete output contracts. API requests
        # also put the applicable contract after their carried artifacts.
        body += f"\n\n## Required phase output contracts (renderer {spec.render_version})\n\n"
        if spec.shared_generation_version:
            # The complete instruction carries common content once. Actual
            # applicable wires omit its base copy and carry the complete suffix.
            body += "\n\n".join(evidence_phase_contract(phase, spec.render_version, _include_shared=False)
                for phase in EVIDENCE_PHASE_CONTRACTS if phase != _omit_phase_contract)
            if _include_shared:
                body += "\n\n" + shared_evidence_contract()
        else:
            body += "\n\n".join(evidence_phase_contract(phase, spec.render_version)
                                  for phase in EVIDENCE_PHASE_CONTRACTS)
    if spec.removal_repair_version:
        from data_sheets_schema.removal_repair import policy_text as removal_policy_text
        body += "\n\n" + removal_policy_text()
    if spec.receipt_completion_version:
        from data_sheets_schema.receipt_completion import policy_text, registration_identity
        body += "\n\n" + policy_text(version=spec.receipt_completion_version) + "\nRegistration: " + json.dumps(registration_identity(spec), sort_keys=True)
    if spec.bounded_carry_version:
        from .bc1_selection import PROCEDURE
        body += "\n\n" + PROCEDURE
    return body


NATIVE_PHASE1_RECEIPTS = """## Native Phase 1 corrections and the Phase 2 gate (renderer v13)

Before core derivation, the generator may correct this attempt's draft full
record and coverage receipt: YAML syntax, slot paths, chunk dispositions and
source quotations, including adding or removing extracted assertions. Every
correction must use the registered sources already read and preserve the
registered bundle/chunk identity. Keep one review entry per manifest chunk.
Do not invent an earlier read or receipt write, reconstruct missing initial
entries at the end, or change historical artifacts. The transcript preserves
each original write, failed check and correction for independent review.

A failed Phase 1 schema, term or receipt check is a correction opportunity,
not a terminal evidence/source-review failure. After changing the full record,
repeat schema and term validation. After changing either the full record or
receipt, rerun the exact selected strict receipt check. Core derivation must
wait for its successful result on the current files; a pending check or a pass
from before a subsequent write is insufficient. Do not resume an attempt the
controller or ledger has already stopped.

Use the strict command's exit status and registered receipt floors. Incomplete
slot coverage, short unattesting snippets, value-token overlap and attribution
diagnostics are reported separately; they are not all strict failures. Do not
pad or weaken receipts to improve counts. Exit zero does not prove entailment:
independent review still checks every claim's source, subject and scope.

These permissions cover the generator's Phase 1 work only. The operator must
preserve the measured writes and results rather than repair them after the run.
Failed Phase 3/4 evidence or source-review checks remain terminal under the
rules below; a later passing check cannot erase a terminal failure.
"""

NATIVE_SOURCE_STOP = """results and confirm the agent stopped on a failed Phase 3/4 evidence-assertion
check or an uncheckable source-review inventory, as well as verifying the
original-freeze hashes and final artifacts. Phase 1 receipt corrections are
governed by the pre-derivation gate, not this terminal-stop rule. Current-file
validation alone cannot establish either tool-history requirement."""

NATIVE_EVIDENCE_STOP = (
    "Preserve the originals and audit unchanged. A failed evidence_assertions check "
    "above, or an uncheckable source_review inventory, is terminal: stop this attempt "
    "without rewriting the rejected evidence or sending another paid request. "
    "This rule does not make a Phase 1 receipt correction terminal. "
    "The orchestrator must rerun the final check on the same files before acceptance.\n"
)


def native_evidence_instructions(spec: RunSpec) -> str:
    """Bind the native evidence protocol to this run's exact destinations.

    RunSpec boundary: validated-caller

    RunSpec precondition: The guarded rendering/native-registration caller supplies the
    unchanged selected spec before deriving native evidence commands; command text is not
    execution authority.
    """
    import shlex
    paths = spec._agentic_artifact_paths
    directory = Path(paths["core"]).parent / "evidence"
    original_full = directory / "original_full.yaml"
    original_core = directory / "original_core.yaml"
    audit = directory / "audit.json"
    args = [spec._agentic_toolchain["python"], "-m", "data_sheets_schema.evidence_assertions",
            "--audit", str(audit), "--bundle", str(spec.bundle),
            "--manifest", str(spec.chunk_manifest), "--original-full", str(original_full),
            "--original-core", str(original_core)]
    if spec.render_version >= 11:
        from data_sheets_schema.evidence_assertions import protocol_for_renderer
        args += ["--protocol-version", str(protocol_for_renderer(spec.render_version))]
    if spec.render_version >= 16 and spec.manifest_used:
        args += ["--source-manifest", str(spec.manifest), "--project", spec.project]
    freeze = (
        "from pathlib import Path\nimport hashlib, json\n"
        f"pairs = {[(paths['full'], str(original_full)), (paths['core'], str(original_core))]!r}\n"
        "pins = {}\nfor src, dst in pairs:\n"
        "    raw = Path(src).read_bytes()\n"
        "    Path(dst).parent.mkdir(parents=True, exist_ok=True)\n"
        "    with Path(dst).open('xb') as stream:\n        stream.write(raw)\n"
        "    pins[dst] = hashlib.sha256(raw).hexdigest()\n"
        "print(json.dumps({'original_sha256': pins}, sort_keys=True))\n"
    )
    command = shlex.join([spec._agentic_toolchain["python"], "-c", freeze])
    source_inventory = ""
    if spec.render_version >= 12:
        source_inventory = (
            "\nBefore the audit, read the complete original source-review inventory:\n\n"
            + shlex.join([spec._agentic_toolchain["python"], "-m", "data_sheets_schema.source_review",
                          "--record", str(original_full), "--artifact", "original_full"])
            + "\n\nBefore every report or report rewrite, read the final inventory anew:\n\n"
            + shlex.join([spec._agentic_toolchain["python"], "-m", "data_sheets_schema.source_review",
                          "--record", paths["full"], "--artifact", "final_full"])
            + "\n\nCover every listed value and copy the exact artifact hash into source_review.\n")
    draft = ""
    if spec.native_source_attribution_version:
        from data_sheets_schema.native_source_attribution import instructions
        draft = instructions(spec)
    return (
        "\n\n## Native evidence execution (renderer v9)\n\n"
        "Immediately after Phase 2, before auditing or changing either record, "
        "freeze both originals with this exclusive-write command. Stop if a destination exists:\n\n"
        + command + "\n\n" + source_inventory
        + f"Write the Phase 3 audit JSON, including its evidence arrays, to {audit}. "
        "Check it before applying any recommendation:\n\n"
        + shlex.join(args) + "\n\n" + draft
        + "After reconciliation, core derivation and reporting, check all evidence and "
        "declared relationship removals with:\n\n"
        + shlex.join(args + ["--final-full", paths["full"], "--final-core", paths["core"],
                             "--report", paths["report"]]) + "\n\n"
        + (NATIVE_EVIDENCE_STOP if spec.render_version >= 13 else
           "Preserve the originals and audit unchanged. Stop on any failed check. "
           "The orchestrator must rerun the final check on the same files before acceptance.\n")
    )


def _model_settings(condition: str | Any | None = None) -> dict[str, Any]:
    if hasattr(condition, "condition"):
        condition = condition.condition
    cfg = load_generation_config()
    found = bool(cfg)
    m = (cfg.get("model") or {}) if isinstance(cfg, dict) else {}
    name = m.get("name") or "claude-opus-5"
    settings = {
        "name": name,
        "temperature": float(m.get("temperature", 0.0)),
        "max_tokens": int(m.get("max_tokens", DEFAULT_MAX_TOKENS)),
        # The file the values came from — or None, with the note, when the
        # shipped config was not found and the defaults above applied (#1529).
        "config_path": str(DETERMINISTIC_CONFIG) if found else None,
        "temperature_applies": accepts_temperature(name),
    }
    # What the request says about thinking (#1047). On claude-opus-5 thinking
    # is on by default — omitting the parameter runs adaptive — so a run with
    # no thinking block on `full` was not "not asked". Stating the parameter
    # changes nothing the model does; it puts the request on record, so the
    # log's "no thinking block" can be read against what was asked. It does
    # not make an absent block a provider fault: under adaptive the model
    # decides per request, and a `full` phase with no block is a legal
    # outcome — the corpus has it on 11 of 152 logs (CM4AI 8 of its 33,
    # VOICE 2, AI_READI 1; 14 full-phase entries, 9 of them CM4AI's), across
    # four CM4AI labels and two prompt versions (#1047 review). `budget_tokens`
    # is never sent — it returns 400 on this family — so the issue's own
    # proposed shape is refused here, and a test holds that line. A model that
    # predates adaptive thinking gets no parameter and a note, mirroring the
    # temperature gate.
    if not found:
        settings["config_note"] = (f"{DETERMINISTIC_CONFIG} was not found (from the working directory, the "
                                   "checkout or the installed package); the built-in defaults above apply")
    if accepts_adaptive_thinking(name):
        # Every v10 condition, the routed ones included, declares the display
        # (owner, D06, 2026-10-19): the 270 s stream-timeout rationale applies to
        # each, and no v10 condition had run (#5043, #5061 F4).
        if isinstance(condition, str) and (CONDITION_AXES.get(condition) or {}).get("base") == "v10":
            settings["thinking"] = {"type": "adaptive", "display": "summarized"}
        else:
            settings["thinking"] = {"type": "adaptive"}
    else:
        settings["thinking_note"] = (
            f"not requested: {name} is not on the list of families known to "
            "accept adaptive thinking (ADAPTIVE_THINKING_MODELS), and this "
            "runner never sends budget_tokens")     # the observable fact, not a cause (#1112 round 2)
    effort = (m.get("thinking") or {}).get("effort") if isinstance(m.get("thinking"), dict) else None
    if effort:
        settings["effort"] = str(effort)
    if not settings["temperature_applies"]:
        # The config declares temperature 0.0 and this model refuses the
        # parameter, so the declared value is inert. Recording that here means
        # the provenance says "not applicable" instead of restating a setting
        # that never reached the request.
        settings["temperature_note"] = (
            f"{name} rejects `temperature` (400: deprecated for this model), "
            f"so the {settings['temperature']} "
            + (f"declared in {DETERMINISTIC_CONFIG}" if found else "defaulted here")
            + " is not sent and does not apply. Sampling "
            "for this model family is selected by model-name suffix "
            "(-low/-medium/-high/-xhigh/-max), not by parameter.")
    return settings


@dataclass
class PhaseRequest:
    phase: str
    system: str
    cached_blocks: list[dict[str, Any]] = field(default_factory=list)
    messages: list[dict[str, Any]] = field(default_factory=list)

    def approx_tokens(self) -> int:
        """Rough input size of this request.

        `cached_blocks` are not added separately: `build_phase` starts the
        message parts with `list(cached)`, so those blocks are already inside
        `messages` and counting both double-counted the bundle — the largest
        thing in the request, and the one a cost estimate most needs right
        (#580).
        """
        chars = len(self.system)
        for m in self.messages:
            c = m.get("content")
            chars += len(c) if isinstance(c, str) else sum(
                len(x.get("text", "")) for x in c)
        return chars // 4


#: The system prompt every phase is sent (#1138 review, S2: sent on all six
#: phases and never in the assembly digest, so it is swept as sent text).
PHASE_SYSTEM = ("You generate Datasheets-for-Datasets records. The declared "
                "input bundle is your only source of dataset facts. The schema "
                "digest defines structure, never content. Never consult a "
                "previously generated D4D record. Read a source statement with "
                "its governing clause or heading and any explicit local change "
                "of scope. A future commitment or aim can govern later clauses "
                "and every item of an enumeration even when those items do not "
                "repeat the modal verb. A matching snippet or an audit's quoted "
                "fragment can omit that context; inspect the enclosing passage. "
                "A plan does not establish that an element is present, an "
                "operation has been applied, or a capability is currently "
                "absent. Do not infer actual-presence booleans or completed "
                "methods from a plan, and do not turn an ambition into an "
                "assertion of current non-attainment. Preserve supported plans "
                "with explicit status in fields that permit them. Before "
                "writing a list of present data, check every member separately: "
                "the list's presence claim applies to each member, including "
                "members inside prose. A qualification in another field does "
                "not supply a missing status here. A claimed absence or lack "
                "of comparable resources also needs affirmative source support, "
                "not just a goal to create or improve something. Before "
                "calling sources contradictory or choosing a source-priority "
                "winner, compare their subject, units, population/release, "
                "observation time and numerical meaning: exact value, "
                "approximation, range or bound. Twelve is compatible with more "
                "than ten. Different figures, units or document dates alone "
                "do not prove a conflict. Call a conflict only when comparable "
                "claims cannot both be true; where comparability is uncertain, "
                "retain the qualified observations and that uncertainty. Keep "
                "bounds as bounds and do not silently combine populations. "
                "Preserve the relationships that make a value a fact: a "
                "count's source unit and owning instance type, a table cell's "
                "row and column, and the role asserted by a container, slot "
                "or enum. A correct number or name attached to a different "
                "type or role is a different claim. Schema examples and "
                "affiliations cannot supply that relationship. If extracted "
                "table structure is ambiguous, omit the unsupported mapping "
                "and state the limitation; proximity or similar headings "
                "are not evidence of cell ownership. A prose disclaimer "
                "does not negate an unsupported structured role: remove "
                "that role while preserving supported neutral facts in an "
                "appropriate text field. Governing headings also apply to "
                "organizational quantities and other contextual claims, not "
                "only data content. Keep each clause's source identity when "
                "combining evidence from several sources.")

#: Runner-written headers that precede sent material (the chunk-marker note
#: under a receipt condition, the re-address listing, the regate's two
#: parts). Constants so the sweep of authored sent text reaches them.
CHUNK_MARKER_NOTE = ("# Chunk markers: a line of the form [cNNN] opens each chunk; "
                     "the markers are not part of the bundle's text.\n\n")
READDRESS_HEADER = "# Receipt entries whose slot is not a path in the record above\n\n"
REGATE_HEADERS = ("# Reconciliation report as written\n\n", "# Report discrepancies\n\n")

#: Headers the runner writes above sent material (S3, round 2): the carry
#: labels, the repair phase's two parts, and the bundle head templates.
CARRY_LABEL = "# {name}\n\n"
AUDIT_COUNTS_HEADER = "# Computed audit counts\n\n"
REPAIR_HEADERS = ("# Record that failed validation\n\n", "# Validator findings\n\n")
BUNDLE_HEAD = "# Declared input bundle — {bundle}\n"
BUNDLE_MD5_LINE = "# bundle_md5: {md5}\n"



PHASE_INSTRUCTIONS = {
    "full": (
        "Phase 1. Produce the FULL D4D record for class `Dataset`. Use only "
        "keys the schema digest declares, and fill them in this order: a "
        "class's structured slots first (name, id, affiliations, grants and "
        "kin must not sit empty while their content sits in prose), then "
        "`description` as the default home for narrative, and `notes` last — "
        "only for content `description` cannot hold. Evidence commentary — "
        "source conflicts, what a value was transcribed from, questions the "
        "sources leave unanswered — goes in `source_caveats`, never in "
        "`notes`. Never restate a sibling slot's value, and never invent a "
        "key. Output only the YAML, beginning with the header comment block "
        "specified above. No commentary before or after."),
    # Appended to `full` only under RECEIPT_CONDITIONS (#710). Keyed here so
    # the assembly digest covers its wording.
    "full_receipt": (
        f" Then, on its own line, write exactly {RECEIPT_MARK} and follow it "
        "with the coverage receipt as a second YAML document, per the arm "
        "prompt's receipt rule: `bundle_md5` as given with the bundle, and one "
        "`chunks` entry per `[cNNN]` marker in the bundle, in order, in exactly "
        "this shape (#738):\n"
        "bundle_md5: <as given>\n"
        "chunks:\n"
        "- id: c001\n  status: extracted\n  extracted:\n"
        "  - slot: funders[0].grant_id\n    snippet: \"<verbatim text from c001>\"\n"
        "  - slot: funders[0]\n    snippet: \"<one passage attesting the whole entry>\"\n"
        "- id: c002\n  status: nothing_relevant\n  reason: <why>\n"
        "- id: c003\n  status: redundant_with\n  chunks: [c001]\n"
        "- id: c004\n  status: duplicate_of\n  of: c001\n"
        "Every snippet part (split on `...`) must be at least 8 characters "
        "after case and punctuation folding; shorter snippets fail the check "
        "(#739). No other text after the receipt."),
    # Sent once, after `full`, only when a receipt entry names a slot the
    # record does not carry (#952): the v8 CM4AI canary receipted the
    # Dataverse subject line under `subject`, a name the schema has no slot
    # for, for a value it had placed under `keywords`. The rule the model
    # broke is the receipt rule above; this is the mechanism behind it.
    "full_readdress": (
        "Receipt re-addressing. The receipt entries listed above name a "
        "`slot` that is not a path in the record you just wrote; each is "
        "identified by its chunk and its `entry` ordinal within that chunk's "
        "`extracted` list. For each, answer with exactly one action: "
        "`new_slot`, the path in that record where the snippet's value "
        "actually sits, or `drop: true` with a `reason` when the record does "
        "not carry the value at all. Echo `chunk`, `entry` and `slot` as "
        "given. Do not change the record and do not add entries. Output only "
        "a YAML document of exactly this shape:\n"
        "readdress:\n"
        "- chunk: c026\n  entry: 4\n  slot: subject\n  new_slot: keywords[12]\n"
        "- chunk: c003\n  entry: 0\n  slot: funders[9].award\n  drop: true\n  reason: <why>"),
    "core": (
        "Phase 2. Produce the CORE D4D record for class `CoreDataset`, using "
        "the declared bundle and the completed full record supplied above. The "
        "core record must not assert anything the full record does not support. "
        "Use only keys the schema digest declares; structured slots first, "
        "then `description`, with `notes` last and only for content "
        "`description` cannot hold; evidence commentary in `source_caveats` "
        "— never an invented key. Output only the YAML."),
    # The four "also flag" classes are v8 plan step E2 (PR #928). This
    # instruction is shared by every condition, so adding them moved every
    # condition's assembly digest — one re-baseline, registered in the plan.
    "audit": (
        "Phase 3. Audit the FULL record against the declared bundle and the "
        "evidence boundary. The core record supplied above is a projection "
        "derived from the full record, not a second source: it cannot state "
        "anything the full record does not, so every finding concerns the "
        "full record (`record: full`) and is repaired there. Report, as a "
        "JSON object with keys `findings` (a list of {severity, record, slot, "
        "issue}) and `summary` (a non-empty JSON string, never an object or "
        "array): any slot whose value the bundle does not "
        "support, any omission the bundle clearly supports, any internal "
        "inconsistency, and any value whose shape does not conform to the "
        "schema digest supplied above — prose where the schema requires a "
        "list, enum values the schema does not define, or source commentary "
        "embedded inside a name, identifier or affiliation value. Also flag: "
        "a value that states documentation is absent, pending or held "
        "elsewhere instead of answering the field; a value answering a "
        "neighboring field (an access route in `future_guarantees` or "
        "`format`, a prohibition statement in `prohibition_reason`); a plan, "
        "proposal or earlier release stated as the dataset's current state; "
        "and a figure computed from other figures presented as one a source "
        "reported. Before summarizing, inspect every occurrence of a claim "
        "about availability, deployment, collection, processing or privacy, "
        "including prose and nested list entries. Check each occurrence "
        "and every member of a composite inventory separately: an 'includes' "
        "or 'consists of' assertion assigns presence to every listed member, "
        "even inside a sensitivity, governance or other contextual field. "
        "A list may mix present and planned members; do not transfer one "
        "member's evidence or status to the others. Compare each member "
        "with the supporting passage's subject, release/date and status: "
        "completed, in progress, planned or unstated. Include the governing "
        "clause or heading when checking and quoting that status, including "
        "future scope inherited across a list or sentence. A present-element "
        "boolean and an applied-method assertion each need evidence of that "
        "state; a neighboring plan or a generic goal does not supply it. "
        "Also audit negative current-state claims, including an asserted "
        "absence of comparable resources: require a source that establishes "
        "the absence, rather than inferring it from a development goal. "
        "Check any claimed source conflict for numerical and contextual "
        "incompatibility before applying the declared source ranking. "
        "A repository or tool "
        "description establishes a capability, not its use on this dataset; "
        "a format table alone does not establish released availability. "
        "A caveat in another field does not qualify an unqualified assertion "
        "here. Name every affected slot separately; include in its issue "
        "the source (and chunk when available), a short supporting passage "
        "and the qualifier the record lost. Preserve supported plans in a "
        "field that permits them, with their status explicit, rather than "
        "removing all planned facts. For a privacy or identifiability field, "
        "also verify that the passage attests the operation in the privacy "
        "role that field asserts. Tokenization, controlled access, local "
        "storage or a software name alone does not attest de-identification "
        "or anonymity. Keep documented processing facts in the fields they "
        "answer, and retain a privacy method where the source actually "
        "attests it. Check structured relationships as well as literal "
        "values: pair each count with the source's counted unit and its "
        "owning instance type, preserve table row/column ownership, and "
        "verify the subject and responsibility asserted by every role "
        "container and enum. A correct caveat cannot justify an unsupported "
        "type or role. Inspect contextual quantities under governing "
        "headings too. Calculate any summary totals from the final findings "
        "list and its severity values, and put them in the summary string. "
        "Keep the findings list separate from that string. Output only JSON."),
    "reconcile_full": (
        "Phase 4a. Apply the audit findings and emit the corrected full "
        "record in its entirety, header block included. The core record "
        "supplied above is a projection of the full record and will be "
        "re-derived from what you emit: it has nothing to absorb from and "
        "nothing to reconcile against, so do not copy from it or edit toward "
        "it. Repair what a finding names, including other occurrences of "
        "the same unsupported assertion, only with content the input "
        "bundle supports, and remove what a finding identifies as "
        "unsupported. Before editing, find every mention of each affected fact "
        "throughout the full record, including synonyms and members of prose "
        "inventories in fields the audit did not name. After repairing the "
        "named locations, revisit the occurrences left unchanged; the audit's "
        "list of findings is not a complete occurrence inventory. Check every "
        "member of a mixed-status list individually. Qualify or omit an "
        "unsupported member without discarding supported members or changing "
        "a supported presence boolean to false. Recheck negative current-state "
        "claims as well: an aim to create or improve a resource does not prove "
        "that comparable resources are absent. Where a repair adds an item — "
        "an exact figure the bundle "
        "states, an entry the record had folded into another — put it in the "
        "slot the schema says it belongs in. Every value you write or change "
        "must conform to the schema digest supplied above — a repair that "
        "fixes evidence but breaks shape is still a defect. Recheck the "
        "subject, release/date, operational status and field meaning of "
        "every added or changed assertion against its source passage; a "
        "repair must not introduce a stronger availability or privacy claim. "
        "An audit recommendation is also subject to this check: restore the "
        "governing source context before accepting an isolated quotation as "
        "an applied method or present element. Correct a manufactured source "
        "conflict when its observations are compatible; do not drop an "
        "observation merely to follow a source-priority recommendation. "
        "Keep a supported plan or in-progress fact qualified in its own "
        "value where that field permits it, with evidence commentary in "
        "source_caveats. Before returning, also compare "
        "each count with its owning type and source unit, each table-derived "
        "claim with its row and column, and each typed role with its subject "
        "and responsibility. Check unchanged entries as well as repairs. "
        "Remove unsupported structural assertions instead of retaining "
        "them with disclaimers; preserve independently supported neutral "
        "facts in appropriate text. Do not borrow a schema example or an "
        "affiliation to fill a different entity type. If the audit and all "
        "these source checks require no change, emit the record unchanged. "
        "Output only YAML."),
    "reconcile_core": (
        "Phase 4b. Apply the audit findings that concern the CORE record and "
        "emit the corrected core record in its entirety, header block included. "
        "It must remain consistent with the reconciled full record supplied "
        "above and assert nothing the full record does not support. "
        "Consistency runs in both directions for a slot both records carry: "
        "such a slot must state what the reconciled full record states — the "
        "same items, the same granularity, the same precision — **under the "
        "same bundle-support gate as every other edit**. Mirror only content "
        "the input bundle supports, and never copy a value an audit finding "
        "identified as unsupported: an audit finding always outranks "
        "mirroring, and a fabrication the two records agree on is worse than "
        "one only one record carries, because agreement is what a reader "
        "checks. If the full record lists five funders the bundle supports, "
        "list the same five; if it itemizes what this record merged, "
        "itemize. Asserting less than the full record in a shared slot is a "
        "divergence, not caution — the two records are two views of one "
        "dataset, and a reader of either must learn the same facts where "
        "they overlap. Mirroring adds and aligns; it never deletes: a slot "
        "this record carries that the reconciled full record does not "
        "populate, and that no audit finding challenged, stays exactly as it "
        "is — some slots exist only in this record's schema, and the full "
        "record's silence there orders nothing. Content the full record "
        "carries in a slot this record's schema does not declare stays out: "
        "that is projection, not disagreement. Every "
        "value you write or change must conform to the schema digest supplied "
        "above. If no "
        "finding requires a change, emit it unchanged. Output only YAML."),
    "report": (
        "Phase 4c. Write the reconciliation report as Markdown: what the audit "
        "found, what was changed in each record and why, and what was left "
        "as-is and why. Use the `Computed audit counts` block for finding "
        "totals and severity subtotals: it is calculated from the structured "
        "finding entries, which outrank an inconsistent model-written audit "
        "summary. If that block is unavailable, count the actual entries "
        "before stating a total; never infer zero from missing or malformed "
        "audit data. Both the original records and the reconciled records "
        "are supplied above: compare them and report the differences you can "
        "see. Do not describe a change you cannot locate in that comparison — "
        "if the two are identical for a finding, say the finding was left "
        "as-is. A slot absent before and after was not removed: describe "
        "its continued omission in prose without a disposition row. A fact "
        "newly added from the source bundle was not relocated from the "
        "original record; a relocation needs an original source location "
        "and a final destination carrying that fact. Check every member of "
        "a grouped action claim separately. Check each statement against "
        "the records before you write it. Do not report a slot as "
        "removed if it is still present, and do not state that a slot is not "
        "declared in the schema without the schema digest supporting you: both "
        "are checked against the records afterwards, and a report that fails "
        "that check is worse than a shorter one that does not. Write it even "
        "when nothing changed. End with a section headed `## Dispositions` "
        "holding one Markdown table with the columns "
        "`| slot | disposition | record | reason |`: one row per slot the "
        "audit touched or the reconciliation changed, and one per slot the "
        "audit questioned but you left as-is. `slot` is the backticked record "
        "path (`funders[0].grant_id`), `disposition` exactly one of `removed`, "
        "`changed`, `added`, `retained`, `record` one of `full`, `core`, "
        "`both`. For a slot reported retained, changed or added, name `both` "
        "only where the core record carries it: the core schema declares "
        "fewer slots than the full one — its top-level inventory is the "
        "`# Core schema inventory` block above — and a slot it does not "
        "declare (`citation`, `consent_revocations`, …) is `full`. "
        "Every row is checked against the records afterwards: a slot "
        "reported removed must be absent from the record named, one reported "
        "retained, changed or added must be present there. Write the table "
        "even when it has one row. Output only Markdown."),
    # Sent once when the report's claims contradict the records (#929): the
    # gate that used to read the report only after the run.
    "report_regate": (
        "Report re-check. Correct the listed mismatches: claims the records "
        "do not show, changes the report does not record, or a missing "
        "dispositions table. For an unrecorded removal, add a removed "
        "disposition row for that slot. Rewrite the whole report so that every "
        "disposition row and every statement matches the records supplied, "
        "keeping everything that was already right. Check every finding "
        "total and severity subtotal against the computed audit counts "
        "supplied, not the audit's prose summary. Output only Markdown."),
}

EVIDENCE_PHASE_CONTRACTS = {
    "audit": (
        "Audit output contract. Return a JSON object with findings and summary. "
        "Each finding must contain severity, record, slot, issue, and a nonempty "
        "evidence array. Quotations embedded in issue do not replace that array. "
        "Use the evidence element shapes in Evidence protocol v1: a source filename, "
        "chunk and exact quote, or an original artifact, JSON Pointer path, op and "
        "exact quote. Source IDs are not filenames. Bind every allegation about "
        "an original value or missing qualifier to that actual original location; "
        "include each governing source passage needed to support the allegation. "
        "Use only artifacts available to this phase; do not infer a core header "
        "from the full record. If the alleged missing text is present, withdraw "
        "that allegation. For every rejected structured relationship, also include "
        "remove_relationship with its original-full path and the identity required "
        "by the protocol; the recommendation must remove that relationship. "
        "Keep summary a nonempty string with counts computed from findings. "
        "For no findings, return an empty findings list and an accurate summary. "
        "This complete contract applies even where an earlier example lists only "
        "severity, record, slot and issue. Output only JSON."),
    "reconcile_full": (
        "Reconciliation evidence contract. Check each audit allegation against "
        "the frozen originals and its declared evidence before applying it. "
        "Perform every supported remove_relationship action under Evidence "
        "protocol v1, preserving the identifiers and structured values of "
        "surviving members. A retained relationship with a disclaimer is not "
        "removal. Do not rewrite the audit or originals to make a check pass. "
        "Output the complete corrected full record as YAML."),
    "report": (
        "Report evidence contract. The complete Markdown report must contain "
        "exactly one section headed ## Evidence assertions before its final "
        "## Dispositions section. That evidence section contains only a JSON "
        "code block with a claims array using Evidence protocol v1. Supply "
        "an assertion for each claim about an original quotation, qualifier or "
        "header and for each source-attributed factual clause. Use original_full, "
        "original_core, final_full and final_core for the actual artifact states; "
        "a repaired header cannot establish its original presence. Empty claims "
        "are allowed only when the report makes none of those claims. On a "
        "report re-check, preserve or correct this appendix along with the prose "
        "and Dispositions table; do not drop required evidence when repairing "
        "another defect. Output the complete report as Markdown."),
}


AUDIT_RECORD_CONTRACT_V14 = """### Audit record and artifact names (renderer v14)

Every findings[].record must be exactly one of "full", "core", or "both".
This field names the record(s) affected by the finding, not an evidence state.
Use "full" for a full-record finding. Use "core" or "both" only when the
affected core is actually supplied to this phase and its defect is established;
do not infer unavailable core content from the full. The API audit receives
only the original full record, so its findings use "full".

Evidence assertions use a different field and namespace: artifact names the
exact state containing a quotation, such as "original_full" or "original_core"
during the audit. The report can also cite "final_full" and "final_core" when
those files are supplied. The audit's source_review.artifact must be
"original_full"; the final report's source_review.artifact must be "final_full".
Never put these artifact names in findings[].record, or full/core/both in an
artifact field. These rules also complete shortened finding examples in the
playbook. Preserve the frozen originals and failed evidence; an invalid audit
still stops the attempt rather than being renamed or repaired after rejection.

### Synthetic audit namespace example

This is a minimal evidence-contract fixture, not a schema-valid D4D or evidence
for this run. Do not copy its facts, paths, source names, chunk IDs or digest.
Use the actual inventory hash, all populated values and applicable sources.
For this fixture only, original_full consists of the following UTF-8 bytes,
including the single newline after the YAML line:

```yaml
description: The service is deployed.
```

The fixture's protocol.txt chunk c001 contains the exact source sentence
"The service is planned." A plan does not establish deployment or its absence.
The complete audit below flags the unsupported completion claim for revision;
it does not claim the service was never deployed. The finding concerns the
full record, while its evidence and source review refer to original_full:

```json
{
  "findings": [
    {
      "severity": "medium",
      "record": "full",
      "slot": "description",
      "issue": "The description asserts deployment, but the source establishes only a plan. Preserve the prospective scope.",
      "review_paths": ["/description"],
      "evidence": [
        {"artifact": "original_full", "path": "/description", "op": "contains", "quote": "The service is deployed."},
        {"source": "protocol.txt", "chunk": "c001", "quote": "The service is planned."}
      ]
    }
  ],
  "summary": "1 finding: 0 high, 1 medium, 0 low.",
  "source_review": {
    "artifact": "original_full",
    "sha256": "ad1fad38d9cb4f243ffb1c64d011fee0965a9e561dd87128b96b351f5be95860",
    "values": [
      {
        "path": "/description",
        "claims": [
          {
            "text": "The service is deployed.",
            "verdict": "revise",
            "attributed_to": [],
            "claim_status": "applied",
            "source_status": "planned",
            "evidence": [{"source": "protocol.txt", "chunk": "c001", "quote": "The service is planned."}],
            "reason": "The source establishes a plan, not completed deployment."
          }
        ]
      }
    ]
  }
}
```
"""


ANONYMOUS_REMOVAL_CONTRACT_V15 = """### Anonymous relationship removal (renderer v15)

Evidence protocol v4 permits the explicit anonymous_structure_v1 removal mode.
Copy original_full_sha256 from the required original_full source-review inventory;
do not invent an identifier or compute a substitute digest. The original path
locates the proposed removal but is not the member's identity after reconciliation.
Follow the complete protocol's admissibility and preservation rules: the checker
must establish which original member was removed and that every unselected member
survives with its structured values unchanged. A disclaimer is not removal.
This operation does not establish that a proposed removal is scientifically correct.
"""


SOURCE_METADATA_HEADER_V16 = (
    "# Registered source metadata for evidence protocol v5\n\n"
    "This projection describes the selected source declarations only. It does not "
    "establish dataset facts or permit citations to omitted manifest fields. "
    "A null projection means no source-manifest evidence is available.\n\n")


SOURCE_METADATA_CONTRACT_V16 = """### Audit evidence and output shape (renderer v16)

The supplied source-manifest projection is authority only for its explicitly
listed source metadata. It is not a source of dataset facts. For an atomic
claim about that metadata, use the exact protocol-v5 provenance assertion and
the supplied manifest digest; ordinary factual claims still need document
passages. Never cite arbitrary manifest notes or the original record as an
independent source. A metadata equality check does not prove entailment.

Each finding's remove_relationship, when present, is one JSON object, never
an array. Put separate rejected relationships in separate findings. The
review_paths array contains only original inventory paths with at least one
revise judgment. Supporting or contextual values belong in evidence assertions,
not in review_paths. Do not include all descendants merely because their
containing object is proposed for removal. Every revised value must have a
valid finding link, including repeated claims in notes or caveats.

Use the supplied schema's meaning and requirements when evaluating placement.
Do not invent a narrower class definition, make an optional field required,
or reject an allowed enumeration solely because it is a general category.
Read the complete original value and its governing qualifiers before alleging
a loss of scope. A finding about one defect does not establish its other
allegations. Source quotes must occur in their named document and chunk;
use separate assertions for text that crosses a chunk boundary.
"""


CLAIM_CLARIFICATION_CONTRACT_V17 = r"""### Literal claims, scope and placement (renderer v17)

Apply this checklist to every retained or revised source-review claim. It
clarifies evidence protocol v5; it does not add evidence or change its grammar.

Copy claim text from the decoded value in the applicable source-review inventory:
original_full for the audit, final_full for the report. JSON string delimiters
are syntax, not extra quotation-mark characters. For the inventory value Alpha,
{"text": "Alpha"} copies it, while {"text": "\"Alpha\""} adds
characters and is wrong. Preserve quotation marks that really occur in the
reviewed value, escaping them once for JSON; never strip them indiscriminately.
Do not copy YAML delimiters or wrap a copied title or passage in extra quotes.
Each claim must quote a contiguous literal clause, allowing whitespace folding
but retaining case and punctuation. Together the clauses must cover the whole
value, including punctuation.

Match the subject, extent and time actually asserted. Evidence for one subset,
modality, location or release does not by itself establish a dataset-wide claim.
Preserve the supported extent and identify the unsupported extension; lack of
evidence does not establish that an operation is impossible or never occurred.
Source rank, compatible quantities and a "current" label do not establish an
observation date or order. A capture date dates the capture, not necessarily
the observation. For example, a dated lower bound and an undated release count
can be compatible without establishing that one observation preceded the other.
Do not invent a conflict or trend from those facts alone.

Assess the supplied schema's actual slot and relationship as well as the truth
of the words. General access instructions do not establish version support;
project participation does not establish a specific creator, maintainer or
reviewer role. Preserve supported facts without an unsupported placement.
Read explicit format guidance, including a version or an unknown-version marker
when the slot calls for one. Do not invent a missing version, reject a supported
tool, narrow a class to its examples, or make an optional field required.

Classify the activity described, even when the clause factually reports a source:
"The source plans a migration" is planned, not fact or applied merely because
the source made that statement. An ongoing operation remains in_progress and
a request remains instruction. Separate literal clauses with different statuses
or scopes and give each its own evidence; do not hide a current observation
inside a planned claim, or an ongoing step inside an applied claim. Preserve
the reviewed value's qualifiers and check every occurrence and allegation separately.
Use the existing revise links and terminal-stop rules. Do not rewrite a failed
review or its classifications to manufacture a passing check.
"""


DRAFT_GRAMMAR_CONTRACT_V18 = """### Registered audit drafting (renderer v18)

Evidence protocol v6 retains the protocol-v5 scientific checks. Renderer 18
alone does not authorize drafting tools, another response or a correction.
Only a native audit with separately registered audit_drafting may submit at
most two immutable draft sets through its exact registered grammar command.
The second set is allowed only after the first set's grammar check fails.
Preserve both sets and all typed Write/check results. Do not overwrite a draft.

The grammar parser checks only strict JSON shapes, declared enums and internal
declaration/link consistency. It does not read scientific inputs, run the
evidence/source checker, classify prose or select a correct status or repair.
The command may run existing read-only registration/pin checks, but only draft
bytes reach the grammar parser; registered inputs do not supply its feedback.
A grammar result is not source validation or scientific acceptance. Do not
change a scientific judgment merely to satisfy a declaration consistency rule.

Seal the first grammar-passing draft as the exact final audit bytes, then run
the existing single terminal source/evidence validator. A second grammar
failure or an uncheckable draft stage stops the attempt. No corrections are
allowed after sealing or after any source/evidence validation starts. The
terminal-stop rules above still apply to every actual source-review failure;
the separately registered pure grammar stage does not invoke that review.
This drafting permission does not apply to API responses, generation, Phase 4
or evaluation. Without the registered native drafting mode, keep the ordinary
output and terminal-check workflow. Do not reuse or repair an audit rejected
under an earlier attempt.
"""


SCHEMA_SEMANTICS_HEADER_V19 = """# Populated-record schema semantics (renderer v19)

The following structural guidance is derived from the exact schemas and the
original records' shape. It supplies class and field meanings, not evidence
about a dataset. Assess a value's relationship and scope as well as whether
its words appear in a source. A true fact can belong in a different field.
The full registered schemas remain authoritative. This supplement does not
establish source support, complete the audit, or replace independent review.
"""

SCHEMA_SEMANTICS_CONTRACT_V19 = """### Registered audit schema guidance (renderer v19)

Use the populated-record schema-semantics supplement when assessing each
original field and its containing relationships. Its class and induced-slot
definitions describe the expected meaning of structured values. They are not
dataset facts and cannot establish that an event or relationship occurred.
Keep the full source-review coverage, original evidence and terminal checks.

This renderer is selected by a separate audit-continuation registration. It
does not authorize a generation launch or change any evaluation instrument.
The supplement describes the original pair in Phase 3 only; it does not claim
to describe new fields subsequently introduced during reconciliation.
"""


def shared_evidence_contract() -> str:
    return "\n\n".join((ANONYMOUS_REMOVAL_CONTRACT_V15, SOURCE_METADATA_CONTRACT_V16,
                          CLAIM_CLARIFICATION_CONTRACT_V17))


def evidence_phase_contract(phase: str, render_version: int, *, _include_shared: bool = True) -> str:
    contract = EVIDENCE_PHASE_CONTRACTS.get("report" if phase == "report_regate" else phase, "")
    if render_version >= 12:
        contract = contract.replace("protocol v1", "protocol v7" if render_version >= 20 else
                                    "protocol v6" if render_version >= 18 else
                                    "protocol v5" if render_version >= 16 else
                                    "protocol v4" if render_version >= 15 else "protocol v3")
        if phase == "audit":
            contract = contract.replace("with findings and summary", "with findings, summary and source_review")
            contract += (" Include source_review bound to the original_full inventory, covering every "
                         "populated value with source claims. Link every revise judgment to a finding "
                         "using review_paths (JSON Pointers). Do not audit only claims you already suspect.")
            if render_version >= 14:
                contract += "\n\n" + AUDIT_RECORD_CONTRACT_V14
        elif phase == "reconcile_full":
            contract += (" Resolve each source_review revise judgment throughout the record. "
                         "Preserve each clause's document attribution and operational scope; an "
                         "instruction or capability does not establish its application to this dataset.")
        elif phase in {"report", "report_regate"}:
            contract = contract.replace("with a claims array", "with a claims array and source_review")
            contract += (" Bind source_review to the final_full inventory and review every populated "
                         "value again, including unchanged values and each member of mixed-status prose. "
                         "A retained claim requiring revision must be marked revise; it stops completion. "
                         "Never relabel a contradiction as supported to pass a check.")
        if _include_shared and render_version >= 15 and phase in {"audit", "reconcile_full", "report", "report_regate"}:
            contract += "\n\n" + ANONYMOUS_REMOVAL_CONTRACT_V15
        if _include_shared and render_version >= 16 and phase in {"audit", "reconcile_full", "report", "report_regate"}:
            contract += "\n\n" + SOURCE_METADATA_CONTRACT_V16
        if _include_shared and render_version >= 17 and phase in {"audit", "reconcile_full", "report", "report_regate"}:
            contract += "\n\n" + CLAIM_CLARIFICATION_CONTRACT_V17
        if render_version in (18, 19) and phase == "audit":
            contract += "\n\n" + DRAFT_GRAMMAR_CONTRACT_V18
        if render_version >= 20 and phase == "audit":
            contract += ("\n\nThis audit uses explicitly registered fresh-context workers and one "
                         "model-authored integration stage under evidence protocol 7. Worker proposals "
                         "are immutable, unvalidated scientific drafts. The integrator must explicitly "
                         "account for all findings and bind every changed complete review row to its "
                         "predecessor. Canonical assembly performs no scientific inference. Only the "
                         "complete aggregate receives the single terminal source/evidence check; its "
                         "failure ends the entire attempt. Each child's separate bounded grammar "
                         "allowance, global omission/cross-field duties and aggregate limits must be "
                         "registered. Independent scientific acceptance remains required.")
        if render_version >= 19 and phase == "audit":
            contract += "\n\n" + SCHEMA_SEMANTICS_CONTRACT_V19
        if render_version in (25, 27) and phase in {"report", "report_regate"}:
            from .shared_generation import role_instruction
            contract += "\n\n" + role_instruction()
            contract += ("\n\nIn the final report's ## Evidence assertions JSON block, top-level "
                         "claims must be a flat list of assertion objects (each either "
                         "{\"source\", \"chunk\", \"quote\"} or {\"artifact\", \"path\", \"op\", "
                         "\"quote\"}), never {\"text\", \"evidence\"} wrappers. In source_review, "
                         "every supported claim requires claim_status == source_status "
                         "(source_status: \"unstated\" is valid only with verdict: \"revise\"). "
                         "Any scope-limiting or negative qualification clause cited to a source "
                         "passage must use matching claim_status and source_status rather than "
                         "pairing claim_status: \"fact\" with source_status: \"capability\", "
                         "\"planned\", or \"in_progress\".")
        return contract
    return contract.replace("protocol v1", "protocol v2") if render_version >= 11 else contract


def phase_instruction(phase: str, render_version: int) -> str:
    """Keep historical phase bytes, and complete the v10 terminal contract."""
    if phase == "full_rereceipt":
        if render_version != 24:
            raise ValueError("full_rereceipt requires renderer 24")
        from data_sheets_schema.rereceipt import INSTRUCTION
        return INSTRUCTION
    instruction = PHASE_INSTRUCTIONS[phase]
    if render_version < 10:
        return instruction
    if phase == "audit":
        if render_version >= 12:
            instruction = instruction.replace("JSON object with keys `findings`",
                                              "JSON object with keys `source_review`, `findings`")
        instruction = instruction.replace(
            "a list of {severity, record, slot, issue}",
            "a list of {severity, record, slot, issue, evidence}, with a nonempty "
            "evidence array on every finding and remove_relationship for every "
            "rejected structured relationship")
        instruction = instruction.replace(
            "The core record supplied above is a projection derived from the full record, "
            "not a second source: it cannot state anything the full record does not, ",
            "A derived core is a projection of the full record, not a second source: "
            "it cannot supply independent dataset facts, ")
    elif phase == "reconcile_full":
        instruction = instruction.replace(
            "The core record supplied above is a projection of the full record and will be "
            "re-derived from what you emit: it has nothing to absorb from and "
            "nothing to reconcile against, so do not copy from it or edit toward it. ",
            "Use the original full record and audit supplied above. A core will be "
            "derived from the corrected full record; do not infer evidence from "
            "an unavailable or derived core. ")
    contract = evidence_phase_contract(phase, render_version)
    return instruction + ("\n\n" + contract if contract else "")


# What each phase produces, and where it lands. Writing as we go is what makes a
# mid-run failure cost one call instead of six.
PHASE_ARTIFACT = {
    "full": "full", "reconcile_full": "full",
    "core": "core", "reconcile_core": "core",
    "report": "report",
}

# What each phase needs carried forward from earlier ones.
PHASE_NEEDS = {
    "full": (),
    "core": ("Completed full record",),
    # The full record only (#705/#749). #566 carried the core into audit and
    # reconcile_full because a *generated* core could hold a bundle fact the
    # full lacked — 25,417 characters of it across the v4 arm. A derived core
    # (#694) is a projection of the full and can hold nothing the full does
    # not, so carrying it was ~10.6k tokens per phase the model was told to
    # ignore. The report phase still receives both, because it narrates both.
    "audit": ("Completed full record",),
    "reconcile_full": ("Completed full record", "Audit findings"),
    # A derived phase reads the full record on disk and nothing else (#694);
    # declaring the audit or the old core as inputs made a resume refuse a
    # projection for want of context it does not use (#749).
    "reconcile_core": ("Reconciled full record",),
    # The reconciled records too (#580). The report is asked what changed in
    # each record and why, and it received only the audit findings — so it had
    # to reconstruct actions it never observed. #546 found every record that
    # emitted a `distributions` block reporting a removal that did not happen;
    # a phase asked to narrate a diff it cannot see is a plausible cause, and
    # #546 fixed the checking rather than the cause.
    #
    # #580 supplied the after-states and stopped there, so the diff was still
    # unobservable — half of it was missing. Both prior readiness reviews
    # raised it again; a marker test confirmed the original full record was
    # never sent. The before-states are now supplied too (#639), so the phase
    # can read a change rather than infer one, and `report_claims` checks a
    # narrative the model was actually in a position to write.
    #
    # Costed before adopting: the two originals add ~41k tokens on AI-READI,
    # the largest project, taking its report request from ~67k to ~108k. The
    # corpus has sent 363,261 successfully, so this is inside demonstrated
    # headroom rather than inside an assumption about the limit.
    "report": ("Audit findings", "Original full record", "Original core record",
               "Reconciled full record", "Completed core record"),
}


def naming_block(project: str,
                 manifest_line: str | None = None,
                 manifest: Path | None = DEFAULT_MANIFEST, *,
                 _captured_registry=None) -> str | None:
    """The declared canonical GC label for one project, as sent to the model.

    Rendered from the manifest's `naming:` block (#668) so an edit there
    reaches the next run with no code change — and so no prompt ever hardcodes
    a project alias, which is the #647 lesson. None when the project declares
    no naming, and None when the arm declares the manifest unused, for the
    same reason as `source_ranking_block` (#603).
    """
    if manifest_line is not None and manifest_declared_unused(manifest_line):
        return None
    if manifest is None:
        return None
    from data_sheets_schema.grounding import declared_naming
    naming = (declared_naming(Path(manifest)) if _captured_registry is None
              else _captured_registry.data.get("naming"))
    declared = (naming or {}).get(project) or {}
    label = declared.get("canonical_label")
    if not label:
        return None
    # A declared programme affiliation is rendered from the manifest, never
    # named here: `gc_name` was the study's key and the sentence hardcoded
    # "the Bridge2AI", which put the study's affiliation in front of any
    # dataset whose manifest happened to carry that key (#628 review).
    programme = declared.get("programme") or declared.get("gc_name")
    context = f" ({programme})" if programme else ""
    return (
        "DECLARED NAMING — in prose you compose, call this project "
        f"\"{label}\"{context}. This governs your own wording only: quoted "
        "source text, URLs, identifiers, and proper nouns as a source states "
        "them — a consortium's name in the release's own citation, a "
        "repository's account name — keep their form exactly. The record "
        "header block copies the pipeline's project key verbatim; that is "
        "addressing, not prose. One project "
        "written many ways reads as many projects.")


def scope_block(project: str,
                manifest_line: str | None = None,
                manifest: Path | None = DEFAULT_MANIFEST, *,
                 _captured_registry=None) -> str | None:
    """The declared scope for one project, as sent to the model (#932).

    v8's R2 tells the model that a passage whose subject is another dataset
    belongs in `related_datasets` and never in the referent's own slots, and
    the uniform rules say `Dataset` admits one referent. Both refer to a
    distinction the model was never given: the manifest's `scope:` block —
    the referent, its identifier, and the datasets declared related but
    distinct — was read only by `scope.py` and `d4d download scope --check`.
    So the rule could be broken by a model that had no way to know which
    dataset in its bundle was which, and only the checker could see it.

    Rendered from the manifest, like `naming_block` (#668), so an edit there
    reaches the next run with no code change and no prompt hardcodes a
    project's identifier (#647). None when the arm declares the manifest
    unused (#603), and None when the project declares no referent — the
    block would then assert nothing.
    """
    if manifest_line is not None and manifest_declared_unused(manifest_line):
        return None
    if manifest is None:
        return None
    try:
        from data_sheets_schema.scope import scope_of
        declared = (scope_of(project, Path(manifest)) if _captured_registry is None
                    else (_captured_registry.data.get("scope") or {}).get(project)) or {}
    except Exception:                                          # noqa: BLE001
        return None
    referent = str(declared.get("referent") or "").strip()
    if not referent:
        return None
    ident = str(declared.get("referent_id") or "").strip()
    lines = ["DECLARED SCOPE — this record is about "
             + (f"{referent} ({ident})." if ident else f"{referent}.")]
    note = str(declared.get("referent_note") or "").strip()
    if note:
        lines.append(note)
    # Only mappings (#1069 review): a bare string in the manifest used to
    # raise out of here into `build_phase` and end the run. A malformed entry
    # is skipped and named in the block, so the model is told the declaration
    # is incomplete rather than silently given less than was declared.
    # One classifier with the checkers (#1157): `scope.malformed_in` says
    # which entries every reader skips (omitted and counted here) and which
    # carry an alias no reader can match (kept, the alias dropped).
    from data_sheets_schema.scope import malformed_in   # function-local, so a test can patch the scope module
    rows = malformed_in(declared)
    skipped = {r["index"] for r in rows if r["skipped"]}
    related = [e for i, e in enumerate(declared.get("related_but_distinct") or []) if i not in skipped]
    malformed = len(skipped)
    if related:
        lines.append("")
        lines.append("The declared bundle also documents datasets that are "
                     "NOT this one:")
        from data_sheets_schema.scope import aliases_of   # function-local, so a test can patch the scope module
        for entry in related:
            name = str(entry.get("name") or entry.get("id") or "").strip()
            ids = aliases_of(entry)            # one definition with the checker (#1070; #1069 review)
            head = f"- {name}" + (f" — {', '.join(ids)}" if ids else "")
            lines.append(head)
            why = str(entry.get("why") or "").strip()
            if why:
                lines.append(f"  Why distinct: {why}")
            express = str(entry.get("express_as") or "").strip()
            if express:
                lines.append(f"  Facts about it belong in `{express}`, never "
                             "in this dataset's own slots.")
            in_bundle = entry.get("in_bundle")
            if in_bundle:
                names = (list(in_bundle)
                         if isinstance(in_bundle, (list, tuple)) else [in_bundle])
                lines.append("  Its documentation is legitimately in this "
                             "bundle, under source "
                             + ", ".join(str(n) for n in names) + ".")
    if malformed:
        lines.append("")
        lines.append(f"({malformed} declared entr"
                     + ("y is" if malformed == 1 else "ies are")
                     + " malformed in the manifest and omitted here.)")
    lines.append("")
    lines.append("This is the declaration the rules refer to when they say a "
                 "passage about another dataset describes that dataset. It "
                 "names which datasets those are; it does not tell you what "
                 "any passage says.")
    return "\n".join(lines)


def source_ranking_block(project: str,
                         manifest_line: str | None = None,
                         manifest: Path | None = DEFAULT_MANIFEST, *,
                 _captured_registry=None) -> str | None:
    """The declared source ranking for one project, as sent to the model.

    Rendered from the manifest rather than restated, so a tier edited there
    reaches the next run with no code change. None when the project declares no
    sources — the rule then has nothing to say and the block would be noise.

    Also None when the *arm* declares the manifest unused (#603). `crate_only`
    and `healthsheet` state "Source manifest: not used" in their own header and
    supply a single bundle, so sending the baseline arm's ranking would tell the
    model to prefer between documents it was never given.
    """
    if manifest_line and manifest_declared_unused(manifest_line):
        return None
    if manifest is None:
        return None
    from data_sheets_schema.source_priority import ranked
    from data_sheets_schema.registry import load_registry, validate_context
    registry = load_registry(Path(manifest)) if _captured_registry is None else _captured_registry
    validate_context(registry, project)
    rows = ranked(project, registry.data)
    if not rows:
        return None
    lines = [
        "# Declared source ranking",
        "",
        "Where two sources disagree, prefer the one ranked higher — lower tier",
        "number is stronger. Each file in the bundle names its `Source ID` and",
        "`Source type` in its SOURCE METADATA block; match on those.",
        "Sources of the same tier do not settle a disagreement between them.",
        "",
    ]
    for row in rows:
        line = (f"  tier {row['priority']}  {row.get('id')}  "
                f"({row.get('source_type')})")
        # Supersession is a direct statement that one source replaces another,
        # so it settles a disagreement regardless of tier. Sending only the
        # tier left the model unable to resolve four conflicts the manifest
        # had already resolved (#600).
        if row.get("superseded_by"):
            line += f"  — SUPERSEDED BY {row['superseded_by']}"
        lines.append(line)
    lines += [
        "",
        "A source marked SUPERSEDED BY loses to the source named, whatever",
        "their tiers: that is a statement about these two sources rather than",
        "about their kinds.",
    ]
    return "\n".join(lines)


def chunk_marked_bundle(bundle: Path, manifest: Path | None = None, *,
                        source_manifest: Path | None | object = SOURCE_MANIFEST_AUTO) -> tuple[str, str]:
    """The bundle's text with a `[cNNN]` marker line opening each chunk of
    its manifest (#710), and the manifest's md5.

    Refuses a bundle whose manifest is absent or stale: markers the receipt
    validator cannot resolve back to bytes would make every receipt
    unmeasurable, and that is a fact to learn before a token is spent.
    `manifest` selects one explicitly; otherwise it is discovered beside a
    study bundle in the chunks directory, or beside any other bundle in its
    own directory (#1299).
    """
    import hashlib

    from data_sheets_schema.chunking import load_manifest, manifest_for
    raw = bundle.read_bytes()
    mpath = Path(manifest) if manifest is not None else manifest_for(bundle, source_manifest=source_manifest)
    if not mpath.exists():
        raise RuntimeError(f"no chunk manifest for {bundle} (expected {mpath}); "
                           f"run `d4d bundle chunk --bundle {bundle}`")
    m = load_manifest(mpath)
    if isinstance(m, dict) and m.get("bundle_md5") != hashlib.md5(raw).hexdigest():
        raise RuntimeError(f"chunk manifest {mpath} is not of the bytes at {bundle}; "
                           "run `d4d bundle chunk`")
    from data_sheets_schema.chunking import canonical_name, validate_manifest_mapping
    try:
        validate_manifest_mapping(m, raw, canonical_name(bundle, source_manifest=source_manifest))
    except (TypeError, ValueError) as exc:
        raise RuntimeError(f"invalid chunk manifest {mpath}: {exc}") from exc
    lines = raw.decode("utf-8", errors="ignore").split("\n")
    starts = {c["lines"][0]: c["id"] for c in m["chunks"]}
    out = []
    for i, line in enumerate(lines, 1):
        if i in starts:
            out.append(f"[{starts[i]}]")
        out.append(line)
    return "\n".join(out), m["bundle_md5"]


_RECEIPT_MARK_LINE = re.compile(r"^[ \t]*" + re.escape(RECEIPT_MARK) + r"[ \t]*$", re.M)


def split_receipt(text: str) -> tuple[str, str | None]:
    """(record text, receipt text) — the receipt part after the *last* line
    that is exactly RECEIPT_MARK, or None when there is no such line. Line-
    anchored and last, so a record value that echoes the marker (or the
    instruction quoting it) does not split the record (#740)."""
    hits = list(_RECEIPT_MARK_LINE.finditer(text))
    if not hits:
        return text, None
    m = hits[-1]
    return text[:m.start()], text[m.end():]


def _receipt_path(spec: RunSpec) -> Path:
    from data_sheets_schema.receipts import receipt_path
    return receipt_path(spec.core_path.parent, spec.project)


def _receipts_block(spec: RunSpec, record: dict[str, Any]) -> dict[str, Any]:
    """The receipts check recomputed from disk — like pair, report, grounding
    and form on a resumed batch (#599), never read back from the record."""
    from data_sheets_schema.receipts import block_for
    inputs = record.get("inputs") or {}
    chunks = inputs.get("chunks") if isinstance(inputs.get("chunks"), dict) else None
    # The manifest the run sent — recorded under `inputs.chunks.path` — is
    # the one the receipt is judged against, never a rediscovered sidecar
    # (#1367 review, must-fix 6).
    return block_for(spec.full_path, _receipt_path(spec), spec.bundle,
                     inputs.get("bundle_md5"),
                     spec.writes_receipt,
                     manifest=(provenance.recorded_input_path(chunks["path"]) if chunks and chunks.get("path")
                               else spec.chunk_manifest), allow_manifest_discovery=not (chunks and chunks.get("path")),
                     bundle_rel_path=inputs.get("bundle_path"),
                     record_bundle_sha256=inputs.get("bundle_sha256"),
                     record_chunks=inputs.get("chunks") if isinstance(inputs.get("chunks"), dict) else None,
                     snapshot_spec=spec, snapshot_record=record)


def core_inventory_block(*, _captured_names=None) -> str:
    """The core class's top-level slot names, for the report phase (#998).

    The report phase is assembled with the `Dataset` digest, and its
    instruction says `both` is only for a slot the core record carries. The
    model's only view of the core inventory was the completed core record in
    the carry, where a slot the derivation left empty is indistinguishable
    from one the core class cannot declare. The list is the inventory itself
    — names only, the same set `report_claims.declared_slots` reads from the
    same merged core schema (a test holds the two equal) — so the
    distinction is visible rather than inferred. The gate is unchanged: it
    judges presence in the two records, and the declaration decides only
    whether a finding carries the "core class declares no such slot" cause.
    Every report finding on the v8 fill was of that class — five
    `retention_not_shown` on `both` rows over full-only slots, on one
    record — so the most this can remove is those five; nothing else moves.
    """
    names = schema_digest.slot_names("CoreDataset") if _captured_names is None else _captured_names
    return ("# Core schema inventory\n\n"
            "`CoreDataset` declares exactly these top-level slots. The test is on "
            "the *root* of a dispositions row's slot path — `funders[0].grant_id` "
            "is judged by `funders` — and applies to rows reported retained, "
            "changed or added: such a row whose root is not in this list is `full`, "
            "never `both` or `core`. (A `removed` row may name any record the "
            "slot is absent from.)\n\n"
            + ", ".join(f"`{n}`" for n in names) + "\n")


def audit_counts(audit: str | None) -> dict[str, Any] | None:
    """Count structured findings without treating an invalid audit as zero."""
    if not isinstance(audit, str):
        return None
    try:
        parsed = json.loads(audit)
    except (ValueError, TypeError):
        return None
    if not isinstance(parsed, dict) or not _audit_is_well_formed(parsed):
        return None
    by_severity: dict[str, int] = {}
    for finding in parsed["findings"]:
        severity = finding["severity"]
        severity = severity.strip().lower() if isinstance(severity, str) else ""
        severity = severity or "unclassified"
        by_severity[severity] = by_severity.get(severity, 0) + 1
    return {"total": len(parsed["findings"]),
            "by_severity": dict(sorted(by_severity.items()))}


def build_phase(spec: RunSpec, phase: str, *, carry: dict[str, str],
                _source_review_estimate: bool = False,
                _audit_schema_paths: tuple[Path, Path] | None = None) -> PhaseRequest:
    """Assemble one phase's request.

    The bundle and schema digest are the cached prefix: identical across all
    six phases of a run, and by far the largest inputs.

    RunSpec boundary: guarded
    """
    _require_registered_input_spellings(spec)
    if getattr(spec, "native_shared_generation_version", 0) or spec.render_version == 26:
        raise ValueError("native shared generation uses the registered native stage controller")
    if phase not in PHASES:
        raise ValueError(f"unknown phase {phase!r}")
    if spec.render_version >= 20 and phase == "audit":
        raise ValueError(f"renderer {spec.render_version} audit requires the registered batch-context renderer")
    if _audit_schema_paths is not None and (phase != "audit" or spec.render_version != 19):
        raise ValueError("explicit audit schema paths require renderer 19 audit")
    # Keyed off which artifact the phase writes, not off the phase name.
    # `reconcile_core` rewrites the CORE record but was being shown the Dataset
    # digest, so it reintroduced full-schema slots (`splits`, `subsets`,
    # `third_party_sharing`) that CoreDataset does not accept — the first live
    # run produced a core record that failed validation for exactly that.
    cls = "CoreDataset" if PHASE_ARTIFACT.get(phase) == "core" else "Dataset"
    if spec.shared_generation_version:
        from . import shared_generation as shared
        digest = shared.digest_text(spec, cls)
        captured_registry = shared.source_registry(spec)
    else:
        digest = schema_digest.digest_text(cls, profile=spec.profile_obj)
        captured_registry = None
    receipted = spec.condition in RECEIPT_CONDITIONS
    if receipted:
        bundle_text, bundle_md5 = (shared.marked_bundle(spec) if spec.shared_generation_version else
            chunk_marked_bundle(spec.bundle, spec.chunk_manifest, source_manifest=spec.manifest))
        bundle_head = (BUNDLE_HEAD.format(bundle=spec.bundle)
                       + BUNDLE_MD5_LINE.format(md5=bundle_md5)
                       + CHUNK_MARKER_NOTE)
    else:
        bundle_text = spec.bundle.read_text(encoding="utf-8", errors="ignore")
        bundle_head = BUNDLE_HEAD.format(bundle=spec.bundle) + "\n"

    cached = [
        {"type": "text", "text": digest,
         "cache_control": {"type": "ephemeral"}},
        {"type": "text",
         "text": bundle_head + bundle_text,
         "cache_control": {"type": "ephemeral"}},
    ]
    # The ranking the rules tell the model to consult (#596). Without it the
    # instruction "prefer the source the manifest ranks higher" named a table
    # the API path never received — the agentic path can open the manifest and
    # this path cannot, so one condition would have meant two behaviours.
    #
    # Cached with the bundle because it is the same kind of thing: per-project
    # input that does not change between phases. It joins to the `Source type`
    # each file already carries in its SOURCE METADATA block.
    #
    # Ranking, naming and scope share ONE breakpoint, set on the last of them
    # actually present (#1069). The API allows four `cache_control` blocks per
    # request and the digest and bundle take two; one each for these three
    # would be five, and the request would be rejected before it was billed.
    # A breakpoint caches the whole prefix up to it, so one at the end of the
    # group caches all three together — fewer breakpoints, longer prefix,
    # identical content.
    ranking = source_ranking_block(spec.project, spec.manifest_line, manifest=spec.manifest,
                           _captured_registry=captured_registry)
    if ranking:
        cached.append({"type": "text", "text": ranking})
    # The declared naming, for the same reason and with the same manifest-not-
    # used exemption (#668): the label standard lives in the manifest, and a
    # rule the API path never received would be one condition with two
    # behaviours.
    naming = naming_block(spec.project, spec.manifest_line, manifest=spec.manifest,
                           _captured_registry=captured_registry)
    if naming:
        cached.append({"type": "text", "text": naming})
    # The declared scope, same source and same exemption (#932): the rules
    # already tell the model what to do with a passage about another dataset,
    # and until now nothing told it which datasets those are.
    scope = scope_block(spec.project, spec.manifest_line, manifest=spec.manifest,
                           _captured_registry=captured_registry)
    if scope:
        cached.append({"type": "text", "text": scope})
    # The group's single breakpoint. `cached[-1]` is the bundle when none of
    # the three is present, and it already carries one.
    cached[-1]["cache_control"] = {"type": "ephemeral"}

    # Carried artifacts go BEFORE the phase instruction, so the instruction is
    # the last thing in the message (#346). With the old order the message
    # ended with the carried full record — for AI-READI an 83KB YAML document
    # sitting 21k tokens after "Output only the YAML" — and the model continued
    # that document instead of answering: ten consecutive core-phase attempts
    # produced a mid-record fragment growing an `extension_mechanism` slot.
    parts: list[dict[str, Any]] = list(cached)
    if spec.shared_generation_version and phase in {"reconcile_full", "report"}:
        base_instruction = resolve_prompt(spec, _include_shared=False, _omit_phase_contract=phase)
    else:
        base_instruction = spec.instruction
    parts.append({"type": "text", "text": base_instruction})
    for name, text in carry.items():
        if spec.bounded_carry_version and name == "Audit findings":
            from .bc1_runtime import model_carry
            text = model_carry(spec, text)
        parts.append({"type": "text",
                      "text": CARRY_LABEL.format(name=name) + text})
        if spec.bounded_carry_version and name == "Audit findings":
            from .bc1_audit import downstream_contract
            from .bc1_codec import canonical as bc1_canonical
            parts.append({"type": "text", "text": bc1_canonical(downstream_contract()).decode("utf-8")})
    if spec.render_version >= 19 and phase == "audit":
        from data_sheets_schema import schema_semantics
        schema_paths = (_audit_schema_paths if _audit_schema_paths is not None else (
            schema_digest.resolve_schema(schema_digest.FULL_SCHEMA),
            schema_digest.resolve_schema(schema_digest.CORE_SCHEMA)))
        if not isinstance(schema_paths, tuple) or len(schema_paths) != 2:
            raise ValueError("audit schema paths must be an exact full/core pair")
        if _source_review_estimate:
            # plan() carries byte-size placeholders, never real records.
            # Bound this component by the helper's enforced output-byte
            # ceiling. Token counts remain approximate; actual admission
            # counts the real registered request, including its guidance.
            guidance = "ESTIMATE ONLY: " + "x" * schema_semantics.MAX_PAIR_RENDER_BYTES
        else:
            guidance = schema_semantics.render_pair(
                carry["Completed full record"], carry["Completed core record"],
                schema_paths=tuple(Path(p) for p in schema_paths), profile=spec.profile_obj)
        parts.append({"type": "text", "text": SCHEMA_SEMANTICS_HEADER_V19 + "\n" + guidance})
    if phase == "report":
        counts = audit_counts(carry.get("Audit findings"))
        if counts is not None:
            parts.append({"type": "text", "text": AUDIT_COUNTS_HEADER
                          + json.dumps(counts, sort_keys=True)})
        # The core inventory the instruction's `both` rule refers to (#998);
        # before the instruction so the instruction stays last (#346).
        parts.append({"type": "text", "text": core_inventory_block(
            _captured_names=shared.core_inventory(spec) if spec.shared_generation_version else None)})
    if spec.render_version >= 12 and phase in {"audit", "report"}:
        from data_sheets_schema import source_review
        artifact = "original_full" if phase == "audit" else "final_full"
        key = "Completed full record" if phase == "audit" else "Reconciled full record"
        if _source_review_estimate:
            # Dry-run carries are byte-size placeholders, not YAML or scientific evidence.
            # Budget admission always counts the actual request with its real inventory.
            inventory_text = "x" * (2 * len(carry.get(key, "")) + 1024)
        else:
            inventory_text = json.dumps(source_review.inventory(carry[key], artifact), ensure_ascii=False)
        parts.append({"type": "text", "text": source_review.INVENTORY_HEADER + inventory_text})
    if spec.receipt_completion_version and phase == "audit":
        from data_sheets_schema.receipt_completion import audit_carry, AUDIT_HEADER
        candidate_text = (AUDIT_HEADER + "ESTIMATE ONLY; actual complete candidates required before admission"
                          if _source_review_estimate else audit_carry(spec))
        parts.append({"type": "text", "text": candidate_text})
    if spec.shared_generation_version:
        from .shared_generation import schema_context, generation_context
        selected_record = (carry.get("Reconciled full record") if phase == "report"
                           else carry.get("Completed full record") if phase == "reconcile_full" else None)
        if spec.bounded_carry_version:
            from .bc1_context import downstream_schema_context
            schema_text = downstream_schema_context(spec, selected_record)
        else:
            schema_text = schema_context(spec, selected_record)
        parts.append({"type": "text", "text": schema_text})
        parts.append({"type": "text", "text": generation_context(spec)})
        routing = shared.routing_context(spec)
        if routing is not None:
            parts.append({"type": "text", "text": routing})
    instruction = phase_instruction(phase, spec.render_version)
    if receipted and phase == "full":
        instruction += PHASE_INSTRUCTIONS["full_receipt"]
    parts.append({"type": "text", "text": instruction})

    return PhaseRequest(
        phase=phase,
        system=PHASE_SYSTEM,
        cached_blocks=cached,
        messages=[{"role": "user", "content": parts}],
    )


def _carry_sizes(spec: RunSpec) -> tuple[dict[str, int], str]:
    """Byte sizes to assume for each carried artifact, and where they came from.

    A dry run cannot know how large this run's records will be. The best
    available evidence is what the same project produced before, so the most
    recent existing artifacts are measured; failing that the estimate says so
    rather than quietly costing the phases as though nothing were carried.
    """
    from data_sheets_schema.provenance import CONCAT_DIR

    wanted = {"Completed full record": f"{spec.project}_d4d.yaml",
              "Reconciled full record": f"{spec.project}_d4d.yaml",
              "Completed core record": f"{spec.project}_d4d_core.yaml",
              "Audit findings": None}
    sizes: dict[str, int] = {}
    source = None
    for name, filename in wanted.items():
        if filename is None:
            continue
        found = sorted(CONCAT_DIR.glob(f"*/*/{filename}"),
                       key=lambda p: p.stat().st_mtime, reverse=True)
        if found:
            sizes[name] = found[0].stat().st_size
            source = source or found[0].parent.name
    # Measured, not guessed. The audit *is* archived — `_snapshot` writes
    # `{project}_audit.json` under `intermediate/` — and an eighth of the core
    # record, which the first version assumed, understated it by half: the real
    # median ratio across seven AI-READI snapshots is nearer a quarter.
    audits = sorted(CONCAT_DIR.glob(f"*/*/intermediate/{spec.project}_audit.json"),
                    key=lambda p: p.stat().st_mtime, reverse=True)
    if audits:
        sizes["Audit findings"] = audits[0].stat().st_size
    elif "Completed core record" in sizes:
        sizes["Audit findings"] = sizes["Completed core record"] // 4

    if not sizes:
        return {}, ("no previous artifacts for this project; carried inputs "
                    "are costed as empty and the totals are a lower bound")
    return sizes, (f"carried artifacts sized from the most recent existing "
                   f"records for this project ({source})")


def _require_registered_input_spellings(spec: RunSpec) -> None:
    """One entry invariant, before authority checks, writes or provider access.

    Compare only literal filesystem spellings with independently retained
    construction state. Do not normalize paths or re-render cached instructions.
    Historical replay remains inspection-only; execute refuses it separately.
    """
    binding = _input_binding(spec)
    if binding is None:
        raise ValueError("registered inputs have no construction origin; "
                         "construct a new validated RunSpec or literal replay")
    if binding.historical_replay:
        if not spec._replay_only:
            raise ValueError("historical replay construction origin cannot execute; "
                             "construct a new validated RunSpec")
        return  # Historical inspection retains its literal recorded substitutions.
    if spec._replay_only:
        raise ValueError("registered input construction cannot be changed to historical replay; "
                         "construct a literal replay RunSpec")
    mirror = spec._registered_input_spellings
    if binding.spellings is not None and mirror is None:
        raise ValueError("registered inputs have no construction binding; "
                         "construct a new validated RunSpec")
    bound = binding.spellings
    if bound is None:
        if mirror is not None or provenance.registered_input_paths(vars(spec)):
            raise ValueError("registered inputs have no construction binding; "
                             "construct a new validated RunSpec")
        return
    valid_roster = (mirror is bound and type(mirror) is tuple
                    and len(mirror) == len(_REGISTERED_INPUT_FIELDS)
                    and all(type(row) is tuple and len(row) == 2
                            and type(row[0]) is str and row[0] == name
                            and (row[1] is None or type(row[1]) is str)
                            for name, row in zip(_REGISTERED_INPUT_FIELDS, mirror)))
    if not valid_roster:
        raise ValueError("registered input construction binding was replaced; "
                         "construct a new validated RunSpec")
    current = _registered_input_spellings(spec)
    changed = [name for (name, original), (_, value) in zip(bound, current) if value != original]
    if changed:
        raise ValueError("registered input spelling changed after construction: "
                         + ", ".join(changed) + "; construct a new validated RunSpec")
    for name, original_type, original in binding.selectors:
        value = getattr(spec, name)
        if type(value) is not original_type or value != original:
            raise ValueError(f"registered input binding selection changed after construction: {name}; "
                             "construct a new validated RunSpec")
    if binding.registration_inputs is not None and current != binding.registration_inputs:
        raise ValueError("registered input spellings differ from parsed registration")


def plan(spec: RunSpec) -> dict[str, Any]:
    """Render every phase without calling the API.

    Lets the whole assembly — prompt resolution, caching layout, token cost — be
    inspected and tested without a key or a charge.

    RunSpec boundary: guarded
    """
    # Public batch planning precedes even its control-lock filesystem writes.
    _require_registered_input_spellings(spec)
    settings = _model_settings(spec.condition)
    spec.bind_api_header_values(settings)
    if spec.bounded_carry_version:
        from .bc1_registration import plan as bc1_plan
        return bc1_plan(spec, settings)
    if spec.shared_generation_version:
        from .shared_generation import plan as shared_plan
        return shared_plan(spec, settings)
    sizes, basis = _carry_sizes(spec)
    phases = []
    for ph in PHASES:
        if CORE_DERIVED and ph in DERIVED_PHASES:
            # No call is made for a derived phase (#694); costing it would
            # overstate the run by the two largest phases it no longer has.
            continue
        # Every input the phase declares, at a realistic size. The old version
        # carried a nine-character placeholder for the full record after phase
        # 1 and nothing else ever, so `audit` was costed without core,
        # `reconcile_full` without core or audit, and `reconcile_core` and
        # `report` with nothing at all. The free check that exists to size a
        # run could not see the largest thing in it — and after #566 could not
        # see the change whose size was the open question (#568).
        carry = {name: "x" * sizes.get(name, 0) for name in PHASE_NEEDS[ph]}
        req = build_phase(spec, ph, carry=carry, _source_review_estimate=True)
        phases.append({"phase": ph, "approx_input_tokens": req.approx_tokens(),
                       "carried": {n: sizes.get(n, 0) for n in PHASE_NEEDS[ph]},
                       "cached_blocks": len(req.cached_blocks)})
    return {
        "project": spec.project, "arm": spec.arm, "method": spec.method,
        "label": spec.label, "condition": spec.condition,
        **({"api_playbook_version": spec.api_playbook_version} if spec.api_playbook_version else {}),
        **({"removal_repair_version": spec.removal_repair_version} if spec.removal_repair_version else {}),
        **({"receipt_completion_version": 1, "receipt_completion_registration": spec.render_spec()["receipt_completion_registration"]}
           if spec.receipt_completion_version else {}),
        "bundle": str(spec.bundle), "bundle_bytes": spec.bundle.stat().st_size,
        "model": settings,
        "runtime": RUNTIME,
        "prompt_files": [repo_relative(p) for p in spec.prompt_files],
        "schema_digest_md5": schema_digest.fingerprint(
            schema_digest.digest_text("Dataset", profile=spec.profile_obj)),
        "profile": spec.profile, "profile_basis": spec.profile_basis,
        "phases": phases,
        "approx_total_input_tokens": sum(p["approx_input_tokens"] for p in phases),
        "estimate_basis": basis + ("; source-review inventory estimated at twice full-record bytes plus 1024; "
                                    "not a bound or measured token count; actual admission must count the live payload"
                                    if spec.render_version >= 12 else "")
                                + ("; audit schema guidance uses the maximum permitted rendered byte size "
                                   "for the original pair, not observed guidance or measured tokens; "
                                   "renderer 19 is for separately registered audit continuation, "
                                   "not generation execution" if spec.render_version >= 19 else ""),
        "outputs": {"full": str(spec.full_path), "core": str(spec.core_path),
                    "report": str(spec.report_path)},
        # Not costed above: made only when a receipt entry names a slot the
        # record does not carry, and its input is the full-phase exchange
        # replayed (#952/#959).
        "conditional_calls": ((["full_readdress: one follow-up inside the full phase when a "
                                "receipt entry's slot is not a path in the record; input is "
                                "the full-phase exchange, output at most "
                                f"{READDRESS_MAX_TOKENS} tokens"]
                               if spec.condition in RECEIPT_CONDITIONS else [])
                              + (["removal_repair_full: at most one restore-only full-record request; original/current records, "
                                  "fixed audit, receipt and work order; input depends on detected deletions, output at most "
                                  f"{phase_max_tokens(spec, 'removal_repair_full', DEFAULT_MAX_TOKENS, model=settings['name'])} tokens; "
                                  "an accepted change re-derives the core and regenerates the report"]
                                 if spec.removal_repair_version else [])
                              + (["full_receipt_completion: one registered receipt-only follow-up after durable full/readdress; "
                                  "whole uncovered inventory and prior exchange, explicit registered cap, no regeneration"]
                                 if spec.receipt_completion_version else [])
                              + ["report_regate: one regeneration of the report when its "
                                 "dispositions contradict the records (#929); the report "
                                 "request plus the report and the contradictions, output at "
                                 f"most {phase_max_tokens(spec, 'report', settings['max_tokens'], model=settings['name'])} tokens"]),
    }


CBORG_BASE_URL = "https://api.cborg.lbl.gov"

# Models that reject `temperature` outright. claude-opus-5 returns
# 400 "`temperature` is deprecated for this model", so sending it fails the
# request rather than being ignored. Sampling control for these models is
# expressed as a model-name suffix (-low/-medium/-high/-xhigh/-max) rather
# than a request parameter.
NO_TEMPERATURE_MODELS = ("claude-opus-5", "claude-opus-4-6", "claude-opus-4-7",
                         "claude-opus-4-8", "claude-fable-5")

# Output ceilings differ sharply between CBORG routes for the same model:
# claude-opus-5 is 1M in / 128k out, while google/claude-opus-5-high is
# 200k / 64k. Requesting more than a route allows is a 400, and the `full`
# phase asks for exactly 64k, so the request must be clamped rather than
# assumed to fit.
MODEL_OUTPUT_LIMIT = {
    "claude-opus-5": 128000,
    "claude-opus-4-8": 128000,
    "claude-opus-4-7": 128000,
    "claude-opus-4-6": 128000,
}
DEFAULT_OUTPUT_LIMIT = 64000


def output_limit(model: str) -> int:
    """Largest max_tokens this route accepts.

    Prefixed routes (`google/…`, `amazon/…`) are the lower-limit rebroadcasts,
    so only the bare identifiers get the raised ceiling.
    """
    if "/" in model:
        return DEFAULT_OUTPUT_LIMIT
    return MODEL_OUTPUT_LIMIT.get(model, DEFAULT_OUTPUT_LIMIT)


def accepts_temperature(model: str) -> bool:
    """Whether this model will accept a `temperature` parameter."""
    base = model.split("/")[-1]
    return not any(base.startswith(m) for m in NO_TEMPERATURE_MODELS)


#: Families on which `thinking: {type: adaptive}` is accepted (4.6 and later;
#: `budget_tokens` is deprecated there and a 400 from 4.7 on). Earlier models
#: — Haiku 4.5, Sonnet 4.5 — still take `{type: enabled, budget_tokens: N}`,
#: which this runner never sends, so on them the parameter is left out and
#: the record says so (#1047 review, finding 5).
ADAPTIVE_THINKING_MODELS = ("claude-opus-5", "claude-sonnet-5", "claude-fable-5",
                            "claude-opus-4-8", "claude-opus-4-7", "claude-opus-4-6",
                            "claude-sonnet-4-6")


def accepts_adaptive_thinking(model: str) -> bool:
    """Whether this model accepts `thinking: {type: adaptive}`."""
    base = model.split("/")[-1]
    return any(base.startswith(m) for m in ADAPTIVE_THINKING_MODELS)


def _client():
    """Anthropic-shaped client, pointed at CBORG when a CBORG key is present.

    CBORG is an LBL proxy that exposes *both* an OpenAI-style
    `/v1/chat/completions` and an Anthropic-native `/v1/messages`. Verified
    2026-07-29: the native endpoint returns real `stop_reason` and `usage`
    fields, so the six-phase code runs against it unchanged. Using the OpenAI
    shape instead would have meant re-expressing the truncation guard
    (`stop_reason == "max_tokens"` becomes `finish_reason == "length"`) and
    losing the cache_control blocks the cost model depends on.

    ANTHROPIC_API_KEY still wins when set, so a direct-to-Anthropic run stays
    possible and the two are distinguishable in the provenance record.
    """
    direct = os.environ.get("ANTHROPIC_API_KEY")
    cborg = os.environ.get("CBORG_API_KEY")
    import anthropic
    # No timeout override, deliberately (#665 review). The SDK default is
    # already granular — connect 5s, read/write 600s — and its read timeout
    # demonstrably fires between chunks of a byte-silent stream. The observed
    # #664 hangs (0% CPU, 1-3 hours) survived that default, so they were NOT
    # byte-silent reads: something kept the socket warm, most plausibly the
    # proxy forwarding SSE keepalives while upstream stalled. A larger read
    # timeout cannot catch that, and a bare float here would have destroyed
    # the 5s connect timeout as a side effect. The wall-clock watchdog in
    # `_call_with_retry` is the mechanism that can catch it.
    if direct:
        return anthropic.Anthropic(api_key=direct)
    if cborg:
        return anthropic.Anthropic(api_key=cborg, base_url=CBORG_BASE_URL)
    raise RuntimeError(
        "No API key found. Set CBORG_API_KEY (LBL proxy) or ANTHROPIC_API_KEY, "
        "or use plan() / `d4d api plan` to inspect requests without calling "
        "the API. Note that a non-login shell does not read ~/.bashrc; invoke "
        "via `bash -lc` or put the key in the repo .env.")


def provider_identity() -> dict[str, Any]:
    """Which endpoint a run will actually reach — recorded in provenance."""
    if os.environ.get("ANTHROPIC_API_KEY"):
        return {"provider": "Anthropic", "base_url": "https://api.anthropic.com",
                "key_env": "ANTHROPIC_API_KEY"}
    if os.environ.get("CBORG_API_KEY"):
        return {"provider": "LBL CBORG (proxy to Anthropic)",
                "base_url": CBORG_BASE_URL, "key_env": "CBORG_API_KEY"}
    return {"provider": None, "base_url": None, "key_env": None}


FULL_SCHEMA_PATH = "src/data_sheets_schema/schema/data_sheets_schema_all.yaml"
CORE_SCHEMA_PATH = "src/data_sheets_schema/schema/data_sheets_schema_core_all.yaml"


@lru_cache(maxsize=4)
def _known_slots(schema_path: str = FULL_SCHEMA_PATH,
                 class_name: str = "Dataset") -> frozenset[str]:
    """The slots the *target class* accepts at its root.

    Not `all_slots()`. Every slot the schema file mentions is a far looser test
    than it looks: the core schema names 262 slots but `CoreDataset` accepts 79
    of them, so two thirds of that vocabulary belongs to some other class and
    would wave through root keys the target class cannot hold.
    """
    from data_sheets_schema.schema_view import shared_view
    sv = shared_view(schema_path)
    return frozenset(s.name for s in sv.class_induced_slots(class_name))


# Which vocabulary each record-producing phase is checked against. Using the
# full schema for a core response let full-only root keys pass a check that
# exists precisely to catch a core record that drifted back into full slots.
PHASE_SCHEMA = {
    "full": (FULL_SCHEMA_PATH, "Dataset"),
    "reconcile_full": (FULL_SCHEMA_PATH, "Dataset"),
    "core": (CORE_SCHEMA_PATH, "CoreDataset"),
    "reconcile_core": (CORE_SCHEMA_PATH, "CoreDataset"),
}


def _looks_like_a_record(parsed: dict, schema_path: str = FULL_SCHEMA_PATH,
                         class_name: str = "Dataset", *, _slots=None) -> bool:
    """Is this the record the phase was asked for, or something else entirely?

    Three separate things have reached this guard and been let through, each
    after a loosening that fixed a real false rejection:

    * narration — `Note: I need to emit the corrected core record.` parses as a
      perfectly good mapping. Requiring *some* known slot was not enough,
      because narration sits happily beside one (`Note: ...` plus `id: x`).
    * refusals — `title: I cannot produce the requested record` names nothing
      but real slots, so a vocabulary test alone cannot see it.
    * fragments — a stray `id: x` example, or the 8-key `_distributions` blob
      that one VOICE core run actually wrote to disk.

    So the test is structural rather than lexical: a record carries the root
    identifier, spends its keys entirely on slots the target class defines, and
    is not a two-key stub. Every one of the 46 real records on disk satisfies
    all three; the fragment satisfies none.
    """
    keys = {str(k) for k in parsed}
    if "id" not in keys:
        return False
    if keys - (_known_slots(schema_path, class_name) if _slots is None else _slots):
        return False
    return len(keys) >= MIN_RECORD_SLOTS


# Real records carry 47-84 top-level slots (full) and 42-69 (core); refusals
# and examples carry one or two. The floor sits far below every observed record
# because its job is to separate a record from a stub, not to police
# completeness — a genuinely sparse record is the validator's business.
MIN_RECORD_SLOTS = 5


#: What a finding's `record` may say. Enumerated because "the findings that
#: concern the FULL record" is only answerable if the value is one the
#: reconciliation phases can match on; a free-text record name would be a
#: finding nobody can route (#604).
AUDIT_RECORD_VALUES = frozenset({"full", "core", "both"})


def _audit_shape_problem(parsed: dict) -> str | None:
    """Does this JSON actually carry an audit, or merely the word `findings`?

    `{"findings": null}` and `{"findings": "unable to audit"}` both satisfy a
    key-presence test, and both were accepted. Either one is then handed to
    both reconciliation phases as though an audit had happened — three more
    billed calls spent correcting a record against nothing.
    """
    findings = parsed.get("findings")
    if not isinstance(findings, list):
        return "audit.findings must be a JSON array"
    # `summary` and `record` are checked because the instruction asks for them
    # and reconciliation depends on them (#604). Each reconciliation phase is
    # told to apply "the findings that concern" its record — a finding that
    # does not say which record it concerns cannot be applied by either, and
    # since #574 conditions absorption on the audit's verdict, a finding that
    # cannot be attributed is worse than one that is absent.
    if not isinstance(parsed.get("summary"), str) or not parsed["summary"].strip():
        return "audit.summary must be a non-empty JSON string"
    required = {"severity", "record", "slot", "issue"}
    for index, finding in enumerate(findings):
        if not isinstance(finding, dict) or not required <= set(finding):
            return f"audit.findings[{index}] must contain severity, record, slot and issue"
        if str(finding.get("record", "")).strip().lower() not in AUDIT_RECORD_VALUES:
            return f"audit.findings[{index}].record must name full, core or both"
    return None


def _audit_is_well_formed(parsed: dict) -> bool:
    return _audit_shape_problem(parsed) is None


def _extract_receipt(text: str) -> str:
    """The receipt document out of the tail of a full-phase response: a YAML
    mapping with a `chunks` list, fenced or bare. Anything else is unusable."""
    fences = re.findall(r"```(?:ya?ml)?\s*\n(.*?)```", text, re.S | re.I)
    unclosed = re.findall(r"```(?:ya?ml)?\s*\n(.*)\Z", text, re.S | re.I)
    # A single fence closed after both documents leaves a bare receipt that
    # ends in ``` — strip a trailing fence before the bare parse (#740).
    bare = re.sub(r"\A\s*ya?ml\s*\n", "", text, flags=re.I)
    bare = re.sub(r"\n\s*```\s*\Z", "\n", bare)
    for cand in fences + unclosed + [bare]:
        cand = cand.strip()
        try:
            parsed = yaml.safe_load(cand)
        except yaml.YAMLError:
            continue
        if (isinstance(parsed, dict) and isinstance(parsed.get("chunks"), list) and parsed["chunks"]
                and all(isinstance(c, dict) and isinstance(c.get("id"), str) for c in parsed["chunks"])):
            return cand + "\n"
    raise RuntimeError("the text after the receipt marker is not a receipt "
                       "(a YAML mapping with a non-empty `chunks` list)")


#: Output budget of the re-addressing call: a short YAML list, never a record.
READDRESS_MAX_TOKENS = 8000


def unresolved_receipt_slots(record: Any, receipt: dict[str, Any]) -> list[dict[str, Any]]:
    """Receipt entries whose `slot` is not a path in `record` (#952).

    The same test `receipts.check` applies afterwards as `slot_not_in_record`
    — a gated finding — computed here, before the receipt is accepted, so
    the model can be asked once where the value actually went.
    """
    from data_sheets_schema.receipts import resolve
    out: list[dict[str, Any]] = []
    for chunk in receipt.get("chunks") or []:
        if not isinstance(chunk, dict):
            continue
        for i, entry in enumerate(chunk.get("extracted") or []):
            if not isinstance(entry, dict):
                continue
            slot = str(entry.get("slot") or "")
            if not resolve(record, slot):
                # `entry` is the ordinal in the chunk's list: the same slot
                # is receipted more than once in a chunk in 27 of 29 existing
                # receipts, so (chunk, slot) is not an identity (#954).
                out.append({"chunk": chunk.get("id"), "entry": i, "slot": slot,
                            "snippet": entry.get("snippet")})
    return out


def build_readdress(req: PhaseRequest, response_text: str,
                    unresolved: list[dict[str, Any]]) -> PhaseRequest:
    """The follow-up turn: the full-phase exchange as it happened, then the
    unresolved entries and the re-addressing instruction. The cached prefix
    is the phase's own, so the bundle and digest are read from cache."""
    listing = yaml.safe_dump(unresolved, sort_keys=False, allow_unicode=True)
    messages = list(req.messages) + [
        {"role": "assistant", "content": response_text},
        {"role": "user", "content": [
            {"type": "text",
             "text": READDRESS_HEADER + listing},
            {"type": "text", "text": PHASE_INSTRUCTIONS["full_readdress"]}]},
    ]
    return PhaseRequest(phase="full_readdress", system=req.system,
                        cached_blocks=req.cached_blocks, messages=messages)


def build_rereceipt(req: PhaseRequest, response_text: str, inputs, *,
                    render_version: int) -> PhaseRequest:
    """Pure preparation only. `inputs.max_output_tokens` is the explicit cap.

    Supply the LAST full/full_readdress request and its complete response; the
    whole conversation and cache prefix are retained. This accepts no audit or
    report request, so it cannot reopen a terminal attempt. A later registered
    executor must bind the preceding run's artifact/usage pins to these inputs.
    """
    import copy
    from data_sheets_schema.rereceipt import HEADER, Inputs
    if render_version != 24 or not isinstance(inputs, Inputs):
        raise ValueError("re-receipt preparation requires renderer 24 and pinned Inputs")
    if req.phase not in ("full", "full_readdress"):
        raise ValueError("re-receipt preparation must precede audit/report")
    if not isinstance(response_text, str) or not response_text.strip():
        raise ValueError("re-receipt preparation requires the preceding assistant response")
    listing = yaml.safe_dump(inputs.inventory(), sort_keys=False, allow_unicode=True)
    messages = copy.deepcopy(req.messages) + [
        {"role": "assistant", "content": response_text},
        {"role": "user", "content": [
            {"type": "text", "text": HEADER + listing},
            {"type": "text", "text": phase_instruction("full_rereceipt", render_version)}]}]
    return PhaseRequest(phase="full_rereceipt", system=req.system,
                        cached_blocks=copy.deepcopy(req.cached_blocks), messages=messages)


def _extract_readdress(text: str) -> list[dict[str, Any]]:
    """The re-addressing answer: a YAML mapping with a `readdress` list,
    fenced or bare. Anything else is unusable."""
    fences = re.findall(r"```(?:ya?ml)?\s*\n(.*?)```", text, re.S | re.I)
    bare = re.sub(r"\A\s*ya?ml\s*\n", "", text, flags=re.I)
    for cand in fences + [bare]:
        try:
            parsed = yaml.safe_load(cand.strip())
        except yaml.YAMLError:
            continue
        if isinstance(parsed, dict) and isinstance(parsed.get("readdress"), list):
            return [a for a in parsed["readdress"] if isinstance(a, dict)]
    raise RuntimeError("the re-addressing response is not a YAML mapping with a `readdress` list")


def _answer_action(a: dict[str, Any]) -> tuple[str | None, str | None]:
    """(action, reason-if-rejected). Exactly one typed action per answer
    (#958): `new_slot` a non-empty string, or `drop` the boolean True — a
    truthy string is not a drop, and an answer carrying both is ambiguous."""
    new = a.get("new_slot")
    drop = a.get("drop")
    has_new = isinstance(new, str) and bool(new.strip())
    has_drop = drop is True
    if has_new and (has_drop or drop not in (None, False)):
        return None, "both new_slot and drop"
    if has_new:
        return "move", None
    if has_drop:
        return "drop", None
    if drop not in (None, False):
        return None, f"drop must be the boolean true, got {drop!r}"
    return None, "no action"


def apply_readdress(receipt: dict[str, Any], record: Any,
                    answers: list[dict[str, Any]]) -> dict[str, Any]:
    """Apply the model's answers to the receipt in place; say what happened.

    An answer names an entry by chunk id and ordinal (#954) and must carry
    exactly one typed action (#958). A move goes only to a path that
    resolves in the record — a second wrong address is left as it was and
    stays a gated finding. `drop` removes the entry: a receipt for a value
    the record does not carry attests nothing. A chunk whose every entry was
    dropped becomes `nothing_relevant` with a reason naming the drops, since
    an `extracted` chunk with no pairs is itself a gated finding. Entries the
    answers do not name, and anything that is not a dict, are untouched.
    """
    from data_sheets_schema.receipts import resolve
    moved: list[dict[str, Any]] = []
    dropped: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    emptied: list[str] = []
    chunks = {str(c.get("id")): c for c in (receipt.get("chunks") or []) if isinstance(c, dict)}
    to_drop: dict[str, set[int]] = {}
    for a in answers:
        cid, ordinal, slot = str(a.get("chunk")), a.get("entry"), str(a.get("slot") or "")
        where = {"chunk": cid, "entry": ordinal, "slot": slot}
        action, why = _answer_action(a)
        if action is None:
            rejected.append({**where, "reason": why}); continue
        chunk = chunks.get(cid)
        entries = chunk.get("extracted") if isinstance(chunk, dict) else None
        if not isinstance(ordinal, int) or isinstance(ordinal, bool) or not isinstance(entries, list) \
                or not (0 <= ordinal < len(entries)) or not isinstance(entries[ordinal], dict):
            rejected.append({**where, "reason": "no such entry"}); continue
        entry = entries[ordinal]
        if slot and str(entry.get("slot") or "") != slot:
            rejected.append({**where, "reason": f"entry {ordinal} of {cid} is {entry.get('slot')!r}, not {slot!r}"}); continue
        if resolve(record, str(entry.get("slot") or "")):
            rejected.append({**where, "reason": "already resolves"}); continue
        if action == "drop":
            to_drop.setdefault(cid, set()).add(ordinal)
            dropped.append({**where, "reason": str(a.get("reason") or "")}); continue
        new = str(a["new_slot"]).strip()
        if resolve(record, new):
            entry["slot"] = new
            moved.append({**where, "new_slot": new})
        else:
            rejected.append({**where, "new_slot": new, "reason": "new_slot does not resolve"})
    for cid, ordinals in to_drop.items():
        chunk = chunks[cid]
        chunk["extracted"] = [e for i, e in enumerate(chunk["extracted"]) if i not in ordinals]
        if not chunk["extracted"]:
            reasons = "; ".join(f"{d['slot']}: {d['reason'] or 'no reason given'}"
                                for d in dropped if d["chunk"] == cid)
            chunk.pop("extracted", None)
            chunk["status"] = "nothing_relevant"
            chunk["reason"] = ("every extracted entry was dropped at re-addressing (#952) — "
                               "the record does not carry the value: " + reasons)
            emptied.append(cid)
    return {"moved": moved, "dropped": dropped, "rejected": rejected, "emptied": emptied}


def _readdress_receipt(spec: RunSpec, req: PhaseRequest, response_text: str,
                       record_body: str, receipt_body: str, client,
                       settings: dict[str, Any], usage: list[dict[str, Any]]
                       ) -> tuple[str, dict[str, Any] | None]:
    """One bounded re-addressing pass over a full-phase receipt (#952).

    Returns the receipt text to write and a summary for the usage entry, or
    the receipt unchanged and None when every slot already resolves. Paths
    are resolved against the record as `execute` will write it — the same
    write-time normalisation chain (`normalise_record_text`), applied to the
    same text (#957) — so a path that resolves here resolves on disk. The re-addressing
    is attempted once (transient transport failures are retried inside
    `_call_with_retry` like any call); whatever goes wrong — a transport
    failure, an unusable answer, a parse error — leaves the receipt as the
    model wrote it for the gate to count, and never fails a full phase that
    has already succeeded (#955). A usage persistence failure remains fatal:
    continuing could spend more while losing the accounting (#656).
    """
    from .latch_journal import refuse_legacy_execution
    refuse_legacy_execution(spec)
    try:
        token = _REWRITE_LOG.set(None)                       # a resolution, not a write
        try:
            record = yaml.safe_load(normalise_record_text(record_body))
        finally:
            _REWRITE_LOG.reset(token)
        receipt = yaml.safe_load(receipt_body)
    except yaml.YAMLError:
        return receipt_body, None
    if not isinstance(record, dict) or not isinstance(receipt, dict):
        return receipt_body, None
    unresolved = unresolved_receipt_slots(record, receipt)
    if not unresolved:
        return receipt_body, None
    _snapshot(spec, f"{spec.project}_coverage_receipt_as_written.yaml", receipt_body)
    cap_tokens = min(READDRESS_MAX_TOKENS, output_limit(settings["name"]))
    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    t0 = time.monotonic()
    summary: dict[str, Any] = {"unresolved_before": unresolved,
                               "moved": [], "dropped": [], "rejected": [], "emptied": []}
    entry: dict[str, Any] = {"phase": "full_readdress", "attempt": 1, "started_at": started,
                             "max_tokens": cap_tokens}
    recorded = False
    try:
        rreq = build_readdress(req, response_text, unresolved)
        resp, entry["usage_id"] = _call_with_usage(spec, "full_readdress", 1, started,
                                client, model=settings["name"], thinking=settings.get("thinking"), effort=settings.get("effort"), max_tokens=cap_tokens,
                                temperature=settings["temperature"],
                                system=rreq.system, messages=rreq.messages,
                                on_incomplete=lambda info: _record_incomplete_stream(
                                    spec, "full_readdress", 1, started, info, usage, max_tokens=cap_tokens))
        entry.update({
            "input_tokens": getattr(resp.usage, "input_tokens", None),
            "output_tokens": getattr(resp.usage, "output_tokens", None),
            "thinking_tokens": reasoning.thinking_tokens(resp),
            "cache_read": getattr(resp.usage, "cache_read_input_tokens", None),
            "cache_write": getattr(resp.usage, "cache_creation_input_tokens", None),
            "stop_reason": getattr(resp, "stop_reason", None)})
        entry["seconds"] = round(time.monotonic() - t0, 3)
        _append_usage(spec, usage, entry)
        recorded = True
        text = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")
        if spec.receipt_completion_version:
            from data_sheets_schema.receipt_completion import remember_exchange
            remember_exchange(spec, rreq, text, entry["usage_id"])
        cap = reasoning.capture(resp)
        reasoning.append(_reasoning_path(spec),
                         {"phase": "full_readdress", "label": spec.label,
                          "project": spec.project, "model": settings["name"],
                          "attempt": 1, **_reasoning_usage(spec, entry), **cap.to_dict()})
        if getattr(resp, "stop_reason", None) == "max_tokens":
            # A cut-off list parses as a shorter list; `drop: tru` even
            # parses as a string. Nothing from a truncated answer is applied.
            raise RuntimeError(f"re-addressing answer truncated at {cap_tokens} tokens")
        answers = _extract_readdress(text)
        summary.update(apply_readdress(receipt, record, answers))
        summary["answers"] = len(answers)
        receipt_body = yaml.safe_dump(receipt, sort_keys=False, allow_unicode=True, width=10_000)
    except UsageLedgerError:
        raise
    except Exception as exc:                                   # noqa: BLE001
        summary["call_failed"] = f"{type(exc).__name__}: {str(exc)[:300]}"
    summary["still_unresolved"] = unresolved_receipt_slots(record, yaml.safe_load(receipt_body))
    entry["seconds"] = round(time.monotonic() - t0, 3)
    try:
        # SafeLoader can produce dates and other native values in snippets.
        # Optional diagnostics must not abort a completed paid phase (#1292).
        entry["readdress"] = json.loads(json.dumps(summary, default=str))
    except (TypeError, ValueError, RecursionError) as exc:
        entry["readdress"] = {"diagnostics_unavailable": f"{type(exc).__name__}: {exc}"}
    if recorded:
        _persist_usage(spec, entry)
    else:
        _append_usage(spec, usage, entry)
    print(f"   receipt re-addressed: {len(summary['moved'])} moved, "
          f"{len(summary['dropped'])} dropped, {len(summary['rejected'])} rejected, "
          f"{len(summary['still_unresolved'])} still unresolved"
          + (f" ({summary['call_failed']})" if "call_failed" in summary else ""))
    return receipt_body, summary


def _extract(text: str, kind: str,
             schema_path: str = FULL_SCHEMA_PATH,
             class_name: str = "Dataset", *, _slots=None) -> str:
    """Pull YAML or JSON out of a response, refusing anything that is neither.

    Falling back to the raw response when no fence was found wrote the model's
    *narration* into a record. One core file began "I need to emit the corrected
    core record. The core schema (CoreDataset) does not have..." and was saved as
    the artifact; only the downstream validator noticed, after the run had been
    billed in full.

    Markdown is returned untouched and never fence-extracted. A reconciliation
    report is prose that routinely *quotes* corrected slots in fenced blocks, so
    extracting the fence would reduce the report to the example inside it —
    which is what an earlier version of this function did.
    """
    if kind == "md":
        if not text.strip():
            raise RuntimeError(
                "response contained no report text. A phase that produces "
                "nothing must fail rather than write an empty artifact.")
        return text.strip()

    fences = re.findall(r"```(?:ya?ml|json)?\s*\n(.*?)```", text,
                        re.S | re.I)
    # An *unclosed* fence is common enough to handle: the model opens ```yaml,
    # emits the record, and never closes it. And a response sometimes begins
    # with a bare `yaml` line — a fence marker whose backticks did not survive.
    # Both produce a perfectly good record that a strict reader throws away,
    # and each rejection costs every phase already billed for that run.
    unclosed = re.findall(r"```(?:ya?ml|json)?\s*\n(.*)\Z", text, re.S | re.I)
    stripped = re.sub(r"\A\s*(?:ya?ml|json)\s*\n", "", text,
                      flags=re.I)

    audit_shape_problems = []

    def accepts(candidate: str) -> bool:
        if not candidate:
            return False
        try:
            parsed = (json.loads(candidate) if kind == "json"
                      else yaml.safe_load(candidate))
        except (yaml.YAMLError, json.JSONDecodeError):
            return False
        if not isinstance(parsed, dict):
            if kind == "json":
                audit_shape_problems.append("the top-level audit must be a JSON object")
            return False
        # Each phase has a declared shape; anything else carried forward would
        # be a record, or an audit, that never happened.
        if kind == "json":
            problem = _audit_shape_problem(parsed)
            if problem:
                audit_shape_problems.append(problem)
            return problem is None
        return _looks_like_a_record(parsed, schema_path, class_name, _slots=_slots)

    # Fences first, and *all* of them. Taking the last one on the grounds that
    # the model corrects itself as it goes is a guess about narrative order,
    # not evidence: a complete record followed by a one-line `id: x` example
    # silently became that example. Where two fences both look like the
    # requested record, the response is ambiguous and no positional rule can
    # say which was meant — so fail, rather than pick and write the wrong one.
    good = [f.strip() for f in fences if accepts(f.strip())]
    distinct = {yaml.safe_dump(yaml.safe_load(g), sort_keys=True) for g in good}
    if len(distinct) > 1:
        raise RuntimeError(
            f"response contained {len(distinct)} different fenced {kind} "
            f"objects that each look like the requested record. Refusing to "
            f"guess which was intended.")
    if good:
        return good[0]

    for candidate in ([f.strip() for f in unclosed]
                      + [stripped.strip(), text.strip()]):
        if accepts(candidate):
            return candidate

    if audit_shape_problems:
        raise RuntimeError("response contains parseable JSON but violates the audit contract: "
                           + "; ".join(dict.fromkeys(audit_shape_problems)))
    raise RuntimeError(
        f"response contained no parseable {kind} object of the expected shape. "
        f"The model appears to have written prose instead of a record; first "
        f"200 characters: {text.strip()[:200]!r}")


# Slots whose range is temporal, by the shape the validator demands. Two
# separate failures were showing up as one (#215):
#
#   issued: 2026-05-01T00:00:00Z      <- CORRECT value, rejected. Unquoted, so
#                                        PyYAML hands the validator a datetime
#                                        object where a string is required.
#   issued: '2026-05-01T00:00:00'     <- genuinely wrong: no timezone.
#   issued: '2026-06-30'              <- genuinely wrong: a date, not a datetime.
#
# So the generator was right half the time and the serialisation lost it. Both
# are fixed by emitting a quoted value shaped to the slot's range.
DATETIME_SLOTS = ("issued", "created_on", "last_updated_on")
DATE_SLOTS = ("start_date", "end_date")

_TEMPORAL_LINE = re.compile(
    r"^(?P<indent>[ \t]*-?[ \t]*)(?P<slot>"
    + "|".join(DATETIME_SLOTS + DATE_SLOTS)
    + r"):[ \t]+(?P<value>\S.*?)[ \t]*$")
# A block scalar opens with `|`/`>` (plus optional chomping/indent indicators)
# and owns every following line indented further than its key.
_BLOCK_OPEN = re.compile(r"^(?P<indent>[ \t]*)(?:-[ \t]+)?[\w.-]+:[ \t]*[|>][+-]?\d*[ \t]*$")
_DATE_ONLY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_DATETIME = re.compile(
    r"^(?P<date>\d{4}-\d{2}-\d{2})[T ](?P<time>\d{2}:\d{2}(?::\d{2})?)"
    r"(?:\.\d+)?(?P<zone>Z|[+-]\d{2}:?\d{2})?$")


@lru_cache(maxsize=1)
def _enum_aliases() -> dict[str, dict[str, str]]:
    """slot name -> {alias or casing variant -> permissible value}.

    Keyed by slot, not global. An earlier version flattened every alias of every
    enum into one table and applied it to any `key: Value` line, which rewrote
    `title: References` to `title: references` — a plain string slot corrupted on
    the write path by the pass meant to be fixing validity (#299). Only slots the
    schema gives an enum range are eligible, so `title`, `name` and `description`
    are not reachable at all.

    Read from the schema rather than listed here, because the schema is where the
    aliases are declared and a second copy would be one to keep in step.

    `linkml-validate` matches permissible values on `text` alone, so a record
    using a name the schema itself declares as an alias fails validation. The
    enum aligned with DataCite (#223) declares DataCite's own CamelCase
    spellings — `IsNewVersionOf`, `HasPart`, `References` — and those are what
    generation emits, because they are what the vocabulary is called elsewhere.
    """
    from data_sheets_schema.schema_cache import load_schema
    from data_sheets_schema.resources import resource_path
    schema = resource_path("src/data_sheets_schema/schema/data_sheets_schema_all.yaml")
    if not schema.exists():
        return {}
    doc = load_schema(schema) or {}                  # one parse per process (#1203)
    return _enum_aliases_of(doc)


def _enum_aliases_of(doc):
    enums = doc.get("enums") or {}

    def table_for(enum_name: str) -> dict[str, str]:
        out: dict[str, str] = {}
        for text, pv in (enums[enum_name].get("permissible_values") or {}).items():
            for alias in ((pv or {}).get("aliases") or []):
                out[alias] = text
                out.setdefault(alias.lower(), text)
            # Case alone is not an alias, but it is a difference with no
            # content: `References` against `references` is a validation
            # failure that says nothing about the record.
            out.setdefault(text.lower(), text)
        return out

    by_slot: dict[str, dict[str, str]] = {}
    conflicted: set[str] = set()
    for cls in (doc.get("classes") or {}).values():
        for slot, spec in (cls.get("attributes") or {}).items():
            enum_name = spec.get("range")
            if enum_name not in enums:
                continue
            table = table_for(enum_name)
            if slot in by_slot and by_slot[slot] != table:
                # The same slot name ranged on different enums in different
                # classes. Text alone cannot say which class a line sits in, so
                # rewriting either way would be a guess.
                conflicted.add(slot)
                continue
            by_slot[slot] = table
    for slot in conflicted:
        by_slot.pop(slot, None)
    return by_slot


#: Values may carry digits — `BZ2`, `Big5`, `GB2312` are all permissible values,
#: and a letters-only pattern silently skipped 41 of them.
_ENUM_LINE = re.compile(r"^(?P<head>[ \t]*-?[ \t]*(?P<slot>[a-z_]+):[ \t]+)"
                        r"(?P<value>[A-Za-z][A-Za-z0-9_./+-]*)[ \t]*$")


def normalise_enum_aliases(text: str, *, _table=None) -> str:
    """Rewrite a declared alias to the permissible value it names.

    Text-level for the same reason as `normalise_temporal`: re-dumping the YAML
    would drop the `#` provenance header the reader sees first.

    Only bare word-shaped scalars in enum-ranged slots are touched, so prose is
    left exactly as written — a value like `is a later release in the same
    series as` is a real generation failure and normalising it into silence
    would hide it.
    """
    by_slot = _enum_aliases() if _table is None else _table
    if not by_slot:
        return text

    def fix(m: "re.Match") -> str:
        table = by_slot.get(m.group("slot"))
        if not table:
            return m.group(0)
        value = m.group("value")
        canonical = table.get(value) or table.get(value.lower())
        return f"{m.group('head')}{canonical}" if canonical else m.group(0)

    return "\n".join(_ENUM_LINE.sub(fix, line) for line in text.split("\n"))


def normalise_temporal(text: str) -> str:
    """Quote and shape temporal values to the range their slot declares.

    Text-level on purpose. Parsing and re-dumping the YAML would drop the `#`
    header block every record carries — the provenance the reader sees first.
    """
    def indent_of(line: str) -> int:
        return len(line) - len(line.lstrip(" \t"))

    def fix(m: re.Match) -> str:
        raw = m.group("value").strip()
        # Leave alone anything that is not a plain scalar: nulls, aliases,
        # inline comments, flow collections, block scalars.
        if (not raw or raw in {"null", "~"} or raw[0] in "*&[{|>#"
                or " #" in raw):
            return m.group(0)
        val = raw.strip("'\"")
        want_datetime = m.group("slot") in DATETIME_SLOTS
        if _DATE_ONLY.match(val):
            out = f"{val}T00:00:00Z" if want_datetime else val
        elif (dt := _DATETIME.match(val)):
            if want_datetime:
                time = dt.group("time")
                if len(time) == 5:               # HH:MM -> HH:MM:SS
                    time += ":00"
                out = f"{dt.group('date')}T{time}{dt.group('zone') or 'Z'}"
            else:
                out = dt.group("date")           # a date slot keeps only the date
        else:
            return m.group(0)                    # unrecognised: do not guess
        return f"{m.group('indent')}{m.group('slot')}: '{out}'"

    # Line by line, skipping block scalars. A description is free prose, and
    # prose quoting a field name — "Fields present in the manifest:\nissued:
    # 2026-05-01" — matches the pattern exactly. Rewriting that edits the
    # *content* of a record rather than its serialisation, which is the one
    # thing this function must never do.
    out_lines: list[str] = []
    block_indent: int | None = None
    for line in text.splitlines(keepends=True):
        stripped = line.rstrip("\n\r")
        if block_indent is not None:
            if not stripped.strip() or indent_of(stripped) > block_indent:
                out_lines.append(line)                 # still inside the block
                continue
            block_indent = None                        # block ended
        if (opener := _BLOCK_OPEN.match(stripped)):
            block_indent = len(opener.group("indent"))
            out_lines.append(line)
            continue
        out_lines.append(_TEMPORAL_LINE.sub(fix, stripped)
                         + line[len(stripped):])
    return "".join(out_lines)


PROGRESS_SUFFIX = "_api_progress.json"
VALIDATOR_REFRESH_KEY = "validator_repair_refresh"


def _progress_path(spec: RunSpec) -> Path:
    return spec.metadata_dir / f"{spec.project}{PROGRESS_SUFFIX}"


def _reasoning_path(spec: RunSpec) -> Path:
    """Beside the provenance record, under the same metadata_dir rule.

    Reasoning is provenance about how the record came to say what it says, so
    it belongs with the provenance rather than beside the record. Keeping the
    two placement rules identical is deliberate — the earlier split, where a
    run's metadata landed in two directories, is what made the monitor report
    "no progress file" while five phases had completed.
    """
    return spec.metadata_dir / f"{spec.project}_reasoning.jsonl"


def _reasoning_usage(spec: RunSpec, row: dict[str, Any]) -> dict[str, Any]:
    return {"usage_id": row["usage_id"], "generation_id": _usage_generation(spec),
            "run_identity": _usage_identity(spec)}


def _load_progress(spec: RunSpec) -> dict[str, Any]:
    p = _progress_path(spec)
    if not p.exists():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}          # a corrupt progress file means redo, never crash


def _save_progress(spec: RunSpec, completed: list[str],
                   audit: str | None) -> None:
    _require_resolved_usage(spec)
    p = _progress_path(spec)
    p.parent.mkdir(parents=True, exist_ok=True)
    data: dict[str, Any] = {"completed": completed, "label": spec.label,
                            "input_identity": spec.input_identity()}
    generation = _usage_generation(spec)
    if generation is not None:
        data["generation_id"] = generation
        data["run_identity"] = _usage_identity(spec)
        from data_sheets_schema.snapshot_store import entries
        snapshots = entries(spec)
        if snapshots is not None:
            data["intermediates"] = snapshots
    if audit:
        data["Audit findings"] = audit
    # The bytes each completed phase was computed against (#601). Without them
    # an artifact that changes but stays record-shaped passes
    # `_looks_like_a_record`, and the audit stays marked complete with nothing
    # tying it to the pair it audited. Same reasoning as pinning a validation
    # or pair verdict to its artifacts (#426, #544).
    from data_sheets_schema.provenance import _md5
    data["artifact_md5"] = {
        artifact: _md5(path)
        for artifact, path in (("full", spec.full_path),
                               ("core", spec.core_path))
        if path.exists()}
    from data_sheets_schema.usage_ledger import validator_refresh
    refresh = validator_refresh(spec)
    if refresh is None:
        p.write_text(json.dumps(data, indent=2), encoding="utf-8")
        return
    data[VALIDATOR_REFRESH_KEY] = refresh["checkpoint"]
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=p.parent,
                                         prefix=f".{p.stem}.", suffix=".tmp", delete=False) as out:
            temporary = Path(out.name)
            json.dump(data, out, indent=2)
            out.flush()
            os.fsync(out.fileno())
        os.replace(temporary, p)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def _validator_refresh_resume(spec: RunSpec, progress: dict) -> dict | None:
    """Validate a repaired pair before ordinary artifact-drift restart logic.

    A report may legitimately be stale only while this exact pending obligation
    exists. Missing/malformed checkpoints and ambiguous paid deliveries refuse;
    they are never interpreted as a new generation or permission to bill again.
    """
    from data_sheets_schema.usage_ledger import validator_refresh
    refresh = validator_refresh(spec)
    if not isinstance(progress, dict):
        if refresh is not None:
            raise UsageLedgerError("validator repair report refresh needs mapping-shaped saved progress")
        return None
    if refresh is None:
        if VALIDATOR_REFRESH_KEY in progress:
            raise UsageLedgerError("validator repair report refresh lost its ledger evidence")
        return None
    checkpoint = refresh["checkpoint"]
    if (set(checkpoint) != {"version", "id", "artifacts", "report_before_sha256", "audit_sha256",
                           "repair", "changed", "why"}
            or type(checkpoint.get("version")) is not int or checkpoint["version"] != 1
            or not re.fullmatch(r"[a-f0-9]{32}", str(checkpoint.get("id", "")))
            or not isinstance(checkpoint.get("repair"), list)
            or any(not isinstance(row, dict) for row in checkpoint["repair"])
            or not isinstance(checkpoint.get("changed"), list)
            or any(not isinstance(name, str) for name in checkpoint["changed"])
            or not checkpoint["changed"] or checkpoint["changed"] != sorted(set(checkpoint["changed"]))
            or not set(checkpoint["changed"]).issubset({"full", "core"})
            or not isinstance(checkpoint.get("why"), str)
            or not isinstance(checkpoint.get("artifacts"), dict)
            or set(checkpoint["artifacts"]) != {"full", "core"}
            or any(not re.fullmatch(r"[a-f0-9]{64}", str(checkpoint.get(key, "")))
                   for key in ("report_before_sha256", "audit_sha256"))):
        raise UsageLedgerError("invalid validator repair report refresh checkpoint")
    if refresh["state"] == "in_flight":
        raise UsageLedgerError("validator repair report refresh was admitted without an accepted completion; "
                               "restore its delivery evidence before resuming")
    # Successful finalization removes progress. Its completed-provenance route
    # below still verifies the final files, accounting, receipt and report.
    if refresh["state"] == "accepted" and not _progress_path(spec).exists() and spec.provenance_path.is_file():
        return None
    if (progress.get(VALIDATOR_REFRESH_KEY) != checkpoint
            or progress.get("completed") != list(PHASES)
            or progress.get("generation_id") != _usage_generation(spec)
            or progress.get("run_identity") != _usage_identity(spec)
            or progress.get("label") != spec.label
            or progress.get("input_identity") != spec.input_identity()
            or not isinstance(progress.get("artifact_md5"), dict)
            or not isinstance(progress.get("Audit findings"), str)
            or hashlib.sha256(progress["Audit findings"].encode()).hexdigest() != checkpoint["audit_sha256"]):
        raise UsageLedgerError("validator repair report refresh needs its exact saved progress; restore the checkpoint")
    for name, path in (("full", spec.full_path), ("core", spec.core_path)):
        pin = checkpoint["artifacts"][name]
        if (not isinstance(pin, dict) or set(pin) != {"md5", "sha256"}
                or not path.is_file()
                or pin != {"md5": hashlib.md5(path.read_bytes()).hexdigest(),
                           "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
                or (progress.get("artifact_md5") or {}).get(name) != pin["md5"]):
            raise UsageLedgerError("validator repair report refresh repaired artifact differs: " + name)
    if refresh["state"] == "pending" and (not spec.report_path.is_file()
            or hashlib.sha256(spec.report_path.read_bytes()).hexdigest() != checkpoint["report_before_sha256"]):
        raise UsageLedgerError("validator repair report refresh previous report differs")
    return refresh


def _prepare_validator_refresh(spec: RunSpec, completed: list[str], carry: dict[str, str],
                               repair: list[dict], description: dict) -> dict:
    from data_sheets_schema.usage_ledger import prepare_validator_refresh, validator_refresh
    checkpoint = {"version": 1, "id": uuid.uuid4().hex,
        "artifacts": {name: {"md5": hashlib.md5(path.read_bytes()).hexdigest(),
                              "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
                      for name, path in (("full", spec.full_path), ("core", spec.core_path))},
        "report_before_sha256": hashlib.sha256(spec.report_path.read_bytes()).hexdigest(),
        "audit_sha256": hashlib.sha256(carry.get("Audit findings", "").encode()).hexdigest(),
        "repair": repair, "changed": description["changed"], "why": description["why"]}
    prepare_validator_refresh(spec, checkpoint)
    _save_progress(spec, completed, carry.get("Audit findings"))
    return validator_refresh(spec)


def _artifact_path(spec: RunSpec, artifact: str) -> Path:
    return {"full": spec.full_path, "core": spec.core_path,
            "report": spec.report_path}[artifact]




def keep_recorded_algorithms(new: dict, prior: dict) -> dict:
    """The new artifact entries, hashed by whichever algorithm each prior entry
    recorded, recomputed from the file rather than copied.

    An entry whose prior recorded neither known algorithm is left as computed,
    and so is one whose file is gone: this preserves what a block already
    attested, it does not invent an attestation.
    """
    from pathlib import Path as _Path

    from data_sheets_schema.provenance import _md5, _sha256
    out = {}
    # A `prior` that is not a mapping is not a record of anything, and one bad
    # record must not abort the walk that visits every unaudited file (#1190
    # round 5, S1 — the guard `_schema_pin_moved` already carries).
    prior = prior if isinstance(prior, dict) else {}
    for name, entry in (new or {}).items():
        was = prior.get(name)
        if not isinstance(entry, dict) or not isinstance(was, dict):
            out[name] = entry
            continue
        wanted = [alg for alg in ("sha256", "md5") if alg in was]
        named = str(entry.get("path") or "")
        path = _Path(named)
        # `is_file`, not `exists`: an empty path is `.` and a directory cannot
        # be hashed.
        if not wanted or not named or not path.is_file():
            out[name] = entry
            continue
        fresh = {"path": entry.get("path")}
        try:
            for alg in wanted:
                fresh[alg] = (_sha256 if alg == "sha256" else _md5)(path)
        except OSError:
            # Unreadable where it was readable when the block was written: the
            # recompute cannot re-express it, so it is left as computed rather
            # than killing the run (S1).
            out[name] = entry
            continue
        # anything else the recompute carried (a size, a note) stays, but not a
        # hash under an algorithm the prior did not record: adding md5 to a
        # sha256-only entry re-introduces the deprecated algorithm.
        for k, v in entry.items():
            if k not in ("sha256", "md5"):
                fresh.setdefault(k, v)
        out[name] = fresh
    return out


_TERM_CONFORMANCE_KEYS = frozenset(("term_conformance_version", "term_conformance_policy",
    "term_conformance_vocabulary", "term_conformance_schemas", "term_conformance_artifacts"))


def _term_schema_identity(snapshot):
    """Portable identity of every captured member, independent of snapshot.key."""
    return [{"name": name, "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}
            for name, _path, raw in snapshot.sources]


def _term_conformance_metadata(spec):
    """Read the constructor-bound secondary axis; never select ambient authority.

    RunSpec boundary: validated-caller
    RunSpec precondition: Serialization or final checking follows construction;
    the retained bytes detect mutation of the selected secondary axis.
    """
    fields = {name: getattr(spec, name) for name in _TERM_CONFORMANCE_KEYS}
    version = fields["term_conformance_version"]
    if type(version) is not int or version not in (0, 1):
        raise ValueError("term_conformance_version must be exact integer 0 or 1")
    if version == 0:
        if any(value is not None for name, value in fields.items() if name != "term_conformance_version"):
            raise ValueError("term conformance authority requires explicit version 1")
        result = {}
    else:
        result = fields
    encoded = json.dumps(result, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    if spec._term_conformance_binding is not None and encoded != spec._term_conformance_binding:
        raise ValueError("term conformance selection changed after construction")
    if version and spec._term_conformance_binding is not None and not spec._replay_only:
        if fields["term_conformance_artifacts"] != {"full": str(spec.full_path), "core": str(spec.core_path)}:
            raise ValueError("term conformance output paths changed after construction")
    return copy.deepcopy(result)


def _bind_term_conformance(spec):
    """Capture the explicitly selected term authority before model admission.

    RunSpec boundary: validated-caller
    RunSpec precondition: RunSpec.__post_init__ has selected the profile and
    captured any shared authority; no execution is admitted here. Native shared
    generation is refused with version 1 (issue 6534).
    """
    if type(spec.term_conformance_version) is not int or spec.term_conformance_version not in (0, 1):
        raise ValueError("term_conformance_version must be exact integer 0 or 1")
    if not spec.term_conformance_version:
        _term_conformance_metadata(spec)
        spec._term_conformance_binding = b"{}"
        return
    if spec.native_shared_generation_version:
        # The native preparers and the native schema gate do not carry this axis (issue 6534).
        raise ValueError("term conformance version 1 is not available with native shared generation")
    if spec.runtime != RUNTIME and not (
            spec.is_agentic and (spec.render_version >= 9 or spec.complete_recorder_line)):
        # The API runner checks the terms itself. Everything else records through the recorder
        # line, and only a line that carries the specification can run the check (#6320): the bare
        # line records a run with neither the selection nor a term result. A runtime the code does
        # not know is not agentic here, so this is stated as what is allowed, not what is refused.
        raise ValueError("term conformance version 1 on an agentic runtime requires the complete recorder line")
    policy = spec.term_conformance_policy
    if (type(policy) is not dict or set(policy) != {"path", "sha256"}
            or type(policy["path"]) is not str or not policy["path"]
            or type(policy["sha256"]) is not str
            or re.fullmatch(r"[a-f0-9]{64}", policy["sha256"]) is None):
        raise ValueError("term conformance requires an explicit retained policy path and SHA256")
    spec.term_conformance_policy = copy.deepcopy(policy)
    if spec._replay_only:
        # A saved selection is taken over literally and its files stay closed until the check
        # runs. A record is restored long after its run to re-render its instruction, when the
        # schema may have moved on and the retained authority may not be at hand.
        _term_vocabulary_bytes(spec)
        if type(spec.term_conformance_schemas) is not dict or set(spec.term_conformance_schemas) != {"full", "core"}:
            raise ValueError("term conformance requires recorded full/core schema member hashes")
    else:
        _open_term_authority(spec)
    for name in ("vocabulary", "schemas", "artifacts"):       # owned here, not by the caller
        setattr(spec, "term_conformance_" + name, copy.deepcopy(getattr(spec, "term_conformance_" + name)))
    term_conformance_paths(spec)
    if not spec._replay_only:
        from .term_conformance import preflight_policy
        preflight_policy(policy_capture=json.loads(spec._term_policy_capture), profile_name=spec.profile,
            vocabulary_raw=_term_vocabulary_bytes(spec) or None,
            schemas=tuple(zip(spec._term_conformance_snapshots, ("Dataset", "CoreDataset"))))
    spec._term_conformance_binding = json.dumps(_term_conformance_metadata(spec),
        sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def _term_vocabulary_bytes(spec):
    """The profile vocabulary bytes the selection captured, checked against their hash."""
    vocabulary = spec.term_conformance_vocabulary
    if (type(vocabulary) is not dict or set(vocabulary) != {"raw", "sha256"}
            or type(vocabulary["raw"]) is not str
            or hashlib.sha256(vocabulary["raw"].encode("utf-8")).hexdigest() != vocabulary["sha256"]):
        raise ValueError("term conformance requires exact captured profile vocabulary bytes")
    return vocabulary["raw"].encode("utf-8")


def _open_term_authority(spec):
    """Open the policy, the schema members and the profile vocabulary a selection names.

    RunSpec boundary: validated-caller
    RunSpec precondition: A live selection records what it opens; a saved one must match it.
    """
    from .term_conformance import capture_policy
    policy = spec.term_conformance_policy
    captured_policy = capture_policy(Path(policy["path"]), policy["sha256"], profile_name=spec.profile)
    selected_vocabulary = None
    if spec.shared_generation_version:
        from .shared_generation import capture
        captured = capture(spec)
        snapshots = (captured.full_schema, captured.core_schema)
        pin = captured.document()["inputs"]["profile"]["vocabulary"]
        selected_vocabulary = captured.raw(pin["path"]) if pin is not None else b""
    else:
        from .resources import resource_path
        from .schema_snapshot import capture_schema
        snapshots = tuple(capture_schema(resource_path(path), strict=True)
                          for path in (FULL_SCHEMA_PATH, CORE_SCHEMA_PATH))
        if not spec._replay_only:
            from .profiles import vocabulary_bytes
            selected_vocabulary = vocabulary_bytes(spec.profile_obj)
    if spec.term_conformance_vocabulary is None and not spec._replay_only:
        spec.term_conformance_vocabulary = {"raw": selected_vocabulary.decode("utf-8"),
            "sha256": hashlib.sha256(selected_vocabulary).hexdigest()}
    vocabulary_raw = _term_vocabulary_bytes(spec)
    if selected_vocabulary is not None and vocabulary_raw != selected_vocabulary:
        raise ValueError("term conformance vocabulary differs from selected profile authority")
    actual_schemas = {kind: _term_schema_identity(snapshot)
                      for kind, snapshot in zip(("full", "core"), snapshots)}
    if spec.term_conformance_schemas is None and not spec._replay_only:
        spec.term_conformance_schemas = actual_schemas
    if spec.term_conformance_schemas != actual_schemas:
        raise ValueError("term conformance schema member hashes differ from recorded authority")
    actual_paths = {"full": str(spec.full_path), "core": str(spec.core_path)}
    if spec.term_conformance_artifacts is None and not spec._replay_only:
        spec.term_conformance_artifacts = actual_paths
    if not spec._replay_only and spec.term_conformance_artifacts != actual_paths:
        raise ValueError("term conformance artifact paths differ from selected output paths")
    spec._term_conformance_snapshots = snapshots
    spec._term_policy_capture = json.dumps(captured_policy,
        sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def term_conformance_paths(spec):
    """Return only the final paths bound by the explicit term selection.

    RunSpec boundary: validated-caller
    RunSpec precondition: Construction or literal restoration supplies the term
    metadata; replay never infers an output directory from conventional paths.
    """
    selected = _term_conformance_metadata(spec)
    if not selected:
        raise ValueError("term conformance paths require explicit version 1")
    paths = selected["term_conformance_artifacts"]
    if (type(paths) is not dict or set(paths) != {"full", "core"}
            or any(type(value) is not str or not value or "\x00" in value for value in paths.values())):
        raise ValueError("term conformance requires explicit full/core artifact paths")
    agentic = spec._agentic_artifact_paths
    if agentic is not None and any(paths[key] != agentic.get(key) for key in ("full", "core")):
        raise ValueError("term conformance artifact paths differ from recorded agentic bindings")
    return Path(paths["full"]), Path(paths["core"])


def term_conformance_check(spec):
    """Check both final artifacts against the constructor's frozen term authority.

    RunSpec boundary: validated-caller
    RunSpec precondition: The API completion or registered recorder caller has
    validated its selected spec.
    """
    selected = _term_conformance_metadata(spec)
    if not selected:
        return None
    from .term_conformance import check_pair, policy_sha256
    if spec._term_conformance_snapshots is None:
        # A restored selection opens its authority here; missing or changed files refuse.
        _open_term_authority(spec)
    snapshots = spec._term_conformance_snapshots
    if {kind: _term_schema_identity(snapshot) for kind, snapshot in
            zip(("full", "core"), snapshots)} != selected["term_conformance_schemas"]:
        raise ValueError("term conformance schema capture changed after construction")
    policy_capture = json.loads(spec._term_policy_capture)
    if policy_sha256(policy_capture) != selected["term_conformance_policy"]["sha256"]:
        raise ValueError("term policy capture differs from selected policy identity")
    full_path, core_path = term_conformance_paths(spec)
    return check_pair(full_path.read_bytes(), core_path.read_bytes(),
        full_schema=snapshots[0], core_schema=snapshots[1], profile_name=spec.profile,
        vocabulary_raw=selected["term_conformance_vocabulary"]["raw"].encode("utf-8") or None,
        policy_capture=policy_capture)


def _term_conformance_completion(spec, problems):
    """Retain an unavailable/failed check and block success without paid repair.

    RunSpec boundary: validated-caller
    RunSpec precondition: API completion has finished shape repair and holds the
    validated selected spec; the result is attached before provenance publication.
    """
    try:
        result = term_conformance_check(spec)
    except (ValueError, OSError, TypeError) as exc:
        result = {"version": 1, "checked": False, "passed": False,
                  "status": "unverified", "reason": str(exc)}
    if result is not None and (result.get("checked") is not True or result.get("passed") is not True):
        problems.append(dict(TERM_PROBLEM))
    return result


@dataclass(frozen=True)
class ValidationInputs:
    """Existing artifacts selected for validation, independent of generation inputs."""
    full_path: Path
    core_path: Path


def validation_block(spec: RunSpec | ValidationInputs, problems: list[dict[str, str]],
                     recorded_by: str = "api_runner.execute",
                     prior: dict[str, Any] | None = None) -> dict[str, Any]:
    """The validation verdict, bound to the exact bytes it was reached on.

    A verdict alone is a cached assertion about a file: edit the record and the
    provenance still says `passed: true`. Recording each artifact's md5 makes a
    stale verdict detectable rather than merely improbable — `validation_status`
    re-hashes and reports STALE when they diverge. Hashing a 50-150 KB file is
    microseconds, so this stays cheap enough for an analysis hot path, which
    re-validating never would be.

    md5 to match `provenance._artifact()`, which already hashes run outputs that
    way; see INPUT_HASH there for why prompts use sha256 and these do not.

    RunSpec boundary: validated-caller

    RunSpec precondition: When passing a RunSpec, execute or a validated saved-record
    inspection caller has checked the selected spec before hashing outputs; independent
    ValidationInputs callers remain artifact-only inspection.
    """
    from data_sheets_schema.provenance import _md5
    artifacts = {}
    for name, path in (("full", spec.full_path), ("core", spec.core_path)):
        # An artifact that exists but cannot be read is a hash this run cannot
        # take, not a reason to abort the walk that visits every unaudited
        # record (#1190 round 6, S1). The guard belongs here, before the
        # default hash, and not only inside the re-expression below, which
        # this line would never reach.
        try:
            digest = _md5(path) if path.exists() else None
        except OSError:
            digest = None
        artifacts[name] = {"path": str(path), "md5": digest}
    # Rewriting an existing block keeps the algorithm that block recorded
    # (#1190 round 4, M1; round 5, M2). This function hashes with md5, which
    # #204 deprecated when it unified provenance hashing on sha256, so every
    # caller that overwrites a record's `validation` — the recheck, `d4d runs
    # validate --recheck`, `d4d review disposition --amend` — would otherwise
    # move a sha256-only record back to the deprecated algorithm and destroy
    # the values it had attested. 82 records pin sha256 only.
    # `isinstance`, not truthiness: a record whose `validation` key is a
    # string or a list is corrupt, and `.get` on it raises before the guard
    # inside `keep_recorded_algorithms` can run (#1190 round 6, S2).
    if isinstance(prior, dict) and prior:
        artifacts = keep_recorded_algorithms(artifacts, prior.get("artifacts") or {})
    # The schema the verdict was reached against, not only the record it was
    # reached on. "Validates" is a claim about a record *against a schema*, and
    # pinning only the artifacts let a verdict survive a schema change that
    # would have failed it — `validation_status` re-hashed the record, found it
    # unchanged, and reported VALID for a check that no longer existed (#426).
    from data_sheets_schema.provenance import CORE_SCHEMA, FULL_SCHEMA, _sha256
    # Duplicate mapping keys per artifact (#1029): recorded even when empty,
    # so a record that carries the field was measured and one that lacks it
    # predates the instrument — the canary reads the count as a floor of 0.
    from data_sheets_schema.duplicate_keys import duplicate_keys_in
    def _dupes(path):
        # Unreadable is not "no duplicates": the same guard as the hash above
        # (#1190 round 6, S1). A file this run cannot read is a measurement it
        # cannot take, and `None` says so where `[]` would assert none.
        if not path.exists():
            return []
        try:
            return duplicate_keys_in(path)
        except OSError:
            return None
    duplicate_keys = {name: _dupes(path)
                      for name, path in (("full", spec.full_path), ("core", spec.core_path))}
    block: dict[str, Any] = {"passed": not problems, "artifacts": artifacts,
                             "schema": {"full_sha256": _sha256(FULL_SCHEMA),
                                        "core_sha256": _sha256(CORE_SCHEMA)},
                             "duplicate_keys": duplicate_keys,
                             "recorded_by": recorded_by}
    if problems:
        block["problems"] = problems
    return block


#: How a failed term check is named among a record's validation problems.
TERM_PROBLEM = {"artifact": "full/core", "error": "term conformance did not pass",
                "check": "term_conformance"}


def apply_term_result(block: dict[str, Any], result: dict[str, Any], state: str) -> dict[str, Any]:
    """Put a term result on a validation verdict; the term part of a verdict is set here only.

    `block` may hold an earlier term result and its problem entry; both are replaced. A result
    that is not a pass fails the block and names itself among its problems. A pass lifts a failure
    that only the earlier term result had caused, and claims nothing about a structure that this
    block does not judge (a verdict about artifacts has `artifacts`).
    """
    listed = block.get("problems") or []
    rest = [row for row in listed if not (isinstance(row, dict) and row.get("check") == "term_conformance")]
    block["term_conformance"] = result
    if state != "pass":
        block["passed"] = False
        rest.append(dict(TERM_PROBLEM))
    elif len(rest) != len(listed) and not rest:
        if "artifacts" in block:
            block["passed"] = True
        else:
            block.pop("passed", None)
    if rest:
        block["problems"] = rest
    else:
        block.pop("problems", None)
    return block


def _unverified_terms(reason: str) -> dict[str, Any]:
    return {"version": 1, "checked": False, "passed": False, "status": "unverified", "reason": reason}


def revalidation_block(spec: RunSpec | ValidationInputs, problems: list[dict[str, str]],
                       record: dict[str, Any], *, recorded_by: str, record_path: Path,
                       identity: tuple[str, str, str]) -> dict[str, Any]:
    """A fresh validation verdict for a record that exists.

    The commands that rewrite a record's `validation` re-run the structural check only.
    A run that selected the term check (version 1) is judged on both, so a rewrite keeps the
    term result the record holds for these exact bytes, and its verdict counts. For other bytes,
    or with no usable result, the terms are checked again with the authority the saved
    specification names; where that is not at hand, or the schema it selected has changed, the
    block says the terms are unverified, which does not pass.

    `identity` is the (project, method, label) the record is filed under.

    RunSpec boundary: validated-caller

    RunSpec precondition: The caller has selected the saved record and its two artifacts.
    """
    from .term_conformance import record_covers, record_state, saved_specification, selects_check
    held = record.get("validation")
    block = validation_block(spec, problems, recorded_by=recorded_by, prior=held)
    result = held.get("term_conformance") if isinstance(held, dict) else None
    if result is None and not selects_check(record):
        return block
    state = record_state(record, block["artifacts"], record_path)
    if state not in ("pass", "fail"):
        project, method, label = identity
        try:
            restored = RunSpec.from_render_spec(saved_specification(record), project=project, method=method, label=label)
            result = term_conformance_check(restored)
        except (ValueError, OSError, TypeError, KeyError) as exc:
            if record_covers(record, block["artifacts"], record_path) is True:
                # The files are the ones it judged: what it found about them still stands.
                return apply_term_result(block, result, "unverified")
            result = _unverified_terms(str(exc))
        state = record_state({"prompts": record.get("prompts"), "validation": {"term_conformance": result}},
                             block["artifacts"], record_path)
        if state not in ("pass", "fail") and result.get("status") != "unverified":
            result = _unverified_terms("the term result is about other bytes than the record's files")
    return apply_term_result(block, result, state)

def _crash_diagnostic(text: str) -> list[str]:
    """The lines of a traceback that say what went wrong: after the last
    `Traceback` header, every unindented line (the exception) and every
    YAML position marker (`  in "<file>", line N, column M`)."""
    crash = text[text.rindex("Traceback (most recent call last)"):]
    out = []
    for line in crash.splitlines()[1:]:
        if not line.strip():
            continue
        if not line[:1].isspace() or re.match(r'\s*in ".*", (line|position) \d+', line):     # a quote in the name keeps the marker (#1672); `position` is PyYAML's reader marker (#1722)
            out.append(line.strip())
    return out or [l for l in crash.strip().splitlines() if l.strip()][-3:]


def _finding_class(lines, path: Path | None = None) -> str:
    """`structured` when the record could be read and the findings are
    about its content; `diagnostic` when it could not even be parsed. A
    round that turns a diagnostic into structured findings made progress,
    whatever the counts (#1670). Decided on the artifact, not on how the
    findings are spelled: a duplicate-key finding is ordinary text beside
    `[ERROR]` lines and says nothing about readability (#1718)."""
    if path is not None:
        try:
            yaml.safe_load(Path(path).read_text(encoding="utf-8"))
            return "structured"
        except (OSError, yaml.YAMLError, UnicodeDecodeError):
            return "diagnostic"
    return "structured" if all(str(l).startswith(("[ERROR]", "[WARN")) for l in lines) else "diagnostic"


#: A crash whose last line is an OS error never opened the data file
#: (#1589, #1620): `[Errno N]` is how every one of them reads.
_OS_ERROR_LINE = re.compile(r"^\w*Error: \[Errno \d+\]")


def _validator_did_not_run(text: str, data_path: str | Path | None = None) -> bool:
    """A traceback, a missing module or a usage error is the validator failing
    to start, not a finding about the record (#1506); handed to a repair
    round as findings it would be repaired against. Decided on whole lines
    (#1525): a finding line — `[ERROR] …` — proves the validator ran, and a
    value inside a finding (`'does not exist.' is not of type 'object'`)
    never counts as a marker.

    A crash that names the data file — a YAML the loader rejects, a value a
    plugin chokes on — is the validator failing *on the record* (#1589):
    that is a finding about the record, and what a repair round is for. A
    crash before the data file is opened, or one saying it could not be
    opened, is the validator not running."""
    lines = [l.strip() for l in text.splitlines()]
    if any(l.startswith(("Traceback (most recent call last)", "ModuleNotFoundError:", "ImportError:"))
           for l in lines):
        if data_path is not None and "Traceback" in text:
            # The *last* traceback: a chained exception's earlier frames may
            # name the record while the failure that ended the run did not
            # (#1668).
            crash = text[text.rindex("Traceback (most recent call last)"):] if "Traceback (most recent call last)" in text else text[text.rindex("Traceback"):]
            # The data file, as it was named to the validator — quoted, as a
            # YAML diagnostic (`in "<path>"`) or an exception message
            # (`'<path>'`) names it — never a bare basename, which a schema
            # file, a class or a module can share (#1620).
            spelled = {str(data_path), os.path.abspath(str(data_path))}
            named = any(f'"{s}"' in crash or f"'{s}'" in crash for s in spelled)
            last = [l for l in crash.splitlines() if l.strip()][-1].strip()
            if named and not _OS_ERROR_LINE.match(last):
                return False                 # it ran, and the record broke it
        return True                          # a crash, whatever it printed first (#1572)
    if any(l.startswith(("[ERROR]", "[WARN", "[WARNING]")) for l in lines):
        return False
    return any(l.startswith(("Usage: linkml-validate", "Usage: -c", "Error: Invalid value for"))
               for l in lines)


def _validator_lines(path: Path, schema: str,
                     cls: str) -> tuple[list[str] | None, str | None]:
    """(findings, failure): every validator finding, one per line.

    `findings` is None exactly when `failure` says why the validator itself
    could not run — the two outcomes must stay distinguishable, because a
    record that could not be checked is not a record that passed, and a
    repair attempted against a broken validator would be flying blind.
    """
    from data_sheets_schema.resources import linkml_validate, resource_path
    try:
        r = subprocess.run(
            [*linkml_validate(), "-s", str(resource_path(schema)), "-C", cls,
             str(path)],
            capture_output=True, text=True, timeout=180)
    except Exception as exc:                           # noqa: BLE001
        return None, str(exc)
    if r.returncode == 0:
        return [], None
    text = r.stdout + r.stderr
    if _validator_did_not_run(text, path):
        return None, f"linkml-validate did not run: {text.strip()[-300:]}"
    if "Traceback (most recent call last)" in text:
        # The validator ran and the record broke it (#1589): the finding is
        # the diagnostic — the exception line and any `in "<file>", line N`
        # marker — not fifty lines of frames (#1639); every `[ERROR]` line it
        # emitted before crashing is a finding too (#1669).
        emitted = [l.strip() for l in text.splitlines() if l.strip().startswith(("[ERROR]", "[WARN"))]
        lines = emitted + _crash_diagnostic(text)
    else:
        lines = [l for l in text.strip().splitlines()
                 if l.strip()]
    if not lines:
        # A nonzero exit with nothing to say — a signal, a crash before
        # output — is not a clean validation (#1524).
        return None, f"linkml-validate exited {r.returncode} with no output"
    return lines, None


def _generation_bound_inputs_observed(spec, progress: dict, generation, recorded, current: dict) -> bool:
    """Whether the ledger or the progress file binds this generation to the
    current inputs — the evidence a generic backfill cannot supersede (main's
    #1555 rule). Compared under the one compatibility rule (#1629, #1676): a
    pin that lacks a key says nothing about it, every key it carries must
    match."""
    from data_sheets_schema.usage_ledger import _identity_differs
    saved = progress.get("input_identity") if isinstance(progress, dict) else None
    bound_progress = (
        isinstance(progress, dict)
        and progress.get("generation_id") == generation
        and _usage_record_matches(spec, progress.get("run_identity"))
        and isinstance(saved, dict) and not _identity_differs(saved, current))
    return (isinstance(recorded, dict) and not _identity_differs(recorded, current)) or bound_progress


def validate_outputs(spec: RunSpec | ValidationInputs) -> list[dict[str, str]]:
    """LinkML-validate both records, returning problems rather than raising.

    Returned so the caller can record the outcome in provenance before deciding
    what to do: a record that fails validation should still be inspectable, and
    the provenance should say it failed rather than omit the question.

    RunSpec boundary: validated-caller

    RunSpec precondition: When passing a RunSpec, execute or a validated saved-record
    inspection caller has checked the selected spec before artifact validation; independent
    ValidationInputs callers remain artifact-only inspection.
    """
    problems: list[dict[str, str]] = []
    for path, schema, cls in ((spec.full_path, FULL_SCHEMA_PATH, "Dataset"),
                              (spec.core_path, CORE_SCHEMA_PATH, "CoreDataset")):
        if not path.exists():
            problems.append({"artifact": str(path), "error": "missing"})
            continue
        # A duplicated mapping key is invisible to the loader-based
        # validator — `safe_load` keeps the last value and validates that —
        # and to every reader of the parsed record (#1029). Read off the
        # text first, so a validator that could not run still leaves the
        # duplicate on record (#1032), and a failure like any other, so the
        # repair round is told what to merge.
        from data_sheets_schema.duplicate_keys import describe, duplicate_keys_in
        dups = duplicate_keys_in(path)
        if dups:
            problems.append({"artifact": str(path), "class": cls, "error": describe(dups)})
        lines, failure = _validator_lines(path, schema, cls)
        if failure is not None:
            problems.append({"artifact": str(path),
                             "error": f"validator did not run: {failure}"})
            continue
        if lines:
            problems.append({"artifact": str(path), "class": cls,
                             "error": " | ".join(lines[:4])})
    return problems


def pair_consistency(spec: RunSpec) -> dict[str, Any] | None:
    """Does the full/core pair this run produced actually agree? (#544)

    The API path has `reconcile_full` and `reconcile_core` phases and writes
    `# Phase 4 reconciliation: completed` into every core header, but nothing
    ever ran the pair checker afterwards. The agentic playbook does, at its own
    phase 4, and the difference is the whole difference: across the
    2026-08-13 v4 arm 11 of 12 pairs failed, against 0 of 15 in the
    2026-08-11 agentic arm.

    Every individual record validated in both arms, which is why neither
    `linkml-validate` nor `runs check --strict` noticed — both read one file at
    a time, and this is a property of two files together.

    Reported, never fatal. A divergent pair is still usable evidence and the
    records are individually valid; the defect being fixed here is that it was
    invisible, not that it is fatal. Returns None when the checker cannot run,
    so "not established" stays distinct from "consistent".

    RunSpec boundary: validated-caller

    RunSpec precondition: When passing a RunSpec, execute or a validated saved-record
    inspection caller has checked the selected spec before reading the full/core pair;
    independent ValidationInputs callers remain artifact-only inspection.
    """
    try:
        from data_sheets_schema.d4d_pair_consistency import (load_pair_schema,
                                                             validate_pair_data)
        import yaml as _yaml
        missing = [str(f) for f in (spec.full_path, spec.core_path)
                   if not f.exists()]
        if missing:
            # Not None. None means the block was never written; this run wrote
            # one and the file it needed was absent, which `validate_outputs`
            # will also have flagged. Two different states, two answers.
            return {"ran": False, "reason": f"missing: {', '.join(missing)}"}
        pair = load_pair_schema(FULL_SCHEMA_PATH, CORE_SCHEMA_PATH)
        full = _yaml.safe_load(spec.full_path.read_text(encoding="utf-8")) or {}
        core = _yaml.safe_load(spec.core_path.read_text(encoding="utf-8")) or {}
        # `schema_moved` is what #520 is for: a slot added to core after a pair
        # was written is absent from that pair because it could not have been
        # present, which is a fact about the schema's history rather than a
        # defect in the record. Presence then warns; content disagreement stays
        # an error, because two records asserting different values were wrong
        # when written.
        #
        # For a fresh run this is always False — the run just consumed the
        # current schema. Computed rather than hardcoded so the answer stays
        # right if this is ever called on an older pair, which is exactly how
        # the backfill got it wrong (#550).
        from data_sheets_schema.d4d_pair_consistency import (
            pair_predates_current_schema)
        moved = pair_predates_current_schema(spec.core_path)
        # This run's own digest, so a presence mismatch is excused only for
        # slots the ledger shows did not exist then (#580).
        from data_sheets_schema import schema_digest as _sd
        _sd.record_inventory(profile=spec.profile_obj)
        run_digest = _sd.fingerprint(_sd.digest_text("Dataset", profile=spec.profile_obj))
        report = validate_pair_data(full, core, pair, schema_moved=moved,
                                    run_digest=run_digest)
    except Exception as exc:                                       # noqa: BLE001
        # A checker that cannot run must say so rather than report agreement.
        return {"ran": False, "reason": str(exc)[:200]}
    from data_sheets_schema.provenance import _md5
    return {
        "ran": True,
        "consistent": report.passed,
        # Pinned for the same reason `validation_block` pins its artifacts
        # (#426, #433): a verdict about two files is a cached assertion, and
        # editing either one leaves it saying `consistent: true` about bytes
        # that no longer exist. Both files, because either can break the pair.
        # Paths as well as hashes, and for the same reason `validation_block`
        # records them: the two records do not live in one directory — the full
        # record is under `{method}/{label}/` and the core one under
        # `{method}_core/{label}/`, beside this provenance file. A re-check
        # that reconstructs either path from the record's own location looks
        # for a file that was never there and calls every pair stale.
        "artifacts": {
            "full": {"path": str(spec.full_path), "md5": _md5(spec.full_path)},
            "core": {"path": str(spec.core_path), "md5": _md5(spec.core_path)},
        },
        "errors": len(report.errors),
        "warnings": len(report.warnings),
        "identity_slots": len(report.identity_slots),
        # Recorded, because it changes what the verdict means: with it true,
        # a presence divergence is a warning and the pair can pass.
        "schema_moved": moved,
        # Bounded, and says so. A list silently cut at 20 reads as a complete
        # one; `errors` above is the true count either way.
        "findings": [{"code": i.code, "path": i.path, "message": i.message[:200]}
                     for i in report.errors[:20]],
        "findings_truncated": max(0, len(report.errors) - 20) or None,
    }


#: Context windows a model name states outright. The route is the only place
#: this appears — CBORG returns no limit in its responses — so a name that does
#: not carry one leaves the limit genuinely unknown (#568).
CONTEXT_FROM_NAME = ((r"\[1m\]|-1m\b|:1m\b", 1_000_000),)


def context_facts(model_name: str,
                  usage: list[dict[str, Any]]) -> dict[str, Any]:
    """What the run can honestly say about its context window (#568).

    Two different claims, kept apart:

    `peak_request_tokens` is **observed** — the largest request this run
    actually sent, summing input, cache reads and cache writes, because cached
    tokens occupy the window just as fresh ones do. It is what answers "did it
    fit", and it is available whatever the model says about itself.

    `limit_tokens` is the ceiling, and is usually **not knowable here**. The
    v4 arm named `claude-opus-5` and sent a 249,015-token request that
    succeeded, so the name understated the truth by at least a quarter. A guess
    would be worse than the gap: it would make headroom computable and wrong.
    Recorded only when the route states it, and named as a gap otherwise —
    the same rule `reasoning_effort` follows (#397, #470).
    """
    peak, phase = 0, None
    for u in usage:
        total = (int(u.get("input_tokens") or 0) + int(u.get("cache_read") or 0)
                 + int(u.get("cache_write") or 0))
        if total > peak:
            peak, phase = total, u.get("phase")
    out: dict[str, Any] = {"peak_request_tokens": peak or None,
                           "peak_phase": phase,
                           "peak_basis": "observed: input + cache_read + "
                                         "cache_write of the largest request"}
    for pattern, limit in CONTEXT_FROM_NAME:
        if re.search(pattern, model_name or "", re.I):
            out["limit_tokens"] = limit
            out["limit_basis"] = f"the model route names it ({model_name})"
            break
    else:
        out["limit_tokens"] = None
        out["limit_basis"] = ("not stated by the route and not returned by the "
                              "provider; headroom cannot be computed from this "
                              "record")
    return out


def report_claims_block(spec: RunSpec, *, record: dict | None = None) -> dict[str, Any] | None:
    """Check the reconciliation report against the record and the schema (#546).

    The report is what a reviewer reads instead of diffing YAML, and nothing
    checked it against anything. In the v4 arm every record that emitted a
    `distributions` block — 9 of 12 — reported removing it, from the premise
    that `distributions` is not a declared slot. It is, with range
    `CoreDistribution`, and the blocks are still there.

    Reported, never fatal, like the pair check: a wrong report does not make a
    record wrong, and the whole corpus predates this.

    RunSpec boundary: validated-caller

    RunSpec precondition: The execute/report-check caller has validated the selected RunSpec
    before collecting report-claim evidence from its artifacts; this evidence helper does
    not authorize a request.
    """
    try:
        import yaml as _yaml

        from data_sheets_schema.report_claims import (check_report, declared_ranges,
                                                      declared_slots,
                                                      phase1_snapshot_with_pin_for)
        if not spec.report_path.exists():
            return {"checked": False, "reason": "no reconciliation report"}
        full = _yaml.safe_load(spec.full_path.read_text(encoding="utf-8")) \
            if spec.full_path.exists() else {}
        core = _yaml.safe_load(spec.core_path.read_text(encoding="utf-8")) \
            if spec.core_path.exists() else {}
        # This runner always asks the report phase for the table (#929),
        # and records the expectation on the record it writes (#961).
        snapshot, snapshot_pin = phase1_snapshot_with_pin_for(spec.core_path, spec=spec, record=record)
        if snapshot_pin and snapshot_pin.get("state") == "unusable":
            return {"checked": False, "reason": snapshot_pin["reason"],
                    "artifacts": {"phase1_snapshot": snapshot_pin}}
        out = check_report(spec.report_path, full or {}, core or {},
                           declared_slots(),
                           snapshot=snapshot,
                           dispositions_expected=True,
                           # Both maps from the one core schema, so a nested
                           # `both` row names the step the core cannot carry
                           # rather than only its root (#994).
                           ranges=declared_ranges())
    except Exception as exc:                                       # noqa: BLE001
        return {"checked": False, "reason": str(exc)[:200]}
    from data_sheets_schema.provenance import (CORE_SCHEMA, FULL_SCHEMA, _md5,
                                                _sha256)
    # The records and the schema, not only the report (#580). A claim is
    # checked *against* a record and a slot inventory, so a verdict pinned to
    # the report alone survives an edit to either — the same reason
    # `validation_block` pins its schema (#426) and the pair verdict pins both
    # records (#544).
    out["artifacts"] = {
        "report": {"path": str(spec.report_path),
                   "md5": _md5(spec.report_path)},
        "full": {"path": str(spec.full_path), "md5": _md5(spec.full_path)},
        "core": {"path": str(spec.core_path), "md5": _md5(spec.core_path)},
        "phase1_snapshot": snapshot_pin,
    }
    out["schema"] = {"full_sha256": _sha256(FULL_SCHEMA),
                     "core_sha256": _sha256(CORE_SCHEMA)}
    return out


def report_audit_totals_block(spec: RunSpec, carry: dict[str, str] | None = None,
                             *, record: dict[str, Any] | None = None) -> dict[str, Any]:
    """Check written report's stated finding totals against structured audit (#4766).

    RunSpec boundary: validated-caller

    RunSpec precondition: The execute/report-check caller has validated the selected RunSpec
    before reading its audit/report evidence; this check does not authorize provider
    delivery.
    """
    from data_sheets_schema.report_audit_totals import check_report_audit_totals
    audit_source = carry.get("Audit findings") if carry else None
    if audit_source is None:
        from data_sheets_schema import snapshot_store
        try:
            indexed, snapshot = snapshot_store.read_latest(
                spec.metadata_dir, spec.project, f"{spec.project}_audit.json", spec=spec,
                record=record if record and ("run" in record or "intermediates" in record) else None)
        except UsageLedgerError as exc:
            # An ambiguous or unavailable snapshot is not a fresh measurement.
            # Resume can retain its checked prior without guessing ownership.
            out = check_report_audit_totals(spec.report_path, None)
            out["reason"] = f"audit snapshot unavailable: {exc}"
            return out
        if snapshot is not None:
            audit_source = snapshot[1].decode("utf-8")
        elif not indexed:
            # Legacy single-snapshot helpers have no byte attestation. With
            # multiple snapshots, preserve a checked prior on resume rather than
            # guessing which audit produced the report from filename order.
            intermediate = _intermediate_dir(spec)
            pattern = re.compile(re.escape(spec.project) + r"_audit(?:_[0-9]+)?\.json")
            candidates = [p for p in intermediate.glob(f"{spec.project}_audit*.json")
                          if pattern.fullmatch(p.name)]
            if len(candidates) == 1:
                audit_source = candidates[0]
    return check_report_audit_totals(spec.report_path, audit_source)


def _current_report_audit_totals(spec: RunSpec, existing: dict[str, Any]) -> dict[str, Any]:
    """Re-read available report/audit bytes without erasing an earlier measurement.

    The instrument version identifies the reader, not the input bytes. A current
    version alone cannot establish that a saved reading still describes the report.
    """
    from data_sheets_schema.report_audit_totals import INSTRUMENT_VERSION
    prior = existing.get("report_audit_totals")
    if (isinstance(prior, dict) and type(prior.get("instrument_version")) is int
            and prior["instrument_version"] > INSTRUMENT_VERSION):
        return prior
    fresh = report_audit_totals_block(spec, record=existing)
    if isinstance(prior, dict) and prior.get("checked") is True and not fresh.get("checked"):
        return prior
    return fresh


def source_metadata_authority(spec: RunSpec) -> dict[str, Any]:
    """Only the selected v5 instrument receives actual manifest-byte authority.

    RunSpec boundary: validated-caller

    RunSpec precondition: The guarded rendering/execution caller has validated the current
    RunSpec before selected source-metadata authority is read; this helper is subordinate to
    that input boundary.
    """
    if spec.render_version < 16:
        return {}
    if getattr(spec, "shared_generation_version", 0):
        from .shared_generation import source_raw
        raw = source_raw(spec)
        return {"source_manifest_raw": raw, "project": spec.project if raw is not None else None}
    return {"source_manifest_raw": spec.manifest.read_bytes() if spec.manifest_used else None,
            "project": spec.project if spec.manifest_used else None}


def source_metadata_block(spec: RunSpec) -> str:
    """Expose a bounded metadata projection, never arbitrary manifest content.

    RunSpec boundary: validated-caller

    RunSpec precondition: resolve_prompt or the guarded execution path has validated this
    RunSpec before source-metadata evidence is assembled; the returned block is not a launch
    gate.
    """
    from data_sheets_schema.source_metadata import projection
    authority = source_metadata_authority(spec)
    raw = authority.get("source_manifest_raw")
    projected = projection(raw, authority["project"]) if raw is not None else None
    return SOURCE_METADATA_HEADER_V16 + json.dumps(projected, ensure_ascii=False, sort_keys=True)


def evidence_checks_block(spec: RunSpec, carry: dict[str, str], *, report: bool = False,
                          reconciled: bool = False) -> dict[str, Any]:
    """Check the explicit v9 protocol against this invocation's own carry.

    RunSpec boundary: validated-caller

    RunSpec precondition: The guarded execution/report-check caller has validated this
    RunSpec before gathering evidence checks over its selected inputs and outputs.
    """
    from data_sheets_schema import evidence_assertions as evidence
    protocol = evidence.protocol_for_renderer(spec.render_version)
    try:
        metadata_authority = source_metadata_authority(spec)
        if getattr(spec, "shared_generation_version", 0):
            from .shared_generation import source_chunks as captured_chunks
            chunks, pins = captured_chunks(spec)
        else:
            chunks, pins = evidence.source_chunks(spec.bundle, spec.chunk_manifest)
        if metadata_authority.get("source_manifest_raw") is not None:
            pins["source_manifest"] = hashlib.sha256(metadata_authority["source_manifest_raw"]).hexdigest()
        audit = evidence.load_json(carry["Audit findings"])
        originals = {"original_full": carry["Original full record"]}
        if "Original core record" in carry:
            originals["original_core"] = carry["Original core record"]
        artifacts = dict(originals)
        if reconciled or report:
            artifacts["final_full"] = spec.full_path.read_bytes().decode("utf-8")
        if report:
            artifacts["final_core"] = spec.core_path.read_bytes().decode("utf-8")
        # An audit must refer only to its original inputs, never to a later
        # repair that happens to make an earlier allegation true.
        out = evidence.check_audit(audit, artifacts=originals, chunks=chunks,
                                   protocol_version=protocol, **metadata_authority)
        if reconciled or report:
            out["findings"] += evidence.check_relationship_removals(
                audit, evidence.load_record(originals["original_full"]), evidence.load_record(artifacts["final_full"]),
                protocol_version=protocol, original_raw=originals["original_full"])
        if report:
            text = spec.report_path.read_bytes().decode("utf-8")
            report_check = evidence.check_report(text, artifacts=artifacts, chunks=chunks,
                                                protocol_version=protocol, **metadata_authority)
            out["assertions_checked"] += report_check["assertions_checked"]
            out["findings"] += report_check["findings"]
            if "source_review_final" in report_check:
                out["source_review_final"] = report_check["source_review_final"]
            pins["report"] = hashlib.sha256(text.encode()).hexdigest()
        pins["audit"] = hashlib.sha256(carry["Audit findings"].encode()).hexdigest()
        pins.update({name: hashlib.sha256(raw.encode()).hexdigest() for name, raw in artifacts.items()})
        out["artifact_sha256"] = pins
        out["scope"] = "Declared evidence only; semantic support and omitted claims require independent review."
        return out
    except (OSError, ValueError, KeyError, TypeError, yaml.YAMLError) as exc:
        return {"instrument": evidence.instrument(protocol), "checked": False, "assertions_checked": 0,
                "findings": [{"kind": "evidence_inputs_unusable", "detail": str(exc)}]}


def _assert_evidence_clean(out: dict | None, stage: str, *, spec: RunSpec | None = None) -> None:
    if out is not None and (not out["checked"] or out["findings"]):
        if spec is not None:
            from data_sheets_schema.usage_ledger import record_evidence_refusal
            record_evidence_refusal(spec, stage, out)
        raise RuntimeError(f"{stage} evidence assertions failed: "
                           + json.dumps(out["findings"], ensure_ascii=False))


def require_evidence_checks(spec: RunSpec, carry: dict[str, str], *, stage: str,
                            preserve: bool = True, fail: bool = True) -> dict | None:
    """Preserve a failed reading before stopping further phases or spending.

    RunSpec boundary: validated-caller

    RunSpec precondition: execute has validated the current RunSpec before delegating
    selected evidence-gate checks; this helper does not independently authorize input
    selection or spending.
    """
    if spec.render_version < 9:
        return
    out = evidence_checks_block(spec, carry, reconciled=stage == "reconcile",
                                report=stage == "report")
    if preserve:
        if not out["checked"] or out["findings"]:
            from data_sheets_schema.usage_ledger import record_evidence_refusal
            record_evidence_refusal(spec, stage, out)
        _snapshot(spec, f"{spec.project}_{stage}_evidence.json", json.dumps(out, indent=2))
    if fail:
        _assert_evidence_clean(out, stage, spec=spec if preserve else None)
    return out


def require_source_reviews(spec: RunSpec, carry: dict[str, str], *, evidence=None) -> None:
    """Admit a report before any repair/rewrite can replace its source judgment.

    RunSpec boundary: validated-caller

    RunSpec precondition: execute has validated the current RunSpec before delegating
    selected source-review checks; callers must retain its existing output/admission gates.
    """
    if spec.render_version < 12:
        return
    out = evidence if evidence is not None else evidence_checks_block(spec, carry, report=True)
    reviews = [out.get(key) for key in ("source_review_original", "source_review_final")]
    if (not out.get("checked")
            or any(not isinstance(review, dict) or review.get("findings") for review in reviews)):
        require_evidence_checks(spec, carry, stage="report")


def _reject_source_response(spec: RunSpec, phase: str, text: str, usage: dict, out: dict) -> None:
    """Latch rejection before fallible preservation, reasoning or progress writes."""
    from data_sheets_schema.usage_ledger import record_evidence_refusal
    out = {**out, "phase": phase, "usage_id": usage["usage_id"],
           "response_sha256": hashlib.sha256(text.encode()).hexdigest()}
    # Latch first so even a subsequent snapshot failure cannot authorize a retry.
    stage = "audit" if phase == "audit" else "report"
    record_evidence_refusal(spec, stage, out)
    _snapshot(spec, f"{spec.project}_{phase}_rejected_response_{usage['usage_id']}.txt",
              text, usage_id=usage["usage_id"])
    _assert_evidence_clean(out, stage)


def _refuse_unusable_source_review(spec: RunSpec, phase: str, problem: str,
                                   text: str, usage: dict) -> None:
    """A delivered but unusable v3 review is terminal, including on resume."""
    if spec.render_version < 12 or phase not in {"audit", "report", "report_regate", "report_after_repair"}:
        return
    from data_sheets_schema.evidence_assertions import instrument, protocol_for_renderer
    out = {"instrument": instrument(protocol_for_renderer(spec.render_version)), "checked": False, "assertions_checked": 0,
           "findings": [{"kind": "source_review_unusable", "detail": problem}]}
    _reject_source_response(spec, phase, text, usage, out)


def _admit_source_response(spec: RunSpec, phase: str, text: str, stop_reason,
                           usage: dict, needed: dict[str, str]) -> None:
    """Check the delivered review against its actual payload before ancillary IO."""
    if spec.render_version < 12 or phase not in {"audit", "report", "report_regate", "report_after_repair"}:
        return
    from data_sheets_schema import evidence_assertions as evidence
    protocol = evidence.protocol_for_renderer(spec.render_version)
    try:
        metadata_authority = source_metadata_authority(spec)
        if stop_reason == "max_tokens":
            raise ValueError("source-review output truncated at max_tokens")
        body = _extract(text, "json" if phase == "audit" else "md")
        if spec.shared_generation_version:
            from .shared_generation import source_chunks as captured_chunks
            chunks, pins = captured_chunks(spec)
        else:
            chunks, pins = evidence.source_chunks(spec.bundle, spec.chunk_manifest)
        if metadata_authority.get("source_manifest_raw") is not None:
            pins["source_manifest"] = hashlib.sha256(metadata_authority["source_manifest_raw"]).hexdigest()
        if phase == "audit":
            out = evidence.check_audit(evidence.load_json(body),
                artifacts={"original_full": needed["Completed full record"]},
                chunks=chunks, protocol_version=protocol, **metadata_authority)
        else:
            artifacts = {"original_full": needed["Original full record"],
                         "original_core": needed["Original core record"],
                         "final_full": needed["Reconciled full record"],
                         "final_core": needed["Completed core record"]}
            review = evidence.check_report(body, artifacts=artifacts, chunks=chunks,
                                            protocol_version=protocol, **metadata_authority)["source_review_final"]
            # Ordinary report assertions can still use the single re-check;
            # the source judgment must already pass before any local writes.
            out = {"instrument": evidence.instrument(protocol), "checked": True,
                   "source_review_final": review, "findings": review["findings"]}
        out["source_sha256"] = pins
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, yaml.YAMLError) as exc:
        _refuse_unusable_source_review(spec, phase, str(exc), text, usage)
        return
    if not out["checked"] or out["findings"]:
        _reject_source_response(spec, phase, text, usage, out)
    usage["source_review_admission"]["state"] = "accepted"
    _persist_usage(spec, usage)


def _pending_source_review(spec: RunSpec, phase: str, response) -> dict:
    """Commit pending admission and exact response identity with completed usage."""
    if spec.render_version < 12 or phase not in {"audit", "report", "report_regate", "report_after_repair"}:
        return {}
    text = "".join(block.text for block in response.content if getattr(block, "type", "") == "text")
    return {"source_review_admission": {"state": "pending",
            "response_sha256": hashlib.sha256(text.encode()).hexdigest()}}


def saved_evidence_checks(spec: RunSpec, record: dict) -> dict:
    """Recheck an already completed run using its attested phase inputs.

    RunSpec boundary: validated-caller

    RunSpec precondition: The execution or saved-record inspection caller has validated its
    current or literal restored RunSpec before reading saved evidence; saved checks do not
    independently admit a launch.
    """
    from data_sheets_schema import snapshot_store
    carry = {}
    for suffix, label in (("full.yaml", "Original full record"),
                          ("core.yaml", "Original core record"),
                          ("audit.json", "Audit findings")):
        _, snapshot = snapshot_store.read_latest(spec.metadata_dir, spec.project,
            f"{spec.project}_{suffix}", spec=spec, record=record)
        if snapshot is None:
            raise RuntimeError(f"report evidence assertions failed: missing attested {suffix}")
        carry[label] = snapshot[1].decode("utf-8")
    return require_evidence_checks(spec, carry, stage="report", preserve=False)


def _form_block(spec: RunSpec) -> dict[str, Any]:
    from data_sheets_schema.grounding import form_facts
    return form_facts(spec.full_path, spec.core_path)


def grounding_block(spec: RunSpec) -> dict[str, Any] | None:
    """Are this run's external identifiers in the bundle it read? (#547)

    VOICE rep1 supplied 19 RORs that appear nowhere in its bundle. Every one is
    correct — the run learned the institutions from the evidence and the
    identifiers from memory. Right answer, no evidence, and no existing check
    can see it: `linkml-validate` accepts any well-formed `uriorcurie`, and
    `d4d runs identifiers` treats a resolvable IRI as the best possible
    outcome.

    Reported, never fatal, following #520.

    RunSpec boundary: validated-caller

    RunSpec precondition: The guarded execution/provenance caller has validated the current
    RunSpec before collecting source-grounding evidence; this block does not establish
    launch authority.
    """
    from data_sheets_schema.grounding import GROUNDING_INSTRUMENT

    try:
        from data_sheets_schema.grounding import check_run
        out = check_run(spec.full_path, spec.core_path, spec.bundle)
    except Exception as exc:                                       # noqa: BLE001
        return {"checked": False, "instrument": GROUNDING_INSTRUMENT,
                "reason": str(exc)[:200]}
    if out.get("checked"):
        from data_sheets_schema.provenance import _md5
        out["artifacts"] = {"bundle": {"path": str(spec.bundle),
                                       "md5": _md5(spec.bundle)}}
    return out


REPAIR_SYSTEM = (
    "You repair the shape of Datasheets-for-Datasets records. The schema "
    "digest defines the required structure. The validator findings are the "
    "complete work order: correct what they name and nothing else. Never add, "
    "remove or reword dataset facts; a fact whose required structure the "
    "record cannot supply moves to the nearest slot that accepts it, or is "
    "omitted as a last resort.")

REPAIR_INSTRUCTION = (
    "Shape repair. The record above failed LinkML validation; each finding "
    "names the failing path and the shape the schema requires. Emit the "
    "record in its entirety with only those failures corrected. Output only "
    "YAML.")

# The loop runs while the finding count strictly decreases, up to this
# ceiling. A fixed budget of 2 was cut short by the live canary (#364): the
# core record converged 76 -> 9 -> 4 and was stopped mid-repair. Strict
# decrease is the real convergence test — a round that leaves the count equal
# or higher IS non-convergence and stops immediately — and the ceiling bounds
# what a stubborn record can bill.
REPAIR_ROUNDS = 4


def sent_text_surfaces() -> dict[str, str]:
    """The prose the runner itself authors into a request, by name: the phase
    instructions and the layout the assembly digest hashes, and the surfaces
    it does not — the system prompt, the repair system prompt and
    instruction, the core inventory block, the chunk marker note, the
    re-address and regate headers, the carry labels, the repair headers and
    the bundle head templates (#1138 review, S2; round 2, S3). Left out on
    purpose: `scope_block`, `naming_block` and `source_ranking_block`, whose
    content is manifest data — a British dataset title there is a source's
    spelling, the reason records get the quotation exemption. A British form
    in any surface here is sent on every run and, outside the digest,
    unrecorded; tests/test_american_english_rule.py reads this map and pins
    its size, so a new surface is added here to be guarded."""
    out = {f"phase:{k}": v for k, v in PHASE_INSTRUCTIONS.items()}
    from data_sheets_schema.rereceipt import HEADER, INSTRUCTION, POLICY
    out.update({"phase:v24:full_rereceipt": INSTRUCTION, "rereceipt_header": HEADER,
                "rereceipt_policy": POLICY})
    out.update({f"phase:v10:{phase}": phase_instruction(phase, 10)
                for phase in (*EVIDENCE_PHASE_CONTRACTS, "report_regate")})
    out.update({f"phase:v12:{phase}": phase_instruction(phase, 12)
                for phase in (*EVIDENCE_PHASE_CONTRACTS, "report_regate")})
    from data_sheets_schema.source_review import INVENTORY_HEADER
    out["source_review_inventory_header"] = INVENTORY_HEADER
    out["anonymous_removal_contract_v15"] = ANONYMOUS_REMOVAL_CONTRACT_V15
    out["source_metadata_contract_v16"] = SOURCE_METADATA_CONTRACT_V16
    out["source_metadata_header_v16"] = SOURCE_METADATA_HEADER_V16
    out["claim_clarification_contract_v17"] = CLAIM_CLARIFICATION_CONTRACT_V17
    out["draft_grammar_contract_v18"] = DRAFT_GRAMMAR_CONTRACT_V18
    out["schema_semantics_header_v19"] = SCHEMA_SEMANTICS_HEADER_V19
    out["schema_semantics_contract_v19"] = SCHEMA_SEMANTICS_CONTRACT_V19
    from data_sheets_schema.removal_repair import policy_text as removal_policy_text
    out["removal_repair_policy_v1"] = removal_policy_text()
    from data_sheets_schema.receipt_completion import policy_text as receipt_policy_text
    out["receipt_completion_runtime_policy_v1"] = receipt_policy_text()
    from data_sheets_schema.native_source_attribution import policy_text as native_attribution_policy
    out["native_source_attribution_policy_v1"] = native_attribution_policy()
    out.update({"assembly_layout": str(ASSEMBLY_LAYOUT), "system": PHASE_SYSTEM,
                "repair_system": REPAIR_SYSTEM, "repair_instruction": REPAIR_INSTRUCTION,
                "core_inventory_block": core_inventory_block(),
                "audit_counts_header": AUDIT_COUNTS_HEADER,
                "chunk_marker_note": CHUNK_MARKER_NOTE, "readdress_header": READDRESS_HEADER,
                "regate_headers": "".join(REGATE_HEADERS),
                "carry_labels": " ".join(sorted({n for names in PHASE_NEEDS.values() for n in names})),
                "repair_headers": "".join(REPAIR_HEADERS),
                "bundle_head": BUNDLE_HEAD.format(bundle="") + BUNDLE_MD5_LINE.format(md5="")})
    return out



#: Slots whose declared range is multivalued, from the schema rather than a
#: hand-kept list — the same derivation `_enum_aliases` uses.
_MULTIVALUED: set[str] | None = None


def _multivalued_slots() -> set[str]:
    global _MULTIVALUED
    if _MULTIVALUED is None:
        from data_sheets_schema.schema_view import shared_view
        names: set[str] = set()
        for schema, in ((FULL_SCHEMA_PATH,), (CORE_SCHEMA_PATH,)):
            try:
                sv = shared_view(schema)
                names.update(_multivalued_of(sv))
            except Exception:                                      # noqa: BLE001
                continue
        _MULTIVALUED = names
    return _MULTIVALUED


def _multivalued_of(view):
    scalar_ranges = set(view.all_types()) | set(view.all_enums())
    for cls in view.all_classes():
        for slot in view.class_induced_slots(cls):
            if slot.multivalued and str(slot.range) in scalar_ranges:
                yield str(slot.name)


#: `  key: value` on one line — a plain scalar, or a block-scalar indicator.
#:
#: Flow collections (`[`, `{`), anchors and aliases (`&`, `*`) and tags (`!`)
#: are excluded: those are either already a collection or too structured to
#: rewrite blind. Block indicators (`>`, `|`) are *included*, because that is
#: the shape the failing record actually used — an earlier version excluded
#: them here while handling them below, so the branch was unreachable and the
#: function silently did nothing.
_SCALAR_LINE = re.compile(
    r"^(?P<head>\s*)(?P<slot>[A-Za-z_][\w]*): (?P<value>(?![\[\{&*!])"
    r"(?!\s*$).*?)\s*$")


_IDENTIFIER_LINE = re.compile(r"^(?P<head>[ \t]*(?:-[ \t]+)?(?P<slot>[a-z_]+):[ \t]+)"
                              r"(?P<q>[\"']?)(?P<value>https?://[^\s\"'#]+(?:#[^\s\"']*)?)(?P=q)"
                              r"(?P<tail>[ \t]+#.*)?(?P<eol>\r?)$")
_ITEM_LINE = re.compile(r"^(?P<head>[ \t]*-[ \t]+)"
                        r"(?P<q>[\"']?)(?P<value>https?://[^\s\"'#]+(?:#[^\s\"']*)?)(?P=q)"
                        r"(?P<tail>[ \t]+#.*)?(?P<eol>\r?)$")
_ANY_KEY = re.compile(r"^(?P<indent>[ \t]*)(?P<dash>-[ \t]+)?(?P<slot>[A-Za-z_][\w]*):"
                      r"(?:[ \t]+(?P<value>[^\r\n]*?))?[ \t]*\r?$")
_ANY_ITEM = re.compile(r"^(?P<indent>[ \t]*)-([ \t]|\r?$)")

#: Identifier rewrites of the current run, by phase (#974 review): the
#: canary's resolver-URL metric reads the record as written, which is now
#: clean by construction, so what the model wrote is recorded here instead.
import contextvars as _cv
_REWRITE_LOG: "_cv.ContextVar[list[dict[str, Any]] | None]" = _cv.ContextVar("identifier_rewrites", default=None)


@lru_cache(maxsize=1)
def _identifier_form_tables() -> tuple[frozenset[str], tuple[tuple[str, str], ...]]:
    """(identifier slots, resolver bases the normaliser may rewrite).

    A base that ends without a delimiter (`https://w3id.org/linkml/report`)
    would turn `…/report/foo` into `datasets:/foo`; the detector may report
    such a value, the normaliser must not rewrite it (#976 review).
    """
    from data_sheets_schema.grounding import declared_bases
    from data_sheets_schema.identifiers import uriorcurie_slots
    bases = tuple((b, p) for b, p in declared_bases() if b.endswith(("/", "#", "_", ":")))
    return frozenset(uriorcurie_slots()), bases


def _split_base(base: str) -> tuple[str, str]:
    """(scheme://host/, path) of a declared base: the first part compares
    case-insensitively, the path exactly — URL paths are case-sensitive, and
    `mlcommons.org/croissant/RAI/` and `/rai/` are two declared prefixes."""
    m = re.match(r"^(https?://[^/]+/?)(.*)$", base, re.I)
    return (m.group(1).lower(), m.group(2)) if m else (base.lower(), "")


def curie_form(value: str, bases: tuple[tuple[str, str], ...]) -> str | None:
    """`prefix:local` for a resolver URL of a declared prefix, else None."""
    for base, prefix in bases:
        host, path = _split_base(base)
        if (value[:len(host)].lower() == host and value[len(host):].startswith(path)
                and len(value) > len(host) + len(path)):
            return f"{prefix}:{value[len(host) + len(path):]}"
    return None


def normalise_identifier_form(text: str, *, phase: str | None = None, _tables=None) -> str:
    """Rewrite a resolver URL in a `uriorcurie` slot to the CURIE it names (#974).

    The rule has been in every arm prompt since v5 — write `doi:…`, not the
    doi.org resolver form — and the v8 CM4AI re-canary wrote the dataset's own
    DOI as a URL under `id`, with 15 fragments minted on it: 16 resolver URLs
    against 0 on every 12-record fill since v5 (five arms, 60 records). A rule the model breaks one run in
    two is a rule that needs a mechanism, like the enum aliases and the dates
    before it. Text-level for the same reason as those: re-dumping the YAML
    would drop the `#` provenance header.

    Only `uriorcurie`-ranged slots (induced, from the schema) and only
    resolver bases the schema declares (`grounding.declared_bases`, longest
    first, scheme and host case-insensitive, path exact); fragments survive
    (`doi:10.1/x#collection-apms`); a `uri`-ranged slot such as `download_url`
    keeps its URL. Scalar values on the slot's line and `- ` items under a
    multivalued identifier slot are covered; block scalars (`|`, `>`) are
    skipped whole, so prose that looks like a key line is never touched;
    trailing comments and CRLF survive. Every rewrite is appended to the run's
    `_REWRITE_LOG` when one is set, with `phase`, so the record can say how
    often the model wrote the resolver form.
    """
    slots, bases = _identifier_form_tables() if _tables is None else _tables
    if not slots or not bases:
        return text
    log = _REWRITE_LOG.get()

    def width(ws: str) -> int:
        return len(ws.expandtabs(2))

    out = []
    enclosing: list[tuple[int, str]] = []          # (key column, slot) of open container keys
    block_indent: int | None = None                # inside a `|`/`>` scalar
    for line in text.split("\n"):
        bare = line.rstrip("\r")
        if block_indent is not None:
            if not bare.strip() or width(bare[:len(bare) - len(bare.lstrip())]) > block_indent:
                out.append(line); continue                       # still inside the block
            block_indent = None
        k = _ANY_KEY.match(line)
        if k:
            col = width(k.group("indent")) + (width(k.group("dash")) if k.group("dash") else 0)
            enclosing = [(c, sl) for c, sl in enclosing if c < col]
            value = (k.group("value") or "").strip()
            if value.split("#", 1)[0].strip() in ("|", ">", "|-", ">-", "|+", ">+"):
                block_indent = col
                out.append(line); continue
            if not value or value.startswith("#"):
                enclosing.append((col, k.group("slot")))        # a container key
            m = _IDENTIFIER_LINE.match(line)
            if m and m.group("slot") in slots:
                curie = curie_form(m.group("value"), bases)
                if curie:
                    if log is not None:
                        log.append({"phase": phase, "slot": m.group("slot"), "from": m.group("value"), "to": curie})
                    out.append(f"{m.group('head')}{m.group('q')}{curie}{m.group('q')}"
                               f"{m.group('tail') or ''}{m.group('eol')}")
                    continue
            out.append(line); continue
        it = _ANY_ITEM.match(line)
        if it:
            col = width(it.group("indent"))
            # A `- ` item belongs to the nearest open key at a column <= its
            # dash; keys opened deeper than the dash (a sibling item's
            # mapping) are closed by it (#974 review).
            enclosing = [(c, sl) for c, sl in enclosing if c <= col]
            owner = enclosing[-1][1] if enclosing else None
            m = _ITEM_LINE.match(line)
            if m and owner in slots:
                curie = curie_form(m.group("value"), bases)
                if curie:
                    if log is not None:
                        log.append({"phase": phase, "slot": owner, "from": m.group("value"), "to": curie})
                    out.append(f"{m.group('head')}{m.group('q')}{curie}{m.group('q')}"
                               f"{m.group('tail') or ''}{m.group('eol')}")
                    continue
        out.append(line)
    return "\n".join(out)


_MAILTO_ID_LINE = re.compile(r"^(?P<indent>[ \t]*)(?P<dash>-[ \t]+)?id:[ \t]+(?P<q>[\"']?)mailto:(?P<addr>[^\s\"']+)(?P=q)[ \t]*\r?$")
_ROOT_ID_LINE = re.compile(r"^id:[ \t]+(?P<q>[\"']?)(?P<value>[^\s\"']+)(?P=q)[ \t]*\r?$", re.M)
_EMAIL_LINE = re.compile(r"^(?P<indent>[ \t]*)email:(?:[ \t]+(?P<value>[^\r\n]*?))?[ \t]*\r?$")


@lru_cache(maxsize=1)
def _person_slots() -> frozenset[str]:
    """Slots whose induced range is `Person` (#985 — an Organization has no
    `email`); the same set the undeclared-prefix counter uses (#982 v3)."""
    from data_sheets_schema.identifiers import person_slots
    return frozenset(person_slots())


def _yaml_scalar(value: str) -> str:
    """`value` quoted when YAML would read it as something else."""
    if re.match(r"^[A-Za-z0-9][A-Za-z0-9._+@-]*$", value):
        return value
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def normalise_mailto_ids(text: str, *, phase: str | None = None, _persons=None) -> str:
    """A `mailto:` written as a Person's identifier becomes a fragment on the
    record's own id, and the address is kept in the sibling `email` slot
    (#981).

    The third CM4AI v8 canary wrote `id: mailto:<address>` on six inlined
    contact persons — D1 forces `Person.id`, and the model had an email and
    no ORCID it used. The slot descriptions the digest renders say a Person
    `id` is an ORCID CURIE where stated, else a fragment minted on the
    record's own id (and R5 of the v8 prompt now says the same); `Person`
    has an `email` slot for the address. Line-based like the other
    normalisers, with the same care as `normalise_identifier_form`: block
    scalars are skipped whole; the enclosing keys are tracked so only an `id`
    inside a Person-ranged slot is touched (#985); the whole mapping is
    scanned in both directions for `email`, an empty one is filled, a present
    one left; the address is quoted when YAML needs it; the slug carries the
    local part and the domain so two people never share an id; a root id
    that already carries a fragment is left alone and the skip logged; the
    root id itself is never rewritten. Every `mailto:` id this pass leaves —
    the root, a non-Person slot, a fragment root, a record with no root id —
    is logged as `mailto_id_skipped`, and the counter (instrument v3) still
    counts it outside a Person slot (#983 review). The fragment is derived
    from the mapping's `name` when it has one, as R5 tells the model, else
    from the address, so one referent gets one id whichever wrote it. A
    model-written note that says the contacts are "identified by mailto
    URIs" goes stale after the rewrite; the log is the record of that.
    """
    root = _ROOT_ID_LINE.search(text)
    persons = _person_slots() if _persons is None else _persons
    log = _REWRITE_LOG.get()
    if not root:
        if log is not None:
            for ln in text.split("\n"):
                m0 = _MAILTO_ID_LINE.match(ln)
                if m0 and (m0.group("indent") or m0.group("dash")):
                    log.append({"phase": phase, "kind": "mailto_id_skipped", "slot": None,
                                "from": f"mailto:{m0.group('addr')}", "to": None, "reason": "the record has no root id"})
        return text
    root_id = root.group("value")

    def width(ws: str) -> int:
        return len(ws.expandtabs(2))

    lines = text.split("\n")
    enclosing: list[tuple[int, str]] = []
    block_indent: int | None = None
    out: list[str] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        bare = line.rstrip("\r")
        if block_indent is not None:
            if not bare.strip() or width(bare[:len(bare) - len(bare.lstrip())]) > block_indent:
                out.append(line); i += 1; continue
            block_indent = None
        k = _ANY_KEY.match(line)
        if k:
            col = width(k.group("indent")) + (width(k.group("dash")) if k.group("dash") else 0)
            enclosing = [(c, sl) for c, sl in enclosing if c < col]
            value = (k.group("value") or "").strip()
            if value.split("#", 1)[0].strip() in ("|", ">", "|-", ">-", "|+", ">+"):
                block_indent = col
                out.append(line); i += 1; continue
            if not value or value.startswith("#"):
                enclosing.append((col, k.group("slot")))
        elif _ANY_ITEM.match(line):
            col = width(_ANY_ITEM.match(line).group("indent"))
            enclosing = [(c, sl) for c, sl in enclosing if c <= col]
        m = _MAILTO_ID_LINE.match(line)
        owner = enclosing[-1][1] if enclosing else None
        if not (m and (m.group("indent") or m.group("dash")) and owner in persons):
            if m and log is not None:
                log.append({"phase": phase, "kind": "mailto_id_skipped", "slot": owner,
                            "from": f"mailto:{m.group('addr')}", "to": None,
                            "reason": ("the root id" if not (m.group("indent") or m.group("dash"))
                                       else f"not a Person slot ({owner})")})
            out.append(line); i += 1; continue
        col = width(m.group("indent")) + (width(m.group("dash")) if m.group("dash") else 0)
        addr = m.group("addr")
        eol = "\r" if line.endswith("\r") else ""
        if "#" in root_id:
            if log is not None:
                log.append({"phase": phase, "kind": "mailto_id_skipped", "slot": owner,
                            "from": f"mailto:{addr}", "to": None,
                            "reason": "the root id already carries a fragment"})
            out.append(line); i += 1; continue
        local, _, domain = addr.partition("@")
        addr_slug = "-at-".join(p for p in (re.sub(r"[^a-z0-9]+", "-", local.lower()).strip("-"),
                                            re.sub(r"[^a-z0-9]+", "-", domain.lower()).strip("-")) if p) or "contact"
        name_slug: str | None = None          # set by the mapping scan below when the mapping names the person
        # The mapping: siblings at the id's column (a `- id:` item's included),
        # deeper lines belong to them; comments and blanks are neither (#985).
        def depth(ln: str) -> int | None:
            b = ln.rstrip("\r")
            if not b.strip() or b.lstrip().startswith("#"):
                return None
            return width(b[:len(b) - len(b.lstrip())])
        # Backwards over the mapping's already-emitted lines. A `- id:` line
        # opens its own mapping, so there is nothing behind it; a plain `id:`
        # line's mapping runs back to the item line that opened it, whose own
        # key (`- email:`) is a sibling too.
        email_at: int | None = None
        email_future: int | None = None
        if not m.group("dash"):
            back = len(out) - 1
            while back >= 0:
                ln = out[back]
                d = depth(ln)
                if d is None:
                    back -= 1; continue
                item = _ANY_ITEM.match(ln)
                if item and width(item.group("indent")) == col - 2:
                    if re.match(r"^[ \t]*-[ \t]+email:", ln):
                        email_at = back
                    nm = re.match(r"^[ \t]*-[ \t]+name:[ \t]+[\"']?(?P<n>[^\"'\r\n#]+?)[\"']?[ \t]*\r?$", ln)
                    if nm:
                        name_slug = re.sub(r"[^a-z0-9]+", "-", nm.group("n").lower()).strip("-") or None
                    break
                if d < col:
                    break
                if d == col and _EMAIL_LINE.match(ln):
                    email_at = back
                nm = re.match(r"^[ \t]*(?:-[ \t]+)?name:[ \t]+[\"']?(?P<n>[^\"'\r\n#]+?)[\"']?[ \t]*\r?$", ln)
                if nm and d in (col, col - 2):
                    name_slug = re.sub(r"[^a-z0-9]+", "-", nm.group("n").lower()).strip("-") or None
                back -= 1
        j = i + 1
        while j < len(lines):
            d = depth(lines[j])
            if d is None:
                j += 1; continue
            if d < col:
                break
            if d == col and _EMAIL_LINE.match(lines[j]):
                email_future = j
            nm = re.match(r"^[ \t]*name:[ \t]+[\"']?(?P<n>[^\"'\r\n#]+?)[\"']?[ \t]*\r?$", lines[j])
            if nm and d == col and name_slug is None:
                name_slug = re.sub(r"[^a-z0-9]+", "-", nm.group("n").lower()).strip("-") or None
            j += 1
        minted = f"{root_id}#person-{name_slug or addr_slug}"
        out.append(f"{m.group('indent')}{m.group('dash') or ''}id: {m.group('q')}{minted}{m.group('q')}{eol}")
        email_line = f"{' ' * col}email: {_yaml_scalar(addr)}{eol}"

        def empty(ln: str) -> bool:
            return re.sub(r"^[ \t]*(?:-[ \t]+)?email:", "", ln.rstrip("\r")).strip() in ("", "null", "~")
        if email_at is not None:
            if empty(out[email_at]):
                dash_form = re.match(r"^([ \t]*-[ \t]+)email:", out[email_at])
                out[email_at] = (f"{dash_form.group(1)}email: {_yaml_scalar(addr)}{eol}" if dash_form else email_line)
        elif email_future is not None:
            if empty(lines[email_future]):
                lines[email_future] = email_line
        else:
            out.append(email_line)
        if log is not None:
            log.append({"phase": phase, "kind": "mailto_id", "slot": owner, "from": f"mailto:{addr}", "to": minted})
        i += 1
    return "\n".join(out)


#: Header lines the prompt tells the model to write, and the record field
#: each one restates. The model copies the prompt's example value; the record
#: stores what the request carried. Where they can disagree, the record wins
#: and the header is rewritten from it at write time (#1027).
_HEADER_FROM_RECORD = {
    "Temperature": "temperature",
    "Model": "model",
    "Reasoning effort": "reasoning_effort",
}


def header_value(field: str, settings: dict[str, Any]) -> str:
    """What the `#` header should say for `field`, from the run's settings.

    `Temperature` is the case that filed #1027: every v8 full record's header
    read `Temperature: 0.0`, copied from the prompt's example, while the
    request carried no temperature at all — claude-opus-5 rejects the
    parameter and the runner omits it. A header stating a setting the request
    did not carry is an assertion the record contradicts. It now says so.
    """
    if field == "Temperature":
        if settings.get("temperature_applies", True) and settings.get("temperature") is not None:
            return str(settings["temperature"])
        return (f"not sent ({settings.get('name', 'this model')} rejects the "
                "parameter; the config's value did not reach the request)")
    if field == "Model":
        return str(settings.get("name", ""))
    if field == "Reasoning effort":
        # Two records' headers read `Reasoning effort: default` against a
        # record that says nothing — the value CLAUDE.md forbids (#470). The
        # header states the effort the request carried — configured, or
        # named by the route the way the record derives it (#397: the
        # `-high` suffix on `google/claude-opus-5-high`, 49 records) — or
        # says none was set; never a guess. The first version returned a
        # constant, which on the documented `-high` route would have
        # overwritten a header the model got right with a false one (#1027
        # review, round 2).
        if settings.get("effort"):
            return str(settings["effort"])
        from data_sheets_schema.provenance import _effort_from_route
        effort, _ = _effort_from_route(settings.get("name"))
        if effort:
            return str(effort)
        return "not set by the request (the provider's own choice; not recorded as a value)"
    raise KeyError(field)


def validate_api_header_values(value: Any) -> dict[str, str]:
    if (not isinstance(value, dict) or set(value) != set(_HEADER_FROM_RECORD)
            or any(not isinstance(v, str) or not v.strip() or "\n" in v or "\r" in v
                   for v in value.values())):
        raise ValueError("renderer v8 requires complete recorded API header values")
    return {field: value[field] for field in _HEADER_FROM_RECORD}


def request_header_values(settings: dict[str, Any]) -> dict[str, str]:
    return validate_api_header_values({field: header_value(field, settings) for field in _HEADER_FROM_RECORD})


def api_header_instructions(text: str, values: dict[str, str]) -> str:
    """Use the writer's request-derived settings in new API instructions.

    A later phase reads the already-stamped record. Leaving template values
    in its instructions asks the audit to undo an accurate header (#1807).
    Historical renderers and native runtime observations stay separate.
    """
    fields = "|".join(re.escape(field) for field in _HEADER_FROM_RECORD)
    text = re.sub(
        rf"(?m)^([ \t]*#[ \t]*)({fields})([ \t]*:[ \t]*)[^\r\n]*",
        lambda match: (match.group(1) + match.group(2) + match.group(3)
                       + values[match.group(2)]), text)
    return text + (
        "\n\n## API execution metadata (renderer v8)\n\n"
        "The Model, Temperature and Reasoning effort values below "
        "come from the API controller's request settings, using the same "
        "rules as its saved record headers. They describe execution, not "
        "dataset facts. Check dataset assertions against the declared "
        "source bundle; check these execution headers against the supplied "
        "request settings. Do not replace an accurate execution header with "
        "a template example or reject it because the dataset sources do not "
        "describe this API request. A parameter that was not sent does not "
        "establish an effective sampling value or deterministic generation. "
        "Apply this distinction during auditing, reconciliation and reporting.\n\n"
        + "\n".join(f"- {field}: {values[field]}" for field in _HEADER_FROM_RECORD)
        + "\n")


def stamp_provenance_header(text: str, settings: dict[str, Any]) -> str:
    """Rewrite the `#` provenance header's asserted settings from the record.

    Touches only header lines of the form `# <Field>: …` for fields in
    `_HEADER_FROM_RECORD`, only within the leading comment block, and leaves
    every other byte alone — the header is the first thing a reader sees and
    the normalisers are written to preserve it (#1002).
    """
    lines = text.split("\n")
    out = []
    in_header = True
    for ln in lines:
        if in_header and not ln.startswith("#"):
            in_header = False
        if in_header:
            m = re.match(r"^(#\s*)([A-Za-z][A-Za-z ]*?)(\s*:\s*)(.*?)(\r?)$", ln)
            if m and m.group(2).strip() in _HEADER_FROM_RECORD:
                ln = (f"{m.group(1)}{m.group(2)}{m.group(3)}"
                      f"{header_value(m.group(2).strip(), settings)}{m.group(5)}")
        out.append(ln)
    return "\n".join(out)


def normalise_record_text(text: str, *, phase: str | None = None, _rules=None) -> str:
    """Every write-time normalisation, in the order the record is written.

    Spelling runs last (#1002): it reads prose, and the identifier
    normalisers before it have already settled every id.
    """
    from data_sheets_schema.american_spelling import normalise_british_spellings
    rules = {} if _rules is None else _rules
    return normalise_british_spellings(normalise_mailto_ids(normalise_identifier_form(normalise_multivalued(
        normalise_enum_aliases(normalise_temporal(text), _table=rules.get('enums')), _slots=rules.get('multivalued')),
        phase=phase, _tables=rules.get('identifiers')), phase=phase, _persons=rules.get('persons')),
        phase=phase, log=_REWRITE_LOG.get())


def identifier_rewrite_summary(log: list[dict[str, Any]] | None) -> dict[str, Any]:
    """`{phase: {slot: {occurrences, distinct}}}` plus totals, for the record."""
    def fold(entries):
        by: dict[str, dict[str, dict[str, Any]]] = {}
        for e in entries:
            ph = str(e.get("phase") or "unknown")
            cell = by.setdefault(ph, {}).setdefault(str(e["slot"]), {"occurrences": 0, "values": set()})
            cell["occurrences"] += 1
            cell["values"].add(e["from"])
        return {ph: {sl: {"occurrences": c["occurrences"], "distinct": len(c["values"]),
                          "examples": sorted(c["values"])[:3]}
                     for sl, c in slots.items()} for ph, slots in by.items()}
    from data_sheets_schema.american_spelling import NORMALISER_VERSION
    entries = list(log or [])
    forms = [e for e in entries if e.get("kind") is None]
    mailto = [e for e in entries if e.get("kind") == "mailto_id"]
    skipped = [e for e in entries if e.get("kind") == "mailto_id_skipped"]
    british = [e for e in entries if e.get("kind") == "british_spelling"]
    british_skipped = [e for e in entries if e.get("kind") == "british_spelling_skipped"]
    rewrites = forms + mailto
    return {"identifier_form": fold(forms),
            "mailto_ids": fold(mailto),
            "mailto_ids_skipped": [{"phase": e.get("phase"), "slot": e.get("slot"), "value": e["from"],
                                    "reason": e.get("reason")} for e in skipped][:20],
            "mailto_ids_skipped_count": len(skipped),
            "occurrences": len(rewrites),
            "distinct_values": len({e["from"] for e in rewrites}),
            # What the model wrote in British (#1002): occurrences by phase
            # and slot, and the distinct words, so the canary's British row
            # (an invariant once this runs) is read beside the model's own
            # count.
            "british_spellings": fold(british),
            "british_occurrences": len(british),
            # The events themselves, first 40: the fold drops `to`, and a
            # reviewer restoring a proper noun needs both forms and where.
            "british_rewrites": [{"phase": e.get("phase"), "slot": e.get("slot"),
                                  "from": e["from"], "to": e["to"]} for e in british][:40],
            "british_distinct": sorted({e["from"].lower() for e in british})[:40],
            # Left as written on purpose — a title-case run or a genus name —
            # and still counted by the form instrument: the honest split.
            "british_skipped": [{"phase": e.get("phase"), "slot": e.get("slot"), "value": e["from"],
                                 "reason": e.get("reason")} for e in british_skipped][:20],
            "british_skipped_count": len(british_skipped),
            "british_normaliser": NORMALISER_VERSION}


def normalise_multivalued(text: str, *, _slots=None) -> str:
    """Wrap a lone scalar into a list where the slot declares multivalued.

    Text-level for the same reason as `normalise_temporal` and
    `normalise_enum_aliases`: re-dumping the YAML would drop the `#` provenance
    header the reader sees first.

    There is exactly one correct repair here and it needs no evidence — a
    multivalued slot holding one value is that value in a one-element list — so
    doing it deterministically is both cheaper and more reliable than asking
    the model. AI_READI rep3 of the v4 arm wrote `special_populations` as a
    sentence, the model-driven loop fixed 36 of 37 findings and then logged
    `not converging: 1 -> 1 findings; stopped`, and the run failed validation
    over a fix that could not have been ambiguous.

    Only unquoted or simply-quoted single-line scalars are touched. A block
    scalar, a flow collection, an anchor or an empty value is left alone: those
    are either already correct or a real generation failure that normalising
    would hide.
    """
    slots = _multivalued_slots() if _slots is None else _slots
    if not slots:
        return text
    out = []
    for line in text.split("\n"):
        m = _SCALAR_LINE.match(line)
        if m and m.group("slot") in slots:
            value = m.group("value")
            head = m.group("head")
            # A block scalar: keep the indicator, put it on a list item, and
            # leave the indented continuation lines untouched. They stay more
            # indented than the `- `, so the block still belongs to the item.
            # This is the shape AI_READI rep3 actually used — the first version
            # of this function excluded block scalars and did nothing at all.
            if value in (">-", ">", "|-", "|", ">+", "|+"):
                out.append(f"{head}{m.group('slot')}:")
                out.append(f"{head}- {value}")
                continue
            if value not in ("null", "~", "") and not value.startswith("#"):
                out.append(f"{head}{m.group('slot')}:")
                out.append(f"{head}- {value}")
                continue
        out.append(line)
    return "\n".join(out)


def build_repair(artifact: str, body: str, errors: list[str], *,
                 profile=None, _captured_digest: str | None = None) -> PhaseRequest:
    """A shape-repair request: digest, failing record, validator findings.

    Deliberately excludes the input bundle. The validator names shapes, not
    facts; a repair with the corpus in view is an invitation to fix content,
    and the evidence boundary belongs to the six generation phases. Excluding
    it also makes a repair call an order of magnitude cheaper than a phase.
    """
    cls = "CoreDataset" if artifact == "core" else "Dataset"
    digest = schema_digest.digest_text(cls, profile=profile) if _captured_digest is None else _captured_digest
    cached = [{"type": "text", "text": digest,
               "cache_control": {"type": "ephemeral"}}]
    parts: list[dict[str, Any]] = list(cached)
    parts.append({"type": "text",
                  "text": REPAIR_HEADERS[0] + body})
    parts.append({"type": "text",
                  "text": REPAIR_HEADERS[1] + "\n".join(errors)})
    parts.append({"type": "text", "text": REPAIR_INSTRUCTION})
    return PhaseRequest(phase=f"repair_{artifact}", system=REPAIR_SYSTEM,
                        cached_blocks=cached,
                        messages=[{"role": "user", "content": parts}])


def _intermediate_dir(spec: RunSpec) -> Path:
    """Where a run's phase snapshots live, beside its provenance."""
    return spec.provenance_path.parent / "intermediate"


def _snapshot(spec: RunSpec, name: str, body: str, *, usage_id: str | None = None) -> Path:
    """Preserve one phase's output before a later phase overwrites it (#369).

    Never overwrites: repair round numbers restart on a resumed invocation,
    so a colliding name gets a numeric suffix — losing the earlier round's
    state to the later one would defeat the point.
    """
    d = _intermediate_dir(spec)
    d.mkdir(parents=True, exist_ok=True)
    stem, dot, ext = name.rpartition(".")
    path = d / name
    n = 2
    while path.exists():
        path = d / f"{stem}_{n}.{ext}"
        n += 1
    with path.open("x", encoding="utf-8") as stream:
        stream.write(body)
        stream.flush()
        os.fsync(stream.fileno())
    from data_sheets_schema.snapshot_store import record
    record(spec, name, path, usage_id=usage_id)
    return path


def _intermediates_block(spec: RunSpec) -> list[dict[str, Any]] | None:
    """Every snapshot on disk for this run's project, pinned by hash.

    A bound index remains authoritative. The historical fallback uses the
    same fail-closed inventory as execution, narrowed to intermediate files.
    """
    from data_sheets_schema.snapshot_store import entries
    recorded = entries(spec)
    if recorded is not None:
        return recorded or None
    d = _intermediate_dir(spec)
    if not d.is_dir():
        return None
    out = []
    from .latch_journal import owned_artifacts
    for p in owned_artifacts(spec, directories={d}):
        out.append({"path": str(p),
                    "sha256": hashlib.sha256(
                        p.read_bytes()).hexdigest()})
    return out or None


def _repair_invalid(spec: RunSpec, client, settings: dict[str, Any],
                    usage: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Validator-driven shape repair of whichever artifacts fail (#356).

    The six phases audit evidence; none of them reliably checks values
    against the digest even when asked (#360: the shape-instructed audit
    discussed `external_resources` without noticing its `restrictions` type).
    The LinkML validator does exactly that, precisely — so its findings drive
    a bounded repair pass instead of failing the fully billed run outright.

    Every failure mode leaves the last-written bytes on disk and is recorded
    in the returned log; the caller re-validates afterwards, so a repair that
    made things worse is caught by the same gate that caught the original.
    """
    from .latch_journal import refuse_legacy_execution
    refuse_legacy_execution(spec)
    log: list[dict[str, Any]] = []
    for artifact, schema, cls in (("full", FULL_SCHEMA_PATH, "Dataset"),
                                  ("core", CORE_SCHEMA_PATH, "CoreDataset")):
        path = _artifact_path(spec, artifact)
        if not path.exists():
            continue
        ph = f"repair_{artifact}"
        if CORE_DERIVED and artifact == "core":
            # The core is a function of the full record; a repaired full is
            # re-projected rather than the core being repaired on its own,
            # which would let the pair diverge again (#694).
            from data_sheets_schema.derive_core import core_text
            if spec.shared_generation_version:
                from .shared_generation import core_text as captured_core_text
                derived_text = captured_core_text(spec, phase4_complete=True)[0]
            else:
                derived_text = core_text(spec.full_path, phase4_complete=True)[0]
            text = normalise_record_text(derived_text, phase="repair_core")
            text = stamp_provenance_header(text, settings)      # the same sequence as the phase write (#1027 review)
            spec.core_path.write_text(text, encoding="utf-8")
            errors, failure = _validator_lines(path, schema, cls)
            outcome = "re-derived from the repaired full record"
            if failure is not None:                       # the validator did not run (#1526)
                outcome += f"; validator did not run: {failure}"
            elif not errors:
                outcome += "; validates"
            else:
                outcome += f"; still {len(errors)} validator finding(s) — the full record carries a shape the core schema rejects"
            log.append({"phase": ph, "round": 1, "outcome": outcome})
            continue
        # The count the last APPLIED repair was working from. Compared only
        # against applied rounds: a truncated or unusable round rewrote
        # nothing, so its unchanged count says nothing about convergence and
        # must not cancel the retry the round ceiling allows for.
        applied_from: int | None = None
        applied_class: str | None = None
        for rnd in range(1, REPAIR_ROUNDS + 1):
            errors, failure = _validator_lines(path, schema, cls)
            if failure is not None:
                log.append({"phase": ph, "round": rnd,
                            "outcome": f"validator did not run: {failure}"})
                break
            # The validator reads the last-wins parse; a duplicated key is a
            # finding the model must be told about, and one that must be
            # re-detected before a round is called a success (#1032: the
            # 04f AI_READI repair round kept all three `source_caveats`).
            from data_sheets_schema.duplicate_keys import duplicate_keys_in, findings
            errors = list(errors) + findings(duplicate_keys_in(path))
            if not errors:
                break

            if applied_from is not None and applied_class == _finding_class(errors, path) and len(errors) >= applied_from:
                log.append({"phase": ph, "round": rnd,
                            "outcome": (f"not converging: {applied_from} -> "
                                        f"{len(errors)} findings; stopped")})
                break
            selected_digest = None
            if spec.shared_generation_version:
                from .shared_generation import digest_text as captured_digest
                selected_digest = captured_digest(spec, cls)
            req = build_repair(artifact, path.read_text(encoding="utf-8"),
                               errors, profile=spec.profile_obj, _captured_digest=selected_digest)
            if spec.shared_generation_version:
                # Selected caller scope is metadata, not permission to change
                # facts. Keep the source bundle excluded and shape-only
                # instruction last; released/default repair bytes are intact.
                from .shared_generation import generation_context
                req.messages[0]['content'].insert(-1,
                    {'type': 'text', 'text': generation_context(spec)})
                from .shared_generation import routing_context
                routing = routing_context(spec)
                if routing is not None:
                    req.messages[0]['content'].insert(-1, {'type': 'text', 'text': routing})
            attempt_started = datetime.now(timezone.utc).isoformat(
                timespec="seconds")
            attempt_t0 = time.monotonic()
            try:
                resp, call_id = _call_with_usage(
                    spec, ph, rnd, attempt_started, client,
                    model=settings["name"], thinking=settings.get("thinking"), effort=settings.get("effort"),
                    max_tokens=phase_max_tokens(spec, ph, DEFAULT_MAX_TOKENS, model=settings["name"]),
                    temperature=settings["temperature"],
                    system=req.system, messages=req.messages,
                    on_incomplete=lambda info, _ph=ph, _rnd=rnd, _st=attempt_started:
                        _record_incomplete_stream(spec, _ph, _rnd, _st, info, usage,
                                                  max_tokens=phase_max_tokens(spec, _ph, DEFAULT_MAX_TOKENS, model=settings["name"])))
            except UsageLedgerError:
                raise
            except Exception as exc:                   # noqa: BLE001
                # A dead repair call must not take down a run that would
                # otherwise report invalid-but-complete, as before repair
                # existed.
                log.append({"phase": ph, "round": rnd,
                            "outcome": f"call failed: {exc}"})
                break
            call_usage = _append_usage(spec, usage, {
                "usage_id": call_id,
                "phase": ph, "attempt": rnd,
                "started_at": attempt_started,
                "seconds": round(time.monotonic() - attempt_t0, 3),
                "input_tokens": getattr(resp.usage, "input_tokens", None),
                "output_tokens": getattr(resp.usage, "output_tokens", None),
                "thinking_tokens": reasoning.thinking_tokens(resp),
                "cache_read": getattr(resp.usage, "cache_read_input_tokens", None),
                "cache_write": getattr(resp.usage, "cache_creation_input_tokens", None),
                "max_tokens": phase_max_tokens(spec, ph, DEFAULT_MAX_TOKENS, model=settings["name"]),
                "stop_reason": getattr(resp, "stop_reason", None),
            })
            text = "".join(b.text for b in resp.content
                           if getattr(b, "type", "") == "text")
            # A billed repair is evidence even when reasoning, truncation or
            # extraction rejects it. Bind the raw delivery before those steps.
            _snapshot(spec, f"{spec.project}_{ph}_response_{call_id}.txt", text,
                      usage_id=call_id)
            cap = reasoning.capture(resp)
            reasoning.append(_reasoning_path(spec),
                             {"phase": ph, "label": spec.label,
                              "project": spec.project,
                              "model": settings["name"],
                              "attempt": rnd, **_reasoning_usage(spec, call_usage), **cap.to_dict()})
            if getattr(resp, "stop_reason", None) == "max_tokens":
                log.append({"phase": ph, "round": rnd,
                            "outcome": "truncated; record left as it was"})
                continue
            try:
                body = _extract(text, "yaml", schema, cls)
            except RuntimeError as exc:
                log.append({"phase": ph, "round": rnd,
                            "outcome": f"unusable response: {exc}"})
                continue
            body = normalise_record_text(body, phase=ph)
            # The repair instruction asks for the whole record and the model
            # re-emits the prompt's header with it: 112 of 114 repair
            # snapshots on disk carry `# Temperature: 0.0` verbatim, and
            # repair applied on 87 API records (61%). Unstamped here, the
            # false header came back on the majority of runs (#1027 review).
            body = stamp_provenance_header(body, settings)
            # Classify the input that produced these findings before the
            # repaired output changes its readability (#1747).
            repaired_from_class = _finding_class(errors, path)
            path.write_text(body, encoding="utf-8")
            _snapshot(spec, f"{spec.project}_{ph}_r{rnd}.yaml", body,
                      usage_id=call_id)
            applied_from = len(errors)
            applied_class = repaired_from_class
            log.append({"phase": ph, "round": rnd, "outcome": "applied",
                        "findings": len(errors)})
    return log


# Server-side conditions that clear on their own. `overloaded_error` is the one
# that matters in practice: CBORG fronts Vertex, and a busy upstream returns it
# mid-stream rather than as an HTTP status.
TRANSIENT_ERROR_TYPES = frozenset({
    "overloaded_error", "api_error", "rate_limit_error", "timeout_error",
})


def _transient_error_type(exc: Exception) -> str | None:
    """The error body's own `type`, when it names a retryable condition.

    Reads the structured body first and only falls back to the message text.
    String matching alone would be fragile, but as a fallback it covers SDK
    versions that do not attach a parsed body to a mid-stream error.
    """
    declared = _declared_error_type(exc)
    if declared is not None:
        # The body stated a type. Trust it either way — falling through to text
        # matching let a 400 whose message merely *quoted* "overloaded_error" be
        # retried five times, which is the opposite of this function's purpose.
        # D4D requests carry dataset prose, so an error echoing back offending
        # content can contain almost any token.
        return declared if declared in TRANSIENT_ERROR_TYPES else None

    # No parsed body — the case the text fallback was written for.
    text = str(exc)
    return next((k for k in TRANSIENT_ERROR_TYPES if k in text), None)


def _declared_error_type(exc: Exception) -> str | None:
    """The `type` the error body states, transient or not, if it states one."""
    body = getattr(exc, "body", None)
    if not isinstance(body, dict):
        return None
    inner = body.get("error")
    if isinstance(inner, dict) and isinstance(inner.get("type"), str):
        return inner["type"]
    kind = body.get("type")
    # A bare {"type": "error"} envelope names no condition; keep looking.
    if isinstance(kind, str) and kind != "error":
        return kind
    return None


def _transient(exc: BaseException) -> bool:
    """Whether a provider error is one `_call_with_retry` retries.

    The dispatch's watchdog and incomplete-stream cases are its own; this is
    the classification it shares with the admission count (#5157).
    """
    import anthropic          # imported here, not at module load
    transient = isinstance(exc, (
        getattr(anthropic, "RateLimitError", ()),
        getattr(anthropic, "APIConnectionError", ()),
        getattr(anthropic, "InternalServerError", ()),
    ))
    # Raw httpx transport errors are not wrapped in an anthropic class
    # when they occur mid-stream, so classifying only on anthropic types
    # misses them. A 64k-token streamed response through a proxy is a
    # long-lived connection; `RemoteProtocolError: peer closed
    # connection without sending complete message body` killed the
    # second live CHORUS run in phase 1 without a single retry.
    # TransportError is the base for connect/read/write/protocol/timeout.
    try:
        import httpx
        if isinstance(exc, httpx.TransportError):
            transient = True
    except ImportError:          # pragma: no cover - httpx ships with the SDK
        pass
    status = getattr(exc, "status_code", None)
    if status is not None and 500 <= status < 600:
        transient = True
    # Mid-stream errors carry the *stream's* status, which is 200: the
    # connection opened fine and the failure arrived later as an SSE
    # `error` event. So an `overloaded_error` reaches here as a plain
    # APIStatusError with status_code 200, matches none of the checks
    # above, and kills the run on the first attempt — which is what
    # happened to the first fitness sweep. Classify on the error body's
    # own type, which is where the transience is actually stated.
    if not transient and _transient_error_type(exc):
        transient = True
    return transient


#: How many clean early closes one call tolerates before the phase fails
#: (#1016): a retry costs a whole phase, and a connection that drops twice
#: within one call will drop a third time. Per call, not consecutive: a
#: rate limit or a watchdog abandonment between two drops does not reset it.
INCOMPLETE_STREAM_ATTEMPTS = 2


class IncompleteStreamError(RuntimeError):
    """The SSE stream closed before the message was complete (#1013).

    Transient by definition: the connection, not the model, ended the
    response. Retried like a dropped connection, and said, so a resumed
    phase is not mistaken for a slow one (#779). Carries what the stream
    had delivered (#1017) — `evidence`: events, seconds, the partial text's
    length and sha256, a bounded tail, the usage snapshot — so a caller can
    leave it on record.
    """

    def __init__(self, message: str, evidence: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.evidence = evidence or {}


#: How much of a dropped stream's text a snapshot keeps (#1017): enough to
#: see where it stopped, never the whole (possibly sensitive) body.
INCOMPLETE_TAIL_CHARS = 2000


def _stream_evidence(stream, events: int | None, seconds: float) -> dict[str, Any]:
    """What an incomplete stream had delivered, from the SDK's own snapshot."""
    text = ""
    usage = None
    try:
        # The SDK's property asserts before `message_start` (a zero-event
        # close), so even reading it is best effort (#1037 review).
        snap = getattr(stream, "current_message_snapshot", None)
        if snap is not None:
            text = "".join(getattr(b, "text", "") or "" for b in (getattr(snap, "content", None) or [])
                           if getattr(b, "type", "") == "text")
            u = getattr(snap, "usage", None)
            usage = u.model_dump() if hasattr(u, "model_dump") else (dict(u) if isinstance(u, dict) else None)
    except Exception:                                          # noqa: BLE001 - evidence is best effort
        pass
    return {"events": events, "seconds": round(seconds, 1), "content_chars": len(text),
            "content_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest() if text else None,
            "tail": text[-INCOMPLETE_TAIL_CHARS:], "usage": usage}


def _output_tokens_details(usage) -> dict[str, Any] | None:
    """`output_tokens_details` off a usage object, attribute or extra (#999)."""
    if usage is None:
        return None
    found = getattr(usage, "output_tokens_details", None)
    if found is None and isinstance(getattr(usage, "model_extra", None), dict):
        found = usage.model_extra.get("output_tokens_details")
    if found is None and isinstance(usage, dict):
        found = usage.get("output_tokens_details")
    if found is None:
        return None
    return dict(found) if isinstance(found, dict) else getattr(found, "model_dump", lambda: None)()


def _attach_output_tokens_details(msg, details: dict[str, Any]) -> None:
    """Put the delta's breakdown on the final message's usage, so
    `reasoning.thinking_tokens` and the usage entries read one place."""
    usage = getattr(msg, "usage", None)
    if usage is None:
        return
    try:
        setattr(usage, "output_tokens_details", details)
    except (AttributeError, TypeError, ValueError):
        extra = getattr(usage, "model_extra", None)
        if isinstance(extra, dict):
            extra["output_tokens_details"] = details


#: The phases shared generation 1 sends at its raised caps: the two in
#: `SHARED_PHASE_MAX_TOKENS`, and the regate and the refresh after repair,
#: which share the report budget (#5157, owner decision D33). At 128k of
#: output a 1M window leaves 872k of input, and the regate also carries the
#: report it rejected, so each request is counted and admitted before it is
#: sent, as the receipt completion and the typed audit stages are.
SHARED_ADMITTED_PHASES = frozenset({"reconcile_full", "report", "report_regate", "report_after_repair"})


class ContextNotAdmitted(UsageLedgerError):
    """A shared-generation request refused before dispatch (#5157).

    `facts` is what the refusal rests on, as the record states it: the phase,
    why, the output cap, the registered window and, where the endpoint gave
    one, its count. A UsageLedgerError, so reconcile_full or the report,
    which the run cannot complete without, stops the run before dispatch.
    The report regate catches it and keeps the report as written, as for any
    regate that fails (#967), and the run goes on to its record. The refresh
    after repair catches it and latches a terminal evidence refusal that
    names it (#1820): the report as written no longer describes the records.
    """

    def __init__(self, message: str, facts: dict[str, Any]):
        super().__init__(message)
        self.facts = facts


def _admit_shared_context(spec: RunSpec, phase: str, attempt: int, client, kwargs: dict[str, Any]) -> None:
    """Count the request `_call_with_retry` will send; refuse it if it cannot fit.

    The receipt completion's count and window check: `messages.count_tokens`
    against the window the registration's `audit_limits` assert, as the typed
    audit stages use it. The count takes the transport of the call it admits:
    the same client, and the transient errors `_call_with_retry` retries are
    retried up to MAX_ATTEMPTS. A refusal raises `ContextNotAdmitted` before
    the usage call begins, so it sends nothing, leaves no pending call or
    usage row, consumes no regate allowance and is not retried. The refused
    count is kept as `{phase}_context_refused.json`, an admitted one as
    `{phase}_context.json`.
    """
    from . import receipt_completion as receipts
    from .shared_generation import assert_current
    limits = assert_current(spec).document()["audit_limits"]
    request = PhaseRequest(phase=phase, system=kwargs["system"], messages=kwargs["messages"])
    # The body `_call_with_retry` builds, its route clamp included.
    payload = receipts.request_payload(request, {
        "name": kwargs["model"], "temperature": kwargs["temperature"],
        "thinking": kwargs.get("thinking"), "effort": kwargs.get("effort")},
        {"max_output_tokens": min(kwargs["max_tokens"], output_limit(kwargs["model"]))})
    facts: dict[str, Any] = {
        "phase": phase, "attempt": attempt, "max_tokens": payload["max_tokens"],
        "context_limit_tokens": limits["context_limit_tokens"],
        "context_limit_basis": limits["context_limit_basis"],
        "request_sha256": receipts.sha(receipts.canonical(payload))}

    def refuse(reason: str, detail: str, **found: Any) -> ContextNotAdmitted:
        facts.update(reason=reason, **found)
        receipts._save(spec, f"{phase}_context_refused.json", facts)
        return ContextNotAdmitted(f"{phase} not admitted: {detail}", dict(facts))

    for tries in range(1, MAX_ATTEMPTS + 1):
        try:
            count = receipts._measure_context(client, payload, limits, label=phase)
            break
        except UsageLedgerError as exc:
            cause = exc.__cause__
            if tries == MAX_ATTEMPTS or cause is None or not _transient(cause):
                raise refuse("count_unavailable", str(exc), error=str(exc)[:500]) from exc
            print(f"   {phase} count attempt {tries} {type(cause).__name__}; retrying")
            time.sleep(_rate_limit_pause(cause) or BACKOFF_BASE_SECONDS ** tries)
    tokens, limit = count["input_tokens"], limits["context_limit_tokens"]
    if type(tokens) is int and tokens >= 0 and tokens + payload["max_tokens"] > limit:
        raise refuse("over_window",
            f"the endpoint counted {tokens:,} input tokens and max_tokens is "
            f"{payload['max_tokens']:,}, {tokens + payload['max_tokens']:,} in all, over the registered "
            f"context limit of {limit:,} tokens ({limits['context_limit_basis']}); refused before "
            "dispatch and not retried", input_tokens=tokens)
    try:
        receipts._context_check(count, payload, limits, label=phase)
    except UsageLedgerError as exc:
        raise refuse("count_unusable", str(exc), input_tokens=receipts._counter_evidence(tokens)) from exc
    receipts._save(spec, f"{phase}_context.json",
                   {**count, "phase": phase, "attempt": attempt, "max_tokens": payload["max_tokens"]})


def _call_with_usage(spec: RunSpec, phase: str, attempt: int, started_at: str, client, **kwargs):
    from .latch_journal import refuse_legacy_execution
    refuse_legacy_execution(spec)
    _require_surviving_accounting(spec)
    if spec.shared_generation_version:
        from .typed_audit_runtime import require_request
        require_request(spec, phase, kwargs)
    if spec.shared_generation_version == 1 and phase in SHARED_ADMITTED_PHASES:
        _admit_shared_context(spec, phase, attempt, client, kwargs)
    if spec.shared_generation_version == 2:
        from . import source_heading_admission as routing_admission
        client, kwargs = routing_admission.prepare(spec, phase, attempt, client, kwargs)
    identifier = _begin_usage_call(spec, phase, attempt, started_at)
    if spec.shared_generation_version == 2:
        routing_admission.require_wire(spec, phase, identifier, kwargs)
    call_started = time.monotonic()
    try:
        from .latch_journal import check as check_latches
        response = _call_with_retry(client, before_attempt=lambda: check_latches(spec), **kwargs)
    except UsageLedgerError:
        raise
    except Exception:
        # A reported transport failure delivered no completed response. Its
        # partial usage still belongs to the abandoned-stream journal. A
        # process exit or interrupt instead retains the unresolved marker.
        _cancel_usage_call(spec, identifier)
        raise
    if spec.shared_generation_version == 2:
        if routing_admission.ordinary(phase):
            # Preserve completed reported counters before ANY new routing
            # reconstruction or snapshot can fail. The caller later enriches
            # this same usage ID through the unchanged append/upsert path.
            _persist_usage(spec, {
                'usage_id': identifier, 'phase': phase, 'attempt': attempt,
                'started_at': started_at, 'seconds': round(time.monotonic() - call_started, 3),
                'input_tokens': getattr(response.usage, 'input_tokens', None),
                'output_tokens': getattr(response.usage, 'output_tokens', None),
                'cache_read': getattr(response.usage, 'cache_read_input_tokens', None),
                'cache_write': getattr(response.usage, 'cache_creation_input_tokens', None),
                'thinking_tokens': reasoning.thinking_tokens(response),
                'max_tokens': kwargs['max_tokens'], 'stop_reason': getattr(response, 'stop_reason', None)})
        routing_admission.remember_response(spec, phase, identifier, response)
    return response, identifier


def _call_with_retry(client, *, model, max_tokens, temperature, system, messages, on_incomplete=None,
                     sleep=time.sleep, wall_clock: float | None = None,
                     thinking: dict[str, Any] | None = None, effort: str | None = None,
                     transport_attempts: int | None = None, before_attempt=None):
    """One API call, retrying transient failures.

    Retries rate limits, connection errors and 5xx. Does not retry 4xx other
    than 429: an invalid key or a malformed request will fail identically on
    every attempt, and retrying only multiplies the delay before the operator
    sees the real problem.
    """
    limit = MAX_ATTEMPTS if transport_attempts is None else transport_attempts
    if type(limit) is not int or limit < 1:
        raise ValueError("transport_attempts must be a positive integer")
    # Omitted rather than defaulted: claude-opus-5 rejects the parameter with
    # 400 "`temperature` is deprecated for this model", so passing 0.0 fails
    # the request. Sending it only where the model accepts it keeps one code
    # path for both.
    kwargs: dict[str, Any] = {"model": model,
                              "max_tokens": min(max_tokens, output_limit(model)),
                              "system": system, "messages": messages}
    if temperature is not None and accepts_temperature(model):
        kwargs["temperature"] = temperature
    # Stated, not defaulted (#1047). Adaptive is what this family runs when
    # the parameter is omitted, so this is a request that can be compared to
    # its response rather than a change in behaviour. `budget_tokens` is a
    # 400 on this family and is never sent.
    if thinking is not None:
        kwargs["thinking"] = dict(thinking)
    if effort is not None:
        # The pinned SDK (anthropic 0.72.0) has no `output_config` keyword on
        # `messages.stream()` and no `**kwargs`; a named kwarg is a TypeError
        # before the call. `extra_body` is the SDK's route for a body key it
        # does not model, and it lands as `output_config` on the wire (#1047
        # review, finding 1 — verified against the installed SDK with a mock
        # transport). A test binds every kwarg here to the real signature.
        kwargs["extra_body"] = {"output_config": {"effort": effort}}

    last: Exception | None = None
    incomplete = 0
    for attempt in range(1, limit + 1):
        t_call = time.monotonic()
        trace = StreamTrace(t_call)
        holder: dict[str, Any] = {}
        try:
            # Streamed, not because we consume tokens incrementally but because
            # the SDK refuses a non-streaming request whose max_tokens implies a
            # response longer than 10 minutes — and the `full` phase asks for
            # 64k. get_final_message() reassembles the whole Message, so
            # stop_reason and usage stay available and the truncation guard and
            # cache accounting are unaffected.
            # The call runs in a worker thread the caller can abandon (#664).
            # The first watchdog closed the stream from a timer thread when
            # the wall clock ran out; on its first live firing (2026-08-22c,
            # AI_READI rep2) the main thread stayed blocked inside
            # `_ssl__SSLSocket_read` on a socket the peer had already dropped
            # — closing from another thread neither wakes the poller nor
            # takes the SSL lock, and no httpx timeout fires on a byte-warm
            # stall. So the blocked read is not interrupted, it is *left
            # behind*: the worker owns the stream, the caller waits on it for
            # the wall clock, and on expiry raises the transient watchdog
            # error and moves on to the retry. The abandoned daemon thread
            # holds one socket until the process exits — the cost of never
            # again waiting on a dead one.
            import threading
            budget = PHASE_WALL_CLOCK_SECONDS if wall_clock is None else wall_clock
            box: dict[str, Any] = {}

            # Bound per attempt, not closed over (#747): an abandoned worker
            # that completes late must land in *its* box, never in the live
            # attempt's, where an error checked before the result would
            # discard a good response.
            def _run(box: dict[str, Any] = box, holder: dict[str, Any] = holder,
                     trace: StreamTrace = trace) -> None:
                try:
                    # Controller authority only. Check each physical attempt,
                    # including transport retries, immediately before dispatch.
                    # This callback never enters the provider request kwargs.
                    if before_attempt is not None:
                        before_attempt()
                    with client.messages.stream(**kwargs) as stream:
                        holder["stream"] = stream
                        # The proxy's thinking-token count rides on the
                        # `message_delta` usage and `get_final_message()`
                        # drops it (#999): read it off the events first, and
                        # hand it to the message the callers see.
                        details = None
                        iterable = hasattr(stream, "__iter__")
                        trace.enter(stream, iterable=iterable)
                        saw_stop = False
                        events = 0
                        t_stream = time.monotonic()
                        for ev in (stream if iterable else ()):
                            trace.observe(ev)
                            events += 1
                            kind = getattr(ev, "type", None)
                            if kind == "message_stop":
                                saw_stop = True
                            if kind != "message_delta":
                                continue
                            found = _output_tokens_details(getattr(ev, "usage", None))
                            if found is not None:
                                details = found
                        # A complete response ends with `message_stop`. A
                        # stream that closed cleanly before it accumulates
                        # to EOF without raising, and `get_final_message()`
                        # then returns the snapshot as it stood — usage
                        # from `message_start`, no stop reason (#1013: the
                        # VOICE 2026-09-04e full phase recorded
                        # output_tokens 5 for 68k characters and a receipt
                        # cut at 7 of 22 chunks) — or asserts, on a
                        # zero-event close. An incomplete body is not a
                        # response. Judged on the events, so a stream that
                        # cannot be iterated is taken as the SDK's word.
                        if iterable and not saw_stop:
                            raise IncompleteStreamError(
                                f"stream ended without message_stop after {events} event(s) "
                                f"and {time.monotonic() - t_stream:.0f}s (#1013)",
                                _stream_evidence(stream, events, time.monotonic() - t_stream))
                        msg = stream.get_final_message()
                        # And the message's own word: only `message_delta`
                        # sets `stop_reason`, so a proxy that framed the
                        # close with a synthetic delta and stop (a usage-only
                        # chunk after losing upstream) still hands back a
                        # message that says it never stopped (#1016 review).
                        if iterable and getattr(msg, "stop_reason", None) is None:
                            raise IncompleteStreamError(
                                f"stream closed with no stop_reason on the final message after "
                                f"{events} event(s) and {time.monotonic() - t_stream:.0f}s (#1013)",
                                {**_stream_evidence(stream, events, time.monotonic() - t_stream),
                                 "outcome": "stream closed with no stop_reason (#1013)"})
                        if details is not None:
                            _attach_output_tokens_details(msg, details)
                        box["result"] = msg
                except BaseException as exc:           # noqa: BLE001 - re-raised on the caller's side
                    box["error"] = exc

            worker = threading.Thread(target=_run, name=f"phase-call-{attempt}", daemon=True)
            worker.start()
            worker.join(budget)
            if worker.is_alive():
                # Best effort, off the caller's thread: closing may block on
                # the same lock the reader holds, and the caller must not.
                stream = holder.get("stream")
                if stream is not None:
                    threading.Thread(target=lambda stream=stream: getattr(stream, "close", lambda: None)(),
                                     daemon=True).start()
                raise RuntimeError(
                    f"phase call exceeded the {budget:.0f}s wall clock and was "
                    f"abandoned by the watchdog (#664); the blocked read is left "
                    f"on a daemon thread")
            if "error" in box:
                raise box["error"]
            return box["result"]
        except Exception as exc:                      # noqa: BLE001 - re-raised
            # Freeze metadata once, before snapshot/recorder work. A watchdog's
            # abandoned worker may still deliver events after this point.
            trace.response(getattr(exc, "response", None))
            stream_trace = trace.snapshot(exception=exc, provider_error_type=_declared_error_type(exc))
            transient = _transient(exc)
            # A watchdog abandonment is transient by definition: the point of
            # leaving a stalled call is to try again — and it is said, because
            # a silent retry made a stalled phase look like a slow one (#779).
            if not transient and "wall clock" in str(exc) and "#664" in str(exc):
                transient = True
                print(f"   attempt {attempt} abandoned by the watchdog after the wall clock"
                      + ("; retrying" if attempt < limit else "; giving up"))
            if isinstance(exc, IncompleteStreamError):
                # Bounded below MAX_ATTEMPTS: two clean early closes in one
                # call are a systemic problem, not noise, and a 15-minute
                # phase must not be billed five times over on it (#1016).
                incomplete += 1
                transient = incomplete <= INCOMPLETE_STREAM_ATTEMPTS
                evidence = {"attempt": attempt, "incomplete": incomplete,
                            "outcome": "stream ended without message_stop (#1013)", **exc.evidence}
            elif transient or holder.get("stream") is not None:
                # A transport error mid-stream (`RemoteProtocolError`, a
                # rate limit, a 5xx) abandons a billed request too (#1038
                # second pass): whatever the stream had delivered is read
                # off the SDK's snapshot the same way.
                stream = holder.get("stream")
                event_count = stream_trace["events"]
                evidence = {"attempt": attempt, "incomplete": incomplete,
                            "outcome": f"{'transport' if transient else 'stream'} error: {type(exc).__name__} (#1017)",
                            **(_stream_evidence(stream, event_count, time.monotonic() - t_call) if stream is not None
                               else {"events": None, "seconds": round(time.monotonic() - t_call, 1),
                                     "content_chars": 0, "content_sha256": None, "tail": "", "usage": None})}
            else:
                evidence = None
            if evidence is not None:
                # SDK errors can carry response metadata even if opening the
                # stream failed. Keep declared errors as well as successful HTTP
                # headers; neither establishes completion or final usage (#1849).
                evidence["stream_trace"] = stream_trace
                evidence["events"] = stream_trace["events"]
            if evidence is not None and on_incomplete is not None:
                # The caller keeps the evidence (#1017); a failure to
                # record it must not turn a transient into a fatal.
                try:
                    on_incomplete(evidence)
                except Exception as rec_exc:               # noqa: BLE001
                    print(f"   could not record the abandoned attempt: {rec_exc}")
                print(f"   attempt {attempt} {exc}"
                      + ("; retrying" if transient and attempt < limit else "; giving up"))
            if not transient or attempt == limit:
                raise
            last = exc
            # A rate limit is not the same shape of transient as a dropped
            # connection, and treating it as one loses runs. CBORG's limit is
            # *requests* — 20 per roughly ten minutes — so the whole 2+4+8+16s
            # ladder expires inside a single window and every attempt is spent
            # before the budget refills. 23 runs died this way in one sweep.
            # The error states when it resets; wait for that rather than guess.
            sleep(_rate_limit_pause(exc) or BACKOFF_BASE_SECONDS ** attempt)
    raise last  # unreachable; keeps type checkers honest


def _wall_clock_seconds() -> float:
    """Per-call wall-clock budget, env-overridable, malformed-safe.

    Malformed or empty D4D_PHASE_WALL_CLOCK_SECONDS falls back to the default
    rather than crashing the sweep at client construction (#665 review).
    """
    raw = os.environ.get("D4D_PHASE_WALL_CLOCK_SECONDS", "")
    try:
        value = float(raw)
        if value > 0:
            return value
    except ValueError:
        pass
    return 3600.0


#: One phase call may run this long in total before the watchdog aborts it.
#: Wall clock, not read-idle — see the watchdog comment in _call_with_retry.
#: Sized at 60 minutes. Under the four-phase derived-core regime (22c, n=90
#: calls) the longest completed call was 14.7 min (CM4AI `full`); the
#: generated-core regime saw 147 min (20b AI_READI `reconcile_core`, a real
#: completion) and 65 min, which this budget would have abandoned and
#: re-billed — the figure is right for the phases that exist now, not for
#: ones that no longer run. Observed hangs were 1-3 hours (#664).
PHASE_WALL_CLOCK_SECONDS = _wall_clock_seconds()

RATE_LIMIT_MAX_PAUSE = 15 * 60      # never sleep longer than this on one attempt
RATE_LIMIT_FALLBACK = 90            # limit hit, but no reset time stated


def _rate_limit_pause(exc: Exception, *, now: datetime | None = None) -> float | None:
    """Seconds to wait for a rate limit to clear, or None if not a rate limit.

    CBORG reports `Limit resets at: 2026-07-31 20:28:19 UTC` in the error body.
    Honouring that is the difference between a run that pauses and a run that
    dies: the reset can be ten minutes out, and the ordinary backoff ladder is
    thirty seconds long.
    """
    import anthropic          # imported here, as in `_transient`
    if not isinstance(exc, getattr(anthropic, "RateLimitError", ())):
        return None
    m = re.search(r"resets at:\s*([\d]{4}-[\d]{2}-[\d]{2}[ T][\d]{2}:[\d]{2}:[\d]{2})",
                  str(exc))
    if not m:
        return RATE_LIMIT_FALLBACK
    try:
        reset = datetime.strptime(m.group(1).replace("T", " "),
                                  "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
    except ValueError:
        return RATE_LIMIT_FALLBACK
    current = now or datetime.now(timezone.utc)
    # +2s so the request lands after the window turns over, not on the boundary.
    return max(1.0, min((reset - current).total_seconds() + 2, RATE_LIMIT_MAX_PAUSE))


def _carried_record_text(spec: RunSpec, path: Path) -> str:
    """Keep the bytes used by v3 inventory hashes, including existing CRLFs."""
    return (path.read_bytes().decode("utf-8") if spec.render_version >= 12
            else path.read_text(encoding="utf-8"))


def _append_regate(req, spec, report_text, contradictions):
    listing = yaml.safe_dump([{k: v for k, v in c.items() if k in ("kind", "slot", "record", "detail", "claim")}
                              for c in contradictions], sort_keys=False, allow_unicode=True)
    if spec.shared_generation_version:
        # The new complete regate suffix replaces the report suffix; old
        # renderers keep their historical duplicate layout.
        previous = req.messages[0]["content"].pop()
        if previous != {"type": "text", "text": phase_instruction("report", spec.render_version)}:
            raise ValueError("shared report-regate lost the expected report suffix")
    req.messages[0]["content"].extend([
        {"type": "text", "text": REGATE_HEADERS[0]
         + report_text},
        {"type": "text", "text": REGATE_HEADERS[1] + listing},
        {"type": "text", "text": phase_instruction("report_regate", spec.render_version)}])


def _regenerate_report(spec: RunSpec, client, settings: dict[str, Any],
                       usage: list[dict[str, Any]],
                       carry: dict[str, str], *, phase: str = "report_after_repair",
                       contradictions: list[dict[str, Any]] | None = None) -> bool:
    """Rewrite the reconciliation report against the records on disk (#604).

    Reads the records from disk rather than from `carry`: the point is that
    repair changed them, so the carried copies are precisely the stale ones.
    With `contradictions` (#929) the request also carries the report as it
    stands, the contradictions the checker found, and the re-check
    instruction; `phase` names the usage entry. Returns whether a report was
    written.
    """
    fresh = dict(carry)
    if spec.full_path.exists():
        fresh["Reconciled full record"] = _carried_record_text(spec, spec.full_path)
    if spec.core_path.exists():
        fresh["Completed core record"] = _carried_record_text(spec, spec.core_path)
    needed = {k: fresh[k] for k in PHASE_NEEDS["report"] if k in fresh}
    if len(needed) != len(PHASE_NEEDS["report"]):
        return False                # cannot rebuild it honestly; leave it
    req = build_phase(spec, "report", carry=needed)
    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    t0 = time.monotonic()
    if contradictions is not None:
        _append_regate(req, spec,
            spec.report_path.read_text(encoding='utf-8') if spec.report_path.exists() else '', contradictions)
    try:
        resp, call_id = _call_with_usage(
            spec, phase, 1, started, client,
            model=settings["name"], thinking=settings.get("thinking"), effort=settings.get("effort"),
            max_tokens=phase_max_tokens(spec, "report", settings["max_tokens"], model=settings["name"]),
            temperature=(settings["temperature"]
                         if settings["temperature_applies"] else None),
            system=req.system, messages=req.messages,
            on_incomplete=lambda info: _record_incomplete_stream(
                spec, phase, 1, started, info, usage,
                max_tokens=phase_max_tokens(spec, "report", settings["max_tokens"], model=settings["name"])))
    except UsageLedgerError:
        raise
    except Exception:                                          # noqa: BLE001
        return False                # a stale report is better than none
    call_usage = _append_usage(spec, usage, {"usage_id": call_id, "phase": phase, "attempt": 1, "started_at": started,
                  **_pending_source_review(spec, phase, resp),
                  "seconds": round(time.monotonic() - t0, 3),
                  "input_tokens": getattr(resp.usage, "input_tokens", None),
                  "output_tokens": getattr(resp.usage, "output_tokens", None),
                  "thinking_tokens": reasoning.thinking_tokens(resp),
                  "max_tokens": phase_max_tokens(spec, "report", settings["max_tokens"], model=settings["name"]),
                  "cache_read": getattr(resp.usage,
                                        "cache_read_input_tokens", None),
                  "cache_write": getattr(resp.usage,
                                         "cache_creation_input_tokens", None),
                  "stop_reason": getattr(resp, "stop_reason", None)})
    text = "".join(getattr(b, "text", "") for b in getattr(resp, "content", [])
                   if getattr(b, "type", None) == "text")
    # Keep the delivered bytes even when the report gate restores an older
    # report. The journal pins this raw response to its recorded usage ID.
    _snapshot(spec, f"{spec.project}_{phase}_response_{call_id}.txt", text,
              usage_id=call_id)
    _admit_source_response(spec, phase, text, getattr(resp, "stop_reason", None), call_usage, needed)
    cap = reasoning.capture(resp)
    reasoning.append(_reasoning_path(spec),
                     {"phase": phase, "label": spec.label, "project": spec.project,
                      "model": settings["name"], "attempt": 1,
                      **_reasoning_usage(spec, call_usage), **cap.to_dict()})
    if getattr(resp, "stop_reason", None) == "max_tokens":
        _refuse_unusable_source_review(spec, phase, "report output truncated at max_tokens", text, call_usage)
        return False                # a truncated report is not a report (#967)
    try:
        body = _extract(text, "md")
    except RuntimeError as exc:
        _refuse_unusable_source_review(spec, phase, str(exc), text, call_usage)
        return False
    spec.report_path.write_text(body, encoding="utf-8")
    require_source_reviews(spec, carry)
    return True


DISPOSITIONS_MISSING_DETAIL = ("the report has no `## Dispositions` table with "
    "`slot` and `disposition` columns; every slot the audit touched, changed or questioned needs a row")


def _gate_report(spec: RunSpec, client, settings: dict[str, Any],
                 usage: list[dict[str, Any]], carry: dict[str, str]) -> dict[str, Any]:
    """Check the report's claims against the records before the run completes,
    and regenerate it once with the contradictions named (#929, v8 step E).

    The check is `report_claims_block` — the same deterministic reading the
    record carries afterwards, so what the gate saw and what the record
    reports cannot disagree. One regeneration, never more: a report that
    still contradicts the records after being told so is recorded as such,
    and the gate reading (#684) counts it.
    """
    def reading():
        block = dict(report_claims_block(spec) or {})
        if spec.render_version >= 9:
            evidence = evidence_checks_block(spec, carry, report=True)
            block["evidence_assertions"] = evidence
            block["findings"] = list(block.get("findings") or []) + evidence["findings"]
        core_findings_count = len(block.get("findings") or [])
        audit_totals = report_audit_totals_block(spec, carry=carry)
        block["report_audit_totals"] = audit_totals
        block["_core_findings_count"] = core_findings_count
        block["findings"] = list(block.get("findings") or []) + list(audit_totals.get("findings") or [])
        return block

    before = reading()
    require_source_reviews(spec, carry, evidence=before.get("evidence_assertions"))
    from data_sheets_schema.usage_ledger import report_regate_attempted
    attempted = report_regate_attempted(spec)
    prior = None
    if spec.provenance_path.exists():
        try:
            record = yaml.safe_load(spec.provenance_path.read_text(encoding="utf-8")) or {}
            identity = record.get("run") or {}
            if (not _foreign_usage_identity(spec, identity, recorded=True)
                    and _same_usage_generation(spec, identity.get("generation_id"))):
                prior = record.get("report_gate")
        except yaml.YAMLError:
            pass
    previous, seen = prior, set()
    while isinstance(previous, dict) and id(previous) not in seen:
        seen.add(id(previous))
        attempted |= bool(previous.get("regeneration_attempted") or previous.get("regenerated"))
        previous = previous.get("prior")
    out: dict[str, Any] = {
        "checked": bool(before.get("checked")),
        "claims_checked_before": before.get("claims_checked"),
        "findings_before": len(before.get("findings") or []),
        # The regate is the one within-run step that rewrites the record
        # column — told a `both` row must name `full`, a model can flip
        # legitimate ones too — so the tally is kept from both sides
        # (#1139 review, S1); the record's block is the post-regate reading.
        "rows_by_record_before": before.get("rows_by_record"),
        "regenerated": False, "regeneration_attempted": attempted}
    if spec.render_version >= 9:
        out["evidence_assertions_before"] = before["evidence_assertions"]
        out["findings_include_evidence_assertions"] = True
    if "report_audit_totals" in before:
        out["report_audit_totals_before"] = before["report_audit_totals"]
        out["findings_include_report_audit_totals"] = True
    if not before.get("checked"):
        out["reason"] = before.get("reason")
        return out
    # The table the phase was asked for is itself a claim the gate checks:
    # a report without it reads no claim and would only be caught, as
    # blind, by the canary (#967). Its absence is regenerated like a
    # contradiction, once.
    contradictions = list(before.get("findings") or [])
    if not before.get("disposition_rows"):
        contradictions.append({"kind": "dispositions_table_missing",
                               "detail": DISPOSITIONS_MISSING_DETAIL})
        out["table_missing_before"] = True
    if not contradictions:
        return out
    # Once per run, not once per invocation: a resumed invocation whose
    # earlier pass already regenerated the report must not spend again
    # (#965). The prior gate is kept under `prior`.
    if attempted:
        out.update({"reason": "regenerated in a prior invocation; not repeated", "prior": prior,
                    "findings_after": out["findings_before"],
                    "remaining": (before.get("findings") or [])[:20]})
        return out
    from .usage_ledger import record_report_rejection
    record_report_rejection(spec, stage="report_gate_before",
        report_sha256=hashlib.sha256(spec.report_path.read_bytes() if spec.report_path.exists() else b"").hexdigest(),
        reading={**before, "findings": contradictions},
        reason="report claims or required dispositions rejected")
    as_written = spec.report_path.read_text(encoding="utf-8") if spec.report_path.exists() else ""
    _snapshot(spec, f"{spec.project}_report_before_regate.md", as_written)
    try:
        out["regenerated"] = _regenerate_report(spec, client, settings, usage, carry,
                                                phase="report_regate",
                                                contradictions=contradictions)
    except ContextNotAdmitted as refused:
        # Refused before dispatch (#5157): the report as written stands, as
        # for a regate that fails (#967), and the gate says why. Nothing was
        # admitted, so the one regeneration stays unspent.
        out.update({"regenerated": False, "regate_refused": refused.facts,
                    "reason": "the regate was not admitted before dispatch; the report as written was kept"})
    out["regeneration_attempted"] = report_regate_attempted(spec)
    after = reading()
    require_source_reviews(spec, carry, evidence=after.get("evidence_assertions"))
    worse = (out["regenerated"] and (
        (before.get("disposition_rows") and not after.get("disposition_rows"))
        or len(after.get("findings") or []) > len(before.get("findings") or [])
        or after.get("_core_findings_count", 0) > before.get("_core_findings_count", 0)))
    if out["regenerated"] and after.get("checked") and (
            worse or after.get("findings") or not after.get("disposition_rows")):
        record_report_rejection(spec, stage="report_gate_after",
            report_sha256=hashlib.sha256(spec.report_path.read_bytes() if spec.report_path.exists() else b"").hexdigest(),
            reading=after, reason="regenerated report rejected; original retained" if worse else
                "regenerated report retains contradictions or lacks dispositions")
    if worse:
        # A prose reply that drops the table, or a rewrite with more
        # contradictions than before, is not an improvement (#965/#967). The
        # report as written is restored and the gate says so.
        spec.report_path.write_text(as_written, encoding="utf-8")
        out["regenerated"] = False
        out["reason"] = ("the re-check answer was worse than the report as written "
                         "(table dropped or more contradictions); the report as written was kept")
        after = before
    out["claims_checked_after"] = after.get("claims_checked")
    out["findings_after"] = len(after.get("findings") or [])
    out["rows_by_record_after"] = after.get("rows_by_record")
    out["remaining"] = (after.get("findings") or [])[:20]
    if spec.render_version >= 9:
        out["evidence_assertions_after"] = after["evidence_assertions"]
    if "report_audit_totals" in after:
        out["report_audit_totals_after"] = after["report_audit_totals"]
    print(f"   report re-checked: {out['findings_before']} contradiction(s) before, "
          f"{out['findings_after']} after"
          + ("" if out["regenerated"] else " (report not regenerated)"))
    return out


def _dependents_of(carry_name: str, produced_by: tuple[str, ...]) -> set[str]:
    """Every phase downstream of a discarded artifact, to a fixed point (#601).

    Dropping only the phases that *directly* need the artifact was one level
    deep, and the graph is deeper:

        full -> reconcile_full -> "Reconciled full record" -> reconcile_core -> report

    `reconcile_core` and `report` need the *reconciled* full record, not the
    completed one, so neither named the discarded artifact and neither was
    invalidated. After `reconcile_full` re-ran and produced different bytes,
    both could stay in `done` and be skipped — shipping a core record and a
    reconciliation report reconciled against a full record that no longer
    exists.
    """
    # What each phase publishes into `carry`, mirroring the labelling at the
    # end of the phase loop. Derived from PHASE_ARTIFACT so a new phase is
    # covered without editing a second list.
    publishes = {}
    for phase, artifact in PHASE_ARTIFACT.items():
        label = {"full": "Completed full record",
                 "core": "Completed core record",
                 "report": "Reconciliation report"}.get(artifact)
        if phase == "reconcile_full":
            label = "Reconciled full record"
        if phase == "audit":
            label = "Audit findings"
        if label:
            publishes[phase] = label
    publishes.setdefault("audit", "Audit findings")

    stale = {carry_name}
    dependents: set[str] = set(produced_by)
    # What the producing phases themselves publish is stale too: a discarded
    # full record makes `reconcile_full` re-run, and everything that reads
    # its "Reconciled full record" must follow. Until #749 that edge was
    # masked by reconcile_core also reading the core carry.
    for phase in produced_by:
        if publishes.get(phase):
            stale.add(publishes[phase])
    changed = True
    while changed:
        changed = False
        for phase in PHASES:
            if phase in dependents:
                continue
            if stale & set(PHASE_NEEDS.get(phase, ())):
                dependents.add(phase)
                produced = publishes.get(phase)
                if produced and produced not in stale:
                    stale.add(produced)
                changed = True
    return dependents



#: How much of an unusable body to keep. The dropped-stream snapshot keeps a
#: tail because the head was already delivered; an unusable body is whole and
#: its *shape* is the question, so the head is what a reader needs — enough to
#: see what the model produced instead of the expected object.
UNUSABLE_HEAD_CHARS = 6000
#: On a receipt condition the receipt is the response's *last* document, so a
#: receipt-parse failure lives in the tail and a head-only snapshot shows a
#: reader none of the text that failed (#1104 review). When the marker is
#: present the snapshot keeps head and tail with the elision counted between
#: them; a record failure keeps the head, whose shape is the question.
UNUSABLE_TAIL_CHARS = 3000


def _record_unusable_response(spec: RunSpec, ph: str, attempt: int,
                              problem: str, text: str,
                              usage_row: dict[str, Any] | None) -> Path | None:
    """Leave a billed but rejected response on record (#1048).

    A dropped stream leaves `…_incomplete_attempt{N}_{n}.txt` (#1017); a
    *complete* response the parser refused left nothing at all, so CHORUS
    `2026-09-04f rep2` lost two full attempts of 40,093 and 54,886 output
    tokens whose text is simply gone. Both cost real money and both are the
    only evidence of what shape the model produced instead of the expected
    one — which is the question a reader asks after a retry.

    `text` must be the response as delivered — captured before a receipt
    condition's `split_receipt` rebinds the loop variable — so the header's
    length and hash describe a string that actually arrived.

    The accepted attempt is still what the record describes; this is
    recorder-only.
    """
    if not text:
        return None
    # The parser's own predicate, line-anchored (#740): a record value that
    # echoes the marker inline is not a receipt, and the snapshot must not
    # send the reader to a tail that is not one (#1104 round 3, finding 1).
    # The LAST marker line, as `split_receipt` takes it (#740): a marker
    # quoted on its own line inside a block scalar precedes the real one, and
    # a window anchored at the first would show the record's middle and
    # elide the whole receipt (#1111 round 4, finding 1).
    _hits = list(_RECEIPT_MARK_LINE.finditer(text))
    marker = _hits[-1] if _hits else None
    receipted = marker is not None and split_receipt(text)[1] is not None
    if receipted and len(text) > UNUSABLE_HEAD_CHARS + UNUSABLE_TAIL_CHARS:
        # The window starts at the marker, not at the end: every real receipt
        # in the corpus is longer than the tail bound (min 3,107 chars, median
        # 26,249), and the signal for a receipt-parse failure — prose instead
        # of YAML, a fence, no `chunks:` — is at the receipt's opening, so the
        # last 3,000 characters would be the least diagnostic slice (finding 2).
        start = max(UNUSABLE_HEAD_CHARS, marker.start())
        window = text[start:start + UNUSABLE_TAIL_CHARS]
        between = start - UNUSABLE_HEAD_CHARS
        after = len(text) - (start + len(window))
        at_marker = marker.start() >= UNUSABLE_HEAD_CHARS
        # Every seam is a `#` comment naming what it is, so no line break the
        # response did not contain is mistaken for content (finding 2).
        kept = (text[:UNUSABLE_HEAD_CHARS]
                + (f"\n# … {between} characters elided …\n" if between
                   else "\n# … (head and window are contiguous; the marker is inside the head) …\n")
                + window
                + (f"\n# … {after} characters elided after the window …\n" if after else ""))
        extent = (f"# first {UNUSABLE_HEAD_CHARS} characters as delivered, then "
                  f"{len(window)} characters "
                  + ("from the receipt marker on" if at_marker
                     else "continuing from the head (the marker is inside the head)")
                  + f"{f' ({between} elided between' if between else ' (nothing elided between'}"
                  f"{f', {after} after)' if after else ')'}; a receipt failure shows at "
                  "the receipt's opening, so the window "
                  + ("starts at the marker:\n" if at_marker else "keeps the text after the head:\n"))
    else:
        kept = text[:UNUSABLE_HEAD_CHARS]
        extent = (f"# first {UNUSABLE_HEAD_CHARS} characters as delivered"
                  f"{' (truncated here)' if len(text) > UNUSABLE_HEAD_CHARS else ''}:\n")
    body = (f"# unusable response — phase {ph}, attempt {attempt} (#1048)\n"
            f"# reason: {problem}\n"
            f"# response_chars: {len(text)}  "
            f"response_sha256: {hashlib.sha256(text.encode()).hexdigest()}\n"
            f"# output_tokens: {(usage_row or {}).get('output_tokens')}  "
            f"stop_reason: {(usage_row or {}).get('stop_reason')}\n"
            + extent + kept)
    return _snapshot(spec, f"{spec.project}_{ph}_unusable_attempt{attempt}.txt",
                     body, usage_id=(usage_row or {}).get("usage_id"))


def _record_incomplete_stream(spec: RunSpec, ph: str, attempt: int, started_at: str,
                              info: dict[str, Any], usage: list[dict[str, Any]],
                              max_tokens: int | None = None) -> None:
    """Leave a dropped stream on record (#1017): a bounded snapshot under
    `intermediate/` and an `api_usage` row for the abandoned attempt, so a
    phase that lost a connection is not indistinguishable from a slow one."""
    n = int(info.get("incomplete") or 1)
    outcome = info.get("outcome") or "stream ended without message_stop (#1013)"
    body = (f"# {outcome} — phase {ph}, attempt {attempt}, transport attempt {n} (#1017)\n"
            f"# events: {info.get('events')}  seconds: {info.get('seconds')}  "
            f"content_chars: {info.get('content_chars')}  content_sha256: {info.get('content_sha256')}\n"
            f"# usage snapshot: {info.get('usage')}\n"
            + (f"# stream trace: {json.dumps(info['stream_trace'], ensure_ascii=True)}\n"
               if "stream_trace" in info else "") +
            f"# last {INCOMPLETE_TAIL_CHARS} characters as delivered:\n" + (info.get("tail") or ""))
    # The abandoned row and its saved partial delivery have one identity.
    # Preserve the snapshot before appending that row, as before; it is not a
    # completed response and must not be synthesized into the completed ledger.
    usage_id = uuid.uuid4().hex
    path = _snapshot(spec, f"{spec.project}_{ph}_incomplete_attempt{attempt}_{n}.txt",
                     body, usage_id=usage_id)
    snap_usage = info.get("usage") or {}
    row = {"phase": ph, "attempt": attempt, "transport_attempt": n,
                  "usage_id": usage_id,
                  "run_identity": _usage_identity(spec),
                  # The retry ladder's own count (a rate limit before the cut
                  # advances it; the transport count does not).
                  "ladder_attempt": info.get("attempt"), "started_at": started_at,
                  "seconds": info.get("seconds"),
                  "outcome": info.get("outcome") or "stream ended without message_stop (#1013)",
                  "max_tokens": max_tokens,
                  "events": info.get("events"), "content_chars": info.get("content_chars"),
                  "content_sha256": info.get("content_sha256"),
                  # The accounting keys every consumer indexes, as the
                  # snapshot had them (message_start's usage, or nothing).
                  "input_tokens": snap_usage.get("input_tokens"),
                  "output_tokens": snap_usage.get("output_tokens"),
                  "cache_read": snap_usage.get("cache_read_input_tokens"),
                  "cache_write": snap_usage.get("cache_creation_input_tokens"),
                  "snapshot": str(path)}
    if "stream_trace" in info:
        row["stream_trace"] = info["stream_trace"]
    generation = _usage_generation(spec)
    if generation is not None:
        row["generation_id"] = generation
    usage.append(row)
    # Persisted at once (#1038 second pass): a run whose every retry fails
    # never reaches the record write, and the row would be lost with it.
    # Appended as the reasoning log is, ending a line an interrupted write left
    # open, so a resumed run's row never joins it (#2779, #2740).
    try:
        reasoning.append(_abandoned_ledger(spec), row)
    except OSError as exc:
        print(f"   could not persist the abandoned attempt: {exc}")


def _abandoned_ledger(spec: RunSpec) -> Path:
    from data_sheets_schema.usage_ledger import abandoned_journal_path
    return abandoned_journal_path(spec)


def _abandoned_rows(spec: RunSpec) -> list[dict[str, Any]]:
    """Every row of the abandoned-attempts journal, split on the newline the writer
    ends each row with and nothing else (#2720). The accounting gate reads it before
    every call and before publication and must not skip a charge it cannot read, so a
    line of this generation's that does not decode, parse or parse to an object is
    refused, naming it (#2779). The journal is kept across generations: a line that
    starts before this generation's boundary was written before it, so one that cannot
    be read is skipped; with no generation at all (no usage ledger) no line is this
    generation's (#2859, #2869). Main skipped only lines that failed to parse and
    refused the whole journal on an undecodable byte or deep nesting; those are skipped
    too before the boundary (#2872, #2885, #2890). The one exception is a legacy
    continuation (`accept_legacy`), which adopts earlier rows that carry no generation: a
    torn one among them is skipped, and the gate never covered those rows (#2883). A
    journal gone or shorter than when this generation began is refused (#2871)."""
    from data_sheets_schema.usage_ledger import abandoned_journal_offset
    path = _abandoned_ledger(spec)
    try:
        boundary = abandoned_journal_offset(spec)
        if not path.exists():
            if boundary:
                raise UsageLedgerError(f"cannot establish surviving abandoned attempts: {path} is gone, "
                                       f"though this generation began after {boundary} bytes of it")
            return []
        raw = path.read_bytes()
    except UsageLedgerError:
        raise                                        # already says what it could not establish (#2884)
    except OSError as exc:
        raise UsageLedgerError(f"cannot establish surviving abandoned attempts: {exc}") from exc
    return _abandoned_rows_bytes(raw, boundary, path)


def _abandoned_rows_bytes(raw, boundary, path):
    if boundary is None:
        boundary = len(raw)
    if boundary > len(raw):
        raise UsageLedgerError(f"cannot establish surviving abandoned attempts: {path} is shorter "
                               "than when this generation began")
    rows, start = [], 0
    for number, line in enumerate(raw.split(b"\n"), 1):
        own, start = start >= boundary, start + len(line) + 1
        if not line.strip():
            continue
        try:
            row = json.loads(line.decode("utf-8"))
        except (ValueError, RecursionError):
            row = None
        if isinstance(row, dict):
            rows.append(row)
        elif own:
            raise UsageLedgerError(f"cannot establish surviving abandoned attempts: {path}: line {number} "
                                   "is not a readable entry")
    return rows


def _unrecorded_abandoned(spec: RunSpec, prior: dict[str, Any]) -> bool:
    """Identified charge evidence not already preserved in this run's record."""
    return _unrecorded_abandoned_rows(spec, prior, _abandoned_rows(spec))


def _unrecorded_abandoned_rows(spec, prior, rows):
    recorded = prior.get("api_usage") or []
    generation = (prior.get("run") or {}).get("generation_id")
    superseded = ((prior.get("run") or {}).get("prior_generation_ids") or []) if generation else []
    for row in rows:
        if row.get("generation_id") is None or _foreign_usage_identity(spec, row.get("run_identity")):
            continue
        if row["generation_id"] in superseded:
            continue
        # Exact row equality also checks the counters. A matching ID with
        # different usage cannot establish that the surviving charge is saved.
        if row.get("generation_id") != generation or row not in recorded:
            return True
    return False


def _unrecorded_reasoning(spec: RunSpec, prior: dict[str, Any]) -> bool:
    """A completed response may leave only its reasoning log after a failure."""
    try:
        entries = reasoning.read(_reasoning_path(spec))
    except (OSError, ValueError) as exc:
        raise UsageLedgerError(f"cannot establish surviving reasoning usage: {exc}") from exc
    return _unrecorded_reasoning_entries(spec, prior, entries)


def _unrecorded_reasoning_entries(spec, prior, entries):
    recorded = prior.get("api_usage") or []
    generation = (prior.get("run") or {}).get("generation_id")
    superseded = ((prior.get("run") or {}).get("prior_generation_ids") or []) if generation else []
    for entry in entries:
        if not isinstance(entry, dict) or entry.get("generation_id") is None:
            continue
        if _foreign_usage_identity(spec, entry.get("run_identity") or entry):
            continue
        if entry["generation_id"] in superseded:
            continue
        uid = entry.get("usage_id")
        covered = (isinstance(uid, str) and bool(uid) and entry["generation_id"] == generation
                   and any(isinstance(row, dict) and row.get("usage_id") == uid
                           and row.get("phase") == entry.get("phase")
                           and row.get("output_tokens") == entry.get("output_tokens")
                           and row.get("stop_reason") == entry.get("stop_reason")
                           for row in recorded))
        if not covered:
            return True
    return False


def _require_surviving_accounting(spec: RunSpec, usage: list[dict] | None = None) -> list[dict]:
    """Prove every surviving response before another call or final publication."""
    generation = _usage_generation(spec)
    if generation is None:
        return list(usage or [])
    from data_sheets_schema import snapshot_store, usage_ledger
    _require_resolved_usage(spec)
    usage_ledger.require_matching_usage(spec, usage or [])
    recovered = merge_abandoned_rows(spec, merge_completed_rows(spec, list(usage or [])))
    proof = {"run": {**_usage_identity(spec), "generation_id": generation,
                     "prior_generation_ids": _prior_usage_generations(spec)},
             "api_usage": recovered}
    if _unrecorded_abandoned(spec, proof):
        raise UsageLedgerError("surviving abandoned attempts lack recovered accounting; restore their ledger")
    if _unrecorded_reasoning(spec, proof):
        raise UsageLedgerError("surviving reasoning lacks recovered accounting; restore its usage ledger")
    snapshot_store.require_accounted(spec, proof)
    return recovered


def merge_abandoned_rows(spec: RunSpec, usage: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Recover this generation's drops once; legacy rows use snapshot paths.

    RunSpec boundary: validated-caller

    RunSpec precondition: The guarded execute recovery path has validated this RunSpec and
    retained journal/ownership admission before merging abandoned accounting rows.
    """
    def key(row):
        uid = row.get("usage_id")
        return ("usage_id", uid) if isinstance(uid, str) and uid else ("snapshot", row.get("snapshot"))
    have = {key(u) for u in usage if u.get("snapshot")}
    for row in _abandoned_rows(spec):
        if (row.get("snapshot") and key(row) not in have
                and not _foreign_usage_identity(spec, row.get("run_identity"))
                and _same_usage_generation(spec, row.get("generation_id"))):
            usage.append(row)
            have.add(key(row))
    return usage


def _generate_phase(spec: RunSpec, ph: str, needed: dict[str, str], client,
                    settings: dict[str, Any], usage: list[dict[str, Any]]) -> str:
    """One model phase: build, call with retries, capture reasoning and usage,
    return the usable body. Split out of execute() so a derived phase can
    take the artifact path without a call (#694)."""
    req = build_phase(spec, ph, carry=needed)
    if ph == "audit" and spec.receipt_completion_version:
        from data_sheets_schema.receipt_completion import require_audit_carry
        require_audit_carry(spec, req)

    # A 200 whose body is unusable is not a permanent failure, and treating
    # it as one is expensive. A live CHORUS run returned the whole of
    # `**Phase 2 — Core record.**` for phase 2 — stop_reason `end_turn`,
    # nine tokens of reasoning, no record — and killed a run whose phase 1
    # had already spent ~16k reasoning tokens. `_call_with_retry` cannot see
    # this: at the transport layer the call succeeded. So the *usability* of
    # the body is retried here, on the same budget, and only a phase that
    # fails every attempt takes the run down with it.
    for attempt in range(1, MAX_ATTEMPTS + 1):
        # Stamped per attempt so telemetry can reconstruct wall time; file
        # mtimes only date the artifact a phase wrote, not the attempts
        # that failed on the way there.
        attempt_started = datetime.now(timezone.utc).isoformat(
            timespec="seconds")
        attempt_t0 = time.monotonic()
        resp, call_id = _call_with_usage(
            spec, ph, attempt, attempt_started, client,
            model=settings["name"], thinking=settings.get("thinking"), effort=settings.get("effort"),
            max_tokens=phase_max_tokens(spec, ph, settings["max_tokens"], model=settings["name"]),
            temperature=settings["temperature"],
            system=req.system,
            messages=req.messages,
            on_incomplete=lambda info, _ph=ph, _at=attempt, _st=attempt_started:
                _record_incomplete_stream(spec, _ph, _at, _st, info, usage,
                                          max_tokens=phase_max_tokens(spec, _ph, settings["max_tokens"], model=settings["name"])))

        # Durable before reasoning, parsing, snapshots or progress writes:
        # any of those can fail after the completed call was already billed.
        call_usage = _append_usage(spec, usage, {
            **_pending_source_review(spec, ph, resp),
            "usage_id": call_id,
            "phase": ph,
            "attempt": attempt,
            "started_at": attempt_started,
            "seconds": round(time.monotonic() - attempt_t0, 3),
            "input_tokens": getattr(resp.usage, "input_tokens", None),
            "output_tokens": getattr(resp.usage, "output_tokens", None),
            "thinking_tokens": reasoning.thinking_tokens(resp),
            "cache_read": getattr(resp.usage, "cache_read_input_tokens", None),
            "cache_write": getattr(resp.usage, "cache_creation_input_tokens", None),
            "max_tokens": phase_max_tokens(spec, ph, settings["max_tokens"], model=settings["name"]),
            "stop_reason": getattr(resp, "stop_reason", None),
        })

        text = "".join(b.text for b in resp.content
                       if getattr(b, "type", "") == "text")
        _admit_source_response(spec, ph, text, getattr(resp, "stop_reason", None), call_usage, needed)
        # Preserve the entire delivered body before split_receipt (#1048).
        response_text = text
        if ph == "full" and spec.receipt_completion_version:
            from data_sheets_schema.receipt_completion import remember_exchange
            remember_exchange(spec, req, response_text, call_id)
        if ph == "full" and spec.condition in RECEIPT_CONDITIONS:
            # Re-addressing can refuse after a billed response was delivered.
            # Keep the complete body, linked to its call and generation, first.
            _snapshot(spec, f"{spec.project}_{ph}_response_{call_id}.txt", text,
                      usage_id=call_id)
        cap = reasoning.capture(resp)
        reasoning.append(_reasoning_path(spec),
                         {"phase": ph, "label": spec.label,
                          "project": spec.project, "model": settings["name"],
                          "attempt": attempt, **_reasoning_usage(spec, call_usage), **cap.to_dict()})

        # A truncated record is worse than none: it validates as broken YAML
        # or, worse, as a shorter valid record. Never write it — but a
        # ceiling that one attempt overran is not a fact about the phase, so
        # this is retried too rather than ending the run outright.
        truncated = getattr(resp, "stop_reason", None) == "max_tokens"
        problem = (f"hit max_tokens ({phase_max_tokens(spec, ph, settings['max_tokens'], model=settings['name'])}); output "
                   f"truncated" if truncated else None)
        if not truncated:
            try:
                receipt_text = None
                full_text = text
                if ph == "full" and spec.condition in RECEIPT_CONDITIONS:
                    # The receipt is the phase's second document (#710). A
                    # response without it is unusable — the record alone is
                    # not what this condition asks for — and is retried like
                    # any other unusable body.
                    text, receipt_text = split_receipt(text)
                    if receipt_text is None:
                        raise RuntimeError(f"response carries no `{RECEIPT_MARK}` document")
                body = _extract(
                    text, "json" if ph == "audit" else
                    ("md" if ph == "report" else "yaml"),
                    *PHASE_SCHEMA.get(ph, (FULL_SCHEMA_PATH, "Dataset")))
                if receipt_text is not None:
                    receipt_body = _extract_receipt(receipt_text)
                    receipt_body, _ = _readdress_receipt(
                        spec, req, full_text, body, receipt_body, client, settings, usage)
                    rp = _receipt_path(spec)
                    rp.parent.mkdir(parents=True, exist_ok=True)
                    rp.write_text(receipt_body, encoding="utf-8")
                    _snapshot(spec, f"{spec.project}_coverage_receipt.yaml", receipt_body)
                break
            except RuntimeError as exc:
                problem = str(exc)
        _refuse_unusable_source_review(spec, ph, problem, response_text, call_usage)
        # Before the retry, and before the last-attempt raise: the final
        # attempt's body is evidence too, and raising without it loses the
        # one that actually ended the run (#1048).
        # Retain this delivery's row. Re-addressing can append another billed
        # row before failing; the last row then belongs to a different call.
        own_row = call_usage
        kept = _record_unusable_response(spec, ph, attempt, problem, response_text, own_row)
        if kept is not None and own_row is not None:
            # A distinct key, never `outcome` (#1048 review). `outcome` is
            # #1017's marker for an *abandoned* attempt, and run_telemetry
            # branches on its presence: it drops such rows from wall time
            # (their seconds nest inside a completed attempt's) and skips
            # them in the positional reasoning-log join. A completed, billed
            # attempt is neither — its seconds are disjoint and it wrote a
            # reasoning entry — so marking it `outcome` halved CHORUS 04f
            # rep2's wall time and handed the accepted attempt the first
            # attempt's reasoning estimate. The basename, not #1017's
            # `str(path)` under `snapshot`: `merge_abandoned_rows` dedups on
            # `snapshot`, and these rows are not abandoned attempts to merge
            # from that ledger. The snapshot and completed-usage ledger both
            # survive a MAX_ATTEMPTS raise before final provenance (#656).
            own_row["unusable_reason"] = (problem.splitlines() or [""])[0][:120]
            own_row["unusable_snapshot"] = kept.name
            _persist_usage(spec, own_row)
        if attempt == MAX_ATTEMPTS:
            raise RuntimeError(
                f"phase {ph!r} produced no usable output in "
                f"{MAX_ATTEMPTS} attempts. Last problem: {problem}")
        print(f"   phase {ph} attempt {attempt} unusable "
              f"({problem.splitlines()[0][:70]}); retrying"
              + (f" · kept {kept.name}" if kept else ""))
        time.sleep(BACKOFF_BASE_SECONDS ** attempt)
    return body


def _refuse_shared_no_resume(spec, resume):
    if spec.shared_generation_version and not resume:
        from .latch_journal import _legacy_evidence, _fresh_location
        residue = _legacy_evidence(spec)
        if residue:
            raise UsageLedgerError("shared generation cannot reuse spent outputs with no-resume; "
                                   + _fresh_location(spec) + "; files: " + ", ".join(residue))


def _prelock_checks(specs, *, resume=True, selection_check=None, prepare=None):
    """Keep existing authority refusals ahead of D69 at every lock entry.

    The batch supplies its additional cross-run authority check. All checks
    are read-only with respect to run outputs. An optional preparation builds
    the client only after legacy refusal, then D69 is repeated immediately
    before acquisition: preparation cannot make a previously checked namespace
    safe to write without another inventory.
    """
    from .latch_journal import refuse_legacy_execution
    specs = tuple(specs)
    if selection_check is not None:
        selection_check()
    for spec in specs:
        if getattr(spec, 'shared_generation_version', 0):
            from .shared_generation import assert_current
            from .output_ownership import require_selected_resume_owner
            assert_current(spec)
            require_selected_resume_owner(spec, resume=resume)
    if prepare is not None:
        for spec in specs:
            refuse_legacy_execution(spec)
        result = prepare()
    else:
        result = None
    for spec in specs:
        refuse_legacy_execution(spec)
    return result


def execute(spec: RunSpec, *, dry_run: bool = False, resume: bool = True,
            client=None, expect_journal_head_sha256: str | None = None) -> dict[str, Any]:
    """Run the phases, writing each artifact as it completes.

    ``resume`` skips phases whose artifact already exists, so a run that failed
    at phase 5 costs one call to finish rather than six. Set it False to force
    a clean regeneration. An existing journal requires its head from the prior
    launch/monitor record as ``expect_journal_head_sha256``, even on a fresh
    generation request. Start/stop heads are printed to stderr for that record.

    RunSpec boundary: guarded
    """
    if getattr(spec, "native_shared_generation_version", 0) or spec.render_version == 26:
        raise ValueError("native shared generation requires its separate native execution registration")
    if spec.condition == "tuned":
        raise ValueError("tuned is retired for execution (D67); historical records remain readable")
    if spec._replay_only:
        raise ValueError("historical prompt replay cannot execute; construct a new validated RunSpec")
    if dry_run:
        return plan(spec)
    if spec.render_version in (24,):  # membership is also derived by the execution-policy audit
        raise ValueError("renderer 24 is offline only; receipt execution requires a separately "
                         "registered condition, coverage policy and measured canaries")
    if spec.render_version in (19, 20, 21, 22, 23):
        raise ValueError(f"renderer {spec.render_version} requires a separately registered audit continuation; "
                         "generation execution is not supported")
    if spec.native_source_attribution_version:
        raise ValueError("native source attribution is offline-only; execution requires reviewed controller integration")

    # Historical/offline refusals precede newer fields; executable specs still
    # require their construction binding before main's pre-lock sequence.
    _require_registered_input_spellings(spec)
    _term_conformance_metadata(spec)
    from .latch_journal import guarded_launch, require_launch_head
    def prepare():
        _refuse_shared_no_resume(spec, resume)
        require_launch_head(spec, expect_journal_head_sha256)
        return _startup_checks(spec, client)
    _, client = _prelock_checks((spec,), resume=resume, prepare=prepare)
    with guarded_launch(spec, expect_journal_head_sha256, _exclusive_run):
        if getattr(spec, 'shared_generation_version', 0):
            # Another sequential writer may have changed ownership while we waited.
            from .output_ownership import require_selected_resume_owner
            require_selected_resume_owner(spec, resume=resume)
        if resume:
            _restore_resume_date(spec)
        result = _execute(spec, resume=resume, client=client)
        if spec.shared_generation_version == 2 and not result.get('validation_problems'):
            from .source_heading_completed import publish_completed
            result['routing_completed_capture'] = publish_completed(spec)
        return result


def _restore_resume_date(spec: RunSpec) -> None:
    """Restore only an implicit clock substitution, never a caller's choice."""
    if spec._automatic_run_date is None or spec.run_date != spec._automatic_run_date:
        return
    from data_sheets_schema import usage_ledger as ledger
    pins = ledger.recorded_inputs(spec) or {}
    instruction = pins.get("instruction") or {}
    if not isinstance(instruction, dict):
        raise UsageLedgerError("invalid saved instruction identity for automatic run date recovery")
    recorded = instruction.get("spec") or {}
    if not recorded and spec.provenance_path.is_file():
        try:
            record = yaml.safe_load(spec.provenance_path.read_text(encoding="utf-8"))
        except (OSError, ValueError, yaml.YAMLError):
            record = None  # ordinary recovery reports missing or invalid evidence
        if isinstance(record, dict) and ledger.record_matches(spec, record.get("run")):
            recorded = ((record.get("prompts") or {}).get("request") or {}).get("spec") or {}
    if not isinstance(recorded, dict):
        raise UsageLedgerError("invalid saved render spec for automatic run date recovery")
    previous = recorded.get("run_date")
    if previous is None:
        return  # no evidence: the ordinary instruction pin must still match
    if not isinstance(previous, str) or not previous:
        raise UsageLedgerError("invalid recorded automatic run date")
    if previous != spec.run_date:
        spec.run_date = previous
        # Batch plans resolve the prompt before execution. That cached clock
        # substitution is not the instruction consumed by the saved phases.
        spec.__dict__.pop("instruction", None)


def _require_recorded_inputs(spec: RunSpec, record: dict[str, Any]) -> None:
    """Match portable provenance to selected inputs before any resume (#1402)."""
    inputs = record.get("inputs") or {}
    current = spec.input_identity()
    entries = {"bundle": {"path": inputs.get("bundle_path"),
                           "sha256": inputs.get("bundle_sha256"),
                           "md5": inputs.get("bundle_md5")},
               "source_manifest": inputs.get("source_manifest"),
               "chunks": inputs.get("chunks")}
    for name, recorded in entries.items():
        selected = current[name] or {}
        required = (name == "bundle" or name == "source_manifest"
                    or spec.condition in RECEIPT_CONDITIONS)
        if name not in inputs and name != "bundle":
            if required:
                raise UsageLedgerError(f"no recorded generation input identity for {name}; restore its "
                                       "input evidence or use --no-resume for an explicit new generation")
            continue
        recorded = recorded if isinstance(recorded, dict) else {}
        path = recorded.get("path")
        if required and selected and not any(recorded.get(key) for key in ("sha256", "md5")):
            raise UsageLedgerError(f"no recorded generation input hash for {name}; restore its "
                                   "input evidence or use --no-resume for an explicit new generation")
        if path:
            changed = (named := provenance.recorded_input_path(path)) is None or str(named.resolve()) != selected.get("path")
            for algorithm in ("sha256", "md5"):
                expected = recorded.get(algorithm)
                if expected:
                    file = Path(selected.get("path") or "")
                    observed = (hashlib.new(algorithm, file.read_bytes()).hexdigest()
                                if file.is_file() else None)
                    changed |= observed != expected
        else:
            # Missing historical chunk attestations do not prove that a
            # non-receipted procedure read any chunks at all.
            changed = bool(selected) if name == "source_manifest" else False
        if changed:
            raise UsageLedgerError(f"generation input identity changed for {name}; restore the "
                                   "recorded inputs or use --no-resume for an explicit new generation")
    # The instrument (#1460): a record that names its digest — every record
    # since #426 — and its profile must be resumed under the same ones.
    schema_block = record.get("schema") or {}
    recorded_digest = schema_block.get("digest_md5")
    # A record without a digest carries no instrument evidence of its own;
    # `_execute` then requires the pinned identity to carry one (#1519).
    if recorded_digest and recorded_digest != current["profile"]["digest_md5"]:
        raise UsageLedgerError("generation instrument changed: the record's schema digest "
                               f"{recorded_digest} is not this run's {current['profile']['digest_md5']} "
                               f"(profile {current['profile']['name']}); restore the recorded "
                               "profile and schema or use --no-resume for an explicit new generation")
    recorded_profile = schema_block.get("profile")
    if recorded_profile and recorded_profile != current["profile"]["name"]:
        raise UsageLedgerError(f"generation profile changed: the record was made under {recorded_profile}, "
                               f"this run resolves {current['profile']['name']}; restore it or use "
                               "--no-resume for an explicit new generation")
    instruction = ((record.get("prompts") or {}).get("request") or {}).get("sha256")
    if instruction is not None and instruction != current["instruction"]["sha256"]:
        raise UsageLedgerError("generation instruction identity changed; restore the recorded renderer "
                               "and instruction or use --no-resume for an explicit new generation")


@dataclass(frozen=True)
class _ResumeRecordContext:
    raw: bytes | None = None
    parsed: Any = None
    prior_matches: bool = False
    prior_identifier: Any = None
    foreign_prior: bool = False
    foreign_identifier: Any = None


def _read_resume_record(spec: RunSpec, *, generation, progress) -> _ResumeRecordContext:
    """Recognize prior inputs; this does not establish completed acceptance."""
    if not spec.provenance_path.exists():
        return _ResumeRecordContext()
    raw = spec.provenance_path.read_bytes()
    prior_matches = foreign_prior = False
    identifier = None
    try:
        prior = yaml.safe_load(raw.decode('utf-8')) or {}
        identity = prior.get("run") if isinstance(prior, dict) else None
        foreign_prior = _foreign_usage_identity(spec, identity, recorded=True)
        identifier = identity.get("generation_id") if isinstance(identity, dict) else None
        prior_matches = _usage_record_matches(spec, identity) and _same_usage_generation(spec, identifier)
        if (prior_matches and generation is not None and identifier is None
                and prior.get("record_mode") == "reconstructed"):
            # Generic backfill cannot supersede observed generation-bound inputs.
            from data_sheets_schema.usage_ledger import recorded_inputs
            if _generation_bound_inputs_observed(
                    spec, progress, generation, recorded_inputs(spec), spec.input_identity()):
                prior_matches = False
        if prior_matches:
            _require_recorded_inputs(spec, prior)
    except yaml.YAMLError:
        # Preserve the old flags but not an unverified record or its usage seed.
        prior = None
    return _ResumeRecordContext(raw, prior, prior_matches,
        None if foreign_prior else identifier, foreign_prior,
        identifier if foreign_prior else None)


def _require_same_resume_record(spec: RunSpec, context: _ResumeRecordContext) -> None:
    if spec.provenance_path.read_bytes() != context.raw:
        raise UsageLedgerError("completed provenance changed after resume authority was captured")


def _thinking_basis(settings: dict) -> str:
    """The provenance sentence for `model.thinking_requested`."""
    return (
        ("set on every generation-phase request (full, audit, reconcile, "
         "report, repair, regate, readdress); on this model family adaptive "
         "thinking is also the default when the parameter is omitted, so the "
         "request states the regime rather than changing it, and a phase "
         "returning no thinking block is a legal adaptive outcome, not a "
         "deviation. The judging paths (merge, agreement, evidence_score, "
         "form_defects) send no parameter and are not covered by this line"
         # A display is a request parameter, not the default the sentence
         # above describes (#5043 review): the condition chose it.
         + (f". The request also sets display: {settings['thinking']['display']}, which "
            "is not the omitted-parameter default; this condition declares it (#5043)"
            if (settings.get("thinking") or {}).get("display") else ""))
        if settings.get("thinking") else
        settings.get("thinking_note", "not requested"))


def _startup_checks(spec, client):
    """Read-only checks: a failed startup must leave no lock or run file."""
    from data_sheets_schema.schema_sync import (
        STALE, UNCHECKED_ADVICE, blocking, check as _schema_check, rebuild_advice)
    stale = blocking(_schema_check(profile=spec.profile_obj))     # this run's instrument (#1463)
    if stale:
        def detail(rows):
            return "; ".join(f"{r['class']}: {r.get('reason', r['status'])}" for r in rows)
        # A check that could not run blocks as a stale schema does, but is not one:
        # regenerating would change nothing (#2738).
        not_built = [r for r in stale if r["status"] == STALE]
        unchecked = [r for r in stale if r["status"] != STALE]
        causes = []
        if not_built:
            causes.append(
                "the merged schema is not built from the current source, so this "
                f"run would record a digest for a schema that does not exist — "
                f"{detail(not_built)}. Rebuild with {rebuild_advice(not_built)}, review the "
                "diff and commit it")
        if unchecked:
            causes.append(
                "the schema sync check could not run, so this run cannot establish "
                "that the digest it would record describes the current source — "
                f"{detail(unchecked)}. To continue, {UNCHECKED_ADVICE}")
        raise RuntimeError("; ".join(causes) + ", or check with `d4d schema check-digest`.")

    settings = _model_settings(spec.condition)
    spec.bind_api_header_values(settings)
    if spec.shared_generation_version:
        from .shared_generation import preflight as shared_preflight
        shared_preflight(spec, settings)
    client = client or _client()
    if spec.shared_generation_version:
        from .shared_generation import require_client
        require_client(spec, client)
    return settings, client


def _execute(spec: RunSpec, *, resume: bool, client) -> dict[str, Any]:
    """Execute while holding exclusive access to this run's output files."""
    if spec.render_version in (24,):
        raise ValueError("renderer 24 is offline only; receipt execution requires a separately "
                         "registered condition, coverage policy and measured canaries")
    if spec.render_version in (19, 20, 21, 22, 23):
        raise ValueError(f"renderer {spec.render_version} requires a separately registered audit continuation; "
                         "generation execution is not supported")
    if spec.native_source_attribution_version:
        raise ValueError("native source attribution is offline-only; execution requires reviewed controller integration")

    # Before recovery can rewrite a ledger or settle a saved delivery. A
    # missing journal on spent work is not permission to adopt edited state.
    from . import latch_journal
    latch_journal.check(spec, spending=resume, startup=True)

    # Before a token is spent. The digest this run is about to send, the schema
    # it validates against and the identity slots its pair check uses all come
    # from the *merged* schemas, which are generated artifacts — so a module
    # edited without regenerating makes every record in the arm attest to a
    # schema this repository no longer holds, invisibly, because the record
    # correctly hashes the file it actually read.
    #
    # Fatal, unlike every other check here. Bundle drift, pair divergence,
    # report claims and grounding all describe a record that remains usable
    # evidence; this corrupts the run's central input, and there would be
    # nothing to preserve by continuing.
    _rewrites: list[dict[str, Any]] = []
    _rewrite_token = _REWRITE_LOG.set(_rewrites)
    from data_sheets_schema.provenance import build_record, record_path_for
    # Recheck the instrument/configuration after waiting for physical locks.
    # The earlier check keeps ordinary startup failures free of run writes;
    # this one prevents a pre-lock result from masking subsequent input drift.
    settings, client = _startup_checks(spec, client)
    _refuse_shared_no_resume(spec, resume)
    usage: list[dict[str, Any]] = []
    fresh_generation = not resume
    generation = _usage_generation(spec) if resume else _prepare_usage(spec, resume=False)
    progress = None
    completed_context = None
    completed_record = None
    if resume and spec.shared_generation_version:
        progress = _load_progress(spec)
        if (isinstance(progress, dict) and ('completed' not in progress
                or type(progress['completed']) is list and not progress['completed'])):
            candidate = _read_resume_record(spec, generation=generation, progress=progress)
            if (candidate.prior_matches and candidate.parsed is not None
                    and type(generation) is str and generation
                    and candidate.prior_identifier == generation):
                completed_context = candidate
                completed_record = candidate.parsed
    if resume:
        if spec.shared_generation_version:
            from .receipt_completion import recover_delivered as recover_receipt_delivery
            from .typed_audit_runtime import recover_delivered as recover_audit_delivery
            recover_receipt_delivery(spec)
            recover_audit_delivery(spec, record=completed_record)
        _require_resolved_usage(spec)
        from data_sheets_schema.usage_ledger import evidence_refusal
        refusal = evidence_refusal(spec)
        if refusal is not None:
            # Before artifact drift can invalidate paid phases (#1820).
            _assert_evidence_clean(refusal["reading"], refusal["stage"])
        from data_sheets_schema.usage_ledger import require_removal_repair_admission
        require_removal_repair_admission(spec)
        from data_sheets_schema.usage_ledger import require_source_review_admission
        require_source_review_admission(spec)
    if progress is None:
        progress = _load_progress(spec) if resume else {}
    validator_refresh = _validator_refresh_resume(spec, progress) if resume else None
    if resume and spec.receipt_completion_version:
        from data_sheets_schema.receipt_completion import resume_guard
        resume_guard(spec, progress)
    if resume and spec.shared_generation_version:
        from .typed_audit_runtime import resume_guard as shared_resume_guard
        shared_resume_guard(spec, progress, record=completed_record)
    skipped: list[str] = []
    carry: dict[str, str] = {}

    # Seed the accounting from a prior pass (#362). A completed-but-invalid
    # run keeps its resume state so a re-run can repair it (#361) — but this
    # invocation rebuilds the provenance record, and starting `usage` empty
    # would replace six phases of real token accounting with only the calls
    # this invocation makes. Every billed call stays on the record. Gated on
    # the progress file too: without resume state this is a from-scratch
    # regeneration, and a dead run's accounting does not belong on it.
    prior_repair: list[dict[str, Any]] = []
    prior_matches = False
    prior_identifier = None
    prior_record: dict[str, Any] = {}
    foreign_prior = False
    foreign_identifier = None
    if resume:
        if completed_context is not None:
            _require_same_resume_record(spec, completed_context)
        context = completed_context or _read_resume_record(spec, generation=generation, progress=progress)
        prior_matches = context.prior_matches
        prior_identifier = context.prior_identifier
        foreign_prior = context.foreign_prior
        foreign_identifier = context.foreign_identifier
        if prior_matches and context.parsed is not None:
            prior_record = context.parsed
        if prior_matches and context.parsed is not None and _progress_path(spec).exists():
            usage.extend(prior_record.get("api_usage") or [])
            # Only this generation's repair history belongs here (#366, #1291).
            prior_repair = list(prior_record.get("repair") or [])
        if validator_refresh is not None:
            prior_repair = list(validator_refresh["checkpoint"]["repair"])

    if resume:
        merge_completed_rows(spec, usage)
        if spec.removal_repair_version:
            from data_sheets_schema.usage_ledger import removal_repair_attempted, accepted_removal_outcome
            if removal_repair_attempted(spec):
                from data_sheets_schema.removal_repair import completion_check
                accepted = accepted_removal_outcome(spec)
                checked = completion_check(spec, record=prior_record or None,
                                           expected_outputs=accepted.get("output_pins", {}))
                _assert_evidence_clean(checked, "report", spec=spec)

    # Resume from an explicit progress file rather than inferring from
    # artifacts. A `full` record on disk may be pre- or post-reconciliation and
    # nothing in the file distinguishes them, so guessing would silently skip
    # reconciliation or redo it.
    foreign_progress = (_foreign_usage_identity(spec, progress.get("run_identity"))
                        or progress.get("label") not in (None, spec.label)
                        or (foreign_prior and not progress.get("run_identity")
                            and progress.get("generation_id") in (None, foreign_identifier)))
    if foreign_progress or not _same_usage_generation(spec, progress.get("generation_id")):
        progress = {}
    from data_sheets_schema.usage_ledger import _identity_differs, identity_refusal
    if progress.get("input_identity") is not None and _identity_differs(progress["input_identity"], spec.input_identity()):
        raise UsageLedgerError(identity_refusal(progress["input_identity"], "since saved progress"))
    done = set(progress.get("completed", []))
    if done and progress.get("input_identity") is None and not prior_record:
        from data_sheets_schema.usage_ledger import recorded_inputs
        if recorded_inputs(spec) is None:
            raise UsageLedgerError("saved phases have no recorded generation input identity; restore "
                                   "their input evidence or use --no-resume for an explicit new generation")
    if done and not ((prior_record.get("schema") or {}).get("digest_md5") if prior_record else None):
        # A pin made before the instrument was part of the identity says
        # nothing about it; without a record attesting the digest, the
        # finished phases' instrument is unknown and they are not continued
        # under whatever this run resolved (#1519).
        from data_sheets_schema.usage_ledger import recorded_inputs
        sources = (progress.get("input_identity"), recorded_inputs(spec))   # each on its own (#1559)
        if not any(isinstance(s, dict) and "profile" in s for s in sources):
            raise UsageLedgerError("saved phases carry no instrument identity (profile and schema digest) and "
                                   "no record attests one; use --no-resume for an explicit new generation")
    if done:
        from data_sheets_schema.usage_ledger import recorded_inputs
        evidence = progress.get("input_identity") or recorded_inputs(spec) or {}
        recorded_instruction = ((prior_record.get("prompts") or {}).get("request") or {}).get("sha256")
        if not evidence.get("instruction") and not recorded_instruction:
            raise UsageLedgerError("saved phases have no recorded instruction identity; restore their "
                                   "instruction evidence or use --no-resume for an explicit new generation")
    if generation is None and _unrecorded_abandoned(spec, prior_record):
        raise UsageLedgerError("identified abandoned charges survive but their usage ledger is missing; "
                               "restore the ledger before resuming")
    if generation is None and _unrecorded_reasoning(spec, prior_record):
        raise UsageLedgerError("identified reasoning survives but its usage ledger is missing; "
                               "restore the ledger before resuming")
    from data_sheets_schema import snapshot_store
    if resume:
        # Partial deliveries are owned by real abandoned rows, not completed
        # charges. An unfinished run may have no provenance record yet.
        accounting_proof = {**prior_record, "api_usage": merge_abandoned_rows(
            spec, list(prior_record.get("api_usage") or []))}
        snapshot_store.require_accounted(spec, accounting_proof)
        if generation is not None:
            _require_surviving_accounting(spec, prior_record.get("api_usage") or [])
    # A *finished* run has no progress file — success deletes it — so resuming
    # found nothing and re-ran all six phases of work already paid for. The
    # artifacts on disk are the durable record of what completed; the progress
    # file only adds the phases that leave no artifact of their own.
    # Completion is inferred from the *provenance record*, never from artifacts
    # alone. Three files on disk say nothing about who wrote them: with a flat
    # `out_dir` the paths carry no label at all, so a new label would adopt an
    # older run's outputs and restamp them as its own. Even for a legitimate
    # same-label resume, continuing here rebuilds the record from the current
    # bundle and writes `api_usage: []` over six phases of real token
    # accounting — destroying the measurement the sweep exists to collect.
    #
    # So a run already carrying provenance that matches this spec, and whose
    # artifact hashes still verify, is returned exactly as it was found.
    if (resume and not done and prior_matches and spec.provenance_path.exists()
            and all(_artifact_path(spec, a).exists()
                    for a in ("full", "core", "report"))):
        from data_sheets_schema.runs import check_provenance
        if completed_context is not None:
            _require_same_resume_record(spec, completed_context)
        prior = check_provenance(spec.method, spec.label, spec.project,
                                 record=spec.provenance_path)
        if completed_context is not None:
            _require_same_resume_record(spec, completed_context)
        if prior["ok"]:
            existing = (completed_record if completed_context is not None else yaml.safe_load(
                spec.provenance_path.read_text(encoding="utf-8")) or {})
            snapshot_store.require_completed_accounted(spec, existing)
            if _unrecorded_abandoned(spec, existing):
                raise UsageLedgerError("surviving abandoned charges are absent from completed accounting; "
                                       "restore their progress and accounting before resuming")
            if _unrecorded_reasoning(spec, existing):
                raise UsageLedgerError("surviving reasoning usage is absent from completed accounting; "
                                       "restore its progress and accounting before resuming")
            if not foreign_progress and not spec.term_conformance_version:
                _progress_path(spec).unlink(missing_ok=True)
            # Re-validate rather than report a clean bill nobody checked.
            # Returning `[]` here asserted "no problems" about records this call
            # never looked at, so a run that had failed validation came back
            # clean the moment it was resumed — and `batch` counts successes
            # from exactly this field. Validation is local and free, and it
            # checks the bytes on disk now rather than a claim recorded earlier.
            problems = validate_outputs(spec)
            term_check = _term_conformance_completion(spec, problems)
            if (term_check is not None
                    and (existing.get("validation") or {}).get("term_conformance") != term_check):
                problems.append({"artifact": "full/core", "check": "term_conformance",
                    "error": "saved term conformance differs from the independently checked final artifacts"})
            # And conformance, for the third time on this exit and for the same
            # reason as the first two (#619). `check_provenance` asks whether a
            # usable record exists, not whether it conforms — so a record
            # written by any other path (`d4d provenance record`, a backfill, a
            # run that failed the gate and was resumed) came back through here
            # as a success. That is the #582 shape the gate below refuses,
            # reached by the exit that skips the gate.
            #
            # Recomputed from the bytes on disk rather than trusted from the
            # record, exactly as validation and the three checks are.
            conformance, conformance_failure = provenance.check_record(existing)
            if conformance_failure:
                raise RuntimeError(
                    f"run {spec.label} for {spec.project} has a provenance "
                    f"record whose conformance could not be established, so it "
                    f"is unverified rather than valid: {conformance_failure}")
            if conformance:
                raise RuntimeError(
                    f"run {spec.label} for {spec.project} has a provenance "
                    f"record that does not conform to "
                    f"{provenance.record_schema_path()}: "
                    + "; ".join(conformance[:5])
                    + (f" (+{len(conformance) - 5} more)"
                       if len(conformance) > 5 else ""))
            # The three checks too, recomputed from the bytes on disk for the
            # same reason validation is (#599). Omitting them made every metric
            # None on a resumed batch, so the canary reported `unmeasurable`
            # and a sweep interrupted after a *passing* canary could not resume
            # and fan out under the gate it had already satisfied.
            evidence = saved_evidence_checks(spec, existing) if spec.render_version >= 9 else None
            removal_check = None
            if spec.removal_repair_version:
                from data_sheets_schema.removal_repair import completion_check
                removal_check = completion_check(spec, record=existing)
                _assert_evidence_clean(removal_check, "report", spec=spec)
            shared_check = None
            if spec.shared_generation_version:
                from .typed_audit_runtime import completion_check
                shared_check = completion_check(spec, record=existing)
                if existing.get("shared_generation") != shared_check:
                    raise UsageLedgerError("completed provenance differs from reconstructed typed audit authority")
            completion_check_result = None
            if spec.receipt_completion_version:
                from data_sheets_schema.receipt_completion import recover
                completion_check_result = recover(spec)
            if completed_context is not None:
                _require_same_resume_record(spec, completed_context)
            runtime_integrity = latch_journal.provenance(spec)
            if runtime_integrity["assisted"] and (
                    (existing.get("model") or {}).get("runtime_integrity") != runtime_integrity):
                raise UsageLedgerError("completed provenance does not disclose the applied D41 override; "
                                       "it cannot be returned as an unassisted completed run")
            if spec.term_conformance_version and not foreign_progress and not problems:
                _progress_path(spec).unlink(missing_ok=True)
            return {"label": spec.label, "project": spec.project,
                    "usage": existing.get("api_usage") or [],
                    "skipped": list(PHASES), "validation_problems": problems,
                    "checks": {"pair": pair_consistency(spec),
                               "record_age": latch_journal.record_age(existing),
                               "runtime_integrity": runtime_integrity,
                               "validation": {**validation_block(spec, problems),
                                   **({"term_conformance": term_check} if term_check is not None else {})},
                               # A run this runner produced asked for the
                               # dispositions table (#929); its record says so.
                               "report": {**(report_claims_block(spec, record=existing) or {}),
                                          **({"dispositions_expected": True}
                                             if existing.get("report_gate") else {})},
                               "report_audit_totals": _current_report_audit_totals(spec, existing),
                               "grounding": grounding_block(spec),
                               "form": _form_block(spec),
                               "receipts": _receipts_block(spec, existing),
                               **({"shared_generation": shared_check} if shared_check is not None else {}),
                               **({"receipt_completion": completion_check_result}
                                  if spec.receipt_completion_version else {}),
                               **({"evidence_assertions": evidence} if evidence is not None else {}),
                               **({"removal_repair": removal_check} if removal_check is not None else {})},
                    "already_complete": True,
                    "outputs": {"full": str(spec.full_path),
                                "core": str(spec.core_path),
                                "report": str(spec.report_path),
                                "provenance": str(spec.provenance_path)}}
    if completed_context is not None:
        raise UsageLedgerError("completed shared-generation authority failed final verification; "
                               "restore its evidence rather than restart generation")
    if resume and spec.removal_repair_version:
        from data_sheets_schema.usage_ledger import removal_repair_attempted
        if removal_repair_attempted(spec) and not set(PHASES).issubset(done):
            raise UsageLedgerError("accepted removal repair needs complete saved progress or completed provenance; "
                                   "generation phases cannot restart")
    if generation is None:
        if progress.get("generation_id") is not None or prior_identifier is not None:
            raise UsageLedgerError("identified generation needs recovery but its usage ledger is missing; "
                                   "restore the ledger before resuming")
        generation = _prepare_usage(spec, resume=not (foreign_prior or foreign_progress))
        fresh_generation = bool(foreign_prior or foreign_progress)
    from data_sheets_schema.usage_ledger import pin_inputs
    pin_inputs(spec)
    phase_record = prior_record
    if "intermediates" in progress:
        phase_record = {"run": {**(progress.get("run_identity") or {}),
                                "generation_id": progress.get("generation_id")},
                        "intermediates": progress["intermediates"]}
    snapshot_store.activate(spec, fresh=fresh_generation, completed=bool(done), prior_record=phase_record)
    carry: dict[str, str] = {}
    if "Audit findings" in progress:
        carry["Audit findings"] = progress["Audit findings"]
    # An artifact on disk is only resumable if it is still a record. One VOICE
    # core artifact was an 8-key fragment with no `id`, written by the looser
    # extraction guard — and its progress file listed `core` as completed, so a
    # resume would have carried that fragment into reconciliation and spent two
    # further phases correcting a record that was never there. Re-checking on
    # the way *in* costs nothing and localises the damage to the phase that
    # produced it.
    for artifact, name, produced_by in (
            ("full", "Completed full record", ("full", "reconcile_full")),
            ("core", "Completed core record", ("core", "reconcile_core"))):
        path = _artifact_path(spec, artifact)
        if not path.exists():
            continue
        body = _carried_record_text(spec, path)
        schema_path, class_name = PHASE_SCHEMA[artifact]
        try:
            parsed = yaml.safe_load(body)
        except yaml.YAMLError:
            parsed = None
        recorded = (progress.get("artifact_md5") or {}).get(artifact)
        from data_sheets_schema.provenance import _md5
        moved = recorded is not None and _md5(path) != recorded
        if moved:
            # Record-shaped but not the bytes the completed phases saw, so
            # everything downstream was computed against something else (#601).
            print(f"   {artifact} artifact changed since the last pass; "
                  f"re-running the phases that depended on it")
            done -= set(produced_by)
            done -= _dependents_of(name, produced_by)
        elif isinstance(parsed, dict) and _looks_like_a_record(
                parsed, schema_path, class_name):
            carry[name] = body
        else:
            # Not a record: forget the phases that claim to have written it so
            # they run again, rather than resuming on top of a fragment — and
            # the phases that *consumed* it too (#575). Dropping only the
            # producers left `audit` marked done with findings computed against
            # the artifact just discarded, and `reconcile_full` marked done
            # having been told what it may not copy from it.
            done -= set(produced_by)
            done -= _dependents_of(name, produced_by)
    # Under a receipt condition the receipt is part of the `full` artifact
    # (#741): a full record on disk with no receipt beside it is a Phase 1
    # that did not complete, and resuming past it would reach the gate
    # unmeasurable with no phase to re-run.
    if spec.condition in RECEIPT_CONDITIONS and "full" in done and not _receipt_path(spec).exists():
        print("   full artifact present but its coverage receipt is missing; "
              "re-running the full phase and what depended on it")
        done -= {"full"}
        done -= _dependents_of("Completed full record", ("full", "reconcile_full"))
    # The pre-reconciliation states, recovered from the snapshots the `full`
    # and `core` phases wrote (#639). They are not artifacts — reconciliation
    # overwrites those in place — so a resumed run cannot rebuild them from
    # `spec.full_path`/`spec.core_path`, and without them the `report` phase
    # would find its inputs absent and refuse to resume at all.
    #
    # Read only; a snapshot that is missing or unparseable simply leaves the
    # key absent, and the resume check below then re-runs the phase that
    # produces it rather than reporting a diff against a record it never saw.
    for phase, name in (("full", "Original full record"),
                        ("core", "Original core record")):
        _, snapshot = snapshot_store.read_latest(spec.provenance_path.parent, spec.project,
                                                  f"{spec.project}_{phase}.yaml", spec=spec)
        if snapshot is None:
            done.discard(phase)
            done -= _dependents_of(name, (phase,))
            continue
        body = snapshot[1].decode("utf-8")
        schema_path, class_name = PHASE_SCHEMA[phase]
        try:
            parsed = yaml.safe_load(body)
        except yaml.YAMLError:
            parsed = None
        if isinstance(parsed, dict) and _looks_like_a_record(
                parsed, schema_path, class_name):
            carry[name] = body
        else:
            # The snapshot is not a record, so the phase that wrote it must
            # run again — the same reasoning as the artifact branch above.
            done.discard(phase)
            done -= _dependents_of(name, (phase,))

    if "reconcile_full" in done and "Completed full record" in carry:
        carry["Reconciled full record"] = carry["Completed full record"]

    # A produced but rejected phase is still paid evidence. Recheck it on
    # resume instead of generating it again or using it for another call.
    if "audit" in done:
        if spec.shared_generation_version:
            from .typed_audit_runtime import completion_check
            completion_check(spec, carry)
        require_evidence_checks(spec, carry, stage="audit", preserve=False)
    if "reconcile_full" in done:
        require_evidence_checks(spec, carry, stage="reconcile", preserve=False)
    if "report" in done and not (validator_refresh is not None and validator_refresh["state"] == "pending"):
        require_source_reviews(spec, carry)

    core_derivation: dict[str, Any] | None = None
    completion_outcome = None
    for ph in PHASES:
        if spec.receipt_completion_version:
            if ph == "core" and "full" in done:
                from data_sheets_schema.receipt_completion import run as complete_receipts
                completion_outcome = complete_receipts(spec, client, settings, usage)
                _save_progress(spec, [x for x in PHASES if x in done], carry.get("Audit findings"))
        artifact = PHASE_ARTIFACT.get(ph)
        target = _artifact_path(spec, artifact) if artifact else None

        if ph in done:
            skipped.append(ph)
            continue

        # Every declared input, or none. Filtering to whatever happened to be
        # present let a phase run short of its context and write a record
        # indistinguishable from one where there was nothing to use — the
        # resumed `reconcile_full` that silently repairs nothing because the
        # core record never reached it (#575).
        absent = [k for k in PHASE_NEEDS[ph] if k not in carry]
        if absent:
            raise RuntimeError(
                f"phase {ph!r} declares inputs {list(PHASE_NEEDS[ph])} and "
                f"{absent} are not available on this resume. Re-run with "
                "--no-resume to regenerate from the phase that produces them; "
                "continuing would write a record that cannot be told from one "
                "produced with the full context.")
        needed = {k: carry[k] for k in PHASE_NEEDS[ph]}

        if CORE_DERIVED and ph in DERIVED_PHASES:
            # A projection, not a call (#694). Derived from the full record
            # as it stands now: the completed full for `core`, the reconciled
            # full for `reconcile_core`. The text then takes the same path a
            # generated core would — written, snapshotted, carried — so
            # resume, audit and report see the artifact they always did.
            from data_sheets_schema.derive_core import core_text
            if spec.shared_generation_version:
                from .shared_generation import core_text as captured_core_text
                body, facts = captured_core_text(spec, phase4_complete=(ph == "reconcile_core"))
            else:
                body, facts = core_text(spec.full_path,
                                        phase4_complete=(ph == "reconcile_core"))
            core_derivation = {**facts, "phase": ph}
        elif ph == "audit":
            if spec.shared_generation_version:
                from .typed_audit_runtime import run as run_typed_audit
                outcome = run_typed_audit(spec, carry=carry, client=client, settings=settings, usage=usage)
                body = outcome.audit
            else:
                body = _generate_phase(spec, ph, needed, client, settings, usage)
        else:
            if spec.shared_generation_version and ph in {"reconcile_full", "report"}:
                from .typed_audit_runtime import completion_check
                completion_check(spec, carry)
            body = _generate_phase(spec, ph, needed, client, settings, usage)
        if ph == "audit":
            carry["Audit findings"] = body
            # The progress file that carries the findings is deleted on
            # success, so without this the run's richest intermediate
            # survives only as the report's prose summary (#369).
            snapshot_phase = ph
            if spec.shared_generation_version:
                from .typed_audit_runtime import INTEGRATION_PHASE
                snapshot_phase = INTEGRATION_PHASE
            call_id = next((row.get("usage_id") for row in reversed(usage) if row.get("phase") == snapshot_phase), None)
            if spec.shared_generation_version and call_id is None:
                raise UsageLedgerError("typed audit snapshot lacks its accounted integration call")
            _snapshot(spec, f"{spec.project}_audit.json", body, usage_id=call_id)
        elif artifact:
            target.parent.mkdir(parents=True, exist_ok=True)
            if artifact in ("full", "core"):
                body = normalise_record_text(body, phase=ph)
                # After normalisation, from the same settings the record's
                # `model` block is written from (#1027).
                body = stamp_provenance_header(body, settings)
            target.write_text(body, encoding="utf-8")
            # Reconcile (and later repair) overwrite the artifact in place;
            # the snapshot is the only record of what this phase produced.
            call_id = next((row.get("usage_id") for row in reversed(usage) if row.get("phase") == ph), None)
            _snapshot(spec, f"{spec.project}_{ph}.yaml"
                      if artifact != "report" else f"{spec.project}_{ph}.md",
                      body, usage_id=call_id)
            label = {"full": "Completed full record",
                     "core": "Completed core record",
                     "report": "Reconciliation report"}[artifact]
            if ph == "reconcile_full":
                label = "Reconciled full record"
            carry[label] = body
            # The pre-reconciliation state, kept under a key nothing later
            # overwrites (#639). `Completed full record` and `Completed core
            # record` are both rewritten in place by reconciliation and repair,
            # so by the report phase they hold the *final* records despite
            # their names — which is why the report was asked what changed and
            # shown only after-states. These two are written once, by the
            # phases that produce them, and never again.
            if ph == "full":
                carry["Original full record"] = body
            elif ph == "core":
                carry["Original core record"] = body

        if ph == "full" and spec.receipt_completion_version:
            from data_sheets_schema.receipt_completion import seal_full
            seal_full(spec)
        done.add(ph)
        _save_progress(spec, [x for x in PHASES if x in done],
                       carry.get("Audit findings"))
        if ph == "audit":
            require_evidence_checks(spec, carry, stage="audit")
        elif ph == "reconcile_full":
            require_evidence_checks(spec, carry, stage="reconcile")
        elif ph == "report":
            require_source_reviews(spec, carry)

    _require_resolved_usage(spec)
    rec = build_record(
        spec.project, spec.method, spec.label, mode="live",
        condition=spec.condition if spec.condition_stated else None,   # the run's own claim, or none (#1094)
        condition_mismatch_allowed=spec.condition_mismatch_allowed,
        input_bundle=spec.bundle, input_verified=True,
        # The manifest this run consulted, or none: never the study's by
        # default for a bundle it did not declare, and none for an arm whose
        # header declares the manifest unused (#621, #1299).
        manifest=spec.manifest if spec.manifest_used else None,
        selected_manifest=spec.manifest,
        manifest_basis=(None if spec.manifest_used else
                        "no source manifest was consulted: the arm's header declares "
                        f"it unused ({spec.manifest_line.lstrip('# ').strip()})"),
        chunk_manifest=spec.chunk_manifest,
        prompt_paths=spec.prompt_files,
        # The API path builds its instruction with `resolve_prompt`, so it can
        # record exactly what it sent rather than only what it was built from
        # (#419). `prompt_request_hash` was written for this and had no caller.
        prompt_request=spec.instruction,
        prompt_request_spec=spec.render_spec(),
        # The spec already knows where this run wrote; reconstructing the
        # standard layout made an --out-dir record name files that are not
        # there (#604).
        outputs={"full": spec.full_path, "core": spec.core_path,
                 "report": spec.report_path,
                 "reasoning": _reasoning_path(spec)},
        schema_digest_md5=schema_digest.fingerprint(
            schema_digest.digest_text("Dataset", profile=spec.profile_obj)),
        profile=spec.profile_selection,
        receipt_expected=spec.writes_receipt,
        extra_notes=[
            (f"Generated via {RUNTIME}; temperature {settings['temperature']} "
             "was set on the request and is therefore observed, not asserted."
             if settings["temperature_applies"]
             else f"Generated via {RUNTIME}. {settings['temperature_note']}"),
            (f"Model settings read from {settings['config_path']}." if settings.get("config_path")
             else f"Model settings are the runner's defaults: {settings.get('config_note')}."),
            f"Endpoint: {provider_identity()['provider']} at "
            f"{provider_identity()['base_url']}.",
        ] + ([f"Resumed run; phases skipped as already present: {', '.join(skipped)}."]
             if skipped else []))
    # The file hash alone does not identify the request. Substitution is what
    # makes the file and the resolved text different objects, so two runs
    # differing in project, arm, label, model, provider or date shared a prompt
    # hash and were indistinguishable by their recorded prompt evidence — while
    # the module docstring claimed the resolved text was what got hashed. Record
    # both: the file for provenance of the source, the resolution for the
    # request actually sent.
    rec.data["prompts"]["resolved"] = resolved_prompt_digest(spec)
    rec.data["prompts"]["assembly"] = assembly_digest(spec.render_version, api_playbook_version=spec.api_playbook_version,
                                                       removal_repair_version=spec.removal_repair_version,
                                                       receipt_completion_version=spec.receipt_completion_version,
                                                       shared_generation_version=spec.shared_generation_version,
                                                       bounded_carry_version=spec.bounded_carry_version)
    if spec.receipt_completion_version:
        from data_sheets_schema.receipt_completion import recover
        rec.data["receipt_completion"] = recover(spec)
    rec.data["prompts"]["context_blocks"] = context_blocks(spec)
    ident = provider_identity()
    rec.data["model"] = {
        "generation_method": ("schema-grounded API, four model phases with the "
                              "core derived from the full record (#694)"
                              if CORE_DERIVED else "schema-grounded API, six phases"),
        "agent_runtime": RUNTIME,
        "provider": ident["provider"] or PROVIDER,
        "base_url": ident["base_url"],
        "model": settings["name"],
        # Through phase_max_tokens, so a receipt condition's raised `full`
        # budget is the one the record states — the same number api_usage
        # carries per call (#770).
        "max_tokens_by_phase": {**{k: phase_max_tokens(spec, k, v, model=settings["name"]) for k, v in PHASE_MAX_TOKENS.items()
                                   if not (CORE_DERIVED and (k in DERIVED_PHASES or k == "repair_core"))},
                                **({"full_readdress": min(READDRESS_MAX_TOKENS, output_limit(settings["name"]))}
                                   if spec.condition in RECEIPT_CONDITIONS else {}),
                                **({"removal_repair_full": phase_max_tokens(spec, "removal_repair_full", DEFAULT_MAX_TOKENS, model=settings["name"])}
                                   if spec.removal_repair_version else {}),
                                **({"full_receipt_completion": json.loads(spec.receipt_completion_registration)["max_output_tokens"]}
                                   if spec.receipt_completion_version else {}),
                                "report_regate": phase_max_tokens(spec, "report", settings["max_tokens"], model=settings["name"])},
        # What the run sent, and what it was allowed to send. The second is
        # usually unknown, and #568 exists because that could not be told from
        # the record: AI-READI's reconcile_full ran at 249,015 tokens under a
        # name suggesting far less.
        "context": context_facts(settings["name"], usage),
    }
    # The thinking request, recorded as a request (#1047). Before this the
    # `model` block could not say whether thinking had been asked for, so
    # two CM4AI 04g runs whose `full` phase came back without a thinking
    # block were indistinguishable from runs that never asked. The observed
    # side stays where it is — per phase, in the reasoning log — and the
    # comparison of the two is `d4d provenance reasoning`'s job.
    rec.data["model"]["thinking_requested"] = dict(settings.get("thinking") or {})
    rec.data["model"]["thinking_basis"] = _thinking_basis(settings)
    if settings.get("effort"):
        rec.data["model"]["reasoning_effort"] = settings["effort"]
        rec.data["model"]["reasoning_effort_basis"] = (
            "set on the API request as output_config.effort")
    if settings["temperature_applies"]:
        rec.data["model"]["temperature"] = settings["temperature"]
        rec.data["model"]["temperature_basis"] = (
            "set on the API request and observed")
    else:
        # Do not record a temperature the request never carried. Writing 0.0
        # here would recreate exactly the unverified claim this module was
        # built to eliminate — the Claude Code headers assert 0.0 for a
        # runtime that never exposed the setting.
        rec.data["model"]["temperature"] = None
        rec.data["model"]["temperature_basis"] = "not applicable to this model"
        rec.data.setdefault("unverified", None)
        rec.data["unverified"] = (rec.data.get("unverified") or []) + [{
            "field": "model.temperature",
            "value": None,
            "reason": settings["temperature_note"],
        }]
    rec.data["run"]["generation_id"] = generation
    rec.data["run"]["prior_generation_ids"] = _prior_usage_generations(spec)
    rec.data["api_usage"] = merge_abandoned_rows(spec, merge_completed_rows(spec, usage))
    rec.data["phases_skipped"] = skipped or None
    rec.data["record_generated_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")

    # Validate before declaring success. The first live run completed all six
    # phases, exited 0, printed a tick — and produced a full record whose five
    # DataSubsets lacked required ids and a core record carrying slots
    # CoreDataset does not accept. is_complete() returned True throughout,
    # because it only checks that files exist. An invalid record that looks
    # finished is worse than a failed run.
    problems = validate_outputs(spec)
    if problems and validator_refresh is not None and validator_refresh["state"] == "accepted":
        # Completed-but-invalid runs retain the existing bounded repair-on-
        # resume behavior (#361). Only an outstanding report obligation blocks
        # another repair; accepted refresh evidence does not waive validation.
        validator_refresh = None
    if problems and validator_refresh is None:
        # Validator-driven shape repair (#356): the validator's findings are
        # precise and the run is already fully billed, so a bounded repair is
        # cheaper than discarding the run. Hashing happens in
        # validation_block() below, *after* repair — integrity pins the final
        # bytes, never an intermediate state.
        from data_sheets_schema.provenance import _md5
        before = {a: _md5(pth) for a, pth in (("full", spec.full_path),
                                              ("core", spec.core_path))
                  if pth.exists()}
        rec.data["repair"] = (prior_repair
                              + _repair_invalid(spec, client, settings,
                                                usage)) or None
        problems = validate_outputs(spec)
        # The report was written in phase 6 and repair runs after the whole
        # loop, so a repair that rewrites a record leaves the report describing
        # bytes that no longer exist — and `report_claims` then checks a stale
        # report against the repaired records (#604). Regenerated only when
        # repair actually changed something, so the extra call is paid exactly
        # when it buys a report that matches its records.
        after = {a: _md5(pth) for a, pth in (("full", spec.full_path),
                                             ("core", spec.core_path))
                 if pth.exists()}
        if after != before:
            rec.data["report_regenerated_after_repair"] = {
                "changed": sorted(a for a in after
                                  if before.get(a) != after.get(a)),
                "why": ("repair rewrote a record after the report was written; "
                        "a report describing bytes that no longer exist is the "
                        "artifact a reviewer reads instead of the diff"),
            }
            if not spec.removal_repair_version:
                if spec.shared_generation_version:
                    validator_refresh = _prepare_validator_refresh(
                        spec, [x for x in PHASES if x in done], carry, rec.data["repair"] or [],
                        rec.data["report_regenerated_after_repair"])
                else:
                    # Preserve the historical unregistered renderer's explicit
                    # stale-report fallback. The selected shared protocol has
                    # stricter source-review/admission and restart authority.
                    _save_progress(spec, [x for x in PHASES if x in done], carry.get("Audit findings"))
                    rec.data["report_regenerated_after_repair"]["refreshed"] = _regenerate_report(
                        spec, client, settings, usage, carry)
    else:
        rec.data["repair"] = prior_repair or None
    if validator_refresh is not None:
        checkpoint = validator_refresh["checkpoint"]
        rec.data["repair"] = checkpoint["repair"]
        rec.data["report_regenerated_after_repair"] = {
            "changed": checkpoint["changed"], "why": checkpoint["why"], "refreshed": True}
        if validator_refresh["state"] == "pending":
            try:
                refreshed = _regenerate_report(spec, client, settings, usage, carry)
            except ContextNotAdmitted as refused:
                # The durable repaired pair and refresh obligation precede
                # the count. A refused count remains a terminal no-retry fact.
                _assert_evidence_clean({"checked": False, "findings": [
                    {"kind": "report_refresh_not_admitted", **refused.facts}]}, "report", spec=spec)
            if not refreshed:
                raise UsageLedgerError("validator repair report refresh did not complete; "
                                       "preserve its checkpoint and delivery evidence before resuming")
            from data_sheets_schema.usage_ledger import finish_validator_refresh
            finish_validator_refresh(spec)
            _save_progress(spec, [x for x in PHASES if x in done], carry.get("Audit findings"))
    removal_check = None
    if spec.removal_repair_version:
        from data_sheets_schema.removal_repair import run as repair_removals
        removal_check = repair_removals(spec, client, settings, usage)
        rec.data["removal_repair"] = removal_check
        rec.data["removals"] = removal_check.get("final")
        if removal_check.get("changed"):
            problems = validate_outputs(spec)
            rec.data["report_regenerated_after_repair"] = {
                "changed": ["full", "core"], "why": "accepted restore-only removal repair changed the record pair"}
        # Freeze accepted internal writes before a later report interruption.
        _save_progress(spec, [x for x in PHASES if x in done], carry.get("Audit findings"))
        if removal_check.get("changed") and not removal_check.get("resumed"):
            from data_sheets_schema.usage_ledger import accept_removal_repair
            accept_removal_repair(spec, removal_check)
        if (not removal_check["findings"] and rec.data.get("report_regenerated_after_repair")
                and not removal_check.get("resumed")):
            refreshed = _regenerate_report(spec, client, settings, usage, carry)
            if refreshed and removal_check.get("changed"):
                from data_sheets_schema.usage_ledger import finish_removal_report
                _save_progress(spec, [x for x in PHASES if x in done], carry.get("Audit findings"))
                finish_removal_report(spec)
            elif not refreshed:
                from data_sheets_schema.usage_ledger import record_evidence_refusal
                from data_sheets_schema.removal_repair import refresh_outcome
                removal_check["findings"] = [{"kind": "removal_report_refresh_failed"}]
                refresh_outcome(spec, removal_check)
                record_evidence_refusal(spec, "report", removal_check)
    term_check = _term_conformance_completion(spec, problems)
    rec.data["validation"] = {**validation_block(spec, problems),
        **({"term_conformance": term_check} if term_check is not None else {})}
    if CORE_DERIVED:
        # After repair, for the same reason validation is: repair rewrites the
        # full and re-derives the core, so facts computed earlier would name a
        # full record that no longer exists (#704 review). And verified, not
        # assumed: a resumed run whose core on disk was written by a model
        # (pre-#694) or edited since is not a derivation, and stamping
        # `derived: true` on it would contradict the pair check in the same
        # record. The claim is made only when the core on disk is byte-equal
        # to a fresh derivation of the full on disk.
        from data_sheets_schema.derive_core import core_text, derivation_facts
        token = _REWRITE_LOG.set(None)                       # a comparison, not a write
        try:
            if spec.shared_generation_version:
                from .shared_generation import core_text as captured_core_text
                derived_text, selected_derivation = captured_core_text(spec, phase4_complete=True)
            else:
                derived_text = core_text(spec.full_path, phase4_complete=True)[0]
            fresh = normalise_record_text(derived_text)
        finally:
            _REWRITE_LOG.reset(token)
        on_disk = spec.core_path.read_text(encoding="utf-8") if spec.core_path.exists() else None
        repaired = any(r.get("phase") == "repair_core" for r in (rec.data.get("repair") or []))
        if on_disk == fresh:
            rec.data["core_derivation"] = {
                **(selected_derivation if spec.shared_generation_version else derivation_facts(spec.full_path)),
                "phase": ("removal_repair_core" if removal_check and removal_check.get("changed") else
                          "repair_core" if repaired else
                          (core_derivation or {}).get("phase", "reconcile_core")),
            }
        else:
            rec.data["core_derivation"] = {
                "derived": False,
                "reason": ("the core on disk is not the projection of the full "
                           "record on disk — a core generated before #694 or "
                           "edited since was carried by resume; re-run with "
                           "--no-resume to derive it"),
            }
    # A reviewer's attestation on a prior record of this run survives the
    # recomputation (#856): the pair block is rebuilt, the review is not.
    from data_sheets_schema.backfill_checks import carry_attestations
    _prior_pair = None
    if spec.provenance_path.exists():
        try:
            _prior_pair = (yaml.safe_load(spec.provenance_path.read_text(encoding="utf-8")) or {}).get("pair_consistency")
        except yaml.YAMLError:
            _prior_pair = None
    rec.data["pair_consistency"] = carry_attestations("pair_consistency", _prior_pair, pair_consistency(spec))
    # v8 step E (#929): the report's claims are checked before the run
    # completes, and a contradicting report is regenerated once. Recorded
    # beside the final `report_claims` block, which is recomputed below.
    # What the model wrote before the write-time normalisers (#974): the
    # resolver-URL metric reads the record as written, clean by construction.
    _REWRITE_LOG.reset(_rewrite_token)
    rec.data["normalisation"] = identifier_rewrite_summary(_rewrites)
    rec.data["report_gate"] = (
        {"checked": False, "regenerated": False, "reason": "terminal removal-repair refusal"}
        if removal_check is not None and removal_check["findings"] else
        _gate_report(spec, client, settings, usage, carry))
    final_evidence = require_evidence_checks(spec, carry, stage="report", fail=False)
    if final_evidence is not None:
        rec.data["report_gate"]["evidence_assertions_final"] = final_evidence
        # Validation repair is an internal write, not external drift. Freeze
        # its hashes and the latest snapshots before any terminal refusal.
        _save_progress(spec, [x for x in PHASES if x in done], carry.get("Audit findings"))
    # The context facts were frozen before the gate could add a call (#967).
    rec.data["model"]["context"] = context_facts(settings["name"], usage)
    # `dispositions_expected`: the report phase was asked for the table, so
    # a report with no readable claim is blind at the gate (#684), not
    # unmeasured-and-tolerated as an earlier record's is.
    rec.data["report_claims"] = {**(report_claims_block(spec) or {}), "dispositions_expected": True}
    rec.data["report_audit_totals"] = report_audit_totals_block(spec, carry=carry)
    # Also on `inputs`, beside `receipt_expected`: a backfill rebuilds the
    # report block from the report alone and would drop the flag (#961);
    # `backfill_checks` restores it from here.
    rec.data.setdefault("inputs", {})["dispositions_expected"] = True
    rec.data["grounding"] = grounding_block(spec)
    # Properties of the records alone, so they survive a drifted bundle (#602).
    from data_sheets_schema.grounding import form_facts
    if spec.shared_generation_version == 2:
        from .source_heading_completed import measure_form
        rec.data["form"] = measure_form(spec)
    else:
        rec.data["form"] = form_facts(spec.full_path, spec.core_path)
    # The coverage receipt checked against the manifest and the bundle
    # (#708/#710). Under a receipt condition an absent or failing receipt is
    # what the canary gate stops on; under any other it is not a metric.
    # The receipt describes the record the `full` phase wrote; reconcile_full
    # and repair rewrite that record afterwards, and on this path nothing
    # adds a receipt for what they change — their slots are receiptless,
    # reported under `slots.without_receipt`, never gated (#742).
    rec.data["receipts"] = _receipts_block(spec, rec.data)
    rec.data["intermediates"] = _intermediates_block(spec)

    # Hashed now, after every phase including repair and the report gate
    # appended to the reasoning log — at record build the md5 was of a prefix
    # (#652).
    rec.data["companions"] = provenance.companion_facts(
        spec.project, spec.method, spec.label, reasoning=_reasoning_path(spec))
    # Sizes re-read at the last moment — after repair, the report regate and
    # the companions hash, so they describe the bytes the hashes do (#1021).
    provenance.refresh_output_sizes(rec.data)
    rec.data["api_usage"] = _require_surviving_accounting(spec, rec.data.get("api_usage") or [])
    if removal_check is not None:
        # Report regeneration is another asynchronous call. Recheck the
        # actual final bytes after it, without discarding any earlier refusal.
        from data_sheets_schema.removal_repair import refresh_outcome
        refresh_outcome(spec, removal_check)
        rec.data["removals"] = removal_check["final"]
        if removal_check["findings"]:
            from data_sheets_schema.usage_ledger import record_evidence_refusal
            record_evidence_refusal(spec, "report", removal_check)
    if spec.shared_generation_version:
        from .typed_audit_runtime import completion_check
        rec.data["shared_generation"] = completion_check(spec, carry, record=rec.data)
    rec.data.setdefault("model", {})["runtime_integrity"] = latch_journal.provenance(spec)
    rec.write(spec.provenance_path)
    # Persist the one-time report regeneration and its usage before refusing
    # completion; otherwise resume could admit that same call again (#1818).
    _assert_evidence_clean(final_evidence, "report", spec=spec)
    _assert_evidence_clean(removal_check, "report", spec=spec)

    # Verify what was just written rather than assuming it. The playbook lists a
    # live record as a completion criterion, and a criterion nothing checks is a
    # request. This path writes the record itself, so the check is cheap — and
    # it fails the run rather than leaving an unattestable artifact behind.
    from data_sheets_schema.runs import check_provenance
    # Checked against the corpus this run wrote into, not the default one. With
    # `out_dir` set — the GitHub assistant's layout — the gate looked in
    # data/d4d_concatenated, found no record, and failed every run that had in
    # fact written one correctly. Same class as the declared-bundle bug: a path
    # assumed rather than derived.
    prov = check_provenance(spec.method, spec.label, spec.project,
                            record=spec.provenance_path)
    if not prov["ok"]:
        raise RuntimeError(
            f"run {spec.label} for {spec.project} finished without usable "
            f"provenance: {prov['reason']}")

    # And that the record conforms to the schema that describes it (#605).
    # `check_provenance` asks whether a usable record exists; this asks whether
    # what it contains is what a record of its mode must contain — a `live`
    # record omitting its bundle, its model or the machine it ran on passed the
    # first check and told a reader nothing about how it was made. Fails the run
    # for the same reason as above: an unattestable artifact left behind is the
    # defect, not the error message about it.
    #
    # Two failures, not one. A record that *could not be checked* is not a
    # record that passed, and a sweep that silently stopped checking would
    # produce a whole arm of unverified records each reported as clean (#613) —
    # the shape `canary.verdict` refuses with UNMEASURABLE one level up. Named
    # separately so the operator can tell a broken record from a broken gate.
    # The path comes from `record_schema_path()`, not the repo-relative
    # constant: when the fallback fired, naming the constant would point the
    # operator at a file that does not exist on their filesystem (#618).
    if rec.conformance_failure:
        raise RuntimeError(
            f"run {spec.label} for {spec.project} wrote a provenance record "
            f"whose conformance could not be established, so it is unverified "
            f"rather than valid: {rec.conformance_failure}")
    if rec.conformance:
        raise RuntimeError(
            f"run {spec.label} for {spec.project} wrote a provenance record "
            f"that does not conform to {provenance.record_schema_path()}: "
            + "; ".join(rec.conformance[:5])
            + (f" (+{len(rec.conformance) - 5} more)"
               if len(rec.conformance) > 5 else ""))

    # Only now is the run finished. Keeping the progress file on a validation
    # failure means a rerun resumes instead of regenerating from phase 1.
    if not problems:
        _progress_path(spec).unlink(missing_ok=True)

    # The record's api_usage, not the in-memory list: the final accounting
    # merges in attempts abandoned after the record was first built (repair,
    # the report regate), and a batch counts what is returned (#5069).
    return {"label": spec.label, "project": spec.project, "usage": rec.data.get("api_usage") or usage,
            "skipped": skipped, "validation_problems": problems,
            # The three post-generation checks, returned rather than only
            # written to the record (#579). A batch that cannot see them counts
            # a run with 11 pair errors and 19 ungrounded identifiers as a
            # success, which is how the v4 arm swept clean.
            "checks": {"pair": rec.data.get("pair_consistency"),
                       "record_age": latch_journal.record_age(rec.data),
                       "runtime_integrity": rec.data["model"]["runtime_integrity"],
                       "validation": rec.data.get("validation"),
                       "report": rec.data.get("report_claims"),
                       "report_audit_totals": rec.data.get("report_audit_totals"),
                       "grounding": rec.data.get("grounding"),
                       "form": rec.data.get("form"),
                       "receipts": rec.data.get("receipts"),
                       **({"shared_generation": rec.data.get("shared_generation")}
                          if spec.shared_generation_version else {}),
                       **({"receipt_completion": rec.data.get("receipt_completion")}
                          if spec.receipt_completion_version else {}),
                       **({"removal_repair": removal_check} if removal_check is not None else {})},
            "outputs": {"full": str(spec.full_path), "core": str(spec.core_path),
                        "report": str(spec.report_path),
                        "provenance": str(spec.provenance_path)}}


def _native_attribution_runtime(spec) -> bool:
    """Whether `spec.runtime` may carry native source attribution (review 2 of #6325, SF3).

    The set is `native_source_attribution.NATIVE_RUNTIMES`, the one its
    `command_args` reads at render and registration, so construction and
    rendering read one definition. It is narrower than `CLAUDE_CODE_RUNTIMES`:
    a release series (`Claude Code (release)`, #6324) is a headless Claude Code
    session with no native controller and does not use native source
    attribution. Such a specification is refused here, naming that cause,
    rather than admitted and then refused at render for its renderer.
    Defined last in the module so that no line above it moves: the D128
    scanner ledger pins this file's hit lines.
    """
    from data_sheets_schema.native_source_attribution import NATIVE_RUNTIMES
    version = spec.native_source_attribution_version
    if type(version) is int and version == 1 and spec.runtime not in NATIVE_RUNTIMES:
        raise ValueError(f"native source attribution v1 requires a native source-attribution runtime "
                         f"({', '.join(sorted(NATIVE_RUNTIMES))}); {spec.runtime!r} is not one")
    return spec.runtime in NATIVE_RUNTIMES
