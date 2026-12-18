import {chromium} from '../../../homologador/runtime/node_modules/playwright/index.mjs';
import {readFile,writeFile} from 'node:fs/promises';
import {resolve} from 'node:path';
import assert from 'node:assert/strict';
const p=JSON.parse(await readFile('qa/full-review-plan.json','utf8'));
const c=await chromium.launchPersistentContext(resolve('qa/ui-upgrade-profile-20261115'),{channel:'msedge',headless:true,viewport:{width:390,height:844}}),page=await c.newPage();page.setDefaultTimeout(90000);
try{
await page.goto('https://sigabem-homologacao.lovable.app/percurso');await page.getByRole('button',{name:'Encerrar trajeto',exact:true}).click();await page.getByRole('button',{name:'Encerrar e continuar',exact:true}).click();
await page.goto('https://sigabem-homologacao.lovable.app/rota/'+p.route.id+'?'+new URLSearchParams(p.places));await page.getByRole('button',{name:'Iniciar teste da interface',exact:true}).click();await page.getByRole('heading',{name:'Trecho 1 de 3',exact:true}).waitFor();
await page.waitForSelector('#lovable-badge-cta');
await page.waitForFunction(()=>{const a=document.querySelector('.arrival-action button').getBoundingClientRect();return ['lovable-badge-cta','lovable-badge-close'].every(id=>{const e=document.getElementById(id);if(!e)return true;const b=e.getBoundingClientRect();return !b.width||!b.height||a.right<=b.left||a.left>=b.right||a.bottom<=b.top||a.top>=b.bottom;});});
await page.screenshot({path:'qa/percurso-compact-arrival-390.png'});
const result=await page.evaluate(()=>({links:Array.from(document.querySelectorAll('a,button,iframe')).filter(e=>/edit with|lovable/i.test((e.textContent||'')+' '+e.id+' '+e.getAttribute('title'))).map(e=>({tag:e.tagName,id:e.id,text:e.textContent?.slice(0,120),rect:e.getBoundingClientRect().toJSON()})),arrival:document.querySelector('.arrival-action').getBoundingClientRect().toJSON()}));result.ok=true;result.checks=['arrival button does not intersect actual hosting badge'];
const session=await page.evaluate(()=>localStorage.getItem('ca.session'));
await page.setViewportSize({width:320,height:568});await page.evaluate(()=>document.documentElement.style.fontSize='250%');
await page.waitForFunction(()=>{const a=document.querySelector('.arrival-action button').getBoundingClientRect();const s=document.querySelector('.navigation-scroll').getBoundingClientRect();return a.y>=0&&a.bottom<=innerHeight&&s.bottom<=a.y&&['lovable-badge-cta','lovable-badge-close'].every(id=>{const e=document.getElementById(id);if(!e)return true;const b=e.getBoundingClientRect();return !b.width||!b.height||a.right<=b.left||a.left>=b.right||a.bottom<=b.top||a.top>=b.bottom;});});
const visibleText=p.firstSectionText.replace('Me avise quando chegar lá.','').trim();
await page.screenshot({path:'qa/percurso-compact-arrival-320-before-check.png'});
console.log(JSON.stringify(await page.evaluate(()=>({paragraphs:Array.from(document.querySelectorAll('.instruction-band p')).map(e=>({text:e.textContent,nodes:Array.from(e.childNodes).map(n=>({type:n.nodeType,text:n.textContent?.slice(0,20)})),rect:e.getBoundingClientRect().toJSON()})),scroll:document.querySelector('.navigation-scroll').getBoundingClientRect().toJSON(),scrollTop:document.querySelector('.navigation-scroll').scrollTop})),null,2));
await page.waitForFunction(text=>{const el=Array.from(document.querySelectorAll('.instruction-band p')).find(e=>e.textContent.trim()===text);if(!el)return false;const node=Array.from(el.childNodes).find(n=>n.nodeType===Node.TEXT_NODE&&n.textContent.trim());if(!node)return false;const range=document.createRange();range.setStart(node,0);range.setEnd(node,Math.min(5,node.textContent.length));const r=range.getBoundingClientRect(),v=document.querySelector('.navigation-scroll').getBoundingClientRect();const ctx=document.createElement('canvas').getContext('2d');ctx.font=getComputedStyle(el).font;const metrics=ctx.measureText(node.textContent.slice(0,5));const inkTop=r.top+metrics.fontBoundingBoxAscent-metrics.actualBoundingBoxAscent,inkBottom=r.top+metrics.fontBoundingBoxAscent+metrics.actualBoundingBoxDescent;return inkTop>=v.top&&inkBottom<=v.bottom;},visibleText);
await page.screenshot({path:'qa/percurso-compact-arrival-320.png'});result.checks.push('320px enlarged text: hosting badge, CTA and scroll area remain disjoint; first instruction line visible without manual scrolling');
await page.locator('#lovable-badge-close').click();
await page.waitForFunction(()=>{const e=document.getElementById('lovable-badge-cta');return !e||!e.getBoundingClientRect().height;});
assert.equal(await page.evaluate(()=>localStorage.getItem('ca.session')),session);result.checks.push('closing host badge preserves session');
console.log(JSON.stringify(result,null,2));await writeFile('qa/percurso-badge-layout.json',JSON.stringify(result,null,2));
}finally{await c.close();}
