const assert=require('node:assert/strict'),A=require('../web/adjustments');
const route=(id,coordinates,extra={})=>({id,kind:'feature',data:{type:'route',geometry:{type:'LineString',coordinates},...extra}});
const records=[route('a',[[0,0],[10,0]]),route('b',[[10.5,0],[20,0]]),route('c',[[20,0],[25,0]])];
const original=JSON.stringify(records);let sets=A.build(records,p=>p);
assert.deepEqual([...sets.near].sort(),['a','b']);
assert.deepEqual(sets.nearEndpoints.get('a'),[1]);assert.deepEqual(sets.nearEndpoints.get('b'),[0]);
assert(!sets.disconnected.has('b'),'An already connected segment can still have a loose terminal');
assert.equal(JSON.stringify(records),original);
const fixed=structuredClone(records);fixed[1].data.geometry.coordinates[0]=[10,0];
assert.equal(A.build(fixed,p=>p).near.size,0,'Recompute removes repaired warnings');
for(const [gap,expected]of [[.09,false],[.11,true],[1,true],[1.01,false]]){
 const result=A.build([route('a',[[0,0],[10,0]]),route('b',[[10+gap,0],[20,0]])],p=>p);
 assert.equal(result.near.has('a'),expected,`Gap ${gap}`);
}
sets=A.build([route('bar',[[0,0],[10,0]]),route('branch',[[5,.5],[5,4]])],p=>p);
assert.equal(sets.near.size,0,'A terminal near the interior of another line is not an endpoint gap');
assert.equal(sets.nearEndpoints.size,0);
sets=A.build([route('curve',[[0,0],[5,0],[10,0]]),route('terminal',[[5,.5],[5,4]])],p=>p);
assert.equal(sets.near.size,0,'Interior vertices are not terminals either');
sets=A.build([route('a',[[0,0],[10,0]]),route('b',[[10.5,0],[20,0]]),route('continuation',[[0,0],[-10,0]])],p=>p);
assert.deepEqual(sets.nearEndpoints.get('a'),[1],'Only the pending end receives an X');
assert.equal(A.build([records[0],{...records[1],deleted:true}],p=>p).near.size,0);
assert.equal(A.build([route('a',[[0,0],[10,0]],{nodeB:'joint'}),route('b',[[10.5,0],[20,0]],{nodeA:'joint'})],p=>p).near.size,0);
assert.deepEqual(A.terminalCrosses([[0,0],[10,0]],[1],1),[[[5,-5],[15,5]],[[5,5],[15,-5]]]);
assert.equal(A.terminalCrosses([[0,0],[10,0]],[0,1],.5).length,4);
assert.deepEqual(A.terminalCrosses([[0,0],[10,0]],[],1),[]);
console.log('PASS: terminal gaps, T junctions, connection tolerance, refresh, immutability and X geometry.');
