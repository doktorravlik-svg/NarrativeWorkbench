"""Import/world-info HTTP handlers extracted from web.py (R4h).

Covers manuscript import (/api/import) and SillyTavern World Info exchange
(GET/POST /api/world-info). Route semantics are preserved; handlers take
explicit dependencies.
"""
from __future__ import annotations

import json
from urllib.parse import parse_qs

from novelforge_adapter.common import NotFoundError
from .importer import (IMPORT_MODES, MAX_IMPORT_CHARS, MAX_IMPORT_PARTS,
                       parse_manuscript, preview_manuscript)
from .worldinfo import (MAX_WORLD_INFO_ENTRIES, build_world_info_export,
                        normalize_world_info, preview_world_info)


def handle_world_info_get(handler, adapter, parsed) -> None:
    branch_uid = (parse_qs(parsed.query).get("branch_uid") or [""])[0]
    if not branch_uid:
        handler._send(400, {"ok": False, "error": "branch_uid is required"})
        return
    try:
        stored = adapter.resolve_world_info(branch_uid)
    except Exception as exc:
        handler._error(exc)
        return
    from novelforge_adapter.world_info import (
        validate_world_info_policy_envelope,
        world_info_source_digest,
    )
    policy_entries = []
    for entry in (stored or {}).get("entries") or []:
        if not isinstance(entry, dict):
            continue
        policy = entry.get("source_policy")
        policy = dict(policy) if isinstance(policy, dict) else None
        host_revision = entry.get("host_revision")
        if type(host_revision) is not int or host_revision < 0:
            host_revision = 0
        policy_revision = (policy.get("policy_revision")
                           if isinstance(policy, dict) else 0)
        if type(policy_revision) is not int or policy_revision < 0:
            policy_revision = 0
        raw_keys = entry.get("key")
        keys = ([k for k in raw_keys if isinstance(k, str)]
                if isinstance(raw_keys, list) else [])
        secondary = entry.get("keysecondary")
        secondary_keys = ([k for k in secondary if isinstance(k, str)]
                          if isinstance(secondary, list) else [])
        char_filter = entry.get("characterFilter")
        char_filter_count = len(char_filter) if isinstance(char_filter, list) else 0
        policy_entries.append({
            "uid": entry.get("uid"),
            "comment": entry.get("comment")
            if isinstance(entry.get("comment"), str) else "",
            "keys": keys,
            "keysecondary": secondary_keys,
            "constant": bool(entry.get("constant")),
            "disable": bool(entry.get("disable")),
            "host_revision": host_revision,
            "policy_revision": policy_revision,
            "source_hash": world_info_source_digest(entry),
            "policy_valid": validate_world_info_policy_envelope(entry),
            "source_policy": policy,
            "selective": bool(entry.get("selective")),
            "selectiveLogic": entry.get("selectiveLogic") if isinstance(entry.get("selectiveLogic"), int) else 0,
            "order": entry.get("order") if isinstance(entry.get("order"), int) else 100,
            "probability": entry.get("probability") if isinstance(entry.get("probability"), int) else 100,
            "useProbability": bool(entry.get("useProbability")),
            "sticky": entry.get("sticky") if isinstance(entry.get("sticky"), int) else 0,
            "cooldown": entry.get("cooldown") if isinstance(entry.get("cooldown"), int) else 0,
            "delay": entry.get("delay") if isinstance(entry.get("delay"), int) else 0,
            "scanDepth": entry.get("scanDepth") if isinstance(entry.get("scanDepth"), int) else None,
            "caseSensitive": bool(entry.get("caseSensitive")),
            "matchWholeWords": bool(entry.get("matchWholeWords")),
            "excludeRecursion": bool(entry.get("excludeRecursion")),
            "preventRecursion": bool(entry.get("preventRecursion")),
            "delayUntilRecursion": bool(entry.get("delayUntilRecursion")),
            "depth": entry.get("depth") if isinstance(entry.get("depth"), int) else 4,
            "group": entry.get("group") if isinstance(entry.get("group"), str) else "",
            "characterFilterCount": char_filter_count,
            "has_state_condition": isinstance(entry.get("state_condition"), dict),
            "state_condition": entry.get("state_condition") if isinstance(entry.get("state_condition"), dict) else None,
        })
    try:
        state_version = adapter.get_state_version(branch_uid)
    except Exception:
        state_version = None
    handler._send(200, {"ok": True, "world_info": stored,
                        "state_version": state_version,
                        "policy_entries": policy_entries})


