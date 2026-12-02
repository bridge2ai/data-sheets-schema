---
name: d4d-generation-specificity-audit
description: Audit the D4D generation process (native agentic, interactive Claude Code sessions, API, GitHub assistant, shared schema, deterministic arms, run controllers, legacy scripts) for text or code hardcoded to a Bridge2AI Grand Challenge project (a violation), to the Bridge2AI program or to biomedical/clinical data (tracked), and report what "api" means in the code (monolithic or multi-phase, and whether any step of an API run is agentic). Use before or after changing anything in the generation path (prompts, playbooks, agents, CLAUDE.md, api_runner, schema, profiles, manifest handling, run controllers), before registering a new arm or condition, and when onboarding a non-Bridge2AI dataset. Offline, deterministic, no model calls.
metadata:
  category: audit
  requires_database: false
  requires_internet: false
  version: 1.10.4
---

# D4D generation-specificity audit (#4007)

The owner's rule: no project-specific code or text anywhere in the D4D
generation process, in any approach. Bridge2AI-program and biomedical/clinical
specificity may be acceptable, but each instance is tracked with a reason.
Separately, "api" must keep meaning the monolithic approach: one model call
whose input is the prompt, the full LinkML schema and the input documents
concatenated with separators. A combined native-agentic and API approach is
possible, and must be tracked as such.

This skill runs a scanner and reads its report. It does not fix findings,
edit pinned files, or launch any run.

