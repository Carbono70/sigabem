import type { TraversalCapture } from "../tactile/traversal-controller";
import { acceptable, occurrenceCategories, reviewIssues, type Mark, type WalkingDraft, type WalkingOccurrence } from "./model";
import { update } from "./store";
type Edit=(row:WalkingDraft)=>WalkingDraft;
/** Local-only commands. All time/point ownership is captured before the first await. */
export class WalkingController {
  busy=false;error:string | null=null;
  private tail:Promise<unknown>=Promise.resolve();private failed:Edit | undefined;
  private active:string | undefined;private stopping=false;private pending=false;
  private patches:Edit[]=[];
  private optimistic:WalkingDraft | undefined;
  private listeners=new Set<()=>void>();
  constructor(public draft:WalkingDraft,private capture:TraversalCapture,private persist=update){}
  subscribe(fn:()=>void){this.listeners.add(fn);return()=>{this.listeners.delete(fn);};}
  private notify(){this.listeners.forEach(fn=>fn());}
  get saveFailed(){return !!this.failed;}
  get recording(){return !!this.active && !this.stopping;}
  get presented(){return this.optimistic ?? this.draft;}
  private async edit(fn:Edit){try{this.draft=await this.persist(this.draft.id,this.draft.revision,fn);this.failed=undefined;this.error=null;this.notify();}catch(error){this.failed=fn;throw error;}}
  private command(fn:()=>Promise<void>){
    this.busy=true;this.notify();const result=this.tail.then(fn).catch(error=>{this.error=String(error instanceof Error ? error.message : error);this.notify();throw error;});
    const settled=result.catch(()=>{});this.tail=settled;
    return result.finally(()=>{if(this.tail===settled){this.busy=false;this.notify();}});
  }
  private gate(){if(this.busy || this.pending || this.failed || this.draft.state!=="draft")throw Error("Operação indisponível; resolva a pendência local");}
  confirmStart(){try{this.gate();}catch(e){return Promise.reject(e);}return this.command(()=>this.edit(row=>({...row,located:true,screen:"film"})));}
  resume(){return this.command(()=>this.edit(row=>({...row,takes:row.takes.map(t=>t.state==="recording" ? {...t,state:"interrupted",accepted:false} : t)})));}
  begin(){
    try{this.gate();if(!this.draft.located || this.active)throw Error("Confirme o início antes de gravar");if(this.draft.plan.mission && this.draft.takes.length)throw Error("Nova tentativa exige nova execução");}catch(e){return Promise.reject(e);}
    const obs=this.capture.origin?.() ?? this.capture.observe();if(!obs)return Promise.reject(Error("Inicie a gravação explicitamente"));
    const id=crypto.randomUUID(),mark:Mark={id:crypto.randomUUID(),ms:0,at:obs.observed_at,kind:"start"};this.active=id;this.stopping=false;
    return this.command(async()=>{
      const add:Edit=row=>({...row,screen:"film",selectedTake:undefined,takes:[...row.takes,{id,mediaId:obs.media_id,state:"recording",marks:[mark],occurrences:[],accepted:false}]});
      try{await this.edit(add);}catch(error){this.active=undefined;this.stopping=true;this.failed=row=>{const next=add(row);return {...next,takes:next.takes.map(t=>t.id===id ? {...t,state:"interrupted",accepted:false}:t)};};await this.capture.stop().catch(()=>{});throw error;}
    });
  }
  passage(pointId?:string){
    try{this.gate();}catch(e){return Promise.reject(e);}
    const take=this.draft.takes.find(t=>t.id===this.active),obs=this.capture.observe();
    if(!take || !obs || this.stopping || obs.media_id!==take.mediaId)return Promise.reject(Error("Gravação ativa necessária"));
    const previous=this.draft.plan.points.findIndex(p=>p.id===take.marks.filter(m=>m.kind==="passage").at(-1)?.pointId);
    const index=this.draft.plan.mission ? previous+1:take.marks.filter(m=>m.kind==="passage").length,point=pointId ? this.draft.plan.points.find(p=>p.id===pointId):this.draft.plan.points[index],ms=Math.floor(obs.media_t_ms);
    if(pointId && (!point || this.draft.plan.points.indexOf(point)<=previous))return Promise.reject(Error("Passagens devem seguir a ordem planejada, sem repetir ponto"));
    if(this.draft.plan.mission && !point)return this.finish(true);
    if(this.draft.plan.mission ? ms<(take.marks.at(-1)?.ms ?? 0):ms<=(take.marks.at(-1)?.ms ?? 0) || take.occurrences.some(o=>o.ms>=ms))return Promise.reject(Error("Aguarde o relógio avançar antes da passagem"));
    const mark:Mark={id:crypto.randomUUID(),ms,at:obs.observed_at,kind:point ? "passage":"finish",...(point ? {pointId:point.id}:{})};
    this.pending=true;
    const stop=point ? undefined:this.capture.stop(ms);if(stop){this.stopping=true;void stop.catch(()=>{});}
    const edit:Edit=row=>({...row,screen:point ? row.screen:"review",takes:row.takes.map(t=>t.id===take.id ? {...t,marks:t.marks.some(m=>m.id===mark.id) ? t.marks:[...t.marks,mark],state:point ? (this.stopping ? "interrupted":t.state):"stopped"}:t)});
    return this.command(async()=>{
      if(stop){try{await stop;}catch(error){
        this.active=undefined;this.pending=false;
        await this.edit(row=>({...row,takes:row.takes.map(t=>t.id===take.id ? {...t,state:"interrupted",accepted:false}:t)}));throw error;
      }}
      try{await this.edit(edit);if(!point)this.active=undefined;}
      finally{this.pending=false;}
    });
  }
  finish(arrived:boolean){
    try{this.gate();}catch(e){return Promise.reject(e);}
    const take=this.draft.takes.find(t=>t.id===this.active),obs=this.capture.observe();
    if(!take || !obs || obs.media_id!==take.mediaId || this.stopping)return Promise.reject(Error("Gravação ativa necessária"));
    const ms=Math.floor(obs.media_t_ms);if(ms<=0 || ms<(take.marks.at(-1)?.ms ?? 0) || take.occurrences.some(o=>o.ms>ms))return Promise.reject(Error("Aguarde o relógio antes de encerrar"));
    const mark:Mark={id:crypto.randomUUID(),ms,at:obs.observed_at,kind:"finish",arrived};
    this.pending=true;this.stopping=true;const stop=this.capture.stop(ms);void stop.catch(()=>{});
    return this.command(async()=>{try{await stop;await this.edit(row=>({...row,screen:"review",takes:row.takes.map(t=>t.id===take.id ? {...t,marks:[...t.marks,mark],state:"stopped"}:t)}));}catch(error){if(!this.failed)await this.edit(row=>({...row,takes:row.takes.map(t=>t.id===take.id ? {...t,state:"interrupted",accepted:false}:t)}));throw error;}finally{this.pending=false;this.active=undefined;}});
  }
  mark(category:WalkingOccurrence["category"]="outra"){
    try{this.gate();if(!occurrenceCategories.includes(category))throw Error("Categoria inválida");}catch(e){return Promise.reject(e);}
    const take=this.draft.takes.find(t=>t.id===this.active),obs=this.capture.observe();if(!take || !obs || this.stopping || obs.media_id!==take.mediaId)return Promise.reject(Error("Inicie a filmagem para marcar"));
    const occurrence:WalkingOccurrence={id:crypto.randomUUID(),ms:Math.floor(obs.media_t_ms),at:obs.observed_at,pointIndex:take.marks.filter(m=>m.kind==="passage").length,category,blocked:false,detour:false,note:"",photoIds:[]};
    const done=this.command(()=>this.edit(row=>({...row,takes:row.takes.map(t=>t.id===take.id ? {...t,occurrences:[...t.occurrences,occurrence]}:t)})));
    return done.then(()=>occurrence.id);
  }
  patchOccurrence(takeId:string,id:string,patch:Partial<Pick<WalkingOccurrence,"category" | "blocked" | "detour" | "note" | "photoIds" | "pointId">>){
    // Queue patches, never replace an occurrence captured by a stale render.
    const edit:Edit=row=>({...row,takes:row.takes.map(t=>t.id===takeId ? {...t,occurrences:t.occurrences.map(o=>o.id===id ? {...o,...patch}:o)}:t)});
    if(this.draft.state!=="draft")return Promise.reject(Error("Caminhada congelada"));
    this.optimistic=edit(structuredClone(this.presented));this.notify();
    this.patches.push(edit);
    return this.command(()=>this.drainPatches());
  }
  private async drainPatches(retry=false){
    if(this.failed && !retry)throw Error("Salvamento pendente; tente salvar novamente");
    while(this.patches.length){const edit=this.patches[0];if(!edit)break;await this.edit(edit);this.patches.shift();}
    this.optimistic=undefined;this.notify();
  }
  stop(){
    if(this.stopping)return this.tail.then(()=>{});this.stopping=true;
    const takeId=this.active,stop=this.capture.stop();void stop.catch(()=>{});
    return this.command(async()=>{try{await stop;}finally{const pending=this.failed;await this.edit(row=>{const next=pending ? pending(row):row;return {...next,takes:next.takes.map(t=>t.id===takeId ? {...t,state:"interrupted",accepted:false}:t)};});this.active=undefined;}});
  }
  retry(){if(this.busy)return this.tail.then(()=>{});if(this.patches.length)return this.command(()=>this.drainPatches(true));const edit=this.failed;if(!edit)return Promise.reject(Error("Nenhum salvamento pendente"));return this.command(async()=>{await this.edit(edit);if(this.stopping)this.active=undefined;});}
  interrupted(){this.stopping=true;const id=this.active;this.active=undefined;return this.command(()=>this.edit(row=>({...row,takes:row.takes.map(t=>t.id===id ? {...t,state:"interrupted",accepted:false}:t)})));}
  accept(takeId:string){try{this.gate();}catch(e){return Promise.reject(e);}return this.command(()=>this.edit(row=>{const take=row.takes.find(t=>t.id===takeId);if(!take || !acceptable(row.plan,take))throw Error("Percurso incompleto; grave nova tomada");return {...row,selectedTake:takeId,takes:row.takes.map(t=>({...t,accepted:t.id===takeId ? true:t.accepted}))};}));}
  review(){try{this.gate();if(reviewIssues(this.draft).length)throw Error(reviewIssues(this.draft).join(" "));}catch(e){return Promise.reject(e);}return this.command(()=>this.edit(row=>({...row,screen:"review"})));}
  saveSensors(sensors:WalkingDraft["sensors"]){return this.command(async()=>{if(this.failed)throw Error("Salvamento pendente; tente salvar novamente");await this.edit(row=>({...row,sensors:structuredClone(sensors)}));});}
}