def handle_import_post(handler, adapter, data) -> None:
                # Phase 6 Import: preview (read-only structure) or confirm
                # (atomic write). Validation happens BEFORE any adapter
                # access; confirm requires expected_version + reason.
                branch_uid = data.get("branch_uid")
                action = data.get("action") or "preview"
                mode = data.get("mode") or "headings"
                text = data.get("text")
                source_name = data.get("source_name") or ""
                if not isinstance(branch_uid, str) or not branch_uid.strip():
                    raise ValueError("branch_uid is required")
                if action not in ("preview", "confirm"):
                    raise ValueError("action must be preview or confirm")
                if mode not in IMPORT_MODES:
                    raise ValueError("mode must be whole or headings")
                if not isinstance(text, str) or not text.strip():
                    raise ValueError("text is required")
                if len(text) > MAX_IMPORT_CHARS:
                    raise ValueError("text exceeds the import size limit")
                if not isinstance(source_name, str) or len(source_name) > 255:
                    raise ValueError("source_name must be text of at most 255 characters")
                fallback_title = source_name.strip() or "Imported manuscript"
                parts = parse_manuscript(text, mode=mode,
                                         fallback_title=fallback_title)
                if not parts:
                    raise ValueError("text contains no importable content")
                if len(parts) > MAX_IMPORT_PARTS:
                    raise ValueError("text splits into too many parts")
                if action == "preview":
                    handler._send(200, {"ok": True,
                                      "preview": preview_manuscript(
                                          text, mode=mode,
                                          fallback_title=fallback_title),
                                      "state_version": adapter.get_state_version(branch_uid)})
                else:
                    expected = data.get("expected_version")
                    reason = data.get("reason", "")
                    if isinstance(expected, bool) or not isinstance(expected, int):
                        raise ValueError("expected_version must be an integer")
                    if not isinstance(reason, str) or not reason.strip():
                        raise ValueError("reason is required to confirm an import")
                    result = adapter.import_freeform_manuscript(
                        branch_uid, parts, expected, reason=reason,
                        actor="standalone_ui", source_name=source_name)
                    handler._send(201, {"ok": True, "import": result,
                                      "state_version": result["state_version"]})

