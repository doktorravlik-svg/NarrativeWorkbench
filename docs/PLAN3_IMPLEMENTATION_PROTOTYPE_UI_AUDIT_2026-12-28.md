# PLAN3 implementation, prototype and UI audit — 28.12.2026

Scope: current working branch `work/novelforge-output-contract-e1-e8`; source/plan inspection, not a new runtime acceptance result. This audit separates production code, test fixtures, isolated experiments and operator gates. Historical CI results apply only to their recorded revisions.

## P0 — security and runtime

| Surface | Current evidence | Classification / next gate |
|---|---|---|
| ST 1.20.1 native loader | Pinned native loader and provider-wire mock capture documented in PLAN3 | Implemented, historical CI; rerun final revision |
| Browser pre-injection | Extracted handler, isolated tests; event awaited by pinned host patch | Partial: real browser + production worker + SQLite ACL still required |
| World Info shared registry | Canonical path and lock implementation; POSIX dangling aliases tested in plan | Partial: same production path across processes, Windows junction and real install required |
| Lock recovery | Explicit exact owner identity recovery CLI and regression suite | Implemented historically; no automatic reclamation; operator must verify dead process |
| KoboldCPP local smoke | Loopback fixture and generation smoke | Partial: user's live model and Windows CMD not exercised here |
| Windows smoke launcher | Current source inspection found missing unattended confirmation despite PLAN3 checkbox | Corrected in 4321f74; run static regression and real CMD before closing |
| Source Policy | Typed registry, hash-bound resolver, context/summary/retrieval egress integrations | Partial: direct prose/export/preview and legacy diff boundaries still need separate review |
| Physical deletion | PLAN2 explicitly contract-gates shared hierarchy/canon/lineage references | Not implemented; do not expose irreversible action |

## P1 — production integration

| Surface | Current evidence | Remaining acceptance |
|---|---|---|
| Scene/chapter lifecycle | Adapter/API lifecycle and Navigator preview exist; historical notes conflict about newer action wiring | Reconcile action names, transaction/queue semantics and browser regression |
| Summary/Synopsis | Deterministic rollup, source lineage, lease fencing and durable queue | Production dispatcher/Safe Runner, real multi-scene fallback, cancellation matrix |
| Cross-branch placement | Branch-local visibility exists; physical scene order shared | Explicit placement/migration contract and rollback matrix before enabling |
| WAL recovery | Snapshot regressions exist | Disk-backed process-kill matrix, partial replay and contention |
| Impact Preview | Some inventory and read-only UI surfaces exist | Exhaustive dependency inventory and stale preview handling |
| Packaging / profiling | PLAN2 still lists both as open | Measure real workload and validate wheel/Windows behavior before production claims |

## P2 — prototype only

| Candidate | Allowed now | Promotion gate |
|---|---|---|
| Base62/fractional ordering | Isolated vectors, SQLite BINARY parity and stress tests; production ordering unchanged | Differential tests, measured key growth, migration/rollback and old-client semantics |
| FTS variants / CJK | Benchmark in disposable databases | Correctness, ACL parity, p50/p95/p99 and index size at representative scales |
| Lindera / sqlean-text / optional native tokenizers | Optional isolated experiments only | License, platform support, reproducible build and measured benefit |
| Vec1 / hybrid retrieval | Prototype canonical identity and ACL filtering first | No production L4 vector storage until identity, provenance and policy gates pass |
| JSONB diagnostics / dbstat / diskused | Read-only experiments | Version/platform inventory and reproducible measurements |
| Python 3.15 grapheme handling | Compatibility experiment | Python 3.14 remains baseline; test Unicode behavior and fallback before adoption |

## UI audit — existing implementation versus acceptance

- `novelforge_runtime/web/modules/navigator.js` contains lifecycle preview, confirmation and branch/selection checks. This is source evidence, not proof of browser execution.
- `tests/test_authoring_ui_visual_e2e.py` uses real loopback HTTP and Chromium, includes preset and populated impact-preview cases, and has responsive/containment tests tracked in PLAN3. Run the actual visual workflow on the selected revision.
- `.github/workflows/ui-visual-e2e.yml` is manual dispatch only. Backend green does not imply visual UI green.
- UI acceptance matrix: 390/768/1280 px; Scene Inspector long labels and expanded continuity; Navigator archive/restore with dirty editor; populated/empty impact; provider catalog; light/dark theme; browser console/network errors.
- Help, README EN/UK and Plan.md must be synchronized after verification; historical release/status blocks should not be silently overwritten.

## Verification commands

```bat
python tests\test_local_test_runner.py
tools\run_local_st_kobold_smoke.bat registry
```

For unattended disposable ST smoke only:

```bat
set NF_CONFIRM_DISPOSABLE_ST=YES
tools\run_local_st_kobold_smoke.bat st "D:\Tests\SillyTavern"
```

Run UI workflow manually on the working branch, preserve screenshots/geometry report, record exact SHA and failing selectors. Do not use the daily ST installation as a disposable checkout.

## Explicit non-claims

No live Windows CMD, real KoboldCPP model, browser production ACL or UI visual run was executed by this audit. No schema migration, branch creation, merge or physical deletion is authorized. Source inspection does not prove runtime behavior.
