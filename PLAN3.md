# PLAN3 — План доставки фич и миграции 0.2.0

Актуально с 25.12.2026. Основной план реализации. PLAN2.md — архив достижений и проверок 0.1.4–0.1.28.

База: Schema 0.1.28 / Adapter 0.1.28.0-rc1 / Core 2.2.4. Цель: Schema 0.2.0 / Adapter 0.2.0.0-rc1. Рабочая ветка work/novelforge-output-contract-e1-e8, PR #3; main не изменяется.

## Правила
1. Подключать state_conditions.py, ordering.py, chapter_synopsis_worker.py, observer_facade.py к рабочему pipeline.
2. Миграция — DDL, код, backfill и тесты одним функциональным пакетом.
3. Пакетная разработка: локальные проверки, затем один финальный полный CI на пакет.
4. Текущие версии в тестах через SCHEMA_VERSION и ADAPTER_RELEASE; исторические migration fixtures могут фиксировать исходную версию.
5. SQLite Adapter — единый источник истины. Candidate ≠ Accepted Manuscript ≠ Canon. Строгий CSP, без frontend build. main не изменять.

## Пакет 1 — State Conditions и хвосты 0.1.28

### Частичный прогресс
- [x] Adapter pure World Info selection и dry-run используют общий fail-closed state-condition gate (9adb4c2).
- [x] Добавлены регрессионные тесты: constant, keyword, null, отсутствие разрешённого snapshot.
- [x] Runtime import/normalization/export AST (c8da4be), минимальный public L1 snapshot (03087e2), интеграционные тесты (f60206c), структурная валидация evaluator (2831fef). CI не проверен.
- [ ] ACL snapshot для L3/L4 и остальные задачи пакета.
- CI и локальные тесты нового среза ещё не проверены; весь пакет не закрыт.
- [x] Runtime worldinfo.py: state_condition в KNOWN_ENTRY_FIELDS; AST validation при импорте и нормализации.
- [ ] Adapter world_info.py: evaluate_state_condition в select/dry-run; ошибки fail-closed.
- [ ] Context Builder: L1 public scalar allowlist и L4 POV-known scalar gate реализованы (859e6d5). L3 allowlist и полноценные ACL regression tests остаются открытыми.
- [x] Cherry-pick accepted draft: атомарно планировать one_line и detailed chapter rollups по фактической версии (9f7f0f8); интеграционные тесты ещё нужны.
- [x] Ledger location resolver: только точное casefold совпадение (8988ff5), regression fixture добавлен (c22c85c, 3fe16c7).
- [x] Schema verification: обязательные индексы idx_memory_summaries_lookup и idx_memory_summary_lineage_child добавлены (509ad10); существующий migration 0.1.25 создаёт их, отдельный DDL не добавлен.
- [ ] Интеграционные тесты ACL, скрытого секрета, rollup и location resolver.
- [ ] Локальные проверки и финальный CI пакета.

## Пакет 2 — Base62 branch-local placement, Schema 0.2.0
- [ ] _mig_020, версии и SQL: writing_scene_placements(branch_uid, scene_uid, chapter_uid, sort_key COLLATE BINARY, visibility_state, updated_at), PK(branch_uid,scene_uid), UNIQUE(branch_uid,chapter_uid,sort_key), RESTRICT FKs.
- [ ] Транзакционный backfill для каждой ветки, порядок (order_index,scene_uid), ключи generate_n_keys_between, видимость из writing_object_state. Проверить принадлежность глав истории ветки и отклонить неоднозначные данные.
- [ ] WritingMixin: move, split, merge, archive/restore в одной транзакции; generate_key_between; локальная перебалансировка главы текущей ветки при длине ключа >32; MAX_SCENE_SORT_KEY_LENGTH = 32; Move + Rebalance + Rollup атомарны, безопасная двухфазная замена UNIQUE ключей.
- [ ] Перевести hierarchy, timeline, scene queries и rollup manifest на branch-local порядок ORDER BY sort_key COLLATE BINARY,scene_uid.
- [ ] BranchMixin: fork snapshot/materialization, cherry-pick и ремаппинг ключей.
- [ ] Migration-тест заполненной 0.1.28 БД, FK check, паритет порядка, rollback, независимость родителя/форка, hot-gap.
- [ ] Локальные проверки и финальный CI.

- [ ] После успешной 0.2.0 перенести _mig_012–_mig_0128 в migrations_legacy.py без изменения поведения; проверять пустую и историческую БД, rollback и повторный upgrade.

