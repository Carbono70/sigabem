import {chromium} from '../../../homologador/runtime/node_modules/playwright/index.mjs';
import {writeFile} from 'node:fs/promises';
import assert from 'node:assert/strict';
const browser=await chromium.launch({channel:'msedge',headless:true});const results=[];
try{for(const [origin,expected] of [['https://sigabem-homologacao.lovable.app','0.17.1'],['https://sigabem-gragoata.lovable.app','0.11.0']]){
 const c=await browser.newContext();const p=await c.newPage();const r={origin,expected,readOnly:true,freshContext:true,noFilesImported:true,requests:[],errors:[]};p.on('pageerror',e=>r.errors.push(e.message));p.on('request',q=>{if(!['GET','HEAD'].includes(q.method()))r.requests.push({method:q.method(),url:q.url()})});
 const response=await p.goto(origin+'/preferencias',{waitUntil:'domcontentloaded'});r.http=response.status();r.version=await p.getByText(/Versão do aplicativo:/).innerText({timeout:30000});assert(r.version.includes(expected));assert.equal(r.http,200);
 if(expected==='0.17.1'){await p.goto(origin+'/mapas/carregar');r.importPageText=(await p.locator('body').innerText()).slice(0,12000)}
 r.ok=true;results.push(r);await c.close();
}}finally{await browser.close();await writeFile('qa/environments-0171.json',JSON.stringify({checkedAt:new Date().toISOString(),results},null,2))}console.log(JSON.stringify(results,null,2));
