"""Dry-run module-context preview for 3C (advisory-only).

Builds a would-be [Module Context] block from enabled modules without wiring it
into generation. No DB mutation, no generation blocking, no prompt injection.
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from typing import Any, Mapping

from novelforge_adapter.common import parse_known
from .runtime_helpers import read_project_metadata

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


VALID_CONTINUITY_SECTIONS = frozenset({"facts", "events", "locations"})
CONTINUITY_DROP_REASONS = ("not_found", "inactive", "acl_denied", "actor_mismatch", "user_blocked")
logger = logging.getLogger(__name__)


@dataclass
class ContinuityFilterConfig:
    """User-side continuity filters (branch default + optional scene override).

    Pipeline hierarchy: System ACL/fail-closed ALWAYS wins over user overrides.
    """
    blocked_uids: set[str] = field(default_factory=set)
    blocked_actors: set[str] = field(default_factory=set)
    enabled_sections: set[str] = field(default_factory=lambda: set(VALID_CONTINUITY_SECTIONS))
    pinned_uids: list[str] = field(default_factory=list)


def _clean_str_set(raw: Any, *, max_items: int = 500) -> set[str]:
    if isinstance(raw, (list, tuple, set, frozenset)):
        out = {str(x).strip() for x in raw if isinstance(x, str) and x.strip()}
        return set(sorted(out)[:max_items])
    return set()


def normalize_continuity_filter(raw: Any) -> ContinuityFilterConfig:
    if not isinstance(raw, dict):
        return ContinuityFilterConfig()
    blocked_uids = _clean_str_set(raw.get("blocked_uids"))
    blocked_actors = _clean_str_set(raw.get("blocked_actors"))
    if "enabled_sections" in raw:
        sections = _clean_str_set(raw.get("enabled_sections")) & VALID_CONTINUITY_SECTIONS
    else:
        sections = set(VALID_CONTINUITY_SECTIONS)
    pinned_raw = raw.get("pinned_uids")
    pinned: list[str] = []
    if isinstance(pinned_raw, (list, tuple)):
        pinned = [str(x).strip() for x in pinned_raw if isinstance(x, str) and x.strip()][:500]
    return ContinuityFilterConfig(
        blocked_uids=blocked_uids,
        blocked_actors=blocked_actors,
        enabled_sections=sections,
        pinned_uids=pinned,
    )


def _parse_meta(raw: Any) -> dict[str, Any]:
    if isinstance(raw, str):
        try:
            raw = json.loads(raw or "{}")
        except Exception:
            return {}
    return raw if isinstance(raw, dict) else {}


def resolve_continuity_filter(adapter, branch_uid: str, scene_uid: Any = None) -> ContinuityFilterConfig:
    """Resolve continuity filter config: scene override > branch config > defaults."""
    base = ContinuityFilterConfig()
    metadata = read_project_metadata(adapter, branch_uid, default={})
    if isinstance(metadata, dict):
        by_branch = metadata.get("continuity_filter_by_branch")
        if isinstance(by_branch, dict):
            base = normalize_continuity_filter(by_branch.get(branch_uid))
    if isinstance(scene_uid, str) and scene_uid.strip():
        target_getter = getattr(adapter, "get_writing_target", None)
        if callable(target_getter):
            try:
                target = target_getter(branch_uid, "scene", scene_uid)
                obj = target.get("object") if isinstance(target, dict) else None
                s_meta = _parse_meta(obj.get("metadata") if isinstance(obj, dict) else None)
                if isinstance(s_meta.get("continuity_filter"), dict):
                    return normalize_continuity_filter(s_meta.get("continuity_filter"))
            except Exception:
                pass
    return base


def _empty_drop_counts() -> dict[str, int]:
    return {reason: 0 for reason in CONTINUITY_DROP_REASONS}


def _safe_id_prefix(value: Any) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    return text[:4] + "..." if len(text) > 4 else text[:2] + "..."


def _resolve_fact_record_uid(fact_id: str) -> str | None:
    """Seam for future legacy fact id -> ledger record_uid mapping.

    Current contract: fact_id is the ledger record_uid (passthrough).
    """
    if not isinstance(fact_id, str) or not fact_id.strip():
        return None
    return fact_id.strip()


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
    metadata = read_project_metadata(adapter, branch_uid, default={})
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


def module_policy_readiness(adapter, branch_uid: str, *, available_modules=None) -> dict[str, Any]:
    """Server-side readiness check for a configured module_style (no side effects).

    Returns configured=False (ready) when no module_style is stored. When
    configured, resolves modules with host availability and reports
    missing_required. Caller maps not-ready to HTTP 422 with missing_required.
    """
    style, prefs = resolve_module_policy_settings(adapter, branch_uid)
    if not style:
        return {
            "configured": False,
            "ready": True,
            "style": None,
            "missing_required": [],
            "enabled": [],
            "injectable": [],
        }
    available = available_modules if available_modules is not None else host_available_modules()
    injectable = host_injectable_modules()
    selection = resolve_modules(style, prefs, available)
    return {
        "configured": True,
        "ready": bool(selection.ready),
        "style": style,
        "missing_required": sorted(selection.missing_required),
        "enabled": sorted(selection.enabled),
        "injectable": sorted(mid for mid in selection.enabled if mid in injectable),
    }


def build_generation_module_context(
    adapter,
    *,
    branch_uid: str,
    generation_mode: Any = None,
    pov_char: Any = None,
    participants: Any = None,
    max_seq: Any = None,
    scene_uid: Any = None,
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

    continuity_filter = resolve_continuity_filter(adapter, branch_uid, scene_uid)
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
            built = _preview_continuity(adapter, branch_uid=branch_uid, generation_mode=generation_mode, pov_char=pov_char, participants=participants, item_limit=5, filter_config=continuity_filter)
            if built.get("status") == "omitted":
                continue
            if built.get("dropped_links_total"):
                agg = meta.setdefault("dropped_links_total", {})
                for k, v in (built.get("dropped_links_total") or {}).items():
                    agg[k] = int(agg.get(k, 0)) + int(v or 0)
        elif mid == "timeline":
            built = _preview_timeline(adapter, branch_uid=branch_uid, generation_mode=generation_mode, pov_char=pov_char, participants=participants, item_limit=5)
            if built.get("status") == "omitted":
                continue
        elif mid == "character_arcs":
            built = _preview_character_arcs(adapter, branch_uid=branch_uid, generation_mode=generation_mode, pov_char=pov_char, participants=participants, item_limit=5)
            if built.get("status") == "omitted":
                continue
        elif mid == "voice":
            built = _preview_voice(adapter, branch_uid=branch_uid, generation_mode=generation_mode, pov_char=pov_char, participants=participants, item_limit=5)
        elif mid == "pacing":
            built = _preview_pacing(adapter, branch_uid=branch_uid, generation_mode=generation_mode, pov_char=pov_char, participants=participants, item_limit=5)
        elif mid == "travel":
            built = _preview_travel(adapter, branch_uid=branch_uid, generation_mode=generation_mode, pov_char=pov_char, participants=participants, item_limit=5)
            if built.get("status") == "omitted":
                continue
        elif mid == "lexicon":
            built = _preview_lexicon(adapter, branch_uid=branch_uid, generation_mode=generation_mode, pov_char=pov_char, participants=participants, item_limit=5)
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

    # Batch-load fact, event and event-linked Ledger rows once per bounded
    # page. The old per-item SELECT pattern became an N+1 hot path on large
    # books; ACL is still evaluated independently for each canonical row.
    db = getattr(adapter, "db", None)
    fact_record_uids = sorted({
        resolved for item in facts
        if (resolved := _resolve_fact_record_uid(
            str(item.get("id") or item.get("label") or "").strip()))
    })
    event_uids = sorted({
        str(item.get("id") or item.get("label") or "").strip()
        for item in events if str(item.get("id") or item.get("label") or "").strip()
    })
    fact_records: dict[str, dict[str, Any]] = {}
    event_records: dict[str, dict[str, Any]] = {}
    event_ledger_records: dict[str, list[dict[str, Any]]] = {}
    event_ledger_query_failed = db is None
    if db is not None:
        for values, table, column, target in (
            (fact_record_uids, "ledger", "record_uid", fact_records),
            (event_uids, "events", "event_uid", event_records),
        ):
            for offset in range(0, len(values), 400):
                batch = values[offset:offset + 400]
                if not batch:
                    continue
                placeholders = ",".join("?" for _ in batch)
                try:
                    rows = db.query(
                        f"SELECT * FROM {table} WHERE branch_uid=? AND {column} IN ({placeholders})",
                        (branch_uid, *batch))
                except Exception:
                    rows = []
                for row in rows:
                    item = dict(row)
                    target[str(item.get(column))] = item
        for offset in range(0, len(event_uids), 400):
            batch = event_uids[offset:offset + 400]
            if not batch:
                continue
            placeholders = ",".join("?" for _ in batch)
            try:
                rows = db.query(
                    "SELECT * FROM ledger WHERE branch_uid=? AND ref_event_uid IN (" +
                    placeholders + ") AND lifecycle_state='active'",
                    (branch_uid, *batch))
            except Exception:
                event_ledger_query_failed = True
                rows = []
            for row in rows:
                item = dict(row)
                event_ledger_records.setdefault(str(item.get("ref_event_uid") or ""), []).append(item)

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
            "SELECT * FROM ledger WHERE branch_uid=? AND record_uid=?",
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


def _preview_continuity(
    adapter,
    *,
    branch_uid: str,
    generation_mode: Any,
    pov_char: Any,
    participants: Any,
    item_limit: int,
    filter_config: ContinuityFilterConfig | None = None,
) -> dict[str, Any]:
    """POV-safe continuity signal slice with user overrides + observability.

    Contract:
    - fact_id in continuity metadata == ledger.record_uid (see _resolve_fact_record_uid seam).
    - Rule hierarchy: System ACL/fail-closed > User overrides (blocklists/pins).
    - User pinned_uids can only prioritize; never bypass ACL.

    Pipeline:
      1. RP-guard: RP-like without allowed actors -> omitted.
      2. User category/blocklist (enabled_sections, blocked_actors, blocked_uids).
      3. System ACL & fail-closed (existence, active status, can_inject + can_narrate).
      4. Prioritization (pinned first) and item/budget caps.
    """
    config = filter_config or ContinuityFilterConfig()
    dropped = _empty_drop_counts()
    sample_ids: list[str] = []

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

    blocked_actors_present = allowed & config.blocked_actors
    if blocked_actors_present:
        allowed -= config.blocked_actors
        dropped["user_blocked"] += len(blocked_actors_present)
        for a in sorted(blocked_actors_present)[:3]:
            sample_ids.append(_safe_id_prefix(a))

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
            "dropped_links_total": dropped,
        }

    sections = set(config.enabled_sections or set())
    counts = (
        f"declared_targets: characters={len(chars)} "
        f"locations={len(locations) if 'locations' in sections else 0} "
        f"events={len(events) if 'events' in sections else 0} "
        f"facts={len(facts) if 'facts' in sections else 0}"
    )

    def _drop(reason: str, ident: str) -> None:
        dropped[reason] = int(dropped.get(reason, 0)) + 1
        if len(sample_ids) < 5 and ident:
            sample_ids.append(_safe_id_prefix(ident))

    pinned_set = set(config.pinned_uids)

    if allowed:
        matched = []
        for item in sorted(chars, key=lambda x: str(x.get("id") or x.get("label") or "")):
            ident = str(item.get("id") or "").strip()
            label = str(item.get("label") or ident).strip()
            if ident in config.blocked_uids:
                _drop("user_blocked", ident)
                continue
            if ident in allowed or label in allowed:
                matched.append(label or ident)
        total = len(matched)
        lines = [f"allowed_actors={len(allowed)}", counts]
        lines.append(f"declared_character_targets={total}")
        for label in matched[:item_limit]:
            lines.append(f"- {label}")

        # ACL-validated fact refs (ledger-backed), pinned first.
        fact_lines = []
        if "facts" in sections:
            def _fact_sort(item: dict[str, Any]):
                fid = str(item.get("id") or item.get("label") or "").strip()
                return (0 if fid in pinned_set else 1, fid)

            for item in sorted(facts, key=_fact_sort):
                fid = str(item.get("id") or item.get("label") or "").strip()
                if not fid:
                    continue
                if fid in config.blocked_uids:
                    _drop("user_blocked", fid)
                    continue
                record_uid = _resolve_fact_record_uid(fid)
                if not record_uid:
                    _drop("not_found", fid)
                    continue
                rec = fact_records.get(record_uid)
                if not rec:
                    _drop("not_found", fid)
                    continue
                if rec.get("lifecycle_state") != "active":
                    _drop("inactive", fid)
                    continue
                if not _acl_allows(adapter, rec, pov_char, participants):
                    _drop("acl_denied", fid)
                    continue
                value = _clip_text(rec.get("now_value"), 120)
                fact_lines.append(f"- [fact] {value or fid}")
                if len(fact_lines) >= item_limit:
                    break
        if fact_lines:
            lines.append("acl_validated_facts:")
            lines.extend(fact_lines)

        # ACL/actor-gated event refs, pinned first.
        event_lines = []
        if "events" in sections:
            def _event_sort(item: dict[str, Any]):
                eid = str(item.get("id") or item.get("label") or "").strip()
                return (0 if eid in pinned_set else 1, eid)

            for item in sorted(events, key=_event_sort):
                eid = str(item.get("id") or item.get("label") or "").strip()
                if not eid:
                    continue
                if eid in config.blocked_uids:
                    _drop("user_blocked", eid)
                    continue
                erow = event_records.get(eid)
                if not erow:
                    _drop("not_found", eid)
                    continue
                if erow.get("lifecycle_state") != "active":
                    _drop("inactive", eid)
                    continue
                actors = [str(a).strip() for a in parse_known(erow.get("actors")) if str(a).strip()]
                if allowed and not any(a in actors for a in allowed):
                    _drop("actor_mismatch", eid)
                    continue
                if event_ledger_query_failed or any(
                        not _acl_allows(adapter, rec, pov_char, participants)
                        for rec in event_ledger_records.get(eid, [])):
                    _drop("acl_denied", eid)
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
        if "locations" in sections:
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

        logger.debug(
            "continuity_link_dropped_total branch_uid=%s counts=%s sample=%s",
            branch_uid, dropped, sample_ids,
        )
        return {
            "status": "ok",
            "lines": lines,
            "source": "get_continuity_index",
            "pov_filtered": True,
            "items_total": total,
            "items_included": min(total, item_limit),
            "trimmed_items": trimmed,
            "dropped_links_total": dropped,
        }

    logger.debug(
        "continuity_link_dropped_total branch_uid=%s counts=%s sample=%s",
        branch_uid, dropped, sample_ids,
    )
    return {
        "status": "ok",
        "lines": [counts],
        "source": "get_continuity_index",
        "pov_filtered": False,
        "items_total": len(chars) + len(locations) + len(events) + len(facts),
        "items_included": 0,
        "trimmed_items": 0,
        "dropped_links_total": dropped,
    }


def _allowed_actors(pov_char: Any, participants: Any) -> set[str]:
    allowed: set[str] = set()
    if isinstance(pov_char, str) and pov_char.strip():
        allowed.add(pov_char.strip())
    if isinstance(participants, list):
        for p in participants:
            if isinstance(p, str) and p.strip():
                allowed.add(p.strip())
    return allowed


def _preview_timeline(adapter, *, branch_uid: str, generation_mode: Any, pov_char: Any, participants: Any, item_limit: int) -> dict[str, Any]:
    getter = getattr(adapter, "get_event_link_timeline", None)
    if getter is None:
        raise RuntimeError("event timeline capability is unavailable")
    result = getter(branch_uid)
    links = result.get("links") if isinstance(result, dict) else []
    if not isinstance(links, list):
        links = []
    allowed = _allowed_actors(pov_char, participants)
    if _is_rp_like(generation_mode) and not allowed:
        return {"status": "omitted", "reason": "omitted_for_rp_pov_safety", "lines": [], "source": "get_event_link_timeline", "items_total": 0, "items_included": 0, "trimmed_items": 0}
    filtered = []
    for link in links:
        if not isinstance(link, dict):
            continue
        if allowed:
            if link.get("character_uid") not in allowed:
                continue
        filtered.append(link)
    lines = [f"links_total={len(filtered)}"]
    for link in filtered[:item_limit]:
        eid = _clip_text(link.get("event_id"), 60)
        ltype = _clip_text(link.get("link_type"), 40)
        lines.append(f"- event {eid} [{ltype}]")
    trimmed = max(0, len(filtered) - min(len(filtered), item_limit))
    if trimmed:
        lines.append(f"- ... trimmed {trimmed} more item(s)")
    return {"status": "ok", "lines": lines, "source": "get_event_link_timeline", "pov_filtered": bool(allowed), "items_total": len(filtered), "items_included": min(len(filtered), item_limit), "trimmed_items": trimmed}


def _preview_character_arcs(adapter, *, branch_uid: str, generation_mode: Any, pov_char: Any, participants: Any, item_limit: int) -> dict[str, Any]:
    allowed = _allowed_actors(pov_char, participants)
    if _is_rp_like(generation_mode) and not allowed:
        return {"status": "omitted", "reason": "omitted_for_rp_pov_safety", "lines": [], "source": "get_character_arc", "items_total": 0, "items_included": 0, "trimmed_items": 0}
    if not allowed:
        return {"status": "ok", "lines": ["character_arcs: requires_pov_or_participants"], "source": "get_character_arc", "pov_filtered": False, "items_total": 0, "items_included": 0, "trimmed_items": 0}
    getter = getattr(adapter, "get_character_arc", None)
    if getter is None:
        raise RuntimeError("character arc capability is unavailable")
    lines = [f"allowed_actors={len(allowed)}"]
    included = 0
    for actor in sorted(allowed)[:3]:
        try:
            arc = getter(branch_uid, actor)
        except Exception:
            continue
        arc = arc if isinstance(arc, dict) else {}
        parts = []
        for key in ("ghost", "lie", "truth", "want", "need"):
            v = _clip_text(arc.get(key), 40)
            if v:
                parts.append(f"{key}={v}")
        if parts:
            lines.append(f"- arc[{actor}]: " + "; ".join(parts))
            included += 1
        else:
            lines.append(f"- arc[{actor}]: (empty)")
    return {"status": "ok", "lines": lines, "source": "get_character_arc", "pov_filtered": True, "items_total": included, "items_included": included, "trimmed_items": 0}


def _preview_voice(adapter, *, branch_uid: str, generation_mode: Any, pov_char: Any, participants: Any, item_limit: int) -> dict[str, Any]:
    # Do not duplicate the Author Voice Sample block; report only its presence/length.
    meta = read_project_metadata(adapter, branch_uid, default={})
    sample = meta.get("author_voice_sample") if isinstance(meta, dict) else None
    if isinstance(sample, str) and sample.strip():
        return {"status": "ok", "lines": [f"author_voice_sample_chars={len(sample.strip())}"], "source": "project_metadata", "pov_filtered": False, "items_total": 1, "items_included": 1, "trimmed_items": 0}
    return {"status": "ok", "lines": ["author_voice_sample_chars=0"], "source": "project_metadata", "pov_filtered": False, "items_total": 0, "items_included": 0, "trimmed_items": 0}


def _preview_pacing(adapter, *, branch_uid: str, generation_mode: Any, pov_char: Any, participants: Any, item_limit: int) -> dict[str, Any]:
    getter = getattr(adapter, "get_branch_manuscript_stats", None)
    if getter is None:
        raise RuntimeError("manuscript stats capability is unavailable")
    stats = getter(branch_uid)
    total = stats.get("total") if isinstance(stats, dict) else None
    if not isinstance(total, dict):
        total = {}
    words = int(total.get("words") or 0)
    sentences = int(total.get("sentences") or 0)
    scenes = int(total.get("scenes") or 0)
    avg = round(words / scenes, 1) if scenes else 0
    lines = [f"words={words} sentences={sentences} scenes={scenes} avg_words_per_scene={avg}"]
    return {"status": "ok", "lines": lines, "source": "get_branch_manuscript_stats", "pov_filtered": False, "items_total": 0, "items_included": 0, "trimmed_items": 0}


def _preview_travel(adapter, *, branch_uid: str, generation_mode: Any, pov_char: Any, participants: Any, item_limit: int) -> dict[str, Any]:
    allowed = _allowed_actors(pov_char, participants)
    if _is_rp_like(generation_mode) and not allowed:
        return {"status": "omitted", "reason": "omitted_for_rp_pov_safety", "lines": [], "source": "get_character_location_timeline", "items_total": 0, "items_included": 0, "trimmed_items": 0}
    if not allowed:
        return {"status": "ok", "lines": ["travel: requires_pov_or_participants"], "source": "get_character_location_timeline", "pov_filtered": False, "items_total": 0, "items_included": 0, "trimmed_items": 0}
    getter = getattr(adapter, "get_character_location_timeline", None)
    if getter is None:
        raise RuntimeError("character location timeline capability is unavailable")
    lines = [f"allowed_actors={len(allowed)}"]
    included = 0
    for actor in sorted(allowed)[:3]:
        try:
            tl = getter(branch_uid, actor)
        except Exception:
            continue
        if not isinstance(tl, dict):
            continue
        entries = tl.get("timeline")
        seq = []
        if isinstance(entries, list):
            for entry in entries:
                if not isinstance(entry, dict):
                    continue
                locs = entry.get("locations_after_scene")
                if isinstance(locs, list) and locs:
                    seq.append(",".join(str(x) for x in locs[:3] if isinstance(x, str) and x))
        if seq:
            lines.append(f"- travel[{actor}]: " + " -> ".join(seq[-3:]))
            included += 1
        else:
            cur = tl.get("current_locations")
            if isinstance(cur, list) and cur:
                lines.append(f"- travel[{actor}]: current=" + ",".join(str(x) for x in cur[:3] if isinstance(x, str) and x))
                included += 1
    return {"status": "ok", "lines": lines, "source": "get_character_location_timeline", "pov_filtered": True, "items_total": included, "items_included": included, "trimmed_items": 0}


def _preview_lexicon(adapter, *, branch_uid: str, generation_mode: Any, pov_char: Any, participants: Any, item_limit: int) -> dict[str, Any]:
    getter = getattr(adapter, "resolve_world_info", None)
    if getter is None:
        raise RuntimeError("world info capability is unavailable")
    wi = getter(branch_uid)
    entries = wi.get("entries") if isinstance(wi, dict) else None
    terms: list[str] = []
    seen: set[str] = set()
    if isinstance(entries, list):
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            for k in ("key", "keysecondary"):
                vals = entry.get(k)
                if isinstance(vals, list):
                    for v in vals:
                        if isinstance(v, str) and v.strip() and v.strip() not in seen:
                            seen.add(v.strip())
                            terms.append(v.strip())
    total = len(terms)
    lines = [f"lexicon_terms={total}"]
    for term in terms[:item_limit]:
        lines.append(f"- {_clip_text(term, 40)}")
    trimmed = max(0, total - min(total, item_limit))
    if trimmed:
        lines.append(f"- ... trimmed {trimmed} more item(s)")
    return {"status": "ok", "lines": lines, "source": "resolve_world_info", "pov_filtered": False, "items_total": total, "items_included": min(total, item_limit), "trimmed_items": trimmed}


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
    scene_uid: Any = None,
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

    continuity_filter = resolve_continuity_filter(adapter, branch_uid, scene_uid)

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

        if mid not in ("plot_threads", "graph_analysis", "mentions", "continuity", "timeline", "character_arcs", "voice", "pacing", "travel", "lexicon"):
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
            elif mid == "continuity":
                built = _preview_continuity(adapter, branch_uid=branch_uid, generation_mode=generation_mode, pov_char=pov_char, participants=participants, item_limit=item_limit, filter_config=continuity_filter)
            elif mid == "timeline":
                built = _preview_timeline(adapter, branch_uid=branch_uid, generation_mode=generation_mode, pov_char=pov_char, participants=participants, item_limit=item_limit)
            elif mid == "character_arcs":
                built = _preview_character_arcs(adapter, branch_uid=branch_uid, generation_mode=generation_mode, pov_char=pov_char, participants=participants, item_limit=item_limit)
            elif mid == "voice":
                built = _preview_voice(adapter, branch_uid=branch_uid, generation_mode=generation_mode, pov_char=pov_char, participants=participants, item_limit=item_limit)
            elif mid == "pacing":
                built = _preview_pacing(adapter, branch_uid=branch_uid, generation_mode=generation_mode, pov_char=pov_char, participants=participants, item_limit=item_limit)
            elif mid == "travel":
                built = _preview_travel(adapter, branch_uid=branch_uid, generation_mode=generation_mode, pov_char=pov_char, participants=participants, item_limit=item_limit)
            else:
                built = _preview_lexicon(adapter, branch_uid=branch_uid, generation_mode=generation_mode, pov_char=pov_char, participants=participants, item_limit=item_limit)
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
        if built.get("dropped_links_total"):
            entry["dropped_links_total"] = built.get("dropped_links_total")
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
