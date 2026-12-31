"""Canon/review/extract/rewrite/continuity-lint HTTP handlers (R4i).

Covers canon proposal list/review/apply, canon-extract and rewrite background
jobs/status, and continuity lint. Route semantics are preserved; handlers take
explicit dependencies.
"""
from __future__ import annotations

import threading
import time
import uuid

from .canon_extract import CANON_EXTRACT_LANGS, run_llm_canon_extract
from .declared_continuity_module import (
    lint_author_declared_continuity,
    lint_branch_ledger,
)
from .rewrite import run_inline_rewrite, validate_rewrite_request
from .web_helpers import AgentRoleCapacityError

MAX_CANON_EXTRACT_JOBS = 20
MAX_REWRITE_JOBS = 20


def handle_canon_extract_status_get(handler, jobs, query) -> None:
    request_uid = (query.get("request_uid") or [""])[0]
    if not request_uid:
        raise ValueError("request_uid is required")
    with jobs.canon_extract_jobs_lock:
        job = jobs.canon_extract_jobs.get(request_uid)
        if job is None:
            handler._send(404, {"ok": False, "error": "unknown Canon Extract request"})
            return
        snapshot = {key: value for key, value in job.items()
                    if key not in ("cancel_event",)}
    handler._send(200, {"ok": True, "job": snapshot})


def handle_rewrite_status_get(handler, jobs, query) -> None:
    request_uid = (query.get("request_uid") or [""])[0]
    if not request_uid:
        raise ValueError("request_uid is required")
    with jobs.rewrite_jobs_lock:
        job = jobs.rewrite_jobs.get(request_uid)
        if job is None:
            handler._send(404, {"ok": False, "error": "unknown Rewrite request"})
            return
        snapshot = {key: value for key, value in job.items()
                    if key not in ("cancel_event",)}
    handler._send(200, {"ok": True, "job": snapshot})


def handle_canon_proposals_get(handler, adapter, query) -> None:
    branch_uid = (query.get("branch_uid") or [""])[0]
    status = (query.get("status") or [None])[0]
    target_type = (query.get("target_type") or [None])[0]
    target_uid = (query.get("target_uid") or [None])[0]
    if not branch_uid:
        raise ValueError("branch_uid is required")
    handler._send(200, {"ok": True, "proposals": adapter.list_canon_proposals(
        branch_uid, status=status, target_type=target_type, target_uid=target_uid)})


def handle_canon_proposals_post(handler, adapter, data) -> None:
    branch_uid = data.get("branch_uid")
    action = data.get("action")
    expected = data.get("expected_version")
    if not isinstance(branch_uid, str) or not branch_uid:
        raise ValueError("branch_uid is required")
    if isinstance(expected, bool) or not isinstance(expected, int):
        raise ValueError("expected_version must be an integer")
    proposal_uid = data.get("proposal_uid")
    reason = data.get("reason", "")
    if not isinstance(reason, str):
        raise ValueError("reason must be text")
    user_correction = data.get("user_correction", False)
    if not isinstance(user_correction, bool):
        raise ValueError("user_correction must be a boolean")
    if action == "extract":
        for key in ("target_type", "target_uid", "draft_uid"):
            if not isinstance(data.get(key), str) or not data[key].strip():
                raise ValueError(key + " is required")
        if data["target_type"] not in ("freeform", "scene", "chapter"):
            raise ValueError("target_type must be freeform, scene or chapter")
        result = adapter.create_canon_proposals_from_candidate(
            branch_uid, data["target_type"], data["target_uid"],
            data["draft_uid"], expected, actor="standalone_ui",
            user_correction=user_correction)
    elif action == "extract_records":
        for key in ("target_type", "target_uid", "draft_uid"):
            if not isinstance(data.get(key), str) or not data[key].strip():
                raise ValueError(key + " is required")
        if data["target_type"] not in ("freeform", "scene", "chapter"):
            raise ValueError("target_type must be freeform, scene or chapter")
        records = data.get("records")
        if not isinstance(records, list) or len(records) > 100:
            raise ValueError("records must be an array of at most 100 items")
        if not reason.strip():
            raise ValueError("reason is required to save a fact as Canon Proposal")
        result = adapter.create_canon_proposals_from_records(
            branch_uid, data["target_type"], data["target_uid"],
            data["draft_uid"], records, expected,
            actor="standalone_ui", rationale=reason,
            user_correction=user_correction)
    elif action == "propose_ledger_policy":
        for key in ("target_type", "target_uid", "draft_uid", "target_record_uid", "visibility", "epistemic_role"):
            if not isinstance(data.get(key), str) or not data[key].strip():
                raise ValueError(key + " is required")
        if data["target_type"] not in ("freeform", "scene", "chapter"):
            raise ValueError("target_type must be freeform, scene or chapter")
        known_by = data.get("known_by", [])
        if not isinstance(known_by, list) or not all(isinstance(x, str) and x.strip() for x in known_by):
            raise ValueError("known_by must be an array of non-empty strings")
        if not reason.strip():
            raise ValueError("reason is required to propose a Ledger policy change")
        result = adapter.create_ledger_policy_proposal(
            branch_uid, data["target_type"], data["target_uid"],
            data["draft_uid"], data["target_record_uid"],
            data["visibility"], data["epistemic_role"],
            expected, known_by=known_by, actor="standalone_ui",
            rationale=reason, user_correction=user_correction)
    elif action == "review":
        if not isinstance(proposal_uid, str) or not proposal_uid.strip():
            raise ValueError("proposal_uid is required")
        decision = data.get("decision")
        if decision not in ("approved", "rejected"):
            raise ValueError("decision must be approved or rejected")
        result = adapter.review_canon_proposal(
            branch_uid, proposal_uid, decision, expected,
            reason=reason, actor="standalone_ui")
    elif action == "apply":
        if not isinstance(proposal_uid, str) or not proposal_uid.strip():
            raise ValueError("proposal_uid is required")
        result = adapter.apply_canon_proposal(
            branch_uid, proposal_uid, expected,
            reason=reason, actor="standalone_ui",
            user_correction=user_correction)
    else:
        raise ValueError("action must be extract, extract_records, propose_ledger_policy, review or apply")
    handler._send(200, {"ok": True, "result": result})


