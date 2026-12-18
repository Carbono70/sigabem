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
 const url='http://127.0.0.1:8892/route?legacy=1&mission=e59f81b9-48bf-4619-ae08-e5f4e87c4710';
 await command('Page.navigate',{url});await until("document.querySelector('#validation-filter')!=null");
 if(await evaluate("document.querySelector('#route-app').classList.contains('proposal-mode')")){await click('#begin-assist');await until("!document.querySelector('#route-app').classList.contains('proposal-mode')&&!document.querySelector('#route-app').inert");}
 assert(Number(await evaluate("document.querySelector('#route-tile').value"))>0);
 await fill('#route-nav-mode','segments');await evaluate("document.querySelector('#route-nav-mode').dispatchEvent(new Event('change'))");
 assert.equal(await evaluate("document.querySelector('#route-nav-item').options.length"),18);
 await click('#route-nav-next');await until("Math.abs(document.querySelector('#route-video').currentTime-34)<.1");assert.equal(await evaluate("document.querySelector('#route-nav-item').value"),'leg-1');assert.equal(await evaluate("document.querySelector('#validation-select').value"),'segment-1');
 await click('#route-nav-prev');assert.equal(await evaluate("document.querySelector('#route-nav-item').value"),'leg-0');assert(await evaluate("document.querySelector('#route-nav-prev').disabled"));
 await fill('#route-nav-mode','junctions');await evaluate("document.querySelector('#route-nav-mode').dispatchEvent(new Event('change'))");assert.equal(await evaluate("document.querySelector('#route-nav-item').value"),'node-1');await until("Math.abs(document.querySelector('#route-video').currentTime-34)<.1");
 await click('#route-nav-next');await until("Math.abs(document.querySelector('#route-video').currentTime-43.5)<.1");assert.equal(await evaluate("document.querySelector('#validation-select').value"),'boundary-1');
 await fill('#route-nav-item','closing');await evaluate("document.querySelector('#route-nav-item').dispatchEvent(new Event('change'))");assert(await evaluate("document.querySelector('#route-nav-next').disabled"));assert.equal(await evaluate("document.querySelector('#validation-select').value"),'finish');
 await fill('#route-nav-mode','all');await evaluate("document.querySelector('#route-nav-mode').dispatchEvent(new Event('change'))");
 // Restore pending filter for the existing test's next toggle.
 if(await evaluate("document.querySelector('#validation-filter').getAttribute('aria-pressed')==='true'"))await click('#validation-filter');

 await click('#validation-filter');await fill('#validation-select','boundary-0');await evaluate("document.querySelector('#validation-select').dispatchEvent(new Event('change'))");
 assert(await evaluate("document.querySelector('#validation-caption').textContent.includes('Salva')"));assert.equal(await evaluate("Number(document.querySelector('#boundary-time').value)"),34);
 await until("document.querySelector('#still-image')?.naturalWidth>0&&!document.querySelector('#still-image').hidden&&document.querySelector('#still-caption').textContent.includes('34.00')");
 await click('#still-zoom');assert(await evaluate("document.querySelector('#still-dialog').open"));await evaluate("document.querySelector('#still-dialog').close()");
 await evaluate("document.querySelector('#route-video').currentTime=35");await until("Math.abs(document.querySelector('#route-video').currentTime-35)<.1");await click('#use-time');assert.equal(await evaluate("Number(document.querySelector('#boundary-time').value)"),35);
 await until("document.querySelector('#still-caption').textContent.includes('35.00')&&!document.querySelector('#still-image').hidden");
 const unchanged=await(await fetch('http://127.0.0.1:8892/api/route-missions/e59f81b9-48bf-4619-ae08-e5f4e87c4710')).json();assert.equal(unchanged.executions[0].videos[0].geometry_review.boundaries['0'].seconds,34);
 await fill('#boundary-time',34.2);await click('#confirm-question');await until("document.querySelector('#message').textContent.includes('salva neste computador')");
 await command('Page.reload');await until("document.querySelector('#validation-filter')!=null");await click('#validation-filter');await fill('#validation-select','boundary-0');await evaluate("document.querySelector('#validation-select').dispatchEvent(new Event('change'))");assert.equal(await evaluate("Number(document.querySelector('#boundary-time').value)"),34.2);
 await fill('#route-tile',30);await fill('#route-gap',4);await click('#save-scale');await until("document.querySelector('#message').textContent.includes('salva neste computador')");await until("document.querySelector('#message')?.textContent.includes('salva neste computador')&&!document.querySelector('#route-app').inert");
 await command('Page.reload');await until("document.querySelector('#validation-filter')!=null");assert.equal(await evaluate("document.querySelector('#route-tile').value"),'30');assert.equal(await evaluate("document.querySelector('#route-gap').value"),'4');
 await click('#validation-filter');await fill('#validation-select','alert-A001');await evaluate("document.querySelector('#validation-select').dispatchEvent(new Event('change'))");await fill('#alert-depth',2);await click('#confirm-question');await until("document.querySelector('#message').textContent.includes('salva neste computador')");await until("document.querySelector('#message')?.textContent.includes('salva neste computador')&&!document.querySelector('#route-app').inert");
 await fill('#validation-select','turn-0');await evaluate("document.querySelector('#validation-select').dispatchEvent(new Event('change'))");await click('#measure-frame');await until("document.querySelector('#turn-image')?.naturalWidth>0");
 await evaluate("(()=>{const img=document.querySelector('#turn-image'),r=img.getBoundingClientRect();for(const [x,y]of [[100,100],[200,100],[200,200],[100,200],[100,250],[200,250],[200,250],[200,150]])img.dispatchEvent(new MouseEvent('click',{bubbles:true,clientX:r.left+x*r.width/img.naturalWidth,clientY:r.top+y*r.height/img.naturalHeight}));})()");await click('#save-turn');await until("document.querySelector('#message').textContent.includes('salva neste computador')");await until("document.querySelector('#message')?.textContent.includes('salva neste computador')&&!document.querySelector('#route-app').inert");
 await command('Page.reload');await until("document.querySelector('#validation-filter')!=null");await click('#validation-filter');await fill('#validation-select','turn-0');await evaluate("document.querySelector('#validation-select').dispatchEvent(new Event('change'))");assert(await evaluate("document.querySelector('#validation').textContent.includes('90°')"));
 await evaluate("document.querySelector('#sketch [data-node=\"1\"]').dispatchEvent(new MouseEvent('click',{bubbles:true}))");assert.equal(await evaluate("document.querySelector('#validation-select').value"),'boundary-0');await until("document.querySelector('#still-angle')?.textContent.includes('90.0°')&&!document.querySelector('#still-angle').hidden");assert.equal(await evaluate("document.querySelectorAll('#still-lines path').length"),2);await until("!document.querySelector('#still-zoom').disabled");await click('#still-zoom');assert(await evaluate("document.querySelector('#still-dialog output').textContent.includes('90.0°')"));await evaluate("document.querySelector('#still-dialog').close()");
 assert(await evaluate("document.querySelector('.validation-dial').getBoundingClientRect().bottom<=document.querySelector('#route-video').getBoundingClientRect().top"));await evaluate('window.scrollTo(0,0)');await screenshot('revisao-compacta-desktop.png');
 await command('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});assert(await evaluate('document.documentElement.scrollWidth<=window.innerWidth+1'));await screenshot('revisao-compacta-mobile.png');
 const d=await(await fetch('http://127.0.0.1:8892/api/route-missions/e59f81b9-48bf-4619-ae08-e5f4e87c4710')).json();const v=d.executions[0].videos[0];assert.equal(v.geometry_review.boundaries['0'].seconds,34.2);assert.equal(v.geometry_review.boundaries['1'].seconds,43.5);assert.equal(v.geometry_review.turns['0'].measurement.signed_turn_deg,90);assert.equal(v.scale.tile_cm,30);assert.equal(v.geometry_review.alerts.A001.crossed_tiles,2);assert.deepEqual(errors,[]);

 await fill('#validation-select','turn-0');await evaluate("document.querySelector('#validation-select').dispatchEvent(new Event('change'))");
 await until("document.querySelector('#angle-image')?.naturalWidth>0");await evaluate("document.querySelector('#angle-lines').scrollIntoView({block:'center'})");
 const joint=await evaluate("(()=>{const e=[...document.querySelectorAll('#angle-lines circle')].find(e=>e.dataset.point==='1'),r=e.getBoundingClientRect();return {x:r.x+r.width/2,y:r.y+r.height/2};})()");
 await command('Input.dispatchMouseEvent',{type:'mousePressed',x:joint.x,y:joint.y,button:'left',clickCount:1});await command('Input.dispatchMouseEvent',{type:'mouseMoved',x:joint.x+15,y:joint.y+10,button:'left',buttons:1});await command('Input.dispatchMouseEvent',{type:'mouseReleased',x:joint.x+15,y:joint.y+10,button:'left'});
 assert(await evaluate("(()=>{const p=[...document.querySelectorAll('#angle-lines path')].map(p=>p.getAttribute('d'));return p[0].split(' L')[1]===p[1].split(' L')[0].slice(1);})()"));
 const shapeBefore=await evaluate("[...document.querySelectorAll('#sketch [data-leg]')].map(p=>p.getAttribute('d')).join('|')");
 await fill('#angle-value',45);
 assert.notEqual(await evaluate("[...document.querySelectorAll('#sketch [data-leg]')].map(p=>p.getAttribute('d')).join('|')"),shapeBefore);
 assert(await evaluate("document.querySelector('#sketch-note').textContent.includes('PRÉVIA NÃO SALVA')"));
 const unsaved=await(await fetch('http://127.0.0.1:8892/api/route-missions/e59f81b9-48bf-4619-ae08-e5f4e87c4710')).json();assert.equal(unsaved.executions[0].videos[0].geometry_review.turns['0'].measurement.signed_turn_deg,90);
 await evaluate("document.querySelector('#sketch [data-leg]').dispatchEvent(new MouseEvent('click',{bubbles:true}))");
 assert.equal(await evaluate("document.querySelectorAll('#sketch [data-measure-label]').length"),1);assert(await evaluate("document.querySelector('#sketch [data-measure-label]').textContent.includes('M:')&&document.querySelector('#sketch [data-measure-label]').textContent.includes('V:')"));assert.equal(await evaluate("document.querySelectorAll('#sketch [data-angle-label]').length"),0);
 await click('#discard-angle-preview');assert(!(await evaluate("document.querySelector('#sketch-note').textContent.includes('PRÉVIA NÃO SALVA')")));
 await fill('#angle-value',45);assert.equal(await evaluate("document.querySelectorAll('#sketch [data-measure-label]').length"),0);assert(await evaluate("document.querySelector('#sketch [data-angle-label]').textContent.includes('45.0°')"));
 await click('#confirm-angle');await until("document.querySelector('#message')?.textContent.includes('salva neste computador')&&!document.querySelector('#route-app').inert");
 await command('Page.reload');await until("document.querySelector('#validation-filter')!=null");await click('#validation-filter');await fill('#validation-select','turn-0');await evaluate("document.querySelector('#validation-select').dispatchEvent(new Event('change'))");assert.equal(await evaluate("Number(document.querySelector('#angle-value').value)"),45);
 await command('Emulation.setDeviceMetricsOverride',{width:1440,height:1100,deviceScaleFactor:1,mobile:false});await evaluate("document.querySelector('#angle-schematic').scrollIntoView({block:'center'})");await until("document.querySelector('#angle-image')?.naturalWidth>0");await screenshot('angulo-interativo.png');
 await click('#add-occurrence');await fill('#occurrence-category','broken');await fill('#occurrence-notes','Teste isolado: placa quebrada');await click('#confirm-occurrence');await until("document.querySelector('#message')?.textContent.includes('salva neste computador')&&!document.querySelector('#route-app').inert");
 const after=await(await fetch('http://127.0.0.1:8892/api/route-missions/e59f81b9-48bf-4619-ae08-e5f4e87c4710')).json();const revised=after.executions[0].videos[0];assert.equal(revised.geometry_review.turns['0'].source,'human_visual_estimate');assert(Object.values(revised.geometry_review.occurrences).some(o=>o.category==='broken'&&o.status==='confirmed'));
 await fill('#validation-select','turn-2');await evaluate("document.querySelector('#validation-select').dispatchEvent(new Event('change'))");assert(await evaluate("!!document.querySelector('#goto-boundary')"));
 await fill('#validation-select','start');await evaluate("document.querySelector('#validation-select').dispatchEvent(new Event('change'))");await fill('#limit-time',0);await click('#confirm-limit');await until("document.querySelector('#message')?.textContent.includes('salva neste computador')&&!document.querySelector('#route-app').inert");
 await fill('#validation-select','segment-0');await evaluate("document.querySelector('#validation-select').dispatchEvent(new Event('change'))");await fill('#segment-notes','Trecho revisado em teste isolado');await click('#confirm-segment');await until("document.querySelector('#message')?.textContent.includes('salva neste computador')&&!document.querySelector('#route-app').inert");
 const ordered=await(await fetch('http://127.0.0.1:8892/api/route-missions/e59f81b9-48bf-4619-ae08-e5f4e87c4710')).json();assert.equal(ordered.executions[0].videos[0].geometry_review.segments['0'].assessment,'reviewed');assert(ordered.executions[0].videos[0].geometry_review.start);
 const missions=await(await fetch('http://127.0.0.1:8892/api/missions')).json();const fieldKey=missions.executions[0].evidence.mission_id;
 await fill('#validation-select','boundary-0');await evaluate("document.querySelector('#validation-select').dispatchEvent(new Event('change'))");await evaluate("Array.from(document.querySelectorAll('#validation button')).find(b=>b.textContent.includes('Rejeitar')).click()");await until("document.querySelector('#message')?.textContent.includes('salva neste computador')&&!document.querySelector('#route-app').inert");
 await command('Page.reload');await until("document.querySelector('#validation-filter')!=null");await click('#validation-filter');await fill('#validation-select','boundary-0');await evaluate("document.querySelector('#validation-select').dispatchEvent(new Event('change'))");assert(await evaluate("document.querySelector('#validation-caption').textContent.includes('Rejeitada')"));
 await fill('#topology-numbers','5, 6');await fill('#topology-note','Teste isolado de fusão');await click('#save-topology');await until("document.querySelector('#message')?.textContent.includes('salva neste computador')&&!document.querySelector('#route-app').inert");assert(await evaluate("document.querySelector('#topology-list').textContent.includes('Teste isolado de fusão')"));

 await evaluate("document.querySelector('#junction-recorder').open=true");if(await evaluate("!document.querySelector('#recorder-clear').disabled"))await click('#recorder-clear');await click('#recorder-start');await evaluate("document.querySelector('#route-video').pause();document.querySelector('#route-video').currentTime=20");await until("Math.abs(document.querySelector('#route-video').currentTime-20)<.1");
 await evaluate("document.querySelector('#route-video').dispatchEvent(new KeyboardEvent('keydown',{code:'Space',key:' ',bubbles:true,cancelable:true}))");assert.equal(await evaluate("document.querySelectorAll('#recorder-marks li').length"),1);
 await evaluate("document.querySelector('#route-video').dispatchEvent(new KeyboardEvent('keydown',{code:'Space',key:' ',repeat:true,bubbles:true,cancelable:true}));document.querySelector('#topology-note').dispatchEvent(new KeyboardEvent('keydown',{code:'Space',key:' ',bubbles:true,cancelable:true}))");assert.equal(await evaluate("document.querySelectorAll('#recorder-marks li').length"),1);
 await evaluate("document.querySelector('#route-video').currentTime=40");await until("Math.abs(document.querySelector('#route-video').currentTime-40)<.1");await click('#recorder-mark');assert.equal(await evaluate("document.querySelectorAll('#recorder-marks li').length"),2);await click('#recorder-undo');assert.equal(await evaluate("document.querySelectorAll('#recorder-marks li').length"),1);await click('#recorder-mark');
 await command('Page.reload');await until("document.querySelectorAll('#recorder-marks li').length===2");assert(await evaluate("document.querySelector('#recorder-mark').disabled"));await click('#recorder-save');await until("document.querySelector('#recorder-status')?.textContent.includes('Marcas aplicadas')");
 const marked=await(await fetch('http://127.0.0.1:8892/api/route-missions/e59f81b9-48bf-4619-ae08-e5f4e87c4710')).json();assert.equal(marked.executions[0].videos[0].geometry_review.boundaries['0'].seconds,20);assert.equal(marked.executions[0].videos[0].geometry_review.boundaries['1'].seconds,40);assert.equal(marked.executions[0].videos[0].geometry_review.boundaries['0'].source,'human_keyboard_sequence');
 await command('Page.navigate',{url:'http://127.0.0.1:8892/route?legacy=1&mission='+fieldKey});await until("document.querySelector('#validation-filter')!=null");
 assert(await evaluate("!document.querySelector('#sensor-layers button').disabled"));await click('#sensor-layers button');assert.equal(await evaluate("document.querySelector('#sensor-layers button').getAttribute('aria-pressed')"),'true');
 await fill('#route-tile',25);await fill('#route-gap',2);await click('#save-scale');await until("document.querySelector('#message').textContent.includes('salva neste computador')");await until("document.querySelector('#message')?.textContent.includes('salva neste computador')&&!document.querySelector('#route-app').inert");await command('Page.reload');await until("document.querySelector('#validation-filter')!=null");assert.equal(await evaluate("document.querySelector('#route-gap').value"),'2');
 console.log(JSON.stringify({ok:true,isolated:true,checks:['saved-validations-visible','boundary-correction-reload','scale-and-joints-persist','alert-depth-persist','video-angle-persist','click-node-seek','dial-above-video','mobile','field-mission-review-persist','gps-layer-toggle','interactive-angle-persist','manual-occurrence-persist','junction-before-angle','start-and-segment-review','large-review-frame','zoom-dialog','frame-selection-does-not-save','shared-junction-after-drag','live-angle-preview-not-saved','selected-M-and-V-only','selected-junction-angle','discard-preview','segment-and-junction-navigation','navigation-seeks-confirmed-times','circuit-closing-navigation','spacebar-junction-capture','keyboard-ignores-input-and-repeat','draft-reload-and-undo','batch-human-override-persists']}));
}catch(e){console.error('Browser errors',errors,'Service',serviceLog.slice(-2000));await screenshot('failure-assist.png');throw e;}finally{if(socket?.readyState===WebSocket.OPEN){await command('Browser.close').catch(()=>{});socket.close();}browser.kill();service.kill();}
