# Build and audit synthetic verifier fixtures from the local interface brief, 2026-12-11.
# Inputs: existing IDs. Outputs: section 8 cases, index and workspace inventory.
import hashlib
import json
import sys
from pathlib import Path

import yaml

root = Path("out/tests/fixtures/benchmark_v2")
index = []
old = set(Path("reference/existing_case_ids.txt").read_text().split())
projects = ["ReedSpindle", "PewterPlait"]
commit = "c4" * 20


def encoded(obj):
    return yaml.safe_dump(obj, sort_keys=False, allow_unicode=False).encode()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def pin(path, data):
    return dict(path=path, sha256=sha(data), bytes=len(data))


def make_project(p):
    bundle = f"{p} sorts tiles by rim width.\n".encode()
    bp, cp = p + ".txt", p + "-chunks.yaml"
    md5 = hashlib.md5(bundle).hexdigest()
    chunk = dict(id="rim", source="tray-log", lines=[1, 1], bytes=len(bundle), sha256=sha(bundle))
    chunks = encoded(dict(bundle=bp, bundle_sha256=sha(bundle), bundle_md5=md5,
                          bundle_bytes=len(bundle), bundle_lines=1, chunk_count=1, chunks=[chunk]))
    ev = dict(source_id="tray-log", chunk_id="rim", lines=[1, 1], quote="sorts tiles by rim width")
    item = dict(id="rim-1", origin="source_first", split="held_out", disposition="supported_structured",
                operational_status="current", fact_summary="Tiles are sorted by rim width.",
                rationale="The tray log names the sorting criterion.", referent_scope="tile collection",
                required_qualifiers=[], allowed_structured_slots=["sorting"], acceptable_prose_slots=[],
                evidence=[ev], historical_transition=None, historical_slot=None,
                match_spec=dict(any_terms_all_groups=[["rim width"]]), notes="Tray entry.")
    items = dict(benchmark_version=2, project=p, schema_version="1.0", pinned_authority_commit=commit,
                 bundle=dict(**pin(bp, bundle), md5=md5, lines=1),
                 chunk_manifest=dict(path=cp, sha256=sha(chunks), chunk_count=1),
                 items=[item], referent=dict(label=p), notes="Tile ledger.")
    sweep = dict(sweep_version=1, project=p, chunk_manifest=dict(path=cp, sha256=sha(chunks)),
                 chunks=[dict(chunk_id="rim", items=["rim-1"])], notes="Tray checked.")
    return items, sweep, {bp: bundle, cp: chunks}


def trap(item):
    item.update(origin="negative_trap", disposition="must_omit_inference", allowed_structured_slots=[],
                fact_summary="Rim sorting does not establish tile color.", rationale="The log only describes rims.",
                trap_spec=dict(forbid_terms_in_slot=dict(sorting=["amber"])))
    item.pop("match_spec")


