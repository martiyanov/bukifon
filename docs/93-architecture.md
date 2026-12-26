# Архитектура «Букифона» (срез 26.12.2026, v0.58.0)

Документ отвечает на вопрос «из чего состоит проект и как части связаны». Статус и блокеры —
[STATUS.md](../STATUS.md) и [docs/75](75-release-readiness.md); задачи — [BACKLOG.md](../BACKLOG.md).

## 1. Продукт в одном абзаце

Открытый настольный синтезатор-сэмплер-секвенсор: **42 клавиши Lapka-42, 16 энкодеров,
5″ 800×480, 10 джеков, 2 фейдера, микрофон**; корпус печатается на 3D-принтере; железо —
KiCad (CERN-OHL-S-2.0), прошивка — C++17 (GPL-3.0-or-later), документация — CC-BY-SA-4.0.
Позиционирование и философия — [docs/68](68-interface-philosophy.md), [docs/79](79-competitors-2026.md).

## 2. Системная схема

```
                     ┌──────────────────── PANEL-2 (2× 180×190, ∥ панели) ───────────────────┐
                     │ 42× Choc (Lapka-42) · 16× EC11 · 2× фейдер · 10× джек · 17× WS2812      │
                     │ 4× MCP23017 (клавиатура/энкодеры) · MCP3208 (фейдеры/джэки) · LCD FFC-40  │
                     │ MEMS ICS-43434 (I2S1) ── J16 ──┐                                         │
                     └───────────────────────────────┼─────────────────────────────────────────┘
                                                     │ J16↔J19 (IDC-6, 1:1), J13/J14, J12
                     ┌───────────────────────────────┼─────────────────────────────────────────┐
                     │ CORE-2 rev.3 (200×108, 6L)    ▼                                         │
                     │ ESP32-P4 (DSP/UI/USB HS) + ESP32-C6 (Wi-Fi/BLE) + 32 МБ PSRAM + 16 МБ   │
                     │ PCM5102A DAC → LINE/PHONES · PCM1808 ADC ← LINE IN · MAX9814 + TS5A ← mic │
                     │ USB-C HS (UAC2 8×8 + MIDI + HID + CDC) · microSD (SDIO 1-bit) · CV/GATE  │
                     │ I2S1 MEMS · J19 mic · J20 TRS mic · J17/J18 CV/GATE · J13/J14/J15/J16     │
                     └───────────────────────────────┬─────────────────────────────────────────┘
                                                     │ J3 IDC-20 (VSYS) + J4 IDC-12 (упр.)
                     ┌───────────────────────────────▼─────────────────────────────────────────┐
                     │ PWR-2 rev.1 (90×70, 4L, 2 oz)                                            │
                     │ 1S LiPo/BMS (BQ29700) · заряд BQ24074 · fuel gauge MAX17048              │
                     │ +12 В 330 мА (TPS61088) · −12 В 95 мА (LMR33630) · +5 В 1.6 А (TPS61088) │
                     │ +5V_LED (switched) · master switch · protection                         │
                     └──────────────────────────────────────────────────────────────────────────┘
```

Корпус: 4 варианта (A flat, B 8°, B-light 8° 228.9 г, C 12° + батарейный отсек/подставка) +
B_mic/C_mic; PANEL-2 крепится **параллельно верхней панели** (0.00°, зазор 12 мм), клавиши —
точная геометрия Lapka-42 (0.006 мм). [docs/45](45-case-variants.md), [docs/82](82-pcb-layout-plan.md).

## 3. Платы и ревизии

| Плата | Ревизия / статус | Слои | Что на ней | Документ |
|---|---|---|---|---|
| **CORE-2** | rev.3, PRE-FREEZE | 6L, 1.6 мм | P4, C6, PSRAM/flash, DAC/ADC, mic-тракт, USB HS, SD, CV/GATE | `hardware/core2/` |
| **PANEL-2** | rev.3, PRE-FREEZE; 2 платы 180×180 | 4L | 42 Choc, 16 EC11, 10 jacks, 2 фейдера, 4× MCP23017, MCP3208, WS2812, MEMS, FPC-40 | `hardware/panel2/` |
| **PWR-2** | rev.1, PRE-FREEZE | 4L, 2 oz | BMS/заряд/гаджет, ±12 В, +5 В, +5V_LED | `hardware/power2/` |
| **CORE-S3** | rev.0 (lite) | 4L | S3-профиль: SPI-экран, USB FS stereo | `hardware/cores3/` |

