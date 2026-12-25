"""Compare retrieved source-text evidence before and after rechunking."""
import argparse
import json
import math
import sys
from pathlib import Path


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def sources_from_document(document):
    require(isinstance(document, dict) and bool(document), "sources must be nonempty object")
    sources = {}
    for doc, metadata in document.items():
        require(isinstance(doc, str) and bool(doc), "invalid document ID")
        require(isinstance(metadata, dict) and set(metadata) == {"sha256", "length"},
                f"{doc}: expected sha256 and length")
        digest, length = metadata["sha256"], metadata["length"]
        require(isinstance(digest, str) and len(digest) == 64 and
                all(c in "0123456789abcdef" for c in digest), f"{doc}: invalid SHA-256")
        require(type(length) is int and length > 0, f"{doc}: invalid length")
        sources[doc] = (digest, length)
    return sources


def span(raw, sources):
    require(isinstance(raw, dict) and set(raw) == {"doc", "sha256", "start", "end"},
            "expected doc, sha256, start, end")
    doc = raw["doc"]
    require(isinstance(doc, str) and doc in sources, f"unknown source: {doc!r}")
    digest, length = sources[doc]
    require(raw["sha256"] == digest, f"{doc}: source revision mismatch")
    start, end = raw["start"], raw["end"]
    require(type(start) is int and type(end) is int and 0 <= start < end <= length,
            f"{doc}: invalid half-open span")
    return doc, start, end


def query_map(document, sources, labels=False):
    require(isinstance(document, dict) and bool(document), "queries must be nonempty object")
    result = {}
    for query, spans in document.items():
        require(isinstance(query, str) and bool(query), "empty query ID")
        require(isinstance(spans, list) and (bool(spans) or not labels),
                f"{query}: invalid span list")
        parsed = [span(item, sources) for item in spans]
        require(len(set(parsed)) == len(parsed), f"{query}: duplicate span")
        if labels:
            ordered = sorted(parsed)
            for left, right in zip(ordered, ordered[1:]):
                require(left[0] != right[0] or left[2] <= right[1],
                        f"{query}: overlapping evidence labels")
        result[query] = parsed
    return result


def merged(intervals):
    result = []
    for start, end in sorted(intervals):
        if result and start <= result[-1][1]:
            result[-1] = result[-1][0], max(result[-1][1], end)
        else:
            result.append((start, end))
    return result


def measure(gold, chunks, k):
    selected = chunks[:k]
    by_source = {}
    for doc, start, end in selected:
        by_source.setdefault(doc, []).append((start, end))
    union = {doc: merged(intervals) for doc, intervals in by_source.items()}
    covered = []
    for doc, start, end in gold:
        chars = sum(max(0, min(end, b)-max(start, a)) for a, b in union.get(doc, []))
        covered.append(chars)
    length = sum(end-start for _, start, end in gold)
    full = sum(chars == end-start for chars, (_, start, end) in zip(covered, gold))
    return {"evidence_chars": sum(covered), "gold_chars": length,
            "coverage": sum(covered)/length, "fully_covered_spans": full,
            "gold_spans": len(gold), "retrieved_chars": sum(b-a for _, a, b in selected),
            "unique_retrieved_chars": sum(b-a for intervals in union.values() for a, b in intervals),
            "covered_by_span": covered}


def compare(sources_doc, gold_doc, baseline_doc, candidate_doc, k, tolerance):
    require(type(k) is int and k > 0, "k must be a positive integer")
    require(type(tolerance) in (int, float) and math.isfinite(tolerance)
            and 0 <= tolerance <= 1, "tolerance must be between zero and one")
    sources = sources_from_document(sources_doc)
    gold = query_map(gold_doc, sources, labels=True)
    baseline = query_map(baseline_doc, sources)
    candidate = query_map(candidate_doc, sources)
    require(set(gold) == set(baseline) == set(candidate), "query ID sets differ")
    rows = []
    for q in sorted(gold):
        b, c = measure(gold[q], baseline[q], k), measure(gold[q], candidate[q], k)
        delta = c["coverage"]-b["coverage"]
        losses = []
        for pos, (doc, start, end) in enumerate(gold[q]):
            if c["covered_by_span"][pos] < b["covered_by_span"][pos]:
                losses.append({"doc": doc, "start": start, "end": end,
                               "baseline_chars": b["covered_by_span"][pos],
                               "candidate_chars": c["covered_by_span"][pos]})
        rows.append({"query_id": q, "baseline": b, "candidate": c,
                     "coverage_delta": delta, "lost_evidence": losses,
                     "regression": delta < -tolerance - 1e-12})
    return {"schema_version": 1, "k": k, "max_per_query_coverage_drop": tolerance,
            "queries": rows, "passed": not any(r["regression"] for r in rows),
            "baseline_mean_coverage": sum(r["baseline"]["coverage"] for r in rows)/len(rows),
            "candidate_mean_coverage": sum(r["candidate"]["coverage"] for r in rows)/len(rows)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for argument in ("sources", "gold", "baseline", "candidate"):
        parser.add_argument("--"+argument, required=True)
    parser.add_argument("-k", type=int, default=5)
    parser.add_argument("--max-drop", type=float, default=0.0)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    try:
        report = compare(*(read_json(getattr(args, name)) for name in
                           ("sources", "gold", "baseline", "candidate")),
                         args.k, args.max_drop)
        with args.out.open("x", encoding="utf-8") as f:
            json.dump(report, f, indent=2, ensure_ascii=False, allow_nan=False)
            f.write("\n")
    except (ValueError, OSError) as e:
        print(f"invalid experiment: {e}", file=sys.stderr)
        return 2
    print("query_id           baseline  candidate  delta    result")
    for row in report["queries"]:
        print(f'{json.dumps(row["query_id"]):18} {row["baseline"]["coverage"]:8.1%}'
              f' {row["candidate"]["coverage"]:9.1%} {row["coverage_delta"]:+7.1%}'
              f'  {"FAIL" if row["regression"] else "PASS"}')
    print("PASS" if report["passed"] else "FAIL", "|", args.out)
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
