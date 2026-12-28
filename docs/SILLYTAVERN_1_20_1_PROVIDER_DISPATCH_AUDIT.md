# SillyTavern 1.20.1 — World Info to provider request correlation audit

Date: 2026-12-28  
Audited upstream: `SillyTavern/SillyTavern@591f1ebe607ef8939317be695b4c6235b98ae4fc` (tag 1.20.1)

## Result

The existing pre-injection hook can veto the activated-entry map before prompt channels are assembled, but it does not currently carry a trustworthy generation identity through to the actual backend provider request. The current authorization HTTP request is therefore not a generation-lifetime authorization boundary. Do not describe native World Info ACL as production-enforced.

## Verified source path

1. `public/scripts/world-info.js:getWorldInfoPrompt(chat, maxContext, isDryRun, globalScanData)` calls `checkWorldInfo`, then emits `WORLD_INFO_ACTIVATED`. The current NovelForge patch inserts its awaited decision after activation has completed and before `allActivatedEntries` is used to assemble the prompt channels. The hook decision creates its own UUID inside World Info; the function's returned prompt result does not currently expose a generation authorization envelope.
2. `public/script.js` builds the generation prompt in its generation routine. The native World Info call is made while composing that prompt; later the same routine constructs `generate_data`, emits `GENERATE_AFTER_DATA`, and calls either `sendStreamingRequest` or `sendGenerationRequest`.
3. Non-OpenAI text-completion requests serialize `generate_data` into the body sent to `/api/backends/text-completions/generate`. This is a possible carrier for a per-generation context, provided the identifier and the exact active-book identity are attached by the generation's local call frame, not by a process-global “last generation” variable.
4. Chat Completion takes a different path. `sendGenerationRequest` / `sendStreamingRequest` call `sendOpenAIRequest`; `public/scripts/openai.js:sendOpenAIRequest` creates a fresh provider payload from the messages and currently destructures only `jsonSchema` from its options. Any context property added only to the outer `generate_data` object would be lost. The context must be explicitly passed through the options argument and copied into the final Chat Completion request body.
5. The corresponding server endpoints are `src/endpoints/backends/text-completions.js` and `src/endpoints/backends/chat-completions.js`, each with a `POST /generate` route. The server forwards to the configured provider. The final fence must wrap the complete route execution, including the streaming response lifetime; releasing when the upstream fetch first resolves is too early if the response body is still being streamed.

## Required integration contract

- Allocate a unique generation ID in the local generation invocation in `public/script.js`; pass it explicitly into `getWorldInfoPrompt` and its pre-injection decision. Never use a module-global “current/last generation” slot.
- Return a non-prompt authorization envelope alongside the World Info prompt result. It must include the generation ID, branch UID, character avatar, complete active book set, and the exact allowed activated-entry identity set. Keep this metadata out of the prompt text itself.
- Attach that envelope to the text-completion request body. For Chat Completion, explicitly thread it through `sendGenerationRequest` / `sendStreamingRequest` options and then through `sendOpenAIRequest` into the final request body; test both streaming and non-streaming calls.
- Add a host-side middleware immediately before each backend `/generate` handler. It must validate the envelope against server-owned World Info snapshots, policy registry and SQLite POV mapping under the same exclusive policy fence. The final validation must compare the generation's authorized identity set with the current decision; changed, missing, duplicated or malformed identities deny the whole provider request.
- Hold the same fence until the Express response emits `finish` or `close`, whichever happens first, with exactly-once cleanup. This covers the full streaming response lifetime and makes concurrent cooperative policy/mapping/native file writes fail closed while a provider request is in flight.
- Do not trust a browser-supplied “allowed” flag, policy revision, host hash, or arbitrary policy object. The final endpoint must reconstruct those values from server-owned state.
- The middleware must deny requests when the generation envelope is absent in strict mode. Non-strict mode must preserve stock SillyTavern behavior.
- Capture the exact request body observed at both backend endpoints and assert that a denied sentinel from a denied World Info entry is absent from every provider channel. Include overlapping generations, quiet generation, abort/disconnect, early route errors and streaming completion.
- Keep the policy fence fail-closed if lock acquisition or final revalidation fails. Do not introduce age/PID-based stale lock deletion; operator recovery remains explicit until a crash-releasing lock primitive is implemented.

## Runtime compatibility

The pinned SillyTavern 1.20.1 package declares Node.js `>=20`. The local runtime acceptance test must use a supported Node 20+ version and the actual plugin loader. CI patch application and syntax checks are not a substitute for launching the pinned host.

## Non-claims

This audit is source-level only. It does not add provider middleware, prove generation correlation, capture real provider-bound request bodies, validate the installed user's SillyTavern runtime, or close the remaining native World Info P0 gates.
