# Benchmark v2 verifier: interface (mechanics only)

**Date:** 2026-12-11, revised 2026-12-12. **Serves:** benchmark v2 spec section 5 and section 8 step 2 (the verifier PR).
**Status:** draft for the verifier PR. It defines file formats, a path grammar, checks and error codes.
It contains no benchmark items and no facts about any dataset. Which facts become items, and which
cases and expected answers the tests use, are not decided here (spec section 4, "Discretionary choices").

## 1. Where the verifier runs and what it reads

- It is one file, `scripts/adhoc/verify_benchmark_v2_20261211.py`, using the Python standard library (Python
  3.10 or later whose `sys` module has `get_int_max_str_digits` and `set_int_max_str_digits`, the integer-string
  limit it sets and restores: issues 6874, 6885, 6893; run on CPython 3.10.16, 3.12 and 3.13) and PyYAML only. It runs no git command, makes no network call and imports nothing from this repository.
- It runs inside a workspace directory (`--workspace`, default the current directory). Every path it
  takes is relative to the workspace and uses `/` as its only separator. A path is refused if it is
  absolute, has a `.`, `..` or empty part, contains a backslash, or passes through a symlink anywhere
  along it, even one that resolves inside the workspace: each file has one spelling, which the freeze pins
  by name (issues 6807, 6831).
- Every input file is UTF-8. A YAML file may begin with a UTF-8 byte-order mark; a JSON file may not
  (issue 6829). A bundle is decoded as the chunker decodes it, so a leading byte-order mark there is kept as
  part of its first line; a bundle is pinned bytes either way (issue 6869).
- It reads only:
  - the pinned authorities it needs: each project's bundle and chunk manifest, and the merged schema;
  - the files named on its command line (an items file and a sweep file per project, or a split manifest);
  - in split-manifest mode, the file each manifest row names (section 5; issue 6879);
  - an existing diagnostics destination, to decide whether it may be replaced (section 6; issue 6824).
- Authorities sit at the same relative paths in the workspace as in the repository
  (for example `data/release_2026-12/<PROJECT>_preprocessed.txt`). Each is pinned in the verifier's
  registry by path, sha256 and size, taken from spec section 2. Before it is parsed, an authority must be
  a regular file, not a symlink, of the pinned size and sha256.
- The registry can be replaced only through the library interface (tests pass a synthetic registry).
  The command line accepts no path, hash or size override.
- It assumes no other process changes the workspace while it runs. It refuses symlinks it finds, but a
  directory swapped for a symlink between its check and its read is not detected; the command audit
  (spec section 4) is what would show such a swap (issue 6803).

## 2. Items file (one per project)

YAML. Duplicate mapping keys anywhere in the file are an error (`E_DUPLICATE_KEY`).

Top-level keys. Required: `benchmark_version` (2), `project`, `schema_version`, `pinned_authority_commit`,
`bundle` (`path`, `sha256`, `md5`, `bytes`, `lines`), `chunk_manifest` (`path`, `sha256`, `chunk_count`),
`items` (a list). Optional: `referent` (a mapping; its content is not checked here), `notes` (a string).
Any other top-level key, or a missing required one, is an error (`E_TOP_KEY`).

Numbers are integers wherever this document gives one (versions, sizes, line and chunk counts): `2.0` is not
`2`, and `true` is not `1` (issue 6786). A pattern matches the whole string; a trailing newline is not
allowed (issue 6782).

- `benchmark_version` is 2 (`E_BENCHMARK_VERSION`).
- `project` equals the `--project` argument (`E_PROJECT`); a `--project` outside the registry is a command-line error (`E_INPUT`, issue 6816).
- `schema_version` and `pinned_authority_commit` equal the registry's (`E_PIN_FIELD`).
- `bundle` and `chunk_manifest` equal the registry pins for that project and the bytes on disk (`E_PIN_FIELD`)
  (`lines` is the bundle's line count under the chunker's rule: split on `\n`, and one trailing empty
  string from a final newline is dropped; `chunk_count` is the number of chunks in the manifest). Line
  numbers everywhere are 1-based under the same rule.

