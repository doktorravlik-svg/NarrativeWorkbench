"""Retrieval orchestration for read-only preview and opt-in generation.

Preview ranks bounded candidates. The generation path re-reads canonical
sources and revalidates branch revision, lifecycle, Source Policy and ACL in
one fresh SQLite snapshot before prompt assembly. No state is mutated.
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
from .retrieval_vector_store import (
    LocalEmbeddingProvider,
    VectorIndex,
    content_hash,
    policy_digest,
    resolve_vector_index_path,
    retrieval_layer_for,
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



def _approved_vector_documents(adapter, branch_uid: str, pov_char, participants) -> list[dict[str, Any]]:
    """Canonical sources currently authorized for vector retrieval.

    Authorization is evaluated now (ACL + current source policy) and is never
    delegated to the vector index. Ledger rows are loaded in bounded batches;
    writing sources retain the Adapter's canonical-source validator. The
    returned dicts carry transient text only; the sidecar stores hashes/vectors.
    """
    try:
        canonical = adapter._canonical_fts_rows(branch_uid)
    except Exception:
        return []

    ledger_uids = sorted({
        str(row.get("source_uid")) for row in canonical or []
        if row.get("source_kind") == "ledger" and row.get("source_uid")
    })
    ledger_by_uid: dict[str, dict[str, Any]] = {}
    ledger_query_failed = False
    for offset in range(0, len(ledger_uids), 400):
        batch = ledger_uids[offset:offset + 400]
        placeholders = ",".join("?" for _ in batch)
        try:
            rows = adapter.db.query(
                "SELECT * FROM ledger WHERE branch_uid=? AND record_uid IN (" +
                placeholders + ")",
                (branch_uid, *batch))
        except Exception:
            ledger_query_failed = True
            break
        for row in rows:
            item = dict(row)
            ledger_by_uid[str(item.get("record_uid") or "")] = item

    # W5 policy metadata is prefetched in bounded per-kind batches. It contains
    # no body text. A failed query invalidates the whole W5 set for this pass.
    w5_kinds = ("scene_draft", "chapter_draft", "freeform_draft", "scene_note")
    w5_uids = {
        kind: sorted({str(row.get("source_uid")) for row in canonical or []
                      if row.get("source_kind") == kind and row.get("source_uid")})
        for kind in w5_kinds
    }
    policy_by_key: dict[tuple[str, str], dict[str, Any]] = {}
    policy_query_failed = False
    for kind, source_uids in w5_uids.items():
        for offset in range(0, len(source_uids), 400):
            batch = source_uids[offset:offset + 400]
            placeholders = ",".join("?" for _ in batch)
            try:
                rows = adapter.db.query(
                    "SELECT source_kind,source_uid,visibility,epistemic_role,known_by,"
                    "source_hash,policy_revision FROM writing_source_policies "
                    "WHERE branch_uid=? AND source_kind=? AND source_uid IN (" +
                    placeholders + ")",
                    (branch_uid, kind, *batch))
            except Exception:
                policy_query_failed = True
                break
            for policy_row in rows:
                item = dict(policy_row)
                policy_by_key[(str(item.get("source_kind") or kind),
                               str(item.get("source_uid") or ""))] = item
        if policy_query_failed:
            break

    docs: list[dict[str, Any]] = []
    for row in canonical or []:
        kind = row.get("source_kind")
        uid = row.get("source_uid")
        if not kind or not uid:
            continue
        if kind == "ledger":
            if ledger_query_failed:
                continue
            rec = ledger_by_uid.get(str(uid))
            if rec is None:
                continue
            layer = retrieval_layer_for("ledger", rec.get("rec_type"), rec.get("epistemic_role"))
            # L3 Canon is deterministic structural context; only L4 knowledge
            # enters the vector channel.
            if layer != "L4":
                continue
            if rec.get("lifecycle_state") != "active" or rec.get("assertion_status") != "active":
                continue
            try:
                ok, _ = adapter.acl.can_inject(rec, pov_char, participants)
            except Exception:
                ok = False
            if not ok or not adapter.acl.can_narrate(rec, pov_char):
                continue
            text = rec.get("now_value")
            policy = {
                "visibility": rec.get("visibility"),
                "epistemic_role": rec.get("epistemic_role"),
                "known_by": rec.get("known_by"),
                "record_version": rec.get("record_version"),
                "assertion_status": rec.get("assertion_status"),
            }
        else:
            layer = retrieval_layer_for(kind)
            if layer != "W5" or policy_query_failed:
                continue
            policy = policy_by_key.get((str(kind), str(uid)))
            if policy is None:
                continue
            # Cheap metadata-only ACL prefilter. This is not authorization:
            # canonical source/hash/status/parent checks still run below.
            if (policy.get("visibility") != "character"
                    or policy.get("epistemic_role") not in
                    ("unspecified", "world_fact", "character_belief", "rumor")
                    or policy.get("epistemic_role") == "author_knowledge"):
                continue
            try:
                known = json.loads(policy.get("known_by") or "[]")
                if (not isinstance(known, list)
                        or any(not isinstance(x, str) or not x.strip() for x in known)
                        or len(set(known)) != len(known)
                        or (policy.get("epistemic_role") in ("character_belief", "rumor") and not known)):
                    continue
                acl_record = dict(policy, rec_type="writing_source")
                allowed, _ = adapter.acl.can_inject(acl_record, pov_char, participants)
                if not allowed or not adapter.acl.can_narrate(acl_record, pov_char):
                    continue
            except Exception:
                continue
            try:
                canonical_row = adapter._authorized_writing_source(
                    branch_uid, kind, uid, pov_char, participants,
                    policy_override=policy)
            except Exception:
                canonical_row = None
            if canonical_row is None:
                continue
            text = canonical_row.get("body")
        if not isinstance(text, str) or not text.strip():
            continue
        docs.append({
            "source_kind": kind,
            "source_uid": uid,
            "layer": layer,
            "parent_uid": row.get("parent_uid"),
            "title": row.get("title") or "",
            "text": text,
            "content_hash": content_hash(text),
            "policy_digest": policy_digest(policy),
        })
    return docs


def _semantic_channel(adapter, branch_uid: str, query: str, *, pov_char, participants,
                      limit: int, provider=None, index=None):
    """Run the optional local vector channel over currently authorized sources.

    Raises when the provider/index is unavailable; callers must degrade
    explicitly. Returns (hits, docs_by_key).
    """
    provider = provider or LocalEmbeddingProvider()
    index = index or VectorIndex(resolve_vector_index_path())
    model_id = provider.model_id
    docs = _approved_vector_documents(adapter, branch_uid, pov_char, participants)
    eligible = {(d["source_kind"], d["source_uid"]): (d["content_hash"], d["policy_digest"])
                for d in docs}
    # Bound provider work on interactive preview/generation requests. The
    # complete eligible set is still supplied so stale unauthorized rows are
    # pruned and the index can progressively fill on subsequent requests.
    index.sync(branch_uid, model_id, docs, provider, max_encode=16)
    if not eligible:
        return [], {}
    query_vec = provider.encode([query])[0]
    hits = index.search(branch_uid, model_id, query_vec, eligible=eligible, limit=limit)
    docs_by_key = {f"{d['source_kind']}/{d['source_uid']}": d for d in docs}
    return hits, docs_by_key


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
    strict_pov: Any = True,
    vector_provider: Any = None,
    vector_index: Any = None,
) -> dict[str, Any]:
    """Read-only preview of retrieval orchestration for one branch.

    Current channels are lexical (FTS morphology/literal) and optional local
    vector (model2vec sidecar). Semantic/vector unavailability degrades
    explicitly; no silent fallback to whole-book dump.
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
    if strict_pov is None:
        strict_pov = True
    if not isinstance(strict_pov, bool):
        raise ValueError("strict_pov must be a boolean")
    effective_pov_char = pov_char if (strict_pov and isinstance(pov_char, str) and pov_char.strip()) else (None if not strict_pov else pov_char)

    q = (query or "").strip() if isinstance(query, str) else ""
    pov_used = effective_pov_char if isinstance(effective_pov_char, str) else None
    base = {
        "branch_uid": branch_uid.strip(),
        "query": q,
        "requested_mode": mode,
        "pov_char": pov_char if isinstance(pov_char, str) else None,
        "strict_pov": strict_pov,
        "limit": limit,
        "budget_tokens": budget_tokens,
        "read_only": True,
        "injected": False,
    }
    if mode == "off" or not q:
        return {**base, "effective_mode": mode if mode == "off" else "off",
                "degraded": False, "degraded_reason": None,
                "results": [], "dropped": [], "drop_reason_counts": {},
                "estimated_tokens": 0, "notes": []}

    degraded = False
    degraded_reason = None
    effective_mode = mode
    channels: list[str] = []
    vector_hits: list[dict[str, Any]] = []
    vector_docs: dict[str, dict[str, Any]] = {}

    if mode == "structured":
        return {**base, "effective_mode": "structured", "degraded": False,
                "degraded_reason": None, "results": [], "dropped": [], "drop_reason_counts": {},
                "estimated_tokens": 0,
                "notes": ["Structured L1-L5 context is built by the main context builder; this preview covers retrieval channels only."]}
    if mode in ("lexical", "auto"):
        # `auto` stays lexical by default; the local vector model is an
        # explicit opt-in (semantic/hybrid) so no model loads unexpectedly.
        channels = ["morphology"]
        effective_mode = "lexical"
    elif mode in ("semantic", "hybrid"):
        try:
            vector_hits, vector_docs = _semantic_channel(
                adapter, branch_uid.strip(), q, pov_char=pov_char,
                participants=participants, limit=limit,
                provider=vector_provider, index=vector_index)
        except Exception:
            # Explicit degraded fallback; never leak provider error text.
            vector_hits, vector_docs = [], {}
            degraded = True
            degraded_reason = "vector_store_unavailable"
            channels = ["morphology", "literal"]
            effective_mode = "lexical_degraded"
        else:
            if mode == "semantic":
                channels = ["vector"]
                effective_mode = "semantic"
            else:
                channels = ["morphology", "literal", "vector"]
                effective_mode = "hybrid"
    else:
        channels = ["morphology"]

    try:
        state_version = adapter.get_state_version(branch_uid.strip())
    except Exception as exc:
        raise ValueError("unknown branch") from exc

    scope = RetrievalScope(branch_uid.strip(), pov_used if isinstance(pov_used, str) and pov_used.strip() else "author",
                           int(state_version))
    rankings: dict[str, list[SourceRef]] = {}
    by_uid: dict[str, dict[str, Any]] = {}
    dropped: list[dict[str, Any]] = []
    seen_refs: set[str] = set()
    for channel in channels:
        refs: list[SourceRef] = []
        if channel == "vector":
            for hit in vector_hits or []:
                kind = str(hit.get("source_kind") or "")
                uid = str(hit.get("source_uid") or "")
                if not kind or not uid:
                    continue
                key = f"{kind}/{uid}"
                doc = vector_docs.get(key)
                if doc is None:
                    # Vector candidate missing from freshly authorized canonical set.
                    # No text is materialized; reason is fail-closed (policy/ACL/stale).
                    dropped.append({"uid": key, "reason": "source_policy_denied", "detail": "unauthorized_or_stale_vector_candidate", "channel": "vector"})
                    continue
                if key in seen_refs:
                    dropped.append({"uid": key, "reason": "duplicate", "detail": "cross_channel_duplicate", "channel": "vector"})
                seen_refs.add(key)
                if key not in by_uid:
                    by_uid[key] = {
                        "source_kind": kind,
                        "source_uid": uid,
                        "parent_uid": doc.get("parent_uid"),
                        "title": doc.get("title") or "",
                        "snippet": _clip(doc.get("text") or "", 240),
                        "layer": doc.get("layer"),
                    }
                try:
                    refs.append(SourceRef(key, scope.branch_uid, str(state_version)))
                except ValueError:
                    continue
            rankings[channel] = refs
            continue
        search_mode = "literal" if channel == "literal" else "morphology"
        rows = _run_channel(adapter, branch_uid.strip(), q, mode=search_mode,
                            pov_char=pov_used, participants=participants, limit=limit * 2)
        for row in rows or []:
            if not isinstance(row, dict):
                continue
            kind = str(row.get("source_kind") or "")
            uid = str(row.get("source_uid") or "")
            if not kind or not uid:
                continue
            layer = retrieval_layer_for(kind, row.get("rec_type"), row.get("epistemic_role"))
            # Keep L3 Canon in deterministic context; only L4 knowledge and
            # W5 writing-source hits belong in this supplemental retriever.
            if layer not in ("L4", "W5"):
                dropped.append({"uid": f"{kind}/{uid}", "reason": "structural_only",
                                "detail": "source_belongs_to_deterministic_context", "channel": channel})
                continue
            row = dict(row)
            row["layer"] = layer
            key = f"{kind}/{uid}"
            if key in seen_refs and key in by_uid:
                # Keep one materialized row but record duplicate source.
                dropped.append({"uid": key, "reason": "duplicate", "detail": "cross_channel_duplicate", "channel": channel})
            seen_refs.add(key)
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
                "degraded_reason": degraded_reason, "results": [], "dropped": list(dropped),
                "drop_reason_counts": {}, "estimated_tokens": 0, "notes": ["retrieval preview failed closed"]}

    cap = budget_tokens if budget_tokens is not None else 1200
    used = 0
    results = []
    for item in materialized:
        row = by_uid.get(item.ref.uid) or {}
        snippet = _clip(item.text, 240)
        cost = _est_tokens(snippet)
        kind, _, uid = item.ref.uid.partition("/")
        if used + cost > cap:
            dropped.append({"uid": item.ref.uid, "source_kind": kind, "source_uid": uid,
                            "layer": row.get("layer"),
                            "reason": "budget_dropped", "detail": f"token_cap:{cap}"})
            continue
        used += cost
        results.append({
            "uid": item.ref.uid,
            "source_kind": kind,
            "source_uid": uid,
            "parent_uid": row.get("parent_uid"),
            "title": row.get("title") or "",
            "snippet": snippet,
            "channels": list(item.channels),
            "layer": row.get("layer"),
        })
    if degraded:
        dropped.append({"reason": "degraded", "detail": degraded_reason})
    notes = []
    if degraded:
        notes.append("Semantic/vector channel is not available; lexical channels used.")
    elif "vector" in channels:
        notes.append("Vector candidates were collected from sources authorized during preview; final canonical revalidation is still required before production generation.")
    if strict_pov and isinstance(pov_used, str) and pov_used.strip():
        notes.append("Strict POV is ON: retrieval is filtered by the provided POV character and source policy/ACL.")
    elif not strict_pov:
        notes.append("Strict POV is OFF: POV character filter is not applied by preview; source policy/ACL fail-closed rules still apply.")
    reason_counts: dict[str, int] = {}
    for d in dropped:
        reason = str((d or {}).get("reason") or "unknown")
        reason_counts[reason] = reason_counts.get(reason, 0) + 1
    return {
        **base,
        "effective_mode": effective_mode,
        "degraded": degraded,
        "degraded_reason": degraded_reason,
        "results": results,
        "dropped": dropped,
        "drop_reason_counts": reason_counts,
        "estimated_tokens": used,
        "source_state_version": int(state_version),
        "notes": notes,
    }


