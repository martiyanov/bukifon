// Букифон — интерактивный виртуальный прототип (Three.js).
// ВАЖНО: это визуальный концепт: трассы на платах декоративные, не электрически проверенная разводка.
import * as THREE from 'three';
import { OrbitControls } from './vendor/OrbitControls.js';
import { STLLoader } from './vendor/STLLoader.js';
import { CSS2DRenderer, CSS2DObject } from './vendor/CSS2DRenderer.js';
import { RoomEnvironment } from './vendor/RoomEnvironment.js';

const A = new URL('./', import.meta.url).href; // assets/virtual/
const RU = document.documentElement.lang.toLowerCase().startsWith('ru');
const L = (ru, en) => (RU ? ru : en);
const el = (id) => document.getElementById(id);
const stage = el('stage');
const statusEl = el('status');

const reduceMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
let needsRender = true; const requestRender = () => { needsRender = true; };
const state = { view: 'hero', caseMode: 0, explode: 0, labels: true, boards: true, ui: true, auto: false, ready: false, hidePanelPCB: false };

let renderer, labelRenderer, scene, camera, controls, root, groups = {}, pcbMats = [], screenMesh, keyMat, caseMat, panelMat, labelObjs = [];
let exploded = { ui: 0, panelPCB: 0, core: 0, pwr: 0 };
let baseY = {};

function setStatus(t) { if (statusEl) { statusEl.textContent = t; statusEl.style.display = t ? 'block' : 'none'; } }
function fail(err) {
  console.error(err);
  setStatus(L('Не удалось загрузить 3D-модель: ', 'Failed to load the 3D model: ') + (err && err.message || err) +
    L(' · Откройте страницу в Chrome/Edge/Safari с WebGL.', ' · Open this page in Chrome/Edge/Safari with WebGL.'));
}

