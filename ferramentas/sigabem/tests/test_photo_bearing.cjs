const assert=require('node:assert/strict'),b=require('../web/photo-bearing.js');
const data=a=>({direction_deg:a,geometry:{type:'Point',coordinates:[0,0]}}),identity=x=>x,pixel=ll=>[ll[0],-ll[1]];
for(const [az,expected] of [[0,0],[90,Math.PI/2],[180,Math.PI],[270,-Math.PI/2]])assert(Math.abs(b.angle(data(az),identity,pixel)-expected)<1e-6);
assert.equal(b.angle(data(null),identity,pixel),null);
assert.equal(b.angle(data(NaN),identity,pixel),null);
const rotated=ll=>[ll[1],ll[0]];
assert(Math.abs(b.angle(data(0),identity,rotated)-Math.PI/2)<1e-6);
const near=b.destination([-43.13,-22.9],0);assert(near[1]>-22.9);assert(Math.abs(near[0]+43.13)<1e-6);
console.log('Photo bearings: north/east/south/west, rotated map, missing headings and geodesic north passed.');
