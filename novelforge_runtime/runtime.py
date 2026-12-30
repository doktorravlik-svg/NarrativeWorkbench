"""Provider-neutral generation orchestration over the modular Adapter."""
import json
import re
import threading
from functools import wraps
import uuid
import time
from contextlib import nullcontext
from .koboldcpp_client import GenerationCancelled, ProviderTimeout, ProviderUnavailable

from .core_prompt import build_core_prompt
from .narrative_style import compose_narrative_guidance
from .module_context import build_generation_module_context
from .retrieval_orchestrator import build_generation_retrieval_context
from .providers import (ProviderConfigError, create_provider, create_direct_provider,
    GenerationInProgress, load_provider_config, provider_server_fingerprint)


# Patterns that indicate a reasoning model (DeepSeek-R1, Qwen-QwQ, o1, o3, etc.)
REASONING_MODEL_PATTERNS = [
    r"\br1\b",           # DeepSeek-R1, R1 variants
    r"\bqwq\b",          # Qwen-QwQ
    r"\bo1\b",           # OpenAI o1
    r"\bo3\b",           # OpenAI o3
    r"reasoner",         # Generic "reasoner" in name
    r"reasoning",        # Generic "reasoning" in name
]


def is_reasoning_model(model_name):
    """Heuristic check if a model name suggests it's a reasoning model."""
    if not isinstance(model_name, str):
        return False
    name_lower = model_name.lower()
    return any(re.search(pattern, name_lower) for pattern in REASONING_MODEL_PATTERNS)


DEFAULT_PROFILE = {
    "temperature": 0.75, "top_p": 0.90, "top_k": 64, "min_p": 0.06,
    "max_tokens": 8192, "rep_pen": 1.1, "rep_pen_range": 2048,
    "dry_multiplier": 0.8, "dry_base": 1.75, "dry_allowed_length": 2,
    "dry_penalty_last_n": 4096, "reasoning_effort": "low",
}

# Keys accepted in a per-call profile_override / preset sampling override.
PROFILE_OVERRIDE_KEYS = frozenset({
    "temperature", "top_p", "top_k", "min_p", "top_nsigma", "adaptive_target",
    "max_tokens", "rep_pen", "rep_pen_range", "dry_multiplier", "dry_base",
    "dry_allowed_length", "dry_penalty_last_n", "xtc_threshold", "xtc_probability",
    "dynatemp_range", "dynatemp_exponent", "reasoning_effort", "reasoning_control",
    "reasoning_trigger", "thinking_budget", "cache_prompt",
    "presence_penalty", "frequency_penalty", "stop", "seed",
})


def _validate_output_lang(value):
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("output_lang must be text")
    value = value.strip()
    if not value:
        raise ValueError("output_lang must not be empty when supplied")
    if len(value) > 100:
        raise ValueError("output_lang must be at most 100 characters")
    return value


def resolve_output_lang(adapter, branch_uid, explicit=None):
    """Explicit Generate override wins; otherwise project metadata output_lang."""
    explicit = _validate_output_lang(explicit)
    if explicit:
        return explicit
    getter = getattr(adapter, "get_writing_hierarchy", None)
    if getter is None:
        return None
    try:
        hierarchy = getter(branch_uid) or {}
    except Exception:
        return None
    project = hierarchy.get("project") or {}
    if not isinstance(project, dict):
        return None
    metadata = project.get("metadata") or {}
    if isinstance(metadata, str):
        try:
            metadata = json.loads(metadata or "{}")
        except ValueError:
            return None
    if not isinstance(metadata, dict):
        return None
    try:
        return _validate_output_lang(metadata.get("output_lang"))
    except ValueError:
        return None


def scene_steering_suffix(note):
    """Ephemeral author instruction, kept outside the system prefix."""
    if note is None:
        return ""
    if not isinstance(note, str):
        raise ValueError("steering_note must be text")
    note = note.strip()
    if not note:
        return ""
    if len(note) > 500 or any(ord(c) < 32 and c not in "\n\t" for c in note):
        raise ValueError("steering_note exceeds 500 characters or contains control codes")
    return "\n\n[Scene Steering — current turn only]\n" + note


def output_language_directive(output_lang):
    return ("Write the prose strictly in %s, while keeping all structural tags, "
            "JSON keys and [TRACKER_UPDATE] fields strictly in English." % output_lang)


AUTHOR_VOICE_SAMPLE_LIMIT = 4000


def _validate_author_voice_sample(value):
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("author_voice_sample must be text")
    value = value.strip()
    if not value:
        return None
    if len(value) > AUTHOR_VOICE_SAMPLE_LIMIT:
        raise ValueError("author_voice_sample exceeds %d characters" % AUTHOR_VOICE_SAMPLE_LIMIT)
    return value


def resolve_author_voice_sample(adapter, branch_uid):
    """Read the static author voice sample from project metadata.

    Fail-soft on missing/unreadable metadata (returns None); raises ValueError
    when the stored sample exceeds the length limit so it is never silently
    truncated.
    """
    getter = getattr(adapter, "get_writing_hierarchy", None)
    if getter is None:
        return None
    try:
        hierarchy = getter(branch_uid) or {}
    except Exception:
        return None
    project = hierarchy.get("project") or {}
    if not isinstance(project, dict):
        return None
    metadata = project.get("metadata") or {}
    if isinstance(metadata, str):
        try:
            metadata = json.loads(metadata or "{}")
        except ValueError:
            return None
    if not isinstance(metadata, dict):
        return None
    return _validate_author_voice_sample(metadata.get("author_voice_sample"))



def apply_author_note(messages, author_note):
    """Apply a resolved standing note with identical preview/live role semantics."""
    if not isinstance(messages, list) or not messages or not isinstance(author_note, dict):
        return messages
    text = author_note.get("text")
    if not isinstance(text, str) or not text.strip():
        return messages
    role = author_note.get("role") or "system"
    if role == "system":
        if isinstance(messages[0], dict) and messages[0].get("role") == "system":
            messages[0]["content"] = (messages[0].get("content", "")
                                      + "\n\n[Author's Note]\n" + text.strip())
    elif role == "user":
        messages.append({"role": "user", "content": text.strip()})
    return messages


