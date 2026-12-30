"""Dry-run module-context preview for 3C (advisory-only).

Builds a would-be [Module Context] block from enabled modules without wiring it
into generation. No DB mutation, no generation blocking, no prompt injection.
"""
from __future__ import annotations

from typing import Any, Mapping

from .module_policy import MODULE_IDS, STYLE_POLICIES, resolve_modules
from .module_policy_host import (
    HOST_MODULE_CAPABILITIES,
    PLANNED_MODULE_CONTEXT_BUDGET_TOKENS,
    PLANNED_MODULE_CONTEXT_DEFAULT_BUDGET_TOKENS,
    host_available_modules,
    host_injectable_modules,
)


def _estimate_tokens(text: str) -> int:
    # Rough deterministic estimate, same heuristic as narrative style preview.
    return max(1, (len(text) + 3) // 4) if text else 0


def _clip_text(value: Any, limit: int = 140) -> str:
    text = str(value or "").strip().replace("\n", " ")
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 3)].rstrip() + "..."


def _normalize_preferences(raw: Any) -> dict[str, bool]:
    if raw is None:
        return {}
    if not isinstance(raw, Mapping):
        raise ValueError("module_preferences must be an object")
    out: dict[str, bool] = {}
    for k, v in raw.items():
        if k not in MODULE_IDS:
            raise ValueError(f"unknown module id: {k}")
        if type(v) is not bool:
            raise ValueError(f"module preference for {k} must be boolean")
        out[k] = v
    return out


def _is_rp_like(mode: Any) -> bool:
    return str(mode or "").strip().lower() in {"rp", "roleplay"}


def _preview_plot_threads(adapter, *, branch_uid: str, pov_char: Any, participants: Any, max_seq: Any, item_limit: int) -> dict[str, Any]:
    pov = pov_char if isinstance(pov_char, str) and pov_char.strip() else None
    parts = participants if isinstance(participants, list) else None
    result = adapter.audit_narrative_threads(branch_uid, max_seq=max_seq, pov_char=pov, participants=parts)
    unpaid = result.get("unpaid") if isinstance(result, dict) else []
    if not isinstance(unpaid, list):
        unpaid = []
    lines = [f"unpaid_total={len(unpaid)}"]
    for row in unpaid[:item_limit]:
        if not isinstance(row, dict):
            continue
        rec_type = _clip_text(row.get("rec_type"), 24) or "item"
        record_uid = _clip_text(row.get("record_uid"), 48)
        seq = row.get("seq")
        value = _clip_text(row.get("now_value"), 100)
        lines.append(f"- {rec_type} {record_uid} seq={seq}: {value}".rstrip())
    trimmed = max(0, len(unpaid) - min(len(unpaid), item_limit))
    if trimmed:
        lines.append(f"- ... trimmed {trimmed} more item(s)")
    return {
        "status": "ok",
        "lines": lines,
        "source": "audit_narrative_threads",
        "items_total": len(unpaid),
        "items_included": min(len(unpaid), item_limit),
        "trimmed_items": trimmed,
    }


def _preview_graph_analysis(adapter, *, branch_uid: str, pov_char: Any, participants: Any, max_seq: Any, item_limit: int) -> dict[str, Any]:
    pov = pov_char if isinstance(pov_char, str) and pov_char.strip() else None
    parts = participants if isinstance(participants, list) else None
    result = adapter.get_knowledge_graph(branch_uid, pov_char=pov, participants=parts, max_seq=max_seq)
    if not isinstance(result, dict):
        result = {}
    nodes = result.get("nodes") if isinstance(result.get("nodes"), list) else []
    edges = result.get("edges") if isinstance(result.get("edges"), list) else []
    lines = [
        f"nodes={len(nodes)} edges={len(edges)} hidden_by_pov={bool(result.get('hidden_by_pov'))}",
    ]
    # Compact edge summary; keep deterministic and bounded.
    for edge in edges[:item_limit]:
        if not isinstance(edge, dict):
            continue
        frm = _clip_text(edge.get("from"), 40)
        to = _clip_text(edge.get("to"), 40)
        rec_type = _clip_text(edge.get("rec_type"), 24)
        lines.append(f"- {frm} -> {to} [{rec_type}]")
    trimmed = max(0, len(edges) - min(len(edges), item_limit))
    if trimmed:
        lines.append(f"- ... trimmed {trimmed} more edge(s)")
    return {
        "status": "ok",
        "lines": lines,
        "source": "get_knowledge_graph",
        "items_total": len(edges),
        "items_included": min(len(edges), item_limit),
        "trimmed_items": trimmed,
    }



