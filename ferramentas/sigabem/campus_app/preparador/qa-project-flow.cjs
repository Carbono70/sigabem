const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict'),{spawn,spawnSync}=require('node:child_process');
const {chromium}=require('../../homologador/runtime/node_modules/playwright');
const root=path.resolve(__dirname,'../../../..'),qa=path.join(root,'dados/empacotador/qa'),py=path.join(root,'runtime/envs/voz/Scripts/python.exe');
fs.mkdirSync(qa,{recursive:true});const workspace=fs.mkdtempSync(path.join(qa,'project-flow-'));fs.mkdirSync(path.join(workspace,'projects'));
const legacyId='87c616201aa5da97',source=path.join(root,'dados/empacotador/projects',legacyId+'.json'),original=fs.readFileSync(source);fs.writeFileSync(path.join(workspace,'projects',legacyId+'.json'),original);
function python(code,...args){const r=spawnSync(py,['-B','-c',code,...args],{cwd:__dirname,windowsHide:true,encoding:'utf8'});if(r.status!==0)throw Error(r.stderr);return r.stdout.trim();}
const id=python("from pathlib import Path;import sys;from test_project_workflow import project;from server import Workspace;p=project();p['name']='Synthetic visual workflow';p['distribution_format']='wav';Workspace(Path(sys.argv[1])).write(p);print(p['id'])",workspace);
const code="from pathlib import Path;import sys;import server;from test_project_workflow import MODEL;MODEL.update(license='Synthetic fixture only',inventory={});server.voice.model_info=lambda:MODEL;server.ThreadingHTTPServer(('127.0.0.1',8788),server.handler(server.Workspace(Path(sys.argv[1])))).serve_forever()";
const proc=spawn(py,['-B','-c',code,workspace],{cwd:__dirname,windowsHide:true,stdio:['ignore','pipe','pipe']});let logs='';proc.stderr.on('data',b=>logs+=b.toString());
let browser;const result={synthetic_pipeline_only:true,workspace,checks:[],page_errors:[]};
(async()=>{try{
 for(let i=0;i<100;i++){if(proc.exitCode!==null)throw Error(logs);try{if((await fetch('http://127.0.0.1:8788/api/health')).ok)break;}catch{}await new Promise(r=>setTimeout(r,100));}
 browser=await chromium.launch({channel:'msedge',headless:true,args:['--no-first-run','--disable-background-networking']});const page=await browser.newPage({viewport:{width:1280,height:900}});
 page.on('pageerror',e=>result.page_errors.push(e.message));await page.route('**/*',r=>new URL(r.request().url()).hostname==='127.0.0.1'?r.continue():r.abort());
 await page.goto('http://127.0.0.1:8788/');await page.locator(`#projects option[value="${legacyId}"]`).waitFor({state:'attached'});await page.locator('#projects').selectOption(legacyId);await page.locator('[data-tab=flow]').click();
 await page.locator('#flow-copy').click();await page.getByRole('heading',{name:'Projeto e apoios',exact:true}).waitFor();
 assert.deepEqual(fs.readFileSync(source),original);assert.deepEqual(fs.readFileSync(path.join(workspace,'projects',legacyId+'.json')),original);result.checks.push('legacy copied without changing original bytes');
 await page.locator('#projects').selectOption(id);await page.locator('#flow-reviewer').fill('Synthetic reviewer');
 async function approve(next,{facts=false,rehearsal=false}={}){if(facts)await page.locator('#flow-facts').check();if(rehearsal)await page.locator('#flow-rehearsal').check();const response=page.waitForResponse(r=>r.url().endsWith('/api/workflow/approve'));await page.locator('#flow-approve').click();const r=await response;if(!r.ok())throw Error(await r.text());await page.waitForFunction(next=>document.querySelector('[data-flow-step="'+next+'"]')?.className==='',next);}
 await approve('selection');await approve('connections');await page.locator('#flow-connections').click();await page.locator('#content').getByText('2 destinos · 2 pares direcionados · 2 calculáveis · 0 pendentes.').waitFor();await approve('routes');
 await page.locator('#flow-routes').click();await page.getByText('2 trajetos preparados.',{exact:true}).waitFor();
 let raw=JSON.parse(fs.readFileSync(path.join(workspace,'projects',id+'.json'),'utf8'));assert(!('routes'in raw));assert(raw.preparation.modules.visual.data.routes.every(r=>r.sections.length===0));result.checks.push('canonical module data','routes generated without premature scripts');
 await approve('descriptions');await page.locator('#flow-description-0').fill('Synthetic overview reviewed before partition.');await page.locator('#flow-save-descriptions').click();await page.waitForTimeout(150);await approve('partition',{facts:true});
 await page.locator('#flow-partition-preview').click();await page.locator('#flow-partition-review').waitFor();await page.locator('#flow-facts').check();await page.locator('#flow-partition-review').click();await page.locator('#flow-generate-scripts').waitFor();
 await page.locator('#flow-generate-scripts').click();await page.getByRole('button',{name:'Editar trechos e instruções no mapa',exact:true}).waitFor();
 result.checks.push('descriptions reviewed before partition','partition reviewed before script generation');
 await approve('audio',{facts:true,rehearsal:true});
 python("from pathlib import Path;import sys;from test_project_workflow import audio;from server import Workspace;w=Workspace(Path(sys.argv[1]));p=w.read(sys.argv[2]);audio(p,Path(sys.argv[1]));[a.update(reviewed=False) for a in p['audio'].values()];w.write(p)",workspace,id);
 await page.reload();await page.locator('[data-flow-tab=voice]').click();await page.locator('[data-audio-review]').first().waitFor();
 for(const box of await page.locator('[data-audio-review]').all()){const response=page.waitForResponse(r=>r.url().endsWith('/api/review-audio'));await box.check();const r=await response;if(!r.ok())throw Error(await r.text());await page.waitForTimeout(20);}
 await page.locator('[data-tab=flow]').click();await page.locator('#flow-approve').waitFor();await page.locator('#flow-reviewer').fill('Synthetic reviewer');await approve('release');
 await page.locator('#flow-check-release').click();await page.getByText('Conferência de conteúdo concluída.',{exact:true}).waitFor();
 await approve('release');assert(await page.locator('#flow-export').isEnabled());const response=page.waitForResponse(r=>r.url().endsWith('/api/export'));await page.locator('#flow-export').click();const exported=await response;if(!exported.ok())throw Error(await exported.text());await page.getByText('Baixar ZIP local',{exact:true}).waitFor();
 result.checks.push('audio requires explicit listening review','release validated','local ZIP generated without publishing');
 assert.deepEqual(result.page_errors,[]);assert.deepEqual(fs.readFileSync(source),original);
 await page.screenshot({path:path.join(qa,'project-flow-release.png'),fullPage:true});result.ok=true;result.exports=fs.readdirSync(path.join(workspace,'exports')).filter(f=>f.endsWith('.zip'));fs.writeFileSync(path.join(qa,'project-flow-browser.report.json'),JSON.stringify(result,null,2));console.log(JSON.stringify(result));
 }catch(e){result.error=String(e);result.server_logs=logs;if(browser){const page=browser.contexts()[0]?.pages()[0];result.body=await page?.locator('body').innerText();}fs.writeFileSync(path.join(qa,'project-flow-browser.failure.json'),JSON.stringify(result,null,2));throw e;
 }finally{if(browser)await browser.close();proc.kill();}})().catch(e=>{console.error(e);process.exitCode=1;});
