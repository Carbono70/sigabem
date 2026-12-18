import {test} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {graphReport,buildingEntrances,servedPlaces,unavailable} from '../dist/semantics.js';

function snapshot(){return {nodes:{a:[0,0],b:[0,0],c:[1,1]},semantics:{entrances:[{id:'start',properties:{navigation_node_id:'a',poi_active:true}},{id:'goal',properties:{navigation_node_id:'c',poi_active:true}}]},features:[{id:'r1',properties:{layer:'rotas',piso_tatil:true,nodeA:'a',nodeB:'b'}}]};}
test('coordenadas coincidentes não criam conectividade nem completam lacunas',()=>{
 const s=snapshot(),before=JSON.stringify(s),r=graphReport(s,'start','goal');assert.equal(r.connected,false);assert.deepEqual(r.start.adjacent,['r1']);assert.deepEqual(r.destination.adjacent,[]);assert.equal(JSON.stringify(s),before);
});
test('só percorre trechos táteis com nós explícitos existentes',()=>{
 const s=snapshot();s.features.push({id:'r2',properties:{layer:'rotas',piso_tatil:false,nodeA:'b',nodeB:'c'}});assert.equal(graphReport(s,'start','goal').connected,false);
 s.features[1].properties.piso_tatil=true;assert.equal(graphReport(s,'start','goal').connected,true);
 delete s.nodes.b;assert.equal(graphReport(s,'start','goal').connected,false);
});
test('entrada indisponível permanece indisponível mesmo com vínculo ao grafo',()=>{
 const s=snapshot();s.semantics.entrances[0].properties.poi_active=false;
 assert.equal(unavailable(s.semantics.entrances[0]),true);assert.equal(graphReport(s,'start','goal').unavailable,true);
});
test('atendimento à edificação exige representações e associações confirmadas',()=>{
 const s={entrances:[{id:'e'}],localities:[{id:'local',properties:{name:'Bloco A'}}],relations:[{data:{type:'locality_representation',from:'contour',to:'local',review_status:'confirmed'}},{data:{type:'access_service',from:'e',to:'local',review_status:'pending'}}]};
 assert.deepEqual(buildingEntrances(s,'contour'),[]);assert.equal(servedPlaces(s,'e')[0].relation.data.review_status,'pending');s.relations[1].data.review_status='confirmed';assert.deepEqual(buildingEntrances(s,'contour'),s.entrances);
});
test('piloto real preserva evidências, nós, e vínculo explícito do Bloco A',()=>{
 const s=JSON.parse(fs.readFileSync(new URL('../../../../dados/gemeo/campus.json',import.meta.url),'utf8')),m=s.semantics;
 assert.equal(m.schema,'sigabem-semantic-pilot-v1');assert.equal(m.entrances.length,3);assert.equal(m.issues.length,0);
 assert.deepEqual(buildingEntrances(m,m.pilot.building_id).map(e=>e.id),[m.pilot.destination_id]);
 for(const e of m.entrances){assert.ok(e.evidence_photos.length>0);assert.ok(s.nodes[e.properties.navigation_node_id]);assert.equal(e.properties.navigation_link.physical_verification,'unknown');}
});
