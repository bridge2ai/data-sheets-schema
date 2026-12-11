# Structured outputs for D4D record generation (investigation, 2026-12-11)

**Question.** Can Claude's structured-output settings produce D4D records
directly from the JSON Schema LinkML generates for the D4D schema? Two settings were examined:

- **Claude API strict structured outputs**: `output_config.format` with a JSON
  schema, or `strict: true` on a tool. Decoding is constrained by a grammar
  compiled from the schema.
- **Claude Code `--json-schema`** (Agent SDK `outputFormat` / `output_format`).
  The final answer is validated against the schema and the model is re-prompted
  on a mismatch.

**Answer, in short.** The API's strict mode cannot take a D4D record schema: the
schema is 25 to 50 times over the documented per-request limits, and recursive.
Claude Code's `--json-schema` needs the schema re-declared as JSON Schema
draft-07. In a probe it did not apply the API's counted limits to a 50-property
test schema; whether it accepts the D4D schema itself (recursive, 186 to 233 KB
as a command-line argument) is untested. It checks less than the repository's
own record validation and would add the schema to every request. Current generation already
ends in records that pass validation, so neither setting is recommended for
whole-record generation now. Nothing here changes a registered condition.

**Sources** (read 2026-12-11):

- the structured-outputs guide,
  <https://platform.claude.com/docs/en/build-with-claude/structured-outputs>
  (sections "JSON Schema limitations" and "Tips for reducing schema complexity");
- Claude Code's headless documentation, <https://code.claude.com/docs/en/headless>;
- the Agent SDK page,
  <https://code.claude.com/docs/en/agent-sdk/structured-outputs>.

**Schemas** (commit 87e6df87a):

- full: `project/jsonschema/data_sheets_schema.schema.json`;
- core: `poetry run gen-json-schema src/data_sheets_schema/schema/data_sheets_schema_core.yaml`,
  not committed (the command reproduces it).

**Scripts** (`scripts/adhoc/`, each with a header):

- `analyze_d4d_jsonschema_for_structured_outputs_20261211.py`: keyword, format,
  pattern and enum inventory, plus reference cycles.
- `count_strict_limits_d4d_jsonschema_20261211.py`: optional and union-type
  parameters per definition reachable from a root.
- `section_closure_limits_d4d_20261211.py`: the same counts summed over the
  closure of each top-level slot, split into list and scalar optionals and into
  null-only and mixed-type unions.
- `draft7_and_baseline_check_20261211.py`: re-declares the schemas as draft-07,
  validates named committed records, and counts recorded validation outcomes.
- `probe_claude_cli_json_schema_20261211.sh`: the two Claude Code probes below.

## 1. API strict mode: over the limits, and recursive

The guide's limits per request:

- at most 20 strict tools;
- at most 24 optional parameters in total;
- at most 16 parameters with a union type in total (`anyOf`, or a type array
  such as `["string", "null"]`);
- an internal grammar-size limit, which fails with "Schema is too complex for
  compilation".

It also lists what is not supported: recursive schemas, `oneOf`, `not`,
numeric and length constraints, and `additionalProperties` other than `false`.

| Schema (root definition) | Definitions reachable | Properties | Optional | Union-type |
|---|---|---|---|---|
| full (`Dataset`) | 89 | 874 | 864 | 849 |
| core (`CoreDataset`) | 75 | 621 | 615 | 605 |
| per-request limit | | | 24 | 16 |

- **Recursion.** `Dataset.subsets` points to `DataSubset`, and
  `DataSubset.parent_datasets` and `DataSubset.resources` point back to
  `Dataset`. In the core schema `CoreDataset.resources` points to itself.
- **Root object.** It carries `additionalProperties: true`. The class
  definitions are closed, so rooting a request at a definition avoids this.
- **Within the supported subset:** no `oneOf`, `not`, `allOf`, numeric,
  length or `minItems` keywords, and no `anyOf` beside `type` or
  `properties`. Two patterns (DOI, ORCID) use anchors, `\d`, character classes
  and simple quantifiers, which the guide lists as supported; the DOI pattern's
  open-ended `{4,}` is not named explicitly. The `date` and `date-time`
  formats are both listed as supported.
- **Sectioning.** Each of the 99 top-level slots of `Dataset` was taken
  together with everything it references, as if sent alone:
  - 67 fit the limits;
  - 32 do not;
  - the largest, `subsets`, reaches 776 parameters.

  For `CoreDataset`, 57 of 85 fit and the largest (`instances`) has 44.
  Every request can hold at most 16 union-type parameters, so a record built
  this way needs at least 54 requests (full) or 38 (core). The real number is
  higher, because definitions shared between sections count once per request,
  and slots over the limit on their own must be split further.
- **Every union is "a value or null".** None mixes two non-null types. Making
  every slot required and non-nullable, with an empty value meaning absent,
  would therefore remove both counted limits on paper. It would not remove the
  recursion. Whether the resulting grammar compiles is untested. It would also
  oblige the model to write every one of several hundred keys in every record.

