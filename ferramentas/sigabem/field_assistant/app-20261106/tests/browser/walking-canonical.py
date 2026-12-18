import asyncio,json,hashlib,zipfile,io
from pathlib import Path
from playwright.async_api import async_playwright

OUT=Path('/tmp/browser/walking-canonical')
async def main():
    OUT.mkdir(parents=True,exist_ok=True)
    async with async_playwright() as p:
        browser=await p.chromium.launch(headless=True)
        context=await browser.new_context(viewport={'width':390,'height':844},accept_downloads=True)
        await context.add_init_script('''
          window.__syntheticOnly=true;
          navigator.mediaDevices.getUserMedia=async()=>{
            const canvas=document.createElement('canvas');canvas.width=480;canvas.height=270;
            const ctx=canvas.getContext('2d');let n=0;const timer=setInterval(()=>{ctx.fillStyle=n++%2?'#336655':'#eebb33';ctx.fillRect(0,0,480,270);ctx.fillStyle='#ffffff';ctx.font='25px sans-serif';ctx.fillText('Ensaio sintético '+n,20,80);},80);
            window.__cameraCalls=(window.__cameraCalls||0)+1;window.__cameraCanvas=canvas;const stream=canvas.captureStream(12);
            stream.getVideoTracks()[0].addEventListener('ended',()=>clearInterval(timer));return stream;
          };
          window.ImageCapture=class {constructor(track){} takePhoto(){return new Promise(resolve=>window.__cameraCanvas.toBlob(resolve,'image/png'));}};
          navigator.geolocation.watchPosition=(ok,fail)=>{setTimeout(()=>fail({code:1,message:'Denied synthetic test'}),0);return 1;};navigator.geolocation.clearWatch=()=>{};
        ''')
        page=await context.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
        await page.goto('http://localhost:8080/',wait_until='domcontentloaded')
        await page.get_by_label('Arquivo do pacote de missões').set_input_files('/tmp/walking-mission.zip')
        await page.get_by_role('region',name='Prévia Caminhada').wait_for()
        counts=await page.evaluate('''async()=>{const s=await import('/src/lib/walking/store.ts');return {missions:(await s.all('missions')).length,drafts:(await s.list()).length};}''')
        assert counts=={'missions':0,'drafts':0}
        await page.screenshot(path=str(OUT/'preview.png'))
        await page.get_by_role('button',name='Confirmar importação Caminhada').click()
        await page.get_by_role('region',name='Prévia Caminhada').wait_for(state='hidden')
        await page.get_by_role('link',name='Caminhada',exact=True).click()
        await page.get_by_role('button',name='Iniciar nova execução').click()
        await page.get_by_role('region',name='Mapa offline da Caminhada').wait_for()
        await page.get_by_role('button',name='Textos',exact=True).click()
        await page.get_by_role('button',name='Textos',exact=True).click()
        await page.get_by_role('button',name='Solicitar GPS opcional',exact=True).click()
        await page.get_by_text('GPS: Sem permissão',exact=True).wait_for()
        await page.screenshot(path=str(OUT/'locate.png'))
        await page.get_by_role('button',name='Confirmar início',exact=True).click()
        assert await page.get_by_role('button',name='Marcar ocorrência',exact=True).is_disabled()
        await page.get_by_role('button',name='Abrir câmera',exact=True).click()
        await page.get_by_role('button',name='Iniciar gravação',exact=True).click()
        await page.wait_for_timeout(600)
        await page.get_by_role('button',name='Marcar ocorrência',exact=True).click()
        await page.get_by_role('checkbox',name='Bloqueio',exact=True).check()
        await page.get_by_label('Ponto bloqueado (opcional)').select_option('p1')
        await page.get_by_role('button',name='Fotografar',exact=True).click()
        await page.get_by_role('img',name='Foto guardada da ocorrência 1').wait_for()
        await page.wait_for_function("document.querySelector('img[alt=\"Foto guardada da ocorrência 1\"]').naturalWidth>0")
        await page.get_by_role('button',name='Passei por Ponto dois',exact=True).click()
        await page.get_by_text('Não visitado · Ponto um',exact=True).wait_for()
        await page.screenshot(path=str(OUT/'recording-partial.png'))
        await page.wait_for_timeout(700)
        await page.get_by_role('button',name='Encerrar antes do destino',exact=True).click()
        await page.get_by_role('button',name='Aceitar vídeo',exact=True).wait_for()
        assert await page.get_by_role('button',name='Concluir e guardar localmente',exact=True).is_disabled()
        await page.get_by_role('button',name='Aceitar vídeo',exact=True).click()
        await page.get_by_role('button',name='Concluir e guardar localmente',exact=True).click()
        await page.get_by_text('Caminhada guardada · somente leitura.',exact=True).wait_for()
        await page.screenshot(path=str(OUT/'frozen-partial.png'))
        await page.get_by_role('button',name='Preparar ZIP',exact=True).click()
        await page.get_by_role('button',name='Baixar ZIP preparado',exact=True).wait_for()
        async with page.expect_download() as d:
            await page.get_by_role('button',name='Baixar ZIP preparado',exact=True).click()
        path=OUT/'result-partial.zip';await (await d.value).save_as(path)
        with zipfile.ZipFile(path) as z:
            result=json.loads(z.read('results.json'));e=result['executions'][0]
            assert e['status']=='partial' and e['events'][-1]['arrived']==False
            assert [v['point_id'] for v in e['events'] if v['type']=='passage']==['p2']
            assert len(e['media'])==2 and e['telemetry_file']==None
            for m in e['media']:assert hashlib.sha256(z.read(m['file'])).hexdigest()==m['sha256']
        await page.get_by_role('button',name='Nova tentativa · nova execução',exact=True).click()
        await page.get_by_role('region',name='Mapa offline da Caminhada').wait_for()
        await page.get_by_role('button',name='Confirmar início',exact=True).click()
        await page.get_by_role('button',name='Abrir câmera',exact=True).click()
        await page.get_by_role('button',name='Iniciar gravação',exact=True).click()
        await page.wait_for_timeout(400)
        await page.get_by_role('button',name='Passei por Ponto um',exact=True).click()
        await page.wait_for_timeout(400)
        await page.get_by_role('button',name='Passei por Ponto dois',exact=True).click()
        await page.wait_for_timeout(400)
        await page.get_by_role('button',name='Cheguei ao destino · encerrar',exact=True).click()
        await page.get_by_role('button',name='Aceitar vídeo',exact=True).click()
        await page.get_by_role('button',name='Concluir e guardar localmente',exact=True).click()
        await page.get_by_text('Caminhada guardada · somente leitura.',exact=True).wait_for()
        await page.get_by_role('button',name='Preparar ZIP',exact=True).click()
        await page.get_by_role('button',name='Baixar ZIP preparado',exact=True).wait_for()
        async with page.expect_download() as d:await page.get_by_role('button',name='Baixar ZIP preparado',exact=True).click()
        await (await d.value).save_as(OUT/'result-completed.zip')
        with zipfile.ZipFile(OUT/'result-completed.zip') as z:
            e2=json.loads(z.read('results.json'))['executions'][0];assert e2['status']=='completed' and e2['id']!=e['id'] and len(e2['media'])==1
        # Reload frozen page via the dated list; no camera reopened and original remains.
        await page.get_by_role('button',name='Voltar',exact=True).click()
        await page.reload(wait_until='domcontentloaded')
        rows=await page.evaluate("async()=>{const s=await import('/src/lib/walking/store.ts');return await s.list();}")
        assert len(rows)==2 and all(r['state']=='prepared' for r in rows)
        await page.get_by_role('button',name='Apagar execução de',exact=False).first.click()
        await page.get_by_role('button',name='Cancelar',exact=True).click()
        assert await page.get_by_role('button',name='Apagar execução de',exact=False).count()==2
        await page.get_by_role('button',name='Apagar execução de',exact=False).first.click()
        await page.get_by_role('button',name='Apagar esta execução',exact=True).click()
        await page.wait_for_function("async()=>{const s=await import('/src/lib/walking/store.ts');return (await s.list()).length===1;}")
        await page.screenshot(path=str(OUT/'dated-list.png'))
        assert await page.get_by_role('button',name='Iniciar nova execução').count()==1
        assert await page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        assert not errors,errors
        (OUT/'report.json').write_text(json.dumps({'url':page.url,'partial':e,'completed':e2,'errors':errors,'viewport':'390x844','source':'real app routes; canvas -> native MediaRecorder; original photos; denied GPS'},ensure_ascii=False,indent=2))
        print('Mobile canonical flow passed: preview, real recording/photo, skip/partial, full, new execution, ZIP/hash oracle, reload, cancel/delete; errors',errors)
        await browser.close()
asyncio.run(main())

