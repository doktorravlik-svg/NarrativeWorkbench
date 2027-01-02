"""Read-only HTTP handlers (R4o).

Covers remaining inline GET read endpoints (locales/health/token-usage and
writing/continuity/analytics/graph read routes). Route semantics are preserved;
handlers take explicit dependencies.
"""
from __future__ import annotations

from .runtime_helpers import resolve_adapter_db_path
from .token_usage import load_usage_summary, usage_path as _token_usage_path
from .web_helpers import _discover_locales


def handle_locales_get(handler) -> None:
    handler._send(200, {"ok": True, "locales": _discover_locales()})
    return

            # §6.2 prompt-preset catalog: list + resolved view + binding.

def handle_health_get(handler, adapter, runtime) -> None:
    try:
        provider_health = runtime.client.health()
        provider_status = {"ok": bool(provider_health.get("ok")), "details": provider_health}
    except Exception as exc:
        provider_status = {"ok": False, "error": str(exc)}
    provider_name = getattr(runtime.client, "provider_name", "custom")
    if provider_name == "koboldcpp" and hasattr(runtime.client, "version_info"):
        try:
            version_info = runtime.client.version_info()
        except Exception as exc:
            version_info = {"available": False, "error_type": type(exc).__name__}
        provider_status["version_info"] = version_info
    else:
        version_info = {}
    diagnostics = getattr(runtime.client, "diagnostics", None)
    if diagnostics is not None and version_info.get("available"):
        capabilities = version_info.get("capabilities") or {}
        enabled = sorted(key for key, value in capabilities.items() if value is True)
        diagnostics.record("provider_version_detected", provider=provider_name,
                            provider_version=version_info.get("version"),
                            provider_capabilities=",".join(enabled))
    diagnostic_state = diagnostics.snapshot(12) if diagnostics else {"events": []}
    # A successful read through the Adapter is the storage readiness probe.
    # Keep it independent from provider health: inference may be offline while
    # the local SQLite database remains fully usable.
    storage_status = {"kind": "sqlite", "ok": False, "status": "unavailable"}
    adapter_status = "unavailable"
    branch_count = None
    try:
        branch_count = len(adapter.list_branches())
        storage_status = {"kind": "sqlite", "ok": True, "status": "ready"}
        adapter_status = "ready"
    except Exception as exc:
        # Do not expose paths, SQL, or exception messages in the public health payload.
        storage_status["error_type"] = type(exc).__name__
    recovery_reader = getattr(adapter, "get_recovery_status", None)
    if callable(recovery_reader):
        try:
            recovery_status = recovery_reader(limit=20)
        except Exception as exc:
            recovery_status = {"available": True, "ok": False,
                               "reason": "recovery_diagnostics_error",
                               "error_type": type(exc).__name__}
    else:
        # Lightweight/legacy adapters may not expose Ledger WAL diagnostics.
        recovery_status = {"available": False, "ok": None,
                           "reason": "recovery_diagnostics_unavailable"}
    payload = {"ok": True, "adapter": adapter_status, "storage": storage_status,
        "branches": branch_count,
        "provider": {"id": provider_name, **provider_status}, "model": runtime.model,
        "profile": getattr(runtime, "profile_name", "custom"), "diagnostics": diagnostic_state,
        "adapter_recovery": recovery_status}
    # Phase 6: surface routing/language without secrets.
    payload["provider"]["system_prompt_lang"] = getattr(
        runtime, "system_prompt_lang", "en")
    if getattr(runtime, "role_provider_factory", None) is not None:
        payload["provider"]["role_routing"] = "configured"
    if provider_name == "koboldcpp": payload["koboldcpp"] = provider_status
    handler._send(200, payload)

def handle_token_usage_get(handler, adapter) -> None:
    # Phase 6 slice 9: local token-usage aggregates (read-only).
    # The journal lives next to the database; no network calls.
    db_file = resolve_adapter_db_path(adapter)
    journal = _token_usage_path(db_file) if db_file else None
    summary = (load_usage_summary(journal) if journal is not None
               else {"path": "", "entries": 0, "providers": []})
    handler._send(200, {"ok": True, "usage": summary})

def handle_plot_grid_get(handler, adapter, query) -> None:
    # Phase 8.3: branch Plot Grid aggregate (read-only).
    branch_uid = (query.get("branch_uid") or [""])[0]
    if not branch_uid:
        raise ValueError("branch_uid is required")
    handler._send(200, {"ok": True,
                     "grid": adapter.get_plot_grid(branch_uid)})

