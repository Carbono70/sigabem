/** Structural validation of future preparation coverage; explicit start declaration never confirms a checkpoint. */
import type { Manifest } from './schema';
import {compareAppVersions} from './compatibility';
export const DEPARTURE_COVERAGE_FEATURE='departure-preparation-coverage-v1';
export const DEPARTURE_COVERAGE_MIN_VERSION='0.22.0';
export interface DepartureCoverageEntry {
 id:string;route_id:string;navigation_text_id:string;navigation_text_hash:string;
 source_text_id:string;source_text_revision:number;source_text_hash:string;source_binding_sha256:string;
 covered_action_ids:string[];covered_oriented_segments:{segment_id:string;direction:'forward'|'reverse'}[];
 convergence_node_id:string;incoming_oriented_segment:{segment_id:string;direction:'forward'|'reverse'};first_instruction_id:string;
}
export interface DepartureCoverage {contract_version:typeof DEPARTURE_COVERAGE_FEATURE;schema_version:1;entries:DepartureCoverageEntry[]}
const obj=(v:unknown):v is Record<string,any>=>!!v&&typeof v==='object'&&!Array.isArray(v);
const text=(v:unknown):v is string=>typeof v==='string'&&!!v.trim();
const sha=(v:unknown)=>typeof v==='string'&&/^[a-f0-9]{64}$/.test(v);
const step=(v:any)=>obj(v)&&text(v.segment_id)&&['forward','reverse'].includes(v.direction);
const same=(a:any,b:any)=>step(a)&&step(b)&&a.segment_id===b.segment_id&&a.direction===b.direction;
export function departureCoverageErrors(m:Pick<Manifest,'compatibility'|'routes'|'instructions'|'segments'|'navigation_texts'>&{departure_preparation_coverage?:unknown}):string[]{
 const value=m.departure_preparation_coverage,declared=Array.isArray(m.compatibility?.required_features)&&m.compatibility.required_features.includes(DEPARTURE_COVERAGE_FEATURE);
 if(value===undefined)return declared?['departure_preparation_coverage: recurso declarado sem dados.']:[];
 const errors:string[]=[];const fail=(s:string)=>errors.push('departure_preparation_coverage: '+s);
 const version=compareAppVersions(m.compatibility?.min_app_version??'',DEPARTURE_COVERAGE_MIN_VERSION);
 if(!declared||version===null||version<0)fail('exige capacidade explícita e aplicativo >= 0.22.0.');
 if(!obj(value)||value.contract_version!==DEPARTURE_COVERAGE_FEATURE||value.schema_version!==1||!Array.isArray(value.entries)||!value.entries.length){fail('contrato inválido.');return errors;}
 if([m.routes,m.instructions,m.segments].some(rows=>!Array.isArray(rows)||rows.some(row=>!obj(row)))){fail('coleções inválidas.');return errors;}
 if(value.entries.length>m.routes.length){fail('excesso de vinculações.');return errors;}
 const texts=Array.isArray(m.navigation_texts?.entries)?m.navigation_texts.entries.filter(obj):[];
 const phaseBindings=Array.isArray(m.navigation_texts?.bindings)?m.navigation_texts.bindings.filter(obj):[];
 const ids=new Set<string>(),routes=new Set<string>();
 for(const e of value.entries){
  if(!obj(e)||!text(e.id)||!text(e.route_id)){fail('identidade ausente.');continue;}
  if(ids.has(e.id)||routes.has(e.route_id))fail('ID ou trajeto repetido.');ids.add(e.id);routes.add(e.route_id);
  if(!text(e.source_text_id)||!Number.isSafeInteger(e.source_text_revision)||e.source_text_revision<1||!sha(e.source_text_hash)||!sha(e.source_binding_sha256)||!sha(e.navigation_text_hash))fail('procedência inválida.');
  const r=m.routes.find(r=>r.id===e.route_id),instruction=m.instructions.find(i=>i.id===e.first_instruction_id);
  if(!r||!instruction||!Array.isArray(r.instruction_ids)||r.instruction_ids[0]!==e.first_instruction_id){fail('trajeto ou primeira instrução incompatível.');continue;}
  const path=r.oriented_path,covered=e.covered_oriented_segments,actions=e.covered_action_ids;
  if(!Array.isArray(path)||!Array.isArray(covered)||!covered.length||covered.length>=path.length||!covered.every((s:any,i:number)=>same(s,path[i]))){fail('cobertura não é um prefixo orientado do trajeto.');continue;}
  if(!Array.isArray(actions)||!actions.length||actions.some(a=>!text(a))||new Set(actions).size!==actions.length){fail('ações cobertas inválidas.');continue;}
  for(const iid of r.instruction_ids){const i=m.instructions.find(i=>i.id===iid);if(Array.isArray(i?.source_action_ids)&&i.source_action_ids.some(a=>actions.includes(a)))fail('deslocamento da preparação repetido nas instruções.');}
  let end:string|undefined;
  for(const s of covered){const segment=m.segments.find(g=>g.id===s.segment_id);const start=segment?.[s.direction==='forward'?'nodeA':'nodeB'],next=segment?.[s.direction==='forward'?'nodeB':'nodeA'];
   if(!text(start)||!text(next)||end!==undefined&&start!==end)fail('prefixo sem conexão nativa.');end=typeof next==='string'?next:undefined;
  }
  if(!text(e.convergence_node_id)||end!==e.convergence_node_id||!same(e.incoming_oriented_segment,covered.at(-1)))fail('nó ou sentido de convergência divergente.');
  const t=texts.find(t=>t.id===e.navigation_text_id);
  if(!t||t.target_type!=='route'||t.target_id!==r.id||t.purpose!=='departure_preparation'||t.text_hash!==e.navigation_text_hash)fail('texto agregado de preparação incompatível.');
  if(!phaseBindings.some(b=>b.route_id===r.id&&b.purpose==='departure_preparation'&&b.text_id===e.navigation_text_id))fail('preparação ainda não associada ao trajeto.');
 }
 return errors;
}