Item keys. Required: `id`, `origin`, `split`, `disposition`, `operational_status`, `fact_summary`,
`rationale`, `referent_scope`, `required_qualifiers`, `allowed_structured_slots`,
`acceptable_prose_slots`, `evidence`, `historical_transition`, `historical_slot`.
Optional: `forbidden_slots`, `disallowed_slots`, `match_spec`, `trap_spec`, `schema_evidence`,
`resource_match_doi`, `notes` (a string). Any other key, or a missing required one, is an error (`E_ITEM_KEY`).

| Rule | Code |
|---|---|
| `id` is a non-empty string matching `^[A-Za-z0-9][A-Za-z0-9_.-]*$` | `E_ID_MISSING` |
| `id` is unique in the file | `E_ID_DUPLICATE` |
| `split` is `held_out` | `E_SPLIT` |
| `historical_transition` is null | `E_HISTORICAL_TRANSITION` |
| `historical_slot` is null | `E_HISTORICAL_SLOT` |
| `origin` is `source_first` or `negative_trap` | `E_ORIGIN` |
| `disposition` is one of the eight v1 dispositions | `E_DISPOSITION` |
| `origin: negative_trap` exactly when the disposition is `must_omit_inference` or `must_omit_wrong_scope_or_absence` | `E_ORIGIN_DISPOSITION` |
| `operational_status` is `current`, `planned`, `in_progress`, `historical` or `unstated` | `E_OP_STATUS` |
| `supported_conditional_on_status` has `planned`, `in_progress` or `historical` | `E_CONDITIONAL_STATUS` |
| `supported_nested_resource` has a `resource_match_doi` that normalizes to `10.<4-9 digits>/<suffix>` | `E_RESOURCE_DOI` |
| `fact_summary`, `rationale`, `referent_scope` are non-empty strings | `E_REQUIRED_TEXT` |
| `required_qualifiers` and the slot lists are lists of strings; `schema_evidence` is a list or mapping; `referent` is a mapping and `notes` a string where present | `E_FIELD_TYPE` |
| every path in a slot list follows the path grammar (section 3) | `E_PATH_*` |
| `disallowed_slots` shares no path with `allowed_structured_slots` or `acceptable_prose_slots` | `E_SLOT_OVERLAP` |
| `evidence` is empty only when `referent_scope` is `datasheet_metadata` and `schema_evidence` is non-empty (any item, a negative trap included, as in v1: issue 6804) | `E_EVIDENCE_EMPTY` |
| each evidence entry has exactly `source_id` (non-empty string), `chunk_id`, `lines`, `quote` | `E_EVIDENCE_KEY` |
| `chunk_id` is a chunk of the pinned manifest | `E_CHUNK_UNKNOWN` |
| `chunk_id` is not the preamble chunk (`source: <preamble>`) | `E_CHUNK_PREAMBLE` |
| `lines` is two integers `[a, b]` with `1 <= a <= b` | `E_LINES_INVALID` |
| `[a, b]` lies inside the chunk's own line range | `E_LINES_OUTSIDE_CHUNK` |
| `quote` is a non-empty string | `E_QUOTE_EMPTY` |
| after collapsing whitespace runs to one space and trimming, `quote` is a substring of bundle lines `a..b` joined by spaces and treated the same way | `E_QUOTE_NOT_VERBATIM` |
| a non-trap item has `match_spec.any_terms_all_groups`: a non-empty list of non-empty lists of non-empty strings; a trap item's `match_spec`, where given, is checked the same way (issue 6806) | `E_MATCH_SPEC` |
| a trap item has a non-empty `trap_spec` mapping with valid values and at least one effective rule (below); a non-trap item's `trap_spec`, where given, is checked the same way (issues 6805, 6806) | `E_TRAP_SPEC` |
| `trap_spec` keys are among the six v1 keys | `E_TRAP_SPEC_KEY` |

