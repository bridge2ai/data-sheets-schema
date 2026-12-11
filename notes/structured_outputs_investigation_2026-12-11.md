# Structured outputs for D4D record generation (investigation, 2026-12-11)

**Question.** Can Claude's structured-output settings produce D4D records
directly from the JSON Schema that LinkML generates for the D4D schema? Two
settings were examined:

- **Claude API strict structured outputs**: `output_config.format` with a JSON
  schema, or `strict: true` on a tool. Decoding is constrained by a grammar
  compiled from the schema.
- **Claude Code `--json-schema`** (Agent SDK `outputFormat` / `output_format`).
  The final answer is validated against the schema and the model is asked
  again after a mismatch.

**Answer, in short.**

- **API strict mode cannot take a D4D record schema.** The schema is about 26
  to 53 times over the documented per-request limits, and it is recursive.
- **Claude Code `--json-schema` is untested with the D4D schema itself.**
  - It refuses the 2019-09 schema LinkML emits, so the schema must first be
    re-declared as draft-07.
  - In a probe it did not apply the API's counted limits to a 50-property
    test schema.
  - Whether it accepts the D4D schema (recursive, 186 to 241 KB) is untested,
    and its documentation points to the API's limitations list, which
    excludes recursion.
  - If it works, it would add a JSON Schema check during generation. That is
    not the check `linkml-validate` runs (the two disagree in both
    directions, section 2), so `linkml-validate` would still be needed
    afterwards.
- **Recorded validation outcomes:** all 166 Claude Code-runtime records passed.
  On the Claude API runtime, 21 of 144 records failed, and 91 of 134 carry a
  repair row.

Neither setting is recommended for whole-record generation now. Nothing here
changes a registered condition.

**Sources** (read 2026-12-11):

- the structured-outputs guide,
  <https://platform.claude.com/docs/en/build-with-claude/structured-outputs>
  ("JSON Schema limitations" and "Tips for reducing schema complexity");
- Claude Code's headless documentation, <https://code.claude.com/docs/en/headless>;
- the Agent SDK page, <https://code.claude.com/docs/en/agent-sdk/structured-outputs>.

**Inputs, all at commit 87e6df87a:**

- full schema: `project/jsonschema/data_sheets_schema.schema.json`;
- core schema: `poetry run gen-json-schema src/data_sheets_schema/schema/data_sheets_schema_core.yaml`,
  not committed (the command reproduces it byte for byte);
- the committed provenance records under `data/d4d_concatenated`.

**Scripts** (`scripts/adhoc/`, each with a header naming its inputs and
outputs):

- `analyze_d4d_jsonschema_for_structured_outputs_20261211.py`: keyword,
  format, pattern and enum inventory, plus reference cycles.
- `count_strict_limits_d4d_jsonschema_20261211.py`:
  - optional and union-type parameters over every definition reachable from
    a root;
  - the reference edges on a cycle;
  - the scalars with no natural empty value.
- `section_closure_limits_d4d_20261211.py`: the same counts summed over the
  closure of each top-level slot, with the root excluded and included.
- `draft7_and_baseline_check_20261211.py`:
  - the draft-07 re-declaration, its check and its sizes;
  - validation of the named records;
  - recorded validation outcomes at a given commit.
- `compare_draft07_and_linkml_validate_20261211.py`: where the draft-07 check
  and `linkml-validate` disagree, on one committed record.
- `check_new_files_against_specificity_tokens_20261211.py`: applies the
  generation-specificity scanner's token patterns to named files, including
  `.md` and `.sh` files outside its module scope.
- `probe_claude_cli_json_schema_20261211.sh`: the two Claude Code probes
  below. It makes a model call; each run needs the owner's yes.

## 1. API strict mode: over the limits, and recursive

The guide's limits:

- at most 20 strict tools per request;
- at most 24 optional parameters in total across all strict schemas;
- at most 16 parameters with a union type in total (`anyOf`, or a type array
  such as `["string", "null"]`);
- an internal grammar-size limit ("Schema is too complex for compilation");
- a 180-second compilation timeout.