def handle_canon_extract_post(handler, runtime, adapter, jobs, data) -> None:
    branch_uid = data.get("branch_uid")
    target_type = data.get("target_type", "freeform")
    target_uid = data.get("target_uid")
    draft_uid = data.get("draft_uid")
    prompt = data.get("prompt") or ""
    extract_target_lang = data.get("target_lang")
    if not isinstance(branch_uid, str) or not branch_uid.strip():
        raise ValueError("branch_uid is required")
    if target_type not in ("freeform", "scene", "chapter"):
        raise ValueError("target_type must be freeform, scene or chapter")
    if not all(isinstance(x, str) and x.strip() for x in (target_uid, draft_uid)):
        raise ValueError("target_uid and draft_uid are required")
    if not isinstance(prompt, str) or len(prompt) > 20000:
        raise ValueError("prompt must be text of at most 20000 characters")
    if extract_target_lang is not None and (
            not isinstance(extract_target_lang, str)
            or len(extract_target_lang) > 16
            or (extract_target_lang.strip()
                and extract_target_lang.strip().lower()
                not in CANON_EXTRACT_LANGS)):
        raise ValueError("target_lang must be an ISO 639-1 code")
    request_uid = data.get("request_uid") or ("nfcanon-" + uuid.uuid4().hex)
    if not isinstance(request_uid, str) or not request_uid.strip() or len(request_uid) > 128:
        raise ValueError("request_uid must be 1-128 characters")
    job = {
        "request_uid": request_uid, "branch_uid": branch_uid,
        "target_type": target_type, "target_uid": target_uid,
        "draft_uid": draft_uid, "state": "queued", "phase": "queued",
        "created_at": time.time(), "cancel_requested": False,
        "cancel_event": threading.Event(), "result": None, "error": None,
    }
    with jobs.canon_extract_jobs_lock:
        for old_uid in list(jobs.canon_extract_jobs):
            if len(jobs.canon_extract_jobs) < MAX_CANON_EXTRACT_JOBS:
                break
            old_job = jobs.canon_extract_jobs[old_uid]
            if old_job.get("state") in ("completed", "failed", "cancelled"):
                jobs.canon_extract_jobs.pop(old_uid, None)
        if request_uid in jobs.canon_extract_jobs:
            raise ValueError("request_uid is already in use")
        if len(jobs.canon_extract_jobs) >= MAX_CANON_EXTRACT_JOBS:
            raise AgentRoleCapacityError("Canon Extract job history is full")
        jobs.canon_extract_jobs[request_uid] = job

    def run_canon_extract_job():
        with jobs.canon_extract_jobs_lock:
            current = jobs.canon_extract_jobs.get(request_uid)
            if current is not None:
                current["state"] = "running"
                current["phase"] = "extracting"
        try:
            result = run_llm_canon_extract(
                runtime, adapter, branch_uid, target_type,
                target_uid, draft_uid, prompt=prompt,
                cancel_event=job["cancel_event"],
                target_lang=extract_target_lang)
        except Exception as exc:
            with jobs.canon_extract_jobs_lock:
                current = jobs.canon_extract_jobs.get(request_uid)
                if current is not None:
                    current["state"] = ("cancelled" if job["cancel_event"].is_set()
                                        else "failed")
                    current["phase"] = current["state"]
                    current["error"] = {"type": type(exc).__name__,
                                        "message": str(exc)}
            return
        finally:
            with jobs.canon_extract_jobs_lock:
                jobs.canon_extract_threads.pop(request_uid, None)
        with jobs.canon_extract_jobs_lock:
            current = jobs.canon_extract_jobs.get(request_uid)
            if current is None:
                return
            if job["cancel_event"].is_set():
                current["state"] = "cancelled"
                current["phase"] = "cancelled"
                return
            current["state"] = "completed"
            current["phase"] = "completed"
            current["result"] = result

    worker = threading.Thread(target=run_canon_extract_job,
                              name="NovelForgeCanon-" + request_uid[:24],
                              daemon=True)
    with jobs.canon_extract_jobs_lock:
        jobs.canon_extract_threads[request_uid] = worker
    worker.start()
    handler._send(202, {"ok": True, "request_uid": request_uid,
                        "job": {"state": "queued", "phase": "queued"}})


