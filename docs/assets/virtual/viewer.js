// Букифон — интерактивный виртуальный прототип (Three.js).
// ВАЖНО: это визуальный концепт: трассы на платах декоративные, не электрически проверенная разводка.
import * as THREE from 'three';
import { OrbitControls } from './vendor/OrbitControls.js';
import { STLLoader } from './vendor/STLLoader.js';
import { GLTFLoader } from './vendor/GLTFLoader.js';
import { CSS2DRenderer, CSS2DObject } from './vendor/CSS2DRenderer.js';
import { RoomEnvironment } from './vendor/RoomEnvironment.js';

const A = new URL('./', import.meta.url).href; // assets/virtual/
const BUILD = new URL(import.meta.url).searchParams.get('v') || '0.73.0';
const bust = (u) => u + (u.includes('?') ? '&' : '?') + 'v=' + encodeURIComponent(BUILD); // cache-busting: старые 8° STL/текстуры не должны подмешиваться
const RU = document.documentElement.lang.toLowerCase().startsWith('ru');
const L = (ru, en) => (RU ? ru : en);
const el = (id) => document.getElementById(id);
const stage = el('stage');
const statusEl = el('status');

const reduceMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
let needsRender = true; const requestRender = () => { needsRender = true; };
const state = { view: 'hero', caseMode: 0, explode: 0, labels: false, labelMode: 'off', boards: true, ui: true, cables: false, screen: 'main', auto: false, ready: false, hidePanelPCB: false, layout: 'modules' };

let renderer, labelRenderer, scene, camera, controls, root, groups = {}, pcbMats = [], screenMesh, screenTexMain, screenTexFx, keyMat, caseMat, panelMat, labelObjs = [], connLabelObjs = [];
let exploded = { ui: 0, panelPCB: 0, core: 0, pwr: 0 };
let baseY = {};
let DATA = null;

function setStatus(t) { if (statusEl) { statusEl.textContent = t; statusEl.style.display = t ? 'block' : 'none'; } }
function fail(err) {
  console.error(err);
  setStatus(L('Не удалось загрузить 3D-модель: ', 'Failed to load the 3D model: ') + (err && err.message || err) +
    L(' · Откройте страницу в Chrome/Edge/Safari с WebGL.', ' · Open this page in Chrome/Edge/Safari with WebGL.'));
}

function buildServiceBox(data) {
  const box = el('serviceBox'); if (!box || !data) return;
  const mod = state.layout === 'modules';
  const boards = mod ? (data.modules || []) : ((data.service && data.service.boards) || []);
  const cables = mod ? (data.modCables || []) : (data.cables || []);
  let html = `<h3>${L('Сервис: замена плат', 'Service: board swap')}</h3>` +
    `<p style="margin:4px 0 6px;font-size:12px">${mod ? L('Модульная компоновка — <b>проект</b>: 10 плат; каждая снимается после отключения своих жгутов (пайка не нужна).', 'Modular layout — a <b>proposal</b>: 10 boards; unplug each harness, then lift the board (no soldering).') : L('Каждая плата — заменяемый модуль: отключить ключёванные жгуты, снять крепёж, вынуть. Пайка пользователю не нужна (жгуты готовые).', 'Every board is a replaceable module: unplug keyed harnesses, remove fasteners, lift it out. No user soldering (harnesses are pre-made).')}</p>`;
  for (const b of boards) {
    const list = cables.filter((c) => String(c.from).startsWith(b.id + ':') || String(c.to).startsWith(b.id + ':'));
    const n = list.length, prop = list.some((c) => c.status === 'proposed');
    html += `<div class="svc"><span><b>${b.name}</b>${b.what ? `<br><span class="dim" style="font-size:11px">${L(b.what, b.what)}</span>` : ''}</span><span style="white-space:nowrap">${n} ${L('жгут', 'harness')}${n === 1 ? '' : (L('а', 's'))}${prop ? L(' · проект', ' · proposal') : ''}</span></div>`;
  }
  html += mod
    ? `<p class="small" style="margin:8px 0 0">${L('KEY-L/KEY-R — реальный контур PCB Lapka-42 (Edge.Cuts), повёрнут на ±18° под наши клавиши. LED-кольца под ручками убраны (решение владельца); per-key LED — проект B-161/B-193 (в оригинале Lapka-42 LED нет → нужна новая ревизия платы). 8 жгутов / 16 разъёмов; PWR↔CORE — не трассируется (нужен разъём/компоновка, B-191). CORE-2 — ESP32-P4, не Raspberry Pi (Pico был в CORE-1).', 'KEY-L/KEY-R use the real Lapka-42 PCB outline (Edge.Cuts), rotated ±18° to fit our keys. LED rings under knobs are removed (owner decision); per-key LEDs are a B-161/B-193 proposal (the original Lapka-42 has no LEDs, so a new PCB revision is required). 8 harnesses / 16 connectors; PWR↔CORE is not routed (needs connector/layout decision, B-191). CORE-2 is ESP32-P4, not Raspberry Pi (Pico was CORE-1).')}</p>`
    : `<p class="small" style="margin:8px 0 0">${L('B-148: правая PANEL-2 → CORE — <b>2 ключёванных жгута</b> (right→CORE) — сервисный проект, <b>не утверждён</b>; альтернатива — 2 шва right→left. FFC-40 — только LCD; у остальных разъёмов разные pin count/ключи; не путать J14/J16 без префикса платы.', 'B-148: right PANEL-2 → CORE — <b>2 keyed harnesses</b> (right→CORE), a service proposal, <b>not approved</b>; alternative — 2 right→left seams. FFC-40 is LCD only; other connectors use different pin counts/keys; never read J14/J16 without a board prefix.')}</p>`;
  box.innerHTML = html;
}

