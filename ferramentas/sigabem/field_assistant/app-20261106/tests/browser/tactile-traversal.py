import asyncio, json
from pathlib import Path
from playwright.async_api import async_playwright

async def main():
    out=Path('/tmp/browser/traversal'); out.mkdir(parents=True,exist_ok=True)
    async with async_playwright() as p:
        browser=await p.chromium.launch(headless=True)
        context=await browser.new_context(viewport={'width':390,'height':844})
        page=await context.new_page(); errors=[]
        page.on('pageerror',lambda error:errors.append(str(error)))
        url='http://localhost:8080/tests/browser/traversal-harness.html'
        harness=Path('tests/browser/traversal-harness.html').read_text().replace('../../src/', '/src/')
        await page.route('**/tests/browser/traversal-harness.html*',lambda route:route.fulfill(status=200,content_type='text/html',body=harness))
        fixture=Path('tests/fixtures/tactile/missions-profile-2.zip').read_bytes()
        await page.route('**/tests/fixtures/tactile/missions-profile-2.zip',lambda route:route.fulfill(status=200,content_type='application/zip',body=fixture))
        await page.goto(url,wait_until='networkidle')
        print('PAGE',await page.title(),errors); await page.get_by_role('button',name='Localizei o início').click()
        await page.get_by_role('button',name='Gravar',exact=True).click()
        await page.get_by_role('button',name='Próximo segmento').wait_for()
        await page.wait_for_timeout(1200)
        await page.get_by_role('button',name='Próximo segmento').click()
        await page.get_by_role('button',name='Encerrar percurso').wait_for()
        assert await page.evaluate("traversalTest.capture.recorder.state")=='recording'
        await page.screenshot(path=str(out/'continuous.png'))
        await page.wait_for_timeout(800)
        await page.get_by_role('button',name='Encerrar percurso').click()
        await page.get_by_role('button',name='Aceitar vídeo').click()
        await page.get_by_role('button',name='Vídeo aceito').wait_for()
        await page.get_by_role('button',name='Continuar').click()
        await page.get_by_role('heading',name='Revisar',exact=True).wait_for()
        await page.get_by_role('button',name='Salvar vistoria').click()
        await page.wait_for_function('window.traversalTest.ready')
        evidence=await page.evaluate("async()=>{const t=traversalTest;const row=await t.db.get('traversal_drafts',t.id);const media=await t.db.get('media',row.takes[0].media_id);return {state:row.state,events:row.takes[0].events,mediaState:media.state,bytes:media.bytes,hash:media.hash,duration:media.record.duration_s,answers:(await t.db.get('executions',t.id)).execution.answers}}")
        assert evidence['state']=='ready' and evidence['mediaState']=='saved' and evidence['bytes']>0
        assert [e['kind'] for e in evidence['events']]==['begin','next','finish']
        assert evidence['answers']=={}
        await page.screenshot(path=str(out/'review.png'))
        await page.goto(url,wait_until='networkidle')
        print('PAGE',await page.title(),errors); await page.get_by_role('button',name='Localizei o início').click()
        await page.get_by_role('button',name='Gravar',exact=True).click()
        await page.get_by_role('button',name='Próximo segmento').wait_for()
        await page.wait_for_timeout(1100)
        await page.get_by_role('button',name='Próximo segmento').click()
        await page.get_by_role('button',name='Encerrar percurso').wait_for()
        identity=await page.evaluate('traversalTest.id')
        await page.goto(url+'?id='+identity,wait_until='networkidle')
        await page.get_by_text('Tomada interrompida preservada. Grave uma nova tomada completa.').wait_for()
        await page.screenshot(path=str(out/'reload.png'))
        resumed=await page.evaluate("({state:traversalTest.controller.draft.takes[0].state,events:traversalTest.controller.draft.takes[0].events,clock:traversalTest.capture.observe()})")
        assert resumed['state']=='interrupted' and resumed['clock'] is None
        assert len(resumed['events'])==2
        assert not errors,errors
        (out/'report.json').write_text(json.dumps({'complete':evidence,'reload':resumed,'errors':errors},indent=2))
        print(json.dumps({'completeBytes':evidence['bytes'],'duration':evidence['duration'],'events':len(evidence['events']),'reloadState':resumed['state'],'errors':errors}))
        await browser.close()
asyncio.run(main())
