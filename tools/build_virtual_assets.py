#!/usr/bin/env python3
"""Генерация ассетов виртуального 3D-прототипа Букифона (визуальный концепт).

Выход:
  docs/assets/virtual/model.json            — геометрия/панель/платы для Three.js
  docs/assets/virtual/pcb_*.jpg             — КОНЦЕПТ-текстуры плат (трассы декоративные!)
  docs/assets/virtual/models/*.stl          — копии STL корпуса/клавиш
  docs/assets/virtual/vendor/*              — three.js + OrbitControls/STLLoader/CSS2DRenderer
  docs/assets/virtual/screen-main.jpg       — экран MAIN 800×480 (UI-рендер; грузит viewer)
ВНИМАНИЕ: трассы на текстурах — художественная визуализация, НЕ электрически проверенная разводка.
ВНИМАНИЕ (B-197): генератор устарел — актуальный model.json (flat 0°, 10 модульных плат,
8 жгутов, реальные GLB, один экран MAIN без переключателя; FX — в демо) поддерживается
вручную. Не пересобирайте model.json этим скриптом без сверки с docs/115, 117, 118a.
"""
import json, math, os, random, shutil, sys
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SPEC = json.load(open(os.path.join(ROOT, "spec/panel-spec-v0.4.json"), encoding="utf-8"))
BOARD_FIT = json.load(open(os.path.join(ROOT, "mechanical/board-fit/board-spec.json"), encoding="utf-8"))
BF = {b["id"]: b for b in BOARD_FIT["boards"]}

def board_from_fit(bid, z=0.0):
    """XY/габарит/толщина — из board-fit (единственный источник), z — визуальная высота."""
    b = BF[bid]; o = b["outline"]["origin_world"]; w, h = b["outline"]["size"]
    return {"x": o[0], "y": o[1], "w": w, "h": h, "thickness": b.get("thickness", 1.6), "z": z}

# PANEL-2: низ панели в локальных координатах STL = 60 мм; плата на 12 мм ниже (board-fit mount_plane)
_pm = BF["PANEL-2-left"]["mount_plane"]
_panel_offset = _pm["offset_below_panel_underside_mm"]; _panel_t = _pm.get("board_thickness_mm", 1.6)
_panel_z = 60.0 - _panel_offset - _panel_t / 2.0   # центр платы; верх = 60-12 = 48 => 12 мм зазор

OUT = os.path.join(ROOT, "docs/assets/virtual")
MODELS = os.path.join(OUT, "models")
VENDOR = os.path.join(OUT, "vendor")
os.makedirs(MODELS, exist_ok=True); os.makedirs(VENDOR, exist_ok=True)

def font(size, bold=True):
    for p in ("/System/Library/Fonts/Supplemental/Arial Bold.ttf" if bold else "/System/Library/Fonts/Supplemental/Arial.ttf",
              "/Library/Fonts/Arial.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"):
        if os.path.exists(p):
            try: return ImageFont.truetype(p, size)
            except Exception: pass
    return ImageFont.load_default()

