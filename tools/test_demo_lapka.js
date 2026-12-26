#!/usr/bin/env node
/* Проверка: клавиатура на демо-стенде = точная Lapka-42 из spec/3D-модели (позиции, углы, 0 пересечений). */
const fs = require('fs'), path = require('path'), http = require('http'), os = require('os');
const ROOT = path.dirname(__dirname), DOCS = path.join(ROOT, 'docs');
function pw() { for (const c of [process.env.PLAYWRIGHT_PATH, '/tmp/vp/node_modules/playwright-core', path.join(os.homedir(), '.openclaw/workspace/node_modules/playwright'), 'playwright', 'playwright-core'].filter(Boolean)) { try { return require(c); } catch (e) {} } console.error('playwright-core not found'); process.exit(2); }
const { chromium } = pw();
const MIME = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.json': 'application/json', '.jpg': 'image/jpeg', '.png': 'image/png', '.css': 'text/css; charset=utf-8' };
function serve() { return new Promise(res => { const s = http.createServer((q, r) => { let p = decodeURIComponent(q.url.split('?')[0]); if (p.endsWith('/')) p += 'index.html'; const f = path.join(DOCS, p); if (!f.startsWith(DOCS) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { r.writeHead(404); r.end('x'); return; } r.writeHead(200, { 'Content-Type': MIME[path.extname(f)] || 'application/octet-stream' }); fs.createReadStream(f).pipe(r); }); s.listen(0, '127.0.0.1', () => res(s)); }); }
function overlap(a, b) { // SAT for two rectangles (center x,y, w,h, angle deg)
  const poly = k => { const t = k.a * Math.PI / 180, c = Math.cos(t), s = Math.sin(t); return [[-k.w/2,-k.h/2],[k.w/2,-k.h/2],[k.w/2,k.h/2],[-k.w/2,k.h/2]].map(([x,y]) => [k.x + x*c - y*s, k.y + x*s + y*c]); };
  const p = poly(a), q = poly(b);
  for (const r of [p, q]) for (let i = 0; i < 4; i++) { const x1=r[i][0], y1=r[i][1], x2=r[(i+1)%4][0], y2=r[(i+1)%4][1], ax=-(y2-y1), ay=x2-x1; const pa=p.map(([x,y])=>ax*x+ay*y), pb=q.map(([x,y])=>ax*x+ay*y); if (Math.max(...pa) <= Math.min(...pb)+1e-6 || Math.max(...pb) <= Math.min(...pa)+1e-6) return false; } return true;
}
(async () => {
  const srv = await serve(), port = srv.address().port;
  const b = await chromium.launch({ executablePath: '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', headless: true, args: ['--no-sandbox', '--use-angle=metal', '--enable-webgl', '--ignore-gpu-blocklist'] });
  const p = await b.newPage({ viewport: { width: 1500, height: 1300 } });
  const errs = []; p.on('pageerror', e => errs.push(e.message));
  await p.goto(`http://127.0.0.1:${port}/demo/?lang=ru`, { waitUntil: 'networkidle' }); await p.waitForTimeout(600);
  const model = await (await p.request.get(`http://127.0.0.1:${port}/assets/virtual/model.json`)).json();
  const byId = Object.fromEntries(model.keys.map(k => [k.id, k]));
  const dom = await p.evaluate(() => [...document.querySelectorAll('#keysLeft button, #keysRight button')].map(b => ({ id: b.dataset.keyId, x: +b.dataset.x, y: +b.dataset.y, a: +b.dataset.a, side: b.closest('.lapka-pad').dataset.half, left: b.style.left, top: b.style.top })));
  const actual = await p.evaluate(() => [...document.querySelectorAll('#keysLeft button, #keysRight button')].map(b => {
    const pad = b.closest('.lapka-pad'), pr = pad.getBoundingClientRect(), r = b.getBoundingClientRect();
    const cs = getComputedStyle(b), m = cs.transform && cs.transform !== 'none' ? new DOMMatrixReadOnly(cs.transform) : new DOMMatrixReadOnly();
    let ang = Math.atan2(m.b, m.a) * 180 / Math.PI; if (ang > 180) ang -= 360;
    return { id: b.dataset.keyId, side: pad.dataset.half, cx: (r.left + r.right) / 2 - pr.left, cy: (r.top + r.bottom) / 2 - pr.top, ang, w: b.offsetWidth, h: b.offsetHeight, pw: pr.width, ph: pr.height };
  }));
  const fails = [];
  if (dom.length !== 42) fails.push(`keys=${dom.length} != 42`);
  const keys = [];
  for (const d of dom) {
    const m = byId[d.id]; if (!m) { fails.push(`no model key ${d.id}`); continue; }
    const ox = d.side === 'left' ? 10 : 190;
    if (Math.abs(d.x + ox - m.x) > 0.02) fails.push(`${d.id}: x ${d.x + ox} != ${m.x}`);
    if (Math.abs(d.y + 10 - m.y) > 0.02) fails.push(`${d.id}: y ${d.y + 10} != ${m.y}`);
    if (Math.abs(d.a - m.a) > 0.05) fails.push(`${d.id}: angle ${d.a} != ${m.a}`);
    if (!d.left || !d.top) fails.push(`${d.id}: no %% position`);
    keys.push({ id: d.id, side: d.side, x: d.x, y: d.y, a: d.a, w: 17.5, h: 16.5 });
  }
  // --- actual rendered geometry (CSS transform + getBoundingClientRect), not data-* attrs ---
  for (const a of actual) {
    const m = byId[a.id]; if (!m) continue;
    const ox = a.side === 'left' ? 10 : 190;
    const ex = 1 + (m.x - ox) / 180 * (a.pw - 2), ey = 1 + (m.y - 10) / 190 * (a.ph - 2);
    if (Math.abs(a.cx - ex) > 1.6 || Math.abs(a.cy - ey) > 1.6) fails.push(`${a.id}: rendered center (${a.cx.toFixed(1)},${a.cy.toFixed(1)}) != expected (${ex.toFixed(1)},${ey.toFixed(1)})`);
    let da = a.ang - m.a; while (da > 180) da -= 360; while (da < -180) da += 360;
    if (Math.abs(da) > 0.6) fails.push(`${a.id}: rendered angle ${a.ang.toFixed(1)} != spec ${m.a}`);
    const ew = 17.5 / 180 * (a.pw - 2), eh = 16.5 / 190 * (a.ph - 2);
    if (Math.abs(a.w - ew) > 2 || Math.abs(a.h - eh) > 2) fails.push(`${a.id}: rendered size ${a.w}x${a.h} != expected ${ew.toFixed(1)}x${eh.toFixed(1)}`);
  }
  let ovActual = 0;
  for (const side of ['left','right']) { const ks = actual.filter(k => k.side === side).map(k => ({ id: k.id, x: k.cx, y: k.cy, a: k.ang, w: k.w, h: k.h })); for (let i = 0; i < ks.length; i++) for (let j = i + 1; j < ks.length; j++) if (overlap(ks[i], ks[j])) { ovActual++; fails.push(`rendered overlap ${ks[i].id}/${ks[j].id}`); } }
  let ov = 0; for (const side of ['left','right']) { const ks = keys.filter(k => k.side === side); for (let i = 0; i < ks.length; i++) for (let j = i + 1; j < ks.length; j++) if (overlap(ks[i], ks[j])) { ov++; fails.push(`overlap ${ks[i].id}/${ks[j].id}`); } }
  const angles = [...new Set(keys.map(k => k.a))].sort((a,b)=>a-b);
  if (angles.length < 4) fails.push('angles look like uniform grid: ' + angles.join(','));
  const pads = await p.evaluate(() => [...document.querySelectorAll('.lapka-pad')].map(e => { const r = e.getBoundingClientRect(); return { side: e.dataset.half, w: Math.round(r.width), h: Math.round(r.height) }; }));
  await b.close(); srv.close();
  if (errs.length) fails.push('pageerrors: ' + errs.slice(0, 3).join(' | '));
  console.log(`Lapka demo: keys=${dom.length}, data-overlaps=${ov}, rendered-overlaps=${ovActual}, angles=[${angles.join(', ')}], pads=${JSON.stringify(pads)}`);
  if (fails.length) { console.log('FAIL:\n - ' + fails.slice(0, 15).join('\n - ')); process.exit(1); }
  console.log('DEMO LAPKA TEST: PASS (42 keys = spec/3D, actual CSS centers/angles/sizes, 0 rendered overlaps)');
})().catch(e => { console.error(e); process.exit(1); });
