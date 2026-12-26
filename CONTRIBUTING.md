# Как участвовать в «Букифоне»

Спасибо за интерес. Проект открытый: железо — CERN-OHL-S-2.0, прошивка — GPL-3.0-or-later,
документация — CC-BY-SA-4.0 (см. `LICENSE*`, `NOTICE`).

## Быстрый старт для разработчика

```bash
git clone https://github.com/martiyanov/bukifon.git && cd bukifon
bash tools/check_all.sh            # 8 групп проверок (панель, корпуса, тесты, сайт, версии, реестр, BOM, ссылки)
make -C firmware/host test         # 407 host-тестов
node tools/test_demo_ux.js both    # UX-тест RU/EN (нужен Playwright/Chrome)
bash tools/ci_p4_remote.sh         # P4-сборка на домашнем ПК (опционально)
```

Требования: Python 3.11+ (`pillow`, `matplotlib`, `numpy`, `trimesh`), g++, Node+Playwright для
демо-тестов, KiCad 10 — для плат, ESP-IDF 5.5 — для P4.

## Что где лежит

- `spec/panel-spec-v0.4.json` — **единственный** источник геометрии панели;
- `spec/90-requirements-registry.md` — требования R-xx и решения D-xx;
- `hardware/` — KiCad-схемы, BOM, pinmap, ERC; `hardware/*/rev1/` — каркасы PCB;
- `firmware/` — C++17, тесты в `firmware/tests/`, P4-проект в `firmware/idf_p4/`;
- `mechanical/` — генератор корпусов, STL/3MF/STEP, board-fit, превью;
- `docs/` — 95+ документов; начните с [docs/93](docs/93-architecture.md), [STATUS.md](STATUS.md),
  [BACKLOG.md](BACKLOG.md);
- `tools/` — скрипты проверок/деплоя/сборки; `deploy/` — nginx/VDS.

## Правила изменений

1. **Сначала задача** в [BACKLOG.md](BACKLOG.md) (ID `B-NN`) или решение `D-xx` в `spec/90`.
2. **Геометрия** меняется только через `spec/panel-spec-v0.4.json` + `tools/panel_from_json.py`
   (проверка пересечений и «вне панели»).
3. **Прошивка:** новая логика — с host-тестом; `make -C firmware/host test` должен быть зелёным.
4. **Документы:** ссылки относительные; `python3 tools/check_docs_links.py` → 0 битых.
5. **Релиз:** VERSION + CHANGELOG + README + сайт; `tools/make_rc_bundle.sh`, аннотированный тег,
   push; `tools/verify_release_bundle.sh`.
6. **Секьюрность:** никаких секретов/абсолютных домашних путей; `bash tools/security_scan.sh` → ok.
7. **Общение:** issue/PR с описанием «что/зачем/как проверить»; для больших изменений — сначала
   обсуждение (decision D-xx).

## Стиль

- русский — язык документации и UI по умолчанию, EN — для сайта/международных читателей;
- короткие имена, честные ограничения, ссылки на доказательства (тесты, замеры, скриншоты);
- не обещать того, что не проверено на железе (статус PRE-FREEZE / TODO(hw) явно).

## Куда смотреть в первую очередь

- [BACKLOG.md](BACKLOG.md) — что делать (P0/P1/P2);
- [docs/75](docs/75-release-readiness.md) — ворота v1.0-rc;
- [docs/80](docs/80-day1-bringup.md) — день 1 с железом;
- [docs/72](docs/72-assembly-workshops.md) — где собрать в РФ;
- [docs/86](docs/86-backlog-webapp-plugin.md), [docs/91](docs/91-software-modules.md) — софт-экосистема.

## Работа блоками (правило владельца, 26.12.2026)

- 1 блок = 1 цель; внутри — правки/проверки; **релиз (версия/тег/CHANGELOG/сайт/бандлы) — один раз
  в конце блока**, не после каждого шага. Мелкие правки — обычный коммит.
- Без длинных циклов: таймбокс на подзадачу, короткий статус владельцу, если работа затянулась.
- Быстрый путь: существующие ассеты/скрипты/домашний ПК; полный `check_all` — на закрытии блока.
- ChatGPT — периодически (старт/развилка/конец блока), в едином диалоге; итог — в docs/reviews.