async function init() {
  const mres = await fetch(bust(A + 'model.json'));
  if (!mres.ok) throw new Error('model.json: HTTP ' + mres.status);
  const data = await mres.json();
  window.__model = data; DATA = data;
  buildServiceBox(data);

  const SHOT = new URLSearchParams(location.search).has('shot');
  let rendererTry; try { rendererTry = new THREE.WebGLRenderer({ canvas: stage, antialias: true, preserveDrawingBuffer: SHOT, alpha: false, powerPreference: 'high-performance' }); } catch (e) { throw new Error(L('WebGL недоступен: ', 'WebGL unavailable: ') + e.message); }
  renderer = rendererTry;
  stage.addEventListener('webglcontextlost', (e) => { e.preventDefault(); setStatus(L('WebGL-контекст потерян. Перезагрузите страницу.', 'WebGL context lost. Reload the page.')); });
  stage.addEventListener('webglcontextrestored', () => location.reload());
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, window.innerWidth < 900 ? 1.5 : 1.75));
  renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFShadowMap;
  renderer.toneMapping = THREE.ACESFilmicToneMapping; renderer.toneMappingExposure = 1.12;
  renderer.outputColorSpace = THREE.SRGBColorSpace;

  labelRenderer = new CSS2DRenderer(); labelRenderer.domElement.className = 'label-layer';
  (el('viewport') || stage.parentElement).appendChild(labelRenderer.domElement);
  labelRenderer.domElement.style.position = 'absolute'; labelRenderer.domElement.style.inset = '0';
  labelRenderer.domElement.style.pointerEvents = 'none';

  scene = new THREE.Scene();
  scene.background = new THREE.Color(0x15171b);
  scene.fog = new THREE.Fog(0x15171b, 1500, 3200);

  const pmrem = new THREE.PMREMGenerator(renderer);
  scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;

  camera = new THREE.PerspectiveCamera(34, 1, 5, 6000);
  camera.up.set(0, 0, 1);
  camera.position.set(-430, -470, 620);
  controls = new OrbitControls(camera, renderer.domElement);
  controls.target.set(190, 105, 42);
  controls.enableDamping = true; controls.dampingFactor = 0.08;
  controls.minDistance = 180; controls.maxDistance = 2400;
  controls.maxPolarAngle = Math.PI * 0.495;
  controls.update();
  controls.addEventListener('change', requestRender);

  // lights
  scene.add(new THREE.HemisphereLight(0xf4f7ff, 0x14161a, 1.0));
  const key = new THREE.DirectionalLight(0xfff1dc, 3.0); key.position.set(-360, -520, 900); key.castShadow = true;
  const sm = window.innerWidth < 900 ? 1024 : 2048;
  key.shadow.mapSize.set(sm, sm); key.shadow.camera.left = -480; key.shadow.camera.right = 480;
  key.shadow.camera.top = 480; key.shadow.camera.bottom = -480; key.shadow.camera.near = 100; key.shadow.camera.far = 2400;
  key.shadow.bias = -0.0008; key.shadow.normalBias = 1.2; scene.add(key);
  const fill = new THREE.DirectionalLight(0x9cc4ff, 1.1); fill.position.set(700, -240, 380); scene.add(fill);
  const rim = new THREE.DirectionalLight(0xffd9a0, 1.4); rim.position.set(140, 780, 420); scene.add(rim);

  // ground
  const ground = new THREE.Mesh(new THREE.PlaneGeometry(2600, 2600), new THREE.MeshStandardMaterial({ color: 0x1a1c20, roughness: 0.92, metalness: 0.05 }));
  ground.position.z = -1.2; ground.receiveShadow = true; scene.add(ground);
  const grid = new THREE.GridHelper(2000, 40, 0x2b3038, 0x22262c); grid.rotation.x = Math.PI / 2; grid.position.z = -1.1; grid.material.transparent = true; grid.material.opacity = 0.35; scene.add(grid); groups.ground = ground; groups.grid = grid;

  root = new THREE.Group(); scene.add(root);

  const loader = new STLLoader();
  const loadSTL = (url) => new Promise((res, rej) => loader.load(url, (g) => { g.computeVertexNormals(); res(g); }, undefined, rej));

  const [gBodyL, gBodyR, gPanelL, gPanelR, gKey] = await Promise.all([
    loadSTL(bust(A + data.models.body_L)), loadSTL(bust(A + data.models.body_R)),
    loadSTL(bust(A + data.models.panel_L)), loadSTL(bust(A + data.models.panel_R)), loadSTL(bust(A + data.models.keycap)),
  ]);

  // ----- real 3D models (v0.72.0): 10 boards + EC11/knobs + PTA6043/caps + PJ398SM (GLB, mm, world coords)
  const real = data.real3d || null;
  const glb = {};
  if (real) {
    const gltfLoader = new GLTFLoader();
    const loadGLB = (url) => new Promise((res, rej) => gltfLoader.load(url, (g) => res(g.scene), undefined, rej));
    const [boards, parts] = await Promise.all([
      Promise.all(Object.entries(real.boards).map(async ([k, u]) => [k, await loadGLB(bust(A + u))])),
      Promise.all(Object.entries(real.parts).map(async ([k, u]) => [k, await loadGLB(bust(A + u))])),
    ]);
    for (const [k, sc] of boards) glb[k] = sc;
    for (const [k, sc] of parts) glb[k] = sc;
  }
  const useRealBoards = !!(real && glb.keyL && glb.core && glb.pwr && glb.encL);
  const useRealControls = !!(real && glb.encBody && glb.encKnob && glb.ptaBody && glb.faderCap && glb.jack);
  const mods = {}; for (const x of (data.modules || [])) mods[x.id] = x;
  const shadowOn = (o) => o.traverse((c) => { if (c.isMesh) { c.castShadow = true; c.receiveShadow = true; } });

  // ----- materials
  caseMat = new THREE.MeshPhysicalMaterial({ color: 0x24272b, roughness: 0.62, metalness: 0.22, clearcoat: 0.25, clearcoatRoughness: 0.5 });
  panelMat = new THREE.MeshPhysicalMaterial({ color: 0x22252a, roughness: 0.5, metalness: 0.3, clearcoat: 0.35, clearcoatRoughness: 0.35 });
  keyMat = new THREE.MeshPhysicalMaterial({ color: 0xe6dfcf, roughness: 0.5, metalness: 0.02, clearcoat: 0.35, clearcoatRoughness: 0.5 });
  const knobMat = new THREE.MeshPhysicalMaterial({ color: 0x141518, roughness: 0.3, metalness: 0.55, clearcoat: 0.5, clearcoatRoughness: 0.35 });
  const metalMat = new THREE.MeshStandardMaterial({ color: 0xb9bdc2, roughness: 0.3, metalness: 0.95 });
  const darkMat = new THREE.MeshStandardMaterial({ color: 0x0d0e10, roughness: 0.5, metalness: 0.3 });
  const pcbEdgeMat = new THREE.MeshStandardMaterial({ color: 0x0b261f, roughness: 0.6, metalness: 0.1 });
  const labelMat = new THREE.MeshBasicMaterial({ color: 0xf2efe6 });

  function addSTL(geo, mat, parent, cast = true, receive = true) {
    const m = new THREE.Mesh(geo, mat); m.castShadow = cast; m.receiveShadow = receive; parent.add(m); return m;
  }

  // ----- case body
  groups.body = new THREE.Group(); root.add(groups.body);
  addSTL(gBodyL, caseMat, groups.body); addSTL(gBodyR, caseMat, groups.body);
  // rubber feet
  for (const [fx, fy] of [[28, 28], [352, 28], [28, 182], [352, 182]]) {
    const foot = new THREE.Mesh(new THREE.CylinderGeometry(7, 8, 3.5, 24), darkMat); foot.rotation.x = Math.PI / 2; foot.position.set(fx, fy, 1.6); foot.castShadow = true; groups.body.add(foot);
  }

  // ----- panel assembly matrix (from assembly_v05_B_light.json)
  const M = new THREE.Matrix4().set(...data.panel_matrix.flat());
  const mkPanelGroup = () => { const g = new THREE.Group(); g.matrixAutoUpdate = false; g.matrix.copy(M); root.add(g); return g; };

  // UI on panel: panels, keys, knobs, screen, faders, jacks
  groups.ui = new THREE.Group(); root.add(groups.ui);
  const uiLocal = new THREE.Group(); uiLocal.matrixAutoUpdate = false; uiLocal.matrix.copy(M); groups.ui.add(uiLocal);

  addSTL(gPanelL, panelMat, uiLocal); addSTL(gPanelR, panelMat, uiLocal);

  // keys (42) from spec
  const keyMeshes = [];
  for (const k of data.keys) {
    const m = new THREE.Mesh(gKey, keyMat); m.castShadow = true; m.receiveShadow = true;
    m.position.set(k.x, k.y, 63.06); m.rotation.z = THREE.MathUtils.degToRad(k.a); uiLocal.add(m);  // +angle: spec angle is CW in Y-down; fixes key overlaps
    keyMeshes.push(m);
  }
  // key-overlap audit (SAT, actual angle sign used above): must stay 0.
  function keyRectsOverlap(ka, kb, sign) {
    const poly = (k) => { const a = sign * k.a * Math.PI / 180, c = Math.cos(a), sn = Math.sin(a), w = 17.5 / 2, h = 16.5 / 2; return [[-w,-h],[w,-h],[w,h],[-w,h]].map(([dx,dy]) => [k.x + dx*c - dy*sn, k.y + dx*sn + dy*c]); };
    const p = poly(ka), q = poly(kb); let sep = false;
    for (const r of [p, q]) for (let i = 0; i < 4; i++) {
      const x1 = r[i][0], y1 = r[i][1], x2 = r[(i+1)%4][0], y2 = r[(i+1)%4][1];
      const ax = -(y2 - y1), ay = x2 - x1; let a0 = Infinity, a1 = -Infinity, b0 = Infinity, b1 = -Infinity;
      for (const [x,y] of p) { const v = ax*x + ay*y; a0 = Math.min(a0,v); a1 = Math.max(a1,v); }
      for (const [x,y] of q) { const v = ax*x + ay*y; b0 = Math.min(b0,v); b1 = Math.max(b1,v); }
      if (a1 <= b0 + 1e-9 || b1 <= a0 + 1e-9) { sep = true; break; }
    }
    return !sep;
  }
  // Audit reads ACTUAL mesh transforms (position + rotation.z), not spec data:
  // if the sign used above is flipped, keyOverlaps becomes non-zero and the test fails.
  const meshKeys = keyMeshes.map((m) => ({ x: m.position.x, y: m.position.y, a: THREE.MathUtils.radToDeg(m.rotation.z) }));
  const countOverlaps = (sign) => { let n = 0; for (let i = 0; i < meshKeys.length; i++) for (let j = i + 1; j < meshKeys.length; j++) { const a = meshKeys[i], b = meshKeys[j]; if (keyRectsOverlap({ x: a.x, y: a.y, a: a.a * sign }, { x: b.x, y: b.y, a: b.a * sign }, 1)) n++; } return n; };
  state.keyOverlaps = countOverlaps(1);
  state.keyOverlapsForSign = (sign) => countOverlaps(sign);   // negative fixture: sign=-1 must be > 0

  // encoders (16): real EC11E + knob Ø18×15 (v0.72.0) or procedural fallback
  for (let i = 0; i < data.encoders.length; i++) {
    const e = data.encoders[i];
    if (useRealControls) {
      const g = new THREE.Group();
      const ez = Number.isFinite(real.encBodyZ) ? real.encBodyZ : 41.0;
      const kz = Number.isFinite(real.knobZ) ? real.knobZ : 56.0;
      g.position.set(e.x, e.y, ez + 7.0);        // +7: uiLocal = panel local (world + 7)
      g.add(glb.encBody.clone(true));
      const k = glb.encKnob.clone(true); k.position.z = kz - ez; g.add(k);
      g.rotation.z = ((i * 47) % 360 - 180) * Math.PI / 180;
      shadowOn(g); uiLocal.add(g);
    } else {
      const g = new THREE.Group(); g.position.set(e.x, e.y, 63.0);
      const ring = new THREE.Mesh(new THREE.CylinderGeometry(7.8, 8.1, 1.0, 32), metalMat); ring.rotation.x = Math.PI / 2; ring.position.z = 0.5; ring.castShadow = true; g.add(ring);
      const body = new THREE.Mesh(new THREE.CylinderGeometry(6.9, 7.2, 12.5, 40), knobMat); body.rotation.x = Math.PI / 2; body.position.z = 6.6; body.castShadow = true; body.receiveShadow = true; g.add(body);
      const top = new THREE.Mesh(new THREE.CylinderGeometry(6.1, 6.8, 1.2, 40), knobMat); top.rotation.x = Math.PI / 2; top.position.z = 13.4; top.castShadow = true; g.add(top);
      const ptr = new THREE.Mesh(new THREE.BoxGeometry(0.9, 5.6, 0.35), labelMat); ptr.position.set(0, 2.1, 14.15); g.add(ptr);
      g.rotation.z = ((i * 47) % 360 - 180) * Math.PI / 180; uiLocal.add(g);
    }
  }
  // screen
  screenTexMain = await new THREE.TextureLoader().loadAsync(bust(A + 'screen-main.jpg')); screenTexFx = await new THREE.TextureLoader().loadAsync(bust(A + 'screen-fx.jpg'));
  for (const tx of [screenTexMain, screenTexFx]) { tx.colorSpace = THREE.SRGBColorSpace; tx.center.set(0.5, 0.5); tx.rotation = Math.PI; }
  const bezel = new THREE.Mesh(new THREE.BoxGeometry(112.4, 68.8, 0.8), darkMat); bezel.position.set(data.lcd.x, data.lcd.y, 63.15); bezel.castShadow = true; uiLocal.add(bezel);
  screenMesh = new THREE.Mesh(new THREE.PlaneGeometry(data.lcd.w, data.lcd.h), new THREE.MeshBasicMaterial({ map: screenTexMain, toneMapped: false }));
  screenMesh.position.set(data.lcd.x, data.lcd.y, 63.62); uiLocal.add(screenMesh);
  // faders (2): real PTA6043 body + cap/lever (v0.72.0) or procedural fallback
  data.faders.forEach((f, i) => {
    if (useRealControls) {
      const b = glb.ptaBody.clone(true); b.position.set(f.x, f.y, (real.ptaZ || 41.0) + 7.0); shadowOn(b); uiLocal.add(b);
      const c = glb.faderCap.clone(true); c.position.set(f.x, f.y + (i ? 8 : -8), (real.faderCapZ || 56.0) + 7.0); shadowOn(c); uiLocal.add(c);
    } else {
      const cap = new THREE.Mesh(new THREE.BoxGeometry(14, 7.2, 8.5), new THREE.MeshPhysicalMaterial({ color: 0x2a2d31, roughness: 0.4, metalness: 0.3, clearcoat: 0.3 }));
      cap.position.set(f.x, f.y + (i ? 8 : -8), 63 + 4.4); cap.castShadow = true; uiLocal.add(cap);
      const line = new THREE.Mesh(new THREE.BoxGeometry(9, 0.8, 0.3), labelMat); line.position.set(f.x, f.y + (i ? 8 : -8), 63 + 8.75); uiLocal.add(line);
    }
  });
  // top jacks (10): real PJ398SM (v0.72.0) or procedural fallback
  for (const j of data.jacks) {
    if (useRealControls) {
      const m = glb.jack.clone(true); m.position.set(j.x, j.y, (real.jackZ || 44.0) + 7.0); shadowOn(m); uiLocal.add(m);
    } else {
      const nut = new THREE.Mesh(new THREE.CylinderGeometry(5.4, 5.4, 2.0, 32), metalMat); nut.rotation.x = Math.PI / 2; nut.position.set(j.x, j.y, 63.8); nut.castShadow = true; uiLocal.add(nut);
      const hole = new THREE.Mesh(new THREE.CylinderGeometry(3.0, 3.0, 2.4, 24), darkMat); hole.rotation.x = Math.PI / 2; hole.position.set(j.x, j.y, 64.2); uiLocal.add(hole);
    }
  }
  // mic LED + port hint
  const led = new THREE.Mesh(new THREE.CylinderGeometry(1.0, 1.0, 0.6, 16), new THREE.MeshBasicMaterial({ color: 0x55ff88 })); led.rotation.x = Math.PI / 2; led.position.set(116, 10.5, 63.35); uiLocal.add(led);

  // ----- PCB boards
  const texLoader = new THREE.TextureLoader();
  const boardMats = {};
  for (const [key, tex] of [['core', 'pcb_core.jpg'], ['pwr', 'pcb_pwr.jpg'], ['panelL', 'pcb_panel_left.jpg'], ['panelR', 'pcb_panel_right.jpg']]) {
    const t = await texLoader.loadAsync(bust(A + tex)); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = Math.min(8, renderer.capabilities.getMaxAnisotropy()); t.center.set(0.5, 0.5); t.rotation = Math.PI; // читаемо со стороны фейдеров (лицом к инструменту)
    boardMats[key] = { tex: t, plain: null };
  }
  function makeBoard(b, w, h) {
    const g = new THREE.Group();
    const base = new THREE.Mesh(new THREE.BoxGeometry(w, h, 1.6), pcbEdgeMat); base.castShadow = true; base.receiveShadow = true; g.add(base);
    const mat = new THREE.MeshStandardMaterial({ map: boardMats[b].tex, roughness: 0.55, metalness: 0.22, color: 0xffffff });
    mat.userData = { key: b }; pcbMats.push(mat);
    const top = new THREE.Mesh(new THREE.PlaneGeometry(w - 0.6, h - 0.6), mat); top.position.z = 0.83; top.receiveShadow = true; g.add(top);
    g.userData.mat = mat; g.userData.top = top;
    return g;
  }
  // ----- PCB boards: real GLBs (v0.72.0) or legacy procedural boxes
  groups.panelPCB = new THREE.Group(); root.add(groups.panelPCB);
  groups.core = new THREE.Group(); root.add(groups.core);
  groups.pwr = new THREE.Group(); root.add(groups.pwr);
  let panelPcbLocal = null;
  if (useRealBoards) {
    for (const k of ['core', 'pwr']) {
      const m = glb[k].clone(true);
      m.position.z = mods[k].z - (real.baseBoardZ[k] || 0);
      shadowOn(m); groups[k].add(m);
    }
  } else {
    // legacy fallback: textured boxes (4-board layout)
    panelPcbLocal = new THREE.Group(); panelPcbLocal.matrixAutoUpdate = false; panelPcbLocal.matrix.copy(M); groups.panelPCB.add(panelPcbLocal);
    for (const side of ['panelL', 'panelR']) {
      const b = data.boards[side]; const g = makeBoard(side, b.w, b.h);
      g.position.set(b.x + b.w / 2, b.y + b.h / 2, b.z); panelPcbLocal.add(g);
    }
    { const b = data.boards.core; const g = makeBoard('core', b.w, b.h); g.position.set(b.x + b.w / 2, b.y + b.h / 2, b.z); groups.core.add(g); }
    { const b = data.boards.pwr; const g = makeBoard('pwr', b.w, b.h); g.position.set(b.x + b.w / 2, b.y + b.h / 2, b.z); groups.pwr.add(g); }
  }

  // small rear connectors (visual, on high side y≈0): 11 cutouts
  const rearX = [30, 44, 91, 120.5, 140, 160, 172, 184, 196, 208, 220];
  const rear = new THREE.Group(); groups.body.add(rear);
  for (const x of rearX) {
    const c = new THREE.Mesh(new THREE.CylinderGeometry(3.6, 3.6, 3.0, 20), new THREE.MeshStandardMaterial({ color: 0x6b6f74, roughness: 0.5, metalness: 0.7 })); c.rotation.x = Math.PI / 2; c.position.set(x, -1.2, 14 + (Math.abs(x - 125) < 30 ? 22 : 0)); c.castShadow = true; rear.add(c);
  }

  // ----- CSS2D labels
  const labels = new THREE.Group(); root.add(labels); groups.labels = labels;
  function label(text, x, y, z, cls = '', parent = labels) {
    const d = document.createElement('div'); d.className = 'lbl ' + cls; d.textContent = text;
    const o = new CSS2DObject(d); o.position.set(x, y, z); parent.add(o); labelObjs.push(o); return o;
  }
  if (!useRealBoards) {
    label(L('CORE-2 · ESP32-P4 + C6 · 6 слоёв', 'CORE-2 · ESP32-P4 + C6 · 6 layers'), 50, 4, 3, 'gold', groups.core);
    label(L('PWR-2 · ±12 В / +5 В / BMS', 'PWR-2 · ±12 V / +5 V / BMS'), 45, 35, 4, 'gold', groups.pwr);
    label(L('PANEL-2 left · 4 слоя', 'PANEL-2 left · 4 layers'), 100, 105, 57, 'blue', panelPcbLocal);
    label(L('PANEL-2 right · 4 слоя', 'PANEL-2 right · 4 layers'), 280, 105, 57, 'blue', panelPcbLocal);
  }
  label('USB-C HS', 104, 182, 63.5, 'muted', uiLocal);
  label(L('5″ 800×480', '5″ 800×480'), 190, 92, 70, 'accent', uiLocal);
  label('42× Lapka-42', 85, 155, 76, 'accent', uiLocal);

  // ----- cables & connector map (world mm; proposal based on rev1 connector coords)
  groups.cables = new THREE.Group(); root.add(groups.cables);
  groups.connLabels = new THREE.Group(); root.add(groups.connLabels);
  const CABLE_R = { idc26: 2.2, idc20: 2.0, idc16: 1.7, idc12: 1.4, ffc40: 1.6, idc6: 1.0, proposed: 0.9 };
  const CABLE_NAME = {
    ffc40: L('FFC-40 LCD', 'FFC-40 LCD'),
    idc16: L('IDC-16 цифра/питание', 'IDC-16 digital/power'),
    idc26: L('IDC-26 аналог', 'IDC-26 analog'),
    idc6: L('IDC-6 MEMS mic', 'IDC-6 MEMS mic'),
    idc20: L('IDC-20 питание', 'IDC-20 power'),
    idc12: L('IDC-12 управление', 'IDC-12 control'),
    proposed: L('⚠ межплатный шов — проект', '⚠ inter-board link — proposal')
  };
  function makeConnLabel(text, short, x, y, z, cls, parent) {
    const d = document.createElement('div'); d.className = 'lbl ' + cls; d.dataset.full = text; d.dataset.short = short || text; d.textContent = state.labelMode === 'full' ? text : (short || text);
    const o = new CSS2DObject(d); o.position.set(x, y, z); parent.add(o); return o;
  }
  const SHORT = { lcd: 'P_LCD', dig: 'P_DIG', ana: 'P_ANA', mems: 'P_MEMS', pwr20: 'P_PWR', pwr12: 'P_CTRL', 'right-dig': 'R_DIG', 'right-ana': 'R_ANA' };
  const connById = {}; for (const c of (data.connectors || [])) connById[c.uid || c.id] = c;
  // small connector blocks at the anchor positions
  const connMatMajor = new THREE.MeshStandardMaterial({ color: 0x3a3220, emissive: 0x8a6a25, emissiveIntensity: 0.55, roughness: 0.5, metalness: 0.35 });
  const connMatMinor = new THREE.MeshStandardMaterial({ color: 0x2a2c2f, emissive: 0x4a4430, emissiveIntensity: 0.3, roughness: 0.6, metalness: 0.3 });
  const majorConn = new Set(['J12','J13','J14','J16','J15','J19','J17','J18','J3','J4']);
  for (const c of (data.connectors || [])) {
    const sz = { idc26: [12, 5, 3.2], idc20: [10, 5, 3.2], idc16: [9, 4.4, 3], idc12: [7, 4.0, 2.8], ffc40: [8, 5, 2.6], fpc: [8, 4.5, 2.2], idc6: [7, 3, 2.4] }[c.kind] || [8, 4, 3];
    const m = new THREE.Mesh(new THREE.BoxGeometry(sz[0], sz[2], sz[1]), majorConn.has(c.id) ? connMatMajor : connMatMinor);
    m.position.set(c.x, c.y, c.z - (c.board === 'panelL' ? 1.2 : -1.2)); m.castShadow = false; groups.cables.add(m);
  }
  // cable tubes + labels
  for (const cb of (data.cables || [])) {
    const pts = cb.points.map((p) => new THREE.Vector3(p[0], p[1], p[2]));
    const curve = new THREE.CatmullRomCurve3(pts, false, 'catmullrom', 0.35);
    const geo = new THREE.TubeGeometry(curve, 48, CABLE_R[cb.kind] || 1.4, 8, false);
    const col = new THREE.Color(cb.color || '#e8b047');
    const mat = new THREE.MeshStandardMaterial({ color: col, roughness: 0.45, metalness: 0.15, emissive: col.clone().multiplyScalar(cb.status === 'proposed' ? 0.35 : 0.16), transparent: cb.status === 'proposed', opacity: cb.status === 'proposed' ? 0.85 : 1.0 });
    const mesh = new THREE.Mesh(geo, mat); mesh.renderOrder = 3; groups.cables.add(mesh);
    const mid = curve.getPoint(0.5);
    const off = ({ lcd: [-8, 22, 8], dig: [12, -22, 8], ana: [-30, 14, 10], mems: [-28, 26, 10], pwr20: [-30, -24, 8], pwr12: [44, 6, 8], 'right-dig': [38, 16, 12], 'right-ana': [42, 34, 12] })[cb.id] || [0, 12, 8];
    let txt = (CABLE_NAME[cb.kind] || cb.id);
    const fb = connById[cb.from], tb = connById[cb.to];
    const fid = fb ? fb.id : cb.from, tid = tb ? tb.id : cb.to;
    if (fb && tb) txt = fid + ' (' + fb.board + ') → ' + tid + ' (' + tb.board + ') · ' + txt;
    else txt = fid + ' → ' + tid + ' · ' + txt;
    if (cb.status === 'proposed') txt += L(' · ПРОЕКТ (B-148)', ' · PROPOSAL (B-148)');
    const shortTxt = cb.short || SHORT[cb.id] || (fid + '→' + tid);
    const lbl = makeConnLabel(txt, shortTxt, mid.x + off[0], mid.y + off[1], mid.z + off[2], 'cable' + (cb.status === 'proposed' ? ' proposed' : ''), groups.connLabels);
    connLabelObjs.push(lbl);
  }
  groups.cables.visible = false; groups.connLabels.visible = false;


  // ===== MODULAR LAYOUT (v0.70.0 proposal): single-function boards; KEY-L/R = real Lapka-42 outline =====
  groups.modules = new THREE.Group(); root.add(groups.modules);
  groups.modLabels = new THREE.Group(); root.add(groups.modLabels);
  groups.modCables = new THREE.Group(); root.add(groups.modCables);
  groups.modConnLabels = new THREE.Group(); root.add(groups.modConnLabels);
  const modMatTop = new THREE.MeshStandardMaterial({ color: 0x123c33, roughness: 0.62, metalness: 0.18 });
  const modEdge = pcbEdgeMat;
  function moduleTexture(mod) {
    const c = document.createElement('canvas'); c.width = 512; c.height = Math.max(160, Math.round(512 * mod.h / mod.w));
    const x = c.getContext('2d');
    x.fillStyle = '#123a31'; x.fillRect(0, 0, c.width, c.height);
    x.strokeStyle = '#4d8d7a'; x.lineWidth = 7; x.strokeRect(9, 9, c.width - 18, c.height - 18);
    x.strokeStyle = 'rgba(160,220,200,.16)'; x.lineWidth = 1;
    for (let gx = 28; gx < c.width; gx += 22) { x.beginPath(); x.moveTo(gx, 16); x.lineTo(gx, c.height - 16); x.stroke(); }
    for (let gy = 28; gy < c.height; gy += 22) { x.beginPath(); x.moveTo(16, gy); x.lineTo(c.width - 16, gy); x.stroke(); }
    x.fillStyle = '#d7f6e8'; x.font = 'bold ' + Math.min(64, c.width / 8) + 'px -apple-system, Arial'; x.textAlign = 'center'; x.textBaseline = 'middle';
    x.fillText(mod.name, c.width / 2, c.height / 2 - 8);
    x.fillStyle = '#8bc7b4'; x.font = '22px -apple-system, Arial'; x.fillText(mod.kind.toUpperCase(), c.width / 2, c.height / 2 + 44);
    const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 4; t.center.set(0.5, 0.5); t.rotation = Math.PI; return t;
  }
  function makeModuleBoard(mod) {
    if (mod.id === 'core' || mod.id === 'pwr') return;
    const g = new THREE.Group();
    if (mod.outline && data.keyboardOutlines && data.keyboardOutlines[mod.outline]) {
      const pts = data.keyboardOutlines[mod.outline].map(([x, y]) => new THREE.Vector2(x, y));
      const shape = new THREE.Shape(pts);
      const base = new THREE.Mesh(new THREE.ExtrudeGeometry(shape, { depth: 1.6, bevelEnabled: false, curveSegments: 1 }), pcbEdgeMat);
      base.position.z = mod.z - 0.8; base.castShadow = true; base.receiveShadow = true; g.add(base);
      const topShape = new THREE.ShapeGeometry(shape);
      const topMat = new THREE.MeshStandardMaterial({ color: 0x123c33, roughness: 0.62, metalness: 0.18, side: THREE.DoubleSide });
      const top = new THREE.Mesh(topShape, topMat); top.position.z = mod.z + 0.83; top.receiveShadow = true; g.add(top);
      // board label in the middle of key field
      label((mod.outline === 'right' ? 'KEY-R' : 'KEY-L') + L(' · Lapka-42 PCB', ' · Lapka-42 PCB'), mod.x + mod.w / 2, mod.y + mod.h / 2 - 6, mod.z + 12, 'blue', groups.modLabels);
    } else {
      const base = new THREE.Mesh(new THREE.BoxGeometry(mod.w, mod.h, 1.6), pcbEdgeMat); base.position.z = 0; base.castShadow = true; base.receiveShadow = true; g.add(base);
      const tex = moduleTexture(mod);
      const mat = new THREE.MeshStandardMaterial({ map: tex, roughness: 0.55, metalness: 0.18 });
      const top = new THREE.Mesh(new THREE.PlaneGeometry(mod.w - 0.6, mod.h - 0.6), mat); top.position.z = 0.83; top.receiveShadow = true; g.add(top);
      g.position.set(mod.x + mod.w / 2, mod.y + mod.h / 2, mod.z);
      label(mod.name, mod.x + mod.w / 2, mod.y + mod.h / 2, mod.z + 8, 'blue', groups.modLabels);
    }
    groups.modules.add(g);
    if (mod.outline) g.position.set(0, 0, 0); // outline points are already world
  }
  if (useRealBoards) {
    for (const mod of (data.modules || [])) {
      if (mod.id === 'core' || mod.id === 'pwr') continue;
      const src = glb[mod.id];
      if (src) {
        const m = src.clone(true);
        m.position.z = mod.z - (real.baseBoardZ[mod.id] || 40.2);
        shadowOn(m); groups.modules.add(m);
      }
      label(mod.name + (mod.outline ? L(' · Lapka-42 PCB', ' · Lapka-42 PCB') : ''), mod.x + mod.w / 2, mod.y + mod.h / 2, mod.z + (mod.outline ? 14 : 8), 'blue', groups.modLabels);
    }
    // CORE/PWR labels follow their groups (explode)
    if (mods.core) label(L('CORE-2 · ESP32-P4 + C6 · 6 слоёв', 'CORE-2 · ESP32-P4 + C6 · 6 layers'), mods.core.x + mods.core.w / 2, mods.core.y + mods.core.h / 2, mods.core.z + 12, 'gold', groups.core);
    if (mods.pwr) label(L('PWR-2 · ±12 В / +5 В / BMS', 'PWR-2 · ±12 V / +5 V / BMS'), mods.pwr.x + mods.pwr.w / 2, mods.pwr.y + mods.pwr.h / 2, mods.pwr.z + 10, 'gold', groups.pwr);
  } else {
    for (const mod of (data.modules || [])) makeModuleBoard(mod);
  }

  // power switch (rear wall, right of the audio row; cutout not in STL yet — B-190)
  groups.powerSwitch = new THREE.Group(); root.add(groups.powerSwitch);
  if (data.powerSwitch) {
    const ps = data.powerSwitch;
    const swBase = new THREE.Mesh(new THREE.BoxGeometry(17, 3.2, 9), new THREE.MeshStandardMaterial({ color: 0x15181b, roughness: 0.6, metalness: 0.4 }));
    swBase.position.set(ps.x, ps.y, ps.z); groups.powerSwitch.add(swBase);
    const swRocker = new THREE.Mesh(new THREE.BoxGeometry(11, 4.4, 6), new THREE.MeshStandardMaterial({ color: 0x9c2a2a, roughness: 0.45, metalness: 0.2, emissive: 0x3a0b0b, emissiveIntensity: 0.35 }));
    swRocker.position.set(ps.x, ps.y - 1.2, ps.z); groups.powerSwitch.add(swRocker);
    const pLed = new THREE.Mesh(new THREE.CylinderGeometry(1.4, 1.4, 1, 16), new THREE.MeshBasicMaterial({ color: 0x63ff9a }));
    pLed.rotation.x = Math.PI / 2; pLed.position.set(ps.x - 15, ps.y - 1.5, ps.z + 2); groups.powerSwitch.add(pLed);
    const powerLabel = label(L('POWER — выключатель', 'POWER — on/off switch'), ps.x, ps.y - 9, ps.z + 12, 'accent', groups.powerSwitch); powerLabel.userData = { always: true };
  }

  // v0.72.0: LED-слой (кольца под ручками и per-key точки) убран из 3D — решение владельца
  // «кольца не надо, без них пока» + принцип обоснованности/минимализма (CONCEPT §7).
  // LED-подсветка остаётся в бэклоге (B-161/B-193) и в демо (B-163); вернём с ревизией плат.
  groups.bottomLabels = new THREE.Group(); root.add(groups.bottomLabels);
  const bottomLabel = (text, x, y, z) => { const d = document.createElement('div'); d.className = 'lbl blue'; d.textContent = text; const o = new CSS2DObject(d); o.position.set(x, y, z); groups.bottomLabels.add(o); return o; };
  for (const mod of (data.modules || [])) bottomLabel(mod.name + L(' · снизу', ' · bottom'), mod.x + mod.w / 2, mod.y + mod.h / 2, mod.z - 14);
  groups.bottomLabels.visible = false;

  // modular harnesses: 20 connectors / 10 cables
  function makeModConnector(c) {
    const dims = { idc26: [13, 5.5, 3.6], idc20: [11, 5.5, 3.6], idc16: [9.5, 5, 3.2], idc12: [7.5, 4.4, 3], ffc40: [9, 5.2, 2.2], fpc: [8, 4.5, 2.2], idc6: [7, 3.2, 2.6] };
    const [w, d, h] = dims[c.kind] || [8, 4, 3];
    const g = new THREE.Group();
    const base = new THREE.Mesh(new THREE.BoxGeometry(w, d, h * 0.55), connMatMinor); base.position.z = h * 0.27; g.add(base);
    if (c.kind === 'ffc40' || c.kind === 'fpc') {
      const bar = new THREE.Mesh(new THREE.BoxGeometry(w * 0.92, d * 0.86, 1.0), new THREE.MeshStandardMaterial({ color: 0x2a2216, roughness: 0.45, metalness: 0.35, emissive: 0x6b4a1e, emissiveIntensity: 0.35 }));
      bar.position.z = h * 0.72; g.add(bar);
      const lock = new THREE.Mesh(new THREE.BoxGeometry(w * 0.95, 1.2, 1.3), connMatMajor); lock.position.set(0, d * 0.48, h * 0.7); g.add(lock);
    } else {
      const shroud = new THREE.Mesh(new THREE.BoxGeometry(w * 0.92, d * 1.08, h * 0.75), new THREE.MeshStandardMaterial({ color: 0x363129, roughness: 0.55, metalness: 0.35, emissive: 0x5b4520, emissiveIntensity: 0.3 }));
      shroud.position.z = h * 0.82; g.add(shroud);
      const key = new THREE.Mesh(new THREE.BoxGeometry(1.8, 1.2, h * 0.45), connMatMajor); key.position.set(w * 0.28, 0, h * 1.1); g.add(key);
      for (let i = 0; i < Math.min(6, Math.round(w / 2)); i++) { const pin = new THREE.Mesh(new THREE.BoxGeometry(0.6, 0.6, 0.7), connMatMajor); pin.position.set(-w * 0.34 + i * w * 0.12, 0, h * 1.36); g.add(pin); }
    }
    g.position.set(c.x, c.y, c.z + (c.board === 'core' || c.board === 'pwr' ? 2.0 : 1.0));
    return g;
  }
  const modConnById = {}; for (const c of (data.modConnectors || [])) modConnById[c.uid] = c;
  // v0.72.0: при реальных GLB разъёмы уже в моделях плат — процедурные боксы не дублируем
  if (!useRealBoards) for (const c of (data.modConnectors || [])) groups.modCables.add(makeModConnector(c));
  const modOff = { kl: [0, 0, 8], kr: [0, 0, 8], el: [16, 4, 8], er: [-16, 4, 8], fad: [22, 0, 8], jacks: [-30, 0, 8], mems: [-20, 8, 8], lcd: [-16, 0, 8], pwr20: [-24, -12, 8], pwr12: [30, 8, 8] };
  for (const cb of (data.modCables || [])) {
    const pts = cb.points.map((p) => new THREE.Vector3(p[0], p[1], p[2]));
    const curve = new THREE.CatmullRomCurve3(pts, false, 'catmullrom', 0.35);
    const geo = new THREE.TubeGeometry(curve, 40, CABLE_R[cb.kind] || 1.4, 8, false);
    const col = new THREE.Color(cb.color || '#e8b047');
    const mat = new THREE.MeshStandardMaterial({ color: col, roughness: 0.45, metalness: 0.15, emissive: col.clone().multiplyScalar(0.18) });
    const mesh = new THREE.Mesh(geo, mat); mesh.renderOrder = 3; groups.modCables.add(mesh);
    const mid = curve.getPoint(0.5); const fb = modConnById[cb.from], tb = modConnById[cb.to];
    const fid = fb ? fb.id : cb.from, tid = tb ? tb.id : cb.to;
    const txt = (fb ? fb.board : '') + ':' + fid + ' → ' + (tb ? tb.board : '') + ':' + tid + ' · ' + (CABLE_NAME[cb.kind] || cb.id);
    const off = modOff[cb.id] || [0, 12, 8];
    const lbl = makeConnLabel(txt, cb.short || (fid + '→' + tid), mid.x + off[0], mid.y + off[1], mid.z + off[2], 'cable', groups.modConnLabels);
    connLabelObjs.push(lbl);
  }
  groups.modules.visible = true; groups.modCables.visible = false; groups.modConnLabels.visible = false;
  // hide legacy panel PCB until setLayout() decides
  // ----- apply modes/views
  setCaseMode(state.caseMode);
  setBoards(state.boards);
  setLabels(state.labels);
  setLayout(state.layout);
  applyView('hero', true);
  updateLabelButton();
  state.ready = true; requestRender();
  el('loading')?.classList.add('hidden');
  setStatus('');
  onResize(); window.addEventListener('resize', onResize);
  animate();
}