A `match_spec` or `trap_spec` whose value is null counts as not given. A trap item is one whose disposition
is `must_omit_inference` or `must_omit_wrong_scope_or_absence`; a non-trap item is one whose disposition is
any other of the eight. An item whose disposition is not one of the eight is neither: it needs neither
`match_spec` nor `trap_spec`, and either is checked where given (issue 6871).

Under a structural error some rules report nothing more, which changes the codes reported but never the exit
code (issue 6808): a missing `split` key is reported as `E_ITEM_KEY` and `E_SPLIT`, a missing
`historical_transition` or `historical_slot` key only as `E_ITEM_KEY`; and the checks of one evidence entry
stop at the first of `E_CHUNK_UNKNOWN`, `E_CHUNK_PREAMBLE`, `E_LINES_INVALID`, `E_LINES_OUTSIDE_CHUNK` and
`E_QUOTE_EMPTY` it fails (and at `E_EVIDENCE_KEY` for an entry that is not a mapping), so its quote is then not
compared.

`trap_spec` values: `forbid_slot_populated` and `forbid_nested_key_populated` are lists of paths;
`forbid_slot_values` maps a path to a non-empty list of scalars, where a scalar is a string, a number or a
boolean (null, a date, a timestamp and binary data are not, so a date is written quoted: issue 6830);
`forbid_terms_in_slot` and `forbid_terms_in_nested_key` map a path to a non-empty list of non-empty strings;
`forbid_route_only_distribution_format` is a boolean.

A `trap_spec` needs at least one effective rule: a non-empty value of the type its key takes (a list under a
list key, a mapping under a mapping key, whatever it contains), or `forbid_route_only_distribution_format: true`.
An empty list or mapping beside an effective rule is allowed. A `trap_spec` with no effective rule is one
`E_TRAP_SPEC` at `trap_spec`, besides any finding for its values, so a lone rule of the wrong type gives two
(issue 6805). A `trap_spec` that is not a non-empty mapping (`{}`, a list, a string) is one `E_TRAP_SPEC` and
nothing more (issue 6869).

## 3. Path grammar

```
path    := segment ("." segment)*
segment := name | name "[]"
name    := [a-z][a-z0-9_]*
```

A path is resolved from the class `Dataset` in the pinned merged schema, one segment at a time:

| Rule | Code |
|---|---|
| the text matches the grammar | `E_PATH_SYNTAX` |
| the name is an induced slot of the current class (own, `is_a` ancestors, mixins; attributes and top-level slots) | `E_PATH_UNKNOWN_SLOT` |
| a segment that is not last has a class range (not a type or an enum) | `E_PATH_THROUGH_SCALAR` |
| a segment that is not last carries `[]` exactly when its slot is multivalued; the last segment never does | `E_PATH_LIST_MARKER` |
| the field's path form (below) | `E_PATH_FORM` |

The next segment is resolved against the range class. A slot's range and multivalued flag come from the
nearest definition: the class's own `slot_usage` or `attributes`, then its mixins and `is_a` ancestors in
that order, then the top-level `slots` entry, then the schema's `default_range`.

