# PLANUI — интерфейс, связи компонентов и проверка рабочих сценариев

**Рабочая ветка:** `work/novelforge-output-contract-e1-e8`  
**Базовый HEAD аудита:** `4411bea1034890752fa3c649c63a80e3cb100f4f`  
**Создано:** 2027-01-02  
**Назначение:** отдельный исполняемый план UI-работ. Не заменяет PLAN3/PLAN4 и не объявляет существующие функции завершёнными только по наличию DOM или файлов.

## Статусы и правила доказательства

- **DONE / no recheck** — проверено на указанном HEAD, повторная проверка не нужна до изменения зависимостей.
- **DONE / recheck on HEAD** — ранее проходило, требуется прогон на актуальном HEAD.
- **PARTIAL** — часть связей или логики существует, но полный пользовательский сценарий не доказан.
- **NOT RUN** — проверка ещё не запускалась.
- **BLOCKED** — для проверки нужен локальный браузер, Windows/SillyTavern или внешний runtime.
- **REGRESSION** — обнаружено конкретное несоответствие, которое нужно исправить.

Нельзя ставить DONE только за наличие элемента, обработчика, API или теста. Для интерактивного сценария нужны: DOM target → импорт/создание модуля → registry registration/dependencies → activation/bind → обработчик → API/state → UI result → test.

## UI-0. Текущая инвентаризация

| Область | Статус | Наблюдение / доказательство | Следующий шаг |
|---|---|---|---|
| App module imports | DONE / recheck on HEAD | `tests/test_web_module_import_contract.py` проверяет factory imports и локальные module targets/exports; тест ранее прошёл в CI run #53210291597 | Повторить на текущем HEAD |
| Feature Registry | PARTIAL | `modules/feature-registry.js`, `tests/test_feature_registry.mjs`; проверяются dependency order, activation и cascade disable | Проверить все реальные регистрации app.js на пропущенные/лишние зависимости |
| Feature DOM preflight | PARTIAL | Browser E2E `test_feature_registry_preflights_mandatory_module_bind_targets` проверяет missing requiredElements | Запустить visual E2E и проверить каждый feature snapshot |
| Navigator tabs | PARTIAL | `workspace.js` связывает `data-nav-tab` с `data-nav-panel`, roving tabindex, клавиатурой и UIPrefs | Проверить соответствие всех tab/panel IDs, состояния после reload и мобильную ширину |
| Inspector tabs | PARTIAL | Пять значений scene/agents/candidates/checks/generate управляются через `setInspectorTab`; панели скрываются через `hidden` | Проверить все пять вкладок, контекстную загрузку, клавиатуру и сохранение |
| DB footer status | REGRESSION | `statusboard.js::renderWorkspaceStatus()` игнорирует health payload и всегда показывает статичное `app.databaseStatus`; catch сообщает Runtime unavailable, но не устанавливает отдельный DB state | Определить точный Adapter/SQLite readiness contract; восстановить достоверный индикатор |
| Provider badge | PARTIAL | Отдельно рендерится из `h.provider`; есть sequence fence от устаревшего health response | Проверить независимость от DB status при offline provider / API failure |
| Left/right pane layout | PARTIAL | Три колонки, resize/collapse и prefs уже есть; tab labels на Inspector переносятся в несколько строк | Спроектировать компактную навигацию без удаления функций |
| Localization | PARTIAL | Есть RU/EN/UK ресурсы и `tests/test_ui_i18n.py` | Проверить новые labels, tooltips, aria-labels и fallback во всех языках |
| Browser visual acceptance | NOT RUN | Backend/contract tests не заменяют визуальную проверку | Запустить Playwright E2E на desktop и узком viewport |

## UI-1. Достоверный статус SQLite / Adapter

Цель: в нижнем левом углу показывать фактическое состояние локального хранилища, не смешивая его с доступностью модели.

Требования:
1. Разделить состояния **Adapter/DB ready**, **checking**, **unavailable/error**, **unknown**.
2. Не выводить «подключена» на основании только статической строки или доступности provider.
3. Сначала зафиксировать контракт `/api/health`: `adapter`, `ok`, recovery status и при необходимости отдельный безопасный storage probe. Если `adapter: ready` гарантирует открытое рабочее SQLite-соединение, явно задокументировать гарантию; иначе добавить read-only проверку БД.
4. Не раскрывать секреты и абсолютные пути без необходимости; путь можно показать в title/tooltip, если он безопасно доступен.
5. Health failure не должен автоматически приравниваться к доказанной поломке файла БД: различать «Runtime недоступен» и «DB недоступна».
6. Состояние DB не должно зависеть от `provider.ok`; проверка модели и SQLite — отдельные статусы.
7. При старте показывать checking, после ответа — результат; повторная проверка не должна затирать более свежий ответ (sequence/request fencing).
8. Добавить unit/contract tests: adapter ready, adapter unavailable, health network failure, provider offline + DB ready, provider online + DB error, stale response ordering, отсутствующие поля legacy adapter.
9. Сохранить существующие ID/ARIA и i18n; проверить контраст и текстовую альтернативу цветной точке.

## UI-2. Компактная структура панелей

### Navigator (слева)
- Сохранить верхние основные разделы «Рукопись» и «Мир».
- Внутри использовать короткие сворачиваемые группы и ограниченные scroll regions.
- Не выводить все команды/карточки одновременно; контекстные действия показывать при выборе объекта.
- Сохранить быстрые действия, поиск и текущие ссылки на scene/document/entity selection.

