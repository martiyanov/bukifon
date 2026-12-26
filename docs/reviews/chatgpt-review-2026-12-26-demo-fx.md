# ChatGPT review — 2026-12-26 (codex)

## Промпт
```
Букифон · срез v0.61.0-dev · 26.12.2026. Быстрое ревью (не более ~300 слов + таблица) изменений веб-демо:
- docs/demo/demo.js: audioInit (master→drivePre→driveShaper→{dry→comp; delay→delayFb→delayGain→comp; reverb→reverbGain→comp}→comp→destination), applyFx (FX page: delayMix, feedbk, time, drive, reverb, revSize, compThr, compRatio), toggleExtFx (micGainNode→master), makeImpulse/makeDriveCurve.
- docs/demo/index.html: кнопка btnExtFx; tools/test_demo_fx.js — тест (PASS).
Вопросы: 1) корректен ли граф и нет ли риска feedback/клиппинга (EXT FX: вход с микрофона/линии → эффекты → выход, пользователь в наушниках); 2) баги/риски в applyFx, реверб-импульсе (нормализация), переключении EXT FX; 3) что минимально улучшить; 4) что делать в C++ host (ReverbFx/CompressorFx/processExternal) — кратко. Не переписывай всё, только приоритетные находки.
```

> Быстрое ревью демо-FX (Codex, 26.12.2026). P0/P1 исправлены в v0.61.0: EXT FX safety −9 дБ + save + выключение при micStop; applyFx синхронизируется в paintKnobs; debounce реверба; макрос CRSH→REV.

## Ответ

Критичных ошибок графа нет, но перед принятием блока стоит исправить два состояния EXT FX и синхронизацию `applyFx`.

| Приоритет | Находка | Минимальная правка |
|---|---|---|
| P0 | EXT FX создаёт реальную акустическую петлю «микрофон → выход → микрофон». Delay feedback ограничен `0.92`, но это не защищает от внешней ОС. Сумма dry + delay + reverb и drive pre-gain до ×3.5 может перегрузить компрессор; `DynamicsCompressor` — не гарантированный true-peak limiter. | На EXT FX снижать вход/выход на 6–12 dB; добавить явное предупреждение до включения и финальный safety gain/limiter. Наушники обязательны. |
| P1 | Состояние EXT FX рассинхронизируется: `micStop()` оставляет `state.extFx=true` и кнопку включённой; после загрузки `extFx` может быть true при визуально выключенной кнопке. Сам `toggleExtFx()` не вызывает `save()`. | Либо выключать EXT FX в `micStop()`, либо явно показывать режим «ожидает вход»; синхронизировать кнопку при init и сохранять каждое переключение. |
| P1 | `applyFx()` вызывается при работе экранного энкодера, но не после MIDI CC, undo, загрузки пресета/A-B, смены партии или hash-state. Звук может не соответствовать экрану. | Единая `syncAudioFromState()` после всех операций, меняющих FX/выбранную партию. |
| P2 | `__fx.debug().extConnected` проверяет только наличие узла и флаг, а не фактическое соединение. Поэтому PASS не доказывает прохождение аудио. | В тесте использовать `OfflineAudioContext`/детерминированный сигнал и проверять ненулевой обработанный выход. |
| P2 | Импульс допустим: `ConvolverNode.normalize=true` ограничивает зависимость громкости от длины. Но новый случайный IR создаётся прямо при движении ручки и резко заменяет хвост — возможны щелчок и CPU-пик. | Debounce 100–200 мс и crossfade старого/нового convolver; `normalize=true` задавать до `buffer`. |

C++ host: сначала stereo-linked `CompressorFx` с общим peak/RMS detector, attack/release smoothing и тестами одинакового gain для L/R. Для `ReverbFx` — Freeverb как baseline, затем 8-line FDN только после benchmark. `processExternal()` должен смешивать/маршрутизировать вход в ту же глобальную цепь, без аллокаций и с click-free bypass; тесты — NaN/перегрузка, feedback tail, latency, CPU и discontinuity при смене параметров. Текущий limiter оставить последним защитным каскадом: [engine.cpp](../../firmware/src/audio/engine.cpp).