ERC: CORE-2 0/0, PANEL-2 0/6w, PWR-2 0/0. Интерфейсы: `interfaces.md` каждой платы; единый реестр
решений — `spec/90-requirements-registry.md` (R-01…R-46, D-01…D-108). **PCB rev.1** (каркасы):
`hardware/*/rev1/` — 4 платы, контуры/крепёж/keepout, нетлист и футпринты, DRC 0/0; до заказа —
трассировка (см. BACKLOG B-09/B-10).

## 4. Прошивка

```
firmware/
  src/
    io/        gen.*, sequencer.*, ext_sequencer.*, mic.*, midi/…
    storage/   project_v2.*, preset_bank.*, storage_backend.* (atomic A/B)
    modules/   module_host_v0.*, module_manifest.*, module_loader.*, lua_layer.*
    ui/        ui800.cpp, ui_theme.cpp, i18n.cpp, font_cyrillic6x8.*
    factory/   selftest.* (21 пункт), identity, hw_backends
    hal/       board_cores2, board_cores3, display_rgb565
    usb/       uac2_8x8.*
    sim/       simulator.cpp (host UI)
  tests/       407 host-тестов, REPORT.md
  bench/       host/host_p4/host_s3 + сценарии
  idf_p4/      ESP-IDF 5.5: app_main (bring-up), partitions.csv, NVS backend
  artifacts/   UI PNG, factory PNG
  modules/examples/  mod_tape_delay, mod_euclid_arp
```

**Поток данных:** ввод (клавиатура/энкодеры/фейдеры/MIDI/USB) → `sequencer` (4 внутренних партии +
8 EXT MIDI-треков, GEN) → внутренний синтез (4-оп FM + wavetable + SVF, 8 голосов на P4) и/или
MIDI-out; мастер-микс → DAC/USB UAC2; микрофон (I2S MEMS/линейный вход) → запись/битбокс →
пэды/шаги. UI 800×480 читает состояние и рисует 7 вкладок; сохранение — project v2 `.bkfp`
(CRC32, миграция v1, транзакционная загрузка через atomic A/B). Модули — SDK v0.2 (манифест,
проверки API/ABI/SHA до исполнения; динамика — после P1). Детали: [docs/66](66-ux-implementation.md),
[docs/70](70-external-sequencer.md), [docs/71](71-mic-voice.md), [docs/24](24-module-sdk.md).

**Сборка/тесты:** `make -C firmware/host test` → 407/407; `bash tools/ci_p4_remote.sh` → GCC-тесты +
`idf.py build` (bin 369 552 Б, factory 1 МиБ, 65 % free). P4-приложение — bring-up: I2C-скан 8/8,
RGB565-паттерны, engine bench, MEMS, NVS self-test. Фабричный self-test 21 — `docs/42`.

## 5. Софт/веб/экосистема

| Часть | Сейчас | План |
|---|---|---|
| Сайт | **https://bukifon.ru/** (HTTPS, канон; `.com` → 301), RU/EN, `/demo/`, «Скачать», бэкапы/TLS | поддержка |
| Демо | 800×480-подобный UI, WebAudio FM, Web MIDI, микрофон, 4+8 треков, GEN, project v2, UX-тест 8 задач, RU/EN | → PWA-приложение (docs/86) |
| DAW-плагин | нет | CLAP → VST3/AU (JUCE 8), общий движок (docs/86) |
| Софтовые модули | нет | `.bkm` machine/effect/generator, SD→USB→Wi-Fi (C6), Ed25519, sandbox (docs/91) |
| Документация | 95+ док., 691 ссылка, site | EN-переводы, обновление |

Деплой сайта: `tools/deploy_vds.sh`, `deploy/nginx/bukifon.conf`, `deploy/vds/*`; VDS — nginx,
certbot, ежедневный бэкап, auto-TLS watcher. [docs/88](88-vds-deploy.md).

## 6. Репозиторий и качество