def handle_world_info_post(handler, adapter, data) -> None:
                # Phase 6 slice 5: SillyTavern World Info exchange.
                # preview -> structure-only report, nothing written;
                # confirm -> normalized lorebook stored in project
                # metadata (expected_version + reason, exactly one version
                # bump); export -> ST JSON rebuilt from the stored form.
                # All validation happens BEFORE any adapter access except
                # the version-gated write itself.
                branch_uid = data.get("branch_uid")
                action = data.get("action") or "preview"
                if not isinstance(branch_uid, str) or not branch_uid.strip():
                    raise ValueError("branch_uid is required")
                if action not in ("preview", "confirm", "export", "classify", "unclassify", "dry_run"):
                    raise ValueError("action must be preview, confirm, export, classify, unclassify or dry_run")
                if action == "dry_run":
                    from novelforge_adapter.world_info import (
                        authorize_world_info_entry,
                        dry_run_world_info,
                        validate_world_info_policy_envelope,
                    )
                    stored = adapter.resolve_world_info(branch_uid)
                    if stored is None:
                        raise NotFoundError("no world info stored for this branch")
                    scan_texts = data.get("scan_texts", [])
                    if (not isinstance(scan_texts, list) or len(scan_texts) > 200
                            or any(not isinstance(x, str) or len(x) > 20000 for x in scan_texts)):
                        raise ValueError("scan_texts must be a list of up to 200 strings")
                    pov_char = data.get("pov_char")
                    if pov_char is not None and (not isinstance(pov_char, str) or len(pov_char) > 500):
                        raise ValueError("pov_char must be text")
                    participants = data.get("participants")
                    if participants is not None and (not isinstance(participants, list)
                                                     or any(not isinstance(x, str) for x in participants)):
                        raise ValueError("participants must be a list of strings")
                    state_snapshot = data.get("state_snapshot")
                    if state_snapshot is None:
                        state_snapshot = {}
                    if not isinstance(state_snapshot, dict):
                        raise ValueError("state_snapshot must be an object")
                    turn = data.get("turn")
                    if turn is not None:
                        if not isinstance(turn, dict):
                            raise ValueError("turn must be an object")
                        state_snapshot = {**state_snapshot, "turn": turn}
                    elif "turn" not in state_snapshot:
                        derived = adapter.world_info_turn_snapshot(branch_uid)
                        if derived is not None:
                            state_snapshot = {**state_snapshot, "turn": derived}
                    allowed_paths = data.get("allowed_paths")
                    if allowed_paths is None:
                        allowed_paths = frozenset([
                            "scene.location", "scene.region", "scene.when_day",
                            "knowledge.secret", "knowledge.knowledge", "knowledge.clue",
                            "canon.appearance", "canon.atmosphere",
                        ])
                    else:
                        if (not isinstance(allowed_paths, list) or len(allowed_paths) > 200
                                or any(not isinstance(x, str) or not x for x in allowed_paths)):
                            raise ValueError("allowed_paths must be a list of strings")
                        allowed_paths = frozenset(allowed_paths)
                    decisions = dry_run_world_info(
                        stored, scan_texts, state_snapshot=state_snapshot,
                        allowed_paths=allowed_paths)
                    by_uid = {}
                    for entry in stored.get("entries") or []:
                        if isinstance(entry, dict):
                            by_uid[(type(entry.get("uid")), entry.get("uid"))] = entry
                    out = []
                    for decision in decisions:
                        entry = by_uid.get((type(decision.get("uid")), decision.get("uid")))
                        authorized = bool(
                            entry is not None and isinstance(pov_char, str)
                            and pov_char.strip()
                            and authorize_world_info_entry(
                                entry, adapter.acl, pov_char, participants))
                        if not authorized:
                            out.append({
                                "uid": decision["uid"], "order": decision["order"],
                                "activated": False,
                                "reason": ("pov_filtered" if entry is not None
                                           and validate_world_info_policy_envelope(entry)
                                           else "source_policy_denied"),
                                "content": "", "authorized": False,
                            })
                        else:
                            out.append({**decision, "authorized": True})
                    handler._send(200, {"ok": True, "dry_run": {
                        "branch_uid": branch_uid, "entries": out}})
                    return
                if action == "export":
                    stored = adapter.resolve_world_info(branch_uid)
                    if stored is None:
                        raise NotFoundError("no world info stored for this branch")
                    exported = build_world_info_export(stored)
                    payload = json.dumps(exported, ensure_ascii=False,
                                         indent=2).encode("utf-8")
                    ascii_name = "novelforge-lorebook.json"
                    disposition = ("attachment; filename=\"" + ascii_name + "\"")
                    handler._send(200, payload, "application/json; charset=utf-8",
                               headers={"Content-Disposition": disposition})
                elif action in ("classify", "unclassify"):
                    expected = data.get("expected_version")
                    expected_revision = data.get("expected_revision")
                    uid = data.get("uid")
                    source_hash = data.get("expected_source_hash")
                    if isinstance(expected, bool) or not isinstance(expected, int):
                        raise ValueError("expected_version must be an integer")
                    if isinstance(expected_revision, bool) or not isinstance(expected_revision, int):
                        raise ValueError("expected_revision must be an integer")
                    if isinstance(uid, bool) or not isinstance(uid, (str, int)):
                        raise ValueError("uid must be a string or integer")
                    if not isinstance(source_hash, str):
                        raise ValueError("expected_source_hash is required")
                    reason = data.get("reason", "")
                    if not isinstance(reason, str) or not reason.strip() or len(reason) > 1000:
                        raise ValueError("reason is required (maximum 1000 characters)")
                    if action == "classify":
                        result = adapter.set_world_info_entry_policy(
                            branch_uid, uid, visibility=data.get("visibility"),
                            epistemic_role=data.get("epistemic_role"),
                            known_by=data.get("known_by", []),
                            expected_version=expected,
                            expected_revision=expected_revision,
                            expected_source_hash=source_hash, reason=reason)
                    else:
                        result = adapter.set_world_info_entry_policy(
                            branch_uid, uid, visibility=None, epistemic_role=None,
                            known_by=[], expected_version=expected,
                            expected_revision=expected_revision,
                            expected_source_hash=source_hash, reason=reason)
                    handler._send(200, {"ok": True, **result})
                    return
                else:
                    lorebook = data.get("lorebook")
                    if lorebook is None or (isinstance(lorebook, str)
                                             and not lorebook.strip()):
                        raise ValueError("lorebook is required")
                    source_name = data.get("source_name") or ""
                    if not isinstance(source_name, str) or len(source_name) > 255:
                        raise ValueError(
                            "source_name must be text of at most 255 characters")
                    normalized = normalize_world_info(
                        lorebook, source_name=source_name)
                    if len(normalized.get("entries") or []) > MAX_WORLD_INFO_ENTRIES:
                        raise ValueError("lorebook exceeds the entry limit")
                    if action == "preview":
                        handler._send(200, {"ok": True,
                                          "preview": preview_world_info(
                                              lorebook, source_name=source_name),
                                          "state_version": adapter.get_state_version(
                                              branch_uid)})
                    else:
                        expected = data.get("expected_version")
                        reason = data.get("reason", "")
                        if isinstance(expected, bool) or not isinstance(expected, int):
                            raise ValueError("expected_version must be an integer")
                        if not isinstance(reason, str) or not reason.strip():
                            raise ValueError(
                                "reason is required to confirm a world info import")
                        result = adapter.update_project_metadata(
                            branch_uid, {"world_info": normalized}, expected)
                        handler._send(200, {"ok": True, "world_info": normalized,
                                         "hierarchy": result,
                                         "state_version": adapter.get_state_version(
                                             branch_uid)})
