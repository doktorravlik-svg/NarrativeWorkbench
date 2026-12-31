"""Project-ops HTTP handlers (R4n).

Covers branches, impact analysis/context-pack, ledger-dependency ops, and
UI diagnostics endpoints. Route semantics are preserved; handlers take
explicit dependencies.
"""
from __future__ import annotations

from .runtime_helpers import resolve_adapter_db_path


def handle_branches_get(handler, adapter) -> None:
                handler._send(200, {"ok": True, "branches": adapter.list_branches()})

def handle_ledger_dependencies_impact_get(handler, adapter, query) -> None:
                branch_uid = (query.get("branch_uid") or [""])[0]
                record_uid = (query.get("record_uid") or [""])[0]
                raw_version = (query.get("expected_version") or [""])[0]
                if not branch_uid:
                    raise ValueError("branch_uid is required")
                if not record_uid:
                    raise ValueError("record_uid is required")
                if not raw_version:
                    raise ValueError("expected_version is required")
                try:
                    expected_version = int(raw_version)
                except (TypeError, ValueError):
                    raise ValueError("expected_version must be a non-negative integer") from None
                if expected_version < 0:
                    raise ValueError("expected_version must be a non-negative integer")
                raw_limit = (query.get("limit") or ["100"])[0]
                try:
                    limit = int(raw_limit)
                except (TypeError, ValueError):
                    raise ValueError("limit must be an integer between 1 and 500") from None
                if not 1 <= limit <= 500:
                    raise ValueError("limit must be an integer between 1 and 500")
                preview = adapter.preview_record_dependency_impact(
                    branch_uid, record_uid, expected_version, limit=limit)
                handler._send(200, {"ok": True, "preview": preview})

def handle_impact_cross_domain_get(handler, adapter, query) -> None:
                branch_uid = (query.get("branch_uid") or [""])[0]
                record_uid = (query.get("record_uid") or [""])[0]
                raw_version = (query.get("expected_version") or [""])[0]
                if not branch_uid:
                    raise ValueError("branch_uid is required")
                if not record_uid:
                    raise ValueError("record_uid is required")
                if not raw_version:
                    raise ValueError("expected_version is required")
                try:
                    expected_version = int(raw_version)
                except (TypeError, ValueError):
                    raise ValueError("expected_version must be a non-negative integer") from None
                if expected_version < 0:
                    raise ValueError("expected_version must be a non-negative integer")
                raw_limit = (query.get("limit") or ["100"])[0]
                try:
                    limit = int(raw_limit)
                except (TypeError, ValueError):
                    raise ValueError("limit must be an integer between 1 and 500") from None
                if not 1 <= limit <= 500:
                    raise ValueError("limit must be an integer between 1 and 500")
                preview = adapter.preview_cross_domain_impact(
                    branch_uid, record_uid, expected_version, limit=limit)
                handler._send(200, {"ok": True, "preview": preview})

def handle_impact_get(handler, adapter, query) -> None:
                branch_uid = (query.get("branch_uid") or [""])[0]
                target_type = (query.get("target_type") or [""])[0]
                target_uid = (query.get("target_uid") or [""])[0]
                if not branch_uid or not target_uid or target_type not in ("scene", "chapter"):
                    raise ValueError("branch_uid, target_type (scene/chapter) and target_uid are required")
                # Optional Stage 2B parameters: the legacy three-argument
                # call is preserved whenever none of them is supplied.
                options = {}
                scope = (query.get("scope") or [""])[0]
                if scope:
                    if scope not in ("scene_forward", "chapter", "book_graph"):
                        raise ValueError("scope must be scene_forward, chapter or book_graph")
                    options["scope"] = scope
                pov_char = (query.get("pov_char") or [""])[0]
                if pov_char:
                    options["pov_char"] = pov_char
                if "participants" in query:
                    if not pov_char:
                        raise ValueError("participants requires pov_char")
                    participants = []
                    for raw_participant in query.get("participants") or []:
                        for participant in raw_participant.split(","):
                            participant = participant.strip()
                            if not participant:
                                raise ValueError("participants entries must be non-empty")
                            if participant not in participants:
                                participants.append(participant)
                    if not participants:
                        raise ValueError("participants entries must be non-empty")
                    options["participants"] = participants
                compare_branch_uid = (query.get("compare_branch_uid") or [""])[0]
                if compare_branch_uid:
                    options["compare_branch_uid"] = compare_branch_uid
                for name, low, high in (("limit", 1, 500), ("max_depth", 1, 64)):
                    if name in query:
                        raw_value = (query.get(name) or [""])[0]
                        try:
                            value = int(raw_value)
                        except (TypeError, ValueError):
                            raise ValueError(name + " must be an integer") from None
                        if not low <= value <= high:
                            raise ValueError(
                                name + " must be between %d and %d" % (low, high))
                        options[name] = value
                if options:
                    impact = adapter.analyze_writing_impact(
                        branch_uid, target_type, target_uid, **options)
                else:
                    impact = adapter.analyze_writing_impact(
                        branch_uid, target_type, target_uid)
                handler._send(200, {"ok": True, "impact": impact})

