#!/usr/bin/env node
/* Соответствие физических клавиш компьютера и клавиш Lapka-42 в демо:
   J→О (правая половина), O→Щ (правая), K→Л (правая), A→Ф (левая), и т.д.;
   Shift+R/M — шорткаты записи/MOD, R/M играют ноты. */
const fs = require('fs'), path = require('path'), http = require('http');
const ROOT = path.dirname(__dirname), DOCS = path.join(ROOT, 'docs');
function pw() { for (const c of [process.env.PLAYWRIGHT_PATH, '/tmp/vp/node_modules/playwright-core', 'playwright', 'playwright-core'].filter(Boolean)) { try { return require(c); } catch (e) {} } console.error('playwright-core not found'); process.exit(2); }
const { chromium } = pw();
const MIME = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.json': 'application/json', '.jpg': 'image/jpeg', '.png': 'image/png', '.css': 'text/css; charset=utf-8' };
function serve() { return new Promise(res => { const s = http.createServer((q, r) => { let p = decodeURIComponent(q.url.split('?')[0]); if (p.endsWith('/')) p += 'index.html'; const f = path.join(DOCS, p); if (!f.startsWith(DOCS) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { r.writeHead(404); r.end('x'); return; } r.writeHead(200, { 'Content-Type': MIME[path.extname(f)] || 'application/octet-stream' }); fs.createReadStream(f).pipe(r); }); s.listen(0, '127.0.0.1', () => res(s)); }); }
(async () => {
  const srv = await serve(), port = srv.address().port;
  const b = await chromium.launch({ executablePath: '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', headless: true, args: ['--no-sandbox', '--use-angle=metal', '--enable-webgl', '--ignore-gpu-blocklist', '--autoplay-policy=no-user-gesture-required'] });
  const p = await b.newPage({ viewport: { width: 1500, height: 1350 } });
  const errs = []; p.on('pageerror', e => errs.push(e.message));
  await p.goto(`http://127.0.0.1:${port}/demo/?lang=ru`, { waitUntil: 'networkidle' }); await p.waitForTimeout(600);
  const fails = [];
  // expected: physical code -> [label, side]
  const EXP = [
    ['KeyQ','Й','left'],['KeyW','Ц','left'],['KeyE','У','left'],['KeyR','К','left'],['KeyT','Е','left'],
    ['KeyA','Ф','left'],['KeyS','Ы','left'],['KeyD','В','left'],['KeyF','А','left'],['KeyG','П','left'],
    ['KeyZ','Я','left'],['KeyX','Ч','left'],['KeyC','С','left'],['KeyV','М','left'],['KeyB','И','left'],
    ['KeyY','Н','right'],['KeyU','Г','right'],['KeyI','Ш','right'],['KeyO','Щ','right'],['KeyP','З','right'],['BracketLeft','Х','right'],
    ['KeyH','Р','right'],['KeyJ','О','right'],['KeyK','Л','right'],['KeyL','Д','right'],['Semicolon','Ж','right'],['Quote','Э','right'],
    ['KeyN','Т','right'],['KeyM','Ь','right'],['Comma','Б','right'],['Period','Ю','right'],['Slash','.','right']
  ];
  // sanity: all 42 keys have labels; mapped labels unique; J/O/K on right
  const info = await p.evaluate(() => {
    const bs = [...document.querySelectorAll('#keysLeft button,#keysRight button')];
    return { keys: bs.length, mapped: bs.filter(b => b.dataset.code).length, labels: bs.map(b => ({ code: b.dataset.code, label: b.querySelector('b').textContent, side: b.closest('.lapka-pad').dataset.half, midi: +b.dataset.midi })) };
  });
  if (info.keys !== 42) fails.push('keys=' + info.keys);
  if (info.mapped !== EXP.length) fails.push('mapped=' + info.mapped + ' expected ' + EXP.length);
  const letters = info.labels.filter(x => x.code && x.label !== '.').map(x => x.label);
  if (new Set(letters).size !== letters.length) fails.push('duplicate mapped letters: ' + letters.filter((x, i) => letters.indexOf(x) !== i));
  // Press each physical key; check the active .on key label + side.
  await p.evaluate(() => document.activeElement && document.activeElement.blur());
  for (const [code, label, side] of EXP) {
    await p.keyboard.down(code); await p.waitForTimeout(45);
    const on = await p.evaluate(() => { const e = document.querySelector('#keysLeft button.on,#keysRight button.on'); return e ? { label: e.querySelector('b').textContent, side: e.closest('.lapka-pad').dataset.half, code: e.dataset.code } : null; });
    await p.keyboard.up(code); await p.waitForTimeout(25);
    if (!on || on.label !== label || on.side !== side || on.code !== code) fails.push(`${code}: got ${JSON.stringify(on)} expected ${label}@${side}`);
    const onAfter = await p.evaluate(() => !!document.querySelector('#keysLeft button.on,#keysRight button.on'));
    if (onAfter) fails.push(`${code}: stuck .on after keyup`);
  }
  // Explicitly the reported bug: J/O (and K) -> right side; not left.
  for (const code of ['KeyJ','KeyO','KeyK']) {
    await p.keyboard.down(code); await p.waitForTimeout(50);
    const r = await p.evaluate(() => { const e = document.querySelector('button.on'); return e ? { label: e.querySelector('b').textContent, side: e.closest('.lapka-pad').dataset.half } : null; });
    await p.keyboard.up(code); await p.waitForTimeout(30);
    if (!r || r.side !== 'right') fails.push(`${code} not right: ${JSON.stringify(r)}`);
  }
  // R/M play notes (not shortcuts); Shift+R = record, Shift+M = mod
  const before = await p.evaluate(() => ({ rec: state.recording, mod: state.modOn }));
  await p.keyboard.press('KeyR'); await p.waitForTimeout(80);
  const afterR = await p.evaluate(() => ({ rec: state.recording, on: [...document.querySelectorAll('button.on')].map(e => e.querySelector('b').textContent) }));
  if (afterR.rec !== before.rec) fails.push('KeyR must play note, not toggle record');
  await p.keyboard.press('KeyM'); await p.waitForTimeout(80);
  const afterM = await p.evaluate(() => ({ mod: state.modOn }));
  if (afterM.mod !== before.mod) fails.push('KeyM must play note, not toggle MOD');
  await p.keyboard.down('Shift'); await p.keyboard.press('KeyR'); await p.keyboard.up('Shift'); await p.waitForTimeout(120);
  const afterSR = await p.evaluate(() => ({ rec: state.recording }));
  if (!afterSR.rec) fails.push('Shift+R did not start record');
  await p.keyboard.down('Shift'); await p.keyboard.press('KeyR'); await p.keyboard.up('Shift'); await p.waitForTimeout(100);
  await p.keyboard.down('Shift'); await p.keyboard.press('KeyM'); await p.keyboard.up('Shift'); await p.waitForTimeout(100);
  const afterSM = await p.evaluate(() => ({ mod: state.modOn, rec: state.recording }));
  if (afterSM.mod === before.mod) fails.push('Shift+M did not toggle MOD');
  if (afterSM.rec) fails.push('Shift+R did not stop record');
  await p.screenshot({ path: '/tmp/vp/demo-keymap.png' });
  await b.close(); srv.close();
  if (errs.length) fails.push('pageerrors: ' + errs.slice(0, 3).join(' | '));
  console.log(`KEYMAP: keys=${info.keys}, mapped=${info.mapped}, J→${info.labels.find(x=>x.code==='KeyJ')?.label}/${info.labels.find(x=>x.code==='KeyJ')?.side}, O→${info.labels.find(x=>x.code==='KeyO')?.label}/${info.labels.find(x=>x.code==='KeyO')?.side}, K→${info.labels.find(x=>x.code==='KeyK')?.label}/${info.labels.find(x=>x.code==='KeyK')?.side}`);
  if (fails.length) { console.log('FAIL:\n - ' + fails.slice(0, 15).join('\n - ')); process.exit(1); }
  console.log('DEMO KEYMAP TEST: PASS (32 physical keys → same legend & side; J/O/K right; Shift+R/M shortcuts)');
})().catch(e => { console.error(e); process.exit(1); });
