/** Fictitious data only; shared by importer/session regressions. */
import {syntheticManifest} from './navigation-fixture';
import {sha256Hex} from '../lib/package/importer';
import {DEPARTURE_COVERAGE_FEATURE} from '../lib/package/departure-coverage';
import type {NavigationText} from '../lib/package/navigation-texts';
export function silentTestWav(){const bytes=new Uint8Array(44+3200),v=new DataView(bytes.buffer);const ascii=(offset:number,s:string)=>{for(let i=0;i<s.length;i++)bytes[offset+i]=s.charCodeAt(i)};ascii(0,'RIFF');v.setUint32(4,bytes.length-8,true);ascii(8,'WAVEfmt ');v.setUint32(16,16,true);v.setUint16(20,1,true);v.setUint16(22,1,true);v.setUint32(24,16000,true);v.setUint32(28,32000,true);v.setUint16(32,2,true);v.setUint16(34,16,true);ascii(36,'data');v.setUint32(40,3200,true);return bytes;}
export async function departureManifest(){
 const m=syntheticManifest(),r=m.routes[0]!;m.routes=[r];
 m.segments=[{id:'e0',nodeA:'n0',nodeB:'n1'},{id:'e1',nodeA:'n1',nodeB:'n2'}];
 r.segment_ids=['e0','e1'];r.oriented_path=[{segment_id:'e0',direction:'forward'},{segment_id:'e1',direction:'forward'}];
 for(const i of m.instructions){delete i.audio_id;i.source_action_ids=[i.id==='i1'?'turn':i.id];}
 const text='Saia pela porta e siga até o ponto comum indicado. A próxima instrução começa nesse ponto.';
 const text_hash=await sha256Hex(new TextEncoder().encode(text)),wav=silentTestWav();
 const entry:NavigationText={id:'prep',revision:1,target_type:'route',target_id:r.id,purpose:'departure_preparation',support_profile:'visual',language:'pt-BR',text,text_hash,orientation_basis:'Preparação sintética vinculada ao ponto n1.',review_status:'approved',fact_check_status:'confirmed',conditions:[],evidence_refs:[],source_refs:[],review_notes:[],reviewed_by:'Revisor sintético',reviewed_at:'2026-11-24T12:00:00Z',audio_id:'prep-audio'};
 m.navigation_texts={contract_version:'navigation-texts-v1',schema_version:1,entries:[entry],bindings:[{route_id:r.id,purpose:'departure_preparation',text_id:'prep'}]};
 m.audio=[{id:'prep-audio',path:'audio/preparation.wav',text,text_hash,sha256:await sha256Hex(wav)}];
 m.compatibility={app_id:'sigabem',min_app_version:'0.22.0',required_features:[DEPARTURE_COVERAGE_FEATURE,'navigation-texts-v1']};
 m.departure_preparation_coverage={contract_version:DEPARTURE_COVERAGE_FEATURE,schema_version:1,entries:[{id:'coverage-synthetic',route_id:r.id,navigation_text_id:'prep',navigation_text_hash:text_hash,source_text_id:'native-synthetic',source_text_revision:3,source_text_hash:text_hash,source_binding_sha256:'a'.repeat(64),covered_action_ids:['walk'],covered_oriented_segments:[{segment_id:'e0',direction:'forward'}],convergence_node_id:'n1',incoming_oriented_segment:{segment_id:'e0',direction:'forward'},first_instruction_id:'i1'}]};
 return m;
}
