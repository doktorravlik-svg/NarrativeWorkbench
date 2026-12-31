"""Writing/project-state HTTP handlers (R4l).

Covers project metadata, hierarchy, quick ideas, documents, character arc,
and writing save endpoints. Route semantics are preserved; handlers take
explicit dependencies.
"""
from __future__ import annotations

from .module_policy import MODULE_IDS, STYLE_POLICIES
from .narrative_style import compose_narrative_guidance
from .worldinfo import normalize_world_info


def handle_project_metadata_post(handler, adapter, data) -> None:
                branch_uid = data.get("branch_uid")
                expected = data.get("expected_version")
                fields = data.get("fields")
                if not isinstance(branch_uid, str) or not branch_uid.strip():
                    raise ValueError("branch_uid is required")
                if isinstance(expected, bool) or not isinstance(expected, int):
                    raise ValueError("expected_version must be an integer")
                if not isinstance(fields, dict) or not fields:
                    raise ValueError("fields must be a non-empty object")
                _allowed = ("output_lang", "author_voice_sample",
                            "canon_extract_after_accept", "canon_extract_ask_on_accept",
                            "pinned_facts", "world_info", "preset_uid",
                            "preset_by_role", "preset_mode", "preset_rules",
                            "narrative_style", "narrative_style_by_branch",
                            "module_style", "module_preferences",
                            "continuity_filter_by_branch",
                            "agent_report_retention_days", "agent_report_retention_max",
                            "reveal_rules_by_branch")
                if set(fields) - set(_allowed):
                    raise ValueError("fields contains unsupported keys")
                for key in _allowed:
                    if key not in fields:
                        continue
                    value = fields[key]
                    if key in ("canon_extract_after_accept", "canon_extract_ask_on_accept"):
                        if not isinstance(value, bool):
                            raise ValueError(key + " must be a boolean")
                    elif key == "pinned_facts":
                        if value is not None and (
                                not isinstance(value, list)
                                or len(value) > 1000
                                or any(not isinstance(x, str) or not x.strip()
                                       for x in value)):
                            raise ValueError(
                                "pinned_facts must be a list of non-empty strings")
                    elif key == "preset_uid":
                        if value is not None and (not isinstance(value, str) or len(value) > 80):
                            raise ValueError("preset_uid must be text of at most 80 characters")
                    elif key == "preset_by_role":
                        if value is not None and (
                                not isinstance(value, dict)
                                or len(value) > 32
                                or any(not isinstance(k, str) or not k.strip()
                                       or not isinstance(v, str) or len(v) > 80
                                       for k, v in value.items())):
                            raise ValueError(
                                "preset_by_role must map role ids to preset uids")
                    elif key == "preset_mode":
                        if value not in ("manual", "semi_auto", "auto"):
                            raise ValueError("preset_mode must be manual, semi_auto or auto")
                    elif key == "preset_rules":
                        if value is not None and (
                                not isinstance(value, dict) or len(value) > 100
                                or any(not isinstance(k, str) or not k.strip()
                                       or not isinstance(v, (str, dict))
                                       or (isinstance(v, str) and len(v) > 80)
                                       or (isinstance(v, dict) and (
                                           set(v) - {"preset_uid", "enabled_overrides", "match_any"}
                                           or (v.get("preset_uid") is not None and
                                               (not isinstance(v.get("preset_uid"), str)
                                                or len(v.get("preset_uid", "")) > 80))
                                           or not isinstance(v.get("enabled_overrides", {}), dict)
                                           or not (v.get("preset_uid") or v.get("enabled_overrides") or v.get("match_any"))
                                           or len(v.get("enabled_overrides", {})) > 120
                                           or not isinstance(v.get("match_any", []), list)
                                           or len(v.get("match_any", [])) > 20
                                           or any(not isinstance(term, str) or not term.strip() or len(term) > 120
                                                  for term in v.get("match_any", []))
                                           or any(not isinstance(mid, str) or not isinstance(flag, bool)
                                                  for mid, flag in v.get("enabled_overrides", {}).items())))
                                       for k, v in value.items())):
                            raise ValueError("preset_rules must map scene tags to preset uids or safe module override rules")
                    elif key == "world_info":
                        if value is not None:
                            fields[key] = normalize_world_info(value)
                    elif key == "narrative_style":
                        if value is not None and not isinstance(value, dict):
                            raise ValueError(key + " must be an object or null")
                        if isinstance(value, dict):
                            allowed_ns = {"enabled", "style_id", "genre_id", "tone_id", "intensity", "dimensions", "custom_instruction"}
                            if set(value) - allowed_ns:
                                raise ValueError(key + " contains unsupported keys")
                            # Authoritative value validation (same as /api/generate).
                            compose_narrative_guidance(**value)
                    elif key == "narrative_style_by_branch":
                        if value is not None and not isinstance(value, dict):
                            raise ValueError(key + " must be an object or null")
                        if isinstance(value, dict):
                            if len(value) > 200:
                                raise ValueError(key + " has too many entries")
                            for bk, bv in value.items():
                                if not isinstance(bk, str) or not bk.strip() or len(bk) > 120:
                                    raise ValueError(key + " keys must be branch ids")
                                if bv is not None and not isinstance(bv, dict):
                                    raise ValueError(key + " values must be objects or null")
                                if isinstance(bv, dict):
                                    allowed_ns = {"enabled", "style_id", "genre_id", "tone_id", "intensity", "dimensions", "custom_instruction"}
                                    if set(bv) - allowed_ns:
                                        raise ValueError(key + " entry contains unsupported keys")
                                    compose_narrative_guidance(**bv)
                    elif key in ("agent_report_retention_days", "agent_report_retention_max"):
                        if value is not None and (isinstance(value, bool) or not isinstance(value, int)):
                            raise ValueError(key + " must be an integer or null")
                        if isinstance(value, int):
                            upper = 3650 if key.endswith("_days") else 10000
                            if value < 0 or value > upper:
                                raise ValueError(key + " is out of range")
                    elif key == "continuity_filter_by_branch":
                        if value is not None and not isinstance(value, dict):
                            raise ValueError(key + " must be an object or null")
                        if isinstance(value, dict):
                            if len(value) > 200:
                                raise ValueError(key + " has too many entries")
                            for bk, bv in value.items():
                                if not isinstance(bk, str) or not bk.strip() or len(bk) > 120:
                                    raise ValueError(key + " keys must be branch ids")
                                if bv is not None and not isinstance(bv, dict):
                                    raise ValueError(key + " values must be objects or null")
                                if isinstance(bv, dict):
                                    allowed_cf = {"blocked_uids", "blocked_actors", "enabled_sections", "pinned_uids"}
                                    if set(bv) - allowed_cf:
                                        raise ValueError(key + " entry contains unsupported keys")
                                    for list_key in ("blocked_uids", "blocked_actors", "pinned_uids"):
                                        lv = bv.get(list_key)
                                        if lv is not None and (not isinstance(lv, list) or any(not isinstance(x, str) or len(x) > 200 for x in lv)):
                                            raise ValueError(key + " entry." + list_key + " must be a list of strings")
                                    es = bv.get("enabled_sections")
                                    if es is not None and (not isinstance(es, list) or any(x not in ("facts", "events", "locations") for x in es)):
                                        raise ValueError(key + " entry.enabled_sections has invalid values")
                    elif key == "module_style":
                        if value is not None and (not isinstance(value, str) or value not in STYLE_POLICIES):
                            raise ValueError("module_style must be a known module style or null")
                    elif key == "module_preferences":
                        if value is not None and not isinstance(value, dict):
                            raise ValueError("module_preferences must be an object or null")
                        if isinstance(value, dict):
                            if set(value) - set(MODULE_IDS):
                                raise ValueError("module_preferences contains unknown module ids")
                            if any(type(v) is not bool for v in value.values()):
                                raise ValueError("module_preferences values must be booleans")
                    elif key == "reveal_rules_by_branch":
                        if value is not None and not isinstance(value, dict):
                            raise ValueError(key + " must be an object or null")
                        if isinstance(value, dict):
                            if len(value) > 200:
                                raise ValueError(key + " has too many branches")
                            from novelforge_adapter.reveal_conditions import validate_reveal_rule, RevealConditionValidationError
                            for bk, bv in value.items():
                                if not isinstance(bk, str) or not bk.strip() or len(bk) > 120:
                                    raise ValueError(key + " keys must be branch ids")
                                if bv is None:
                                    continue
                                if not isinstance(bv, dict):
                                    raise ValueError(key + " values must be objects or null")
                                if len(bv) > 1000:
                                    raise ValueError(key + " has too many rules for one branch")
                                for rid, rule in bv.items():
                                    if not isinstance(rid, str) or not rid.strip() or len(rid) > 200:
                                        raise ValueError(key + " record ids must be non-empty strings")
                                    if rule is None:
                                        continue
                                    try:
                                        validate_reveal_rule(rule)
                                    except RevealConditionValidationError as exc:
                                        raise ValueError(f"{key} rule for {rid} is invalid: {exc}") from exc
                    elif value is not None and (not isinstance(value, str) or len(value) > 20000):
                        raise ValueError(key + " must be text of at most 20000 characters")
                result = adapter.update_project_metadata(branch_uid, fields, expected)
                handler._send(200, {"ok": True, "hierarchy": result,
                                 "state_version": adapter.get_state_version(branch_uid)})