## Пакет 3 — LLM Synopsis и RuntimeObserverFacade
- [ ] Worker и memory-runner маршрутизируют generate_chapter_summary_rollup в chapter synopsis worker.
- [ ] После готовности scene summaries автоматически enqueue synopsis при включённой настройке и отсутствии активного fallback.
- [ ] Runtime/server lifecycle: observer startup и shutdown, освобождение ресурсов.
- [ ] Автоматический deterministic rollup fallback при деградации; восстановление штатного режима после успешных ответов.
- [ ] Сквозные тесты двух сцен и provider degradation/recovery.
- [ ] Локальные проверки и финальный CI.

- [ ] Observer: bounded UTF-8 zlib compression (80–8192 bytes, ratio <0.22), hysteresis 3 unhealthy / 6 healthy; проверить multilingual false positives, boundary, fallback/recovery и отсутствие raw output в meta.

## Пакет 4 — CJK, UI, Windows
- [ ] FTS5 trigram CJK, триггеры синхронизации и migration 0.2.0/0.2.1.
- [ ] CJK queries длиной >=3, ACL-фильтрация до выдачи.
- [ ] Inspector/Status Board: ready/waiting/deterministic_fallback без лишних запросов.
- [ ] Windows Python 3.14 local_test_runner.bat.
- [ ] Live KoboldCPP/LM Studio: generation, stream cancellation, background worker, model switch.
- [ ] DOCX/PDF/EPUB export в целевых ридерах.
- [ ] Локальные проверки и финальный CI.

- [ ] После проверки изоляции тестов настроить pytest -n auto в CI и local_test_runner.bat; добавить pytest-xdist, проверить shared ports/files и serial exceptions.
- [ ] Runtime generate: context_build_ms, provider_ms, persist_ms в diagnostics.jsonl; монотонный таймер, запись в finally без raw prompts/outputs; тесты успеха и ошибок.
- [ ] Архивировать проверенные устаревшие docs в docs/archive/ с сохранением истории и исправлением ссылок; не удалять активные контракты.

### Последний срез Package 1 — CI и локальные тесты не проверены

Cherry-pick использует post-trigger version и оба rollup в одной транзакции; location exact; schema verifier требует существующие индексы; L4 ограничен POV-known scalar фактами. Fresh SQL сам не содержит memory summary DDL — его создаёт migration 0.1.25. Проверить fresh/historical DB и добавить cherry-pick/ACL integration tests до закрытия пакета.

## Критерий завершения
Код интегрирован, тесты написаны и выполнены, CI подтверждён, документация обновлена. Независимые физические удаления и main merge требуют отдельного решения.

### Compatibility 0.2.0 readiness

Dynamic SQL placement assertion (10c3b47), complete test restart cleanup (8a7e9b9), behavioral header cleanup (45d4675). Parser version 0.1.9 unchanged. CI pending; actual migration/backfill/rollback tests remain mandatory.

### Дополнение: экспериментальный каталог пресетов

- [x] Добавлены Voyage Micro RP, Reasoning Architect, Dialogue & Banter Spark; Slow Burn Tension и Unreliable Narrator; два экспериментальных model profile. Core 2.2.4 и схема не изменяются.
- [x] Добавлены восемь локалей и регрессионные тесты ссылок на Core, уникальности, tracker allowlist и локализации (тесты ещё не выполнены).
- [ ] Подтвердить reasoning_effort через реальный provider capability path и capability-specific тесты; текущий PRESET_SAMPLING_MAP не передаёт этот параметр, поэтому он намеренно не объявлен рабочим.
- [ ] Измерить фактический token budget Voyage Micro RP и сравнить модели/бэкенды; 1.5k не гарантируется. Проверить runtime resolution и полный CI нового коммита.

### Package 1 — CI repair и cherry-pick regression

- [x] Исправлена ошибка NEW_LABELS: set вместо list в extended catalog test (по логу CI 51768708862).
- [x] Добавлены интеграционные тесты двух rollup kinds, post-write version и rollback при отказе второго scheduler. Выполнение тестов ожидается в CI.
- [ ] Проверить новый CI; L3 public allowlist, реальные ACL integration tests и fresh/historical index verification остаются открытыми.

### Package 1 — ACL integration и публичный L3 snapshot

- [x] CI предыдущего среза 57025af: run 51769250457 — success (push).
- [x] L3 World Info conditions: только Core INIT observable scalar appearance/atmosphere; конфликтующие карточки делают путь неизвестным.
- [x] L4 regression: explicit POV known_by, отсутствие POV, participant-only knowledge, конфликт и отрицание неизвестного.
- [x] Keyword scan использует только public scene fields вместо сырого scene payload; исправлен порядок fixture content_hash/payload.
- [ ] Проверить CI нового атомарного среза, fresh/historical index verification и остальные пакеты.

### Package 2 — staged placement backfill primitives

