const assert=require('node:assert/strict');global.proj4=require('../web/vendor/proj4');require('../web/geometry');const W=require('../web/interruptions');const T=require('../web/topology');require('../web/connections');
const at=x=>Geo.geographic([Geo.metric([-43.13,-22.89])[0]+x,Geo.metric([-43.13,-22.89])[1]]);
const route=(id,a,b,extra={})=>({id,kind:'feature',rev:1,layer_id:'rotas',data:{type:'route',geometry:{type:'LineString',coordinates:[at(a),at(b)]},...extra}});
const original=route('a',0,10,{warning_tactile_paving:true,warning_tactile_paving_a:true,warning_tactile_paving_b:false,warning_tactile_paving_a_evidence:'Foto A',warning_tactile_paving_b_evidence:'Foto B'});
assert(W.applies({type:'route',rampa:true}));assert(W.html(original.data).includes('Registro legado agregado: Sim'));const blank={type:'route'};W.apply(blank,'true','warning_tactile_paving_a');assert(!('warning_tactile_paving_b'in blank));W.apply(blank,'','warning_tactile_paving_a');assert(!('warning_tactile_paving_a'in blank));assert.throws(()=>W.apply(blank,'bad'));
const point={id:'p',kind:'feature',data:{type:'point',geometry:{type:'Point',coordinates:at(10)},warning_tactile_paving_association:{segment_id:'a',scope:'B'}}};
let plan=T.split(original,at(5),new Map([original,point].map(e=>[e.id,e])),'child','node'),map=new Map(plan.map(e=>[e.id,e]));
assert.equal(map.get('a').data.warning_tactile_paving_a,true);assert(!('warning_tactile_paving_b'in map.get('a').data));assert.equal(map.get('child').data.warning_tactile_paving_b,false);assert(!('warning_tactile_paving_a'in map.get('child').data));assert(!('warning_tactile_paving'in map.get('a').data));assert.equal(map.get('a').data.warning_tactile_paving_provenance.original.warning_tactile_paving,true);assert.equal(map.get('p').data.warning_tactile_paving_association.segment_id,'child');
// Four arrangements, and either property reference: observations follow physical ends.
for(const i of [0,1])for(const j of [0,1])for(const reference of ['I','II']){
 const a=route('a',...(i===0?[10,0]:[0,10]),{warning_tactile_paving_a:true,warning_tactile_paving_b:false});
 const b=route('b',...(j===0?[10,20]:[20,10]),{warning_tactile_paving_a:false,warning_tactile_paving_b:true});
 const result=Connections.join([a,b],false,reference,new Map([a,b].map(e=>[e.id,e]))).find(e=>e.id==='a').data;
 const expectedA=i===0?b.data['warning_tactile_paving_'+(j===0?'b':'a')]:true;
 const expectedB=i===0?false:b.data['warning_tactile_paving_'+(j===0?'b':'a')];
 assert.equal(result.warning_tactile_paving_a,expectedA);assert.equal(result.warning_tactile_paving_b,expectedB);assert(result.warning_tactile_paving_provenance);
}
assert.equal(original.data.warning_tactile_paving_b,false);
console.log('PASS: independent A/B, tri-state form, legacy preserved, split unknown ends, explicit binding, all join orientations.');
