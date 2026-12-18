# Production-only check: run after `vite build` against `node scripts/serve-production.mjs` (never the dev server).
# Verifies the top menu active state after direct load/reload of the compiled SPA shell, SPA navigation and Back fallback.
import asyncio, re
from playwright.async_api import async_playwright, expect
import os
BASE=os.environ.get("SIGABEM_STATIC_URL","http://localhost:4173")
async def state(page):
    return await page.locator("nav[aria-label='Navegação principal'] a").evaluate_all("els=>els.map(e=>[e.textContent.trim(),e.getAttribute('aria-current'),e.className,e.getAttribute('data-status')])")
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch(headless=True)
        ctx=await b.new_context(viewport={"width":1280,"height":1800},service_workers="block")
        page=await ctx.new_page()
        page.on("pageerror",lambda e:print("PAGEERROR",e))
        page.on("console",lambda m:m.type in("error","warning") and print("CONSOLE",m.type,m.text[:300]))
        nav=page.get_by_role("navigation",name="Navegação principal")
        for path,label in [("/mapa","Mapas"),("/mapas/selecionar","Mapas"),("/preferencias","Preferências"),("/ajuda","Ajuda"),("/","Início")]:
            await page.goto(BASE+path,wait_until="domcontentloaded")
            await expect(nav.locator("a[aria-current='page']")).to_have_count(1,timeout=10000)
            await expect(nav.get_by_role("link",name=label)).to_have_attribute("aria-current","page",timeout=10000)
            await page.reload(wait_until="domcontentloaded")
            await expect(nav.get_by_role("link",name=label)).to_have_attribute("aria-current","page",timeout=10000)
            await expect(nav.locator("a[aria-current='page']")).to_have_count(1)
            await expect(page.locator("[aria-current]")).to_have_count(1)
            await expect(nav.locator("a[data-status='active']")).to_have_count(1)
            await expect(nav.locator("a.active")).to_have_count(1)
            print(path,"OK",await state(page))
        # client nav without full reload + Back fallback
        await page.goto(BASE+"/mapa",wait_until="domcontentloaded")
        await expect(nav.get_by_role("link",name="Mapas")).to_have_attribute("aria-current","page")
        await page.evaluate("window.__marker=1")
        await nav.get_by_role("link",name="Ajuda").click()
        await expect(page).to_have_url(re.compile(r"/ajuda$"))
        await expect(nav.get_by_role("link",name="Ajuda")).to_have_attribute("aria-current","page")
        await nav.get_by_role("button",name="Voltar").click()
        await expect(page).to_have_url(re.compile(r"/mapa$"))
        await expect(nav.get_by_role("link",name="Mapas")).to_have_attribute("aria-current","page")
        await expect(nav.locator("a[aria-current='page']")).to_have_count(1)
        await expect(page.locator("[aria-current]")).to_have_count(1)
        assert await page.evaluate("window.__marker")==1, "full reload happened"
        # deep link Back fallback home
        await nav.get_by_role("button",name="Voltar").click()
        await expect(page).to_have_url(re.compile(r"/$"))
        await expect(nav.get_by_role("link",name="Início")).to_have_attribute("aria-current","page")
        assert await page.evaluate("window.__marker")==1
        await nav.get_by_role("link",name="Ajuda").click()
        await expect(page).to_have_url(re.compile(r"/ajuda$"))
        await page.get_by_role("link",name="SigaBem, ir para Início").click()
        await expect(page).to_have_url(re.compile(r"/$"))
        await expect(nav.get_by_role("link",name="Início")).to_have_attribute("aria-current","page")
        await expect(page.locator("[aria-current]")).to_have_count(1)
        assert await page.evaluate("window.__marker")==1, "logo caused full reload"
        print("client nav/back OK",await state(page))
        await b.close()
asyncio.run(main())

