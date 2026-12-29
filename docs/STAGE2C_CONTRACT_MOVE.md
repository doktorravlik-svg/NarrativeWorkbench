# Stage 2C — Cross‑branch Move / Reorder contract (2026‑12‑29)

**Purpose:** Define the two move paths that exist in the codebase, their semantics, restrictions, side‑effects, and the open items that still need matrix‑rollback and UI‑parity work.

## Two move paths

### 1. Story‑shared hierarchy move – `move_writing_object`
- **File:** `novelforce_adapter/writing.py` `move_writing_object` (≈ line 2189).
- **What it does:** Moves a chapter or scene inside the story‑shared hierarchy tables
  (`writing_chapters`, `writing_scenes`). All branches that share the same
  `story_uid` see the new visible position. The move only touches the
  shared hierarchy; it never mutates branch‑local placement rows.
- **Parent / story constraints:**
  - A **chapter** can move only to another **book** of the *same story*.
  - A **scene** can move only into a **chapter** of the *same story*.
  - Cross‑story moves are rejected (`StorageError("destination parent
    does not belong to branch story")`).
- **Index semantics (`new_index`):**
  - 0‑based author‑visible position in the destination sibling list,
    clamped to the visible sibling count.
  - The server *renumbers every physical row* of the affected parent(s)
    — tombstoned scenes included — into a dense physical sequence.
    Hidden rows keep their relative physical order and are never made
    visible or hidden by the move.
- **No‑op case:** If the requested visible index is already the same as the
  current one and the parent is unchanged, the transaction is closed with
  no write, no `state_version` bump, no audit and `moved: false`.
- **CAS / concurrency:**
  - Transaction starts with `db.begin()` and ends with `db.commit()`.
  - `state_version` is bumped **exactly once** via a conditional
    `UPDATE branches SET state_version=state_version+1 WHERE branch_uid=? AND state_version=?`.
  - Stale reads raise `VersionConflict("branch state changed during move")`
    (HTTP 409).
- **Audit row:** `chapter_moved` / `scene_moved` (schema 0.1.17) carries
  `before_hash` / `after_hash` of `{parent_uid,index}` and the author‑supplied
  `reason`.
- **Side effects (scene move):**
  - `_cancel_chapter_summary_tasks_for_scene_change_in_transaction` is called
    for the source and destination chapters.
  - `_schedule_chapter_rollup_in_transaction` schedules fresh
    `one_line`/`detailed` rollups for both chapters and both kinds.
- **Return value:** dict with `object_type`, `object_uid`, `old_parent_uid`,
  `new_parent_uid`, `old_index`, `new_index`, `moved` (bool), `state_version`.
- **HTTP surface:** `POST /api/writing/save` with `action: "move"` (`web.py:2395`).
  Parameters required: `branch_uid`, `target_type`, `target_uid`,
  `reason` (mandatory, ≤ 1000 chars), `new_parent_uid`, `new_index`,
  `expected_version`. The server re‑validates parentage/story and
  `expected_version` before delegating to the adapter.

### 2. Branch‑local placement move – `_move_branch_local_scene`
- **File:** `novelforce_adapter/writing.py` `_move_branch_local_scene` (≈ line 2102).
- **When it runs:** Only when branch placements are enabled
  (`_branch_placements_enabled()`). For a scene move the shared‑hierarchy
  path (`move_writing_object`) automatically delegates here.
- **What it does:** Moves a scene *only within this branch* without touching
  the shared `writing_scenes` row or any other branch’s placement rows.
- **Placement rebalancing:** After the move, `reorder_branch_placements`
  / `rebalance_branch_placements` (`placement_backfill.py:451,498,536,627`)
  rewrites the fractional `sort_key`s for the source chapter and, if the
  destination chapter differs, for the destination chapter, all under the
  same transaction.
- **Hidden / tombstoned scenes:** A scene whose `visibility_state ==
  "tombstoned"` is rejected (`scene is hidden in this branch (merged away)`).
- **Audit row:** `scene_moved` with `before_hash` / `after_hash` and actor
  prefixed `branch-local:<actor>` when branch placements are enabled.
