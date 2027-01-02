# NovelForge model providers

NovelForge Runtime uses a provider-neutral contract: a provider implements
`chat(messages, model, profile, stream, on_update, cancel_event, request_uid)`,
`health()`, and `cancel(request_uid)`. Runtime, Context Manager, Candidates,
and future Agent Roles consume this contract rather than a KoboldCPP-specific API.

## Durable provider artifact identity (optional strict pin metadata)

A durable memory task pins provider id/type, model id and the non-secret provider
configuration fingerprint. Operators can additionally configure
`model_artifact_sha256` for the primary model file and an ordered JSON array
`auxiliary_artifact_sha256s` for auxiliary files such as KoboldCPP `--ple` or
`--shard` artifacts. Supply locally computed 64-character SHA-256 hex digests.

These digests are operator-supplied metadata. NovelForge does not currently
discover the server's loaded file paths or hash files on the provider host.
The auxiliary list is order-sensitive. Invalid digests fail configuration
loading. Digests enter the durable pin fingerprint only when supplied, so
legacy configurations retain their previous fingerprint and existing outbox
tasks remain compatible. A changed digest causes a strict-pinned task to fail
closed. This is a reproducibility signal, not proof that a remote provider
actually loaded the claimed bytes.

## Built-in transports

- **KoboldCPP** — preserved as the default and backward-compatible client, including its additional sampling controls.
- **OpenAI-compatible Chat Completions** — supports compatible endpoints such as OpenAI, OpenRouter, LM Studio, llama.cpp server, vLLM, and Ollama's OpenAI-compatible endpoint. Other compatible hosts can be added by editing `data/providers.json`.

Provider configuration example: copy `data/providers.example.json` to `data/providers.json`, then set `NOVELFORGE_PROVIDER` to the chosen provider id. The Windows launcher has an **Edit model providers** menu item.

Example environment setup (PowerShell or Windows user environment; do not put secrets in JSON or BAT files):

- `OPENAI_API_KEY` for the OpenAI entry.
- `OPENROUTER_API_KEY` for the OpenRouter entry.

For other compatible services, set `base_url`, `model`, and optionally `api_key_env`, `headers`, `chat_path`, and `models_path`. Provider JSON contains only the name of the secret environment variable, never the secret itself.

#### LM Studio 0.4.32+ model-provided sampling defaults

The shipped `lmstudio` entry opts into `"sampling_mode": "model_defaults"`. This is important for LM Studio 0.4.32+, which can apply model-provided sampling defaults for GGUF models: the Runtime must not blindly override those values with its generic `temperature`, `top_p`, `top_k`, repetition or reasoning defaults. In this mode, NovelForge omits sampler and reasoning values from the active profile, while retaining the explicit `max_tokens` output cap and optional `stop` / `seed` constraints. An optional `sampling_overrides` object is the explicit highest-precedence provider-level override layer; it can selectively override model defaults without re-enabling every generic profile value. For example, `"sampling_overrides": {"temperature": 0.35, "reasoning_effort": "low"}` sends only those two configured overrides. Common OpenAI-compatible fields are accepted by default; provider-native fields such as `top_k` and `min_p` require `native_parameters: true`. Invalid keys, types and non-finite numbers fail config loading. Set `"sampling_mode": "profile"` to restore traditional profile-driven behavior; explicit provider overrides still take precedence. The default for providers that omit this setting remains `profile`, preserving backward compatibility.

LM Studio 0.4.32 Build 1 also adds DeepSeek V4.1 reasoning/tool-call parsing and NemoChonk tool-use template recognition; Build 2 improves Hugging Face download recovery and Muse Glimmer parsing; Build 3 improves LM Link resilience. Runtime continues using the OpenAI-compatible Chat Completions transport; it does not need LM Studio's stateful `/api/v1/chat` endpoint for NovelForge's stateless full-history contract.

### Provider Capability Layer (read-only evidence snapshot)

The Runtime exposes `GET /api/providers/capabilities?provider_id=lmstudio`. This performs only provider health/model-list and supported native status probes; it never sends a generation prompt. The response is versioned (`schema_version: 1`) and separates:

- `client`: what NovelForge's selected transport implements (for example, its Chat Completions SSE reader and cancellation path).
- `server`: what the server endpoint advertises or what the operator explicitly declared in provider config.
- `model`: model-specific behavior, which remains `unknown` until a model-specific behavioral test establishes it.
- `evidence`: provenance such as `runtime_transport`, `models_endpoint`, `koboldcpp_version_endpoint`, or `provider_config`.