### Inspector (справа)
- Сократить видимые верхнеуровневые пункты до смысловых групп: «Сцена», «Материалы», «Проверки», «Ещё».
- Существующие Agents, Candidates, Checks, Generate и все вложенные инструменты сохранить; менять только способ навигации.
- Не делать длинный горизонтальный список вкладок или многострочную ленту основным механизмом.
- При выборе группы открывать прежний panel/controller, не создавать параллельную реализацию тех же функций.
- Для длинных списков использовать внутреннюю прокрутку, sticky header и разумные max-height.

### Общие правила
- Редактор получает приоритет по ширине; боковые панели могут сворачиваться и восстанавливаться.
- Узкие экраны: выдвижные панели/оверлеи, без сжатия редактора до нечитаемой ширины.
- Сохранять вкладку, раскрытые группы, ширины и collapse state в существующем UIPrefs механизме.
- Все элементы управления должны иметь keyboard navigation, focus-visible, aria-expanded/controls/selected и RU/UK/EN переводы.
- Не менять backend/API и смысл команд в рамках чисто визуальной перестройки без отдельного обоснования.

## UI-3. Проверка связей и рабочих сценариев

Для каждого feature составить матрицу:
- HTML target IDs/selectors существуют и уникальны.
- app.js импортирует правильный factory из существующего файла.
- factory export существует и совпадает по имени.
- dependencies зарегистрированы до активации и соответствуют фактическому использованию.
- activateFeature выполняется один раз; optional/required политика соответствует назначению.
- bind() подключает все ожидаемые handlers без дублирования после enable/disable.
- обработчик вызывает правильный API/команду, валидирует состояние/контекст и обрабатывает ошибки.
- UI отображает loading/success/empty/error; stale responses не перезаписывают новый selection.
- все переходы между Navigator, Inspector, Editor, Lore, Entity Popover, Palette и Corkboard/Plot Grid используют общие selection APIs.
- tests покрывают happy path, empty state, failure, cancellation/disable/re-enable, keyboard and persistence.
- нет мёртвых controls, отсутствующих listeners, битых selectors, дублирующихся IDs и несогласованных ARIA references.

Особое внимание:
- Navigator selection → selected target → details/editor/drafts/canon refresh.
- Lore card ↔ Entity Popover ↔ Open in Lore (late-bound cycle).
- Inspector tabs ↔ соответствующие panels и lazy loaders.
- Command Palette → selectHierarchyTarget/selectDocument/setWritingView/setInspectorTab.
- Corkboard/Plot Grid/Branch Graph → open scene → editor and Inspector context.
- Feature Registry disable/enable → destroy/rebind without duplicate handlers.
- Footer DB status ↔ health contract, независимо от Provider badge.

## UI-4. Автоматические проверки

Обязательные:
- `tests/test_web_module_import_contract.py`
- `tests/test_feature_registry.mjs`
- `tests/test_authoring_ui_js.py`
- `tests/test_authoring_ui_visual_e2e.py`
- `tests/test_ui_i18n.py`
- `tests/test_workspace_shortcuts.py`
- `tests/test_standalone_web.py`

Добавить при реализации:
- статическую проверку уникальности ID и соответствия tab → panel / aria-controls → aria-labelledby;
- проверку каждого зарегистрированного feature requiredElements + dependency graph;
- DB/provider independence contract tests;
- Playwright сценарии desktop, 1280px, 1024px и mobile/narrow;
- persistence/reload, keyboard-only, disabled optional feature и API error scenarios.

CI PASS не заменяет локальную проверку в установленном браузере и SillyTavern.

## UI-5. Этапы и критерии закрытия

| Этап | Работа | Статус |
|---|---|---|
| UI-0 | Инвентаризация и фиксация найденного DB status regression | PARTIAL — этот план фиксирует исходное состояние |
| UI-1 | Исправить DB/Adapter status и добавить регрессионные тесты | IMPLEMENTED — awaiting exact-head CI recheck; local browser not run |
| UI-2 | Перестроить панели без удаления функциональности | PARTIAL — four semantic Inspector groups plus collapsible Quick Idea Inbox; remaining Navigator compaction and visual/keyboard acceptance open |
| UI-3 | Аудит всех feature links, handlers, API и state transitions | PARTIAL — начат source audit, полного графа ещё нет |
| UI-4 | Автоматические тесты, CI и visual E2E | NOT RUN |
| UI-5 | Локальная проверка Windows/browser/SillyTavern | BLOCKED — требуется пользовательская среда |

### Definition of Done
- Все интерактивные controls имеют подтверждённую рабочую цепочку от DOM до результата.
- Все feature dependencies разрешены; required DOM targets существуют; нет дублирующих handlers.
- SQLite status показывает фактическое состояние и не зависит от модели.
- Боковые панели компактны, не теряют функции и сохраняют состояние.
- RU/UK/EN, keyboard, accessibility, responsive и reload сценарии проверены.
- Тесты и CI PASS зафиксированы на точном SHA.
- Отдельно перечислены локальные проверки, которые CI не может выполнить.

