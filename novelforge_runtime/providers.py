"""Provider configuration and factory for NovelForge Runtime.

API keys are resolved from environment variables, never stored in provider JSON.
The portable transport supports OpenAI-compatible Chat Completions endpoints.
"""
import json
import os
import hashlib
import functools
import re
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.parse import urlsplit
from .koboldcpp_client import KoboldCPPClient, OpenAICompatibleClient, ProviderError
from .file_lock import interprocess_lock, atomic_write_text


class ProviderConfigError(ValueError):
    pass


class GenerationInProgress(Exception):
    """Raised when a state-changing operation conflicts with an active generation."""
    pass


_SYSTEM_PROMPT_LANGS = ("en", "zh")
_CATALOG_TEXT_MAX = 256
_MODEL_ID_MAX = 256
_MODEL_LIST_MAX = 500

# Capability claims are deliberately split into client implementation,
# server/API evidence and model-specific behavior. Unknown is not false.
_PROVIDER_CAPABILITY_KEYS = (
    "chat_completions", "streaming", "cancellation", "model_listing",
    "tool_calls", "structured_output", "reasoning", "vision", "embeddings",
    "audio", "transcription", "text_to_speech", "image_generation",
    "websearch", "mcp", "context_discovery",
)
_KOBOLD_CAPABILITY_MAP = {
    "vision": "vision", "audio": "audio", "transcription": "transcribe",
    "text_to_speech": "tts", "embeddings": "embeddings",
    "image_generation": "txt2img", "websearch": "websearch", "mcp": "mcp",
}

_SAMPLING_OVERRIDE_COMMON = {
    "temperature", "top_p", "presence_penalty", "frequency_penalty", "stop", "seed", "reasoning_effort",
}
_SAMPLING_OVERRIDE_NATIVE = {
    "top_k", "min_p", "repetition_penalty", "rep_pen", "rep_pen_range",
    "dry_multiplier", "dry_base", "dry_allowed_length", "dry_penalty_last_n",
    "reasoning_effort", "xtc_threshold", "xtc_probability", "dynatemp_range",
    "dynatemp_exponent", "ignore_eos", "top_nsigma", "adaptive_target",
    "thinking_budget", "cache_prompt",
}


def _validate_sampling_overrides(value, provider_id, native_parameters=False):
    """Validate explicit per-provider overrides without exposing arbitrary payload keys."""
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ProviderConfigError("provider %s sampling_overrides must be an object" % provider_id)
    allowed = _SAMPLING_OVERRIDE_COMMON | (
        _SAMPLING_OVERRIDE_NATIVE if native_parameters else set())
    unknown = set(value) - allowed
    if unknown:
        raise ProviderConfigError(
            "provider %s sampling_overrides contains unsupported fields: %s" %
            (provider_id, ", ".join(sorted(str(key) for key in unknown))))
    numeric = allowed - {"stop", "seed", "reasoning_effort", "ignore_eos", "cache_prompt"}
    normalized = {}
    for key, item in value.items():
        if key in numeric:
            if isinstance(item, bool) or not isinstance(item, (int, float)):
                raise ProviderConfigError("provider %s sampling_overrides.%s must be numeric" %
                                          (provider_id, key))
            import math
            if not math.isfinite(item):
                raise ProviderConfigError("provider %s sampling_overrides.%s must be finite" %
                                          (provider_id, key))
        elif key == "seed":
            if isinstance(item, bool) or not isinstance(item, int):
                raise ProviderConfigError("provider %s sampling_overrides.seed must be an integer" %
                                          provider_id)
        elif key == "stop":
            if not (isinstance(item, str) or
                    (isinstance(item, list) and all(isinstance(part, str) for part in item))):
                raise ProviderConfigError("provider %s sampling_overrides.stop must be a string or string list" %
                                          provider_id)
        elif key == "reasoning_effort":
            if item not in ("none", "minimal", "low", "medium", "high", "xhigh"):
                raise ProviderConfigError("provider %s sampling_overrides.reasoning_effort is invalid" %
                                          provider_id)
        elif key in ("ignore_eos", "cache_prompt") and not isinstance(item, bool):
            raise ProviderConfigError("provider %s sampling_overrides.%s must be boolean" %
                                      (provider_id, key))
        normalized[key] = item
    return normalized


def _validate_declared_capabilities(value, provider_id):
    """Validate optional operator-declared server/API capability hints."""
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ProviderConfigError("provider %s capabilities must be an object" % provider_id)
    unknown = set(value) - set(_PROVIDER_CAPABILITY_KEYS)
    if unknown:
        raise ProviderConfigError("provider %s capabilities contains unsupported keys: %s" %
                                  (provider_id, ", ".join(sorted(str(key) for key in unknown))))
    if not all(isinstance(item, bool) for item in value.values()):
        raise ProviderConfigError("provider %s capabilities values must be booleans" % provider_id)
    return dict(value)


def _validate_system_prompt_lang(value, provider_id):
    if value is None or value == "":
        return "en"
    if not isinstance(value, str) or value not in _SYSTEM_PROMPT_LANGS:
        raise ProviderConfigError(
            "provider %s system_prompt_lang must be one of: %s" % (provider_id, ", ".join(_SYSTEM_PROMPT_LANGS)))
    return value


_CHAT_MODEL_EXCLUDE = ("embed", "rerank", "whisper", "tts", "dall-e", "moderation")


def _is_chat_model(model_id):
    """True if model_id is a chat model (excludes embed/rerank/whisper/tts/dall-e)."""
    if not isinstance(model_id, str):
        return False
    lowered = model_id.strip().lower()
    return not any(part in lowered for part in _CHAT_MODEL_EXCLUDE)