function setCaseMode(mode) {
  state.caseMode = mode;
  const opacity = mode === 0 ? 1 : mode === 1 ? 0.16 : 0;
  for (const mat of [caseMat, panelMat]) applyOpacity(mat, opacity);
  if (groups.body) groups.body.visible = mode !== 2;
  if (groups.ui) groups.ui.visible = (mode !== 2) && state.ui;
  const b = el('btnCase'); if (b) b.textContent = L('Корпус: ', 'Case: ') + [L('непрозр.', 'solid'), L('прозрачн.', 'ghost'), L('скрыт', 'off')][mode];
  syncAria(); requestRender();
}
function applyOpacity(mat, o) { if (!mat) return; mat.transparent = o < 1; mat.opacity = o; mat.depthWrite = o > 0.5; mat.needsUpdate = true; }
function setBoards(on) { state.boards = !!on; for (const k of ['core', 'pwr']) if (groups[k]) groups[k].visible = state.boards; if (groups.panelPCB) groups.panelPCB.visible = state.boards && !state.hidePanelPCB && state.layout === 'legacy'; if (groups.modules) groups.modules.visible = state.boards && state.layout === 'modules'; syncAria(); requestRender(); }
function setUI(on) { state.ui = !!on; if (groups.ui) groups.ui.visible = state.ui && state.caseMode !== 2; syncAria(); requestRender(); }
function applyLabelMode() { for (const o of connLabelObjs) { const d = o.element || o; if (d && d.dataset && d.dataset.full) d.textContent = state.labelMode === 'full' ? d.dataset.full : d.dataset.short; } }
function setLabels(on, mode) { state.labels = !!on; if (on) state.labelMode = mode || (state.labelMode === 'off' ? 'short' : state.labelMode); else state.labelMode = 'off'; for (const o of labelObjs) o.visible = state.labels || !!(o.userData && o.userData.always); if (groups.labels) groups.labels.visible = state.labels; syncConnLabels(); applyLabelMode(); syncAria(); updateLabelButton(); requestRender(); }
function updateLabelButton() { const b = el('btnLabels'); if (b) b.textContent = state.labelMode === 'full' ? L('Подписи: полно', 'Labels: full') : state.labelMode === 'short' ? L('Подписи: кратко', 'Labels: short') : L('Подписи: выкл', 'Labels: off'); }
function setExplode(v) {
  state.explode = Math.max(0, Math.min(1, +v || 0)); const e = state.explode;
  if (groups.ui) groups.ui.position.z = 72 * e;
  if (groups.panelPCB) groups.panelPCB.position.z = 40 * e;
  if (groups.core) groups.core.position.z = 16 * e;
  if (groups.pwr) groups.pwr.position.z = 3 * e;
  if (el('explode')) el('explode').value = Math.round(e * 100);
  requestRender();
}
function setAuto(on) {
  const want = !!on && !reduceMotion;
  state.auto = want; controls.autoRotate = want; controls.autoRotateSpeed = 0.6;
  if (el('auto')) el('auto').checked = want;
  syncAria(); requestRender();
}
function syncConnLabels() { const vis = !!(state.labels && state.cables && state.labelMode !== 'off'); if (groups.connLabels) groups.connLabels.visible = vis && state.layout === 'legacy'; if (groups.modConnLabels) groups.modConnLabels.visible = vis && state.layout === 'modules'; }
function setCables(on) { state.cables = !!on; if (groups.cables) groups.cables.visible = state.cables && state.layout === 'legacy'; if (groups.modCables) groups.modCables.visible = state.cables && state.layout === 'modules'; syncConnLabels(); syncAria(); requestRender(); }
function setLayout(layout) { state.layout = layout === 'legacy' ? 'legacy' : 'modules'; applyView(state.view, true); buildServiceBox(DATA); updateLayoutButton(); syncAria(); requestRender(); }
function updateLayoutButton() { const b = el('btnLayout'); if (b) b.textContent = state.layout === 'modules' ? L('Платы: модули', 'Boards: modules') : L('Платы: 4 (v1.0)', 'Boards: 4 (v1.0)'); }
function setScreen(name) {
  state.screen = name === 'fx' ? 'fx' : 'main';
  if (screenMesh) { screenMesh.material.map = state.screen === 'fx' ? screenTexFx : screenTexMain; screenMesh.material.needsUpdate = true; }
  const sel = el('screenSel'); if (sel) sel.value = state.screen;
  requestRender();
}
function syncAria() {
  document.querySelectorAll('[data-view]').forEach((b) => b.setAttribute('aria-pressed', b.dataset.view === state.view ? 'true' : 'false'));
  const map = { btnCase: true, btnLabels: state.labels, btnBoards: state.boards, btnUI: state.ui, btnCables: state.cables };
  for (const [id, v] of Object.entries(map)) { const b = el(id); if (b) b.setAttribute('aria-pressed', v === undefined ? 'false' : (id === 'btnCase' ? 'false' : (v ? 'true' : 'false'))); }
}

