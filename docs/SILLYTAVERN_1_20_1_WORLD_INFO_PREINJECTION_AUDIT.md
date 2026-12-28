# SillyTavern 1.20.1 World Info pre-injection integration audit

Date: 2026-12-28  
Audited upstream revision: `SillyTavern/SillyTavern@591f1ebe607ef8939317be695b4c6235b98ae4fc` (package version 1.20.1).

## Verified source behavior

The 1.20.1 source has awaited extension events at the generation boundary:

- `GENERATE_BEFORE_COMBINE_PROMPTS` is awaited before text prompt flattening.
- `GENERATE_AFTER_COMBINE_PROMPTS` is awaited for text completion prompt mutation.
- `CHAT_COMPLETION_PROMPT_READY` is awaited for chat completion message mutation.
- `CHAT_COMPLETION_SETTINGS_READY` is awaited before the Chat Completion HTTP request.
- `WORLD_INFO_ACTIVATED` is emitted by `getWorldInfoPrompt()` only after `checkWorldInfo()` has already returned its assembled World Info sections. It is observational, not a pre-injection veto.

The event emitter implementation awaits listeners serially, but catches listener exceptions, logs them, and continues. Consequently, throwing from an extension listener is **not** a reliable generation veto. A fail-closed extension contract must communicate an explicit decision in mutable event data and default to denial once enforcement is engaged.

The Text Completion HTTP transport is called through `/api/backends/text-completions/generate`; Chat Completion uses `/api/backends/chat-completions/generate`. Prompt-ready events occur earlier in the generation flow, while the provider request functions themselves are the final transport boundary. Both paths need integration tests that prove the sanitized prompt is the exact payload sent.

## World Info interception conclusion

There is no built-in 1.20.1 event emitted between World Info activation and prompt-section construction that provides a documented, fail-closed policy veto. The host can be patched because the source is available; this is different from claiming an existing extension API already provides the guarantee.

A safe upstream patch must:

1. Introduce a dedicated pre-injection event at the point after activation candidates are known but before any World Info text/sections are committed to the returned prompt.
2. Pass generation identity and the activated-entry representation needed to filter every output channel (before/after text, depth entries, examples, Author's Note entries, outlets, and activated-entry notifications).
3. Require an explicit authorization result when strict enforcement is engaged. The default decision must be deny; an exception swallowed by EventEmitter must not turn into allow.
4. Ensure denied entries are removed from every prompt output channel, not merely from the observational activated-entry event.
5. Keep the final text/chat prompt-ready checks as defense in depth, and verify the actual outbound HTTP request bodies for both provider families.

A patch that only removes entries from `allActivatedEntries` is insufficient: the already assembled `worldInfoBefore` and `worldInfoAfter` strings and the other prompt arrays can still contain the content.

## NarrativeWorkbench integration state

The repository currently has a server-side authoritative World Info snapshot reader, policy registry/loader/writer, Adapter authorization bridge, final dispatch fence and POV mapping recheck. These pieces support a trusted dispatch path, but the native SillyTavern generation path does not yet call that trusted dispatcher.

The policy lock is a cooperative filesystem lock. The implementation now routes trusted worker POV mapping mutations through that lock and includes a pinned host patch that wraps native SillyTavern World Info edit/import/delete routes with the same lock. The patch also adds the pre-injection event and the extension consumer/server authorization route. These host changes are patch artifacts only until applied to an isolated 1.20.1 checkout and runtime-tested. Direct Adapter calls in processes with NOVELFORGE_WORLD_INFO_POLICY_REGISTRY_PATH configured now acquire the same lock inside the public Adapter method; a separately launched Adapter process without that environment path still bypasses it. The lock is released after the authorization response rather than held through the provider's final outbound HTTP request. Do not claim complete generation-lifetime cross-store serialization or production enforcement yet.

## Local runtime requirements

The source audit is not a local runtime test. Before enabling strict ACL in a user's ST installation, test on an isolated copy of SillyTavern 1.20.1 with its supported Node runtime and actual plugin loader. Verify:
- clean install and startup with server plugins enabled;
- authenticated user/world directory resolution;
- strict policy allow, deny, unavailable Core, malformed response and listener failure;
- both Chat Completion and Text Completion prompt payloads;
- concurrent generation identities and policy/mapping changes during generation;
- graceful shutdown and process-kill recovery;
- no secret sentinel in any provider request or prompt channel after denial.

Do not patch a user's active SillyTavern installation automatically. Keep the upstream patch explicit, version-pinned, reversible and accompanied by a backup/restore procedure.


## Implementation update — 28.12.2026

The repository now contains a source patch at
`patches/sillytavern-1.20.1/0001-world-info-preinjection.patch`, pinned to
`591f1eb`. It adds an opt-in awaited event inside `checkWorldInfo()`
immediately before the activated-entry map is expanded into prompt channels.
The host patch clears the map unless the extension consumer sets an explicit
matching authorization decision. The patch also wraps native World Info
edit/import/delete routes with the same registry lock.

The frontend exposes an off-by-default strict ACL toggle. Its consumer resolves
the active character and branch, loads complete active books, and calls the
authenticated server route. That route checks the authenticated user's
on-disk snapshots, server-owned policy registry and SQLite POV mapping under
the shared writer fence. Group chats and incomplete identity deny all entries.

The Adapter Field Registry and World Info Policy Registry are separate files.
`NOVELFORGE_REGISTRY_PATH` remains the field-schema input consumed by the
Adapter. `NOVELFORGE_WORLD_INFO_POLICY_REGISTRY_PATH` is the dedicated absolute
policy path used by the Node registry loader, Python mapping writer and patched
SillyTavern native file writers. The plugin initializes a missing policy file
to an empty version-1 registry without replacing an existing file.

Added tests cover authorization decision mapping, route validation, changed
host files during revalidation, lock contention and structural patch hunk
counts. The automated CI suite passed these tests, applied the patch to a
disposable checkout of the exact pinned source, and syntax-checked the patched
host files. The patch has not yet been applied to or exercised in a running
SillyTavern installation. Direct Adapter processes without the policy path
and generation-lifetime serialization through provider HTTP dispatch remain
blockers.
