const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict'),{spawn}=require('node:child_process');
const {chromium}=require('../../homologador/runtime/node_modules/playwright');
const root=path.resolve(__dirname,'../../../..'),qa=path.join(root,'dados/empacotador/qa');fs.mkdirSync(qa,{recursive:true});
const workspace=fs.mkdtempSync(path.join(qa,'guidance-browser-')),id=process.argv[2]||'515cb0fa7a457ee3';
fs.mkdirSync(path.join(workspace,'projects'));
const source=path.join(root,'dados/empacotador/projects',id+'.json'),original=fs.readFileSync(source);
fs.writeFileSync(path.join(workspace,'projects',id+'.json'),original);
const proc=spawn(path.join(root,'runtime/envs/voz/Scripts/python.exe'),['-B',path.join(__dirname,'server.py'),'--port','8786','--workspace',workspace],{windowsHide:true,stdio:['ignore','pipe','pipe']});
let browser;const result={isolated_workspace:workspace,page_errors:[],checks:[]};
(async()=>{try{
 for(let i=0;i<60;i++){if(proc.exitCode!==null)throw Error('Isolated server exited');try{if((await fetch('http://127.0.0.1:8786/api/health')).ok)break;}catch{}await new Promise(r=>setTimeout(r,100));}
 browser=await chromium.launch({channel:'msedge',headless:true,args:['--no-first-run','--disable-background-networking']});
 const page=await browser.newPage({viewport:{width:1280,height:900}});page.on('pageerror',e=>result.page_errors.push(e.message));
 await page.route('**/*',r=>new URL(r.request().url()).hostname==='127.0.0.1'?r.continue():r.abort());
 await page.goto('http://127.0.0.1:8786/');await page.locator('#projects option[value="'+id+'"]').waitFor({state:'attached'});
 await page.locator('#projects').selectOption(id);
 if(process.argv.includes('--routes')){
  await page.locator('[data-tab=routes]').click();
  await page.locator('#origin').selectOption('final/GRG-FINAL-POI-GRA-NO-023');
  await page.locator('#destination').selectOption('final/GRG-FINAL-POI-GRA-NO-017');
  await page.locator('#find').click();await page.locator('#choices .candidate').first().waitFor();
  const choices=await page.locator('#choices').innerText();assert(choices.includes('via rampa'));assert(choices.includes('via escada'));
  assert(choices.includes('não acessível'));result.checks.push('real BCG ramp and stair choices separately visible with physical restriction');
 }
 await page.locator('[data-tab=guidance]').click();
 await page.getByRole('heading',{name:'Transições de orientação',exact:true,level:2}).waitFor();
 await page.locator('#guidance-metric').uncheck();await page.locator('#guidance-settings').click();
 await page.getByText('Preferência salva. Refaça o teste de interconexão para usar esta configuração.').waitFor();
 result.checks.push('project preference persisted in isolated copy');
 await page.locator('#guidance-preview').click();await page.getByRole('heading',{name:'Propostas do mapa',exact:true}).waitFor();
 assert((await page.locator('#content').innerText()).includes('não modifica os caminhos'));
 await page.locator('#guidance-save').click();await page.getByText('Prévia guardada como rascunho. Nenhum trajeto ou texto foi aprovado.').waitFor();
 const saved=JSON.parse(fs.readFileSync(path.join(workspace,'projects',id+'.json'),'utf8'));
 assert.equal(saved.guidance_configuration.allow_metric_guidance,false);assert.equal(saved.guidance_review.creates_graph_connections,false);
 assert.deepEqual(saved.routes,JSON.parse(original).routes);assert.deepEqual(fs.readFileSync(source),original);assert.deepEqual(result.page_errors,[]);
 if(saved.guidance_review.native_transitions.length){
  await page.locator('details').first().locator('summary').click();
  const scopeLabel=saved.guidance_review.native_transitions[0].logic_approved_current?'lógica do trajeto aprovada':'rascunho';
  assert((await page.locator('details').first().innerText()).includes(scopeLabel));
  assert((await page.locator('details').first().innerText()).includes('passagem física não confirmadas'));
  result.checks.push('real native approval scope visible with pending physical review');
 }
 result.checks.push('preview and draft persistence','routes and production project preserved','no page errors');
 await page.screenshot({path:path.join(qa,'guidance-step14.png'),fullPage:true});
 result.ok=true;fs.writeFileSync(path.join(qa,'guidance-browser.report.json'),JSON.stringify(result,null,2));console.log(JSON.stringify(result));
 }finally{if(browser)await browser.close();proc.kill();}})().catch(e=>{console.error(e);process.exitCode=1;});
