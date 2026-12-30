#!/usr/bin/env bash
# Реальные 3D-модели печатных плат Букифона (task-48) — загрузка исходников и сборка GLB.
#
# Что делает:
#   1. Клонирует с фиксированными коммитами:
#        • braindefender/lapka-42      — реальный KiCad PCB Lapka-42 (контур + позиции компонентов);
#        • perigoso/keyswitch-kicad-library — реальные STEP Kailh Choc V1 + hot-swap;
#   2. Берёт реальные 3D-модели KiCad 10 (kicad-packages3D) через kicad-cli (CORE-2 rev1, PWR-2 rev1,
#      IDC/FFC/SOD-323 для модулей) и EC11E из docs/assets/virtual/models/real/parts/ec11e_body.glb
#      (или сам скачивает ROT_EC11E.step из marbastlib, если parts ещё нет);
#   3. Запускает docs/assets/virtual/models/real/boards/tools/build_real_boards.py
#      → docs/assets/virtual/models/real/boards/{keyL,keyR,encL,encR,fader,jacks,mems,lcdAdp,core,pwr}.glb
#        + manifest.json (источники, лицензии, tri count, габариты, origin, честность).
#
# ВАЖНО (ограничения окружения):
#   • FreeCAD НЕ используется (владелец: FreeCAD — только на домашнем ПК). STEP→меш — через cascadio;
#     KiCad-модели — через kicad-cli (экспорт GLB). Всё локально, ~30–60 с.
#   • Нужны: python с trimesh, numpy, shapely, cascadio, fast-simplification;
#            KiCad 10 (kicad-cli + 3dmodels + footprints); git; интернет (только для клона исходников).
#   • Тяжёлые рендеры/Blender (опционально, для превью) — на домашнем ПК: bash tools/home_offload.sh ...
#
# Использование:
#   bash tools/fetch_real_boards.sh                 # загрузить исходники (кэш) и пересобрать всё
#   bash tools/fetch_real_boards.sh --clean-cache   # удалить кэш исходников и пересобрать с нуля
#   BUKIFON_PY=/path/to/python bash tools/fetch_real_boards.sh
#
# Переменные: BUKIFON_PY, BUKIFON_REAL_BOARDS_CACHE, KICAD_CLI, KICAD_3DMODELS, KICAD_FOOTPRINTS,
#             LAPKA_COMMIT, KISWITCH_COMMIT, MARBASTLIB_COMMIT.
set -euo pipefail
cd "$(dirname "$0")/.."
REPO=$PWD

PY=${BUKIFON_PY:-/tmp/msvenv/bin/python}
CACHE=${BUKIFON_REAL_BOARDS_CACHE:-/tmp/bukifon-real-boards-cache}
OUT=${BUKIFON_BOARDS_OUT:-docs/assets/virtual/models/real/boards}
WORK=${BUKIFON_BOARDS_WORK:-/tmp/bukifon-real-boards-work}
PARTS=${BUKIFON_PARTS_DIR:-docs/assets/virtual/models/real/parts}
KICAD_CLI=${KICAD_CLI:-/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli}
KICAD_3DMODELS=${KICAD_3DMODELS:-/Applications/KiCad/KiCad.app/Contents/SharedSupport/3dmodels}
KICAD_FOOTPRINTS=${KICAD_FOOTPRINTS:-/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints}

LAPKA_URL=${LAPKA_URL:-https://github.com/braindefender/lapka-42.git}
LAPKA_COMMIT=${LAPKA_COMMIT:-cc537f19f817bace7be89bc0aa520376609b7485}
KISWITCH_URL=${KISWITCH_URL:-https://github.com/perigoso/keyswitch-kicad-library.git}
KISWITCH_COMMIT=${KISWITCH_COMMIT:-aefcf65038d48d2666ff14530d482be3c350fa6e}
MARBASTLIB_COMMIT=${MARBASTLIB_COMMIT:-6b0a9a73f579e377816d60b58eac2b3252de7868}
EC11_URL=${EC11_URL:-https://raw.githubusercontent.com/ebastler/marbastlib/${MARBASTLIB_COMMIT}/3dmodels/ROT_EC11E.step}

log() { printf '\033[1m== %s\033[0m\n' "$*"; }
warn() { printf '\033[33mWARN: %s\033[0m\n' "$*" >&2; }

if [ "${1:-}" = "--clean-cache" ]; then rm -rf "$CACHE"; fi
case "${1:-}" in
  -h|--help) sed -n '2,33p' "$0"; exit 0 ;;
  ""|--clean-cache) ;;
  *) echo "неизвестный аргумент: $1 (см. --help)" >&2; exit 2 ;;
esac

# --- 1. Проверка зависимостей
log "Проверка зависимостей"
[ -x "$PY" ] || { echo "нет python: $PY (задай BUKIFON_PY)" >&2; exit 1; }
"$PY" - <<'PYEOF'
import sys
mods = ["numpy", "trimesh", "shapely", "cascadio", "fast_simplification"]
miss = []
for m in mods:
    try:
        mod = __import__(m)
        print("  %-20s %s" % (m, getattr(mod, "__version__", "ok")))
    except Exception as e:  # noqa: BLE001
        miss.append(m)
if miss:
    print("  ОТСУТСТВУЮТ:", ", ".join(miss), file=sys.stderr)
    sys.exit(1)
