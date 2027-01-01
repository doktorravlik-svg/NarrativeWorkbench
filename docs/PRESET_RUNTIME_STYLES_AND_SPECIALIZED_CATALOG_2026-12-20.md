# Preset Runtime, Styles & Specialized Catalog

Snapshot: 2026-12-20
Branch: `work/novelforge-output-contract-e1-e8`

## Scope

NovelForge keeps one preset source of truth: Core prompt modules + `presets_catalog.json` + project metadata in the existing SQLite-backed writing project. No second database is introduced. Scene-specific toggles operate on a resolved in-memory copy for one generation; they do not mutate the saved preset, project binding, accepted manuscript, or Canon.

## Runtime modes

- `manual`: explicit Generate selection wins; absent an explicit selection, use project preset or `builtin_default`. Scene rules and role routing do not override this mode.
- `semi_auto` (default): explicit selection wins. If the author supplies scene tags on Generate, matching `preset_rules` can select a preset. Otherwise use role binding and project default. This keeps automatic changes opt-in at the scene boundary.
- `auto`: matching scene tags first, then agent-role binding, then project default, then system fallback.

Priority is deterministic and explicit Generate selection always wins. The runtime validates modes and rule payload shape before writing project metadata. Existing metadata keys remain backward-compatible.

## Scene rule format

```json
{
  "combat": {
    "preset_uid": "builtin_action_combat",
    "enabled_overrides": {
      "engine_action_combat": true,
      "tracker_wounds": true
    }
  },
  "investigation": {
    "preset_uid": "builtin_genre_mystery",
    "enabled_overrides": {
      "engine_mystery_logic": true,
      "tracker_clues": true
    }
  }
}
```

A rule may be a plain preset UID string or an object containing `preset_uid`, `enabled_overrides`, and optional `match_any` keywords. In Auto mode, `match_any` performs conservative case-insensitive substring matching against the generation instruction; Semi-auto relies on author-supplied scene tags. Module overrides are applied after preset resolution to a request-local copy, with existing pick-one and requires rules enforced by `PresetStore.apply_toggles`. In Manual mode they are ignored. Required output/parser modules remain protected by the existing toggle contract. Canon changes still require Proposal → Approve → Apply.

The Generate panel exposes comma-separated scene tags. The project Bindings panel stores mode and rules using optimistic branch state-version checks.

## Style modules

Core style group currently contains 16 modules (the original styles plus the following additions):
- Psychological Realism
- Restrained Literary
- Grim Realism
- Philosophical SF
- Atmospheric Magic Realism
- Dynamic Thriller
- Minimal
- Custom
- Cinematic Prose (new)
- Lyrical Sensory Prose
- Naturalistic Dialogue
- Close Free Indirect Discourse (new)
- Camera-Eye / Objective (new)
- Epistolary & Archival (new)
- Wry & Sardonic (new)
- Dynamic Adventure (new)

The modules remain mutually exclusive through the existing `style_module` pick-one group. Tone (`tonal_range`), POV/tense, genre and task preset remain separate dimensions; do not collapse them into one giant style selector.

## Specialized built-in presets

New original NovelForge presets:
- `builtin_outliner_surgical`: outline audit and causal/continuity diagnostics.
- `builtin_scene_expansion`: long-form scene drafting from a supplied beat.
- `builtin_show_dont_tell`: controlled prose revision.
- `builtin_beta_reader`: reader-response critique with evidence.
- `builtin_screenplay`: screenplay-oriented blocking and dialogue.
- `builtin_out_rider_compact`: compact local-model RP with NPC autonomy and user agency.
- `builtin_director_grounded`: grounded director / living-world RP with a clear user handoff.
- `builtin_ultra_micro_local`: compact local-model novel-writing configuration with nonessential simulation/tracker modules disabled.
- `builtin_deslop_surgical`: low-temperature, scope-limited revision for cliché and generic emotional shorthand reduction.
- `builtin_genre_wry_adventure`: adventure-oriented prose with physical continuity, tactical consequences and a dynamic adventure style.
- `builtin_cinematic_screenplay`: objective camera-eye prose with explicit spatial blocking; screenplay formatting remains opt-in.
- `builtin_epistolary_lore`: document-led storytelling with chronology, provenance and information-flow support.

These are original NovelForge configurations, not copies of third-party prompt text. Existing Kindling Warm and Full Showrunner remain.

## External research checked 2026-12-20

