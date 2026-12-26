# Эффекты и режим внешнего эффектора (исследование + план)

Срез 26.12.2026 · v0.59.0 · задача-владелец **B-56**, решение **D-109**, требования **R-47**.
Короткий ответ: **на текущем железе (ESP32-P4) минимальный FX-набор сделать можно; отдельный DSP-чип
в rev.1 не добавляем.** Сначала замер, потом решение о co-processor для следующией ревизии.

## 1. Что просили

- Букифон должен работать **не только как источник звука, но и как эффектор**: обрабатывать звук
  внутренних синтов, а также внешние инструменты (гитара/синт/микрофон).
- Если базовых эффектов нет — добавить минимальный набор; если для этого нужна ещё одна микросхема —
  рассмотреть; но если текущее железо справляется — **остаться на нём**.
- Смотреть, на чём сделаны аналоги: педали **Zoom** (MultiStomp/MS-70CDR) и **Hologram Microcosm**.

## 2. Что уже есть в прошивке (не с нуля)

| Юнит | Файл | Статус |
|---|---|---|
| **DriveFx** (overdrive) | `firmware/src/dsp/effects.*` | ✅ в глобальной цепи |
| **Ensemble chorus** | `firmware/src/dsp/ensemble.hpp` | ✅ глобальная и per-part |
| **StereoDelay** (до 1 с, feedback, damping) | `firmware/src/dsp/effects.*` | ✅ |
| **BitcrushFx** | `firmware/src/dsp/effects.*` | ✅ |
| **Limiter**, Dither | `firmware/src/dsp/effects.*` | ✅ |
| Reverb / Compressor / EQ / Flanger / Phaser | — | ❌ нет |
| Сквозной FX для внешнего входа | — | ❌ нет: AUDIO IN разведён, но не обрабатывается как live-эффект |

Глобальная цепь уже встроена в `engine.cpp` (post-mix: drive → chorus → delay → limiter), параметры
доступны со страницы **FX** и модулируются. Это хорошая база: новые юниты встраиваются в тот же блок.

## 3. Железо: что позволяет CORE-2 rev.3

- **ESP32-P4**: 2× RISC-V HP ядра до 400 МГц (FPU), 32 МБ PSRAM, 16 МБ flash; отдельного DSP-ядра нет.
- **Аудиотракт**: PCM1808 (ADC, LINE/MIC mux TS5A23157, 24 бит/48 кГц) → P4 (I2S0) → PCM5102A (DAC) →
  LINE/PHONES. Аппаратно **внешний вход и выход уже есть** — не хватает только прошивки.
- **USB HS**: UAC2 8×8, MIDI; **microSD**; **CV/GATE** (MCP4728/MCP3208), GATE_IN на PANEL-2.
- Память для линий задержки/реверба: 1 с стерео float @48 кГц ≈ 384 КБ; Freeverb — сотни КБ;
  PSRAM хватает, но горячие буферы лучше держать в internal SRAM (кэш/латентность).
- **Ограничение:** P4 уже несёт синтез (4 внутр. партии, 8 голосов, FM/wavetable), UI 800×480,
  USB, секвенсор. Бюджет реального времени надо измерить: цель P1 — max block ≤ 650 мкс при
  block = 48 кГц/128 = 2.67 мс (см. docs/56).

## 4. На чём сделаны аналоги (исследование)

