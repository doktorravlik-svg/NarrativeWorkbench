"""Author-controlled literary style and genre guidance for prose presentation.

This module is deliberately separate from provider sampling and access policy.
It emits bounded prose guidance only; Canon, POV authorization and output
contracts remain authoritative and must never be overridden by style settings.
"""
from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path

from .file_lock import atomic_write_text, interprocess_lock

STYLE_IDS = frozenset({
    "style_restrained_literary", "style_psychological_realism", "style_grim_realism",
    "style_philosophical_sf", "style_atmospheric_magic_realism", "style_dynamic_thriller",
    "style_minimal", "style_cinematic", "style_lyrical_sensory",
    "style_naturalistic_dialogue", "style_free_indirect", "style_camera_objective",
    "style_epistolary", "style_wry_sardonic", "style_pulp_adventure",
})
GENRE_IDS = frozenset({
    "gothic_horror", "psychological_horror", "cosmic_horror", "folk_horror",
    "romance", "dark_romance", "romantic_fantasy", "cozy_mystery", "space_opera",
    "urban_fantasy", "progression_fantasy", "slice_of_life", "family_saga",
    "comedy_satire", "heist_caper", "fantasy", "science_fiction", "thriller",
    "mystery", "noir", "historical_fiction", "literary_fiction",
})
TONE_IDS = frozenset({
    "neutral", "intimate", "restrained", "wry", "hopeful", "melancholic",
    "ominous", "tense", "romantic", "gritty", "wonder_filled", "comic",
})
DIMENSIONS = {
    "pov_distance": "POV distance",
    "description_density": "descriptive density",
    "dialogue_density": "dialogue density",
    "sentence_rhythm": "sentence rhythm variation",
    "pacing": "pacing intensity",
    "sensory_detail": "sensory detail",
    "internal_thought": "interiority",
    "metaphor_density": "metaphor density",
    "formality": "register formality",
    "emotional_restraint": "emotional restraint",
    "show_tell_balance": "show-versus-tell balance",
}
_CUSTOM_MAX = 1200


def _choice(value, allowed, label):
    if value is None or value == "":
        return None
    if not isinstance(value, str) or value not in allowed:
        raise ValueError("unsupported " + label)
    return value


def compose_narrative_guidance(*, enabled=True, style_id=None, genre_id=None,
                               tone_id=None, intensity=50, dimensions=None,
                               custom_instruction=None):
    """Return a deterministic, bounded system instruction for prose presentation.

    Values are author controls. Missing settings add no instruction. Numeric
    dimensions are 0..100. Freeform custom text is bounded and sanitized for
    control characters. This function never accepts sampling or ACL settings.
    """
    if type(enabled) is not bool:
        raise ValueError("enabled must be boolean")
    if not enabled:
        return ""
    style_id = _choice(style_id, STYLE_IDS, "narrative style")
    genre_id = _choice(genre_id, GENRE_IDS, "genre")
    tone_id = _choice(tone_id, TONE_IDS, "tone")
    if type(intensity) is not int or not 0 <= intensity <= 100:
        raise ValueError("intensity must be an integer from 0 to 100")
    if dimensions is None:
        dimensions = {}
    if not isinstance(dimensions, dict) or set(dimensions) - set(DIMENSIONS):
        raise ValueError("unknown narrative dimension")
    normalized = {}
    for key, value in dimensions.items():
        if type(value) is not int or not 0 <= value <= 100:
            raise ValueError("dimension values must be integers from 0 to 100")
        normalized[key] = value
    if custom_instruction is not None:
        if not isinstance(custom_instruction, str):
            raise ValueError("custom instruction must be text")
        custom_instruction = custom_instruction.strip()
        if len(custom_instruction) > _CUSTOM_MAX or any(
            ord(ch) < 32 and ch not in "\n\t" for ch in custom_instruction
        ):
            raise ValueError("custom instruction is too long or contains control codes")
    if not any((style_id, genre_id, tone_id, normalized, custom_instruction)):
        return ""
    lines = [
        "[Author-controlled Narrative Presentation]",
        "Apply these settings only to prose presentation. They do not change established facts, "
        "Canon, chronology, character knowledge, POV permissions, source visibility, safety rules, "
        "or the required output format. If any setting conflicts with those constraints, ignore "
        "the conflicting part and preserve the higher-priority rule.",
    ]
    if style_id:
        lines.append("Literary style: " + style_id.removeprefix("style_").replace("_", " ") + ".")
    if genre_id:
        lines.append("Genre conventions: " + genre_id.replace("_", " ") +
                     "; use conventions as guidance, not as permission to force clichés.")
    if tone_id:
        lines.append("Tone: " + tone_id.replace("_", " ") + ".")
    if style_id or genre_id or tone_id:
        lines.append("Author-selected guidance intensity: %d/100." % intensity)
    if normalized:
        lines.append("Adjust prose dimensions (0 = minimize, 50 = balanced, 100 = emphasize):")
        for key in sorted(normalized):
            lines.append("- %s: %d/100." % (DIMENSIONS[key], normalized[key]))
    if custom_instruction:
        lines.append("Additional author style note (subordinate to all constraints above):")
        lines.append(custom_instruction)
    return "\n".join(lines)


