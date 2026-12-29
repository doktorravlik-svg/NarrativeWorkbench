---
name: novelforge-adapter
description: Develop, migrate, and audit NovelForge Python Adapter (0.2.3.0-rc1), SQLite WAL schema (0.2.10), FTS5 search, AnalyticsMixin, Source Policy, Summary Taint, Impact Graph, and Core 2.2.4 output contracts.
compatibility: Python 3.13+ (portable runtime bundled on 3.14.11; tested up to 3.15.3), SQLite 3.45+ (bundled in Python 3.13+, tested on 3.55.0) with WAL & FTS5.
---

# NovelForge Adapter & SQLite Contract Skill

Apply these rules when modifying `novelforge_adapter/`, `novelforge_runtime/`, `novelforge_adapter.sql`, or migrations.

## 1. Storage, Locking & Transaction Invariants
- **SQLite Pragmas & Connection Scope:** Enforce `PRAGMA journal_mode=WAL` on the database, and apply connection-local `PRAGMA foreign_keys=ON` and `PRAGMA busy_timeout=5000` on every new connection. Store the database on a local durable filesystem (avoid network/NFS mounts) and keep write transactions short without blocking network, LLM, or heavy compute I/O inside an open write transaction.
- **Optimistic Locking & Contention Handling:** Every state mutation MUST require `expected_version` (and `preview_digest` / `reason` where required by audit contracts), begin with `BEGIN IMMEDIATE` to acquire write intent upfront, verify `state_version` inside the transaction, and fail closed with `VersionConflict` on mismatch. Retry only transient `SQLITE_BUSY` errors with a bounded attempt count and short backoff while preserving idempotency.
- **WAL Recovery, Migrations & Safe Backups:**
  - Preserve 4-step WAL transitions (`prepared → applied → verified → committed`) with content hash verification so startup recovery remains idempotent.
  - Apply schema migrations atomically and idempotently with version tracking (`meta` schema version / migration ledger), never modify historical `_mig_*` functions, halt on error, and run `PRAGMA foreign_key_check` after schema or data migrations.
  - Because WAL state spans `.db` plus `-wal`/`-shm` files, never back up by copying the `.db` file alone—use SQLite Online Backup API (`sqlite_snapshot.py`) and verify backups with `PRAGMA integrity_check` while respecting maintenance leases.
- **Portable & Removable Media Safety (USB / exFAT / FAT32):**
  - Bound WAL growth (`PRAGMA journal_size_limit=67108864`) and set `PRAGMA synchronous=NORMAL` on local drives.
  - When running in portable mode on removable/exFAT/FAT32 filesystems where shared-memory `-shm` locking may be unsupported, fall back cleanly to `PRAGMA journal_mode=TRUNCATE` with `PRAGMA synchronous=FULL`, and always run `PRAGMA wal_checkpoint(TRUNCATE)` on graceful shutdown before users copy or move the portable folder.
- **Python 3.13+ / 3.14 & SQLite 3.45+ Native Capabilities & Removals (Dec 2026 Docs):**
  - **SQLite Engine (`3.45+`, tested on `3.55.0`):** Use native `jsonb()`, `jsonb_set()`, `json_extract()`, `json_patch()`, and `json_each()` for structured JSON payloads/metadata; use bounded recursive CTEs (`WITH RECURSIVE`) for graph/hierarchy traversal (Phase 2B) instead of N+1 Python loops; rely on native `FTS5` (`unicode61` and `trigram` tokenizers) and `RETURNING` clauses. Never allow external `ATTACH DATABASE` writes from observer/auxiliary connections.
  - **Python `sqlite3` (`3.13+` / bundled `3.14.11`):** Always open connections with `isolation_level=None` and manage transactions explicitly (`BEGIN IMMEDIATE` / `COMMIT` / `ROLLBACK`), or use explicit `autocommit=False`—never rely on legacy implicit DDL auto-commits. Always close connections explicitly (`contextlib.closing` / `try...finally`), as Python 3.13+ emits `ResourceWarning` on unclosed `sqlite3.Connection` objects. Never reference removed `sqlite3.version` / `sqlite3.version_info` (removed in 3.14)—use `sqlite3.sqlite_version` / `sqlite3.sqlite_version_info`.
  - **Standard Library (`3.13+` / `3.14+`):** Prefer stdlib `tomllib` (TOML), `copy.replace()`, `pathlib.Path.full_match()`, and `compression.zstd` (Python 3.14+, PEP 784) for fixture/archive compression without third-party packages. Do not import PEP 594 modules removed in 3.13 (`cgi`, `imghdr`, `pipes`, `sndhdr`, `sunau`, `telnetlib`, `uu`, `xdrlib`, etc.).

