// @vitest-environment node
import {readFileSync} from 'node:fs';
import {expect,it} from 'vitest';
import {pendingTransitions,transitionErrors,transitionOperational} from '../lib/package/guidance-transitions';
const fixture=JSON.parse(readFileSync(new URL('./fixtures/new-packager-instruction-anchors.json',import.meta.url),'utf8'));
it('maps all transition anchors to instruction starts in both route directions, including merged movement',()=>{
 expect(transitionErrors(fixture.guidance_transitions,fixture)).toEqual([]);
 const entries=fixture.guidance_transitions.entries;expect(entries).toHaveLength(6);
 let merged=0;
 for(const event of entries){
  const instruction=fixture.instructions.find((i:any)=>i.id===event.instruction_id);
  const route=fixture.routes.find((r:any)=>r.id===event.route_id);
  expect(instruction.segment_id).toBe(event.anchor.segment_id);
  expect(instruction.segment_ids).toContain(event.anchor.segment_id);
  expect(instruction.start_anchor).toMatchObject({segment_id:event.anchor.segment_id,direction:event.anchor.direction,fraction:event.anchor.fraction});
  expect(route.oriented_path[instruction.start_anchor.path_offset]).toMatchObject({segment_id:event.anchor.segment_id,direction:event.anchor.direction});
  expect(route.instruction_ids).toContain(instruction.id);
  if(instruction.segment_ids.length>1)merged++;
 }
 expect(merged).toBeGreaterThan(0);
});
it('removes consumer linkage failures without resolving physical or editorial requirements',()=>{
 const changed=structuredClone(fixture);
 for(const entry of changed.guidance_transitions.entries)entry.review_status='reviewed';
 const errors=transitionErrors(changed.guidance_transitions,changed);
 expect(errors.length).toBeGreaterThan(0);
 expect(errors.some(e=>/vínculo de trajeto|segmento\/revisão|sentido sem correspondência|procedência do segmento/i.test(e))).toBe(false);
});
it('keeps structural start anchors inert and preserves each section confirmation partition',()=>{
 expect(fixture.guidance_transitions.entries.every((e:any)=>!transitionOperational(e))).toBe(true);
 for(const route of fixture.routes){
  expect(pendingTransitions(fixture,route.id,route.instruction_ids.map((_:unknown,i:number)=>i))).toEqual([]);
  const sections=route.section_ids.map((id:string)=>fixture.sections.find((s:any)=>s.id===id));
  expect(sections.flatMap((s:any)=>s.instruction_ids)).toEqual(route.instruction_ids);
  for(const section of sections)expect(section.instruction_ids.filter((id:string)=>fixture.instructions.find((i:any)=>i.id===id).confirmable)).toHaveLength(1);
 }
});
