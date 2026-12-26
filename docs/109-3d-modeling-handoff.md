# 109. Передача 3D-моделирования в Codex/ChatGPT (v0.65.0, 26.12.2026)

Владелец пробует отдать 3D-моделирование Букифона Codex/ChatGPT и/или OpenCode. Этот файл — **пакет
передачи**: что уже есть, что сломано/исправлено, что просить, как проверить и что нельзя ломать.
Не заменяет `CODEX.md` (кодекс ревью 3D/кода) и `docs/108` (карта связей).

## 1. Цель 3D-этапа

**Визуально утвердить инструмент до заказа железа:** корпус B-light, точная Lapka-42 (42 клавиши, без
пересечений/неправильных поворотов), 16 энкодеров, 5″ экран, 10 джеков, 2 фейдера, 4 платы
(CORE-2, PANEL-2 left/right, PWR-2) на своих местах, **кабели/разъёмы** и **софт на экране** (UI800
MAIN/FX). Только после «ок» владельца — заказы. **3D — не электрическая разводка и не для заказа.**

## 2. Текущий срез (v0.65.0, `main = 5ec0b8d`)

| Что | Где | Статус |
|---|---|---|
| Интерактивный viewer (RU/EN) | `docs/virtual/`, `docs/en/virtual/`, `docs/assets/virtual/viewer.js` | ✅ 7 ракурсов: герой/сверху/сзади/платы/разнести/ядро/**связи**; слои: корпус, платы, подписи, кабели, клавиши; экран MAIN/FX |
| Модель/данные | `docs/assets/virtual/model.json`, `tools/build_virtual_assets.py` | ✅ 42 keys, 16 encoders, 10 jacks, 2 faders, 4 boards, **13 connectors, 8 cables** |
| Клавиши | spec `spec/panel-spec-v0.4.json`; viewer ставит `rotation.z = +angle_deg` | ✅ **0 пересечений** (было 32 пары при знаке `-angle_deg`); зазор ≥0.49 мм; аудит `state.keyOverlaps` + `tools/test_virtual.js` |
| Платы | `mechanical/board-fit/board-spec.json`; `mechanical/stl_v05_B_light/*.stl` | ✅ реальные габариты/положения (CORE 200×108 z22; PWR 90×70 z9.5; PANEL-2 L/R 180×190 z47.2 ∥ панели 8°; зазор 12 мм) |
| Текстуры плат | `docs/assets/virtual/pcb_*.jpg` (floorplan) | ✅ карта блоков/разъёмов, **случайные «трассы» убраны**; реальная трассировка — после B-09 |
| Связи | `docs/108-board-interconnect.md`, `model.json.connectors/cables` | 🟡 **предложение**: координаты разъёмов из каркасов `hardware/*/rev1/*.kicad_pcb` + origin board-fit; уточнить на PCB |
| Открытый разрыв | PANEL-2 right: в rev1/схеме только джеки J06–J10, **нет разъёмов/связи** с left/CORE | ⚠ **B-148** — решение до трассировки (2 шлейфа через шов / прямые кабели / одна плата / rigid-flex); в 3D — розовые проектные швы |
| Blender | `docs/assets/virtual/bukifon-b-light-assembly.blend` (3.4 МБ, 162 объекта, 8 NURBS-кабелей) + `mechanical/generator/blend_v05_B_light.py` | ✅ открывается в Blender 4.2+; крутится |
| Рендеры | `docs/assets/virtual/renders/{hero,top,rear,boards,exploded,cutaway,page,wiring}.jpg` | ✅ перегенерированы из исправленного viewer |
| Софт на экране | `docs/assets/virtual/screen-main.jpg`, `screen-fx.jpg`; переключатель MAIN/FX | ✅ host-рендер UI800; на железе — после P1 |
| Проверка | `node tools/test_virtual.js` | ✅ PASS (RU/EN, 7 ракурсов, 0 пересечений, cables 8, connectors 13, screen, toggles, auto-rotate) |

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
6. **VR (Quest 3):** WebXR-режим (стерео, контроллеры, поворот/масштаб, MAIN/FX) — задача B-152;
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
  `docs/assets/virtual/pcb_*.jpg`, `docs/assets/virtual/screen-{main,fx}.jpg`,
  `docs/virtual/index.html`, `docs/en/virtual/index.html`.
- `mechanical/generator/render_v05_light.py`, `mechanical/generator/blend_v05_B_light.py`,
  `docs/assets/virtual/bukifon-b-light-assembly.blend`, `docs/assets/virtual/renders/*.jpg`.
- `tools/test_virtual.js`.

## 6. Команды проверки

```bash
# из корня репо
python3 -m http.server 8124 --directory docs   # http://127.0.0.1:8124/virtual/ и /en/virtual/
node tools/test_virtual.js                     # PASS: 7 ракурсов, 0 пересечений, cables 8, connectors 13, screen
bash tools/check_all.sh                        # 8/8
bash tools/security_scan.sh                    # ok
# Blender (на pole / локально, Blender 4.2+)
~/blender/blender -b -P mechanical/generator/blend_v05_B_light.py   # пересобрать .blend
~/blender/blender -b -P mechanical/generator/render_v05_light.py -- --only top --gpu 1 --samples 32
```

**Критерии приёмки улучшенной модели:** 42 клавиши Lapka-42 (0 пересечений, зазор, углы из spec);
16 энкодеров/10 джеков/2 фейдера/экран на местах; 4 платы на board-fit позициях; зазор PANEL-2 12 мм;
13 разъёмов/8 кабелей (или согласованная замена) с подписями; MAIN/FX на экране; `.blend` открывается;
`test_virtual.js` PASS; дисклеймеры «концепт/не трассировка/не для заказа» сохранены; **B-148** либо
решён, либо явно оставлен как открытый вопрос владельцу.

## 7. OpenCode (локально, MacBook)

`/opt/homebrew/bin/opencode` — установлен (1.18.30, symlink в Cellar; конфиг `~/.config/opencode/opencode.jsonc`,
auth `~/.local/share/opencode/auth.json`, лог `~/.local/share/opencode/log/opencode.log`). На 26.12.2026
неинтерактивные прогоны `opencode --version`/`opencode run ...` из этого агента **зависают/убиваются по
таймауту** (PTY тоже); последние логи — Sep 2026, провайдер `zai-coding-plan/glm-5.3`. Нужно обновить/
переустановить или запустить интерактивно с TTY; после подтверждения владельцем — использовать OpenCode
для кода/ревью (с теми же правилами AGENTS §8–9, без секретов в промптах). Если Codex/OpenCode даст
лучшую 3D-модель — принимаем её в viewer после проверки по §6, старую модель храним в git-теге v0.65.0.