async function init() {
  const mres = await fetch(A + 'model.json');
  if (!mres.ok) throw new Error('model.json: HTTP ' + mres.status);
  const data = await mres.json();
  window.__model = data;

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
  const grid = new THREE.GridHelper(2000, 40, 0x2b3038, 0x22262c); grid.rotation.x = Math.PI / 2; grid.position.z = -1.1; grid.material.transparent = true; grid.material.opacity = 0.35; scene.add(grid);

  root = new THREE.Group(); scene.add(root);

  const loader = new STLLoader();
  const loadSTL = (url) => new Promise((res, rej) => loader.load(url, (g) => { g.computeVertexNormals(); res(g); }, undefined, rej));

  const [gBodyL, gBodyR, gPanelL, gPanelR, gKey] = await Promise.all([
    loadSTL(A + data.models.body_L), loadSTL(A + data.models.body_R),
    loadSTL(A + data.models.panel_L), loadSTL(A + data.models.panel_R), loadSTL(A + data.models.keycap),
  ]);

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
  for (const k of data.keys) {
    const m = new THREE.Mesh(gKey, keyMat); m.castShadow = true; m.receiveShadow = true;
    m.position.set(k.x, k.y, 63.06); m.rotation.z = THREE.MathUtils.degToRad(-k.a); uiLocal.add(m);
  }
  // encoders (16)
  for (let i = 0; i < data.encoders.length; i++) {
    const e = data.encoders[i]; const g = new THREE.Group(); g.position.set(e.x, e.y, 63.0);
    const ring = new THREE.Mesh(new THREE.CylinderGeometry(7.8, 8.1, 1.0, 32), metalMat); ring.rotation.x = Math.PI / 2; ring.position.z = 0.5; ring.castShadow = true; g.add(ring);
    const body = new THREE.Mesh(new THREE.CylinderGeometry(6.9, 7.2, 12.5, 40), knobMat); body.rotation.x = Math.PI / 2; body.position.z = 6.6; body.castShadow = true; body.receiveShadow = true; g.add(body);
    const top = new THREE.Mesh(new THREE.CylinderGeometry(6.1, 6.8, 1.2, 40), knobMat); top.rotation.x = Math.PI / 2; top.position.z = 13.4; top.castShadow = true; g.add(top);
    const ptr = new THREE.Mesh(new THREE.BoxGeometry(0.9, 5.6, 0.35), labelMat); ptr.position.set(0, 2.1, 14.15); g.add(ptr);
    g.rotation.z = ((i * 47) % 360 - 180) * Math.PI / 180; uiLocal.add(g);
  }
  // screen
  const screenTex = await new THREE.TextureLoader().loadAsync(A + 'screen.jpg'); screenTex.colorSpace = THREE.SRGBColorSpace; screenTex.center.set(0.5, 0.5); screenTex.rotation = Math.PI;
  const bezel = new THREE.Mesh(new THREE.BoxGeometry(112.4, 68.8, 0.8), darkMat); bezel.position.set(data.lcd.x, data.lcd.y, 63.15); bezel.castShadow = true; uiLocal.add(bezel);
  screenMesh = new THREE.Mesh(new THREE.PlaneGeometry(data.lcd.w, data.lcd.h), new THREE.MeshBasicMaterial({ map: screenTex, toneMapped: false }));
  screenMesh.position.set(data.lcd.x, data.lcd.y, 63.62); uiLocal.add(screenMesh);
  // faders (2)
  data.faders.forEach((f, i) => {
    const cap = new THREE.Mesh(new THREE.BoxGeometry(14, 7.2, 8.5), new THREE.MeshPhysicalMaterial({ color: 0x2a2d31, roughness: 0.4, metalness: 0.3, clearcoat: 0.3 }));
    cap.position.set(f.x, f.y + (i ? 8 : -8), 63 + 4.4); cap.castShadow = true; uiLocal.add(cap);
    const line = new THREE.Mesh(new THREE.BoxGeometry(9, 0.8, 0.3), labelMat); line.position.set(f.x, f.y + (i ? 8 : -8), 63 + 8.75); uiLocal.add(line);
  });
  // top jacks (10)
  for (const j of data.jacks) {
    const nut = new THREE.Mesh(new THREE.CylinderGeometry(5.4, 5.4, 2.0, 32), metalMat); nut.rotation.x = Math.PI / 2; nut.position.set(j.x, j.y, 63.8); nut.castShadow = true; uiLocal.add(nut);
    const hole = new THREE.Mesh(new THREE.CylinderGeometry(3.0, 3.0, 2.4, 24), darkMat); hole.rotation.x = Math.PI / 2; hole.position.set(j.x, j.y, 64.2); uiLocal.add(hole);
  }
  // mic LED + port hint
  const led = new THREE.Mesh(new THREE.CylinderGeometry(1.0, 1.0, 0.6, 16), new THREE.MeshBasicMaterial({ color: 0x55ff88 })); led.rotation.x = Math.PI / 2; led.position.set(116, 10.5, 63.35); uiLocal.add(led);

  // ----- PCB boards
  const texLoader = new THREE.TextureLoader();
  const boardMats = {};
  for (const [key, tex] of [['core', 'pcb_core.jpg'], ['pwr', 'pcb_pwr.jpg'], ['panelL', 'pcb_panel_left.jpg'], ['panelR', 'pcb_panel_right.jpg']]) {
    const t = await texLoader.loadAsync(A + tex); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = Math.min(8, renderer.capabilities.getMaxAnisotropy());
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
  // panel PCBs parallel to panel (local z center ~50.2 = panel underside 60 - 12 - 1.6/2 ... local panel z=60..63)
  groups.panelPCB = new THREE.Group(); root.add(groups.panelPCB);
  const panelPcbLocal = new THREE.Group(); panelPcbLocal.matrixAutoUpdate = false; panelPcbLocal.matrix.copy(M); groups.panelPCB.add(panelPcbLocal);
  for (const side of ['panelL', 'panelR']) {
    const b = data.boards[side]; const g = makeBoard(side, b.w, b.h);
    g.position.set(b.x + b.w / 2, b.y + b.h / 2, b.z); panelPcbLocal.add(g);
  }
  // core + pwr horizontal
  groups.core = new THREE.Group(); root.add(groups.core);
  { const b = data.boards.core; const g = makeBoard('core', b.w, b.h); g.position.set(b.x + b.w / 2, b.y + b.h / 2, b.z); groups.core.add(g); }
  groups.pwr = new THREE.Group(); root.add(groups.pwr);
  { const b = data.boards.pwr; const g = makeBoard('pwr', b.w, b.h); g.position.set(b.x + b.w / 2, b.y + b.h / 2, b.z); groups.pwr.add(g); }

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
  label(L('CORE-2 · ESP32-P4 + C6 · 6 слоёв', 'CORE-2 · ESP32-P4 + C6 · 6 layers'), 50, 4, 3, 'gold', groups.core);
  label(L('PWR-2 · ±12 В / +5 В / BMS', 'PWR-2 · ±12 V / +5 V / BMS'), 45, 35, 4, 'gold', groups.pwr);
  label(L('PANEL-2 left · 4 слоя', 'PANEL-2 left · 4 layers'), 100, 105, 57, 'blue', panelPcbLocal);
  label(L('PANEL-2 right · 4 слоя', 'PANEL-2 right · 4 layers'), 280, 105, 57, 'blue', panelPcbLocal);
  label('USB-C HS', 104, 182, 63.5, 'muted', uiLocal);
  label(L('5″ 800×480', '5″ 800×480'), 190, 92, 70, 'accent', uiLocal);
  label('42× Lapka-42', 85, 155, 76, 'accent', uiLocal);

  // ----- apply modes/views
  setCaseMode(state.caseMode);
  setBoards(state.boards);
  setLabels(state.labels);
  applyView('hero', true);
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
function setBoards(on) { state.boards = !!on; for (const k of ['core', 'pwr']) if (groups[k]) groups[k].visible = state.boards; if (groups.panelPCB) groups.panelPCB.visible = state.boards && !state.hidePanelPCB; syncAria(); requestRender(); }
function setUI(on) { state.ui = !!on; if (groups.ui) groups.ui.visible = state.ui && state.caseMode !== 2; syncAria(); requestRender(); }
function setLabels(on) { state.labels = !!on; for (const o of labelObjs) o.visible = state.labels; if (groups.labels) groups.labels.visible = state.labels; syncAria(); requestRender(); }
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
function syncAria() {
  document.querySelectorAll('[data-view]').forEach((b) => b.setAttribute('aria-pressed', b.dataset.view === state.view ? 'true' : 'false'));
  const map = { btnCase: true, btnLabels: state.labels, btnBoards: state.boards, btnUI: state.ui };
  for (const [id, v] of Object.entries(map)) { const b = el(id); if (b) b.setAttribute('aria-pressed', v === undefined ? 'false' : (id === 'btnCase' ? 'false' : (v ? 'true' : 'false'))); }
}

const VIEWS = {
  hero: { pos: [-235, -310, 410], target: [178, 105, 40], caseMode: 0, explode: 0, ui: true, boards: true, labels: false },
  top: { pos: [190, 105, 900], target: [190, 105, 40], caseMode: 0, explode: 0, ui: true, boards: true, labels: false },
  rear: { pos: [560, 560, 380], target: [190, 105, 38], caseMode: 0, explode: 0, ui: true, boards: true, labels: false },
  boards: { pos: [-225, -330, 375], target: [190, 105, 44], caseMode: 1, explode: 0, ui: true, boards: true, labels: true },
  exploded: { pos: [-390, -480, 560], target: [190, 105, 104], caseMode: 0, explode: 1, ui: true, boards: true, labels: true },
  cutaway: { pos: [-150, -235, 235], target: [205, 105, 24], caseMode: 2, explode: 0, ui: false, boards: true, labels: true },
};
function applyView(name, instant = false) {
  const v = VIEWS[name] || VIEWS.hero; state.view = name;
  setAuto(false);
  state.hidePanelPCB = (name === 'cutaway' || name === 'boards');
  camera.up.set(0, name === 'top' ? -1 : 0, name === 'top' ? 0 : 1);
  if (groups.pwr) { groups.pwr.position.x = (name === 'cutaway') ? 120 : 0; groups.pwr.position.y = (name === 'cutaway') ? 55 : 0; }
  setCaseMode(v.caseMode); setExplode(v.explode); setBoards(v.boards); setUI(v.ui); setLabels(v.labels);
  camera.position.set(...v.pos); controls.target.set(...v.target); controls.update();
  document.querySelectorAll('[data-view]').forEach((b) => b.classList.toggle('active', b.dataset.view === name));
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
el('btnLabels')?.addEventListener('click', () => setLabels(!state.labels));
el('btnBoards')?.addEventListener('click', () => setBoards(!state.boards));
el('btnUI')?.addEventListener('click', () => setUI(!state.ui));
el('auto')?.addEventListener('change', (e) => setAuto(e.target.checked));
el('explode')?.addEventListener('input', (e) => { setExplode(+e.target.value / 100); state.view = 'custom'; document.querySelectorAll('[data-view]').forEach((b) => b.classList.remove('active')); });
document.querySelectorAll('[data-view]').forEach((b) => b.addEventListener('click', () => applyView(b.dataset.view)));

window.__virtual = { state, applyView, setCase: (m) => setCaseMode(m), setExplode, setBoards, setUI, setLabels, setAuto, setCamera: (p, t) => { camera.position.set(...p); controls.target.set(...t); controls.update(); }, hideOverlay: (h) => { document.querySelectorAll('.overlay').forEach((e) => (e.style.display = h ? 'none' : '')); } };

init().catch(fail);