def handle_diagnostics_ui_post(handler, runtime, data) -> None:
                event_type = data.get("event_type")
                if event_type not in ("window_error", "unhandled_rejection", "api_error", "api_network_error", "asset_load_error"):
                    raise ValueError("unsupported UI diagnostic event")
                allowed_errors = {"Error", "TypeError", "ReferenceError", "SyntaxError",
                                  "RangeError", "URIError", "EvalError", "NetworkError",
                                  "HttpError", "AssetLoadError", "UnknownError"}
                error_type = data.get("error_type", "UnknownError")
                if error_type not in allowed_errors:
                    error_type = "UnknownError"
                source = data.get("source", "")
                if not isinstance(source, str):
                    source = ""
                source = source.replace(chr(92), "/").rsplit("/", 1)[-1][:80]
                diagnostics = getattr(runtime.client, "diagnostics", None)
                if diagnostics is not None:
                    diagnostics.record("ui_error", stage="browser", route=source,
                        error_type=error_type, http_status=data.get("http_status"),
                        line=data.get("line"), column=data.get("column"))
                handler._send(202, {"ok": True, "recorded": diagnostics is not None})

def handle_branches_post(handler, adapter, data) -> None:
                for key in ("branch_uid", "story_uid", "chat_uid"):
                    if not isinstance(data.get(key), str) or not data[key].strip():
                        raise ValueError(key + " is required")
                adapter.ensure_branch(data["branch_uid"], data["story_uid"], data["chat_uid"])
                handler._send(201, {"ok": True, "branch_uid": data["branch_uid"]})

def handle_impact_context_pack_post(handler, adapter, data) -> None:
                # Stage 2B: read-only, policy-filtered Impact Context Pack.
                # Optional stale fences (expected_version / expected_preview_digest)
                # are validated inside the adapter and surface as HTTP 409.
                branch_uid = data.get("branch_uid")
                target_type = data.get("target_type")
                target_uid = data.get("target_uid")
                for key, value in (("branch_uid", branch_uid),
                                   ("target_uid", target_uid)):
                    if not isinstance(value, str) or not value.strip():
                        raise ValueError(key + " is required")
                if target_type not in ("scene", "chapter"):
                    raise ValueError("target_type must be scene or chapter")
                options = {}
                if data.get("scope") is not None:
                    if data["scope"] not in ("scene_forward", "chapter", "book_graph"):
                        raise ValueError("scope must be scene_forward, chapter or book_graph")
                    options["scope"] = data["scope"]
                if data.get("pov_char") is not None:
                    if not isinstance(data["pov_char"], str) or not data["pov_char"].strip():
                        raise ValueError("pov_char must be non-empty text when provided")
                    options["pov_char"] = data["pov_char"].strip()
                if data.get("participants") is not None:
                    if "pov_char" not in options:
                        raise ValueError("participants requires pov_char")
                    raw_participants = data["participants"]
                    if not isinstance(raw_participants, list):
                        raise ValueError("participants must be a list of non-empty strings")
                    participants = []
                    for participant in raw_participants:
                        if not isinstance(participant, str) or not participant.strip():
                            raise ValueError("participants entries must be non-empty strings")
                        participant = participant.strip()
                        if participant not in participants:
                            participants.append(participant)
                    options["participants"] = participants
                if data.get("compare_branch_uid") is not None:
                    if (not isinstance(data["compare_branch_uid"], str)
                            or not data["compare_branch_uid"].strip()):
                        raise ValueError("compare_branch_uid must be non-empty text when provided")
                    options["compare_branch_uid"] = data["compare_branch_uid"].strip()
                for name, low, high in (("limit", 1, 500), ("max_depth", 1, 64),
                                        ("budget", 1, 1000000)):
                    if data.get(name) is not None:
                        value = data[name]
                        if isinstance(value, bool) or not isinstance(value, int):
                            raise ValueError(name + " must be an integer")
                        if not low <= value <= high:
                            raise ValueError(
                                name + " must be between %d and %d" % (low, high))
                        options[name] = value
                if data.get("expected_version") is not None:
                    value = data["expected_version"]
                    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                        raise ValueError("expected_version must be a non-negative integer")
                    options["expected_version"] = value
                if data.get("expected_preview_digest") is not None:
                    digest = data["expected_preview_digest"]
                    if (not isinstance(digest, str) or len(digest) != 64
                            or any(char not in "0123456789abcdef" for char in digest)):
                        raise ValueError(
                            "expected_preview_digest must be a lowercase SHA-256 digest")
                    options["expected_preview_digest"] = digest
                if options:
                    pack = adapter.build_impact_context_pack(
                        branch_uid, target_type, target_uid, **options)
                else:
                    pack = adapter.build_impact_context_pack(
                        branch_uid, target_type, target_uid)
                handler._send(200, {"ok": True, "pack": pack})