def handle_knowledge_graph_get(handler, adapter, query) -> None:
    # Phase 8.5: Ledger + known_by character knowledge graph
    # (read-only; the three-axis ACL is applied inside the
    # adapter when pov_char is given, mirroring /api/search).
    branch_uid = (query.get("branch_uid") or [""])[0]
    if not branch_uid:
        raise ValueError("branch_uid is required")
    pov_char = (query.get("pov_char") or [""])[0].strip() or None
    handler._send(200, {"ok": True,
                     "graph": adapter.get_knowledge_graph(
                         branch_uid, pov_char=pov_char)})

def handle_stats_manuscript_get(handler, adapter, query) -> None:
    # p. 304 tail: branch volume + compile gaps (read-only).
    branch_uid = (query.get("branch_uid") or [""])[0]
    if not branch_uid:
        raise ValueError("branch_uid is required")
    handler._send(200, {"ok": True,
                     "stats": adapter.get_branch_manuscript_stats(branch_uid)})

def handle_hierarchy_get(handler, adapter, query) -> None:
    branch_uid = (query.get("branch_uid") or [""])[0]
    if not branch_uid:
        raise ValueError("branch_uid is required")
    handler._send(200, {"ok": True, "hierarchy": adapter.get_writing_hierarchy(branch_uid)})

def handle_state_version_get(handler, adapter, query) -> None:
    branch_uid = (query.get("branch_uid") or [""])[0]
    if not branch_uid:
        raise ValueError("branch_uid is required")
    handler._send(200, {"ok": True, "state_version": adapter.get_state_version(branch_uid)})

def handle_documents_get(handler, adapter, query) -> None:
    branch_uid = (query.get("branch_uid") or [""])[0]
    if not branch_uid:
        raise ValueError("branch_uid is required")
    handler._send(200, {"ok": True, "documents": adapter.list_freeform_documents(branch_uid)})

def handle_drafts_get(handler, adapter, query) -> None:
    branch_uid = (query.get("branch_uid") or [""])[0]
    target_type = (query.get("target_type") or ["freeform"])[0]
    target_uid = (query.get("target_uid") or query.get("document_uid") or [""])[0]
    # Strict: UI always sends freeform/scene/chapter; anything else
    # must not fall through to list_drafts (adapter raises StorageError,
    # which _error maps to 422) — fail fast with 400 at the boundary.
    if target_type not in ("freeform", "scene", "chapter"):
        raise ValueError("target_type must be freeform, scene or chapter")
    if not branch_uid or not target_uid:
        raise ValueError("branch_uid and target_uid are required")
    version_before = adapter.get_state_version(branch_uid)
    drafts = (adapter.list_freeform_drafts(branch_uid, target_uid) if target_type == "freeform"
              else adapter.list_drafts(branch_uid, target_type, target_uid))
    version_after = adapter.get_state_version(branch_uid)
    if version_before != version_after:
        handler._send(409, {"ok": False, "error": "branch changed while loading Candidates",
                            "code": "stale_analysis"})
        return
    handler._send(200, {"ok": True, "drafts": drafts,
                        "state_version": version_after})

def handle_continuity_index_get(handler, adapter, query) -> None:
    branch_uid = (query.get("branch_uid") or [""])[0]
    if not branch_uid:
        raise ValueError("branch_uid is required")
    handler._send(200, {"ok": True, "index": adapter.get_continuity_index(branch_uid)})

def handle_continuity_locations_get(handler, adapter, query) -> None:
    branch_uid = (query.get("branch_uid") or [""])[0]
    character_uid = (query.get("character_uid") or [""])[0]
    book_uid = (query.get("book_uid") or [""])[0] or None
    if not branch_uid or not character_uid:
        raise ValueError("branch_uid and character_uid are required")
    handler._send(200, {"ok": True, "timeline": adapter.get_character_location_timeline(
        branch_uid, character_uid, book_uid=book_uid)})

def handle_continuity_events_get(handler, adapter, query) -> None:
    branch_uid = (query.get("branch_uid") or [""])[0]
    event_id = (query.get("event_id") or [""])[0] or None
    if not branch_uid:
        raise ValueError("branch_uid is required")
    handler._send(200, {"ok": True, "timeline": adapter.get_event_link_timeline(
        branch_uid, event_id=event_id)})

def handle_writing_timeline_get(handler, adapter, query) -> None:
    branch_uid = (query.get("branch_uid") or [""])[0]
    chapter_uid = (query.get("chapter_uid") or [""])[0]
    if not branch_uid or not chapter_uid:
        raise ValueError("branch_uid and chapter_uid are required")
    handler._send(200, {"ok": True, "timeline": adapter.get_scene_timeline(branch_uid, chapter_uid)})

