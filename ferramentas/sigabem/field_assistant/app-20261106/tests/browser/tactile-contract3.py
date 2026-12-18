import asyncio,json
from pathlib import Path
from playwright.async_api import async_playwright
async def main():
 Path('/tmp/browser/contract3').mkdir(parents=True,exist_ok=True)
 import zipfile
 with zipfile.ZipFile('tests/fixtures/tactile/missions-profile-3.zip') as z:
  missions=json.loads(z.read('missions.json'));Path('/tmp/browser/contract3/photo.png').write_bytes(z.read(missions[0]['locator']['detail_file']))
 async with async_playwright() as p:
  browser=await p.chromium.launch(headless=True,args=['--use-fake-device-for-media-stream','--use-fake-ui-for-media-stream'])
  ctx=await browser.new_context(viewport={'width':390,'height':844},permissions=['camera'])
  page=await ctx.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
  await page.goto('http://localhost:8080',wait_until='networkidle')
  await page.get_by_label('Arquivo do pacote de missões').set_input_files('/dev-server/tests/fixtures/tactile/missions-profile-3.zip')
  await page.wait_for_timeout(1200)
  await page.goto('http://localhost:8080/vistoria',wait_until='networkidle')
  await page.evaluate('()=>{navigator.geolocation.getCurrentPosition=(_,fail)=>fail({code:1,message:"Permission denied"});navigator.geolocation.watchPosition=(_,fail)=>{fail({code:1,message:"Permission denied"});return 1;}}')
  await page.get_by_role('button',name='Iniciar missão',exact=True).nth(2).click()
  await page.get_by_role('button',name='Configurar aparelho').click()
  await page.get_by_label('GPS',exact=True).check()
  await page.get_by_role('button',name='Pronto, ir para o início').click()
  await page.wait_for_timeout(600)
  await page.get_by_role('button',name='Localizei o início').click()
  await page.get_by_role('button',name='Marcar ocorrência',exact=True).wait_for()
  assert await page.get_by_role('button',name='Marcar ocorrência',exact=True).is_disabled()
  await page.get_by_role('button',name='Gravar',exact=True).click()
  await page.get_by_role('button',name='Próximo segmento').wait_for()
  await page.wait_for_timeout(350)
  marker=page.get_by_role('button',name='Marcar ocorrência',exact=True)
  assert await marker.get_attribute('title')=='Marcar ocorrência'
  assert (await marker.bounding_box())['y'] < (await page.get_by_label('Prévia da câmera traseira').bounding_box())['y']
  await marker.click()
  await page.wait_for_timeout(300)
  await marker.screenshot(path='/tmp/browser/contract3/occurrence-top.png')
  for i in range(2):
   await page.wait_for_timeout(700);await page.get_by_role('button',name='Próximo segmento').click()
  await page.get_by_role('button',name='Encerrar percurso').wait_for()
  await page.wait_for_timeout(1300)
  await page.get_by_role('button',name='Encerrar percurso').click()
  await page.wait_for_timeout(1500)
  await page.screenshot(path='/tmp/browser/contract3/film.png')
  await page.get_by_role('button',name='Aceitar vídeo').click()
  await page.get_by_role('button',name='Vídeo aceito').wait_for()
  await page.get_by_role('button',name='Continuar').click()
  for i in range(3):
   for stage in ['start','end']:
    await page.get_by_role('button',name='Direcional',exact=True).click();await page.wait_for_timeout(350)
    await page.get_by_role('button',name='Foto do caminho',exact=True).click()
    await page.locator('input[type=file]').first.set_input_files('/tmp/browser/contract3/photo.png');await page.wait_for_timeout(700)
    point=('B' if stage=='start' else 'A') if i==1 else ('A' if stage=='start' else 'B')
    photo=page.get_by_role('img',name=f"Foto guardada do caminho no {'início' if stage=='start' else 'final'} · {point}",exact=True)
    await photo.wait_for()
    await page.wait_for_function('(alt)=>{const img=Array.from(document.images).find(i=>i.alt===alt);return img && img.complete && img.naturalWidth>0;}',arg=await photo.get_attribute('alt'))
    original=Path('/tmp/browser/contract3/photo.png').read_bytes()
    actual=await photo.evaluate('async img=>Array.from(new Uint8Array(await (await fetch(img.src)).arrayBuffer()))')
    assert bytes(actual)==original
    await photo.scroll_into_view_if_needed()
    if i==1:await page.screenshot(path=f'/tmp/browser/contract3/photo-B-A-{stage}.png')
    await page.get_by_role('button',name='Aceitar foto',exact=True).click();await page.wait_for_timeout(250)
    assert await page.get_by_role('img',name=await photo.get_attribute('alt'),exact=True).count()==1
    await page.get_by_role('button',name='Informar condições' if stage=='end' else 'Continuar',exact=True).click();await page.wait_for_timeout(300)
   for select in await page.locator('select:visible').all():
    await select.select_option('unknown');await page.wait_for_timeout(300)
   for group in await page.get_by_role('group').all():
    option=group.get_by_role('button',name='Não sei informar',exact=True)
    if await option.count():await option.click();await page.wait_for_timeout(300)
   await page.get_by_role('button',name='Continuar',exact=True).click();await page.wait_for_timeout(500)
  await page.screenshot(path='/tmp/browser/contract3/review.png')
  async with page.expect_download() as info:
   await page.get_by_role('button',name='Salvar vistoria').click()
  download=await info.value;await download.save_as('/tmp/browser/contract3/full-sequence.zip')
  await page.screenshot(path='/tmp/browser/contract3/full-sequence.png')
  await page.evaluate('''() => { window.shareCalls=0; navigator.canShare=()=>true; navigator.share=async ({files})=>{if(!files[0] || !navigator.userActivation.isActive)throw Error("Missing gesture or prepared file");window.shareCalls++;}; }''')
  await page.wait_for_timeout(500)
  await page.get_by_role('button',name='Compartilhar ZIP preparado',exact=True).click()
  await page.get_by_text('Arquivo encaminhado ao sistema; recebimento não comprovado.',exact=True).wait_for()
  assert await page.evaluate('window.shareCalls') == 1
  await page.get_by_role('button',name='Diagnosticar originais locais',exact=True).click()
  await page.get_by_role('heading',name='Diagnóstico dos originais locais',exact=True).wait_for()
  assert await page.get_by_text('Verificada',exact=False).count() > 0
  await page.get_by_role('button',name='Voltar às missões',exact=True).click()
  await page.wait_for_timeout(500)
  await page.get_by_role('button',name='Segmento 1 ·',exact=False).first.click()
  await page.get_by_role('heading',name='Revisar vistoria',exact=True).wait_for()
  await page.get_by_label('Vídeo aceito do segmento 1',exact=True).wait_for()
  assert await page.get_by_text('Conservação: Não sei informar',exact=True).count()==3
  await page.get_by_label('Vídeo aceito do segmento 1',exact=True).evaluate('(video)=>video.play()')
  await page.wait_for_timeout(400)
  assert await page.get_by_label('Vídeo aceito do segmento 1',exact=True).evaluate('(v)=>v.currentTime')>0
  await page.screenshot(path='/tmp/browser/contract3/frozen-review.png')
  for combo,missionIndex in [('express-single',1),('express-sequence',0),('full-single',3)]:
   await page.get_by_role('button',name='Voltar às missões',exact=True).click();await page.wait_for_timeout(500)
   card=page.locator('li').filter(has=page.get_by_role('heading',name='Sintética '+combo.replace('-', ' '),exact=True)).first
   await card.get_by_role('button',name='Iniciar missão',exact=True).click()
   await page.get_by_role('button',name='Localizei o início').click()
   if combo=='full-single':
    await page.get_by_role('button',name='Direcional',exact=True).click();await page.wait_for_timeout(250)
    await page.get_by_role('button',name='Foto do caminho',exact=True).click();await page.locator('input[type=file]').first.set_input_files('/tmp/browser/contract3/photo.png');await page.wait_for_timeout(500)
    await page.get_by_role('button',name='Aceitar foto',exact=True).click();await page.wait_for_timeout(250)
    await page.get_by_role('button',name='Continuar',exact=True).click()
   await page.get_by_role('button',name='Gravar',exact=True).click();await page.wait_for_timeout(700)
   if combo=='express-sequence':
    for i in range(2):
     await page.get_by_role('button',name='Próximo segmento').click();await page.wait_for_timeout(700)
   await page.get_by_role('button',name='Encerrar percurso').click();await page.get_by_role('button',name='Aceitar vídeo').click();await page.get_by_role('button',name='Vídeo aceito').wait_for()
   await page.get_by_role('button',name='Continuar',exact=True).click()
   if combo=='full-single':
    await page.get_by_role('button',name='Direcional',exact=True).click();await page.wait_for_timeout(250)
    await page.get_by_role('button',name='Foto do caminho',exact=True).click();await page.locator('input[type=file]').first.set_input_files('/tmp/browser/contract3/photo.png');await page.wait_for_timeout(500)
    await page.get_by_role('button',name='Aceitar foto',exact=True).click();await page.wait_for_timeout(250)
    await page.get_by_role('button',name='Informar condições',exact=True).click();await page.wait_for_timeout(350)
    for select in await page.locator('select:visible').all():
     await select.select_option('unknown');await page.wait_for_timeout(200)
    for group in await page.get_by_role('group').all():
     option=group.get_by_role('button',name='Não sei informar',exact=True)
     if await option.count():await option.click();await page.wait_for_timeout(200)
    await page.get_by_role('button',name='Continuar',exact=True).click()
   async with page.expect_download() as result:
    await page.get_by_role('button',name='Salvar vistoria').click()
   await (await result.value).save_as('/tmp/browser/contract3/'+combo+'.zip')
   await page.screenshot(path='/tmp/browser/contract3/'+combo+'.png')
  assert not errors,errors
  print('full sequence real UI/ZIP passed; denied GPS; errors',errors)
  await browser.close()
asyncio.run(main())