Version 1.10.4 adds one finite native-v3 producer family for the optional
term-conformance axis (#6512, #6517). All five complete executable contracts
must match together: production preparation, synthetic preparation, their
internal helper, preparer verification, and term-policy file pinning. Historical
families and the existing import, caller, rebinding, and source-pin checks remain.
This proves argument and pin transport. It does not establish term validity,
expose version 1 through the unchanged native CLI, or approve a launch. The
D128 evidence and its independently reviewed successor remain separate gates.

Version 1.10.1 adds the U3-F2 source contracts and limits command discovery
to literal named mappings and nested list/tuple command tables in existing
model-facing generation modules. Direct argv aliases and starred literal
prefixes are followed through unique local assignments. A package run
with `-m` contributes its `__main__.py`, initializer and local import
closure. The CLI entry point is included, but its initializer stays opaque:
CLI groups are still followed only where selected. Upstream-input stops
and existing approach roles remain in force. The shared-native command
table receives only native-agentic attribution after deriving its separate
native route and API refusal. A helper's runtime argv does not recursively
become another model command. The entry point's stdout is conservatively
model-facing; imports retain ordinary module roles. A package command with
no `__main__.py` refuses derivation. The `model_commands` facts record
command evidence, imports and approaches. Discovery is not proof of an
observed command or a successful run.

The separate native-v2 render proof binds `prepare`, `_job_id`, `_file_pin`,
`_pin_map` and `_envelope` to exact AST contracts. Explicit whole-source
pins bind the loaded preparer's `envelope` and `require_envelope`, the v2
loader and its identity producers, and their source manifest. Changing
these sources requires instrument review; unknown changes refuse rather
than receiving a summary by filename. Native parser-event reuse requires
its complete source pin during ordinary surface scanning as well as at
the text-flow transport boundary. The stage roster proof permits
`self.options` only at its initializer and six fixed typed-audit keyword
expansions, refusing item/method mutations and alias escapes. These are
source proofs, not permission, receipt validity or completed-execution
evidence. The separately reviewed generic plain-alias model-text gap (B2)
remains outside this revision.

Version 1.10.2 composes those contracts with U5's closed imported-authority
uses, function-escape refusals and preparation identity checks. The integrated
producer keeps the current-module runtime reader and requires explicit
registered input paths. It accepts that complete producer with or without the
exact D114 runtime-basis toolchain selection immediately after runtime binding;
it does not admit the older saved-module reader or remove arbitrary branches.
The stage proof also refuses reflective receiver exposure through `getattr`
and `vars`, which otherwise bypassed the literal `self.options` checks. All
earlier package-command, parser, response-roster and loaded-source proofs remain
in force. This integration still does not establish runtime admission.

## Run it

```bash
python .claude/skills/d4d-generation-specificity-audit/scan.py \
    --report notes/generation_specificity_audit_$(date +%F).md \
    --json   notes/generation_specificity_audit_$(date +%F).json
```

- Needs only the standard library and PyYAML. Use the project's interpreter
  (`poetry run python`): the code is parsed with that interpreter's `ast`,
  and code it parses can need a newer Python (an f-string expression with a
  backslash parses only from 3.12). A Python file that does not parse stops
  the scan with exit 2 and is named with the interpreter; it is never read
  as a file with nothing that gates. The report names the interpreter.
  Both the full scan and `--self-test-only` first require the AST classes
  `Match`, `MatchAs`, `MatchStar`, `MatchMapping` and `match_case`. If one is
  unavailable, the scanner names the actual interpreter and missing
  capability, exits 2 without a traceback or report, and does not classify
  surfaces (#4996). `--help` remains available. These capabilities alone do
  not establish that the interpreter can parse every file in the checkout;
  the named-file refusal above still applies (#4092).
  The scanner never imports or executes the generation code: the runner's
  tables are read with `ast`.
- Without `--report`, the report and JSON go to a fresh temp directory and the
  paths are printed.
- `--self-test-only` runs only the seeded self-test.
- In a worktree, run it from the worktree (or pass `--root`); the default
  root is the checkout that holds the skill. To audit another commit, point
  `--root` at a checkout of it (a `git clone --shared` checked out at that
  commit records the commit in the report).

Exit status: `0` no violation; `1` at least one gc_project violation; `2` the
scan did not happen. A `2` comes from PyYAML not being importable, a failed
self-test, a missing scanner AST capability, a malformed configuration (a missing token list, a malformed regex
in `tokens.yaml` or `exceptions.yaml`, a malformed exception), a discovered
surface that cannot be read, a Python file under `src/`, `notes/` or
`scripts/`, or any Python surface, that does not parse, a derivation that
found nothing in the code ("not derived: ..."), or any unexpected error (the
traceback is printed). Do not read a `2` as a clean result, and a crash is
never a `1`.

The guard tests are `tests/test_generation_specificity_skill.py` and the
existing neutrality tests the scanner builds on:
`tests/test_neutral_generation_schema.py`, `tests/test_profiles.py`,
`tests/test_external_dataset_onboarding.py`. Run those too after changing a
generation surface. The skill's tests check that:

- the scanner sees: the self-test, and a token planted in a copy of a real
  surface under the role `discover()` gives it, including CLAUDE.md, the
  descriptions a session lists, a YAML comment a playbook's Read returns,
  and the controller text that reaches a model by data flow, a sentence in
  a constant that a model-text constant is built from included, and one a
  method call on such a constant puts in it from a top-level assignment
  (`D = PARTS.setdefault('d', POLICY)`, an assigned `append`);
- project-keyed tables, defaults, keys and arguments gate in run-shaping
  code (an `or` default, a value wrapped in `Path(...)`, an f-string or a
  `+` join, `click.Choice([...])`, a positional argument, `argv.append`, a
  regex or glob test, a `yield`), also in a workflow, a config, a JSON file
  and a shell script (an `if:`, `contains(fromJSON(...))`, a `case`, `[
  "$P" = X ]`, `--project X`, `${{ x || 'X' }}`, a per-project key, a
  settings `env` value, a hook `command` with or without JSON escapes); an
  exposed file gates only on the lines a session loads from it; a
  `__main__` block gates only where its module runs as a script, and a
  controller module runs as one only where something runs it, its own
  `__main__` block calling a launch or a command-line interface
  nothing else calls included;
- discovery finds every model client, controller and launcher (over `src/`,
  `notes/` and `scripts/`), every file a playbook, agent, loaded assistant
  instruction or controller names, the imports of every script they run,
  every CLI group they run, the deterministic arms and the upstream input
  from the code; an assistant instruction file nothing loads is not a
  surface;
- whether a registered native run loads what an interactive session loads
  is read from each launch's argv, and a launch is shown to pass a flag
  only where the flag is a literal element of the argv list it hands over
  as built: `--safe-mode` switches all of it off, `--bare` only the memory
  and the hooks; a flag a starred element would bring (a constant, a record
  field), a list built any other way (a concatenation such as `[...] + []`,
  a value wrapped in a call, a comprehension) and a name, attribute or item
  holding the list that is used any other way than to hand it on, that is a
  parameter, or whose binding a use may not see (an `if`, loop, `try`,
  `with` or `match` body the use does not share, a use before it) are not
  shown to switch anything off; a `--system-prompt-file` launch is a
  launch; the project settings and the hook scripts they run are found;
- the reason a PreToolUse hook gives a native run's model for a denial, and
  the classifier reasons that feed it, are model text, whether the
  controller sets the field as a dict entry, by item assignment, `+=`,
  `.setdefault()` or `.update()`, or from a local;
- which top-level `data_sheets_schema` modules write model-facing text is
  derived by data flow from the runner's requests, the model-input writes
  and the controllers' sinks (`rereceipt`, whose instruction the renderer-24
  turn sends, among them), and the hand-kept `MODEL_FACING_MODULES` is
  checked against it in both directions; a sentence in a new module whose
  constant `build_phase` sends, or in one the healthsheet bundle is built
  from, gates, and stops gating when the derivation is off; a file's path,
  a lookup index, an identifier and a report for a person are not model-facing
  text; the request type is read directly or through a local, or not
  derived (#4085);
- the "api" section agrees with the runtime: the CLI default condition, the
  condition the GitHub assistant runs (a non-literal `--condition` is "not
  derived"), the default renderers, the audit floor, the renderers
  `api_runner.execute` refuses, which conditions make each follow-up turn,
  and what a `tuned` instruction carries; a monolithic runner is reported
  monolithic; a renderer is read in any spelling; each derivation fails
  loudly when the code changes shape;
- optional helper turns retain their actual imported model-call phase and source
  location, validated RunSpec option/default/API-renderer restriction, and positive
  caller guard. They appear separately from default-condition follow-ups. Unknown
  or compound selectors, unbound/shadowed imports, missing or mismatched phases,
  else-branch or unguarded calls, and unsupported helper indirection fail closed;
- a violation is exit 1, a clean scan 0, and a scan that did not happen 2,
  including a Python file that does not parse.

None of them walks the record corpus, so none is marked `corpus`.

## What it scans

Surfaces are derived from the code: imports, calls, the files a text names,
and the names a file uses. What is left by hand, and why:

- `MODEL_FACING_MODULES` in `scan.py`, a cross-check (#4085). Which
  top-level `data_sheets_schema` modules write text a model reads is
  derived by data flow (Roles, below): a module is model-facing where the
  flow carries one of its own sentences into a request, a model input or a
  controller's model text. The report lists every module the derivation
  finds that the list lacks, and every one the list names that the
  derivation does not reach. A module either names is model-facing, so a
  module whose text reaches a model through a channel the flow does not
  read (Limits) still gates while the list names it. A test fails when a
  name on the list is in none of the api, native or deterministic closures,
  and when this checkout's derivation and the list disagree.
- What the derivation rests on: `REQUEST_TEXT_FIELDS`, the fields of the
  runner's request that are sent (`system`, `messages`, and the
  `cached_blocks` at their head); `INPUT_TREE` (`data/preprocessed/`), the
  tree a run reads its bundle, chunk mapping and manifest from;
  `TEXT_CARRYING_CALLS`, the copies, conversions and serializations whose
  result carries their arguments' text (`list`, `str`, `json.dumps`,
  `yaml.safe_dump`); `FILE_READ_METHODS`, whose result is a file's content
  rather than the path they are called on.
- The `shared_schema` files `profiles.py`, `registry.py`, the vocabulary pin
  and the study manifest, each with the reason it reaches a model.
- Package-local text assets read by already model-facing package modules
  (#5494): stable module bindings anchored at an authenticated
  `pathlib.Path(__file__)`, with `parent`, literal `parents[N]`, `with_name`,
  `joinpath` or `/` path components, used by a `read_text`/`read_bytes`
  receiver. Every Markdown, text, JSON or YAML member of that local bundle
  is scanned raw, including hidden and untracked members and validation-only
  schemas. Static read receivers and direct literal calls to a local loader
  (positional or keyword-only arguments) also declare required
  members: a missing member refuses the scan. Binding ambiguity, an
  unresolved anchored location, filesystem aliases and nonregular members
  refuse rather than silently reducing coverage. Renamed loaders and bundle
  variables need no filename list. The report retains owner, binding and
  read-site evidence under `model_facing_assets`, and each asset inherits
  the owner's model-facing approaches.

  At the #5494 base this adds three files under
  `src/data_sheets_schema/omission_inventory_v1/`: `policy.md`,
  `response.schema.json` and `context.schema.json`. The first two enter the
  request payload; the third validates input and is conservatively covered
  as part of the same bundle. This is loader-derived coverage, not a proof
  that each asset reaches a request. It does not change the own-sentence
  criterion or the seven listed-but-not-derived modules.
- The pre-runner helpers in `src/download` that write prompts without calling
  a model (`process_*.py`, `*d4d*`, `prompt_loader`): a name glob.
- What Claude Code itself loads into a session: `CLAUDE.md`,
  `CLAUDE.local.md`, `.claude/CLAUDE.md`, `.claude/settings*.json` and the
  hooks they run, and the name and description of every command
  (`.claude/commands/**/*.md`), agent (`.claude/agents/**/*.md`) and skill
  (`.claude/skills/*/SKILL.md`): the frontmatter `name` and `description`,
  else a command's first line. The runtime's rule, not the repository's.
- The entry points: `.claude/commands/d4d-*.md` are the playbooks,
  `cli/download.py` is the `d4d download` group, `d4d-agent.yml` is the
  `@d4dassistant` workflow, and `.github/workflows/d4d_assistant_*.md` are
  the assistant instruction files (a glob that finds them; each is a surface
  only where the workflow, a playbook or a loaded instruction loads it).
  `d4d-full-core.md`'s CLI groups seed the closure that the arms and
  launchers are excluded from; every playbook's, agent's and instruction's
  groups are followed.

| approach | gates | discovered from |
|---|---|---|
| `native_agentic` | yes | `.claude/commands/d4d-*.md`; every playbook or agent that a playbook, a live condition prompt, a run controller or a loaded assistant instruction names, by path, bare name (`d4d-validator`) or slash command (`/d4d-full-core`), followed through the playbooks and agents they name (model-facing); every other file `agentic_runtime.toolchain()` hands a native run (it lists `*.md` in `.claude/commands` and `.claude/agents`, read with ast) is `exposed`; every other file those texts name by path or run (`python x.py`, `python -m mod`), with the namer's status (a named YAML is read raw, so its comments count); what each script they run imports (`src/html/human_readable_renderer.py` reaches `data_sheets_schema.rendering.human_readable_renderer`); the import closure of `agentic_runtime`, of every CLI group they run (`d4d utils status` from `/d4d-agent`; a group only an exposed agent runs is exposed), and of the package modules the run controllers import |
| `interactive_session` | yes | what Claude Code loads into a person's session in a checkout, where the `/d4d-*` playbooks run interactively: the project memory (`CLAUDE.md`, model-facing), the project settings (run-shaping; read as code, so a project value in their `env` block gates) and the hook scripts they run (and what those import), and the name and description of every command, agent and skill, model-facing on those lines while the body is exposed. The report states, from each registered native launch's argv, whether every one is shown to pass `--safe-mode`; where one is not, the surfaces it is not shown to switch off are also `run_controllers` surfaces (`--bare` switches off the memory and the hooks, not the command, agent and skill descriptions). Today none of the four is: each takes its flags from a starred module constant or record field, which the sound rule does not follow (#4156), so every session surface counts in `run_controllers` too |
| `api` | yes | the import closure of `cli/api.py` and `api_runner.py`; every condition in `api_runner.CONDITION_PROMPTS` (the newest `generic_vN`, the CLI default and the condition the GitHub assistant runs are **live**, the rest **historical**); the `tuned` components `resolve_prompt` inserts (`d4d_tuned_arm_prompt.md` is only hashed and named in a header, so it is run-shaping); evidence protocols (newest live); every file pinned in `canonical_hashes.yaml` |
| `github_assistant` | yes | the `@d4dassistant` workflow `d4d-agent.yml`, every file it names or runs (an instruction it hands a model is model-facing, the rest run-shaping: the deterministic config, `.github/ai-controllers.json`, the schema it validates against), the condition its `d4d api run` runs, and an assistant instruction file only where the workflow loads it (today none: the workflow runs `d4d api run` and loads no instruction file). The runner it starts is the `api` approach |
| `shared_schema` | yes | the import closure of `data_sheets_schema.yaml` and `data_sheets_schema_core.yaml`, the schemas `agentic_runtime.toolchain()` hands a native run, and the hand-kept files above |
| `deterministic` | yes | the arm commands: every CLI group outside the generation closures that names the bundle of an arm in `cli/api.py` `ARMS` other than the default one (today `cli/healthsheet.py` and `cli/rocrate.py`), and their import closure, followed through `data_sheets_schema`, `src.*` and the directories the code puts on `sys.path` (`setup_repo_imports` adds `.claude/agents/scripts`) |
| `run_controllers` | yes | under `notes/`: every module (not a probe, not on an evaluation path) that uses a generation builder as code (`RunSpec`, `build_phase`, `phase_instruction`, `prompt_body`, `resolve_prompt`, `playbook_text`, `digest_text`, `assembly_digest`); under `scripts/` or `src/`, outside the generation closures: a module that uses one and launches a run (calls the runner's `execute`, or hands a native runtime `--system-prompt`); every `notes/` or `scripts/` module they import or pin by file name; every module that runs one, to a fixed point; the Markdown a controller names beside itself (`system.md`, model-facing); every file a controller names in its literals; and every interactive_session surface a registered native launch is not shown to switch off. A controller module runs as a script (its `__main__` block counts) only where something runs it: an argv (`[python, '-m', 'audit_controls.contract']`, a worker relaunching itself through `__file__`), a document beside it or a module docstring (`python -m audit_controls.native`), no module importing it (an entry point), or its own `__main__` block calling a module function that launches a run (an argv with a system prompt or a system-prompt file, the runner's `execute`: `run_native_canary.py`, `run_api_canary.py`) or a command-line interface (argparse, click) that nothing else calls (`prepare_registration.py`) |
| `legacy_monolithic` | yes | every module under `src/` or `scripts/`, outside the generation closures, that calls a model client and names D4D or a datasheet (not an evaluator); the pre-runner helpers in `src/download` (the name glob); `d4d_concatenated_*.txt`; every prompt set beside the conditions (`src/download/prompts/*/` other than the tuned components) |
| `shared_input` | no | the `src.download` modules the `d4d download` group imports (download, preprocess, concatenate) and the `src/download` modules they import: upstream of every approach, and where a closure stops. What a step writes is model input, so the text the data flow carries into it (the concatenation's headers, preprocessing's source-metadata block) is model text here (#4085) |
| `other_model_client` | no | a model client outside generation and outside every generation closure: under `notes/`, one outside the controller set (diagnostic probes, transports); the `notes/` evaluation modules a controller imports or that import one, and their imports; under `src/` or `scripts/`, an evaluator or a client that names no D4D record. An evaluator a generation closure reaches is that approach's surface and gates there: `evaluation/evaluate_d4d_llm.py`, which the controller `prepare_registration.py` imports from the package, is in the native closure |

A module is a model client when it imports `anthropic`, `openai`,
`pydantic_ai` or `aurelian`, or calls `*.messages.create|stream`,
`*.chat.completions.create`, `*.responses.create`,
`openai.ChatCompletion.create` or an agent's `run`/`run_sync`. Imports and
calls are read from the code, so a comment that mentions one does not count.
Registered byte copies under `registrations/` are frozen evidence and are not
read. The report's "How the surfaces were found" section lists the toolchain,
every controller with the reason it was found and how it runs as a script,
every model client with its classification, the assistant instruction files
and what loads each, every named file and who names it, what the scripts they
run import, the CLI groups they run, the interactive-session evidence with
each registered launch's flags, the deterministic arm commands and the
upstream input.

### Roles

A file has a role in each approach that reaches it: `model_facing` (its text
reaches a model), `run_shaping` (decides what runs) or `exposed` (available
to a native or interactive session, named by nothing live). Each approach
judges a hit by its own role:

- text (a string literal, prose, an example, an instruction, a value) counts
  where the role is model-facing, and on the lines an approach loads whatever
  the role: the name and description a session lists of an exposed command,
  agent or skill;
- a YAML comment counts where the model reads the file raw: a playbook,
  agent, loaded instruction or controller text names it for the model to
  Read (the Read tool returns comments), and the schemas the toolchain hands
  a native run. A schema module only the digest renders drops its comments;
- in run-shaping code, a string literal counts as text when it is model
  text: the body of a run-controller function named for it (`render_*`,
  `*instruction`, `*_system`, `*prompt*`), or code found by data flow. From
  every argv element after `--system-prompt` or `--append-system-prompt` (or
  the value its `=` spelling carries) in a controller, from every value a
  controller gives a hook field Claude Code shows the model
  (`permissionDecisionReason`, the reason a PreToolUse hook gives for a
  denial, and `additionalContext`) under a literal key, as a dict entry, a
  keyword argument (`dict(...)`, `.update(...)`), an item assignment (plain,
  annotated or `+=`) or `.setdefault()`, from a function of another module
  a controller calls whose name says it renders model text
  (`audit_batch_context.render_worker_context`, whose result the batch
  controller writes for its native child), from what every request the
  runner builds carries (each construction, in any module, of the class
  `build_phase` returns, directly or through a local; not found is "not
  derived", exit 2; with the values each construction is given for `system`,
  `cached_blocks` and `messages`: `build_phase`'s cached blocks and parts,
  the re-address, re-receipt and repair requests, the receipt-completion,
  removal-repair and typed-audit requests), from what a package function
  writes to a model input (an arm's bundle in `cli/api.py` ARMS, or a
  templated file a playbook has the model read from `data/preprocessed/`,
  `{PROJECT}_chunks.yaml`; recognised by the text the write's target path
  ends with, through locals, constants and the results of the functions
  that build it: `chunking.write_manifest_for` writes to `manifest_for(...)`)
  and from what the upstream input steps write (the documents a bundle is
  concatenated from, and the concatenation), and from those functions'
  results (returned or yielded), the flow follows a function's locals
  (every assignment, a `for` loop's iterable, the arguments of a method call
  on a local and a value assigned to an item or attribute of one:
  `parts.append(x)`), marks a literal that becomes part of the text, a
  function whose result does (and follows its results in turn, across
  imports) and a module constant the text is built from (`SYSTEM`, which
  `render_system` returns; `source_review.INVENTORY_HEADER`, read through
  its module). A call's arguments are text where its result carries them:
  the positional arguments of a string method that joins or rewrites them
  and of a copy, conversion or serialization the scan cannot resolve
  (`list(cached)`, `json.dumps(inventory)`), and the arguments for the
  parameters a function's result is built from (`dump_manifest(manifest)`);
  a subscript index that selects a value, and the path a file read is called
  on, are not text (#4085, #4990). A constant so marked is followed in turn:
  every write of it at the top of its module is model text, and so is what
  that write puts in it, recursively and each constant once. A write is a
  top-level assignment to it (plain, annotated
  or augmented, or to an item or attribute of it), with its value, and any
  method call whose receiver holds it, wherever a top-level statement makes
  one on import (alone, in an assignment's value such as `D =
  PARTS.setdefault('d', POLICY)`, in another call's argument, in a
  condition or a block's body), with the call's arguments: any method can
  change the object it is called on. What a write puts in it is followed:
  the constants it names, of its module or imported by name (`POLICY` in
  `SYSTEM = POLICY + '...'`), the functions whose results become part of
  it, its literals. A hook field built from its function's parameters,
  directly or through its locals (`hook_output(classification, basis)`),
  is fed through threads and queues no data flow follows, so the
  classifiers that feed it are found by their decision: every controller
  function that returns a tuple whose decision element is a literal the hook
  function compares its decision parameter with (`'prescribed'`), widened by
  the other decisions such functions return (`'not_prescribed'`); the
  element in the reason's position is model text. Today that finds, among
  others, the `SYSTEM` constants of the audit and finalization preparers,
  `command_guidance` and `lookup_guidance`, the deny-reason text in
  `hook_output` and the reasons of the command, file and audit-validator
  classifiers;
- a top-level `data_sheets_schema` module is model-facing as a whole, in
  every approach whose closure reaches it, where that data flow carries
  one of its own sentences (a literal with whitespace and a letter or a
  digit) into model text, or where `MODEL_FACING_MODULES` names it (#4085).
  A module that only passes on what it is given, or whose literals in the
  text are keys, identifiers or separators, is not derived: a bare token
  gates as code in any role. Elsewhere (a controller, an upstream input
  step) the text the flow finds counts span by span, as above;
- a code branch or table counts unless the role is exposed, in Python and in
  a YAML, config, JSON or shell file that no approach hands to a model
  (below);
- nothing in a `__main__` block counts for an approach that only imports the
  module (it never runs that block). A run-controller module runs as a script
  only where an argv, a document, nothing importing it, or its own
  `__main__` block (calling a function that launches a run, or a
  command-line interface nothing else calls) says so; an import by another
  controller is not a run.

A hit is a violation when it is gc_project, has no exception, and some gating
approach counts it (`gates_in` in the JSON).

Tokens come from ONE source. The scanner parses `STUDY_IDENTITY`,
`STUDY_DESIGN` and `PROSE_ONLY` out of `tests/test_neutral_generation_schema.py`
and adds the extensions in `tokens.yaml`. Add a new token to `tokens.yaml` (or,
for schema text, to the neutrality test) rather than to `scan.py`.

Every hit is classified by context:

- `.py`: `string_literal` (a model-facing candidate), `code_branch` (a
  comparison, a `match` case, or a test call on the value: `startswith`,
  `endswith`, `re.match`, `re.fullmatch`, `re.search`, `fnmatch`),
  `code_table`, `docstring`, `comment`. A `code_table` is a bare-token
  string (no whitespace) in a table, default, key or argument position: a
  dict key or value; a value assigned anywhere (a module constant, a
  function local, an attribute); a loop or comprehension iterable; a keyword
  or positional argument of any call (`argv.append("X")`, `run("X")`, a
  decorator's `click.Choice([...])`); a parameter default; a returned or
  yielded value; a subscript key. The whole value is read, so a bare token
  anywhere inside it counts: in a collection, in a call's arguments
  (`frozenset({...})`, `Path("data/X")`), as an `or`/`and` operand
  (`project or "X"`), an operand of `+`, `/` or `%`, an f-string's literal
  part, a method's object (`"X/{}".format(p)`) or a comprehension. A string
  with whitespace is text and stays a `string_literal`. Each physical line
  of a literal is its own unit, read from the tokens that spell it, so the
  parts of an implicitly concatenated literal are reported on their own
  lines; an f-string's parts too, from the tokens Python 3.12 gives them (an
  f-string with escapes, or under an older tokenizer, is reported from its
  first line).
- `.md` and `.txt`: `instruction`, `example`, `prose`, `frontmatter`, or `header`.
  `header` is text above `## Prompt body` in a condition prompt; `prompt_body()`
  never sends it.
- `.yaml`: `prose` (description/title/comments), `example` (under the
  `examples` or `annotations` metaslot), `value`, `comment`. A key directly
  under `attributes:`, `slots:`, `classes:` and the like is an element's
  name, so a slot *named* `examples` is not the metaslot.
- A YAML, `.config`, JSON or shell file that no approach hands to a model
  and some approach runs on (a workflow, the assistant config, the prompt
  pins, the project settings, the assistant's allow-list, a `.sh` script)
  also has code: `code_branch` for a GitHub expression's compared literal
  (`if: x == 'CM4AI'`, `contains(x, 'VOICE')`, also the JSON a `fromJSON`
  inside the test parses: `contains(fromJSON('["CHORUS"]'), x)`), a shell
  test's operand (`[ "$P" = "CHORUS" ]`, `[[ ]]`, `test`), an argument of an
  `if`/`while` condition, a `case` pattern, and a github-script string that
  is compared, a `case` label or an argument of `.includes` and the like;
  `code_table` for an expression default (`${{ x || 'CHORUS' }}`), any
  other `fromJSON` literal, a shell default (`${P:-CHORUS}`), assignment,
  long option value (`--project CHORUS`) or `for` list, a github-script
  string assigned or used as an object value, array item or default, a bare
  key (`CM4AI:`) or bare value of the data, and a JSON key or a JSON string
  value with no whitespace (`"D4D_MANIFEST": "data/CHORUS_manifest.yaml"`);
  a JSON hook `command` is read as shell, as the shell gets it: its JSON
  escapes (`\"`, `\\`, `\n`) are decoded first, a decoded line break starts
  a new shell line, and each span is mapped back to the text as written. A
  value with whitespace stays text, a key that is a file path (the pin
  registry's) is a key, not a table, and a prose key keeps its prose. Every
  `.sh` line is read this way.

## Read the report

1. **Self-test line.** It must say `passed`. The self-test plants one token per
   category in a Markdown file, and in a Python file a branch, a comment, a
   dict key, a `frozenset` constant, a lookup default, a keyword argument, a
   loop tuple, an `or` default, a value wrapped in `Path(...)`, a regex
   test, a string literal, an implicitly concatenated literal and a
   triple-quoted block. It checks each is found with its category (Markdown)
   or context (Python) on the line where it was planted.
2. **Surfaces table and "How the surfaces were found".** Check that the file
   counts and violations per approach are plausible and that the controllers,
   named files and model clients listed are what you expect. A zero means
   discovery broke. The interactive-sessions bullet says that registered runs
   are unaffected only when every registered native launch is shown to pass
   `--safe-mode`; otherwise it names the launch and why it is not shown,
   says whether it is shown to pass `--bare` (which switches off only the
   memory and the hooks), and the session surfaces it is not shown to switch
   off count in `run_controllers` too.
   The controller table says how each controller runs as a script, or that
   it is imported only. The line on which package modules write
   model-facing text names the requests, the model-input writes and the
   modules the derivation found, and the cross-check with
   `MODEL_FACING_MODULES`: a module derived and not listed belongs on the
   list (it gates already); one listed and not derived reaches a model, if
   at all, through a channel the flow does not read, and the list is all
   that keeps it gating.
3. **gc_project violations.** These are the findings that fail the run. A
   violation is a Grand Challenge name, site or identifier in model-facing
   text, or in a code branch or table, that a gating approach counts, with no
   exception. The approach column says which.
4. **Tracked categories.** Counts per category and approach. The second table
   lists model-facing or code-level tracked hits that have no recorded reason.
   That table is the triage queue.
5. **gc_project hits that do not fail.** Comments (outside a file the
   model reads raw), docstrings, headers, run-shaping literals, `__main__`
   blocks of imported modules, exposed files (outside the lines a session
   loads), non-gating approaches and excepted hits. Skim it for anything
   misclassified, for example prose in a comment-looking line that is
   actually sent.
6. **Tests asserting project-dependent generation behaviour.** Tests that
   exercise generation (`build_phase`, `resolve_prompt`, `RunSpec`, ...) and
   assert a project literal. They are listed, not failed. A test that pins
   neutral behaviour on a study project is fine. A test that pins
   project-specific behaviour documents a violation. The tests of this audit
   are not listed: they plant tokens to check the scanner.
7. **Exceptions.** Hits per entry. An unused entry is stale or its finding
   was fixed. Remove it.
8. **What "api" means.** See below.

## Triage each category

**gc_project: a violation. Fix it in a follow-up PR, never with an
exception to make the run pass.**

- A fact about the dataset (name, programme phrase, DOI, platform, scope,
  related dataset) goes in the manifest (`data/preprocessed/source_manifest.yaml`:
  `naming`, `scope`, `source_priority`, ...). The runner renders it only for
  that project's bundle.
- A study default (arm project lists, healthsheet input, aliases, vocabulary)
  goes in the `bridge2ai` profile in `profiles.py`. `neutral` carries none.
- An example in an instruction is replaced with a neutral placeholder
  (`<platform>`, `example.org`, `10.xxxx/...`).
- A code branch or table keyed on a project name is replaced by a lookup in
  the manifest or the profile. A launcher default (`--project CHORUS`) is
  removed, so the caller must name the project.
- `CLAUDE.md` is auto-loaded into every interactive session in the checkout:
  its study content is a violation there, and moving it out of the
  auto-loaded file is an owner decision. So is a project name in the
  description of a command, agent or skill, which every session lists:
  replace it with a neutral placeholder.
- A pinned prompt (`src/download/prompts/**`, `canonical_hashes.yaml`) cannot
  be edited in place. The fix is a new condition or a retirement, decided by
  the owner.
- Legacy scripts: fix them, or retire them in a dated, owner-approved change.

**bridge2ai_program and biomedical_clinical: tracked.** Each hit
in a generation surface needs a reason recorded in `exceptions.yaml`. Acceptable
reasons include the schema's own namespace (`w3id.org/bridge2ai`, `B2AI_*`
prefixes), the human-subjects modules that model clinical datasets by design,
and a generic rule that applies to any human-subjects dataset. When the
reason is weak, move the term to the profile or generalize the wording
("ethics approval" for "IRB"). Report it either way.

## Add a tracked exception

Edit `.claude/skills/d4d-generation-specificity-audit/exceptions.yaml`:

```yaml
  - path: src/data_sheets_schema/schema/D4D_Human.yaml   # glob; list allowed
    category: biomedical_clinical                         # and/or token: 'HIPAA'
    context: [prose, example]                             # optional
    reason: >-
      Why this hit is acceptable where it is.
    decision: '#NNNN (the issue, PR or owner decision that settled it)'
```

`reason` and `decision` are required, and an entry must name a `token` or a
`category`. An excepted hit is still listed under its exception number.
Exceptions classify findings; they never hide one. A gc_project exception
needs an owner decision explaining why the fact cannot live in the manifest
or profile. The seeded gc_project exceptions are `profiles.py`, the study
manifest, the vocabulary pin, the pinned `tuned` prompts and the changelog
headers of the generic prompts, and `constants/projects.py` (analysis only).

## Check the "api meaning" section

The scanner derives the section from the code, and each derivation either
finds what it reads or stops the scan with "not derived: ..." and exit 2.
None falls back to a constant (#4025).

- `api_runner.PHASES`, `DERIVED_PHASES` and `CORE_DERIVED` give the model
  phases.
- `build_phase` shows which schema form is sent (`digest_text` or the merged
  `_all.yaml`).
- The follow-up turns are the model calls besides the phases: every call of
  the runner's model-call wrapper (the function taking a `phase` that calls
  the function that sends the request), with the phase it names read through
  literals, f-strings, locals, loops and what callers pass. Which conditions
  make a turn comes from `plan()`'s `conditional_calls` (re-addressing only
  under `RECEIPT_CONDITIONS`); a turn `plan()` does not list is made under
  every condition when no condition test guards its call path.
- Direct imported helpers in the runner's package import closure are also read
  for calls to that same runner wrapper, resolving function/module aliases and
  literal helper phase constants. Optional turns must agree with the plan and
  have an exact positive `if spec.<option>` caller guard. A recognized option has
  an annotated integer RunSpec field with default zero and unconditional raising
  validation of its finite integer domain and API-only renderer restriction.
  The JSON records the selection and call-path evidence; Markdown lists the
  option, default, runtime and renderer. Default condition shapes/lists exclude
  these opt-in turns. A direct positive opt-in block in RunSpec may additionally
  refuse `self.condition not in <declared set>` with an unconditional raise.
  Its exact nonempty literal module set, bound once and used only for membership,
  restricts the optional condition rows; renamed sets are derived from their
  values. The JSON retains the condition set and source evidence. Shadowed or
  mutated sets/spec conditions, compound predicates, else-branch restrictions,
  and unknown or nested guards fail closed (#4275). Calls to other validators
  are not interpreted as condition declarations. An unconditional raise or
  assertion in the initializer or positive opt-in body is not a proved
  admissible path and is refused (#4279). This bounded derivation does
  not assume arbitrary compound
  selectors, helper delegation or nested dead functions are equivalent; changed
  shapes stop with “not derived” until explicitly supported and tested (#4263).
- BC1's typed entry has exactly one top-level dispatch matching its derived
  structure. Its position is not fixed. Before it, only the initial docstring,
  non-star relative imports and bare calls to those uniquely bound imports with
  name-valued arguments are admitted. This declares the syntax of guard calls;
  it does not prove imported code pure. Assignments, returns, assignment
  expressions, other prefix statements, duplicated dispatches and rebinding
  dispatch names anywhere in the entry refuse. Evidence cites the matched
  dispatch's actual source line (BG-1, 2026-11-03).
- The guard in `build_phase` that raises on `render_version >= N` and
  `phase == "audit"`, in either order, gives the renderer from which the
  audit is a registered native batch. RunSpec's `render_version not in
  (...)` refusal gives the renderers it admits, and the raising test at the
  top of `api_runner.execute` the renderers it refuses before it runs.
- `RunSpec`'s `render_version = A if is_agentic else B` gives the default
  renderers, and the assignment under `if condition is None:` in
  `cli/api.py` gives the condition `d4d api` runs when given none;
  `d4d-agent.yml`'s `d4d api run` gives the condition the GitHub assistant
  runs: its literal `--condition` in any spelling, else, when it passes no
  `--condition` at all, that default. A `--condition` whose value is not a
  literal condition name (`"${{ inputs.condition }}"`, `$CONDITION`) is
  chosen when the workflow runs, so it is "not derived" (exit 2), never
  reported as the default.
- Native continuations: run controllers that rebuild a parent run's spec
  (`RunSpec.from_render_spec`), at any renderer. Each one's controller package
  (directory) must hold a gate: an `if` that raises when `not
  spec.is_agentic` (or `spec.runtime not in AGENTIC_RUNTIMES`) is one of its
  `or` disjuncts. A guard on the condition alone, one that refuses agentic
  parents, or `a and not spec.is_agentic` is not a gate.
- Renderer setters: every `render_version=` keyword, `["render_version"]` or
  `.render_version` assignment and `"render_version"` entry in a controller,
  whatever its value: a literal, a constant, a local, an option (its
  `choices`, or unbounded without them), arithmetic (unbounded). A value read
  from a record, a registration, a spec or a caller passes on a renderer set
  elsewhere and is counted, not listed. A setter that can reach N is covered
  when its package holds a gate, or when its spec names an agentic runtime
  (its own call or dict, else every runtime its module names); otherwise a
  runtime hybrid is possible.
- `resolve_prompt`'s `if spec.condition == "tuned":` block gives what a tuned
  instruction carries: the path constants whose file text it reads (the
  components), as against the ones it only names (`TUNED_PROMPT`).
- An arm's shape is its condition's: `api_runner` never branches on the arm
  (checked), and an arm sets the bundle, method directory and manifest.
- The native row is read from `agentic_runtime.SCHEMAS` and the playbook's
  `Phase N` headings.
- Each condition's prompt body gives the playbook files it tells the model to
  read (paths and bare names).
- Every legacy script is checked for model call sites, a full-schema load and
  concatenated input.

Read it as follows:

- **MONOLITHIC** means one model call, no follow-up turn, and the full
  LinkML schema sent with the prompt and the concatenated documents.
  **MULTI-PHASE** means several model calls or a follow-up turn. **SINGLE-CALL
  (schema digest, not monolithic)** means one call that sends a schema digest
  instead of the full schema.
- **prompt-level hybrid** means the prompt body tells the model to open
  `.claude/...` files that the API request never carries (#4014). The API
  model is then told to follow a procedure it cannot see. This is about the
  text, not the run.
- **runtime hybrid** means an API run part of which is done by a native agent.
  It reads `no` when every native continuation sits in a gated package and
  every setter that can reach N is gated or agentic; `possible` when a
  continuation has no gate or a setter that can reach N has neither. An API
  run that reached N itself would stop at the audit (`build_phase` refuses
  it, and `execute` refuses renderers 19-23 today), not become a hybrid. One
  condition name rendered by an agentic runtime is two procedures, not a
  hybrid run.

When the section says that no live condition is MONOLITHIC, "api" in the
code no longer has the owner's meaning. Record that in the PR. A real
monolithic arm needs a new condition or method directory, a canary, and the
owner's approval before anything is billed.

## Limits

- Recall of what reaches a model is not complete, and enumeration cannot
  make it so: each review of this skill found a channel the scan before it
  did not read (the descriptions a session lists, a YAML comment the Read
  tool returns, the reason a hook gives for a denial, a project default in
  a form the code reading did not know). A clean scan means that no listed
  token was found on a channel the scanner reads, not that no project text
  reaches a model. Channels known not to be read: what a process prints or
  writes for a model to read outside the hook fields and the model inputs
  below (a tool's output, a file a run writes and a later phase reads, a
  hook's stderr), environment variables a launcher sets in code, files a
  run reads that no text names, network responses, and the model's own
  earlier turns.
- The package-local asset channel is bounded by the syntax above. It does
  not interpret dynamic filenames, resource-loader calls, imported path
  bindings, arbitrary wrappers, `.open()` handles or runtime-selected paths.
  It covers all existing supported text members of a discovered bundle,
  even when their use is dynamic, but only static receivers and literal local loader calls prove
  a missing member is required. Repository-wide path roots are outside this
  channel and retain existing prompt/schema discovery. The conservative
  bundle scan does not authenticate loader purity, hash pins or runtime
  execution, and does not promote the loader module into the independent
  own-sentence dataflow derivation.
- A token list finds what it names. A project fact phrased without any listed
  token, such as a participant count or a site name, is invisible. Add
  tokens when a review finds one.
- Context classification is heuristic for Markdown, YAML, JSON and shell. A
  shell line is read on its own (with the state a `case` or a multi-line
  condition needs), so text inside a multi-line quoted string is read as
  commands. JSON is read line by line: a key and its value on separate lines
  are not paired, so a hook `command` split that way is read as text, not
  shell. Tokens are matched in the JSON as written, so a token spelled with
  a `\u` escape is not found. A Python value is read whole for bare tokens,
  so a project name passed to `print` or a logger as a bare token gates as
  code in run-shaping code; one inside a sentence stays text.
- The CLI package (`cli/__init__.py`) imports every group: a closure that
  reaches it stops there, and a group is followed where a playbook, agent or
  instruction runs it (`d4d <group> ...`). A group a controller's text names
  is not followed as a group; the package modules the controllers import
  are, through the native closure.
- A Python file a text names without running it is judged as run-shaping
  code; its comments and docstrings are not counted even if the model reads
  it.
- A registered launch is a list or tuple literal in a run controller that
  holds `--system-prompt`, `--append-system-prompt` or either's `-file`
  form, also as `--flag=value`; an argv that hands a native runtime
  neither (`claude -p` with the prompt on stdin) is not found, and a
  launch flag outside a list or tuple literal (an argv built by `.append`
  calls) is a launch whose flags cannot be read. Whether it passes
  `--safe-mode` (or `--bare`) is sound by construction (#4156): it is
  shown only where the flag is a literal element of that list, and the
  list is shown to be what the launch hands over, as built. That is so
  where the list is a call's argument itself, in a call whose value
  nothing keeps (a statement of its own, a `with` item); a value returned
  or yielded as it is; or the whole value of a plain or annotated
  assignment, in a function, to one name, or to an attribute or
  literal-key item of a name (`argv`, `self.argv`, `job['argv']`), where
  that assignment is the holder's one binding in the function and comes
  before every other use of it in the same statement list (each use sits
  in a statement that follows it there, at any depth, so the binding runs
  on every path to it), a name holder is not a parameter (#4166), and the
  function, nested functions and classes included, otherwise only hands
  the holder on whole (a direct argument of a call, a returned or yielded
  value) or reads it (a comparison, an f-string), with the name that holds
  an attribute or item held to the same rule. Everything else is "not shown",
  never "switches them off": a flag a starred element would bring (a
  module constant, an imported constant, a record field, a sum, a
  comprehension: `*CLI_FLAGS`, `*overlay['cli_flags']`), which is why none
  of the four registered launches is shown today; a list built any other
  way (a concatenation such as `[...] + []`; a call's argument where the
  call's value is kept, since that call may build the list launched, `argv
  = list([...])`, and so `proc = Popen([...])` too; a comprehension, a
  conditional, `or`, an augmented assignment, unpacking, `:=`, `yield
  from`); a list bound at module level or in a class body, bound to
  several targets, or held by something else (`self.cfg.argv`); a holder
  that is a parameter of the function, or whose binding a use may not see,
  because the binding sits in an `if`, loop, `try`, `with` or `match` body
  the use does not share or comes after the use (`def go(argv, enabled):`
  that rebinds `argv` only when `enabled`; an existing `self.argv` or
  `job['argv']` rebound that way, also where the function hands `job` on
  whole; #4166); and a holder used any other way (a method or attribute of
  it, an item or slice of it, `del`, `+=`, any other binding of the name
  by any statement, `global` or `nonlocal`, an alias, a star). Not read:
  what the code the list, or the object holding it, is handed to does
  with it (a callee that changes the list it is passed, or returns a new
  list that the function changes and launches in its place, `cmd =
  list(argv)`; a caller that changes a list a function returns); other
  code that holds that object meanwhile (another thread, a callback); code
  that reaches the function's names dynamically (`exec`, `eval`, frame
  objects); and how the command line parses the list: an element spelled
  `--safe-mode` is read as the flag even where the option before it takes
  it as its value (`'--name', '--safe-mode'`) or it follows `--`. "Has no
  `--safe-mode` element" (`carries` False) means the list is shown and
  holds neither the literal nor a starred element; a name or a call among
  its elements is read as some other argument. Only `--safe-mode` is read
  as switching off the command, agent and skill descriptions; `--bare`
  switches off the memory and the hooks, since its help says skills still
  resolve. A launch's
  `--add-dir`, `--settings`, `--agents` and `--setting-sources`, which can
  hand a run context explicitly, are not read.
- A controller module that another module imports runs as a script only
  where an argv, a document or docstring, or its own `__main__` block says
  so: a block that calls a module function launching a run (in that
  function or one it calls), or a command-line interface (argparse, click)
  nothing outside the block calls (tests are not read). A module whose
  `__main__` block does something else, with nothing else saying it runs,
  is judged as imported.
- Data flow is followed inside a function through its locals (assignments,
  `for` loops, method calls on a local and item writes to it) and across
  imported functions and constants, a module's constant read through the
  module included (#4085); a call's arguments are followed as text only
  where its result carries them (a string method that joins or rewrites
  them, a copy, conversion or serialization, a function whose result is
  built from the parameter they fill), otherwise for the constants they
  pass. An explicit file-read receiver or subscript index is a selector
  instead: its constants and aliases are not promoted to text (#4990).
  A later genuine text use of the same constant still counts. Dictionary
  keys retain conservative constant coverage (#4991). Inline keys also
  contribute when an explicit serialization/conversion or consumed `keys()`
  / `items()` view emits them (#4999). A separate mapping projection follows
  local aliases and resolved results: a lookup or `values()` consumes one
  mapping level; dictionary unpacking retains that level. These visits are
  distinct from ordinary values-only visits, so use order cannot consume a
  later emission. This remains an overapproximation of selected values, not
  field-sensitive interpretation. Values-only projections share one state;
  emitted keys use a depth threshold. A previously followed shallower
  threshold covers a deeper one, while values-only never suppresses later
  emission. This monotone memoization terminates cyclic dependencies without
  truncating them at an arbitrary depth (#5002).
  Direct, unambiguous imports of `json.dumps`, `yaml.safe_dump` and
  `textwrap.dedent` also retain their text-carrying meaning under aliases
  (#4998), including a direct import in the current function before its use.
  These three identities use the current function's bindings or the visible
  module binding: disjoint function/class locals do not conflict. A proven
  local import overrides a same-spelled module function. Competing bindings
  in the relevant scope, `global`/`nonlocal` interference, closure imports,
  nested/conditional imports and represented local source modules do not
  acquire that external-library identity. Signature/default/decorator stores
  retain their enclosing evaluation scope; comprehension/lambda bindings may
  conservatively decline an identity. The older selector/constructor binding
  authority, suffix fallbacks and keyword-argument handling remain unchanged.
  For a reached locally bound container, resolved helper calls that may
  mutate it are also followed before request construction (#4997): ordinary positional
  and named arguments bind to formals; a single visible builtin list or
  mapping origin is required (literal/comprehension or unshadowed constructor).
  Direct Name aliases carry values appended, extended or inserted into list
  formals; mapping mutations and other unsupported updates refuse. Destructive
  list `pop`/`clear`/`remove` and dict `pop`/`clear` on helper formals refuse
  until deletion is modeled (#5007); they are not read-only observations. An
  independently proven builtin list copy may contribute text through its
  direct `append`/`extend`/`insert` receiver (#5001); this conservatively follows
  added text without claiming the copy mutates the original outer list.
  Nested receivers, unknown/shadowed origins and other copied receiver
  methods still refuse. Each call retains its
  caller argument context. `extend` follows iterable keys where applicable;
  omitted defaults are read in the direct helper's module definition scope,
  not its local scope. Conditions and assignments to otherwise-unused
  locals count as discarded results too. The exact consumer of a discovered
  request field or model-file value is terminal (#5000); other surrounding
  calls are not exempted by spelling alone or ancestry. A computed actual
  argument is not an escaping container merely because its syntax mentions
  one (#5003): formatted strings, `not`, and identity/membership predicates
  produce scalar values. Assigning such a result does not create a reference
  alias to its inputs; unknown call results and identity-returning helpers
  retain the conservative alias relation. Explicit nested calls are still
  checked separately. Consuming a helper result does not suppress receiving
  effects (#5005); unproven projected receivers still refuse. The exact
  certified sink and a consumed unshadowed builtin `list` copying a proven
  builtin list or a no-argument `keys()`/`items()`/`values()` view of a proven
  builtin dict are bounded exceptions. A literal string may `join` a proven
  builtin list; custom receivers and iterables retain receiving checks. A
  proven list formal may use `+=` with an unstarred literal list, whose values
  and nested calls remain followed. One direct empty list/dict assignment
  before every use may establish a fresh local in place of an incoming formal;
  an earlier alias/capture or any other rebinding prevents that proof. Direct
  receiver writes and other formal effects remain checked.
  Builtin `str` may represent a closed local list/dict only when every value
  and write is a proven primitive scalar and every alias/use is accounted for.
  Literal caller facts are carried in separate function-visit contexts, so a
  safe caller cannot authorize a later unknown caller. Custom elements,
  helper escapes and rebinding decline this additional contract.
  Comprehension targets are resolved in their lexical iterable context, so a
  nested helper receiving a shared element remains a projected escape.
  Attribute/item stores through a reached object in a comprehension target
  refuse independently of the yielded value. Target checks conservatively
  combine the contexts before and after direct Name bindings, including tuple
  targets; later generators cannot overwrite that target's lexical context. Only
  an unshadowed builtin `any`/`all` may consume a generator whose yielded value
  cannot carry the tracked reference; unknown consumers and reference-yielding
  generators remain conservative. An unambiguous external `pathlib.Path`
  import retains the existing address-conversion boundary, including real
  `Path(p).exists()` predicates. A unique resolved address adapter may share
  that boundary only when its closed source body has no incoming-reference
  receiving effects and returns authenticated Path values. Unknown callbacks,
  projected writes, recursive bodies and arbitrary returned factories do not
  gain this authority. A sole direct same-formal address conversion before
  any other observation may replace the uncertain incoming origin; earlier
  aliases, nested argument callbacks and later rebinding prevent this proof.
  The ordinary Path conversion contract remains bounded;
  it does not prove arbitrary runtime conversion hooks pure. Literal scalar/format-string
  locals and their direct aliases retain ordinary text flow without container
  effects only when all their syntactic bindings establish that origin.
  Incoming formals/globals and bindings outside the direct assignment model
  (including named expressions, loops, imports, exception/pattern captures
  and nested-scope collisions) invalidate that proof. Unknown carriers still
  need a builtin-origin proof on a receiving helper edge. Recursive/ambiguous receiving
  helpers, projected or copied aliases, and unmodeled formal updates/escapes
  refuse with `ConfigError`. This is a finite syntactic effect check, not
  arbitrary heap interpretation. It does not extend marked module-constant
  mutation tracking (#4170) or discover post-construction request mutations
  (#4409).
  A method on an object (`self.render()`) is not resolved. Result-parameter
  summaries distinguish selector-only uses through resolved helpers and
  wrappers (#4992). They reach a fixed point before narrowing any caller;
  a text or unknown use prevents selector-only classification. A formal's
  incoming value and local writes both contribute, including named
  expressions. Name augmentation also contributes through finite possible
  aliases (#4994). Calls to helpers containing Name augmentation decline
  strict narrowing for the enclosing helper: return-role summaries alone
  cannot account for updates to caller aliases, even when a call's return
  is consumed as a locator (#4995). Direct scalar augmentation remains in
  place, and container write methods (`append`, `extend`, `insert`, `update`,
  `setdefault`) or slice/subscript/attribute writes on a formal still
  contribute to that formal's summary (#4992, #4994). Unresolved calls on
  a formal or its aliases remain conservative (`unknown`), preventing
  selector-only narrowing when an opaque helper may mutate or read text
  from the parameter.
- **Cross-module helper and constructor resolution**: Module-level helper
  functions, class definitions, and `NamedTuple` or `@dataclass` carriers
  imported via static `import` or `from ... import` within the repository
  are resolved across module boundaries (#4991, #4993). Dynamic imports
  (`importlib`), wildcard imports (`from ... import *`), and external
  third-party packages remain unresolved and are treated conservatively.
- **Field-insensitive flow outside carrier constructors**: Apart from
  resolved positional/keyword carrier construction and attribute access on
  known carrier instances, the
  scanner's intra-procedural
  flow does not tell the fields of a value apart: where a request
  serializes part of a function's result
  (`outcome['unsupported_audit_candidates']`), all of it is followed, which
  is how `receipts` and `removals` are derived, through the
  receipt-completion outcome and the removal classification those requests
  are built from. A module constant marked as model text is followed
  through its writes at the top of its module, recursively (#4156): its
  top-level assignments, and every method call whose receiver holds it
  wherever a top-level statement makes one on import, with the call's
  arguments (#4166). Not followed: an assignment to it inside a block there
  (`if`, `try`) or in a function (`global`), a method call on it in the
  body of a function or lambda, a function it is handed to (`register(C,
  v)`), a write through another name bound to it or to part of it (`X = C`,
  then `X.append(v)`), a write reaching it as a module or class attribute
  (`m.C.append(v)` in another module, `Cls.C`) or through a re-export, and
  one bound only by unpacking.
- The derivation of the model-facing modules (#4085) reads the requests
  where the runner builds them, the model-input writes and the controllers'
  sinks. It does not read: text added to a request after it is built,
  through the object holding it (the report regate's
  `req.messages[0]['content'].extend(...)` after `build_phase`); a request
  of another type than the one `build_phase` returns (an evaluator's judge
  request); what a tool prints for a native model to read (`d4d download
  scope --project`, which the native playbook runs, the findings a check
  prints); a file a controller writes for its native child other than
  through a function named for model text, and a file a run writes that a
  later phase reads (the derived core record, a batch plan or index); a
  write whose target path is read off an object or passed in
  (`spec.full_path`, a parameter), outside the upstream input steps, and a
  write other than `write_text` or a `with`-bound handle's `write` or
  `dump` (an `open()` held in a name, `shutil.copy`); and model input a
  module supplies only as data, with no sentence of its own (manifest
  values, JSON keys). The modules `MODEL_FACING_MODULES` names that the
  derivation does not reach are listed in the report, and stay
  model-facing because the list names them.
- Hook output is read in run controllers from the two fields Claude Code
  shows the model, `permissionDecisionReason` and `additionalContext`; a
  hook's stderr when it exits 2, the `reason` of a `decision: block` and
  what the session's own hook scripts print are not traced. A field is
  found where a controller writes it under a literal key: a dict entry, a
  keyword argument, an item assignment (plain, annotated or `+=`) or
  `.setdefault()`. One written under a key held in a name (`out[REASON] =
  ...`), through `setattr` or an attribute, or from a list of pairs
  (`dict(zip(...))`) is not found. The classifiers that feed a deny reason
  are found by their decision literal and by the reason's position in the
  pair they return (the reason parameter read in the field's value directly
  or through the hook function's locals, and the decision parameter where
  the hook function compares it); one whose decision is not a literal in a
  tuple it returns is not found, and every return of a classifier found is
  read as a reason, including one that never reaches the hook.
- A native continuation is recognised by `RunSpec.from_render_spec`; a
  controller that rebuilds a parent's spec field by field is recognised only
  through its renderer setter. The runtime of a setter is read from its call
  or dict, else from every runtime its module names.
- The runtime-hybrid verdict associates a continuation or setter with a gate
  by controller package (directory), not by call path. The report names every
  setter, continuation and gate so a reviewer can confirm the path.
- A file a text names is followed when the text is a playbook, an agent, a
  loaded assistant instruction, the `@d4dassistant` workflow or a
  controller. A note or guide they name is scanned, but what it names is not
  followed; nor is what `CLAUDE.md` names (it is a developer guide for the
  whole repository), so an assistant instruction file only `CLAUDE.md` names
  is not a surface. Templated paths (`{PROJECT}`), `data/` and `tests/` are
  not followed.
- Evaluation is not exempt for being evaluation. An evaluation module is
  `other_model_client` (listed, never gating) only where no generation
  closure reaches it: `evaluation/evaluate_d4d_llm.py`, which the controller
  `prepare_registration.py` imports from the package, is in the native
  closure and its code tables gate there; and every agent's name and
  description, the rubric agents' included, gates in `interactive_session`
  (`d4d-review-record.md`'s does today). An agent's body gates only where a
  live text names the agent.
- A nested `CLAUDE.md` is found under `src/`, `notes/` and `scripts/` only.
- Untracked or gitignored files are scanned when they exist under a
  discovered tree. The scanner does not consult `.gitignore`.

## Offline prompt drafts (#4293)

`offline_draft` separately scans the explicitly listed source-heading prompt-text
builder as model-facing instruction text. It gates specificity findings without
claiming that a live condition calls it or that a provider received its output.
Its declared source file must exist and parse. Source/evidence payloads supplied
to a draft remain data, and rendered-supplement tests separately check that their
project identities and quotations do not enter the neutral instructions. The
live `api_runner.sent_text_surfaces()` inventory remains unchanged.


### Discarded primitive builtin observations (#5006)

Within model-text flow only, discarded `count`/`index` on a local literal list
and `get` on a local literal dictionary do not make their primitive operands
emitted text. This precision requires a single direct local binding, literal
primitive contents, proven primitive arguments, and no alias, mutation, capture
or uncertain receiver use. Literal list/tuple elements and dictionary values
may package the reference into the exact already-certified request/model-file
consumer; calls, dictionary keys, operators and projections do not acquire this
permission. A used return/default and actual writes retain their
ordinary dependencies. Unknown/custom receivers, nonprimitive comparison/hash
callbacks and ambiguous bindings retain conservative coverage or explicit
refusal. The shared local-write authority and its other consumers are unchanged;
this is not a general method-purity or heap analysis.


A consumed call to authenticated external `json.dumps` with one direct proved builtin-dict local and no spread arguments retains the established serialization text-return summary. Direct module and name-import aliases use the scoped import ledger; represented local modules, rebinding, explicit `default`/`cls` callbacks and unknown receiving calls do not gain this authority. Only the literal formatting options documented below are admitted. The summary skips only that exact receiving edge: key/value return flow and separately indexed nested/helper/receiver effects still run. It is not a purity proof. Implicit user-defined serialization protocols of unknown nested runtime values are not interpreted, as implicit conversion protocols are not generally interpreted by the existing Path and formatted-scalar boundaries. This does not extend function-result field sensitivity or arbitrary heap analysis (#4997).

External JSON identity accounts for explicit `.dumps` replacement or deletion through same-source module imports and direct name aliases. Those module names share attribute state. A module-level `from json import dumps` captures a function object before later source statements or later-defined function bodies can replace that attribute. The captured name remains valid unless rebound itself. A function-local import has no such all-invocation guarantee: if relevant module writes exist, it declines the summary even when its own write follows that import. One syntactic call site does not establish lifetime freshness. The finite alias closure and source-order proof do not interpret arbitrary heap relationships or implicit serialization protocols; explicit receiving effects and those separately documented limitations remain unchanged.

Resolved helper calls now retain a separate, completed per-formal mapping-projection summary for each requested result projection. Serialization and keys/items can demand key emission from a caller's mapping; values and subscripts retain the consumed outer level. Caller argument eligibility, selector exclusion, historical data-mode constant promotion and receiving-effect analysis retain their existing rules. Different result projections do not share a provisional answer, and recursive helper groups complete from empty demands before publication. Identity and reset-projection recursion converge. Closed recursive result graphs use exact per-formal depth transformers: lookups add a level, literal dictionary values consume one, and finite cycle closure combines them without a depth cap. Pure lookup graphs retain the offset solver. Each caller keeps its requested depth, values-only stays a distinct state, and authenticated calls require unchanged nonvariadic actual/formal binding. Other recursive expression forms can still raise ConfigError when their result-projection queries grow without bound; this remains an unresolved compatibility limitation, not permission to apply an arbitrary depth cap or reuse another caller's demand. This is a result-dependency summary, not a heap, mutation, or general function-result field-sensitivity proof.

Projection refinement also requires the existing strict unique/undecorated callable and scope-binding proof at both the caller and every recursive summary edge. Ambiguous/rebound/decorated calls retain their old conservative actual projection; the nominal historical callee table alone grants no narrowing authority.

Authenticated JSON identity uses finite same-source import, alias, write and escape evidence. Direct module aliases and immediate ordinary JSON member calls remain supported; module arguments, wrapped/projected references, unknown exports such as `__dict__`, and unmodeled member uses decline identity. Imported JSON functions have separate alias tracking: direct calls are supported, while attribute mutations or unmodeled escapes of those mutable function objects decline. Known `JSONDecodeError` references remain supported as exception-handler types, including direct imports and tuple catch lists; they are not confused with module-object escapes. Every target of a chained assignment must account for an alias use. Module-level capture-before-modeled-write retains its original function identity; local recapture and unmodeled escapes do not gain freshness from source order. This remains an explicit-source contract, not an interpreter for arbitrary dynamic imports, heap introspection or implicit protocols.

The authenticated external JSON receiving summary also admits literal boolean sort_keys/ensure_ascii and a literal two-string tuple of separators. Separator text remains part of emitted content. Dynamic options, callbacks, spreads and unknown options retain explicit refusal; serializer identity and the proven direct dict input remain required. This finite operation contract does not authenticate arbitrary nested implicit serialization protocols.

JSON identity also checks the statically resolved local import closure and existing package initializers. Writes or escapes in another represented source file, or a resolved source missing from the parsed evidence, decline authentication. Cross-file captures do not borrow the same-file source-order proof. Cycles terminate and unrelated, unimported files do not invalidate identity. This does not interpret arbitrary external-library import effects.

The receiving-effect index includes calls executed while defining nested objects: function/lambda defaults, decorators, eager function annotations, class bases/keywords and class bodies. It skips dormant function/method/lambda bodies, honors `from __future__ import annotations`, and does not execute function-local variable annotations. Model-input file-write discovery uses the same traversal. Explicit nested calls still require their own receiving-effect proof (#5011).


Authenticated option-free `json.loads` has a separate shared deep-builtin JSON origin fact. A finite source proof retains it through exact helper arguments, tuple return/unpack slots, dictionary `get`, and local iteration over JSON descendants. Every explicit receiving use must remain within the read-only operation summary; unknown calls, mutation, global/nonlocal exports, unsupported target bindings, and recursive helper revisits decline the proof. Named literal fallbacks do not gain deep-JSON authority from their initial syntax. Facts stay in the particular call context and do not turn shared subtrees into detached copies. Completed return slots that carry no shared JSON origin grant no builtin type or purity authority. Ordinary model-text dependency traversal still follows the rendering expressions. Decoder hooks/options, arbitrary heap interpretation, implicit protocol execution, and general function-result field sensitivity remain outside this proof.

Implicit definition-time receivers are also checked before certifying a local
container's effects. Decorators receive function defaults and closures; custom
class construction can receive the class namespace. A finite may-use graph
follows source-visible local bindings, holder writes and receiving arguments.
When an implicit application may receive a tracked mutable value, unsupported
effects refuse explicitly. Defining an unexecuted nested body alone is not an
application; independent definitions without a shared carrier remain supported.
This adds no general interpreter for dynamic Python protocols.

Request sink authority requires a uniquely resolved lexical import or the runner's own request class. Shadowed or competing constructor or module bindings do not create request sinks. Exact literal positional spreads (tuples, lists) and literal keyword spreads (dictionaries) are mapped to derived request fields, where only text fields seed derivation. Unresolved spreads or field mappings remain discoverable metadata but refuse active text analysis with ConfigError. The terminal exemption applies strictly to that authenticated constructor call; nested calls and independent receiving effects retain their normal checks.

Direct imports of the request runner share namespace-write evidence. A module-level class import proven to precede a later namespace replacement retains its captured identity; local function recaptures and explicit class-object writes do not. Definite module-level requests executing before a namespace write are preserved. An unconditional prior module replacement by a uniquely bound plain function identifies later calls as non-requests. Mixed timing, repeated local captures, class-object writes, and unknown replacement values remain discoverable as possible requests, but active text analysis explicitly refuses uncertain constructor identity.

Local dataclass records with structurally proved freshness admit exact field appends and counter mutations without treating the record as an untracked escape. The record class must be a finite, undecorated single-dataclass definition in the same source module, with no bases, keywords, post-init, custom methods, or dynamic factory overrides, and its class and factory references must remain unexposed. Fields are limited to explicit scalar defaults and fresh list factories (`field(default_factory=list)`).

Returned-instance tracking follows the allocation through exact tuple slots, plain bindings, and authentic single-callee functions across the module call graph. Any exposure of the instance to unknown calls, attribute calls, reflection (`type()`, `__class__`), containers, global/nonlocal assignments, iterations, context managers, or recursive call cycles refuses the proof. Only exact append calls to the proved fresh list fields and direct integer augmentations to proved counter fields are cleared as non-escaping local operations; the record, its borrowed aliases, and nested values retain all ordinary effect and dependency checks.

### Integrated native-v2 producer contract (1.10.3, U3-L)

The separate native render proof also accepts the integrated production and
synthetic preparation family. Its complete executable AST contracts bind
`prepare`, `prepare_synthetic`, `_prepare`, `verify_preparer`, `_read`, `_wire`,
`_job_id`, `_file_pin`, `_pin_map` and `_envelope`. Production runtime rejection
precedes selection capture. The synthetic entry validates the explicit test
profile and passes its fixed profile name to `_prepare`, which checks that name
after validating a fresh runtime capture. Both producers construct a fresh
RunSpec with explicit registered input paths and call its input-spelling guard
before runtime attachment or instruction/render-spec/input-identity reads.
Each producer admits exactly the complete body with or without the D114
runtime-basis toolchain selection immediately after runtime attachment.

The only new function-reference exception is the two branch expressions of
`verify_preparer`'s exact local profile dispatcher. Its complete body fixes the
wire and identity checks, runtime reread, selector, sole call and canonical
comparison. Other function escapes still refuse. Module import identities,
authority uses, preparation constants, byte bound and complete preparation-key
set are checked; additional imports of the profile authorities refuse. The
runtime validator and profile dispatcher, with the reviewed helper-cache path
validator added by #5966, form a closed three-module dependency whose entire
sources are pinned, including validation helpers and profile constants. The
v2 runtime requires an explicit canonical PYSTOW_HOME disjoint from HOME;
the helper binds that declaration to one attempt. This source proof does not
establish cache creation, runtime admission or successful helper execution.
The integrated loader's whole-source pin also binds the new consumer-owned
helper module. The older
two producer templates retain their original import and source-pin contracts;
an arbitrary mixture or unknown source version receives no fallback.

This is a source proof only. It does not execute a preparer or profile check,
establish admission, validate a receipt or authorize a runtime. Ordinary model
text flow, parser-event and response-roster proofs are unchanged. The integration also retains main's plain-alias and direct module-command
discovery changes documented below. Copied-alias and imported helper-stdout
limitations remain documented there; this native contract does not repair them.

Plain local aliases (`view = contracts`) of a model-text container carry the same write and method-call obligations as the container itself (#5657, #5680, #5724): `_local_writes()` propagates subscript/attribute stores, augmented assignments, and method-call arguments across the function's pairwise may-alias sets, and `effects()` walks subscript stores and nested `.update`/`.setdefault` calls on plain and direct-subscript aliases into the container's flow. `_local_values()` and `compute_aliases_of()` also include `:=` (`NamedExpr`) and `match`/`case` pattern bindings (`case view:`) so capture aliases reach `_local_writes()` and `effects()`. Rebinding an alias to a non-`Name` kills only that variable's alias edges for subsequent writes in both `_local_writes()` and `effects()`'s alias-update branch without clobbering neighbor aliases or merging unrelated containers after branch joins, while branch-splitting across `if`/`else`, `try`/`except`/`else`/`finally` (accumulating all intermediate nested states for exception edges), `with`/`async with` (joining intermediate states for `__exit__` exception suppression), and `match`/`case` (propagating failed-guard fall-through states across subsequent cases) and iterating `for`/`async for`/`while` loops to a bounded monotonic fixed point (#5680, #5724; method calls in `effects()` still follow the pre-existing function-wide `compute_aliases_of` set). In real-repository modules (`_is_real_repo_module(q)`), subscript stores on a non-plain (`uncertain`) alias whose `proven_container_kind` is `"dict"` or `"list"` (or in an audit-evidence module when the holder is not a parameter) are skipped by a false-positive carve-out rather than refused, so nested mutations through shallow copies (`dict(contracts)`, `contracts.copy()`, `{**contracts}`) are neither traced nor refused there (#5679); non-real-repo modules still refuse with `ConfigError("nested or copied receiver alias")`. Precision changes accompanying #5657 (#5687): (1) primitive-observer argument exclusion in `flow()` builds a function-wide `id(arg)` set across all certified observer calls (`excluded`); (2) `container_origins()` extends `summary_callee` container-return inference (`function_container_return`) to all modules, not only `_is_real_repo_module(q)`; (3) `_is_local_nested_container_subscript()` admits `.update`/`.setdefault` on nested container subscripts outside `_is_real_repo_module(q)` and follows up to two levels of `summary_callee` return values when proving a dict-of-dicts origin.

Model-facing command discovery (`discover_model_commands`, `facts["model_commands"]`) scans both package `__main__.py` entry points and module `-m` targets named in literal mappings, nested list/tuple tables, `shlex.join(...)` / imported `join(...)` / `<str>.join(...)` command lines, or non-docstring string constants matching `MODULE_RUN` in model-facing generation surfaces as `model_facing` surfaces, and follows their local import closures with ordinary `_module_role` roles, respecting the opaque CLI-group boundary and upstream-input stops (#5666, #5681, #5683, #5725). Because `discover_model_commands` assigns `"model_facing" if member == target else _module_role(member, derived)` (`run_shaping` unless in `MODEL_FACING_MODULES` or `derived`) to each imported module `member != target` in `_code_closure`, prose returned by an imported helper and printed by a `-m` target remains `run_shaping` rather than `model_facing` (#5682, #5726). In `_model_command_tables()`, direct argv aliases, single- and multi-bound starred local prefixes (`[*prefix, ...]`), string-constant module names (with function/lambda parameters recorded in local scope so parameter names shadow module-level constants rather than resolving to them), incremental `+=` / `.append` / `.extend` builds, and same-module helper calls (including multi-return helpers and methods) are expanded (#5681, #5683, #5725). Known boundary (#5725): `_model_command_tables()` is intra-module (`tree`-local); a command-table entry delegated to an imported cross-module helper without a literal `"-m"` in the caller's AST is not followed across modules, and attribute helper calls (`obj.helper()`) resolve by unique function/method name in `tree` without receiver type inference. A self-reference or multi-binding local outside a `-m` table never raises; the walker refuses with `ConfigError` (naming `<file>:<line>`) when an argv slot, branch, or `-m` operand of a table that holds a literal `"-m"` cannot be resolved to a string constant (#5681, #5683, #5725). A package command without `__main__.py` also refuses.


