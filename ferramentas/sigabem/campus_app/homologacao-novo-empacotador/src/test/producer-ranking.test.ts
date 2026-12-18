import {describe,it,expect} from 'vitest';
import {syntheticManifest} from './navigation-fixture';
import {validateManifest} from '../lib/package/schema';
import {producerRankingErrors,producerRankIndex} from '../lib/package/producer-ranking';
import {evaluateRouteChoices,recommendCompatibleRoutes,DEFAULT_ROUTE_PREFERENCES} from '../lib/route-preferences';
import {parsePackageFile} from '../lib/package/importer';
import {resume,startSession} from '../lib/navigation';

function fixture(){
 const m=syntheticManifest();m.routes=m.routes.slice(0,2);
 m.audio=[{id:'a1',path:'audio/synthetic.wav',text_hash:'0'.repeat(64),sha256:'0'.repeat(64)}];
 m.compatibility={app_id:'sigabem',min_app_version:'0.20.0',required_features:['producer-route-ranking-v1']};
 m.routes.forEach((r,i)=>{r.distance_m=i===0?120:40;r.segment_ids=['e'+i]});
 m.segments=[0,1].map(i=>({id:'e'+i,piso_tatil:true,escada:false,rampa:false,vehicle_crossing:false,vehicle_shared_circulation:false}));
 m.producer_route_ranking={contract_version:'producer-route-ranking-v1',schema_version:1,candidate_sha256:'a'.repeat(64),configuration_sha256:'b'.repeat(64),entries:m.routes.map((r,i)=>({route_id:r.id,pair_id:'A-to-B-context',rank:i+1,equivalent_m:i===0?140:180,recommended:i===0}))};
 return m;
}
describe('producer ranking preserves imported decisions and user choices',()=>{
 it('keeps the longer producer recommendation instead of choosing shorter real distance',()=>{
  const m=fixture();expect(validateManifest(m).ok).toBe(true);
  const rows=evaluateRouteChoices(m,m.routes,DEFAULT_ROUTE_PREFERENCES).compatible;
  expect(rows[0]!.route.distance_m).toBe(120);expect(recommendCompatibleRoutes(rows,DEFAULT_ROUTE_PREFERENCES)?.reason).toBe('Este trajeto atende às suas preferências e é recomendado pelo mapa.');
 });
 it('honors explicit shortest-distance priority',()=>{
  const m=fixture(),prefs={...DEFAULT_ROUTE_PREFERENCES,distance:'shortest_distance' as const};
  const rows=evaluateRouteChoices(m,m.routes,prefs).compatible;expect(rows[0]!.route.distance_m).toBe(40);
  expect(recommendCompatibleRoutes(rows,prefs)?.reason).not.toContain('não fornece pontuações');
 });
 it('filters the producer recommendation when it violates a hard requirement',()=>{
  const m=fixture();m.segments[0]!['escada']=true;
  const prefs={...DEFAULT_ROUTE_PREFERENCES,conditions:{...DEFAULT_ROUTE_PREFERENCES.conditions,stairs_or_steps:'must_avoid' as const}};
  const result=evaluateRouteChoices(m,m.routes,prefs);expect(result.compatible.map(e=>e.route.id)).toEqual([m.routes[1]!.id]);expect(result.incompatible[0]!.producerRank?.rank).toBe(1);
 });
 it('honors soft avoidance before producer order',()=>{
  const m=fixture();m.segments[0]!['rampa']=true;
  const prefs={...DEFAULT_ROUTE_PREFERENCES,conditions:{...DEFAULT_ROUTE_PREFERENCES.conditions,ramps:'prefer_avoid' as const}};
  expect(evaluateRouteChoices(m,m.routes,prefs).compatible[0]!.route.id).toBe(m.routes[1]!.id);
 });
 it('keeps legacy ordering when the extension is absent',()=>{
  const m=fixture();delete m.producer_route_ranking;m.compatibility!.required_features=[];
  expect(evaluateRouteChoices(m,m.routes,DEFAULT_ROUTE_PREFERENCES).compatible[0]!.route.distance_m).toBe(40);
 });
 it('does not compare ranks across independent native pair contexts',()=>{
  const m=fixture();const second=m.producer_route_ranking!.entries[1]!;second.pair_id='another-context';second.rank=1;second.recommended=true;
  expect(validateManifest(m).ok).toBe(true);expect(evaluateRouteChoices(m,m.routes,DEFAULT_ROUTE_PREFERENCES).compatible[0]!.route.distance_m).toBe(40);
 });
 it('rejects missing coverage, duplicates, gaps and multiple recommendations',()=>{
  for(const mutate of [(m:ReturnType<typeof fixture>)=>m.producer_route_ranking!.entries.pop(),(m:ReturnType<typeof fixture>)=>m.producer_route_ranking!.entries.push({...m.producer_route_ranking!.entries[0]!}),(m:ReturnType<typeof fixture>)=>m.producer_route_ranking!.entries[1]!.rank=3,(m:ReturnType<typeof fixture>)=>m.producer_route_ranking!.entries[1]!.recommended=true]){
   const m=fixture();mutate(m);expect(validateManifest(m).ok).toBe(false);expect(producerRankIndex(m).size).toBe(0);
  }
 });
 it('rejects unknown routes, negative costs and bad provenance',()=>{
  for(const mutate of [(m:ReturnType<typeof fixture>)=>m.producer_route_ranking!.entries[0]!.route_id='missing',(m:ReturnType<typeof fixture>)=>m.producer_route_ranking!.entries[0]!.equivalent_m=-1,(m:ReturnType<typeof fixture>)=>m.producer_route_ranking!.candidate_sha256='invalid']){
   const m=fixture();mutate(m);expect(validateManifest(m).ok).toBe(false);
  }
 });
 it('rejects a pair mixing different endpoints',()=>{
  const m=fixture();m.routes[1]!.destination='C';expect(validateManifest(m).ok).toBe(false);
 });
 it('requires both data and versioned capability',()=>{
  const m=fixture();m.compatibility!.min_app_version='0.19.0';expect(validateManifest(m).ok).toBe(false);
  m.compatibility!.min_app_version='0.20.0';m.compatibility!.required_features=[];expect(validateManifest(m).ok).toBe(false);
  m.compatibility!.required_features=['producer-route-ranking-v1'];delete m.producer_route_ranking;expect(validateManifest(m).ok).toBe(false);
 });
 it('validates at real import and preserves a pinned session when ranking becomes invalid',async()=>{
  const m=fixture();const parsed=await parsePackageFile('synthetic-ranking.json',new TextEncoder().encode(JSON.stringify(m)));
  expect(parsed.manifest.producer_route_ranking).toEqual(m.producer_route_ranking);
  const session=startSession(m,m.routes[0]!.id);m.producer_route_ranking!.entries[0]!.rank=9;
  expect(resume(session,m).ok).toBe(false);expect(session.confirmedIndex).toBe(-1);
  await expect(parsePackageFile('bad.json',new TextEncoder().encode(JSON.stringify(m)))).rejects.toThrow(/producer_route_ranking/);
 });
 it('treats malformed capabilities as invalid instead of throwing in the pure validator',()=>{
  expect(producerRankingErrors(fixture().producer_route_ranking,fixture().routes,{required_features:{}} as never).length).toBeGreaterThan(0);
 });
});