def run(key, description, code="", *, manifest=False, two=False, ambiguity=None):
    cid = "reed-" + key
    assert cid not in old and cid not in [r[0] for r in index]
    if "canary" in sys.argv and index:
        return
    schema = encoded(dict(name="tile-ledger", default_range="string", types=dict(string=dict(base="str")),
                          classes=dict(Dataset=dict(attributes=dict(sorting=dict(range="string"))))))
    files = {"schema.yaml": schema}
    registry = dict(pinned_authority_commit=commit, schema_version="1.0",
                    schema=dict(path="schema.yaml", sha256="auto", bytes="auto"), projects={})
    names = projects if two else projects[:1]
    m = dict(split_manifest_version=2, benchmark_version=2, pinned_authority_commit=commit,
             projects=names, authorities=dict(schema=pin("schema.yaml", schema), projects={}), files=[])
    case = dict(case_version=1, description=description, mode="manifest" if manifest else "items", registry=registry)
    for p in names:
        top, sweep, authorities = make_project(p)
        files.update(authorities)
        pins = {role: pin(path, data) for role, (path, data) in zip(("bundle", "chunk_manifest"), authorities.items())}
        m["authorities"]["projects"][p] = pins
        registry["projects"][p] = {r: dict(path=v["path"], bytes="auto", sha256="auto") for r, v in pins.items()}
        i = top["items"][0]
        s = sweep["chunks"][0]
        if key.startswith(("trap-", "empty-", "optional-match")):
            trap(i)
        if key.startswith("empty-"):
            i.update(evidence=[], schema_evidence=["Dataset.sorting"], referent_scope="datasheet_metadata")
            s.pop("items")
            s["no_items"] = "The item describes the schema."
        if key == "empty-scope": i["referent_scope"] = "tile collection"
        if key == "empty-schema": i["schema_evidence"] = []
        if key == "top-extra": top["ledger"] = True
        if key == "top-missing": del top["items"]
        if key == "item-extra": i["ledger"] = True
        if key == "item-missing": del i["rationale"]
        if key == "version-float": top["benchmark_version"] = 2.0
        if key == "version-other": top["benchmark_version"] = 3
        if key == "project-mismatch": top["project"] = sweep["project"] = "CopperPleat"
        if key == "commit": top["pinned_authority_commit"] = "d1" * 20
        if key == "pin-bool": top["bundle"]["lines"] = True
        if key == "span-bool": i["evidence"][0]["lines"][0] = True
        if key.startswith("id-"):
            i["id"] += "\n"
            s["items"] = [i["id"]]
            if key == "id-unlisted":
                s.clear()
                s.update(chunk_id="rim", no_items="No tray entry selected.")
        if key == "referent-list": top["referent"] = []
        if key == "top-notes": top["notes"] = False
        if key == "item-notes": i["notes"] = {}
        if key == "sweep-notes": sweep["notes"] = []
        if key == "sweep-project": sweep["project"] = 17
        if key == "sweep-other": sweep["project"] = "CopperPleat"
        if key == "equal-numbers": top["project"] = sweep["project"] = 17
        if key == "two-continue" and p == names[1]: sweep["notes"] = []
        if key.startswith("reason-"):
            top["items"] = []
            s.pop("items")
            s["no_items"] = "Tray" + ("\x85" if key == "reason-nel" else " ") + "closed."
        if key.startswith("omission-"):
            s["omissions"] = [dict(fact="Rim color", reason="No color recorded.")]
            if key == "omission-fact": s["omissions"][0]["fact"] += "\u2029Amber"
            if key == "omission-reason": s["omissions"][0]["reason"] += "\vCheck"
        if key.startswith("trap-scalar-"):
            value = {"null": None, "date": yaml.safe_load("2032-08-04"),
                     "timestamp": yaml.safe_load("2032-08-04T07:00:00Z"), "binary": b"rim",
                     "collection": ["rim"]}[key.removeprefix("trap-scalar-")]
            i["trap_spec"] = dict(forbid_slot_values=dict(sorting=[value]))
        if key == "trap-control":
            i["trap_spec"] = dict(forbid_slot_values=dict(sorting=["2032-08-04", 3, 1.5, False]),
                                  forbid_nested_key_populated=[], forbid_terms_in_nested_key={},
                                  forbid_route_only_distribution_format=False)
        if key == "trap-flag": i["trap_spec"] = dict(forbid_route_only_distribution_format=True)
        if key == "trap-ineffective": i["trap_spec"] = dict(forbid_slot_populated=[], forbid_route_only_distribution_format=False)
        if key == "trap-bad-flag": i["trap_spec"]["forbid_route_only_distribution_format"] = 1
        if key == "trap-path-list": i["trap_spec"]["forbid_slot_populated"] = "sorting"
        if key == "trap-terms": i["trap_spec"] = dict(forbid_terms_in_slot=dict(sorting=[""]))
        if key == "trap-values": i["trap_spec"] = dict(forbid_slot_values=dict(sorting=[]))
        if key == "trap-extra": i["trap_spec"]["rim_rule"] = True
        if key.startswith("optional-match"):
            i["match_spec"] = {"optional-match-null": None, "optional-match-valid": dict(any_terms_all_groups=[["amber"]]),
                               "optional-match-invalid": dict(any_terms_all_groups=[[]])}[key]
        if key.startswith("optional-trap"):
            i["trap_spec"] = {"optional-trap-null": None, "optional-trap-valid": dict(forbid_slot_populated=["sorting"]),
                              "optional-trap-invalid": dict(forbid_route_only_distribution_format=False)}[key]
        ip, sp = p + "-items.yaml", p + "-sweep.yaml"
        ib, sb = encoded(top), encoded(sweep)
        if key == "yaml-bom": ib = b"\xef\xbb\xbf" + ib
        if key == "utf8-invalid": sb += b"#\xff\n"
        if key == "long-integer": ib = ib.replace(b"operational_status: current", b"operational_status: 0x1" + b"0"*3600)
        if key.startswith("dup-") or key.startswith("merge-"):
            extra = {"dup-literal": "{rim: 1, rim: 1}", "dup-equal": "{true: brass, 1: copper}",
                     "dup-merge": "{<<: {x: 1}, <<: {y: 2}}", "merge-override": "{x: 3, <<: {x: 2}}",
                     "merge-sequence": "{<<: [{x: 1}, {x: 2}]}"}[key]
            ib = ib.replace(b"referent:\n", b"referent:\n  nested: " + extra.encode() + b"\n")
        files.update({ip: ib, sp: sb})
        if not manifest:
            arg = {"path-dot": "./", "path-parent": "spare/../", "path-empty": "spare//",
                   "path-backslash": "spare\\", "path-absolute": "/"}.get(key, "")
            case.update(project=p, items=arg+ip, sweep=sp)
        for role, path in [("items", ip), ("sweep", sp)]:
            row = dict(project=p, split="held_out", role=role, file=path, bytes=len(files[path]), sha256=sha(files[path]))
            if role == "items": row["item_count"] = len(top.get("items", [])) + int(key in ("two-count", "two-continue") and p==names[0])
            m["files"].append(row)
    if manifest:
        if key == "row-dot": m["files"][0]["file"] = "./" + m["files"][0]["file"]
        if key == "row-scalar": m["files"].append("tray")
        if key == "row-destination":
            m["files"][0]["file"] = "skipped/.././/diagnostics.tsv"
            files["diagnostics.tsv"] = b""
        mb = json.dumps(m, indent=2).encode() + b"\n"
        if key == "json-bom": mb = b"\xef\xbb\xbf"+mb
        if key.startswith("json-token-"):
            token = {"nan": b"NaN", "positive": b"Infinity", "negative": b"-Infinity"}[key.split("-")[-1]]
            mb = mb.replace(b'"benchmark_version": 2', b'"benchmark_version": '+token)
        if key == "json-duplicate": mb = mb.replace(b'"benchmark_version": 2', b'"benchmark_version": 2, "benchmark_version": 2')
        case["split_manifest"] = "split.json"
        files["split.json"] = mb
    if key.startswith("dest-"):
        files["diagnostics.tsv"] = {"empty": b"", "valid": b"E_SPLIT\trim\tFirst\nE_PROJECT\ttray\tSecond\n",
            "unknown": b"E_TRAY\trim\tUnknown\n", "fields": b"E_SPLIT\trim\textra\tfield\n",
            "newline": b"E_SPLIT\trim\tMissing terminator", "control": b"E_SPLIT\trim\tBell\x07\n"}[key[5:]]
    codes = {x: 1 for x in code.split()}
    status = 2 if codes.keys() & {"E_INPUT","E_PARSE","E_OUTPUT"} else int(bool(codes))
    case.update(expected_exit=status, expected_codes=codes)
    if ambiguity: case.update(ambiguous=True, ambiguity=ambiguity)
    files["case.yaml"] = encoded(case)
    folder = root/"cases"/cid
    folder.mkdir(parents=True, exist_ok=True)
    for name, data in files.items():
        path = folder/name
        if not path.exists(): path.write_bytes(data)
        assert path.read_bytes() == data
    assert yaml.safe_load((folder/"case.yaml").read_bytes()) == case
    if status == 0:
        for p in names:
            top = yaml.safe_load(files[p+"-items.yaml"])
            sweep = yaml.safe_load(files[p+"-sweep.yaml"])
            assert len(top["items"]) == m["files"][2*names.index(p)]["item_count"]
            assert sweep["project"] == p and len(sweep["chunks"]) == 1
            if manifest:
                for row in json.loads(files["split.json"])["files"]:
                    data = files[row["file"]]
                    assert len(data) == row["bytes"] and sha(data) == row["sha256"]
    index.append((cid, status, code or "{}", description))

