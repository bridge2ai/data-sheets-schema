"""`d4d review` — the review pack for a generated record, and the check of a
review against it (#787)."""
from __future__ import annotations

import sys
from pathlib import Path

import click

from data_sheets_schema.registry import project_choice
import yaml


from data_sheets_schema import backfill_checks as bc


@click.group()
def review():
    """Review a generated record against its instruction, bundle and receipts."""


@review.command("source-attribution-preflight")
@click.option("--report", type=click.Path(dir_okay=False, path_type=Path), required=True)
@click.option("--record", type=click.Path(dir_okay=False, path_type=Path), required=True,
              help="the final full record the report's source_review must bind")
@click.option("--bundle", type=click.Path(dir_okay=False, path_type=Path), required=True)
@click.option("--chunk-manifest", type=click.Path(dir_okay=False, path_type=Path), required=True)
@click.option("--protocol-version", type=click.IntRange(3, 7), required=True)
@click.option("--source-manifest", type=click.Path(dir_okay=False, path_type=Path))
@click.option("--project", help="with --source-manifest: the explicitly selected project")
def source_attribution_preflight(**kwargs):
    """Read-only JSON diagnostics for a final report draft (#2427).

    Exit 0: preflight passes; 1: findings; 2: unusable inputs. Terminal
    evidence checks and a registered continuation policy remain required.
    """
    import json
    from data_sheets_schema import source_attribution_preflight as preflight
    result = preflight.file_result(**kwargs)
    click.echo(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False))
    raise click.exceptions.Exit(preflight.exit_status(result))


def _provenance(method: str, label: str, project: str) -> Path:
    from data_sheets_schema import provenance as pv
    return pv.record_path_for(project, method, label, pv.CONCAT_DIR)


@review.command("pack")
@click.option("--method", default=None, help="run directory family; defaults to the one the label lives in (claudecode_agent or claudecode_api, #934)")
@click.option("--label", required=True)
@click.option("--project", callback=project_choice, required=True)
@click.option("--instruction", "instruction_file", default=None, type=click.Path(exists=True, dir_okay=False),
              help="the instruction file the launcher sent; otherwise re-rendered from the record's spec")
@click.option("--receipted", default=25, show_default=True, help="receipted slots to sample")
@click.option("--receiptless", default=25, show_default=True, help="receiptless slots to sample")
@click.option("--force", is_flag=True,
              help="rewrite a pack that a review or the record pins by hash (#1095); the attesting review must then be redone")
def pack(method, label, project, instruction_file, receipted, receiptless, force):
    """Write `{PROJECT}_review_pack.yaml` beside the record: every chunk the
    receipt marked nothing_relevant, a seeded sample of receipted slots with
    their cited passage, the receiptless and reshaped slots, and the
    instruction's rules as a checklist — each item with its pointer and its
    question, and a closed verdict vocabulary per kind.

    \f

    RunSpec boundary: validated-caller

    RunSpec precondition: The command selects a saved provenance record and delegates to
    review_pack.write_pack; any reconstructed RunSpec is literal inspection data and must
    not authorize generation.
    """
    from data_sheets_schema.cli.provenance import _require_repo_root_cwd
    _require_repo_root_cwd("d4d review pack")          # a corpus write lands under the cwd (#1685)
    from data_sheets_schema.cli.method import resolve_method
    method = method or resolve_method(label, project)
    from data_sheets_schema.review_pack import IdentifierAuthorityUnavailable, PackAttested, pack_pins, write_pack
    prov = _provenance(method, label, project)
    if not prov.exists():
        raise click.ClickException(f"no provenance record at {prov}")
    from data_sheets_schema.review_pack import pack_pins_report
    import hashlib as _hashlib
    current, stale, unreadable = pack_pins_report(prov)
    try:
        out, p = write_pack(prov, Path(instruction_file) if instruction_file else None,
                            {"receipted_slots": receipted, "receiptless_slots": receiptless},
                            force=force, force_hint="`--force`")
    except PackAttested as exc:
        raise click.ClickException(str(exc)) from exc
    except IdentifierAuthorityUnavailable as exc:
        raise click.ClickException(str(exc)) from exc
    except yaml.YAMLError as exc:
        # `review_pack._load_yaml` names the file that failed — the pack
        # reads the record, the full record, the receipt and the manifest,
        # and PyYAML's own mark names the string it was handed (#1124
        # rounds 4 and 5).
        raise click.ClickException(str(exc)) from exc
    written = _hashlib.sha256(out.read_bytes()).hexdigest()
    kinds: dict[str, int] = {}
    for i in p["items"]:
        kinds[i["kind"]] = kinds.get(i["kind"], 0) + 1
    click.echo(f"✓ {out}")
    click.echo("   items: " + ", ".join(f"{k} {v}" for k, v in kinds.items()))
    click.echo(f"   instruction: {p['instruction']['basis']}")
    for g in p["gaps"]:
        click.echo(f"   ⚠️  {g}")
    # Warnings after the tick, like the gaps, and only about what actually
    # moved: a forced rewrite whose bytes equal the pinned bytes moved nothing.
    for pin in current:
        if pin["sha256"] != written:
            click.echo(f"   ⚠️  rewrote a pack pinned by {pin['by']} {pin['path']} (--force); redo that review")
    for pin in stale:
        if not pin.get("pack_on_disk") and pin["sha256"] != written:
            click.echo(f"   ⚠️  {pin['by']} {pin['path']} pinned a pack that was not on disk and is not this "
                       "one (--force); redo that review")
        elif pin.get("pack_on_disk") and pin["sha256"] == written:
            click.echo(f"   ✓ this rewrite restored the pack {pin['by']} {pin['path']} pins")
        elif pin.get("pack_on_disk"):
            click.echo(f"   ⚠️  {pin['by']} {pin['path']} pins {pin['sha256'][:12]}…, a pack this file was not "
                       "before this rewrite either — the pack had already moved under it")
    for u in unreadable:
        click.echo(f"   ⚠️  {u['by']} {u['path']} could not be read ({u['error']}); its pin, if any, was not checked")