# ---------- geometry data ----------
keys = SPEC["controls"]["keyboard_left"] + SPEC["controls"]["keyboard_right"]
encs = SPEC["controls"]["encoders_left"] + SPEC["controls"]["encoders_right"]
jacks = SPEC["controls"]["jacks"]
lcd = SPEC["controls"]["lcd"]["active_cutout"]
faders = SPEC["controls"]["faders"]
# --- connector anchors (world mm) from hardware/*/rev1 kicad_pcb + board-fit origins ---
# NOTE: rev1 is a scaffold: connector positions are preliminary; to be confirmed on routed PCB.
CONNECTORS = [
    # PANEL-2 left (origin 10,10)
    {"id": "J12", "board": "panelL", "uid": "panelL:J12", "x": 58.5, "y": 30.5, "z": 45.9, "label": "J12 · FFC-40 LCD", "kind": "ffc40"},
    {"id": "J13", "board": "panelL", "uid": "panelL:J13", "x": 163.5, "y": 23.5, "z": 45.9, "label": "J13 · IDC-16 цифра/питание", "kind": "idc16"},
    {"id": "J14", "board": "panelL", "uid": "panelL:J14", "x": 30.5, "y": 23.5, "z": 45.9, "label": "J14 · IDC-26 аналог", "kind": "idc26"},
    {"id": "J16", "board": "panelL", "uid": "panelL:J16", "x": 107.5, "y": 114.5, "z": 45.9, "label": "J16 · IDC-6 MEMS", "kind": "idc6"},
    {"id": "J11", "board": "panelL", "uid": "panelL:J11", "x": 149.5, "y": 23.5, "z": 46.0, "label": "J11 · FPC-40 экран", "kind": "fpc"},
    # CORE-2 (origin 90,51)
    {"id": "J15", "board": "core", "uid": "core:J15", "x": 149.0, "y": 61.0, "z": 23.2, "label": "J15 · FFC-40 LCD", "kind": "ffc40"},
    {"id": "J16", "board": "core", "uid": "core:J16", "x": 208.6, "y": 61.0, "z": 23.2, "label": "J16 · IDC-16 ← J13", "kind": "idc16"},
    {"id": "J14", "board": "core", "uid": "core:J14", "x": 158.8, "y": 61.0, "z": 23.2, "label": "J14 · IDC-26 ← J14", "kind": "idc26"},
    {"id": "J19", "board": "core", "uid": "core:J19", "x": 204.8, "y": 69.8, "z": 23.2, "label": "J19 · IDC-6 ← J16", "kind": "idc6"},
    {"id": "J17", "board": "core", "uid": "core:J17", "x": 185.2, "y": 61.0, "z": 23.2, "label": "J17 · IDC-20 PWR", "kind": "idc20"},
    {"id": "J18", "board": "core", "uid": "core:J18", "x": 276.6, "y": 61.0, "z": 23.2, "label": "J18 · IDC-12 CTRL", "kind": "idc12"},
    # PWR-2 (origin 145,65)
    {"id": "J3", "board": "pwr", "uid": "pwr:J3", "x": 162.8, "y": 75.0, "z": 10.5, "label": "J3 · IDC-20 → J17", "kind": "idc20"},
    {"id": "J4", "board": "pwr", "uid": "pwr:J4", "x": 184.2, "y": 75.0, "z": 10.5, "label": "J4 · IDC-12 → J18", "kind": "idc12"},
    # --- B-148 service variant (PROPOSAL, not in schematic/rev1): right PANEL -> CORE, 2 keyed links ---
    {"id": "J20", "board": "panelR", "uid": "panelR:J20", "x": 200.0, "y": 100.0, "z": 45.9, "label": "J20 · R_DIG → CORE", "kind": "idc16", "status": "proposed"},
    {"id": "J21", "board": "panelR", "uid": "panelR:J21", "x": 200.0, "y": 146.0, "z": 45.9, "label": "J21 · R_ANA → CORE", "kind": "idc26", "status": "proposed"},
    {"id": "J22", "board": "core", "uid": "core:J22", "x": 226.0, "y": 61.0, "z": 23.2, "label": "J22 · R_DIG ← PANEL-R", "kind": "idc16", "status": "proposed"},
    {"id": "J23", "board": "core", "uid": "core:J23", "x": 248.0, "y": 61.0, "z": 23.2, "label": "J23 · R_ANA ← PANEL-R", "kind": "idc26", "status": "proposed"},
]
# Cable centre-lines (world mm, z up). "proposed" = not in schematic/rev1 (right PANEL-2).
CABLES = [
    {"id": "lcd", "kind": "ffc40", "from": "panelL:J12", "to": "core:J15", "color": "#b58cff",
     "points": [[58.5, 30.5, 45.7], [61, 42, 40.0], [108, 48, 32.8], [142, 57, 27.0], [149, 61, 23.4]]},
    {"id": "dig", "kind": "idc16", "from": "panelL:J13", "to": "core:J16", "color": "#52c7e8",
     "points": [[163.5, 23.5, 45.7], [168, 37, 39.5], [190, 49, 33.0], [203, 57, 28.0], [208.6, 61, 23.4]]},
    {"id": "ana", "kind": "idc26", "from": "panelL:J14", "to": "core:J14", "color": "#e8b047",
     "points": [[30.5, 23.5, 45.7], [27, 43, 39.0], [78, 46, 32.0], [140, 55, 27.5], [158.8, 61, 23.4]]},
    {"id": "mems", "kind": "idc6", "from": "panelL:J16", "to": "core:J19", "color": "#6fe08a",
     "points": [[107.5, 114.5, 45.7], [112, 122, 41.0], [155, 108, 33.0], [192, 86, 26.2], [202, 74, 24.0], [204.8, 69.8, 23.4]]},
    {"id": "pwr20", "kind": "idc20", "from": "core:J17", "to": "pwr:J3", "color": "#ff9a4d",
     "points": [[185.2, 61, 23.2], [183, 66, 18.0], [172, 71, 13.6], [162.8, 75, 11.0]]},
    {"id": "pwr12", "kind": "idc12", "from": "core:J18", "to": "pwr:J4", "color": "#ff6a5a",
     "points": [[276.6, 61, 23.2], [281, 71, 18.5], [238, 81, 14.5], [198, 80, 12.3], [184.2, 75, 11.0]]},
    # B-148 service variant (PROPOSAL): right PANEL -> CORE directly, 2 keyed harnesses.
    {"id": "right-dig", "kind": "idc16", "from": "panelR:J20", "to": "core:J22", "color": "#ff5ad1", "status": "proposed",
     "points": [[200.0, 100, 45.7], [205, 92, 42.0], [222, 78, 33.0], [226, 65, 25.0], [226.0, 61, 23.4]]},
    {"id": "right-ana", "kind": "idc26", "from": "panelR:J21", "to": "core:J23", "color": "#ff5ad1", "status": "proposed",
     "points": [[200.0, 146, 45.7], [207, 136, 41.0], [246, 100, 31.0], [248, 70, 25.0], [248.0, 61, 23.4]]},
]

