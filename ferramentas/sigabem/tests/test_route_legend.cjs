const assert=require('node:assert/strict');
const {apply}=require('../web/route-legend.js');
const Slopes=require('../web/slopes.js');
const base={type:'route',geometry:{type:'LineString',coordinates:[[0,0],[1,1]]},style:{width:4},number:42};
const run=attrs=>apply({...structuredClone(base),...attrs});
for(const [attrs,color,dashed] of [
 [{},'#374955',false],[{acessivel:true},'#a75e9d',false],
 [{piso_tatil:true},'#168b75',false],[{rampa:true},'#a75e9d',true],
 [{rampa:true,piso_tatil:true},'#168b75',true],
 [{escada:true,acessivel:true,piso_tatil:true},'#374955',true],
 [{rua:true},'#FFD400',false],[{rua:true,rua_terra:true},'#FFD400',true],
 [{faixa_pedestre:true},'#2275b6',true],[{slope_grade:'alto'},'#374955',false]
]){const d=run(attrs);assert.equal(d.style.color,color);assert.equal(d.style.dashed,dashed);assert.deepEqual(d.geometry,base.geometry);assert.equal(d.number,42);assert.equal(d.style.width,4)}
assert.equal(run({rampa:true}).slope_grade,'alto');
assert.equal(run({rua:true}).piso,'Pedra');
assert.equal(run({rua:true,rua_terra:true,piso:'Pedra'}).piso,'Solo natural');
assert.equal(run({rua:true,piso:'Bloco intertravado'}).piso,'Bloco intertravado');
const ramp=run({rampa:true,piso_tatil:true});
const inaccessible=apply({...structuredClone(ramp),acessivel:false},ramp);
assert.equal(inaccessible.rampa,false);assert.equal(inaccessible.piso_tatil,false);assert.equal(inaccessible.slope_grade,'alto');assert.equal(inaccessible.style.dashed,false);
const stairs=apply({...structuredClone(ramp),escada:true},ramp);assert.equal(stairs.acessivel,false);assert.equal(stairs.rampa,false);
const accessible=apply({...structuredClone(stairs),acessivel:true},stairs);assert.equal(accessible.escada,false);
const legacy={...structuredClone(base),style:{color:'#d36c49',dashed:true}};
const moved=structuredClone(legacy);moved.geometry.coordinates[0]=[2,2];apply(moved,legacy);assert.deepEqual(moved.style,legacy.style);
assert.deepEqual(apply(structuredClone(ramp),ramp),ramp);
assert.equal(Slopes.enabled({slope_grade:'alto'}),true);
assert.equal(Slopes.arrows([[0,0],[100,0]],'alto','forward',1).length,3);
assert.notDeepEqual(Slopes.arrows([[0,0],[100,0]],'alto','forward',1),Slopes.arrows([[0,0],[100,0]],'alto','reverse',1));
console.log('Legenda: classificações, transições, pisos, geometria e aclive alto OK');
