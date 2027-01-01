"""Config-domain HTTP handlers (settings/providers/profiles) for web.py (R4c).

Extracted from the monolithic Handler to keep route semantics unchanged while
making web.py smaller. Functions take explicit dependencies.
"""
from __future__ import annotations

import os
from pathlib import Path
from urllib.error import URLError

from .profiles import ProfileError, delete_profile, load_profiles, save_profile
from .providers import (
    ProviderConfigError,
    ProviderError,
    fetch_provider_capabilities,
    fetch_provider_models,
    load_provider_catalog,
    probe_provider_capabilities,
    save_active_provider,
    save_provider_model,
)
from .runtime import GenerationInProgress
from .web_helpers import _sync_runtime_profile_after_save


def _web_attr(name, default=None):
    """Resolve patchable names from novelforge_runtime.web for test compat."""
    import sys
    web = sys.modules.get("novelforge_runtime.web")
    if web is not None and hasattr(web, name):
        return getattr(web, name)
    return default


def handle_settings_chapter_synopsis_get(handler, adapter) -> None:
    try:
        handler._send(200, {"ok": True,
                            "settings": adapter.get_chapter_synopsis_dispatch()})
    except Exception as exc:
        handler._error(exc)


def handle_settings_chapter_synopsis_post(handler, adapter, data) -> None:
    if "enabled" not in data:
        raise ValueError("enabled is required")
    settings = adapter.set_chapter_synopsis_dispatch(
        data.get("enabled"), data.get("profile_id", "summary"),
        data.get("profile_version", "1"))
    handler._send(200, {"ok": True, "settings": settings})


def handle_providers_get(handler, runtime, providers_path) -> None:
    # §6.4 Stage A+B: provider/model catalog + hot-swap.
    # GET = read-only catalog; POST handled in do_POST.
    try:
        entries, active_id, source_name, file_present = \
            _web_attr("load_provider_catalog", load_provider_catalog)(path=providers_path)
        active_entry = next(
            (entry for entry in entries
             if entry.get("id") == active_id), {})
        active_provider = active_id
        active_model = active_entry.get("model", "")
        if getattr(runtime.client, "provider_name", "") == "direct":
            active_provider = "direct"
            active_model = runtime.model
        handler._send(200, {"ok": True, "providers": entries,
                            "active_provider": active_provider,
                            "active_model": active_model,
                            "source_name": source_name,
                            "file_present": file_present})
    except Exception as exc:
        handler._error(exc)


def handle_providers_capabilities_get(handler, runtime, providers_path, query) -> None:
    # Read-only, evidence-labelled provider capability snapshot.
    provider_id = (query.get("provider_id") or [""])[0].strip()
    if not provider_id:
        raise ValueError("provider_id is required")
    try:
        diagnostics = getattr(runtime.client, "diagnostics", None)
        capabilities = _web_attr("fetch_provider_capabilities", fetch_provider_capabilities)(
            provider_id, path=providers_path, diagnostics=diagnostics)
        report_reader = getattr(runtime, "current_model_capability_report", None)
        report = report_reader() if callable(report_reader) else None
        if (report and report.get("provider_id") == provider_id
                and report.get("model") == capabilities.get("model")
                and report.get("provider_version") == capabilities.get("provider_version")
                and report.get("server_fingerprint") == capabilities.get("server_fingerprint")):
            for feature, result in (report.get("results") or {}).items():
                if feature in capabilities.get("capabilities", {}) and isinstance(result, dict):
                    capabilities["capabilities"][feature]["model"] = result.get("status", "unknown")
                    evidence = capabilities["capabilities"][feature].setdefault("evidence", [])
                    if result.get("evidence") and result["evidence"] not in evidence:
                        evidence.append(result["evidence"])
            capabilities["model_probe"] = {
                "probed_at": report.get("probed_at"),
                "provider_version": report.get("provider_version"),
                "server_fingerprint": report.get("server_fingerprint"),
                "results": report.get("results", {})}
        handler._send(200, {"ok": True, "capabilities": capabilities})
    except ProviderConfigError as exc:
        handler._error(exc)
    except ProviderError as exc:
        handler._send(200, {"ok": True, "available": False,
                            "error_type": type(exc).__name__})
    except Exception as exc:
        handler._send(502, {"ok": False, "error": {
            "type": type(exc).__name__, "message": str(exc)}})


