const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const api=require('../web/raster-reference.js'),proj4=require('../web/vendor/proj4.js');
const manifest=JSON.parse(fs.readFileSync(path.join(__dirname,'../audit/cartografo-reference-manifest.json'),'utf8'));
const tiles=Object.fromEntries(manifest.tiles.map(t=>[t.key,t.sha256]));
const original={media_hash:'old-original',extent:manifest.bbox_epsg4326,raster_projection:'EPSG:4326',opacity:.45,visible:true};
assert.deepEqual(api.config(original),{type:'image',projection:'EPSG:4326',extent:manifest.bbox_epsg4326,url:'/media/old-original'});
const data={...original,georeferencing_mode:'cartografo',cartografo_reference:{type:'xyz',projection:'EPSG:3857',minZoom:18,maxZoom:21,bbox_epsg4326:manifest.bbox_epsg4326,tiles}};
const before=JSON.stringify(data),c=api.config(data);
assert.equal(c.type,'xyz');assert.equal(c.projection,'EPSG:3857');assert.equal(c.minZoom,18);assert.equal(c.maxZoom,21);
for(const t of manifest.tiles){assert.equal(c.url(t.key.split('/').map(Number)),'/media/'+t.sha256)}
assert.equal(c.url([21,0,0]),undefined);assert.equal(c.url(null),undefined);assert.equal(JSON.stringify(data),before);
assert.equal(api.config({...data,georeferencing_mode:'original'}).url,'/media/old-original');
assert.deepEqual(api.config({...data,georeferencing_mode:'original'}).extent,original.extent);
// Cartógrafo computes tile edges from slippy-map x/y. Verify their native
// Web Mercator coordinates transform to exactly those geographic edges.
for(const [z,range]of Object.entries(manifest.coverage)){
  const level=Number(z),n=2**level,radius=Math.PI*6378137;
  for(const x of [range[0],range[2]+1])for(const y of [range[1],range[3]+1]){
    const cartografo=[x/n*360-180,Math.atan(Math.sinh(Math.PI*(1-2*y/n)))*180/Math.PI];
    const actual=proj4('EPSG:3857','EPSG:4326',[-radius+x/n*2*radius,radius-y/n*2*radius]);
    assert(Math.abs(actual[0]-cartografo[0])<1e-10);assert(Math.abs(actual[1]-cartografo[1])<1e-10);
  }
}
class Image{constructor(options){this.options=options}}class Tile extends Image{}class ImageStatic extends Image{}class XYZ extends Image{}
const ol={layer:{Image,Tile},source:{ImageStatic,XYZ},tilegrid:{createXYZ:c=>c},proj:{transformExtent:(extent,source,target)=>({extent,source,target})}};
assert(api.layer(ol,original,{},'EPSG:31983') instanceof Image);
const layer=api.layer(ol,data,{opacity:.45,visible:true},'EPSG:31983');assert(layer instanceof Tile);assert.equal(layer.options.extent.target,'EPSG:31983');assert.equal(layer.options.opacity,.45);assert.equal(layer.options.source.options.wrapX,false);
console.log('PASS: all 2490 local URLs, Cartógrafo tile-edge georeferencing at levels 18–21, native projection, original-mode reversal and metadata immutability.');
