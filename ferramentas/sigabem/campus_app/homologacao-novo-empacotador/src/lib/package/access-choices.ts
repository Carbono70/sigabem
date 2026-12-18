/** Journey-scoped access ordering; never a physical-accessibility certificate. */
import {compareAppVersions} from './compatibility';
import {accessChoices, localityErrors, journeyLocalitiesAllowed, type JourneyLocalities} from './localities';
import {producerRankingErrors} from './producer-ranking';
import type {Manifest} from './schema';
export const ACCESS_CHOICES_FEATURE='producer-access-choices-v1';
export interface AccessCombination {pair_id:string;origin_id:string;destination_id:string;recommended_route_id:string;rank:number}
export interface AccessChoiceGroup {origin_locality_id:string;destination_locality_id:string;combinations:AccessCombination[]}
export interface ProducerAccessChoices {
 contract_version:typeof ACCESS_CHOICES_FEATURE;schema_version:1;candidate_sha256:string;configuration_sha256:string;
 policy:'offer_relevant_alternatives'|'best_ranked_access';groups:AccessChoiceGroup[];
}
const object=(v:unknown):v is Record<string,unknown>=>!!v&&typeof v==='object'&&!Array.isArray(v);
const text=(v:unknown):v is string=>typeof v==='string'&&!!v.trim();
const sha=(v:unknown)=>typeof v==='string'&&/^[a-f0-9]{64}$/.test(v);
/** Accept only complete comparisons bound to native locality services and per-pair route ranking. */
export function accessChoiceErrors(m:Manifest):string[]{
 const raw:unknown=m.producer_access_choices;
 const declared=Array.isArray(m.compatibility?.required_features)&&m.compatibility.required_features.includes(ACCESS_CHOICES_FEATURE);
 const fail=(s:string)=>['producer_access_choices: '+s];
 if(raw===undefined)return declared?fail('recurso declarado sem dados.'):[];
 const version=compareAppVersions(m.compatibility?.min_app_version??'','0.21.0');
 if(!declared||version===null||version<0)return fail('exige capacidade declarada e aplicativo >= 0.21.0.');
 if(!object(raw)||raw['contract_version']!==ACCESS_CHOICES_FEATURE||raw['schema_version']!==1||!sha(raw['candidate_sha256'])||!sha(raw['configuration_sha256'])||!['offer_relevant_alternatives','best_ranked_access'].includes(String(raw['policy']))||!Array.isArray(raw['groups'])||!raw['groups'].length)return fail('contrato, política ou procedência inválidos.');
 const ranking=m.producer_route_ranking;
 if(!Array.isArray(m.routes)||m.routes.some(r=>!object(r))||!Array.isArray(m.pois)||m.pois.some(p=>!object(p))||!m.locality_navigation||localityErrors(m.locality_navigation,m.pois).length||!ranking||producerRankingErrors(ranking,m.routes,m.compatibility).length||ranking.candidate_sha256!==raw['candidate_sha256']||ranking.configuration_sha256!==raw['configuration_sha256'])return fail('exige localidades e ranking válidos das mesmas fontes.');
 const routeIndex=new Map(m.routes.map(r=>[r.id,r]));
 const rankIndex=new Map(ranking.entries.map(e=>[e.route_id,e]));
 const seenGroups=new Set<string>(),seenPairs=new Set<string>();
 for(const group of raw['groups']){
  if(!object(group)||!text(group['origin_locality_id'])||!text(group['destination_locality_id'])||group['origin_locality_id']===group['destination_locality_id']||!Array.isArray(group['combinations'])||!group['combinations'].length)return fail('grupo de localidades inválido.');
  const key=JSON.stringify([group['origin_locality_id'],group['destination_locality_id']]);
  if(seenGroups.has(key))return fail('grupo duplicado.');seenGroups.add(key);
  const origins=accessChoices(m,group['origin_locality_id'],false).filter(a=>a.enabled);
  const destinations=accessChoices(m,group['destination_locality_id'],true).filter(a=>a.enabled);
  const expected=new Set(origins.flatMap(a=>destinations.map(b=>JSON.stringify([a.poi_id,b.poi_id]))));
  if(!expected.size||expected.size!==group['combinations'].length)return fail('comparação incompleta das portas nativas habilitadas.');
  for(const [index,row] of group['combinations'].entries()){
   if(!object(row)||!text(row['pair_id'])||!text(row['recommended_route_id'])||!text(row['origin_id'])||!text(row['destination_id'])||row['rank']!==index+1)return fail('combinação ou ordem inválida.');
   const route=routeIndex.get(row['recommended_route_id']),rank=rankIndex.get(row['recommended_route_id']);
   if(!expected.delete(JSON.stringify([row['origin_id'],row['destination_id']]))||seenPairs.has(row['pair_id'])||!route||!rank||!rank.recommended||rank.pair_id!==row['pair_id']||route.origin!==row['origin_id']||route.destination!==row['destination_id'])return fail('porta, trajeto ou ranking incoerentes.');
   seenPairs.add(row['pair_id']);
  }
 }
 if(ranking.entries.some(e=>!seenPairs.has(e.pair_id)))return fail('há pares distribuídos sem contexto de comparação.');
 return [];
}
/** Invalid extensions never fall back to a global or unrelated locality recommendation. */
export function accessChoiceGroup(m:Manifest,places:JourneyLocalities):AccessChoiceGroup|undefined{
 if(accessChoiceErrors(m).length)return undefined;
 return m.producer_access_choices?.groups.find(g=>g.origin_locality_id===places.originLocality&&g.destination_locality_id===places.destinationLocality);
}
export function contextualCombinations(m:Manifest,places:JourneyLocalities):AccessCombination[]{
 return (accessChoiceGroup(m,places)?.combinations??[]).filter(row=>journeyLocalitiesAllowed(m,row.origin_id,row.destination_id,places));
}
