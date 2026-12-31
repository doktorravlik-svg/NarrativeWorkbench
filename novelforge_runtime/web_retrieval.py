"""Retrieval/search/context/module-policy HTTP handlers (R4k).

Covers context and search GET endpoints plus retrieval/module-policy/search
repair POST endpoints. Route semantics are preserved; handlers take explicit
dependencies.
"""
from __future__ import annotations

import json

from .core_prompt import build_core_prompt
from .module_context import preview_module_context
from .module_policy_host import preview_module_policy
from .retrieval_orchestrator import preview_retrieval
from .runtime import (
    apply_author_note,
    output_language_directive,
    resolve_author_note_for_generation,
    resolve_author_voice_sample,
    resolve_output_lang,
)


def handle_context_get(handler, adapter, runtime, query) -> None:
                branch_uid = (query.get("branch_uid") or [""])[0]
                if not branch_uid:
                    raise ValueError("branch_uid is required")
                object_type = (query.get("target_type") or [""])[0]
                target_uid = (query.get("target_uid") or [""])[0]
                # Empty/unknown target_type must not silently fall through to the
                # RP (L1-L5) context inside _build_context; "" alone is the
                # documented RP preview (no target selected).
                if object_type and object_type not in ("freeform", "scene", "chapter"):
                    raise ValueError("target_type must be freeform, scene or chapter")
                mode = (query.get("mode") or ["Universal"])[0]
                mode = {"novel": "Novel", "co_writer": "Co-writer",
                        "universal": "Universal", "rp": "RP"}.get(mode.lower(), mode)
                if mode not in ("Novel", "Co-writer", "Universal", "RP"):
                    raise ValueError("mode must be Novel, Co-writer, Universal or RP")
                budget = handler._query_int(query, "budget", 6000, 1, 100000)
                include_notes = (query.get("include_notes") or ["1"])[0] == "1"
                include_beats = (query.get("include_beats") or ["0"])[0] == "1"
                pov_char = (query.get("pov_char") or [""])[0].strip() or None
                if object_type == "freeform":
                    pov_char = None
                output_lang_explicit = (query.get("output_lang") or [""])[0].strip() or None
                output_lang_preview = resolve_output_lang(adapter, branch_uid, output_lang_explicit)
                context = runtime._build_context(branch_uid, mode, "context_preview",
                    object_type, target_uid, pov_char, [], budget, None, include_notes,
                    include_beats, 1)
                if context.get("fail_closed"):
                    raise ValueError(context.get("reason", "context preview failed"))
                safe_blocks = [{k: v for k, v in block.items() if not k.startswith("_")}
                               for block in context.get("blocks", [])]
                handler._send(200, {"ok": True, "context": {
                    "mode": mode, "budget": budget, "pov_char": pov_char,
                    "output_lang": output_lang_preview,
                    "estimated_tokens": context.get("est_tokens", 0),
                    "blocks": safe_blocks, "sources": context.get("source_map", context.get("sources", [])),
                    "dropped": context.get("dropped", []), "layers": context.get("layers", {})}})

