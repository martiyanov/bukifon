#!/usr/bin/env node
/* Проверка FX-демо: ревер, компрессор, дилей, драйв и EXT FX (вход → эффекты → выход).
 * Запуск: node tools/test_demo_fx.js  (нужен Chrome + playwright-core; см. tools/test_virtual.js)
 */
const fs=require('fs'), path=require('path'), http=require('http'), os=require('os');
const ROOT=path.dirname(__dirname), DOCS=path.join(ROOT,'docs'), OUT=path.join(ROOT,'dist','demo-fx');
fs.mkdirSync(OUT,{recursive:true});
function pw(){ for(const c of [process.env.PLAYWRIGHT_PATH,'/tmp/vp/node_modules/playwright-core',path.join(os.homedir(),'.openclaw/workspace/node_modules/playwright'),'playwright','playwright-core'].filter(Boolean)){ try{return require(c)}catch(e){} } console.error('playwright-core не найден'); process.exit(2); }
const { chromium }=pw();
function chrome(){ for(const p of [process.env.CHROME_PATH,'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome','/usr/bin/google-chrome','/usr/bin/chromium'].filter(Boolean)) if(fs.existsSync(p)) return p; }
const MIME={'.html':'text/html; charset=utf-8','.js':'text/javascript','.json':'application/json','.jpg':'image/jpeg','.png':'image/png','.css':'text/css; charset=utf-8'};
function serve(){ return new Promise(res=>{ const srv=http.createServer((q,r)=>{ let p=decodeURIComponent(q.url.split('?')[0]); if(p.endsWith('/')) p+='index.html'; const f=path.join(DOCS,p); if(!f.startsWith(DOCS)||!fs.existsSync(f)||fs.statSync(f).isDirectory()){r.writeHead(404);r.end();return;} r.writeHead(200,{'Content-Type':MIME[path.extname(f)]||'application/octet-stream'}); fs.createReadStream(f).pipe(r); }); srv.listen(0,'127.0.0.1',()=>res(srv)); }); }
(async()=>{
  const srv=await serve(), port=srv.address().port, fails=[], errs=[];
  const b=await chromium.launch({executablePath:chrome(), headless:true, args:['--no-sandbox','--use-angle=metal','--enable-webgl','--ignore-gpu-blocklist','--autoplay-policy=no-user-gesture-required','--use-fake-ui-for-media-stream','--use-fake-device-for-media-stream']});
  const p=await b.newPage({viewport:{width:1500,height:1100}});
  p.on('pageerror',e=>errs.push('pageerror: '+e.message));
  p.on('console',m=>{ if(m.type()==='error' && !/favicon/i.test(m.text())) errs.push('console: '+m.text()); });
  await p.goto(`http://127.0.0.1:${port}/demo/?lang=ru`,{waitUntil:'networkidle'});
  await p.waitForTimeout(1200);
  await p.mouse.click(5,5); // user gesture → AudioContext
  await p.evaluate(()=>window.__fx.audioInit());
  await p.waitForTimeout(400);
  // i18n: обе таблицы, нет missing/used
  for(const lang of ['ru','en']){
    const audit=await p.evaluate((lang)=>{ setLang(lang); const a=window.__i18n.audit(); return {missingEn:a.missingEn,missingRu:a.missingRu,usedMissing:a.usedMissing,empty:a.empty,lang:window.__i18n.lang()}; }, lang);
    if(audit.usedMissing.length||audit.missingEn.length||audit.missingRu.length||audit.empty.length) fails.push(`${lang}: i18n ${JSON.stringify(audit)}`);
    await p.waitForTimeout(150);
  }
  await p.evaluate(()=>setLang('ru'));
  // FX page params & labels
  const fxUI=await p.evaluate(()=>{ state.page=3; if(typeof syncPageChips==='function') syncPageChips(); paintKnobs(); const labels=[...document.querySelectorAll('#knobs .knob')].map(e=>e.getAttribute('aria-label')); return labels; });
  for(const need of ['РЕВЕРБ','РАЗМЕР','ПОРОГ','РАТИО']) if(!fxUI.some(x=>x&&x.includes(need))) fails.push('FX UI label missing: '+need+' in '+JSON.stringify(fxUI));
  console.log('FX knobs:',fxUI.map(x=>x&&x.replace(/^.*· /,'')).join(' | '));

  // v0.74.0: FX — зеркальная карта 4×2 слева (А–З) + 4×2 справа (И–П); текст ≥12 px; плитки не перекрывают ячейки
  const lay=await p.evaluate(()=>window.__fx.layout());
  const Lft=lay.cells.filter(c=>c.side==='L'), Rgt=lay.cells.filter(c=>c.side==='R');
  const minFont=Math.min(...Object.values(lay.fonts));
  if(lay.cells.length!==16||Lft.length!==8||Rgt.length!==8) fails.push('FX cells '+JSON.stringify({n:lay.cells.length,L:Lft.length,R:Rgt.length}));
  if(Lft.map(c=>c.letter).join('')!=='АБВГДЕЖЗ') fails.push('FX left letters '+Lft.map(c=>c.letter).join(''));
  if(Rgt.map(c=>c.letter).join('')!=='ИЙКЛМНОП') fails.push('FX right letters '+Rgt.map(c=>c.letter).join(''));
  if(!(Lft.every(c=>c.col<4)&&Rgt.every(c=>c.col>=4)&&new Set(Lft.map(c=>c.row)).size===2&&new Set(Rgt.map(c=>c.row)).size===2)) fails.push('FX halves are not 4×2: '+JSON.stringify(lay.cells.map(c=>[c.row,c.col])));
  if(lay.tiles.length!==4||Math.max(...lay.tiles.map(t=>t.y+t.h))>=Math.min(...lay.cells.map(c=>c.y))) fails.push('FX tiles overlap cells');
  if(!(lay.tabs.y===412&&lay.tabs.h===20)) fails.push('FX tabs geometry '+JSON.stringify(lay.tabs));
  if(minFont<12) fails.push('FX font floor '+minFont+' < 12');
  console.log('FX layout: tiles',lay.tiles.length,'cells',lay.cells.length,'halves 4×2, minFont',minFont,'tabs y',lay.tabs.y);
  // apply parameters
  await p.evaluate(()=>{ const p3=state.parts[state.selPart].pages[3]; Object.assign(p3,[40,55,420,30,60,70,-24,8]); window.__fx.applyFx(); });
  await p.waitForTimeout(400);
  let d=await p.evaluate(()=>window.__fx.debug());
  console.log('debug:',JSON.stringify(d));
  if(Math.abs(d.delayTime-0.42)>0.02) fails.push('delayTime '+d.delayTime);
  if(Math.abs(d.delayMix-0.4)>0.02) fails.push('delayMix '+d.delayMix);
  if(Math.abs(d.delayFb-0.55)>0.02) fails.push('delayFb '+d.delayFb);
  if(Math.abs(d.drive-30)>1) fails.push('drive '+d.drive);
  if(Math.abs(d.reverbMix-0.54)>0.02) fails.push('reverbMix '+d.reverbMix);
  if(Math.abs(d.reverbSec-(0.6+0.7*3.4))>0.05) fails.push('reverbSec '+d.reverbSec);
  if(d.compThr!==-24) fails.push('compThr '+d.compThr);
  if(d.compRatio!==8) fails.push('compRatio '+d.compRatio);
  // change reverb size / compressor live
  await p.evaluate(()=>{ const p3=state.parts[state.selPart].pages[3]; p3[5]=20; p3[4]=90; p3[6]=-36; p3[7]=14; window.__fx.applyFx(); });
  await p.waitForTimeout(500);
  d=await p.evaluate(()=>window.__fx.debug());
  console.log('debug2:',JSON.stringify(d));
  if(Math.abs(d.reverbSec-(0.6+0.2*3.4))>0.05) fails.push('reverbSec2 '+d.reverbSec);
  if(Math.abs(d.reverbMix-0.81)>0.03) fails.push('reverbMix2 '+d.reverbMix);
  if(d.compThr!==-36||d.compRatio!==14) fails.push('comp2 '+d.compThr+'/'+d.compRatio);
  // EXT FX: button → mic → master
  await p.evaluate(()=>window.__fx.toggleExtFx());
  await p.waitForTimeout(900);
  d=await p.evaluate(()=>window.__fx.debug());
  console.log('ext on:',JSON.stringify(d));
  if(!d.extFx||!d.micOn||!d.extConnected) fails.push('EXT FX on failed: '+JSON.stringify(d));
  if(!(await p.evaluate(()=>document.getElementById('btnExtFx').classList.contains('on')))) fails.push('EXT FX button not .on');
  await p.waitForTimeout(600);
  await p.evaluate(()=>window.__fx.toggleExtFx());
  await p.waitForTimeout(300);
  d=await p.evaluate(()=>window.__fx.debug());
  console.log('ext off:',JSON.stringify(d));
  if(d.extFx||d.extConnected) fails.push('EXT FX off failed: '+JSON.stringify(d));
  // screenshot FX page
  await p.evaluate(()=>{ state.page=3; if(typeof syncPageChips==='function') syncPageChips(); paintKnobs(); if(typeof renderContextBar==='function') renderContextBar(); });
  await p.waitForTimeout(500);
  await p.screenshot({path:path.join(OUT,'fx-page-ru.png')});
  await b.close(); srv.close();
  if(errs.length) fails.push('errors: '+errs.slice(0,5).join(' | '));
  if(fails.length){ console.log('FAIL:\n - '+fails.join('\n - ')); process.exit(1); }
  console.log('DEMO FX TEST: PASS (ревер, компрессор, дилей, драйв, EXT FX, i18n)');
})().catch(e=>{console.error(e);process.exit(1)});
