# SillyTavern 1.20.2 — World Info provider-dispatch integration

Date: 2026-12-28  
Pinned upstream: `SillyTavern/SillyTavern@591f1ebe607ef8939317be695b4c6235b98ae4fc` (release 1.20.1)
SillyTavern 1.20.2 support: `patches/sillytavern-1.20.2/0001-world-info-preinjection.patch` (SHA `ee4bd4fd7bcafc58e35bbad0df2af8b8498859e4`) applies verbatim because none of the patched host files changed between 1.20.1 and 1.20.2. CI has a matching apply/reverse check step.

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
- Chat Completion (`main_api === 'openai'`) for the common `OPENAI`, `OPENROUTER` and `CUSTOM` dispatch sources, streaming and non-streaming. Other Chat Completion sources use separate transport helpers and are explicitly rejected while a strict World Info envelope is present.
- Text Completion (`main_api === 'textgenerationwebui'`), streaming and non-streaming, including quiet generation through the non-streaming request path. The current live wire fixture exercises the `generic` Text Completion route; real KoboldCPP remains a local acceptance item.

If an authorized World Info envelope exists while another generation API is selected, the patched host aborts rather than silently bypassing the provider guard. Group-chat context remains fail-closed because the extension does not yet resolve a member-specific POV identity.

## Test coverage added

- One-shot authorization receipt and replay rejection.
- Revalidation of host snapshots, POV mapping revision and policy-registry digest.
- Denied sentinel rejection in nested Chat Completion request data, final serialized Chat Completion provider body and final serialized Text Completion payloads.
- Pinned SillyTavern 1.20.1 runtime launch through the native server-plugin loader, including the actual Chat/Text Completion backend routes and captured HTTP request bodies at a local mock provider for streaming and non-streaming paths; denied requests are confirmed absent from provider captures.
- Lock held until response finish/close; release on request abort and pre-dispatch failure.
- Patch application against the exact pinned upstream commit.
- Syntax checks for patched host generation, Chat/Text Completion and World Info files.
- Node tests for the provider guard and existing World Info authorization bridge.

Exact-head CI run `52355859038` passed on commit `7e2fb375440607db2ef8de941f3163ebec4a3048`. Both the full Adapter + Strict Contract test job and Windows cross-process storage job succeeded. This run includes the generation-local chat/character snapshot, POV mapping and policy revisions, exact book-set checks, denied-sentinel validation, required Adapter lock configuration, writer-lock identity regression, pinned host patch apply/syntax checks, and patch reverse-apply with a clean checkout.

## Remaining acceptance gates

- Drive the actual browser extension through a browser-based generation so the generation envelope is proven to survive the browser hooks and reach both patched backend routes. The provider-wire fixture uses a synthetic worker authorization result and does not prove browser-to-Adapter/SQLite ACL decisions.
- Run the same wire capture against the user's actual local KoboldCPP build and the configured local Chat Completion provider; current CI uses a deterministic local mock HTTP provider and Text Completion `generic` route.
- The patch rollback was exercised in CI on the exact pinned checkout with `git apply -R --check`, `git apply -R`, and a clean `git diff`. The local install/backup/restore procedure still needs a user-environment run.
- Require the same absolute `NOVELFORGE_WORLD_INFO_POLICY_REGISTRY_PATH` in every separately launched Adapter or SillyTavern process allowed to mutate POV mappings or native World Info files. The public Adapter POV mutation method now fails closed when the variable is absent. A process configured with a different absolute path would still create a separate lock namespace; direct SQLite or private unfenced writes are outside the supported API.
- [x] Explicit operator recovery for a verifiably abandoned local policy lock is implemented; automatic age/PID reclamation remains prohibited. If the recovery CLI itself is interrupted and leaves its separate `.recovery` coordination file, manual investigation is still required.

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

The initial loader-only smoke passed in Actions run `52361485144` (run 8195)
on code commit `4e569c97e2e45c49893a2537f8ec897335c55de5`.

The expanded runtime test then passed its native loader and provider-wire
exercise in Actions run `52365205178` (run 8217) on code commit
`bbc75b22c0b2b075d452bfa9a71a798713429211`. It boots pinned SillyTavern
1.20.1 on Node 22.24.0, loads both NovelForge and an ephemeral CI-only wire
fixture plugin, starts Adapter `0.2.3.0-rc1` / schema `0.2.8`, and probes the
policy-lock route. The fixture creates a synthetic authorized receipt, then
sends real HTTP requests through the patched ST Chat Completion and Text
Completion backend routes to a local mock provider. It captures four allowed
provider requests (Chat/Text × streaming/non-streaming), confirms the
authorization envelope is stripped, and confirms denied-sentinel requests
never reach the mock provider. This validates the actual patched backend
transport and provider-bound bodies, but not browser extension propagation or
the real SQLite ACL authorization decision. The full Adapter and Windows CI
jobs for that commit were still running at the time of this documentation
update; see the exact-head Actions result before treating the overall matrix as green.

