const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict'),path=require('node:path');
const script=fs.readFileSync(path.join(__dirname,'../web/saved-narratives.js'),'utf8');
const source={candidate_key:'candidate',base_plan_key:'plan',review_key:'review'};
const history=()=>({source:{...source},narratives:[{key:'saved',sha256:'hash',route_count:2,events_without_text:3,departure_handoff_count:1}],issues:[]});
const record=()=>({key:'saved',candidate_key:'candidate',base_plan_key:'plan',review_key:'review',narrative:{departure_handoffs:[{pinned:'unchanged'}],routes:[]}});
function env(api){
 const fields=new Proxy({}, {get:(o,k)=>o[k]||(o[k]={value:'',children:[],replaceChildren(){this.children=[];this.value=''}})});
 const ctx={JSON,Error,narrativeRecord:{key:'original'},narrativeSequence:0,candidateRecord:{key:'candidate'},actionPlanRecord:{key:'plan'},actionReviewRecord:{key:'review'},reviewEditorDirty:false,guidanceReviewDirty:false,editorialDirty:false,packageHumanDirty:false,assessmentDraft:null,adaptationBusy:false,packagePreparationBusy:false,guidanceReviewBusy:false,editorialBusy:false,packageHumanBusy:false,assessmentSaving:false,$:k=>fields[k],api,act:f=>f,setStatus(){},cutGuard(){if(ctx.reviewEditorDirty)throw Error('Edição não salva')},narrativeSource(){return {base_plan_key:ctx.actionPlanRecord.key,review_key:ctx.actionReviewRecord?.key||null}},renderNarrative(){ctx.renderSavedNarratives()}};
 ctx.node=(tag,text,parent)=>{const n={textContent:text};parent.children.push(n);return n};vm.createContext(ctx);vm.runInContext(script,ctx);return {ctx,fields};
}
async function ready(api){const e=env(api);await e.ctx.refreshSavedNarratives();e.fields.savedNarrativeChoice.value='saved';return e}
(async()=>{
 let calls=[];const exact=record();let e=await ready(async url=>{calls.push(url);return url.includes('narrative-history')?history():exact});assert.equal(e.fields.openSavedNarrative.disabled,true);e.fields.savedNarrativeChoice.onchange();assert.equal(e.fields.openSavedNarrative.disabled,false);await e.ctx.openSavedNarrative();assert.equal(e.ctx.narrativeRecord,exact);assert.equal(exact.narrative.departure_handoffs[0].pinned,'unchanged');assert(calls.every(u=>!u.includes('prepare-')));
 e=await ready(async()=>history());e.ctx.reviewEditorDirty=true;await assert.rejects(e.ctx.openSavedNarrative(),/não salva/);assert.equal(e.ctx.narrativeRecord.key,'original');
 e.ctx.reviewEditorDirty=false;e.ctx.guidanceReviewDirty=true;await assert.rejects(e.ctx.openSavedNarrative(),/revisão aberta/);e.ctx.guidanceReviewDirty=false;e.ctx.assessmentDraft={};await assert.rejects(e.ctx.openSavedNarrative(),/revisão aberta/);e.ctx.assessmentDraft=null;e.ctx.packagePreparationBusy=true;await assert.rejects(e.ctx.openSavedNarrative(),/operação/);
 let finish;e=env(()=>new Promise(r=>finish=r));const loading=e.ctx.refreshSavedNarratives();e.ctx.actionReviewRecord={key:'new-review'};e.ctx.renderSavedNarratives();finish(history());await loading;assert.equal(e.fields.savedNarrativeChoice.children.length,1);
 e=await ready(async url=>url.includes('narrative-history')?history():new Promise(r=>finish=r));const pending=e.ctx.openSavedNarrative();e.ctx.reviewEditorDirty=true;finish(record());await assert.rejects(pending,/não salva/);assert.equal(e.ctx.narrativeRecord.key,'original');
 e=await ready(async url=>url.includes('narrative-history')?history():new Promise(r=>finish=r));const opening=e.ctx.openSavedNarrative();e.ctx.narrativeSequence++;e.ctx.narrativeRecord={key:'new-composition'};finish(record());await opening;assert.equal(e.ctx.narrativeRecord.key,'new-composition');
 e=await ready(async url=>url.includes('narrative-history')?history():({...record(),review_key:'other'}));await assert.rejects(e.ctx.openSavedNarrative(),/não pertence/);assert.equal(e.ctx.narrativeRecord.key,'original');
 e=await ready(async()=>history());e.fields.savedNarrativeChoice.value='foreign';await assert.rejects(e.ctx.openSavedNarrative(),/selecione/);
 e=env(async()=>{throw Error('offline')});await assert.rejects(e.ctx.refreshSavedNarratives(),/offline/);assert.equal(e.fields.refreshSavedNarratives.disabled,false);
 console.log('Nine saved-narrative controller cases passed; no write endpoint invoked.');
})().catch(e=>{console.error(e);process.exitCode=1});
