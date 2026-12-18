import asyncio,json
from pathlib import Path
from playwright.async_api import async_playwright
ROOT=Path('/tmp/browser/occurrence-race'); SHOTS=ROOT/'screenshots'
async def rows(page,store):
 return await page.evaluate('''async(store)=>{const d=await new Promise(res=>{const r=indexedDB.open('gragoata-tactile');r.onsuccess=()=>res(r.result)});const a=await new Promise(res=>{const r=d.transaction(store).objectStore(store).getAll();r.onsuccess=()=>res(r.result)});d.close();return a}''',store)
async def shot(page,name):
 await page.screenshot(path=str(SHOTS/(name+'.png')))
async def click(page,name):
 await page.get_by_role('button',name=name,exact=True).click();await page.wait_for_timeout(250)
async def main():
 async with async_playwright() as p:
  browser=await p.chromium.launch(headless=True,args=['--use-fake-ui-for-media-stream','--use-fake-device-for-media-stream'])
  ctx=await browser.new_context(viewport={'width':1280,'height':1800},permissions=['camera'])
  page=await ctx.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
  await page.goto('http://localhost:8080',wait_until='networkidle')
  await page.locator('input[type=file]').first.set_input_files('/dev-server/tests/fixtures/tactile/missions-profile-2.zip');await page.wait_for_timeout(700)
  # Synthetic fixture enrichment in test storage only: named buildings, no real field data.
  await page.evaluate('''async()=>{const d=await new Promise(res=>{const r=indexedDB.open('gragoata-tactile');r.onsuccess=()=>res(r.result)});await new Promise(res=>{const tx=d.transaction('packages','readwrite'),s=tx.objectStore('packages'),r=s.getAll();r.onsuccess=()=>{const pack=r.result[0],g=JSON.parse(new TextDecoder().decode(pack.files['map.geojson']));g.features.push({type:'Feature',geometry:{type:'Polygon',coordinates:[[[-43.13104,-22.90196],[-43.13088,-22.90196],[-43.13088,-22.90192],[-43.13104,-22.90192],[-43.13104,-22.90196]]]},properties:{nome:'Edificação sintética',building:true}});pack.files['map.geojson']=new TextEncoder().encode(JSON.stringify(g));s.put(pack)};tx.oncomplete=res});d.close()}''')
  await page.goto('http://localhost:8080/vistoria',wait_until='networkidle');await page.get_by_role('button',name='Iniciar missão',exact=True).first.click();await click(page,'Pronto, ir para o início');await page.wait_for_timeout(1200)
  await page.get_by_role('region',name='Mapa vetorial offline do segmento').screenshot(path=str(SHOTS/'map-off.png'))
  await click(page,'Textos desligados');await page.wait_for_timeout(600);await page.get_by_role('region',name='Mapa vetorial offline do segmento').screenshot(path=str(SHOTS/'map-on.png'))
  assert (SHOTS/'map-on.png').read_bytes()!=(SHOTS/'map-off.png').read_bytes();await click(page,'Centralizar segmento');await shot(page,'1-localizar')
  # deterministic original photo blob: ImageCapture substitute uses packaged PNG, never screenshot.
  png=await page.evaluate('''async()=>{const d=await new Promise(res=>{const r=indexedDB.open('gragoata-tactile');r.onsuccess=()=>res(r.result)});const a=await new Promise(res=>{const r=d.transaction('packages').objectStore('packages').getAll();r.onsuccess=()=>res(r.result)});d.close();const f=Object.entries(a[0].files).find(([k])=>k.endsWith('.png'));return Array.from(f[1])}''')
  await page.evaluate('''bytes=>{window.photoBytes=bytes;window.photoMode='success';window.ImageCapture=class{takePhoto(){if(window.photoMode==='reject')return Promise.reject(Error('synthetic rejection'));if(window.photoMode==='pending')return new Promise(res=>{window.resolvePhoto=()=>res(new Blob([new Uint8Array(bytes)],{type:'image/png'}))});return Promise.resolve(new Blob([new Uint8Array(bytes)],{type:'image/png'}))}}}''',png)
  await click(page,'Localizei o início')
  assert await page.get_by_role('button',name='Revisar · 6/6',exact=True).is_disabled();assert await page.get_by_label('Blocos no início do segmento').is_visible()
  assert await page.get_by_role('button',name='Ir para filmar',exact=True).is_disabled();assert await page.get_by_label('Blocos no início do segmento').is_visible()
  await shot(page,'0-disabled-reason')
  assert await page.get_by_text('Responda se há blocos de alerta neste extremo.',exact=False).is_visible()
  await click(page,'Salvar rascunho')
  await page.get_by_label('Blocos no início do segmento').select_option('present')
  await click(page,'Fotografar blocos');await page.get_by_text('Foto guardada; confira antes de aceitar',exact=True).wait_for();await shot(page,'photo-one-check')
  await page.get_by_role('button',name='Aceitar foto',exact=True).first.click();await page.wait_for_timeout(300);await shot(page,'photo-two-checks')
  await click(page,'Tirar outra foto');assert await page.get_by_role('button',name='Ir para filmar',exact=True).is_disabled();assert await page.get_by_label('Blocos no início do segmento').is_visible()
  await click(page,'Fotografar blocos');await page.get_by_role('button',name='Aceitar foto',exact=True).first.click();await page.wait_for_timeout(300)
  await page.get_by_role('button',name='Foto do caminho',exact=False).first.click();await click(page,'Fotografar caminho');await page.get_by_role('button',name='Aceitar foto',exact=True).first.click();await page.wait_for_timeout(300);await shot(page,'2-inicio');await page.set_viewport_size({'width':390,'height':844});await page.evaluate('window.scrollBy(0,500)');await page.wait_for_timeout(250);await shot(page,'mobile-draft');assert await page.evaluate('document.documentElement.scrollWidth<=innerWidth');await page.set_viewport_size({'width':1280,'height':1800})
  assert len(await rows(page,'media'))==3
  await click(page,'Ir para filmar');await page.wait_for_timeout(500)
  assert await page.get_by_role('button',name='Gravar vídeo',exact=True).is_visible()
  assert not any(x['record']['kind']=='video' for x in await rows(page,'media'))
  assert await page.get_by_role('button',name='Continuar',exact=True).is_disabled();assert await page.get_by_role('button',name='Gravar vídeo',exact=True).is_visible()
  assert await page.get_by_label('Prévia da câmera traseira').evaluate('(v)=>!!v.srcObject')
  await shot(page,'3-preview-not-recording')
  await click(page,'Gravar vídeo');await page.wait_for_timeout(1100);await click(page,'Fotografar ocorrência');await page.get_by_text('Ocorrência e foto guardadas.',exact=True).wait_for()
  w=(await rows(page,'executions'))[0];assert len(w['execution']['occurrences'][0]['photo_ids'])==1
  occurrence=w['execution']['occurrences'][0];photo_id=occurrence['photo_ids'][0]
  assert next(x['record'] for x in await rows(page,'media') if x['record']['id']==photo_id)['endpoint'] is None
  assert occurrence['media_id'] and occurrence['seconds']>=0
  await page.evaluate("window.photoMode='reject'");await click(page,'Fotografar ocorrência');await page.get_by_text('Marcação preservada;',exact=False).wait_for()
  await page.evaluate('delete window.ImageCapture');await page.wait_for_timeout(1100);await click(page,'Marcar ocorrência');await page.get_by_text('Marcação preservada;',exact=False).wait_for()
  await page.evaluate('''()=>{window.photoMode='pending';window.ImageCapture=class{takePhoto(){return new Promise(res=>window.resolvePhoto=()=>res(new Blob([new Uint8Array(window.photoBytes)],{type:'image/png'})))}}}''');await page.wait_for_timeout(1100)
  await click(page,'Fotografar ocorrência');await shot(page,'3-filmar-pending');await click(page,'Parar filmagem')
  assert await page.get_by_role('button',name='Gravar novamente',exact=True).is_visible()
  assert await page.get_by_role('button',name='Continuar',exact=True).is_disabled()
  await page.evaluate('window.resolvePhoto()');await page.get_by_text('Ocorrência e foto guardadas.',exact=True).wait_for();await page.wait_for_timeout(500)
  assert await page.get_by_role('button',name='Continuar',exact=True).is_disabled();assert await page.get_by_role('button',name='Gravar novamente',exact=True).is_visible()
  await click(page,'Aceitar vídeo');await click(page,'Gravar novamente');assert await page.get_by_role('button',name='Gravar vídeo',exact=True).is_visible();assert await page.get_by_label('Prévia da câmera traseira').evaluate('(v)=>!!v.srcObject')
  await click(page,'Gravar vídeo');await page.wait_for_timeout(1200)
  await page.evaluate('''()=>{window.failMediaOnce=true;const f=IDBObjectStore.prototype.put;IDBObjectStore.prototype.put=function(...args){if(this.name==='media'&&args[0].state==='saved'&&window.failMediaOnce){window.failMediaOnce=false;this.transaction.abort();throw Error('synthetic stop persistence failure')}return f.apply(this,args)}}''')
  await click(page,'Parar filmagem');assert await page.get_by_role('button',name='Continuar',exact=True).is_disabled();assert await page.get_by_role('button',name='Gravar novamente',exact=True).is_visible()
  await page.get_by_role('button',name='Recuperar chunks guardados',exact=True).click();await page.wait_for_timeout(500)
  await page.get_by_role('button',name='Aceitar vídeo',exact=True).last.click();await page.wait_for_timeout(300)
  media=await rows(page,'media');assert len([x for x in media if x['record']['kind']=='video'])==2
  w=(await rows(page,'executions'))[0];assert len(w['execution']['occurrences'])==4;assert all('media_id' in o and 'seconds' in o for o in w['execution']['occurrences'])
  await shot(page,'3-video-accepted');await click(page,'Continuar')
  await page.get_by_label('Blocos no final do segmento').select_option('absent');assert await page.get_by_role('button',name='Continuar',exact=True).is_disabled();assert await page.get_by_label('Blocos no final do segmento').is_visible()
  # attachment is alternative with no invented clock/GPS
  await page.get_by_text('Anexar original / câmera nativa',exact=True).click();photo=ROOT/'original.png';photo.write_bytes(bytes(png));await page.get_by_label('Foto original',exact=True).set_input_files(str(photo));await page.wait_for_timeout(500)
  await page.get_by_role('button',name='Aceitar foto',exact=True).first.click();await page.wait_for_timeout(300);await shot(page,'4-fim');await click(page,'Continuar');await ctx.set_offline(True);await shot(page,'5-condicoes');await ctx.set_offline(False)
  # Deferred occurrence capture: double dispatch, explicit no-photo and preserved late bytes.
  await page.evaluate("""()=>{window.photoCalls=0;window.originalGetUserMedia=navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);window.streams=[];navigator.mediaDevices.getUserMedia=async(...a)=>{const s=await window.originalGetUserMedia(...a);window.streams.push(s);return s};window.ImageCapture=class{takePhoto(){window.photoCalls++;return new Promise(res=>window.resolvePhoto=()=>res(new Blob([new Uint8Array(window.photoBytes)],{type:'image/png'})))}}}""")
  first=page.locator('article').first
  old=(await rows(page,'executions'))[0]['execution']['occurrences'][0]['photo_ids'][0]
  before=len(await rows(page,'media'))
  await first.get_by_role('button',name='Tirar outra',exact=True).click()
  await first.get_by_role('button',name='Ativar câmera da ocorrência',exact=True).click()
  await first.locator("video").evaluate("async v => { while (!v.srcObject?.active) await new Promise(r => setTimeout(r, 50)); }")
  await page.wait_for_function("Array.from(document.querySelectorAll('button')).some(b=>b.textContent==='Fotografar ocorrência 1' && !b.disabled)")
  await first.get_by_role('button',name='Fotografar ocorrência 1',exact=True).evaluate('(b)=>{b.click();b.click()}')
  await page.wait_for_function('window.photoCalls===1')
  assert await first.get_by_role('button',name='Fotografar ocorrência 1',exact=True).is_disabled()
  await shot(page,'9-pending-double')
  await first.get_by_role('button',name='Continuar sem foto',exact=True).click()
  assert await page.evaluate("window.streams.at(-1).getTracks().every(t=>t.readyState==='ended')")
  await page.evaluate('window.resolvePhoto()');await page.wait_for_timeout(800)
  assert (await rows(page,'executions'))[0]['execution']['occurrences'][0]['photo_ids']==[]
  assert len(await rows(page,'media'))==before+1
  assert any(m['id']==old for m in await rows(page,'media'))
  assert not await page.get_by_text('Nova foto selecionada; original anterior preservado.',exact=True).count()
  await shot(page,'10-no-photo-late')
  # Success closes tracks and retry is explicit.
  await page.evaluate("""()=>{window.ImageCapture=class{takePhoto(){return Promise.resolve(new Blob([new Uint8Array(window.photoBytes)],{type:'image/png'}))}}}""")
  await first.get_by_role('button',name='Fotografar ocorrência agora',exact=True).click()
  await first.get_by_role('button',name='Ativar câmera da ocorrência',exact=True).click()
  await first.locator("video").evaluate("async v => { while (!v.srcObject?.active) await new Promise(r => setTimeout(r, 50)); }")
  await page.wait_for_function("Array.from(document.querySelectorAll('button')).some(b=>b.textContent==='Fotografar ocorrência 1' && !b.disabled)")
  await first.get_by_role('button',name='Fotografar ocorrência 1',exact=True).click()
  await first.get_by_text('Nova foto selecionada; original anterior preservado.',exact=True).wait_for()
  assert await page.evaluate("window.streams.at(-1).getTracks().every(t=>t.readyState==='ended')")
  assert (await rows(page,'executions'))[0]['execution']['occurrences'][0]['photo_ids']
  # Pending close invalidates selection and stops tracks. Existing selection remains.
  selected=(await rows(page,'executions'))[0]['execution']['occurrences'][0]['photo_ids']
  await page.evaluate("""()=>{window.ImageCapture=class{takePhoto(){return new Promise(res=>window.resolvePhoto=()=>res(new Blob([new Uint8Array(window.photoBytes)],{type:'image/png'})))}}}""")
  await first.get_by_role('button',name='Tirar outra',exact=True).click()
  await first.get_by_role('button',name='Ativar câmera da ocorrência',exact=True).click()
  await first.locator("video").evaluate("async v => { while (!v.srcObject?.active) await new Promise(r => setTimeout(r, 50)); }")
  await page.wait_for_function("Array.from(document.querySelectorAll('button')).some(b=>b.textContent==='Fotografar ocorrência 1' && !b.disabled)")
  await first.get_by_role('button',name='Fotografar ocorrência 1',exact=True).click();await page.wait_for_timeout(200)
  await first.get_by_role('button',name='Fechar câmera',exact=True).click()
  assert await page.evaluate("window.streams.at(-1).getTracks().every(t=>t.readyState==='ended')")
  await page.evaluate('window.resolvePhoto()');await page.wait_for_timeout(700)
  assert (await rows(page,'executions'))[0]['execution']['occurrences'][0]['photo_ids']==selected
  # Unmount Conditions via earlier tab closes tracks and invalidates pending selection.
  await first.get_by_role('button',name='Tirar outra',exact=True).click()
  await first.get_by_role('button',name='Ativar câmera da ocorrência',exact=True).click()
  await first.locator("video").evaluate("async v => { while (!v.srcObject?.active) await new Promise(r => setTimeout(r, 50)); }")
  await page.wait_for_function("Array.from(document.querySelectorAll('button')).some(b=>b.textContent==='Fotografar ocorrência 1' && !b.disabled)")
  await first.get_by_role('button',name='Fotografar ocorrência 1',exact=True).click();await page.wait_for_timeout(200)
  await click(page,'Localizar · 1/6')
  assert await page.evaluate("window.streams.at(-1).getTracks().every(t=>t.readyState==='ended')")
  await page.evaluate('window.resolvePhoto()');await page.wait_for_timeout(800)
  assert (await rows(page,'executions'))[0]['execution']['occurrences'][0]['photo_ids']==selected
  await click(page,'Condições · 5/6');await shot(page,'11-preserved-after-unmount')
  assert errors==[],errors
  print('PASS deferred double dispatch; no-photo late selection; bytes preserved; close/success/unmount tracks ended; recording stop race baseline; no console errors')
  await browser.close()
asyncio.run(main())