const VIEWS = {
  hero: { pos: [-235, -310, 410], target: [178, 105, 40], caseMode: 0, explode: 0, ui: true, boards: true, labels: false, cables: false },
  top: { pos: [190, 105, 900], target: [190, 105, 40], caseMode: 0, explode: 0, ui: true, boards: true, labels: false, cables: false },
  rear: { pos: [560, 560, 380], target: [190, 105, 38], caseMode: 0, explode: 0, ui: true, boards: true, labels: false, cables: false },
  boards: { pos: [-225, -330, 375], target: [190, 105, 44], caseMode: 1, explode: 0, ui: true, boards: true, labels: false, cables: true },
  exploded: { pos: [-390, -480, 560], target: [190, 105, 104], caseMode: 0, explode: 1, ui: true, boards: true, labels: false, cables: false },
  cutaway: { pos: [-150, -235, 235], target: [205, 105, 24], caseMode: 2, explode: 0, ui: false, boards: true, labels: false, cables: true },
  cables: { pos: [-180, -285, 270], target: [190, 105, 34], caseMode: 1, explode: 0, ui: false, boards: true, labels: false, cables: true },
  service: { pos: [-170, -300, 300], target: [190, 105, 38], caseMode: 1, explode: 0, ui: false, boards: true, labels: false, cables: true },
  bottom: { pos: [190, 105, -300], target: [190, 105, 35], caseMode: 1, explode: 0, ui: false, boards: true, labels: false, cables: true },
};
function applyView(name, instant = false) {
  const v = VIEWS[name] || VIEWS.hero; state.view = name;
  setAuto(false);
  state.hidePanelPCB = (name === 'cutaway' || name === 'boards' || name === 'cables' || name === 'service');
  camera.up.set(0, name === 'bottom' ? 1 : (name === 'top' ? -1 : 0), name === 'top' ? 0 : (name === 'bottom' ? 0 : 1));
  controls.maxPolarAngle = name === 'bottom' ? Math.PI * 0.98 : Math.PI * 0.495;
  if (groups.ground) groups.ground.visible = name !== 'bottom';
  if (groups.grid) groups.grid.visible = name !== 'bottom';
  if (groups.bottomLabels) groups.bottomLabels.visible = name === 'bottom';
  if (groups.pwr) { groups.pwr.position.x = (name === 'cutaway') ? 120 : 0; groups.pwr.position.y = (name === 'cutaway') ? 55 : 0; }
  setCaseMode(v.caseMode); setExplode(v.explode); setBoards(v.boards); setUI(v.ui); setLabels(v.labels); setCables(v.cables);
  camera.position.set(...v.pos); controls.target.set(...v.target); controls.update();
  document.querySelectorAll('[data-view]').forEach((b) => b.classList.toggle('active', b.dataset.view === name));
  const sb = el('serviceBox'); if (sb) sb.style.display = name === 'service' ? 'block' : 'none';
  syncAria(); requestRender();
  window.__virtual && (window.__virtual.view = name);
}

