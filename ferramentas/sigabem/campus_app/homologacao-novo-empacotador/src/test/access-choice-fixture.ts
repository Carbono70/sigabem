/** Fictitious test data; never imported by application code. */
import {syntheticManifest} from './navigation-fixture';
export function fixture(){
 const m=syntheticManifest();m.instructions.forEach(i=>delete i.audio_id);
 m.pois=[{id:'A',name:'Porta longa',active:true,destination:true},{id:'D',name:'Porta curta',active:true,destination:true},{id:'B',name:'Chegada',active:true,destination:true}];
 const base=m.routes[0]!;
 m.routes=[{...base,id:'long',distance_m:60,segment_ids:['e0']},{...base,id:'short',origin:'D',distance_m:10,segment_ids:['e1']},{...base,id:'alternative',distance_m:80,segment_ids:['e2']}];
 m.segments=[0,1,2].map(i=>({id:'e'+i,piso_tatil:i!==1,tatil_interrupcoes:false,escada:i===0,rampa:false,vehicle_crossing:false,vehicle_shared_circulation:false}));
 m.compatibility={app_id:'sigabem',min_app_version:'0.21.0',required_features:['producer-access-choices-v1','producer-route-ranking-v1','locality-navigation-v1']};
 m.locality_navigation={schema_version:1,localities:[{id:'from',name:'Origem fictícia',type:'area',operational_status:'active',destination_selection:'included'},{id:'to',name:'Destino fictício',type:'area',operational_status:'active',destination_selection:'included'}],accesses:m.pois.map(p=>({poi_id:p.id,availability:'available',navigation_enabled:true,conditions:[]})),services:m.pois.map(p=>({poi_id:p.id,locality_id:p.id==='B'?'to':'from',priority:'unknown',mode:'direct'}))};
 m.producer_route_ranking={contract_version:'producer-route-ranking-v1',schema_version:1,candidate_sha256:'a'.repeat(64),configuration_sha256:'b'.repeat(64),entries:[{route_id:'long',pair_id:'p1',rank:1,equivalent_m:60,recommended:true},{route_id:'alternative',pair_id:'p1',rank:2,equivalent_m:80,recommended:false},{route_id:'short',pair_id:'p2',rank:1,equivalent_m:100,recommended:true}]};
 m.producer_access_choices={contract_version:'producer-access-choices-v1',schema_version:1,candidate_sha256:'a'.repeat(64),configuration_sha256:'b'.repeat(64),policy:'offer_relevant_alternatives',groups:[{origin_locality_id:'from',destination_locality_id:'to',combinations:[{pair_id:'p1',origin_id:'A',destination_id:'B',recommended_route_id:'long',rank:1},{pair_id:'p2',origin_id:'D',destination_id:'B',recommended_route_id:'short',rank:2}]}]};
 return m;
}