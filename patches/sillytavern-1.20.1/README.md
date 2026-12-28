# SillyTavern 1.20.1 host patch

Target exactly: `SillyTavern/SillyTavern@591f1ebe607ef8939317be695b4c6235b98ae4fc` (release 1.20.1).

The patch adds an awaited `WORLD_INFO_PRE_INJECTION` event inside
`checkWorldInfo()`, after activation scanning and **before** any prompt output
channels are assembled. It filters the canonical `allActivatedEntries` map,
so before/after text, examples, depth insertion, Author's Note entries, outlets,
and the activated-entry notification all derive from the authorized set.

It also wraps the native World Info edit, import and delete routes in the same
exclusive `NOVELFORGE_WORLD_INFO_POLICY_REGISTRY_PATH + '.lock'` protocol used by the plugin's
policy registry and SQLite POV mapping writer. Lock contention denies the
native write. Lock identity is checked before unlink; unknown or replaced locks
are not reclaimed.

## Apply on an isolated SillyTavern checkout

1. Back up the SillyTavern installation and all World Info files.
2. Check out the exact target revision: `git checkout 591f1ebe607ef8939317be695b4c6235b98ae4fc`.
3. From the SillyTavern repository root, verify and apply:

   ```bash
   git apply --check --unidiff-zero /path/to/NarrativeWorkbench/patches/sillytavern-1.20.1/0001-world-info-preinjection.patch
   git apply --unidiff-zero /path/to/NarrativeWorkbench/patches/sillytavern-1.20.1/0001-world-info-preinjection.patch
   ```

4. Install the NarrativeWorkbench server plugin and frontend extension using
   their respective READMEs. The server plugin publishes its resolved
   `NOVELFORGE_WORLD_INFO_POLICY_REGISTRY_PATH` into the ST process environment for the patched
   native writer routes.
5. Restart ST and enable **Enforce native World Info ACL** in the NovelForge
   extension only after the host patch is applied.

The plugin stores the server-owned policy registry at
`DATA_ROOT/novelforge/world-info-policy-registry.json` by default (override with
`NOVELFORGE_WORLD_INFO_POLICY_REGISTRY_PATH`). If absent, startup creates an
empty version-1 registry without overwriting an existing file. Empty means
deny-all: provision explicit branch/book/source policies before enabling strict
mode.

When strict mode is off, stock World Info behavior is unchanged. When strict
mode is on, the hook defaults to deny. Missing extension consumer, missing
active character context, unsupported group context, unavailable Core,
malformed authorization or lock contention removes all activated World Info
entries from the generation.

## Verification boundary

This is a source patch artifact, not evidence that it has been applied to a
running ST installation. Run `git apply --check`, the host's test suite and
the NarrativeWorkbench integration tests on the exact pinned source before
using strict mode. The shared lock protects authorization revalidation and
native file mutations while the authorization request is running. A remaining
generation-lifetime race between authorization response and provider HTTP
dispatch must be closed by the provider-boundary integration before claiming
complete revocation serialization or production readiness. Direct Adapter
callers that bypass the trusted worker operation also remain outside this
filesystem lock protocol.
