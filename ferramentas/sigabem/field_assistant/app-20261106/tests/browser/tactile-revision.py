import asyncio,json
from pathlib import Path
from playwright.async_api import async_playwright
ROOT=Path('/tmp/browser/revision'); SHOTS=ROOT/'screenshots'
async def rows(page,store):
 return await page.evaluate('''async(store)=>{const d=await new Promise(res=>{const r=indexedDB.open('gragoata-tactile',2);r.onsuccess=()=>res(r.result)});const a=await new Promise(res=>{const r=d.transaction(store).objectStore(store).getAll();r.onsuccess=()=>res(r.result)});d.close();return a}''',store)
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
  await page.evaluate('''async()=>{const d=await new Promise(res=>{const r=indexedDB.open('gragoata-tactile',2);r.onsuccess=()=>res(r.result)});await new Promise(res=>{const tx=d.transaction('packages','readwrite'),s=tx.objectStore('packages'),r=s.getAll();r.onsuccess=()=>{const pack=r.result[0],g=JSON.parse(new TextDecoder().decode(pack.files['map.geojson']));g.features.push({type:'Feature',geometry:{type:'Polygon',coordinates:[[[-43.13104,-22.90196],[-43.13088,-22.90196],[-43.13088,-22.90192],[-43.13104,-22.90192],[-43.13104,-22.90196]]]},properties:{nome:'Edificação sintética',building:true}});pack.files['map.geojson']=new TextEncoder().encode(JSON.stringify(g));s.put(pack)};tx.oncomplete=res});d.close()}''')
  await page.goto('http://localhost:8080/vistoria',wait_until='networkidle');await page.get_by_role('button',name='Iniciar missão',exact=True).first.click();await click(page,'Pronto, ir para o início');await page.wait_for_timeout(1200)
  await page.get_by_role('region',name='Mapa vetorial offline do segmento').screenshot(path=str(SHOTS/'map-off.png'))
  await click(page,'Textos desligados');await page.wait_for_timeout(600);await page.get_by_role('region',name='Mapa vetorial offline do segmento').screenshot(path=str(SHOTS/'map-on.png'))
  assert (SHOTS/'map-on.png').read_bytes()!=(SHOTS/'map-off.png').read_bytes();await click(page,'Centralizar segmento');await shot(page,'1-localizar')
  # deterministic original photo blob: ImageCapture substitute uses packaged PNG, never screenshot.
  png=await page.evaluate('''async()=>{const d=await new Promise(res=>{const r=indexedDB.open('gragoata-tactile',2);r.onsuccess=()=>res(r.result)});const a=await new Promise(res=>{const r=d.transaction('packages').objectStore('packages').getAll();r.onsuccess=()=>res(r.result)});d.close();const f=Object.entries(a[0].files).find(([k])=>k.endsWith('.png'));return Array.from(f[1])}''')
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
  await page.get_by_role('button',name='vermelho',exact=True).click();await page.get_by_role('button',name='Outra',exact=True).click();await page.get_by_label('Outra cor (até 80 caracteres)').fill('Cor custom sintética');await click(page,'Salvar rascunho')
  assert (await rows(page,'executions'))[0]['execution']['answers']['colour']=='Cor custom sintética'
  await page.get_by_role('group',name='Cores',exact=True).screenshot(path=str(SHOTS/'colours.png'))
  articles=page.locator('article');first=articles.first
  assert await first.get_by_role('img').count()==1
  await first.get_by_role('button',name='Usar esta foto',exact=True).click();old_photo=(await rows(page,'executions'))[0]['execution']['occurrences'][0]['photo_ids'][0]
  await first.get_by_role('button',name='Tirar outra',exact=True).click()
  await page.evaluate("()=>{window.ImageCapture=class{takePhoto(){return Promise.resolve(new Blob([new Uint8Array(window.photoBytes)],{type:'image/png'}))}}}")
  await first.get_by_role('button',name='Ativar câmera da ocorrência',exact=True).click();await first.get_by_role('button',name='Fotografar ocorrência 1',exact=True).click();await page.wait_for_timeout(650)
  new_photo=(await rows(page,'executions'))[0]['execution']['occurrences'][0]['photo_ids'][0];assert new_photo!=old_photo;assert any(x['id']==old_photo for x in await rows(page,'media'))
  second=articles.nth(1);await second.get_by_role('button',name='Fotografar ocorrência agora',exact=True).click();await second.get_by_role('button',name='Ativar câmera da ocorrência',exact=True).click();await second.get_by_role('button',name='Fotografar ocorrência 2',exact=True).click();await page.wait_for_timeout(650)
  assert (await rows(page,'executions'))[0]['execution']['occurrences'][1]['photo_ids']
  await articles.nth(2).get_by_role('button',name='Continuar sem foto',exact=True).click();await click(page,'Salvar rascunho');await shot(page,'5-occurrences-colours')
  await page.reload(wait_until='networkidle');await page.get_by_role('button',name='Continuar ·',exact=False).first.click();await page.wait_for_timeout(700)
  assert await page.get_by_label('Outra cor (até 80 caracteres)').input_value()=='Cor custom sintética'
  await click(page,'Revisar vistoria');await page.get_by_label('Você vistoriou todo o segmento?').select_option('partial');await shot(page,'6-revisar')
  await click(page,'Salvar para depois');await click(page,'Enviar agora');await page.get_by_role('dialog',name='Arquivo pronto').wait_for()
  async with page.expect_download() as d:await click(page,'Baixar arquivo')
  await (await d.value).save_as(str(ROOT/'result.zip'));await click(page,'Cancelar');await click(page,'Enviar agora')
  async with page.expect_download() as d:await click(page,'Baixar arquivo')
  await (await d.value).save_as(str(ROOT/'repeat.zip'));assert (ROOT/'result.zip').read_bytes()==(ROOT/'repeat.zip').read_bytes()
  await click(page,'Cancelar')
  await page.evaluate('''()=>{window.audit=[];for(const n of ['put','add','delete','clear']){const f=IDBObjectStore.prototype[n];IDBObjectStore.prototype[n]=function(...a){window.audit.push(this.name);return f.apply(this,a)}}const m=navigator.mediaDevices,f=m.getUserMedia.bind(m);m.getUserMedia=(...a)=>{window.audit.push('camera');return f(...a)}}''')
  for i,label in enumerate(['Localizar','Início','Filmar','Fim','Condições','Revisar']):await click(page,f'{label} · {i+1}/6')
  await page.wait_for_timeout(1200);assert await page.evaluate('window.audit')==[]
  await page.set_viewport_size({'width':390,'height':844});await click(page,'Início · 2/6');await shot(page,'mobile-inicio')
  assert await page.evaluate('document.documentElement.scrollWidth<=innerWidth')
  await page.set_viewport_size({'width':1280,'height':1800})
  await page.goto('http://localhost:8080/vistoria',wait_until='networkidle')
  # Fault injection only in synthetic saved execution; preserves copies for independent missing/corrupt cases.
  base=(await rows(page,'executions'))[0]
  saved_hash=(await rows(page,'media'))[0]['hash']
  await page.evaluate('''async()=>{const d=await new Promise(res=>{const r=indexedDB.open('gragoata-tactile',2);r.onsuccess=()=>res(r.result)});await new Promise(res=>{const tx=d.transaction(['executions','exports','media'],'readwrite'),r=tx.objectStore('executions').getAll();r.onsuccess=()=>{const w=r.result[0];w.state='finalized';w.stage=5;tx.objectStore('executions').put(w);tx.objectStore('exports').delete(w.id);const x=tx.objectStore('media').get(w.execution.media[0].id);x.onsuccess=()=>{window.savedReference=x.result.hash;delete x.result.hash;tx.objectStore('media').put(x.result)}};tx.oncomplete=res});d.close()}''')
  await page.reload(wait_until='networkidle');await page.get_by_role('button',name='Conferir finalizada',exact=False).first.click();await click(page,'Enviar agora');await page.get_by_text('Hash ausente',exact=False).first.wait_for();await shot(page,'7-missing-hash')
  async with page.expect_download() as d:await click(page,'Baixar foto 1 local')
  await (await d.value).save_as(str(ROOT/'preserved.png'))
  old_work=(await rows(page,'executions'))[0];await click(page,'Criar nova coleta vinculada');works=await rows(page,'executions');assert len(works)==2;assert any(x['execution'].get('supersedes_id')==old_work['id'] for x in works);assert next(x for x in works if x['id']==old_work['id'])==old_work
  await page.evaluate('saved=>{window.savedReference=saved}',saved_hash)
  await page.evaluate('''async()=>{const d=await new Promise(res=>{const r=indexedDB.open('gragoata-tactile',2);r.onsuccess=()=>res(r.result)});await new Promise(res=>{const tx=d.transaction(['media','chunks'],'readwrite'),r=tx.objectStore('media').getAll();r.onsuccess=()=>{const m=r.result.find(x=>x.hash===undefined);m.hash=window.savedReference;tx.objectStore('media').put(m);const c=tx.objectStore('chunks').get(JSON.stringify([m.id,0]));c.onsuccess=()=>{const b=new Uint8Array(c.result.blob.size);b.fill(42);tx.objectStore('chunks').put({...c.result,blob:new Blob([b],{type:'image/png'})})}};tx.oncomplete=res});d.close()}''')
  await click(page,'Enviar agora');await page.get_by_text('Hash divergente',exact=False).first.wait_for();await shot(page,'8-true-corruption')
  assert not await page.get_by_role('dialog',name='Arquivo pronto').count()
  assert errors==[],errors
  print('PASS ZIP success/idempotence; missing hash; true corruption; preservation download; finalized supersedes without mutation; custom/reload; disabled reasons; occurrence existing/retake/capture/without photo; frozen; map/races baseline. errors:',errors)
  await browser.close()
asyncio.run(main())

