import {chromium} from '../../../homologador/runtime/node_modules/playwright/index.mjs';
import {writeFile} from 'node:fs/promises';
import {resolve} from 'node:path';
const base='https://sigabem-homologacao.lovable.app';
const context=await chromium.launchPersistentContext(resolve('qa/route-prefs-upgrade-profile'),{channel:'msedge',headless:true,viewport:{width:390,height:844},serviceWorkers:'block'});
const report={syntheticOnly:true,externalBlocked:[]};
try{
await context.route('**/*',async r=>{if(!r.request().url().startsWith(base+'/')||!['GET','HEAD'].includes(r.request().method())){report.externalBlocked.push(r.request().url());return r.abort()}return r.continue()});
const p=await context.newPage();await p.goto(base+'/preferencias');await p.getByText('Versão do aplicativo: 0.17.1',{exact:true}).waitFor();await p.getByLabel('Meu leitor de tela',{exact:false}).check();await p.getByRole('radio',{name:'150%',exact:true}).check();
await p.goto(base+'/mapas/carregar');await p.waitForFunction(()=>{const e=document.querySelector('input[type=file]');return e&&!e.disabled});await p.locator('input[type=file]').setInputFiles('qa/route-preferences-synthetic.json');await p.getByText('Mapa guardado e ativado neste aparelho. Nenhum trajeto iniciado.').waitFor();
await p.goto(base+'/rota/qa-unknown');await p.getByRole('button',{name:'Iniciar teste da interface',exact:true}).click();await p.getByRole('heading',{name:'Trecho 1 de 1',exact:true}).waitFor();
report.session=await p.evaluate(()=>JSON.parse(localStorage.getItem('ca.session')));report.prefs=await p.evaluate(()=>JSON.parse(localStorage.getItem('ca.prefs')));report.ok=true;
}finally{await writeFile('qa/route-prefs-upgrade-before.json',JSON.stringify(report,null,2));await context.close()}console.log(JSON.stringify(report,null,2));