Each layer uses `supported`, `unsupported`, or `unknown`. An unavailable optional probe does not mean a feature is unsupported. In particular, Chat Completions model listing does not prove tool-call or JSON-schema generation works for the selected model.

Optional provider config may declare server/API capability hints:

```json
"capabilities": {
  "tool_calls": true,
  "structured_output": true
}
```

Allowed keys are `chat_completions`, `streaming`, `cancellation`, `model_listing`, `tool_calls`, `structured_output`, `reasoning`, `vision`, `embeddings`, `audio`, `transcription`, `text_to_speech`, `image_generation`, `websearch`, `mcp`, and `context_discovery`. Values must be booleans. These are labelled `provider_config` evidence, not runtime verification, and never override stronger native endpoint evidence. The shipped LM Studio example declares tool-call and structured-output API support based on LM Studio's documented Chat Completions support; actual model capability remains unknown until tested.

Context limits are also separated: `limits.configured` contains operator-supplied limits, while `limits.observed` contains values returned by a live native context endpoint. No context length is guessed from a model name or provider version.

### Model Capability Probe (explicit behavioral verification)

The endpoint POST /api/providers/capabilities/probe runs an opt-in behavioral probe for the provider's configured model. It requires JSON:
```json
{"provider_id":"lmstudio","probes":["tool_calls","structured_output"],"confirm":true}
```

- The endpoint is never called by startup, health checks, catalog refresh or GET /api/providers/capabilities.
- Only tool_calls and structured_output are currently probed. Each request is non-streaming, capped at 64 output tokens, uses a bounded timeout and a small fixed payload.
- Tool calling is tested with one inert synthetic function. NovelForge inspects the returned function name and exact JSON arguments; it never executes the function.
- Structured output is supported only when the response parses and exactly matches the small strict JSON schema.
- Reports include provider id/type, exact configured model id, server version when available (currently KoboldCPP native version), probe timestamp and per-feature evidence. Errors do not include raw server response bodies or credentials.
- Results are transient API responses and sanitized diagnostics events; they are not stored in a second database. A future persisted report must use the canonical storage contract and include model/server identity.
- A malformed or non-conforming response is unsupported; transport errors and inconclusive responses remain unknown. Provider-level API declarations do not substitute for model-level probe evidence.

### Capability-aware requests and Settings UI

Stage 3 connects behavioral probe results to the active Runtime and provider Settings:

- Every capability snapshot/probe carries a short SHA-256 endpoint fingerprint derived from provider type, normalized endpoint host/path and chat path. Credentials, query strings and fragments are excluded; the fingerprint is not a URL and cannot be used to reconstruct the endpoint.
- Runtime accepts a behavioral report only when provider id (including custom KoboldCPP ids), exact model id and endpoint fingerprint match the live client. If a native provider version is available, it must match too; Runtime revalidates this identity before each generation and clears stale gates after a server upgrade.
- Capability reports remain in process memory only. Provider/model Hot Swap clears the report and the new client starts with no verified optional capabilities. Switching back to a model requires a new probe.
- GET /api/providers/capabilities merges model-level evidence only when the in-memory report still matches the current provider, model, server version and endpoint fingerprint.
- The Settings → Connection panel displays client/server/model evidence separately and shows the exact model/server version. The Test model action requires an additional browser confirmation and runs the two short Stage 2 probes. It is never triggered by startup or a model-list refresh.
- Optional request fields are filtered at the transport boundary: tool/function fields are forwarded only when tool_calls is supported; response_format is forwarded only when structured_output is supported. Both unsupported and unknown omit those optional fields. Existing normal prose generation and sampling profiles are unchanged.
- The UI explicitly asks the user to Apply a newly typed model before viewing/probing capabilities. Direct ad-hoc connections are labelled unprobed; behavioral probing for Direct mode is not yet exposed.

### Durable Memory Provider Pinning (Schema 0.1.24)

Durable memory extraction tasks pin provider id/type, exact model id and a
SHA-256 fingerprint of non-secret endpoint and generation settings at enqueue.
The inference subprocess resolves only that provider id through the shared
Provider Factory. A changed endpoint, model or relevant generation setting
fails closed with a provider-pin mismatch; it never silently falls back to the
current active provider. API keys, private header values, URL userinfo, query
strings and fragments are excluded from the fingerprint. Legacy pre-pin tasks
are marked `legacy_unpinned` and require deliberate replay/re-enqueue.

