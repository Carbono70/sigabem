// Local homologation inspector only. Uses a new, disposable browser context.
'use strict';
const fs=require('fs'),path=require('path'),crypto=require('crypto');
const {writeProgress}=require('./probe_progress.cjs');
const job=JSON.parse(fs.readFileSync(process.argv[2],'utf8'));
const BASE='http://127.0.0.1:8786';
const FORMAT='sigabem.consumer-probe/1';
const hash=value=>crypto.createHash('sha256').update(value).digest('hex');
const report={format:FORMAT,run_id:job.run_id,dossier_key:job.dossier_key,preview_sha256:job.preview_sha256,
 status:'running',checks:[],coverage:{routes_planned:0,sections_planned:0,empty_pairs_planned:0,routes_checked:0,sections_checked:0,empty_pairs_checked:0,complete:false},
 blocked_requests:[],browser_errors:[],browser_version:null,evidence_files:[]};
let browser=null,context=null,page=null,deadline=Date.now()+job.budget_ms;
class Cancelled extends Error{};class Limited extends Error{};
function guard(){if(fs.existsSync(path.join(job.output_dir,'cancel')))throw new Cancelled('Teste cancelado pelo responsável.');if(Date.now()>deadline)throw new Limited('Limite de tempo atingido; cobertura incompleta.');}
function progress(title){const file=path.join(job.output_dir,'progress.json');writeProgress(file,{run_id:job.run_id,current:title,status:report.status,checks_count:report.checks.length,coverage:report.coverage});}
function fail(message,details){const error=new Error(message);error.details=details;throw error;}
async function screenshot(name){if(!page)return;await page.screenshot({path:path.join(job.output_dir,name),fullPage:false,timeout:5000});report.evidence_files.push(name);}
async function check(code,title,target,fn){
 guard();const begin=Date.now(),row={id:'check-'+String(report.checks.length+1).padStart(4,'0'),code,title,target:target||null,status:'passed',duration_ms:0,evidence:[]};
 progress(title);
 try{const result=await fn();if(result)row.details=result;}
 catch(error){if(error instanceof Cancelled||error instanceof Limited)throw error;row.status='failed';row.message=String(error.message||error).slice(0,2000);if(error.details)row.details=error.details;
  if(report.evidence_files.filter(name=>name.startsWith('failure-')).length<20){const name='failure-'+row.id+'.png';try{await screenshot(name);row.evidence.push(name);}catch(_){row.capture_note='Não foi possível capturar esta tela.'}}
  else row.capture_note='Limite de 20 capturas de falha atingido; consulte a mensagem e os vínculos nativos.';
 }
 row.duration_ms=Date.now()-begin;report.checks.push(row);progress(title);return row.status==='passed';
}
const stages={before_route:'Antes de iniciar',section_movement:'Durante o trecho',await_checkpoint_confirmation:'Ao pedir confirmação do trecho',after_final_checkpoint_confirmation:'Após confirmar o último trecho',after_arrival_guidance:'Após a orientação de chegada'};
async function storedHash(){return await page.evaluate(async()=>{
 const raw=await new Promise((resolve,reject)=>{const open=indexedDB.open('sigabem-homologation-candidate-preview-v1',1);open.onerror=()=>reject(Error('Falha ao abrir a inspeção'));open.onsuccess=()=>{const db=open.result,tx=db.transaction('inspection','readonly'),request=tx.objectStore('inspection').get('current');tx.oncomplete=()=>{db.close();resolve(request.result)};tx.onerror=()=>{db.close();reject(Error('Falha ao ler a inspeção'))}}});
 if(typeof raw!=='string')return null;const bytes=new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(raw)));return Array.from(bytes,b=>b.toString(16).padStart(2,'0')).join('');
});}
function eventsFor(events){return events.map(e=>({kind:e.kind,text:e.text??'Informação necessária ainda não resolvida.',stage:stages[e.stage]||e.stage}));}
async function waitEvents(expected){await page.waitForFunction(wanted=>{const actual=Array.from(document.querySelectorAll('[data-event-kind]')).map(node=>{const p=node.querySelectorAll(':scope > p');return {kind:node.dataset.eventKind,text:p[1]?.textContent||'',stage:p[0]?.textContent||''}});return JSON.stringify(actual)===JSON.stringify(wanted)},expected);}
function target(pair,route,section){return {pair_id:pair.id,route_id:route?.id||null,section_id:section?.section_id||null,action_id:null,segment_ids:section?.segment_ids||route?.segment_ids||[],available:!!route};}
async function main(){
 try{
  if(job.base!==BASE)throw Error('O motor aceita somente a homologação local configurada.');
  const bytes=fs.readFileSync(job.preview_path);if(hash(bytes)!==job.preview_sha256)throw Error('A prévia difere dos bytes fixados para o teste.');
  const transport=JSON.parse(bytes),artifacts=Object.fromEntries(transport.artifacts.map(a=>[a.role,JSON.parse(a.json)]));
  const pairs=artifacts.candidate.package.pairs,plans=new Map(artifacts.action_plan.routes.map(r=>[r.route_id,r])),stories=new Map(artifacts.narrative.routes.map(r=>[r.route_id,r]));
  report.coverage.routes_planned=pairs.reduce((n,p)=>n+p.routes.length,0);report.coverage.sections_planned=artifacts.action_plan.routes.reduce((n,r)=>n+r.sections.length,0);report.coverage.empty_pairs_planned=pairs.filter(p=>!p.routes.length).length;
  guard();const {chromium}=require(job.playwright_module);browser=await chromium.launch({executablePath:job.browser_path,headless:true});report.browser_version=browser.version();
  context=await browser.newContext({viewport:{width:1360,height:1000}});context.setDefaultTimeout(8000);context.setDefaultNavigationTimeout(15000);
  await context.route('**/*',route=>{const request=route.request(),url=new URL(request.url());if(url.origin!==BASE||!['GET','HEAD'].includes(request.method())){
   if(report.blocked_requests.length<100)report.blocked_requests.push({origin:url.origin,path:url.pathname.slice(0,300),method:request.method()});return route.abort();}return route.continue();});
  page=await context.newPage();page.on('pageerror',error=>{if(report.browser_errors.length<100)report.browser_errors.push(String(error.message||error).slice(0,1000))});
  if(!await check('consumer_load','Abrir a inspeção no SigaBem local',null,async()=>{await page.goto(BASE+'/homologacao/candidatos');await page.getByRole('heading',{name:'Candidatos em revisão',exact:true}).waitFor();await page.waitForFunction(()=>!document.querySelector('input[type=file]').disabled)}))throw Error('A inspeção local não pôde ser carregada.');
  await page.evaluate(value=>localStorage.setItem('sigabem-consumer-probe-preserve',value),job.run_id);
  if(!await check('preview_import','Importar os bytes originais da prévia',null,async()=>{await page.getByLabel('Importar candidato em revisão').setInputFiles(job.preview_path);await page.getByLabel('Origem e destino',{exact:true}).waitFor();await page.waitForFunction(()=>!document.querySelector('input[type=file]').disabled);if(await storedHash()!==job.preview_sha256)fail('A inspeção armazenada difere da prévia fixada.');if(await page.getByLabel('Origem e destino',{exact:true}).locator('option').count()!==pairs.length)fail('Quantidade de pares exibidos divergente.')}))throw Error('A prévia não foi importada integralmente.');
  const mapSegments=artifacts.map_view.segments.filter(s=>s.geometry?.type==='LineString'&&Array.isArray(s.geometry.coordinates)&&s.geometry.coordinates.length>=2&&s.geometry.coordinates.every(p=>Array.isArray(p)&&p.length>=2&&p.slice(0,2).every(Number.isFinite))),drawable=new Set(mapSegments.map(s=>s.id));
  for(const pair of pairs){
   guard();await page.getByLabel('Origem e destino',{exact:true}).selectOption(pair.id);
   if(!pair.routes.length){await check('empty_pair','Exibir par sem trajeto distribuído',target(pair),async()=>{await page.getByText('Nenhum trajeto distribuído neste par. Consulte o relatório.',{exact:true}).waitFor();});report.coverage.empty_pairs_checked++;continue;}
   for(const route of pair.routes){
    const plan=plans.get(route.id),story=stories.get(route.id),scope=target(pair,route);
    const selected=await check('route_view','Conferir trajeto, roteiro e grafo',scope,async()=>{
     await page.getByLabel('Alternativa distribuída',{exact:true}).selectOption(route.id);await page.getByLabel('Trecho',{exact:true}).waitFor();await page.getByLabel('Trecho',{exact:true}).selectOption('');
     const expected=eventsFor(story.events);await waitEvents(expected);
     if(await page.getByLabel('Trecho',{exact:true}).locator('option').count()!==plan.sections.length+1)fail('Quantidade de trechos exibidos divergente.');
     if(!(await page.locator('body').innerText()).includes(`Comprimento real: ${Math.round(route.distance_m)} m. Custo equivalente: ${Math.round(route.score.equivalent_m)} m equivalentes.`))fail('Comprimento ou custo exibido difere do trajeto.');
     if(await page.getByRole('button',{name:/Iniciar caminhada|Confirmar chegada|Iniciar teste da interface/}).count())fail('O trajeto apresentou comando operacional na inspeção.');
     if(mapSegments.length){if(await page.locator('svg[aria-label="Grafo do mapa com trajeto e trecho destacados"] polyline').count()!==mapSegments.length)fail('Quantidade de segmentos desenhados divergente.');}
     else await page.getByText('Sem geometria desenhável nesta projeção.',{exact:true}).waitFor();
     return {events_checked:expected.length,sections:plan.sections.length};
    });report.coverage.routes_checked++;
    if(!selected)continue;
    for(const section of plan.sections){await check('section_view','Conferir trecho e seus eventos',target(pair,route,section),async()=>{
     await page.getByLabel('Trecho',{exact:true}).selectOption(section.section_id);
     const expected=story.events.filter(e=>!e.section_id||e.section_id===section.section_id);await waitEvents(eventsFor(expected));
     if(mapSegments.length){const focus=await page.locator('svg polyline[stroke="#bf4a00"]').count(),wanted=section.segment_ids.filter(id=>drawable.has(id)).length;if(focus!==wanted)fail('Destaque gráfico do trecho divergente.',{expected:wanted,actual:focus});}
    });report.coverage.sections_checked++;}
    await page.getByLabel('Trecho',{exact:true}).selectOption('');
   }
  }
  await check('no_operational_controls','Manter a inspeção sem comandos de caminhada',null,async()=>{if(await page.getByRole('button',{name:/Iniciar caminhada|Confirmar chegada|Iniciar teste da interface/}).count())fail('A inspeção apresentou comando operacional inesperado.');});
  await check('reject_bad_hash','Recusar prévia alterada preservando a inspeção',null,async()=>{
   const altered=JSON.parse(bytes);altered.artifacts[0].json+=' ';await page.getByLabel('Importar candidato em revisão').setInputFiles({name:'altered-preview.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(altered))});
   await page.getByRole('alert').filter({hasText:/hash|SHA/i}).waitFor();await page.waitForFunction(()=>!document.querySelector('input[type=file]').disabled);
   if(await storedHash()!==job.preview_sha256)fail('A recusa substituiu a inspeção anterior.');
   await page.getByLabel('Importar candidato em revisão').setInputFiles(job.preview_path);await page.waitForFunction(()=>!document.querySelector('input[type=file]').disabled);if(await page.getByRole('alert').count())fail('A prévia original não pôde ser restaurada após o teste de integridade.');
  });
  await check('other_storage_preserved','Preservar informação independente da inspeção',null,async()=>{if(await page.evaluate(()=>localStorage.getItem('sigabem-consumer-probe-preserve'))!==job.run_id)fail('A chave independente de armazenamento foi alterada.');});
  await check('desktop_capture','Registrar evidência em tela ampla',null,async()=>{await screenshot('desktop.png')});
  await check('mobile_layout','Conferir apresentação em tela pequena',null,async()=>{await page.setViewportSize({width:390,height:844});if(!await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1))fail('A tela apresenta rolagem horizontal inesperada.');await screenshot('mobile.png');await page.setViewportSize({width:1360,height:1000});});
  await check('offline_reload','Reabrir a inspeção sem rede',null,async()=>{await page.waitForFunction(()=>navigator.serviceWorker.controller!==null);await context.setOffline(true);await page.reload();await page.getByLabel('Origem e destino',{exact:true}).waitFor();await page.waitForFunction(()=>!document.querySelector('input[type=file]').disabled);if(await storedHash()!==job.preview_sha256)fail('Inspeção offline difere da prévia fixada.');});
  await check('offline_help','Abrir ajuda e voltar à inspeção sem rede',null,async()=>{await context.setOffline(true);await page.goto(BASE+'/ajuda');await page.locator('.help-page a[href="/homologacao/candidatos"]').click();await page.getByLabel('Origem e destino',{exact:true}).waitFor();if(await storedHash()!==job.preview_sha256)fail('A volta da ajuda não recuperou a inspeção.');});
  await check('network_guard','Recusar tráfego fora do consumidor local',null,async()=>{if(report.blocked_requests.length)fail('O consumidor tentou tráfego fora do escopo permitido.',{blocked:report.blocked_requests.length});});
  await check('browser_errors','Conferir erros JavaScript',null,async()=>{if(report.browser_errors.length)fail('Foram encontrados erros no navegador.',{errors:report.browser_errors.length});});
  report.coverage.complete=report.coverage.routes_checked===report.coverage.routes_planned&&report.coverage.sections_checked===report.coverage.sections_planned&&report.coverage.empty_pairs_checked===report.coverage.empty_pairs_planned;
  report.status=report.checks.some(row=>row.status==='failed')?'failed':report.coverage.complete?'passed':'incomplete';
 }catch(error){report.status=error instanceof Cancelled?'cancelled':error instanceof Limited?'incomplete':'failed';report.checks.push({id:'check-'+String(report.checks.length+1).padStart(4,'0'),code:report.status==='incomplete'?'time_budget':report.status==='cancelled'?'cancelled':'runner_error',title:'Concluir execução',target:null,status:report.status==='failed'?'failed':report.status,message:String(error.message||error).slice(0,2000),duration_ms:0,evidence:[]});}
 finally{if(browser)try{await browser.close()}catch(_){}report.evidence_files=[...new Set(report.evidence_files)];fs.writeFileSync(path.join(job.output_dir,'result.json'),JSON.stringify(report));progress('Execução concluída');process.stdout.write(JSON.stringify({status:report.status,checks:report.checks.length}));}
}
main().catch(error=>{process.stderr.write(String(error.message||error));process.exitCode=1});
