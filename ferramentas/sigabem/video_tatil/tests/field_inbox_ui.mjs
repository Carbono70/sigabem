import {spawn} from 'node:child_process';
import {mkdir,writeFile} from 'node:fs/promises';
import path from 'node:path';
import assert from 'node:assert/strict';
const root=process.cwd(),out=path.join(root,'output/compatibilidade-campo-20261107/ui');await mkdir(out,{recursive:true});
const browser=spawn('C:/Program Files/Google/Chrome/Application/chrome.exe',['--headless=new','--no-sandbox','--disable-gpu','--disable-extensions','--disable-background-networking','--no-first-run','--remote-debugging-port=9238',`--user-data-dir=${path.join(root,'tmp/inbox-browser-profile')}`,'about:blank'],{windowsHide:true,stdio:'ignore'});
let socket,sequence=0;const pending=new Map(),errors=[],pause=ms=>new Promise(r=>setTimeout(r,ms));
function command(method,params={}){const id=++sequence;return new Promise((resolve,reject)=>{const timer=setTimeout(()=>reject(Error('CDP timeout '+method)),20000);pending.set(id,{resolve,reject,timer});socket.send(JSON.stringify({id,method,params}));});}
async function evaluate(expression){const r=await command('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});if(r.exceptionDetails)throw Error(r.exceptionDetails.exception?.description||r.exceptionDetails.text);return r.result.value;}
async function until(expression){for(let i=0;i<120;i++){if(await evaluate(expression))return;await pause(100);}throw Error('UI timeout '+expression);}
const click=selector=>evaluate(`document.querySelector(${JSON.stringify(selector)}).click()`);
async function shot(name){const r=await command('Page.captureScreenshot',{format:'png'});await writeFile(path.join(out,name),Buffer.from(r.data,'base64'));}
try{
 let targets;for(let i=0;i<100;i++){try{targets=await(await fetch('http://127.0.0.1:9238/json/list')).json();break;}catch{await pause(100);}}
 assert(targets?.length);socket=new WebSocket(targets.find(t=>t.type==='page').webSocketDebuggerUrl);
 socket.addEventListener('message',e=>{const r=JSON.parse(e.data);if(r.id){const p=pending.get(r.id);if(p){clearTimeout(p.timer);pending.delete(r.id);r.error?p.reject(Error(r.error.message)):p.resolve(r.result);}}else if(r.method==='Runtime.exceptionThrown')errors.push(r.params.exceptionDetails.exception?.description||r.params.exceptionDetails.text);});
 await new Promise((res,rej)=>{socket.addEventListener('open',res,{once:true});socket.addEventListener('error',rej,{once:true});});
 await command('Page.enable');await command('Runtime.enable');await command('Emulation.setDeviceMetricsOverride',{width:1360,height:1100,deviceScaleFactor:1,mobile:false});
 await command('Page.navigate',{url:'http://127.0.0.1:8877/analysis'});
 await until("document.querySelectorAll('.inbox-row').length===4");
 assert.equal(await evaluate("document.querySelectorAll('[data-file]:checked').length"),1);
 assert(await evaluate("document.querySelector('.inbox-directory').textContent.includes('medidas-campo')"));
 await shot('pasta-padrao.png');
 await evaluate("for(const e of document.querySelectorAll('[data-file]'))e.checked=true");
 await click('[data-prepare]');await until("!!document.querySelector('[data-receive]') && !document.querySelector('[data-receive]').disabled");
 assert(await evaluate("document.querySelector('.inbox-preview').textContent.includes('File is not a zip file')"));
 await click('[data-receive]');await until("document.querySelector('.inbox-status').textContent.includes('Arquivos válidos recebidos')");
 assert(await evaluate("document.querySelector('.inbox-preview').textContent.includes('1 repetida(s)')"));
 await click('.inbox-preview [data-open]');await until("!!document.querySelector('#review-form')");
 assert(await evaluate("location.pathname==='/missions' && location.search.includes('execution=') && !document.querySelector('#tab-returns').hidden"));
 await evaluate("document.querySelector('#execution-detail').scrollIntoView()");await shot('coleta-para-analise.png');
 await command('Page.navigate',{url:'http://127.0.0.1:8877/analysis'});await until("document.querySelectorAll('.inbox-row').length===4");
 const doc=await command('DOM.getDocument');const input=await command('DOM.querySelector',{nodeId:doc.root.nodeId,selector:'#video'});
 await command('DOM.setFileInputFiles',{nodeId:input.nodeId,files:[path.join(root,'output/melhorias-vistoria-20261106/fixtures/retorno-exemplo.zip')]});
 await until("!!document.querySelector('[data-receive]') && !document.querySelector('[data-receive]').disabled");
 assert(await evaluate("document.querySelector('.inbox-preview').textContent.includes('já recebido')"));
 await click('[data-video]');await until("document.querySelector('#filename').textContent==='camera.mp4' && !document.querySelector('#start').disabled");
 assert.equal(await evaluate("document.querySelector('#video').required"),false);
 await command('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
 assert(await evaluate('document.documentElement.scrollWidth<=window.innerWidth+1'),'Mobile overflow');await shot('pasta-mobile.png');
 assert.deepEqual(errors,[]);
 const result={ok:true,checks:['default-folder','possible-duplicates','independent-invalid-zip','receive-and-deduplicate','open-execution-from-analysis','zip-in-video-input','local-video','responsive'],screenshots:out};
 await writeFile(path.join(out,'verification.json'),JSON.stringify(result,null,2));console.log(JSON.stringify(result));
}finally{if(socket?.readyState===WebSocket.OPEN){await command('Browser.close').catch(()=>{});socket.close();}browser.kill();}