# Each row specifies the interface outcome independently of the serialized inputs.
rows = """
baseline | Valid linked item with integer pins, mapping referent and string notes.
top-extra E_TOP_KEY | Unknown key in the items document.
item-extra E_ITEM_KEY | Unknown key in the item mapping.
version-float E_BENCHMARK_VERSION | Floating-point 2.0 as benchmark version.
version-other E_BENCHMARK_VERSION | Integer benchmark version 3.
project-mismatch E_PROJECT | Items and sweep agree with each other but differ from the requested project.
commit E_PIN_FIELD | Well-formed commit differs from the registry.
pin-bool E_PIN_FIELD | Boolean true in place of the one-line bundle count.
span-bool E_LINES_INVALID | Boolean true as the lower endpoint of a one-line citation.
id-listed E_ID_MISSING | Trailing LF invalidates the ID even though its sweep listing matches.
id-unlisted E_ID_MISSING E_LINK_NOT_LISTED | Trailing LF invalidates the ID and its unlisted citation still counts. Both codes are required.
referent-list E_FIELD_TYPE | Sequence as document referent.
top-notes E_FIELD_TYPE | Boolean as document notes.
item-notes E_FIELD_TYPE | Mapping as item notes.
empty-control | Schema-only negative trap with metadata scope and nonempty schema evidence.
empty-scope E_EVIDENCE_EMPTY | Empty trap evidence with schema evidence but ordinary collection scope.
empty-schema E_EVIDENCE_EMPTY | Empty trap evidence with metadata scope but empty schema evidence.
trap-control | String, quoted date, integer, float and boolean forbidden values with ineffective sibling rules.
trap-flag | True route-only flag as sole effective rule.
trap-ineffective E_TRAP_SPEC | False flag and empty path list leave no effective rule.
trap-bad-flag E_TRAP_SPEC | Integer one as a flag beside an effective term rule.
trap-path-list E_TRAP_SPEC | Bare string in place of a list of paths.
trap-terms E_TRAP_SPEC | Empty term inside a nonempty term list.
trap-values E_TRAP_SPEC | Empty value list in an otherwise effective mapping.
trap-extra E_TRAP_SPEC_KEY | Unknown trap key beside a valid effective rule.
optional-match-null | Explicit null match spec on a negative trap.
optional-match-valid | Well-formed match spec on a negative trap.
optional-match-invalid E_MATCH_SPEC | Empty term group in a match spec on a negative trap.
optional-trap-null | Explicit null trap spec on an ordinary item.
optional-trap-valid | Effective trap spec on an ordinary item.
optional-trap-invalid E_TRAP_SPEC | Ineffective trap spec on an ordinary item.
yaml-bom | Items document begins with a UTF-8 BOM.
utf8-invalid E_PARSE | Invalid UTF-8 byte inside a sweep comment.
reason-nel E_SWEEP_REASON | NEXT LINE inside a no-items reason.
reason-space | Ordinary space inside a no-items reason.
omission-fact E_OMISSION_FORMAT | Paragraph separator inside an omission fact.
omission-reason E_OMISSION_FORMAT | Vertical tab inside an omission reason.
omission-control | Single-line omission fact and reason.
sweep-notes E_SWEEP_FORMAT | Sequence as sweep notes.
sweep-project E_SWEEP_PROJECT | Numeric sweep project.
sweep-other E_SWEEP_PROJECT | Different string project in the sweep.
equal-numbers E_PROJECT E_SWEEP_PROJECT | Both project fields hold the same integer. The items project differs from the argument and nonstrings fail sweep equality, so both codes are required.
dup-literal E_DUPLICATE_KEY | Nested mapping repeats a literal key with identical values.
dup-equal E_DUPLICATE_KEY | Boolean true and integer one load as equal mapping keys.
dup-merge E_DUPLICATE_KEY | Two explicit merge keys with disjoint source keys.
merge-override | Local key preceding a merge overrides an inherited key.
merge-sequence | Separate mappings in one merge sequence contribute the same key.
long-integer E_OP_STATUS | Hex integer with more than 4,300 decimal digits as operational status.
"""
for line in rows.strip().splitlines():
    spec, desc = line.split(" | ")
    key, *codes = spec.split()
    run(key, desc, " ".join(codes))
