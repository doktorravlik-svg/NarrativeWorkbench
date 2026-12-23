# NovelForge Core 2.2.4 + Adapter 0.1.26.0-rc1 (Schema 0.1.26)

NovelForge is a local-first authoring workspace designed primarily for long-form fiction, novels, interactive storytelling and roleplay. The model proposes prose; Core defines narrative rules; Adapter provides context, memory, validation and storage. The author remains in control: a Draft is not Accepted Canon, and candidates do not become part of the accepted manuscript until explicitly accepted.

KoboldCpp is supported directly in standalone mode; SillyTavern is an optional interface/integration.

**README languages:** [English](README.en.md) · [Українська](README.uk.md) · [Русский](README.md)

## Current status — 2026-12-23

Adapter 0.1.26.0-rc1 / Schema 0.1.26. The exact code HEAD `9bb683684305e17d5f012c2c16c9570635176ad3` passed all three GitHub Actions workflows:

- Adapter Push: `51359435524` — SUCCESS.
- Adapter PR: `51359448451` — SUCCESS.
- UI visual E2E: `51359448359` — SUCCESS.

The Adapter workflow includes Windows cross-process storage, full regression, compatibility checks and contract smoke tests.

The 0.1.26 Summary Queue uses the existing SQLite `memory_outbox`; it does not introduce a second database or canonical store. Summary generation is pinned to a provider/model and an immutable accepted-Draft source. Source identity, content hash, object lifecycle and branch version are checked before a Summary Projection is committed atomically with task completion. Replacing an accepted Draft cancels superseded Summary work. Accepting a scene Draft also cancels queued, retrying or leased chapter Summary tasks for its parent chapter; stale worker completions are rejected.

**Not yet implemented:** automatic chapter Summary regeneration from an aggregate manifest of all current accepted scene Drafts. Eager invalidation hooks for every archive/delete/move/split/merge lifecycle path also remain open. A Summary is a derived projection, not Canon.

See the [Summary Queue user guide (Russian)](docs/SUMMARY_QUEUE_USER_GUIDE_RU.md), [technical contract](docs/DURABLE_SUMMARY_QUEUE_0.1.26.md), and [development plan](PLAN2.md).

PR #3 remains open and unmerged. The `main` branch has not been modified. The documentation commits made after the verified code HEAD require their own CI run; the workflow results above apply to the stated code HEAD.

## What NovelForge provides

- Structured manuscript hierarchy: projects, books, chapters and scenes.
- Branch-aware writing with immutable Draft versions and explicit acceptance.
- Canon proposals and controlled application, separate from manuscript Drafts.
- Continuity and knowledge-boundary tools, including branch/POV-aware context controls.
- AI-assisted scene and chapter drafting, revision and planning.
- Local SQLite persistence, diagnostics and recovery-oriented workflows.
- KoboldCpp standalone support and optional SillyTavern integration.
- Manuscript export to Markdown, plain text, standalone HTML, EPUB, DOCX and PDF.

Project data is stored locally in SQLite. If a remote inference provider is selected, prompts and context sent to it are subject to that provider's data-handling policies.

## Repository map

| Path | Purpose |
|---|---|
| `NovelForge_v2.2.4.json` | Narrative Core prompt modules and ordering metadata. |
| `novelforge_contract.schema.json` | Machine-readable contract schema. |
| `novelforge_fields.registry.json` | Field registry and scope defaults. |
| `novelforge_adapter/` | Modular SQLite Adapter implementation. |
| `novelforge_runtime/` | Standalone runtime, provider integration, CLI and local authoring UI/API. |
| `sillytavern-extension/` | Optional SillyTavern browser extension. |
| `sillytavern-server-plugin/` | Optional local server plugin and worker bridge. |
| `tests/` | Adapter, migration, lifecycle, compatibility and UI tests. |
| `docs/` | Technical contracts, user guides, plans and audit notes. |
| `examples/` | Reference fixtures and sample projects. |

## Installation

From a repository checkout:

```bash
python -m pip install -e .
```

If installing runtime dependencies separately:

```bash
python -m pip install "requests>=2.34.0" "jsonschema>=4.23.0" "json-repair>=0.64.10" "mistune>=3.1.0"
```

## Quick start

Run the main regression suite:

```bash
python test_novelforge_complete.py
```

Run the Adapter tests using the repository's documented test commands and environment. GitHub Actions is the authoritative shared CI record; do not interpret an older workflow result as validation of later commits.

For the fictional reference project, start with [Estaran reference project](examples/estaran_reference_project.json), its [technical notes](docs/ESTARAN_REFERENCE_PROJECT.md), and the [Russian walkthrough](docs/ESTARAN_REFERENCE_GUIDE_RU.md).

## Design guarantees and boundaries

- SQLite is the canonical store; there is no parallel canonical database.
- Draft content and Accepted Canon are separate states.
- Background workers never apply Canon directly; extracted facts become proposals for review.
- Durable queue payloads are bounded and treated as untrusted input.
- Provider calls run outside SQLite transactions.
- Worker results must pass source, lease, schema and lifecycle validation before persistence.
- Summary projections do not replace source Drafts or establish Canon.
- Branch and POV access controls must be enforced by the Adapter, not trusted to prompt text alone.

## Contributing and project status

Use the active working branch `work/novelforge-output-contract-e1-e8` for the current PR #3 work. Do not force-push, rebase or merge into `main` without explicit authorization. Update `PLAN2.md`, `Plan.md` and relevant user/technical documentation alongside implementation changes. Report tests as passed only when the exact commit has corresponding successful CI or reproducible local output.
