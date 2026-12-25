# rag-chunk-diff

Compare retrieval before and after changing chunk size, overlap, or boundaries.
Score against source-text spans rather than chunk IDs, which may change when
an index is rebuilt.

Status: early development. Tested against a small synthetic fixture; no
production retrieval performance claims.

## Quick start

Python 3.10+. No third-party dependencies, API keys, or model downloads.

```sh
python -m unittest discover -s tests -v
mkdir -p runs
python chunkdiff.py \
  --sources examples/sources.json \
  --gold examples/gold.json \
  --baseline examples/baseline.json \
  --candidate examples/candidate.json \
  -k 2 --out runs/report.json
```

The included example intentionally fails the gate. Actual output from the
synthetic fixture:

```text
query_id           baseline  candidate  delta    result
"cache"              100.0%    100.0%   +0.0%  PASS
"queue"              100.0%     58.1%  -41.9%  FAIL
```

The cache evidence survives splitting into two overlapping chunks. The queue
evidence is only partially retrieved. These results are fixture calculations,
not numbers from a real retriever or corpus.

## Inputs

Four JSON objects, keyed by stable document ID (sources) or stable query ID
(gold and runs). See the example files for complete valid inputs.

- Sources: each document has SHA-256 of its exact UTF-8 text and length in
  Unicode code points.
- Gold: one or more disjoint relevant evidence spans per query.
- Baseline and candidate: ranked lists of retrieved spans for each query,
  in the order returned by the retriever. Empty lists are valid.
- Each span contains `doc`, `sha256`, `start`, and `end`. Start is inclusive,
  end exclusive; offsets are Python string indices into the same original
  canonical source text, not byte offsets, token offsets or normalized text.

Store the source revision and offsets at ingestion and carry them through
retrieval. Export the ranked lists from your own retriever, then run the
comparison. The tool checks declared revision hashes for agreement, but does
not fetch or independently verify source documents. Hash your original text
when building the export. Do not assign offsets by fuzzy matching generated
or normalized text.

## Metric and gate

For each query, take the first k results and merge overlapping intervals
within each source. Intersect that union with gold evidence.

Coverage = covered gold characters / total gold characters.

Report per-query coverage, fully covered gold spans, retrieved characters
including overlap, unique retrieved characters, and individual gold spans
whose covered-character count fell. Coverage is character-weighted within a
query; the reported overall mean weights queries equally.

The gate fails when any query's coverage drop exceeds `--max-drop` (a
fraction, default 0). It is not a statistical significance test and does not
gate latency, answer quality, retrieval precision or every individual evidence
span. The report retains per-span losses even if overall query coverage is
unchanged. The output path must not already exist.

Exit codes: 0 pass, 1 gate failure (report still written), 2 invalid input or
output error. The test workflow checks these semantics offline.

## Why not compare chunk IDs?

A source passage can be covered by two smaller adjacent chunks or one larger
chunk. Both may preserve the same evidence, even when none of the chunk IDs
match. Measuring the union of retrieved source intervals avoids penalizing
that change solely because of new identifiers.

## Limitations

- Requires exact offsets into stable source versions; rejects changed source
  revision and missing query IDs rather than guessing a correspondence.
- No adapters for specific frameworks yet; exports are intentionally plain JSON.
- Character coverage is not semantic relevance, token cost, a guarantee of
  faithfulness or equivalence to standard IR metrics such as nDCG.
- Gold evidence must be manually labeled and non-overlapping within a query.
- No partial credit for paraphrases or evidence from an unlabeled source.
- Fixed top-k is not a fixed token budget. Character totals show overlap and
  size trade-offs but do not measure actual model token usage.
- A production evaluation needs representative queries, labels and repeated
  retrieval exports. The synthetic example demonstrates mechanics only.

Licensed under Apache-2.0.