@review.command("check")
@click.option("--method", default=None, help="run directory family; defaults to the one the label lives in (claudecode_agent or claudecode_api, #934)")
@click.option("--label", required=True)
@click.option("--project", callback=project_choice, required=True)
@click.option("--write", is_flag=True, help="write the `review` block into the provenance record")
@click.option("--strict", is_flag=True, help="exit 1 on any unanswered item or finding")
def check(method, label, project, write, strict):
    """Check `{PROJECT}_review.yaml` against its pack: every item answered
    once with a verdict from its kind's vocabulary and evidence; counts are
    affirmative and cannot_tell is its own number."""
    from data_sheets_schema.cli.provenance import _require_repo_root_cwd
    _require_repo_root_cwd("d4d review check")          # a corpus write lands under the cwd (#1685)
    from data_sheets_schema.cli.method import resolve_method
    method = method or resolve_method(label, project)
    import hashlib

    from data_sheets_schema import backfill_checks as bc
    from data_sheets_schema.review_pack import UnreadableYAML, _load_mapping, check_review, record_paths
    prov = _provenance(method, label, project)
    if not prov.exists():
        raise click.ClickException(f"no provenance record at {prov}")
    paths = record_paths(prov)
    if not paths["pack"].exists():
        raise click.ClickException(f"no review pack at {paths['pack']}; run `d4d review pack` first")
    if not paths["review"].exists():
        raise click.ClickException(f"no review at {paths['review']}")
    # One read per file: the bytes hashed are the bytes parsed (#1124
    # Codex review, M6), and every way a read fails names the file (SF1).
    try:
        pack_raw = paths["pack"].read_bytes(); rev_raw = paths["review"].read_bytes()
        pack = _load_mapping(paths["pack"], raw=pack_raw)
        rev = _load_mapping(paths["review"], raw=rev_raw)
    except OSError as exc:
        raise click.ClickException(f"{exc.filename or paths['pack']} could not be read: {exc.strerror}") from exc
    except UnreadableYAML as exc:
        raise click.ClickException(str(exc)) from exc
    pack["_sha256"] = hashlib.sha256(pack_raw).hexdigest()
    block = check_review(pack, rev)
    click.echo(f"   {block['summary']}")
    for k, d in block["by_kind"].items():
        click.echo(f"   {k}: " + ", ".join(f"{v} {n}" for v, n in sorted(d.items())))
    for f in block["findings"][:20]:
        click.echo("   ❌ " + ", ".join(f"{k}={v}" for k, v in f.items()))
    for f in block.get("reported") or []:                       # never gated (#1057)
        click.echo("   ⚠️  " + ", ".join(f"{k}={v}" for k, v in f.items()))
    if not block["checked"]:
        # A pack that is not a pack is never attested (Codex M1).
        raise click.ClickException(f"not checked: {block['reason']}; nothing written")
    failing = bool(block["findings"] or block["unanswered"])
    if write and strict and failing:
        # `--strict` used to exit 1 after the write, leaving a block that
        # pinned the current pack over a review of another one, which
        # `runs select` then ranked (Codex M2). Under --strict a failing
        # review is not written; without it the block is written with its
        # findings, and `review_evidence` keeps it out of the ranking.
        n_u = len(block["unanswered"]) + int(block.get("unanswered_truncated") or 0)
        click.echo(f"   not written: --strict and {len(block['findings'])} finding(s), {n_u} unanswered")
        # The block already in the record is named, since it keeps ranking
        # (round-9 review, SF-R9-4): a redone review that fails leaves the
        # earlier one standing. Read through the named-failure loader: a
        # record that is not a mapping is a message, not a traceback (round
        # 10, M-R10-1), and the refusal still exits 1 whatever the read did.
        from data_sheets_schema.review_pack import review_evidence_why
        try:
            prior = _load_mapping(prov, bc._split_header(prov.read_text(encoding="utf-8"))[1]).get("review")
        except (UnreadableYAML, OSError, UnicodeDecodeError) as exc:      # the third way a read fails (round 11, M-R11-1)
            click.echo(f"   (the record could not be re-read to name its earlier review block: {exc})")
            prior = None
        if isinstance(prior, dict):
            prior_sha = str((((prior.get("artifacts") or {}).get("pack") or {}).get("sha256")) or "")
            why = review_evidence_why(prior)
            click.echo(f"   the record still carries its earlier review block — of "
                       + (f"this pack ({prior_sha[:12]}…)" if prior_sha == pack["_sha256"] else
                          f"pack {prior_sha[:12]}…, not this one ({pack['_sha256'][:12]}…)" if prior_sha else "no pinned pack")
                       + f", {why or 'evidence for runs select'}; it was not replaced")
        sys.exit(1)
    if write:
        # Keys kept even when absent (#1097): dropping `reviewed_at` when the
        # review omitted it made the provenance block show no gap, and one
        # review_b on disk has no time at all. A reviewer version is argued
        # from *when* a review ran, so a review with no time is a hole in the
        # axis being argued and must be visible as null rather than missing.
        block["reviewer"] = {k: rev.get(k) for k in
                             ("reviewer", "model", "reviewed_at")}
        #: Self-reported (#1097). The agent is told to write "the model you
        #: are"; nothing verifies it. The rubric records carry a `model.note`
        #: saying the identity comes from the session environment; until the
        #: review agent does the same, this is the reviewer's own assertion,
        #: recorded as such — CLAUDE.md's observed-vs-asserted rule for
        #: reasoning effort is the same distinction.
        block["reviewer"]["model_basis"] = "self-reported by the reviewing agent"
        block["artifacts"] = {"pack": {"path": str(paths["pack"]), "sha256": pack["_sha256"]},
                              "review": {"path": str(paths["review"]),
                                         "sha256": hashlib.sha256(rev_raw).hexdigest()}}
        block["recorded_by"] = "d4d review check"
        bc.apply(prov, {"review": block}, overwrite=True)
        click.echo(f"   ✓ review block written to {prov}")
    if strict and (block["findings"] or block["unanswered"]):
        sys.exit(1)