data = {
  "panel": {"w": 380, "h": 210, "angle_deg": 8.0},
  "keys": [{"id": k["id"], "x": k["center_mm"][0], "y": k["center_mm"][1], "a": k["angle_deg"]} for k in keys],
  "encoders": [{"id": e["id"], "x": e["center_mm"][0], "y": e["center_mm"][1]} for e in encs],
  "jacks": [{"id": j["id"], "x": j["center_mm"][0], "y": j["center_mm"][1]} for j in jacks],
  "lcd": {"x": lcd["center_mm"][0], "y": lcd["center_mm"][1], "w": lcd["opening_size_mm"][0], "h": lcd["opening_size_mm"][1]},
  "faders": [{"id": f["id"], "x": f["slot"]["center_mm"][0], "y": f["slot"]["center_mm"][1]} for f in faders],
  "boards": {
    "core": dict(board_from_fit("CORE-2", 22.0), tex="pcb_core.jpg", name="CORE-2 rev.3 (PRE-FREEZE)"),
    "pwr": dict(board_from_fit("PWR-2", 9.5), tex="pcb_pwr.jpg", name="PWR-2 rev.1"),
    "panelL": dict(board_from_fit("PANEL-2-left", _panel_z), tex="pcb_panel_left.jpg", name="PANEL-2 left rev.3", mount="parallel_to_panel"),
    "panelR": dict(board_from_fit("PANEL-2-right", _panel_z), tex="pcb_panel_right.jpg", name="PANEL-2 right rev.3", mount="parallel_to_panel")
  },
  "panel_board": {"offset_below_panel_underside_mm": _panel_offset, "thickness_mm": _panel_t, "z_local": _panel_z, "source": "mechanical/board-fit/board-spec.json#mount_plane"},
  "board_fit_source": "mechanical/board-fit/board-spec.json (XY/габариты/толщина); z core/pwr — визуальные",
  "models": {"body_L": "models/body_L.stl", "body_R": "models/body_R.stl", "panel_L": "models/panel_L.stl",
             "panel_R": "models/panel_R.stl", "keycap": "models/keycap_v17.stl"},
  "panel_matrix": json.load(open(os.path.join(ROOT, "mechanical/generator/assembly_v05_B_light.json")))["panel_matrix"],
  "connectors": CONNECTORS,
  "cables": CABLES,
  "warn": "На платах — карта блоков/разъёмов (НЕ трассировка). Кабели — предложение по разъёмам rev1; правая PANEL-2: сервисный вариант right→CORE (2 жгута) — ПРОЕКТ, B-148 не утверждён. Реальная трассировка — после B-09."
}
json.dump(data, open(os.path.join(OUT, "model.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)

# ---------- texture helpers ----------
def rrect(d, box, r, **kw): d.rounded_rectangle(box, radius=r, **kw)
def trace(d, pts, col=(222,176,92,235), w=3, joint="curve"): d.line(pts, fill=col, width=w, joint=joint)
def via(d, x, y, r=6, col=(232,190,110,255)): d.ellipse((x-r,y-r,x+r,y+r), fill=(15,25,22,255), outline=col, width=3)
def pad(d, x, y, w, h, col=(226,186,112,255), r=3): rrect(d, (x-w/2,y-h/2,x+w/2,y+h/2), r, fill=col)
def chip(d, x, y, w, h, label, sub="", col=(28,30,32), pin=(190,190,185), pins=24, text_size=22, top=True):
    # pins
    for i in range(pins//2):
        px = x + w*(i+0.7)/(pins//2)
        d.rectangle((px-3, y-9, px+3, y), fill=pin); d.rectangle((px-3, y+h, px+3, y+h+9), fill=pin)
    d.rectangle((x-2,y-2,x+w+2,y+h+2), fill=(60,64,66))
    rrect(d,(x,y,x+w,y+h),5,fill=col,outline=(75,80,82),width=2)
    if top:
        f=font(text_size); fb=font(max(12,text_size-7),False)
        d.text((x+10,y+8), label, font=f, fill=(232,232,226))
        if sub: d.text((x+10,y+8+text_size+4), sub, font=fb, fill=(170,180,172))
    # pin1 dot
    d.ellipse((x+8,y+h-16,x+18,y+h-6), fill=(220,210,190))
def connector(d, x, y, w, h, label="", vertical=False, col=(48,50,52)):
    rrect(d,(x,y,x+w,y+h),6,fill=col,outline=(150,150,145),width=3)
    n=max(2,min(12,int((h if vertical else w)//16)))
    for i in range(n):
        if vertical: rrect(d,(x+w/2-6,y+8+i*(h-16)/max(1,n-1)-4,x+w/2+6,y+8+i*(h-16)/max(1,n-1)+4),2,fill=(190,160,80))
        else: rrect(d,(x+8+i*(w-16)/max(1,n-1)-4,y+h/2-6,x+8+i*(w-16)/max(1,n-1)+4,y+h/2+6),2,fill=(190,160,80))
    if label:
        d.text((x+6,y-24), label, font=font(15), fill=(215,220,210))

def make_pcb(w_mm, h_mm, name, label, base=(11,26,23), dirs="h"):
    W,H = 1600, int(1600*h_mm/w_mm)
    im = Image.new("RGB",(W,H),base); d=ImageDraw.Draw(im,"RGBA")
    # subtle grid
    for x in range(0,W,60): d.line((x,0,x,H),fill=(255,255,255,6),width=1)
    for y in range(0,H,60): d.line((0,y,W,y),fill=(255,255,255,6),width=1)
    # ground pour blotches
    for _ in range(40):
        gx,gy=random.randrange(W),random.randrange(H); r=random.randrange(40,150)
        d.ellipse((gx-r,gy-r,gx+r,gy+r),fill=(255,255,255,4))
    return im,d,W,H

def manhattan(d, x1,y1,x2,y2, col=(222,176,92,225), w=4):
    mx = (x1+x2)/2 + random.randint(-20,20)
    trace(d,[(x1,y1),(mx,y1),(mx,y2),(x2,y2)],col,w); d.ellipse((x2-6,y2-6,x2+6,y2+6),fill=col)

def finish(im,path):
    im.save(path, quality=86, optimize=True)

random.seed(42)

# ================= CORE-2: 200×108 =================
im,d,W,H = make_pcb(200,108,"core","CORE-2 rev.1")
# power traces (thick)
for y in (H-70,H-40):
    trace(d,[(120,y),(W-160,y)],(210,150,70,230),12,joint="curve")
# decorative copper buses
for i in range(26):
    x=80+i*55
    manhattan(d, x, 60+random.randint(0,40), x+random.randint(80,240), H-120-random.randint(0,110), w=random.choice([3,4,5]))
for i in range(14):
    manhattan(d, 60, 80+i*45, W-100, 80+i*45+random.randint(-25,25), w=3)
# chips (positions in px)
chip(d, 330, 170, 190, 190, "ESP32-P4", "RISC-V dual 400 MHz · 32MB PSRAM", pins=44, text_size=28)
chip(d, 600, 120, 150, 160, "ESP32-C6", "Wi-Fi 6 / BLE 5.3", pins=32, text_size=24)
chip(d, 800, 150, 110, 110, "FLASH", "16 MB", pins=16, text_size=20)
chip(d, 1000, 150, 120, 100, "PCM5102A", "I2S DAC", pins=16, text_size=20)
chip(d, 1000, 330, 100, 90, "PCM1808", "ADC 24b/48k", pins=16, text_size=18)
chip(d, 170, 360, 110, 90, "MAX9814", "mic AGC", pins=16, text_size=18)
chip(d, 330, 460, 90, 70, "TS5A23157", "LINE/MIC mux", pins=12, text_size=15)
chip(d, 1240, 180, 90, 80, "TPS61088", "5V boost", pins=14, text_size=16)
chip(d, 1240, 400, 90, 80, "LMR33630", "buck", pins=14, text_size=16)
# crystal + passives
for (cx,cy,lab) in ((590,340,"Y1 12.288M"),(800,330,"Y2 40M"),(170,560,"L1"),(1260,560,"L2")):
    rrect(d,(cx,cy,cx+70,cy+48),6,fill=(40,44,46),outline=(150,150,140),width=2); d.text((cx+6,cy+6),lab,font=font(14),fill=(220,220,210))
for i in range(34):
    x=120+random.randint(0,W-240); y=100+random.randint(0,H-180)
    rrect(d,(x,y,x+26,y+14),2,fill=(78,72,60)); pad(d,x+13,y-2,16,8,(200,200,190)); pad(d,x+13,y+16,16,8,(200,200,190))
# connectors
connector(d, 60, H-160, 90, 130, "USB-C HS", vertical=True, col=(120,122,124))
connector(d, 700, H-70, 240, 54, "J14 IDC-26")
connector(d, 980, H-70, 150, 54, "J13 IDC-16")
connector(d, 1170, H-70, 130, 54, "J15/J16")
connector(d, 60, 40, 90, 70, "microSD", vertical=False)
connector(d, 1250, 40, 90, 130, "J19 mic", vertical=True)
connector(d, 120, 180, 40, 140, "J20 mic jack", vertical=True)
# vias
for _ in range(90):
    x=random.randrange(60,W-60); y=random.randrange(60,H-60); via(d,x,y,random.choice([4,5,6]))
d.text((W-430, H-36), "CORE-2 · CONCEPT ROUTING · NOT VERIFIED", font=font(15), fill=(190,200,190))
finish(im, os.path.join(OUT,"pcb_core.jpg"))

# ================= PWR-2: 90×70 =================
im,d,W,H = make_pcb(90,70,"pwr","PWR-2 rev.1", base=(28,22,16))
trace(d,[(100,90),(W-140,90)],(210,150,70,240),16); trace(d,[(100,164),(W-140,164)],(210,150,70,240),16)
for i in range(10):
    manhattan(d, 100+random.randint(0,200), 60+random.randint(0,60), 100+random.randint(0,W-220), 60+random.randint(0,H-140), w=random.choice([4,6]))
# inductors
for (x,y,lab,s) in ((260,120,"L1 10µH",210),(1020,150,"L2 10µH",190),(1020,430,"L3 22µH",170)):
    rrect(d,(x,y,x+s,y+s),26,fill=(52,52,54),outline=(190,165,100),width=6); d.text((x+20,y+s//2-12),lab,font=font(18),fill=(235,230,210))
chip(d, 560, 140, 150, 130, "TPS61088", "+12V 330mA", pins=20, text_size=20)
chip(d, 560, 360, 150, 130, "TPS61088", "+5V 1.6A", pins=20, text_size=20)
chip(d, 220, 420, 130, 110, "LMR33630", "-12V 95mA", pins=14, text_size=18)
chip(d, 760, 340, 110, 90, "BQ24074", "charger", pins=14, text_size=16)
chip(d, 760, 480, 110, 90, "MAX17048", "fuel gauge", pins=12, text_size=15)
for i in range(26):
    x=120+random.randint(0,W-240); y=80+random.randint(0,H-160)
    rrect(d,(x,y,x+40,y+26),6,fill=(68,60,46),outline=(160,140,100),width=2)
connector(d, 60, H-150, 80, 120, "J1 PACK", vertical=True, col=(80,82,84))
connector(d, 400, H-70, 210, 48, "J3 IDC-20 power")
connector(d, 720, H-70, 160, 48, "J4 IDC-12 ctrl")
for _ in range(35):
    via(d,random.randrange(60,W-60),random.randrange(60,H-60),random.choice([4,5]))
d.text((W-430,H-34),"PWR-2 · CONCEPT ROUTING · NOT VERIFIED",font=font(15),fill=(220,210,195))
finish(im, os.path.join(OUT,"pcb_pwr.jpg"))

# ================= PANEL-2 left/right: 180×190 =================
def panel_pcb(side):
    im,d,W,H = make_pcb(180,190,"panel","PANEL-2 "+side, base=(13,22,36))
    ox = 10 if side=="L" else 190
    sc = W/180.0
    # key footprints and matrix traces from spec
    kk = [k for k in keys if (k["id"].startswith("L_") if side=="L" else k["id"].startswith("R_"))]
    pts=[]
    for k in kk:
        x=(k["center_mm"][0]-ox)*sc; y=(k["center_mm"][1]-10)*sc
        w=17.5*sc*0.82; h=16.5*sc*0.82
        rrect(d,(x-w/2,y-h/2,x+w/2,y+h/2),8,fill=(18,26,34),outline=(226,186,112),width=3)
        pad(d,x-w/2+8,y-4,10,8,(226,186,112)); pad(d,x+w/2-8,y-4,10,8,(226,186,112))
        d.ellipse((x-7,y-7,x+7,y+7),fill=(30,34,38))
        pts.append((x,y))
    # row/col traces between keys
    for i in range(len(pts)):
        if i+1 < len(pts):
            trace(d,[pts[i],(pts[i+1][0]+random.randint(-20,20),pts[i][1]),(pts[i+1][0],pts[i+1][1])],(210,168,96,190),4)
    # encoders footprints (in this half's spec coords)
    ex = SPEC["controls"]["encoders_left" if side=="L" else "encoders_right"]
    for e in ex:
        x=(e["center_mm"][0]-ox)*sc; y=(e["center_mm"][1]-10)*sc
        d.ellipse((x-7*sc,y-7*sc,x+7*sc,y+7*sc),outline=(226,186,112),width=3)
        for a in range(0,360,90):
            d.line((x+5*sc*math.cos(math.radians(a)),y+5*sc*math.sin(math.radians(a)),x+8*sc*math.cos(math.radians(a)),y+8*sc*math.sin(math.radians(a))),fill=(226,186,112),width=3)
    # chips
    if side=="L":
        chip(d, 100, 980, 160, 120, "U1 MCP23017", "key matrix 1", pins=28, text_size=18)
        chip(d, 720, 980, 160, 120, "U2 MCP23017", "key matrix 2", pins=28, text_size=18)
        chip(d, 1010, 760, 130, 110, "U3 MCP3208", "ADC faders/CV", pins=16, text_size=17)
        chip(d, 420, 760, 120, 100, "U5 74HC165", "shift-in", pins=16, text_size=16)
        connector(d, 340, 1180, 330, 70, "J13 IDC-16 digital")
        connector(d, 60, 1180, 220, 70, "J14 IDC-26 analog")
    else:
        chip(d, 120, 980, 160, 120, "U6 MCP23017", "key matrix 3", pins=28, text_size=18)
        chip(d, 720, 980, 160, 120, "U7 MCP23017", "key matrix 4", pins=28, text_size=18)
        chip(d, 340, 760, 150, 110, "U4 74HC165", "shift-in", pins=16, text_size=16)
        chip(d, 880, 760, 120, 100, "U8 WS2812 drv", "17 LEDs", pins=14, text_size=15)
        connector(d, 620, 1180, 330, 70, "J16 IDC-6 mic")
        connector(d, 100, 1180, 300, 70, "J12 FFC-40 LCD")
    # decoupling caps + vias
    for _ in range(30):
        x=random.randrange(80,W-80); y=random.randrange(120,min(H-140,900))
        rrect(d,(x,y,x+20,y+12),2,fill=(80,72,58))
    for _ in range(85):
        via(d,random.randrange(50,W-50),random.randrange(60,H-60),random.choice([4,5]))
    d.text((30,H-36), f"PANEL-2 {side} · CONCEPT ROUTING · NOT VERIFIED", font=font(15), fill=(205,215,235))
    return im
finish(panel_pcb("L"), os.path.join(OUT,"pcb_panel_left.jpg"))
finish(panel_pcb("R"), os.path.join(OUT,"pcb_panel_right.jpg"))

# ================= FLOORPLAN TEXTURES (v0.65.0) — no fake traces =================
# Coordinates: world mm -> board-local mm -> pixels. Image top = world y high (front).
def _fp_zone(d, x, y, w, h, bw, bh, W, H, ox, oy, label, sub="", col=(22,33,35), outline=(92,112,108), fs=22):
    x0 = (x - ox) / bw * W; x1 = (x + w - ox) / bw * W
    y0 = H - (y + h - oy) / bh * H; y1 = H - (y - oy) / bh * H
    rrect(d, (x0, y0, x1, y1), 12, fill=col, outline=outline, width=2)
    if fs and label:
        d.text((x0 + 10, y0 + 8), label, font=font(fs), fill=(238,240,232))
    if sub:
        d.text((x0 + 10, y0 + 8 + fs + 2), sub, font=font(max(11, fs - 7), False), fill=(166,182,176))

def _fp_conn(d, c, w, h, W, H, ox, oy, big=True):
    px = (c["x"] - ox) / w * W; py = H - (c["y"] - oy) / h * H
    rw, rh = (34, 20) if big else (20, 12)
    rrect(d, (px - rw, py - rh, px + rw, py + rh), 5, fill=(54,42,20), outline=(255,205,110), width=3)
    d.text((px + rw + 5, py - 11), c["id"], font=font(19 if big else 13), fill=(255,224,160))

def _fp_key(d, k, W, H, ox, oy):
    x = (k["center_mm"][0] - ox) / 180.0 * W; y = H - (k["center_mm"][1] - oy) / 190.0 * H
    sc = W / 180.0
    a = math.radians(k["angle_deg"]); w = 14.0 * sc; h = 14.0 * sc
    pts = []
    for dx, dy in ((-w/2, -h/2), (w/2, -h/2), (w/2, h/2), (-w/2, h/2)):
        pts.append((x + dx * math.cos(a) - dy * math.sin(a), y + dx * math.sin(a) + dy * math.cos(a)))
    d.polygon(pts, fill=(17,27,33), outline=(214,176,104), width=3)

def _fp_watermark(d, W, H, text):
    d.text((24, H - 36), text, font=font(16), fill=(205,214,208))

def make_core_floorplan():
    w, h, W = 200.0, 108.0, 1600; H = int(W * h / w); ox, oy = 90.0, 51.0
    im = Image.new("RGB", (W, H), (10,20,19)); d = ImageDraw.Draw(im, "RGBA")
    for yy in range(0, H, 48): d.line((0, yy, W, yy), fill=(255,255,255,7))
    for xx in range(0, W, 48): d.line((xx, 0, xx, H), fill=(255,255,255,7))
    _fp_zone(d, 90, 100, 70, 108, w, h, W, H, ox, oy, "DC-DC / 3V3", "импульсные — вне аналога", col=(36,29,22), outline=(112,90,60), fs=20)
    _fp_zone(d, 110, 81, 60, 54, w, h, W, H, ox, oy, "ESP32-P4", "RISC-V · PSRAM 32 МБ", fs=24)
    _fp_zone(d, 176, 67, 42, 32, w, h, W, H, ox, oy, "ESP32-C6", "Wi-Fi 6 / BLE", fs=18)
    _fp_zone(d, 222, 67, 26, 32, w, h, W, H, ox, oy, "FLASH", "16 МБ", fs=16)
    _fp_zone(d, 250, 120, 40, 39, w, h, W, H, ox, oy, "DAC / ADC", "PCM5102A · PCM1808", col=(22,31,40), outline=(90,120,150), fs=18)
    _fp_zone(d, 90, 51, 40, 20, w, h, W, H, ox, oy, "ANT keepout", "", col=(28,22,20), outline=(120,80,60), fs=15)
    # rear jacks row (approx local y≈94) — small dots only
    for jx in (20, 36, 52, 68, 84, 100, 116, 132):
        px = (jx + 90) / w * W; py = H - (94 - 51) / h * H
        d.ellipse((px - 13, py - 13, px + 13, py + 13), fill=(56,58,60), outline=(170,170,162), width=3)
    d.text((24, H - 96), "задние разъёмы: MIDI/аудио/CV/USB-C/microSD — см. интерфейсы", font=font(16), fill=(166,182,176))
    big = [c for c in CONNECTORS if c["board"] == "core"]
    for c in big:
        if c["id"] in ("J14", "J15", "J16", "J17", "J18", "J19"): _fp_conn(d, c, w, h, W, H, ox, oy, True)
    _fp_watermark(d, W, H, "CORE-2 · КАРТА БЛОКОВ И РАЗЪЁМОВ · НЕ ТРАССИРОВКА · кабели — в 3D-слое «Связи»")
    return im

def make_pwr_floorplan():
    w, h, W = 90.0, 70.0, 1400; H = int(W * h / w); ox, oy = 145.0, 65.0
    im = Image.new("RGB", (W, H), (23,18,12)); d = ImageDraw.Draw(im, "RGBA")
    for yy in range(0, H, 48): d.line((0, yy, W, yy), fill=(255,255,255,7))
    for xx in range(0, W, 48): d.line((xx, 0, xx, H), fill=(255,255,255,7))
    _fp_zone(d, 170, 80, 36, 30, w, h, W, H, ox, oy, "TPS61088 +12 В", "330 мА", col=(38,30,20), outline=(130,105,62), fs=20)
    _fp_zone(d, 170, 107, 36, 28, w, h, W, H, ox, oy, "TPS61088 +5 В", "1.6 А", col=(38,30,20), outline=(130,105,62), fs=20)
    _fp_zone(d, 147, 107, 22, 28, w, h, W, H, ox, oy, "LMR33630", "−12 В · 95 мА", col=(38,30,20), outline=(130,105,62), fs=16)
    _fp_zone(d, 205, 100, 28, 24, w, h, W, H, ox, oy, "BQ24074", "заряд", fs=16)
    _fp_zone(d, 205, 119, 28, 16, w, h, W, H, ox, oy, "MAX17048", "fuel gauge", fs=14)
    _fp_zone(d, 145, 65, 90, 12, w, h, W, H, ox, oy, "J3/J4 → CORE-2", "IDC-20 · IDC-12", col=(40,26,20), outline=(170,120,70), fs=14)
    for c in CONNECTORS:
        if c["board"] == "pwr": _fp_conn(d, c, w, h, W, H, ox, oy, True)
    _fp_watermark(d, W, H, "PWR-2 · КАРТА БЛОКОВ И РАЗЪЁМОВ · НЕ ТРАССИРОВКА")
    return im

def make_panel_floorplan(side):
    w, h, W = 180.0, 190.0, 1400; H = int(W * h / w); ox = 10.0 if side == "L" else 190.0; oy = 10.0
    im = Image.new("RGB", (W, H), (12,20,32)); d = ImageDraw.Draw(im, "RGBA")
    for yy in range(0, H, 48): d.line((0, yy, W, yy), fill=(255,255,255,7))
    for xx in range(0, W, 48): d.line((xx, 0, xx, H), fill=(255,255,255,7))
    # screen keepout (world x 134..190 left, 190..246 right; y 24.3..93.1)
    sx0 = 134.0 if side == "L" else 190.0
    _fp_zone(d, sx0, 24.3, 56.0, 68.8, w, h, W, H, ox, oy, "ЭКРАН 5″ 800×480", "FPC-40 · без меди/высоких", col=(8,12,18), outline=(90,120,160), fs=18)
    for k in keys:
        if k["id"].startswith("L_" if side == "L" else "R_"): _fp_key(d, k, W, H, ox, oy)
    ex = SPEC["controls"]["encoders_left" if side == "L" else "encoders_right"]
    for e in ex:
        px = (e["center_mm"][0] - ox) / w * W; py = H - (e["center_mm"][1] - oy) / h * H
        r = 7.0 * W / 180.0
        d.ellipse((px-r, py-r, px+r, py+r), outline=(226,186,112), width=3)
    for j in jacks:
        if not ((j["center_mm"][0] < 190) if side == "L" else (j["center_mm"][0] >= 190)): continue
        px = (j["center_mm"][0] - ox) / w * W; py = H - (j["center_mm"][1] - oy) / h * H
        d.ellipse((px-18, py-18, px+18, py+18), fill=(35,37,40), outline=(200,200,190), width=3)
    if side == "L":
        for c in CONNECTORS:
            if c["board"] == "panelL": _fp_conn(d, c, w, h, W, H, ox, oy, True)
        d.text((24, H - 58), "PANEL-2 left · клавиши 1–21 / энкодеры A–H / CV-GATE J01–J05 / F1", font=font(16), fill=(190,202,214))
    else:
        # battery keepout
        _fp_zone(d, 291.8, 55.0, 40.4, 67.0, w, h, W, H, ox, oy, "BATTERY 2×18650", "под PANEL-2", col=(28,22,18), outline=(120,90,60), fs=16)
        d.text((24, H - 110), "⚠ МЕЖПЛАТНЫЙ ШОВ НЕ ЗАВЕДЁН В REV1/СХЕМЕ", font=font(21), fill=(255,150,110))
        d.text((24, H - 82), "нужны 2 шлейфа (цифра+питание / аналог) или board-to-board — решение до трассировки", font=font(15), fill=(245,190,150))
        d.text((24, H - 58), "PANEL-2 right · клавиши 22–42 / энкодеры I–P / J06–J10 / F2", font=font(16), fill=(190,202,214))
    _fp_watermark(d, W, H, f"PANEL-2 {side} · КАРТА БЛОКОВ И РАЗЪЁМОВ · НЕ ТРАССИРОВКА · кабели — в 3D-слое «Связи»")
    return im

finish(make_core_floorplan(), os.path.join(OUT, "pcb_core.jpg"))
finish(make_pwr_floorplan(), os.path.join(OUT, "pcb_pwr.jpg"))
finish(make_panel_floorplan("L"), os.path.join(OUT, "pcb_panel_left.jpg"))
finish(make_panel_floorplan("R"), os.path.join(OUT, "pcb_panel_right.jpg"))


# ---------- copy STL + vendor ----------
for f in ("body_L.stl","body_R.stl","panel_L.stl","panel_R.stl","keycap_v17.stl"):
    shutil.copyfile(os.path.join(ROOT,"mechanical/stl_v05_B_light",f), os.path.join(MODELS,f))
th="/tmp/vp/node_modules/three"
for src,dst in ((f"{th}/build/three.module.js","three.module.js"),(f"{th}/build/three.core.js","three.core.js"),
                (f"{th}/examples/jsm/controls/OrbitControls.js","OrbitControls.js"),
                (f"{th}/examples/jsm/loaders/STLLoader.js","STLLoader.js"),
                (f"{th}/examples/jsm/renderers/CSS2DRenderer.js","CSS2DRenderer.js"),
                (f"{th}/examples/jsm/environments/RoomEnvironment.js","RoomEnvironment.js")):
    if os.path.exists(src): shutil.copyfile(src, os.path.join(VENDOR,dst))
    else: print("MISSING vendor", src)
print("virtual assets built:", OUT)