def resolve_module_policy_settings(adapter, branch_uid):
    """Read module_style/module_preferences from project metadata (fail-soft)."""
    getter = getattr(adapter, "get_writing_hierarchy", None)
    if getter is None:
        return None, {}
    try:
        hierarchy = getter(branch_uid) or {}
    except Exception:
        return None, {}
    project = hierarchy.get("project") or {}
    if not isinstance(project, dict):
        return None, {}
    metadata = project.get("metadata") or {}
    if isinstance(metadata, str):
        try:
            import json as _json
            metadata = _json.loads(metadata or "{}")
        except Exception:
            return None, {}
    if not isinstance(metadata, dict):
        return None, {}
    style = metadata.get("module_style")
    prefs = metadata.get("module_preferences")
    if not isinstance(style, str) or not style.strip():
        return None, {}
    if style not in STYLE_POLICIES:
        return None, {}
    if not isinstance(prefs, dict):
        prefs = {}
    clean = {}
    for k, v in prefs.items():
        if k in MODULE_IDS and type(v) is bool:
            clean[k] = v
    return style, clean


def build_generation_module_context(
    adapter,
    *,
    branch_uid: str,
    generation_mode: Any = None,
    pov_char: Any = None,
    participants: Any = None,
    max_seq: Any = None,
):
    """Build bounded module-context text for real generation (opt-in).

    Returns (text, meta) or (None, meta). Only injectable+enabled modules are
    included. No generation blocking. Fail-soft: caller should catch exceptions.
    """
    style, prefs = resolve_module_policy_settings(adapter, branch_uid)
    meta = {
        "style": style,
        "preferences": prefs,
        "injected": False,
        "advisory": False,
        "enabled": [],
        "enabled_injectable": [],
        "missing_required": [],
    }
    if not style:
        return None, meta

    available = host_available_modules()
    injectable = host_injectable_modules()
    selection = resolve_modules(style, prefs, available)
    meta["enabled"] = sorted(selection.enabled)
    meta["missing_required"] = sorted(selection.missing_required)
    meta["enabled_injectable"] = sorted(mid for mid in selection.enabled if mid in injectable)
    meta["ready"] = selection.ready

    # Only injectable+enabled modules are actually injected.
    injectable_enabled = [mid for mid in sorted(selection.enabled) if mid in injectable]
    if not injectable_enabled:
        return None, meta

    cap = PLANNED_MODULE_CONTEXT_DEFAULT_BUDGET_TOKENS
    header = [
        "[Module Context]",
        f"policy.style: {style}",
        f"policy.enabled_injectable: {', '.join(injectable_enabled)}",
    ]
    body_blocks = []
    injected_modules = []
    used_tokens = _estimate_tokens("\n".join(header))
    remaining = max(0, cap - used_tokens)

    for mid in injectable_enabled:
        meta_info = HOST_MODULE_CAPABILITIES.get(mid, {})
        if not meta_info.get("injectable") is True:
            continue
        if mid == "plot_threads":
            built = _preview_plot_threads(adapter, branch_uid=branch_uid, pov_char=pov_char, participants=participants, max_seq=max_seq, item_limit=5)
        elif mid == "graph_analysis":
            built = _preview_graph_analysis(adapter, branch_uid=branch_uid, pov_char=pov_char, participants=participants, max_seq=max_seq, item_limit=5)
        elif mid == "mentions":
            built = _preview_mentions(adapter, branch_uid=branch_uid, generation_mode=generation_mode, pov_char=pov_char, participants=participants, item_limit=5)
            if built.get("status") == "omitted":
                continue
        elif mid == "continuity":
            built = _preview_continuity(adapter, branch_uid=branch_uid, generation_mode=generation_mode, pov_char=pov_char, participants=participants, item_limit=5)
            if built.get("status") == "omitted":
                continue
        else:
            continue
        lines = [f"[{mid}]"] + list(built.get("lines") or [])
        block = "\n".join(lines).strip()
        est = _estimate_tokens(block)
        if est > remaining:
            trimmed_lines = [lines[0]]
            for line in lines[1:]:
                candidate = "\n".join(trimmed_lines + [line])
                if _estimate_tokens(candidate) > remaining:
                    break
                trimmed_lines.append(line)
            if len(trimmed_lines) == 1 and remaining <= 0:
                continue
            if len(trimmed_lines) < len(lines):
                trimmed_lines.append("- ... trimmed by module-context budget cap")
            lines = trimmed_lines
            block = "\n".join(lines).strip()
            est = _estimate_tokens(block)
        body_blocks.append(block)
        injected_modules.append(mid)
        remaining = max(0, remaining - est)
        if remaining <= 0:
            break

    if not body_blocks:
        return None, meta

    text = "\n".join(header + [""] + body_blocks)
    meta["injected"] = True
    meta["injected_modules"] = injected_modules
    meta["estimated_tokens"] = _estimate_tokens(text)
    return text, meta

