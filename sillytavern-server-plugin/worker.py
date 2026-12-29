#!/usr/bin/env python3
"""Persistent JSON-lines worker for the local SillyTavern server-plugin bridge."""
import json
import os
import sys
from pathlib import Path

REPO_ROOT = Path(os.environ.get('NOVELFORGE_REPO_ROOT') or Path(__file__).resolve().parents[1]).resolve()
sys.path.insert(0, str(REPO_ROOT))

from novelforge_adapter import Adapter, StorageError, VersionConflict, SCHEMA_VERSION, ADAPTER_RELEASE  # noqa: E402


def _required(args, key):
    value = args.get(key)
    if value is None or value == "":
        raise StorageError(f"missing required argument: {key}")
    return value


def _dispatch(adapter, op, args):
    if op == "set_world_info_pov_mapping_internal":
        # The Adapter public mutation method owns the shared lock so direct
        # configured Adapter callers cannot accidentally bypass the protocol.
        return adapter.set_world_info_pov_mapping(
            _required(args, "branch_uid"), _required(args, "character_avatar"),
            args.get("pov_uid"), expected_version=args.get("expected_version"),
            expected_revision=args.get("expected_revision"),
            reason=_required(args, "reason"), actor=_required(args, "actor"))
    # Private server-to-worker operation: intentionally absent from public RPC allowlist.
    if op == "resolve_world_info_pov_mapping_internal":
        return adapter.resolve_world_info_pov_mapping(
            _required(args, "branch_uid"), _required(args, "character_avatar"))
    if op == "authorize_host_world_info_internal":
        from novelforge_adapter.world_info import authorize_native_world_info_batch
        from novelforge_adapter.common import KnowledgeAccessController
        branch_uid = _required(args, "branch_uid")
        avatar = _required(args, "character_avatar")
        mapping = adapter.resolve_world_info_pov_mapping(branch_uid, avatar)
        result = authorize_native_world_info_batch(
            generation_id=_required(args, "generation_id"), branch_uid=branch_uid,
            character_avatar=avatar, mappings=[mapping] if mapping else [],
            books=_required(args, "books"), host_snapshots=_required(args, "host_snapshots"),
            acl=KnowledgeAccessController("limited"))
        if result.get("allowed"):
            result["_mapping"] = mapping
        return result
    if op == "health":
        rows = adapter.db.query("SELECT value FROM meta WHERE key='schema_version'")
        registry_path = os.environ.get("NOVELFORGE_WORLD_INFO_POLICY_REGISTRY_PATH")
        canonical_registry = None
        if registry_path:
            from novelforge_adapter.world_info_policy_lock import canonical_world_info_registry_path
            canonical_registry = canonical_world_info_registry_path(registry_path)
        return {"schema_version": rows[0]["value"], "adapter_release": ADAPTER_RELEASE,
                "code_schema_version": SCHEMA_VERSION,
                "world_info_policy_registry_path": canonical_registry}
    if op == "ensure_branch":
        adapter.ensure_branch(_required(args, "branch_uid"), _required(args, "story_uid"),
                              _required(args, "chat_uid"), args.get("parent"))
        return {"status": "ready"}
    if op == "get_state_version":
        return {"state_version": adapter.get_state_version(_required(args, "branch_uid"))}
    if op == "validate_output_contract":
        return adapter.validate_output_contract(_required(args, "branch_uid"),
            _required(args, "raw_text"), mode=args.get("mode", "Novel"),
            task=args.get("task", "scene_generation"),
            user_correction=bool(args.get("user_correction", False)))
    if op == "orchestrate_strict":
        branch_uid = _required(args, "branch_uid")
        expected_version = args.get("expected_version")
        if expected_version is None:
            expected_version = adapter.get_state_version(branch_uid)
        return adapter.orchestrate_strict(
            branch_uid, _required(args, "message_uid"), _required(args, "swipe_uid"),
            expected_version, _required(args, "raw_text"),
            source_revision=args.get("source_revision"),
            mode=args.get("mode", "RP"), task=args.get("task", "rp_turn"),
            persist_state=bool(args.get("persist_state", True)))
    if op == "list_writing_targets":
        branch_uid = _required(args, "branch_uid")
        branch = adapter.db.query("SELECT story_uid FROM branches WHERE branch_uid=?", (branch_uid,))
        if not branch:
            raise StorageError("unknown branch")
        story_uid = branch[0]["story_uid"]
        chapters = [dict(row) for row in adapter.db.query(
            "SELECT c.chapter_uid,c.chapter_number,c.title,b.title AS book_title,p.title AS project_title "
            "FROM writing_chapters c JOIN writing_books b ON b.book_uid=c.book_uid "
            "JOIN writing_projects p ON p.project_uid=b.project_uid WHERE p.story_uid=? "
            "ORDER BY p.title,b.title,c.chapter_number,c.order_index", (story_uid,))]
        scenes = [dict(row) for row in adapter.db.query(
            "SELECT s.scene_uid,s.scene_number,s.title,c.chapter_number,c.title AS chapter_title,"
            "b.title AS book_title,p.title AS project_title FROM writing_scenes s "
            "JOIN writing_chapters c ON c.chapter_uid=s.chapter_uid "
            "JOIN writing_books b ON b.book_uid=c.book_uid "
            "JOIN writing_projects p ON p.project_uid=b.project_uid WHERE p.story_uid=? "
            "ORDER BY p.title,b.title,c.chapter_number,s.order_index", (story_uid,))]
        return {"chapters":chapters,"scenes":scenes}
    if op == "list_drafts":
        return {"drafts":adapter.list_drafts(_required(args,"branch_uid"),
            _required(args,"object_type"),_required(args,"object_uid"))}
    if op in ("review_draft","reject_draft","accept_draft"):
        branch_uid = _required(args,"branch_uid")
        method = getattr(adapter,op)
        expected_version = args.get("expected_version")
        if expected_version is None:
            expected_version = adapter.get_state_version(branch_uid)
        return method(branch_uid,_required(args,"object_type"),_required(args,"object_uid"),
            _required(args,"draft_uid"),expected_version,
            reason=args.get("reason",""),actor=args.get("actor","user"))
    if op == "create_freeform_document":
        return adapter.create_freeform_document(_required(args, "branch_uid"),
            title=args.get("title", ""), document_uid=args.get("document_uid"),
            metadata=args.get("metadata"), actor=args.get("actor", "user"))
    if op == "create_candidate_from_raw":
        return adapter.create_candidate_from_raw(
            _required(args, "branch_uid"), _required(args, "object_type"),
            _required(args, "object_uid"), _required(args, "raw_text"),
            args.get("expected_version") if args.get("expected_version") is not None
            else adapter.get_state_version(_required(args, "branch_uid")),
            mode=args.get("mode", "Novel"),
            task=args.get("task", "scene_generation"),
            source_message_uid=args.get("source_message_uid"),
            source_swipe_uid=args.get("source_swipe_uid"),
            source_revision=args.get("source_revision"),
            parent_draft_uid=args.get("parent_draft_uid"),
            reason=args.get("reason", "generated candidate"),
            actor=args.get("actor", "assistant"),
            capture_fidelity=args.get("capture_fidelity", "raw_input"))
    if op == "list_freeform_drafts":
        return {"drafts": adapter.list_freeform_drafts(_required(args, "branch_uid"),
                                                       _required(args, "document_uid"))}
    if op == "create_freeform_draft":
        return adapter.create_freeform_draft(
            _required(args, "branch_uid"), _required(args, "document_uid"),
            _required(args, "content"), _required(args, "expected_version"),
            source_type=args.get("source_type", "manual"),
            parent_draft_uid=args.get("parent_draft_uid"), reason=args.get("reason", ""),
            actor=args.get("actor", "user"), metadata=args.get("metadata"))
    if op in ("review_freeform_draft", "reject_freeform_draft", "accept_freeform_draft"):
        method = getattr(adapter, op)
        return method(_required(args, "branch_uid"), _required(args, "document_uid"),
            _required(args, "draft_uid"),
            args.get("expected_version") if args.get("expected_version") is not None
            else adapter.get_state_version(_required(args, "branch_uid")),
            reason=args.get("reason", ""), actor=args.get("actor", "user"))
    if op == "enqueue_memory_extraction":
        branch_uid = _required(args, "branch_uid")
        expected_version = args.get("expected_version")
        if expected_version is None:
            expected_version = adapter.get_state_version(branch_uid)
        return adapter.enqueue_memory_extraction(
            branch_uid, _required(args, "target_type"), _required(args, "target_uid"),
            _required(args, "draft_uid"), _required(args, "source_message_uid"),
            _required(args, "source_swipe_uid"), _required(args, "source_revision"),
            _required(args, "source_content_hash"), expected_version,
            profile_id=args.get("profile_id", "default"),
            profile_version=args.get("profile_version", "1"))
    if op == "enqueue_summary_generation":
        branch_uid = _required(args, "branch_uid")
        expected_version = args.get("expected_version")
        if expected_version is None: expected_version = adapter.get_state_version(branch_uid)
        return adapter.enqueue_summary_generation(branch_uid, _required(args, "target_type"),
            _required(args, "target_uid"), _required(args, "draft_uid"), expected_version,
            summary_kind=args.get("summary_kind", "detailed"), profile_id=args.get("profile_id", "summary"),
            profile_version=args.get("profile_version", "1"))
    if op == "get_chapter_synopsis_dispatch":
        return adapter.get_chapter_synopsis_dispatch()
    if op == "set_chapter_synopsis_dispatch":
        if "enabled" not in args:
            raise StorageError("missing required argument: enabled")
        return adapter.set_chapter_synopsis_dispatch(
            args["enabled"], args.get("profile_id", "summary"),
            args.get("profile_version", "1"))
    if op == "record_memory_task_observation":
        duration = args.get("duration_ms")
        if isinstance(duration, bool) or not isinstance(duration, (int, float)):
            raise StorageError("duration_ms must be a finite nonnegative number")
        for flag in ("schema_valid", "timed_out", "quarantined", "provider_unreachable"):
            if flag in args and type(args[flag]) is not bool:
                raise StorageError(flag + " must be a boolean")
        output_text = args.get("output_text", "")
        if not isinstance(output_text, str) or len(output_text) > 65536:
            raise StorageError("output_text must be a string no longer than 65536 characters")
        from novelforge_runtime.observer_facade import RuntimeObserverFacade
        observer = RuntimeObserverFacade(os.environ.get("NOVELFORGE_DB_PATH", ""))
        try:
            return observer.on_llm_task_finished(
                duration_ms=float(duration), schema_valid=args.get("schema_valid", False),
                timed_out=args.get("timed_out", False),
                quarantined=args.get("quarantined", False),
                provider_unreachable=args.get("provider_unreachable", False),
                output_text=output_text[:8192])
        finally:
            observer.close()
    if op == "claim_memory_task":
        return adapter.claim_memory_task()
    if op == "heartbeat_memory_task":
        return {"renewed": adapter.heartbeat_memory_task(
            _required(args, "task_uid"), _required(args, "lease_token"))}
    if op == "retry_memory_task":
        return {"retried": adapter.retry_memory_task(
            _required(args, "task_uid"), _required(args, "lease_token"),
            args.get("error", "worker failure"))}
    if op == "quarantine_memory_task":
        return {"quarantined": adapter.quarantine_memory_task(
            _required(args, "task_uid"), _required(args, "lease_token"),
            _required(args, "reason"))}
    if op == "complete_memory_task":
        result = args.get("result")
        if not isinstance(result, dict):
            raise StorageError("result must be a JSON object")
        return adapter.complete_memory_task(
            _required(args, "task_uid"), _required(args, "lease_token"), result)
    if op == "cancel_stale_memory_tasks":
        return {"cancelled": adapter.cancel_stale_memory_tasks(args.get("branch_uid"))}
    if op == "replay_quarantined_memory_task":
        return adapter.replay_quarantined_memory_task(
            _required(args, "task_uid"), _required(args, "actor"))
    if op == "on_swipe":
        adapter.on_swipe(_required(args, "message_uid"), _required(args, "active_swipe_uid"))
        return {"status": "updated"}
    if op == "on_edit":
        adapter.on_edit(_required(args, "message_uid"), _required(args, "new_revision"))
        return {"status": "updated"}
    if op == "on_swipe_delete":
        adapter.on_swipe_delete(_required(args, "message_uid"),
            _required(args, "deleted_swipe_uid"), _required(args, "active_swipe_uid"))
        return {"status": "swipe_tombstoned"}
    if op == "on_delete":
        adapter.on_delete(_required(args, "message_uid"))
        return {"status": "tombstoned"}
    raise StorageError(f"unsupported operation: {op}")


