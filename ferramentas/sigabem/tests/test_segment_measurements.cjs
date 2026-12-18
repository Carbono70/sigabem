const assert=require('node:assert/strict');
global.proj4=require('../web/vendor/proj4');require('../web/geometry');require('../web/vendor/geomagnetism');require('../web/magnetic-orientation');const M=require('../web/segment-measurements');
const a=[-43.13,-22.89];
for(const [b,expected] of [[[-43.13,-22.889],0],[[-43.129,-22.89],90],[[-43.13,-22.891],0],[[-43.131,-22.89],90]]){
 const d={geometry:{type:'LineString',coordinates:[a,b]}};const before=JSON.stringify(d),m=M.apparent(d);assert(Math.abs(m.azimuth_deg-expected)<.001);assert(m.length_m>100);assert.equal(JSON.stringify(d),before);
}
const c=Geo.metric(a),d={piso_tatil:true,geometry:{type:'LineString',coordinates:[[0,0],[30,0],[30,40]].map(p=>Geo.geographic([c[0]+p[0],c[1]+p[1]]))}};
assert(Math.abs(M.apparent(d).length_m-70)<.00001);assert(M.html(d).includes('name="tactile_block_count"'));assert(!M.html({...d,piso_tatil:false}).includes('name="tactile_block_count"'));
assert.equal(M.apparent({geometry:{coordinates:[a,a]}}).azimuth_deg,null);
assert.equal(M.parse('measured_length_m',''),null);assert.equal(M.parse('measured_length_m','12,5'),12.5);assert.equal(M.parse('measured_azimuth_deg','0'),0);assert.equal(M.parse('measured_azimuth_deg','360'),0);assert.equal(M.parse('tactile_block_count','0'),0);
for(const [key,v] of [['measured_length_m','0'],['measured_length_m','-1'],['tactile_block_count','1.5'],['tactile_block_count','-1'],['measured_length_m','NaN']])assert.throws(()=>M.parse(key,v));
console.log('PASS: curve length, cardinal azimuths, coincident ends, no geometry changes, optional fields and numeric validation.');

for(const [a,b] of [[130,-50],[270,90],[-90,90],[180,0],[360,0],[225,45],[315,-45],[-230,-50],[361,1]])assert.equal(M.parse('measured_azimuth_deg',String(a)),b);
const rev={geometry:{coordinates:[...d.geometry.coordinates].reverse()}};assert(Math.abs(M.apparent(d).azimuth_deg-M.apparent(rev).azimuth_deg)<1e-9);
console.log('PASS: axial normalization, signed input, east/west tie, and endpoint reversal invariance.');
