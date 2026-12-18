import type { AudioEntry, Manifest } from './schema';
import { logicalAudioEntry } from './audio-playlists';
import { isScreenReaderText, isRecordedInterfaceTest } from './compatibility';

export const NARRATIVE_PHASES=['alternative_summary','journey_overview','departure_preparation','arrival_guidance','destination_entry','farewell'] as const;
export type NarrativePhase=typeof NARRATIVE_PHASES[number];
export interface NavigationText {
 id:string; revision:number; target_type:string; target_id:string; purpose:string;
 support_profile:'general'|'visual'|'mobility'|'circulation'; language:'pt-BR';
 text:string; text_hash:string; orientation_basis:string; review_status:'draft'|'in_review'|'approved';
 fact_check_status:'unverified'|'confirmed'|'not_applicable'|'conflicting';
 conditions:unknown[]; evidence_refs:unknown[]; source_refs:unknown[]; review_notes:unknown[];
 reviewed_by?:string; reviewed_at?:string; audio_id?:string|null;
}
export interface NavigationTexts {
 contract_version:'navigation-texts-v1';schema_version:1;entries:NavigationText[];
 bindings:{route_id:string;purpose:NarrativePhase;text_id:string}[];
}
type Dynamic=Record<string,unknown>&{[K in 'contract_version'|'schema_version'|'entries'|'bindings'|'id'|'text'|'revision'|'target_type'|'target_id'|'purpose'|'support_profile'|'language'|'text_hash'|'orientation_basis'|'review_status'|'fact_check_status'|'audio_id'|'route_id'|'text_id'|'reviewed_by'|'reviewed_at']?:unknown};
const obj=(v:unknown):v is Dynamic=>!!v&&typeof v==='object'&&!Array.isArray(v);
const text=(v:unknown):v is string=>typeof v==='string'&&!!v.trim();
export function navigationTextErrors(value:unknown,routes:{id:string;origin:string;destination:string}[],audio:AudioEntry[],pois:{id:string;source_id?:string}[],playlists?:unknown,options:{textOnly?:boolean}={}):string[]{
 if(value===undefined)return [];
 const errors:string[]=[];const fail=(m:string)=>errors.push('navigation_texts: '+m);
 if(!obj(value)||value.contract_version!=='navigation-texts-v1'||value.schema_version!==1||!Array.isArray(value.entries)||!Array.isArray(value.bindings))return ['navigation_texts: contrato inválido.'];
 const ids=new Set<string>();const records=new Map<string,Dynamic>();
 for(const e of value.entries){
  if(!obj(e)||!text(e.id)||!text(e.text)){fail('identidade/texto ausente.');continue;}
  if(ids.has(e.id))fail('ID duplicado.');ids.add(e.id);records.set(e.id,e);
  if(!Number.isSafeInteger(e.revision)||Number(e.revision)<1||!text(e.target_id)||!text(e.orientation_basis)||!['locality','unit','access','route','section','template'].includes(String(e.target_type)))fail('versão ou alvo inválido.');
  if(!text(e.text_hash)||!/^[a-f0-9]{64}$/.test(e.text_hash)||!['general','visual','mobility','circulation'].includes(String(e.support_profile))||e.language!=='pt-BR')fail('hash, perfil ou idioma inválido.');
  if(!['draft','in_review','approved'].includes(String(e.review_status))||!['unverified','confirmed','not_applicable','conflicting'].includes(String(e.fact_check_status)))fail('revisão inválida.');
  if(['conditions','evidence_refs','source_refs','review_notes'].some(k=>!Array.isArray(e[k])))fail('metadados de revisão ausentes.');
  if(e.audio_id!==undefined&&e.audio_id!==null){const a=typeof e.audio_id==='string'?logicalAudioEntry(audio,playlists,e.audio_id):undefined;if(!a||a.text!==e.text||a.text_hash!==e.text_hash)fail('áudio ausente ou diferente do texto.');}
 }
 const pairs=new Set<string>();
 for(const b of value.bindings){
  if(!obj(b)||!text(b.route_id)||!text(b.text_id)||!NARRATIVE_PHASES.includes(b.purpose as NarrativePhase)){fail('associação inválida.');continue;}
  const key=JSON.stringify([b.route_id,b.purpose]);if(pairs.has(key))fail('fase duplicada no trajeto.');pairs.add(key);
  const r=routes.find(r=>r.id===b.route_id),e=records.get(b.text_id);
  if(!r||!e){fail('referência inexistente.');continue;}
  if(e.review_status!=='approved'||!['confirmed','not_applicable'].includes(String(e.fact_check_status))||!text(e.reviewed_by)||!text(e.reviewed_at))fail('texto associado ainda não aprovado.');
  if(typeof e.text==='string'&&/\bXX\b|\bBloco X\b|\bN metros\b|\bmais de N\b/.test(e.text))fail('marcador não resolvido no texto associado.');
  if(!options.textOnly&&!text(e.audio_id))fail('texto associado exige gravação.');
  if(e.target_type==='template'||e.target_type==='route'&&e.target_id!==r.id)fail('texto não pertence ao trajeto.');
  if(e.target_type==='access'){const end=b.purpose==='departure_preparation'?r.origin:r.destination;const p=pois.find(p=>p.id===end);if(!p||e.target_id!==p.id&&e.target_id!==p.source_id)fail('texto de outro acesso.');}
  if(e.purpose!==b.purpose&&!(b.purpose==='destination_entry'&&e.purpose==='entry_guidance')&&!(b.purpose==='departure_preparation'&&e.purpose==='exit_guidance'))fail('finalidade incompatível.');
 }
 return errors;
}
export function navigationText(m:Manifest,routeId:string,phase:NarrativePhase):NavigationText|undefined{
 const c=m.navigation_texts;const b=c?.bindings.find(b=>b.route_id===routeId&&b.purpose===phase);
 return c?.entries.find(e=>e.id===b?.text_id&&e.review_status==='approved'&&['visual','general'].includes(e.support_profile));
}

/** Explicit text-only rehearsal, never permission for physical guidance. */
export function textInterfaceRehearsal(m:Manifest,routeId:string):boolean{
 return (isScreenReaderText(m)||isRecordedInterfaceTest(m))&&m.publication_status==='interface_test'&&m.routes.some(r=>r.id===routeId&&r.interface_test===true);
}

/** Display draft phases without creating operational bindings or inventing missing text.
 * Refuse ambiguous versions and conflicting facts. Validated import remains mandatory. */
export function rehearsalNavigationText(m:Manifest,routeId:string,phase:NarrativePhase):NavigationText|undefined{
 if(!textInterfaceRehearsal(m,routeId))return undefined;
 const entries=m.navigation_texts?.entries.filter(e=>e.target_type==='route'&&e.target_id===routeId&&e.purpose===phase&&e.language==='pt-BR'&&e.fact_check_status!=='conflicting'&&e.text.trim())??[];
 const visual=entries.filter(e=>e.support_profile==='visual');
 const candidates=visual.length?visual:entries.filter(e=>e.support_profile==='general');
 return candidates.length===1?candidates[0]:undefined;
}

