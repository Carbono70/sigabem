// Headless browser smoke test. Writes ONLY to the isolated service on port 8891.
// Every write uses a temporary synthetic store; no operational service is contacted.
import {spawn} from 'node:child_process';
import {mkdir,writeFile} from 'node:fs/promises';
import path from 'node:path';
import assert from 'node:assert/strict';
const root=process.cwd(),out=path.resolve(root,'output/contrato-caminhada-v1/prova-app-66cc813/ui');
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
 fixtures=Path('field_assistant/results-walking-66cc813')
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
 await until("document.querySelector('#inbox')?.children.length===5");
 for(let i=0;i<5;i++){
   await click(`#inbox button:nth-child(${i+1})`);await until("document.querySelector('#preview').textContent.includes('1 novas')");
   await click('#preview button');await until(`document.querySelectorAll('#executions button').length===${i+1}`);
 }
 const data=await(await fetch('http://127.0.0.1:8891/api/walking')).json();assert.equal(data.executions.length,5);
 for(let i=0;i<5;i++){
   const oldSrc=await evaluate("document.querySelector('#detail video')?.src||''"); await click(`#executions button:nth-child(${i+1})`);await until(`document.querySelector('#detail video')?.src!==${JSON.stringify(oldSrc)} && document.querySelector('#detail video')?.readyState>=1`);
   assert.equal(await evaluate("document.querySelector('video').duration"),6);
   await evaluate("document.querySelector('video').muted=true;document.querySelector('video').play()");
   await until("document.querySelector('video').currentTime>.2");
   await evaluate("document.querySelector('video').pause()");
   await evaluate("[...document.querySelectorAll('#detail button')].find(b=>b.textContent.includes('Encerramento')).click()");
   await until("document.querySelector('video').currentTime>=5.9");
 }
 assert(await evaluate("[...document.querySelectorAll('#executions button')].some(b=>b.textContent.includes('parcial'))"));
 await evaluate("[...document.querySelectorAll('#executions button')].find(b=>b.textContent.includes('parcial')).click()");
 await until("document.querySelector('#detail').textContent.includes('Bloqueado')");await screenshot('partial-blocked.png');
 const photoId=data.executions.find(e=>e.mission_title.includes('general_circulation aberto')).id;
   await evaluate("[...document.querySelectorAll('#executions button')].find(b=>b.textContent.includes('general_circulation aberto')).click()");
 await until("document.querySelector('#detail img')?.naturalWidth>0");await screenshot('photo-event.png');
 assert.deepEqual(errors,[]);const proof={ok:true,appVersion:'66cc813',realAppExportSyntheticMedia:true,received:5,checks:['five-local-previews-and-receipts','five-videos-play-and-seek-6s','partial-blockage-visible','photo-decodes-in-browser','no-browser-exceptions'],screenshots:out};await writeFile(path.join(out,'verification.json'),JSON.stringify(proof,null,2));console.log(JSON.stringify(proof));
}finally{
 if(socket?.readyState===WebSocket.OPEN){await command('Browser.close').catch(()=>{});socket.close();}browser.kill();
 try{const state=await(await fetch('http://127.0.0.1:8891/api/status')).json();await fetch('http://127.0.0.1:8891/api/shutdown',{method:'POST',headers:{'X-Local-Token':state.token,'Origin':'http://127.0.0.1:8891'}});}catch{}
 await pause(300);service.kill();
}


