import {chromium} from '../../../homologador/runtime/node_modules/playwright/index.mjs';
import {writeFile,mkdir} from 'node:fs/promises';
import assert from 'node:assert/strict';
const base=process.argv[2],zip=process.argv[3];
assert(base&&zip);
assert(new URL(base).hostname!=='sigabem-gragoata.lovable.app');
const report={url:base,requests:[],pageErrors:[],checks:[],ok:false};
const browser=await chromium.launch({channel:'msedge',headless:true});
let page;
try{
 const context=await browser.newContext({viewport:{width:390,height:844}});page=await context.newPage();
 context.on('request',r=>report.requests.push({url:r.url(),method:r.method(),type:r.resourceType()}));
 page.on('pageerror',e=>report.pageErrors.push(e.message));
 await page.goto(base+'/preferencias');
 await page.getByText('Versão do aplicativo: 0.17.0',{exact:true}).waitFor();
 await page.getByText('HOMOLOGAÇÃO — dados somente neste aparelho',{exact:true}).waitFor();
 const csp=await page.locator('meta[http-equiv="Content-Security-Policy"]').getAttribute('content');
 assert(/connect-src\s+'self'\s*(?:;|$)/.test(csp));report.csp=csp;
 report.checks.push('visible version, homologation banner and self-only connect policy');
 await page.goto(base+'/mapas/carregar');await page.locator('input[type=file]').setInputFiles(zip);
 await page.getByText('Mapa guardado e ativado neste aparelho. Nenhum trajeto iniciado.').waitFor();
 await page.goto(base+'/mapa');await page.getByRole('button',{name:'Verificar integridade'}).click();
 await page.getByText(/Integridade conferida/).waitFor();report.checks.push('local real ZIP import and audio integrity');
 await page.goto(base+'/pontos');
 const o=page.getByRole('group',{name:'Origem',exact:true});
 await o.getByLabel('Localidade',{exact:true}).waitFor();
 const names=await o.getByLabel('Localidade',{exact:true}).locator('option').allTextContents();
 assert(names.some(n=>n.includes('IACS'))&&names.some(n=>n.includes('Colmeia')));
 assert.equal(await page.evaluate(()=>localStorage.getItem('ca.session')),null);
 report.checks.push('real effective local choices and no session started');
 for(const path of ['/mapas/repositorio','/repositorio/publicar']){
  await page.goto(base+path);await page.getByText(/Indisponível na homologação/).first().waitFor();
  assert.equal(await page.locator('input[type=email],input[type=password]').count(),0);
 }
 report.checks.push('direct repository and publisher URLs disabled');
 await page.goto(base+'/mapa');await page.evaluate(()=>navigator.serviceWorker.ready);await page.waitForFunction(()=>!!navigator.serviceWorker.controller);
 await context.setOffline(true);await page.reload();await page.getByRole('heading',{name:'Mapa em uso',exact:true}).waitFor();
 report.checks.push('offline reload retains local map');
 assert.deepEqual(report.pageErrors,[]);
 const backend=report.requests.filter(r=>/supabase\.(co|in)|irpcraknbsyqzkzwzhfe|rotrbclrgufnqnccjeaq/.test(r.url));
 assert.deepEqual(backend,[]);report.checks.push('zero Supabase/production backend requests');
 await mkdir('qa',{recursive:true});await page.screenshot({path:'qa/homologation-live.png',fullPage:true});report.ok=true;
}catch(e){report.error=String(e);if(page){report.body=await page.locator('body').innerText();await mkdir('qa',{recursive:true});await page.screenshot({path:'qa/homologation-failure.png',fullPage:true});}throw e;}
finally{await mkdir('qa',{recursive:true});await writeFile('qa/homologation-live.json',JSON.stringify(report,null,2));await browser.close();}
console.log(JSON.stringify({...report,requests:report.requests.length},null,2));
