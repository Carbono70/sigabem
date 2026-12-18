// @vitest-environment node
import {expect,it} from 'vitest';
import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import {basename,resolve} from 'node:path';
import {parsePackageFile,verifyStoredPackage,sha256Hex} from '../lib/package/importer';
import {getRouteGroups,getRouteSteps,startSession,confirmSectionEnd,confirmGuidanceTransition} from '../lib/navigation';
const path=process.env['SIGABEM_TRANSITION_FIXTURE'];
it.skipIf(!path)('consumes producer-generated synthetic transition ZIP without promoting it to field evidence',async()=>{
 const bytes=new Uint8Array(readFileSync(path!));
 const p=await parsePackageFile(basename(path!),bytes);await verifyStoredPackage(p);
 const m=p.manifest,e=m.guidance_transitions!.entries[0]!,r=m.routes.find(r=>r.id===e.route_id)!,steps=getRouteSteps(m,r),groups=getRouteGroups(m,r);
 expect(m.package_id).toMatch(/synthetic/i);expect(e.review_status).toBe('reviewed');
 let s=startSession(m,r.id,null,'interface_test','trecho');
 expect(confirmSectionEnd(s,steps,groups)).toEqual(s);
 s=confirmGuidanceTransition(s,e.id,steps,groups);expect(s.confirmedIndex).toBe(-1);
 expect(confirmSectionEnd(s,steps,groups).confirmedIndex).toBeGreaterThan(-1);
 mkdirSync('qa',{recursive:true});writeFileSync('qa/producer-transition-validation-017.json',JSON.stringify({synthetic:true,path:resolve(path!),packageId:m.package_id,sha256:await sha256Hex(bytes),verifiedAudio:p.audioVerifiedCount,event:e.id,manualGatePassed:true,fieldEvidence:false},null,2));
});