def resolve_retrieval_settings(adapter, branch_uid: str) -> dict[str, Any]:
    """Read retrieval settings from project metadata with safe defaults."""
    defaults = {
        "mode": "off",
        "strict_pov": True,
        "budget_tokens": 1200,
        "limit": 10,
    }
    try:
        hierarchy = adapter.get_writing_hierarchy(branch_uid) or {}
    except Exception:
        return defaults
    project = hierarchy.get("project") or {}
    if not isinstance(project, dict):
        return defaults
    metadata = project.get("metadata") or {}
    if isinstance(metadata, str):
        try:
            import json as _json
            metadata = _json.loads(metadata or "{}")
        except Exception:
            metadata = {}
    if not isinstance(metadata, dict):
        return defaults
    mode = metadata.get("retrieval_mode")
    if isinstance(mode, str) and mode in MODES:
        defaults["mode"] = mode
    sp = metadata.get("retrieval_strict_pov")
    if isinstance(sp, bool):
        defaults["strict_pov"] = sp
    bt = metadata.get("retrieval_budget_tokens")
    if isinstance(bt, int) and not isinstance(bt, bool) and 0 <= bt <= 50000:
        defaults["budget_tokens"] = bt
    lim = metadata.get("retrieval_limit")
    if isinstance(lim, int) and not isinstance(lim, bool) and 1 <= lim <= 100:
        defaults["limit"] = lim
    return defaults


