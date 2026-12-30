"""blend_v05_B_light.py — собрать редактируемую Blender-сцену B-light:
корпус, панель, клавиши, ручки, экран, платы (floorplan-текстуры), кабели и разъёмы.
Запуск на pole:  ~/blender/blender -b -P mechanical/generator/blend_v05_B_light.py
Выход: docs/assets/virtual/bukifon-b-light-assembly.blend
"""
import os, sys, math
import bpy
from mathutils import Vector, Matrix

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import render_v05_light as R   # noqa: E402
import params_v04 as P         # noqa: E402

ROOT = R.ROOT
OUT = os.path.join(ROOT, "docs", "assets", "virtual", "bukifon-b-light-assembly.blend")
TEX = os.path.join(ROOT, "docs", "assets", "virtual")

# --- clean scene + build case/panel/keys/knobs/screen (same as renders) ---
R.clear()
R.setup(R.SAMPLES)
R.world()
R.build()

def mat_plain(name, color, rough=0.5, metal=0.2, emission=None):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    if emission is not None:
        try: bsdf.inputs["Emission Color"].default_value = (*emission, 1.0); bsdf.inputs["Emission Strength"].default_value = 1.0
        except Exception: pass
    return m

def add_pcb(name, origin_x, origin_y, w, h, z_center, tex_name, panel=False):
    # board slab (1.6 mm) + textured top plane
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(origin_x + w/2, origin_y + h/2, z_center))
    slab = bpy.context.object; slab.name = name + "_slab"; slab.scale = (w, h, 1.6)
    slab.data.materials.append(mat_plain("PCB_edge", (0.02, 0.03, 0.025), 0.7, 0.1))
    bpy.ops.mesh.primitive_plane_add(size=1.0, location=(origin_x + w/2, origin_y + h/2, z_center + 0.86))
    pl = bpy.context.object; pl.name = name + "_top"; pl.scale = (w - 0.6, h - 0.6, 1.0)
    m = mat_plain(name + "_mat", (0.1, 0.1, 0.1), 0.6, 0.15)
    nt = m.node_tree; img = bpy.data.images.load(os.path.join(TEX, tex_name), check_existing=True)
    tex = nt.nodes.new("ShaderNodeTexImage"); tex.image = img; nt.links.new(tex.outputs["Color"], nt.nodes.get("Principled BSDF").inputs["Base Color"])
    pl.data.materials.append(m)
    if panel:
        for ob in (slab, pl): ob.matrix_world = R._M() @ ob.matrix_world
    return slab, pl

add_pcb("CORE-2", 90, 51, 200, 108, 22.0, "pcb_core.jpg")
add_pcb("PWR-2", 145, 65, 90, 70, 9.5, "pcb_pwr.jpg")
add_pcb("PANEL-2L", 10, 10, 180, 190, 47.2, "pcb_panel_left.jpg", panel=True)
add_pcb("PANEL-2R", 190, 10, 180, 190, 47.2, "pcb_panel_right.jpg", panel=True)

# --- connector blocks + cable curves (world mm, same data as model.json) ---
import json
M = json.load(open(os.path.join(TEX, "model.json"), encoding="utf-8"))
gold = mat_plain("Connector_gold", (0.32, 0.22, 0.07), 0.35, 0.55, (0.25, 0.15, 0.03))
for c in M.get("connectors", []):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(c["x"], c["y"], c["z"] - (1.0 if c["board"] == "panelL" else -1.0)))
    ob = bpy.context.object; ob.name = "conn_" + c["id"] + "_" + c["board"]
    ob.scale = (8.0, 4.0, 3.0); ob.data.materials.append(gold)

cable_mats = {}
for cb in M.get("cables", []):
    col = cb.get("color", "#e8b047").lstrip("#")
    rgb = tuple(int(col[i:i+2], 16) / 255.0 for i in (0, 2, 4))
    key = cb["kind"] + ("_prop" if cb.get("status") == "proposed" else "")
    if key not in cable_mats:
        cable_mats[key] = mat_plain("cable_" + key, rgb, 0.45, 0.15, tuple(x * 0.22 for x in rgb))
    cu = bpy.data.curves.new("cable_" + cb["id"], "CURVE"); cu.dimensions = "3D"
    cu.bevel_depth = {"idc26": 2.0, "idc20": 1.8, "idc16": 1.5, "idc12": 1.2, "ffc40": 1.4, "idc6": 0.9, "proposed": 0.8}.get(cb["kind"], 1.2)
    cu.bevel_resolution = 3; cu.resolution_u = 24
    sp = cu.splines.new("NURBS"); sp.points.add(len(cb["points"]) - 1)
    for i, p in enumerate(cb["points"]): sp.points[i].co = (p[0], p[1], p[2], 1.0)
    sp.use_endpoint_u = True; sp.order_u = min(4, len(cb["points"]))
    ob = bpy.data.objects.new("cable_" + cb["id"], cu); bpy.context.collection.objects.link(ob)
    ob.data.materials.append(cable_mats[key])

# --- text labels (3D) ---
def label3d(text, x, y, z, size=10, color=(1, 0.86, 0.55)):
    cu = bpy.data.curves.new("txt_" + text[:16], "FONT"); cu.body = text; cu.size = size
    cu.align_x = "CENTER"; cu.extrude = 0.15
    ob = bpy.data.objects.new("txt_" + text[:16], cu); bpy.context.collection.objects.link(ob)
    ob.location = (x, y, z); ob.data.materials.append(mat_plain("txt_" + str(abs(hash(text)) % 1000), color, 0.6, 0.0, tuple(x * 0.1 for x in color)))
    return ob

label3d("CORE-2 rev.3", 190, 105, 50, 12)
label3d("PWR-2 rev.1", 190, 100, 22, 9)
label3d("PANEL-2 left", 100, 105, 80, 9)
label3d("PANEL-2 right", 280, 105, 80, 9)
label3d("J13 > J16  IDC-16", 202, 34, 55, 7)
label3d("J14 > J14  IDC-26", 92, 30, 58, 7)
label3d("J12 > J15  FFC-40", 98, 38, 47, 7)
label3d("J16 > J19  MEMS", 160, 94, 48, 7)
label3d("J17 > J3  PWR-20", 174, 59, 28, 6)
label3d("J18 > J4  PWR-12", 232, 72, 26, 6)
label3d("R_DIG > CORE (B-148 proposal)", 236, 94, 68, 6, (1, 0.45, 0.8))
label3d("R_ANA > CORE (B-148 proposal)", 244, 128, 68, 6, (1, 0.45, 0.8))

# --- camera / light for opening view ---
R.floor()
R.three_point()
R.camera(Vector((-300, -360, 430)), Vector((190, 105, 42)), 58)
for area in bpy.context.screen.areas if bpy.context.screen else []:
    if area.type == "VIEW_3D":
        area.spaces.active.region_3d.view_perspective = "CAMERA"

os.makedirs(os.path.dirname(OUT), exist_ok=True)
bpy.ops.wm.save_as_mainfile(filepath=OUT)
print("SAVED_BLEND", OUT, os.path.getsize(OUT) if os.path.exists(OUT) else "?")
