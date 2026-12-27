# Genre expansion — 2026-12-27

Adds 15 composable genre presets to the existing catalog: Gothic Horror, Psychological Horror, Cosmic Horror, Folk Horror, Romance, Dark Romance, Romantic Fantasy, Cozy Mystery, Space Opera, Urban Fantasy, Progression Fantasy, Slice of Life, Family Saga, Comedy & Satire, Heist / Caper.

Each preset uses one existing Core style, existing engines/trackers, and a preset-local system instruction. Eight locale labels are provided. No schema migration, new dependency, imported prompt, automatic plugin installation or mandatory runtime enforcement is introduced. Sampling defaults are unbenchmarked. This catalog is not exhaustive.

Verification: the existing extended catalog test checks Core references, one active style, custom prompt identity, unique IDs and locale coverage. Run Adapter + Strict Contract and UI Visual E2E before release.

Next: connect module-policy readiness to generation; add author style profiles, composition conflict inspection and token-budget comparisons.
