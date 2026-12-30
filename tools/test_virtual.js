#!/usr/bin/env node
/* Smoke/визуальный тест 3D-прототипа (RU/EN): загрузка, 0 ошибок, 9 ракурсов, скриншоты, геометрия, один экран MAIN.
 * Запуск: node tools/test_virtual.js [--headed]
 * Требования: Node 18+, Chrome/Chromium, playwright-core (env PLAYWRIGHT_PATH или стандартные пути).
 * Результаты: dist/virtual-test/*.png + отчёт в stdout; exit 0/1.
 */
const fs = require('fs'), path = require('path'), http = require('http'), os = require('os');
const ROOT = path.dirname(__dirname);
const DOCS = path.join(ROOT, 'docs');
const VER = fs.readFileSync(path.join(ROOT, 'VERSION'), 'utf8').trim();
const OUT = path.join(ROOT, 'dist', 'virtual-test');
fs.mkdirSync(OUT, { recursive: true });
const HEADED = process.argv.includes('--headed');

function loadPlaywright() {
  const cands = [process.env.PLAYWRIGHT_PATH, '/tmp/vp/node_modules/playwright-core',
    path.join(os.homedir(), '.openclaw/workspace/node_modules/playwright'), 'playwright', 'playwright-core'].filter(Boolean);
  for (const c of cands) { try { return require(c); } catch (e) {} }
  console.error('playwright-core не найден. Установите: npm i playwright-core  (или PLAYWRIGHT_PATH=...)');
  process.exit(2);
}
const { chromium } = loadPlaywright();
function chromePath() {
  const c = [process.env.CHROME_PATH, '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
    '/usr/bin/google-chrome', '/usr/bin/chromium', '/usr/bin/chromium-browser'].filter(Boolean);
  for (const p of c) if (fs.existsSync(p)) return p;
  return undefined;
}
const MIME = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.json': 'application/json', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.png': 'image/png', '.css': 'text/css; charset=utf-8', '.stl': 'application/octet-stream', '.svg': 'image/svg+xml', '.xml': 'application/xml', '.txt': 'text/plain; charset=utf-8' };
function serve() {
  return new Promise((res) => {
    const srv = http.createServer((req, r) => {
      let p = decodeURIComponent(req.url.split('?')[0]);
      if (p.endsWith('/')) p += 'index.html';
      const f = path.join(DOCS, p);
      if (!f.startsWith(DOCS) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { r.writeHead(404); r.end('not found'); return; }
      r.writeHead(200, { 'Content-Type': MIME[path.extname(f)] || 'application/octet-stream' }); fs.createReadStream(f).pipe(r);
    });
    srv.listen(0, '127.0.0.1', () => res(srv));
  });
}
(async () => {
  const srv = await serve(); const port = srv.address().port;
  const browser = await chromium.launch({ executablePath: chromePath(), headless: !HEADED, args: ['--no-sandbox', '--use-angle=metal', '--enable-webgl', '--ignore-gpu-blocklist', '--autoplay-policy=no-user-gesture-required'] });
  const fails = []; const allErrors = [];
  const p = await browser.newPage({ viewport: { width: 1600, height: 1000 }, deviceScaleFactor: 1 });
  p.on('pageerror', (e) => allErrors.push('pageerror: ' + e.message));
  p.on('console', (m) => { if (m.type() === 'error' && !/favicon/i.test(m.text())) allErrors.push('console: ' + m.text()); });
  p.on('requestfailed', (r) => allErrors.push('requestfailed: ' + r.url()));
  for (const lang of ['ru', 'en']) {
    const url = `http://127.0.0.1:${port}/${lang === 'en' ? 'en/' : ''}virtual/?shot=1`;
    await p.goto(url, { waitUntil: 'networkidle' });
    let ready = false;
    try { await p.waitForFunction(() => window.__virtual && window.__virtual.state && window.__virtual.state.ready, { timeout: 30000 }); ready = true; } catch (e) {}
    if (!ready) { fails.push(`${lang}: __virtual.state.ready не стал true`); continue; }
    const geo = await p.evaluate(async (VER) => {
      const m = await (await fetch('/assets/virtual/model.json?v=' + VER)).json();
      const gap = (m.panel_underside_z || 60) - (m.panel_board.z_local + m.panel_board.thickness_mm / 2);
      return { keys: m.keys.length, enc: m.encoders.length, jacks: m.jacks.length, faders: m.faders.length,
        gap: +gap.toFixed(2), z: m.panel_board.z_local, lcd: m.lcd, cables: (m.cables || []).length, connectors: (m.connectors || []).length,
        keyOverlaps: window.__virtual.state.keyOverlaps, negOverlaps: window.__virtual.state.keyOverlapsForSign(-1),
        uids: new Set((m.connectors || []).map(c => c.uid)).size, cableEndpointsOk: (m.cables || []).every(c => (m.connectors || []).some(x => x.uid === c.from) && (m.connectors || []).some(x => x.uid === c.to)), rightService: (m.cables || []).filter(c => c.id === 'right-dig' || c.id === 'right-ana').filter(c => c.status === 'proposed').length,
        mods: (m.modules || []).length, modConnectors: (m.modConnectors || []).length, modCables: (m.modCables || []).length, real: !!(m.real3d && m.real3d.boards && Object.keys(m.real3d.boards).length === 10), modUids: new Set((m.modConnectors || []).map(c => c.uid)).size,
        modEndpointsOk: (m.modCables || []).every(c => (m.modConnectors || []).some(x => x.uid === c.from) && (m.modConnectors || []).some(x => x.uid === c.to)),
        keyboardOutlines: !!(m.keyboardOutlines && m.keyboardOutlines.left && m.keyboardOutlines.right), powerSwitch: !!(m.powerSwitch && m.powerSwitch.label === 'POWER'), layout: window.__virtual.state.layout, hasLed: ('led' in window.__virtual.state) || !!document.getElementById('btnLed'), angle: m.panel.angle_deg, caseH: m.case && m.case.height_mm };
    }, VER);
    const expect = { keys: 42, enc: 16, jacks: 10, faders: 2, cables: 8, connectors: 17, mods: 10, modConnectors: 16, modCables: 8 };
    for (const k of Object.keys(expect)) if (geo[k] !== expect[k]) fails.push(`${lang}: ${k}=${geo[k]} != ${expect[k]}`);
    if (geo.keyOverlaps !== 0) fails.push(`${lang}: key-overlap audit = ${geo.keyOverlaps} (должно быть 0)`);
    if (!(geo.negOverlaps > 0)) fails.push(`${lang}: negative fixture: sign=-1 overlaps=${geo.negOverlaps} (ожидается > 0)`);
    if (geo.uids !== 17) fails.push(`${lang}: connector uids=${geo.uids} != 17`);
    if (geo.modUids !== 16) fails.push(`${lang}: modular connector uids=${geo.modUids} != 16`);
    if (!geo.modEndpointsOk) fails.push(`${lang}: modular cable endpoints не все ссылаются на modConnectors.uid`);
    if (!geo.keyboardOutlines) fails.push(`${lang}: нет реальных контуров Lapka-42 (keyboardOutlines)`);
    if (!geo.powerSwitch) fails.push(`${lang}: нет powerSwitch`);
    if (geo.layout !== 'modules') fails.push(`${lang}: layout=${geo.layout} != modules`);
    if (geo.hasLed) fails.push(`${lang}: LED-слой/кнопка всё ещё присутствуют (должны быть убраны в v0.72)`);
    if (!geo.real) fails.push(`${lang}: real3d.boards != 10`);
    if (geo.rightService !== 2) fails.push(`${lang}: right→CORE proposed harnesses=${geo.rightService} != 2`);
    if (!geo.cableEndpointsOk) fails.push(`${lang}: cable endpoints не все ссылаются на connectors.uid`);
    if (Math.abs(geo.gap - 12) > 0.05) fails.push(`${lang}: зазор PANEL-2 ${geo.gap} мм != 12`);
    if (geo.angle !== 0) fails.push(`${lang}: panel angle=${geo.angle} != 0 (flat)`);
    console.log(`${lang}: geometry`, JSON.stringify(geo));
    // real 3D models + cache-busting + no stale legacy assets (v0.72.0) + single screen MAIN (no MAIN/FX switch)
    const web = await p.evaluate((VER) => {
      const names = performance.getEntriesByType('resource').map((e) => e.name);
      const glb = names.filter((n) => /models\/real\/boards\/.*\.glb/.test(n)).length;
      const parts = names.filter((n) => /models\/real\/parts\/.*\.glb/.test(n)).length;
      const versioned = names.filter((n) => /\/assets\/virtual\/(model\.json|viewer\.js|models\/)/.test(n)).every((n) => new RegExp('[?&]v=' + VER.replace(/\./g, '\\.')).test(n));
      const html = document.documentElement.outerHTML;
      // один физический экран: MAIN загружен, FX-текстуры/селектора/переключателя нет
      const screenMain = names.filter((n) => /\/assets\/virtual\/screen-main\.jpg(\?|$)/.test(n)).length;
      const screenFx = names.filter((n) => /screen-fx\.jpg/.test(n)).length;
      const screenSel = !!document.getElementById('screenSel');
      const screenSelects = document.querySelectorAll('#controls select').length;
      const screenSwitchText = /MAIN\s*(?:или|or)\s*FX|MAIN\s*\/\s*FX/i.test(document.body.innerText);
      return { glb, parts, versioned, legacy: /render-iso-gpu|b-light-assembly|btnLed/.test(html), screenMain, screenFx, screenSel, screenSelects, screenSwitchText };
    }, VER);
    if (web.glb !== 10) fails.push(`${lang}: загружено real boards GLB=${web.glb} != 10`);
    if (web.parts !== 5) fails.push(`${lang}: загружено real parts GLB=${web.parts} != 5`);
    if (!web.versioned) fails.push(`${lang}: не все ассеты версионированы ?v=${VER} (cache-busting)`);
    if (web.legacy) fails.push(`${lang}: на странице остались legacy .blend/.glb/render или кнопка LED`);
    if (web.screenMain < 1) fails.push(`${lang}: экран MAIN не отображается — screen-main.jpg не загружен (${web.screenMain})`);
    if (web.screenFx !== 0) fails.push(`${lang}: загружен screen-fx.jpg (${web.screenFx}) — экран должен быть только MAIN`);
    if (web.screenSel || web.screenSelects) fails.push(`${lang}: селектор экрана не убран (screenSel=${web.screenSel}, #controls select=${web.screenSelects})`);
    if (web.screenSwitchText) fails.push(`${lang}: на странице остался текст про переключение MAIN/FX`);
    console.log(`${lang}: real3d`, JSON.stringify(web));
    for (const v of ['hero', 'top', 'rear', 'boards', 'exploded', 'cutaway', 'cables', 'service', 'bottom']) {
      await p.evaluate((v) => { window.__virtual.applyView(v); window.__virtual.hideOverlay(true); }, v);
      await p.waitForTimeout(450);
      const file = path.join(OUT, `${lang}-${v}.png`);
      const buf = await p.screenshot({ path: file });
      if (!buf || buf.length < 15000) fails.push(`${lang}/${v}: подозрительно пустой скриншот (${buf ? buf.length : 0} B)`);
      const vis = await p.evaluate((v) => ({ view: window.__virtual.state.view, ready: window.__virtual.state.ready, active: document.querySelectorAll('[data-view].active').length, pressed: [...document.querySelectorAll('[data-view]')].filter(b => b.getAttribute('aria-pressed') === 'true').length }), v);
      if (vis.view !== v) fails.push(`${lang}/${v}: state.view=${vis.view}`);
      if (vis.pressed !== 1) fails.push(`${lang}/${v}: aria-pressed=${vis.pressed}`);
    }
    // service view: cards for all boards
    await p.evaluate(() => window.__virtual.applyView('service')); await p.waitForTimeout(200);
    const svc = await p.evaluate(() => { const b = document.getElementById('serviceBox'); return { visible: !!b && getComputedStyle(b).display !== 'none', cards: document.querySelectorAll('#serviceBox .svc').length, text: b ? b.innerText : '' }; });
    if (!svc.visible) fails.push(`${lang}: serviceBox скрыт в ракурсе service`);
    if (svc.cards !== 10) fails.push(`${lang}: modular service cards=${svc.cards} != 10`);
    if (!/KEY-L/.test(svc.text) || !/CORE-2/.test(svc.text) || !/B-161/.test(svc.text)) fails.push(`${lang}: serviceBox модулей без KEY-L/CORE-2/B-161`);
    // bottom view: underside labels visible, ground hidden
    await p.evaluate(() => window.__virtual.applyView('bottom')); await p.waitForTimeout(200);
    const bottom = await p.evaluate(() => ({ view: window.__virtual.state.view, bl: [...document.querySelectorAll('.lbl.blue')].filter(e => /снизу|bottom/.test(e.textContent)).length }));
    if (bottom.view !== 'bottom' || bottom.bl < 8) fails.push(`${lang}: bottom view/labels: ${JSON.stringify(bottom)}`);
    // layer toggles
    const toggles = await p.evaluate(() => {
      window.__virtual.setLabels(false); const l = window.__virtual.state.labels;
      window.__virtual.setBoards(false); const b = window.__virtual.state.boards;
      window.__virtual.setUI(false); const u = window.__virtual.state.ui;
      window.__virtual.setCables(false); const c = window.__virtual.state.cables;
      window.__virtual.setLabels(true); window.__virtual.setBoards(true); window.__virtual.setUI(true); window.__virtual.setCables(true);
      return { l, b, u, c, labels: document.getElementById('btnLabels').getAttribute('aria-pressed'), boards: document.getElementById('btnBoards').getAttribute('aria-pressed'), cables: document.getElementById('btnCables').getAttribute('aria-pressed'),
        screenState: 'screen' in window.__virtual.state, setScreenApi: typeof window.__virtual.setScreen };
    });
    if (toggles.l !== false || toggles.b !== false || toggles.u !== false || toggles.c !== false) fails.push(`${lang}: toggles ${JSON.stringify(toggles)}`);
    if (toggles.labels !== 'true' || toggles.boards !== 'true' || toggles.cables !== 'true') fails.push(`${lang}: aria after toggles ${JSON.stringify(toggles)}`);
    if (toggles.screenState) fails.push(`${lang}: state.screen всё ещё есть — переключение экрана не убрано`);
    if (toggles.setScreenApi !== 'undefined') fails.push(`${lang}: window.__virtual.setScreen всё ещё доступен (${toggles.setScreenApi})`);
    // auto-rotate off after changing view
    await p.evaluate(() => { window.__virtual.setAuto(true); window.__virtual.applyView('top'); });
    await p.waitForTimeout(200);
    const auto = await p.evaluate(() => ({ auto: window.__virtual.state.auto, checked: document.getElementById('auto').checked }));
    if (auto.auto || auto.checked) fails.push(`${lang}: auto-rotate не выключен после смены ракурса`);
  }
  await browser.close(); srv.close();
  if (allErrors.length) fails.push('errors: ' + allErrors.slice(0, 6).join(' | '));
  console.log(`\nскриншоты: ${OUT} (${fs.readdirSync(OUT).length} шт.)`);
  if (fails.length) { console.log('FAIL:\n - ' + fails.join('\n - ')); process.exit(1); }
  console.log('VIRTUAL TEST: PASS (RU/EN, 9 views; 10 boards with real CAD GLB, 8 harnesses / 16 connectors, no LED layer, real knobs/encoders/jacks; flat 0°; cache-busting; service; bottom labels; single screen MAIN, no MAIN/FX selector; auto-rotate)');
})().catch((e) => { console.error(e); process.exit(1); });