def handle_context_preview_get(handler, adapter, runtime, query) -> None:
                branch_uid = (query.get("branch_uid") or [""])[0]
                if not branch_uid:
                    raise ValueError("branch_uid is required")
                object_type = (query.get("target_type") or [""])[0]
                target_uid = (query.get("target_uid") or [""])[0]
                if object_type and object_type not in ("freeform", "scene", "chapter"):
                    raise ValueError("target_type must be freeform, scene or chapter")
                mode = (query.get("mode") or ["Universal"])[0]
                mode = {"novel": "Novel", "co_writer": "Co-writer",
                        "universal": "Universal"}.get(mode, mode)
                budget = handler._query_int(query, "budget", 6000, 1, 100000)
                include_notes = (query.get("include_notes") or ["1"])[0] == "1"
                include_beats = (query.get("include_beats") or ["0"])[0] == "1"
                pov_char = (query.get("pov_char") or [""])[0].strip() or None
                if object_type == "freeform":
                    pov_char = None
                output_lang_explicit = (query.get("output_lang") or [""])[0].strip() or None
                output_lang = resolve_output_lang(adapter, branch_uid, output_lang_explicit)
                muted_raw = (query.get("muted") or [""])[0]
                muted = set(x.strip() for x in muted_raw.split(",") if x.strip()) if muted_raw else set()
                context = runtime._build_context(branch_uid, mode, "context_preview",
                    object_type, target_uid, pov_char, [], budget, None, include_notes,
                    include_beats, 1)
                if context.get("fail_closed"):
                    raise ValueError(context.get("reason", "context preview failed"))
                kept = [b for b in context.get("blocks", [])
                        if not (b.get("_source_id") or b.get("record_uid") or b.get("field_path")) in muted]
                # Assemble system-message parts exactly as runtime.generate() does.
                core_source = getattr(runtime, "core_source", None)
                system_parts = [build_core_prompt(core_source, mode=mode)]
                author_voice_sample = None
                try:
                    author_voice_sample = resolve_author_voice_sample(adapter, branch_uid)
                except ValueError:
                    author_voice_sample = None
                if author_voice_sample:
                    system_parts.append("[Author Voice Sample]\n" + author_voice_sample)
                def ctx_text(blocks):
                    if not blocks:
                        return ""
                    compact = [{"layer": b.get("_layer"), "type": b.get("rec_type"),
                                "field": b.get("field_path"), "value": b.get("now_value")}
                               for b in blocks]
                    return "NovelForge context records (use as continuity facts; do not quote this wrapper):\n" + json.dumps(
                        compact, ensure_ascii=False, separators=(",", ":"))
                context_text = ctx_text(kept)
                if context_text:
                    system_parts.append(context_text)
                if output_lang:
                    system_parts.append(output_language_directive(output_lang))
                # Use the same note resolver and role placement as live generation.
                author_note = resolve_author_note_for_generation(
                    adapter, branch_uid, object_type, target_uid, mode)
                preview_messages = [
                    {"role": "system", "content": "\n\n".join(system_parts)},
                    {"role": "user", "content": "[Generation prompt preview]"},
                ]
                apply_author_note(preview_messages, author_note)
                full = preview_messages[0]["content"]
                safe_blocks = [{k: v for k, v in b.items() if not k.startswith("_")}
                               for b in kept]
                parts = [{"name": "Core System Prompt", "content": system_parts[0] if system_parts else ""}]
                if author_voice_sample:
                    parts.append({"name": "Author Voice Sample", "content": "[Author Voice Sample]\n" + author_voice_sample})
                if context_text:
                    parts.append({"name": "Context Records", "content": context_text})
                if output_lang:
                    parts.append({"name": "Output Language Directive", "content": output_language_directive(output_lang)})
                if author_note and author_note.get("text"):
                    note_content = ("[Author's Note]\n" + author_note["text"]
                                    if author_note["role"] == "system" else author_note["text"])
                    parts.append({"name": "Author's Note (" + author_note["role"] + ")",
                                  "content": note_content})
                handler._send(200, {"ok": True, "preview": {
                    "mode": mode, "budget": budget, "pov_char": pov_char,
                    "output_lang": output_lang,
                    "estimated_tokens": context.get("est_tokens", 0),
                    "messages": preview_messages,
                    "muted_count": len(muted),
                    "parts": parts,
                    "full": full,
                    "blocks": safe_blocks,
                    "sources": context.get("source_map", context.get("sources", [])),
                    "dropped": context.get("dropped", []), "layers": context.get("layers", {})}})

def handle_search_get(handler, adapter, query) -> None:
                branch_uid = (query.get("branch_uid") or [""])[0]
                needle = (query.get("q") or [""])[0].strip()
                if not branch_uid:
                    raise ValueError("branch_uid is required")
                if not needle:
                    handler._send(200, {"ok": True, "results": []})
                    return
                limit = handler._query_int(query, "limit", 20, 1, 100)
                kinds = [k.strip() for k in (query.get("kinds") or [""])[0].split(",") if k.strip()]
                # Whitelist the FTS source_kind values the schema triggers can produce; the adapter
                # itself does not validate kinds, so an unknown value must
                # fail fast with 400 instead of a silent empty result set.
                _allowed_kinds = ("scene_draft", "chapter_draft", "freeform_draft", "scene_note", "ledger")
                if any(k not in _allowed_kinds for k in kinds):
                    raise ValueError("kinds must be a comma-separated subset of: " + ", ".join(_allowed_kinds))
                pov_char = (query.get("pov_char") or [""])[0] or None
                mode = (query.get("mode") or ["morphology"])[0].strip() or "morphology"
                if mode not in ("morphology", "literal"):
                    raise ValueError("mode must be morphology or literal")
                results = adapter.search_narrative(
                    branch_uid, needle, pov_char=pov_char, kinds=kinds or None, limit=limit, mode=mode)
                handler._send(200, {"ok": True, "results": results})

def handle_search_fts_inspect_get(handler, adapter, query) -> None:
                branch_uid = (query.get("branch_uid") or [""])[0]
                if not branch_uid:
                    raise ValueError("branch_uid is required")
                sample_limit = handler._query_int(query, "sample_limit", 20, 1, 200)
                result = adapter.inspect_fts_index(branch_uid, sample_limit=sample_limit)
                handler._send(200, {"ok": True, "inspect": result})

def handle_search_semantic_get(handler, adapter, query) -> None:
                # Phase 4: alias-boosted semantic-ish search over FTS5 (read-only).
                branch_uid = (query.get("branch_uid") or [""])[0]
                needle = (query.get("q") or [""])[0].strip()
                if not branch_uid:
                    raise ValueError("branch_uid is required")
                if not needle:
                    handler._send(200, {"ok": True, "results": []})
                    return
                limit = handler._query_int(query, "limit", 20, 1, 100)
                pov_char = (query.get("pov_char") or [""])[0] or None
                aliases = adapter.story_aliases(branch_uid, needle)
                expanded = needle + " " + " ".join(aliases) if aliases else needle
                results = adapter.search_narrative(branch_uid, expanded, pov_char=pov_char, limit=limit)
                for r in results:
                    r["matchedViaAlias"] = bool(aliases) and any(
                        a.lower() in str(r.get("title", "") + " " + r.get("body", "")).lower()
                        for a in aliases)
                handler._send(200, {"ok": True, "results": results, "aliases": aliases})

