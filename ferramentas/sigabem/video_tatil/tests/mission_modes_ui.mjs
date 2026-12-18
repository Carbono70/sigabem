// Headless browser smoke test. Writes ONLY to the isolated service on port 8878.
// Every write uses a temporary synthetic store; no operational service is contacted.
import {spawn} from 'node:child_process';
import {mkdir,writeFile} from 'node:fs/promises';
import path from 'node:path';
import assert from 'node:assert/strict';
const root=process.cwd(),out=path.resolve(root,'output/contrato-missoes-v3/ui');
await mkdir(out,{recursive:true});
const profile=path.resolve(root,'tmp/modes-browser-chrome');
const browser=spawn('C:/Program Files/Google/Chrome/Application/chrome.exe',['--headless=new','--no-sandbox','--disable-gpu','--disable-extensions','--disable-background-networking','--no-first-run','--no-default-browser-check','--remote-debugging-port=9231',`--user-data-dir=${profile}`,'about:blank'],{windowsHide:true,stdio:'ignore'});
const pause=ms=>new Promise(r=>setTimeout(r,ms));
let socket,sequence=0;const pending=new Map(),errors=[];
async function command(method,params={}){const id=++sequence;return new Promise((resolve,reject)=>{const timer=setTimeout(()=>{pending.delete(id);reject(Error('CDP timeout: '+method));},15000);pending.set(id,{resolve,reject,timer});socket.send(JSON.stringify({id,method,params}));});}
async function evaluate(expression){const r=await command('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true,userGesture:true});if(r.exceptionDetails)throw Error(r.exceptionDetails.text+' '+r.exceptionDetails.exception?.description);return r.result.value;}
async function until(expression){for(let n=0;n<80;n++){if(await evaluate(expression))return;await pause(100);}throw Error('UI timeout: '+expression);}
const click=selector=>evaluate(`document.querySelector(${JSON.stringify(selector)}).click()`);
async function fill(selector,value){await evaluate(`(()=>{const e=document.querySelector(${JSON.stringify(selector)});e.value=${JSON.stringify(value)};e.dispatchEvent(new Event('input',{bubbles:true}));})()`);}
async function screenshot(name){const shot=await command('Page.captureScreenshot',{format:'png',captureBeyondViewport:false});await writeFile(path.join(out,name),Buffer.from(shot.data,'base64'));}

const python=`
import tempfile
from pathlib import Path
from http.server import ThreadingHTTPServer
from tatil.server import AppState,Handler
with tempfile.TemporaryDirectory(prefix='modes3-ui-') as temp:
 state=AppState(Path(temp)/'data',inbox_directory=Path(temp)/'empty-inbox')
 fixtures=Path('output/contrato-missoes-v3')
 state.missions.import_bundle((fixtures/'missions-four-modes-v3.zip').read_bytes(),False)
 for file in fixtures.glob('results-*-v3.zip'):state.missions.receive(file.read_bytes(),False)
 server=ThreadingHTTPServer(('127.0.0.1',8878),Handler);server.daemon_threads=True;server.state=state
 try:server.serve_forever()
 finally:state.pool.shutdown(wait=True);server.server_close()
`;
const service=spawn(path.join(root,'video_tatil/.venv/Scripts/python.exe'),['-X','utf8','-c',python],{cwd:root,env:{...process.env,PYTHONPATH:path.join(root,'video_tatil')},windowsHide:true,stdio:'pipe'});
let serviceLog='';service.stderr.on('data',d=>serviceLog+=d.toString());
try{
 for(let n=0;n<120;n++){try{if((await fetch('http://127.0.0.1:8878/api/status')).ok)break;}catch{}await pause(100);if(n===119)throw Error(serviceLog);}
 let targets;for(let n=0;n<80;n++){try{targets=await(await fetch('http://127.0.0.1:9231/json/list')).json();break;}catch{await pause(100);}}
 assert(targets?.length,'Browser não iniciou');socket=new WebSocket(targets.find(x=>x.type==='page').webSocketDebuggerUrl);
 socket.addEventListener('message',event=>{const r=JSON.parse(event.data);if(r.id){const p=pending.get(r.id);if(p){clearTimeout(p.timer);pending.delete(r.id);r.error?p.reject(Error(r.error.message)):p.resolve(r.result);}}else if(r.method==='Runtime.exceptionThrown')errors.push(r.params.exceptionDetails.exception?.description||r.params.exceptionDetails.text);});
 await new Promise((resolve,reject)=>{socket.addEventListener('open',resolve,{once:true});socket.addEventListener('error',reject,{once:true});});
 await command('Page.enable');await command('Runtime.enable');await command('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:out});await command('Emulation.setDeviceMetricsOverride',{width:1360,height:950,deviceScaleFactor:1,mobile:false});
 await command('Page.navigate',{url:'http://127.0.0.1:8878/missions'});await until("document.querySelectorAll('#segments input').length===3");
 await click('#select-all-tactile');await fill('#mission-title','SINTÉTICO UI expresso em sequência');await fill('#operator','Agente sintético');await fill('#tile-size','25');
 await evaluate("for(const [id,v] of [['capture-mode','express'],['traversal-mode','sequence']]){const e=document.getElementById(id);e.value=v;e.dispatchEvent(new Event('change',{bubbles:true}));}");
 assert(await evaluate("[...document.querySelectorAll('[data-collection][data-group=media]')].every(e=>e.disabled&&e.checked===(e.dataset.collection==='video'))"));
 await evaluate("document.querySelector('[data-context-id=s2] [data-context-field=direction]').value='B-A'");
 await click('[data-context-id=s3] summary');await click('[data-context-id=s3] [data-move-step="-1"]');
 assert.equal(await evaluate("document.querySelectorAll('[data-context-id]')[1].dataset.contextId"),'s3');
 await click('[data-context-id=s3] summary');await click('[data-context-id=s3] [data-move-step="1"]');
 assert.equal(await evaluate("document.querySelectorAll('[data-context-id]')[1].dataset.contextId"),'s2');
 await evaluate("document.querySelector('#capture-mode').scrollIntoView({block:'center'})");await screenshot('preparar-sequencia.png');
 await evaluate("document.querySelector('#mission-form').requestSubmit()");await until("!document.querySelector('#tab-missions').hidden && document.querySelector('#mission-list').textContent.includes('SINTÉTICO UI')");
 const created=await evaluate("(async()=>(await (await fetch('/api/missions')).json()).missions.find(m=>m.title==='SINTÉTICO UI expresso em sequência'))()");
 assert.equal(created.module_version,3);assert.equal(created.capture_mode,'express');assert.equal(created.traversal_mode,'sequence');assert.deepEqual(created.traversal.map(s=>s.direction),['A-B','B-A','A-B']);
 await click(`[data-action=edit-mission][data-id="${created.id}"]`);await until("document.querySelector('#capture-mode').value==='express'");assert.equal(await evaluate("document.querySelector('#traversal-mode').value"),'sequence');
 await evaluate("document.querySelector('#mission-form').requestSubmit()");await until("!document.querySelector('#tab-missions').hidden");
 await click('#select-drafts');await click('#emit-package');await until("document.querySelector('#notice').textContent.includes('Pacote emitido')");await screenshot('pacote-sequencia.png');
 const execution=await evaluate("(async()=>(await (await fetch('/api/missions')).json()).executions.find(e=>e.evidence.capture_mode==='express'&&e.evidence.traversal_mode==='sequence'&&e.step_index===1))()");
 await click('[data-tab=returns]');await click(`[data-action=open-execution][data-id="${execution.id}"]`);await until("!!document.querySelector('[data-play-window]')");
 assert(await evaluate("document.querySelector('#execution-detail').textContent.includes('2 s a 4 s') && document.querySelector('#execution-detail').textContent.includes('2 amostras sincronizadas')"));
 await click('[data-play-window]');await until("document.querySelector('video').currentTime>=2 && !document.querySelector('video').paused");await until("document.querySelector('video').paused && document.querySelector('video').currentTime>=3.9");assert(await evaluate("document.querySelector('video').currentTime<4"));
 await evaluate("document.querySelector('[data-play-window]').scrollIntoView({block:'center'})");await screenshot('revisar-intervalo.png');await command('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});await pause(100);assert(await evaluate('document.documentElement.scrollWidth<=window.innerWidth+1'));await screenshot('revisar-mobile.png');
 assert.deepEqual(errors,[]);const proof={ok:true,checks:['four-mode-import','express-options','sequence-order-and-direction','draft-edit','bundle-download','step-window-playback','synchronized-sensor-summary','responsive'],screenshots:out};await writeFile(path.join(out,'verification.json'),JSON.stringify(proof,null,2));console.log(JSON.stringify(proof));
}finally{
 if(socket?.readyState===WebSocket.OPEN){await command('Browser.close').catch(()=>{});socket.close();}browser.kill();
 try{const state=await(await fetch('http://127.0.0.1:8878/api/status')).json();await fetch('http://127.0.0.1:8878/api/shutdown',{method:'POST',headers:{'X-Local-Token':state.token,'Origin':'http://127.0.0.1:8878'}});}catch{}
 await pause(300);service.kill();
}
