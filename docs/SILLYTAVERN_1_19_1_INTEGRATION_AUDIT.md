# SillyTavern 1.19.1 — NovelForge Integration Audit

Historical audit target: official SillyTavern tag 1.19.1 (checked 2026-12-05; superseded by the 1.20.1 audit below). This is a source-level audit plus a description of the repository bridge; it is not a claim that the extension has been runtime-verified in an installed SillyTavern instance.

## Verified extension surfaces

- Extension modules import getContext() from public/scripts/extensions.js and eventSource/event_types from public/script.js.
- getContext() exposes chat, chatId/getCurrentChatId, saveChat, eventSource/eventTypes, streamingProcessor and messageFormatter.
- getContext().messageFormatter exposes MessageFormatter.addHook().
- MessageFormatter BEFORE_REGEX is synchronous and runs before custom Regex scripts. Its documented input is the raw message text after prompt-bias stripping and before custom Regex rules. It is still before DOMPurify sanitization.
- STREAM_TOKEN_RECEIVED emits the current stream text from StreamingProcessor.generate() before onProgressStreaming() cleans/formats it. The processor stores the same text in this.result and passes it to display processing.
- MESSAGE_RECEIVED is emitted after final message processing and syncMesToSwipe(); its arguments are messageId and generation type.
- MESSAGE_SWIPED emits messageId after the selected swipe has been changed.
- MESSAGE_UPDATED emits messageId after a message update/edit is committed.
- MESSAGE_SWIPE_DELETED emits { messageId, swipeId, newSwipeId }.
- MESSAGE_DELETED emits chat.length after deletion, not the removed message UID or index.
- CHAT_CHANGED is available for resetting per-chat capture state.

## Important non-equivalences

- GENERATE_AFTER_DATA is emitted after request data has been assembled but before the request is sent. It is not a response/raw-output event.
- generateRawData() returns raw API data, but its normal public caller generateRaw() extracts and runs cleanUpMessage() before returning text.
- MESSAGE_RECEIVED is too late to claim byte-for-byte API output: ST has already passed the text through cleanup (stopping strings/name trimming/incomplete sentence handling). It is, however, a stable finalized message event.
- BEFORE_REGEX is the supported public hook for content before custom Regex. It sees ST's stored/cleaned message text, not necessarily the exact provider payload.
- MessageFormatter hooks must be synchronous. Do not perform DB writes, network calls or await inside a formatting hook.

## Recommended capture design

1. During extension init, obtain getContext() and register one BEFORE_REGEX hook through messageFormatter.addHook(). The hook only captures eligible assistant text for messageId >= 0, excluding user/system/reasoning messages, and returns the input unchanged.
2. For streaming generations, listen to STREAM_TOKEN_RECEIVED and associate the latest cumulative text snapshot with the active streamingProcessor.messageId. Replace the previous snapshot; do not concatenate if the payload is cumulative.
3. On MESSAGE_RECEIVED, resolve the final message and swipe identity, prefer the captured stream text as the raw generation source, and retain the BEFORE_REGEX/stored text as a fallback diagnostic only.
4. If no raw stream snapshot exists, mark capture fidelity as stored_pre_regex rather than raw_stream. Strict Candidate creation should either reject this fallback or require an explicit user-approved degraded-capture policy.
5. Run validation and persistence asynchronously from MESSAGE_RECEIVED, never from the synchronous formatter hook.
6. Persist stable NovelForge message_uid and swipe_uid metadata in the corresponding chat message/swipe metadata. Keep the active swipe identity distinct from the message identity.
7. On MESSAGE_UPDATED, advance the message/swipe revision and invalidate the old projection before accepting a new candidate.
8. On MESSAGE_SWIPED, resolve the selected swipe UID and revision; do not reuse the previous swipe's provenance.
9. On MESSAGE_SWIPE_DELETED, recover the deleted swipe UID from the persisted per-message swipe UID map, tombstone only that swipe's projections through on_swipe_delete(), and keep the newly selected swipe active.
10. On MESSAGE_DELETED, reconcile the previously tracked UID set with the current chat array because the event only supplies the new chat length. Tombstone removed message projections by stable UID, not by shifted array index.
11. On CHAT_CHANGED, discard in-memory stream buffers and reload message/swipe UID metadata for the newly selected chat.