PYEOF
KICAD_OK=1
if [ ! -x "$KICAD_CLI" ] || [ ! -d "$KICAD_3DMODELS" ] || [ ! -d "$KICAD_FOOTPRINTS" ]; then
  KICAD_OK=0
  warn "KiCad 10 не найден ($KICAD_CLI / $KICAD_3DMODELS / $KICAD_FOOTPRINTS)."
  warn "CORE-2/PWR-2 и реальные IDC/FFC/SOD-323 будут пропущены (сборка выпустит fallback-платы)."
else
  echo "  kicad-cli: $("$KICAD_CLI" version 2>/dev/null | head -1)"
fi
mkdir -p "$CACHE" "$OUT"

# --- 2. Клонирование исходников с фиксацией коммитов
ensure_repo() { # dir url commit
  local dir="$1" url="$2" commit="$3"
  if [ ! -d "$dir/.git" ]; then
    log "Клонирую $(basename "$url") → $dir"
    git clone --quiet --no-checkout "$url" "$dir" 2>/dev/null || git clone --quiet "$url" "$dir"
  fi
  if ! git -C "$dir" cat-file -e "${commit}^{commit}" 2>/dev/null; then
    git -C "$dir" fetch --quiet --depth 1 origin "$commit" 2>/dev/null || git -C "$dir" fetch --quiet origin
  fi
  git -C "$dir" checkout --quiet "$commit" 2>/dev/null || {
    warn "$(basename "$url"): не удалось переключиться на $commit — остаюсь на текущей ветке"
    git -C "$dir" checkout --quiet 2>/dev/null || true
  }
  echo "  $(basename "$dir") @ $(git -C "$dir" rev-parse HEAD)"
}
ensure_repo "$CACHE/lapka-42" "$LAPKA_URL" "$LAPKA_COMMIT"
ensure_repo "$CACHE/kiswitch" "$KISWITCH_URL" "$KISWITCH_COMMIT"
test -f "$CACHE/lapka-42/KiCad/Lapka42.kicad_pcb" || { echo "нет KiCad/Lapka42.kicad_pcb" >&2; exit 1; }
test -f "$CACHE/kiswitch/library/3dmodels/3d-library.3dshapes/SW_Kailh_Choc_V1.stp" || { echo "нет SW_Kailh_Choc_V1.stp" >&2; exit 1; }

# --- 3. EC11E: берём parts/ec11e_body.glb (models-parts), иначе качаем ROT_EC11E.step и конвертируем
PARTS_USE="$PARTS"
if [ -f "$PARTS/ec11e_body.glb" ]; then
  log "EC11E: использую $PARTS/ec11e_body.glb (marbastlib ROT_EC11E.step)"
else
  warn "parts/ec11e_body.glb не найден — качаю ROT_EC11E.step из marbastlib и конвертирую в кэш"
  mkdir -p "$CACHE/parts"
  curl -fsSL -m 60 -o "$CACHE/parts/ROT_EC11E.step" "$EC11_URL"
  "$PY" - "$CACHE/parts/ROT_EC11E.step" "$CACHE/parts/ec11e_body.glb" <<'PYEOF'
import sys, numpy as np, trimesh, cascadio
step, out = sys.argv[1], sys.argv[2]
tmp = out + ".raw.glb"
cascadio.step_to_glb(step, tmp)
sc = trimesh.load(tmp, process=False)
ms = []
for k, v in sc.graph.to_flattened().items():
    if v.get("geometry"):
        g = sc.geometry[v["geometry"]].copy(); g.apply_transform(np.array(v["transform"], dtype=float)); ms.append(g)
m = trimesh.util.concatenate(ms)
m.apply_scale(1000.0)
m.apply_translation([-7.466, 2.508, 0.0])   # ось вала STEP (7.466, -2.508) → (0, 0); z=0 — верх платы
trimesh.Scene(m).export(out, file_type="glb")
print("  EC11E:", len(m.faces), "tris, bounds", np.round(m.bounds, 2).tolist())
PYEOF
  PARTS_USE="$CACHE/parts"
fi

# --- 4. Сборка 10 плат + manifest.json
log "Сборка 10 GLB (kicad-cli + cascadio + trimesh; без FreeCAD/Blender)"
"$PY" "$OUT/tools/build_real_boards.py" \
  --repo "$REPO" \
  --lapka "$CACHE/lapka-42" \
  --kiswitch "$CACHE/kiswitch" \
  --parts "$PARTS_USE" \
  --out "$OUT" \
  --work "$WORK" \
  --kicad-cli "$KICAD_CLI" \
  --kicad-3dmodels "$KICAD_3DMODELS" \
  --kicad-footprints "$KICAD_FOOTPRINTS"

log "Итог"
"$PY" - "$OUT/manifest.json" <<'PYEOF'
import json, os, sys
m = json.load(open(sys.argv[1], encoding="utf-8"))
print("  всего:", m["meta"]["totals"])
for b, v in m["boards"].items():
    print("  %-7s %7d tris  %8d B  %s" % (b, v["triangles"], v["bytes"], v["size_mm"]))
print("  manifest:", sys.argv[1])
PYEOF
echo "Готово. Отчёт: docs/118a-real-board-models.md. Не коммитить без ревью lead (релиз — отдельно)."
