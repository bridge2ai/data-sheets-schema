"""Recompute the three post-generation checks for records that predate them.

#544, #546 and #547 landed within a day of each other, each adding a block that
`d4d api run` writes from then on. Nothing gave those blocks to the 122 records
already on disk, so `d4d runs check` reported the whole corpus as unknown —
including the 15 agentic records whose playbook *does* run the pair checker and
whose result is the arm comparison that motivated #544 in the first place.

## A backfilled verdict is a different claim

The runner's block is attested by the run: it was computed from the bytes the
run produced, at the moment it produced them. A backfilled block is computed
today from the bytes on disk now. Where those are the same bytes the two claims
coincide, and where they are not they must not be confused — so every block
this writes carries `recorded_by: backfill_checks`, the same distinction
`backfill-effort` draws between observed and asserted (#448, #470).

## Grounding is not backfillable for a drifted record

59 records name an input bundle whose bytes have since changed (#452). Checking
their identifiers against today's bundle would answer a question about a file
the run never read, and would report as ungrounded values that were in the
bundle when it was consumed — or worse, as grounded values that were not.

Those records get `checked: false` with the drift named. This is the one place
where "we cannot say" is the only honest answer, and it is why this is not a
single pass over everything.

The pair and report checks are unaffected: both read the run's own outputs,
whose staleness is already detectable by their pinned hashes.
"""

from __future__ import annotations

from pathlib import Path
import re
from typing import Any

import yaml

#: Written into every block this produces. The runner writes its own blocks
#: without it, so absence means "attested by the run".
RECORDED_BY = "backfill_checks"

BLOCKS = ("pair_consistency", "report_claims", "report_audit_totals", "grounding", "form", "receipts", "review")


def _schema_sha(path):
    """The schema's sha256, hashed once per process rather than once per
    record: a full pass over the corpus hashed 1.4 MB up to 564 times
    (#1204 review, S4)."""
    from data_sheets_schema.schema_cache import sha256_of
    return sha256_of(path) if path.exists() else None


def _split_header(text: str) -> tuple[str, str]:
    """(leading comment lines, the rest).

    The writer emits two comment lines that `yaml.safe_dump` would drop. They
    are re-emitted verbatim rather than reconstructed, so a record carrying
    more than the standard two keeps them.
    """
    lines = text.splitlines(keepends=True)
    i = 0
    while i < len(lines) and (lines[i].startswith("#") or not lines[i].strip()):
        i += 1
    return "".join(lines[:i]), "".join(lines[i:])


def record_paths(provenance: Path) -> dict[str, Path]:
    """The artifacts a provenance record describes, from its own location.

    The core record and the report sit beside it under `{method}_core/{label}/`;
    the full record is under `{method}/{label}/`. Derived rather than read from
    the record because older records do not all name their outputs.
    """
    label_dir = provenance.parent
    project = provenance.name[: -len("_provenance.yaml")]
    core_method = label_dir.parent.name
    method = core_method[: -len("_core")] if core_method.endswith("_core") \
        else core_method
    full_dir = label_dir.parent.parent / method / label_dir.name
    return {"project": project,
            "core": label_dir / f"{project}_d4d_core.yaml",
            "report": label_dir / f"{project}_reconciliation.md",
            "full": full_dir / f"{project}_d4d.yaml"}


def _declared_spelling(value: Any) -> str | None:
    """A record's own spelling of an input path, when it states one as text."""
    return value if isinstance(value, str) and value else None


def declared_bundle(record: dict[str, Any], provenance: Path | None = None) -> Path | None:
    """The bundle the record says it read, if it says."""
    inputs = record.get("inputs") or {}
    path = inputs.get("bundle_path") or inputs.get("bundle")
    from data_sheets_schema.provenance import recorded_input_path, resolve_record_input
    if path and provenance is not None:
        return resolve_record_input(Path(path), provenance)
    from data_sheets_schema.corpus import anchored                    # `~/…` expands first (issue 7057)
    return anchored(named) if path and (named := recorded_input_path(path)) is not None else None


