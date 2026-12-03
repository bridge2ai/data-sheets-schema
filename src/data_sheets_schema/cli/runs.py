"""Run-tracking commands for the D4D CLI."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import click

from data_sheets_schema.corpus import anchored as _corpus_path

from data_sheets_schema.registry import project_choice, projects_for

from data_sheets_schema.constants import PROJECTS
from data_sheets_schema.runs import RUNTIME_CHOICES


@click.group()
def runs():
    """Track and compare parallel D4D generation runs."""
    pass


@runs.command("telemetry")
@click.option("--label-prefix", required=True,
              help="run label or prefix, e.g. 2026-08-05_claude-opus-5-1m-generic-v3")
@click.option("--method", default=None, help="run directory family; defaults to the one the label lives in (claudecode_agent or claudecode_api, #934)")
@click.option("-o", "--output", type=click.Path(), default=None,
              help="output path; defaults to data/run_telemetry/{label_prefix}.yaml")
@click.option("--findings", "findings_path", type=click.Path(exists=True),
              default=None,
              help="authored findings YAML (list of Finding objects) to merge")
@click.option("--validate", "do_validate", is_flag=True,
              help="linkml-validate the report against the telemetry schema")
def telemetry_cmd(label_prefix, method, output, findings_path, do_validate):
    """Collect per-phase process telemetry into a schema-backed report.

    Harvests provenance api_usage, the reasoning log, repair rounds,
    validation outcomes and what timing evidence exists (see the schema's
    timing_basis for how honest each figure is).
    """
    from data_sheets_schema.cli.method import resolve_method
    method = method or resolve_method(label_prefix)
    import subprocess
    import yaml as _yaml

    from data_sheets_schema.run_telemetry import (
        SCHEMA_PATH, collect_report, load_findings)

    from data_sheets_schema.reasoning import UnreadableLog

    findings = load_findings(Path(findings_path)) if findings_path else None
    try:
        report = collect_report(label_prefix, method=method, findings=findings)
    except UnreadableLog as error:
        raise click.ClickException(str(error)) from error
    if not report["runs"]:
        raise click.ClickException(
            f"no runs with provenance found for prefix {label_prefix!r} "
            f"under method {method!r}")
    out = Path(output) if output else (
        Path("data/run_telemetry") / f"{label_prefix}.yaml")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(_yaml.safe_dump(report, sort_keys=False,
                                   allow_unicode=True), encoding="utf-8")
    click.echo(f"✓ {len(report['runs'])} run(s) -> {out}")
    for r in report["runs"]:
        click.echo(f"   {r['project']:9} rep{r.get('replicate', '?')} "
                   f"{r['validation_state']:9} in={r['total_input_tokens']:,} "
                   f"out={r['total_output_tokens']:,} "
                   f"~${r['approx_cost_usd']:.2f} timing={r['timing_basis']}")
    if do_validate:
        from data_sheets_schema.resources import linkml_validate, resource_path
        res = subprocess.run(
            [*linkml_validate(), "-s", str(resource_path(SCHEMA_PATH)),
             "-C", "RunTelemetryReport", str(out)],
            capture_output=True, text=True, timeout=180)
        if res.returncode != 0:
            raise click.ClickException(
                f"telemetry report failed schema validation:\n"
                f"{(res.stdout + res.stderr).strip()[:800]}")
        click.echo("✓ report validates against d4d_run_telemetry.yaml")


@runs.command("award-numbers")
@click.option("--method", default=None, help="run directory family; defaults to the one the first label lives in (#934)")
@click.option("--label", "labels", multiple=True, help="record labels to read grant_number from; repeat for each")
@click.option("--project", "projects", multiple=True, callback=project_choice, help="default: every project")
@click.option("--bundle-dir", default="data/preprocessed/concatenated", show_default=True,
              help="directory holding {PROJECT}_preprocessed.txt (to run from another root); the crate and healthsheet bundles have their own denominators and this command does not read them")
@click.option("--contexts", is_flag=True, help="print every bundle mention with its source file and context")
def award_numbers_cmd(method, labels, projects, bundle_dir, contexts):
    """NIH award numbers per bundle, and per record under grant_number (#1028).

    The bundle count is mechanical and pinned to the bundle's md5; which of
    those awards fund *this* dataset is a reading the plan note registers,
    and --contexts prints what that reading rests on.
    """
    from data_sheets_schema.awards import NIH_AWARD, bundle_awards, record_award_numbers
    from data_sheets_schema.cli.method import resolve_method
    from data_sheets_schema.runs import full_record_path
    import yaml as _yaml
    projects = list(projects) or projects_for(click.get_current_context())   # the selected registry (#1387)
    method = method or (resolve_method(labels[0]) if labels else None)
    for project in projects:
        bundle = Path(bundle_dir) / f"{project}_preprocessed.txt"
        if not bundle.exists():
            click.echo(f"{project}: no bundle at {bundle}")
            continue
        b = bundle_awards(bundle)
        click.echo(f"{project} (bundle md5 {b['bundle_md5'][:12]}): "
                   + ", ".join(f"{a} ×{n}" for a, n in sorted(b["awards"].items(), key=lambda kv: -kv[1]))
                   + f"  [narrow pattern: {len(b['narrow'])}]")
        if contexts:
            for m in b["mentions"]:
                click.echo(f"   {m['award']} <{m['as_written']}> in {m['source']}\n      …{m['context']}…")
        for label in labels:
            path = full_record_path(method, label, project)
            if not path.exists():
                continue
            rec = _yaml.safe_load(path.read_text(encoding="utf-8")) or {}
            got = record_award_numbers(rec)
            shaped = [g for g in got if NIH_AWARD.fullmatch(g)]
            grounded = [g for g in shaped if g in b["awards"]]
            ungrounded = [g for g in shaped if g not in b["awards"]]
            click.echo(f"   {label}: grant_number → {', '.join(got) if got else '—'}"
                       f" ({len(shaped)} award-shaped; {len(grounded)} of the bundle's {len(b['awards'])}"
                       + (f"; NOT in the bundle: {', '.join(ungrounded)}" if ungrounded else "") + ")")


@runs.command("full-output-baseline")
@click.option("--method", default=None, help="run directory family; defaults to the one the first label lives in (#934)")
@click.option("--label", "labels", multiple=True, required=True, help="a replicate label; repeat for each")
@click.option("--project", "projects", multiple=True, callback=project_choice, help="default: every project")
@click.option("--json", "as_json", is_flag=True)
def full_output_baseline_cmd(method, labels, projects, as_json):
    """Per-project `full` output baseline under `PREDICTION_9_RULE` (#1026),
    printed with the result so the two cannot disagree. No row is computed
    by hand again. Labels must live under one method directory; a set that
    spans `claudecode_agent` and `claudecode_api` is refused, as `runs merge`
    refuses it (#934) — a wrong directory reads as "no record", not as an
    error.
    """
    import json as _json

    from data_sheets_schema.cli.method import resolve_method
    from data_sheets_schema.run_telemetry import PREDICTION_9_RULE, full_output_baseline
    if not method:
        # Resolve what resolves; a label under neither directory is named by
        # the rule's "no row" line rather than aborting the baseline (round
        # 3, S1). Refuse only a resolved set that spans two families.
        found = {}
        for label in labels:
            try:
                found[label] = resolve_method(label)
            except click.ClickException:
                continue
        families = set(found.values())
        if len(families) > 1:
            raise click.ClickException(f"labels live under {sorted(families)}; pass --method")
        if not families:
            raise click.ClickException("none of the labels lives under a claudecode_agent_core, claudecode_api_core, "
                                       "claudecode_direct_core or claudecode_release_core directory; pass --method")   # #2229, #6324
        method = families.pop()
    from data_sheets_schema.reasoning import UnreadableLog
    try:
        base = full_output_baseline(method, list(labels), list(projects) or projects_for(click.get_current_context()))
    except UnreadableLog as error:           # a log line it cannot read, named (#2723)
        raise click.ClickException(str(error)) from error
    if as_json:
        click.echo(_json.dumps(base, indent=2))
        return
    click.echo(f"rule: {PREDICTION_9_RULE}")
    for project, b in base.items():
        click.echo(f"{project}: mean {b['mean']} over {b['n']} replicate(s)"
                   + (f", range {b['min']}–{b['max']}" if b["n"] > 1 else "")
                   + (f"; no row: {', '.join(b['without_a_row'])}" if b["without_a_row"] else ""))
        for r in b["replicates"]:
            if r["output_tokens"] is None:
                click.echo(f"   {r['label']}: — ({r.get('reason')})")
            else:
                # The attempt is printed as text that encodes, whatever a log held (#2904).
                from data_sheets_schema.reasoning import _text
                click.echo(f"   {r['label']}: {r['output_tokens']} (attempt {_text(r['attempt'])}, {r['source']}"
                           + (f", {r['retried']} retried attempt(s) excluded" if r["retried"] else "") + ")")


@runs.command("identifiers")
@click.option("--label", default=None, help="limit to one run label")
@click.option("--method", default=None, help="limit to one method directory")
@click.option("-o", "--output", type=click.Path(), default=None,
              help="write the full per-record report here as YAML")
@click.option("--show", default=8, type=int, show_default=True,
              help="list up to N offending values per affected record")
@click.option("--strict", is_flag=True,
              help="exit non-zero if any identifier cannot be resolved")
def identifiers_cmd(label, method, output, show, strict):
    """Audit identifier syntax across records — the trap the validator misses (#402).

    `trap-inventory` mines validation failures. This is its complement, and the
    defect it finds is the more dangerous kind because it passes: `uriorcurie`
    declares no pattern, so LinkML renders it `{"type": ["string","null"]}` and
    a bare token like `funder_nih` validates exactly as cleanly as a ROR IRI.

    Nothing is repaired here. Adding the pattern would invalidate values in
    records already committed — the right end state, and a migration rather
    than a flag flip. Naming what is out there comes first.
    """
    import sys
    import yaml as _yaml

    from data_sheets_schema import identifiers as ident
    from data_sheets_schema.runs import CONCAT_DIR

    root = _corpus_path(CONCAT_DIR)
    if method:
        root = root / method
    report = ident.audit(root=root)
    if label:
        # Recompute rather than filter in place: the headline must describe
        # exactly the records it is printed above. `slots_audited` describes
        # the schema, not the selection, so it is carried across rather than
        # recomputed — dropping it made the header claim only `id` was checked
        # while the by-slot line below it named others.
        audited = report.get("slots_audited")
        report = ident.summarize(
            [r for r in report["records"] if f"/{label}/" in r["path"]],
            report["prefixes_declared"], report.get("unreadable"))
        report["slots_audited"] = audited

    rows = [r for r in report["records"] if r["offenders"]]
    slots = report.get("slots_audited") or ["id"]
    click.echo(f"🔍 {len(report['records'])} record(s), "
               f"{report['identifiers']} identifier(s), "
               f"{report['prefixes_declared']} declared prefix(es)")
    click.echo(f"   slots with range uriorcurie: {', '.join(slots)}")
    c = report["counts"]
    click.echo(f"   {c[ident.URI]:>6}  absolute IRI")
    # Named separately, never folded into either neighbour (#530). Folded into
    # `uri` it would claim resolvability these do not have; left among the
    # undeclared CURIEs it inflated the unresolvable headline by 1,067 values
    # that need no remedy at all.
    click.echo(f"   {c[ident.URI_UNVERIFIED]:>6}  URI on a no-authority scheme "
               "(urn:, ark:, doi:) — well-formed, resolution not established")
    click.echo(f"   {c[ident.CURIE_DECLARED]:>6}  CURIE on a declared prefix")
    click.echo(f"   {c[ident.CURIE_UNDECLARED]:>6}  CURIE on an undeclared prefix")
    click.echo(f"   {c[ident.BARE]:>6}  bare token — neither IRI nor CURIE")

    if report["unresolvable"]:
        click.echo(f"\n⚠️  {report['unresolvable']} identifier(s) "
                   f"({report['unresolvable_share']:.0%}) across {len(rows)} "
                   "record(s) resolve to nothing:")
        by_slot = report.get("unresolvable_by_slot") or {}
        if by_slot:
            click.echo("   by slot: " + ", ".join(f"{s} {n}"
                                                  for s, n in by_slot.items()))
        for r in rows:
            name = Path(r["path"]).name
            click.echo(f"   {name}  ({len(r['offenders'])} of {r['total']}, "
                       f"mostly {r['dominant']})")
            for o in r["offenders"][:show]:
                click.echo(f"       {o['slot_path']:44} {o['value'][:48]}")
            if len(r["offenders"]) > show:
                # Never a silent cap: a truncated list that does not say it was
                # truncated reads as the whole finding.
                click.echo(f"       … {len(r['offenders']) - show} more "
                           "(raise --show, or use -o for the full report)")
    else:
        click.echo("\n✓ every identifier is an IRI or a CURIE on a declared prefix")

    if report.get("unreadable"):
        click.echo(f"\n·  {len(report['unreadable'])} record(s) could not be parsed")

    if output:
        out = Path(output)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(_yaml.safe_dump(report, sort_keys=False,
                                       allow_unicode=True), encoding="utf-8")
        click.echo(f"\n✓ full report -> {out}")

    if strict and report["unresolvable"]:
        sys.exit(1)


@runs.command("trap-inventory")
@click.option("-o", "--output", type=click.Path(),
              default="data/run_telemetry/trap_slot_inventory.yaml",
              show_default=True)
@click.option("--validate", "do_validate", is_flag=True,
              help="linkml-validate the inventory against the telemetry schema")
def trap_inventory_cmd(output, do_validate):
    """Mine every generated record for validation-failure sites (#360).

    Runs the validator over the whole corpus (slow: one subprocess per
    record) and aggregates findings by normalized slot path and error class.
    """
    from data_sheets_schema.cli.provenance import _require_corpus_root
    _require_corpus_root("d4d runs trap-inventory")   # it scans and writes the implicit corpus (#1721)
    import subprocess
    import yaml as _yaml

    from data_sheets_schema.run_telemetry import SCHEMA_PATH, trap_inventory

    report = trap_inventory()
    out = Path(output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(_yaml.safe_dump(report, sort_keys=False,
                                   allow_unicode=True), encoding="utf-8")
    click.echo(f"✓ {report['records_scanned']} records scanned, "
               f"{report['records_with_errors']} with errors, "
               f"{len(report['traps'])} trap rows -> {out}")
    for t in report["traps"][:12]:
        click.echo(f"   {t['occurrence_count']:>4}x {t['error_class']:18} "
                   f"{t['slot_path']}")
    if do_validate:
        from data_sheets_schema.resources import linkml_validate, resource_path
        res = subprocess.run(
            [*linkml_validate(), "-s", str(resource_path(SCHEMA_PATH)),
             "-C", "TrapSlotInventoryReport", str(out)],
            capture_output=True, text=True, timeout=180)
        if res.returncode != 0:
            raise click.ClickException(
                "inventory failed schema validation:\n"
                + (res.stdout + res.stderr).strip()[:800])
        click.echo("✓ inventory validates against d4d_run_telemetry.yaml")


@runs.command()
@click.option('--label', 'labels', multiple=True,
              help='Run label(s) to archive; repeatable.')
@click.option('--unattested', is_flag=True,
              help='Archive runs with a gap in something that determines the output.')
@click.option('--project', 'project', multiple=True,
              help='Archive only these projects within the labels; repeatable.')
@click.option('--reason', default=None, help='Recorded in the archive README.')
@click.option('--execute', is_flag=True,
              help='Actually move. Without it, only report what would move.')
def archive(labels, unattested, project, reason, execute):
    """Move runs out of analysis into data/ATTIC, without deleting them.

    `discover()` walks data/d4d_concatenated, so a move to ATTIC removes a run
    from every analysis path at once. Nothing is deleted and the layout is
    preserved, so `d4d runs restore` is the same move reversed.

    Selection is by attestation, not by `record_mode`. Archiving everything
    merely "reconstructed" would remove the 2026-07-27 tuned arm, whose records
    pin the bundle by verified md5, the schema, the model and every output hash,
    and whose only gap is the hardware. `--unattested` targets the runs that
    genuinely cannot be placed: the 2026-04 and 2026-07-23 series, whose bundles
    were first committed on 2026-07-28, so the bytes they consumed are
    unverifiable rather than merely unrecorded.

    Prefer `--require-attested` on compare/arm-delta, which excludes the same
    runs per-analysis without moving anything.
    """
    from data_sheets_schema.runs import (
        NO_RECORD, PARTIAL, archive_runs, attestation, discover,
    )

    targets = set(labels)
    unplaceable: set[str] = set()
    if unattested:
        for run in discover():
            # Deterministic mappings are not stochastic generations and carry no
            # generation provenance by design; the validate sweep already skips
            # them for the same reason.
            if run.is_core or run.deterministic:
                continue
            for proj in run.projects:
                # PARTIAL only — never NO_RECORD. This option targets partial
                # attestations, not every record lacking provenance. Derived
                # provenance is supported; the mode and shipping policy do not
                # change this archival selection rule.
                if attestation(run.method, run.label, proj) == PARTIAL:
                    targets.add(run.label)
                    unplaceable.add(proj)

    # Name the projects rather than skipping mixed labels. A label is not a unit
    # of attestation, and an earlier version dropped whole labels to avoid
    # collateral — which left CM4AI's crateonly records in the corpus because
    # CHORUS and VOICE share their label. Moving by project takes exactly the
    # unplaceable records.
    if unattested and not project:
        project = tuple(sorted(unplaceable))
        if project:
            click.echo(f"   archiving only: {', '.join(project)}")
    if not targets:
        # Distinguish "you asked for nothing" from "nothing matched". Reporting
        # a clean corpus as a usage error reads as though the command were
        # invoked wrongly.
        if unattested:
            click.echo("No unattestable runs found — every run in the corpus "
                       "can be placed. Nothing to archive.")
        else:
            click.echo("Nothing selected. Pass --label or --unattested.")
        return

    default_reason = (
        "These runs have a gap in something that determines their output — most "
        "often an input bundle whose consumed bytes cannot be verified, because "
        "the bundles were first committed after the runs executed. Runs whose "
        "provenance was merely reconstructed, but which pin their inputs, "
        "schema, model and outputs, are NOT archived: they can be placed and "
        "reproduced, and only their hardware is unrecorded.")
    res = archive_runs(sorted(targets), reason=reason or default_reason,
                       projects=list(project) or None, dry_run=not execute)
    if res["matched_nothing"]:
        click.echo(f"No records matched. Labels: {', '.join(sorted(targets))}"
                   + (f"; projects: {', '.join(project)}" if project else "")
                   + ".\nNothing was archived and no note was written — check "
                     "the names.")
        return

    verb = "Moved" if execute else "Would move"
    click.echo(f"{verb} {res['count']} record file(s) across "
               f"{len(targets)} label(s) -> {res['archive']}")
    for src, dest in res["moved"]:
        click.echo(f"   {src}")
    if res["would_empty"]:
        click.echo(f"\n{'Removed' if execute else 'Would remove'} "
                   f"{len(res['would_empty'])} emptied director(ies):")
        for d in res["would_empty"]:
            click.echo(f"   {d}")
    if not execute:
        click.echo("\nDry run. Re-run with --execute to move them.")


@runs.command()
@click.option('--label', 'labels', multiple=True,
              help='Run label(s) to restore; default all archived.')
@click.option('--project', 'projects', multiple=True,
              help='Restore only these projects; default all.')
@click.option('--execute', is_flag=True)
def restore(labels, projects, execute):
    """Move archived records back into data/d4d_concatenated."""
    from data_sheets_schema.runs import restore_runs
    res = restore_runs(list(labels), projects=list(projects) or None,
                       dry_run=not execute)
    verb = "Restored" if execute else "Would restore"
    click.echo(f"{verb} {res['count']} record file(s)")
    for src, dest in res["moved"]:
        click.echo(f"   {dest}")
    if not execute and res["count"]:
        click.echo("\nDry run. Re-run with --execute.")


@runs.command("canonical")
@click.option("--project", default=None, help="Report one project only.")
@click.option("--config", default=None,
              help="Only runs whose label starts with this, e.g. "
                   "2026-07-31_claude-opus-5-generic-v2.")
@click.option("--paths-only", is_flag=True,
              help="Print record paths and nothing else, for piping.")
@click.option("--missing", is_flag=True,
              help="List projects that have no canonical record instead.")
@click.option("--runtime", type=click.Choice(list(RUNTIME_CHOICES)), default=None,
              help="Which runtime's canonical (#690); required where a project is marked under more than one.")
def canonical_cmd(project, config, paths_only, missing, runtime):
    """Which record is the datasheet, per project.

    `select` marks a replicate canonical and nothing read the mark (#306), so
    the question it answers was answerable only by someone who knew to open
    provenance. This reads it.

    A project with no eligible replicate is absent rather than guessed at, and
    `--missing` names those — the count that matters for scoping an evaluation
    is how many projects *have* one, which is three of four while no VOICE
    replicate validates (#292).
    """
    from data_sheets_schema.runs import AmbiguousCanonical, canonical_runs

    projects = projects_for(click.get_current_context(), project)

    try:
        found = canonical_runs(config=config, runtime=runtime)
    except AmbiguousCanonical as exc:
        # Naming the configurations, because --config is the answer and the
        # user cannot pass it without knowing what to pass (#308).
        click.echo(f"{exc}", err=True)
        raise SystemExit(2)
    if project:
        found = {k: v for k, v in found.items() if k == project}

    if missing:
        gap = [p for p in projects if p not in found]
        if project:
            gap = [p for p in gap if p == project]
        for p in gap:
            click.echo(p)
        if not gap:
            click.echo("Every project has a canonical record.", err=True)
        return

    if not found:
        click.echo("No canonical record found. Run `d4d runs select --execute`.",
                   err=True)
        raise SystemExit(1)

    if paths_only:
        for entry in found.values():
            for key in ("full", "core"):
                if entry.get(key):
                    click.echo(entry[key])
        return

    for name, entry in found.items():
        click.echo(f"{name}")
        click.echo(f"   label     {entry['label']}")
        click.echo(f"   runtime   {entry.get('runtime') or 'unknown'}")
        click.echo(f"   full      {entry['full']}")
        click.echo(f"   core      {entry['core']}")
        click.echo(f"   chosen    from {entry['candidates']} candidates — "
                   f"{entry['criterion']}")
    gap = [p for p in PROJECTS if p not in found and not project]
    if gap:
        click.echo(f"\nNo canonical record: {', '.join(gap)}", err=True)


def _report_grounding_instruments(rows):
    """Describe stored measurements without recomputing or changing a gate.

    Missing identity means unknown rules, not a proven older implementation.
    A differing token may also be newer than this checkout's instrument.
    """
    from collections import Counter

    import yaml

    from data_sheets_schema.grounding import GROUNDING_INSTRUMENT
    from data_sheets_schema.provenance import record_path_for
    from data_sheets_schema.schema_cache import load_yaml

    current = GROUNDING_INSTRUMENT.split()[0]
    by_instrument = Counter()
    different = []
    for row in rows:
        identity = f"{row['method']}/{row['label']}/{row['project']}"
        try:
            rec = load_yaml(record_path_for(row["project"], row["method"], row["label"]))
        except FileNotFoundError:
            continue                         # no stored block; reported as unrecorded
        except (OSError, UnicodeError, yaml.YAMLError) as exc:
            by_instrument["could not read"] += 1
            different.append(f"{identity} (could not read: {type(exc).__name__})")
            continue
        if not isinstance(rec, dict):
            by_instrument["malformed provenance"] += 1
            different.append(f"{identity} (malformed provenance)")
            continue
        block = rec.get("grounding")
        if not isinstance(block, dict) or not block.get("checked"):
            continue
        instrument = block.get("instrument")
        if instrument is None or (isinstance(instrument, str) and not instrument.strip()):
            name = "none declared"
        elif not isinstance(instrument, str):
            name = "invalid instrument"
        else:
            name = instrument.split()[0]
        by_instrument[name] += 1
        if name != current:
            different.append(f"{identity} ({name})")
    if not by_instrument:
        return
    click.echo("\nⓘ  grounding blocks by instrument: "
               + ", ".join(f"{name} {n}" for name, n in by_instrument.most_common())
               + f" (current {current})")
    if different:
        click.echo("   Missing or different instruments cannot establish comparability "
                   "with the current rules. Stored measurements are unchanged; "
                   "reported, never fatal.")
        for line in different[:40]:
            click.echo(f"     {line}")
        if len(different) > 40:
            click.echo(f"     … {len(different) - 40} more")


@runs.command("check")
@click.option("--method", default=None)
@click.option("--label", default=None)
@click.option("--project", default=None)
@click.option("--strict", is_flag=True,
              help="Exit non-zero if any run fails, for use as a gate.")
def check_cmd(method, label, project, strict):
    """Verify runs satisfy the live-provenance requirement.

    Runs labelled on or after the cutoff must have written their own provenance.
    Earlier runs are reported as not-required rather than failed: 33 of them are
    fully attested despite being reconstructed, and failing those retroactively
    would discard placeable evidence to enforce a rule that postdates them.

    Use `--strict` after a generation run so a missing record fails the step
    rather than being noticed later.

    \f

    RunSpec boundary: validated-caller

    RunSpec precondition: The command selects saved runs and invokes request verification;
    reconstructed RunSpecs are literal historical inspection objects, not generation
    requests.
    """
    from data_sheets_schema.runs import (canonical_prompt_status,
                                         check_provenance,
                                         condition_contradiction,
                                         condition_unfalsifiable, discover,
                                         is_complete,
                                         prompt_condition_mismatch,
                                         requires_request,
                                         verify_request)

    rows = []
    mismatches = []
    requests = []
    uncanonical = []
    condition_contradictions = []                              # #1094
    condition_unchecked = []                                   # stated, and nothing to check it against
    condition_declared = []                                    # label mismatch the launcher declared
    duplicates = []
    stale_sizes = []
    from data_sheets_schema.runs import _prov, header_disagreements, stale_output_sizes
    header_mismatches = []
    pack_pin_drift = []                                        # a record's review pins a pack no longer on disk (#1095)
    profile_disagreements: list[str] = []
    profile_identity_unknown: list[str] = []
    historical_digest_text: list[str] = []
    malformed_records: list[str] = []
    for run in discover():
        if run.is_core or run.deterministic:
            continue
        if method and run.method != method:
            continue
        if label and run.label != label:
            continue
        for proj in run.projects:
            if project and proj != project:
                continue
            if not is_complete(run.method, run.label, proj):
                continue
            # Duplicate mapping keys the validation block recorded (#1029):
            # a standard loader keeps only the last, so a record that
            # carries one is not the record its readers see.
            prov_data = _prov(run.method, run.label, proj)
            if prov_data is None:
                prov_data = {}
            from data_sheets_schema.provenance import record_mapping_problem
            malformed = record_mapping_problem(prov_data)
            if malformed:
                malformed_records.append(f"{run.label}/{proj}: {malformed}")
                continue
            rows.append(check_provenance(run.method, run.label, proj))
            # A record whose profile and digest, or whose stored spec and
            # schema, name different instruments is two records in one:
            # the gate and the readers would disagree (#1581, #1678, #1699).
            from data_sheets_schema.provenance import profile_assessment
            problems, profile_context = profile_assessment(prov_data)
            for problem in problems:
                profile_disagreements.append(f"{run.label}/{proj}: {problem}")
            if profile_context['status'] == 'unknown':
                profile_identity_unknown.append(f"{run.label}/{proj}: {profile_context['reason']}")
            reconstruction = profile_context.get('historical_digest_text')
            if reconstruction is not None:
                historical_digest_text.append(
                    f"{run.label}/{proj}: {reconstruction['status']}: {reconstruction['reason']}")
            # The record's review block pins the pack by sha256; a pack rewritten
            # underneath it (a forced `d4d review pack`) leaves `review.adverse`
            # ranking canonicals on a review of a pack that no longer exists
            # (#1095; #1124 review, SF2). Reported like bundle drift, never fatal.
            # Derived from the record's own location, as `pack_pins` does, not
            # read off the recorded path string: a path recorded absolute, or a
            # check run elsewhere, would report a false `missing` (#1124
            # review, N5; the #713 argument).
            from data_sheets_schema.provenance import record_path_for
            from data_sheets_schema.review_pack import pack_pin_state
            state = pack_pin_state(record_path_for(proj, run.method, run.label))
            if state:
                pack_pin_drift.append({"project": proj, "label": run.label, "state": state})
            # A record whose stated condition its label contradicts (#1094):
            # the `uncanonical` shape for the condition claim, fatal under
            # --strict for the same reason. Records before #1094 state none.
            cc = condition_contradiction(prov_data, run.label)
            if cc and cc.get("declared"):
                condition_declared.append({"project": proj, "label": run.label, **cc})
            elif cc:
                condition_contradictions.append({"project": proj, "label": run.label, **cc})
            elif condition_unfalsifiable(prov_data, run.label):
                condition_unchecked.append({"project": proj, "label": run.label,
                                            "record": (prov_data.get("run") or {}).get("condition")})
            dk = ((prov_data.get("validation") or {}).get("duplicate_keys") or {})
            mism = stale_output_sizes(prov_data)
            if mism:
                stale_sizes.append({"project": proj, "label": run.label, "mismatches": mism})
            # The `#` header restating a setting the request never carried
            # (#1027). Reported, never fatal: the record is right about the
            # dataset and wrong about itself.
            hd = header_disagreements(run.method, run.label, proj)
            if hd:
                header_mismatches.append({"project": proj, "label": run.label, "lines": hd})
            if isinstance(dk, dict) and any(isinstance(ds, list) and ds for ds in dk.values()):
                passed = ((_prov(run.method, run.label, proj) or {}).get("validation") or {}).get("passed")
                duplicates.append({"project": proj, "label": run.label,
                                   "passed": passed,
                                   "keys": [f"{art}: {d.get('key')} at {d.get('path')} "
                                            f"(lines {', '.join(map(str, d.get('lines') or []))})"
                                            for art, ds in dk.items() if isinstance(ds, list)
                                            for d in ds if isinstance(d, dict)]})
            m = prompt_condition_mismatch(run.method, run.label, proj)
            if m:
                mismatches.append({"project": proj, "label": run.label,
                                   "reason": m})
            st, why = verify_request(run.method, run.label, proj)
            if st == "absent" and requires_request(run.label, run.method):
                # Silent before the cutoff, required after it. The gate is
                # otherwise opt-in by omission: an agentic launcher that simply
                # does not pass --prompt-text records nothing, and nothing says
                # so (#419).
                requests.append({"project": proj, "label": run.label,
                                 "status": "missing",
                                 "reason": ("no instruction recorded; render it "
                                            "with `d4d api render-prompt --out` "
                                            "and pass `--prompt-text`")})
            elif st in ("mismatch", "unverifiable"):
                requests.append({"project": proj, "label": run.label,
                                 "status": st, "reason": why})

            # The third comparison (#432). A prompt file edited before the
            # instruction was rendered re-renders to itself, so `verify_request`
            # says `match` and means it. Only the pin can tell that the file was
            # not a published version of its condition.
            cst, cwhy = canonical_prompt_status(run.method, run.label, proj)
            # `pre_registry` is reported like `superseded` and `unpinned`,
            # never failed: the bytes are attested by git at the run's own
            # commit (#399), which the registry could not have pinned because
            # it postdates the run. Failing it would make recovering honest
            # historical evidence worse than leaving the record blank.
            if cst in ("uncanonical", "missing", "unpinned",
                       "superseded", "pre_registry"):
                uncanonical.append({"project": proj, "label": run.label,
                                    "status": cst, "reason": cwhy})

    # Values recorded but not observed (#447). Every record has carried this
    # list since temperature got a basis, and no command read it — so the
    # honest gap-naming landed in a field nobody sees. Counted, never fatal:
    # the point of the list is that these values are usable *with* a caveat,
    # and a gate would collapse that back into a binary.
    import collections
    import yaml as _yaml
    from data_sheets_schema.provenance import record_path_for
    unobserved: collections.Counter = collections.Counter()
    for r in rows:
        p = record_path_for(r["project"], r["method"], r["label"])
        if not p.exists():
            continue
        data = _yaml.safe_load(p.read_text(encoding="utf-8")) or {}
        for entry in data.get("unverified") or []:
            unobserved[entry.get("field") or "unnamed"] += 1

    failed = [r for r in rows if not r["ok"]]
    if stale_sizes:
        # Reported, never fatal (#1021): the size describes, the hash attests.
        click.echo(f"\nⓘ  {len(stale_sizes)} record(s) record an output size that is not the file's "
                   "(sized before a later phase rewrote it, #1021, or reconstructed; the hashes attest the bytes):")
        for r_ in stale_sizes[:12]:
            click.echo(f"     {r_['project']:9} {r_['label']:44} "
                       + ", ".join(f"{m['artifact']} {m['recorded']}→{m['on_disk']}" for m in r_["mismatches"]))
        if len(stale_sizes) > 12:
            click.echo(f"     … and {len(stale_sizes) - 12} more")
    if duplicates:
        # Reported like drift and vacuity, never fatal here (#1035): `--strict`
        # gates attestation — a record that has no provenance, no pinned
        # prompt, no request. A duplicate key is a defect the record's own
        # validation block already states (`passed: false`), the canary
        # gates it, and the record stays usable evidence of the defect.
        click.echo(f"\nⓘ  {len(duplicates)} record(s) carry duplicate mapping keys (#1029) — "
                   "a standard loader keeps only the last value; reported and not fatal:")
        for d in duplicates:
            state = ("INVALID by its own validation block" if d["passed"] is False
                     else f"validation block says passed: {d['passed']} — inconsistent with its own duplicate_keys")
            for k in d["keys"]:
                click.echo(f"     {d['project']:9} {d['label']:44} {k}  [{state}]")
    required = [r for r in rows if r["required"]]
    for r in failed:
        click.echo(f"   ❌ {r['project']:9} {r['label']:44} {r['reason']}")
    click.echo(f"\n{len(rows)} run(s) checked, {len(required)} subject to the "
               f"requirement, {len(failed)} failing"
               + (f"; {len(duplicates)} with duplicate mapping keys (reported)" if duplicates else ""))
    if not failed and not malformed_records:
        click.echo("All runs subject to the live-provenance requirement satisfy it.")

    if unobserved:
        click.echo(f"\nⓘ  {sum(unobserved.values())} value(s) across these runs "
                   "were recorded but not observed:")
        for field, n in unobserved.most_common():
            click.echo(f"     {field:28} {n}")

    # Bundle drift (#452). The mirror of `audit-bundles` one layer up: that asks
    # whether a derived bundle still matches what its inputs produce, this asks
    # whether a record's *declared input* still matches what the record
    # consumed. Reported, never fatal, for the same reason as the counter above
    # — a drifted record is still usable, it just cannot be re-derived from the
    # path it names, and a gate would collapse that distinction.
    from data_sheets_schema.runs import (
        BUNDLE_ABSENT, BUNDLE_CURRENT, BUNDLE_DRIFTED, BUNDLE_UNRECORDED, BUNDLE_UNRESOLVED,
        bundle_drift_detail,
    )
    drift: collections.Counter = collections.Counter()
    drifted_bundles: collections.Counter = collections.Counter()
    for r in rows:
        st, _why, declared = bundle_drift_detail(
            r["method"], r["label"], r["project"])
        drift[st] += 1
        if st in (BUNDLE_DRIFTED, BUNDLE_ABSENT):
            drifted_bundles[Path(declared).name if declared else "unknown"] += 1

    # Verdict schema pins (#433). `validation_status` leaves an unpinned
    # verdict alone, correctly — but that means VALID means two things
    # depending on when it was written, and `d4d runs validate` will not close
    # the gap because it skips a run already VALID. Counted so the gap is a
    # number someone can watch shrink rather than a property nobody can see.
    from data_sheets_schema.runs import (
        VERDICT_ABSENT, VERDICT_PINNED, VERDICT_UNPINNED, verdict_schema_pin,
    )
    pins: collections.Counter = collections.Counter()
    for r in rows:
        pins[verdict_schema_pin(r["method"], r["label"], r["project"])] += 1

    if pins[VERDICT_UNPINNED]:
        click.echo(f"\nⓘ  {pins[VERDICT_UNPINNED]} verdict(s) name no schema "
                   f"({pins[VERDICT_PINNED]} pinned, {pins[VERDICT_ABSENT]} "
                   "have no verdict at all).")
        click.echo("   An unpinned verdict is not wrong; it is unfalsifiable "
                   "by a schema change, so it cannot go STALE.")

    # Replicates generated against different schemas (#517). Every other check
    # here reads one record; this one only exists between records, which is
    # why the 2026-08-11 arm passed --strict with a schema change in the
    # middle of it. Reported for the whole corpus rather than the filtered
    # selection would be misleading, so it uses the same rows as everything
    # else: narrow the filter and you narrow what can be compared.
    from data_sheets_schema.runs import schema_straddle
    straddled = schema_straddle(rows)
    if straddled:
        click.echo(f"\n⚠️  {len(straddled)} replicate series generated against "
                   "more than one schema:")
        for series, by_digest in sorted(straddled.items()):
            click.echo(f"   {series}")
            for digest, labels in sorted(by_digest.items()):
                reps = ", ".join(l.rsplit("_", 1)[-1] for l in labels)
                click.echo(f"     {digest[:8]}  {reps}")
        click.echo("   Each record correctly names the schema it saw. Slot "
                   "counts across the split are not like-for-like.")

    # Playbook drift (#525). The same question as bundle drift, asked of the
    # declared *instructions* rather than the declared input — the playbook is
    # where the uniform decision rules live, so editing one changes the method
    # for every run that follows and left every earlier record attesting to
    # bytes that no longer exist. Reported, never fatal: playbooks are meant to
    # evolve, and a gate would make every improvement a corpus-wide failure.
    from data_sheets_schema.runs import (
        PLAYBOOK_ABSENT, PLAYBOOK_CURRENT, PLAYBOOK_DRIFTED,
        PLAYBOOK_UNRECORDED, playbook_drift,
    )
    books: collections.Counter = collections.Counter()
    book_detail: collections.Counter = collections.Counter()
    for r in rows:
        st, why = playbook_drift(r["method"], r["label"], r["project"])
        books[st] += 1
        if st in (PLAYBOOK_DRIFTED, PLAYBOOK_ABSENT) and why:
            book_detail[why] += 1

    moved = books[PLAYBOOK_DRIFTED] + books[PLAYBOOK_ABSENT]
    if moved:
        click.echo(f"\nⓘ  {moved} record(s) read a playbook whose bytes have "
                   f"since changed ({books[PLAYBOOK_CURRENT]} still match, "
                   f"{books[PLAYBOOK_UNRECORDED]} record no playbook hash):")
        for why, n in book_detail.most_common(6):
            click.echo(f"     {why[:66]:66} {n}")
        click.echo("   The decision rules live in these files, so a record "
                   "that names them cannot be re-derived from them.")

    # Full/core pair consistency (#544). Every other check here reads one
    # file; this reads two together, which is why `linkml-validate` and every
    # gate above passed a v4 arm in which 11 of 12 pairs disagreed. The API
    # path writes "Phase 4 reconciliation: completed" into every core header
    # and never ran the checker that would substantiate it; the agentic
    # playbook runs it, and scored 0 divergent pairs in 15.
    #
    # Reported, never fatal: each record is individually valid and usable, and
    # the whole corpus predates the check, so a gate would fail history.
    from data_sheets_schema.runs import (
        PAIR_CONSISTENT, PAIR_DIVERGENT, PAIR_NOT_RUN, PAIR_STALE,
        PAIR_UNRECORDED, pair_status,
    )
    pairs: collections.Counter = collections.Counter()
    divergent: list[tuple[str, str, int]] = []
    for r in rows:
        st, errs = pair_status(r["method"], r["label"], r["project"])
        pairs[st] += 1
        if st == PAIR_DIVERGENT:
            divergent.append((r["project"], r["label"], errs))

    # What each run said about its own phases (#562). The API path has always
    # written `api_usage`; the agentic path wrote nothing, so its phase
    # structure lived only in prose and no arm comparison could reach it.
    from data_sheets_schema.runs import (
        PHASES_ABSENT, PHASES_API, PHASES_MISSING, PHASES_RECORDED,
        phase_log_status,
    )
    logs: collections.Counter = collections.Counter()
    for r in rows:
        logs[phase_log_status(r["method"], r["label"], r["project"])[0]] += 1
    if logs[PHASES_MISSING]:
        click.echo(f"\n⚠️  {logs[PHASES_MISSING]} agentic run(s) recorded no "
                   "phase log although the playbook directs one and the "
                   "runtime can supply it (#572). Unlike the count below, "
                   "this is a defect rather than a limit.")
    if logs[PHASES_ABSENT]:
        click.echo(f"\nⓘ  {logs[PHASES_ABSENT]} record(s) say nothing about "
                   f"which phases they ran ({logs[PHASES_API]} carry "
                   f"`api_usage`, {logs[PHASES_RECORDED]} a `phase_log`).")
        click.echo("   These predate the phase log; an arm comparison over a "
                   "phase cannot include them.")

    # External identifiers checked against the bundle they were read from
    # (#547). The hardest fabrication class: right answer, no evidence. VOICE
    # rep1's RORs are all correct and none of them is in its bundle.
    from data_sheets_schema.runs import (
        GROUNDED_ALL, GROUNDED_GAPS, GROUNDED_NOT_RUN, GROUNDED_UNRECORDED,
        grounding_status,
    )
    grounds: collections.Counter = collections.Counter()
    ungrounded: list[tuple[str, str, int]] = []
    for r in rows:
        st, n = grounding_status(r["method"], r["label"], r["project"])
        grounds[st] += 1
        if st == GROUNDED_GAPS:
            ungrounded.append((r["project"], r["label"], n))

    if grounds[GROUNDED_GAPS]:
        click.echo(f"\nⓘ  {grounds[GROUNDED_GAPS]} record(s) carry an external "
                   f"identifier that is not in the bundle they read "
                   f"({grounds[GROUNDED_ALL]} recorded as fully grounded, "
                   f"{grounds[GROUNDED_NOT_RUN]} not checked, "
                   f"{grounds[GROUNDED_UNRECORDED]} predate the check):")
        for proj_, label_, n in sorted(ungrounded)[:8]:       # never the options' names (#3521)
            click.echo(f"     {proj_:9} {label_:44} {n} identifier(s)")
        if len(ungrounded) > 8:
            click.echo(f"     … and {len(ungrounded) - 8} more")
        click.echo("   These are generally correct values. Correct is not the "
                   "same as attested, and only the bundle can tell them apart.")
    elif grounds[GROUNDED_UNRECORDED]:
        click.echo(f"\nⓘ  {grounds[GROUNDED_UNRECORDED]} record(s) predate the "
                   "identifier-grounding check (#547).")
    _report_grounding_instruments(rows)

    # Reconciliation reports checked against the record and the schema (#546).
    # The report is what a reviewer reads instead of diffing YAML; nothing
    # checked it against either. In the v4 arm every record that emitted a
    # `distributions` block reported removing it, from the false premise that
    # the slot is not declared — and the blocks are still there.
    from data_sheets_schema.runs import (
        CLAIMS_CLEAN, CLAIMS_CONTRADICTED, CLAIMS_NOT_RUN, CLAIMS_STALE,
        CLAIMS_UNRECORDED, report_claim_status,
    )
    claims: collections.Counter = collections.Counter()
    contradicted: list[tuple[str, str, int]] = []
    for r in rows:
        st, n = report_claim_status(r["method"], r["label"], r["project"])
        claims[st] += 1
        if st == CLAIMS_CONTRADICTED:
            contradicted.append((r["project"], r["label"], n))

    if claims[CLAIMS_CONTRADICTED]:
        click.echo(f"\nⓘ  {claims[CLAIMS_CONTRADICTED]} reconciliation "
                   f"report(s) assert something the record or the schema "
                   f"contradicts ({claims[CLAIMS_CLEAN]} clean, "
                   f"{claims[CLAIMS_NOT_RUN]} not checked, "
                   f"{claims[CLAIMS_STALE]} stale, "
                   f"{claims[CLAIMS_UNRECORDED]} predate the check):")
        for proj_, label_, n in sorted(contradicted)[:8]:
            click.echo(f"     {proj_:9} {label_:44} {n} claim(s)")
        if len(contradicted) > 8:
            click.echo(f"     … and {len(contradicted) - 8} more")
        click.echo("   A report is the audit trail read instead of the diff. "
                   "These claims are decidable and were never decided.")
    elif claims[CLAIMS_UNRECORDED]:
        click.echo(f"\nⓘ  {claims[CLAIMS_UNRECORDED]} record(s) predate the "
                   "reconciliation-report check (#546).")

    if pairs[PAIR_STALE]:
        click.echo(f"\nⓘ  {pairs[PAIR_STALE]} pair verdict(s) describe bytes "
                   "that have since changed; the pair is unknown again.")

    if pairs[PAIR_DIVERGENT] or pairs[PAIR_NOT_RUN]:
        click.echo(f"\nⓘ  {pairs[PAIR_DIVERGENT]} record(s) wrote a full/core "
                   f"pair that disagrees ({pairs[PAIR_CONSISTENT]} agree, "
                   f"{pairs[PAIR_NOT_RUN]} could not be checked, "
                   f"{pairs[PAIR_UNRECORDED]} predate the check):")
        for proj_, label_, errs in sorted(divergent)[:8]:
            click.echo(f"     {proj_:9} {label_:44} {errs} error(s)")
        if len(divergent) > 8:
            click.echo(f"     … and {len(divergent) - 8} more")
        click.echo("   Both files validate alone. This is a property of the "
                   "two together, so no single-file gate can see it.")
    elif pairs[PAIR_UNRECORDED]:
        click.echo(f"\nⓘ  {pairs[PAIR_UNRECORDED]} record(s) predate the "
                   "full/core pair check (#544); their pairs are unknown, "
                   "not consistent.")

    stale = drift[BUNDLE_DRIFTED] + drift[BUNDLE_ABSENT]
    if drift[BUNDLE_UNRESOLVED]:
        click.echo(f"\nⓘ  {drift[BUNDLE_UNRESOLVED]} record(s) name relative input bundles "
                   "with no known corpus owner; whether their bytes still match is unknown.")
    if stale:
        click.echo(f"\nⓘ  {stale} record(s) name an input bundle whose bytes "
                   f"have since changed ({drift[BUNDLE_CURRENT]} still match, "
                   f"{drift[BUNDLE_UNRECORDED]} record no hash):")
        for name, n in drifted_bundles.most_common():
            click.echo(f"     {name:44} {n}")
        click.echo("   Each record correctly states the bytes it consumed; the "
                   "path no longer resolves to them.")

    # Receipts instrument drift (#1140): a receipts block names the
    # instrument it was computed under from v2; a corpus comparison must
    # know which records are under which. Reported, never fatal — an older
    # block is a measurement under an older rule, not a defect.
    import yaml as _yaml
    from data_sheets_schema.provenance import record_path_for
    from data_sheets_schema.receipts import RECEIPTS_INSTRUMENT
    current = RECEIPTS_INSTRUMENT.split(" ", 1)[0]
    by_instrument: collections.Counter = collections.Counter()
    behind: list[str] = []
    for r in rows:
        try:
            rec = _yaml.safe_load(record_path_for(r["project"], r["method"], r["label"]).read_text(encoding="utf-8")) or {}
        except Exception as exc:                                   # noqa: BLE001
            # Counted, not swallowed (#1187 review, S5): this is the command
            # whose job is to report what the corpus holds.
            by_instrument["could not read"] += 1
            behind.append(f"{r['label']}/{r['project']} (could not read: {type(exc).__name__})")
            continue
        block = rec.get("receipts")
        if not isinstance(block, dict) or not block.get("checked"):
            continue
        name = (block.get("instrument") or "").split(" ", 1)[0] or "none declared"
        by_instrument[name] += 1
        if name != current:
            behind.append(f"{r['label']}/{r['project']} ({name})")
    if by_instrument:
        click.echo("\nⓘ  receipts blocks by instrument: "
                   + ", ".join(f"{k} {n}" for k, n in by_instrument.most_common())
                   + f" (current {current})")
        for line in behind[:40]:
            click.echo(f"     {line}")
        if len(behind) > 40:
            click.echo(f"     … {len(behind) - 40} more")

    # The options as given: no loop in this command rebinds them (#2970, #3521).
    _report_deterministic_validity(method=method, label=label, project=project)

    # Reported separately from the provenance verdict, and never fatal. A
    # label naming a condition its prompt does not match is a real defect
    # (#420) — but it is a defect in records that already exist, and failing
    # them retroactively would block every gate on history nobody can change.
    # Visible is the point: the 2026-08-07 sweep says `generic-v3` and hashes
    # v1, and nothing said so for three days.
    if mismatches:
        click.echo(f"\n⚠️  {len(mismatches)} run(s) whose label and hashed "
                   "prompt name different conditions (#420):")
        for m in mismatches:
            click.echo(f"   {m['project']:9} {m['label']:44} {m['reason']}")

    # The render gate. A mismatch means the instruction sent was not the one
    # the recorded spec produces — the intervention #419/#422 documented, now
    # detectable rather than merely discouraged. Fatal under --strict, because
    # unlike the label mismatch this is a claim about a run being made now:
    # every record carrying a request hash was written after the field existed.
    bad_requests = [r for r in requests
                    if r["status"] in ("mismatch", "missing")]
    if requests:
        click.echo(f"\n{len(requests)} run(s) whose recorded instruction could "
                   "not be confirmed against its spec:")
        for r in requests:
            mark = "❌" if r["status"] == "mismatch" else "⚠️ "
            click.echo(f"   {mark} {r['project']:9} {r['label']:44} "
                       f"{r['status']}: {r['reason']}")

    # Fatal for `uncanonical` — a run whose prompt was never a published
    # version of its condition — and for `missing`, a run that named a pinned
    # prompt file and hashed nothing for it. `superseded` is a condition that
    # has moved on since, `unpinned` is a file the registry does not cover;
    # both are worth seeing and neither is a defect in the run.
    never_pinned = [r for r in uncanonical
                    if r["status"] in ("uncanonical", "missing")]
    if condition_contradictions:
        click.echo(f"\n❌ {len(condition_contradictions)} record(s) whose `run.condition` is contradicted "
                   "by the prompt they hashed, their label, or the registry (#1094):")
        for r in condition_contradictions:
            who = "; ".join(f"{k}: {v}" for k, v in r["disagrees_with"].items())
            click.echo(f"   {r['project']:9} {r['label']:44} record {r['record']} · {who}"
                       + (f" ({r['basis']})" if r.get('basis') else ""))
    if condition_declared:
        click.echo(f"\n⚠️  {len(condition_declared)} record(s) whose label names another condition, declared "
                   "at launch with --allow-condition-mismatch (#1094) — reported, not failed:")
        for r in condition_declared:
            click.echo(f"   {r['project']:9} {r['label']:44} record {r['record']} · label {r['label_condition']}")
    if condition_unchecked:
        click.echo(f"\n⚠️  {len(condition_unchecked)} record(s) state a condition that neither the prompt "
                   "they hashed nor their label can check (#1094) — reported, not failed:")
        for r in condition_unchecked:
            click.echo(f"   {r['project']:9} {r['label']:44} record {r['record']}")
    if uncanonical:
        click.echo(f"\n{len(uncanonical)} run(s) whose prompt files are not the "
                   "current canonical text of their condition (#432):")
        for r in uncanonical:
            mark = ("❌" if r["status"] in ("uncanonical", "missing")
                    else "⚠️ ")
            click.echo(f"   {mark} {r['project']:9} {r['label']:44} "
                       f"{r['status']}: {r['reason']}")

    if pack_pin_drift:
        click.echo(f"\n⚠️  {len(pack_pin_drift)} record(s) whose review pins a pack that is not the one on disk, "
                   "or whose pin file cannot be read (#1095) — the review block and `runs select`'s review "
                   "rank describe a pack that no longer exists, or nothing that can be checked; redo the "
                   "review, restore the pack, or fix the file:")
        for r in pack_pin_drift:
            click.echo(f"   {r['project']:9} {r['label']:44} pack {r['state']}")
    if header_mismatches:
        click.echo(f"\n⚠️  {len(header_mismatches)} record(s) whose `#` header states a "
                   "setting the request did not carry (#1027):")
        # One line per label and disagreement, with the count of records —
        # 142 per-record rows were a third of the report, and the 44-column
        # label cut dropped the replicate digit (#1027 review, finding 5).
        # A disagreement present on both artifacts of a record prints once,
        # as [full+core] (round 2, note 6).
        grouped: dict[tuple[str, str, str, str], dict[str, set[str]]] = {}
        for h in header_mismatches:
            for ln in h["lines"]:
                key = (h["label"], ln["field"], ln["header"], ln["record"])
                grouped.setdefault(key, {}).setdefault(h["project"], set()).add(ln.get("artifact", "full"))
        for (label_, field, header, record), by_project in sorted(grouped.items()):
            arts = sorted({a for arts in by_project.values() for a in arts})
            tag = "+".join(arts) if all(by_project[p] == set(arts) for p in by_project) else "/".join(arts)
            what = (f"header `{field}: {header}` · record {record}" if field else f"{record}")
            click.echo(f"   {label_}  [{tag}] {what}  ×{len(by_project)} "
                       f"({', '.join(sorted(by_project))})")
        click.echo("   Reported, not failed — the datasheet is wrong about itself, not "
                   "about the dataset. Records written or repaired since #1027 stamp "
                   "the header from the record; a run resumed past its record write "
                   "keeps the header it had.")

    if profile_identity_unknown:
        click.echo(f"\nⓘ  {len(profile_identity_unknown)} record(s) whose historical profile identity "
                   "is not established — reported, not fatal under --strict:")
        for line in profile_identity_unknown[:40]:
            click.echo(f"   {line}")
        if len(profile_identity_unknown) > 40:
            click.echo(f"   … {len(profile_identity_unknown) - 40} more")
    if historical_digest_text:
        click.echo(f"\nⓘ  {len(historical_digest_text)} historical digest-text reconstruction(s). "
                   "Candidate agreement does not attest the consumed implementation or profile:")
        for line in historical_digest_text[:40]:
            click.echo(f"   {line}")
        if len(historical_digest_text) > 40:
            click.echo(f"   … {len(historical_digest_text) - 40} more")
    if profile_disagreements:
        click.echo(f"\n❌ {len(profile_disagreements)} record(s) name two instruments (profile vs digest, or "
                   "stored spec vs schema; #1699) — fatal under --strict:")
        for line in profile_disagreements:
            click.echo(f"   {line}")
    if malformed_records:
        click.echo(f"\n❌ {len(malformed_records)} malformed record(s) — fatal under --strict:")
        for line in malformed_records:
            click.echo(f"   {line}")
    if strict and (failed or bad_requests or never_pinned or condition_contradictions
                   or profile_disagreements or malformed_records):
        raise SystemExit(1)


def _report_deterministic_validity(method, label, project) -> None:
    """The deterministic arms under today's schema (#2970), reported and
    never fatal: the loop above skips them because they carry no generation
    provenance, and the published labels are kept as published (#426/#520),
    so a schema tightening is stated here rather than failed or repaired."""
    import re

    from data_sheets_schema.rocrate_map import verdict_basis
    from data_sheets_schema.runs import (DETERMINISTIC_SCHEMA, INVALID, UNVERIFIED,
                                         VALID, deterministic_validity)
    rows = deterministic_validity(method=method, label=label, project=project)
    if not rows:
        return
    n = {s: sum(r["status"] == s for r in rows) for s in (VALID, INVALID, UNVERIFIED)}
    click.echo(f"\nⓘ  {len(rows)} deterministic-arm record(s) judged against the current schema "
               f"({verdict_basis(Path(DETERMINISTIC_SCHEMA))}): {n[VALID]} valid, "
               f"{n[INVALID]} invalid, {n[UNVERIFIED]} could not be checked (#2970):")
    for r in rows:
        where = f"{r['method']}/{r['label']}"
        if r["status"] == VALID:
            continue
        if r["status"] == UNVERIFIED:
            click.echo(f"     {r['project']:9} {where:44} not checked: {(r['failure'] or '')[:160]}")
            continue
        # The validator's `[ERROR] [<path>/0] ` prefix repeats the row.
        first = re.sub(r"^\[ERROR\] \[[^\]]*\] ", "", r["findings"][0])
        more = f" (+{len(r['findings']) - 1} more)" if len(r["findings"]) > 1 else ""
        click.echo(f"     {r['project']:9} {where:44} {first[:160]}{more}")
        if r.get("failure"):
            # Invalid on a duplicate key read off the text; the schema
            # itself was not checked, so this is not the full account (#3610).
            click.echo(f"     {'':9} {'':44} schema not checked: {r['failure'][:160]}")
    click.echo("   Reported, never fatal: these records keep the verdicts they were "
               "published with (#426/#520); this is what today's schema says of them.")


@runs.command('list')
@click.option('--arm', default=None, help='Filter by arm.')
@click.option('--full-only', is_flag=True, help='Hide the _core companions.')
def list_runs(arm, full_only):
    """List every generation run found on disk."""
    from data_sheets_schema.runs import discover, needs_replicate_label

    found = discover()
    if arm:
        found = [r for r in found if r.arm == arm]
    if full_only:
        found = [r for r in found if not r.is_core]
    if not found:
        click.echo("No runs found."); return

    click.echo(f"{'arm':<23}{'method':<36}{'label':<34}{'index':>6}  projects")
    for r in found:
        if r.deterministic:
            rep = 'det'
        elif r.legacy_revision is not None:
            rep = f'rev{r.legacy_revision}'
        else:
            rep = f'rep{r.replicate}' if r.replicate else '—'
        click.echo(f"{r.arm:<23}{r.method:<36}{r.label:<34}{rep:>6}  "
                   f"{','.join(r.projects)}")

    legacy = [r for r in found if r.legacy_revision is not None]
    if legacy:
        click.echo(f"\n  rev{{N}} = legacy `-r{{N}}` label meaning a REVISION "
                   "(changed pipeline), not a replicate.")
        click.echo("  Those runs are not comparable to each other as samples.")


@runs.command()
@click.option('--method', required=True, help='e.g. claudecode_agent')
@click.option('--project', required=True)
@click.option('--label', 'labels', multiple=True,
              help='Run labels to compare; default all for that method.')
@click.option('--require-live', is_flag=True,
              help='Exclude runs that did not write their own provenance. '
                   'Usually too strict — prefer --require-attested.')
@click.option('--require-attested', is_flag=True,
              help='Exclude runs with a gap in something that determines the output.')
def compare(method, project, labels, require_live, require_attested):
    """Compare slot coverage across replicates of one method."""
    from data_sheets_schema.runs import compare as do_compare, discover

    if not labels:
        labels = [r.label for r in discover() if r.method == method]
    result = do_compare(method, project, list(labels),
                        require_live=require_live,
                        require_attested=require_attested)
    if 'error' in result:
        click.echo(f"❌ {result['error']}", err=True)
        raise SystemExit(1)

    if not result['same_procedure']:
        click.echo("⚠️  THESE ARE NOT REPLICATES — the runs used different "
                   "procedures.\n   Their differences measure the pipeline "
                   "change, not sampling variance.\n")
        for lab, fp in result['procedures'].items():
            desc = fp.get('Generation Method') or fp.get('Agent runtime') or '?'
            click.echo(f"     {lab:<36} {desc}")
        click.echo("")

    if result.get('excluded_not_live'):
        click.echo(f"⚠️  excluded, provenance reconstructed not observed: "
                   f"{', '.join(result['excluded_not_live'])}\n")
    elif result.get('excluded_unattested'):
        click.echo(f"⚠️  excluded, output-determining fields incomplete: "
                   f"{', '.join(result['excluded_unattested'])}\n")
    elif result.get('unattested'):
        click.echo(f"⚠️  {len(result['unattested'])} run(s) cannot be fully "
                   f"placed: {', '.join(result['unattested'])}")
        click.echo("   Re-run with --require-attested to exclude them.\n")
    elif result.get('reconstructed'):
        # Reported even when not excluding: an agreement figure over
        # reconstructed records rests on conditions nobody observed, and the
        # reader should see that without having asked.
        click.echo(f"ℹ️  {len(result['reconstructed'])} of "
                   f"{len(result['provenance_modes'])} runs have reconstructed "
                   f"provenance, but all are fully attested — inputs, schema, "
                   f"model and outputs are pinned.")
        click.echo("   Only the hardware is unrecorded, which cannot affect a "
                   "generation.\n")

    if result.get('excluded_derived'):
        # Say it, rather than letting the record vanish. A silent exclusion
        # leaves the operator to wonder whether the merge ran at all.
        click.echo(f"ℹ️  excluded as derived (built from the runs being "
                   f"compared, so including it would bias the agreement it is "
                   f"measured against): "
                   f"{', '.join(result['excluded_derived'])}\n")

    if result.get('excluded_incomplete'):
        click.echo(f"⚠️  excluded as still running / incomplete: "
                   f"{', '.join(result['excluded_incomplete'])}\n")

    click.echo(f"{project} — {method}")
    for lab, n in result['counts'].items():
        click.echo(f"  {lab:<36} {n:>3} slots")
    click.echo(f"\n  stable across all runs: {len(result['stable'])}")
    click.echo(f"  varying:                {len(result['varying'])}")
    click.echo(f"  agreement:              {result['agreement']:.1%}")
    if result['varying']:
        click.echo(f"\n  slots not present in every run:\n    {', '.join(result['varying'])}")


@runs.command("validate")
@click.option("--method", help="limit to one method (default: all discovered)")
@click.option("--project", help="limit to one project")
@click.option("--label", help="limit to one run label")
@click.option("--recheck", is_flag=True,
              help="re-validate runs whose provenance already records a "
                   "result. This REWRITES verdicts — including stale ones "
                   "whose pins are the record of which schema they were "
                   "reached against (#426); records predating a schema move "
                   "can flip to invalid under rules that postdate them. "
                   "Scope it with --label/--project.")
@click.option("--dry-run", is_flag=True, help="list what would be validated")
def validate_cmd(method, project, label, recheck, dry_run):
    """Record whether each run's records validate, into its provenance.

    `is_complete()` only checks that three files exist, so an invalid record is
    "complete" and gets analysed. Validity is read from provenance rather than
    computed on demand — the corpus holds 100+ records and each validation costs
    seconds, so validating inside `compare()` would make it unusable. This sweep
    populates that field once.

    A run with no recorded result is UNVERIFIED, never assumed valid.

    \f

    RunSpec boundary: validated-caller

    RunSpec precondition: The command selects saved records. A saved specification is
    restored only to check the terms of a record that selected the term check, and never
    to execute or to generate.
    """
    import yaml as _yaml
    from data_sheets_schema.api_runner import (
        ValidationInputs, revalidation_block, validate_outputs,
    )
    from data_sheets_schema.provenance import (
        ProvenanceRecord, record_path_for,
    )
    from data_sheets_schema.runs import (
        UNVERIFIED, discover, is_complete, validation_status,
    )

    targets = []
    for run in discover():
        if run.is_core or run.deterministic:
            continue          # core records are validated with their full pair
        if method and run.method != method:
            continue
        if label and run.label != label:
            continue
        for proj in run.projects:
            if project and proj != project:
                continue
            corpus_dir = run.path.parent.parent
            if not is_complete(run.method, run.label, proj, corpus_dir):
                continue
            status = validation_status(run.method, run.label, proj, corpus_dir)
            # STALE is *not* re-validated by default (#657 review). It
            # conflates two situations, and the default action is wrong for
            # both: a verdict whose schema pin predates a deliberate schema
            # move (#646) is a historical fact to keep — re-validating the
            # 2026-08-11 arm against the anchored doi pattern would flip
            # honest verdicts to invalid (#426) — and a record whose bytes
            # changed after its verdict is evidence of an edit, which wants
            # investigation, not a fresh verdict quietly laundering it.
            # Re-validation of an already-verdicted record is `--recheck`,
            # a deliberate act naming its scope.
            if not recheck:
                if status != UNVERIFIED:
                    continue
                # UNVERIFIED also means an existing verdict's old artifact
                # locations are unavailable. That never authorizes replacing
                # the historical verdict without an explicit --recheck.
                record = record_path_for(proj, run.method, run.label, corpus_dir)
                if record.exists():
                    prior_record = _yaml.safe_load(record.read_text(encoding="utf-8"))
                    prior_verdict = prior_record.get("validation") if isinstance(prior_record, dict) else None
                    if isinstance(prior_verdict, dict) and "passed" in prior_verdict:
                        continue
            targets.append((run.method, run.label, proj, corpus_dir))

    click.echo(f"🔍 {len(targets)} run(s) to validate")
    if dry_run:
        for m, l, p, _ in targets:
            click.echo(f"   {p:9} {m:34} {l}")
        return

    passed = failed = norec = 0
    for m, l, p, corpus_dir in targets:
        spec = ValidationInputs(
            full_path=corpus_dir / m / l / f"{p}_d4d.yaml",
            core_path=corpus_dir / f"{m}_core" / l / f"{p}_d4d_core.yaml")
        problems = validate_outputs(spec)
        rec = record_path_for(p, m, l, corpus_dir)
        icon = "✓" if not problems else "❌"
        click.echo(f"   {icon} {p:9} {l}")
        for q in problems:
            click.echo(f"        {q.get('error','')[:130]}")
        if not rec.exists():
            # Do not invent a provenance record here. It would have to assert a
            # model, inputs and a mode this command cannot observe, which is the
            # class of false claim provenance.py exists to prevent.
            norec += 1
            continue
        data = _yaml.safe_load(rec.read_text(encoding="utf-8")) or {}
        # revalidation_block, not an inline dict: it binds the verdict to the
        # artifacts' hashes so a record edited afterwards reports STALE instead of
        # carrying a verdict about bytes that no longer exist, and it keeps the term
        # result a version 1 run is judged on as well. A run whose terms do not pass
        # is named once more, after the structural line above.
        block = data["validation"] = revalidation_block(spec, problems, data, recorded_by="d4d runs validate",
                                                          record_path=rec, identity=(p, m, l))
        found = block.get("problems") or []
        for q in found:
            if q.get("check") == "term_conformance":
                click.echo(f"   ❌ {p:9} {l}: {q.get('error', '')[:130]}")
        problems = found
        # Rewrite through Record.write so the file keeps its header. Dumping
        # `data` directly loses the two leading comment lines that point a
        # reader at the module defining this format — safe_load drops comments
        # and safe_dump cannot restore them. An earlier sweep stripped them
        # from 97 records this way.
        ProvenanceRecord(data=data).write(rec)
        passed += 1 if not problems else 0
        failed += 1 if problems else 0

    click.echo(f"\n{passed} valid, {failed} invalid, "
               f"{norec} with no provenance record to update")
    if norec:
        click.echo("Runs without a provenance record stay UNVERIFIED. Backfill "
                   "one with `d4d provenance backfill` first.")


def _merge_fitness_scorer(context_path, cache_path, *, project, method, labels, root):
    """Offline opt-in using the existing fitness context and cache loader."""
    import json
    import yaml
    from data_sheets_schema import profiles
    from data_sheets_schema.evidence_score import JudgementContext, LLMSlotFitnessScorer
    from data_sheets_schema.provenance import record_path_for

    def unique_fields(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"duplicate fitness context field: {key}")
            result[key] = value
        return result

    document = json.loads(context_path.read_text(encoding="utf-8"), object_pairs_hook=unique_fields)
    if type(document) is not dict or set(document) != {
            "axis", "model", "rubric", "corpus", "schema", "specification"}:
        raise ValueError("fitness context must contain all six JudgementContext fields")
    context = JudgementContext(**document)
    selected = []
    for label in labels:
        source = yaml.safe_load(record_path_for(project, method, label, root).read_bytes())
        if not isinstance(source, dict):
            raise ValueError("source provenance is not a record")
        schema = source.get("schema") or {}
        if type(schema) is not dict:
            raise ValueError("source provenance schema is not a mapping")
        declared = schema.get("profile")
        # None/omitted is historical absence. Other false-like values are still
        # explicit declarations, not permission to select the study profile.
        if declared is not None and (type(declared) is not str or not declared.strip()):
            raise ValueError(f"source provenance {label!r}: schema.profile must be "
                             "a nonempty profile name or null")
        # Keep exact registered-name lookup, without stringifying malformed
        # values or silently falling back for unknown names.
        selected.append(profiles.profile_named(declared) if declared is not None
                        else profiles.for_record(source))
    if len({profile.name for profile in selected}) != 1:
        raise ValueError("saved fitness merge requires one source profile")
    return LLMSlotFitnessScorer(model=context.model, profile=selected[0],
                                cache_path=cache_path, expected_context=context, cache_only=True)


@runs.command("merge")
@click.option("--method", default=None, help="run directory family; defaults to the one the label lives in (claudecode_agent or claudecode_api, #934)")
@click.option("--project", required=True)
@click.option("--label", "labels", multiple=True,
              help="Replicate labels to merge. Omit to use every replicate of "
                   "--config.")
@click.option("--config", default=None,
              help="Merge every replicate sharing this config prefix, e.g. "
                   "2026-07-31_claude-opus-5-generic-v2.")
@click.option("--out-method", default=None,
              help="Distinct destination method (default: <source method>_merged). "
                   "--method continues to select the contributing runs.")
@click.option("--out-label", default=None,
              help="Label to write the merged record under "
                   "(default: <config>_merged).")
@click.option("--unguarded", is_flag=True,
              help="Merge referent-bearing fields too. Off by default: "
                   "replicates can describe different releases, and splicing "
                   "a version from one into a record built on another states "
                   "something no replicate said.")
@click.option("--execute", is_flag=True,
              help="Write the record. Without this, report and write nothing.")
@click.option("--fitness-context", type=click.Path(exists=True, dir_okay=False, path_type=Path),
              help="Opt in to saved fitness scores with this complete JudgementContext JSON; requires --fitness-cache.")
@click.option("--fitness-cache", type=click.Path(exists=True, dir_okay=False, path_type=Path),
              help="Saved fitness JSONL; misses refuse, and no provider is called. Requires --fitness-context.")
def merge_cmd(method, project, labels, config, out_method, out_label, unguarded, execute,
              fitness_context, fitness_cache):
    """Combine generated replicates into one derived record.

    The historical 2026-07-31 generic-v2 agreement matrix measured
    disagreement on 47-63% of shared slots across projects (outward bounds).

    By default, contested slots use the base replicate's value, or the first
    holder's where the base lacks the slot. Referent-bearing fields stay with
    the base unless --unguarded is requested. Optional --fitness-context and
    --fitness-cache use saved judgments under a checked, pinned instrument;
    a cache miss refuses rather than calling a provider.

    Provenance records the source contributions and selection rule. --method
    selects contributing runs; --out-method selects a distinct destination
    (default: <source method>_merged). Destination preflight does not make the
    record and provenance writes an atomic transaction.

    `d4d runs select` chooses one existing replicate; this command combines
    values. Neither command alone grants shipping approval. #4765 tracks the
    unresolved choice of whether merged records are a supported shipping
    alternative, its conditions, and current-arm verification. Coverage and
    saved-score selection do not replace coherence, current-schema validation,
    derived-core and pair checks.
    """
    if (fitness_context is None) != (fitness_cache is None):
        raise click.ClickException("--fitness-context and --fitness-cache must be supplied together")
    from data_sheets_schema.cli.method import resolve_method
    if method is None:
        found = {resolve_method(lab, project) for lab in (labels or [config])}
        if len(found) != 1:
            raise click.ClickException(f'labels live under {sorted(found)}; pass --method')
        method = found.pop()
    import yaml as _yaml
    from data_sheets_schema.merge import check_merge_destination, union_merge, write_merge

    from data_sheets_schema.runs import CONCAT_DIR
    base_dir = _corpus_path(CONCAT_DIR) / method
    if config and not labels:
        labels = tuple(sorted(
            p.name for p in base_dir.glob(f"{config}_rep*") if p.is_dir()))
    if not labels:
        raise click.ClickException(
            "give --label at least twice, or --config to take every replicate")
    if len(labels) < 2:
        raise click.ClickException(
            f"merging needs at least two replicates; got {len(labels)}")

    records, sources = {}, {}
    for lab in labels:
        path = base_dir / lab / f"{project}_d4d.yaml"
        if not path.exists():
            raise click.ClickException(f"no record at {path}")
        loaded = _yaml.safe_load(path.read_text(encoding="utf-8"))
        if not isinstance(loaded, dict):
            raise click.ClickException(f"{path} is not a record")
        records[lab], sources[lab] = loaded, path

    out = (out_label if out_label is not None else
           f"{(config or labels[0].rsplit('_rep', 1)[0])}_merged")
    destination_method = out_method if out_method is not None else f"{method}_merged"
    target = _corpus_path(CONCAT_DIR) / destination_method / out / f"{project}_d4d.yaml"
    try:
        check_merge_destination(target, sources=sources, project=project,
                                method=destination_method, label=out)
        scorer = (_merge_fitness_scorer(
            fitness_context, fitness_cache, project=project, method=method,
            labels=labels, root=_corpus_path(CONCAT_DIR)) if fitness_context else None)
        result = union_merge(records, project=project, source_paths=sources,
                             guarded=not unguarded, scorer=scorer)
    except (ValueError, OSError) as exc:
        # `check_sources` refuses to combine runs whose conditions cannot be
        # established — a derived record inherits its contributors' standing,
        # so merging an unattested run would launder it. That is a refusal to
        # report, not a crash to print a traceback for.
        raise click.ClickException(str(exc)) from exc

    click.echo(f"{project} — {len(records)} replicates under {method}")
    for lab in sorted(records):
        contributed = sum(1 for v in result.source_of.values() if v == lab)
        click.echo(f"   {lab:52s} {len(records[lab]):3d} slots, "
                   f"{contributed:3d} contributed")
    union = len(result.record)
    best = max(len(r) for r in records.values())
    click.echo(f"   {'merged':52s} {union:3d} slots "
               f"(+{union - best} over the best single replicate)")
    if result.scorer_instrument is not None:
        import json
        click.echo("Pinned fitness context: " + json.dumps(result.scorer_instrument, sort_keys=True))
        click.echo("Saved scores used for contested slots; no provider calls."
                   if result.contested else "No contested slots; saved scorer was not invoked.")
    elif result.contested:
        click.echo(f"\n{result.contested} slot(s) are held by more than one "
                   f"replicate. Without a scorer the base's value is used for "
                   f"each slot it holds; otherwise the first holder in sorted "
                   f"label order is used. This rule does not adjudicate between "
                   f"differing values.")
    if result.guarded:
        click.echo("Referent-bearing fields taken from the base replicate only "
                   f"({result.base}); --unguarded to merge them too.")

    if not execute:
        click.echo(f"\nDry run. Would write {target}")
        click.echo("Re-run with --execute to write it.")
        return
    try:
        write_merge(result, target, sources=sources, project=project,
                    method=destination_method, label=out)
    except (ValueError, OSError) as exc:
        raise click.ClickException(str(exc)) from exc
    click.echo(f"\nWrote {target}")
    click.echo("record_mode: derived — not a generated record. `d4d runs "
               "compare` excludes it from agreement figures and says so, "
               "because it is built from the runs those figures measure.")


def _validates_one(record: Path, schema: str, cls: str) -> bool:
    import subprocess

    from data_sheets_schema.resources import linkml_validate, resource_path
    try:
        return subprocess.run(
            [*linkml_validate(), "-s", str(resource_path(schema)), "-C", cls,
             str(record)], capture_output=True, text=True,
            timeout=300).returncode == 0
    except Exception:                                   # noqa: BLE001
        return False


def _validates(record: Path) -> tuple[bool, str]:
    """Both records a run ships, not just the full one.

    Marking a run canonical marks its core record too, so judging it on the full
    record alone can bless a run that cannot ship half of itself. CM4AI rep1 in
    the 2026-07-31 generic-v2 config is exactly that — full valid, core invalid
    — and it is only excluded today because it loses on coverage (#237).

    Returns (ok, detail) so the report can say *which* record failed; "invalid"
    alone sends the reader to the wrong file.
    """
    full_schema = "src/data_sheets_schema/schema/data_sheets_schema_all.yaml"
    core_schema = "src/data_sheets_schema/schema/data_sheets_schema_core_all.yaml"
    core = (record.parent.parent.parent / f"{record.parent.parent.name}_core"
            / record.parent.name / f"{record.name[:-len('_d4d.yaml')]}_d4d_core.yaml")
    full_ok = _validates_one(record, full_schema, "Dataset")
    if not core.exists():
        return False, "no core record"
    core_ok = _validates_one(core, core_schema, "CoreDataset")
    if full_ok and core_ok:
        return True, "valid"
    if not full_ok and not core_ok:
        return False, "invalid (full and core)"
    return False, f"invalid ({'full' if not full_ok else 'core'})"


@runs.command("select")
@click.option("--method", default=None, help="run directory family; defaults to the one the label lives in (claudecode_agent or claudecode_api, #934)")
@click.option("--project", required=True)
@click.option("--config", required=True,
              help="Config prefix whose replicates are the candidates, e.g. "
                   "2026-07-31_claude-opus-5-generic-v2.")
@click.option("--allow-unverified", is_flag=True,
              help="Consider replicates whose validation status is unknown. "
                   "Off by default: absence of evidence is not validity.")
@click.option("--execute", is_flag=True,
              help="Record the choice in the winner's provenance. Without "
                   "this, report and write nothing.")
@click.option("--ignore-reviews", is_flag=True,
              help="Compatibility flag: reviews are currently reported only (#835).")
@click.option("--supersede-all-runtimes", is_flag=True,
              help="Clear prior canonical marks of every runtime, not only the "
                   "winner's (#690): by default an API-runtime selection leaves "
                   "the agentic arm's canonical in place, and vice versa.")
@click.option("--review-margin", default=None, type=int,
              help="Retired: an adverse-count margin is not a calibrated selection rule (#835).")
def select_cmd(method, project, config, allow_unverified, execute, ignore_reviews, review_margin, supersede_all_runtimes,
               score_policy=None, score_instrument=None, score_receipts=(), score_owner_rulings=None, score_owner_authorization=None, score_series_project=()):
    """Mark one replicate canonical, keeping all of them.

    Selection, not merging. Replicates state different facts on **47-63% of the
    slots they share** (generic-v2, judged equivalence), for a coverage gain
    from merging of 1-5 slots (#229) — and a spliced record can assert a
    participant count from one referent and a DOI from another. A single
    replicate is internally coherent because one generation produced it.

    That figure read 77-98% here until #169 was settled. It was byte equality
    over values that are mostly nested objects of free text, and on these same
    runs it still gives 77-98% — but two records describing one collection
    method in different words are not two facts. Judged on whether the values
    state the same fact, it is 47-63%.

    The decision survives the correction because it never rested on the
    magnitude. Splicing mixes referents whether half the shared slots differ or
    nearly all of them, and the coverage it buys is 1-5 slots either way. What
    the old number did was make the case look stronger than the evidence for
    it, which is worth not repeating.

    The criterion is **validity first, then coverage, then label**. Review
    counts remain visible but cannot gate or rank candidates (#835). The
    recorded calibration did not meet its preregistered reliability bar;
    adjudicating disagreements does not establish a predictive threshold for
    a new review. An arbitrary adverse-count margin cannot supply that missing
    evidence. The current policy is recorded in each new canonical block.

    Nothing is moved or copied. The winner's provenance gains a `canonical`
    block naming every candidate and the criterion, so the choice is auditable
    and reversible.
    """
    _require_score_selection_options(score_policy, score_instrument,
                                     score_receipts, score_owner_rulings, execute=execute, authorization=score_owner_authorization, series_projects=score_series_project)
    if review_margin is not None:
        raise click.ClickException(
            "--review-margin is retired: review metrics are reported only "
            "until a calibrated selection rule is established (#835). "
            "Omit this option to select by validity and coverage.")
    from data_sheets_schema.cli.method import resolve_method
    method = method or resolve_method(config, project)
    import yaml as _yaml
    from data_sheets_schema.runs import (
        CONCAT_DIR, INVALID, UNVERIFIED, VALID, is_complete, term_state, validation_status)
    from data_sheets_schema.provenance import ProvenanceRecord, record_path_for

    base_dir = _corpus_path(CONCAT_DIR) / method
    labels = _selection_labels(base_dir, config, score_policy)
    if len(labels) < 2:
        raise click.ClickException(
            f"selection needs at least two replicates of {config!r}; "
            f"found {len(labels)}")

    def review_adverse(label: str) -> tuple[int | None, str | None]:
        """(adverse, why): the review block's adverse count where the block
        is evidence, else None and the reason — no block, not checked, or
        a checked block with findings or unanswered items, which is not the
        same as no block (#1124 round-9 review, M-R9-1). Absence is not zero adverse."""
        pp = record_path_for(project, method, label, _corpus_path(CONCAT_DIR))
        if not pp.exists():
            return None, "no provenance record"
        try:
            rec = _yaml.safe_load(pp.read_text(encoding="utf-8")) or {}
        except (_yaml.YAMLError, OSError, UnicodeDecodeError):
            return None, "provenance record unreadable"
        from data_sheets_schema.review_pack import review_evidence, review_evidence_why
        block = rec.get("review") if isinstance(rec, dict) else None
        return review_evidence(block), review_evidence_why(block)

    candidates = []
    adverse_of: dict[str, int | None] = {}
    evidence_why: dict[str, str | None] = {}
    for label in labels:
        adverse_of[label], evidence_why[label] = review_adverse(label)
        record = base_dir / label / f"{project}_d4d.yaml"
        if not record.exists():
            candidates.append((label, None, "no record", 0, "no record", "no record"))
            continue
        if not is_complete(method, label, project, _corpus_path(CONCAT_DIR)):
            candidates.append((label, record, "incomplete", 0, "incomplete", "incomplete"))
            continue
        loaded = _selection_record_mapping(record, score_policy)
        slots = len(loaded) if isinstance(loaded, dict) else 0
        # Validate now, rather than reading the status recorded at generation
        # time. `compare()` reads the record because it runs over 100+ runs in
        # an analysis hot path; selection touches three and happens once, so it
        # can afford the truth. It matters: the schema has moved since these
        # runs, and CM4AI rep1 is recorded `invalid` but validates against the
        # current schema — the DataCite alignment admits a value that was
        # rejected when the run was made. Selecting on the stale claim would
        # have excluded a perfectly good record.
        ok, detail = _selection_live_validation(record, loaded, score_policy)
        live = VALID if ok else INVALID
        # The live check covers the structure. A run that selected the term check is judged on
        # its recorded term result too, about the files as they are now.
        terms = term_state(method, label, project, _corpus_path(CONCAT_DIR))
        if terms not in (None, "pass"):
            # `--allow-unverified` accepts a run with no structural verdict on record. It does not
            # waive the term check that the run itself selected.
            live, detail = INVALID, f"{detail}; terms {terms}"
        recorded = validation_status(method, label, project, _corpus_path(CONCAT_DIR))
        candidates.append((label, record, live, slots, recorded, detail))

    accept = {VALID} | ({UNVERIFIED} if allow_unverified else set())
    eligible = [c for c in candidates if c[2] in accept]

    click.echo(f"{project} — {len(labels)} replicate(s) of {config}")
    for label, _record, status, slots, recorded, detail in candidates:
        mark = "  " if status in accept else "✗ "
        drift = (f"  (provenance says {recorded}; the schema has moved since "
                 f"this run)" if recorded != status and
                 recorded in (VALID, INVALID) else "")
        adv = adverse_of.get(label)
        rv = f"  {adv:2d} adverse" if adv is not None else f"  {evidence_why[label]}"
        click.echo(f" {mark}{label:52s} {slots:3d} slots{rv}  {detail}{drift}")

    if not eligible:
        raise click.ClickException(
            f"no replicate of {project} is eligible. Nothing here can be "
            f"canonical, and picking the least-bad would ship a record known "
            f"to be broken. Fix the generator and rerun, or pass "
            f"--allow-unverified if the statuses are merely unrecorded.")

    # Calibration (#860) did not meet the registered kappa >= 0.6 bar.
    # #865 adjudicated the disagreements; it did not measure repeatability
    # of a revised instrument. Do not substitute a chosen count margin.
    unreviewed = [c[0] for c in eligible if adverse_of.get(c[0]) is None]
    reviews_applied = False
    why = "report-only (#835): calibrated selection rule not established"
    if ignore_reviews:
        why += "; --ignore-reviews"
    if unreviewed:
        why += "; " + "; ".join(f"{lab}: {evidence_why[lab]}" for lab in unreviewed)
    contenders = list(eligible)
    criterion = "full and core both validate against the current schema, then most slots, then lowest label"
    contenders.sort(key=lambda c: (-c[3], c[0]))
    eligible.sort(key=lambda c: (-c[3], c[0]))
    winner, runner_up, margin, criterion, score_record = _select_with_score_policy(
        method, project, config, score_policy, score_instrument, score_receipts, score_owner_rulings,
        candidates, contenders, adverse_of, evidence_why, criterion, authorization=score_owner_authorization, series_projects=score_series_project)

    click.echo(f"\n→ {winner[0]}  ({winner[3]} slots)")
    _print_selection_reason(score_record, why)
    if runner_up is None or score_record is not None:
        pass
    elif margin == 0:
        click.echo("   Tied on coverage with the runner-up; the label broke the "
                   "tie. The choice between them is arbitrary on this "
                   "criterion.")
    elif margin is not None:
        click.echo(f"   {margin} slot(s) ahead of the runner-up — a thin margin "
                   f"on ~{winner[3]} slots, so read this as 'no reason to "
                   f"prefer another', not 'clearly best'.")

    if not execute:
        click.echo(_score_selection_dry_run_message(score_record))
        return

    prov_path = record_path_for(project, method, winner[0], _corpus_path(CONCAT_DIR))
    if not prov_path.exists():
        raise click.ClickException(
            f"{winner[0]} has no provenance record at {prov_path}; a canonical "
            f"record must be attributable.")
    # One canonical record per project, enforced by clearing rather than by
    # hoping. `select` used to leave a previous mark in place, so re-selecting
    # under a new config left the project with two and the resolver had to
    # refuse (#308). Superseding is what re-selection means.
    from data_sheets_schema.runs import runtime_of
    winner_runtime = runtime_of(_yaml.safe_load(prov_path.read_text(encoding="utf-8")) or {})
    superseded = []
    skipped_runtimes = []
    for other in sorted(_corpus_path(CONCAT_DIR).rglob(f"{project}_provenance.yaml")):
        if other == prov_path:
            continue
        try:
            prior = _yaml.safe_load(other.read_text(encoding="utf-8")) or {}
        except (_yaml.YAMLError, OSError, UnicodeDecodeError) as exc:
            # Fail the selection rather than skip. This command's contract is
            # one canonical record per project, and a file it cannot read is a
            # file whose mark it cannot clear. Skipping leaves the ambiguity to
            # surface later in `canonical_runs`, in a different command, with
            # nothing to connect it back to here (#310).
            raise click.ClickException(
                f"{other} could not be read "
                f"({type(exc).__name__}: {str(exc).splitlines()[0][:80]}), so a "
                "prior canonical mark there could not be cleared. Fix or remove "
                "that record before selecting, or the project would end up with "
                "two.")
        if not isinstance(prior, dict):
            raise click.ClickException(
                f"{other} is not a mapping, so a prior canonical mark there "
                "could not be cleared.")
        if "canonical" not in prior:
            continue
        # One canonical per project *per runtime* (#690): a mark of another
        # runtime is a different arm's answer and stays unless asked.
        if not supersede_all_runtimes and runtime_of(prior) != winner_runtime:
            skipped_runtimes.append(((prior.get("run") or {}).get("label") or str(other), runtime_of(prior)))
            continue
        superseded.append(((prior.get("run") or {}).get("label") or str(other),
                           other, prior))

    data = _yaml.safe_load(prov_path.read_text(encoding="utf-8")) or {}
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    # The winner's own prior block, if it was canonical already (#748): its
    # chain is carried and the block itself goes to history like any other,
    # so an idempotent re-run neither drops the chain nor loses the earlier
    # selection's evidence. A record being re-promoted after a displacement
    # sheds the pointer that said it was displaced.
    own_prior = data.pop("canonical", None) or {}
    data.pop("canonical_superseded_by", None)
    data["canonical"] = _canonical_with_score({
        "criterion": criterion,
        "selected_from": [
            {"label": lab, "slots": n, "validation": detail,
             "validation_recorded_at_run_time": rec,
             "review_adverse": adverse_of.get(lab),
             **({"review_not_evidence": evidence_why[lab]} if evidence_why.get(lab) else {})}
            for lab, _r, st, n, rec, detail in candidates],
        "margin_over_runner_up": margin,
        "runtime": winner_runtime,
        "supersedes_runtimes": "all" if supersede_all_runtimes else (winner_runtime or "unknown"),
        "reviews_applied": reviews_applied,
        "reviews_not_applied_because": why,
        "review_policy": "reported_only_pending_calibration_v1 (#835)",
        "selected_by": "d4d runs select",
    }, score_record)
    # Named, not merely removed. A mark that vanishes leaves no trace of what
    # the project used to ship, and "this replaced that" is the fact a reader
    # of either record wants.
    if superseded:
        # The full backward chain, not one hop (#677): each displaced mark's
        # own `supersedes` is appended, so walking back from the current
        # canonical reaches the first one ever marked.
        chain: list[str] = []
        for lab, _p, prior in superseded:
            chain.append(lab)
            for earlier in (prior.get("canonical") or {}).get("supersedes") or []:
                if earlier not in chain:
                    chain.append(earlier)
        data["canonical"]["supersedes"] = chain
    chain = list(data["canonical"].get("supersedes") or [])
    for earlier in own_prior.get("supersedes") or []:
        if earlier not in chain:
            chain.append(earlier)
    chain = [c for c in chain if c != winner[0]]      # never itself (#748)
    if chain:
        data["canonical"]["supersedes"] = chain
    if own_prior:
        data.setdefault("canonical_history", []).insert(
            0, {**own_prior, "superseded_by": {"label": winner[0], "at": stamp,
                                                "by": "d4d runs select", "reason": "re-selected"}})
    ProvenanceRecord(data=data).write(prov_path)

    for label, other, prior in superseded:
        # Demoted, not popped (#677): the displaced selection's evidence —
        # criterion, candidates, margin (VOICE 20b's outright tie) — stays in
        # the live corpus under `canonical_history`, newest first, with the
        # pointer that says what replaced it.
        displaced = prior.pop("canonical", None) or {}
        pointer = {"label": winner[0], "at": stamp, "by": "d4d runs select"}
        # the same pointer twice; ProvenanceRecord.write dumps it as two
        # values, never as an `*id001` alias (#812)
        prior["canonical_superseded_by"] = pointer
        prior.setdefault("canonical_history", []).insert(0, {**displaced, "superseded_by": pointer})
        ProvenanceRecord(data=prior).write(other)
        click.echo(f"   demoted the prior mark on {label} to canonical_history")

    click.echo(f"\nRecorded in {prov_path}")
    for lab, rt in skipped_runtimes:
        click.echo(f"   kept the {rt or 'runtime-unknown'} canonical on {lab} (another runtime's arm; "
                   "--supersede-all-runtimes to clear it)")
    if superseded:
        click.echo(f"Superseded {len(superseded)} earlier mark(s); each records "
                   "what replaced it.")
    click.echo("All replicates kept — this marks one, it does not move or "
               "delete anything.")


def _score_selection_dry_run_message(score_record):
    if score_record is None:
        return "\nDry run. Re-run with --execute to record the choice."
    return ("\nDry run. A score-policy canonical mark requires --execute and "
            "--score-owner-authorization TEXT from the owner.")


def _require_portable_owner_text(value):
    from pathlib import PurePosixPath, PureWindowsPath
    from data_sheets_schema._score_selection_math import _portable_text
    if (_portable_text(value) != value or PurePosixPath(value).is_absolute()
            or PureWindowsPath(value).is_absolute()):
        raise ValueError("owner records must use repository-relative references, not absolute paths")


def _selection_labels(base, config, score_policy):
    labels = sorted(p.name for p in base.glob(f"{config}_rep*") if p.is_dir())
    if not score_policy:
        return labels
    from data_sheets_schema.runs import REPLICATE_RE
    return [label for label in labels if (match := REPLICATE_RE.fullmatch(label))
            and match.group("config") == config]


def _selection_record_mapping(record, score_policy):
    import yaml
    try:
        return yaml.safe_load(record.read_text(encoding="utf-8"))
    except (yaml.YAMLError, OSError, UnicodeDecodeError):
        if not score_policy:
            raise
        return None


def _selection_live_validation(record, loaded, score_policy):
    if score_policy and not isinstance(loaded, dict):
        return False, f"{record.parent.name}/{record.name}: unreadable record"
    if not score_policy:
        return _validates(record)
    try:
        return _validates(record)
    except (ValueError, OSError):
        return False, f"{record.parent.name}/{record.name}: record validation could not be read"


def _require_score_selection_options(score_policy, score_instrument, score_receipts,
                                     score_owner_rulings, *, execute=False, authorization=None, series_projects=()):
    """Keep preflight and score options outside the historical selector layout."""
    from data_sheets_schema.cli.provenance import _require_repo_root_cwd
    _require_repo_root_cwd("d4d runs select")
    if bool(score_policy) != bool(score_instrument):
        raise click.ClickException("--score-policy and --score-instrument must be supplied together")
    if (score_receipts or score_owner_rulings or authorization is not None or series_projects) and not score_policy:
        raise click.ClickException("score evidence, owner rulings, authorization and series projects require --score-policy")
    if authorization is not None and (not isinstance(authorization, str) or not authorization.strip()):
        raise click.ClickException("--score-owner-authorization needs nonempty owner text")
    if authorization is not None:
        try:
            _require_portable_owner_text(authorization)
        except ValueError as error:
            raise click.ClickException(str(error)) from error
    if score_policy and execute and authorization is None:
        raise click.ClickException("--score-owner-authorization TEXT is required to execute score-policy selection")


def _select_with_score_policy(method, project, config, score_policy, score_instrument,
                              score_receipts, score_owner_rulings, candidates, contenders,
                              adverse_of, evidence_why, criterion, *, authorization=None, series_projects=()):
    """Return the original coverage pick unless the caller opted into scoring."""
    winner = contenders[0]
    runner_up = contenders[1] if len(contenders) > 1 else None
    margin = winner[3] - runner_up[3] if runner_up else None
    if not score_policy:
        return winner, runner_up, margin, criterion, None
    from data_sheets_schema.score_selection import decide
    try:
        table, variation = _score_selection_context(
            method, config, score_instrument, score_receipts,
            project=project, candidates=candidates,
            adverse_of=adverse_of, evidence_why=evidence_why, series_projects=series_projects)
        decision = decide(table, variation, score_instrument, policy_pick=winner[0])
        score_record = decision["score_policy"]
        score_winner = next(c for c in contenders if c[0] == decision["selected"])
        other_contenders = [c for c in contenders if c[0] != decision["selected"]]
        coverage_runner = other_contenders[0] if other_contenders else None
        score_record["selected_coverage_margin_over_best_other"] = (
            score_winner[3] - coverage_runner[3] if coverage_runner else None)
        score_record["selected_coverage_comparison_label"] = coverage_runner[0] if coverage_runner else None
        if score_owner_rulings:
            score_record["owner_rulings"] = _score_owner_rulings(score_owner_rulings, table)
        if authorization is not None:
            score_record["owner_authorization"] = authorization
    except (ValueError, OSError) as error:
        raise click.ClickException(str(error)) from error
    _score_report("Evidence table", table)
    _score_report("Series variation", variation)
    _score_report("Score policy", score_record)
    click.echo(f"Current policy pick: {score_record['current_policy_pick']}")
    click.echo(f"score_gap_v1 pick: {decision['selected']}")
    click.echo(f"Deciding rule: {score_record['rule']}; "
               f"reason: {score_record.get('fallback_reason') or 'score gap and no rubric reversal'}")
    for ruling in score_record.get("owner_rulings", []):
        click.echo(f"Owner ruling recorded (does not change arithmetic): {ruling['label']} / "
                   f"{ruling['slot']}: {ruling['ruling']} [{ruling['authorization_reference']}]")
    winner = next(c for c in contenders if c[0] == decision["selected"])
    # This existing field remains the original coverage pick's margin over its
    # original coverage runner, even when a score gap promotes another record.
    criterion += "; score_gap_v1 decision: " + score_record["rule"]
    return winner, runner_up, margin, criterion, score_record


def _print_selection_reason(score_record, why):
    if score_record is not None:
        click.echo(f"   {score_record['rule']} decided; reviews not applied ({why})")
    else:
        click.echo(f"   coverage decided; reviews not applied ({why})")


def _canonical_with_score(canonical, score_record):
    if score_record is not None:
        canonical["score_policy"] = score_record
    return canonical


def _score_project_name(name):
    from pathlib import PureWindowsPath
    return (isinstance(name, str) and bool(name.strip()) and name == name.strip()
            and name not in (".", "..") and Path(name).name == name
            and PureWindowsPath(name).name == name and "\x00" not in name)


def _score_expected_projects(series_projects):
    """The expected project roster is declared independently of score evidence."""
    import hashlib
    from data_sheets_schema.registry import DEFAULT_MANIFEST, load_registry, selected_manifest

    if series_projects:
        names = list(series_projects)
        if any(not _score_project_name(name) for name in names) or len(set(names)) != len(names):
            raise ValueError("--score-series-project needs distinct project path components")
        return sorted(names), {"basis": "explicit_score_series_projects", "manifest_sha256": None}, []
    context = click.get_current_context(silent=True)
    requested = selected_manifest(context) if context is not None else DEFAULT_MANIFEST
    manifest_name = Path(requested).name if requested is not None else "no manifest"
    try:
        registry = load_registry(requested)
        names = registry.projects()
        digest = (hashlib.sha256(registry.path.read_bytes()).hexdigest()
                  if registry.path is not None and registry.path.is_file() else None)
    except (click.ClickException, OSError, ValueError) as error:
        return [], {"basis": "selected_source_manifest", "manifest_sha256": None}, [
            f"source manifest {manifest_name}: {type(error).__name__}; project roster is unreadable"]
    metadata = {"basis": "selected_source_manifest", "manifest_sha256": digest}
    if any(not _score_project_name(name) for name in names):
        return [], metadata, [f"source manifest {manifest_name}: invalid project path component"]
    return sorted(names), metadata, ([] if names else [
        f"source manifest {manifest_name}: no declared projects; expected roster unavailable"])


def _score_roster_pairs(pairs):
    return [{"project": project, "label": label} for project, label in sorted(pairs)]


def _score_selection_context(method, config, instrument_id, receipt_roots, *,
                             project=None, candidates=(), adverse_of=None,
                             evidence_why=None, series_projects=()):
    """Bind a manifest-declared project roster to the discovered label union."""
    from data_sheets_schema.runs import CONCAT_DIR, REPLICATE_RE
    from data_sheets_schema.score_selection import build_evidence_table, load_evidence_index, pooled_variation

    concat = _corpus_path(CONCAT_DIR).resolve()
    corpus_root = concat.parent.parent
    base = concat / method
    directories = [base / label for label in _selection_labels(base, config, True)]
    roots = tuple(Path(p) for p in receipt_roots)
    index = load_evidence_index(roots)
    discovered = {(p.name[:-len("_d4d.yaml")], directory.name) for directory in directories
                  for p in directory.glob("*_d4d.yaml")}
    for entry in index["runs"].values():
        identity = entry["plan"].get("identity", {})
        origin = Path(entry["plan_path"]).parent.name + "/plan.json"
        if not isinstance(identity, dict):
            index["issues"].append(f"{origin}: retained plan identity is not a mapping")
            continue
        label = identity.get("label", "")
        match = REPLICATE_RE.fullmatch(label) if isinstance(label, str) else None
        if (match and match.group("config") == config and identity.get("method") == method
                and identity.get("instrument_id") == instrument_id):
            name = identity.get("project")
            if not _score_project_name(name):
                index["issues"].append(f"{origin}: retained series plan has invalid project identity")
                continue
            discovered.add((name, label))
            directory = base / label
            if directory not in directories:
                directories.append(directory)
    directories.sort()
    expected_projects, roster, roster_problems = _score_expected_projects(series_projects)
    observed_projects = {name for name, _label in discovered}
    excluded = sorted(observed_projects - set(expected_projects)) if series_projects else []
    if series_projects:
        if project is not None and project not in expected_projects:
            raise ValueError(f"selected project {project}: outside the explicitly declared series roster")
        discovered = {pair for pair in discovered if pair[0] in expected_projects}
        projects = set(expected_projects)
    else:
        projects = set(expected_projects) | observed_projects
        if project is not None:
            projects.add(project)
    labels = [directory.name for directory in directories]
    expected = {(name, label) for name in expected_projects for label in labels}
    missing, unexpected = expected - discovered, discovered - expected
    roster.update(projects=expected_projects, replicate_labels=labels,
                  excluded_discovered_projects=excluded)
    roster_problems.extend(f"series roster missing {name}/{label}: no candidate record or retained plan"
                           for name, label in sorted(missing))
    roster_problems.extend(f"series roster unexpected {name}/{label}: project is not in the declared roster"
                           for name, label in sorted(unexpected))
    all_rows, selected = [], []
    for name in sorted(projects):
        if name == project:
            rows = [{"label": label, "record": record, "validity": status,
                     "slots": slots if status not in ("incomplete", "no record") else None,
                     "review_adverse": (adverse_of or {}).get(label),
                     "review_not_evidence": (evidence_why or {}).get(label)}
                    for label, record, status, slots, _recorded, _detail in candidates]
            known = {row["label"] for row in rows}
            rows.extend({"label": directory.name, "record": directory / f"{name}_d4d.yaml",
                         "validity": "no record", "slots": None}
                        for directory in directories if directory.name not in known)
        else:
            rows = [{"label": directory.name, "record": directory / f"{name}_d4d.yaml",
                     "validity": "not measured", "slots": None} for directory in directories]
        table = build_evidence_table(name, config, instrument_id, candidates=rows,
                                     corpus_root=corpus_root, evidence_roots=roots, evidence_index=index)
        all_rows.extend(table)
        if name == project:
            selected = table
    if not all_rows:
        raise ValueError(f"no records for configuration {config!r}")
    variation = pooled_variation(all_rows)
    variation.update(series_roster=roster, expected_roster=_score_roster_pairs(expected),
                     discovered_census=_score_roster_pairs(discovered),
                     roster_missing=_score_roster_pairs(missing), roster_unexpected=_score_roster_pairs(unexpected))
    if roster_problems:
        if variation.get("s") is not None:
            import math
            variation["partial_variation"] = {
                "partial_s": variation["s"], "partial_T": 2 * variation["s"] * math.sqrt(2 / 3),
                "partial_degrees_of_freedom": variation.get("degrees_of_freedom"),
                "partial_records": variation.get("records"),
                "partial_per_project": variation.get("per_project"),
                "partial_per_rubric": variation.get("per_rubric")}
        variation["s"] = None
        variation["T"] = None
        variation["per_project"] = {}
        variation["per_rubric"] = {}
        variation["fallback_reasons"] = sorted(set(variation.get("fallback_reasons", []) + roster_problems))
        variation["not_measured_reason"] = "; ".join(variation["fallback_reasons"])
        variation["series_complete"] = False
    return (selected if project is not None else all_rows), variation


def _score_report(title, value):
    """Keep missing evidence explicit in previews without changing stored nulls."""
    import json

    def display(item):
        if item is None:
            return "not measured"
        if isinstance(item, dict):
            return {key: display(child) for key, child in item.items()}
        if isinstance(item, (list, tuple)):
            return [display(child) for child in item]
        return item

    click.echo(title + ":")
    click.echo(json.dumps(display(value), indent=2, sort_keys=True, default=str, allow_nan=False))


def _score_owner_rulings(path, table):
    """Validate and record owner adjudications; never alter the score arithmetic."""
    import json
    value = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(value, list) or not value:
        raise ValueError("owner rulings must be a nonempty JSON list")
    available = {row["label"]: set(row.get("slot_names", [])) for row in table}
    for row in value:
        if isinstance(row, dict) and set(row) - {"label", "slot", "ruling", "authorization_reference"}:
            raise ValueError("owner ruling has unknown fields")
        if (not isinstance(row, dict) or row.get("label") not in available
                or any(not isinstance(row.get(key), str) or not row[key].strip()
                       for key in ("slot", "ruling", "authorization_reference"))):
            raise ValueError("each owner ruling needs a candidate label, slot, ruling and authorization_reference")
        for field in ("label", "slot", "ruling", "authorization_reference"):
            _require_portable_owner_text(row[field])
        if row["slot"] not in available[row["label"]]:
            raise ValueError("owner ruling slot is absent from the named candidate evidence")
    return value


select_cmd.params.extend([
    click.Option(["--score-policy"], type=click.Choice(["score_gap_v1"]), default=None,
                 help="Opt in to the registered repeated-score gap rule."),
    click.Option(["--score-instrument"], default=None,
                 help="Exactly one scorer instrument id; required with --score-policy."),
    click.Option(["--score-receipts"], type=click.Path(exists=True, file_okay=False), multiple=True,
                 help="Retained scorer run root, including repeat export manifests; repeat for baseline and repeats."),
    click.Option(["--score-owner-rulings"], type=click.Path(exists=True, dir_okay=False), default=None,
                 help="Owner-adjudicated content findings JSON, recorded without automatic ranking effects."),
    click.Option(["--score-owner-authorization"], default=None,
                 help="Owner text required before recording a score-policy mark; a recorded accident-prevention guard, not proof of authorization."),
    click.Option(["--score-series-project"], multiple=True,
                 help="Explicitly replace the selected manifest project roster; repeat once per project in the narrower series."),
])


def score_variation_cmd(method, config, score_instrument, score_receipts, score_series_project=()):
    """Preview pooled within-record scorer variation; never mark a canonical."""
    from data_sheets_schema.cli.method import resolve_method
    method = method or resolve_method(config)
    try:
        table, variation = _score_selection_context(method, config, score_instrument, score_receipts,
                                                     series_projects=score_series_project)
    except (ValueError, OSError) as error:
        raise click.ClickException(str(error)) from error
    _score_report("Series evidence", table)
    _score_report("Series variation", variation)
    click.echo("Review per-project spread before applying the policy; no heterogeneity cutoff is registered.")


score_variation_cmd = runs.command("score-variation")(score_variation_cmd)
score_variation_cmd.params.extend([
    click.Option(["--method"], default=None),
    click.Option(["--config"], required=True),
    click.Option(["--score-instrument"], required=True),
    click.Option(["--score-receipts"], type=click.Path(exists=True, file_okay=False), multiple=True),
    click.Option(["--score-series-project"], multiple=True,
                 help="Explicitly replace the selected manifest project roster; repeat once per project in the narrower series."),
])


@runs.command("redundancy")
@click.option("--method", default=None, help="run directory family; defaults to the one the label lives in (claudecode_agent or claudecode_api, #934)")
@click.option("--label", default=None,
              help="one run label; default is each project's canonical record")
@click.option("--project", default=None)
@click.option("--threshold", default=None, type=float,
              help="content-word overlap above which two sentences are the "
                   "same statement (default 0.6)")
@click.option("--show", default=3, type=int, show_default=True,
              help="example restatements to print per project")
@click.option("--runtime", type=click.Choice(list(RUNTIME_CHOICES)), default=None,
              help="which runtime's canonical set, where no label is given (#690)")
def redundancy_cmd(method, label, project, threshold, show, runtime):
    """How often one fact is stated in more than one slot (#501).

    Reported, never fatal. The repetition is **intended**: the decision on #501
    was that a reader who opens one slot must get an answer there rather than a
    pointer elsewhere, so per-slot completeness wins and the document reads
    repetitively as the price.

    This exists so the rate can be watched. It sat at 7.4% of sentences across
    the canonical set when that was decided; a later arm at 30% would mean
    something changed that nobody chose.
    """
    from data_sheets_schema.cli.method import resolve_method
    method = method or (resolve_method(label, project) if label else 'claudecode_agent')
    from pathlib import Path as _Path

    from data_sheets_schema import redundancy as red
    from data_sheets_schema.constants import PROJECTS
    from data_sheets_schema.runs import CONCAT_DIR, canonical_runs, canonical_sets

    kwargs = {} if threshold is None else {"threshold": threshold}
    if label:
        targets = [(p, label, method, None) for p in ([project] if project else PROJECTS)]
    else:
        # Every runtime's canonical set unless one is named (#690): the
        # report is per record, so a project marked under both runtimes
        # appears twice, once per arm, each row naming its runtime and
        # label and read from the directory its mark names.
        sets = ({runtime: canonical_runs(runtime=runtime)} if runtime else canonical_sets())
        targets = [(p, info["label"], info.get("method") or method, rt)
                   for rt, found in sets.items() for p, info in found.items()
                   if not project or p == project]
        if not targets:
            raise click.ClickException(
                "no canonical records; pass --label, or run "
                "`d4d runs select --execute`")

    total_sentences = total_prose = total_structural = 0
    rows = []
    for proj, lab, meth, rt in sorted(targets, key=lambda t: (t[0], t[3] or "", t[1])):
        path = _Path(_corpus_path(CONCAT_DIR)) / meth / lab / f"{proj}_d4d.yaml"
        if not path.exists():
            continue
        summary = red.summarize(red.load(path), **kwargs)
        rows.append((proj, lab, rt, summary))
        total_sentences += summary["sentences"]
        total_prose += summary["prose_restatements"]
        total_structural += summary["structural_restatements"]

    if not rows:
        raise click.ClickException("no records found for that selection")

    click.echo(f"{'project':17}{'runtime':9}{'sentences':>10}{'restated':>10}{'rate':>8}"
               f"{'structural':>12}  label")
    for proj, lab, rt, s in rows:
        click.echo(f"{proj:17}{(rt or '-'):9}{s['sentences']:>10}{s['prose_restatements']:>10}"
                   f"{s['rate']:>7.1%}{s['structural_restatements']:>12}  {lab}")
    rate = (total_prose / total_sentences) if total_sentences else 0.0
    used = red.THRESHOLD if threshold is None else threshold
    # The threshold is printed with the rate because the rate is meaningless
    # without it: on the canonical set the same corpus reads 2.1% at exact
    # match and 12.0% at 0.5. A figure quoted bare invites comparison against
    # a future figure computed differently.
    click.echo(f"\n{total_prose} prose restatement(s) across {total_sentences} "
               f"sentences — {rate:.1%} at threshold {used}")
    # Named separately rather than folded in: a URL beside its format, or a
    # nested sub-resource repeating its parent's title, is correct. Including
    # it would overstate the figure by about a third.
    click.echo(f"{total_structural} further pair(s) are structural (a URL or a "
               "nested resource) and are not redundancy.")

    for proj, lab, rt, s in rows:
        if not s["restatements"]:
            continue
        click.echo(f"\n{proj} [{rt or '-'}: {lab}] — {len(s['slots_involved'])} slots involved:")
        for r in sorted(s["restatements"],
                        key=lambda x: -x.similarity)[:show]:
            click.echo(f"   {r.similarity:.2f}  {r.slot_a} | {r.slot_b}")
            click.echo(f"          {r.text_a[:96]}")
            click.echo(f"          {r.text_b[:96]}")
        if len(s["restatements"]) > show:
            click.echo(f"   … {len(s['restatements']) - show} more "
                       "(raise --show)")

    click.echo("\nThis is reported, not failed: per-slot completeness is the "
               "decision on #501, and the repetition is its accepted cost.")


@runs.command("compare-arms")
@click.option("--a", "prefix_a", required=True, help="label prefix of one arm")
@click.option("--b", "prefix_b", required=True, help="label prefix of the other")
@click.option("--method", default=None, help="run directory family; defaults to the one the label lives in (claudecode_agent or claudecode_api, #934)")
def compare_arms(prefix_a, prefix_b, method):
    """What differs between two arms besides the thing you meant to change.

    `comparable_conditions` reasons from condition names, so it cannot see a
    schema that moved between two arms or a phase instruction that was
    reworded. This reads what the records state.

    Every line is a reason a difference cannot be attributed to the condition
    alone. That does not make the arms incomparable — it makes the comparison a
    measurement of their sum, and saying so is the honest form of the result.
    """
    from data_sheets_schema.cli.method import resolve_method
    # Each arm lives in its own directory — v7 under claudecode_agent, v8
    # under claudecode_api — so one method for both compared nothing (#973).
    # `--method` still forces both when given.
    method_a = method or resolve_method(prefix_a)
    method_b = method or resolve_method(prefix_b)
    from data_sheets_schema.runs import _short, arm_confounds, arm_facts

    a, b = arm_facts(prefix_a, method_a), arm_facts(prefix_b, method_b)
    for arm in (a, b):
        click.echo(f"{arm['prefix']}\n   {len(arm['labels'])} label(s), "
                   f"{len(arm['projects'])} project(s)")
        for name, values in arm["values"].items():
            if len(values) > 1:
                click.echo(f"   ⚠️  {name} is not constant within this arm: "
                           + ", ".join(_short(v) for v in values))

    confounds = arm_confounds(a, b)
    if not confounds:
        click.echo("\nNo recorded procedural difference between the two arms.")
        return
    click.echo(f"\n{len(confounds)} field(s) differ besides the condition:")
    for c in confounds:
        click.echo(f"   {c['field']}")
        for key, value in c.items():
            if key != "field":
                click.echo(f"     {key[:46]:46} {value}")
    click.echo("\nA difference between these arms measures the sum of the "
               "above. Report it that way, or hold them constant and re-run.")

    # The condition delta, computed from these records rather than from the
    # two names (#1073, #1092). Printed here because that is where a reader
    # meets it: the function has no other caller, and the ergonomic form —
    # two condition names — is exactly the form that answers `["base"]` and
    # gets quoted in a pull request body as though the prompt were all that
    # moved. It is one field of the `ARM_PROCEDURE_FIELDS` above, never a
    # replacement for them.
    from data_sheets_schema.api_runner import (condition_delta,
                                               confounded_note)
    # From the records (#1094): `arm_facts` reads `run.condition`, else the
    # prompt each record hashed, else its label — the workaround that read
    # the label here is retired with the field it worked around.
    conditions = [set(arm["values"].get("condition", [])) - {"None", None}
                  for arm in (a, b)]
    if all(len(c) == 1 for c in conditions):
        ca, cb = conditions[0].pop(), conditions[1].pop()
        digests = [[d for d in arm["values"].get("assembly digest", [])
                    if d and d != "None"] for arm in (a, b)]
        delta = condition_delta(ca, cb, digests[0], digests[1])
        click.echo(f"\ncondition_delta({ca!r}, {cb!r}) with these records: "
                   + (", ".join(delta) if delta else "no axis differs"))
        note = confounded_note(ca, cb, digests[0], digests[1])
        if note:
            click.echo("   " + note)