### Runner operations

The SillyTavern bridge exposes local routes:
- GET `/memory-runner/status`
- POST `/memory-runner/enable`
- POST `/memory-runner/disable`

Disable prevents new queue claims but allows a currently leased inference to
finish. Plugin shutdown stops the child and leaves its lease to expire for
normal retry/recovery. Diagnostics expose only state, active task UID and a
sanitized last error code.

### Role routing (`role_routing`, Phase 6)

`data/providers.json` may declare an optional top-level `role_routing` object mapping Agent Role ids (`writer`, `planner`, `continuity_editor`, `line_editor`, `reader`) to provider ids:

```json
"role_routing": { "writer": "koboldcpp", "continuity_editor": "openrouter" }
```

- Roles without an entry, or entries naming unknown providers, fall back to the active provider (`active` / `NOVELFORGE_PROVIDER` / `koboldcpp`). Malformed structures (non-object, non-string keys/values) fail startup with a configuration error instead of silently mis-routing.
- Report roles call their routed client/model directly; the `writer` role runs on a per-request clone of the runtime with the routed client/model, so the shared runtime is never mutated. Routed provider/model are recorded in the role result (`provider`, `model`, `routed_provider`).
- Plain generation (`/api/generate`, CLI `generate`) always uses the active provider; routing applies to Agent Roles only.
- API keys still come only from `api_key_env` environment variables.

### System prompt language (`system_prompt_lang`, Phase 6 infrastructure)

Each provider entry may set `"system_prompt_lang": "en" | "zh"` (default `en`). NovelForge Core 2.2.4 and Agent Role instructions ship in English; this field records the provider's prompt-language choice for future `zh` content profiles (useful for Qwen/DeepSeek/GLM endpoints) but does not yet render translated prompts. It never interacts with the browser UI language or the prose `output_lang` contour, and Output Contract keys stay English under any value. Invalid values fail provider loading.

Use the same sampling profile format across providers. The strict default (a generic OpenAI-compatible client with `native_parameters` off) sends only the common parameters and omits KoboldCPP-only controls such as `top_k`, `min_p`, DRY, XTC (`xtc_threshold`, `xtc_probability`), Dynatemp (`dynatemp_range`, `dynatemp_exponent`), `ignore_eos`, `stop` and `seed`, so they do not break hosted APIs that reject unknown fields. The **Direct** transport is different: it forwards the full sampling/reasoning profile (including `min_p`, `top_k`, `reasoning_effort`, `chat_template_kwargs`, `thinking_budget`, `cache_prompt`, DRY/XTC/Dynatemp) to the server while still omitting the KoboldCpp-only `genkey` abort tag. `reasoning_effort` accepts `none`, `minimal`, `low`, `medium`, `high` or `xhigh`, and `reasoning_trigger` selects the dialect (`api_effort`, `template_kwargs`, `slash_think`, `tag_think`, `budget`); hybrid reasoning models such as Qwen3/4 and Gemma 4 use `none`/`minimal` to disable or minimise thinking).

## LM Studio upstream compatibility note (checked 2026-12-21)\n\nLatest published stable: **0.4.32 Build 3** (2026-12-19). Relevant changes include GGUF model-provided sampling defaults, DeepSeek V4.1 reasoning/tool-call parsing, NemoChonk tool-use template recognition, improved LM Link stability and HF download recovery. Build 0.4.31 fixed model-defined reasoning settings being overridden by engine defaults; 0.4.30 improved Qwen4 GGUF defaults and reasoning-off behavior. Sources: [official changelog](https://lmstudio.ai/changelog/lmstudio), [OpenAI-compatible API](https://lmstudio.ai/docs/developer/openai-compat).\n\n## KoboldCpp upstream compatibility note (checked 2026-12-21)

