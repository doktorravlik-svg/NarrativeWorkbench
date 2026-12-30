"""Production retrieval orchestrator (preview slice, read-only).

Wraps existing FTS/literal search channels and fuses them via the existing
fail-closed retrieval boundary. It is a dry-run preview: it does not inject
into generation and does not mutate state.
"""
from __future__ import annotations

from typing import Any

from .retrieval_boundary import (
    AuthorizedSource,
    RetrievalScope,
    SourceRef,
    fuse_authorized,
    materialize_authorized,
)

MODES = ("off", "structured", "lexical", "semantic", "hybrid", "auto")


def _est_tokens(text: str) -> int:
    return max(1, (len(text) + 3) // 4) if text else 0


def _clip(text: Any, limit: int = 240) -> str:
    value = str(text or "")
    return value if len(value) <= limit else value[: max(0, limit - 1)] + "…"


def _run_channel(adapter, branch_uid: str, query: str, *, mode: str, pov_char, participants, limit: int):
    try:
        return adapter.search_narrative(
            branch_uid, query, pov_char=pov_char, participants=participants,
            limit=limit, mode=mode)
    except Exception:
        return []


def preview_retrieval(
    adapter,
    *,
    branch_uid: str,
    query: str = "",
    mode: str = "auto",
    pov_char: Any = None,
    participants: Any = None,
    limit: int = 10,
    budget_tokens: Any = None,
) -> dict[str, Any]:
    """Read-only preview of retrieval orchestration for one branch.

    Current channels are lexical (FTS morphology) and literal (exact substring).
    Semantic/vector channel is not available; explicit degraded fallback is
    reported instead of pretending semantic search works.
    """
    if not isinstance(branch_uid, str) or not branch_uid.strip():
        raise ValueError("branch_uid is required")
    if mode not in MODES:
        raise ValueError("mode must be one of: " + ", ".join(MODES))
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100")
    if budget_tokens is not None:
        if isinstance(budget_tokens, bool) or not isinstance(budget_tokens, int) or budget_tokens < 0 or budget_tokens > 50000:
            raise ValueError("budget_tokens must be an integer between 0 and 50000")
    if pov_char is not None and not isinstance(pov_char, str):
        raise ValueError("pov_char must be text")
    if participants is not None and (not isinstance(participants, list) or any(not isinstance(x, str) for x in participants)):
        raise ValueError("participants must be a list of strings")

    q = (query or "").strip() if isinstance(query, str) else ""
    base = {
        "branch_uid": branch_uid.strip(),
        "query": q,
        "requested_mode": mode,
        "pov_char": pov_char if isinstance(pov_char, str) else None,
        "limit": limit,
        "read_only": True,
        "injected": False,
    }
    if mode == "off" or not q:
        return {**base, "effective_mode": mode if mode == "off" else "off",
                "degraded": False, "degraded_reason": None,
                "results": [], "dropped": [], "estimated_tokens": 0, "notes": []}

    degraded = False
    degraded_reason = None
    effective_mode = mode
    channels: list[str] = []

    if mode == "structured":
        return {**base, "effective_mode": "structured", "degraded": False,
                "degraded_reason": None, "results": [], "dropped": [], "estimated_tokens": 0,
                "notes": ["Structured L1-L5 context is built by the main context builder; this preview covers retrieval channels only."]}
    if mode in ("lexical", "auto"):
        channels = ["morphology"]
        effective_mode = "lexical"
    elif mode in ("semantic", "hybrid"):
        # No vector store/provider wired in production yet: explicit degraded fallback.
        channels = ["morphology", "literal"]
        effective_mode = "lexical_degraded"
        degraded = True
        degraded_reason = "vector_store_unavailable"
    else:
        channels = ["morphology"]

    try:
        state_version = adapter.get_state_version(branch_uid.strip())
    except Exception as exc:
        raise ValueError("unknown branch") from exc

    scope = RetrievalScope(branch_uid.strip(), pov_char if isinstance(pov_char, str) and pov_char.strip() else "author",
                           int(state_version))
    rankings: dict[str, list[SourceRef]] = {}
    by_uid: dict[str, dict[str, Any]] = {}
    for channel in channels:
        search_mode = "literal" if channel == "literal" else "morphology"
        rows = _run_channel(adapter, branch_uid.strip(), q, mode=search_mode,
                            pov_char=pov_char, participants=participants, limit=limit * 2)
        refs: list[SourceRef] = []
        for row in rows or []:
            if not isinstance(row, dict):
                continue
            kind = str(row.get("source_kind") or "")
            uid = str(row.get("source_uid") or "")
            if not kind or not uid:
                continue
            key = f"{kind}/{uid}"
            if key not in by_uid:
                by_uid[key] = row
            rev = str(row.get("source_revision") or state_version)
            try:
                ref = SourceRef(key, scope.branch_uid, rev)
            except ValueError:
                continue
            refs.append(ref)
        rankings[channel] = refs

    allowed = set(by_uid)

    def authorize(s, ref):
        return AuthorizedSource(ref) if ref.uid in allowed else None

    def read_current(s, ref):
        row = by_uid.get(ref.uid)
        if not isinstance(row, dict):
            return None
        return str(row.get("snippet") or "")

    try:
        candidates = fuse_authorized(scope, rankings, authorize, limit=limit)
        materialized = materialize_authorized(scope, candidates, authorize, read_current)
    except Exception:
        return {**base, "effective_mode": effective_mode, "degraded": degraded,
                "degraded_reason": degraded_reason, "results": [], "dropped": [],
                "estimated_tokens": 0, "notes": ["retrieval preview failed closed"]}

    cap = budget_tokens if budget_tokens is not None else 1200
    used = 0
    results = []
    dropped = []
    for item in materialized:
        row = by_uid.get(item.ref.uid) or {}
        snippet = _clip(item.text, 240)
        cost = _est_tokens(snippet)
        if used + cost > cap:
            dropped.append({"uid": item.ref.uid, "reason": "budget_dropped"})
            continue
        used += cost
        kind, _, uid = item.ref.uid.partition("/")
        results.append({
            "uid": item.ref.uid,
            "source_kind": kind,
            "source_uid": uid,
            "parent_uid": row.get("parent_uid"),
            "title": row.get("title") or "",
            "snippet": snippet,
            "channels": list(item.channels),
        })
    if degraded:
        dropped.append({"reason": "degraded", "detail": degraded_reason})
    return {
        **base,
        "effective_mode": effective_mode,
        "degraded": degraded,
        "degraded_reason": degraded_reason,
        "results": results,
        "dropped": dropped,
        "estimated_tokens": used,
        "notes": ["Semantic/vector channel is not available; lexical channels used." ] if degraded else [],
    }
