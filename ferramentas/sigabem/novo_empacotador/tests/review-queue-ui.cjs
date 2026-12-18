const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict'),path=require('node:path');
const script=fs.readFileSync(path.join(__dirname,'../web/review-queue.js'),'utf8');
function env(api){
 const fields=new Proxy({}, {get:(o,k)=>o[k]||(o[k]={value:k==='reviewQueueKind'?'all':'',children:[],replaceChildren(){this.children=[]},scrollIntoView(){}})});
 const pair={id:'pair',routes:[{id:'r'}]},candidateRecord={key:'candidate',candidate:{package:{pairs:[pair]}}};
 const ctx={console,JSON,Error,currentPair:null,currentRoute:null,currentChoice:null,currentSection:null,currentActionRoute:null,currentActionId:null,currentActionSegments:[],inspectionMapRecord:{snapshot:{segments:[{id:"a",number:13}],localities:[{id:"local-a",name:"Bloco A"}],pois:[]}},narrativeRecord:{key:'old'},candidateRecord,actionPlanRecord:{key:'plan'},actionReviewRecord:{key:'review'},reviewSaving:false,reuseSaving:false,reviewEditorDirty:false,$:k=>fields[k],api,cutGuard(){},renderRoutes(){ctx.routesRendered=true},drawGraph(){ctx.graphRendered=true},act:f=>f,actionDistance:n=>n+' m',download(){}};
 ctx.node=(tag,text,parent)=>{const n={tag,textContent:text,children:[]};parent?.children.push(n);return n};vm.createContext(ctx);vm.runInContext(script,ctx);return {ctx,fields};
}
const occurrence={request:{origin_id:'a',destination_id:'b',origin_locality_id:'local-a'},route_id:'r',pair_id:'pair',section_index:2,alternative_index:1,target:{pair_id:'pair',route_id:'r',section_id:'s',segment_ids:['a','b'],node_id:'node'}};
const record=()=>({source:{narrative_key:'old',candidate_key:'candidate',base_plan_key:'plan',review_key:'review'},counts:{events_without_text:1,checkpoint_occurrences:1,checkpoint_contexts:1,initial_orientation_occurrences:0,initial_orientation_contexts:0,other_events_without_text:0,bound_departure_handoffs:0},groups:[{kind:'checkpoint',title:'Fechamento',occurrence_count:1,context:{node_id:'node'},decision:'Conferir',occurrences:[occurrence]}]});
(async()=>{
 let finish;let e=env(()=>new Promise(resolve=>finish=resolve));const pending=e.ctx.loadReviewQueue();e.ctx.narrativeRecord={key:'new'};e.ctx.renderReviewQueue();finish(record());await pending;assert.equal(e.fields.reviewQueueGroups.children.length,0);assert.equal(e.fields.loadReviewQueue.disabled,false);
 e=env(async()=>record());assert.equal(e.ctx.queueLocalityName(occurrence.request,'origin'),'Bloco A');assert.equal(e.ctx.queueSegmentLabel({segment_id:'a',direction:'forward'}),'segmento 13 (A → B)');await e.ctx.loadReviewQueue();assert.equal(e.fields.reviewQueueGroups.children.length,1);assert.equal(e.fields.downloadReviewQueue.disabled,false);
 e.ctx.reviewEditorDirty=true;assert.throws(()=>e.ctx.locateQueueOccurrence(occurrence),/Salve ou cancele/);assert.equal(e.ctx.graphRendered,undefined);e.ctx.reviewEditorDirty=false;
 e.ctx.locateQueueOccurrence(occurrence);assert.equal(e.ctx.currentRoute.id,'r');assert.deepEqual(e.ctx.currentActionSegments,['a','b']);assert.equal(e.ctx.graphRendered,true);
 assert.throws(()=>e.ctx.locateQueueOccurrence({...occurrence}),/não pertence/);
 e.ctx.actionReviewRecord={key:'new-review'};e.ctx.renderReviewQueue();assert.equal(e.fields.reviewQueueGroups.children.length,0);assert.equal(e.fields.downloadReviewQueue.disabled,true);
 e=env(async()=>{throw Error('offline')});await assert.rejects(e.ctx.loadReviewQueue(),/offline/);assert.equal(e.fields.loadReviewQueue.disabled,false);
 e=env(async()=>record());await e.ctx.loadReviewQueue();e.fields.reviewQueueKind.value='departure';e.fields.reviewQueueKind.onchange();assert.equal(e.fields.reviewQueueGroups.children.length,0);
 console.log('Eight queue controller cases passed. No write endpoint invoked.');
})().catch(e=>{console.error(e);process.exitCode=1});
