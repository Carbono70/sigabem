import asyncio, json
from pathlib import Path
from playwright.async_api import async_playwright
ROOT=Path('/tmp/browser/colours-hash')

async def main():
 ROOT.mkdir(parents=True,exist_ok=True)
 async with async_playwright() as p:
  browser=await p.chromium.launch(headless=True)
  context=await browser.new_context(viewport={'width':1280,'height':1800})
  page=await context.new_page();errors=[]
  page.on('pageerror',lambda e:errors.append(str(e)))
  await page.goto('http://localhost:8080',wait_until='networkidle')
  await page.locator('input[type=file]').first.set_input_files('/dev-server/tests/fixtures/tactile/missions-profile-2.zip')
  await page.wait_for_timeout(800)
  results=await page.evaluate('''async()=>{
   const db=await import('/src/lib/tactile/db.ts'),c=await import('/src/lib/tactile/contract.ts');
   const s=(await db.all('snapshots'))[0],w=await db.start(s,s.mission.segments[0].id);
   await db.write('preferences',{id:'device',configured:true,gps:false,compass:false,orientation:false,pace:false,altitude:false,steps:false});w.stage=4;w.evidence_choices=undefined;w.execution.answers.colour='vermelho';await db.saveWork(w);
   const results=[];
   for(const size of [774834,1048575,1048576,1048577,1152633,1166448,1145757,1114027,1118748,24064256]){
    const b=new Uint8Array(size);let state=0x12345678;for(let i=0;i<size;i++){state^=state<<13;state^=state>>>17;state^=state<<5;b[i]=state&255;}
    const expected=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',b)),v=>v.toString(16).padStart(2,'0')).join('');
    for(const boundary of [65537,1048575,1048576,1048577]){
     const id='synthetic-'+size+'-'+boundary;
     await db.createMedia(w.id,{id,kind:size===24064256?'video':'detail_photo',file:'media/'+id+'.bin',endpoint:null,purpose:'occurrence',origin:'file',legibility:'unconfirmed',media_sync:'unknown'});
     let seq=0;for(let off=0;off<size;off+=boundary)await db.appendChunk(id,seq++,new Blob([b.slice(off,off+boundary)]));
     await db.finishMedia(id);
     const m=await db.get('media',id),reassembled=await db.mediaBlob(id);
     const actual=await c.hashBlob(reassembled);
     const independent=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',await reassembled.arrayBuffer())),v=>v.toString(16).padStart(2,'0')).join('');
     if(m.hash!==expected||actual!==expected||independent!==expected)throw Error('Mismatch '+id);
     results.push({size,boundary,chunks:seq,hash:actual,verified:true});
    }
   }
   return results;
  }''')
  await page.goto('http://localhost:8080/vistoria',wait_until='networkidle')
  await page.get_by_role('button',name='Continuar ·',exact=False).first.click()
  await page.get_by_role('group',name='Cores',exact=True).wait_for()
  expected=['rgb(199, 55, 55)','rgb(238, 219, 54)','rgb(40, 111, 190)','rgb(238, 141, 40)','rgb(64, 148, 75)','rgb(179, 139, 204)','rgb(229, 119, 170)','rgb(136, 85, 47)','rgb(23, 23, 23)','rgb(85, 85, 85)','rgb(255, 255, 255)','rgb(219, 204, 172)']
  css=await page.evaluate('''()=>Array.from(document.styleSheets).flatMap(s=>{try{return Array.from(s.cssRules,r=>r.cssText)}catch{return []}}).filter(r=>r.includes('--swatch-')||r.includes('button:disabled'))''')
  (ROOT/'processed-css.json').write_text(json.dumps(css,indent=2))
  assert any('--swatch-red: #c73737' in r for r in css),css
  styles=[]
  for frozen in [False,True]:
   if frozen:
    await page.evaluate('''async()=>{const db=await import('/src/lib/tactile/db.ts');const w=(await db.all('executions'))[0];await db.finalize(w.id);}''')
    await page.goto('http://localhost:8080/vistoria',wait_until='networkidle')
    await page.get_by_role('button',name='Conferir finalizada',exact=False).first.click()
    await page.get_by_role('button',name='Condições · 5/6',exact=True).click()
   for dark in [False,True]:
    await page.evaluate('(dark)=>document.documentElement.classList.toggle("dark",dark)',dark)
    group=page.get_by_role('group',name='Cores',exact=True)
    colors=await group.locator('.colour-swatch').evaluate_all('els=>els.map(e=>getComputedStyle(e).backgroundColor)')
    filters=await group.evaluate('g=>{const els=[g,...g.querySelectorAll("button,.colour-swatch")];for(let a=g.parentElement;a;a=a.parentElement)els.push(a);return els.map(e=>getComputedStyle(e).filter)}')
    assert colors==expected,colors
    assert all(f=='none' for f in filters),filters
    assert await group.get_by_role('button',name='vermelho',exact=True).is_disabled()==frozen
    assert await group.get_by_role('button',name='vermelho',exact=True).get_attribute('aria-pressed')=='true'
    await group.screenshot(path=str(ROOT/f'{"frozen" if frozen else "editable"}-{"dark" if dark else "light"}.png'))
    styles.append({'frozen':frozen,'dark':dark,'colors':colors,'filters':filters})
  assert errors==[],errors
  # Reproduce the old presentation defect on synthetic frozen controls only.
  old=await page.add_style_tag(content='.tactile-flow button:disabled { filter: grayscale(1); }')
  assert await page.get_by_role('button',name='vermelho',exact=True).evaluate('b=>getComputedStyle(b).filter')=='grayscale(1)'
  await page.get_by_role('group',name='Cores',exact=True).screenshot(path=str(ROOT/'old-filter-reproduced.png'))
  await old.evaluate('s=>s.remove()')
  (ROOT/'evidence.json').write_text(json.dumps({'hashes':results,'styles':styles,'errors':errors},indent=2))
  print('PASS: 40 IndexedDB/finish/reassembly hashes vs WebCrypto; 4 colour states with computed colors, native disabled, selected check, no filters; no page errors')
  await browser.close()
asyncio.run(main())