- KoboldCpp 1.126.2 (6 Dec 2026): Qwen4 support, autoswap fixes, speculative drafting with vision, Kobold Lite improvements, Gemma CUDA speed fix. No new NovelForge preset schema requirement was found. https://github.com/LostRuins/koboldcpp/releases
- Outrider 1.1 (20 Dec 2026 community release): modular story switches for length, POV/tense, NPC thoughts, narration formatting; compact and heavy variants; optional companion Tack handles model/template/context matching and undo. NovelForge adopted the useful modular-control pattern, not the original preset text. https://www.reddit.com/r/SillyTavernAI/comments/1yp8v0c/outrider_11_local_preset_suite_lightweight/
- Pura's Director Preset 16.0: grounded handoff, avoids forcing a plot jump every reply, separates OOC notes from scene material, optional grounded-prose layer and diegetic stats. NovelForge's Grounded Director is an independent implementation of the general workflow pattern. https://platberlitz.github.io/
- Novelcrafter Prompt Cookbook: specialized scene-beat, beta-reader, style-guide, outline-audit and text-replacement tasks; supports task-specific presets and preview. This informed the specialized writing presets. https://www.novelcrafter.com/courses/prompts-and-presets

## Verification

Automated tests cover:
- Manual / semi-auto / auto resolver priority.
- Explicit Generate selection precedence.
- Scene-tag matching and role/project fallback.
- Style module / prompt_order parity.
- All catalog toggle IDs resolving to Core modules.
- Presence of the seven new specialized presets.

Still required before marking the feature fully verified:
- Current-head Adapter + Strict Contract CI.
- Current-head Visual E2E.
- Local Windows/KoboldCpp generation tests for real scene tagging, sampling behavior and model-specific output quality.
- Add an in-app rule preview/change journal and rule dry-run before enabling unattended Auto on a production project.

## Preset Change Journal, Undo and Dry-run

The runtime dry-run calls the same deterministic resolver as `/api/generate` and returns the resolved preset, reason, active/inactive module IDs and sampling overrides. It does not start generation, create a Candidate, write Canon, or update project metadata.

Actual automatic preset UID transitions are appended to `preset_change_journal` in the existing project metadata row (maximum 100 entries). Each entry records timestamp, old/new UID, reason, runtime mode and supplied scene tags. A concurrent metadata update can cause an advisory journal append to be skipped; generation is not blocked by journal failure.

Undo is guarded: it is accepted only while the latest journal entry is still the latest automatic switch and a SHA-256 fingerprint of the preset configuration (`preset_mode`, project preset, role bindings and scene rules) still matches. Any intervening preset/rule/binding edit makes Undo fail closed. It restores the prior preset UID, appends an `undo` event and switches the project to Manual mode so the same automatic rule cannot immediately override the restored preset. This is an intentional safety behavior; the author can re-enable Semi-auto or Auto afterward. A stale or repeated Undo is rejected.

The Presets → Bindings panel exposes the dry-run instruction/tags, resolved module and sampler preview, recent journal entries and Undo action. Journal writes are server-managed; the generic project metadata endpoint rejects client-supplied journal data. Both preset catalog and HTTP behavior test suites are included in Adapter CI, and a Playwright assertion checks that the new controls render.

## Automatic keyword triggers

In Auto mode, each rule may include a bounded `match_any` string array. The runtime checks these literal phrases against the current generation instruction (case-insensitive substring match). This is deliberately deterministic and opt-in; it is not a semantic scene classifier. Use distinct phrases to reduce false positives. Semi-auto uses only tags explicitly entered by the author. Rules may also contain only `enabled_overrides` when they should toggle modules without changing the selected preset.

Specialist task instructions are implemented as preset-local `custom_prompts`, not by replacing `core_output_contract`. This preserves the mandatory parser/output contract across all task presets.


## Extended prose styles and specialist presets — 2026-12-20

Five new Core modules were added: `style_free_indirect`, `style_camera_objective`, `style_epistolary`, `style_wry_sardonic`, and `style_pulp_adventure`. `style_lyrical_sensory` already existed and was retained; all six requested styles are exposed through Genre Mixer. Each new module is disabled by default and included in prompt_order and the existing style_module pick-one group.

Five new catalog entries were added: `builtin_ultra_micro_local`, `builtin_deslop_surgical`, `builtin_genre_wry_adventure`, `builtin_cinematic_screenplay`, and `builtin_epistolary_lore`. All enabled override identifiers were checked against Core prompts. Presets that select a style activate at most one member of the mutually exclusive style group. Catalog labels are translated in EN/RU/UK/DE/FR/JA/KO/ZH.

Regression test: `tests/test_extended_style_preset_catalog.py` verifies style/prompt_order/group parity, catalog membership, valid module references, style exclusivity, and eight-locale label coverage. The test is wired into `.github/workflows/adapter-tests.yml`. CI for the new branch HEAD is pending; this is not yet a verified release.