Not supported: recursive schemas, `oneOf`, `not`, numeric and length
constraints, array constraints beyond `minItems` 0 or 1, and
`additionalProperties` other than `false`.

The guide does not say whether properties of nested objects reached through
`$defs` count toward the 24 and 16, or whether a definition used twice counts
twice. The table counts every property of every reachable definition once. The
"root alone" row does not depend on that assumption and is already over both
limits.

| Schema (root definition) | Definitions reachable | Properties | Optional | Union-type |
|---|---|---|---|---|
| full (`Dataset`) | 89 | 874 | 864 | 849 |
| full, root alone | 1 | 99 | 98 | 97 |
| core (`CoreDataset`) | 75 | 621 | 615 | 605 |
| core, root alone | 1 | 85 | 84 | 83 |
| per-request limit | | | 24 | 16 |

That is 36 and 53 times the two limits for the full schema, and 26 and 38 times
for the core schema.

- **Recursion.**
  - The full schema has six edges on a cycle: `Dataset.subsets → DataSubset`,
    `Dataset.parent_datasets → Dataset`, `Dataset.resources → Dataset`,
    `DataSubset.subsets → DataSubset`, `DataSubset.parent_datasets → Dataset`
    and `DataSubset.resources → Dataset`.
  - The core schema has one: `CoreDataset.resources → CoreDataset`.
- **Root object.** It carries `additionalProperties: true`. Every class
  definition is closed, so rooting a request at a definition avoids it.
- **Within the supported subset.**
  - There are no `oneOf`, `not`, `allOf`, numeric, length or `minItems`
    keywords, and no `anyOf` beside `type` or `properties`.
  - Two patterns occur (DOI and ORCID). They use anchors, `\d`, character
    classes and quantifiers. The guide lists anchors, `\d`, character
    classes and "simple `{n,m}` cases" as supported. It does not name
    `{n}`, the open-ended `{4,}` or the escaped literals `\.` and `\/`.
  - The `date` and `date-time` formats (2 and 21 occurrences in the full
    schema, 2 and 12 in the core) are both listed as supported.
- **Sectioning.** Here each top-level slot is taken with everything it
  references, as if sent alone.

  | | Full (99 slots) | Core (85 slots) |
  |---|---|---|
  | Slots that fit, recursion cut at the root | 67 | 57 |
  | Slots that fit, root included | 65 | 56 |
  | Largest slot, recursion cut at the root | `subsets`, 776 parameters | `instances`, 44 parameters |
  | Largest slot, root included | 875 parameters | 622 parameters |
  | Minimum requests, ceil(total unions / 16) | 54 | 38 |
  | Requests if each slot is sent with its own closure, recursion cut at the root (a lower bound) | 180 | 113 |

  - With the recursion cut, `parent_datasets` and `resources` (full) and
    `resources` (core) fit only because the cut removes their re-entry into
    the root.
  - With the root included, each slot that refers back to the root carries
    the whole schema.
  - The minimum-requests figure uses the counting assumption above. It is
    loose, as the per-slot figure shows.
- **Every union is "a value or null".** None mixes two non-null types, so
  making every slot required and non-nullable would remove both counted limits
  on paper. Three problems remain:
  - It does not remove the recursion.
  - Whether the grammar compiles is untested.
  - "An empty value means absent" works only for lists and plain strings. 97
    reachable scalars (full) and 56 (core) have no natural empty value:

    | Type | Full | Core |
    |---|---|---|
    | boolean | 26 | 18 |
    | integer | 10 | 3 |
    | number | 3 | 1 |
    | enum | 16 | 11 |
    | `date` or `date-time` | 14 | 5 |
    | single object | 28 | 18 |

    Strict mode enforces `date` and `date-time`, so `""` is not valid
    there. Each of these would need a sentinel value, which changes what a
    value means; without one, the model must assert a value it may not have.

## 2. Claude Code `--json-schema`: validate and retry

The documentation says:

- **Mechanism.** Claude Code adds a `StructuredOutput` tool. The SDK
  validates the schema as JSON Schema draft-07, rejects schemas declaring a
  newer version, and checks the tool input against the schema.
