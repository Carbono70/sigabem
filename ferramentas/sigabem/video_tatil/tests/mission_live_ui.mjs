// Read-only production check: UI selection is not saved or issued.
import {spawn} from 'node:child_process';
import {mkdir,writeFile} from 'node:fs/promises';
import path from 'node:path';
import assert from 'node:assert/strict';
const root=process.cwd(),out=path.resolve('output/contrato-missoes-v2-modulo2/ui');await mkdir(out,{recursive:true});
const browser=spawn('C:/Program Files/Google/Chrome/Application/chrome.exe',['--headless=new','--no-sandbox','--disable-gpu','--no-first-run','--remote-debugging-port=9231',`--user-data-dir=${path.resolve('tmp/mission-live-ui')}`,'about:blank'],{windowsHide:true,stdio:'ignore'});
const sleep=ms=>new Promise(r=>setTimeout(r,ms));let socket,n=0;const pending=new Map(),errors=[],posts=[];
function cmd(method,params={}){return new Promise((resolve,reject)=>{const id=++n;const timer=setTimeout(()=>reject(Error('Timeout '+method)),15000);pending.set(id,{resolve,reject,timer});socket.send(JSON.stringify({id,method,params}));});}
async function evaluate(expression){const r=await cmd('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});if(r.exceptionDetails)throw Error(r.exceptionDetails.exception?.description||'Evaluation error');return r.result.value;}
async function until(expression){for(let k=0;k<120;k++){if(await evaluate(expression))return;await sleep(100);}throw Error('UI timeout '+expression);}
async function screenshot(name){const r=await cmd('Page.captureScreenshot',{format:'png'});await writeFile(path.join(out,name),Buffer.from(r.data,'base64'));}
try{
 let targets;for(let k=0;k<80;k++){try{targets=await(await fetch('http://127.0.0.1:9231/json/list')).json();break;}catch{await sleep(100);}}
 socket=new WebSocket(targets.find(t=>t.type==='page').webSocketDebuggerUrl);await new Promise(r=>socket.addEventListener('open',r,{once:true}));
 socket.addEventListener('message',e=>{const r=JSON.parse(e.data);if(r.id){const p=pending.get(r.id);if(p){clearTimeout(p.timer);pending.delete(r.id);r.error?p.reject(Error(r.error.message)):p.resolve(r.result);}}if(r.method==='Runtime.exceptionThrown')errors.push(r.params.exceptionDetails.text);if(r.method==='Network.requestWillBeSent'&&r.params.request.method==='POST')posts.push(r.params.request.url);});
 await cmd('Page.enable');await cmd('Runtime.enable');await cmd('Network.enable');await cmd('Emulation.setDeviceMetricsOverride',{width:1360,height:950,deviceScaleFactor:1,mobile:false});
 await cmd('Page.navigate',{url:'http://127.0.0.1:8766/'});await until("document.querySelectorAll('[data-collection]').length===14");
 const before=await(await fetch('http://127.0.0.1:8766/api/missions')).json();
 await evaluate("document.querySelector('#segment-search').value='260';document.querySelector('#segment-search').dispatchEvent(new Event('input'));document.querySelector('#select-all-tactile').click()");
 const base=await(await fetch('http://127.0.0.1:8766/api/missions/base/'+before.bases[0].id)).json();const tactile=base.segments.filter(s=>s.attributes.piso_tatil===true).length;
 assert.equal(await evaluate("document.querySelectorAll('[data-context-id]').length"),tactile);
 assert.equal(await evaluate("document.querySelectorAll('#segments input').length"),1);
 await screenshot('preparacao-base-real-desktop.png');
 await evaluate("document.querySelector('#collection-options').scrollIntoView({block:'center'})");await screenshot('opcoes-coleta-desktop.png');
 await cmd('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
 await evaluate("document.querySelector('#collection-options').scrollIntoView({block:'start'})");await screenshot('opcoes-coleta-mobile.png');assert(await evaluate('document.documentElement.scrollWidth<=innerWidth+1'));
 const after=await(await fetch('http://127.0.0.1:8766/api/missions')).json();assert.deepEqual(after.missions,before.missions);assert.deepEqual(after.executions,before.executions);
 assert.deepEqual(posts.filter(p=>!p.endsWith('/repository/status')),[]);assert.deepEqual(errors,[]);
 console.log(JSON.stringify({ok:true,all_tactile:tactile,filtered_visible:1,mutations:0,screenshots:out}));
}finally{if(socket?.readyState===WebSocket.OPEN){await cmd('Browser.close').catch(()=>{});socket.close();}browser.kill();}
