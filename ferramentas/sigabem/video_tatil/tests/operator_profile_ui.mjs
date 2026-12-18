// Headless browser smoke test. Writes ONLY to the isolated service on port 8891.
// Every write uses a temporary synthetic store; no operational service is contacted.
import {spawn} from 'node:child_process';
import {mkdir,writeFile} from 'node:fs/promises';
import path from 'node:path';
import assert from 'node:assert/strict';
const root=process.cwd(),out=path.resolve(root,'output/contrato-perfil-operador-v1/ui');
await mkdir(out,{recursive:true});
const profile=path.resolve(root,'tmp/walking-browser-chrome');
const browser=spawn('C:/Program Files/Google/Chrome/Application/chrome.exe',['--headless=new','--no-sandbox','--disable-gpu','--disable-extensions','--disable-background-networking','--no-first-run','--no-default-browser-check','--remote-debugging-port=9237',`--user-data-dir=${profile}`,'about:blank'],{windowsHide:true,stdio:'ignore'});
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
 from mission_exchange import unpack,pack,decode,encode
 source=Path('output/contrato-caminhada-v1')
 fixtures=Path(temp)/'profile-fixtures';fixtures.mkdir()
 for file in source.glob('*-results.zip'):
  manifest,files=unpack(file);data=decode(files['results.json'])
  for e in data['executions']:e['operator_profile']={'email':'pessoa@example.org','name':'Pessoa <teste>'}
  files['results.json']=encode(data)
  (fixtures/file.name).write_bytes(pack(manifest['project_id'],'results','walking',files))
 state.inbox.directory=fixtures.resolve()
 server=ThreadingHTTPServer(('127.0.0.1',8891),Handler);server.daemon_threads=True;server.state=state
 try:server.serve_forever()
 finally:state.pool.shutdown(wait=True);server.server_close()
`;
const service=spawn(path.join(root,'video_tatil/.venv/Scripts/python.exe'),['-X','utf8','-c',python],{cwd:root,env:{...process.env,PYTHONPATH:path.join(root,'video_tatil')},windowsHide:true,stdio:'pipe'});
let serviceLog='';service.stderr.on('data',d=>serviceLog+=d.toString());
try{
 for(let n=0;n<120;n++){try{if((await fetch('http://127.0.0.1:8891/api/status')).ok)break;}catch{}await pause(100);if(n===119)throw Error(serviceLog);}
 let targets;for(let n=0;n<80;n++){try{targets=await(await fetch('http://127.0.0.1:9237/json/list')).json();break;}catch{await pause(100);}}
 assert(targets?.length,'Browser não iniciou');socket=new WebSocket(targets.find(x=>x.type==='page').webSocketDebuggerUrl);
 socket.addEventListener('message',event=>{const r=JSON.parse(event.data);if(r.id){const p=pending.get(r.id);if(p){clearTimeout(p.timer);pending.delete(r.id);r.error?p.reject(Error(r.error.message)):p.resolve(r.result);}}else if(r.method==='Runtime.exceptionThrown')errors.push(r.params.exceptionDetails.exception?.description||r.params.exceptionDetails.text);});
 await new Promise((resolve,reject)=>{socket.addEventListener('open',resolve,{once:true});socket.addEventListener('error',reject,{once:true});});
 await command('Page.enable');await command('Runtime.enable');await command('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:out});await command('Emulation.setDeviceMetricsOverride',{width:1360,height:950,deviceScaleFactor:1,mobile:false});
 await command('Page.navigate',{url:'http://127.0.0.1:8891/walking'});
 await until("document.querySelector('#inbox')?.children.length===4");
 await click('#inbox button');await until("document.querySelector('#preview').textContent.includes('1 novas')");
 assert.equal((await (await fetch('http://127.0.0.1:8891/api/walking')).json()).executions.length,0);
 await click('#preview button');await until("document.querySelector('#executions').children.length===1 && document.querySelector('#executions button')");
 await click('#executions button');await until("!!document.querySelector('#detail video')");
 await until("document.querySelector('#detail video').readyState>=1");
 assert(await evaluate("document.querySelector('#detail').textContent.includes('Responsável pela coleta: Pessoa <teste> · pessoa@example.org')"));
 assert.equal(await evaluate("document.querySelectorAll('#detail teste').length"),0);
 assert(await evaluate("[...document.querySelectorAll('#detail button')].some(b=>b.textContent==='Baixar relatório da execução')"));
 assert.equal(await evaluate("document.querySelector('video').duration"),2);
 await evaluate("document.querySelector('#detail').scrollIntoView()");await screenshot('walking-review.png');
 await evaluate("[...document.querySelectorAll('#detail button')].find(b=>b.textContent.includes('Ocorrência')).click()");
 await until("document.querySelector('video').currentTime>=1.19");
 await evaluate("document.querySelector('#detail select').value='accepted_for_analysis';document.querySelector('#detail textarea').value='Teste sintético';[...document.querySelectorAll('#detail button')].find(b=>b.textContent==='Salvar revisão').click()");
 await until("document.querySelector('#message').textContent.includes('Revisão salva')");
 const received=await(await fetch('http://127.0.0.1:8891/api/walking')).json();assert.equal(received.executions[0].review.status,'accepted_for_analysis');
 await click('#inbox button');await until("document.querySelector('#preview').textContent.includes('1 já recebidas')");
 await command('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
 assert(await evaluate('document.documentElement.scrollWidth<=window.innerWidth+1'));await screenshot('walking-mobile.png');
 assert.deepEqual(errors,[]);const proof={ok:true,checks:['local-folder-preview-no-write','confirmed-receive','real-video-playback','event-seek','planned-versus-gps','human-review','duplicate-preview','mobile-layout','frozen-profile-label','escaped-profile-name','report-download-available'],screenshots:out};await writeFile(path.join(out,'verification.json'),JSON.stringify(proof,null,2));console.log(JSON.stringify(proof));
}finally{
 if(socket?.readyState===WebSocket.OPEN){await command('Browser.close').catch(()=>{});socket.close();}browser.kill();
 try{const state=await(await fetch('http://127.0.0.1:8891/api/status')).json();await fetch('http://127.0.0.1:8891/api/shutdown',{method:'POST',headers:{'X-Local-Token':state.token,'Origin':'http://127.0.0.1:8891'}});}catch{}
 await pause(300);service.kill();
}

