// Browser checks: synthetic map responses and read-only production selection, no mission writes.
import {spawn} from 'node:child_process';
import {mkdir,writeFile} from 'node:fs/promises';
import path from 'node:path';
import assert from 'node:assert/strict';
import {intersectsRectangle} from '../web/segment-selector.js';
const rect={left:-1,right:1,top:-1,bottom:1};
assert(intersectsRectangle([[-4,0],[4,0]],rect)); // Both vertices outside.
assert(intersectsRectangle([[1,-3],[1,3]],rect)); // Touches boundary.
assert(!intersectsRectangle([[-3,2],[3,2]],rect));
assert(!intersectsRectangle([[-3,0],[-2,0],[-2,3],[0,3]],rect)); // Overlapping bounding boxes, no line intersection.
assert(intersectsRectangle([[0,0],[0,0]],rect));
const url='http://127.0.0.1:8766',out=path.resolve('output/segment-selector-ui');await mkdir(out,{recursive:true});
const before=await(await fetch(url+'/api/missions')).json();
const segment=(id,number,coordinates,tactile=true)=>({id,rev:1,number:String(number),attributes:{piso_tatil:tactile},geometry:{type:'LineString',coordinates}});
const fixture={id:before.bases[0].id,project_name:'Mapa sintético do teste',map_revision:1,imported_at:new Date().toISOString(),segments:[segment('route/horizontal',1,[[-.001,0],[.001,0]]),segment('vertical',2,[[0,-.001],[0,.001]]),segment('outside',3,[[.0007,.0007],[.001,.0009]]),segment('hidden-no-tactile',4,[[-.0004,-.0003],[.0004,-.0003]],false),segment('hidden-unknown',5,[[-.0005,.0005],[.0005,.0005]],null)],geojson:{type:'FeatureCollection',features:[]}};
const browser=spawn('C:/Program Files/Google/Chrome/Application/chrome.exe',['--headless=new','--no-sandbox','--disable-gpu','--no-first-run','--remote-debugging-port=9232',`--user-data-dir=${path.resolve('tmp/segment-selector-browser')}`,'about:blank'],{windowsHide:true,stdio:'ignore'});
const sleep=ms=>new Promise(r=>setTimeout(r,ms));let socket,n=0;const pending=new Map(),errors=[],posts=[];
function cmd(method,params={}){return new Promise((resolve,reject)=>{const id=++n,timer=setTimeout(()=>reject(Error('Timeout '+method)),15000);pending.set(id,{resolve,reject,timer});socket.send(JSON.stringify({id,method,params}));});}
async function evaluate(expression){const r=await cmd('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});if(r.exceptionDetails)throw Error(r.exceptionDetails.exception?.description||'Evaluation error');return r.result.value;}
async function until(expression){for(let k=0;k<100;k++){if(await evaluate(expression))return;await sleep(80);}throw Error('UI timeout '+expression);}
const click=selector=>evaluate(`document.querySelector(${JSON.stringify(selector)}).click()`);
async function frame(){await evaluate('new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))');}
async function box(){return evaluate("(()=>{const r=document.querySelector('#context-map').getBoundingClientRect();return {x:r.x,y:r.y,w:r.width,h:r.height}})()");}
async function mouse(type,x,y,extra={}){await cmd('Input.dispatchMouseEvent',{type,x,y,...extra});}
async function drag(a,b){await mouse('mousePressed',...a,{button:'left',buttons:1,clickCount:1});await mouse('mouseMoved',...b,{button:'left',buttons:1});await mouse('mouseReleased',...b,{button:'left',clickCount:1});await frame();}
async function shot(name){const r=await cmd('Page.captureScreenshot',{format:'png'});await writeFile(path.join(out,name),Buffer.from(r.data,'base64'));}
async function pathPoint(id,fraction){return evaluate(`(()=>{const e=document.querySelector('[data-map-segment="${id}"]'),p=e.getPointAtLength(e.getTotalLength()*${fraction}),q=new DOMPoint(p.x,p.y).matrixTransform(e.getScreenCTM());return [q.x,q.y]})()`);}
try{
 let targets;for(let k=0;k<80;k++){try{targets=await(await fetch('http://127.0.0.1:9232/json/list')).json();break;}catch{await sleep(100);}}
 socket=new WebSocket(targets.find(t=>t.type==='page').webSocketDebuggerUrl);await new Promise(r=>socket.addEventListener('open',r,{once:true}));
 socket.addEventListener('message',e=>{const r=JSON.parse(e.data);if(r.id){const p=pending.get(r.id);if(p){clearTimeout(p.timer);pending.delete(r.id);r.error?p.reject(Error(r.error.message)):p.resolve(r.result);}}if(r.method==='Runtime.exceptionThrown')errors.push(r.params.exceptionDetails.text);if(r.method==='Network.requestWillBeSent'&&r.params.request.method==='POST')posts.push(r.params.request.url);if(r.method==='Fetch.requestPaused')cmd('Fetch.fulfillRequest',{requestId:r.params.requestId,responseCode:200,responseHeaders:[{name:'Content-Type',value:'application/json'}],body:Buffer.from(JSON.stringify(fixture)).toString('base64')}).catch(err=>errors.push(err.message));if(r.method==='Page.javascriptDialogOpening')cmd('Page.handleJavaScriptDialog',{accept:true}).catch(()=>{});});
 await cmd('Page.enable');await cmd('Runtime.enable');await cmd('Network.enable');await cmd('Fetch.enable',{patterns:[{urlPattern:'*/api/missions/base/*'}]});
 await cmd('Emulation.setDeviceMetricsOverride',{width:1440,height:1050,deviceScaleFactor:1,mobile:false});
 await cmd('Page.navigate',{url});await until("document.querySelectorAll('[data-map-segment]').length===3");
 assert.equal(await evaluate("document.querySelectorAll('#segments input').length"),3);
 assert.equal(await evaluate("!!document.querySelector('#only-tactile')"),false);
 await evaluate("document.querySelector('#context-map').scrollIntoView({block:'center'})");await frame();
 await click('#map-zoom-in');await frame();assert.equal(await evaluate("Number(document.querySelector('#context-map').dataset.zoom)"),1.5);
 const anchor=await pathPoint('route/horizontal',.65);await mouse('mouseWheel',...anchor,{deltaX:0,deltaY:-120});await frame();
 const anchored=await pathPoint('route/horizontal',.65);assert(Math.hypot(anchor[0]-anchored[0],anchor[1]-anchored[1])<1,'Wheel zoom must stay anchored to the pointer');
 await click('#map-all');await frame();let b=await box(),center=[b.x+b.w/2,b.y+b.h/2];
 await click('[data-map-mode="add"]');await drag([center[0]-25,center[1]-25],[center[0]+25,center[1]+25]);
 assert.equal(await evaluate("document.querySelectorAll('.map-route.selected').length"),2);
 assert.equal(await evaluate("document.querySelectorAll('#segments input:checked').length"),2);
 assert.equal(await evaluate("document.querySelectorAll('[data-context-id]').length"),2);
 await click('[data-map-mode="remove"]');await drag([center[0]+25,center[1]+25],[center[0]-25,center[1]-25]);
 assert.equal(await evaluate("document.querySelectorAll('.map-route.selected').length"),0);
 await click('[data-map-mode="move"]');const initial=await pathPoint('route/horizontal',.25);
 await drag(initial,[initial[0]+35,initial[1]+25]);const moved=await pathPoint('route/horizontal',.25);
 assert(Math.abs(moved[0]-initial[0]-35)<1&&Math.abs(moved[1]-initial[1]-25)<1,'Pan moves the view');
 assert.equal(await evaluate("document.querySelectorAll('.map-route.selected').length"),0,'Dragging a route must not select it');
 await mouse('mousePressed',...moved,{button:'left',clickCount:1});await mouse('mouseReleased',...moved,{button:'left',clickCount:1});await frame();
 assert.equal(await evaluate("document.querySelectorAll('.map-route.selected').length"),1);
 const beforeSelection=await pathPoint('route/horizontal',.25);await click('#clear-selection');await frame();assert.deepEqual(await pathPoint('route/horizontal',.25),beforeSelection,'Selection keeps the view');
 await click('[data-map-mode="add"]');await mouse('mousePressed',center[0]-30,center[1]-30,{button:'left',buttons:1});await mouse('mouseMoved',center[0]+60,center[1]+60,{buttons:1});
 await cmd('Input.dispatchKeyEvent',{type:'keyDown',key:'Escape',code:'Escape'});await mouse('mouseReleased',center[0]+60,center[1]+60,{button:'left'});await frame();
 assert.equal(await evaluate("document.querySelectorAll('.map-route.selected').length"),0,'Escape cancels area selection');
 fixture.segments=fixture.segments.filter(s=>s.attributes.piso_tatil!==true);await cmd('Page.reload');await until("document.querySelector('.map-empty-label')?.textContent.includes('Nenhum')");
 assert.equal(await evaluate("document.querySelectorAll('.map-route').length"),0);assert(await evaluate("document.querySelector('#map-zoom-in').disabled"));assert(await evaluate("!document.querySelector('#context-map').innerHTML.includes('NaN')"));
 await cmd('Fetch.disable');await cmd('Page.navigate',{url});await until("document.querySelectorAll('.map-route').length>100");
 const base=await(await fetch(url+'/api/missions/base/'+before.bases[0].id)).json();
 assert.equal(await evaluate("document.querySelectorAll('.map-route').length"),base.segments.filter(s=>s.attributes.piso_tatil===true).length);
 await evaluate("document.querySelector('#context-map').scrollIntoView({block:'center'})");await click('#map-zoom-in');await frame();await click('[data-map-mode="add"]');b=await box();
 await drag([b.x+b.w*.35,b.y+b.h*.25],[b.x+b.w*.65,b.y+b.h*.65]);
 await shot('mapa-area-desktop.png');
 await cmd('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});await frame();await evaluate("document.querySelector('.map-wrap').scrollIntoView({block:'start'})");await shot('mapa-mobile.png');
 assert(await evaluate('document.documentElement.scrollWidth<=innerWidth+1'),'No horizontal overflow');
 const after=await(await fetch(url+'/api/missions')).json();assert.deepEqual(after.missions,before.missions);assert.deepEqual(after.executions,before.executions);
 assert.deepEqual(posts.filter(p=>!p.endsWith('/repository/status')),[]);assert.deepEqual(errors,[]);
 console.log(JSON.stringify({ok:true,checks:['tactile-only','rectangle-crossings','zoom-controls','wheel-anchor','add/remove-area','list-sync','pan-no-accidental-click','view-preserved','escape-cancel','empty-map','real-base','mobile-layout'],production_mutations:0,screenshots:out}));
}finally{if(socket?.readyState===WebSocket.OPEN){await cmd('Browser.close').catch(()=>{});socket.close();}browser.kill();}