def handle_providers_models_get(handler, runtime, providers_path, query) -> None:
    # §6.4 Stage A: fetch configured model list for one provider.
    # POST handled in do_POST.
    provider_id = (query.get("provider_id") or [""])[0]
    if not provider_id.strip():
        raise ValueError("provider_id is required")
    known_ids = []
    try:
        entries, _active, _src, _present = _web_attr("load_provider_catalog", load_provider_catalog)(path=providers_path)
        known_ids = [entry.get("id") for entry in entries]
    except Exception:
        known_ids = []
    if provider_id.strip() not in known_ids:
        handler._send(404, {"ok": False, "error": {
            "type": "ProviderNotFound",
            "message": "unknown provider id"}})
    else:
        try:
            diagnostics = getattr(runtime.client, "diagnostics", None)
            fetched = _web_attr("fetch_provider_models", fetch_provider_models)(
                provider_id.strip(),
                path=providers_path,
                diagnostics=diagnostics)
            handler._send(200, {"ok": True, "models": fetched})
        except ProviderConfigError as exc:
            handler._error(exc)
        except ProviderError as exc:
            # Unreachable provider endpoint (local server not
            # running): report silently so background catalog
            # probing does not flood the console with 502s.
            handler._send(200, {"ok": True, "available": False,
                                "models": [], "error": str(exc)})
        except URLError as exc:
            handler._send(200, {"ok": True, "available": False,
                                "models": [], "error": str(exc)})
        except Exception as exc:
            handler._send(502, {"ok": False, "error": {
                "type": type(exc).__name__,
                "message": str(exc)}})


def handle_profiles_get(handler, runtime) -> None:
    profiles = getattr(runtime, "profiles", {})
    handler._send(200, {"ok": True, "active": getattr(runtime, "profile_name", "custom"),
                        "profiles": profiles})


def handle_providers_post(handler, runtime, providers_path, data) -> None:
    # §6.4 Stage B: hot-swap active provider.
    # Body: { "active_provider": "provider_id" }
    try:
        body = data
        active_provider = (body.get("active_provider") or "").strip()
        model = (body.get("model") or "").strip()
        if not active_provider:
            raise ValueError("active_provider is required")
        # Validate the provider exists in catalog
        entries, _active, _src, _present = _web_attr("load_provider_catalog", load_provider_catalog)(path=providers_path)
        known_ids = [entry.get("id") for entry in entries]
        if active_provider not in known_ids:
            handler._send(404, {"ok": False, "error": {
                "type": "ProviderNotFound",
                "message": "unknown provider id"}})
            return
        # Persist the model to disk FIRST, then hot-swap in memory.
        # This avoids inconsistency if hot_swap_provider succeeds
        # but save_provider_model fails.
        if model:
            _web_attr("save_provider_model", save_provider_model)(active_provider, model, path=providers_path)
        try:
            runtime.hot_swap_provider(active_provider,
                                      model=model or None,
                                      model_source="manual" if model else "configured")
        except GenerationInProgress as exc:
            handler._send(409, {"ok": False, "error": {
                "type": "GenerationInProgress",
                "message": str(exc)}})
            return
        _web_attr("save_active_provider", save_active_provider)(active_provider, path=providers_path)
        # Return updated catalog
        entries, active_id, source_name, file_present = \
            _web_attr("load_provider_catalog", load_provider_catalog)(path=providers_path)
        active_entry = next(
            (entry for entry in entries
             if entry.get("id") == active_id), {})
        handler._send(200, {"ok": True, "providers": entries,
                            "active_provider": active_id,
                            "active_model": active_entry.get("model", ""),
                            "source_name": source_name,
                            "file_present": file_present})
    except (ValueError, ProviderConfigError) as exc:
        handler._send(400, {"ok": False, "error": {
            "type": type(exc).__name__,
            "message": str(exc)}})
    except Exception as exc:
        handler._error(exc)


def handle_providers_capabilities_probe_post(handler, runtime, providers_path, data) -> None:
    provider_id = data.get("provider_id")
    probes = data.get("probes")
    confirmed = data.get("confirm") is True
    try:
        report = _web_attr("probe_provider_capabilities", probe_provider_capabilities)(
            provider_id, probes, confirmed=confirmed, path=providers_path,
            diagnostics=getattr(runtime.client, "diagnostics", None))
        # Register only after checking the live configured identity.
        snapshot = _web_attr("fetch_provider_capabilities", fetch_provider_capabilities)(
            provider_id, path=providers_path,
            diagnostics=getattr(runtime.client, "diagnostics", None))
        report["applied_to_runtime"] = bool(
            snapshot.get("model") == report.get("model")
            and snapshot.get("provider_version") == report.get("provider_version")
            and snapshot.get("server_fingerprint") == report.get("server_fingerprint")
            and callable(getattr(runtime, "register_model_capability_report", None))
            and runtime.register_model_capability_report(report))
        handler._send(200, {"ok": True, "report": report})
    except ProviderConfigError as exc:
        handler._send(400, {"ok": False, "error": {
            "type": type(exc).__name__, "message": str(exc)}})
    except ProviderError as exc:
        handler._send(502, {"ok": False, "error": {
            "type": type(exc).__name__, "message": "capability probe unavailable"}})