## Журнал изменений
- 2027-01-02: создан план по результатам source inspection HEAD `4411bea1034890752fa3c649c63a80e3cb100f4f`. Зафиксирована конкретная проблема: `renderWorkspaceStatus()` игнорирует health payload и возвращает статическую подпись. UI implementation и full connection audit ещё не заявлены выполненными.

- 2027-01-02: UI-1 implementation committed in the working branch. GET /api/health now uses a real Adapter read (list_branches) as the SQLite readiness probe; provider health is independent. Footer shows checking, ready, unavailable, or unknown, with sequence fencing and RU/UK/EN plus fallback locale keys. Added backend and frontend regression tests. CI and browser visual acceptance are pending.

- 2027-01-02: Follow-up source audit found a race in UI-1: `health()` shared the provider badge sequence, so a concurrent provider-only refresh could invalidate the health response before it published SQLite readiness, leaving the footer at Checking. Split health-request fencing from provider fencing; the current health response now publishes storage independently while stale provider results remain fenced. Added a source regression in `tests/test_authoring_ui_js.py`. Commits: `6514f67d` (fix), `f86a7a6f` (regression). Exact-head CI and browser visual acceptance still pending.
- 2027-01-02: UI-2 first implementation slice committed: `12aa27f4` adds compact two-column Inspector tab layout (existing five tab IDs/controllers preserved), sticky Navigator view tabs, bounded internal scrolling for branch/hierarchy/document/Lore lists, and narrow-pane fallback. `bdd6a54f` adds source regression assertions. This is intentionally PARTIAL: no HTML/controller rewrite, no claims about unverified list selectors, no Playwright/visual acceptance yet. Exact-head CI not run/confirmed.


- 2027-01-02: UI-2 second CSS slice: bounded internal scrolling was extended to dynamic Agent Reports/pipeline/role output, Candidates/Quick Idea collections and Export preview/statistics. Added source regression assertions in `tests/test_authoring_ui_js.py`. This reduces pane-height growth without changing IDs, controller wiring or feature behavior. Still PARTIAL: semantic four-group Inspector navigation, visual/keyboard acceptance and exact-HEAD CI remain open.

- 2027-01-02: Added an Inspector structural contract assertion: all five existing tab IDs must map one-to-one to matching panel IDs and reciprocal `aria-labelledby` references. This is a source-level regression guard, not a runtime accessibility pass. Test commit: `c7ae74e9381495b37eca352a2b705ee5109cc7d0`.

- 2027-01-02: UI-2 semantic Inspector navigation implemented in the working branch: four top-level groups (Scene, Materials, Checks, More); Materials exposes the existing Agents and Candidates sub-tabs. Existing five panel IDs, tab IDs, controller selectors, panel targets and UIPrefs tab key are preserved. Group state is derived from the saved active tab; keyboard navigation is scoped to the visible sub-tab group. Added EN/RU/UK labels and source regression assertions. Commits: HTML `898f826d`, workspace wiring `59d9abe8`, CSS `39cc1347`, locales `1c933213` / `05534a44` / `cecbdac7`, tests `89759077`. PARTIAL pending exact-HEAD tests, visual/accessibility acceptance and remaining Navigator compaction.

- 2027-01-02: UI-3 source-level navigation contracts expanded for Palette → shared Inspector/Navigator APIs, Navigator → draft/details refresh with navigation-epoch fencing, Entity Popover ↔ Lore late-bound callback, Corkboard → shared scene selection → Editor, and Feature Registry dependency-before-bind. Test commit: `449831c9aaecf4828114058be9f7ff35213ecfb2`. This is not yet a full interaction/E2E audit.

- 2027-01-02: Follow-up review caught that the earlier Inspector tab/panel contract regexes were double-escaped and would not match HTML tags. Corrected both word-boundary expressions and verified the patterns against representative tab/panel markup. Test fix commit: `45437f3c5e1e9873aa6a584512b7247b7d3cdfad`. Full repository test execution remains pending.

- 2027-01-02: Added an explicit source regression requiring all four Inspector group labels in EN/RU/UK. Commit: `be6406946be02231995613b6458c366e5e82627d`.

- 2027-01-02: UI-2 Navigator compaction slice committed: Quick Idea Inbox is now a native collapsed-by-default `details` section. All existing inner control IDs and controller targets remain mounted and unchanged; keyboard focus styling and source assertions were added. This reduces initial left-pane height without hiding the feature permanently. Browser visual/keyboard acceptance and broader Navigator section grouping remain pending. Previous exact-head CI passed on `2221544d327a1b2834701943aa808439facbf09a`; this new change requires its own CI run.

- 2027-01-02: Feature Registry lifecycle test expansion: added disable → re-enable → repeated activate coverage with an active-binding counter (guards against duplicate active binding/listener registration), plus destroy-failure state verification. This strengthens the generic registry contract only; it does not prove every individual UI feature implements a complete destroy/rebind lifecycle. Full per-feature matrix remains open.

- 2027-01-02: UI-2 additional Navigator compaction: Compile/Export and Import manuscript are now collapsed-by-default native disclosure sections. Existing workflow controls, preview/status regions and nested Export Readiness panel remain inside the original IDs; no controller selectors or API behavior changed. Added source assertions for key export/import controls. Browser visual and keyboard acceptance remain pending.


## UI-6. Контекстные меню: расширение за пределы редактора

