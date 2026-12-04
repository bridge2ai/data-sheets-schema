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

Only identifiers are kept; no names or definitions. Media types ignore case, so each is listed as registered and in lower case. The MeSH data come from the U.S. National Library of Medicine (MeSH 2026), which has not endorsed this project.

Check that a set still covers the schema before a run selects it:

```bash
d4d terms preflight --profile bridge2ai \
  --policy data/term_authorities/2026-12-04/policy-bridge2ai.json \
  --policy-sha256 c4228bc0964112d44c5d3f711388aa8476a1ab58b55af376a5bc0d902b82aa4b
```

## Limits

- Media types ignore case, but the check does not. Each type is found as registered or in lower case; any other mix of capitals, such as `TEXT/CSV`, reads as unknown.
- A term is matched only in the identifier forms the schema declares. Another address for the same term, such as a MeSH browser page, is refused.
- A list is as old as its release. A term published later reads as unknown, so build a new set before a new series of datasheets.
- MeSH: supplementary records added after 9 January 2026 are missing. The yearly release leaves retired records out, so they read as unknown, not as retired.
- NCI Thesaurus: concepts the publisher marks obsolete but not retired (3,179) stay valid.
- A listed term can still be the wrong one for a dataset. The check does not judge that.

## Building a new set

```bash
scripts/adhoc/download_term_sources_20261204.sh DOWNLOADS
python scripts/adhoc/build_term_authorities_20261204.py --downloads DOWNLOADS \
  --output data/term_authorities/<date> --profile bridge2ai --profile neutral
```

The addresses of the MeSH and NCI Thesaurus files name their release, so update them in the download script first. The build stops when a release does not look as expected, and the same files always give the same lists.