def _preview_mentions(adapter, *, branch_uid: str, generation_mode: Any, pov_char: Any, participants: Any, item_limit: int) -> dict[str, Any]:
    """Bounded explicit mention-target summary from the continuity index.

    POV/participants safety: when a POV or participants are given, only
    character mention targets matching those actors are included; locations,
    events and facts are omitted (author-declared continuity metadata must not
    leak into limited-POV context). In RP-like mode with no POV/participants,
    the item list is omitted to avoid leaking author-only continuity.
    """
    getter = getattr(adapter, "get_continuity_index", None)
    if getter is None:
        raise RuntimeError("continuity index capability is unavailable")
    index = getter(branch_uid)
    if not isinstance(index, dict):
        index = {}

    def _items(key: str) -> list[dict[str, Any]]:
        raw = index.get(key)
        return [x for x in raw if isinstance(x, dict)] if isinstance(raw, list) else []

    chars = _items("characters")
    locations = _items("locations")
    events = _items("events")
    facts = _items("facts")

    allowed: set[str] = set()
    if isinstance(pov_char, str) and pov_char.strip():
        allowed.add(pov_char.strip())
    if isinstance(participants, list):
        for p in participants:
            if isinstance(p, str) and p.strip():
                allowed.add(p.strip())

    rp_like = _is_rp_like(generation_mode)
    if rp_like and not allowed:
        return {
            "status": "omitted",
            "reason": "omitted_for_rp_pov_safety",
            "lines": [],
            "source": "get_continuity_index",
            "pov_filtered": True,
            "items_total": 0,
            "items_included": 0,
            "trimmed_items": 0,
        }

    lines: list[str] = []
    if allowed:
        matched = []
        for item in sorted(chars, key=lambda x: str(x.get("id") or x.get("label") or "")):
            ident = str(item.get("id") or "").strip()
            label = str(item.get("label") or ident).strip()
            if ident in allowed or label in allowed:
                matched.append(f"- [character] {label or ident}")
        total = len(matched)
        lines.append(f"pov_safe_character_mentions={total}")
        for line in matched[:item_limit]:
            lines.append(line)
        trimmed = max(0, total - min(total, item_limit))
        if trimmed:
            lines.append(f"- ... trimmed {trimmed} more item(s)")
        return {
            "status": "ok",
            "lines": lines,
            "source": "get_continuity_index",
            "pov_filtered": True,
            "items_total": total,
            "items_included": min(total, item_limit),
            "trimmed_items": trimmed,
        }

    # No POV/participants restriction: include a bounded mix of explicit targets.
    pool: list[tuple[str, str]] = []
    for kind, items in (("character", chars), ("location", locations), ("event", events), ("fact", facts)):
        for item in sorted(items, key=lambda x: str(x.get("id") or x.get("label") or "")):
            ident = str(item.get("id") or "").strip()
            label = str(item.get("label") or ident).strip()
            if label or ident:
                pool.append((kind, label or ident))
    total = len(pool)
    lines = [f"explicit_mentions={total}"]
    for kind, label in pool[:item_limit]:
        lines.append(f"- [{kind}] {label}")
    trimmed = max(0, total - min(total, item_limit))
    if trimmed:
        lines.append(f"- ... trimmed {trimmed} more item(s)")
    return {
        "status": "ok",
        "lines": lines,
        "source": "get_continuity_index",
        "pov_filtered": False,
        "items_total": total,
        "items_included": min(total, item_limit),
        "trimmed_items": trimmed,
    }