def handle_hierarchy_post(handler, adapter, data) -> None:
                branch_uid = data.get("branch_uid")
                object_type = data.get("object_type")
                title = data.get("title")
                if not all(isinstance(x, str) and x.strip() for x in (branch_uid, object_type, title)):
                    raise ValueError("branch_uid, object_type and title are required")
                result = adapter.create_writing_object(branch_uid, object_type, title,
                    parent_uid=data.get("parent_uid") or None)
                handler._send(201, {"ok": True, "object": result})

def handle_quick_ideas_post(handler, adapter, data) -> None:
                branch_uid = data.get("branch_uid")
                action = data.get("action", "capture")
                if not isinstance(branch_uid, str) or not branch_uid.strip():
                    raise ValueError("branch_uid is required")
                expected = data.get("expected_version")
                if expected is not None and (isinstance(expected, bool) or not isinstance(expected, int)):
                    raise ValueError("expected_version must be an integer")
                if action == "capture":
                    result = adapter.capture_quick_idea(
                        branch_uid, data.get("title"), data.get("content"),
                        category=data.get("category", "general"),
                        target_type=data.get("target_type"), target_uid=data.get("target_uid"),
                        expected_version=expected)
                    handler._send(201, {"ok": True, "idea": result})
                elif action == "promote":
                    draft_uid, scene_uid = data.get("draft_uid"), data.get("scene_uid")
                    if not isinstance(draft_uid, str) or not draft_uid.strip():
                        raise ValueError("draft_uid is required")
                    if not isinstance(scene_uid, str) or not scene_uid.strip():
                        raise ValueError("scene_uid is required")
                    if isinstance(expected, bool) or not isinstance(expected, int):
                        raise ValueError("expected_version is required")
                    result = adapter.promote_quick_idea_to_scene_note(
                        branch_uid, draft_uid, scene_uid, expected)
                    handler._send(200, {"ok": True, "result": result})
                elif action in ("archive", "restore"):
                    draft_uid = data.get("draft_uid")
                    if not isinstance(draft_uid, str) or not draft_uid.strip():
                        raise ValueError("draft_uid is required")
                    if isinstance(expected, bool) or not isinstance(expected, int):
                        raise ValueError("expected_version is required")
                    method = adapter.archive_quick_idea if action == "archive" else adapter.restore_quick_idea
                    result = method(branch_uid, draft_uid, expected,
                                    reason=data.get("reason") or ("Quick Idea Inbox " + action),
                                    actor="standalone_ui")
                    handler._send(200, {"ok": True, "result": result})
                else:
                    raise ValueError("action must be capture, promote, archive or restore")

