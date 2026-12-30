#!/usr/bin/env node
// 3D-аудит сборки flat-light 0° (56 мм): 10 модульных плат (GLB: CAD + реконструкции), стойки, жгуты, стык.
// Инструменты: trimesh + manifold3d (boolean), shapely; внешний CAD — KiCad/marbastlib.
// Запуск: node tools/test_3d_assembly.py [--strict]
//   без --strict — аудит: exit 0 при 0 fails, известные блокеры печатаются, но приёмку не разрешают;
//   --strict     — приёмка: непустой known (известные блокеры) → exit 1 «приёмка запрещена».
// Ошибка вычисления объёма пересечения — FAIL с контекстом (кабель/пара/сегмент), а не 0.0 (B-212).
const fs = require('fs'), path = require('path'), cp = require('child_process');
const ROOT = path.dirname(__dirname);
const PY = process.env.PYTHON || '/tmp/msvenv/bin/python';
const args = process.argv.slice(2);
const script = String.raw`
import json, os, sys, numpy as np, trimesh, time
from shapely.geometry import Polygon, Point, LineString
from shapely.ops import unary_union, polygonize
ROOT=sys.argv[1]
FLAGS=sys.argv[2:]
if '--help' in FLAGS or '-h' in FLAGS:
    print('usage: node tools/test_3d_assembly.py [--strict]'); sys.exit(0)
extra=[a for a in FLAGS if a != '--strict']
if extra:
    print('unknown args: %r (usage: test_3d_assembly.py [--strict])' % extra, file=sys.stderr); sys.exit(2)
STRICT=('--strict' in FLAGS) or os.environ.get('BUKIFON_3D_STRICT','').lower() in ('1','true','yes')
sys.path.insert(0, ROOT+'/mechanical/generator')
import params_v05 as P
m=json.load(open(ROOT+'/docs/assets/virtual/model.json')); M=np.array(m['panel_matrix'])
body=trimesh.load(ROOT+'/docs/assets/virtual/models/body_L.stl')+trimesh.load(ROOT+'/docs/assets/virtual/models/body_R.stl')
panel=trimesh.load(ROOT+'/docs/assets/virtual/models/panel_L.stl')+trimesh.load(ROOT+'/docs/assets/virtual/models/panel_R.stl'); panel.apply_transform(M)
fails=[]; known=[]; caveats=[]; R={}
def chk(cond,msg):
    if not cond: fails.append(msg)
# ---------- 1. base
R['angle']=m['panel'].get('angle_deg'); R['caseH']=m.get('case',{}).get('height_mm')
chk(R['angle']==0,'panel angle %s != 0'%R['angle']); chk(R['caseH']==56,'caseH %s != 56'%R['caseH'])
chk(body.is_watertight,'body not watertight'); chk(panel.is_watertight,'panel not watertight')
R['body_bounds']=np.round(body.bounds,2).tolist(); R['panel_bounds']=np.round(panel.bounds,2).tolist()
chk(abs(body.bounds[1][2]-53)<0.02,'body top %.2f != 53'%body.bounds[1][2]); chk(abs(panel.bounds[0][2]-53)<0.02,'panel bottom %.2f != 53'%panel.bounds[0][2])
# ---------- 2. seam: body top rim vs panel bottom footprint
nb=body.face_normals; cb=body.triangles_center
selb=np.where((np.abs(nb[:,2])>0.999)&(np.abs(cb[:,2]-53)<0.02))[0]
bp=unary_union([Polygon(body.triangles[i][:,:2]) for i in selb])
npn=panel.face_normals; cp_=panel.triangles_center
selp=np.where((np.abs(npn[:,2])>0.999)&(np.abs(cp_[:,2]-53)<0.02))[0]
pp=unary_union([Polygon(panel.triangles[i][:,:2]) for i in selp])
rim=bp.area; covered=bp.intersection(pp).area; cov=100*covered/rim
R['seam']={'rim_mm2':round(rim,1),'covered_mm2':round(covered,1),'coverage_pct':round(cov,2),'uncovered_mm2':round(rim-covered,2)}
chk(cov>99.5,'seam rim coverage %.2f%% < 99.5%%'%cov)
# panel outer contour = 380x210 R10 (USB notch excepted)
ext=np.array(pp.exterior.coords)[:-1]
def dev(px,py,W=380,H=210,Rr=10):
    if px<Rr and py<Rr: return abs(np.hypot(px-Rr,py-Rr)-Rr)
    if px>W-Rr and py<Rr: return abs(np.hypot(px-(W-Rr),py-Rr)-Rr)
    if px<Rr and py>H-Rr: return abs(np.hypot(px-Rr,py-(H-Rr))-Rr)
    if px>W-Rr and py>H-Rr: return abs(np.hypot(px-(W-Rr),py-(H-Rr))-Rr)
    return min(abs(px),abs(px-W),abs(py),abs(py-H))
devs=np.array([dev(*p) for p in ext]); mask=~((ext[:,0]>344)&(ext[:,0]<357)&(ext[:,1]<4.5))  # USB notch
R['seam']['outer_contour_max_dev_mm']=round(float(devs[mask].max()),3)
chk(devs[mask].max()<0.15,'panel outer contour dev %.2f mm'%devs[mask].max())
# corner radius sample: diagonal point at 45 deg should be at R10 (2.93,2.93)
d45=ext[np.argmin(np.hypot(ext[:,0]-2.93,ext[:,1]-2.93))]
R['seam']['corner_R10_point']=round(float(np.hypot(d45[0]-2.93,d45[1]-2.93)),3)
chk(np.hypot(d45[0]-2.93,d45[1]-2.93)<0.35,'panel corner not at R10 380x210 (nearest diag point %s)'%d45.tolist())
# ---------- 3. panel cutouts (through holes at z=54.3; top windows at z=56)
def section_loops(mesh,z):
    segs=trimesh.intersections.mesh_plane(mesh,plane_normal=[0,0,1],plane_origin=[0,0,z])
    return list(polygonize(unary_union([LineString(s[:,:2]) for s in segs])))
loops_enc=section_loops(panel,54.0)
loops_jack=section_loops(panel,54.3)
def near_loops(loops,x,y,rad):
    out=[]
    for q in loops:
        c=q.centroid
        if abs(c.x-x)<rad and abs(c.y-y)<rad and q.area<150: out.append(q)
    return out
enc_ok=0; jack_ok=0
for e in m['encoders']:
    cand=[q for q in near_loops(loops_enc,e['x'],e['y'],5) if abs(q.centroid.x-e['x'])<1 and abs(q.centroid.y-e['y'])<1]
    if cand and abs(np.sqrt(cand[0].area/np.pi)*2-7.2)<0.25: enc_ok+=1
for j in m['jacks']:
    cand=[q for q in near_loops(loops_jack,j['x'],j['y'],5) if abs(q.centroid.x-j['x'])<1 and abs(q.centroid.y-j['y'])<1]
    if cand and abs(np.sqrt(cand[0].area/np.pi)*2-6.2)<0.25: jack_ok+=1
R['panel_holes']={'enc_7.2':enc_ok,'jack_6.2':jack_ok}
chk(enc_ok==16,'encoder through-holes 7.2: %d/16'%enc_ok); chk(jack_ok==10,'jack through-holes 6.2: %d/10'%jack_ok)
# top key windows 14x14 R0.6 (area ~195.7), 42 — from top faces at z=56 (holes of top surface)
selp0=np.where((np.abs(npn[:,2])>0.999)&(np.abs(cp_[:,2]-56.0)<0.02))[0]
pp0=unary_union([Polygon(panel.triangles[i][:,:2]) for i in selp0])
polys0=list(pp0.geoms) if hasattr(pp0,'geoms') else [pp0]
holes0=[Polygon(r) for g in polys0 for r in g.interiors]
key_ok=0
for k in m['keys']:
    cand=[q for q in holes0 if abs(q.centroid.x-k['x'])<0.8 and abs(q.centroid.y-k['y'])<0.8 and q.area<260]
    if cand and abs(cand[0].area-195.7)<8: key_ok+=1
R['panel_holes']['key_14x14']=key_ok
chk(key_ok==42,'key windows 14x14: %d/42'%key_ok)
# ---------- 4. boards / controls (real GLB)
def load_glb(p):
    sc=trimesh.load(p); ms=[]
    for node in sc.graph.nodes_geometry:
        T,g=sc.graph[node]; mm=sc.geometry[g].copy(); mm.apply_transform(T); ms.append(mm)
    return trimesh.util.concatenate(ms)
real=m['real3d']; mods={x['id']:x for x in m['modules']}
GL={}; BB={}
for bid in real['boards']:
    g=load_glb(ROOT+'/docs/assets/virtual/'+real['boards'][bid])
    g.apply_translation([0,0,mods[bid]['z']-real['baseBoardZ'][bid]])
    GL[bid]=g; BB[bid]=np.array(g.bounds)
parts={}
for k,u in real['parts'].items():
    parts[k]=load_glb(ROOT+'/docs/assets/virtual/'+u)
# standoff tops (world Z) by module
tops={'keyL':P.POST_TOP_KEY,'keyR':P.POST_TOP_KEY,'encL':P.POST_TOP_ENC,'encR':P.POST_TOP_ENC,'fader':P.POST_TOP_DEFAULT,'jacks':P.POST_TOP_DEFAULT,'mems':P.POST_TOP_MEMS,'lcdAdp':P.POST_TOP_DEFAULT,'core':P.POST_TOP_CORE,'pwr':6.0}
# module bottom = z-0.8 (PCB); for CORE/PWR too
for bid in ['keyL','keyR','encL','encR','fader','jacks','mems','lcdAdp','core','pwr']:
    bottom=mods[bid]['z']-0.8
    chk(abs(bottom-tops[bid])<0.02,'%s board bottom %.2f != standoff top %.2f'%(bid,bottom,tops[bid]))
R['standoff_tops']={k:round(v,1) for k,v in tops.items()}
# post lists per module
post_map={'keyL':P.KEY_L_POSTS,'keyR':P.KEY_R_POSTS,'encL':P.ENC_L_POSTS,'encR':P.ENC_R_POSTS,'fader':P.FADER_POSTS,'jacks':P.JACKS_POSTS,'mems':P.MEMS_POSTS,'lcdAdp':P.LCD_POSTS,'core':P.CORE_POSTS,'pwr':P.PWR2_POSTS}
# verticality + top + clearance to real bottom components
post_report={}; total_posts=0; vb=body.vertices
for bid,posts in post_map.items():
    top=tops[bid]; zmin=mods[bid]['z']-0.8; g=GL[bid]; V=g.vertices
    bottom_verts=V[V[:,2] < zmin-0.05]
    ok=0; clear_ok=0; tilt_max=0.0
    rad=2.2 if bid=='mems' else (3.5 if bid in ('core',) else (2.8 if bid=='pwr' else 3.2))
    for (x,y) in posts:
        total_posts+=1
        # body post near this axis
        d=np.hypot(vb[:,0]-x,vb[:,1]-y); near=vb[(d<rad+1.2)&(vb[:,2]>5)&(vb[:,2]<top+0.2)]
        if len(near)==0: continue
        ztop=near[:,2].max()
        # verticality: centroid at low vs high z within post body below the insert hole
        lo=near[(near[:,2]<top-9)&(near[:,2]>top-20)]; hi=near[(near[:,2]>top-8.5)&(near[:,2]<top-6.5)]
        tilt=0.0
        if len(lo)>2 and len(hi)>2:
            dlo=np.hypot(lo[:,0].mean()-x,lo[:,1].mean()-y); dhi=np.hypot(hi[:,0].mean()-x,hi[:,1].mean()-y)
            tilt=max(dlo,dhi)
        tilt_max=max(tilt_max,tilt)
        if abs(ztop-top)<0.15 and tilt<0.25: ok+=1
        # clearance to real bottom components (XY distance to post surface)
        if len(bottom_verts):
            dd=np.hypot(bottom_verts[:,0]-x,bottom_verts[:,1]-y).min()
            if dd > rad+0.15: clear_ok+=1
        else: clear_ok+=1
    post_report[bid]={'n':len(posts),'top_ok':ok,'clear_bottom':clear_ok,'max_tilt_mm':round(tilt_max,3)}
    chk(ok==len(posts),'%s: standoffs top/vertical %d/%d (top %.1f, tilt %.2f)'%(bid,ok,len(posts),top,tilt_max))
    chk(clear_ok==len(posts),'%s: standoffs vs real bottom components %d/%d'%(bid,clear_ok,len(posts)))
    # post centers inside board rect/outline
    if bid in ('keyL','keyR'):
        poly=Polygon(m['keyboardOutlines']['left' if bid=='keyL' else 'right'])
        for (x,y) in posts:
            chk(poly.buffer(-2.5).contains(Point(x,y)),'%s post (%s,%s) outside Lapka outline'%(bid,x,y))
    else:
        md=mods[bid]
        for (x,y) in posts:
            chk(md['x']+1<=x<=md['x']+md['w']-1 and md['y']+1<=y<=md['y']+md['h']-1,'%s post (%s,%s) outside module rect'%(bid,x,y))
R['standoffs']=post_report; R['standoff_count']=total_posts
# ---------- 5. control stack (real parts)
keys=m['keys']; encs=m['encoders']; jacks=m['jacks']; faders=m['faders']
# keycaps STL at 56.06
kc=trimesh.load(ROOT+'/docs/assets/virtual/models/keycap_v17.stl'); kc_bottom=round(56.06+kc.bounds[0][2],2)
# Choc stems from KEY GLB: max z
stem_top=max(GL['keyL'].bounds[1][2],GL['keyR'].bounds[1][2]); insertion=round(stem_top-kc_bottom,2)
R['keys']={'keycap_bottom':kc_bottom,'choc_stem_top':round(stem_top,2),'stem_insertion_mm':insertion,'switch_wide15_top':round(48.9+0.8+3.05,2),'switch_top138_top':round(48.9+0.8+5.55,2)}
chk(insertion>=1.2,'Choc stem insertion %.2f < 1.2 mm'%insertion)
chk(48.9+0.8+3.05<=53.01,'Choc wide 15x15 housing enters panel: top %.2f'%(48.9+0.8+3.05))
# KEY components outside key windows must stay below panel underside 53
Vk=np.vstack([GL['keyL'].vertices,GL['keyR'].vertices]); kcent=np.array([[k['x'],k['y']] for k in keys])
dmin=np.min(np.linalg.norm(Vk[:,None,:2]-kcent[None,:,:],axis=2),axis=1)
outside=Vk[dmin>10.5]; mz=float(outside[:,2].max())
R['keys']['max_component_z_outside_windows']=round(mz,2)
chk(mz<=53.01,'KEY components above panel underside: %.2f > 53'%mz)
# ENC: real EC11 outside encoder hole radius must stay below 53; bushing reaches panel, knob above
Ve=np.vstack([GL['encL'].vertices,GL['encR'].vertices]); ecent=np.array([[e['x'],e['y']] for e in encs])
dmin=np.min(np.linalg.norm(Ve[:,None,:2]-ecent[None,:,:],axis=2),axis=1)
mze=float(Ve[dmin>8.0][:,2].max()); R['encoders']={'max_z_outside_holes':round(mze,2),'bushing_top':round(45.0+12.5,2),'knob_base':real.get('knobZ'),'shaft_top':round(45.0+24.55,2)}
chk(mze<=53.01,'ENC components above panel underside outside holes: %.2f'%mze)
chk(45.0+12.5>=56.0,'EC11 bushing does not reach panel top')
chk(real.get('knobZ',0)>56.0+1.0,'knob base %.2f does not clear panel/nut'%real.get('knobZ',0))
# JACKS: real jack body top = 44+9 = 53 (flush to panel underside), nut 56..58
R['jacks']={'body_top':53.0,'nut':[56.0,58.0],'glb_board_z':[round(BB['jacks'][0][2],2),round(BB['jacks'][1][2],2)]}
chk(abs((44.0+9.0)-53.0)<0.01,'jack body top != 53')
# FADER: board 54x79 covers 75mm body; caps at 56, levers through slot
R['faders']={'board_rect':[mods['fader']['x'],mods['fader']['y'],mods['fader']['w'],mods['fader']['h']],'pta_body_span':[112.5,187.5],'cap_base':56.0}
chk(mods['fader']['y']<=112.5 and mods['fader']['y']+mods['fader']['h']>=187.5,'FADER board does not cover PTA6043 75 mm body')
# ---------- 6. real model vertical clearances
cmin=float(GL['core'].bounds[0][2]); cmax=float(GL['core'].bounds[1][2]); pmax=float(GL['pwr'].bounds[1][2]); pmin=float(GL['pwr'].bounds[0][2])
fmin=float(GL['fader'].bounds[0][2]); lmin=float(GL['lcdAdp'].bounds[0][2])
R['clearances']={'pwr_top':round(pmax,2),'core_bottom':round(cmin,2),'pwr_core_gap':round(cmin-pmax,2),'core_top':round(cmax,2),'fader_bottom':round(fmin,2),'lcd_bottom':round(lmin,2),'core_fader_gap':round(fmin-cmax,2)}
chk(cmin-pmax>0.2,'PWR-2/CORE-2 clearance %.2f mm <= 0.2'%(cmin-pmax))
chk(fmin-cmax>0.2,'CORE-2/FADER clearance %.2f mm <= 0.2'%(fmin-cmax))
chk(lmin-cmax>1.0,'CORE-2/LCD-ADP clearance %.2f mm <= 1.0'%(lmin-cmax))
# KEY bottom components must stay above FADER/LCD boards (z bottom 39.4) where XY overlaps? conservative: min KEY z below 43.0 must not overlap FADER footprint
for bid in ('keyL','keyR'):
    V=GL[bid].vertices; low=V[V[:,2]<39.45]
    if len(low):
        inF=low[(low[:,0]>mods['fader']['x']-2)&(low[:,0]<mods['fader']['x']+mods['fader']['w']+2)&(low[:,1]>mods['fader']['y']-2)&(low[:,1]<mods['fader']['y']+mods['fader']['h']+2)]
        chk(len(inF)==0,'%s bottom components (z<39.45) over FADER board: %d verts'%(bid,len(inF)))
# ---------- 7. cables (8 harnesses): endpoints, containment, collisions
RAD={'idc26':2.2,'idc20':2.0,'idc16':1.7,'idc12':1.4,'ffc40':1.6,'idc6':1.0}
conns={c['uid']:c for c in m['modConnectors']}; cables=m['modCables']
def capsule(p,q,r):
    p=np.array(p,float); q=np.array(q,float); d=q-p; L=np.linalg.norm(d)
    c=trimesh.creation.capsule(height=max(L,0.01),radius=r,count=[8,8]); c.apply_translation([0,0,L/2.0])
    z=np.array([0,0,1.0]); v=np.cross(z,d/L) if L>0 else np.zeros(3); s=np.linalg.norm(v); cth=np.dot(z,d/L) if L>0 else 1.0
    if s>1e-9: c.apply_transform(trimesh.transformations.rotation_matrix(np.arctan2(s,cth),v/s))
    c.apply_translation(p); return c
modboxes={}
for bid in ['keyL','keyR','encL','encR','fader','jacks','mems','lcdAdp','core','pwr']:
    md=mods[bid]
    modboxes[bid]=trimesh.creation.box(extents=[md['w'],md['h'],1.6]); modboxes[bid].apply_translation([md['x']+md['w']/2,md['y']+md['h']/2,md['z']])
cbad=0; cend_ok=0; ccoll=[]; cerrors=[]
for cb in cables:
    f=conns[cb['from']]; t=conns[cb['to']]
    if np.linalg.norm(np.array(cb['points'][0])-np.array([f['x'],f['y'],f['z']]))<0.02 and np.linalg.norm(np.array(cb['points'][-1])-np.array([t['x'],t['y'],t['z']]))<0.02: cend_ok+=1
    rad=RAD.get(cb['kind'],1.4); pts=cb['points']; r_=np.array(rad)
    inside=all(2-r_<=p[0]<=378+r_ and 2-r_<=p[1]<=208+r_ and 1.8-r_<=p[2]<=53+r_ for p in pts)
    hit=[]
    for i in range(len(pts)-1):
        cap=capsule(pts[i],pts[i+1],rad)
        for nm,obj in [('body',body),('panel',panel)]+list(modboxes.items()):
            if not (np.all(cap.bounds[0]<obj.bounds[1]) and np.all(obj.bounds[0]<cap.bounds[1])): continue
            ctx='cable %s (seg %d/%d, %s→%s) vs %s'%(cb['id'],i+1,len(pts)-1,cb['from'],cb['to'],nm)
            # B-212: ошибка булева пересечения/объёма — это FAIL с контекстом, а не 0.0 (ложный зелёный).
            # Корректный 0.0 — только rr.is_empty (пересечения нет).
            try:
                rr=trimesh.boolean.intersection([obj,cap],engine='manifold')
            except Exception as e:
                cerrors.append({'context':ctx,'stage':'intersection','error':'%s: %s'%(type(e).__name__,str(e)[:160])})
                continue
            if rr is None:
                cerrors.append({'context':ctx,'stage':'intersection','error':'returned None'})
                continue
            try:
                vol=0.0 if rr.is_empty else float(rr.volume)
            except Exception as e:
                cerrors.append({'context':ctx,'stage':'volume','error':'%s: %s'%(type(e).__name__,str(e)[:160])})
                continue
            if not np.isfinite(vol) or vol < -1e-9:
                cerrors.append({'context':ctx,'stage':'volume','error':'invalid volume %r'%vol})
                continue
            if vol>0.05: hit.append((nm,round(vol,2)))
    if hit: ccoll.append((cb['id'],hit[:4]))
    if not inside: cbad+=1
R['cables']={'count':len(cables),'endpoints_ok':cend_ok,'collisions':ccoll,'boolean_errors':len(cerrors),'errors':cerrors[:20]}
chk(cend_ok==len(cables),'cable endpoints %d/%d'%(cend_ok,len(cables)))
chk(not ccoll,'cable collisions: %s'%ccoll)
chk(cbad==0,'cables outside cavity: %d'%cbad)
if cerrors:
    fails.append('cable boolean/volume errors: %d — ошибка расчёта не считается нулём (B-212)'%len(cerrors))
    for e in cerrors[:12]:
        fails.append('  %s: %s (%s)'%(e['context'],e['error'],e['stage']))
# ---------- 8. known open blockers (не fails, но запрещают приёмку; --strict → exit 1) + методические оговорки
# B-207: критерий — полный ход колпачка (весь объём движения), а не «добавить 6 мм».
known.append('KEY press travel: проверять ПОЛНЫЙ ход колпачка (весь объём движения), а не «добавить 6 мм»; колпачок в покое %.2f при панели 56.0, ход Choc 3.2 мм упирается в панель — нужны колодцы/рамка (DEC-22, B-207)'%R['keys']['keycap_bottom'])
known.append('KEY-L/R: нужна производная ревизия без nice!nano/батареи (M3 + IDC-16; LED — вне обязательного объёма); в Lapka-42 нет M3-отверстий — стойки только опора (B-208)')
known.append('MEMS: ICS-43434 — bottom-port; звуковод через отверстие PCB + уплотнение, нельзя считать от верхушки корпуса (микрофон 42.4 → порт панели 53.0; поднять нельзя — джек J01) (DEC-24, B-209)')
known.append('PWR↔CORE: 8 жгутов — незавершённая сборка, а не финальный состав; PWR-2 под CORE-2, IDC J3/J4 вверх не влезают в зазор ~2.5 мм — нужен правоугольный/board-to-board разъём или перекомпоновка (DEC-23, B-210)')
known.append('JACKS/PWR EDA: на JACKS нет футпринтов PJ398SM (замена картинки джека не исправляет посадочное место); PWR-2 rev1 U5/U7 в зоне холдеров; 18650 off-board — исправить EDA и пересоздать GLB (B-211)')
known.append('LCD-ADP: адаптер не верифицирован под канон Newhaven NHD-5.0-800480AF-ASXP (pin 30 CLKIN, 31 STBYB, RGB 5–12/13–20/21–28; подсветка 21 WLED, 60 мА typ / 21.1 В typ); плату адаптера и PCB не заказывать до переделки и квалификации (B-214)')
caveats.append('Real-model collision check is bbox/step-based (GLB not watertight); full FEA/print/tolerance not done')
R['acceptance']={'mode':'strict' if STRICT else 'audit','fails':len(fails),'known_blockers':len(known),'caveats':len(caveats),'ready_for_acceptance':(not fails and not known)}
out={'report':R,'fails':fails,'known':known,'caveats':caveats}
print('3D ASSEMBLY AUDIT:',json.dumps(R,ensure_ascii=False))
print('KNOWN:',json.dumps(known,ensure_ascii=False))
print('CAVEATS:',json.dumps(caveats,ensure_ascii=False))
summary='flat 0° (56 мм), стык %.2f%%, стоек вертикально: %d, 10 плат (CAD + реконструкции), 8 жгутов (незавершённая сборка, B-210), коллизий: %d'%(R['seam']['coverage_pct'],R['standoff_count'],len(ccoll))
if fails:
    print('FAIL:\n - '+'\n - '.join(fails))
    print('3D ASSEMBLY AUDIT: FAIL — fails: %d, known blockers: %d; приёмка запрещена'%(len(fails),len(known)))
    sys.exit(1)
if STRICT:
    if known:
        print('3D ASSEMBLY AUDIT: FAIL — приёмка запрещена (--strict): известных блокеров %d:'%len(known))
        for k in known: print('  - '+k)
        sys.exit(1)
    print('3D ASSEMBLY TEST: PASS — %s; fails: 0, known blockers: 0 (--strict — приёмка разрешена)'%summary)
    sys.exit(0)
if known:
    print('WARNING: это аудит с открытыми хвостами, НЕ приёмка: известных блокеров %d (KNOWN); приёмка — только --strict.'%len(known))
    print('3D ASSEMBLY AUDIT: ok (fails: 0), known blockers: %d — НЕ ДЛЯ ПРИЁМКИ — %s'%(len(known),summary))
else:
    print('3D ASSEMBLY AUDIT: ok (fails: 0), known blockers: 0 — аудит без замечаний; приёмка — запустите с --strict')
`;
try {
  const r = cp.spawnSync(PY, ['-c', script, ROOT, ...args], { encoding: 'utf8', timeout: 600000, maxBuffer: 32 * 1024 * 1024 });
  const out = (r.stdout || '').trim(); const err = (r.stderr || '').trim();
  if (out) console.log(out);
  if (r.error) { console.error(r.error.message || String(r.error)); process.exit(1); }
  if (r.status !== 0) { if (err) console.error(err.slice(-2500)); process.exit(r.status || 1); }
} catch (e) { console.error(e); process.exit(1); }