## Integration boundary not yet solved

The repository's Python Adapter and SQLite backend are exposed through an optional local HTTP bridge because browser JavaScript cannot import the Python Adapter module directly.

Implemented first bridge option: a SillyTavern server-side plugin route forwards to one persistent Python JSON-lines worker, which owns the Adapter/SQLite connection. ST 1.19.1 mounts server-plugin routes under /api/plugins/<plugin-id> after its login middleware. The plugin remains opt-in because server plugins are disabled by default. The worker is local, persistent and model-free.

Do not create one Python process or one model call per message. The bridge must be persistent, local-only, version-checked, and transaction-aware. Do not expose the SQLite database directly to browser JavaScript. The browser-side extension skeleton is now implemented: opt-in settings, stream/pre-regex capture, per-chat branch and Freeform identity, Candidate creation, and edit/swipe/swipe-delete/message-delete notifications. It still needs runtime testing inside ST 1.19.1 and hardening around non-streaming and unusual generation paths.

## Official source files reviewed

- https://github.com/SillyTavern/SillyTavern/blob/1.19.1/public/scripts/events.js
- https://github.com/SillyTavern/SillyTavern/blob/1.19.1/public/scripts/st-context.js
- https://github.com/SillyTavern/SillyTavern/blob/1.19.1/public/scripts/message-formatter.js
- https://github.com/SillyTavern/SillyTavern/blob/1.19.1/public/script.js
- https://github.com/SillyTavern/SillyTavern/blob/1.19.1/public/scripts/extensions/memory/index.js

## Acceptance tests required before claiming ST integration

- capture source before Regex and prove Regex does not alter the validated raw source;
- streaming cumulative snapshots are not concatenated or duplicated;
- streaming and non-streaming capture paths are distinguished explicitly;
- message/swipe/revision IDs survive reload, edit, swipe, swipe deletion and message deletion;
- middle-message deletion does not tombstone shifted surviving messages;
- chat switch clears capture state and prevents cross-chat writes;
- async Adapter writes occur only after finalized event and are all-or-nothing;
- RP never creates a manuscript Candidate implicitly;
- bridge remains localhost-only and does not call cloud APIs or invoke extra LLM requests.

## Implemented local bridge files

- `sillytavern-server-plugin/index.mjs`: authenticated ST server-plugin routes and persistent worker lifecycle.
- `sillytavern-server-plugin/worker.py`: allowlisted JSONL RPC into the Python Adapter.
- `sillytavern-server-plugin/README.md`: installation, environment variables and security requirements.
- `tests/test_sillytavern_worker.py`: persistent process, health, branch setup, Freeform Candidate and allowlist smoke tests.

CI includes Python worker tests and Node syntax validation. This does not yet test the plugin inside a running SillyTavern instance.


## Frontend extension files

- `sillytavern-extension/manifest.json` and `index.js`: opt-in third-party extension, chat identity, capture and lifecycle hooks.
- `sillytavern-extension/README.md`: installation and capture fidelity notes.
- Candidate metadata now stores `capture_fidelity`; the Adapter does not claim every source is byte-identical provider output.
- Streaming capture uses ST 1.19.1's cumulative STREAM_TOKEN_RECEIVED text snapshot. The fallback is explicitly tagged `stored_pre_regex` or `stored_message_fallback`.


## RP integration behavior

When the extension mode is RP, it uses the same captured source text but calls the strict orchestration operation with explicit state persistence. Valid Events/Tracker Updates and other permitted state blocks are committed atomically; valid prose-only turns remain no-state-change. No Freeform/Scene/Chapter Candidate is created. The worker smoke test verifies RP state writes and zero manuscript drafts.


## Manuscript target selection

The frontend extension now offers Freeform (default), existing Chapter and existing Scene targets. The worker lists branch-story-owned Chapter/Scene objects; the Adapter still enforces ownership when creating a Candidate. Candidate listing, review, rejection and acceptance route to the corresponding Freeform or hierarchical draft manager. This is selection of existing hierarchy only inside the SillyTavern extension; create and manage the hierarchy through the standalone Authoring Desk.


## Upstream release check (2026-12-04)