def handle_providers_models_post(handler, runtime, providers_path, data) -> None:
    # §6.4 Stage B: save model for a provider.
    # Body: { "provider_id": "...", "model": "..." }
    try:
        body = data
        provider_id = (body.get("provider_id") or "").strip()
        model = (body.get("model") or "").strip()
        if not provider_id:
            raise ValueError("provider_id is required")
        if not model:
            raise ValueError("model is required")
        # Validate the provider exists in catalog
        entries, _active, _src, _present = _web_attr("load_provider_catalog", load_provider_catalog)(path=providers_path)
        known_ids = [entry.get("id") for entry in entries]
        if provider_id not in known_ids:
            handler._send(404, {"ok": False, "error": {
                "type": "ProviderNotFound",
                "message": "unknown provider id"}})
            return
        _web_attr("save_provider_model", save_provider_model)(provider_id, model, path=providers_path)
        # Return updated catalog
        entries, active_id, source_name, file_present = \
            _web_attr("load_provider_catalog", load_provider_catalog)(path=providers_path)
        active_entry = next(
            (entry for entry in entries
             if entry.get("id") == active_id), {})
        # Hot-swap to the new model immediately if this is the
        # active provider, so generation switches without restart.
        if provider_id == active_id:
            try:
                runtime.hot_swap_provider(
                    provider_id, model=model,
                    model_source="manual")
            except GenerationInProgress as exc:
                handler._send(409, {"ok": False, "error": {
                    "type": "GenerationInProgress",
                    "message": str(exc)}})
                return
        handler._send(200, {"ok": True, "providers": entries,
                            "active_provider": active_id,
                            "active_model": active_entry.get("model", ""),
                            "source_name": source_name,
                            "file_present": file_present})
    except (ValueError, ProviderConfigError) as exc:
        handler._send(400, {"ok": False, "error": {
            "type": type(exc).__name__,
            "message": str(exc)}})
    except Exception as exc:
        handler._error(exc)


def handle_providers_direct_post(handler, runtime, providers_path, data) -> None:
    # §6.4 Stage B+: direct connection to an arbitrary
    # OpenAI-compatible endpoint without a provider entry.
    # Body: { "base_url": "...", "model": "...",
    #          "api_key_env": "ENV_VAR_NAME" (optional),
    #          "reasoning": true/false (optional, auto-detected if omitted) }
    try:
        body = data
        base_url = (body.get("base_url") or "").strip()
        model = (body.get("model") or "").strip()
        api_key_env = body.get("api_key_env")
        if api_key_env is not None:
            api_key_env = str(api_key_env).strip() or None
        reasoning = body.get("reasoning")
        if reasoning is not None and not isinstance(reasoning, bool):
            raise ValueError("reasoning must be a boolean")
        if not base_url:
            raise ValueError("base_url is required")
        if not model:
            raise ValueError("model is required")
        provider_name, effective_model, model_source = \
            runtime.hot_swap_direct(base_url, model, api_key_env, reasoning)
        entries, active_id, source_name, file_present = \
            _web_attr("load_provider_catalog", load_provider_catalog)(path=providers_path)
        handler._send(200, {"ok": True, "providers": entries,
                            "active_provider": provider_name,
                            "active_model": effective_model,
                            "model_source": model_source,
                            "source_name": source_name,
                            "file_present": file_present})
    except GenerationInProgress as exc:
        handler._send(409, {"ok": False, "error": {
            "type": "GenerationInProgress",
            "message": str(exc)}})
    except (ValueError, ProviderConfigError) as exc:
        handler._send(400, {"ok": False, "error": {
            "type": type(exc).__name__,
            "message": str(exc)}})
    except Exception as exc:
        handler._error(exc)


def handle_profiles_post(handler, runtime, data) -> None:
    # Phase 6: Save or delete a custom runtime profile.
    # Body for save: { "name": "...", "profile": { ... } }
    # Body for delete: { "name": "...", "action": "delete" }
    try:
        body = data
        action = body.get("action", "save")
        name = (body.get("name") or "").strip()
        if not name:
            raise ValueError("profile name is required")
        profiles_path = str(Path(
            getattr(runtime, "profiles_path", None)
            or os.environ.get("NOVELFORGE_PROFILES_PATH", "data/runtime_profiles.json")
        ).expanduser().resolve())
        if action == "delete":
            _web_attr("delete_profile", delete_profile)(profiles_path, name)
            runtime.profiles = _web_attr("load_profiles", load_profiles)(profiles_path)
            if getattr(runtime, "profile_name", None) == name:
                fallback_name = "stable"
                runtime.profile_name = fallback_name
                runtime.profile = dict(runtime.profiles[fallback_name])
            handler._send(200, {"ok": True, "deleted": name})
        else:
            profile = body.get("profile")
            if not isinstance(profile, dict):
                raise ValueError("profile must be an object")
            saved = _web_attr("save_profile", save_profile)(profiles_path, name, profile)
            # Refresh runtime's profile cache
            runtime.profiles = _web_attr("load_profiles", load_profiles)(profiles_path)
            # Keep the runtime's active profile in sync after a save so
            # generation uses the updated parameters immediately (in
            # Direct mode the just-saved profile always becomes active).
            _sync_runtime_profile_after_save(runtime, name, saved)
            handler._send(200, {"ok": True, "profile": saved})
    except ProfileError as exc:
        handler._send(400, {"ok": False, "error": {
            "type": "ProfileError", "message": str(exc)}})
    except (ValueError, KeyError) as exc:
        handler._send(400, {"ok": False, "error": {
            "type": type(exc).__name__, "message": str(exc)}})
    except Exception as exc:
        handler._error(exc)
