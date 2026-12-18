import {chromium} from '../../../homologador/runtime/node_modules/playwright/index.mjs';
import {readFile,writeFile,mkdir} from 'node:fs/promises';
import {resolve} from 'node:path';
import assert from 'node:assert/strict';
const phase=process.argv[2];assert(['prepare','verify'].includes(phase));
const plan=JSON.parse(await readFile('qa/full-review-plan.json','utf8')),base='https://sigabem-homologacao.lovable.app';
const context=await chromium.launchPersistentContext(resolve('qa/ui-upgrade-profile-20261115'),{channel:'msedge',headless:true,viewport:{width:390,height:844}});
const page=await context.newPage();page.setDefaultTimeout(120000);
const report={phase,checks:[],externalRequests:[],pageErrors:[],ok:false};
context.on('request',r=>{if(!r.url().startsWith(base+'/')&&!r.url().startsWith('blob:'+base))report.externalRequests.push(r.url());});
page.on('pageerror',e=>report.pageErrors.push(e.message));
try{
 if(phase==='prepare'){
  await page.goto(base+'/mapas/carregar');await page.waitForFunction(()=>{const e=document.querySelector('input[type=file]');return e&&!e.disabled;});
  await page.locator('input[type=file]').setInputFiles(plan.zip);await page.getByText('Mapa guardado e ativado neste aparelho. Nenhum trajeto iniciado.').waitFor({timeout:240000});
  await page.getByRole('link',{name:'Mapa em uso',exact:true}).click();await page.getByRole('link',{name:'Usar este mapa',exact:true}).click();await page.getByRole('link',{name:'Orientação pelo caminho tátil',exact:true}).click();
  await page.getByLabel('Meu leitor de tela',{exact:true}).check();await page.getByRole('button',{name:'Continuar',exact:true}).click();
  await page.goto(base+'/rota/'+plan.route.id+'?'+new URLSearchParams(plan.places));await page.getByRole('button',{name:'Iniciar teste da interface',exact:true}).click();
  await page.getByRole('heading',{name:'Trecho 1 de 3',exact:true}).waitFor();
  report.session=await page.evaluate(()=>JSON.parse(localStorage.getItem('ca.session')));assert.equal(report.session.confirmedIndex,-1);
  report.checks.push('real full package installed on previous UI; rehearsal session left at first section');
 }else{
  const old=JSON.parse(await readFile('qa/homologation-upgrade-prepare.json','utf8'));
  await page.goto(base+'/percurso');await page.getByRole('heading',{name:'Trecho 1 de 3',exact:true}).waitFor();
  const reg=await page.evaluate(()=>navigator.serviceWorker.ready);void reg;
  await page.evaluate(async()=>{const r=await navigator.serviceWorker.getRegistration();await r?.update();});
  await page.reload();await page.getByRole('heading',{name:'Trecho 1 de 3',exact:true}).waitFor();
  report.session=await page.evaluate(()=>JSON.parse(localStorage.getItem('ca.session')));
  assert.deepEqual(report.session,old.session);report.checks.push('same browser profile retains exact rehearsal session across UI deployment and reload');
  const stored=await page.evaluate(()=>new Promise((resolve,reject)=>{const r=indexedDB.open('campus-acessivel',3);r.onerror=()=>reject(r.error);r.onsuccess=()=>{const db=r.result,q=db.transaction('slots').objectStore('slots').get('active');q.onsuccess=()=>{const p=q.result;resolve({packageId:p.manifest.package_id,version:p.manifest.package_version,audioCount:Object.keys(p.audio).length,allWalkingDisabled:p.manifest.routes.every(r=>!r.eligible)});db.close();};q.onerror=()=>reject(q.error);};}));
  assert.equal(stored.packageId,plan.packageId);assert.equal(stored.audioCount,3551);assert.equal(stored.allWalkingDisabled,true);report.stored=stored;
  report.checks.push('full local map and all3551audio preserved without reimport');
  await page.goto(base+'/pontos');await page.getByRole('group',{name:'Origem',exact:true}).getByLabel('Localidade',{exact:true}).waitFor();
  const labels=await page.getByRole('group',{name:'Origem',exact:true}).getByLabel('Localidade',{exact:true}).locator('option').allTextContents();
  assert(labels.includes('Instituto de Biologia (Bloco M)'));report.checks.push('new locality presentation loaded in existing profile');
  await page.goto(base+'/percurso');await page.getByRole('heading',{name:'Trecho 1 de 3',exact:true}).waitFor();
 }
 assert.deepEqual(report.externalRequests,[]);assert.deepEqual(report.pageErrors,[]);report.ok=true;
}catch(e){report.error=String(e);report.body=await page.locator('body').innerText();throw e;}
finally{await mkdir('qa',{recursive:true});await writeFile(`qa/homologation-upgrade-${phase}.json`,JSON.stringify(report,null,2));await context.close();}
console.log(JSON.stringify(report,null,2));