- `spec/panel-spec-v0.4.json` — единственный источник геометрии панели; `spec/90` — требования/решения.
- `BOM-p4.csv`, `BOM-s3.csv` — продуктовые BOM; `hardware/*/BOM-*.csv` — платы.
- `tools/`: `check_all.sh` (8 групп: панель, корпус, тесты, сайт, версии, реестр, BOM↔netlist, ссылки),
  `security_scan.sh`, `make_rc_bundle.sh`, `ci_p4_remote.sh`, `verify_release_bundle.sh`,
  `check_fab_package.py`, `check_docs_links.py`, `deploy_vds.sh`, `export_fab_dryrun.sh`.
- `docs/75` — ворота G1–G12; `docs/90` — итоговый отчёт; `docs/92` — бриф для внешнего ревью.
- CI: `.github/workflows/ci.yml` (host-тесты, ссылки, BOM↔netlist, security), Pages workflow.
- Лицензии: CERN-OHL-S-2.0 (железо), GPL-3.0-or-later (прошивка), CC-BY-SA-4.0 (доки); `NOTICE`.

## 7. Архитектурные решения (ключевые)

- **P4 — основной MCU** (RGB565/DSI, USB HS 8×8, 32 МБ PSRAM); H743 — fallback (CORE-2-H743);
  S3 — lite. Окончательно — после P1 (docs/56), сейчас PRE-FREEZE.
- **Зеркальная карта**: 16 ручек ↔ 16 ячеек экрана; левые 8 — страница, правые 8 — макросы (docs/68).
- **12 треков**: 4 внутренних + 8 внешних MIDI, общий GEN/транспорт/clock (docs/70).
- **Голос как вход**: MEMS + 3.5 мм jack, mute+LED, запись/битбокс, вокодер — v1.1 (docs/71).
- **Хранение**: atomic A/B, CRC32, recovery; project v2 объединяет партии/EXT/mic/модули.
- **Модульность**: аппаратные картриджи/деки + софтовые `.bkm` (docs/91) + DAW-плагин (docs/86).

## 8. Ограничения (честно)

S3-lite — SPI-экран и стерео USB; лупер/вокодер — v1.1; p-lock CC — только внешние треки (1 CC);
USB-MIDI host — опция rev.3; батарея — опция; Module SDK v0.2 экспериментальный; PCB rev.1 —
каркас (328 упрощённых падов, GND не залиты); v1.0-rc не выпущен (см. STATUS.md).

## 9. Обновление 26.12.2026: эффекты, сайт, краудфандинг

- **FX:** глобальная цепь уже в `engine.cpp` (drive → chorus → delay → limiter; bitcrush). План v1.1 —
  reverb (FDN), compressor, 5-band EQ, flanger + **внешний FX-режим** `AUDIO IN → PCM1808 → P4 → FX →
  PCM5102A → LINE/PHONES`; подробности и research — [docs/96](96-effects.md), задачи B-56…B-63.
  Решение D-109: отдельный DSP в rev.1 не добавлять; co-processor (Daisy/SHARC/BF707) — только rev.2
  после отрицательного B-56.
- **Сайт:** цель — объяснить идею, честно показать статус «в разработке» и пригласить к участию;
  RU/EN-паритет; секции «Зачем этот сайт», «Как помочь», «Эффекты», «Краудфандинг»; docs/98.
- **Краудфандинг:** предзапуск (платежи не принимаются); две кампании — R&D/patron (сейчас) и
  product preorder (после EVT1); площадки и бюджет — [docs/97](97-crowdfunding.md), R-49/D-111.

## 10. Виртуальный прототип и внешняя интеграция (26.12.2026)

- **`/virtual/`** (RU/EN): Three.js-сцена из STL B-light + spec v0.4 + board-fit; все платы и концепт
  разводки; слои/ракурсы; `tools/build_virtual_assets.py`, `docs/assets/virtual/`; трассы — не
  проверенная разводка (B-85/B-86, docs/99). GPU-рендер на `pole` (Blender OPTIX) — docs/48 §7.
- **Внешняя интеграция:** MIDI-станция/контроллер (B-93), внешний секвенсор (B-94), выходная шина
  аудио/MIDI/CV/GATE (B-95), send/return (B-99), аналоговые картриджи/бэкплейн (B-96/B-100; только
  rev.2/3 — в rev.3 разъёма нет), USB-host research (B-97); docs/100.