def handle_quick_ideas_get(handler, adapter, query) -> None:
    branch_uid = (query.get("branch_uid") or [""])[0]
    if not branch_uid:
        raise ValueError("branch_uid is required")
    limit = handler._query_int(query, "limit", 200, 1, 1000)
    handler._send(200, {"ok": True, "ideas": adapter.list_quick_ideas(branch_uid, limit)})

def handle_author_notes_audit_get(handler, adapter, query) -> None:
    branch_uid = (query.get("branch_uid") or [""])[0]
    if not branch_uid:
        raise ValueError("branch_uid is required")
    limit = handler._query_int(query, "limit", 1000, 1, 5000)
    handler._send(200, {"ok": True, "audit": adapter.audit_author_notes(branch_uid, limit)})

def handle_character_arc_get(handler, adapter, query) -> None:
    branch_uid = (query.get("branch_uid") or [""])[0]
    character_uid = (query.get("character_uid") or [""])[0]
    if not branch_uid or not character_uid:
        raise ValueError("branch_uid and character_uid are required")
    handler._send(200, {"ok": True, "character_arc": adapter.get_character_arc(
        branch_uid, character_uid)})

def handle_writing_details_get(handler, adapter, query) -> None:
    branch_uid = (query.get("branch_uid") or [""])[0]
    object_type = (query.get("target_type") or [""])[0]
    target_uid = (query.get("target_uid") or [""])[0]
    # Mirror /api/impact and /api/editorial-review: fail fast with
    # 400 here instead of letting the adapter raise StorageError
    # (which _error maps to 422).
    if not branch_uid or not target_uid or object_type not in ("scene", "chapter"):
        raise ValueError("branch_uid, target_type (scene/chapter) and target_uid are required")
    handler._send(200, {"ok": True, "details": adapter.get_writing_target(
        branch_uid, object_type, target_uid)})

def handle_editorial_review_get(handler, adapter, query) -> None:
    branch_uid = (query.get("branch_uid") or [""])[0]
    object_type = (query.get("target_type") or [""])[0]
    target_uid = (query.get("target_uid") or [""])[0]
    if not branch_uid or not target_uid or object_type not in ("scene", "chapter"):
        raise ValueError("branch_uid, target_type (scene/chapter) and target_uid are required")
    handler._send(200, {"ok": True, "review": adapter.review_writing_target(
        branch_uid, object_type, target_uid)})

def handle_audit_get(handler, adapter, query) -> None:
    branch_uid = (query.get("branch_uid") or [""])[0]
    object_type = (query.get("target_type") or [""])[0]
    target_uid = (query.get("target_uid") or [""])[0]
    if not branch_uid or not target_uid or object_type not in ("scene", "chapter"):
        raise ValueError("branch_uid, target_type (scene/chapter) and target_uid are required")
    handler._send(200, {"ok": True, "audit": adapter.audit_writing_target(
        branch_uid, object_type, target_uid)})

def handle_entity_state_get(handler, adapter, query) -> None:
    # Phase 8.4: point-in-time entity state slice for a
    # contradiction receipt (read-only, ACL inside the adapter).
    # Fail fast with 400 at the HTTP boundary, like /api/audit;
    # max_seq is clamped, never untrusted SQL.
    branch_uid = (query.get("branch_uid") or [""])[0]
    entity_id = (query.get("entity_id") or [""])[0]
    if not branch_uid or not entity_id:
        raise ValueError("branch_uid and entity_id are required")
    max_seq = handler._query_int(query, "max_seq", 0, 0, 1000000000)
    pov_char = (query.get("pov_char") or [""])[0].strip() or None
    handler._send(200, {"ok": True,
                     "entity_state": adapter.get_entity_state_at_event(
                         branch_uid, entity_id, max_seq,
                         pov_char=pov_char)})

def handle_repeated_phrases_get(handler, adapter, query) -> None:
    # Phase 7 slice 2: adjacent-sentence tautology stems for the
    # editor highlight overlay. Read-only over AnalyticsMixin;
    # the stems ride a plain payload (no markdown/HTML/text is
    # ever produced from them). Fail fast with 400 at the HTTP
    # boundary, like /api/audit.
    branch_uid = (query.get("branch_uid") or [""])[0]
    object_type = (query.get("target_type") or [""])[0]
    target_uid = (query.get("target_uid") or [""])[0]
    if not branch_uid or not target_uid or object_type not in ("scene", "chapter"):
        raise ValueError("branch_uid, target_type (scene/chapter) and target_uid are required")
    min_stem_len = handler._query_int(query, "min_stem_len", 4, 1, 32)
    # Default editor audience is the author's own highlight
    # overlay; narrative audience requires an explicit POV and
    # passes the Source Policy/POV gate with a generic denial.
    audience = (query.get("audience") or ["editor"])[0]
    if audience not in ("editor", "narrative"):
        raise ValueError("audience must be editor or narrative")
    pov_char = (query.get("pov_char") or [""])[0].strip() or None
    if audience == "narrative" and not pov_char:
        raise ValueError("pov_char is required for narrative audience")
    handler._send(200, {"ok": True, "repeats": adapter.find_repeated_phrases(
        branch_uid, object_type, target_uid, min_stem_len=min_stem_len,
        audience=audience, pov_char=pov_char)})

