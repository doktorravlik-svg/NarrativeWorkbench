## Implementation update — 29.12.2026 (Stage 1D live proof)

The pinned host patch was applied to a disposable SillyTavern 1.20.1 checkout
(`591f1ebe607ef8939317be695b4c6235b98ae4fc`) on Windows (Node 26.15.0, Python
3.14.11, Adapter 0.2.3.0-rc1, schema 0.2.10) and exercised by
`tools/test_sillytavern_runtime.mjs` through the native plugin loader:

- The production `/api/plugins/novelforge/world-info/authorize` route was
  provisioned with a real Adapter branch, explicit POV mapping and policy
  registry entry by `tools/st_world_info_live_fixture.py`; it authorized only
  the allowed entry and the production provider guard forwarded a real Chat
  Completion request to a local capture-provider with the allowed fact and no
  denied sentinel or internal envelope.
- One-shot receipt replay was rejected, a host World Info file change between
  authorization and provider dispatch failed closed (TOCTOU), and an
  overlapping generation was fenced without reaching the provider.
- A client abort (`AbortController`) on a delayed provider request released the
  World Info policy lock after the patched ST provider branch stopped removing
  Node's socket close listeners for guarded requests (`request.novelforgeWorldInfoGuardActive`).
- Fixture-guard live captures covered Chat Completion and Text Completion,
  streaming and non-streaming, unenveloped/quiet pass-through, denied
  sentinel rejection and receipt replay rejection.
- The plugin startup preflight now requires the Adapter worker to report the
  exact same canonical `NOVELFORGE_WORLD_INFO_POLICY_REGISTRY_PATH`; Python and
  Node canonicalization agree across processes (junction/symlink test) and the
  worker `health` response exposes the canonical path.
- Operator lock recovery now uses exact BigInt file identities (returned as
  decimal strings) so Windows 64-bit inodes outside the safe-integer range do
  not make recovery impossible; the recovery CLI validates decimal identity
  strings and the Windows recovery tests pass.
- `tools/run_local_acceptance.bat st <disposable-ST>` with
  `NF_CONFIRM_DISPOSABLE_ST=YES` completed a real Windows CMD run (exit 0);
  `git apply -R --unidiff-zero` and `git diff --exit-code` — clean tracked
  checkout and diff.
- **SillyTavern 1.20.2 support**: A dedicated host patch for 1.20.2 (`ee4bd4fd7bcafc58e35bbad0df2af8b8498859e4`) is available in `patches/sillytavern-1.20.2/0001-world-info-preinjection.patch` and verified to apply verbatim to the 1.20.2 source (`ee4bd4fd7bcafc58e35bbad0df2af8b8498859e4`). The patch applies verbatim because none of the seven patched host files changed between 1.20.1 and 1.20.2. The 1.20.2 release contains bug fixes (chat integrity check on timestamp-only changes, group chat options, TTS paragraphs, video background, CORS proxy, chat export, security fixes) but does not modify the patched host files. The patch applies verbatim to 1.20.2, and CI verification confirms the patch applies cleanly to the 1.20.2 source.

Still open and not claimed: loading the browser extension in a real ST browser
session, browser-to-Adapter ACL acceptance, and live user-environment
KoboldCPP/OpenAI-compatible provider captures. Native ST World Info ACL
therefore remains **not enforced** outside the verified topology/tests above.