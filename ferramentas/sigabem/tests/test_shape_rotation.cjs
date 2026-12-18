const assert=require('node:assert/strict');
global.proj4=require('../web/vendor/proj4.js');require('../web/geometry.js');require('../web/route-editing.js');
const a=[-43.132,-22.899],b=Geo.geographic(Geo.metric(a).map((v,i)=>v+(i?20:40)));
const rectangle={type:'shape',geometry:Geo.rectangle(a,b),style:{color:'#334455',fill:'#d9d9d9'},name:'Estacionamento',shape:{type:'rectangle',center:Geo.geographic(Geo.lerp(Geo.metric(a),Geo.metric(b),.5)),corners:[a,b]}};
const hex={type:'shape',geometry:Geo.regular(a,20,6),shape:{type:'hexagon',center:a,radius:20},style:{fill:'#abcdef'}};
const polygon={type:'shape',geometry:{type:'MultiPolygon',coordinates:[rectangle.geometry.coordinates,[Geo.regular(a,5,6).coordinates[0],Geo.regular(a,2,6).coordinates[0]]]},style:{fill:'#abcdef'}};
for(const original of [rectangle,hex,polygon]){
 const snapshot=JSON.stringify(original),center=RouteEditing.pivot(original),rotated=RouteEditing.rotate(original,center,Math.PI/4),back=RouteEditing.rotate(rotated,center,-Math.PI/4);
 assert.equal(JSON.stringify(original),snapshot);assert.deepEqual(rotated.style,original.style);assert(RouteEditing.canRotate(original));
 const points=c=>typeof c[0]==='number'?[c]:c.flatMap(points);
 const old=points(original.geometry.coordinates),next=points(rotated.geometry.coordinates),restored=points(back.geometry.coordinates);
 old.forEach((p,i)=>{assert(Geo.distance(Geo.metric(p),Geo.metric(restored[i]))<1e-5);assert(Math.abs(Geo.distance(Geo.metric(p),center)-Geo.distance(Geo.metric(next[i]),center))<1e-5)});
 const polygons=rotated.geometry.type==='MultiPolygon'?rotated.geometry.coordinates:[rotated.geometry.coordinates];
 for(const poly of polygons)for(const ring of poly)assert.deepEqual(ring[0],ring.at(-1));
 if(rotated.shape?.radius){const resized=Geo.regular(rotated.shape.center,40,6,rotated.shape.rotation);assert(Math.abs(Math.atan2(...[...Geo.metric(resized.coordinates[0][0])].map((v,i)=>v-center[i]).reverse())-Math.PI/4)<1e-5)}
}
if(process.argv.includes('--fixture'))console.log(JSON.stringify({before:rectangle,after:RouteEditing.rotate(rectangle,RouteEditing.pivot(rectangle),Math.PI/4)}));
else console.log('PASS: rigid shape rotation, holes, MultiPolygon, closed rings, inverse rotation, styles and hexagon radius orientation.');
