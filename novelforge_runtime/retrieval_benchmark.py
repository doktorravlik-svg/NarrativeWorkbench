"""Offline retrieval evaluation; no model or storage dependency."""
from dataclasses import dataclass
from math import log2
from typing import Mapping, Sequence


@dataclass(frozen=True)
class EvaluationQuery:
    uid: str
    relevant: Mapping[str, int]
    authorized: frozenset[str]
    category: str | None = None


@dataclass(frozen=True)
class Metrics:
    queries: int
    recall: float
    mrr: float
    ndcg: float
    leakage: int
    k: int


def evaluate(queries: Sequence[EvaluationQuery],
             rankings: Mapping[str, Sequence[str]], *, k: int = 10) -> Metrics:
    if isinstance(k, bool) or not isinstance(k, int) or k < 1 or not queries:
        raise ValueError("positive k and nonempty queries required")
    ids = [q.uid for q in queries]
    if len(set(ids)) != len(ids) or set(rankings) != set(ids):
        raise ValueError("ranking keys must match unique query ids")
    recall = mrr = ndcg = 0.0
    leakage = 0
    for q in queries:
        if any(not isinstance(g, int) or isinstance(g, bool) or not 1 <= g <= 5
               for g in q.relevant.values()):
            raise ValueError("relevance grades must be integers from 1 to 5")
        if not set(q.relevant) <= q.authorized:
            raise ValueError("ground truth must be authorized")
        seen = set()
        ranked = []
        for uid in rankings[q.uid]:
            if uid not in seen:
                ranked.append(uid)
                seen.add(uid)
        # Audit the entire returned list, not merely the scored prefix.
        leakage += sum(uid not in q.authorized for uid in ranked)
        top = ranked[:k]
        hits = [i for i, uid in enumerate(top, 1) if uid in q.relevant]
        recall += len(hits) / len(q.relevant) if q.relevant else 0.0
        mrr += 1 / hits[0] if hits else 0.0
        dcg = sum((2 ** q.relevant.get(uid, 0) - 1) / log2(i + 1)
                  for i, uid in enumerate(top, 1))
        ideal = sorted(q.relevant.values(), reverse=True)[:k]
        idcg = sum((2 ** grade - 1) / log2(i + 1)
                   for i, grade in enumerate(ideal, 1))
        ndcg += dcg / idcg if idcg else 0.0
    n = len(queries)
    return Metrics(n, recall / n, mrr / n, ndcg / n, leakage, k)


def evaluate_by_category(queries: Sequence[EvaluationQuery],
                         rankings: Mapping[str, Sequence[str]], *, k: int = 10) -> dict[str, Metrics]:
    """Evaluate every query category separately (deterministic key order)."""
    if not queries:
        raise ValueError("nonempty queries required")
    groups: dict[str, list[EvaluationQuery]] = {}
    for q in queries:
        label = q.category.strip() if isinstance(q.category, str) and q.category.strip() else "uncategorized"
        groups.setdefault(label, []).append(q)
    report: dict[str, Metrics] = {}
    for label in sorted(groups):
        group = groups[label]
        sub_rankings = {q.uid: rankings[q.uid] for q in group}
        report[label] = evaluate(group, sub_rankings, k=k)
    return report
