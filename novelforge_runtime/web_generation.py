"""Generation/provider-test/draft-lifecycle HTTP handlers (R4j).

Covers /api/provider/test, /api/generate/cancel, /api/generate,
/api/drafts/manual, and /api/drafts/<uid>/<review|reject|accept>.
Route semantics are preserved; handlers take explicit dependencies.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
import uuid
from datetime import datetime, timezone

from novelforge_adapter.candidates import apply_regex_postprocessing
from .canon_extract import extract_after_accept
from .module_context import module_policy_readiness
from .narrative_style import compose_narrative_guidance


def _record_preset_change(adapter, branch_uid, preset_uid, reason, scene_tags=None):
    """Persist only actual automatic preset transitions in project metadata.

    The journal is bounded and uses the existing project metadata row;
    no second database or schema migration is introduced. A concurrent
    project edit may skip this advisory entry but never blocks writing.
    """
    if not isinstance(branch_uid, str) or not branch_uid.strip() or not preset_uid:
        return False
    try:
        hierarchy = adapter.get_writing_hierarchy(branch_uid) or {}
        project = hierarchy.get("project") or {}
        metadata = project.get("metadata") if isinstance(project, dict) else {}
        if isinstance(metadata, str):
            metadata = json.loads(metadata or "{}")
        if not isinstance(metadata, dict):
            metadata = {}
        mode = metadata.get("preset_mode", "semi_auto")
        if (mode == "manual" or reason == "manual_override"
                or not str(reason or "").startswith(("auto_tag:", "semi_auto_tag:", "auto_role:"))):
            return False
        journal = metadata.get("preset_change_journal")
        journal = list(journal) if isinstance(journal, list) else []
        previous_uid = journal[-1].get("new_uid") if journal and isinstance(journal[-1], dict) else metadata.get("preset_uid")
        if previous_uid == preset_uid:
            return False
        config_snapshot = {key: metadata.get(key) for key in
                           ("preset_mode", "preset_uid", "preset_by_role", "preset_rules")}
        config_hash = hashlib.sha256(json.dumps(
            config_snapshot, sort_keys=True, ensure_ascii=False,
            separators=(",", ":")).encode("utf-8")).hexdigest()
        version = adapter.get_state_version(branch_uid)
        entry = {
            "event_id": "preset-" + uuid.uuid4().hex,
            "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "old_uid": previous_uid if isinstance(previous_uid, str) else "builtin_default",
            "new_uid": str(preset_uid)[:80],
            "project_default_uid": str(metadata.get("preset_uid") or "")[:80],
            "project_config_hash": config_hash,
            "reason": str(reason or "automatic")[:120],
            "mode": str(mode)[:20],
            "scene_tags": [str(tag)[:80] for tag in (scene_tags or [])[:20]
                           if isinstance(tag, str) and tag.strip()],
            "action": "auto_switch",
        }
        journal.append(entry)
        fields = {"preset_change_journal": journal[-100:]}
        adapter.update_project_metadata(branch_uid, fields, version)
        return True
    except Exception:
        # Journal is observability, not a prerequisite for generation.
        return False

def handle_provider_test_post(handler, runtime, data) -> None:
                started = time.monotonic()
                request_uid = "provider-probe-" + uuid.uuid4().hex
                provider_name = getattr(runtime.client, "provider_name", "custom")
                diagnostics = getattr(runtime.client, "diagnostics", None)
                try:
                    profile = dict(getattr(runtime, "profile", {}) or {})
                    # Fast probe: reasoning models need more tokens; standard
                    # chat models should reply with 1-2 tokens in ~150-300ms.
                    model_name = str(getattr(runtime, "model", "") or "")
                    is_reasoning = bool(getattr(runtime, "is_reasoning", False)) or bool(
                        re.search(r"(^|[-/])(r1|o1|o3|qwq|qwen3|gemma[- ]?4|thinking|reasoner)",
                                  model_name, re.IGNORECASE))
                    profile["max_tokens"] = 256 if is_reasoning else 16
                    messages = [{"role": "user", "content": "Reply with exactly OK."}]
                    prepare_profile = getattr(runtime, "prepare_profile", None)
                    if callable(prepare_profile):
                        profile, messages = prepare_profile(
                            profile_override={"max_tokens": profile["max_tokens"]},
                            messages=messages)
                    response = runtime.client.chat(
                        messages, model=runtime.model, profile=profile, stream=False,
                        request_uid=request_uid)
                    responded = isinstance(response, str) and bool(response.strip())
                    elapsed_ms = int((time.monotonic() - started) * 1000)
                    if diagnostics is not None:
                        diagnostics.record("provider_probe_completed", request_uid=request_uid, provider=provider_name,
                            model=runtime.model, elapsed_ms=elapsed_ms,
                            result_kind="non_empty" if responded else "empty")
                    if not responded:
                        handler._send(200, {"ok": True, "provider_test": {
                            "ok": False, "provider": provider_name, "model": runtime.model,
                            "elapsed_ms": elapsed_ms,
                            "error_type": "EmptyResponse",
                            "message": "Provider returned empty text (verify model is loaded or supports chat completions)",
                            "candidate_created": False, "manuscript_changed": False}})
                    else:
                        handler._send(200, {"ok": True, "provider_test": {
                            "ok": True, "provider": provider_name, "model": runtime.model,
                            "elapsed_ms": elapsed_ms, "response_received": responded,
                            "candidate_created": False, "manuscript_changed": False}})
                except Exception as exc:
                    elapsed_ms = int((time.monotonic() - started) * 1000)
                    if diagnostics is not None:
                        diagnostics.record("provider_probe_failed", request_uid=request_uid, provider=provider_name,
                            model=runtime.model, elapsed_ms=elapsed_ms,
                            error_type=type(exc).__name__)
                    message = str(exc)[:300]
                    handler._send(200, {"ok": True, "provider_test": {
                        "ok": False, "provider": provider_name, "model": runtime.model,
                        "elapsed_ms": elapsed_ms, "error_type": type(exc).__name__,
                        "message": message,
                        "candidate_created": False, "manuscript_changed": False}})

def handle_generate_cancel_post(handler, runtime, data) -> None:
                request_uid = data.get("request_uid")
                if not isinstance(request_uid, str) or not request_uid.strip():
                    raise ValueError("request_uid is required")
                cancelled = runtime.cancel_generation(request_uid)
                handler._send(200, {"ok": True, "request_uid": request_uid, "cancelled": cancelled})

def handle_generate_post(handler, adapter, runtime, data) -> None:
                branch_uid = data.get("branch_uid")
                target_uid = data.get("target_uid") or data.get("document_uid")
                target_type = data.get("target_type", "freeform")
                prompt = data.get("prompt")
                if not all(isinstance(x, str) and x.strip() for x in (branch_uid, target_uid, prompt)):
                    raise ValueError("branch_uid, target_uid and prompt are required")
                _mp = module_policy_readiness(adapter, branch_uid)
                if _mp.get("configured") and not _mp.get("ready"):
                    handler._send(422, {
                        "ok": False,
                        "error": {
                            "type": "ModulePolicyNotReady",
                            "message": "module policy is not ready: missing required modules: "
                                       + ", ".join(_mp.get("missing_required") or []),
                            "missing_required": _mp.get("missing_required") or [],
                        },
                    })
                    return
                if target_type not in ("freeform", "scene", "chapter"):
                    raise ValueError("target_type must be freeform, scene or chapter")
                mode = data.get("mode", "Novel")
                mode = {"novel": "Novel", "co_writer": "Co-writer",
                        "universal": "Universal"}.get(mode, mode)
                # Freeform has no structural POV; ignore any stale scene value.
                pov_char = data.get("pov_char")
                if pov_char is not None and not isinstance(pov_char, str):
                    raise ValueError("pov_char must be text")
                if target_type == "freeform":
                    pov_char = None
                output_lang = data.get("output_lang")
                if output_lang is not None and (not isinstance(output_lang, str)
                                                or not output_lang.strip()
                                                or len(output_lang.strip()) > 100):
                    raise ValueError("output_lang must be text of 1-100 characters")
                selected = data.get("selected_draft_uid") or None
                task = "revision" if selected else data.get("task", "scene_generation")
                request_uid = data.get("request_uid")
                if request_uid is not None and (not isinstance(request_uid, str) or not request_uid.strip() or len(request_uid) > 128):
                    raise ValueError("request_uid must be 1-128 characters")
                continue_from_draft_uid = data.get("continue_from_draft_uid") or None
                continue_prefix = data.get("continue_prefix") or None
                if continue_prefix is not None and not isinstance(continue_prefix, str):
                    raise ValueError("continue_prefix must be text")
                steering_note = data.get("steering_note")
                if steering_note is not None and not isinstance(steering_note, str):
                    raise ValueError("steering_note must be text")
                narrative_settings = data.get("narrative_settings")
                if narrative_settings is not None:
                    if not isinstance(narrative_settings, dict):
                        raise ValueError("narrative_settings must be an object")
                    allowed_narrative_keys = {
                        "enabled", "style_id", "genre_id", "tone_id", "intensity",
                        "dimensions", "custom_instruction",
                    }
                    if set(narrative_settings) - allowed_narrative_keys:
                        raise ValueError("narrative_settings contains unsupported keys")
                    # Validate before provider work and before any draft mutation.
                    compose_narrative_guidance(**narrative_settings)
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
                # Phase 7: user regex rules are validated at the HTTP
                # boundary (400 with the offending rule index) before
                # any generation work; the runtime applies them before
                # Candidate persistence.
                regex_post_rules = data.get("regex_post_rules")
                if regex_post_rules is not None:
                    if not isinstance(regex_post_rules, list):
                        raise ValueError("regex_post_rules must be a list")
                    apply_regex_postprocessing("", regex_post_rules)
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
                # §6.2: preset binding (explicit uid -> role -> project
                # metadata) resolved BEFORE generation; unknown explicit
                # uids fail soft to the runtime default core (uid still
                # recorded in provenance for honesty).
                _preset_uid, _preset_reason, _preset_core, _preset_profile = handler._resolve_preset_for(
                    data, scene_tags=scene_tags, auto_match_tags=auto_match_tags)
                _record_preset_change(adapter, branch_uid, _preset_uid, _preset_reason, scene_tags)
                result = runtime.generate(branch_uid, prompt, mode=mode, task=task,
                    target_type=target_type, target_uid=target_uid,
                    title=data.get("title", "Untitled NovelForge Draft"),
                    selected_draft_uid=selected, parent_draft_uid=selected,
                    pov_char=pov_char,
                    output_lang=(output_lang or "").strip() or None,
                    include_notes=bool(data.get("include_notes", True)),
                    include_beats=bool(data.get("include_beats", False)),
                    request_uid=request_uid, profile_override=profile_override,
                    regex_post_rules=regex_post_rules,
                    core_source=_preset_core, preset_uid=_preset_uid,
                    preset_profile=_preset_profile,
                    continue_from_draft_uid=continue_from_draft_uid,
                    continue_prefix=continue_prefix, steering_note=steering_note,
                    narrative_settings=narrative_settings)
                handler._send(200, {"ok": True, "generation": result, "preset_reason": _preset_reason})

def handle_drafts_manual_post(handler, adapter, data) -> None:
                branch_uid = data.get("branch_uid")
                target_uid = data.get("target_uid") or data.get("document_uid")
                target_type = data.get("target_type", "freeform")
                content = data.get("content")
                # Strict: UI always sends freeform/scene/chapter; anything else
                # must not fall through to create_draft (adapter raises
                # StorageError -> 422) — fail fast with 400 at the boundary.
                if target_type not in ("freeform", "scene", "chapter"):
                    raise ValueError("target_type must be freeform, scene or chapter")
                if not all(isinstance(x, str) and x.strip() for x in (branch_uid, target_uid, content)):
                    raise ValueError("branch_uid, target_uid and non-empty content are required")
                version = adapter.get_state_version(branch_uid)
                kwargs = {"source_type": "revision" if data.get("parent_draft_uid") else "manual",
                    "parent_draft_uid": data.get("parent_draft_uid") or None,
                    "reason": data.get("reason", "manual author edit"), "actor": "standalone_ui"}
                result = (adapter.create_freeform_draft(branch_uid, target_uid, content, version, **kwargs)
                          if target_type == "freeform" else
                          adapter.create_draft(branch_uid, target_type, target_uid, content, version, **kwargs))
                handler._send(201, {"ok": True, "draft": result, "state_version": adapter.get_state_version(branch_uid)})

def handle_draft_action_post(handler, adapter, data) -> None:
                parts = handler.path.strip("/").split("/")
                if len(parts) != 4 or parts[0] != "api" or parts[1] != "drafts":
                    handler._send(404, {"ok": False, "error": "not found"})
                    return
                draft_uid, action = parts[2], parts[3]
                if action not in ("review", "reject", "accept"):
                    handler._send(404, {"ok": False, "error": "not found"})
                    return
                branch_uid = data.get("branch_uid")
                target_uid = data.get("target_uid") or data.get("document_uid")
                target_type = data.get("target_type", "freeform")
                # Strict: UI always sends freeform/scene/chapter; anything else
                # must not fall through to getattr(adapter, "..._draft") below
                # (adapter raises StorageError -> 422) — fail fast with 400.
                if target_type not in ("freeform", "scene", "chapter"):
                    raise ValueError("target_type must be freeform, scene or chapter")
                if not branch_uid or not target_uid:
                    raise ValueError("branch_uid and target_uid are required")
                expected_version = data.get("expected_version")
                if type(expected_version) is not int or expected_version < 0:
                    raise ValueError("expected_version must be a nonnegative integer")
                method = (getattr(adapter, action + "_freeform_draft") if target_type == "freeform"
                          else getattr(adapter, action + "_draft"))
                args = ((branch_uid, target_uid, draft_uid, expected_version)
                        if target_type == "freeform" else
                        (branch_uid, target_type, target_uid, draft_uid, expected_version))
                canon_extract = data.get("canon_extract")
                if canon_extract is not None and not isinstance(canon_extract, bool):
                    raise ValueError("canon_extract must be a boolean")
                result = method(*args, reason=data.get("reason", ""), actor="standalone_ui")
                # Phase 5: deterministic Canon Extract runs only AFTER the
                # Accept transaction committed; failures never roll it back.
                canon_extract_status = None
                if action == "accept":
                    canon_extract_status = extract_after_accept(
                        adapter, branch_uid, target_type, target_uid, draft_uid,
                        adapter.get_state_version(branch_uid),
                        actor="standalone_ui", force=bool(canon_extract))
                handler._send(200, {"ok": True, "draft": result,
                                 "canon_extract": canon_extract_status})
