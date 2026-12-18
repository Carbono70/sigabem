// Headless browser smoke test. Writes ONLY to the isolated service on port 8894.
// Every write uses a temporary synthetic store; no operational service is contacted.
import {spawn} from 'node:child_process';
import {mkdir,writeFile} from 'node:fs/promises';
import path from 'node:path';
import assert from 'node:assert/strict';
const root=process.cwd(),out=path.resolve(root,'output/vistoria-workflow-20261109/ui');
await mkdir(out,{recursive:true});
const profile=path.resolve(root,'tmp/workflow-browser-chrome');
const browser=spawn('C:/Program Files/Google/Chrome/Application/chrome.exe',['--headless=new','--no-sandbox','--disable-gpu','--disable-extensions','--disable-background-networking','--no-first-run','--no-default-browser-check','--remote-debugging-port=9243',`--user-data-dir=${profile}`,'about:blank'],{windowsHide:true,stdio:'ignore'});
const pause=ms=>new Promise(r=>setTimeout(r,ms));
let socket,sequence=0;const pending=new Map(),errors=[];
async function command(method,params={}){const id=++sequence;return new Promise((resolve,reject)=>{const timer=setTimeout(()=>{pending.delete(id);reject(Error('CDP timeout: '+method));},15000);pending.set(id,{resolve,reject,timer});socket.send(JSON.stringify({id,method,params}));});}
async function evaluate(expression){const r=await command('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true,userGesture:true});if(r.exceptionDetails)throw Error(r.exceptionDetails.text+' '+r.exceptionDetails.exception?.description);return r.result.value;}
async function until(expression){for(let n=0;n<80;n++){if(await evaluate(expression))return;await pause(100);}throw Error('UI timeout: '+expression+' / '+await evaluate("document.querySelector('#status')?.textContent"));}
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
 import runpy
 from mission_exchange import now
 base=runpy.run_path('video_tatil/tests/test_network_adjustment.py')['fixture']()
 base.update(project_name='Mapa sintético',imported_at=now())
 from tests.test_missions import seed_map,prepare,evidence,result_zip
 editor=seed_map(Path(temp)/'map')
 _,mission,_=prepare(state.missions,editor.geojson())
 execution=evidence(mission);state.missions.receive(result_zip(mission,execution),False)
 with state.missions.db() as db:state.missions.put(db,'base',base)
 server=ThreadingHTTPServer(('127.0.0.1',8894),Handler);server.daemon_threads=True;server.state=state
 try:server.serve_forever()
 finally:state.pool.shutdown(wait=True);server.server_close()
`;
const service=spawn(path.join(root,'video_tatil/.venv/Scripts/python.exe'),['-X','utf8','-c',python],{cwd:root,env:{...process.env,PYTHONPATH:path.join(root,'video_tatil')},windowsHide:true,stdio:'pipe'});
let serviceLog='';service.stderr.on('data',d=>serviceLog+=d.toString());
try{
 for(let n=0;n<120;n++){try{if((await fetch('http://127.0.0.1:8894/api/status')).ok)break;}catch{}await pause(100);if(n===119)throw Error(serviceLog);}
 let targets;for(let n=0;n<80;n++){try{targets=await(await fetch('http://127.0.0.1:9243/json/list')).json();break;}catch{await pause(100);}}
 assert(targets?.length,'Browser não iniciou');socket=new WebSocket(targets.find(x=>x.type==='page').webSocketDebuggerUrl);
 socket.addEventListener('message',event=>{const r=JSON.parse(event.data);if(r.id){const p=pending.get(r.id);if(p){clearTimeout(p.timer);pending.delete(r.id);r.error?p.reject(Error(r.error.message)):p.resolve(r.result);}}else if(r.method==='Page.javascriptDialogOpening'){command('Page.handleJavaScriptDialog',{accept:true}).catch(()=>{});}else if(r.method==='Runtime.exceptionThrown')errors.push(r.params.exceptionDetails.exception?.description||r.params.exceptionDetails.text);});
 await new Promise((resolve,reject)=>{socket.addEventListener('open',resolve,{once:true});socket.addEventListener('error',reject,{once:true});});
 await command('Page.enable');await command('Runtime.enable');await command('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:out});await command('Emulation.setDeviceMetricsOverride',{width:1360,height:950,deviceScaleFactor:1,mobile:false});

 await command('Page.navigate',{url:'http://127.0.0.1:8894/'});
 await until("document.querySelectorAll('#content article').length===6");
 assert.equal(await evaluate("document.querySelectorAll('.workflow-nav [data-workflow-step]').length"),7);
 await screenshot('inicio.png');
 await command('Page.navigate',{url:'http://127.0.0.1:8894/missions?step=base'});
 await until("document.querySelector('#base-select')?.options.length===2 && document.body.dataset.workflowStage==='base'");
 assert.equal(await evaluate("getComputedStyle(document.querySelector('#segment-card')).display"),'none');
 await command('Page.navigate',{url:'http://127.0.0.1:8894/workflow?step=network'});
 await until("document.querySelector('#edge')?.options.length===5");
 await fill('#length',11);await fill('#source','Trena sintética');await click('#add');
 await click('#solve');await until("document.querySelector('#proposal')?.hidden===false");
 assert.equal(await evaluate("document.querySelectorAll('#overlay .new-line').length"),4);
 await screenshot('proposta.png');
 await click('#suggest');await until("document.querySelectorAll('[data-route]').length===1");
 await click('[data-route]');await until("document.querySelector('#mission-title')?.value==='Circuito sugerido · conferir em campo'");
 assert.equal(await evaluate("document.querySelector('#traversal-mode').value"),'sequence');
 await screenshot('circuito.png');
 // Explicitly allow leaving this synthetic unsaved draft for the remaining checks.
 await evaluate('window.onbeforeunload=null');
 await command('Page.navigate',{url:'http://127.0.0.1:8894/workflow?step=library'});
 await until("document.querySelector('#filter')!==null");
 await fill('#filter','224');
 assert.equal(await evaluate("[...document.querySelectorAll('tr[data-segment]')].filter(x=>!x.hidden).length"),2);
 await screenshot('biblioteca.png');
 const missionData=await(await fetch('http://127.0.0.1:8894/api/missions')).json();
 await command('Page.navigate',{url:'http://127.0.0.1:8894/missions?execution='+missionData.executions[0].id});
 await until("document.querySelector('.record-draft')!==null");await click('.record-draft');
 await until("document.querySelector('.record-editor')?.hidden===false");await click('.record-save');
 await until("document.querySelector('.record-status')?.textContent.includes('Revisão local preservada')");
 assert(await evaluate("document.querySelector('.record-preview').disabled"));
 await command('Page.navigate',{url:'http://127.0.0.1:8894/workflow?step=library'});await until("document.querySelector('[data-record]')!==null");await fill('#filter','224');

 const status=await(await fetch('http://127.0.0.1:8894/api/status')).json();
 const headers={'Content-Type':'application/json','X-Local-Token':status.token,'Origin':'http://127.0.0.1:8894'};
 const post=async(url,body)=>{const r=await fetch('http://127.0.0.1:8894'+url,{method:'POST',headers,body:JSON.stringify(body)});const j=await r.json();assert(r.ok,JSON.stringify(j));return j;};
 const mission=await post('/api/filming/mission',{title:'Circulação do Bloco P',route_kind:'circuit',base_id:'base'});
 const sample=await import('node:fs/promises').then(fs=>fs.readFile(path.join(root,'output/contrato-caminhada-v1/synthetic-source.mp4')));
 const upload=await(await fetch('http://127.0.0.1:8894/api/upload?name=synthetic.mp4',{method:'POST',headers:{'X-Local-Token':status.token},body:sample})).json();
 const execution=await post('/api/filming/'+mission.id+'/receive',{uploads:[upload.upload],capture_date:'2026-11-09',note:'Teste sintético'});
 assert.equal(execution.telemetry,null);assert.equal(execution.closure_confirmed,null);
 await command('Page.navigate',{url:'http://127.0.0.1:8894/filming?mission='+mission.id});
 await until("document.querySelectorAll('#executions video').length===1");
 assert(await evaluate("document.querySelector('#context').textContent.includes('retorno ao mesmo ponto')"));
 const mediaResponse=await fetch('http://127.0.0.1:8894/filming-media/'+execution.id+'/0');assert.equal(Buffer.compare(Buffer.from(await mediaResponse.arrayBuffer()),sample),0);
 await screenshot('filmagem-importada.png');
 await command('Page.navigate',{url:'http://127.0.0.1:8894/workflow?step=library'});await until("document.querySelector('#filter')!==null");
 assert(await evaluate("document.querySelector('#content').textContent.includes('Circulação do Bloco P')"));
 await command('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
 assert(await evaluate('document.documentElement.scrollWidth<=window.innerWidth+1'));await screenshot('biblioteca-mobile.png');
 assert.deepEqual(errors,[]);const proof={ok:true,checks:['six-stage-home','base-isolated','network-proposal','overlay','cycle-suggestion-to-mission','versioned-library','mobile-layout'],syntheticOnly:true};await writeFile(path.join(out,'verification.json'),JSON.stringify(proof,null,2));console.log(JSON.stringify(proof));

}finally{
 if(socket?.readyState===WebSocket.OPEN){await command('Browser.close').catch(()=>{});socket.close();}browser.kill();
 try{const state=await(await fetch('http://127.0.0.1:8894/api/status')).json();await fetch('http://127.0.0.1:8894/api/shutdown',{method:'POST',headers:{'X-Local-Token':state.token,'Origin':'http://127.0.0.1:8894'}});}catch{}
 await pause(300);service.kill();
}

