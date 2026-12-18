// @vitest-environment node
import {readFileSync} from 'node:fs';
import {expect,it} from 'vitest';
import {navigationText,navigationTextErrors} from '../lib/package/navigation-texts';
import {sha256Hex} from '../lib/package/importer';
const fixture=JSON.parse(readFileSync(new URL('./fixtures/new-packager-editorial-review.json',import.meta.url),'utf8'));
const entry=fixture.navigation_texts.entries.find((e:any)=>e.review_status==='approved');
it('accepts the producer editorial metadata as an unbound text with unverified facts',()=>{
 expect(entry).toBeTruthy();expect(entry.fact_check_status).toBe('unverified');
 expect(navigationTextErrors({...fixture.navigation_texts,entries:[entry],bindings:[]},fixture.routes,fixture.audio,fixture.pois)).toEqual([]);
 expect(fixture.navigation_texts.bindings).toEqual([]);
 expect(navigationText(fixture,entry.target_id,entry.purpose)).toBeUndefined();
});
it('cannot activate editorial approval while independent factual and recording requirements are absent',()=>{
 const errors=navigationTextErrors({...fixture.navigation_texts,entries:[entry],bindings:[{route_id:entry.target_id,purpose:entry.purpose,text_id:entry.id}]},fixture.routes,fixture.audio,fixture.pois);
 expect(errors).toContain('navigation_texts: texto associado ainda não aprovado.');
 expect(errors).toContain('navigation_texts: texto associado exige gravação.');
});
it('preserves the reviewed text hash and exactly one confirmation per section',async()=>{
 expect(await sha256Hex(new TextEncoder().encode(entry.text))).toBe(entry.text_hash);
 for(const section of fixture.sections)expect(section.instruction_ids.filter((id:string)=>fixture.instructions.find((i:any)=>i.id===id).confirmable)).toHaveLength(1);
});
