#!/usr/bin/env python3
"""Генерация ассетов виртуального 3D-прототипа Букифона (визуальный концепт).

Выход:
  docs/assets/virtual/model.json            — геометрия/панель/платы для Three.js
  docs/assets/virtual/pcb_*.jpg             — КОНЦЕПТ-текстуры плат (трассы декоративные!)
  docs/assets/virtual/models/*.stl          — копии STL корпуса/клавиш
  docs/assets/virtual/vendor/*              — three.js + OrbitControls/STLLoader/CSS2DRenderer
  docs/assets/virtual/screen.jpg            — экран 800×480 (UI-рендер)
ВНИМАНИЕ: трассы на текстурах — художественная визуализация, НЕ электрически проверенная разводка.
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
data = {
  "panel": {"w": 380, "h": 210, "angle_deg": 8.0},
  "keys": [{"id": k["id"], "x": k["center_mm"][0], "y": k["center_mm"][1], "a": k["angle_deg"]} for k in keys],
  "encoders": [{"id": e["id"], "x": e["center_mm"][0], "y": e["center_mm"][1]} for e in encs],
  "jacks": [{"id": j["id"], "x": j["center_mm"][0], "y": j["center_mm"][1]} for j in jacks],
  "lcd": {"x": lcd["center_mm"][0], "y": lcd["center_mm"][1], "w": lcd["opening_size_mm"][0], "h": lcd["opening_size_mm"][1]},
  "faders": [{"id": f["id"], "x": f["slot"]["center_mm"][0], "y": f["slot"]["center_mm"][1]} for f in faders],
  "boards": {
    "core": dict(board_from_fit("CORE-2", 22.0), tex="pcb_core.jpg", name="CORE-2 rev.1"),
    "pwr": dict(board_from_fit("PWR-2", 9.5), tex="pcb_pwr.jpg", name="PWR-2 rev.1"),
    "panelL": dict(board_from_fit("PANEL-2-left", _panel_z), tex="pcb_panel_left.jpg", name="PANEL-2 left", mount="parallel_to_panel"),
    "panelR": dict(board_from_fit("PANEL-2-right", _panel_z), tex="pcb_panel_right.jpg", name="PANEL-2 right", mount="parallel_to_panel")
  },
  "panel_board": {"offset_below_panel_underside_mm": _panel_offset, "thickness_mm": _panel_t, "z_local": _panel_z, "source": "mechanical/board-fit/board-spec.json#mount_plane"},
  "board_fit_source": "mechanical/board-fit/board-spec.json (XY/габариты/толщина); z core/pwr — визуальные",
  "models": {"body_L": "models/body_L.stl", "body_R": "models/body_R.stl", "panel_L": "models/panel_L.stl",
             "panel_R": "models/panel_R.stl", "keycap": "models/keycap_v17.stl"},
  "panel_matrix": json.load(open(os.path.join(ROOT, "mechanical/generator/assembly_v05_B_light.json")))["panel_matrix"],
  "warn": "Трассы на платах — визуальный концепт (не электрически проверенная разводка)."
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

# ---------- copy STL + screen + vendor ----------
for f in ("body_L.stl","body_R.stl","panel_L.stl","panel_R.stl","keycap_v17.stl"):
    shutil.copyfile(os.path.join(ROOT,"mechanical/stl_v05_B_light",f), os.path.join(MODELS,f))
shutil.copyfile(os.path.join(ROOT,"docs/assets/ui-theme-night.jpg"), os.path.join(OUT,"screen.jpg"))
th="/tmp/vp/node_modules/three"
for src,dst in ((f"{th}/build/three.module.js","three.module.js"),(f"{th}/build/three.core.js","three.core.js"),
                (f"{th}/examples/jsm/controls/OrbitControls.js","OrbitControls.js"),
                (f"{th}/examples/jsm/loaders/STLLoader.js","STLLoader.js"),
                (f"{th}/examples/jsm/renderers/CSS2DRenderer.js","CSS2DRenderer.js"),
                (f"{th}/examples/jsm/environments/RoomEnvironment.js","RoomEnvironment.js")):
    if os.path.exists(src): shutil.copyfile(src, os.path.join(VENDOR,dst))
    else: print("MISSING vendor", src)
print("virtual assets built:", OUT)
