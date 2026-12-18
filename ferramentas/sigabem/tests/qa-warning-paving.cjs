const assert=require('node:assert/strict');
const {chromium}=require('../homologador/runtime/node_modules/playwright');
(async()=>{const browser=await chromium.launch({channel:'msedge',headless:true});try{
 const initial=await(await fetch('http://127.0.0.1:8897/api/state')).json(),fixture=initial.entities.find(e=>e.id==='qa-warning');for(const k of Object.keys(fixture.data))if(k.startsWith('warning_tactile_paving_'))delete fixture.data[k];await fetch('http://127.0.0.1:8897/api/operations',{method:'POST',headers:{'Content-Type':'application/json','Origin':'http://127.0.0.1:8897','X-Local-Token':initial.token},body:JSON.stringify({id:crypto.randomUUID(),changes:[{...fixture,expected_rev:fixture.rev}],description:'Reset synthetic QA only'})});
 const page=await browser.newPage({viewport:{width:1440,height:1000}}),errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.goto('http://127.0.0.1:8897/');await page.waitForFunction(()=>typeof entities!=='undefined'&&entities.has('qa-warning'));
 await page.evaluate(()=>{const e=entities.get('qa-warning');selection=[e.id];activeLayer=e.layer_id;view.setCenter(Geo.metric(Geo.midpoint(e.data.geometry.coordinates)));view.setResolution(.08);renderMap();selectChanged()});
 const a=page.locator('[name=warning_tactile_paving_a]'),b=page.locator('[name=warning_tactile_paving_b]');assert.equal(await a.inputValue(),'');assert.equal(await b.inputValue(),'');
 let saved=page.waitForResponse(r=>r.url().endsWith('/api/operations')&&r.status()===200);await a.selectOption('true');await saved;
 await page.waitForFunction(()=>entities.get('qa-warning').data.warning_tactile_paving_a===true);assert.equal(await b.inputValue(),'');
 saved=page.waitForResponse(r=>r.url().endsWith('/api/operations')&&r.status()===200);await b.selectOption('false');await saved;await page.waitForFunction(()=>entities.get('qa-warning').data.warning_tactile_paving_b===false);
 const evidence=page.locator('[name=warning_tactile_paving_a_evidence]');await evidence.fill('Evidência sintética de teste, somente no acervo QA');saved=page.waitForResponse(r=>r.url().endsWith('/api/operations')&&r.status()===200);await evidence.press('Tab');await saved;await page.waitForFunction(()=>entities.get('qa-warning').data.warning_tactile_paving_a_evidence?.startsWith('Evidência sintética'));
 await page.reload();await page.waitForFunction(()=>typeof entities!=='undefined'&&entities.has('qa-warning'));
 await page.evaluate(()=>{const e=entities.get('qa-warning');selection=[e.id];activeLayer=e.layer_id;view.setCenter(Geo.metric(Geo.midpoint(e.data.geometry.coordinates)));view.setResolution(.08);renderMap();selectChanged()});
 assert.equal(await a.inputValue(),'true');assert.equal(await b.inputValue(),'false');
 const state=await page.evaluate(()=>entities.get('qa-warning').data);assert.equal(state.warning_tactile_paving,true);assert.equal(state.piso_tatil,false);assert.equal(state.acessivel,false);
 const g=await(await fetch('http://127.0.0.1:8897/api/export/geojson')).json(),data=g.features.find(e=>e.id==='qa-warning').properties;assert.equal(data.warning_tactile_paving_a,true);assert.equal(data.warning_tactile_paving_b,false);
 await a.scrollIntoViewIfNeeded();await page.screenshot({path:'continuidade/editor-localidades/qa-alerta-extremos/interface.png'});assert.deepEqual(errors,[]);console.log('PASS: blank A/B, independent changes, evidence, save/reload, raw export, unchanged legacy/physical flags; no browser errors.');
}finally{await browser.close()}})().catch(e=>{console.error(e);process.exit(1)});
