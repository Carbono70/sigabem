import asyncio
from pathlib import Path
from playwright.async_api import async_playwright
OUT=Path('/tmp/browser/context-points')
async def main():
 async with async_playwright() as p:
  browser=await p.chromium.launch(headless=True)
  page=await browser.new_page(viewport={'width':1280,'height':1800});errors=[]
  page.on('pageerror',lambda e:errors.append(str(e)))
  await page.goto('http://localhost:8080',wait_until='networkidle')
  await page.wait_for_timeout(1500)
  await page.evaluate('''async()=>{
   const React=await import('/node_modules/.vite/deps/react.js');const {default:ReactDOM}=await import('/node_modules/.vite/deps/react-dom_client.js');const {default:Viewport}=await import('/src/components/tactile/VectorViewport.tsx');
   const start=[-43.1313,-22.902],end=[-43.1307,-22.902];
   const feature=(geometry,properties={})=>({type:'Feature',geometry,properties});
   const features=Array.from({length:120},(_,i)=>feature({type:'Point',coordinates:[-43.13128+(i%20)*.00003,-22.90208+Math.floor(i/20)*.00003]}));
   features.push(feature({type:'Point',coordinates:[-43.13125,-22.90188]},{nome:'Ponto sintético nomeado'}),feature({type:'MultiPoint',coordinates:[[-43.13085,-22.90188],[-43.1308,-22.90188]]},{name:'MultiPoint sintético'}),feature({type:'Polygon',coordinates:[[[-43.13122,-22.90213],[-43.13103,-22.90213],[-43.13103,-22.90207],[-43.13122,-22.90207],[-43.13122,-22.90213]]]},{nome:'Edificação sintética'}),feature({type:'LineString',coordinates:[[-43.1313,-22.90204],[-43.1307,-22.90204]]}),feature({type:'GeometryCollection',geometries:[{type:'Point',coordinates:[-43.13098,-22.90186]},{type:'MultiPoint',coordinates:[[-43.13095,-22.90186]]}]},{nome:'Coleção sintética'}));
   const mission={segments:[{id:'seg',geometry:{type:'LineString',coordinates:[start,end]}}],contexts:{seg:{direction:'A-B'}}};
   const host=document.createElement('div');host.style.width='1100px';host.style.height='700px';document.body.replaceChildren(host);
   const root=ReactDOM.createRoot(host);window.arcs=[];window.drawnTexts=[];const arc=CanvasRenderingContext2D.prototype.arc,text=CanvasRenderingContext2D.prototype.fillText;
   CanvasRenderingContext2D.prototype.arc=function(...a){window.arcs.push(a[2]);return arc.apply(this,a)};
   CanvasRenderingContext2D.prototype.fillText=function(...a){window.drawnTexts.push(a[0]);return text.apply(this,a)};
   const props={geojson:{type:'FeatureCollection',features},mission,segmentId:'seg',gps:{longitude:-43.13076,latitude:-22.90202,accuracy_m:3,timestamp:new Date().toISOString()},reframe:0};
   window.renderLabels=labels=>{window.arcs=[];window.drawnTexts=[];root.render(React.default.createElement(Viewport,{...props,labels}))};window.renderLabels(false);
  }''')
  region=page.get_by_role('region',name='Mapa vetorial offline do segmento');await region.wait_for();await page.wait_for_timeout(1400)
  off=await page.evaluate('({arcs:window.arcs,texts:window.drawnTexts})')
  assert 3 not in off['arcs'],off
  assert 15 in off['arcs'] and 6 in off['arcs'],off
  assert not any('sintét' in t for t in off['texts']),off
  assert 'A' in off['texts'] and 'B' in off['texts'] and '➜' in off['texts'],off
  await region.screenshot(path=str(OUT/'textos-off.png'))
  await page.evaluate('window.renderLabels(true)');await page.wait_for_timeout(800)
  on=await page.evaluate('({arcs:window.arcs,texts:window.drawnTexts})')
  assert 3 not in on['arcs'],on
  assert any('Ponto sintético' in t for t in on['texts']),on
  assert any('MultiPoint sintético' in t for t in on['texts']),on
  await region.screenshot(path=str(OUT/'textos-on.png'))
  assert not errors,errors
  print('PASS actual VectorViewport canvas: 120 anonymous points invisible; named Point/MultiPoint text only; collection no symbols; A/B arrow GPS retained; errors:',errors)
  print('off arc radii:',sorted(set(off['arcs'])),'on arc radii:',sorted(set(on['arcs'])))
  await browser.close()
asyncio.run(main())

