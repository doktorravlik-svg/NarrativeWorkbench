# SillyTavern 1.20.1 — World Info provider-dispatch integration

Date: 2026-12-28  
Pinned upstream: `SillyTavern/SillyTavern@591f1ebe607ef8939317be695b4c6235b98ae4fc` (release 1.20.1)

## Current implementation

The working branch now contains a generation-local authorization path from native World Info pre-injection to the Chat Completion and Text Completion backend routes. This supersedes the earlier source-only proposal in this document's first revision.

1. `public/script.js` creates a generation ID in the local generation invocation and snapshots the current chat ID and character avatar.
2. The host patch passes the generation ID and context snapshot through `getWorldInfoPrompt()` into `checkWorldInfo()`.
3. `WORLD_INFO_PRE_INJECTION` is awaited after activation scanning and before any World Info prompt channels are built. The extension rejects mismatched chat/character context and rechecks chat and branch identity after asynchronous branch setup and book loading.
4. The authorization route reads authoritative per-user World Info files, the server-owned policy registry and SQLite POV mapping. The trusted bridge returns the POV mapping revision and policy-registry digest with the authorized book set.
5. On allow, the server creates a one-shot, process-local receipt keyed by the generation ID. The browser carries only the opaque correlation fields (generation ID, branch UID and character avatar) to the backend request; browser-supplied allow flags or revisions are not trusted.
6. The pinned host patch threads the envelope through streaming and non-streaming Text Completion and Chat Completion. Chat Completion's rebuilt payload is explicitly annotated after its extension settings event; Text Completion serializes the generation data directly.
7. The patched backend routes call the server plugin's process-local guard. Under the shared exclusive policy lock it revalidates the full host snapshots, policy registry and POV mapping, compares the new decision to the stored receipt, and rejects denied entry content if it appears in the initial request body.
8. The guard attaches a final-body validator. Chat Completion runs it after prompt post-processing; Text Completion runs it against the final serialized `args.body` immediately before the provider fetch. The internal envelope is removed before provider forwarding.
9. The guard holds the policy lock until the Express response emits `finish` or `close`, or the request aborts. Cleanup is exactly-once. Unknown/stale locks are not automatically reclaimed.

## Supported generation paths

Strict native World Info ACL is supported only for:
- Chat Completion (`main_api === 'openai'`), streaming and non-streaming.
- Text Completion (`main_api === 'textgenerationwebui'`), streaming and non-streaming, including quiet generation through the non-streaming request path.

If an authorized World Info envelope exists while another generation API is selected, the patched host aborts rather than silently bypassing the provider guard. Group-chat context remains fail-closed because the extension does not yet resolve a member-specific POV identity.

## Test coverage added

- One-shot authorization receipt and replay rejection.
- Revalidation of host snapshots, POV mapping revision and policy-registry digest.
- Denied sentinel rejection in nested Chat Completion request data and final serialized Text Completion payloads.
- Lock held until response finish/close; release on request abort and pre-dispatch failure.
- Patch application against the exact pinned upstream commit.
- Syntax checks for patched host generation, Chat/Text Completion and World Info files.
- Node tests for the provider guard and existing World Info authorization bridge.

Exact-head CI run `52355859038` passed on commit `7e2fb375440607db2ef8de941f3163ebec4a3048`. Both the full Adapter + Strict Contract test job and Windows cross-process storage job succeeded. This run includes the generation-local chat/character snapshot, POV mapping and policy revisions, exact book-set checks, denied-sentinel validation, required Adapter lock configuration, writer-lock identity regression, pinned host patch apply/syntax checks, and patch reverse-apply with a clean checkout.

## Remaining acceptance gates

- Launch the exact pinned SillyTavern 1.20.1 source with the real plugin loader on supported Node.js 20+ and exercise a real local Chat Completion and Text Completion provider. CI source application and injected unit tests do not prove live runtime behavior.
- Capture and inspect the actual provider-bound HTTP bodies for each supported backend in a live runtime, including custom Chat Completion providers and streaming.
- The patch rollback was exercised in CI on the exact pinned checkout with `git apply -R --check`, `git apply -R`, and a clean `git diff`. The local install/backup/restore procedure still needs a user-environment run.
- Require the same absolute `NOVELFORGE_WORLD_INFO_POLICY_REGISTRY_PATH` in every separately launched Adapter or SillyTavern process allowed to mutate POV mappings or native World Info files. The public Adapter POV mutation method now fails closed when the variable is absent. A process configured with a different absolute path would still create a separate lock namespace; direct SQLite or private unfenced writes are outside the supported API.
- Design safe crash recovery for a held lock using verified owner identity and exclusive recovery coordination. Age/PID-only stale-lock deletion remains prohibited.

## Security boundary

This is not a production-readiness claim. The receipt and provider guard coordinate only requests routed through the patched SillyTavern backend and writers that cooperate with the shared lock. Do not enable strict mode on an unpatched host, an unsupported generation API, or an installation whose live runtime has not been verified.

## Native server-plugin runtime smoke (28.12.2026)

The repository now includes `tools/test_sillytavern_runtime.mjs` and a dedicated
CI job for the pinned upstream SHA above. The job installs SillyTavern's
production dependencies, applies the host patch, places the server-plugin
contents at the exact `plugins/novelforge` directory shape expected by the
native loader, starts the real ST server, and probes:
- `/api/plugins/novelforge/health` for persistent Python worker readiness and
  Adapter/schema metadata;
- `/api/plugins/novelforge/world-info/policy-lock` for route mounting and
  read-only operator-only recovery status.

The smoke uses Node.js 22 (within the pinned package's declared `>=20` engine
range) and Python 3.14. It runs against disposable config/data directories and
does not touch a user's SillyTavern installation.

This native server-plugin loader and worker startup smoke passed in Actions run
`52361485144` (run 8195) on code commit
`4e569c97e2e45c49893a2537f8ec897335c55de5`. The log confirms SillyTavern
1.20.1, Node 22.24.0, plugin initialization, one registered server plugin,
Adapter `0.2.3.0-rc1`, schema `0.2.8`, and successful policy-lock route probing.
This closes the CI native server-plugin loader and worker startup gate only. It does **not** load the browser extension,
configure a real completion provider, send Chat/Text Completion requests, or
capture provider-bound HTTP bodies. Streaming/non-streaming provider-wire
acceptance, user Windows installation/rollback, cross-process registry-path
consistency and safe stale-lock recovery remain separate gates.

## Final provider-body validation correction (28.12.2026)

The host patch now validates the actual serialized request body at the final common Chat Completion fetch(endpointUrl, config) boundary, after prompt post-processing, provider parameters and additional body parameters have been applied. The earlier request-object check remains a defense-in-depth check. Strict World Info dispatch is explicitly limited to the common Chat Completion sources OPENAI, OPENROUTER, and CUSTOM; provider branches that return through separate transport helpers are rejected rather than bypassing the final-body validator.

Text Completion validation remains immediately before its outbound fetch, after API-specific body filtering and serialization. Both checks run for streaming and non-streaming requests, before the network call. A new guard regression covers a serialized Chat Completion body containing a denied sentinel. This is unit-level proof of the validator boundary; actual ST provider-wire capture remains pending and is not claimed complete.
