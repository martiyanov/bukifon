# Типичная структура проекта и процессы

Как устроен репозиторий «Букифона» и какие документы/процессы должны быть у зрелого
open-source hardware-проекта. Срез 26.12.2026.

## 1. Дерево

```
bukifon/
├─ README.md            витрина: что это, статус, ссылки, быстрый старт
├─ STATUS.md            срез «где мы сейчас» + следующие шаги (обновлять каждый релиз)
├─ BACKLOG.md           единый список задач B-01… (P0/P1/P2), зависимости, владельцы
├─ ARCHITECTURE.md      краткая карта системы → docs/93
├─ STRUCTURE.md         что где лежит + правила архива/медиа
├─ CHANGELOG.md         история по SemVer; VERSION — текущая версия
├─ CONTRIBUTING.md      как помочь: окружение, правила, релиз
├─ LICENSE* / NOTICE    CERN-OHL-S-2.0 / GPL-3.0-or-later / CC-BY-SA-4.0
├─ CITATION.cff SECURITY.md PULL_REQUEST.md RELEASE_BUNDLE.md
├─ AGENTS.md            правила для ИИ-агентов (версии, проверки, медиа)
├─ spec/                машинные контракты: panel-spec-v0.4.json, 90-requirements-registry.md
├─ hardware/            core2/, panel2/, power2/, cores3/ (KiCad, BOM, pinmap, ERC, rev1/)
├─ mechanical/          generator/, stl_v05_*/ (A/B/B-light/C + mic), board-fit/, preview, fit_check
├─ firmware/            src/, tests/, bench/, modules/, idf_p4/, artifacts/, README
├─ modules/             SDK/примеры (продублировано в firmware/modules/examples)
├─ renders/templates/   paperkit 1:1 (панель A3/4×A4), сборочная карта
├─ docs/                93-architecture, 94?, 95-structure, 75-gates, 80-day1, 82/83 (PCB/fab),
│                       84/85 (cost/supply), 86/91 (web/plugin/software modules), 88 (VDS),
│                       90 (итоговый отчёт), 92 (бриф для ChatGPT), reviews/
├─ tools/               check_all, security_scan, make_rc_bundle, ci_p4_remote, verify bundle,
│                       panel_from_json, check_docs_links, check_bom_netlist, check_fab_package,
│                       deploy_vds, export_fab_dryrun,…
├─ deploy/              nginx/bukifon.conf, vds/* (auto-TLS, backup)
├─ refs/                референсы (концепт, аналоги)
├─ .github/workflows/   ci.yml (host/links/BOM/security), pages.yml
└─ dist/                локальные бандлы (ignored; release/fresh)
```

## 2. Обязательный набор документов (и где он у нас)

| Документ | Назначение | У нас |
|---|---|---|
| README | вход, статус, ссылки | ✅ |
| STATUS | срез «сейчас» + next steps | ✅ `STATUS.md` |
| BACKLOG | задачи, приоритеты, зависимости | ✅ `BACKLOG.md` |
| ARCHITECTURE | из чего состоит и как связано | ✅ `docs/93`, `ARCHITECTURE.md` |
| ROADMAP | этапы на месяцы (P0–P9) | ✅ `docs/12` (+ BACKLOG) |
| CHANGELOG + VERSION | SemVer-история | ✅ |
| CONTRIBUTING | как помочь | ✅ |
| LICENSE + NOTICE | лицензии и атрибуция | ✅ |
| SECURITY | как сообщить об уязвимости | ✅ |
| RELEASE_BUNDLE / release notes | что в релизе и как проверить | ✅ `RELEASE_BUNDLE.md`, docs/87 |
| REQUIREMENTS/decisions | R-xx, D-xx | ✅ `spec/90` |
| PROCESS/DFM | проверки, производство | ✅ docs/38/42/75/82/83 |
| USER docs | быстрый старт, FAQ, ограничения | ✅ docs/77/81/76, docs/en |

## 3. Процессы

**Планирование.** BACKLOG (B-NN) → приоритет P0/P1/P2 → зависимость → владелец → оценка.
Ворота v1.0-rc — docs/75 (G1–G12). Решения, меняющие объём/цену/архитектуру — D-xx в spec/90.

**Разработка.** Ветка `feature/panel-v04-canonical` → изменения → `check_all` + `security_scan`
(+ тесты для прошивки) → коммит `release: vX.Y.Z — ...` → аннотированный тег → merge в `main`
(ff) → push → `publish_site.sh`/`deploy_vds.sh`.

**Ревью.** Внутреннее — tests/check_all/DRC; внешнее — ChatGPT (`tools/chatgpt_review.sh codex`)
и/или человек; UX — blind-тест 5 людей (`?test=1`).

**Релиз (SemVer).** MAJOR — несовместимая смена архитектуры/габарита/интерфейсов; MINOR — новые
возможности/ревизии; PATCH — исправления. `tools/make_rc_bundle.sh` собирает release + fresh bundle
и печатает чек-лист; `verify_release_bundle.sh` проверяет SHA256/файлы/PII.

**Концепт-страж.** Перед задачей/UI — сверить с [CONCEPT.md](../CONCEPT.md) и docs/68/69; при конфликте — возражение и вопрос владельцу «точно ли хотим нарушить концепцию?», только потом D-xx-исключение (AGENTS §9).

**Definition of Done.** Задача закрыта, если: (1) артефакт в репо/на сайте; (2) тест/проверка
зелёная; (3) документ/ссылка обновлены; (4) отмечено в BACKLOG (✅) и CHANGELOG; (5) для железа —
измерено на прототипе, иначе статус «сделано в модели/TODO(hw)».

## 4. Роли

- **Владелец** — оплата заказов, печать, GitHub-репозиторий, доступы VDS/домены, финальные решения
  (цена, MCU, запуск), UX-тест с людьми.
- **Lead/агент** — код, схемы/каркасы, документация, проверки, сайт, ревью, релизы.
- **Внешние** — консультант (ChatGPT), мастерские (docs/72), тестировщики.

## 5. Чек-лист нового участника

1. Прочитать README → STATUS → BACKLOG → docs/93.
2. Поднять окружение (`tools/check_all.sh`, `make -C firmware/host test`).
3. Взять P1-задачу из BACKLOG, написать issue/PR, пройти Definition of Done выше.

## Работа блоками (правило владельца, 26.12.2026)

- 1 блок = 1 цель; внутри — правки/проверки; **релиз (версия/тег/CHANGELOG/сайт/бандлы) — один раз
  в конце блока**, не после каждого шага. Мелкие правки — обычный коммит.
- Без длинных циклов: таймбокс на подзадачу, короткий статус владельцу, если работа затянулась.
- Быстрый путь: существующие ассеты/скрипты/домашний ПК; полный `check_all` — на закрытии блока.
- ChatGPT — периодически (старт/развилка/конец блока), в едином диалоге; итог — в docs/reviews.