def _ledger_record(adapter, branch_uid: str, record_uid: str):
    db = getattr(adapter, "db", None)
    if db is None:
        return None
    try:
        rows = db.query(
            "SELECT * FROM ledger WHERE branch_uid=? AND record_uid=? AND lifecycle_state='active'",
            (branch_uid, record_uid),
        )
    except Exception:
        return None
    return dict(rows[0]) if rows else None


def _acl_allows(adapter, rec: dict, pov_char: Any, participants: Any) -> bool:
    acl = getattr(adapter, "acl", None)
    if acl is None:
        return False
    acl_record = {
        "rec_type": rec.get("rec_type"),
        "known_by": rec.get("known_by"),
        "visibility": rec.get("visibility", "character"),
        "epistemic_role": rec.get("epistemic_role", "unspecified"),
    }
    try:
        ok, _ = acl.can_inject(acl_record, pov_char, participants)
        if not ok:
            return False
        return bool(acl.can_narrate(acl_record, pov_char))
    except Exception:
        return False


def _event_row(adapter, branch_uid: str, event_uid: str):
    db = getattr(adapter, "db", None)
    if db is None:
        return None
    try:
        rows = db.query(
            "SELECT * FROM events WHERE branch_uid=? AND event_uid=?",
            (branch_uid, event_uid),
        )
    except Exception:
        return None
    return dict(rows[0]) if rows else None


def _event_ledger_allows(adapter, branch_uid: str, event_uid: str, pov_char: Any, participants: Any) -> bool:
    db = getattr(adapter, "db", None)
    if db is None:
        return False
    try:
        rows = db.query(
            "SELECT * FROM ledger WHERE branch_uid=? AND ref_event_uid=? AND lifecycle_state='active'",
            (branch_uid, event_uid),
        )
    except Exception:
        return False
    for row in rows:
        if not _acl_allows(adapter, dict(row), pov_char, participants):
            return False
    return True


