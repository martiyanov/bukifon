#!/usr/bin/env bash
# fetch_real_parts.sh — загрузка и сборка реальных 3D-моделей органов управления Букифона.
# Задача: task-49 (docs/118b-real-knob-models.md). Результат:
#   docs/assets/virtual/models/real/parts/*.glb + manifest.json + licenses/
#
# Что делает:
#   1) Скачивает 4 реальные STEP-модели из открытых репозиториев с ЯВНОЙ лицензией
#      на закреплённых commit'ах (SHA-256 проверяется):
#        - marbastlib (CERN-OHL-P-2.0): EC11E, хотсвоп-гнездо Choc
#        - kiswitch   (MIT + CC-BY-SA 4.0): Kailh Choc v1 CPG1350
#        - clacktronics/AudioJacks (MIT): 3.5 мм панельный джек QingPu WQP-PJ398SM (hex nut)
#   2) Конвертирует их в лёгкие GLB (1:1 мм) через cascadio/OpenCASCADE + trimesh
#      (FreeCAD НЕ используется: на домашнем ПК он не найден, локально не запускается).
#   3) Строит аккуратные реконструкции по размерам (честно помечены в manifest):
#        - ручка Ø18×15 под D-вал 6 мм EC11 (11.6 мм D-паз, риска +Y)
#        - корпус фейдера Bourns PTA6043 (75×9×6.5, travel 60, пропил 59)
#        - колпачок фейдера 14×7.2×8.5 + рычаг 15 мм
#   4) Пишет manifest.json (источник, автор, лицензия, размеры, origin/ориентация,
#      треугольники, SHA-256 файлов, рекомендации по вставке в viewer).
#
# Запуск:  bash tools/fetch_real_parts.sh
# Зависимости (Python): trimesh, cascadio, fast-simplification, manifold3d, shapely, numpy.
# Переменные: PYTHON=/tmp/msvenv/bin/python REAL_PARTS_SRC=/tmp/bukifon-real-parts
#
# Лицензии исходников сохраняются в parts/licenses/. Сами ассеты:
#   реальные модели — под лицензиями первоисточников (см. manifest);
#   реконструкции   — CC-BY-SA-4.0 (документация/артворк проекта, см. LICENSE репозитория).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
OUT="docs/assets/virtual/models/real/parts"
SRC="${REAL_PARTS_SRC:-/tmp/bukifon-real-parts}"
PY="${PYTHON:-/tmp/msvenv/bin/python}"

mkdir -p "$SRC" "$OUT/licenses"

sha_of() {
  if command -v sha256sum >/dev/null 2>&1; then sha256sum "$1" | awk '{print $1}';
  else shasum -a 256 "$1" | awk '{print $1}'; fi
}

fetch() { # url sha256 dest
  local url="$1" sha="$2" dest="$3"
  if [ -f "$dest" ] && [ "$(sha_of "$dest")" = "$sha" ]; then
    echo "  ok  $dest"; return 0
  fi
  echo "  get $url"
  curl -fsSL --retry 3 --connect-timeout 20 -o "$dest.tmp" "$url"
  local got; got="$(sha_of "$dest.tmp")"
  if [ "$got" != "$sha" ]; then
    echo "ОШИБКА: SHA-256 не совпал для $dest: $got != $sha" >&2; rm -f "$dest.tmp"; return 1
  fi
  mv "$dest.tmp" "$dest"
}

MARBAST_COMMIT=6b0a9a73f579e377816d60b58eac2b3252de7868
KISWITCH_COMMIT=aefcf65038d48d2666ff14530d482be3c350fa6e
CLACK_COMMIT=14a88866e93b8ce4a31ad376b0c6eb85cd4d2cf3
RAW=https://raw.githubusercontent.com

echo "[1/3] Реальные STEP-модели (pinned commits, SHA-256):"
fetch "$RAW/ebastler/marbastlib/$MARBAST_COMMIT/3dmodels/ROT_EC11E.step" \
      e08cc98625f0d48fd46121cd303cca94a85d344ad137d990f970cb76927af110 "$SRC/ROT_EC11E.step"
fetch "$RAW/ebastler/marbastlib/$MARBAST_COMMIT/3dmodels/HS_CPG135001S30_Choc.step" \
      8c0f065c9a1ffc0efdfff52c517ef3142ffbc9f08e5ed23f0d4d7fc12ccca845 "$SRC/HS_CPG135001S30_Choc.step"
fetch "$RAW/kiswitch/kiswitch/$KISWITCH_COMMIT/library/3dmodels/3d-library.3dshapes/SW_Kailh_Choc_V1.stp" \
      669d72c083f226e1f9ee9e9dc8424c18e9641984223ba5422a1235d773a6a9a8 "$SRC/SW_Kailh_Choc_V1.stp"
