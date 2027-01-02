# Estaran Reference Project

The Estaran Archipelago is a deterministic, fictional NovelForge sample project. It is designed as both a reusable lore template and a regression fixture. All names, places, factions and events are invented.

## Authoring guide

For the practical, field-by-field explanation of what to enter in Project, Entities, Lore/INIT, Events, Ledger, Dependencies and Scene, see [`ESTARAN_REFERENCE_GUIDE_RU.md`](ESTARAN_REFERENCE_GUIDE_RU.md). It also explains the recommended entry order, POV/secret example, common mistakes and the boundary between this fixture and features that are not yet covered. The Russian guide now includes a control-by-control UI walkthrough and the Help dialog exposes shortcuts to the actual Navigator/Lore controls; see `docs/ESTARAN_REFERENCE_PROJECT_NEXT_PHASE_2026-12-22.md` for the remaining extended, negative and scale fixture gates.

## Files

- `examples/estaran_reference_project.json` — readable sample project data for authors and future fixture evolution.
- `tests/fixtures/novelforge_reference_project.json` — test-owned copy pinned to the assertions in CI.
- `tests/load_reference_project.py` — loads the fixture into a disposable local SQLite database and verifies its structural invariants.
- `tests/test_reference_project_fixture.py` — automated count, foreign-key, POV/ACL and branch-isolation checks.

The test-owned copy and public example should be kept byte-for-byte synchronized when the sample changes. Update expected counts and tests in the same change.

## Load locally

From the repository root:

```bash
python tests/load_reference_project.py --db ./local_test_runs/estaran_reference.db --reset
```

This creates the parent branch `ref-main`, loads the sample entities, lore cards, events, Ledger facts, dependencies and current scene, then validates counts and foreign keys.

To verify the existing database without changing it:

```bash
python tests/load_reference_project.py --db ./local_test_runs/estaran_reference.db --check-only
```

**Safety:** `--reset` deletes the selected SQLite file and its `-wal` / `-shm` companions. Use it only with a disposable test database. The default path is under `local_test_runs/`, which should remain untracked.

## Known expectations

| Data | Expected |
|---|---:|
| Entities | 6 |
| Lore / INIT cards | 5 |
| Events | 3 |
| Ledger records | 4 |
| Dependency edges | 3 |

- Lyra knows the archive clue and the Tidebound seal evidence, but not Maelin's private discovery.
- Maelin knows the second bell secret.
- Event 3 is an off-screen, single-actor event and must remain in raw event history without leaking into Lyra's limited-POV context.
- Forking `ref-main` must materialize independent child rows. Editing the child scene must not change the parent.
- Original actor strings and provenance remain unchanged.

## Intended future use

Use this project as the small, inspectable acceptance baseline for import/export compatibility, lore parsing, entity resolution, branch snapshots, continuity audits, context packing and local model prompt inspection. Add separate fixtures for stress/performance testing rather than inflating this human-readable sample with thousands of generated rows.
