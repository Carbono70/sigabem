// @vitest-environment node
import {readFileSync} from 'node:fs';
import {expect,it} from 'vitest';
import {canonicalSegment,pendingTransitions,transitionErrors,transitionOperational} from '../lib/package/guidance-transitions';
import {sha256Hex} from '../lib/package/importer';
const fixture=JSON.parse(readFileSync(new URL('./fixtures/new-packager-transitions.json',import.meta.url),'utf8'));
it('accepts new producer transition drafts as inert, in both route directions',()=>{
 expect(transitionErrors(fixture.guidance_transitions,fixture)).toEqual([]);
 const entries=fixture.guidance_transitions.entries;
 expect(entries).toHaveLength(6);
 expect(new Set(entries.map((e:any)=>e.anchor.direction))).toEqual(new Set(['forward','reverse']));
 expect(entries.every((e:any)=>!transitionOperational(e))).toBe(true);
 for(const r of fixture.routes)expect(pendingTransitions(fixture,r.id,r.instruction_ids.map((_:unknown,i:number)=>i))).toEqual([]);
});
it('checks the exact producer canonical bytes and native segment revisions',async()=>{
 for(const segment of fixture.segments){
  const proof=fixture.segment_provenance[segment.id];
  expect(await sha256Hex(new TextEncoder().encode(proof.canonical_json))).toBe(proof.sha256);
  expect(canonicalSegment(JSON.parse(proof.canonical_json))).toBe(canonicalSegment(segment));
  expect(proof.revision).toBe(fixture.segment_revisions[segment.id]);
 }
});
it('cannot activate a draft merely by changing its editorial status',()=>{
 const changed=structuredClone(fixture);changed.guidance_transitions.entries[0].review_status='reviewed';
 expect(transitionErrors(changed.guidance_transitions,changed).length).toBeGreaterThan(0);
 expect(transitionOperational(changed.guidance_transitions.entries[0])).toBe(false);
});