for kind in ["null", "date", "timestamp", "binary", "collection"]:
    run("trap-scalar-"+kind, f"A YAML {kind} in the forbidden scalar list.", "E_TRAP_SPEC")
for kind in ["dot", "parent", "empty", "absolute", "backslash"]:
    run("path-"+kind, f"Command-line items path with {kind} spelling.", "E_INPUT")
for kind in ["empty", "valid", "unknown", "fields", "newline", "control"]:
    desc = dict(empty="Zero-byte existing destination.", valid="Two valid existing diagnostics lines.",
                unknown="Unknown code in existing diagnostics.", fields="Four tab-separated destination fields.",
                newline="Existing diagnostic lacks final LF.", control="Existing message contains a bell.")
    run("dest-"+kind, desc[kind], "" if kind in ("empty", "valid") else "E_OUTPUT")
for key, desc, code in [
    ("two-clean", "Two registered projects with independent pins and matched rows.", ""),
    ("two-count", "Only the first project's declared item count is high.", "E_MANIFEST_COUNT"),
    ("two-continue", "A count error in the first project and invalid sweep notes in the second require both findings.", "E_MANIFEST_COUNT E_SWEEP_FORMAT"),
    ("json-bom", "UTF-8 BOM on an otherwise valid JSON manifest.", "E_PARSE"),
    ("json-duplicate", "Repeated JSON member with the same value.", "E_DUPLICATE_KEY"),
    ("row-dot", "Dot-prefixed row path resolves to the correctly hashed file.", "E_MANIFEST_PATH"),
    ("row-scalar", "Extra scalar row after a complete project row pair.", "E_MANIFEST_FORMAT"),
    ("row-destination", "An invalid row path collapses to the existing empty diagnostics destination.", "E_OUTPUT"),
]:
    run(key, desc, code, manifest=True, two=key.startswith("two-"),
        ambiguity=("The interface does not specify whether a non-mapping extra row participates in project or role accounting."
                   if key == "row-scalar" else None))
for kind in ["nan", "positive", "negative"]:
    run("json-token-"+kind, f"Bare nonfinite JSON number ({kind}) in the manifest.", "E_PARSE", manifest=True)

if "canary" not in sys.argv:
    (root/"README.md").write_text("".join(f"- `{cid}` — {desc} Exit {status}, `{codes}`.\n" for cid,status,codes,desc in index))
    inventory = Path("fixture-inventory.txt")
    paths = [Path("scripts"), Path("scripts/adhoc"), Path(__file__).relative_to(Path.cwd()),
             Path("out"), *sorted(Path("out").rglob("*")), inventory]
    inventory.write_text("".join(str(p) + ("/" if p.is_dir() else "") + "\n" for p in paths))
    print(len(index), "cases;", len(paths), "inventory entries")
