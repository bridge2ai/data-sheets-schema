# Term authorities

Complete lists of the identifiers of every vocabulary the schema declares for `Instance.data_topic` and `Instance.data_substrate`. The offline term check (`docs/term-conformance-v1.md`) accepts a value from one of these vocabularies only when its list holds it and does not mark it retired.

Each dated folder is one frozen set:

- `policy-<profile>.json` names the lists for one profile and pins each by SHA-256. This is the file a run selects.
- `indices/` holds one list per vocabulary.
- `receipt.json` records the address, time, size and SHA-256 of every file the lists came from, and what was counted.

## 2026-12-04

| Vocabulary | Release | Identifiers | Retired | Terms |
|---|---|---|---|---|
| Gene Ontology | 2026-07-26 | 51,986 | 13,894 | [CC BY 4.0](http://creativecommons.org/licenses/by/4.0/) |
| MeSH | 2026 (file of 9 January 2026) | 355,256 | not marked | [NLM terms](https://www.nlm.nih.gov/databases/download/terms_and_conditions_mesh.html) |
| Experimental Factor Ontology | 3.96.0 | 18,473 | 4,935 | [Apache 2.0](http://www.apache.org/licenses/LICENSE-2.0) |
| NCI Thesaurus | 26.11e | 213,992 | 5,646 | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| EDAM Data | 1.25-20260626T1230Z | 1,496 | 546 | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0) |
| EDAM Format | 1.25-20260626T1230Z | 751 | 118 | as EDAM Data |
| IANA media types | 2026-12-02 | 2,394 (2,617 spellings) | 32 | [CC0 1.0](https://www.iana.org/help/licensing-terms) |

Only identifiers are kept; no names or definitions. Media types ignore case, so each is listed as registered and in lower case. Each list stays under the terms of its source above, not under the repository's licence. The MeSH data come from the U.S. National Library of Medicine (MeSH 2026), which has not endorsed this project.

Check that a set still covers the schema before a run selects it:

```bash
d4d terms preflight --profile bridge2ai \
  --policy data/term_authorities/2026-12-04/policy-bridge2ai.json \
  --policy-sha256 c4228bc0964112d44c5d3f711388aa8476a1ab58b55af376a5bc0d902b82aa4b
```

## Limits

- Media types ignore case, but the check does not. Each type is found as registered or in lower case; any other mix of capitals, such as `TEXT/CSV`, reads as unknown.
- A term is matched only in the identifier forms the schema declares. Another address for the same term, such as a MeSH browser page, is refused.
- A media type is matched without parameters: `mediatypes:text/csv` passes, `text/csv; charset=utf-8` does not.
- Retired means what the release marks `owl:deprecated` (GO, EFO, NCI Thesaurus, EDAM) or the registry marks deprecated beside the name (IANA). GO alternative identifiers are retired classes in the release, so they read as retired; use the primary identifier. One EFO class, `EFO:0002302`, is labelled `obsolete_H720` and names a replacement but is not marked deprecated, so it reads as current.
- A list is as old as its release. A term published later reads as unknown, so build a new set before a new series of datasheets.
- MeSH: supplementary records added after 9 January 2026 are missing. The yearly release leaves retired records out, so they read as unknown, not as retired.
- NCI Thesaurus: concepts the publisher marks obsolete but not retired (3,179) stay valid.
- A listed term can still be the wrong one for a dataset. The check does not judge that.

## Building a new set

```bash
scripts/adhoc/download_term_sources_20261204.sh DOWNLOADS
poetry run python scripts/adhoc/build_term_authorities_20261204.py --downloads DOWNLOADS \
  --output data/term_authorities/<date> --profile bridge2ai --profile neutral
```

The builder needs Python 3.10 or later. The build stops when a release does not look as expected, and the same files always give the same lists.

The GO, EFO, EDAM and IANA addresses name no release, so a fresh download may fetch newer files: the SHA-256 in the receipt, not the address, pins the files a set came from, and those files are not kept in the repository. The download script skips files already in its directory, so fetch into a new directory. For a new set, copy both scripts to new dated names and change the MeSH and NCI Thesaurus addresses, which name their release, in the copies, so each set keeps the scripts that made it.
