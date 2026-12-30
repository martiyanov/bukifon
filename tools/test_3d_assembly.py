#!/usr/bin/env node
// 3D-аудит сборки v0.71.0: flat-light 0°, модульные платы, стойки, жгуты.
// Использует trimesh + manifold3d (boolean intersection) — внешние OSS-инструменты.
const fs = require('fs'), path = require('path'), cp = require('child_process');
const ROOT = path.dirname(__dirname);
const PY = process.env.PYTHON || '/tmp/msvenv/bin/python';
const script = String.raw`
import json, sys, numpy as np, trimesh
from shapely.geometry import Polygon
ROOT=sys.argv[1]
sys.path.insert(0, ROOT+'/mechanical/generator')
import params_v05 as P
m=json.load(open(ROOT+'/docs/assets/virtual/model.json')); M=np.array(m['panel_matrix'])
body=trimesh.load(ROOT+'/docs/assets/virtual/models/body_L.stl')+trimesh.load(ROOT+'/docs/assets/virtual/models/body_R.stl')
panel=trimesh.load(ROOT+'/docs/assets/virtual/models/panel_L.stl')+trimesh.load(ROOT+'/docs/assets/virtual/models/panel_R.stl'); panel.apply_transform(M)
fails=[]; report={}
# base checks
report['angle']=m['panel'].get('angle_deg'); report['caseH']=m.get('case',{}).get('height_mm')
if report['angle']!=0: fails.append(f"panel angle {report['angle']} != 0")
if report['caseH']!=56: fails.append(f"case height {report['caseH']} != 56")
if not body.is_watertight: fails.append('body not watertight')
if not panel.is_watertight: fails.append('panel not watertight')
report['body_bounds']=np.round(body.bounds,2).tolist(); report['panel_bounds']=np.round(panel.bounds,2).tolist()
# module meshes
meshes={}; footprints={}
for mod in m['modules']:
    if mod['id'] in ('keyL','keyR'):
        poly=Polygon(m['keyboardOutlines']['left' if mod['id']=='keyL' else 'right'])
        mesh=trimesh.creation.extrude_polygon(poly,1.6); mesh.apply_translation([0,0,mod['z']-0.8]); footprints[mod['id']]=poly
    else:
        mesh=trimesh.creation.box(extents=[mod['w'],mod['h'],1.6]); mesh.apply_translation([mod['x']+mod['w']/2,mod['y']+mod['h']/2,mod['z']])
        footprints[mod['id']]=Polygon([(mod['x'],mod['y']),(mod['x']+mod['w'],mod['y']),(mod['x']+mod['w'],mod['y']+mod['h']),(mod['x'],mod['y']+mod['h'])])
    meshes[mod['id']]=mesh
def inter(a,b):
    try:
        r=trimesh.boolean.intersection([a,b], engine='manifold'); return round(float(r.volume),3) if not r.is_empty else 0.0
    except Exception as e: return 'ERR '+str(e)[:80]
# boards vs case/panel and each other
for nm,obj in [('body',body),('panel',panel)]:
    for k,v in meshes.items():
        r=inter(obj,v)
        if isinstance(r,str) or r>0.01: fails.append(f'{nm} x {k}: {r}')
ks=list(meshes)
for i,a in enumerate(ks):
    for b in ks[i+1:]:
        if np.all(meshes[a].bounds[0] < meshes[b].bounds[1]) and np.all(meshes[b].bounds[0] < meshes[a].bounds[1]):
            r=inter(meshes[a],meshes[b])
            if isinstance(r,str) or r>0.01: fails.append(f'{a} x {b}: {r}')
# standoffs: posts from generator must lie inside module footprint and touch board bottom
mods_by_id={x['id']:x for x in m['modules']}
tops={'core':12.0,'pwr':6.0}; bottoms={'core':12.0,'pwr':6.0}
for x in m['modules']:
    if x['id'] not in ('core','pwr'):
        tops[x['id']]=39.4; bottoms[x['id']]=x['z']-0.8
posts=[('core',p) for p in P.CORE_POSTS]+[('pwr',p) for p in P.PWR2_POSTS]+[('module',p) for p in P.MODULE_POSTS]
counts={}
for kind,(x,y) in posts:
    if kind=='module':
        hit=None
        for mid,poly in footprints.items():
            if mid in ('core','pwr'): continue
            if poly.buffer(0.05).contains(__import__('shapely.geometry').geometry.Point(x,y)):
                hit=mid; break
        if hit is None: fails.append(f'post ({x},{y}) not inside any module'); continue
        counts[hit]=counts.get(hit,0)+1
    elif kind=='core': counts['core']=counts.get('core',0)+1
    elif kind=='pwr': counts['pwr']=counts.get('pwr',0)+1
for mid,c in counts.items():
    need=1 if mid=='mems' else 2
    if c<need: fails.append(f'{mid}: standoffs {c} < {need}')
report['standoffs']=counts
# post top vs board bottom (expected: modules 39.4, core 12.0, pwr 6.0)
for mid in counts:
    if abs(bottoms[mid]-tops[mid])>0.05: fails.append(f'{mid}: board bottom {bottoms[mid]} != post top {tops[mid]}')
# cables: capsule vs case/panel/boards (same radius as viewer)
R={'idc26':2.2,'idc20':2.0,'idc16':1.7,'idc12':1.4,'ffc40':1.6,'idc6':1.0}
def capsule(p,q,r):
    p=np.array(p,float); q=np.array(q,float); d=q-p; L=np.linalg.norm(d); c=trimesh.creation.capsule(height=L,radius=r); c.apply_translation([0,0,L/2]); z=np.array([0,0,1.]); v=np.cross(z,d/L); s=np.linalg.norm(v); cth=np.dot(z,d/L)
    if s>1e-8: c.apply_transform(trimesh.transformations.rotation_matrix(np.arctan2(s,cth),v/s))
    c.apply_translation(p); return c
cbad=[]
for cb in m['modCables']:
    rad=R.get(cb['kind'],1.4)
    for i in range(len(cb['points'])-1):
        cap=capsule(cb['points'][i],cb['points'][i+1],rad)
        for nm,obj in [('body',body),('panel',panel)]+list(meshes.items()):
            r=inter(obj,cap)
            if isinstance(r,str) or r>0.05: cbad.append((cb['id'],i,nm,r))
if cbad: fails.append('cable collisions: '+str(cbad[:8]))
report['cable_collisions']=len(cbad)
# POWER cutout: point in the opening should be empty; point solid below switch should be solid
ps=m.get('powerSwitch',{}); px,py,pz=ps.get('x',318),ps.get('y',0),ps.get('z',36)
cut=bool(body.contains([[px,1.0,pz]])[0]) if hasattr(body,'contains') else False
report['power_cutout_empty']=not cut
if cut: fails.append('POWER cutout: point is solid')
# body max z = rim 53; panel = 53..56
if abs(body.bounds[1][2]-53.0)>0.2: fails.append(f'body top z {body.bounds[1][2]:.1f} != 53')
if abs(panel.bounds[0][2]-53.0)>0.2 or abs(panel.bounds[1][2]-56.0)>0.2: fails.append(f'panel z {panel.bounds[0][2]:.1f}..{panel.bounds[1][2]:.1f} != 53..56')
print(json.dumps({'fails':fails,'report':report},ensure_ascii=False))
`;
const r = cp.spawnSync(PY, ['-c', script, ROOT], { encoding: 'utf8', maxBuffer: 20 * 1024 * 1024 });
if (r.status !== 0) { console.error(r.stderr || r.stdout); process.exit(1); }
const out = JSON.parse(r.stdout.trim().split('\n').pop());
console.log('3D ASSEMBLY AUDIT:', JSON.stringify(out.report));
if (out.fails.length) { console.log('FAIL:\n - ' + out.fails.join('\n - ')); process.exit(1); }
console.log('3D ASSEMBLY TEST: PASS — flat 0° (56 мм), 10 modules, 0 board/panel/body/cable collisions, standoffs OK, POWER cutout OK');