Path forms per field (they keep the v1 pre-scorer's forms for `trap_spec`):

| Field | Form |
|---|---|
| `allowed_structured_slots`, `acceptable_prose_slots`, `forbidden_slots`, `disallowed_slots` | any path |
| `trap_spec.forbid_slot_populated`, keys of `trap_spec.forbid_terms_in_slot` | one segment, no `[]` |
| keys of `trap_spec.forbid_slot_values` | one or more segments, no `[]` |
| `trap_spec.forbid_nested_key_populated`, keys of `trap_spec.forbid_terms_in_nested_key` | exactly two segments, `name[].name` |

Example: `distribution_formats[].format` resolves `distribution_formats` on `Dataset` (multivalued,
range `DistributionFormat`), then `format` on `DistributionFormat`.

Note for the freeze PR: v1's pre-scorer reads bare slot names in the slot lists. A multi-segment path in a
slot list needs scorer support there.

## 4. Sweep file (one per project)

```yaml
sweep_version: 1
project: <PROJECT>
chunk_manifest: {path: <relative path>, sha256: <hex>}
chunks:
  - chunk_id: <id>
    items: [<item id>, ...]
    omissions:                       # optional, in either form of entry
      - {fact: <one line>, reason: <one line>}
  - chunk_id: <id>
    no_items: <one line>
notes: <string>                      # optional
```

| Rule | Code |
|---|---|
| top-level keys are exactly those above (`notes` optional, a string), `sweep_version` is 1, `chunks` is a list | `E_SWEEP_FORMAT` |
| `project` is a string equal to the items file's project; a non-string on either side differs (issue 6825) | `E_SWEEP_PROJECT` |
| `chunk_manifest` equals the registry pin | `E_SWEEP_PIN` |
| every non-preamble chunk has an entry | `E_SWEEP_CHUNK_MISSING` |
| no chunk has two entries | `E_SWEEP_CHUNK_DUPLICATE` |
| every entry names a chunk of the manifest | `E_SWEEP_CHUNK_UNKNOWN` |
| the preamble chunk has no entry | `E_SWEEP_PREAMBLE` |
| an entry has exactly one of `items` (a non-empty list of distinct strings) and `no_items`, plus optional `omissions` | `E_SWEEP_ENTRY` |
| `no_items` is a non-empty string without a line break (any character `str.splitlines` splits on, issue 6788) | `E_SWEEP_REASON` |
| each omission has exactly `fact` and `reason`, both non-empty strings without a line break (as above) | `E_OMISSION_FORMAT` |
| every listed item id exists in the items file | `E_SWEEP_ITEM_UNKNOWN` |
| every chunk an item's evidence cites lists that item | `E_LINK_NOT_LISTED` |
| every item a chunk lists cites that chunk in its evidence | `E_LINK_NOT_CITED` |

Codes are reported once per (item, chunk) pair for the two link rules. An evidence entry cites its chunk
once its `chunk_id` is a known, non-preamble chunk, whatever its `lines` and `quote`; a citation reported
as `E_CHUNK_UNKNOWN` or `E_CHUNK_PREAMBLE`, and an id reported as `E_SWEEP_ITEM_UNKNOWN`, take no part in
the link rules. An item's citations count under its id whether or not the id passes the id rule, as its
listings do (issue 6794). A chunk with no entry (`E_SWEEP_CHUNK_MISSING`) takes no part in the link rules, so
an item citing it gets no `E_LINK_NOT_LISTED`. An entry that breaks the entry rule through its `items`, or by
having both `items` and `no_items`, lists nothing, and so does a second entry for a chunk
(`E_SWEEP_CHUNK_DUPLICATE`); an extra key alone does not stop an entry's listing (issues 6808, 6893).

## 5. Split manifest (v2)

JSON, strictly: the bare tokens `NaN`, `Infinity` and `-Infinity` are a parse failure (`E_PARSE`, issue 6828).
The format is new; it carries no v1 predecessor metadata.

```json
{
  "split_manifest_version": 2,
  "benchmark_version": 2,
  "pinned_authority_commit": "<40 hex>",
  "projects": ["<PROJECT>", "..."],
  "authorities": {
    "schema": {"path": "...", "sha256": "...", "bytes": 0},
    "projects": {
      "<PROJECT>": {
        "bundle": {"path": "...", "sha256": "...", "bytes": 0},
        "chunk_manifest": {"path": "...", "sha256": "...", "bytes": 0}
      }
    }
  },
  "files": [
    {"project": "<PROJECT>", "split": "held_out", "role": "items", "file": "...", "sha256": "...", "bytes": 0, "item_count": 0},
    {"project": "<PROJECT>", "split": "held_out", "role": "sweep", "file": "...", "sha256": "...", "bytes": 0}
  ]
}
```

| Rule | Code |
|---|---|
| keys are exactly those shown (`item_count` only on `items` rows), types as shown | `E_MANIFEST_FORMAT` |
| `split_manifest_version` is 2, `benchmark_version` is 2 | `E_MANIFEST_VERSION` |
| no row carries `source_file`, `source_sha256`, `source_item_count` or `tool` | `E_MANIFEST_PREDECESSOR` |
| every row's `split` is `held_out` | `E_MANIFEST_SPLIT` |
| `projects` is a non-empty list of distinct registry projects, equal to the projects of the rows and of `authorities.projects` | `E_MANIFEST_PROJECTS` |
| each project has exactly one `items` row and one `sweep` row | `E_MANIFEST_FILES` |
| `pinned_authority_commit` and every authority path, sha256 and size equal the registry | `E_MANIFEST_AUTHORITY` |
| `file` follows section 1's path rule: relative, `/` only, no `.`, `..` or empty part, no backslash, no directory component a symlink | `E_MANIFEST_PATH` |
| the file is a regular file, not a symlink, of the stated size and sha256 | `E_MANIFEST_HASH` |
| `item_count` equals the number of items in the file | `E_MANIFEST_COUNT` |

A row carrying a predecessor key is reported under both `E_MANIFEST_PREDECESSOR` and `E_MANIFEST_FORMAT`.
Elements of `files` that are not mappings give one `E_MANIFEST_FORMAT` at `files` however many there are;
they take no part in the per-project row checks, which count the mapping rows only (issue 6790).
After these checks pass, each project's items and sweep files are verified as in sections 2 to 4, from the
exact bytes whose size and sha256 matched the row (issue 6785). If any check above fails, or the manifest
has a duplicate key, no project is verified (issue 6796). `item_count` needs the parsed items file, so
`E_MANIFEST_COUNT` is checked after that project is verified. It stops nothing: later projects are still
verified. A project whose verification stops on an exit-2 finding (`E_PARSE`, say) stops the run, and its
count is not checked (issue 6827).

## 6. Authorities, files and the command line

| Rule | Code |
|---|---|
| an authority exists, is a regular file and not a symlink | `E_AUTH_MISSING` |
| its size and sha256 equal the pin | `E_AUTH_PIN` |
| the chunk manifest loads (any failure to load it, not only a YAML error: issue 6882) and agrees with its bundle (`bundle` is the bundle's file name; `bundle_sha256`, `bundle_md5`, `bundle_bytes`, `bundle_lines`), `chunk_count` equals its chunks, chunk ids are unique, at most one chunk is the preamble, every chunk's lines lie inside the bundle | `E_AUTH_INCONSISTENT` |
| the schema loads, defines `Dataset` and every range the walker meets, and every value the walker reads has its type, checked when the schema loads. A name is a non-empty string and a flag is true or false. A null section or property counts as not given, and a null class, slot, attribute or `slot_usage` definition counts as an empty one (so a null class or attribute still declares its name). `classes`, `slots`, `enums` and `types` are mappings whose keys are names; `default_range` is a name; every class and slot definition is a mapping; a class's or slot's `is_a` is a name and its `mixins` (and a class's `slots`) a list of names; a class's `attributes` and `slot_usage` are mappings whose keys are names and whose definitions are mappings; and in every slot, attribute or `slot_usage` definition, `range` is a name and `multivalued` a flag (issues 6882, 6887, 6889, 6891, 6897, 6899). This is narrower than what LinkML loads (issue 6898): an empty list for a section (`slots: []`) or for a class's `attributes`, a bare name for `mixins` (`mixins: Foo`), an attribute written as a bare scalar (`sorting: oops`), an empty string as `is_a` or `range`, and `multivalued` written as `"false"`, `"true"` or `1` are refused (issue 6903). A range that is a name but is not defined is reported where a path walks through it (the schema's own `version` field is not compared with the registry: issue 6866) | `E_AUTH_INCONSISTENT` |
| an input file named on the command line follows section 1's path rule, exists, and is a regular file, not a symlink | `E_INPUT` |
| an input file is UTF-8 (section 1) and parses (YAML or JSON) to a mapping | `E_PARSE` |
| duplicate mapping keys: a key a mapping states twice, judged on the mapping's own keys before YAML merges (a key given beside a merge overrides it; a repeated `<<` is a duplicate), and two keys that load as one value (`true` and `1`) | `E_DUPLICATE_KEY` |
| the diagnostics destination is inside the workspace, is not a symlink, is not an input, an authority or a file a split-manifest row names (spellings compared after collapsing `.`, `..` and repeated slashes, an absolute spelling taken relative to the workspace both as resolved and as `--workspace` spells it, issue 6880; the manifest's row names are read first, best effort, so a run that stops early still knows them; every string value of a `file` member anywhere in the manifest counts, an earlier occurrence of a repeated member included, issue 6876; a manifest that does not parse, one with `NaN` included, yields no names, issue 6870), and, if it exists, is readable and is empty or a diagnostics file: newline-terminated lines, each exactly three TAB-separated fields, the first a known code, every character printable (issues 6784, 6821); it is checked before the run and again before the write. A spelling that follows section 1's path rule after collapsing (relative, `/` only, no backslash) and passes through no symlink is also compared with the destination by file identity, as written and collapsed, so a row refused for its spelling still matches the destination's file where the volume names one file in another case or Unicode form (issue 6834). Limits: a spelling that does not follow that rule but reaches the destination's file is not matched (issue 6888): an absolute path whose workspace part differs in case or Unicode form from the workspace path, a path through a symlink to the workspace, or a name containing a backslash that is another hard link to the destination; and a row spelled through an in-workspace symlinked directory (refused as a row, `E_MANIFEST_PATH`) is not matched to the file it reaches, so an empty or diagnostics-shaped file there can be replaced; this limit is kept (issue 6807) | `E_OUTPUT` |

```
verify_benchmark_v2_20261211.py [--workspace DIR] --project P --items REL --sweep REL --diagnostics REL
verify_benchmark_v2_20261211.py [--workspace DIR] --split-manifest REL --diagnostics REL
```

Any other combination is a usage error (exit 2). An option given with an empty value is given: adding
`--split-manifest ""` to an items run mixes the two forms, and an empty `--project`, `--items` or `--sweep` is
refused as an input (`E_INPUT`; issue 6881).

- **Diagnostics** go to the `--diagnostics` file inside the workspace, one finding per line:
  `CODE<TAB>locator<TAB>message`. They may quote item text. In each field a backslash and every
  non-printable character (tab and line breaks included) is written as its Python escape, so every line
  has three fields (issue 6792). The file is written through a new temporary file beside it, created
  exclusively, never through a symlink, under a name that is never the destination's, and set to mode
  0600 whatever the umask (issues 6783, 6814, 6818, 6823). An existing file that is not
  empty and not a diagnostics file is never replaced, so no key, manifest or authority can be overwritten
  whatever its spelling or wherever the run stopped (issues 6784, 6815).
- **Summary**: standard output carries one JSON line and nothing else: the verifier version, the exit
  code, and counts (per project: items, by disposition, quotes checked (every quote compared with the bundle,
  matched or not; an entry refused before the comparison is not counted: issue 6878), chunks, chunks with items,
  chunks with `no_items`, omissions; findings in total and by code). It never carries an item id, a
  quote, a fact, a reason or a file path. There is no help option: `-h` is a usage error (issue 6791).
  If the verifier itself fails, the line carries `internal_error` (the exception's type name only), exit 2,
  no per-project counts, and no diagnostics file is written: both possible summaries are built before the
  write, so nothing after it can fail but printing (issues 6798, 6817). An error while loading an input
  file is `E_PARSE`, never an internal error (issue 6822). A key or value too long to write as text (an
  integer of more than 4,300 digits, which loads only when written in a non-decimal form such as `0x…`) is
  shortened in the locator and message and still reported under its rule's code (issue 6832). Written in
  decimal, such an integer does not load, in YAML or JSON, so its file is `E_PARSE` (issue 6869), whatever
  integer-string limit the Python interpreter was started with: the verifier sets that limit to 4,300 digits
  (a sign and YAML's `_` separators not counted) for the run and restores it after (issue 6874).
- **Exit codes:** 0 no findings; 1 findings in the items, sweep or manifest (codes `E_` other than those
  below); 2 the run could not verify (`E_AUTH_*`, `E_INPUT`, `E_PARSE`, `E_OUTPUT`, a usage error, an
  internal error).
  `E_DUPLICATE_KEY` gives exit 1 when the file still parses.

## 7. Carried over from v1, and new

- **Carried over:** the eight dispositions, the five operational statuses, the conditional-status rule,
  the nested-resource DOI rule (v1's normalization, step for step: issue 6789), the evidence entry shape, the verbatim-quote rule with whitespace
  normalization, the line-span rule, `match_spec.any_terms_all_groups`, the six `trap_spec` keys, the
  disallowed-slot overlap rule and the `datasheet_metadata` empty-evidence exception.
- **New in v2:** `held_out` only; `historical_transition` and `historical_slot` null; two origins and their
  pairing with trap dispositions; closed key sets; line numbering by the chunker's rule rather than
  `str.splitlines` (they differ only on `\r` and Unicode line separators); duplicate-key detection; paths validated by owning
  class; preamble evidence refused; the sweep and its two-way links; the v2 split manifest; workspace-only
  reads with authorities pinned by hash and size; the split between diagnostics and a counts-only summary.
- **Not here (freeze PR):** the scoring entry point, the neutral view, the rubric, the roster, the frozen
  referent identities and the populated split manifest.

## 8. Test fixtures (format only)

The cases and their expected answers are chosen by a fresh session that is blind to target outputs and is
neither the key builder nor the key reviewer (spec section 5). Everything in them is invented: project
names, bundle text, chunk manifests, items, sweeps and manifests. A case may use a small invented schema in
the merged-schema shape, or the repository's merged schema (`path: "@repo"`, copied in by the harness).

```
tests/fixtures/benchmark_v2/
  README.md                   what each case exercises, written by the first fixture session
  README_session2.md          the same for the cases the second fixture session added
  cases/<case-id>/case.yaml   the case
  cases/<case-id>/...         the case's workspace files
```

```yaml
case_version: 1
description: <one line>
mode: items                    # or: manifest
project: <PROJECT>             # items mode
items: <relative path>         # items mode
sweep: <relative path>         # items mode
split_manifest: <relative path>   # manifest mode
registry:
  pinned_authority_commit: <40 hex>
  schema_version: <string>
  schema: {path: <relative path or "@repo">, sha256: auto, bytes: auto}
  projects:
    <PROJECT>:
      bundle: {path: <relative path>, sha256: auto, bytes: auto}
      chunk_manifest: {path: <relative path>, sha256: auto, bytes: auto}
expected_exit: 0               # 0, 1 or 2
expected_codes: {}             # exact multiset of codes, for example {E_QUOTE_NOT_VERBATIM: 1}
```

`auto` means the harness pins the file as it is in the case; an explicit value pins something else (to
test `E_AUTH_PIN`). The harness copies each case into a temporary directory, runs the verifier's `main`
with that registry and `--diagnostics diagnostics.tsv`, and compares the exit code and the multiset of
codes exactly. If a case and the verifier disagree, the verifier is fixed or a finding is filed; an expected
answer is never edited to fit the code.
