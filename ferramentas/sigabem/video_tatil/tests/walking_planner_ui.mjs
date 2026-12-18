import {createRequire} from 'node:module';
import {spawn} from 'node:child_process';
import {mkdir,mkdtemp,readFile,writeFile} from 'node:fs/promises';
import path from 'node:path';
import assert from 'node:assert/strict';
const root=process.cwd(),require=createRequire(path.join(root,'ferramentas/sigabem/homologador/runtime/package.json'));
const {chromium}=require('playwright');
const output=path.join(root,'output/testes-vistoria-missoes-20261115');await mkdir(output,{recursive:true});
const temp=await mkdtemp(path.join(root,'tmp/walking-planner-ui-'));
const service=spawn(path.join(root,'runtime/envs/vistoria/Scripts/python.exe'),['-B',path.join(root,'ferramentas/sigabem/video_tatil/tests/walking_planner_server.py'),temp],{cwd:root,windowsHide:true,stdio:['ignore','pipe','pipe']});
let logs='',browser;
service.stderr.on('data',b=>{logs+=b;});
try{
 const url=await new Promise((resolve,reject)=>{let buf='';const timer=setTimeout(()=>reject(Error('Fixture não iniciou: '+logs)),20000);service.stdout.on('data',b=>{buf+=b;const m=buf.match(/URL=(http:\/\/127\.0\.0\.1:\d+)/);if(m){clearTimeout(timer);resolve(m[1]);}});service.on('exit',c=>{clearTimeout(timer);reject(Error('Fixture encerrou '+c+': '+logs));});});
 browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true});
 const context=await browser.newContext({acceptDownloads:true,viewport:{width:1400,height:1000}});const page=await context.newPage();const errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 await page.goto(url+'/walking');await page.waitForFunction(()=>document.querySelector('#walk-base')?.options.length===1);
 await page.locator('#walk-local').click();await page.waitForFunction(()=>document.querySelector('#walk-base-info')?.textContent.includes('4 pontos'));
 await page.locator('#walk-title').fill('Caminhada sintética - teste de emissão');await page.locator('#walk-agent').fill('Equipe de teste');await page.locator('#walk-email').fill('retorno@example.org');await page.locator('#walk-notes').fill('Seguir a ordem e registrar bloqueios.');
 const ids=await page.locator('#walk-start option').evaluateAll(es=>es.map(e=>e.value).filter(Boolean));
 await page.locator('#walk-start').selectOption(ids[0]);await page.locator('#walk-end').selectOption(ids[3]);
 await page.locator('#walk-point').selectOption(ids[1]);await page.locator('#walk-add').click();await page.locator('#walk-point').selectOption(ids[2]);await page.locator('#walk-add').click();
 await page.locator('[data-move="1"][data-delta="-1"]').click();assert((await page.locator('#walk-waypoints li').first().textContent()).includes('Ponto de teste 2'));
 await page.locator('#walk-manual-label').fill('Passagem manual');await page.locator('#walk-lon').fill('-43.1299');await page.locator('#walk-lat').fill('-22.8999');await page.locator('#walk-manual-add').click();
 const manual=await page.locator('#walk-point option').last().getAttribute('value');await page.locator('#walk-point').selectOption(manual);await page.locator('#walk-add').click();
 await page.locator('#walk-end').selectOption(ids[0]);assert((await page.locator('#walk-map').textContent()).includes('1 / 5'));await page.locator('#walk-end').selectOption(ids[3]);
 await page.locator('#walk-draw').check();const map=page.locator('#walk-map');await map.click({position:{x:120,y:100}});await map.click({position:{x:230,y:150}});await page.locator('#walk-undo').click();assert((await page.locator('#walk-line-info').textContent()).startsWith('1 vértice'));
 // A one-vertex route must be rejected before creating any mission.
 await page.locator('#walk-preview').click();await page.waitForFunction(()=>document.querySelector('#walk-status').textContent.includes('Linha sugerida inválida'));
 assert.equal((await(await fetch(url+'/api/walking')).json()).missions.length,0);
 await map.click({position:{x:230,y:150}});await page.locator('#walk-draw').uncheck();
 await page.locator('#walk-preview').click();await page.locator('#walk-create').waitFor();assert.equal((await(await fetch(url+'/api/walking')).json()).missions.length,0);
 await page.screenshot({path:path.join(output,'preparacao-desktop.png'),fullPage:true});
 await page.locator('#walk-create').click();await page.waitForFunction(()=>document.querySelector('#walk-status').textContent.includes('Missão salva'));
 let data=await(await fetch(url+'/api/walking')).json();assert.equal(data.missions.length,1);const m=data.missions[0];assert.equal(m.map_revision,12);assert.equal(m.planned.waypoints[0].label,'Ponto de teste 2');assert.equal(m.planned.waypoints[2].label,'Passagem manual');assert.equal(m.return_contact.email,'retorno@example.org');
 const download=page.waitForEvent('download');await page.locator('#walk-export').click();const d=await download;const zip=path.join(output,'missoes-caminhada-teste.zip');await d.saveAs(zip);assert((await readFile(zip)).length>0);
 const token=(await(await fetch(url+'/api/status')).json()).token;
 const post=(p,body)=>fetch(url+p,{method:'POST',headers:{'X-Local-Token':token,'Content-Type':'application/json'},body:JSON.stringify(body)});
 // Published state is never requested; received execution review remains independent.
 const fixture=await readFile(path.join(root,'ferramentas/sigabem/field_assistant/app-20261106/tests/integration-walking/source/empacotador-walking.zip'));
 const response=await fetch(url+'/api/walking/upload',{method:'POST',headers:{'X-Local-Token':token},body:fixture});assert.equal(response.status,400,'Pacote de missões não pode ser recebido como resultados.');
 await page.setViewportSize({width:390,height:844});await page.locator('#planning').scrollIntoViewIfNeeded();assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));await page.screenshot({path:path.join(output,'preparacao-mobile.png'),fullPage:true});
 await page.reload();await page.waitForFunction(()=>document.querySelectorAll('#walk-missions [data-select]').length===1);assert((await page.locator('#walk-missions').textContent()).includes('Equipe de teste'));
 assert.deepEqual(errors,[]);await writeFile(path.join(output,'verificacao-ui.json'),JSON.stringify({ok:true,checks:['base-sem-piso-tatil','inicio-fim','passagens-ordenadas','ponto-manual','desenho-desfazer','linha-invalida-sem-gravacao','previa-sem-gravacao','emissao-zip-v1','persistencia','mobile-sem-overflow','interface-sem-erros']},null,2));console.log(JSON.stringify({ok:true,output,zip}));
}finally{if(browser)await browser.close();service.kill();}
