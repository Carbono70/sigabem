const assert=require('node:assert/strict'),Parking=require('../web/parking.js');
globalThis.proj4=require('../web/vendor/proj4.js');require('../web/geometry.js');
assert(Parking.isLayer({data:{purpose:'parking',type:'mixed'}}));assert(!Parking.isLayer({data:{purpose:'parking',type:'filter'}}));assert(!Parking.isLayer({data:{type:'mixed'}}));
const A=[-43.132,-22.899],m=Geo.metric(A),at=(x,y)=>Geo.geographic([m[0]+x,m[1]+y]);
for(const [x,y] of [[20,8],[-20,8],[20,-8],[-20,-8],[0,20],[20,0]]){
 const g=Geo.square(A,at(x,y)),ring=g.coordinates[0].map(Geo.metric),size=Math.max(Math.abs(x),Math.abs(y));assert.equal(g.type,'Polygon');assert.deepEqual(g.coordinates[0][0],g.coordinates[0].at(-1));
 for(let i=0;i<4;i++){assert(Math.abs(Geo.distance(ring[i],ring[i+1])-size)<1e-6);const a=ring[(i+1)%4].map((v,j)=>v-ring[i][j]),b=ring[(i+2)%4].map((v,j)=>v-ring[(i+1)%4][j]);assert(Math.abs(a[0]*b[0]+a[1]*b[1])<1e-5)}
}
const point=Parking.point(A);A[0]=0;assert.equal(point.geometry.coordinates[0],-43.132);assert.equal(point.symbol,'parking_pcd');assert.equal(point.amenity,'parking_space');assert.equal(point.parking_space,'disabled');assert.equal(point.accessible_parking,true);assert(!point.rua);assert(!point.number);
for(const black of [false,true]){const svg=decodeURIComponent(Parking.icon(black).split(',')[1]);assert(svg.includes('http://www.w3.org/2000/svg'));assert(svg.includes(black?'#111111':'#1765a8'));assert(!svg.includes('<image'));assert(svg.includes('<circle'))}
assert(decodeURIComponent(Parking.icon(false,'#168b75')).includes('#168b75'));assert(!decodeURIComponent(Parking.icon(false,'<image href="https://example.invalid"/>')).includes('<image'));
console.log('PASS: dedicated parking layer, metric squares in all directions, right angles, PCD identity and export attributes, offline/print icons.');

const gray=Parking.shapeStyle({data:{type:'mixed',purpose:'parking'}});assert.equal(gray.fill,'#d9d9d9');assert.equal(gray.color,'#777777');gray.fill='#ff0000';assert.equal(Parking.shapeStyle({data:{type:'mixed',purpose:'parking'}}).fill,'#d9d9d9');assert.equal(Parking.shapeStyle({data:{type:'polygon'}}).fill,undefined);assert.equal(Parking.point([-43,-22]).style.fill,undefined);console.log('PASS: gray parking areas by default; independent styles; other areas and PCD markers preserved.');