def _extract_model_ids(raw_models):
    """Normalize a health() "models" payload into a de-duplicated id list."""
    models = []
    seen = set()
    if not isinstance(raw_models, list):
        return models
    for item in raw_models:
        if isinstance(item, str):
            mid = item.strip()
        elif isinstance(item, dict):
            mid = item.get("id") or item.get("name") or item.get("model")
            if not isinstance(mid, str):
                continue
            mid = mid.strip()
        else:
            continue
        if mid and mid not in seen:
            seen.add(mid)
            models.append(mid)
    return models


def _validate_artifact_digest(value, label):
    """Normalize an optional SHA-256 artifact identity."""
    if value in (None, ""): return None
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", value):
        raise ProviderConfigError("%s must be a 64-character SHA-256 hex digest" % label)
    return value.lower()


def _validate_auxiliary_artifact_digests(value, provider_id):
    if value is None: return []
    if not isinstance(value, list):
        raise ProviderConfigError("provider %s auxiliary_artifact_sha256s must be a list" % provider_id)
    normalized = [_validate_artifact_digest(item, "auxiliary_artifact_sha256s item") for item in value]
    if any(item is None for item in normalized):
        raise ProviderConfigError("provider %s auxiliary artifact digests cannot be empty" % provider_id)
    return normalized


