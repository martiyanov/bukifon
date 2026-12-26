# ARCHITECTURE — Букифон

Краткая карта системы; полный документ — [docs/93-architecture.md](docs/93-architecture.md).
Статус — [STATUS.md](STATUS.md); задачи — [BACKLOG.md](BACKLOG.md).

- **Железо:** CORE-2 rev.3 (ESP32-P4 + C6, USB HS 8×8, DAC/ADC, mic-тракт) ← J13/J14/J16/J19 →
  PANEL-2 rev.3 (2 платы 180×180: 42 Lapka-42, 16 EC11, 10 джеков, 2 фейдера, 4× MCP23017,
  MEMS, LCD FFC-40) + PWR-2 rev.1 (BMS, ±12 В, +5 В, +5V_LED); корпуса A/B/B-light/C.
- **Прошивка (C++17):** 12 треков (4 внутр. + 8 MIDI), GEN, UI 800×480 (7 вкладок, RU/EN),
  project v2 `.bkfp` (CRC32, миграция), storage A/B+recovery, self-test 21, Module SDK v0.2,
  P4 bring-up/partitions/NVS; 407 host-тестов.
- **PCB rev.1:** 4 каркаса KiCad, DRC 0/0, нетлист/футпринты; трассировка — после MCU freeze.
- **Веб:** bukifon.ru (VDS, nginx/TLS), демо + UX-тест; PWA/DAW-плагин/софтовые модули — бэклог.
- **Документы и проверки:** docs/75 (ворота), docs/90 (отчёт), docs/82/83 (layout/fab), docs/84/85
  (цена/supply), spec/90 (R/D-реестр), tools/check_all.sh (8 групп), CI.