@review.command("removals")
@click.option("--method", default=None, help="run directory family; defaults to the one the label lives in (claudecode_agent or claudecode_api, #934)")
@click.option("--label", required=True)
@click.option("--project", callback=project_choice, required=True)
@click.option("--flattened", "show_flattened", is_flag=True, help="also list the flattened values and where their text survives")
@click.option("--rewritten", "show_rewritten", is_flag=True,
              help="also list the carried values whose path now holds other text (#3243)")
@click.option("--json", "as_json", is_flag=True, help="print the whole block as JSON")
def removals_cmd(method, label, project, show_flattened, show_rewritten, as_json):
    """Classify every value the phase-1 snapshot carried and the final full
    record does not (#2923): flattened (its text survives), founded (the
    path of an audit finding not scoped to the core record alone covers it)
    or unfounded, with the phase that removed it. The text test is the
    value's own text surviving, so a value reworded, moved or split lists
    as deleted (#3207), while a lost word or long number can list as
    flattened by coincidental containment: the counts are not bounds on
    content lost (#3229). A scalar rewritten in place is not a removal; the
    summary counts it and --rewritten lists it (#3243). Removals v3
    names, beside each deleted value, the final path its words recur at
    (a relocation candidate, reported only, #3223), reads the native and
    direct arms from their evidence/original_full.yaml, and gives a bound
    source review's judgment on each deleted value (#3037). Read-only:
    nothing is
    written, and a run with no phase-1 snapshot prints that it was not
    checked rather than zero. Where the audit is missing, or present but
    unreadable, the deletions are listed unsorted and the summary says
    which (#3153)."""
    import json

    from data_sheets_schema.cli.method import resolve_method
    from data_sheets_schema.removals import for_record
    method = method or resolve_method(label, project)
    prov = _provenance(method, label, project)
    if not prov.exists():
        raise click.ClickException(f"no provenance record at {prov}")
    block = for_record(prov)
    if as_json:
        click.echo(json.dumps(block, indent=2, default=str))
        return
    click.echo(f"   {block['summary']}")
    if not block["checked"]:
        return
    if block["founded_by"] is not None:
        click.echo("   founded by: " + ", ".join(f"{k} {v}" for k, v in block["founded_by"].items()))
    audit = block.get("audit") or {}
    if audit.get("paths_past_end"):
        click.echo(f"   finding paths indexing past the end of their list: {audit['paths_past_end']}"
                   f" ({audit['paths_one_past_end']} one past, read as the last entry;"
                   f" {block['founded_past_end']} value(s) founded so)")
    if block["phase"] is not None:
        click.echo("   removed at: " + (", ".join(f"{k} {v}" for k, v in block["phase"].items()) or "nothing"))
    elif (block.get("artifacts") or {}).get("phases_reason"):
        click.echo(f"   removed at: not attributed ({block['artifacts']['phases_reason']})")
    else:
        click.echo("   removed at: not attributed (a phase output is missing or unreadable)")
    if block.get("unfounded_phase"):
        # A repair round acts on validation errors, not on the audit (#3150).
        click.echo("   unfounded, by the phase that removed them: "
                   + ", ".join(f"{k} {v}" for k, v in block["unfounded_phase"].items()))
    sorted_ = block["unfounded"] is not None
    for row in block["unfounded_paths"] + block["unsorted_paths"]:
        notes = [row.get("phase") or "phase unattributed"]
        if row.get("receipted"):
            notes.append("receipted")
        if row.get("curator_amend"):
            notes.append("a curator's amend")                  # #3702: not the model's deletion
        elif row.get("amended_after_model_removal"):
            notes.append("amended by a curator after the model removed it")
        elif row.get("curator_amend_ambiguous"):
            notes.append("an amend on its list may have emptied it (ambiguous)")   # #3802
        if row.get("named_by_core_finding"):
            notes.append("named by a core-only finding")
        if row.get("mentioned_in_finding_text"):
            notes.append("its slot is mentioned in a finding's text")
        if row.get("source_review"):
            notes.append(f"source review: {row['source_review']}"
                         + (", only a finding's free-text slot names it" if row.get("supported_slot_only") else ""))
        where = row.get("relocated_candidate")
        if where:
            # Reported only (#3223): where its words recur, not proof they survive.
            notes.append(f"its words recur at {where['to']} ({where['share']:.0%}"
                         + (", source_caveats: a change of standing" if where["change_of_standing"] else "") + ")")
        # Unsorted: the summary says why — no audit, or one that could not be read (#3153).
        click.echo(f"   {'✗ unfounded' if sorted_ else '? deleted, unsorted'} {row['path']} ({', '.join(notes)})")
    for cls in ("unfounded", "unsorted"):
        if block.get(f"{cls}_paths_truncated"):
            click.echo(f"   … and {block[f'{cls}_paths_truncated']} more {cls} value(s) not listed")
    if show_flattened:
        for row in block["flattened_paths"]:
            caveat = ", source_caveats only" if row.get("into_source_caveats") else ""
            if row.get("low_confidence"):
                # #3367: where a coincidence is likeliest, and whether a finding would found it.
                covered = {True: ", a finding covers it", False: ", no finding covers it"}
                caveat += ", low confidence: " + " and ".join(row["low_confidence"]) + covered.get(row.get("founded"), "")
            click.echo(f"   ~ {row['path']} → {row['into']} ({row.get('phase') or 'phase unattributed'}{caveat})")
        if block.get("flattened_paths_truncated"):
            click.echo(f"   … and {block['flattened_paths_truncated']} more flattened value(s) not listed")
    if show_rewritten:
        for row in block["rewritten_paths"]:
            state = {True: "founded", False: "unfounded"}.get(row.get("founded"), "unsorted")
            # #3366: a rewrite of the write-time normaliser's form, or at a curator's amend.
            whose = "".join([f", the normaliser's {row['normaliser']} form" if row.get("normaliser") else "",
                             ", a curator's amend" if row.get("curator_amend") else "",
                             ", amended by a curator after the model rewrote it"
                             if row.get("amended_after_model_rewrite") else ""])
            click.echo(f"   ≠ {state} {row['path']} → {row['at']} ({row.get('phase') or 'phase unattributed'}{whose})")
        if block.get("rewritten_paths_truncated"):
            click.echo(f"   … and {block['rewritten_paths_truncated']} more rewritten value(s) not listed")


