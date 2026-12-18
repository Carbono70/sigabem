import {chromium} from '../../../homologador/runtime/node_modules/playwright/index.mjs';
import {readFile,writeFile,mkdir} from 'node:fs/promises';
import assert from 'node:assert/strict';
const plan=JSON.parse(await readFile('qa/playlist-browser-plan.json','utf8')),base='https://sigabem-homologacao.lovable.app';
const report={technicalOnly:true,fieldEvidence:false,newSynthesis:false,checks:[],externalRequests:[],nonReadRequests:[],pageErrors:[],ok:false};
const browser=await chromium.launch({channel:'msedge',headless:true});let page;
try{
 const context=await browser.newContext({viewport:{width:390,height:844},serviceWorkers:'block'});page=await context.newPage();page.setDefaultTimeout(90000);
 report.blockedRequests=[];
 await context.route('**/*',async route=>{const r=route.request();if(!r.url().startsWith(base+'/')||!['GET','HEAD'].includes(r.method())){report.blockedRequests.push({url:r.url(),method:r.method()});return route.abort();}return route.continue();});
 context.on('request',r=>{if(!r.url().startsWith(base+'/')&&!r.url().startsWith('blob:'+base))report.externalRequests.push(r.url());if(!['GET','HEAD'].includes(r.method()))report.nonReadRequests.push({url:r.url(),method:r.method()});});page.on('pageerror',e=>report.pageErrors.push(e.message));
 await context.addInitScript(()=>{
  window.__qaBlobs=new Map();window.__qaPlays=[];window.__qaEnds=[];
  const create=URL.createObjectURL.bind(URL);URL.createObjectURL=b=>{const url=create(b);window.__qaBlobs.set(url,b);return url;};
  const play=HTMLMediaElement.prototype.play;HTMLMediaElement.prototype.play=function(...args){const blob=window.__qaBlobs.get(this.src),entry={sha256:null};window.__qaPlays.push(entry);if(blob)void blob.arrayBuffer().then(b=>crypto.subtle.digest('SHA-256',b)).then(h=>entry.sha256=Array.from(new Uint8Array(h),v=>v.toString(16).padStart(2,'0')).join(''));this.addEventListener('ended',()=>window.__qaEnds.push({duration:this.duration}),{once:true});return play.apply(this,args);};
 });
 const load=async zip=>{await page.goto(base+'/mapas/carregar');await page.waitForFunction(()=>{const e=document.querySelector('input[type=file]');return e&&!e.disabled;});await page.locator('input[type=file]').setInputFiles(zip);await page.getByText('Mapa guardado e ativado neste aparelho. Nenhum trajeto iniciado.').waitFor();};
 const chooseAudio=async()=>{await page.getByRole('link',{name:'Mapa em uso',exact:true}).click();await page.getByRole('link',{name:'Usar este mapa',exact:true}).click();await page.getByRole('link',{name:'Orientação pelo caminho tátil',exact:true}).click();await page.getByLabel('Áudios do SigaBem',{exact:true}).check();await page.getByRole('button',{name:'Continuar',exact:true}).click();};
 const start=async()=>{await page.goto(base+'/rota/'+plan.routeId);await page.getByRole('button',{name:'Iniciar teste da interface',exact:true}).click();await page.getByRole('heading',{name:'Trecho 1 de 1',exact:true}).waitFor();};
 const session=()=>page.evaluate(()=>JSON.parse(localStorage.getItem('ca.session')));
 await page.goto(base+'/preferencias');await page.getByText('Versão do aplicativo: 0.17.1',{exact:true}).waitFor();
 await load(plan.originalZip);await chooseAudio();await start();
 const before=await session();assert.equal(before.purpose,'interface_test');assert.equal(before.confirmedIndex,-1);
 const first=await page.evaluate(()=>window.__qaPlays.length),ends=await page.evaluate(()=>window.__qaEnds.length);
 await page.getByRole('button',{name:'Ouvir descrição do trajeto novamente',exact:true}).click();
 await page.waitForFunction(n=>window.__qaEnds.length>=n+3,ends);
 const order=await page.evaluate(n=>window.__qaPlays.slice(n).map(v=>v.sha256),first);
 const physical=new Map(plan.physicalClips.map(a=>[a.id,a.sha256]));assert.deepEqual(order,plan.shortOverviewParts.map(p=>physical.get(p.audio_id)));
 assert.equal(await page.getByRole('button',{name:'Pausar áudio',exact:true}).count(),0);assert.equal((await session()).confirmedIndex,before.confirmedIndex);assert.equal((await session()).consultIndex,before.consultIndex);
 report.overviewOrder=order;report.checks.push('real A3 clip order A-B-A completed without checkpoint advancement; short total hides pause');
 await page.reload();await page.getByRole('heading',{name:'Trecho 1 de 1',exact:true}).waitFor();assert.equal((await session()).confirmedIndex,-1);
 await context.setOffline(true);
 const off=await page.evaluate(()=>window.__qaPlays.length);await page.getByRole('button',{name:'Ouvir descrição do trajeto novamente',exact:true}).click();await page.waitForFunction(n=>window.__qaPlays.length>=n+2,off);assert.equal((await session()).confirmedIndex,-1);report.checks.push('local playlist and reference survive reload; playback works offline in memory (service worker blocked for strict request audit)');
 await context.setOffline(false);await page.goto(base+'/mapas/carregar');await page.waitForFunction(()=>{const e=document.querySelector('input[type=file]');return e&&!e.disabled;});const rollbackBefore=await session();await page.locator('input[type=file]').setInputFiles(plan.invalidZip);await page.getByRole('alert').filter({hasText:/separator_after/}).waitFor();assert.deepEqual(await session(),rollbackBefore);report.checks.push('invalid composition rejected before active-session consent; previous session preserved');
 await page.goto(base+'/percurso');await page.getByRole('button',{name:'Encerrar trajeto',exact:true}).click();await page.getByRole('button',{name:'Encerrar e continuar',exact:true}).click();
 await load(plan.longZip);await start();const longBefore=await session();
 await page.getByRole('button',{name:'Ouvir descrição do trajeto novamente',exact:true}).click();await page.getByRole('button',{name:'Pausar áudio',exact:true}).waitFor();
 const firstEnd=await page.evaluate(()=>window.__qaEnds.length);await page.waitForFunction(n=>window.__qaEnds.length>n,firstEnd);await page.getByRole('button',{name:'Pausar áudio',exact:true}).waitFor();
 assert.equal((await session()).confirmedIndex,longBefore.confirmedIndex);await page.getByRole('button',{name:'Pausar áudio',exact:true}).click();
 const stopped=await page.evaluate(()=>window.__qaPlays.length);await page.waitForTimeout(4000);assert.equal(await page.evaluate(()=>window.__qaPlays.length),stopped);assert.equal((await session()).confirmedIndex,longBefore.confirmedIndex);
 report.checks.push('reused short clip totals over60s; pause persists after intermediate end and cancels whole queue without advancement');
 const storage=await page.evaluate(()=>new Promise((resolve,reject)=>{const r=indexedDB.open('campus-acessivel',3);r.onerror=()=>reject(r.error);r.onsuccess=()=>{const db=r.result,q=db.transaction('slots').objectStore('slots').get('active');q.onsuccess=()=>{const p=q.result;resolve({physical:Object.keys(p.audio).length,logical:p.manifest.audio_playlists.entries.length,eligible:p.manifest.routes.some(r=>r.eligible)});db.close();};};}));assert.deepEqual(storage,{physical:2,logical:4,eligible:false});report.storage=storage;
 assert(report.externalRequests.every(url=>report.blockedRequests.some(r=>r.url===url)));assert(report.nonReadRequests.every(r=>report.blockedRequests.some(b=>b.url===r.url&&b.method===r.method)));report.ok=true;
 await mkdir('qa',{recursive:true});await page.screenshot({path:'qa/playlists-browser.png',fullPage:true});
}catch(e){report.error=String(e);if(page)report.body=await page.locator('body').innerText();throw e;}
finally{await mkdir('qa',{recursive:true});await writeFile('qa/playlists-browser.json',JSON.stringify(report,null,2));await browser.close();}
console.log(JSON.stringify(report,null,2));
