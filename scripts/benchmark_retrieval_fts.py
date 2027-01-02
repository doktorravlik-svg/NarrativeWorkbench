"""Run isolated FTS5 against a synthetic benchmark corpus."""
import argparse
import json
import sqlite3
import time
from dataclasses import asdict
from pathlib import Path
from novelforge_runtime.retrieval_fts_baseline import SQLiteFTSBaseline
from novelforge_runtime.retrieval_benchmark import EvaluationQuery, evaluate


def main():
    p = argparse.ArgumentParser()
    p.add_argument("input", type=Path)
    p.add_argument("--k", type=int, default=10)
    args = p.parse_args()
    data = json.loads(args.input.read_text(encoding="utf-8"))
    if data.get("synthetic") is not True:
        raise ValueError("this smoke runner accepts synthetic corpora only")
    start = time.perf_counter()
    with SQLiteFTSBaseline(data["documents"]) as engine:
        build_ms = (time.perf_counter() - start) * 1000
        rankings = {}
        queries = []
        start = time.perf_counter()
        for q in data["queries"]:
            scope = frozenset(q["authorized"])
            rankings[q["id"]] = engine.search(q["text"], scope, limit=args.k)
            queries.append(EvaluationQuery(q["id"], q["relevant"], scope))
        query_ms = (time.perf_counter() - start) * 1000
    result = {"metrics": asdict(evaluate(queries, rankings, k=args.k)),
              "build_ms": build_ms, "query_ms": query_ms,
              "sqlite": sqlite3.sqlite_version, "synthetic": True}
    print(json.dumps(result, indent=2))
    return int(result["metrics"]["leakage"] != 0)


if __name__ == "__main__":
    raise SystemExit(main())