@review.command("disposition")
@click.option("--method", default=None, help="run directory family; defaults to the one the label lives in (claudecode_agent or claudecode_api, #934)")
@click.option("--label", required=True)
@click.option("--project", callback=project_choice, required=True)
@click.option("--item", default=None, help="the review item this disposes of (e.g. slot-008, rule-01)")
@click.option("--issue", type=click.IntRange(min=1), default=None,
              help="instead of --item: the number of the issue that holds a finding no review item carries")
@click.option("--found-by", default=None, help="with --issue: what found it (e.g. 'source check of 2026-12-26')")
@click.option("--disposition", type=click.Choice(["retain", "amend"]), required=True)
@click.option("--note", required=True, help="why: what the finding was and what this disposition rests on")
@click.option("--path", "slot_path", default=None, help="amend: the slot path whose value the replacement changes")
@click.option("--replace", "old", default=None,
              help="amend: the text to replace, matched across the file's line wrapping; must occur once")
@click.option("--with", "new", default=None, help="amend: the replacement text")
@click.option("--execute", is_flag=True, help="write; without it, report what would change")
def disposition(method, label, project, item, issue, found_by, disposition, note, slot_path, old, new, execute):
    """Record a curator's disposition of one finding about a record (#903).

    Name the finding with `--item`, or, when no item of the review carries it,
    with `--issue` and `--found-by` (#7205). The second kind is recorded under
    `finding`, without an item or a verdict, and needs no review.

    `retain` documents a finding and leaves the record as generated — the
    review block is the record of the defect. `amend` applies one literal
    replacement to the full record (and the core record where it carries the
    same text), records both files' sha256 before and after, and recomputes
    the record's check blocks so they describe the amended bytes. Either way
    the act is written under `dispositions` in the provenance record: a
    generated record edited by hand without that entry is indistinguishable
    from one the generator wrote.

    Evaluations and reviews that predate an amendment are not re-attributed:
    the entry names them as predating it.

    \f

    RunSpec boundary: validated-caller

    RunSpec precondition: The command selects the saved review/provenance artifacts and
    rebuilds inspection evidence through review_pack; reviewed edits do not turn any
    reconstructed replay spec into launch authority.
    """
    from data_sheets_schema.cli.provenance import _require_repo_root_cwd
    _require_repo_root_cwd("d4d review disposition")          # a corpus write lands under the cwd (#1685)
    from data_sheets_schema.cli.method import resolve_method
    method = method or resolve_method(label, project)
    import hashlib
    from datetime import datetime, timezone

    import yaml

    from data_sheets_schema.provenance import ProvenanceRecord
    from data_sheets_schema.review_pack import record_paths

    found_by = (found_by or "").strip()
    if (item is None) == (issue is None) or bool(found_by) != (issue is not None):
        raise click.ClickException("name the finding with --item, or with --issue and --found-by together")
    prov = _provenance(method, label, project)
    if not prov.exists():
        raise click.ClickException(f"no provenance record at {prov}")
    paths = record_paths(prov)
    entry: dict = {"disposition": disposition, "note": note,
                   "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                   "recorded_by": "d4d review disposition"}
    if issue is not None:
        entry = {"finding": {"issue": issue, "found_by": found_by}, **entry}
        click.echo(f"   issue {issue} ({found_by}) → {disposition}")
    else:
        if not paths["review"].exists():
            raise click.ClickException(f"no review at {paths['review']}; --item answers a review finding "
                                       "(--issue and --found-by name one from elsewhere)")
        from data_sheets_schema.review_pack import UnreadableYAML, _load_mapping
        try:
            rev = _load_mapping(paths["review"])
        except UnreadableYAML as exc:
            raise click.ClickException(str(exc)) from exc
        found = next((i for i in (rev.get("items") or []) if isinstance(i, dict) and i.get("id") == item), None)
        if found is None:
            raise click.ClickException(f"{paths['review']} has no item {item!r}")
        entry = {"item": item, "verdict": found.get("verdict"), **entry}
        click.echo(f"   {item} ({found.get('verdict')}) → {disposition}")

    if disposition == "amend":
        import re

        from data_sheets_schema.evaluation_lookup import evaluations_of_record
        from data_sheets_schema.receipts import _resolve_value, populated_leaves
        if not old or new is None or not slot_path:
            raise click.ClickException("amend needs --path, --replace and --with")
        if old == new:
            raise click.ClickException("--replace and --with are identical; nothing to amend")
        # The records are the model's own YAML text, wrapped at its width and
        # not round-tripped by any dumper; the edit is on the raw text, with
        # each whitespace run in --replace matching any run in the file, and
        # is proven afterwards by the parse: exactly one leaf differs, at
        # --path, and it differs by exactly this replacement.
        pattern = re.compile(r"\s+".join(re.escape(part) for part in old.split()))

        def flat(value) -> str:
            return " ".join(str(value).split())

        def leaf(value, edited=False) -> list[str]:
            """The value with its whitespace flattened and, when `edited`, with the
            replacement applied. A list is read member by member: its printed form
            changes its quotation marks with the text inside (#7205)."""
            members = [flat(v) for v in (value if isinstance(value, list) else [value])]
            at = next((i for i, v in enumerate(members) if flat(old) in v), None) if edited else None
            if at is not None:
                members[at] = members[at].replace(flat(old), flat(new), 1)
            return members

        files = {}
        for name in ("full", "core"):
            p = paths[name]
            if not p.exists():
                continue
            text = p.read_text(encoding="utf-8")
            hits = list(pattern.finditer(text))
            if name == "full" and len(hits) != 1:
                raise click.ClickException(f"--replace occurs {len(hits)} time(s) in {p}; an amendment names one place")
            if len(hits) > 1:
                raise click.ClickException(f"--replace occurs {len(hits)} times in {p}; refusing an ambiguous edit")
            if not hits:
                click.echo(f"   {name}: the text does not occur; left as it is")
                continue
            m = hits[0]
            amended = text[:m.start()] + new + text[m.end():]
            try:
                before_doc, after_doc = yaml.safe_load(text), yaml.safe_load(amended)
            except yaml.YAMLError as exc:
                raise click.ClickException(f"the amended {p.name} does not parse as YAML: {exc}") from exc
            leaves_b, leaves_a = dict(populated_leaves(before_doc)), dict(populated_leaves(after_doc))
            changed = {k for k in set(leaves_b) | set(leaves_a) if leaves_b.get(k) != leaves_a.get(k)}
            if changed != {slot_path}:
                raise click.ClickException(
                    f"{p.name}: the edit changes {sorted(changed) or 'nothing'}, not exactly {slot_path!r}; "
                    "the replacement crosses a value boundary or names the wrong path")
            if leaf(_resolve_value(after_doc, slot_path)[1]) != leaf(_resolve_value(before_doc, slot_path)[1], edited=True):
                raise click.ClickException(f"{p.name}: the value at {slot_path} after the edit is not the value "
                                           "before it with the replacement applied")
            files[name] = {"path": str(p), "sha256_before": hashlib.sha256(text.encode("utf-8")).hexdigest(),
                           "sha256_after": hashlib.sha256(amended.encode("utf-8")).hexdigest(), "_text": amended}
            click.echo(f"   {name}: one occurrence at {slot_path} → will be replaced")
        scored, unreadable = evaluations_of_record(paths["full"], paths["core"],
                                                   project=project, method=method, label=label)
        entry.update({"path": slot_path, "replace": old, "with": new,
                      "files": {k: {kk: vv for kk, vv in v.items() if kk != "_text"} for k, v in files.items()},
                      "evaluations_predating": scored,
                      "reviews_predating": [str(paths[k]) for k in ("review", "review_b") if paths[k].exists()]})
        click.echo(f"   {len(scored)} saved evaluation(s) scored the text before this edit")
        if unreadable:
            entry["evaluations_unreadable"] = unreadable
            click.echo(f"   ⚠️  {len(unreadable)} evaluation file(s) could not be read; "
                       "whether they scored this record is unknown")
    if not execute:
        click.echo("   dry run; re-run with --execute to write")
        return

    def append_entry() -> None:
        rec = yaml.safe_load(bc._split_header(prov.read_text(encoding="utf-8"))[1]) or {}
        rec.setdefault("dispositions", []).append(entry)
        ProvenanceRecord(data=rec).write(prov)

    if disposition == "amend":
        # The records are written and the entry recorded in one step before
        # anything that can fail: an amended record with no `dispositions`
        # entry is the #657 laundering (#907 review). The recompute and the
        # re-validation follow; if either raises, the entry already names
        # the edit and gains the error.
        from data_sheets_schema.schema_cache import forget
        for v in files.values():
            Path(v["path"]).write_text(v["_text"], encoding="utf-8")
            forget(Path(v["path"]))                # a reader must not be served what this replaced (#1204 review, S2)
        append_entry()
        try:
            # the check blocks now describe bytes the run did not write:
            # recompute the ones that read the records (grounding only where
            # the bundle has not drifted — compute() decides; apply() never
            # erases a checked block), never the review block
            blocks = bc.compute(prov)
            bc.apply(prov, {k: v for k, v in blocks.items() if k != "review"}, overwrite=True)
            click.echo("   check blocks recomputed on the amended records")
            # The validation verdict pins the artifacts' md5s (#426), so the
            # amended files would report STALE — the signal for an edit
            # nobody recorded. This edit is recorded, so the verdict is
            # refreshed in the same act, naming this command.
            from data_sheets_schema.api_runner import RunSpec, revalidation_block, validate_outputs
            spec = RunSpec(project=project, arm="", method=method,
                           bundle=Path("data/preprocessed/concatenated") / f"{project}_preprocessed.txt", label=label)
            problems = validate_outputs(spec)
            rec = yaml.safe_load(bc._split_header(prov.read_text(encoding="utf-8"))[1]) or {}
            rec["validation"] = revalidation_block(spec, problems, rec, recorded_by="d4d review disposition",
                                                   record_path=prov, identity=(project, method, label))
            found = rec["validation"].get("problems") or []      # the term result counts as well
            rec["dispositions"][-1]["validation_after"] = "valid" if not found else f"{len(found)} problem(s)"
            ProvenanceRecord(data=rec).write(prov)
            click.echo(f"   re-validated: {rec['dispositions'][-1]['validation_after']}")
        except Exception as exc:                                     # noqa: BLE001
            rec = yaml.safe_load(bc._split_header(prov.read_text(encoding="utf-8"))[1]) or {}
            rec["dispositions"][-1]["error"] = f"{type(exc).__name__}: {str(exc)[:200]}"
            ProvenanceRecord(data=rec).write(prov)
            raise click.ClickException(f"amended and recorded, but the recompute/re-validation failed: {exc}; "
                                       "run `d4d provenance backfill-checks --overwrite` and "
                                       "`d4d runs validate --recheck` for this record") from exc
    else:
        append_entry()
    click.echo(f"   ✓ disposition written to {prov}")


@review.command("agree")
@click.option("--method", default=None, help="run directory family; defaults to the one the label lives in (claudecode_agent or claudecode_api, #934)")
@click.option("--label", required=True)
@click.option("--project", callback=project_choice, required=True)
@click.option("--write", is_flag=True, help="write the reliability block into the provenance record's review block")
def agree_cmd(method, label, project, write):
    """Test-retest agreement between {P}_review.yaml and {P}_review_b.yaml
    against the same committed pack: percent agreement, Cohen's kappa on the
    affirmative/adverse/cannot_tell trichotomy, and every disagreement."""
    from data_sheets_schema.cli.method import resolve_method
    method = method or resolve_method(label, project)
    import hashlib

    import yaml

    from data_sheets_schema.provenance import ProvenanceRecord
    from data_sheets_schema.review_pack import agree, check_review, record_paths
    prov = _provenance(method, label, project)
    if not prov.exists():
        raise click.ClickException(f"no provenance record at {prov}")
    paths = record_paths(prov)
    for k in ("pack", "review", "review_b"):
        if not paths[k].exists():
            raise click.ClickException(f"missing {paths[k]}")
    from data_sheets_schema.review_pack import UnreadableYAML, _load_mapping
    try:
        pack_raw = paths["pack"].read_bytes(); b_raw = paths["review_b"].read_bytes()
        pack = _load_mapping(paths["pack"], raw=pack_raw)
        a = _load_mapping(paths["review"])
        b = _load_mapping(paths["review_b"], raw=b_raw)                 # the bytes rated are the bytes hashed (round-9 review, M-R9-2)
    except UnreadableYAML as exc:
        raise click.ClickException(str(exc)) from exc
    from data_sheets_schema.review_pack import pack_shape_problem
    shape = pack_shape_problem(pack)
    if shape:
        raise click.ClickException(f"{paths['pack']} is not a review pack: {shape}")   # not the review's fault (round-9 review, SF-R9-1)
    pack["_sha256"] = hashlib.sha256(pack_raw).hexdigest()
    # A rating pair is only as good as its ratings: an invalid review
    # (duplicate ids, out-of-vocabulary verdicts, unknown items) must not
    # silently enter a reliability figure (#861).
    for name, rev in (("review", a), ("review_b", b)):
        checked = check_review(pack, rev)
        bad = checked["findings"]
        if bad:
            raise click.ClickException(
                f"{paths[name]} has {len(bad)} check finding(s) "
                f"(first: {bad[0].get('kind')}); fix the review before pairing")
        for f in checked.get("reported") or []:                 # a reviewer version is argued from *when* (#1097, #1057)
            click.echo(f"   ⚠️  {name}: " + ", ".join(f"{k}={v}" for k, v in f.items()))
    rel = agree(pack, a, b)
    click.echo(f"   paired {rel['paired_items']} · class agreement {rel['percent_class_agreement']}% · "
               f"exact {rel['percent_exact_agreement']}% · kappa {rel['kappa_class']} · "
               f"adverse {rel['adverse_a']} vs {rel['adverse_b']}")
    for d in rel["disagreements"]:
        click.echo(f"   ≠ {d['id']} ({d['kind']}): {d['a']} vs {d['b']}")
    if write:
        import yaml as _y
        rec = _y.safe_load(bc._split_header(prov.read_text(encoding="utf-8"))[1]) or {}
        if not isinstance(rec.get("review"), dict):
            raise click.ClickException("no review block to attach reliability to; run `d4d review check --write` first")
        rec["review"]["reliability"] = {**rel,
            "review_b_sha256": hashlib.sha256(b_raw).hexdigest(),
            "recorded_by": "d4d review agree"}
        ProvenanceRecord(data=rec).write(prov)
        click.echo(f"   ✓ reliability written into {prov}")


@review.command("absence-lint")
@click.option("--record", "records", multiple=True, required=True,
              type=click.Path(exists=True, dir_okay=False, path_type=Path),
              help="a full or core record YAML; repeatable")
@click.option("--json", "as_json", is_flag=True, help="print one JSON result per record, as a list")
def absence_lint_cmd(records, as_json):
    """Bundle-wide absence claims and record self-narration in a record's
    free text (#2919): each phrase the registered lexicon matches in a
    `description`, `notes`, `source_caveats` or `*_details` leaf, by class, at
    its JSON pointer. Read-only and never gating: a record with matches still
    exits 0. A match is a regex hit, not a reviewed finding."""
    import json

    from data_sheets_schema import absence_lint
    from data_sheets_schema.lexicon import LexiconError, load
    try:
        lexicon = load(absence_lint.LEXICON)
        results = [absence_lint.lint_path(p, lexicon) for p in records]
    except (LexiconError, ValueError, OSError, yaml.YAMLError) as exc:
        raise click.ClickException(str(exc)) from exc
    if as_json:
        click.echo(json.dumps(results, indent=2, ensure_ascii=False))
        return
    click.echo(f"   {lexicon.instrument} · sha256 {lexicon.sha256[:12]}… · not gating")
    for r in results:
        click.echo(f"{r['record']}")
        click.echo(f"   {r['leaves']} free-text leaves · " + " · ".join(
            f"{cls} {c['phrases']} phrase(s) in {c['leaves']} leaf/leaves" for cls, c in r["by_class"].items()))
        for h in r["hits"]:
            text = h["text"] if len(h["text"]) <= 100 else h["text"][:97] + "…"
            click.echo(f"   {h['pointer']}  {h['class']}  {','.join(h['patterns'])}  \"{text}\"")


@review.command("status-expression")
@click.option("--audit", "audit_file", required=True, type=click.Path(exists=True, dir_okay=False, path_type=Path),
              help="an audit JSON carrying source_review, or a bare source_review object")
@click.option("--record", "record_file", default=None, type=click.Path(exists=True, dir_okay=False, path_type=Path),
              help="the artifact the source_review is bound to; a marker elsewhere in a value then counts")
@click.option("--bundle", "bundle_file", default=None, type=click.Path(exists=True, dir_okay=False, path_type=Path),
              help="the bundle the evidence quotes, to read each quote's context")
@click.option("--chunk-manifest", default=None, type=click.Path(exists=True, dir_okay=False, path_type=Path),
              help="with --bundle: that bundle's chunk manifest; default the one beside it or the study's")
@click.option("--json", "as_json", is_flag=True, help="print the whole result as JSON")
def status_expression(audit_file, record_file, bundle_file, chunk_manifest, as_json):
    """Declared status the claim text does not carry (#2917):
    `status_unexpressed` for a supported claim declared planned or
    in_progress, `planned_evidence_declared_fact` for one declared fact on
    planned evidence; label slots apart.

    Read-only and non-gating: `source_review.check` is unchanged and nothing
    is written. A flag is lexical — see the assurance line it prints.
    """
    import json

    from data_sheets_schema import status_context as sc
    if chunk_manifest is not None and bundle_file is None:
        # The manifest chunks a bundle; without one it would be ignored (#3212).
        raise click.UsageError("--chunk-manifest is read only with --bundle")
    try:
        out = sc.file_status_expression(audit_file, record=record_file, bundle=bundle_file,
                                        chunk_manifest=chunk_manifest)
    except (OSError, UnicodeDecodeError, ValueError, yaml.YAMLError) as exc:
        raise click.ClickException(str(exc)) from exc
    if as_json:
        click.echo(json.dumps(out, indent=2, ensure_ascii=False, default=str))
    else:
        for line in sc.report_lines(out):
            click.echo(line)

@review.command("self-disclaimed")
@click.option("--original", "original", required=True, type=click.Path(exists=True, dir_okay=False),
              help="the record the audit and any receipt were written against (the phase-1 full record)")
@click.option("--final", "final", default=None, type=click.Path(exists=True, dir_okay=False),
              help="the final record: each original flag is followed to it by identity and classified")
@click.option("--audit", "audit", default=None, type=click.Path(exists=True, dir_okay=False),
              help="the audit JSON: removal_declared and named_by_finding come from its findings (needs --final)")
@click.option("--receipt", "receipt", default=None, type=click.Path(exists=True, dir_okay=False),
              help="the coverage receipt for check (b), the person-role predicates, reported in its own bucket")
def self_disclaimed_cmd(original, final, audit, receipt):
    """Typed-container entries whose own prose disclaims their role or
    presence (#2913). Prints JSON; never gating: the exit status is 0
    whenever the inputs were read, whatever is flagged."""
    import json

    from data_sheets_schema import self_disclaimed as sd
    try:
        out = sd.check_files(Path(original), Path(final) if final else None,
                             Path(audit) if audit else None, Path(receipt) if receipt else None)
    except (OSError, UnicodeError, ValueError, yaml.YAMLError) as exc:
        raise click.ClickException(str(exc)) from exc
    click.echo(json.dumps(out, indent=2, ensure_ascii=False))