def main():
    db_path = os.environ.get("NOVELFORGE_DB_PATH")
    registry_path = os.environ.get("NOVELFORGE_REGISTRY_PATH", str(REPO_ROOT / "novelforge_fields.registry.json"))
    if not db_path:
        raise RuntimeError("NOVELFORGE_DB_PATH must be set by the local server plugin")
    registry_file = Path(registry_path).resolve()
    if not registry_file.is_file():
        raise RuntimeError(f"NovelForge Registry not found: {registry_file}")
    Path(db_path).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)
    with registry_file.open("r", encoding="utf-8") as stream:
        registry = json.load(stream)
    adapter = Adapter(str(Path(db_path).expanduser()), registry)
    try:
        for line in sys.stdin:
            if not line.strip():
                continue
            request_id = None
            try:
                request = json.loads(line)
                request_id = request.get("id")
                op = request.get("op")
                args = request.get("args") or {}
                if not isinstance(args, dict):
                    raise StorageError("args must be a JSON object")
                result = _dispatch(adapter, op, args)
                response = {"id": request_id, "ok": True, "result": result}
            except Exception as exc:
                response = {"id": request_id, "ok": False,
                            "error": {"type": type(exc).__name__, "message": str(exc)}}
            sys.stdout.write(json.dumps(response, ensure_ascii=False, default=str) + "\n")
            sys.stdout.flush()
    finally:
        adapter.close()


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"NovelForge worker startup failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise