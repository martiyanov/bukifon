# Bukifon Mobile: приложение для телефона как «мозг» и пульт Букифона

Идея владельца (26.12.2026) · в бэклоге **B-114…B-122** · R-56…R-58, D-117…D-119. **Не в v1.0-rc**;
отдельное направление после/параллельно железу. UX-референс — [docs/68](68-interface-philosophy.md),
веб-демо `/demo/`, 3D-прототип `/virtual/`.

## 1. Суть

**Bukifon Mobile** — приложение для iPhone (затем iPad/Android), которое показывает **знакомый
интерфейс Букифона** и позволяет играть/сочинять, используя телефон как экран и вычислитель.
К телефону через USB-хаб/переходник подключаются:
- **MIDI-клавиатура** (USB-MIDI class-compliant или MIDI→USB адаптер) — играть как на Букифоне;
- **внешняя звуковая карта** (USB Audio Class) — вход/выход, линейный вход инструмента, наушники;
- **другие MIDI-устройства** (синты, контроллеры, секвенсоры), BLE-MIDI;
- при необходимости — **USB-хаб с питанием** (питание клавиатуры/карты/адаптеров).

То есть «основную программную часть» несёт телефон: синтез, 12 треков (4 внутр. + 8 EXT),
GEN, project v2, реверб/компрессор/дилей/драйв, EXT FX, SDK-модули (в пределах iOS-ограничений);
железный Букифон остаётся отдельным инструментом, а приложение — «Букифон в кармане» и пульт.

## 2. Что уже есть (можно переиспользовать)

- **C++17-движок** (`firmware/src`): 12 треков, GEN, project v2 `.bkfp`, storage A/B, эффекты
  (ReverbFx/CompressorFx/processExternal − v0.62.0), 413 host-тестов; его можно собрать под iOS
  (Xcode/CMake, ObjC++-мост) и вызывать из Swift.
- **UI-концепт** 800×480 и «зеркальная карта» ручка↔ячейка (docs/68/61) — переносится в адаптивный
  тач-интерфейс; **веб-демо** уже показывает панель/звук/UX-тест в браузере.
- **3D-прототип** (`/virtual/`) — визуальный референс; **пресеты/проекты/UX-тест**.
- **Аудио-граф и FX-логика** демо (WebAudio) — референс для iOS AVAudioEngine; C++ — для офлайн/DSP.

## 3. Целевая архитектура (MVP iPhone)

```
[USB MIDI-клавиатура/контроллер] ─┐
[MIDI→USB адаптер / BLE-MIDI] ────┼─ CoreMIDI ─► C++ engine (12 треков, GEN, FX) ─► AVAudioEngine ─►
[USB Audio Interface / наушники] ─┴─ CoreAudio ─► (вход: EXT FX; выход: LINE/наушники)          выход
                         UI: SwiftUI/UIKit + Canvas (знакомый Bukifon) ◄─ состояние движка
```

- **iOS:** Swift + ObjC++-обёртка над C++-ядром; `AVAudioSession` (playAndRecord, latency, background
  audio), `AVAudioEngine`/AudioUnit для потока; **CoreMIDI** для USB/BLE-MIDI; USB Audio — class-compliant
  (iPhone 15+/USB-C; Lightning — через Camera Adapter); **USB-хаб с внешним питанием** для нескольких
  устройств; **AUv3** — позже.
- **UI:** знакомый вид: панель/экран/ручки/клавиши; на телефоне — адаптивно: виртуальные клавиши/пэды,
  энкодеры жестами, вкладки MAIN/FM/ENV/FX/GEN/EXT/MIC, крупные элементы; **внешняя MIDI-клавиатура —
  основной ввод**, телефон — экран/мозг.
- **Файлы:** `.bkfp`/пресеты/сэмплы в Files/iCloud; обмен с железом (SD/USB), AirDrop, share-ссылки;
  запись/экспорт WAV/stems; project v2 совместим с железом.
- **EXT FX:** линейный вход звуковой карты → реверб/компрессор/дилей/драйв → выход (как в демо).
- **Позже:** AUv3-плагин, MIDI 2.0/MPE, Android, «телефон как голова» для headless-контроллера.

## 4. iPhone-ограничения и риски (честно)

- **USB-хост на iOS:** только class-compliant устройства (USB Audio Class, USB-MIDI) + Camera Adapter
  для Lightning; произвольные USB-устройства не поддерживаются; для нескольких устройств — **USB-хаб
  с питанием**; питание/зарядка одновременно — через хаб/PD.
- **Латентность:** зависит от аудиокарты/буфера (цель ≤10 мс analog-in→out; замерять на реальном
  комплекте); iPhone без внешней карты — только встроенный микрофон/выход.
- **GPL-3.0 vs App Store:** код Букифона — GPL-3.0-or-later; условия Apple несовместимы с GPL для
  App Store. Нужно решение: **двойное лицензирование/разрешение авторов**, отдельный движок под
  App Store или распространение вне App Store (TestFlight/AltStore/исходники). **Решить до разработки**
  (B-119).
- **Фон/энергия:** background audio, watchdog/OVR; батарея; тёплый корпус.
- **Фрагментация:** версии iOS, USB-C/Lightning, разные карты/адаптеры/хабы — матрица совместимости.
- **Не заменяет железо:** у телефона нет 16 энкодеров/42 клавиш/10 джеков; это другой форм-фактор и
  отдельный продукт/ветка, а не «замена» v1.0-rc.
- **Scope:** сначала iPhone MVP (1–2 месяца после старта), затем iPad/Android/AUv3.

## 5. Этапы

| Этап | Что | Ориентир |
|---|---|---|
| 0 | Исследование iOS/USB/CoreMIDI/аудиокарты; GPL/App Store; прототип «C++ engine + AVAudioEngine + CoreMIDI» | 1–2 нед. |
| 1 | MVP: экран Bukifon, 4+8 треков, GEN, FX, внешняя MIDI-клавиатура, USB-аудиокарта, project v2, запись | 4–8 нед. |
| 2 | EXT FX, сэмплы/файлы, пресеты, UX-тест на 5 людях, TestFlight | 2–4 нед. |
| 3 | iPad/Android, AUv3, облако/шаринг, каталог модулей | позже |

## 6. Задачи в бэклоге (B-114…B-122)

| ID | Задача |
|---|---|
| B-114 | iPhone-приложение: исследование/прототип (Swift + ObjC++ + AVAudioEngine + CoreMIDI; USB-C/Lightning, хаб) |
| B-115 | Общий C++-движок на iOS: сборка, обёртка, 12 треков/GEN/FX/project v2, 413 тестов/сборка |
| B-116 | UI «как Букифон» на телефоне: экран/ручки/клавиши/пэды, жесты, внешняя MIDI-клавиатура, portrait/landscape |
| B-117 | Внешние USB-устройства: CoreMIDI (USB/BLE), class-compliant USB-аудиокарты, MIDI→USB, хаб с питанием, hot-plug, матрица совместимости |
| B-118 | Файлы/проекты: `.bkfp`, пресеты, WAV/stems, Files/iCloud, обмен с железом, запись, AirDrop/share |
| B-119 | **Лицензии iOS/App Store**: GPL-3.0 vs Apple ToS — двойное лицензирование/исключение/отдельный движок; privacy/permissions; TestFlight |
| B-120 | Тесты: латентность, CPU/батарея, hot-plug, 5 UX-сессий, матрица карт/адаптеров/хабов, iPhone 15/16 + iPad |
| B-121 | «Телефон как голова»: голый контроллер/аудио-интерфейс без P4-части (исследование, позже) |
| B-122 | iPad/Android/AUv3-плагин — после iPhone MVP (по спросу) |

## 7. Почему это может быть ценно

- **Дешёвый вход:** у пользователя уже есть iPhone и, может быть, MIDI-клавиатура/карта — не нужно
  покупать/печатать железо, чтобы попробовать Букифон.
- **Та же идея и UX:** знакомый интерфейс, project v2, пресеты — переход между телефоном и железом.
- **Виральность/сообщество:** App Store/TestFlight, демо, UX-тест, аудитория шире, чем DIY-сборка.
- **Обратная связь для железа:** софт можно тестировать быстрее и дешевле, чем прототипы.

## 8. Что решить владельцу

1. **Цель:** отдельный продукт/ветка (Bukifon Mobile) или компаньон к железу? (рекомендация: отдельная
   ветка, общий движок/форматы).
2. **iPhone-first?** (да, как предложено) и нужен ли Android сразу (нет).
3. **GPL/App Store:** разрешить двойное лицензирование/исключение или делать отдельный движок;
   готовы ли к TestFlight/App Store (аккаунт разработчика $99/год, ревью, privacy).
4. **Какие внешние устройства есть у вас сейчас** (MIDI-клавиатура, аудиокарта, хаб, переходники) —
   для матрицы тестов; можно ли взять их для проверки.
5. **Приоритет:** после v1.0-rc или параллельно (не блокирует железо).

## См. также

**Buki Phone** — портативная консоль-синтезатор (handheld в духе Steam Deck, phone+грипп или отдельное устройство): [docs/104-buki-phone.md](104-buki-phone.md), BACKLOG B-123…B-130. Buki Phone и Bukifon Mobile — родственные ветки: общий движок/форматы, но разные форм-факторы.

## 9. Что уже есть у владельца (из ЯДРО / других проектов) — 26.12.2026

Проверено по «Главному контексту» (`~/Проекты/Главный контекст`), `~/Проекты/Инфраструктура`,
исходникам iOS-проектов и локальным сертификатам. **Новый Apple-аккаунт и $99/год не нужны.**

### 9.1 Apple / App Store

- **Apple Developer Program + App Store Connect уже есть**: команда **`6Y45Y9RF9M`**;
  сертификаты: `Apple Distribution: Stepan Martiyanov (6Y45Y9RF9M)`, `Apple Development: … (G3L35AQYB8)`;
  Xcode **27.3** установлен. Team используется в трёх живых проектах:
  - **LUMAFON** — `ru.martiyanov.kaleido`: iOS 1.0 (build 8), **внешняя бета TestFlight** (Beta App Review
    одобрен 12.12.2026, группа 100 тестировщиков), публичного релиза в App Store ещё нет; Swift + Metal.
  - **AgonArena** — `ru.agonarena.app`: iOS **TestFlight 1.1.3(10)**.
  - **lmon** — `com.martiyanov.lmon`: **Mac App Store ID 6851254412**, build 0.2.0(4) — `Waiting for Review`
    (отправлен 24.12.2026). Урок: Apple отклонил 0.1.0 за лишний `com.apple.security.network.server`;
    минимальные entitlements + Notes решают.
- **Что это даёт Bukifon Mobile:** тот же team/аккаунт; новый **bundle ID** (предложение:
  `ru.martiyanov.bukifon` или `ru.martiyanov.bukifon.mobile` — проверить свободен) и **app record** в
  App Store Connect (создаёт владелец; можно через ASC API-ключ, если владелец его выдаст);
  **TestFlight** — проверенный путь (внешняя бета 100 чел.); App Store — бесплатная публикация
  не требует Paid Applications Agreement; **платные/IAP** — нужны Paid Applications Agreement,
  банк/налоговая (см. `~/Проекты/lumafon/PAYMENTS_KYRGYZSTAN.md`; киргизский маршрут — вариант).
- **GPL-3.0 vs App Store остаётся!** Наличие аккаунта не отменяет конфликт GPL с условиями Apple.
  Т.к. владелец — правообладатель (плюс ИИ-агенты), вариант: **двойное лицензирование** или
  **App Store exception** для iOS-части/движка; при внешних контрибьюторах — CLA. Либо отдельный
  permissive-движок/код. Решить до первой публичной сборки (B-119).
- **Процесс сборки/загрузки** уже отработан в lmon: `xcodegen` → `xcodebuild archive` →
  `exportArchive` (`method=app-store-connect`, `teamID=6Y45Y9RF9M`) → upload; детали —
  `~/Проекты/lmon-mac/AppStore/README.md`. Для iOS — аналогично через Xcode Organizer/`-exportArchive`.
  Скриншоты/метаданные/App Privacy/Support URL — по образцу lmon (`Data Not Collected`, privacy URL).
- **Проверка имени** «Bukifon» в App Store Connect — сделать при создании app record (не проверял).

### 9.2 Переиспользуемый код/опыт