## 2. Claude Code `--json-schema`: validate and retry

The documentation says:

- Claude Code adds a `StructuredOutput` tool and validates the tool input with
  a JSON Schema draft-07 validator.
- A mismatch comes back as an error tool result and the model calls the tool
  again.
- Running out of retries ends with `error_max_structured_output_retries` and
  no `structured_output` field.
- `format` is accepted as an annotation and not enforced.

Two probes were run on 2026-12-11 with Claude Code 2.1.345. Both used an
invented prompt, no tools, no MCP servers and an empty directory outside any
checkout.

1. **2019-09 schema: refused at startup** (exit 1, no model call):
   `Error: --json-schema is not a valid JSON Schema: no schema with key or ref
   "https://json-schema.org/draft/2019-09/schema"`.
   LinkML's `gen-json-schema` declares 2019-09, so its output must be
   re-declared as draft-07 before use.
2. **50-property schema: completed.** The schema had 30 optional strings and
   20 required `["string", "null"]` properties, over both API limits. The run
   ended `success` in 2 turns, and `structured_output` held all 50 keys and
   validated against the schema. On this schema, the CLI did not apply the API's
   counted limits.

The D4D schema itself was not passed to the CLI: if accepted, that is a model
call carrying the whole schema, which needs its own approval.

**Draft-07 conversion.** Re-declaring both schemas as draft-07 and rooting them at
`Dataset` and `CoreDataset` passes `Draft7Validator.check_schema`. The 12 most
recent committed release-arm records (6 full, 6 core) validate against them with
no errors. The repository's own check is stricter: `check_record` uses the
compiled record contract, with closed records and the required-values policy. A
schema-valid `StructuredOutput` is therefore not by itself a record that passes it.

**Size of the schema in every request** (estimates at about 4 characters per
token, not measured with token counting):

| Schema (draft-07, minified) | With descriptions | Approx. tokens | Without description, title, comments, examples | Approx. tokens |
|---|---|---|---|---|
| full | 233,074 bytes | ~58k | 57,055 bytes | ~14k |
| core | 185,708 bytes | ~46k | 45,818 bytes | ~11k |

## 3. What generation achieves today

These counts come from the `validation` blocks of the 317 committed provenance
records, split by the runtime each record names in `model.agent_runtime`. The
`claudecode_agent*` directories hold records from both runtimes. Each
`passed` value is the verdict recorded under the schema that block names; this
investigation did not re-run validation.

- Claude Code runtime: 166 of 166 passed (151 in the `claudecode_agent*`
  directories, 15 in the release arm);
- Claude API runtime: 123 of 144 passed (105 of 125 in the `claudecode_agent*`
  directories, 18 of 19 in `claudecode_api_core`). 91 of the 134 API records
  that carry `api_usage` have a repair row; what each repair changed was not
  checked;
- 7 records carry no validation block.

## 4. Fit with the current pipeline

- **Record format.** Records are YAML with a `#` provenance header, passed
  through the write-time normaliser. A structured answer arrives as JSON (the
  `StructuredOutput` tool input, or the response body) and needs a conversion
  step.
- **API path.** Its `full` phase also returns a coverage receipt and its report
  phase a dispositions table. A JSON-only answer carries neither unless the
  schema includes them.
- **Effort routing.** The runner sends `output_config` (for `effort`) through
  `extra_body`. Whether the provider route used for API runs forwards
  `output_config.format` is not established.
- **Agentic path.** The record is written with the file tools.
  `--json-schema` would change the playbook protocol and the record's route
  to disk.
- **Conditions.** Either setting would be a new registered condition, with its
  own prompt pins and canary, not a change to an existing one.

## 5. Options

- (a) **API strict mode, sectioned:** at least 54 requests per full record and
  38 per core record as generated, plus a step to reassemble and reconcile the
  sections. Not recommended.
- (b) **API strict mode with every slot required and non-nullable:** the counted
  limits vanish on paper, but recursion must still be cut and compilation is
  untested. Not recommended without a separate case.
- (c) **Claude Code `--json-schema` with the draft-07 core or full schema:**
  untested with the D4D schema; probe 2 shows only that the counted limits were
  not applied to a small flat schema. The cost is the schema in every request
  plus retries, and it does not replace `check_record`. Worth one record on invented input, as its
  own registered condition, only if repair rounds prove costly.
- (d) **Keep generation as it is**, and consider strict output only for small
  fixed-shape steps whose schema fits the limits: receipt entries, dispositions
  rows, review verdicts. These are candidates, not tested.

Recommendation: (d) now, with (c) held for a measured need.

## Not established

- whether Claude Code accepts the converted D4D schema (recursive, 186 to 233 KB
  as a command-line argument);
- whether Claude Code's `StructuredOutput` tool is ever strict for a schema
  that fits the API limits;
- its retry limit;
- its behaviour on a recursive schema;
- the measured token cost of a schema-bearing request;
- whether the API provider route forwards `output_config.format`.
