// Live UI: read-only. Never clicks apply/save or changes map attributes.
const assert=require('node:assert/strict');const {chromium}=require('../homologador/runtime/node_modules/playwright');
(async()=>{const browser=await chromium.launch({channel:'msedge',headless:true});try{
 const page=await browser.newPage({viewport:{width:1440,height:1000}}),errors=[],writes=[];page.on('pageerror',e=>errors.push(e.message));page.on('request',r=>{if(r.method()==='POST')writes.push(r.url())});
 await page.goto('http://127.0.0.1:8765/?select=25da7675-1b65-4018-b21b-d95a6e7356b3');
 await page.waitForFunction(()=>typeof selection!=='undefined'&&selection[0]==='25da7675-1b65-4018-b21b-d95a6e7356b3',null,{timeout:60000});
 const original=await page.evaluate(()=>{const e=entities.get(selection[0]);return {piso:e.data.piso_tatil,value:e.data.vehicle_crossing,issues:e.data.vehicle_crossing_rule.issues,revision:state.project.revision}});
 assert.equal(original.piso,true);assert.equal(original.value,false);assert.equal(original.revision,3837);assert(original.issues.includes('piso_tatil_cruza_rua_mapeada'));
 await page.locator('#menu-btn').click();await page.locator('[data-value=vehicles]').click();await page.locator('#vehicle-review-filter').waitFor();
 assert.equal(await page.locator('[data-vehicle-row]:visible').count(),122);
 await page.locator('#vehicle-review-filter').selectOption('road');assert.equal(await page.locator('[data-vehicle-row]:visible').count(),66);
 await page.locator('#vehicle-review-filter').selectOption('issues');assert.equal(await page.locator('[data-vehicle-row]:visible').count(),1);
 await page.screenshot({path:'continuidade/editor-localidades/VEHICLE-CROSSING-INCONSISTENCIA-374.png'});
 await page.locator('[data-vehicle-focus="25da7675-1b65-4018-b21b-d95a6e7356b3"]').click();await page.waitForFunction(()=>!document.querySelector('#modal').open);assert.equal(await page.evaluate(()=>selection[0]),'25da7675-1b65-4018-b21b-d95a6e7356b3');
 await page.goto('file:///'+process.cwd().replaceAll('\\','/')+'/continuidade/editor-localidades/VEHICLE-CROSSING-PENDENCIAS.html');assert.equal(await page.locator('tbody tr:visible').count(),121);await page.locator('#filter').selectOption('issues');assert.equal(await page.locator('tbody tr:visible').count(),1);
 assert.deepEqual(errors,[]);assert.deepEqual(writes,[]);console.log('PASS: direct link selects 374; 122 walking review cases, 66 roads, one inconsistency; local HTML 121 undefined walking segments; no writes or browser errors.');
}finally{await browser.close()}})().catch(e=>{console.error(e);process.exit(1)});
