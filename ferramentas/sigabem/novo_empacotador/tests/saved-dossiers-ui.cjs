const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict'),path=require('node:path');
const script=fs.readFileSync(path.join(__dirname,'../web/saved-dossiers.js'),'utf8');
const sources=()=>({inspection_key:'inspection',assessment_key:null,comparison_key:null});
const history=()=>({sources:sources(),dossiers:[{key:'saved',sha256:'hash',file_count:7}],issues:[]});const record=()=>({key:'saved',sources:sources(),manifest:{original:true}});
function env(api){
 const fields=new Proxy({}, {get:(o,k)=>o[k]||(o[k]={value:'',children:[],replaceChildren(){this.children=[];this.value=''}})});
 const ctx={JSON,Error,URLSearchParams,sources:sources(),dossierRecord:{key:'original'},dossierSequence:0,assessmentDraft:null,assessmentSaving:false,assessmentLoading:false,comparisonBusy:false,comparisonLoading:false,dossierBusy:false,consumerStartBusy:false,reviewEditorDirty:false,$:k=>fields[k],api,act:f=>f,cutGuard(){if(ctx.reviewEditorDirty)throw Error('Edição não salva')},dossierSelection(){return ctx.sources},renderDossier(){ctx.renderSavedDossiers()},setStatus:m=>ctx.message=m,loadConsumerHistory:async key=>{ctx.historyKey=key;ctx.run={key:'archived',status:'passed'}}};
 ctx.node=(tag,text,parent)=>{const n={textContent:text};parent.children.push(n);return n};vm.createContext(ctx);vm.runInContext(script,ctx);return {ctx,fields};
}
async function ready(api){const e=env(api);await e.ctx.refreshSavedDossiers();e.fields.savedDossierChoice.value='saved';return e}
(async()=>{
 let calls=[];const exact=record();let e=await ready(async url=>{calls.push(url);return url.includes('dossier-history')?history():exact});await e.ctx.openSavedDossier();assert.equal(e.ctx.dossierRecord,exact);assert.equal(e.ctx.historyKey,'saved');assert.equal(e.ctx.run.key,'archived');assert(calls.every(u=>!u.includes('prepare-')&&!u.includes('consumer-tests')));
 e=await ready(async()=>history());e.ctx.assessmentDraft={pending:true};await assert.rejects(e.ctx.openSavedDossier(),/avaliação aberta/);e.ctx.assessmentDraft=null;e.ctx.reviewEditorDirty=true;await assert.rejects(e.ctx.openSavedDossier(),/não salva/);e.ctx.reviewEditorDirty=false;e.ctx.consumerStartBusy=true;await assert.rejects(e.ctx.openSavedDossier(),/operação/);
 let finish;e=env(()=>new Promise(r=>finish=r));const pendingList=e.ctx.refreshSavedDossiers();e.ctx.sources.assessment_key='new';e.ctx.renderSavedDossiers();finish(history());await pendingList;assert.equal(e.fields.savedDossierChoice.children.length,1);
 e=await ready(async u=>u.includes('dossier-history')?history():new Promise(r=>finish=r));const pending=e.ctx.openSavedDossier();e.ctx.assessmentDraft={late:true};finish(record());await assert.rejects(pending,/avaliação aberta/);assert.equal(e.ctx.dossierRecord.key,'original');
 e=await ready(async u=>u.includes('dossier-history')?history():new Promise(r=>finish=r));const opening=e.ctx.openSavedDossier();e.ctx.dossierSequence++;e.ctx.dossierRecord={key:'new-dossier'};finish(record());await opening;assert.equal(e.ctx.dossierRecord.key,'new-dossier');
 e=await ready(async u=>u.includes('dossier-history')?history():({...record(),sources:{...sources(),comparison_key:'other'}}));await assert.rejects(e.ctx.openSavedDossier(),/não pertence/);assert.equal(e.ctx.dossierRecord.key,'original');
 e=env(async()=>{throw Error('offline')});await assert.rejects(e.ctx.refreshSavedDossiers(),/offline/);assert.equal(e.fields.refreshSavedDossiers.disabled,false);
 console.log('Seven saved-dossier controller scenarios passed; no archive or test created.');
})().catch(e=>{console.error(e);process.exitCode=1});