def provider_config_fingerprint(config):
    """Stable non-secret identity for a pinned provider configuration."""
    if not isinstance(config, dict):
        raise ProviderConfigError("provider config must be an object")
    parsed = urlsplit(str(config.get("base_url") or ""))
    identity = {
        "id": config.get("id"), "type": config.get("type"),
        "endpoint": {"scheme": parsed.scheme.lower(), "host": (parsed.hostname or "").lower(),
                     "port": parsed.port, "path": parsed.path.rstrip("/")},
        "model": config.get("model"), "connect_timeout": config.get("connect_timeout"),
        "read_timeout": config.get("read_timeout"), "timeout": config.get("timeout"),
        "native_parameters": bool(config.get("native_parameters", False)),
        "sampling_mode": config.get("sampling_mode", "profile"),
        "sampling_overrides": config.get("sampling_overrides") or {},
        "system_prompt_lang": config.get("system_prompt_lang", "en"),
        "chat_path": config.get("chat_path", "/chat/completions"),
        "models_path": config.get("models_path", "/models"),
        "reasoning": bool(config.get("reasoning", False)),
        "limit": config.get("limit") or {}, "capabilities": config.get("capabilities") or {},
    }
    # Omit unset artifact metadata to preserve legacy durable-task fingerprints.
    model_digest = _validate_artifact_digest(config.get("model_artifact_sha256"), "model_artifact_sha256")
    auxiliary_digests = _validate_auxiliary_artifact_digests(
        config.get("auxiliary_artifact_sha256s"), config.get("id", "provider"))
    if model_digest is not None or auxiliary_digests:
        identity["artifact_identity"] = {
            "model_sha256": model_digest, "auxiliary_sha256s": auxiliary_digests}
    raw = json.dumps(identity, sort_keys=True, ensure_ascii=False,
                     separators=(",", ":"), allow_nan=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def resolve_role_provider_id(data, role_id, active_id):
    """Resolve role_routing[role_id] to a provider id with active fallback.

    Unknown roles or ids are ignored (fallback); malformed structure raises.
    """
    routing = data.get("role_routing") if isinstance(data, dict) else None
    if routing is None:
        return active_id
    if not isinstance(routing, dict):
        raise ProviderConfigError("role_routing must be an object mapping role_id to provider id")
    for key, value in routing.items():
        if not isinstance(key, str) or not isinstance(value, str):
            raise ProviderConfigError("role_routing keys and values must be strings")
    routed = routing.get(role_id)
    providers = data.get("providers") if isinstance(data, dict) else None
    if routed and isinstance(providers, dict) and routed in providers:
        return routed
    if routed and routed == "koboldcpp" and not providers:
        return routed
    return active_id


def load_provider_config(path=None, selected=None, environ=None):
    environ = os.environ if environ is None else environ
    path = Path(path or environ.get("NOVELFORGE_PROVIDERS_PATH", "data/providers.json")).expanduser()
    data = {}
    if path.is_file():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise ProviderConfigError("cannot read provider configuration: %s" % exc) from exc
        if not isinstance(data, dict) or data.get("version") != 1 or not isinstance(data.get("providers"), dict):
            raise ProviderConfigError("provider config must contain version=1 and a providers object")
    provider_id = selected or environ.get("NOVELFORGE_PROVIDER") or data.get("active") or "koboldcpp"
    if provider_id in data.get("providers", {}):
        cfg = dict(data["providers"][provider_id])
    elif provider_id == "koboldcpp":
        cfg = {"type":"koboldcpp","base_url":environ.get("KOBOLDCPP_API","http://127.0.0.1:5001/v1"),
            "model":environ.get("KOBOLDCPP_MODEL","koboldcpp/Gemma4-26B-A4B-Uncensored-HauhauCS-Balanced-IQ4_XS"),
            "connect_timeout":environ.get("KOBOLDCPP_CONNECT_TIMEOUT","10"),
            "read_timeout":environ.get("KOBOLDCPP_READ_TIMEOUT","180")}
    else:
        raise ProviderConfigError("unknown provider id: %s" % provider_id)
    kind=cfg.get("type","openai_compatible")
    if kind not in ("koboldcpp","openai_compatible"):
        raise ProviderConfigError("unsupported provider type: %s" % kind)
    base_url, model=cfg.get("base_url"), cfg.get("model")
    if not isinstance(base_url,str) or not base_url.startswith(("http://","https://")):
        raise ProviderConfigError("provider %s requires an HTTP(S) base_url" % provider_id)
    if not isinstance(model,str) or not model.strip():
        raise ProviderConfigError("provider %s requires a model" % provider_id)
    key_env=cfg.get("api_key_env","")
    if key_env and not isinstance(key_env,str):
        raise ProviderConfigError("api_key_env must name an environment variable")
    headers=cfg.get("headers",{})
    if not isinstance(headers,dict) or not all(isinstance(k,str) and isinstance(v,str) for k,v in headers.items()):
        raise ProviderConfigError("provider headers must be a string-to-string object")
    sampling_mode = cfg.get("sampling_mode", "profile")
    if sampling_mode not in ("profile", "model_defaults"):
        raise ProviderConfigError("provider %s sampling_mode must be profile or model_defaults" % provider_id)
    native_parameters = bool(cfg.get("native_parameters", False)) or kind == "koboldcpp"
    sampling_overrides = _validate_sampling_overrides(
        cfg.get("sampling_overrides"), provider_id, native_parameters=native_parameters)
    declared_capabilities = _validate_declared_capabilities(cfg.get("capabilities"), provider_id)
    def _to_float(value, label):
        try:
            return float(value)
        except (TypeError, ValueError) as exc:
            raise ProviderConfigError("provider %s %s must be a number" % (provider_id, label)) from exc
    return {"id":provider_id,"type":kind,"base_url":base_url.rstrip("/"),"model":model,
        "api_key":environ.get(key_env,"") if key_env else environ.get("NOVELFORGE_API_KEY",""),
        "connect_timeout":_to_float(cfg.get("connect_timeout",environ.get("NOVELFORGE_CONNECT_TIMEOUT","10")),"connect_timeout"),
        "read_timeout":_to_float(cfg.get("read_timeout",environ.get("NOVELFORGE_READ_TIMEOUT","180")),"read_timeout"),
        "timeout":_to_float(cfg.get("timeout",environ.get("NOVELFORGE_REQUEST_TIMEOUT","600")),"timeout"),
        "native_parameters":bool(cfg.get("native_parameters",False)),"headers":headers,
        "sampling_mode":sampling_mode,"sampling_overrides":sampling_overrides,
        "capabilities":declared_capabilities,"limit":_catalog_limit(cfg.get("limit")),
        "system_prompt_lang":_validate_system_prompt_lang(cfg.get("system_prompt_lang"), provider_id),
        "chat_path":cfg.get("chat_path","/chat/completions"),"models_path":cfg.get("models_path","/models"),
        "reasoning":bool(cfg.get("reasoning",False)),
        "model_artifact_sha256":_validate_artifact_digest(cfg.get("model_artifact_sha256"), "model_artifact_sha256"),
        "auxiliary_artifact_sha256s":_validate_auxiliary_artifact_digests(
            cfg.get("auxiliary_artifact_sha256s"), provider_id)}


def _catalog_text(value, limit=_CATALOG_TEXT_MAX):
    return str(value)[:limit] if isinstance(value, str) else ""


def _catalog_base_url(value):
    """Origin-only view of a provider base_url for the web catalog.

    Keeps scheme+host(+port) for display; drops credentials, path, query
    and fragment, so nothing secret-bearing can ride along.
    """
    if not isinstance(value, str) or not value.startswith(("http://", "https://")):
        return ""
    parts = urlsplit(value)
    if not parts.hostname:
        return ""
    host = parts.hostname
    if ":" in host and not host.startswith("["):
        host = "[%s]" % host  # IPv6 literal
    netloc = host + (":%d" % parts.port if parts.port else "")
    return _catalog_text("%s://%s" % (parts.scheme, netloc))


def _is_local_url(value):
    """True if base_url points to localhost/127.0.0.1 or a private LAN address."""
    if not isinstance(value, str) or not value.startswith(("http://", "https://")):
        return False
    parts = urlsplit(value)
    host = parts.hostname or ""
    if host in ("127.0.0.1", "localhost", "::1"):
        return True
    # Private IPv4 ranges: 10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16
    if host.startswith("10."):
        return True
    if host.startswith("192.168."):
        return True
    if host.startswith("172."):
        try:
            octets = host.split(".")
            second = int(octets[1]) if len(octets) > 1 else -1
            if 16 <= second <= 31:
                return True
        except (ValueError, IndexError):
            pass
    return False


def _catalog_limit(value):
    """Sanitize optional limit metadata; only positive ints survive."""
    if not isinstance(value, dict):
        return None
    out = {}
    for key in ("context_tokens", "max_output_tokens"):
        item = value.get(key)
        if isinstance(item, int) and not isinstance(item, bool) and item > 0:
            out[key] = item
    return out or None


def _catalog_entry(provider_id, cfg, configured, active_id):
    limit = _catalog_limit(cfg.get("limit") if isinstance(cfg, dict) else None)
    reasoning = cfg.get("reasoning") if isinstance(cfg, dict) else None
    entry = {
        "id": provider_id,
        "type": _catalog_text(cfg.get("type", "openai_compatible")) if isinstance(cfg, dict) else "",
        "base_url": _catalog_base_url(cfg.get("base_url")) if isinstance(cfg, dict) else "",
        "model": _catalog_text(cfg.get("model")) if isinstance(cfg, dict) else "",
        "configured": bool(configured),
        "active": provider_id == active_id,
        "api_key_env_set": bool(cfg.get("api_key_env")) if isinstance(cfg, dict) else False,
        "native_parameters": bool(cfg.get("native_parameters", False)) if isinstance(cfg, dict) else False,
        "sampling_mode": cfg.get("sampling_mode", "profile") if isinstance(cfg, dict) and cfg.get("sampling_mode") in ("profile", "model_defaults") else "profile",
        "capabilities": _validate_declared_capabilities(cfg.get("capabilities"), provider_id) if isinstance(cfg, dict) else {},
    }
    if limit:
        entry["limit"] = limit
    if isinstance(reasoning, bool):
        entry["reasoning"] = reasoning
    return entry


def _active_provider_id(data, environ):
    """Mirror load_provider_config's fallback chain (selected/env/active)."""
    if isinstance(data, dict):
        active = data.get("active")
        if isinstance(active, str) and active:
            return active
        if active:
            raise ProviderConfigError("provider config active must be a provider id")
    selected = environ.get("NOVELFORGE_PROVIDER")
    if isinstance(selected, str) and selected:
        return selected
    return "koboldcpp"


def _provider_file_candidates(path, environ):
    package_dir = Path(__file__).resolve().parent
    out = []
    explicit = path or environ.get("NOVELFORGE_PROVIDERS_PATH")
    if explicit:
        out.append(Path(explicit).expanduser())
    out.append(Path("data/providers.json"))
    out.append(Path("data/providers.example.json"))
    out.append(package_dir.parent / "data" / "providers.example.json")
    return out


def _resolve_providers_path(path, environ):
    """Resolve the path to write the providers config.
    
    Priority: explicit path > NOVELFORGE_PROVIDERS_PATH > data/providers.json
    """
    explicit = path or environ.get("NOVELFORGE_PROVIDERS_PATH")
    if explicit:
        return Path(explicit).expanduser()
    return Path("data/providers.json")


def _load_raw_provider_data(path, environ):
    """Load raw provider data from file (for saving)."""
    candidates = _provider_file_candidates(path, environ)
    for candidate in candidates:
        if candidate.is_file():
            try:
                return json.loads(candidate.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                raise ProviderConfigError("cannot read provider configuration: %s" % exc) from exc
    return {"version": 1, "providers": {}}


def _provider_file_locked(function):
    """Serialize complete provider JSON read-modify-write operations."""
    @functools.wraps(function)
    def wrapped(*args, **kwargs):
        path = kwargs.get("path", args[1] if len(args) > 1 else None)
        environ = kwargs.get("environ", args[2] if len(args) > 2 else None)
        env = os.environ if environ is None else environ
        target = _resolve_providers_path(path, env)
        with interprocess_lock(target):
            return function(*args, **kwargs)
    return wrapped


@_provider_file_locked
def save_provider_config(data, path=None, environ=None):
    """Save the full provider configuration to data/providers.json.
    
    Validates structure before writing. Never writes secrets (api_key, Authorization).
    """
    environ = os.environ if environ is None else environ
    write_path = _resolve_providers_path(path, environ)
    write_path.parent.mkdir(parents=True, exist_ok=True)
    if not isinstance(data, dict):
        raise ProviderConfigError("provider config must be a JSON object")
    if data.get("version") != 1:
        raise ProviderConfigError("provider config version must be 1")
    if not isinstance(data.get("providers"), dict):
        raise ProviderConfigError("providers must be an object")
    for provider_id, cfg in data["providers"].items():
        if not isinstance(provider_id, str) or not provider_id:
            raise ProviderConfigError("provider id must be a non-empty string")
        if not isinstance(cfg, dict):
            raise ProviderConfigError("provider config must be an object")
        if cfg.get("type") not in ("koboldcpp", "openai_compatible"):
            raise ProviderConfigError("unsupported provider type: %s" % cfg.get("type"))
        _validate_sampling_overrides(
            cfg.get("sampling_overrides"), provider_id,
            native_parameters=bool(cfg.get("native_parameters", False)) or cfg.get("type") == "koboldcpp")
        _validate_declared_capabilities(cfg.get("capabilities"), provider_id)
    atomic_write_text(write_path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")


@_provider_file_locked
def save_active_provider(active_id, path=None, environ=None):
    """Update only the active provider id in the config file."""
    environ = os.environ if environ is None else environ
    data = _load_raw_provider_data(path, environ)
    data["active"] = active_id
    save_provider_config(data, path, environ)


@_provider_file_locked
def save_provider_model(provider_id, model, path=None, environ=None):
    """Update the model for a specific provider in the config file."""
    if not isinstance(provider_id, str) or not provider_id.strip():
        raise ProviderConfigError("provider_id is required")
    if not isinstance(model, str) or not model.strip():
        raise ProviderConfigError("model is required")
    provider_id = provider_id.strip()
    model = model.strip()
    environ = os.environ if environ is None else environ
    data = _load_raw_provider_data(path, environ)
    if provider_id not in data.get("providers", {}):
        raise ProviderConfigError("unknown provider id: %s" % provider_id)
    data["providers"][provider_id]["model"] = model
    save_provider_config(data, path, environ)


@_provider_file_locked
def save_provider_entry(provider_id, entry, path=None, environ=None):
    """Update or add a provider entry in the config file.
    
    entry must contain: type, base_url, model
    Optional: api_key_env, headers, native_parameters, system_prompt_lang, limit, reasoning, chat_path, models_path
    """
    if not isinstance(provider_id, str) or not provider_id.strip():
        raise ProviderConfigError("provider_id is required")
    provider_id = provider_id.strip()
    if not isinstance(entry, dict):
        raise ProviderConfigError("provider entry must be an object")
    required = ("type", "base_url", "model")
    for field in required:
        if field not in entry:
            raise ProviderConfigError("provider entry missing required field: %s" % field)
    if entry["type"] not in ("koboldcpp", "openai_compatible"):
        raise ProviderConfigError("unsupported provider type: %s" % entry["type"])
    if not isinstance(entry["base_url"], str) or not entry["base_url"].startswith(("http://", "https://")):
        raise ProviderConfigError("base_url must be a valid HTTP(S) URL")
    if not isinstance(entry["model"], str) or not entry["model"].strip():
        raise ProviderConfigError("model must be a non-empty string")
    if "reasoning" in entry and not isinstance(entry["reasoning"], bool):
        raise ProviderConfigError("reasoning must be a boolean")
    environ = os.environ if environ is None else environ
    data = _load_raw_provider_data(path, environ)
    data["providers"][provider_id] = entry
    save_provider_config(data, path, environ)


@_provider_file_locked
def delete_provider_entry(provider_id, path=None, environ=None):
    """Remove a provider entry from the config file (cannot delete active)."""
    if not isinstance(provider_id, str) or not provider_id.strip():
        raise ProviderConfigError("provider_id is required")
    provider_id = provider_id.strip()
    environ = os.environ if environ is None else environ
    data = _load_raw_provider_data(path, environ)
    active_id = _active_provider_id(data, environ)
    if provider_id == active_id:
        raise ProviderConfigError("cannot delete active provider")
    if provider_id not in data.get("providers", {}):
        raise ProviderConfigError("unknown provider id: %s" % provider_id)
    del data["providers"][provider_id]
    save_provider_config(data, path, environ)


def load_provider_catalog(path=None, environ=None):
    """Read the provider file WITHOUT resolving any secret.

    Returns ``(entries, active_id, source_name, file_present)`` where the
    entries are display-safe projections only — never ``api_key`` values,
    ``Authorization`` headers, tokens or credentials from any field. Reads
    ``data/providers.json`` first, then the shipped templates
    (``data/providers.example.json``, then a copy beside this module);
    when no file exists at all, the builtin koboldcpp entry mirrors the
    ``load_provider_config`` environment defaults. Unknown/non-string
    provider ids and malformed entries are skipped, not raised; an
    unreadable file is a ProviderConfigError (fail-closed).
    """
    environ = os.environ if environ is None else environ
    explicit = path or environ.get("NOVELFORGE_PROVIDERS_PATH")
    chosen = None
    if explicit:
        # An explicit path is authoritative: a missing file there means
        # the builtin entry, never a silent fall-through to templates.
        candidate = Path(explicit).expanduser()
        if candidate.is_file():
            chosen = candidate
    else:
        for candidate in _provider_file_candidates(path, environ):
            if candidate.is_file():
                chosen = candidate
                break
    data = {}
    file_present = chosen is not None
    if file_present:
        try:
            data = json.loads(chosen.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise ProviderConfigError("cannot read provider configuration: %s" % exc) from exc
        if not isinstance(data, dict):
            raise ProviderConfigError("provider config must be a JSON object")
    raw_providers = data.get("providers") if isinstance(data, dict) else None
    if not isinstance(raw_providers, dict):
        raw_providers = {}
    active_id = _active_provider_id(data, environ)
    entries = {}
    for provider_id, cfg in raw_providers.items():
        if not isinstance(provider_id, str) or not provider_id:
            continue
        entries[provider_id] = _catalog_entry(
            provider_id, cfg if isinstance(cfg, dict) else {}, True, active_id)
    if active_id not in entries:
        # The active provider may come only from the environment (the
        # builtin koboldcpp fallback); show it so the catalog always names
        # the endpoint generation is actually using.
        if active_id == "koboldcpp":
            builtin = {"type": "koboldcpp",
                       "base_url": environ.get("KOBOLDCPP_API", "http://127.0.0.1:5001/v1"),
                       "model": environ.get(
                           "KOBOLDCPP_MODEL",
                           "koboldcpp/Gemma4-26B-A4B-Uncensored-HauhauCS-Balanced-IQ4_XS"),
                       "native_parameters": True}
        else:
            builtin = {"type": "openai_compatible", "base_url": "", "model": ""}
        entries[active_id] = _catalog_entry(active_id, builtin, False, active_id)
    source_name = chosen.name if chosen is not None else "builtin"
    return [entries[key] for key in sorted(entries)], active_id, source_name, file_present


def provider_server_fingerprint(base_url, chat_path="/chat/completions", provider_type="openai_compatible"):
    """Stable, non-reversible identity for endpoint configuration (no credentials/query)."""
    try:
        parts = urlsplit(str(base_url))
        host = (parts.hostname or "").lower()
        # Match OpenAICompatibleClient normalization so localhost and its
        # loopback transport address identify the same configured endpoint.
        if host == "localhost":
            host = "127.0.0.1"
        port = parts.port
        netloc = host + ((":" + str(port)) if port else "")
        endpoint = "%s://%s%s" % (parts.scheme.lower(), netloc, parts.path.rstrip("/"))
    except (TypeError, ValueError):
        endpoint = ""
    descriptor = "|".join((str(provider_type), endpoint,
                           "/" + str(chat_path or "/chat/completions").lstrip("/")))
    return hashlib.sha256(descriptor.encode("utf-8")).hexdigest()[:24]


def fetch_provider_capabilities(provider_id, path=None, environ=None, diagnostics=None):
    """Return a privacy-safe, evidence-labelled provider capability snapshot.

    This is a read-only probe: it never sends a generation request. Client
    implementation support, server/API evidence and model-specific support
    remain separate. Unprobed features are reported as unknown, not false.
    """
    if not isinstance(provider_id, str) or not provider_id.strip():
        raise ProviderConfigError("provider_id is required")
    provider_id = provider_id.strip()
    environ = os.environ if environ is None else environ
    cfg = load_provider_config(path, selected=provider_id, environ=environ)
    client = create_provider(cfg, diagnostics=diagnostics)
    health = client.health()
    healthy = isinstance(health, dict) and bool(health.get("ok"))
    features = {
        key: {"client": "unknown", "server": "unknown", "model": "unknown",
              "evidence": []}
        for key in _PROVIDER_CAPABILITY_KEYS
    }

    def set_feature(key, layer, status, source):
        features[key][layer] = status
        if source not in features[key]["evidence"]:
            features[key]["evidence"].append(source)

    # These describe what this Runtime transport can do, not what the
    # remote endpoint or selected model has been proven to support.
    for key in ("chat_completions", "streaming", "cancellation"):
        set_feature(key, "client", "supported", "runtime_transport")

    if healthy:
        set_feature("model_listing", "client", "supported", "models_probe")
        set_feature("model_listing", "server", "supported", "models_endpoint")
    else:
        set_feature("model_listing", "client", "supported", "models_probe")
        set_feature("model_listing", "server", "unknown", "models_endpoint_unavailable")

    version_info = {}
    if hasattr(client, "version_info") and callable(client.version_info):
        try:
            version_info = client.version_info()
        except Exception as exc:
            version_info = {"available": False, "error_type": type(exc).__name__}
    native_caps = version_info.get("capabilities") if isinstance(version_info, dict) else {}
    if isinstance(native_caps, dict) and version_info.get("available"):
        for feature, native_key in _KOBOLD_CAPABILITY_MAP.items():
            value = native_caps.get(native_key)
            if isinstance(value, bool):
                set_feature(feature, "server",
                            "supported" if value else "unsupported",
                            "koboldcpp_version_endpoint")

    # Explicit config declarations are surfaced as declarations, not as
    # runtime-verified facts. They only fill gaps in server/API evidence.
    for key, value in (cfg.get("capabilities") or {}).items():
        if features[key]["server"] == "unknown":
            set_feature(key, "server",
                        "supported" if value else "unsupported",
                        "provider_config")

    configured_limits = cfg.get("limit") or {}
    observed_context = version_info.get("max_context_length") if isinstance(version_info, dict) else None
    limits = {
        "configured": configured_limits,
        "observed": ({"context_tokens": observed_context}
                     if isinstance(observed_context, int) and not isinstance(observed_context, bool)
                     and observed_context > 0 else {}),
    }
    if limits["observed"].get("context_tokens"):
        set_feature("context_discovery", "client", "supported", "koboldcpp_context_probe")
        set_feature("context_discovery", "server", "supported", "koboldcpp_context_endpoint")
    elif configured_limits.get("context_tokens"):
        set_feature("context_discovery", "server", "unknown", "provider_config_limit")

    return {
        "schema_version": 1,
        "provider_id": provider_id,
        "provider_type": cfg["type"],
        "model": cfg["model"],
        "transport": {
            "id": "koboldcpp_chat_completions" if cfg["type"] == "koboldcpp"
                  else "openai_chat_completions",
            "endpoint_path": ((urlsplit(cfg["base_url"]).path.rstrip("/") +
                              "/" + str(cfg.get("chat_path", "/chat/completions")).lstrip("/"))),
        },
        "available": healthy,
        "health_error_type": ("models_endpoint_unavailable"
                              if isinstance(health, dict) and health.get("error") else None),
        "provider_version": version_info.get("version") if isinstance(version_info, dict) else None,
        "server_fingerprint": provider_server_fingerprint(cfg["base_url"], cfg.get("chat_path") if cfg["type"] != "koboldcpp" else "/chat/completions", cfg["type"]),
        "capabilities": features,
        "limits": limits,
    }


def probe_provider_capabilities(provider_id, probes, confirmed=False, path=None,
                                  environ=None, diagnostics=None):
    """Run explicit, bounded behavioral probes for the configured model.

    Results are transient and tied to exact model/server identity. This never
    executes a tool call and never writes a second capability database.
    """
    if confirmed is not True:
        raise ProviderConfigError("explicit confirmation is required")
    if not isinstance(provider_id, str) or not provider_id.strip():
        raise ProviderConfigError("provider_id is required")
    if not isinstance(probes, list) or not probes or len(probes) > 2:
        raise ProviderConfigError("probes must contain tool_calls and/or structured_output")
    allowed = {"tool_calls", "structured_output"}
    if any(item not in allowed for item in probes) or len(set(probes)) != len(probes):
        raise ProviderConfigError("unsupported or duplicate capability probe")
    provider_id = provider_id.strip()
    environ = os.environ if environ is None else environ
    cfg = load_provider_config(path, selected=provider_id, environ=environ)
    client = create_provider(cfg, diagnostics=diagnostics)
    probe_method = getattr(client, "probe_chat", None)
    if not callable(probe_method):
        raise ProviderError("provider transport does not support safe capability probes")
    # Probe only the exact model configured for this provider. No caller-
    # supplied model override is accepted, preventing accidental hot swaps.
    model = cfg["model"]
    report = {
        "schema_version": 1, "provider_id": provider_id,
        "provider_type": cfg["type"], "model": model,
        "provider_version": None,
        "server_fingerprint": provider_server_fingerprint(cfg["base_url"], cfg.get("chat_path"), cfg["type"]),
        "probed_at": datetime.now(timezone.utc).isoformat(),
        "results": {},
    }
    if cfg["type"] == "koboldcpp":
        version = getattr(client, "version_info", lambda: {})()
        if isinstance(version, dict) and version.get("available"):
            report["provider_version"] = version.get("version")
    # The two probes are intentionally independent: one model may support
    # constrained JSON but not tools, or vice versa.
    for feature in probes:
        result = {"status": "unknown", "evidence": "no_verifiable_response"}
        try:
            if feature == "tool_calls":
                payload = {
                    "model": model, "stream": False, "max_tokens": 64,
                    "temperature": 0,
                    "messages": [
                        {"role": "system", "content": "Call the supplied function exactly once with the requested arguments. Do not answer in prose."},
                        {"role": "user", "content": "Call capability_probe with value equal to the string probe-ok."},
                    ],
                    "tools": [{"type": "function", "function": {
                        "name": "capability_probe", "description": "Inert capability test; never executed.",
                        "parameters": {"type": "object", "properties": {
                            "value": {"type": "string"}}, "required": ["value"],
                            "additionalProperties": False}}}],
                    "tool_choice": {"type": "function", "function": {"name": "capability_probe"}},
                }
                response = probe_method(payload)
                choices = response.get("choices") or []
                message = choices[0].get("message", {}) if choices else {}
                calls = message.get("tool_calls") or []
                valid = False
                if len(calls) == 1 and isinstance(calls[0], dict):
                    fn = calls[0].get("function") or {}
                    try:
                        args = json.loads(fn.get("arguments", "{}"))
                    except (TypeError, ValueError):
                        args = None
                    valid = (fn.get("name") == "capability_probe" and
                             isinstance(args, dict) and args.get("value") == "probe-ok" and
                             set(args) == {"value"})
                result = {"status": "supported" if valid else "unsupported",
                          "evidence": "valid_tool_call" if valid else "tool_call_not_verified"}
            else:
                schema = {"type": "object", "properties": {
                    "probe": {"type": "string", "enum": ["ok"]},
                    "count": {"type": "integer", "enum": [1]}},
                    "required": ["probe", "count"], "additionalProperties": False}
                payload = {
                    "model": model, "stream": False, "max_tokens": 64,
                    "temperature": 0,
                    "messages": [
                        {"role": "system", "content": "Return exactly the JSON object required by the schema."},
                        {"role": "user", "content": "Return probe=ok and count=1."},
                    ],
                    "response_format": {"type": "json_schema", "json_schema": {
                        "name": "capability_probe", "strict": True, "schema": schema}},
                }
                response = probe_method(payload)
                choices = response.get("choices") or []
                message = choices[0].get("message", {}) if choices else {}
                content = message.get("content")
                try:
                    parsed = json.loads(content) if isinstance(content, str) else None
                except (TypeError, ValueError):
                    parsed = None
                valid = (isinstance(parsed, dict) and parsed == {"probe": "ok", "count": 1})
                result = {"status": "supported" if valid else "unsupported",
                          "evidence": "schema_conforming_json" if valid else "schema_output_not_verified"}
        except Exception as exc:
            # Keep failure reports useful but never echo raw server errors.
            result = {"status": "unknown", "evidence": "probe_error",
                      "error_type": type(exc).__name__}
        report["results"][feature] = result
        if diagnostics is not None:
            diagnostics.record("provider_capability_probe", provider=provider_id,
                model=model, feature=feature, status=result["status"],
                evidence=result["evidence"],
                provider_version=report["provider_version"])
    return report


def fetch_provider_models(provider_id, path=None, environ=None, diagnostics=None):
    """Fetch the OpenAI-style model list for one configured provider.

    Resolves the full config server-side (secrets never leave this
    process), asks the provider's ``models_path``, and returns display
    ids only — capped and deduplicated. Unknown ids fail closed with
    ProviderConfigError; unreachable endpoints raise ProviderError.
    """
    if not isinstance(provider_id, str) or not provider_id.strip():
        raise ProviderConfigError("provider_id is required")
    provider_id = provider_id.strip()
    environ = os.environ if environ is None else environ
    explicit = path or environ.get("NOVELFORGE_PROVIDERS_PATH")
    cfg_path = None
    if explicit:
        candidate = Path(explicit).expanduser()
        cfg_path = candidate if candidate.is_file() else None
    else:
        for candidate in _provider_file_candidates(path, environ):
            if candidate.is_file():
                cfg_path = candidate
                break
    cfg = load_provider_config(cfg_path, selected=provider_id, environ=environ)
    client = create_provider(cfg, diagnostics=diagnostics)
    health = client.health()
    if not isinstance(health, dict) or not health.get("ok"):
        error = health.get("error") if isinstance(health, dict) else None
        raise ProviderError("provider %s models endpoint is unavailable%s" % (
            provider_id, (": " + str(error)) if error else ""))
    models = []
    seen = set()
    for item in health.get("models") or []:
        if isinstance(item, str):
            model_id = item
        else:
            model_id = item.get("id") or item.get("name") or item.get("model")
        if not isinstance(model_id, str):
            continue
        model_id = model_id.strip()[:_MODEL_ID_MAX]
        if not model_id or model_id in seen:
            continue
        seen.add(model_id)
        models.append(model_id)
        if len(models) >= _MODEL_LIST_MAX:
            break
    return {
        "provider_id": provider_id,
        "configured_model": cfg["model"],
        "models_path": cfg.get("models_path", "/models"),
        "models": models,
        "loaded_models": health.get("loaded_models", []),
        "truncated": len(models) >= _MODEL_LIST_MAX,
    }


def load_role_provider_config(path=None, role_id=None, selected=None, environ=None):
    """Load provider config resolved through optional role_routing.

    Delegates to load_provider_config with the routed provider id; roles
    without routing (or routing to unknown ids) fall back to the active
    provider, mirroring load_provider_config's own fallback chain.
    Structure of role_routing itself is validated by that call path too.
    """
    environ = os.environ if environ is None else environ
    cfg_path = Path(path or environ.get("NOVELFORGE_PROVIDERS_PATH", "data/providers.json")).expanduser()
    routed_id = None
    if role_id and cfg_path.is_file():
        try:
            data = json.loads(cfg_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise ProviderConfigError("cannot read provider configuration: %s" % exc) from exc
        if isinstance(data, dict) and data.get("version") == 1 and isinstance(data.get("providers"), dict):
            active_id = selected or environ.get("NOVELFORGE_PROVIDER") or data.get("active") or "koboldcpp"
            routed_id = resolve_role_provider_id(data, role_id, active_id)
    return load_provider_config(path, routed_id, environ)


def create_provider(config, diagnostics=None):
    common={"timeout":config["timeout"],"connect_timeout":config["connect_timeout"],
        "read_timeout":config["read_timeout"],"diagnostics":diagnostics}
    if config["type"]=="koboldcpp":
        return KoboldCPPClient(config["base_url"], api_key=config.get("api_key"),
            extra_headers=config.get("headers"), sampling_overrides=config.get("sampling_overrides"),
            provider_name=config["id"], **common)
    return OpenAICompatibleClient(config["base_url"],provider_name=config["id"],
        api_key=config["api_key"],extra_headers=config["headers"],
        native_parameters=config["native_parameters"],chat_path=config["chat_path"],
        models_path=config["models_path"],
        respect_model_defaults=config.get("sampling_mode") == "model_defaults",
        sampling_overrides=config.get("sampling_overrides"), **common)


def create_direct_provider(base_url, model, api_key_env=None, diagnostics=None,
    provider_name="direct"):
    """Create an OpenAI-compatible client for a direct connection without
    writing to data/providers.json.

    Used for ad-hoc connections to arbitrary OpenAI-compatible endpoints
    (e.g. a self-hosted llama.cpp/vLLM server) that the author wants to
    try without persisting a provider entry. Secrets come only from the
    named environment variable (never stored in JSON or sent to the
    browser).

    Returns ``(client, model)`` where ``client`` is an
    ``OpenAICompatibleClient`` and ``model`` is the validated model id.
    Raises ``ProviderConfigError`` on invalid input.
    """
    if not isinstance(base_url, str) or not base_url.startswith(("http://", "https://")):
        raise ProviderConfigError("base_url must be a valid HTTP(S) URL")
    if not isinstance(model, str) or not model.strip():
        raise ProviderConfigError("model is required")
    base_url = base_url.rstrip("/")
    model = model.strip()
    api_key = ""
    if api_key_env:
        if not isinstance(api_key_env, str) or not api_key_env.strip():
            raise ProviderConfigError("api_key_env must name an environment variable")
        api_key_env = api_key_env.strip()
        import os as _os
        api_key = _os.environ.get(api_key_env, "")
    common={"timeout":600,"connect_timeout":10,"read_timeout":180,"diagnostics":diagnostics}
    client = OpenAICompatibleClient(base_url, provider_name=provider_name,
        api_key=api_key, native_parameters=False, direct_mode=True,
        chat_path="/chat/completions",
        models_path="/models", **common)
    return client, model


def _persist_active_and_model(active_id, model, path, environ):
    """Update only the active provider id and model in providers.json."""
    environ = os.environ if environ is None else environ
    data = _load_raw_provider_data(path, environ)
    if not isinstance(data, dict) or not isinstance(data.get("providers"), dict):
        return
    data["active"] = active_id
    provider_cfg = data["providers"].get(active_id, {})
    if not isinstance(provider_cfg, dict):
        provider_cfg = {}
    provider_cfg["model"] = model or ""
    data["providers"][active_id] = provider_cfg
    save_provider_config(data, path, environ)


def auto_detect_live_provider(path=None, environ=None, timeout=1.2):
    """Auto-detect a live local provider on startup.

    Loads the catalog via load_provider_catalog(). First checks the current
    active_id with a fast connect timeout. If health() is ok, keeps it.
    Otherwise probes all local providers in the catalog in parallel
    (ThreadPoolExecutor(max_workers=6), connect timeout = timeout).
    Picks the first online provider that has at least one chat model
    (excluding embed/rerank/whisper/tts/dall-e/moderation), updates "active"
    and "model" in providers.json, and returns the live config dict.
    Returns None when no live provider can be found.
    """
    environ = os.environ if environ is None else environ
    entries, active_id, source_name, file_present = load_provider_catalog(path=path, environ=environ)

    def _probe(provider_id):
        """Probe one provider; return (cfg, chat_models, loaded_models) or None."""
        try:
            cfg = load_provider_config(path, selected=provider_id, environ=environ)
            cfg = dict(cfg)
            # Cap connect timeout so the probe finishes quickly.
            try:
                current = float(cfg.get("connect_timeout", 10))
            except (TypeError, ValueError):
                current = 10.0
            cfg["connect_timeout"] = min(current, float(timeout))
            client = create_provider(cfg)
            health = client.health()
            if not isinstance(health, dict) or not health.get("ok"):
                return None
            models = _extract_model_ids(health.get("models") or [])
            chat_models = [m for m in models if _is_chat_model(m)]
            # A loaded identifier may have a non-chat capability. Only trust it
            # when it also appears in the filtered chat-capable model list.
            loaded_models = [m for m in _extract_model_ids(health.get("loaded_models") or [])
                             if m in chat_models]
            if not chat_models:
                return None
            return cfg, chat_models, loaded_models
        except Exception:
            return None

    # 1. First check the current active_id (if it's a real provider)
    if isinstance(active_id, str) and active_id:
        result = _probe(active_id)
        if result is not None:
            cfg, chat_models, loaded_models = result
            model = cfg.get("model", "")
            if loaded_models and model not in loaded_models:
                model = loaded_models[0]
            elif not model or model == "local-model" or model not in chat_models:
                model = chat_models[0]
            else:
                model = cfg["model"]
            cfg["model"] = model
            if file_present:
                _persist_active_and_model(cfg["id"], model, path, environ)
            return cfg

    # 2. Probe all local providers in the catalog in parallel
    local_ids = [e["id"] for e in entries if _is_local_url(e.get("base_url", ""))]
    if isinstance(active_id, str) and active_id in local_ids:
        local_ids.remove(active_id)

    chosen = None
    if local_ids:
        with ThreadPoolExecutor(max_workers=6) as executor:
            futures = [executor.submit(_probe, pid) for pid in local_ids]
            for fut in as_completed(futures):
                result = fut.result()
                if result is not None:
                    chosen = result
                    break

    if chosen is None:
        return None

    cfg, chat_models, loaded_models = chosen
    cur_model = cfg.get("model", "")
    if loaded_models and cur_model not in loaded_models:
        model = loaded_models[0]
    elif not cur_model or cur_model == "local-model" or cur_model not in chat_models:
        model = chat_models[0]
    else:
        model = cur_model

    cfg["model"] = model
    if file_present:
        _persist_active_and_model(cfg["id"], model, path, environ)

    return cfg
