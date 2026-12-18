import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
const source=(await readFile('video_tatil/web/route.js','utf8')).replace("if(document.getElementById('route-app'))import('/route-review.js').then(m=>m.startRouteReview());",'');
const {previewTurn}=await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64'));
const chain={legs:[{coordinates:[[0,0],[.001,0]]},{coordinates:[[.001,0],[.001,.001]]},{coordinates:[[.001,.001],[0,.001]]}]};
const before=JSON.stringify(chain),p=previewTurn(chain,0,45);
assert.equal(JSON.stringify(chain),before);assert.deepEqual(p.legs[0],chain.legs[0]);assert.deepEqual(p.legs[1].coordinates[0],p.legs[0].coordinates.at(-1));assert.deepEqual(p.legs[2].coordinates[0],p.legs[1].coordinates.at(-1));
const heading=l=>Math.atan2(l.coordinates[1][1]-l.coordinates[0][1],l.coordinates[1][0]-l.coordinates[0][0])*180/Math.PI;
assert(Math.abs(heading(p.legs[1])-45)<1e-8);
for(let i=0;i<3;i++){const len=l=>Math.hypot(l.coordinates[1][0]-l.coordinates[0][0],l.coordinates[1][1]-l.coordinates[0][1]);assert(Math.abs(len(chain.legs[i])-len(p.legs[i]))<1e-10);}
console.log('Draft rotates connected suffix to requested angle, preserves lengths, does not mutate source.');