def _preview_continuity(adapter, *, branch_uid: str, generation_mode: Any, pov_char: Any, participants: Any, item_limit: int) -> dict[str, Any]:
    """POV-safe continuity signal slice (conservative, deterministic).

    Allowed signal sources in this first slice:
    - character labels explicitly declared in the continuity index that match
      the allowed actors (pov_char + participants);
    - with no allowed actors (non-RP only) only aggregate counts per category.

    Author-only continuity notes/review metadata and non-allowed names are
    never included. RP-like mode without allowed actors is omitted.
    """
    getter = getattr(adapter, "get_continuity_index", None)
    if getter is None:
        raise RuntimeError("continuity index capability is unavailable")
    index = getter(branch_uid)
    if not isinstance(index, dict):
        index = {}

    def _items(key: str) -> list[dict[str, Any]]:
        raw = index.get(key)
        return [x for x in raw if isinstance(x, dict)] if isinstance(raw, list) else []

    chars = _items("characters")
    locations = _items("locations")
    events = _items("events")
    facts = _items("facts")

    allowed: set[str] = set()
    if isinstance(pov_char, str) and pov_char.strip():
        allowed.add(pov_char.strip())
    if isinstance(participants, list):
        for p in participants:
            if isinstance(p, str) and p.strip():
                allowed.add(p.strip())

    if _is_rp_like(generation_mode) and not allowed:
        return {
            "status": "omitted",
            "reason": "omitted_for_rp_pov_safety",
            "lines": [],
            "source": "get_continuity_index",
            "pov_filtered": True,
            "items_total": 0,
            "items_included": 0,
            "trimmed_items": 0,
        }

    counts = (
        f"declared_targets: characters={len(chars)} locations={len(locations)} "
        f"events={len(events)} facts={len(facts)}"
    )

    if allowed:
        matched = []
        for item in sorted(chars, key=lambda x: str(x.get("id") or x.get("label") or "")):
            ident = str(item.get("id") or "").strip()
            label = str(item.get("label") or ident).strip()
            if ident in allowed or label in allowed:
                matched.append(label or ident)
        total = len(matched)
        lines = [f"allowed_actors={len(allowed)}", counts]
        lines.append(f"declared_character_targets={total}")
        for label in matched[:item_limit]:
            lines.append(f"- {label}")

        # ACL-validated fact refs (ledger-backed). Missing/denied -> dropped.
        fact_lines = []
        for item in sorted(facts, key=lambda x: str(x.get("id") or x.get("label") or "")):
            fid = str(item.get("id") or "").strip()
            if not fid:
                continue
            rec = _ledger_record(adapter, branch_uid, fid)
            if not rec:
                continue
            if not _acl_allows(adapter, rec, pov_char, participants):
                continue
            value = _clip_text(rec.get("now_value"), 120)
            fact_lines.append(f"- [fact] {value or fid}")
            if len(fact_lines) >= item_limit:
                break
        if fact_lines:
            lines.append("acl_validated_facts:")
            lines.extend(fact_lines)

        # ACL/actor-gated event refs.
        event_lines = []
        for item in sorted(events, key=lambda x: str(x.get("id") or x.get("label") or "")):
            eid = str(item.get("id") or "").strip()
            if not eid:
                continue
            erow = _event_row(adapter, branch_uid, eid)
            if not erow:
                continue
            actors_txt = str(erow.get("actors") or "")
            if allowed and not any(a and a in actors_txt for a in allowed):
                continue
            if not _event_ledger_allows(adapter, branch_uid, eid, pov_char, participants):
                continue
            label = _clip_text(erow.get("action") or erow.get("outcome") or eid, 100)
            event_lines.append(f"- [event] {label or eid}")
            if len(event_lines) >= item_limit:
                break
        if event_lines:
            lines.append("acl_validated_events:")
            lines.extend(event_lines)

        # Character location continuity (current_locations via explicit declarations).
        loc_lines = []
        get_loc = getattr(adapter, "get_character_location_timeline", None)
        if callable(get_loc):
            for actor in sorted(allowed)[:3]:
                try:
                    tl = get_loc(branch_uid, actor)
                except Exception:
                    continue
                if not isinstance(tl, dict):
                    continue
                locs = tl.get("current_locations")
                if isinstance(locs, list) and locs:
                    rendered = ", ".join(_clip_text(x, 60) for x in locs[:3] if isinstance(x, str))
                    if rendered:
                        loc_lines.append(f"- location[{actor}]: {rendered}")
        if loc_lines:
            lines.append("character_location_current:")
            lines.extend(loc_lines)

        trimmed = max(0, total - min(total, item_limit))
        if trimmed:
            lines.append(f"- ... trimmed {trimmed} more item(s)")
        return {
            "status": "ok",
            "lines": lines,
            "source": "get_continuity_index",
            "pov_filtered": True,
            "items_total": total,
            "items_included": min(total, item_limit),
            "trimmed_items": trimmed,
        }

    return {
        "status": "ok",
        "lines": [counts],
        "source": "get_continuity_index",
        "pov_filtered": False,
        "items_total": len(chars) + len(locations) + len(events) + len(facts),
        "items_included": 0,
        "trimmed_items": 0,
    }


