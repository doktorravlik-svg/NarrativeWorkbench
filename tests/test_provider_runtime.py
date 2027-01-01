"""Provider factory and provider-neutral transport tests."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from novelforge_runtime.providers import (fetch_provider_models,
                                          load_provider_catalog,
                                          load_provider_config, create_provider,
                                          fetch_provider_capabilities,
                                          provider_server_fingerprint,
                                          ProviderConfigError)
from novelforge_runtime.koboldcpp_client import OpenAICompatibleClient, KoboldCPPClient
from novelforge_runtime.runtime import NovelForgeRuntime


class _Response:
    def __init__(self, payload): self.payload=payload
    def read(self): return self.payload
    def close(self): pass


class ProviderRuntimeTests(unittest.TestCase):
    def test_custom_kobold_provider_id_is_preserved_for_capability_binding(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "providers.json"
            path.write_text(json.dumps({"version": 1, "active": "kobold-local",
                "providers": {"kobold-local": {"type": "koboldcpp",
                    "base_url": "http://127.0.0.1:5001/v1", "model": "model-a"}}}),
                encoding="utf-8")
            client = create_provider(load_provider_config(path, environ={}))
        self.assertEqual(client.provider_name, "kobold-local")

    def test_optional_request_fields_require_verified_model_capability(self):
        client = OpenAICompatibleClient("http://127.0.0.1:1234/v1",
                                        provider_name="lmstudio")
        profile = {
            "max_tokens": 64,
            "tools": [{"type": "function", "function": {"name": "probe"}}],
            "tool_choice": "auto",
            "response_format": {"type": "json_object"},
        }
        response = _Response(json.dumps({"choices": [{"message": {"content": "ok"}}]}).encode())
        with patch("urllib.request.urlopen", return_value=response) as opened:
            client.chat([], "model-a", profile)
        sent = json.loads(opened.call_args.args[0].data.decode())
        self.assertNotIn("tools", sent)
        self.assertNotIn("tool_choice", sent)
        self.assertNotIn("response_format", sent)

        client.model_capabilities = {
            "tool_calls": "supported", "structured_output": "supported"}
        response = _Response(json.dumps({"choices": [{"message": {"content": "ok"}}]}).encode())
        with patch("urllib.request.urlopen", return_value=response) as opened:
            client.chat([], "model-a", profile)
        sent = json.loads(opened.call_args.args[0].data.decode())
        self.assertEqual(sent["tools"], profile["tools"])
        self.assertEqual(sent["tool_choice"], "auto")
        self.assertEqual(sent["response_format"], profile["response_format"])

        defaults_client = OpenAICompatibleClient(
            "http://127.0.0.1:1234/v1", provider_name="lmstudio",
            respect_model_defaults=True)
        defaults_client.model_capabilities = {
            "tool_calls": "supported", "structured_output": "supported"}
        response = _Response(json.dumps({"choices": [{"message": {"content": "ok"}}]}).encode())
        with patch("urllib.request.urlopen", return_value=response) as opened:
            defaults_client.chat([], "model-a", {
                "temperature": 0.8, "max_tokens": 32,
                "tools": profile["tools"], "response_format": profile["response_format"]})
        sent = json.loads(opened.call_args.args[0].data.decode())
        self.assertEqual(sent["max_tokens"], 32)
        self.assertEqual(sent["tools"], profile["tools"])
        self.assertEqual(sent["response_format"], profile["response_format"])
        self.assertNotIn("temperature", sent)

    def test_provider_server_fingerprint_excludes_credentials_and_query(self):
        first = provider_server_fingerprint(
            "https://user:secret@example.test:8443/v1?token=one",
            "/chat/completions", "openai_compatible")
        second = provider_server_fingerprint(
            "https://other:secret2@example.test:8443/v1?token=two",
            "/chat/completions", "openai_compatible")
        changed = provider_server_fingerprint(
            "https://example.test:8443/other",
            "/chat/completions", "openai_compatible")
        self.assertEqual(first, second)
        self.assertNotEqual(first, changed)
        self.assertEqual(len(first), 24)
        localhost = provider_server_fingerprint(
            "http://localhost:1234/v1", "/chat/completions", "openai_compatible")
        loopback = provider_server_fingerprint(
            "http://127.0.0.1:1234/v1", "/chat/completions", "openai_compatible")
        self.assertEqual(localhost, loopback)

    def test_runtime_accepts_only_matching_capability_report_and_hot_swap_clears_it(self):
        client = OpenAICompatibleClient("http://127.0.0.1:1234/v1",
                                        provider_name="lmstudio")
        runtime = NovelForgeRuntime(object(), client, "", "model-a")
        report = {
            "provider_id": "lmstudio", "provider_type": "openai_compatible",
            "model": "model-a", "provider_version": None,
            "server_fingerprint": provider_server_fingerprint(
                client.base_url, client.chat_path, "openai_compatible"),
            "results": {"tool_calls": {"status": "supported", "evidence": "valid_tool_call"}},
        }
        self.assertTrue(runtime.register_model_capability_report(report))
        self.assertEqual(client.model_capabilities["tool_calls"], "supported")
        stale = dict(report, model="model-b")
        self.assertFalse(runtime.register_model_capability_report(stale))
        replacement = OpenAICompatibleClient("http://127.0.0.1:9000/v1",
                                             provider_name="direct", direct_mode=True)
        with patch("novelforge_runtime.runtime.create_direct_provider",
                   return_value=(replacement, "model-b")):
            runtime.hot_swap_direct("http://127.0.0.1:9000/v1", "model-b", reasoning=False)
        self.assertIsNone(runtime.current_model_capability_report())
        self.assertEqual(replacement.model_capabilities, {})

    def test_runtime_rejects_unversioned_report_when_server_version_is_observed(self):
        client = OpenAICompatibleClient("http://127.0.0.1:1234/v1",
                                        provider_name="koboldcpp")
        client.version_info = lambda: {"available": True, "version": "1.126.2"}
        runtime = NovelForgeRuntime(object(), client, "", "model-a")
        report = {
            "provider_id": "koboldcpp", "provider_type": "koboldcpp",
            "model": "model-a", "provider_version": None,
            "server_fingerprint": provider_server_fingerprint(
                client.base_url, client.chat_path, "koboldcpp"),
            "results": {"tool_calls": {"status": "supported"}},
        }
        self.assertFalse(runtime.register_model_capability_report(report))
        self.assertIsNone(runtime.current_model_capability_report())

    def test_runtime_invalidates_capabilities_when_native_server_version_changes(self):
        client = OpenAICompatibleClient("http://127.0.0.1:1234/v1",
                                        provider_name="koboldcpp")
        client.version_info = lambda: {"available": True, "version": "1.126.2"}
        runtime = NovelForgeRuntime(object(), client, "", "model-a")
        report = {
            "provider_id": "koboldcpp", "provider_type": "koboldcpp",
            "model": "model-a", "provider_version": "1.126.2",
            "server_fingerprint": provider_server_fingerprint(
                client.base_url, client.chat_path, "koboldcpp"),
            "results": {"tool_calls": {"status": "supported"}},
        }
        self.assertTrue(runtime.register_model_capability_report(report))
        client.version_info = lambda: {"available": True, "version": "1.127.0"}
        self.assertIsNone(runtime.current_model_capability_report())
        self.assertEqual(client.model_capabilities, {})

    def test_lm_studio_model_defaults_mode_omits_sampler_overrides(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"providers.json"
            path.write_text(json.dumps({"version":1,"active":"lmstudio","providers":{
                "lmstudio":{"type":"openai_compatible","base_url":"http://127.0.0.1:1234/v1",
                    "model":"local-model","sampling_mode":"model_defaults"}}}),encoding="utf-8")
            cfg=load_provider_config(path,environ={})
            client=create_provider(cfg)
        self.assertTrue(client.respect_model_defaults)
        response=_Response(json.dumps({"choices":[{"message":{"content":"ok"}}]}).encode())
        profile={"temperature":0.75,"top_p":0.9,"top_k":64,"min_p":0.06,
                 "rep_pen":1.1,"repetition_penalty":1.1,"reasoning_effort":"low",
                 "max_tokens":2048,"stop":["END"],"seed":42}
        with patch("urllib.request.urlopen",return_value=response) as opened:
            self.assertEqual(client.chat([{"role":"user","content":"write"}],
                                         "local-model",profile), "ok")
        sent=json.loads(opened.call_args.args[0].data.decode())
        self.assertEqual(sent["max_tokens"],2048)
        self.assertEqual(sent["stop"],["END"])
        self.assertEqual(sent["seed"],42)
        for key in ("temperature","top_p","top_k","min_p","rep_pen",
                    "repetition_penalty","reasoning_effort"):
            self.assertNotIn(key,sent)

    def test_model_defaults_mode_applies_only_explicit_provider_overrides(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"providers.json"
            path.write_text(json.dumps({"version":1,"active":"lmstudio","providers":{
                "lmstudio":{"type":"openai_compatible","base_url":"http://127.0.0.1:1234/v1",
                    "model":"local-model","sampling_mode":"model_defaults",
                    "sampling_overrides":{"temperature":0.35,"reasoning_effort":"low"}}}}),
                encoding="utf-8")
            cfg=load_provider_config(path,environ={})
            client=create_provider(cfg)
        response=_Response(json.dumps({"choices":[{"message":{"content":"ok"}}]}).encode())
        with patch("urllib.request.urlopen",return_value=response) as opened:
            client.chat([], "local-model", {"temperature":0.9,"top_p":0.8,"max_tokens":512})
        sent=json.loads(opened.call_args.args[0].data.decode())
        self.assertEqual(sent["temperature"],0.35)
        self.assertEqual(sent["reasoning_effort"],"low")
        self.assertEqual(sent["max_tokens"],512)
        self.assertNotIn("top_p",sent)

    def test_koboldcpp_explicit_sampling_overrides_win_over_profile(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"providers.json"
            path.write_text(json.dumps({"version":1,"active":"koboldcpp","providers":{
                "koboldcpp":{"type":"koboldcpp","base_url":"http://127.0.0.1:5001/v1",
                    "model":"local-model","sampling_overrides":{"temperature":0.2,"top_k":48}}}}),
                encoding="utf-8")
            client=create_provider(load_provider_config(path,environ={}))
        response=_Response(json.dumps({"choices":[{"message":{"content":"ok"}}]}).encode())
        with patch("urllib.request.urlopen",return_value=response) as opened:
            client.chat([], "local-model", {"temperature":0.9,"top_k":20,"max_tokens":256})
        sent=json.loads(opened.call_args.args[0].data.decode())
        self.assertEqual(sent["temperature"],0.2)
        self.assertEqual(sent["top_k"],48)
        self.assertEqual(sent["max_tokens"],256)

    def test_sampling_overrides_reject_unknown_and_transport_incompatible_fields(self):
        for overrides, native in (({"unknown_parameter":1},False), ({"top_k":40},False)):
            with self.subTest(overrides=overrides), tempfile.TemporaryDirectory() as tmp:
                path=Path(tmp)/"providers.json"
                path.write_text(json.dumps({"version":1,"active":"provider","providers":{
                    "provider":{"type":"openai_compatible","base_url":"http://127.0.0.1:1234/v1",
                        "model":"local-model","native_parameters":native,
                        "sampling_overrides":overrides}}}),encoding="utf-8")
                with self.assertRaises(ProviderConfigError):
                    load_provider_config(path,environ={})

    def test_sampling_overrides_validate_types_and_finite_numbers(self):
        invalid_values=({"temperature":"hot"},{"temperature":float("nan")},
                        {"ignore_eos":1},{"reasoning_effort":"ultra"})
        for overrides in invalid_values:
            with self.subTest(overrides=overrides), tempfile.TemporaryDirectory() as tmp:
                path=Path(tmp)/"providers.json"
                path.write_text(json.dumps({"version":1,"active":"koboldcpp","providers":{
                    "koboldcpp":{"type":"koboldcpp","base_url":"http://127.0.0.1:5001/v1",
                        "model":"local-model","sampling_overrides":overrides}}}),encoding="utf-8")
                with self.assertRaises(ProviderConfigError):
                    load_provider_config(path,environ={})

    def test_capability_snapshot_separates_client_server_and_model_evidence(self):
        class _CapabilityClient:
            provider_name = "koboldcpp"
            def health(self):
                return {"ok": True, "models": [{"id": "local-model"}]}
            def version_info(self):
                return {"available": True, "version": "1.126.2",
                        "capabilities": {"vision": True, "audio": False},
                        "max_context_length": 65536}
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"providers.json"
            path.write_text(json.dumps({"version":1,"active":"koboldcpp","providers":{
                "koboldcpp":{"type":"koboldcpp","base_url":"http://127.0.0.1:5001/v1",
                    "model":"local-model"}}}),encoding="utf-8")
            with patch("novelforge_runtime.providers.create_provider",
                       return_value=_CapabilityClient()):
                snapshot=fetch_provider_capabilities("koboldcpp",path=path,environ={})
        self.assertEqual(snapshot["schema_version"],1)
        self.assertEqual(snapshot["transport"]["id"],"koboldcpp_chat_completions")
        self.assertEqual(snapshot["transport"]["endpoint_path"],"/v1/chat/completions")
        self.assertTrue(snapshot["available"])
        self.assertEqual(snapshot["provider_version"],"1.126.2")
        self.assertEqual(snapshot["capabilities"]["streaming"]["client"],"supported")
        self.assertEqual(snapshot["capabilities"]["streaming"]["server"],"unknown")
        self.assertEqual(snapshot["capabilities"]["tool_calls"]["model"],"unknown")
        self.assertEqual(snapshot["capabilities"]["vision"]["server"],"supported")
        self.assertEqual(snapshot["capabilities"]["vision"]["evidence"],
                         ["koboldcpp_version_endpoint"])
        self.assertEqual(snapshot["capabilities"]["audio"]["server"],"unsupported")
        self.assertEqual(snapshot["limits"]["observed"]["context_tokens"],65536)
        self.assertEqual(snapshot["capabilities"]["context_discovery"]["server"],"supported")
        self.assertNotIn("base_url",snapshot)
        self.assertNotIn("api_key",snapshot)

    def test_capability_snapshot_uses_config_declarations_without_claiming_model_support(self):
        class _CapabilityClient:
            provider_name = "vllm"
            def health(self):
                return {"ok": True, "models": [{"id": "model"}]}
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"providers.json"
            path.write_text(json.dumps({"version":1,"active":"vllm","providers":{
                "vllm":{"type":"openai_compatible","base_url":"http://127.0.0.1:8000/v1",
                    "model":"model","capabilities":{"tool_calls":True,"structured_output":False},
                    "limit":{"context_tokens":32768}}}}),encoding="utf-8")
            with patch("novelforge_runtime.providers.create_provider",
                       return_value=_CapabilityClient()):
                snapshot=fetch_provider_capabilities("vllm",path=path,environ={})
        self.assertEqual(snapshot["capabilities"]["tool_calls"]["server"],"supported")
        self.assertEqual(snapshot["capabilities"]["tool_calls"]["evidence"],["provider_config"])
        self.assertEqual(snapshot["capabilities"]["tool_calls"]["model"],"unknown")
        self.assertEqual(snapshot["capabilities"]["structured_output"]["server"],"unsupported")
        self.assertEqual(snapshot["limits"]["configured"]["context_tokens"],32768)

    def test_capability_snapshot_keeps_unavailable_features_unknown(self):
        class _CapabilityClient:
            provider_name = "llamacpp"
            def health(self):
                return {"ok": False, "error": "private endpoint detail"}
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"providers.json"
            path.write_text(json.dumps({"version":1,"active":"llamacpp","providers":{
                "llamacpp":{"type":"openai_compatible","base_url":"http://127.0.0.1:8080/v1",
                    "model":"model"}}}),encoding="utf-8")
            with patch("novelforge_runtime.providers.create_provider",
                       return_value=_CapabilityClient()):
                snapshot=fetch_provider_capabilities("llamacpp",path=path,environ={})
        self.assertFalse(snapshot["available"])
        self.assertEqual(snapshot["health_error_type"],"models_endpoint_unavailable")
        self.assertEqual(snapshot["capabilities"]["model_listing"]["server"],"unknown")
        self.assertEqual(snapshot["capabilities"]["tool_calls"]["server"],"unknown")

    def test_declared_capabilities_reject_unknown_keys_and_non_boolean_values(self):
        for capabilities in ({"tool_callz":True},{"vision":"yes"}):
            with self.subTest(capabilities=capabilities), tempfile.TemporaryDirectory() as tmp:
                path=Path(tmp)/"providers.json"
                path.write_text(json.dumps({"version":1,"active":"vllm","providers":{
                    "vllm":{"type":"openai_compatible","base_url":"http://127.0.0.1:8000/v1",
                        "model":"model","capabilities":capabilities}}}),encoding="utf-8")
                with self.assertRaises(ProviderConfigError):
                    load_provider_config(path,environ={})

    def test_provider_sampling_mode_rejects_unknown_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"providers.json"
            path.write_text(json.dumps({"version":1,"active":"lmstudio","providers":{
                "lmstudio":{"type":"openai_compatible","base_url":"http://127.0.0.1:1234/v1",
                    "model":"local-model","sampling_mode":"guess"}}}),encoding="utf-8")
            with self.assertRaises(ProviderConfigError):
                load_provider_config(path,environ={})

    def test_openai_compatible_request_auth_and_standard_payload(self):
        payload=json.dumps({"choices":[{"message":{"content":"ok"}}]}).encode()
        client=OpenAICompatibleClient("https://api.example/v1",provider_name="example",api_key="secret")
        with patch("urllib.request.urlopen",return_value=_Response(payload)) as opened:
            self.assertEqual(client.chat([], "model", {"temperature":0.7,"top_k":40,"max_tokens":200}),"ok")
        request=opened.call_args.args[0]
        sent=json.loads(request.data.decode())
        self.assertEqual(request.get_header("Authorization"),"Bearer secret")
        self.assertEqual(sent["temperature"],0.7)
        self.assertEqual(sent["max_tokens"],200)
        self.assertNotIn("top_k",sent)

    def test_environment_secret_is_not_saved_to_provider_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"providers.json"
            path.write_text(json.dumps({"version":1,"active":"openrouter","providers":{
                "openrouter":{"type":"openai_compatible","base_url":"https://openrouter.ai/api/v1",
                    "model":"vendor/model","api_key_env":"OPENROUTER_API_KEY"}}}),encoding="utf-8")
            cfg=load_provider_config(path,environ={"OPENROUTER_API_KEY":"secret"})
            self.assertEqual(cfg["api_key"],"secret")
            self.assertNotIn("secret",path.read_text(encoding="utf-8"))
            self.assertIsInstance(create_provider(cfg),OpenAICompatibleClient)

    def test_legacy_koboldcpp_is_default_and_preserves_native_options(self):
        cfg=load_provider_config(environ={})
        provider=create_provider(cfg)
        self.assertIsInstance(provider,KoboldCPPClient)
        self.assertTrue(provider.native_parameters)

    def test_koboldcpp_version_endpoint_reports_version_and_capabilities(self):
        payload=json.dumps({"version":"1.126","llm":True,"vision":False,"jinja":True,
                            "mcp":False,"parallelrequests":2,"ignored_secret":"never expose"}).encode()
        client=KoboldCPPClient("http://127.0.0.1:5001/v1",
                              api_key="secret", extra_headers={"X-Client": "NarrativeWorkbench"})
        with patch("urllib.request.urlopen",return_value=_Response(payload)) as opened:
            info=client.version_info()
            cached=client.version_info()
        self.assertEqual(info["version"],"1.126")
        self.assertEqual(info["capabilities"],{"llm":True,"vision":False,"jinja":True,"mcp":False})
        self.assertEqual(info["parallelrequests"],2)
        self.assertNotIn("ignored_secret",info)
        self.assertEqual(cached,info)
        self.assertEqual(opened.call_count,2)
        version_request = opened.call_args_list[0].args[0]
        context_request = opened.call_args_list[1].args[0]
        self.assertEqual(version_request.full_url,"http://127.0.0.1:5001/api/extra/version")
        self.assertEqual(context_request.full_url,"http://127.0.0.1:5001/api/extra/true_max_context_length")
        for request in (version_request, context_request):
            self.assertEqual(request.get_header("Authorization"), "Bearer secret")
            self.assertEqual(request.get_header("X-client"), "NarrativeWorkbench")

    def test_koboldcpp_provider_factory_preserves_environment_auth(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"providers.json"
            path.write_text(json.dumps({"version":1,"active":"koboldcpp","providers":{
                "koboldcpp":{"type":"koboldcpp","base_url":"http://127.0.0.1:5001/v1",
                    "model":"local-model","api_key_env":"KOBOLDCPP_API_KEY",
                    "headers":{"X-Client":"NarrativeWorkbench"}}}}),encoding="utf-8")
            cfg=load_provider_config(path,environ={"KOBOLDCPP_API_KEY":"secret"})
            provider=create_provider(cfg)
        self.assertIsInstance(provider,KoboldCPPClient)
        self.assertEqual(provider.api_key,"secret")
        self.assertEqual(provider.extra_headers,{"X-Client":"NarrativeWorkbench"})

    def test_koboldcpp_version_failure_is_nonfatal_and_sanitized(self):
        client=KoboldCPPClient("http://127.0.0.1:5001/v1")
        with patch("urllib.request.urlopen",side_effect=OSError("sensitive endpoint detail")):
            info=client.version_info()
        self.assertEqual(info,{"available":False,"error_type":"OSError"})

    def test_koboldcpp_cancel_posts_server_abort_with_genkey(self):
        client=KoboldCPPClient("http://127.0.0.1:5001/v1",
                              api_key="secret", extra_headers={"X-Client": "NarrativeWorkbench"})
        with patch("urllib.request.urlopen") as opened:
            client.cancel("req-1")
        self.assertTrue(opened.called)
        req=opened.call_args.args[0]
        self.assertEqual(req.full_url,"http://127.0.0.1:5001/api/extra/abort")
        self.assertEqual(json.loads(req.data.decode()),{"genkey":"req-1"})
        self.assertEqual(req.get_header("Authorization"), "Bearer secret")
        self.assertEqual(req.get_header("X-client"), "NarrativeWorkbench")

    def test_unknown_provider_fails_closed(self):
        with self.assertRaises(ProviderConfigError):
            load_provider_config(selected="missing",environ={})

    def _catalog_fixture(self, tmp, extra=None):
        path=Path(tmp)/"providers.json"
        providers={
            "openrouter":{"type":"openai_compatible",
                "base_url":"https://user:pass@openrouter.ai/api/v1?token=zzz",
                "model":"vendor/model","api_key_env":"OPENROUTER_API_KEY",
                "api_key":"SHOULD-NEVER-APPEAR",
                "headers":{"Authorization":"Bearer SHOULD-NEVER-APPEAR"},
                "limit":{"context_tokens":128000,"max_output_tokens":16384,
                         "evil":"SHOULD-NEVER-APPEAR"},
                "reasoning":True},
            "koboldcpp":{"type":"koboldcpp",
                "base_url":"http://127.0.0.1:5001/v1","model":"local-7b"}}
        if extra:
            providers.update(extra)
        path.write_text(json.dumps({"version":1,"active":"openrouter",
            "providers":providers}),encoding="utf-8")
        return path

    def test_catalog_projection_never_leaks_secrets(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=self._catalog_fixture(tmp)
            entries, active, source, present = load_provider_catalog(
                path, environ={})
            self.assertTrue(present)
            self.assertEqual(source,"providers.json")
            self.assertEqual(active,"openrouter")
            blob=json.dumps(entries)
            self.assertNotIn("SHOULD-NEVER-APPEAR",blob)
            self.assertNotIn("user:pass",blob)
            self.assertNotIn("token=zzz",blob)
            self.assertNotIn('"api_key":',blob)
            by_id={entry["id"]:entry for entry in entries}
            self.assertTrue(by_id["openrouter"]["active"])
            self.assertTrue(by_id["openrouter"]["api_key_env_set"])
            self.assertEqual(by_id["openrouter"]["base_url"],
                             "https://openrouter.ai")
            self.assertEqual(by_id["openrouter"]["limit"],
                             {"context_tokens":128000,
                              "max_output_tokens":16384})
            self.assertTrue(by_id["openrouter"]["reasoning"])

    def test_catalog_falls_back_to_shipped_templates(self):
        entries, active, source, present = load_provider_catalog(
            Path("data/providers.example.json"), environ={})
        self.assertTrue(present)
        self.assertEqual(source,"providers.example.json")
        ids={entry["id"] for entry in entries}
        self.assertIn("koboldcpp",ids)
        self.assertIn("openrouter",ids)
        self.assertEqual(active,"koboldcpp")
        blob=json.dumps(entries)
        self.assertNotIn("OPENROUTER_API_KEY",blob)

    def test_catalog_builtin_when_no_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing=Path(tmp)/"absent.json"
            entries, active, source, present = load_provider_catalog(
                missing, environ={})
            self.assertFalse(present)
            self.assertEqual(source,"builtin")
            self.assertEqual(active,"koboldcpp")
            self.assertEqual(len(entries),1)
            self.assertEqual(entries[0]["id"],"koboldcpp")
            self.assertFalse(entries[0]["configured"])
            self.assertTrue(entries[0]["native_parameters"])

    def test_fetch_provider_models_returns_sanitized_ids(self):
        class _CmResponse(_Response):
            def __enter__(self):
                return self
            def __exit__(self, *exc):
                return False
            @property
            def status(self):
                return 200
        with tempfile.TemporaryDirectory() as tmp:
            path=self._catalog_fixture(tmp)
            payload=json.dumps({"data":[
                {"id":"vendor/model"},{"id":"vendor/model"},
                {"id":"  other-model  "},{"id":""},{"nope":1},
                {"id":123}]}).encode()
            with patch("urllib.request.urlopen",
                       return_value=_CmResponse(payload)) as opened:
                fetched=fetch_provider_models(
                    "openrouter",path=path,
                    environ={"OPENROUTER_API_KEY":"secret"})
            self.assertEqual(fetched["provider_id"],"openrouter")
            self.assertEqual(fetched["configured_model"],"vendor/model")
            self.assertEqual(fetched["models_path"],"/models")
            self.assertEqual(fetched["models"],["vendor/model","other-model"])
            self.assertFalse(fetched["truncated"])
            request=opened.call_args.args[0]
            self.assertEqual(request.full_url,
                             "https://user:pass@openrouter.ai/api/v1?token=zzz/models")
            self.assertEqual(request.get_header("Authorization"),
                             "Bearer secret")


    def test_fetch_provider_models_exposes_native_loaded_models(self):
        class _HealthyClient:
            def health(self):
                return {"ok": True,
                        "models": [{"id": "disk-model"}, {"id": "vram-model"}],
                        "loaded_models": ["vram-model"]}
        with tempfile.TemporaryDirectory() as tmp:
            path = self._catalog_fixture(tmp)
            with patch("novelforge_runtime.providers.create_provider",
                       return_value=_HealthyClient()):
                fetched = fetch_provider_models("openrouter", path=path, environ={})
        self.assertEqual(fetched["loaded_models"], ["vram-model"])

    def test_lmstudio_native_probe_never_calls_ollama_api_ps(self):
        client = OpenAICompatibleClient(
            "http://127.0.0.1:1234/v1", provider_name="lmstudio")
        responses = {
            "http://127.0.0.1:1234/api/v0/models": {
                "models": [
                    {"id": "disk-model", "state": "not-loaded"},
                    {"id": "vram-model-v0", "state": "loaded"},
                ]
            },
            "http://127.0.0.1:1234/api/v1/models": {
                "models": [
                    {"key": "vram-model-v1", "loaded_instances": [{"id": "instance"}]},
                    {"key": "cold-model", "loaded_instances": []},
                ]
            },
        }
        calls = []
        def get_json(url, timeout):
            calls.append(url)
            return responses[url]
        with patch.object(client, "_get_json", side_effect=get_json):
            loaded = client._loaded_model_ids_from_native_status()
        self.assertEqual(loaded, ["vram-model-v0", "vram-model-v1"])
        self.assertEqual(calls, list(responses))
        self.assertNotIn("http://127.0.0.1:1234/api/ps", calls)

    def test_ollama_native_probe_only_calls_api_ps(self):
        client = OpenAICompatibleClient(
            "http://127.0.0.1:11434/v1", provider_name="ollama")
        calls = []
        def get_json(url, timeout):
            calls.append(url)
            if url.endswith("/api/ps"):
                return {"models": [{"name": "llama3.2:latest"}]}
            raise AssertionError("Ollama must not call LM Studio endpoints")
        with patch.object(client, "_get_json", side_effect=get_json):
            loaded = client._loaded_model_ids_from_native_status()
        self.assertEqual(loaded, ["llama3.2:latest"])
        self.assertEqual(calls, ["http://127.0.0.1:11434/api/ps"])

    def test_lmstudio_provider_name_selects_native_probe_on_nondefault_port(self):
        client = OpenAICompatibleClient(
            "http://127.0.0.1:1235/v1", provider_name="lmstudio")
        calls = []
        def get_json(url, timeout):
            calls.append(url)
            if url.endswith("/api/v0/models"):
                return {"models": [{"id": "active-model", "state": "loaded"}]}
            return {"models": []}
        with patch.object(client, "_get_json", side_effect=get_json):
            loaded = client._loaded_model_ids_from_native_status()
        self.assertEqual(loaded, ["active-model"])
        self.assertTrue(all("/api/ps" not in url for url in calls))

    def test_health_exposes_loaded_models(self):
        class _HealthResponse(_Response):
            def __enter__(self):
                return self
            def __exit__(self, *exc):
                return False
            @property
            def status(self):
                return 200
        client = OpenAICompatibleClient(
            "http://127.0.0.1:1234/v1", provider_name="lmstudio")
        payload = json.dumps({"data": [{"id": "disk-model"}, {"id": "vram-model"}]}).encode()
        with patch("urllib.request.urlopen", return_value=_HealthResponse(payload)), \
             patch.object(client, "_loaded_model_ids_from_native_status",
                          return_value=["vram-model"]):
            health = client.health()
        self.assertTrue(health["ok"])
        self.assertEqual(health["loaded_models"], ["vram-model"])


if __name__ == "__main__":
    unittest.main()
