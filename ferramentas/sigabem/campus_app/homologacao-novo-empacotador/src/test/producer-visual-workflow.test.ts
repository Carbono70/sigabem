// @vitest-environment node
import {expect,it} from 'vitest';
import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import {basename} from 'node:path';
import {unzipSync,zipSync,strToU8} from 'fflate';
import {parsePackageFile,verifyStoredPackage,sha256Hex} from '../lib/package/importer';
import {startability,interfaceTestability,getRouteGroups,getRouteSteps,startSession,confirmSectionEnd} from '../lib/navigation';

const path=process.env['SIGABEM_VISUAL_WORKFLOW_FIXTURE'];
it.skipIf(!path)('preserves producer visual provenance without granting navigation and retains legacy behavior',async()=>{
 const bytes=new Uint8Array(readFileSync(path!)),pkg=await parsePackageFile(basename(path!),bytes);
 await verifyStoredPackage(pkg);
 expect(await sha256Hex(bytes)).toBe('25fcce10b4533ea83044ddb0bd76e59f675c97e64900c7e28e08c55c6dd7045b');
 expect(pkg.audioVerifiedCount).toBe(13);
 const m=pkg.manifest;
 expect(m['preparation']).toMatchObject({schema_version:1,module_id:'visual',workflow_version:'visual-preparation-v1'});
 expect(m['visual_subgraph']).toMatchObject({field_approval:false,method:'explicit_selected_route_paths'});
 expect(m.sections.every(s=>!('role' in s))).toBe(true);
 const legacy=structuredClone(m);
 delete legacy['preparation'];delete legacy['visual_subgraph'];
 for(const r of legacy.routes)delete r['section_roles'];
 const files=unzipSync(bytes);files['manifest.json']=strToU8(JSON.stringify(legacy));
 const old=await parsePackageFile('synthetic-legacy.zip',zipSync(files));await verifyStoredPackage(old);
 expect(old.audioVerifiedCount).toBe(13);
 for(const r of m.routes){
  expect(r['section_roles']).toEqual([{section_id:r.section_ids[0],role:'single'}]);
  expect(startability(m,r).ok).toBe(false);
  expect(interfaceTestability(m,r).ok).toBe(true);
  const previous=old.manifest.routes.find(v=>v.id===r.id)!;
  expect(startability(old.manifest,previous)).toEqual(startability(m,r));
  expect(interfaceTestability(old.manifest,previous)).toEqual(interfaceTestability(m,r));
  expect(getRouteGroups(old.manifest,previous)).toEqual(getRouteGroups(m,r));
  const places={originLocality:r['origin_locality_id'] as string,destinationLocality:r['destination_locality_id'] as string,originParentLocality:r['origin_parent_locality_id'] as string,destinationParentLocality:r['destination_parent_locality_id'] as string};
  expect(()=>startSession(m,r.id,null,'guidance','trecho',places)).toThrow(/rascunho|elegível/);
  const s=startSession(m,r.id,null,'interface_test','trecho',places);
  expect(s.confirmedIndex).toBe(-1);
  expect(confirmSectionEnd(s,getRouteSteps(m,r),getRouteGroups(m,r)).confirmedIndex).toBe(r.instruction_ids.length-1);
  const blocked=structuredClone(m),br=blocked.routes.find(v=>v.id===r.id)!;
  br.interface_test=false;
  expect(interfaceTestability(blocked,br).ok).toBe(false);
 }
 mkdirSync('qa',{recursive:true});writeFileSync('qa/producer-visual-workflow-local.json',JSON.stringify({synthetic:true,fieldEvidence:false,package:path,verifiedAudio:13,metadataPreserved:true,legacyEquivalent:true,metadataGrantsStart:false,manualConfirmation:true,routes:m.routes.length},null,2));
});