def resolve_author_note_for_generation(adapter, branch_uid, target_type, target_uid, mode):
    """Resolve an active scene/chapter note under the generation-mode contract."""
    if mode == "RP" or target_type not in ("scene", "chapter") or not target_uid:
        return None
    resolver = getattr(adapter, "resolve_author_note", None)
    if resolver is None:
        return None
    try:
        note = resolver(branch_uid, target_type, target_uid)
    except Exception:
        return None
    if not isinstance(note, dict):
        return None
    text = note.get("text")
    role = note.get("role") or "system"
    if not isinstance(text, str) or not text.strip() or role not in ("system", "user"):
        return None
    return {"text": text.strip(), "role": role, "depth": note.get("depth", 4)}


def resolve_bound_preset(adapter, branch_uid, explicit=None, role_id=None):
    """§6.2 three-level preset binding, resolved against project metadata.

    Priority: explicit uid -> preset_by_role[role] -> preset_uid -> None.
    Fail-soft by contract: unknown adapter/broken metadata reads as unbound,
    exactly like resolve_output_lang. Returns (uid, metadata) where metadata
    is the parsed project metadata dict ({} when unavailable).
    """
    getter = getattr(adapter, "get_writing_hierarchy", None)
    metadata: dict = {}
    if getter is not None:
        try:
            hierarchy = getter(branch_uid) or {}
        except Exception:
            hierarchy = {}
        project = hierarchy.get("project") or {}
        if isinstance(project, dict):
            raw = project.get("metadata")
            if isinstance(raw, str):
                try:
                    raw = json.loads(raw or "{}")
                except ValueError:
                    raw = {}
            if isinstance(raw, dict):
                metadata = raw
    bound = None
    if role_id:
        by_role = metadata.get("preset_by_role")
        if isinstance(by_role, dict):
            candidate = by_role.get(role_id)
            if isinstance(candidate, str) and candidate.strip():
                bound = candidate.strip()
    if bound is None:
        candidate = metadata.get("preset_uid")
        if isinstance(candidate, str) and candidate.strip():
            bound = candidate.strip()
    if isinstance(explicit, str) and explicit.strip():
        return explicit.strip(), metadata
    return bound, metadata


def _validate_system_prompt_lang(value):
    if value is None or value == "":
        return "en"
    if not isinstance(value, str) or value not in ("en", "zh"):
        raise ValueError("system_prompt_lang must be one of: en, zh")
    return value


def _validate_auto_repair_retries(value):
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 2:
        raise ValueError("auto_repair_retries must be an integer between 0 and 2")
    return value


REPAIR_TEMPERATURE_RANGE = (0.1, 0.2)
MAX_REPAIR_ISSUES = 20
MAX_REPAIR_RAW_CHARS = 20000


def _repair_temperature(profile):
    temperature = profile.get("temperature")
    if not isinstance(temperature, (int, float)) or isinstance(temperature, bool):
        return 0.15
    lo, hi = REPAIR_TEMPERATURE_RANGE
    return min(hi, max(lo, float(temperature)))


def _format_repair_issues(errors):
    lines = []
    for issue in (errors or [])[:MAX_REPAIR_ISSUES]:
        if not isinstance(issue, dict):
            continue
        code = str(issue.get("code") or "invalid")
        block = str(issue.get("block") or "message")
        message = str(issue.get("message") or "")
        lines.append("block=%s code=%s: %s" % (block, code, message.strip()))
    return "\n".join(lines)


def _generation_guard(method):
    """Hold the provider/model lease for the complete generation lifecycle."""
    @wraps(method)
    def guarded(self, *args, **kwargs):
        with self._provider_lock:
            if self._generation_active:
                raise GenerationInProgress("a generation is already active")
            self._generation_active = True
        try:
            return method(self, *args, **kwargs)
        finally:
            with self._provider_lock:
                self._generation_active = False
    return guarded