def build_generation_retrieval_context(
    adapter,
    *,
    branch_uid: str,
    query: str,
    generation_mode: Any = None,
    pov_char: Any = None,
    participants: Any = None,
    mode: Any = None,
    strict_pov: Any = None,
    budget_tokens: Any = None,
    limit: Any = None,
):
    """Build bounded retrieval context text for generation (opt-in via metadata).

    Returns (text, meta) or (None, meta). Fail-soft by caller.
    """
    settings = resolve_retrieval_settings(adapter, branch_uid)
    effective_mode = settings["mode"] if mode is None else mode
    meta = {
        "mode": effective_mode,
        "strict_pov": settings["strict_pov"],
        "injected": False,
        "results_count": 0,
    }
    if not isinstance(effective_mode, str) or effective_mode == "off":
        return None, meta
    q = (query or "").strip() if isinstance(query, str) else ""
    if not q:
        return None, meta
    strict = settings["strict_pov"] if strict_pov is None else bool(strict_pov)
    rp_like = str(generation_mode or "").strip().lower() in {"rp", "roleplay"}
    if rp_like:
        strict = True
    pov_for_retrieval = pov_char if strict else None
    preview = preview_retrieval(
        adapter,
        branch_uid=branch_uid,
        query=q,
        mode=effective_mode,
        pov_char=pov_for_retrieval,
        participants=participants,
        limit=settings["limit"] if limit is None else limit,
        budget_tokens=settings["budget_tokens"] if budget_tokens is None else budget_tokens,
    )
    meta.update({
        "strict_pov": strict,
        "effective_mode": preview.get("effective_mode"),
        "degraded": preview.get("degraded"),
        "degraded_reason": preview.get("degraded_reason"),
        "estimated_tokens": preview.get("estimated_tokens", 0),
        "results_count": len(preview.get("results") or []),
        "dropped": preview.get("dropped") or [],
    })
    results = preview.get("results") or []
    if not results:
        return None, meta

    # Preview rankings are advisory. Re-read every selected source from
    # canonical storage under one fresh snapshot immediately before prompt
    # assembly; never inject the preview's cached snippet directly.
    preview_version = preview.get("source_state_version")
    if type(preview_version) is not int:
        meta["final_materialization"] = "missing_preview_revision"
        meta["results_count"] = 0
        return None, meta

    fresh_results = []
    try:
        with adapter.db.read_snapshot():
            current_rows = adapter.db.query(
                "SELECT state_version FROM branches WHERE branch_uid=?",
                (branch_uid,))
            if (len(current_rows) != 1
                    or type(current_rows[0]["state_version"]) is not int
                    or current_rows[0]["state_version"] != preview_version):
                meta["final_materialization"] = "stale_branch_revision"
                meta["results_count"] = 0
                return None, meta

            for item in results:
                if not isinstance(item, dict):
                    continue
                kind = item.get("source_kind")
                uid = item.get("source_uid")
                if not isinstance(kind, str) or not isinstance(uid, str) or not uid:
                    continue
                if kind == "ledger":
                    rows = adapter.db.query(
                        "SELECT * FROM ledger WHERE branch_uid=? AND record_uid=? "
                        "AND lifecycle_state='active' AND assertion_status='active'",
                        (branch_uid, uid))
                    if len(rows) != 1:
                        continue
                    record = dict(rows[0])
                    try:
                        allowed, _ = adapter.acl.can_inject(record, pov_for_retrieval, participants)
                        allowed = bool(allowed and adapter.acl.can_narrate(record, pov_for_retrieval))
                    except Exception:
                        allowed = False
                    if not allowed:
                        continue
                    current_layer = retrieval_layer_for("ledger", record.get("rec_type"),
                                                        record.get("epistemic_role"))
                    if current_layer != "L4" or item.get("layer") != current_layer:
                        continue
                    current_text = record.get("now_value")
                else:
                    try:
                        canonical = adapter._authorized_writing_source(
                            branch_uid, kind, uid, pov_for_retrieval, participants)
                    except Exception:
                        canonical = None
                    if canonical is None:
                        continue
                    if retrieval_layer_for(kind) != "W5" or item.get("layer") != "W5":
                        continue
                    # Accepted content is not enough: verify its current parent
                    # lifecycle and accepted pointer in this same snapshot.
                    parent_uid = canonical.get("parent_uid")
                    if kind in ("scene_draft", "scene_note"):
                        states = adapter.db.query(
                            "SELECT accepted_draft_uid FROM writing_object_state "
                            "WHERE branch_uid=? AND object_type='scene' AND object_uid=? "
                            "AND lifecycle_state='active'",
                            (branch_uid, parent_uid))
                        if len(states) != 1 or (kind == "scene_draft" and states[0]["accepted_draft_uid"] != uid):
                            continue
                        placements = adapter.db.query(
                            "SELECT chapter_uid FROM writing_scene_placements "
                            "WHERE branch_uid=? AND scene_uid=? AND visibility_state='active'",
                            (branch_uid, parent_uid))
                        if len(placements) != 1:
                            continue
                        chapters = adapter.db.query(
                            "SELECT 1 FROM writing_object_state WHERE branch_uid=? "
                            "AND object_type='chapter' AND object_uid=? AND lifecycle_state='active'",
                            (branch_uid, placements[0]["chapter_uid"]))
                        if len(chapters) != 1:
                            continue
                    elif kind == "chapter_draft":
                        states = adapter.db.query(
                            "SELECT accepted_draft_uid FROM writing_object_state "
                            "WHERE branch_uid=? AND object_type='chapter' AND object_uid=? "
                            "AND lifecycle_state='active'",
                            (branch_uid, parent_uid))
                        if len(states) != 1 or states[0]["accepted_draft_uid"] != uid:
                            continue
                    elif kind == "freeform_draft":
                        states = adapter.db.query(
                            "SELECT accepted_draft_uid FROM writing_freeform_state "
                            "WHERE branch_uid=? AND document_uid=? AND lifecycle_state='active'",
                            (branch_uid, parent_uid))
                        if len(states) != 1 or states[0]["accepted_draft_uid"] != uid:
                            continue
                    current_text = canonical.get("body")
                if not isinstance(current_text, str) or not current_text.strip():
                    continue
                fresh = dict(item)
                fresh["snippet"] = _clip(current_text, 240)
                fresh_results.append(fresh)
    except Exception:
        meta["final_materialization"] = "failed_closed"
        meta["results_count"] = 0
        return None, meta

    if not fresh_results:
        meta["final_materialization"] = "no_current_authorized_sources"
        meta["results_count"] = 0
        return None, meta

    cap = settings["budget_tokens"] if budget_tokens is None else budget_tokens
    if type(cap) is not int or not 0 <= cap <= 50000:
        cap = 1200
    used = 0
    bounded_results = []
    for item in fresh_results:
        snippet = item["snippet"]
        cost = _est_tokens(snippet)
        if used + cost > cap:
            continue
        used += cost
        bounded_results.append(item)
    if not bounded_results:
        meta["final_materialization"] = "current_sources_over_budget"
        meta["results_count"] = 0
        meta["estimated_tokens"] = 0
        return None, meta

    lines = [
        "[Retrieval Context]",
        f"mode: {preview.get('effective_mode') or effective_mode}",
    ]
    if preview.get("degraded"):
        lines.append(f"degraded: {preview.get('degraded_reason') or 'true'}")
    for item in bounded_results:
        layer = item.get("layer") or ""
        lines.append(f"- [{layer}/{item.get('source_kind')}] {item.get('title') or item.get('source_uid')}: {item.get('snippet') or ''}")
    text = "\n".join(lines)
    meta["results_count"] = len(bounded_results)
    meta["estimated_tokens"] = used
    meta["final_materialization"] = "revalidated"
    meta["injected"] = True
    return text, meta
