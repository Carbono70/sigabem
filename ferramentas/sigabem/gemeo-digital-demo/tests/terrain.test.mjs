import {test} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {createTerrain,densify,profile,drapeRoute,contourSegments,contourLabels,terrainMesh} from '../dist/terrain.js';

const grid=()=>({schema:'sigabem-terrain-v1',origin:[0,0],step:[1,1],cols:3,rows:2,elevations:[10,12,14,14,16,18],reference_elevation_m:10});
test('interpola um plano conhecido e separa cota da fonte de altura na cena',()=>{
 const t=createTerrain(grid());assert.equal(t.elevation([.5,.5]),13);assert.equal(t.height([.5,.5]),3);assert.equal(t.elevation([2,1]),18);assert.equal(t.elevation([-1,0]),null);
});
test('não inventa cotas em vazios ou aceita grade malformada',()=>{
 const g=grid();g.elevations[1]=null;const t=createTerrain(g);assert.equal(t.elevation([.5,.5]),null);assert.equal(t.elevation([0,0]),10);
 assert.throws(()=>createTerrain({...g,step:[0,1]}));assert.throws(()=>createTerrain({...g,origin:[0]}));
});
test('perfil preserva extremos, distância em planta e desnível do modelo',()=>{
 const t=createTerrain(grid()),p=profile([[0,0],[2,0]],t,c=>[c[0]*10,c[1]*10]);
 assert.equal(p.distance,20);assert.equal(p.ascent,4);assert.equal(p.descent,0);assert.equal(p.samples[0],10);assert.equal(p.samples.at(-1),14);assert.equal(p.distances.at(-1),20);
 assert.equal(profile([[0,0],[3,0]],t,c=>c),null);
});
test('grade real cobre contornos e caminhos densificados, sem alterar geometrias',()=>{
 const campus=JSON.parse(fs.readFileSync(new URL('../../../../dados/gemeo/campus.json',import.meta.url),'utf8'));
 const t=createTerrain(campus.terrain),origin=[-43.1317,-22.8981],sx=111320*Math.cos(origin[1]*Math.PI/180),xy=c=>[(c[0]-origin[0])*sx,(c[1]-origin[1])*111320];
 let checked=0;
 for(const f of campus.features){const rings=f.geometry.type==='Point'?[[f.geometry.coordinates]]:f.geometry.type==='LineString'?[f.geometry.coordinates]:f.geometry.type==='Polygon'?f.geometry.coordinates:f.geometry.coordinates.flat();for(const ring of rings)for(const c of ring.length>1?densify(ring,xy):ring){assert.notEqual(t.height(c),null,f.id);checked++;}}
 assert.ok(checked>10000);
});
test('faixa tátil fica acima de cada face do terreno em toda a largura',()=>{
 const t=createTerrain({schema:'sigabem-terrain-v1',origin:[0,0],step:[1,1],cols:3,rows:3,elevations:[0,0,0,0,4,0,0,0,0],reference_elevation_m:0});
 assert.equal(t.elevation([.5,.5]),0); // Bilinear daria 1, divergindo da malha.
 const positions=drapeRoute([[.15,.5],[1,1.5],[1.85,.5]],t,c=>c,.3);
 assert.ok(positions.length>0);
 for(let i=0;i<positions.length;i+=9){
  for(const weights of [[1,0,0],[0,1,0],[0,0,1],[1/3,1/3,1/3],[.2,.7,.1]]){
   const p=[0,0,0];for(let k=0;k<3;k++)for(let j=0;j<3;j++)p[j]+=positions[i+k*3+j]*weights[k];
   const ground=t.elevation([p[0],-p[2]]);assert.notEqual(ground,null);assert.ok(Math.abs(p[1]-ground-.08)<1e-7);
  }
 }
});
test('curvas de nível intersectam a malha nas cotas inteiras sem sair das faces',()=>{
 const positions=[0,0,0,2,2,0,0,0,-2,2,2,-2],indices=[0,1,2,1,3,2];
 const contours=contourSegments(positions,indices,10,1);
 assert.ok(contours.length>0);
 for(let i=0;i<contours.length;i+=3){const [x,y,z]=contours.slice(i,i+3);assert.ok(x>=0&&x<=2&&z<=0&&z>=-2);assert.ok(Math.abs(y-x-.035)<1e-7);assert.ok(Math.abs(y-.035+10-Math.round(y-.035+10))<1e-7);}
 assert.equal(contourSegments([0,0,0,1,0,0,0,0,-1],[0,1,2],0).length,0);
});

