const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict'),path=require('node:path');
const text=fs.readFileSync(path.join(__dirname,'../web/app.js'),'utf8');
const fields=new Proxy({}, {get:(o,k)=>o[k]||(o[k]={hidden:false,required:false,value:'',disabled:false})});
let saved,loaded,message;
const ctx={console,JSON,editingReviewTarget:null,reviewSaving:false,reuseSaving:false,reviewEditorDirty:false,actionPlanRecord:{key:'base'},actionReviewRecord:{revision:2},$:k=>fields[k],actionDistance:n=>n+' m',setStatus:m=>{message=m},api:async(url,body)=>{saved={url,body};return {revision:3}},loadReviewHistory:async(...args)=>{loaded=args},act:f=>()=>{ctx.pending=f();return ctx.pending}};
vm.createContext(ctx);
vm.runInContext(text.split('\n').find(l=>l.startsWith('function beginReview(')),ctx);
vm.runInContext(text.slice(text.indexOf('function openDistanceCheckpoint(')),ctx);
vm.runInContext(text.split('\n').find(l=>l.startsWith('$(')&&l.includes('"reviewEditor").onsubmit=')),ctx);
(async()=>{
 const change={kind:'distance_checkpoint',route_id:'r',section_id:'s',source_reference:{entity_id:'ref',entity_revision:3,source_sha256:'hash'},context_token:'fixed',basis:'user_confirmed_no_landmark',basis_note:'Base original',reference_name:'Ponto estimado'};
 const section={index:1,checkpoint:{distance_instruction:{reference_name:change.reference_name,basis_note:change.basis_note,adjustment:{change},context:{last_movement_length_m:15,end_node:'node',source_reference:change.source_reference}}}};
 ctx.openDistanceCheckpoint(section,{});assert.equal(fields.reviewDistanceFields.hidden,false);assert.equal(fields.reviewDistanceName.required,true);assert.equal(fields.reviewDistanceName.value,change.reference_name);assert.match(fields.reviewDistanceInfo.textContent,/ref/);
 ctx.reviewEditorDirty=false;ctx.beginReview({kind:'action_text'},'Outro ajuste');assert.equal(fields.reviewDistanceFields.hidden,true);assert.equal(fields.reviewDistanceName.required,false);assert.equal(fields.reviewDistanceBasis.required,false);
 ctx.openDistanceCheckpoint(section,{});fields.reviewDistanceName.value='Novo texto estimado';fields.reviewDistanceBasis.value='Nova justificativa';fields.reviewActor.value='Revisor';fields.reviewReason.value='Revisão';
 fields.reviewEditor.onsubmit({preventDefault(){}});await ctx.pending;assert.equal(saved.url,'/api/revise-actions');assert.equal(saved.body.expected_revision,2);assert.equal(saved.body.changes[0].context_token,'fixed');assert.deepEqual(saved.body.changes[0].source_reference,change.source_reference);assert.equal(saved.body.changes[0].reference_name,'Novo texto estimado');assert.equal(saved.body.changes[0].basis_note,'Nova justificativa');assert.deepEqual(loaded,['base',3]);assert.equal(fields.reviewEditor.hidden,true);
 saved=null;ctx.reviewEditorDirty=true;ctx.openDistanceCheckpoint(section,{});assert.match(message,/Salve ou cancele/);assert.equal(saved,null);
 console.log('Four distance-checkpoint controller cases passed; source bindings preserved.');
})().catch(e=>{console.error(e);process.exitCode=1});
