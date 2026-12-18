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
 await command('Page.navigate',{url});await until("document.querySelector('#studio-conformity')!=null");await until("document.querySelector('#studio-video').readyState>0");
 const change=selector=>evaluate(`document.querySelector(${JSON.stringify(selector)}).dispatchEvent(new Event('input',{bubbles:true}))`);
 const set=async(key,value)=>{await fill('[data-cf='+key+']',value);await change('[data-cf='+key+']');};
 const checked=selector=>evaluate(`document.querySelector(${JSON.stringify(selector)}).checked=true`);
 const saved=()=>until("document.querySelector('#studio-status').textContent.includes('✓ Salvo')&&!document.querySelector('#studio-editor').inert");
 await click('#studio-conformity');await until("document.querySelector('#cf-save')!=null");assert(await evaluate("document.querySelector('#studio-editor').textContent.includes('7.3.2')"));
 await set('applicability','yes');await set('context','sidewalk');await set('continuity','yes');await checked('[data-cf=evidence_complete]');await click('#cf-save');await saved();await until("document.querySelector('.cf-state')?.textContent==='Conforme no item avaliado'");
 const apiUrl='http://127.0.0.1:8892/api/route-missions/e59f81b9-48bf-4619-ae08-e5f4e87c4710';let result=await(await fetch(apiUrl)).json();let cases=result.executions[0].videos[0].conformity.cases;assert.equal(cases.find(c=>c.id==='continuity-0').status,'conforming');assert(cases.find(c=>c.id==='continuity-0').evidence.some(e=>e.type==='human_frame'));
 await command('Page.reload');await until("document.querySelector('#studio-conformity')!=null");await click('#studio-conformity');await fill('#conformity-filter','all');await evaluate("document.querySelector('#conformity-filter').dispatchEvent(new Event('change'))");await click('[data-case="continuity-0"]');await until("document.querySelector('.cf-state')?.textContent==='Conforme no item avaliado'");
 await click('[data-case="junction-0"]');await until("document.querySelector('[data-cf=junction_type]')!=null");await set('applicability','yes');await checked('[data-cf=evidence_complete]');await set('junction_type','two');await set('signed_turn_deg',45);await set('angle_error_deg',2);await checked('[data-cf=geometry_checked]');await set('alert_present','no');await fill('#cf-notes','Área inteira visível; sem alerta na curva. Fixture de teste.');await click('#cf-save');await saved();await until("document.querySelector('.cf-state')?.textContent==='Não conforme no item avaliado'");
 result=await(await fetch(apiUrl)).json();let v=result.executions[0].videos[0];assert.equal(v.conformity.cases.find(c=>c.id==='junction-0').measures.norm_angle_deg,135);assert.equal(v.geometry_review.boundaries['0'].seconds,34);
 await screenshot('conformity-desktop.png');assert.equal((await fetch('http://127.0.0.1:8892/standards/nbr16537.pdf')).status,200);
 // Alter only the isolated fixture evidence: the old normative conclusion must reopen.
 const token=(await(await fetch('http://127.0.0.1:8892/api/status')).json()).token;
 const response=await fetch('http://127.0.0.1:8892/api/route-missions/'+result.executions[0].execution.id+'/geometry-review',{method:'POST',headers:{'Content-Type':'application/json','X-Local-Token':token},body:JSON.stringify({kind:'boundary',index:0,seconds:35,video:v.video.sha256,revision:result.executions[0].execution.revision,route_revision:result.mission.revision})});assert(response.ok);
 result=await(await fetch(apiUrl)).json();v=result.executions[0].videos[0];assert(v.conformity.cases.find(c=>c.id==='junction-0').stale);assert.equal(v.conformity.cases.find(c=>c.id==='junction-0').status,'not_evaluated');
 await command('Page.reload');await until("document.querySelector('#studio-conformity')!=null");await click('#studio-conformity');await command('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});assert(await evaluate('document.documentElement.scrollWidth<=window.innerWidth+1'));await screenshot('conformity-mobile.png');assert.deepEqual(errors,[]);console.log(JSON.stringify({ok:true,checks:['requirements-and-evidence','human-confirmation-persistence','angle-conversion','missing-required-alert','offline-standard-link','stale-evidence-reopens','mobile-layout','no-live-review-writes']}));
}catch(e){console.error('Browser errors',errors,'Service',serviceLog.slice(-3000));try{await screenshot('conformity-failure.png');console.error(await evaluate("document.querySelector('#studio-status')?.textContent"));}catch{}throw e;}finally{socket?.close();browser.kill();service.kill();}
