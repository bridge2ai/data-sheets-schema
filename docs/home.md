# Datasheets for Datasets Schema

**📚 View:** [Schema Documentation](index.md) | [CLI Reference](cli.md) | [D4D Examples](https://github.com/bridge2ai/data-sheets-schema/tree/main/src/data/examples) | [About](about.md)

A LinkML schema for Datasheets for Datasets model as published in [Datasheets for Datasets](https://m-cacm.acm.org/magazines/2021/12/256932-datasheets-for-datasets/fulltext). Inspired by datasheets as used in the electronics and other industries, Gebru et al. proposed that every dataset "be accompanied with a datasheet that documents its motivation, composition, collection process, recommended uses, and so on".

## Bridge2AI Generating Center Datasheets

A language model (`claude-fable-5-2`) generated these datasheets in December 2026 from each project's documentation, under schema 3.3.0. Their text was then corrected in 24 places. Language models also drafted and checked the corrections, which are logged in the [provenance files](https://github.com/bridge2ai/data-sheets-schema/tree/main/data/d4d_concatenated/claudecode_release_core) beside the D4D-Core records; the full records are in [this folder](https://github.com/bridge2ai/data-sheets-schema/tree/main/data/d4d_concatenated/claudecode_release).

The evaluation pages show scores given by another language model. There is no human-written reference datasheet, so the scores do not measure accuracy. The method, all scores and their limits are in [these notes](https://github.com/bridge2ai/data-sheets-schema/blob/main/notes/corrected_december_scores_2026-12-30/README.md).

| Dataset | Subject | Data release described | Evaluation |
|---|---|---|---|
| **[AI-READI](html_output/AI_READI_d4d.html)** | Retinal imaging and diabetes | 4.0.0 | [rubric10](html_output/AI_READI_evaluation_rubric10.html), [rubric20](html_output/AI_READI_evaluation_rubric20.html) |
| **[CHORUS](html_output/CHORUS_d4d.html)** | Critical care data from hospitals | 1.0 | [rubric10](html_output/CHORUS_evaluation_rubric10.html), [rubric20](html_output/CHORUS_evaluation_rubric20.html) |
| **[CM4AI](html_output/CM4AI_d4d.html)** | Cell maps for AI | June 2026 (beta) | [rubric10](html_output/CM4AI_evaluation_rubric10.html), [rubric20](html_output/CM4AI_evaluation_rubric20.html) |
| **[VOICE](html_output/VOICE_d4d.html)** | Voice as a biomarker of health, adults | 4.0.0 | [rubric10](html_output/VOICE_evaluation_rubric10.html), [rubric20](html_output/VOICE_evaluation_rubric20.html) |
| **[Pediatric VOICE](html_output/VOICE_PEDIATRIC_d4d.html)** | Voice as a biomarker of health, children | 2.0.0 | [rubric10](html_output/VOICE_PEDIATRIC_evaluation_rubric10.html), [rubric20](html_output/VOICE_PEDIATRIC_evaluation_rubric20.html) |

**Historical examples, kept for comparison only.** [AI-READI](html_output/concatenated/curated/AI_READI_human_readable.html) (data release 2.0.0), [CM4AI](html_output/concatenated/curated/CM4AI_human_readable.html) (release B35XWX v1.4) and [VOICE](html_output/concatenated/curated/VOICE_human_readable.html) (release 2.0) were generated in a ChatGPT chat interface, were not curated by hand, and describe superseded data releases ([issue 177](https://github.com/bridge2ai/data-sheets-schema/issues/177)). [CHORUS](html_output/concatenated/curated/CHORUS_human_readable.html) is an older rendering of a D4D-Core record.

[View all D4D examples →](https://github.com/bridge2ai/data-sheets-schema/tree/main/src/data/examples)

## D4D-Core Schema (Recommended Entry Point)

A curated, interop-focused subset of D4D — the recommended starting point for new datasheets and for systems that exchange datasheets with RO-Crate / FAIRSCAPE / DCAT consumers. See **[D4D-Core →](d4d_core.md)** for the schema YAMLs, merged form, validation targets, and HTML examples. Each d4d-core slot is paired with a SKOS-aligned external term in the **[Semantic Exchange Layer →](semantic_exchange.md)**.

## Semantic Exchange Layer (D4D ↔ RO-Crate / FAIRSCAPE)

The canonical SKOS + SSSOM mapping that lets a D4D datasheet round-trip through RO-Crate, FAIRSCAPE EVI, schema.org, DCAT, and Croissant RAI. See **[Semantic Exchange →](semantic_exchange.md)** for the SKOS TTL, semantic + structural SSSOM, generator scripts, and the `/d4d-add-mapping` workflow for new mappings.

## Repository Structure

Browse the source code repository on GitHub:

* **[src/data/examples/](https://github.com/bridge2ai/data-sheets-schema/tree/main/src/data/examples)** - Example data files
* **[project/](https://github.com/bridge2ai/data-sheets-schema/tree/main/project)** - Generated project files (JSON Schema, OWL, SHACL, etc.)
* **[src/](https://github.com/bridge2ai/data-sheets-schema/tree/main/src)** - Source files
  * **[src/data_sheets_schema/schema/](https://github.com/bridge2ai/data-sheets-schema/tree/main/src/data_sheets_schema/schema)** - LinkML schema source (edit here); `data_sheets_schema_core.yaml` is the d4d-core entry point
  * **[src/data_sheets_schema/semantic_exchange/](https://github.com/bridge2ai/data-sheets-schema/tree/main/src/data_sheets_schema/semantic_exchange)** - canonical SKOS + SSSOM exchange-layer artifacts
  * **[src/data_sheets_schema/datamodel/](https://github.com/bridge2ai/data-sheets-schema/tree/main/src/data_sheets_schema/datamodel)** - Generated Python datamodel
  * **[src/semantic_exchange/](https://github.com/bridge2ai/data-sheets-schema/tree/main/src/semantic_exchange)** - SSSOM/SKOS generator scripts
* **[data/semantic_exchange/](https://github.com/bridge2ai/data-sheets-schema/tree/main/data/semantic_exchange)** - structural SSSOM + analysis docs
* **[tests/](https://github.com/bridge2ai/data-sheets-schema/tree/main/tests)** - Python tests (`test_semantic_exchange/`, `test_fairscape_integration/`, …)
* **[data/](https://github.com/bridge2ai/data-sheets-schema/tree/main/data)** - D4D metadata and evaluation data

## Quick Links

- **[D4D-Core](d4d_core.md)** - Curated interop-focused schema subset (recommended entry point)
- **[Semantic Exchange](semantic_exchange.md)** - SKOS + SSSOM mapping to RO-Crate / FAIRSCAPE
- **[Schema Documentation](index.md)** - Complete schema reference (classes, slots, enumerations)
- **[CLI Reference](cli.md)** - Command groups, flags, and workflow examples for `d4d`
- **[D4D Examples](https://github.com/bridge2ai/data-sheets-schema/tree/main/src/data/examples)** - View rendered datasheets for Bridge2AI projects
- **[GitHub Repository](https://github.com/bridge2ai/data-sheets-schema)** - Source code and development
- **[Issues](https://github.com/bridge2ai/data-sheets-schema/issues)** - Report bugs or request features

## Related Resources

- **Original Paper**: [Datasheets for Datasets (Gebru et al. 2021)](https://m-cacm.acm.org/magazines/2021/12/256932-datasheets-for-datasets/fulltext)
- **Example**: [Structured dataset documentation: a datasheet for CheXpert](https://arxiv.org/abs/2105.03020)
- **Google's Alternative**: [Data Cards](https://arxiv.org/abs/2204.01075)
- **Augmented Model**: [Augmented Datasheets for Speech Datasets](https://dl.acm.org/doi/10.1145/3593013.3594049)

## About This Project

This repository stores a LinkML schema representation for the original Datasheets for Datasets model, representing the topics, sets of questions, and expected entities and fields in the answers. The schema includes **76 classes**, **272 unique slots**, and comprehensive coverage of:

- **Motivation** - Why was the dataset created?
- **Composition** - What's in the dataset?
- **Collection** - How was data collected?
- **Preprocessing** - What preprocessing was done?
- **Uses** - What should the dataset be used for?
- **Distribution** - How is the dataset distributed?
- **Maintenance** - Who maintains the dataset?
- **Ethics** - What ethical reviews were conducted?
- **Human Subjects** - What protections for human subjects?
- **Data Governance** - How is the data governed?

This project was made with [linkml-project-cookiecutter](https://github.com/linkml/linkml-project-cookiecutter).