The latest published KoboldCpp release checked for this project is **1.126.2** (released 2026-12-06; includes hotfixes for MTP drafting, a K40 CUDA crash, Inkling 2 streaming before tool calls, a Gemma CUDA speed regression and the llama.cpp web UI) ([official release notes](https://github.com/LostRuins/koboldcpp/releases)). Its OpenAI-compatible Chat Completions endpoint remains `/v1/chat/completions`, with the base URL normally set to `http://127.0.0.1:5001/v1`. KoboldCpp's official connection guide documents this endpoint and Bearer-token handling for `--password` ([connect apps](https://koboldcpp.net/src/content/docs/docs/api/connect-apps.mdoc), [API endpoints](https://koboldcpp.net/src/content/docs/docs/api/endpoints.mdoc)).

**Note on `//localhost` normalization:** `koboldcpp_client.py` rewrites `//localhost` to `//127.0.0.1` in `OpenAICompatibleClient.__init__`, so provider entries using either form connect identically; explicit `127.0.0.1` in `data/providers.json` remains the recommended form.

KoboldCpp 1.126.2 notes worth knowing for local setups:
- New textgen models including **Qwen4-35B-A3B** and Ergo. Qwen4 is usually shipped in two parts (`00001` = model, `00002` = engram); both are required, and the engram can be swapped by renaming the `00002` file.
- The GUI context slider was raised to **512k** tokens; large-context models no longer assume a 4k/8k window.
- Fixes for **Jinja explicit EOS handling** and Jinja text parsing, plus **developer role** support — relevant when a Jinja chat template is enabled.
- Improved Ollama compatibility and tool-capability reporting, including structured outputs and request options on `/api/chat`.
- Added autoswap for music models; fixed an autoswap race that could prevent a model reload.
- Updated Kobold Lite to version 362 with full web-UI backup/restore.
- Added speculative drafting with vision and upstream speed/fix updates.

With `--password`, set the provider's `api_key_env` (or `NOVELFORGE_API_KEY`) to the same token; `create_provider()` now forwards the resolved key and custom headers into `KoboldCPPClient`. The generation, `/api/extra/abort`, `/api/extra/version` and true-context requests carry Bearer auth. Without a configured key, behavior remains unchanged. The client sends the sampling fields present in the active profile — the strict default omits native-only ones, while the Direct transport forwards them all — so older KoboldCpp builds simply ignore unknown keys. The client does not require any 1.126-only endpoint. KoboldCPP's newer `developer` message role passes through unchanged because Runtime preserves the supplied `messages` array. The Ollama `/api/chat` structured-output changes do not apply to this Chat Completions transport.

### Cancellation and context reporting (KoboldCpp)

- `genkey` is sent only when `native_parameters` is active (KoboldCPP/native transports); the Direct transport forwards the full profile but never sends `genkey`. When `native_parameters` is active, the client tags each request with `genkey: <request_uid>`. On **Cancel** it calls `super().cancel()` (poll-loop event) and then best-effort `POST /api/extra/abort` with `{"genkey": <request_uid>}` (Bearer token when `--password` is set), so KoboldCpp stops GPU work immediately — even during long prompt ingestion before the first token — and only for that request under `--multiuser`.
- `version_info()` also reads `GET /api/extra/true_max_context_length` and exposes it as `max_context_length` in `/api/health`, so the UI can warn when `context_budget + max_tokens` would exceed the loaded model's real context (KoboldCpp silently truncates the prompt start otherwise).

KoboldCpp also exposes an Anthropic-compatible `/v1/messages` endpoint in current releases. NovelForge does **not** yet implement that native protocol transport; the current KoboldCpp client uses Chat Completions. This is a future transport option, not a reason to make KoboldCpp or SillyTavern mandatory.

## Live provider auto-detection and startup

- `auto_detect_live_provider()` (providers.py): on `serve` without `--provider`, the runtime attempts to detect a live local provider. First it checks the current `active_id` with a fast connect timeout; if `health()` responds ok and there are chat-model IDs (via `_is_chat_model()` filter), the active config is kept. Otherwise it probes all local providers from the catalog in parallel (ThreadPoolExecutor, `max_workers=6`, per-provider connect timeout 1.2s), returning the first online provider with at least one chat model (`embed`, `rerank`, `whisper`, `tts`, `dall-e`, `moderation` excluded). The chosen provider/model (defaulting to first chat model) is persisted to `data/providers.json` via `_persist_active_and_model()` when the file exists.
- Chat-model filter: `_is_chat_model(model_id)` excludes `embed`, `rerank`, `whisper`, `tts`, `dall-e`, `moderation`. Applied in `settings.js` (`fillModelSelect`/`fetchModels`/`probeProviderModels`), `fetch_provider_models`, and model selection across the UI. Model IDs from a `health().models` payload are normalized via `_extract_model_ids()` (handles strings and dicts with `id`/`name`/`model` keys).
- Probe `max_tokens`: in `web.py` `/api/provider/test`, the profile `max_tokens` defaults to **256** for reasoning models (`r1`, `o1`, `o3`, `qwq`, `qwen3`, `gemma-4`, `thinking`, `reasoner` regex match), else **16**.
- `//localhost → //127.0.0.1` normalization in `koboldcpp_client.py` (`OpenAICompatibleClient.__init__`).

## Compatibility boundary

This first provider-neutral milestone covers OpenAI-compatible Chat Completions endpoints and keeps KoboldCPP fully supported. Native Anthropic Messages, Google Generative Language, and other non-OpenAI protocols require dedicated transport adapters; they are not falsely treated as OpenAI-compatible. The Runtime contract is ready for those adapters, but they are not included in this milestone yet.

API keys are read at process start. Restart NovelForge after changing provider selection or environment variables. Health checks may be unavailable on providers that disable the standard `/models` endpoint; generation compatibility is determined by the configured Chat Completions endpoint.

### Read-only provider catalog (§6.4 Stage A)

The Authoring Desk Generate panel shows a collapsed **Model provider** section backed by two read-only endpoints:

- `GET /api/providers` — the sanitized catalog from `data/providers.json` (falling back to `data/providers.example.json`, then the builtin `koboldcpp`). Fields per provider: `id`, `type`, display origin (scheme + host + port only — no path/query/credentials), `model`, `configured`, `active`, `api_key_env_set` (whether a key env var is *named*, never its value), `native_parameters`, and optional sanitized `limit` (`context_tokens`/`max_output_tokens`) and boolean `reasoning`. No secrets ever leave the process: there is no resolved `api_key`, no `Authorization` header, and no token field in the payload.
- `GET /api/providers/models?provider_id=...` — fetches that provider's model list from its configured `models_path` (explicit **Fetch models** action; also auto-polled silently on catalog refresh for the active provider). Model ids are display text only; non-chat models (embed, rerank, whisper, tts, dall-e, moderation) are excluded via `_is_chat_model()`. Unknown provider ids fail closed (404); an unreachable endpoint returns **200** with `{ok: true, available: false, models: [], error: ...}` instead of 502, so background catalog probing does not flood the console. Unreachable/failing fetches leave the previously-known model list intact in the UI — only the probe result reflects the live state.

Three layers stay separate and never borrow each other's controls: prompt presets (`preset_uid`, §6.2), runtime sampling profiles (`/api/profiles`, `#runtimeProfile`), and the provider/model endpoint (`data/providers.json`). A provider entry may carry optional display metadata — `"limit": {"context_tokens": 128000, "max_output_tokens": 16384}` and `"reasoning": false` — which the catalog surfaces verbatim when valid; it does not change routing or generation.

Hot-swap of the active provider/model from the browser settings dialog is implemented: `#settingsProviderActive` change triggers re-persist and immediate probe, `settingsProviderModel` change silently POSTs to `POST /api/providers/models` which saves active provider/model via `save_active_provider`/`save_provider_model` with `expected_version` handling (`GenerationInProgress` → 409). Auto-detect on startup: `serve` without `--provider` calls `auto_detect_live_provider()` (connect timeout 1.2s, parallel probe of local providers), keeps the first online provider with at least one chat model and persists `active`/`model` to `data/providers.json` when the file is present; `--provider` still takes precedence.


## Direct connection profiles (runtime sampling profiles)

Runtime sampling profiles are named, validated parameter sets stored in `data/runtime_profiles.json` and managed from the Authoring Desk **Model parameters** tab (`GET`/`POST /api/profiles`). Built-ins `stable`, `balanced`, `creative` and `precise` are read-only on the backend (`save_profile` rejects them with HTTP 400).

In **Direct** connection mode the profile picker defaults to a built-in; because built-ins cannot be overwritten, **Save profile** persists the edited values under the custom profile `direct_custom`, adds it to the picker and selects it, and promotes it to the runtime's active profile (`runtime.profile` / `runtime.profile_name`) so Generate uses the new parameters immediately. Outside Direct mode, saving refreshes the runtime only when the saved name is the currently active profile. The Direct transport then forwards that profile's full sampling/reasoning set to the server (see the parameter note above) without the KoboldCpp-only `genkey` tag. Delete removes a custom profile; built-ins cannot be deleted.

## Streaming and cancellation verification

`tests/test_provider_streaming.py` exercises the actual urllib/socket transport against a local HTTP SSE fixture. It checks chunk assembly, progress callbacks, and cancellation while the client is blocked waiting for the next SSE chunk. This is stronger than a mocked response test, but it is still not a live-provider test: KoboldCPP, LM Studio, Ollama, OpenRouter and other configured endpoints must be checked separately on the target machine.
