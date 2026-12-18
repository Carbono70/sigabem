import {syntheticManifest} from './navigation-fixture';
import {sha256Hex} from '../lib/package/importer';
import type {GuidanceTransition} from '../lib/package/guidance-transitions';
/** Fictitious reviewed content for regression only, never distribute as a real map. */
export async function transitionFixture(){
 const m=syntheticManifest(),r=m.routes[0]!;
 m.compatibility={app_id:'sigabem',min_app_version:'0.17.0',required_features:['guidance-transitions-v1']};
 m['source_info']={sha256:'a'.repeat(64)};
 const segment={id:'synthetic-segment',width:1,piso_tatil:false,tatil_interrupcoes:false,geometry:{type:'LineString',coordinates:[[0,0],[1,1]]}};
 const tactile={...segment,id:'synthetic-tactile',piso_tatil:true};
 m.segments=[segment,tactile];r.segment_ids=[segment.id,tactile.id];r['oriented_path']=[{segment_id:segment.id,direction:'forward'},{segment_id:tactile.id,direction:'forward'}];
 m.instructions.forEach(i=>{i.segment_id=['i4','i5'].includes(i.id)?tactile.id:segment.id;});
 const canonical=JSON.stringify(segment).replace('"width":1,','"width":1.0,');
 const hash=await sha256Hex(new TextEncoder().encode(canonical));
 const tactileJson=JSON.stringify(tactile),tactileHash=await sha256Hex(new TextEncoder().encode(tactileJson));
 m['segment_revisions']={[segment.id]:2,[tactile.id]:2};m['segment_provenance']={[segment.id]:{revision:2,sha256:hash,canonical_json:canonical},[tactile.id]:{revision:2,sha256:tactileHash,canonical_json:tactileJson}};
 m.audio=[{id:'a1',path:'audio/synthetic.wav',sha256:'0'.repeat(64),text_hash:'0'.repeat(64)}];
 const e:GuidanceTransition={id:'leave',event_type:'leave_tactile',route_id:r.id,section_id:'s1',at_instruction_id:'i1',instruction_id:'i1',anchor:{segment_id:segment.id,fraction:0,direction:'forward',segment_revision:2,segment_sha256:hash},from_method:'tactile_follow',to_method:'metric_guidance',distance:{meters:12,method:'map_geometry',source:'Fonte sintética',uncertainty_m:1},reference_kind:'physical_landmark',landmark:'Marco sintético',surface:'Pedra sintética',vehicle_risk:'unknown',evidence_refs:[{id:'fictitious'}],review_status:'reviewed',fact_check_status:'verified',reviewed_by:'Regression fixture',reviewed_at:'2026-11-14T12:00:00Z',manual_confirmation_required:true,connection_review_status:'confirmed',physical_passage_confirmed:true};
 m.guidance_transitions={contract_version:'guidance-transitions-v1',schema_version:1,source_revision:m.source_revision,source_sha256:'a'.repeat(64),entries:[e,{...e,id:'resume',event_type:'resume_tactile',section_id:'s2',instruction_id:'i4',at_instruction_id:'i4',anchor:{...e.anchor,segment_id:tactile.id,segment_sha256:tactileHash},from_method:'metric_guidance',to_method:'tactile_follow'}]};
 return m;
}