- **`Kaleido/SoundEngine.swift`** (LUMAFON): `AVAudioEngine` + `AVAudioSourceNode` + `AVAudioUnitReverb`,
  **preallocated audio state, no allocation/locking в render callback** — готовый референс real-time
  аудио на iOS (как раз то, что нужно для Bukifon Mobile / EXT FX).
- **AgonArena iOS**: `AVAudio`/микрофон, permissions, voice engine (`ServerVoiceEngine.swift`,
  `SpeechRecognitionService.swift`) — паттерны работы с микрофоном/разрешениями и серверным STT
  (для голосового ввода/сэмплинга; не для аудио-движка целиком).
- **Swift/Metal, Xcode-проекты, TestFlight/ASC-опыт** — LUMAFON, AgonArena, lmon.
- **`corne-midi`** (`~/Documents/deepseek-harness/default-workspace/corne-midi`): Corne v4 split с
  Vial+MIDI — слои 4 «пианино» (ноты от 48) и 5 «пэды»; **CoreMIDI видит «Corne v4», работает в Ableton**;
  реальная MIDI-клавиатура для теста Bukifon Mobile/Buki Phone (в NOTES: вторая половина ещё не прошита).
- **Инфраструктура:** финский VDS `179.253.70.107` (основной; root-доступ есть), старый `37.46.18.40`
  — только NAT-форвардер; домены `bukifon.ru/.com`, **`букифон.рф`** (парковка, без vhost/TLS — можно
  редирект/лендинг), `martiyanov.com` (хаб), `links.martiyanov.com`; nginx/TLS/Postfix/Docker/Node;
  бэкапы/restic; `pole` (RTX 3060, Windows VMs), Tailscale; локальная LLM `qwen3-30b` на `pole`.
- **Контент/запуск:** `~/Проекты/lumafon/LUMAFON_LAUNCH_PLAN.md` (App Store-запуск, пресса, Apple
  featuring, Reddit, скриншоты), `music-rubato` (аудитория), `art-katoptrica` (визуал), `content-factory`
  (идея), `martiyanov.com`/`links` (кросс-ссылки в подвалах — стандарт S-10).
- **Деньги:** `PAYMENTS_KYRGYZSTAN.md` — киргизский маршрут для Apple-выплат; бесплатное приложение
  не требует Paid Applications Agreement; платное/IAP — требует.
- **VDS-факт:** `chown` был выполнен на старом (NAT) VDS; на финском `/var/www/bukifon` был root —
  **деплой v0.62.0 сделан по root-SSH** (`VDS_HOST=root@179.253.70.107 bash tools/deploy_vds.sh`),
  скрипт исправлен: в деплой добавлены `virtual/` и `crowdfunding/`. `bukifon.ru` теперь **v0.62.0**.

## 10. Что из этого следует для плана

- B-119: **не «нужен аккаунт», а «аккаунт есть»**; остаётся GPL/App Store-лицензия, app record/bundle,
  App Privacy/Support URL, TestFlight-сборка. $99/год не нужен.
- B-114/B-115: стартовать не с нуля: Xcode-проект/подпись/team `6Y45Y9RF9M`, Swift-аудио-референс
  из LUMAFON, TestFlight-процесс; **первый шаг — proof-of-concept `AVAudioEngine + AVAudioSourceNode`
  с C++-ядром** на реальном iPhone (у владельца есть iPhone; Tailscale `iphone181`).
- B-117: тестовая MIDI-клавиатура уже есть — **Corne v4 MIDI**; нужен USB-C/Lightning переходник
  и, вероятно, USB-хаб с питанием; аудиокарта — уточнить, есть ли.
- B-138: privacy/support страницы Bukifon уже есть (docs/78, docs/76); сделать Privacy Policy URL
  и Support URL на bukifon.ru; App Privacy — «Data Not Collected» (если без аналитики).
- B-139: бесплатная публикация → потом решить платную модель (IAP/Paid Agreement, Киргизия/банк).
- B-140: поддомен `app.bukifon.ru` или `m.bukifon.ru` + TLS/certbot/деплой на финском VDS;
  `букифон.рф` — редирект на bukifon.ru (нужен vhost/TLS — сейчас парковка).
- B-141: запуск — переиспользовать LUMAFON launch playbook; Apple featuring; музыкальная аудитория;
  кросс-ссылки с martiyanov.com (стандарт S-10), не смешивая lmon (D-05).
