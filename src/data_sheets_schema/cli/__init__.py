"""D4D Command-Line Interface.

Unified CLI for D4D data sheets schema operations.

Usage:
    d4d --help
    d4d download sources --project AI_READI
    d4d evaluate presence --project AI_READI --method gpt5
    d4d utils status --quick
    d4d validate datasheet.yaml --schema core
"""

import click

@click.group()
@click.version_option()
@click.option("--manifest", default=None, envvar="D4D_MANIFEST", is_eager=True,
              help="the source manifest that is the project registry for every command "
                   "that names a --project and has no --manifest of its own (#623); "
                   "default data/preprocessed/source_manifest.yaml")
def cli(manifest):
    """D4D command-line interface for dataset documentation."""
    pass

# Import and register subcommands
from . import download, evaluate, utils, rocrate, schema, render, healthsheet, runs, provenance, api, enrich, prompt, derive, bundle, receipts, review, agents, validate, terms

cli.add_command(download.download)
cli.add_command(evaluate.evaluate)
cli.add_command(utils.utils)
cli.add_command(rocrate.rocrate)
cli.add_command(healthsheet.healthsheet)
cli.add_command(runs.runs)
cli.add_command(enrich.enrich)
cli.add_command(provenance.provenance)
cli.add_command(schema.schema)
cli.add_command(render.render)
cli.add_command(api.api)
cli.add_command(prompt.prompt)
cli.add_command(derive.derive)
cli.add_command(bundle.bundle)
cli.add_command(receipts.receipts)
cli.add_command(review.review)
cli.add_command(agents.agents)
cli.add_command(validate.validate)
cli.add_command(terms.terms)

if __name__ == "__main__":
    cli()
