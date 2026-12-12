#!/usr/bin/env bash
# probe_claude_cli_json_schema_20261211.sh: two tiny probes of Claude Code's --json-schema (structured output).
# Purpose: (1) does a schema that declares JSON Schema 2019-09 get refused at startup (the Agent SDK docs say its
#   validator is draft-07); (2) does a 50-field schema (30 optional, 20 nullable) run, i.e. are the Claude API's
#   strict structured-output limits (24 optional, 16 union-type parameters per request) applied by the CLI.
# Inputs: $1 an empty working directory outside every checkout. Invented prompt; no tools; no MCP servers.
# Outputs: $1/run1/, $1/run2/ (schema, stdout+stderr, exit code).
# Cost: run 2 makes a model call through Claude Code (run 1 is refused before any call). Each run of this
#   script needs the owner's yes; the run of 2026-12-11 had it.
# Serves: PR 6836 (structured-outputs investigation note); review issues 6837-6858. Written 2026-12-11.
# Shell options: set -u without -e on purpose - run 1 is expected to exit non-zero, and its exit code is recorded.
# Requires claude and python3 on PATH; each run directory also records claude --version.
set -u
D=$1
mkdir -p "$D/run1" "$D/run2"
cat > "$D/run1/schema.json" <<'JSON'
{"$schema":"https://json-schema.org/draft/2019-09/schema","type":"object","properties":{"name":{"type":"string"}},"required":["name"],"additionalProperties":false}
JSON
python3 - "$D/run2/schema.json" <<'PY'
import json, sys
props = {f"opt{i:02d}": {"type": "string", "description": "short invented text"} for i in range(1, 31)}
props.update({f"nul{i:02d}": {"type": ["string", "null"], "description": "short invented text or null"} for i in range(1, 21)})
s = {"$schema": "http://json-schema.org/draft-07/schema#", "type": "object", "properties": props,
     "required": [f"nul{i:02d}" for i in range(1, 21)], "additionalProperties": False}
json.dump(s, open(sys.argv[1], "w"))
PY
P='This is a test of structured output. Fill the output schema for an invented toy dataset named TOYSET, using very short invented values (two or three words each). Use no tools other than the structured output.'
for r in run1 run2; do
  claude --version > "$D/$r/claude_version.txt" 2>&1
  ( cd "$D/$r" && claude -p "$P" --output-format json --json-schema "$(cat schema.json)" --tools "" --strict-mcp-config --max-turns 4 > out.json 2> err.txt; echo $? > exit.txt )
done
for r in run1 run2; do echo "== $r exit $(cat "$D/$r/exit.txt")"; head -c 600 "$D/$r/err.txt"; echo; done