fetch "$RAW/clacktronics/AudioJacks/$CLACK_COMMIT/AudioJacks.3dshapes/PJ398SM_Hex_nut.step" \
      1f857762293334931aeb253913b7adb60a23cc5ae3c4e8839a8fdd689bfcd51e "$SRC/PJ398SM_Hex_nut.step"

echo "[2/3] Лицензии и атрибуция:"
fetch "$RAW/ebastler/marbastlib/$MARBAST_COMMIT/LICENSE" \
      6e471d647db50527d0c75ee5f1a55a74012ab177c73282bef0bdc7f6562b7ded "$OUT/licenses/marbastlib-CERN-OHL-P-2.0.txt"
fetch "$RAW/kiswitch/kiswitch/$KISWITCH_COMMIT/LICENSE-MIT" \
      51384b53028b4dde6a6599359a2b88cde4101c4afd873b9a55b155e35657a583 "$OUT/licenses/kiswitch-LICENSE-MIT.txt"
fetch "$RAW/kiswitch/kiswitch/$KISWITCH_COMMIT/LICENSE-CC-BY-SA" \
      0d7fcece7cb5d85d44c97680cd042f635d533fd32af93abb789ef7dbdb052fdf "$OUT/licenses/kiswitch-LICENSE-CC-BY-SA-4.0.txt"
fetch "$RAW/clacktronics/AudioJacks/$CLACK_COMMIT/LICENSE" \
      b97cfc57745a140ad456ab5418a8a1ac7369fcbbfd115d8b7fca9c64d9e15334 "$OUT/licenses/clacktronics-AudioJacks-MIT.txt"

echo "[3/3] Сборка GLB + manifest.json:"
SRC="$SRC" OUT="$OUT" MARBAST_COMMIT="$MARBAST_COMMIT" KISWITCH_COMMIT="$KISWITCH_COMMIT" CLACK_COMMIT="$CLACK_COMMIT" \
"$PY" - <<'PYEOF'
import hashlib, json, os
from pathlib import Path

import numpy as np
import trimesh
import shapely.geometry as sg
import fast_simplification
from trimesh.visual.material import PBRMaterial

SRC = Path(os.environ["SRC"])
OUT = Path(os.environ["OUT"])
MC = os.environ["MARBAST_COMMIT"]
KC = os.environ["KISWITCH_COMMIT"]
CC = os.environ["CLACK_COMMIT"]
RAW = "https://raw.githubusercontent.com"

def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

# ---------- helpers ----------
def paint(mesh, name, rgb, metallic, roughness):
    mesh.visual = trimesh.visual.TextureVisuals(material=PBRMaterial(
        name=name, baseColorFactor=[rgb[0], rgb[1], rgb[2], 1.0],
        metallicFactor=metallic, roughnessFactor=roughness))
    return mesh

def write_glb(filename, items):
    """items: [(mesh, geom_name, material_tuple)]; material_tuple = (name, rgb, metallic, roughness)."""
    sc = trimesh.Scene()
    for mesh, gname, mat in items:
        paint(mesh, *mat)
        sc.add_geometry(mesh, geom_name=gname, node_name=gname)
    path = OUT / filename
    sc.export(path, file_type="glb", include_normals=True)
    return path

def load_step_mm(path, scene_transforms=True):
    """STEP/GD&T via cascadio (OpenCASCADE), перевод метров -> мм, слияние вершин для гладких нормалей.
    scene_transforms=False — игнорировать сборные трансформации STEP (у HS_CPG135001S30_Choc.step
    узлы pin:1/pin:2 имеют некорректные смещения, ломающие соосность; берём локальные координаты)."""
    s = trimesh.load(path)
    if isinstance(s, trimesh.Scene):
        geoms = []
        for node in s.graph.nodes_geometry:
            T, gname = s.graph.get(node)
            g = s.geometry[gname].copy()
            if scene_transforms:
                g.apply_transform(T)
            geoms.append(g)
        m = trimesh.util.concatenate(geoms)
    else:
        m = s.copy()
    m.vertices = np.asarray(m.vertices, dtype=np.float64) * 1000.0
    m.merge_vertices()
    return m

def decimate(mesh, target_faces):
    n = len(mesh.faces)
    if n <= target_faces:
        return mesh
    pts, faces = fast_simplification.simplify(
        np.asarray(mesh.vertices, dtype=np.float32), np.asarray(mesh.faces, dtype=np.int32),
        target_reduction=1.0 - target_faces / float(n))
    return trimesh.Trimesh(vertices=pts, faces=faces, process=True)

def rounded_rect(w, h, r, res=10):
    return sg.box(-w / 2 + r, -h / 2 + r, w / 2 - r, h / 2 - r).buffer(r, resolution=res)

