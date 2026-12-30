#!/usr/bin/env python3
"""Независимый аудит 3D-конструкции Букифона (v0.71.0 и текущее дерево; flat-light 0°, 56 мм, 10 модульных плат).

Скрипт НЕ использует tools/test_3d_assembly.py и не переписывает его логику:
свои сечения (shapely, даже-нечётная реконструкция), свои булевы пересечения
(trimesh + manifold3d), свои проверки стоек/плат/жгутов/панели/кэша.

Это диагностический отчёт, а не приёмка: приёмка — tools/test_3d_assembly.py --strict.
B-212: ошибки булевых объёмов не считаются нулём. vol_inter при исключении возвращает
None (а не 0.0); контекст пишется в volume_errors, audit_integrity становится ERROR,
скрипт завершается с exit 1 (нельзя принять отчёт за PASS при проглоченной ошибке).

Запуск (из корня репозитория):
    /tmp/msvenv/bin/python tools/audit_3d_independent.py [--json /tmp/audit.json]

Пишет только stdout и (опционально) --json; репозиторий не меняет.
scipy недоступен -> trimesh.section/mesh_plane не используются: сечения строятся
пересечением рёбер треугольников с плоскостью и shapely.polygonize_full.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import subprocess
import sys

import numpy as np
import shapely
import trimesh
from shapely import affinity
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import polygonize_full, unary_union

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = REPO  # данные (STL/model.json/генератор); при --ref — распакованный снапшот git
GEN = os.path.join(ROOT, "mechanical", "generator")
sys.path.insert(0, GEN)
import params_v04 as P04  # noqa: E402
import params_v05 as P  # noqa: E402

STLF = os.path.join(ROOT, "mechanical", "stl_v05_F_light")
STLB = os.path.join(ROOT, "mechanical", "stl_v05_B_light")
VOUT = os.path.join(ROOT, "docs", "assets", "virtual")
MODEL = json.load(open(os.path.join(VOUT, "model.json"), encoding="utf-8"))
ASM = json.load(open(os.path.join(GEN, "assembly_v05_F_light.json"), encoding="utf-8"))
ASM_B = json.load(open(os.path.join(GEN, "assembly_v05_B_light.json"), encoding="utf-8"))
SPEC = json.load(open(os.path.join(ROOT, "spec", "panel-spec-v0.4.json"), encoding="utf-8"))
BFIT = json.load(open(os.path.join(ROOT, "mechanical", "board-fit", "board-spec.json"), encoding="utf-8"))
BF = {b["id"]: b for b in BFIT["boards"]}

R = {"idc26": 2.2, "idc20": 2.0, "idc16": 1.7, "idc12": 1.4, "ffc40": 1.6, "idc6": 1.0}
CONN_DIMS = {"idc26": [13, 5.5, 3.6], "idc20": [11, 5.5, 3.6], "idc16": [9.5, 5, 3.2],
             "idc12": [7.5, 4.4, 3], "ffc40": [9, 5.2, 2.2], "fpc": [8, 4.5, 2.2], "idc6": [7, 3.2, 2.6]}
FIN = [("idc26", 5.5, 12, 3.6), ("idc20", 5.5, 11, 3.6), ("idc16", 49, 9.5, 3.2)]  # не используется (справочно)

TOL_FIT = 0.05  # мм, допуск совпадения плоскостей/контуров
VOL_ERRORS = []  # B-212: ошибки булевых объёмов (не глотаем и не трактуем None как 0.0)


def note_vol_error(ctx, err):
    VOL_ERRORS.append({"context": ctx, "error": str(err)[:200]})


class Log:
    def __init__(self):
        self.items = []

    def add(self, section, name, **kw):
        self.items.append({"section": section, "name": name, **kw})


LOG = Log()


def r(x, n=3):
    try:
        if isinstance(x, (float, np.floating)):
            return round(float(x), n)
        return x
    except Exception:
        return x


def load(name, base=None):
    base = base or STLF
    return trimesh.load(os.path.join(base, name + ".stl"), force="mesh")


def md5(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# ----------------------------------------------------------------------------
# 2D сечения: рёбра треугольников ∩ плоскость -> shapely polygonize_full.
# polygonize_full возвращает и внешние контуры (с дырками как interiors), и
# отдельные полигоны-дырки; дырки отбрасываются (они уже вырезаны в родителе).
# ----------------------------------------------------------------------------
def section(mesh, axis, val, keep=None, tol=1e-4):
    V = np.asarray(mesh.vertices)
    F = np.asarray(mesh.faces)
    d = V[:, axis] - val
    tri = F[(d[F].min(axis=1) < 0) & (d[F].max(axis=1) > 0)]
    if len(tri) == 0:
        return Polygon()
    dd = d[tri]
    keep = keep or [i for i in range(3) if i != axis]
    segs = []
    for k in range(len(tri)):
        pts = []
        for a, b in ((0, 1), (1, 2), (2, 0)):
            da = dd[k, a]
            db = dd[k, b]
            if da * db < 0:
                t = da / (da - db)
                pts.append(V[tri[k, a]] + t * (V[tri[k, b]] - V[tri[k, a]]))
        if len(pts) == 2:
            segs.append(LineString([pts[0][keep], pts[1][keep]]))
    if not segs:
        return Polygon()
    u = shapely.set_precision(unary_union(segs), tol)
    polys, _, _, _ = polygonize_full(u)
    ps = [p for p in polys.geoms if p.area > 1e-6]
    if not ps:
        return Polygon()
    # polygonize_full возвращает и «родителя» с interiors, и отдельный полигон-дырку.
    # Дырку нельзя отличить по площади (бывает больше родителя: r_отв > r_нар/√2), поэтому
    # сначала собираем ВСЕ кольца-дырки, затем отбрасываем полигоны, лежащие внутри дырки
    # более крупного полигона; остальные объединяем.
    hole_rings = []
    for p in ps:
        for h in p.interiors:
            hole_rings.append((Polygon(h), p.area))
    kept = []
    for p in ps:
        # полигон-дырка лежит внутри кольца-дырки родителя (родитель может быть МЕНЬШЕ по площади,
        # если отверстие больше половины наружного контура — поэтому сравниваем только вложенность)
        inside_hole = any(hr.buffer(1e-6).contains(p) for hr, _ in hole_rings)
        if not inside_hole:
            kept.append(p)
    return unary_union(kept) if kept else unary_union(ps)


def face_region(meshes, zval, sign=1, tol=0.02):
    P_ = []
    for m in meshes:
        n = m.face_normals[:, 2]
        a = np.abs(m.vertices[:, 2] - zval) < tol
        mask = a[m.faces].all(axis=1) & (n * sign > 0.9)
        for tri in m.vertices[m.faces[mask]]:
            P_.append(Polygon(tri[:, :2]))
    return unary_union(P_) if P_ else Polygon()


def sec_body(bL, bR, z):
    """Сечение корпуса: половины считаем отдельно и объединяем 2D (без внутренних швов)."""
    return unary_union([section(bL, 2, z), section(bR, 2, z)])


def sec_panel(pL, pR, z):
    """Сечение панели: половины отдельно (иначе шов/шип рвёт дырки при polygonize)."""
    return unary_union([section(pL, 2, z), section(pR, 2, z)])


def vol_inter(a, b):
    """Объём пересечения (mm^3), bbox-фильтр; manifold3d. None при ошибке."""
    ab = getattr(a, "bounds", None)
    bb = getattr(b, "bounds", None)
    if ab is None or bb is None or len(ab) == 0 or len(bb) == 0:
        return 0.0, None
    if np.any(ab[0] > bb[1] + 1e-6) or np.any(bb[0] > ab[1] + 1e-6):
        return 0.0, None
    try:
        i = trimesh.boolean.intersection([a, b], engine="manifold")
    except Exception as e:  # noqa: BLE001
        return None, f"ERR {type(e).__name__}: {str(e)[:120]}"
    if i is None or len(i.faces) == 0:
        return 0.0, None
    v = abs(float(i.volume))
    b = [float(x) for x in i.bounds.ravel()] if not i.is_empty else None
    return (v if v > 1e-6 else 0.0), b


def vol_inter_ctx(a, b, ctx):
    """vol_inter с контекстом: ошибка → None + запись в VOL_ERRORS (не 0.0, B-212)."""
    v, e = vol_inter(a, b)
    if v is None:
        note_vol_error(ctx, e)
    return v, e


def sum_boxes_vs(boxes, target, ctx):
    """Сумма объёмов пересечения boxes×target; ошибка → запись в VOL_ERRORS и errs (не 0.0)."""
    total = 0.0
    errs = []
    for k, b in enumerate(boxes):
        v, e = vol_inter(b, target)
        if v is None:
            note_vol_error(f"{ctx} [box {k}]", e)
            errs.append(e)
        else:
            total += v
    return total, errs


def fp(mod):
    """2D footprint платы (world XY) из model.json."""
    if mod.get("outline") and mod["outline"] in MODEL["keyboardOutlines"]:
        return Polygon(MODEL["keyboardOutlines"][mod["outline"]])
    return box(mod["x"], mod["y"], mod["x"] + mod["w"], mod["y"] + mod["h"])


def rect(cx, cy, w, h, a=0.0):
    p = Polygon([(-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)])
    if a:
        p = affinity.rotate(p, a, origin=(0, 0))
    return affinity.translate(p, cx, cy)


def ext(poly, z0, z1):
    m = trimesh.creation.extrude_polygon(poly, z1 - z0)
    m.apply_translation([0, 0, z0])
    return m


def capsule(p, q, rad):
    p = np.asarray(p, float)
    q = np.asarray(q, float)
    d = q - p
    L = float(np.linalg.norm(d))
    if L < 1e-5:
        return None
    c = trimesh.creation.capsule(height=L, radius=rad)
    c.apply_translation([0, 0, L / 2])
    z = np.array([0.0, 0.0, 1.0])
    v = np.cross(z, d / L)
    s = np.linalg.norm(v)
    cth = float(np.dot(z, d / L))
    if s > 1e-8:
        c.apply_transform(trimesh.transformations.rotation_matrix(math.atan2(s, cth), v / s))
    c.apply_translation(p)
    return c


def catmull(points, n=40, tension=0.35):
    """Повтор three.js CatmullRomCurve3(points,false,'catmullrom',tension)."""
    pts = np.asarray(points, float)
    m = len(pts)
    out = []
    for i in range(n + 1):
        t = i / n * (m - 1)
        ip = min(int(math.floor(t)), m - 2)
        w = t - ip
        p0 = pts[max(ip - 1, 0)]
        p1 = pts[ip]
        p2 = pts[ip + 1]
        p3 = pts[min(ip + 2, m - 1)]
        t0 = tension * (p2 - p0)
        t1 = tension * (p3 - p1)
        c0 = p1
        c1 = t0
        c2 = -3 * p1 + 3 * p2 - 2 * t0 - t1
        c3 = 2 * p1 - 2 * p2 + t0 + t1
        out.append(c0 + c1 * w + c2 * w * w + c3 * w ** 3)
    return np.array(out)


def conn_boxes(c):
    """Коробки 3D-разъёма по коду viewer.js makeModConnector (world mm)."""
    w, d, h = CONN_DIMS.get(c["kind"], [8, 4, 3])
    gz = c["z"] + (2.0 if c["board"] in ("core", "pwr") else 1.0)
    out = []

    def bx(sx, sy, sz, x, y, z):
        m = trimesh.creation.box(extents=[sx, sy, sz])
        m.apply_translation([c["x"] + x, c["y"] + y, gz + z])
        out.append(m)

    bx(w, d, h * 0.55, 0, 0, h * 0.27)
    if c["kind"] in ("ffc40", "fpc"):
        bx(w * 0.92, d * 0.86, 1.0, 0, 0, h * 0.72)
        bx(w * 0.95, 1.2, 1.3, 0, d * 0.48, h * 0.70)
    else:
        bx(w * 0.92, d * 1.08, h * 0.75, 0, 0, h * 0.82)
        bx(1.8, 1.2, h * 0.45, w * 0.28, 0, h * 1.1)
        for i in range(min(6, int(round(w / 2)))):
            bx(0.6, 0.6, 0.7, -w * 0.34 + i * w * 0.12, 0, h * 1.36)
    return out


# ============================================================================
def part_A_fit(bL, bR, pL, pR, body, panel):
    out = {}
    out["body_bounds"] = [[r(v) for v in b] for b in body.bounds]
    out["panel_bounds"] = [[r(v) for v in b] for b in panel.bounds]
    out["body_watertight"] = bool(body.is_watertight)
    out["panel_watertight"] = bool(panel.is_watertight)
    out["body_volume_mm3"] = r(body.volume, 1)
    out["panel_volume_mm3"] = r(panel.volume, 1)

    # --- внешние контуры: body по дну (z=0.5), panel по середине (z=54.5)
    s_bot = sec_body(bL, bR, 0.5)
    s_pan = sec_panel(pL, pR, 54.5)
    body_outer = max(s_bot.geoms, key=lambda p: p.area) if s_bot.geom_type == "MultiPolygon" else s_bot
    pan_outer = max(s_pan.geoms, key=lambda p: p.area) if s_pan.geom_type == "MultiPolygon" else s_pan
    bo = Polygon(body_outer.exterior)
    po = Polygon(pan_outer.exterior)
    sd = bo.symmetric_difference(po)
    out["outline"] = {
        "body_bounds": [r(v) for v in bo.bounds], "panel_bounds": [r(v) for v in po.bounds],
        "body_area_mm2": r(bo.area, 2), "panel_area_mm2": r(po.area, 2),
        "symdiff_mm2": r(sd.area, 2), "hausdorff_mm": r(bo.hausdorff_distance(po), 3),
        "symdiff_parts": [],
    }
    parts = list(sd.geoms) if sd.geom_type == "MultiPolygon" else [sd]
    big = sorted([g for g in parts if g.area > 0.5], key=lambda g: -g.area)
    out["outline"]["symdiff_parts"] = [{"area_mm2": r(g.area, 2), "bbox": [r(v, 2) for v in g.bounds]} for g in big]
    out["outline"]["max_mm"] = r(max((g.area for g in parts), default=0), 2)

    # радиусы углов (центры дуг (10,10) и т.д.)
    def corners(poly):
        res = {}
        ring = poly.exterior
        for nm, (cx, cy, sx, sy) in {"BL": (10, 10, -1, -1), "BR": (370, 10, 1, -1),
                                     "TR": (370, 200, 1, 1), "TL": (10, 200, -1, 1)}.items():
            rs = [math.hypot(x - cx, y - cy) for x, y in ring.coords
                  if (x - cx) * sx > 0 and (y - cy) * sy > 0 and 4 < math.hypot(x - cx, y - cy) < 13]
            res[nm] = {"n": len(rs), "r_mean": r(sum(rs) / len(rs), 3) if rs else None,
                       "r_min": r(min(rs), 3) if rs else None, "r_max": r(max(rs), 3) if rs else None}
        return res

    out["corner_radius_body"] = corners(bo)
    out["corner_radius_panel"] = corners(po)

    # --- контакт body↔panel по плоскости z=53
    btop = face_region([bL, bR], 53.0, +1)
    pbot = face_region([pL, pR], 53.0, -1)
    ptop = face_region([pL, pR], 56.0, +1)
    contact = btop.intersection(pbot)
    unc = btop.difference(pbot)
    un_parts = list(unc.geoms) if unc.geom_type == "MultiPolygon" else [unc]
    big_unc = sorted([g for g in un_parts if g.area > 0.02], key=lambda g: -g.area)
    rim = bo.difference(bo.buffer(-2.05))
    rim_btop = btop.intersection(rim)
    rim_unc = rim_btop.difference(pbot)
    rim_unc_parts = list(rim_unc.geoms) if rim_unc.geom_type == "MultiPolygon" else [rim_unc]
    out["contact"] = {
        "body_top_area_mm2": r(btop.area, 2), "panel_bottom_area_mm2": r(pbot.area, 2),
        "panel_top_area_mm2": r(ptop.area, 2), "body_panel_contact_mm2": r(contact.area, 2),
        "body_top_uncovered_mm2": r(unc.area, 2), "panel_bottom_unsupported_mm2": r(pbot.difference(btop).area, 1),
        "rim_top_area_mm2": r(rim_btop.area, 2), "rim_covered_mm2": r(rim_btop.intersection(pbot).area, 2),
        "rim_uncovered_mm2": r(rim_unc.area, 3),
        "rim_uncovered_parts": [{"area_mm2": r(g.area, 3), "bbox": [r(v, 2) for v in g.bounds]} for g in sorted(rim_unc_parts, key=lambda g: -g.area)[:8]],
        "rim_cover_ratio": r(rim_btop.intersection(pbot).area / rim_btop.area, 5),
        "body_max_z": r(float(body.vertices[:, 2].max()), 3),
        "panel_min_z": r(float(panel.vertices[:, 2].min()), 3),
        "panel_max_z": r(float(panel.vertices[:, 2].max()), 3),
        "vertical_gap_mm": r(float(panel.vertices[:, 2].min() - body.vertices[:, 2].max()), 4),
    }

    # --- булевы пересечения узлов
    out["booleans"] = {
        "bodyL_x_bodyR_mm3": r(vol_inter_ctx(bL, bR, "body_L vs body_R")[0], 3),
        "panelL_x_panelR_mm3": r(vol_inter_ctx(pL, pR, "panel_L vs panel_R")[0], 3),
        "body_x_panel_mm3": r(vol_inter_ctx(body, panel, "body vs panel")[0], 3),
    }

    # --- шов x=190: зазор и профиль шипа/паза панели
    seam = {"bodyL_max_x": r(float(bL.bounds[1][0]), 3), "bodyR_min_x": r(float(bR.bounds[0][0]), 3),
            "body_gap_mm": r(float(bR.bounds[0][0] - bL.bounds[1][0]), 4)}
    prof = {}
    for nm, m in (("panel_L", pL), ("panel_R", pR)):
        g = section(m, 1, 105.0, keep=[0, 2])
        rows = {}
        for x in (189.0, 190.0, 190.5, 191.5, 192.5, 193.0, 193.5):
            inter = g.intersection(LineString([(x, 50), (x, 60)]))
            rows[str(x)] = None if inter.is_empty else [r(v, 2) for v in (inter.bounds[1], inter.bounds[3])]
        prof[nm] = rows
    seam["tongue_profile_y105_x_z_range"] = prof
    out["seam"] = seam

    # --- угловые винты панели: отверстия в панели и втулки/резьба в корпусе
    pan_holes = list(pan_outer.interiors)
    screws = []
    for (sx, sy) in P04.PANEL_SCREWS:
        pt = Point(sx, sy)
        h = None
        for ring in pan_holes:
            pg = Polygon(ring)
            if pg.contains(pt) or pg.buffer(0.2).contains(pt):
                h = pg
                break
        screws.append({
            "xy": [sx, sy],
            "panel_hole": None if h is None else {"area_mm2": r(h.area, 2), "centroid": [r(h.centroid.x, 2), r(h.centroid.y, 2)],
                                                  "d_eff": r(2 * math.sqrt(h.area / math.pi), 2)},
        })
    out["panel_screws"] = screws

    # --- USB-C: окно в задней стенке (генезатор: X 346..356, Z 44..54, Y -1..3.5) vs вырез панели
    notch = None
    for g in (sd.geoms if sd.geom_type == "MultiPolygon" else [sd]):
        if g.bounds[1] < 5 and g.bounds[0] > 330:
            notch = g
    usb = {"body_window_x_346_356_z_44_54": True}
    if notch is not None:
        usb["panel_notch_bbox"] = [r(v, 2) for v in notch.bounds]
        usb["panel_notch_area_mm2"] = r(notch.area, 2)
    # тело: проверка пустоты/материала в окне на z=50, x=340..360, y=0.2..2
    body_z50 = sec_body(bL, bR, 50.0)
    probes = {}
    for x in (345.5, 346.5, 350.0, 352.0, 354.4, 355.5, 356.5):
        probes[str(x)] = bool(body_z50.contains(Point(x, 1.0)))
    usb["body_solid_at_z50_y1_by_x"] = probes
    out["usb_c"] = usb
    return out


# ============================================================================
POST_GROUPS = [
    ("keyL", [(32.0, 128.0), (72.0, 133.0), (107.0, 173.0), (137.0, 163.0)]),
    ("keyR", [(307.0, 118.0), (327.0, 118.0), (252.0, 168.0), (272.0, 173.0)]),
    ("encL", [(30.0, 46.0), (65.0, 46.0), (105.0, 46.0)]),
    ("encR", [(283.0, 46.0), (315.0, 46.0), (341.0, 46.0)]),
    ("fader", [(168.0, 163.0), (212.0, 163.0), (168.0, 194.0), (212.0, 194.0)]),
    ("jacks", [(136.0, 20.0), (246.0, 20.0)]),
    ("mems", [(114.0, 17.0)]),
    ("lcdAdp", [(156.0, 38.0), (224.0, 38.0), (156.0, 46.0), (224.0, 46.0)]),
]


def part_B_posts(body, bL, bR):
    out = {}
    mods = {m["id"]: m for m in MODEL["modules"]}
    posts = []
    for mid, lst in POST_GROUPS:
        for (x, y) in lst:
            posts.append({"board": mid, "x": x, "y": y, "kind": "module", "r_exp": 3.2, "top_exp": 39.4,
                          "z1": 20.0, "z2": 35.0, "hole_z": 39.0})
    for (x, y) in P.CORE_POSTS:
        posts.append({"board": "core", "x": x, "y": y, "kind": "core", "r_exp": 3.2, "top_exp": 12.0,
                      "z1": 8.0, "z2": 11.0, "hole_z": 11.5})
    for (x, y) in P.PWR2_POSTS:
        posts.append({"board": "pwr", "x": x, "y": y, "kind": "pwr", "r_exp": 2.8, "top_exp": 6.0,
                      "z1": 2.5, "z2": 5.0, "hole_z": 5.0})
    for (x, y) in P04.PANEL_SCREWS:
        posts.append({"board": "panel_screw", "x": x, "y": y, "kind": "panel", "r_exp": 4.0, "top_exp": 53.0,
                      "z1": 20.0, "z2": 45.0, "hole_z": 52.5})

    # --- ожидаемые списки из генератора (сверка параметров)
    exp_mod = sorted((round(float(x), 3), round(float(y), 3)) for x, y in P.MODULE_POSTS)
    got_mod = sorted((x, y) for mid, lst in POST_GROUPS if mid not in ("core", "pwr") for (x, y) in lst)
    out["generator_lists"] = {
        "MODULE_POSTS_n": len(P.MODULE_POSTS), "module_posts_in_audit_n": len(got_mod),
        "MODULE_POSTS_match": exp_mod == got_mod,
        "CORE_POSTS": P.CORE_POSTS, "PWR2_POSTS": P.PWR2_POSTS,
        "PANEL_SCREWS": P04.PANEL_SCREWS,
        "MODULE_POSTS_total": len(P.MODULE_POSTS) + len(P.CORE_POSTS) + len(P.PWR2_POSTS) + len(P04.PANEL_SCREWS),
    }

    # --- сечения тела на нужных z (одно сечение на уровень, посты вырезаются локально)
    levels = sorted({0.5, 2.5, 4.5, 5.0, 8.0, 11.0, 11.5, 20.0, 35.0, 39.0, 39.3, 45.0, 52.5, 52.9} |
                    {p["z1"] for p in posts} | {p["z2"] for p in posts} | {p["hole_z"] for p in posts})
    SEC = {}
    for z in levels:
        SEC[z] = sec_body(bL, bR, z)

    def local_region(z, x, y, rad):
        g = SEC[z].intersection(box(x - rad, y - rad, x + rad, y + rad))
        if g.is_empty:
            return None
        if g.geom_type == "MultiPolygon":
            # берём компоненту, ближайшую к центру
            comps = list(g.geoms)
            comps.sort(key=lambda c: c.centroid.distance(Point(x, y)))
            g = comps[0]
        return g

    # --- вершины для top_z
    V = np.asarray(body.vertices)
    res = []
    for p in posts:
        x, y, rad = p["x"], p["y"], p["r_exp"]
        rr = rad + 0.55
        m = (np.abs(V[:, 0] - x) <= rr) & (np.abs(V[:, 1] - y) <= rr) & (V[:, 2] > 0.5) & (V[:, 2] < 53.6)
        top_z = float(V[m, 2].max()) if m.any() else None
        z1 = p["z1"]
        z2 = p["z2"]
        g1 = local_region(z1, x, y, rad + 0.8)
        g2 = local_region(z2, x, y, rad + 0.8)
        gh = local_region(p["hole_z"], x, y, rad + 0.8)
        item = {"board": p["board"], "kind": p["kind"], "xy": [x, y], "top_z": r(top_z, 2),
                "top_exp": p["top_exp"], "top_err": r(None if top_z is None else top_z - p["top_exp"], 3)}
        if g1 is not None and g2 is not None:
            c1, c2 = g1.centroid, g2.centroid
            shift = math.hypot(c2.x - c1.x, c2.y - c1.y)
            tilt = math.degrees(math.atan2(shift, z2 - z1))
            item.update({"centroid_z1": [r(c1.x, 3), r(c1.y, 3)], "centroid_z2": [r(c2.x, 3), r(c2.y, 3)],
                         "shift_mm": r(shift, 3), "tilt_deg": r(tilt, 3),
                         "area_z1": r(g1.area, 2), "area_z2": r(g2.area, 2)})
            item["r_eff_z1"] = r(math.sqrt(g1.area / math.pi), 2)
        else:
            item.update({"shift_mm": None, "tilt_deg": None, "area_z1": None, "area_z2": None})
        if gh is not None:
            hole = None
            if gh.interiors:
                hr = max(gh.interiors, key=lambda h: Polygon(h).area)
                hp = Polygon(hr)
                hole = {"r_eff": r(math.sqrt(hp.area / math.pi), 2),
                        "centroid": [r(hp.centroid.x, 3), r(hp.centroid.y, 3)],
                        "offset_mm": r(hp.centroid.distance(Point(x, y)), 3)}
            item["hole"] = hole
            item["area_at_hole_z"] = r(gh.area, 2)
        else:
            item["hole"] = None
        # диск сверху: контакт с платой и нависание за контур
        disc = Point(x, y).buffer(rad, resolution=24)
        item["disc_area"] = r(disc.area, 2)
        poly = fp(mods[p["board"]]) if p["board"] in mods else None
        if poly is not None:
            ov = disc.intersection(poly)
            item["board_overlap_mm2"] = r(ov.area, 2)
            item["board_overhang_mm2"] = r(disc.area - ov.area, 2)
            item["inside_board"] = bool(poly.contains(Point(x, y)))
            item["dist_to_board_edge"] = r(poly.exterior.distance(Point(x, y)), 2)
        res.append(item)

    out["posts"] = res
    out["post_count"] = len(res)
    tilts = [p["tilt_deg"] for p in res if p.get("tilt_deg") is not None]
    out["tilt_max_deg"] = r(max(tilts) if tilts else None, 3)
    out["tilt_mean_deg"] = r(sum(tilts) / len(tilts) if tilts else None, 3)
    out["top_err_max_mm"] = r(max(abs(p["top_err"]) for p in res if p["top_err"] is not None), 3)

    # --- кластеризация верхних граней (z=39.4) — поиск «лишних»/наклонных стоек
    def top_clusters(zc, tol=0.03, nz_min=0.999, link=1.0):
        """Центроиды треугольников верхних граней -> связные компоненты (union-find)."""
        pts, areas = [], []
        for m in (bL, bR):
            F = m.faces
            n = m.face_normals
            v = m.vertices
            zf = v[F, 2]
            mask = (np.abs(zf - zc).max(axis=1) < tol) & (n[:, 2] > nz_min)
            tri = v[F[mask]]
            if len(tri):
                pts.append(tri.mean(axis=1))
                areas.append(np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1) / 2)
        if not pts:
            return [], 0.0
        pts = np.vstack(pts)
        areas = np.concatenate(areas)
        n = len(pts)
        parent = list(range(n))

        def find(a):
            while parent[a] != a:
                parent[a] = parent[parent[a]]
                a = parent[a]
            return a

        for i in range(n):
            d = np.linalg.norm(pts[i + 1:, :2] - pts[i, :2], axis=1)
            for j in np.nonzero(d <= link)[0]:
                ra, rb = find(i), find(i + 1 + int(j))
                if ra != rb:
                    parent[rb] = ra
        groups = {}
        for i in range(n):
            groups.setdefault(find(i), []).append(i)
        cl = []
        for idx in groups.values():
            ps = pts[idx]
            cl.append({"xy": [r(ps[:, 0].mean(), 2), r(ps[:, 1].mean(), 2)],
                       "area_mm2": r(float(areas[idx].sum()), 2),
                       "n_tris": len(idx),
                       "bbox": [r(float(ps[:, 0].min()), 1), r(float(ps[:, 1].min()), 1),
                                r(float(ps[:, 0].max()), 1), r(float(ps[:, 1].max()), 1)]})
        return cl, float(areas.sum())

    cl39, area39 = top_clusters(39.4)
    exp39 = [(x, y) for p in posts if p["kind"] == "module" for x, y in [(p["x"], p["y"])]]
    matched, unmatched_exp = [], []
    for (ex, ey) in exp39:
        d = min(((c["xy"][0] - ex) ** 2 + (c["xy"][1] - ey) ** 2) ** 0.5 for c in cl39) if cl39 else None
        (matched if d is not None and d < 0.4 else unmatched_exp).append((ex, ey, r(d, 2) if d is not None else None))
    extra = []
    for c in cl39:
        d = min(math.hypot(c["xy"][0] - ex, c["xy"][1] - ey) for ex, ey in exp39)
        if d > 0.4:
            extra.append({"xy": c["xy"], "area_mm2": c["area_mm2"], "d_nearest_expected": r(d, 2), "bbox": c["bbox"]})
    out["top_faces_z39_4"] = {"clusters": len(cl39), "expected": len(exp39), "matched_n": len(matched),
                              "matched": [(a, b) for a, b, _ in matched],
                              "unmatched_expected": unmatched_exp, "extra_clusters": extra,
                              "total_top_area_mm2": r(area39, 2),
                              "expected_annulus_area_mm2": r(25 * math.pi * (3.2 ** 2 - 2.3 ** 2), 2),
                              "max_center_err_mm": r(max((x[2] for x in matched if x[2] is not None), default=None), 3)}
    # наклонные верхние грани: 8°-стойка даёт nz=cos8°=0.9903; вертикальная — nz=1.0.
    # Считаем отдельно строгий 8°-диапазон (0.987..0.994) и «прочие наклонные» (0.97..0.999) — это
    # мелкие грани скруглений/вырезов, не стойки.
    incl8, inclother = [], []
    for m in (bL, bR):
        n = m.face_normals
        v = m.vertices
        c = v[m.faces].mean(axis=1)
        m8 = (n[:, 2] > 0.987) & (n[:, 2] < 0.994) & (c[:, 2] > 2.0) & (c[:, 2] < 53.5)
        mo = (n[:, 2] > 0.97) & (n[:, 2] <= 0.987) & (c[:, 2] > 2.0) & (c[:, 2] < 53.5)
        for cc in c[m8]:
            incl8.append([r(cc[0], 2), r(cc[1], 2), r(cc[2], 2), r(float(m8[m8][0, 2]) if False else 0.9903, 4)])
        for cc in c[mo]:
            inclother.append([r(cc[0], 2), r(cc[1], 2), r(cc[2], 2)])
    out["inclined_up_faces_5_53_5"] = {"count": len(incl8), "sample": incl8[:8],
                                       "other_tilted_faces_n": len(inclother), "other_sample": inclother[:4],
                                       "note": "8°-стойка даёт nz≈0.9903 (диапазон 0.987..0.994); у вертикальной nz=1.0"}
    out["inclined_8deg_faces_n"] = len(incl8)
    return out


# ============================================================================
def part_C_boards_cables(body, panel, bL, bR):
    out = {}
    mods = MODEL["modules"]
    meshes = {}
    for mod in mods:
        poly = fp(mod)
        z = mod["z"]
        meshes[mod["id"]] = ext(poly, z - 0.8, z + 0.8)
    out["boards"] = []
    for mod in mods:
        mid = mod["id"]
        poly = fp(mod)
        m = meshes[mid]
        z = mod["z"]
        item = {"id": mid, "z": z, "bottom": r(z - 0.8, 2), "top": r(z + 0.8, 2),
                "bbox": [r(v, 2) for v in m.bounds.ravel()], "footprint_area_mm2": r(poly.area, 1),
                "model_rect": [mod["x"], mod["y"], mod["w"], mod["h"]],
                "outline_bounds": [r(v, 2) for v in poly.bounds],
                "outline_area_mm2": r(poly.area, 1)}
        out["boards"].append(item)

    # --- пересечения плат с корпусом/панелью/между собой/батареей
    hits = []
    for mod in mods:
        mid = mod["id"]
        m = meshes[mid]
        for nm, obj in (("body", body), ("panel", panel)):
            if nm == "body":
                v1, b1 = vol_inter_ctx(m, bL, f"board {mid} vs body_L")
                v2, b2 = vol_inter_ctx(m, bR, f"board {mid} vs body_R")
                if v1 is None or v2 is None:
                    v, b = None, None
                else:
                    v = v1 + v2
                    b = b1 or b2
            else:
                v, b = vol_inter_ctx(m, obj, f"board {mid} vs {nm}")
            if v is None or v > 0.01:
                hits.append({"a": mid, "b": nm, "volume_mm3": None if v is None else r(v, 3),
                             "bbox": None if v is None else b})
    ids = [m["id"] for m in mods]
    for i in range(len(ids)):
        for j in range(i + 1, len(ids)):
            a, b = meshes[ids[i]], meshes[ids[j]]
            if ids[i] == "core" and ids[j] == "pwr":
                pass
            v, bb = vol_inter_ctx(a, b, f"board {ids[i]} vs board {ids[j]}")
            if v is None or v > 0.01:
                hits.append({"a": ids[i], "b": ids[j], "volume_mm3": None if v is None else r(v, 3),
                             "bbox": None if v is None else bb})
    # батарея 2×18650 (параметры params_v05) против плат
    cells = []
    for bx in P.BAT_X:
        c = trimesh.creation.cylinder(radius=P.BAT_D / 2, height=P.BAT_L, sections=48)
        c.apply_transform(trimesh.transformations.rotation_matrix(math.pi / 2, [1, 0, 0]))
        c.apply_translation([bx, (P.BAT_Y0 + P.BAT_Y1) / 2, P.BAT_Z0 + P.BAT_D / 2])
        cells.append(c)
    battery = trimesh.util.concatenate(cells)
    for mod in mods:
        v, bb = vol_inter_ctx(meshes[mod["id"]], battery, f"board {mod['id']} vs battery")
        if v is None or v > 0.01:
            hits.append({"a": mod["id"], "b": "battery", "volume_mm3": None if v is None else r(v, 3),
                         "bbox": None if v is None else bb})
    out["board_collisions"] = hits

    # --- все стойки: контакт с платой (площадь кольца/диска), батарея, рёбра, другие стойки
    support = {}
    for mid in ids:
        support[mid] = {"posts": 0, "contact_mm2": 0.0, "z_bottom": r(next(m["z"] for m in mods if m["id"] == mid) - 0.8, 2)}
    for p in LOG.items:
        pass
    return out, meshes, cells, battery


# ============================================================================
def part_B2_extra(body, bL, bR, meshes, cells, battery):
    """Стойки vs батарея/рёбра/другие стойки/клавиши; опора плат."""
    out = {}
    mods = {m["id"]: m for m in MODEL["modules"]}
    all_posts = []
    for mid, lst in POST_GROUPS:
        for (x, y) in lst:
            all_posts.append({"board": mid, "kind": "module", "x": x, "y": y, "r": 3.2, "z0": 1.2, "z1": 39.4})
    for (x, y) in P.CORE_POSTS:
        all_posts.append({"board": "core", "kind": "core", "x": x, "y": y, "r": 3.2, "z0": 1.2, "z1": 12.0})
    for (x, y) in P.PWR2_POSTS:
        all_posts.append({"board": "pwr", "kind": "pwr", "x": x, "y": y, "r": 2.8, "z0": 1.2, "z1": 6.0})
    for (x, y) in P04.PANEL_SCREWS:
        all_posts.append({"board": "panel_screw", "kind": "panel", "x": x, "y": y, "r": 4.0, "z0": 1.2, "z1": 53.0})

    # --- батарея: объём пересечения тела с банками + какие стойки внутри
    out["battery"] = {"cells_x": P.BAT_X, "d": P.BAT_D, "y": [P.BAT_Y0, P.BAT_Y1], "z": [P.BAT_Z0, P.BAT_Z0 + P.BAT_D]}
    per = []
    tot = 0.0
    batt_err = False
    for i, c in enumerate(cells):
        v1, b1 = vol_inter_ctx(bL, c, f"battery cell {i + 1} vs body_L")
        v2, b2 = vol_inter_ctx(bR, c, f"battery cell {i + 1} vs body_R")
        if v1 is None or v2 is None:
            v, bb = None, None
            batt_err = True
        else:
            v = v1 + v2
            bb = b1 or b2
            if b1 and b2 and b1 != b2:
                bb = [min(b1[0], b2[0]), min(b1[1], b2[1]), min(b1[2], b2[2]), max(b1[3], b2[3]), max(b1[4], b2[4]), max(b1[5], b2[5])]
            tot += v
        per.append({"cell": i + 1, "x": P.BAT_X[i], "volume_mm3": None if v is None else r(v, 3), "bbox": bb})
    out["battery"]["body_x_cell"] = per
    out["battery"]["body_x_battery_mm3"] = None if batt_err else r(tot, 3)
    out["battery"]["body_x_volume_error"] = batt_err
    out["battery"]["body_x_battery_bbox"] = [min(p["bbox"][0] for p in per if p["bbox"]), min(p["bbox"][1] for p in per if p["bbox"]), min(p["bbox"][2] for p in per if p["bbox"]), max(p["bbox"][3] for p in per if p["bbox"]), max(p["bbox"][4] for p in per if p["bbox"]), max(p["bbox"][5] for p in per if p["bbox"])] if any(p["bbox"] for p in per) else None
    hits = []
    post_cell_err = False
    for p in all_posts:
        cyl = trimesh.creation.cylinder(radius=p["r"], height=p["z1"] - p["z0"], sections=24)
        cyl.apply_translation([p["x"], p["y"], (p["z0"] + p["z1"]) / 2])
        for i, c in enumerate(cells):
            v, bb = vol_inter(cyl, c)
            if v is None:
                note_vol_error(f"post ({p['x']},{p['y']}) {p['board']} vs battery cell {i + 1}", bb)
                post_cell_err = True
            elif v > 0.01:
                hits.append({"post": [p["x"], p["y"]], "board": p["board"], "cell": i + 1,
                             "volume_mm3": r(v, 2), "bbox": bb})
    out["battery"]["post_x_cell"] = hits
    out["battery"]["post_x_cell_volume_error"] = post_cell_err
    # --- альтернативная высота: фактическое дно flat-light = 1.8 мм (LF в case_v05_light),
    #     а params_v05.BAT_Z0 = FLOOR_T = 3.0 (от P17, не обновлено под light-дно)
    LF = 1.8
    alt_cells = []
    for bx in P.BAT_X:
        c = trimesh.creation.cylinder(radius=P.BAT_D / 2, height=P.BAT_L, sections=48)
        c.apply_transform(trimesh.transformations.rotation_matrix(math.pi / 2, [1, 0, 0]))
        c.apply_translation([bx, (P.BAT_Y0 + P.BAT_Y1) / 2, LF + P.BAT_D / 2])
        alt_cells.append(c)
    alt_batt = trimesh.util.concatenate(alt_cells)
    av1, abb1 = vol_inter_ctx(bL, alt_batt, "battery(light-floor) vs body_L")
    av2, abb2 = vol_inter_ctx(bR, alt_batt, "battery(light-floor) vs body_R")
    alt_err = av1 is None or av2 is None
    av = None if alt_err else av1 + av2
    abb = None if alt_err else (abb1 or abb2)
    out["battery"]["light_floor_variant"] = {
        "note": "банки на дне flat-light z0=1.8 (как седла в case_v05_light: центр канала z=11.2, R=9.4)",
        "z": [LF, LF + P.BAT_D], "body_x_battery_mm3": None if av is None else r(av, 3), "bbox": abb,
        "volume_error": alt_err,
        "params_BAT_Z0": P.BAT_Z0, "params_FLOOR_T": P04.FLOOR_T, "light_floor_LF": LF,
        "saddle_channel_center_z": r(LF + P.BAT_D / 2 + 0.2, 2),
        "params_battery_center_z": r(P.BAT_Z0 + P.BAT_D / 2, 2),
        "saddle_mismatch_mm": r((P.BAT_Z0 + P.BAT_D / 2) - (LF + P.BAT_D / 2 + 0.2), 2),
    }
    alt_hits = []
    alt_post_err = False
    for p in all_posts:
        if p["board"] not in ("keyR",):
            continue
        cyl = trimesh.creation.cylinder(radius=p["r"], height=p["z1"] - p["z0"], sections=24)
        cyl.apply_translation([p["x"], p["y"], (p["z0"] + p["z1"]) / 2])
        for i, c in enumerate(alt_cells):
            v, bb = vol_inter(cyl, c)
            if v is None:
                note_vol_error(f"post ({p['x']},{p['y']}) keyR vs battery(light-floor) cell {i + 1}", bb)
                alt_post_err = True
            elif v > 0.01:
                alt_hits.append({"post": [p["x"], p["y"]], "cell": i + 1, "volume_mm3": r(v, 2), "bbox": bb})
    out["battery"]["light_floor_variant"]["post_x_cell"] = alt_hits
    out["battery"]["light_floor_variant"]["post_x_cell_volume_error"] = alt_post_err

    # --- рёбра (геометрия генератора): стеновые x=60,110,290,340 (y 1.4..6.2 и 203.8..208.6, z 1.2..53),
    #     локальные x=128,252 (y20..46), x=160,222 (y165..190), x=186,194 (y170..195), z 1.2..38
    ribs = []
    for x in (60.0, 110.0, 290.0, 340.0):
        for y0, y1 in ((1.4, 6.2), (203.8, 208.6)):
            ribs.append({"name": f"wall_x{x}", "rect": (x - 1, y0, x + 1, y1), "z": (1.2, 53.0)})
    for rx, ry0, ry1 in ((128.0, 20.0, 46.0), (252.0, 20.0, 46.0), (160.0, 165.0, 190.0),
                         (222.0, 165.0, 190.0), (186.0, 170.0, 195.0), (194.0, 170.0, 195.0)):
        ribs.append({"name": f"local_x{rx}", "rect": (rx - 1, ry0, rx + 1, ry1), "z": (1.2, 38.0)})
    rhits = []
    for p in all_posts:
        disc = Point(p["x"], p["y"]).buffer(p["r"], resolution=24)
        for rb in ribs:
            rp = box(*rb["rect"])
            if disc.intersects(rp) and min(p["z1"], rb["z"][1]) > max(p["z0"], rb["z"][0]) + 1e-6:
                rhits.append({"post": [p["x"], p["y"]], "board": p["board"], "rib": rb["name"],
                              "overlap_mm2": r(disc.intersection(rp).area, 3)})
    out["post_x_ribs"] = rhits

    # --- стойки между собой
    pairs = []
    for i in range(len(all_posts)):
        for j in range(i + 1, len(all_posts)):
            a, b = all_posts[i], all_posts[j]
            d = math.hypot(a["x"] - b["x"], a["y"] - b["y"])
            if d < a["r"] + b["r"] + 3.0:
                pairs.append({"a": [a["x"], a["y"]], "b": [b["x"], b["y"]], "d": r(d, 2),
                              "sum_r": r(a["r"] + b["r"], 2), "overlap": d < a["r"] + b["r"] - 1e-6,
                              "z_overlap": min(a["z1"], b["z1"]) > max(a["z0"], b["z0"])})
    out["post_pairs"] = pairs

    # --- стойки под клавишами/контролами (XY)
    keys = MODEL["keys"]
    encs = MODEL["encoders"]
    jacks = MODEL["jacks"]
    faders = MODEL["faders"]
    lcd = MODEL["lcd"]
    ctrl_hits = []
    for p in all_posts:
        if p["kind"] != "module":
            continue
        disc = Point(p["x"], p["y"]).buffer(p["r"], resolution=24)
        for k in keys:
            sw = rect(k["x"], k["y"], 14.0, 14.0, k["a"])
            kc = rect(k["x"], k["y"], 17.5, 16.5, k["a"])
            if disc.intersects(sw):
                ctrl_hits.append({"post": [p["x"], p["y"]], "board": p["board"], "control": k["id"],
                                  "kind": "switch_14x14", "overlap_mm2": r(disc.intersection(sw).area, 2)})
            elif disc.intersects(kc):
                ctrl_hits.append({"post": [p["x"], p["y"]], "board": p["board"], "control": k["id"],
                                  "kind": "keycap_17.5x16.5", "overlap_mm2": r(disc.intersection(kc).area, 2)})
        for e in encs:
            knob = Point(e["x"], e["y"]).buffer(7.0, resolution=32)
            if disc.intersects(knob):
                ctrl_hits.append({"post": [p["x"], p["y"]], "board": p["board"], "control": e["id"],
                                  "kind": "encoder_knob_d14", "overlap_mm2": r(disc.intersection(knob).area, 2)})
        for j in jacks:
            nut = Point(j["x"], j["y"]).buffer(5.4, resolution=32)
            if disc.intersects(nut):
                ctrl_hits.append({"post": [p["x"], p["y"]], "board": p["board"], "control": j["id"],
                                  "kind": "jack_nut_d10.8", "overlap_mm2": r(disc.intersection(nut).area, 2)})
        for f in faders:
            env = rect(f["x"], f["y"], 16.0, 75.0, 0.0)
            if disc.intersects(env):
                ctrl_hits.append({"post": [p["x"], p["y"]], "board": p["board"], "control": f["id"],
                                  "kind": "fader_rear_envelope_16x75", "overlap_mm2": r(disc.intersection(env).area, 2)})
        scr = rect(lcd["x"], lcd["y"], lcd["w"], lcd["h"], 0.0)
        if disc.intersects(scr):
            ctrl_hits.append({"post": [p["x"], p["y"]], "board": p["board"], "control": "LCD_opening",
                              "kind": "screen_opening_108x64.8", "overlap_mm2": r(disc.intersection(scr).area, 2)})
    out["post_x_controls"] = ctrl_hits

    # --- опора: площадь контакта каждой стойки с низом платы
    mods_by_fp = {m["id"]: fp(m) for m in MODEL["modules"]}
    sup = {}
    for mid, poly in mods_by_fp.items():
        z = mods[mid]["z"]
        bottom = z - 0.8
        sup[mid] = {"posts": [], "contact_area_mm2": 0.0, "bottom_z": r(bottom, 2), "post_tops": set()}
    for p in all_posts:
        if p["kind"] == "module":
            mid = p["board"]
        elif p["kind"] == "core":
            mid = "core"
        elif p["kind"] == "pwr":
            mid = "pwr"
        else:
            mid = None
        if mid is None:
            continue
        # площадь кольца (стойка с отверстием) в плоскости верха
        r_out = p["r"]
        if p["kind"] == "module":
            r_in = 2.3
        elif p["kind"] == "core":
            r_in = 1.65
        elif p["kind"] == "pwr":
            r_in = 1.35
        else:
            r_in = 0
        ring = Point(p["x"], p["y"]).buffer(r_out, resolution=32)
        if r_in:
            ring = ring.difference(Point(p["x"], p["y"]).buffer(r_in, resolution=32))
        poly = mods_by_fp[mid]
        area = ring.intersection(poly).area
        sup[mid]["posts"].append({"xy": [p["x"], p["y"]], "top": p["z1"], "r": r_out,
                                  "contact_mm2": r(area, 2), "ring_mm2": r(ring.area, 2)})
        sup[mid]["contact_area_mm2"] += area
        sup[mid]["post_tops"].add(p["z1"])
    for mid, s in sup.items():
        s["post_tops"] = sorted(s["post_tops"])
        s["contact_area_mm2"] = r(s["contact_area_mm2"], 2)
        s["n_posts"] = len(s["posts"])
        s["supported"] = bool(s["posts"]) and all(abs(t - s["bottom_z"]) < TOL_FIT for t in s["post_tops"])
    out["support"] = sup
    out["unsupported_or_partial"] = [mid for mid, s in sup.items() if not s["supported"] or s["contact_area_mm2"] < 20]
    return out


# ============================================================================
def part_C2_cables(meshes, cells, battery, body, panel):
    out = {}
    boards = meshes
    conns = MODEL["modConnectors"]
    cables = MODEL["modCables"]
    cboxes = {c["uid"]: conn_boxes(c) for c in conns}

    # --- разъёмы: коробки 3D по коду viewer.js
    conn_res = []
    conn_vol_error_count = 0
    for c in conns:
        boxes = cboxes[c["uid"]]
        zb = [min(b.bounds[0][2] for b in boxes), max(b.bounds[1][2] for b in boxes)]
        xb = [min(b.bounds[0][0] for b in boxes), max(b.bounds[1][0] for b in boxes)]
        yb = [min(b.bounds[0][1] for b in boxes), max(b.bounds[1][1] for b in boxes)]
        item = {"uid": c["uid"], "board": c["board"], "kind": c["kind"], "anchor": [c["x"], c["y"], c["z"]],
                "bbox": [r(xb[0]), r(yb[0]), r(zb[0]), r(xb[1]), r(yb[1]), r(zb[1])]}
        conn_vol_err = []
        own = boards.get(c["board"])
        if own is not None:
            vol, errs = sum_boxes_vs(boxes, own, f"connector {c['uid']} ({c['kind']}) vs own board {c['board']}")
            conn_vol_err += errs
            item["inter_own_board_mm3"] = None if errs else r(vol, 2)
            item["own_board_top"] = r(float(own.bounds[1][2]), 2)
            item["gap_to_own_board_top_mm"] = r(zb[0] - float(own.bounds[1][2]), 2)
        # прочие платы
        others = []
        for mid, bm in boards.items():
            if mid == c["board"]:
                continue
            vol, errs = sum_boxes_vs(boxes, bm, f"connector {c['uid']} ({c['kind']}) vs board {mid}")
            if errs:
                conn_vol_err += errs
                others.append({"board": mid, "volume_mm3": None, "volume_error": True})
            elif vol > 0.01:
                others.append({"board": mid, "volume_mm3": r(vol, 2)})
        item["inter_other_boards"] = others
        # корпус
        vb, errs = sum_boxes_vs(boxes, body, f"connector {c['uid']} ({c['kind']}) vs body")
        conn_vol_err += errs
        item["inter_body_mm3"] = None if errs else r(vb, 2)
        # панель
        vp, errs = sum_boxes_vs(boxes, panel, f"connector {c['uid']} ({c['kind']}) vs panel")
        conn_vol_err += errs
        item["inter_panel_mm3"] = None if errs else r(vp, 2)
        if conn_vol_err:
            item["volume_errors"] = conn_vol_err[:20]
            conn_vol_error_count += 1
        # опора на плату: пересечение XY с footprint
        fp_own = fp(next(m for m in MODEL["modules"] if m["id"] == c["board"]))
        foot = box(xb[0], yb[0], xb[1], yb[1])
        item["xy_overhang_mm2"] = r(max(0.0, foot.area - foot.intersection(fp_own).area), 2)
        conn_res.append(item)
    out["connectors"] = conn_res
    out["connector_volume_error_count"] = conn_vol_error_count

    # --- жгуты: капсулы по CatmullRom (40 сегментов, как TubeGeometry в viewer.js)
    cable_res = []
    cable_vol_error_count = 0
    for cb in cables:
        rad = R.get(cb["kind"], 1.4)
        pts_cat = catmull(cb["points"], 40)
        pts_str = np.asarray(cb["points"], float)
        item = {"id": cb["id"], "kind": cb["kind"], "radius": rad, "from": cb["from"], "to": cb["to"],
                "z_range": [r(float(pts_str[:, 2].min()), 2), r(float(pts_str[:, 2].max()), 2)],
                "z_range_catmull": [r(float(pts_cat[:, 2].min()), 2), r(float(pts_cat[:, 2].max()), 2)]}
        # против корпуса, панели, плат, батареи
        hits = []
        cvol_err = []
        for nm, obj in [("body", body), ("panel", panel)] + list(boards.items()) + [("battery", battery)]:
            vol = 0.0
            bb = None
            for i in range(len(pts_cat) - 1):
                cap = capsule(pts_cat[i], pts_cat[i + 1], rad)
                if cap is None:
                    continue
                v, b = vol_inter(cap, obj)
                if v is None:
                    cvol_err.append({"target": nm, "path": "catmull", "segment": i + 1, "error": b})
                    note_vol_error(f"cable {cb['id']} vs {nm} (catmull seg {i + 1})", b)
                    continue
                if v:
                    vol += v
                    if bb is None:
                        bb = b
                    else:
                        bb = [min(bb[0], b[0]), min(bb[1], b[1]), min(bb[2], b[2]),
                              max(bb[3], b[3]), max(bb[4], b[4]), max(bb[5], b[5])]
            if vol > 0.01:
                hits.append({"target": nm, "volume_mm3": r(vol, 3), "bbox": bb})
            # для «эталонного» сравнения со старым тестом — прямой полилинией
            if nm in ("body", "panel", "battery") or nm in boards:
                vol2 = 0.0
                for i in range(len(pts_str) - 1):
                    cap = capsule(pts_str[i], pts_str[i + 1], rad)
                    if cap is None:
                        continue
                    v, e2 = vol_inter(cap, obj)
                    if v is None:
                        cvol_err.append({"target": nm, "path": "straight", "segment": i + 1, "error": e2})
                        note_vol_error(f"cable {cb['id']} vs {nm} (straight seg {i + 1})", e2)
                        continue
                    if v:
                        vol2 += v
                if vol2 > 0.01:
                    item.setdefault("straight_hits", []).append({"target": nm, "volume_mm3": r(vol2, 3)})
        item["collisions"] = hits
        # против разъёмов: только чужие (свой коннектор — место стыковки)
        own = {cb["from"], cb["to"]}
        chits = []
        for c in conns:
            if c["uid"] in own:
                continue
            vol = 0.0
            for i in range(len(pts_cat) - 1):
                cap = capsule(pts_cat[i], pts_cat[i + 1], rad)
                if cap is None:
                    continue
                for b in cboxes[c["uid"]]:
                    v, e2 = vol_inter(cap, b)
                    if v is None:
                        cvol_err.append({"target": f"connector {c['uid']}", "path": "catmull", "segment": i + 1, "error": e2})
                        note_vol_error(f"cable {cb['id']} vs connector {c['uid']} (seg {i + 1})", e2)
                        continue
                    if v:
                        vol += v
            if vol > 0.01:
                chits.append({"connector": c["uid"], "volume_mm3": r(vol, 2)})
        item["collisions_foreign_connectors"] = chits
        if cvol_err:
            item["volume_errors"] = cvol_err[:20]
            cable_vol_error_count += len(cvol_err)
        cable_res.append(item)
    out["cables"] = cable_res
    out["cable_collision_count"] = sum(len(c["collisions"]) for c in cable_res)
    out["cable_foreign_connector_count"] = sum(len(c["collisions_foreign_connectors"]) for c in cable_res)
    out["cable_straight_collision_count"] = sum(len(c.get("straight_hits", [])) for c in cable_res)
    out["cable_volume_error_count"] = cable_vol_error_count

    # --- жгуты между собой: мин. расстояние осевых (Catmull, 80 точек) + булева проверка кандидатов
    samples = np.array([catmull(cb["points"], 80) for cb in cables])  # (n,81,3)
    n = len(cables)
    near = []
    pair_vol_error_count = 0
    for i in range(n):
        for j in range(i + 1, n):
            d = np.linalg.norm(samples[i][:, None, :] - samples[j][None, :, :], axis=2)
            dmin = float(d.min())
            need = R.get(cables[i]["kind"], 1.4) + R.get(cables[j]["kind"], 1.4)
            if dmin < need + 1.5:
                # булева проверка (CatmullRom, как TubeGeometry viewer.js)
                vol = 0.0
                bb = None
                pair_errs = []
                for a in range(40):
                    ca = capsule(samples[i][2 * a], samples[i][2 * a + 2], R.get(cables[i]["kind"], 1.4))
                    if ca is None:
                        continue
                    for b in range(40):
                        if abs(samples[i][2 * a + 1][2] - samples[j][2 * b + 1][2]) > need + 2:
                            continue
                        cb_ = capsule(samples[j][2 * b], samples[j][2 * b + 2], R.get(cables[j]["kind"], 1.4))
                        if cb_ is None:
                            continue
                        v, bbx = vol_inter(ca, cb_)
                        if v is None:
                            pair_errs.append({"segment_a": a + 1, "segment_b": b + 1, "error": bbx})
                            note_vol_error(f"cable pair {cables[i]['id']}×{cables[j]['id']} (seg {a + 1}/{b + 1})", bbx)
                            continue
                        if v:
                            vol += v
                            if bbx is not None:
                                bb = bbx if bb is None else [min(bb[0], bbx[0]), min(bb[1], bbx[1]), min(bb[2], bbx[2]),
                                                             max(bb[3], bbx[3]), max(bb[4], bbx[4]), max(bb[5], bbx[5])]
                pair_vol_error_count += len(pair_errs)
                # прямая полилиния (как в tools/test_3d_assembly.py) — для сравнения
                st = np.array([np.linspace(cables[i]["points"][a], cables[i]["points"][a + 1], 10, endpoint=False)
                               for a in range(len(cables[i]["points"]) - 1)]).reshape(-1, 3)
                st2 = np.array([np.linspace(cables[j]["points"][a], cables[j]["points"][a + 1], 10, endpoint=False)
                                for a in range(len(cables[j]["points"]) - 1)]).reshape(-1, 3)
                dstr = float(np.linalg.norm(st[:, None, :] - st2[None, :, :], axis=2).min())
                near.append({"a": cables[i]["id"], "b": cables[j]["id"], "centerline_min_mm": r(dmin, 2),
                             "straight_centerline_min_mm": r(dstr, 2), "sum_radius_mm": r(need, 2),
                             "overlap_volume_mm3": r(vol, 3), "bbox": bb,
                             "volume_error": bool(pair_errs), "volume_errors": pair_errs[:10]})
    out["cable_pairs"] = near
    out["cable_pairs_volume_error_count"] = pair_vol_error_count
    return out


# ============================================================================
def part_D_panel(body, panel, pL, pR, bL, bR):
    out = {}
    # z=54.8: выше шипа/паза (шов сплошной) и выше дна цековок-LCD; окна экрана/джеков/энкодеров изолированы.
    # z=53.4: сквозные отверстия (номинальные диаметры).
    s55 = sec_panel(pL, pR, 54.8)
    s53 = sec_panel(pL, pR, 53.4)
    pan = max(s55.geoms, key=lambda p: p.area) if s55.geom_type == "MultiPolygon" else s55
    pan53 = max(s53.geoms, key=lambda p: p.area) if s53.geom_type == "MultiPolygon" else s53
    holes = [Polygon(h) for h in pan.interiors]
    out["holes_total_z54_8"] = len(holes)
    out["holes_total_z53_4"] = len(pan53.interiors)
    used = set()

    def best_hole(x, y, maxd=8.0):
        best, bd = None, 1e9
        for i, h in enumerate(holes):
            d = h.centroid.distance(Point(x, y))
            if d < bd:
                best, bd = i, d
        if best is None or bd > maxd:
            return None, bd
        return best, bd

    def hole_info(h):
        bb = h.bounds
        return {"area_mm2": r(h.area, 2), "bbox": [r(v, 2) for v in bb], "centroid": [r(h.centroid.x, 2), r(h.centroid.y, 2)],
                "size": [r(bb[2] - bb[0], 2), r(bb[3] - bb[1], 2)], "d_eff": r(2 * math.sqrt(h.area / math.pi), 2)}

    def through_air(x, y):
        return not pan53.contains(Point(x, y))

    res = {k: [] for k in ("keys", "encoders", "jacks", "faders", "screen", "screws", "other")}
    # keys
    key_cover_max = 0.0
    key_cover_bad = []
    for k in MODEL["keys"]:
        i, d = best_hole(k["x"], k["y"], 5.0)
        if i is None:
            res["keys"].append({"id": k["id"], "matched": False, "offset_mm": r(d, 2)})
            continue
        used.add(i)
        h = holes[i]
        exp = rect(k["x"], k["y"], 14.0, 14.0, k["a"])
        kc = rect(k["x"], k["y"], 17.5, 16.5, k["a"])
        unc = h.difference(kc.buffer(0.02)).area
        key_cover_max = max(key_cover_max, unc)
        if unc > 0.01:
            key_cover_bad.append({"id": k["id"], "area_mm2": r(unc, 3)})
        res["keys"].append({"id": k["id"], "matched": True, "offset_mm": r(d, 3), "hole": hole_info(h),
                            "expected_14x14": r(exp.area, 2),
                            "hole_outside_expected_buf_mm2": r(h.difference(exp.buffer(0.25)).area, 3),
                            "expected_not_covered_mm2": r(exp.difference(h.buffer(0.25)).area, 3)})
    out["key_windows_covered_by_keycaps"] = {"count": len(MODEL["keys"]), "bad": key_cover_bad,
                                             "max_uncovered_mm2": r(key_cover_max, 3)}
    # encoders: на 54.8 — цековка Ø14.4×1.4 (KNOB_NUT_D), сквозное Ø7.2 (KNOB_HOLE)
    for e in MODEL["encoders"]:
        i, d = best_hole(e["x"], e["y"], 4.0)
        if i is None:
            res["encoders"].append({"id": e["id"], "matched": False, "offset_mm": r(d, 2)})
            continue
        used.add(i)
        h = holes[i]
        res["encoders"].append({"id": e["id"], "matched": True, "offset_mm": r(d, 3), "hole_z54_8": hole_info(h),
                                "through_air_z53_4": through_air(e["x"], e["y"]),
                                "spec_counterbore_d_mm": 14.4, "spec_through_d_mm": 7.2})
    # jacks: на 54.8 — цековка Ø8.2×1.5 (JACK_NUT_D), сквозное Ø6.2 (JACK_HOLE)
    for j in MODEL["jacks"]:
        i, d = best_hole(j["x"], j["y"], 4.0)
        if i is None:
            res["jacks"].append({"id": j["id"], "matched": False, "offset_mm": r(d, 2),
                                 "panel_solid_at_jack_center": bool(pan.contains(Point(j["x"], j["y"])))})
            continue
        used.add(i)
        res["jacks"].append({"id": j["id"], "matched": True, "offset_mm": r(d, 3), "hole_z54_8": hole_info(holes[i]),
                             "through_air_z53_4": through_air(j["x"], j["y"]),
                             "spec_counterbore_d_mm": 8.2, "spec_through_d_mm": 6.2, "spec_nut_d_mm": 8.0})
    # faders: сквозная щель 2.5×63, R1.25
    for f in MODEL["faders"]:
        i, d = best_hole(f["x"], f["y"], 5.0)
        if i is None:
            res["faders"].append({"id": f["id"], "matched": False, "offset_mm": r(d, 2)})
            continue
        used.add(i)
        h = holes[i]
        res["faders"].append({"id": f["id"], "matched": True, "offset_mm": r(d, 3), "hole": hole_info(h),
                              "size_err": [r(h.bounds[2] - h.bounds[0] - 2.5, 3), r(h.bounds[3] - h.bounds[1] - 63.0, 3)],
                              "through_air_z53_4": through_air(f["x"], f["y"])})
    # screen: сквозное окно 108×64.8 в (190,58.7), R2 (на 54.8 изолировано от шва)
    scr = [i for i, h in enumerate(holes) if h.area > 3000 and h.centroid.distance(Point(190.0, 58.7)) < 10]
    if scr:
        i = scr[0]
        used.add(i)
        h = holes[i]
        res["screen"].append({"matched": True, "hole": hole_info(h), "offset_mm": r(h.centroid.distance(Point(190.0, 58.7)), 3),
                              "spec_opening_108x64.8": True,
                              "size_err": [r(h.bounds[2] - h.bounds[0] - 108.0, 3), r(h.bounds[3] - h.bounds[1] - 64.8, 3)],
                              "through_air_z53_4": through_air(190.0, 58.7)})
    else:
        res["screen"].append({"matched": False, "panel_solid_at_lcd_center": bool(pan.contains(Point(190.0, 58.7)))})
    # screws: сквозное Ø3.3 + цековка/зенковка сверху 1.65
    for (sx, sy) in P04.PANEL_SCREWS:
        i, d = best_hole(sx, sy, 3.0)
        if i is None:
            res["screws"].append({"xy": [sx, sy], "matched": False, "d": r(d, 2)})
            continue
        used.add(i)
        res["screws"].append({"xy": [sx, sy], "matched": True, "offset_mm": r(d, 3), "hole_z54_8": hole_info(holes[i]),
                              "through_air_z53_4": through_air(sx, sy)})
    # other holes
    for i, h in enumerate(holes):
        if i in used:
            continue
        hi = hole_info(h)
        c = h.centroid
        if (abs(c.x - 132) < 0.5 or abs(c.x - 248) < 0.5) and (abs(c.y - 32.3) < 0.5 or abs(c.y - 85.1) < 0.5):
            hi["role"] = "LCD M2.5 mount hole (SCREEN_M25_POS)"
        if (abs(c.x - 169.1) < 0.5 or abs(c.x - 181.1) < 0.5 or abs(c.x - 198) < 0.5 or abs(c.x - 210) < 0.5) and \
                (abs(c.y - 117.0) < 0.5 or abs(c.y - 183.0) < 0.5):
            hi["role"] = "FADER M2.5 hole"
        if abs(c.x - 116) < 0.5 and abs(c.y - 10.5) < 0.5:
            hi["role"] = "MIC port"
        if abs(c.x - 122) < 0.5 and abs(c.y - 5.5) < 0.5:
            hi["role"] = "MIC LED"
        res["other"].append(hi)
    out["cutout_match"] = res
    out["cutouts_matched"] = len(used)

    # --- панель STL vs свежая генерация case_v04.build_panels() (в памяти, файлы не пишутся)
    try:
        import case_v04 as C04
        fL, fR = C04.build_panels()
        for m in (fL, fR):
            m.apply_translation([0, 0, -7.0])
        fresh = unary_union([section(fL, 2, 53.4), section(fR, 2, 53.4)])
        d = fresh.symmetric_difference(s53)
        parts = list(d.geoms) if d.geom_type == "MultiPolygon" else [d]
        out["panel_stl_vs_generator"] = {
            "shipped_stl_holes_at_53_4": len(pan53.interiors),
            "fresh_generated_holes_at_53_4": len(fresh.interiors) if fresh.geom_type == "Polygon" else len(list(max(fresh.geoms, key=lambda p: p.area).interiors)),
            "shipped_area_mm2": r(s53.area, 1), "fresh_area_mm2": r(fresh.area, 1),
            "symdiff_mm2": r(d.area, 2),
            "symdiff_parts": [{"area_mm2": r(g.area, 2), "bbox": [r(v, 2) for v in g.bounds]} for g in sorted(parts, key=lambda g: -g.area)[:6]],
            "lcd_opening_in_stl": not pan.contains(Point(190.0, 58.7)),
            "jacks_through_in_stl": sum(1 for j in MODEL["jacks"] if not pan.contains(Point(j["x"], j["y"]))),
            "note": "STL = свежая генерация + 2 отверстия микрофона (mic port Ø1.6 и LED), добавленные make_mic_v05; LCD-окно и 10 джеков в STL есть",
        }
    except Exception as e:  # noqa: BLE001
        out["panel_stl_vs_generator"] = {"error": type(e).__name__ + ": " + str(e)[:160]}

    # --- колпачки/клавиши: пересечения между собой, вылеты, выступы
    geoms = []
    for k in MODEL["keys"]:
        geoms.append((k["id"], rect(k["x"], k["y"], 17.5, 16.5, k["a"])))
    kov = []
    for i in range(len(geoms)):
        for j in range(i + 1, len(geoms)):
            if geoms[i][1].intersects(geoms[j][1]):
                a = geoms[i][1].intersection(geoms[j][1]).area
                if a > 1e-4:
                    kov.append({"a": geoms[i][0], "b": geoms[j][0], "area_mm2": r(a, 3)})
    out["keycap_overlaps"] = kov
    out["keycap_count"] = len(geoms)
    # выступы над панелью (z панели 53..56; верх панели 56)
    ztop = 56.0
    out["protrusion_above_panel_top_mm"] = {
        "keycap": {"top_z": r(ztop + 5.5, 2), "above_mm": 5.5, "note": "keycap_v17.stl, z=56.06..61.5"},
        "encoder_knob": {"top_z": 70.0, "above_mm": 14.0, "note": "viewer.js: group=63-7=56, body 12.5 + top 1.2, local 0..14.0"},
        "fader_cap": {"top_z": r(56 + 8.65, 2), "above_mm": 8.65, "note": "cap 8.5 at local 63+4.4 -> world 60.4±4.25"},
        "fader_label": {"top_z": r(56 + 9.75, 2), "above_mm": 9.75},
        "jack_nut": {"top_z": 57.8, "above_mm": 1.8, "note": "nut h=2 at world 56.8"},
        "screen": {"top_z": 56.62, "above_mm": 0.62, "note": "plane at local 63.62 -> world 56.62"},
        "screen_bezel": {"top_z": 56.55, "above_mm": 0.55, "note": "box 0.8 at local 63.15 -> 55.75..56.55"},
        "case_panel_total": {"top_z": 56.0, "above_mm": 0.0, "note": "body 53 + panel 3"},
        "overall_height_with_knobs_mm": 70.0,
        "overall_height_with_keys_mm": 61.5,
    }
    # --- POWER: вырез в STL vs model.json powerSwitch
    ps = MODEL.get("powerSwitch", {})
    body_z36 = sec_body(bL, bR, 36.0)
    # вырез X 310..328, Z 29..43 -> на z=36 пусто в x 310..328 при y 0..2
    empty_x = [x for x in range(308, 331) if not body_z36.contains(Point(x, 1.0))]
    out["power"] = {"cutout_generator_xyz": [310, 328, 29, 43], "empty_x_at_z36_y1": [min(empty_x), max(empty_x)] if empty_x else None,
                    "model_powerSwitch": ps,
                    "switch_bbox_from_viewer": [r(ps.get("x", 318) - 8.5), r(ps.get("y", -2) - 1.6), r(ps.get("z", 36) - 4.5),
                                                r(ps.get("x", 318) + 8.5), r(ps.get("y", -2) + 1.6), r(ps.get("z", 36) + 4.5)],
                    "note": "viewer: swBase Box(17,3.2,9) at (x,y,z); cutout center x=319,z=36; switch y=-2 (вне стенки y 0..2)"}
    # --- зазор плат до панели
    out["gap_board_to_panel_underside_mm"] = {"modules": r(53.0 - 41.0, 2), "core": r(53.0 - 13.6, 2), "pwr": r(53.0 - 7.6, 2)}
    # --- упр. элементы vs отверстия: сводка
    for grp in ("keys", "encoders", "jacks", "faders", "screen", "screws"):
        items = res[grp]
        matched = [x for x in items if x.get("matched")]
        offs = [x.get("offset_mm", 0) for x in matched if x.get("offset_mm") is not None]
        out.setdefault("summary", {})[grp] = {"n": len(items), "matched": len(matched),
                                              "max_offset_mm": r(max(offs), 3) if offs else None}
    return out


# ============================================================================
def part_E_consistency():
    out = {}
    # --- md5 (веб отдаёт только models из model.json: body_L/R, panel_L/R, keycap; foot в вебе не используется)
    files = ["body_L.stl", "body_R.stl", "panel_L.stl", "panel_R.stl", "foot.stl", "keycap_v17.stl"]
    shipped = ["body_L.stl", "body_R.stl", "panel_L.stl", "panel_R.stl", "keycap_v17.stl"]
    md = {}
    for f in files:
        a = os.path.join(STLF, f)
        b = os.path.join(VOUT, "models", f)
        md[f] = {"mech_md5": md5(a), "web_md5": md5(b) if os.path.exists(b) else None,
                 "equal": (os.path.exists(b) and md5(a) == md5(b)) if f in shipped else None,
                 "shipped_on_web": f in shipped}
    out["md5_stl"] = md
    # legacy B-light md5
    out["md5_legacy_b_light"] = {f: md5(os.path.join(STLB, f)) for f in ("body_L.stl", "body_R.stl")}
    # git HEAD~1 body STL md5 (что было на сайте до v0.71.0)
    try:
        prev = subprocess.check_output(["git", "show", "HEAD~1:docs/assets/virtual/models/body_L.stl"], cwd=REPO)
        cur = open(os.path.join(VOUT, "models", "body_L.stl"), "rb").read()
        out["git_prev_web_body_L"] = {"md5": hashlib.md5(prev).hexdigest(), "bytes": len(prev),
                                      "current_md5": hashlib.md5(cur).hexdigest(), "changed": prev != cur}
    except Exception as e:  # noqa: BLE001
        out["git_prev_web_body_L"] = {"error": str(e)[:120]}

    # --- matrix / params
    M = np.array(ASM["panel_matrix"])
    expM = np.array([[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, -7.0], [0, 0, 0, 1]])
    out["assembly_vs_model"] = {
        "matrix_equal": bool(np.allclose(M, expM)), "model_matrix_equal": bool(np.allclose(np.array(MODEL["panel_matrix"]), M)),
        "params": ASM["params"], "model_panel": MODEL["panel"], "model_case": MODEL["case"],
        "model_panel_underside_z": MODEL["panel_underside_z"],
        "model_angle_0": MODEL["panel"]["angle_deg"] == 0.0, "assembly_angle_0": ASM["params"]["angle_deg"] == 0.0,
        "panel_matrix_is_translate_z_minus7": bool(np.allclose(M, expM)),
        "h_total_56": ASM["params"]["h_front_total"] == 56.0 and MODEL["case"]["height_mm"] == 56.0,
    }
    # --- CORE/PWR coords vs board-fit/params
    bf_core = BF["CORE-2"]["outline"]; bf_pwr = BF["PWR-2"]["outline"]
    mb = MODEL["boards"]
    out["boards_vs_sources"] = {
        "core": {"model": [mb["core"]["x"], mb["core"]["y"], mb["core"]["w"], mb["core"]["h"]],
                 "board_fit": [bf_core["origin_world"][0], bf_core["origin_world"][1], bf_core["size"][0], bf_core["size"][1]],
                 "params": [P.CORE_X0, P.CORE_Y0, P.CORE_W, P.CORE_D]},
        "pwr": {"model": [mb["pwr"]["x"], mb["pwr"]["y"], mb["pwr"]["w"], mb["pwr"]["h"]],
                "board_fit": [bf_pwr["origin_world"][0], bf_pwr["origin_world"][1], bf_pwr["size"][0], bf_pwr["size"][1]],
                "params": [P.PWR2_X0, P.PWR2_Y0, P.PWR2_W, P.PWR2_D]},
        "panel2_legacy": {"model": [[mb["panelL"]["x"], mb["panelL"]["y"], mb["panelL"]["w"], mb["panelL"]["h"]],
                                    [mb["panelR"]["x"], mb["panelR"]["y"], mb["panelR"]["w"], mb["panelR"]["h"]]],
                          "board_fit": [BF["PANEL-2-left"]["outline"]["origin_world"] + BF["PANEL-2-left"]["outline"]["size"],
                                        BF["PANEL-2-right"]["outline"]["origin_world"] + BF["PANEL-2-right"]["outline"]["size"]]},
    }
    # module outlines: KEY-L/R matches keyboardOutlines bbox?
    mods = {m["id"]: m for m in MODEL["modules"]}
    ko = MODEL["keyboardOutlines"]
    out["key_outlines"] = {}
    for mid, key in (("keyL", "left"), ("keyR", "right")):
        p = Polygon(ko[key])
        b = p.bounds
        m = mods[mid]
        out["key_outlines"][mid] = {"outline_bounds": [r(v, 2) for v in b], "model_rect_bounds": [m["x"], m["y"], m["x"] + m["w"], m["y"] + m["h"]],
                                    "max_bound_err_mm": r(max(abs(b[0] - m["x"]), abs(b[1] - m["y"]), abs(b[2] - (m["x"] + m["w"])), abs(b[3] - (m["y"] + m["h"]))), 3),
                                    "area_mm2": r(p.area, 1), "points": len(ko[key])}
    # --- generator STL metadata (assembly parts) vs real STL
    parts = ASM["parts"]
    out["stl_meta"] = {}
    for f in files:
        m = trimesh.load(os.path.join(STLF, f), force="mesh")
        b = m.bounds
        meta = parts.get(f[:-4], {})
        out["stl_meta"][f] = {"bounds": [[r(v) for v in b[0]], [r(v) for v in b[1]]],
                              "meta_min": meta.get("min"), "meta_max": meta.get("max"),
                              "watertight": bool(m.is_watertight), "meta_watertight": meta.get("watertight"),
                              "volume": r(m.volume, 1), "meta_volume": meta.get("volume_mm3")}
    # --- viewer.js cache busting + BUILD: отдельно релиз HEAD (v0.71.0) и текущее рабочее дерево
    def gitfile(rel):
        try:
            return subprocess.check_output(["git", "show", "HEAD:" + rel], cwd=REPO, text=True, stderr=subprocess.DEVNULL)
        except Exception:  # noqa: BLE001
            return ""

    vj = open(os.path.join(REPO, "docs", "assets", "virtual", "viewer.js"), encoding="utf-8").read()
    idx = open(os.path.join(REPO, "docs", "virtual", "index.html"), encoding="utf-8").read()
    en = open(os.path.join(REPO, "docs", "en", "virtual", "index.html"), encoding="utf-8").read()
    ver = open(os.path.join(REPO, "VERSION")).read().strip()
    head_vj = gitfile("docs/assets/virtual/viewer.js")
    head_idx = gitfile("docs/virtual/index.html")
    head_en = gitfile("docs/en/virtual/index.html")
    head_ng = gitfile("deploy/nginx/bukifon-site.inc")
    head_bva = gitfile("tools/build_virtual_assets.py")
    head_sha = subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=REPO, text=True).strip()
    dirty = subprocess.check_output(["git", "status", "--porcelain"], cwd=REPO, text=True).strip().splitlines()

    def cache_info(vj_, idx_):
        build = re.search(r"BUILD\s*=\s*new URL\(import\.meta\.url\)\.searchParams\.get\('v'\)\s*\|\|\s*'([^']+)'", vj_)
        return {
            "viewer_BUILD_default": build.group(1) if build else None,
            "viewer_has_bust": "bust(" in vj_,
            "model_fetch_busted": "bust(A + 'model.json')" in vj_ or "bust(A+'model.json')" in vj_,
            "stl_load_busted": bool(re.search(r"loadSTL\(bust\(", vj_)),
            "index_script_src": re.findall(r'<script[^>]*src="([^"]+)"', idx_),
            "index_has_v_on_viewer": bool(re.search(r'viewer\.js\?v=', idx_)),
            "meta_no_cache": bool(re.search(r'http-equiv="Cache-Control"', idx_)),
        }

    out["snapshot"] = {"HEAD": head_sha, "VERSION": ver, "working_tree_dirty_files": dirty}
    out["cache"] = {
        "release_HEAD_v0_71_0": cache_info(head_vj, head_idx),
        "working_tree_now": cache_info(vj, idx),
        "nginx_HEAD_has_short_cache": bool(re.search(r"expires\s+-1|no-store|no-cache", head_ng)),
        "nginx_HEAD_expires_7d_for_images_only": "expires 7d" in head_ng,
        "version_vs_working_BUILD": {"VERSION": ver,
                                     "BUILD_default": cache_info(vj, idx)["viewer_BUILD_default"],
                                     "match": cache_info(vj, idx)["viewer_BUILD_default"] == ver},
    }

    # --- устаревшие строки в index.html (HEAD = то, что реально в релизе v0.71.0)
    def stale(txt):
        res = []
        for pat in (r"B-light", r"не сделан", r"legacy", r"8°", r"render-iso-gpu", r"bukifon-b-light-assembly"):
            for m in re.finditer(pat, txt):
                s = max(0, m.start() - 60)
                res.append({"pat": pat, "ctx": txt[s:m.end() + 70].replace("\n", " ")[:190]})
        return res

    out["index_stale"] = {"release_HEAD_ru": stale(head_idx)[:12], "release_HEAD_en": stale(head_en)[:12],
                          "working_ru": stale(idx)[:8]}
    out["index_stale_counts"] = {"release_HEAD_ru": len(stale(head_idx)), "release_HEAD_en": len(stale(head_en)),
                                 "working_ru": len(stale(idx))}

    # --- build_virtual_assets.py — legacy? (HEAD и рабочее дерево)
    bva = open(os.path.join(REPO, "tools", "build_virtual_assets.py"), encoding="utf-8").read()

    def bva_info(t):
        return {
            "panel_angle_8": '"angle_deg": 8.0' in t,
            "copies_from_B_light": "stl_v05_B_light" in t,
            "panel_matrix_from_B_light": "assembly_v05_B_light.json" in t,
            "generates_modules": ("modCables" in t) or ("keyboardOutlines" in t),
            "note": "если запустить — перезапишет model.json на 8°/B-light/4 платы",
        }

    out["build_virtual_assets"] = {"release_HEAD": bva_info(head_bva), "working_tree": bva_info(bva)}
    # --- legacy 8°-ассеты в репозитории/на сайте
    legacy = []
    for pat, base in (("bukifon-b-light-assembly", os.path.join(REPO, "docs", "assets", "virtual")), ("render-iso-gpu", os.path.join(REPO, "docs", "assets", "virtual")), ("page.jpg", os.path.join(REPO, "docs", "assets", "virtual", "renders")),
                      ("stl_v05_B_light", os.path.join(REPO, "mechanical")), ("preview_v05_B_light", os.path.join(REPO, "mechanical"))):
        for root, dirs, files in os.walk(base):
            for f in files:
                if pat in f:
                    legacy.append(os.path.relpath(os.path.join(root, f), ROOT))
    out["legacy_assets"] = [x for x in legacy if not x.endswith(".pyc")][:40]
    # linked on page
    out["legacy_linked_on_page"] = {
        "release_HEAD": sorted(set(re.findall(r'href="([^"]*(?:blend|glb|render-iso-gpu)[^"]*)"', head_idx))),
        "working_tree": sorted(set(re.findall(r'href="([^"]*(?:blend|glb|render-iso-gpu)[^"]*)"', idx))),
    }
    out["og_image_release_HEAD"] = re.findall(r'property="og:image" content="([^"]+)"', head_idx)
    # --- B-light (8°) объяснение жалоб: наклонные стойки и несовпадение панели/стенок
    try:
        bbl = load("body_L", STLB)
        bbr = load("body_R", STLB)
        pbl = load("panel_L", STLB)
        pbr = load("panel_R", STLB)
        Mb = np.array(ASM_B["panel_matrix"])
        for m in (pbl, pbr):
            m.apply_transform(Mb)
        bb = trimesh.util.concatenate([bbl, bbr])
        bp = trimesh.util.concatenate([pbl, pbr])
        # наклонные верхние грани (8°) в B-light
        incl = 0
        for m in (bbl, bbr):
            n = m.face_normals
            c = m.vertices[m.faces].mean(axis=1)
            mask = (n[:, 2] > 0.97) & (n[:, 2] < 0.999) & (c[:, 2] > 5) & (c[:, 2] < 60)
            incl += int(mask.sum())
        # панель B-light: Y-габарит vs стенки 0..210
        pb = bp.bounds
        bbounds = bb.bounds
        # незакрытая кромка стенок: верхняя грань тела (наклонная) vs проекция панели
        btop = face_region([bbl, bbr], 0, +1)  # заглушка
        res = {"assembly_B_params": ASM_B["params"],
               "body_bounds": [[r(v, 2) for v in bbounds[0]], [r(v, 2) for v in bbounds[1]]],
               "panel_bounds_placed": [[r(v, 2) for v in pb[0]], [r(v, 2) for v in pb[1]]],
               "panel_y_extent_mm": r(float(pb[1][1] - pb[0][1]), 2), "body_y_extent_mm": r(float(bbounds[1][1] - bbounds[0][1]), 2),
               "panel_y_short_at_rear_mm": r(float(pb[0][1] - bbounds[0][1]), 2),
               "panel_y_short_at_front_mm": r(float(bbounds[1][1] - pb[1][1]), 2),
               "inclined_up_faces_count": incl,
               "example_8deg_nz": r(math.cos(math.radians(8.0)), 4),
               "body_volume_mm3": r(bb.volume, 1), "panel_volume_mm3": r(bp.volume, 1)}
        # незакрытая панелью кромка стенок в XY (оценка по проекции): полоса стенки 2 мм
        sb = unary_union([section(bbl, 2, 20.0), section(bbr, 2, 20.0)])
        sb = max(sb.geoms, key=lambda p: p.area) if sb.geom_type == "MultiPolygon" else sb
        outer_b = Polygon(sb.exterior)
        rim_b = outer_b.difference(outer_b.buffer(-2.05))
        proj = box(0.0, float(pb[0][1]), 380.0, float(pb[1][1]))
        unc = rim_b.difference(proj)
        res["rim_area_body_mm2"] = r(rim_b.area, 1)
        res["rim_not_covered_by_panel_projection_mm2"] = r(unc.area, 1)
        res["rim_uncovered_rear_strip_y_lt_panel_min_mm2"] = r(unc.intersection(box(0, 0, 380, float(pb[0][1]))).area, 1)
        res["rim_uncovered_front_strip_y_gt_panel_max_mm2"] = r(unc.intersection(box(0, float(pb[1][1]), 380, 210)).area, 1)
        # наклонные стойки: верхние грани z в 36..63 с нормалью ~8°
        tops = []
        for m in (bbl, bbr):
            n = m.face_normals
            c = m.vertices[m.faces].mean(axis=1)
            mask = (n[:, 2] > 0.985) & (n[:, 2] < 0.995)
            for cc, nn in zip(c[mask], n[mask]):
                tops.append([r(cc[0], 2), r(cc[1], 2), r(cc[2], 2), r(float(nn[2]), 4)])
        res["inclined_top_faces_sample"] = tops[:6]
        res["inclined_top_faces_n"] = len(tops)
        out["b_light_8deg"] = res
    except Exception as e:  # noqa: BLE001
        out["b_light_8deg"] = {"error": type(e).__name__ + ": " + str(e)[:200]}
    return out


# ============================================================================
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", default="")
    ap.add_argument("--skip-cables", action="store_true")
    ap.add_argument("--ref", default="", help="git-снапшот для аудита (напр. HEAD = v0.71.0); данные берутся из git archive, рабочее дерево не трогается")
    args = ap.parse_args()

    global ROOT, STLF, STLB, VOUT, MODEL, ASM, ASM_B, SPEC, BFIT, BF, P, P04
    snap = None
    if args.ref:
        import tarfile, tempfile, io
        snap = tempfile.mkdtemp(prefix="bukifon_audit_")
        paths = ["mechanical/generator", "mechanical/stl_v05_F_light", "mechanical/stl_v05_B_light",
                 "mechanical/board-fit", "mechanical/legacy", "spec",
                 "docs/assets/virtual/model.json", "docs/assets/virtual/models"]
        arc = subprocess.check_output(["git", "archive", args.ref, "--"] + paths, cwd=REPO)
        with tarfile.open(fileobj=io.BytesIO(arc)) as tf:
            tf.extractall(snap)
        ROOT = snap
        STLF = os.path.join(ROOT, "mechanical", "stl_v05_F_light")
        STLB = os.path.join(ROOT, "mechanical", "stl_v05_B_light")
        VOUT = os.path.join(ROOT, "docs", "assets", "virtual")
        MODEL = json.load(open(os.path.join(VOUT, "model.json"), encoding="utf-8"))
        ASM = json.load(open(os.path.join(ROOT, "mechanical", "generator", "assembly_v05_F_light.json"), encoding="utf-8"))
        ASM_B = json.load(open(os.path.join(ROOT, "mechanical", "generator", "assembly_v05_B_light.json"), encoding="utf-8"))
        SPEC = json.load(open(os.path.join(ROOT, "spec", "panel-spec-v0.4.json"), encoding="utf-8"))
        BFIT = json.load(open(os.path.join(ROOT, "mechanical", "board-fit", "board-spec.json"), encoding="utf-8"))
        BF = {b["id"]: b for b in BFIT["boards"]}
        sys.path.insert(0, os.path.join(ROOT, "mechanical", "generator"))
        for mod in ("params_v04", "params_v05", "params_v17"):
            sys.modules.pop(mod, None)
        import params_v04 as _p04
        import params_v05 as _p05
        P04, P = _p04, _p05

    res = {"meta": {"variant": "F flat-light 0° 56 мм", "version": open(os.path.join(REPO, "VERSION")).read().strip(),
                    "audit_ref": args.ref or "working-tree",
                    "role": "diagnostic (not acceptance; приёмка — tools/test_3d_assembly.py --strict)",
                    "cables_checked": not args.skip_cables,
                    "data_root": ROOT, "repo_root": REPO,
                    "resources": {"trimesh": trimesh.__version__, "shapely": shapely.__version__, "numpy": np.__version__}}}

    bL = load("body_L")
    bR = load("body_R")
    pLraw = load("panel_L")
    pRraw = load("panel_R")
    M = np.array(ASM["panel_matrix"])
    pL = pLraw.copy()
    pR = pRraw.copy()
    pL.apply_transform(M)
    pR.apply_transform(M)
    body = trimesh.util.concatenate([bL, bR])
    panel = trimesh.util.concatenate([pL, pR])

    res["A_fit"] = part_A_fit(bL, bR, pL, pR, body, panel)
    res["B_posts"] = part_B_posts(body, bL, bR)
    bc, meshes, cells, battery = part_C_boards_cables(body, panel, bL, bR)
    res["C_boards"] = bc
    res["B2_posts_extra"] = part_B2_extra(body, bL, bR, meshes, cells, battery)
    if not args.skip_cables:
        res["C2_cables_connectors"] = part_C2_cables(meshes, cells, battery, body, panel)
    res["D_panel"] = part_D_panel(body, panel, pL, pR, bL, bR)
    res["E_consistency_legacy"] = part_E_consistency()

    # --- краткая сводка PASS/FAIL по A-E
    A = res["A_fit"]
    a_main = (abs(A["contact"]["vertical_gap_mm"]) <= 0.01 and A["booleans"]["body_x_panel_mm3"] == 0
              and A["contact"]["rim_cover_ratio"] >= 0.998 and A["booleans"]["bodyL_x_bodyR_mm3"] == 0
              and A["booleans"]["panelL_x_panelR_mm3"] == 0)
    a_usb = A["outline"]["max_mm"]
    B = res["B_posts"]
    tf = B["top_faces_z39_4"]
    b_vert = (B["tilt_max_deg"] is not None and B["tilt_max_deg"] < 0.1 and B["top_err_max_mm"] < 0.05
              and tf["clusters"] == tf["expected"] == tf["matched_n"]
              and B["inclined_up_faces_5_53_5"]["count"] == 0)
    B2 = res["B2_posts_extra"]
    bey = B2["battery"]
    b_batt_ok = (bey["body_x_battery_mm3"] is not None and bey["body_x_battery_mm3"] < 0.01
                 and not bey.get("body_x_volume_error") and not bey.get("post_x_cell_volume_error")
                 and not bey["post_x_cell"])
    b_ctrl_ok = len(B2["post_x_controls"]) == 0
    b_ribs_ok = len(B2["post_x_ribs"]) == 0
    mems_sup = B2["support"]["mems"]
    b_sup_ok = all(v["supported"] for v in B2["support"].values())
    C = res["C_boards"]
    c_ok = len(C["board_collisions"]) == 0
    C2 = res.get("C2_cables_connectors", {})
    if C2:
        c2_ok = (C2.get("cable_collision_count", 0) == 0 and C2.get("cable_foreign_connector_count", 0) == 0
                 and not C2.get("cable_pairs")
                 and C2.get("cable_volume_error_count", 0) == 0
                 and C2.get("cable_pairs_volume_error_count", 0) == 0
                 and C2.get("connector_volume_error_count", 0) == 0)
        c2_verdict = "PASS" if c2_ok else "FAIL"
    else:
        c2_ok = False
        c2_verdict = "SKIPPED (--skip-cables) — не проверено (не PASS)"
    D = res["D_panel"]
    d_ok = (len(D["keycap_overlaps"]) == 0 and D["cutouts_matched"] >= 42 + 16 + 10 + 2 + 1 + 4
            and D["summary"]["keys"]["matched"] == 42 and D["summary"]["encoders"]["matched"] == 16
            and D["summary"]["jacks"]["matched"] == 10 and D["summary"]["screen"]["matched"] == 1)
    E = res["E_consistency_legacy"]
    e_md5_ok = all(v["equal"] for v in E["md5_stl"].values() if v["equal"] is not None)
    e_ok = e_md5_ok and E["assembly_vs_model"]["matrix_equal"]
    cw = E["cache"]["working_tree_now"]
    cache_ok = bool(cw.get("viewer_has_bust") and cw.get("model_fetch_busted") and cw.get("stl_load_busted")
                    and cw.get("index_has_v_on_viewer") and E["cache"]["version_vs_working_BUILD"]["match"])
    bva8 = bool(E.get("build_virtual_assets", {}).get("working_tree", {}).get("panel_angle_8"))
    e_cache_verdict = ("PASS" if cache_ok else "FAIL/WARN — cache-busting неполный (см. E.cache)")
    if bva8:
        e_cache_verdict += "; WARN: tools/build_virtual_assets.py всё ещё 8°/B-light — не запускать (перезапишет model.json)"
    res["volume_errors"] = VOL_ERRORS
    integrity = "PASS" if not VOL_ERRORS else "ERROR: %d ошибок вычисления объёма (не 0.0) — не PASS, не принимать" % len(VOL_ERRORS)
    res["verdict"] = {
        "audit_integrity": integrity,
        "A_fit_body_panel": "PASS" if a_main else "FAIL",
        "A_usb_window": "WARN" if a_usb > 0.5 else "PASS",
        "A_usb_window_symdiff_mm2": a_usb,
        "B_posts_vertical_heights_count": "PASS" if b_vert else "FAIL",
        "B_posts_battery": "PASS" if b_batt_ok else "FAIL",
        "B_posts_controls_keys": "PASS" if b_ctrl_ok else "FAIL",
        "B_posts_ribs": "PASS" if b_ribs_ok else "FAIL",
        "B_posts_board_support": ("PASS" if b_sup_ok else "FAIL") if not (len(B2["unsupported_or_partial"]) == 1 and B2["unsupported_or_partial"][0] == "mems" and b_sup_ok) else "PASS (WARN: MEMS — частичная опора)",
        "C_boards": "PASS" if c_ok else "FAIL",
        "C_cables_connectors": c2_verdict,
        "D_panel_cutouts_and_keys": "PASS" if d_ok else "FAIL",
        "E_consistency_md5_matrix": "PASS" if e_ok else "FAIL",
        "E_cache_legacy": e_cache_verdict,
    }

    txt = json.dumps(res, ensure_ascii=False, indent=1, default=lambda o: None)
    if args.json:
        open(args.json, "w", encoding="utf-8").write(txt)
    # компактная сводка в stdout
    print("=" * 78)
    print("БУКИФОН · независимый 3D-аудит · flat-light F 0°/56 мм · v" + res["meta"]["version"])
    print("Диагностический отчёт (не приёмка); приёмка — tools/test_3d_assembly.py --strict.")
    print("=" * 78)
    print(json.dumps(res["verdict"], ensure_ascii=False, indent=1))
    if not C2:
        print("ВНИМАНИЕ: --skip-cables — жгуты/разъёмы не проверялись (C_cables_connectors = SKIPPED, не PASS).")
    print("\n--- A: стык body/panel")
    print(json.dumps({k: A[k] for k in ("outline", "contact", "booleans", "seam", "usb_c")}, ensure_ascii=False, indent=1)[:2600])
    print("\n--- B: стойки (сводка)")
    print(json.dumps({"post_count": B["post_count"], "tilt_max_deg": B["tilt_max_deg"], "top_err_max_mm": B["top_err_max_mm"],
                      "top_faces_z39_4": {k: v for k, v in tf.items() if k not in ("matched", "extra_clusters")},
                      "extra": len(tf["extra_clusters"]), "inclined_up_faces_5_53_5": B["inclined_up_faces_5_53_5"]}, ensure_ascii=False, indent=1)[:1600])
    print(json.dumps({"battery": B2["battery"], "post_x_ribs": B2["post_x_ribs"], "post_x_controls": B2["post_x_controls"],
                      "unsupported_or_partial": B2["unsupported_or_partial"],
                      "support": {k: {"n_posts": v["n_posts"], "contact_mm2": v["contact_area_mm2"], "supported": v["supported"]} for k, v in B2["support"].items()}}, ensure_ascii=False, indent=1)[:3000])
    print("\n--- C: платы")
    print(json.dumps({"board_collisions": C["board_collisions"]}, ensure_ascii=False)[:1200])
    if C2:
        print("\n--- C2: жгуты/разъёмы")
        print(json.dumps({"cable_collision_count": C2["cable_collision_count"], "cable_straight_collision_count": C2["cable_straight_collision_count"],
                          "cable_foreign_connector_count": C2["cable_foreign_connector_count"],
                          "cable_volume_error_count": C2.get("cable_volume_error_count", 0),
                          "cable_pairs_volume_error_count": C2.get("cable_pairs_volume_error_count", 0),
                          "connector_volume_error_count": C2.get("connector_volume_error_count", 0),
                          "cables": [{"id": c["id"], "collisions": c["collisions"], "straight": c.get("straight_hits"),
                                      "foreign_conn": c["collisions_foreign_connectors"]} for c in C2["cables"]],
                          "cable_pairs": C2["cable_pairs"]}, ensure_ascii=False, indent=1)[:4000])
        print("connectors:", json.dumps([{k: c[k] for k in ("uid", "board", "kind", "inter_own_board_mm3", "gap_to_own_board_top_mm", "inter_body_mm3", "inter_panel_mm3", "inter_other_boards", "xy_overhang_mm2")} for c in C2["connectors"]], ensure_ascii=False)[:2600])
    print("\n--- D: панель")
    print(json.dumps({"holes_total_z54_8": D["holes_total_z54_8"], "holes_total_z53_4": D["holes_total_z53_4"], "cutouts_matched": D["cutouts_matched"], "summary": D["summary"],
                      "keycap_overlaps": D["keycap_overlaps"], "key_windows_covered_by_keycaps": D["key_windows_covered_by_keycaps"],
                      "panel_stl_vs_generator": D.get("panel_stl_vs_generator"), "power": D["power"]}, ensure_ascii=False, indent=1)[:2400])
    print("protrusion:", json.dumps(D["protrusion_above_panel_top_mm"], ensure_ascii=False)[:900])
    print("errors_in_cutouts:", json.dumps({k: [x for x in D["cutout_match"][k] if not x.get("matched")] for k in ("keys", "encoders", "jacks", "faders", "screws")}, ensure_ascii=False)[:1200])
    print("\n--- E: согласованность/кэш/legacy")
    print(json.dumps({"md5_stl": E["md5_stl"], "md5_legacy_b_light": E["md5_legacy_b_light"], "git_prev_web_body_L": E["git_prev_web_body_L"],
                      "assembly_vs_model": E["assembly_vs_model"], "key_outlines": E["key_outlines"],
                      "cache": E["cache"], "index_stale_counts": E["index_stale_counts"],
                      "build_virtual_assets": E["build_virtual_assets"], "legacy_linked_on_page": E["legacy_linked_on_page"],
                      "og_image_release_HEAD": E.get("og_image_release_HEAD"),
                      "b_light_8deg": E.get("b_light_8deg")}, ensure_ascii=False, indent=1)[:4500])
    if VOL_ERRORS:
        print("\n--- ОШИБКИ ВЫЧИСЛЕНИЯ ОБЪЁМА (B-212; не 0.0):", len(VOL_ERRORS))
        print(json.dumps(VOL_ERRORS[:20], ensure_ascii=False, indent=1))
    print("\nJSON полностью:", args.json or "(укажите --json)")
    if VOL_ERRORS:
        sys.exit(1)


if __name__ == "__main__":
    main()
