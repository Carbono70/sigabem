import asyncio,json
from pathlib import Path
from playwright.async_api import async_playwright
ROOT=Path('/tmp/browser/delete');SHOTS=ROOT/'screenshots'
async def rows(page,store):
 return await page.evaluate('''async store=>{const d=await new Promise(res=>{const r=indexedDB.open('gragoata-tactile');r.onsuccess=()=>res(r.result)});const a=await new Promise(res=>{const r=d.transaction(store).objectStore(store).getAll();r.onsuccess=()=>res(r.result)});d.close();return a}''',store)
async def main():
 SHOTS.mkdir(parents=True,exist_ok=True)
 async with async_playwright() as p:
  browser=await p.chromium.launch(headless=True);ctx=await browser.new_context(viewport={'width':1280,'height':1800},timezone_id='America/Sao_Paulo');page=await ctx.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
  await page.goto('http://localhost:8080',wait_until='networkidle');await page.locator('input[type=file]').first.set_input_files('/dev-server/tests/fixtures/tactile/missions-profile-2.zip');await page.wait_for_timeout(800)
  # All rows below are synthetic records in a fresh isolated browser context.
  await page.evaluate('''async()=>{const db=await import('/src/lib/tactile/db.ts');const s=(await db.all('snapshots'))[0];const dates=['2026-11-05T10:00:00Z','2026-11-06T10:00:00Z','2026-11-07T10:00:00Z','invalid legacy'];const states=['draft','finalized','prepared','draft'];window.syntheticIds=[];for(let i=0;i<4;i++){const w=await db.start(s,s.mission.segments[0].id,window.syntheticIds[0]);window.syntheticIds.push(w.id);await db.saveWork({...w,execution:{...w.execution,captured_at:dates[i]}});const m={id:'synthetic-media-'+i,kind:'video',file:'media/synthetic-'+i+'.webm',endpoint:null,purpose:'video',origin:'app',legibility:'unconfirmed',media_sync:'unknown'};await db.createMedia(w.id,m);await db.appendChunk(m.id,0,new Blob(['synthetic bytes '+i]));await db.transport(w.id,'synthetic');const d=await db.openDb();await new Promise((res,rej)=>{const tx=d.transaction(['executions','exports'],'readwrite');const r=tx.objectStore('executions').get(w.id);r.onsuccess=()=>{tx.objectStore('executions').put({...r.result,state:states[i]});if(states[i]==='prepared')tx.objectStore('exports').put({id:w.id,blob:new Blob(['synthetic ZIP']),hash:'synthetic',filename:'synthetic.zip'})};tx.oncomplete=res;tx.onabort=()=>rej(tx.error)})}}''')
  ids=await page.evaluate('window.syntheticIds')
  before={k:len(await rows(page,k)) for k in ['snapshots','packages','executions','media','chunks','exports','transport']}
  await page.goto('http://localhost:8080/vistoria',wait_until='networkidle');trash=page.get_by_role('button',name='Apagar vistoria',exact=False)
  assert await trash.count()==4
  names=await trash.all_text_contents(); labels=await trash.evaluate_all('(buttons)=>buttons.map(b=>b.getAttribute("aria-label"))')
  assert '07/11/2026 07:00:00' in labels[0] and '06/11/2026 07:00:00' in labels[1] and '05/11/2026 07:00:00' in labels[2] and 'Data de criação não disponível' in labels[3]
  text=await page.locator('body').inner_text();assert all(id not in text for id in ids)
  await page.screenshot(path=str(SHOTS/'1-dates-local.png'))
  await trash.first.click();await page.get_by_role('alertdialog').wait_for();await page.wait_for_timeout(350);await page.screenshot(path=str(SHOTS/'2-confirm.png'));await page.get_by_role('button',name='Cancelar',exact=True).click()
  assert len(await rows(page,'executions'))==4
  # Prepared, finalized and abandoned draft are removed individually through confirmation.
  for _ in range(3):
   await trash.first.click();await page.get_by_role('button',name='Apagar deste aparelho',exact=True).click();await page.get_by_role('alertdialog').wait_for(state='hidden');await page.wait_for_timeout(200)
  assert len(await rows(page,'executions'))==1
  survivor=(await rows(page,'executions'))[0];assert survivor['id']==ids[3] and survivor['execution']['supersedes_id']==ids[0]
  assert len(await rows(page,'media'))==1 and len(await rows(page,'chunks'))==1 and len(await rows(page,'transport'))==1 and len(await rows(page,'exports'))==0
  assert len(await rows(page,'snapshots'))==before['snapshots'] and len(await rows(page,'packages'))==before['packages']
  # Late API write from a stale tab cannot revive the deleted execution.
  assert await page.evaluate('''async id=>{const db=await import('/src/lib/tactile/db.ts');try{await db.transport(id,'late');return false}catch{return true}}''',ids[0])
  await page.screenshot(path=str(SHOTS/'3-isolated-survivor.png'));await page.reload(wait_until='networkidle');assert await trash.count()==1
  assert errors==[],errors
  print('PASS local dates/order/invalid fallback; cancel; prepared/finalized/abandoned draft cascade; shared snapshots/packages and sibling/supersedes retained; stale transport refused; reload; no pageerrors')
  await browser.close()
asyncio.run(main())
