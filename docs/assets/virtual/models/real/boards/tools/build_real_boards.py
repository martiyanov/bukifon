#!/usr/bin/env python3
"""Сборка 10 «реальных» 3D-моделей модульных плат Букифона (task-48).

Что реально, что реконструировано — см. docs/118a-real-board-models.md и manifest.json.

Пайплайн (всё локально, без FreeCAD/Blender):
  1. Lapka-42: реальный Edge.Cuts + реальные позиции 42 свитчей/42 диодов/2 MCU/2 кнопок/2 батарей
     из KiCad-проекта (braindefender/lapka-42, KiCad/Lapka42.kicad_pcb). Контур берётся из
     docs/assets/virtual/model.json → keyboardOutlines (он же Edge.Cuts, сверен: 0.005 мм).
  2. CORE-2 rev1 / PWR-2 rev1: реальные `.kicad_pcb` проекта (hardware/*/rev1) — в них реальные
     футпринты по BOM; в копии PCB инъектируются 3D-модели из KiCad 10.0.4 (kicad-packages3D) и
     экспортируются `kicad-cli pcb export glb` вместе с платой.
  3. PANEL-2 rev1 (левая/правая): из тех же PCB берутся реальные 3D-модели джеков CUI,
     IDC-16/26/6, Hirose FH12-40S, SOD-323 (через kicad-cli, киты по component-filter).
  4. Остальное, чего нет в KiCad 3D-библиотеке (Kailh Choc V1 + hot-swap, EC11, PTA6043,
     WS2812B-2020, ICS-43434, ESP32-P4/C6-модули, nice!nano, батарея 401230), реконструировано
     примитивами по даташитным габаритам — честно помечено в manifest.json.

Координаты: миллиметры, мировые координаты model.json (X вправо 0…380, Y 0…210, Z вверх;
центр платы = modules[i].z, верх = z+0.8, низ = z−0.8). Origin = (0,0,0) model.json.
GLB записывается с вершинами в мм (осознанное отступление от glTF-метров, чтобы совпадать с viewer).

Запуск: python build_real_boards.py --lapka /path/to/lapka-42 [--skip-kicad]
"""
import argparse
import glob
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

import numpy as np
import trimesh
from shapely.geometry import Point, Polygon
from trimesh.creation import box, cylinder, extrude_polygon
from trimesh.transformations import rotation_matrix

# ----------------------------------------------------------------------------- colours (linear-ish sRGB 0..255)
C_PCB = (24, 74, 52)        # FR4 / зелёная маска
C_PCB_DARK = (18, 48, 36)
C_PLASTIC = (26, 27, 30)    # корпуса свитчей/энкодеров/IC
C_PLASTIC_GREY = (72, 76, 82)
C_METAL = (185, 190, 198)   # экраны, USB-C, валы, pins
C_WHITE = (222, 219, 208)   # IDC/FFC/разъёмы
C_BLACK = (22, 22, 24)      # джеки
C_GOLD = (198, 160, 66)
C_LED = (236, 240, 245)
C_BATT = (54, 60, 72)
C_LEVER = (30, 31, 35)

# ----------------------------------------------------------------------------- generic helpers


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def blocks(s, key):
    """Вырезать сбалансированные S-выражения, начинающиеся с key."""
    out = []
    i = 0
    while True:
        i = s.find(key, i)
        if i < 0:
            break
        depth = 0
        j = i
        while j < len(s):
            if s[j] == "(":
                depth += 1
            elif s[j] == ")":
                depth -= 1
                if depth == 0:
                    break
            j += 1
        out.append(s[i:j + 1])
        i = j + 1
    return out


def parse_footprints(pcb_path):
    """Список футпринтов: ref, fp, x, y, rot, layer."""
    s = open(pcb_path, encoding="utf-8").read()
    res = []
    for b in blocks(s, "(footprint "):
        nm = re.match(r'\(footprint "([^"]+)"', b)
        rm = re.search(r'\(property "Reference" "([^"]+)"', b)
        # (at ...) футпринта — первое в блоке (у PWR-2 rev1 компактный формат в одну строку)
        am = re.search(r"\(at ([\d.\-]+) ([\d.\-]+)(?: ([\d.\-]+))?\)", b)
        lm = re.search(r'\(layer "([^"]+)"\)', b)
        if not (nm and rm and am):
            continue
        res.append(dict(ref=rm.group(1), fp=nm.group(1), x=float(am.group(1)), y=float(am.group(2)),
                        rot=float(am.group(3) or 0), layer=lm.group(1) if lm else ""))
    return res


def set_color(mesh, rgb):
    mesh.visual = trimesh.visual.ColorVisuals(
        mesh, face_colors=np.tile(np.array([*rgb, 255], dtype=np.uint8), (len(mesh.faces), 1)))
    return mesh


def merge_items(items):
    """items: [(mesh, rgb)] → один Trimesh с vertex colors (без scipy: не используем face→vertex)."""
    Vs, Fs, Cs = [], [], []
    off = 0
    for m, c in items:
        if m is None or len(m.faces) == 0:
            continue
        V = np.asarray(m.vertices, dtype=np.float64)
        Vs.append(V)
        Fs.append(np.asarray(m.faces, dtype=np.int64) + off)
        Cs.append(np.tile(np.array([*c, 255], dtype=np.uint8), (len(V), 1)))
        off += len(V)
    mesh = trimesh.Trimesh(vertices=np.vstack(Vs), faces=np.vstack(Fs), process=False)
    mesh.visual = trimesh.visual.ColorVisuals(mesh, vertex_colors=np.vstack(Cs))
    return mesh


def export_glb(mesh, path, geom_name="board"):
    sc = trimesh.Scene()
    sc.add_geometry(mesh, node_name=geom_name, geom_name=geom_name)
    sc.export(path, file_type="glb")


def B(sx, sy, sz, cx=0.0, cy=0.0, z0=0.0):
    m = box(extents=[sx, sy, sz], center=[0, 0, 0])
    m.apply_translation([cx, cy, z0 + sz / 2.0])
    return m


def C(radius, height, x=0.0, y=0.0, z0=0.0, sections=20):
    m = cylinder(radius=radius, height=height, sections=sections)
    m.apply_translation([x, y, z0 + height / 2.0])
    return m


def put(mesh, x, y, z_top, rot=0.0, flip=False):
    """Поставить локальный меш (Z от 0 вверх) в мировую точку; flip=True — на нижнюю сторону."""
    m = mesh.copy()
    if flip:
        m.apply_transform(np.diag([1.0, -1.0, -1.0, 1.0]))
    if rot:
        m.apply_transform(rotation_matrix(math.radians(rot), [0, 0, 1]))
    m.apply_translation([x, y, z_top])
    return m


def rounded_rect_poly(x, y, w, h, r=2.0):
    pts = []
    for cx, cy, a0 in ((x + w - r, y + r, -90), (x + w - r, y + h - r, 0),
                       (x + r, y + h - r, 90), (x + r, y + r, 180)):
        for k in range(7):
            a = math.radians(a0 + k * 15)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return Polygon(pts)


def rounded_rect_with_holes(x, y, w, h, r, holes, hole_r=1.6):
    """Прямоугольник со скруглениями и круглыми отверстиями (NPTH), координаты мира."""
    poly = rounded_rect_poly(x, y, w, h, r)
    for hx, hy in holes:
        poly = poly.difference(Point(hx, hy).buffer(hole_r, resolution=20))
    return poly


# ----------------------------------------------------------------------------- component models (reconstructed)
# Все локальные меши: X вправо, Y = мировой Y, Z вверх от верха платы (z=0).

def m_choc_switch():
    parts = [
        (B(13.8, 13.8, 3.5), C_PLASTIC),                 # корпус Kailh Choc V1 (13.8×13.8×3.5)
        (B(11.6, 11.6, 0.5, z0=3.5), C_PLASTIC_GREY),    # верхняя крышка
        (B(4.0, 2.4, 2.4, z0=4.0), C_PLASTIC),           # шток (4×2.4, выступает ~2.4)
        (C(1.0, 1.2, z0=6.4, sections=10), C_PLASTIC_GREY),  # центральный штифт
    ]
    return parts


