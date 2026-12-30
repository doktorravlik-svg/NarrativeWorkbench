"""Explicit offline four-channel benchmark; no production database access."""
import argparse
import hashlib
import json
import platform
import sqlite3
import time
from dataclasses import asdict
from math import ceil, isfinite
from pathlib import Path

from novelforge_runtime.hybrid_retrieval import reciprocal_rank_fusion
from novelforge_runtime.retrieval_benchmark import (
    EvaluationQuery, evaluate, evaluate_by_category,
)
from novelforge_runtime.retrieval_fts_baseline import SQLiteFTSBaseline
from novelforge_runtime.retrieval_model_ranker import OfflineModelRanker, BLINK_REPO, SHIMMER_REPO
from novelforge_runtime.retrieval_model_verify import verify_model


def validate_corpus(data):
    if data.get("synthetic") is not True:
        raise ValueError("experimental runner accepts synthetic corpus only")
    docs = data["documents"]
    ids = set(docs)
    if not ids or not data["queries"]:
        raise ValueError("empty corpus or query set")
    if any(not isinstance(uid, str) or not uid or not isinstance(body, str) for uid, body in docs.items()):
        raise ValueError("invalid document identity or body")
    seen = set()
    for q in data["queries"]:
        if (not isinstance(q["id"], str) or not q["id"] or not isinstance(q["text"], str)
                or not isinstance(q["authorized"], list) or len(set(q["authorized"])) != len(q["authorized"])
                or q["id"] in seen or not set(q["authorized"]) <= ids):
            raise ValueError("duplicate query or unknown authorized document")
        if (not isinstance(q["relevant"], dict) or not set(q["relevant"]) <= set(q["authorized"])
                or any(type(g) is not int or not 1 <= g <= 5 for g in q["relevant"].values())):
            raise ValueError("invalid relevance or unauthorized ground truth")
        if "category" in q and (not isinstance(q["category"], str) or not q["category"].strip()):
            raise ValueError("category must be a nonempty string")
        seen.add(q["id"])
    return docs


def latency_summary(samples):
    if not samples or any(not isfinite(v) or v < 0 for v in samples):
        raise ValueError("finite nonnegative latency samples required")
    ordered = sorted(samples)
    return {"samples": len(ordered), "p50_ms": ordered[ceil(.50 * len(ordered)) - 1],
            "p95_ms": ordered[ceil(.95 * len(ordered)) - 1]}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("input", type=Path)
    p.add_argument("--models", type=Path, default=Path("models"))
    p.add_argument("--k", type=int, default=10)
    p.add_argument("--output", type=Path)
    args = p.parse_args()
    if args.k <= 0:
        p.error("--k must be positive")
    data = json.loads(args.input.read_text(encoding="utf-8"))
    docs = validate_corpus(data)
    revisions = {name: verify_model(args.models / folder, repo)["revision"]
                 for name, folder, repo in (("blink", "blink-int8", BLINK_REPO),
                                            ("shimmer", "shimmer", SHIMMER_REPO))}
    start = time.perf_counter()
    models = OfflineModelRanker.from_verified(docs, args.models)
    model_build_ms = (time.perf_counter() - start) * 1000
    channels = ("fts", "blink", "shimmer", "rrf")
    rankings = {c: {} for c in channels}
    timings = {c: [] for c in channels}
    queries = []
    start = time.perf_counter()
    with SQLiteFTSBaseline(docs) as fts:
        fts_build_ms = (time.perf_counter() - start) * 1000
        for q in data["queries"]:
            scope = set(q["authorized"])
            queries.append(EvaluationQuery(q["id"], q["relevant"], frozenset(scope),
                                           category=q.get("category")))
            start = time.perf_counter()
            fts_ids = fts.search(q["text"], scope, limit=args.k)
            timings["fts"].append((time.perf_counter() - start) * 1000)
            start = time.perf_counter()
            result, model_times = models.search_timed(q["text"], scope, limit=args.k)
            for channel, elapsed in model_times.items():
                timings[channel].append(elapsed)
            rankings["fts"][q["id"]] = fts_ids
            for channel in ("blink", "shimmer"):
                rankings[channel][q["id"]] = result[channel]
            start = time.perf_counter()
            fused = reciprocal_rank_fusion({"fts": fts_ids, **result}, scope, limit=args.k)
            timings["rrf"].append((time.perf_counter() - start) * 1000)
            rankings["rrf"][q["id"]] = [c.uid for c in fused]
    output = {"synthetic": True, "sqlite": sqlite3.sqlite_version,
              "python": platform.python_version(), "platform": platform.platform(),
              "model_revisions": revisions,
              "corpus_sha256": hashlib.sha256(args.input.read_bytes()).hexdigest(),
              "build_ms": {"fts": fts_build_ms, "models_combined": model_build_ms},
              "latency_ms": timings,
              "latency_summary": {c: latency_summary(values) for c, values in timings.items()},
              "metrics": {c: asdict(evaluate(queries, rankings[c], k=args.k)) for c in channels},
              "metrics_by_category": {
                  c: {label: asdict(m) for label, m in
                      evaluate_by_category(queries, rankings[c], k=args.k).items()}
                  for c in channels}}
    text = json.dumps(output, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.write_text(text, encoding="utf-8")
    print(text, end="")
    return int(any(v["leakage"] for v in output["metrics"].values()))


if __name__ == "__main__":
    raise SystemExit(main())
