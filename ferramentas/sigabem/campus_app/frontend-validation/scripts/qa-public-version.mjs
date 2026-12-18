import {chromium} from '../../../homologador/runtime/node_modules/playwright/index.mjs';
import {mkdir,writeFile} from 'node:fs/promises';
const url='https://sigabem-gragoata.lovable.app/preferencias';
const browser=await chromium.launch({channel:'msedge',headless:true});const report={url,readOnly:true,pageErrors:[]};
try{
 const context=await browser.newContext({viewport:{width:390,height:844}}),page=await context.newPage();page.on('pageerror',e=>report.pageErrors.push(e.message));
 const response=await page.goto(url,{waitUntil:'domcontentloaded'});report.http=response.status();
 report.visibleVersion=await page.getByText(/Versão do aplicativo:/).innerText({timeout:30000});
 await mkdir('qa',{recursive:true});await page.screenshot({path:'qa/public-version-before-rollout-017.png',fullPage:true});report.ok=true;
}catch(e){report.ok=false;report.error=String(e);throw e;}
finally{await mkdir('qa',{recursive:true});await writeFile('qa/public-version-before-rollout-017.json',JSON.stringify(report,null,2));await browser.close();}
console.log(JSON.stringify(report,null,2));
