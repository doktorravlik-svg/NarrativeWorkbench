# Narrative Style / Genre controls — current implementation audit

## Implemented in the current branch

The Generate panel exposes 15 literary presentation styles, 22 genre IDs, 12 tones, guidance intensity, 11 prose dimensions and a bounded custom instruction (1200 characters). The controls are separate from provider sampling and module-policy profiles.

Narrative settings resolve by scope with this precedence:
1. Local device override.
2. Scene override.
3. Chapter override.
4. Branch override.
5. Project default.

Project and branch settings use the existing project metadata endpoint with an expected state version. Chapter and scene settings use the writing-save action and object metadata. The panel exposes scope selection and source status.

Named custom literary presets are stored separately in the user data directory. The store supports create/list/read/update/delete, monotonically increasing revision on update, base-revision conflict checks, import and export. Settings are validated against the same allowlists as generation.

A deterministic preview endpoint returns composed guidance, approximate token count, precedence information, genre/style-to-module advisory mapping and warnings for known style/dimension/POV conflicts. It does not call an LLM.

The browser sends narrative_settings for normal generation, multi-variant generation and continue-generation. The HTTP boundary validates settings before provider work and draft mutation. Runtime composes the bounded guidance and records settings in generation provenance. Canon, chronology, POV, ACL, source visibility, safety and output-contract rules remain higher priority.

## Still partial / not yet accepted as complete

- The UI currently selects one genre, not separate primary and secondary genres.
- Genre-to-module mapping is advisory (wired: false); selecting a genre does not activate the full genre engine, trackers or module profile.
- There is no dedicated one-click Duplicate action for a saved custom preset (a new preset can be created from current settings; import/export are supported).
- Token cost is an approximate character-based estimate, not a comparison using the active provider's tokenizer or the full prompt budget.
- Full RU/UK/EN locale parity, mobile/desktop visual review, keyboard/accessibility review and browser persistence tests still need exact-HEAD acceptance.
- Style settings do not grant source access or override Canon. The separate module-policy 3C injection decision remains governed by docs/MODULE_CONTEXT_INJECTION_DESIGN.md; do not infer approval from literary-style controls.

## Source and test evidence

- Implementation: novelforge_runtime/narrative_style.py, novelforge_runtime/web/modules/style-policy-controls.js, novelforge_runtime/web_generation.py, novelforge_runtime/runtime.py.
- Scope tests: tests/test_narrative_style_scope.py.
- Custom preset CRUD/revision/import/export tests: tests/test_narrative_style_presets.py.
- Generation request test: tests/test_narrative_style_generate_e2e.py.
- Composition and UI contract: tests/test_narrative_style.py, tests/test_narrative_style_ui_contract.py.

Run focused checks from the repository root:

```bat
python -m unittest tests.test_narrative_style tests.test_narrative_style_ui_contract tests.test_narrative_style_scope tests.test_narrative_style_presets tests.test_narrative_style_generate_e2e
```

The focused CI step runs the composition/UI contract pair; the complete regression suite must also collect the scope, preset-store and generation tests. A CI pass is not a substitute for browser/mobile visual acceptance.
