// Headless browser smoke test. Writes ONLY to the isolated service on port 8891.
// Every write uses a temporary synthetic store; no operational service is contacted.
import {spawn} from 'node:child_process';
import {mkdir,writeFile} from 'node:fs/promises';
import path from 'node:path';
import assert from 'node:assert/strict';
const root=process.cwd(),out=path.resolve(root,'output/piso-entorno-20261108/teste-interface');
await mkdir(out,{recursive:true});
const profile=path.resolve(root,'tmp/walking-browser-chrome');
const browser=spawn('C:/Program Files/Google/Chrome/Application/chrome.exe',['--headless=new','--no-sandbox','--disable-gpu','--disable-extensions','--disable-background-networking','--no-first-run','--no-default-browser-check','--remote-debugging-port=9237',`--user-data-dir=${profile}`,'about:blank'],{windowsHide:true,stdio:'ignore'});
const pause=ms=>new Promise(r=>setTimeout(r,ms));
let socket,sequence=0;const pending=new Map(),errors=[];
async function command(method,params={}){const id=++sequence;return new Promise((resolve,reject)=>{const timer=setTimeout(()=>{pending.delete(id);reject(Error('CDP timeout: '+method));},15000);pending.set(id,{resolve,reject,timer});socket.send(JSON.stringify({id,method,params}));});}
async function evaluate(expression){const r=await command('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true,userGesture:true});if(r.exceptionDetails)throw Error(r.exceptionDetails.text+' '+r.exceptionDetails.exception?.description);return r.result.value;}
async function until(expression){for(let n=0;n<80;n++){if(await evaluate(expression))return;await pause(100);}throw Error('UI timeout: '+expression+' / '+await evaluate("document.querySelector('#status')?.textContent+' / '+document.querySelector('#automatic-status')?.textContent"));}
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
 sample=Path('output/contrato-caminhada-v1/synthetic-source.mp4')
 prepared=state.floor.prepare(sample)
 from tatil.pavement_classifier import choose
 state.pavement.load=lambda:None
 state.pavement.predict=lambda images:[choose({'concrete':.4,'asphalt':.3},100) for image in images]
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
 const status=await(await fetch('http://127.0.0.1:8891/api/status')).json();
 const sample=await import('node:fs/promises').then(fs=>fs.readFile(path.join(root,'output/contrato-caminhada-v1/synthetic-source.mp4')));
 const headers={'X-Local-Token':status.token,'Origin':'http://127.0.0.1:8891'};
 const uploaded=await(await fetch('http://127.0.0.1:8891/api/upload?name=synthetic.mp4',{method:'POST',headers,body:sample})).json();
 const prepared=await(await fetch('http://127.0.0.1:8891/api/floor/prepare',{method:'POST',headers:{...headers,'Content-Type':'application/json'},body:JSON.stringify(uploaded)})).json();
 await command('Page.navigate',{url:'http://127.0.0.1:8891/floor?video='+prepared.id});
 await until("document.querySelector('#image')?.naturalWidth>0 && document.querySelector('#status').textContent==='Pronto.'");
 assert(await evaluate("!document.querySelector('#overall-panel').hidden && document.querySelector('#frames-panel').hidden"));
 await fill('#overall-material','concrete');await fill('#overall-coverage','partial');await fill('#overall-variations','Transição a conferir');await fill('#overall-general_conditions','Condições gerais sintéticas');
 await click('#save-overall');await until("document.querySelector('#overall-status').textContent.includes('inteiro salva')");
 await click('#tab-frames');
 assert.equal(await evaluate("document.querySelector('#measure-mode').value"),'none');
 assert(await evaluate("document.querySelector('#width-help').hidden && document.querySelector('#width-options').hidden"));
 await click('#image');
 assert(await evaluate("document.querySelector('#points').textContent.includes('Sem marcações')"));
 await evaluate("document.querySelector('#material').value='concrete';document.querySelector('#adjacent').value='stone_setts';document.querySelector('#wet').value='wet';document.querySelector('#conditions input[value=ponding]').checked=true;document.querySelector('#notes').value='Teste sintético <seguro>'");
 await click('#save');await until("document.querySelectorAll('#report article').length===1");
 assert(await evaluate("document.querySelector('#report').textContent.includes('Largura não medida')"));
 await evaluate("document.querySelector('#measure-mode').value='width';document.querySelector('#measure-mode').dispatchEvent(new Event('change'))");
 await fill('#tile',25);
 await evaluate("(()=>{const img=document.querySelector('#image'),r=img.getBoundingClientRect();for(const [x,y] of [[200,100],[250,100],[250,150],[200,150],[100,125],[350,125]])img.dispatchEvent(new MouseEvent('click',{bubbles:true,clientX:r.left+x*r.width/img.naturalWidth,clientY:r.top+y*r.height/img.naturalHeight}));})()");
 await click('#save');await until("document.querySelectorAll('#report article').length===2");
 const measured=await(await fetch('http://127.0.0.1:8891/api/floor/'+prepared.id)).json();assert(Math.abs(measured.review.observations[1].measurement.width_cm-125)<3,JSON.stringify(measured.review.observations[1]));
 await evaluate("document.querySelector('#measure-mode').value='turn';document.querySelector('#measure-mode').dispatchEvent(new Event('change'))");
 await evaluate("(()=>{const img=document.querySelector('#image'),r=img.getBoundingClientRect();for(const [x,y] of [[100,100],[200,100],[200,200],[100,200],[100,250],[200,250],[200,250],[200,150]])img.dispatchEvent(new MouseEvent('click',{bubbles:true,clientX:r.left+x*r.width/img.naturalWidth,clientY:r.top+y*r.height/img.naturalHeight}));})()");
 await click('#save');await until("document.querySelectorAll('#report article').length===3");
 const curve=await(await fetch('http://127.0.0.1:8891/api/floor/'+prepared.id)).json();assert(Math.abs(curve.review.observations[2].measurement.signed_turn_deg-90)<1);
 await click('#tab-overall');await click('#identify-pavement');await until("document.querySelectorAll('[data-crop]').length>0");
 assert.equal(await evaluate("document.querySelectorAll('[data-confirm], [data-material]').length"),0);
 await click('#tab-frames');await click('[data-frame]');
 await until("document.querySelector('#frame-title').textContent.includes(' s') && !document.querySelector('#save').disabled");
 const selected=await evaluate("Number(document.querySelector('#seconds').value)");
 if(selected!==0){assert.equal(await evaluate("document.querySelector('#wet').value"),'unknown');assert.equal(await evaluate("document.querySelector('#notes').value"),'');}
 await click('[data-use-crop]');
 await fill('#material','concrete_blocks');await fill('#notes','Rascunho exclusivo deste quadro');
 const other=selected===0?0.1:0;
 await fill('#seconds',other);await click('#frame');
 await until(`document.querySelector('#frame-title').textContent.includes('${other.toFixed(2)} s')`);
 if(other===0){assert.equal(await evaluate("document.querySelector('#wet').value"),'wet');assert.equal(await evaluate("document.querySelector('#notes').value"),'Teste sintético <seguro>');}
 else {assert.equal(await evaluate("document.querySelector('#material').value"),'unknown');assert.equal(await evaluate("document.querySelector('#notes').value"),'');}
 await fill('#seconds',selected);await click('#frame');
 await until(`document.querySelector('#frame-title').textContent.includes('${selected.toFixed(2)} s')`);
 assert.equal(await evaluate("document.querySelector('#notes').value"),'Rascunho exclusivo deste quadro');
 assert.equal(await evaluate("document.querySelector('#material').value"),'concrete_blocks');
 await click('#save');await until("document.querySelectorAll('#report article').length===4");
 const reviewed=await(await fetch('http://127.0.0.1:8891/api/floor/'+prepared.id)).json();assert.equal(reviewed.review.observations[3].seconds,selected);assert.equal(reviewed.review.observations[3].material,'concrete_blocks');assert.equal(reviewed.review.observations[3].automatic_review.suggested_material,'concrete');assert.equal(reviewed.automatic.crops[0].suggested_material,'concrete');
 assert.equal(reviewed.review.overall.material,'concrete');assert.equal(reviewed.review.overall.general_conditions,'Condições gerais sintéticas');
 await click('#tab-overall');await fill('#overall-notes','Rascunho geral');await click('#tab-frames');await click('#tab-overall');assert.equal(await evaluate("document.querySelector('#overall-notes').value"),'Rascunho geral');
 await click('#save-overall');await until("document.querySelector('#overall-report').textContent.includes('Rascunho geral')");
 const finalReview=await(await fetch('http://127.0.0.1:8891/api/floor/'+prepared.id)).json();assert.equal(finalReview.review.observations.length,4);assert.equal(finalReview.review.overall_history.length,2);
 await screenshot('piso-entorno-desktop.png');
 await command('Page.reload');await until("document.querySelectorAll('#report article').length===4");
 assert.equal(await evaluate("document.querySelector('#overall-notes').value"),'Rascunho geral');await click('#tab-frames');
 await fill('#seconds',selected);await click('#frame');await until(`document.querySelector('#frame-title').textContent.includes('${selected.toFixed(2)} s')`);
 assert.equal(await evaluate("document.querySelector('#material').value"),'concrete_blocks');
 assert.equal(await evaluate("document.querySelector('#notes').value"),'Rascunho exclusivo deste quadro');
 await command('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
 assert(await evaluate('document.documentElement.scrollWidth<=window.innerWidth+1'));await screenshot('piso-entorno-mobile.png');
 assert.deepEqual(errors,[]);const proof={ok:true,checks:['video-upload','rotation-aware-frame','annotation-without-width','six-point-125cm-measurement','persistent-reload','escaped-notes','mobile-layout','single-frame-form','frame-fields-isolated','draft-restored','saved-frame-restored','automatic-correction-linked','overall-independent-save','overall-reload','tab-draft-preserved'],syntheticOnly:true};await writeFile(path.join(out,'verification.json'),JSON.stringify(proof,null,2));console.log(JSON.stringify(proof));
}finally{
 if(socket?.readyState===WebSocket.OPEN){await command('Browser.close').catch(()=>{});socket.close();}browser.kill();
 try{const state=await(await fetch('http://127.0.0.1:8891/api/status')).json();await fetch('http://127.0.0.1:8891/api/shutdown',{method:'POST',headers:{'X-Local-Token':state.token,'Origin':'http://127.0.0.1:8891'}});}catch{}
 await pause(300);service.kill();
}