def handle_documents_post(handler, adapter, data) -> None:
                branch_uid = data.get("branch_uid")
                title = data.get("title") or ""
                if not isinstance(branch_uid, str) or not branch_uid.strip():
                    raise ValueError("branch_uid is required")
                if not isinstance(title, str):
                    raise ValueError("title must be text")
                result = adapter.create_freeform_document(
                    branch_uid, title=title, actor="standalone_ui")
                handler._send(201, {"ok": True, "document": result})

def handle_character_arc_post(handler, adapter, data) -> None:
                branch_uid = data.get("branch_uid")
                character_uid = data.get("character_uid")
                expected = data.get("expected_version")
                arc = data.get("character_arc")
                if not isinstance(branch_uid, str) or not branch_uid.strip():
                    raise ValueError("branch_uid is required")
                if not isinstance(character_uid, str) or not character_uid.strip():
                    raise ValueError("character_uid is required")
                if isinstance(expected, bool) or not isinstance(expected, int):
                    raise ValueError("expected_version must be an integer")
                result = adapter.save_character_arc(branch_uid, character_uid, arc, expected)
                handler._send(200, {"ok": True, "character_arc": result})

def handle_writing_save_post(handler, adapter, data) -> None:
                branch_uid = data.get("branch_uid")
                target_type = data.get("target_type")
                target_uid = data.get("target_uid")
                expected = data.get("expected_version")
                action = data.get("action")
                if not all(isinstance(x, str) and x for x in (branch_uid, target_type, target_uid, action)):
                    raise ValueError("branch_uid, target_type, target_uid and action are required")
                if isinstance(expected, bool) or not isinstance(expected, int):
                    raise ValueError("expected_version must be an integer")
                if action == "outline":
                    result = adapter.save_writing_outline(branch_uid, target_type, target_uid,
                        data.get("outline_text", ""), expected)
                elif action == "metadata":
                    result = adapter.update_writing_metadata(branch_uid, target_type, target_uid,
                        data.get("fields", {}), expected)
                elif action == "narrative_style":
                    ns = data.get("narrative_style")
                    if ns is not None and not isinstance(ns, dict):
                        raise ValueError("narrative_style must be an object or null")
                    if isinstance(ns, dict):
                        allowed_ns = {"enabled", "style_id", "genre_id", "tone_id", "intensity", "dimensions", "custom_instruction"}
                        if set(ns) - allowed_ns:
                            raise ValueError("narrative_style contains unsupported keys")
                        # Authoritative value validation (same as /api/generate).
                        compose_narrative_guidance(**ns)
                    result = adapter.update_writing_narrative_style(branch_uid, target_type, target_uid, ns, expected)
                elif action == "target_count" and target_type in ("chapter", "scene"):
                    target_counts = data.get("target_counts")
                    if not isinstance(target_counts, dict):
                        raise ValueError("target_counts must be an object")
                    result = adapter.save_writing_target_count(branch_uid, target_type, target_uid,
                        target_counts, expected)
                elif action == "continuity_filter":
                    cf = data.get("continuity_filter")
                    if cf is not None and not isinstance(cf, dict):
                        raise ValueError("continuity_filter must be an object or null")
                    if isinstance(cf, dict):
                        allowed_cf = {"blocked_uids", "blocked_actors", "enabled_sections", "pinned_uids"}
                        if set(cf) - allowed_cf:
                            raise ValueError("continuity_filter contains unsupported keys")
                        for list_key in ("blocked_uids", "blocked_actors", "pinned_uids"):
                            lv = cf.get(list_key)
                            if lv is not None and (not isinstance(lv, list) or any(not isinstance(x, str) or len(x) > 200 for x in lv)):
                                raise ValueError("continuity_filter." + list_key + " must be a list of strings")
                        es = cf.get("enabled_sections")
                        if es is not None and (not isinstance(es, list) or any(x not in ("facts", "events", "locations") for x in es)):
                            raise ValueError("continuity_filter.enabled_sections has invalid values")
                    result = adapter.update_writing_continuity_filter(branch_uid, target_type, target_uid, cf, expected)
                elif action == "continuity" and target_type == "scene":
                    result = adapter.save_continuity_metadata(branch_uid, target_uid,
                        data.get("continuity", {}), expected)
                elif action == "note" and target_type == "scene":
                    note_type, content = data.get("note_type", "general"), data.get("content", "")
                    if not isinstance(note_type, str):
                        raise ValueError("note_type must be text")
                    if not isinstance(content, str) or not content.strip():
                        raise ValueError("content is required")
                    result = adapter.add_scene_note(branch_uid, target_uid, note_type,
                        content, expected)
                elif action == "beat" and target_type == "scene":
                    beat_type, content = data.get("beat_type", "custom"), data.get("content", "")
                    is_optional = data.get("is_optional", True)
                    if not isinstance(beat_type, str):
                        raise ValueError("beat_type must be text")
                    if not isinstance(content, str) or not content.strip():
                        raise ValueError("content is required")
                    if not isinstance(is_optional, bool):
                        raise ValueError("is_optional must be a boolean")
                    result = adapter.add_scene_beat(branch_uid, target_uid, beat_type,
                        content, expected, is_optional)
                elif action == "scene_structure" and target_type == "scene":
                    result = adapter.save_scene_structure(
                        branch_uid, target_uid, data.get("scene_structure"), expected)
                elif action == "author_note" and target_type in ("scene", "chapter"):
                    note = data.get("author_note")
                    if note is not None:
                        if not isinstance(note, dict):
                            raise ValueError("author_note must be an object or null")
                        if set(note) - {"text", "depth", "role"}:
                            raise ValueError("author_note contains unsupported keys")
                        text = note.get("text")
                        if not isinstance(text, str) or not text.strip():
                            raise ValueError("author_note.text must not be empty")
                        if len(text) > 4000:
                            raise ValueError("author_note.text exceeds 4000 characters")
                        depth = note.get("depth", 4)
                        if (isinstance(depth, bool) or not isinstance(depth, int)
                                or not 0 <= depth <= 4):
                            raise ValueError(
                                "author_note.depth must be an integer from 0 to 4")
                        role = note.get("role", "system")
                        if role not in ("system", "user"):
                            raise ValueError("author_note.role must be system or user")
                    result = adapter.save_author_note(branch_uid, target_type,
                                                      target_uid, note, expected)
                elif action == "summary" and target_type in ("scene", "chapter"):
                    summary = data.get("summary")
                    reason = data.get("reason", "")
                    if not isinstance(reason, str) or not reason.strip():
                        raise ValueError("summary save requires a reason")
                    if summary is not None:
                        if not isinstance(summary, dict):
                            raise ValueError("summary must be an object or null")
                        if set(summary) - {"text", "draft_uid", "role"}:
                            raise ValueError("summary contains unsupported keys")
                        text = summary.get("text")
                        if not isinstance(text, str) or not text.strip():
                            raise ValueError("summary.text must not be empty")
                        if len(text) > 12000:
                            raise ValueError("summary.text exceeds 12000 characters")
                        draft_uid = summary.get("draft_uid")
                        if not isinstance(draft_uid, str) or not draft_uid.strip():
                            raise ValueError("summary.draft_uid is required")
                        role = summary.get("role", "planner")
                        if role not in ("planner", "line_editor"):
                            raise ValueError("summary.role must be planner or line_editor")
                    result = adapter.save_summary(branch_uid, target_type,
                                                  target_uid, summary, expected,
                                                  reason=reason)
                elif action in ("archive_scene", "restore_scene") and target_type == "scene":
                    if type(expected) is not int or expected < 0:
                        raise ValueError("expected_version must be a non-negative integer")
                    result = adapter.set_scene_archived(
                        branch_uid, target_uid, action == "archive_scene", expected)
                elif action in ("split_scene", "merge_scene") and target_type == "scene":
                    # Phase 7 slice 5: Split/Merge Scene — atomic accepted-text
                    # surgery with optimistic locking + audit reason, through
                    # the existing write route. Validation BEFORE adapter.
                    reason = data.get("reason", "")
                    if not isinstance(reason, str) or not reason.strip():
                        raise ValueError(action + " requires a reason")
                    if len(reason) > 1000:
                        raise ValueError("reason exceeds 1000 characters")
                    if action == "split_scene":
                        offset = data.get("split_offset")
                        if isinstance(offset, bool) or not isinstance(offset, int) or offset < 1:
                            raise ValueError("split_offset must be a positive integer")
                        title = data.get("title")
                        if title is not None and (not isinstance(title, str)
                                                  or not title.strip()
                                                  or len(title) > 200):
                            raise ValueError("title must be text of 1-200 characters")
                        result = adapter.split_scene_at(
                            branch_uid, target_uid, offset, expected,
                            reason=reason, actor="standalone_ui", title=title)
                    else:
                        result = adapter.merge_scene_with_previous(
                            branch_uid, target_uid, expected,
                            reason=reason, actor="standalone_ui")
                elif action == "move" and target_type in ("chapter", "scene"):
                    # Phase 8 slice 8.1: Nested Tree DnD — structural move of
                    # a chapter/scene. Validation BEFORE adapter; the server
                    # re-checks parentage/story, expected_version (409) and
                    # audit reason inside the adapter transaction.
                    reason = data.get("reason", "")
                    if not isinstance(reason, str) or not reason.strip():
                        raise ValueError("move requires a reason")
                    if len(reason) > 1000:
                        raise ValueError("reason exceeds 1000 characters")
                    new_parent_type = "book" if target_type == "chapter" else "chapter"
                    new_parent_uid = data.get("new_parent_uid")
                    if not isinstance(new_parent_uid, str) or not new_parent_uid.strip():
                        raise ValueError("new_parent_uid is required")
                    new_index = data.get("new_index", 0)
                    if isinstance(new_index, bool) or not isinstance(new_index, int) or new_index < 0:
                        raise ValueError("new_index must be a non-negative integer")
                    result = adapter.move_writing_object(
                        branch_uid, target_type, target_uid,
                        new_parent_type, new_parent_uid, new_index, expected,
                        reason=reason, actor="standalone_ui")
                elif action in ("archive_note", "archive_beat") and target_type == "scene":
                    item_uid = data.get("item_uid", "")
                    if not isinstance(item_uid, str) or not item_uid.strip():
                        raise ValueError("item_uid is required")
                    result = adapter.archive_scene_item(branch_uid, target_uid,
                        "note" if action == "archive_note" else "beat", item_uid, expected)
                else:
                    raise ValueError("unsupported writing save action")
                handler._send(200, {"ok": True, "result": result, "state_version": adapter.get_state_version(branch_uid)})
