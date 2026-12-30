#!/usr/bin/env node
/* LED-язык демо-стенда: 42 клавиши в 16 группах-шагах, hot-группа = state.step, scale, press, knob glow, off. */
const fs = require('fs'), path = require('path'), http = require('http'), os = require('os');
const ROOT = path.dirname(__dirname), DOCS = path.join(ROOT, 'docs');
function pw() { for (const c of [process.env.PLAYWRIGHT_PATH, '/tmp/vp/node_modules/playwright-core', path.join(os.homedir(), '.openclaw/workspace/node_modules/playwright'), 'playwright', 'playwright-core'].filter(Boolean)) { try { return require(c); } catch (e) {} } console.error('playwright-core not found'); process.exit(2); }
const { chromium } = pw();
const MIME = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.json': 'application/json', '.jpg': 'image/jpeg', '.png': 'image/png', '.css': 'text/css; charset=utf-8' };
function serve() { return new Promise(res => { const s = http.createServer((q, r) => { let p = decodeURIComponent(q.url.split('?')[0]); if (p.endsWith('/')) p += 'index.html'; const f = path.join(DOCS, p); if (!f.startsWith(DOCS) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'Content-Type': MIME[path.extname(f)] || 'application/octet-stream' }); fs.createReadStream(f).pipe(r); }); s.listen(0, '127.0.0.1', () => res(s)); }); }
(async () => {
  const srv = await serve(), port = srv.address().port;
  const b = await chromium.launch({ executablePath: '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', headless: true, args: ['--no-sandbox', '--use-angle=metal', '--enable-webgl', '--ignore-gpu-blocklist', '--autoplay-policy=no-user-gesture-required'] });
  const p = await b.newPage({ viewport: { width: 1500, height: 1350 } });
  const errs = []; p.on('pageerror', e => errs.push(e.message));
  await p.goto(`http://127.0.0.1:${port}/demo/?lang=ru`, { waitUntil: 'networkidle' }); await p.waitForTimeout(600);
  const fails = [];
  const base = await p.evaluate(() => { const els = [...document.querySelectorAll('#keysLeft button,#keysRight button')]; const g = window.__led.stepGroups; const sizes = {}; for (const v of g.values()) sizes[v] = (sizes[v] || 0) + 1; return { keys: els.length, groups: new Set(g.values()).size, sizes, legend: !!document.querySelector('.ledlegend'), opts: [...document.querySelectorAll('#ledMode option')].map(o => o.value) }; });
  if (base.keys !== 42) fails.push(`keys=${base.keys}`);
  if (base.groups !== 16) fails.push(`groups=${base.groups}`);
  if (!base.legend) fails.push('no LED legend');
  if (JSON.stringify(base.opts) !== JSON.stringify(['seq', 'scale', 'off'])) fails.push('led options: ' + base.opts);
  if (Object.values(base.sizes).some(n => n < 2 || n > 3)) fails.push('group sizes: ' + JSON.stringify(base.sizes));
  // SEQ: play, current step -> hot keys = group of state.step
  await p.click('#btnPlay'); await p.waitForTimeout(500);
  // Deterministic: pause the scheduler, set step 4 and 5 manually, update LEDs, check the hot group each time.
  const seq = await p.evaluate(() => { const st = window.__led.state; const wasPlaying = st.playing; const g = window.__led.stepGroups; const read = (step) => { st.step = step; window.__led.update(); const els = [...document.querySelectorAll('#keysLeft button,#keysRight button')]; const hot = els.filter(e => e.dataset.led === 'hot'); const dim = els.filter(e => e.dataset.led === 'dim'); return { step, hot: hot.length, dim: dim.length, hotOk: hot.length >= 2 && hot.length <= 3 && hot.every(e => g.get(+e.dataset.midi) === step), all: els.length }; }; return { wasPlaying, a: read(4), b: read(5) }; });
  if (!seq.wasPlaying || !seq.a.hotOk || !seq.b.hotOk || seq.a.hot + seq.a.dim !== 42 || seq.b.hot + seq.b.dim !== 42) fails.push('SEQ LED: ' + JSON.stringify(seq));
  // SCALE mode: some notes + some off/dim; root white
  await p.evaluate(() => { const s = document.querySelector('#ledMode'); s.value = 'scale'; s.dispatchEvent(new Event('change')); });
  await p.waitForTimeout(200);
  const scale = await p.evaluate(() => { const els = [...document.querySelectorAll('#keysLeft button,#keysRight button')]; const c = {}; for (const e of els) c[e.dataset.led] = (c[e.dataset.led] || 0) + 1; return c; });
  if (!(scale.note > 0) || !(scale.off > 0)) fails.push('SCALE LED: ' + JSON.stringify(scale));
  // OFF mode
  await p.evaluate(() => { const s = document.querySelector('#ledMode'); s.value = 'off'; s.dispatchEvent(new Event('change')); });
  await p.waitForTimeout(150);
  const off = await p.evaluate(() => [...document.querySelectorAll('#keysLeft button,#keysRight button')].every(e => e.dataset.led === 'off'));
  if (!off) fails.push('OFF mode did not clear LEDs');
  // pressed key (keyboard) while OFF -> .on + aria-pressed
  await p.evaluate(() => document.querySelector('#keysLeft button').focus());
  await p.keyboard.down('Enter'); await p.waitForTimeout(100);
  const pressed = await p.evaluate(() => { const e = document.querySelector('#keysLeft button'); return { on: e.classList.contains('on'), pressed: e.getAttribute('aria-pressed') }; });
  await p.keyboard.up('Enter');
  if (!(pressed.on && pressed.pressed === 'true')) fails.push('pressed key: ' + JSON.stringify(pressed));
  // knob LED hue changes with value (keyboard on knob)
  await p.evaluate(() => { const k = document.querySelector('#knobs .knob'); k.focus(); });
  const before = await p.evaluate(() => getComputedStyle(document.querySelector('#knobs .knob')).getPropertyValue('--led').trim());
  await p.keyboard.press('ArrowRight'); await p.waitForTimeout(150);
  const after = await p.evaluate(() => getComputedStyle(document.querySelector('#knobs .knob')).getPropertyValue('--led').trim());
  if (!before || !after || before === after) fails.push(`knob LED hue did not change: ${before} -> ${after}`);
  await b.close(); srv.close();
  if (errs.length) fails.push('pageerrors: ' + errs.slice(0, 3).join(' | '));
  console.log(`LED demo: keys=${base.keys}, groups=${base.groups}, sizes=${JSON.stringify(base.sizes)}, seq=${JSON.stringify(seq)}, scale=${JSON.stringify(scale)}, knob=${before}->${after}`);
  if (fails.length) { console.log('FAIL:\n - ' + fails.slice(0, 10).join('\n - ')); process.exit(1); }
  console.log('DEMO LED TEST: PASS (16 step-groups, hot step, scale, off, press, knob glow)');
})().catch(e => { console.error(e); process.exit(1); });
