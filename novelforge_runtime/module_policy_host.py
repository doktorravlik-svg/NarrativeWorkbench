"""Host capability registry and dry-run preview for module_policy (3C).

This module is advisory wiring support. It does NOT block generation by itself.
The pure resolver remains in module_policy.py.
"""
from __future__ import annotations

from typing import Any, Mapping

from .module_policy import MODULE_IDS, STYLE_POLICIES, resolve_modules


# Conservative host-availability map (factual, easy to adjust).
# "available" means the host currently has a real capability/surface for this
# module ID. It does NOT mean the module is auto-injected into prompts.
HOST_MODULE_CAPABILITIES: dict[str, dict[str, Any]] = {
    "context_inspector": {
        "available": True,
        "label": "Context Inspector / X-Ray",
        "reason": "Context preview / build_context API exists.",
    },
    "continuity": {
        "available": True,
        "label": "Continuity / Audit",
        "reason": "Continuity review, impact, and narrative audit APIs exist.",
    },
    "timeline": {
        "available": False,
        "label": "Timeline",
        "reason": "No standalone timeline analysis module wired as a module-policy capability.",
    },
    "mentions": {
        "available": True,
        "label": "Mentions",
        "reason": "Mention parsing/search and lore surfaces exist.",
    },
    "plot_threads": {
        "available": True,
        "label": "Plot Threads",
        "reason": "Narrative thread audit exists.",
    },
    "character_arcs": {
        "available": False,
        "label": "Character Arcs",
        "reason": "No standalone character-arc analysis module wired as a module-policy capability.",
    },
    "voice": {
        "available": False,
        "label": "Voice / Narrative DNA",
        "reason": "Voice sample/Narrative DNA signals exist, but no module-policy hook is wired.",
    },
    "pacing": {
        "available": False,
        "label": "Pacing",
        "reason": "No standalone pacing analysis module wired as a module-policy capability.",
    },
    "travel": {
        "available": False,
        "label": "Travel",
        "reason": "No standalone travel analysis module wired as a module-policy capability.",
    },
    "lexicon": {
        "available": False,
        "label": "Lexicon",
        "reason": "No standalone lexicon analysis module wired as a module-policy capability.",
    },
    "graph_analysis": {
        "available": True,
        "label": "Graph / Impact Analysis",
        "reason": "Knowledge graph and impact graph APIs exist.",
    },
}


def host_available_modules() -> frozenset[str]:
    return frozenset(mid for mid, meta in HOST_MODULE_CAPABILITIES.items() if meta.get("available") is True)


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


def preview_module_policy(*, style: str, preferences: Any = None) -> dict[str, Any]:
    """Dry-run module selection. No DB writes, no generation blocking."""
    if not isinstance(style, str) or style not in STYLE_POLICIES:
        raise ValueError("unknown module style")
    prefs = _normalize_preferences(preferences)
    available = host_available_modules()
    selection = resolve_modules(style, prefs, available)
    policy = STYLE_POLICIES[style]
    modules = []
    for mid in sorted(MODULE_IDS):
        meta = HOST_MODULE_CAPABILITIES.get(mid, {})
        is_available = mid in available
        is_required = mid in policy.required
        is_recommended = mid in policy.recommended
        pref = prefs.get(mid)
        modules.append({
            "id": mid,
            "label": meta.get("label", mid),
            "available": is_available,
            "required": is_required,
            "recommended": is_recommended,
            "preference": pref,
            "enabled": mid in selection.enabled,
            "reason": meta.get("reason", ""),
        })
    return {
        "ok": True,
        "style": style,
        "ready": selection.ready,
        "blocking": False,  # 3C decision pending: preview only, no generation blocking.
        "missing_required": sorted(selection.missing_required),
        "enabled": sorted(selection.enabled),
        "recommended": sorted(selection.recommended),
        "available": sorted(available),
        "modules": modules,
        "notes": [
            "Preview only: module policy is not wired to generation blocking yet (3C decision pending).",
            "Author-only continuity must not be injected into RP/POV context.",
            "Core authorization and Canon rules cannot be overridden by module policy.",
        ],
    }
