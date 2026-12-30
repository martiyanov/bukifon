# Вычисления на домашнем ПК (Tailscale)

Цель: тяжёлые задачи (рендеры Blender, STL/булевы операции, сборки PlatformIO, прогоны
тестов) выносить на домашний ПК с GPU, чтобы ноутбук не был узким местом, а работа шла
независимо.

## Статус

- Tailscale на ноутбуке: `100.116.234.8 (macbook-pro-123)`.
- В сети видны: `pole` `100.75.89.89` (online), `vds`, `apparatus` (offline), `vladimir-lenovo` (offline).
- **SSH работает**: `sym@100.75.89.89` (host `pole`), порт 22, ключ `id_ed25519` авторизован.
  Характеристики: 8 ядер, 30 ГБ RAM, RTX 3060, 417 ГБ свободно; `pio`/`cmake`/`ninja`
  поставлены в `~/.local` (python3.12 без venv), ESP-IDF ставится в `~/esp-idf`.
  Инструмент: `tools/home_offload.sh {sync|run|fetch|shell}` (rsync + ssh).

## Что будем выносить

| Задача | Как | Почему home |
|---|---|---|
| Рендеры Blender (витрина, exploded, сравнение корпусов) | `bash tools/blender_home.sh -b scene.blend -o //render_ -f 1` | GPU Cycles, долгие кадры; **локально на Mac Blender не запускать** |
| Тяжёлые STL/булевы операции, fitcheck больших сеток | trimesh/manifold на `pole` | CPU/RAM |
| Сборки PlatformIO (esp32-s3, rp2040) | `PLATFORMIO_CORE_DIR=~/.pio pio run` | кэш, параллельность |
| Прогоны bench/тестов | `make -C firmware/bench host` | параллельно с ноутбуком |
| CI-подобные проверки перед релизом | `bash tools/check_all.sh` | независимость от ноутбука |
| ESP-IDF сборка P4 | `~/esp-idf/install.sh esp32p4`, затем `idf.py build` | тяжёлый toolchain/2 ГБ |

## Как включить (нужно от владельца)

1. На домашнем ПК: `sudo systemctl enable --now sshd` (Linux) или
   «Системные настройки → Общий доступ → Удалённый вход» (macOS), порт 22.
2. Проверить: `tailscale status` → `pole` online; `ssh <user>@100.75.89.89 'hostname'`.
3. Сообщить имя пользователя (и порт, если не 22) — пропишу в `~/.ssh/config` алиас `bukifon-home`.
4. (Опционально) ключ: `ssh-copy-id <user>@100.75.89.89` — чтобы ходить без пароля.

## Правила

- На home выносятся только **вычисления**; исходники остаются в git (не редактировать
  на home напрямую, синхронизировать `rsync`/`git pull`).
- Результаты (PNG/STL/логи) копируются обратно в репозиторий и коммитятся как обычно.
- **Blender — только на домашнем ПК.** Локально на Mac не запускать (ни `blender`, ни `/Applications/Blender.app`). Для новых запусков — `bash tools/blender_home.sh <аргументы blender>`: обёртка синхронизирует репо и выполняет `~/blender/blender` на `pole` (опционально `BUKIFON_BLENDER=...`, `--no-sync`). Старые скрипты с `/Applications/Blender.app` в шапках — исторические: запускать их через обёртку, а не локально.
- Пароли/токены на home не передавать; Telegram/секреты — только на ноутбуке.

## 7. Живой срез 26.12.2026 (проверено по SSH/Tailscale)

**Tailnet (Mac):** `macbook-pro-123 100.116.234.8`; **pole 100.75.89.89** (online, Linux);
`vds 100.87.54.84` (exit node), `isibai-vds 100.72.27.2`, `jetkvm 100.75.110.48` (active);
`apparatus 100.119.118.65` (offline, ~1 дн), `diagnorium-win11 100.97.163.100` (offline, ~3 дн).

**pole (главный вычислитель):**
- Linux 6.8.0-155-generic (Ubuntu), **8 ядер**, **30 ГБ RAM** (доступно ~27), диск **269 ГБ свободно** из 457.
- **NVIDIA RTX 3060, 12 288 МиБ**, драйвер 580.196.07; Cycles видит **CUDA + OPTIX**.
- **Blender 4.2.9 LTS** — `~/blender/blender`; также **Blender 5.1.1** в `~/apps/blender-5.1.1-linux-x64/`.
- **QEMU** установлен; образы **`~/win10-gate/win10.qcow2` (26 ГБ)** и **`~/win11-gate/win11.qcow2` (32 ГБ)**
  (на 26.12 не запущены; в win10-gate есть noVNC/qmp.py). Tailnet-имена `diagnorium-win11`/`apparatus`
  сейчас offline. Запуск VM — отдельным шагом (нужен owner/скрипт).
- **Docker 29.1.3**, **ESP-IDF** `~/esp-idf/export.sh`, `~/.local/bin` (pio/cmake/ninja — в login-shell PATH).
- `~/bukifon/work` — синхронизированная копия репо (была v0.52.0, сейчас **v0.59.0** после `sync`).

**Как пользоваться для виртуального прототипа:**
- `bash tools/home_offload.sh sync` — отправить рабочее дерево на `pole` (без .git/dist/build).
- `bash tools/blender_home.sh -b -P mechanical/generator/render_v05_light.py -- --only iso --gpu --samples 48`
  — GPU-рендер на `pole` через обёртку (скрипт поддерживает `--gpu`: Cycles OPTIX/CUDA). Обёртка сама делает `home_offload.sh sync`; `--no-sync` — если уже синхронизировано.
- `bash tools/home_offload.sh fetch mechanical/preview_v05_B_light/iso_top.png` — забрать результат.
- Браузерные тесты сайта/демо — локально (Chrome+Playwright) или в Windows VM (Edge/Chrome) после запуска.
- Linux-тесты/сборки — на `pole` (host) либо в Linux VM; Windows — только для проверки сайта/драйверов,
  не для сборки прошивки.
- Правило: на home — только вычисления; правки и коммиты — в рабочем дереве Mac; секреты не передавать.

**VMs и ресурсы:** на 26.12.2026 QEMU-процессов нет (win10/win11 qcow2 лежат на диске, не запущены);
RAM: 3 ГБ занято, 27 ГБ доступно. Если для рендера/тестов не хватает памяти или CPU и виртуалки
запущены — их можно **остановить** (это делает владелец; после рендера — поднять обратно). Перед
тяжёлым GPU-рендером проверять `free -g` и `ps -eo args | grep qemu-system`; при необходимости —
`ssh sym@100.75.89.89 'pkill -f qemu-system'` (только по согласованию с владельцем).