- [x] Добавлен pure fixed-width Base62 key generator и branch-owned backfill helper; требует транзакцию caller.
- [ ] Подключить DDL, migration и verifier в едином Schema 0.2.0 контракте; staged helper пока не вызывается runtime.
- [ ] Проверить исторические orphan scenes и fork snapshots до активации.

- [x] Placement projection preparation helper: constrained DDL, explicit backfill, cardinality/FK checks (not yet wired to automatic schema upgrade).
- [ ] Switch all placement readers/writers and fork inheritance before enabling _mig_020.

### Package 2 — verified projection
- [x] Existing projection is verified against exact legacy ownership, chapter, key, visibility and timestamp; drift fails closed.
- [x] SQLite regression fixtures cover branch visibility, binary order, verified rerun, drift, orphan and foreign owner rollback.
- [ ] CI verification, historical fork snapshot audit, reader/writer cutover and schema version bump remain open.

### Community review
- [x] Optional bounded steering suffix in runtime user prompt; no system-prefix mutation.
- [x] Experimental GLM 5.3 sampling profile; cache behavior and model quality unverified.
- [ ] Inspector UI/API wiring, cache diagnostics, measured token budgets.

### Package 2 — placement corruption guard
- [x] Existing projection is verified even when its row count is zero; an emptied committed projection fails closed.
- [x] Added tests for legitimate empty initialization, corrupted empty projection, and interrupted multi-row backfill rollback/retry.
- [ ] Verify CI for this slice; historical fork audit and full reader/writer cutover remain open. Schema 0.2.0 is not enabled.

### Package 2 — staged branch-local reader
- [x] Explicit branch/chapter isolation, active-only default, visibility opt-in.
- [x] Binary cursor pagination and bounded limit; missing projection fails closed.
- [x] Regression tests for parent/fork/foreign isolation, archive/tombstone and pagination.
- [ ] Production cutover, writers, fork inheritance and rollup remain open; schema version unchanged.

### Package 2 — staged transactional reorder
- [x] Branch/chapter-scoped reorder with expected-order stale-write guard and explicit inclusion of hidden placements.
- [x] Collision-free temporary keys, final order verification, no-op detection and caller-owned rollback.
- [x] Tests for fork isolation, stale requests, duplicate/missing scenes, no-op timestamps, injected mid-write failure and retry.
- [ ] CI for this slice; production writer, cross-chapter move, fork inheritance and rollup remain open.
- [ ] Require serialized write transaction at production integration boundary; no implicit commit or legacy dual-write in staged helper.

### Profile contract repair
- [x] GLM 5.3 uses nested settings_overrides and repetition_penalty; i18n key added.
- [x] Catalog regression checks exact resolver input. CI verification pending.


### Package 2 — cross-chapter staging and transition blockers
- [x] Staged branch-local cross-chapter move with stale source/target guards, target ownership validation, visibility preservation and caller-owned rollback.
- [x] SQLite integration fixture covers fork isolation, stale requests and rollback.
- [ ] CI verification and production wiring remain open; no legacy dual-write.
- [ ] Review supplied test audit before schema activation: historical version assertions, rollback fixture FK cleanup, rollup order mutation through public API, direct SQL fixtures, and branch-isolation expectations.
- [ ] Resolve fixed-width backfill versus variable fractional ordering contract before connecting ordering.py to placement DDL; do not mix formats silently.


### Объединённый блок: проверка шести замечаний

- [x] Auto-repair: block-only ответ без сохранённой прозы не вызывает второй LLM запрос; регрессия проверяет число вызовов и нулевые попытки.
- [x] GLM 5.3: профиль уже содержит i18n_key и settings_overrides в текущем HEAD; дополнительная правка каталога не требуется.
- [~] Placement staging: единый variable-length Base62 формат ordering.py, backfill, cursor, reorder и move; добавлена пороговая ребалансировка >32. Это НЕ production cutover: миграция, branch creation, writing.py/branches.py, hierarchy/timeline/rollup и dual-write ещё не переключены. Schema остаётся 0.1.28 до полного атомарного перехода.
- [ ] Synopsis/observer production routing и fallback не заявлены завершёнными: необходим отдельный сквозной worker/server/plugin lifecycle с тестами lease/provider/fallback.
- [~] on_edit принимает optional swipe_uid и ограничивает прямые проекции и dependency roots; отсутствие UID сохраняет legacy поведение. Необходимо подключить host callback и проверить интеграцию нескольких свайпов до закрытия пункта.
- [ ] CJK trigram FTS и триггеры синхронизации не реализованы в этом блоке; текущий unicode61 prefix не решает поиск в середине строки.

- Rebalance staging: temporary namespace ниже минимума старых и новых ключей; добавлена регрессия длинного ключа и no-op повторного запуска.
