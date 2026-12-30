#!/usr/bin/env bash
# Blender — ТОЛЬКО на домашнем ПК (pole, RTX 3060). Локально на Mac не запускать.
#
# Использование:
#   bash tools/blender_home.sh --version
#   bash tools/blender_home.sh -b mechanical/scene.blend -o //render_ -f 1
#   bash tools/blender_home.sh --no-sync -b ...     # без rsync (уже синхронизировано)
#
# Обёртка сама синхронизирует рабочее дерево (tools/home_offload.sh sync) и запускает
# ~/blender/blender на pole в ~/bukifon/work. Аргументы передаются как есть.
# Другой Blender на home: BUKIFON_BLENDER=~/apps/blender-5.1.1-linux-x64/blender
# Забрать результаты: bash tools/home_offload.sh fetch <путь>
set -euo pipefail
cd "$(dirname "$0")/.."
HOST=${BUKIFON_HOME:-sym@100.75.89.89}
DIR=${BUKIFON_HOME_DIR:-bukifon/work}
BLENDER="${BUKIFON_BLENDER:-}"
[ -n "$BLENDER" ] || BLENDER='~/blender/blender'

SYNC=1
if [ "${1:-}" = "--no-sync" ]; then SYNC=0; shift; fi
if [ "${1:-}" = "--version" ] || [ "${1:-}" = "-v" ]; then SYNC=0; fi
if [ $# -eq 0 ]; then sed -n '2,13p' "$0"; exit 1; fi

if [ "$SYNC" = "1" ]; then
  echo "→ синхронизация рабочего дерева на $HOST (~/$DIR)…"
  bash tools/home_offload.sh sync >/dev/null
fi

Q=""
for a in "$@"; do Q+="$(printf '%q ' "$a")"; done
echo "→ Blender на домашнем ПК ($HOST): $BLENDER $Q"
ssh -o BatchMode=yes -o ConnectTimeout=10 "$HOST" "cd ~/$DIR && $BLENDER $Q"
echo "→ готово на $HOST. Забрать файлы: bash tools/home_offload.sh fetch <путь>"