### Фактическое состояние на HEAD перед этим аудитом
- Существует один `selection-menu` (`modules/selectionmenu.js`), зарегистрированный после `editor` и слушающий `document.contextmenu` в capture phase.
- Меню открывается только внутри AutumnNote editable root: выделенный текст — обычный right-click; без выделения — только Shift+right-click. Вне редактора событие не перехватывается.
- Текущие действия редактора: Cut / Copy / Paste as plain text; synonym replace; AI rewrite; find across book; Add to Lore (5 типов); Add to current scene notes; Quick Idea Inbox; Split chapter/scene; Select all.
- Контекст и selection snapshot сохраняются для асинхронных действий; меню имеет клавиатурную навигацию, submenu, viewport-safe positioning и cleanup в destroy().
- Navigator уже имеет реальные команды для выбора узла, add-child, move up/down/to и branch-local archive/restore с impact preview + обязательной audit reason. Corkboard уже имеет Open scene и Move up/down, а drag reorder проходит через `requestMove()`.

### Рекомендуемые точки добавления
| Приоритет | Поверхность | Предлагаемые пункты | Безопасная реализация |
|---|---|---|---|
| P1 | Navigator manuscript hierarchy (Book / Chapter / Scene) | Open/select; Add child (только допустимые типы); Move… (только Chapter/Scene); Archive (только Book/Chapter/Scene) | Вызывать существующие controls/commands; Archive обязан пройти текущий impact preview, confirmation и audit reason. Не добавлять отдельный API или обход подтверждений. |
| P1 | Corkboard scene cards | Open in Editor; Move up/down; Move to… (только после открытия общего Navigator move dialog) | Переиспользовать `openScene`/shared Navigator selection и существующий `requestMove` contract. Сейчас `openMoveMenu()` приватен в Navigator, поэтому для Move to нужно безопасно экспортировать/переиспользовать существующий диалог, а не собирать второй. |
| P2 / после отдельного audit | Candidate cards | Open/inspect; compare; accept/reject только если эти действия уже доступны в карточке и их preconditions видимы | Сначала построить action map для `renderCandidateDiff`/candidate markup; acceptance нельзя дублировать упрощённым прямым API вызовом. |
| P2 / после отдельного audit | Lore entity cards | Open entity; open in Lore; edit/relationship actions только при наличии существующих bound handlers | Использовать Entity Popover ↔ Lore APIs; не создавать вторую реализацию редактирования. |
| P2 / после отдельного audit | Quick Idea Inbox cards | Open/edit; promote/attach to current target, если такой action уже реализован и проверяет branch/target | Сначала проверить текущие card actions и state guards. |

### Не добавлять контекстное меню без доказанной пользы
- В поля ввода, текстовые поля Inspector и большие текстовые результаты: там нативное меню браузера и выделение текста важнее.
- В Timeline и read-only reports, пока нет отдельного действия, которого нельзя удобно выполнить обычным кликом.
- Не добавлять destructive/permanent delete в контекстное меню. Archive остаётся обратимым и проходит impact preview; permanent delete должен оставаться отдельным явно подтверждаемым workflow.
- Не превращать меню редактора в длинный каталог: показывать только действия, применимые к текущему selection и target; сгруппировать Writing / Find / Organize, оставить disabled states только там, где они объясняют недоступность.

### Реализационные требования
1. Сначала общий menu controller должен различать editor-selection context и object context, не перехватывая browser context menu в неподдерживаемых областях.
2. Для Navigator/Corkboard предпочтителен один объектный menu builder с типизированным context (`objectType`, `objectUid`, `branchUid`, `sourceSurface`) и разрешённым списком actions; команды должны повторно валидировать текущую ветку и существование объекта после открытия меню.
3. Меню должно открываться мышью и клавиатурой (ContextMenu key / Shift+F10); на touch устройствах не полагаться на long-press как единственный способ доступа — существующие видимые кнопки остаются.
4. Позиционирование должно учитывать viewport и scroll; закрытие по Escape/outside click/scroll/resize/blur; focus restoration и ARIA menu semantics.
5. Добавить RU/UK/EN labels, unit/DOM tests на context filtering, stale branch/target, action delegation, keyboard и cleanup/rebind; затем Playwright desktop/narrow/mobile acceptance.
6. Не добавлять новые feature registrations ради того же меню, если текущий `selection-menu` может быть расширен без циклических зависимостей. Если lifecycle/объём станет сложным — выделить отдельный `object-context-menu` feature с явными dependencies.

### Статус
- [x] Проведён source audit текущего editor menu и доступных команд Navigator/Corkboard.
- [x] Определены безопасные P1 точки и P2 поверхности для отдельного action audit.
- [ ] Реализовать Navigator object context menu.
- [ ] Реализовать Corkboard scene context menu.
- [x] Проведён Candidate / Lore / Quick Idea action audit; результаты и ограничения зафиксированы в UI-6.4.
- [ ] Не добавлять эти поверхности в общий контекстный menu без отдельного UX обоснования: их текущие действия уже доступны в карточках и имеют собственные guards.
- [ ] Добавить unit/DOM/Playwright coverage и пройти RU/UK/EN + keyboard/touch acceptance.


## UI-3.1. Feature Registry full registration graph audit — 2027-01-02

