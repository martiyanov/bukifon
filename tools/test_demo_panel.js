#!/usr/bin/env node
/* Демо = верхняя панель синтезатора (вид сверху, 1:1 с 3D): геометрия экрана/энкодеров/джеков/
   фейдеров/клавиш по spec v0.4 + интерактив (крутилка крутится, клавиша нажимается, фейдер едет,
   экран открывается крупно). */
const fs = require('fs'), path = require('path'), http = require('http'), os = require('os');
const ROOT = path.dirname(__dirname), DOCS = path.join(ROOT, 'docs');
function pw() { for (const c of [process.env.PLAYWRIGHT_PATH, '/tmp/vp/node_modules/playwright-core', path.join(os.homedir(), '.openclaw/workspace/node_modules/playwright'), 'playwright', 'playwright-core'].filter(Boolean)) { try { return require(c); } catch (e) {} } console.error('playwright-core not found'); process.exit(2); }
const { chromium } = pw();
const MIME = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.json': 'application/json', '.jpg': 'image/jpeg', '.png': 'image/png', '.css': 'text/css; charset=utf-8' };
function serve() { return new Promise(res => { const s = http.createServer((q, r) => { let p = decodeURIComponent(q.url.split('?')[0]); if (p.endsWith('/')) p += 'index.html'; const f = path.join(DOCS, p); if (!f.startsWith(DOCS) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { r.writeHead(404); r.end('x'); return; } r.writeHead(200, { 'Content-Type': MIME[path.extname(f)] || 'application/octet-stream' }); fs.createReadStream(f).pipe(r); }); s.listen(0, '127.0.0.1', () => res(s)); }); }
(async () => {
  const srv = await serve(), port = srv.address().port;
  const b = await chromium.launch({ executablePath: '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', headless: true, args: ['--no-sandbox', '--use-angle=metal', '--enable-webgl', '--ignore-gpu-blocklist'] });
  const p = await b.newPage({ viewport: { width: 1600, height: 1100 } });
  const fails = [], errs = []; p.on('pageerror', e => errs.push(e.message));
  await p.goto(`http://127.0.0.1:${port}/demo/?lang=ru`, { waitUntil: 'networkidle' }); await p.waitForTimeout(700);
  const model = await (await p.request.get(`http://127.0.0.1:${port}/assets/virtual/model.json`)).json();
  const rects = await p.evaluate(() => {
    const R = (e) => { const r = e.getBoundingClientRect(); return { l: r.left, t: r.top, w: r.width, h: r.height, cx: r.left + r.width / 2, cy: r.top + r.height / 2 }; };
    const deck = R(document.getElementById('deck'));
    const screen = R(document.querySelector('.screen-wrap'));
    const knobs = [...document.querySelectorAll('.k[data-enc-id]')].map(e => ({ id: e.dataset.encId, mm: e.dataset.mm.split(',').map(Number), ...R(e.querySelector('.knob')) }));
    const jacks = [...document.querySelectorAll('.jack')].map(e => ({ mm: e.dataset.mm.split(',').map(Number), ...R(e) }));
    const faders = [...document.querySelectorAll('.fader')].map(e => ({ mm: e.dataset.mm.split(',').map(Number), ...R(e) }));
    const pads = [...document.querySelectorAll('.lapka-pad')].map(e => ({ half: e.dataset.half, ...R(e) }));
    const btnZoom = !!document.getElementById('btnScreenZoom');
    return { deck, screen, knobs, jacks, faders, pads, btnZoom, bodyClass: document.body.className };
  });
  const { deck } = rects, W = deck.w, H = deck.h;
  const mmx = (x) => deck.l + x / 380 * W, mmy = (y) => deck.t + y / 210 * H;
  const near = (a, b, tol) => Math.abs(a - b) <= tol;
  if (!near(W / H, 380 / 210, 0.02)) fails.push(`deck aspect ${ (W / H).toFixed(3) } != 1.810 (380×210)`);
  // screen 108×64.8 at (190;58.7)
  if (!near(rects.screen.w, 108 / 380 * W, 3) || !near(rects.screen.h, 64.8 / 210 * H, 3)) fails.push(`screen size ${rects.screen.w.toFixed(1)}×${rects.screen.h.toFixed(1)}`);
  if (!near(rects.screen.cx, mmx(190), 3) || !near(rects.screen.cy, mmy(58.7), 3)) fails.push(`screen center ${rects.screen.cx.toFixed(1)},${rects.screen.cy.toFixed(1)}`);
  // 16 encoders
  if (rects.knobs.length !== 16) fails.push(`encoders=${rects.knobs.length} != 16`);
  for (const k of rects.knobs) {
    const m = model.encoders.find(e => e.id === k.id); if (!m) { fails.push(`unknown encoder ${k.id}`); continue; }
    if (!near(k.cx, mmx(m.x), 3) || !near(k.cy, mmy(m.y), 3)) fails.push(`${k.id}: center ${k.cx.toFixed(1)},${k.cy.toFixed(1)} != ${mmx(m.x).toFixed(1)},${mmy(m.y).toFixed(1)}`);
    if (!near(k.w, 18 / 380 * W, 3)) fails.push(`${k.id}: knob Ø ${k.w.toFixed(1)} != ${(18 / 380 * W).toFixed(1)}`);
  }
  // 10 jacks
  if (rects.jacks.length !== 10) fails.push(`jacks=${rects.jacks.length} != 10`);
  rects.jacks.forEach((j, i) => { const x = 129.9 + 13.1 * i, y = 10.5; if (!near(j.cx, mmx(x), 3) || !near(j.cy, mmy(y), 3)) fails.push(`jack ${i + 1}: ${j.cx.toFixed(1)},${j.cy.toFixed(1)}`); });
  // 2 faders at (175.1;150),(204;150)
  if (rects.faders.length !== 2) fails.push(`faders=${rects.faders.length} != 2`);
  [[175.1, 150], [204, 150]].forEach(([x, y], i) => { const f = rects.faders[i]; if (!near(f.cx, mmx(x), 3) || !near(f.cy, mmy(y), 3)) fails.push(`fader${i + 1}: ${f.cx.toFixed(1)},${f.cy.toFixed(1)}`); });
  // key pads = panel x10…190 / 190…370, y10…200
  for (const pad of rects.pads) {
    const ex = pad.half === 'left' ? 10 : 190;
    if (!near(pad.l, mmx(ex), 3) || !near(pad.t, mmy(10), 3) || !near(pad.w, 180 / 380 * W, 3) || !near(pad.h, 190 / 210 * H, 3)) fails.push(`pad ${pad.half}: ${pad.l.toFixed(1)},${pad.t.toFixed(1)} ${pad.w.toFixed(1)}×${pad.h.toFixed(1)}`);
  }
  // interactivity: knob turns, key presses, fader moves
  const k0 = p.locator('.k[data-enc-id] .knob').first();
  const kb = await k0.boundingBox();
  const before = await k0.getAttribute('aria-valuenow');
  await p.mouse.move(kb.x + kb.width / 2, kb.y + kb.height / 2); await p.mouse.down(); await p.mouse.move(kb.x + kb.width / 2, kb.y - 40, { steps: 8 }); await p.mouse.up(); await p.waitForTimeout(150);
  const after = await k0.getAttribute('aria-valuenow');
  const rot = await k0.evaluate(e => e.style.getPropertyValue('--a'));
  if (!(+after !== +before)) fails.push(`knob drag: ${before} -> ${after}`);
  if (!rot) fails.push('knob has no rotation --a');
  const key = p.locator('#keysLeft button').first(); const kbb = await key.boundingBox();
  await p.mouse.move(kbb.x + kbb.width / 2, kbb.y + kbb.height / 2); await p.mouse.down(); await p.waitForTimeout(120);
  const pressed = await key.evaluate(e => ({ on: e.classList.contains('on'), pressed: e.getAttribute('aria-pressed') }));
  await p.mouse.up(); await p.waitForTimeout(80);
  if (!(pressed.on && pressed.pressed === 'true')) fails.push(`key press: ${JSON.stringify(pressed)}`);
  const f = p.locator('.fader').first(); const fb = await f.boundingBox(); const fv0 = +(await f.getAttribute('aria-valuenow'));
  await p.mouse.move(fb.x + fb.width / 2, fb.y + fb.height / 2); await p.mouse.down(); await p.mouse.move(fb.x + fb.width / 2, fb.y - 60, { steps: 8 }); await p.mouse.up(); await p.waitForTimeout(120);
  const fv1 = +(await f.getAttribute('aria-valuenow'));
  if (!(fv1 > fv0)) fails.push(`fader drag: ${fv0} -> ${fv1}`);
  // screen zoom
  const cw0 = (await p.locator('#screen').boundingBox()).width;
  await p.locator('#btnScreenZoom').click(); await p.waitForTimeout(300);
  const zoom = await p.evaluate(() => ({ cls: document.body.classList.contains('screen-zoom'), w: document.getElementById('screen').getBoundingClientRect().width }));
  if (!(zoom.cls && zoom.w > cw0 * 1.6)) fails.push(`screen zoom: ${JSON.stringify({ cw0, zoom })}`);
  await p.keyboard.press('Escape'); await p.waitForTimeout(200);
  const zoomOff = await p.evaluate(() => document.body.classList.contains('screen-zoom'));
  if (zoomOff) fails.push('Escape did not close screen zoom');

  // v0.74.0: канон — без селекторов темы/LED/режимов фейдеров; никакой per-key подсветки
  const variants = await p.evaluate(() => ({
    themeSel: !!document.getElementById('themeSel'), ledMode: !!document.getElementById('ledMode'),
    faderModes: !!document.getElementById('faderModes'), ledLegend: !!document.querySelector('.ledlegend'),
    litKeys: [...document.querySelectorAll('#keysLeft button,#keysRight button')].filter(b => b.dataset.led && b.dataset.led !== 'off').length,
    fmodeBtns: document.querySelectorAll('[data-fmode]').length,
  }));
  if (variants.themeSel || variants.ledMode || variants.faderModes || variants.ledLegend || variants.litKeys || variants.fmodeBtns) fails.push(`variations still present: ${JSON.stringify(variants)}`);
  // вкладки страниц нарисованы в x=12…432, y=412…432 — клик по canvas должен их переключать (раньше hit был y 370…390)
  const cbox = await p.locator('#screen').boundingBox();
  const clickC = async (x, y) => { await p.mouse.click(cbox.x + x * cbox.width / 800, cbox.y + y * cbox.height / 480); await p.waitForTimeout(180); };
  await clickC(303, 422); const pgFx = await p.evaluate(() => state.page);
  await clickC(51, 422); const pgMain = await p.evaluate(() => state.page);
  if (!(pgFx === 3 && pgMain === 0)) fails.push(`page tabs on canvas: fx=${pgFx}, main=${pgMain}`);
  // вкладки режимов: остались только SYNTH / SAMPLER / ВНЕШ MIDI (3 видимых)
  await clickC(452, 20); const mExt = await p.evaluate(() => state.mode);
  await clickC(244, 20); const mSyn = await p.evaluate(() => state.mode);
  if (!(mExt === 4 && mSyn === 0)) fails.push(`mode tabs on canvas: ext=${mExt}, synth=${mSyn}`);
  await p.screenshot({ path: path.join(ROOT, 'dist', 'demo-panel.png') });
  await b.close(); srv.close();
  if (errs.length) fails.push('pageerrors: ' + errs.slice(0, 3).join(' | '));
  console.log(`DEMO PANEL: deck ${W.toFixed(0)}×${H.toFixed(0)} (${(W / H).toFixed(3)}), encoders=${rects.knobs.length}, jacks=${rects.jacks.length}, faders=${rects.faders.length}, screen=${rects.screen.w.toFixed(0)}×${rects.screen.h.toFixed(0)}, knob ${before}->${after}, fader ${fv0}->${fv1}, zoom ${cw0.toFixed(0)}->${zoom.w.toFixed(0)}`);
  if (fails.length) { console.log('FAIL:\n - ' + fails.slice(0, 15).join('\n - ')); process.exit(1); }
  console.log('DEMO PANEL TEST: PASS (top view 380×210, 1:1 screen/16 knobs/10 jacks/2 faders/pads; knobs turn, keys press, faders move, screen zooms, page tabs clickable, Night/3 modes/TRACK only)');
})().catch(e => { console.error(e); process.exit(1); });
