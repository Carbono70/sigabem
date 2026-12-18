import {readFile,writeFile,mkdir} from 'node:fs/promises';
import {spawn} from 'node:child_process';
import assert from 'node:assert/strict';
import {resolve} from 'node:path';
import {unzipSync,strFromU8} from 'fflate';
const {chromium}=await import(new URL('../../../homologador/runtime/node_modules/playwright/index.mjs',import.meta.url));
const zip=resolve(process.argv[2]),files=unzipSync(new Uint8Array(await readFile(zip))),m=JSON.parse(strFromU8(files['manifest.json']));
assert(/synthetic/i.test(m.package_id));
const port=4188,base=`http://127.0.0.1:${port}`,source=await readFile('scripts/serve-production.mjs','utf8');
const server=spawn(process.execPath,['--input-type=module','-e',source.replace('server.listen(4173,',`server.listen(${port},`)],{stdio:['ignore','pipe','pipe'],windowsHide:true});
let browser,page;const report={synthetic:true,fieldValidation:false,zip,packageId:m.package_id,ok:false,pageErrors:[]};
try{
 for(let i=0;i<100;i++){if(server.exitCode!==null)throw new Error('Isolated server stopped');try{if((await fetch(base)).ok)break;}catch{}await new Promise(r=>setTimeout(r,100));}
 browser=await chromium.launch({channel:'msedge',headless:true});const context=await browser.newContext({viewport:{width:390,height:844}});
 await context.route('**/*',r=>new URL(r.request().url()).hostname==='127.0.0.1'?r.continue():r.abort());
 page=await context.newPage();page.on('pageerror',e=>report.pageErrors.push(e.message));
 await page.goto(base+'/mapas/carregar');await page.locator('input[type=file]').setInputFiles(zip);await page.getByText('Mapa guardado e ativado neste aparelho. Nenhum trajeto iniciado.').waitFor();
 await page.goto(base+'/audio');await page.getByLabel('Meu leitor de tela').check();await page.getByRole('button',{name:'Continuar',exact:true}).click();
 await page.goto(base+'/rota/'+m.routes[0].id);await page.getByRole('button',{name:'Iniciar teste da interface',exact:true}).click();
 await page.getByRole('region',{name:'Saída da referência tátil'}).waitFor();
 assert.equal(await page.getByRole('button',{name:'Cheguei ao destino',exact:true}).count(),0);
 const before=await page.evaluate(()=>JSON.parse(localStorage.getItem('ca.session')));
 assert.equal(before.confirmedIndex,-1);assert.equal(before.arrived,false);
 await mkdir('qa',{recursive:true});await page.screenshot({path:'qa/synthetic-guidance-before-017.png',fullPage:true});
 await page.getByRole('button',{name:'Estou no marco indicado para mudar a orientação',exact:true}).click();
 const acknowledged=await page.evaluate(()=>JSON.parse(localStorage.getItem('ca.session')));
 assert.equal(acknowledged.confirmedIndex,-1);assert.equal(acknowledged.arrived,false);assert.equal(acknowledged.confirmedTransitionIds.length,1);
 await page.reload();await page.getByRole('button',{name:'Cheguei ao destino',exact:true}).waitFor();
 await page.getByRole('button',{name:'Cheguei ao destino',exact:true}).click();await page.getByRole('heading',{name:'Siga Bem',exact:true}).waitFor();
 assert.equal((await page.evaluate(()=>JSON.parse(localStorage.getItem('ca.session')))).arrived,true);
 assert.deepEqual(report.pageErrors,[]);report.ok=true;report.checks=['producer synthetic ZIP import','transition before instruction','no arrival before acknowledgement','manual acknowledgement preserves physical index','reload retains event acknowledgement','separate final arrival'];
 await page.screenshot({path:'qa/synthetic-guidance-arrived-017.png',fullPage:true});
}catch(e){report.error=String(e);if(page)report.body=await page.locator('body').innerText();throw e;}
finally{await mkdir('qa',{recursive:true});await writeFile('qa/synthetic-guidance-browser-017.json',JSON.stringify(report,null,2));await browser?.close();server.kill();}
console.log(JSON.stringify(report,null,2));