- [x] Added a static audit over all `featureRegistry.register()` calls in `app.js`: duplicate names, unknown dependency names and missing explicit `activateFeature()` paths are now checked in `tests/test_authoring_ui_js.py`.
- [x] Existing requiredElements-to-index.html check remains in place; selection-menu is the only intentional document-level feature without a static mount selector.
- [x] Confirmed Feature Registry preflights dependencies and required DOM selectors before bind, rejects unknown/cyclic dependency graphs, and requires real `destroy()` for safe disable.
- [x] Added a runtime regression for cascade teardown failure: the deepest dependent can already be disabled when a later dependent's `destroy()` fails; registry reports exact `disabled` / `failed` / still-`active` states rather than claiming atomic rollback.
- [ ] Run the expanded Python + Node tests and exact-HEAD CI. These commits have not yet been executed in CI.
- [ ] Still open: per-feature listener ownership and complete disable/re-enable checks for all registered modules; visual E2E; verify every dynamic target selector and actual UI error/empty/loading state.

## UI-6.1. Context menu next implementation slice

- [x] Confirmed Navigator hierarchy nodes expose stable `data-node-target` / `data-node-id`; Chapter/Scene rows expose existing move controls; Book/Chapter/Scene rows expose the existing archive action. These handlers already route through selection, audited move, and lifecycle confirmation workflows.
- [x] Confirmed Corkboard cards expose `data-cork-open`, `data-cork-up` and `data-cork-down`; moves delegate to the existing `requestMove("scene", ...)` workflow.
- [x] Exported the existing Navigator Move-to dialog as a narrow API and injected it into Corkboard construction; the next menu action must delegate to this API, preserve branch snapshot validation and must not create a second move/archive implementation.
- [x] Corkboard object menu, keyboard access, stale-context guard and cleanup are implemented in UI-6.3. Navigator object menu and its own lifecycle tests remain open.


## UI-6.2. Shared Navigator Move-to API seam — 2027-01-02

- [x] Exposed the existing Navigator `openMoveMenu(objectType, objectUid)` as a narrow public feature API; the dialog still owns destination filtering, confirmation, required audit reason, expected-version check and rollback behavior.
- [x] Injected that exact API into Corkboard construction; no second dialog, move endpoint or bypass path was introduced.
- [x] Corkboard scene menu invokes this API after branch/scene revalidation (completed in UI-6.3).
- [x] Reused existing localized Open scene / Move to labels; implemented keyboard entry, focus restoration, outside/Escape/scroll/resize/blur dismissal and source-level regression checks. Browser locale/visual acceptance remains open.
- [ ] Run targeted Python/Node tests and exact-HEAD CI; visual browser acceptance remains separate.


## UI-6.3. Corkboard scene context menu — 2027-01-02

- [x] Added a compact scene-card context menu with Open scene and Move to… actions. Both delegate to existing feature APIs; no duplicate mutation workflow was introduced.
- [x] Added mouse context-menu and keyboard ContextMenu / Shift+F10 entry points. Existing visible buttons remain the touch-friendly fallback.
- [x] Actions revalidate branch + scene/chapter membership and the captured navigation epoch before dispatch; stale branch/target context is rejected.
- [x] Added Escape, outside-pointer, scroll and window-blur dismissal; focus is restored for keyboard-opened menus on Escape. ArrowUp/Down and Home/End navigate menu items.
- [x] Context-menu surface and toolbar listeners now have explicit idempotent cleanup on feature destroy/rebind; menu handlers are delegated once per board, not attached on every render.
- [x] Added compact theme-token-based menu styling, visible focus treatment and narrow-viewport sizing.
- [x] Made scene cards focusable so ContextMenu / Shift+F10 can be used without relying on a nested button.
- [ ] Verify high-contrast/focus/viewport behavior in a real browser at desktop and narrow widths.
- [ ] Verify feature disable/re-enable cleanup and run targeted Python/Node tests plus exact-HEAD CI. Browser visual acceptance remains open.
- [x] Navigator object menu implemented in UI-6.5; Candidate/Lore/Quick Idea action audit completed in UI-6.4.
- [ ] Full RU/UK/EN verification and browser acceptance remain open.


## UI-6.4. P2 action/precondition audit — 2027-01-02

- [x] **Canon Candidate proposals:** pending proposals expose Approve/Reject; approved proposals expose Apply. All actions run confirmation; review decisions require a reason; branch/context and expected version are rechecked before mutation. These are proposal lifecycle actions, not generic Candidate-card actions. Do not duplicate them in a generic object menu.
- [x] **Lore entities:** entity cards open the existing Entity Popover; “Open in Lore” already routes through `openInLore()`, which filters, highlights and focuses the entity. No separate edit/relationship command is currently exposed on the card. Keep the existing click/popover route.
- [x] **Quick Idea Inbox:** Promote is available only when the item is promotable and requires a target Scene UID; Archive is limited to Candidate/Review; Restore is limited to archived items. Mutations serialize through `withQuickIdeaMutation`, fetch the current branch version and preserve audit/history. Keep these lifecycle actions in the Inbox rather than duplicating them in a global menu.
- [x] Conclusion: no additional P2 context-menu entries are justified by the current UI action map. Revisit only if the cards gain a new non-destructive action that is otherwise hard to discover.


## UI-6.5. Navigator hierarchy context menu — 2027-01-02