def m_hotswap_socket():
    return [(B(9.8, 6.4, 3.2, z0=0.0), C_PLASTIC),
            (B(7.0, 2.6, 0.6, z0=3.2), C_GOLD)]


def m_ec11():
    return [
        (B(12.0, 12.0, 6.5), C_PLASTIC),                 # корпус EC11 12×12×6.5
        (C(3.5, 2.0, z0=6.5, sections=16), C_METAL),     # втулка
        (C(3.0, 13.0, z0=8.5, sections=16), C_METAL),    # вал Ø6 (H20mm: верх ~21.5)
        (B(4.0, 2.0, 0.8, cx=6.5, cy=-3.5, z0=0.2), C_METAL),
        (B(4.0, 2.0, 0.8, cx=6.5, cy=3.5, z0=0.2), C_METAL),
    ]


def m_ws2812_2020():
    return [(B(2.0, 2.0, 0.8), C_LED), (C(0.8, 0.35, z0=0.8, sections=12), C_LED)]


def m_pta6043(lever_y=0.0):
    """Bourns PTA6043, 60 мм ход: корпус 16×75 (spec rear_envelope), ползунок 5.5×9."""
    parts = [
        (B(16.0, 75.0, 7.0), C_PLASTIC),                    # корпус
        (B(13.0, 3.0, 0.4, z0=7.0), C_PLASTIC_GREY),       # направляющая
        (B(5.5, 9.0, 10.0, cy=lever_y, z0=7.0), C_LEVER),  # ползунок
        (B(6.5, 4.0, 0.8, cy=lever_y, z0=17.0), C_PLASTIC),
    ]
    return parts


def m_ics43434():
    return [
        (B(3.5, 2.65, 0.95), C_METAL),
        (B(3.1, 2.25, 0.25, z0=0.95), C_PLASTIC_GREY),
        (C(0.45, 0.12, z0=0.95, sections=10), C_GOLD),   # акустический порт
    ]


def m_nice_nano():
    """nice!nano v2 (Pro Micro, nRF52840), MID-MOUNT: PCB утоплен в вырез на 1.6 мм,
    поэтому над верхом платы-носителя выступают только компоненты: max +3.2 мм (USB-C)."""
    parts = [
        (B(18.0, 33.0, 1.6, z0=-1.6), C_PCB_DARK),
        (B(9.0, 7.5, 3.2, cy=-14.5, z0=0.0), C_METAL),          # USB-C → верх +3.2
        (B(8.0, 10.0, 2.4, cy=-2.0, z0=0.0), C_METAL),          # экран nRF52840 → +2.4
        (B(4.5, 3.5, 1.6, cx=5.5, cy=10.5, z0=0.0), C_PLASTIC),  # кнопка reset → +1.6
        (B(6.0, 3.0, 2.0, cy=14.0, z0=0.0), C_WHITE),            # JST LiPo → +2.0
    ]
    return parts


def m_battery_401230():
    # 401230 = 4.0 мм (толщина) × 12 мм × 30 мм
    return [(B(30.0, 12.0, 4.0), C_BATT), (B(28.5, 10.5, 0.3, z0=4.0), C_METAL)]


def m_reset_5x5():
    return [(B(5.0, 5.0, 2.0), C_PLASTIC), (C(1.6, 0.9, z0=2.0, sections=12), C_PLASTIC_GREY),
            (B(6.2, 2.2, 0.3, z0=0.0), C_METAL)]


def m_esp32_p4_module():
    """ESP32-P4: физический модуль TBD (BOM: «module TBD», 2×32 адаптер) — реконструкция слота."""
    return [
        (B(32.0, 25.0, 1.6), C_PCB_DARK),
        (B(20.0, 17.0, 2.6, cy=-1.0, z0=1.6), C_METAL),
        (B(10.0, 3.0, 2.0, cy=9.5, z0=1.6), C_WHITE),          # антенна/разъём
    ]


def m_esp32_c6_mini():
    """ESP32-C6-MINI-1: 13.2×16.6×2.4 (даташит Espressif) — реконструкция."""
    return [
        (B(13.2, 16.6, 1.2), C_PCB_DARK),
        (B(10.0, 11.5, 1.8, cy=-1.5, z0=1.2), C_METAL),
        (B(9.0, 3.0, 1.2, cy=6.0, z0=1.2), C_WHITE),
    ]


def step_to_mesh(step_path, glb_cache, face_count=None):
    """STEP→GLB через cascadio (без FreeCAD), затем trimesh; мм, origin как в STEP."""
    import cascadio
    cascadio.step_to_glb(step_path, glb_cache)
    sc = trimesh.load(glb_cache, process=False)
    flat = sc.graph.to_flattened()
    ms = []
    for k, v in flat.items():
        if v.get("geometry"):
            g = sc.geometry[v["geometry"]].copy()
            g.apply_transform(np.array(v["transform"], dtype=float))
            ms.append(g)
    m = trimesh.util.concatenate(ms)
    m.apply_scale(1000.0)  # cascadio пишет метры → мм
    if face_count and len(m.faces) > face_count:
        try:
            m = m.simplify_quadric_decimation(face_count=face_count)
        except Exception as e:  # noqa: BLE001
            print("WARN: simplify не сработал (%s), оставляю %d tris" % (e, len(m.faces)))
    return m


def load_choc_models(kiswitch_dir, cache_dir, switch_tris=1700, hotswap_tris=950):
    """Реальные STEP Kailh Choc V1 + hot-swap (KiSwitch: CC-BY-SA 4.0 + MIT exception).

    Origin = верх платы (Z вверх). Возвращает dict или None, если исходников нет."""
    base = os.path.join(kiswitch_dir, "library/3dmodels/3d-library.3dshapes")
    fs = os.path.join(base, "SW_Kailh_Choc_V1.stp")
    fh = os.path.join(base, "SW_Hotswap_Kailh_Choc_V1.stp")
    if not (os.path.exists(fs) and os.path.exists(fh)):
        return None
    try:
        sw = step_to_mesh(fs, os.path.join(cache_dir, "choc_switch.glb"), switch_tris)
        hs = step_to_mesh(fh, os.path.join(cache_dir, "choc_hotswap.glb"), hotswap_tris)
    except Exception as e:  # noqa: BLE001
        print("WARN: KiSwitch STEP не загрузился (%s) — fallback на примитивы" % e)
        return None
    return dict(switch=[(sw, C_PLASTIC)], hotswap=[(hs, C_PLASTIC)])


def load_ec11(parts_dir):
    """Alps EC11E (реальная CAD-модель marbastlib ROT_EC11E.step → parts/ec11e_body.glb).

    Origin: ось вала (x=y=0), z=0 — верх платы; втулка 6.5..12.5, вал до 24.55, пины до −3.65.
    Разделяем по цвету: корпус (z 0..6.5) — чёрный, вал/втулка/пины — металл."""
    f = os.path.join(parts_dir, "ec11e_body.glb")
    if not os.path.exists(f):
        return None
    sc = trimesh.load(f, process=False)
    if hasattr(sc, "geometry"):
        flat = sc.graph.to_flattened() if hasattr(sc, "graph") else None
        meshes = []
        if flat:
            for k, v in flat.items():
                if v.get("geometry"):
                    g = sc.geometry[v["geometry"]].copy()
                    g.apply_transform(np.array(v["transform"], dtype=float))
                    meshes.append(g)
        if not meshes:
            meshes = [g.copy() for g in sc.geometry.values()]
        m = trimesh.util.concatenate(meshes)
    else:
        m = sc.copy()
    zc = m.triangles_center[:, 2]
    body = m.submesh([np.where((zc >= -0.05) & (zc <= 6.55))[0]], append=True)
    metal = m.submesh([np.where((zc < -0.05) | (zc > 6.55))[0]], append=True)
    return [(body, C_PLASTIC), (metal, C_METAL)]


# ----------------------------------------------------------------------------- kit export (kicad-cli)

