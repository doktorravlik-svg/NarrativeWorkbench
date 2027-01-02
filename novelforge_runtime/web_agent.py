"""Agent-role/report HTTP handlers extracted from web.py (R4g).

Covers /api/agent-roles, /api/agent-roles/status, /api/agent-roles/run|cancel,
and /api/agent-reports (list/detail/save). Route semantics are preserved;
handlers take explicit dependencies.
"""
from __future__ import annotations

import threading
import time
import uuid

from .agent_roles import AgentRoleRunner
from .web_helpers import (
    AgentRoleCapacityError,
    MAX_AGENT_REPORT_CACHE,
    MAX_AGENT_ROLE_JOBS,
    MAX_CONCURRENT_AGENT_ROLE_JOBS,
)


def _web_attr(name, default=None):
    """Resolve patchable names from novelforge_runtime.web for test compat."""
    import sys

    web = sys.modules.get("novelforge_runtime.web")
    if web is not None and hasattr(web, name):
        return getattr(web, name)
    return default


def handle_agent_roles_get(handler) -> None:
    handler._send(200, {"ok": True, "roles": _web_attr("AgentRoleRunner", AgentRoleRunner).list_roles()})


def handle_agent_reports_list_get(handler, adapter, query) -> None:
    branch_uid = (query.get("branch_uid") or [""])[0]
    role_id = (query.get("role_id") or [None])[0]
    limit = handler._query_int(query, "limit", 50, 1, 500)
    if not branch_uid:
        raise ValueError("branch_uid is required")
    handler._send(200, {"ok": True, "reports": adapter.list_agent_reports(
        branch_uid, role_id=role_id, limit=limit)})


def handle_agent_report_detail_get(handler, adapter, parsed, query) -> None:
    report_uid = parsed.path.rsplit("/", 1)[-1]
    if not report_uid:
        raise ValueError("report_uid is required")
    branch_uid = (query.get("branch_uid") or [""])[0]
    if not branch_uid:
        raise ValueError("branch_uid is required")
    handler._send(200, {"ok": True, "report": adapter.get_agent_report(branch_uid, report_uid)})


def handle_agent_roles_status_get(handler, jobs, query) -> None:
    request_uid = (query.get("request_uid") or [""])[0]
    if not request_uid:
        raise ValueError("request_uid is required")
    with jobs.agent_role_jobs_lock:
        job = jobs.agent_role_jobs.get(request_uid)
        if job is None:
            handler._send(404, {"ok": False, "error": "unknown Agent Role request"})
            return
        snapshot = {key: value for key, value in job.items()
                    if key not in ("cancel_event", "result")}
        if job.get("state") == "completed":
            snapshot["agent_role"] = job.get("result")
    handler._send(200, {"ok": True, "job": snapshot})


def handle_agent_report_save_post(handler, adapter, jobs, data) -> None:
    request_uid = data.get("request_uid")
    if not isinstance(request_uid, str) or not request_uid.strip():
        raise ValueError("request_uid is required")
    with jobs.agent_report_cache_lock:
        cached = jobs.agent_report_cache.get(request_uid)
        if cached is not None and time.monotonic() - cached[0] > 1800:
            jobs.agent_report_cache.pop(request_uid, None)
            cached = None
        if cached is None:
            raise ValueError("no unexpired server-generated report for request_uid")
        if cached[1].get("persisted"):
            raise ValueError("report already saved")
        if len(cached) > 2 and cached[2]:
            raise ValueError("report save already in progress")
        # Claim the save under the lock so a double-click or a
        # concurrent retry cannot persist twice. The entry is
        # only evicted after a successful adapter save below:
        # a transient DB failure keeps the generated report
        # cached and retryable instead of losing it.
        jobs.agent_report_cache[request_uid] = (cached[0], cached[1], True)
        report_to_save = cached[1]
    try:
        saved = adapter.save_agent_report(report_to_save)
    except Exception:
        with jobs.agent_report_cache_lock:
            current = jobs.agent_report_cache.get(request_uid)
            if current is not None and len(current) > 2 and current[2]:
                jobs.agent_report_cache[request_uid] = (current[0], current[1], False)
        raise
    with jobs.agent_report_cache_lock:
        jobs.agent_report_cache.pop(request_uid, None)
    handler._send(201, {"ok": True, "report": saved})