- **Rollup / summary side effects:** Same as the shared path –
  `_cancel_chapter_summary_tasks_for_scene_change_in_transaction` + fresh
  rollup scheduling.
- **Return value:** dict with `object_type`, `object_uid`, `old_parent_uid`,
  `new_parent_uid`, `old_index`, `new_index`, `moved`, `state_version`.
- **Note:** The move does **not** affect any other branch’s placement rows;
  those keep their old fractional keys and will only be rebalanced when
  that branch or its parent is later touched.

## Same scene in multiple branches / placements

| Move type | Effect on other branches |
|---|---|
| **Story‑shared** (`move_writing_object`) | All branches that share the story see the new visible position; the physical rows are renumbered uniformly. |
| **Branch‑local** (`_move_branch_local_scene`) | Only the current branch’s placement row changes. Other branches keep their old fractional keys and are *not* silently renumbered. They will be rebalanced later only when that branch’s parent is touched. |

## Forbidden / guarded cases (as of the current code)

- **Cross‑story move:** Not possible via `move_writing_object` – the API
  enforces that the destination parent belongs to the same story.
- **Move into an archived chapter:** The move API itself does **not**
  check the chapter’s lifecycle state (`archived`). Archival is governed
  by the lifecycle endpoints (`/api/writing/lifecycle-preview`,
  `/api/writing/lifecycle`). This is an open item for the contract.
- **Move a tombstoned scene:** Rejected with `StorageError("scene is hidden in this branch (merged away)")`.
- **Concurrent reorder / move:** The `expected_version` CAS guard prevents
  silent overwrites; a stale client receives HTTP 409 `VersionConflict`.
- **No‑op detection:** If `old_parent_uid == new_parent_uid` and the
  requested visible index already holds the object, the transaction is
  closed with no writes (the code path in `move_writing_object:2370‑2375`).

## Summary / rollup side effects

Both move paths invoke, inside the same transaction:

1. `_cancel_chapter_summary_tasks_for_scene_change_in_transaction(branch_uid, chapter_uid, now)` for the affected chapter(s).
2. `_schedule_chapter_rollup_in_transaction(branch_uid, chapter_uid, new_state_version, kind)` for `kind in ("one_line", "detailed")`.

This guarantees a worker can never complete against a half‑updated hierarchy.

## Open items tracked in the plan

| # | Item (as listed in `remaining-plan-2-3-4-consolidated.md`) | Status |
|---|---|---|
| 2C‑1 | **Контракт размещения** — документация story‑shared vs branch‑local semantics, cross‑book restrictions, etc. | **Done** (this file). |
| 2C‑2 | **Матрица откатов** — одновременный reorder/move двух клиентов в sibling‑группу с честным `VersionConflict`. | **Open** – need crash‑injection test and UI rollback. |
| 2C‑3 | **Конфликт fractional keys** при массовой вставке + детерминированный `rebalance`. | **Open** – existing code runs under transaction; explicit validation wrapper needed. |
| 2C‑4 | **Тесты и UI parity** — drag‑and‑drop в дереве вызывает CAS‑проверяемые backend‑маршруты, при конфликте показывается уведомление и rollback без потери текста. | **Open** – UI‑side verification. |
| 2C‑5 | **Crash‑injection на каждой записи multi‑step move** — транзакционный откат, проверка инвариантов после reopen. | **Open** – add kill‑fixture test. |

## References (code locations)

- `move_writing_object` – `novelforce_adapter/writing.py:2189`
- `_move_branch_local_scene` – `novelforce_adapter/writing.py:2102`
- `reorder_branch_placements` / `move_branch_placement` / `rebalance_branch_placements` – `novelforce_adapter/placement_backfill.py:451,498,536,627`
- `validate_key` / `generate_key_between` – `novelforce_adapter/ordering.py:31,108`
- HTTP `POST /api/writing/save` action `"move"` – `novelforge_runtime/web.py:2395‑2415`
- `_branch_placements_enabled` – checks the branch‑local placement flag (used to delegate scene moves).
