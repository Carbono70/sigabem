const assert=require('node:assert/strict'),A=require('../web/tactile-alerts');let serial=0;const line=(coordinates,tactile=true)=>({id:String(++serial),kind:'feature',rev:1,data:{type:'route',number:serial,piso_tatil:tactile,geometry:{type:'LineString',coordinates}}}),infer=rows=>A.infer(rows,p=>p,p=>p),count=(r,k)=>r.filter(x=>x.kind===k).length;
let r=infer([line([[-2,0],[0,0]]),line([[0,0],[2,0]])]);assert.equal(r.length,2);assert.equal(count(r,'fim'),2);
r=infer([line([[-2,0],[0,0]]),line([[0,0],[0,2]])]);assert.equal(count(r,'l'),1);assert.equal(count(r,'fim'),2);
r=infer([line([[-2,0],[2,0]]),line([[0,0],[0,2]])]);assert.equal(count(r,'t'),1);assert.equal(count(r,'fim'),3);
r=infer([line([[-2,0],[2,0]]),line([[0,-2],[0,2]])]);assert.equal(count(r,'cruz'),1);assert.equal(count(r,'fim'),4);assert(r.find(x=>x.kind==='cruz').interior_crossing);
r=infer([line([[-2,0],[2,0]]),line([[0,-2],[0,2]],false)]);assert.equal(count(r,'cruz'),0);assert.equal(r.length,2);
r=infer([line([[-2,0],[0,0]]),line([[.3,0],[.3,2]])]);assert.equal(count(r,'fim'),4);assert.equal(count(r,'l'),0);
r=infer([line([[-2,0],[0,0]]),line([[.05,0],[.05,2]])]);assert.equal(count(r,'l'),1);
const rows=[line([[0,0],[1,0],[1,1]])],before=JSON.stringify(rows);r=infer(rows);assert.equal(count(r,'l'),1);assert.equal(JSON.stringify(rows),before);
assert.equal(A.classify([[1,0],[-Math.cos(Math.PI/9),Math.sin(Math.PI/9)]]),null);
assert.equal(A.classify([[1,0],[-.5,Math.sqrt(3)/2]]),'angulo');
for(const a of ['1','1x3','L','2x2','2x3','A','T','3x3','+','Outro','Não informado'])assert(A.arrangements.includes(a));
for(const k of Object.keys(A.categories)){const d=A.defaults(k,[1,2],true);assert.equal(d.geometry.type,'Point');assert.equal(d.estado,'Não avaliado');assert.equal(d.arranjo,'Não informado');assert.equal(d.review_status,'Proposto pela geometria');}
console.log('PASS: tactile-only topology, T/interior +, endpoints, bends, straight continuities, proximity tolerance, source immutability and point defaults.');