# --- Named custom literary presets (3B) --------------------------------------
# These are author-named narrative style presets (literary guidance only).
# They are NOT the 6 "module styles" from module_policy.py.

_NS_PRESET_NAME_MAX = 120
_NS_PRESET_LIMIT = 200


def _ns_now_iso():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _normalize_ns_settings(value):
    """Validate and normalize a narrative style settings object."""
    if not isinstance(value, dict):
        raise ValueError("settings must be an object")
    allowed = {"enabled", "style_id", "genre_id", "tone_id", "intensity", "dimensions", "custom_instruction"}
    if set(value) - allowed:
        raise ValueError("settings contains unsupported keys")
    # Authoritative value validation.
    compose_narrative_guidance(**value)
    out = {}
    if "enabled" in value:
        out["enabled"] = bool(value["enabled"])
    for key in ("style_id", "genre_id", "tone_id", "custom_instruction"):
        v = value.get(key)
        if v is None:
            continue
        if not isinstance(v, str):
            raise ValueError(f"{key} must be text or null")
        v = v.strip()
        if v:
            out[key] = v
    intensity = value.get("intensity")
    if intensity is not None:
        if type(intensity) is not int or not 0 <= intensity <= 100:
            raise ValueError("intensity must be an integer from 0 to 100")
        out["intensity"] = intensity
    dims = value.get("dimensions")
    if dims is not None:
        if not isinstance(dims, dict):
            raise ValueError("dimensions must be an object")
        clean_dims = {}
        for dk, dv in dims.items():
            if dk not in DIMENSIONS:
                raise ValueError("unknown narrative dimension")
            if type(dv) is not int or not 0 <= dv <= 100:
                raise ValueError("dimension values must be integers from 0 to 100")
            if dv != 50:
                clean_dims[dk] = dv
        if clean_dims:
            out["dimensions"] = clean_dims
    return out


