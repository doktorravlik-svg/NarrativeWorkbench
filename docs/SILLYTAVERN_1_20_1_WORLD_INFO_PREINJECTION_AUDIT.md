# SillyTavern 1.20.1 World Info pre-injection integration audit

Date: 2026-12-28  
Audited upstream revision: `SillyTavern/SillyTavern@591f1eb` (package version 1.20.1).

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

The current policy lock is a cooperative filesystem lock. SQLite POV mapping mutations do not yet acquire that same lock, and native SillyTavern World Info writers do not participate in it. A final mapping re-read narrows a race but does not make the SQLite and filesystem writes atomic with dispatch. Do not claim cross-store serialization until every relevant writer uses a shared protocol or an equivalent transactional authority.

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
