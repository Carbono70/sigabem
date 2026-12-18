import {describe,it,expect} from 'vitest';
import {zipSync,strToU8} from 'fflate';
import {departureManifest,silentTestWav} from './departure-runtime-fixture';
import {validateManifest} from '../lib/package/schema';
import {parsePackageFile,createMemoryStore,importPackage} from '../lib/package/importer';
import {departureCoverage,departureSessionMatches} from '../lib/package/departure-coverage';
import {startSession,resume,pause,getRouteSteps,getRouteGroups,confirmNext,consultNext} from '../lib/navigation';
import {migrateSession} from '../lib/prototype';
function bytes(m:any){return zipSync({'manifest.json':strToU8(JSON.stringify(m)),'audio/preparation.wav':silentTestWav()})}
describe('explicit preparation endpoint declaration and pinned session reopening',()=>{
 it('imports the exact ZIP with verified preparation recording and starts only after a declaration',async()=>{
  const m=await departureManifest();expect(validateManifest(m)).toMatchObject({ok:true});
  const p=await parsePackageFile('synthetic.zip',bytes(m));expect(p.manifest.departure_preparation_coverage).toEqual(m.departure_preparation_coverage);
  expect(()=>startSession(p.manifest,'grouped')).toThrow(/ponto indicado/);
  const s=startSession(p.manifest,'grouped',null,'guidance','detalhado',{},true);
  expect(s.confirmedIndex).toBe(-1);expect(s.consultIndex).toBe(0);expect(s.arrived).toBe(false);
  expect(s.departurePreparation?.convergence_node_id).toBe('n1');expect(departureSessionMatches(m,'grouped',s)).toBe(true);
  expect(getRouteSteps(m,m.routes[0]!).some(i=>(i.source_action_ids as string[]).includes('walk'))).toBe(false);
 });
 it('persists and resumes without replaying the covered movement or advancing confirmations',async()=>{
  const m=await departureManifest(),s=startSession(m,'grouped',null,'guidance','trecho',{},true),raw=JSON.stringify(pause(s));
  const loaded=migrateSession(raw)!,before=JSON.stringify(loaded);const result=resume(loaded,m);expect(result.ok).toBe(true);
  if(!result.ok)throw Error(result.reason);expect(result.session.departurePreparation).toEqual(s.departurePreparation);
  expect(result.session.confirmedIndex).toBe(-1);expect(result.session.consultIndex).toBe(0);expect(result.session.paused).toBe(false);expect(JSON.stringify(loaded)).toBe(before);
 });
 it.each(['missing','hash','node','binding','instruction','extra'])('rejects a missing or changed stored declaration: %s',async kind=>{
  const m=await departureManifest(),s=startSession(m,'grouped',null,'guidance','detalhado',{},true);
  const declaration=s.departurePreparation as any;
  if(kind==='missing')delete s.departurePreparation;else if(kind==='hash')declaration.navigation_text_hash='b'.repeat(64);else if(kind==='node')declaration.convergence_node_id='other';else if(kind==='binding')declaration.source_binding_sha256='b'.repeat(64);else if(kind==='instruction')declaration.first_instruction_id='i2';else declaration.confirmed=true;
  const before=JSON.stringify(s);expect(resume(s,m).ok).toBe(false);expect(()=>startSession(m,'grouped',s)).toThrow(/preservada/);expect(JSON.stringify(s)).toBe(before);
 });
 it('resumes the same valid active session without requiring a second declaration',async()=>{const m=await departureManifest(),s=startSession(m,'grouped',null,'guidance','detalhado',{},true);expect(startSession(m,'grouped',s)).toBe(s)});
 it('consulting and physical confirmation keep independent indices and retain the declaration',async()=>{const m=await departureManifest(),s=startSession(m,'grouped',null,'guidance','detalhado',{},true),steps=getRouteSteps(m,m.routes[0]!);const read=consultNext(s,steps);expect(read.confirmedIndex).toBe(-1);const confirmed=confirmNext(s,steps);expect(confirmed.confirmedIndex).toBe(0);expect(confirmed.departurePreparation).toEqual(s.departurePreparation)});
 it('requires the same declaration in interface rehearsal without approving the route',async()=>{const m=await departureManifest(),r=m.routes[0]!;m.publication_status='interface_test';r.status='draft';r.eligible=false;r.interface_test=true;expect(()=>startSession(m,r.id,null,'interface_test')).toThrow(/ponto indicado/);const s=startSession(m,r.id,null,'interface_test','trecho',{},true);expect(s.confirmedIndex).toBe(-1);expect(r.status).toBe('draft');expect(r.eligible).toBe(false)});
 it('rejects an altered preparation recording and preserves the previously installed package',async()=>{const m=await departureManifest(),store=createMemoryStore();await importPackage(store,'synthetic.zip',bytes(m),{navigationActive:false});const before=await store.getActive();const bad=zipSync({'manifest.json':strToU8(JSON.stringify(m)),'audio/preparation.wav':new Uint8Array([1,2,3])});await expect(importPackage(store,'bad.zip',bad,{navigationActive:false})).rejects.toThrow();expect(await store.getActive()).toEqual(before)});
 it('keeps maps without this extension backward compatible',async()=>{const m=await departureManifest();delete m.departure_preparation_coverage;m.compatibility!.required_features=m.compatibility!.required_features.filter(f=>f!=='departure-preparation-coverage-v1');const s=startSession(m,'grouped');expect(s.departurePreparation).toBeUndefined();expect(resume(s,m).ok).toBe(true)});
 it('rejects a declared feature whose coverage data were removed before start or resume',async()=>{const m=await departureManifest(),s=startSession(m,'grouped',null,'guidance','detalhado',{},true);delete m.departure_preparation_coverage;expect(()=>startSession(m,'grouped')).toThrow();expect(resume(s,m).ok).toBe(false)});

});