def kicad_inject(src, dst, models_dir, footprints_dir, min_models=("J", "U", "SW", "Q", "BT", "L", "A", "P", "F", "FB", "TB", "D")):
    """Скопировать PCB и добавить (model ...) из официальных KiCad-футпринтов, где 3D-модель есть."""
    idx = {}
    for f in glob.glob(os.path.join(footprints_dir, "*", "*.kicad_mod")):
        idx[os.path.basename(f)[:-10]] = f
    alt = {
        "USB_C_Receptacle_HRO_TYPE-C-31-M-12": "Connector_USB.3dshapes/USB_C_Receptacle_GCT_USB4085.step",
        "Jack_3.5mm_CUI_SJ1-3535NG_Horizontal": "Connector_Audio.3dshapes/Jack_3.5mm_CUI_SJ1-3523N_Horizontal.step",
        "IDC-Header_2x13_P2.54mm_Latch12.0mm_Vertical": "Connector_IDC.3dshapes/IDC-Header_2x13_P2.54mm_Vertical.step",
        "IDC-Header_2x08_P2.54mm_Latch6.5mm_Vertical": "Connector_IDC.3dshapes/IDC-Header_2x08_P2.54mm_Vertical.step",
    }

    def model_block(fpname):
        f = idx.get(fpname)
        if f:
            t = open(f, encoding="utf-8", errors="ignore").read()
            m = re.search(r'\(model "([^"]+)"', t)
            if m and "3DMODEL_DIR}/" in m.group(1):
                rel = m.group(1).split("3DMODEL_DIR}/")[-1]
                if os.path.exists(os.path.join(models_dir, rel)):
                    i = t.find("(model ")
                    depth = 0
                    j = i
                    while j < len(t):
                        if t[j] == "(":
                            depth += 1
                        elif t[j] == ")":
                            depth -= 1
                            if depth == 0:
                                break
                        j += 1
                    return t[i:j + 1]
        rel = alt.get(fpname)
        if rel and os.path.exists(os.path.join(models_dir, rel)):
            return ('(model "${KICAD10_3DMODEL_DIR}/%s"\n\t\t\t(offset (xyz 0 0 0))\n\t\t\t(scale (xyz 1 1 1))\n'
                    '\t\t\t(rotate (xyz 0 0 0))\n\t\t)' % rel)
        return None

    s = open(src, encoding="utf-8").read()
    out, last, i = [], 0, 0
    kept = {}
    while True:
        i = s.find("(footprint ", i)
        if i < 0:
            break
        depth = 0
        j = i
        while j < len(s):
            if s[j] == "(":
                depth += 1
            elif s[j] == ")":
                depth -= 1
                if depth == 0:
                    break
            j += 1
        blk = s[i:j + 1]
        nm = re.match(r'\(footprint "([^"]+)"', blk).group(1)
        rm = re.search(r'\(property "Reference" "([^"]+)"', blk)
        ref = rm.group(1) if rm else "?"
        if ref.startswith(min_models):
            mb = model_block(nm)
            if mb:
                blk = blk[:-1] + "\n\t\t" + mb + "\n\t)"
                kept[ref] = nm
        out.append(s[last:i])
        out.append(blk)
        last = j + 1
        i = j + 1
    out.append(s[last:])
    open(dst, "w", encoding="utf-8").write("".join(out))
    return kept


def kicad_glb(kicad_cli, pcb, out_glb, models_dir, comp_filter=None):
    cmd = [kicad_cli, "pcb", "export", "glb", "--output", out_glb,
           "--define-var", "KICAD10_3DMODEL_DIR=" + models_dir]
    if comp_filter:
        cmd += ["--component-filter", comp_filter]
    cmd.append(pcb)
    r = subprocess.run(cmd, capture_output=True, text=True)
    if not os.path.exists(out_glb):
        raise RuntimeError("kicad-cli не создал %s:\n%s\n%s" % (out_glb, r.stdout[-800:], r.stderr[-800:]))
    return r


def load_glb_nodes(path, skip_prefix=None):
    sc = trimesh.load(path, process=False)
    flat = sc.graph.to_flattened()
    nodes = []
    for k, v in flat.items():
        gn = v.get("geometry")
        if not gn:
            continue
        if skip_prefix and gn.startswith(skip_prefix):
            continue
        nodes.append((gn, np.array(v["transform"], dtype=float), sc.geometry[gn]))
    return nodes


def color_for_kit(name):
    n = name.lower()
    if "pcb" in n and ("_pcb" in n or n.endswith("pcb")):
        return C_PCB
    if "jack" in n:
        return C_BLACK
    if "idc" in n or "pinheader" in n or "hirose" in n or "connector" in n or "barrel" in n or "terminal" in n:
        return C_WHITE
    if "usb" in n or "microsd" in n or "card" in n:
        return C_METAL
    if "battery" in n:
        return C_BATT
    if "sod" in n or "sma" in n or "diode" in n:
        return C_PLASTIC
    if "cp_elec" in n or "inductor" in n or "l_bourns" in n or "l_" in n:
        return C_PLASTIC_GREY
    if "fuse" in n:
        return C_PLASTIC_GREY
    if any(k in n for k in ("soic", "tssop", "dip", "qfn", "sot", "msop", "tdfn", "dfn", "to-92", "sw_push")):
        return C_PLASTIC
    return (110, 114, 120)


def kit_world_mesh(nodes, M, skip_prefix=None):
    """Испечь все узлы GLB в мировые координаты (матрица M: GLB→мир, мм)."""
    items = []
    for gn, T, g in nodes:
        if skip_prefix and gn.startswith(skip_prefix):
            continue
        m = g.copy()
        m.apply_transform(M @ T)
        items.append((m, color_for_kit(gn)))
    return items


# ----------------------------------------------------------------------------- Lapka-42 transform

def lapka_reference(lapka_pcb, model_json):
    """Вернуть dict: side→(R,t) мировое преобразование Lapka PCB→мир, и 'pcb' (список футпринтов)."""
    fps = parse_footprints(lapka_pcb)
    keys = model_json["keys"]
    out = {}
    for side, sheet in (("L", "/Lapka42_Left/"), ("R", "/Lapka42_Right/")):
        W = np.array([[k["x"], k["y"]] for k in keys if k["id"].startswith(side)])
        # sheetname есть только у части блоков — берём по фактическому вхождению
        s = open(lapka_pcb, encoding="utf-8").read()
        P = []
        for b in blocks(s, "(footprint "):
            if not b.startswith('(footprint "switches:SW_Choc'):
                continue
            if sheet not in b:
                continue
            am = re.search(r"\n\t\t\(at ([\d.\-]+) ([\d.\-]+)", b)
            P.append([float(am.group(1)), float(am.group(2))])
        P = np.array(P)
        best = None
        for deg in np.arange(-180, 180, 0.25):
            th = math.radians(deg)
            R = np.array([[math.cos(th), -math.sin(th)], [math.sin(th), math.cos(th)]])
            Q = (P - P.mean(0)) @ R.T + W.mean(0)
            d = ((Q[:, None, :] - W[None, :, :]) ** 2).sum(-1)
            cost = np.sqrt(d.min(1)).mean()
            if best is None or cost < best[0]:
                best = (cost, deg)
        deg = best[1]
        th = math.radians(deg)
        R0 = np.array([[math.cos(th), -math.sin(th)], [math.sin(th), math.cos(th)]])
        Q = (P - P.mean(0)) @ R0.T + W.mean(0)
        match = ((Q[:, None, :] - W[None, :, :]) ** 2).sum(-1).argmin(1)
        Pm, Wm = P, W[match]
        cp, cw = Pm.mean(0), Wm.mean(0)
        H = (Pm - cp).T @ (Wm - cw)
        U, S, Vt = np.linalg.svd(H)
        R = Vt.T @ U.T
        if np.linalg.det(R) < 0:
            Vt[-1] *= -1
            R = Vt.T @ U.T
        t = cw - R @ cp
        err = np.sqrt(((Pm @ R.T + t - Wm) ** 2).sum(1))
        out[side] = dict(R=R, t=t, deg=deg, err_mean=float(err.mean()), err_max=float(err.max()),
                         matched=len(set(match.tolist())))
    return {"xf": out, "fps": fps}


