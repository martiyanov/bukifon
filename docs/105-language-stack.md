# Язык и стек: C++ не умер — что реально рассматривать (26.12.2026)

Вопрос владельца: «C++ почти умер; посмотри альтернативы — Rust, другие популярные языки».
Короткий ответ: **C++ в real-time audio/embedded — не мёртв, а доминирует; Rust — главная
реалистичная альтернатива, но для ESP32-P4 + DSP + iOS сейчас это spike, а не переписывание
v1.0-rc.** Ниже — факты, матрица, рекомендация и задачи B-131…B-136.

## 1. Что у нас сейчас

- **C++17**: `firmware/src` ~21.9k строк + заголовки (всего ~28.5k), тесты ~10k, **413 host-тестов**,
  P4 bin 369 552 Б (65 % free); ESP-IDF 5.5, TinyUSB, PCM5102A/1808, MCP23017/MCP3208, кастомный DSP
  (FM, wavetable, ZDF, Freeverb, компрессор, delay, chorus), Module SDK (C++/Lua).
- **Swift/ObjC++** — будущее iOS-приложение (B-114…B-122); **JS/TS** — демо/сайт/3D; **Python** — тулы;
  **Lua** — слой модулей; **KiCad/STL/Python** — железо/механика.
- C++ даёт: прямой доступ к ESP-IDF/регистрам/DMA, готовые аудио-библиотеки (JUCE, DaisySP, CMSIS-DSP,
  TinyUSB, VST3/CLAP SDK), детерминированную память, огромную базу примеров; цена — ручная память,
  UB, сложность. У нас уже 413 тестов и рабочая P4-сборка.

## 2. Матрица альтернатив (для нашего случая)