export interface DeparturePreparationDeclaration {
 coverage_id:string;navigation_text_id:string;navigation_text_hash:string;source_binding_sha256:string;
 convergence_node_id:string;incoming_oriented_segment:{segment_id:string;direction:'forward'|'reverse'};
 first_instruction_id:string;declared_at_start:true;
}
export function departureCoverage(m:{departure_preparation_coverage?:DepartureCoverage},routeId:string):DepartureCoverageEntry|undefined{
 return m.departure_preparation_coverage?.entries.find(e=>e.route_id===routeId);
}
export function departureDeclaration(entry:DepartureCoverageEntry):DeparturePreparationDeclaration{
 return {coverage_id:entry.id,navigation_text_id:entry.navigation_text_id,navigation_text_hash:entry.navigation_text_hash,
 source_binding_sha256:entry.source_binding_sha256,convergence_node_id:entry.convergence_node_id,
 incoming_oriented_segment:{...entry.incoming_oriented_segment},first_instruction_id:entry.first_instruction_id,declared_at_start:true};
}
export function departureSessionMatches(m:{departure_preparation_coverage?:DepartureCoverage},routeId:string,session:{departurePreparation?:unknown}):boolean{
 const entry=departureCoverage(m,routeId);
 if(!entry)return session.departurePreparation===undefined;
 const actual=session.departurePreparation,expected=departureDeclaration(entry);
 if(!obj(actual)||Object.keys(actual).length!==Object.keys(expected).length)return false;
 return Object.entries(expected).every(([key,value])=>key==='incoming_oriented_segment'
  ? obj(actual[key])&&Object.keys(actual[key]).length===2&&actual[key].segment_id===entry.incoming_oriented_segment.segment_id&&actual[key].direction===entry.incoming_oriented_segment.direction
  : actual[key]===value);
}
