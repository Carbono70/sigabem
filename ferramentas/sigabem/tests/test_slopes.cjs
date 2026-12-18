const assert=require('node:assert/strict');
const S=require('../web/slopes.js');
assert.deepEqual(S.arrows([[0,0],[100,0]],undefined,'forward',1),[]);
for(const grade of ['leve','moderado','alto','rampa']){
 const p=[[0,0],[0,0],[100,0]],before=JSON.stringify(p);
 const forward=S.arrows(p,grade,'forward',1),reverse=S.arrows(p,grade,'reverse',1);
 assert.equal(forward.length,grade==='leve'?1:grade==='moderado'?2:3);
 for(let i=0;i<forward.length;i++){assert(forward[i][1][0]>forward[i][0][0]);assert(reverse[i][1][0]<reverse[i][0][0]);}
 assert.equal(JSON.stringify(p),before);
 const short=S.arrows([[0,0],[.05,0]],grade,'forward',10);
 for(const line of short)for(const [x,y] of line){assert(Number.isFinite(y));assert(x>=0&&x<=.05)}
}
const curved=S.arrows([[0,0],[10,0],[10,100]],'leve','forward',1);
assert.equal(curved[0][0][0],curved[0][1][0]);assert(curved[0][1][1]>curved[0][0][1]);
assert.deepEqual(S.arrows([[1,1],[1,1]],'leve','forward',1),[]);
console.log('PASS: uphill triangles follow path tangents, reverse, scale on short routes, and preserve source coordinates.');
assert.equal(S.arrows([[0,0],[100,0]],'rampa','forward',1).length,3);
assert.equal(S.grade({type:'route',rampa:true,slope_grade:'leve'}),'rampa'); assert(S.enabled({type:'route',rampa:true})); assert(!S.enabled({type:'point',rampa:true}));

for(const direction of ['forward','reverse'])for(const points of [[[0,0],[100,0]],[[0,0],[0,100]],[[0,0],[-100,-100]]]){
 const original=JSON.stringify(points);
 for(const ring of S.arrows(points,'alto',direction,1)){
  assert.equal(ring.length,4);assert.deepEqual(ring[0],ring[3]);
  const [low,base,high]=ring,u=[base[0]-low[0],base[1]-low[1]],v=[high[0]-base[0],high[1]-base[1]];
  assert(Math.abs(u[0]*v[0]+u[1]*v[1])<1e-8);
  const delta=points[1],sign=direction==='forward'?1:-1;
  assert((u[0]*delta[0]+u[1]*delta[1])*sign>0);
 }
 assert.equal(JSON.stringify(points),original);
}
assert.deepEqual(S.arrows([[0,0],[100,0]],'alto','',1),[]);
