"""Explicit offline term authorities and full/core conformance reports (#6512)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import click
import yaml

from data_sheets_schema.constants import SCHEMA_DIR, SCHEMA_FULL_PATH
from data_sheets_schema.profiles import profile_named
from data_sheets_schema.resources import resource_path
from data_sheets_schema.schema_snapshot import capture_schema
from data_sheets_schema import term_conformance


CORE_SCHEMA_PATH = SCHEMA_DIR / "data_sheets_schema_core_all.yaml"
_INPUT_ERRORS = (OSError, ValueError, TypeError, KeyError, RecursionError, yaml.YAMLError)


def _fresh(output):
    if output is not None and (output.exists() or output.is_symlink()):
        raise click.ClickException(f"report output already exists: {output}")


def _emit(report, output):
    text = json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n"
    if output is None:
        click.echo(text, nl=False)
    else:
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("x", encoding="utf-8") as stream:
            stream.write(text)


def _selected(policy, policy_sha256, profile, full_schema, core_schema, vocabulary,
              *, require_vocabulary):
    selected_profile = profile_named(profile)
    pin = vocabulary if vocabulary is not None else selected_profile.pin_path
    basis = ("explicit_vocabulary_override" if vocabulary is not None else
             "explicit_profile_pin" if pin is not None else "explicit_profile_without_vocabulary")
    if pin is None:
        raw = None
    else:
        try:
            raw = pin.read_bytes()
        except FileNotFoundError:
            if require_vocabulary:
                raise ValueError(f"selected profile vocabulary is unavailable: {pin}") from None
            raw = None
    paths = (
        full_schema if full_schema is not None else resource_path(SCHEMA_FULL_PATH),
        core_schema if core_schema is not None else resource_path(CORE_SCHEMA_PATH),
    )
    snapshots = tuple(capture_schema(path, strict=True) for path in paths)
    capture = term_conformance.capture_policy(policy, policy_sha256, profile_name=profile)
    selection = {
        "profile": profile,
        "policy_path": str(policy.absolute()),
        "policy_sha256": policy_sha256,
        "schema_paths": {name: str(path.absolute()) for name, path in zip(("full", "core"), paths)},
        "vocabulary": {
            "basis": basis,
            "path": str(pin.absolute()) if pin is not None else None,
            "available": raw is not None,
            "sha256": hashlib.sha256(raw).hexdigest() if raw is not None else None,
        },
    }
    return snapshots, raw, capture, selection


def _authority_options(command):
    options = [
        click.option("--policy", required=True, type=click.Path(exists=True, dir_okay=False, path_type=Path),
                     help="Explicit local term-policy manifest; no downloads are performed."),
        click.option("--policy-sha256", required=True, help="Expected SHA-256 of the exact policy bytes."),
        click.option("--profile", required=True, help="Explicit profile name; environment selection is ignored."),
        click.option("--full-schema", type=click.Path(exists=True, dir_okay=False, path_type=Path),
                     help="Full schema override; otherwise use the selected checkout's Dataset schema."),
        click.option("--core-schema", type=click.Path(exists=True, dir_okay=False, path_type=Path),
                     help="Core schema override; otherwise use the selected checkout's CoreDataset schema."),
        click.option("--vocabulary", type=click.Path(exists=True, dir_okay=False, path_type=Path),
                     help="Explicit vocabulary override, recorded separately from the profile's own pin."),
    ]
    for option in reversed(options):
        command = option(command)
    return command


@click.group()
def terms():
    """Check term identities offline using explicitly pinned lookup data.

    These reports do not perform LinkML structural validation or establish
    that a term is scientifically appropriate for the dataset.
    """


@terms.command("preflight")
@_authority_options
@click.option("--output", type=click.Path(dir_okay=False, path_type=Path),
              help="Write to a fresh JSON file; otherwise print JSON to stdout.")
def preflight(policy, policy_sha256, profile, full_schema, core_schema, vocabulary, output):
    """Require complete declared lookup authorities before generation."""
    _fresh(output)
    try:
        snapshots, raw, capture, selection = _selected(
            policy, policy_sha256, profile, full_schema, core_schema, vocabulary,
            require_vocabulary=True)
        term_conformance.preflight_policy(
            policy_capture=capture, profile_name=profile, vocabulary_raw=raw,
            schemas=tuple(zip(snapshots, ("Dataset", "CoreDataset"))))
        _emit({"kind": "d4d_term_preflight", "version": 1, "ready": True,
               "record_validation_performed": False, "selection": selection}, output)
    except _INPUT_ERRORS as error:
        raise click.ClickException(str(error)) from error


@terms.command("check")
@_authority_options
@click.option("--full", required=True, type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--core", required=True, type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--output", required=True, type=click.Path(dir_okay=False, path_type=Path),
              help="Fresh JSON report path; existing files are never replaced.")
@click.pass_context
def check(ctx, policy, policy_sha256, profile, full_schema, core_schema, vocabulary, full, core, output):
    """Check both records; invalid or unverified terms return exit 1."""
    _fresh(output)
    try:
        snapshots, raw, capture, selection = _selected(
            policy, policy_sha256, profile, full_schema, core_schema, vocabulary,
            require_vocabulary=False)
        report = term_conformance.check_pair(
            full.read_bytes(), core.read_bytes(), full_schema=snapshots[0], core_schema=snapshots[1],
            profile_name=profile, vocabulary_raw=raw, policy_capture=capture)
        report["selection"] = selection
        _emit(report, output)
    except _INPUT_ERRORS as error:
        raise click.ClickException(str(error)) from error
    if report["passed"] is not True:
        ctx.exit(1)


@terms.command("check-spec")
@click.option("--render-spec", required=True,
              type=click.Path(exists=True, dir_okay=False, path_type=Path),
              help="Saved rendering specification with explicit term conformance version 1 authority.")
@click.option("--project", required=True, help="Project identity used to restore the saved specification.")
@click.option("--method", required=True, help="Method identity used to restore the saved specification.")
@click.option("--label", required=True, help="Run label used to restore the saved specification.")
@click.option("--output", required=True, type=click.Path(dir_okay=False, path_type=Path),
              help="Fresh JSON report path; existing files are never replaced.")
@click.pass_context
def check_spec(ctx, render_spec, project, method, label, output):
    """Check the final paths and retained authority of a saved version 1 run.

    RunSpec boundary: validated-caller

    RunSpec precondition: The selected literal saved specification is restored by
    RunSpec.from_render_spec and must round-trip exactly before this read-only
    check. Identity selectors supply the existing restoration context; no
    profile, authority, schema or record-path override is accepted.
    """
    from data_sheets_schema import api_runner

    _fresh(output)
    try:
        raw = render_spec.read_bytes()
        recorded = term_conformance._json(raw, term_conformance.MAX_CAPTURE_BYTES,
                                         "saved rendering specification")
        if type(recorded.get("term_conformance_version")) is not int or recorded["term_conformance_version"] != 1:
            raise ValueError("check-spec requires explicit term_conformance_version=1; historical version 0 is not checked")
        from data_sheets_schema.provenance import record_path_for
        from data_sheets_schema.term_conformance import saved_specification
        record = record_path_for(project, method, label)
        if record.exists():
            # A specification names files, not a run: without this, another run's specification
            # would be checked and reported under this run's label.
            held = saved_specification(yaml.safe_load(record.read_text(encoding="utf-8")))
            if held != recorded:
                raise ValueError("the saved specification is not the one recorded for this run")
        spec = api_runner.RunSpec.from_render_spec(recorded, project=project, method=method, label=label)
        if spec.render_spec() != recorded:
            raise ValueError("restored rendering specification differs from the saved selection")
        full, core = api_runner.term_conformance_paths(spec)
        bound_paths = recorded.get("agentic_artifact_paths")
        if bound_paths is not None and (
                str(full) != bound_paths["full"] or str(core) != bound_paths["core"]):
            raise ValueError("restored full/core paths differ from the saved artifact bindings")
        report = api_runner.term_conformance_check(spec)
        if report is None:
            raise ValueError("saved specification did not select a term conformance check")
        report["selection"] = {
            "render_spec_path": str(render_spec.absolute()),
            "render_spec_sha256": hashlib.sha256(raw).hexdigest(),
            "project": project,
            "method": method,
            "label": label,
            "full": str(full),
            "core": str(core),
        }
        _emit(report, output)
    except _INPUT_ERRORS as error:
        raise click.ClickException(str(error)) from error
    if report["passed"] is not True:
        ctx.exit(1)
