import {describe,it,expect} from 'vitest';
import {readFileSync} from 'node:fs';
import {departureCoverageErrors,DEPARTURE_COVERAGE_FEATURE} from '../lib/package/departure-coverage';
import {validateManifest} from '../lib/package/schema';
import {checkCompatibility} from '../lib/package/compatibility';
import {startability,interfaceTestability} from '../lib/navigation';
const sha='a'.repeat(64);
function fixture():any{return {
 format:'campus-accessible-navigation',schema_version:1,package_id:'synthetic-coverage',package_version:'1',campus_id:'synthetic',source_revision:1,generated_at:'2026-11-24T12:00:00Z',publication_status:'interface_test',
 compatibility:{app_id:'sigabem',min_app_version:'0.22.0',required_features:[DEPARTURE_COVERAGE_FEATURE]},
 pois:[{id:'a',name:'A'},{id:'b',name:'B'}],sections:[{id:'s',title:'S',instruction_ids:['i']}],audio:[],
 routes:[{id:'r',origin:'a',destination:'b',title:'A B',status:'approved',eligible:true,interface_test:true,distance_m:20,distance_method:'map',estimated_time_minutes:null,recommendation_reason:null,overview:'Resumo',conditions:[],section_ids:['s'],instruction_ids:['i'],segment_ids:['e0','e1'],oriented_path:[{segment_id:'e0',direction:'forward'},{segment_id:'e1',direction:'forward'}]}],
 segments:[{id:'e0',nodeA:'n0',nodeB:'n1'},{id:'e1',nodeA:'n1',nodeB:'n2'}],
 instructions:[{id:'i',text:'Vire à esquerda.',section_id:'s',confirmable:true,source_action_ids:['turn']}],
 navigation_texts:{entries:[{id:'prep',target_type:'route',target_id:'r',purpose:'departure_preparation',text_hash:sha}],bindings:[{route_id:'r',purpose:'departure_preparation',text_id:'prep'}]},
 departure_preparation_coverage:{contract_version:DEPARTURE_COVERAGE_FEATURE,schema_version:1,entries:[{id:'coverage',route_id:'r',navigation_text_id:'prep',navigation_text_hash:sha,source_text_id:'native',source_text_revision:3,source_text_hash:sha,source_binding_sha256:sha,covered_action_ids:['walk'],covered_oriented_segments:[{segment_id:'e0',direction:'forward'}],convergence_node_id:'n1',incoming_oriented_segment:{segment_id:'e0',direction:'forward'},first_instruction_id:'i'}]}
};}
describe('future preparation coverage contract',()=>{
 it('validates exact connected prefix, text, direction and following instruction without mutation',()=>{const m=fixture(),before=JSON.stringify(m);expect(departureCoverageErrors(m)).toEqual([]);expect(JSON.stringify(m)).toBe(before)});
 it.each(['prefix','direction','node','text','hash','action','first','connection','binding','duplicate','revision','capability','minimum'])('rejects invalid coverage: %s',kind=>{
  const m=fixture(),e=m.departure_preparation_coverage.entries[0];
  if(kind==='prefix')e.covered_oriented_segments=[{segment_id:'e1',direction:'forward'}];
  else if(kind==='direction')e.incoming_oriented_segment.direction='reverse';
  else if(kind==='node')e.convergence_node_id='other';
  else if(kind==='text')e.navigation_text_id='other';
  else if(kind==='hash')e.navigation_text_hash='b'.repeat(64);
  else if(kind==='action')m.instructions[0].source_action_ids=['walk'];
  else if(kind==='first')e.first_instruction_id='other';
  else if(kind==='connection')m.segments[0].nodeB='other';
  else if(kind==='binding')m.navigation_texts.bindings=[];
  else if(kind==='duplicate')m.departure_preparation_coverage.entries.push({...e});
  else if(kind==='revision')e.source_text_revision=0;
  else if(kind==='capability')m.compatibility.required_features=[];
  else m.compatibility.min_app_version='0.21.1';
  expect(departureCoverageErrors(m).length).toBeGreaterThan(0);
 });
 it('leaves absence unchanged, but rejects capability without data',()=>{const m=fixture();delete m.departure_preparation_coverage;expect(departureCoverageErrors(m)).not.toEqual([]);m.compatibility.required_features=[];expect(departureCoverageErrors(m)).toEqual([])});
 it('recognizes the feature but rejects incomplete navigation metadata',()=>{const m=fixture();expect(checkCompatibility(m).ok).toBe(true);expect(validateManifest(m).ok).toBe(false);expect(startability(m,m.routes[0]).ok).toBe(false);expect(interfaceTestability(m,m.routes[0]).ok).toBe(false)});
 it('does not allow the new field to bypass validation by omitting its feature declaration',()=>{const m=fixture();m.compatibility={app_id:'sigabem',min_app_version:'0.21.1',required_features:[]};expect(startability(m,m.routes[0]).ok).toBe(false);expect(interfaceTestability(m,m.routes[0]).ok).toBe(false)});
 it('reports malformed collections without throwing',()=>{const m=fixture();m.routes=null;expect(()=>departureCoverageErrors(m)).not.toThrow();expect(departureCoverageErrors(m).length).toBeGreaterThan(0)});
 it.skipIf(!process.env.SIGABEM_REAL_COVERAGE_DRAFT)('checks all four real draft entries without activating their pending phase bindings',()=>{
  const m=JSON.parse(readFileSync(process.env.SIGABEM_REAL_COVERAGE_DRAFT!,'utf8'));
  expect(m.departure_preparation_coverage.entries).toHaveLength(4);
  const errors=departureCoverageErrors(m);expect(errors).toHaveLength(4);
  expect(errors.every(e=>e.includes('preparação ainda não associada'))).toBe(true);
  expect(checkCompatibility(m).ok).toBe(false);
 });

});
