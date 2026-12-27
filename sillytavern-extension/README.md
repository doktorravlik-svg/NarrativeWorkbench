# SillyTavern NovelForge frontend extension

Install this folder as `public/scripts/extensions/third-party/novelforge` in SillyTavern 1.20.1. The extension's current source audit target is 1.20.1; do not assume compatibility with older 1.19 lorebook serialization. The local server bridge in `plugins/novelforge/sillytavern-server-plugin` must also be installed and enabled.

After restarting ST, open Extensions → NovelForge and enable “Capture writing generations as Candidates”. Choose Novel, Co-writer, Universal or RP. RP mode validates and persists allowed state changes through strict orchestration but deliberately creates no manuscript Candidates.

When enabled, the extension:
- creates a stable NovelForge story/branch identity and a default Freeform document identity in the current chat metadata;
- captures streaming output snapshots before ST cleanup when available;
- captures the supported BEFORE_REGEX message text as a fallback and records its lower capture fidelity;
- assigns persistent message and per-swipe UIDs and a per-swipe revision number;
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

The current source-audit target is SillyTavern 1.20.1. ST 1.20 changed World Info character/tag/persona filter serialization; a 1.19 installation cannot safely read that newer format after downgrade. Back up lorebooks before changing ST versions.

This frontend extension does not intercept native World Info prompt assembly. `WORLD_INFO_ACTIVATED` is emitted after activated sections have been assembled, and the public extension manifest hooks are lifecycle hooks rather than a supported pre-injection veto. Do not enable or advertise native World Info ACL protection through this extension. NovelForge's Adapter ACL only protects context that NovelForge itself builds.

SillyTavern 1.20.0 release notes recommend Node.js 26.15.1 or newer. The server package currently declares Node.js >=20, which is a package-engine floor, not a statement that every supported runtime has been tested. Live runtime verification remains required.


### Native World Info runtime observation (P0 groundwork)

The extension now observes `WORLD_INFO_ACTIVATED` and extracts the active ST 1.20.x context from the runtime API: `characterId` → `characters[id].name/avatar`, `tagMap[character.avatar]` → tag IDs, and the live `user_avatar` export from `personas.js`. It records only the activated entry UIDs and this context in transient memory; it does not persist lore text or claim authorization. Group chats are explicitly marked incomplete rather than guessing which member is the effective POV. Missing/malformed runtime state is also incomplete. This is an input-mapping primitive, not an ACL enforcement path: no NovelForge POV UID mapping or provider-boundary denial is implemented yet.


### Prompt security boundary (SillyTavern 1.20.1)

SillyTavern exposes awaited, mutable prompt-ready events for text and chat completion, but they run after native World Info assembly. They do not provide a stable generation identifier that safely links the earlier World Info activation event to a particular outgoing request. Parallel and quiet generations make a global “last activation” cache unsafe. This extension therefore does not claim native World Info ACL enforcement. Use NovelForge's own policy-filtered context path for protected narrative context; native World Info pre-injection protection remains a P0 integration task requiring a supported upstream hook and provider-request regression tests.