# ---------- materials ----------
M_KNOB   = ("Knob_AnodizedDark", (0.070, 0.075, 0.085), 0.80, 0.32)
M_IVORY  = ("Pointer_Ivory",      (0.920, 0.890, 0.820), 0.05, 0.50)
M_STEEL  = ("Steel_Satin",        (0.720, 0.740, 0.770), 0.95, 0.30)
M_DARK   = ("Housing_Graphite",   (0.110, 0.120, 0.130), 0.35, 0.45)
M_CHOC   = ("Choc_Housing_Black", (0.070, 0.075, 0.080), 0.10, 0.55)
M_BRASS  = ("Contact_Gold",       (0.780, 0.620, 0.280), 0.90, 0.35)

# ---------- 1. EC11E (real) ----------
ec11 = load_step_mm(SRC / "ROT_EC11E.step")
v = np.asarray(ec11.vertices)
band = v[(v[:, 2] > 9.5) & (v[:, 2] < 11.5)]          # втулка M7 -> её центр = ось вала
ax = float((band[:, 0].min() + band[:, 0].max()) / 2)
ay = float((band[:, 1].min() + band[:, 1].max()) / 2)
ec11.apply_translation([-ax, -ay, 0.0])
ec11_src_tris = int(len(ec11.faces))
ec11 = decimate(ec11, 5000)
write_glb("ec11e_body.glb", [(ec11, "ec11e_body", M_KNOB)])

# ---------- 2. Knob Ø18×15 (reconstruction, dimensions per spec) ----------
def build_knob():
    N, NF = 180, 30
    # (z, R, flute_ramp 0..1): корпус Ø18, фаска снизу 0.5, фланец сверху, 30 неглубоких насечек
    prof = [(0.0, 8.5, 0.0), (0.5, 9.0, 0.0), (1.2, 9.0, 0.5), (2.0, 9.0, 1.0),
            (11.6, 9.0, 1.0), (12.4, 9.0, 0.5), (13.2, 8.95, 0.0),
            (14.2, 8.55, 0.0), (15.0, 7.9, 0.0)]
    th = np.linspace(0.0, 2.0 * np.pi, N, endpoint=False)
    rings = []
    for z, R, fl in prof:
        rr = R - 0.22 * fl * (0.5 + 0.5 * np.cos(NF * th)) ** 2
        rings.append(np.column_stack([rr * np.cos(th), rr * np.sin(th), np.full(N, z)]))
    V = np.vstack(rings)
    F = []
    for i in range(len(prof) - 1):
        for j in range(N):
            a, b = i * N + j, i * N + (j + 1) % N
            c, d = (i + 1) * N + j, (i + 1) * N + (j + 1) % N
            F += [[a, b, d], [a, d, c]]
    bot = len(V); V = np.vstack([V, [[0, 0, 0.0]]])
    top = len(V); V = np.vstack([V, [[0, 0, 15.0]]])
    base = (len(prof) - 1) * N
    for j in range(N):
        F.append([bot, (j + 1) % N, j])
        F.append([top, base + j, base + (j + 1) % N])
    outer = trimesh.Trimesh(V, F, process=True)
    # D-паз под вал EC11: Ø6.16 (R3.08) со срезом на +X (плоскость на 1.50 от оси); глубина 11.6
    bore2d = sg.Point(0, 0).buffer(3.08, resolution=48).intersection(sg.box(-10, -10, 1.50, 10))
    bore = trimesh.creation.extrude_polygon(bore2d, height=12.6)
    bore.apply_translation([0, 0, -1.0])
    body = trimesh.boolean.difference([outer, bore], engine="manifold")
    # риска-указатель (+Y), светлая, слегка утоплена в верхнюю грань
    ptr = trimesh.creation.box(extents=[2.0, 5.6, 0.45])
    ptr.apply_translation([0.0, 5.0, 15.025])
    return body, ptr

kbody, kptr = build_knob()
write_glb("ec11e_knob.glb", [(kbody, "knob_body", M_KNOB), (kptr, "knob_pointer", M_IVORY)])

# ---------- 3. PTA6043 fader body + cap/lever (reconstructions per datasheet) ----------
body = trimesh.creation.box(extents=[9.0, 75.0, 6.5])
body.apply_translation([0.0, 0.0, 3.25])
slot = trimesh.creation.box(extents=[2.6, 59.6, 1.3])
slot.apply_translation([0.0, 0.0, 6.05])
fbody = trimesh.boolean.difference([body, slot], engine="manifold")
write_glb("pta6043_body.glb", [(fbody, "pta6043_body", M_DARK)])

cap_base = trimesh.creation.extrude_polygon(rounded_rect(14.0, 7.2, 1.4), height=7.8)
cap_top = trimesh.creation.extrude_polygon(rounded_rect(13.0, 6.2, 1.2), height=0.7)
cap_top.apply_translation([0.0, 0.0, 7.8])
cap = trimesh.boolean.union([cap_base, cap_top], engine="manifold")
line = trimesh.creation.box(extents=[9.0, 0.9, 0.35])
line.apply_translation([0.0, 0.0, 8.575])
lever = trimesh.creation.box(extents=[2.2, 4.2, 17.0])
lever.apply_translation([0.0, 0.0, -0.5])           # z -9.0 .. +8.0: входит в корпус (z=+6.5 от PCB) и в колпачок
write_glb("fader_cap_lever.glb", [(cap, "cap", M_DARK), (line, "pointer_line", M_IVORY), (lever, "lever", M_STEEL)])

