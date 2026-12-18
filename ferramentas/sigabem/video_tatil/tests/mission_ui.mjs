// Headless browser smoke test. Writes ONLY to the isolated service on port 8876.
// Production port 8766 is opened read-only for layout checks.
import {spawn} from 'node:child_process';
import {mkdir,writeFile} from 'node:fs/promises';
import path from 'node:path';
import assert from 'node:assert/strict';
const root=process.cwd(),out=path.resolve(root,process.env.MISSION_UI_OUTPUT||'output/contrato-missoes-v2-modulo2/ui');
await mkdir(out,{recursive:true});
const profile=path.resolve(root,'tmp/mission-browser-chrome');
const browser=spawn('C:/Program Files/Google/Chrome/Application/chrome.exe',['--headless=new','--no-sandbox','--disable-gpu','--disable-extensions','--disable-background-networking','--no-first-run','--no-default-browser-check','--remote-debugging-port=9229',`--user-data-dir=${profile}`,'about:blank'],{windowsHide:true,stdio:'ignore'});
const pause=ms=>new Promise(r=>setTimeout(r,ms));
let socket,sequence=0;const pending=new Map(),errors=[];
async function command(method,params={}){const id=++sequence;return new Promise((resolve,reject)=>{const timer=setTimeout(()=>{pending.delete(id);reject(Error('CDP timeout: '+method));},15000);pending.set(id,{resolve,reject,timer});socket.send(JSON.stringify({id,method,params}));});}
async function evaluate(expression){const r=await command('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});if(r.exceptionDetails)throw Error(r.exceptionDetails.text+' '+r.exceptionDetails.exception?.description);return r.result.value;}
async function until(expression){for(let n=0;n<80;n++){if(await evaluate(expression))return;await pause(100);}throw Error('UI timeout: '+expression);}
const click=selector=>evaluate(`document.querySelector(${JSON.stringify(selector)}).click()`);
async function fill(selector,value){await evaluate(`(()=>{const e=document.querySelector(${JSON.stringify(selector)});e.value=${JSON.stringify(value)};e.dispatchEvent(new Event('input',{bubbles:true}));})()`);}
async function screenshot(name){const shot=await command('Page.captureScreenshot',{format:'png',captureBeyondViewport:false});await writeFile(path.join(out,name),Buffer.from(shot.data,'base64'));}
try{
 let targets;for(let n=0;n<80;n++){try{targets=await(await fetch('http://127.0.0.1:9229/json/list')).json();break;}catch{await pause(100);}}
 assert(targets?.length,'Browser não iniciou');socket=new WebSocket(targets.find(x=>x.type==='page').webSocketDebuggerUrl);
 socket.addEventListener('message',event=>{const r=JSON.parse(event.data);if(r.id){const p=pending.get(r.id);if(p){clearTimeout(p.timer);pending.delete(r.id);r.error?p.reject(Error(r.error.message)):p.resolve(r.result);}}else if(r.method==='Runtime.exceptionThrown')errors.push(r.params.exceptionDetails.exception?.description||r.params.exceptionDetails.text);});
 await new Promise((resolve,reject)=>{socket.addEventListener('open',resolve,{once:true});socket.addEventListener('error',reject,{once:true});});
 await command('Page.enable');await command('Runtime.enable');await command('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:out});await command('Emulation.setDeviceMetricsOverride',{width:1360,height:950,deviceScaleFactor:1,mobile:false});
 await command('Page.navigate',{url:'http://127.0.0.1:8876/'});await until("document.querySelectorAll('#segments input').length>0");
 await click('#select-all-tactile');assert(await evaluate("document.querySelector('#selection-count').textContent.includes('2 segmento')"));
 assert.equal(await evaluate("document.querySelectorAll('[data-collection]').length"),14);
 await fill('#mission-title','Teste de interface — missão');await fill('#operator','Agente de teste UI');await fill('#tile-size','25');
 await evaluate("document.querySelector('#mission-form').requestSubmit()");await until("!document.querySelector('#tab-missions').hidden && document.querySelector('#mission-list').textContent.includes('Teste de interface')");
 await click('#select-drafts');await fill('#package-title','Teste de interface — duas missões');await click('#emit-package');await until("document.querySelector('#notice').textContent.includes('Pacote emitido')");
 await screenshot('pacotes-desktop.png');
 const doc=await command('DOM.getDocument');const fileNode=await command('DOM.querySelector',{nodeId:doc.root.nodeId,selector:'#results-file'});
 await writeFile(path.join(out,'invalido.zip'),'not a zip');
 await command('DOM.setFileInputFiles',{nodeId:fileNode.nodeId,files:[path.resolve(root,process.env.MISSION_EXAMPLE_DIR||'output/contrato-missoes-v2-modulo2','retorno-exemplo.zip'),path.join(out,'invalido.zip')]});
 await until("!!document.querySelector('#receive-queue') && document.querySelector('#receive-preview').textContent.includes('Pacote inválido')");
 await click('#receive-queue');await until("document.querySelector('#receive-preview').textContent.includes('Recebido:')");
 await click('[data-tab="returns"]');await click('[data-action="open-execution"]');await until("!!document.querySelector('#review-form')");
 if(process.env.TEST_FIELD_OBSERVATIONS==='1'){
  assert(await evaluate("document.querySelector('#execution-detail').textContent.includes('Cor informada') && document.querySelector('#execution-detail').textContent.includes('Parcialmente sujo') && document.querySelector('#execution-detail').textContent.includes('Medida em campo')"));
  assert.equal(await evaluate("document.querySelector('[data-video-size]').value"),'25','Field observation must not silently replace analysis settings');
  assert.equal(await evaluate("document.querySelector('[data-action=seek-occurrence]').dataset.seconds"),'1.25');
  assert(await evaluate("document.querySelector('#execution-detail').textContent.includes('Foto relacionada 2') && document.querySelector('#execution-detail').textContent.includes('Os valores divergem')"));
  await screenshot('observacoes-campo.png');
 }
 await fill('#coordinator','Coordenador de teste UI');await fill('#decision-note','Conferência do fluxo de revisão com evidência sintética.');await click('#apply-count');
 await evaluate("document.querySelector('#review-form').requestSubmit(document.querySelector('button[value=approved]'))");await until("!!document.querySelector('[data-action=preview-map]')");
 assert(await evaluate("document.querySelector('#execution-detail').textContent.includes('Aprovada')"));await screenshot('revisao-desktop.png');
 await command('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});await pause(150);
 assert(await evaluate('document.documentElement.scrollWidth<=window.innerWidth+1'),'Review overflows mobile viewport');await screenshot('revisao-mobile.png');
 await command('Emulation.setDeviceMetricsOverride',{width:1360,height:950,deviceScaleFactor:1,mobile:false});
 await command('Page.navigate',{url:process.env.TEST_REAL_MAP==='1'?'http://127.0.0.1:8766/':'http://127.0.0.1:8876/'});await until("document.querySelectorAll('#segments input').length>0");
 await fill('#segment-search','260');await until("document.querySelectorAll('#segments input').length===1");await click('#segments input');await screenshot('preparacao-mapa-real.png');
 await command('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});await pause(150);
 assert(await evaluate('document.documentElement.scrollWidth<=window.innerWidth+1'),'Preparation overflows mobile viewport');await screenshot('preparacao-mobile.png');
 assert.deepEqual(errors,[],'Uncaught browser errors');console.log(JSON.stringify({ok:true,checks:['bulk-prepare','14-collection-options','bundle-issue','independent-return-errors','review','responsive'],screenshots:out}));
}finally{
 if(socket?.readyState===WebSocket.OPEN){await command('Browser.close').catch(()=>{});socket.close();}browser.kill();
}