def handle_relationships_matrix_get(handler, adapter, query) -> None:
    # Phase 4: character co-occurrence matrix + declared links (read-only).
    branch_uid = (query.get("branch_uid") or [""])[0]
    if not branch_uid:
        raise ValueError("branch_uid is required")
    index = adapter.get_continuity_index(branch_uid) or {}
    characters = index.get("characters", []) or []
    char_scenes = {}
    for ch in characters:
        uid = ch.get("id")
        scenes = set()
        for ref in (ch.get("source_refs") or []):
            su = ref.get("scene_uid")
            if su:
                scenes.add(su)
        char_scenes[uid] = scenes
    ids = [c.get("id") for c in characters if c.get("id")]
    labels = {c.get("id"): c.get("label") or c.get("id") for c in characters}
    matrix = []
    for i in range(len(ids)):
        for j in range(i + 1, len(ids)):
            a, b = ids[i], ids[j]
            co = len(char_scenes.get(a, set()) & char_scenes.get(b, set()))
            if co <= 0:
                continue
            matrix.append({"a": a, "b": b, "coOccur": co,
                           "labelA": labels.get(a, a), "labelB": labels.get(b, b)})
    matrix.sort(key=lambda m: m["coOccur"], reverse=True)
    handler._send(200, {"ok": True, "characters": characters, "matrix": matrix})

def handle_tension_curve_get(handler, adapter, query) -> None:
    # Phase 4: per-scene tension curve (read-only). Fetch beats and states in
    # bounded batches instead of issuing two SELECTs for every scene.
    branch_uid = (query.get("branch_uid") or [""])[0]
    book_uid = (query.get("book_uid") or [""])[0] or None
    if not branch_uid:
        raise ValueError("branch_uid is required")
    hierarchy = adapter.get_writing_hierarchy(branch_uid) or {}
    scenes = hierarchy.get("scenes", []) or []
    if book_uid:
        book_chapters = {chapter.get("chapter_uid") for chapter in (hierarchy.get("chapters") or [])
                         if chapter.get("book_uid") == book_uid}
        scenes = [scene for scene in scenes if scene.get("chapter_uid") in book_chapters]

    scene_uids = sorted({str(scene.get("scene_uid")) for scene in scenes if scene.get("scene_uid")})
    beats_by_scene = {}
    states_by_scene = {}
    for offset in range(0, len(scene_uids), 400):
        batch = scene_uids[offset:offset + 400]
        placeholders = ",".join("?" for _ in batch)
        beats = adapter.db.query(
            "SELECT * FROM writing_scene_beats WHERE branch_uid=? "
            "AND scene_uid IN (" + placeholders + ") AND lifecycle_state='active' "
            "ORDER BY scene_uid, beat_order, beat_uid",
            (branch_uid, *batch))
        states = adapter.db.query(
            "SELECT * FROM writing_object_state WHERE branch_uid=? "
            "AND object_type='scene' AND object_uid IN (" + placeholders + ") "
            "AND lifecycle_state='active'",
            (branch_uid, *batch))
        for beat in beats:
            beats_by_scene.setdefault(beat.get("scene_uid"), []).append(beat)
        for state in states:
            states_by_scene[state.get("object_uid")] = state

    curve = []
    for scene in scenes:
        scene_uid = scene.get("scene_uid")
        beats = beats_by_scene.get(scene_uid, [])
        state = states_by_scene.get(scene_uid)
        tension = 0
        for beat in beats:
            beat_type = (beat.get("beat_type") or "").lower()
            if beat_type in ("rising_tension", "climax", "conflict", "turn"):
                tension += 1
            if beat.get("status") == "completed":
                tension += 1
        curve.append({
            "scene_uid": scene_uid, "chapter_uid": scene.get("chapter_uid"),
            "scene_number": scene.get("scene_number"), "title": scene.get("title") or "",
            "story_time": scene.get("story_time_anchor"),
            "tension": tension, "status": (state.get("status") if state else None),
            "beat_count": len(beats),
        })
    handler._send(200, {"ok": True, "curve": curve})
