# SillyTavern server bridge (compatibility target: 1.20.1 / 1.20.2)

This folder is a server-side plugin for the NovelForge repository. It starts one persistent Python worker and exposes authenticated same-origin routes under /api/plugins/novelforge.

## Installation

1. Place the server-plugin directory (the folder containing `index.mjs` and `package.json`) at `plugins/novelforge` in SillyTavern, so `plugins/novelforge/index.mjs` exists. The ST plugin loader only scans one level deep (`plugins/<dir>/index.mjs` or `plugins/<dir>/package.json` `main`), so copying the whole repository into `plugins/novelforge` (which nests `index.mjs` under `sillytavern-server-plugin/`) will not load. Copy/symlink the contents of `sillytavern-server-plugin/` into `plugins/novelforge/` while testing on the isolated development branch.
2. Ensure Python 3.10+ is available to the ST server process. On Windows, set NOVELFORGE_PYTHON if the executable is not named python.
3. In SillyTavern config.yaml, enable `enableServerPlugins: true`. Server plugins are disabled by default in SillyTavern unless enabled in the installed version's configuration. Enabling server plugins permits trusted server-side code to execute inside the ST process; install only code you trust.
4. Restart SillyTavern. The plugin creates its SQLite database under DATA_ROOT/novelforge/novelforge.sqlite3 by default.

Optional environment overrides:
- NOVELFORGE_REPO_ROOT: absolute path to the NovelForge repository root (required when copying plugin files into SillyTavern's plugins/novelforge directory; defaults to the plugin's parent directory when kept inside the repository)
- NOVELFORGE_PYTHON: Python executable
- NOVELFORGE_DB_PATH: SQLite database path
- NOVELFORGE_REGISTRY_PATH: Adapter Field Registry JSON path
- NOVELFORGE_WORLD_INFO_POLICY_REGISTRY_PATH: separate server-owned World Info policy registry (defaults to DATA_ROOT/novelforge/world-info-policy-registry.json; initialized as an empty version-1 policy registry if absent; an empty registry authorizes no entries, so explicit per-branch policies must be provisioned before enabling strict mode)
- NOVELFORGE_PROVIDERS_PATH: provider configuration JSON path (defaults to repository data/providers.json; if absent, the built-in KoboldCPP environment configuration is used)

## API

