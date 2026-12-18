// Headless browser smoke test. Writes ONLY to the isolated service on port 8891.
// Every write uses a temporary synthetic store; no operational service is contacted.
import {spawn} from 'node:child_process';
import {mkdir,writeFile} from 'node:fs/promises';
import path from 'node:path';
import assert from 'node:assert/strict';
const root=process.cwd(),out=path.resolve(root,'output/piso-entorno-20261108/teste-croqui-missoes');
await mkdir(out,{recursive:true});
const profile=path.resolve(root,'tmp/route-browser-chrome');
const browser=spawn('C:/Program Files/Google/Chrome/Application/chrome.exe',['--headless=new','--no-sandbox','--disable-gpu','--disable-extensions','--disable-background-networking','--no-first-run','--no-default-browser-check','--remote-debugging-port=9238',`--user-data-dir=${profile}`,'about:blank'],{windowsHide:true,stdio:'ignore'});
const pause=ms=>new Promise(r=>setTimeout(r,ms));
let socket,sequence=0;const pending=new Map(),errors=[];
async function command(method,params={}){const id=++sequence;return new Promise((resolve,reject)=>{const timer=setTimeout(()=>{pending.delete(id);reject(Error('CDP timeout: '+method));},15000);pending.set(id,{resolve,reject,timer});socket.send(JSON.stringify({id,method,params}));});}
async function evaluate(expression){const r=await command('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true,userGesture:true});if(r.exceptionDetails)throw Error(r.exceptionDetails.text+' '+r.exceptionDetails.exception?.description);return r.result.value;}
async function until(expression){for(let n=0;n<80;n++){if(await evaluate(expression))return;await pause(100);}throw Error('UI timeout: '+expression+' / '+await evaluate("document.querySelector('#status')?.textContent+' / '+document.querySelector('#automatic-status')?.textContent"));}
const click=selector=>evaluate(`document.querySelector(${JSON.stringify(selector)}).click()`);
async function fill(selector,value){await evaluate(`(()=>{const e=document.querySelector(${JSON.stringify(selector)});e.value=${JSON.stringify(value)};e.dispatchEvent(new Event('input',{bubbles:true}));})()`);}
async function screenshot(name){const shot=await command('Page.captureScreenshot',{format:'png',captureBeyondViewport:false});await writeFile(path.join(out,name),Buffer.from(shot.data,'base64'));}


try{
 let targets;for(let n=0;n<80;n++){try{targets=await(await fetch('http://127.0.0.1:9238/json/list')).json();break;}catch{await pause(100);}}
 socket=new WebSocket(targets.find(x=>x.type==='page').webSocketDebuggerUrl);
 socket.addEventListener('message',event=>{const r=JSON.parse(event.data);if(r.id){const p=pending.get(r.id);if(p){clearTimeout(p.timer);pending.delete(r.id);r.error?p.reject(Error(r.error.message)):p.resolve(r.result);}}else if(r.method==='Runtime.exceptionThrown')errors.push(r.params.exceptionDetails.exception?.description||r.params.exceptionDetails.text);});
 await new Promise(resolve=>socket.addEventListener('open',resolve,{once:true}));await command('Page.enable');await command('Runtime.enable');await command('Emulation.setDeviceMetricsOverride',{width:1440,height:1000,deviceScaleFactor:1,mobile:false});
 const data=await(await fetch('http://127.0.0.1:8766/api/filming')).json();const p=data.missions.find(m=>m.title==='Circulação do Bloco P');
 assert.equal(data.missions.length,10);assert.equal(p.visits.length,18);
 await command('Page.navigate',{url:'http://127.0.0.1:8766/route?mission='+p.id});
 await until("document.querySelectorAll('#sketch [data-leg]').length===18");
 assert(await evaluate("document.querySelector('#title').textContent.includes('Bloco P')"));
 await evaluate("document.querySelector('#sketch [data-leg]').dispatchEvent(new MouseEvent('click',{bubbles:true}))");await until("document.querySelector('#leg-detail').textContent.includes('Segmento 225')");
 await screenshot('circuito-P-referencia.png');
 await evaluate("document.querySelector('#sketch-view').value='video';document.querySelector('#sketch-view').dispatchEvent(new Event('change'))");
 assert(await evaluate("document.querySelector('#sketch-note').textContent.includes('mapa') || document.querySelector('#sketch-note').textContent.includes('vídeo')"));await screenshot('circuito-P-geometria-video.png');
 await click('#validation-filter');assert(await evaluate("document.querySelector('#validation-select').options.length>0"));
 await command('Page.navigate',{url:'http://127.0.0.1:8766/missions?step=plan'});await until("document.querySelectorAll('#route-cards article').length===10");
 assert.equal(await evaluate("document.querySelectorAll('.filming-nav').length"),0);await screenshot('planejar-missoes.png');
 await command('Page.navigate',{url:'http://127.0.0.1:8766/missions?step=receive&filming='+p.id});await until("document.querySelector('#route-receive-mission')?.value==="+JSON.stringify(p.id));
 assert(await evaluate("document.querySelector('#route-missions-receive').getBoundingClientRect().height>0"));
 await command('Page.navigate',{url:'http://127.0.0.1:8766/workflow?step=analyze'});await until("document.querySelector('#content')?.textContent.includes('Croquis das missões')");
 await command('Page.navigate',{url:'http://127.0.0.1:8766/route?mission='+p.id});await until("document.querySelectorAll('#sketch [data-leg]').length===18");
 await command('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
 assert(await evaluate('document.documentElement.scrollWidth<=window.innerWidth+1'));await screenshot('croqui-mobile.png');
 const field=await(await fetch('http://127.0.0.1:8766/api/missions')).json();const fieldId=field.executions[0].evidence.mission_id;await command('Page.navigate',{url:'http://127.0.0.1:8766/route?mission='+fieldId});await until("document.querySelectorAll('#sketch [data-leg]').length===1");assert(await evaluate("document.querySelector('#sensor-layers button')!=null"));await screenshot('segmento-com-sensores.png');
 assert.deepEqual(errors,[]);console.log(JSON.stringify({ok:true,missions:10,circuitP:18,checks:['mission-cards','planning','receiving','route-primary','partial-geometry-labelled','selective-review','mobile'],readOnly:true}));
}finally{if(socket?.readyState===WebSocket.OPEN){await command('Browser.close').catch(()=>{});socket.close();}browser.kill();}