def compute(provenance: Path, declared: dict[str, set[str]] | None = None,
            only: set[str] | None = None,
            ranges: dict[str, dict[str, str | None]] | None = None, *,
            report_claims_version: int = 8, schema_policy: str = "recorded",
            origin_prior: dict[str, Any] | None = None, recognize_no_removals_sentinel: bool | None = None) -> dict[str, Any]:
    """The check blocks for one record, or reasons they cannot be computed.
    `only` restricts the computation to the named blocks (`--blocks`): the
    receipts and grounding checks read the bundle and every chunk, which
    over the corpus is the difference between minutes and hours when the
    revision being backfilled touches only `form`. `report_claims_version=7`
    explicitly replays historical report measurements; current checks use v8.
    ``schema_policy=legacy_current`` explicitly replays the prior current-schema
    selection and block shape. It is reserved for historical reproduction.
    This function computes blocks without rewriting stored measurements.

    The form and grounding blocks read the identifier rules of the merged
    schema the record names (`schema.full_sha256`, else `full_md5`), not
    today's, and say so under `schema_basis` (#3931): which prefixes were
    declared, and which slots were identifiers or Persons, are facts about
    the schema the run was given. Pair/report rules likewise use the recorded
    full and core schema bytes, with per-file fallback reasons and hashes (#4062).

    The receipts block carries `origin` (#2933, `receipt_origin_record`): no
    transcript is read here, so it is the measurement the record carries
    while it still describes the receipt, else `unknown`. `origin_prior` is
    that measurement where the record no longer holds it -- a re-record
    rewrites the file before its inline checks run.

    RunSpec boundary: validated-caller

    RunSpec precondition: Caller supplies recorded provenance, not a live RunSpec; native receipts reconstruct the explicitly recorded selection through block_for.
    """
    if schema_policy not in {"recorded", "legacy_current"}:
        raise ValueError("schema_policy must be recorded or legacy_current")
    want = (lambda name: only is None or name in only)
    from data_sheets_schema.grounding import GROUNDING_INSTRUMENT, check_run
    from data_sheets_schema.provenance import _md5
    from data_sheets_schema.report_claims import check_report, declared_slots_of, declared_ranges_of
    from data_sheets_schema.run_pair_schema import run_schema_views, SCHEMA_SELECTION_INSTRUMENT
    from contextlib import nullcontext

    text = provenance.read_text(encoding="utf-8")
    record = yaml.safe_load(_split_header(text)[1]) or {}
    paths = record_paths(provenance)
    full, core, report = paths["full"], paths["core"], paths["report"]
    out: dict[str, Any] = {}

    schema_context = (run_schema_views(record if schema_policy == "recorded" else None)
                      if want("pair_consistency") or want("report_claims") else nullcontext(None))
    with schema_context as selected:
        # --- pair consistency -------------------------------------------------
        if not want("pair_consistency"):
            pass
        elif not (full.exists() and core.exists()):
            missing = [str(p) for p in (full, core) if not p.exists()]
            out["pair_consistency"] = {"checked": False, "ran": False,
                                       "reason": f"missing: {', '.join(missing)}",
                                       "recorded_by": RECORDED_BY}
        else:
            from data_sheets_schema.d4d_pair_consistency import (
                pair_schema_from_views, pair_predates_current_schema, validate_pair_data,
            )
            pair = pair_schema_from_views(selected.full, selected.core)
            # The whole point of a backfill is that these pairs are old, so this is
            # exactly where #520 applies and exactly where the first version left
            # it out (#550). Without it, `related_datasets` — added to core after
            # most of the corpus was written — reported as a defect in 70 pairs
            # that could not have carried it.
            moved = False if selected.recovered_pair else pair_predates_current_schema(core)
            # The digest this record states it was generated against, not today's.
            # Where the ledger knows that digest, a slot that demonstrably existed
            # then stays an error; where it does not, `schema_moved` applies
            # broadly as before (#580).
            rep = validate_pair_data(
                yaml.safe_load(full.read_text(encoding="utf-8")) or {},
                yaml.safe_load(core.read_text(encoding="utf-8")) or {}, pair,
                schema_moved=moved,
                run_digest=(record.get("schema") or {}).get("digest_md5"))
            out["pair_consistency"] = {
                "ran": True, "consistent": rep.passed, "errors": len(rep.errors),
                "warnings": len(rep.warnings),
                "identity_slots": len(rep.identity_slots),
                "schema_moved": moved,
                "findings": [{"code": i.code, "path": i.path,
                              "message": i.message[:200]} for i in rep.errors[:20]],
                "findings_truncated": max(0, len(rep.errors) - 20) or None,
                "artifacts": {"full": {"path": str(full), "md5": _md5(full)},
                              "core": {"path": str(core), "md5": _md5(core)}},
                # The schema, not only the records. "The pair is consistent" is a
                # claim about two files *against a set of identity slots*, and
                # those come from the schema — #426 is the same lesson for
                # validation verdicts. Without this, a backfilled verdict cannot
                # be told apart from one reached against a schema that has since
                # moved, which is precisely the question a reader asks of a
                # recomputed result.
                "schema": dict(selected.hashes),
                "schema_basis": selected.basis,
                "schema_selection_instrument": SCHEMA_SELECTION_INSTRUMENT,
                "recorded_by": RECORDED_BY}

        # --- report claims ----------------------------------------------------
        if not want("report_claims"):
            pass
        elif not report.exists():
            out["report_claims"] = {"checked": False,
                                    "reason": "no reconciliation report",
                                    "recorded_by": RECORDED_BY}
        else:
            from data_sheets_schema.report_claims import phase1_snapshot_with_pin_for
            snapshot, snapshot_pin = phase1_snapshot_with_pin_for(core, record=record)
            block = check_report(
                report,
                yaml.safe_load(full.read_text(encoding="utf-8")) if full.exists() else {},
                yaml.safe_load(core.read_text(encoding="utf-8")) if core.exists() else {},
                declared if declared is not None else declared_slots_of(selected.full, selected.core),
                snapshot=snapshot,
                instrument_version=report_claims_version,
                # Both maps derive from the same selected views. Optional caller
                # overrides retain their API, and are separately pinned below.
                ranges=ranges if ranges is not None else declared_ranges_of(selected.core),
                dispositions_expected=bool((record.get("inputs") or {}).get("dispositions_expected")
                                           or (record.get("report_claims") or {}).get("dispositions_expected")), recognize_no_removals_sentinel=(("no_removals_sentinel" in (record.get("report_claims") or {})) if recognize_no_removals_sentinel is None else recognize_no_removals_sentinel))
            # The report, and the two records it makes claims about, and the
            # schema those claims are resolved against (#1085). The runner writes
            # all four; this wrote only the report, so recomputing a block for an
            # instrument revision silently dropped the pins that make its verdict
            # checkable — the same argument the pair block states above, and the
            # same one #426 makes for validation verdicts.
            # Unconditionally, as the runner does: a `md5: null` says the file was
            # absent, while omitting the key would be indistinguishable from a
            # block written before this pinned them at all.
            block["artifacts"] = {
                "report": {"path": str(report), "md5": _md5(report)},
                "full": {"path": str(full), "md5": _md5(full) if full.exists() else None},
                "core": {"path": str(core), "md5": _md5(core) if core.exists() else None},
                "phase1_snapshot": snapshot_pin,
            }
            block["schema"] = dict(selected.hashes)
            block["schema_basis"] = selected.basis
            block["schema_selection_instrument"] = SCHEMA_SELECTION_INSTRUMENT
            if declared is not None or ranges is not None:
                import hashlib
                import json
                overrides = {}
                for name, mapping in (("declared_slots", declared), ("declared_ranges", ranges)):
                    if mapping is not None:
                        canonical = {key: sorted(value) if isinstance(value, set) else value
                                     for key, value in mapping.items()}
                        overrides[name] = hashlib.sha256(json.dumps(
                            canonical, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
                block["schema_overrides"] = {"source": "caller-supplied rule maps",
                                             "sha256": overrides,
                                             "note": "overridden rules are not derived from the selected schema bytes"}
            block["recorded_by"] = RECORDED_BY
            if snapshot_pin and snapshot_pin.get("state") == "unusable":
                block["checked"] = False
                block["reason"] = snapshot_pin["reason"]
            # The expectation is a fact about the run, not about the report:
            # carried on `inputs` (and on the recorded block) by the runner that
            # asked for the table, restored here so a rebuild cannot downgrade a
            # blind row to a tolerated one (#961). Never added to a record that
            # does not carry it.
            if (record.get("inputs") or {}).get("dispositions_expected") \
                    or (record.get("report_claims") or {}).get("dispositions_expected"):
                block["dispositions_expected"] = True
            out["report_claims"] = block

    if schema_policy == "legacy_current":
        for block in out.values():
            for key in ("schema_basis", "schema_selection_instrument", "schema_overrides"):
                block.pop(key, None)

    # --- report audit totals (#4766) --------------------------------------
    audit_path = provenance.parent / "intermediate" / f"{paths['project']}_audit.json"
    audit_pattern = re.compile(re.escape(paths["project"]) + r"_audit(?:_[0-9]+)?\.json")
    audit_candidates = [p for p in audit_path.parent.glob(f"{paths['project']}_audit*.json")
                        if audit_pattern.fullmatch(p.name)]
    inventory = record.get("intermediates")
    portable_audit = isinstance(inventory, list) and any(
        isinstance(entry, dict) and (entry.get("phase") == audit_path.name or (
            isinstance(entry.get("path"), str)
            and audit_pattern.fullmatch(Path(entry["path"]).name)))
        for entry in inventory
    )
    if (only is not None and "report_audit_totals" in only) or (
        only is None and ("report_audit_totals" in record or audit_candidates or portable_audit)
    ):
        from data_sheets_schema.report_audit_totals import check_report_audit_totals
        if not report.exists():
            out["report_audit_totals"] = {"checked": False,
                                          "status": "not_checked",
                                          "reason": "no reconciliation report",
                                          "recorded_by": RECORDED_BY}
        else:
            from data_sheets_schema import snapshot_store
            from data_sheets_schema.usage_ledger import UsageLedgerError
            audit_source = None
            unavailable = None
            try:
                owner_declared = "run" in record or "intermediates" in record
                index = snapshot_store.index_path(provenance.parent, paths["project"])
                has_index = index.exists() or any(index.parent.glob(f"{index.stem}.previous-*.json"))
                if owner_declared or has_index:
                    indexed, snapshot = snapshot_store.read_latest(
                        provenance.parent, paths["project"], audit_path.name,
                        record=record if owner_declared else None)
                else:
                    # Older standalone records carry no snapshot ownership at
                    # all; preserve their single-file fallback. A declared owner
                    # or index always takes the strict path above.
                    indexed, snapshot = False, None
                if snapshot is not None:
                    audit_source = snapshot[1].decode("utf-8")
                elif not indexed:
                    # Match the runner's legacy single-snapshot fallback. An
                    # unowned numbered history must never select its first file.
                    if len(audit_candidates) == 1:
                        audit_source = audit_candidates[0]
            except UsageLedgerError as exc:
                unavailable = f"audit snapshot unavailable: {exc}"
            block = check_report_audit_totals(report, audit_source)
            if unavailable is not None:
                block["reason"] = unavailable
            out["report_audit_totals"] = {
                **block,
                "recorded_by": RECORDED_BY,
            }

    # --- form -------------------------------------------------------------
    # Computed from the records alone, so unlike grounding it is available even
    # where the bundle has drifted (#602).
    if want("form"):
        from data_sheets_schema.grounding import form_facts
        out["form"] = {**form_facts(full, core, record=record), "recorded_by": RECORDED_BY}

    # --- grounding --------------------------------------------------------
    bundle = declared_bundle(record, provenance)
    if not want("grounding"):
        pass
    elif bundle is None:
        out["grounding"] = {"checked": False,
                            # The cause, not only the absence: no bundle named, a relative path
                            # with no recorded base, or a `~/…` this process cannot expand (issue 7128).
                            "reason": _no_bundle_reason((record.get("inputs") or {}).get("bundle_path")
                                                        or (record.get("inputs") or {}).get("bundle")),
                            "recorded_by": RECORDED_BY}
    elif not bundle.exists():
        out["grounding"] = {"checked": False,
                            "reason": f"declared bundle absent: {bundle}",
                            "recorded_by": RECORDED_BY}
    else:
        recorded = ((record.get("inputs") or {}).get("bundle_md5")
                    or (record.get("inputs") or {}).get("bundle_hash"))
        if recorded and _md5(bundle) != recorded:
            # The whole reason this is not one uniform pass. See module docstring.
            out["grounding"] = {
                "checked": False,
                "reason": ("bundle drifted since the run; grounding against "
                           "today's bytes would test a file the run never read"),
                "recorded_by": RECORDED_BY}
        else:
            block = check_run(full, core, bundle, record=record)
            if block.get("checked"):
                # As the record names it, not as this process resolved it:
                # `declared_bundle` anchors a relative declaration to the
                # record's tree, and the absolute result is this checkout's
                # path, not the record's (#6314).
                spelling = _declared_spelling((record.get("inputs") or {}).get("bundle_path")
                                              or (record.get("inputs") or {}).get("bundle"))
                block["artifacts"] = {"bundle": {"path": spelling if spelling is not None else str(bundle),
                                                 "md5": _md5(bundle)}}
                if not recorded:
                    # Not the same claim as a verified match. The bundle is
                    # current *as far as anyone can tell*, which for a record
                    # that pinned no hash is not very far.
                    block["bundle_hash_basis"] = "the record pinned no hash"
            block["recorded_by"] = RECORDED_BY
            out["grounding"] = block
    if "grounding" in out:
        # Includes the refusal branches above, which do not call check_run.
        # Only this newly computed block is labelled; apply still preserves
        # existing measurements unless overwrite is explicitly requested.
        out["grounding"]["instrument"] = GROUNDING_INSTRUMENT

    # --- receipts (#708) --------------------------------------------------
    # Whether the run's procedure wrote a coverage receipt is the record's
    # claim (`inputs.receipt_expected`); the block carries it so the gate can
    # tell "none from a procedure that writes none" from "none from one that
    # does". A receipt that exists is checked either way.
    if want("receipts"):
        from data_sheets_schema.receipts import block_for, receipt_path
        from data_sheets_schema.provenance import resolve_record_input
        from data_sheets_schema.receipt_origin_record import for_assessment
        inputs = record.get("inputs") or {}
        chunks = inputs.get("chunks") if isinstance(inputs.get("chunks"), dict) else None
        declared_mapping = chunks.get("path") if chunks else None
        receipt = receipt_path(provenance.parent, paths["project"])
        # The receipt's origin (#2933) is read from the run's transcript, which
        # no recomputation here holds: a measurement the record carries is kept
        # while it describes the receipt on disk, and otherwise it says unknown.
        if origin_prior is None and isinstance(record.get("receipts"), dict):
            origin_prior = record["receipts"].get("origin")
        assessment = block_for(full, receipt,
                                       bundle, inputs.get("bundle_md5"),
                                       bool(inputs.get("receipt_expected")),
                                       manifest=resolve_record_input(Path(declared_mapping), provenance) if declared_mapping else None,
                                       allow_manifest_discovery=not declared_mapping,
                                       bundle_rel_path=inputs.get("bundle_path"),
                                       record_bundle_sha256=inputs.get("bundle_sha256"),
                                       record_chunks=inputs.get("chunks") if isinstance(inputs.get("chunks"), dict) else None,
                                       snapshot_record=record,
                                       # Both paths above were resolved from these spellings (#6314).
                                       bundle_spelling=_declared_spelling(inputs.get("bundle_path") or inputs.get("bundle")),
                                       manifest_spelling=_declared_spelling(declared_mapping))
        out["receipts"] = {**assessment,
                           "origin": for_assessment(assessment, origin_prior, receipt, full,
                                                    api_path=bool(record.get("api_usage"))),
                           "recorded_by": RECORDED_BY}
    return out


#: Keys a reviewer writes into a check block that no recomputation produces
#: (#856): `pair_consistency.semantic_review` is a supplemental pair review's
#: verdict and evidence. Rebuilding the block from the checker dropped it.
ATTESTATIONS = {"pair_consistency": ("semantic_review",),
                "review": ("reliability",)}          # `review agree --write` (#973)


def carry_attestations(name: str, old: Any, new: Any) -> Any:
    """`new` with the attestation keys of `old` carried forward.

    Bound to what was attested (#969): a review's evidence names the md5s
    of the pair it read. When the new block's `artifacts` differ from the
    old block's, the review is carried marked `stale: true` with the
    `attested_artifacts` it was written against, never re-attributed to a
    pair it never saw.
    """
    if not (isinstance(old, dict) and isinstance(new, dict)):
        return new
    out = dict(new)
    same_pair = old.get("artifacts") == new.get("artifacts")
    for key in ATTESTATIONS.get(name, ()):
        if key in old and key not in out:
            carried = old[key]
            if not same_pair and isinstance(carried, dict):
                carried = {**carried, "stale": True, "attested_artifacts": old.get("artifacts")}
            out[key] = carried
    return out


def apply(provenance: Path, blocks: dict[str, Any],
          overwrite: bool = False, withheld: list[str] | None = None) -> bool:
    """Write the blocks into the record. Returns whether anything changed.
    `withheld`, when given, receives the names of blocks kept because the
    recomputation could not measure what the record already attests.

    Rewrites through `safe_dump` after splitting the leading comments off and
    re-emitting them verbatim, so the header the reader relies on survives.
    """
    text = provenance.read_text(encoding="utf-8")
    header, body = _split_header(text)
    record = yaml.safe_load(body)
    # Refuse rather than write. `safe_load` returning None or a non-mapping for
    # a file with content means the record did not parse as expected, and
    # writing then would replace a provenance record with nothing but the three
    # blocks — losing the run it describes to make room for a note about it.
    if not isinstance(record, dict) or (body.strip() and not record):
        raise ValueError(f"{provenance} did not parse as a mapping; not written")
    changed = False
    for name in BLOCKS:
        if name in record and not overwrite:
            if name == "report_audit_totals":
                from data_sheets_schema.report_audit_totals import INSTRUMENT_VERSION as _RAT_V
                old_rat = record.get(name)
                if isinstance(old_rat, dict) and (old_rat.get("instrument_version") or 0) < _RAT_V:
                    pass
                else:
                    continue
            else:
                continue
        if name not in blocks:
            continue
        # A recomputation that could not measure must never erase a
        # measurement (#907 review): the receipts blocks of three AI_READI
        # canaries — checked and attested at run time — were overwritten
        # with `checked: false / bundle drifted` by a `--blocks receipts`
        # pass over a bundle that had since moved. The attested block is
        # the record of what the run read; today's inability to re-read
        # it is named to the caller (`withheld`), not written over it.
        old, new = record.get(name), blocks[name]
        if ((overwrite or name == "report_audit_totals") and isinstance(old, dict) and isinstance(new, dict)
                and old.get("checked") is True and new.get("checked") is False):
            if withheld is not None:
                withheld.append(name)
            continue
        if name == "receipts" and name not in record:
            # A receipts block saying "none, and none was expected" adds
            # nothing to a record that predates receipts, and writing it into
            # all 235 would be a corpus rewrite with no information in it
            # (#726). Written once there is a receipt, or the run claims one.
            b = blocks[name] or {}
            if not (b.get("checked") or b.get("expected")):
                continue
        record[name] = carry_attestations(name, old, blocks[name])
        changed = True
    if not changed:
        return False
    provenance.write_text(
        header + yaml.safe_dump(record, sort_keys=False, allow_unicode=True),
        encoding="utf-8")
    from data_sheets_schema.schema_cache import forget
    forget(provenance)                             # a reader must not be served what this replaced (#1204 review, S1)
    return True


def summarise(blocks: dict[str, Any]) -> str:
    """A one-line account of what was computed, for the report line. A block
    absent from `blocks` (skipped by `--blocks`) is named as skipped, not
    shown as the dash that means "could not compute"."""
    bits = []
    skipped = [b for b in ("pair_consistency", "report_claims", "form", "grounding", "receipts")
               if b not in blocks]
    if skipped:
        bits.append("skipped " + ",".join(skipped))
    pair = blocks.get("pair_consistency") or {}
    if "pair_consistency" not in blocks:
        pass
    elif pair.get("ran"):
        bits.append("pair ok" if pair.get("consistent")
                    else f"pair {pair.get('errors')} err")
    else:
        bits.append("pair —")
    rep = blocks.get("report_claims") or {}
    if "report_claims" in blocks:
        bits.append(f"report {len(rep.get('findings') or [])}" if rep.get("checked")
                    else "report —")
    gr = blocks.get("grounding") or {}
    if "grounding" not in blocks:
        pass
    elif gr.get("checked"):
        absent = (gr.get("distinct") or gr.get("counts") or {}).get("absent", 0)
        bits.append(f"ungrounded {absent}")
    else:
        bits.append("grounding —")
    fm = blocks.get("form") or {}
    if "form" in blocks and "british_spellings" in fm:
        bits.append(f"british {fm['british_spellings']}")
    # The run's schema is what a form or grounding recompute reads (#3931);
    # one that fell back to today's says so on the report line, not only
    # inside the block.
    from data_sheets_schema.run_schema import TODAY
    fell_back = sorted({b["schema_basis"].get("reason") or "" for b in (fm, gr)
                        if isinstance(b.get("schema_basis"), dict)
                        and b["schema_basis"].get("source") == TODAY})
    if fell_back:
        bits.append(f"{TODAY} read: {'; '.join(fell_back)}")
    rcp = blocks.get("receipts") or {}
    if "receipts" not in blocks:
        pass
    elif rcp.get("checked"):
        # Beside the snippets, the origin split where a transcript was read,
        # now or before (#2933). An origin read from none says nothing here:
        # that is every record the recorder writes during a run, whose line
        # stays as it was.
        from data_sheets_schema.receipt_origin_record import ever_measured, split
        origin = split(rcp)
        bits.append(f"receipts {rcp['chunks']['reviewed']}/{rcp['chunks']['total']} chunks, "
                    f"{rcp['snippets']['verified']}/{rcp['snippets']['total']} snippets"
                    + (f" ({origin['contemporaneous']} contemporaneous, {origin['post_draft']} post-draft)"
                       if origin is not None else " (origin unknown)" if ever_measured(rcp.get("origin")) else ""))
    else:
        bits.append("receipts —" if rcp.get("expected") else "receipts n/a")
    return " · ".join(bits)


def _no_bundle_reason(declared) -> str:
    """Why grounding has no bundle to read (issue 7128)."""
    from data_sheets_schema.provenance import UNEXPANDABLE_HOME_INPUT, is_home_relative
    if not declared:
        return "the record names no input bundle"
    if is_home_relative(declared):
        return f"the input bundle's home-relative path {UNEXPANDABLE_HOME_INPUT}"
    return "the input bundle's relative path has no recorded base"