- GET /api/plugins/novelforge/health
- POST /api/plugins/novelforge/world-info/snapshot with `{ name }` (reads the current authenticated user's server-side lorebook file; returns a file-content revision and per-entry UID/content digests)
- POST /api/plugins/novelforge/world-info/authorize with a generation ID, branch UID, active character avatar and complete candidate books (server re-reads the authenticated user's disk snapshots, loads server-owned policy, rechecks the SQLite POV mapping and performs the Adapter ACL check under the shared writer fence)
- POST /api/plugins/novelforge/rpc with { op, args }

The route is mounted by the ST server plugin loader after its login middleware. Browser requests must use ST's same-origin request headers, including its CSRF token. Do not expose this route on a public interface or add CORS.

## Worker model

- One persistent Python worker owns the SQLite Adapter connection.
- Requests use newline-delimited JSON over stdin/stdout; stderr is reserved for diagnostics.
- The Adapter worker serializes database operations and never starts a model or makes provider requests.
- The separate queue runner polls the durable outbox, starts one provider-inference child at a time and renews its lease while the child runs.
- Inference uses the shared provider-neutral NovelForge transport (KoboldCPP or configured OpenAI-compatible provider); it runs outside SQLite transactions and returns validated Proposal candidates only.
- Only explicitly allowlisted operations are accepted.
- The browser must never access the SQLite file directly. The allowlisted operations include strict RP orchestration, Freeform and Scene/Chapter Candidate creation, target discovery, Candidate listing/review/rejection/acceptance, message/swipe lifecycle notifications, and durable memory queue operations (enqueue/claim/heartbeat/retry/quarantine/complete/cancel/replay).

## Current limitation

This is the local backend bridge. The opt-in browser extension lives in the sibling sillytavern-extension folder and provides target selection, Candidate list/review controls, chat/swipe identity tagging and event wiring. Dedicated CI jobs boot pinned ST 1.20.1 and 1.20.2 through their native server-plugin loaders, verify the plugin routes and persistent worker, then drive the patched Chat/Text Completion backend routes (streaming and non-streaming) into a local mock provider and inspect the actual provider-bound bodies. The wire fixture uses a synthetic authorization receipt: it does not load the browser extension or prove browser-to-production-Adapter/SQLite ACL decisions. Real browser, local provider and Windows installation acceptance remain open.

## Memory extraction runner

The runner is started by the server plugin and claims at most one task at a time. The Python inference child loads the configured provider through the same provider factory used by Standalone NovelForge; it does not create a second provider implementation or access the Adapter database. A 30-second heartbeat keeps the 120-second lease alive. If the lease is lost, the result is discarded. On graceful plugin shutdown, in-flight work is stopped and the lease is allowed to expire so another process can retry it.

The default provider file is `data/providers.json` under the repository root. Set `NOVELFORGE_PROVIDERS_PATH` when the SillyTavern installation stores provider configuration elsewhere. If no provider file exists, the shared provider loader falls back to the configured KoboldCPP environment defaults. Do not put API keys in command-line arguments or task payloads; use the provider config's `api_key_env` mechanism.

This first runner is intentionally serial. It is an integration slice, not a production readiness claim: provider/model identity pinning across retries, operator enable/disable/status controls, live KoboldCPP abort verification and Windows SillyTavern runtime tests remain open.


## World Info host snapshot boundary

The `/world-info/snapshot` route reads the lorebook file from
`request.user.directories.worlds` on the SillyTavern server. It does not trust
a browser-provided revision, does not accept a filesystem path from the caller,
and rejects traversal, symlinks outside the user's worlds directory, malformed
books, oversized files and snapshots changed during the read. The file revision
is SHA-256 of the exact JSON bytes; each entry digest uses the Adapter's
`[uid, content]` canonical payload.

This is an authoritative **disk snapshot** primitive, not a veto by itself.
The repository now includes version-pinned 1.20.1 and 1.20.2 host patches. The
1.20.1 patch is at `patches/sillytavern-1.20.1/0001-world-info-preinjection.patch`
and the identical 1.20.2 patch is at
`patches/sillytavern-1.20.2/0001-world-info-preinjection.patch`.
Until the matching patch is applied to the SillyTavern source and the
host/runtime acceptance tests pass, the snapshot route alone must not be
treated as native World Info ACL enforcement.
`WORLD_INFO_ACTIVATED` remains observational and fires after prompt assembly.


## Compatibility baseline (28.12.2026)

The current source-audit targets are SillyTavern **1.20.1** (`591f1ebe607ef8939317be695b4c6235b98ae4fc`) and **1.20.2** (`ee4bd4fd7bcafc58e35bbad0df2af8b8498859e4`). The seven patched host files did not change between these revisions, and the version-specific 1.20.2 patch applies verbatim. The separate 1.20.2 native-loader/provider-wire CI job passed in Actions run `53274779890`; this proves the pinned disposable runtime fixture, not the user's live installation. Version 1.20 changed World Info character/persona filter semantics and serialized filter data; do not assume a 1.19 lorebook can be round-tripped through a newer host and then downgraded. Keep a backup before changing ST versions.

The server plugin does not modify SillyTavern core automatically. The
separate patch artifact at
`patches/sillytavern-1.20.1/0001-world-info-preinjection.patch` adds the
pre-injection hook and shared native-writer fence for the exact audited source.
Without applying that patch, native prompt assembly is not intercepted and
strict native ACL is unavailable. `WORLD_INFO_ACTIVATED` itself remains
observational: `getWorldInfoPrompt()` receives assembled sections before
emitting that event.

Other compatibility baselines tracked by the project (not proof of the user's installed versions): KoboldCpp 1.127.1; LM Studio 0.4.32 build 3; Python 3.14.11 for the CI/runtime baseline. Python 3.15.3 is available, but this project has not yet validated it as a runtime target. The pinned 1.20.2 package declares Node.js >=20; both native-loader/provider-wire smoke jobs ran successfully on Node.js 22.24.0. Upstream 1.20.0 release notes recommend Node.js 26.15.1 or newer, so verify the user's actual Node runtime before claiming live Windows compatibility.


## Refreshed compatibility notes (28.12.2026)

- SillyTavern source audit targets: **1.20.1 and 1.20.2**; both version-pinned patches and both native-loader/provider-wire smoke jobs are verified. The 1.20 World Info character/tag/persona filters use changed serialized data; do not promise 1.19 downgrade compatibility.
- Pinned SillyTavern 1.20.2 `package.json` declares **Node.js >=20**. The native-loader/provider-wire CI smokes use Node.js 22.24.0; this does not establish the user's installed runtime.
- KoboldCpp release baseline: **1.127.1**.
- LM Studio release baseline: **0.4.32 build 3**.
- Python 3.15.3 is available, but CI remains on Python 3.14 until dependency and runtime validation is completed.

These are release/source audit baselines, not evidence of the versions installed on the user's Windows machine. Native World Info ACL remains unavailable on an unpatched host; the repository's pinned patch must be applied and tested before strict mode is enabled.

## Batch snapshot API

POST `/world-info/snapshots` with `{ names: ["Book A", "Book B"] }`. Reads only the authenticated user's worlds directory, rejects duplicate names and sets over 64 books, preserves requested order, and returns no partial result on failure. This is an authoritative disk read, not a native prompt veto or provider dispatch fence.


## World Info policy lock diagnostics

GET `/api/plugins/novelforge/world-info/policy-lock` reports a read-only state for the server-owned policy lock. New locks carry a versioned owner record (`pid`, `host`, random `nonce`, and creation time) written and synced by Node, Python and the patched native ST writer. The diagnostic reports the lock's device/inode identity and whether the owner PID is alive, definitely absent, or unknown on the same host. It never removes or replaces a lock. A `stale_candidate` is only eligible for explicit recovery when the owner record is valid, the host matches and the PID is definitely absent; unknown/legacy records are never recoverable through the tool.


After stopping every SillyTavern and Adapter process that can use the registry, an operator may recover a verified stale lock using the exact `dev`, `ino` and owner `nonce` returned by the diagnostic. `dev` and `ino` are exact decimal strings (64-bit file identities can exceed the JavaScript safe-integer range on Windows):

```powershell
node tools/recover_world_info_policy_lock.mjs "C:\path\to\world-info-policy-registry.json" <dev> <ino> <owner-nonce>
```

The CLI takes an exclusive `.recovery` coordination lock, reopens and rechecks the policy lock, requires the same-host owner PID to be definitely absent, and unlinks only the exact file identity and nonce confirmed by the operator. It does not modify registry contents. It refuses live/unknown owners, changed files, legacy lock formats and concurrent recovery. Every attempt (recovered or refused) appends a JSON line to `<registry>.lock.recovery-audit.jsonl` next to the lock with the exact expected identity, outcome, owner and refusal reason. If a recovery process itself is interrupted and leaves a `.recovery` file, stop and investigate it manually; the tool never auto-reclaims that file. This procedure is intended for local filesystems, not shared network paths. Never delete a lock based only on its age or a reused PID.


## Shared World Info POV mapping writer fence

The trusted server plugin exports an internal `updateTrustedWorldInfoPovMapping(input)`
entry point. It sends a private worker operation that acquires the same
`NOVELFORGE_WORLD_INFO_POLICY_REGISTRY_PATH + '.lock'` exclusive file used by policy writes and
the dispatch fence, then performs the SQLite branch/version/revision CAS.
The operation is not exposed through the public `/rpc` allowlist or an HTTP route.
Lock acquisition fails closed if another dispatch or policy writer owns it.
An abandoned lock remains operator-only; no age/PID takeover is attempted.

This section describes the pre-host-patch state. The pinned 1.20.1 patch now
wraps native World Info edit/import/delete routes, and the public Adapter POV
mapping method also acquires the shared lock whenever NOVELFORGE_WORLD_INFO_POLICY_REGISTRY_PATH
is configured. Separate Adapter processes without that environment variable
still bypass the lock.


## Patched native World Info authorization

The version-pinned host patch is in
`patches/sillytavern-1.20.1/0001-world-info-preinjection.patch`. It adds the
pre-injection event and places native edit/import/delete operations under the
same exclusive `NOVELFORGE_WORLD_INFO_POLICY_REGISTRY_PATH + '.lock'` file fence used by the
plugin. During initialization the plugin publishes its resolved registry path
to the SillyTavern process environment so the patched host writer uses the
same path even when the plugin selected its default.

The authenticated `/world-info/authorize` route is deliberately not a public
RPC operation. It ignores client-supplied policy and revision data, reads
authoritative per-user World Info snapshots from disk, and calls the private
worker authorization operation. It holds the cooperative writer fence during
the two-pass snapshot/policy/mapping revalidation. The extension consumer
defaults to deny and the host patch removes all activated entries if
authorization is absent or unsuccessful.

This does not yet establish generation-lifetime serialization through the
final provider HTTP request. Direct Adapter processes without NOVELFORGE_WORLD_INFO_POLICY_REGISTRY_PATH still bypass the
shared fence. Do not claim production-grade native
World Info ACL until both gaps and the real Chat/Text Completion request tests
are closed.