| Продукт | DSP / железо | Что важно для нас | Источник |
|---|---|---|---|
| **Zoom MultiStomp MS-70CDR / MS-50G** | собственный **ZFX-IV** DSP: 32-бит float + 32-бит fixed; 86 эффектов; при нехватке — сообщение **«DSP Full!»** и эффект обходится | мульти-FX в одном недорогом DSP — это **фиксированный бюджет**: цепочка ограничена, качество/количество эффектов выбирается под нагрузку. Наш аналог — бюджет P4 + лимит цепочки/качество | [Zoom MS-70CDR manual](https://zoomcorp.com/media/documents/F_MS-70CDR.pdf), [ZFX-IV описание](https://www.bhphotovideo.com/c/product/944875-REG/zoom_ms_100bt_multistomp_guitar_pedal.html) |
| **Hologram Microcosm** | по данным разборов/обсуждений — **ADSP-BF707 Blackfin** (400 МГц, 1 МБ L2); официально чип не заявлен | отдельный DSP даёт детерминированный звук и много памяти под granular/loop-эффекты, но это + чип, питание, разводка, инструменты, цена | [DIYstompboxes: разбор](https://www.diystompboxes.com/smfforum/index.php?action=printpage;topic=127153.0), [ADSP-BF707](https://www.analog.com/en/products/adsp-bf707.html) |
| Strymon / большие педали | SHARC (ADSP-21xx/SC58x) — отраслевой стандарт | доказательство, что отдельный DSP — путь для «много реверба/шихера»; цена/сложность выше | общее знание, не проверялось в этом ревью |
| **Daisy Seed** (STM32H750, 480 МГц, 64 МБ SDRAM, аудио-кодек) | opensource-платформа DIY-эффектов | готовый **co-processor** вариант: I2S/UART к P4; ~$25–30; много примеров; но +плата, +питание, +прошивка | [electro-smith Daisy](https://electro-smith.com/) |
| Spin FV-1 | фиксированные алгоритмы (reverb/delay) | дёшево, но нет гибкости/мульти-FX; не наш путь | — |
| ESP32-P4 (референс) | открытый `esp-idf-audio-fx` (PolyForm NC — код не копировать, только ориентир) | бенчмарк 48 кГц stereo, 1 ядро @360 МГц: reverb 17.25 %, chorus 9.49 %, EQ 10.42 %, delay 4.11 %, flanger 9.66 %, bitcrusher 2.52 %, compressor 6.75 %, limiter 4.50 % | [README бенчмарка](https://github.com/Strg-Alt-Entf-0x00/esp-idf-audio-fx) |
| Espressif `esp_audio_effects` | официальный компонент; reverb/delay/ALC и ассемблерные оптимизации для P4 ≥ rev3.0 | стоит проверить лицензию/API; альтернатива своим реализациям | [ESP Component Registry](https://components.espressif.com/components/espressif/esp_audio_effects/versions/1.4.0/changelog) |

**Вывод по аналогам:** Zoom делает мульти-FX на одном недорогом DSP и сознательно ограничивает
цепочку; Microcosm выносит звук на отдельный Blackfin ради тяжёлых granular-алгоритмов. Наш случай —
ближе к Zoom: набор из 6–9 базовых эффектов + лимит цепочки. P4 по открытым замерам даёт запас
(даже цепочка delay+chorus+reverb+compressor ≈ 37–40 % одного ядра без оптимизаций), но это **не
наш замер** — нужен B-56 на реальном проекте.

## 5. Рекомендация

1. **rev.1 — без нового DSP-чипа.** CORE-2/PANEL-2/PWR-2 остаются PRE-FREEZE; меняется только
   прошивка. Это сохраняет график и не добавляет риск разводки.
2. **Минимальный FX-набор v1.1** (в порядке приоритета):
   - уже есть: drive, chorus, stereo delay, bitcrush, limiter;
   - добавить: **reverb** (Freeverb/plate/FDN — выбрать по звуку и памяти), **compressor** (stereo-linked),
     **5-band EQ**, **flanger** (опционально phaser);
   - мастер-цепочка: bypass, dry/wet, лимит длины цепочки (аналог «DSP Full!»), 4–6 FX-пресетов
     на проект, сохранение в project v2.
3. **Режим внешнего эффектора**: `AUDIO IN → PCM1808 → P4 (I2S RX) → FX-цепь → I2S TX → PCM5102A →
   LINE/PHONES`; bypass, dry/wet, уровень; латентность целиться ≤10 мс (блок 32–64 сэмпла);
   управление — энкодеры/MIDI CC; footswitch — через GATE_IN или MIDI CC (отдельный джек — rev.2).
   Внешний вход уже разведён (LINE/MIC mux), так что это **программная** задача.
4. **Co-processor — только если B-56 покажет нехватку:** варианты по возрастанию сложности:
   Daisy Seed (STM32H750) / SHARC / ADSP-BF707; добавить в **rev.2** (CORE-3?), не в rev.1.
   Триггеры: max block >650 мкс, xrun, reverb не влезает, нужен granular/looper высокого качества.
5. **Замеры — до обещаний**: host-бенчмарк цепочки (сейчас) → P4 EV (после B-01) → отчёт с max/p99
   block, задержкой, памятью, количеством голосов+FX; решение D-109 фиксируем в spec/90.

## 6. Задачи в бэклоге

| ID | Задача | Зависит | Оценка |
|---|---|---|---|
| **B-56** | FX-бюджет: бенчмарк текущей цепи + reverb/compressor/EQ на host; затем на P4 EV; max/p99 block, xrun, память, латентность | B-01 (P4 EV) | 2–3 д |
| **B-57** | Минимальный FX-пак: reverb, compressor, 5-band EQ, flanger; тесты, `FX`-страница, пресеты | B-56 | 4–7 д |
| **B-58** | Внешний FX-режим (AUDIO IN → FX → DAC): bypass, dry/wet, латентность ≤10 мс, MIDI CC/footswitch | B-56 | 3–5 д |
| **B-59** | FX-пресеты и мастер-цепочка: bypass, лимит длины, сохранение в project v2, UI | B-57 | 2–3 д |
| **B-60** | Co-processor: исследование Daisy/SHARC/BF707 (цена, I2S, питание, rev.2); решение D-109 | B-56 | 1–2 д |
| **B-61** | CPU-guard/quality tiers («DSP Full!»-аналог), 48/96 кГц, выбор блока | B-56 | 1–2 д |
| **B-62** | Аудио-тесты: null-тест bypass, клик-фри переключение, алиасинг, переполнение, латентность | B-57/B-58 | 1–2 д |
| **B-63** | Реверб-алгоритм и память: Freeverb vs FDN/plate, сравнение на слух и по CPU | B-56 | 1–2 д |

## 7. Источники

- Zoom MS-70CDR manual (PDF): https://zoomcorp.com/media/documents/F_MS-70CDR.pdf
- Zoom ZFX-IV / MS-100BT: https://www.bhphotovideo.com/c/product/944875-REG/zoom_ms_100bt_multistomp_guitar_pedal.html
- Hologram Microcosm teardown thread: https://www.diystompboxes.com/smfforum/index.php?action=printpage;topic=127153.0
- ADSP-BF707: https://www.analog.com/en/products/adsp-bf707.html
- ESP-IDF audio FX (benchmark): https://github.com/Strg-Alt-Entf-0x00/esp-idf-audio-fx
- esp_audio_effects (P4): https://components.espressif.com/components/espressif/esp_audio_effects/versions/1.4.0/changelog
- Daisy: https://electro-smith.com/

> Внешние данные — ориентиры на 26.12.2026; перед реализацией перепроверить лицензии (esp-idf-audio-fx —
> PolyForm Noncommercial, код не копировать; esp_audio_effects — проверить лицензию) и даташиты.

## 8. Ревью ChatGPT 26.12.2026: уточнения (принято)

Полный ответ: [docs/reviews/chatgpt-review-2026-12-26-effects-crowdfunding.md](reviews/chatgpt-review-2026-12-26-effects-crowdfunding.md).
Ключевые поправки к плану:

- **Чип в rev.1 не добавлять** — подтверждено. P4 «вероятно достаточен», но сторонний benchmark не
  доказывает наш случай (другой код/частота/память, нет UI+USB+синтеза одновременно).
  **B-60 (co-processor) отложить** до отрицательного результата B-56.
- **Цепочка v1.1 (гибкая, не жёсткая):** `input trim/DC-block → HPF → [EQ/comp → drive/bitcrush —
  два переставляемых pre-FX слота] → [chorus ИЛИ flanger] → delay → reverb → limiter (всегда последний)`.
  Параллельные send для delay/reverb предпочтительнее последовательного накопления wet; bypass —
  click-free ramp 5–20 мс; dry-path без лишней обработки; максимум один тяжёлый reverb.
- **Параметры:** 48 кГц, 24-бит I/O, float32 внутри; 96 кГц не делать до профилирования; блок начать
  с **64 сэмплов = 1.33 мс** (проверить 32/64/128); latency ≤10 мс analog-in→analog-out, желательно
  ≤6 мс — **обещать только после замера осциллографом/loopback**, не из размера блока.
- **Бюджет CPU:** p99 ≤50–60 % длительности блока, worst-case ≤75 %, **0 xrun за 24 часа**; память:
  delay 1 с stereo float ≈384 КБ; reverb — бюджет ≤1 МБ внешней памяти + горячие состояния в SRAM;
  перегрузка → CPU guard (запрет комбинации/понижение quality), а не случайные xrun.
- **Reverb:** FDN (8 линий) — предпочтительный кандидат; Freeverb — дешёвый baseline для теста
  бюджета; plate — второй кандидат; convolution — отложить. B-63 сравнивает три реализации по
  CPU max/p99, памяти, impulse response, decay, модам и слепому прослушиванию 3–5 людей.
- **B-56 обязательно измерить:** профили idle / max synth / UI / USB UAC 8×8 / SD R/W / всё вместе;
  mean/p95/p99/max блока за 30 мин и 24 ч; xrun/underrun/overrun, I2S-пропуски, watchdog, stack
  high-water; internal SRAM/PSRAM/flash; analog-in→analog-out latency; THD+N/SNR/шум/headroom/DC/
  crosstalk; click-free bypass/preset/parameter smoothing; worst-case reverb tail + delay feedback +
  максимальная полифония; 32/64/128 и ≥2 quality tier; release-сборка с реальными оптимизациями.
- **Триггеры co-processor:** P4 не держит worst-case без xrun; p99 стабильно >60–70 % блока;
  приходится резать полифонию/USB; нужны granular/convolution/несколько тяжёлых reverb; проблема
  подтверждена профилем. Если понадобится rev.2 — сначала **Daisy/STM32H7-модуль**, не «голый SHARC/BF707».
- **Открытый вопрос:** нужен ли **аппаратный true/analog bypass** (firmware bypass не спасает при
  зависании/потере питания) — задача B-80; для настольного эффектора это может быть важно.
- **Приоритет:** FX v1.1 **не блокирует v1.0-rc**; на этой неделе — только host-часть B-56, не полный пакет.

## 9. Веб-демо v0.61.0: ревер, компрессор, внешний вход через FX — реализовано

Блок «софт-демо» закрыт в веб-демо (`docs/demo/`); C++ host/прошивка — следующий блок (B-105/B-106).

**Что работает (проверено `node tools/test_demo_fx.js` → PASS):**
- **FX-страница (8 энкодеров):** МИКС дилея · ОС · ВРЕМЯ · ДРАЙВ · **РЕВЕРБ** · **РАЗМЕР РЕВ.** ·
  **ПОРОГ КОМП.** · **РАТИО КОМП.** — значения меняются на экране, `fmtParam` показывает %, мс, дБ, :1.
- **Граф:** `master → drive → {dry; delay→fb→mix; reverb→wet} → compressor → destination/analyser`.
  Драйв — WaveShaper (tanh, 2x oversample); ревер — ConvolverNode с синтезированным impulse
  (0.6–4.0 с, decay зависит от размера); компрессор — DynamicsCompressor (threshold −60…0 дБ,
  ratio 1…20, knee 6, attack 4 мс, release 180 мс); дилей 20…1000 мс, feedback 0…0.92.
- **EXT FX:** кнопка **«ВНЕШ. FX»** — `getUserMedia` (микрофон/линейный вход) → micGain → master →
  drive → delay/reverb → compressor → выход. По умолчанию выключено; при выключенном микрофоне
  сначала включает его. **Использовать наушники** (риск акустической обратной связи).
  Тест с fake-микрофоном: `extFx=true, micOn=true, extConnected=true`; выключение разрывает связь.
- Сохранение `extFx`/параметров — в localStorage; i18n RU/EN (новые ключи), a11y-кнопки сохранены.

**Не сделано в этом блоке (честно):** C++ `ReverbFx`/`CompressorFx` в `firmware/src/dsp`, `processExternal`
в движке, UI-страница FX в прошивке, аппаратный live-FX (B-58) — это B-105/B-106 (следующий блок).
Демо-реверб — Convolver (не FDN), компрессор — встроенный WebAudio; для железа будут свои алгоритмы
по B-56/B-63. Скриншот FX-страницы: `docs/assets/ui-fx.jpg`.

**Ревью демо-FX (ChatGPT, 26.12.2026) и исправления v0.61.0:** [docs/reviews/chatgpt-review-2026-12-26-demo-fx.md](reviews/chatgpt-review-2026-12-26-demo-fx.md).
Применено: **P0** — на EXT FX вход −9 дБ (`micGain×0.35`), предупреждение «наушники», финальный компрессор;
**P1** — `micStop` выключает EXT FX; `toggleExtFx` сохраняет состояние и не восстанавливает EXT FX после
перезагрузки; `applyFx()` вызывается из `paintKnobs()` (MIDI/undo/пресеты/смена партии); **P2** —
debounce 120 мс при смене размера реверба; макрос `CRSH` заменён на `REV` (реверб-микс).
Не сделано (P2): доказательство прохождения сигнала через `OfflineAudioContext` (сейчас тест проверяет
граф/состояние); crossfade старого/нового IR; C++ — B-105.

## 10. C++ host: ReverbFx, CompressorFx, `processExternal` (v0.62.0)

**Сделано (B-105, host-тесты):**
- `ReverbFx` (`firmware/src/dsp/effects.*`): Freeverb-стиль — 8 combs + 4 allpass на канал (разные
  длины L/R), параметры mix (0…1), size (0…1 → feedback 0.70…0.98), damping (0…1); `mix=0` —
  **bit-exact pass-through**; буферы ~164 КБ. FDN/plate — позже (B-63), как и обещано в ревью.
- `CompressorFx`: stereo-linked peak-детектор, общий gain для L/R; threshold −60…0 дБ, ratio 1…20,
  attack 10 мс, release 120 мс, makeup 0 дБ; при threshold=0 дБ и сигнале ниже 0 дБ — прозрачен
  (тест). `gainReductionDb()` — телеметрия.
- **Новые глобальные параметры:** `FxReverbMix` (0…1, default 0), `FxReverbSize` (0…1, 0.5),
  `FxCompThr` (−60…0 дБ, default **0** — прозрачно), `FxCompRatio` (1…20, 4). Defaults выбраны так,
  чтобы старые проекты/тесты звучали как раньше.
- **Цепь:** `drive → chorus → delay → reverb → compressor → master → limiter` (лимитер — последний).
- **`Engine::processExternal(inL, inR, outL, outR, n)`** — live FX для AUDIO IN: вход → та же цепь →
  выход; синтез/секвенсор не рендерятся; параметры берутся из `globalBase_`; без аллокаций, n ≤ kBlockSize.
- **Тесты:** `firmware/tests/test_fx_ext.cpp` — 6 тестов: dry-bypass реверба, хвост+стерео, компрессор
  (одинаковый gain L/R, −15.4 дБ на 0.8 при −20 дБ/8:1), прозрачность при 0 дБ, external bypass
  (лимитер даёт ~5 % soft-knee), external chain + хвост после тишины. **413/413 host PASS.**

**Что осталось (B-106, следующий блок):** UI-страница FX в прошивке (8 параметров: mix/fb/time/drive/
reverb/revSize/compThr/compRatio — как в демо), маппинг на `Fx*` параметры, EXT FX режим на железе
(PCM1808→P4→DAC, bypass), замер CPU/латентности на P4 (B-56), FDN (B-63), co-processor — только при
нехватке (B-60). Демо: реверб = Convolver; C++ = Freeverb-стиль (разные алгоритмы — честно).

**P4-сборка (ci_p4_remote, 26.12.2026):** host GCC **413/413 PASS**, `bukifon_p4.bin` **0x5a390 (369 552 Б)**,
factory 0x100000 (65 % free) — размер не изменился; 0 warnings. UI-маппинг FX и железный EXT FX — B-106.

## 11. FX-страница по концепции (демо v0.63.0) — прототип для утверждения

По концепции владельца (26.12.2026): **цвет → форма → объём → цифры**; цифры вторичны. На странице
**FX** веб-демо сделан отдельный визуальный экран (вместо сетки крупных чисел):

- **4 блока-формы** (цвет = смысл):
  - **РЕВЕРБ** — концентрические «пространство»-дуги: размер = size, яркость/толщина = mix;
  - **ДИЛЕЙ** — эхо-полосы: шаг = time, число повторов = feedback, яркость = mix;
  - **ДРАЙВ** — форма волны (tanh-искажение): форма меняется от drive;
  - **КОМПРЕССОР** — «сжатие»: входная полоса → сжатая выходная (порог/ратио).
- **8 энкодеров А–З** — дуги-кольца с буквами и короткими подписями (зеркальная карта);
  **8 макросов И–П** — цветные ячейки с полосой величины.
- **Цифры — по Shift**: при удержании Shift на FX-странице вместо overlay-подсказок появляются точные
  значения (%, мс, дБ, :1) в блоках и ячейках; в обычном виде — только цвет/форма/объём.
- **L1 всегда на экране:** компактная строка 4 партий (цвет/имя/уровень) сверху.
- Скриншоты: `docs/assets/ui-fx.jpg` (без цифр), `docs/assets/ui-fx-shift.jpg` (Shift → цифры).
- Тесты: `node tools/test_demo_fx.js` PASS; `node tools/test_demo_ux.js both` → RU/EN PASS.

**Статус:** это **прототип** для визуального утверждения владельцем (B-87/B-106). Если ок — переносим
язык в прошивочную FX-страницу (B-106); если цифры по Shift не нравятся — меняем (идея не финальная).

## 12. Прошивочный FX-экран (UI800, host, v0.64.0) — B-106, часть 1

Перенёс визуальный язык FX-страницы в **прошивочный UI800** (host-рендер, 800×480, 4 темы):
- **8-я вкладка `FX`** (`Screen::Fx`, после MIC): `UiKey::Fx/PageFx` + подписи `FxRev/FxSize/FxDelay/FxTime/FxFeedback/FxComp/FxThreshold/FxRatio/FxCompTitle`.
- **4 блока-формы** (цвет = смысл): РЕВЕРБ — концентрические дуги (размер = size, число колец = mix),
  ДИЛЕЙ — эхо-полосы (шаг = time, число = feedback, высота = mix), ДРАЙВ — tanh-волна, КОМПРЕССОР —
  сжатие входной полосы в выходную (порог/ратио). Подписи «А Б / В Г Д / Е / Ж З» — зеркальная карта.
- **8 параметров А–З** (рев.микс, рев.размер, дил.микс, дил.время, дил.ОС, драйв, порог, ратио) и
  **8 макросов И–П** — карточки с полосой/буквой; **точное значение показывается только у выбранного
  энкодера** (цифры — по нажатию/выбору; остальные — форма/цвет/объём). «M» — модуляция.
- **Симулятор** (`sim/simulator.cpp`): `fillParamsForScreen(Screen::Fx)` берёт **живые** глобальные
  параметры (`FxReverbMix`, `FxReverbSize`, `FxDelayMix`, `FxDelayTime`, `FxDelayFb`, `FxDrive`,
  `FxCompThr`, `FxCompRatio`), единицы как в демо: `%`, `ms`, `dB`, `:1`; `snapshot.page == "FX"`.
- `sim_main` рендерит 8-й экран `fx.ppm`; скриншот — `docs/assets/ui-fx-firmware.jpg`.
- **Тесты:** новый `firmware/tests/test_ui_fx.cpp` (4 теста: поля/вкладка, 4 темы, **цифры только у
  выбранного**, live-параметры из симулятора); в test_ui_ext/gen/mic обновлён `kNumScreens 7→8`.
  **417/417 host PASS.**
- **Осталось по B-106:** EXT FX на железе (PCM1808→FX→DAC), bypass, замер латентности/CPU на P4;
  маппинг энкодеров/сенсорных жестов на реальном устройстве; UX-тест 5 людей. `processExternal`
  (B-105) и `ReverbFx/CompressorFx` уже в host-ядре.

**Концепт-страж:** цифры — только у выбранного энкодера (не главный носитель); экран не мельчит
(основные подписи 12–18 px); одна страница — одна задача (FX), L1-контекст партий остаётся в шапке.
**Не финал:** ждём визуального «ок» владельца по прототипу; после — UX-тест.

**P4-сборка (ci_p4_remote, 26.12.2026):** host **417/417 PASS**, `bukifon_p4.bin` **0x5a390 (369 552 Б)** —
без изменения размера; factory 0x100000 (65 % free). Ошибок сборки нет.
