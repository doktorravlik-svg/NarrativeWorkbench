"""Host capability registry and dry-run preview for module_policy (3C).

This module is advisory wiring support. It does NOT block generation by itself.
The pure resolver remains in module_policy.py.
"""
from __future__ import annotations

from typing import Any, Mapping

from .module_policy import MODULE_IDS, STYLE_POLICIES, resolve_modules


# Conservative host-availability map (factual, easy to adjust).
# "available" means the host currently has a real capability/surface for this
# module ID (can compute data). "injectable" means a bounded, safe context
# injector is implemented and allowed by current policy. While 3C is
# advisory-only, injectable is false for all modules (no runtime wiring).
HOST_MODULE_CAPABILITIES: dict[str, dict[str, Any]] = {
    "context_inspector": {
        "available": True,
        "injectable": False,
        "label": "Context Inspector / X-Ray",
        "reason": "Context preview / build_context API exists.",
        "injection_note": "Baseline capability already used by generation context builders; no separate module-context injector.",
        "planned_budget_tokens": 0,
    },
    "continuity": {
        "available": True,
        "injectable": True,
        "label": "Continuity / Audit",
        "reason": "Continuity review, impact, and continuity index APIs exist.",
        "injection_note": "POV-safe slice: only allowed-actor character targets + aggregate counts; author-only notes/other categories names never injected; RP without POV/participants omitted.",
        "planned_budget_tokens": 180,
    },
    "timeline": {
        "available": True,
        "injectable": True,
        "label": "Timeline",
        "reason": "Event link timeline exists (get_event_link_timeline).",
        "injection_note": "Bounded explicit event-link summary; POV/participants filter by character; RP without POV/participants omitted.",
        "planned_budget_tokens": 160,
    },
    "mentions": {
        "available": True,
        "injectable": True,
        "label": "Mentions",
        "reason": "Continuity index with explicitly declared mention targets exists (get_continuity_index).",
        "injection_note": "Bounded explicit mention-target summary; POV/participants filter to known actors; RP without POV/participants omitted.",
        "planned_budget_tokens": 180,
    },
    "plot_threads": {
        "available": True,
        "injectable": True,
        "label": "Plot Threads",
        "reason": "Narrative thread audit exists.",
        "injection_note": "Bounded deterministic unpaid-thread summary (audit_narrative_threads, POV/ACL-filtered).",
        "planned_budget_tokens": 180,
    },
    "character_arcs": {
        "available": True,
        "injectable": True,
        "label": "Character Arcs",
        "reason": "Branch-local character arcs exist (get_character_arc).",
        "injection_note": "Bounded arc summary for allowed actors only (ghost/lie/truth/want/need); RP without POV/participants omitted.",
        "planned_budget_tokens": 180,
    },
    "voice": {
        "available": True,
        "injectable": True,
        "label": "Voice / DNA",
        "reason": "Author Voice Sample metadata exists; voice module reports presence/length only (no duplicate content).",
        "injection_note": "Reports author_voice_sample_chars only; full Author Voice Sample remains a separate runtime block.",
        "planned_budget_tokens": 120,
    },
    "pacing": {
        "available": True,
        "injectable": True,
        "label": "Pacing",
        "reason": "Branch manuscript stats exist (get_branch_manuscript_stats).",
        "injection_note": "Deterministic manuscript pacing summary (words/sentences/scenes/avg per scene).",
        "planned_budget_tokens": 120,
    },
    "travel": {
        "available": True,
        "injectable": True,
        "label": "Travel",
        "reason": "Character location timeline exists (get_character_location_timeline).",
        "injection_note": "Bounded location-transition summary for allowed actors only; RP without POV/participants omitted.",
        "planned_budget_tokens": 120,
    },
    "lexicon": {
        "available": True,
        "injectable": True,
        "label": "Lexicon",
        "reason": "World Info entries/keywords exist (resolve_world_info).",
        "injection_note": "Bounded keyword/lexicon term list from World Info keys only (no entry bodies).",
        "planned_budget_tokens": 120,
    },
    "graph_analysis": {
        "available": True,
        "injectable": True,
        "label": "Graph / Impact Analysis",
        "reason": "Knowledge graph and impact graph APIs exist.",
        "injection_note": "Bounded graph-summary (get_knowledge_graph, POV/ACL-filtered, compact edge summary).",
        "planned_budget_tokens": 240,
    },
}

PLANNED_MODULE_CONTEXT_BUDGET_TOKENS = 1200
PLANNED_MODULE_CONTEXT_DEFAULT_BUDGET_TOKENS = 400


