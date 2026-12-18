// @vitest-environment node
import {expect,it} from 'vitest';
import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import {parsePackageFile,verifyStoredPackage,sha256Hex} from '../lib/package/importer';
import {topLevelChoices,accessChoices,accessAllowed} from '../lib/package/localities';
import {startability,interfaceTestability} from '../lib/navigation';
const path=process.env['SIGABEM_SELECTION_FIXTURE'];
it.skipIf(!path)('uses effective package selection while preserving the complete source catalogue and access gates',async()=>{
 const bytes=new Uint8Array(readFileSync(path!));
 expect(await sha256Hex(bytes)).toBe('ff7079a1fc0fc6a80da28e5631d1dedc098eae3eecd3a5bb9d650fb980ba562c');
 const pkg=await parsePackageFile('selection-independent-real-r2461.zip',bytes);await verifyStoredPackage(pkg);
 const m=pkg.manifest,n=m.locality_navigation!;
 expect(n.localities).toHaveLength(112);expect(pkg.audioVerifiedCount).toBe(2);
 const source=n.localities as unknown as Record<string,unknown>[];
 expect(source.filter(l=>l['source_destination_selection']==='included')).toHaveLength(38);
 expect(source.filter(l=>l['source_destination_selection']==='undecided')).toHaveLength(74);
 const selected=topLevelChoices(m,true);
 expect(selected.map(l=>l.name).sort()).toEqual(['Colmeia','IACS']);
 expect(topLevelChoices(m,false)).toEqual(selected);
 expect(source.find(l=>l['name']==='Colmeia')).toMatchObject({destination_selection:'included',source_destination_selection:'undecided'});
 expect(source.filter(l=>l['source_destination_selection']==='included'&&l['name']!=='IACS').every(l=>l['destination_selection']==='excluded')).toBe(true);
 expect(m.routes).toHaveLength(2);
 expect(m.routes.every(r=>!startability(m,r).ok&&!interfaceTestability(m,r).ok)).toBe(true);
 const iacs=selected.find(l=>l.name==='IACS')!,a=accessChoices(m,iacs.id,true).find(a=>a.enabled)!;
 expect(a).toBeDefined();
 for(const gate of ['inactive','poiInactive','unavailable','navigationDisabled','destinationDisabled']){
  const c=structuredClone(m),cn=c.locality_navigation!,poi=c.pois.find(p=>p.id===a.poi_id)!,access=cn.accesses.find(v=>v.poi_id===a.poi_id)!;
  if(gate==='inactive')cn.localities.find(l=>l.id===iacs.id)!.operational_status='inactive';
  if(gate==='poiInactive')poi.active=false;
  if(gate==='unavailable')access.availability='unavailable';
  if(gate==='navigationDisabled')access.navigation_enabled=false;
  if(gate==='destinationDisabled')poi.destination=false;
  expect(accessAllowed(c,a.poi_id,true)).toBe(false);
 }
 mkdirSync('qa',{recursive:true});writeFileSync('qa/independent-selection-r2461-local.json',JSON.stringify({package:path,sourceRevision:m.source_revision,catalog:112,sourceDefaults:38,sourceUndecided:74,effectiveChoices:selected.map(l=>l.name),verifiedAudio:2,walkingEnabled:false,accessGatesPreserved:true},null,2));
});