## 2. Immutability, Provenance & Branch Isolation
- **Append-Only History:** Never `UPDATE` or `DELETE` rows in `writing_scene_drafts`, `writing_chapter_drafts`, `writing_freeform_drafts`, `writing_audit`, `agent_reports`, `writing_source_policy_audit`, `branch_summary_taint_audit`, `event_actor_resolution_audit`, or `scene_delete_receipts`. New edits create child versions linked via `parent_draft_uid` (verifying `parent_draft_uid != draft_uid` and matching `branch_uid` + parent entity ownership). Write audit records inside the exact same atomic transaction as the state mutation so failed `VersionConflict` attempts never leave orphan audit entries.
- **Explicit Acceptance & Canon Proposals:** `accept_draft()` must validate branch version, object ownership, and content hash in one transaction, archiving the prior accepted draft without mutating Canon or calling LLMs. Canon/Ledger changes occur strictly through `Canon Proposal → explicit approve → explicit apply`.
- **Branch Scoping & Lifecycle:** Every query and lifecycle action (`on_swipe`, `on_delete`, `on_edit`, `book`/`chapter`/`scene` archive & restore) MUST filter strictly by `branch_uid`. Fork snapshots remap UIDs while isolating parent/child histories. Physical scene deletion (`delete_scene_permanently`) is allowed ONLY when `inventory_complete: True`, zero blockers exist, and explicit confirmation + `preview_digest` + `idempotency_key` + `reason` are verified atomically.

## 3. Search, Source Policy, Impact Graph & Three-Axis ACL
- **Three-Axis ACL & Epistemic Roles (`KnowledgeAccessController`):** Enforce `can_inject`, `can_act_on`, and `can_narrate` everywhere—including search, context assembly, analytics views (`audience="narrative"`), impact graph traversal, and branch exports. Secrets, `character_belief`, and `rumor` without `known_by` fail closed; `author_knowledge` requires `visibility="author_only"` and explicit `user_correction=True`.
- **Source Policy & Summary Taint:** Classification in `source_policy.py` is explicit-only (no automatic classification of prose). Enforce `_authorized_writing_source` across context building, FTS/literal search, diff/compile, and LLM summary/synopsis egress. When `author_only` records taint branch summaries (`branch_summary_taint`), block summary injection/rollups until rebuilt from authorized sources and cleared with manifest SHA verification; `purge_author_only_ledger_record` must fail closed on dependency blockers without silent cascades.
- **Impact Graph & POV Omission:** In `analyze_writing_impact`, `preview_cross_domain_impact`, and `build_impact_context_pack`, filter all nodes and edges through ACL/POV and Source Policy BEFORE computing `blast_radius` or paths. POV-filtered queries must use generic omission (never leak counts, IDs, or signatures of hidden `author_only` records).
- **FTS5 Query Escaping, Bounds & Over-Fetch:** When querying `fts_narrative`, enforce a safe input length cap (`<= 512` chars, returning `[]` immediately on empty or punctuation-only input), quote/sanitize untrusted query terms so FTS5 operators or syntax characters do not trigger query errors, and always over-fetch (`limit * 4`) BEFORE applying ACL/Source Policy filters so hidden secrets never crowd out ranked results.
- **Zero-Dependency Morphology & Pinned Facts:** Keep `morphology.py` dependency-free (Unicode NFC/casefold, orthographic variants `ё↔е`/`ґ↔г`, multi-script stemmer, Capitalization Guard). Tier-0 `fold_diacritics()` is a comparison-only key (NFC + casefold + strip Mn): never index/display with it and never transliterate across scripts. `pinned_facts` (`type:id:field` in project `metadata`) adds never-budget-drop protection only after ACL/POV filtering; it never broadens ACL or removes `NEVER_DROP`.

## 4. Verification Before Done
Run from the repository root and verify exit code `0` (in Windows PowerShell, set `$env:PYTHONPATH = "."` first; in `cmd.exe`, use `set PYTHONPATH=. && python <script.py>`; in POSIX shells, prefix with `PYTHONPATH=.`):
1. `python test_novelforge_complete.py`
2. `python compat_check.py`
3. `python tools/lint_gate.py`
4. Targeted regression suites for touched subsystems (e.g. `test_source_policy_egress.py`, `test_summary_taint.py`, `test_book_lifecycle_and_scene_delete.py`, `test_event_actor_resolutions_http.py`, or `python -m unittest discover -s tests -p "test_*.py"`).
