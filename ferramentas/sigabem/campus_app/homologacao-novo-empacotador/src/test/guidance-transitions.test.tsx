import {afterEach,expect,it,vi} from 'vitest';
import {cleanup,fireEvent,render,screen} from '@testing-library/react';
import {transitionFixture} from './guidance-fixture';
import {validateManifest} from '../lib/package/schema';
import {transitionIntegrityErrors,transitionOperational,transitionWindow} from '../lib/package/guidance-transitions';
import {confirmGuidanceTransition,confirmSectionEnd,getRouteGroups,getRouteSteps,startability,startSession,resume} from '../lib/navigation';
import {GuidanceTransitionNotice} from '../components/guidance-transition';
import {parsePackageFile} from '../lib/package/importer';
afterEach(cleanup);
it.each(['topology_and_route_logic','unknown_scope',null,42])('keeps invalid approval scope %s nonoperational',async scope=>{
 const m=await transitionFixture(),e=m.guidance_transitions?.entries[0],route=m.routes[0];
 if(!e||!route)throw new Error('Transition fixture must contain an event and route');
 expect(transitionOperational(e)).toBe(true);
 e.approval_scope=scope;
 expect(transitionOperational(e)).toBe(false);
 expect(validateManifest(m).ok).toBe(false);
 expect(startability(m,route).ok).toBe(false);
 const window=transitionWindow(m,route.id,[0],[]);
 expect(window.hasEvents).toBe(false);
 expect(window.event).toBeUndefined();
});
it('allows physical_guidance only with confirmed physical passage',async()=>{
 const m=await transitionFixture(),e=m.guidance_transitions?.entries[0];
 if(!e)throw new Error('Transition fixture must contain an event');
 e.approval_scope='physical_guidance';
 expect(transitionOperational(e)).toBe(true);
 expect(validateManifest(m).ok).toBe(true);
 e.physical_passage_confirmed=false;
 expect(transitionOperational(e)).toBe(false);
 expect(validateManifest(m).ok).toBe(false);
});
it('validates Python canonical numeric encoding against actual structural segment and UTF8 hash',async()=>{
 const m=await transitionFixture();expect(validateManifest(m).ok).toBe(true);expect(await transitionIntegrityErrors(m)).toEqual([]);
 expect((await parsePackageFile('synthetic.json',new TextEncoder().encode(JSON.stringify(m)))).manifest.guidance_transitions?.entries).toHaveLength(2);
});
it.each(['source','revision','segment','direction','interior','binding','physical','uncertainty','feature'] as const)('refuses invalid or stale %s before activation',async kind=>{
 const m=await transitionFixture(),e=m.guidance_transitions!.entries[0]!;
 if(kind==='source')m.guidance_transitions!.source_revision=99;
 if(kind==='revision')e.anchor.segment_revision=3;
 if(kind==='segment')m.segments[0]!['width']=2;
 if(kind==='direction')e.anchor.direction='reverse';
 if(kind==='interior')e.anchor.fraction=0.422;
 if(kind==='binding')e.at_instruction_id='i2';
 if(kind==='physical')e.physical_passage_confirmed=false;
 if(kind==='uncertainty')e.distance.uncertainty_m=NaN;
 if(kind==='feature')m.compatibility!.required_features=[];
 expect(validateManifest(m).ok).toBe(false);
});
it.each(['metric-on-tactile','unknown-tactile','interrupted-resume'] as const)('refuses %s even with matching recalculated provenance',async kind=>{
 const m=await transitionFixture();const event=m.guidance_transitions!.entries[kind==='interrupted-resume'?1:0]!;
 const segment=m.segments.find(s=>s.id===event.anchor.segment_id)!;
 if(kind==='metric-on-tactile')segment['piso_tatil']=true;
 if(kind==='unknown-tactile')delete segment['piso_tatil'];
 if(kind==='interrupted-resume')segment['tatil_interrupcoes']=true;
 const canonical=JSON.stringify(segment),bytes=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(canonical)),hash=Array.from(new Uint8Array(bytes),b=>b.toString(16).padStart(2,'0')).join('');
 const provenance=m['segment_provenance'] as Record<string,any>;
 provenance[segment.id]={revision:2,sha256:hash,canonical_json:canonical};event.anchor.segment_sha256=hash;
 const result=validateManifest(m);expect(result.ok).toBe(false);if(!result.ok)expect(result.errors.join(' ')).toMatch(/condição tátil explícita/);
});
it('checks canonical bytes independently instead of trusting matching copied hashes',async()=>{
 const m=await transitionFixture(),p=m['segment_provenance'] as Record<string,{sha256:string}>;
 p['synthetic-segment']!.sha256='f'.repeat(64);m.guidance_transitions!.entries[0]!.anchor.segment_sha256='f'.repeat(64);
 expect(validateManifest(m).ok).toBe(true);expect(await transitionIntegrityErrors(m)).not.toEqual([]);
 await expect(parsePackageFile('tampered.json',new TextEncoder().encode(JSON.stringify(m)))).rejects.toThrow(/Hash do segmento/);
});
it('keeps partial drafts inert and blocks route start rather than filling unknowns',async()=>{
 const m=await transitionFixture();Object.assign(m.guidance_transitions!.entries[0]!,{review_status:'draft'});
 expect(validateManifest(m).ok).toBe(true);expect(startability(m,m.routes[0]!).ok).toBe(false);
 m.guidance_transitions!.entries=[{id:'unbound-draft',review_status:'draft'} as any];expect(validateManifest(m).ok).toBe(true);
});
it('requires sequential manual event confirmation independently of section arrival',async()=>{
 const m=await transitionFixture(),r=m.routes[0]!,steps=getRouteSteps(m,r),groups=getRouteGroups(m,r);
 let s=startSession(m,r.id,null,'guidance','trecho');
 expect(confirmSectionEnd(s,steps,groups)).toEqual(s);
 expect(confirmGuidanceTransition(s,'resume',steps,groups)).toEqual(s);
 const before=s;s=confirmGuidanceTransition(s,'leave',steps,groups);
 expect(s.confirmedIndex).toBe(before.confirmedIndex);expect(s.consultIndex).toBe(before.consultIndex);
 s=confirmSectionEnd(s,steps,groups);expect(s.consultIndex).toBe(3);
 expect(confirmSectionEnd(s,steps,groups)).toEqual(s);s=confirmGuidanceTransition(s,'resume',steps,groups);
 expect(s.confirmedIndex).toBe(1);expect(resume(JSON.parse(JSON.stringify(s)),m).ok).toBe(true);
 expect(()=>startSession(m,r.id,null,'guidance','completo')).toThrow(/Transições/);
});
it('cuts per-instruction presentation at the event instead of playing a whole section through it',async()=>{
 const m=await transitionFixture();expect(transitionWindow(m,m.routes[0]!.id,[0,1,2]).indices).toEqual([0]);
 expect(transitionWindow(m,m.routes[0]!.id,[0,1,2],['leave']).indices).toEqual([1,2]);
});
it('shows vehicle warning and source/uncertainty before an explicit acknowledgement',async()=>{
 const m=await transitionFixture(),e={...m.guidance_transitions!.entries[0]!,event_type:'before_vehicle_zone' as const,vehicle_risk:'present' as const},confirm=vi.fn();
 render(<GuidanceTransitionNotice event={e} onConfirm={confirm}/>);
 expect(screen.getByRole('alert')).toHaveTextContent(/veículos/);expect(screen.getByText(/Estimativa cartográfica.*incerteza/)).toBeInTheDocument();expect(confirm).not.toHaveBeenCalled();
 fireEvent.click(screen.getByRole('button',{name:'Li o alerta; decidi prosseguir'}));expect(confirm).toHaveBeenCalledOnce();
});

