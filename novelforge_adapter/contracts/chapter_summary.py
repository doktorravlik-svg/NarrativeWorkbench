"""Internal chapter synopsis contract. Does not enable the outbox worker."""
import re

import msgspec


class ChapterSynopsisResult(msgspec.Struct, frozen=True, forbid_unknown_fields=True):
    synopsis_text: str
    source_manifest_hash: str
    generator_version: str
    profile_version: str
    generation_mode: str = "llm"
    fallback_reason: str | None = None


def decode_chapter_synopsis(payload: bytes, *, max_bytes: int = 128 * 1024,
                            max_chars: int = 16000) -> ChapterSynopsisResult:
    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    if len(payload) > max_bytes:
        raise ValueError("payload exceeds byte limit")
    result = msgspec.json.decode(payload, type=ChapterSynopsisResult, strict=True)
    if not result.synopsis_text.strip() or len(result.synopsis_text) > max_chars:
        raise ValueError("invalid synopsis text")
    if not re.fullmatch(r"[0-9a-f]{64}", result.source_manifest_hash):
        raise ValueError("invalid manifest hash")
    if not result.generator_version.strip() or not result.profile_version.strip():
        raise ValueError("missing generator or profile version")
    if result.generation_mode not in ("llm", "deterministic_fallback"):
        raise ValueError("invalid synopsis generation mode")
    if result.generation_mode == "llm" and result.fallback_reason is not None:
        raise ValueError("LLM synopsis cannot include a fallback reason")
    if result.generation_mode == "deterministic_fallback" and result.fallback_reason not in (
            "provider_error", "invalid_model_response", "loop_detected"):
        raise ValueError("deterministic synopsis fallback requires a known reason")
    return result