# ---------- 4. 3.5 mm panel jack PJ398SM + hex nut (real) ----------
jack = load_step_mm(SRC / "PJ398SM_Hex_nut.step")
jack_src_tris = int(len(jack.faces))
write_glb("jack_pj398sm.glb", [(jack, "jack_pj398sm", M_STEEL)])

# ---------- 5. Kailh Choc v1 switch + hot-swap socket ----------
choc = load_step_mm(SRC / "SW_Kailh_Choc_V1.stp")
choc_src_tris = int(len(choc.faces))
choc = decimate(choc, 4200)
write_glb("choc_switch_v1.glb", [(choc, "choc_switch_v1", M_CHOC)])

sock = load_step_mm(SRC / "HS_CPG135001S30_Choc.step", scene_transforms=False)
sock_src_tris = int(len(sock.faces))
sock = decimate(sock, 3000)
write_glb("choc_hotswap_socket.glb", [(sock, "choc_hotswap_socket", M_BRASS)])

# ---------- stats ----------
def stats(fn):
    p = OUT / fn
    s = trimesh.load(p)
    geoms = list(s.geometry.values()) if isinstance(s, trimesh.Scene) else [s]
    m = trimesh.util.concatenate([g.copy() for g in geoms]) if len(geoms) > 1 else geoms[0]
    mats = []
    for g in geoms:
        mm = getattr(getattr(g, "visual", None), "material", None)
        if mm is not None and getattr(mm, "name", None):
            mats.append(mm.name)
    return {
        "file": fn,
        "bytes": p.stat().st_size,
        "sha256": sha256(p),
        "triangles": int(sum(len(g.faces) for g in geoms)),
        "bounds_mm": [[round(float(x), 2) for x in m.bounds[0]], [round(float(x), 2) for x in m.bounds[1]]],
        "materials": mats,
    }

files = ["ec11e_body.glb", "ec11e_knob.glb", "pta6043_body.glb", "fader_cap_lever.glb",
         "jack_pj398sm.glb", "choc_switch_v1.glb", "choc_hotswap_socket.glb"]
st = {f: stats(f) for f in files}

# ---------- manifest ----------
def raw(url): return url
def gh_shield(repo, commit, path, sha):
    return {"repository": f"https://github.com/{repo}", "path": path, "commit": commit,
            "url": f"{RAW}/{repo}/{commit}/{path}", "sha256": sha}