def apply_xf(xf, x, y):
    p = xf["R"] @ np.array([x, y], dtype=float) + xf["t"]
    return float(p[0]), float(p[1])


# ----------------------------------------------------------------------------- main build

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default=os.getcwd())
    ap.add_argument("--lapka", default="/tmp/lapka-42")
    ap.add_argument("--out", default="docs/assets/virtual/models/real/boards")
    ap.add_argument("--work", default="/tmp/bukifon-real-boards-work")
    ap.add_argument("--kicad-cli", default="/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli")
    ap.add_argument("--kicad-3dmodels", default="/Applications/KiCad/KiCad.app/Contents/SharedSupport/3dmodels")
    ap.add_argument("--kicad-footprints", default="/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints")
    ap.add_argument("--kiswitch", default="/tmp/kiswitch-check",
                    help="клон perigoso/keyswitch-kicad-library (STEP Kailh Choc V1 + hot-swap)")
    ap.add_argument("--parts", default=None,
                    help="каталог docs/assets/virtual/models/real/parts (ec11e_body.glb и др.)")
    args = ap.parse_args()

    repo = os.path.abspath(args.repo)
    out_dir = os.path.join(repo, args.out)
    os.makedirs(out_dir, exist_ok=True)
    work = args.work
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work, exist_ok=True)
    M = load_json(os.path.join(repo, "docs/assets/virtual/model.json"))
    modules = {m["id"]: m for m in M["modules"]}
    # FADER пересобран под PTA6043 60 мм: 54×79 (x 162…216, y 111…190) вместо 54×66 (y 132…198);
    # lead обновит model.json. Остальные модули — как в model.json.
    modules["fader"].update({"x": 162.0, "y": 111.0, "w": 54.0, "h": 79.0})
    mod_conn = M["modConnectors"]

    def conn_pos(board, cid):
        c = [c for c in mod_conn if c["board"] == board and c["id"] == cid][0]
        return c["x"], c["y"], c["z"]

    def ztop(mid):
        return modules[mid]["z"] + 0.8

    def zbot(mid):
        return modules[mid]["z"] - 0.8

    # ---------------- Lapka reference
    lapka_pcb = os.path.join(args.lapka, "KiCad/Lapka42.kicad_pcb")
    lapka = lapka_reference(lapka_pcb, M)
    xfL, xfR = lapka["xf"]["L"], lapka["xf"]["R"]
    lapka_fps = lapka["fps"]
    lapka_commit = subprocess.run(["git", "-C", args.lapka, "rev-parse", "HEAD"], capture_output=True,
                                  text=True).stdout.strip()
    choc = load_choc_models(args.kiswitch, work)
    if choc:
        print("KiSwitch: реальные Choc V1 %d tris, hot-swap %d tris (после decimate)" % (
            len(choc["switch"][0][0].faces), len(choc["hotswap"][0][0].faces)))
    else:
        print("WARN: KiSwitch STEP не найден — Choc/hot-swap будут примитивами")
    parts_dir = args.parts or os.path.join(repo, "docs/assets/virtual/models/real/parts")
    ec11 = load_ec11(parts_dir)
    if ec11:
        print("parts: EC11E реальный GLB %d tris" % sum(len(m.faces) for m, _ in ec11))
    else:
        print("WARN: parts/ec11e_body.glb не найден — EC11 будет примитивом")

    # ---------------- kicad kits
    kicad_ok = os.path.exists(args.kicad_cli)
    kits = {}
    glb_core = glb_pwr = None
    if kicad_ok:
        # 1) CORE-2 / PWR-2: копии PCB с инъекцией моделей → полный GLB (плата + компоненты)
        src_core = os.path.join(repo, "hardware/core2/rev1/CORE-2-rev1.kicad_pcb")
        src_pwr = os.path.join(repo, "hardware/power2/rev1/PWR-2-rev1.kicad_pcb")
        inj_core = os.path.join(work, "kit_core2.kicad_pcb")
        inj_pwr = os.path.join(work, "kit_pwr2.kicad_pcb")
        kept_core = kicad_inject(src_core, inj_core, args.kicad_3dmodels, args.kicad_footprints)
        kept_pwr = kicad_inject(src_pwr, inj_pwr, args.kicad_3dmodels, args.kicad_footprints)
        print("inject: CORE-2 %d, PWR-2 %d моделей" % (len(kept_core), len(kept_pwr)))
        glb_core = os.path.join(work, "core2.glb")
        glb_pwr = os.path.join(work, "pwr2.glb")
        kicad_glb(args.kicad_cli, inj_core, glb_core, args.kicad_3dmodels)
        kicad_glb(args.kicad_cli, inj_pwr, glb_pwr, args.kicad_3dmodels)

        # 2) PANEL-2: киты компонентов (реальные модели джеков/разъёмов/диодов)
        src_pl = os.path.join(repo, "hardware/panel2/rev1/PANEL-2-left-rev1.kicad_pcb")
        src_pr = os.path.join(repo, "hardware/panel2/rev1/PANEL-2-right-rev1.kicad_pcb")
        inj_pl = os.path.join(work, "kit_panelL.kicad_pcb")
        inj_pr = os.path.join(work, "kit_panelR.kicad_pcb")
        # инъекция моделей именно тех refs, что нужны китам
        s_l = open(src_pl, encoding="utf-8").read()
        s_r = open(src_pr, encoding="utf-8").read()
        kicad_inject(src_pl, inj_pl, args.kicad_3dmodels, args.kicad_footprints)
        kicad_inject(src_pr, inj_pr, args.kicad_3dmodels, args.kicad_footprints)
        # refs на panelL: J11 FPC-40, J12 FFC-40, J13 IDC-16, J14 IDC-26, J16 IDC-6, D53 SOD-323, J01..J05 джеки
        kit_spec = {
            "sod323": (inj_pl, "D53"),
            "idc16": (inj_pl, "J13"),
            "idc26": (inj_pl, "J14"),
            "idc6": (inj_pl, "J16"),
            "ffc40": (inj_pl, "J11"),
            "jacksL": (inj_pl, "J01,J02,J03,J04,J05"),
            "jacksR": (inj_pr, "J06,J07,J08,J09,J10"),
        }
        pl_fps = {f["ref"]: f for f in parse_footprints(src_pl)}
        pr_fps = {f["ref"]: f for f in parse_footprints(src_pr)}
        for name, (pcb, filt) in kit_spec.items():
            g = os.path.join(work, "kit_%s.glb" % name)
            kicad_glb(args.kicad_cli, pcb, g, args.kicad_3dmodels, comp_filter=filt)
            kits[name] = dict(glb=g, filter=filt)
        print("kicad kits:", ", ".join(sorted(kits)))
    else:
        print("WARN: kicad-cli не найден — CORE-2/PWR-2 и реальные компоненты будут пропущены")
        kept_core, kept_pwr = {}, {}
        pl_fps, pr_fps = {}, {}

    # ---------------- helpers for kit local meshes
    def kit_local(name, ref, pcb_fps, ox, oy, h):
        """Локальный меш компонента (центр в origin, Z=0 на верху платы), мм."""
        f = pcb_fps[ref]
        rx, ry = ox + f["x"], oy + h - f["y"]
        Mloc = np.array([[1000, 0, 0, ox - rx],
                         [0, 0, -1000, oy + h - ry],
                         [0, 1000, 0, -1.6],
                         [0, 0, 0, 1]], dtype=float)
        nodes = load_glb_nodes(kits[name]["glb"], skip_prefix=("kit_panel",))
        items = kit_world_mesh(nodes, Mloc)
        # центрируем по bbox в XY (у IDC origin = pin1, у FFC — небольшой сдвиг)
        mn = np.array([1e9, 1e9, 1e9])
        mx = -mn
        for m, _ in items:
            mn = np.minimum(mn, m.bounds[0])
            mx = np.maximum(mx, m.bounds[1])
        c = (mn + mx) / 2.0
        for m, _ in items:
            m.apply_translation([-c[0], -c[1], 0.0])
        return items

    def kit_world(name, pcb_fps, ox, oy, h, ztop_world):
        Mw = np.array([[1000, 0, 0, ox],
                       [0, 0, -1000, oy + h],
                       [0, 1000, 0, ztop_world - 1.6],
                       [0, 0, 0, 1]], dtype=float)
        nodes = load_glb_nodes(kits[name]["glb"], skip_prefix=("kit_panel",))
        return kit_world_mesh(nodes, Mw)

    def place_items(items, x, y, z_top, rot=0.0, flip=False):
        return [(put(m, x, y, z_top, rot, flip), c) for m, c in items]

    def add_parts(items, parts, x, y, z_top, rot=0.0, flip=False):
        items.extend(place_items(parts, x, y, z_top, rot, flip))

    def place_connector(items, local, cx, cy, z_bottom, mod, rot=90.0, poly=None):
        """Разъём снизу платы: вдоль кромки (rot=90), с клампингом в контур модуля."""
        # полуразмеры локального меша
        mn = np.array([1e9, 1e9])
        mx = -mn
        for m, _ in local:
            b = m.bounds
            mn = np.minimum(mn, b[0][:2])
            mx = np.maximum(mx, b[1][:2])
        hx, hy = (mx - mn) / 2.0
        if int(round(rot)) % 180 == 90:
            hx, hy = hy, hx
        x0, x1 = mod["x"] + hx + 0.4, mod["x"] + mod["w"] - hx - 0.4
        y0, y1 = mod["y"] + hy + 0.4, mod["y"] + mod["h"] - hy - 0.4
        cx = min(max(cx, x0), x1)
        cy = min(max(cy, y0), y1)
        if poly is not None:
            from shapely.geometry import Point
            if not poly.contains(Point(cx, cy).buffer(0.05)):
                # тянем к центроиду контура, пока не окажемся внутри с запасом
                c = np.array(poly.centroid.coords[0])
                for t in np.linspace(0.0, 1.0, 80):
                    px, py = cx + (c[0] - cx) * t, cy + (c[1] - cy) * t
                    if poly.contains(Point(px, py).buffer(0.05)):
                        cx, cy = px, py
                        break
        add_parts(items, local, cx, cy, z_bottom, rot=rot, flip=True)
        return cx, cy

    # ---------------- real kit local components
    local = {}
    if kicad_ok:
        local["sod323"] = kit_local("sod323", "D53", pl_fps, 10, 10, 190)
        local["idc16"] = kit_local("idc16", "J13", pl_fps, 10, 10, 190)
        local["idc26"] = kit_local("idc26", "J14", pl_fps, 10, 10, 190)
        local["idc6"] = kit_local("idc6", "J16", pl_fps, 10, 10, 190)
        local["ffc40"] = kit_local("ffc40", "J11", pl_fps, 10, 10, 190)
        for k in ("sod323", "idc16", "idc26", "idc6", "ffc40"):
            print("kit local %-7s tris=%d" % (k, sum(len(m.faces) for m, _ in local[k])))

    boards_meta = {}

    def finish(bid, name, items, desc):
        mesh = merge_items(items)
        bbox = mesh.bounds
        path = os.path.join(out_dir, bid + ".glb")
        export_glb(mesh, path)
        size = os.path.getsize(path)
        boards_meta[bid] = dict(
            id=bid, name=name, file=bid + ".glb", bytes=size, triangles=int(len(mesh.faces)),
            vertices=int(len(mesh.vertices)),
            z_center=modules[bid]["z"] if bid in modules else None,
            z_top=round(modules[bid]["z"] + 0.8, 2) if bid in modules else None,
            z_bottom=round(modules[bid]["z"] - 0.8, 2) if bid in modules else None,
            bbox_mm=dict(min=[round(float(v), 2) for v in bbox[0]], max=[round(float(v), 2) for v in bbox[1]]),
            size_mm=[round(float(v), 1) for v in (bbox[1] - bbox[0])],
            description=desc)
        print("%-8s tris=%-7d bytes=%-8d bbox=%s..%s" % (
            bid, len(mesh.faces), size, np.round(bbox[0], 1).tolist(), np.round(bbox[1], 1).tolist()))

    # =========================================================== KEY-L / KEY-R
    keyboard_outlines = M["keyboardOutlines"]
    keys = M["keys"]
    # Lapka diodes / MCU / buttons / battery → world
    lapka_diodes, lapka_mcu, lapka_btn, lapka_bat = {"L": [], "R": []}, {"L": [], "R": []}, {"L": [], "R": []}, {"L": [], "R": []}
    for f in lapka_fps:
        side = "L" if f["x"] < 215 else "R"
        xf = xfL if side == "L" else xfR
        wx, wy = apply_xf(xf, f["x"], f["y"])
        wrot = f["rot"] + xf["deg"]
        rec = dict(x=wx, y=wy, rot=wrot, ref=f["ref"], fp=f["fp"])
        if f["fp"].startswith("Library:D_SOD"):
            lapka_diodes[side].append(rec)
        elif f["fp"].startswith("mcu:"):
            lapka_mcu[side].append(rec)
        elif f["fp"].startswith("buttons:"):
            lapka_btn[side].append(rec)
        elif f["fp"].startswith("connectors:BAT"):
            lapka_bat[side].append(rec)

    for side, mid, keypfx in (("L", "keyL", "L_"), ("R", "keyR", "R_")):
        items = []
        mod = modules[mid]
        poly = Polygon(keyboard_outlines["left" if side == "L" else "right"])
        if not poly.is_valid:
            poly = poly.buffer(0)
        sub = extrude_polygon(poly, 1.6)
        sub.apply_translation([0, 0, zbot(mid)])
        items.append((sub, C_PCB))
        zt, zb = ztop(mid), zbot(mid)
        nsw = nd = 0
        for k in keys:
            if not k["id"].startswith(keypfx):
                continue
            if choc:
                # реальные STEP: switch z −2.95…+8.05, hotswap z −3.47…−0.42 (origin = верх платы)
                add_parts(items, choc["switch"], k["x"], k["y"], zt, rot=k["a"])
                add_parts(items, choc["hotswap"], k["x"], k["y"], zt, rot=k["a"])
            else:
                add_parts(items, m_choc_switch(), k["x"], k["y"], zt, rot=k["a"])
                add_parts(items, m_hotswap_socket(), k["x"], k["y"], zb, rot=k["a"], flip=True)
            nsw += 1
        for d in lapka_diodes[side]:
            if "sod323" in local:
                add_parts(items, local["sod323"], d["x"], d["y"], zb, rot=d["rot"], flip=True)
            else:
                add_parts(items, [(B(2.7, 1.3, 1.1), C_PLASTIC), (B(0.6, 1.35, 1.15), C_METAL)], d["x"], d["y"], zb, rot=d["rot"], flip=True)
            nd += 1
        for mcu in lapka_mcu[side]:
            add_parts(items, m_nice_nano(), mcu["x"], mcu["y"], zt, rot=mcu["rot"])
        for b in lapka_btn[side]:
            add_parts(items, m_reset_5x5(), b["x"], b["y"], zt, rot=b["rot"])
        for b in lapka_bat[side]:
            add_parts(items, m_battery_401230(), b["x"], b["y"], zb, flip=True)
        # IDC-16 из modConnectors (проект, реальная модель KiCad)
        cx, cy, _ = conn_pos(mid, "J1")
        if "idc16" in local:
            place_connector(items, local["idc16"], cx, cy, zb, mod, rot=90.0, poly=poly)
        finish(mid, "KEY-" + side, items,
               "Реальный контур Lapka-42 + 21 Choc-свитч + 21 hot-swap + 21 SOD-323 (KiCad STEP) + nice!nano + reset + батарея; IDC-16 — проект")

    # =========================================================== ENC-L / ENC-R
    encs = M["encoders"]
    for side, mid in (("L", "encL"), ("R", "encR")):
        items = []
        mod = modules[mid]
        sub = rounded_rect_poly(mod["x"], mod["y"], mod["w"], mod["h"], 2.0)
        gm = extrude_polygon(sub, 1.6)
        gm.apply_translation([0, 0, zbot(mid)])
        items.append((gm, C_PCB))
        zt, zb = ztop(mid), zbot(mid)
        my = [e for e in encs if (e["x"] < 190) == (side == "L")]
        for e in my:
            if ec11:
                add_parts(items, ec11, e["x"], e["y"], zt)
            else:
                add_parts(items, m_ec11(), e["x"], e["y"], zt)
        cx, cy, _ = conn_pos(mid, "J1")
        if "idc16" in local:
            place_connector(items, local["idc16"], cx, cy, zb, mod, rot=90.0)
        finish(mid, "ENC-" + side, items,
               "8× Alps EC11E (реальная CAD-модель marbastlib, реальные позиции model.json) + IDC-16 (KiCad STEP); LED-кольца убраны (решение владельца)")

    # =========================================================== FADER
    items = []
    mid = "fader"
    mod = modules[mid]
    fader_holes = [(168.0, 163.0), (212.0, 163.0), (168.0, 184.0), (212.0, 184.0)]  # Ø3.2 NPTH (M3); вне CORE/PWR
    gm = extrude_polygon(rounded_rect_with_holes(mod["x"], mod["y"], mod["w"], mod["h"], 2.0, fader_holes), 1.6)
    gm.apply_translation([0, 0, zbot(mid)])
    items.append((gm, C_PCB))
    zt, zb = ztop(mid), zbot(mid)
    cx, cy, _ = conn_pos(mid, "J1")
    if "idc6" in local:
        place_connector(items, local["idc6"], cx, cy, zb, mod, rot=90.0)
    finish(mid, "FADER", items,
           "плата FADER 54×79 (x 162…216, y 111…190) под PTA6043 60 мм + 4×Ø3.2 NPTH (168;163),(212;163),(168;184),(212;184) + IDC-6 (KiCad STEP, (190;134)); тела PTA6043 и колпачки не включены — из parts (pta6043_body, fader_cap_lever)")
    boards_meta["fader"].update(dict(
        board_local=dict(x=162.0, y=111.0, w=54.0, h=79.0),
        mounting_holes_mm=[dict(x=hx, y=hy, dia=3.2, type="NPTH", screw="M3") for hx, hy in fader_holes],
        note="пересобран по решению lead: 54×79 (y 111…190) вместо 54×66 (y 132…198); model.json уже обновлён (fader x162 y111 w54 h79, z 40.2), осталось обновить стойки",
    ))

    # =========================================================== JACKS
    items = []
    mid = "jacks"
    mod = modules[mid]
    gm = extrude_polygon(rounded_rect_poly(mod["x"], mod["y"], mod["w"], mod["h"], 2.0), 1.6)
    gm.apply_translation([0, 0, zbot(mid)])
    items.append((gm, C_PCB))
    zt, zb = ztop(mid), zbot(mid)
    cx, cy, _ = conn_pos(mid, "J1")
    if "idc26" in local:
        place_connector(items, local["idc26"], cx, cy, zb, mod, rot=90.0)
    finish(mid, "JACKS", items,
           "только плата JACKS 123×22 + IDC-26 (KiCad STEP); 10× джеков PJ398SM не включены — добавляются из parts (jack_pj398sm); посадочные/keepout под джеки на плате не разведены (PCB-этап, B-191)")

    # =========================================================== MEMS
    items = []
    mid = "mems"
    mod = modules[mid]
    gm = extrude_polygon(rounded_rect_poly(mod["x"], mod["y"], mod["w"], mod["h"], 2.0), 1.6)
    gm.apply_translation([0, 0, zbot(mid)])
    items.append((gm, C_PCB))
    zt, zb = ztop(mid), zbot(mid)
    add_parts(items, m_ics43434(), 122.0, 8.5, zt)
    # акустический порт (отверстие Ø1.8 в (122;5.5)) — тёмный кружок на плате
    items.append((C(0.9, 0.2, x=122.0, y=5.5, z0=zt, sections=12), C_BLACK))
    cx, cy, _ = conn_pos(mid, "J1")
    if "idc6" in local:
        place_connector(items, local["idc6"], cx, cy, zb, mod, rot=90.0)
    finish(mid, "MEMS", items,
           "ICS-43434 (реконструкция 3.5×2.65×0.95) + IDC-6 (KiCad STEP); звуковод/порт показаны точкой")

    # =========================================================== LCD-ADP
    items = []
    mid = "lcdAdp"
    mod = modules[mid]
    gm = extrude_polygon(rounded_rect_poly(mod["x"], mod["y"], mod["w"], mod["h"], 2.0), 1.6)
    gm.apply_translation([0, 0, zbot(mid)])
    items.append((gm, C_PCB))
    zt, zb = ztop(mid), zbot(mid)
    if "ffc40" in local:
        add_parts(items, local["ffc40"], 190.0, 35.5, zt, rot=0)
        add_parts(items, local["ffc40"], 190.0, 84.5, zt, rot=180)
    finish(mid, "LCD-ADP", items,
           "2× Hirose FH12-40S-0.5SH (KiCad STEP); расположение FPC-40/FFC-40 — проектное (условное)")

    # =========================================================== CORE-2
    items = []
    mid = "core"
    mod = modules[mid]
    zt, zb = ztop(mid), zbot(mid)
    if kicad_ok:
        Mw = np.array([[1000, 0, 0, 90.0],
                       [0, 0, -1000, 159.0],
                       [0, 1000, 0, zt - 1.6],
                       [0, 0, 0, 1]], dtype=float)
        nodes = load_glb_nodes(glb_core)
        items += kit_world_mesh(nodes, Mw)
        # реконструкция модулей ESP32-P4 (A1) и ESP32-C6-MINI-1 (U31) — в rev1 у них нестандартные футпринты
        a1 = [f for f in parse_footprints(os.path.join(repo, "hardware/core2/rev1/CORE-2-rev1.kicad_pcb")) if f["ref"] == "A1"][0]
        u31 = [f for f in parse_footprints(os.path.join(repo, "hardware/core2/rev1/CORE-2-rev1.kicad_pcb")) if f["ref"] == "U31"][0]
        add_parts(items, m_esp32_p4_module(), 90 + a1["x"], 159 - a1["y"], zt, rot=a1["rot"])
        add_parts(items, m_esp32_c6_mini(), 90 + u31["x"], 159 - u31["y"], zt, rot=u31["rot"])
    else:
        gm = extrude_polygon(rounded_rect_poly(mod["x"], mod["y"], mod["w"], mod["h"], 2.0), 1.6)
        gm.apply_translation([0, 0, zb])
        items.append((gm, C_PCB))
    finish(mid, "CORE-2", items,
           "CORE-2 rev1: плата 200×108 (реальные футпринты rev1 + KiCad STEP: USB-C GCT, microSD, 8×jacks, IDC, FH12-40S, IC); ESP32-P4/C6-модули — реконструкция")

    # =========================================================== PWR-2
    items = []
    mid = "pwr"
    mod = modules[mid]
    zt, zb = ztop(mid), zbot(mid)
    if kicad_ok:
        Mw = np.array([[1000, 0, 0, 145.0],
                       [0, 0, -1000, 135.0],
                       [0, 1000, 0, zt - 1.6],
                       [0, 0, 0, 1]], dtype=float)
        # 18650-холдеры Keystone 1042 — OFF-BOARD по BOM-power2 (батареи в отсеке корпуса, x≈302/322),
        # в pwr.glb не включаются (как и банки).
        nodes = [n for n in load_glb_nodes(glb_pwr) if "Keystone" not in n[0]]
        items += kit_world_mesh(nodes, Mw)
    else:
        gm = extrude_polygon(rounded_rect_poly(mod["x"], mod["y"], mod["w"], mod["h"], 2.0), 1.6)
        gm.apply_translation([0, 0, zb])
        items.append((gm, C_PCB))
    finish(mid, "PWR-2", items,
           "PWR-2 rev1: плата 90×70 (x 145…235, y 65…135) + реальные KiCad STEP (TPS61088/LMR33630/BQ24074/MAX17048, SRN6045, электролиты, IDC, SOT/SOIC); 2× Keystone 1042 (18650) УБРАНЫ — off-board по BOM-power2")
    boards_meta["pwr"].update(dict(
        off_board_removed=["BatteryHolder_Keystone_1042_1x18650 ×2 (BT1, BT2) — off-board, батарейный отсек корпуса (x≈302/322); банки в плату не входят"],
        note="U5/U7 оставлены как в rev1; после удаления Keystone компоненты не выходят за контур 90×70 (bbox 145…235 × 65…135); max z=16.7 (IDC J3/J4), PinHeader J2 16.1, L 11.8, остальное ≤11.3; см. heights_mm.pwr_under_core",
    ))

    # ---------------- manifest
    files = sorted(f for f in os.listdir(out_dir) if f.endswith(".glb"))
    total_bytes = sum(boards_meta[b]["bytes"] for b in boards_meta)
    total_tris = sum(boards_meta[b]["triangles"] for b in boards_meta)
    kicad_ver = ""
    if kicad_ok:
        r = subprocess.run([args.kicad_cli, "version"], capture_output=True, text=True)
        kicad_ver = r.stdout.strip()
    manifest = {
        "meta": {
            "generated": time.strftime("%Y-%m-%d"),
            "task": "task-48 «Реальные 3D-модели плат»",
            "generator": "docs/assets/virtual/models/real/boards/tools/build_real_boards.py",
            "units": "mm (1 unit = 1 mm; GLB-вершины в мм, НЕ в метрах — осознанно, чтобы совпадать с model.json/viewer)",
            "coordinate_system": "мировые координаты model.json: X вправо 0…380, Y 0…210, Z вверх; origin = (0,0,0) model.json",
            "board_z": "центр платы = modules[i].z (model.json), верх = z+0.8, низ = z−0.8; компоненты сверху +Z, снизу −Z",
            "scale": "1:1 (мм)",
            "rotation": "0° — модели уже в мировых координатах; класть в сцену с position=(0,0,0), rotation=0",
            "materials": "встроенные vertex colors (COLOR_0), 1 geometry 'board' на файл; можно переопределить материалом в viewer",
            "kicad_cli": kicad_ver,
            "totals": {"boards": len(boards_meta), "triangles": total_tris, "bytes": total_bytes,
                       "MiB": round(total_bytes / 1048576.0, 2)},
        },
        "sources": [
            {
                "name": "Lapka-42 (KiCad PCB)",
                "url": "https://github.com/braindefender/lapka-42",
                "commit": lapka_commit,
                "files": ["KiCad/Lapka42.kicad_pcb", "KiCad/Library.pretty/D_SOD-323_Increased.kicad_mod"],
                "license": "LICENSE-файла в репозитории НЕТ (GitHub API license=null) → по умолчанию all rights reserved. Для внутреннего прототипа/утверждения внешнего вида ок; перед публикацией/релизом — запросить разрешение и указать автора (braindefender). Контур Edge.Cuts уже используется в model.json (v0.70+).",
                "used": "контур KEY-L/R (Edge.Cuts → model.json keyboardOutlines), позиции/повороты 42 свитчей, 42 диодов, 2 MCU, 2 кнопок, 2 батарей; 3D-модель SOD-323 — из KiCad, не из Lapka"
            },
            {
                "name": "KiCad 10.0.4 — 3D-модели (kicad-packages3D)",
                "url": "https://gitlab.com/kicad/libraries/kicad-packages3D",
                "license": "CC-BY-SA 4.0 (KiCad Libraries) — требуется атрибуция 'KiCad Libraries' и ShareAlike для производных 3D-ассетов",
                "used": "STEP-модели: Hirose_FH12-40S-0.5SH, IDC-Header_2x13/2x08/2x03/2x10/2x06, USB_C_Receptacle_GCT_USB4085 (замена HRO TYPE-C-31-M-12), microSD_HC_Hirose_DM3AT-SF-PEJM5, D_SOD-323, SOIC-28W, TSSOP, DIP, QFN, SOT-23, MSOP, 18650 holders (Keystone 1042), SRN6045TA, электролиты и др. (102 ref в CORE-2, 38 в PWR-2; в CORE-2 109.9k tris, в PWR-2 22.8k tris)"
            },
            {
                "name": "KiSwitch (perigoso/keyswitch-kicad-library) — Kailh Choc V1 + hot-swap",
                "url": "https://github.com/perigoso/keyswitch-kicad-library",
                "files": ["library/3dmodels/3d-library.3dshapes/SW_Kailh_Choc_V1.stp", "library/3dmodels/3d-library.3dshapes/SW_Hotswap_Kailh_Choc_V1.stp"],
                "license": "CC-BY-SA 4.0 + MIT exception (см. LICENSE-CC-BY-SA, LICENSE-MIT в репозитории)",
                "used": "реальные STEP Kailh Choc V1 (11913→1700 tris после decimate) и hot-swap (7258→949 tris) в KEY-L/R; origin = верх платы; замеры: корпус +3.0, верх штока +8.05, низ −2.95, hot-swap −3.47…−0.42 мм"
            },
            {
                "name": "marbastlib — Alps EC11E (ROT_EC11E.step)",
                "url": "https://github.com/ebastler/marbastlib",
                "commit": "6b0a9a73f579e377816d60b58eac2b3252de7868",
                "files": ["3dmodels/ROT_EC11E.step → docs/assets/virtual/models/real/parts/ec11e_body.glb"],
                "license": "CERN-OHL-P-2.0 (CERN Open Hardware Licence v2 — Permissive); файл лицензии — parts/licenses/marbastlib-CERN-OHL-P-2.0.txt",
                "used": "8× EC11E на ENC-L/R (реальная CAD-модель через parts/ec11e_body.glb; origin: ось вала, z=0 — верх платы; втулка 6.5..12.5, вал до 24.55; 5000 tris/шт)"
            },
            {
                "name": "Букифон (собственные материалы проекта)",
                "url": "repo: hardware/panel2/rev1, hardware/core2/rev1, hardware/power2/rev1, docs/assets/virtual/model.json, spec/panel-spec-v0.4.json, hardware/panel2/rev1/*.kicad_pcb",
                "license": "CERN-OHL-S-2.0 (как hardware/panel2/README.md); 3D-модели — внутренний прототип, не для заказа",
                "used": "платы CORE-2 rev1 / PWR-2 rev1 (контур+реальные футпринты), контуры модулей и modConnectors, позиции энкодеров/джеков/фейдеров (model.json), габариты реконструкций; KEY-L/R — реальные позиции Lapka"
            },
            {
                "name": "Даташиты / реконструкции",
                "url": "TDK InvenSense ICS-43434, Espressif ESP32-C6-MINI-1, nice!nano v2, LiPo 401230, Kailh Choc (габариты для примитивов)",
                "license": "геометрия-приближение по публичным габаритам; не является CAD-моделью производителя",
                "used": "реконструированные корпуса: nice!nano (mid-mount), reset 5×5, батарея 401230, ICS-43434, ESP32-P4 adapter, ESP32-C6-MINI-1"
            }
        ],
        "honesty": {
            "real_cad": ["контуры KEY-L/R (Lapka Edge.Cuts; сверка с model.json: 0.005 мм, 21/21 клавиш)",
                         "позиции компонентов Lapka (свитчи/диоды/MCU/кнопки/батареи)",
                         "Choc V1 + hot-swap — реальные STEP KiSwitch (decimated), стоят по реальным ключам model.json",
                         "EC11E — реальная CAD-модель marbastlib на 16 реальных позициях энкодеров",
                         "CORE-2 rev1 и PWR-2 rev1 целиком (плата + реальные KiCad STEP-модели по реальным футпринтам rev1: 102/38 refs)",
                         "IDC-16/26/6 и FH12-40S (KiCad STEP) в модулях; SOD-323 (KiCad STEP) в KEY-L/R на реальных позициях Lapka"],
            "reconstructed": ["nice!nano v2 (18×33, mid-mount: верх +3.2 мм), reset 5×5 (+2.9 мм), батарея 401230 (30×12×4.0, низ −4.0…−4.3 мм)",
                              "ICS-43434 (3.5×2.65×0.95) в MEMS; акустический порт — точка Ø1.8",
                              "ESP32-P4 adapter-модуль (32×25) и ESP32-C6-MINI-1 (13.2×16.6) в CORE-2 — примитивы; физический модуль P4 в BOM = TBD",
                              "платы ENC-L/R, FADER, JACKS, MEMS, LCD-ADP — прямоугольные контуры по model.json (собственные платы, PCB ещё нет)"],
            "not_included_by_design": ["ENC-L/R: WS2812B-2020 LED-кольца УБРАНЫ (решение владельца «не надо, без них пока»)",
                                        "JACKS: 10× джеков PJ398SM НЕ включены (добавляются из parts/jack_pj398sm.glb); посадочные/keepout под них не разведены",
                                        "FADER: тела PTA6043 и колпачки НЕ включены (parts/pta6043_body.glb, parts/fader_cap_lever.glb); плата пересобрана 54×79 (y 111…190) + 4×Ø3.2 NPTH под PTA6043 60 мм",
                                        "per-key LED 42 на KEY-L/R: в Lapka-42 LED нет (B-161/B-193 — новая ревизия PCB)"],
            "not_possible": ["трассы/медь/шелкография (в viewer — плоские текстуры; в моделях только подложка+компоненты)",
                             "точные позиции разъёмов модульных плат: ENC/FADER/JACKS/MEMS/LCD-ADP — по modConnectors (проект); CORE-2/PWR-2 — по rev1 (разъёмы rev1 могут не совпадать с modConnectors)",
                             "отверстия крепежа в KEY/ENC/FADER/JACKS/MEMS/LCD-ADP (в model.json их нет; CORE-2/PWR-2 — из rev1)",
                             "keepout/посадочные под PJ398SM на плате JACKS (PCB-этап B-191)"],
            "layout_inconsistencies_found": [
                "JACKS: модуль в model.json x 129…252 (123 мм), а реальные джеки CUI SJ1-3523N на позициях J01=129.9…J10=247.8 имеют корпус ~12.5 мм → вылет x 123.9…253.8 и наложение на MEMS (x 112…128, y 4…18) ~4 мм. Для реальной компоновки JACKS нужен контур ≥124…254 (или сдвиг MEMS).",
                "FADER (ИСПРАВЛЕНО): модуль был 54×66 (y 132…198), а PTA6043 60 мм имеет задний габарит 16×75 (spec rear_envelope, центр y=150 → y 112.5…187.5). Плата FADER пересобрана 54×79: x 162…216, y 111…190 + 4×Ø3.2 NPTH (168;163),(212;163),(168;184),(212;184); IDC-6 на (190;134). model.json уже обновлён lead (fader x162 y111 w54 h79), стойки — за lead.",
                "PWR-2 rev1 (ИСПРАВЛЕНО в модели): 18650-холдеры Keystone 1042 (86.4×20.6 мм) BT1/BT2 стояли сеткой (наложение, вылет до x=101.2) — УБРАНЫ из pwr.glb как off-board (по BOM-power2 батареи в отсеке корпуса, x≈302/322). Оставшиеся компоненты rev1 проверены на контур 90×70 (x 145…235, y 65…135) — см. bbox_mm; U5/U7 оставлены как в rev1. Реальная компоновка PWR-2 — B-191.",
                "KEY-L/R: modConnectors J1 (84;102) и (300;102) — на реальном контуре Lapka IDC-16 ставится с клампингом в контур (позиция может отличаться от modConnectors на несколько мм); IDC-16 снизу: центр на z=39.4 (низ платы), выступ вниз до ~30.3; modConnectors z=37.1 — точка крепления жгута (на 2.3 мм ниже низа платы)."
            ]
        },
        "heights_mm": {
            "measured_real_step": {
                "choc_v1_housing_top": 3.0, "choc_v1_stem_top": 8.05, "choc_v1_below_pcb": -2.95,
                "choc_hotswap_z": [-3.47, -0.42], "ec11e_shaft_top": 24.55, "ec11e_bushing_z": [6.5, 12.5], "ec11e_pins_bottom": -3.65,
                "keycap_base_world_z": 56.06, "panel_underside_z": 53.0, "panel_top_z": 56.0,
                "note": "keycap_v17.stl стоит в viewer на z=63.06, но panel_matrix сдвигает на −7.0 → реально 56.06; Choc STEP origin = верх платы"
            },
            "primitives_top_side": {
                "nice_nano_midmount_top": 3.2, "reset_5x5_top": 2.9, "battery_401230_bottom": -4.3,
                "note": "nice!nano смоделирован mid-mount: PCB утоплен в вырез на 1.6 мм; выше +3.2 мм ничего нет (кроме Choc-свитчей +8.05)"
            },
            "target_z_for_keycaps": "верх штока = z_center+0.8+8.05; для захода 2.5–3.5 мм в колпачок (база 56.06) нужен z_center = 49.7…50.7; при z=48.8 (решено lead, model.json) заход 1.6 мм, nice!nano top = 52.8 ≤ 53.0 ✓; при z=47–48 захода нет",
            "pwr_under_core": "PWR bbox при z=6.8: x 145…235, y 65…135, z 4.3…16.7 (IDC J3/J4 — до 16.7; PinHeader J2 — 16.1). CORE при z=12.8: bbox 90…290 × 51…159 × 10.1…22.7; низ платы 12.0. Прямое наложение: PWR IDC 16.7 > CORE низ 12.0 на 4.7 мм; кроме того нижние выводы CORE SW1–SW3 (до z=10.1; SW3 x≈155…161, y≈125) попадают над IDC J3 PWR (x 159.6…167.4, y 97…130, z до 16.7). ВЫВОД: при z_CORE=12.8 PWR под CORE НЕ помещается. Нужно поднять CORE: z_CORE ≥ 19.7 (низ платы 18.9; нижние выводы 17.0 > 16.7) → рекомендую z_CORE = 19.8–20.0 (верх компонентов CORE ≈29.6–29.8, до панели 53 запас ~23 мм). При этом USB-C CORE (z 11.5…17.1 при 12.8) поднимется на ~7 мм → окно в задней стенке (B-190) и высоту стоек CORE пересчитать. Альтернатива: заменить J3/J4 на низкие/угловые разъёмы (тогда можно меньший подъём)."
        },
        "integration": {
            "how": "заменить плоскость/бокс модуля на GLB из manifest.boards[id].file; файл уже в мировых координатах → mesh.position=(0,0,0), rotation=0, scale=1; можно добавить в groups.modules. Для подъёма KEY/MEMS сдвигать GLB по Z в viewer (геометрия не привязана к z=40.2).",
            "render": "KEY-L/R: 68k tris/плата (Choc 1700 + hot-swap 949 на ключ — уже decimated; дальше можно InstancedMesh ×21/42). CORE-2 109.9k (основной вес — реальные IC/разъёмы). ENC-L/R 41.7k (EC11 8×5000). Все 10 GLB ≈ 363k tris.",
            "z_order": "модели включают подложку 1.6 мм и компоненты по обе стороны; скрывать старые BoxGeometry/PlaneGeometry плат, чтобы не было z-fighting (top-плоскость старой платы на 0.83 выше центра).",
            "performance": "все 10 файлов ≈ %d МБ, %d tris; при необходимости CORE-2/ENC можно упростить (decimate) или инстансить. KEY-L/R и MEMS поднимаются сдвигом GLB по Z (KEY 40.2→48.8, MEMS 40.2→49.2) — геометрия не привязана к z. FADER: после обновления model.json (54×79, y 111…190) и стоек модель встанет без правок; IDC-6 на (190;134). PWR-2 под CORE: см. bbox_mm (x/y/z)." % (round(total_bytes / 1048576.0, 1), total_tris)
        },
        "boards": boards_meta,
    }
    with open(os.path.join(out_dir, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=1)
    print("TOTAL: %d boards, %d tris, %.2f MiB" % (len(boards_meta), total_tris, total_bytes / 1048576.0))
    # компактный отчёт для лога
    summary = {b: dict(triangles=v["triangles"], bytes=v["bytes"], size_mm=v["size_mm"]) for b, v in boards_meta.items()}
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
