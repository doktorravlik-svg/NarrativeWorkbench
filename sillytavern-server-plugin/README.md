# SillyTavern 1.19.1 server bridge

This folder is a server-side plugin for the NovelForge repository. It starts one persistent Python worker and exposes authenticated same-origin routes under /api/plugins/novelforge.

## Installation

1. Place the server-plugin directory (the folder containing `index.mjs` and `package.json`) at `plugins/novelforge` in SillyTavern, so `plugins/novelforge/index.mjs` exists. The ST plugin loader only scans one level deep (`plugins/<dir>/index.mjs` or `plugins/<dir>/package.json` `main`), so copying the whole repository into `plugins/novelforge` (which nests `index.mjs` under `sillytavern-server-plugin/`) will not load. Copy/symlink the contents of `sillytavern-server-plugin/` into `plugins/novelforge/` while testing on the isolated development branch.
2. Ensure Python 3.10+ is available to the ST server process. On Windows, set NOVELFORGE_PYTHON if the executable is not named python.
3. In SillyTavern config.yaml, enable `enableServerPlugins: true`. Server plugins are disabled by default in ST 1.19.1. Enabling server plugins permits trusted server-side code to execute inside the ST process; install only code you trust.
4. Restart SillyTavern. The plugin creates its SQLite database under DATA_ROOT/novelforge/novelforge.sqlite3 by default.

Optional environment overrides:
- NOVELFORGE_REPO_ROOT: absolute path to the NovelForge repository root (required when copying plugin files into SillyTavern's plugins/novelforge directory; defaults to the plugin's parent directory when kept inside the repository)
- NOVELFORGE_PYTHON: Python executable
- NOVELFORGE_DB_PATH: SQLite database path
- NOVELFORGE_REGISTRY_PATH: field Registry JSON path
- NOVELFORGE_PROVIDERS_PATH: provider configuration JSON path (defaults to repository data/providers.json; if absent, the built-in KoboldCPP environment configuration is used)

## API

- GET /api/plugins/novelforge/health
- POST /api/plugins/novelforge/world-info/snapshot with `{ name }` (reads the current authenticated user's server-side lorebook file; returns a file-content revision and per-entry UID/content digests)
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

This is the local backend bridge. The opt-in browser extension lives in the sibling sillytavern-extension folder and provides target selection, Candidate list/review controls, chat/swipe identity tagging and event wiring. Neither part has yet been runtime-tested inside a running ST 1.19.1 instance; the integration is not considered production-verified until the capture lifecycle acceptance tests in docs/SILLYTAVERN_1_19_1_INTEGRATION_AUDIT.md pass.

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

This is an authoritative **disk snapshot** primitive only. It is not yet a
World Info prompt-injection veto: SillyTavern 1.19.1 emits
`WORLD_INFO_ACTIVATED` after building the activated prompt sections, so that
notification cannot safely remove unauthorized entries from the prompt. The
extension must not claim native World Info ACL enforcement until an upstream
pre-injection hook or an equivalent supported host integration exists.