manifest = {
    "schema": "bukifon.real-parts/1",
    "task": "task-49",
    "step": "v0.72 / панель v0.4",
    "generator": "tools/fetch_real_parts.sh (cascadio/OpenCASCADE + trimesh; FreeCAD не используется)",
    "units": "mm (1 unit = 1 mm; GLB-координаты уже в мм, без масштабирования при загрузке в viewer)",
    "axes": "X вправо, Y вниз (координаты панели как в model.json/STL), Z вверх (к лицевой стороне панели)",
    "height_stack_mm": {
        "panel_stl_local_z": [60.0, 63.0],
        "panel_matrix_dz": -7.0,
        "panel_world_z": [53.0, 56.0],
        "panel_top_world_z": 56.0,
        "panel_thickness": 3.0,
        "panel_pcb_center_z": 40.2,
        "panel_pcb_top_z": 41.0,
        "encoder_origins_world_z": 41.0,
        "knob_base_world_z": 56.0,
        "jack_origin_world_z": 44.0,
        "note": "Панель в world = STL z 60..63 + panel_matrix dz=-7 → 53..56; PCB PANEL-2 z=40.2 (центр), верх ≈41.0."
    },
    "parts": {
        "ec11e_body": {
            "title": "Alps EC11E15244G1 — энкодер с кнопкой, вертикальный H20 (реальная CAD-модель)",
            "status": "real",
            "source": gh_shield("ebastler/marbastlib", MC, "3dmodels/ROT_EC11E.step",
                                "e08cc98625f0d48fd46121cd303cca94a85d344ad137d990f970cb76927af110"),
            "author": "marbastlib contributors (Ebastler / сообщество)",
            "license": {"spdx": "CERN-OHL-P-2.0", "name": "CERN Open Hardware Licence v2 — Permissive",
                        "file": "licenses/marbastlib-CERN-OHL-P-2.0.txt"},
            "source_triangles": ec11_src_tris,
            "dimensions_mm": {
                "body_xy": [14.95, 13.09], "z_range": [-3.65, 24.55],
                "body_z": [0.0, 6.5], "bushing_m7": {"od": 7.0, "z": [6.5, 12.5]},
                "shaft": {"od": 6.0, "z": [12.5, 24.55], "type": "D", "flat_at_plus_x_from_axis": 1.425},
                "pins_z": [-3.65, 0.0]
            },
            "origin": "центр оси вала (x=y=0); z=0 — плоскость установки на PCB (низ корпуса; пины уходят до z=-3.65)",
            "orientation": "+Z вверх вдоль вала; D-плоскость вала обращена в +X; пины вниз (-Z)",
            "placement_world": {"xyz": "[e.x, e.y, 41.0]", "z_formula": "panel_pcb_top (41.0)",
                                "shaft_top_world_z": 65.55},
            "normalization": f"ось вала в исходном STEP = ({ax:.3f}, {ay:.3f}, 0) мм (центр втулки M7); сдвинута в (0,0); масштаб 1:1 (м→мм ×1000); без поворотов",
            "notes": [
                "Втулка M7 в этой модели идёт z=6.5..12.5 от PCB; при стойке 12 мм от PCB (41.0) до панели (53.0) она входит в панель лишь на 0.5 мм и не выходит на лицевую сторону — гайка M7 не видна. Для физической сборки нужен либо подъём энкодера (origin z≈43.5..44.7, тогда втулка до 56..57.2 и гайка на панели, пины достают до PCB ≈41.0), либо пересмотр стойки/варианта H. Визуально вал всё равно скрыт ручкой.",
                "Ось вала вычислена автоматически по вершинам втулки (z 9.5..11.5), а не на глаз."
            ]
        },
        "ec11e_knob": {
            "title": "Ручка Ø18×15 мм для EC11 (реконструкция по спецификации, не реальная CAD-модель)",
            "status": "reconstructed",
            "source": None,
            "author": "Букифон (реконструкция; размеры: hardware/panel/coords-panel.csv «knob D18x15», спека v0.4, даташит EC11)",
            "license": {"spdx": "CC-BY-SA-4.0", "name": "Creative Commons Attribution-ShareAlike 4.0 (документация/артворк проекта)", "file": "../../../../../../LICENSE-CC-BY-SA-4.0"},
            "dimensions_mm": {"od": 18.0, "height": 15.0, "pointer_top_z": 15.25, "top_flat_od": 15.8, "grip": "30 насечек, глубина 0.22 мм",
                              "bore": "D-паз под вал Ø6: R3.08, плоскость +X на 1.50 от оси, глубина 11.6 мм", "pointer": "риска +Y, 2.0×5.6×0.45"},
            "origin": "центр основания ручки (x=y=0, z=0 — низ ручки, садится на лицевую поверхность панели); +Z вверх",
            "orientation": "D-паз обращён плоскостью в +X (совпадает с валом EC11 при rotation.z=0); риска-указатель — в +Y; вращение вокруг Z",
            "placement_world": {"xyz": "[e.x, e.y, 56.0]", "z_formula": "panel_top (56.0)", "top_world_z": 71.0, "pointer_top_world_z": 71.25},
            "notes": [
                "Точной открытой модели ручки Ø18×15 с явной лицензией не найдено (см. docs/118b): Thingiverse/MakerWorld/Creality требуют логина либо лицензия не подтверждена. Сделана аккуратная параметрическая реконструкция.",
                "Вал EC11 выступает над панелью на 65.55-56.0=9.55 мм; D-паз глубиной 11.6 мм полностью его скрывает (запас 2.05 мм).",
                "При вращении ручки в viewer (rotation.z) D-паз визуально не мешает; физически ручка садится на вал только при совпадении D-плоскостей."
            ]
        },
        "pta6043_body": {
            "title": "Bourns PTA6043-2015DPB103 — корпус фейдера 60 мм (реконструкция по даташиту Bourns PTA, не реальная CAD-модель)",
            "status": "reconstructed",
            "source": None,
            "author": "Букифон (реконструкция; размеры: Bourns PTA Series datasheet, https://www.bourns.com/docs/Product-Datasheets/pta.pdf)",
            "license": {"spdx": "CC-BY-SA-4.0", "name": "Creative Commons Attribution-ShareAlike 4.0 (документация/артворк проекта)", "file": "../../../../../../LICENSE-CC-BY-SA-4.0"},
            "dimensions_mm": {"body_xyz": [9.0, 75.0, 6.5], "travel": 60.0, "slot": [2.6, 59.6, 1.3], "model_attrs": "A=75, travel=60, slot=59±0.5 (даташит)"},
            "origin": "центр хода (slot center) x=y=0; z=0 — плоскость установки на PCB (низ корпуса); +Z вверх; ход вдоль Y",
            "orientation": "длина 75 мм и ход — вдоль Y (как slot_size_mm [2.5, 63.0] в spec); +Z вверх",
            "placement_world": {"xyz": "[f.x, f.y, 41.0]", "z_formula": "panel_pcb_top (41.0)", "top_world_z": 47.5},
            "source_note": "KiCad packages3D содержит footprint Potentiometer_Bourns_PTA6043_Single_Slide, но 3D-модели PTA6043 в библиотеке нет (проверены master и теги 8–11). Bourns/SnapEDA — только через логин.",
            "notes": ["Корпус модели 9.0×75.0×6.5 мм; в даташите PTAxx43 указаны A=75, B=71, C=62.8, D=65.2, E=73.5, travel 60, пропил 59±0.5 — геометрия соответствует габаритам, но это не заводской STEP."]
        },
        "fader_cap_lever": {
            "title": "Колпачок фейдера 14×7.2×8.5 + рычаг 15 мм (реконструкция; габариты колпачка как в текущем viewer)",
            "status": "reconstructed",
            "source": None,
            "author": "Букифон (реконструкция; колпачок — по текущему процедурному BoxGeometry(14, 7.2, 8.5) из viewer.js; рычаг — 15 мм по даташиту Bourns PTA, стиль DP)",
            "license": {"spdx": "CC-BY-SA-4.0", "name": "Creative Commons Attribution-ShareAlike 4.0 (документация/артворк проекта)", "file": "../../../../../../LICENSE-CC-BY-SA-4.0"},
            "dimensions_mm": {"cap_xyz": [14.0, 7.2, 8.5], "lever_xyz": [2.2, 4.2, 17.0], "lever_z": [-9.0, 8.0], "pointer_line": [9.0, 0.9, 0.35]},
            "origin": "центр низа колпачка (x=y=0, z=0 — низ колпачка на лицевой поверхности панели); +Z вверх; рычаг выступает вниз до z=-9.0",
            "orientation": "риска-указатель поперёк X (9 мм), ход/рычаг вдоль Y; D-профиль не требуется",
            "placement_world": {"xyz": "[f.x, f.y ± offset, 56.0]", "z_formula": "panel_top (56.0)", "offset_note": "в текущем viewer колпачки смещены на ±8 мм по Y (i?+8:-8); рычаг вниз до z=47.0 входит в корпус (верх корпуса 47.5)"},
            "notes": ["Раздельные body и cap+lever позволяют двигать колпачок по ходу; при смещении ±8 мм рычаг остаётся внутри корпуса (корпус 75 мм, пропил 59.6 мм).", "Корпус и колпачок — две отдельные GLB; при желании можно объединить в сцену."]
        },
        "jack_pj398sm": {
            "title": "3.5 мм панельный джек QingPu WQP-PJ398SM с шестигранной гайкой (реальная CAD-модель)",
            "status": "real",
            "source": gh_shield("clacktronics/AudioJacks", CC, "AudioJacks.3dshapes/PJ398SM_Hex_nut.step",
                                "1f857762293334931aeb253913b7adb60a23cc5ae3c4e8839a8fdd689bfcd51e"),
            "author": "Clacktronics / Barwise (AudioJacks), © 2021",
            "license": {"spdx": "MIT", "name": "MIT License", "file": "licenses/clacktronics-AudioJacks-MIT.txt"},
            "source_triangles": jack_src_tris,
            "dimensions_mm": {"xy": [9.0, 12.73], "z_range": [-3.55, 15.5], "body_z": [0.0, 10.0], "contacts_z": [-3.55, 8.0], "bushing_od": 6.0,
                              "bushing_z": [9.5, 15.5], "hex_nut_z": [12.0, 14.0], "hex_nut_across_flats": 7.8, "hex_nut_across_corners": 9.0},
            "origin": "центр оси гнезда (x=y=0); z=0 — низ корпуса (сторона PCB); +Z вверх (к лицевой панели)",
            "orientation": "+Z вдоль оси гнезда; шестигранная гайка z=12..14; отверстие под штекер сверху (z=15.5)",
            "placement_world": {"xyz": "[j.x, j.y, 44.0]", "z_formula": "44.0 = panel_top(56.0) - 12.0 (низ гайки на панели); корпус 44..54, гайка world 56..58, гнездо до 59.5; контакты уходят до 40.45 (в PCB top 41.0)",
                                 "alternative_z": 41.0},
            "notes": [
                "ВАЖНО: BOM (hardware/panel2/BOM-panel2.csv) указывает «Rean NYS230 / NJ3FP6C (3.5 мм, панельный)», но обе детали — 6.35 мм (1/4\"), а не 3.5 мм. Спека панели: отверстие Ø6.0, гайка Ø8.0 — это соответствует 3.5-мм панельному джеку с M6-втулкой (QingPu PJ398SM / Thonkiconn). Рекомендуется исправить BOM/название, а не модель.",
                "Гайка модели: 7.8 мм по граням (9.0 по углам) — совпадает со спекой outer_nut_diameter_mm=8.0; втулка Ø6.0 — с panel_hole_diameter_mm=6.0.",
                "Модель содержит корпус, втулку/отверстие, контакты и гайку; origin и ориентация — как в KiCad-модели Clacktronics."
            ]
        },
        "choc_switch_v1": {
            "title": "Kailh Choc v1 (CPG1350) — низкопрофильный свитч (реальная CAD-модель)",
            "status": "real",
            "source": gh_shield("kiswitch/kiswitch", KC, "library/3dmodels/3d-library.3dshapes/SW_Kailh_Choc_V1.stp",
                                "669d72c083f226e1f9ee9e9dc8424c18e9641984223ba5422a1235d773a6a9a8"),
            "author": "kiswitch / keyswitch-kicad-library contributors (perigoso и др.)",
            "license": {"spdx": "MIT OR CC-BY-SA-4.0", "name": "Двойная лицензия MIT и CC-BY-SA 4.0 (README репозитория)",
                        "files": ["licenses/kiswitch-LICENSE-MIT.txt", "licenses/kiswitch-LICENSE-CC-BY-SA-4.0.txt"]},
            "source_triangles": choc_src_tris,
            "dimensions_mm": {"xy": [15.0, 15.0], "z_range": [-2.95, 8.05], "note": "корпус/шток над PCB до +8.05; пины до -2.95"},
            "origin": "центр свитча (x=y=0); z=0 — плоскость установки на PCB (верх платы); +Z вверх (шток)",
            "orientation": "+Z вверх; квадрат 15×15 по XY; шток Choc v1",
            "placement_world": {"xyz": "[k.x, k.y, 41.0] (на PANEL-2 PCB)", "z_formula": "panel_pcb_top (41.0)",
                                "stem_top_world_z": 49.05,
                                "viewer_note": "В текущем viewer колпачки keycap_v17.stl стоят на панели (world z≈56.06). Свитч на PCB (41.0) окажется под панелью (53..56) и не достанет до колпачка — визуально сверху его закрывает колпачок. Для «взрыв-вида»/нижнего ракурса — ставить на 41.0; для стыковки со штоком колпачка — см. рекомендации в docs/118b."},
            "notes": ["Для 42 экземпляров модель децимирована с %d до %d треугольников (визуально без потерь на масштабе панели)." % (choc_src_tris, st["choc_switch_v1.glb"]["triangles"])]
        },
        "choc_hotswap_socket": {
            "title": "Kailh Choc hot-swap гнездо CPG135001S30 (реальная CAD-модель, опционально)",
            "status": "real",
            "source": gh_shield("ebastler/marbastlib", MC, "3dmodels/HS_CPG135001S30_Choc.step",
                                "8c0f065c9a1ffc0efdfff52c517ef3142ffbc9f08e5ed23f0d4d7fc12ccca845"),
            "author": "marbastlib contributors (Ebastler / сообщество)",
            "license": {"spdx": "CERN-OHL-P-2.0", "name": "CERN Open Hardware Licence v2 — Permissive",
                        "file": "licenses/marbastlib-CERN-OHL-P-2.0.txt"},
            "source_triangles": sock_src_tris,
            "dimensions_mm": {"xy": [14.05, 3.69], "z_range": [-2.3, 4.55], "socket_x": [-12.3, -2.7], "pins_x": [-2.8, 1.75]},
            "origin": "origin исходной модели = центр свитча (x=y=0), z=0 — верх PCB; гнездо смещено в -X (x -12.3..-2.7), контакты x -2.8..1.75. Сборные трансформации STEP проигнорированы (в исходнике pin:1/pin:2 имеют битые смещения).",
            "orientation": "+Z вверх; гнездо сбоку от свитча, контакты вниз/в плате",
            "placement_world": {"xyz": "[k.x, k.y, 41.0]", "z_formula": "panel_pcb_top (41.0)"},
            "notes": ["Необязательный ассет для нижнего ракурса/взрыв-вида; при виде сверху скрыт платой и колпачком."]
        }
    },
    "existing_assets": {
        "keycap": {"file": "../../keycap_v17.stl", "note": "уже в репозитории; bounds z -0.01..5.5, xy 17.6×16.4; в viewer ставится в (k.x,k.y,63.06 local) = world 56.06", "used_for": "42 клавиши; отдельный GLB не требуется"}
    },
    "integration": {
        "encoders_16": {"asset_body": "ec11e_body.glb", "asset_knob": "ec11e_knob.glb",
                        "body_position": [0, 0, 41.0], "knob_position": [0, 0, 56.0],
                        "position_note": "x,y — из model.json encoders (16 шт.); body z=41.0 (PCB top), knob z=56.0 (panel top)",
                        "rotation": "body: rotation.z = 0 (D-плоскость в +X); knob: rotation.z = указатель значения (как сейчас (i*47%360-180)° или по значению), D-паз в модели тоже +X",
                        "world_z_ranges": {"body_pins": [37.35, 41.0], "body": [41.0, 47.5], "bushing": [47.5, 53.5], "shaft": [53.5, 65.55], "knob": [56.0, 71.0]},
                        "scale": 1.0,
                        "note": "Ручка Ø18×15 по спеке; текущий процедурный цилиндр в viewer был Ø14… и ~7.4 мм высотой — при замене ручки на реальную Ø18×15 верх станет 71.0 (было ~70.4). Светящиеся кольца ведёт lead отдельно."},
        "faders_2": {"asset_body": "pta6043_body.glb", "asset_cap": "fader_cap_lever.glb",
                     "body_position": [0, 0, 41.0], "cap_position": [0, 0, 56.0],
                     "position_note": "x,y — из model.json faders (2 шт.); для F1/F2 сейчас в viewer колпачок смещён по Y на -8/+8 мм — это смещение применить к cap_position (y+offset), корпус оставить в f.y",
                     "rotation": "0; ход вдоль Y (как slot_size_mm [2.5, 63.0])", "scale": 1.0,
                     "world_z_ranges": {"body": [41.0, 47.5], "lever": [47.0, 64.0], "cap": [56.0, 64.5], "panel_slot": [53.0, 56.0]}},
        "jacks_10": {"asset": "jack_pj398sm.glb", "position": [0, 0, 44.0],
                     "position_note": "x,y — из model.json jacks (10 шт.); z=44.0, чтобы низ гайки (z+12) лёг на панель (56.0); альтернатива z=41.0 (корпус на PCB, гайка утоплена за панелью — не рекомендуется)",
                     "rotation": "0 (ось +Z, гайка на панели)", "scale": 1.0,
                     "world_z_ranges": {"body": [44.0, 54.0], "bushing": [53.5, 59.5], "nut": [56.0, 58.0]}},
        "keys_42": {"asset_switch": "choc_switch_v1.glb", "asset_socket": "choc_hotswap_socket.glb", "asset_keycap_existing": "../../keycap_v17.stl",
                    "switch_position": [0, 0, 41.0], "keycap_position": [0, 0, 56.06],
                    "position_note": "x,y — из model.json keys (42 шт.); rotation.z = k.a (как сейчас для колпачка). Свитч и гнездо — опционально (при виде сверху скрыты панелью/колпачком). Текущая геометрия viewer: колпачок на панели (56.06), свитч на PCB (41.0) — между штоком (49.05) и колпачком зазор; см. docs/118b §«Стек высот».",
                    "rotation": "свитч: k.a (по клавише); колпачок: k.a", "scale": 1.0},
        "materials_hint": {
            "knob/encoder": "тёмный анодированный металл (baseColor #121417, metalness 0.8, roughness 0.32); риска — слоновая кость #EBE3D1",
            "jack/lever": "сатинированная сталь (metalness 0.95, roughness 0.3)",
            "fader cap/choc": "графит/чёрный пластик; хотсвоп-гнездо — золото контактов",
            "note": "Материалы уже зашиты в GLB (PBRMaterial); при загрузке через GLTFLoader они подхватятся; можно переопределить в viewer."
        },
        "loader_note": "GLB рассчитаны на THREE.GLTFLoader (в текущем viewer STLLoader); координаты в мм, без масштаба; +Z вверх; origin/ориентации — в parts[*].origin/orientation."
    },
    "files": st,
    "total_bytes": int(sum(x["bytes"] for x in st.values())),
    "sources_license_notes": "Реальные модели: marbastlib (CERN-OHL-P-2.0), kiswitch (MIT OR CC-BY-SA-4.0), clacktronics/AudioJacks (MIT). Реконструкции: CC-BY-SA-4.0 (проект). При включении в релиз обновить NOTICE/README (вне зоны task-49)."
}

prev = OUT / "preview_controls.jpg"
if prev.exists():
    manifest["preview"] = {
        "file": "preview_controls.jpg",
        "bytes": prev.stat().st_size,
        "sha256": sha256(prev),
        "note": "Контрольный рендер сборки (Blender 5.1, headless, локально, 1500×1000 JPEG q85): 16 энкодеров+ручек, 2 фейдера, 10 джеков, 42 колпачка; панель STL с panel_matrix dz=-7. Не входит в рантайм viewer; используется как проверка origin/ориентации."
    }

(OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("Готово. Файлы:")
for f in files:
    s = st[f]
    print("  %-28s %7d B  %5d tris  bounds %s  sha256 %s" % (f, s["bytes"], s["triangles"], s["bounds_mm"], s["sha256"][:12]))
print("  manifest.json: %d B; всего GLB: %.2f МБ" % ((OUT / "manifest.json").stat().st_size, manifest["total_bytes"] / 1048576.0))
PYEOF

echo "Готово: $OUT (GLB + manifest.json + licenses/)"
