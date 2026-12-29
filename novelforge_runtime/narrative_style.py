"""Author-controlled literary style and genre guidance for prose presentation.

This module is deliberately separate from provider sampling and access policy.
It emits bounded prose guidance only; Canon, POV authorization and output
contracts remain authoritative and must never be overridden by style settings.
"""
from __future__ import annotations

import re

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
