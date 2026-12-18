import {readFile} from 'node:fs/promises';
import assert from 'node:assert/strict';
const source=(await readFile('video_tatil/web/route-assist.js','utf8')).replace("import {esc} from '/route.js';",'const esc=String;');
const {connectedArms}=await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64'));
const signed=p=>{const a=[p[1][0]-p[0][0],p[1][1]-p[0][1]],b=[p[3][0]-p[2][0],p[3][1]-p[2][1]];return Math.atan2(a[0]*b[1]-a[1]*b[0],a[0]*b[0]+a[1]*b[1]);};
for(const p of [[[.5,.82],[.5,.52],[.5,.48],[.5,.2]],[[.2,.8],[.5,.5],[.6,.4],[.9,.4]],[[.2,.9],[.3,.8],[.8,.3],[.9,.1]],[[.5,.8],[.5,.5],[.5,.5],[.8,.2]]]){const c=connectedArms(p);assert.deepEqual(c[1],c[2]);assert(c.flat().every(x=>Number.isFinite(x)&&x>=0&&x<=1));assert(Math.abs(signed(c)-signed(p))<1e-9);}
console.log('Shared vertex, bounds and projected angle preserved: 4 cases passed.');
