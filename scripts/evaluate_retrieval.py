"""Evaluate precomputed retrieval rankings; does not load models or contact the network."""
import argparse
import json
from dataclasses import asdict
from pathlib import Path
from novelforge_runtime.retrieval_benchmark import (
    EvaluationQuery, evaluate, evaluate_by_category,
)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("input", type=Path)
    parser.add_argument("--k", type=int, default=10)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    data = json.loads(args.input.read_text(encoding="utf-8"))
    queries = [EvaluationQuery(q["id"], q["relevant"], frozenset(q["authorized"]),
                               category=q.get("category"))
               for q in data["queries"]]
    report = {name: asdict(evaluate(queries, rankings, k=args.k))
              for name, rankings in sorted(data["rankings"].items())}
    if any(q.category for q in queries):
        for name, rankings in sorted(data["rankings"].items()):
            report[name + "_by_category"] = {
                label: asdict(m) for label, m in
                evaluate_by_category(queries, rankings, k=args.k).items()}
    leaked = any(report[name]["leakage"] for name in data["rankings"])
    output = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(output, encoding="utf-8")
    print(output, end="")
    return int(leaked)


if __name__ == "__main__":
    raise SystemExit(main())