class NarrativeStylePresetStore:
    """Small JSON store for named custom literary style presets (data/ dir)."""

    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.lock_path = self.path.with_suffix(self.path.suffix + ".lock")

    def _load(self):
        if not self.path.exists():
            return {"version": 1, "presets": []}
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except Exception as e:
            raise ValueError(f"narrative style presets file is invalid: {e}")
        if not isinstance(data, dict):
            raise ValueError("narrative style presets file must be an object")
        presets = data.get("presets", [])
        if not isinstance(presets, list):
            raise ValueError("narrative style presets must be a list")
        return {"version": 1, "presets": presets}

    def _save(self, data):
        atomic_write_text(self.path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")

    def list_presets(self):
        with interprocess_lock(self.lock_path):
            data = self._load()
            out = []
            for p in data.get("presets", []):
                if isinstance(p, dict):
                    out.append(self._public(p))
            return out

    def get_preset(self, uid):
        if not isinstance(uid, str) or not uid.strip():
            raise ValueError("preset uid is required")
        with interprocess_lock(self.lock_path):
            data = self._load()
            for p in data.get("presets", []):
                if isinstance(p, dict) and p.get("uid") == uid:
                    return self._public(p)
        raise ValueError("narrative style preset not found")

    def save_preset(self, *, uid=None, name, settings, base_revision=None):
        if not isinstance(name, str) or not name.strip():
            raise ValueError("name is required")
        name = name.strip()
        if len(name) > _NS_PRESET_NAME_MAX:
            raise ValueError("name is too long")
        settings = _normalize_ns_settings(settings)
        now = _ns_now_iso()
        with interprocess_lock(self.lock_path):
            data = self._load()
            presets = [p for p in data.get("presets", []) if isinstance(p, dict)]
            existing = None
            if uid is not None:
                if not isinstance(uid, str) or not uid.strip():
                    raise ValueError("uid must be text")
                for p in presets:
                    if p.get("uid") == uid:
                        existing = p
                        break
                if existing is None:
                    raise ValueError("narrative style preset not found")
                if base_revision is not None:
                    if type(base_revision) is not int or base_revision < 1:
                        raise ValueError("base_revision must be a positive integer")
                    if int(existing.get("revision") or 1) != base_revision:
                        raise ValueError("revision conflict")
                existing["name"] = name
                existing["settings"] = settings
                existing["revision"] = int(existing.get("revision") or 1) + 1
                existing["updated_at"] = now
                data["presets"] = presets
                self._save(data)
                return self._public(existing)
            # create
            if len(presets) >= _NS_PRESET_LIMIT:
                raise ValueError("too many narrative style presets")
            preset = {
                "uid": "ns-" + uuid.uuid4().hex[:16],
                "name": name,
                "revision": 1,
                "settings": settings,
                "created_at": now,
                "updated_at": now,
            }
            presets.append(preset)
            data["presets"] = presets
            self._save(data)
            return self._public(preset)

    def delete_preset(self, uid):
        if not isinstance(uid, str) or not uid.strip():
            raise ValueError("preset uid is required")
        with interprocess_lock(self.lock_path):
            data = self._load()
            presets = [p for p in data.get("presets", []) if isinstance(p, dict)]
            new_presets = [p for p in presets if p.get("uid") != uid]
            if len(new_presets) == len(presets):
                raise ValueError("narrative style preset not found")
            data["presets"] = new_presets
            self._save(data)
        return {"deleted": True, "uid": uid}

    def export_preset(self, uid):
        preset = self.get_preset(uid)
        return {
            "format": "novelforge_narrative_style_preset_v1",
            "preset": preset,
        }

    def import_preset(self, payload, *, overwrite=False):
        if not isinstance(payload, dict):
            raise ValueError("import payload must be an object")
        fmt = payload.get("format")
        if fmt != "novelforge_narrative_style_preset_v1":
            raise ValueError("unsupported narrative style preset format")
        p = payload.get("preset")
        if not isinstance(p, dict):
            raise ValueError("preset must be an object")
        # Prototype pollution guard / allowed keys only.
        allowed = {"uid", "name", "revision", "settings", "created_at", "updated_at"}
        if set(p.keys()) - allowed:
            raise ValueError("preset contains unsupported keys")
        name = p.get("name")
        settings = p.get("settings")
        # validate
        settings = _normalize_ns_settings(settings)
        if not isinstance(name, str) or not name.strip():
            raise ValueError("name is required")
        name = name.strip()[:_NS_PRESET_NAME_MAX]
        uid = p.get("uid")
        if uid is not None and (not isinstance(uid, str) or not uid.strip() or len(uid) > 80):
            raise ValueError("uid is invalid")
        with interprocess_lock(self.lock_path):
            data = self._load()
            presets = [x for x in data.get("presets", []) if isinstance(x, dict)]
            existing = None
            if uid:
                for x in presets:
                    if x.get("uid") == uid:
                        existing = x
                        break
            if existing is not None and not overwrite:
                raise ValueError("preset uid already exists")
            now = _ns_now_iso()
            if existing is not None:
                existing["name"] = name
                existing["settings"] = settings
                existing["revision"] = int(existing.get("revision") or 1) + 1
                existing["updated_at"] = now
                data["presets"] = presets
                self._save(data)
                return self._public(existing)
            if len(presets) >= _NS_PRESET_LIMIT:
                raise ValueError("too many narrative style presets")
            new_uid = uid if (isinstance(uid, str) and uid.strip()) else ("ns-" + uuid.uuid4().hex[:16])
            if any(x.get("uid") == new_uid for x in presets):
                raise ValueError("preset uid already exists")
            preset = {
                "uid": new_uid,
                "name": name,
                "revision": 1,
                "settings": settings,
                "created_at": now,
                "updated_at": now,
            }
            presets.append(preset)
            data["presets"] = presets
            self._save(data)
            return self._public(preset)

    def _public(self, p):
        if not isinstance(p, dict):
            return {}
        return {
            "uid": p.get("uid"),
            "name": p.get("name"),
            "revision": int(p.get("revision") or 1),
            "settings": p.get("settings") if isinstance(p.get("settings"), dict) else {},
            "created_at": p.get("created_at"),
            "updated_at": p.get("updated_at"),
        }


# --- 3B: Conflict Inspector / advisory genre-style mapping -------------------
# Advisory only (NOT wired to generation, NOT mutating NovelForge_v2.2.4.json).
# Module IDs reference module_policy.MODULE_IDS for human guidance.

GENRE_MODULE_SUGGESTIONS = {
    "mystery": {"recommended": ["continuity", "timeline", "mentions", "plot_threads"], "note": "Track clues, timeline, and suspects."},
    "thriller": {"recommended": ["pacing", "timeline", "plot_threads"], "note": "Keep pressure, pacing, and cause/effect tight."},
    "romance": {"recommended": ["character_arcs", "voice", "mentions"], "note": "Prioritize relationship arcs and character voice."},
    "fantasy": {"recommended": ["continuity", "timeline", "plot_threads", "travel"], "note": "Track world rules, lore continuity, and travel."},
    "science_fiction": {"recommended": ["continuity", "timeline", "plot_threads"], "note": "Track world rules, causality, and tech consistency."},
    "horror": {"recommended": ["pacing", "voice", "continuity"], "note": "Control dread pacing and sensory consistency."},
    "historical_fiction": {"recommended": ["continuity", "timeline", "travel", "mentions"], "note": "Track timeline, setting details, and references."},
    "literary_fiction": {"recommended": ["character_arcs", "voice", "pacing"], "note": "Prioritize interiority, voice, and thematic arcs."},
    "young_adult": {"recommended": ["character_arcs", "voice", "pacing"], "note": "Prioritize voice, agency, and pacing."},
    "adventure": {"recommended": ["pacing", "travel", "plot_threads"], "note": "Track movement, stakes, and momentum."},
    "dystopian": {"recommended": ["continuity", "plot_threads", "character_arcs"], "note": "Track world rules and social stakes."},
    "comedy": {"recommended": ["voice", "pacing", "mentions"], "note": "Preserve comedic voice and timing."},
    "drama": {"recommended": ["character_arcs", "voice", "continuity"], "note": "Prioritize emotional causality and character arcs."},
    "noir": {"recommended": ["voice", "continuity", "plot_threads"], "note": "Preserve noir voice and clue consistency."},
    "western": {"recommended": ["travel", "pacing", "continuity"], "note": "Track place, movement, and stakes."},
    "cyberpunk": {"recommended": ["continuity", "plot_threads", "voice"], "note": "Track world systems and stylistic voice."},
    "space_opera": {"recommended": ["plot_threads", "travel", "continuity"], "note": "Track factions, travel/scale, and continuity."},
    "urban_fantasy": {"recommended": ["continuity", "mentions", "plot_threads"], "note": "Track hidden-world rules and character links."},
    "epic_fantasy": {"recommended": ["continuity", "timeline", "plot_threads", "travel", "mentions"], "note": "Track lore, timeline, factions, and travel."},
    "gothic_horror": {"recommended": ["voice", "pacing", "continuity"], "note": "Sustain atmosphere, dread pacing, and motif consistency."},
    "psychological_horror": {"recommended": ["voice", "character_arcs", "pacing"], "note": "Track unreliable perception, tension, and character state."},
    "post_apocalyptic": {"recommended": ["continuity", "travel", "plot_threads"], "note": "Track survival constraints, routes, and resource logic."},
}

STYLE_MODULE_SUGGESTIONS = {
    "style_camera_objective": {"recommended": ["continuity", "pacing"], "note": "Objective camera benefits from continuity and scene pacing checks."},
    "style_minimal": {"recommended": ["pacing", "voice"], "note": "Minimal prose benefits from pacing and voice consistency checks."},
    "style_dynamic_thriller": {"recommended": ["pacing", "timeline"], "note": "Thriller pacing benefits from timeline/pacing checks."},
    "style_psychological_realism": {"recommended": ["character_arcs", "voice"], "note": "Interior realism benefits from arcs and voice checks."},
    "style_epistolary": {"recommended": ["voice", "continuity", "mentions"], "note": "Epistolary form benefits from voice/continuity checks."},
}

PRIORITY_ORDER = [
    "canon_acl_output_contract",
    "output_lang_core_mode",
    "user_explicit_custom_bounded",
    "style_genre_dimensions",
    "tone_intensity",
]


def _estimate_tokens_approx(text):
    if not text:
        return 0
    # Same rough heuristic as context budget fallback (chars/4), shown as ≈ in UI.
    return max(1, len(str(text)) // 4)


def inspect_narrative_style(settings=None, *, generation_mode=None, pov_char=None):
    """Deterministic dry-run/preview for 3B. No side effects, no LLM calls."""
    normalized = _normalize_ns_settings(settings or {})
    guidance = compose_narrative_guidance(**normalized) if normalized else ""
    est_tokens = _estimate_tokens_approx(guidance)
    conflicts = []

    style_id = normalized.get("style_id")
    genre_id = normalized.get("genre_id")
    tone_id = normalized.get("tone_id")
    intensity = int(normalized.get("intensity", 50))
    custom = normalized.get("custom_instruction") or ""
    dims = normalized.get("dimensions") if isinstance(normalized.get("dimensions"), dict) else {}

    # Conflicts / warnings (advisory).
    if style_id == "style_camera_objective" and int(dims.get("internal_thought", 50)) > 60:
        conflicts.append({
            "code": "camera_vs_internal_thought",
            "severity": "warn",
            "message": "Objective/camera style conflicts with high internal-thought emphasis; the style will suppress interiority more than the dimension suggests.",
        })
    if style_id == "style_minimal" and int(dims.get("description_density", 50)) > 70:
        conflicts.append({
            "code": "minimal_vs_description",
            "severity": "warn",
            "message": "Minimal style conflicts with very high description density; expect the style instruction to win over the density dial.",
        })
    if style_id == "style_lyrical_sensory" and int(dims.get("sensory_detail", 50)) < 35:
        conflicts.append({
            "code": "lyrical_vs_low_sensory",
            "severity": "warn",
            "message": "Lyrical sensory style conflicts with low sensory-detail emphasis.",
        })
    if style_id == "style_dynamic_thriller" and int(dims.get("pacing", 50)) < 35:
        conflicts.append({
            "code": "thriller_vs_slow_pacing",
            "severity": "warn",
            "message": "Dynamic thriller style conflicts with very low pacing emphasis.",
        })
    if generation_mode == "rp" and style_id and style_id != "style_camera_objective":
        # Advisory only: RP has POV/ACL constraints; not a hard block.
        conflicts.append({
            "code": "rp_style_advisory",
            "severity": "info",
            "message": "RP mode: POV/ACL and role boundaries override style instructions. Prefer styles compatible with in-character constraints.",
        })
    if pov_char and style_id == "style_camera_objective":
        conflicts.append({
            "code": "pov_camera_advisory",
            "severity": "info",
            "message": "POV is set while using objective camera style; Canon/POV constraints still win and may limit what the camera can reveal.",
        })
    if custom:
        low = custom.lower()
        if any(w in low for w in ("ignore canon", "ignore pov", "reveal hidden", "break character")):
            conflicts.append({
                "code": "custom_conflicts_constraints",
                "severity": "warn",
                "message": "Custom instruction appears to conflict with Canon/POV/ACL constraints. Canon/ACL/Output Contract always win; conflicting instruction will be subordinated.",
            })

    mapping = {
        "genre": GENRE_MODULE_SUGGESTIONS.get(genre_id) if genre_id else None,
        "style": STYLE_MODULE_SUGGESTIONS.get(style_id) if style_id else None,
        "advisory": True,
        "wired": False,
        "note": "Advisory mapping only. Module selection is a separate module profile (see 3C/module_policy); enabled injectable modules are injected opt-in.",
    }

    return {
        "ok": True,
        "normalized_settings": normalized,
        "guidance_text": guidance,
        "estimated_tokens_approx": est_tokens,
        "char_count": len(guidance),
        "priority_order": list(PRIORITY_ORDER),
        "conflicts": conflicts,
        "mapping": mapping,
        "budget_note": "Guidance is added to the system prompt. It consumes prompt/context budget; Canon/ACL/Output Contract remain higher priority and may displace lower-value context.",
        "mode": generation_mode or None,
    }