def handle_retrieval_preview_post(handler, adapter, data) -> None:
                branch_uid = data.get("branch_uid")
                if not isinstance(branch_uid, str) or not branch_uid.strip():
                    raise ValueError("branch_uid is required")
                query = data.get("query") or data.get("q") or ""
                if not isinstance(query, str):
                    raise ValueError("query must be text")
                mode = data.get("mode", "auto")
                if not isinstance(mode, str):
                    raise ValueError("mode must be text")
                pov_char = data.get("pov_char")
                if pov_char is not None and not isinstance(pov_char, str):
                    raise ValueError("pov_char must be text")
                participants = data.get("participants")
                if participants is not None and (not isinstance(participants, list) or any(not isinstance(x, str) for x in participants)):
                    raise ValueError("participants must be a list of strings")
                limit = data.get("limit", 10)
                if isinstance(limit, bool) or not isinstance(limit, int):
                    raise ValueError("limit must be an integer")
                budget_tokens = data.get("budget_tokens")
                if budget_tokens is not None and (isinstance(budget_tokens, bool) or not isinstance(budget_tokens, int)):
                    raise ValueError("budget_tokens must be an integer")
                strict_pov = data.get("strict_pov", True)
                if not isinstance(strict_pov, bool):
                    raise ValueError("strict_pov must be a boolean")
                result = preview_retrieval(
                    adapter, branch_uid=branch_uid.strip(), query=query, mode=mode,
                    pov_char=pov_char, participants=participants,
                    limit=limit, budget_tokens=budget_tokens, strict_pov=strict_pov)
                handler._send(200, {"ok": True, "preview": result})

def handle_search_fts_repair_post(handler, adapter, data) -> None:
                branch_uid = data.get("branch_uid")
                if not isinstance(branch_uid, str) or not branch_uid.strip():
                    raise ValueError("branch_uid is required")
                expected = data.get("expected_version")
                if isinstance(expected, bool) or not isinstance(expected, int) or expected < 0:
                    raise ValueError("expected_version must be a non-negative integer")
                reason = data.get("reason")
                if not isinstance(reason, str) or not reason.strip():
                    raise ValueError("reason is required")
                result = adapter.repair_fts_index(branch_uid.strip(), expected, reason)
                handler._send(200, {"ok": True, "repair": result})

def handle_module_policy_preview_post(handler, data) -> None:
                style = data.get("style")
                preferences = data.get("preferences")
                if not isinstance(style, str) or not style.strip():
                    raise ValueError("style is required")
                if preferences is not None and not isinstance(preferences, dict):
                    raise ValueError("preferences must be an object or null")
                result = preview_module_policy(style=style.strip(), preferences=preferences or {})
                handler._send(200, {"ok": True, "preview": result})

def handle_module_policy_context_preview_post(handler, adapter, data) -> None:
                branch_uid = data.get("branch_uid")
                if not isinstance(branch_uid, str) or not branch_uid.strip():
                    raise ValueError("branch_uid is required")
                style = data.get("style")
                preferences = data.get("preferences")
                generation_mode = data.get("mode")
                pov_char = data.get("pov_char")
                participants = data.get("participants")
                max_seq = data.get("max_seq")
                budget_tokens = data.get("budget_tokens")
                scene_uid = data.get("scene_uid")
                if not isinstance(style, str) or not style.strip():
                    raise ValueError("style is required")
                if preferences is not None and not isinstance(preferences, dict):
                    raise ValueError("preferences must be an object or null")
                if generation_mode is not None and not isinstance(generation_mode, str):
                    raise ValueError("mode must be text")
                if pov_char is not None and not isinstance(pov_char, str):
                    raise ValueError("pov_char must be text")
                if participants is not None and (not isinstance(participants, list) or any(not isinstance(x, str) for x in participants)):
                    raise ValueError("participants must be a list of strings")
                if max_seq is not None and (isinstance(max_seq, bool) or not isinstance(max_seq, int) or max_seq < 0):
                    raise ValueError("max_seq must be a non-negative integer")
                if budget_tokens is not None and (isinstance(budget_tokens, bool) or not isinstance(budget_tokens, int)):
                    raise ValueError("budget_tokens must be an integer")
                if scene_uid is not None and not isinstance(scene_uid, str):
                    raise ValueError("scene_uid must be text")
                result = preview_module_context(
                    adapter,
                    branch_uid=branch_uid.strip(),
                    style=style.strip(),
                    preferences=preferences or {},
                    generation_mode=generation_mode,
                    pov_char=pov_char,
                    participants=participants,
                    max_seq=max_seq,
                    budget_tokens=budget_tokens,
                    scene_uid=scene_uid,
                )
                handler._send(200, {"ok": True, "preview": result})
