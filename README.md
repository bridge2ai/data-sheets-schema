Executive Order 14168: This repository is under review for potential modification in compliance with Administration directives.

# data-sheets-schema

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.13964135.svg)](https://doi.org/10.5281/zenodo.13964135)

**📚 [View Documentation & Examples](https://bridge2ai.github.io/data-sheets-schema/) · [CLI Reference](https://bridge2ai.github.io/data-sheets-schema/cli/)**

A LinkML schema for Datasheets for Datasets model as published in [Datasheets for Datasets](https://m-cacm.acm.org/magazines/2021/12/256932-datasheets-for-datasets/fulltext). Inspired by datasheets as used in the electronics and other industries, Gebru et al. proposed that every dataset "be accompanied with a datasheet that documents its motivation, composition, collection process, recommended uses, and so on". To this end the authors create a series of topics and over 50 questions addressing different aspects of datasets, also useful in an AI/ML context. An example of completed datasheet for datasets can be found here:
[Structured dataset documentation: a datasheet for CheXpert](https://arxiv.org/abs/2105.03020)

Google is working with a different model called [Data Cards](https://arxiv.org/abs/2204.01075), which in practice is close to the original Datasheets for Datasets template.

This repository stores a LinkML schema representation for the original Datasheets for Datasets model, representing the topics, sets of questions, and expected entities and fields in the answers (work in progress). Beyond a less structured markdown template for this model (e.g. [template for datasheet for dataset](https://github.com/fau-masters-collected-works-cgarbin/datasheet-for-dataset-template)) we are not aware of any other structured form representing Datasheets for Datasets.

We are also tracking related developments, such as augmented Datasheets for Datasets models as in [Augmented Datasheets for Speech Datasets and Ethical Decision-Making](https://dl.acm.org/doi/10.1145/3593013.3594049).

## Citing this repository

Cite the software by its Zenodo concept DOI, [10.5281/zenodo.13964135](https://doi.org/10.5281/zenodo.13964135), which resolves to the latest archived version. So far only version 0.1.0 is archived, on 2024-10-21, with its own DOI [10.5281/zenodo.13964136](https://doi.org/10.5281/zenodo.13964136). Later releases are to be added as new versions under the same concept DOI ([issue 7029](https://github.com/bridge2ai/data-sheets-schema/issues/7029)). [`CITATION.cff`](CITATION.cff) holds the authors, the version and this DOI, and GitHub's "Cite this repository" button reads it.

**What the Zenodo archive leaves out.** Files that belong to others are not in the archive: the source documents collected for the datasheets and the RO-Crates that the projects supplied, together with other files that hold full, or nearly full, copies of them, such as saved requests, run files and test data. [`.github/zenodo-archive-leave-out.txt`](.github/zenodo-archive-leave-out.txt) lists the paths. The files are in this repository at the release tag, under their own terms. The source lists stay in the archive: [`source_manifest.yaml`](data/preprocessed/source_manifest.yaml) and the `captures.tsv` files in `data/release_*`. The datasheets stay in too. They quote their sources, and those converted from a RO-Crate repeat its text. The term lists in `data/term_authorities` keep the terms of their own sources, which the [README there](data/term_authorities/README.md) names. Some tests and make targets read the files that are left out, so run them from the repository.

## Offline API registration partitions

The offline API registration builder reads partition declarations from
[`config/audit_partitions.yaml`](config/audit_partitions.yaml) or the selected
source manifest's `projects.<project>.audit_partition`. An inline declaration
is **bounds-only and never earns calibration coverage**: it cannot contain the
SHA-256 of its own containing manifest, including that digest. Use the separate
config file to declare the selected `source_manifest_sha256` and pinned
`sizing_record` full, core and receipt files. Coverage requires parseable records
of that project and arm, matching receipt bundle/chunk identities, and sizing
that fits the declared limits. Otherwise an explicit sizing record is required.
For a calibration from another bundle, an external declaration must also name
`calibration_bundle`, with `bundle` and `chunk_manifest` pins (each has `path`,
`sha256`, and `bytes`); both pins and the deterministic chunk manifest are
verified. Explicitly requested historical sizing remains permissive about older
receipt bundles. BC1 always requires its own actual-record sizing sidecar.

## Bridge2AI Generating Center Datasheets

A language model (`claude-fable-5-2`) generated these datasheets in December 2026 from each project's documentation, under D4D schema 3.3.0. Their text was then corrected in 24 logged edits. Language models also drafted and checked these edits, which are recorded in the [provenance files](https://github.com/bridge2ai/data-sheets-schema/tree/main/data/d4d_concatenated/claudecode_release_core) beside the D4D-Core records; the full records are in [this folder](https://github.com/bridge2ai/data-sheets-schema/tree/main/data/d4d_concatenated/claudecode_release). Each datasheet page names its run, which is also the name of its folder.

Another language model scored each datasheet three times on each of two rubrics: rubric10, out of 50 points, and rubric20, out of 88 points. The evaluation pages show the first of the three scorings. The evaluator read only the datasheet, not its sources, and there is no human-written reference datasheet, so the scores do not measure accuracy. The method, all scores and their limits are in [these notes](https://github.com/bridge2ai/data-sheets-schema/blob/main/notes/corrected_december_scores_2026-12-30/README.md).

| Dataset | Subject | Data release described | Evaluation |
|---|---|---|---|
| **[AI-READI](https://bridge2ai.github.io/data-sheets-schema/html_output/AI_READI_d4d.html)** | Retinal imaging and diabetes | 4.0.0 | [rubric10](https://bridge2ai.github.io/data-sheets-schema/html_output/AI_READI_evaluation_rubric10.html), [rubric20](https://bridge2ai.github.io/data-sheets-schema/html_output/AI_READI_evaluation_rubric20.html) |
| **[CHORUS](https://bridge2ai.github.io/data-sheets-schema/html_output/CHORUS_d4d.html)** | Critical care data from hospitals | 1.0 | [rubric10](https://bridge2ai.github.io/data-sheets-schema/html_output/CHORUS_evaluation_rubric10.html), [rubric20](https://bridge2ai.github.io/data-sheets-schema/html_output/CHORUS_evaluation_rubric20.html) |
| **[CM4AI](https://bridge2ai.github.io/data-sheets-schema/html_output/CM4AI_d4d.html)** | Cell maps for AI | June 2026 (beta) | [rubric10](https://bridge2ai.github.io/data-sheets-schema/html_output/CM4AI_evaluation_rubric10.html), [rubric20](https://bridge2ai.github.io/data-sheets-schema/html_output/CM4AI_evaluation_rubric20.html) |
| **[VOICE](https://bridge2ai.github.io/data-sheets-schema/html_output/VOICE_d4d.html)** | Voice as a biomarker of health, adults | 4.0.0 | [rubric10](https://bridge2ai.github.io/data-sheets-schema/html_output/VOICE_evaluation_rubric10.html), [rubric20](https://bridge2ai.github.io/data-sheets-schema/html_output/VOICE_evaluation_rubric20.html) |
| **[Pediatric VOICE](https://bridge2ai.github.io/data-sheets-schema/html_output/VOICE_PEDIATRIC_d4d.html)** | Voice as a biomarker of health, children | 2.0.0 | [rubric10](https://bridge2ai.github.io/data-sheets-schema/html_output/VOICE_PEDIATRIC_evaluation_rubric10.html), [rubric20](https://bridge2ai.github.io/data-sheets-schema/html_output/VOICE_PEDIATRIC_evaluation_rubric20.html) |

**Historical examples, kept for comparison only.** [AI-READI](https://bridge2ai.github.io/data-sheets-schema/html_output/concatenated/curated/AI_READI_human_readable.html) (data release 2.0.0), [CM4AI](https://bridge2ai.github.io/data-sheets-schema/html_output/concatenated/curated/CM4AI_human_readable.html) (release B35XWX v1.4) and [VOICE](https://bridge2ai.github.io/data-sheets-schema/html_output/concatenated/curated/VOICE_human_readable.html) (release 2.0) were generated in a ChatGPT chat interface, were not curated by hand, and describe superseded data releases ([issue 177](https://github.com/bridge2ai/data-sheets-schema/issues/177)). [CHORUS](https://bridge2ai.github.io/data-sheets-schema/html_output/concatenated/curated/CHORUS_human_readable.html) was generated by Claude Code in December 2025 and describes the dataset as of November 2024.

[Schema example files (YAML) →](https://github.com/bridge2ai/data-sheets-schema/tree/main/src/data/examples)

## D4D-Core Schema (Recommended Entry Point)

The **D4D-Core schema** is the curated, interop-focused subset of D4D — the recommended starting point for new datasheets and for systems that exchange datasheets with RO-Crate / FAIRSCAPE / DCAT consumers. Most slots in d4d-core are paired with an external term in the [Semantic Exchange Layer](#semantic-exchange-layer-d4d--ro-crate--fairscape).

| Artifact | Path | Description |
|---|---|---|
| Source schema | [`src/data_sheets_schema/schema/data_sheets_schema_core.yaml`](https://github.com/bridge2ai/data-sheets-schema/blob/main/src/data_sheets_schema/schema/data_sheets_schema_core.yaml) | Core schema entry point (imports `D4D_Core.yaml`) |
| Module | [`src/data_sheets_schema/schema/D4D_Core.yaml`](https://github.com/bridge2ai/data-sheets-schema/blob/main/src/data_sheets_schema/schema/D4D_Core.yaml) | `CoreDataset`, `CoreDatasetCollection`, `CoreDistribution` definitions |
| Merged form | [`src/data_sheets_schema/schema/data_sheets_schema_core_all.yaml`](https://github.com/bridge2ai/data-sheets-schema/blob/main/src/data_sheets_schema/schema/data_sheets_schema_core_all.yaml) | Single-file merged schema (auto-generated) |
| HTML examples | [Bridge2AI generating-center datasheets](#bridge2ai-generating-center-datasheets) (above) | The five datasheets of December 2026 (full records) and the historical examples |
| Validate / build | `make validate-core`, `make gen-core-schema`, `make lint-core` | Core-schema-only Make targets |

**Scope:** ~95 fields across `CoreDataset`, `CoreDatasetCollection`, `CoreDistribution` and supporting classes (`Person`, `Organization`, `Creator`, `Grant`, `FundingMechanism`). The full schema (`data_sheets_schema.yaml`, ~300 slots) remains the extended reservoir.

## Semantic Exchange Layer (D4D ↔ RO-Crate / FAIRSCAPE)

The **Semantic Exchange Layer** is the canonical SKOS + SSSOM mapping between D4D and RO-Crate, FAIRSCAPE EVI, schema.org, DCAT, and Croissant RAI. Conversion is not lossless in either direction: content without a counterpart in the other format is dropped. All artifacts live in two directories:

| Artifact | Path | Description |
|---|---|---|
| SKOS alignment (authoritative) | [`src/data_sheets_schema/semantic_exchange/d4d_rocrate_skos_alignment.ttl`](https://github.com/bridge2ai/data-sheets-schema/blob/main/src/data_sheets_schema/semantic_exchange/d4d_rocrate_skos_alignment.ttl) | 100+ `skos:exactMatch` / `closeMatch` / `relatedMatch` triples |
| Comprehensive SSSOM | [`src/data_sheets_schema/semantic_exchange/d4d_rocrate_sssom_comprehensive.tsv`](https://github.com/bridge2ai/data-sheets-schema/blob/main/src/data_sheets_schema/semantic_exchange/d4d_rocrate_sssom_comprehensive.tsv) + [`d4d_rocrate_sssom_uri_comprehensive.tsv`](https://github.com/bridge2ai/data-sheets-schema/blob/main/src/data_sheets_schema/semantic_exchange/d4d_rocrate_sssom_uri_comprehensive.tsv) | One row per schema slot, generated from the schema, the SKOS TTL and the URI recommendations; drift-checked by `make check-sssom-comprehensive` |
| Structural SSSOM | [`data/semantic_exchange/d4d_rocrate_structural_mapping.sssom.tsv`](https://github.com/bridge2ai/data-sheets-schema/blob/main/data/semantic_exchange/d4d_rocrate_structural_mapping.sssom.tsv) | sssom-py-compatible 17-column structural mapping |
| Generators | [`src/semantic_exchange/`](https://github.com/bridge2ai/data-sheets-schema/tree/main/src/semantic_exchange) | Scripts that derive the comprehensive and structural tables |
| Tests | [`tests/test_semantic_exchange/`](https://github.com/bridge2ai/data-sheets-schema/tree/main/tests/test_semantic_exchange) + `tests/test_fairscape_integration/` | SSSOM column/structure validation |
| Add a new mapping | `/d4d-add-mapping` Claude Code skill ([command](.claude/commands/d4d-add-mapping.md)) | Add SKOS triples, then regenerate the comprehensive tables |

**Build / validate:**

```bash
make gen-sssom-comprehensive gen-sssom-uri-comprehensive  # regenerate the comprehensive pair
make check-sssom-comprehensive                           # drift check (writes nothing)
poetry run pytest tests/test_semantic_exchange tests/test_fairscape_integration -v
```

## Local test iteration

`make test-python` runs the full `tests` directory. For a focused change,
give explicit files or nodes in `PYTEST_PATHS`; use `PYTEST_ARGS` for flags:

```bash
make test-python PYTEST_PATHS=tests/test_ci_sharding.py
make test-python PYTEST_PATHS='tests/test_ci_sharding.py::test_one_long_case_starts_before_a_file_with_many_short_cases' PYTEST_ARGS='-q -x'
make test-python PYTEST_PATHS='tests/test_resources.py tests/test_profiles.py'
```

An explicit selection replaces `tests`; an empty selection is rejected.
Putting a path in `PYTEST_ARGS`, or using `-k`/`-m` with the default paths,
still collects the full directory. Focused runs shorten feedback during edits;
they do not replace full CI, corpus checks or the separate offline suites.
Keep concurrent test workers within one shared budget, including workers
started by tests themselves. `make test` also generates schema products and
validates examples; use it when those checks are required.

## Repository Structure

Browse the source code repository:

* **[src/data/examples/](https://github.com/bridge2ai/data-sheets-schema/tree/main/src/data/examples)** - example YAML data
* **[project/](https://github.com/bridge2ai/data-sheets-schema/tree/main/project)** - project files (do not edit these)
* **[src/](https://github.com/bridge2ai/data-sheets-schema/tree/main/src)** - source files (edit these)
  * **[src/data_sheets_schema/schema/](https://github.com/bridge2ai/data-sheets-schema/tree/main/src/data_sheets_schema/schema)** - LinkML schema (edit this); `data_sheets_schema_core.yaml` is the d4d-core entry point
  * **[src/data_sheets_schema/semantic_exchange/](https://github.com/bridge2ai/data-sheets-schema/tree/main/src/data_sheets_schema/semantic_exchange)** - canonical SKOS + SSSOM exchange-layer artifacts
  * **[src/data_sheets_schema/datamodel/](https://github.com/bridge2ai/data-sheets-schema/tree/main/src/data_sheets_schema/datamodel)** - generated Python datamodel
  * **[src/semantic_exchange/](https://github.com/bridge2ai/data-sheets-schema/tree/main/src/semantic_exchange)** - SSSOM/SKOS generator scripts
* **[data/semantic_exchange/](https://github.com/bridge2ai/data-sheets-schema/tree/main/data/semantic_exchange)** - structural SSSOM + analysis docs
* **[tests/](https://github.com/bridge2ai/data-sheets-schema/tree/main/tests)** - Python tests (`test_semantic_exchange/`, `test_fairscape_integration/`, …)

## D4D CLI

This branch introduces a unified `d4d` CLI for the Datasheets for Datasets workflow. The command is exposed through Poetry:

```bash
poetry install
poetry run d4d --help
```

After installation you can also invoke it as `d4d`, but `poetry run d4d` is the safest form while developing in the repo.

The installed package supports explicit-file API generation, presence and API
evaluation, semantic-output validation, and HTML rendering outside the checkout.
Build with `poetry build` and install the resulting wheel into your environment.
Use caller-owned input and output paths; the API workflow does not require the
study's data tree. Agentic execution requires Python 3.10 or newer and uses
the installed interpreter, schemas, playbook and transcript observer.
Repository-history maintenance commands still require a checkout.

For example, from your own project directory:

```bash
d4d api plan --project COHORT_X --bundle ./cohort.txt \
  --label review_only --out-dir ./generated
d4d evaluate presence --file ./generated/COHORT_X_d4d.yaml \
  --project COHORT_X --method external_api --output-dir ./evaluations
d4d render html ./generated/COHORT_X_d4d.yaml -o ./reports/cohort.html
d4d evaluate validate ./rating.json --input ./generated/COHORT_X_d4d.yaml \
  --agent-definition ./evaluator.md --context ./context.yaml
```

Presence evaluation and rendering make no model calls. `evaluate validate`
checks a version-2 semantic output against the original D4D, exact evaluator
definition and trusted applicability declarations. Omit `--context` when no
predicates were declared; omitted predicates remain in the denominator.

A source manifest at `PROJECT/data/preprocessed/source_manifest.yaml` owns
that project's conventional bundles, chunk manifests and generated outputs.
Run from the project root or any subdirectory, or pass
`d4d --manifest /path/to/PROJECT/data/preprocessed/source_manifest.yaml ...`
from elsewhere. Relative paths declared inside the manifest resolve from
`PROJECT`; a standalone manifest uses its own directory. Explicit `--out-dir`
continues to resolve from the caller's working directory. Repository-history
repair commands still require their original checkout.

Agentic prompts rendered with `d4d api render-prompt --runtime "Codex CLI"`
or `--runtime "Claude Code"` include commands for the current installation.
`d4d agents playbook` prints the executable playbook, and the `agents preamble`
and `agents check-echo` commands verify the selected definition using packaged
preimages when Git history is unavailable. Preserve the emitted render spec
and actual transcripts with the run.

### Command Groups

The CLI is organized into six top-level groups:

- `d4d download`: fetch, preprocess, and concatenate source materials
- `d4d evaluate`: run presence-based and LLM-based evaluations
- `d4d render`: render datasheets and evaluation outputs to HTML
- `d4d rocrate`: parse, merge, and transform RO-Crate metadata
- `d4d schema`: inspect schema metrics and validate D4D YAML
- `d4d utils`: inspect pipeline status and validate preprocessing output

Full option-by-option documentation is available in the docs site: [CLI Reference](https://bridge2ai.github.io/data-sheets-schema/cli/).

### Common Workflows

Download, preprocess, and concatenate source documents for one project:

```bash
poetry run d4d download sources --project AI_READI
poetry run d4d download preprocess --project AI_READI
poetry run d4d download concatenate --project AI_READI
```

Evaluate generated datasheets:

```bash
poetry run d4d evaluate presence --project AI_READI --method gpt5
poetry run d4d evaluate llm \
  --file data/d4d_concatenated/gpt5/AI_READI_d4d.yaml \
  --project AI_READI \
  --method gpt5 \
  --rubric both
```

Render and validate outputs:

```bash
poetry run d4d render html \
  docs/yaml_output/concatenated/gpt5/AI_READI_d4d.yaml \
  -o /tmp/AI_READI_d4d.html
poetry run d4d render html \
  docs/yaml_output/concatenated/gpt5/AI_READI_d4d.yaml \
  --template linkml \
  -o /tmp/AI_READI_d4d_linkml.html
poetry run d4d render evaluation \
  data/evaluation_llm/rubric10/concatenated/AI_READI_claudecode_agent_evaluation.json \
  -o /tmp/AI_READI_evaluation.html
poetry run d4d schema validate docs/yaml_output/concatenated/gpt5/AI_READI_d4d.yaml
poetry run d4d utils status --quick
```

### Current CLI Notes

- `d4d evaluate llm` requires `ANTHROPIC_API_KEY`.
- `d4d render html --template human-readable` renders a single datasheet YAML file to the exact `--output` path you provide and copies `datasheet-common.css` into the same directory so the HTML remains styled when opened directly.
- `d4d render html --template linkml` renders the same structured input into the more technical LinkML-style HTML view.
- `d4d render evaluation` renders evaluation JSON directly and auto-detects `rubric10` vs `rubric20` unless you specify `--rubric`.
- Evaluation naming is now consistent: if you omit `-o`, rubric10 outputs default to `*_evaluation.html`, while rubric20 outputs default to `*_evaluation_rubric20.html`.
- `d4d render generate-all` is a convenience command that points users to the bulk HTML generation workflow (`make gen-d4d-html`).
- `d4d schema` and `d4d rocrate` rely on helper scripts in `.claude/agents/scripts/`, so running from a repository checkout is important.

## Developer Documentation

<details>
Use the `make` command to generate project artefacts:

* `make all`: make everything
* `make deploy`: deploys site
</details>

## Credits

This project was made with
[linkml-project-cookiecutter](https://github.com/linkml/linkml-project-cookiecutter).
