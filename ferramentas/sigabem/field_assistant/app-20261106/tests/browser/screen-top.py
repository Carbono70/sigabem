"""Fresh synthetic browser only: real document offsets, no production data."""
import asyncio
from pathlib import Path
from playwright.async_api import async_playwright
ROOT = Path('/tmp/browser/screen-top')

async def bottom(page):
    # Short screens need a synthetic tail to exercise offsets instead of passing at y=0.
    await page.evaluate('''()=>{document.querySelector('[data-test-tail]')?.remove();const e=document.createElement('div');e.dataset.testTail='';e.style.height='1500px';document.body.append(e);window.scrollTo(0,700)}''')
    assert await page.evaluate('window.scrollY') >= 650

async def top(page, name):
    await page.wait_for_timeout(100)
    assert await page.evaluate('window.scrollY') == 0, (name, await page.evaluate('window.scrollY'))
    h = page.locator('h1').first
    await h.wait_for(state='visible')
    box = await h.bounding_box()
    assert box and 0 <= box['y'] < 300, (name, box)
    await page.wait_for_timeout(1100)  # catches restoration/autosave racing the first reset
    assert await page.evaluate('window.scrollY') == 0, name
    print('TOP', name)

async def change(page, name, heading=None):
    await bottom(page)
    b = page.get_by_role('button', name=name, exact=True).first
    await b.wait_for()
    assert await b.is_enabled(), name
    await b.evaluate('(e)=>e.click()')  # preserve pre-click offset; do not auto-scroll target
    if heading:
        await page.get_by_role('heading', name=heading, exact=False).wait_for()
    await top(page, name)

async def same(page, action, name):
    await bottom(page)
    await action()
    await page.wait_for_timeout(1300)
    assert await page.evaluate('window.scrollY') >= 650, (name, await page.evaluate('window.scrollY'))
    print('NO JUMP', name)