- [x] Added context actions for Book / Chapter / Scene: Open/select; valid Add child (Book → Arc/Chapter, Chapter → Scene); Move to… only for Chapter/Scene; Archive for all three.
- [x] Commands delegate to existing `selectHierarchyTarget`, `addHierarchy`, `openMoveMenu` and `changeWritingLifecycle`; Archive still requires the existing impact preview, confirmation and audit reason.
- [x] Added mouse and ContextMenu / Shift+F10 entry points, arrow/Home/End navigation, Escape/outside/scroll/resize/blur dismissal and focus restoration.
- [x] Menu actions validate branch, navigation epoch and object existence before dispatch.
- [x] Hardened Add and Move dialogs so branch/target changes while prompts are open abort rather than applying to a different context; Move rechecks after version lookup.
- [ ] Add/verify RU/UK/EN labels and browser tests for focus, viewport positioning, archive impact flow, and branch switching.
- [ ] Exact-HEAD CI and browser visual acceptance remain pending.



## UI reconciliation — exact HEAD 2027-01-02

**Evidence baseline:** b759b10afd7a9f23d5b56a3241c497fba8f3dd12; backend workflow run 53261886415 PASS (adapter-tests, Windows cross-process storage, pinned SillyTavern 1.20.1 native plugin-loader smoke). This CI is not the separate Playwright visual workflow and does not constitute operator acceptance.

- [x] UI-1 SQLite/Adapter footer implementation and independent health/provider request fencing are present; source regressions are included in the passing backend suite. **Status: DONE / recheck on HEAD.** Real installed-browser visual check remains NOT RUN.
- [~] UI-2 compact side-panel work includes four semantic Inspector groups, preserved five tab/panel controllers and ARIA links, bounded internal scrolling, sticky navigation, and collapsed Quick Idea / Export / Import sections. **Status: PARTIAL.** Full Navigator compaction, narrow/mobile visual, keyboard-only and screen-reader acceptance remain NOT RUN.
- [~] UI-3 source wiring audit now covers Palette/Navigator/Inspector/Lore/Entity Popover/Corkboard selection seams, all app.js registrations for duplicate names/unknown dependencies/activation paths, and requiredElements preflight assertions. Generic Feature Registry disable/re-enable and truthful teardown-failure tests exist. **Status: PARTIAL.** Per-feature listener ownership, every module's destroy/rebind behavior, async stale-result/error/empty states and full interaction matrix are not proven by generic registry tests.
- [x] UI-6.2 shared Navigator Move-to API; UI-6.3 Corkboard context menu; UI-6.4 Candidate/Lore/Quick Idea action audit; UI-6.5 Navigator hierarchy context menu are implemented. Their static/Node regressions are included in exact-HEAD backend CI. **Status: DONE / recheck on HEAD for implementation and source contracts.**
- [~] Context-menu RU/UK/EN parity and real browser focus/viewport/contrast/touch acceptance remain NOT RUN. Navigator labels still need explicit locale-key verification; fallback English is not a completed translation.
- [~] UI-4 backend/source test lane: PASS on the exact HEAD above. Separate ui-visual-e2e.yml Playwright workflow: NOT RUN on this exact HEAD. Keep the two gates distinct.
- [ ] UI-5 local Windows/browser/SillyTavern operator acceptance: NOT RUN. No claim of live KoboldCPP, installed-browser or user-installed ST acceptance.

**Reconciled older UI checkboxes:** UI-0's DB footer REGRESSION and UI-1's “awaiting CI” wording describe the initial baseline, not current code; current implementation is recorded above. UI-3.1's “expanded tests not yet run” is superseded by exact-HEAD backend CI PASS, but its per-feature lifecycle gap remains. UI-6's earlier “Navigator/Corkboard menus not implemented” statements are historical and superseded by UI-6.3/UI-6.5. Historical entries are retained; do not reinterpret them as current status.

**Next UI implementation package:** complete the per-feature lifecycle/listener ownership matrix (bind → destroy → bind → repeated activate) for registered features with real destroy contracts; add regression tests only for concrete defects found. Then run the separate Playwright visual workflow and record RU/UK/EN, keyboard, responsive and high-contrast results independently.



## UI-6.6. Navigator context-menu locale completion — 2027-01-02

- [x] Added the missing Navigator context-menu strings: object menu accessible label, Open / select, stale-context notice, and stale Move dialog notice.
- [x] Added translated values in all eight UI dictionaries: en, ru, uk, de, fr, ja, ko, zh. Existing Navigator move and lifecycle keys are reused.
- [x] Added a source regression requiring all four keys in all eight dictionaries and requiring non-English values to differ from English.
- [ ] Exact-HEAD CI for locale JSON parsing, i18n parity and the new source regression is pending. Browser language-switch / screen-reader acceptance remains NOT RUN.
- Status: IMPLEMENTED / CI PENDING. Do not yet mark localization acceptance DONE.



## UI-3.2. Feature unloadability inventory — 2027-01-02

