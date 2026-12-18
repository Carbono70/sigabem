// Test code only: disposable local browser; no recording synthesis or playback.
'use strict';
const fs=require('fs'),path=require('path'),crypto=require('crypto');
const job=JSON.parse(fs.readFileSync(process.argv[2],'utf8')),BASE=job.base;
const sha=b=>crypto.createHash('sha256').update(b).digest('hex');
const result={format:'sigabem.release-browser-check/1',archive_sha256:job.archive_sha256,status:'failed',checks:[],routes:[],screenshots:[],external_requests:[],browser_errors:[],browser_console:[],recordings_played:false,simulated_confirmations:true};
let browser,context,page;const deadline=Date.now()+job.budget_ms;
function guard(){if(fs.existsSync(path.join(job.output_dir,'cancel')))throw Error('Cancelled; no approval granted');if(Date.now()>deadline)throw Error('Time budget reached; coverage is incomplete')}
async function session(){guard();return page.evaluate(()=>JSON.parse(localStorage.getItem('ca.session')||'null'))}
async function check(code,fn){guard();const row={code,passed:false};try{await fn();row.passed=true}catch(e){row.error=String(e.message||e).slice(0,2000)}result.checks.push(row);if(!row.passed)throw Error(code+': '+row.error)}
async function shot(name){await page.screenshot({path:path.join(job.output_dir,name),fullPage:false});result.screenshots.push({name,sha256:sha(fs.readFileSync(path.join(job.output_dir,name)))})}
(async()=>{try{
 if(!['http://127.0.0.1:8786','http://127.0.0.1:8787'].includes(BASE)||sha(fs.readFileSync(job.archive_path))!==job.archive_sha256)throw Error('Wrong local target or archive hash');
 const {chromium}=require(job.playwright_module);browser=await chromium.launch({executablePath:job.browser_path,headless:true});result.browser_version=browser.version();
 context=await browser.newContext({viewport:{width:1360,height:1000}});context.setDefaultTimeout(8000);context.setDefaultNavigationTimeout(15000);
 await context.route('**/*',route=>{const url=route.request().url();if(url.startsWith(BASE+'/'))return route.continue();result.external_requests.push(url.split('?')[0]);return route.abort()});
 page=await context.newPage();page.on('pageerror',e=>result.browser_errors.push(String(e.message).slice(0,1000)));
 page.on('console',e=>{if(e.type()==='error'&&result.browser_console.length<100)result.browser_console.push(e.text().slice(0,2000))});
 await check('final_zip_import',async()=>{await page.goto(BASE+'/mapas/carregar');await page.getByLabel('Arquivo do mapa',{exact:true}).setInputFiles(job.archive_path);await page.getByText('Mapa guardado e ativado neste aparelho. Nenhum trajeto iniciado.',{exact:true}).waitFor();if(await session())throw Error('Import started a journey')});
 await check('screen_reader_selected',async()=>{await page.goto(BASE+'/audio');await page.getByRole('radio',{name:'Meu leitor de tela',exact:true}).check();await page.getByRole('button',{name:'Continuar',exact:true}).click()});
 await check('route_preferences_selected',async()=>{if(!job.route_preferences_supported)return;await page.goto(BASE+'/preferencias-trajeto');const choices=page.locator('input[type=radio][value=no_preference]');await choices.first().waitFor();for(const radio of await choices.all())await radio.check();await page.getByRole('button',{name:'Salvar e continuar',exact:true}).click()});
 await check('service_worker_ready',async()=>{await page.evaluate(async()=>{await Promise.race([navigator.serviceWorker.ready,new Promise((_,reject)=>setTimeout(()=>reject(Error('Service worker did not become ready')),20000))])});await page.reload();await page.waitForFunction(()=>!!navigator.serviceWorker.controller)});
 for(const model of job.routes){guard();const row={route_id:model.route_id,passed:false,sections:[],errors:[]};result.routes.push(row);
  try{
   const places=Object.fromEntries(Object.entries(model.initial_session).filter(([key])=>['originLocality','destinationLocality','originParentLocality','destinationParentLocality'].includes(key)));
   await page.goto(BASE+'/rota/'+encodeURIComponent(model.route_id)+'?'+new URLSearchParams(places));
   await page.getByRole('radio',{name:'Por trecho',exact:true}).check();await page.getByRole('button',{name:/^Iniciar(?: teste da interface)?$/}).click();
   await page.waitForURL(BASE+'/percurso');
   let state=await session();if(state?.routeId!==model.route_id||state.confirmedIndex!==-1||state.arrived)throw Error('Wrong initial session');
   for(const checkpoint of model.checks.filter(c=>c.code==='checkpoint_and_resume')){guard();
    let acknowledgements=0;
    while(await page.getByRole('button',{name:/^(Reencontrei e me alinhei ao caminho tátil|Li o alerta; decidi prosseguir|Estou no marco indicado para mudar a orientação)$/}).count()){
     if(++acknowledgements>job.max_transitions)throw Error('Transition loop');await page.getByRole('button',{name:/^(Reencontrei e me alinhei ao caminho tátil|Li o alerta; decidi prosseguir|Estou no marco indicado para mudar a orientação)$/}).click();
    }
    let loops=0;
    while(await page.getByRole('button',{name:'Continuar instruções',exact:true}).count()){if(++loops>model.final_session.confirmedIndex+2)throw Error('Consultation loop');await page.getByRole('button',{name:'Continuar instruções',exact:true}).click()}
    const before=await session();await page.getByRole('button',{name:/^Cheguei(?: ao final deste trecho| ao destino|\. Próximo segmento)$/}).click();
    await page.waitForFunction(index=>{const s=JSON.parse(localStorage.getItem('ca.session')||'null');return s&&s.confirmedIndex>index},before.confirmedIndex);
    state=await session();
    if(state.confirmedIndex!==checkpoint.confirmed_index)throw Error('Checkpoint differs from consumer engine');
    row.sections.push({section_id:checkpoint.section_id,instruction_id:checkpoint.instruction_id,confirmed_index:state.confirmedIndex});
   }
   // Reload the actual imported package and current session offline.
   await context.setOffline(true);await page.reload();await page.getByRole('heading',{name:/Você confirmou a chegada|Siga Bem|Percurso|Trecho/}).first().waitFor();
   const restored=await session();if(restored.routeId!==model.route_id||restored.confirmedIndex!==state.confirmedIndex)throw Error('Offline reload lost progress');
   if(await page.getByRole('button',{name:'Retomar trajeto',exact:true}).count())await page.getByRole('button',{name:'Retomar trajeto',exact:true}).click();
   if(await page.getByRole('button',{name:'Cheguei ao destino',exact:true}).count())await page.getByRole('button',{name:'Cheguei ao destino',exact:true}).click();
   if(await page.getByRole('button',{name:'Finalizar trajeto',exact:true}).count())await page.getByRole('button',{name:'Finalizar trajeto',exact:true}).click();
   await page.getByRole('button',{name:'Sair do trajeto',exact:true}).waitFor();
   if(!result.screenshots.length){await shot('desktop.png');await page.setViewportSize({width:390,height:844});if(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+2))throw Error('Mobile horizontal overflow');await shot('mobile.png');await page.setViewportSize({width:1360,height:1000})}
   await page.getByRole('button',{name:'Sair do trajeto',exact:true}).click();await context.setOffline(false);row.passed=true;
  }catch(e){row.errors.push(String(e.message||e).slice(0,2000));await context.setOffline(false);try{await shot('failure-'+result.routes.length+'.png')}catch(_){};break}
 }
 if(result.routes.length!==job.routes.length||!result.routes.length||result.routes.some(r=>!r.passed))throw Error('Incomplete final-archive UI coverage');
 if(result.external_requests.length||result.browser_errors.length)throw Error('External request or browser error');
 result.status='passed';
}catch(e){result.error=String(e.message||e).slice(0,2000);if(page)try{await shot('failure-0.png')}catch(_){}}finally{
 if(context)await context.close().catch(()=>{});if(browser)await browser.close().catch(()=>{});
 fs.writeFileSync(path.join(job.output_dir,'result.json'),JSON.stringify(result));
}})();
