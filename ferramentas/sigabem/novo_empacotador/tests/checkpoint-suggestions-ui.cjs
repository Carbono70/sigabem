// Pure controller regression, without launching or manipulating a browser.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict'),path=require('node:path');
const text=fs.readFileSync(path.join(__dirname,'../web/app.js'),'utf8');
const code=text.slice(text.indexOf('async function fillFeatureCheckpointSuggestion(button){'));
function context(api){const fields={reviewChoice:{value:''},reviewReferenceUntil:{value:''},reviewReferenceName:{value:''}};const messages=[];
 const ctx={editingReviewTarget:{kind:'checkpoint_instruction',route_id:'r',section_id:'s'},actionReviewRecord:null,actionPlanRecord:{key:'base'},reviewEditorDirty:false,api,$:key=>fields[key],setStatus:(...args)=>messages.push(args)};
 vm.createContext(ctx);vm.runInContext(code,ctx);return {ctx,fields,messages};}
const response={proposals:[{change:{route_id:'r',section_id:'s',reference_token:'ref',reference_until:'até o início da rampa',reference_name:'o início da rampa'}}]};
(async()=>{
 let calls=0;let c=context(async()=>{calls++;return response}),button={disabled:false};await c.ctx.fillFeatureCheckpointSuggestion(button);
 assert.equal(c.fields.reviewReferenceName.value,'o início da rampa');assert.equal(c.ctx.reviewEditorDirty,true);assert.equal(calls,1);assert.equal(button.disabled,false);
 c=context(async()=>{throw Error('Should not call API')});c.fields.reviewReferenceUntil.value='Minha edição';await c.ctx.fillFeatureCheckpointSuggestion({});assert.equal(c.fields.reviewReferenceUntil.value,'Minha edição');
 let finish;c=context(()=>new Promise(resolve=>{finish=resolve}));button={};const pending=c.ctx.fillFeatureCheckpointSuggestion(button);c.fields.reviewReferenceName.value='Edição durante a consulta';finish(response);await pending;assert.equal(c.fields.reviewReferenceName.value,'Edição durante a consulta');assert.equal(c.fields.reviewChoice.value,'');
 c=context(()=>new Promise(resolve=>{finish=resolve}));const other=c.ctx.fillFeatureCheckpointSuggestion({});c.ctx.editingReviewTarget={kind:'checkpoint_instruction',route_id:'other',section_id:'other'};finish(response);await other;assert.equal(c.fields.reviewChoice.value,'');
 c=context(async()=>{throw Error('offline')});button={};await assert.rejects(c.ctx.fillFeatureCheckpointSuggestion(button));assert.equal(button.disabled,false);
 console.log('Five controller cases passed; no save endpoint invoked.');
})().catch(error=>{console.error(error);process.exitCode=1});
