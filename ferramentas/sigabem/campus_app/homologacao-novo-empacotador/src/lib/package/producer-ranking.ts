/** Imported ordering is evidence from the producer, never a safety approval. */
import { compareAppVersions, type Compatibility } from './compatibility';
import type { Route } from './schema';

export const PRODUCER_RANKING_FEATURE = 'producer-route-ranking-v1';
export interface ProducerRank {
 route_id:string; pair_id:string; rank:number; equivalent_m:number; recommended:boolean;
}
export interface ProducerRanking {
 contract_version:typeof PRODUCER_RANKING_FEATURE; schema_version:1;
 candidate_sha256:string; configuration_sha256:string; entries:ProducerRank[];
}
const obj=(v:unknown):v is Record<string,unknown>=>!!v&&typeof v==='object'&&!Array.isArray(v);
const text=(v:unknown):v is string=>typeof v==='string'&&!!v.trim();
const sha=(v:unknown)=>typeof v==='string'&&/^[a-f0-9]{64}$/.test(v);
export function producerRankingErrors(raw:unknown,routes:Route[],compatibility?:Compatibility):string[]{
 const declared=Array.isArray(compatibility?.required_features)&&compatibility.required_features.includes(PRODUCER_RANKING_FEATURE);
 if(raw===undefined)return declared?['producer_route_ranking: recurso declarado sem dados.']:[];
 const fail=(s:string)=>['producer_route_ranking: '+s];
 const version=compareAppVersions(compatibility?.min_app_version??'','0.20.0');
 if(!declared||version===null||version<0)return fail('exige capacidade declarada e aplicativo >= 0.20.0.');
 if(!obj(raw)||raw['contract_version']!==PRODUCER_RANKING_FEATURE||raw['schema_version']!==1||!sha(raw['candidate_sha256'])||!sha(raw['configuration_sha256'])||!Array.isArray(raw['entries']))return fail('contrato ou procedência inválidos.');
 const routesById=new Map(routes.map(r=>[r.id,r]));
 const groups=new Map<string,ProducerRank[]>(),seen=new Set<string>();
 for(const entry of raw['entries']){
  if(!obj(entry)||!text(entry['route_id'])||!text(entry['pair_id'])||!Number.isSafeInteger(entry['rank'])||Number(entry['rank'])<1||typeof entry['equivalent_m']!=='number'||!Number.isFinite(entry['equivalent_m'])||entry['equivalent_m']<0||typeof entry['recommended']!=='boolean')return fail('posição, custo ou identidade inválidos.');
  if(!routesById.has(entry['route_id'])||seen.has(entry['route_id']))return fail('trajeto inexistente ou duplicado.');
  seen.add(entry['route_id']);const group=groups.get(entry['pair_id'])||[];group.push(entry as unknown as ProducerRank);groups.set(entry['pair_id'],group);
 }
 if(seen.size!==routes.length)return fail('deve cobrir exatamente os trajetos distribuídos.');
 for(const entries of groups.values()){
  const ordered=[...entries].sort((a,b)=>a.rank-b.rank),first=routesById.get(ordered[0]!.route_id)!;
  if(ordered.some((e,i)=>e.rank!==i+1||e.recommended!==(i===0)))return fail('cada par exige posições contíguas e recomendado em primeiro.');
  if(ordered.some(e=>{const r=routesById.get(e.route_id)!;return r.origin!==first.origin||r.destination!==first.destination}))return fail('um par não pode misturar origens/destinos.');
 }
 return [];
}
export function producerRankIndex(m:{producer_route_ranking?:ProducerRanking;routes:Route[];compatibility?:Compatibility}):Map<string,ProducerRank>{
 return m.producer_route_ranking&&producerRankingErrors(m.producer_route_ranking,m.routes,m.compatibility).length===0
  ?new Map(m.producer_route_ranking.entries.map(e=>[e.route_id,e])):new Map();
}