class NovelForgeRuntime:
    def __init__(self, adapter, client, core_source, model, profile=None, context_budget=6000,
                 system_prompt_lang="en", role_provider_factory=None, auto_repair_retries=1,
                 is_reasoning=False):
        self.adapter = adapter
        self.client = client
        self.core_source = core_source
        self.model = model
        self.profile = dict(DEFAULT_PROFILE if profile is None else profile)
        self.context_budget = int(context_budget)
        # Phase 6 infrastructure only: records the provider's prompt-language
        # choice. Core 2.2.4 and role instructions ship in English; a zh
        # content profile is a separate task and must not change the browser
        # UI language or the prose language. build_core_prompt keeps its
        # (core_source, mode) signature — the language is carried, not rendered.
        self.system_prompt_lang = _validate_system_prompt_lang(system_prompt_lang)
        # Optional callable role_id -> (client, model, provider_name,
        # system_prompt_lang) for Agent Role routing; None keeps the single
        # active provider for every role (previous behaviour).
        self.role_provider_factory = role_provider_factory
        # Phase 6 Auto-Repair Retry: bounded (0-2) repair attempts after a
        # validation-rejected structured response, at temperature 0.1-0.2,
        # preserving the caller's cancel_event/request_uid. Default 1.
        self.auto_repair_retries = _validate_auto_repair_retries(auto_repair_retries)
        # True when the active provider/model is a reasoning model (e.g. a
        # deepseek-r1 / o1 style endpoint). Such endpoints reject sampling
        # knobs (temperature, top_p, presence_penalty, llama.cpp/KoboldCpp
        # repetition/DRY fields) with HTTP 400, so effective_profile drops
        # them and relies on reasoning_effort + max_tokens instead.
        self.is_reasoning = bool(is_reasoning)
        # §6.4 Stage B: process-local hot-swap lock. Serializes provider/model
        # changes so they cannot race with an in-flight generation.
        self._provider_lock = threading.Lock()
        # True while runtime.generate() is inside the provider chat call.
        # Checked by hot_swap_provider() to refuse swaps mid-generation (409).
        self._generation_active = False
        # Where the active model came from: "configured" (from providers.json),
        # "fetched" (from /models endpoint) or "manual" (user-typed id).
        self._model_source = None
        # Behavioral probe results are process-local and valid only for the exact
        # provider/model/endpoint identity. Hot swaps always invalidate them.
        self._model_capability_report = None

    def enable_runtime_observer(self, db_path, diagnostics_sink=None):
        """Opt in explicitly; never create or migrate the Adapter database."""
        from .observer_facade import RuntimeObserverFacade
        if getattr(self, "observer", None) is not None:
            raise RuntimeError("runtime observer already enabled")
        self.observer = RuntimeObserverFacade(db_path, diagnostics_sink=diagnostics_sink)
        return self.observer

    def close_runtime_observer(self):
        observer = getattr(self, "observer", None)
        return observer.close() if observer is not None else False

    def __enter__(self):
        """Allow explicit runtime ownership without enabling optional subsystems."""
        return self

    def __exit__(self, exc_type, exc, traceback):
        try:
            self.close_runtime_observer()
        except Exception:
            # Optional diagnostics must never mask the caller's exception.
            if exc_type is None:
                raise
        return False

    def run_claimed_chapter_synopsis(self, task, generate, **kwargs):
        """Run an existing claimed task; observer never changes lease or pin semantics."""
        from novelforge_adapter.chapter_synopsis_worker import run_chapter_synopsis
        return run_chapter_synopsis(self.adapter, task, generate,
                                    observer=getattr(self, "observer", None), **kwargs)

    def persist_observer_fallback_rollup(self, branch_uid, chapter_uid, expected_version,
                                         summary_kind="detailed"):
        """Explicit opt-in fallback; no provider call or outbox mutation."""
        observer = getattr(self, "observer", None)
        if observer is None or not observer.should_use_deterministic_rollup_fallback():
            raise RuntimeError("deterministic observer fallback is not active")
        if type(expected_version) is not int or expected_version < 0:
            raise ValueError("expected_version must be a nonnegative integer")
        return self.adapter.persist_chapter_scene_summary_rollup(
            branch_uid, chapter_uid, expected_version, summary_kind)

    def _notify_observer_switch(self):
        observer = getattr(self, "observer", None)
        if observer is not None:
            try:
                observer.on_model_or_provider_switched()
            except Exception:
                # A successful provider swap must not be reported as failed telemetry.
                pass

    def register_model_capability_report(self, report):
        """Attach a verified report only when it matches the live transport/model."""
        if not isinstance(report, dict):
            return False
        client = self.client
        provider_id = report.get("provider_id")
        model = report.get("model")
        provider_type = report.get("provider_type")
        fingerprint = report.get("server_fingerprint")
        if (not isinstance(provider_id, str) or provider_id != getattr(client, "provider_name", "")
                or model != self.model or not isinstance(fingerprint, str)
                or fingerprint != provider_server_fingerprint(
                    getattr(client, "base_url", ""),
                    getattr(client, "chat_path", "/chat/completions"), provider_type)):
            return False
        version = report.get("provider_version")
        version_info = getattr(client, "version_info", None)
        if callable(version_info):
            try:
                live = version_info()
            except Exception:
                live = {}
            live_version = live.get("version") if isinstance(live, dict) and live.get("available") else None
            if live_version != version:
                return False
        results = report.get("results")
        if not isinstance(results, dict):
            return False
        self._model_capability_report = dict(report)
        statuses = {}
        for feature, result in results.items():
            if isinstance(feature, str) and isinstance(result, dict):
                status = result.get("status")
                if status in ("supported", "unsupported", "unknown"):
                    statuses[feature] = status
        client.model_capabilities = statuses
        return True

    def current_model_capability_report(self):
        """Return the in-memory report only while provider/model identity still matches."""
        report = self._model_capability_report
        if not isinstance(report, dict):
            return None
        client = self.client
        stale = (report.get("model") != self.model or
                 report.get("provider_id") != getattr(client, "provider_name", "") or
                 report.get("server_fingerprint") != provider_server_fingerprint(
                     getattr(client, "base_url", ""),
                     getattr(client, "chat_path", "/chat/completions"),
                     report.get("provider_type")))
        version = report.get("provider_version")
        version_info = getattr(client, "version_info", None)
        if not stale and callable(version_info):
            try:
                live = version_info()
            except Exception:
                live = {}
            live_version = live.get("version") if isinstance(live, dict) and live.get("available") else None
            stale = live_version != version
        if stale:
            self._model_capability_report = None
            if hasattr(client, "model_capabilities"):
                client.model_capabilities = {}
            return None
        return dict(report)

    @staticmethod
    def _context_text(pack):
        blocks = pack.get("blocks", [])
        if not blocks:
            return ""
        compact = [{"layer": block.get("_layer"), "type": block.get("rec_type"),
                    "field": block.get("field_path"), "value": block.get("now_value")}
                   for block in blocks]
        return "NovelForge context records (use as continuity facts; do not quote this wrapper):\n" + json.dumps(
            compact, ensure_ascii=False, separators=(",", ":"))

    def _build_context(self, branch_uid, mode, task, target_type, target_uid,
                       pov_char, participants, context_budget, selected_draft_uid=None,
                       include_notes=True, include_beats=False, scene_window=1, cancel_event=None):
        if mode == "RP":
            return self.adapter.build_context(branch_uid, pov_char=pov_char,
                participants=participants, budget=context_budget)
        if selected_draft_uid is not None and target_type not in ("freeform", "scene", "chapter"):
            raise ValueError("selected_draft_uid requires a manuscript target")
        if selected_draft_uid is not None and task != "revision":
            raise ValueError("selected_draft_uid requires task='revision'")
        if target_type in ("freeform", "scene", "chapter"):
            return self.adapter.build_writing_context(
                branch_uid, pov_char=pov_char, participants=participants,
                object_type=target_type, object_uid=target_uid, budget=context_budget,
                mode={"Novel": "novel", "Co-writer": "co_writer", "Universal": "universal"}[mode],
                task=task, selected_draft_uid=selected_draft_uid,
                include_notes=include_notes, include_beats=include_beats,
                scene_window=scene_window)
        return self.adapter.build_context(branch_uid, pov_char=pov_char,
            participants=participants, budget=context_budget)

    def cancel_generation(self, request_uid):
        """Cancel an active KoboldCPP request by its caller-supplied request UID."""
        cancel = getattr(self.client, "cancel", None)
        return bool(cancel and cancel(request_uid))

    def hot_swap_provider(self, provider_id, model=None, model_source="manual"):
        """§6.4 Stage B: process-local hot-swap of the active provider/model.

        Changes ``self.client`` and ``self.model`` in memory — no config file
        is touched and no restart is required. Serialized by ``_provider_lock``
        and refused with ``GenerationInProgress`` while a generation is active.

        Returns ``(provider, model, model_source)`` on success.
        Raises ``ProviderConfigError`` for unknown providers or missing model.
        Raises ``GenerationInProgress`` if a generation is currently active.
        """
        if not isinstance(provider_id, str) or not provider_id.strip():
            raise ProviderConfigError("provider_id is required")
        provider_id = provider_id.strip()
        model_source = str(model_source or "manual")
        if model_source not in ("configured", "fetched", "manual"):
            model_source = "manual"
        with self._provider_lock:
            if self._generation_active:
                raise GenerationInProgress(
                    "cannot hot-swap provider/model during active generation")
            # Resolve the full provider config (secrets from env) for the target.
            try:
                cfg = load_provider_config(path=getattr(self, "providers_path", None), selected=provider_id)
            except ProviderConfigError:
                raise
            except Exception as exc:
                raise ProviderConfigError(
                    "cannot load provider config for %s: %s" % (provider_id, exc))
            # Determine the effective model: explicit model arg wins, otherwise
            # fall back to the configured model from the provider file.
            effective_model = None
            if model is not None and isinstance(model, str) and model.strip():
                effective_model = model.strip()
            elif cfg.get("model"):
                effective_model = str(cfg["model"]).strip()
                if model_source == "manual":
                    model_source = "configured"
            if not effective_model:
                raise ProviderConfigError(
                    "provider %s has no model and none was supplied" % provider_id)
            # Create the new client and swap atomically.
            new_client = create_provider(cfg)
            old_client = self.client
            old_model = self.model
            try:
                self.client = new_client
                self.model = effective_model
                self._model_capability_report = None
                self.is_reasoning = bool(cfg.get("reasoning", False))
                self._model_source = model_source
            except Exception:
                self.client = old_client
                self.model = old_model
                raise
            self._notify_observer_switch()
            return provider_id, effective_model, model_source

    def hot_swap_direct(self, base_url, model, api_key_env=None, reasoning=None):
        """Direct-connection hot-swap: connect to an arbitrary OpenAI-compatible
        endpoint without a provider entry in data/providers.json.

        Creates an ``OpenAICompatibleClient`` on the fly from base_url +
        model (api_key resolved from the named env var, never stored) and
        swaps ``self.client`` / ``self.model`` in memory. Serialized by
        ``_provider_lock`` and refused with ``GenerationInProgress`` while
        a generation is active.

        If ``reasoning`` is not provided, it is auto-detected from the model
        name (patterns: r1, qwq, o1, o3, reasoner, reasoning).

        Returns ``(provider, model, model_source)`` with provider == "direct"
        and model_source == "direct". Raises ``ProviderConfigError`` on
        invalid input, ``GenerationInProgress`` mid-generation.
        """
        if not isinstance(base_url, str) or not base_url.strip():
            raise ProviderConfigError("base_url is required")
        base_url = base_url.strip()
        if not isinstance(model, str) or not model.strip():
            raise ProviderConfigError("model is required")
        model = model.strip()
        model_source = "direct"
        with self._provider_lock:
            if self._generation_active:
                raise GenerationInProgress(
                    "cannot hot-swap provider/model during active generation")
            try:
                new_client, effective_model = create_direct_provider(
                    base_url, model, api_key_env)
            except ProviderConfigError:
                raise
            except Exception as exc:
                raise ProviderConfigError(
                    "cannot create direct provider for %s: %s" % (base_url, exc))
            old_client = self.client
            old_model = self.model
            try:
                self.client = new_client
                self.model = effective_model
                self._model_capability_report = None
                # Auto-detect reasoning if not explicitly provided
                if reasoning is None:
                    reasoning = is_reasoning_model(model)
                self.is_reasoning = bool(reasoning)
                self._model_source = model_source
            except Exception:
                self.client = old_client
                self.model = old_model
                raise
            self._notify_observer_switch()
            return "direct", effective_model, model_source

    def _record_token_usage(self, client, profile_name, model, request_uid):
        """Append one token-usage row (Phase 6 slice 9); never raises.

        Reads the provider-reported ``last_usage`` the client captured from
        the raw response (OpenAI-compatible clients only); providers that
        report nothing get honest nulls. The journal lives next to the
        database (``data/token_usage.jsonl``). Fail-soft by contract:
        telemetry must never interrupt generation.
        """
        try:
            from .token_usage import normalize_usage, record_usage, usage_path
            db_path = None
            conn = getattr(getattr(self.adapter, "db", None), "conn", None)
            if conn is not None:
                for row in conn.execute("PRAGMA database_list"):
                    if row[1] == "main" and row[2]:
                        db_path = row[2]
                        break
            if not db_path:
                return None
            usage = normalize_usage(getattr(client, "last_usage", None))
            return record_usage(
                usage_path(db_path),
                provider=getattr(client, "provider_name", "custom"),
                profile=profile_name or "",
                model=model or "",
                usage=usage,
                request_uid=request_uid)
        except Exception:
            return None

    @_generation_guard
    def generate(self, branch_uid, prompt, mode="Universal", task="scene_generation",
                 target_type="freeform", target_uid=None, title="Untitled NovelForge Draft",
                 pov_char=None, participants=None, context_budget=None, stream=False,
                 on_update=None, request_uid=None, capture_fidelity=None,
                 selected_draft_uid=None, parent_draft_uid=None,
                 include_notes=True, include_beats=False, scene_window=1, cancel_event=None, agent_role=None, profile_override=None, output_lang=None, auto_repair_retries=None, regex_post_rules=None, core_source=None, preset_uid=None, preset_profile=None,
                 continue_from_draft_uid=None, continue_prefix=None, steering_note=None, narrative_settings=None):
        if mode not in ("Novel", "Co-writer", "Universal", "RP"):
            raise ValueError("mode must be Novel, Co-writer, Universal or RP")
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("generation prompt must not be empty")
        if participants is not None and not isinstance(participants, (list, tuple)):
            raise ValueError("participants must be a list of strings")
        steering_suffix = scene_steering_suffix(steering_note)
        output_lang = resolve_output_lang(self.adapter, branch_uid, output_lang)
        if pov_char is not None and not isinstance(pov_char, str):
            raise ValueError("pov_char must be text")
        pov_char = (pov_char.strip() or None) if isinstance(pov_char, str) else None
        if mode != "RP" and target_type == "freeform":
            # Freeform has no structural POV; never reuse a stale scene POV.
            pov_char = None
        if mode == "RP":
            target_type = "rp"
            if selected_draft_uid is not None or parent_draft_uid is not None:
                raise ValueError("RP cannot use manuscript draft revision parameters")
        elif target_type not in ("freeform", "scene", "chapter"):
            raise ValueError("target_type must be freeform, scene or chapter")
        if mode != "RP" and target_type in ("scene", "chapter") and not target_uid:
            raise ValueError("scene/chapter generation requires target_uid")
        if selected_draft_uid is not None and parent_draft_uid is not None and selected_draft_uid != parent_draft_uid:
            raise ValueError("selected_draft_uid and parent_draft_uid must match for a revision")
        if auto_repair_retries is None:
            auto_repair_retries = getattr(self, "auto_repair_retries", 1)
        auto_repair_retries = _validate_auto_repair_retries(auto_repair_retries)

        # Phase 4 backlog #6: Continue-on-truncation. If continuing from a
        # truncated draft, prepend the tail of the previous generation to the
        # prompt so the provider continues mid-stream. The original draft is
        # never edited — this call creates a new child Candidate.
        if continue_prefix:
            prompt = continue_prefix.rstrip() + "\n" + prompt.lstrip()
        if continue_from_draft_uid is not None:
            parent_draft_uid = continue_from_draft_uid

        request_uid = request_uid or ("nfreq-" + uuid.uuid4().hex)
        started_at = time.monotonic()
        diagnostics = getattr(self.client, "diagnostics", None)

        def diagnostic(event, **fields):
            if diagnostics is None:
                return
            fields.setdefault("request_uid", request_uid)
            fields.setdefault("model", self.model)
            fields.setdefault("provider", getattr(self.client, "provider_name", "custom"))
            fields.setdefault("profile", getattr(self, "profile_name", ""))
            fields.setdefault("elapsed_ms", int((time.monotonic() - started_at) * 1000))
            fields.setdefault("target_type", target_type)
            fields.setdefault("task", task)
            diagnostics.record(event, **fields)

        diagnostic("runtime_generation_started", stream=stream)

        if mode != "RP" and target_type == "freeform" and selected_draft_uid and not target_uid:
            raise ValueError("Freeform revision requires an existing manuscript target UID")
        if mode != "RP" and target_type == "freeform" and not target_uid:
            target_uid = self.adapter.create_freeform_document(branch_uid, title=title)["document_uid"]

        try:
            with getattr(getattr(self.adapter, "db", None), "lock", nullcontext()):
                expected_version = self.adapter.get_state_version(branch_uid)
                budget = int(context_budget or self.context_budget)
                context = self._build_context(branch_uid, mode, task, target_type, target_uid,
                    pov_char, participants or [], budget, selected_draft_uid,
                    include_notes, include_beats, scene_window, cancel_event)
            if context.get("fail_closed"):
                raise RuntimeError("Adapter failed closed while building context: %s" %
                                   context.get("reason", "unknown reason"))
        except Exception as exc:
            diagnostic("runtime_generation_failed", stage="context_build", error_type=type(exc).__name__)
            raise
        diagnostic("runtime_context_built", context_tokens=context.get("est_tokens", 0),
                   context_blocks=len(context.get("blocks", [])),
                   context_dropped=len(context.get("dropped", [])), stream=stream)
        # §6.2: a per-call preset core (core_source) replaces the runtime
        # default; None keeps the pre-preset behaviour byte-for-byte.
        system_parts = [build_core_prompt(core_source if core_source is not None else self.core_source, mode=mode)]
        # Narrative style/genre controls affect prose presentation only. The
        # composer explicitly subordinates them to Canon, POV, ACL and output
        # contract rules; provider sampling remains a separate profile.
        if narrative_settings is not None:
            if not isinstance(narrative_settings, dict):
                raise ValueError("narrative_settings must be an object")
            narrative_guidance = compose_narrative_guidance(**narrative_settings)
            if narrative_guidance:
                system_parts.append(narrative_guidance)
        # Author Voice Sample (Phase 4 backlog): static style anchor stored in
        # project metadata, placed right after the Core prompt (before dynamic
        # context blocks) so it does not invalidate the KV cache across scenes.
        author_voice_sample = None
        try:
            author_voice_sample = resolve_author_voice_sample(self.adapter, branch_uid)
        except ValueError as exc:
            diagnostic("runtime_author_voice_sample_too_long",
                       limit=AUTHOR_VOICE_SAMPLE_LIMIT, error=str(exc))
        if author_voice_sample:
            system_parts.insert(1, "[Author Voice Sample]\n" + author_voice_sample)
        context_text = self._context_text(context)
        if context_text:
            system_parts.append(context_text)
        retrieval_context_text = None
        retrieval_context_meta = None
        try:
            retrieval_context_text, retrieval_context_meta = build_generation_retrieval_context(
                self.adapter,
                branch_uid=branch_uid,
                query=prompt,
                generation_mode=mode,
                pov_char=pov_char,
                participants=participants or [],
            )
        except Exception as exc:
            diagnostic("runtime_retrieval_failed", error_type=type(exc).__name__, error=str(exc))
            retrieval_context_text, retrieval_context_meta = None, None
        if retrieval_context_text:
            system_parts.append(retrieval_context_text)
            diagnostic("runtime_retrieval_injected",
                       mode=(retrieval_context_meta or {}).get("effective_mode"),
                       results_count=(retrieval_context_meta or {}).get("results_count"),
                       estimated_tokens=(retrieval_context_meta or {}).get("estimated_tokens"),
                       degraded=(retrieval_context_meta or {}).get("degraded"))
        module_context_text = None
        module_context_meta = None
        try:
            module_context_text, module_context_meta = build_generation_module_context(
                self.adapter,
                branch_uid=branch_uid,
                generation_mode=mode,
                pov_char=pov_char,
                participants=participants or [],
                scene_uid=(target_uid if target_type == "scene" else None),
            )
        except Exception as exc:
            diagnostic("runtime_module_context_failed", error_type=type(exc).__name__, error=str(exc))
            module_context_text, module_context_meta = None, None
        if module_context_text:
            system_parts.append(module_context_text)
            diagnostic("runtime_module_context_injected",
                       style=(module_context_meta or {}).get("style"),
                       injected_modules=(module_context_meta or {}).get("injected_modules"),
                       enabled_injectable=(module_context_meta or {}).get("enabled_injectable"),
                       estimated_tokens=(module_context_meta or {}).get("estimated_tokens"))
        if output_lang:
            system_parts.append(output_language_directive(output_lang))
        # A single leading system message keeps strict Jinja chat templates
        # (Gemma 3/4, Mistral, etc.) that expect at most one system block happy.
        messages = [
            {"role": "system", "content": "\n\n".join(system_parts)},
            {"role": "user", "content": prompt + steering_suffix},
        ]
        # Author's Note (Phase 6 slice 5): SillyTavern-style standing author
        # instruction stored on the writing object. A system-role note is
        # merged into the FIRST system message so the conversation keeps a
        # single leading system block; templates that forbid a system message
        # after the user turn (Gemma 3/4, Mistral, etc.) would otherwise
        # fail to render. Non-system roles (if ever set) are appended as-is.
        author_note = resolve_author_note_for_generation(
            self.adapter, branch_uid, target_type, target_uid, mode)
        apply_author_note(messages, author_note)

        swipe_uid = request_uid + ":swipe:1"
        chat_options = {"stream": stream, "on_update": on_update}
        if cancel_event is not None:
            chat_options["cancel_event"] = cancel_event
        if cancel_event is not None and cancel_event.is_set():
            diagnostic("runtime_generation_cancelled", stage="before_provider", cancelled=True)
            raise GenerationCancelled("generation cancelled before provider request")
        chat_options["request_uid"] = request_uid
        effective_profile = dict(self.profile)
        # §6.2 preset sampling sits UNDER the explicit per-call override: an
        # author-chosen sampling profile always wins over the preset's own.
        if isinstance(preset_profile, dict) and preset_profile:
            _preset_allowed = set(effective_profile) | PROFILE_OVERRIDE_KEYS
            unknown_preset_fields = set(preset_profile) - _preset_allowed
            if not unknown_preset_fields:
                effective_profile.update(preset_profile)
        if profile_override is not None:
            if not isinstance(profile_override, dict):
                raise ValueError("profile_override must be an object")
            allowed_profile_fields = set(effective_profile) | PROFILE_OVERRIDE_KEYS
            unknown_profile_fields = set(profile_override) - allowed_profile_fields
            if unknown_profile_fields:
                raise ValueError("unsupported profile override fields: " + ", ".join(sorted(unknown_profile_fields)))
            effective_profile.update(profile_override)
        # 2026 inference standards: translate the selected reasoning dialect/trigger
        # (api_effort / template_kwargs / slash_think / tag_think / budget) for the
        # specific engine/model, and strip sampling ONLY for strict API reasoning
        # (o1/o3/R1) on the api_effort dialect with reasoning enabled. Local
        # dialects may carry sampling alongside their own think mechanism.
        if "reasoning_control" in effective_profile:
            rc = effective_profile.pop("reasoning_control")
            if rc == "off":
                effective_profile["reasoning_effort"] = "none"
            elif rc in ("minimal", "low", "medium", "high", "xhigh"):
                effective_profile["reasoning_effort"] = rc
        effort = effective_profile.get("reasoning_effort")
        trigger = effective_profile.pop("reasoning_trigger", "api_effort")
        budget = effective_profile.pop("thinking_budget", None)
        if effort is not None:
            if trigger == "template_kwargs":
                # LM Studio / vLLM / llama.cpp Jinja templates (Qwen 3, Gemma 4)
                effective_profile.pop("reasoning_effort", None)
                effective_profile["chat_template_kwargs"] = {"enable_thinking": effort != "none"}
            elif trigger == "slash_think":
                # Prompt triggers Qwen 3 / ChatML (/think vs /no_think)
                effective_profile.pop("reasoning_effort", None)
                tag = " /no_think" if effort == "none" else " /think"
                if messages and messages[-1]["role"] == "user":
                    messages[-1]["content"] = messages[-1]["content"].rstrip() + tag
            elif trigger == "tag_think":
                # XML prefill for DeepSeek / Gemma 4 / KoboldCPP when disabling
                effective_profile.pop("reasoning_effort", None)
                if effort == "none":
                    messages.append({"role": "assistant", "content": "<think>\n</think>\n"})
            elif trigger == "budget":
                # Token budget (Anthropic Claude / Google Gemini / llama.cpp)
                effective_profile.pop("reasoning_effort", None)
                default_budgets = {"none": 0, "minimal": 512, "low": 1024, "medium": 4096, "high": 16384, "xhigh": 32768}
                effective_profile["thinking_budget"] = int(budget) if isinstance(budget, (int, float)) else default_budgets.get(effort, 2048)
        is_strict_api_reasoning = self.is_reasoning and trigger == "api_effort" and effort != "none"
        if is_strict_api_reasoning:
            # Strict reasoning endpoints reject sampling knobs with HTTP 400;
            # drop them (but keep max_tokens/thinking_budget/chat_template_kwargs)
            # so the request is accepted.
            for _key in ("temperature", "top_p", "min_p", "top_k", "top_nsigma",
                         "adaptive_target", "rep_pen", "rep_pen_range",
                         "presence_penalty", "frequency_penalty",
                         "dry_multiplier", "dry_base", "dry_allowed_length",
                         "dry_penalty_last_n", "xtc_threshold", "xtc_probability",
                         "dynatemp_range", "dynatemp_exponent"):
                effective_profile.pop(_key, None)
        # Observe only actual provider-backed tasks; invalid input and preflight
        # failures must not degrade provider health. Retries belong to one task.
        observer_started = time.monotonic()
        provider_called = False
        observer_schema_valid = False
        observer_timed_out = False
        observer_provider_unreachable = False
        observer_validation_completed = False
        observer_empty = False
        observer_output = ""

        def observed_chat(*args, **kwargs):
            # Only deadlines raised by the provider call count as provider health.
            # A local database or diagnostics TimeoutError must not trip fallback.
            nonlocal observer_timed_out, observer_provider_unreachable
            try:
                return self.client.chat(*args, **kwargs)
            except (ProviderTimeout, TimeoutError):
                observer_timed_out = True
                raise
            except ProviderUnavailable:
                observer_provider_unreachable = True
                raise

        try:
            # Revalidate the process-local probe before every generation. Native
            # version checks are cached by the provider client; a changed server
            # version clears optional capability gates before constructing payload.
            self.current_model_capability_report()
            try:
                provider_called = True
                raw_response = observed_chat(messages, model=self.model, profile=effective_profile, **chat_options)
                self._record_token_usage(self.client, getattr(self, "profile_name", ""),
                                         self.model, request_uid)
            except Exception as exc:
                if type(exc).__name__ == "GenerationCancelled":
                    diagnostic("runtime_generation_cancelled", stage="provider", cancelled=True,
                               error_type=type(exc).__name__)
                else:
                    diagnostic("runtime_generation_failed", stage="provider", error_type=type(exc).__name__)
                raise
            if cancel_event is not None and cancel_event.is_set():
                diagnostic("runtime_generation_cancelled", stage="before_candidate_persist", cancelled=True)
                raise GenerationCancelled("generation cancelled before Candidate persistence")
            observer_output = raw_response if isinstance(raw_response, str) else ""
            if not raw_response or not raw_response.strip():
                observer_empty = True
                diagnostic("runtime_generation_failed", stage="empty_provider_response", error_type="EmptyResponse")
                raise RuntimeError("%s returned an empty response" % getattr(self.client, "provider_name", "Model provider"))
    
            provider_name = getattr(self.client, "provider_name", "custom")
            capture_fidelity = capture_fidelity or (provider_name + ("_sse" if stream else "_chat_completions"))
            # Phase 4 backlog #6: detect truncation (finish_reason == "length")
            # so the UI can offer Continue. Stored on the client by koboldcpp_client.chat().
            truncated = bool(getattr(self.client, "last_finish_reason", None) == "length")
            try:
                if mode == "RP":
                    result = self.adapter.orchestrate_strict(branch_uid, request_uid, swipe_uid,
                        expected_version, raw_response, source_revision=1, mode="RP",
                        task="rp_turn", persist_state=True)
                else:
                    result = self.adapter.create_candidate_from_raw(branch_uid, target_type, target_uid,
                        raw_response, expected_version, mode=mode, task=task,
                        source_message_uid=request_uid, source_swipe_uid=swipe_uid, source_revision=1,
                        parent_draft_uid=parent_draft_uid or selected_draft_uid,
                        reason="NovelForge Runtime generation", capture_fidelity=capture_fidelity,
                        generation_metadata={"provider":provider_name,"model":self.model,
                            "profile":effective_profile,"stream":bool(stream),
                            "api_base":getattr(self.client,"base_url",None),
                            "selected_draft_uid":selected_draft_uid, "agent_role":agent_role,
                            "pov_char":pov_char, "output_lang":output_lang,
                            "system_prompt_lang":self.system_prompt_lang,
                            "preset_uid":preset_uid, "narrative_settings":narrative_settings},
                        regex_post_rules=regex_post_rules)
            except Exception as exc:
                diagnostic("runtime_generation_failed", stage="candidate_persistence", error_type=type(exc).__name__)
                raise
            observer_validation_completed = True
            observer_schema_valid = not (isinstance(result, dict) and result.get("status") in ("rejected", "quarantined"))
            # Phase 6 Auto-Repair Retry: when structured output is rejected by the
            # Output Contract validator, retry the *invalid blocks only* (never
            # regenerate prose) with the concrete validator/parser errors, at a
            # clamped temperature 0.1-0.2, preserving cancel_event/request_uid.
            # Non-streaming manuscript modes only; rejected repair responses stay
            # rejected and are never persisted.
            repair_attempts = 0
            if (mode != "RP" and not stream and auto_repair_retries
                    and isinstance(result, dict) and result.get("status") == "rejected"
                    and result.get("errors")):
                repair_profile = dict(effective_profile)
                repair_profile["temperature"] = _repair_temperature(effective_profile)
                previous_errors = result.get("errors") or []
                # A block-only response cannot become a manuscript candidate even
                # if every tag is repaired. Never spend a provider call on it.
                preserved_prose = str(result.get("preserved_prose") or "")
                if not preserved_prose.strip():
                    diagnostic("runtime_auto_repair_skipped", reason="no_preserved_prose")
                for attempt in range(1, auto_repair_retries + 1) if preserved_prose.strip() else ():
                    if cancel_event is not None and cancel_event.is_set():
                        diagnostic("runtime_generation_cancelled", stage="auto_repair", cancelled=True)
                        raise GenerationCancelled("generation cancelled before auto-repair request")
                    issue_lines = _format_repair_issues(previous_errors)
                    if not issue_lines:
                        break
                    repair_messages = [
                        {"role": "system", "content":
                            "You repair ONLY the invalid structured blocks of a NovelForge "
                            "response. Return ONLY the corrected service blocks "
                            "([EVENT], [TRACKER_UPDATE], [INIT], [SUMMARY], [SCENE]) "
                            "with exact tag grammar and the required fields. Do not "
                            "regenerate, quote or alter any prose. Keep all structural "
                            "tags, JSON keys and [TRACKER_UPDATE] fields strictly in English."},
                        {"role": "user", "content":
                            "VALIDATION ERRORS (fix each one):\n%s\n\n"
                            "PREVIOUS RESPONSE (prose is shown only as context and "
                            "must not be returned):\n%s" % (
                                issue_lines, raw_response[:MAX_REPAIR_RAW_CHARS])},
                    ]
                    diagnostic("runtime_auto_repair_started", attempt=attempt,
                               error_count=len(previous_errors))
                    try:
                        provider_called = True
                        repaired_raw = observed_chat(
                            repair_messages, model=self.model, profile=repair_profile,
                            stream=False, on_update=None, request_uid=request_uid,
                            **({"cancel_event": cancel_event} if cancel_event is not None else {}))
                        self._record_token_usage(self.client, getattr(self, "profile_name", ""),
                                                 self.model, request_uid)
                    except Exception as exc:
                        if type(exc).__name__ == "GenerationCancelled":
                            diagnostic("runtime_generation_cancelled", stage="auto_repair_provider",
                                       cancelled=True, error_type=type(exc).__name__)
                        else:
                            diagnostic("runtime_generation_failed", stage="auto_repair_provider",
                                       error_type=type(exc).__name__)
                        raise
                    if cancel_event is not None and cancel_event.is_set():
                        diagnostic("runtime_generation_cancelled", stage="auto_repair_before_persist",
                                   cancelled=True)
                        raise GenerationCancelled("generation cancelled before auto-repair persistence")
                    if not repaired_raw or not repaired_raw.strip():
                        diagnostic("runtime_auto_repair_rejected", attempt=attempt,
                                   error_count=len(previous_errors))
                        repair_attempts = attempt
                        break
                    # The repair model returns service blocks only. Recombine them
                    # with the original validated prose; never replace manuscript
                    # prose with a repair-model paraphrase.
                    merged_raw = preserved_prose.rstrip() + "\n\n" + repaired_raw.strip()
                    try:
                        repaired_result = self.adapter.create_candidate_from_raw(
                            branch_uid, target_type, target_uid, merged_raw, expected_version,
                            mode=mode, task=task, source_message_uid=request_uid,
                            source_swipe_uid=swipe_uid, source_revision=1,
                            parent_draft_uid=parent_draft_uid or selected_draft_uid,
                            reason="NovelForge Runtime generation (auto-repair)", capture_fidelity=capture_fidelity,
                            generation_metadata={"provider": provider_name, "model": self.model,
                                "profile": repair_profile, "stream": False,
                                "api_base": getattr(self.client, "base_url", None),
                                "selected_draft_uid": selected_draft_uid, "agent_role": agent_role,
                                "pov_char": pov_char, "output_lang": output_lang,
                                "system_prompt_lang": self.system_prompt_lang,
                                "preset_uid": preset_uid, "narrative_settings":narrative_settings,
                                "auto_repair_attempt": attempt},
                            # Preserved prose was already passed through regex post-processing
                            # during the initial validation; do not apply it a second time.
                            regex_post_rules=None)
                    except Exception as exc:
                        diagnostic("runtime_generation_failed", stage="auto_repair_persistence",
                                   error_type=type(exc).__name__)
                        raise
                    repair_attempts = attempt
                    if isinstance(repaired_result, dict) and repaired_result.get("status") == "rejected":
                        diagnostic("runtime_auto_repair_rejected", attempt=attempt,
                                   error_count=len(repaired_result.get("errors") or []))
                        previous_errors = repaired_result.get("errors") or previous_errors
                        continue
                    result = repaired_result
                    raw_response = merged_raw
                    observer_schema_valid = not (isinstance(result, dict) and result.get("status") in ("rejected", "quarantined"))
                    observer_output = merged_raw
                    diagnostic("runtime_auto_repair_succeeded", attempt=attempt)
                    break
            observer_schema_valid = not (isinstance(result, dict) and result.get("status") in ("rejected", "quarantined"))
            observer_output = raw_response if isinstance(raw_response, str) else ""
            diagnostic("runtime_candidate_persisted", result_kind="rp_turn" if mode == "RP" else "candidate",
                       stream=stream)
            return {"request_uid":request_uid,"branch_uid":branch_uid,
                "target_type":target_type,"target_uid":target_uid,"mode":mode,"model":self.model,
                "pov_char":pov_char,"output_lang":output_lang,
                "system_prompt_lang":self.system_prompt_lang,
                "preset_uid":preset_uid,
                "expected_state_version":expected_version,
                "context":{"blocks":len(context.get("blocks",[])),
                    "estimated_tokens":context.get("est_tokens",0),
                    "dropped":len(context.get("dropped",[])),
                    "selected_draft_uid":selected_draft_uid},
                "raw_response":raw_response,"result":result,"provider":provider_name,
                "auto_repair_attempts":repair_attempts,
                "truncated":truncated}
        except GenerationCancelled:
            # Caller cancellation is not a provider health signal.
            observer_validation_completed = False
            observer_empty = False
            raise
        finally:
            observer = getattr(self, "observer", None)
            if provider_called and observer is not None and (observer_validation_completed or observer_timed_out or observer_provider_unreachable or observer_empty):
                try:
                    observer.on_llm_task_finished(
                        duration_ms=(time.monotonic() - observer_started) * 1000,
                        schema_valid=observer_schema_valid,
                        timed_out=observer_timed_out,
                        provider_unreachable=observer_provider_unreachable,
                        quarantined=bool(observer_validation_completed and isinstance(result, dict) and result.get("status") == "quarantined"),
                        output_text=observer_output,
                    )
                except Exception:
                    # Telemetry must never replace generation result or error.
                    pass
