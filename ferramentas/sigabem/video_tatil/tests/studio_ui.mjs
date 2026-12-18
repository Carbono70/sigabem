// Headless browser smoke test. Writes ONLY to the isolated service on port 8891.
// Every write uses a temporary synthetic store; no operational service is contacted.
import {spawn} from 'node:child_process';
import {mkdir,writeFile} from 'node:fs/promises';
import path from 'node:path';
import assert from 'node:assert/strict';
const root=process.cwd(),out=path.resolve(root,'output/piso-entorno-20261108/teste-revisao-compacta');
await mkdir(out,{recursive:true});
const profile=path.resolve(root,'tmp/geometry-review-browser');
const browser=spawn('C:/Program Files/Google/Chrome/Application/chrome.exe',['--headless=new','--no-sandbox','--disable-gpu','--disable-extensions','--disable-background-networking','--no-first-run','--no-default-browser-check','--remote-debugging-port=9239',`--user-data-dir=${profile}`,'about:blank'],{windowsHide:true,stdio:'ignore'});
const pause=ms=>new Promise(r=>setTimeout(r,ms));
let socket,sequence=0;const pending=new Map(),errors=[];
async function command(method,params={}){const id=++sequence;return new Promise((resolve,reject)=>{const timer=setTimeout(()=>{pending.delete(id);reject(Error('CDP timeout: '+method));},15000);pending.set(id,{resolve,reject,timer});socket.send(JSON.stringify({id,method,params}));});}
async function evaluate(expression){const r=await command('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true,userGesture:true});if(r.exceptionDetails)throw Error(r.exceptionDetails.text+' '+r.exceptionDetails.exception?.description);return r.result.value;}
async function until(expression){for(let n=0;n<400;n++){if(await evaluate(expression))return;await pause(100);}throw Error('UI timeout: '+expression+' / '+await evaluate("document.querySelector('#message')?.textContent+' / '+document.querySelector('#angle-source')?.textContent+' / '+document.querySelector('#validation-select')?.value"));}
const click=selector=>evaluate(`document.querySelector(${JSON.stringify(selector)}).click()`);
async function fill(selector,value){await evaluate(`(()=>{const e=document.querySelector(${JSON.stringify(selector)});e.value=${JSON.stringify(value)};e.dispatchEvent(new Event('input',{bubbles:true}));})()`);}
async function screenshot(name){const shot=await command('Page.captureScreenshot',{format:'png',captureBeyondViewport:false});await writeFile(path.join(out,name),Buffer.from(shot.data,'base64'));}



const python=`
import tempfile,shutil,json
from pathlib import Path
from http.server import ThreadingHTTPServer
from tatil.server import AppState,Handler
with tempfile.TemporaryDirectory(prefix='route-review-') as tmp:
 root=Path(tmp);live=Path('data/video-tatil').resolve()
 (root/'missions').mkdir();shutil.copy2(live/'missions/missions.sqlite3',root/'missions/missions.sqlite3')
 shutil.copytree(live/'filming',root/'filming')
 # Stable marks only in the temporary fixture; live reviews can change during work.
 catalog_path=root/'filming/catalog.json';catalog=json.loads(catalog_path.read_text(encoding='utf-8'))
 execution=next(e for e in catalog['executions'] if e['id']=='527b18bb-6ac5-42c9-891c-cf222277d201')
 review=execution['geometry_reviews']['58ef7c95995acfcd953f128021140bec23844dccd94ed173fc840696efc6f0fd']
 review['boundaries']={'0':{'seconds':34,'source':'test_fixture'},'1':{'seconds':43.5,'source':'test_fixture'}}
 review.pop('turns',None);review.pop('decisions',None)
 catalog_path.write_text(json.dumps(catalog),encoding='utf-8')
 for folder in (live/'runs').iterdir():
  if (folder/'result.json').exists():
   target=root/'runs'/folder.name;target.mkdir(parents=True)
   for name in ('result.json','review.json','scope-correction.json'):
    if (folder/name).exists():shutil.copy2(folder/name,target/name)
 state=AppState(root);state.uploads=live/'uploads';state.filming.uploads=state.uploads;state.missions.media=live/'missions/media'
 server=ThreadingHTTPServer(('127.0.0.1',8892),Handler);server.daemon_threads=True;server.state=state
 try:server.serve_forever()
 finally:state.pool.shutdown(wait=True);server.server_close()
`;
const service=spawn(path.join(root,'video_tatil/.venv/Scripts/python.exe'),['-X','utf8','-c',python],{cwd:root,env:{...process.env,PYTHONPATH:path.join(root,'video_tatil')},windowsHide:true,stdio:'pipe'});let serviceLog='';service.stderr.on('data',d=>serviceLog+=d);
try{
 for(let n=0;n<120;n++){try{if((await fetch('http://127.0.0.1:8892/api/status')).ok)break;}catch{}await pause(100);}
 let targets;for(let n=0;n<80;n++){try{targets=await(await fetch('http://127.0.0.1:9239/json/list')).json();break;}catch{await pause(100);}}
 socket=new WebSocket(targets.find(x=>x.type==='page').webSocketDebuggerUrl);
 socket.addEventListener('message',event=>{const r=JSON.parse(event.data);if(r.id){const p=pending.get(r.id);if(p){clearTimeout(p.timer);pending.delete(r.id);r.error?p.reject(Error(r.error.message)):p.resolve(r.result);}}else if(r.method==='Runtime.exceptionThrown')errors.push(r.params.exceptionDetails.exception?.description||r.params.exceptionDetails.text);});
 await new Promise(resolve=>socket.addEventListener('open',resolve,{once:true}));await command('Page.enable');await command('Runtime.enable');await command('Emulation.setDeviceMetricsOverride',{width:1440,height:1000,deviceScaleFactor:1,mobile:false});
 const url='http://127.0.0.1:8892/route?mission=e59f81b9-48bf-4619-ae08-e5f4e87c4710';
 await command('Page.navigate',{url});await until("document.querySelector('#studio-mode')!=null");await until("document.querySelector('#studio-video').readyState>0");
 const changed=selector=>evaluate(`document.querySelector(${JSON.stringify(selector)}).dispatchEvent(new Event('change'))`);
 const saved=()=>until("document.querySelector('#studio-status').textContent.includes('✓ Salvo')&&!document.querySelector('#studio-editor').inert");
 const key=code=>evaluate(`document.body.dispatchEvent(new KeyboardEvent('keydown',{code:${JSON.stringify(code)},bubbles:true}))`);
 await click('#studio-reset');await click('#confirm-reset');await saved();assert.equal(await evaluate("document.querySelector('#studio-mode').value"),'manual');
 await click('#studio-play');await until("!document.querySelector('#studio-video').paused");await key('Space');assert(await evaluate("document.querySelector('#studio-video').paused"));assert(await evaluate("!!document.querySelector('#new-junction')"));
 await evaluate("document.querySelector('#studio-video').currentTime=34");await key('KeyJ');await until("document.querySelector('#angle-input')!=null");await until("!document.querySelector('#studio-frame').hidden&&document.querySelector('#studio-frame-image').naturalWidth>0");await fill('#junction-time',34);await evaluate("document.querySelector('#studio-video').currentTime=38");await click('#angle-frame-now');await until("document.querySelector('#angle-frame-time').textContent.includes('38.00')");await fill('#angle-input',80);await click('#save-junction');await saved();
 let result=await(await fetch('http://127.0.0.1:8892/api/route-missions/e59f81b9-48bf-4619-ae08-e5f4e87c4710')).json();let r=result.executions[0].videos[0].geometry_review;assert.equal(r.boundaries['0'].seconds,34);assert.equal(r.turns['0'].seconds,38);assert.equal(r.turns['0'].measurement.signed_turn_deg,80);
 await key('KeyO');await key('Digit3');await fill('#occurrence-time',42);await fill('#occurrence-end',44);await fill('#occurrence-note','Poça de teste');await click('#save-occurrence');await saved();
 await click('#studio-conditions');await fill('[data-condition=moisture]','wet');await click('#save-conditions');await saved();await click('#studio-conditions');await fill('#conditions-scope','0');await changed('#conditions-scope');await fill('[data-condition=moisture]','dry');await click('#save-conditions');await saved();
 result=await(await fetch('http://127.0.0.1:8892/api/route-missions/e59f81b9-48bf-4619-ae08-e5f4e87c4710')).json();assert.equal(result.executions[0].videos[0].rows[0].conditions.moisture,'dry');assert.equal(result.executions[0].videos[0].rows[1].conditions.moisture,'wet');assert.equal(result.executions[0].videos[0].review_comparison.reviewed_junctions,1);
 await click('#studio-undo');await saved();result=await(await fetch('http://127.0.0.1:8892/api/route-missions/e59f81b9-48bf-4619-ae08-e5f4e87c4710')).json();assert.equal(result.executions[0].videos[0].rows[0].conditions.moisture,'wet');await click('#studio-redo');await saved();
 await click('#studio-counts');await until("document.querySelector('#save-segment')!=null");await fill('[data-count=direcional]',12);await click('#save-segment');await saved();
 await click('#studio-zones');await fill('#size-start',100);await fill('#size-end',110);await fill('#size-cm',25);await click('#save-size-zone');await saved();
 result=await(await fetch('http://127.0.0.1:8892/api/route-missions/e59f81b9-48bf-4619-ae08-e5f4e87c4710')).json();assert.equal(result.executions[0].videos[0].geometry_review.scale_zones[0].tile_cm,25);assert(result.executions[0].videos[0].rows.some(r=>r.estimated_counts?.direcional===12));
 await command('Page.reload');await until("document.querySelector('#studio-mode')!=null");await until("document.querySelector('#studio-video').readyState>0");assert.equal(await evaluate("document.querySelector('#studio-saved').textContent"),'1 junções marcadas');await fill('#studio-mode','watch');await changed('#studio-mode');await saved();await evaluate("document.querySelector('#studio-video').currentTime=32");await until("!document.querySelector('#studio-notice').hidden");assert(await evaluate("document.querySelector('#notice-label').textContent.includes('Junção')"));
 await screenshot('studio-desktop.png');await click('#notice-edit');await until("!document.querySelector('#studio-frame').hidden&&document.querySelector('#studio-frame-image').naturalWidth>0");await screenshot('studio-angle.png');
 await command('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});assert(await evaluate('document.documentElement.scrollWidth<=window.innerWidth+1'));await screenshot('studio-mobile.png');assert.deepEqual(errors,[]);console.log(JSON.stringify({ok:true,checks:['space-pauses','manual-empty-review','independent-angle-time','occurrence-interval','condition-inheritance','persistent-undo-redo','baseline-comparison','watch-warning','saved-angle','mobile-layout']}));
}catch(e){console.error('Browser errors',errors,'Service',serviceLog.slice(-3000));try{await screenshot('studio-failure.png');}catch{}throw e;}finally{socket?.close();browser.kill();service.kill();}
