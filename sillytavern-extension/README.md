# SillyTavern NovelForge frontend extension

Install this folder as `public/scripts/extensions/third-party/novelforge` in SillyTavern 1.20.1 / 1.20.2. The extension's current source audit target is 1.20.1/1.20.2; do not assume compatibility with older 1.19 lorebook serialization. The local server bridge in `plugins/novelforge/sillytavern-server-plugin` must also be installed and enabled.

After restarting ST, open Extensions → NovelForge and enable “Capture writing generations as Candidates”. Choose Novel, Co-writer, Universal or RP. RP mode validates and persists allowed state changes through strict orchestration but deliberately creates no manuscript Candidates.

When enabled, the extension:
- creates a stable NovelForge story/branch identity and a default Freeform document identity in the current chat metadata;
- captures streaming output snapshots before ST cleanup when available;
- captures the supported BEFORE_REGEX message text as a fallback and records its lower capture fidelity;
- creates a Candidate for the selected Freeform, Scene or Chapter target after finalized assistant message receipt;
- forwards edit, swipe, swipe-delete and message-delete lifecycle events to the local Adapter;
- never accepts a Candidate automatically and makes no Canon changes during writing Candidate creation;
- in RP mode, persists only validated state-bearing output and does not create manuscript drafts.

Capture fidelity is stored in Candidate metadata:
- stream_snapshot_pre_cleanup: ST's current cumulative stream text before cleanUpMessage/Regex;
- stored_pre_regex: the BEFORE_REGEX formatting-hook text, after ST cleanup but before custom Regex;
- stored_message_fallback: the chat message text if no BEFORE_REGEX snapshot was observed.

The extension includes a basic target selector and Candidate list with explicit Review, Reject and Accept actions. It does not yet provide in-place Candidate editing or a Canon-proposal review UI. It creates a default Freeform document per chat, or writes to the selected existing Scene/Chapter. The Candidate list and Review/Reject/Accept actions work for all three target types.

All API calls are same-origin to /api/plugins/novelforge and use ST request headers. No cloud service or extra model call is used.

## Compatibility and security boundary

The current source-audit target is SillyTavern 1.20.1 / 1.20.2. ST 1.20 changed World Info character/tag/persona filter serialization; a 1.19 installation cannot safely read that newer format after downgrade. Back up lorebooks before changing ST versions.

Native World Info ACL is available only when the exact pinned SillyTavern 1.20.1/1.20.2 host patch in `patches/sillytavern-1.20.1/0001-world-info-preinjection.patch` (and identical 1.20.2 patch) has been applied. The patch adds an awaited `WORLD_INFO_PRE_INJECTION` event before the host builds any output channel from activated entries. This extension's consumer loads the complete active books, sends them to the authenticated server authorization route, and sets the mutable decision to allow only when the server returns a matching successful authorization. The host patch defaults to deny and removes all activated entries if the consumer is absent or fails.

SillyTavern 1.20.0 release notes recommend Node.js 26.15.1 or newer. The extension currently declares Node.js >=20, which is a package-engine floor, not a statement that every supported runtime has been tested. Live runtime verification remains required.

### Native World Info runtime observation (P0 groundwork)

The extension now observes `WORLD_INFO_ACTIVATED` and extracts the active ST 1.20.x context from the runtime API: `characterId` → `characters[id].name/avatar`, `tagMap[character.avatar]` → tag IDs, and the live `user_avatar` export from `personas.js`. It records only the activated entry UIDs and this context in transient memory; it does not persist lore text or claim authorization. Group chats are explicitly marked incomplete rather than guessing which member is the effective POV. Missing/malformed runtime state is also incomplete. This is an input-mapping primitive, not an ACL enforcement path: no NovelForge POV UID mapping or provider-boundary denial is implemented yet.

### Prompt security boundary (SillyTavern 1.20.1/1.20.2)

SillyTavern exposes awaited, mutable prompt-ready events for text and chat completion, but they run after native World Info assembly. They do not provide a stable generation identifier that safely links the earlier World Info activation event to a particular outgoing request. Parallel and quiet generations make a global “last activation” cache unsafe, so the implementation does not use a “last activation” cache for authorization. Native World Info filtering instead uses the pinned host pre-injection event and the current generation's activated-entry set. It is available only after applying the patch and enabling the strict setting. The patched backend provider boundary now has a CI wire fixture for Chat/Text Completion, streaming and non-streaming, with actual mock-provider body capture; its authorization receipt is synthetic, not a browser-to-production-Adapter/SQLite ACL proof.

### Strict native World Info ACL (patched 1.20.1/1.20.2)

The **Enforce native World Info ACL** setting is off by default and remains disabled in the UI unless the patched host event is detected. Apply the version-pinned host patch first; do not enable this setting on an unpatched SillyTavern installation. With strict mode enabled, unsupported group-chat identity, missing POV mapping, unavailable Core, malformed responses, changed host snapshots, an empty/unprovisioned policy registry, or lock contention deny all activated World Info for that generation.

The server authorization route creates a one-shot generation receipt. The patched Chat/Text Completion backend guard revalidates the host snapshots, policy registry and POV mapping under the shared lock, validates the final serialized provider-bound request body, strips the internal envelope, and holds the lock until the Express response finishes/closes or the request aborts. Native World Info edit/import/delete routes use the same lock. Public Adapter POV-mapping mutation fails closed when NOVELFORGE_WORLD_INFO_POLICY_REGISTRY_PATH is absent; direct SQLite/private unfenced writes and separately launched processes configured with different absolute registry paths remain outside the supported protocol. CI exercises this provider-wire path with a synthetic authorization receipt. Browser-driven extension propagation, production SQLite ACL, the user's actual provider/KoboldCPP and live Windows install/rollback remain acceptance gates; strict mode is not yet a blanket production security guarantee.

## Refreshed compatibility notes (28.12.2026)

- SillyTavern source audit targets: **1.20.1 and 1.20.2**; both version-pinned host patches are checked, and native-loader/provider-wire smoke jobs pass for both releases. The 1.20 World Info character/tag/persona filters use changed serialized data; do not promise 1.19 downgrade compatibility.
- Pinned SillyTavern 1.20.2 `package.json` declares **Node.js >=20**. Both CI runtime smokes use Node.js 22.24.0; this does not establish the user's installed runtime.
- KoboldCpp release baseline: **1.127.1**.
- LM Studio release baseline: **0.4.32 build 3**.
- Python 3.15.3 is available, but CI remains on Python 3.14 until dependency and runtime validation is completed.

These are release/source audit baselines, not evidence of the versions installed on the user's Windows machine. Native World Info ACL remains unavailable on an unpatched host; the repository's pinned patch must be applied and tested before strict mode is enabled.