## Final provider-body validation correction (28.12.2026)

The host patch now validates the actual serialized request body at the final common Chat Completion fetch(endpointUrl, config) boundary, after prompt post-processing, provider parameters and additional body parameters have been applied. The earlier request-object check remains a defense-in-depth check. Strict World Info dispatch is explicitly limited to the common Chat Completion sources OPENAI, OPENROUTER, and CUSTOM; provider branches that return through separate transport helpers are rejected rather than bypassing the final-body validator.

Text Completion validation remains immediately before its outbound fetch, after API-specific body filtering and serialization. Both checks run for streaming and non-streaming requests, before the network call. A new guard regression covers a serialized Chat Completion body containing a denied sentinel. This is unit-level proof of the validator boundary; actual ST provider-wire capture remains pending and is not claimed complete.

## Extension pre-injection listener isolation (28.12.2026)

The awaited browser listener is now isolated in `sillytavern-extension/world-info-preinjection.mjs`. Its dependencies are explicit, while `index.js` registers the listener before asynchronous settings rendering. The new Node tests exercise the listener's request envelope, exact branch/avatar binding, authorized entry-key application, chat changes during branch setup and book loading, incomplete character identity, malformed/partial responses and network failures. The targeted suite passed 13/13 tests in Actions run `52366594783` (run 8243); the static extension contract test also passed after following the extracted module. This improves deterministic coverage of the extension logic but does not simulate a real browser or prove a real browser-driven generation through the installed extension. That remains an acceptance gate.

## Verified operator-only stale-lock recovery (28.12.2026)

The Node policy writer/fence, Python Adapter writer and pinned ST native World Info writer now persist the same versioned JSON owner record and fsync it before the protected operation: PID, host, 32-hex random nonce and creation timestamp. The read-only policy-lock diagnostic validates the record and reports owner liveness plus the lock device/inode. Unknown or legacy records remain non-recoverable through the tool.

`tools/recover_world_info_policy_lock.mjs` is an explicit operator action, not a startup/dispatch behavior. It requires an absolute local registry path and the exact device, inode and nonce shown by inspection; obtains a separate exclusive `.recovery` file; reopens and rechecks the lock; requires matching host and a definitively absent owner PID; and unlinks only the confirmed file identity. It refuses live/unknown PIDs, malformed records, wrong nonces, replaced lock paths and concurrent recovery. The tool never edits registry contents and never auto-reclaims a stale `.recovery` file. Stop all ST/Adapter processes before invoking it; network-shared registry paths are not supported for this recovery procedure.

The Node registry/dispatch suite passed 45/45 in Actions run `52369138410` (run 8293), and the Windows recovery-specific tests passed 3/3 in the same run. The full Adapter + Strict Contract, Windows storage and pinned ST runtime/provider-wire CI jobs all passed. This validates the explicit recovery logic on Linux and Windows CI, but does not authorize automatic stale-lock cleanup.

## Dedicated SillyTavern 1.20.2 native-loader smoke — 2027-01-02

The earlier CI matrix verified the 1.20.2 host patch by exact-source apply/reverse-apply and Node syntax checks, while the full native plugin-loader/provider-wire runtime smoke still ran only against 1.20.1. This left a version-coverage gap even though the release audit found no changes in the seven patched upstream files.

That gap is now closed at the workflow-definition level: .github/workflows/adapter-tests.yml contains a separate sillytavern-runtime-smoke-1202 job pinned to upstream SHA ee4bd4fd7bcafc58e35bbad0df2af8b8498859e4. It installs the pinned production dependencies, applies the 1.20.2-specific patch, launches the real SillyTavern server through its native plugin loader, and runs the same plugin health, policy-lock, Chat/Text Completion streaming/non-streaming, denied-sentinel, replay, TOCTOU, overlap and abort provider-wire checks as the 1.20.1 job.

Status: workflow committed; exact-head Actions result is pending. Until that job passes, 1.20.2 runtime compatibility is under verification, not accepted. Browser-extension-to-real-Adapter ACL acceptance and actual local KoboldCPP capture remain separate gates.