- SillyTavern 1.19.1 remains the latest published release checked for this audit. Its patch notes emphasize security and robustness fixes, including sanitization of `<style>` blocks in chat/creator notes and validation of user handles in backup/delete endpoints. No newer release-specific extension API migration was identified in the published release list.
- The optional NovelForge bridge remains isolated from the primary writing workflow. The standalone Authoring Desk is the supported full authoring interface; the ST extension is an optional integration layer and still requires a live runtime test against the installed ST 1.19.1 instance.


## World Info ACL integration boundary (27.12.2026)

The server plugin now exposes `POST /api/plugins/novelforge/world-info/snapshot`.
It reads the selected lorebook from the authenticated user's server-side
`request.user.directories.worlds`, not from a browser-supplied path. It returns
a SHA-256 revision for the exact file bytes and per-entry hashes for canonical
`[uid, content]`. Path traversal, symlink escape, malformed files, files over
4 MiB and files changed during the read are rejected. Automated Node tests and
the full backend CI cover this snapshot primitive.

This is only a trusted disk-read primitive. It is not a prompt-injection
interceptor. In ST 1.19.1, `getWorldInfoPrompt()` calls
`checkWorldInfo()`, receives the assembled prompt sections, and only then
emits `WORLD_INFO_ACTIVATED`. That event is therefore too late to veto
unauthorized content. The standalone Adapter selector protects only
NovelForge-built context; it does not filter native ST lorebook injection.
Production ACL parity requires a supported pre-injection hook or an upstream
SillyTavern integration patch. No live ST runtime verification is claimed.


## Superseding compatibility audit — SillyTavern 1.20.1 (28.12.2026)

This section supersedes the 1.19.1 version label above for current compatibility
work; historical 1.19.1 observations remain historical evidence only.

The official 1.20.1 source for `public/scripts/world-info.js` was inspected.
Its `getWorldInfoPrompt()` awaits `checkWorldInfo()`, copies
`worldInfoBefore/worldInfoAfter` from the returned activation result, and
only afterwards emits `WORLD_INFO_ACTIVATED`. Thus the event is still too late
to veto native injection in 1.20.1. No extension-only interception has been
established by this audit. Do not describe the native ST lorebook path as ACL
protected.

Version 1.20 also introduces new character/tag/persona filter modes and a
changed World Info filter serialization that 1.19 cannot read. The snapshot
route hashes exact disk bytes for the whole book and keeps the Adapter's
existing per-entry `[uid, content]` source digest contract. Snapshot parsing
now rejects malformed entries and duplicate UIDs instead of silently returning
a partial view. This is fail-closed input validation, not an injection veto.

Compatibility targets checked from release information on 28.12.2026:
- SillyTavern 1.20.1.
- KoboldCpp 1.127.1 (release 21.12.2026).
- LM Studio 0.4.32 build 3 (release notes dated 19.12.2026).
- Python 3.14.11 is the conservative project runtime baseline; Python 3.15.3
  exists but has not been adopted as a validated CI/runtime target.
- SillyTavern 1.20 release information recommends Node.js 26.15.1 or newer;
  actual Windows installation version still requires a live environment check.

This is a source/release audit only. It does not prove the user's local
installations are those versions, nor does it replace runtime tests against
the installed SillyTavern, KoboldCpp, LM Studio and active model.


## 1.20.1 source-level hook feasibility re-audit (28.12.2026)

The exact `1.20.1` tag was inspected in the upstream SillyTavern repository:

- `public/scripts/world-info.js`: `getWorldInfoPrompt()` awaits `checkWorldInfo()`, copies the already-built `worldInfoBefore` and `worldInfoAfter` strings, and then emits `WORLD_INFO_ACTIVATED`. The event is observational and cannot veto those prompt strings.
- `public/scripts/extensions.js`: manifest hooks (`install`, `activate`, `enable`, `disable`, `update`, `clean`, `delete`) are extension lifecycle hooks. They do not expose a supported World Info pre-injection transform.
- `public/scripts/events.js`: `WORLD_INFO_ACTIVATED` is the available World Info event; it does not establish a pre-injection hook.
- `package.json`: ST 1.20.1 declares `engines.node >=20`; the 1.20.0 release notes separately recommend Node.js 26.15.1 or newer. A package engine floor must not be mistaken for a tested runtime target.

