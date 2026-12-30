# 109. Передача 3D-моделирования в Codex/ChatGPT (v0.65.0, 26.12.2026)

> **Исторический контекст.** Актуальный канон **v0.74.0**: flat 0° (56 мм), 10 модульных плат, 8 жгутов
> (незавершённая сборка — B-210), один экран MAIN (без переключателя; FX — в демо).
> См. [docs/115](115-3d-modular-power-flat.md), [docs/117](117-3d-validation.md), [docs/118a](118a-real-board-models.md), [docs/47](47-display-selection.md).

Владелец пробует отдать 3D-моделирование Букифона Codex/ChatGPT и/или OpenCode. Этот файл — **пакет
передачи**: что уже есть, что сломано/исправлено, что просить, как проверить и что нельзя ломать.
Не заменяет `CODEX.md` (кодекс ревью 3D/кода) и `docs/108` (карта связей).

## 1. Цель 3D-этапа

**Визуально утвердить инструмент до заказа железа:** корпус B-light, точная Lapka-42 (42 клавиши, без
пересечений/неправильных поворотов), 16 энкодеров, 5″ экран, 10 джеков, 2 фейдера, 4 платы
(CORE-2, PANEL-2 left/right, PWR-2) на своих местах, **кабели/разъёмы** и **софт на экране** (UI800
MAIN; FX — в демо). Только после «ок» владельца — заказы. **3D — не электрическая разводка и не для заказа.**

## 2. Текущий срез: release **v0.65.0 = 5ec0b8d**, acceptance head **b64f1c8**, демо-коммиты после релиза (1c03dd8/b64f1c8); с v0.66.0 — см. HEAD

