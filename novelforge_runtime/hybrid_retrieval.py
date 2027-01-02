"""Pure hybrid retrieval fusion. Storage and ACL remain the caller's responsibility."""
from dataclasses import dataclass
from typing import Iterable, Mapping

@dataclass(frozen=True)
class Candidate:
    uid: str
    score: float
    channels: tuple[str, ...]

def reciprocal_rank_fusion(
    rankings: Mapping[str, Iterable[str]],
    eligible_ids: set[str],
    *, limit: int = 20, rank_constant: int = 60,
) -> list[Candidate]:
    """Fuse already scoped rankings; never treat retrieval as authorization.

    Ranks are recomputed after filtering to avoid unauthorized documents affecting
    visible scores. Each document contributes at most once per channel.
    """
    if limit < 0 or rank_constant <= 0:
        raise ValueError("invalid fusion parameters")
    scores: dict[str, float] = {}
    sources: dict[str, list[str]] = {}
    for channel in sorted(rankings):
        seen: set[str] = set()
        rank = 0
        for uid in rankings[channel]:
            if uid not in eligible_ids or uid in seen:
                continue
            seen.add(uid)
            rank += 1
            scores[uid] = scores.get(uid, 0.0) + 1.0 / (rank_constant + rank)
            sources.setdefault(uid, []).append(channel)
    return [Candidate(uid, scores[uid], tuple(sources[uid]))
            for uid in sorted(scores, key=lambda uid: (-scores[uid], uid))[:limit]]
