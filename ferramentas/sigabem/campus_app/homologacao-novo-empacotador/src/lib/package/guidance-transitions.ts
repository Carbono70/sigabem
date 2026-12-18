import { isScreenReaderText } from "./compatibility";
import type {Manifest} from './schema';
import { hasLogicalAudio } from './audio-playlists';
export interface GuidanceTransition {
 approval_scope?:unknown;
 event_type:'leave_tactile'|'resume_tactile'|'before_vehicle_zone';
 id:string;route_id:string;section_id:string;at_instruction_id:string;instruction_id:string;
 anchor:{segment_id:string;fraction:number;direction:'forward'|'reverse';segment_revision:number;segment_sha256:string};
 from_method:'tactile_follow'|'metric_guidance';to_method:'tactile_follow'|'metric_guidance';
 distance:{meters:number;method:'map_geometry'|'field_measurement';source:string;uncertainty_m:number};
 reference_kind:'operational_point'|'physical_landmark'|'tactile_physical';
 landmark:string;surface:string;vehicle_risk:'unknown'|'present'|'absent';evidence_refs:unknown[];
 review_status:'draft'|'reviewed'|'rejected';fact_check_status:'unverified'|'verified';reviewed_by:string|null;reviewed_at:string|null;
 manual_confirmation_required:true;connection_review_status:'pending'|'confirmed';physical_passage_confirmed:boolean;
}
export interface GuidanceTransitions {contract_version:'guidance-transitions-v1';schema_version:1;source_revision:number|string;source_sha256:string;entries:GuidanceTransition[]}
const obj=(v:unknown):v is Record<string,any>=>!!v&&typeof v==='object'&&!Array.isArray(v);
const text=(v:unknown):v is string=>typeof v==='string'&&!!v.trim();
const sha=(v:unknown):v is string=>typeof v==='string'&&/^[a-f0-9]{64}$/.test(v);
const finite=(v:unknown):v is number=>typeof v==='number'&&Number.isFinite(v);
export function canonicalSegment(value:unknown):string {
 const ordered=(v:any):any=>Array.isArray(v)?v.map(ordered):obj(v)?Object.fromEntries(Object.keys(v).sort().map(k=>[k,ordered(v[k])])):v;
 return JSON.stringify(ordered(value));
}
export function transitionOperational(e:GuidanceTransition):boolean {
 return (!('approval_scope' in e)||e.approval_scope==='physical_guidance')&&e.review_status==='reviewed'&&e.fact_check_status==='verified'&&e.connection_review_status==='confirmed'&&e.physical_passage_confirmed===true;
}
export function transitionErrors(raw:unknown,m:Manifest):string[]{
 if(raw===undefined)return [];
 if([m.routes,m.sections,m.instructions,m.segments,m.audio].some(a=>!Array.isArray(a)||a.some(v=>!obj(v))))return ['guidance_transitions: coleções de referência inválidas.'];
 const errors:string[]=[],fail=(s:string)=>errors.push('guidance_transitions: '+s);
 if(!obj(raw)||raw['contract_version']!=='guidance-transitions-v1'||raw['schema_version']!==1||!Array.isArray(raw['entries']))return ['guidance_transitions: contrato inválido.'];
 if(raw['source_revision']!==m.source_revision||!sha(raw['source_sha256'])||!obj(m['source_info'])||m['source_info']['sha256']!==raw['source_sha256'])fail('fonte/revisão divergente.');
 const ids=new Set<string>();
 for(const e of raw['entries']){
  if(!obj(e)||!text(e['id'])){fail('evento sem identidade.');continue;}
  if(ids.has(e['id']))fail('evento duplicado.');ids.add(e['id']);
  if(!['draft','reviewed','rejected'].includes(e['review_status'])){fail('estado de revisão inválido.');continue;}
  if(e['review_status']!=='reviewed'){
   if(e['route_id']!==undefined&&!m.routes.some(r=>r.id===e['route_id']))fail('trajeto de rascunho inexistente.');
   continue; // Draft/rejected is inert: never infer missing fields or expose operational guidance.
  }
  const r=m.routes.find(r=>r.id===e['route_id']),s=m.sections.find(s=>s.id===e['section_id']),i=m.instructions.find(i=>i.id===e['instruction_id']);
  if(!r||!s||!i||e['at_instruction_id']!==e['instruction_id']||!r.section_ids.includes(s.id)||!s.instruction_ids.includes(i.id)||!r.instruction_ids.includes(i.id))fail('vínculo de trajeto/trecho/instrução inválido.');
  const a=e['anchor'];
  if(!obj(a)||!text(a['segment_id'])||!finite(a['fraction'])||a['fraction']<0||a['fraction']>1||!['forward','reverse'].includes(a['direction'])||!Number.isSafeInteger(a['segment_revision'])||a['segment_revision']<1||!sha(a['segment_sha256']))fail('ancoragem inválida.');
  else {
   if(a['fraction']!==(a['direction']==='forward'?0:1))fail('evento operacional interior exige divisão rastreável e nova instrução; somente consulta.');
   const segment=m.segments.find(s=>s.id===a['segment_id']);
   if(e['to_method']==='tactile_follow'&&(segment?.['piso_tatil']!==true||segment?.['tatil_interrupcoes']!==false)||e['to_method']==='metric_guidance'&&segment?.['piso_tatil']!==false)fail('método de orientação não corresponde à condição tátil explícita do segmento.');
   if(!m.segments.some(s=>s.id===a['segment_id'])||!r?.segment_ids.includes(a['segment_id'])||i?.segment_id!==a['segment_id']||!obj(m['segment_revisions'])||m['segment_revisions'][a['segment_id']]!==a['segment_revision'])fail('segmento/revisão da ancoragem inválido.');
   const path=r?.['oriented_path'];
   if(!Array.isArray(path)||!path.some(p=>{
    if(!obj(p))return false;
    // Explicit adapters for the producer's existing {id,forward} and typed {segment_id,direction} forms.
    const id=p['id']??p['segment_id'];
    if(p['id']!==undefined&&p['segment_id']!==undefined&&p['id']!==p['segment_id'])return false;
    const direction=typeof p['forward']==='boolean'?(p['forward']?'forward':'reverse'):p['direction'];
    return id===a['segment_id']&&direction===a['direction']&&(p['direction']===undefined||p['direction']===direction);
   }))fail('sentido sem correspondência no trajeto orientado.');
   const provenance=obj(m['segment_provenance'])?m['segment_provenance'][a['segment_id']]:undefined;
   if(!obj(provenance)||provenance['revision']!==a['segment_revision']||provenance['sha256']!==a['segment_sha256']||!text(provenance['canonical_json']))fail('procedência do segmento ausente ou divergente.');
   else {try{if(canonicalSegment(JSON.parse(provenance['canonical_json']))!==canonicalSegment(m.segments.find(s=>s.id===a['segment_id'])))fail('registro do segmento alterado após revisão.');}catch{fail('registro canônico inválido.');}}
  }
  for(const k of ['from_method','to_method'])if(!['tactile_follow','metric_guidance'].includes(e[k]))fail('método desconhecido.');
  const d=e['distance'];
  if(!obj(d)||!finite(d['meters'])||d['meters']<=0||!['map_geometry','field_measurement'].includes(d['method'])||!text(d['source'])||!finite(d['uncertainty_m'])||d['uncertainty_m']<0)fail('métrica sem valor/fonte/incerteza válida.');
  if(!['operational_point','physical_landmark','tactile_physical'].includes(e['reference_kind'])||!text(e['landmark'])||!text(e['surface'])||['unknown','não informado','não informada'].includes(String(e['surface']).toLowerCase())||!['unknown','present','absent'].includes(e['vehicle_risk'])||!Array.isArray(e['evidence_refs'])||!e['evidence_refs'].length)fail('marco/superfície/riscos/evidências ausentes.');
  if(!['leave_tactile','resume_tactile','before_vehicle_zone'].includes(e['event_type']))fail('tipo de evento inválido.');
  if(e['event_type']==='leave_tactile'&&(e['from_method']!=='tactile_follow'||e['to_method']!=='metric_guidance')||e['event_type']==='resume_tactile'&&(e['from_method']!=='metric_guidance'||e['to_method']!=='tactile_follow')||e['event_type']==='before_vehicle_zone'&&(e['vehicle_risk']!=='present'||e['to_method']!=='metric_guidance'))fail('tipo de evento e métodos/risco incoerentes.');
  if(!['draft','reviewed','rejected'].includes(e['review_status'])||!['unverified','verified'].includes(e['fact_check_status'])||!['pending','confirmed'].includes(e['connection_review_status'])||typeof e['physical_passage_confirmed']!=='boolean'||e['manual_confirmation_required']!==true)fail('revisão/confirmação inválida.');
  if(e['review_status']==='reviewed'&&(!transitionOperational(e as GuidanceTransition)||!text(e['reviewed_by'])||!text(e['reviewed_at'])||!/^\d{4}-\d\d-\d\dT.*(?:Z|[+-]\d\d:\d\d)$/.test(e['reviewed_at'])||!Number.isFinite(Date.parse(e['reviewed_at']))))fail('evento revisado sem confirmação física/editorial completa.');
  if(e['reviewed_by']!==null&&!text(e['reviewed_by'])||e['reviewed_at']!==null&&!text(e['reviewed_at']))fail('autoria/data deve ser texto ou null.');
  if(e['vehicle_risk']==='present'&&e['to_method']!=='metric_guidance')fail('zona de veículos exige orientação métrica e aviso prévio.');
  if(transitionOperational(e as GuidanceTransition)&&(!i || !isScreenReaderText(m)&&(!i.audio_id||!hasLogicalAudio(m,i.audio_id))))fail('evento operacional exige instrução/áudio existentes.');
 }
 return errors;
}
export function routeTransitions(m:Manifest,routeId:string){return m.guidance_transitions?.entries.filter(e=>e.route_id===routeId)??[];}
export function pendingTransitions(m:Manifest,routeId:string,indices:number[],confirmed:string[]=[]):GuidanceTransition[]{
 const r=m.routes.find(r=>r.id===routeId);
 return routeTransitions(m,routeId).filter(e=>transitionOperational(e)&&indices.includes(r?.instruction_ids.indexOf(e.instruction_id)??-1)&&!confirmed.includes(e.id)).sort((a,b)=>(r?.instruction_ids.indexOf(a.instruction_id)??0)-(r?.instruction_ids.indexOf(b.instruction_id)??0));
}
export async function transitionIntegrityErrors(m:Manifest):Promise<string[]>{
 const errors:string[]=[],ids=new Set(routeTransitionsAll(m).filter(transitionOperational).map(e=>e.anchor.segment_id));
 for(const id of ids){
  const p=obj(m['segment_provenance'])?m['segment_provenance'][id]:undefined;
  if(!obj(p)||!text(p['canonical_json'])){errors.push('Procedência de transição ausente: '+id);continue;}
  const bytes=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(p['canonical_json']));
  const hash=Array.from(new Uint8Array(bytes),b=>b.toString(16).padStart(2,'0')).join('');
  if(hash!==p['sha256'])errors.push('Hash do segmento de transição divergente: '+id);
 }
 return errors;
}
function routeTransitionsAll(m:Manifest){return m.guidance_transitions?.entries??[];}
/** Pause a section's per-instruction presentation at the next operational event. */
export function transitionWindow(m:Manifest,routeId:string,indices:number[],confirmed:string[]=[]){
 const route=m.routes.find(r=>r.id===routeId),events=routeTransitions(m,routeId).filter(transitionOperational);
 const event=pendingTransitions(m,routeId,indices,confirmed)[0];
 const already=events.filter(e=>confirmed.includes(e.id)).map(e=>route?.instruction_ids.indexOf(e.instruction_id)??-1).filter(i=>indices.includes(i));
 const floor=already.length?Math.max(...already):Math.min(...indices)-1;
 return {event,indices:indices.filter(i=>i>floor&&(!event||i<=(route?.instruction_ids.indexOf(event.instruction_id)??-1))),hasEvents:events.some(e=>indices.includes(route?.instruction_ids.indexOf(e.instruction_id)??-1))};
}

