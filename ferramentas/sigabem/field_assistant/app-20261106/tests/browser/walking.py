import asyncio,json
from pathlib import Path
from playwright.async_api import async_playwright

async def main():
    out=Path('/tmp/browser/walking');out.mkdir(parents=True,exist_ok=True)
    async with async_playwright() as p:
        browser=await p.chromium.launch(headless=True)
        context=await browser.new_context(viewport={'width':390,'height':844})
        page=await context.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
        harness=Path('tests/browser/walking-harness.html').read_text().replace('../../src/','/src/')
        await page.route('**/tests/browser/walking-harness.html*',lambda route:route.fulfill(status=200,content_type='text/html',body=harness))
        await context.grant_permissions([])
        url='http://localhost:8080/tests/browser/walking-harness.html'
        reports=[]
        for suffix in ['', '?general=1']:
            await page.goto(url+suffix,wait_until='networkidle')
            await page.get_by_role('region',name='Mapa offline da Caminhada').wait_for()
            await page.get_by_role('button',name='Solicitar GPS opcional').click()
            await page.get_by_text('GPS: Sem permissão',exact=True).wait_for()
            await page.screenshot(path=str(out/('map-general.png' if suffix else 'map-accessible.png')))
            await page.get_by_role('button',name='Confirmar início').click()
            assert await page.get_by_role('button',name='Marcar ocorrência').is_disabled()
            await page.get_by_role('button',name='Iniciar gravação').click()
            await page.wait_for_timeout(700)
            await page.get_by_role('button',name='Marcar ocorrência').click()
            await page.get_by_role('checkbox',name='Bloqueio',exact=True).click()
            await page.wait_for_function('walkingTest.runtime.controller.presented.takes[0].occurrences[0].blocked')
            await page.get_by_role('checkbox',name='Desvio',exact=True).click()
            await page.wait_for_function('walkingTest.runtime.controller.presented.takes[0].occurrences[0].detour')
            await page.get_by_role('combobox').select_option('obstáculo')
            await page.wait_for_timeout(400)
            await page.get_by_role('button',name='Passei por Ponto um').click()
            await page.wait_for_timeout(400)
            await page.get_by_role('button',name='Passei por Ponto dois').click()
            assert await page.evaluate('walkingTest.runtime.capture.recorder.state')=='recording'
            await page.screenshot(path=str(out/'continuous.png'))
            await page.wait_for_timeout(400)
            await page.get_by_role('button',name='Encerrar caminhada',exact=True).click()
            await page.get_by_role('button',name='Aceitar vídeo').click()
            await page.get_by_role('button',name='Concluir e guardar localmente').click()
            await page.get_by_text('Caminhada guardada · somente leitura.',exact=True).wait_for()
            assert await page.get_by_role('button',name='Preparar ZIP',exact=True).is_disabled()
            assert await page.locator('video[controls]').evaluate('(v)=>v.videoWidth>0')
            report=await page.evaluate('async()=>{const t=walkingTest,row=await t.store.get("drafts",t.id);return {state:row.state,submode:row.plan.submode,marks:row.takes[0].marks,occurrences:row.takes[0].occurrences,bytes:(await t.store.get("media",row.takes[0].mediaId)).bytes}}')
            assert report['state']=='frozen' and report['bytes']>0
            assert [m['kind'] for m in report['marks']]==['start','passage','passage','finish']
            assert report['occurrences'][0]['blocked'] and report['occurrences'][0]['detour']
            assert report['occurrences'][0]['photoIds']==[]
            reports.append(report)
            await page.screenshot(path=str(out/'frozen.png'))
        await page.goto(url,wait_until='networkidle')
        await page.get_by_role('button',name='Confirmar início').click();await page.get_by_role('button',name='Iniciar gravação').click();await page.wait_for_timeout(500)
        identity=await page.evaluate('walkingTest.id')
        await page.goto(url+'?id='+identity,wait_until='networkidle')
        await page.get_by_text('Tomada interrompida preservada. Grave novamente desde o início.',exact=True).wait_for()
        assert await page.evaluate('walkingTest.runtime.capture.observe()') is None
        await page.get_by_role('button',name='Gravar nova tomada').click()
        await page.wait_for_timeout(500);await page.get_by_role('button',name='Interromper',exact=True).click()
        assert await page.evaluate('walkingTest.runtime.controller.draft.takes.length')==2
        await page.screenshot(path=str(out/'reload-retake.png'))
        await page.goto(url,wait_until='networkidle')
        await page.get_by_role('button',name='Confirmar início').click();await page.get_by_role('button',name='Iniciar gravação').click();await page.wait_for_timeout(500)
        await page.get_by_role('button',name='Marcar ocorrência').click()
        photo=await page.evaluate('async()=>{const canvas=document.createElement("canvas");canvas.width=120;canvas.height=80;const ctx=canvas.getContext("2d");ctx.fillStyle="green";ctx.fillRect(0,0,120,80);const blob=await new Promise(r=>canvas.toBlob(r,"image/png"));return Array.from(new Uint8Array(await blob.arrayBuffer()));}')
        await page.set_input_files('input[type=file]',{'name':'synthetic.png','mimeType':'image/png','buffer':bytes(photo)})
        await page.get_by_role('img',name='Foto guardada da ocorrência 1').wait_for()
        assert await page.get_by_role('img',name='Foto guardada da ocorrência 1').evaluate('(img)=>img.naturalWidth===120')
        await page.screenshot(path=str(out/'photo-during-video.png'))
        assert await page.evaluate('walkingTest.runtime.capture.recorder.state')=='recording'
        await page.get_by_role('button',name='Interromper',exact=True).click()
        await page.set_input_files('input[type=file]',{'name':'synthetic-after.png','mimeType':'image/png','buffer':bytes(photo)})
        await page.wait_for_function('walkingTest.runtime.controller.draft.takes[0].occurrences[0].photoIds.length===2')
        await page.goto('http://localhost:8080/caminhada',wait_until='networkidle')
        await page.get_by_role('heading',name='Caminhada',exact=True).wait_for()
        assert await page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        assert not errors,errors
        (out/'report.json').write_text(json.dumps({'flows':reports,'errors':errors},indent=2))
        print(json.dumps({'flows':len(reports),'submodes':[r['submode'] for r in reports],'reloadRetake':'passed','photosDuringAndAfter':'passed','errors':errors}))
        await browser.close()
asyncio.run(main())
