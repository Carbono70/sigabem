const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const root=path.resolve(__dirname,'..'),D=require('../web/drawing.js'),pc=require('../web/polygon-clipping.js'),p=JSON.parse(fs.readFileSync(path.join(root,'data/initial.json'),'utf8'));
const geo=D.geojson(p);assert.equal(geo.features.length,511);assert.ok(geo.features.every(f=>f.geometry));
const track=p.features.find(f=>f.subtype==='track');assert.equal(D.polygons(track)[0].length,2);
const trackGeo=geo.features.find(f=>f.id===track.id);assert.equal(trackGeo.geometry.type,'Polygon');assert.equal(trackGeo.geometry.coordinates.length,2);
const signed=r=>r.slice(1).reduce((s,b,i)=>s+r[i][0]*b[1]-b[0]*r[i][1],0);assert.ok(signed(trackGeo.geometry.coordinates[0])>0);assert.ok(signed(trackGeo.geometry.coordinates[1])<0);
const refs=JSON.parse(fs.readFileSync(path.join(root,'audit/referencias-extraidas.json'),'utf8'));
for(const f of p.features.filter(f=>f.sourceId)){const original=refs.find(r=>r.id===f.sourceId),back=D.toLonLat(p,f.rings[0][0]);assert.ok(Math.abs(back[0]-original.geometry.coordinates[0][0][0])<1e-7);assert.ok(Math.abs(back[1]-original.geometry.coordinates[0][0][1])<1e-7)}
const manifest=D.georefManifest(p,p.sample,2400,Math.round(2400*p.sample[3]/p.sample[2]));assert.equal(manifest.projection,'EPSG:3857');assert.ok(manifest.worldFile[0]>0);assert.ok(manifest.worldFile[3]<0);assert.equal(manifest.bbox.length,4);
const a=[[[0,0],[10,0],[10,10],[0,10]]],b=[[[5,0],[15,0],[15,10],[5,10]]];assert.equal(pc.union(a,b).length,1);assert.equal(pc.difference(a,[[[2,2],[8,2],[8,8],[2,8]]])[0].length,2);
const hidden=JSON.parse(JSON.stringify(p));hidden.layers.find(l=>l.id==='vegetacao').visible=false;assert.equal(D.layerState(hidden,'arvores').visible,false);assert.equal(D.layerState(hidden,'grama').visible,false);
const svg=D.svg(p);assert.ok(svg.includes('layer-predios'));assert.ok(svg.includes('Pista de atletismo'));assert.ok(!svg.includes('<image'));assert.ok(!svg.includes('NaN'));assert.ok(!svg.includes('undefined'));
const curve={id:'curve',name:'Curva',layer:'caminhos',type:'curve',points:[[0,0],[10,20],[20,0]],style:{}};const cp={...p,features:[curve]};assert.equal(D.geojson(cp).features[0].geometry.coordinates.length,65);
fs.mkdirSync(path.join(root,'exports'),{recursive:true});fs.writeFileSync(path.join(root,'exports/amostra-pista.svg'),D.svg(p,{box:p.sample,width:1600,height:Math.round(1600*p.sample[3]/p.sample[2])}));fs.writeFileSync(path.join(root,'exports/campus-artistico.svg'),svg);fs.writeFileSync(path.join(root,'exports/desenho-inicial.geojson'),JSON.stringify(geo));
console.log('PASS: 30 geometrias de origem reconvertidas; anel da pista; 511 objetos; GeoJSON; curvas; grupos; recorte/união; SVG e georreferência.');