def handle_agent_role_cancel_post(handler, runtime, jobs, data) -> None:
    request_uid = data.get("request_uid")
    if not isinstance(request_uid, str) or not request_uid.strip():
        raise ValueError("request_uid is required")
    requested = False
    with jobs.agent_role_jobs_lock:
        job = jobs.agent_role_jobs.get(request_uid)
        if job is not None and job.get("state") not in ("completed", "failed", "cancelled"):
            job["cancel_event"].set()
            job["cancel_requested"] = True
            requested = True
    cancelled = runtime.cancel_generation(request_uid)
    handler._send(200, {"ok": True, "request_uid": request_uid,
                        "cancelled": bool(cancelled or requested)})


def handle_agent_role_run_post(handler, adapter, runtime, jobs, data) -> None:
    role_id = data.get("role_id")
    branch_uid = data.get("branch_uid")
    prompt = data.get("prompt")
    if not isinstance(role_id, str) or not role_id:
        raise ValueError("role_id is required")
    if role_id not in {item["role_id"] for item in _web_attr("AgentRoleRunner", AgentRoleRunner).list_roles()}:
        raise ValueError("unknown role_id")
    if not isinstance(branch_uid, str) or not branch_uid.strip():
        raise ValueError("branch_uid is required")
    if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 20000:
        raise ValueError("prompt must contain 1-20000 characters")
    target_type = data.get("target_type", "freeform")
    if target_type not in ("freeform", "scene", "chapter"):
        raise ValueError("target_type must be freeform, scene or chapter")
    scene_tags = data.get("scene_tags")
    if scene_tags is not None and (
        not isinstance(scene_tags, list) or any(
            not isinstance(item, str) or not item.strip() for item in scene_tags
        )
    ):
        raise ValueError("scene_tags must be an array of non-empty strings")
    auto_match_tags = data.get("auto_match_tags")
    if auto_match_tags is not None and not isinstance(auto_match_tags, bool):
        raise ValueError("auto_match_tags must be a boolean")
    request_uid = data.get("request_uid") or ("nfrole-" + uuid.uuid4().hex)
    if not isinstance(request_uid, str) or not request_uid.strip() or len(request_uid) > 128:
        raise ValueError("request_uid must be 1-128 characters")
    participants = data.get("participants", [])
    if not isinstance(participants, list) or any(
        not isinstance(item, str) or not item.strip() for item in participants
    ):
        raise ValueError("participants must be an array of non-empty strings")
    target_uid = data.get("target_uid")
    source_draft_uid = data.get("source_draft_uid")
    if target_uid is not None and (not isinstance(target_uid, str) or not target_uid.strip()):
        raise ValueError("target_uid must be non-empty text when supplied")
    if source_draft_uid is not None and (
        not isinstance(source_draft_uid, str) or not source_draft_uid.strip()
    ):
        raise ValueError("source_draft_uid must be non-empty text when supplied")
    if source_draft_uid and not target_uid:
        raise ValueError("source_draft_uid requires target_uid")
    mode = data.get("mode", "Novel")
    mode = {"novel": "Novel", "co_writer": "Co-writer",
            "universal": "Universal"}.get(mode, mode)
    if mode not in ("Novel", "Co-writer", "Universal"):
        raise ValueError("mode must be Novel, Co-writer or Universal")
    context_budget = data.get("context_budget")
    if context_budget is not None and (
        isinstance(context_budget, bool) or not isinstance(context_budget, int)
        or not 1 <= context_budget <= 100000
    ):
        raise ValueError("context_budget must be an integer between 1 and 100000")
    scene_window = data.get("scene_window", 1)
    if isinstance(scene_window, bool) or not isinstance(scene_window, int) or not 1 <= scene_window <= 8:
        raise ValueError("scene_window must be an integer between 1 and 8")
    for flag in ("stream", "include_notes", "include_beats"):
        if flag in data and not isinstance(data[flag], bool):
            raise ValueError(flag + " must be a boolean")
    # Freeform has no structural POV; ignore any stale scene value.
    pov_char = data.get("pov_char")
    if target_type == "freeform":
        pov_char = None
    data["pov_char"] = pov_char
    output_lang = data.get("output_lang")
    if output_lang is not None and (not isinstance(output_lang, str)
                                    or not output_lang.strip()
                                    or len(output_lang.strip()) > 100):
        raise ValueError("output_lang must be text of 1-100 characters")
    for field in ("title", "task", "pov_char", "output_lang"):
        value = data.get(field)
        if value is not None and not isinstance(value, str):
            raise ValueError(field + " must be text")
    profile_override = data.get("profile_override")
    if profile_override is not None and not isinstance(profile_override, dict):
        raise ValueError("profile_override must be an object")
    allowed_profile_keys = {
        "temperature", "top_p", "top_k", "min_p", "top_nsigma",
        "adaptive_target", "max_tokens", "rep_pen", "rep_pen_range",
        "dry_multiplier", "dry_base", "dry_allowed_length",
        "dry_penalty_last_n", "xtc_threshold", "xtc_probability",
        "dynatemp_range", "dynatemp_exponent", "reasoning_effort",
        "reasoning_control", "reasoning_trigger", "thinking_budget",
        "cache_prompt", "presence_penalty", "frequency_penalty", "stop", "seed",
    }
    if profile_override is not None and set(profile_override) - allowed_profile_keys:
        raise ValueError("profile_override contains unsupported keys")
    # §6.2 preset binding for the writer role (explicit ->
    # preset_by_role[role] -> preset_uid); report roles ignore it.
    _preset_uid, _preset_reason, _preset_core, _preset_profile = handler._resolve_preset_for(
        data, role_id=role_id, scene_tags=scene_tags, auto_match_tags=auto_match_tags)
    runner = _web_attr("AgentRoleRunner", AgentRoleRunner)(runtime)
    job = {
        "request_uid": request_uid, "role_id": role_id, "branch_uid": branch_uid,
        "state": "queued", "phase": "queued", "progress_chars": 0,
        "preview": "", "created_at": time.time(), "cancel_requested": False,
        "cancel_event": threading.Event(), "result": None, "error": None,
    }
    with jobs.agent_role_jobs_lock:
        # Prune terminal jobs (oldest first) until there is room
        # for the new one. The previous loop removed at most one
        # entry per run, so up to MAX-1 finished jobs — each
        # holding a full generated result — lingered in memory.
        for old_uid in list(jobs.agent_role_jobs):
            if len(jobs.agent_role_jobs) < MAX_AGENT_ROLE_JOBS:
                break
            old_job = jobs.agent_role_jobs[old_uid]
            if old_job.get("state") in ("completed", "failed", "cancelled"):
                jobs.agent_role_jobs.pop(old_uid, None)
        active_count = sum(1 for item in jobs.agent_role_jobs.values()
                           if item.get("state") not in ("completed", "failed", "cancelled"))
        if active_count >= MAX_CONCURRENT_AGENT_ROLE_JOBS:
            raise AgentRoleCapacityError("maximum concurrent Agent Role jobs reached")
        if request_uid in jobs.agent_role_jobs:
            raise ValueError("request_uid is already in use")
        with jobs.agent_report_cache_lock:
            cached = jobs.agent_report_cache.get(request_uid)
            if cached is not None and time.monotonic() - cached[0] > 1800:
                jobs.agent_report_cache.pop(request_uid, None)
                cached = None
            if cached is not None:
                raise ValueError("request_uid is already in use")
        if len(jobs.agent_role_jobs) >= MAX_AGENT_ROLE_JOBS:
            raise AgentRoleCapacityError("Agent Role job history is full; retry after terminal jobs are pruned")
        jobs.agent_role_jobs[request_uid] = job

    def run_role_job():
        def progress_update(accumulated):
            value = accumulated if isinstance(accumulated, str) else str(accumulated)
            with jobs.agent_role_jobs_lock:
                current = jobs.agent_role_jobs.get(request_uid)
                if current is not None:
                    current["state"] = "running"
                    current["phase"] = "generating"
                    current["progress_chars"] = len(value)
                    current["preview"] = value[-1600:]
        try:
            with jobs.agent_role_jobs_lock:
                jobs.agent_role_jobs[request_uid]["state"] = "running"
                jobs.agent_role_jobs[request_uid]["phase"] = "preparing_context"
            result = runner.run(
                role_id, branch_uid, prompt, target_type=target_type,
                target_uid=target_uid or None,
                source_draft_uid=source_draft_uid or None,
                mode=mode, pov_char=data.get("pov_char") or None,
                participants=participants, context_budget=context_budget,
                profile_override=profile_override, request_uid=request_uid,
                stream=bool(data.get("stream", True)), on_update=progress_update,
                cancel_event=job["cancel_event"],
                title=data.get("title", "Untitled NovelForge Draft"),
                task=data.get("task", "scene_generation"),
                include_notes=bool(data.get("include_notes", True)),
                include_beats=bool(data.get("include_beats", False)),
                scene_window=scene_window,
                output_lang=(data.get("output_lang") or "").strip() or None,
                preset_uid=_preset_uid, preset_core=_preset_core,
                preset_profile=_preset_profile)
            # Finalize under the same lock used by the cancel endpoint.
            # This makes completion vs. cancellation a single atomic decision:
            # either cancellation wins and no report is cached, or completion
            # wins and later cancel requests see a terminal job.
            with jobs.agent_role_jobs_lock:
                current = jobs.agent_role_jobs.get(request_uid)
                if current is None:
                    return
                if job["cancel_event"].is_set():
                    current["state"] = "cancelled"
                    current["phase"] = "cancelled"
                    current["preview"] = ""
                    return
                if result.get("kind") == "report":
                    with jobs.agent_report_cache_lock:
                        jobs.agent_report_cache[request_uid] = (time.monotonic(), result)
                        # FIFO eviction, but never evict an entry whose
                        # save is currently claimed (in-flight): its
                        # handler must still be able to finish the save
                        # or reset the claim for a retry.
                        while len(jobs.agent_report_cache) > MAX_AGENT_REPORT_CACHE:
                            # Evict the first non-claimed entry
                            # (in-flight claims are skipped, not
                            # used as a reason to stop the whole
                            # loop) so the cache always drains.
                            victim = next((k for k in list(jobs.agent_report_cache)
                                           if not (len(jobs.agent_report_cache[k]) > 2
                                                   and jobs.agent_report_cache[k][2])), None)
                            if victim is None:
                                break
                            jobs.agent_report_cache.pop(victim, None)
                current["state"] = "completed"
                current["phase"] = "completed"
                current["result"] = result
                current["progress_chars"] = max(current["progress_chars"], len(
                    result.get("report", "") if result.get("kind") == "report" else ""))
                current["preview"] = ""
        except Exception as exc:
            with jobs.agent_role_jobs_lock:
                current = jobs.agent_role_jobs.get(request_uid)
                if current is not None:
                    current["state"] = "cancelled" if job["cancel_event"].is_set() else "failed"
                    current["phase"] = current["state"]
                    current["error"] = {"type": type(exc).__name__, "message": str(exc)}
                    current["preview"] = ""
        finally:
            with jobs.agent_role_jobs_lock:
                jobs.agent_role_threads.pop(request_uid, None)

    worker = threading.Thread(target=run_role_job, name="NovelForgeRole-" + request_uid[:24],
                              daemon=True)
    with jobs.agent_role_jobs_lock:
        jobs.agent_role_threads[request_uid] = worker
    worker.start()
    handler._send(202, {"ok": True, "request_uid": request_uid,
                        "job": {"state": "queued", "phase": "queued"}})