let animT = 0;
function animate() {
  requestAnimationFrame(animate);
  if (state.auto && controls) { controls.autoRotate = true; controls.autoRotateSpeed = 0.6; }
  controls.update();
  renderer.render(scene, camera);
  labelRenderer.render(scene, camera);
}
function onResize() {
  if (!renderer) return;
  const host = el('viewport') || stage.parentElement; const w = host.clientWidth, h = host.clientHeight;
  renderer.setSize(w, h, false); labelRenderer.setSize(w, h);
  camera.aspect = w / h; camera.updateProjectionMatrix();
}

el('btnCase')?.addEventListener('click', () => setCaseMode((state.caseMode + 1) % 3));
el('btnLabels')?.addEventListener('click', () => { if (!state.labels) setLabels(true, 'short'); else if (state.labelMode === 'short') setLabels(true, 'full'); else setLabels(false); });
el('btnPanels')?.addEventListener('click', () => { document.body.classList.toggle('panels-hidden'); });
el('btnBoards')?.addEventListener('click', () => setBoards(!state.boards));
el('btnUI')?.addEventListener('click', () => setUI(!state.ui));
el('btnCables')?.addEventListener('click', () => setCables(!state.cables));
el('btnLayout')?.addEventListener('click', () => setLayout(state.layout === 'modules' ? 'legacy' : 'modules'));
el('screenSel')?.addEventListener('change', (e) => setScreen(e.target.value));
el('auto')?.addEventListener('change', (e) => setAuto(e.target.checked));
el('explode')?.addEventListener('input', (e) => { setExplode(+e.target.value / 100); state.view = 'custom'; document.querySelectorAll('[data-view]').forEach((b) => b.classList.remove('active')); });
document.querySelectorAll('[data-view]').forEach((b) => b.addEventListener('click', () => applyView(b.dataset.view)));

window.__virtual = { state, applyView, setCase: (m) => setCaseMode(m), setExplode, setBoards, setUI, setLabels, setCables, setLayout, setScreen, setAuto, setCamera: (p, t) => { camera.position.set(...p); controls.target.set(...t); controls.update(); }, hideOverlay: (h) => { document.querySelectorAll('.overlay').forEach((e) => (e.style.display = h ? 'none' : '')); } };

init().catch(fail);
