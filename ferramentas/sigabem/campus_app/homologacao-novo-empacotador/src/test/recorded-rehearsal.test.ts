// @vitest-environment node
import {it,expect} from 'vitest';
import {transitionFixture} from './guidance-fixture';
import {bundleManifest} from './bundle-fixture';
import {isRecordedInterfaceTest} from '../lib/package/compatibility';
import {textInterfaceRehearsal} from '../lib/package/navigation-texts';
import {interfaceTestability,startability,startSession,getRouteSteps,getRouteGroups,confirmSectionEnd,completeInterfaceTest} from '../lib/navigation';
async function fixture(){
 const m=await transitionFixture();m.schema_version=2;m.voice_info=bundleManifest().voice_info!;
 m.compatibility={app_id:'sigabem',min_app_version:'0.25.0',required_features:['recorded-interface-test-v1','guidance-transitions-v1']};
 m.publication_status='interface_test';const r=m.routes[0]!;r.status='draft';r.eligible=false;r.interface_test=true;
 m.guidance_transitions!.entries.forEach(e=>{e.review_status='draft';e.fact_check_status='unverified';e.connection_review_status='pending';e.physical_passage_confirmed=false;});
 return m;
}
it('permits recorded rehearsal while physical guidance and draft events remain inert',async()=>{
 const m=await fixture(),r=m.routes[0]!,before=JSON.stringify(m);
 expect(isRecordedInterfaceTest(m)).toBe(true);expect(interfaceTestability(m,r).ok).toBe(true);expect(startability(m,r).ok).toBe(false);
 const steps=getRouteSteps(m,r),groups=getRouteGroups(m,r);let s=startSession(m,r.id,null,'interface_test','trecho');
 expect(s.transitionRequirements).toBeUndefined();for(let n=0;n<groups.length;n++)s=confirmSectionEnd(s,steps,groups);
 expect(completeInterfaceTest(s,steps,groups).arrived).toBe(true);expect(JSON.stringify(m)).toBe(before);
});
it('requires both opt-ins, version, real audio inventory and retains rejected/place guards',async()=>{
 const m=await fixture(),r=m.routes[0]!;
 m.compatibility!.required_features=['guidance-transitions-v1'];expect(textInterfaceRehearsal(m,r.id)).toBe(false);expect(interfaceTestability(m,r).ok).toBe(false);
 m.compatibility!.required_features.push('recorded-interface-test-v1');m.compatibility!.min_app_version='0.24.0';expect(isRecordedInterfaceTest(m)).toBe(false);m.compatibility!.min_app_version='0.25.0';
 r.interface_test=false;expect(interfaceTestability(m,r).ok).toBe(false);r.interface_test=true;
 m.guidance_transitions!.entries[0]!.review_status='rejected';expect(interfaceTestability(m,r).ok).toBe(false);m.guidance_transitions!.entries[0]!.review_status='draft';
 m.pois.find(p=>p.id===r.origin)!.active=false;expect(interfaceTestability(m,r).ok).toBe(false);
 m.audio=[];expect(isRecordedInterfaceTest(m)).toBe(false);
});