- **Retries.** A mismatch comes back as an error tool result and the model
  calls the tool again. Running out of retries ends with
  `error_max_structured_output_retries` and no `structured_output` field.
- **Formats.** `format` is accepted as an annotation and not enforced.
- **Limits.** For "the full list of supported features and limitations", the
  Agent SDK page links to the API's "JSON Schema limitations" section, which
  lists recursive schemas as unsupported.

Two probes were run on 2026-12-11 with Claude Code 2.1.345. The version was read
with `claude --version` in the same session; the probe outputs do not record
it, and the script now does. The answering model was `claude-opus-5-5`
(`modelUsage` in the output). Setup:

- an invented prompt;
- no tools and no MCP servers;
- a directory holding only the schema file, outside any checkout (the revised
  script also writes `claude_version.txt` there before each run).

User-level settings were not isolated.

1. **The 2019-09 schema was refused at startup** (exit 1, no model call):
   `Error: --json-schema is not a valid JSON Schema: no schema with key or ref
   "https://json-schema.org/draft/2019-09/schema"`.
   LinkML's `gen-json-schema` declares 2019-09.
2. **The 50-property schema completed.** It had 30 optional strings and 20
   required `["string", "null"]` properties, over both API limits.
   - The run ended `success` in 2 turns.
   - `structured_output` held all 50 keys and validated against the schema.
   - On this flat schema, the CLI did not apply the API's counted limits.
   - The model filled every optional key and returned no nulls, so neither
     the omission branch nor the null branch was exercised.

**What was not tested.** The D4D schema itself was not passed to the CLI: if
accepted, that is a model call carrying the whole schema, which needs its own
approval. Two things are open:

- **Recursion through the CLI.** The SDK page's pointer to the API list leans
  towards unsupported.
- **Passing the schema as one command-line argument.** macOS allows about
  1 MiB of arguments in total. On Linux a single argument is limited to
  128 KiB (`MAX_ARG_STRLEN`); this was not tested on Linux.

**Draft-07 conversion.** Re-declaring both schemas as draft-07, rooted at
`Dataset` and `CoreDataset`, passes Python `jsonschema`'s
`Draft7Validator.check_schema`. That library ignores keywords draft-07 does
not define (`$defs` among them), and Claude Code's own validator was not run
on these schemas.

The test records were 6 full and 6 core records from two of the five projects
in the three replicates of the latest committed release label. Only two
projects were used because an ongoing benchmark bars reading some projects'
generated records; the other three were not checked. The records validate
against the converted schemas with no errors. The script's positive control
(an unknown top-level key added to one record) is reported as an error under
each schema.

To list the release directories:
`git ls-tree -r --name-only 87e6df87a -- data/d4d_concatenated/claudecode_release data/d4d_concatenated/claudecode_release_core`.
It prints every file (135 paths); the 12 records are the `*_d4d.yaml` and
`*_d4d_core.yaml` files of the two projects.

**Relation to the repository's check.** D4D records are validated with
`linkml-validate -C Dataset` or `-C CoreDataset`
(`api_runner._validator_lines`). Its default plugin is LinkML's JSON Schema
plugin with `closed: true`. A `--json-schema` check is a JSON Schema check
derived from the same LinkML schema, but it is not the same check.

`compare_draft07_and_linkml_validate_20261211.py` was run on one committed
release record, which passes both checks as committed. It shows two
differences:

- **Formats.** A `date-time` slot set to `not-a-date` passes the draft-07
  check, which applies no format checker (Claude Code does not enforce
  `format`). It fails `linkml-validate`, which enforces formats.
- **Subclass slots.** An item under `resources` carrying `is_data_split`, a
  slot that only a subclass declares, fails the draft-07 check. It passes
  `linkml-validate`, which admits subclasses of a slot's declared class.

So `linkml-validate` would still be needed after generation. The pipeline's
post-generation checks (pair consistency, grounding, term conformance, form)
are not schema checks and would be unaffected.

**Size of the schema.** It is expected to be sent with each request, as the
`StructuredOutput` tool's input schema. The token figures below are
estimates at about 4 characters per token, not counted.