test('todas as faixas reais permanecem acima do MDT, inclusive nas bordas laterais',()=>{
 const campus=JSON.parse(fs.readFileSync(new URL('../../../../dados/gemeo/campus.json',import.meta.url),'utf8')),t=createTerrain(campus.terrain);
 const origin=[-43.1317,-22.8981],sx=111320*Math.cos(origin[1]*Math.PI/180),xy=c=>[(c[0]-origin[0])*sx,(c[1]-origin[1])*111320];
 let triangles=0;
 for(const f of campus.features.filter(f=>f.properties.layer==='rotas')){
  const p=drapeRoute(f.geometry.coordinates,t,xy,f.properties.piso_tatil?1.3:.8);assert.ok(p.length>0,f.id);
  for(let i=0;i<p.length;i+=9){const x=(p[i]+p[i+3]+p[i+6])/3,y=(p[i+1]+p[i+4]+p[i+7])/3,z=(p[i+2]+p[i+5]+p[i+8])/3;
   const h=t.height([x/sx+origin[0],-z/111320+origin[1]]);assert.notEqual(h,null,f.id);assert.ok(Math.abs(y-h-.08)<1e-5,f.id);triangles++;}
 }assert.ok(triangles>1000);
});

test('rótulos mantêm a cota absoluta e se distribuem pelas curvas conectadas',()=>{
 const segments=[0,2.035,0,60,2.035,0,60,2.035,0,120,2.035,0,120,2.035,0,180,2.035,0];
 const labels=contourLabels(segments,10,90);assert.equal(labels.length,2);
 for(const l of labels){assert.equal(l.level,12);assert.equal(l.position[1],2.035);assert.equal(l.length,180);}
 assert.deepEqual(labels.map(l=>l.position[0]),[45,135]);
 assert.equal(contourLabels([],0).length,0);
});

test('malha compacta mantém a triangulação original sem alocar vértices externos',()=>{
 const g=grid(),m=terrainMesh(g,c=>c,c=>c[0]<1),t=createTerrain(g);
 assert.equal(m.positions.length/3,4);assert.equal(m.indices.length,6);
 for(let i=0;i<m.positions.length;i+=3)assert.equal(m.positions[i+1],t.height([m.positions[i],-m.positions[i+2]]));
});

test('curvas de meio metro preservam cotas decimais nos rótulos',()=>{
 const positions=[0,0,0,20,2,0,0,0,-20,20,2,-20],indices=[0,1,2,1,3,2];
 const segments=contourSegments(positions,indices,10,.5),labels=contourLabels(segments,10);
 const levels=[...new Set(labels.map(l=>l.level))].sort((a,b)=>a-b);
 assert.deepEqual(levels,[10,10.5,11,11.5]);
 for(const l of labels)assert.ok(Math.abs(l.position[1]-.035+10-l.level)<1e-7);
 assert.equal(new Intl.NumberFormat('pt-BR',{maximumFractionDigits:1}).format(10.5),'10,5');
});

test('troca entre 0,5 m, 1 m e 2 m gera apenas as cotas do intervalo escolhido',()=>{
 const positions=[0,0,0,40,4,0,0,0,-40,40,4,-40],indices=[0,1,2,1,3,2];
 for(const interval of [.5,1,2,.5]){
  const segments=contourSegments(positions,indices,10,interval),labels=contourLabels(segments,10);
  const levels=[...new Set(labels.map(l=>l.level))].sort((a,b)=>a-b),expected=[];
  for(let z=10;z<14;z+=interval)expected.push(z);
  assert.deepEqual(levels,expected);
 }
});