| Язык | Прошивка P4 / DSP | iOS/мобилка | Хост/тулы | Итог для Букифона |
|---|---|---|---|---|
| **C++17/20/23** (сейчас) | ✅ ESP-IDF 5.5, TinyUSB, аудио-SDK, I2S/DMA; 413 тестов; P4 bin 369 КБ | ⚠ через ObjC++/C ABI — работает | ✅ | **остаётся для v1.0-rc**; современный C++20/23 + санитайзеры/статанализ; не переписывать |
| **Rust** | ⚠ растёт: `esp-hal` **1.3.0 (07.12.2026)** — P4: I2S0 (PR #5847), I2S1/2 только TDM (PR #5890), много драйверов; `esp-idf-hal`/`esp-idf-svc` (std) под P4 ещё ловят ошибки сборки; аудио-крейты `dasp`, `fundsp`, `signalo`; памяти безопаснее, но real-time требует тех же правил (без аллокаций/локов в audio-thread, `unsafe` для DMA) | ✅ UniFFI/cbindgen; Swift UI + Rust core | ✅ отличный cargo/тесты | **главный кандидат на spike и новые модули**, не на переписывание сейчас |
| **Zig** | ⚠ ESP-IDF-интеграция **экспериментальная** (zig-esp-idf-sample), аудио-экосистема крошечная; C-interop отличный | ⚠ | ✅ | интересно, но не для v1.0-rc; следить |
| **Embedded Swift** | ⚠ Espressif `idf_swift` компонент — RISC-V ESP (C3/C6/H2; P4 явно не заявлен), embedded-subset, тулчейн вне Apple зреет; DSP-экосистемы нет | ✅ родной iOS | ✅ | для iOS UI — да; для DSP/прошивки — нет |
| **Go** | ❌ GC/латентность, нет bare-metal; не для audio-thread | ⚠ | ✅ | не для прошивки; максимум сервер/тулы |
| **Ada/SPARK** | ✅ безопасность; ❌ аудио-экосистема/тулчейн/найм | ❌ | ⚠ | не сейчас |
| **MicroPython/Lua** | ❌ не для DSP-ядра; ✅ для пользовательских модулей/скриптов | ✅ | ✅ | уже есть Lua-слой Module SDK; оставить |
| **TypeScript/WASM** | ❌ не прошивка; ✅ веб-демо/PWA/плагин UI | ✅ веб | ✅ | демо/сайт/веб-приложение — да |

**Источники:** [esp-hal 1.3.0](https://newreleases.io/project/github/esp-rs/esp-hal/release/esp-hal-v1.3.0),
[P4 I2S0 PR #5847](https://github.com/esp-rs/esp-hal/pull/5847),
[P4 I2S1/2 TDM PR #5890](https://github.com/esp-rs/esp-hal/pull/5890),
[RustWeek 2026 / esp-hal 1.1](https://developer.espressif.com/events/rustweek-2026/),
[esp-idf-hal P4 build issue](https://stackoverflow.com/questions/79996413/rust-on-esp32-p4-build-error-cannot-find-value-at-fdcwd-in-crate-libc/80008388),
[Embedded Swift для ESP-IDF](https://components.espressif.com/components/espressif/idf_swift/versions/1.0.1/readme),
[Zig + ESP-IDF (experimental)](https://github.com/kassane/zig-esp-idf-sample),
[dasp](https://github.com/RustAudio/dasp), [fundsp](https://github.com/SamiPerttu/fundsp),
[awesome-audio-dsp: языки](https://github.com/billydm/awesome-audio-dsp/blob/main/sections/PROGRAMMING_LANGUAGES.md),
[KVR: Rust в аудио](https://www.kvraudio.com/forum/viewtopic.php?f=33&t=626803).

**«C++ почти умер» — нет.** В real-time audio (JUCE, VST3/CLAP, DAW, синты) и embedded (ESP-IDF,
TinyUSB, CMSIS-DSP, производители MCU) C/C++ — основной язык; Rust растёт (esp-hal 1.3.0, RustAudio,
fundsp/dasp), но в embedded-audio это пока ниша. Для нашего проекта риск переписывания 28k строк
C++ + 413 тестов + P4-сборки **больше**, чем выгода от смены языка прямо сейчас.

## 3. Рекомендация

1. **v1.0-rc и текущая прошивка — C++17 (можно C++20 при обновлении тулчейна), без переписывания.**
   Усилить безопасность: `-Wall -Wextra -Werror` (уже), ASan/UBSan на host, clang-tidy, fuzzing парсеров
   (WAV/`.bkfp`/`.bkm`), запрет аллокаций/исключений в audio-thread, code review.
2. **Rust — пилот (B-132), а не религия.** Сделать **spike**: один DSP-компонент (например, ReverbFx
   или EQ/компрессор) на Rust → C ABI → вызвать из C++ host и (2-й шаг) из P4-сборки через esp-hal
   или staticlib + ESP-IDF. Замерить: CPU/латентность, размер, сложность сборки/отладки, FFI, тесты.
   Если получится — новые эффекты/модули/утилиты можно писать на Rust, ядро оставить C++.
3. **Отдельно — iOS:** Swift UI + общий C++-движок через ObjC++ (быстрый путь) **или** Rust-core
   (UniFFI) для нового кода; решить после spike и B-115. Embedded Swift для DSP/прошивки — нет.
4. **TypeScript/WASM** — веб-демо/PWA/сайт; **Lua** — модули; **Python** — тулы; **Zig/Ada/Go** — не сейчас.
5. **Не смешивать языки в audio-thread без нужды:** C ABI-границы, один владелец буфера, фиксированные
   блоки, без аллокаций/локов; тесты на границе (NaN/перегрузка/латентность).
6. **Решение о полном переходе на Rust** — только после: (а) spike B-132; (б) v1.0-rc; (в) если
   экосистема P4 (I2S/DMA/PSRAM/USB HS/C6) и аудио-крейты докажут зрелость; иначе — гибрид.

## 4. Если всё же хочется «современный язык» уже сейчас

- **Новые инструменты/CLI/генераторы** — Rust (cargo, тесты, clippy) без риска для прошивки.
- **Новые модули/эффекты** — Rust-плагин через C ABI (после spike) или Lua/C++.
- **iOS-приложение** — Swift (обязательно) + существующий C++ core (ObjC++) — быстрее всего.
- **Сайт/демо** — TypeScript/JS (уже).
- **C++** — обновлять до C++20/23, санитайзеры/CI, не «переписывать ради моды».

## 5. Задачи в бэклог (B-131…B-136)

| ID | Задача | Оценка |
|---|---|---|
| B-131 | **Язык/стек: обзор альтернатив C++** (Rust/Zig/Swift/Go/Ada/Lua/TS) — этот документ; вывод: C++ остаётся для v1.0-rc, Rust — spike | ✅ docs/105, D-123 |
| B-132 | **Rust spike**: портировать один DSP-компонент (ReverbFx/компрессор/EQ) на Rust с C ABI; тесты/бенчмарк на host; попытка P4-сборки (esp-hal 1.3 / staticlib+ESP-IDF); замер CPU/размера/латентности | 2–4 дн. |
| B-133 | **Rust в прошивке (пилот)**: новый эффект/модуль на Rust через C ABI, без переписывания ядра; сборка/CI; решение | после B-132 |
| B-134 | **iOS-стек**: Swift UI + C++ core (ObjC++) vs Rust-core (UniFFI) — решение по итогам B-115/B-132 | 1 дн. |
| B-135 | **C++ safety/realtime**: ASan/UBSan в host-CI, clang-tidy, fuzz парсеров (WAV/`.bkfp`/`.bkm`), правило «без аллокаций/локов в audio-thread», C++20/23 | 1–2 нед. (параллельно) |
| B-136 | **Rust-инструменты** (низкий риск): CLI/генераторы/тесты на Rust — попробовать на одной утилите | 1–2 дн. |

**Статус:** B-131 ✅ (док); остальное — бэклог. Решение D-123: **C++ для v1.0-rc, Rust — spike**;
D-124: порог перехода — результаты B-132 + зрелость P4-экосистемы.
