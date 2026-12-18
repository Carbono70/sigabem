import asyncio
from pathlib import Path
from playwright.async_api import async_playwright
ROOT=Path('/tmp/browser/required-conditions'); SHOTS=ROOT/'screenshots'
async def rows(page,store):
 return await page.evaluate('''async store=>{const d=await new Promise(res=>{const r=indexedDB.open('gragoata-tactile');r.onsuccess=()=>res(r.result)});const a=await new Promise(res=>{const r=d.transaction(store).objectStore(store).getAll();r.onsuccess=()=>res(r.result)});d.close();return a}''',store)
async def click(page,name):
 await page.get_by_role('button',name=name,exact=True).click();await page.wait_for_timeout(400)
async def shot(page,name):
 await page.screenshot(path=str(SHOTS/(name+'.png')))
async def inject_fail(page,store,state):
 await page.evaluate('''([store,state])=>{window.failNext={store,state};if(window.patched)return;window.patched=true;const f=IDBObjectStore.prototype.put;IDBObjectStore.prototype.put=function(...args){const q=window.failNext;if(q&&this.name===q.store&&args[0].state===q.state){window.failNext=null;const r=f.apply(this,args);this.transaction.abort();return r}return f.apply(this,args)}}''',[store,state])
async def main():
 SHOTS.mkdir(parents=True,exist_ok=True)
 async with async_playwright() as p:
  browser=await p.chromium.launch(headless=True,args=['--use-fake-ui-for-media-stream','--use-fake-device-for-media-stream'])
  ctx=await browser.new_context(viewport={'width':390,'height':844},permissions=['camera'])
  page=await ctx.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
  await page.goto('http://localhost:8080',wait_until='networkidle')
  await page.locator('input[type=file]').first.set_input_files('/dev-server/tests/fixtures/tactile/missions-profile-2.zip');await page.wait_for_timeout(800)
  await page.goto('http://localhost:8080/vistoria',wait_until='networkidle');await page.get_by_role('button',name='Iniciar missão',exact=True).first.click();await click(page,'Pronto, ir para o início');await click(page,'Localizei o início')
  png=await page.evaluate('''async()=>{const d=await new Promise(res=>{const r=indexedDB.open('gragoata-tactile');r.onsuccess=()=>res(r.result)});const a=await new Promise(res=>{const r=d.transaction('packages').objectStore('packages').getAll();r.onsuccess=()=>res(r.result)});d.close();return Array.from(Object.entries(a[0].files).find(([k])=>k.endsWith('.png'))[1])}''')
  await page.evaluate('''bytes=>{window.ImageCapture=class{takePhoto(){return Promise.resolve(new Blob([new Uint8Array(bytes)],{type:'image/png'}))}}}''',png)
  await page.get_by_role('button',name='Fechar câmera',exact=True).wait_for()
  assert await page.get_by_label('Prévia da câmera traseira').evaluate('(v)=>!!v.srcObject&&v.srcObject.active')
  for name in ['Alerta','Direcional']:
   svg=page.get_by_role('button',name=name,exact=True).locator('svg').first
   box=await svg.bounding_box();assert 48<=box['width']<=56 and 48<=box['height']<=56,box
  await shot(page,'0-mobile-start-icons')
  await page.evaluate('''()=>{window.cameraCalls=0;const m=navigator.mediaDevices,f=m.getUserMedia.bind(m);m.getUserMedia=(...a)=>{window.cameraCalls++;return f(...a)};window.lastStream=document.querySelector('video').srcObject}''')
  await click(page,'Fechar câmera');await page.wait_for_timeout(1300)
  assert await page.evaluate('window.lastStream.getTracks().every(t=>t.readyState==="ended")')
  assert await page.evaluate('window.cameraCalls')==0
  assert await page.get_by_role('button',name='Reabrir câmera',exact=True).is_enabled()
  await shot(page,'0-mobile-closed')
  await click(page,'Reabrir câmera');await page.get_by_role('button',name='Fechar câmera',exact=True).wait_for()
  assert await page.evaluate('window.cameraCalls')==1
  assert await page.get_by_role('button',name='Alerta',exact=True).get_attribute('aria-pressed')=='false'
  assert await page.get_by_role('button',name='Direcional',exact=True).get_attribute('aria-pressed')=='false'
  await inject_fail(page,'executions','draft');await click(page,'Direcional');await page.get_by_role('button',name='Tentar salvar novamente').wait_for();await shot(page,'1-save-failed')
  await click(page,'Tentar salvar novamente');await page.get_by_text('Salvo localmente neste aparelho',exact=True).wait_for()
  assert (await rows(page,'executions'))[0]['execution']['answers']['start_alert']=='absent'
  assert (await rows(page,'executions'))[0]['block_choices']
  await click(page,'Fotografar caminho');await page.get_by_role('button',name='Aceitar foto',exact=True).first.click();await page.wait_for_timeout(500);await shot(page,'2-explicit-directional')
  await click(page,'Ir para filmar');await page.wait_for_timeout(700)
  assert await page.get_by_label('Prévia da câmera traseira').evaluate('(v)=>!!v.srcObject&&v.srcObject.active')
  assert await page.get_by_role('button',name='Ativar câmera',exact=True).count()==0
  assert not any(x['record']['kind']=='video' for x in await rows(page,'media'))
  await shot(page,'3-preview')
  await click(page,'Gravar vídeo');await page.wait_for_timeout(1100);await click(page,'Parar filmagem')
  await page.get_by_role('button',name='Aceitar vídeo',exact=True).wait_for()
  assert await page.get_by_role('button',name='Continuar',exact=True).is_disabled()
  player=page.get_by_label('Vídeo guardado').first;await player.evaluate('(v)=>v.play()');await page.wait_for_timeout(250);assert await player.evaluate('(v)=>v.currentTime')>0
  await inject_fail(page,'executions','draft');await page.wait_for_timeout(1200)
  await page.get_by_role('button',name='Tentar salvar novamente').wait_for();await shot(page,'4-stopped-save-failure')
  assert await page.get_by_role('button',name='Aceitar vídeo',exact=True).is_enabled()
  # Acceptance must fail closed until the explicit retry succeeds.
  await click(page,'Aceitar vídeo');assert next(x for x in await rows(page,'media') if x['record']['kind']=='video')['record']['legibility']=='unconfirmed'
  await click(page,'Tentar salvar novamente');await click(page,'Aceitar vídeo');await page.get_by_text('Vídeo aceito e selecionado para continuar',exact=True).wait_for()
  assert await page.get_by_role('button',name='Continuar',exact=True).is_enabled();await shot(page,'5-accepted')
  old=[x for x in await rows(page,'media') if x['record']['kind']=='video'][0]
  await click(page,'Gravar novamente');assert await page.get_by_role('button',name='Gravar vídeo',exact=True).is_visible()
  assert len([x for x in await rows(page,'media') if x['record']['kind']=='video'])==1
  await click(page,'Gravar vídeo');await page.wait_for_timeout(1100);await inject_fail(page,'media','saved');await click(page,'Parar filmagem')
  await page.get_by_role('button',name='Recuperar chunks guardados',exact=True).wait_for();await shot(page,'6-stop-failed-recovery-visible')
  assert await page.get_by_role('button',name='Continuar',exact=True).is_disabled()
  await click(page,'Recuperar chunks guardados');await page.get_by_role('button',name='Aceitar vídeo',exact=True).click();await page.wait_for_timeout(500)
  assert await page.get_by_role('button',name='Continuar',exact=True).is_enabled()
  clips=[x for x in await rows(page,'media') if x['record']['kind']=='video'];assert len(clips)==2;preserved=next(x for x in clips if x['id']==old['id']);assert preserved['hash']==old['hash'];assert preserved['bytes']==old['bytes']
  await page.reload(wait_until='networkidle');await page.get_by_role('button',name='Segmento 1 · Rascunho',exact=False).first.click();await page.wait_for_timeout(700)
  assert await page.get_by_role('button',name='Continuar',exact=True).is_enabled();await shot(page,'7-resumed-accepted')
  await click(page,'Continuar');await page.get_by_role('button',name='Fechar câmera',exact=True).wait_for()
  assert await page.get_by_label('Prévia da câmera traseira').evaluate('(v)=>!!v.srcObject&&v.srcObject.active')
  await shot(page,'9-mobile-end-auto');await click(page,'Direcional')
  await click(page,'Fotografar caminho');await page.get_by_role('button',name='Aceitar foto',exact=True).first.click();await page.wait_for_timeout(400)
  await click(page,'Informar condições')
  assert await page.get_by_label('Umidade',exact=True).input_value()==''
  assert await page.get_by_role('button',name='Revisar vistoria',exact=True).is_enabled()
  assert await page.get_by_role('button',name='Revisar · 6/6',exact=True).is_disabled()
  await shot(page,'14-missing-conditions')
  await click(page,'Revisar vistoria');assert await page.get_by_role('heading',name='Condições e ocorrências').is_visible()
  for label in ['Umidade','Conservação','Limpeza','Continuidade interrompida?','Juntas','Origem da dimensão']:
   await page.get_by_label(label,exact=True).select_option('unknown')
  await page.get_by_role('group',name='Cor dos blocos de alerta',exact=True).get_by_role('button',name='Não sei informar',exact=True).click()
  await page.get_by_role('group',name='Cor dos blocos direcionais',exact=True).get_by_role('button',name='Não sei informar',exact=True).click()
  await page.get_by_label('Origem da dimensão',exact=True).select_option('measured')
  dim=page.get_by_label('Dimensão no avanço (cm)',exact=True)
  await dim.fill('2');await click(page,'Fim · 4/6');await click(page,'Informar condições')
  assert await page.get_by_label('Dimensão no avanço (cm)',exact=True).input_value()=='2'
  await page.get_by_label('Dimensão no avanço (cm)',exact=True).fill('25,5');await page.get_by_label('Dimensão no avanço (cm)',exact=True).blur()
  a=page.get_by_role('group',name='Cor dos blocos de alerta',exact=True)
  d=page.get_by_role('group',name='Cor dos blocos direcionais',exact=True)
  await a.get_by_role('button',name='Outra',exact=True).click()
  await page.get_by_label('Outra cor dos blocos de alerta (até 80 caracteres)',exact=True).fill('   ')
  assert await page.get_by_role('button',name='Revisar · 6/6',exact=True).is_disabled()
  await d.get_by_role('button',name='Outra',exact=True).click()
  ai=page.get_by_label('Outra cor dos blocos de alerta (até 80 caracteres)',exact=True)
  di=page.get_by_label('Outra cor dos blocos direcionais (até 80 caracteres)',exact=True)
  await ai.fill('a'*81);await di.fill('Azul especial');assert await ai.input_value()=='a'*80
  await a.get_by_role('button',name='Misturados',exact=True).click()
  assert await di.input_value()=='Azul especial'
  await a.scroll_into_view_if_needed();await shot(page,'11-alert-mixed-mobile')
  await d.scroll_into_view_if_needed();await shot(page,'12-directional-custom-mobile')
  await page.wait_for_timeout(1200)
  answers=(await rows(page,'executions'))[0]['execution']['answers']
  assert answers['alert_colour']=='misturados' and answers['directional_colour']=='Azul especial'
  assert 'colour' not in answers
  await page.reload(wait_until='networkidle');await page.get_by_role('button',name='Segmento 1 · Rascunho',exact=False).first.click()
  await page.get_by_role('group',name='Cor dos blocos de alerta',exact=True).wait_for()
  assert await page.get_by_role('group',name='Cor dos blocos de alerta',exact=True).get_by_role('button',name='Misturados',exact=True).get_attribute('aria-pressed')=='true'
  assert await page.get_by_label('Outra cor dos blocos direcionais (até 80 caracteres)',exact=True).input_value()=='Azul especial'
  await click(page,'Revisar vistoria')
  await page.get_by_text('Cor dos blocos de alerta: Misturados',exact=True).wait_for()
  await page.get_by_text('Cor dos blocos direcionais: Azul especial',exact=True).wait_for()
  assert await page.get_by_text('Você vistoriou todo o segmento?',exact=True).count()==0
  current=(await rows(page,'executions'))[0];assert current['execution']['coverage']=='unknown'
  assert sorted(current['complete_flow']['completed'])==[0,1,2,3,4],current['complete_flow']
  await shot(page,'10-mobile-review-draft')
  await click(page,'Enviar agora');await page.get_by_role('dialog',name='Arquivo pronto').wait_for()
  assert (await rows(page,'executions'))[0]['execution']['coverage']=='full'
  async with page.expect_download() as d:await click(page,'Baixar arquivo')
  await (await d.value).save_as(str(ROOT/'result.zip'));await click(page,'Cancelar')
  await page.evaluate('''()=>{window.audit=[];for(const n of ['put','add','delete','clear']){const f=IDBObjectStore.prototype[n];IDBObjectStore.prototype[n]=function(...a){window.audit.push(this.name);return f.apply(this,a)}}const m=navigator.mediaDevices,f=m.getUserMedia.bind(m);m.getUserMedia=(...a)=>{window.audit.push('camera');return f(...a)}}''')
  for i,label in enumerate(['Localizar','Início','Filmar','Fim','Condições','Revisar']):await click(page,f'{label} · {i+1}/6')
  await click(page,'Condições · 5/6')
  mixed=page.get_by_role('group',name='Cor dos blocos de alerta',exact=True).get_by_role('button',name='Misturados',exact=True)
  assert await mixed.is_disabled()
  swatch=mixed.locator('.colour-swatch')
  bg=await swatch.evaluate('(e)=>getComputedStyle(e).backgroundImage');assert 'conic-gradient' in bg and 'rgb' in bg
  filters=await swatch.evaluate('(e)=>{let a=[];while(e){a.push(getComputedStyle(e).filter);e=e.parentElement}return a}');assert all(v=='none' for v in filters),filters
  await mixed.scroll_into_view_if_needed();await shot(page,'13-frozen-mixed-real-colours')
  await click(page,'Filmar · 3/6')
  assert await page.get_by_role('button',name='Aceitar vídeo',exact=True).count()==0
  assert await page.get_by_role('button',name='Usar este vídeo aceito',exact=True).count()==0
  assert await page.get_by_text('Somente leitura — vistoria finalizada.',exact=False).count()==2
  await shot(page,'8-frozen-read-only')
  assert await page.evaluate('window.audit')==[]
  assert errors==[],errors
  print('PASS required explicit conditions/unknown/empty-other/back dirty dimensions/reload/shared tabs/finalize/ZIP and independent block colours/mixed/custom/reload/frozen real swatches/review/ZIP and mobile icons 56px/start-end auto/toggle tracks/autosave no reopen/coverage unknown before finalize-full after/explicit choices/autosave retry; preview no autostart; STOP/player/confirm/select/continue; stop persistence failure/recovery; old clip preserved; reload resume; ZIP; frozen zero writes/camera; page errors:',errors)
  await browser.close()
asyncio.run(main())