**Decision:** do not monkey-patch `getWorldInfoPrompt()` from a third-party browser extension and do not label that approach production-secure. The current server plugin's disk snapshot and Adapter classification lifecycle do not control ST's in-memory activation cache or native prompt text.

The required upstream contract is a first-class, awaited pre-format/pre-injection transformation point over the complete activation result. It must run before `worldInfoBefore`, `worldInfoAfter`, examples, depth entries, Author's Note injections and outlet entries are serialized into the generation prompt. The hook must expose stable entry UIDs and content hashes, allow filtering without changing ST's activation ordering/recursion/budget semantics, and fail closed when strict policy mode is enabled but policy state is unavailable or stale. A provider-boundary regression must assert that denied sentinel text is absent from the final request body for every injection channel.

No such public extension hook was found in the inspected 1.20.1 source. Native host ACL remains P0 open; no production security claim is made.

### Current external release baselines (not local installation facts)

- SillyTavern 1.20.1; 1.20.0 release notes recommend Node.js 26.15.1 or newer.
- KoboldCpp 1.127.1.
- LM Studio 0.4.32 build 3.
- Python 3.15.3 is released, but project CI/runtime remains pinned to Python 3.14 pending validation.

The extension README is updated to stop advertising 1.19.1 as its current install target. Runtime compatibility with the user's actual Windows installations is still unverified.


## Adapter-side 1.20 filter semantics

The Adapter activation evaluator now supports the ST 1.20 character/tag/persona rule model: excluded matches deny; every required item must match; when oneOf items exist, at least one must match. Invalid non-empty filter structures fail closed. Filtering happens before Adapter activation returns entry content. Tests assert the denied sentinel is absent from the Adapter activation result. This does not affect SillyTavern's native prompt builder and is not a substitute for a supported pre-injection hook.


### ST 1.20.1 character-filter migration parity

The exact upstream `public/scripts/world-info-character-filter.js` migration was checked. ST migrates legacy `{isExclude,names,tags}` objects as follows: excluded legacy objects convert every item to excluded; include objects with both names and tags convert names to oneOf and tags to required; a single populated group becomes oneOf. The intermediate array form maps boolean `exclude` to excluded/oneOf. Adapter import now preserves these semantics while validating shapes more strictly, and export writes the canonical array form. The evaluator's oneOf/required/excluded logic matches upstream. This is file-format and Adapter-side parity only: the Adapter still does not receive authoritative active ST character/tag/persona state in production, and native ST prompt injection is not protected by Adapter ACL.


### ST runtime context mapping primitive

SillyTavern 1.20.1 `getContext()` exposes `characterId`, `characters`, `tagMap` and `groupId`; `user_avatar` is exported from `personas.js`. The extension now reads the active character's display name and avatar filename, tag IDs from `tagMap[avatar]`, and the active persona avatar. Group chats are marked incomplete until an explicit effective-member/POV mapping exists. This closes only the runtime input extraction subtask. It does not provide a NovelForge POV UID, authorize host policies, stop recursive activation, or protect provider egress.


### SillyTavern 1.20.1 prompt-ready event audit

The exact 1.20.1 source confirms that `CHAT_COMPLETION_PROMPT_READY` receives a mutable `{ chat, dryRun }` object and is awaited before the chat-completion prompt is returned for dispatch. The text-completion path similarly awaits `GENERATE_AFTER_COMBINE_PROMPTS` with `{ prompt, dryRun }`, then continues toward provider dispatch. These events are technically mutable final-prompt hooks, but they execute after native World Info assembly; they are not pre-injection or pre-recursion hooks.

There is also a request-correlation limitation. The prompt-ready event payloads do not provide a stable generation ID that can be joined to the earlier `WORLD_INFO_ACTIVATED` event. Multiple or quiet generations may overlap. Therefore a global “most recently activated UIDs” cache is not a safe way to identify which lore entries contributed to a particular outgoing request. An extension must not claim provider-boundary ACL from that pattern.

A secure implementation needs a supported host hook that runs before World Info activation/recursive scanning and carries an unambiguous generation context, or an equivalent maintained upstream integration. The final provider-request test must exercise both text and chat completion, overlapping/quiet generation, recursive activation, all prompt channels, and a denied sentinel. Until then, native ST World Info remains outside the NovelForge ACL boundary.