def host_available_modules() -> frozenset[str]:
    return frozenset(mid for mid, meta in HOST_MODULE_CAPABILITIES.items() if meta.get("available") is True)


def host_injectable_modules() -> frozenset[str]:
    # Injectable now = bounded injector exists and is safe to use now.
    # Advisory-only phase: empty by design (no generation wiring).
    return frozenset(mid for mid, meta in HOST_MODULE_CAPABILITIES.items() if meta.get("injectable") is True)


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


def _injection_status(meta: dict[str, Any]) -> str:
    if meta.get("injectable") is True:
        return "injectable"
    if meta.get("available") is True:
        return "available_not_injectable_yet"
    return "unavailable"


def preview_module_policy(*, style: str, preferences: Any = None) -> dict[str, Any]:
    """Dry-run module selection. No DB writes, no generation blocking."""
    if not isinstance(style, str) or style not in STYLE_POLICIES:
        raise ValueError("unknown module style")
    prefs = _normalize_preferences(preferences)
    available = host_available_modules()
    injectable = host_injectable_modules()
    selection = resolve_modules(style, prefs, available)
    policy = STYLE_POLICIES[style]
    modules = []
    planned_budget_total = 0
    for mid in sorted(MODULE_IDS):
        meta = HOST_MODULE_CAPABILITIES.get(mid, {})
        is_available = mid in available
        is_injectable = mid in injectable
        is_required = mid in policy.required
        is_recommended = mid in policy.recommended
        pref = prefs.get(mid)
        enabled = mid in selection.enabled
        planned_budget_tokens = int(meta.get("planned_budget_tokens") or 0)
        # Budget estimate is advisory/planning-only: only enabled modules that
        # are available could contribute context once injectors exist.
        planned_enabled_budget = planned_budget_tokens if (enabled and is_available) else 0
        planned_budget_total += planned_enabled_budget
        modules.append({
            "id": mid,
            "label": meta.get("label", mid),
            "available": is_available,
            "injectable": is_injectable,
            "injection_status": _injection_status(meta),
            "required": is_required,
            "recommended": is_recommended,
            "preference": pref,
            "enabled": enabled,
            "reason": meta.get("reason", ""),
            "injection_note": meta.get("injection_note", ""),
            "planned_budget_tokens": planned_budget_tokens,
            "planned_enabled_budget_tokens": planned_enabled_budget,
        })

    enabled_modules = sorted(selection.enabled)
    injectable_modules = sorted(mid for mid in selection.enabled if mid in injectable)
    available_not_injectable = sorted(mid for mid in selection.enabled if mid in available and mid not in injectable)
    unavailable_selected = sorted(mid for mid, v in prefs.items() if v is True and mid not in available)
    would_block_if_enforced = not selection.ready  # missing required host capabilities only

    budget_cap = PLANNED_MODULE_CONTEXT_DEFAULT_BUDGET_TOKENS
    budget_hard_max = PLANNED_MODULE_CONTEXT_BUDGET_TOKENS
    estimated_after_cap = min(planned_budget_total, budget_cap)
    return {
        "ok": True,
        "style": style,
        "ready": selection.ready,
        "blocking": False,  # No generation blocking; missing required is reported, not enforced.
        "would_block_if_enforced": would_block_if_enforced,
        "enforcement_policy": "block_only_missing_required_host_capabilities; unavailable optional modules never block",
        "missing_required": sorted(selection.missing_required),
        "enabled": enabled_modules,
        "recommended": sorted(selection.recommended),
        "available": sorted(available),
        "injectable": sorted(injectable),
        "enabled_injectable": injectable_modules,
        "enabled_available_not_injectable_yet": available_not_injectable,
        "unavailable_selected": unavailable_selected,
        "budget_estimate": {
            "mode": "advisory_planned_only",
            "enabled_available_total_tokens": planned_budget_total,
            "default_cap_tokens": budget_cap,
            "hard_max_tokens": budget_hard_max,
            "estimated_tokens_after_default_cap": estimated_after_cap,
            "note": "Estimate is planning-only. Only injectable modules are injected at generation time (opt-in, bounded).",
        },
        "modules": modules,
        "notes": [
            "Generation is not blocked by module policy. Missing required modules are reported only.",
            "Only injectable+enabled modules are injected into generation context (opt-in, bounded).",
            "would_block_if_enforced reflects missing required host capabilities only; optional unavailable modules never block.",
            "Author-only continuity must not be injected into RP/POV context.",
            "Core authorization and Canon rules cannot be overridden by module policy.",
        ],
    }