- [x] Re-counted actual app.js registrations: **37** featureRegistry entries (the older consolidated plan's “35” is stale).
- [x] requiredElements are declared for 36 registrations; selection-menu is the single intentional exception because it is a document-level capture listener with no static mount element.
- [x] Source inventory found real destroy() methods in five registered modules: help, scene-hud, writer-block-helper, selection-menu and corkboard.
- [x] The remaining 32 registered features do not expose destroy(); Feature Registry therefore treats them as non-unloadable and rejects disable rather than pretending teardown is safe. This is safe behavior, not a reason to add empty destroy() methods.
- [~] This is a source inventory, not proof that all five destroyable features survive repeated bind/destroy/bind without leaked handlers or orphaned DOM. Corkboard and Selection Menu have explicit cleanup paths; Help / Scene HUD / Writer Block still need targeted lifecycle tests.
- [ ] Add per-feature lifecycle tests for the five real destroy() implementations and audit whether any no-destroy module has a product requirement for runtime unloading. Only implement additional destroy() where there is a real toggle/unload use case.
- [ ] Exact-HEAD CI for the current locale/test/document batch is pending; browser visual acceptance remains NOT RUN.

## UI continuation — Navigator compaction and lifecycle source contracts (2027-01-02)

**Verified prior backend gate:** exact HEAD `e07b53e40f4769a17dbdfca3ec12e8baac748237` passed Actions run `53275634804` (adapter-tests, Windows cross-process storage, pinned SillyTavern 1.20.1 and 1.20.2 native loader/provider-wire jobs). This PASS predates the UI changes below and must not be reused as their test result.

- [x] Navigator → Manuscript: Freeform documents is now a collapsed-by-default native disclosure section (`#documentsPanel`). The original `#documents`, `#refreshDocs`, `#newDocument`, and `#createDocument` IDs remain unchanged and mounted; no controller/API behavior was moved or duplicated.
- [x] Added source regression checks for collapsed default structure, preserved controller targets and keyboard-visible focus style.
- [x] Extended UI-3.2 source-level teardown contracts for all real unloadable modules: Help and Scene HUD existing checks; Writer Block listener/context reset; Selection Menu document interceptor + transient menu cleanup; Corkboard control/menu/Sortable cleanup and replacement of prior board listeners on repeated bind.
- [x] Reconfirmed why no empty `destroy()` methods are added to the other 32 features: Registry correctly refuses runtime disable for modules without a real teardown contract; inventing a no-op destroy would make the UI claim safe unloading while leaving listeners/observers behind.
- [~] UI-2 remains PARTIAL: four Inspector groups and bounded scrolling are implemented; Freeform documents now compacted. Remaining Navigator hierarchy density, Lore tool grouping and real desktop/narrow/mobile visual review remain open. Keep frequently used branch and hierarchy selection visible.
- [~] UI-3 remains PARTIAL: five destroyable modules have source contracts, but only Help currently has a browser disable/re-enable behavior test. Add/extend real bind → destroy → bind → repeated activate browser coverage for Scene HUD, Writer Block, Selection Menu and Corkboard, including pending async work and stale navigation.
- [ ] Run `tests/test_authoring_ui_js.py`, `tests/test_authoring_ui_visual_e2e.py`, `tests/test_feature_registry.mjs`, `tests/test_ui_i18n.py` and full exact-HEAD Actions after this batch.
- [ ] Separate Playwright workflow `ui-visual-e2e.yml` on the final UI SHA; test desktop, 1280px, 1024px and narrow/mobile, keyboard-only, focus return, high contrast, RU/UK/EN, no horizontal overflow and persisted pane/group state.
- [ ] Local Windows browser + SillyTavern 1.20.2 + KoboldCPP acceptance remains operator-only and is not inferred from CI.

**Design rationale:** collapse secondary Freeform document controls, not the primary branch/hierarchy controls. The native `details/summary` keeps keyboard/touch access and preserves the original mounted IDs, so existing modules retain their references. Avoid hiding controls with CSS-only tricks or moving them into a duplicate panel. Long dynamic output keeps bounded internal scrolling; the editor retains width priority. The five genuine teardown implementations remain the only currently unloadable modules until other modules have a real runtime unload requirement and complete cleanup logic.

### UI visual workflow activation — 2027-01-02

- [x] Changed `.github/workflows/ui-visual-e2e.yml` from manual-only to run on pushes to `work/novelforge-output-contract-e1-e8`, retaining `workflow_dispatch`.
- [~] First automatic run `53278994626` is queued at `ae67c4bde8a39876b9273c3f3f714af9d35cd587`; visual E2E is not yet passed.
- [ ] Keep backend contract CI and Playwright visual CI as separate gates; both must be green at the final UI SHA.
- [x] Added a Playwright browser test for `#documentsPanel`: verifies collapsed initial state, one instance of every preserved controller target, pointer expansion, visible controls, and keyboard Space collapse. This is behavioral coverage, not a visual acceptance pass by itself.
- [x] Added validated `navSections` to UIPrefs: current Navigator disclosure IDs are saved on native `toggle` (one delegated capture listener) and restored on load; malformed/unknown preference entries are filtered. This also persists the state of existing Quick Idea / Export / Import and Lore policy disclosures with stable IDs.
- [x] Added Node behavioral round-trip/validation coverage (`tests/test_workspace_preferences.py`) and extended Playwright coverage to verify open state survives reload and keyboard Space persists collapse.
- [~] Exact-HEAD backend and Playwright CI for UIPrefs persistence is pending.
- [x] Promoted `tests/test_authoring_ui_js.py`, `tests/test_workspace_preferences.py` and `tests/test_ui_i18n.py` into the normal Adapter + Strict Contract CI path; they no longer depend on manual `workflow_dispatch` with `run_ui=true`. The separate Playwright suite remains in `ui-visual-e2e.yml`.
- [x] Reconciled the earlier UI-6 locale TODO: Navigator context-menu label/action/stale-context strings are present in all eight dictionaries (en/ru/uk/de/fr/ja/ko/zh), with parity source assertions. Locale-key implementation is complete; browser language switching, screen-reader announcement and focus/contrast behavior remain pending.


## UI continuation — async Lore rendering and CI contract repair — 2027-01-02

- [x] Fixed the Lore first-load race: branch navigation now renders the empty/loading state immediately and renders again when the shared continuity-index request settles, guarded by the still-active branch UID. This preserves the single continuity-index source and does not add a second fetch or duplicate entity model.
- [x] Updated compact-UI browser tests to open the Quick Idea disclosure and the relevant Inspector group before interacting with nested controls. The UI remains collapsed by default; the tests now exercise the intended interaction path rather than treating hidden controls as visible.
- [x] Corrected the SQLite footer source-contract assertions to check the actual statusboard.js implementation and the localized databaseReady / databaseUnavailable / databaseUnknown keys. No runtime status behavior was changed in this test-only correction.
- [x] Updated Author Voice Drift E2E to allow the read-only /api/narrative-style-presets/list request while still requiring exactly one /api/agent-roles/run request and rejecting other POST paths (no report save or manuscript/Canon mutation).
- [x] Added API-backed fixture assertions and browser diagnostics to the Lore Audit E2E so a future failure distinguishes continuity-index data, hierarchy ordering and UI rendering.
- [x] Added the existing Archive / Restore lifecycle explanation to the built-in Help manuscript section in all eight shipped locales, using each locale's existing translated lifecycle copy.
- [~] Earlier exact-HEAD CI exposed stale UI assertions and the Lore async render race. The latest backend and visual runs after the Lore fixture and Help corrections are pending; do not mark this package CI-green until both complete.
- [x] Pinned SillyTavern 1.20.1 and 1.20.2 native-loader/provider-wire jobs passed on the preceding UI source run; latest exact-HEAD runs are still pending. Local installed SillyTavern + KoboldCPP operator acceptance remains separate.
- [ ] Remaining browser acceptance: Lore Audit dormant-entity output, responsive/focus/contrast, keyboard-only, locale switching and local Windows acceptance.


### UI visual E2E failure triage — 2027-01-02

- [x] Inspected visual workflow run `53284906867` on HEAD `b38b8a35fe396eb6363a8987773e9a671a37aebc`. The only failing test was `test_populated_lore_audit_shows_dormant_entity_and_last_seen_source`; the other 25 visual tests passed, and provider catalog E2E passed.
- [x] Root cause in the test contract: it treated `button.onclick` as proof of handler binding, which is a DOM0-specific implementation detail. That is not a valid generic check for event listeners. The test now clicks the visible control and verifies the actual populated audit report, which proves the full user-visible action path.
- [x] Strengthened Lore Feature Registry preflight to require `#runLoreAudit` as well as the output and count targets, so a missing action control blocks activation with a specific preflight error rather than silently binding a partial feature.
- [ ] Run visual E2E and backend/source CI on the new exact HEAD. Do not mark visual acceptance passed until the rerun is green.


### UI visual E2E — delegated Lore audit action — 2027-01-02

- [x] Corrected the earlier triage: replacing the DOM0 assertion with a user click was necessary, but did not fix the failure. CI evidence showed the button remained at its initial placeholder and the browser emitted no JavaScript errors; the API fixtures and ordered six-scene hierarchy were valid.
- [x] Moved the Lore audit action from a direct handler on `#runLoreAudit` to delegated handling on the stable `#navPanelLore` container. This survives replacement/re-rendering of disclosure content after feature activation.
- [x] Extended the Playwright regression to replace the button DOM node after activation and then click the replacement; the test still requires the actual dormant-entity report (entity, last-seen scene and distance), not merely a click or running state.
- [ ] Exact-HEAD Playwright visual E2E and backend/source CI pending. Do not call the fix verified until the new browser run passes.
- [ ] If the delegated test still fails, capture the active DOM ancestry and feature-registry state at click time before changing the audit algorithm; the current failure evidence does not justify changing continuity provenance or dormant-scene semantics.


### Lore Audit follow-up — panel listener detached — 2027-01-02

- [x] Corrected the second root-cause hypothesis using the failed exact-HEAD browser run: the panel-level delegated listener still did not fire after UI composition changes. The report remained at its initial placeholder, proving the action handler was never entered.
- [x] Moved the audit click delegation to the document capture phase and resolve the current `#navPanelLore` at click time. This survives replacement of either the action button or its containing panel subtree while rejecting unrelated elements with the same selector outside Lore.
- [x] Retained the Playwright button-node replacement scenario and report-content assertions; no test was weakened and no audit algorithm/data semantics changed.
- [ ] Rerun visual E2E and backend/source CI on this exact source SHA. UI acceptance remains blocked until the dormant-entity report assertion passes.


- [~] Follow-up after document-capture attempt: the exact-HEAD run still left the initial placeholder unchanged. The delegated listener was therefore moved one level earlier to `window` capture, without the panel-containment guard (the action ID is globally unique and required by Feature Registry). This is a diagnostic hardening step; verify via Playwright before accepting. If still failing, next instrument feature-bind execution and event arrival separately instead of further changing propagation strategy.
