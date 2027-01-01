# NovelForge Core 2.2.4 + Adapter 0.2.3.0-rc1 (Schema 0.2.3)

NovelForge is a local-first authoring workspace for long-form fiction, novels, interactive storytelling and roleplay. Core defines narrative rules; the Adapter owns context, memory, validation and SQLite persistence. Drafts remain separate from the accepted manuscript and Canon until explicitly accepted.

## Current status — 2026-12-27

Schema 0.2.3 / Adapter 0.2.3.0-rc1 adds explicit Ledger audience and epistemic-role fields. The migration preserves legacy rows as `visibility=character` and `epistemic_role=unspecified`; it does not infer facts, beliefs, rumors or author knowledge from old text. Character beliefs and rumors require explicit `known_by`; author knowledge requires the paired `author_only` visibility and `author_knowledge` role, plus the explicit Adapter author-correction path. Exact GitHub Actions run [#7465](https://github.com/doktorravlik-svg/NarrativeWorkbench/actions/runs/52110025444) passed: full regression suite, schema migrations, compatibility checker, contract smoke check and Windows cross-process storage. UI/browser E2E was intentionally skipped because the PLAN3 UI phase has not started. See the [epistemic contract](docs/EPISTEMIC_KNOWLEDGE_CONTRACT_0.2.3.md) and [Writing Source Access audit](docs/WRITING_SOURCE_ACCESS_AUDIT_0.2.4.md).

**Next P0 audit (2026-12-27):** Schema 0.2.3 POV ACL currently protects Ledger, but morphology/literal search does not apply the same policy to accepted Draft or Scene Note snippets. Notes, Beats, outlines, Freeform, World Info and Summary also lack one shared source-access contract. Physical deletion of author-only Ledger data needs a durable taint marker and protection for both Summary stores against stale results. These are confirmed gaps, not shipped fixes; Schema 0.2.4 has not been released. See the [Writing Source Access audit](docs/WRITING_SOURCE_ACCESS_AUDIT_0.2.4.md).

The current working branch is work/novelforge-output-contract-e1-e8. PR #3 remains open and unmerged; main has not been modified. See [PLAN3](PLAN3.md) and [Schema 0.2.0 migration specification](MIGRATION_0.2.0_DESIGN.md).

**README languages:** [English](README.en.md) · [Українська](README.uk.md) · [Русский](README.md)

KoboldCpp is supported directly in standalone mode; SillyTavern remains an optional interface/integration.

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


## Narrative Style and Genre

The Generate panel exposes 15 literary styles, 22 genre IDs, 12 tones and 11 prose dimensions. Settings support a device override and project, branch, chapter and scene scopes. Named author presets support create, edit, delete, import and export with revision conflict checks. A deterministic preview reports conflicts and an approximate token estimate. Remaining gaps include separate primary/secondary genres, full genre-engine activation, a dedicated duplicate action, exact active-model token accounting and complete browser/mobile/locale acceptance. Style guidance affects prose presentation only and cannot override Canon, POV, ACL or output contracts. See [the current implementation audit](docs/NARRATIVE_STYLE_CONTROLS_PHASE1.md). Hybrid Memory retrieval now has an opt-in generation path, but defaults to off and still needs final canonical source/ACL/revision revalidation before it can be considered production-ready.