def preview_module_context(
    adapter,
    *,
    branch_uid: str,
    style: str,
    preferences: Any = None,
    generation_mode: Any = None,
    pov_char: Any = None,
    participants: Any = None,
    max_seq: Any = None,
    budget_tokens: Any = None,
) -> dict[str, Any]:
    """Build a would-be module-context block (preview only, not injected)."""
    if not isinstance(branch_uid, str) or not branch_uid.strip():
        raise ValueError("branch_uid is required")
    if not isinstance(style, str) or style not in STYLE_POLICIES:
        raise ValueError("unknown module style")
    if max_seq is not None and (isinstance(max_seq, bool) or not isinstance(max_seq, int) or max_seq < 0):
        raise ValueError("max_seq must be a non-negative integer or null")
    prefs = _normalize_preferences(preferences)
    available = host_available_modules()
    selection = resolve_modules(style, prefs, available)
    policy = STYLE_POLICIES[style]

    cap = PLANNED_MODULE_CONTEXT_DEFAULT_BUDGET_TOKENS
    if budget_tokens is not None:
        if isinstance(budget_tokens, bool) or not isinstance(budget_tokens, int):
            raise ValueError("budget_tokens must be an integer")
        if budget_tokens < 0 or budget_tokens > PLANNED_MODULE_CONTEXT_BUDGET_TOKENS:
            raise ValueError(f"budget_tokens must be between 0 and {PLANNED_MODULE_CONTEXT_BUDGET_TOKENS}")
        cap = budget_tokens

    header = [
        "[Module Context | advisory preview only | NOT INJECTED]",
        f"policy.style: {style}",
        f"policy.ready: {str(selection.ready).lower()}",
        f"policy.enabled: {', '.join(sorted(selection.enabled)) or '(none)'}",
        f"policy.missing_required: {', '.join(sorted(selection.missing_required)) or '(none)'}",
        f"mode: {str(generation_mode or '').strip() or '(unspecified)'}",
    ]

    modules: list[dict[str, Any]] = []
    body_blocks: list[str] = []
    omitted: list[dict[str, Any]] = []
    used_tokens = _estimate_tokens("\n".join(header))
    remaining = max(0, cap - used_tokens)

    for mid in sorted(MODULE_IDS):
        meta = HOST_MODULE_CAPABILITIES.get(mid, {})
        is_available = mid in available
        is_required = mid in policy.required
        is_recommended = mid in policy.recommended
        is_enabled = mid in selection.enabled
        if not is_enabled:
            continue

        entry: dict[str, Any] = {
            "id": mid,
            "label": meta.get("label", mid),
            "available": is_available,
            "required": is_required,
            "recommended": is_recommended,
            "status": "omitted",
            "reason": "",
            "injection_note": meta.get("injection_note", ""),
            "estimated_tokens": 0,
        }

        if not is_available:
            entry["reason"] = "unavailable_host_capability"
            omitted.append({"id": mid, "reason": entry["reason"]})
            modules.append(entry)
            continue

        if mid == "context_inspector":
            entry["status"] = "baseline"
            entry["reason"] = "baseline_context_builder_already_used"
            entry["lines"] = ["Baseline context builder is already used by generation; not duplicated as module block."]
            modules.append(entry)
            continue

        if mid not in ("plot_threads", "graph_analysis", "mentions", "continuity"):
            entry["reason"] = "preview_not_implemented_yet"
            omitted.append({"id": mid, "reason": entry["reason"]})
            modules.append(entry)
            continue

        try:
            item_limit = 5
            if mid == "plot_threads":
                built = _preview_plot_threads(adapter, branch_uid=branch_uid, pov_char=pov_char, participants=participants, max_seq=max_seq, item_limit=item_limit)
            elif mid == "graph_analysis":
                built = _preview_graph_analysis(adapter, branch_uid=branch_uid, pov_char=pov_char, participants=participants, max_seq=max_seq, item_limit=item_limit)
            elif mid == "mentions":
                built = _preview_mentions(adapter, branch_uid=branch_uid, generation_mode=generation_mode, pov_char=pov_char, participants=participants, item_limit=item_limit)
            else:
                built = _preview_continuity(adapter, branch_uid=branch_uid, generation_mode=generation_mode, pov_char=pov_char, participants=participants, item_limit=item_limit)
        except Exception as e:
            entry["reason"] = "preview_error"
            entry["error"] = str(e)
            omitted.append({"id": mid, "reason": entry["reason"]})
            modules.append(entry)
            continue

        if built.get("status") == "omitted":
            entry["reason"] = built.get("reason") or "omitted"
            omitted.append({"id": mid, "reason": entry["reason"]})
            modules.append(entry)
            continue

        lines = [f"[{mid}]"] + list(built.get("lines") or [])
        block = "\n".join(lines).strip()
        est = _estimate_tokens(block)
        if est > remaining:
            # Trim lines to fit remaining budget.
            trimmed_lines = [lines[0]]
            for line in lines[1:]:
                candidate = "\n".join(trimmed_lines + [line])
                if _estimate_tokens(candidate) > remaining:
                    break
                trimmed_lines.append(line)
            if len(trimmed_lines) == 1 and remaining <= 0:
                entry["status"] = "trimmed_out"
                entry["reason"] = "budget_cap_reached"
                entry["estimated_tokens"] = 0
                omitted.append({"id": mid, "reason": entry["reason"]})
                modules.append(entry)
                continue
            if len(trimmed_lines) < len(lines):
                trimmed_lines.append("- ... trimmed by module-context budget cap")
            lines = trimmed_lines
            block = "\n".join(lines).strip()
            est = _estimate_tokens(block)
            entry["trimmed_by_budget"] = True
        entry["status"] = "preview_ok"
        entry["reason"] = "preview_only_not_injected"
        entry["lines"] = lines[1:]
        entry["estimated_tokens"] = est
        entry["source"] = built.get("source")
        entry["items_total"] = built.get("items_total")
        entry["items_included"] = built.get("items_included")
        entry["trimmed_items"] = built.get("trimmed_items", 0)
        if "pov_filtered" in built:
            entry["pov_filtered"] = built.get("pov_filtered")
        body_blocks.append(block)
        remaining = max(0, remaining - est)
        modules.append(entry)

    def _assemble(header_lines: list[str], blocks: list[str]) -> str:
        return "\n".join(header_lines + ([""] + blocks if blocks else []))

    text = _assemble(header, body_blocks)
    estimated_total = _estimate_tokens(text)
    if estimated_total > cap and body_blocks:
        # Drop trailing blocks until the preview fits.
        trimmed_blocks = list(body_blocks)
        while trimmed_blocks and _estimate_tokens(_assemble(header, trimmed_blocks)) > cap:
            trimmed_blocks.pop()
        if trimmed_blocks != body_blocks:
            text = _assemble(header, trimmed_blocks + ["[trimmed] module-context budget cap reached"])
            estimated_total = _estimate_tokens(text)
            body_blocks = trimmed_blocks
    if estimated_total > cap:
        # Header alone exceeds cap; hard-truncate deterministically.
        max_chars = max(0, cap * 4)
        text = text[:max_chars].rstrip()
        if text:
            text += "\n[trimmed] module-context budget cap reached"
        estimated_total = _estimate_tokens(text)
        # Keep it <= cap in pathological tiny-cap cases.
        while estimated_total > cap and text:
            text = text[: max(0, len(text) - 16)].rstrip()
            estimated_total = _estimate_tokens(text)

    return {
        "ok": True,
        "branch_uid": branch_uid,
        "style": style,
        "generation_mode": str(generation_mode or ""),
        "pov_char": pov_char if isinstance(pov_char, str) else None,
        "would_block_if_enforced": not selection.ready,
        "blocking": False,
        "injected": False,
        "advisory_only": True,
        "ready": selection.ready,
        "missing_required": sorted(selection.missing_required),
        "enabled": sorted(selection.enabled),
        "budget": {
            "default_cap_tokens": PLANNED_MODULE_CONTEXT_DEFAULT_BUDGET_TOKENS,
            "hard_max_tokens": PLANNED_MODULE_CONTEXT_BUDGET_TOKENS,
            "cap_tokens_used": cap,
            "estimated_tokens": estimated_total,
            "remaining_tokens": max(0, cap - estimated_total),
        },
        "modules": modules,
        "omitted": omitted,
        "text": text,
        "notes": [
            "Dry-run only: this block is NOT injected into generation.",
            "Author-only continuity is omitted (RP/POV safety boundary not wired).",
            "Only enabled+available modules with preview builders are rendered.",
        ],
    }
