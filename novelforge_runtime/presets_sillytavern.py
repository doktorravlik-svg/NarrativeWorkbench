"""SillyTavern prompt-preset import/export helpers.

Extracted from presets.py (R5) to keep ST-specific sanitization/mapping logic
isolated. Functions take a PresetStore instance (``store``) so they can reuse
store helpers without circular top-level imports.
"""
from __future__ import annotations

import copy
import re
from typing import Any

# SillyTavern import sanitization (clean import + lossless round-trip).
_ST_COMMENT_RE = re.compile(r"\{\{//[\s\S]*?\}\}")
_ST_MACRO_MAP = (
    (re.compile(r"\{\{char\}\}", re.I), "the active character"),
    (re.compile(r"\{\{user\}\}", re.I), "the user's character"),
    (re.compile(r"\{\{persona\}\}", re.I), "the user character's profile"),
    (re.compile(r"\{\{scenario\}\}", re.I), "the current scene context"),
)
_ST_CONFLICT_RE = re.compile(r"\b(no\s+(?:xml|tags|trackers|ooc|blocks)|prose\s+only)\b", re.I)
_ST_SEPARATOR_VALUES = {"", "---", "==="}
_ST_OVERRIDE_ID = "nf_st_contract_override"
_ST_OVERRIDE_RULE = (
    "[NovelForge Override]: Output contract blocks ([EVENT], [TRACKER_UPDATE], "
    "[INIT]) are mandatory when state changes, overriding any general "
    "prose-only restriction above."
)


