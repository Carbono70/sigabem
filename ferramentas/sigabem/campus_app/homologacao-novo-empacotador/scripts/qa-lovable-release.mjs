import {chromium} from '../../../homologador/runtime/node_modules/playwright/index.mjs';
import {mkdir,writeFile,readFile} from 'node:fs/promises';
import {resolve} from 'node:path';
import assert from 'node:assert/strict';
import {unzipSync,strFromU8} from 'fflate';
const base=process.argv[2],expected=process.argv[3],zip=resolve(process.argv[4]);
assert(base&&expected&&process.argv[4]);
const files=unzipSync(new Uint8Array(await readFile(zip))),m=JSON.parse(strFromU8(files['manifest.json']));
const report={url:base,expectedVersion:expected,packageId:m.package_id,sourceRevision:m.source_revision,checks:[],pageErrors:[],ok:false};
const browser=await chromium.launch({channel:'msedge',headless:true});
let page;
try{
 const context=await browser.newContext({viewport:{width:390,height:844}});page=await context.newPage();page.on('pageerror',e=>report.pageErrors.push(e.message));
 await page.goto(base+'/preferencias',{waitUntil:'domcontentloaded'});
 await page.getByText('Versão do aplicativo: '+expected,{exact:true}).waitFor();
 report.checks.push('visible deployed/preview application version matches '+expected);
 await mkdir('qa',{recursive:true});await page.screenshot({path:'qa/lovable-version-017.png',fullPage:true});
 await page.goto(base+'/mapas/carregar');await page.locator('input[type=file]').setInputFiles(zip);
 await page.getByText('Mapa guardado e ativado neste aparelho. Nenhum trajeto iniciado.').waitFor();
 report.checks.push('real rehearsal ZIP imported locally without publication');
 await page.goto(base+'/mapa');await page.getByRole('button',{name:'Verificar integridade'}).click();await page.getByText(/Integridade conferida/).waitFor();
 await page.goto(base+'/pontos');
 const o=page.getByRole('group',{name:'Origem',exact:true}),d=page.getByRole('group',{name:'Destino',exact:true});
 await o.getByLabel('Localidade',{exact:true}).waitFor();
 const options=f=>f.getByLabel('Localidade',{exact:true}).locator('option').evaluateAll(es=>es.map(e=>e.value));
 const ids=await options(o);assert.deepEqual(ids,await options(d));
 assert(!m.locality_navigation.localities.some(l=>l.destination_selection!=='included'&&ids.includes(l.id)));
 const ru=m.locality_navigation.localities.find(l=>l.name==='Restaurante Universitário');
 await d.getByLabel('Localidade',{exact:true}).selectOption(ru.id);
 assert.equal(await d.getByLabel(/Qual unidade/).inputValue(),'');
 assert.equal(await page.getByRole('button',{name:'Escolher trajeto',exact:true}).isDisabled(),true);
 report.checks.push('shared curated selectors; RU requires an explicit unit; no session started');
 assert.equal(await page.evaluate(()=>JSON.parse(localStorage.getItem('ca.session')??'null')),null);
 await page.screenshot({path:'qa/lovable-real-map-017.png',fullPage:true});
 assert.deepEqual(report.pageErrors,[]);report.ok=true;
}catch(e){report.error=String(e);if(page)report.body=await page.locator('body').innerText();throw e;}
finally{await mkdir('qa',{recursive:true});await writeFile('qa/lovable-preview-verification-017.json',JSON.stringify(report,null,2));await browser.close();}
console.log(JSON.stringify(report,null,2));