def handle_rewrite_post(handler, runtime, jobs, data) -> None:
    # Phase 7 slice 4: local inline rewrite as a background
    # job (mirror of /api/canon-extract). Validation happens
    # BEFORE any provider call; the job only returns a
    # replacement — the client saves the spliced text as a
    # new child Candidate via /api/drafts/manual.
    fragment, instruction, dial = validate_rewrite_request(
        data.get("fragment"), data.get("instruction"),
        data.get("dial"))
    request_uid = data.get("request_uid") or ("nfrewrite-" + uuid.uuid4().hex)
    if not isinstance(request_uid, str) or not request_uid.strip() or len(request_uid) > 128:
        raise ValueError("request_uid must be 1-128 characters")
    job = {
        "request_uid": request_uid, "dial": dial,
        "state": "queued", "phase": "queued",
        "created_at": time.time(), "cancel_requested": False,
        "cancel_event": threading.Event(), "result": None, "error": None,
    }
    with jobs.rewrite_jobs_lock:
        for old_uid in list(jobs.rewrite_jobs):
            if len(jobs.rewrite_jobs) < MAX_REWRITE_JOBS:
                break
            old_job = jobs.rewrite_jobs[old_uid]
            if old_job.get("state") in ("completed", "failed", "cancelled"):
                jobs.rewrite_jobs.pop(old_uid, None)
        if request_uid in jobs.rewrite_jobs:
            raise ValueError("request_uid is already in use")
        if len(jobs.rewrite_jobs) >= MAX_REWRITE_JOBS:
            raise AgentRoleCapacityError("Rewrite job history is full")
        jobs.rewrite_jobs[request_uid] = job

    def run_rewrite_job():
        with jobs.rewrite_jobs_lock:
            current = jobs.rewrite_jobs.get(request_uid)
            if current is not None:
                current["state"] = "running"
                current["phase"] = "rewriting"
        try:
            result = run_inline_rewrite(
                runtime, fragment, instruction=instruction,
                dial=dial, cancel_event=job["cancel_event"])
        except Exception as exc:
            with jobs.rewrite_jobs_lock:
                current = jobs.rewrite_jobs.get(request_uid)
                if current is not None:
                    current["state"] = ("cancelled" if job["cancel_event"].is_set()
                                        else "failed")
                    current["phase"] = current["state"]
                    current["error"] = {"type": type(exc).__name__,
                                        "message": str(exc)}
            return
        finally:
            with jobs.rewrite_jobs_lock:
                jobs.rewrite_threads.pop(request_uid, None)
        with jobs.rewrite_jobs_lock:
            current = jobs.rewrite_jobs.get(request_uid)
            if current is None:
                return
            if job["cancel_event"].is_set():
                current["state"] = "cancelled"
                current["phase"] = "cancelled"
                return
            current["state"] = "completed"
            current["phase"] = "completed"
            current["result"] = result

    worker = threading.Thread(target=run_rewrite_job,
                              name="NovelForgeRewrite-" + request_uid[:24],
                              daemon=True)
    with jobs.rewrite_jobs_lock:
        jobs.rewrite_threads[request_uid] = worker
    worker.start()
    handler._send(202, {"ok": True, "request_uid": request_uid,
                        "job": {"state": "queued", "phase": "queued"}})


def handle_continuity_lint_post(handler, adapter, data) -> None:
    branch_uid = data.get("branch_uid")
    if not isinstance(branch_uid, str) or not branch_uid.strip():
        raise ValueError("branch_uid is required")
    scope = data.get("scope", "scene")
    if not isinstance(scope, str) or scope.strip() not in ("scene", "branch"):
        raise ValueError("scope must be 'scene' or 'branch'")
    scope = scope.strip()
    pov_char = data.get("pov_char")
    if pov_char is not None and not isinstance(pov_char, str):
        raise ValueError("pov_char must be text")
    expected_version = data.get("expected_version")
    if expected_version is not None and (isinstance(expected_version, bool) or not isinstance(expected_version, int)):
        raise ValueError("expected_version must be an integer")
    if scope == "branch":
        result = lint_branch_ledger(
            adapter,
            branch_uid.strip(),
            author_access=True,
            expected_version=expected_version,
            pov_char=pov_char,
        )
    else:
        scene_uid = data.get("scene_uid")
        if not isinstance(scene_uid, str) or not scene_uid.strip():
            raise ValueError("scene_uid is required")
        result = lint_author_declared_continuity(
            adapter,
            branch_uid.strip(),
            scene_uid.strip(),
            author_access=True,
            expected_version=expected_version,
            pov_char=pov_char,
        )
    handler._send(200, result)