def _clean_st_prompt_text(text: str) -> str:
    """Strip ST author comments {{// ...}} and neutralize ST macros.

    Comments/raw macros are author-only constructs that burn context tokens
    and confuse the model; the original is preserved separately on import
    (_st_raw_content) so export stays lossless. Idempotent on clean text.
    """
    cleaned = _ST_COMMENT_RE.sub("", text or "")
    for pat, repl in _ST_MACRO_MAP:
        cleaned = pat.sub(repl, cleaned)
    # collapse whitespace runs left by stripped comments, keep paragraph breaks
    cleaned = re.sub(r"[ \t]+\n", "\n", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def _is_st_separator(content: str) -> bool:
    """Empty / decorative separator prompt (ST '---' / '===' section headers)."""
    return (content or "").strip() in _ST_SEPARATOR_VALUES


def _synthesize_order_from_prompts(prompts: list[Any]) -> list[dict[str, Any]]:
    """Synthesize a flat prompt_order when an ST file has no prompt_order.

    Preserves the prompts-list order (unlike _extract_flat_order, which defaults
    to enabled=True and loses disabled/separator state). Separators are forced
    disabled.
    """
    out: list[dict[str, Any]] = []
    for p in prompts:
        if not isinstance(p, dict) or not isinstance(p.get("identifier"), str):
            continue
        enabled = bool(p.get("enabled", True))
        if _is_st_separator(p.get("content", "")):
            enabled = False
        out.append({"identifier": p["identifier"], "enabled": enabled})
    return out


def _detect_st_conflicts(prompts: list[Any]) -> list[tuple[str, str]]:
    """Return (identifier, matched_phrase) for ST modules that forbid NF blocks."""
    conflicts: list[tuple[str, str]] = []
    for p in prompts:
        if not isinstance(p, dict):
            continue
        content = str(p.get("content", ""))
        ident = str(p.get("identifier", "?"))
        for m in _ST_CONFLICT_RE.finditer(content):
            conflicts.append((ident, m.group(0)))
            break  # one report per module is enough
    return conflicts


_ST_SETTINGS_KEY_MAP = {
    "temperature": "temperature",
    "top_p": "top_p",
    "top_k": "top_k",
    "min_p": "min_p",
    "repetition_penalty": "repetition_penalty",
    "rep_pen": "repetition_penalty",
    "dry_multiplier": "dry_multiplier",
    "dry_base": "dry_base",
    "dry_allowed_length": "dry_allowed_length",
    "openai_max_context": "max_context",
    "max_length": "max_tokens",
    "openai_max_tokens": "max_tokens",
    "max_context": "max_context",
    "max_tokens": "max_tokens",
}


def _apply_st_settings(working: dict[str, Any], incoming: dict[str, Any]) -> None:
    """Copy scalar ST sampling/context settings into working.settings_reference."""
    settings = working.setdefault("settings_reference", {})
    for src_k, dst_k in _ST_SETTINGS_KEY_MAP.items():
        if src_k in incoming and isinstance(incoming[src_k], (int, float)):
            settings[dst_k] = incoming[src_k]


def export_sillytavern(store: Any, uid: str) -> dict[str, Any]:
    """Export a preset into SillyTavern 1.19.1 Prompt Manager Chat Completion JSON."""
    from .presets import MANDATORY_PARSER_MODULES, ST_MARKER_IDS, ST_MARKERS

    resolved = store.get_resolved_preset(uid)
    settings = resolved.get("settings_reference") or {}
    meta = resolved.get("novelforge_meta") or {}
    clean_mode = isinstance(meta.get("st_original_ids"), list) and bool(meta.get("st_original_ids"))
    st_original_ids = set(meta.get("st_original_ids") or [])
    st_marker_contents = meta.get("st_marker_contents") or {}
    flat_order = store._extract_flat_order(resolved.get("prompt_order", []))
    prompts_by_id = {
        p["identifier"]: copy.deepcopy(p)
        for p in resolved.get("prompts", [])
        if isinstance(p, dict) and "identifier" in p
    }
    order_enabled = {x["identifier"]: bool(x.get("enabled")) for x in flat_order}

    def entry(ident: str, p: dict[str, Any], enabled: bool, content: str) -> dict[str, Any]:
        return {
            "identifier": ident,
            "name": p.get("name", ident),
            "role": p.get("role", "system"),
            "content": content,
            "enabled": bool(enabled),
            "marker": False,
            "system_prompt": True,
            "forbid_overrides": ident in MANDATORY_PARSER_MODULES,
            "injection_position": int(p.get("injection_position", 1 if ident in ("post_history", "tracker_scene") else 0)),
            "injection_depth": int(p.get("injection_depth", 0 if ident in ("post_history", "tracker_scene") else 4)),
            "injection_trigger": list(p.get("injection_trigger", [])),
        }

    st_prompts: list[dict[str, Any]] = [
        {
            "identifier": "nf_divider_core",
            "name": "=== NOVELFORGE MODULES ===",
            "role": "system",
            "content": "",
            "enabled": False,
            "marker": False,
        }
    ]
    st_order: list[dict[str, Any]] = [{"identifier": "nf_divider_core", "enabled": False}]
    post_history_items: list[tuple[dict[str, Any], dict[str, Any]]] = []

    def emit(ident: str, p: dict[str, Any], enabled: bool, content: str) -> None:
        if ident == "post_history":
            post_history_items.append((entry(ident, p, enabled, content), {"identifier": ident, "enabled": bool(enabled)}))
        else:
            st_prompts.append(entry(ident, p, enabled, content))
            st_order.append({"identifier": ident, "enabled": bool(enabled)})

    if clean_mode:
        ordered_ids: list[str] = []
        snapshot = meta.get("st_order_snapshot")
        if isinstance(snapshot, list):
            for x in snapshot:
                if isinstance(x, str) and x not in ordered_ids:
                    ordered_ids.append(x)
        for item in flat_order:
            ident = item["identifier"]
            if ident != "nf_divider_core" and ident not in ordered_ids:
                ordered_ids.append(ident)
        for ident in ordered_ids:
            if ident == "nf_divider_core":
                continue
            if ident in ST_MARKER_IDS:
                # Markers live in meta.st_marker_contents, not prompts.
                st_prompts.append({
                    "identifier": ident,
                    "name": next((m["name"] for m in ST_MARKERS if m["identifier"] == ident), ident),
                    "role": "system",
                    "content": st_marker_contents.get(ident, ""),
                    "enabled": True,
                    "marker": True,
                })
                st_order.append({"identifier": ident, "enabled": True})
                continue
            p = prompts_by_id.get(ident)
            if p is None:
                continue
            if p.get("_nf_injected") and ident not in st_original_ids:
                continue  # NF-only scaffolding (styles, override, mandatory): skip on ST export
            raw = p.get("_st_raw_content")
            content = raw if isinstance(raw, str) else p.get("content", "")
            emit(ident, p, order_enabled.get(ident, True), content)
        # markers not present in the snapshot: append enabled with stored content
        for ident in ST_MARKER_IDS:
            if ident in ordered_ids:
                continue
            st_prompts.append({
                "identifier": ident,
                "name": next((m["name"] for m in ST_MARKERS if m["identifier"] == ident), ident),
                "role": "system",
                "content": st_marker_contents.get(ident, ""),
                "enabled": True,
                "marker": True,
            })
            st_order.append({"identifier": ident, "enabled": True})
    else:
        # Classic layout (backward compatible with the roundtrip test).
        for item in flat_order:
            ident = item["identifier"]
            if ident in ST_MARKER_IDS:
                continue
            p = prompts_by_id.get(ident)
            if not p:
                continue
            if ident == "post_history":
                post_history_items.append((entry(ident, p, bool(item["enabled"]), p.get("content", "")),
                                           {"identifier": ident, "enabled": bool(item["enabled"])}))
            else:
                st_prompts.append(entry(ident, p, bool(item["enabled"]), p.get("content", "")))
                st_order.append({"identifier": ident, "enabled": bool(item["enabled"])})
        for marker in ST_MARKERS:
            st_prompts.append(copy.deepcopy(marker))
            st_order.append({"identifier": marker["identifier"], "enabled": True})
    for entry_item, ord_item in post_history_items:
        st_prompts.append(entry_item)
        st_order.append(ord_item)
    return {
        "name": resolved.get("name", uid),
        "temperature": float(settings.get("temperature", 0.9)),
        "top_p": float(settings.get("top_p", 0.92)),
        "top_k": int(settings.get("top_k", 0)),
        "min_p": float(settings.get("min_p", 0.05)),
        "repetition_penalty": float(settings.get("repetition_penalty", 1.05)),
        "dry_multiplier": float(settings.get("dry_multiplier", 0.8)),
        "dry_base": float(settings.get("dry_base", 1.75)),
        "dry_allowed_length": int(settings.get("dry_allowed_length", 2)),
        "openai_max_context": int(settings.get("max_context", 32768)),
        "openai_max_tokens": int(settings.get("max_tokens", 2048)),
        "squash_system_messages": True,
        "prompts": st_prompts,
        "prompt_order": [
            {"character_id": 100000, "order": copy.deepcopy(st_order)},
            {"character_id": 100001, "order": copy.deepcopy(st_order)},
        ],
        "novelforge_meta": copy.deepcopy(meta),
    }


def build_clean_import(
    store: Any,
    base: dict[str, Any],
    incoming: dict[str, Any],
    incoming_prompts: list[Any],
    *,
    name_override: str | None = None,
) -> tuple[dict[str, Any], set[str], dict[str, str], list[str]]:
    """Build a clean standalone preset from a foreign ST file."""
    from .presets import MANDATORY_PARSER_MODULES, ST_MARKER_IDS

    working = copy.deepcopy(base)
    working["name"] = (name_override or incoming.get("name") or "Imported Preset").strip()
    _apply_st_settings(working, incoming)

    mandatory = set(MANDATORY_PARSER_MODULES)
    marker_ids = ST_MARKER_IDS | {"nf_divider_core"}

    # ST identifiers that override/append base modules (computed before the
    # disable pass so those base modules are left for the ST merge pass).
    st_ids: set[str] = set()
    for p in incoming_prompts:
        if isinstance(p, dict) and isinstance(p.get("identifier"), str):
            ident = p["identifier"]
            if ident in marker_ids:
                continue
            st_ids.add(ident)

    # Disable base style/genre modules; keep mandatory and ST-overridden base
    # modules for the merge pass below.
    base_prompts = {p["identifier"]: p for p in working.get("prompts", [])
                    if isinstance(p, dict) and "identifier" in p}
    for p in working.get("prompts", []):
        if not isinstance(p, dict) or "identifier" not in p:
            continue
        ident = p["identifier"]
        if ident in mandatory:
            p["enabled"] = True
            p["_nf_injected"] = True  # NF-only scaffolding; skipped on ST export
        elif ident in st_ids:
            pass  # ST merge pass enables/replaces this base module
        elif ident in marker_ids:
            pass  # not an NF base module normally; leave untouched
        else:
            p["enabled"] = False
            p["_nf_injected"] = True

    # Merge ST prompts (cleaned, lossless raw, separators disabled).
    marker_contents: dict[str, str] = {}
    preserved_markers: list[str] = []
    for p in incoming_prompts:
        if not isinstance(p, dict) or not isinstance(p.get("identifier"), str):
            continue
        ident = p["identifier"]
        if ident in marker_ids or p.get("marker") is True:
            preserved_markers.append(ident)
            marker_contents[ident] = p.get("content", "")
            continue
        if ident == "nf_divider_core":
            continue
        raw = str(p.get("content", ""))
        cleaned = _clean_st_prompt_text(raw)
        enabled = bool(p.get("enabled", True))
        if _is_st_separator(p.get("content", "")):
            enabled = False
        if ident in base_prompts:
            target = base_prompts[ident]
            target["content"] = cleaned
            target["enabled"] = enabled
            target.pop("_nf_injected", None)  # ST owns this module now
            for extra in ("injection_position", "injection_depth", "injection_trigger", "role"):
                if extra in p:
                    target[extra] = p[extra]
            if raw != cleaned:
                target["_st_raw_content"] = raw
        else:
            entry = copy.deepcopy(p)
            entry["content"] = cleaned
            entry["enabled"] = enabled
            entry.setdefault("role", "system")
            entry.setdefault("marker", False)
            if raw != cleaned:
                entry["_st_raw_content"] = raw
            working["prompts"].append(entry)

    # prompt_order: ST order (incoming prompt_order or synthesized from the
    # per-prompt enabled flags) + base modules not in ST (mandatory enabled,
    # others disabled) + a completeness sweep for any prompt missing from order.
    if "prompt_order" in incoming:
        st_order = [x for x in store._extract_flat_order(incoming["prompt_order"])
                    if x["identifier"] not in marker_ids and x["identifier"] != "nf_divider_core"]
    else:
        st_order = [x for x in _synthesize_order_from_prompts(incoming_prompts)
                    if x["identifier"] not in marker_ids and x["identifier"] != "nf_divider_core"]
    st_enabled = {
        p["identifier"]: (bool(p.get("enabled", True)) and not _is_st_separator(p.get("content", "")))
        for p in incoming_prompts
        if isinstance(p, dict) and isinstance(p.get("identifier"), str)
    }
    for item in st_order:
        if item["identifier"] in st_enabled:
            item["enabled"] = st_enabled[item["identifier"]]
    seen = {x["identifier"] for x in st_order}
    for item in store._extract_flat_order(base.get("prompt_order", [])):
        ident = item["identifier"]
        if ident in seen:
            continue
        seen.add(ident)
        st_order.append({"identifier": ident, "enabled": ident in mandatory})
    for p in working.get("prompts", []):
        if not isinstance(p, dict) or "identifier" not in p:
            continue
        ident = p["identifier"]
        if ident in seen or ident in marker_ids:
            continue
        seen.add(ident)
        st_order.append({
            "identifier": ident,
            "enabled": bool(p.get("enabled", True)) and not _is_st_separator(p.get("content", "")),
        })
    working["prompt_order"] = st_order

    # Meta: original ST ids, marker contents, and a flat order snapshot
    # (markers + modules + divider) used to restore them on export.
    w_meta = working.setdefault("novelforge_meta", {})
    w_meta["st_original_ids"] = sorted(st_ids)
    w_meta["st_marker_contents"] = marker_contents
    w_meta["st_markers"] = preserved_markers
    if "prompt_order" in incoming:
        snap_items = store._extract_flat_order(incoming["prompt_order"])
    else:
        snap_items = _synthesize_order_from_prompts(incoming_prompts)
    snapshot: list[str] = []
    for x in snap_items:
        ident = x.get("identifier")
        if isinstance(ident, str) and ident not in snapshot:
            snapshot.append(ident)
    w_meta["st_order_snapshot"] = snapshot

    return working, st_ids, marker_contents, preserved_markers


def add_st_override_module(store: Any, working: dict[str, Any], conflicts: list[tuple[str, str]]) -> dict[str, Any]:
    """Append an enabled, _nf_injected override module at the end of the order."""
    rule = _ST_OVERRIDE_RULE
    if conflicts:
        rule += " Conflicting ST modules: " + "; ".join(
            f"{ident} ({match})" for ident, match in conflicts)
    prompts = working.setdefault("prompts", [])
    existing = next((p for p in prompts if isinstance(p, dict) and p.get("identifier") == _ST_OVERRIDE_ID), None)
    if existing is not None:
        existing["content"] = rule
        existing["enabled"] = True
        existing["_nf_injected"] = True
    else:
        prompts.append({
            "identifier": _ST_OVERRIDE_ID,
            "name": "NovelForge ST contract override",
            "role": "system",
            "content": rule,
            "enabled": True,
            "marker": False,
            "_nf_injected": True,
        })
    order = store._extract_flat_order(working.get("prompt_order", []))
    order = [x for x in order if x["identifier"] != _ST_OVERRIDE_ID]
    order.append({"identifier": _ST_OVERRIDE_ID, "enabled": True})
    working["prompt_order"] = order
    return working


def import_sillytavern(
    store: Any,
    raw_bytes: bytes,
    *,
    name_override: str | None = None,
    storage_format: str = "delta",
    clean_import: bool | None = None,
) -> dict[str, Any]:
    """Import a SillyTavern preset JSON into a NovelForge user preset."""
    import json

    from .presets import MAX_IMPORT_BYTES, PresetError, ST_MARKER_IDS

    if len(raw_bytes) > MAX_IMPORT_BYTES:
        raise PresetError("Preset file exceeds 2 MB limit")
    try:
        incoming = json.loads(raw_bytes.decode("utf-8"))
    except Exception as exc:
        raise PresetError("Invalid JSON preset file") from exc
    if not isinstance(incoming, dict):
        raise PresetError("Preset root must be a JSON object")

    is_foreign_st = not (isinstance(incoming.get("novelforge_meta"), dict) and incoming["novelforge_meta"])
    if clean_import is None:
        clean_import = is_foreign_st
    use_clean = bool(clean_import and is_foreign_st)
    incoming_prompts = incoming.get("prompts") if isinstance(incoming.get("prompts"), list) else []

    base = store.load_base()
    if use_clean:
        working, st_ids, marker_contents, preserved_markers = build_clean_import(
            store, base, incoming, incoming_prompts, name_override=name_override)
    else:
        # Legacy path (NF-native re-import or explicit clean_import=False):
        # original base-mixing behavior, unchanged for backward compatibility.
        working = copy.deepcopy(base)
        working["name"] = (name_override or incoming.get("name") or "Imported Preset").strip()
        _apply_st_settings(working, incoming)
        if isinstance(incoming.get("prompts"), list):
            base_prompts = {p["identifier"]: p for p in working["prompts"] if "identifier" in p}
            preserved_markers = []
            for p in incoming["prompts"]:
                if not isinstance(p, dict) or not isinstance(p.get("identifier"), str):
                    continue
                ident = p["identifier"]
                if ident in ST_MARKER_IDS or p.get("marker") is True:
                    preserved_markers.append(ident)
                    continue
                if ident == "nf_divider_core":
                    continue
                if ident in base_prompts:
                    base_prompts[ident]["content"] = str(p.get("content", base_prompts[ident].get("content", "")))
                    for extra in ("injection_position", "injection_depth", "injection_trigger", "role"):
                        if extra in p:
                            base_prompts[ident][extra] = p[extra]
                else:
                    working["prompts"].append(copy.deepcopy(p))
            working.setdefault("novelforge_meta", {})["st_markers"] = preserved_markers
        if "prompt_order" in incoming:
            imported_order = store._extract_flat_order(incoming["prompt_order"])
            filtered_order = [x for x in imported_order if x["identifier"] not in ST_MARKER_IDS and x["identifier"] != "nf_divider_core"]
            if filtered_order:
                seen = {x["identifier"] for x in filtered_order}
                for b_item in store._extract_flat_order(base.get("prompt_order", [])):
                    if b_item["identifier"] not in seen:
                        filtered_order.append(b_item)
            working["prompt_order"] = filtered_order
        base_meta = base.get("novelforge_meta") or {}
        w_meta = working.setdefault("novelforge_meta", {})
        w_meta["pick_one"] = copy.deepcopy(base_meta.get("pick_one", {}))
        w_meta["requires"] = copy.deepcopy(base_meta.get("requires", {}))
        w_meta["groups"] = copy.deepcopy(base_meta.get("groups", {}))
        st_ids, marker_contents = set(), {}

    if use_clean:
        w_meta = working.setdefault("novelforge_meta", {})
        base_meta = base.get("novelforge_meta") or {}
        w_meta["pick_one"] = copy.deepcopy(base_meta.get("pick_one", {}))
        w_meta["requires"] = copy.deepcopy(base_meta.get("requires", {}))
        w_meta["groups"] = copy.deepcopy(base_meta.get("groups", {}))
        conflicts = _detect_st_conflicts(incoming_prompts)
        w_meta["st_conflicts"] = [{"identifier": i, "match": m} for i, m in conflicts]
        if conflicts:
            working = add_st_override_module(store, working, conflicts)

    result = store.save_user_preset(
        name=working["name"],
        preset_data=working,
        storage_format=("full" if use_clean else storage_format),
    )
    if use_clean:
        warnings = list(result.get("warnings") or [])
        for ident, match in conflicts:
            warnings.append(
                f"ST conflict in '{ident}': '{match}' — [NovelForge Override] appended "
                f"to {_ST_OVERRIDE_ID}; disable that module if unintended.")
        result["warnings"] = warnings
        result["clean_import"] = True
        result["st_original_ids"] = sorted(st_ids)
    return result
