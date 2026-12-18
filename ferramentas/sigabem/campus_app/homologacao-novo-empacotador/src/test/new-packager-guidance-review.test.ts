// @vitest-environment node
import {readFileSync} from 'node:fs';
import {expect,it} from 'vitest';
import {pendingTransitions,transitionErrors,transitionOperational} from '../lib/package/guidance-transitions';
const fixture=JSON.parse(readFileSync(new URL('./fixtures/new-packager-guidance-review.json',import.meta.url),'utf8'));
it('preserves Editor physical evidence in the reviewed binding without activating a draft',()=>{
 expect(transitionErrors(fixture.guidance_transitions,fixture)).toEqual([]);
 const entry=fixture.guidance_transitions.entries[0];
 expect(entry.physical_passage_confirmed).toBe(true);
 expect(entry.landmark).toBe('Marco exclusivamente sintético.');
 expect(entry.distance).toMatchObject({meters:10,uncertainty_m:1,method:'field_measurement'});
 expect(entry.evidence_refs).toEqual(['vistoria-ficticia-1']);
 expect(entry.native_evidence_source.native_id).toBe('native-physical');
 expect(transitionOperational(entry)).toBe(false);
 const route=fixture.routes[0];expect(pendingTransitions(fixture,route.id,route.instruction_ids.map((_:unknown,index:number)=>index))).toEqual([]);
});
it('refuses promotion with only physical confirmation and a changed editorial label',()=>{
 const changed=structuredClone(fixture);changed.guidance_transitions.entries[0].review_status='reviewed';
 expect(transitionErrors(changed.guidance_transitions,changed).length).toBeGreaterThan(0);
 expect(transitionOperational(changed.guidance_transitions.entries[0])).toBe(false);
});