async def main():
    ROOT.mkdir(parents=True, exist_ok=True)
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, args=['--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream'])
        ctx = await browser.new_context(viewport={'width':390,'height':844}, permissions=['camera'])
        page = await ctx.new_page(); errors=[]
        page.on('pageerror', lambda e: errors.append(str(e)))
        await page.goto('http://localhost:8080', wait_until='networkidle')
        await page.get_by_label('Arquivo do pacote de missões').set_input_files('/dev-server/tests/fixtures/tactile/missions-profile-2.zip')
        await page.wait_for_timeout(700)
        await bottom(page)
        await page.get_by_role('link', name='Vistoria de caminho tátil', exact=False).evaluate('(e)=>e.click()')
        await page.wait_for_url('**/vistoria'); await top(page, 'missions → vistoria')
        await change(page, 'Iniciar missão', 'Configuração do aparelho')
        await change(page, 'Pronto, ir para o início', 'Vá ao ponto')
        await change(page, 'Localizei o início', 'Início do segmento')
        # Synthetic PNG from the imported fixture, no camera screenshot substituted.
        await page.evaluate('''async()=>{const db=await import('/src/lib/tactile/db.ts');const a=await db.all('packages');const bytes=Object.entries(a[0].files).find(([k])=>k.endsWith('.png'))[1];window.ImageCapture=class{takePhoto(){return Promise.resolve(new Blob([bytes],{type:'image/png'}))}}}''')
        await same(page, lambda: page.get_by_role('button',name='Direcional',exact=True).evaluate('(e)=>e.click()'), 'choice/autosave/sensors')
        await page.get_by_role('button', name='Fotografar caminho',exact=True).click()
        await page.get_by_role('button', name='Aceitar foto',exact=True).first.click(); await page.wait_for_timeout(500)
        await change(page, 'Ir para filmar')
        await same(page, lambda: page.get_by_role('button',name='Gravar vídeo',exact=True).evaluate('(e)=>e.click()'), 'recording does not move')
        await same(page, lambda: page.get_by_role('button',name='Parar filmagem',exact=True).evaluate('(e)=>e.click()'), 'STOP does not move')
        await page.get_by_role('button', name='Aceitar vídeo',exact=True).click(); await page.wait_for_timeout(500)
        await change(page, 'Continuar', 'Final do segmento')
        await page.get_by_role('button', name='Direcional',exact=True).click()
        await page.get_by_role('button', name='Fotografar caminho',exact=True).click()
        await page.get_by_role('button', name='Aceitar foto',exact=True).first.click(); await page.wait_for_timeout(500)
        await change(page, 'Informar condições', 'Condições e ocorrências')
        await same(page, lambda: page.get_by_role('button',name='Revisar vistoria',exact=True).evaluate('(e)=>e.click()'), 'blocked validation')
        await page.screenshot(path=str(ROOT/'conditions-blocked-mobile.png'))
        for label in ['Umidade','Conservação','Limpeza','Continuidade interrompida?','Juntas','Origem da dimensão']:
            await page.get_by_label(label,exact=True).select_option('unknown')
        for group in ['Cor dos blocos de alerta','Cor dos blocos direcionais']:
            await page.get_by_role('group',name=group,exact=True).get_by_role('button',name='Não sei informar',exact=True).click()
        await same(page, lambda: page.get_by_role('group',name='Cor dos blocos de alerta',exact=True).get_by_role('button',name='Misturados',exact=True).evaluate('(e)=>e.click()'), 'colour option')
        await change(page,'Revisar vistoria','Revisar vistoria')
        await page.screenshot(path=str(ROOT/'review-top-mobile.png'))
        await change(page,'Condições · 5/6','Condições e ocorrências')
        await change(page,'Fim · 4/6','Final do segmento')
        await change(page,'Informar condições','Condições e ocorrências')
        await change(page,'Revisar · 6/6','Revisar vistoria')
        await change(page,'Configuração do aparelho','Configuração do aparelho')
        await change(page,'Fechar configurações','Revisar vistoria')
        # Finalization remains the ordinary UI action; dialog opening is not navigation.
        await same(page,lambda: page.get_by_role('button',name='Enviar agora',exact=True).evaluate('(e)=>e.click()'),'prepare/modal')
        await page.get_by_role('dialog',name='Arquivo pronto').wait_for()
        await page.get_by_role('button',name='Cancelar',exact=True).click()
        for i,label in enumerate(['Localizar','Início','Filmar','Fim','Condições','Revisar']):
            await change(page,f'{label} · {i+1}/6')
        await change(page,'Localizar · 1/6')
        await change(page,'Continuar revisão','Início do segmento')
        await change(page,'Voltar às missões','Vistoria de caminho tátil')
        # Long real list: separate synthetic drafts, no mutations of historical evidence.
        await page.evaluate('''async()=>{const db=await import('/src/lib/tactile/db.ts');const s=(await db.all('snapshots'))[0];for(let i=0;i<20;i++)await db.start(s,s.mission.segments[0].id)}''')
        await page.reload(wait_until='networkidle')
        await bottom(page)
        b=page.get_by_role('button',name='Segmento 1 · Rascunho',exact=False).last
        await b.scroll_into_view_if_needed(); assert await page.evaluate('window.scrollY') > 600
        await b.evaluate('(e)=>e.click()'); await top(page,'open execution far down list')
        await change(page,'Voltar às missões','Vistoria de caminho tátil')
        await bottom(page)
        await page.get_by_role('link',name='Voltar às missões',exact=True).evaluate('(e)=>e.click()')
        await page.wait_for_url('http://localhost:8080/'); await top(page,'vistoria → missions')
        await bottom(page); await page.go_back(wait_until='networkidle'); await top(page,'history back')
        await bottom(page); await page.go_forward(wait_until='networkidle'); await top(page,'history forward')
        await page.screenshot(path=str(ROOT/'history-top-mobile.png'))
        assert errors == [], errors
        print('PASS mobile navigation/steps/frozen/setup/history, negative updates; zero pageerrors')
        await browser.close()

asyncio.run(main())
