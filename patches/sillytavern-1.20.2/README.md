# SillyTavern 1.20.2 host patch

Target exactly: `SillyTavern/SillyTavern@ee4bd4fd7bcafc58e35bbad0df2af8b8498859e4` (release 1.20.2).

Identical to the 1.20.1 patch: none of the seven patched host files
changed between 1.20.1 (`591f1ebe`) and 1.20.2 (`ee4bd4fd`). Verified via
the GitHub compare API on 2026-12-29 (31 changed files; patched files
absent from the diff). The 1.20.2 release contains bug fixes (chat
integrity check on timestamp-only changes, group chat options, TTS
paragraphs, video background, CORS proxy, chat export, security fixes)
but does not touch any patched file, so this patch applies verbatim.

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
2. Check out the exact target revision: `git checkout ee4bd4fd7bcafc58e35bbad0df2af8b8498859e4`.
3. From the SillyTavern repository root, verify and apply:

   ```bash
   git apply --check --unidiff-zero /path/to/NarrativeWorkbench/patches/sillytavern-1.20.2/0001-world-info-preinjection.patch
   git apply --unidiff-zero /path/to/NarrativeWorkbench/patches/sillytavern-1.20.2/0001-world-info-preinjection.patch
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

## Rollback

Stop SillyTavern first. From the exact pinned checkout, verify and reverse the
patch:

```bash
git apply -R --check --unidiff-zero /path/to/NarrativeWorkbench/patches/sillytavern-1.20.2/0001-world-info-preinjection.patch
git apply -R --unidiff-zero /path/to/NarrativeWorkbench/patches/sillytavern-1.20.2/0001-world-info-preinjection.patch
git diff --check
```

If the checkout contains unrelated local changes, do not use a blanket
`git reset` or `git checkout -- .`. Restore only the backed-up files changed
by this patch, or use a clean disposable checkout to verify rollback first.

## Verification boundary

This is a source patch artifact, not evidence that it has been applied to a
running ST installation. Run `git apply --check`, the host's test suite and
the NarrativeWorkbench integration tests on the exact pinned source before
using strict mode. The pre-injection authorization returns a one-shot, process-local
receipt. The pinned host patch carries its generation ID to the final Chat
Completion or Text Completion backend route. The generation-local snapshot binds
the receipt to the chat ID and character avatar; the extension rechecks chat and
branch identity after asynchronous setup and book loading. The server plugin
revalidates the authorization, POV mapping revision, policy-registry digest and
host snapshots under the shared policy fence. It scans the incoming body and,
after SillyTavern prompt transformations, the final serialized Chat Completion
provider body and final serialized Text Completion payload for denied entry content.
The internal receipt is removed before provider forwarding, and the fence is
held through the Express response `finish` or `close` event (including streaming).

Strict World Info enforcement is intentionally limited to Text Completion
and the common Chat Completion dispatch sources OPENAI, OPENROUTER and CUSTOM.
Other Chat Completion provider branches are rejected at the backend boundary
because they use separate transport helpers and do not share the final common
payload-validation point. If authorized World Info is present while another
generation API is selected, the patched host aborts the generation rather
than silently bypassing the provider guard. The receipt is one-use and
process-local; a server restart, missing receipt, changed mapping, changed
policy, changed host snapshot, malformed request, or lock contention denies
the request. The content scan is deliberately conservative and can reject a
request if identical denied text was independently included elsewhere.

A dedicated CI runtime test now boots the exact pinned SillyTavern 1.20.2
source through its native plugin loader, starts the real NovelForge server
plugin and worker, and sends Chat Completion and Text Completion requests to a
local mock HTTP provider. It captures the actual outbound request bodies for
streaming and non-streaming paths and verifies that allowed text reaches the
provider, denied sentinel content does not, and the internal authorization
envelope is removed. The test uses an isolated CI-only plugin fixture with a
synthetic worker authorization result: it validates the real host backend
routes, provider guard, final serialization and wire boundary, but it does not
prove browser extension propagation or real Adapter/SQLite ACL decisions.
Those end-to-end authorization gates and a real user installation remain
required before production readiness. Every separate Adapter process
that can mutate POV mappings must set the same absolute
`NOVELFORGE_WORLD_INFO_POLICY_REGISTRY_PATH`; the public Adapter mutation method
now fails closed when that path is absent.