| Schema (draft-07) | As written | Minified | Approx. tokens | Minified, annotation keywords removed | Approx. tokens |
|---|---|---|---|---|---|
| full | 240,763 bytes | 233,074 bytes | ~58k | 60,652 bytes | ~15k |
| core | 192,075 bytes | 185,708 bytes | ~46k | 49,228 bytes | ~12k |

"Annotation keywords removed" means `description`, `title`, `$comment` and
`examples` are dropped where they are schema keywords. Slots with those names
are kept.

## 3. Recorded validation outcomes, all committed records (at 87e6df87a)

These counts come from the `validation` blocks of the 317 committed provenance
records. Each record's runtime is read from `model.agent_runtime`; the
`claudecode_agent*` directories hold records from both runtimes.

The records span several arms and months. Each `passed` value is the verdict
recorded under the schema that block names, and this investigation did not
re-run validation.

- **Claude Code runtime:** 166 of 166 passed. That is 151 in the
  `claudecode_agent*` directories and 15 in the release arm.
- **Claude API runtime:** 123 of 144 passed (105 of 125 in the
  `claudecode_agent*` directories and 18 of 19 in `claudecode_api_core`).
  91 of the 134 API records that carry `api_usage` have a repair row; what
  each repair changed was not checked.
- **No validation block:** 7 records.

## 4. Fit with the current pipeline

- **Record format.**
  - Records are YAML with a `#` provenance header.
  - Those the API runner writes, and the native completed-run path, pass
    through the write-time normaliser; the agentic runtime has none.
  - A structured answer arrives as JSON (the `StructuredOutput` tool input,
    or the response body) and would need a conversion step.
- **API path.** Its `full` phase also returns a coverage receipt, and its
  report phase a dispositions table. A JSON-only answer carries neither unless
  the schema includes them.
- **Provider route.** The runner sends `output_config` (for `effort`)
  through `extra_body`. Whether the provider route used for API runs forwards
  `output_config.format` is not established.
- **Agentic path.** The record is written with the file tools.
  `--json-schema` would change the playbook protocol and the record's route
  to disk.
- **Conditions.** Either setting would be a new registered condition, with its
  own prompt pins and canary, not a change to an existing one.

## 5. Options

- **(a) API strict mode, in sections.** It needs at least 54 requests per full
  record and 38 per core record by the counting above (180 and 113 if each
  slot is sent with its own closure, with the recursion cut at the root), plus
  a step to reassemble and reconcile the sections. Not recommended.
- **(b) API strict mode with every slot required and non-nullable.** The
  counted limits vanish on paper. But the recursion must still be cut,
  compilation is untested, and 97 (full) or 56 (core) scalars need sentinel
  values. Not recommended.
- **(c) Claude Code `--json-schema` with the draft-07 core or full schema.**
  It is untested with the D4D schema; probe 2 shows only that the counted
  limits were not applied to a small flat schema. If it works, it adds a JSON
  Schema check during generation; `linkml-validate` would still run
  afterwards. The cost is the schema in each request plus retries. It is worth one record on
  invented input, as its own registered condition, only if a measured need
  appears. None is recorded: every repair row counted in section 3 is on the
  Claude API runtime, which `--json-schema` does not serve, and all 166
  Claude Code-runtime records passed.
- **(d) Keep generation as it is.** Consider strict output only for small
  fixed-shape steps whose schema fits the limits: receipt entries,
  dispositions rows, review verdicts. These are candidates, not tested.

Recommendation: (d) now, with (c) held until there is a measured need.

## Not established

- whether Claude Code accepts the converted D4D schema, including its
  recursion;
- whether a 186 to 241 KB schema can be passed as one argument on Linux;
- whether Claude Code's `StructuredOutput` tool is ever strict for a schema
  that fits the API limits;
- its retry limit;
- the measured token cost of a schema-bearing request;
- whether the API provider route forwards `output_config.format`;
- how often the two checks disagree on real model output (two differences are
  shown above on one record).

*Revised after the read-only review of PR 6836 (issues 6837 to 6858) and its
re-check (issues 6859 to 6865).*
