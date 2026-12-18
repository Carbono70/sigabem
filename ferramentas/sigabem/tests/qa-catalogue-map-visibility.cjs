const assert=require('node:assert/strict');
const {chromium}=require('../homologador/runtime/node_modules/playwright');
(async()=>{const browser=await chromium.launch({channel:'msedge',headless:true});try{
const page=await browser.newPage({viewport:{width:1440,height:1000}}),errors=[];page.on('pageerror',e=>errors.push(e.message));
const before=await(await fetch('http://127.0.0.1:8765/api/media-repository')).json();
await page.goto('http://127.0.0.1:8765/');await page.waitForFunction(()=>document.querySelector('#feature-count').textContent.length>0);
const result=await page.evaluate(()=>{entities.get('fotos-campo').data.visible=true;renderMap();const records=[...entities.values()],catalogue=records.filter(e=>e.kind==='source'&&e.data.type==='media_repository');const rendered=source.getFeatures().map(f=>entities.get(f.getId()));const catalogueOnMap=rendered.filter(e=>e.kind==='source');const photos=rendered.filter(e=>e.kind==='photo');const item=catalogue.find(e=>e.data.geometry);searchFocus=item.id;const focusedCatalogueVisible=isVisible(item);searchFocus=null;const selectedPhoto=photos.find(e=>e.data.direction_deg!=null);selection=[selectedPhoto.id];view.setCenter(Geo.metric(selectedPhoto.data.geometry.coordinates));view.setResolution(.2);renderMap();selectChanged();map.renderSync();return {catalogue:catalogue.length,catalogueOnMap:catalogueOnMap.length,directionalPhotos:photos.filter(e=>e.data.direction_deg!=null).length,focusedCatalogueVisible}});
assert.equal(result.catalogue,953);assert.equal(result.catalogueOnMap,0);assert(result.directionalPhotos>=800);assert.equal(result.focusedCatalogueVisible,false);
await page.waitForTimeout(300);await page.screenshot({path:'dados/documentacao/galeria-sem-losangos.png'});
const after=await(await fetch('http://127.0.0.1:8765/api/media-repository')).json();assert.deepEqual(after,before);assert.deepEqual(errors,[]);console.log(JSON.stringify(result));console.log('Catalogue markers excluded; directional photos and all catalogue data preserved.');
}finally{await browser.close()}})().catch(e=>{console.error(e);process.exit(1)});