def handle_impact_wal_status_post(handler, adapter, data) -> None:
                # Stage 2E: read-only SQLite WAL crash-recovery diagnostics.
                wal_status = adapter.get_recovery_status(limit=20)
                handler._send(200, {"ok": True, "wal": wal_status})

def handle_ledger_dependencies_post(handler, adapter, data) -> None:
                # Pass 2B: append one canonical prerequisite -> dependent edge.
                # The Adapter performs branch ownership/lifecycle checks and
                # optimistic locking inside its BEGIN IMMEDIATE transaction.
                branch_uid = data.get("branch_uid")
                parent_uid = data.get("parent_record_uid")
                child_uid = data.get("child_record_uid")
                expected = data.get("expected_version")
                reason = data.get("reason", "authoring dependency")
                for key, value in (("branch_uid", branch_uid),
                                   ("parent_record_uid", parent_uid),
                                   ("child_record_uid", child_uid)):
                    if not isinstance(value, str) or not value.strip():
                        raise ValueError(key + " is required")
                if isinstance(expected, bool) or not isinstance(expected, int) or expected < 0:
                    raise ValueError("expected_version must be a non-negative integer")
                if not isinstance(reason, str) or not reason.strip():
                    raise ValueError("reason is required")
                if len(reason) > 1000:
                    raise ValueError("reason exceeds 1000 characters")
                outcome = adapter.add_record_dependency(
                    branch_uid, parent_uid, child_uid, expected, reason=reason)
                state_version = adapter.get_state_version(branch_uid)
                status = 201 if outcome == "committed" else 200
                handler._send(status, {"ok": True, "result": outcome,
                                    "branch_uid": branch_uid,
                                    "state_version": state_version})

def handle_branches_cherry_pick_post(handler, adapter, data) -> None:
                # Phase 6 slice 14: move one accepted draft / scene chain /
                # ledger record between branches in one transaction.
                # Both expected_versions and an audit reason are mandatory;
                # validation happens before any adapter mutation.
                source_uid = data.get("source_branch_uid")
                target_uid = data.get("target_branch_uid")
                kind = data.get("kind")
                source_version = data.get("source_version")
                target_version = data.get("target_version")
                reason = data.get("reason", "")
                for key, value in (("source_branch_uid", source_uid),
                                   ("target_branch_uid", target_uid),
                                   ("kind", kind)):
                    if not isinstance(value, str) or not value.strip():
                        raise ValueError(key + " is required")
                for key, value in (("source_version", source_version),
                                   ("target_version", target_version)):
                    if isinstance(value, bool) or not isinstance(value, int):
                        raise ValueError(key + " must be an integer")
                if not isinstance(reason, str) or not reason.strip():
                    raise ValueError("reason is required")
                if kind not in ("accepted_draft", "scene", "ledger_record"):
                    raise ValueError("kind must be accepted_draft, scene or ledger_record")
                # Rolling-backup gate (slice 7): a snapshot must exist
                # before this destructive move; refusal is explicit.
                try:
                    from .rolling_backup import (
                        RollingBackupUnavailable, ensure_rolling_backup_for)
                    from .token_usage import usage_path as _usage_path_for_db
                    _db_file = resolve_adapter_db_path(adapter)
                    if _db_file:
                        ensure_rolling_backup_for(
                            _db_file, "cherry_pick", branch_uid=target_uid)
                except RollingBackupUnavailable:
                    raise PermissionError(
                        "rolling backup failed; cherry-pick refused without a snapshot")
                if kind == "accepted_draft":
                    for key in ("object_type", "object_uid", "draft_uid"):
                        if not isinstance(data.get(key), str) or not data[key].strip():
                            raise ValueError(key + " is required")
                    result = adapter.cherry_pick_accepted_draft(
                        source_uid, target_uid, data["object_type"],
                        data["object_uid"], data["draft_uid"],
                        source_version, target_version, reason=reason)
                elif kind == "scene":
                    if not isinstance(data.get("scene_uid"), str) or not data["scene_uid"].strip():
                        raise ValueError("scene_uid is required")
                    result = adapter.cherry_pick_scene(
                        source_uid, target_uid, data["scene_uid"],
                        source_version, target_version, reason=reason)
                else:
                    if not isinstance(data.get("record_uid"), str) or not data["record_uid"].strip():
                        raise ValueError("record_uid is required")
                    result = adapter.cherry_pick_ledger_record(
                        source_uid, target_uid, data["record_uid"],
                        source_version, target_version, reason=reason)
                handler._send(200, {"ok": True, "result": result,
                                 "source_version": adapter.get_state_version(source_uid),
                                 "target_version": adapter.get_state_version(target_uid)})
