# STATUS — Букифон

**Срез: 26.12.2026 · версия v0.62.0 · `main` = см. git log**

Короткий ответ: **программная и документальная часть готовы; проект остановлен на физике.**
v1.0-rc НЕ выпущен — нужны заказы стендов, печать корпуса и пересоздание репозитория.
Подробно: [docs/75](docs/75-release-readiness.md), [docs/90](docs/90-final-report.md),
задачи — [BACKLOG.md](BACKLOG.md).

## 1. Где мы сейчас

| Слой | Состояние | Доказательства |
|---|---|---|
| Философия/UX | 10 принципов, зеркальная карта ручка↔ячейка, метрики «идея→звук» | docs/68/69 |
| Корпуса | A 301 г, B 275.5, **B-light 228.9 г/11.0 ч**, C 313.2; B_mic/C_mic; PANEL-2 ∥ панели (0.00°, 12 мм); 11 задних вырезов; paperkit A3/4×A4 | mechanical/, docs/45 |
| Электроника | CORE-2 rev.3, PANEL-2 rev.3, PWR-2 rev.1 — PRE-FREEZE, ERC 0/0, 0/6w, 0/0 | hardware/ |
| PCB rev.1 | 4 каркаса KiCad, DRC 0/0, нетлист/футпринты; **328 упрощённых падов, GND не залиты — не для заказа** | hardware/*/rev1/, docs/82 |
| Прошивка | **413/413 тестов**, UI 7 вкладок RU/EN (кириллица), 12 треков, GEN, project v2, storage A/B, self-test 21, SDK v0.2 | firmware/ |
| P4 | IDF 5.5 сборка: **369 552 Б**, factory 1 МиБ (65 % free), partitions/NVS, bring-up app | firmware/idf_p4/ |
| Эффекты | ✅ **C++ v0.62.0:** `ReverbFx` (Freeverb), `CompressorFx` (stereo-linked), 4 глобальных параметра, цепь reverb→compressor, **`Engine::processExternal`**, 413/413 тестов; ✅ **демо v0.61.0:** реверб/компрессор/дилей/драйв + EXT FX; ⏳ UI-страница FX в прошивке и железный EXT FX — B-106; DSP-чип в rev.1 не добавляем (docs/96) | docs/96 §9–10, B-105/B-106 |
| Краудфандинг | ⏳ предзапуск: страница RU/EN, бюджет $6–8k, награды, площадки; платежи не принимаются; старт после EVT0; регистрация — владелец | docs/97, /crowdfunding/ |
| 3D-прототип | ✅ **/virtual/** (RU/EN): B-light + все платы + визуальная разводка, слои/ракурсы; трассы — концепт (docs/99, B-85/86) | docs/99, BACKLOG §1f |
| MIDI/шины | ⏳ бэклог B-93…B-104: MIDI-станция/контроллер, внешний секвенсор, выходная шина, аналоговые картриджи (rev.2/3), CV/GATE-хаб (docs/100) | docs/100 |
| Сайт | **https://bukifon.ru/** (HTTPS, канон; .com → 301), RU/EN **полный паритет**, цель сайта, «Как помочь», эффекты, краудфандинг; демо, «Скачать» | docs/88, 98 |
| Документация | 98+ документов, 800+ ссылок 0 битых, CI | docs/ |
| Проверки | check_all 8/8, security ✅, DRC 0/0, UX RU/EN PASS | tools/ |

## 2. Чего не хватает для v1.0-rc (P0)

1. **Заказы:** P1-стенд ~$442 + PWR-стенд ~$277 + LCD ~$73 + печать ~$42 ≈ **$800** ([docs/54](docs/54-shopping-list.md)).
2. **Печать** половинки B-light 228.9 г / 11.0 ч ([docs/35](docs/35-print-first.md)).
3. **Пересоздать репозиторий** ([docs/41](docs/41-repo-recreate.md)).
4. **UX blind-тест 5 людей** — можно запускать сейчас: https://bukifon.ru/demo/?test=1.
5. Далее: PWR 13/13 → P1 P4 vs H743 → MCU freeze → трассировка PCB → заказ → прототипы →
   bring-up → RC DoD → **v1.0.0-rc.1**.

## 2a. Внешнее ревью 26.12.2026 (ChatGPT)

Ревью: [docs/reviews/chatgpt-review-2026-12-26.md](docs/reviews/chatgpt-review-2026-12-26.md).
Главное:
- **85–90 % усилий — железо**; PWA/плагин/софтовые модули заморозить до прототипа (PWA — после UX-теста).
- **RC за 2–4 недели не обещать**: реалистичный горизонт — **8–16 недель** при доступных
  комплектующих и без respin; нормальный результат 90 дней — измеренный EVT0/EVT1.
- Порядок: B-15/B-16/B-17 (datasheet/RF/supply) → B-04 (печать **body_L**) → заказы B-01…B-03 →
  B-13 (5 blind UX) → B-06 → B-07 → B-08 + scope freeze → B-09 (15–30 дней) → EVT0/EVT1.
- **Цена:** EVT не продавать; пилот 10–20 — **$399–449**; серийный Base — цель **$349**;
  **$299** — только после cost-down; Full $399 пересчитать.
- Добавлены задачи **B-43…B-55** (scope freeze, независимое schematic review, footprint/stackup/SI-PI,
  EVT0/EVT1, pre-compliance, thermal, test fixture, calibration, landed COGS, спрос).
- B-05 (пересоздать репо) — блокер **публичного релиза**, не железа.

## 2c. Ревью 26.12.2026: эффекты, сайт, краудфандинг

Полный ответ: [docs/reviews/chatgpt-review-2026-12-26-effects-crowdfunding.md](docs/reviews/chatgpt-review-2026-12-26-effects-crowdfunding.md)
(341 строка). Главное:
- **Критический путь не изменился**: стенды → PWR/P1 → MCU freeze → PCB → EVT0. FX v1.1 и краудфандинг
  **не блокируют RC** и не должны стать вторым продуктовым потоком.
- **P4, вероятно, достаточен** для базовой FX-цепи на 48 кГц; **DSP-чип в rev.1 не добавляем**;
  сторонний benchmark — не доказательство для нашего проекта; B-60 (co-processor) — только после
  отрицательного B-56. Цепочка v1.1: EQ/comp/drive (2 слота) → chorus/flanger → delay → reverb (FDN) →
  limiter; 48 кГц, блок 64 сэмпла; latency ≤10 мс только после сквозного замера.
- **Краудфандинг — две разные кампании**: R&D/patron (сейчас; $6–8k — внутренний бюджет этапа, не
  product-кампания) и product preorder (после EVT1; цель = landed COGS + налоги + комиссии + гарантия
  + резерв). Физические награды до EVT1 не обещать. **«Регистрироваться на всех» не стоит**: waitlist →
  Planeta.ru feasibility → EVT → Crowd Supply; Kickstarter — не приоритет, Indiegogo — неподтверждён.
- **Сайт**: главный CTA — «Посмотреть демо», второй — «Выбрать задачу и помочь»; «краудфандинг» — не
  главный CTA до EVT0; нужна честная таблица «готово / симулируется / не проверено» и 5 стартовых задач.
- **Дефолты владельца**: $1 500 / 90 дней; 8 ч/неделю; цель v1 = измеренный EVT0 + честный RC scope.
- **Новые задачи**: B-73…B-84 (RFQ/MOQ, compliance, RMA, waitlist, onboarding, audio fixture, true
  bypass, честная таблица на сайте, видео, Planeta feasibility, цена после RFQ).

## 2b. Инфраструктура (26.12.2026) — сайт v0.62.0 на bukifon.ru

- **Финский VDS `179.253.70.107` (vm2273036) — основной**; старый `37.46.18.40` — только NAT-форвардер
  (это подтверждает и ЯДРО/`projects/infra.md`). `chown`, выполненный на старом VDS, к сайту отношения
  не имеет.
- Деплой **v0.62.0** на финский сделано по **root-SSH** (`VDS_HOST=root@179.253.70.107 bash tools/deploy_vds.sh`);
  бэкап прежнего сайта — `/root/backups/bukifon-pre-v062-2026-12-26.tgz`. `deploy_vds.sh` исправлен:
  добавлены `virtual/` и `crowdfunding/`, install работает под root (или sudo).
- Проверено: `bukifon.ru` `/`, `/en/`, `/demo/`, `/virtual/`, `/en/virtual/`, `/crowdfunding/`,
  `/en/crowdfunding/`, `assets/virtual/model.json` — **200**, статус **v0.62.0**; `bukifon.com` → 301.
- GitHub Pages-зеркало — v0.62.0. `букифон.рф` — парковка (без vhost/TLS), `martiyanov.com` — хаб.
- См. docs/103 §9 (App Store/iOS-переиспользование), docs/88.