| Что | Где | Статус |
|---|---|---|
| Интерактивный viewer (RU/EN) | `docs/virtual/`, `docs/en/virtual/`, `docs/assets/virtual/viewer.js` | ✅ 7 ракурсов: герой/сверху/сзади/платы/разнести/ядро/**связи**; слои: корпус, платы, подписи, кабели, клавиши; один экран MAIN (без переключателя; FX — в демо) |
| Модель/данные | `docs/assets/virtual/model.json`, `tools/build_virtual_assets.py` | ✅ 42 keys, 16 encoders, 10 jacks, 2 faders, 4 boards, **v0.70.0: default 10 modules / 20 connectors / 10 cables; legacy 17 connectors / 8 cables; real Lapka-42 outlines; LED/POWER view** |
| Клавиши | spec `spec/panel-spec-v0.4.json`; viewer ставит `rotation.z = +angle_deg` | ✅ **0 пересечений** (было 32 пары при знаке `-angle_deg`); зазор ≥0.49 мм; аудит `state.keyOverlaps` + `tools/test_virtual.js` |
| Платы | `mechanical/board-fit/board-spec.json`; `mechanical/stl_v05_B_light/*.stl` | ✅ реальные габариты/положения (CORE 200×108 z22; PWR 90×70 z9.5; PANEL-2 L/R 180×190 z47.2 ∥ панели 8°; зазор 12 мм) |
| Текстуры плат | `docs/assets/virtual/pcb_*.jpg` (floorplan) | ✅ карта блоков/разъёмов, **случайные «трассы» убраны**; реальная трассировка — после B-09 |
| Связи | `docs/108-board-interconnect.md`, `model.json.connectors/cables` | 🟡 **предложение**: координаты разъёмов из каркасов `hardware/*/rev1/*.kicad_pcb` + origin board-fit; уточнить на PCB |
| Открытый разрыв | PANEL-2 right: в rev1/схеме только джеки J06–J10, **нет разъёмов/связи** с left/CORE | ⚠ **B-148** — решение до трассировки (2 шлейфа через шов / прямые кабели / одна плата / rigid-flex); в 3D v0.69.0 — сервисный проект right→CORE (2 жгута, не утверждён) |
| Blender | 8° `.blend/.glb` (3.4/3.8 МБ; **удалены в v0.72**; актуальные реальные GLB — `docs/assets/virtual/models/real/`) + `mechanical/generator/blend_v05_B_light.py` (legacy 8°) | ✅ metric units (scale_length=0.001), `BODY_DIMS_MM 380×210×58.5`; GLB экспортирован; открывается в Blender 4.2+ |
| Рендеры | `docs/assets/virtual/renders/{hero,top,rear,boards,exploded,cutaway,page,wiring}.jpg` | ✅ перегенерированы из исправленного viewer |
| Софт на экране | `docs/assets/virtual/screen-main.jpg`; один экран MAIN (без переключателя; FX — в демо) | ✅ host-рендер UI800; на железе — после P1 |
| Проверка | `node tools/test_virtual.js` | ✅ PASS (RU/EN, 7 ракурсов, 0 пересечений, cables 8, connectors 13, один экран MAIN, toggles, auto-rotate) |

**Исторический баг:** viewer использовал `rotation.z = -angle_deg` (знак от PIL-рендера, где Y вниз) —
клавиши поворачивались в другую сторону и пересекались (32 пары, до 20.6 мм²). Исправлено в v0.65.0:
`+angle_deg` (как в spec и Blender `render_v05_light.py`). **Не откатывать знак.**

## 3. Что можно поручить Codex/ChatGPT

1. **Ревью/улучшение геометрии 3D:** проверить клавиши (0 пересечений, зазор, соответствие Lapka-42),
   высоты/вылеты ручек, клавиш, экрана, джеков, фейдеров; крышки/панель/зазор PANEL-2 12 мм;
   нет ли пересечений корпуса/плат/стоек; проверить `keyOverlaps`, `fitcheck`.
2. **Более красивая/точна́я модель** (если Codex умеет): обновить `.blend`/`.glb`/STL-плейсхолдеры
   (keycap-профиль, ручки, джеки), материалы/свет; сохранить **точные позиции/углы из spec** и
   совместимость с `viewer.js`/`model.json`; можно предложить свой viewer, но данные/тесты — сохранить.
3. **Связи/кабели:** уточнить маршруты по разъёмам, длины/радиусы/вылеты, **решить B-148** (правый шов);
   показать кабели и разъёмы понятнее (цвета/подписи/легенда); **не выдавать кабели за проверенную
   разводку** — помечать «проект, уточнить на PCB».
4. **Платы:** можно улучшить floorplan-текстуры (блоки/разъёмы/зоны), но **не рисовать случайные
   трассы как «разводку»**; реальные трассы — только после B-09.
5. **Рендеры/видео:** новые hero/top/wiring/boards/exploded рендеры (Blender GPU на `pole`), при
   желании — 360°/видео для сообщества.
6. **VR (Quest 3):** WebXR-режим (стерео, контроллеры, поворот/масштаб, MAIN; FX — в демо) — задача B-152;
   если Codex сделает 3D лучше, VR-слой подключаем к нему.

## 4. Что НЕ делать (концепт-страж + честность)

- Не менять геометрию Lapka-42/углы/размеры «на глаз» без согласования: spec — единственный источник
  (AGENTS §3); любые отклонения — в `spec/90` (D-xx) и с одобрения владельца.
- Не допускать пересечений клавиш; знак поворота — `+angle_deg`; проверка `state.keyOverlaps === 0`.
- Не «рисовать трассы» как настоящую разводку; не заявлять, что PCB проверена/готова к заказу.
- Не менять/не удалять **B-148** (разрыв правой PANEL-2) — только предлагать варианты с плюсами/минусами.
- Не наращивать UI-перегруз/мелкий текст; концепция — `CONCEPT.md` (цвет→форма→объём→цифры).
- **Не заказывать** оборудование/печать до утверждения 3D и софта владельцем (условие 26.12).
- Не ломать `tools/test_virtual.js`, `tools/check_all.sh`, `security_scan.sh`; не менять теги.

## 5. Материалы для передачи (Codex: открыть/приложить)

- `CODEX.md` (кодекс ревью 3D/кода), `CONCEPT.md`, `AGENTS.md`.
- `docs/99-virtual-prototype.md` (как сделано, §7 — v0.65.0), `docs/108-board-interconnect.md` (связи/B-148),
  `docs/93-architecture.md` (платы/разъёмы), `docs/82-pcb-layout-plan.md`, `docs/45-case-variants.md`,
  `hardware/core2/interfaces.md`, `hardware/panel2/interfaces.md`.
- `spec/panel-spec-v0.4.json`, `mechanical/board-fit/board-spec.json`,
  `mechanical/generator/assembly_v05_B_light.json`, `mechanical/stl_v05_B_light/*.stl`.
- `tools/build_virtual_assets.py`, `docs/assets/virtual/viewer.js`, `docs/assets/virtual/model.json`,
  `docs/assets/virtual/pcb_*.jpg`, `docs/assets/virtual/screen-main.jpg`,
  `docs/virtual/index.html`, `docs/en/virtual/index.html`.
- `mechanical/generator/render_v05_light.py`, `mechanical/generator/blend_v05_B_light.py`,
  `docs/assets/virtual/renders/*.jpg` (v0.72), реальные GLB — `docs/assets/virtual/models/real/`.
- `tools/test_virtual.js`, `tools/test_demo_lapka.js`.

## 6. Команды проверки

```bash
# из корня репо
python3 -m http.server 8124 --directory docs   # http://127.0.0.1:8124/virtual/ и /en/virtual/
node tools/test_virtual.js                     # PASS: RU/EN, 9 ракурсов, 0 пересечений, 10 модульных плат, 8 жгутов/16 разъёмов, один экран MAIN
bash tools/check_all.sh                        # 8/8
bash tools/security_scan.sh                    # ok
# Blender (на pole / локально, Blender 4.2+)
~/blender/blender -b -P mechanical/generator/blend_v05_B_light.py   # пересобрать .blend
~/blender/blender -b -P mechanical/generator/render_v05_light.py -- --only top --gpu 1 --samples 32
```

**Критерии приёмки улучшенной модели (после приёмки Codex):** 42 клавиши Lapka-42 (0 пересечений по
**фактическим mesh transforms**, negative fixture обязана давать FAIL; зазор/углы из spec); 16 энкодеров/
10 джеков/2 фейдера/экран; 4 платы на board-fit позициях; зазор PANEL-2 12 мм; **уникальные `uid` разъёмов
(`board:Jxx`), кабели ссылаются на uid, manifest endpoints валиден**, проверка коллизий/радиусов с реальными
MPN — обязательна до заказа; один экран MAIN (FX — в демо); `.blend` + GLB с metric units; `test_virtual.js`/`test_demo_lapka.js` PASS;
дисклеймеры; B-148 решён или явно открыт; MEMS J16↔J19 — исправить pinout до заказа. Полный отзыв приёмки —
[docs/reviews/chatgpt-review-2026-12-26-3d-acceptance.md](reviews/chatgpt-review-2026-12-26-3d-acceptance.md) (3D и демо — ACCEPT WITH FIXES; связи — не приняты как электрическое решение).

## 7. OpenCode (локально, MacBook)

`/opt/homebrew/bin/opencode` — установлен (1.18.30, symlink в Cellar; конфиг `~/.config/opencode/opencode.jsonc`,
auth `~/.local/share/opencode/auth.json`, лог `~/.local/share/opencode/log/opencode.log`). На 26.12.2026
неинтерактивные прогоны `opencode --version`/`opencode run ...` из этого агента **зависают/убиваются по
таймауту** (PTY тоже); последние логи — Sep 2026, провайдер `zai-coding-plan/glm-5.3`. Нужно обновить/
переустановить или запустить интерактивно с TTY; после подтверждения владельцем — использовать OpenCode
для кода/ревью (с теми же правилами AGENTS §8–9, без секретов в промптах). Если Codex/OpenCode даст
лучшую 3D-модель — принимаем её в viewer после проверки по §6, старую модель храним в git-теге v0.65.0.
