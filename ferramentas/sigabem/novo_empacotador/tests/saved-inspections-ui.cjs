const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict'),path=require('node:path');
const script=fs.readFileSync(path.join(__dirname,'../web/saved-inspections.js'),'utf8');
const history=()=>({source:{narrative_key:'story',narrative_sha256:'hash'},inspections:[{key:'saved',occurrences:10,structural_checks:3}],issues:[]});
const record=()=>({key:'saved',narrative_key:'story',report:{narrative_sha256:'hash',findings:[{original:true}]}});
function env(api){
 const fields=new Proxy({}, {get:(o,k)=>o[k]||(o[k]={value:'',children:[],replaceChildren(){this.children=[];this.value=''}})});
 const ctx={JSON,Error,narrativeRecord:{key:'story',sha256:'hash'},inspectionSequence:0,inspectionRecord:{key:'original'},inspectionPage:3,assessmentDraft:null,assessmentSaving:false,inspectionBusy:false,comparisonBusy:false,dossierBusy:false,consumerStartBusy:false,reviewEditorDirty:false,$:k=>fields[k],api,act:f=>f,cutGuard(){if(ctx.reviewEditorDirty)throw Error('Edição não salva')},renderInspection(){ctx.renderSavedInspections()},setStatus:m=>{ctx.message=m},loadAssessments:async key=>{ctx.assessmentsLoaded=key},loadComparisonSources:async key=>{ctx.comparisonsLoaded=key}};
 ctx.node=(tag,text,parent)=>{const n={textContent:text};parent.children.push(n);return n};vm.createContext(ctx);vm.runInContext(script,ctx);return {ctx,fields};
}
async function ready(api){const e=env(api);await e.ctx.refreshSavedInspections();e.fields.savedInspectionChoice.value='saved';return e}
(async()=>{
 const exact=record();let calls=[];let e=await ready(async url=>{calls.push(url);return url.includes('inspection-history')?history():exact});await e.ctx.openSavedInspection();assert.equal(e.ctx.inspectionRecord,exact);assert.equal(e.ctx.assessmentsLoaded,'saved');assert.equal(e.ctx.comparisonsLoaded,'saved');assert.equal(e.ctx.inspectionPage,0);assert(calls.every(u=>!u.includes('prepare-')));
 e=await ready(async()=>history());e.ctx.assessmentDraft={pending:true};await assert.rejects(e.ctx.openSavedInspection(),/avaliação aberta/);assert.equal(e.ctx.inspectionRecord.key,'original');e.ctx.assessmentDraft=null;e.ctx.reviewEditorDirty=true;await assert.rejects(e.ctx.openSavedInspection(),/não salva/);
 e.ctx.reviewEditorDirty=false;e.ctx.dossierBusy=true;await assert.rejects(e.ctx.openSavedInspection(),/operação/);
 let finish;e=env(()=>new Promise(r=>finish=r));const list=e.ctx.refreshSavedInspections();e.ctx.narrativeRecord={key:'other',sha256:'new'};e.ctx.renderSavedInspections();finish(history());await list;assert.equal(e.fields.savedInspectionChoice.children.length,1);
 e=await ready(async u=>u.includes('inspection-history')?history():new Promise(r=>finish=r));const pending=e.ctx.openSavedInspection();e.ctx.assessmentDraft={late:true};finish(record());await assert.rejects(pending,/avaliação aberta/);assert.equal(e.ctx.inspectionRecord.key,'original');
 e=await ready(async u=>u.includes('inspection-history')?history():new Promise(r=>finish=r));const opening=e.ctx.openSavedInspection();e.ctx.inspectionSequence++;e.ctx.inspectionRecord={key:'new-report'};finish(record());await opening;assert.equal(e.ctx.inspectionRecord.key,'new-report');
 e=await ready(async u=>u.includes('inspection-history')?history():({...record(),narrative_key:'other'}));await assert.rejects(e.ctx.openSavedInspection(),/não pertence/);assert.equal(e.ctx.inspectionRecord.key,'original');
 e=env(async()=>{throw Error('offline')});await assert.rejects(e.ctx.refreshSavedInspections(),/offline/);assert.equal(e.fields.refreshSavedInspections.disabled,false);
 console.log('Eight inspection controller cases passed; no decision or report created.');
})().catch(e=>{console.error(e);process.exitCode=1});
